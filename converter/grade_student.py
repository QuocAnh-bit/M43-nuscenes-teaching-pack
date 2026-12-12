r"""T32 - Chấm bài học viên tự động: so bài export từ CVAT (Datumaro 3D 1.0) với đáp án gói teacher.

File Owner: TV4 (QA & Metrics) — Rule R03.

Cách chạy:
    python converter/grade_student.py \
        --student bai_hoc_vien.zip \            # file export CVAT (zip / thư mục / default.json)
        --teacher scene_02_hard_teacher.zip \   # gói teacher (zip / thư mục / default.json)
        --out-dir grading/scene_02_hard_<ten>   # nơi ghi grading_report.json + grading_report.md

Tùy chọn:
    --tracking auto|on|off      chấm tiêu chí Tracking (mặc định auto: bật khi tên file có scene_02 / hard /
                                0103, tức Scene 2; tắt cho Scene 1 theo bảng điểm teacher_guide.md)
    --only-annotated-frames     chỉ chấm các frame học viên đã vẽ ít nhất 1 box (bài thử 3-5 frame)
    --self-test                 tự kiểm tra hàm IoU/ghép box/ID switch trên dữ liệu tổng hợp

Quy ước hình học (giống verify_gt.py / CVAT):
    position = tâm box (hệ LiDAR), rotation = [rx, ry, rz] với R = Rx·Ry·Rz, scale = [dài, rộng, cao]
    theo trục x, y, z cục bộ của box.
    * Góc hướng (yaw) lấy từ ma trận xoay đầy đủ: yaw = atan2(R[1,0], R[0,0]) (hướng trục x của box).
    * BEV IoU: giao/hợp 2 hình chữ nhật xoay trên mặt phẳng xy (cắt đa giác lồi, không cần thư viện ngoài).
    * 3D IoU: diện tích giao BEV × phần chồng theo z / hợp thể tích (z trong [tâm ± cao/2]);
      bỏ qua pitch/roll vì chỉ vài độ (cùng cách tính của KITTI/nuScenes cho box mặt đất).

Ghép box (mỗi frame, không phân biệt class để đo được lỗi nhãn):
    cặp ứng viên nếu BEV IoU >= match_bev_iou (0.1) HOẶC khoảng cách tâm xy <= match_center_m (1.0 m);
    sắp theo (IoU giảm dần, khoảng cách tăng dần), ghép tham lam 1-1 (cố định, không phụ thuộc thư viện).

Chỉ số:
    * Precision / Recall / F1 theo class: TP = cặp đúng class và 3D IoU >= ngưỡng class
      (car/truck/bus 0.5; pedestrian/motorcycle/bicycle 0.3).
    * Sai góc yaw (°) trên các cặp; phân loại "lệch ~90°" (45–135°) và "ngược ~180°" (> 135°).
    * ID switches (chuẩn CLEAR-MOT): với mỗi track GT, đếm số lần track học viên ghép với nó đổi so với
      lần ghép trước; MOTA = 1 - (FN + FP + IDSW) / số box GT.
    * Điểm theo bảng điểm instructions/teacher_guide.md mục 3 (xem RUBRIC bên dưới); Scene 1 không có
      Tracking nên điểm quy về thang 100 bằng cách chia cho tổng trọng số còn lại (85).
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

CLASSES = ["car", "truck", "bus", "pedestrian", "motorcycle", "bicycle"]

DEFAULTS: dict[str, Any] = {
    "match_bev_iou": 0.1,       # ngưỡng BEV IoU tối thiểu để coi là cùng 1 vật thể
    "match_center_m": 1.0,      # hoặc tâm (xy) cách nhau không quá 1 m (cứu box rất nhỏ / lệch nhiều)
    "tp_iou_3d": {"car": 0.5, "truck": 0.5, "bus": 0.5, "pedestrian": 0.3, "motorcycle": 0.3, "bicycle": 0.3},
    "yaw_ok_deg": 15.0,         # tiêu chí Hướng: sai yaw <= 15°
    "bottom_ok_m": 0.2,         # tiêu chí Đáy box: lệch cao độ đáy <= 20 cm
    # Hệ số phủ (BUG-18): điểm cuối = điểm rubric x ghép / (ghép + sót + thừa). Đặt False để về cách tính cũ.
    "coverage_penalty": True,
}

# Bảng điểm instructions/teacher_guide.md mục 3 (tổng 100%).
RUBRIC: list[tuple[str, str, float]] = [
    ("position_size", "Vị trí & kích thước (3D IoU đạt ngưỡng class)", 20.0),
    ("yaw", "Hướng (yaw) — sai <= 15°, không lệch 90° / ngược 180°", 20.0),
    ("class", "Nhãn class đúng", 30.0),
    ("bottom", "Đáy box chạm mặt đất (lệch đáy <= 20 cm)", 10.0),
    ("tracking", "Tracking — giữ ổn định track_id (chỉ Scene 2)", 15.0),
    ("completeness", "Độ đầy đủ — không bỏ sót vật thể (recall)", 5.0),
]


# ---------------------------------------------------------------------------
# Đọc file Datumaro 3D
# ---------------------------------------------------------------------------


def load_datumaro(path: Path) -> dict[str, Any]:
    """Đọc annotations/default.json từ file .zip, thư mục, hoặc trực tiếp file .json."""
    path = Path(path)
    if path.is_dir():
        cands = sorted(path.rglob("default.json"))
        if not cands:
            raise FileNotFoundError(f"Không thấy annotations/default.json trong {path}")
        return json.loads(cands[0].read_text(encoding="utf-8"))
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as zf:
            names = [n for n in zf.namelist() if n.endswith(".json") and "annotations/" in n]
            if not names:
                raise FileNotFoundError(f"{path.name}: không có annotations/*.json (đây là gói student?)")
            name = "annotations/default.json" if "annotations/default.json" in names else sorted(names)[0]
            return json.load(io.TextIOWrapper(zf.open(name), encoding="utf-8"))
    return json.loads(path.read_text(encoding="utf-8"))


def frame_key(item: dict[str, Any]) -> str:
    """Chuẩn hóa id frame: 'pointcloud/frame_000003.pcd', 'frame_000003_pcd' -> 'frame_000003'."""
    raw = str(item.get("id", ""))
    base = raw.replace("\\", "/").split("/")[-1]
    for suf in (".pcd", ".bin", "_pcd"):
        if base.endswith(suf):
            base = base[: -len(suf)]
    return base


@dataclass
class Box:
    frame: str
    label: str
    center: np.ndarray
    rotation: np.ndarray
    scale: np.ndarray
    track: int | None
    idx: int = 0
    yaw: float = 0.0
    corners_bev: np.ndarray = field(default_factory=lambda: np.zeros((4, 2)))


def rotation_matrix_xyz(rx: float, ry: float, rz: float) -> np.ndarray:
    """R = Rx(rx) · Ry(ry) · Rz(rz) — quy ước cuboid 3D của CVAT/Datumaro 3D (giống verify_gt.py)."""
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rx @ Ry @ Rz


def make_box(frame: str, label: str, position, rotation, scale, track, idx: int = 0) -> Box:
    c = np.asarray(position, dtype=float)
    r = np.asarray(rotation, dtype=float)
    s = np.asarray(scale, dtype=float)
    R = rotation_matrix_xyz(*r)
    yaw = math.atan2(R[1, 0], R[0, 0])
    l, w = s[0] / 2.0, s[1] / 2.0
    ca, sa = math.cos(yaw), math.sin(yaw)
    local = np.array([[l, w], [-l, w], [-l, -w], [l, -w]])  # ngược chiều kim đồng hồ
    corners = local @ np.array([[ca, sa], [-sa, ca]]) + c[:2]
    return Box(frame, label, c, r, s, track, idx, yaw, corners)


def boxes_by_frame(data: dict[str, Any]) -> tuple[dict[str, list[Box]], dict[str, Any]]:
    """Trả về {frame: [Box]} (bỏ box outside=True) và thông tin phụ (nhãn lạ, có track không...)."""
    labels = [lbl["name"] for lbl in data["categories"]["label"]["labels"]]
    out: dict[str, list[Box]] = {}
    info = {"unknown_labels": Counter(), "outside_skipped": 0, "with_track": 0, "without_track": 0, "non_cuboid": 0}
    for item in data["items"]:
        key = frame_key(item)
        lst = out.setdefault(key, [])
        for ann in item.get("annotations", []):
            if ann.get("type") != "cuboid_3d":
                info["non_cuboid"] += 1
                continue
            attrs = ann.get("attributes") or {}
            if attrs.get("outside") is True:
                info["outside_skipped"] += 1
                continue
            name = labels[ann["label_id"]] if 0 <= ann["label_id"] < len(labels) else f"label_{ann['label_id']}"
            if name not in CLASSES:
                info["unknown_labels"][name] += 1
            tr = attrs.get("track_id")
            if tr is None:
                info["without_track"] += 1
            else:
                info["with_track"] += 1
            lst.append(make_box(key, name, ann["position"], ann["rotation"], ann["scale"],
                                None if tr is None else int(tr), len(lst)))
    info["unknown_labels"] = dict(info["unknown_labels"])
    return out, info


# ---------------------------------------------------------------------------
# Hình học: IoU BEV / 3D
# ---------------------------------------------------------------------------


def _clip(subject: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Cắt đa giác lồi `subject` bằng nửa mặt phẳng bên trái cạnh a->b (Sutherland–Hodgman)."""
    if len(subject) == 0:
        return subject
    out = []
    ab = b - a

    def side(p):
        return ab[0] * (p[1] - a[1]) - ab[1] * (p[0] - a[0])

    n = len(subject)
    for i in range(n):
        p, q = subject[i], subject[(i + 1) % n]
        sp, sq = side(p), side(q)
        if sp >= 0:
            out.append(p)
        if (sp >= 0) != (sq >= 0):
            t = sp / (sp - sq)
            out.append(p + t * (q - p))
    return np.array(out) if out else np.zeros((0, 2))


