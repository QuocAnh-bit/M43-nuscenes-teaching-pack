"""Tạo đáp án đồng thuận từ nhiều bài vẽ của cùng một cảnh, KHÔNG cần đáp án có sẵn.

Quy trình (mỗi bước đều đo được, không dùng AI gán nhãn):
  1. Loại bài trùng nhau (chép bài): hai bài giống nhau > 99,5 % chỉ giữ một bài.
  2. Soi lỗi không đáp án: chấm từng bài bằng quy luật vật lý (kích thước hợp lý theo loại,
     không đổi kích thước giữa các khung, không lật hướng, không dịch chuyển nhanh hơn tốc độ tối đa,
     không chạy lùi, hộp phải chứa điểm LiDAR) và đo mức đồng ý với các bài còn lại.
  3. Chọn các bài tốt nhất, cho chúng "bỏ phiếu" từng vật thể ở từng khung:
     vật được đa số bài vẽ thì vào đáp án, vật chỉ vài người vẽ thì đưa giảng viên duyệt.
     Vị trí lấy trung vị các bài, kích thước lấy trung vị của cả track (một vật một kích thước).
  4. Mỗi hộp của đáp án có độ tin cậy (bao nhiêu người đồng ý, các hộp khớp nhau tới đâu).

Đầu ra là file Datumaro 3D cùng định dạng đáp án của bộ đề, nhập lại được vào CVAT.
"""
from __future__ import annotations

import io
import json
import math
import re
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np

from converter.grade_student import (
    CLASSES,
    DEFAULTS,
    Box,
    frame_key,
    grade,
    iou_bev_3d,
    load_datumaro,
    make_box,
    match_frame,
    yaw_error_deg,
)

# ---------------------------------------------------------------------------
# Luật vật lý (không cần đáp án)
# ---------------------------------------------------------------------------

RULES: dict[str, tuple[str, str]] = {
    "size": ("Kích thước vô lý", "Dài, rộng hoặc cao nằm ngoài khoảng thường gặp của loại vật thể này."),
    "resize": ("Đổi kích thước", "Cùng một vật nhưng kích thước thay đổi giữa các khung. Vật thật không co giãn."),
    "flip": ("Lật hướng", "Cùng một vật nhưng hướng xoay gần 180° chỉ sau một khung."),
    "turn": ("Xoay quá nhanh", "Xe xoay hướng nhiều hơn mức có thể trong 0,5 giây."),
    "jump": ("Dịch chuyển vô lý", "Vật di chuyển nhanh hơn tốc độ tối đa của loại này giữa hai khung."),
    "backward": ("Ngược chiều chạy", "Xe đang chạy nhưng hộp quay đầu ngược hướng di chuyển."),
    "hollow": ("Hộp rỗng", "Gần như không có điểm LiDAR trong hộp: hộp đặt vào chỗ không có vật."),
}

# Khoảng kích thước (m) chấp nhận được cho mỗi loại: (dài, rộng, cao), mỗi chiều (min, max).
# Rộng hơn thống kê nuScenes một chút để không bắt nhầm xe hiếm (xe cứu thương, xe khớp nối).
SIZE_PRIOR: dict[str, tuple[tuple[float, float], tuple[float, float], tuple[float, float]]] = {
    "car": ((2.6, 6.6), (1.35, 2.6), (1.1, 3.2)),
    "truck": ((3.0, 18.0), (1.6, 3.4), (1.6, 4.8)),
    "bus": ((6.5, 22.0), (2.2, 3.6), (2.4, 4.8)),
    "pedestrian": ((0.2, 1.4), (0.25, 1.3), (0.8, 2.25)),
    "motorcycle": ((1.2, 3.0), (0.45, 1.4), (0.8, 2.1)),
    "bicycle": ((1.0, 2.4), (0.3, 1.1), (0.7, 2.1)),
}
# Tốc độ tối đa hợp lý (m/s) trong cảnh đô thị, đã cộng biên an toàn.
MAX_SPEED = {"car": 32.0, "truck": 28.0, "bus": 25.0, "motorcycle": 32.0, "bicycle": 14.0, "pedestrian": 4.5}
VEHICLES = {"car", "truck", "bus", "motorcycle", "bicycle"}
NOMINAL_DT = 0.5  # giây giữa hai keyframe nuScenes


@dataclass
class SceneContext:
    """Dữ liệu cảm biến của cảnh (không chứa đáp án). Cả hai trường đều có thể thiếu."""
    points: Callable[[str], np.ndarray | None] | None = None
    # frame -> (R 3x3, t 3, thời điểm giây): đổi tọa độ LiDAR sang toàn cục để đo vận tốc thật
    poses: dict[str, tuple[np.ndarray, np.ndarray, float]] | None = None
    frames: list[str] | None = None  # thứ tự khung chuẩn của cảnh


