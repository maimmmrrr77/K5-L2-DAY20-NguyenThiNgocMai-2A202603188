"""Export source-traceable Round 2 candidates and local review evidence."""

import argparse
import json
import os
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from shapely import make_valid
from shapely.geometry import Polygon

from round2_common import (
    ANNOTATORS, BUFFER, FLAGS, FRAMES, IOU, OVERLAP, PENDING, RESULTS, ROOT, SEED,
    ROUND1, ROUND2, coords, hashes, image_path, image_sizes, load, overlay, point_string,
    read_csv, save_json, schema, sha256, validate, write_csv, xml_path,
)

BASELINE = Path("results/iaa_v0")
AUDIT_FIELDS = ["clip_id", "source_annotation", "track_id", "frame", "label", "action",
                "old_value", "new_value", "guideline_rule", "evidence", "review_status"]
RULES = {
    "lane": ("§2 Lane", "Review visible centerline, endpoints and occlusion"),
    "drivable": ("§2 Drivable", "Review direct and alternative boundaries and obstacle exclusions"),
    "traffic_light": ("§2 Traffic light", "Review box and visible state across neighboring frames"),
    "traffic_sign": ("§2 Traffic sign", "Review sign face and functional group"),
    "crosswalk": ("§2 Crosswalk", "Review visible crossing and polygon extent as one cluster"),
}


def audit_row(path, clip, track, shape, action, old, new, rule, evidence, status):
    return dict(clip_id=clip, source_annotation=path.as_posix(), track_id=track.get("id"),
                frame=int(shape.get("frame")), label=track.get("label"), action=action,
                old_value=old, new_value=new, guideline_rule=rule, evidence=evidence, review_status=status)


def save_xml(root, path):
    root = ET.fromstring(ET.tostring(root, encoding="utf-8"))
    ET.indent(root, space="  ")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


@contextmanager
def stage_xml(destination):
    # Create the file directly in the output folder so it inherits the folder's Windows ACL.
    staged = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
    staged.touch(exist_ok=False)
    try:
        yield staged
    finally:
        staged.unlink(missing_ok=True)


def footprint_repair(track, shape):
    """Remove a zero-area retraced edge only if no evaluated in-between frame uses it."""
    polygon = Polygon(coords(shape))
    if polygon.is_valid:
        return None
    repaired = make_valid(polygon)
    if repaired.geom_type != "GeometryCollection":
        return None
    parts = list(repaired.geoms)
    surfaces = [part for part in parts if part.area > 0]
    if len(surfaces) != 1 or surfaces[0].geom_type != "Polygon" or surfaces[0].interiors:
        return None
    shapes = track.findall("polygon")
    index = shapes.index(shape)
    frame = int(shape.get("frame"))
    if index and shapes[index - 1].get("outside") == "0" and frame - int(shapes[index - 1].get("frame")) > 1:
        return None
    if shape.get("outside") == "0" and index + 1 < len(shapes) and int(shapes[index + 1].get("frame")) - frame > 1:
        return None
    return point_string(list(surfaces[0].exterior.coords)[:-1])


