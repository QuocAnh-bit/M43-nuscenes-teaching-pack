#!/usr/bin/env python3
"""End-to-end pipeline builder for M43 — nuScenes-mini -> 3D Annotation Teaching Pack.

File Owner: TV1 (Lead & Tich hop) — Rule R03 / R04.

Expected module interfaces (frozen after Checkpoint GD1):
- TV2 (`converter/lidar_media.py`):
    export_scene_media(config: dict, scene_cfg: dict, out_dir: Path) -> list[dict]
        Returns ordered frame metadata records:
        [{"index": 0, "frame_name": "frame_000000", "sample_token": "...", "lidar_token": "..."}, ...]
- TV3 (`converter/convert_annotations.py`):
    export_scene_annotations(config: dict, scene_cfg: dict, frames: list[dict], out_json: Path) -> dict
        Writes Datumaro 3D JSON to `out_json` and returns summary stats.
- TV4 (`converter/verify_gt.py`):
    verify_scene_gt(config: dict, scene_cfg: dict, teacher_dir: Path) -> dict
        Returns {"mean_point_error_pct": float, "passed": bool, ...}.
"""

from __future__ import annotations

import argparse
import importlib
import json
import shutil
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

# BUG-04 fix: ensure repo root is on sys.path when invoked as `python converter/build_pack.py`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

REQUIRED_CONFIG_KEYS = ("project", "paths", "scenes", "sensors", "filtering", "classes", "class_mapping")
CVAT_STUDENT_PCD_DIR = "pointcloud"
CVAT_STUDENT_IMG_NAME = "CAM_FRONT.jpg"
CVAT_TEACHER_SUBSET = "default"
CVAT_TEACHER_IMG_NAME = "image_0.jpg"


def _collect_scene_media(scene_dir: Path) -> tuple[list[tuple[str, Path]], list[tuple[str, Path]]]:
    """Collect (frame_name, pcd_path) and (frame_name, img_path) from TV2 staging output.

    Supports both TV2's flat layout (`point_clouds/<frame>.pcd`, `related_images/<frame>/<cam>.jpg`)
    and Datumaro subset layout (`point_clouds/default/<frame>.pcd`, `related_images/default/<frame>/image_0.jpg`).
    """
    pcd_root = scene_dir / "point_clouds" / CVAT_TEACHER_SUBSET
    if not pcd_root.exists():
        pcd_root = scene_dir / "point_clouds"
    pcds = [(p.stem, p) for p in sorted(pcd_root.glob("*.pcd"))] if pcd_root.exists() else []

    img_root = scene_dir / "related_images" / CVAT_TEACHER_SUBSET
    if not img_root.exists():
        img_root = scene_dir / "related_images"
    imgs: list[tuple[str, Path]] = []
    if img_root.exists():
        for frame_dir in sorted(d for d in img_root.iterdir() if d.is_dir()):
            frame_name = frame_dir.name[:-4] if frame_dir.name.endswith("_pcd") else frame_dir.name
            candidates = sorted(
                p for p in frame_dir.iterdir()
                if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
            )
            if candidates:
                imgs.append((frame_name, candidates[0]))
    return pcds, imgs


def load_and_validate_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as fh:
        config = yaml.safe_load(fh)
    if not isinstance(config, dict):
        raise ValueError("config.yaml must parse to a mapping.")
    missing = [k for k in REQUIRED_CONFIG_KEYS if k not in config]
    if missing:
        raise ValueError(f"Missing required config keys: {missing}")
    if len(config["scenes"]) < 1:
        raise ValueError("At least 1 scene must be configured.")
    classes = set(config["classes"])
    invalid_targets = {v for v in config["class_mapping"].values() if v is not None and v not in classes}
    if invalid_targets:
        raise ValueError(f"class_mapping references unknown classes: {sorted(invalid_targets)}")
    if config["filtering"].get("min_lidar_pts", 0) < 1:
        raise ValueError("filtering.min_lidar_pts must be >= 1.")
    return config


def _assert_media_synced(pcds: list[tuple[str, Path]], imgs: list[tuple[str, Path]], scene_dir: Path) -> None:
    """Guard T16/T17: guarantee 1-1 frame sync between .pcd and CAM_FRONT before zipping."""
    pcd_names = [name for name, _ in pcds]
    img_names = [name for name, _ in imgs]
    if not pcd_names:
        raise AssertionError(f"No .pcd files found to package in {scene_dir}")
    if pcd_names != img_names:
        raise AssertionError(
            f"Media sync mismatch in {scene_dir}: {len(pcd_names)} .pcd vs {len(img_names)} images"
        )


def package_student_zip(scene_media_dir: Path, zip_path: Path) -> Path:
    """Create Student ZIP matching CVAT 3D Upload format (T04 samples/README.md §1), strictly excluding GT:
      - pointcloud/<frame_name>.pcd
      - related_images/<frame_name>_pcd/CAM_FRONT.jpg
    """
    pcds, imgs = _collect_scene_media(scene_media_dir)
    _assert_media_synced(pcds, imgs, scene_media_dir)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for frame_name, pcd_path in pcds:
            zf.write(pcd_path, arcname=f"{CVAT_STUDENT_PCD_DIR}/{frame_name}.pcd")
        for frame_name, img_path in imgs:
            zf.write(img_path, arcname=f"related_images/{frame_name}_pcd/{CVAT_STUDENT_IMG_NAME}")
    assert_no_gt_leak(zip_path)
    return zip_path


