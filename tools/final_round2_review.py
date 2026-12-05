"""Targeted XML maintenance and review evidence for the existing Round 2."""

import argparse
import json
import math
import os
import re
import shutil
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

from shapely.geometry import LineString

from round2_common import (
    ANNOTATORS, ATTR, BUFFER, FRAMES, IOU, OVERLAP, PENDING, RESULTS, ROOT, Image, ImageDraw,
    coords, hashes, image_path, image_sizes, load, overlay, read_csv, save_json, sha256, validate,
    write_csv, xml_path,
)
from iaa_video import iou
from round2_refine import save_xml, stage_xml
from run_round2 import evaluate, fmt, pooled_kappa

OUT = RESULTS / "final_review"
IAA = Path("results/iaa_v1")
TARGETS = {
    "188_c10_manh_v1.xml": {"7": (7, 11), "8": (4, 5, 6), "9": (2,), "10": (13,)},
    "188_c10_team_gold_candidate.xml": {"0": (7,)},
}
PALETTE = ("#51e4ff", "#ffce54", "#fb83df", "#8df899")


def package_files(package):
    cvat = package / "cvat_export"
    return sorted([*(cvat / "round2").glob("*.xml"), *(cvat / "team_gold").glob("*_candidate.xml")])


def contact(target, items, columns, size):
    w, h = size
    sheet = Image.new("RGB", (columns * w, math.ceil(len(items) / columns) * (h + 20)), "#142033")
    draw = ImageDraw.Draw(sheet)
    for index, (title, picture) in enumerate(items):
        x, y = index % columns * w, index // columns * (h + 20)
        draw.text((x + 4, y + 3), title, fill="white")
        picture.thumbnail((w, h))
        sheet.paste(picture, (x, y + 20))
    target.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(target, quality=93)


def crop_layers(package, clip, frame, layers, area):
    with Image.open(package / image_path(clip, frame)) as image:
        raw = image.convert("RGB").crop(area)
    annotated = raw.copy()
    draw = ImageDraw.Draw(annotated)
    for color, (name, group) in zip(PALETTE, layers):
        for obj in group:
            points = [(x - area[0], y - area[1]) for x, y in obj["p"]]
            if obj["label"] == "traffic_sign":
                draw.rectangle(points, outline=color, width=2)
            else:
                close = points[:1] if obj["label"] == "crosswalk" else []
                draw.line(points + close, fill=color, width=2)
            x, y = points[0]
            draw.text((max(x, 0), max(y - 12, 0)), f"{name}:{obj['id']}", fill=color,
                      stroke_fill="black", stroke_width=1)
    return raw, annotated


