"""Build Team-gold candidates from supported frame matches and source tracks."""

import argparse
import itertools
import json
import os
import xml.etree.ElementTree as ET
from collections import Counter
from copy import deepcopy
from pathlib import Path

from scipy.optimize import linear_sum_assignment

from round2_common import (
    ANNOTATORS, BUFFER, CLASSES, FRAMES, IOU, OVERLAP, PENDING, RESULTS, ROOT, ROUND2, np,
    image_path, image_sizes, load, metadata, overlay, point_string, save_json, schema, shape_errors, validate,
    write_csv, xml_path,
)
from iaa_video import iou, match
from round2_refine import save_xml, stage_xml

GOLD = Path("cvat_export/team_gold")


def components(groups):
    objects = {(a, index): obj for a, items in groups.items() for index, obj in enumerate(items)}
    neighbors = {node: {} for node in objects}
    for a, b in itertools.combinations(groups, 2):
        for i, j, score in match(groups[a], groups[b], IOU):
            neighbors[a, i][b, j] = score
            neighbors[b, j][a, i] = score
    remaining = set(objects)
    while remaining:
        nodes = {min(remaining)}
        frontier = set(nodes)
        while frontier:
            frontier = {adjacent for node in frontier for adjacent in neighbors[node]} - nodes
            nodes.update(frontier)
        remaining.difference_update(nodes)
        yield [(node, objects[node]) for node in sorted(nodes)], neighbors


def encoded_shape(obj, frame, occluded):
    tag = CLASSES[obj["label"]]
    shape = ET.Element(tag, frame=str(frame), outside="0", occluded=occluded, keyframe="1", z_order="0")
    if tag == "box":
        shape.attrib.update(zip(("xtl", "ytl", "xbr", "ybr"), map(str, obj["p"].flatten())))
    else:
        shape.set("points", point_string(obj["p"]))
    for key, value in sorted(obj["attrs"].items()):
        ET.SubElement(shape, "attribute", name=key).text = value
    return shape


def state_by_track(path):
    root = ET.parse(path).getroot()
    known = {}
    for track in root.findall("track"):
        shapes = sorted((e for e in track if "frame" in e.attrib), key=lambda e: int(e.get("frame")))
        for index, shape in enumerate(shapes):
            frame = int(shape.get("frame"))
            flag = shape.get("occluded")
            known[track.get("id"), frame] = flag
            following = shapes[index + 1] if index + 1 < len(shapes) else None
            if following is None or (following.get("outside") == "0" and following.get("occluded") == flag):
                end = int(following.get("frame")) if following is not None else FRAMES
                for between in range(frame + 1, end):
                    known[track.get("id"), between] = flag
    return known


def gold_root(source, clip, size):
    root = ET.Element("annotations")
    ET.SubElement(root, "version").text = "1.1"
    task = ET.SubElement(ET.SubElement(root, "meta"), "task")
    for key, value in (("name", f"188_{clip}_team_gold_candidate"), ("size", FRAMES),
                       ("mode", "interpolation"), ("start_frame", 0), ("stop_frame", FRAMES - 1)):
        ET.SubElement(task, key).text = str(value)
    task.append(deepcopy(metadata(ET.parse(source).getroot()).find("labels")))
    original = ET.SubElement(task, "original_size")
    ET.SubElement(original, "width").text = str(size[0])
    ET.SubElement(original, "height").text = str(size[1])
    return root


def supported_groups(component, neighbors, size):
    objects = dict(component)
    valid = [node for node, obj in component if not list(shape_errors(CLASSES[obj["label"]], obj["p"], size))]
    options = []
    for count in (3, 2):
        for nodes in itertools.combinations(valid, count):
            scores = [neighbors[a].get(b, 0) for a, b in itertools.combinations(nodes, 2)]
            if min(scores) < IOU:
                continue
            agree = sum(sum(v == objects[b]["attrs"].get(k) for k, v in objects[a]["attrs"].items())
                        for a, b in itertools.combinations(nodes, 2))
            options.append((count, agree, sum(scores) / len(scores), nodes))
    used = set()
    for _, _, _, nodes in sorted(options, reverse=True):
        if used.intersection(nodes):
            continue
        used.update(nodes)
        yield [(node, objects[node]) for node in nodes]
    for node, obj in component:
        if node not in used:
            yield [(node, obj)]


def refs(group):
    return {(node[0], obj["id"]) for node, obj in group}


