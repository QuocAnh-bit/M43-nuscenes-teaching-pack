"""Hành trình xe và mặt đường suy ra từ chính LiDAR, cho bộ dữ liệu không có GPS/IMU hay bản đồ.

- Hành trình: khớp hai đám mây điểm liên tiếp (ICP điểm-mặt phẳng), nối lại thành tư thế từng khung so với
  khung đầu. Chỉ dùng cho cảnh liên tục.
- Mặt đường: điểm mặt đất phẳng, sát mặt phẳng nền (bỏ vỉa hè cao hơn, cây, xe), gom thành vùng liền quanh
  xe rồi lấy đường bao. Cảnh liên tục: gộp mọi khung theo hành trình. Cảnh khung rời: mỗi khung một mặt đường.

Tất cả là hình học tính từ điểm đo, không dùng mô hình học máy, không sinh nhãn vật thể.
Hệ toạ độ: hệ LiDAR của Studio (x phải, y trước, z lên). Đầu ra cho Mô phỏng 3D dùng hệ "thế giới" của
trình phát: X = x, Z = -y của khung đầu.
"""
from __future__ import annotations

import json
import math
import zipfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from scipy.spatial import cKDTree

CELL = 0.4      # m, ô lưới mặt đường
RANGE = 48.0    # m, bán kính dùng để vẽ đường quanh xe


def read_pcd_bytes(raw: bytes) -> np.ndarray:
    i = raw.index(b"DATA binary\n") + len(b"DATA binary\n")
    return np.frombuffer(raw[i:], dtype=np.float32).reshape(-1, 4)[:, :3].astype(np.float64)


def _voxel(p: np.ndarray, size: float) -> np.ndarray:
    key = np.floor(p / size).astype(np.int64)
    _, idx = np.unique(key, axis=0, return_index=True)
    return p[idx]


def ground_plane(p: np.ndarray) -> tuple[np.ndarray, float]:
    """Mặt phẳng nền n·x + d = 0 (RANSAC trên điểm thấp gần xe)."""
    near = p[(np.hypot(p[:, 0], p[:, 1]) < 30) & (np.hypot(p[:, 0], p[:, 1]) > 3) & (p[:, 2] < np.percentile(p[:, 2], 40))]
    rng = np.random.default_rng(0)
    best, best_n = (np.array([0, 0, 1.0]), -float(np.median(near[:, 2]))), 0
    for _ in range(120):
        a, b, c = near[rng.choice(len(near), 3, replace=False)]
        n = np.cross(b - a, c - a)
        if np.linalg.norm(n) < 1e-6:
            continue
        n /= np.linalg.norm(n)
        if n[2] < 0:
            n = -n
        if n[2] < 0.95:
            continue
        d = -float(n @ a)
        cnt = int(np.sum(np.abs(near @ n + d) < 0.08))
        if cnt > best_n:
            best, best_n = (n, d), cnt
    n, d = best
    inl = near[np.abs(near @ n + d) < 0.08]
    if len(inl) > 50:  # tinh chỉnh bằng bình phương tối thiểu
        A = np.c_[inl[:, 0], inl[:, 1], np.ones(len(inl))]
        cx, cy, cz = np.linalg.lstsq(A, inl[:, 2], rcond=None)[0]
        n = np.array([-cx, -cy, 1.0]); n /= np.linalg.norm(n); d = -cz * n[2]
    return n, d


def icp(src: np.ndarray, dst: np.ndarray, init: np.ndarray, iters: int = 40) -> tuple[np.ndarray, float]:
    """ICP điểm-mặt phẳng. Trả về T (4x4) sao cho T·src ≈ dst, và tỉ lệ điểm khớp (< 0,3 m)."""
    tree = cKDTree(dst)
    _, nb = tree.query(dst, k=8)
    nrm = np.empty_like(dst)
    for i in range(0, len(dst), 20000):  # pháp tuyến bằng PCA 8 điểm lân cận
        q = dst[nb[i:i + 20000]] - dst[nb[i:i + 20000]].mean(1, keepdims=True)
        _, _, vt = np.linalg.svd(q, full_matrices=False)
        nrm[i:i + 20000] = vt[:, -1]
    T = init.copy()
    for it in range(iters):
        p = src @ T[:3, :3].T + T[:3, 3]
        dist, j = tree.query(p)
        lim = max(0.3, 2.0 * (0.85 ** it))
        m = dist < lim
        if m.sum() < 100:
            break
        ps, qs, ns = p[m], dst[j[m]], nrm[j[m]]
        A = np.c_[np.cross(ps, ns), ns]
        b = np.einsum("ij,ij->i", ns, qs - ps)
        x = np.linalg.lstsq(A, b, rcond=None)[0]
        rx, ry, rz = x[:3]
        dR = cv2.Rodrigues(np.array([rx, ry, rz]))[0]
        dT = np.eye(4); dT[:3, :3] = dR; dT[:3, 3] = x[3:]
        T = dT @ T
        if np.linalg.norm(x) < 1e-5:
            break
    p = src @ T[:3, :3].T + T[:3, 3]
    dist, _ = tree.query(p)
    return T, float(np.mean(dist < 0.3))