def read_pcd(data: bytes) -> np.ndarray:
    head_end = data.index(b"DATA binary\n") + len(b"DATA binary\n")
    header = data[:head_end].decode("ascii", "replace")
    fields = re.search(r"FIELDS (.+)", header).group(1).split()
    n = int(re.search(r"POINTS (\d+)", header).group(1))
    arr = np.frombuffer(data, dtype="<f4", count=n * len(fields), offset=head_end).reshape(n, len(fields))
    return np.ascontiguousarray(arr[:, :3])


def points_from_student_zip(path: Path) -> tuple[Callable[[str], np.ndarray | None], list[str]]:
    """Đọc đám mây điểm từ gói đề học viên (không có đáp án). Trả (hàm lấy điểm theo khung, thứ tự khung)."""
    zf = zipfile.ZipFile(path)
    names = {Path(n).stem: n for n in zf.namelist() if n.lower().endswith(".pcd")}
    cache: dict[str, np.ndarray | None] = {}

    def get(fid: str) -> np.ndarray | None:
        if fid not in cache:
            name = names.get(fid)
            cache[fid] = read_pcd(zf.read(name)) if name else None
        return cache[fid]

    order = sorted(names, key=lambda s: (int(m.group(1)) if (m := re.search(r"(\d+)$", s)) else 0, s))
    return get, order


def poses_from_nusc(nusc: Any, tokens: list[str], frames: list[str]) -> dict[str, tuple[np.ndarray, np.ndarray, float]] | None:
    """Tư thế LiDAR (hệ toàn cục) của từng khung theo thứ tự mẫu nuScenes của cảnh. Dữ liệu cảm biến, không phải nhãn."""
    if nusc is None or not tokens or len(tokens) < len(frames):
        return None
    from pyquaternion import Quaternion

    out = {}
    for i, fid in enumerate(frames):
        sample = nusc.get("sample", tokens[i])
        sd = nusc.get("sample_data", sample["data"]["LIDAR_TOP"])
        ep = nusc.get("ego_pose", sd["ego_pose_token"])
        cs = nusc.get("calibrated_sensor", sd["calibrated_sensor_token"])
        Re, Rs = Quaternion(ep["rotation"]).rotation_matrix, Quaternion(cs["rotation"]).rotation_matrix
        R = Re @ Rs
        t = Re @ np.asarray(cs["translation"], float) + np.asarray(ep["translation"], float)
        out[fid] = (R, t, sd["timestamp"] / 1e6)
    return out


def _order_key(fid: str) -> tuple[int, str]:
    m = re.search(r"(\d+)$", fid)
    return (int(m.group(1)) if m else 0, fid)


def _global(box: Box, pose: tuple[np.ndarray, np.ndarray, float] | None) -> tuple[np.ndarray, float]:
    """Tâm (x, y) và hướng của hộp trong hệ toàn cục; không có pose thì giữ hệ LiDAR."""
    if pose is None:
        return box.center[:2].astype(float), box.yaw
    R, t, _ = pose
    c = R @ box.center + t
    yaw = box.yaw + math.atan2(R[1, 0], R[0, 0])
    return c[:2], math.atan2(math.sin(yaw), math.cos(yaw))


def _points_in_box(pts: np.ndarray, box: Box) -> int:
    l, w, h = (float(v) for v in box.scale)
    c = box.center
    r = max(l, w) / 2 + 0.5
    near = pts[(np.abs(pts[:, 0] - c[0]) < r) & (np.abs(pts[:, 1] - c[1]) < r) & (np.abs(pts[:, 2] - c[2]) < h / 2 + 0.5)]
    if not len(near):
        return 0
    d = near[:, :2] - c[:2]
    cs, sn = math.cos(-box.yaw), math.sin(-box.yaw)
    lx = d[:, 0] * cs - d[:, 1] * sn
    ly = d[:, 0] * sn + d[:, 1] * cs
    return int(((np.abs(lx) <= l / 2) & (np.abs(ly) <= w / 2) & (np.abs(near[:, 2] - c[2]) <= h / 2)).sum())


