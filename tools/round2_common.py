"""Shared CVAT, image and audit helpers for the Day 20 pipeline."""

import csv
import hashlib
import importlib.util
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.validation import explain_validity

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "iaa"))
from iaa_video import ATTR, CLASSES, coords, load, write_csv

if importlib.util.find_spec("PIL") is None and sys.prefix != sys.base_prefix:
    # Use the installed Windows base Python package when running offline.
    sys.path.append(str(Path(sys.base_prefix) / "Lib" / "site-packages"))

from PIL import Image, ImageDraw

ROUND1 = Path("cvat_export/round1")
ROUND2 = Path("cvat_export/round2")
RESULTS = Path("results/round2")
CLIPS = tuple(f"c{i:02d}" for i in range(1, 11))
OVERLAP = ("c08", "c10")
ANNOTATORS = ("mai", "manh", "thuong")
FRAMES, IOU, BUFFER, SEED = 20, 0.5, 5, 42
PENDING = "PENDING_REVIEW"
FLAGS = ("outside", "occluded", "keyframe")


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def save_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def hashes(paths):
    return {path.as_posix(): sha256(path) for path in sorted(paths)}


def xml_path(directory, clip, annotator, version):
    return directory / f"188_{clip}_{annotator}_{version}.xml"


def image_path(clip, frame):
    return Path("frames") / clip / f"188_{clip}_{frame + 1:03d}.jpg"


def image_sizes(clip, package=Path(".")):
    sizes = {}
    for frame in range(FRAMES):
        with Image.open(package / image_path(clip, frame)) as source:
            sizes[frame] = source.size
    return sizes


def metadata(root):
    task = root.find("meta/task")
    return task if task is not None else root.find("meta/job")


def schema(root):
    task = metadata(root)
    labels = task.findall("labels/label")
    if labels:
        return {
            e.findtext("name"): {
                a.findtext("name"): (a.findtext("values", "").splitlines(), a.findtext("mutable", "").lower() == "true")
                for a in e.findall("attributes/attribute")
            }
            for e in labels
        }
    return {
        e["name"]: {a["name"]: (a["values"], a["mutable"]) for a in e["attributes"]}
        for e in json.loads(Path("road_v0_labels.json").read_text(encoding="utf-8-sig"))
    }


def shape_errors(tag, points, size):
    if not np.isfinite(points).all():
        yield "nonfinite coordinates"
        return
    if (points < 0).any() or (points > size).any():
        yield "coordinates outside image canvas"
    if tag == "box" and not (points[1] > points[0]).all():
        yield "nonpositive box area"
    if tag == "polyline" and (len(points) < 2 or LineString(points).length <= 0):
        yield "degenerate polyline"
    if tag == "polygon":
        if len(points) < 3:
            yield "degenerate polygon"
        else:
            polygon = Polygon(points)
            if not polygon.is_valid:
                yield explain_validity(polygon)
            if polygon.area <= 0:
                yield "nonpositive polygon area"