def associate(proposals, histories, frame):
    """Associate one-to-one using continuing source IDs and spatial overlap."""
    if not proposals or not histories:
        return {}
    scores = np.zeros((len(proposals), len(histories)))
    for i, group in enumerate(proposals):
        sources = refs(group)
        for j, history in enumerate(histories):
            gap = frame - history["frame"]
            shared = len(sources & history["sources"])
            if not shared or (gap > 3 and shared < 2):
                continue
            overlap = max(iou(obj["g"], history["geometry"]) for _, obj in group)
            conflicting = any((a, tid) != (b, other) and a == b
                              for a, tid in sources for b, other in history["sources"])
            if shared == 1 and conflicting and overlap < 0.30:
                continue
            scores[i, j] = 2 * shared + overlap + 1 / gap
    rows, cols = linear_sum_assignment(-scores)
    return {i: histories[j] for i, j in zip(rows, cols) if scores[i, j] > 0}


def candidate_geometry(group, neighbors, history, label):
    def score(item):
        node, obj = item
        peer = sum(neighbors[node][other] for other, _ in group if other != node)
        continuity = 0.10 if history and (node[0], obj["id"]) == history["source"] else 0
        return peer + continuity, -obj["g"].area if label == "drivable" else 0

    return max(group, key=score)


def candidate_attributes(group, representative, history, definitions):
    attrs, differences = {}, {}
    for name, (allowed, mutable) in definitions.items():
        seen = {node[0]: obj["attrs"].get(name) for node, obj in group}
        votes = Counter(value for value in seen.values() if value in allowed)
        if not votes:
            raise ValueError(f"Missing valid value for {name}: {seen}")
        value, count = votes.most_common(1)[0]
        prior = history["attrs"].get(name) if history else None
        if prior and not mutable:
            value = prior
        elif count * 2 <= len(group):
            representative_value = representative["attrs"].get(name)
            value = prior or (representative_value if representative_value in votes else value)
        if set(seen.values()) != {value}:
            differences[name] = seen
        attrs[name] = value
    return attrs, differences