def package_teacher_zip(scene_teacher_dir: Path, zip_path: Path) -> Path:
    """Create Teacher ZIP matching CVAT Datumaro 3D 1.0 format (T04 samples/README.md §2 & TV3 default.json):
      - annotations/default.json
      - point_clouds/default/<frame_name>.pcd
      - related_images/default/<frame_name>/image_0.jpg
    """
    pcds, imgs = _collect_scene_media(scene_teacher_dir)
    _assert_media_synced(pcds, imgs, scene_teacher_dir)
    ann_file = scene_teacher_dir / "annotations" / "default.json"
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if ann_file.exists():
            zf.write(ann_file, arcname="annotations/default.json")
        for frame_name, pcd_path in pcds:
            zf.write(pcd_path, arcname=f"point_clouds/{CVAT_TEACHER_SUBSET}/{frame_name}.pcd")
        for frame_name, img_path in imgs:
            zf.write(img_path, arcname=f"related_images/{CVAT_TEACHER_SUBSET}/{frame_name}/{CVAT_TEACHER_IMG_NAME}")
    return zip_path


def assert_no_gt_leak(student_zip: Path) -> None:
    """Verify TC-12: Student ZIP must never contain annotations/ or *.json GT files."""
    with zipfile.ZipFile(student_zip, "r") as zf:
        names = zf.namelist()
    leaks = [
        n for n in names
        if n.startswith("annotations/") or n.endswith("default.json") or "/annotations/" in n
    ]
    if leaks:
        raise AssertionError(f"GT leak detected in student pack {student_zip}: {leaks}")


def _load_optional_module(module_name: str) -> tuple[Any | None, str | None]:
    """Import a converter module and return (module, error_message) without masking dependency errors (BUG-04)."""
    try:
        return importlib.import_module(module_name), None
    except ModuleNotFoundError as exc:
        if exc.name == module_name:
            return None, f"missing module file ({module_name})"
        return None, f"missing dependency '{exc.name}' while importing {module_name} (run: pip install -r requirements.txt)"
    except Exception as exc:
        return None, f"failed to import {module_name}: {type(exc).__name__}: {exc}"


