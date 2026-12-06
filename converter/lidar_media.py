#!/usr/bin/env python3
"""LiDAR (.pcd.bin -> .pcd) and 2D Camera (CAM_FRONT) Media Exporter for M43.

File Owner: TV2 (Truong Duy Anh — Du lieu & Media) — Rule R03 / R04 / R07.

Implements:
- T07: Convert nuScenes LIDAR_TOP `.pcd.bin` (5 float32 channels: x, y, z, intensity, ring_index)
       to PCL v0.7 binary `.pcd` (4 float32 channels: x, y, z, intensity), filtering NaN/Inf.
- T08: Extract and synchronize 2D `CAM_FRONT` keyframe images 1-1 with LiDAR frames into
       CVAT Datumaro 3D `related_images/default/<frame_name>/image_0.jpg`.
- T16: Clean stale staging directories, audit 100% `.pcd` <-> `CAM_FRONT` sync (zero orphan/naming
       errors), and optimize 2D JPEG payload size via Pillow while preserving 1600x900 resolution
       and 100% lossless LiDAR `.pcd` geometry.

Locked interface with `converter/build_pack.py`:
    export_scene_media(config: dict, scene_cfg: dict, out_dir: Path) -> list[dict]
"""

from __future__ import annotations

import argparse
import io
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from nuscenes.nuscenes import NuScenes
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

NUSCENES_LIDAR_CHANNELS = 5  # x, y, z, intensity, ring_index
PCL_OUTPUT_FIELDS = ("x", "y", "z", "intensity")
DEFAULT_JPEG_QUALITY = 80

_NUSC_CACHE: dict[tuple[str, str], NuScenes] = {}


def load_nuscenes(dataroot: str | Path, version: str = "v1.0-mini", verbose: bool = False) -> NuScenes:
    """Load and cache NuScenes instance by (resolved dataroot, version)."""
    root_path = Path(dataroot).resolve()
    if not root_path.exists():
        raise FileNotFoundError(
            f"nuScenes dataroot not found: {root_path}. "
            f"Extract v1.0-mini.tgz into {dataroot} first."
        )
    cache_key = (str(root_path), version)
    if cache_key not in _NUSC_CACHE:
        _NUSC_CACHE[cache_key] = NuScenes(version=version, dataroot=str(root_path), verbose=verbose)
    return _NUSC_CACHE[cache_key]


def read_nuscenes_pcd_bin(bin_path: Path) -> tuple[np.ndarray, int]:
    """Read nuScenes 5-channel `.pcd.bin` and return finite 4-channel `(N, 4)` float32 array.

    Drops column 4 (`ring_index`) to avoid E01 and removes non-finite rows (NaN/Inf) to avoid E02.
    Returns `(points_xyzi, raw_point_count)`.
    """
    if not bin_path.exists():
        raise FileNotFoundError(f"LiDAR binary file not found: {bin_path}")

    raw = np.fromfile(bin_path, dtype=np.float32)
    if raw.size % NUSCENES_LIDAR_CHANNELS != 0:
        raise ValueError(
            f"Invalid nuScenes .pcd.bin size ({raw.size} float32 values) in {bin_path}; "
            f"expected a multiple of {NUSCENES_LIDAR_CHANNELS} (x, y, z, intensity, ring_index)."
        )

    points_5ch = raw.reshape(-1, NUSCENES_LIDAR_CHANNELS)
    raw_count = int(points_5ch.shape[0])
    points_4ch = points_5ch[:, :4]

    finite_mask = np.isfinite(points_4ch).all(axis=1)
    clean_points = np.ascontiguousarray(points_4ch[finite_mask], dtype="<f4")
    return clean_points, raw_count


