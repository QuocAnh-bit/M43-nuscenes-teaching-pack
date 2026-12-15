"""Bài vẽ MÔ PHỎNG nhiều người (chỉ để demo và kiểm chứng "Tạo đáp án đồng thuận").

Lấy đáp án thật của bộ đề rồi thêm sai số giống người vẽ thật ở các mức tay nghề khác nhau:
lệch vị trí, sai kích thước (cố định theo vật hoặc đổi theo khung), lệch hướng, lật hướng,
bỏ sót vật, vẽ thừa hộp, nhầm loại, và một bài chép y nguyên bài khác.
Kết quả luôn được gắn nhãn "Mô phỏng", không bao giờ dùng làm đáp án hay chấm điểm học viên thật.
"""
from __future__ import annotations

import copy
import math
from typing import Any

import numpy as np

PROFILES: list[tuple[str, dict[str, float]]] = [
    ("Giỏi", dict(pos=0.06, size=0.03, yaw=1.5, miss_track=0.02, miss=0.02, fp=0.0, flip=0.0, resize=0.0, cls=0.0)),
    ("Khá", dict(pos=0.14, size=0.06, yaw=3.0, miss_track=0.05, miss=0.05, fp=0.02, flip=0.01, resize=0.02, cls=0.03)),
    ("Trung bình", dict(pos=0.28, size=0.10, yaw=6.0, miss_track=0.10, miss=0.10, fp=0.05, flip=0.04, resize=0.08, cls=0.06)),
    ("Ẩu", dict(pos=0.55, size=0.18, yaw=12.0, miss_track=0.25, miss=0.20, fp=0.12, flip=0.10, resize=0.22, cls=0.12)),
]
# Bộ bài mẫu để TRÌNH DIỄN: sai số nhỏ (dưới ngưỡng gộp) như người vẽ cẩn thận, còn lỗi thì có chủ đích, theo
# CẢ TRACK như người thật (ngược đầu 180° cả đường đi, sai hẳn kích thước, nhầm loại, bỏ sót cả vật), nên mỗi
# thẻ cần duyệt đều chỉ ra một lỗi nhìn thấy rõ. Bài "Ẩu" giữ nhiều lỗi để thấy rõ khi xếp hạng (không được gộp).
DEMO_CLEAR_PROFILES: list[tuple[str, dict[str, float]]] = [
    ("Giỏi", dict(pos=0.03, size=0.015, yaw=0.8, miss_track=0.0, miss=0.0, fp=0.0, flip=0.0, resize=0.0, cls=0.0)),
    ("Khá", dict(pos=0.05, size=0.025, yaw=1.5, miss_track=0.03, miss=0.0, fp=0.0, flip=0.0, resize=0.0, cls=0.0,
                 cls_track=0.03)),
    ("Trung bình", dict(pos=0.08, size=0.035, yaw=2.5, miss_track=0.05, miss=0.0, fp=0.0, flip=0.0, resize=0.0, cls=0.0,
                        flip_track=0.08, resize_track=0.06)),
    # rõ ràng dưới ngưỡng chọn bài mặc định (60 điểm) ở mọi cảnh, để thấy bài ẩu bị loại khỏi bản gộp
    ("Ẩu", dict(pos=0.8, size=0.25, yaw=18.0, miss_track=0.35, miss=0.25, fp=0.15, flip=0.15, resize=0.3, cls=0.15)),
]
CONFUSE = {"car": "truck", "truck": "car", "bus": "truck", "bicycle": "motorcycle", "motorcycle": "bicycle",
           "pedestrian": "pedestrian"}


