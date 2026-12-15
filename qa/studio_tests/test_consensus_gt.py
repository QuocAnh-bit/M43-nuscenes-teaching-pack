"""Kiểm thử "Tạo đáp án đồng thuận": soi lỗi không đáp án, loại bài chép, gộp và kiểm chứng.

Chạy: python qa/studio_tests/test_consensus_gt.py   (cần bộ đề mặc định data_pack/teacher/scene_01_easy_teacher.zip)
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from converter.consensus_gt import (  # noqa: E402
    SceneContext, _aligned, audit_boxes, consensus_overview_diff, points_from_student_zip, run_consensus_gt,
    submission_flags_diff,
)
from converter.consensus_sim import simulate_annotators  # noqa: E402
from converter.grade_student import load_datumaro, make_box  # noqa: E402

TEACHER = REPO / "data_pack" / "teacher" / "scene_01_easy_teacher.zip"
STUDENT = REPO / "data_pack" / "student" / "scene_01_easy_student.zip"  # điểm LiDAR, không có đáp án
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""))


def main() -> int:
    # 1. Luật vật lý trên dữ liệu dựng tay
    car = lambda f, x, L=4.5, yaw=0.0: make_box(f, "car", [x, 0, -1], [0, 0, yaw], [L, 1.9, 1.6], 7)  # noqa: E731
    frames = {"frame_000000": [car("frame_000000", 10)], "frame_000001": [car("frame_000001", 10.5, L=2.0)],
              "frame_000002": [car("frame_000002", 11, yaw=3.1)], "frame_000003": [car("frame_000003", 11.5)]}
    rules = {(f["frame"], f["rule"]) for f in audit_boxes(frames, SceneContext())}
    check("C1 xe dài 4,5 → 2 → 4,5 m: gắn cờ đổi kích thước ở khung 1", ("frame_000001", "resize") in rules, str(rules))
    check("C2 xe dài 2 m: gắn cờ kích thước vô lý", ("frame_000001", "size") in rules)
    check("C3 hướng xoay ~180° sau một khung: gắn cờ lật hướng", ("frame_000002", "flip") in rules)
    check("C4 khung bình thường không bị gắn cờ", not any(f == "frame_000000" for f, _ in rules))

    if not TEACHER.exists():
        check("C5 có đáp án bộ đề mặc định để chạy phần còn lại", False, str(TEACHER))
        return 1
    teacher = load_datumaro(TEACHER)
    canon = [it["id"] for it in sorted(teacher["items"], key=lambda it: it["attr"]["frame"])]
    get, _ = points_from_student_zip(STUDENT)
    ctx = SceneContext(points=get, frames=canon)
    gt_flags = audit_boxes(_aligned(teacher, canon), ctx)
    n_gt = sum(len(it["annotations"]) for it in teacher["items"])
    check("C5 đáp án thật gần như sạch (< 3% hộp bị gắn cờ)", len(gt_flags) < 0.03 * n_gt, f"{len(gt_flags)}/{n_gt}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        items = []
        for i, (name, data) in enumerate(simulate_annotators(teacher), 1):
            p = tmp / f"sub{i}.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            items.append((name, p))
        r = run_consensus_gt(items, tmp / "out", ctx, teacher_path=TEACHER)
        check("C6 gộp thành công", r["ok"], r.get("error", ""))
        rank = {row["name"]: row for row in r["ranking"]}
        copy_row = next(row for row in r["ranking"] if "Chép" in row["name"])
        check("C7 bài chép bị loại, không được gộp", copy_row["status"] == "excluded" and copy_row["duplicate_of"])
        careless = next(row for row in r["ranking"] if "Ẩu" in row["name"])
        check("C8 bài ẩu bị loại vì điểm thấp", careless["status"] == "excluded", str(careless["score"]))
        best = r["ranking"][0]
        check("C9 bài giỏi đứng đầu bảng không cần đáp án", "Giỏi" in best["name"], best["name"])
        v = r["validation"]
        check("C10 đáp án đồng thuận đạt ≥ 90/100 khi so đáp án thật", v["score_100"] >= 90, str(v["score_100"]))
        check("C11 thứ hạng không cần đáp án khớp thứ hạng thật (ρ ≥ 0,8)", (v["rank_corr"] or 0) >= 0.8, str(v["rank_corr"]))
        zip_ok = (tmp / "out" / "consensus_gt.zip").exists()
        gt2 = json.loads((tmp / "out" / "consensus_gt.json").read_text(encoding="utf-8"))
        same_size = True
        sizes: dict[int, set] = {}
        for it in gt2["items"]:
            for a in it["annotations"]:
                sizes.setdefault(a["attributes"]["track_id"], set()).add(tuple(a["scale"]))
        same_size = all(len(s) == 1 for s in sizes.values())
        check("C12 xuất consensus_gt.zip đúng khuôn Datumaro", zip_ok and len(gt2["items"]) == len(canon))
        check("C13 mỗi vật một kích thước duy nhất trong đáp án", same_size)
        ov = consensus_overview_diff(r)
        conf_ok = all(len(f["conf"]) == len(f["ref"]) for f in ov.values())
        check("C14 Visual Diff duyệt có độ tin cậy cho từng hộp", conf_ok)
        fl = submission_flags_diff(r, careless["name"])
        n_issue = sum(len(f["issues"]) for f in fl.values())
        check("C15 Visual Diff soi lỗi vật lý của bài ẩu có lỗi để duyệt", n_issue > 0 and all(
            i["ref_idx"] < len(fl[i["frame"]]["ref"]) for f in fl.values() for i in f["issues"]), str(n_issue))

        # Không đủ bài tốt: chỉ 1 bài đạt ngưỡng → từ chối gộp, báo giảng viên duyệt tay
        r2 = run_consensus_gt(items[:1] + items[3:4], tmp / "out2", ctx, min_score=60)
        check("C16 thiếu bài tốt thì không gộp mà báo giảng viên", not r2["ok"] and "giảng viên" in r2["error"])
        bad = copy.deepcopy(teacher)
        for it in bad["items"]:
            it["annotations"] = []
        pbad = tmp / "empty.json"
        pbad.write_text(json.dumps(bad), encoding="utf-8")
        r3 = run_consensus_gt([("A", items[0][1]), ("Rỗng", pbad)], tmp / "out3", ctx)
        check("C17 chỉ một bài có hộp thì báo lỗi rõ", not r3["ok"])

    failed = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
