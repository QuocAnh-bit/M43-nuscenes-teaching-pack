"""M43 Cross-QA (Inter-Annotator Agreement), Consensus GT 3D Box Fusion,
Batch Class Grading, Plagiarism Detection, and Excel CSV Export.

Reuses the verified 3D IoU + frame matching engine from `converter/grade_student.py`.
"""
from __future__ import annotations

import csv
import json
import math
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from converter.grade_student import (
    Box,
    CLASSES,
    DEFAULTS,
    aligned_boxes,
    boxes_by_frame,
    grade,
    load_datumaro,
    match_frame,
    pair_metrics,
    yaw_error_deg,
)


def _circ_mean(a: float, b: float) -> float:
    return math.atan2(math.sin(a) + math.sin(b), math.cos(a) + math.cos(b))


def _fuse_boxes(ba: Box, bb: Box, new_id: int) -> dict[str, Any]:
    """3D Box Fusion (equal-weight geometric average) of two agreed cuboids."""
    pos = [round(float((ba.center[i] + bb.center[i]) / 2.0), 4) for i in range(3)]
    scl = [round(float((ba.scale[i] + bb.scale[i]) / 2.0), 4) for i in range(3)]
    rot = [
        round(_circ_mean(float(ba.rotation[0]), float(bb.rotation[0])), 5),
        round(_circ_mean(float(ba.rotation[1]), float(bb.rotation[1])), 5),
        round(_circ_mean(float(ba.rotation[2]), float(bb.rotation[2])), 5),
    ]
    tid = ba.track if ba.track is not None else (bb.track if bb.track is not None else new_id)
    return {
        "id": new_id,
        "type": "cuboid_3d",
        "attributes": {"track_id": int(tid), "keyframe": True, "consensus": "auto_approved"},
        "group": 0,
        "label_id": CLASSES.index(ba.label) if ba.label in CLASSES else 0,
        "position": pos,
        "rotation": rot,
        "scale": scl,
    }


def _box_compact(b: Box, status: str) -> list[Any]:
    return [
        b.label,
        int(b.track) if b.track is not None else -1,
        round(float(b.center[0]), 2), round(float(b.center[1]), 2), round(float(b.center[2]), 2),
        round(float(b.scale[0]), 2), round(float(b.scale[1]), 2), round(float(b.scale[2]), 2),
        round(float(b.rotation[0]), 3), round(float(b.rotation[1]), 3), round(float(b.rotation[2]), 3),
        status,
    ]


