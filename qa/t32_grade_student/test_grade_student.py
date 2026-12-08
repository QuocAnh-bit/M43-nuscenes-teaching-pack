"""T32 — Kiểm chứng converter/grade_student.py (double-check trước khi dùng chấm bài thật).

Chạy từ gốc repo:
    python qa/t32_grade_student/test_grade_student.py --packs data_pack/t23_official

--packs: thư mục chứa scene_01_easy_teacher.zip, scene_02_hard_teacher.zip (gói chính thức T19).
Mỗi test so kết quả của grade_student.py với giá trị KỲ VỌNG tính độc lập (công thức tay, shapely,
Monte Carlo). In bảng PASS/FAIL và ghi test_results.json.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import random
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path.cwd()))
from converter.grade_student import grade, iou_bev_3d, load_datumaro, make_box, rotation_matrix_xyz  # noqa: E402

RESULTS: list[dict] = []


def check(name: str, ok: bool, detail: str) -> None:
    RESULTS.append({"test": name, "pass": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def anns(d):
    for it in d["items"]:
        for a in it["annotations"]:
            yield it, a


def label_names(d):
    return [l["name"] for l in d["categories"]["label"]["labels"]]


def yaw_of(a):
    R = rotation_matrix_xyz(*a["rotation"])
    return math.atan2(R[1, 0], R[0, 0])


# ---------------------------------------------------------------------------
# 1. Hình học IoU: so với shapely và Monte Carlo
# ---------------------------------------------------------------------------


def test_geometry():
    from shapely.geometry import Polygon

    rng = np.random.default_rng(0)
    worst_bev = worst_3d = 0.0
    n_overlap = 0
    for _ in range(3000):
        s1 = rng.uniform([0.3, 0.3, 0.5], [12, 3, 4])
        s2 = s1 * rng.uniform(0.6, 1.4, 3)
        c1 = np.array([0.0, 0.0, 0.0])
        c2 = rng.normal(0, 1.5, 3)
        y1, y2 = rng.uniform(-math.pi, math.pi, 2)
        b1 = make_box("f", "car", c1, [0, 0, y1], s1, 1)
        b2 = make_box("f", "car", c2, [0, 0, y2], s2, 1)
        bev, i3 = iou_bev_3d(b1, b2)
        p1, p2 = Polygon(b1.corners_bev), Polygon(b2.corners_bev)
        inter = p1.intersection(p2).area
        ref_bev = inter / (p1.area + p2.area - inter)
        hz = max(0.0, min(c1[2] + s1[2] / 2, c2[2] + s2[2] / 2) - max(c1[2] - s1[2] / 2, c2[2] - s2[2] / 2))
        vi = inter * hz
        ref_3d = vi / (p1.area * s1[2] + p2.area * s2[2] - vi)
        worst_bev = max(worst_bev, abs(bev - ref_bev))
        worst_3d = max(worst_3d, abs(i3 - ref_3d))
        n_overlap += inter > 0
    check("G1 BEV/3D IoU so với shapely (3000 cặp box xoay ngẫu nhiên)", worst_bev < 1e-9 and worst_3d < 1e-9,
          f"{n_overlap} cặp có giao; lệch lớn nhất BEV {worst_bev:.2e}, 3D {worst_3d:.2e}")

    # Monte Carlo 3D (độc lập hoàn toàn với code cắt đa giác)
    worst_mc = 0.0
    for k in range(6):
        s1, s2 = np.array([4.5, 1.9, 1.6]), np.array([4.2, 2.0, 1.5])
        c2 = np.array([0.6 * k / 5, 0.3, 0.2])
        b1 = make_box("f", "car", [0, 0, 0], [0, 0, 0.3], s1, 1)
        b2 = make_box("f", "car", c2, [0, 0, 0.3 + 0.15 * k], s2, 1)
        _, i3 = iou_bev_3d(b1, b2)
        pts = rng.uniform([-4, -4, -1.5], [4, 4, 1.5], (400_000, 3))

        def inside(c, yaw, s):
            R = rotation_matrix_xyz(0, 0, yaw)
            loc = (pts - c) @ R
            return np.all(np.abs(loc) <= s / 2, axis=1)

        in1, in2 = inside(np.zeros(3), 0.3, s1), inside(c2, 0.3 + 0.15 * k, s2)
        mc = (in1 & in2).sum() / (in1 | in2).sum()
        worst_mc = max(worst_mc, abs(mc - i3))
    check("G2 3D IoU so với Monte Carlo (400k điểm, 6 cặp)", worst_mc < 0.01, f"lệch lớn nhất {worst_mc:.4f}")

    a = make_box("f", "car", [0, 0, 0], [0, 0, 0], [4, 2, 1.5], 1)
    c = make_box("f", "car", [0, 0, 0], [0, 0, math.pi / 2], [4, 2, 1.5], 1)
    check("G3 công thức tay: xoay 90° box 4×2 -> BEV IoU = 4/12", abs(iou_bev_3d(a, c)[0] - 1 / 3) < 1e-12,
          f"{iou_bev_3d(a, c)[0]:.6f}")


# ---------------------------------------------------------------------------
# 2. Chấm trên GT thật (gói teacher chính thức) với nhiễu có kết quả biết trước
# ---------------------------------------------------------------------------


def run(gt, st, **kw):
    return grade(gt, st, **kw)


def rubric(r, key):
    return next(c for c in r["rubric"] if c["key"] == key)


def test_identity_and_rounding(gt1, gt2):
    for name, gt, trk in (("scene_01_easy", gt1, "off"), ("scene_02_hard", gt2, "on")):
        r = run(gt, copy.deepcopy(gt), tracking=trk)
        n = sum(1 for _ in anns(gt))
        check(f"S1 GT so với chính nó ({name})",
              r["score_100"] == 100 and r["tp"] == n and r["fp"] == 0 and r["fn"] == 0
              and r["tracking"]["id_switches"] == 0,
              f"điểm {r['score_100']}, TP {r['tp']}/{n}, IDSW {r['tracking']['id_switches']}")
        st = copy.deepcopy(gt)
        for _, a in anns(st):
            for k in ("position", "rotation", "scale"):
                a[k] = [round(v, 2) for v in a[k]]
        r = run(gt, st, tracking=trk)
        check(f"S2 GT làm tròn 2 chữ số như CVAT ({name})",
              r["score_100"] == 100 and r["tp"] == n and min(p["iou_3d"] for p in r["worst_pairs"]) > 0.9,
              f"điểm {r['score_100']}, TP {r['tp']}/{n}, 3D IoU nhỏ nhất {min(p['iou_3d'] for p in r['worst_pairs'])}")


def test_perturbations(gt):
    names = label_names(gt)
    all_anns = list(anns(gt))
    N = len(all_anns)
    rnd = random.Random(42)

    # (a) dịch 2.0 m theo hướng thân xe cho 60 box car: IoU kỳ vọng = (l - d) / (l + d)
    #     (l ~ 4.5 m -> IoU ~ 0.38 < 0.5: box vẫn được ghép nhưng không còn là TP)
    st = copy.deepcopy(gt)
    cars = [(it, a) for it, a in anns(st) if names[a["label_id"]] == "car"]
    chosen = rnd.sample(range(len(cars)), 60)
    d = 2.0
    expected = {}
    for k in chosen:
        it, a = cars[k]
        yaw = yaw_of(a)
        a["position"] = [a["position"][0] + d * math.cos(yaw), a["position"][1] + d * math.sin(yaw), a["position"][2]]
        l = a["scale"][0]
        expected[(it["id"], round(a["position"][0], 6))] = (l - d) / (l + d)
    r = run(gt, st, tracking="off")
    # tra lại IoU từng box trong report đầy đủ
    full = grade(gt, st, tracking="off")
    got = [p for p in full_pairs(gt, st) if p["iou_3d"] < 0.999]
    exp_vals = sorted(expected.values())
    got_vals = sorted(p["iou_3d"] for p in got)
    diff = max(abs(x - y) for x, y in zip(exp_vals, got_vals)) if len(got_vals) == len(exp_vals) else 1
    n_fail_exp = sum(1 for v in exp_vals if v < 0.5)
    check("P1 dịch 2 m theo thân xe (60 car): IoU = (l−d)/(l+d)",
          len(got_vals) == 60 and diff < 1e-4 and r["tp"] == N - n_fail_exp,
          f"60/60 box đúng công thức (lệch tối đa {diff:.1e}); {n_fail_exp} box IoU < 0.5 -> TP {r['tp']} = {N}-{n_fail_exp}")

    # (b) ngược 180° cho 30 box, (c) lệch 90° cho 20 box không vuông
    st = copy.deepcopy(gt)
    idx = rnd.sample(range(N), 50)
    lst = list(anns(st))
    for k in idx[:30]:
        lst[k][1]["rotation"] = [lst[k][1]["rotation"][0], lst[k][1]["rotation"][1], lst[k][1]["rotation"][2] + math.pi]
    rot90 = 0
    for k in idx[30:]:
        a = lst[k][1]
        a["rotation"] = [a["rotation"][0], a["rotation"][1], a["rotation"][2] + math.pi / 2]
        rot90 += 1
    r = run(gt, st, tracking="off")
    y = r["yaw_err_deg"]
    check("P2 ngược 180° (30 box) + lệch 90° (20 box)",
          y["flipped_180"] == 30 and y["off_90"] == 20 and abs(rubric(r, "yaw")["ratio"] - (N - 50) / N) < 1e-4,
          f"phát hiện ngược 180°: {y['flipped_180']}, lệch 90°: {y['off_90']}, tỉ lệ yaw đạt "
          f"{rubric(r, 'yaw')['ratio']} (kỳ vọng {(N - 50) / N:.4f})")

    # (d) đổi nhãn 25 car -> truck
    st = copy.deepcopy(gt)
    truck_id = names.index("truck")
    cars = [a for _, a in anns(st) if names[a["label_id"]] == "car"]
    for a in rnd.sample(cars, 25):
        a["label_id"] = truck_id
    r = run(gt, st, tracking="off")
    pc = r["per_class"]
    n_car = sum(1 for _, a in anns(gt) if names[a["label_id"]] == "car")
    n_truck = sum(1 for _, a in anns(gt) if names[a["label_id"]] == "truck")
    exp_truck_p = n_truck / (n_truck + 25)
    check("P3 đổi nhãn 25 car -> truck",
          abs(rubric(r, "class")["ratio"] - (N - 25) / N) < 1e-4 and pc["car"]["recall"] == round((n_car - 25) / n_car, 4)
          and pc["truck"]["precision"] == round(exp_truck_p, 4) and r["confusion"]["car"].get("truck") == 25,
          f"class đạt {rubric(r, 'class')['ratio']} (kỳ vọng {(N - 25) / N:.4f}); car recall {pc['car']['recall']}; "
          f"truck precision {pc['truck']['precision']} (kỳ vọng {exp_truck_p:.4f}); ma trận nhầm car->truck = 25")

    # (e) bỏ sót 40 box, (f) thêm 15 box thừa ở xa
    st = copy.deepcopy(gt)
    rm = set(rnd.sample(range(N), 40))
    k = 0
    for it in st["items"]:
        keep = []
        for a in it["annotations"]:
            if k not in rm:
                keep.append(a)
            k += 1
        it["annotations"] = keep
    for it in rnd.sample(st["items"], 15):
        a = copy.deepcopy(it["annotations"][0]) if it["annotations"] else copy.deepcopy(all_anns[0][1])
        a["position"] = [a["position"][0] + 200, a["position"][1], a["position"][2]]
        a["attributes"]["track_id"] = 99999
        it["annotations"].append(a)
    r = run(gt, st, tracking="off")
    check("P4 bỏ sót 40 box + thêm 15 box thừa",
          r["fn"] == 40 and r["fp"] == 15 and abs(r["recall"] - (N - 40) / N) < 1e-4
          and abs(r["precision"] - (N - 40) / (N - 40 + 15)) < 1e-4
          and abs(rubric(r, "completeness")["ratio"] - (N - 40) / N) < 1e-4,
          f"FN {r['fn']}, FP {r['fp']}, recall {r['recall']} (kỳ vọng {(N - 40) / N:.4f}), precision {r['precision']} "
          f"(kỳ vọng {(N - 40) / (N - 25):.4f})")

    # (g) hạ 0.5 m 10 box (đáy lơ lửng/chìm)
    st = copy.deepcopy(gt)
    for _, a in rnd.sample(list(anns(st)), 10):
        a["position"] = [a["position"][0], a["position"][1], a["position"][2] - 0.5]
    r = run(gt, st, tracking="off")
    check("P5 hạ 0.5 m 10 box", abs(rubric(r, "bottom")["ratio"] - (N - 10) / N) < 1e-4,
          f"đáy đạt {rubric(r, 'bottom')['ratio']} (kỳ vọng {(N - 10) / N:.4f})")

    # (h) đảo dài/rộng 12 car dài (l - w > 1.5 m)
    st = copy.deepcopy(gt)
    longs = [a for _, a in anns(st) if names[a["label_id"]] == "car" and a["scale"][0] - a["scale"][1] > 1.5]
    for a in rnd.sample(longs, 12):
        a["scale"] = [a["scale"][1], a["scale"][0], a["scale"][2]]
    r = run(gt, st, tracking="off")
    check("P6 đảo dài/rộng 12 car", r["lw_swapped"] == 12, f"phát hiện {r['lw_swapped']}/12")

    # ---- BUG-18: box sót / vẽ thừa phải bị trừ điểm (trước đây vẽ 10% box vẫn ~95đ, thêm 100% box thừa vẫn 100đ) ----
    # (i) chỉ vẽ ~10% số box, đều chuẩn tuyệt đối
    st = copy.deepcopy(gt)
    rnd10 = random.Random(7)
    for it in st["items"]:
        it["annotations"] = [a for a in it["annotations"] if rnd10.random() < 0.10]
    kept = sum(1 for _ in anns(st))
    r = run(gt, st, tracking="off")
    r_old = run(gt, st, tracking="off", cfg={"coverage_penalty": False})
    exp_cov = kept / N
    check("P7 chỉ vẽ ~10% box (chuẩn): điểm phải thấp",
          r["fp"] == 0 and r["fn"] == N - kept and abs(r["coverage_factor"] - exp_cov) < 1e-3
          and abs(r["score_100"] - r["score_raw"] * exp_cov) < 0.02 and r["score_100"] < 20 and r_old["score_100"] > 85,
          f"vẽ {kept}/{N} box: điểm {r['score_100']} (hệ số phủ {r['coverage_factor']}, kỳ vọng {exp_cov:.4f}); "
          f"cách tính cũ (coverage_penalty=False) = {r_old['score_100']} (lỗ hổng cũ)")

    # (ii) vẽ đủ + thêm 100% box thừa (nhân đôi, dời xa 30 m): kỳ vọng hệ số phủ = N/(2N) = 0.5
    st = copy.deepcopy(gt)
    for it in st["items"]:
        extra = []
        for a in it["annotations"]:
            b = copy.deepcopy(a)
            b["position"] = [a["position"][0] + 30, a["position"][1], a["position"][2]]
            b["attributes"]["track_id"] = 100000 + len(extra)
            extra.append(b)
        it["annotations"] += extra
    r = run(gt, st, tracking="off")
    r_old = run(gt, st, tracking="off", cfg={"coverage_penalty": False})
    check("P8 vẽ đủ + thêm 100% box thừa: điểm giảm một nửa",
          r["fn"] == 0 and r["fp"] == N and abs(r["coverage_factor"] - 0.5) < 1e-4 and abs(r["score_100"] - r["score_raw"] / 2) < 0.02
          and r_old["score_100"] > 99,
          f"FP {r['fp']}: điểm {r['score_100']} (rubric {r['score_raw']} x phủ {r['coverage_factor']}); cách tính cũ = {r_old['score_100']}")

    # (iii) hệ số phủ đúng công thức ghép/(ghép+sót+thừa), từ kịch bản P4 (sót 40 + thừa 15)
    st = copy.deepcopy(gt)
    rmv = set(random.Random(3).sample(range(N), 40))
    k = 0
    for it in st["items"]:
        keep = []
        for a in it["annotations"]:
            if k not in rmv:
                keep.append(a)
            k += 1
        it["annotations"] = keep
    for it in random.Random(4).sample(st["items"], 15):
        a = copy.deepcopy(all_anns[0][1])
        a["position"] = [a["position"][0] + 200, a["position"][1], a["position"][2]]
        a["attributes"]["track_id"] = 99999
        it["annotations"].append(a)
    r = run(gt, st, tracking="off")
    exp_cov = (N - 40) / (N - 40 + 40 + 15)
    check("P9 hệ số phủ = ghép/(ghép+sót+thừa) (sót 40, thừa 15)",
          r["fn"] == 40 and r["fp"] == 15 and abs(r["coverage_factor"] - exp_cov) < 1e-4
          and abs(r["score_100"] - r["score_raw"] * exp_cov) < 0.02,
          f"phủ {r['coverage_factor']} (kỳ vọng {exp_cov:.4f}); điểm {r['score_100']} = rubric {r['score_raw']} x phủ")


def full_pairs(gt, st):
    """Lấy toàn bộ cặp (grade() chỉ trả 15 cặp tệ nhất) bằng cách gọi lại với hàm nội bộ."""
    from converter import grade_student as g

    gtf, _ = g.boxes_by_frame(gt)
    stf, _ = g.boxes_by_frame(st)
    out = []
    for f, gb in gtf.items():
        sb = stf.get(f, [])
        for i, j, bev, i3 in g.match_frame(gb, sb, g.DEFAULTS):
            out.append({"iou_3d": i3})
    return out


def test_tracking(gt):
    # track -> số frame xuất hiện
    occ = {}
    for it, a in anns(gt):
        occ.setdefault(a["attributes"]["track_id"], []).append(int(it["id"].split("_")[-1]))
    long_tracks = sorted([t for t, f in occ.items() if len(f) >= 6])[:5]

    # (a) 5 track bị đổi ID từ giữa track -> đúng 5 ID switch
    st = copy.deepcopy(gt)
    for t in long_tracks:
        frames = sorted(occ[t])
        mid = frames[len(frames) // 2]
        for it, a in anns(st):
            if a["attributes"]["track_id"] == t and int(it["id"].split("_")[-1]) >= mid:
                a["attributes"]["track_id"] = 100000 + t
    r = run(gt, st, tracking="on")
    T = len(occ)
    check("T1 đổi ID giữa chừng 5 track",
          r["tracking"]["id_switches"] == 5 and r["tracking"]["gt_tracks_single_id"] == T - 5
          and abs(rubric(r, "tracking")["ratio"] - (T - 5) / T) < 1e-4,
          f"IDSW {r['tracking']['id_switches']} (kỳ vọng 5), track giữ 1 ID {r['tracking']['gt_tracks_single_id']}/{T}")

    # (b) gộp nhầm 2 track thành 1 ID (track A dùng ID của track B) -> 0 switch trên GT, nhưng vẫn 1 ID/track
    #     (CLEAR-MOT không phạt gộp nếu không nhảy ID; ghi rõ giới hạn này)
    # (c) học viên vẽ toàn shape không có track_id -> mỗi box một ID: IDSW = tổng (số frame của track - 1)
    st = copy.deepcopy(gt)
    for _, a in anns(st):
        a["attributes"].pop("track_id", None)
        a["attributes"].pop("keyframe", None)
        a["attributes"].pop("outside", None)
    r = run(gt, st, tracking="on")
    exp = sum(len(f) - 1 for f in occ.values())
    single = sum(1 for f in occ.values() if len(f) == 1)
    check("T2 bài không có track_id (vẽ shape rời)",
          r["tracking"]["id_switches"] == exp and r["tracking"]["gt_tracks_single_id"] == single
          and r["tracking"]["student_boxes_without_track_id"] == sum(len(f) for f in occ.values()),
          f"IDSW {r['tracking']['id_switches']} (kỳ vọng {exp}); chỉ {single} track 1-frame được tính giữ ID")

    # (d) mất box giữa track (FN) không tính là switch
    st = copy.deepcopy(gt)
    t = long_tracks[0]
    frames = sorted(occ[t])
    drop = frames[len(frames) // 2]
    for it in st["items"]:
        if int(it["id"].split("_")[-1]) == drop:
            it["annotations"] = [a for a in it["annotations"] if a["attributes"]["track_id"] != t]
    r = run(gt, st, tracking="on")
    check("T3 thiếu 1 box giữa track: FN=1, IDSW=0", r["fn"] == 1 and r["tracking"]["id_switches"] == 0,
          f"FN {r['fn']}, IDSW {r['tracking']['id_switches']}")


def test_format_variants(gt, path_teacher_zip: Path):
    names = label_names(gt)
    # (a) id frame kiểu khác + đảo thứ tự item
    st = copy.deepcopy(gt)
    for it in st["items"]:
        it["id"] = f"pointcloud/{it['id']}.pcd"
    st["items"].reverse()
    r = run(gt, st, tracking="on")
    check("F1 id frame dạng 'pointcloud/frame_xxx.pcd' + đảo thứ tự item", r["score_100"] == 100,
          f"điểm {r['score_100']}")
    # (b) học viên tạo nhãn khác thứ tự (bus, car, ...) -> so theo TÊN nhãn
    st = copy.deepcopy(gt)
    perm = ["bus", "bicycle", "car", "motorcycle", "truck", "pedestrian"]
    st["categories"]["label"]["labels"] = [{"name": n, "parent": "", "attributes": []} for n in perm]
    for _, a in anns(st):
        a["label_id"] = perm.index(names[a["label_id"]])
    r = run(gt, st, tracking="on")
    check("F2 thứ tự nhãn khác config (so theo tên)", r["score_100"] == 100, f"điểm {r['score_100']}")
    # (c) box outside=True bị bỏ qua
    st = copy.deepcopy(gt)
    extra = 0
    for it in st["items"][:10]:
        a = copy.deepcopy(it["annotations"][0])
        a["attributes"]["outside"] = True
        a["position"] = [a["position"][0] + 50, a["position"][1], a["position"][2]]
        it["annotations"].append(a)
        extra += 1
    r = run(gt, st, tracking="on")
    check("F3 box outside=True (CVAT track đã ẩn) không bị tính FP", r["fp"] == 0
          and r["student_file_info"]["outside_skipped"] == extra, f"FP {r['fp']}, bỏ qua {extra} box outside")
    # (d) bài thử chỉ vẽ 5 frame -> --only-annotated-frames
    st = copy.deepcopy(gt)
    for it in st["items"][5:]:
        it["annotations"] = []
    r_all = run(gt, st, tracking="on")
    r_part = run(gt, st, tracking="on", only_annotated=True)
    n5 = sum(len(it["annotations"]) for it in gt["items"][:5])
    check("F4 chỉ vẽ 5 frame: mặc định tính thiếu, --only-annotated-frames chỉ chấm 5 frame",
          r_part["frames_graded"] == 5 and r_part["gt_boxes"] == n5 and r_part["recall"] == 1.0
          and r_all["recall"] < 0.2, f"chế độ thường recall {r_all['recall']}; chỉ frame đã vẽ: "
                                     f"{r_part['frames_graded']} frame, {r_part['gt_boxes']} box, recall {r_part['recall']}")
    # (e) đọc nhầm gói student (không có đáp án) -> báo lỗi rõ ràng
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "x_student.zip"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("pointcloud/frame_000000.pcd", b"")
        try:
            load_datumaro(p)
            ok, msg = False, "không báo lỗi"
        except FileNotFoundError as e:
            ok, msg = True, str(e)
    check("F5 đưa nhầm gói student (không có annotations)", ok, msg)
    # (f) đọc thẳng từ zip teacher
    check("F6 đọc trực tiếp file zip teacher", len(load_datumaro(path_teacher_zip)["items"]) == len(gt["items"]),
          f"{len(gt['items'])} frame")


def test_real_cvat_export(cvat_zip: Path, teacher_zip: Path, example_dir: Path):
    """Bài 'học viên hoàn hảo' export THẬT từ CVAT 2.81.0 (task Pilot T18 scene_01_easy) + bài có nhiễu thực tế."""
    from converter.grade_student import write_reports

    gt = load_datumaro(teacher_zip)
    st = load_datumaro(cvat_zip)
    n_gt = sum(1 for _ in anns(gt))
    r = run(gt, st, tracking="on")
    check("R1 export thật từ CVAT 2.81.0 (track_id/keyframe trong attributes, đã làm tròn 0.01) vs teacher",
          r["score_100"] == 100 and r["tp"] == n_gt and r["fp"] == 0 and r["tracking"]["id_switches"] == 0,
          f"điểm {r['score_100']}, TP {r['tp']}/{n_gt}, 3D IoU TB {r['mean_iou_3d']}, "
          f"{r['tracking']['gt_tracks_single_id']}/{r['tracking']['gt_tracks_evaluated']} track giữ 1 ID")

    # Bài mô phỏng học viên: nhiễu tâm 15 cm, yaw 3°, kích thước ±8%, bỏ sót 3% box, sai nhãn 2%,
    # ngược đầu 1% box (seed cố định) — trên nền file export thật của CVAT
    rng = np.random.default_rng(7)
    names = label_names(st)
    noisy = copy.deepcopy(st)
    miss = flip = wrong = 0
    for it in noisy["items"]:
        keep = []
        for a in it["annotations"]:
            if rng.random() < 0.03:
                miss += 1
                continue
            a["position"] = [round(v + rng.normal(0, 0.15), 2) for v in a["position"][:2]] + [a["position"][2]]
            yaw_noise = rng.normal(0, math.radians(3))
            if rng.random() < 0.01:
                yaw_noise += math.pi
                flip += 1
            a["rotation"] = [0.0, 0.0, round(a["rotation"][2] + yaw_noise, 2)]
            a["scale"] = [round(v * rng.uniform(0.92, 1.08), 2) for v in a["scale"]]
            if rng.random() < 0.02:
                a["label_id"] = (a["label_id"] + 1) % len(names)
                wrong += 1
            keep.append(a)
        it["annotations"] = keep
    r = run(gt, noisy, tracking="off")
    y = r["yaw_err_deg"]
    ok = (r["fn"] == miss and y["flipped_180"] == flip and r["confusion"] and 60 < r["score_100"] < 100
          and abs(rubric(r, "class")["ratio"] - (r["matched_pairs"] - wrong) / r["matched_pairs"]) < 1e-4)
    check("R2 bài mô phỏng có nhiễu trên nền export thật (Scene 1, không chấm tracking)", ok,
          f"điểm {r['score_100']}; bỏ sót {miss} -> FN {r['fn']}; ngược đầu {flip} -> phát hiện {y['flipped_180']}; "
          f"sai nhãn {wrong}; 3D IoU TB {r['mean_iou_3d']}; P {r['precision']} R {r['recall']}")
    write_reports(r, example_dir, "bai_mo_phong_scene_01_easy.zip", teacher_zip.name)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--packs", type=Path, default=Path("data_pack/t23_official"))
    ap.add_argument("--out", type=Path, default=Path("qa/t32_grade_student/test_results.json"))
    ap.add_argument("--cvat-export", type=Path, default=None,
                    help="(tùy chọn) file export Datumaro 3D 1.0 thật từ CVAT của task scene_01_easy")
    ap.add_argument("--example-dir", type=Path, default=Path("qa/t32_grade_student/example_report"))
    a = ap.parse_args()
    z1, z2 = a.packs / "scene_01_easy_teacher.zip", a.packs / "scene_02_hard_teacher.zip"
    gt1, gt2 = load_datumaro(z1), load_datumaro(z2)
    test_geometry()
    test_identity_and_rounding(gt1, gt2)
    test_perturbations(gt2)
    test_tracking(gt2)
    test_format_variants(gt2, z2)
    if a.cvat_export:
        test_real_cvat_export(a.cvat_export, z1, a.example_dir)
    n_ok = sum(r["pass"] for r in RESULTS)
    print(f"\n==> {n_ok}/{len(RESULTS)} test PASS")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"passed": n_ok, "total": len(RESULTS), "results": RESULTS}, indent=2,
                                ensure_ascii=False), encoding="utf-8")
    return 0 if n_ok == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