def validate(path, clip, sizes):
    result = dict(file=path.as_posix(), clip=clip, issues=[], tracks=0, shapes=0)
    issues = result["issues"]

    def report(detail, track="", frame=None, label=""):
        issues.append(dict(track_id=track, frame=frame, label=label, detail=detail))

    try:
        root = ET.parse(path).getroot()
        meta = metadata(root)
        if root.tag != "annotations" or root.findtext("version") != "1.1" or meta is None:
            report("expected CVAT video 1.1 with task/job metadata")
            result["status"] = "AUTO_FAIL"
            return result
        if (meta.findtext("size"), meta.findtext("start_frame", "0"), meta.findtext("stop_frame", "19")) != ("20", "0", "19"):
            report("expected frame range 0–19")
        if meta.findtext("frame_filter", "").strip() or root.findall("image"):
            report("expected unfiltered track XML")
        declared = meta.find("original_size")
        if declared is not None:
            size = (int(declared.findtext("width")), int(declared.findtext("height")))
            if set(sizes.values()) != {size}:
                report("original_size differs from decoded frames")
        definitions = meta.findall("labels/label")
        if definitions:
            kinds = [(entry.findtext("name"), entry.findtext("type")) for entry in definitions]
            expected = {(label, "rectangle" if tag == "box" else tag) for label, tag in CLASSES.items()}
            if len(kinds) != len(expected) or set(kinds) != expected:
                report("metadata does not declare the five expected classes and geometries")
        allowed = schema(root)
        seen = set()
        for track in root.findall("track"):
            result["tracks"] += 1
            label, tid = track.get("label"), track.get("id", "")
            canonical = int(tid) if tid.isdecimal() else -1
            if canonical < 0 or canonical in seen:
                report("invalid or duplicate track ID", tid, label=label)
            seen.add(canonical)
            if label not in CLASSES:
                report("unexpected label", tid, label=label)
                continue
            history = {}

            def attributes(elements, frame):
                names = set()
                for attr in elements:
                    name, value = attr.get("name"), attr.text or ""
                    choices, mutable = allowed.get(label, {}).get(name, ([], False))
                    if name in names or value not in choices:
                        report(f"invalid or duplicate attribute {name}={value}", tid, frame, label)
                    if not mutable and name in history and history[name] != value:
                        report(f"immutable attribute changed: {name}", tid, frame, label)
                    names.add(name)
                    history[name] = value

            attributes(track.findall("attribute"), None)
            shapes = [element for element in track if element.tag != "attribute"]
            if not shapes:
                report("empty track", tid, label=label)
            previous = -1
            for shape in shapes:
                result["shapes"] += 1
                frame = int(shape.get("frame", "-1"))
                if frame not in sizes or frame <= previous:
                    report("invalid or unordered frame", tid, frame, label)
                previous = frame
                for flag in FLAGS:
                    if shape.get(flag) not in ("0", "1"):
                        report(f"invalid {flag}", tid, frame, label)
                if shape.tag != CLASSES[label]:
                    report(f"unexpected geometry {shape.tag}", tid, frame, label)
                    continue
                attributes(shape.findall("attribute"), frame)
                if shape.get("outside") == "0" and set(ATTR[label]) - history.keys():
                    report("missing required attribute", tid, frame, label)
                if frame in sizes:
                    for detail in shape_errors(shape.tag, coords(shape), sizes[frame]):
                        report(detail, tid, frame, label)
        frames, _, warnings = load(path, FRAMES, BUFFER)
        result["evaluator_warnings"] = warnings
        result["visible_shapes"] = sum(map(len, frames))
        explicit = {(track.get("id"), int(shape.get("frame"))) for track in root.findall("track")
                    for shape in track if shape.tag != "attribute"}
        for frame, objects in enumerate(frames):
            for obj in objects:
                if (obj["id"], frame) not in explicit:
                    for detail in shape_errors(CLASSES[obj["label"]], obj["p"], sizes[frame]):
                        report(f"evaluator interpolation: {detail}", obj["id"], frame, obj["label"])
    except (ET.ParseError, ValueError, KeyError, TypeError, OSError) as error:
        report(str(error))
    result["status"] = "AUTO_FAIL" if issues else "AUTO_PASS"
    return result


def point_string(points):
    return ";".join(f"{float(x):.17g},{float(y):.17g}" for x, y in points)


def overlay(path, clip, frame, layers, title, package=Path(".")):
    """Render local evidence at the source resolution with IDs and attributes."""
    colors = ("#51e4ff", "#ffce54", "#fb83df", "#8df899")
    with Image.open(package / image_path(clip, frame)) as source:
        picture = source.convert("RGB")
    draw = ImageDraw.Draw(picture)
    draw.text((8, 8), f"{clip} f{frame:02d} / {frame + 1:03d}.jpg | {title} | INTERNAL QC",
              fill="white", stroke_width=2, stroke_fill="black")
    legend = []
    for index, (name, objects) in enumerate(layers):
        color = colors[index % len(colors)]
        legend.append((color, f"{name}: {len(objects)}"))
        for obj in objects:
            points = list(map(tuple, obj["p"]))
            tag = CLASSES[obj["label"]]
            if tag == "box":
                draw.rectangle(points, outline=color, width=2)
            else:
                draw.line(points + points[:1] if tag == "polygon" else points, fill=color, width=2)
            x, y = points[0]
            attrs = " ".join(f"{k}={v}" for k, v in obj["attrs"].items())
            draw.text((min(max(x, 0), picture.width - 26), max(y - 14 - index * 12, 0)),
                      f"#{obj['id']}", fill=color, stroke_width=2)
            legend.append((color, f"  #{obj['id']} {attrs}"))
    width = max([260, *(int(draw.textlength(line)) + 14 for _, line in legend)])
    canvas = Image.new("RGB", (picture.width + width, picture.height), "#16202c")
    canvas.paste(picture)
    draw = ImageDraw.Draw(canvas)
    for index, (color, line) in enumerate(legend):
        draw.text((picture.width + 7, 10 + index * 16), line, fill=color)
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path, quality=90)