def refine(source, destination, clip, sizes, decisions):
    root = ET.parse(source).getroot()
    audit = []
    for track in root.findall("track"):
        for shape in track.findall("polygon"):
            old = shape.get("points")
            new = footprint_repair(track, shape)
            if new is None:
                continue
            shape.set("points", new)
            frame = int(shape.get("frame"))
            audit.append(audit_row(
                source, clip, track, shape, "REMOVE_ZERO_AREA_RETRACE", old, new,
                "Task 6 XML geometry validity",
                f"{image_path(clip, frame).as_posix()} | unique polygon from make_valid; only zero-area remnants",
                "AUTO_PASS",
            ))
    # Stage the file and validate explicit corrections before replacing a previous candidate.
    with stage_xml(destination) as staged:
        save_xml(root, staged)
        before_edits = validate(staged, clip, sizes)
        before_frames = load(source, FRAMES, BUFFER)[0]
        repaired_frames = load(staged, FRAMES, BUFFER)[0]
        for original, repaired in zip(before_frames, repaired_frames, strict=True):
            original = {(o["label"], o["id"]): o for o in original}
            repaired = {(o["label"], o["id"]): o for o in repaired}
            if original.keys() != repaired.keys() or any(
                obj["attrs"] != repaired[key]["attrs"] or obj["g"].symmetric_difference(repaired[key]["g"]).area > 1e-8
                for key, obj in original.items()
            ):
                raise ValueError(f"{source}: technical repair changed evaluated footprint or labels")
        for edit in decisions:
            track = next(t for t in root.findall("track") if t.get("id") == str(edit["track_id"]))
            shape = next(e for e in track if e.get("frame") == str(edit["frame"]))
            label = track.get("label")
            if label != edit["label"]:
                raise ValueError(f"{source}: decision refers to a different class")
            for field, value in edit["changes"].items():
                if field.startswith("attribute:"):
                    name = field.removeprefix("attribute:")
                    choices, _ = schema(root)[label][name]
                    if value not in choices:
                        raise ValueError(f"{source}: invalid {name}={value}")
                    node = shape.find(f"attribute[@name='{name}']")
                    if node is None:
                        node = ET.SubElement(shape, "attribute", name=name)
                    old, node.text = node.text, value
                elif field in {*FLAGS, "points", "xtl", "ytl", "xbr", "ybr"} and field in shape.attrib:
                    old = shape.get(field)
                    shape.set(field, str(value))
                else:
                    raise ValueError(f"{source}: unsupported field {field}")
                audit.append(audit_row(source, clip, track, shape, f"REVIEWED_EDIT:{field}", old, value,
                                       edit["guideline_rule"], f"{edit['evidence']} | {edit['review_reference']}",
                                       "APPLIED_REVIEW_DECISION"))
        save_xml(root, staged)
        report = validate(staged, clip, sizes)
        new_issues = [issue for issue in report["issues"] if issue not in before_edits["issues"]]
        if new_issues:
            raise ValueError(f"{source}: reviewed edit introduces validation issues: {new_issues}")
        os.replace(staged, destination)
    report["file"] = destination.as_posix()
    return audit, report


def describe(objects):
    return [dict(track_id=o["id"], attributes=o["attrs"]) for o in objects]


def review_queue(edges, annotations, validation):
    disagreements = read_csv(BASELINE / "disagreements.csv")
    priority = {(r["clip_id"], int(r["frame"]), r["label"]) for r in edges}
    jobs = [(edge["edge_case_id"], edge["clip_id"], int(edge["frame"]), edge["label"], edge) for edge in edges]
    for report in validation:
        clip = report["clip"]
        annotator = Path(report["file"]).stem.split("_")[2]
        for issue in report["issues"]:
            if issue["frame"] in range(FRAMES) and issue["label"] in RULES:
                jobs.append(("", clip, issue["frame"], issue["label"],
                             dict(a=annotator, id_a=issue["track_id"], event="validation_issue", detail=issue["detail"])))
    jobs += [("", e["clip"], int(e["frame"]), e["label"], e) for e in disagreements]
    rows, rendered = [], set()
    for case, clip, frame, label, item in jobs:
        rule, proposal = RULES[label]
        visual = RESULTS / "overlays" / "overlap" / f"{clip}_f{frame:02d}_{label}.jpg"
        groups = [(name, [o for o in annotations[clip, name][frame] if o["label"] == label])
                  for name in ANNOTATORS]
        if visual not in rendered:
            overlay(visual, clip, frame, groups, label)
            rendered.add(visual)
        a = item.get("annotator_a", item.get("a", ""))
        b = item.get("annotator_b", item.get("b", ""))
        aid = item.get("track_a", item.get("id_a", ""))
        bid = item.get("track_b", item.get("id_b", ""))
        values = {name: describe([o for o in objects if o["id"] in ids.split(";")])
                  for name, ids in ((a, aid), (b, bid)) if name
                  for author, objects in groups if author == name}
        urgent = item.get("event") == "validation_issue" or (clip, frame, label) in priority
        rows.append(dict(
            edge_case_id=case, priority=1 if case else 2 if urgent else 3,
            clip_id=clip, frame=frame, label=label, annotator_a=a, annotator_b=b, track_a=aid, track_b=bid,
            event=item.get("event", "edge_case"), detail=item.get("detail", item.get("evidence", "")),
            current_values=json.dumps(values, ensure_ascii=False),
            guideline_rule=f"guide_v1.md {rule}", proposed_edit=proposal,
            visual_observation=item.get("visual_observation", ""),
            source_image=image_path(clip, frame).as_posix(), overlay=visual.as_posix(), review_status=PENDING,
        ))
    rows.sort(key=lambda r: r["priority"])
    return rows