def run_consensus_qa(
    path_a: Path,
    path_b: Path,
    out_dir: Path,
    iou_agree: float = 0.70,
    yaw_agree_deg: float = 15.0,
) -> dict[str, Any]:
    """Compare Annotator A vs Annotator B (no GT needed), measure IAA & emit Consensus GT ZIP."""
    fa, _ = boxes_by_frame(load_datumaro(path_a))
    fb, _ = boxes_by_frame(load_datumaro(path_b))
    all_frames = sorted(set(fa.keys()) | set(fb.keys()))

    agreed_count = 0
    conflict_rows: list[dict[str, Any]] = []
    only_a_rows: list[dict[str, Any]] = []
    only_b_rows: list[dict[str, Any]] = []
    ious_3d: list[float] = []
    ious_bev: list[float] = []
    yaw_errs: list[float] = []
    class_mismatches = 0

    per_class = {c: {"a": 0, "b": 0, "agreed": 0, "conflict": 0} for c in CLASSES}
    consensus_items: list[dict[str, Any]] = []
    diff_frames: dict[str, dict[str, list[list[Any]]]] = {}

    total_a = 0
    total_b = 0
    next_ann_id = 1

    for fid in all_frames:
        boxes_a = fa.get(fid, [])
        boxes_b = fb.get(fid, [])
        total_a += len(boxes_a)
        total_b += len(boxes_b)
        for b in boxes_a:
            if b.label in per_class:
                per_class[b.label]["a"] += 1
        for b in boxes_b:
            if b.label in per_class:
                per_class[b.label]["b"] += 1

        matched_a: set[int] = set()
        matched_b: set[int] = set()
        frame_consensus_anns: list[dict[str, Any]] = []
        ref_vis: list[list[Any]] = []
        cmp_vis: list[list[Any]] = []

        for ia, ib, bev, i3d in match_frame(boxes_a, boxes_b, DEFAULTS):
            matched_a.add(ia)
            matched_b.add(ib)
            ba, bb = boxes_a[ia], boxes_b[ib]
            yerr = yaw_error_deg(ba.yaw, bb.yaw)
            dz = abs((float(ba.center[2]) - float(ba.scale[2]) / 2.0) - (float(bb.center[2]) - float(bb.scale[2]) / 2.0))
            ious_3d.append(i3d)
            ious_bev.append(bev)
            yaw_errs.append(yerr)
            same_cls = ba.label == bb.label
            if not same_cls:
                class_mismatches += 1

            is_agreed = same_cls and (i3d >= iou_agree) and (yerr <= yaw_agree_deg)
            if is_agreed:
                agreed_count += 1
                if ba.label in per_class:
                    per_class[ba.label]["agreed"] += 1
                frame_consensus_anns.append(_fuse_boxes(ba, bb, next_ann_id))
                next_ann_id += 1
                ref_vis.append(_box_compact(ba, "agreed"))
                cmp_vis.append(_box_compact(bb, "agreed"))
            else:
                if ba.label in per_class:
                    per_class[ba.label]["conflict"] += 1
                reason = []
                if not same_cls:
                    reason.append(f"Khác nhãn ({ba.label} vs {bb.label})")
                if i3d < iou_agree:
                    reason.append(f"3D IoU thấp ({i3d:.2f})")
                if yerr > yaw_agree_deg:
                    reason.append(f"Lệch Yaw ({yerr:.1f}°)")
                conflict_rows.append({
                    "frame": fid,
                    "label_a": ba.label,
                    "label_b": bb.label,
                    "track_a": ba.track,
                    "track_b": bb.track,
                    "iou_3d": round(i3d, 3),
                    "yaw_err_deg": round(yerr, 1),
                    "bottom_dz_cm": round(dz * 100.0, 1),
                    "reason": "; ".join(reason),
                })
                ref_vis.append(_box_compact(ba, "conflict"))
                cmp_vis.append(_box_compact(bb, "conflict"))

        for ia, ba in enumerate(boxes_a):
            if ia not in matched_a:
                only_a_rows.append({"frame": fid, "label": ba.label, "track_id": ba.track, "pos": [round(float(v), 2) for v in ba.center]})
                ref_vis.append(_box_compact(ba, "only_a"))
        for ib, bb in enumerate(boxes_b):
            if ib not in matched_b:
                only_b_rows.append({"frame": fid, "label": bb.label, "track_id": bb.track, "pos": [round(float(v), 2) for v in bb.center]})
                cmp_vis.append(_box_compact(bb, "only_b"))

        consensus_items.append({"id": fid, "annotations": frame_consensus_anns})
        diff_frames[fid] = {"ref": ref_vis, "cmp": cmp_vis}

    denom = total_a + total_b
    agreement_f1 = (2.0 * agreed_count / denom) if denom else 0.0
    matched_total = agreed_count + len(conflict_rows)
    consensus_rate = (agreed_count / matched_total) if matched_total else 0.0

    out_dir.mkdir(parents=True, exist_ok=True)
    base_cat = {"label": {"labels": [{"name": c, "parent": "", "attributes": []} for c in CLASSES], "attributes": ["track_id"]}}
    gt_payload = {
        "info": {
            "source": "M43-Consensus-QA",
            "annotator_a": path_a.name,
            "annotator_b": path_b.name,
            "iou_threshold": iou_agree,
            "yaw_threshold_deg": yaw_agree_deg,
            "auto_approved_boxes": agreed_count,
        },
        "categories": base_cat,
        "items": consensus_items,
    }
    gt_json_path = out_dir / "consensus_gt.json"
    gt_json_path.write_text(json.dumps(gt_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    gt_zip_path = out_dir / "consensus_gt.zip"
    with zipfile.ZipFile(gt_zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("annotations/default.json", json.dumps(gt_payload, ensure_ascii=False))

    summary = {
        "ok": True,
        "file_a": path_a.name,
        "file_b": path_b.name,
        "frames_total": len(all_frames),
        "boxes_a": total_a,
        "boxes_b": total_b,
        "agreed_boxes": agreed_count,
        "conflict_boxes": len(conflict_rows),
        "only_a_boxes": len(only_a_rows),
        "only_b_boxes": len(only_b_rows),
        "agreement_f1": round(agreement_f1, 4),
        "consensus_rate": round(consensus_rate, 4),
        "mean_iou_3d": round(float(np.mean(ious_3d)), 4) if ious_3d else 0.0,
        "mean_bev_iou": round(float(np.mean(ious_bev)), 4) if ious_bev else 0.0,
        "mean_yaw_err_deg": round(float(np.mean(yaw_errs)), 2) if yaw_errs else 0.0,
        "class_mismatches": class_mismatches,
        "per_class": per_class,
        "conflicts": conflict_rows[:30],
        "only_a": only_a_rows[:20],
        "only_b": only_b_rows[:20],
        "consensus_zip": str(gt_zip_path),
        "consensus_json": str(gt_json_path),
        "diff_frames": diff_frames,
    }
    (out_dir / "consensus_report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def _yaw_text(yerr: float) -> str:
    if yerr > 135:
        return f"ngược đầu ~180° ({yerr:.0f}°)"
    if yerr >= 45:
        return f"lệch ~90° ({yerr:.0f}°)"
    return f"lệch {yerr:.0f}°"


def build_student_vs_teacher_diff(student_path: Path | dict, teacher_path: Path | dict,
                                  cfg: dict[str, Any] | None = None, *,
                                  report: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    """Visual Diff theo từng frame: `ref` = GT teacher, `cmp` = bài học viên, kèm danh sách lỗi `issues`.

    Trạng thái box (phần tử [11]):
      ref: "hit" (học viên đã vẽ cặp tương ứng) | "miss" (SÓT: học viên không vẽ)
      cmp: "ok" | "err" (sai class / lệch vị trí-kích thước / sai yaw / lệch đáy) | "fp" (THỪA)
    `issues`: mỗi lỗi {frame, kinds[], label, track, st_label, ref_idx, cmp_idx, iou_3d, yaw_err_deg, dz_cm, detail}
    với kinds ⊂ {miss, fp, class, pos, yaw, bottom, idsw}. Khung ngoài phạm vi chấm giữ GT và graded=False.
    """
    report = report or {}
    cfg = {**DEFAULTS, **(cfg or {}), **(report.get("thresholds") or {})}
    # Consensus normalizes submitted frame IDs before grading. Reuse those exact boxes.
    teacher_data = teacher_path if isinstance(teacher_path, dict) else load_datumaro(teacher_path)
    student_data = student_path if isinstance(student_path, dict) else load_datumaro(student_path)
    gt_f, st_f, _, _, _ = aligned_boxes(teacher_data, student_data)
    stats = {row["frame"]: row for row in report.get("per_frame", [])}
    switches = defaultdict(list)
    tracking = report.get("tracking") or {}
    if tracking.get("graded"):
        for event in tracking.get("events", []):
            switches[event["frame"]].append(event)
    diff: dict[str, dict[str, Any]] = {}
    for fid in sorted(gt_f):
        g_list = gt_f.get(fid, [])
        s_list = st_f.get(fid, [])
        if "per_frame" in report and fid not in stats:
            # A zero-length per_frame is valid for an entirely blank filtered submission.
            diff[fid] = {"ref": [_box_compact(b, "hit") for b in g_list], "cmp": [],
                         "issues": [], "matched": [], "graded": False, "stats": None}
            continue
        pairs = match_frame(g_list, s_list, cfg)
        matched_g = {ig for ig, _, _, _ in pairs}
        matched_s = {is_ for _, is_, _, _ in pairs}
        ref_vis = [_box_compact(b, "hit" if i in matched_g else "miss") for i, b in enumerate(g_list)]
        cmp_vis: list[list[Any]] = []
        issues: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []

        for ig, is_, bev, i3d in pairs:
            bg, bs = g_list[ig], s_list[is_]
            metric = pair_metrics(bg, bs, i3d, cfg)
            yerr, dz = metric["yaw_err_deg"], metric["bottom_dz_m"]
            kinds: list[str] = []
            notes: list[str] = []
            if not metric["class_ok"]:
                kinds.append("class")
                notes.append(f"nhầm {bg.label} → {bs.label}")
            if not metric["iou_ok"]:
                kinds.append("pos")
                notes.append(f"3D IoU {i3d:.4f} (cần ≥ {cfg['tp_iou_3d'].get(bg.label, 0.5)})")
            if not metric["yaw_ok"]:
                kinds.append("yaw")
                notes.append("yaw " + _yaw_text(yerr))
            if not metric["bottom_ok"]:
                kinds.append("bottom")
                notes.append(f"đáy {'cao' if dz > 0 else 'thấp'} hơn GT {abs(dz) * 100:.1f} cm")
            cmp_idx = len(cmp_vis)
            cmp_vis.append(_box_compact(bs, "err" if kinds else "ok"))
            # These diagnostics are reported by the grader but not separately scored.
            if metric["lw_swapped"]:
                warnings.append(dict(frame=fid, kinds=["swap"], label=bg.label, track=bg.track,
                                     ref_idx=ig, cmp_idx=cmp_idx, st_label=bs.label,
                                     detail=f"Dài × rộng {bs.scale[0]:.2f} × {bs.scale[1]:.2f} m, "
                                            f"đáp án {bg.scale[0]:.2f} × {bg.scale[1]:.2f} m"))
            if kinds:
                issues.append({"frame": fid, "kinds": kinds, "label": bg.label,
                               "track": int(bg.track) if bg.track is not None else None, "st_label": bs.label,
                               "ref_idx": ig, "cmp_idx": cmp_idx, "iou_3d": round(float(i3d), 4),
                               "st_track": bs.track, "tp": metric["tp"],
                               "yaw_err_deg": yerr, "dz_cm": round(dz * 100.0, 1),
                               "detail": "; ".join(notes)})

        for is_, bs in enumerate(s_list):
            if is_ not in matched_s:
                cmp_idx = len(cmp_vis)
                cmp_vis.append(_box_compact(bs, "fp"))
                issues.append({"frame": fid, "kinds": ["fp"], "label": bs.label,
                               "track": int(bs.track) if bs.track is not None else None, "st_label": bs.label,
                               "ref_idx": None, "cmp_idx": cmp_idx, "iou_3d": None, "yaw_err_deg": None,
                               "dz_cm": None, "detail": "box thừa: không có vật thể tương ứng trong đáp án"})

        for i, bg in enumerate(g_list):
            if i not in matched_g:
                issues.append({"frame": fid, "kinds": ["miss"], "label": bg.label,
                               "track": int(bg.track) if bg.track is not None else None, "st_label": None,
                               "ref_idx": i, "cmp_idx": None, "iou_3d": None, "yaw_err_deg": None, "dz_cm": None,
                               "detail": f"bỏ sót {bg.label} ở ({bg.center[0]:.1f}, {bg.center[1]:.1f}) m"})
        for event in switches[fid]:
            issues.append(event)
            cmp_vis[event["cmp_idx"]][11] = "err"
        if tracking.get("graded"):
            order = [(i, j) for i, j, _, _ in pairs] + [(None, j) for j in range(len(s_list)) if j not in matched_s]
            for cmp_idx, (ig, j) in enumerate(order):
                if s_list[j].track is None:
                    target = g_list[ig] if ig is not None else s_list[j]
                    warnings.append(dict(frame=fid, kinds=["noid"], label=target.label, track=target.track,
                                         ref_idx=ig, cmp_idx=cmp_idx, st_label=s_list[j].label,
                                         detail="Hộp học viên thiếu track_id"))
        # cmp_vis begins with the matched boxes, in match_frame order.
        diff[fid] = {"ref": ref_vis, "cmp": cmp_vis, "issues": issues, "warnings": warnings,
                     "graded": True, "stats": stats.get(fid),
                     "matched": [[ig, j] for j, (ig, _, _, _) in enumerate(pairs)]}
    return diff


def run_batch_grading(
    student_items: list[tuple[str, Path]],
    teacher_path: Path,
    out_dir: Path,
    only_annotated: bool = False,
) -> dict[str, Any]:
    """Grade an entire class, run pairwise plagiarism check, summarize common errors & export Excel CSV."""
    gt = load_datumaro(teacher_path)
    t_name = str(teacher_path).lower()
    tracking = "on" if ("scene_02" in t_name or "hard" in t_name or "0103" in t_name) else "off"

    results: list[dict[str, Any]] = []
    loaded_students: list[tuple[str, Any]] = []
    class_fn_counter: Counter[str] = Counter()
    total_yaw_bad = 0
    total_cls_bad = 0
    total_matched = 0

    for label_name, spath in student_items:
        st = load_datumaro(spath)
        loaded_students.append((label_name, st))
        r = grade(gt, st, tracking=tracking, only_annotated=only_annotated)
        sc = float(r["score_100"])
        cert = "ĐẠT CHỨNG CHỈ" if sc >= 85.0 else ("ĐẠT CƠ BẢN" if sc >= 65.0 else "CẦN VẼ LẠI")
        results.append({
            "student": label_name,
            "score_100": round(sc, 2),
            "cert": cert,
            "f1": r["f1"],
            "precision": r["precision"],
            "recall": r["recall"],
            "mean_iou_3d": r["mean_iou_3d"],
            "mean_yaw_deg": r["yaw_err_deg"]["mean"],
            "student_boxes": r["student_boxes"],
            "gt_boxes": r["gt_boxes"],
            "tp": r["tp"],
            "fp": r["fp"],
            "fn": r["fn"],
            "idsw": r["tracking"]["id_switches"],
            "tracking": r["tracking"],
            "_drive_report": r,
            "path": str(spath),
        })
        total_matched += r["matched_pairs"]
        for c, pc in r["per_class"].items():
            fn_c = pc["fn"]
            if fn_c:
                class_fn_counter[c] += fn_c
        for rub in r["rubric"]:
            if rub["key"] == "yaw" and rub["ratio"] is not None:
                total_yaw_bad += round((1.0 - rub["ratio"]) * r["matched_pairs"])
            if rub["key"] == "class" and rub["ratio"] is not None:
                total_cls_bad += round((1.0 - rub["ratio"]) * r["matched_pairs"])

    results.sort(key=lambda x: x["score_100"], reverse=True)

    # Pairwise plagiarism check (>99.5% identical 3D coordinates between 2 students)
    plagiarism_alerts: list[dict[str, Any]] = []
    for i in range(len(loaded_students)):
        name_i, st_i = loaded_students[i]
        for j in range(i + 1, len(loaded_students)):
            name_j, st_j = loaded_students[j]
            r_ij = grade(st_i, st_j, tracking="off", only_annotated=False)
            sim_f1 = r_ij["f1"]
            sim_iou = r_ij["mean_iou_3d"] or 0.0
            if r_ij["gt_boxes"] >= 10 and sim_f1 >= 0.995 and sim_iou >= 0.992:
                plagiarism_alerts.append({
                    "student_a": name_i,
                    "student_b": name_j,
                    "similarity_pct": round(min(sim_f1, sim_iou) * 100.0, 2),
                    "matched_boxes": r_ij["matched_pairs"],
                })

    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "class_grades.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Hạng", "Học viên / File", "Điểm (/100)", "Xếp loại", "F1 (%)", "3D IoU TB", "Yaw TB (°)", "Box HV", "Box GT", "TP", "FP", "FN", "IDSW"])
        for rank, row in enumerate(results, 1):
            w.writerow([
                rank, row["student"], row["score_100"], row["cert"],
                round((row["f1"] or 0) * 100, 1),
                row["mean_iou_3d"] if row["mean_iou_3d"] is not None else "",
                row["mean_yaw_deg"] if row["mean_yaw_deg"] is not None else "",
                row["student_boxes"], row["gt_boxes"], row["tp"], row["fp"], row["fn"], row["idsw"],
            ])

    avg_score = round(sum(x["score_100"] for x in results) / len(results), 2) if results else 0.0
    pass_cert = sum(1 for x in results if x["score_100"] >= 85.0)
    top_missed = [{"class": c, "missed": n} for c, n in class_fn_counter.most_common(3)]

    return {
        "ok": True,
        "count": len(results),
        "avg_score": avg_score,
        "cert_passed": pass_cert,
        "plagiarism_alerts": plagiarism_alerts,
        "common_errors": {
            "top_missed_classes": top_missed,
            "yaw_error_rate_pct": round((total_yaw_bad / total_matched) * 100, 1) if total_matched else 0.0,
            "class_error_rate_pct": round((total_cls_bad / total_matched) * 100, 1) if total_matched else 0.0,
        },
        "csv_path": str(csv_path),
        "rows": results,
    }