def write_pcl_pcd(points: np.ndarray, pcd_path: Path) -> int:
    """Write `(N, 4)` float32 `[x, y, z, intensity]` points to PCL v0.7 binary `.pcd`."""
    if points.ndim != 2 or points.shape[1] != 4:
        raise ValueError(f"Expected points of shape (N, 4), got {points.shape}")

    num_points = int(points.shape[0])
    pcd_path.parent.mkdir(parents=True, exist_ok=True)

    header = (
        "# .PCD v0.7 - Point Cloud Data file format\n"
        "VERSION 0.7\n"
        "FIELDS x y z intensity\n"
        "SIZE 4 4 4 4\n"
        "TYPE F F F F\n"
        "COUNT 1 1 1 1\n"
        f"WIDTH {num_points}\n"
        "HEIGHT 1\n"
        "VIEWPOINT 0 0 0 1 0 0 0\n"
        f"POINTS {num_points}\n"
        "DATA binary\n"
    ).encode("ascii")

    payload = np.ascontiguousarray(points, dtype="<f4").tobytes()
    with pcd_path.open("wb") as fh:
        fh.write(header)
        fh.write(payload)

    return num_points


def convert_pcd_bin_to_pcd(bin_path: Path, pcd_path: Path) -> dict[str, int]:
    """Convert one nuScenes `.pcd.bin` file to PCL `.pcd` (4 channels)."""
    clean_points, raw_count = read_nuscenes_pcd_bin(bin_path)
    written = write_pcl_pcd(clean_points, pcd_path)
    return {
        "raw_points": raw_count,
        "valid_points": written,
        "dropped_non_finite": raw_count - written,
    }


def optimize_camera_image(
    src_cam_path: Path,
    dst_cam_path: Path,
    jpeg_quality: int | None = DEFAULT_JPEG_QUALITY,
) -> dict[str, int]:
    """Save 2D camera image with JPEG optimization (T16), preserving original resolution.

    Falls back to copying the raw file if optimization is disabled (`jpeg_quality is None`)
    or does not reduce file size.
    """
    if not src_cam_path.exists():
        raise FileNotFoundError(f"Camera image not found: {src_cam_path}")

    dst_cam_path.parent.mkdir(parents=True, exist_ok=True)
    raw_bytes = src_cam_path.stat().st_size

    if jpeg_quality is None or int(jpeg_quality) >= 100:
        shutil.copy2(src_cam_path, dst_cam_path)
        return {"raw_bytes": raw_bytes, "out_bytes": dst_cam_path.stat().st_size}

    buf = io.BytesIO()
    with Image.open(src_cam_path) as img:
        rgb_img = img.convert("RGB") if img.mode != "RGB" else img
        rgb_img.save(buf, format="JPEG", quality=int(jpeg_quality), optimize=True)
    opt_data = buf.getvalue()

    if len(opt_data) < raw_bytes:
        dst_cam_path.write_bytes(opt_data)
        return {"raw_bytes": raw_bytes, "out_bytes": len(opt_data)}

    shutil.copy2(src_cam_path, dst_cam_path)
    return {"raw_bytes": raw_bytes, "out_bytes": raw_bytes}


ALL_NUSCENES_CAMERAS = (
    "CAM_FRONT",
    "CAM_FRONT_LEFT",
    "CAM_FRONT_RIGHT",
    "CAM_BACK",
    "CAM_BACK_LEFT",
    "CAM_BACK_RIGHT",
)


def get_camera_channels(sensors_cfg: dict[str, Any]) -> list[str]:
    """Return ordered list of camera channels to export (T29: supports 1-cam or 6-cam)."""
    channels = sensors_cfg.get("camera_channels")
    if isinstance(channels, (list, tuple)) and len(channels) > 0:
        return [str(c) for c in channels]
    return [str(sensors_cfg.get("camera_channel", "CAM_FRONT"))]