def audit_boxes(frames: dict[str, list[Box]], ctx: SceneContext | None = None) -> list[dict[str, Any]]:
    """Soi lỗi không đáp án cho một bài. Mỗi cờ: frame, box_idx, track, label, rule, value."""
    ctx = ctx or SceneContext()
    flags: list[dict[str, Any]] = []
    order = sorted(frames, key=_order_key)
    pos_of = {fid: i for i, fid in enumerate(ctx.frames or order)}

    def flag(fid: str, b: Box, rule: str, value: str) -> None:
        flags.append({"frame": fid, "box_idx": b.idx, "track": b.track, "label": b.label, "rule": rule, "value": value})

    tracks: dict[tuple[str, int], list[tuple[str, Box]]] = defaultdict(list)
    for fid in order:
        pts = ctx.points(fid) if ctx.points else None
        for b in frames[fid]:
            if b.track is not None:
                tracks[(b.label, b.track)].append((fid, b))
            prior = SIZE_PRIOR.get(b.label)
            if prior:
                bad = [f"{name} {float(v):.2f} m" for name, v, (lo, hi) in zip(("dài", "rộng", "cao"), b.scale, prior)
                       if not lo <= float(v) <= hi]
                if bad:
                    flag(fid, b, "size", ", ".join(bad))
            if pts is not None:
                dist = float(np.hypot(*b.center[:2]))
                if dist < 50 and _points_in_box(pts, b) < 2:
                    flag(fid, b, "hollow", f"không có điểm LiDAR, cách xe {dist:.0f} m")

    for (label, tid), seq in tracks.items():
        seq.sort(key=lambda fb: pos_of.get(fb[0], _order_key(fb[0])[0]))
        sizes = np.array([b.scale for _, b in seq], dtype=float)
        med = np.median(sizes, axis=0)
        for fid, b in seq:
            dev = np.abs(b.scale - med)
            if ((dev[:2] > np.maximum(0.3, 0.12 * med[:2])).any()) or (dev[2] > max(0.3, 0.15 * med[2])):
                flag(fid, b, "resize", f"{b.scale[0]:.2f} × {b.scale[1]:.2f} × {b.scale[2]:.2f} m, "
                                       f"các khung khác {med[0]:.2f} × {med[1]:.2f} × {med[2]:.2f} m")
        for (fa, a), (fb, b) in zip(seq, seq[1:]):
            gap = pos_of.get(fb, 0) - pos_of.get(fa, 0)
            if gap < 1:
                continue
            pa, pb = (ctx.poses or {}).get(fa), (ctx.poses or {}).get(fb)
            ca, ya = _global(a, pa)
            cb, yb = _global(b, pb)
            dt = (pb[2] - pa[2]) if pa and pb else gap * NOMINAL_DT
            dt = max(dt, 0.05)
            dyaw = yaw_error_deg(ya, yb)
            if gap == 1 and dyaw > 135:
                flag(fid=fb, b=b, rule="flip", value=f"xoay {dyaw:.0f}° so với khung trước")
            elif gap == 1 and label in VEHICLES - {"bicycle"} and dyaw > (45 if pa and pb else 60):
                flag(fid=fb, b=b, rule="turn", value=f"xoay {dyaw:.0f}° trong {dt:.1f} s")
            if pa and pb:
                speed = float(np.linalg.norm(cb - ca)) / dt
                if speed > MAX_SPEED.get(label, 30.0) + 1.0 / dt:
                    flag(fid=fb, b=b, rule="jump", value=f"di chuyển {speed:.1f} m/s ({speed * 3.6:.0f} km/h)")
                elif label in VEHICLES and speed > 3.0 and gap == 1:
                    move = math.atan2(cb[1] - ca[1], cb[0] - ca[0])
                    heading = math.atan2(math.sin((ya + yb) / 2), math.cos((ya + yb) / 2)) if dyaw < 90 else yb
                    if yaw_error_deg(move, heading) > 150:
                        flag(fid=fb, b=b, rule="backward", value=f"đầu xe ngược hướng chạy ({speed:.1f} m/s)")
    for f in flags:
        f["title"], f["why"] = RULES[f["rule"]]
    flags.sort(key=lambda f: (pos_of.get(f["frame"], 0), f["box_idx"], f["rule"]))
    return flags


# ---------------------------------------------------------------------------
# Đọc bài, căn khung
# ---------------------------------------------------------------------------


@dataclass
class Submission:
    name: str
    path: Path
    data: dict[str, Any]
    frames: dict[str, list[Box]] = field(default_factory=dict)
    flags: list[dict[str, Any]] = field(default_factory=list)
    n_boxes: int = 0


def _aligned(data: dict[str, Any], canon: list[str]) -> dict[str, list[Box]]:
    """Khung của bài theo đúng thứ tự khung chuẩn (trùng id, nếu không thì theo thứ tự attr.frame)."""
    items = sorted(data["items"], key=lambda it: (it.get("attr") or {}).get("frame", 0))
    ids = [frame_key(it) for it in items]
    if canon and not set(ids) & set(canon) and len(ids) == len(canon):
        rename = dict(zip(ids, canon))
    else:
        rename = {k: k for k in ids}
    labels = [lbl["name"] for lbl in data["categories"]["label"]["labels"]]
    out: dict[str, list[Box]] = {}
    for it in items:
        fid = rename[frame_key(it)]
        if canon and fid not in canon:
            continue
        lst = out.setdefault(fid, [])
        for ann in it.get("annotations", []):
            attrs = ann.get("attributes") or {}
            if ann.get("type") != "cuboid_3d" or attrs.get("outside") is True:
                continue
            lid = ann.get("label_id", -1)
            name = labels[lid] if 0 <= lid < len(labels) else f"label_{lid}"
            tr = attrs.get("track_id")
            lst.append(make_box(fid, name, ann["position"], ann["rotation"], ann["scale"],
                                None if tr is None else int(tr), len(lst)))
    for fid in canon or []:
        out.setdefault(fid, [])
    return out


