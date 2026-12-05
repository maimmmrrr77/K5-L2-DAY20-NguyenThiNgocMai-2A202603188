"""Simplify drivable polygons without extending their annotated footprint."""

import json
import os
import shutil
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

from shapely.geometry import LineString, Polygon

from round2_common import (
    BUFFER, FRAMES, ROOT, Image, coords, hashes, image_path, load, np, overlay, point_string,
    save_json, sha256, shape_errors, write_csv,
)
from round2_refine import save_xml, stage_xml
from run_round2 import compare, evaluate

TOLERANCES = (1, 2, 3)
MIN_IOU = 0.98
AREA_EPSILON = 1e-7
SIZE = (1280, 720)
OUTPUT = Path("results/round2/drivable_simplification")
IAA_V1 = Path("results/iaa_v1")


def vertices(polygon):
    return np.asarray(polygon.exterior.coords[:-1])


def protected_vertices(points):
    incoming = points - np.roll(points, 1, axis=0)
    outgoing = np.roll(points, -1, axis=0) - points
    arms = np.linalg.norm(incoming, axis=1) * np.linalg.norm(outgoing, axis=1)
    cosine = np.sum(incoming * outgoing, axis=1)
    # Preserve turns of at least 30 degrees with support on both sides.
    sharp = ((np.linalg.norm(incoming, axis=1) >= 6) & (np.linalg.norm(outgoing, axis=1) >= 6)
             & (cosine <= arms * np.cos(np.pi / 6)))
    return set(np.flatnonzero(sharp))


def shortcut(points, lo, hi, tolerance, original):
    a, b = points[lo], points[hi]
    vector = b - a
    span = np.dot(vector, vector)
    if span == 0:
        return False
    offsets = points[lo + 1:hi] - a
    projection = np.clip(offsets @ vector / span, 0, 1)
    if (np.linalg.norm(offsets - projection[:, None] * vector, axis=1) > tolerance + 1e-8).any():
        return False
    return original.covers(LineString((a, b)))


def inscribed_candidate(original, tolerance, protected):
    points = vertices(original)
    ring = np.vstack((points, points[0]))
    simplified = original.simplify(tolerance, preserve_topology=True)
    indices = {tuple(point): i for i, point in enumerate(points)}
    anchors = sorted({0, len(points), *protected, *(indices[tuple(p)] for p in vertices(simplified))})
    kept = [0]
    for start, end in zip(anchors, anchors[1:]):
        while start < end:
            stop = end
            while stop > start + 1 and not shortcut(ring, start, stop, tolerance, original):
                stop -= 1
            kept.append(stop)
            start = stop
    return simplified, Polygon(ring[kept[:-1]])


def assess(original, result, tolerance):
    problems = list(shape_errors("polygon", vertices(result), SIZE))
    if result.interiors:
        problems.append("polygon has holes")
    if problems:
        return None, None, None, problems
    expansion = result.difference(original).area
    iou = original.intersection(result).area / original.union(result).area
    boundary_change = original.boundary.hausdorff_distance(result.boundary)
    if expansion > AREA_EPSILON:
        problems.append("expands beyond original footprint")
    if iou < MIN_IOU:
        problems.append("IoU below 0.98")
    if boundary_change > tolerance + 1e-8:
        problems.append("boundary change exceeds tolerance")
    return iou, expansion, boundary_change, problems


def drivable_frames(path):
    frames = load(path, FRAMES, BUFFER)[0]
    return {(o["id"], frame): Polygon(o["p"]) for frame, objs in enumerate(frames)
            for o in objs if o["label"] == "drivable"}