def verify_scene_media_sync(out_dir: Path, frames: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify 100% 1-to-N sync between exported `.pcd` and camera `.jpg` files with zero orphans (T16/T29)."""
    out_dir = Path(out_dir)
    pcd_dir = out_dir / "point_clouds" / "default"
    img_root = out_dir / "related_images" / "default"

    expected_names = [f["frame_name"] for f in frames]
    pcd_files = sorted(pcd_dir.glob("*.pcd")) if pcd_dir.exists() else []
    img_files = sorted(p for p in img_root.glob("*/*") if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}) if img_root.exists() else []

    pcd_names = [p.stem for p in pcd_files]
    img_frame_dirs = sorted({p.parent.name for p in img_files})

    if not expected_names:
        raise AssertionError(f"No frames exported in {out_dir}")
    if pcd_names != expected_names:
        raise AssertionError(f"PCD file list mismatch in {pcd_dir}: {len(pcd_names)} vs {len(expected_names)}")
    if img_frame_dirs != expected_names:
        raise AssertionError(f"Image frame list mismatch in {img_root}: {len(img_frame_dirs)} vs {len(expected_names)}")

    cams_per_frame = len(frames[0].get("camera_channels", ["CAM_FRONT"]))
    expected_img_total = len(expected_names) * cams_per_frame
    if len(img_files) != expected_img_total:
        raise AssertionError(
            f"Image count mismatch in {img_root}: {len(img_files)} != {expected_img_total} ({cams_per_frame} cams/frame)"
        )

    # Ensure zero orphan files inside point_clouds/ or related_images/
    all_pcd_entries = [p for p in (out_dir / "point_clouds").rglob("*") if p.is_file()]
    all_img_entries = [p for p in (out_dir / "related_images").rglob("*") if p.is_file()]
    if len(all_pcd_entries) != len(expected_names):
        raise AssertionError(f"Orphan files detected in point_clouds/: {len(all_pcd_entries)} != {len(expected_names)}")
    if len(all_img_entries) != expected_img_total:
        raise AssertionError(f"Orphan files detected in related_images/: {len(all_img_entries)} != {expected_img_total}")

    for p in pcd_files + img_files:
        if p.stat().st_size <= 0:
            raise AssertionError(f"Empty media file detected: {p}")

    max_delta_ms = max((float(f.get("lidar_cam_delta_ms", 0.0)) for f in frames), default=0.0)
    raw_img_bytes = sum(int(f.get("raw_image_bytes", 0)) for f in frames)
    opt_img_bytes = sum(int(f.get("opt_image_bytes", 0)) for f in frames)
    pcd_bytes = sum(p.stat().st_size for p in pcd_files)

    return {
        "frames": len(frames),
        "cams_per_frame": cams_per_frame,
        "pcd_count": len(pcd_files),
        "img_count": len(img_files),
        "max_lidar_cam_delta_ms": round(max_delta_ms, 2),
        "pcd_mb": round(pcd_bytes / (1024 * 1024), 2),
        "raw_img_mb": round(raw_img_bytes / (1024 * 1024), 2),
        "opt_img_mb": round(opt_img_bytes / (1024 * 1024), 2),
        "img_saved_pct": round((1.0 - opt_img_bytes / raw_img_bytes) * 100.0, 1) if raw_img_bytes > 0 else 0.0,
    }


def _find_scene_record(nusc: NuScenes, scene_name: str) -> dict[str, Any]:
    for scene in nusc.scene:
        if scene["name"] == scene_name:
            return scene
    available = [s["name"] for s in nusc.scene]
    raise KeyError(f"Scene '{scene_name}' not found in nuScenes. Available: {available}")


def export_scene_media(
    config: dict[str, Any],
    scene_cfg: dict[str, Any],
    out_dir: Path,
    nusc: NuScenes | None = None,
) -> list[dict[str, Any]]:
    """Export all keyframe LiDAR `.pcd` files and synced 2D camera images for one scene.

    Output layout inside `out_dir`:
      - point_clouds/default/<frame_name>.pcd
      - related_images/default/<frame_name>/image_0.jpg

    Returns ordered frame metadata records for `converter/convert_annotations.py`:
      [{"index": 0, "frame_name": "frame_000000", "sample_token": "...", "lidar_token": "..."}, ...]
    """
    dataroot = Path(config["paths"]["nuscenes_dataroot"])
    version = config["paths"].get("nuscenes_version", "v1.0-mini")
    if nusc is None:
        nusc = load_nuscenes(dataroot=dataroot, version=version, verbose=False)

    sensors_cfg = config["sensors"]
    lidar_channel = sensors_cfg.get("lidar_channel", "LIDAR_TOP")
    camera_channels = get_camera_channels(sensors_cfg)
    primary_cam = camera_channels[0]
    frame_template = sensors_cfg.get("frame_name_template", "frame_{index:06d}")
    jpeg_quality = sensors_cfg.get("jpeg_quality", DEFAULT_JPEG_QUALITY)

    scene_name = scene_cfg["nuscenes_name"]
    max_keyframes = scene_cfg.get("max_keyframes")
    scene_rec = _find_scene_record(nusc, scene_name)

    out_dir = Path(out_dir)
    # T16: Clean stale media folders to guarantee zero orphan/legacy files across rebuilds
    for stale_dir in (out_dir / "point_clouds", out_dir / "related_images"):
        if stale_dir.exists():
            shutil.rmtree(stale_dir)

    pcd_dir = out_dir / "point_clouds" / "default"
    img_root = out_dir / "related_images" / "default"
    pcd_dir.mkdir(parents=True, exist_ok=True)
    img_root.mkdir(parents=True, exist_ok=True)

    frames: list[dict[str, Any]] = []
    sample_token = scene_rec["first_sample_token"]
    idx = 0

    while sample_token:
        if max_keyframes is not None and idx >= int(max_keyframes):
            break

        sample = nusc.get("sample", sample_token)
        lidar_token = sample["data"][lidar_channel]
        lidar_sd = nusc.get("sample_data", lidar_token)

        frame_name = frame_template.format(index=idx)

        # T07: Convert LiDAR .pcd.bin (5ch) -> .pcd (4ch)
        src_lidar_path = dataroot / lidar_sd["filename"]
        dst_pcd_path = pcd_dir / f"{frame_name}.pcd"
        pcd_stats = convert_pcd_bin_to_pcd(src_lidar_path, dst_pcd_path)

        # T08 + T16 + T29: Extract & optimize 1 or N synced camera images from the exact same keyframe sample
        dst_cam_dir = img_root / frame_name
        image_relpaths: list[str] = []
        raw_img_total = 0
        opt_img_total = 0
        max_delta_ms = 0.0
        primary_cam_token = sample["data"][primary_cam]

        for cam_ch in camera_channels:
            cam_token = sample["data"][cam_ch]
            cam_sd = nusc.get("sample_data", cam_token)
            src_cam_path = dataroot / cam_sd["filename"]
            out_name = "image_0.jpg" if len(camera_channels) == 1 else f"{cam_ch}.jpg"
            dst_cam_path = dst_cam_dir / out_name
            img_stats = optimize_camera_image(src_cam_path, dst_cam_path, jpeg_quality=jpeg_quality)
            raw_img_total += img_stats["raw_bytes"]
            opt_img_total += img_stats["out_bytes"]
            delta_ms = abs(int(lidar_sd["timestamp"]) - int(cam_sd["timestamp"])) / 1000.0
            if delta_ms > max_delta_ms:
                max_delta_ms = delta_ms
            image_relpaths.append(dst_cam_path.relative_to(out_dir).as_posix())

        frames.append(
            {
                "index": idx,
                "frame_name": frame_name,
                "sample_token": sample_token,
                "lidar_token": lidar_token,
                "camera_token": primary_cam_token,
                "camera_channels": list(camera_channels),
                "timestamp": int(sample["timestamp"]),
                "lidar_cam_delta_ms": round(max_delta_ms, 2),
                "pcd_relpath": dst_pcd_path.relative_to(out_dir).as_posix(),
                "image_relpath": image_relpaths[0],
                "image_relpaths": image_relpaths,
                "num_points": pcd_stats["valid_points"],
                "raw_image_bytes": raw_img_total,
                "opt_image_bytes": opt_img_total,
            }
        )

        sample_token = sample["next"]
        idx += 1

    verify_scene_media_sync(out_dir, frames)
    return frames


def verify_pcd_file(pcd_path: Path, expected_points: int | None = None) -> dict[str, Any]:
    """Validate PCL v0.7 binary `.pcd` header, payload finiteness, and Open3D readability (TC-03)."""
    header_meta: dict[str, str] = {}
    with pcd_path.open("rb") as fh:
        while True:
            line = fh.readline()
            if not line:
                raise ValueError(f"Unexpected EOF while reading PCD header: {pcd_path}")
            decoded = line.decode("ascii").strip()
            if not decoded or decoded.startswith("#"):
                continue
            parts = decoded.split(None, 1)
            key = parts[0].upper()
            val = parts[1] if len(parts) > 1 else ""
            header_meta[key] = val
            if key == "DATA":
                break
        payload = fh.read()

    fields = tuple(header_meta.get("FIELDS", "").split())
    if fields != PCL_OUTPUT_FIELDS:
        raise AssertionError(f"Invalid PCD FIELDS: expected {PCL_OUTPUT_FIELDS}, got {fields}")
    if header_meta.get("DATA") != "binary":
        raise AssertionError(f"Expected DATA binary, got {header_meta.get('DATA')}")

    num_points = int(header_meta["POINTS"])
    if expected_points is not None and num_points != expected_points:
        raise AssertionError(f"Point count mismatch: header={num_points}, expected={expected_points}")

    expected_bytes = num_points * 4 * 4
    if len(payload) != expected_bytes:
        raise AssertionError(f"Binary payload size mismatch: {len(payload)} != {expected_bytes}")

    arr = np.frombuffer(payload, dtype="<f4").reshape(num_points, 4)
    if not np.isfinite(arr).all():
        raise AssertionError(f"Non-finite values (NaN/Inf) found in {pcd_path}")

    o3d_points = None
    try:
        import open3d as o3d

        pcd_o3d = o3d.io.read_point_cloud(str(pcd_path))
        o3d_points = int(len(pcd_o3d.points))
        if o3d_points != num_points:
            raise AssertionError(f"Open3D point count mismatch: {o3d_points} != {num_points}")
    except ImportError:
        pass

    return {
        "fields": fields,
        "points": num_points,
        "o3d_points": o3d_points,
        "file_size_kb": round(pcd_path.stat().st_size / 1024.0, 1),
    }


def run_test_tc03(config: dict[str, Any]) -> None:
    """TC-03: Convert 1 sample frame `.pcd.bin` -> `.pcd` and validate header/points/Open3D."""
    dataroot = Path(config["paths"]["nuscenes_dataroot"])
    nusc = load_nuscenes(dataroot, config["paths"].get("nuscenes_version", "v1.0-mini"))
    scene_cfg = config["scenes"][0]
    scene_rec = _find_scene_record(nusc, scene_cfg["nuscenes_name"])
    sample = nusc.get("sample", scene_rec["first_sample_token"])
    lidar_channel = config["sensors"].get("lidar_channel", "LIDAR_TOP")
    lidar_sd = nusc.get("sample_data", sample["data"][lidar_channel])
    src_bin = dataroot / lidar_sd["filename"]

    with tempfile.TemporaryDirectory() as tmp:
        dst_pcd = Path(tmp) / "frame_000000.pcd"
        stats = convert_pcd_bin_to_pcd(src_bin, dst_pcd)
        verified = verify_pcd_file(dst_pcd, expected_points=stats["valid_points"])
        print(
            f"[PASS TC-03] {scene_cfg['nuscenes_name']} frame_000000.pcd: "
            f"FIELDS={' '.join(verified['fields'])}, "
            f"raw={stats['raw_points']}, valid={verified['points']}, "
            f"dropped_non_finite={stats['dropped_non_finite']}, "
            f"open3d_points={verified['o3d_points']}, size={verified['file_size_kb']} KB"
        )


def run_test_tc04(config: dict[str, Any]) -> None:
    """TC-04: Export all configured scenes and verify 1-1 sync between LiDAR `.pcd` and `CAM_FRONT`."""
    total_frames = 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp_root = Path(tmp)
        for scene_cfg in config["scenes"]:
            scene_out = tmp_root / scene_cfg["id"]
            frames = export_scene_media(config, scene_cfg, scene_out)
            pcd_files = sorted((scene_out / "point_clouds" / "default").glob("*.pcd"))
            img_files = sorted((scene_out / "related_images" / "default").glob("*/image_0.jpg"))

            assert len(frames) > 0, f"No frames exported for {scene_cfg['id']}"
            assert len(pcd_files) == len(frames), f"PCD count mismatch in {scene_cfg['id']}"
            assert len(img_files) == len(frames), f"Image count mismatch in {scene_cfg['id']}"

            pcd_stems = [p.stem for p in pcd_files]
            img_stems = [p.parent.name for p in img_files]
            assert pcd_stems == img_stems, f"Frame name mismatch between PCD and images in {scene_cfg['id']}"

            for frame in frames:
                pcd_path = scene_out / frame["pcd_relpath"]
                img_path = scene_out / frame["image_relpath"]
                assert pcd_path.exists() and pcd_path.stat().st_size > 0
                assert img_path.exists() and img_path.stat().st_size > 0

            # Spot-check first and last PCD with full header + Open3D check
            verify_pcd_file(scene_out / frames[0]["pcd_relpath"], expected_points=frames[0]["num_points"])
            verify_pcd_file(scene_out / frames[-1]["pcd_relpath"], expected_points=frames[-1]["num_points"])

            total_mb = sum(f.stat().st_size for f in scene_out.rglob("*") if f.is_file()) / (1024 * 1024)
            total_frames += len(frames)
            print(
                f"[PASS TC-04] {scene_cfg['id']} ({scene_cfg['nuscenes_name']}): "
                f"{len(frames)}/100% synced frames ({pcd_stems[0]}..{pcd_stems[-1]}), "
                f"media size={total_mb:.1f} MB"
            )
    print(f"[PASS TC-04] Total synced keyframes across all scenes: {total_frames}")


def run_audit_t16(config: dict[str, Any]) -> None:
    """T16: Audit 100% LiDAR/CAM_FRONT sync, timestamp delta, and JPEG size optimization."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_root = Path(tmp)
        total_frames = 0
        total_raw_img = 0.0
        total_opt_img = 0.0
        total_pcd = 0.0
        for scene_cfg in config["scenes"]:
            scene_out = tmp_root / scene_cfg["id"]
            frames = export_scene_media(config, scene_cfg, scene_out)
            stats = verify_scene_media_sync(scene_out, frames)
            total_frames += stats["frames"]
            total_raw_img += stats["raw_img_mb"]
            total_opt_img += stats["opt_img_mb"]
            total_pcd += stats["pcd_mb"]
            print(
                f"[PASS T16] {scene_cfg['id']} ({scene_cfg['nuscenes_name']}): "
                f"{stats['pcd_count']}/{stats['frames']} pcd + {stats['img_count']}/{stats['frames']} img (0 orphans), "
                f"max_ts_delta={stats['max_lidar_cam_delta_ms']} ms, "
                f"pcd={stats['pcd_mb']:.2f} MB, "
                f"img={stats['raw_img_mb']:.2f}->{stats['opt_img_mb']:.2f} MB (-{stats['img_saved_pct']}%)"
            )
        saved_pct = round((1.0 - total_opt_img / total_raw_img) * 100.0, 1) if total_raw_img > 0 else 0.0
        print(
            f"[PASS T16] Total: {total_frames}/{total_frames} synced keyframes, "
            f"pcd={total_pcd:.2f} MB, img={total_raw_img:.2f}->{total_opt_img:.2f} MB (-{saved_pct}%)"
        )


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="M43 TV2 — LiDAR (.pcd) & CAM_FRONT Media Exporter")
    parser.add_argument("--config", type=Path, default=Path("converter/config.yaml"), help="Path to config.yaml")
    parser.add_argument("--test-tc03", action="store_true", help="Run TC-03 single-frame PCD verification")
    parser.add_argument("--test-tc04", action="store_true", help="Run TC-04 full 2-scene LiDAR+CAM_FRONT sync test")
    parser.add_argument("--audit-t16", action="store_true", help="Run T16 sync & media size optimization audit")
    parser.add_argument("--export", action="store_true", help="Export both scenes into config paths.teacher_dir")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    with args.config.open("r", encoding="utf-8") as fh:
        config = yaml.safe_load(fh)

    ran_any = False
    if args.test_tc03:
        run_test_tc03(config)
        ran_any = True
    if args.test_tc04:
        run_test_tc04(config)
        ran_any = True
    if args.audit_t16:
        run_audit_t16(config)
        ran_any = True
    if args.export:
        teacher_root = Path(config["paths"]["teacher_dir"])
        for scene_cfg in config["scenes"]:
            out_dir = teacher_root / scene_cfg["id"]
            frames = export_scene_media(config, scene_cfg, out_dir)
            print(f"[EXPORT] {scene_cfg['id']} ({scene_cfg['nuscenes_name']}): {len(frames)} frames -> {out_dir}")
        ran_any = True

    if not ran_any:
        run_test_tc03(config)
        run_test_tc04(config)
        run_audit_t16(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
