"""Custom Raw LiDAR (.pcd / .bin) + optional Camera Images -> Datumaro 3D 1.0 Student Pack.

Designed for private / newly recorded unlabeled datasets (e.g., ROS2 bag exports,
Vietnamese street LiDAR scans) to feed directly into CVAT + M43 Branch 2 (Cross-QA & Consensus GT).
"""
from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path
from typing import Any

import numpy as np

M43_CLASSES = ["car", "truck", "bus", "pedestrian", "motorcycle", "bicycle"]


def _find_pc_files(dataroot: Path) -> list[Path]:
    for sub in (dataroot / "pointcloud", dataroot / "lidar", dataroot / "velodyne", dataroot):
        if sub.is_dir():
            files = sorted(list(sub.glob("*.pcd")) + list(sub.glob("*.bin")))
            if files:
                return files
    return []


def _find_img_dir(dataroot: Path) -> Path | None:
    for sub in (dataroot / "images", dataroot / "camera", dataroot / "related_images", dataroot / "image_2"):
        if sub.is_dir():
            return sub
    return None


def scan_custom_pcd(dataroot: Path) -> dict[str, Any]:
    if not dataroot.is_dir():
        return {"ok": False, "error": f"Không tìm thấy thư mục {dataroot}."}
    pcs = _find_pc_files(dataroot)
    if not pcs:
        return {
            "ok": False,
            "error": f"Không tìm thấy file .pcd hoặc .bin nào trong {dataroot} (hoặc thư mục con pointcloud/ / lidar/).",
        }
    img_dir = _find_img_dir(dataroot)
    n_imgs = len(list(img_dir.rglob("*.jpg")) + list(img_dir.rglob("*.png"))) if img_dir else 0

    scenes = []
    chunk = 40
    for start in range(0, len(pcs), chunk):
        end = min(len(pcs), start + chunk)
        scenes.append({
            "name": f"raw_{start:04d}_{end-1:04d}",
            "nbr_samples": end - start,
            "tags": f"Raw LiDAR · Chưa có GT (Nhánh 2 Consensus) · {n_imgs} ảnh",
            "description": f"{pcs[start].name} .. {pcs[end-1].name} ({end-start} frames)",
            "start_idx": start,
            "end_idx": end,
        })
    return {
        "ok": True,
        "adapter": "custom_pcd",
        "total_frames": len(pcs),
        "total_images": n_imgs,
        "has_labels": False,
        "scenes": scenes,
    }


def _bin_to_pcd(bin_path: Path, out_pcd: Path) -> None:
    raw = np.fromfile(str(bin_path), dtype=np.float32)
    cols = 4 if raw.size % 4 == 0 else 3
    pts = raw.reshape(-1, cols)
    if cols == 3:
        pts = np.hstack([pts, np.zeros((len(pts), 1), dtype=np.float32)])
    header = (
        "# .PCD v0.7 - Point Cloud Data file format\n"
        "VERSION 0.7\nFIELDS x y z intensity\nSIZE 4 4 4 4\nTYPE F F F F\nCOUNT 1 1 1 1\n"
        f"WIDTH {len(pts)}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {len(pts)}\nDATA binary\n"
    ).encode("ascii")
    out_pcd.parent.mkdir(parents=True, exist_ok=True)
    with out_pcd.open("wb") as f:
        f.write(header)
        f.write(pts.astype(np.float32).tobytes())


def build_custom_pcd_pack(
    dataroot: Path,
    pack_dir: Path,
    selected_scenes: list[str] | None = None,
    max_keyframes: int = 40,
) -> dict[str, Any]:
    scan = scan_custom_pcd(dataroot)
    if not scan["ok"]:
        return scan
    pcs = _find_pc_files(dataroot)
    img_dir = _find_img_dir(dataroot)
    chosen = [s for s in scan["scenes"] if not selected_scenes or s["name"] in selected_scenes]
    if not chosen:
        chosen = scan["scenes"][:1]

    built = []
    for sc in chosen:
        sid = sc["name"]
        slice_pcs = pcs[sc["start_idx"]: min(sc["end_idx"], sc["start_idx"] + max_keyframes)]
        stu_dir = pack_dir / "student" / sid
        if stu_dir.exists():
            shutil.rmtree(stu_dir)

        items = []
        for fi, pc_path in enumerate(slice_pcs):
            fid = f"frame_{fi:06d}"
            out_pcd = stu_dir / "pointcloud" / f"{fid}.pcd"
            out_pcd.parent.mkdir(parents=True, exist_ok=True)
            if pc_path.suffix.lower() == ".pcd":
                shutil.copy2(pc_path, out_pcd)
            else:
                _bin_to_pcd(pc_path, out_pcd)

            if img_dir:
                # Match by stem or subfolder name
                sub_f = img_dir / pc_path.stem
                if sub_f.is_dir():
                    for im in sorted(list(sub_f.glob("*.jpg")) + list(sub_f.glob("*.png"))):
                        dst = stu_dir / "related_images" / "default" / fid / im.name
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(im, dst)
                else:
                    for ext in (".jpg", ".jpeg", ".png"):
                        cand = img_dir / f"{pc_path.stem}{ext}"
                        if cand.is_file():
                            dst = stu_dir / "related_images" / "default" / fid / f"image_0{ext}"
                            dst.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(cand, dst)
                            break
            items.append({"id": fid, "annotations": [], "point_cloud": {"path": f"pointcloud/{fid}.pcd"}})

        base_cat = {"label": {"labels": [{"name": c, "parent": "", "attributes": []} for c in M43_CLASSES], "attributes": ["track_id"]}}
        (stu_dir / "annotations").mkdir(parents=True, exist_ok=True)
        (stu_dir / "annotations" / "default.json").write_text(
            json.dumps({"info": {"source": "Custom-Raw-LiDAR", "role": "student"}, "categories": base_cat, "items": items}, indent=2),
            encoding="utf-8",
        )
        out_zip = pack_dir / "student" / f"{sid}_student.zip"
        out_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(stu_dir.rglob("*")):
                if p.is_file():
                    zf.write(p, p.relative_to(stu_dir).as_posix())
        built.append({"scene_id": sid, "frames": len(slice_pcs), "has_gt": False})

    return {"ok": True, "adapter": "custom_pcd", "built": built}