def polygon_area(poly: np.ndarray) -> float:
    if len(poly) < 3:
        return 0.0
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def bev_intersection(b1: Box, b2: Box) -> float:
    # loại nhanh khi 2 box quá xa
    r1 = 0.5 * math.hypot(b1.scale[0], b1.scale[1])
    r2 = 0.5 * math.hypot(b2.scale[0], b2.scale[1])
    if np.linalg.norm(b1.center[:2] - b2.center[:2]) > r1 + r2:
        return 0.0
    poly = b1.corners_bev
    clip = b2.corners_bev
    for i in range(4):
        poly = _clip(poly, clip[i], clip[(i + 1) % 4])
        if len(poly) == 0:
            return 0.0
    return polygon_area(poly)


def iou_bev_3d(b1: Box, b2: Box) -> tuple[float, float]:
    inter = bev_intersection(b1, b2)
    a1 = b1.scale[0] * b1.scale[1]
    a2 = b2.scale[0] * b2.scale[1]
    bev = inter / (a1 + a2 - inter) if inter > 0 else 0.0
    z1 = (b1.center[2] - b1.scale[2] / 2, b1.center[2] + b1.scale[2] / 2)
    z2 = (b2.center[2] - b2.scale[2] / 2, b2.center[2] + b2.scale[2] / 2)
    hz = max(0.0, min(z1[1], z2[1]) - max(z1[0], z2[0]))
    vi = inter * hz
    v1, v2 = a1 * b1.scale[2], a2 * b2.scale[2]
    iou3d = vi / (v1 + v2 - vi) if vi > 0 else 0.0
    return float(bev), float(iou3d)


