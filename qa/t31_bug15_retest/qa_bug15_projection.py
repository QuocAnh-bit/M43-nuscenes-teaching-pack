"""QA retest BUG-15 (T31 preview_qa.py): độc lập kiểm phép biến đổi LiDAR -> CAM_FRONT.

Khác TC-16 của TV3 (khớp theo tâm, 10 frame đầu scene-0061), script này:
  * chạy đủ 2 scene, mọi keyframe;
  * khớp CHẶT theo annotation_token: box devkit ở hệ LiDAR và box devkit ở hệ camera
    (nusc.get_sample_data(..., box_vis_level=BoxVisibility.NONE)) của cùng 1 annotation;
  * so 8 đỉnh 3D (mét) và 8 đỉnh 2D (pixel, chỉ khi đủ 8 đỉnh nằm trước camera);
  * so thêm với box trong annotations/default.json của gói teacher chính thức (T19);
  * test âm tính: công thức cũ (R_cs_c thay vì R_cs_c.T) phải bị phát hiện.

Chạy từ gốc repo của nhánh T31 (cần ./data/nuScenes-mini và gói teacher đã giải nén):
    python qa/t31_bug15_retest/qa_bug15_projection.py --teacher-dir data_pack/teacher
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import yaml
from nuscenes.nuscenes import NuScenes
from nuscenes.utils.geometry_utils import BoxVisibility

sys.path.insert(0, str(Path.cwd()))
from converter.preview_qa import (  # noqa: E402
    box_corners_lidar,
    camera_intrinsic,
    lidar_to_camera_transform,
    project_points,
    rotation_matrix_from_quaternion,
)


def old_buggy_transform(lidar_cs, camera_cs, lidar_ego, camera_ego):
    """Công thức trước khi sửa BUG-15: dùng R_cs_c thay vì R_cs_c.T ở bước Ego -> Sensor."""
    r_cs_l = rotation_matrix_from_quaternion(lidar_cs["rotation"])
    r_cs_c = rotation_matrix_from_quaternion(camera_cs["rotation"])
    r_ego_l = rotation_matrix_from_quaternion(lidar_ego["rotation"])
    r_ego_c = rotation_matrix_from_quaternion(camera_ego["rotation"])
    t_cs_l, t_cs_c = np.asarray(lidar_cs["translation"]), np.asarray(camera_cs["translation"])
    t_ego_l, t_ego_c = np.asarray(lidar_ego["translation"]), np.asarray(camera_ego["translation"])
    r = r_cs_c @ r_ego_c.T @ r_ego_l @ r_cs_l
    t = r_cs_c @ (r_ego_c.T @ (r_ego_l @ t_cs_l + t_ego_l - t_ego_c) - t_cs_c)
    return r, t


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("converter/config.yaml"))
    ap.add_argument("--teacher-dir", type=Path, default=Path("data_pack/teacher"))
    ap.add_argument("--out", type=Path, default=Path("qa/t31_bug15_retest/bug15_retest.json"))
    a = ap.parse_args()
    cfg = yaml.safe_load(a.config.read_text(encoding="utf-8"))
    nusc = NuScenes(cfg["paths"]["nuscenes_version"], cfg["paths"]["nuscenes_dataroot"], verbose=False)
    lid_ch, cam_ch = cfg["sensors"]["lidar_channel"], cfg["sensors"]["camera_channel"]
    report = {}
    for sc in cfg["scenes"]:
        scene = next(s for s in nusc.scene if s["name"] == sc["nuscenes_name"])
        tok, samples = scene["first_sample_token"], []
        while tok:
            samples.append(tok)
            tok = nusc.get("sample", tok)["next"]
        samples = samples[: sc.get("max_keyframes") or None]
        teacher = json.loads((a.teacher_dir / sc["id"] / "annotations" / "default.json").read_text(encoding="utf-8"))
        assert len(teacher["items"]) == len(samples)
        s = dict(frames=len(samples), ann_pairs=0, max_corner_err_m=0.0, max_uv_err_px=0.0, uv_boxes=0,
                 teacher_boxes=0, teacher_matched=0, teacher_max_corner_err_m=0.0,
                 old_formula_max_corner_err_m=0.0)
        for item, stok in zip(teacher["items"], samples):
            smp = nusc.get("sample", stok)
            lsd = nusc.get("sample_data", smp["data"][lid_ch])
            csd = nusc.get("sample_data", smp["data"][cam_ch])
            lcs = nusc.get("calibrated_sensor", lsd["calibrated_sensor_token"])
            ccs = nusc.get("calibrated_sensor", csd["calibrated_sensor_token"])
            lego = nusc.get("ego_pose", lsd["ego_pose_token"])
            cego = nusc.get("ego_pose", csd["ego_pose_token"])
            K = camera_intrinsic(ccs)
            r, t = lidar_to_camera_transform(lcs, ccs, lego, cego)
            ro, to = old_buggy_transform(lcs, ccs, lego, cego)
            _, bl, _ = nusc.get_sample_data(lsd["token"], box_vis_level=BoxVisibility.NONE)
            _, bc, _ = nusc.get_sample_data(csd["token"], box_vis_level=BoxVisibility.NONE)
            cam_by_tok = {b.token: b for b in bc}
            for b in bl:
                c = cam_by_tok[b.token]
                ours = b.corners().T @ r.T + t
                ref = c.corners().T
                s["ann_pairs"] += 1
                s["max_corner_err_m"] = max(s["max_corner_err_m"], float(np.abs(ours - ref).max()))
                old = b.corners().T @ ro.T + to
                s["old_formula_max_corner_err_m"] = max(s["old_formula_max_corner_err_m"], float(np.abs(old - ref).max()))
                if (ref[:, 2] > 0.1).all():
                    s["uv_boxes"] += 1
                    uo, _ = project_points(ours, K)
                    ur, _ = project_points(ref, K)
                    s["max_uv_err_px"] = max(s["max_uv_err_px"], float(np.abs(uo - ur).max()))
            # box của gói teacher (Datumaro, [rx, ry, rz]) -> camera, so với devkit theo tâm LiDAR
            for ann in item["annotations"]:
                s["teacher_boxes"] += 1
                pos = np.asarray(ann["position"])
                d = [(float(np.linalg.norm(np.asarray(b.center) - pos)), b) for b in bl]
                dmin, best = min(d, key=lambda x: x[0])
                if dmin > 1e-3:
                    continue
                s["teacher_matched"] += 1
                ours = box_corners_lidar(ann["position"], ann["rotation"], ann["scale"]) @ r.T + t
                ref = cam_by_tok[best.token].corners().T
                # so khớp tập đỉnh (không phụ thuộc thứ tự đỉnh)
                err = np.linalg.norm(ours[:, None, :] - ref[None, :, :], axis=2).min(axis=1).max()
                s["teacher_max_corner_err_m"] = max(s["teacher_max_corner_err_m"], float(err))
        s["passed"] = (s["max_corner_err_m"] < 1e-6 and s["max_uv_err_px"] < 0.01
                       and s["teacher_matched"] == s["teacher_boxes"] and s["teacher_max_corner_err_m"] < 1e-3
                       and s["old_formula_max_corner_err_m"] > 1.0)
        report[sc["id"]] = s
        print(sc["id"], json.dumps(s))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if all(v["passed"] for v in report.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