def temporal_assessment(file, track, before, after, tolerance):
    rows = []
    frames = sorted(frame for tid, frame in before if tid == track)
    if frames != sorted(frame for tid, frame in after if tid == track):
        raise ValueError(f"{file} track {track}: visible frames changed")
    valid = True
    for frame in frames:
        key = (track, frame)
        _, _, _, problems = assess(before[key], after[key], tolerance)
        valid &= not problems
    for frame in frames:
        previous = (track, frame - 1)
        current = (track, frame)
        if previous not in before:
            continue
        a, b = before[previous], before[current]
        c, d = after[previous], after[current]
        overlap_before = a.intersection(b).area / a.union(b).area
        overlap_after = c.intersection(d).area / c.union(d).area
        travel_before = a.centroid.distance(b.centroid)
        travel_after = c.centroid.distance(d.centroid)
        boundary_before = a.boundary.hausdorff_distance(b.boundary)
        boundary_after = c.boundary.hausdorff_distance(d.boundary)
        passed = (abs(overlap_after - overlap_before) <= 0.02
                  and abs(travel_after - travel_before) <= tolerance
                  and abs(boundary_after - boundary_before) <= 2 * tolerance + 1e-8)
        rows.append(dict(file=file, track_id=track, frame_from=frame - 1, frame_to=frame, tolerance=tolerance,
                         iou_before=overlap_before, iou_after=overlap_after, centroid_px_before=travel_before,
                         centroid_px_after=travel_after, boundary_px_before=boundary_before,
                         boundary_px_after=boundary_after, validation="PASS" if passed else "FAIL"))
        valid &= passed
    return valid, rows


def optimize_file(source, destination, images):
    root = ET.parse(source).getroot()
    tracks = {track.get("id"): track for track in root.findall("track[@label='drivable']")}
    audit, trials, stats, temporal, previews = [], [], [], [], defaultdict(list)
    if not tracks:
        shutil.copyfile(source, destination)
        return audit, trials, stats, temporal, previews
    clip = source.name.split("_")[1]
    before = drivable_frames(source)
    for tid, track in tracks.items():
        shapes = track.findall("polygon")
        originals = {shape: shape.get("points") for shape in shapes}
        geometries = {shape: Polygon(coords(shape)) for shape in shapes}
        if any(list(shape_errors("polygon", vertices(g), SIZE)) for g in geometries.values()):
            raise ValueError(f"{source.name} track {tid}: baseline drivable geometry is invalid")
        options = []
        for tolerance in TOLERANCES:
            proposed = {}
            for shape, original in geometries.items():
                frame = int(shape.get("frame"))
                protected = protected_vertices(vertices(original))
                raw, candidate = inscribed_candidate(original, tolerance, protected)
                iou, added, boundary, problems = assess(original, candidate, tolerance)
                if not {tuple(vertices(original)[i]) for i in protected}.issubset(map(tuple, vertices(candidate))):
                    problems.append("protected turn was removed")
                loss = len(vertices(original)) - len(vertices(candidate))
                eligible = not problems and loss > 0 and shape.get("outside") == "0"
                if eligible:
                    proposed[shape] = (candidate, iou, added, boundary)
                    shape.set("points", point_string(vertices(candidate)))
                trials.append(dict(file=source.name, clip_id=clip, track_id=tid, frame=frame, tolerance=tolerance,
                                   vertices_before=len(vertices(original)), vertices_raw=len(vertices(raw)),
                                   raw_added_px2=raw.difference(original).area, vertices_candidate=len(vertices(candidate)),
                                   iou_candidate=iou, candidate_added_px2=added, boundary_change_px=boundary,
                                   protected_vertices=len(protected),
                                   validation="ELIGIBLE" if eligible else "KEEP_ORIGINAL",
                                   reason="; ".join(problems) or ("outside marker preserved" if shape.get("outside") == "1"
                                                                  else "no reduction" if loss <= 0 else "")))
            save_xml(root, destination)
            candidate_frames = drivable_frames(destination)
            passed, rows = temporal_assessment(source.name, tid, before, candidate_frames, tolerance)
            reduction = sum(len(vertices(geometries[s])) - len(vertices(g)) for s, (g, *_metrics) in proposed.items())
            options.append((reduction if passed else 0, tolerance, proposed if passed else {}, rows))
            temporal.extend(dict(row, selected=False) for row in rows)
            for shape, points in originals.items():
                shape.set("points", points)
        _, tolerance, chosen, rows = max(options, key=lambda entry: (entry[0], -entry[1]))
        temporal.extend(dict(row, selected=True) for row in rows if chosen)
        for shape, original in geometries.items():
            frame = int(shape.get("frame"))
            result, iou, added, boundary = chosen.get(shape, (original, 1.0, 0.0, 0.0))
            entry = dict(file=source.name, clip_id=clip, track_id=tid, frame=frame, outside=shape.get("outside"),
                         tolerance=tolerance if shape in chosen else "", vertices_before=len(vertices(original)),
                         vertices_after=len(vertices(result)), iou=iou, added_area_px2=added,
                         removed_area_px2=original.area - result.area, boundary_change_px=boundary,
                         validation="PASS", action="SIMPLIFIED" if shape in chosen else "KEPT",
                         visual_review="PENDING_REVIEW" if shape in chosen else "", evidence="")
            if shape in chosen:
                old = originals[shape]
                new = point_string(vertices(result))
                shape.set("points", new)
                image = OUTPUT / "overlays" / f"{source.stem}_f{frame:02d}.jpg"
                entry["evidence"] = image.as_posix()
                audit.append(dict(entry, source_image=(images / image_path(clip, frame)).as_posix(),
                                  old_points=old, new_points=new))
                previews[frame].append((tid, original, result))
            stats.append(entry)
    save_xml(root, destination)
    final = drivable_frames(destination)
    if set(final) != set(before):
        raise ValueError(f"{source}: evaluated drivable track/frame identities changed")
    for key, original in before.items():
        _, _, _, problems = assess(original, final[key], max(TOLERANCES))
        if problems:
            raise ValueError(f"{source} {key}: {problems}")
    return audit, trials, stats, temporal, previews


