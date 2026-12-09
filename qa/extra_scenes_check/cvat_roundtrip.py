#!/usr/bin/env python
"""Round-trip qua CVAT that: import gói student + teacher -> export ngược -> đo sai số "sau CVAT".

Mỗi scene trong config:
  1. Tạo task trên CVAT (nhãn lấy từ instructions/data/label.json), upload `*_student.zip`.
  2. Upload nguyên `*_teacher.zip` làm annotation (Datumaro 3D 1.0).
  3. Export lại annotation từ CVAT (Datumaro 3D 1.0) -> file ZIP thật.
  4. Đo bằng converter/verify_gt.py trên chính file export đó (số điểm LiDAR trong box,
     lệch tâm / kích thước / góc, class, track_id), rồi chấm bằng converter/grade_student.py
     (kỳ vọng: điểm ~100, 0 ID switch).
  5. Xóa các task do chính script này tạo (không đụng task nào khác trên CVAT).

Mật khẩu KHÔNG truyền qua tham số dòng lệnh: script hỏi bằng getpass (hoặc biến môi trường
M43_CVAT_USER / M43_CVAT_PASSWORD / M43_CVAT_TOKEN).

Chạy (từ thư mục gốc repo):
  python converter/build_pack.py --config qa/extra_scenes_check/config_extra_scenes.yaml
  python qa/extra_scenes_check/cvat_roundtrip.py

Chỉ đo lại từ 1 file export đã có (không cần CVAT):
  python qa/extra_scenes_check/cvat_roundtrip.py --measure-only <export.zip> --scene <scene_id> [--config <yaml>]
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "converter"))

from converter.verify_gt import verify_scene_gt  # noqa: E402

DEFAULT_CONFIG = REPO / "qa" / "extra_scenes_check" / "config_extra_scenes.yaml"
LABELS_JSON = REPO / "instructions" / "data" / "label.json"


def prepare_export_dir(export_zip: Path, teacher_dir: Path, work_dir: Path) -> tuple[Path, int]:
    """Dựng thư mục giống gói teacher nhưng annotation lấy từ file export CVAT.

    - Bỏ box `outside` (CVAT thêm keyframe ẩn ở chỗ vật thể bị lọc giữa chừng).
    - Sửa đường dẫn point cloud về tên file (export ghi `pointcloud/frame_xxx.pcd`).
    Trả về (thư mục, số box outside đã bỏ).
    """
    with zipfile.ZipFile(export_zip) as z:
        data = json.loads(z.read("annotations/default.json").decode("utf-8"))
    n_outside = 0
    for item in data["items"]:
        keep = []
        for a in item.get("annotations", []):
            if (a.get("attributes") or {}).get("outside"):
                n_outside += 1
                continue
            keep.append(a)
        item["annotations"] = keep
        pc = item.get("point_cloud") or {}
        if pc.get("path"):
            pc["path"] = Path(pc["path"]).name
    if work_dir.exists():
        shutil.rmtree(work_dir)
    (work_dir / "annotations").mkdir(parents=True)
    shutil.copytree(teacher_dir / "point_clouds", work_dir / "point_clouds")
    (work_dir / "annotations" / "default.json").write_text(json.dumps(data), encoding="utf-8")
    return work_dir, n_outside


def measure(export_zip: Path, config: dict, scene_cfg: dict, teacher_zip: Path, teacher_dir: Path, out_dir: Path) -> dict:
    """Đo 1 file export thật: verify_gt trên export + chấm bằng grade_student."""
    out_dir.mkdir(parents=True, exist_ok=True)
    wd, n_outside = prepare_export_dir(export_zip, teacher_dir, out_dir / "export_dir")
    rep = verify_scene_gt(config, scene_cfg, wd)
    grade_dir = out_dir / "grading"
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", str(REPO / "converter" / "grade_student.py"),
         "--student", str(export_zip), "--teacher", str(teacher_zip),
         "--out-dir", str(grade_dir), "--tracking", "on"],
        capture_output=True, text=True, encoding="utf-8", cwd=REPO,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    g = json.loads((grade_dir / "grading_report.json").read_text(encoding="utf-8")) if (grade_dir / "grading_report.json").exists() else {}
    tr = g.get("tracking") or {}
    shutil.rmtree(wd, ignore_errors=True)  # chỉ giữ kết quả, bỏ bản copy point cloud
    return {
        "scene_id": scene_cfg["id"],
        "nuscenes_name": scene_cfg["nuscenes_name"],
        "boxes_after_cvat": rep["boxes_json"],
        "boxes_gt": rep["boxes_gt"],
        "boxes_matched": rep["boxes_matched"],
        "outside_keyframes_dropped": n_outside,
        "mean_point_error_pct": rep["mean_point_error_pct"],
        "max_point_error_pct": rep["max_point_error_pct"],
        "boxes_with_point_error": rep["boxes_with_point_error"],
        "max_center_err_m": rep["max_center_err_m"],
        "max_size_err_m": rep["max_size_err_m"],
        "max_rotation_err_deg": rep["max_rotation_err_deg"],
        "class_wrong": rep["class_wrong"],
        "tracks": rep["tracks"],
        "tracks_with_many_instances": rep["tracks_with_many_instances"],
        "instances_with_many_tracks": rep["instances_with_many_tracks"],
        "worst_boxes": rep["worst_boxes"],
        "verify_checks": rep["checks"],
        "grade_score_100": g.get("score_100"),
        "grade_tp": g.get("tp"), "grade_fp": g.get("fp"), "grade_fn": g.get("fn"),
        "grade_mean_iou_3d": g.get("mean_iou_3d"),
        "grade_id_switches": tr.get("id_switches"),
        "grade_returncode": proc.returncode,
    }


def credentials() -> dict:
    user = os.environ.get("M43_CVAT_USER", "")
    pwd = os.environ.get("M43_CVAT_PASSWORD", "")
    tok = os.environ.get("M43_CVAT_TOKEN", "")
    if tok:
        return {"api_token": tok}
    if not user:
        user = input("CVAT username: ").strip()
    if not pwd:
        pwd = getpass.getpass(f"CVAT password cho '{user}' (không hiện khi gõ): ")
    return {"username": user, "password": pwd}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--base-url", default="http://localhost:8080")
    ap.add_argument("--only", help="Chỉ chạy 1 scene id")
    ap.add_argument("--keep", action="store_true", help="Không xóa task test trên CVAT sau khi xong")
    ap.add_argument("--measure-only", type=Path, help="Chỉ đo 1 file export có sẵn (cần --scene), không gọi CVAT")
    ap.add_argument("--scene", help="Scene id (dùng với --measure-only)")
    ap.add_argument("--out-dir", type=Path, default=None, help="Mặc định: <output_root>/roundtrip")
    a = ap.parse_args()

    config = yaml.safe_load(a.config.read_text(encoding="utf-8"))
    out_root = a.out_dir or (REPO / config["paths"]["output_root"] / "roundtrip")
    teacher_root = REPO / config["paths"]["teacher_dir"]
    student_root = REPO / config["paths"]["student_dir"]
    scenes = {s["id"]: s for s in config["scenes"]}

    results: list[dict] = []
    if a.measure_only:
        if not a.scene or a.scene not in scenes:
            print(f"Cần --scene một trong: {', '.join(scenes)}")
            return 2
        sc = scenes[a.scene]
        results.append(measure(a.measure_only, config, sc, teacher_root / f"{sc['id']}_teacher.zip",
                               teacher_root / sc["id"], out_root / sc["id"]))
    else:
        from cvat_client import CVATClient  # noqa: E402

        labels = json.loads(LABELS_JSON.read_text(encoding="utf-8"))
        client = CVATClient(a.base_url, **credentials())
        client.login()
        print(f"Đã đăng nhập {a.base_url}")
        created: list[int] = []
        stamp = time.strftime("%m%d-%H%M%S")
        try:
            for sid, sc in scenes.items():
                if a.only and sid != a.only:
                    continue
                tz, sz = teacher_root / f"{sid}_teacher.zip", student_root / f"{sid}_student.zip"
                if not (tz.exists() and sz.exists()):
                    print(f"[BỎ QUA] {sid}: thiếu ZIP, chạy build_pack trước")
                    continue
                print(f"\n=== {sid} ({sc['nuscenes_name']}) ===")
                task = client.create_task(f"M43-EXTRA-{sid}-{stamp}", labels)
                tid = int(task["id"])
                created.append(tid)
                print(f"  task #{tid}: upload student…")
                client.upload_student_zip(tid, sz, wait_sec=300)
                print("  upload teacher (Datumaro 3D 1.0)…")
                client.upload_teacher_annotations(tid, tz, wait_sec=300)
                exp = out_root / sid / f"{sid}_cvat_export.zip"
                print("  export ngược từ CVAT…")
                client.export_task_annotations(tid, exp, wait_sec=300)
                r = measure(exp, config, sc, tz, teacher_root / sid, out_root / sid)
                r["cvat_task_id"] = tid
                results.append(r)
                print(f"  -> sai số điểm TB {r['mean_point_error_pct']}% | tâm max {r['max_center_err_m']:.4f} m | "
                      f"góc max {r['max_rotation_err_deg']:.3f}° | điểm chấm {r['grade_score_100']} | ID switch {r['grade_id_switches']}")
        finally:
            if a.keep:
                print(f"\nGiữ lại task test: {created}")
            else:
                for tid in created:
                    try:
                        ok = client.delete_task(tid)
                        print(f"Đã xóa task test #{tid}" if ok else f"Task #{tid} không còn trên CVAT")
                    except Exception as e:  # noqa: BLE001
                        print(f"[CẢNH BÁO] không xóa được task #{tid}: {e}")

    out_root.mkdir(parents=True, exist_ok=True)
    (out_root / "roundtrip_results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== TỔNG KẾT ===")
    for r in results:
        print(f"{r['scene_id']}: box {r['boxes_matched']}/{r['boxes_gt']} | điểm TB {r['mean_point_error_pct']}% "
              f"(max {r['max_point_error_pct']}%) | tâm {r['max_center_err_m']:.4f} m | kích thước {r['max_size_err_m']:.4f} m | "
              f"góc {r['max_rotation_err_deg']:.3f}° | track {r['tracks']} | chấm {r['grade_score_100']}")
    print(f"Kết quả: {out_root / 'roundtrip_results.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