def visuals(package):
    cw_items, lane_items = [], []
    base = package / "cvat_export/round2"
    gold = load(package / "cvat_export/team_gold/188_c08_team_gold_candidate.xml", FRAMES, BUFFER)[0]
    frames = {(clip, name): load(xml_path(base, clip, name, "v1"), FRAMES, BUFFER)[0]
              for clip in OVERLAP for name in ANNOTATORS}
    for frame, objects in enumerate(frames["c10", "manh"]):
        crosswalks = [o for o in objects if o["label"] == "crosswalk"]
        if not crosswalks:
            continue
        layers = [("M", crosswalks)]
        stem = OUT / "crosswalk" / f"c10_f{frame:02d}"
        overlay(stem.with_suffix(".jpg"), "c10", frame, layers, "Crosswalk", package)
        raw, drawn = crop_layers(package, "c10", frame, layers, (345, 435, 975, 590))
        cw_items.extend([(f"c10 f{frame:02d} source", raw), (f"c10 f{frame:02d} crosswalk", drawn)])
    contact(OUT / "crosswalk/contact_06_12.jpg", cw_items[:14], 2, (620, 153))
    contact(OUT / "crosswalk/contact_13_19.jpg", cw_items[14:], 2, (620, 153))
    for frame in range(FRAMES):
        layers = [(name, [o for o in frames["c08", name][frame] if o["label"] == "lane"])
                  for name in ANNOTATORS]
        layers.append(("Gold", [o for o in gold[frame] if o["label"] == "lane"]))
        path = OUT / "lane" / f"c08_f{frame:02d}.jpg"
        overlay(path, "c08", frame, layers, "Lane continuity", package)
        _, drawn = crop_layers(package, "c08", frame, layers, (0, 420, 1280, 720))
        lane_items.append((f"c08 f{frame:02d} gold " + ",".join(o["id"] for o in layers[-1][1]), drawn))
    contact(OUT / "lane/contact.jpg", lane_items, 2, (640, 150))
    for index, event in enumerate(e for e in read_csv(IAA / "disagreements.csv")
                                  if e["event"].startswith("id_switch_candidate")):
        clip, frame, label = event["clip"], int(event["frame"]), event["label"]
        names = event["a"], event["b"]
        switched = event["event"][-1]
        old_id = event["detail"].split()[-1]
        ids = {"a": {event["id_a"]}, "b": {event["id_b"]}}
        ids[switched].add(old_id)
        panels = []
        for f in (frame - 1, frame):
            layers = [(name, [o for o in frames[clip, name][f] if o["label"] == label and o["id"] in ids[side]])
                      for side, name in zip(("a", "b"), names)]
            overlay(OUT / "id_switch" / f"{index+1:02d}_f{f:02d}.jpg", clip, f, layers,
                    f"ID candidate {index+1}", package)
            points = [p for _, objects in layers for o in objects for p in o["p"]]
            xs, ys = zip(*points)
            area = (max(0, int(min(xs)) - 35), max(0, int(min(ys)) - 27),
                    min(1280, int(max(xs)) + 35), min(720, int(max(ys)) + 27))
            raw, annotated = crop_layers(package, clip, f, layers, area)
            if label == "traffic_sign":
                raw = raw.resize((raw.width * 2, raw.height * 2))
                annotated = annotated.resize((annotated.width * 2, annotated.height * 2))
            panels.extend([(f"{clip} f{f:02d} source", raw), (f"{clip} f{f:02d} overlay", annotated)])
        contact(OUT / "id_switch" / f"{index+1:02d}_compare.jpg", panels, 2, (550, 230))
    return frames, gold


def shapes(root):
    return {(t.get("id"), int(s.get("frame"))): (t.get("label"), s)
            for t in root.findall("track") for s in t if s.get("frame") is not None}


def projected(path, root, keyframes_only):
    root = deepcopy(root)
    if keyframes_only:
        for track in root.findall("track"):
            for shape in list(track):
                if shape.get("keyframe") == "0":
                    track.remove(shape)
    with stage_xml(path) as temp:
        save_xml(root, temp)
        return {(o["id"], f): o for f, items in enumerate(load(temp, FRAMES, BUFFER)[0]) for o in items}


def footprint_iou(reference, candidate):
    if candidate is None:
        return None
    return 1.0 if reference.equals(candidate) else iou(reference, candidate)


