#!/usr/bin/env python3
"""M43 Studio — Real local web application for M43 3D Teaching Pack.

Features:
  1. 1-Click CVAT Local integration (Assign Student Task, Create Teacher GT Task, Pull & Auto-Grade).
  2. Scan ANY nuScenes dataset (all 10 scenes in v1.0-mini or v1.0-trainval), select scenes & filters
     (min_lidar_pts, max_distance_m, max_keyframes, 1-cam / 6-cam), and build into a SEPARATE
     named pack folder (`data_pack/packs/<pack_name>/`) — NEVER overwriting previous exam sets!
  3. Upload student CVAT export `.zip` and run `converter/grade_student.py` live against any pack.
  4. Inspect real synced camera images side-by-side with interactive BEV 3D GT cuboids & track trails.
"""

from __future__ import annotations

import argparse
import json
import math
import mimetypes
import re
import subprocess
import sys
import tempfile
import threading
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
from tools.cvat_client import CVATClient

DATA_PACK = REPO_ROOT / "data_pack"
PACKS_ROOT = DATA_PACK / "packs"
GRADING_OUT = DATA_PACK / "grading_runs"
LABELS_JSON = REPO_ROOT / "instructions" / "data" / "label.json"
BASE_CONFIG_PATH = REPO_ROOT / "converter" / "config.yaml"


def _safe_slug(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_\-]+", "_", name.strip()).strip("_")
    return slug or f"pack_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def _pack_root(pack_id: str | None) -> Path:
    if not pack_id or pack_id == "default":
        return DATA_PACK
    return PACKS_ROOT / _safe_slug(pack_id)


def _list_packs() -> list[dict[str, Any]]:
    packs: list[dict[str, Any]] = []

    def _inspect(pid: str, label: str, root: Path) -> dict[str, Any]:
        mf_p = root / "MANIFEST.json"
        bs_p = root / "build_summary.json"
        stu_zips = sorted(p.name for p in (root / "student").glob("*.zip")) if (root / "student").exists() else []
        tea_zips = sorted(p.name for p in (root / "teacher").glob("*.zip")) if (root / "teacher").exists() else []
        return {
            "id": pid,
            "label": label,
            "rel_root": root.relative_to(REPO_ROOT).as_posix(),
            "student_zips": stu_zips,
            "teacher_zips": tea_zips,
            "manifest": json.loads(mf_p.read_text(encoding="utf-8")) if mf_p.exists() else None,
            "build_summary": json.loads(bs_p.read_text(encoding="utf-8")) if bs_p.exists() else None,
        }

    packs.append(_inspect("default", "Bộ chuẩn T19 (data_pack gốc)", DATA_PACK))
    if PACKS_ROOT.exists():
        for d in sorted(p for p in PACKS_ROOT.iterdir() if p.is_dir()):
            packs.append(_inspect(d.name, f"Bộ đề: {d.name}", d))
    return packs


def _run_py(args: list[str], timeout: int = 300) -> dict[str, Any]:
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
        "cmd": " ".join(args),
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "ok": proc.returncode == 0,
    }


def _scan_nuscenes(dataroot_str: str, version: str) -> dict[str, Any]:
    dataroot = Path(dataroot_str)
    if not dataroot.is_absolute():
        dataroot = (REPO_ROOT / dataroot).resolve()
    vdir = dataroot / version
    if not vdir.exists():
        return {"ok": False, "error": f"Khong tim thay thu muc {vdir}. Hay kiem tra lai duong dan nuScenes."}
    scene_json = vdir / "scene.json"
    if not scene_json.exists():
        return {"ok": False, "error": f"Khong thay {scene_json}."}
    scenes_raw = json.loads(scene_json.read_text(encoding="utf-8"))
    scenes_out = []
    for s in scenes_raw:
        desc = s.get("description", "")
        dl = desc.lower()
        tags = []
        if "night" in dl:
            tags.append("Ban đêm")
        if "rain" in dl:
            tags.append("Trời mưa")
        if "pedestrian" in dl or "ped" in dl:
            tags.append("Người đi bộ")
        if "intersection" in dl or "turn" in dl:
            tags.append("Ngã tư")
        if not tags:
            tags.append("Ban ngày")
        scenes_out.append(
            {
                "name": s["name"],
                "nbr_samples": int(s.get("nbr_samples", 0)),
                "description": desc,
                "tags": ", ".join(tags),
            }
        )
    return {
        "ok": True,
        "dataroot": str(dataroot),
        "version": version,
        "count": len(scenes_out),
        "scenes": scenes_out,
    }


_NUSC_CACHE: dict[tuple[str, str], Any] = {}
_SCENE_GT_CACHE: dict[tuple[str, str], dict[str, Any]] = {}


def _euler_xyz_matrix(rx: float, ry: float, rz: float) -> np.ndarray:
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    mx = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]], dtype=np.float64)
    my = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=np.float64)
    mz = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    return mx @ my @ mz


def _get_nusc(dataroot: Path, version: str) -> Any | None:
    key = (str(dataroot.resolve()), version)
    if key in _NUSC_CACHE:
        return _NUSC_CACHE[key]
    if not (dataroot / version).exists():
        return None
    from nuscenes.nuscenes import NuScenes
    nusc = NuScenes(version=version, dataroot=str(dataroot), verbose=False)
    _NUSC_CACHE[key] = nusc
    return nusc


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

    # Exact BUG-15 fixed chain: LiDAR -> Ego_l -> Global -> Ego_c -> Cam
    r_rel = r_cs_c.T @ r_ego_c.T @ r_ego_l @ r_cs_l
    t_rel = r_cs_c.T @ (r_ego_c.T @ (r_ego_l @ t_cs_l + t_ego_l - t_ego_c) - t_cs_c)
    k_mat = np.asarray(c_cs["camera_intrinsic"], dtype=np.float64)
    return r_rel, t_rel, k_mat


def _project_boxes_for_cam(
    boxes: list[list[Any]], r_rel: np.ndarray, t_rel: np.ndarray, k_mat: np.ndarray, img_w: int = 1600, img_h: int = 900
) -> list[list[Any]]:
    """Project all 3D boxes (LIDAR_TOP) to 2D pixel corners [u0,v0..u7,v7] for one camera."""
    out: list[list[Any]] = []
    # 8 unit corners: front face (+x) 0..3, back face (-x) 4..7
    unit = np.array(
        [
            [0.5, 0.5, -0.5], [0.5, -0.5, -0.5], [0.5, -0.5, 0.5], [0.5, 0.5, 0.5],
            [-0.5, 0.5, -0.5], [-0.5, -0.5, -0.5], [-0.5, -0.5, 0.5], [-0.5, 0.5, 0.5],
        ],
        dtype=np.float64,
    )
    for b_idx, b in enumerate(boxes):
        _, _, x, y, z, l, w, h, rx, ry, rz = b
        r_box = _euler_xyz_matrix(rx, ry, rz)
        corners_l = (unit * np.array([l, w, h], dtype=np.float64)) @ r_box.T + np.array([x, y, z], dtype=np.float64)
        corners_c = corners_l @ r_rel.T + t_rel
        # Skip boxes behind the camera
        if np.all(corners_c[:, 2] <= 0.4) or np.min(corners_c[:, 2]) <= 0.15:
            continue
        proj = (k_mat @ corners_c.T).T
        uv = proj[:, :2] / proj[:, 2:3]
        # Keep only boxes with at least 1 corner inside image frame (with small margin)
        in_x = (uv[:, 0] >= -80) & (uv[:, 0] <= img_w + 80)
        in_y = (uv[:, 1] >= -80) & (uv[:, 1] <= img_h + 80)
        if not np.any(in_x & in_y):
            continue
        flat = [round(float(v), 1) for pt in uv for v in pt]
        out.append([b_idx, flat])
    return out