def main(decision_file=None):
    RESULTS.mkdir(parents=True, exist_ok=True)
    ROUND2.mkdir(parents=True, exist_ok=True)
    originals = sorted(ROUND1.glob("*.xml"))
    before = hashes(originals)
    evaluator = Path("iaa/iaa_video.py")
    evaluator_before = sha256(evaluator)
    official = json.loads((BASELINE / "manifest.json").read_text(encoding="utf-8-sig"))
    expected = {Path(r["file"]).as_posix(): r["sha256"] for r in official["files"]}
    if any(before.get(path) != digest for path, digest in expected.items()):
        raise ValueError("Round 1 XML differs from the recorded IAA v0 inputs")
    decisions = json.loads(decision_file.read_text(encoding="utf-8-sig")) if decision_file else []
    for edit in decisions:
        if (edit["source_sha256"] != before.get(edit["source_annotation"])
                or not all(str(edit[field]).strip() for field in ("review_reference", "guideline_rule", "evidence"))
                or edit["source_annotation"] not in expected or not edit["changes"]
                or not Path(edit["evidence"]).is_file()):
            raise ValueError(f"Decision requires matching overlap source, evidence and review reference: {edit}")
    edges = read_csv("edge_cases.csv")
    annotations, audit, reports, lineage = {}, [], [], []
    try:
        for clip in OVERLAP:
            sizes = image_sizes(clip)
            for name in ANNOTATORS:
                source = xml_path(ROUND1, clip, name, "v0")
                destination = xml_path(ROUND2, clip, name, "v1")
                annotations[clip, name], _, _ = load(source, FRAMES, BUFFER)
                edits = [edit for edit in decisions if edit["source_annotation"] == source.as_posix()]
                changes, report = refine(source, destination, clip, sizes, edits)
                for issue in report["issues"]:
                    audit.append(dict(
                        clip_id=clip, source_annotation=source.as_posix(), track_id=issue["track_id"],
                        frame=issue["frame"], label=issue["label"], action="REVIEW_VALIDATION_ISSUE",
                        old_value=issue["detail"], new_value="", guideline_rule="Task 6 XML validation",
                        evidence=image_path(clip, issue["frame"]).as_posix() if issue["frame"] in sizes else "",
                        review_status=PENDING,
                    ))
                audit.extend(changes)
                reports.append(report)
                lineage.append(dict(source=source.as_posix(), source_sha256=before[source.as_posix()],
                                    output=destination.as_posix(), output_sha256=sha256(destination),
                                    shape_edits=len(changes)))
        queue = review_queue(edges, annotations, reports)
        for row in queue:
            if row["edge_case_id"]:
                for author, ids in ((row["annotator_a"], row["track_a"]), (row["annotator_b"], row["track_b"])):
                    for tid in ids.split(";"):
                        audit.append(dict(clip_id=row["clip_id"], source_annotation=xml_path(
                            ROUND1, row["clip_id"], author, "v0").as_posix(), track_id=tid,
                            frame=row["frame"], label=row["label"], action="PROPOSE_REVIEW",
                            old_value=row["current_values"], new_value="", guideline_rule=row["guideline_rule"],
                            evidence=row["overlay"], review_status=PENDING))
        write_csv(RESULTS / "change_log.csv", audit, AUDIT_FIELDS)
        write_csv(RESULTS / "review_queue.csv", queue, list(queue[0]))
        edges_by_id = {row["edge_case_id"]: row for row in queue if row["edge_case_id"]}
        for edge in edges:
            row = edges_by_id[edge["edge_case_id"]]
            edge.update(review_overlay=row["overlay"], guideline_reference=row["guideline_rule"])
        write_csv(Path("edge_cases.csv"), edges, list(edges[0]))
        save_json(RESULTS / "validation_report.json", dict(round2=reports))
    finally:
        after = hashes(ROUND1.glob("*.xml"))
        unchanged = before == after and evaluator_before == sha256(evaluator)
        save_json(RESULTS / "run_manifest.json", dict(
            round1_sha256_before=before, round1_sha256_after=after, originals_unchanged=before == after,
            evaluator_sha256=evaluator_before, evaluator_unchanged=evaluator_before == sha256(evaluator),
            config=dict(team="188", clips=OVERLAP, frames=FRAMES, iou=IOU, lane_buffer=BUFFER, qc_seed=SEED),
            baseline_sha256=hashes(BASELINE.glob("*.*")), lineage=lineage,
            guideline_sha256=sha256(Path("guide_v1.md")), guideline_status_as_supplied="DRAFT",
            review_decisions=decision_file.as_posix() if decision_file else None,
            review_decisions_sha256=sha256(decision_file) if decision_file else None,
        ))
        if not unchanged:
            raise RuntimeError("Round 1 or evaluator changed during candidate generation")
    return reports


if __name__ == "__main__":
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decisions", type=Path, help="Explicit reviewed changes with evidence and source SHA256")
    args = parser.parse_args()
    main(args.decisions)