def yaw_error_deg(a: float, b: float) -> float:
    d = (a - b + math.pi) % (2 * math.pi) - math.pi
    return abs(math.degrees(d))


# ---------------------------------------------------------------------------
# Ghép box + chấm
# ---------------------------------------------------------------------------


def match_frame(gt: list[Box], st: list[Box], cfg: dict[str, Any]) -> list[tuple[int, int, float, float]]:
    """Ghép tham lam 1-1. Trả về [(i_gt, j_student, bev_iou, iou3d)]."""
    cands = []
    for i, g in enumerate(gt):
        for j, s in enumerate(st):
            bev, i3 = iou_bev_3d(g, s)
            dist = float(np.linalg.norm(g.center[:2] - s.center[:2]))
            if bev >= cfg["match_bev_iou"] or dist <= cfg["match_center_m"]:
                cands.append((-bev, dist, i, j, bev, i3))
    cands.sort()
    used_g, used_s, pairs = set(), set(), []
    for _, _, i, j, bev, i3 in cands:
        if i in used_g or j in used_s:
            continue
        used_g.add(i)
        used_s.add(j)
        pairs.append((i, j, bev, i3))
    return pairs


def aligned_boxes(gt_data: dict[str, Any], st_data: dict[str, Any]):
    """Use exactly the same CVAT frame mapping in grading and Visual Diff."""
    gt_frames, gt_info = boxes_by_frame(gt_data)
    st_frames_raw, st_info = boxes_by_frame(st_data)

    # map frame học viên -> frame GT theo id; nếu không trùng id thì ghép theo thứ tự attr.frame
    st_frames: dict[str, list[Box]] = {}
    unmatched_frames = []
    for k, v in st_frames_raw.items():
        if k in gt_frames:
            st_frames[k] = v
        else:
            unmatched_frames.append(k)
    if unmatched_frames and len(st_data["items"]) == len(gt_data["items"]):
        gt_order = [frame_key(it) for it in sorted(gt_data["items"], key=lambda it: it.get("attr", {}).get("frame", 0))]
        st_order = [frame_key(it) for it in sorted(st_data["items"], key=lambda it: it.get("attr", {}).get("frame", 0))]
        for sk, gk in zip(st_order, gt_order):
            st_frames[gk] = st_frames_raw[sk]
        unmatched_frames = []
    return gt_frames, st_frames, gt_info, st_info, unmatched_frames