def _load_scene_gt(pack_id: str, scene_id: str) -> dict[str, Any]:
    cache_key = (pack_id, scene_id)
    if cache_key in _SCENE_GT_CACHE:
        return _SCENE_GT_CACHE[cache_key]

    root = _pack_root(pack_id)
    ann_path = root / "teacher" / scene_id / "annotations" / "default.json"
    if not ann_path.exists():
        return {"error": f"Chua co {ann_path}. Hay chon dung bo de & scene."}
    data = json.loads(ann_path.read_text(encoding="utf-8"))
    labels = [l["name"] for l in data["categories"]["label"]["labels"]]
    img_root = root / "teacher" / scene_id / "related_images" / "default"
    rel_base = img_root.relative_to(REPO_ROOT).as_posix()

    # Load config to map scene_id -> nuscenes_name & compute exact 3D->2D projection per camera
    cfg_p = root / "config_used.yaml"
    cfg = yaml.safe_load((cfg_p if cfg_p.exists() else BASE_CONFIG_PATH).read_text(encoding="utf-8"))
    nusc_name = None
    for sc in cfg.get("scenes", []):
        if sc["id"] == scene_id:
            nusc_name = sc["nuscenes_name"]
            break
    if nusc_name is None and scene_id.startswith("scene_"):
        nusc_name = scene_id.replace("_", "-")

    sample_tokens: list[str] = []
    nusc = None
    try:
        dr = Path(cfg["paths"]["nuscenes_dataroot"])
        if not dr.is_absolute():
            dr = (REPO_ROOT / dr).resolve()
        nusc = _get_nusc(dr, cfg["paths"].get("nuscenes_version", "v1.0-mini"))
        if nusc is not None and nusc_name:
            rec = next((s for s in nusc.scene if s["name"] == nusc_name), None)
            if rec:
                tok = rec["first_sample_token"]
                while tok:
                    sample_tokens.append(tok)
                    tok = nusc.get("sample", tok)["next"]
    except Exception:
        nusc = None

    # Preferred 6-cam display order (top row: front, bottom row: back)
    cam_order = ["CAM_FRONT_LEFT.jpg", "CAM_FRONT.jpg", "CAM_FRONT_RIGHT.jpg", "CAM_BACK_LEFT.jpg", "CAM_BACK.jpg", "CAM_BACK_RIGHT.jpg"]

    frames = []
    for f_idx, item in enumerate(data["items"]):
        fid = item["id"]
        fdir = img_root / fid
        raw_cams = sorted(p.name for p in fdir.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}) if fdir.exists() else []
        cams = sorted(raw_cams, key=lambda c: (cam_order.index(c) if c in cam_order else 99, c))
        boxes = []
        for a in item.get("annotations", []):
            if a.get("type") != "cuboid_3d":
                continue
            pos = [round(v, 2) for v in a["position"]]
            rot = [round(v, 3) for v in a["rotation"]]
            scl = [round(v, 2) for v in a["scale"]]
            tid = (a.get("attributes") or {}).get("track_id", -1)
            boxes.append([labels[a["label_id"]], int(tid), pos[0], pos[1], pos[2], scl[0], scl[1], scl[2], rot[0], rot[1], rot[2]])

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

        frames.append({"id": fid, "cams": cams, "boxes": boxes, "proj": proj_by_cam})

    res = {
        "pack_id": pack_id,
        "scene_id": scene_id,
        "img_base_url": f"/files/{rel_base}",
        "labels": labels,
        "frames": frames,
    }
    _SCENE_GT_CACHE[cache_key] = res
    return res


def _load_scene_calibration(scene_hint: str) -> dict[str, Any]:
    """Return exact per-frame, per-camera (R_rel, t_rel, K) for CVAT 3D->2D overlay extension."""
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
        elif "01" in hint or "easy" in hint.lower():
            nusc_name = "scene-0103"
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
        return {"ok": False, "error": "Chua tim thay du lieu nuScenes-mini."}

    rec = next((s for s in nusc.scene if s["name"] == nusc_name), None)
    if not rec:
        return {"ok": False, "error": f"Khong tim thay scene {nusc_name} trong nuScenes-mini.", "available": [s["name"] for s in nusc.scene]}

    channels = [
        "CAM_FRONT", "CAM_FRONT_LEFT", "CAM_FRONT_RIGHT",
        "CAM_BACK", "CAM_BACK_LEFT", "CAM_BACK_RIGHT",
    ]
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

    return {
        "ok": True,
        "scene": nusc_name,
        "available": [s["name"] for s in nusc.scene],
        "num_frames": len(frames_cal),
        "frames": frames_cal,
    }


def _status_payload() -> dict[str, Any]:
    return {
        "repo_root": str(REPO_ROOT),
        "nuscenes_ready": (REPO_ROOT / "data" / "nuScenes-mini" / "v1.0-mini").exists(),
        "packs": _list_packs(),
    }


