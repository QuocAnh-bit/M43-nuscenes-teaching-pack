#!/usr/bin/env python3
"""M43 Studio v2 — Clean Backend API Server for M43 3D Annotation Platform.

Serves static frontend from `tools/studio_ui/` and provides APIs for:
  - Multi-dataset Plug-in Adapters (`nuScenes`, `KITTI 3D`, `Custom Raw LiDAR .pcd/.bin`)
  - Non-overwriting named exam pack management (`data_pack/packs/<name>/`)
  - CVAT Local (`http://localhost:8080`) & CVAT Online (`https://app.cvat.ai`) 1-click integration
    (Assign Student, Create Teacher GT, Create Blind QA Pair A+B, Pull & Grade, Batch Grade)
  - Single & Batch Class Grading + Pairwise Plagiarism Detection + Excel CSV Export
  - Branch 2: Cross-QA (Inter-Annotator Agreement) & 3D Box Fusion Consensus GT ZIP export
  - Live 6-Camera 3D Cuboid Projection (`0.033 px`) + Visual Diff Overlay (Student vs Teacher / A vs B)
"""
from __future__ import annotations

import argparse
import copy
import hmac
import json
import math
import mimetypes
import os
import re
import zipfile
from collections import Counter
import subprocess
import sys
import tempfile
import threading
import uuid
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import numpy as np
import yaml
from pyquaternion import Quaternion

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from converter.adapters import (  # noqa: E402
    build_custom_pcd_pack,
    build_kitti_pack,
    list_adapters,
    scan_custom_pcd,
    scan_kitti,
)
from converter.consensus_qa import (  # noqa: E402
    build_student_vs_teacher_diff,
    run_batch_grading,
    run_consensus_qa,
)
from converter.consensus_gt import (  # noqa: E402
    SceneContext,
    consensus_overview_diff,
    points_from_student_zip,
    poses_from_nusc,
    public_summary,
    run_consensus_gt,
    submission_flags_diff,
)
from converter.consensus_sim import simulate_annotators  # noqa: E402
from converter.grade_student import frame_key, grade, load_datumaro  # noqa: E402
from tools.cvat_client import CVATClient  # noqa: E402
from tools.md_render import render_report_page  # noqa: E402
from tools.studio_security import (  # noqa: E402
    ACCESS_COOKIE, access_cookie_ok, host_allowed, origin_allowed, resolve_public_file,
)
from tools.studio_drive import build_drive  # noqa: E402
from converter.adapters.lidar_geometry import ground_plane  # noqa: E402
from converter.adapters.scene_reconstructor import (  # noqa: E402
    build_frame_cloud_bytes,
    build_or_load_environment,
    inspect_capabilities,
)
from tools.studio_state import StudioState  # noqa: E402
from tools.studio_review import ReviewStore  # noqa: E402
from tools.studio_cards import (CardDecisions, CardEdits, apply_edits, build_cards, carry_over, clean_audit,  # noqa: E402
                                clean_edit, copy_decisions, fit_box, gather_fit_points, improve_card_cameras,
                                kept_decisions, match_tracks, return_fixes)
from functools import lru_cache

UI_DIR = REPO_ROOT / "tools" / "studio_ui"
DATA_PACK = REPO_ROOT / "data_pack"
PACKS_ROOT = DATA_PACK / "packs"
GRADING_OUT = DATA_PACK / "grading_runs"
STATE = StudioState(Path(os.environ["M43_STATE_DIR"]) if os.environ.get("M43_STATE_DIR") else DATA_PACK / "studio_state")   # bài đã giao, lịch sử chấm, Visual Diff: sống sót qua F5 / restart
REVIEWS = ReviewStore(STATE.root)
CARDS = CardDecisions(STATE.root)
EDITS = CardEdits(STATE.root)
LABELS_JSON = REPO_ROOT / "instructions" / "data" / "label.json"
BASE_CONFIG_PATH = REPO_ROOT / "converter" / "config.yaml"

_NUSC_CACHE: dict[tuple[str, str], Any] = {}

# Kiểm soát truy cập (xem tools/studio_security.py). Mặc định chỉ nhận Host là loopback.
_ALLOWED_HOSTS: set[str] = {h.strip().lower() for h in os.environ.get("M43_ALLOWED_HOSTS", "").split(",") if h.strip()}
_ALLOW_ANY_HOST = False
# Mã truy cập giảng viên: bắt buộc khi Studio mở ra mạng (xem main()). Rỗng = chỉ chạy cục bộ.
_ACCESS_KEY: str = os.environ.get("M43_ACCESS_KEY", "").strip()
_SCENE_GT_CACHE: dict[tuple[str, str], dict[str, Any]] = {}
_DIFF_STORE: dict[str, dict[str, Any]] = {}


def _safe_slug(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_\-]+", "_", name.strip()).strip("_")
    return slug or f"pack_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def _pack_root(pack_id: str | None) -> Path:
    if not pack_id or pack_id == "default":
        return DATA_PACK
    return PACKS_ROOT / _safe_slug(pack_id)


def _own(root: Path) -> bool:
    source = root / "SOURCE.txt"
    return root != DATA_PACK and source.is_file() and source.read_text(encoding="utf-8-sig").strip().lower() == "own"


def _demo_scene(root: Path, sid: str) -> bool:
    return sid == "vf_mau15" or (root / "bai_mau" / sid).is_dir()


def _answer(pack: str, sid: str, version: int | None = None) -> Path | None:
    """Resolve only an official answer. Never use a candidate or verification ZIP for grading."""
    if not all(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_-]+", v) for v in (pack, sid)):
        return None
    root = _pack_root(pack)
    if _own(root):
        if _demo_scene(root, sid):
            return None
        return REVIEWS.approved(pack, sid, root, version=version)
    target = root / "teacher" / f"{sid}_teacher.zip"
    return target if target.is_file() else None


def _catalogs() -> tuple[list, list]:
    """Preparation and training have different scene sets, even for the same pack."""
    work = _list_packs()
    official = []
    for p in work:
        if p["source"] == "nuscenes":
            official.append(p)
            continue
        root = _pack_root(p["id"])
        scenes = [z.removesuffix("_student.zip") for z in p["student_zips"]]
        p["demo_scenes"] = [sid for sid in scenes if _demo_scene(root, sid)]
        versions = {sid: version for sid in scenes if sid not in p["demo_scenes"]
                    and (version := REVIEWS.version(p["id"], sid, root))}
        p["approved_versions"] = versions
        if versions:
            # Never leak sibling draft scenes through the manifest or student ZIP list.
            official.append({**p, "manifest": None, "demo_scenes": [],
                             "student_zips": [f"{sid}_student.zip" for sid in versions],
                             "teacher_zips": [f"{sid}_teacher.zip" for sid in versions]})
    return official, work


def _list_packs() -> list[dict[str, Any]]:
    packs: list[dict[str, Any]] = []

    def inspect_pack(pid: str, label: str, root: Path) -> None:
        if not root.exists():
            return
        stu_zips = sorted(p.name for p in (root / "student").glob("*_student.zip")) if (root / "student").exists() else []
        tea_zips = sorted(p.name for p in (root / "teacher").glob("*_teacher.zip")) if (root / "teacher").exists() else []
        if not stu_zips and not tea_zips and pid != "default":
            return
        manifest_path = root / "MANIFEST.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else None
        packs.append({
            "id": pid,
            "label": label,
            "rel_root": root.relative_to(REPO_ROOT).as_posix(),
            "student_zips": stu_zips,
            "teacher_zips": tea_zips,
            "manifest": manifest,
            # "own": bộ của hệ thống (dữ liệu riêng, không lấy từ nuScenes); mặc định là nuScenes
            "source": "own" if _own(root) else "nuscenes",
        })

    inspect_pack("default", "Bộ chính thức T19 (1-Cam)", DATA_PACK)
    if PACKS_ROOT.exists():
        for d in sorted(PACKS_ROOT.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if d.is_dir():
                # Tên hiển thị tuỳ chọn trong LABEL.txt (giữ nguyên mã thư mục để không lệch bài đã giao).
                lab = d / "LABEL.txt"
                name = lab.read_text(encoding="utf-8").strip()[:60] if lab.is_file() else ""
                inspect_pack(d.name, f"Bộ đề: {name or d.name}", d)
    return packs


def _run_py(args: list[str], timeout: int = 900) -> dict[str, Any]:
    cmd = [sys.executable, *args]
    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "cmd": " ".join(args),
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def _get_nusc(dataroot: Path, version: str = "v1.0-mini") -> Any:
    key = (str(dataroot.resolve()), version)
    if key in _NUSC_CACHE:
        return _NUSC_CACHE[key]
    if not (dataroot / version).exists():
        return None
    from nuscenes.nuscenes import NuScenes
    nusc = NuScenes(version=version, dataroot=str(dataroot), verbose=False)
    _NUSC_CACHE[key] = nusc
    return nusc


# Mô tả cảnh nuScenes gốc là tiếng Anh: bản dịch đầy đủ cho 10 scene mini, các scene khác dịch theo cụm từ.
SCENE_DESC_VI = {
    "scene-0061": "Xe tải đỗ, công trường, ngã tư, rẽ trái, đi sau một xe van",
    "scene-0103": "Nhiều người đi bộ bên phải, chờ xe đang rẽ, dãy giá để xe đạp dài bên trái, người đi xe đạp",
    "scene-0553": "Chờ ở ngã tư, xe đạp, xe tải lớn, người đi bộ qua vạch kẻ đường, người đẩy xe nôi",
    "scene-0655": "Bãi đỗ xe, xe con đang đỗ, người băng qua đường ẩu, xe buýt nối toa, xe chăm sóc cây xanh",
    "scene-0757": "Đến ngã tư đông xe, xe buýt, chờ ở ngã tư, xe đạp, người đi bộ",
    "scene-0796": "Xe tay ga, người đi bộ trên vỉa hè, xe buýt, xe con, xe tải, hình nộm công nhân công trường, xe đạp, "
                  "đi qua ngã tư, xe con vượt xe mình",
    "scene-0916": "Bãi đỗ xe, giá để xe đạp, xe đạp đang đỗ, xe buýt, nhiều người đi bộ, xe tay ga đang đỗ, xe máy đang đỗ",
    "scene-1077": "Ban đêm, đường lớn, trạm xe buýt, tốc độ cao, xe công trình",
    "scene-1094": "Ban đêm, sau mưa, nhiều người đi bộ, phương tiện cá nhân (PMD), người xách túi, người băng qua đường ẩu, "
                  "xe tải, xe tay ga",
    "scene-1100": "Ban đêm, người đi bộ trên vỉa hè, người đi bộ qua vạch kẻ đường, xe tay ga, phương tiện cá nhân (PMD), "
                  "ánh sáng khó quan sát",
}
_PHRASE_VI = [
    ("construction vehicle", "xe công trình"), ("construction worker", "công nhân công trường"), ("construction", "công trường"),
    ("intersection", "ngã tư"), ("crosswalk", "vạch kẻ đường"), ("jaywalker", "người băng qua đường ẩu"),
    ("parking lot", "bãi đỗ xe"), ("parked", "đang đỗ"), ("pedestrians", "người đi bộ"), ("peds", "người đi bộ"),
    ("ped", "người đi bộ"), ("sidewalk", "vỉa hè"), ("bicycles", "xe đạp"), ("bicycle", "xe đạp"), ("cyclist", "người đi xe đạp"),
    ("motorcycle", "xe máy"), ("scooter", "xe tay ga"), ("truck", "xe tải"), ("bus stop", "trạm xe buýt"), ("bus", "xe buýt"),
    ("cars", "xe con"), ("car", "xe con"), ("night", "ban đêm"), ("rain", "mưa"), ("turn left", "rẽ trái"),
    ("turn right", "rẽ phải"), ("lane change", "chuyển làn"), ("high speed", "tốc độ cao"), ("traffic light", "đèn giao thông"),
    ("cross", "băng qua"), ("wait at", "chờ ở"), ("many", "nhiều"), ("big street", "đường lớn"), ("difficult lighting", "ánh sáng khó quan sát"),
]


def _desc_vi(name: str, desc: str) -> str:
    if name in SCENE_DESC_VI:
        return SCENE_DESC_VI[name]
    out = desc
    for en, vi in _PHRASE_VI:
        out = re.sub(rf"\b{re.escape(en)}\b", vi, out, flags=re.I)
    return out


def _scan_nuscenes(dataroot_str: str, version: str) -> dict[str, Any]:
    dataroot = Path(dataroot_str)
    if not dataroot.is_absolute():
        dataroot = (REPO_ROOT / dataroot).resolve()
    if not (dataroot / version).exists():
        return {"ok": False, "error": f"Không tìm thấy {dataroot / version}. Kiểm tra lại đường dẫn nuScenes."}
    try:
        nusc = _get_nusc(dataroot, version)
        scenes = []
        for s in nusc.scene:
            desc = s["description"]
            low = desc.lower()
            tags = ["Đêm" if "night" in low else "Ngày"]
            for keys, tag in ((("rain",), "Mưa"), (("intersection",), "Ngã tư"), (("parking lot",), "Bãi đỗ"),
                              (("many peds", "peds", "ped "), "Đông người"), (("construction",), "Công trường"),
                              (("bus", "truck"), "Xe lớn"), (("bicycle", "cyclist", "scooter", "motorcycle"), "Xe 2 bánh")):
                if any(k in low for k in keys) and tag not in tags:
                    tags.append(tag)
            scenes.append({
                "name": s["name"],
                "nbr_samples": s["nbr_samples"],
                "description": _desc_vi(s["name"], desc),
                "description_en": desc,
                "tags": ", ".join(tags),
            })
        return {"ok": True, "adapter": "nuscenes", "dataroot": str(dataroot), "version": version, "scenes": scenes}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _euler_xyz_matrix(rx: float, ry: float, rz: float) -> np.ndarray:
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    rx_m = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=np.float64)
    ry_m = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float64)
    rz_m = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=np.float64)
    return rx_m @ ry_m @ rz_m


def _lidar_to_cam(nusc: Any, lidar_sd: dict, cam_sd: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    l_cs = nusc.get("calibrated_sensor", lidar_sd["calibrated_sensor_token"])
    c_cs = nusc.get("calibrated_sensor", cam_sd["calibrated_sensor_token"])
    l_ego = nusc.get("ego_pose", lidar_sd["ego_pose_token"])
    c_ego = nusc.get("ego_pose", cam_sd["ego_pose_token"])

    r_cs_l = Quaternion(l_cs["rotation"]).rotation_matrix
    t_cs_l = np.asarray(l_cs["translation"], dtype=np.float64)
    r_ego_l = Quaternion(l_ego["rotation"]).rotation_matrix
    t_ego_l = np.asarray(l_ego["translation"], dtype=np.float64)
    r_ego_c = Quaternion(c_ego["rotation"]).rotation_matrix
    t_ego_c = np.asarray(c_ego["translation"], dtype=np.float64)
    r_cs_c = Quaternion(c_cs["rotation"]).rotation_matrix
    t_cs_c = np.asarray(c_cs["translation"], dtype=np.float64)

    r_rel = r_cs_c.T @ r_ego_c.T @ r_ego_l @ r_cs_l
    t_rel = r_cs_c.T @ (r_ego_c.T @ (r_ego_l @ t_cs_l + t_ego_l - t_ego_c) - t_cs_c)
    k_mat = np.asarray(c_cs["camera_intrinsic"], dtype=np.float64)
    return r_rel, t_rel, k_mat


def _project_boxes_for_cam(
    boxes: list[list[Any]], r_rel: np.ndarray, t_rel: np.ndarray, k_mat: np.ndarray, img_w: int = 1600, img_h: int = 900
) -> list[list[Any]]:
    out: list[list[Any]] = []
    unit = np.array(
        [
            [0.5, 0.5, -0.5], [0.5, -0.5, -0.5], [0.5, -0.5, 0.5], [0.5, 0.5, 0.5],
            [-0.5, 0.5, -0.5], [-0.5, -0.5, -0.5], [-0.5, -0.5, 0.5], [-0.5, 0.5, 0.5],
        ],
        dtype=np.float64,
    )
    for b_idx, b in enumerate(boxes):
        x, y, z, l, w, h, rx, ry, rz = b[2], b[3], b[4], b[5], b[6], b[7], b[8], b[9], b[10]
        r_box = _euler_xyz_matrix(rx, ry, rz)
        corners_l = (unit * np.array([l, w, h], dtype=np.float64)) @ r_box.T + np.array([x, y, z], dtype=np.float64)
        corners_c = corners_l @ r_rel.T + t_rel
        if np.all(corners_c[:, 2] <= 0.4) or np.min(corners_c[:, 2]) <= 0.15:
            continue
        proj = (k_mat @ corners_c.T).T
        uv = proj[:, :2] / proj[:, 2:3]
        in_x = (uv[:, 0] >= -80) & (uv[:, 0] <= img_w + 80)
        in_y = (uv[:, 1] >= -80) & (uv[:, 1] <= img_h + 80)
        if not np.any(in_x & in_y):
            continue
        flat = [round(float(v), 1) for pt in uv for v in pt]
        out.append([b_idx, flat])
    return out


def _pack_calib(root: Path, scene_id: str) -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, int, int]]:
    """Hiệu chuẩn LiDAR -> camera của bộ đề riêng (calib/<scene>.json), dùng khi không có nuScenes."""
    return _pack_calib_all(root, scene_id)[0]


