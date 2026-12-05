"""Run all automated Task 6 stages and report comparable IAA metrics."""

import argparse
import itertools
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

import build_team_gold
import qc_round2
import round2_refine
from round2_common import (
    ANNOTATORS, ATTR, BUFFER, CLASSES, FRAMES, IOU, OVERLAP, RESULTS, ROOT, ROUND1, ROUND2,
    hashes, load, read_csv, save_json, sha256, write_csv, xml_path,
)
from iaa_video import kappa, match

V0 = Path("results/iaa_v0")
V1 = Path("results/iaa_v1")
EVALUATOR = Path("iaa/iaa_video.py")


def evaluate(inputs, output, version):
    command = [sys.executable, "-B", str(EVALUATOR), "--input", str(inputs), "--out", str(output),
               "--team", "188", "--clips", *OVERLAP, "--version", version, "--frames", str(FRAMES),
               "--iou", str(IOU), "--lane-buffer", str(BUFFER)]
    subprocess.run(command, check=True)
    return command[2:]


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def metrics(folder):
    totals = {}
    for row in read_csv(folder / "class_summary.csv"):
        a, b, t = (int(row[key]) for key in ("n_a", "n_b", "matches"))
        totals[row["label"]] = dict(f1=ratio(2 * t, a + b), precision=ratio(t, a), recall=ratio(t, b),
                                    a=a, b=b, t=t)
    pairwise = read_csv(folder / "pairwise_metrics.csv")
    ious = [(float(row["mean_iou"]), int(row["matches"])) for row in pairwise if row["mean_iou"]]
    lane = [(float(row["lane_deviation_px"]), int(row["matches"])) for row in pairwise if row["lane_deviation_px"]]
    counts = Counter(row["event"] for row in read_csv(folder / "disagreements.csv"))
    sw = sum(count for event, count in counts.items() if event.startswith("id_switch_candidate"))
    least = sorted((row for row in pairwise if row["f1"]), key=lambda row: float(row["f1"]))[:3]
    summary = {
        "Micro F1": ratio(2 * sum(v["t"] for v in totals.values()), sum(v["a"] + v["b"] for v in totals.values())),
        "Macro F1": mean(v["f1"] for v in totals.values() if v["f1"] is not None),
        "Mean IoU": ratio(sum(value * count for value, count in ious), sum(count for _, count in ious)),
        "Lane deviation (px)": ratio(sum(value * count for value, count in lane), sum(count for _, count in lane)),
        "ID switch candidates": sw,
        "Flicker candidates": counts["flicker_candidate"],
    }
    if sw != sum(int(row[key]) for row in pairwise for key in ("id_switch_candidate_a", "id_switch_candidate_b") if row[key]):
        raise ValueError(f"{folder}: ID switch counts differ between evaluator outputs")
    return totals, summary, least


def pooled_kappa(directory, version, include_agreement=False):
    pairs = defaultdict(list)
    for clip in OVERLAP:
        frames = {a: load(xml_path(directory, clip, a, version), FRAMES, BUFFER)[0] for a in ANNOTATORS}
        for a, b in itertools.combinations(sorted(frames), 2):
            for left, right in zip(frames[a], frames[b], strict=True):
                for label, attributes in ATTR.items():
                    aa = [o for o in left if o["label"] == label]
                    bb = [o for o in right if o["label"] == label]
                    for i, j, _ in match(aa, bb, IOU):
                        for attribute in attributes:
                            x, y = aa[i]["attrs"].get(attribute), bb[j]["attrs"].get(attribute)
                            if x not in (None, "") and y not in (None, ""):
                                pairs[label, attribute].append((x, y))
    if include_agreement:
        return {key: (len(values), kappa(values), sum(a == b for a, b in values) / len(values))
                for key, values in pairs.items()}
    return {key: (len(values), kappa(values)) for key, values in pairs.items()}


def fmt(value):
    if value is None:
        return "N/A"
    return str(value) if isinstance(value, int) else f"{value:.4f}"


