"""Sample the private clips and audit the official Lab Day 20 QC checks."""

import hashlib
import json
import os
import random
import re
from collections import Counter, defaultdict, deque
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from shapely.geometry import LineString

from round2_common import (
    BUFFER, CLIPS, FRAMES, OVERLAP, PENDING, RESULTS, ROOT, ROUND1, ROUND2, SEED, Image,
    image_path, image_sizes, load, overlay, read_csv, save_json, sha256, validate, write_csv, xml_path,
)

QC_FIELDS = ["kind", "sample_id", "clip_id", "frame", "label", "track_id", "source", "code",
             "severity", "auto_status", "review_status", "detail", "evidence", "review_reference", "review_note"]
QCV = {"QCV-21": "major", "QCV-22": "major", "QCV-23": "minor", "QCV-24": "major"}
PRIVATE = tuple(clip for clip in CLIPS if clip not in OVERLAP)


def qc_row(kind, clip, code, severity, status, detail, **values):
    row = dict.fromkeys(QC_FIELDS, "")
    row.update(kind=kind, clip_id=clip, code=code, severity=severity, auto_status=status, detail=detail)
    row.update(values)
    return row


def source_key(url):
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return ""
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return ""
    host = parsed.hostname.lower()
    if host in ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"):
        video_id = parsed.path.strip("/") if host == "youtu.be" else parse_qs(parsed.query).get("v", [""])[0]
        return f"youtube:{video_id}" if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) else ""
    return parsed._replace(fragment="").geturl()


def audit_dataset(package=Path(".")):
    source_csv = package / "sources.csv"
    sources = defaultdict(list)
    for row in read_csv(source_csv):
        sources[row["clip_id"]].append(row)
    frame_root = package / "frames"
    folders = {p.name for p in frame_root.iterdir() if p.is_dir()}
    sizes, fingerprints, upstream, raw_groups = {}, defaultdict(list), defaultdict(list), defaultdict(list)
    evidence, rows = [], []
    for clip in sorted(set(CLIPS) | folders | set(sources)):
        found = sources[clip]
        local = Path("raw") / f"{clip}_source.json"
        sidecar = json.loads(local.read_text(encoding="utf-8-sig")) if local.exists() else {}
        row = found[0] if len(found) == 1 else {}
        url = row.get("url_or_owner", "")
        license_text = row.get("licence_or_consent", "")
        source_type = row.get("source_type", "")
        key = source_key(url)
        if key:
            upstream[key].append(clip)
        path = Path("raw") / row.get("video_file", "")
        raw_hash = sha256(path) if path.is_file() else ""
        if raw_hash:
            raw_groups[raw_hash].append(clip)
        problems = []
        if len(found) != 1:
            problems.append(f"{len(found)} source CSV rows")
        if not url or not license_text or license_text.upper() in ("UNKNOWN", "UNVERIFIED"):
            problems.append("missing URL/owner or licence/consent evidence")
        if source_type not in ("tu_quay", "dashcam_nguoi_than", "creative_commons"):
            problems.append(f"source type requires verification: {source_type or 'missing'}")
        if source_type == "creative_commons" and not key:
            problems.append("invalid source URL")
        if not raw_hash:
            problems.append("local video missing")
        if sidecar:
            if sidecar.get("source") != url or sidecar.get("license") != license_text:
                problems.append("raw source metadata differs from sources.csv")
            if sidecar.get("video_file") != row.get("video_file") or sidecar.get("clip_id") != clip:
                problems.append("raw source metadata file or clip ID differs")
            if sidecar.get("frame_count") != FRAMES or sidecar.get("duration_seconds") != 4:
                problems.append("raw source metadata frame count or duration differs")
            start = row.get("start_time", "")
            if not re.fullmatch(r"\d{2}:[0-5]\d:[0-5]\d", start):
                problems.append("invalid source start time")
            elif sum(int(value) * scale for value, scale in zip(start.split(":"), (3600, 60, 1))) != sidecar.get("start_time_seconds"):
                problems.append("start time differs from raw source metadata")
        else:
            problems.append("local source metadata missing")
        expected_overlap = "yes" if clip in OVERLAP else "no"
        if row.get("overlap") != expected_overlap:
            problems.append("overlap flag differs from evaluation configuration")
        rows.append(qc_row("dataset", clip, "QCD-25", "severe", "AUTO_FAIL" if problems else "AUTO_PASS",
                           "; ".join(problems) if problems else "Local source record and raw metadata agree",
                           source=url, evidence=str(local), review_status=PENDING))
        rows.append(qc_row("dataset", clip, "QCD-26", "major", "", "Review faces, plates and GPS before sharing",
                           evidence=(frame_root / clip).as_posix(), review_status=PENDING))
        expected = {image_path(clip, frame).name for frame in range(FRAMES)}
        files = sorted(p for p in (frame_root / clip).glob("*") if p.is_file())
        actual = {p.name for p in files}
        frame_problems = [f"missing {name}" for name in sorted(expected - actual)]
        frame_problems += [f"unexpected {name}" for name in sorted(actual - expected)]
        sizes[clip] = Counter()
        for frame in files:
            try:
                with Image.open(frame) as image:
                    rgb = image.convert("RGB")
                    sizes[clip][f"{rgb.width}x{rgb.height}"] += 1
                    digest = hashlib.sha256(f"{rgb.width}x{rgb.height}:".encode() + rgb.tobytes()).hexdigest()
                    fingerprints[digest].append(frame.as_posix())
                    if image.format != "JPEG" or rgb.width != 1280 or rgb.height <= 0 or rgb.height % 2:
                        frame_problems.append(f"{frame.name}: {image.format} {rgb.size}")
            except OSError as error:
                frame_problems.append(f"{frame.name}: {error}")
        if len(sizes[clip]) > 1:
            frame_problems.append("image sizes vary within clip")
        rows.append(qc_row("dataset", clip, "QCD-27", "minor", "AUTO_FAIL" if frame_problems else "AUTO_PASS",
                           "; ".join(frame_problems) if frame_problems else f"{len(files)} JPEGs, contiguous 001–020",
                           evidence=(frame_root / clip).as_posix()))
        evidence.append(dict(clip_id=clip, frame_files=len(files), dimensions=dict(sizes[clip]), source=url,
                             source_type=source_type, source_key=key, declared_licence=license_text,
                             raw_video=path.as_posix(), raw_sha256=raw_hash, sidecar=sidecar,
                             licence_review=PENDING, privacy_review=PENDING))
    duplicates = [paths for paths in fingerprints.values() if len(paths) > 1]
    for paths in duplicates:
        rows.append(qc_row("dataset", "", "QCD-27", "minor", "AUTO_FAIL", "Identical decoded RGB frames",
                           evidence="; ".join(paths)))
    for clip in sorted(folders ^ set(CLIPS)):
        rows.append(qc_row("dataset", clip, "QCD-27", "minor", "AUTO_FAIL", "Unexpected or missing clip folder"))
    source_duplicates = [clips for clips in upstream.values() if len(clips) > 1]
    for clips in source_duplicates:
        rows.append(qc_row("dataset", ";".join(clips), "", "", "AUTO_FAIL",
                           "Lab §3 requires one clip per distinct original video", evidence=source_csv.as_posix()))
    return rows, dict(actual_clip_count=len(folders), frame_count=sum(sum(v.values()) for v in sizes.values()),
                      clips=evidence, duplicates_rgb=duplicates, unique_upstream_urls=len(upstream),
                      duplicate_upstream_groups=source_duplicates,
                      identical_local_videos=[clips for clips in raw_groups.values() if len(clips) > 1],
                      qcd25_local_flags=[r["clip_id"] for r in rows if r["code"] == "QCD-25" and r["auto_status"] == "AUTO_FAIL"])