def run_packaging_self_test() -> None:
    """Self-test TC-12 packaging isolation without requiring raw nuScenes-mini data."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        staging = root / "scene_staging"
        (staging / "point_clouds").mkdir(parents=True)
        (staging / "related_images" / "frame_000000").mkdir(parents=True)
        (staging / "annotations").mkdir(parents=True)

        (staging / "point_clouds" / "frame_000000.pcd").write_text("# dummy pcd\n", encoding="utf-8")
        (staging / "related_images" / "frame_000000" / "CAM_FRONT.jpg").write_bytes(b"dummyjpg")
        (staging / "annotations" / "default.json").write_text('{"items": []}', encoding="utf-8")

        student_zip = package_student_zip(staging, root / "student_scene_01.zip")
        teacher_zip = package_teacher_zip(staging, root / "teacher_scene_01.zip")

        with zipfile.ZipFile(student_zip, "r") as zf:
            s_files = sorted(zf.namelist())
        with zipfile.ZipFile(teacher_zip, "r") as zf:
            t_files = sorted(zf.namelist())

        assert s_files == [
            "pointcloud/frame_000000.pcd",
            "related_images/frame_000000_pcd/CAM_FRONT.jpg",
        ], f"Unexpected student ZIP layout: {s_files}"
        assert t_files == [
            "annotations/default.json",
            "point_clouds/default/frame_000000.pcd",
            "related_images/default/frame_000000/image_0.jpg",
        ], f"Unexpected teacher ZIP layout: {t_files}"
        print(f"[PASS TC-12] Student ZIP files (CVAT upload): {s_files}")
        print(f"[PASS TC-12] Teacher ZIP files (Datumaro 3D): {t_files}")


def run_pipeline(config: dict[str, Any], verify: bool = False) -> int:
    lidar_media, lidar_err = _load_optional_module("converter.lidar_media")
    convert_ann, ann_err = _load_optional_module("converter.convert_annotations")
    verify_gt, verify_err = _load_optional_module("converter.verify_gt")

    import_issues = []
    if lidar_media is None:
        import_issues.append(f"converter/lidar_media.py (Owner: TV2) -> {lidar_err}")
    if convert_ann is None:
        import_issues.append(f"converter/convert_annotations.py (Owner: TV3) -> {ann_err}")
    if verify and verify_gt is None:
        import_issues.append(f"converter/verify_gt.py (Owner: TV4) -> {verify_err}")

    if import_issues:
        print("[ERROR] Khong the chay pipeline do loi import:")
        for item in import_issues:
            print(f"  - {item}")
        return 2

    student_root = Path(config["paths"]["student_dir"])
    teacher_root = Path(config["paths"]["teacher_dir"])
    output_root = Path(config["paths"].get("output_root", teacher_root.parent))

    all_passed = True
    summary_rows: list[str] = []
    summary_records: list[dict[str, Any]] = []

    for scene_cfg in config["scenes"]:
        scene_id = scene_cfg["id"]
        print(f"=== Building scene: {scene_id} ({scene_cfg['nuscenes_name']}) ===")
        staging_dir = teacher_root / scene_id
        staging_dir.mkdir(parents=True, exist_ok=True)

        frames = lidar_media.export_scene_media(config, scene_cfg, staging_dir)
        max_delta_ms = round(max((float(f.get("lidar_cam_delta_ms", 0.0)) for f in frames), default=0.0), 2)
        ann_path = staging_dir / "annotations" / "default.json"
        ann_path.parent.mkdir(parents=True, exist_ok=True)
        convert_ann.export_scene_annotations(config, scene_cfg, frames, ann_path)

        student_zip = package_student_zip(staging_dir, student_root / f"{scene_id}_student.zip")
        teacher_zip = package_teacher_zip(staging_dir, teacher_root / f"{scene_id}_teacher.zip")
        s_mb = round(student_zip.stat().st_size / (1024 * 1024), 2)
        t_mb = round(teacher_zip.stat().st_size / (1024 * 1024), 2)
        print(f"  -> Media synced: {len(frames)} frames (max_ts_delta={max_delta_ms} ms)")
        print(f"  -> Student pack: {student_zip} ({s_mb:.2f} MB, 0 GT leak)")
        print(f"  -> Teacher pack: {teacher_zip} ({t_mb:.2f} MB)")

        scene_record: dict[str, Any] = {
            "scene_id": scene_id,
            "nuscenes_name": scene_cfg["nuscenes_name"],
            "frames": len(frames),
            "max_lidar_cam_delta_ms": max_delta_ms,
            "student_zip": str(student_zip),
            "student_zip_mb": s_mb,
            "teacher_zip": str(teacher_zip),
            "teacher_zip_mb": t_mb,
        }

        if verify and verify_gt is not None:
            report = verify_gt.verify_scene_gt(config, scene_cfg, staging_dir)
            if hasattr(verify_gt, "_print_report"):
                verify_gt._print_report(report)
            else:
                print(f"  -> GT fidelity report: {report}")
            passed = bool(report.get("passed", False))
            if not passed:
                all_passed = False
            status_tag = "PASS" if passed else "FAIL"
            err_pct = report.get("mean_point_error_pct")
            report_path = staging_dir / "verify_report.json"
            scene_record.update(
                {
                    "verified": True,
                    "passed": passed,
                    "mean_point_error_pct": err_pct,
                    "verify_report": str(report_path),
                }
            )
            summary_rows.append(
                f"  - {scene_id}: [{status_tag}] frames={len(frames)} | point_err={err_pct}% | "
                f"student={s_mb:.2f}MB | teacher={t_mb:.2f}MB | report={report_path}"
            )
        else:
            scene_record["verified"] = False
            summary_rows.append(
                f"  - {scene_id}: [BUILT] frames={len(frames)} | student={s_mb:.2f}MB | teacher={t_mb:.2f}MB (verify skipped)"
            )
        summary_records.append(scene_record)

    output_root.mkdir(parents=True, exist_ok=True)
    summary_json_path = output_root / "build_summary.json"
    summary_payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "verify_enabled": verify,
        "all_passed": all_passed if verify else None,
        "scenes": summary_records,
    }
    summary_json_path.write_text(json.dumps(summary_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== M43 Build Summary ===")
    for row in summary_rows:
        print(row)
    print(f"  -> Summary JSON: {summary_json_path}")

    if verify and not all_passed:
        print("[FAIL] GT fidelity verification failed on one or more scenes.")
        return 1
    if verify:
        print("[PASS] All scenes built and passed GT fidelity verification.")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="M43 nuScenes-mini -> CVAT Datumaro 3D Teaching Pack Builder")
    parser.add_argument("--config", type=Path, default=Path("converter/config.yaml"), help="Path to config.yaml")
    parser.add_argument("--check-config", action="store_true", help="Validate config.yaml only (TC-01)")
    parser.add_argument("--test-packaging", action="store_true", help="Run anti-GT-leak packaging self-test (TC-12)")
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Explicitly run converter/verify_gt.py after build (now enabled by default unless --no-verify)",
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip automatic converter/verify_gt.py check after build",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    config = load_and_validate_config(args.config)
    print(
        f"[PASS TC-01] Loaded {args.config}: "
        f"{len(config['scenes'])} scenes, "
        f"{len(config['classes'])} classes, "
        f"min_lidar_pts={config['filtering']['min_lidar_pts']}"
    )
    if args.test_packaging:
        run_packaging_self_test()
    if args.check_config or args.test_packaging:
        return 0
    do_verify = not args.no_verify
    return run_pipeline(config, verify=do_verify)


if __name__ == "__main__":
    raise SystemExit(main())