def pair_metrics(gb: Box, sb: Box, i3: float, cfg: dict[str, Any]) -> dict[str, Any]:
    """Rubric uses raw IoU, yaw rounded to 0.01° and bottom offset to 1 mm."""
    yerr = round(yaw_error_deg(gb.yaw, sb.yaw), 2)
    dz = (sb.center[2] - sb.scale[2] / 2) - (gb.center[2] - gb.scale[2] / 2)
    dz = round(float(dz), 3)
    cls_ok = sb.label == gb.label
    iou_ok = bool(i3 >= cfg["tp_iou_3d"].get(gb.label, 0.5))
    swap_lw = (abs(sb.scale[0] - gb.scale[1]) + abs(sb.scale[1] - gb.scale[0])
               < abs(sb.scale[0] - gb.scale[0]) + abs(sb.scale[1] - gb.scale[1]) - 0.5)
    return {
        "lw_swapped": bool(swap_lw),
        "yaw_err_deg": yerr, "bottom_dz_m": dz,
        "yaw_ok": yerr <= cfg["yaw_ok_deg"], "bottom_ok": abs(dz) <= cfg["bottom_ok_m"],
        "class_ok": cls_ok, "iou_ok": iou_ok, "tp": cls_ok and iou_ok,
    }


def grade(gt_data: dict[str, Any], st_data: dict[str, Any], cfg: dict[str, Any] | None = None,
          tracking: str = "off", only_annotated: bool = False) -> dict[str, Any]:
    cfg = {**DEFAULTS, **(cfg or {})}
    gt_frames, st_frames, gt_info, st_info, unmatched_frames = aligned_boxes(gt_data, st_data)

    frames = sorted(gt_frames)
    if only_annotated:
        frames = [f for f in frames if st_frames.get(f)]
    # tracking: "on" / "off" (main() quy đổi "auto" theo tên scene); không có track_id trong GT thì không chấm
    track_on = tracking == "on" and gt_info["with_track"] > 0

    per_class = {c: Counter() for c in CLASSES}
    pairs_all = []
    fp_total = fn_total = gt_total = st_total = 0
    # Keep the previous matched student ID across gaps, just as in CLEAR-MOT.
    track_ids: dict[int, set] = defaultdict(set)
    last_track = {}
    switches = []
    per_frame = []
    confusion = defaultdict(Counter)

    for f in frames:
        g = gt_frames.get(f, [])
        s = st_frames.get(f, [])
        gt_total += len(g)
        st_total += len(s)
        pairs = match_frame(g, s, cfg)
        mg = {i for i, _, _, _ in pairs}
        ms = {j for _, j, _, _ in pairs}
        fn = len(g) - len(mg)
        fp = len(s) - len(ms)
        fn_total += fn
        fp_total += fp
        tp_f = 0
        # Visual Diff places matched student boxes first, in match_frame order.
        for cmp_idx, (i, j, bev, i3) in enumerate(pairs):
            gb, sb = g[i], s[j]
            metric = pair_metrics(gb, sb, i3, cfg)
            tp_f += metric["tp"]
            confusion[gb.label][sb.label] += 1
            pairs_all.append({
                "frame": f, "gt_label": gb.label, "st_label": sb.label, "gt_track": gb.track, "st_track": sb.track,
                "ref_idx": i, "cmp_idx": cmp_idx, "bev_iou": round(bev, 4), "iou_3d": round(i3, 4),
                "center_err_m": round(float(np.linalg.norm(gb.center - sb.center)), 3),
                **metric,
            })
        for idx, gb in enumerate(g):
            per_class[gb.label]["gt"] += 1
            if idx not in mg:
                per_class[gb.label]["fn"] += 1
        for sb in s:
            if sb.label in per_class:
                per_class[sb.label]["pred"] += 1
        for p in pairs_all[len(pairs_all) - len(pairs):]:
            if p["tp"]:
                per_class[p["gt_label"]]["tp"] += 1
        # lịch sử track để đếm ID switch
        if track_on:
            matched = {i: (j, ci) for ci, (i, j, _, _) in enumerate(pairs)}
            for i, gb in enumerate(g):
                if gb.track is None or i not in matched:
                    continue
                sj, cmp_idx = matched[i]
                sb = s[sj]
                sid = sb.track if sb.track is not None else ("noid", f, sj)
                old = last_track.get(gb.track)
                if old is not None and old != sid:
                    prev = None if isinstance(old, tuple) else old
                    before = "thiếu" if prev is None else str(prev)
                    after = "thiếu" if sb.track is None else str(sb.track)
                    switches.append({
                        "frame": f, "kinds": ["idsw"], "label": gb.label, "st_label": sb.label,
                        "track": gb.track, "prev_track": prev, "st_track": sb.track,
                        "ref_idx": i, "cmp_idx": cmp_idx, "iou_3d": None,
                        "yaw_err_deg": None, "dz_cm": None, "detail": f"ID {before} → {after}",
                    })
                track_ids[gb.track].add(sid)
                last_track[gb.track] = sid
        per_frame.append({"frame": f, "gt": len(g), "student": len(s), "matched": len(pairs), "tp": tp_f,
                          "fn": fn, "fp": fp})

    # ---- tracking (CLEAR-MOT) ----
    idsw = len(switches)
    tracks_eval = len(track_ids)
    tracks_pure = sum(len(ids) == 1 for ids in track_ids.values())
    n_pairs = len(pairs_all)

    def frac(pred) -> float:
        return sum(1 for p in pairs_all if pred(p)) / n_pairs if n_pairs else 0.0

    yaw_errs = [p["yaw_err_deg"] for p in pairs_all]
    crit = {
        "position_size": frac(lambda p: p["iou_ok"]),
        "yaw": frac(lambda p: p["yaw_ok"]),
        "class": frac(lambda p: p["class_ok"]),
        "bottom": frac(lambda p: p["bottom_ok"]),
        "tracking": (tracks_pure / tracks_eval if tracks_eval else 0.0) if track_on else None,
        "completeness": (n_pairs / gt_total) if gt_total else 0.0,
    }
    weights_used = sum(w for k, _, w in RUBRIC if crit[k] is not None)
    score_raw = sum(crit[k] * w for k, _, w in RUBRIC if crit[k] is not None) / weights_used * 100.0
    # Các tiêu chí trên chỉ tính trên box ĐÃ ghép nên box sót (FN) / vẽ thừa (FP) gần như không bị trừ
    # (vẽ 10% box chuẩn vẫn ~95 điểm; vẽ thêm 100% box thừa vẫn 100 điểm). Nhân hệ số phủ để khắc phục.
    union = n_pairs + fn_total + fp_total
    coverage = (n_pairs / union) if union else 1.0
    score = score_raw * coverage if cfg["coverage_penalty"] else score_raw

    classes_out = {}
    for c in CLASSES:
        pc = per_class[c]
        prec = pc["tp"] / pc["pred"] if pc["pred"] else None
        rec = pc["tp"] / pc["gt"] if pc["gt"] else None
        f1 = (2 * prec * rec / (prec + rec)) if prec and rec else (0.0 if (pc["gt"] or pc["pred"]) else None)
        classes_out[c] = {"gt": pc["gt"], "pred": pc["pred"], "tp": pc["tp"], "fn": pc["fn"],
                          "precision": None if prec is None else round(prec, 4),
                          "recall": None if rec is None else round(rec, 4),
                          "f1": None if f1 is None else round(f1, 4)}
    tp_total = sum(per_class[c]["tp"] for c in CLASSES)
    prec_all = tp_total / st_total if st_total else 0.0
    rec_all = tp_total / gt_total if gt_total else 0.0

    worst = sorted(pairs_all, key=lambda p: (p["tp"], p["iou_3d"]))[:15]
    return {
        "frames_graded": len(frames),
        "frames_with_student_boxes": sum(1 for f in frames if st_frames.get(f)),
        "unmatched_student_frames": unmatched_frames,
        "gt_boxes": gt_total, "student_boxes": st_total, "matched_pairs": n_pairs,
        "tp": tp_total, "fp": fp_total, "fn": fn_total,
        "precision": round(prec_all, 4), "recall": round(rec_all, 4),
        "f1": round(2 * prec_all * rec_all / (prec_all + rec_all), 4) if prec_all + rec_all else 0.0,
        "mean_bev_iou": round(float(np.mean([p["bev_iou"] for p in pairs_all])), 4) if n_pairs else None,
        "mean_iou_3d": round(float(np.mean([p["iou_3d"] for p in pairs_all])), 4) if n_pairs else None,
        "yaw_err_deg": {
            "mean": round(float(np.mean(yaw_errs)), 2) if yaw_errs else None,
            "median": round(float(np.median(yaw_errs)), 2) if yaw_errs else None,
            "off_90": sum(1 for y in yaw_errs if 45 <= y <= 135),
            "flipped_180": sum(1 for y in yaw_errs if y > 135),
        },
        "lw_swapped": sum(1 for p in pairs_all if p["lw_swapped"]),
        "tracking": {
            "graded": track_on,
            "events": switches,
            "gt_tracks_evaluated": tracks_eval, "gt_tracks_single_id": tracks_pure, "id_switches": idsw,
            "mota": round(1 - (fn_total + fp_total + idsw) / gt_total, 4) if (track_on and gt_total) else None,
            "student_boxes_without_track_id": st_info["without_track"],
        },
        "per_class": classes_out,
        "confusion": {k: dict(v) for k, v in confusion.items()},
        "rubric": [{"key": k, "criterion": name, "weight": w,
                    "ratio": None if crit[k] is None else round(crit[k], 4),
                    "points": None if crit[k] is None else round(crit[k] * w / weights_used * 100.0, 2)}
                   for k, name, w in RUBRIC],
        "score_raw": round(score_raw, 2),
        "coverage_factor": round(coverage if cfg["coverage_penalty"] else 1.0, 4),
        "score_100": round(score, 2),
        "thresholds": cfg,
        "student_file_info": st_info,
        "per_frame": per_frame,
        "worst_pairs": worst,
    }


