"""Apply visually supported edits to the post-simplification checkpoint."""

import argparse
import json
import os
import shutil
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from shapely import get_parts, make_valid
from shapely.geometry import Polygon

import build_team_gold
import qc_round2
from round2_common import (
    ANNOTATORS, BUFFER, FRAMES, OVERLAP, PENDING, RESULTS, ROOT, ROUND1, ROUND2,
    coords, hashes, image_path, image_sizes, load, point_string, read_csv, save_json,
    sha256, validate, write_csv, xml_path,
)
from round2_refine import save_xml, stage_xml
from run_round2 import V0, V1, compare, evaluate, fmt, metrics

AFTER_OPTIMIZATION = Path("results/iaa_v1_after_optimization")
CHECKPOINT = RESULTS / "guideline_baseline"
EVIDENCE = RESULTS / "overlays/guideline"

REVIEWS = [
    ("EC01", "c08", "drivable", "0,3,5,9,13,16,19", "mai:8;9;10 / manh:2 / thuong:0;3;4",
     "Bus and motorcycles interrupt the visible road boundary. Compare the center direct corridor with the broad track 2. Separate both side corridors and exclude occupied pavement.", "ec01_ec03.jpg"),
    ("EC02", "c10", "crosswalk", "6,8,10,13,15,16,17,18,19", "manh:1;2;3;4;5;6",
     "Several striped segments become visible between vehicles late in the clip. Identify the first frame with distinct stripes and group neighboring visible stripes; exclude the transverse stop marking and the parts hidden by vehicles.", "ec02.jpg"),
    ("EC02", "c10", "crosswalk", "19", "manh:5",
     "Retained the dominant contour on the right-side marking and removed the 1 px² detached sliver. Review its extent beside the motorcycle and curb.", "c10_raw_f19.jpg"),
    ("EC02", "c10", "crosswalk", "16,17,18,19", "manh:6",
     "Frame 16 is partially hidden by the rear of the white car. Its two tiny disconnected slivers do not establish a visible crossing there. The track starts at frame 17 after review of frame 16; verify the extent in 17–19.", "c10_raw_f16.jpg"),
    ("EC03", "c08", "lane", "0,3,5,9,13,16,19", "mai:11 / manh:0;1 / thuong:1",
     "Compare the trace left of the bus against the exposed marking. Stop at the occlusion boundary and verify which lane segment reappears at later frames.", "ec01_ec03.jpg"),
    ("EC04", "c10", "traffic_light", "0–19", "mai:0 / manh:11 / thuong:3",
     "Green is visible across the track. Scope of the separately luminous upper display versus the lower signal head still needs a decision before adjusting the box.", "c10_traffic_light_mai0_track.jpg"),
    ("EC05", "c08", "traffic_sign", "0,11,16,19", "mai:0 / manh:5 / thuong:7",
     "Directional board with a right-pointing silhouette and multiple destination lines. Classed as information; review box scope during occlusions.", "c08_traffic_sign_mai0_track.jpg"),
    ("EC05", "c08", "traffic_sign", "0", "mai:1 / manh:3 / thuong:6",
     "White P on blue parking sign supports information. Review the cut-off edge against the source if adjusting the box.", "c08_traffic_sign_mai1_track.jpg"),
    ("EC05", "c08", "traffic_sign", "0,11,16,19", "mai:2 / manh:6 / thuong:8",
     "The face is partly covered by branches and its symbol cannot be distinguished reliably. Verify the sign function before setting group.", "c08_traffic_sign_mai2_track.jpg"),
    ("EC05", "c10", "traffic_sign", "0–19", "mai:6 / manh:13 / thuong:6",
     "Red-bordered circle with a barred right-turn arrow supports prohibitory. Keep the nearby blue plate separate.", "c10_traffic_sign_mai6_track.jpg"),
]


def apply_attribute(root, tid, attr, old, new):
    track = root.find(f"track[@id='{tid}']")
    for container in (track, *track.findall("box")):
        for node in container.findall(f"attribute[@name='{attr}']"):
            if node.text == old:
                node.text = new
                yield container.get("frame", "")


