"""KITTI 3D Object Detection -> M43 Datumaro 3D 1.0 adapter.

Expected standard KITTI folder layout (either root or `training/` subfolder):
  <dataroot>/
    velodyne/000000.bin ...
    image_2/000000.png (or .jpg) ...
    calib/000000.txt ...      (optional; identity fallback if absent)
    label_2/000000.txt ...    (optional; if present -> creates Teacher GT pack too!)
"""
from __future__ import annotations

import json
import math
import shutil
import zipfile
from pathlib import Path
from typing import Any

import numpy as np

M43_CLASSES = ["car", "truck", "bus", "pedestrian", "motorcycle", "bicycle"]
KITTI_TO_M43 = {
    "car": "car",
    "van": "car",
    "truck": "truck",
    "tram": "bus",
    "bus": "bus",
    "pedestrian": "pedestrian",
    "person_sitting": "pedestrian",
    "cyclist": "bicycle",
    "motorcycle": "motorcycle",
}


def _resolve_kitti_root(dataroot: Path) -> Path:
    if (dataroot / "velodyne").is_dir():
        return dataroot
    if (dataroot / "training" / "velodyne").is_dir():
        return dataroot / "training"
    return dataroot


def scan_kitti(dataroot: Path) -> dict[str, Any]:
    root = _resolve_kitti_root(dataroot)
    velo_dir = root / "velodyne"
    if not velo_dir.is_dir():
        return {
            "ok": False,
            "error": f"Không thấy thư mục velodyne/ trong {dataroot}. Hãy trỏ tới thư mục KITTI chứa velodyne/ (và image_2/, calib/, label_2/).",
        }
    bins = sorted(velo_dir.glob("*.bin"))
    img_dir = root / "image_2"
    lbl_dir = root / "label_2"
    cal_dir = root / "calib"
    n_imgs = len(list(img_dir.glob("*.png")) + list(img_dir.glob("*.jpg"))) if img_dir.is_dir() else 0
    n_lbls = len(list(lbl_dir.glob("*.txt"))) if lbl_dir.is_dir() else 0
    has_cal = cal_dir.is_dir() and any(cal_dir.glob("*.txt"))

    # Group frames into chunks of 40 frames (like nuScenes scenes) for manageable CVAT tasks
    scenes = []
    chunk = 40
    for start in range(0, len(bins), chunk):
        end = min(len(bins), start + chunk)
        scenes.append({
            "name": f"kitti_{start:04d}_{end-1:04d}",
            "nbr_samples": end - start,
            "tags": f"KITTI 3D · {'Có GT' if n_lbls else 'Chưa có GT'} · {'Có Calib' if has_cal else 'No Calib'}",
            "description": f"Frames {bins[start].stem} .. {bins[end-1].stem} ({end-start} point clouds, {n_imgs} imgs total)",
            "start_idx": start,
            "end_idx": end,
        })
    return {
        "ok": True,
        "adapter": "kitti",
        "resolved_root": str(root),
        "total_frames": len(bins),
        "total_images": n_imgs,
        "has_labels": n_lbls > 0,
        "scenes": scenes,
    }


def _write_pcd_binary(bin_path: Path, out_pcd: Path) -> None:
    pts = np.fromfile(str(bin_path), dtype=np.float32).reshape(-1, 4)
    n = len(pts)
    header = (
        "# .PCD v0.7 - Point Cloud Data file format\n"
        "VERSION 0.7\n"
        "FIELDS x y z intensity\n"
        "SIZE 4 4 4 4\n"
        "TYPE F F F F\n"
        "COUNT 1 1 1 1\n"
        f"WIDTH {n}\n"
        "HEIGHT 1\n"
        "VIEWPOINT 0 0 0 1 0 0 0\n"
        f"POINTS {n}\n"
        "DATA binary\n"
    ).encode("ascii")
    out_pcd.parent.mkdir(parents=True, exist_ok=True)
    with out_pcd.open("wb") as f:
        f.write(header)
        f.write(pts.astype(np.float32).tobytes())


def _read_kitti_calib(calib_path: Path) -> tuple[np.ndarray, np.ndarray]:
    r0 = np.eye(4, dtype=np.float64)
    tr = np.eye(4, dtype=np.float64)
    if not calib_path.is_file():
        return r0, tr
    for line in calib_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("R0_rect:"):
            vals = [float(x) for x in line.split(":", 1)[1].split()]
            r0[:3, :3] = np.array(vals, dtype=np.float64).reshape(3, 3)
        elif line.startswith("Tr_velo_to_cam:"):
            vals = [float(x) for x in line.split(":", 1)[1].split()]
            tr[:3, :4] = np.array(vals, dtype=np.float64).reshape(3, 4)
    return r0, tr