def compare(round1=ROUND1, round2=ROUND2, report=Path("iaa_report.md")):
    a, s0, least0 = metrics(V0)
    b, s1, least1 = metrics(V1)
    k0, k1 = pooled_kappa(round1, "v0"), pooled_kappa(round2, "v1")
    rows = []
    for label in CLASSES:
        f0, f1 = a[label]["f1"], b[label]["f1"]
        rows.append({"class": label, "f1_v0": f0, "f1_v1": f1,
                     "delta_f1": f1 - f0 if f0 is not None and f1 is not None else None,
                     "precision_v0": a[label]["precision"], "precision_v1": b[label]["precision"],
                     "recall_v0": a[label]["recall"], "recall_v1": b[label]["recall"]})
    write_csv(Path("results/iaa_comparison.csv"), rows, list(rows[0]))
    lines = [
        "# IAA v0 và v1 | Road V2.0, nhóm 188", "",
        "Đánh giá c08 (vạch bị che) và c10 (giao lộ ban đêm), 20 frame mỗi clip, đủ ba cặp annotator trên mỗi clip. "
        "Cả hai lượt dùng cùng evaluator, IoU ≥ 0,5 và buffer lane 5 px. A là mẫu số precision, B là mẫu số recall.", "",
        "| Lớp | F1 v0 | F1 v1 | Δ F1 | Precision v0 | Precision v1 | Recall v0 | Recall v1 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    lines.extend("| " + " | ".join([row["class"], *(fmt(v) for k, v in row.items() if k != "class")]) + " |"
                 for row in rows)
    lines.extend(["", "| Chỉ số | v0 | v1 |", "|---|---:|---:|"])
    lines.extend(f"| {key} | {fmt(value)} | {fmt(s1[key])} |" for key, value in s0.items())
    lines.extend([
        "", "Micro F1 gộp số lượt khớp và số nhãn theo cặp. Macro F1 lấy trung bình F1 của năm lớp. "
        "Mean IoU và lane deviation lấy trung bình theo số lượt ghép. "
        "Các cờ ID switch và flicker cần đối chiếu ảnh qua các frame liên tiếp.", "",
        "## Cohen’s κ theo thuộc tính", "",
        "| Lớp | Thuộc tính | N v0 | κ v0 | N v1 | κ v1 |", "|---|---|---:|---:|---:|---:|",
    ])
    for label, attributes in ATTR.items():
        for attribute in attributes:
            n0, value0 = k0.get((label, attribute), (0, None))
            n1, value1 = k1.get((label, attribute), (0, None))
            lines.append(f"| {label} | {attribute} | {n0} | {fmt(value0)} | {n1} | {fmt(value1)} |")
    lines.extend([
        "", "κ gộp các cặp giá trị từ hình ghép cùng lớp và cùng frame, bỏ cặp thiếu thuộc tính. "
        "N/A là κ không xác định. Bảng theo từng clip và từng cặp có trong kết quả chi tiết của evaluator.", "",
        "## Ba nhóm có F1 thấp nhất mỗi lượt", "",
        "| Lượt | Clip | Cặp | Lớp | F1 |", "|---|---|---|---|---:|",
    ])
    for version, least in (("v0", least0), ("v1", least1)):
        for row in least:
            lines.append(f"| {version} | {row['clip']} | {row['a']} / {row['b']} | {row['label']} | {float(row['f1']):.4f} |")
    lines.extend([
        "", "Sáu XML v1 xuất phát từ sáu XML v0 tương ứng và được hiệu chỉnh có hỗ trợ công cụ. "
        "Đồng thuận v1 mô tả các bản sau hiệu chỉnh tập trung. Thiết kế đợt này không cung cấp ba lượt gán nhãn v1 độc lập.", "",
        "- [Báo cáo evaluator v0](results/iaa_v0/iaa_report.md) · [κ từng cặp v0](results/iaa_v0/attribute_kappa.csv)",
        "- [Báo cáo evaluator v1](results/iaa_v1/iaa_report.md) · [κ từng cặp v1](results/iaa_v1/attribute_kappa.csv)",
        "- [Bảng so sánh CSV](results/iaa_comparison.csv) · [Tracking review](results/round2/tracking_review.csv)",
        "- [Hàng đợi EC và bất đồng](results/round2/review_queue.csv) · [Đối chiếu ứng viên Team-gold](results/round2/gold_comparison.csv)",
    ])
    if report.parent != Path("."):
        prefix = Path(os.path.relpath("results", report.parent)).as_posix()
        lines = [line.replace("](results/", f"]({prefix}/") for line in lines]
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(decisions):
    before = hashes(ROUND1.glob("*.xml"))
    evaluator_hash = sha256(EVALUATOR)
    RESULTS.mkdir(parents=True, exist_ok=True)
    # Recompute v0 in a temporary directory to verify the historical CSVs.
    try:
        with tempfile.TemporaryDirectory(dir=RESULTS) as stage:
            command_v0 = evaluate(ROUND1, Path(stage), "v0")
            command_v0[command_v0.index("--out") + 1] = "<temporary directory>"
            for name in ("class_summary.csv", "pairwise_metrics.csv", "attribute_kappa.csv", "disagreements.csv"):
                if read_csv(V0 / name) != read_csv(Path(stage) / name):
                    raise ValueError(f"Historical v0 cannot be reproduced: {name}")
        round2_refine.main(decisions)
        command_v1 = evaluate(ROUND2, V1, "v1")
        build_team_gold.main()
        qc_round2.main()
        compare()
        path = RESULTS / "run_manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest.update(
            baseline_reproduced=True, evaluator_commands=dict(v0=command_v0, v1=command_v1),
            pipeline_sha256=hashes(Path("tools").glob("*.py")),
            candidate_sha256=hashes(Path("cvat_export/team_gold").glob("*_candidate.xml")),
            artifacts_sha256=hashes([Path("qc2_sheet.csv"), Path("iaa_report.md"), Path("edge_cases.csv"),
                                     Path("results/iaa_comparison.csv"),
                                     *(path for path in RESULTS.glob("*.*") if path.name != "run_manifest.json")]),
        )
        save_json(path, manifest)
    finally:
        after = hashes(ROUND1.glob("*.xml"))
        if after != before or sha256(EVALUATOR) != evaluator_hash:
            raise RuntimeError("Round 1 or the evaluator changed during the pipeline")


if __name__ == "__main__":
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decisions", type=Path)
    main(parser.parse_args().decisions)
