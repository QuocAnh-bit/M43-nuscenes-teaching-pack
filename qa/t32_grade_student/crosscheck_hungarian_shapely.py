"""T32 — Đối chiếu ĐỘC LẬP grade_student.py bằng cách cài lại từ đầu với shapely (IoU) + scipy (Hungarian).

Dùng cùng bài mô phỏng R2 (seed 7) trên nền export thật từ CVAT. Nếu số cặp ghép và số TP trùng nhau
thì cách ghép tham lam + cắt đa giác tự viết trong grade_student.py cho cùng kết quả với thư viện chuẩn.

    python qa/t32_grade_student/crosscheck_hungarian_shapely.py \
        --teacher data_pack/t23_official/scene_01_easy_teacher.zip \
        --cvat-export data_pack/t32_cvat_export/m43_t32_cvat_export_task42.zip
(cần shapely và scipy — chỉ dùng cho kiểm chứng, grade_student.py không phụ thuộc 2 thư viện này)
"""
from __future__ import annotations

import argparse
import copy
import math
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment
from shapely.geometry import Polygon

sys.path.insert(0, str(Path.cwd()))
from converter.grade_student import grade, load_datumaro, rotation_matrix_xyz  # noqa: E402

THR = {"car": .5, "truck": .5, "bus": .5, "pedestrian": .3, "motorcycle": .3, "bicycle": .3}


def make_noisy(st):
    rng = np.random.default_rng(7)
    n_lab = len(st["categories"]["label"]["labels"])
    noisy = copy.deepcopy(st)
    for it in noisy["items"]:
        keep = []
        for a in it["annotations"]:
            if rng.random() < 0.03:
                continue
            a["position"] = [round(v + rng.normal(0, 0.15), 2) for v in a["position"][:2]] + [a["position"][2]]
            yn = rng.normal(0, math.radians(3))
            if rng.random() < 0.01:
                yn += math.pi
            a["rotation"] = [0.0, 0.0, round(a["rotation"][2] + yn, 2)]
            a["scale"] = [round(v * rng.uniform(0.92, 1.08), 2) for v in a["scale"]]
            if rng.random() < 0.02:
                a["label_id"] = (a["label_id"] + 1) % n_lab
            keep.append(a)
        it["annotations"] = keep
    return noisy


def poly(a):
    R = rotation_matrix_xyz(*a["rotation"])
    y = math.atan2(R[1, 0], R[0, 0])
    l, w = a["scale"][0] / 2, a["scale"][1] / 2
    c, s = math.cos(y), math.sin(y)
    x0, y0 = a["position"][0], a["position"][1]
    return Polygon([(x0 + x * c - v * s, y0 + x * s + v * c) for x, v in [(l, w), (-l, w), (-l, -w), (l, -w)]])


def iou(a, b):
    pa, pb = poly(a), poly(b)
    inter = pa.intersection(pb).area
    za = (a["position"][2] - a["scale"][2] / 2, a["position"][2] + a["scale"][2] / 2)
    zb = (b["position"][2] - b["scale"][2] / 2, b["position"][2] + b["scale"][2] / 2)
    vi = inter * max(0.0, min(za[1], zb[1]) - max(za[0], zb[0]))
    bev = inter / (pa.area + pb.area - inter) if inter else 0.0
    i3 = vi / (pa.area * a["scale"][2] + pb.area * b["scale"][2] - vi) if vi else 0.0
    return bev, i3


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--teacher", type=Path, required=True)
    ap.add_argument("--cvat-export", type=Path, required=True)
    a = ap.parse_args()
    gt, st = load_datumaro(a.teacher), load_datumaro(a.cvat_export)
    noisy = make_noisy(st)
    gl = [l["name"] for l in gt["categories"]["label"]["labels"]]
    sl = [l["name"] for l in noisy["categories"]["label"]["labels"]]
    sti = {it["id"]: it for it in noisy["items"]}
    pairs = tp = 0
    for it in gt["items"]:
        G, S = it["annotations"], sti[it["id"]]["annotations"]
        if not G or not S:
            continue
        score = np.zeros((len(G), len(S)))
        i3m = np.zeros_like(score)
        ok = np.zeros_like(score, bool)
        for i, g in enumerate(G):
            for j, s in enumerate(S):
                bev, i3 = iou(g, s)
                d = math.hypot(g["position"][0] - s["position"][0], g["position"][1] - s["position"][1])
                ok[i, j] = bev >= 0.1 or d <= 1.0
                score[i, j] = bev if ok[i, j] else 0.0
                i3m[i, j] = i3
        for i, j in zip(*linear_sum_assignment(-score)):
            if not ok[i, j]:
                continue
            pairs += 1
            name = gl[G[i]["label_id"]]
            tp += sl[S[j]["label_id"]] == name and i3m[i, j] >= THR[name]
    r = grade(gt, noisy, tracking="off")
    same = pairs == r["matched_pairs"] and tp == r["tp"]
    print(f"Hungarian + shapely: {pairs} cặp, TP {tp} | grade_student.py: {r['matched_pairs']} cặp, TP {r['tp']} "
          f"-> {'KHỚP' if same else 'LỆCH'}")
    return 0 if same else 1


if __name__ == "__main__":
    raise SystemExit(main())