def maintain_xml(package, files):
    backup = OUT / "before"
    backup.mkdir(exist_ok=True)
    optimized = {(r["file"], r["track_id"], int(r["frame"])): r["new_points"]
                 for r in read_csv(RESULTS / "drivable_simplification/audit.csv")}
    reports, changes, probes = [], [], []
    for path in files:
        used = backup / path.name
        if not used.exists():
            shutil.copyfile(path, used)
        before = ET.parse(used).getroot()
        root = deepcopy(before)
        start = len(changes)
        for tid, frames in TARGETS.get(path.name, {}).items():
            for frame in frames:
                shape = root.find(f"track[@id='{tid}']/polyline[@frame='{frame}']")
                old = shape.get("points")
                points = coords(shape)
                tokens = old.split(";")
                new = ";".join(token for i, token in enumerate(tokens)
                               if not i or (points[i] != points[i - 1]).any())
                shape.set("points", new)
                if len(tokens) == len(new.split(";")) or not LineString(points).equals(LineString(coords(shape))):
                    raise ValueError(f"Expected only zero-length segment removal: {path.name}/{tid}/{frame}")
                changes.append(dict(file=path.name, track_id=tid, frame=frame, field="points",
                                    action="REMOVE_CONSECUTIVE_DUPLICATE", before=old, after=new))
        affected = {key: shape for key, (label, shape) in shapes(root).items()
                    if label == "drivable" and shape.get("keyframe") == "0"
                    and (path.name, *key) in optimized}
        if affected:
            stored = projected(path, root, False)
            proxy_before = projected(path, root, True)
            for key, shape in affected.items():
                if shape.get("points") != optimized[path.name, *key]:
                    raise ValueError(f"Optimized geometry does not match audit: {path.name}/{key}")
                shape.set("keyframe", "1")
                changes.append(dict(file=path.name, track_id=key[0], frame=key[1], field="keyframe",
                                    action="PRESERVE_OPTIMIZED_POLYGON_ON_CVAT_IMPORT", before="0", after="1"))
            proxy_after = projected(path, root, True)
            for key, obj in stored.items():
                if obj["label"] != "drivable":
                    continue
                old, new = (table[key]["g"] if key in table else None for table in (proxy_before, proxy_after))
                row = dict(file=path.name, track_id=key[0], frame=key[1], pinned=key in affected,
                           iou_before=footprint_iou(obj["g"], old), iou_after=footprint_iou(obj["g"], new),
                           changed_in_proxy=old is None or new is None or not old.equals(new),
                           method="CVAT keep-keyframes rule + local IAA interpolation proxy")
                if row["pinned"] and (new is None or not obj["g"].equals(new)):
                    raise ValueError("Pinned frame did not retain its stored polygon")
                probes.append(row)
        baseline = projected(path, before, False)
        compared = projected(path, root, False)
        if baseline.keys() != compared.keys() or any(not item["g"].equals(compared[key]["g"])
                                                    or item["attrs"] != compared[key]["attrs"]
                                                    for key, item in baseline.items()):
            raise ValueError(f"Visible geometry, track or attributes changed: {path}")
        with stage_xml(path) as staged:
            if len(changes) != start:
                save_xml(root, staged)
            else:
                shutil.copyfile(used, staged)
            clip = path.name.split("_")[1]
            report = validate(staged, clip, image_sizes(clip, package))
            if report["issues"]:
                raise ValueError(f"{path}: {report['issues']}")
            if sha256(staged) != sha256(path):
                # A rerun must never replace a later, unrelated edit.
                if sha256(path) != sha256(used):
                    raise ValueError(f"Unexpected XML changes since checkpoint: {path}")
                os.replace(staged, path)
        report.update(file=path.as_posix(), frames_with_labels=len({f for _, f in compared}),
                      duplicate_vertices_removed=sum(r["action"] == "REMOVE_CONSECUTIVE_DUPLICATE" for r in changes[start:]),
                      optimized_keyframes_pinned=len(affected))
        reports.append(report)
    write_csv(OUT / "xml_audit.csv", changes, list(changes[0]))
    write_csv(OUT / "interpolation_check.csv", probes, list(probes[0]))
    return reports, probes


def crosswalk_review(package, frames):
    rows = []
    for frame, objects in enumerate(frames["c10", "manh"]):
        for obj in objects:
            if obj["label"] != "crosswalk":
                continue
            tid = obj["id"]
            if tid == "1" and frame >= 16:
                outcome = "VISIBLE_CROSSING_REDRAW"
                note = "Parallel short painted strips become visible. Trace the exposed stripe cluster more tightly and stop at the motorcycle occlusion."
            elif tid == "4" and frame >= 13:
                outcome = "INCORRECT_SCOPE"
                note = "Triangle runs toward the transverse marking beside the left wheel and covers adjacent asphalt. This extent is not supported by individual crosswalk stripes."
            elif tid == "5" and frame >= 17:
                outcome = "INCORRECT_SCOPE"
                note = "Right wedge includes the gap by the curb and the transverse marking. Redraw only any stripe footprint visible past the motorcycle."
            elif tid == "6":
                outcome = PENDING
                note = "Behind the white car, the dark bumper/shadow and nearby transverse line obscure the stripe footprint. Confirm with adjacent frames before drawing."
            elif tid in ("1", "3") and frame >= 10:
                outcome = PENDING
                note = "Possible pale marking among motorcycles and glare. Match the stripe direction in later frames before accepting this extent."
            else:
                outcome = PENDING
                note = "Paint is not distinguishable from reflection, wheel occlusion or the road seam at this location."
            rows.append(dict(clip_id="c10", frame=frame, track_id=tid, status=outcome, observation=note,
                             image=(package / image_path("c10", frame)).as_posix(),
                             overlay=(OUT / "crosswalk" / f"c10_f{frame:02d}.jpg").as_posix()))
    write_csv(OUT / "crosswalk_review.csv", rows, list(rows[0]))
    return Counter(row["status"] for row in rows)