def _datumaro(frames: dict[str, list[Box]], order: list[str]) -> dict[str, Any]:
    """Dựng dữ liệu Datumaro tối thiểu từ hộp đã căn khung, để dùng lại bộ chấm sẵn có."""
    items = []
    for i, fid in enumerate(order):
        anns = []
        for b in frames.get(fid, []):
            attrs = {"track_id": b.track} if b.track is not None else {}
            anns.append({"id": len(anns), "type": "cuboid_3d", "attributes": attrs, "group": 0,
                         "label_id": CLASSES.index(b.label) if b.label in CLASSES else 0,
                         "position": [float(v) for v in b.center], "rotation": [float(v) for v in b.rotation],
                         "scale": [float(v) for v in b.scale]})
        items.append({"id": fid, "attr": {"frame": i}, "annotations": anns})
    return {"categories": {"label": {"labels": [{"name": c, "parent": "", "attributes": []} for c in CLASSES]}},
            "items": items}


def _agreement(a: dict[str, list[Box]], b: dict[str, list[Box]]) -> float:
    """Mức đồng ý giữa hai bài: tỉ lệ vật thể cả hai cùng vẽ (khớp vị trí, cùng loại), dạng F1."""
    same = total = 0
    for fid in set(a) | set(b):
        ba, bb = a.get(fid, []), b.get(fid, [])
        total += len(ba) + len(bb)
        same += sum(1 for i, j, _, _ in match_frame(ba, bb, DEFAULTS) if ba[i].label == bb[j].label)
    return 2.0 * same / total if total else 0.0


def _similarity(a: dict[str, Any], b: dict[str, Any]) -> tuple[float, float, int]:
    r = grade(a, b, tracking="off")
    return float(r["f1"] or 0.0), float(r["mean_iou_3d"] or 0.0), int(r["gt_boxes"])


# ---------------------------------------------------------------------------
# Gộp nhiều bài
# ---------------------------------------------------------------------------


def _circ_mean(angles: list[float], weights: list[float]) -> float:
    s = sum(w * math.sin(a) for a, w in zip(angles, weights))
    c = sum(w * math.cos(a) for a, w in zip(angles, weights))
    return math.atan2(s, c)


class _Tracks:
    """Union-find nối cụm giữa các khung theo track_id của người vẽ, không cho 2 cụm cùng khung nhập làm một."""

    def __init__(self) -> None:
        self.parent: dict[Any, Any] = {}
        self.frames: dict[Any, set[str]] = {}

    def add(self, node: Any, frame: str | None) -> None:
        if node not in self.parent:
            self.parent[node] = node
            self.frames[node] = {frame} if frame else set()

    def find(self, x: Any) -> Any:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: Any, b: Any) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return True
        if self.frames[ra] & self.frames[rb]:
            return False
        self.parent[rb] = ra
        self.frames[ra] |= self.frames.pop(rb)
        return True


def _mark_shared_flags(subs: list[Submission], peers: list[Submission], dup_of: dict[str, str]) -> None:
    """Cờ "chung": đa số người khác vẽ cùng vật đó cũng bị cùng luật đó.

    Khi gần như cả lớp cùng "phạm" một luật trên một vật (ví dụ xe buýt của bộ mô phỏng rộng hơn xe thật,
    hay khung hình không liên tục nên người đi bộ "quay đầu"), đó là đặc điểm của dữ liệu chứ không phải lỗi
    riêng của người vẽ: vẫn báo giảng viên nhưng không trừ điểm hợp lý vật lý của từng người.
    """
    by_box = {s.name: {(f["frame"], f["box_idx"], f["rule"]) for f in s.flags} for s in subs}
    for s in subs:
        others = [p for p in peers if p is not s and dup_of.get(s.name) != p.name and dup_of.get(p.name) != s.name]
        if len(others) < 2:
            continue
        pairs: dict[str, dict[str, dict[int, int]]] = {}
        for f in s.flags:
            fid = f["frame"]
            hit = drew = 0
            for p in others:
                m = pairs.setdefault(p.name, {})
                if fid not in m:
                    m[fid] = {j: i for i, j, _, _ in match_frame(p.frames.get(fid, []), s.frames.get(fid, []), DEFAULTS)}
                i = m[fid].get(f["box_idx"])
                if i is None:
                    continue
                drew += 1
                hit += (fid, p.frames[fid][i].idx, f["rule"]) in by_box[p.name]
            if drew >= 2 and hit * 2 > drew:
                f["shared"] = True