def refine(package):
    audit, reports = [], []
    for clip in OVERLAP:
        for author in ANNOTATORS:
            destination = xml_path(package / ROUND2, clip, author, "v1")
            source = CHECKPOINT / destination.name
            root = ET.parse(source).getroot()
            start = len(audit)

            def record(case, track, frame, action, old, new, proof):
                audit.append(dict(case_id=case, clip_id=clip, source=destination.as_posix(), track_id=track,
                                  frame=frame, action=action, old_value=old, new_value=new,
                                  evidence=(EVIDENCE / proof).as_posix(), status="APPLIED_IMAGE_EVIDENCE"))

            choices = {
                ("c08", "mai"): [("EC05", "0", "group", "other", "information", "c08_traffic_sign_mai0_track.jpg"),
                                 ("EC05", "1", "group", "other", "information", "c08_traffic_sign_mai1_track.jpg")],
                ("c10", "mai"): [("EC04", "0", "color", "unknown", "green", "c10_traffic_light_mai0_track.jpg"),
                                 ("EC05", "6", "group", "other", "prohibitory", "c10_traffic_sign_mai6_track.jpg")],
            }
            for case, track, attr, old, new, proof in choices.get((clip, author), ()):
                for frame in apply_attribute(root, track, attr, old, new):
                    record(case, track, frame, f"SET_{attr.upper()}", old, new, proof)
            if (clip, author) == ("c10", "manh"):
                track = root.find("track[@id='5']")
                shape = track.find("polygon[@frame='19']")
                old = shape.get("points")
                repaired = make_valid(Polygon(coords(shape)))
                parts = [g for part in get_parts(repaired) for g in get_parts(part) if g.geom_type == "Polygon"]
                if sorted(g.area for g in parts) != [1.0, 1474.5]:
                    raise ValueError("EC02 track 5 does not match the inspected geometry")
                main = max(parts, key=lambda g: g.area)
                shape.set("points", point_string(list(main.exterior.coords)[:-1]))
                record("EC02", "5", 19, "REMOVE_DETACHED_SLIVER", old, shape.get("points"), "c10_raw_f19.jpg")
                track = root.find("track[@id='6']")
                shape = track.find("polygon[@frame='16']")
                if shape is not list(track)[0]:
                    raise ValueError("EC02 track 6 frame 16 is not the reviewed first shape")
                track.remove(shape)
                record("EC02", "6", 16, "DEFER_OCCLUDED_ENTRY", shape.get("points"), "", "c10_raw_f16.jpg")

            sizes = image_sizes(clip, package)
            with stage_xml(destination) as staged:
                if len(audit) != start:
                    save_xml(root, staged)
                else:
                    shutil.copyfile(source, staged)
                report = validate(staged, clip, sizes)
                if report["issues"]:
                    raise ValueError(f"{destination}: {report['issues']}")
                if sha256(staged) != sha256(destination):
                    os.replace(staged, destination)
            frames = load(destination, FRAMES, BUFFER)[0]
            report.update(file=destination.as_posix(),
                          frames_with_labels=[i for i, objects in enumerate(frames) if objects],
                          visible_by_class=dict(Counter(o["label"] for objects in frames for o in objects)))
            reports.append(report)
    return audit, reports


def focused_queue(package):
    rows = []
    for case, clip, label, frames, tracks, propose, evidence in REVIEWS:
        first = int(frames.replace("–", ",").split(",")[0])
        visual = RESULTS / "overlays/gold" / f"{clip}_f{first:02d}_{label}.jpg"
        status = "REVIEW_SCOPE_AFTER_EDIT" if any(fragment in propose for fragment in (
            "Retained", "track starts", "Green is visible", "Classed as", "supports information", "supports prohibitory"
        )) else PENDING
        rows.append(dict(edge_case_id=case, clip_id=clip, frame=first, frame_range=frames, label=label,
                         tracks=tracks, proposal=propose, source_image=(package / image_path(clip, first)).as_posix(),
                         overlay=visual.as_posix(), visual_evidence=(EVIDENCE / evidence).as_posix(), review_status=status))
    write_csv(RESULTS / "focused_review_queue.csv", rows, list(rows[0]))
    return rows


def compare_three(package):
    report = package / "iaa_report.md"
    compare(package / ROUND1, package / ROUND2, report)
    a, b, c = [metrics(stage) for stage in (V0, AFTER_OPTIMIZATION, V1)]
    rows = [(f"F1 {label}", a[0][label]["f1"], b[0][label]["f1"], c[0][label]["f1"]) for label in a[0]]
    rows.extend((key, val, b[1][key], c[1][key]) for key, val in a[1].items())
    write_csv(Path("results/iaa_three_stages.csv"), [
        dict(metric=key, v0=v0, after_geometry=geometry, after_guideline=guideline)
        for key, v0, geometry, guideline in rows], ["metric", "v0", "after_geometry", "after_guideline"])
    heading, body = report.read_text(encoding="utf-8").split("\n\n", 1)
    table = ["## Ba mốc đánh giá", "", "| Chỉ số | Round 1 v0 | Round 2 sau tối ưu | Round 2 sau hiệu chỉnh |",
             "|---|---:|---:|---:|"]
    table.extend(f"| {key} | {fmt(v0)} | {fmt(geometry)} | {fmt(guideline)} |" for key, v0, geometry, guideline in rows)
    table.extend(["", "Đây là các bản hiệu chỉnh có hỗ trợ công cụ. Nhãn dùng chung cho ứng viên Team-gold không tham gia phép đo IAA.", "",
                  "[CSV ba mốc](../results/iaa_three_stages.csv) · [Evaluator sau tối ưu hình học](../results/iaa_v1_after_optimization/iaa_report.md)", ""])
    body = body.replace("/round2/review_queue.csv", "/round2/focused_review_queue.csv")
    report.write_text(heading + "\n\n" + "\n".join(table) + "\n" + body, encoding="utf-8")