def _perturb(data: dict[str, Any], prof: dict[str, float], rng: np.random.Generator, id_offset: int) -> dict[str, Any]:
    out = copy.deepcopy(data)
    labels = [lbl["name"] for lbl in out["categories"]["label"]["labels"]]
    tracks: dict[int, dict[str, Any]] = {}
    next_fp = 9000 + id_offset

    def track_state(tid: int, label: str) -> dict[str, Any]:
        if tid not in tracks:
            tracks[tid] = {
                "skip": rng.random() < prof["miss_track"],
                "size": 1 + rng.normal(0, prof["size"], 3),
                "label": CONFUSE.get(label, label) if rng.random() < prof["cls"] + prof.get("cls_track", 0.0) else label,
                # cả track bị quay ngược
                "flip": rng.random() < prof["flip"] * 0.5 + prof.get("flip_track", 0.0),
            }
            if rng.random() < prof.get("resize_track", 0.0):   # cả track sai hẳn kích thước (to hoặc nhỏ ~30%)
                tracks[tid]["size"] = tracks[tid]["size"] * (1.3 if rng.random() < 0.5 else 0.72)
        return tracks[tid]

    for item in out["items"]:
        keep = []
        for ann in item.get("annotations", []):
            if ann.get("type") != "cuboid_3d" or (ann.get("attributes") or {}).get("outside") is True:
                continue
            attrs = ann.setdefault("attributes", {})
            tid = int(attrs.get("track_id", -1))
            st = track_state(tid, labels[ann["label_id"]])
            if st["skip"] or rng.random() < prof["miss"]:
                continue
            pos = np.asarray(ann["position"], float)
            pos[:2] += rng.normal(0, prof["pos"], 2)
            pos[2] += rng.normal(0, prof["pos"] / 2)
            scale = np.asarray(ann["scale"], float) * st["size"]
            if rng.random() < prof["resize"]:
                scale = scale * rng.uniform(0.7, 1.35, 3)
            rot = list(ann["rotation"])
            rot[2] += math.radians(rng.normal(0, prof["yaw"]))
            if st["flip"] or rng.random() < prof["flip"] * 0.5:
                rot[2] += math.pi
            rot[2] = math.atan2(math.sin(rot[2]), math.cos(rot[2]))
            ann["position"] = [round(float(v), 4) for v in pos]
            ann["scale"] = [round(max(0.2, float(v)), 3) for v in scale]
            ann["rotation"] = [round(float(v), 5) for v in rot]
            ann["label_id"] = labels.index(st["label"]) if st["label"] in labels else ann["label_id"]
            attrs["track_id"] = tid + id_offset if tid >= 0 else tid
            keep.append(ann)
        n_fp = rng.binomial(max(len(keep), 1), prof["fp"]) if prof["fp"] else 0
        for _ in range(n_fp):
            r, a = rng.uniform(6, 35), rng.uniform(-math.pi, math.pi)
            keep.append({"id": 0, "type": "cuboid_3d", "group": 0, "label_id": labels.index("car") if "car" in labels else 0,
                         "attributes": {"occluded": False, "track_id": next_fp, "keyframe": True, "outside": False},
                         "position": [round(r * math.cos(a), 3), round(r * math.sin(a), 3), -0.9],
                         "rotation": [0.0, 0.0, round(rng.uniform(-math.pi, math.pi), 4)],
                         "scale": [4.5, 1.9, 1.6]})
            next_fp += 1
        for i, ann in enumerate(keep):
            ann["id"] = i
        item["annotations"] = keep
    return out


def simulate_annotators(teacher: dict[str, Any], seed: int = 7, with_copy: bool = True,
                        profiles: list[tuple[str, dict[str, float]]] | None = None) -> list[tuple[str, dict[str, Any]]]:
    """Trả về [(tên, dữ liệu Datumaro)] cho 4 mức tay nghề và (tùy chọn) một bài chép."""
    rng = np.random.default_rng(seed)
    subs = []
    for k, (level, prof) in enumerate(profiles or PROFILES):
        subs.append((f"Mô phỏng {k + 1} · {level}", _perturb(teacher, prof, rng, 100 * (k + 1))))
    if with_copy:
        subs.append((f"Mô phỏng {len(subs) + 1} · Chép bài 1", copy.deepcopy(subs[0][1])))
    return subs