def build_clip(clip, package):
    paths = {a: xml_path(package / ROUND2, clip, a, "v1") for a in ANNOTATORS}
    frames = {a: load(path, FRAMES, BUFFER)[0] for a, path in paths.items()}
    states = {a: state_by_track(path) for a, path in paths.items()}
    sizes = image_sizes(clip, package)
    queue, histories = [], {label: [] for label in CLASSES}
    root = gold_root(paths[ANNOTATORS[0]], clip, sizes[0])
    definitions = schema(root)
    for frame in range(FRAMES):
        for label in CLASSES:
            groups = {a: [o for o in items[frame] if o["label"] == label] for a, items in frames.items()}
            visual = RESULTS / "overlays" / "gold" / f"{clip}_f{frame:02d}_{label}.jpg"
            proposals = []
            all_neighbors = {}
            for component, neighbors in components(groups):
                proposals.extend(supported_groups(component, neighbors, sizes[frame]))
                all_neighbors.update(neighbors)
            selected_groups = [group for group in proposals if len(group) >= 2]
            associations = associate(selected_groups, histories[label], frame)
            candidates = []
            for index, group in enumerate(selected_groups):
                prior = associations.get(index)
                node, obj = candidate_geometry(group, all_neighbors, prior, label)
                attrs, differences = candidate_attributes(group, obj, prior, definitions[label])
                sources = refs(group)
                flags = {states[a].get((tid, frame)) for a, tid in sources}
                occluded = states[node[0]].get((obj["id"], frame))
                if len(flags) != 1 or None in flags:
                    differences["occluded"] = {a: states[a].get((tid, frame)) for a, tid in sources}
                if prior is None:
                    track = ET.SubElement(root, "track", id=str(len(root.findall("track"))), label=label, source="manual")
                    prior = {"track": track}
                    histories[label].append(prior)
                track = prior["track"]
                track_id = track.get("id")
                track.append(encoded_shape(dict(obj, attrs=attrs), frame, occluded or "0"))
                prior.update(frame=frame, sources=sources, geometry=obj["g"], attrs=attrs, source=(node[0], obj["id"]))
                candidates.append(dict(obj, id=track_id, attrs=attrs))
                queue.append(dict(clip_id=clip, frame=frame, label=label, source_tracks=json.dumps(sorted(sources)),
                                  support=len(group), candidate_track=track_id, candidate_source=f"{node[0]}:{obj['id']}",
                                  detail=json.dumps(differences, sort_keys=True), image=(package / image_path(clip, frame)).as_posix(),
                                  overlay=visual.as_posix(), action="ADJUDICATE_ATTRIBUTES" if differences else "REVIEW_PROPOSAL",
                                  review_status=PENDING))
            for group in proposals:
                if len(group) == 1:
                    queue.append(dict(clip_id=clip, frame=frame, label=label, source_tracks=json.dumps(sorted(refs(group))),
                                      support=1, candidate_track="", candidate_source="",
                                      detail="Single-source or conflicting geometry; check image and continuity",
                                      image=(package / image_path(clip, frame)).as_posix(), overlay=visual.as_posix(),
                                      action="ADJUDICATE", review_status=PENDING))
            if any(groups.values()):
                overlay(visual, clip, frame, [*groups.items(), ("Candidate", candidates)], f"Round 2 | {label}", package)
    # Mark every discontinuity explicitly so CVAT will not fill an adjudication gap.
    for track in root.findall("track"):
        visible = list(track)
        for index, current in enumerate(visible):
            frame = int(current.get("frame"))
            next_frame = int(visible[index + 1].get("frame")) if index + 1 < len(visible) else FRAMES
            if frame + 1 < next_frame:
                outside = deepcopy(current)
                outside.set("frame", str(frame + 1))
                outside.set("outside", "1")
                track.insert(list(track).index(current) + 1, outside)

    path = package / GOLD / f"188_{clip}_team_gold_candidate.xml"
    with stage_xml(path) as staged:
        save_xml(root, staged)
        report = validate(staged, clip, sizes)
        if report["issues"]:
            raise ValueError(f"Invalid Team-gold candidate: {report['issues']}")
        os.replace(staged, path)
    report["file"] = path.as_posix()
    gold = load(path, FRAMES, BUFFER)[0]
    report["frames_with_labels"] = [i for i, objects in enumerate(gold) if objects]
    report["drivable_frames"] = [i for i, objects in enumerate(gold) if any(o["label"] == "drivable" for o in objects)]
    report["visible_by_class"] = dict(Counter(o["label"] for objects in gold for o in objects))
    report["proposals_by_support"] = dict(Counter(row["support"] for row in queue if row["candidate_track"]))
    report["visual_scope"] = "PENDING_REVIEW"
    contact = RESULTS / "overlays/guideline" / f"{clip}_gold_drivable_contact.jpg"
    if contact.is_file():
        report["drivable_contact_sheet"] = contact.as_posix()
    tracking = []
    comparison = []
    for annotator, annotation in frames.items():
        for label in CLASSES:
            gv = av = matched = 0
            prev_a, prev_g = {}, {}
            for frame in range(FRAMES):
                aa = [o for o in annotation[frame] if o["label"] == label]
                gg = [o for o in gold[frame] if o["label"] == label]
                av += len(aa)
                gv += len(gg)
                matches = match(aa, gg, IOU)
                matched += len(matches)
                cur_a = {aa[i]["id"]: gg[j]["id"] for i, j, _ in matches}
                cur_g = {gid: aid for aid, gid in cur_a.items()}
                for direction, prior, current in (("gold", prev_a, cur_a), ("source", prev_g, cur_g)):
                    for sid, tid in current.items():
                        if sid in prior and prior[sid] != tid:
                            tracking.append(dict(frame=frame, annotator=annotator, label=label, direction=direction,
                                                 anchor_id=sid, previous_id=prior[sid], new_id=tid))
                prev_a, prev_g = cur_a, cur_g
            comparison.append(dict(clip_id=clip, annotator=annotator, label=label, annotation_count=av,
                                   candidate_count=gv, matches=matched, annotation_unmatched=av - matched,
                                   candidate_unmatched=gv - matched))
    report["id_switch_candidates"] = tracking
    flickers = []
    for frame in range(1, FRAMES):
        prior = {obj["id"]: obj for obj in gold[frame - 1]}
        for obj in gold[frame]:
            if obj["id"] not in prior:
                continue
            for name, value in obj["attrs"].items():
                old = prior[obj["id"]]["attrs"].get(name)
                if old is not None and old != value:
                    flickers.append(dict(track_id=obj["id"], frame=frame, attribute=name, before=old, after=value))
    report["flicker_candidates"] = flickers
    return queue, comparison, report


def main(package=Path(".")):
    (package / GOLD).mkdir(parents=True, exist_ok=True)
    reviews, comparisons, reports = [], [], []
    for clip in OVERLAP:
        review, comparison, report = build_clip(clip, package)
        reviews.extend(review)
        comparisons.extend(comparison)
        reports.append(report)
    reviews.sort(key=lambda r: r["action"] != "ADJUDICATE")
    write_csv(RESULTS / "gold_review_queue.csv", reviews, list(reviews[0]))
    write_csv(RESULTS / "gold_comparison.csv", comparisons, list(comparisons[0]))
    save_json(RESULTS / "gold_validation_report.json", dict(candidates=reports))
    path = RESULTS / "validation_report.json"
    validation = json.loads(path.read_text(encoding="utf-8"))
    validation["team_gold_candidates"] = reports
    save_json(path, validation)


if __name__ == "__main__":
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=Path("."))
    main(parser.parse_args().package)