def _pack_calib_all(root: Path, scene_id: str) -> tuple[dict[str, tuple], list[dict[str, tuple]]]:
    """(hiệu chuẩn chung, hiệu chuẩn riêng từng khung). Khoá "frames" (nếu có) giữ R, t của từng camera ở từng
    khung, vì camera chụp lệch thời điểm với LiDAR khi xe chạy; K và cỡ ảnh dùng chung."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", scene_id or ""):
        return {}, []
    p = root / "calib" / f"{scene_id}.json"
    if not p.is_file():
        return {}, []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        cams = raw.get("cameras", {})
        base = {f"{name}.jpg": (np.asarray(c["R"], dtype=np.float64), np.asarray(c["t"], dtype=np.float64),
                                np.asarray(c["K"], dtype=np.float64), int(c.get("width", 1600)), int(c.get("height", 900)))
                for name, c in cams.items()}
    except (ValueError, KeyError, TypeError, OSError):
        return {}, []
    per: list[dict[str, tuple]] = []
    try:
        for row in raw.get("frames") or []:
            cal = dict(base)
            for name, c in row.items():
                key = f"{name}.jpg"
                if key in base:
                    _, _, k_mat, w, h = base[key]
                    cal[key] = (np.asarray(c["R"], dtype=np.float64), np.asarray(c["t"], dtype=np.float64), k_mat, w, h)
            per.append(cal)
    except (ValueError, KeyError, TypeError, AttributeError):
        per = []   # khoá frames hỏng: quay về hiệu chuẩn chung như trước
    return base, per


def _calib_at(base: dict[str, tuple], per: list[dict[str, tuple]], f_idx: int) -> dict[str, tuple]:
    return per[f_idx] if 0 <= f_idx < len(per) else base


def _pack_geometry(root: Path, scene_id: str) -> dict[str, Any] | None:
    """Hành trình xe + mặt đường tính từ LiDAR của bộ đề riêng (calib/<scene>_geometry.json)."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", scene_id or ""):
        return None
    p = root / "calib" / f"{scene_id}_geometry.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
    except (ValueError, OSError):
        return None


def _resolve_nusc_scene(cfg: dict[str, Any], scene_id: str) -> tuple[Any, list[str]]:
    nusc_name = None
    for sc in cfg.get("scenes", []):
        if sc["id"] == scene_id:
            nusc_name = sc.get("nuscenes_name")
            break
    if nusc_name is None and scene_id.startswith("scene_"):
        nusc_name = scene_id.replace("_", "-")
    try:
        dr = Path(cfg["paths"]["nuscenes_dataroot"])
        if not dr.is_absolute():
            dr = (REPO_ROOT / dr).resolve()
        nusc = _get_nusc(dr, cfg["paths"].get("nuscenes_version", "v1.0-mini"))
        tokens: list[str] = []
        if nusc is not None and nusc_name:
            rec = next((s for s in nusc.scene if s["name"] == nusc_name), None)
            if rec:
                tok = rec["first_sample_token"]
                while tok:
                    tokens.append(tok)
                    tok = nusc.get("sample", tok)["next"]
        return nusc, tokens
    except Exception:
        return None, []


def _load_scene_gt(pack_id: str, scene_id: str) -> dict[str, Any]:
    if not all(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_-]+", v) for v in (pack_id, scene_id)):
        return {"error": "Bộ đề hoặc cảnh không hợp lệ."}
    cache_key = (pack_id, scene_id)

    root = _pack_root(pack_id)
    custom = _own(root)
    if custom:
        # The approved annotation is versioned, while media remain in the original student tree.
        ann_path = _answer(pack_id, scene_id) or root / "student" / scene_id / "annotations" / "default.json"
    else:
        ann_path = root / "teacher" / scene_id / "annotations" / "default.json"
    role = "student" if custom else "teacher"
    if not custom and not ann_path.exists():
        # A standalone teacher ZIP is sufficient for the cuboids. Only use
        # camera files actually installed in the pack, never extract ZIPs here.
        ann_path = root / "teacher" / (scene_id + "_teacher.zip")
    if not ann_path.exists():
        ann_path = root / "student" / scene_id / "annotations" / "default.json"
        role = "student"
    zip_only = custom and not ann_path.exists()
    if zip_only:
        ann_path = root / "student" / (scene_id + "_student.zip")
    if not ann_path.exists():
        return {"error": f"Chưa có dữ liệu cho {pack_id}/{scene_id}."}

    cfg_p = root / "config_used.yaml"
    if not cfg_p.exists():
        cfg_p = BASE_CONFIG_PATH
    # A pack may have been regenerated under the same name.
    cal_p = root / "calib" / f"{scene_id}.json"
    stamp = (role, str(ann_path), ann_path.stat().st_mtime_ns, cfg_p.stat().st_mtime_ns,
             cal_p.stat().st_mtime_ns if cal_p.is_file() else 0)
    cached = _SCENE_GT_CACHE.get(cache_key)
    if cached and cached["stamp"] == stamp:
        return cached["scene"]
    if zip_only:
        # Match the frame order used for consensus. Never import student annotations as GT.
        _, order = points_from_student_zip(ann_path)
        if not order:
            return {"error": "Gói học viên chưa có khung LiDAR."}
        data = {"items": [{"id": fid} for fid in order]}
        labels = []
    else:
        data = load_datumaro(ann_path)
        labels = [l["name"] for l in data["categories"]["label"]["labels"]]
    img_root = root / role / scene_id / "related_images" / "default"
    rel_base = img_root.relative_to(REPO_ROOT).as_posix()

    cfg = yaml.safe_load(cfg_p.read_text(encoding="utf-8"))
    nusc, sample_tokens = (None, []) if custom else _resolve_nusc_scene(cfg, scene_id)
    own_calib, own_frames = _pack_calib_all(root, scene_id)

    cam_order = ["CAM_FRONT_LEFT.jpg", "CAM_FRONT.jpg", "CAM_FRONT_RIGHT.jpg", "CAM_BACK_LEFT.jpg", "CAM_BACK.jpg", "CAM_BACK_RIGHT.jpg"]
    frames = []
    for f_idx, item in enumerate(data["items"]):
        fid = frame_key(item)
        if not fid or fid in (".", "..") or re.search(r"[:\\/\x00-\x1f]", fid):
            return {"error": "Mã khung hình không hợp lệ."}
        fdir = img_root / fid
        raw_cams = sorted(p.name for p in fdir.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}) if fdir.exists() else []
        cams = sorted(raw_cams, key=lambda c: (cam_order.index(c) if c in cam_order else 99, c))
        boxes = []
        for a in item.get("annotations", []):
            if a.get("type") != "cuboid_3d" or (a.get("attributes") or {}).get("outside") is True:
                continue
            pos = [round(v, 2) for v in a["position"]]
            rot = [round(v, 3) for v in a["rotation"]]
            scl = [round(v, 2) for v in a["scale"]]
            tid = (a.get("attributes") or {}).get("track_id", -1)
            boxes.append([labels[a["label_id"]], int(tid) if tid is not None else -1, pos[0], pos[1], pos[2], scl[0], scl[1], scl[2], rot[0], rot[1], rot[2]])

        proj_by_cam: dict[str, list[list[Any]]] = {}
        if nusc is not None and f_idx < len(sample_tokens):
            sample = nusc.get("sample", sample_tokens[f_idx])
            lidar_sd = nusc.get("sample_data", sample["data"]["LIDAR_TOP"])
            for cfile in cams:
                ch = "CAM_FRONT" if cfile.lower().startswith("image_") else Path(cfile).stem
                if ch in sample["data"]:
                    cam_sd = nusc.get("sample_data", sample["data"][ch])
                    r_rel, t_rel, k_mat = _lidar_to_cam(nusc, lidar_sd, cam_sd)
                    proj_by_cam[cfile] = _project_boxes_for_cam(boxes, r_rel, t_rel, k_mat)
        elif own_calib:
            cal_f = _calib_at(own_calib, own_frames, f_idx)
            for cfile in cams:
                if cfile in cal_f:
                    r_rel, t_rel, k_mat, w, h = cal_f[cfile]
                    proj_by_cam[cfile] = _project_boxes_for_cam(boxes, r_rel, t_rel, k_mat, w, h)

        frames.append({"id": fid, "cams": cams, "boxes": boxes, "proj": proj_by_cam})

    res = {"pack_id": pack_id, "scene_id": scene_id, "img_base_url": f"/files/{rel_base}", "labels": labels, "frames": frames}
    if custom:
        res["answer_version"] = REVIEWS.version(pack_id, scene_id, root)
    _SCENE_GT_CACHE[cache_key] = {"stamp": stamp, "scene": res}
    return res


def _store_visual_diff(
    pack_id: str,
    scene_id: str,
    title: str,
    ref_label: str,
    cmp_label: str,
    diff_frames: dict[str, dict[str, Any]],
    *, report: dict[str, Any] | None = None, client: CVATClient | None = None, kind: str = "grade",
    mode: str = "", demo: bool = False,
) -> str:
    """Attach 6-cam 2D projections to a Visual Diff payload and store it in memory for Tab 5."""
    root = _pack_root(pack_id)
    cfg_p = root / "config_used.yaml"
    cfg = yaml.safe_load((cfg_p if cfg_p.exists() else BASE_CONFIG_PATH).read_text(encoding="utf-8"))
    nusc, sample_tokens = (None, []) if _own(root) else _resolve_nusc_scene(cfg, scene_id)
    # Use the teacher's order for every projection, including renamed CVAT exports.
    # Never resolve file names supplied by an annotation as camera directories.
    scene = _load_scene_gt(pack_id, scene_id)
    own_calib, own_frames = _pack_calib_all(root, scene_id)
    samples = {frame["id"]: (i, frame["cams"]) for i, frame in enumerate(scene.get("frames", []))}
    enriched: dict[str, Any] = {}
    all_issues: list[dict[str, Any]] = []
    for fid, pair in diff_frames.items():
        f_idx, cams = samples.get(fid, (len(sample_tokens), []))
        ref_proj: dict[str, Any] = {}
        cmp_proj: dict[str, Any] = {}
        if nusc is not None and f_idx < len(sample_tokens):
            sample = nusc.get("sample", sample_tokens[f_idx])
            lidar_sd = nusc.get("sample_data", sample["data"]["LIDAR_TOP"])
            for cfile in cams:
                ch = "CAM_FRONT" if cfile.lower().startswith("image_") else Path(cfile).stem
                if ch in sample["data"]:
                    cam_sd = nusc.get("sample_data", sample["data"][ch])
                    r_rel, t_rel, k_mat = _lidar_to_cam(nusc, lidar_sd, cam_sd)
                    ref_proj[cfile] = _project_boxes_for_cam(pair["ref"], r_rel, t_rel, k_mat)
                    cmp_proj[cfile] = _project_boxes_for_cam(pair["cmp"], r_rel, t_rel, k_mat)
        elif own_calib:
            cal_f = _calib_at(own_calib, own_frames, f_idx)
            for cfile in cams:
                if cfile in cal_f:
                    r_rel, t_rel, k_mat, w, h = cal_f[cfile]
                    ref_proj[cfile] = _project_boxes_for_cam(pair["ref"], r_rel, t_rel, k_mat, w, h)
                    cmp_proj[cfile] = _project_boxes_for_cam(pair["cmp"], r_rel, t_rel, k_mat, w, h)
        enriched[fid] = {"ref": pair["ref"], "cmp": pair["cmp"], "ref_proj": ref_proj, "cmp_proj": cmp_proj,
                         "matched": pair.get("matched"), "graded": pair.get("graded", True),
                         "warnings": pair.get("warnings", []),
                         "stats": pair.get("stats"), "conf": pair.get("conf")}
        for iss in pair.get("issues", []):
            all_issues.append(iss)

    did = uuid.uuid4().hex
    if len(_DIFF_STORE) > 12:
        _DIFF_STORE.clear()
    _DIFF_STORE[did] = {
        "id": did,
        "pack_id": pack_id,
        "scene_id": scene_id,
        "title": title,
        "kind": kind,
        "consensusMode": mode,
        "demo": demo,
        "ref_label": ref_label,
        "cmp_label": cmp_label,
        "frames": enriched,
        "issues": all_issues,
        "score_100": (report or {}).get("score_100"),
        "tracking": (report or {}).get("tracking"),
        "grade": {k: report[k] for k in ("frames_graded", "matched_pairs", "gt_boxes", "student_boxes",
                   "tp", "fn", "fp", "thresholds", "lw_swapped", "unmatched_student_frames")
                  if report and k in report},
        "_drive_scope": _drive_scope(client),
    }
    if kind == "consensus":
        STATE.save_diff(did, _DIFF_STORE[did])
        return did
    try:
        STATE.save_diff(did, _DIFF_STORE[did])
    except OSError:
        pass  # không lưu được thì vẫn dùng bản trong bộ nhớ
    return did


def _load_scene_calibration(scene_hint: str) -> dict[str, Any]:
    hint = (scene_hint or "").strip()
    alias_map = {
        "scene_01_easy": "scene-0103",
        "scene-01-easy": "scene-0103",
        "scene_02_hard": "scene-0655",
        "scene-02-hard": "scene-0655",
    }
    nusc_name = alias_map.get(hint.lower())
    if not nusc_name:
        m = re.search(r"scene[\-_](\d{4})", hint, re.IGNORECASE)
        if m:
            nusc_name = f"scene-{m.group(1)}"
        elif "02" in hint or "hard" in hint.lower():
            nusc_name = "scene-0655"
        else:
            nusc_name = "scene-0103"

    cfg = yaml.safe_load(BASE_CONFIG_PATH.read_text(encoding="utf-8"))
    dr = Path(cfg["paths"]["nuscenes_dataroot"])
    if not dr.is_absolute():
        dr = (REPO_ROOT / dr).resolve()
    nusc = _get_nusc(dr, cfg["paths"].get("nuscenes_version", "v1.0-mini"))
    if nusc is None:
        return {"ok": False, "error": "Chưa tìm thấy nuScenes-mini."}
    rec = next((s for s in nusc.scene if s["name"] == nusc_name), None)
    if not rec:
        return {"ok": False, "error": f"Không thấy {nusc_name}.", "available": [s["name"] for s in nusc.scene]}

    channels = ["CAM_FRONT", "CAM_FRONT_LEFT", "CAM_FRONT_RIGHT", "CAM_BACK", "CAM_BACK_LEFT", "CAM_BACK_RIGHT"]
    frames_cal: list[dict[str, Any]] = []
    tok = rec["first_sample_token"]
    while tok:
        sample = nusc.get("sample", tok)
        lidar_sd = nusc.get("sample_data", sample["data"]["LIDAR_TOP"])
        cam_map: dict[str, Any] = {}
        for ch in channels:
            if ch not in sample["data"]:
                continue
            cam_sd = nusc.get("sample_data", sample["data"][ch])
            r_rel, t_rel, k_mat = _lidar_to_cam(nusc, lidar_sd, cam_sd)
            cam_map[ch] = {
                "R": [[round(float(v), 6) for v in row] for row in r_rel],
                "t": [round(float(v), 6) for v in t_rel],
                "K": [[round(float(v), 3) for v in row] for row in k_mat],
                "w": int(cam_sd.get("width", 1600)),
                "h": int(cam_sd.get("height", 900)),
            }
        if "CAM_FRONT" in cam_map:
            cam_map["image_0"] = cam_map["CAM_FRONT"]
        frames_cal.append(cam_map)
        tok = sample["next"]
    return {"ok": True, "scene": nusc_name, "available": [s["name"] for s in nusc.scene], "num_frames": len(frames_cal), "frames": frames_cal}


def _parse_multipart(ctype: str, raw: bytes) -> tuple[dict[str, str], list[tuple[str, str, bytes]]]:
    """Zero-dependency multipart/form-data parser supporting multiple uploaded files."""
    boundary = ctype.split("boundary=")[-1].strip().strip('"').encode("utf-8")
    parts = raw.split(b"--" + boundary)
    fields: dict[str, str] = {}
    files: list[tuple[str, str, bytes]] = []
    for part in parts:
        if b"\r\n\r\n" not in part:
            continue
        head_raw, content = part.split(b"\r\n\r\n", 1)
        if content.endswith(b"\r\n"):
            content = content[:-2]
        head = head_raw.decode("utf-8", errors="replace")
        m_name = re.search(r'name="([^"]+)"', head)
        if not m_name:
            continue
        field_name = m_name.group(1)
        m_file = re.search(r'filename="([^"]*)"', head)
        if m_file:
            fname = Path(m_file.group(1)).name
            if fname and content:
                files.append((field_name, fname, content))
        else:
            fields[field_name] = content.decode("utf-8", errors="replace").strip()
    return fields, files


_FULL_MODE: bool = os.environ.get("M43_FULL_MODE", "").strip().lower() in ("1", "true", "yes")