# ---------------------------------------------------------------------------
# Báo cáo
# ---------------------------------------------------------------------------


def _fmt(x) -> str:
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.2%}" if x <= 1.0 else f"{x:.2f}"
    return str(x)


def write_reports(r: dict[str, Any], out_dir: Path, student: str, teacher: str) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    jp = out_dir / "grading_report.json"
    jp.write_text(json.dumps({"student": student, "teacher": teacher, **r}, indent=2, ensure_ascii=False),
                  encoding="utf-8")
    L = [f"# Kết quả chấm bài — {Path(student).name}", "",
         f"- Đáp án: `{Path(teacher).name}`",
         f"- Frame được chấm: {r['frames_graded']} (học viên có vẽ ở {r['frames_with_student_boxes']} frame)",
         f"- Box: GT {r['gt_boxes']} · học viên {r['student_boxes']} · ghép được {r['matched_pairs']} · "
         f"TP {r['tp']} · FP {r['fp']} · FN {r['fn']}", "",
         f"## Điểm: **{r['score_100']:.1f} / 100**", "",
         "| Tiêu chí | Trọng số | Tỉ lệ đạt | Điểm (thang 100) |", "|---|---|---|---|"]
    for c in r["rubric"]:
        pts = "không chấm" if c["points"] is None else f"{c['points']:.2f}"
        L.append(f"| {c['criterion']} | {c['weight']:.0f}% | {_fmt(c['ratio'])} | {pts} |")
    if r["rubric"][4]["points"] is None:
        L += ["", "_Không chấm Tracking (Scene 1): điểm quy về thang 100 trên tổng trọng số 85%._"]
    if r["coverage_factor"] < 1.0:
        L += ["", f"**Hệ số phủ {r['coverage_factor']:.2%}** = ghép được / (ghép được + sót + thừa) = "
                  f"{r['matched_pairs']} / ({r['matched_pairs']} + {r['fn']} + {r['fp']}). "
                  f"Điểm rubric {r['score_raw']:.2f} × hệ số phủ = **{r['score_100']:.2f}**."]
    L += ["", "## Chỉ số", "",
          f"- Precision {_fmt(r['precision'])} · Recall {_fmt(r['recall'])} · F1 {_fmt(r['f1'])} "
          f"(TP = ghép được + đúng class + 3D IoU >= {r['thresholds']['tp_iou_3d']['car']} với xe, "
          f">= {r['thresholds']['tp_iou_3d']['pedestrian']} với người/xe máy/xe đạp; tiêu chí Độ đầy đủ chỉ "
          f"tính box có ghép được, nên có thể cao hơn Recall)",
          f"- BEV IoU trung bình {_fmt(r['mean_bev_iou'])} · 3D IoU trung bình {_fmt(r['mean_iou_3d'])}",
          f"- Sai yaw: trung bình {r['yaw_err_deg']['mean']}°, trung vị {r['yaw_err_deg']['median']}°; "
          f"lệch ~90°: {r['yaw_err_deg']['off_90']} box; ngược ~180°: {r['yaw_err_deg']['flipped_180']} box",
          f"- Nhầm dài/rộng: {r['lw_swapped']} box"]
    t = r["tracking"]
    if t["graded"]:
        L.append(f"- Tracking: {t['gt_tracks_single_id']}/{t['gt_tracks_evaluated']} track GT giữ 1 ID · "
                 f"ID switches {t['id_switches']} · MOTA {_fmt(t['mota'])} · "
                 f"box không có track_id: {t['student_boxes_without_track_id']}")
    L += ["", "### Theo class", "", "| Class | GT | Học viên | TP | Precision | Recall | F1 |",
          "|---|---|---|---|---|---|---|"]
    for c, v in r["per_class"].items():
        if v["gt"] or v["pred"]:
            L.append(f"| {c} | {v['gt']} | {v['pred']} | {v['tp']} | {_fmt(v['precision'])} | "
                     f"{_fmt(v['recall'])} | {_fmt(v['f1'])} |")
    L += ["", "### Box cần xem lại (tệ nhất)", "",
          "| Frame | GT | Học viên | 3D IoU | Sai yaw (°) | Lệch đáy (m) |", "|---|---|---|---|---|---|"]
    for p in r["worst_pairs"]:
        if p["tp"]:
            continue
        L.append(f"| {p['frame']} | {p['gt_label']}#{p['gt_track']} | {p['st_label']} | {p['iou_3d']:.2f} | "
                 f"{p['yaw_err_deg']:.1f} | {p['bottom_dz_m']:+.2f} |")
    info = r["student_file_info"]
    if info["unknown_labels"] or r["unmatched_student_frames"]:
        L += ["", f"⚠ Nhãn lạ: {info['unknown_labels']} · Frame không khớp tên: {r['unmatched_student_frames']}"]
    mp = out_dir / "grading_report.md"
    mp.write_text("\n".join(L) + "\n", encoding="utf-8")
    return jp, mp


