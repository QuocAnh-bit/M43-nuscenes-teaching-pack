"""PandaSet (Scale AI + Hesai, CC BY 4.0) -> bộ đề M43 6 camera, liền mạch 10 khung/giây.

Bố cục một chuỗi PandaSet (ví dụ Data-PandaSet/001):
  lidar/NN.pkl.gz            bảng điểm x y z i t d trong hệ THẾ GIỚI (d=0: LiDAR quay 360°, d=1: LiDAR trước)
  lidar/poses.json           tư thế LiDAR trong hệ thế giới cho từng khung (đo bằng GPS/INS)
  lidar/timestamps.json      giây
  camera/<cam>/NN.jpg        6 camera, ảnh đã khử méo
  camera/<cam>/poses.json    tư thế camera trong hệ thế giới; intrinsics.json: fx fy cx cy
  annotations/cuboids/NN.pkl.gz   hộp 3D kèm uuid theo dõi xuyên khung

Cách làm: chuyển chuỗi về bố cục "LiDAR .bin + cameras/ + calib.json" của multicam_adapter (điểm về hệ của
cảm biến LiDAR từng khung), rồi dùng lại build_multicam_pack. Hành trình xe lấy từ tư thế đo của bộ dữ liệu
(không cần ICP). Nhãn của PandaSet chỉ dùng làm NHÃN THAM CHIẾU để kiểm chứng (kiem_chung/), không đưa cho
người vẽ và không dùng khi gộp đáp án đồng thuận.

File .pkl.gz là pickle của pandas: chỉ mở bằng bộ đọc giới hạn (_SafeUnpickler) cho phép đúng các lớp dựng
bảng pandas/numpy, mọi lời gọi khác trong file đều bị chặn.
"""
from __future__ import annotations

import gzip
import importlib
import json
import math
import pickle
import shutil
from pathlib import Path
from typing import Any

import numpy as np

_ALLOW = {("builtins", "slice"), ("numpy", "dtype"), ("numpy", "ndarray"),
          ("numpy.core.multiarray", "_reconstruct"), ("numpy._core.multiarray", "_reconstruct"),
          ("pandas.core.frame", "DataFrame"), ("pandas.core.indexes.base", "Index"),
          ("pandas.core.indexes.base", "_new_Index"), ("pandas.core.indexes.range", "RangeIndex"),
          ("pandas.core.internals.managers", "BlockManager")}

# PandaSet -> lớp M43 (bỏ biển báo, cọc, vật kéo...)
CLASS_MAP = {"Car": "car", "Pickup Truck": "car", "Medium-sized Truck": "truck", "Semi-truck": "truck",
             "Other Vehicle - Construction Vehicle": "truck", "Other Vehicle - Uncommon": "car",
             "Other Vehicle - Pedicab": "bicycle", "Bus": "bus", "Pedestrian": "pedestrian",
             "Pedestrian with Object": "pedestrian", "Motorcycle": "motorcycle", "Motorized Scooter": "motorcycle",
             "Bicycle": "bicycle"}


class _SafeUnpickler(pickle.Unpickler):
    def find_class(self, module: str, name: str):
        if (module, name) not in _ALLOW:
            raise pickle.UnpicklingError(f"PandaSet: chặn {module}.{name}")
        if module == "numpy.core.multiarray":
            module = "numpy._core.multiarray"
        return getattr(importlib.import_module(module), name)


def load_frame(path: Path):
    with gzip.open(path, "rb") as f:
        return _SafeUnpickler(f).load()


def _pose(p: dict[str, Any]) -> np.ndarray:
    q = p["heading"]
    w, x, y, z = q["w"], q["x"], q["y"], q["z"]
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = [p["position"]["x"], p["position"]["y"], p["position"]["z"]]
    return T