# Bài mẫu để demo: chấm bằng một nút, không phải chọn file. Mặc định là thư mục bài test của Test Kit
# nằm cạnh repo; đổi bằng biến M43_DEMO_DIR. Chỉ đọc file .zip/.json ngay trong thư mục đó.
DEMO_DIR = Path(os.environ.get("M43_DEMO_DIR") or REPO_ROOT.parent / "M43-Test-Kit-Mentor" / "3_Bai_Nop_Hoc_Vien_Test")


def _demo_samples(scene_id: str | None = None) -> list[Path]:
    if not DEMO_DIR.is_dir():
        return []
    files = sorted(p for p in DEMO_DIR.iterdir() if p.is_file() and p.suffix.lower() in (".zip", ".json"))
    if scene_id is None:
        return files
    m = re.search(r"scene_0*(\d+)", scene_id)
    want = int(m.group(1)) if m else 1
    return [p for p in files if int((re.search(r"scene_?0*(\d+)", p.name, re.I) or [None, "1"])[1]) == want]


def _grade_batch(files: list[tuple[str, bytes]], pack_id: str, teacher_zip: Path, only_annotated: bool) -> dict[str, Any]:
    GRADING_OUT.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="batch_", dir=str(GRADING_OUT)))
    items: list[tuple[str, Path]] = []
    for idx, (fname, fbytes) in enumerate(files):
        p = run_dir / f"{idx:02d}_{fname}"
        p.write_bytes(fbytes)
        items.append((fname, p))
    out = run_batch_grading(items, teacher_zip, run_dir, only_annotated=only_annotated)
    _attach_drive_ids(out, items, teacher_zip, pack_id, teacher_zip.name.removesuffix("_teacher.zip"))
    _finish_detail(out)
    out["csv_url"] = f"/files/{Path(out['csv_path']).relative_to(REPO_ROOT).as_posix()}"
    return out


def _status_payload() -> dict[str, Any]:
    official, work = _catalogs()
    return {
        "demo_samples": [p.name for p in _demo_samples()],
        "repo_root": str(REPO_ROOT),
        "nuscenes_ready": (REPO_ROOT / "data" / "nuScenes-mini" / "v1.0-mini").exists(),
        "in_docker": Path("/.dockerenv").exists(),
        "full_mode": _FULL_MODE,
        "adapters": list_adapters(),
        "packs": official,
        "work_packs": work,
        "reviews": REVIEWS.list(),
    }



# ---------------------------------------------------------------------------
# Giao bài / thu hồi / chấm cả lớp qua CVAT (organization) — trạng thái lưu ở STATE
# ---------------------------------------------------------------------------


def _norm_base(url: str) -> str:
    return url.strip().rstrip("/").lower()


def _owner(client: CVATClient) -> str:
    """Tài khoản CVAT đã đăng nhập thành công = giảng viên sở hữu 'lớp'. Mỗi giảng viên chỉ thấy bài / điểm của mình."""
    return str(client.username or "").strip().lower()


def _drive_scope(client: CVATClient | None) -> dict[str, str]:
    if client is None:
        return {"source": "upload"}
    return {"source": "cvat", "owner": _owner(client), "org": client.org or "",
            "base": _norm_base(client.public_url)}


_KIND_VI = {"miss": "Thiếu hộp", "fp": "Vẽ thừa", "class": "Sai nhãn", "pos": "Sai vị trí / kích thước",
            "yaw": "Sai hướng (yaw)", "bottom": "Lệch đáy", "idsw": "Đổi track ID"}


def _write_detail_xlsx(out: dict[str, Any]) -> None:
    """File Excel điểm chi tiết cả lớp: tổng hợp, 6 tiêu chí, theo loại đối tượng, theo khung, từng lỗi."""
    rows = out.get("rows") or []
    if not rows or not out.get("csv_path"):
        return
    plag: dict[str, list[str]] = {}
    for a in out.get("plagiarism_alerts") or []:
        plag.setdefault(a["student_a"], []).append(f'{a["student_b"]} ({a["similarity_pct"]}%)')
        plag.setdefault(a["student_b"], []).append(f'{a["student_a"]} ({a["similarity_pct"]}%)')
    crit_names: list[str] = []
    for r in rows:
        for rub in (r.get("_report") or r.get("_drive_report") or {}).get("rubric", []):
            if rub["criterion"] not in crit_names:
                crit_names.append(rub["criterion"])
    pct = lambda v: round(v * 100, 1) if isinstance(v, (int, float)) else ""
    summary, crit, per_cls, per_frame, errors = [], [], [], [], []
    for rank, r in enumerate(rows, 1):
        rep = r.get("_report") or r.get("_drive_report") or {}
        name = r.get("student", "")
        rub = {x["criterion"]: x for x in rep.get("rubric", [])}
        yaw = rep.get("yaw_err_deg") or {}
        summary.append([rank, name, r.get("score_100"), r.get("cert")]
                       + [rub[c]["points"] if c in rub else "" for c in crit_names]
                       + [pct(r.get("f1")), pct(r.get("precision")), pct(r.get("recall")), r.get("mean_iou_3d"), r.get("mean_yaw_deg"),
                          yaw.get("flipped_180", ""), yaw.get("off_90", ""), rep.get("lw_swapped", ""),
                          r.get("student_boxes"), r.get("gt_boxes"), r.get("tp"), r.get("fp"), r.get("fn"), r.get("idsw"),
                          rep.get("score_raw", ""), rep.get("coverage_factor", ""), "; ".join(plag.get(name, [])) or "Không"])
        for x in rep.get("rubric", []):
            crit.append([name, x["criterion"], x["weight"], pct(x["ratio"]), x["points"]])
        for c, pc in (rep.get("per_class") or {}).items():
            per_cls.append([name, c, pc.get("gt"), pc.get("pred"), pc.get("tp"), pc.get("fn"),
                            pct(pc.get("precision")), pct(pc.get("recall")), pct(pc.get("f1"))])
        for f in rep.get("per_frame") or []:
            per_frame.append([name, f.get("frame"), f.get("gt"), f.get("student"), f.get("tp"), f.get("fn"), f.get("fp")])
        for it in r.get("_issues") or []:
            kinds = it.get("kinds") or []
            errors.append([name, it.get("frame"), ", ".join(_KIND_VI.get(k, k) for k in kinds), it.get("label"), it.get("st_label"),
                           it.get("track"), it.get("st_track"), it.get("iou_3d"), it.get("yaw_err_deg"), it.get("dz_cm"), it.get("detail")])
    sheets = [
        ("Tong hop", ["Hạng", "Học viên / File", "Điểm (/100)", "Xếp loại"] + crit_names
         + ["F1 (%)", "Precision (%)", "Recall (%)", "3D IoU TB", "Yaw lệch TB (°)", "Ngược 180°", "Lệch 90°", "Đổi dài/rộng",
            "Hộp HV vẽ", "Hộp đáp án", "TP", "FP (thừa)", "FN (thiếu)", "Đổi track ID", "Điểm thô", "Hệ số phủ", "Nghi chép bài với"],
         summary, [6, 34, 11, 16] + [22] * len(crit_names) + [9, 12, 10, 10, 13, 10, 9, 12, 10, 11, 7, 9, 10, 12, 10, 10, 34]),
        ("Tieu chi", ["Học viên / File", "Tiêu chí", "Trọng số", "Tỉ lệ đạt (%)", "Điểm"], crit, [34, 55, 10, 13, 9]),
        ("Theo loai doi tuong", ["Học viên / File", "Loại", "Đáp án", "HV vẽ", "TP", "Thiếu (FN)", "Precision (%)", "Recall (%)", "F1 (%)"],
         per_cls, [34, 14, 9, 9, 7, 11, 13, 11, 9]),
        ("Theo khung", ["Học viên / File", "Khung", "Đáp án", "HV vẽ", "TP", "Thiếu (FN)", "Thừa (FP)"], per_frame, [34, 16, 9, 9, 7, 11, 10]),
        ("Loi chi tiet", ["Học viên / File", "Khung", "Loại lỗi", "Nhãn đáp án", "Nhãn HV", "Track đáp án", "Track HV",
                          "3D IoU", "Yaw lệch (°)", "Đáy lệch (cm)", "Mô tả"], errors, [34, 16, 26, 13, 13, 12, 10, 9, 12, 13, 60]),
    ]
    from converter.xlsx_lite import write_xlsx
    run_dir = Path(out["csv_path"]).parent
    xp = write_xlsx(run_dir / "diem_chi_tiet.xlsx", sheets)
    out["xlsx_url"] = f"/files/{xp.relative_to(REPO_ROOT).as_posix()}"

    # Mỗi học viên một file riêng chỉ chứa bài của mình (để gửi trả từng người, không lộ điểm bạn khác).
    per_dir = run_dir / "loi_tung_hoc_vien"
    per_dir.mkdir(exist_ok=True)
    head = sheets[0][1]
    used: set[str] = set()
    per_files: list[Path] = []
    for rank, r in enumerate(rows, 1):
        name = r.get("student", "")
        stem = re.sub(r"\.zip$", "", name, flags=re.I)
        safe = re.sub(r"[^0-9A-Za-z_.-]+", "_", stem).strip("._")[:60] or "hoc_vien"
        fn = f"{rank:02d}_{safe}"
        while fn in used:
            fn += "_"
        used.add(fn)
        mine = lambda tbl: [x for x in tbl if x[0] == name]
        info = [[h, v] for h, v in zip(head, summary[rank - 1]) if h != "Hạng"]
        errs = mine(errors)
        kinds = Counter(k.strip() for e in errs for k in str(e[2]).split(",") if k.strip())
        info.append(["Tổng số lỗi", len(errs)])
        info += [[f"  · {k}", n] for k, n in kinds.most_common()]
        sh = [("Tong quan", ["Mục", "Giá trị"], info, [40, 40]),
              ("Tieu chi", sheets[1][1][1:], [x[1:] for x in mine(crit)], sheets[1][3][1:]),
              ("Theo loai doi tuong", sheets[2][1][1:], [x[1:] for x in mine(per_cls)], sheets[2][3][1:]),
              ("Theo khung", sheets[3][1][1:], [x[1:] for x in mine(per_frame)], sheets[3][3][1:]),
              ("Loi chi tiet", sheets[4][1][1:], [x[1:] for x in errs], sheets[4][3][1:])]
        fp = write_xlsx(per_dir / f"{fn}.xlsx", sh)
        per_files.append(fp)
        r["errors_xlsx_url"] = f"/files/{fp.relative_to(REPO_ROOT).as_posix()}"
        r["error_count"] = len(errs)
    zp = run_dir / "loi_tung_hoc_vien.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for fp in per_files:
            z.write(fp, fp.name)
    out["per_student_zip_url"] = f"/files/{zp.relative_to(REPO_ROOT).as_posix()}"


def _finish_detail(out: dict[str, Any]) -> None:
    try:
        _write_detail_xlsx(out)
    except Exception as exc:  # file Excel lỗi thì vẫn giữ bảng điểm và CSV
        out["xlsx_error"] = str(exc)[:200]
    _strip_detail(out)


def _strip_detail(out: dict[str, Any]) -> None:
    for r in out.get("rows") or []:
        for k in ("_report", "_issues", "_drive_report"):
            r.pop(k, None)


def _attach_drive_ids(out: dict[str, Any], items: list[tuple[str, Path]], teacher: Path,
                      pack_id: str, scene_id: str, client: CVATClient | None = None) -> None:
    # Ranking is sorted. Match to the actual upload path even for duplicate student names.
    uploads = {str(path): path for _, path in items}
    for row in out["rows"]:
        path = uploads[row["path"]]
        label = row["student"]
        try:
            report = row.pop("_drive_report")
            row["_report"] = report
            diff = build_student_vs_teacher_diff(path, teacher, report=report)
            row["_issues"] = [it for fr in diff.values() if isinstance(fr, dict) for it in fr.get("issues", [])]
            row["diff_id"] = _store_visual_diff(pack_id, scene_id, f"Visual Diff · {label} vs Teacher",
                                                "Teacher GT", label, diff, report=report, client=client)
        except (ValueError, KeyError, OSError, IndexError) as exc:
            # A replay failure must not discard the grade or the other students' results.
            row["drive_error"] = str(exc)[:240]


_CARDS_CACHE: dict[str, dict[str, Any]] = {}


def _attach_card_cameras(built: dict[str, Any], calib: dict[str, tuple],
                         per_frame: list[dict[str, tuple]] | None = None, frame_index: dict[str, int] | None = None) -> None:
    """Gắn ma trận chiếu P = K·[R|t] (LiDAR -> ảnh) của camera đang hiện trên thẻ, để trình duyệt chiếu lại hộp
    giảng viên đang sửa lên ảnh. Có hiệu chuẩn riêng từng khung thì dùng đúng khung của thẻ.
    Không có hiệu chuẩn (calib/<cảnh>.json) thì để trống: ảnh giữ hộp cũ như trước."""
    for card in built.get("cards") or []:
        cam = card.get("camera") or {}
        if cam.get("frame") and cam["frame"] != card.get("frame"):
            continue   # ảnh mượn từ khung khác: hộp đang sửa (toạ độ khung thẻ) không chiếu đúng lên ảnh này
        f_idx = (frame_index or {}).get(card.get("frame"), -1)
        cal = _calib_at(calib, per_frame or [], f_idx).get(cam.get("file") or "")
        if not cal:
            continue
        r_rel, t_rel, k_mat, w, h = cal
        cam["P"] = np.round(k_mat @ np.c_[r_rel, t_rel], 6).tolist()
        cam["size"] = [w, h]


def _consensus_cards(review_id: str) -> dict[str, Any]:
    """Thẻ từng vật (3 góc chiếu) của một bản đồng thuận đã lưu."""
    if not isinstance(review_id, str) or not re.fullmatch(r"[a-f0-9]{32}", review_id):
        return {"ok": False, "error": "Mã bản đồng thuận không hợp lệ."}
    record = REVIEWS.get(review_id)
    if review_id not in _CARDS_CACHE:
        root = _pack_root(record["pack_id"])
        zp = root / "student" / f"{record['scene_id']}_student.zip"
        if not zp.is_file():
            return {"ok": False, "error": "Không tìm thấy gói LiDAR của cảnh này."}
        getter, _ = points_from_student_zip(zp)
        scene = _load_scene_gt(record["pack_id"], record["scene_id"])

        def load(did: str) -> dict | None:
            if not re.fullmatch(r"[a-f0-9]{32}", did or ""):
                return None
            return _DIFF_STORE.get(did) or STATE.load_diff(did)
        if len(_CARDS_CACHE) > 6:
            _CARDS_CACHE.clear()
        built = build_cards(record, load, scene, getter)
        base, per = _pack_calib_all(root, record["scene_id"])
        f_index = {f["id"]: i for i, f in enumerate(scene.get("frames") or [])}
        if base and built.get("cards"):
            oid = (record.get("result") or {}).get("overview_id") or ""
            try:
                improve_card_cameras(built, load(oid), lambda fid: _calib_at(base, per, f_index.get(fid, -1)), getter,
                                     [f["id"] for f in scene.get("frames") or []], scene.get("img_base_url", ""))
            except (ValueError, KeyError, IndexError, TypeError) as exc:   # ảnh minh hoạ hỏng không được chặn cả màn duyệt
                print(f"[cards] bỏ qua chọn lại camera: {exc}")
        _attach_card_cameras(built, base, per, f_index)
        _CARDS_CACHE[review_id] = built
    out = dict(_CARDS_CACHE[review_id])
    carry = _card_carry(review_id, record, out) if out.get("ok") else {}
    if out.get("cards"):
        out["cards"] = [{k: v for k, v in c.items() if k != "_src"} for c in out["cards"]]
    out["carry"] = carry
    out["decisions"] = CARDS.get(review_id)
    out["edits"] = EDITS.get(review_id)["edits"]
    applied = (REVIEWS.get(review_id).get("result") or {}).get("edits_applied") or {}
    out["edits_pending"] = out["edits"] != applied
    out["edited_from"] = (REVIEWS.get(review_id).get("result") or {}).get("edited_from")
    return out


def _load_overview(record: dict[str, Any]) -> dict[str, Any] | None:
    oid = (record.get("result") or {}).get("overview_id") or ""
    return (_DIFF_STORE.get(oid) or STATE.load_diff(oid)) if re.fullmatch(r"[a-f0-9]{32}", oid) else None