# ---------------------------------------------------------------------------
# Tự kiểm tra
# ---------------------------------------------------------------------------


def self_test() -> None:
    a = make_box("f", "car", [0, 0, 0], [0, 0, 0], [4, 2, 1.5], 1)
    assert abs(iou_bev_3d(a, a)[0] - 1) < 1e-9 and abs(iou_bev_3d(a, a)[1] - 1) < 1e-9
    b = make_box("f", "car", [1, 0, 0], [0, 0, 0], [4, 2, 1.5], 1)  # lệch 1 m theo chiều dài
    assert abs(iou_bev_3d(a, b)[0] - 3 / 5) < 1e-9
    c = make_box("f", "car", [0, 0, 0], [0, 0, math.pi / 2], [4, 2, 1.5], 1)  # xoay 90°: giao 2x2
    assert abs(iou_bev_3d(a, c)[0] - 4 / 12) < 1e-9
    d = make_box("f", "car", [0, 0, 0.75], [0, 0, 0], [4, 2, 1.5], 1)  # lệch nửa chiều cao
    assert abs(iou_bev_3d(a, d)[1] - (8 * 0.75) / (24 - 6)) < 1e-9
    assert abs(yaw_error_deg(math.pi - 0.01, -math.pi + 0.01) - math.degrees(0.02)) < 1e-9
    print("[self-test] PASS: IoU (trùng, lệch 1 m, xoay 90°, lệch cao), yaw wrap-around")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="M43 T32 — chấm bài học viên 3D cuboid (Datumaro 3D 1.0)")
    ap.add_argument("--student", type=Path, help="Bài học viên export từ CVAT (.zip / thư mục / default.json)")
    ap.add_argument("--teacher", type=Path, help="Gói teacher (.zip / thư mục / default.json)")
    ap.add_argument("--out-dir", type=Path, default=Path("grading"))
    ap.add_argument("--tracking", choices=["auto", "on", "off"], default="auto")
    ap.add_argument("--only-annotated-frames", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        self_test()
        return 0
    if not a.student or not a.teacher:
        ap.error("cần --student và --teacher")
    gt = load_datumaro(a.teacher)
    st = load_datumaro(a.student)
    tracking = a.tracking
    if tracking == "auto":
        # Bảng điểm teacher_guide: Tracking chỉ chấm ở Scene 2 (scene_02_hard / scene-0103)
        name = f"{a.teacher} {a.student}".lower()
        tracking = "on" if ("scene_02" in name or "hard" in name or "0103" in name) else "off"
        print(f"[T32] --tracking auto -> {tracking} (theo tên file teacher/student)")
    r = grade(gt, st, tracking=tracking, only_annotated=a.only_annotated_frames)
    jp, mp = write_reports(r, a.out_dir, str(a.student), str(a.teacher))
    print(f"[T32] {Path(a.student).name}: {r['score_100']:.1f}/100 · P {r['precision']:.3f} R {r['recall']:.3f} "
          f"F1 {r['f1']:.3f} · 3D IoU TB {r['mean_iou_3d']} · IDSW {r['tracking']['id_switches']}")
    print(f"[T32] -> {jp}\n[T32] -> {mp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