def odometry(clouds: list[np.ndarray]) -> tuple[list[np.ndarray], list[float]]:
    """Tư thế từng khung (4x4, khung i -> khung 0) bằng ICP liên tiếp."""
    prep = []
    for p in clouds:
        q = p[(np.hypot(p[:, 0], p[:, 1]) > 3) & (np.hypot(p[:, 0], p[:, 1]) < 60)]
        prep.append(_voxel(q, 0.35))
    poses, fits = [np.eye(4)], [1.0]
    vel = np.eye(4)
    for i in range(1, len(prep)):
        best = None
        for fwd in ([vel[1, 3]] if i > 1 else []) + [0.0, 4.0, 8.0, 12.0, 16.0]:
            init = vel.copy() if (i > 1 and fwd == vel[1, 3]) else np.eye(4)
            init[1, 3] = fwd
            # T: điểm khung i -> khung i-1 (xe đi về +y nên điểm cũ ở khung mới lùi về -y)
            T, fit = icp(prep[i], prep[i - 1], init)
            if best is None or fit > best[1]:
                best = (T, fit)
            if fit > 0.6:
                break
        T, fit = best
        vel = T
        poses.append(poses[-1] @ T)
        fits.append(fit)
    return poses, fits


def road_mask(p: np.ndarray, plane: tuple[np.ndarray, float], half: float = RANGE) -> np.ndarray:
    """Lưới 0/1 các ô mặt đường quanh xe (hàng = y, cột = x), tâm ở xe."""
    n, d = plane
    h = p @ n + d
    size = int(2 * half / CELL)
    ix = np.floor((p[:, 0] + half) / CELL).astype(int)
    iy = np.floor((p[:, 1] + half) / CELL).astype(int)
    ok = (ix >= 0) & (ix < size) & (iy >= 0) & (iy < size)
    ix, iy, h = ix[ok], iy[ok], h[ok]
    # Độ cao thấp nhất của mỗi ô: mặt đường sát nền; vỉa hè/dải phân cách cao hơn 10-40 cm.
    # Ô có xe chỉ có điểm cao (thân xe che nền) thì để "chưa biết" và lấp sau, không coi là vật cản.
    minh = np.full((size, size), np.inf)
    np.minimum.at(minh, (iy, ix), h)
    road = ((minh > -0.2) & (minh < 0.1)).astype(np.uint8)
    barrier = ((minh >= 0.1) & (minh < 0.6)).astype(np.uint8)
    road = cv2.morphologyEx(road, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    road[barrier.astype(bool)] = 0
    road = cv2.morphologyEx(road, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    # vùng liền với chỗ xe đang đứng (xe tự che điểm của chính nó ngay dưới gầm)
    c = size // 2
    cv2.rectangle(road, (c - 4, c - 8), (c + 4, c + 8), 1, -1)
    num, lab = cv2.connectedComponents(road)
    keep = lab == lab[c, c]
    out = keep.astype(np.uint8)
    out = cv2.morphologyEx(out, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    return out


def _polygons(mask: np.ndarray, to_world) -> list[list[list[list[float]]]]:
    contours, tree = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if tree is None:
        return []
    polys: dict[int, list] = {}
    for i, c in enumerate(contours):
        if tree[0, i, 3] < 0 and cv2.contourArea(c) >= 60:
            pts = cv2.approxPolyDP(c, 1.2, True).reshape(-1, 2).astype(float)
            if len(pts) >= 3:
                polys[i] = [to_world(pts)]
    for i, c in enumerate(contours):
        par = int(tree[0, i, 3])
        if par in polys and cv2.contourArea(c) >= 25:
            pts = cv2.approxPolyDP(c, 1.2, True).reshape(-1, 2).astype(float)
            if len(pts) >= 3:
                polys[par].append(to_world(pts))
    return list(polys.values())


def scene_geometry(pcd_zip: Path, continuous: bool, timestamps_ms: list[float] | None = None,
                   cached: dict[str, Any] | None = None) -> dict[str, Any]:
    with zipfile.ZipFile(pcd_zip) as zf:
        names = sorted(n for n in zf.namelist() if n.startswith("pointcloud/") and n.endswith(".pcd"))
        clouds = [read_pcd_bytes(zf.read(n)) for n in names]
    frames = [Path(n).stem for n in names]
    out: dict[str, Any] = {"frames": frames, "continuous": continuous}
    if continuous:
        if cached and len(cached.get("poses") or []) == len(clouds):
            poses, fits = [np.array(T) for T in cached["poses"]], cached["icp_fit"]
        else:
            poses, fits = odometry(clouds)
        out["poses"] = [np.round(T, 6).tolist() for T in poses]
        out["icp_fit"] = [round(f, 3) for f in fits]
        out["timestamps_s"] = [round((t - timestamps_ms[0]) / 1000.0, 3) for t in timestamps_ms] if timestamps_ms else None
        # gộp mặt đường mọi khung vào lưới chung theo hành trình (hệ khung 0)
        xy = np.array([T[:2, 3] for T in poses])
        lo = xy.min(0) - 1.45 * RANGE
        hi = xy.max(0) + 1.45 * RANGE
        W, H = (np.ceil((hi - lo) / CELL).astype(int))
        votes = np.zeros((H, W), np.float32)
        seen = np.zeros((H, W), np.float32)
        for p, T in zip(clouds, poses):
            m = road_mask(p, ground_plane(p))
            size = m.shape[0]
            ys, xs = np.mgrid[0:size, 0:size]
            lx = (xs + 0.5) * CELL - RANGE
            ly = (ys + 0.5) * CELL - RANGE
            wx = T[0, 0] * lx + T[0, 1] * ly + T[0, 3]
            wy = T[1, 0] * lx + T[1, 1] * ly + T[1, 3]
            gx = ((wx - lo[0]) / CELL).astype(int).ravel()
            gy = ((wy - lo[1]) / CELL).astype(int).ravel()
            ok = (gx >= 0) & (gx < W) & (gy >= 0) & (gy < H)
            np.add.at(votes, (gy[ok], gx[ok]), m.ravel()[ok].astype(np.float32))
            np.add.at(seen, (gy[ok], gx[ok]), 1.0)
        mask = ((votes >= 1) & (votes >= 0.3 * seen)).astype(np.uint8)
        # xe đã chạy qua thì chắc chắn là đường: thêm dải rộng 3,6 m dọc hành trình
        trail = np.round((xy - lo) / CELL).astype(np.int32).reshape(-1, 1, 2)
        cv2.polylines(mask, [trail], False, 1, thickness=int(3.6 / CELL))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        to_world = lambda pts: np.round(np.c_[lo[0] + pts[:, 0] * CELL, -(lo[1] + pts[:, 1] * CELL)], 2).tolist()  # noqa: E731
        out["roads"] = _polygons(mask, to_world)
    else:
        rings = []
        for p in clouds:
            m = road_mask(p, ground_plane(p))
            to_world = lambda pts: np.round(np.c_[pts[:, 0] * CELL - RANGE, -(pts[:, 1] * CELL - RANGE)], 2).tolist()  # noqa: E731
            rings.append(_polygons(m, to_world))
        out["frame_roads"] = rings
    return out


def write_scene_geometry(pack_dir: Path, scene_id: str, reuse_poses: bool = False) -> dict[str, Any]:
    pack_dir = Path(pack_dir)
    cal_p = pack_dir / "calib" / f"{scene_id}.json"
    cal = json.loads(cal_p.read_text(encoding="utf-8"))
    stamps = cal.get("timestamps") or []
    seqs = {s.split("/")[0] for s in stamps}
    ts = [float(s.split("/")[-1]) for s in stamps]
    # liên tục: cùng một chuỗi và mốc thời gian cách đều (≈ 1 khung/giây ở Data-VF)
    gaps = np.diff(ts) if len(ts) > 1 else np.array([0.0])
    continuous = len(seqs) == 1 and len(ts) > 1 and float(gaps.max()) < 2.5 * float(np.median(gaps))
    gp = pack_dir / "calib" / f"{scene_id}_geometry.json"
    old = json.loads(gp.read_text(encoding="utf-8")) if gp.is_file() and reuse_poses else None
    geo = scene_geometry(pack_dir / "student" / f"{scene_id}_student.zip", continuous, ts if continuous else None, old)
    (pack_dir / "calib" / f"{scene_id}_geometry.json").write_text(json.dumps(geo), encoding="utf-8")
    return {"scene": scene_id, "continuous": continuous,
            "roads": len(geo.get("roads") or []) or sum(map(len, geo.get("frame_roads") or [])),
            "icp_fit_min": min(geo["icp_fit"]) if continuous else None,
            "path_m": round(float(sum(np.linalg.norm(np.diff([np.array(T)[:2, 3] for T in geo["poses"]], axis=0), axis=1))), 1)
            if continuous else None}


def scene_cloud_ground(raw: bytes, voxel: float = 0.14, radius: float = 55.0):
    """Use the same measured ground reference for the point cloud and review cuboids."""
    p = read_pcd_bytes(raw)
    r = np.hypot(p[:, 0], p[:, 1])
    p = _voxel(p[(r < radius) & ~((np.abs(p[:, 0]) < 1.3) & (np.abs(p[:, 1]) < 2.8))], voxel)
    return p, ground_plane(p)


def write_scene_cloud(pack_dir: Path, scene_id: str, voxel: float = 0.14, radius: float = 55.0) -> dict[str, Any]:
    """Dựng cảnh: điểm LiDAR từng khung, tô màu bằng 6 camera, sẵn ở hệ toạ độ của Mô phỏng 3D.

    Mỗi khung một file <pack>/calib/<scene>_cloud/<frame>.bin:
      int16[N*3] toạ độ (X, Y = độ cao trên mặt đường, Z) theo cm, tính từ gốc của khung (origin trong json)
      uint8[N*3]  màu RGB lấy từ pixel camera (điểm ngoài mọi ảnh: tô xám theo độ cao)
    Chỉ là dữ liệu đo (điểm + ảnh), không có nhãn.
    """
    from PIL import Image

    pack_dir = Path(pack_dir)
    cal = json.loads((pack_dir / "calib" / f"{scene_id}.json").read_text(encoding="utf-8"))["cameras"]
    gp = pack_dir / "calib" / f"{scene_id}_geometry.json"
    geo = json.loads(gp.read_text(encoding="utf-8")) if gp.is_file() else {}
    img_root = pack_dir / "student" / scene_id / "related_images" / "default"
    out_dir = pack_dir / "calib" / f"{scene_id}_cloud"
    out_dir.mkdir(parents=True, exist_ok=True)
    flip = np.diag([1.0, -1.0, 1.0])
    meta, total = {}, 0
    with zipfile.ZipFile(pack_dir / "student" / f"{scene_id}_student.zip") as zf:
        names = sorted(n for n in zf.namelist() if n.startswith("pointcloud/") and n.endswith(".pcd"))
        for i, n in enumerate(names):
            fid = Path(n).stem
            p, (nrm, d) = scene_cloud_ground(zf.read(n), voxel, radius)
            h = p @ nrm + d
            keep = (h > -0.4) & (h < 12)
            p, h = p[keep], h[keep]
            col = np.zeros((len(p), 3), np.uint8)
            got = np.zeros(len(p), bool)
            depth_best = np.full(len(p), np.inf)
            for slot, c in cal.items():
                f = img_root / fid / f"{slot}.jpg"
                if not f.is_file():
                    continue
                im = np.asarray(Image.open(f).convert("RGB"))
                pc = p @ np.asarray(c["R"]).T + np.asarray(c["t"])
                z = pc[:, 2]
                uv = pc @ np.asarray(c["K"]).T
                with np.errstate(divide="ignore", invalid="ignore"):
                    u, v = uv[:, 0] / z, uv[:, 1] / z
                ok = (z > 0.5) & (u >= 0) & (u < im.shape[1] - 1) & (v >= 0) & (v < im.shape[0] - 1)
                # điểm gần tâm ảnh hơn thì lấy màu ở camera đó (ít méo, ít lệch giờ chụp)
                cu = np.abs(u - im.shape[1] / 2) / im.shape[1]
                better = ok & (cu < depth_best)
                col[better] = im[v[better].astype(int), u[better].astype(int)]
                depth_best[better] = cu[better]
                got |= better
            g = np.clip(90 + h * 30, 60, 200).astype(np.uint8)
            col[~got] = np.c_[g, g, g][~got]
            if geo.get("continuous") and geo.get("frames") and fid in geo["frames"]:
                T = np.asarray(geo["poses"][geo["frames"].index(fid)], dtype=float)
                origin, M = flip @ T[:3, 3], flip @ T[:3, :3]
            else:
                origin, M = np.zeros(3), flip
            w = p @ M.T  # quanh gốc khung
            xyz = np.c_[w[:, 0], h, w[:, 1]]
            q = np.clip(np.round(xyz * 100), -32767, 32767).astype("<i2")
            (out_dir / f"{fid}.bin").write_bytes(q.tobytes() + col.tobytes())
            meta[fid] = {"n": int(len(p)), "origin": [round(float(origin[0]), 3), round(float(origin[1]), 3)],
                         "ground": [*nrm.tolist(), float(d)]}
            total += len(p)
    (out_dir / "index.json").write_text(json.dumps(meta), encoding="utf-8")
    size = sum(f.stat().st_size for f in out_dir.glob("*.bin"))
    return {"scene": scene_id, "frames": len(meta), "points": total, "mb": round(size / 1e6, 1)}


def write_scene_static(pack_dir: Path, scene_id: str, voxel: float = 0.16, min_hits: int = 4) -> dict[str, Any]:
    """Cảnh tĩnh của một cảnh liên tục: gộp điểm tô màu của mọi khung theo hành trình.

    Chỉ giữ ô (voxel) được thấy ở ít nhất `min_hits` khung: nhà, cây, vỉa hè, xe đỗ ở lại; vật đang chạy chỉ đi
    qua một ô trong 1-2 khung nên bị loại (không để lại vệt bóng ma). Không dùng nhãn.
    Ghi <pack>/calib/<scene>_cloud/static.bin (cùng định dạng khung: int16 cm + uint8 RGB, gốc 0,0).
    """
    folder = Path(pack_dir) / "calib" / f"{scene_id}_cloud"
    index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    xyz_all, col_all, fid_all = [], [], []
    for k, (fid, meta) in enumerate(sorted(index.items())):
        raw = (folder / f"{fid}.bin").read_bytes()
        n = int(meta["n"])
        q = np.frombuffer(raw, dtype="<i2", count=n * 3).reshape(-1, 3).astype(np.float32) / 100.0
        c = np.frombuffer(raw, dtype=np.uint8, offset=n * 6, count=n * 3).reshape(-1, 3)
        q[:, 0] += meta["origin"][0]
        q[:, 2] += meta["origin"][1]
        xyz_all.append(q)
        col_all.append(c)
        fid_all.append(np.full(n, k, np.int32))
    if len(xyz_all) < 2:
        return {"scene": scene_id, "static": 0}
    xyz, col, fr = np.concatenate(xyz_all), np.concatenate(col_all).astype(np.float32), np.concatenate(fid_all)
    key = np.floor(xyz / voxel).astype(np.int64)
    key -= key.min(0)
    dims = key.max(0) + 1
    lin = (key[:, 0] * dims[1] + key[:, 1]) * dims[2] + key[:, 2]
    uniq, inv = np.unique(lin, return_inverse=True)
    # số khung khác nhau chạm vào mỗi ô
    pair = np.unique(inv.astype(np.int64) * 1000 + fr)
    hits = np.bincount((pair // 1000).astype(np.int64), minlength=len(uniq))
    cnt = np.bincount(inv, minlength=len(uniq)).astype(np.float32)
    mean = np.stack([np.bincount(inv, weights=xyz[:, i], minlength=len(uniq)) for i in range(3)], 1) / cnt[:, None]
    rgb = np.stack([np.bincount(inv, weights=col[:, i], minlength=len(uniq)) for i in range(3)], 1) / cnt[:, None]
    keep = hits >= min_hits
    q = np.clip(np.round(mean[keep] * 100), -32767, 32767).astype("<i2")
    c = np.clip(np.round(rgb[keep]), 0, 255).astype(np.uint8)
    (folder / "static.bin").write_bytes(q.tobytes() + c.tobytes())
    (folder / "static.json").write_text(json.dumps({"n": int(keep.sum()), "voxel": voxel, "min_hits": min_hits}),
                                        encoding="utf-8")
    return {"scene": scene_id, "static": int(keep.sum()), "mb": round((folder / "static.bin").stat().st_size / 1e6, 1)}