def select_samples(package=Path(".")):
    groups = defaultdict(list)
    missing, sources, reports = [], {}, []
    for clip in PRIVATE:
        candidates = sorted((package / ROUND2).glob(f"188_{clip}_*_v1.xml")) or sorted(
            (package / ROUND1).glob(f"188_{clip}_*_v0.xml"))
        if len(candidates) != 1:
            missing.append(dict(clip_id=clip, issue=f"expected one private source XML; found {len(candidates)}"))
            continue
        path = candidates[0]
        try:
            frames, _, _ = load(path, FRAMES, BUFFER)
            report = validate(path, clip, image_sizes(clip, package))
        except (ValueError, OSError) as error:
            missing.append(dict(clip_id=clip, issue=str(error)))
            continue
        reports.append(report)
        sources[clip] = path
        for frame, objects in enumerate(frames):
            for obj in objects:
                groups[clip, obj["label"]].append((clip, frame, obj))
    randomizer = random.Random(SEED)
    keys = sorted(groups)
    randomizer.shuffle(keys)
    for items in groups.values():
        randomizer.shuffle(items)
    visits = deque(keys)
    samples = []
    while visits and len(samples) < 60:
        key = visits.popleft()
        samples.append(groups[key].pop())
        if groups[key]:
            visits.append(key)
    return samples, sources, missing, reports