def tracking_review():
    rows = []
    for index, event in enumerate(e for e in read_csv(IAA / "disagreements.csv")
                                  if e["event"].startswith("id_switch_candidate")):
        sign = event["label"] == "traffic_sign"
        rows.append(dict(event, review_status="MATCH_SWAP_DUPLICATE" if sign else "OCCLUSION_FRAGMENTATION",
                         visual_observation=(
                             "Both boxes cover the same physical sign in the overlap frame. The original ID continues after the one-frame competing box."
                             if sign else "Two annotation segments remain visible on opposite sides of the motorcycle. One physical curb-side marking is split; both evaluator events describe the same transition."),
                         overlay=(OUT / "id_switch" / f"{index+1:02d}_compare.jpg").as_posix()))
    write_csv(OUT / "id_switch_review.csv", rows, list(rows[0]))


def lane_review(package, gold):
    path = package / "cvat_export/team_gold/188_c08_team_gold_candidate.xml"
    states = shapes(ET.parse(path).getroot())
    rows = []
    for frame in range(FRAMES):
        ids = [o["id"] for o in gold[frame] if o["label"] == "lane"]
        flags = [f"{tid}:outside={s.get('outside')}/occluded={s.get('occluded')}"
                 for (tid, f), (_, s) in states.items() if tid in ("0", "9") and f == frame]
        gap = frame in (4, 5, 6, 7, 13)
        rows.append(dict(clip_id="c08", frame=frame, gold_tracks=";".join(ids), flags=";".join(flags),
                         visual_observation=("The near segment remains visible left of the bus despite the candidate gap."
                                             if gap else "The near left marking follows the same alignment; the bus masks the far continuation."),
                         identity="SAME_L1_MARKING_SUPPORTED",
                         action="Review visible endpoints and occlusion before merging or filling", review_status=PENDING,
                         overlay=(OUT / "lane" / f"c08_f{frame:02d}.jpg").as_posix()))
    write_csv(OUT / "lane_review.csv", rows, list(rows[0]))


def qc_review(package):
    path = package / "qc2_sheet.csv"
    original = read_csv(path)
    samples = [r for r in original if r["kind"] == "private_sample" and not r["code"]]
    if len(samples) != 60 or len({r["sample_id"] for r in samples}) != 60:
        raise ValueError("Expected the existing 60 QC samples")
    quick_path = OUT / "qc_review.csv"
    saved = {r["sample_id"]: r for r in read_csv(quick_path)} if quick_path.exists() else {}
    loaded, images, grouped, quick = {}, {}, defaultdict(list), []
    for row in samples:
        sid, clip, f = row["sample_id"], row["clip_id"], int(row["frame"])
        src = Path(row["source"])
        if src not in loaded:
            loaded[src] = load(src, FRAMES, BUFFER)[0]
        obj = next(o for o in loaded[src][f] if o["id"] == row["track_id"] and o["label"] == row["label"])
        target = OUT / "qc" / "overlays" / f"{sid}_{clip}_f{f:02d}.jpg"
        title = f"{sid} {clip} f{f:02d} {obj['label']} | track {obj['id']}"
        overlay(target, clip, f, [("Sample", [obj])], title, package)
        with Image.open(target) as im:
            grouped[clip].append((title, im.copy()))
        images[sid] = target
        if row["auto_status"] == "AUTO_FAIL":
            cause = ("c03 XML lacks task label metadata. edge_zone=false is undeclared in the fallback schema; verify the CVAT task schema."
                     if "edge_zone" in row["detail"] else "c03 drivable track 5 frame 1 has a self-intersection at (136, 453).")
        else:
            cause = ""
        previous = saved.get(sid, {})
        if any(previous.get(key) != row[key] for key in ("clip_id", "frame", "label", "track_id")):
            previous = {}
        quick.append(dict(sample_id=sid, clip_id=clip, frame=f, label=obj["label"], track_id=obj["id"],
                          auto_status=row["auto_status"], auto_detail=row["detail"], cause=cause,
                          visual_status=row["review_status"], visual_result=previous.get("visual_result", ""),
                          reviewer_notes=previous.get("reviewer_notes", ""),
                          overlay=target.as_posix(), source_image=(package / image_path(clip, f)).as_posix()))
    for clip, entries in grouped.items():
        contact(OUT / "qc" / f"{clip}_contact.jpg", entries, 3, (450, 225))
    for row in original:
        if row["sample_id"] in images:
            row["evidence"] = images[row["sample_id"]].as_posix()
    write_csv(path, original, list(original[0]))
    write_csv(quick_path, quick, list(quick[0]))
    return Counter(row["auto_status"] for row in samples)