def stage_sequence(seq: Path, out: Path, start: int = 0, count: int = 40) -> dict[str, Any]:
    """Ghi chuỗi PandaSet ra bố cục multicam (lidar/<ms>.bin, cameras/<cam>/<ms>.jpg, calib.json)."""
    seq, out = Path(seq), Path(out)
    if out.exists():
        shutil.rmtree(out)
    lid_poses = [_pose(p) for p in json.loads((seq / "lidar" / "poses.json").read_text())]
    stamps = json.loads((seq / "lidar" / "timestamps.json").read_text())
    idx = list(range(start, min(start + count, len(stamps))))
    cams = sorted(p.name for p in (seq / "camera").iterdir() if p.is_dir())
    cam_poses = {c: [_pose(p) for p in json.loads((seq / "camera" / c / "poses.json").read_text())] for c in cams}
    calib = {}
    for c in cams:
        k = json.loads((seq / "camera" / c / "intrinsics.json").read_text())
        # ma trận chung lấy ở khung giữa (dùng để xác định hướng xe và gán vị trí camera); hiệu chuẩn riêng
        # từng khung được thêm sau bằng converter/pandaset_frame_calib.py
        rel = [np.linalg.inv(lid_poses[i]) @ cam_poses[c][i] for i in idx]
        T = rel[len(rel) // 2]
        calib[c] = {"cam_to_velo": T.round(8).tolist(),
                    "cam_intrinsic": [[k["fx"], 0, k["cx"]], [0, k["fy"], k["cy"]], [0, 0, 1]], "distortion": []}
    (out / "lidar").mkdir(parents=True)
    (out / "calib.json").write_text(json.dumps({"calib": calib}), encoding="utf-8")
    names = []
    for i in idx:
        ms = f"{round(stamps[i] * 1000):d}"
        names.append(ms)
        df = load_frame(seq / "lidar" / f"{i:02d}.pkl.gz")
        df = df[df["d"] == 0]
        pw = df[["x", "y", "z"]].to_numpy(np.float64)
        inv = np.linalg.inv(lid_poses[i])
        pl = pw @ inv[:3, :3].T + inv[:3, 3]
        np.c_[pl, df["i"].to_numpy(np.float64) / 255.0].astype(np.float32).tofile(out / "lidar" / f"{ms}.bin")
        for c in cams:
            d = out / "cameras" / c
            d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(seq / "camera" / c / f"{i:02d}.jpg", d / f"{ms}.jpg")
    return {"frames": idx, "stamps": names, "lidar_poses": [lid_poses[i] for i in idx]}


def reference_items(seq: Path, staged: dict[str, Any], rot: np.ndarray, classes: list[str],
                    max_range: float = 50.0, min_points: int = 5) -> list[dict[str, Any]]:
    """Hộp tham chiếu (Datumaro cuboid_3d) trong hệ Studio; mã theo dõi giữ nguyên xuyên khung."""
    tracks: dict[str, int] = {}
    items = []
    for fi, (i, Tl) in enumerate(zip(staged["frames"], staged["lidar_poses"])):
        cub = load_frame(Path(seq) / "annotations" / "cuboids" / f"{i:02d}.pkl.gz")
        cub = cub[cub["cuboids.sensor_id"] != 1]  # vật thấy bởi cả 2 LiDAR có 2 bản: giữ bản của LiDAR 360°
        df = load_frame(Path(seq) / "lidar" / f"{i:02d}.pkl.gz")
        pw = df[df["d"] == 0][["x", "y", "z"]].to_numpy(np.float64)
        inv = np.linalg.inv(Tl)
        anns = []
        for _, b in cub.iterrows():
            cls = CLASS_MAP.get(str(b["label"]))
            if cls is None:
                continue
            c_w = np.array([b["position.x"], b["position.y"], b["position.z"]], dtype=float)
            # yaw = 0 ứng với hướng (0, 1, 0) của thế giới, hướng chiều dài (dimensions.y) của hộp
            h_w = np.array([-math.sin(b["yaw"]), math.cos(b["yaw"]), 0.0])
            L, W, H = float(b["dimensions.y"]), float(b["dimensions.x"]), float(b["dimensions.z"])
            # đếm điểm LiDAR trong hộp (người vẽ chỉ vẽ được vật có điểm)
            d = pw - c_w
            u = d @ h_w
            v = d @ np.array([-h_w[1], h_w[0], 0.0])
            n_in = int(np.count_nonzero((np.abs(u) < L / 2) & (np.abs(v) < W / 2) & (np.abs(d[:, 2]) < H / 2)))
            c_s = rot @ (inv[:3, :3] @ c_w + inv[:3, 3])
            if n_in < min_points or math.hypot(c_s[0], c_s[1]) > max_range:
                continue
            h_s = rot @ (inv[:3, :3] @ h_w)
            yaw = math.atan2(h_s[1], h_s[0])
            tid = tracks.setdefault(str(b["uuid"]), len(tracks) + 1)
            anns.append({"id": len(anns) + 1, "type": "cuboid_3d", "group": 0, "label_id": classes.index(cls),
                         "position": [round(float(x), 4) for x in c_s], "rotation": [0.0, 0.0, round(yaw, 5)],
                         "scale": [round(L, 4), round(W, 4), round(H, 4)],
                         "attributes": {"track_id": tid, "occluded": False, "keyframe": True, "outside": False}})
        items.append({"id": f"frame_{fi:06d}", "annotations": anns, "attr": {"frame": fi},
                      "point_cloud": {"path": f"pointcloud/frame_{fi:06d}.pcd"}})
    return items


def measured_poses(staged: dict[str, Any], rot: np.ndarray) -> list[list[list[float]]]:
    """Tư thế từng khung so với khung đầu, trong hệ Studio (cùng dạng với kết quả ICP của lidar_geometry)."""
    S = np.eye(4)
    S[:3, :3] = rot
    T0 = np.linalg.inv(staged["lidar_poses"][0])
    return [np.round(S @ T0 @ T @ np.linalg.inv(S), 6).tolist() for T in staged["lidar_poses"]]
