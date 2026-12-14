"""Universal LiDAR + 6-camera 3D environment reconstruction for BoxCoach3D (v4).

Works for any dataset (nuScenes, Data-VF 6-cam, CARLA/KITTI, or newly uploaded packs)
without hardcoding any scene ID. Pure geometric processing only — never uses AI/ML,
never invents annotations, and never modifies read-only packs or grading outputs.

Outputs compact, fast-decoding cached JSON stored under Studio state (`studio_state/env_cache/`):
  - capabilities: auto-detected sensor/data availability + Vietnamese fidelity notice
  - world: continuous merged static environment (when ego poses are continuous)
  - frames: per-frame static environment (for discrete/non-continuous frames)
Each environment slice contains:
  - roadPolys: hole-free, Chaikin-smoothed drivable road polygons [[[x,z],...], [hole...]]
  - terrain: compact smooth height + 6-camera road RGB field for seamless terrain following
  - structures: street-aligned (`minAreaRect` oriented) 3D buildings, walls, trees, and poles
    with strict road & dynamic-vehicle clearance (zero ghost blocks or blocks over vehicles)
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import zipfile
from pathlib import Path
from threading import Lock
from typing import Any

import cv2
import numpy as np
from pyquaternion import Quaternion

from converter.adapters.lidar_geometry import ground_plane, read_pcd_bytes

_CACHE_VER = "v4"
_BUILD_LOCK = Lock()


def _normalize_own_calib(root: Path, sid: str, own_calib: dict[str, Any] | None) -> dict[str, Any]:
    """Read raw calib/<sid>.json or convert _pack_calib tuple format into {cameras: {...}, timestamps: [...]}."""
    cal_p = root / "calib" / f"{sid}.json"
    if cal_p.is_file():
        try:
            raw = json.loads(cal_p.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and raw.get("cameras"):
                return raw
        except (OSError, ValueError):
            pass
    if isinstance(own_calib, dict):
        if own_calib.get("cameras"):
            return own_calib
        cams = {}
        for k, v in own_calib.items():
            slot = k.rsplit(".", 1)[0]
            if isinstance(v, (tuple, list)) and len(v) >= 5:
                cams[slot] = {"R": v[0], "t": v[1], "K": v[2], "width": int(v[3]), "height": int(v[4])}
            elif isinstance(v, dict) and "R" in v and "K" in v:
                cams[slot] = v
        if cams:
            return {"cameras": cams}
    return {}


def _voxel_downsample_with_idx(pts: np.ndarray, size: float) -> tuple[np.ndarray, np.ndarray]:
    if len(pts) == 0:
        return pts, np.empty(0, dtype=np.int64)
    key = np.floor(pts / size).astype(np.int64)
    _, idx = np.unique(key, axis=0, return_index=True)
    return pts[idx], idx


def _load_nusc_cameras(nusc: Any, sample_token: str, img_root: Path, fid: str) -> dict[str, dict[str, Any]]:
    """Build {slot: {R, t, K, orig_w, orig_h, img_path}} in LIDAR_TOP frame for one nuScenes sample."""
    out: dict[str, dict[str, Any]] = {}
    if nusc is None or not sample_token:
        return out
    try:
        sample = nusc.get("sample", sample_token)
        lidar_sd = nusc.get("sample_data", sample["data"]["LIDAR_TOP"])
        lidar_cs = nusc.get("calibrated_sensor", lidar_sd["calibrated_sensor_token"])
        lidar_ep = nusc.get("ego_pose", lidar_sd["ego_pose_token"])
        R_l2e = Quaternion(lidar_cs["rotation"]).rotation_matrix
        t_l2e = np.asarray(lidar_cs["translation"], dtype=np.float64)
        R_e2g = Quaternion(lidar_ep["rotation"]).rotation_matrix
        t_e2g = np.asarray(lidar_ep["translation"], dtype=np.float64)
        for slot in ("CAM_FRONT", "CAM_FRONT_RIGHT", "CAM_BACK_RIGHT", "CAM_BACK", "CAM_BACK_LEFT", "CAM_FRONT_LEFT"):
            tok = sample["data"].get(slot)
            if not tok:
                continue
            img_p = img_root / fid / f"{slot}.jpg"
            if not img_p.is_file():
                continue
            cam_sd = nusc.get("sample_data", tok)
            cam_cs = nusc.get("calibrated_sensor", cam_sd["calibrated_sensor_token"])
            cam_ep = nusc.get("ego_pose", cam_sd["ego_pose_token"])
            R_c2e = Quaternion(cam_cs["rotation"]).rotation_matrix
            t_c2e = np.asarray(cam_cs["translation"], dtype=np.float64)
            R_ce2g = Quaternion(cam_ep["rotation"]).rotation_matrix
            t_ce2g = np.asarray(cam_ep["translation"], dtype=np.float64)
            R_l2g = R_e2g @ R_l2e
            t_l2g = R_e2g @ t_l2e + t_e2g
            R_g2c = R_c2e.T @ R_ce2g.T
            R_l2c = R_g2c @ R_l2g
            t_l2c = R_g2c @ (t_l2g - t_ce2g) - R_c2e.T @ t_c2e
            K = np.asarray(cam_cs["camera_intrinsic"], dtype=np.float64)
            out[slot] = {
                "R": R_l2c,
                "t": t_l2c,
                "K": K,
                "img_path": img_p,
                "orig_w": int(cam_sd.get("width") or 1600),
                "orig_h": int(cam_sd.get("height") or 900),
            }
    except Exception:
        return {}
    return out


def _load_own_cameras(cal_cameras: dict[str, Any], img_root: Path, fid: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for slot, c in (cal_cameras or {}).items():
        img_p = img_root / fid / f"{slot}.jpg"
        if not img_p.is_file():
            img_p = img_root / fid / f"{slot}.png"
        if not img_p.is_file():
            continue
        try:
            out[slot] = {
                "R": np.asarray(c["R"], dtype=np.float64),
                "t": np.asarray(c["t"], dtype=np.float64),
                "K": np.asarray(c["K"], dtype=np.float64),
                "img_path": img_p,
                "orig_w": int(c.get("width") or 0),
                "orig_h": int(c.get("height") or 0),
            }
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _color_points_from_cameras(pts_lidar: np.ndarray, h_ground: np.ndarray,
                               cameras: dict[str, dict[str, Any]]) -> tuple[np.ndarray, np.ndarray]:
    """Project LiDAR points into available cameras; returns (rgb uint8[N,3], colored bool[N])."""
    from PIL import Image

    n = len(pts_lidar)
    rgb = np.zeros((n, 3), dtype=np.uint8)
    got = np.zeros(n, dtype=bool)
    if n == 0:
        return rgb, got
    best_center = np.full(n, np.inf, dtype=np.float64)
    for c in cameras.values():
        try:
            with Image.open(c["img_path"]) as im_raw:
                im = np.asarray(im_raw.convert("RGB"))
        except OSError:
            continue
        ih, iw = im.shape[:2]
        K = c["K"].copy()
        if c.get("orig_w") and c["orig_w"] != iw:
            K[0] *= iw / c["orig_w"]
        if c.get("orig_h") and c["orig_h"] != ih:
            K[1] *= ih / c["orig_h"]
        pc = pts_lidar @ c["R"].T + c["t"]
        z = pc[:, 2]
        uv = pc @ K.T
        with np.errstate(divide="ignore", invalid="ignore"):
            u = uv[:, 0] / z
            v = uv[:, 1] / z
        ok = (z > 0.6) & (u >= 0) & (u < iw - 1) & (v >= 0) & (v < ih - 1)
        cu = np.abs(u - iw * 0.5) / max(1.0, iw)
        better = ok & (cu < best_center)
        if np.any(better):
            rgb[better] = im[v[better].astype(np.int32), u[better].astype(np.int32)]
            best_center[better] = cu[better]
            got |= better
    g = np.clip(95 + h_ground * 22, 65, 195).astype(np.uint8)
    rgb[~got, 0] = g[~got]
    rgb[~got, 1] = np.clip(g[~got].astype(int) + 3, 0, 255).astype(np.uint8)
    rgb[~got, 2] = np.clip(g[~got].astype(int) + 7, 0, 255).astype(np.uint8)
    return rgb, got


def _filter_points_outside_boxes_world(wx: np.ndarray, wz: np.ndarray, wy: np.ndarray,
                                       boxes_world: list[list[Any]],
                                       pad_extra: float = 0.65) -> np.ndarray:
    """Keep points outside all labeled boxes (leaving ground points y < 0.10 intact so road has no holes!)."""
    n = len(wx)
    keep = np.ones(n, dtype=bool)
    if n == 0 or not boxes_world:
        return keep
    above_ground = wy >= 0.10
    for b in boxes_world:
        if not b or len(b) < 8:
            continue
        bx, bz, yaw, length, width = float(b[2]), float(b[3]), float(b[4]), float(b[5]), float(b[6])
        pad_l = length * 0.5 + pad_extra
        pad_w = width * 0.5 + pad_extra
        dx = wx - bx
        dz = wz - bz
        r2 = dx * dx + dz * dz
        rmax = math.hypot(pad_l, pad_w)
        cand = np.flatnonzero(keep & above_ground & (r2 <= rmax * rmax))
        if not len(cand):
            continue
        c, s = math.cos(-yaw), math.sin(-yaw)
        lx = dx[cand] * c - dz[cand] * s
        lz = dx[cand] * s + dz[cand] * c
        inside = (np.abs(lx) <= pad_w) & (np.abs(lz) <= pad_l)
        if np.any(inside):
            keep[cand[inside]] = False
    return keep


def _chaikin_smooth_closed(pts: np.ndarray, passes: int = 2) -> np.ndarray:
    """Smooth jagged grid contour corners while preserving exact macro geometry."""
    out = pts.astype(np.float64)
    for _ in range(passes):
        if len(out) < 4:
            break
        nxt = np.roll(out, -1, axis=0)
        q = 0.75 * out + 0.25 * nxt
        r = 0.25 * out + 0.75 * nxt
        inter = np.empty((len(out) * 2, 2), dtype=np.float64)
        inter[0::2] = q
        inter[1::2] = r
        out = inter
    return out


def _extract_smooth_road_polygons(mask: np.ndarray, x_min: float, z_min: float, cell: float,
                                  min_outer_m2: float = 18.0, min_hole_m2: float = 48.0) -> list[list[list[list[float]]]]:
    """Extract smooth, hole-cleaned drivable road polygons in Studio world [X, Z] coordinates."""
    # Mild Gaussian blur on binary mask before contouring removes staircase pixelation
    smooth_u8 = (cv2.GaussianBlur(mask.astype(np.float32), (5, 5), 0.95) >= 0.45).astype(np.uint8)
    contours, tree = cv2.findContours(smooth_u8, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if tree is None:
        return []

    def to_world_ring(cnt: np.ndarray) -> list[list[float]]:
        eps = max(0.35, 0.28 / max(0.1, cell))
        approx = cv2.approxPolyDP(cnt, eps, True).reshape(-1, 2).astype(np.float64)
        if len(approx) < 3:
            return []
        world_pts = np.c_[x_min + (approx[:, 0] + 0.5) * cell, z_min + (approx[:, 1] + 0.5) * cell]
        smoothed = _chaikin_smooth_closed(world_pts, passes=2)
        # Light post-decimation to keep vertex count compact while silky-smooth
        if len(smoothed) > 160:
            step = max(1, len(smoothed) // 140)
            smoothed = smoothed[::step]
        return np.round(smoothed, 2).tolist()

    min_outer_px = min_outer_m2 / (cell * cell)
    min_hole_px = min_hole_m2 / (cell * cell)
    polys: dict[int, list[list[list[float]]]] = {}
    for i, c in enumerate(contours):
        if tree[0, i, 3] < 0 and cv2.contourArea(c) >= min_outer_px:
            ring = to_world_ring(c)
            if len(ring) >= 3:
                polys[i] = [ring]
    for i, c in enumerate(contours):
        par = int(tree[0, i, 3])
        # Only keep large real traffic islands/medians (>= 48 m²); fill all vehicle-shadow holes!
        if par in polys and cv2.contourArea(c) >= min_hole_px:
            hole = to_world_ring(c)
            if len(hole) >= 3:
                polys[par].append(hole)
    return list(polys.values())


def _rasterize_prior_roads(road_polys: list[Any] | None, x_min: float, z_min: float,
                           cell: float, rows: int, cols: int) -> np.ndarray:
    """Rasterize prior measured road polygons (from lidar_geometry or map) onto the grid."""
    out = np.zeros((rows, cols), dtype=np.uint8)
    if not road_polys:
        return out
    for poly in road_polys:
        if not isinstance(poly, list) or not poly:
            continue
        outer = poly[0]
        if not isinstance(outer, list) or len(outer) < 3:
            continue
        pts = np.round((np.asarray(outer, dtype=np.float64) - [x_min, z_min]) / cell - 0.5).astype(np.int32)
        cv2.fillPoly(out, [pts], 1)
        for hole in poly[1:]:
            if isinstance(hole, list) and len(hole) >= 3:
                hpts = np.round((np.asarray(hole, dtype=np.float64) - [x_min, z_min]) / cell - 0.5).astype(np.int32)
                cv2.fillPoly(out, [hpts], 0)
    return out


def _inpaint_scalar_grid(val_grid: np.ndarray, weight_grid: np.ndarray, default_val: float = 0.0) -> np.ndarray:
    """Multi-scale normalized convolution so every cell has smooth, continuous interpolation."""
    w = weight_grid.astype(np.float32)
    v = (val_grid * w).astype(np.float32)
    n1 = cv2.GaussianBlur(v, (7, 7), 1.4)
    d1 = cv2.GaussianBlur(w, (7, 7), 1.4)
    n2 = cv2.GaussianBlur(v, (25, 25), 5.5)
    d2 = cv2.GaussianBlur(w, (25, 25), 5.5)
    n3 = cv2.GaussianBlur(v, (61, 61), 14.0)
    d3 = cv2.GaussianBlur(w, (61, 61), 14.0)
    out = np.full_like(val_grid, default_val, dtype=np.float32)
    m3 = d3 > 1e-5
    out[m3] = n3[m3] / np.maximum(d3[m3], 1e-5)
    m2 = d2 > 2e-3
    out[m2] = n2[m2] / np.maximum(d2[m2], 1e-5)
    m1 = d1 > 0.04
    out[m1] = n1[m1] / np.maximum(d1[m1], 1e-5)
    return out


def _build_env_from_world_points(wx: np.ndarray, wy: np.ndarray, wz: np.ndarray,
                                 rgb: np.ndarray, colored: np.ndarray,
                                 frame_id_arr: np.ndarray | None,
                                 ego_xy: np.ndarray,
                                 all_boxes: list[list[Any]] | None = None,
                                 prior_roads: list[Any] | None = None,
                                 multi_frame: bool = False) -> dict[str, Any]:
    """Reconstruct complete hole-free road polygons, terrain field, and street-aligned 3D structures."""
    if len(wx) < 40 and not prior_roads:
        return {"roadPolys": [], "terrain": None, "structures": []}

    # Strip all dynamic/labeled object points above ground (keeping ground y < 0.10 intact)
    if all_boxes:
        keep_pts = _filter_points_outside_boxes_world(wx, wz, wy, all_boxes, pad_extra=0.68)
        wx, wy, wz = wx[keep_pts], wy[keep_pts], wz[keep_pts]
        rgb, colored = rgb[keep_pts], colored[keep_pts]
        if frame_id_arr is not None:
            frame_id_arr = frame_id_arr[keep_pts]

    if len(wx) < 30 and not prior_roads:
        return {"roadPolys": [], "terrain": None, "structures": []}

    pad = 48.0 if not multi_frame else 54.0
    if len(wx) >= 30:
        x_min = max(float(np.percentile(wx, 0.5)) - 2.0, float(ego_xy[:, 0].min()) - pad)
        x_max = min(float(np.percentile(wx, 99.5)) + 2.0, float(ego_xy[:, 0].max()) + pad)
        z_min = max(float(np.percentile(wz, 0.5)) - 2.0, float(ego_xy[:, 1].min()) - pad)
        z_max = min(float(np.percentile(wz, 99.5)) + 2.0, float(ego_xy[:, 1].max()) + pad)
    else:
        x_min, x_max = float(ego_xy[:, 0].min()) - pad, float(ego_xy[:, 0].max()) + pad
        z_min, z_max = float(ego_xy[:, 1].min()) - pad, float(ego_xy[:, 1].max()) + pad

    cell = 0.55
    cols = int(math.ceil((x_max - x_min) / cell))
    rows = int(math.ceil((z_max - z_min) / cell))
    max_dim = 360
    if max(cols, rows) > max_dim:
        scale = max(cols, rows) / max_dim
        cell = round(cell * scale, 3)
        cols = int(math.ceil((x_max - x_min) / cell))
        rows = int(math.ceil((z_max - z_min) / cell))
    cols = max(12, min(cols, max_dim))
    rows = max(12, min(rows, max_dim))

    ix = np.floor((wx - x_min) / cell).astype(np.int32)
    iz = np.floor((wz - z_min) / cell).astype(np.int32)
    in_b = (ix >= 0) & (ix < cols) & (iz >= 0) & (iz < rows)
    ix_b, iz_b, wy_b, rgb_b, col_b = ix[in_b], iz[in_b], wy[in_b], rgb[in_b], colored[in_b]
    wx_b, wz_b = wx[in_b], wz[in_b]
    fid_b = frame_id_arr[in_b] if frame_id_arr is not None else None
    ncells = rows * cols

    # --- 1. Complete, Hole-Free Drivable Road Mask ---
    # Minimum height per cell: road is near 0m; curbs/walls have min_h >= 0.14m;
    # ring gaps & vehicle occlusion shadows have NO points (inf) -> filled by closing, clamped by barriers!
    flat_all = iz_b * cols + ix_b
    min_h = np.full(ncells, np.inf, dtype=np.float32)
    if len(flat_all):
        np.minimum.at(min_h, flat_all, wy_b)
    min_h_2d = min_h.reshape(rows, cols)

    # Barriers: cells whose lowest measured static points sit at curb/wall height (not overhanging trees)
    low_obs_pts = (wy_b >= 0.14) & (wy_b <= 1.85)
    obs_cnt = np.bincount(iz_b[low_obs_pts] * cols + ix_b[low_obs_pts], minlength=ncells).reshape(rows, cols)
    barrier_mask = (min_h_2d >= 0.13) & (min_h_2d < 1.85) & (obs_cnt >= (3 if multi_frame else 2))

    road_seed = ((min_h_2d > -0.45) & (min_h_2d < 0.13)).astype(np.uint8)
    # Guaranteed drivable footprint along ego trajectory & directly under labeled road vehicles
    if len(ego_xy) >= 2:
        pts_px = np.round(np.c_[(ego_xy[:, 0] - x_min) / cell, (ego_xy[:, 1] - z_min) / cell]).astype(np.int32)
        cv2.polylines(road_seed, [pts_px.reshape(-1, 1, 2)], False, 1, thickness=max(4, int(round(4.4 / cell))))
    elif len(ego_xy) == 1:
        cx_i = int(np.clip(round((ego_xy[0, 0] - x_min) / cell), 0, cols - 1))
        cz_i = int(np.clip(round((ego_xy[0, 1] - z_min) / cell), 0, rows - 1))
        cv2.circle(road_seed, (cx_i, cz_i), max(4, int(round(3.8 / cell))), 1, -1)

    road_classes = {"car", "suv", "truck", "bus", "motorcycle", "bicycle", "construction_vehicle", "trailer"}
    for b in (all_boxes or []):
        if b and len(b) >= 7 and b[0] in road_classes:
            bx_i = int(round((float(b[2]) - x_min) / cell))
            bz_i = int(round((float(b[3]) - z_min) / cell))
            if 0 <= bx_i < cols and 0 <= bz_i < rows and not barrier_mask[bz_i, bx_i]:
                rad_px = max(2, int(round(min(float(b[5]), float(b[6])) * 0.45 / cell)))
                cv2.circle(road_seed, (bx_i, bz_i), rad_px, 1, -1)

    # Bridge concentric LiDAR scan-ring gaps (up to ~6.5 m) and vehicle shadows, strictly clamped by real barriers
    close_r = max(5, int(round((6.6 if not multi_frame else 5.6) / cell)))
    if close_r % 2 == 0:
        close_r += 1
    k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_r, close_r))
    k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    road_closed = cv2.morphologyEx(road_seed, cv2.MORPH_CLOSE, k_close)
    road_closed[barrier_mask] = 0
    road_closed = cv2.morphologyEx(road_closed, cv2.MORPH_OPEN, k_open)

    # Merge with prior measured road polygons if provided
    prior_mask = _rasterize_prior_roads(prior_roads, x_min, z_min, cell, rows, cols)
    if np.any(prior_mask):
        road_closed = np.maximum(road_closed, prior_mask)
        # Re-ensure ego footprint stays connected
        road_closed = cv2.morphologyEx(road_closed, cv2.MORPH_CLOSE,
                                       cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
        road_closed[barrier_mask & (prior_mask == 0)] = 0

    # Keep main drivable network connected to ego + large observed cross-streets (>= 24 m²)
    num_cc, cc_lab = cv2.connectedComponents(road_closed)
    keep_cc = np.zeros(num_cc, dtype=bool)
    for ex, ez in ego_xy:
        ci = int(np.clip(round((ex - x_min) / cell), 0, cols - 1))
        ri = int(np.clip(round((ez - z_min) / cell), 0, rows - 1))
        if cc_lab[ri, ci] > 0:
            keep_cc[cc_lab[ri, ci]] = True
    areas = np.bincount(cc_lab.ravel(), minlength=num_cc)
    min_island_cells = int(round(24.0 / (cell * cell)))
    keep_cc |= (areas >= min_island_cells)
    keep_cc[0] = False
    road_valid = keep_cc[cc_lab] if np.any(keep_cc) else road_closed.astype(bool)

    # Fill small internal occlusion holes (< 48 m²) inside the road so the surface is 100% solid
    inv = (~road_valid).astype(np.uint8)
    h_num, h_lab = cv2.connectedComponents(inv)
    h_areas = np.bincount(h_lab.ravel(), minlength=h_num)
    border_labs = set(np.unique(h_lab[0, :])) | set(np.unique(h_lab[-1, :])) | set(np.unique(h_lab[:, 0])) | set(np.unique(h_lab[:, -1]))
    max_fill_hole = int(round(48.0 / (cell * cell)))
    for h_id in range(1, h_num):
        if h_id not in border_labs and h_areas[h_id] < max_fill_hole:
            road_valid[h_lab == h_id] = True

    road_polys = _extract_smooth_road_polygons(road_valid, x_min, z_min, cell)

    # --- 2. Compact Smooth Terrain Elevation & 6-Camera Asphalt Tint Grid (~1.6 m step) ---
    t_cell = 1.6
    t_cols = max(8, min(140, int(math.ceil((x_max - x_min) / t_cell))))
    t_rows = max(8, min(140, int(math.ceil((z_max - z_min) / t_cell))))
    t_nc = t_rows * t_cols
    g_pts = (wy_b > -0.55) & (wy_b < 0.18)
    tix = np.clip(np.floor((wx_b[g_pts] - x_min) / t_cell).astype(np.int32), 0, t_cols - 1)
    tiz = np.clip(np.floor((wz_b[g_pts] - z_min) / t_cell).astype(np.int32), 0, t_rows - 1)
    t_flat = tiz * t_cols + tix
    t_cnt = np.bincount(t_flat, minlength=t_nc).astype(np.float32)
    t_ysum = np.bincount(t_flat, weights=wy_b[g_pts], minlength=t_nc).astype(np.float32)
    t_yraw = np.zeros(t_nc, dtype=np.float32)
    t_yraw[t_cnt > 0] = t_ysum[t_cnt > 0] / t_cnt[t_cnt > 0]
    t_ysmooth = np.clip(_inpaint_scalar_grid(t_yraw.reshape(t_rows, t_cols), (t_cnt > 0).reshape(t_rows, t_cols), 0.0), -1.4, 1.4)

    gc_sub = col_b[g_pts]
    t_flat_c = t_flat[gc_sub]
    tc_cnt = np.bincount(t_flat_c, minlength=t_nc).astype(np.float32)
    t_rgb = np.zeros((t_rows, t_cols, 3), dtype=np.uint8)
    # Rich, high-contrast ADAS dark slate-asphalt base blended gently with real 6-cam road hue
    base_asphalt = (66.0, 72.0, 82.0)
    for ch in range(3):
        csum = np.bincount(t_flat_c, weights=rgb_b[g_pts][gc_sub, ch], minlength=t_nc).astype(np.float32)
        craw = np.zeros(t_nc, dtype=np.float32)
        craw[tc_cnt > 0] = csum[tc_cnt > 0] / tc_cnt[tc_cnt > 0]
        c_inp = _inpaint_scalar_grid(craw.reshape(t_rows, t_cols), (tc_cnt > 0).reshape(t_rows, t_cols), base_asphalt[ch])
        # Tame camera overexposure/glare while preserving real warm/cool asphalt tint
        t_rgb[:, :, ch] = np.clip(c_inp * 0.34 + base_asphalt[ch] * 0.66, 48, 132).astype(np.uint8)

    terrain = {
        "x0": round(x_min, 3),
        "z0": round(z_min, 3),
        "cell": round(t_cell, 3),
        "cols": t_cols,
        "rows": t_rows,
        "y_cm": base64.b64encode(np.clip(np.round(t_ysmooth * 100), -32000, 32000).astype("<i2").tobytes()).decode("ascii"),
        "rgb": base64.b64encode(t_rgb.tobytes()).decode("ascii"),
    }

    # --- 3. Street-Aligned 3D Buildings, Walls, Soft Trees & Poles (100% Off-Road & Vehicle-Clear!) ---
    # Strict clearance buffer around road surface (1.45 m) + labeled vehicles so NO block ever sits on road or cars!
    buf_px = max(2, int(round(1.45 / cell)))
    road_clearance = cv2.dilate(road_valid.astype(np.uint8),
                                cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (buf_px * 2 + 1, buf_px * 2 + 1))).astype(bool)

    s_pts_mask = (wy_b >= 0.55) & (wy_b <= 18.0) & (~road_clearance[iz_b, ix_b])
    structures: list[list[Any]] = []
    if np.any(s_pts_mask):
        s_cell = 0.80
        scols = max(10, int(math.ceil((x_max - x_min) / s_cell)))
        srows = max(10, int(math.ceil((z_max - z_min) / s_cell)))
        swx = wx_b[s_pts_mask]
        swz = wz_b[s_pts_mask]
        swy = wy_b[s_pts_mask]
        srgb = rgb_b[s_pts_mask]
        sfid = fid_b[s_pts_mask] if fid_b is not None else None

        six = np.clip(np.floor((swx - x_min) / s_cell).astype(np.int32), 0, scols - 1)
        siz = np.clip(np.floor((swz - z_min) / s_cell).astype(np.int32), 0, srows - 1)
        sflat = siz * scols + six
        snc = srows * scols
        scnt = np.bincount(sflat, minlength=snc)
        symin = np.full(snc, 99.0, dtype=np.float32)
        symax = np.full(snc, -99.0, dtype=np.float32)
        np.minimum.at(symin, sflat, swy)
        np.maximum.at(symax, sflat, swy)

        if multi_frame and sfid is not None and len(sfid):
            f_min = np.full(snc, 999999, dtype=np.int32)
            f_max = np.full(snc, -1, dtype=np.int32)
            np.minimum.at(f_min, sflat, sfid)
            np.maximum.at(f_max, sflat, sfid)
            span_frames = f_max - f_min
            occ = (scnt >= 5) & ((span_frames >= 1) | (symax >= 2.7) | (scnt >= 14))
        else:
            occ = scnt >= 4

        occ_2d = occ.reshape(srows, scols)
        # Connect small facade/wall gaps (0.8m) so walls form clean continuous architectural volumes
        occ_closed = cv2.morphologyEx(occ_2d.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8))
        cc_n, cc_map = cv2.connectedComponents(occ_closed)

        # Map each 3D point back to its connected component ID for exact `minAreaRect` fitting!
        pt_cid = cc_map[siz, six]
        order = np.argsort(pt_cid)
        sorted_cids = pt_cid[order]
        split_idx = np.searchsorted(sorted_cids, np.arange(cc_n + 1))

        raw_structs: list[tuple[float, list[Any]]] = []
        for cid in range(1, cc_n):
            i0, i1 = int(split_idx[cid]), int(split_idx[cid + 1])
            if i1 - i0 < 5:
                continue
            p_idx = order[i0:i1]
            px = swx[p_idx]
            pz = swz[p_idx]
            py = swy[p_idx]
            prgb = srgb[p_idx]

            span_x = float(px.max() - px.min())
            span_z = float(pz.max() - pz.min())
            max_span = max(span_x, span_z)

            # Subdivide very long facades (> 13m) into ~10m architectural wings so curved streets stay accurate
            chunks: list[np.ndarray] = []
            if max_span > 13.0:
                axis_vals = px if span_x >= span_z else pz
                n_bins = max(2, int(math.ceil(max_span / 9.5)))
                edges = np.linspace(float(axis_vals.min()) - 0.01, float(axis_vals.max()) + 0.01, n_bins + 1)
                for bi in range(n_bins):
                    m_sub = (axis_vals >= edges[bi]) & (axis_vals < edges[bi + 1])
                    if int(np.sum(m_sub)) >= 5:
                        chunks.append(np.flatnonzero(m_sub))
            else:
                chunks.append(np.arange(len(px)))

            for ch_idx in chunks:
                cpx, cpz, cpy, cprgb = px[ch_idx], pz[ch_idx], py[ch_idx], prgb[ch_idx]
                h_top = float(np.percentile(cpy, 88))
                h_bot = float(np.percentile(cpy, 12))
                if h_bot > 2.3 and len(cpx) < 14:
                    continue  # Skip isolated overhead wire/leaf noise

                pts_2d = np.c_[cpx, cpz].astype(np.float32)
                (rcx, rcz), (rw, rd), angle_deg = cv2.minAreaRect(pts_2d)
                bw = max(0.38, float(rw))
                bd = max(0.38, float(rd))
                yaw_rad = -math.radians(float(angle_deg))
                # Normalize so bw <= bd (bd = main wall length along local Z, bw = thickness along local X)
                if bw > bd:
                    bw, bd = bd, bw
                    yaw_rad += math.pi * 0.5

                rr = int(np.clip(np.mean(cprgb[:, 0]), 55, 220))
                gg = int(np.clip(np.mean(cprgb[:, 1]), 55, 220))
                bb = int(np.clip(np.mean(cprgb[:, 2]), 55, 220))
                is_green = (gg > rr * 1.05 and gg > bb * 1.06 and gg >= 62)

                y0 = float(t_ysmooth[
                    int(np.clip(round((rcz - z_min) / t_cell), 0, t_rows - 1)),
                    int(np.clip(round((rcx - x_min) / t_cell), 0, t_cols - 1)),
                ])
                h_val = max(0.65, min(16.0, h_top - max(0.0, y0)))

                # Reject unlabeled parked-car-sized low clusters near roads/parking lots!
                area_m2 = bw * bd
                if not is_green and h_val < 2.35 and area_m2 < 15.5 and bd < 6.2:
                    if bd < 2.2 or bw > 1.15:
                        continue

                # Classify: 3 = pole/streetlight, 2 = tree/foliage, 1 = building volume, 0 = wall/barrier
                if max(bw, bd) <= 1.35 and h_val >= 2.3 and not is_green:
                    kind = 3
                    bw = bd = 0.22
                elif is_green and h_val >= 1.65:
                    kind = 2
                    # Split wide green hedgerows/canopies into individual natural trees (~3.6m spacing)
                    n_trees = max(1, min(4, int(round(bd / 3.8))))
                    if n_trees > 1:
                        dir_x, dir_z = -math.sin(yaw_rad), -math.cos(yaw_rad)
                        for ti in range(n_trees):
                            off = ((ti + 0.5) / n_trees - 0.5) * bd * 0.84
                            tx, tz = rcx + dir_x * off, rcz + dir_z * off
                            tw = max(1.8, min(4.2, max(bw, bd / n_trees) * 1.05))
                            dist2 = float(np.min((ego_xy[:, 0] - tx) ** 2 + (ego_xy[:, 1] - tz) ** 2))
                            raw_structs.append((dist2, [
                                round(tx, 2), round(tz, 2), round(tw, 2), round(tw, 2),
                                round(y0, 2), round(min(8.5, max(2.4, h_val)), 2),
                                round((ti * 1.1) % 6.28, 3), rr, gg, bb, 2
                            ]))
                        continue
                    bw = bd = max(1.9, min(4.6, (bw + bd) * 0.55))
                    h_val = min(8.8, max(2.4, h_val))
                elif h_val >= 2.45 and bd >= 2.4:
                    kind = 1
                    # Give single-sided LiDAR building facades realistic architectural depth AWAY from the road!
                    target_depth = max(bw, min(7.5, max(3.6, bd * 0.42)))
                    if target_depth > bw + 0.25:
                        push = (target_depth - bw) * 0.5
                        nearest_idx = int(np.argmin((ego_xy[:, 0] - rcx) ** 2 + (ego_xy[:, 1] - rcz) ** 2))
                        vx = rcx - float(ego_xy[nearest_idx, 0])
                        vz = rcz - float(ego_xy[nearest_idx, 1])
                        # Local X axis of rotated box in Three.js (`rotation.y = yaw_rad`): (cos(yaw), -sin(yaw))
                        nx, nz = math.cos(yaw_rad), -math.sin(yaw_rad)
                        if vx * nx + vz * nz < 0:
                            nx, nz = -nx, -nz
                        rcx += nx * push
                        rcz += nz * push
                        bw = target_depth
                else:
                    if bd < 1.8:
                        continue  # Skip tiny low clutter boxes
                    kind = 0
                    bw = min(bw, 0.75)
                    h_val = min(h_val, 1.95)

                dist2 = float(np.min((ego_xy[:, 0] - rcx) ** 2 + (ego_xy[:, 1] - rcz) ** 2))
                raw_structs.append((dist2, [
                    round(float(rcx), 2), round(float(rcz), 2),
                    round(float(bw), 2), round(float(bd), 2),
                    round(float(y0), 2), round(float(h_val), 2),
                    round(float(yaw_rad), 4), rr, gg, bb, kind
                ]))

        raw_structs.sort(key=lambda item: item[0])
        structures = [item[1] for item in raw_structs[:280]]

    return {"roadPolys": road_polys, "terrain": terrain, "structures": structures}


def inspect_capabilities(root: Path, sid: str, drive: dict[str, Any],
                         nusc: Any = None, tokens: list[str] | None = None,
                         own_geo: dict[str, Any] | None = None,
                         own_calib: dict[str, Any] | None = None) -> dict[str, Any]:
    """Automatically inspect any dataset and determine the honest 3D reconstruction level."""
    student_zip = root / "student" / f"{sid}_student.zip"
    has_lidar = False
    lidar_frames = 0
    if student_zip.is_file():
        try:
            with zipfile.ZipFile(student_zip) as zf:
                lidar_frames = sum(1 for n in zf.namelist() if n.startswith("pointcloud/") and n.endswith(".pcd"))
                has_lidar = lidar_frames > 0
        except (OSError, zipfile.BadZipFile):
            has_lidar = False

    norm_cal = _normalize_own_calib(root, sid, own_calib)
    frames = drive.get("frames") or []
    cam_counts = [len(f.get("cams") or []) for f in frames]
    camera_count = max(cam_counts) if cam_counts else 0
    has_cameras = camera_count > 0
    has_calibration = bool((nusc is not None and tokens) or (norm_cal and norm_cal.get("cameras")))
    has_ego_pose = not bool(drive.get("localOnly")) and len(drive.get("path") or []) >= 2
    has_timestamps = bool((nusc is not None and tokens) or (own_geo and own_geo.get("timestamps_s"))
                          or (norm_cal and norm_cal.get("timestamps")))
    all_boxes = [b for f in frames for k in ("ref", "cmp") for b in (f.get(k) or [])]
    has_boxes = len(all_boxes) > 0
    has_track_ids = any(b[1] is not None and b[1] != -1 for b in all_boxes)
    continuous = has_ego_pose

    if has_lidar and continuous:
        rec_mode = "map_plus_lidar" if drive.get("roadSource") == "map" else "static_mesh"
    elif has_lidar:
        rec_mode = "per_frame_mesh"
    elif drive.get("roads"):
        rec_mode = "map_only"
    else:
        rec_mode = "neutral_plane"

    missing = []
    if not has_lidar:
        missing.append("dữ liệu LiDAR")
    if not has_cameras:
        missing.append("ảnh camera")
    if not has_calibration:
        missing.append("hiệu chuẩn camera")
    if not continuous:
        missing.append("hành trình ego liên tục (khung rời)")
    if not has_track_ids and has_boxes:
        missing.append("Track ID liên khung")

    if rec_mode == "static_mesh":
        notice = (f"Mặt đường liền mạch, vỉa hè và công trình tĩnh dựng từ LiDAR + {camera_count} camera "
                  "(đã lọc bóng ma vật thể động)." if has_cameras and has_calibration
                  else "Mặt đường liền mạch, vỉa hè và công trình tĩnh dựng từ hình học LiDAR.")
    elif rec_mode == "map_plus_lidar":
        notice = f"Kết hợp bản đồ mặt đường chuẩn với công trình và vật thể tĩnh đo từ LiDAR + {camera_count} camera."
    elif rec_mode == "per_frame_mesh":
        notice = (f"Bộ đề khung rời ({len(frames)} khung độc lập): dựng mặt đường liền mạch & cảnh tĩnh riêng cho từng khung "
                  f"từ LiDAR + {camera_count} camera." if has_cameras and has_calibration
                  else f"Bộ đề khung rời ({len(frames)} khung độc lập): dựng mặt đường & cảnh tĩnh từng khung từ LiDAR.")
    elif rec_mode == "map_only":
        notice = "Chỉ có bản đồ mặt đường (thiếu LiDAR để dựng công trình/địa hình chi tiết)."
    else:
        notice = "Thiếu LiDAR và bản đồ nền: hiển thị mặt phẳng mô phỏng trung tính theo hệ tọa độ cục bộ."

    if missing and rec_mode not in ("static_mesh", "map_plus_lidar", "per_frame_mesh"):
        notice += " Thiếu: " + ", ".join(missing) + "."

    return {
        "hasLidar": has_lidar,
        "lidarFrames": lidar_frames,
        "hasCameras": has_cameras,
        "cameraCount": camera_count,
        "hasCalibration": has_calibration,
        "hasEgoPose": has_ego_pose,
        "hasTimestamps": has_timestamps,
        "hasBoxes": has_boxes,
        "hasTrackIds": has_track_ids,
        "continuous": continuous,
        "reconstructionMode": rec_mode,
        "missing": missing,
        "notice": notice,
    }


def _cache_key(root: Path, sid: str, continuous: bool, has_nusc: bool, box_sig: int = 0) -> str:
    student_zip = root / "student" / f"{sid}_student.zip"
    stat = student_zip.stat() if student_zip.is_file() else None
    raw = f"{_CACHE_VER}|{root.resolve()}|{sid}|{continuous}|{has_nusc}|{box_sig}|{stat.st_size if stat else 0}|{stat.st_mtime_ns if stat else 0}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def build_or_load_environment(root: Path, sid: str, drive: dict[str, Any],
                              cache_root: Path,
                              nusc: Any = None, tokens: list[str] | None = None,
                              own_geo: dict[str, Any] | None = None,
                              own_calib: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build or load cached 3D static environment mesh for any pack/scene (never writes to official packs)."""
    norm_cal = _normalize_own_calib(root, sid, own_calib)
    caps = inspect_capabilities(root, sid, drive, nusc=nusc, tokens=tokens, own_geo=own_geo, own_calib=norm_cal)
    student_zip = root / "student" / f"{sid}_student.zip"
    if not caps["hasLidar"] or not student_zip.is_file():
        return {"capabilities": caps, "world": None, "frames": None}

    cache_dir = Path(cache_root) / "env_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    frames = drive.get("frames") or []
    box_sig = sum(len(f.get("ref") or []) + len(f.get("cmp") or []) for f in frames)
    key = _cache_key(root, sid, caps["continuous"], bool(nusc and tokens), box_sig)
    cache_file = cache_dir / f"{sid}_{key}.json"

    with _BUILD_LOCK:
        if cache_file.is_file():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if cached.get("ver") == _CACHE_VER:
                    cached["capabilities"] = caps
                    return cached
            except (OSError, ValueError):
                pass

        img_root = root / "student" / sid / "related_images" / "default"
        if not img_root.is_dir():
            alt = root / "teacher" / sid / "related_images" / "default"
            if alt.is_dir():
                img_root = alt

        flip = np.diag([1.0, -1.0, 1.0])
        transforms: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        if nusc is not None and tokens and len(tokens) >= len(frames) and caps["continuous"]:
            try:
                first_s = nusc.get("sample", tokens[0])
                l0 = nusc.get("sample_data", first_s["data"]["LIDAR_TOP"])
                p0 = nusc.get("ego_pose", l0["ego_pose_token"])
                base = np.asarray(p0["translation"], dtype=float)
                init_R = Quaternion(p0["rotation"]).rotation_matrix
                ang = math.atan2(init_R[1, 0], init_R[0, 0])
                s_a, c_a = math.sin(ang), math.cos(ang)
                tf_m = np.array([[s_a, -c_a, 0], [-c_a, -s_a, 0], [0, 0, 1.0]])
                for idx, f in enumerate(frames):
                    smp = nusc.get("sample", tokens[idx])
                    lsd = nusc.get("sample_data", smp["data"]["LIDAR_TOP"])
                    ep = nusc.get("ego_pose", lsd["ego_pose_token"])
                    cs = nusc.get("calibrated_sensor", lsd["calibrated_sensor_token"])
                    loc = tf_m @ (np.asarray(ep["translation"], dtype=float) - base)
                    orient = tf_m @ Quaternion(ep["rotation"]).rotation_matrix
                    orig = loc + orient @ np.asarray(cs["translation"], dtype=float)
                    mat = orient @ Quaternion(cs["rotation"]).rotation_matrix
                    transforms[f["id"]] = (orig, mat)
            except Exception:
                transforms = {}
        elif own_geo and own_geo.get("continuous") and own_geo.get("poses") and own_geo.get("frames"):
            fmap = {fid: np.asarray(T, dtype=float) for fid, T in zip(own_geo["frames"], own_geo["poses"])}
            for f in frames:
                if f["id"] in fmap:
                    T = fmap[f["id"]]
                    transforms[f["id"]] = (flip @ T[:3, 3], flip @ T[:3, :3])

        cal_cams = (norm_cal or {}).get("cameras") or {}
        result: dict[str, Any] = {"ver": _CACHE_VER, "capabilities": caps, "world": None, "frames": None}

        try:
            with zipfile.ZipFile(student_zip) as zf:
                pcd_map = {Path(n).stem: n for n in zf.namelist() if n.startswith("pointcloud/") and n.endswith(".pcd")}
                if caps["continuous"] and transforms:
                    # Collect ALL labeled boxes across the entire continuous sequence for 100% ghost-free static geometry
                    all_seq_boxes = [b for f in frames for k in ("ref", "cmp") for b in (f.get(k) or [])]
                    stride = max(1, len(frames) // 24)
                    pick_indices = list(range(0, len(frames), stride))
                    if (len(frames) - 1) not in pick_indices:
                        pick_indices.append(len(frames) - 1)
                    wx_l, wy_l, wz_l, rgb_l, col_l, fid_l = [], [], [], [], [], []
                    ego_pts = [[float(transforms[f["id"]][0][0]), float(transforms[f["id"]][0][1])]
                               for f in frames if f["id"] in transforms]
                    for fi in pick_indices:
                        f = frames[fi]
                        fid = f["id"]
                        if fid not in pcd_map or fid not in transforms:
                            continue
                        origin, mat = transforms[fid]
                        raw = zf.read(pcd_map[fid])
                        pts = read_pcd_bytes(raw)
                        r = np.hypot(pts[:, 0], pts[:, 1])
                        pts = pts[(r > 2.3) & (r < 48.0)]
                        pts, _ = _voxel_downsample_with_idx(pts, 0.24)
                        if len(pts) < 40:
                            continue
                        nrm, d_plane = ground_plane(pts)
                        h = pts @ nrm + d_plane
                        keep_h = (h > -0.5) & (h < 16.0)
                        pts, h = pts[keep_h], h[keep_h]
                        if len(pts) < 20:
                            continue
                        if nusc is not None and tokens and fi < len(tokens):
                            cams = _load_nusc_cameras(nusc, tokens[fi], img_root, fid)
                        else:
                            cams = _load_own_cameras(cal_cams, img_root, fid)
                        rgb, got = _color_points_from_cameras(pts, h, cams)
                        w = pts @ mat.T + origin
                        wx_l.append(w[:, 0].astype(np.float32))
                        wy_l.append(h.astype(np.float32))
                        wz_l.append(w[:, 1].astype(np.float32))
                        rgb_l.append(rgb)
                        col_l.append(got)
                        fid_l.append(np.full(len(pts), fi, dtype=np.int32))
                    if wx_l:
                        result["world"] = _build_env_from_world_points(
                            np.concatenate(wx_l), np.concatenate(wy_l), np.concatenate(wz_l),
                            np.concatenate(rgb_l), np.concatenate(col_l), np.concatenate(fid_l),
                            np.asarray(ego_pts or [[0.0, 0.0]], dtype=np.float64),
                            all_boxes=all_seq_boxes,
                            prior_roads=drive.get("roads") or (own_geo or {}).get("roads"),
                            multi_frame=True,
                        )
                else:
                    frame_envs: dict[str, Any] = {}
                    for fi, f in enumerate(frames):
                        fid = f["id"]
                        if fid not in pcd_map:
                            continue
                        raw = zf.read(pcd_map[fid])
                        pts = read_pcd_bytes(raw)
                        r = np.hypot(pts[:, 0], pts[:, 1])
                        pts = pts[(r > 2.2) & (r < 48.0)]
                        pts, _ = _voxel_downsample_with_idx(pts, 0.22)
                        if len(pts) < 40:
                            continue
                        nrm, d_plane = ground_plane(pts)
                        h = pts @ nrm + d_plane
                        keep_h = (h > -0.5) & (h < 16.0)
                        pts, h = pts[keep_h], h[keep_h]
                        if len(pts) < 20:
                            continue
                        cams = _load_own_cameras(cal_cams, img_root, fid)
                        rgb, got = _color_points_from_cameras(pts, h, cams)
                        w = pts @ flip.T
                        f_boxes = (f.get("ref") or []) + (f.get("cmp") or [])
                        frame_envs[fid] = _build_env_from_world_points(
                            w[:, 0].astype(np.float32), h.astype(np.float32), w[:, 1].astype(np.float32),
                            rgb, got, None, np.array([[0.0, 0.0]], dtype=np.float64),
                            all_boxes=f_boxes,
                            prior_roads=f.get("road"),
                            multi_frame=False,
                        )
                    result["frames"] = frame_envs
        except (OSError, ValueError, zipfile.BadZipFile):
            return {"capabilities": caps, "world": None, "frames": None}

        try:
            tmp = cache_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            tmp.replace(cache_file)
        except OSError:
            pass
        return result


def build_frame_cloud_bytes(root: Path, sid: str, fid: str, cache_root: Path,
                            nusc: Any = None, sample_token: str | None = None,
                            own_calib: dict[str, Any] | None = None,
                            origin: list[float] | None = None,
                            matrix: np.ndarray | None = None) -> tuple[bytes, int, list[float]] | None:
    """On-demand colored LiDAR cloud binary for Mode D (LiDAR gốc) on datasets without pre-baked _cloud."""
    student_zip = root / "student" / f"{sid}_student.zip"
    if not student_zip.is_file():
        return None
    cache_dir = Path(cache_root) / "cloud_cache" / f"{root.name}_{sid}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    bin_path = cache_dir / f"{fid}.bin"
    meta_path = cache_dir / f"{fid}.json"
    if bin_path.is_file() and meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            return bin_path.read_bytes(), int(meta["n"]), meta["origin"]
        except (OSError, ValueError, KeyError):
            pass
    try:
        with zipfile.ZipFile(student_zip) as zf:
            raw = zf.read(f"pointcloud/{fid}.pcd")
    except (OSError, KeyError, zipfile.BadZipFile):
        return None
    pts = read_pcd_bytes(raw)
    r = np.hypot(pts[:, 0], pts[:, 1])
    pts = pts[(r < 55.0) & ~((np.abs(pts[:, 0]) < 1.3) & (np.abs(pts[:, 1]) < 2.8))]
    pts, _ = _voxel_downsample_with_idx(pts, 0.16)
    if len(pts) == 0:
        return None
    nrm, d_plane = ground_plane(pts)
    h = pts @ nrm + d_plane
    keep = (h > -0.45) & (h < 12.0)
    pts, h = pts[keep], h[keep]

    img_root = root / "student" / sid / "related_images" / "default"
    if not img_root.is_dir():
        img_root = root / "teacher" / sid / "related_images" / "default"
    norm_cal = _normalize_own_calib(root, sid, own_calib)
    if nusc is not None and sample_token:
        cams = _load_nusc_cameras(nusc, sample_token, img_root, fid)
    else:
        cams = _load_own_cameras((norm_cal or {}).get("cameras") or {}, img_root, fid)
    rgb, _ = _color_points_from_cameras(pts, h, cams)

    mat = matrix if matrix is not None else np.diag([1.0, -1.0, 1.0])
    w = pts @ mat.T
    xyz = np.c_[w[:, 0], h, w[:, 1]]
    q = np.clip(np.round(xyz * 100), -32767, 32767).astype("<i2")
    payload = q.tobytes() + rgb.tobytes()
    orig = origin if origin is not None else [0.0, 0.0]
    try:
        bin_path.write_bytes(payload)
        meta_path.write_text(json.dumps({"n": len(pts), "origin": orig}), encoding="utf-8")
    except OSError:
        pass
    return payload, int(len(pts)), orig
