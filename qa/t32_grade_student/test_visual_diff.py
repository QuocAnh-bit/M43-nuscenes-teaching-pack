"""T32+ — Kiểm chứng Visual Diff (converter/consensus_qa.build_student_vs_teacher_diff).

Chạy từ gốc repo:
    python qa/t32_grade_student/test_visual_diff.py --packs data_pack/t23_official

Mỗi test dựng bài học viên giả (từ GT scene_02) với số lỗi biết trước, rồi so số lỗi Visual Diff báo
với số lỗi đã gài và với số FN/FP của grade_student.grade().
"""
from __future__ import annotations

import argparse
import copy
import math
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
import converter.grade_student as G  # noqa: E402
from converter.consensus_qa import build_student_vs_teacher_diff  # noqa: E402

OK = []


def check(name, ok, detail):
    OK.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def write_zip(d, path: Path):
    import json
    import zipfile
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("annotations/default.json", json.dumps(d))


def kinds_count(diff):
    c = Counter()
    for fr in diff.values():
        for i in fr["issues"]:
            for k in i["kinds"]:
                c[k] += 1
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--packs", type=Path, default=Path("data_pack/t23_official"))
    a = ap.parse_args()
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="vdiff_"))
    tz = a.packs / "scene_02_hard_teacher.zip"
    gt = G.load_datumaro(tz)
    names = [l["name"] for l in gt["categories"]["label"]["labels"]]
    rnd = random.Random(11)

    def run(st, tag):
        p = tmp / f"{tag}.zip"
        write_zip(st, p)
        return build_student_vs_teacher_diff(p, tz)

    N = sum(len(it["annotations"]) for it in gt["items"])

    # D1: bài chuẩn -> không lỗi, mọi ref = hit, mọi cmp = ok
    d = run(copy.deepcopy(gt), "perfect")
    sts = Counter(b[11] for fr in d.values() for b in fr["cmp"])
    rfs = Counter(b[11] for fr in d.values() for b in fr["ref"])
    check("D1 bài chuẩn không có lỗi", sum(len(fr["issues"]) for fr in d.values()) == 0
          and set(sts) == {"ok"} and set(rfs) == {"hit"}, f"cmp {dict(sts)}, ref {dict(rfs)}, {N} box")

    # D2: gài lỗi biết trước (tập box rời nhau)
    st = copy.deepcopy(gt)
    allann = [(it, an) for it in st["items"] for an in it["annotations"]]
    cars_long = [(it, an) for it, an in allann if names[an["label_id"]] == "car" and an["scale"][0] >= 4.2]
    cars_any = [(it, an) for it, an in allann if names[an["label_id"]] == "car"]
    used = set()

    def pick(pool, n):
        out = []
        for it, an in rnd.sample(pool, len(pool)):
            if id(an) in used:
                continue
            used.add(id(an))
            out.append((it, an))
            if len(out) == n:
                break
        return out

    shifts = pick(cars_long, 15)
    for it, an in shifts:  # dịch 2 m theo thân xe: IoU ~0.36 < 0.5, vẫn ghép được
        yaw = math.atan2(math.sin(an["rotation"][2]), math.cos(an["rotation"][2]))
        an["position"] = [an["position"][0] + 2 * math.cos(yaw), an["position"][1] + 2 * math.sin(yaw), an["position"][2]]
    flips = pick(allann, 10)
    for it, an in flips:
        an["rotation"] = [an["rotation"][0], an["rotation"][1], an["rotation"][2] + math.pi]
    swaps = pick(cars_any, 8)
    truck = names.index("truck")
    for it, an in swaps:
        an["label_id"] = truck
    lows = pick(allann, 6)
    for it, an in lows:  # đáy thấp hơn 0.3 m
        an["position"] = [an["position"][0], an["position"][1], an["position"][2] - 0.3]
    # sót 12 box (chỉ ở frame còn lại vẫn có box), thừa 7 box
    miss_cand = [(it, an) for it, an in allann if id(an) not in used]
    misses = rnd.sample(miss_cand, 12)
    for it, an in misses:
        it["annotations"].remove(an)
    for it in rnd.sample(st["items"], 7):
        e = copy.deepcopy(it["annotations"][0])
        e["position"] = [e["position"][0] + 150, e["position"][1], e["position"][2]]
        it["annotations"].append(e)
    d = run(st, "mixed")
    kc = kinds_count(d)
    r = G.grade(gt, st, tracking="off")
    check("D2a SÓT: số lỗi 'miss' = 12 gài = FN của grade()", kc["miss"] == 12 == r["fn"], f"miss {kc['miss']}, FN {r['fn']}")
    check("D2b THỪA: số lỗi 'fp' = 7 gài = FP của grade()", kc["fp"] == 7 == r["fp"], f"fp {kc['fp']}, FP {r['fp']}")
    check("D2c lệch vị trí = 15 xe dịch 2 m", kc["pos"] == 15, f"pos {kc['pos']}")
    check("D2d sai yaw = 10 box ngược 180°", kc["yaw"] == 10, f"yaw {kc['yaw']}")
    check("D2e sai class = 8 car→truck", kc["class"] == 8, f"class {kc['class']}")
    check("D2f lệch đáy = 6 box hạ 0.3 m", kc["bottom"] == 6, f"bottom {kc['bottom']}")
    ref_miss = sum(1 for fr in d.values() for b in fr["ref"] if b[11] == "miss")
    cmp_fp = sum(1 for fr in d.values() for b in fr["cmp"] if b[11] == "fp")
    cmp_err = sum(1 for fr in d.values() for b in fr["cmp"] if b[11] == "err")
    n_err_boxes = sum(1 for fr in d.values() for i in fr["issues"] if i["cmp_idx"] is not None and not ({"fp"} & set(i["kinds"])))
    check("D2g tô màu: ref 'miss' = FN, cmp 'fp' = FP, cmp 'err' = số box có lỗi chất lượng",
          ref_miss == r["fn"] and cmp_fp == r["fp"] and cmp_err == n_err_boxes == 15 + 10 + 8 + 6,
          f"ref miss {ref_miss}, cmp fp {cmp_fp}, cmp err {cmp_err}")
    # chỉ số ref_idx/cmp_idx trỏ đúng box
    ok_idx = True
    for fid, fr in d.items():
        for i in fr["issues"]:
            if i["ref_idx"] is not None and not (0 <= i["ref_idx"] < len(fr["ref"])):
                ok_idx = False
            if i["cmp_idx"] is not None and not (0 <= i["cmp_idx"] < len(fr["cmp"])):
                ok_idx = False
            if i["kinds"] == ["miss"] and fr["ref"][i["ref_idx"]][11] != "miss":
                ok_idx = False
            if i["kinds"] == ["fp"] and fr["cmp"][i["cmp_idx"]][11] != "fp":
                ok_idx = False
    check("D2h ref_idx / cmp_idx trỏ đúng box (miss→ref 'miss', fp→cmp 'fp')", ok_idx, "mọi chỉ số hợp lệ")
    ngc = [i for fr in d.values() for i in fr["issues"] if "yaw" in i["kinds"] and "ngược" in i["detail"]]
    check("D2i mô tả yaw ngược 180° đúng", len(ngc) == 10, f"{len(ngc)}/10 dòng ghi 'ngược đầu'")

    # D3: frame trống -> 1 dòng 'empty' thay vì N dòng 'miss'
    st = copy.deepcopy(gt)
    emp = st["items"][3:5]
    n_emp = sum(len(it["annotations"]) for it in emp)
    for it in emp:
        it["annotations"] = []
    d = run(st, "empty")
    kc = kinds_count(d)
    r = G.grade(gt, st, tracking="off")
    check("D3 frame chưa vẽ: 2 dòng 'empty', không có dòng 'miss' lẻ",
          kc["empty"] == 2 and kc["miss"] == 0 and r["fn"] == n_emp,
          f"empty {kc['empty']}, miss {kc['miss']}, FN grade() = {r['fn']} = {n_emp} box của 2 frame")
    n = sum(OK)
    print(f"\n==> {n}/{len(OK)} test PASS")
    return 0 if n == len(OK) else 1


if __name__ == "__main__":
    raise SystemExit(main())