def render_evidence(images, source, frames):
    clip = source.name.split("_")[1]
    previous_dir = Path.cwd()
    try:
        os.chdir(images)
        for frame, shapes in frames.items():
            old = [dict(id=tid, label="drivable", p=vertices(x), attrs={}) for tid, x, _ in shapes]
            new = [dict(id=tid, label="drivable", p=vertices(x), attrs={}) for tid, _, x in shapes]
            path = previous_dir / OUTPUT / "overlays" / f"{source.stem}_f{frame:02d}.jpg"
            overlay(path, clip, frame, [("Original", old), ("Simplified", new)], "Drivable")
    finally:
        os.chdir(previous_dir)


def publish(source, destination):
    with stage_xml(destination) as staged:
        shutil.copyfile(source, staged)
        os.replace(staged, destination)


def main():
    package = ROOT / "Nộp"
    cvat = package / "cvat_export"
    original_dir = cvat / "round1"
    original_hashes = hashes(original_dir.glob("*.xml"))
    original_manifest = json.loads(Path("results/round2/run_manifest.json").read_text(encoding="utf-8"))
    expected = {(package / name).as_posix(): value
                for name, value in original_manifest["round1_sha256_after"].items()}
    if original_hashes != expected:
        raise ValueError("Round 1 files do not match their recorded SHA256 hashes")
    outputs = [*(cvat / "round2").glob("*.xml"), *(cvat / "team_gold").glob("*_candidate.xml")]
    if len(outputs) != 8:
        raise ValueError(f"Expected six Round 2 and two Team-gold XMLs, found {len(outputs)}")
    for clip in ("c08", "c10"):
        for frame in range(FRAMES):
            with Image.open(package / image_path(clip, frame)) as image:
                if image.size != SIZE:
                    raise ValueError(f"{clip} frame {frame}: expected 1280x720")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    baseline = OUTPUT / "before"
    for subfolder in ("round2", "team_gold", "iaa_v1"):
        (baseline / subfolder).mkdir(parents=True, exist_ok=True)
    last_run = OUTPUT / "summary.json"
    last_outputs = json.loads(last_run.read_text(encoding="utf-8"))["output_sha256"] if last_run.exists() else {}
    for path in [*outputs, *IAA_V1.glob("*.*")]:
        copy = baseline / path.parent.name / path.name
        if not copy.exists():
            shutil.copyfile(path, copy)
        elif path.suffix == ".xml" and sha256(path) not in (sha256(copy), last_outputs.get(path.as_posix())):
            raise ValueError(f"{path}: XML changed since the last recorded run; preserve those edits before rerunning")

    audit, trials, stats, temporal, inventory = [], [], [], [], []
    input_hashes = hashes(baseline.glob("*/*.xml"))
    evaluator = Path("iaa/iaa_video.py")
    evaluator_hash = sha256(evaluator)
    with tempfile.TemporaryDirectory(dir=OUTPUT) as temporary:
        stage = Path(temporary)
        for subfolder in ("round2", "team_gold"):
            (stage / subfolder).mkdir()
        for path in sorted(outputs):
            source = baseline / path.parent.name / path.name
            destination = stage / path.parent.name / path.name
            changes, attempts, rows, transitions, previews = optimize_file(source, destination, package)
            if not changes:
                shutil.copyfile(source, destination)
            render_evidence(package, source, previews)
            audit.extend(changes)
            trials.extend(attempts)
            stats.extend(rows)
            temporal.extend(transitions)
            inventory.append(dict(file=path.name, drivable_shapes=len(rows), modified=len(changes),
                                  sha256_before=sha256(source), sha256_after=sha256(destination),
                                  validation="PASS" if rows else "NO_DRIVABLE"))
        evaluate(stage / "round2", stage / "iaa_v1", "v1")
        for path in outputs:
            destination = stage / path.parent.name / path.name
            if sha256(path) != sha256(destination):
                publish(destination, path)
        for path in (stage / "iaa_v1").iterdir():
            publish(path, IAA_V1 / path.name)
    # The authoritative evaluator manifest should refer to the published paths.
    manifest = json.loads((IAA_V1 / "manifest.json").read_text(encoding="utf-8"))
    manifest["config"].update(input=str(package / "cvat_export" / "round2"), out=str(IAA_V1))
    for file in manifest["files"]:
        file["file"] = str(cvat / "round2" / Path(file["file"]).name)
    save_json(IAA_V1 / "manifest.json", manifest)
    compare(original_dir, cvat / "round2", package / "iaa_report.md")
    for name, rows in (("audit", audit), ("tolerance_trials", trials), ("polygon_stats", stats), ("temporal_checks", temporal)):
        if rows:
            write_csv(OUTPUT / f"{name}.csv", rows, list(rows[0]))
    after = hashes(original_dir.glob("*.xml"))
    if after != original_hashes or sha256(evaluator) != evaluator_hash:
        raise RuntimeError("Round 1 XML or evaluator changed")
    save_json(OUTPUT / "summary.json", dict(
        tested_tolerances_px=TOLERANCES, min_iou=MIN_IOU, image_size=SIZE,
        observed_min_iou=min((r["iou"] for r in audit), default=None),
        vertices_before=sum(r["vertices_before"] for r in stats),
        vertices_after=sum(r["vertices_after"] for r in stats),
        edited_by_tolerance=dict(Counter(r["tolerance"] for r in audit)),
        max_added_area_px2=max((r["added_area_px2"] for r in audit), default=0),
        files=inventory, output_sha256=hashes(outputs), baseline_sha256=input_hashes,
        round1_sha256_before=original_hashes, round1_sha256_after=after,
        visual_status="PENDING_REVIEW", evaluator_sha256=evaluator_hash,
    ))


if __name__ == "__main__":
    os.chdir(ROOT)
    main()