def run_consensus_gt(
    items: list[tuple[str, Path]],
    out_dir: Path,
    ctx: SceneContext | None = None,
    *,
    min_score: float = 60.0,
    max_selected: int = 5,
    min_selected: int = 2,
    teacher_path: Path | None = None,
    gold_path: Path | None = None,
    gold_frames: list[str] | None = None,
    gold_min: float = 80.0,
) -> dict[str, Any]:
    """Toàn bộ quy trình. `teacher_path` (tùy chọn) chỉ dùng để KIỂM CHỨNG sau khi gộp, không ảnh hưởng kết quả.

    Cảnh bẫy (tùy chọn): `gold_path` là đáp án đã biết của MỘT VÀI khung (giảng viên tự vẽ, hoặc khung lấy từ đề có
    đáp án), `gold_frames` giới hạn các khung bẫy. Mỗi bài được chấm riêng trên các khung đó bằng bộ chấm thường; bài
    dưới `gold_min` điểm không được gộp, kể cả khi điểm đồng thuận cao (số đông cùng sai vẫn bị bắt)."""
    ctx = ctx or SceneContext()
    if len(items) < 2:
        return {"ok": False, "error": "Cần ít nhất 2 bài vẽ của cùng một cảnh (nên từ 3 bài)."}
    subs: list[Submission] = []
    for name, path in items:
        try:
            data = load_datumaro(path)
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
            return {"ok": False, "error": f"Không đọc được bài {name}: {exc}"}
        subs.append(Submission(name, Path(path), data))

    canon = list(ctx.frames or [])
    if not canon:
        first = sorted(subs[0].data["items"], key=lambda it: (it.get("attr") or {}).get("frame", 0))
        canon = [frame_key(it) for it in first]
    for s in subs:
        s.frames = _aligned(s.data, canon)
        s.n_boxes = sum(len(v) for v in s.frames.values())
    if sum(1 for s in subs if s.n_boxes) < 2:
        return {"ok": False, "error": "Cần ít nhất 2 bài có hộp 3D cho cảnh này."}
    norm = {s.name: _datumaro(s.frames, canon) for s in subs}

    # Bước 1: bài trùng nhau (chép bài) -------------------------------------------------
    dup_of: dict[str, str] = {}
    copies: list[dict[str, Any]] = []
    for i, a in enumerate(subs):
        for b in subs[i + 1:]:
            if b.name in dup_of or a.name in dup_of or not a.n_boxes or not b.n_boxes:
                continue
            f1, iou, n = _similarity(norm[a.name], norm[b.name])
            if n >= 10 and f1 >= 0.995 and iou >= 0.992:
                dup_of[b.name] = a.name
                copies.append({"a": a.name, "b": b.name, "similarity_pct": round(min(f1, iou) * 100, 2)})

    # Bước 2: soi lỗi không đáp án + đồng ý với người khác ------------------------------
    peers = [s for s in subs if s.name not in dup_of and s.n_boxes]
    rows: list[dict[str, Any]] = []
    for s in subs:
        s.flags = audit_boxes(s.frames, ctx)
    _mark_shared_flags(subs, peers, dup_of)
    for s in subs:
        own = [f for f in s.flags if not f.get("shared")]
        bad = {(f["frame"], f["box_idx"]) for f in own}
        physics = 100.0 * (1 - len(bad) / s.n_boxes) if s.n_boxes else 0.0
        agree = [_agreement(p.frames, s.frames) for p in peers if p is not s and dup_of.get(s.name) != p.name]
        peer = 100.0 * float(np.mean(agree)) if agree else 0.0
        rows.append({
            "name": s.name, "boxes": s.n_boxes,
            "physics": round(physics, 1), "peer": round(peer, 1),
            "score": round(0.5 * physics + 0.5 * peer, 1),
            "flag_boxes": len(bad), "flags": dict(Counter(f["rule"] for f in own)),
            "shared_flags": dict(Counter(f["rule"] for f in s.flags if f.get("shared"))),
            "duplicate_of": dup_of.get(s.name),
        })

    # Bước 2b: cảnh bẫy (khung đã biết đáp án) ------------------------------------------
    gold_info: dict[str, Any] | None = None
    if gold_path is not None:
        g_frames = _aligned(load_datumaro(gold_path), canon)
        g_ids = [f for f in canon if g_frames.get(f) and (not gold_frames or f in set(gold_frames))]
        if g_ids:
            g_norm = _datumaro(g_frames, g_ids)
            for r in rows:
                s = next(x for x in subs if x.name == r["name"])
                g = grade(g_norm, _datumaro(s.frames, g_ids), tracking="off")
                r["gold"] = round(float(g["score_100"] or 0.0), 1)
                # điểm từng khung bẫy: giảng viên thấy bài sai ở khung nào
                r["gold_frames"] = {f: round(float(grade(_datumaro(g_frames, [f]), _datumaro(s.frames, [f]),
                                                         tracking="off")["score_100"] or 0.0), 1) for f in g_ids}
            gold_info = {"frames": g_ids, "boxes": sum(len(g_frames[f]) for f in g_ids), "min": gold_min}

    # Bước 3: chọn bài tốt nhất ---------------------------------------------------------
    ranked = sorted(rows, key=lambda r: (-r["score"], r["name"]))
    selected: list[str] = []
    for r in ranked:
        if r["duplicate_of"]:
            r["status"], r["reason"] = "excluded", f"Trùng bài với {r['duplicate_of']}"
        elif not r["boxes"]:
            r["status"], r["reason"] = "excluded", "Bài trống"
        elif r.get("gold") is not None and r["gold"] < gold_min:
            r["status"], r["reason"] = "excluded", f"Sai cảnh bẫy ({r['gold']:g}/100, cần {gold_min:g})"
        elif r["score"] < min_score:
            r["status"], r["reason"] = "excluded", f"Điểm dưới {min_score:g}"
        elif len(selected) >= max_selected:
            r["status"], r["reason"] = "excluded", f"Đã đủ {max_selected} bài tốt nhất"
        else:
            r["status"], r["reason"] = "selected", "Được chọn để gộp"
            selected.append(r["name"])
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    if len(selected) < min_selected:
        return {"ok": False, "error": f"Chỉ có {len(selected)} bài đạt từ {min_score:g} điểm. Cần ít nhất {min_selected} bài "
                                       "để gộp đáp án: giao thêm cho người khác hoặc để giảng viên duyệt tay.",
                "ranking": ranked, "copies": copies, "gold": gold_info}

    sel = [next(s for s in subs if s.name == n) for n in selected]
    weight = {r["name"]: max(r["score"], 1.0) for r in rows}
    K = len(sel)
    need = max(2, math.ceil(K / 2))

    # Bỏ phiếu từng vật thể ở từng khung
    clusters: list[dict[str, Any]] = []  # {frame, members: [(k, Box)]}
    for fid in canon:
        frame_clusters: list[dict[str, Any]] = []
        for k, s in enumerate(sel):
            boxes = s.frames.get(fid, [])
            reps = [c["members"][0][1] for c in frame_clusters]
            used = set()
            for ic, jb, _, _ in match_frame(reps, boxes, DEFAULTS):
                frame_clusters[ic]["members"].append((k, boxes[jb]))
                used.add(jb)
            for jb, b in enumerate(boxes):
                if jb not in used:
                    frame_clusters.append({"frame": fid, "members": [(k, b)]})
        clusters.extend(frame_clusters)

    tracks = _Tracks()
    for ci, c in enumerate(clusters):
        tracks.add(("c", ci), c["frame"])
    # Nối theo track của người điểm cao trước
    for k in range(K):
        for ci, c in enumerate(clusters):
            for kk, b in c["members"]:
                if kk == k and b.track is not None:
                    key = ("t", k, b.label, b.track)
                    tracks.add(key, None)
                    tracks.union(key, ("c", ci))

    accepted, review = [], []
    for ci, c in enumerate(clusters):
        voters = {k for k, _ in c["members"]}
        c["votes"] = len(voters)
        (accepted if c["votes"] >= need else review).append(ci)

    # Kích thước: trung vị theo cả track (các cụm đã nhận cùng thành phần)
    comp_of = {ci: tracks.find(("c", ci)) for ci in range(len(clusters))}
    comp_sizes: dict[Any, list[np.ndarray]] = defaultdict(list)
    for ci in accepted:
        for _, b in clusters[ci]["members"]:
            comp_sizes[comp_of[ci]].append(b.scale)
    comp_track: dict[Any, int] = {}
    for ci in sorted(accepted, key=lambda i: (canon.index(clusters[i]["frame"]), i)):
        comp_track.setdefault(comp_of[ci], len(comp_track) + 1)

    fused_frames: dict[str, list[dict[str, Any]]] = {fid: [] for fid in canon}
    conf_counts = Counter()
    review_items: list[dict[str, Any]] = []
    for ci in accepted:
        c = clusters[ci]
        members = c["members"]
        ws = [weight[sel[k].name] for k, _ in members]
        votes = Counter()
        for (k, b), w in zip(members, ws):
            votes[b.label] += w
        label, lw = votes.most_common(1)[0]
        class_share = lw / sum(ws)
        # Hướng: nhóm hướng được nhiều người đồng ý nhất
        yaws = [b.yaw for _, b in members]
        best = max(range(len(yaws)), key=lambda i: sum(w for y, w in zip(yaws, ws) if yaw_error_deg(y, yaws[i]) <= 30))
        agree_yaw = [(y, w) for y, w in zip(yaws, ws) if yaw_error_deg(y, yaws[best]) <= 30]
        yaw = _circ_mean([y for y, _ in agree_yaw], [w for _, w in agree_yaw])
        yaw_share = sum(w for _, w in agree_yaw) / sum(ws)
        size = np.median(np.array(comp_sizes[comp_of[ci]]), axis=0)
        cx = float(np.median([b.center[0] for _, b in members]))
        cy = float(np.median([b.center[1] for _, b in members]))
        bottom = float(np.median([b.center[2] - b.scale[2] / 2 for _, b in members]))
        rx = float(np.median([b.rotation[0] for _, b in members]))
        ry = float(np.median([b.rotation[1] for _, b in members]))
        fused = make_box(c["frame"], label, [cx, cy, bottom + size[2] / 2], [rx, ry, yaw], size, comp_track[comp_of[ci]])
        ious = [iou_bev_3d(fused, b)[1] for _, b in members]
        mean_iou = float(np.mean(ious))
        conf = c["votes"] / K
        if conf >= 0.75 and mean_iou >= 0.6 and class_share > 0.99 and yaw_share > 0.99:
            level = "high"
        elif mean_iou >= 0.45 and class_share >= 0.6 and yaw_share >= 0.6:
            level = "medium"
        else:
            level = "low"
        conf_counts[level] += 1
        why = []
        if class_share <= 0.99:
            why.append("người vẽ khác loại vật thể")
        if yaw_share <= 0.99:
            why.append("người vẽ lệch hướng")
        if mean_iou < 0.6:
            why.append(f"các hộp chỉ khớp IoU {mean_iou:.2f}")
        if c["votes"] < K:
            why.append(f"{K - c['votes']}/{K} người không vẽ")
        rec = {"box": fused, "votes": c["votes"], "of": K, "confidence": round(conf, 2), "mean_iou": round(mean_iou, 3),
               "level": level, "why": "; ".join(why), "voters": sorted(sel[k].name for k, _ in members)}
        fused_frames[c["frame"]].append(rec)
    for ci in review:
        c = clusters[ci]
        k, b = c["members"][0]
        review_items.append({"frame": c["frame"], "label": b.label, "votes": c["votes"], "of": K,
                             "voters": sorted({sel[kk].name for kk, _ in c["members"]}), "box": b,
                             "why": f"Chỉ {c['votes']}/{K} người vẽ vật này"})

    # Ghi đáp án đồng thuận (cùng khuôn đáp án của bộ đề)
    base_items = {frame_key(it): it for it in sel[0].data["items"]}
    gt_items, n_boxes = [], 0
    for i, fid in enumerate(canon):
        src = base_items.get(fid) or {}
        anns = []
        recs = sorted(fused_frames[fid], key=lambda r: r["box"].track)
        fused_frames[fid] = recs
        for r in recs:
            b = r["box"]
            anns.append({"id": len(anns), "type": "cuboid_3d",
                         "attributes": {"occluded": False, "track_id": int(b.track), "keyframe": True, "outside": False},
                         "group": 0, "label_id": CLASSES.index(b.label) if b.label in CLASSES else 0,
                         "position": [round(float(v), 6) for v in b.center],
                         "rotation": [round(float(v), 6) for v in b.rotation],
                         "scale": [round(float(v), 4) for v in b.scale]})
        n_boxes += len(anns)
        item = {"id": fid, "attr": {"frame": i}, "annotations": anns}
        for key in ("point_cloud", "related_images"):
            if key in src:
                item[key] = src[key]
        gt_items.append(item)
    gt = {"info": {"source": "BoxCoach3D · Tạo đáp án đồng thuận", "annotators": selected},
          "categories": {"label": {"labels": [{"name": c, "parent": "", "attributes": []} for c in CLASSES],
                                   "attributes": ["occluded", "track_id", "keyframe", "outside"]}},
          "items": gt_items}
    out_dir.mkdir(parents=True, exist_ok=True)
    gt_json = out_dir / "consensus_gt.json"
    gt_json.write_text(json.dumps(gt, ensure_ascii=False), encoding="utf-8")
    gt_zip = out_dir / "consensus_gt.zip"
    with zipfile.ZipFile(gt_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("annotations/default.json", json.dumps(gt, ensure_ascii=False))

    # Soi lỗi lần cuối trên đáp án đã gộp
    final_frames = {fid: [r["box"] for r in recs] for fid, recs in fused_frames.items()}
    for fid, lst in final_frames.items():
        for i, b in enumerate(lst):
            b.idx = i
    final_flags = audit_boxes(final_frames, ctx)

    result: dict[str, Any] = {
        "ok": True,
        "frames": canon,
        "ranking": ranked,
        "copies": copies,
        "selected": selected,
        "need_votes": need,
        "gold": gold_info,
        "consensus": {
            "boxes": n_boxes, "tracks": len(comp_track),
            "high": conf_counts["high"], "medium": conf_counts["medium"], "low": conf_counts["low"],
            "review_minority": len(review_items), "final_flags": len(final_flags),
        },
        "consensus_json": str(gt_json),
        "consensus_zip": str(gt_zip),
        "_fused": fused_frames,
        "_review": review_items,
        "_final_flags": final_flags,
        "_subs": {s.name: s for s in subs},
        "_norm": norm,
    }

    # Kiểm chứng (chỉ khi có đáp án thật): đáp án đồng thuận và thứ hạng có đúng không
    if teacher_path is not None:
        tdata = load_datumaro(teacher_path)
        tnorm = _datumaro(_aligned(tdata, canon), canon)
        g = grade(tnorm, _datumaro(final_frames, canon), tracking="off")
        true_scores = {}
        for s in subs:
            true_scores[s.name] = round(float(grade(tnorm, norm[s.name], tracking="off")["score_100"]), 2)
        for r in ranked:
            r["true_score"] = true_scores[r["name"]]
        best_single = max((true_scores[n] for n in selected), default=0.0)
        result["validation"] = {
            "score_100": round(float(g["score_100"]), 2), "f1": g["f1"], "precision": g["precision"],
            "recall": g["recall"], "mean_iou_3d": g["mean_iou_3d"], "gt_boxes": g["gt_boxes"],
            "best_single": best_single,
            "rank_corr": _spearman([r["score"] for r in ranked if not r["duplicate_of"]],
                                   [r["true_score"] for r in ranked if not r["duplicate_of"]]),
        }
    (out_dir / "consensus_report.json").write_text(json.dumps(public_summary(result), ensure_ascii=False, indent=2),
                                                    encoding="utf-8")
    return result


def _spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 3:
        return None
    ra = np.argsort(np.argsort(-np.asarray(a))).astype(float)
    rb = np.argsort(np.argsort(-np.asarray(b))).astype(float)
    if ra.std() == 0 or rb.std() == 0:
        return None
    return round(float(np.corrcoef(ra, rb)[0, 1]), 3)


def public_summary(result: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in result.items() if not k.startswith("_")}


def _compact(b: Box, status: str) -> list[Any]:
    return [b.label, int(b.track) if b.track is not None else -1,
            round(float(b.center[0]), 2), round(float(b.center[1]), 2), round(float(b.center[2]), 2),
            round(float(b.scale[0]), 2), round(float(b.scale[1]), 2), round(float(b.scale[2]), 2),
            round(float(b.rotation[0]), 3), round(float(b.rotation[1]), 3), round(float(b.rotation[2]), 3), status]


def consensus_overview_diff(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Visual Diff để giảng viên duyệt: `ref` = đáp án đồng thuận (trạng thái theo độ tin cậy),
    `cmp` = vật chỉ vài người vẽ (chưa vào đáp án). `issues` dẫn tới từng chỗ cần duyệt."""
    diff: dict[str, dict[str, Any]] = {}
    review = defaultdict(list)
    for it in result["_review"]:
        review[it["frame"]].append(it)
    flags = defaultdict(list)
    for f in result["_final_flags"]:
        flags[f["frame"]].append(f)
    for fid in result["frames"]:
        recs = result["_fused"].get(fid, [])
        ref = [_compact(r["box"], "hit") for r in recs]
        cmp = [_compact(it["box"], "only_b") for it in review[fid]]
        issues = []
        for i, r in enumerate(recs):
            if r["level"] == "low":
                issues.append({"frame": fid, "kinds": ["review"], "label": r["box"].label, "track": r["box"].track,
                               "ref_idx": i, "cmp_idx": None, "st_label": None,
                               "detail": f"{r['votes']}/{r['of']} người đồng ý · {r['why'] or 'độ tin cậy thấp'}"})
        for f in flags[fid]:
            issues.append({"frame": fid, "kinds": [f["rule"]], "label": f["label"], "track": f["track"],
                           "ref_idx": f["box_idx"], "cmp_idx": None, "st_label": None, "detail": f["value"]})
        for j, it in enumerate(review[fid]):
            issues.append({"frame": fid, "kinds": ["minority"], "label": it["label"], "track": it["box"].track,
                           "ref_idx": None, "cmp_idx": j, "st_label": it["label"],
                           "detail": f"{it['why']}: {', '.join(it['voters'])}"})
        diff[fid] = {"ref": ref, "cmp": cmp, "issues": issues, "graded": True, "matched": [],
                     "conf": [[r["votes"], r["of"], r["level"]] for r in recs]}
    return diff


def submission_flags_diff(result: dict[str, Any], name: str) -> dict[str, dict[str, Any]]:
    """Visual Diff "Soi lỗi không đáp án" của một bài: hộp của bài đó (lớp chính) và các cờ vật lý."""
    sub = result["_subs"][name]
    flags = defaultdict(list)
    for f in sub.flags:
        flags[f["frame"]].append(f)
    diff = {}
    for fid in result["frames"]:
        boxes = sub.frames.get(fid, [])
        bad = {f["box_idx"] for f in flags[fid]}
        diff[fid] = {"ref": [_compact(b, "err" if b.idx in bad else "hit") for b in boxes], "cmp": [],
                     "issues": [{"frame": fid, "kinds": [f["rule"]], "label": f["label"], "track": f["track"],
                                 "ref_idx": f["box_idx"], "cmp_idx": None, "st_label": None, "detail": f["value"]}
                                for f in flags[fid]],
                     "graded": True, "matched": []}
    return diff


if __name__ == "__main__":  # Soi lỗi không đáp án trên đáp án của các bộ đề (đáp án thật phải gần như sạch)
    import sys

    for root in sys.argv[1:]:
        root = Path(root)
        for tz in sorted((root / "teacher").glob("*_teacher.zip")):
            sid = tz.name.removesuffix("_teacher.zip")
            sz = root / "student" / f"{sid}_student.zip"
            get, order = points_from_student_zip(sz) if sz.exists() else (None, [])
            frames = _aligned(load_datumaro(tz), order)
            n = sum(len(v) for v in frames.values())
            fl = audit_boxes(frames, SceneContext(points=get, frames=order or None))
            print(f"{root.name}/{sid}: {n} hộp, {len({(f['frame'], f['box_idx']) for f in fl})} hộp bị cờ",
                  dict(Counter(f["rule"] for f in fl)))
            for f in fl[:5]:
                print("   ", f["frame"], f["label"], f"#{f['track']}", f["rule"], f["value"])