def _parse_kitti_labels(label_path: Path, calib_path: Path, max_dist: float) -> list[dict[str, Any]]:
    if not label_path.is_file():
        return []
    r0, tr = _read_kitti_calib(calib_path)
    cam_to_velo = np.linalg.inv(r0 @ tr)
    anns: list[dict[str, Any]] = []
    for idx, line in enumerate(label_path.read_text(encoding="utf-8", errors="ignore").splitlines()):
        parts = line.strip().split()
        if len(parts) < 15:
            continue
        cls_m43 = KITTI_TO_M43.get(parts[0].lower())
        if not cls_m43:
            continue
        h, w, l = float(parts[8]), float(parts[9]), float(parts[10])
        xc, yc, zc = float(parts[11]), float(parts[12]), float(parts[13])
        ry = float(parts[14])
        # KITTI label center is bottom-center in camera frame (y down) -> shift to box center
        pt_cam = np.array([xc, yc - h / 2.0, zc, 1.0], dtype=np.float64)
        pt_velo = cam_to_velo @ pt_cam
        if math.hypot(pt_velo[0], pt_velo[1]) > max_dist:
            continue
        yaw_velo = -ry - math.pi / 2.0
        yaw_velo = (yaw_velo + math.pi) % (2.0 * math.pi) - math.pi
        anns.append({
            "id": idx + 1,
            "type": "cuboid_3d",
            "attributes": {"track_id": idx + 1, "keyframe": True},
            "group": 0,
            "label_id": M43_CLASSES.index(cls_m43),
            "position": [round(float(pt_velo[0]), 4), round(float(pt_velo[1]), 4), round(float(pt_velo[2]), 4)],
            "rotation": [0.0, 0.0, round(float(yaw_velo), 5)],
            "scale": [round(l, 4), round(w, 4), round(h, 4)],
        })
    return anns


def _zip_dir(src_dir: Path, out_zip: Path) -> None:
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(src_dir.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(src_dir).as_posix())


def build_kitti_pack(
    dataroot: Path,
    pack_dir: Path,
    selected_scenes: list[str] | None = None,
    max_keyframes: int = 40,
    max_distance_m: float = 60.0,
) -> dict[str, Any]:
    scan = scan_kitti(dataroot)
    if not scan["ok"]:
        return scan

    root = Path(scan["resolved_root"])
    bins = sorted((root / "velodyne").glob("*.bin"))
    img_dir = root / "image_2"
    lbl_dir = root / "label_2"
    cal_dir = root / "calib"

    chosen = [s for s in scan["scenes"] if not selected_scenes or s["name"] in selected_scenes]
    if not chosen:
        chosen = scan["scenes"][:1]

    built = []
    for sc in chosen:
        sid = sc["name"]
        slice_bins = bins[sc["start_idx"]: min(sc["end_idx"], sc["start_idx"] + max_keyframes)]
        stu_dir = pack_dir / "student" / sid
        tea_dir = pack_dir / "teacher" / sid
        if stu_dir.exists():
            shutil.rmtree(stu_dir)
        if tea_dir.exists():
            shutil.rmtree(tea_dir)

        stu_items, tea_items = [], []
        for fi, bp in enumerate(slice_bins):
            fid = f"frame_{fi:06d}"
            stem = bp.stem
            # Student PCD + image
            _write_pcd_binary(bp, stu_dir / "pointcloud" / f"{fid}.pcd")
            _write_pcd_binary(bp, tea_dir / "pointcloud" / f"{fid}.pcd")

            img_src = None
            for ext in (".png", ".jpg", ".jpeg"):
                cand = img_dir / f"{stem}{ext}"
                if cand.is_file():
                    img_src = cand
                    break
            if img_src:
                dst_s = stu_dir / "related_images" / "default" / fid / f"image_0{img_src.suffix.lower()}"
                dst_t = tea_dir / "related_images" / "default" / fid / f"image_0{img_src.suffix.lower()}"
                dst_s.parent.mkdir(parents=True, exist_ok=True)
                dst_t.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(img_src, dst_s)
                shutil.copy2(img_src, dst_t)

            stu_items.append({"id": fid, "annotations": [], "point_cloud": {"path": f"pointcloud/{fid}.pcd"}})
            anns = _parse_kitti_labels(lbl_dir / f"{stem}.txt", cal_dir / f"{stem}.txt", max_distance_m)
            tea_items.append({"id": fid, "annotations": anns, "point_cloud": {"path": f"pointcloud/{fid}.pcd"}})

        base_cat = {"label": {"labels": [{"name": c, "parent": "", "attributes": []} for c in M43_CLASSES], "attributes": ["track_id"]}}
        (stu_dir / "annotations").mkdir(parents=True, exist_ok=True)
        (stu_dir / "annotations" / "default.json").write_text(
            json.dumps({"info": {"source": "KITTI-3D", "role": "student"}, "categories": base_cat, "items": stu_items}, indent=2),
            encoding="utf-8",
        )
        _zip_dir(stu_dir, pack_dir / "student" / f"{sid}_student.zip")

        if scan["has_labels"]:
            (tea_dir / "annotations").mkdir(parents=True, exist_ok=True)
            (tea_dir / "annotations" / "default.json").write_text(
                json.dumps({"info": {"source": "KITTI-3D", "role": "teacher"}, "categories": base_cat, "items": tea_items}, indent=2),
                encoding="utf-8",
            )
            _zip_dir(tea_dir, pack_dir / "teacher" / f"{sid}_teacher.zip")
        else:
            shutil.rmtree(tea_dir, ignore_errors=True)

        built.append({"scene_id": sid, "frames": len(slice_bins), "has_gt": scan["has_labels"]})

    return {"ok": True, "adapter": "kitti", "built": built}