def tracking_queue(package=Path(".")):
    rows = []
    for event in read_csv("results/iaa_v1/disagreements.csv"):
        kind = event["event"]
        if not kind.startswith(("id_switch_candidate", "flicker_candidate")):
            continue
        code = "QCV-22" if kind == "flicker_candidate" else "QCV-21"
        clip, frame, label = event["clip"], int(event["frame"]), event["label"]
        references = "; ".join(f"{a}:{t}" for a, t in ((event["a"], event["id_a"]), (event["b"], event["id_b"])) if a)
        evidence = "; ".join(f"results/round2/overlays/gold/{clip}_f{f:02d}_{label}.jpg" for f in (frame - 1, frame))
        rows.append(qc_row("overlap_tracking", clip, code, QCV[code], "",
                           f"{kind}: {event['detail']}; {references}", frame=frame, label=label,
                           track_id=references, evidence=evidence, review_status=PENDING))
    for clip in OVERLAP:
        for path in sorted((package / ROUND2).glob(f"188_{clip}_*_v1.xml")):
            frames, _, _ = load(path, FRAMES, BUFFER)
            name = path.stem.split("_")[2]
            histories = defaultdict(list)
            previous = {}
            for frame, objects in enumerate(frames):
                current = {obj["id"]: obj for obj in objects}
                for tid, obj in current.items():
                    label = obj["label"]
                    histories[tid].append((frame, label))
                    if tid not in previous or label not in ("lane", "drivable"):
                        continue
                    points = obj["p"]
                    old = previous[tid]["p"]
                    if label == "drivable":
                        points = [*points, points[0]]
                        old = [*old, old[0]]
                    distance = LineString(old).hausdorff_distance(LineString(points))
                    if distance > 10:
                        evidence = "; ".join(f"results/round2/overlays/gold/{clip}_f{f:02d}_{label}.jpg"
                                             for f in (frame - 1, frame))
                        rows.append(qc_row(
                            "overlap_tracking", clip, "QCV-23", "minor", "",
                            f"Boundary Hausdorff {distance:.2f} px; verify motion and geometry on the images",
                            source=path.as_posix(), frame=frame, label=label, track_id=tid,
                            review_status=PENDING, evidence=evidence))
                previous = current
            for tid, history in histories.items():
                visible = [frame for frame, _ in history]
                label = history[0][1]
                boundaries = {visible[0], visible[-1]}
                for start, end in zip(visible, visible[1:]):
                    if end - start > 1:
                        boundaries.update((start, end))
                evidence = "; ".join(f"results/round2/overlays/gold/{clip}_f{f:02d}_{label}.jpg"
                                     for f in sorted(boundaries))
                rows.append(qc_row(
                    "overlap_tracking", clip, "QCV-24", "major", "",
                    f"{name} visible frames {','.join(map(str, visible))}; inspect entry, exit and occlusion",
                    source=path.as_posix(), frame=visible[0], label=label, track_id=tid,
                    review_status=PENDING, evidence=evidence))
    return rows


def main(package=Path(".")):
    RESULTS.mkdir(parents=True, exist_ok=True)
    data_rows, data = audit_dataset(package)
    samples, sources, missing, reports = select_samples(package)
    issues = {r["clip"]: r["issues"] for r in reports}
    rows = []
    for index, (clip, frame, obj) in enumerate(samples, start=1):
        sample_id = f"QC-{index:03d}"
        path = RESULTS / "overlays" / "qc" / f"{sample_id}_{clip}_f{frame:02d}.jpg"
        source = sources[clip]
        overlay(path, clip, frame, [(source.stem.split("_")[2], [obj])], f"{sample_id} | {obj['label']}", package)
        problems = [r["detail"] for r in issues[clip] if r["track_id"] in ("", obj["id"])
                    and r["frame"] in (None, frame)]
        row = qc_row("private_sample", clip, "", "", "AUTO_FAIL" if problems else "AUTO_PASS",
                     "; ".join(problems) if problems else "Automated CVAT structure check for sampled object",
                     sample_id=sample_id, frame=frame, label=obj["label"], track_id=obj["id"],
                     source=source.as_posix(), evidence=path.as_posix(), review_status=PENDING)
        rows.append(row)
        for code, severity in QCV.items():
            if code == "QCV-23" and obj["label"] not in ("lane", "drivable"):
                continue
            rows.append(dict(row, code=code, severity=severity, auto_status="", detail="Review original and adjacent frames"))
    for entry in missing:
        rows.append(qc_row("private_input", entry["clip_id"], "", "", "AUTO_FAIL", entry["issue"], review_status=PENDING))
    tracking = tracking_queue(package) if Path("results/iaa_v1/disagreements.csv").exists() else []
    write_csv(package / "qc2_sheet.csv", rows + data_rows + tracking, QC_FIELDS)
    write_csv(RESULTS / "tracking_review.csv", tracking, QC_FIELDS)
    save_json(RESULTS / "dataset_audit.json", data)
    save_json(RESULTS / "qc_summary.json", dict(
        seed=SEED, label_samples=len(samples), samples_by_clip=dict(Counter(c for c, _, _ in samples)),
        samples_by_class=dict(Counter(o["label"] for _, _, o in samples)), missing_inputs=missing,
        source_files=sorted(p.as_posix() for p in sources.values()), confirmed_samples=0,
        tracking_counts=dict(Counter(r["code"] for r in tracking)),
        qc1_qc2_legacy_status="Official QC1-01…12 and QC2-13…20 definitions not in the Lab HTML",
    ))
    path = RESULTS / "validation_report.json"
    validations = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    validations["private_qc_sources"] = reports
    save_json(path, validations)


if __name__ == "__main__":
    os.chdir(ROOT)
    main()