def _card_carry(review_id: str, record: dict[str, Any], built: dict[str, Any]) -> dict[str, Any]:
    """Bản gộp lại sau khi trả lại: so từng vật với lần trước. Vật đã "Đạt" mà không đổi thì giữ quyết định,
    vật lần trước cần sửa thì đưa lên kèm ghi chú cũ. Tính một lần, lưu cạnh quyết định của bản mới."""
    prev = (record.get("result") or {}).get("prev_review")
    if not isinstance(prev, str) or not re.fullmatch(r"[a-f0-9]{32}", prev) or prev == review_id:
        return {}
    path = CARDS.root / f"{review_id}.carry.json"
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    try:
        old_rec = REVIEWS.get(prev)
        old_ov, new_ov = _load_overview(old_rec), _load_overview(record)
        old = _consensus_cards(prev)
        if not old_ov or not new_ov or not old.get("ok"):
            return {}
        carry = carry_over(old["cards"], built["cards"], match_tracks(old_ov, new_ov), CARDS.get(prev))
    except (ValueError, KeyError, OSError, zipfile.BadZipFile):
        return {}
    CARDS.root.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(carry, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    CARDS.seed(review_id, kept_decisions(carry))
    return carry


def _review_extra(record: dict[str, Any], action: str, audit: Any) -> dict[str, Any]:
    """Phê duyệt: lưu hồ sơ tự duyệt. Trả lại: lưu danh sách vật cần sửa kèm lỗi của từng người vẽ."""
    try:
        built = _consensus_cards(record["id"]) if (record.get("result") or {}).get("overview_id") else {}
    except (ValueError, KeyError, OSError, zipfile.BadZipFile):
        built = {}   # không dựng được thẻ thì vẫn cho quyết định, chỉ thiếu hồ sơ chi tiết
    cards = built.get("cards") or []
    decisions, edits = CARDS.get(record["id"]), EDITS.get(record["id"])["edits"]
    if action == "approve":
        return {"audit": clean_audit(audit, cards, decisions, edits)}
    return {"fixes": return_fixes(cards, decisions, edits)}


def _card_of(review_id: str, key: str) -> dict[str, Any]:
    _consensus_cards(review_id)
    card = next((c for c in _CARDS_CACHE.get(review_id, {}).get("cards") or [] if c["key"] == key), None)
    if card is None:
        raise ValueError("Không tìm thấy vật này trong bản đồng thuận.")
    return card


_FIT_CACHE: dict[tuple[str, str], dict[str, Any]] = {}
_FIT_LOCK = threading.Lock()


def _card_fit(review_id: str, key: str, box: Any) -> dict[str, Any]:
    """Nút "Ôm sát điểm LiDAR": co hộp đáp án của một vật theo điểm LiDAR gom từ nhiều khung, giữ hướng xe.
    Chỉ tính hình học trên số đo; kết quả chỉ điền vào bộ sửa, giảng viên vẫn phải bấm lưu."""
    card = _card_of(review_id, key)
    if card["kind"] != "consensus" or not card.get("cons"):
        raise ValueError("Chỉ ôm sát được vật đã có trong đáp án.")
    if not isinstance(box, dict):
        raise ValueError("Thiếu hộp hiện tại.")
    clean = {}
    for k, lo, hi in (("du", -10, 10), ("dv", -10, 10), ("dz", -5, 5), ("dyaw", -7, 7), ("L", 0.05, 30), ("W", 0.05, 30), ("H", 0.05, 30)):
        v = box.get(k)
        if type(v) not in (int, float) or not math.isfinite(v) or not lo <= v <= hi:
            raise ValueError("Hộp hiện tại không hợp lệ.")
        clean[k] = float(v)
    ck = (review_id, key)
    got = _FIT_CACHE.get(ck)   # giữ bản trong biến: luồng khác có dọn bộ nhớ tạm cũng không làm hỏng yêu cầu này
    if got is None:
        record = REVIEWS.get(review_id)
        zp = _pack_root(record["pack_id"]) / "student" / f"{record['scene_id']}_student.zip"
        if not zp.is_file():
            raise ValueError("Không tìm thấy gói LiDAR của cảnh này.")
        oid = (record.get("result") or {}).get("overview_id") or ""
        overview = (_DIFF_STORE.get(oid) or STATE.load_diff(oid)) if re.fullmatch(r"[a-f0-9]{32}", oid) else None
        if not overview:
            raise ValueError("Không tìm thấy bản gộp của lần đồng thuận này.")
        getter, _ = points_from_student_zip(zp)
        half = tuple(max(float(h), 2.0) for h in card["half"])
        got = gather_fit_points(overview, card["track"], getter, half, plane=ground_plane)
        with _FIT_LOCK:
            if len(_FIT_CACHE) >= 40:   # bỏ bản cũ nhất thay vì xoá sạch
                _FIT_CACHE.pop(next(iter(_FIT_CACHE)), None)
            _FIT_CACHE[ck] = got
    out = fit_box(got["pts"], got["ground"], clean, view=got.get("view"))
    pts = got["pts"]
    if len(pts) > 3000:  # điểm đã dùng, để giảng viên tự kiểm trên 3 hình
        pts = pts[np.linspace(0, len(pts) - 1, 3000).astype(int)]
    return {"ok": True, "box": {k: out[k] for k in ("du", "dv", "dz", "dyaw", "L", "W", "H")},
            "points": out["points"], "frames": got["frames"], "ground": out["ground"], "notes": out["notes"],
            "pts": np.round(pts * 100).astype(int).tolist()}


def _apply_card_edits(review_id: str) -> dict[str, Any]:
    """Tạo bản chờ duyệt mới = bản gộp gốc + các chỗ sửa tay của giảng viên. Phê duyệt vẫn qua hàng đợi như cũ."""
    record = REVIEWS.get(review_id)
    edits = EDITS.get(review_id)["edits"]
    if not edits:
        raise ValueError("Chưa có chỗ sửa tay nào.")
    result = copy.deepcopy(record["result"])
    url = result.get("base_zip_url") or result.get("consensus_zip_url") or ""
    base = (REPO_ROOT / url.removeprefix("/files/")).resolve()
    if not url.startswith("/files/") or base.name != "consensus_gt.zip" or not base.is_relative_to(GRADING_OUT.resolve()):
        raise ValueError("Không tìm thấy bản gộp gốc.")
    with zipfile.ZipFile(base) as archive:
        data = json.loads(archive.read("annotations/default.json"))
    _consensus_cards(review_id)
    cards = {c["key"]: c for c in _CARDS_CACHE[review_id]["cards"]}
    count = apply_edits(data, edits, cards)
    if not count:
        raise ValueError("Bản sửa không còn hộp nào.")
    out_dir = Path(tempfile.mkdtemp(prefix="consensus_edit_", dir=str(GRADING_OUT))) / "ket_qua"
    out_dir.mkdir()
    cons_json = out_dir / "consensus_gt.json"
    cons_zip = out_dir / "consensus_gt.zip"
    payload = json.dumps(data, ensure_ascii=False)
    cons_json.write_text(payload, encoding="utf-8")
    with zipfile.ZipFile(cons_zip, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("annotations/default.json", payload)
    rel = lambda p: f"/files/{p.relative_to(REPO_ROOT).as_posix()}"  # noqa: E731
    result["base_zip_url"] = url
    result["consensus_zip_url"] = rel(cons_zip)
    result["edited_from"] = review_id
    result["manual_edits"] = len(edits)
    result["edits_applied"] = edits
    result.setdefault("consensus", {})["boxes"] = count
    root = _pack_root(record["pack_id"])
    new = REVIEWS.register(record["pack_id"], record["scene_id"], record["source"], record.get("demo"), result,
                           cons_json, cons_zip, root)
    EDITS.copy(review_id, new["id"])
    copy_decisions(CARDS, review_id, new["id"])
    return {"ok": True, "review_id": new["id"], "boxes": count, "edits": len(edits)}


def _drive_payload(did: str, client: CVATClient | None = None) -> dict[str, Any]:
    if not isinstance(did, str) or not re.fullmatch(r"[a-f0-9]{10}|[a-f0-9]{32}", did):
        return {"ok": False, "error": "Mã kết quả không hợp lệ."}
    diff = _DIFF_STORE.get(did) or STATE.load_diff(did)
    if not diff or diff.get("id") != did or (diff.get("ref_label") != "Teacher GT" and diff.get("kind") != "consensus"):
        return {"ok": False, "error": "Không có kết quả đối chiếu đáp án. Hãy chấm lại bài."}
    scope = diff.get("_drive_scope")
    if not scope:
        # Older CVAT exports have no reliable owner binding. Do not treat them as uploads.
        return {"ok": False, "error": "Kết quả cũ chưa có dữ liệu hành trình. Hãy chấm lại bài một lần."}
    if scope.get("source") == "cvat" and client is None:
        return {"ok": False, "need_cvat": True, "error": "Hãy kết nối tài khoản CVAT đã chấm bài."}
    if scope != _drive_scope(client):
        return {"ok": False, "error": "Kết quả này thuộc tài khoản hoặc tổ chức CVAT khác."}
    pack, sid = diff["pack_id"], diff["scene_id"]
    return _render_drive(pack, sid, diff)


def _render_drive(pack: str, sid: str, diff: dict[str, Any] | None = None) -> dict[str, Any]:
    if not all(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_-]+", v) for v in (pack, sid)):
        return {"ok": False, "error": "Bộ đề hoặc cảnh không hợp lệ."}
    # Mô phỏng 3D chỉ để duyệt nhãn: cần đáp án, hoặc một kết quả có hộp (chấm bài, đáp án đồng thuận).
    if diff is None and not _answer(pack, sid):
        return {"ok": False, "error": "Chưa có đáp án cho cảnh đã chọn."}
    scene = _load_scene_gt(pack, sid)
    if "error" in scene:
        return {"ok": False, "error": scene["error"]}
    if diff is None:
        if not any(f["boxes"] for f in scene["frames"]):
            return {"ok": False, "error": "Cảnh chưa có hộp để duyệt."}
        diff = {"pack_id": pack, "scene_id": sid, "preview": True, "cmp_label": "Đáp án",
                "frames": {f["id"]: {"ref": [[*b, "hit"] for b in f["boxes"]],
                                    "ref_proj": f["proj"], "graded": False} for f in scene["frames"]}}
    cfg_path = _pack_root(pack) / "config_used.yaml"
    cfg = yaml.safe_load((cfg_path if cfg_path.exists() else BASE_CONFIG_PATH).read_text(encoding="utf-8"))
    if not any(row.get("ref") or row.get("cmp") for row in diff["frames"].values()):
        return {"ok": False, "error": "Chưa có nhãn để mở mô phỏng 3D."}
    root = _pack_root(pack)
    nusc, tokens = (None, []) if _own(root) else _resolve_nusc_scene(cfg, sid)
    own = _pack_geometry(root, sid) if not tokens else None
    own_calib = _pack_calib(root, sid)
    drive = build_drive(diff, scene, nusc, tokens, _euler_xyz_matrix, own)
    _attach_scene_cloud(drive, root, sid, diff)
    caps = inspect_capabilities(root, sid, drive, nusc=nusc, tokens=tokens, own_geo=own, own_calib=own_calib)
    drive["envMeta"] = caps
    drive["packId"] = pack
    did_q = f"&did={diff['id']}" if isinstance(diff.get("id"), str) and re.fullmatch(r"[a-f0-9]{10}|[a-f0-9]{32}", diff["id"]) else ""
    if caps.get("hasLidar"):
        drive["envUrl"] = f"/api/drive/env?pack={pack}&scene={sid}{did_q}"
        for f in drive.get("frames", []):
            if not f.get("cloud") and re.fullmatch(r"[A-Za-z0-9_.-]+", str(f.get("id"))):
                f["cloud"] = {
                    "url": f"/api/drive/cloud?pack={pack}&scene={sid}&frame={f['id']}",
                    "n": 0,
                    "origin": [0.0, 0.0],
                    "dynamic": True,
                }
    return {"ok": True, "drive": drive}


def _drive_env_payload(pack: str, sid: str, did: str = "") -> dict[str, Any]:
    if not all(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_-]+", v) for v in (pack, sid)):
        return {"ok": False, "error": "Bộ đề hoặc cảnh không hợp lệ."}
    root = _pack_root(pack)
    if not root.is_dir():
        return {"ok": False, "error": "Không tìm thấy bộ đề."}
    diff = None
    if did and re.fullmatch(r"[a-f0-9]{10}|[a-f0-9]{32}", did):
        diff = _DIFF_STORE.get(did) or STATE.load_diff(did)
        if diff and (diff.get("pack_id") != pack or diff.get("scene_id") != sid):
            diff = None
    scene = _load_scene_gt(pack, sid)
    if "error" in scene:
        return {"ok": False, "error": scene["error"]}
    if diff is None:
        diff = {"pack_id": pack, "scene_id": sid, "preview": True, "cmp_label": "Đáp án",
                "frames": {f["id"]: {"ref": [[*b, "hit"] for b in f["boxes"]],
                                     "ref_proj": f["proj"], "graded": False} for f in scene["frames"]}}
    cfg_path = root / "config_used.yaml"
    cfg = yaml.safe_load((cfg_path if cfg_path.exists() else BASE_CONFIG_PATH).read_text(encoding="utf-8"))
    nusc, tokens = (None, []) if _own(root) else _resolve_nusc_scene(cfg, sid)
    own = _pack_geometry(root, sid) if not tokens else None
    own_calib = _pack_calib(root, sid)
    drive = build_drive(diff, scene, nusc, tokens, _euler_xyz_matrix, own)
    env = build_or_load_environment(root, sid, drive, STATE.root, nusc=nusc, tokens=tokens, own_geo=own, own_calib=own_calib)
    return {"ok": True, "env": env}


def _drive_cloud_payload(pack: str, sid: str, fid: str) -> tuple[bytes, int, list[float]] | None:
    if not all(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_-]+", v) for v in (pack, sid)):
        return None
    if not isinstance(fid, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", fid) or ".." in fid:
        return None
    root = _pack_root(pack)
    if not root.is_dir():
        return None
    cfg_path = root / "config_used.yaml"
    cfg = yaml.safe_load((cfg_path if cfg_path.exists() else BASE_CONFIG_PATH).read_text(encoding="utf-8"))
    nusc, tokens = (None, []) if _own(root) else _resolve_nusc_scene(cfg, sid)
    own_geo = _pack_geometry(root, sid) if not tokens else None
    own_calib = _pack_calib(root, sid)
    sample_token = None
    origin = [0.0, 0.0]
    matrix = np.diag([1.0, -1.0, 1.0])
    if nusc is not None and tokens:
        m = re.fullmatch(r"frame_(\d+)", fid)
        fidx = int(m.group(1)) if m else -1
        if 0 <= fidx < len(tokens):
            sample_token = tokens[fidx]
            try:
                from pyquaternion import Quaternion
                s0 = nusc.get("sample", tokens[0])
                l0 = nusc.get("sample_data", s0["data"]["LIDAR_TOP"])
                p0 = nusc.get("ego_pose", l0["ego_pose_token"])
                base = np.asarray(p0["translation"], dtype=float)
                init_R = Quaternion(p0["rotation"]).rotation_matrix
                ang = math.atan2(init_R[1, 0], init_R[0, 0])
                sa, ca = math.sin(ang), math.cos(ang)
                tf_m = np.array([[sa, -ca, 0], [-ca, -sa, 0], [0, 0, 1.0]])
                sf = nusc.get("sample", sample_token)
                lf = nusc.get("sample_data", sf["data"]["LIDAR_TOP"])
                ep = nusc.get("ego_pose", lf["ego_pose_token"])
                cs = nusc.get("calibrated_sensor", lf["calibrated_sensor_token"])
                loc = tf_m @ (np.asarray(ep["translation"], dtype=float) - base)
                orient = tf_m @ Quaternion(ep["rotation"]).rotation_matrix
                orig3 = loc + orient @ np.asarray(cs["translation"], dtype=float)
                origin = [round(float(orig3[0]), 3), round(float(orig3[1]), 3)]
                matrix = orient @ Quaternion(cs["rotation"]).rotation_matrix
            except Exception:
                pass
    elif own_geo and own_geo.get("continuous") and own_geo.get("frames") and fid in own_geo["frames"]:
        idx = own_geo["frames"].index(fid)
        T = np.asarray(own_geo["poses"][idx], dtype=float)
        flip = np.diag([1.0, -1.0, 1.0])
        orig3 = flip @ T[:3, 3]
        origin = [round(float(orig3[0]), 3), round(float(orig3[1]), 3)]
        matrix = flip @ T[:3, :3]
    return build_frame_cloud_bytes(root, sid, fid, STATE.root, nusc=nusc, sample_token=sample_token,
                                   own_calib=own_calib, origin=origin, matrix=matrix)


@lru_cache(maxsize=16)
def _legacy_ground(path: Path, stamp: int) -> dict:
    # Existing measured clouds lack the plane in index.json. Reproduce it without
    # writing to any existing pack. Only keep the four plane coefficients in memory.
    from converter.adapters.lidar_geometry import scene_cloud_ground
    planes = {}
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name.startswith("pointcloud/") and name.endswith(".pcd"):
                _, (normal, offset) = scene_cloud_ground(z.read(name))
                planes[Path(name).stem] = [*normal.tolist(), float(offset)]
    return planes


def _attach_scene_cloud(drive: dict[str, Any], root: Path, sid: str, diff: dict) -> None:
    """Gắn đường dẫn điểm LiDAR tô màu (dựng cảnh) cho từng khung, nếu bộ đề đã tính sẵn."""
    folder = root / "calib" / f"{sid}_cloud"
    try:
        index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
        rel = folder.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except (OSError, ValueError):
        return
    try:
        static = json.loads((folder / "static.json").read_text(encoding="utf-8"))
        if (folder / "static.bin").is_file() and not drive.get("localOnly"):
            drive["staticCloud"] = {"url": f"/files/{rel}/static.bin", "n": int(static["n"])}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    planes = {}
    if any(not meta.get("ground") for meta in index.values() if isinstance(meta, dict)):
        student = root / "student" / f"{sid}_student.zip"
        try:
            planes = _legacy_ground(student, student.stat().st_mtime_ns)
        except (OSError, ValueError, IndexError, zipfile.BadZipFile, ImportError):
            pass
    for f in drive.get("frames", []):
        meta = index.get(f.get("id"))
        if isinstance(meta, dict) and re.fullmatch(r"[A-Za-z0-9_.-]+", str(f.get("id"))):
            f["cloud"] = {"url": f"/files/{rel}/{f['id']}.bin", "n": int(meta["n"]), "origin": meta["origin"]}
            ground = meta.get("ground") or planes.get(f["id"])
            if ground and len(ground) == 4 and np.isfinite(ground).all():
                pair = diff["frames"].get(f["id"], {})
                f["boxY"] = {k: [round(float(np.dot(ground[:3], b[2:5]) + ground[3]), 3)
                                 for b in pair.get(k, [])] for k in ("ref", "cmp")}


def _assignments_for(client: CVATClient) -> list[dict[str, Any]]:
    base = _norm_base(client.public_url)
    owner = _owner(client)
    return [a for a in STATE.assignments()
            if a.get("base") == base and a.get("org", "") == client.org and a.get("owner") == owner]


def _history_for(client: CVATClient) -> list[dict[str, Any]]:
    owner = _owner(client)
    return [h for h in STATE.history() if h.get("owner") == owner]


def _claim_legacy(client: CVATClient) -> int:
    """Dữ liệu lưu từ bản chưa có 'owner' được gán cho tài khoản đầu tiên kết nối đúng CVAT + tổ chức đó."""
    base, owner = _norm_base(client.public_url), _owner(client)
    n = 0

    def claim(items: list[dict[str, Any]]) -> None:
        nonlocal n
        for a in items:
            if not a.get("owner") and a.get("base") == base and a.get("org", "") == client.org:
                a["owner"] = owner
                n += 1

    STATE.update_assignments(claim)
    STATE.claim_history(lambda h: not h.get("owner") and h.get("org", "") == client.org, owner)
    return n


def _friendly_cvat_error(exc: Exception) -> str:
    """Thêm gợi ý tiếng Việt cho các lỗi CVAT hay gặp (giới hạn gói, hết hạn token...)."""
    msg = str(exc)
    low = msg.lower()
    if "maximum number of tasks" in low or "reached the maximum" in low:
        return msg + " → Tổ chức đã chạm giới hạn số task của gói CVAT. Hãy xóa bớt task cũ (bài đã chấm xong, task thử) trên CVAT hoặc nâng cấp gói."
    if "http 401" in low or "invalid token" in low:
        return msg + " → Token / mật khẩu không đúng hoặc đã hết hạn."
    return msg


_ASSIGN_NAME = re.compile(r"^M43-(?P<pack>.+?)-(?P<scene>scene_\d+(?:_[A-Za-z]+)?)-(?P<user>.+)$")


def _adopt_from_cvat(client: CVATClient, tasks: list[dict[str, Any]]) -> int:
    """Khôi phục bản ghi giao bài từ CVAT: task tên M43-<bộ đề>-<scene>-<username> đang gán cho một người
    mà trạng thái cục bộ chưa có (mất file state, đổi máy...). Task đáp án (M43-ANSWER-...) bị bỏ qua."""
    base = _norm_base(client.public_url)
    known = {a["task_id"] for a in STATE.assignments() if a.get("base") == base and a.get("org", "") == client.org}
    owner = _owner(client)
    found: list[dict[str, Any]] = []
    for t in tasks:
        if t["id"] in known or t["name"].startswith(("M43-ANSWER-", "M43-QA-")) or not t.get("assignee_id"):
            continue
        if t.get("owner") and str(t["owner"]).lower() != owner:   # task do giảng viên khác tạo: không nhận về lớp này
            continue
        m = _ASSIGN_NAME.match(t["name"])
        if not m or m.group("user").lower() != str(t.get("assignee", "")).lower():
            continue
        try:
            jobs = client.list_jobs(t["id"])
        except RuntimeError:
            jobs = []
        state, stage = _job_summary(jobs)
        found.append({"id": uuid.uuid4().hex[:8], "base": base, "org": client.org, "owner": owner, "pack_id": m.group("pack"),
                      "scene_id": m.group("scene"), "username": t["assignee"], "user_id": t["assignee_id"],
                      "task_id": t["id"], "task_name": t["name"], "url": t["url"], "job_ids": [j["id"] for j in jobs],
                      "job_state": state, "job_stage": stage, "state": "assigned", "assigned_at": _now(),
                      "recovered": True, "last_grade": None})
    if found:
        STATE.update_assignments(lambda items: items.extend(found))
    return len(found)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _job_summary(jobs: list[dict[str, Any]]) -> tuple[str, str]:
    """Gộp trạng thái nhiều job thành (state, stage): có job chưa xong thì lấy trạng thái 'sớm nhất'."""
    if not jobs:
        return "", ""
    order = {"new": 0, "in progress": 1, "rejected": 2, "completed": 3}
    j = min(jobs, key=lambda x: order.get(x.get("state", ""), 0))
    return j.get("state", ""), j.get("stage", "")


def _create_loaded_task(client: Any, name: str, labels: list, stu_zip: Path,
                        assignee: int | None = None) -> tuple[int, dict[str, Any]]:
    """Tạo task CVAT và tải gói dữ liệu lên. Tải lỗi thì xoá task vừa tạo (không để lại task rỗng trên CVAT,
    vì task rỗng trùng tên sẽ làm lần giao sau tưởng là đã giao) rồi báo lỗi."""
    tid = int(client.create_task(name, labels, assignee=assignee)["id"]) if assignee is not None \
        else int(client.create_task(name, labels)["id"])
    try:
        return tid, client.upload_student_zip(tid, stu_zip)
    except Exception as exc:
        try:
            client.delete_task(tid)
            note = f" Đã xoá task #{tid} vừa tạo."
        except Exception:
            note = f" Chưa xoá được task #{tid} vừa tạo, hãy xoá tay trên CVAT."
        raise RuntimeError(_friendly_cvat_error(exc) + note) from exc


LABEL_ASSIGN_MAX = 50


def _label_prefix(pack_id: str, scene_id: str) -> str:
    return f"M43-QA-{pack_id}-{scene_id}-"


def _cvat_label_tasks(client: Any, pack_id: str, scene_id: str) -> dict[str, Any]:
    """Ai đã có task gán nhãn của cảnh này trên CVAT (theo tên task), để giảng viên thấy trước khi giao."""
    if not client.org:
        return {"ok": True, "tasks": []}
    prefix = _label_prefix(pack_id, scene_id)
    tasks = [{"username": t["name"][len(prefix):], "task_id": int(t["id"]), "size": t["size"], "url": t["url"]}
             for t in client.find_tasks_by_prefix(prefix)]
    return {"ok": True, "tasks": [t for t in tasks if t["username"]]}


def _cvat_assign_label(client: Any, body: dict[str, Any], labels: list, pack_id: str, scene_id: str,
                       stu_zip: Path) -> dict[str, Any]:
    """Giao nhiệm vụ gán nhãn (tạo đáp án đồng thuận) cho một hoặc nhiều thành viên của tổ chức CVAT.
    Mỗi người một task riêng, không vào bảng điểm học viên. Người đã có task của cảnh này thì bỏ qua (không lỗi),
    một người lỗi không làm dừng những người còn lại."""
    raw = body.get("user_ids")
    if raw is None and body.get("user_id") is not None:
        raw = [body.get("user_id")]
    if not isinstance(raw, list) or not raw or not all(type(u) is int for u in raw):
        raise ValueError("Chọn ít nhất một người gán nhãn.")
    uids = list(dict.fromkeys(raw))
    if len(uids) > LABEL_ASSIGN_MAX:
        raise ValueError(f"Tối đa {LABEL_ASSIGN_MAX} người mỗi lần giao.")
    if not stu_zip.is_file() or not client.org:
        raise ValueError("Chọn cảnh có gói LiDAR và kết nối tổ chức CVAT.")
    members = {m.get("user_id"): m for m in client.list_members()}
    results = []
    for uid in uids:
        member = members.get(uid)
        if not member:
            results.append({"user_id": uid, "status": "error", "error": "Không thuộc tổ chức này."})
            continue
        name = _label_prefix(pack_id, scene_id) + member["username"]
        row = {"user_id": uid, "username": member["username"]}
        try:
            found = client.find_tasks_by_name(name)
            if found:
                old = found[0]
                if old.get("size", 1) > 0:
                    results.append({**row, "status": "skipped", "task_id": int(old["id"])})
                else:  # task cùng tên nhưng chưa có dữ liệu: lần trước tải hỏng hoặc CVAT còn đang xử lý
                    results.append({**row, "status": "error", "task_id": int(old["id"]),
                                    "error": f"Đã có task #{old['id']} nhưng task chưa có dữ liệu (lần giao trước tải lỗi "
                                             "hoặc CVAT còn đang xử lý). Kiểm tra trên CVAT; nếu hỏng thì xoá task rồi giao lại."})
                continue
            tid, up = _create_loaded_task(client, name, labels, stu_zip, assignee=uid)
            client.assign_task(tid, uid)
            results.append({**row, "status": "assigned", "task_id": tid, "url": up.get("url"),
                            "pending": bool(up.get("pending"))})
        except Exception as exc:  # một người lỗi không chặn những người còn lại
            results.append({**row, "status": "error", "error": _friendly_cvat_error(exc)})
    done = [r for r in results if r["status"] == "assigned"]
    out: dict[str, Any] = {"ok": any(r["status"] != "error" for r in results), "results": results,
                           "assigned": len(done), "skipped": sum(r["status"] == "skipped" for r in results),
                           "errors": sum(r["status"] == "error" for r in results)}
    if len(uids) == 1:  # tương thích cách gọi cũ (một người)
        r = results[0]
        out.update({"task_id": r.get("task_id"), "url": r.get("url")})
        if r["status"] == "error":
            out["error"] = r["error"]
    return out


def _cvat_assign_batch(client: CVATClient, body: dict[str, Any], labels: list[dict[str, Any]],
                       pack_id: str, scene_id: str, stu_zip: Path) -> dict[str, Any]:
    version = REVIEWS.version(pack_id, scene_id, _pack_root(pack_id)) if _own(_pack_root(pack_id)) else None
    if _own(_pack_root(pack_id)) and not version:
        raise ValueError("Chỉ giao bài đào tạo sau khi phê duyệt đáp án.")
    if not stu_zip.exists():
        raise FileNotFoundError(f"Không thấy {stu_zip}.")
    students = body.get("students") or []
    if not students:
        raise ValueError("Hãy chọn ít nhất 1 học viên để giao bài.")
    base = _norm_base(client.public_url)
    results: list[dict[str, Any]] = []
    for st in students:
        uname = str(st.get("username", "")).strip()
        uid = st.get("user_id")
        res: dict[str, Any] = {"username": uname, "ok": False}
        try:
            if not uname:
                raise ValueError("Thiếu username.")
            if uid in (None, ""):
                found = client.find_user(uname)
                if not found:
                    if not client.org:
                        raise ValueError(f"Không thấy '{uname}': ở tài khoản cá nhân, CVAT chỉ cho giao bài cho chính bạn. "
                                         "Hãy tạo Organization trên CVAT, mời học viên vào, rồi nhập tên tổ chức ở bước Kết nối.")
                    raise ValueError(f"Không thấy '{uname}' trong tổ chức '{client.org}'. Mời tài khoản này vào tổ chức trên CVAT trước.")
                uid = found["user_id"]
            uid = int(uid)
            dup = next((a for a in STATE.assignments() if a.get("base") == base and a.get("org", "") == client.org
                        and a.get("pack_id") == pack_id and a.get("scene_id") == scene_id
                        and a.get("user_id") == uid and a.get("state") in ("assigned", "closed")), None)
            if dup:
                res.update({"skipped": True, "error": f"Đã giao rồi (task #{dup['task_id']}).", "task_id": dup["task_id"]})
                results.append(res)
                continue
            tname = f"M43-{pack_id}-{scene_id}-{uname}"
            tid, up = _create_loaded_task(client, tname, labels, stu_zip, assignee=uid)
            res["task_id"] = tid
            if up.get("pending"):
                res["note"] = "CVAT còn đang xử lý dữ liệu, mở task sau ít phút."
            info = client.assign_task(tid, uid)   # đảm bảo task + job đều gán đúng người, đọc lại để xác nhận
            state, stage = _job_summary(info["jobs"])
            rec = {"id": uuid.uuid4().hex[:8], "base": base, "org": client.org, "owner": _owner(client), "pack_id": pack_id, "scene_id": scene_id,
                   "username": uname, "user_id": uid, "task_id": tid, "task_name": tname, "url": up["url"],
                   "job_ids": [j["id"] for j in info["jobs"]], "job_state": state, "job_stage": stage,
                   "state": "assigned", "assigned_at": _now(), "last_grade": None, "answer_version": version}
            STATE.update_assignments(lambda items, r=rec: items.append(r))
            res.update({"ok": True, "assignment": rec})
        except Exception as exc:  # từng học viên lỗi riêng, không dừng cả lô
            res["error"] = _friendly_cvat_error(exc)
        results.append(res)
    n_ok = sum(1 for r in results if r["ok"])
    return {"ok": True, "created": n_ok, "results": results, "assignments": _assignments_for(client)}


def _cvat_refresh(client: CVATClient, body: dict[str, Any]) -> dict[str, Any]:
    ids = set(body.get("assignment_ids") or [])
    mine = [a for a in _assignments_for(client) if not ids or a["id"] in ids]
    updates: dict[str, dict[str, Any]] = {}
    try:
        all_jobs = client.list_all_jobs()   # 1 request cho cả lớp, đủ nhẹ để tự động gọi mỗi ~30 giây
    except RuntimeError as exc:
        return {"ok": False, "error": _friendly_cvat_error(exc)}
    for a in mine:
        jobs = all_jobs.get(a["task_id"])
        try:
            if jobs is None:
                client.get_task(a["task_id"])   # không có job nào: kiểm tra task còn tồn tại không (404 = đã bị xóa)
                jobs = []
            state, stage = _job_summary(jobs)
            updates[a["id"]] = {"job_state": state, "job_stage": stage, "job_ids": [j["id"] for j in jobs],
                                "cvat_updated": max((j.get("updated") or "" for j in jobs), default=None) or None,
                                "missing": False, "refreshed_at": _now()}
        except RuntimeError as exc:
            if "HTTP 404" in str(exc):
                updates[a["id"]] = {"missing": True, "refreshed_at": _now()}
            else:
                updates[a["id"]] = {"refresh_error": str(exc)[:200]}

    def apply(items: list[dict[str, Any]]) -> None:
        for it in items:
            if it["id"] in updates:
                it.pop("refresh_error", None)
                it.update(updates[it["id"]])

    STATE.update_assignments(apply)
    return {"ok": True, "assignments": _assignments_for(client)}


def _cvat_finish(client: CVATClient, body: dict[str, Any]) -> dict[str, Any]:
    action = str(body.get("action", "close"))
    if action not in ("close", "revoke"):
        raise ValueError("action phải là 'close' (chốt bài) hoặc 'revoke' (thu hồi quyền).")
    ids = set(body.get("assignment_ids") or [])
    if not ids:
        raise ValueError("Hãy chọn ít nhất 1 bài.")
    mine = [a for a in _assignments_for(client) if a["id"] in ids]
    out: list[dict[str, Any]] = []
    upd: dict[str, dict[str, Any]] = {}
    for a in mine:
        try:
            if action == "close":
                jobs = client.finish_task(a["task_id"])
                state, stage = _job_summary(jobs)
                upd[a["id"]] = {"state": "closed", "job_state": state, "job_stage": stage, "closed_at": _now()}
            else:
                client.assign_task(a["task_id"], None)
                upd[a["id"]] = {"state": "revoked", "revoked_at": _now()}
            out.append({"id": a["id"], "username": a["username"], "ok": True})
        except Exception as exc:
            out.append({"id": a["id"], "username": a["username"], "ok": False, "error": str(exc)})

    def apply(items: list[dict[str, Any]]) -> None:
        for it in items:
            if it["id"] in upd:
                it.update(upd[it["id"]])

    STATE.update_assignments(apply)
    return {"ok": True, "action": action, "results": out, "assignments": _assignments_for(client)}


def _cvat_delete(client: CVATClient, body: dict[str, Any]) -> dict[str, Any]:
    """Xóa task trên CVAT để giải phóng giới hạn gói. Chỉ xóa: (1) bài đã giao đã được chấm (hoặc force=true),
    (2) task đáp án M43-ANSWER-*. Không bao giờ xóa task khác. Lịch sử chấm và Visual Diff vẫn giữ."""
    force = bool(body.get("force"))
    ids = set(body.get("assignment_ids") or [])
    ans_ids = [int(x) for x in (body.get("answer_task_ids") or [])]
    if not ids and not ans_ids:
        raise ValueError("Hãy chọn ít nhất 1 bài hoặc 1 task đáp án để xóa.")
    results: list[dict[str, Any]] = []
    removed: set[str] = set()
    for a in [x for x in _assignments_for(client) if x["id"] in ids]:
        label = f"{a['username']} (task #{a['task_id']})"
        if not a.get("last_grade") and not force:
            results.append({"label": label, "ok": False, "error": "Chưa chấm — không xóa để tránh mất bài của học viên."})
            continue
        try:
            existed = client.delete_task(a["task_id"])
            removed.add(a["id"])
            results.append({"label": label, "ok": True, "note": "" if existed else "task đã không còn trên CVAT"})
        except Exception as exc:
            results.append({"label": label, "ok": False, "error": _friendly_cvat_error(exc)})
    for tid in ans_ids:
        try:
            task = client.get_task(tid)
            name = str(task.get("name", ""))
            if not name.startswith("M43-ANSWER-"):
                results.append({"label": f"task #{tid}", "ok": False, "error": "Không phải task đáp án M43-ANSWER-*, từ chối xóa."})
                continue
            client.delete_task(tid)
            results.append({"label": name, "ok": True, "note": ""})
        except Exception as exc:
            results.append({"label": f"task #{tid}", "ok": False, "error": _friendly_cvat_error(exc)})
    if removed:
        STATE.update_assignments(lambda items: [i for i in items if i["id"] not in removed])
    return {"ok": True, "results": results, "assignments": _assignments_for(client), "tasks": client.list_tasks(100)}


def _cvat_grade_assignments(client: CVATClient, body: dict[str, Any], pack_id: str, scene_id: str, tea_zip: Path) -> dict[str, Any]:
    ids = set(body.get("assignment_ids") or [])
    mine = [a for a in _assignments_for(client)
            if a["pack_id"] == pack_id and a["scene_id"] == scene_id and (a["id"] in ids if ids else True)]
    if not mine:
        raise ValueError("Chưa có bài nào được giao cho bộ đề / scene này.")
    if _own(_pack_root(pack_id)):
        versions = {a.get("answer_version") for a in mine}
        if len(versions) > 1:
            raise ValueError("Các bài dùng phiên bản đáp án khác nhau. Hãy chấm từng nhóm cùng phiên bản.")
        version = versions.pop()
        if version:
            pinned = _answer(pack_id, scene_id, version)
            if not pinned:
                raise ValueError("Phiên bản đáp án khi giao bài không còn hợp lệ.")
            tea_zip = pinned
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = GRADING_OUT / f"class_{run_id}"
    run_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    stu_items: list[tuple[str, Path]] = []
    for a in mine:
        row: dict[str, Any] = {"assignment_id": a["id"], "student": a["username"], "task_id": a["task_id"], "ok": False}
        try:
            sdir = run_dir / f"{a['username']}_t{a['task_id']}"
            exported = client.export_task_annotations(a["task_id"], sdir / "export.zip")
            res = _run_py(["converter/grade_student.py", "--student", str(exported), "--teacher", str(tea_zip), "--out-dir", str(sdir)])
            rep_json = sdir / "grading_report.json"
            rep_md = sdir / "grading_report.md"
            if not res["ok"] or not rep_json.exists():
                raise RuntimeError((res.get("stderr") or res.get("stdout") or "chấm thất bại")[-300:])
            rj = json.loads(rep_json.read_text(encoding="utf-8"))
            diff_frames = build_student_vs_teacher_diff(exported, tea_zip, report=rj)
            did = _store_visual_diff(pack_id, scene_id, f"Visual Diff · {a['username']} vs Teacher", "Teacher GT", a["username"], diff_frames, report=rj, client=client)
            row.update({"ok": True, "score": rj.get("score_100"), "f1": rj.get("f1"), "iou3d": rj.get("mean_iou_3d"),
                        "yaw_mean": (rj.get("yaw_err_deg") or {}).get("mean"), "tp": rj.get("tp"), "fp": rj.get("fp"), "fn": rj.get("fn"),
                        "coverage": rj.get("coverage_factor"), "diff_id": did,
                        "md_url": f"/files/{rep_md.relative_to(REPO_ROOT).as_posix()}",
                        "json_url": f"/files/{rep_json.relative_to(REPO_ROOT).as_posix()}"})
            stu_items.append((a["username"], exported))
        except Exception as exc:
            row["error"] = str(exc)[:300]
        rows.append(row)

    batch: dict[str, Any] | None = None
    if stu_items:
        try:
            batch = run_batch_grading(stu_items, tea_zip, run_dir)
            _finish_detail(batch)
            batch["csv_url"] = f"/files/{Path(batch['csv_path']).relative_to(REPO_ROOT).as_posix()}"
        except Exception as exc:  # bảng xếp hạng lỗi thì vẫn giữ điểm từng bài
            batch = {"error": str(exc)[:300]}

    scored = [r["score"] for r in rows if r.get("ok") and r.get("score") is not None]
    entry = {"id": run_id, "at": _now(), "pack_id": pack_id, "scene_id": scene_id, "org": client.org, "owner": _owner(client),
             "count": len(rows), "graded": len(scored), "avg_score": round(sum(scored) / len(scored), 2) if scored else None,
             "rows": rows, "batch": batch}
    STATE.add_history(entry)

    def apply(items: list[dict[str, Any]]) -> None:
        by = {r["assignment_id"]: r for r in rows if r.get("ok")}
        for it in items:
            r = by.get(it["id"])
            if r:
                it["last_grade"] = {"score": r["score"], "f1": r["f1"], "iou3d": r.get("iou3d"),
                                    "fn": r.get("fn"), "fp": r.get("fp"), "at": entry["at"], "run_id": run_id,
                                    "diff_id": r["diff_id"], "md_url": r["md_url"]}

    STATE.update_assignments(apply)
    return {"ok": True, "run": entry, "assignments": _assignments_for(client)}


class M43Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, obj: Any, status: int = 200) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, target: Path, default_ctype: str = "application/octet-stream") -> None:
        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        ctype, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif target.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif target.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        elif target.suffix == ".svg":
            ctype = "image/svg+xml"
        elif target.suffix == ".ico":
            ctype = "image/x-icon"
        elif target.suffix in (".md", ".csv", ".txt", ".json"):
            ctype = {".md": "text/plain", ".csv": "text/csv", ".txt": "text/plain", ".json": "application/json"}[target.suffix] + "; charset=utf-8"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype or default_ctype)
        self.send_header("X-Content-Type-Options", "nosniff")
        if target.suffix.lower() in (".jpg", ".jpeg", ".png"):
            # Ảnh camera không đổi trong một bộ đề: cho trình duyệt giữ lại để Hành trình 3D phát mượt.
            self.send_header("Cache-Control", "private, max-age=600")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _guard(self) -> bool:
        """Chặn Host lạ (DNS rebinding) và request chéo trang. Trả False nếu đã từ chối."""
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        # Extension chiếu hộp 3D (MV3) đọc thông số camera từ service worker, trình duyệt gắn Origin
        # chrome-extension://. Chỉ mở đúng một API chỉ-đọc, không chứa đáp án: GET /api/calibration.
        if (origin or "").lower().startswith("chrome-extension://") and self.command == "GET" \
                and urlparse(self.path).path == "/api/calibration":
            origin = None
        if not host_allowed(host, _ALLOWED_HOSTS, _ALLOW_ANY_HOST) or not origin_allowed(origin, host):
            self._discard_body()
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden host or origin")
            return False
        if urlparse(self.path).path == "/login" or access_cookie_ok(self.headers.get("Cookie"), _ACCESS_KEY):
            return True
        if self.command == "GET" and urlparse(self.path).path in ("/", "/index.html"):
            self.send_response(HTTPStatus.SEE_OTHER)
            self.send_header("Location", "/login")
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            self._discard_body()
            self._send_json({"ok": False, "error": "Cần mã truy cập giảng viên."}, 401)
        return False

    def _discard_body(self, limit: int = 1 << 20) -> None:
        """Đọc bỏ phần thân của request bị từ chối trước khi trả lời. Nếu đóng kết nối khi client còn đang gửi,
        Windows cắt bằng RST và client không đọc được mã 403/401 (lỗi 10053). Thân quá lớn thì không đọc, đóng luôn."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if 0 < n <= limit:
            self.rfile.read(n)
        elif n > limit:
            self.close_connection = True

    def _handle_login(self) -> None:
        """Trang nhập mã truy cập. Mã đúng thì lưu cookie HttpOnly, không bao giờ đặt mã lên URL."""
        error = ""
        if self.command == "POST":
            length = min(int(self.headers.get("Content-Length", "0") or 0), 4096)
            key = parse_qs(self.rfile.read(length).decode("utf-8", "replace")).get("key", [""])[0].strip()
            if _ACCESS_KEY and hmac.compare_digest(key.encode(), _ACCESS_KEY.encode()):
                self.send_response(HTTPStatus.SEE_OTHER)
                self.send_header("Set-Cookie", f"{ACCESS_COOKIE}={_ACCESS_KEY}; HttpOnly; SameSite=Strict; Path=/")
                self.send_header("Location", "/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            error = "<p style='color:#b91c1c'>Mã truy cập không đúng.</p>"
        if not _ACCESS_KEY:
            self.send_response(HTTPStatus.SEE_OTHER)
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        page = ("<!DOCTYPE html><html lang='vi'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
                "<title>BoxCoach3D · Đăng nhập</title></head><body style='font-family:system-ui;max-width:360px;margin:15vh auto'>"
                "<h2>BoxCoach3D</h2><p>Nhập mã truy cập giảng viên.</p>" + error +
                "<form method='post' action='/login'><input name='key' type='password' autofocus required "
                "style='width:100%;padding:8px;box-sizing:border-box'><button style='margin-top:10px;padding:8px 16px'>Vào Studio</button>"
                "</form></body></html>").encode("utf-8")
        self.send_response(HTTPStatus.UNAUTHORIZED if error else HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def do_GET(self) -> None:
        if not self._guard():
            return
        parsed = urlparse(self.path)
        if parsed.path == "/login":
            self._handle_login()
            return
        if parsed.path in ("/", "/index.html"):
            self._send_file(UI_DIR / "index.html", "text/html; charset=utf-8")
            return
        if parsed.path == "/favicon.ico":
            self._send_file(UI_DIR / "favicon.ico")
            return
        if parsed.path.startswith("/ui/"):
            rel = parsed.path[len("/ui/"):]
            target = (UI_DIR / rel).resolve()
            if not target.is_relative_to(UI_DIR.resolve()):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self._send_file(target)
            return
        if parsed.path == "/api/status":
            self._send_json(_status_payload())
            return
        if parsed.path == "/api/review/answer":
            qs = parse_qs(parsed.query)
            pack, sid = qs.get("pack", [""])[0], qs.get("scene", [""])[0]
            answer = _answer(pack, sid)
            if not answer or not _own(_pack_root(pack)):
                self.send_error(404)
            else:
                self._send_file(answer, "application/zip")
            return
        if parsed.path == "/api/scene":
            qs = parse_qs(parsed.query)
            self._send_json(_load_scene_gt(qs.get("pack", ["default"])[0], qs.get("id", ["scene_01_easy"])[0]))
            return
        if parsed.path == "/api/calibration":
            qs = parse_qs(parsed.query)
            self._send_json(_load_scene_calibration(qs.get("scene", ["scene-0103"])[0]))
            return
        if parsed.path == "/api/drive/env":
            qs = parse_qs(parsed.query)
            out = _drive_env_payload(qs.get("pack", [""])[0], qs.get("scene", [""])[0], qs.get("did", [""])[0])
            self._send_json(out, 200 if out.get("ok") else 400)
            return
        if parsed.path == "/api/drive/cloud":
            qs = parse_qs(parsed.query)
            res = _drive_cloud_payload(qs.get("pack", [""])[0], qs.get("scene", [""])[0], qs.get("frame", [""])[0])
            if res is None:
                self.send_error(HTTPStatus.NOT_FOUND, "Cloud not found")
                return
            blob, n_pts, orig = res
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(blob)))
            self.send_header("X-Cloud-Points", str(n_pts))
            self.send_header("X-Cloud-Origin", f"{orig[0]},{orig[1]}")
            self.send_header("Cache-Control", "private, max-age=3600")
            self.end_headers()
            self.wfile.write(blob)
            return
        if parsed.path == "/api/consensus/cards":
            try:
                self._send_json(_consensus_cards(parse_qs(parsed.query).get("review", [""])[0]))
            except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as exc:
                self._send_json({"ok": False, "error": str(exc) or "Không dựng được thẻ."}, 400)
            return
        if parsed.path == "/api/diff":
            qs = parse_qs(parsed.query)
            did = qs.get("id", [""])[0]
            if did not in _DIFF_STORE:
                saved = STATE.load_diff(did)
                if saved:
                    _DIFF_STORE[did] = saved
            if did in _DIFF_STORE:
                self._send_json({"ok": True, **{k: v for k, v in _DIFF_STORE[did].items() if k != "_drive_scope"}})
            else:
                self._send_json({"ok": False, "error": "Không tìm thấy dữ liệu Visual Diff."}, 404)
            return
        if parsed.path == "/api/state":
            # Bài đã giao / điểm gắn với tài khoản CVAT của giảng viên: chỉ trả sau khi kết nối CVAT (/api/cvat/connect).
            self._send_json({"ok": True, "assignments": [], "history": [], "need_connect": True})
            return
        if parsed.path == "/report":
            # Báo cáo chấm bài (.md) dựng thành trang HTML đọc được; chỉ cho phép file .md trong data_pack
            rel = parse_qs(parsed.query).get("file", [""])[0]
            target = resolve_public_file(rel, REPO_ROOT, decode=False)
            if target is None or target.suffix != ".md" or (DATA_PACK.resolve() not in target.parents):
                self.send_error(HTTPStatus.NOT_FOUND, "Report not found")
                return
            page = render_report_page(target.read_text(encoding="utf-8", errors="replace"), target.parent.name, "/files/" + rel)
            data = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if parsed.path.startswith("/files/"):
            rel = parsed.path[len("/files/"):]
            target = resolve_public_file(rel, REPO_ROOT)   # chỉ data_pack/, ảnh hướng dẫn, ảnh QC; không có file ẩn / mã nguồn / secrets
            if target is None:
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            self._send_file(target)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        if not self._guard():
            return
        parsed = urlparse(self.path)
        if parsed.path == "/login":
            self._handle_login()
            return
        if parsed.path == "/api/grade":
            self._handle_grade_upload()
            return
        if parsed.path == "/api/batch_grade":
            self._handle_batch_grade_upload()
            return
        if parsed.path == "/api/consensus_qa":
            self._handle_consensus_upload()
            return
        if parsed.path == "/api/consensus_gt":
            self._handle_consensus_gt()
            return

        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}

        if parsed.path == "/api/review/decision":
            try:
                if not isinstance(body, dict):
                    raise ValueError("Yêu cầu không hợp lệ.")
                record = REVIEWS.get(body.get("id"))
                extra = _review_extra(record, body.get("action"), body.get("audit")) \
                    if body.get("action") in ("approve", "return") and record.get("status") == "pending" else None
                row = REVIEWS.decide(record["id"], body.get("action"), body.get("note", ""),
                                     _pack_root(record["pack_id"]), extra=extra)
                _SCENE_GT_CACHE.pop((row["pack_id"], row["scene_id"]), None)
                self._send_json({"ok": True, "status": row["status"], "version": row["version"]})
            except (ValueError, TypeError, KeyError, OSError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return
        if parsed.path in ("/api/consensus/card_edit", "/api/consensus/apply_edits"):
            try:
                if not isinstance(body, dict):
                    raise ValueError("Yêu cầu không hợp lệ.")
                rid = body.get("review")
                REVIEWS.get(rid)
                if parsed.path.endswith("apply_edits"):
                    self._send_json(_apply_card_edits(rid))
                    return
                key = body.get("key")
                card = _card_of(rid, key)
                if body.get("undo"):
                    data = EDITS.undo(rid, key)
                elif body.get("clear"):
                    data = EDITS.set(rid, key, None)
                else:
                    data = EDITS.set(rid, key, clean_edit(body.get("edit") or {}, card))
                self._send_json({"ok": True, "edits": data["edits"]})
            except (ValueError, TypeError, KeyError, OSError, zipfile.BadZipFile) as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return
        if parsed.path == "/api/consensus/card_fit":
            try:
                if not isinstance(body, dict):
                    raise ValueError("Yêu cầu không hợp lệ.")
                REVIEWS.get(body.get("review"))
                self._send_json(_card_fit(body.get("review"), body.get("key"), body.get("box")))
            except (ValueError, TypeError, KeyError, OSError, zipfile.BadZipFile) as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return
        if parsed.path == "/api/consensus/card_batch":
            try:
                if not isinstance(body, dict):
                    raise ValueError("Yêu cầu không hợp lệ.")
                rid = body.get("review")
                REVIEWS.get(rid)
                if isinstance(body.get("edits"), list):
                    # "Lấy hộp của người X" cho cả nhóm: kiểm từng chỗ sửa như khi sửa từng thẻ, chỗ nào không hợp lệ thì bỏ qua
                    items, skipped = {}, 0
                    for row in body["edits"][:5000]:
                        try:
                            key = row["key"]
                            items[key] = clean_edit(row.get("edit") or {}, _card_of(rid, key))
                        except (ValueError, TypeError, KeyError):
                            skipped += 1
                    if not items:
                        raise ValueError("Không có vật nào sửa được theo cách này.")
                    data = EDITS.set_many(rid, items)
                    self._send_json({"ok": True, "edits": data["edits"], "done": len(items), "skipped": skipped})
                else:
                    keys = body.get("keys")
                    if not isinstance(keys, list):
                        raise ValueError("Chưa chọn vật nào.")
                    for key in keys:
                        _card_of(rid, key)
                    data = CARDS.set_many(rid, keys, body.get("status"), body.get("note", ""))
                    self._send_json({"ok": True, "decisions": data, "done": len(keys)})
            except (ValueError, TypeError, KeyError, OSError, zipfile.BadZipFile) as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return
        if parsed.path == "/api/consensus/card_decision":
            try:
                if not isinstance(body, dict):
                    raise ValueError("Yêu cầu không hợp lệ.")
                REVIEWS.get(body.get("review"))  # chỉ bản đồng thuận đã lưu
                data = CARDS.set(body.get("review"), body.get("key"), body.get("status"), body.get("note", ""))
                self._send_json({"ok": True, "decisions": data})
            except (ValueError, TypeError, KeyError, OSError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return
        if parsed.path == "/api/demo_batch":
            self._handle_demo_batch(body if isinstance(body, dict) else {})
            return
        if parsed.path == "/api/drive":
            try:
                if not isinstance(body, dict):
                    raise ValueError("Invalid request")
                if "id" in body:
                    self._send_json(_drive_payload(body["id"]))
                else:
                    self._send_json(_render_drive(body.get("pack_id"), body.get("scene_id")))
            except (ValueError, KeyError, OSError, IndexError, TypeError):
                self._send_json({"ok": False, "error": "Không đọc được dữ liệu hành trình của bài này."})
            return
        if parsed.path in ("/api/nuscenes/scan", "/api/dataset/scan"):
            self._handle_dataset_scan(body)
            return
        if parsed.path == "/api/build_pack_set":
            self._handle_build_pack_set(body)
            return
        if parsed.path == "/api/selftest":
            self._send_json(_run_py(["converter/build_pack.py", "--check-config", "--test-packaging"]))
            return
        if parsed.path == "/api/run_grade_tests":
            # Có file export CVAT thật thì chạy đủ 27 test; ghi kết quả ra ngoài file đã commit
            args = ["qa/t32_grade_student/test_grade_student.py", "--packs", "data_pack/teacher",
                    "--out", "data_pack/grading_runs/studio_test_results.json",
                    "--example-dir", "data_pack/grading_runs/studio_test_example"]
            real_export = DATA_PACK / "t32_cvat_export" / "m43_t32_cvat_export_task42.zip"
            if real_export.is_file():
                args += ["--cvat-export", str(real_export)]
            self._send_json(_run_py(args))
            return
        if parsed.path.startswith("/api/cvat/"):
            self._handle_cvat_api(parsed.path, body)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Unknown API endpoint")

    def _handle_dataset_scan(self, body: dict[str, Any]) -> None:
        adapter = str(body.get("adapter", "nuscenes")).strip().lower()
        raw_path = str(body.get("dataroot", "./data/nuScenes-mini")).strip()
        dr = Path(raw_path)
        if not dr.is_absolute():
            dr = (REPO_ROOT / dr).resolve()
        if adapter == "nuscenes":
            self._send_json(_scan_nuscenes(str(dr), str(body.get("version", "v1.0-mini")).strip()))
        elif adapter == "kitti":
            self._send_json(scan_kitti(dr))
        elif adapter == "custom_pcd":
            self._send_json(scan_custom_pcd(dr))
        else:
            self._send_json({"ok": False, "error": f"Adapter không hợp lệ: {adapter}"})

    def _handle_build_pack_set(self, body: dict[str, Any]) -> None:
        adapter = str(body.get("adapter", "nuscenes")).strip().lower()
        pack_id = _safe_slug(str(body.get("pack_name", "")))
        pack_dir = PACKS_ROOT / pack_id
        if pack_dir.exists():
            pack_id = f"{pack_id}_{datetime.now().strftime('%H%M%S')}"
            pack_dir = PACKS_ROOT / pack_id
        pack_dir.mkdir(parents=True, exist_ok=True)

        selected = body.get("selected_scenes") or []
        max_kf = max(1, int(body.get("max_keyframes", 40)))
        max_dist = float(body.get("max_distance_m", 60.0))

        if adapter in ("kitti", "custom_pcd"):
            (pack_dir / "SOURCE.txt").write_text("own\n", encoding="utf-8")
            dr = Path(str(body.get("dataroot", "./data/kitti")))
            if not dr.is_absolute():
                dr = (REPO_ROOT / dr).resolve()
            if adapter == "kitti":
                out = build_kitti_pack(dr, pack_dir, selected, max_kf, max_dist)
            else:
                out = build_custom_pcd_pack(dr, pack_dir, selected, max_kf)
            out["pack_id"] = pack_id
            out["returncode"] = 0 if out.get("ok") else 1
            out["stdout"] = json.dumps(out, ensure_ascii=False, indent=2)
            self._send_json(out)
            return

        # Default: nuScenes adapter via battle-tested converter/build_pack.py
        cfg = yaml.safe_load(BASE_CONFIG_PATH.read_text(encoding="utf-8"))
        cfg["paths"]["nuscenes_dataroot"] = str(body.get("dataroot", cfg["paths"]["nuscenes_dataroot"]))
        cfg["paths"]["nuscenes_version"] = str(body.get("version", cfg["paths"].get("nuscenes_version", "v1.0-mini")))
        rel_pack = pack_dir.relative_to(REPO_ROOT).as_posix()
        cfg["paths"]["output_root"] = f"./{rel_pack}"
        cfg["paths"]["student_dir"] = f"./{rel_pack}/student"
        cfg["paths"]["teacher_dir"] = f"./{rel_pack}/teacher"
        cfg["filtering"]["min_lidar_pts"] = max(1, int(body.get("min_lidar_pts", 5)))
        cfg["filtering"]["max_distance_m"] = max_dist

        if selected:
            cfg["scenes"] = [
                {
                    "id": s.replace("-", "_"),
                    "nuscenes_name": s,
                    "difficulty": "Custom",
                    "description": f"Selected from nuScenes ({s})",
                    "max_keyframes": max_kf,
                }
                for s in selected
            ]
        else:
            for sc in cfg["scenes"]:
                sc["max_keyframes"] = max_kf

        cfg_path = pack_dir / "config_used.yaml"
        cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")

        args = ["converter/build_pack.py", "--config", str(cfg_path)]
        if body.get("multi_cam"):
            args.append("--multi-cam")
        if not body.get("verify", True):
            args.append("--no-verify")

        res = _run_py(args)
        if res["ok"]:
            aud = _run_py(["converter/build_pack.py", "--config", str(cfg_path), "--audit-packs"])
            res["stdout"] = (res["stdout"] or "") + "\n" + (aud["stdout"] or "")
            res["stderr"] = (res["stderr"] or "") + "\n" + (aud["stderr"] or "")
        res["pack_id"] = pack_id
        self._send_json(res)

    def _handle_cvat_api(self, path: str, body: dict[str, Any]) -> None:
        try:
            client = CVATClient(
                base_url=str(body.get("base_url", "http://localhost:8080")),
                username=str(body.get("username", "")),
                password=str(body.get("password", "")),
                api_token=str(body.get("api_token", "")),
                timeout=20 if path == "/api/cvat/connect" else 120,
                org=str(body.get("org", "")),
            )
            client.login()
            if not _owner(client):
                raise RuntimeError("Không xác định được tài khoản CVAT đang đăng nhập (thiếu username).")

            if path == "/api/cvat/drive":
                self._send_json(_drive_payload(body.get("id"), client))
                return
            if path == "/api/cvat/connect":
                members: list[dict[str, Any]] = []
                warn = ""
                if client.org:
                    try:
                        members = client.list_members()
                    except RuntimeError as exc:
                        warn = f"Không đọc được thành viên của tổ chức '{client.org}': {exc}"
                tasks = client.list_tasks(100)
                recovered = 0
                try:
                    _claim_legacy(client)
                    recovered = _adopt_from_cvat(client, tasks)
                except Exception as exc:  # khôi phục lỗi không được làm hỏng việc kết nối
                    warn = (warn + " " if warn else "") + f"Không khôi phục được bài đã giao: {exc}"
                self._send_json({"ok": True, "base_url": client.public_url, "username": client.username, "org": client.org,
                                 "members": members, "warning": warn, "tasks": tasks, "recovered": recovered,
                                 "assignments": _assignments_for(client),
                                 "last_run": next(iter(_history_for(client)), None)})
                return

            labels = json.loads(LABELS_JSON.read_text(encoding="utf-8"))
            pack_id = str(body.get("pack_id", "default"))
            root = _pack_root(pack_id)
            scene_id = str(body.get("scene_id", "scene_01_easy"))
            if not all(re.fullmatch(r"[A-Za-z0-9_-]+", v) for v in (pack_id, scene_id)):
                raise ValueError("Bộ đề hoặc cảnh không hợp lệ.")
            stu_zip = root / "student" / f"{scene_id}_student.zip"
            tea_zip = _answer(pack_id, scene_id)
            if path == "/api/cvat/label_tasks":
                self._send_json(_cvat_label_tasks(client, pack_id, scene_id))
                return
            if path == "/api/cvat/assign_label":
                # Separate production task, never added to classroom assignments.
                self._send_json(_cvat_assign_label(client, body, labels, pack_id, scene_id, stu_zip))
                return
            if path in {"/api/cvat/assign_student", "/api/cvat/assign_batch", "/api/cvat/create_teacher",
                        "/api/cvat/grade_task", "/api/cvat/batch_grade", "/api/cvat/grade_assignments"} and not tea_zip:
                raise ValueError("Cảnh chưa có đáp án chính thức. Hãy hoàn tất phê duyệt trước.")

            if path == "/api/cvat/assign_student":
                if not stu_zip.exists():
                    raise FileNotFoundError(f"Không thấy {stu_zip}.")
                stu_name = str(body.get("student_name", "HocVien")).strip() or "HocVien"
                tname = f"M43-{pack_id}-{scene_id}-{stu_name}"
                tid, up = _create_loaded_task(client, tname, labels, stu_zip)
                self._send_json({"ok": True, "task_id": tid, "task_name": tname, "url": up["url"], "tasks": client.list_tasks()})
                return

            if path == "/api/cvat/create_qa_pair":
                if not stu_zip.exists():
                    raise FileNotFoundError(f"Không thấy {stu_zip}.")
                na = str(body.get("annotator_a", "NguoiA")).strip() or "NguoiA"
                nb = str(body.get("annotator_b", "NguoiB")).strip() or "NguoiB"
                created = []
                for who in (na, nb):
                    tname = f"M43-QA-{pack_id}-{scene_id}-{who}"
                    tid, up = _create_loaded_task(client, tname, labels, stu_zip)
                    created.append({"who": who, "task_id": tid, "task_name": tname, "url": up["url"]})
                self._send_json({"ok": True, "created": created, "tasks": client.list_tasks()})
                return

            if path == "/api/cvat/create_teacher":
                if not stu_zip.exists() or not tea_zip.exists():
                    raise FileNotFoundError(f"Không thấy đủ student/teacher ZIP trong {root}.")
                tname = f"M43-ANSWER-{pack_id}-{scene_id}"
                dup = next((t for t in client.list_tasks(100) if t["name"] == tname), None)
                if dup:
                    self._send_json({"ok": True, "existed": True, "task_id": dup["id"], "task_name": tname, "url": dup["url"],
                                     "tasks": client.list_tasks(100)})
                    return
                tid, up = _create_loaded_task(client, tname, labels, stu_zip)
                client.upload_teacher_annotations(tid, tea_zip, fmt="Datumaro 3D 1.0")
                self._send_json({"ok": True, "task_id": tid, "task_name": tname, "url": up["url"], "tasks": client.list_tasks(100)})
                return

            if path == "/api/cvat/grade_task":
                tid = int(body["task_id"])
                if not tea_zip.exists():
                    raise FileNotFoundError(f"Không thấy {tea_zip}.")
                GRADING_OUT.mkdir(parents=True, exist_ok=True)
                run_dir = Path(tempfile.mkdtemp(prefix=f"cvat_task_{tid}_", dir=str(GRADING_OUT)))
                exported_zip = client.export_task_annotations(tid, run_dir / f"cvat_task_{tid}_export.zip")
                res = _run_py(["converter/grade_student.py", "--student", str(exported_zip), "--teacher", str(tea_zip), "--out-dir", str(run_dir)])
                rep_md, rep_json = run_dir / "grading_report.md", run_dir / "grading_report.json"
                if rep_md.exists():
                    res["report_md"] = rep_md.read_text(encoding="utf-8")
                    res["md_url"] = f"/files/{rep_md.relative_to(REPO_ROOT).as_posix()}"
                if rep_json.exists():
                    res["report_json"] = json.loads(rep_json.read_text(encoding="utf-8"))
                    res["json_url"] = f"/files/{rep_json.relative_to(REPO_ROOT).as_posix()}"
                if res["ok"]:
                    diff_frames = build_student_vs_teacher_diff(exported_zip, tea_zip, report=res.get("report_json"))
                    res["diff_id"] = _store_visual_diff(pack_id, scene_id, f"Visual Diff · Task #{tid} vs Teacher", "Teacher GT", f"Task #{tid}", diff_frames, report=res.get("report_json"), client=client)
                self._send_json(res)
                return

            if path == "/api/cvat/batch_grade":
                tids = [int(x) for x in (body.get("task_ids") or [])]
                if not tids:
                    raise ValueError("Hãy chọn ít nhất 1 Task để chấm hàng loạt.")
                if not tea_zip.exists():
                    raise FileNotFoundError(f"Không thấy {tea_zip}.")
                GRADING_OUT.mkdir(parents=True, exist_ok=True)
                run_dir = Path(tempfile.mkdtemp(prefix="cvat_batch_", dir=str(GRADING_OUT)))
                stu_items: list[tuple[str, Path]] = []
                for tid in tids:
                    z = client.export_task_annotations(tid, run_dir / f"task_{tid}.zip")
                    stu_items.append((f"CVAT Task #{tid}", z))
                out = run_batch_grading(stu_items, tea_zip, run_dir)
                _attach_drive_ids(out, stu_items, tea_zip, pack_id, scene_id, client)
                _finish_detail(out)
                out["csv_url"] = f"/files/{Path(out['csv_path']).relative_to(REPO_ROOT).as_posix()}"
                self._send_json(out)
                return

            if path == "/api/cvat/assign_batch":
                self._send_json(_cvat_assign_batch(client, body, labels, pack_id, scene_id, stu_zip))
                return
            if path == "/api/cvat/refresh_assignments":
                self._send_json(_cvat_refresh(client, body))
                return
            if path == "/api/cvat/grade_assignments":
                if not tea_zip.exists():
                    raise FileNotFoundError(f"Không thấy {tea_zip}.")
                self._send_json(_cvat_grade_assignments(client, body, pack_id, scene_id, tea_zip))
                return
            if path == "/api/cvat/delete_tasks":
                self._send_json(_cvat_delete(client, body))
                return
            if path == "/api/cvat/finish_assignments":
                self._send_json(_cvat_finish(client, body))
                return

            self._send_json({"ok": False, "error": f"Unknown CVAT endpoint: {path}"}, 404)
        except Exception as exc:
            self._send_json({"ok": False, "error": _friendly_cvat_error(exc)}, 200)

    def _handle_grade_upload(self) -> None:
        ctype = self.headers.get("Content-Type", "")
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        fields, files = _parse_multipart(ctype, raw)
        stu_files = [f for f in files if f[0] == "student_file"]
        if not stu_files:
            self._send_json({"ok": False, "returncode": 1, "stderr": "Chưa chọn file bài làm học viên."}, 400)
            return
        _, file_name, file_bytes = stu_files[0]

        GRADING_OUT.mkdir(parents=True, exist_ok=True)
        run_dir = Path(tempfile.mkdtemp(prefix="run_", dir=str(GRADING_OUT)))
        stu_path = run_dir / file_name
        stu_path.write_bytes(file_bytes)
        pack_id = fields.get("pack_id", "default")
        root = _pack_root(pack_id)
        t_name = Path(fields.get("teacher_zip", "scene_01_easy_teacher.zip")).name
        scene_id = t_name.removesuffix("_teacher.zip")
        teacher_zip = _answer(pack_id, scene_id) if t_name.endswith("_teacher.zip") else None
        if not teacher_zip:
            msg = "Chỉ chấm bài với đáp án chính thức đã duyệt."
            self._send_json({"ok": False, "error": msg, "stderr": msg, "returncode": 1}, 400)
            return

        args = ["converter/grade_student.py", "--student", str(stu_path), "--teacher", str(teacher_zip), "--out-dir", str(run_dir)]
        if fields.get("only_annotated") == "1":
            args.append("--only-annotated-frames")
        res = _run_py(args)
        rep_md, rep_json = run_dir / "grading_report.md", run_dir / "grading_report.json"
        if rep_md.exists():
            res["report_md"] = rep_md.read_text(encoding="utf-8")
            res["md_url"] = f"/files/{rep_md.relative_to(REPO_ROOT).as_posix()}"
        if rep_json.exists():
            res["report_json"] = json.loads(rep_json.read_text(encoding="utf-8"))
            res["json_url"] = f"/files/{rep_json.relative_to(REPO_ROOT).as_posix()}"
        if res["ok"] and teacher_zip.exists():
            diff_frames = build_student_vs_teacher_diff(stu_path, teacher_zip, report=res.get("report_json"))
            res["diff_id"] = _store_visual_diff(pack_id, scene_id, f"Visual Diff · {file_name} vs Teacher", "Teacher GT", file_name, diff_frames, report=res.get("report_json"))
        self._send_json(res)

    def _handle_batch_grade_upload(self) -> None:
        ctype = self.headers.get("Content-Type", "")
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        fields, files = _parse_multipart(ctype, raw)
        stu_files = [f for f in files if f[0] == "student_files"]
        if not stu_files:
            self._send_json({"ok": False, "error": "Hãy chọn ít nhất 1 file bài làm học viên (.zip / .json)."}, 400)
            return
        pack_id = fields.get("pack_id", "default")
        root = _pack_root(pack_id)
        name = fields.get("teacher_zip", "scene_01_easy_teacher.zip")
        teacher_zip = _answer(pack_id, name.removesuffix("_teacher.zip")) if name.endswith("_teacher.zip") else None
        if not teacher_zip:
            self._send_json({"ok": False, "error": "Chỉ chấm bài với đáp án chính thức đã duyệt."}, 400)
            return

        self._send_json(_grade_batch([(Path(fname).name, fbytes) for _, fname, fbytes in stu_files],
                                     pack_id, teacher_zip, fields.get("only_annotated") == "1"))

    def _handle_demo_batch(self, body: dict[str, Any]) -> None:
        pack_id = str(body.get("pack_id") or "default")
        name = str(body.get("teacher_zip") or "scene_01_easy_teacher.zip")
        teacher_zip = _answer(pack_id, name.removesuffix("_teacher.zip")) if name.endswith("_teacher.zip") else None
        if not teacher_zip:
            self._send_json({"ok": False, "error": "Cảnh chưa có đáp án chính thức."}, 400)
            return
        samples = _demo_samples(teacher_zip.name.removesuffix("_teacher.zip"))
        if not samples:
            self._send_json({"ok": False, "error": f"Không có bài mẫu cho cảnh này trong {DEMO_DIR}."}, 404)
            return
        self._send_json(_grade_batch([(p.name, p.read_bytes()) for p in samples], pack_id, teacher_zip, False))

    def _handle_consensus_gt(self) -> None:
        ctype = self.headers.get("Content-Type", "")
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > 200 * 1024 * 1024:
            self._send_json({"ok": False, "error": "Tổng dung lượng bài nộp quá lớn."}, 413)
            return
        fields, files = _parse_multipart(ctype, self.rfile.read(length))
        pack_id = fields.get("pack_id", "default") or "default"
        scene_id = fields.get("scene_id", "")
        source = fields.get("source", "upload")
        if source not in ("sim", "demo", "upload") or not all(re.fullmatch(r"[A-Za-z0-9_-]+", v) for v in (pack_id, scene_id)):
            self._send_json({"ok": False, "error": "Nguồn, bộ đề hoặc cảnh không hợp lệ."}, 400)
            return
        if source == "sim":
            teacher = _answer(pack_id, scene_id)
            if not teacher:
                self._send_json({"ok": False, "error": "Cảnh này chưa có đáp án để sinh bài mô phỏng."}, 400)
                return
            items = [(name, json.dumps(data).encode("utf-8")) for name, data in simulate_annotators(load_datumaro(teacher))]
        elif source == "demo":
            own = _pack_root(pack_id) / "bai_mau" / Path(scene_id).name
            samples = (sorted(p for p in own.iterdir() if p.suffix.lower() in (".zip", ".json"))
                       if re.fullmatch(r"[A-Za-z0-9_-]+", scene_id) and own.is_dir() else _demo_samples(scene_id))
            if len(samples) < 2:
                self._send_json({"ok": False, "error": f"Không có đủ bài mẫu cho cảnh này trong {DEMO_DIR}."}, 404)
                return
            items = [(p.stem, p.read_bytes()) for p in samples]
        else:
            items = [(Path(fname).stem, data) for key, fname, data in files if key == "files"]
            if len(items) < 2:
                self._send_json({"ok": False, "error": "Hãy chọn ít nhất 2 bài vẽ (.zip / .json) của cùng một cảnh, nên từ 3 bài."}, 400)
                return
            if len(items) > 30:
                self._send_json({"ok": False, "error": "Tối đa 30 bài mỗi lần."}, 400)
                return
        gold = [data for key, _, data in files if key == "gold"]
        if gold:
            fields = dict(fields)
            fields["_gold_bytes"] = gold[0]
        try:
            self._send_json(_consensus_run(pack_id, scene_id, items, fields, source))
        except (ValueError, KeyError, OSError, IndexError, zipfile.BadZipFile) as exc:
            self._send_json({"ok": False, "error": f"Không gộp được đáp án: {str(exc)[:200]}"})

    def _handle_consensus_upload(self) -> None:
        ctype = self.headers.get("Content-Type", "")
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        fields, files = _parse_multipart(ctype, raw)
        fa = [f for f in files if f[0] == "file_a"]
        fb = [f for f in files if f[0] == "file_b"]
        if not fa or not fb:
            self._send_json({"ok": False, "error": "Cần chọn đủ cả 2 file: Người A và Người B (.zip / .json)."}, 400)
            return

        GRADING_OUT.mkdir(parents=True, exist_ok=True)
        run_dir = Path(tempfile.mkdtemp(prefix="consensus_", dir=str(GRADING_OUT)))
        pa = run_dir / f"A_{fa[0][1]}"
        pb = run_dir / f"B_{fb[0][1]}"
        pa.write_bytes(fa[0][2])
        pb.write_bytes(fb[0][2])

        iou_thr = float(fields.get("iou_agree", "0.70") or 0.70)
        yaw_thr = float(fields.get("yaw_agree", "15") or 15.0)
        res = run_consensus_qa(pa, pb, run_dir, iou_agree=iou_thr, yaw_agree_deg=yaw_thr)
        res["consensus_zip_url"] = f"/files/{Path(res['consensus_zip']).relative_to(REPO_ROOT).as_posix()}"
        res["consensus_json_url"] = f"/files/{Path(res['consensus_json']).relative_to(REPO_ROOT).as_posix()}"

        pack_id = fields.get("pack_id", "default")
        scene_id = fields.get("scene_id", "scene_01_easy")
        res["diff_id"] = _store_visual_diff(pack_id, scene_id, f"QA Chéo · {fa[0][1]} vs {fb[0][1]}", f"Người A ({fa[0][1]})", f"Người B ({fb[0][1]})", res.pop("diff_frames"))
        self._send_json(res)


def _consensus_context(pack_id: str, scene_id: str) -> SceneContext:
    """Điểm LiDAR (gói đề học viên) và tư thế xe của cảnh. Không đọc đáp án."""
    root = _pack_root(pack_id)
    stu = root / "student" / f"{scene_id}_student.zip"
    if not stu.exists():
        return SceneContext()
    get, order = points_from_student_zip(stu)
    cfg_p = root / "config_used.yaml"
    cfg = yaml.safe_load((cfg_p if cfg_p.exists() else BASE_CONFIG_PATH).read_text(encoding="utf-8"))
    try:
        nusc, tokens = (None, []) if _own(root) else _resolve_nusc_scene(cfg, scene_id)
        poses = poses_from_nusc(nusc, tokens, order)
    except (KeyError, LookupError, ValueError, TypeError, AttributeError, OSError):
        poses = None
    geo = _pack_geometry(root, scene_id) if not poses else None
    if geo and geo.get("continuous") and geo.get("frames") == order:
        times = geo.get("timestamps_s") or [float(i) for i in range(len(order))]
        poses = {fid: (np.asarray(T, float)[:3, :3], np.asarray(T, float)[:3, 3], float(ts))
                 for fid, T, ts in zip(order, geo["poses"], times)}
    return SceneContext(points=get, poses=poses, frames=order or None)


def _consensus_run(pack_id: str, scene_id: str, items: list[tuple[str, bytes]], params: dict[str, str],
                   source: str) -> dict[str, Any]:
    if not all(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_-]+", v) for v in (pack_id, scene_id)):
        return {"ok": False, "error": "Bộ đề hoặc cảnh không hợp lệ."}
    root = _pack_root(pack_id)
    if not (root / "student" / f"{scene_id}_student.zip").exists():
        return {"ok": False, "error": "Bộ đề chưa có gói đề học viên của cảnh này."}
    try:
        min_score = min(95.0, max(0.0, float(params.get("min_score") or 60)))
        max_sel = min(9, max(2, int(params.get("max_selected") or 5)))
    except ValueError:
        return {"ok": False, "error": "Tham số không hợp lệ."}
    GRADING_OUT.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="consensus_gt_", dir=str(GRADING_OUT)))
    paths: list[tuple[str, Path]] = []
    for i, (name, data) in enumerate(items, 1):
        suffix = ".zip" if data[:2] == b"PK" else ".json"
        p = run_dir / f"bai_{i:02d}{suffix}"
        p.write_bytes(data)
        paths.append((name, p))
    teacher = _answer(pack_id, scene_id)
    # Bộ chưa có đáp án vẫn có thể có nhãn tham chiếu riêng (kiem_chung/) chỉ để kiểm chứng sau khi gộp.
    reference = root / "kiem_chung" / f"{scene_id}_reference.zip"
    check = teacher or (reference if reference.exists() else None)
    demo = source in ("demo", "sim") or _demo_scene(root, scene_id)
    # Cảnh bẫy: giảng viên nộp đáp án đã biết của vài khung (gold). Bản DEMO lấy 4 khung cách đều từ nhãn tham chiếu
    # để minh hoạ, ghi rõ là DEMO; khi đó điểm kiểm chứng không còn hoàn toàn độc lập ở 4 khung này.
    gold_path, gold_frames, gold_src = None, None, None
    try:
        gold_min = min(100.0, max(0.0, float(params.get("gold_min") or 80)))
    except ValueError:
        return {"ok": False, "error": "Tham số không hợp lệ."}
    if params.get("_gold_bytes"):
        gp = run_dir / ("gold.zip" if params["_gold_bytes"][:2] == b"PK" else "gold.json")
        gp.write_bytes(params["_gold_bytes"])
        gold_path, gold_src = gp, "upload"
    elif params.get("gold") == "demo" and demo and check:
        ctx_frames = _consensus_context(pack_id, scene_id).frames or []
        if len(ctx_frames) >= 8:
            k = max(1, len(ctx_frames) // 4)
            gold_path, gold_frames, gold_src = check, ctx_frames[k // 2::k][:4], "demo"
    res = run_consensus_gt(paths, run_dir / "ket_qua", _consensus_context(pack_id, scene_id),
                           min_score=min_score, max_selected=max_sel, teacher_path=check,
                           gold_path=gold_path, gold_frames=gold_frames, gold_min=gold_min)
    if res.get("gold"):
        res["gold"]["source"] = gold_src
    out = public_summary(res)
    out["source"] = source
    out["demo"] = demo
    out["check_source"] = "teacher" if teacher else ("reference" if check else None)
    if not res.get("ok"):
        return out
    rel = lambda p: f"/files/{Path(p).relative_to(REPO_ROOT).as_posix()}"  # noqa: E731
    out["consensus_zip_url"] = rel(res["consensus_zip"])
    out["report_url"] = rel(run_dir / "ket_qua" / "consensus_report.json")
    out.pop("consensus_zip", None)
    out.pop("consensus_json", None)
    overview = consensus_overview_diff(res)
    for fid, row in overview.items():
        for values, rec in zip(row["conf"], res["_fused"].get(fid, [])):
            values.extend([rec.get("why") or "", rec.get("mean_iou")])
    out["overview_id"] = _store_visual_diff(pack_id, scene_id, "Đáp án đồng thuận · duyệt", "Đáp án đồng thuận",
                                            "Vật chỉ vài người vẽ", overview, kind="consensus", mode="overview", demo=demo)
    cons = Path(res["consensus_json"])
    cdata = load_datumaro(cons)
    if check and out.get("validation"):
        reference_data = load_datumaro(check)
        report = grade(reference_data, cdata, tracking="off")
        ref_diff = build_student_vs_teacher_diff(cdata, reference_data, report=report)
        if set(ref_diff) == set(overview):
            out["reference_id"] = _store_visual_diff(
                pack_id, scene_id, "Đối chiếu đáp án đồng thuận", "Nhãn tham chiếu", "Đáp án đồng thuận",
                ref_diff, report=report, kind="consensus", mode="reference", demo=demo)
    for row in out["ranking"]:
        sub = res["_subs"][row["name"]]
        try:
            report = grade(cdata, res["_norm"][row["name"]], tracking="off")
            row["vs_consensus"] = round(float(report["score_100"]), 1)
            diff = build_student_vs_teacher_diff(res["_norm"][row["name"]], cdata, report=report)
            row["diff_id"] = _store_visual_diff(pack_id, scene_id, f"{row['name']} vs đáp án đồng thuận",
                                                "Đáp án đồng thuận", row["name"], diff, report=report, kind="consensus",
                                                mode="compare", demo=demo)
            row["flags_id"] = _store_visual_diff(pack_id, scene_id, f"Soi lỗi không đáp án · {row['name']}",
                                                 row["name"], row["name"], submission_flags_diff(res, row["name"]),
                                                 kind="consensus", mode="flags", demo=demo)
        except (ValueError, KeyError, OSError, IndexError) as exc:
            row["drive_error"] = str(exc)[:200]
    last = next((r for r in REVIEWS.list() if r["pack_id"] == pack_id and r["scene_id"] == scene_id
                 and r.get("status") != "demo"), None)
    if last and last.get("status") == "returned":
        out["prev_review"] = last["id"]
    record = REVIEWS.register(pack_id, scene_id, source, demo, out, cons, Path(res["consensus_zip"]), root)
    out["review_id"] = record["id"]
    return out


def main() -> int:
    global _FULL_MODE, _ALLOW_ANY_HOST, _ACCESS_KEY
    parser = argparse.ArgumentParser(description="BoxCoach3D (M43) — Teacher 3D Teaching Pack & QA Tool")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--allowed-host", action="append", default=[], metavar="HOST",
                        help="Cho phép thêm tên host trong header Host (vd: m43.lop.local). Có thể lặp lại, hoặc đặt M43_ALLOWED_HOSTS=a,b")
    parser.add_argument("--allow-any-host", action="store_true", help="Tắt kiểm tra header Host (chỉ dùng sau reverse proxy đã có đăng nhập)")
    parser.add_argument("--full-mode", action="store_true", help="Enable extended experimental tabs (Student Portal, KITTI/Raw Adapters, Cross-QA Consensus, CVAT Online)")
    args = parser.parse_args()
    if args.full_mode:
        _FULL_MODE = True
    _ALLOWED_HOSTS.update(h.strip().lower() for h in args.allowed_host if h.strip())
    _ALLOW_ANY_HOST = bool(args.allow_any_host)
    if _ACCESS_KEY and not re.fullmatch(r"[A-Za-z0-9_-]{12,128}", _ACCESS_KEY):
        print("[BoxCoach3D] LOI: M43_ACCESS_KEY phai dai 12-128 ky tu, chi gom chu, so, '-' va '_'.", flush=True)
        return 2
    if (_ALLOWED_HOSTS or _ALLOW_ANY_HOST) and not _ACCESS_KEY:
        print("[BoxCoach3D] LOI: Studio dang duoc mo ra mang (--allowed-host / M43_ALLOWED_HOSTS / --allow-any-host) "
              "nhung chua dat M43_ACCESS_KEY. Khong co ma truy cap, ai co link cung xem duoc dap an 3D va tao/xoa task. "
              "Hay dat bien moi truong M43_ACCESS_KEY roi chay lai.", flush=True)
        return 2
    if args.host not in ("127.0.0.1", "localhost", "::1") and _ACCESS_KEY:
        print("[BoxCoach3D] Dang nghe tren mang (%s), DA BAT ma truy cap: nguoi mo link phai nhap M43_ACCESS_KEY." % args.host, flush=True)
    elif args.host not in ("127.0.0.1", "localhost", "::1"):
        print("[BoxCoach3D] CANH BAO: dang nghe tren mang (%s). Studio KHONG co dang nhap: ai truy cap duoc cong nay deu xem duoc bai, bao cao va tao/xoa task. Chi dung o mang tin cay." % args.host, flush=True)

    server = ThreadingHTTPServer((args.host, args.port), M43Handler)
    url = f"http://{args.host}:{args.port}"
    mode_lbl = "FULL MODE (All Extensions)" if _FULL_MODE else "CORE MODE (Teacher Scope)"
    print(f"[BoxCoach3D] Running at {url} [{mode_lbl}] (Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[BoxCoach3D] Stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