UI_HTML = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>M43 Studio — Quản Lý Bộ Đề 3D &amp; CVAT Local</title>
<style>
  :root {
    --bg: #070b14; --panel: #0f1629; --panel2: #16203a; --border: #25345c;
    --text: #e8eef9; --muted: #8ea1c4; --cyan: #38bdf8; --green: #34d399;
    --amber: #fbbf24; --red: #f87171; --purple: #a78bfa;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: 'Segoe UI', system-ui, sans-serif; background: var(--bg); color: var(--text); min-height: 100vh; }
  header {
    background: linear-gradient(90deg, #0b1224, #121d38); border-bottom: 1px solid var(--border);
    padding: 12px 24px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .logo { width: 38px; height: 38px; border-radius: 10px; background: linear-gradient(135deg, var(--cyan), var(--green)); display: grid; place-items: center; font-weight: 900; color: #060913; }
  .brand h1 { font-size: 17px; font-weight: 800; }
  .brand p { font-size: 12px; color: var(--muted); }
  .pill { font-size: 12px; font-weight: 700; padding: 5px 11px; border-radius: 999px; background: rgba(52,211,153,0.15); color: var(--green); border: 1px solid rgba(52,211,153,0.4); }
  nav.tabs { display: flex; gap: 6px; padding: 10px 24px; background: #0a1020; border-bottom: 1px solid var(--border); overflow-x: auto; align-items: center; }
  .tab-btn { background: transparent; color: var(--muted); border: 1px solid transparent; padding: 8px 14px; border-radius: 10px; cursor: pointer; font-weight: 700; font-size: 13px; white-space: nowrap; }
  .tab-btn.active { background: rgba(56,189,248,0.16); color: var(--cyan); border-color: rgba(56,189,248,0.45); }
  main { padding: 18px 24px 40px; max-width: 1480px; margin: 0 auto; }
  .pane { display: none; } .pane.active { display: block; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  @media (max-width: 980px) { .grid2 { grid-template-columns: 1fr; } }
  .card { background: var(--panel); border: 1px solid var(--border); border-radius: 14px; padding: 16px 18px; margin-bottom: 16px; }
  .card h2 { font-size: 16.5px; margin-bottom: 10px; color: #f8fafc; }
  .card h3 { font-size: 14px; margin-bottom: 8px; color: var(--cyan); }
  .muted { color: var(--muted); font-size: 12.5px; }
  .btn { background: var(--panel2); color: var(--text); border: 1px solid var(--border); padding: 7px 14px; border-radius: 8px; cursor: pointer; font-weight: 700; font-size: 13px; }
  .btn:hover { border-color: var(--cyan); color: var(--cyan); }
  .btn.primary { background: linear-gradient(135deg, #0284c7, #2563eb); border-color: #38bdf8; color: #fff; }
  .btn.green { background: linear-gradient(135deg, #059669, #10b981); border-color: #34d399; color: #04130d; }
  .btn:disabled { opacity: 0.55; cursor: wait; }
  .spinner { display: inline-block; width: 13px; height: 13px; border: 2px solid rgba(255,255,255,0.3); border-top-color: #38bdf8; border-radius: 50%; animation: m43spin 0.7s linear infinite; vertical-align: -2px; margin-right: 6px; }
  .btn.primary .spinner, .btn.green .spinner { border-top-color: #ffffff; }
  @keyframes m43spin { to { transform: rotate(360deg); } }
  .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 10px; }
  select, input[type=text], input[type=password], input[type=number], input[type=file] {
    background: var(--panel2); color: var(--text); border: 1px solid var(--border); border-radius: 8px; padding: 7px 10px; font-size: 13px;
  }
  pre.term {
    background: #050811; border: 1px solid var(--border); border-radius: 10px; padding: 12px;
    color: #a5f3fc; font-family: Consolas, monospace; font-size: 12.5px; max-height: 300px; overflow: auto; white-space: pre-wrap;
  }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { padding: 7px 10px; border-bottom: 1px solid var(--border); text-align: left; }
  th { background: var(--panel2); color: var(--cyan); }
  canvas#bev { width: 100%; aspect-ratio: 1/1; max-height: 540px; background: radial-gradient(circle at center, #0d1830, #050811 75%); border: 1px solid var(--border); border-radius: 12px; cursor: crosshair; display: block; }
  .cam-img { width: 100%; border-radius: 10px; border: 1px solid var(--border); background: #050811; }
  .score-big { font-size: 38px; font-weight: 900; color: var(--green); }
  .pack-bar {
    background: rgba(56,189,248,0.08); border: 1px solid rgba(56,189,248,0.3); border-radius: 10px;
    padding: 8px 14px; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 14px;
  }
  .scene-list { max-height: 250px; overflow-y: auto; border: 1px solid var(--border); border-radius: 10px; margin-bottom: 10px; }
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="logo">M43</div>
    <div>
      <h1>M43 Studio — Tạo Bộ Đề Riêng, Quét nuScenes &amp; Giao Bài CVAT Local</h1>
      <p id="repoInfo">Đang kết nối...</p>
    </div>
  </div>
  <div class="row" style="margin:0;">
    <span class="pill" id="nuscStatus">...</span>
    <a class="btn" href="/files/docs/M43_Demo_Slides.html" target="_blank" style="text-decoration:none;">📽️ Slide Demo (T27)</a>
  </div>
</header>

<nav class="tabs">
  <button class="tab-btn active" onclick="openTab('t-build', this)">🏗️ 1. Tạo Bộ Đề Mới từ nuScenes (Không Ghi Đè)</button>
  <button class="tab-btn" onclick="openTab('t-cvat', this)">🔗 2. Giao Bài &amp; Chấm Trên CVAT Local (1-Click)</button>
  <button class="tab-btn" onclick="openTab('t-grade', this)">🎓 3. Chấm Bài Upload ZIP (.zip)</button>
  <button class="tab-btn" onclick="openTab('t-viewer', this)">🛰️ 4. Soi 3D BEV + Ảnh Camera Thật</button>
</nav>

<main>
  <!-- GLOBAL ACTIVE PACK SELECTOR -->
  <div class="pack-bar">
    <strong style="color:var(--cyan);">📦 Bộ đề đang chọn để Giao bài / Chấm / Soi:</strong>
    <select id="activePackSelect" onchange="onPackChange()" style="min-width:260px;"></select>
    <span class="muted" id="activePackMeta"></span>
  </div>

  <!-- TAB 1: NON-OVERWRITING PACK BUILDER + NUSCENES SCANNER -->
  <section id="t-build" class="pane active">
    <div class="grid2">
      <div class="card">
        <h2>🔎 Bước 1: Quét &amp; Chọn lọc Scenes từ nuScenes</h2>
        <div class="row">
          <input type="text" id="nuscPath" value="./data/nuScenes-mini" placeholder="Đường dẫn nuScenes" style="flex:1; min-width:170px;" />
          <input type="text" id="nuscVer" value="v1.0-mini" placeholder="Version (vd: v1.0-mini)" style="width:120px;" />
          <button class="btn primary" id="btnScan" onclick="scanNuScenes()">🔎 Quét Scenes</button>
        </div>
        <div class="scene-list" id="sceneScanWrap">
          <div class="muted" style="padding:12px;">Bấm <strong>Quét Scenes</strong> để xem toàn bộ 10 scenes trong <code>nuScenes-mini</code> (ngày/đêm/mưa/ngã tư) và tick chọn làm đề mới!</div>
        </div>

        <h3>⚙️ Bước 2: Đặt tên Bộ Đề Mới (KHÔNG ghi đè bộ cũ) &amp; Bộ lọc</h3>
        <div class="row">
          <input type="text" id="newPackName" placeholder="Tên bộ đề mới (vd: De_01_BanDem_6Cam — để trống sẽ tự đặt)" style="flex:1; min-width:240px;" />
        </div>
        <div class="row">
          <label style="font-size:12.5px;">Min điểm LiDAR: <input type="number" id="fMinPts" value="5" min="1" max="50" style="width:65px;" /></label>
          <label style="font-size:12.5px;">Tầm xa (m): <input type="number" id="fMaxDist" value="60" min="10" max="120" style="width:70px;" /></label>
          <label style="font-size:12.5px;">Max frames/scene: <input type="number" id="fMaxFrames" value="40" min="1" max="45" style="width:65px;" /></label>
        </div>
        <div class="row">
          <label><input type="checkbox" id="optMultiCam" /> Xuất đủ 6 góc Camera (<code>--multi-cam</code>)</label>
          <label><input type="checkbox" id="optVerify" checked /> Tự động kiểm GT (<code>verify_gt.py</code>)</label>
        </div>
        <div class="row">
          <button class="btn green" id="btnBuild" onclick="runBuildNewPack()">▶ Tạo Bộ Đề Mới (Lưu Riêng Thư Mục)</button>
          <button class="btn" onclick="runSelfTest()">⚡ Self-test Anti-GT-Leak</button>
        </div>
        <pre class="term" id="buildLog">Mỗi bộ đề mới sẽ được lưu riêng vào data_pack/packs/&lt;ten_bo_de&gt;/ — tuyệt đối không ghi đè các bộ đề đã tạo trước đó!</pre>
      </div>

      <div class="card">
        <h2>📚 Kho Bộ Đề Hiện Có (<span id="packCount">0</span> bộ)</h2>
        <div id="allPacksWrap" class="muted">Đang tải...</div>
        <h3 style="margin-top:14px;">📦 Chi tiết 4+ file ZIP trong Bộ đề đang chọn</h3>
        <div id="packTableWrap" class="muted">Đang tải...</div>
      </div>
    </div>
  </section>

  <!-- TAB 2: 1-CLICK CVAT LOCAL -->
  <section id="t-cvat" class="pane">
    <div class="grid2">
      <div class="card">
        <h2>🔌 Kết nối CVAT Local (<code>http://localhost:8080</code>)</h2>
        <div class="row">
          <input type="text" id="cvatUrl" value="http://localhost:8080" style="flex:1; min-width:170px;" />
          <input type="text" id="cvatUser" placeholder="Username CVAT" style="width:140px;" />
          <input type="password" id="cvatPass" placeholder="Password" style="width:140px;" />
          <button class="btn primary" id="btnCvatConn" onclick="cvatConnect()">🔌 Kết nối</button>
        </div>
        <p class="muted" id="cvatConnMsg" style="margin-bottom:12px;">Nhập tài khoản CVAT local rồi bấm <strong>Kết nối</strong>.</p>

        <h3>🚀 Giao bài 1-Click từ Bộ đề đang chọn</h3>
        <div class="row">
          <select id="cvatScene" style="min-width:200px;"></select>
          <input type="text" id="cvatStudentName" placeholder="Tên học viên / Lớp (vd: NguyenVanA)" style="flex:1; min-width:160px;" />
        </div>
        <div class="row">
          <button class="btn primary" id="btnAssignStu" onclick="cvatAssignStudent()">🚀 Tạo Task Giao Bài (Student — 0 GT)</button>
          <button class="btn green" id="btnCreateTea" onclick="cvatCreateTeacher()">📘 Tạo Task Đáp Án (Teacher + GT)</button>
        </div>
        <pre class="term" id="cvatLog">Sẵn sàng giao bài từ bộ đề đang chọn...</pre>
      </div>

      <div class="card">
        <h2>📋 Task trên CVAT Local (Bấm mở hoặc Kéo chấm ngay)</h2>
        <div id="cvatTaskTable" class="muted">Kết nối CVAT bên trái để xem danh sách Task.</div>
        <div id="cvatGradeOut" style="margin-top:12px;"></div>
      </div>
    </div>
  </section>

  <!-- TAB 3: REAL AUTO-GRADER WITH ZIP UPLOAD -->
  <section id="t-grade" class="pane">
    <div class="grid2">
      <div class="card">
        <h2>📤 Upload bài học viên (.zip Datumaro 3D 1.0) &amp; Chấm thật</h2>
        <div class="row">
          <label style="width:100%; font-size:13px;">File bài làm học viên (.zip / .json):<br/>
            <input type="file" id="studentFile" accept=".zip,.json" style="width:100%; margin-top:4px;" />
          </label>
        </div>
        <div class="row">
          <label>Đáp án Teacher (trong bộ đề đang chọn):
            <select id="teacherSelect"></select>
          </label>
          <label><input type="checkbox" id="optOnlyAnn" /> Chỉ chấm frame đã vẽ</label>
        </div>
        <div class="row">
          <button class="btn primary" id="btnGrade" onclick="runRealGrade()">🎓 Chấm Bài Thật Ngay</button>
          <button class="btn" onclick="runGradeTests()">🧪 Chạy 22/22 Test Chấm Bài</button>
        </div>
        <pre class="term" id="gradeLog">Sẵn sàng chấm bài thật...</pre>
      </div>

      <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
          <h2>📊 Kết quả chấm điểm thật</h2>
          <div class="score-big" id="realScore">—</div>
        </div>
        <div id="gradeReportWrap" class="muted">Bảng điểm Rubric &amp; file tải về sẽ hiện tại đây.</div>
      </div>
    </div>
  </section>

  <!-- TAB 4: LIVE BEV + REAL CAMERA IMAGE -->
  <section id="t-viewer" class="pane">
    <div class="card">
      <div class="row">
        <select id="vScene" onchange="loadScene()"></select>
        <button class="btn primary" id="vPlayBtn" onclick="toggleVPlay()">▶ Phát</button>
        <button class="btn" onclick="vStep(-1)">⏮</button>
        <button class="btn" onclick="vStep(1)">⏭</button>
        <select id="vColor" onchange="drawViewer()">
          <option value="class">Màu theo Class</option>
          <option value="track">Màu theo Track ID</option>
        </select>
        <label style="font-size:13px;"><input type="checkbox" id="vTrails" checked onchange="drawViewer()" /> Quỹ đạo Track</label>
        <label style="font-size:13px; color:var(--green); font-weight:700;"><input type="checkbox" id="vProj3D" checked onchange="drawViewer()" /> Chiếu 3D Box lên ảnh Camera (6-Cam)</label>
        <span id="vFrameText" style="color:var(--cyan); font-weight:700;">—</span>
        <input type="range" id="vSlider" min="0" max="38" value="0" style="flex:1; min-width:150px;" oninput="vSet(+this.value)" />
      </div>
      <div style="display:grid; grid-template-columns: 1fr 1.65fr; gap:16px; align-items:start;">
        <div>
          <h3>🛰️ Bản đồ BEV 3D GT thật (Click box để soi trên BEV &amp; 6 Cam)</h3>
          <canvas id="bev" width="680" height="680"></canvas>
          <div style="background:var(--panel2); padding:10px 12px; border-radius:10px; font-size:12.5px; margin-top:10px;" id="vBoxInfo">
            Click vào bất kỳ 3D cuboid nào trên bản đồ BEV để soi tọa độ, Euler &amp; làm nổi bật trên ảnh Camera.
          </div>
        </div>
        <div>
          <h3>📷 Ảnh Camera thật + Chiếu 3D Cuboid trực tiếp (1-Cam hoặc 6-Cam 360°)</h3>
          <div id="camGrid" style="display:grid; gap:8px;"></div>
        </div>
      </div>
    </div>
  </section>
</main>

<script>
const COLORS = { car:'#38bdf8', truck:'#fbbf24', bus:'#34d399', pedestrian:'#c084fc', motorcycle:'#fb7185', bicycle:'#a3e635' };
function trackCol(t){ return `hsl(${(t*53)%360}, 85%, 62%)`; }

let ALL_PACKS = [];
let ACTIVE_PACK_ID = 'default';

function openTab(id, btn){
  document.querySelectorAll('.pane').forEach(p=>p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b=>b.classList.remove('active'));
  document.getElementById(id).classList.add('active');
  btn.classList.add('active');
  if(id === 't-viewer') loadScene();
}

function getActivePack(){
  return ALL_PACKS.find(p => p.id === ACTIVE_PACK_ID) || ALL_PACKS[0];
}

function populatePackSelectors(){
  const sel = document.getElementById('activePackSelect');
  sel.innerHTML = ALL_PACKS.map(p => `<option value="${p.id}" ${p.id===ACTIVE_PACK_ID?'selected':''}>${p.label} (${p.student_zips.length} đề)</option>`).join('');
  document.getElementById('packCount').textContent = ALL_PACKS.length;

  document.getElementById('allPacksWrap').innerHTML = `<table>
    <thead><tr><th>Tên Bộ Đề</th><th>Thư mục lưu</th><th>Số ZIP</th><th>Chọn</th></tr></thead>
    <tbody>${ALL_PACKS.map(p=>`<tr style="${p.id===ACTIVE_PACK_ID?'background:rgba(56,189,248,0.1);':''}">
      <td><strong>${p.label}</strong></td>
      <td><code>${p.rel_root}</code></td>
      <td>${p.student_zips.length} stu / ${p.teacher_zips.length} tea</td>
      <td><button class="btn" style="padding:3px 9px;" onclick="selectPack('${p.id}')">${p.id===ACTIVE_PACK_ID?'✔ Đang chọn':'Chọn'}</button></td>
    </tr>`).join('')}</tbody></table>`;

  renderActivePackDetails();
}

function selectPack(pid){
  ACTIVE_PACK_ID = pid;
  document.getElementById('activePackSelect').value = pid;
  populatePackSelectors();
  if(document.getElementById('t-viewer').classList.contains('active')) loadScene();
}

function onPackChange(){
  selectPack(document.getElementById('activePackSelect').value);
}

function renderActivePackDetails(){
  const p = getActivePack();
  if(!p) return;
  document.getElementById('activePackMeta').textContent = `Thư mục: ${p.rel_root}/ · ${p.student_zips.length} Student ZIP · ${p.teacher_zips.length} Teacher ZIP`;

  // Populate scene dropdowns for CVAT, Grade, Viewer
  const sceneIds = p.teacher_zips.map(z => z.replace(/_teacher\.zip$/, ''));
  const optHtml = sceneIds.map(s => `<option value="${s}">${s}</option>`).join('');
  document.getElementById('cvatScene').innerHTML = optHtml;
  document.getElementById('vScene').innerHTML = optHtml;
  document.getElementById('teacherSelect').innerHTML = p.teacher_zips.map(z => `<option value="${z}">${z}</option>`).join('');

  if(p.manifest && p.manifest.packs){
    document.getElementById('packTableWrap').innerHTML = `<table>
      <thead><tr><th>Gói ZIP</th><th>Frames / Ảnh</th><th>Size</th><th>SHA-256</th><th>Tải</th></tr></thead>
      <tbody>${p.manifest.packs.map(x=>`<tr>
        <td><code>${x.scene_id}_${x.role}.zip</code></td>
        <td>${x.pcd_count} / ${x.image_count}</td>
        <td>${x.size_mb} MB</td>
        <td><code>${x.sha256.slice(0,10)}...</code></td>
        <td><a class="btn" style="padding:3px 8px; text-decoration:none;" href="/files/${x.file.replace(/\\/g,'/')}" download>⬇</a></td>
      </tr>`).join('')}</tbody></table>`;
  } else {
    document.getElementById('packTableWrap').textContent = 'Bộ đề này chưa có MANIFEST.json.';
  }
}

async function refreshStatus(selectId){
  const res = await fetch('/api/status');
  const st = await res.json();
  document.getElementById('repoInfo').textContent = `Repo: ${st.repo_root}`;
  const ns = document.getElementById('nuscStatus');
  ns.textContent = st.nuscenes_ready ? '✔ nuScenes-mini sẵn sàng (10 scenes)' : '⚠ Chưa có data/nuScenes-mini';
  ALL_PACKS = st.packs || [];
  if(selectId) {
    ACTIVE_PACK_ID = selectId;
  } else if(ACTIVE_PACK_ID === 'default' && ALL_PACKS.some(p => p.id === 'Demo_6Cam_Full')) {
    ACTIVE_PACK_ID = 'Demo_6Cam_Full';
  }
  populatePackSelectors();
}

async function scanNuScenes(){
  const btn = document.getElementById('btnScan');
  btn.disabled = true;
  const wrap = document.getElementById('sceneScanWrap');
  wrap.innerHTML = '<div class="muted" style="padding:12px;">⏳ Đang quét danh sách scenes trong nuScenes...</div>';
  try {
    const res = await fetch('/api/nuscenes/scan', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ dataroot: document.getElementById('nuscPath').value.trim(), version: document.getElementById('nuscVer').value.trim() })
    });
    const d = await res.json();
    if(!d.ok){ wrap.innerHTML = `<div style="padding:12px; color:var(--red);">✘ ${d.error}</div>`; return; }
    wrap.innerHTML = `<table>
      <thead><tr><th>Chọn</th><th>Scene</th><th>Frames</th><th>Điều kiện</th><th>Mô tả gốc</th></tr></thead>
      <tbody>${d.scenes.map((s,i)=>`<tr>
        <td><input type="checkbox" class="sc-chk" value="${s.name}" ${i<2?'checked':''} /></td>
        <td><code>${s.name}</code></td>
        <td>${s.nbr_samples}</td>
        <td><span style="color:var(--amber); font-size:12px;">${s.tags}</span></td>
        <td class="muted">${s.description}</td>
      </tr>`).join('')}</tbody></table>`;
  } finally { btn.disabled = false; }
}

async function runBuildNewPack(){
  const selected = [...document.querySelectorAll('.sc-chk:checked')].map(el => el.value);
  const packName = document.getElementById('newPackName').value.trim();
  const body = {
    pack_name: packName,
    dataroot: document.getElementById('nuscPath').value.trim(),
    version: document.getElementById('nuscVer').value.trim(),
    selected_scenes: selected,
    min_lidar_pts: +document.getElementById('fMinPts').value || 5,
    max_distance_m: +document.getElementById('fMaxDist').value || 60,
    max_keyframes: +document.getElementById('fMaxFrames').value || 40,
    multi_cam: document.getElementById('optMultiCam').checked,
    verify: document.getElementById('optVerify').checked
  };
  const log = document.getElementById('buildLog');
  const btn = document.getElementById('btnBuild');
  btn.disabled = true;
  let sec = 0;
  log.textContent = '⏳ Đang build bộ đề mới (0s)... không ghi đè bộ cũ...';
  const tm = setInterval(()=>{ sec++; log.textContent = `⏳ Đang build bộ đề mới (${sec}s)... không ghi đè bộ cũ...`; }, 1000);
  try {
    const res = await fetch('/api/build_pack_set', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body) });
    const d = await res.json();
    clearInterval(tm);
    log.textContent = `[pack=${d.pack_id || ''}] [exit=${d.returncode}] (${sec}s)\n${d.stdout || ''}${d.stderr ? '\n--- STDERR ---\n' + d.stderr : ''}`;
    if(d.ok && d.pack_id){
      document.getElementById('newPackName').value = '';
      await refreshStatus(d.pack_id);
    }
  } catch(e){ clearInterval(tm); log.textContent = 'Lỗi: ' + e; }
  finally { clearInterval(tm); btn.disabled = false; }
}

async function runSelfTest(){
  const log = document.getElementById('buildLog');
  const res = await fetch('/api/selftest', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const d = await res.json();
  log.textContent = `[exit=${d.returncode}]\n${d.stdout || ''}${d.stderr || ''}`;
}

// --- TAB 2: CVAT LOCAL ---
function cvatCreds(){
  return {
    pack_id: ACTIVE_PACK_ID,
    base_url: document.getElementById('cvatUrl').value.trim(),
    username: document.getElementById('cvatUser').value.trim(),
    password: document.getElementById('cvatPass').value
  };
}
function renderCvatTasks(tasks){
  if(!tasks || !tasks.length){ document.getElementById('cvatTaskTable').innerHTML = '<span class="muted">Chưa có Task nào trên CVAT.</span>'; return; }
  document.getElementById('cvatTaskTable').innerHTML = `<table>
    <thead><tr><th>ID</th><th>Tên Task</th><th>Frames</th><th>Thao tác</th></tr></thead>
    <tbody>${tasks.map(t=>`<tr>
      <td><strong>#${t.id}</strong></td><td>${t.name}</td><td>${t.size}</td>
      <td style="white-space:nowrap;">
        <a class="btn" style="padding:4px 9px; text-decoration:none;" href="${t.url}" target="_blank">🔗 Mở</a>
        <button class="btn green" style="padding:4px 9px;" onclick="cvatGradeTask(${t.id}, '${t.name.replace(/'/g,'')}')">🎓 Chấm</button>
      </td>
    </tr>`).join('')}</tbody></table>`;
}
function setBtnLoading(btn, loading, loadingText){
  if(!btn) return;
  if(loading){
    if(!btn.dataset.origHtml) btn.dataset.origHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span>${loadingText}`;
  } else {
    btn.disabled = false;
    if(btn.dataset.origHtml) btn.innerHTML = btn.dataset.origHtml;
  }
}
async function cvatConnect(){
  const log = document.getElementById('cvatLog'), msg = document.getElementById('cvatConnMsg'), btn = document.getElementById('btnCvatConn');
  const creds = cvatCreds();
  if(!creds.base_url){ msg.innerHTML = '<span style="color:var(--red);">✘ Hãy nhập URL CVAT Local.</span>'; return; }
  setBtnLoading(btn, true, 'Đang kết nối...');
  let sec = 0;
  msg.innerHTML = `<span style="color:var(--cyan); font-weight:700;"><span class="spinner"></span>Đang kết nối tới ${creds.base_url} (0s)...</span>`;
  log.textContent = `⏳ Đang đăng nhập & tải danh sách Task từ ${creds.base_url}...`;
  const tm = setInterval(() => {
    sec++;
    msg.innerHTML = `<span style="color:var(--cyan); font-weight:700;"><span class="spinner"></span>Đang kết nối tới ${creds.base_url} (${sec}s)...</span>`;
  }, 1000);
  try {
    const res = await fetch('/api/cvat/connect', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(creds) });
    const d = await res.json();
    if(d.ok){
      msg.innerHTML = `<span style="color:var(--green); font-weight:700;">✔ Đã kết nối ${d.base_url} (${d.tasks.length} Task)</span>`;
      log.textContent = `✔ Kết nối CVAT thành công (${sec}s)! Đã tải ${d.tasks.length} Task.`;
      renderCvatTasks(d.tasks);
    } else {
      msg.innerHTML = `<span style="color:var(--red);">✘ ${d.error}</span>`;
      log.textContent = '✘ ' + d.error;
    }
  } catch(e){
    msg.innerHTML = `<span style="color:var(--red);">✘ Lỗi kết nối: ${e}</span>`;
    log.textContent = '✘ Lỗi kết nối: ' + e;
  } finally {
    clearInterval(tm);
    setBtnLoading(btn, false);
  }
}
async function cvatAssignStudent(){
  const log = document.getElementById('cvatLog'), btn = document.getElementById('btnAssignStu');
  setBtnLoading(btn, true, 'Đang tạo & upload ZIP...');
  let sec = 0;
  log.textContent = `⏳ Đang tạo Task Student & upload ZIP từ bộ đề ${ACTIVE_PACK_ID} (0s)...`;
  const tm = setInterval(() => { sec++; log.textContent = `⏳ Đang tạo Task Student & upload ZIP từ bộ đề ${ACTIVE_PACK_ID} (${sec}s)...`; }, 1000);
  try {
    const payload = Object.assign(cvatCreds(), { scene_id: document.getElementById('cvatScene').value, student_name: document.getElementById('cvatStudentName').value.trim() || 'HocVien' });
    const res = await fetch('/api/cvat/assign_student', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    log.textContent = d.ok ? `✔ ĐÃ GIAO BÀI (${sec}s)!\n• Bộ đề: ${ACTIVE_PACK_ID}\n• Task #${d.task_id}: ${d.task_name}\n• Link: ${d.url}` : ('✘ ' + d.error);
    if(d.tasks) renderCvatTasks(d.tasks);
  } catch(e){ log.textContent = '✘ Lỗi: ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); }
}
async function cvatCreateTeacher(){
  const log = document.getElementById('cvatLog'), btn = document.getElementById('btnCreateTea');
  setBtnLoading(btn, true, 'Đang tạo Task Đáp Án...');
  let sec = 0;
  log.textContent = `⏳ Đang tạo Task Đáp Án & nạp GT 3D từ bộ đề ${ACTIVE_PACK_ID} (0s)...`;
  const tm = setInterval(() => { sec++; log.textContent = `⏳ Đang tạo Task Đáp Án & nạp GT 3D từ bộ đề ${ACTIVE_PACK_ID} (${sec}s)...`; }, 1000);
  try {
    const payload = Object.assign(cvatCreds(), { scene_id: document.getElementById('cvatScene').value });
    const res = await fetch('/api/cvat/create_teacher', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    log.textContent = d.ok ? `✔ ĐÃ TẠO TASK ĐÁP ÁN (${sec}s)!\n• Task #${d.task_id}: ${d.task_name}\n• Link: ${d.url}` : ('✘ ' + d.error);
    if(d.tasks) renderCvatTasks(d.tasks);
  } catch(e){ log.textContent = '✘ Lỗi: ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); }
}
function renderGradeCardHtml(d, title){
  const r = d.report_json;
  if(!r){
    return `<div class="row"><a class="btn green" href="${d.md_url}" download style="text-decoration:none;">⬇ grading_report.md</a><a class="btn" href="${d.json_url}" download style="text-decoration:none;">⬇ grading_report.json</a></div><pre class="term">${(d.report_md||'').replace(/</g,'&lt;')}</pre>`;
  }
  const sc = Number(r.score_100 ?? 0);
  const scCol = sc >= 85 ? 'var(--green)' : (sc >= 65 ? 'var(--amber)' : 'var(--red)');
  const rank = sc >= 90 ? '🏆 XUẤT SẮC' : (sc >= 80 ? '✅ ĐẠT TỐT' : (sc >= 65 ? '🟡 ĐẠT CƠ BẢN' : '🔴 CẦN VẼ LẠI'));
  const pct = (v) => (v === null || v === undefined) ? '—' : `${(v * 100).toFixed(1)}%`;

  const rubricRows = (r.rubric || []).map(item => {
    const ratio = item.ratio;
    const barW = ratio === null || ratio === undefined ? 0 : Math.min(100, Math.round(ratio * 100));
    const barCol = barW >= 85 ? '#34d399' : (barW >= 60 ? '#fbbf24' : '#f87171');
    return `<tr>
      <td><strong>${item.criterion}</strong></td>
      <td style="color:var(--muted);">${item.weight}%</td>
      <td style="min-width:130px;">
        ${ratio === null ? '<span class="muted">Quy đổi</span>' : `
          <div style="display:flex; align-items:center; gap:8px;">
            <div style="flex:1; height:8px; background:#1e293b; border-radius:99px; overflow:hidden;">
              <div style="width:${barW}%; height:100%; background:${barCol};"></div>
            </div>
            <span style="font-weight:700; color:${barCol}; min-width:44px; text-align:right;">${pct(ratio)}</span>
          </div>`}
      </td>
      <td style="font-weight:800; color:#f8fafc; text-align:right;">${item.points === null ? '—' : item.points.toFixed(2)}</td>
    </tr>`;
  }).join('');

  const classRows = Object.entries(r.per_class || {})
    .filter(([, c]) => (c.gt || 0) > 0 || (c.pred || 0) > 0)
    .map(([name, c]) => `<tr>
      <td><span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${COLORS[name]||'#38bdf8'};margin-right:6px;"></span><strong>${name}</strong></td>
      <td>${c.gt}</td><td>${c.pred}</td>
      <td style="color:var(--green);font-weight:700;">${c.tp}</td>
      <td>${pct(c.f1)}</td>
    </tr>`).join('');

  const worstRows = (r.worst_pairs || []).slice(0, 8).map(w => {
    const gLbl = w.gt_label || w.gt_class || '—';
    const sLbl = w.st_label || w.st_class || '—';
    const tid = (w.gt_track !== undefined && w.gt_track !== null) ? ` <span class="muted">#${w.gt_track}</span>` : '';
    const dot = `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${COLORS[gLbl]||'#38bdf8'};margin-right:6px;"></span>`;
    return `<tr>
      <td><code>${w.frame}</code></td>
      <td>${dot}<strong>${gLbl}</strong>${tid}${w.class_ok ? '' : ` → <span style="color:var(--red);font-weight:700;">${sLbl}</span>`}</td>
      <td style="color:${w.iou_ok?'var(--green)':'var(--red)'};font-weight:700;">${(w.iou_3d ?? 0).toFixed(2)}</td>
      <td style="color:${(w.yaw_err_deg??0)<=15?'var(--green)':'var(--amber)'};">${(w.yaw_err_deg ?? 0).toFixed(1)}°</td>
      <td>${((w.bottom_dz_m ?? 0)*100).toFixed(0)} cm</td>
    </tr>`;
  }).join('');

  return `
    <div style="background:linear-gradient(135deg,#0f1c34,#111d36); border:1px solid ${scCol}; border-radius:12px; padding:14px 16px; margin-bottom:12px;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
        <div>
          <div style="font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.5px;">${title || 'KẾT QUẢ CHẤM BÀI TỰ ĐỘNG (T32)'}</div>
          <div style="display:flex; align-items:baseline; gap:12px; margin-top:4px;">
            <span style="font-size:36px; font-weight:900; color:${scCol}; line-height:1;">${sc.toFixed(1)}<span style="font-size:18px; color:var(--muted);"> / 100</span></span>
            <span style="font-size:12px; font-weight:800; padding:4px 10px; border-radius:999px; background:rgba(255,255,255,0.08); color:${scCol};">${rank}</span>
          </div>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <a class="btn green" href="${d.md_url}" download style="text-decoration:none; padding:6px 11px;">⬇ Báo cáo .md</a>
          <a class="btn" href="${d.json_url}" download style="text-decoration:none; padding:6px 11px;">⬇ Chi tiết .json</a>
        </div>
      </div>

      <div style="display:grid; grid-template-columns:repeat(4,1fr); gap:8px; margin-top:12px;">
        <div style="background:#0a1122; border:1px solid var(--border); border-radius:9px; padding:8px 10px;">
          <div class="muted" style="font-size:11px;">Hộp 3D (HV / GT)</div>
          <div style="font-size:16px; font-weight:800; color:#f8fafc;">${r.student_boxes} / ${r.gt_boxes}</div>
          <div style="font-size:11px; color:var(--muted);">TP ${r.tp} · FP ${r.fp} · FN ${r.fn}</div>
        </div>
        <div style="background:#0a1122; border:1px solid var(--border); border-radius:9px; padding:8px 10px;">
          <div class="muted" style="font-size:11px;">Độ chuẩn (P / R / F1)</div>
          <div style="font-size:16px; font-weight:800; color:var(--cyan);">${pct(r.f1)}</div>
          <div style="font-size:11px; color:var(--muted);">P ${pct(r.precision)} · R ${pct(r.recall)}</div>
        </div>
        <div style="background:#0a1122; border:1px solid var(--border); border-radius:9px; padding:8px 10px;">
          <div class="muted" style="font-size:11px;">3D IoU &amp; Lệch hướng</div>
          <div style="font-size:16px; font-weight:800; color:var(--green);">${r.mean_iou_3d ?? '—'}</div>
          <div style="font-size:11px; color:var(--muted);">Yaw TB: ${r.yaw_err_deg?.mean ?? '—'}°</div>
        </div>
        <div style="background:#0a1122; border:1px solid var(--border); border-radius:9px; padding:8px 10px;">
          <div class="muted" style="font-size:11px;">Frames &amp; Tracking</div>
          <div style="font-size:16px; font-weight:800; color:var(--amber);">${r.frames_with_student_boxes}/${r.frames_graded} fr</div>
          <div style="font-size:11px; color:var(--muted);">IDSW: ${r.tracking?.id_switches ?? 0}</div>
        </div>
      </div>
    </div>

    <div style="margin-bottom:12px;">
      <h3 style="margin-bottom:6px;">📋 Chi tiết điểm từng tiêu chí Rubric</h3>
      <table>
        <thead><tr><th>Tiêu chí</th><th>Trọng số</th><th>Tỷ lệ đạt</th><th style="text-align:right;">Điểm</th></tr></thead>
        <tbody>${rubricRows}</tbody>
      </table>
    </div>

    ${classRows ? `<div style="margin-bottom:12px;">
      <h3 style="margin-bottom:6px;">🏷️ Kết quả theo từng lớp vật thể</h3>
      <table>
        <thead><tr><th>Class</th><th>GT</th><th>Học viên</th><th>Đúng (TP)</th><th>F1</th></tr></thead>
        <tbody>${classRows}</tbody>
      </table>
    </div>` : ''}

    ${worstRows ? `<div style="margin-bottom:10px;">
      <h3 style="margin-bottom:6px;">⚠️ Top hộp vẽ sai nhiều nhất (để góp ý học viên)</h3>
      <table>
        <thead><tr><th>Frame</th><th>Nhãn (GT → HV)</th><th>3D IoU</th><th>Lệch Yaw</th><th>Lệch đáy</th></tr></thead>
        <tbody>${worstRows}</tbody>
      </table>
    </div>` : ''}

    <details style="margin-top:8px;">
      <summary style="cursor:pointer; color:var(--muted); font-size:12px;">📄 Xem bản báo cáo Markdown gốc</summary>
      <pre class="term" style="margin-top:6px; max-height:300px;">${(d.report_md||'').replace(/</g,'&lt;')}</pre>
    </details>
  `;
}

async function cvatGradeTask(taskId, taskName){
  const log = document.getElementById('cvatLog'), out = document.getElementById('cvatGradeOut');
  let sec = 0;
  log.textContent = `⏳ Đang kéo bài Task #${taskId} & chấm theo bộ đề ${ACTIVE_PACK_ID} (0s)...`;
  out.innerHTML = `<div style="padding:14px; border:1px solid var(--cyan); border-radius:10px; background:#0b1326; color:var(--cyan); font-weight:700;"><span class="spinner"></span>Đang xuất bài từ CVAT Task #${taskId} &amp; chấm tự động...</div>`;
  const tm = setInterval(() => { sec++; log.textContent = `⏳ Đang kéo bài Task #${taskId} & chấm theo bộ đề ${ACTIVE_PACK_ID} (${sec}s)...`; }, 1000);
  try {
    const payload = Object.assign(cvatCreds(), { task_id: taskId, scene_id: document.getElementById('cvatScene').value });
    const res = await fetch('/api/cvat/grade_task', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    if(d.ok){
      const sc = d.report_json?.score_100;
      log.textContent = `✔ ĐÃ CHẤM XONG TASK #${taskId} (${sec}s) — ĐIỂM: ${sc !== undefined ? sc.toFixed(1) + '/100' : 'OK'}`;
      out.innerHTML = renderGradeCardHtml(d, `KẾT QUẢ CHẤM TASK #${taskId} — ${taskName || ''}`);
    } else {
      log.textContent = '✘ ' + (d.error || d.stderr);
      out.innerHTML = `<div style="padding:10px; border:1px solid var(--red); border-radius:8px; color:var(--red);">✘ ${d.error || d.stderr}</div>`;
    }
  } catch(e){ log.textContent = '✘ Lỗi: ' + e; }
  finally { clearInterval(tm); }
}

// --- TAB 3: GRADE UPLOAD ---
async function runGradeTests(){
  const log = document.getElementById('gradeLog');
  log.textContent = '⏳ Đang chạy 22/22 test...';
  const res = await fetch('/api/run_grade_tests', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const d = await res.json();
  log.textContent = `[exit=${d.returncode}]\n${d.stdout || ''}${d.stderr || ''}`;
}
async function runRealGrade(){
  const f = document.getElementById('studentFile').files[0];
  if(!f){ alert('Hãy chọn file .zip hoặc .json bài làm học viên!'); return; }
  const log = document.getElementById('gradeLog');
  log.textContent = '⏳ Đang chấm bài thật...';
  const fd = new FormData();
  fd.append('student_file', f);
  fd.append('pack_id', ACTIVE_PACK_ID);
  fd.append('teacher_zip', document.getElementById('teacherSelect').value);
  fd.append('only_annotated', document.getElementById('optOnlyAnn').checked ? '1' : '0');
  const res = await fetch('/api/grade', { method:'POST', body: fd });
  const d = await res.json();
  log.textContent = `[exit=${d.returncode}]\n${d.stdout || ''}${d.stderr || ''}`;
  if(d.report_json){
    const sc = d.report_json.score?.total ?? d.report_json.score_100 ?? '—';
    document.getElementById('realScore').textContent = typeof sc === 'number' ? `${sc.toFixed(1)} / 100` : sc;
    document.getElementById('gradeReportWrap').innerHTML = renderGradeCardHtml(d, `KẾT QUẢ CHẤM FILE: ${f.name}`);
  }
}

// --- TAB 4: LIVE VIEWER ---
let vData = null, vIdx = 0, vPlaying = false, vTimer = null, vSelTrack = null, vRendered = [];
async function loadScene(){
  const sid = document.getElementById('vScene').value;
  if(!sid) return;
  const res = await fetch(`/api/scene?pack=${encodeURIComponent(ACTIVE_PACK_ID)}&id=${encodeURIComponent(sid)}`);
  vData = await res.json();
  if(vData.error){ document.getElementById('vBoxInfo').textContent = vData.error; return; }
  vIdx = 0; vSelTrack = null;
  document.getElementById('vSlider').max = vData.frames.length - 1;
  document.getElementById('vSlider').value = 0;
  drawViewer();
}
function vSet(i){ if(!vData) return; vIdx = Math.max(0, Math.min(vData.frames.length-1, i)); document.getElementById('vSlider').value = vIdx; drawViewer(); }
function vStep(d){ if(!vData) return; vSet((vIdx + d + vData.frames.length) % vData.frames.length); }
function toggleVPlay(){ vPlaying = !vPlaying; document.getElementById('vPlayBtn').textContent = vPlaying ? '⏸ Dừng' : '▶ Phát'; if(vPlaying) vTimer = setInterval(()=>vStep(1), 320); else clearInterval(vTimer); }
function w2c(x, y, W, H){ return [W/2 + (x/58)*(W/2-22), H/2 - (y/58)*(H/2-22)]; }

const BOX_EDGES = [[0,1],[1,2],[2,3],[3,0],[4,5],[5,6],[6,7],[7,4],[0,4],[1,5],[2,6],[3,7]];
const IMG_CACHE = {};

function drawCamWith3D(canvas, imgUrl, camName, fr, mode, show3D){
  const render = (img) => {
    const cw = canvas.width, ch = canvas.height;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, cw, ch);
    ctx.drawImage(img, 0, 0, cw, ch);
    const sx = cw / (img.naturalWidth || 1600);
    const sy = ch / (img.naturalHeight || 900);

    if(show3D && fr.proj && fr.proj[camName]){
      for(const [bIdx, flat] of fr.proj[camName]){
        const b = fr.boxes[bIdx];
        if(!b) continue;
        const cls = b[0], tid = b[1];
        const sel = (vSelTrack !== null && tid === vSelTrack);
        const col = sel ? '#ffffff' : (mode === 'track' ? trackCol(tid) : (COLORS[cls] || '#38bdf8'));

        const pts = [];
        for(let i = 0; i < 8; i++) pts.push([flat[i*2] * sx, flat[i*2+1] * sy]);

        // Translucent front face (0-1-2-3)
        ctx.fillStyle = col;
        ctx.globalAlpha = sel ? 0.32 : 0.16;
        ctx.beginPath();
        ctx.moveTo(pts[0][0], pts[0][1]);
        ctx.lineTo(pts[1][0], pts[1][1]);
        ctx.lineTo(pts[2][0], pts[2][1]);
        ctx.lineTo(pts[3][0], pts[3][1]);
        ctx.closePath();
        ctx.fill();

        // 12 wireframe edges
        ctx.globalAlpha = 1;
        ctx.strokeStyle = col;
        ctx.lineWidth = sel ? 2.8 : 1.5;
        ctx.beginPath();
        for(const [a, c] of BOX_EDGES){
          ctx.moveTo(pts[a][0], pts[a][1]);
          ctx.lineTo(pts[c][0], pts[c][1]);
        }
        ctx.stroke();

        // Label tag on top corner
        let minY = 9999, topX = 0;
        for(const [px, py] of pts){ if(py < minY){ minY = py; topX = px; } }
        if(topX > 0 && topX < cw && minY > 0 && minY < ch){
          const tag = `${cls}#${tid}`;
          ctx.font = sel ? 'bold 12px Consolas' : 'bold 10px Consolas';
          const tw = ctx.measureText(tag).width + 6;
          ctx.fillStyle = 'rgba(7,11,20,0.78)';
          ctx.fillRect(topX - 2, Math.max(0, minY - 14), tw, 14);
          ctx.fillStyle = col;
          ctx.fillText(tag, topX + 1, Math.max(11, minY - 3));
        }
      }
    }
    // Camera name badge
    ctx.fillStyle = 'rgba(7,11,20,0.82)';
    ctx.fillRect(6, 6, ctx.measureText(camName.replace('.jpg','')).width + 18, 20);
    ctx.fillStyle = '#38bdf8';
    ctx.font = 'bold 11px Consolas';
    ctx.fillText(camName.replace('.jpg',''), 12, 20);
  };

  if(IMG_CACHE[imgUrl] && IMG_CACHE[imgUrl].complete){
    render(IMG_CACHE[imgUrl]);
  } else {
    const im = IMG_CACHE[imgUrl] || new Image();
    im.onload = () => render(im);
    im.src = imgUrl;
    IMG_CACHE[imgUrl] = im;
  }
}

function drawViewer(){
  if(!vData || !vData.frames) return;
  const fr = vData.frames[vIdx];
  const mode = document.getElementById('vColor').value;
  const show3D = document.getElementById('vProj3D').checked;
  document.getElementById('vFrameText').textContent = `${fr.id} (${vIdx+1}/${vData.frames.length}) · ${fr.boxes.length} boxes · ${fr.cams.length} cam`;

  const cg = document.getElementById('camGrid');
  cg.style.gridTemplateColumns = fr.cams.length > 1 ? 'repeat(3, 1fr)' : '1fr';
  const cw = fr.cams.length > 1 ? 480 : 960;
  const ch = fr.cams.length > 1 ? 270 : 540;
  if(cg.dataset.cams !== fr.cams.join(',')){
    cg.dataset.cams = fr.cams.join(',');
    cg.innerHTML = fr.cams.map((c, idx) => `<canvas id="camCv_${idx}" width="${cw}" height="${ch}" class="cam-img"></canvas>`).join('');
  }
  fr.cams.forEach((c, idx) => {
    const cvCam = document.getElementById(`camCv_${idx}`);
    if(cvCam) drawCamWith3D(cvCam, `${vData.img_base_url}/${fr.id}/${c}`, c, fr, mode, show3D);
  });

  const cv = document.getElementById('bev'), ctx = cv.getContext('2d'), W = cv.width, H = cv.height;
  ctx.clearRect(0,0,W,H);
  ctx.strokeStyle = 'rgba(56,189,248,0.14)';
  for(const r of [15,30,45,58]){ const px = (r/58)*(W/2-22); ctx.beginPath(); ctx.arc(W/2,H/2,px,0,Math.PI*2); ctx.stroke(); }
  ctx.fillStyle = '#fff'; ctx.fillRect(W/2-4, H/2-9, 8, 18);

  if(document.getElementById('vTrails').checked){
    const tm = {};
    for(let f=Math.max(0,vIdx-8); f<=vIdx; f++) for(const b of vData.frames[f].boxes) (tm[b[1]] = tm[b[1]] || []).push([b[2],b[3],b[0]]);
    for(const [tid, pts] of Object.entries(tm)){
      if(pts.length < 2) continue;
      ctx.strokeStyle = mode==='track' ? trackCol(+tid) : (COLORS[pts[0][2]] || '#38bdf8');
      ctx.globalAlpha = (+tid === vSelTrack) ? 0.95 : 0.35;
      ctx.lineWidth = (+tid === vSelTrack) ? 3 : 1.5;
      ctx.beginPath();
      pts.forEach((p,i)=>{ const [px,py]=w2c(p[0],p[1],W,H); if(i===0) ctx.moveTo(px,py); else ctx.lineTo(px,py); });
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }
  vRendered = [];
  const scPx = (W/2-22)/58;
  for(const b of fr.boxes){
    const [cls,tid,x,y,z,l,w,h,rx,ry,rz] = b;
    const [cx,cy] = w2c(x,y,W,H);
    const col = mode==='track' ? trackCol(tid) : (COLORS[cls] || '#38bdf8');
    const sel = tid === vSelTrack;
    ctx.save(); ctx.translate(cx,cy); ctx.rotate(-rz);
    const bw = Math.max(6, l*scPx), bh = Math.max(4, w*scPx);
    ctx.fillStyle = col; ctx.globalAlpha = sel ? 0.45 : 0.22; ctx.fillRect(-bw/2,-bh/2,bw,bh);
    ctx.globalAlpha = 1; ctx.strokeStyle = sel ? '#fff' : col; ctx.lineWidth = sel ? 2.6 : 1.6; ctx.strokeRect(-bw/2,-bh/2,bw,bh);
    ctx.beginPath(); ctx.moveTo(0,0); ctx.lineTo(bw/2+6,0); ctx.stroke();
    ctx.restore();
    if(sel || cls==='truck' || cls==='bus'){ ctx.fillStyle='#f8fafc'; ctx.font='bold 11px Consolas'; ctx.fillText(`${cls}#${tid}`, cx+5, cy-5); }
    vRendered.push({cx,cy,r:Math.max(12,Math.hypot(bw,bh)/2),b});
  }
}

document.getElementById('bev').addEventListener('click', e => {
  const rect = e.target.getBoundingClientRect();
  const mx = (e.clientX-rect.left)*(e.target.width/rect.width);
  const my = (e.clientY-rect.top)*(e.target.height/rect.height);
  let best = null, bd = 999;
  for(const it of vRendered){ const d = Math.hypot(mx-it.cx, my-it.cy); if(d < it.r+8 && d < bd){ best = it; bd = d; } }
  if(!best) return;
  const [cls,tid,x,y,z,l,w,h,rx,ry,rz] = best.b;
  vSelTrack = tid;
  document.getElementById('vBoxInfo').innerHTML = `<strong>${cls} #${tid}</strong> | Tâm: <code>(${x}, ${y}, ${z})m</code> | Kích thước: <code>${l}×${w}×${h}m</code> | Euler: <code>[${rx}, ${ry}, ${rz}]</code> (Yaw ${(rz*180/Math.PI).toFixed(1)}°)`;
  drawViewer();
});

refreshStatus().then(()=>scanNuScenes());
</script>
</body>
</html>
"""


class M43Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, obj: Any, status: int = 200) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, html: str) -> None:
        raw = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self._send_html(UI_HTML)
            return
        if parsed.path == "/api/status":
            self._send_json(_status_payload())
            return
        if parsed.path == "/api/scene":
            qs = parse_qs(parsed.query)
            pid = qs.get("pack", ["default"])[0]
            sid = qs.get("id", ["scene_01_easy"])[0]
            self._send_json(_load_scene_gt(pid, sid))
            return
        if parsed.path == "/api/calibration":
            qs = parse_qs(parsed.query)
            sc = qs.get("scene", ["scene-0103"])[0]
            self._send_json(_load_scene_calibration(sc))
            return
        if parsed.path.startswith("/files/"):
            rel = parsed.path[len("/files/"):]
            target = (REPO_ROOT / rel).resolve()
            if not str(target).startswith(str(REPO_ROOT.resolve())) or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            ctype, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/grade":
            self._handle_grade_upload()
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}

        if parsed.path == "/api/nuscenes/scan":
            self._send_json(_scan_nuscenes(str(body.get("dataroot", "./data/nuScenes-mini")), str(body.get("version", "v1.0-mini"))))
            return
        if parsed.path == "/api/build_pack_set":
            self._handle_build_pack_set(body)
            return
        if parsed.path == "/api/selftest":
            self._send_json(_run_py(["converter/build_pack.py", "--check-config", "--test-packaging"]))
            return
        if parsed.path == "/api/run_grade_tests":
            self._send_json(_run_py(["qa/t32_grade_student/test_grade_student.py", "--packs", "data_pack/teacher"]))
            return
        if parsed.path.startswith("/api/cvat/"):
            self._handle_cvat_api(parsed.path, body)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Unknown API endpoint")

    def _handle_build_pack_set(self, body: dict[str, Any]) -> None:
        pack_id = _safe_slug(str(body.get("pack_name", "")))
        pack_dir = PACKS_ROOT / pack_id
        # Prevent accidental overwrite if user reused an existing name
        if pack_dir.exists():
            pack_id = f"{pack_id}_{datetime.now().strftime('%H%M%S')}"
            pack_dir = PACKS_ROOT / pack_id
        pack_dir.mkdir(parents=True, exist_ok=True)

        cfg = yaml.safe_load(BASE_CONFIG_PATH.read_text(encoding="utf-8"))
        cfg["paths"]["nuscenes_dataroot"] = str(body.get("dataroot", cfg["paths"]["nuscenes_dataroot"]))
        cfg["paths"]["nuscenes_version"] = str(body.get("version", cfg["paths"]["nuscenes_version"]))
        rel_pack = pack_dir.relative_to(REPO_ROOT).as_posix()
        cfg["paths"]["output_root"] = f"./{rel_pack}"
        cfg["paths"]["student_dir"] = f"./{rel_pack}/student"
        cfg["paths"]["teacher_dir"] = f"./{rel_pack}/teacher"

        cfg["filtering"]["min_lidar_pts"] = max(1, int(body.get("min_lidar_pts", 5)))
        cfg["filtering"]["max_distance_m"] = float(body.get("max_distance_m", 60.0))

        selected = body.get("selected_scenes") or []
        max_kf = max(1, int(body.get("max_keyframes", 40)))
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
            res["stderr"] = (res["stderr"] or "") + (aud["stderr"] or "")
        res["pack_id"] = pack_id
        self._send_json(res)

    def _handle_cvat_api(self, path: str, body: dict[str, Any]) -> None:
        try:
            client = CVATClient(
                base_url=str(body.get("base_url", "http://localhost:8080")),
                username=str(body.get("username", "")),
                password=str(body.get("password", "")),
                timeout=10 if path == "/api/cvat/connect" else 120,
            )
            client.login()

            if path == "/api/cvat/connect":
                self._send_json({"ok": True, "base_url": client.base_url, "username": client.username, "tasks": client.list_tasks()})
                return

            labels = json.loads(LABELS_JSON.read_text(encoding="utf-8"))
            pack_id = str(body.get("pack_id", "default"))
            root = _pack_root(pack_id)
            scene_id = str(body.get("scene_id", "scene_01_easy"))
            stu_zip = root / "student" / f"{scene_id}_student.zip"
            tea_zip = root / "teacher" / f"{scene_id}_teacher.zip"

            if path == "/api/cvat/assign_student":
                if not stu_zip.exists():
                    raise FileNotFoundError(f"Khong thay {stu_zip}.")
                stu_name = str(body.get("student_name", "HocVien")).strip() or "HocVien"
                tname = f"M43-{pack_id}-{scene_id}-{stu_name}"
                task = client.create_task(tname, labels)
                tid = int(task["id"])
                up = client.upload_student_zip(tid, stu_zip)
                self._send_json({"ok": True, "task_id": tid, "task_name": tname, "url": up["url"], "tasks": client.list_tasks()})
                return

            if path == "/api/cvat/create_teacher":
                if not stu_zip.exists() or not tea_zip.exists():
                    raise FileNotFoundError(f"Khong thay du student/teacher ZIP trong {root}.")
                tname = f"M43-ANSWER-{pack_id}-{scene_id}"
                task = client.create_task(tname, labels)
                tid = int(task["id"])
                up = client.upload_student_zip(tid, stu_zip)
                client.upload_teacher_annotations(tid, tea_zip, fmt="Datumaro 3D 1.0")
                self._send_json({"ok": True, "task_id": tid, "task_name": tname, "url": up["url"], "tasks": client.list_tasks()})
                return

            if path == "/api/cvat/grade_task":
                tid = int(body["task_id"])
                if not tea_zip.exists():
                    raise FileNotFoundError(f"Khong thay {tea_zip}.")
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
                self._send_json(res)
                return

            self._send_json({"ok": False, "error": f"Unknown CVAT endpoint: {path}"}, 404)
        except Exception as exc:
            self._send_json({"ok": False, "error": str(exc)}, 200)

    def _handle_grade_upload(self) -> None:
        ctype = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in ctype:
            self._send_json({"ok": False, "returncode": 1, "stderr": "Expected multipart/form-data"}, 400)
            return
        boundary = ctype.split("boundary=")[-1].strip().strip('"').encode("utf-8")
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        parts = raw.split(b"--" + boundary)
        fields: dict[str, str] = {}
        file_name, file_bytes = "student_upload.zip", b""
        for part in parts:
            if b"\r\n\r\n" not in part:
                continue
            head_raw, content = part.split(b"\r\n\r\n", 1)
            if content.endswith(b"\r\n"):
                content = content[:-2]
            head = head_raw.decode("utf-8", errors="replace")
            if 'name="student_file"' in head:
                if 'filename="' in head:
                    file_name = Path(head.split('filename="', 1)[1].split('"', 1)[0]).name or file_name
                file_bytes = content
            else:
                for fn in ("pack_id", "teacher_zip", "only_annotated"):
                    if f'name="{fn}"' in head:
                        fields[fn] = content.decode("utf-8", errors="replace").strip()
        if not file_bytes:
            self._send_json({"ok": False, "returncode": 1, "stderr": "No student file uploaded"}, 400)
            return

        GRADING_OUT.mkdir(parents=True, exist_ok=True)
        run_dir = Path(tempfile.mkdtemp(prefix="run_", dir=str(GRADING_OUT)))
        stu_path = run_dir / file_name
        stu_path.write_bytes(file_bytes)
        root = _pack_root(fields.get("pack_id", "default"))
        teacher_zip = root / "teacher" / Path(fields.get("teacher_zip", "scene_01_easy_teacher.zip")).name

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
        self._send_json(res)


def main() -> int:
    parser = argparse.ArgumentParser(description="M43 Studio — Real local web tool for M43 3D Teaching Pack")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), M43Handler)
    url = f"http://{args.host}:{args.port}"
    print(f"[M43 Studio] Running at {url} (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[M43 Studio] Stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