def main(package):
    originals = hashes((package / ROUND1).glob("*.xml"))
    simplification = json.loads((RESULTS / "drivable_simplification/summary.json").read_text(encoding="utf-8"))
    expected = {Path(path).name: digest for path, digest in simplification["round1_sha256_after"].items()}
    if {Path(path).name: digest for path, digest in originals.items()} != expected:
        raise ValueError("Round 1 integrity mismatch")
    evaluator = sha256(Path("iaa/iaa_video.py"))
    CHECKPOINT.mkdir(parents=True, exist_ok=True)
    AFTER_OPTIMIZATION.mkdir(parents=True, exist_ok=True)
    checkpoint_ready = (AFTER_OPTIMIZATION / "class_summary.csv").exists()
    if not checkpoint_ready:
        if metrics(V1)[0]["drivable"]["f1"] != 120 / 202:
            raise ValueError("Existing IAA v1 is not the post-optimization checkpoint")
        for item in V1.iterdir():
            shutil.copyfile(item, AFTER_OPTIMIZATION / item.name)
    prior_path = RESULTS / "guideline_manifest.json"
    known = json.loads(prior_path.read_text(encoding="utf-8"))["round2_sha256"] if prior_path.exists() else {}
    for path in (package / ROUND2).glob("*.xml"):
        source = CHECKPOINT / path.name
        digest = next(h for p, h in simplification["output_sha256"].items() if Path(p).name == path.name)
        if sha256(path) not in (digest, known.get(path.as_posix())):
            raise ValueError(f"{path} differs from its recorded checkpoint or prior reviewed export")
        if not source.exists():
            shutil.copyfile(path, source)
        if sha256(source) != digest:
            raise ValueError(f"Post-optimization checkpoint mismatch: {source}")
    audit, reports = refine(package)
    evaluate(package / ROUND2, V1, "v1")
    events = read_csv(V1 / "disagreements.csv")
    tracking = [row for row in events if row["event"].startswith(("id_switch_candidate", "flicker_candidate"))]
    for report in reports:
        name = Path(report["file"]).stem.split("_")[2]
        relevant = [e for e in tracking if e["clip"] == report["clip"]]
        report["id_switch_candidates"] = sum(
            (e["event"] == "id_switch_candidate_a" and e["a"] == name)
            or (e["event"] == "id_switch_candidate_b" and e["b"] == name) for e in relevant)
        report["flicker_candidates"] = sum(e["event"] == "flicker_candidate" and e["a"] == name for e in relevant)
    validation_path = RESULTS / "validation_report.json"
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    validation["round2"] = reports
    save_json(validation_path, validation)
    build_team_gold.main(package)
    qc_round2.main(package)
    rows = focused_queue(package)
    edge_path = package / "edge_cases.csv"
    edge_rows = read_csv(edge_path)
    counts = Counter(r["case_id"] for r in audit)
    for item in edge_rows:
        case = item["edge_case_id"]
        item["reviewed_change_count"] = counts[case]
        item["current_review_status"] = "PARTIALLY_RESOLVED" if counts[case] else PENDING
        item["focused_review_queue"] = "../results/round2/focused_review_queue.csv"
    write_csv(edge_path, edge_rows, list(edge_rows[0]))
    write_csv(RESULTS / "guideline_change_log.csv", audit, list(audit[0]))
    current_review = RESULTS / "guideline_disagreements.csv"
    for event in events:
        event["source_image"] = (package / image_path(event["clip"], int(event["frame"]))).as_posix()
        event["overlay"] = (RESULTS / "overlays/gold" / f"{event['clip']}_f{int(event['frame']):02d}_{event['label']}.jpg").as_posix()
        event["review_status"] = PENDING
    write_csv(current_review, events, list(events[0]))
    compare_three(package)
    after = hashes((package / ROUND1).glob("*.xml"))
    if after != originals or evaluator != sha256(Path("iaa/iaa_video.py")):
        raise RuntimeError("Round 1 or evaluator changed")
    save_json(prior_path, dict(round1_sha256_before=originals, round1_sha256_after=after,
                              evaluator_sha256=evaluator, focus_items=len(rows),
                              round2_sha256=hashes((package / ROUND2).glob("*.xml")),
                              input_after_optimization_sha256=hashes(CHECKPOINT.glob("*.xml")),
                              gold_sha256=hashes((package / build_team_gold.GOLD).glob("*_candidate.xml"))))


if __name__ == "__main__":
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=Path("Nộp"))
    main(parser.parse_args().package)