def attribute_report(package):
    v0 = pooled_kappa(package / "cvat_export/round1", "v0", include_agreement=True)
    v1 = pooled_kappa(package / "cvat_export/round2", "v1", include_agreement=True)
    rows = []
    for label, names in ATTR.items():
        for attr in names:
            n0, k0, a0 = v0.get((label, attr), (0, None, None))
            n1, k1, a1 = v1.get((label, attr), (0, None, None))
            rows.append(dict(label=label, attribute=attr, n_v0=n0, agreement_v0=a0, kappa_v0=k0,
                             n_v1=n1, agreement_v1=a1, kappa_v1=k1))
    write_csv(OUT / "attribute_agreement.csv", rows, list(rows[0]))
    lines = ["## Mức khớp thuộc tính và Cohen’s κ", "",
             "| Lớp | Thuộc tính | N v0 | Khớp v0 | κ v0 | N v1 | Khớp v1 | κ v1 |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    for row in rows:
        lines.append("| " + " | ".join(value if isinstance(value, str) else fmt(value) for value in row.values()) + " |")
    lines.extend(["", "Mức khớp là tỷ lệ giá trị giống nhau trong các cặp hình học đã ghép và có đủ thuộc tính. "
                  "κ hiệu chỉnh mức khớp kỳ vọng do phân bố nhãn. Nếu cả hai phía chỉ có một giá trị, κ không xác định dù tỷ lệ khớp là 100%. "
                  "Sửa thuộc tính có thể tăng mức khớp hoặc κ. F1 hình học phụ thuộc class, số nhãn và IoU của hình, nên sửa riêng thuộc tính không làm đổi F1.", "",
                  "[Chi tiết thuộc tính](../results/round2/final_review/attribute_agreement.csv)", ""])
    path = package / "iaa_report.md"
    content = path.read_text(encoding="utf-8")
    left, rest = content.split("## Ba nhóm có F1 thấp nhất mỗi lượt", maxsplit=1)
    start = left.find("## Cohen’s κ theo thuộc tính")
    if start < 0:
        start = left.index(lines[0])
    path.write_text(left[:start] + "\n".join(lines) + "\n## Ba nhóm có F1 thấp nhất mỗi lượt" + rest,
                    encoding="utf-8")


def privacy_report(files, public_copy):
    rows = []
    sensitive = {"email", "username", "url", "path", "bugtracker"}
    email = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
    internal = re.compile(r"(?:[A-Za-z]:[\\/]|file://|https?://|^/[^/])", re.IGNORECASE)
    for path in files:
        root = ET.parse(path).getroot()
        parent = root.find("meta")
        found = Counter()
        for meta in parent.iter():
            for child in list(meta):
                if not list(child) and child.text and (child.tag in sensitive or email.search(child.text)
                                                       or internal.search(child.text)):
                    found[child.tag] += 1
                    if public_copy:
                        meta.remove(child)
        rows.append(dict(file=path.name, **{tag: found[tag] for tag in sorted(sensitive)},
                         other_sensitive_fields=sum(n for tag, n in found.items() if tag not in sensitive)))
        if public_copy:
            destination = OUT / "sanitized_xml" / path.parent.name / path.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            save_xml(root, destination)
            original_tracks = ET.parse(path).getroot().findall("track")
            if list(map(ET.tostring, original_tracks)) != list(map(ET.tostring, root.findall("track"))):
                raise ValueError(f"Metadata cleanup changed annotations: {path.name}")
    write_csv(OUT / "privacy_inventory.csv", rows, list(rows[0]))
    dataset = json.loads((RESULTS / "dataset_audit.json").read_text(encoding="utf-8"))
    save_json(OUT / "privacy_and_sources.json", dict(
        metadata_counts=dict(sum_counter(rows, sorted(sensitive))), public_repo_status="UNVERIFIED",
        visibility_check="Anonymous GitHub repository/API request did not return visibility",
        sanitized_copy_created=public_copy, evidence_privacy="INTERNAL_ONLY_FACES_PLATES_VISIBLE_IN_REVIEWED_IMAGES",
        licence_status={"c05": "UNVERIFIED", "c06": "UNVERIFIED"}, upstream_groups=dataset["duplicate_upstream_groups"],
    ))


def sum_counter(rows, fields):
    return ((field, sum(row[field] for row in rows)) for field in fields)


def main(package, sanitized_copy=False):
    OUT.mkdir(parents=True, exist_ok=True)
    originals = hashes((package / "cvat_export/round1").glob("*.xml"))
    evaluator = sha256(Path("iaa/iaa_video.py"))
    manifest = json.loads((RESULTS / "guideline_manifest.json").read_text(encoding="utf-8"))
    if len(originals) != 14 or originals != manifest["round1_sha256_after"]:
        raise ValueError("Round 1 SHA256 changed")
    files = package_files(package)
    if len(files) != 8:
        raise ValueError("Expected eight XMLs")
    prior_dir = OUT / "iaa_before"
    prior_dir.mkdir(exist_ok=True)
    for name in ("class_summary.csv", "pairwise_metrics.csv", "attribute_kappa.csv", "disagreements.csv"):
        target = prior_dir / name
        if not target.exists():
            shutil.copyfile(IAA / name, target)
    reports, probes = maintain_xml(package, files)
    evaluate(package / "cvat_export/round2", IAA, "v1")
    for saved in prior_dir.glob("*.csv"):
        if read_csv(saved) != read_csv(IAA / saved.name):
            raise ValueError(f"IAA changed after shape-equivalent edits: {saved.name}")
    frames, gold = visuals(package)
    crosswalk = crosswalk_review(package, frames)
    tracking_review()
    lane_review(package, gold)
    qc = qc_review(package)
    attribute_report(package)
    all_xmls = [*(package / "cvat_export/round1").glob("*.xml"), *files]
    privacy_report(all_xmls, sanitized_copy)
    after = hashes((package / "cvat_export/round1").glob("*.xml"))
    if originals != after or sha256(Path("iaa/iaa_video.py")) != evaluator:
        raise ValueError("Round 1 or evaluator changed")
    save_json(OUT / "validation_report.json", dict(
        files=reports, round1_sha256_before=originals, round1_sha256_after=after, output_sha256=hashes(files),
        evaluator_sha256=evaluator, same_iaa=True, qc_seed=42, qc_counts=dict(qc), crosswalk_review=dict(crosswalk),
        cvat_round_trip="UNAVAILABLE_NO_ACCESSIBLE_LOCAL_CVAT",
        interpolation_pinned=sum(row["pinned"] for row in probes),
        pinned_frames_with_drift_before=sum(row["pinned"] and row["iou_before"] != 1 for row in probes),
        unpinned_frames_changed_in_proxy=sum(not row["pinned"] and row["changed_in_proxy"] for row in probes),
    ))


if __name__ == "__main__":
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=Path("Nộp"))
    parser.add_argument("--sanitized-copy", action="store_true", help="Write separate XML copies with metadata identifiers removed")
    args = parser.parse_args()
    main(args.package, args.sanitized_copy)
