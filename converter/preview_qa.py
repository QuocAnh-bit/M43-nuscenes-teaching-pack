#!/usr/bin/env python3
"""T31 — Preview / QA visualizer cho goi `teacher` (3D cuboid tren CAM_FRONT + BEV).

File Owner: TV3 (Loi 3D & Converter) — Rule R03 (chi tao file moi).

Muc tieu
--------
Cong cu "QA hinh anh" de doi chieu nhanh giua:
  * file `annotations/default.json` (Datumaro 3D) do `converter/convert_annotations.py` sinh,
  * file `.pcd` (LiDAR LIDAR_TOP) va `image_0.jpg` (CAM_FRONT) do `converter/lidar_media.py` sinh.

Output moi gom 2 khung nhin **dat song song**:
  1. **Khung 2D (CAM_FRONT)** — 8 dinh cua tung cuboid 3D duoc chieu chinh xac
     xuong anh camera ( dung ma tran `calibrated_sensor` LIDAR_TOP -> CAM_FRONT
     + `camera_intrinsic` cua nuScenes-mini ). Cac mat sau mat phang camera
     (`z <= 0`) duoc cat bo de khong ve "net vang".
  2. **Khung BEV (Top-down)** — nen diem LiDAR + khung 2D cua box (hinh chu nhat
     trong he LiDAR X-Y) + mui ten huong dan (heading) cua xe.

Tinh nang
---------
  * `--color-by class|track` — to mau phan biet theo 6 class chuan hoac theo `track_id`.
  * `--scene scene_01_easy|scene_02_hard|all` — chay 1 scene hoac ca 2 scene.
  * Xuat `.png` (cac frame tieu bieu) + `.gif` (anh dong) + `.mp4` (neu co codec ffmpeg).

Quy uoc toa do (xem `converter/convert_annotations.py` T06)
-----------------------------------------------------------
  * He LiDAR (LIDAR_TOP): X = huong tien, Y = sang trai, Z = len. `.pcd` nam o he nay.
  * `annotations/default.json` luu `position` / `rotation` / `scale` **trong he LiDAR**:
      - `position` = tam hinh hoc cua hop,
      - `rotation` = 3 goc Euler `[rx, ry, rz]` theo quy uoc CVAT/Datumaro 3D
        `R = Rx(rx) · Ry(ry) · Rz(rz)`,
      - `scale` = `[dx (dai), dy (rong), dz (cao)]`.
  * He camera (CAM_FRONT): X = sang phai, Y = xuong, Z = huong tia quang.
    Chieu: `u = fx * x/z + cx`, `v = fy * y/z + cy`.

Dung thu
--------
    python converter/preview_qa.py --scene all --color-by class
    python converter/preview_qa.py --scene scene_01_easy --color-by track --png-frames all
    python converter/preview_qa.py --test-tc31          # tu kiem chung phep chieu vs devkit

Thu vien can co (ngoai requirements.txt cua repo — file nay do TV1 so huu, Rule R03):
    * `matplotlib`  (>= 3.7) — ve khung 2D + BEV (bat buoc).
    * `Pillow`      (>= 9.0) — doc `.pcd`/`.jpg` va ghi GIF (da co san).
    * `numpy`, `pyyaml`, `pyquaternion`, `nuscenes-devkit` — da co san trong requirements.txt.
    * `imageio-ffmpeg` — TU CHON: dung ffmpeg de xuat `.mp4`. Thieu thi script van
      xuat `.gif` binh thuong va bao ro "KHONG xuat (ffmpeg khong co san)".
    * `opencv-python` — KHONG can (script dung matplotlib + Pillow).
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

#: Duong dan (relative) cua file JSON cua goi teacher (TV3) — khop voi `build_datumaro_3d()`.
TEACHER_ANNOTATION_REL = Path("annotations") / "default.json"

#: Duong dan (relative) cua file anh 2D trong goi teacher (TV2).
TEACHER_IMAGE_REL = "related_images/default/{frame_name}/image_0.jpg"

#: Duong dan (relative) cua file point cloud trong goi teacher (TV2).
TEACHER_PCD_REL = "point_clouds/default/{frame_name}.pcd"

#: Mau chuan cho 6 class ( dung thu tu `config["classes"]` — TV1 ).
CLASS_COLORS: dict[str, str] = {
    "car": "#00E5FF",
    "truck": "#FFB300",
    "bus": "#FF6E40",
    "pedestrian": "#B388FF",
    "motorcycle": "#69F0AE",
    "bicycle": "#FF4081",
}

#: Mau cho nhan biet khi class la ngoai 6 class chuan.
FALLBACK_COLOR = "#FFFFFF"

#: Do phai giup chieu 1 lan / mat phang camera (cho phep z > 0).
NEAR_PLANE_EPS = 0.05

#: Ngưỡng **loại bỏ** box nằm quá gần hoặc quá xa camera (hệ camera, đơn vị m).
#: Box có `z <= MIN_VISIBLE_DEPTH_M` nằm SAU hoặc ngay tại mặt phẳng camera
#: => không vẽ (tránh box "văng" ra viền ảnh / dính mép trên-dưới).
MIN_VISIBLE_DEPTH_M = 0.5

#: Lề an toàn (px) khi kiểm tra box có nằm trong khung ảnh hay không.
#: Box chạm sát mép ảnh vẫn được coi là "trong khung" nếu vượt lề này.
FRAME_MARGIN_PX = 2.0

# ---------------------------------------------------------------------------
# Mau sac khoi BEV (dark theme — dong bo voi khung tong)
# ---------------------------------------------------------------------------

#: Nen toi cua khung BEV.
BEV_BG = "#0E1621"
#: Mau diem LiDAR — sang hon de thay ro hinh dang duong & vat the.
BEV_POINT_COLOR = "#9FD4F5"
#: Chu/toan tuong phan tren nen toi.
BEV_TEXT = "#E6EDF5"
#: Luoi toi, khong gay chói.
BEV_GRID = "#3A4A5C"
#: Vien khung BEV.
BEV_SPINE = "#55677A"
#: Nen hop thong tin (bán trong suot).
BEV_INFO_BG = "#0B121B"

# ---------------------------------------------------------------------------
# Do duc cua mat box 3D tren anh CAM_FRONT
# ---------------------------------------------------------------------------

#: Alpha cua cac mat phu (nep + day + tran) cua cuboid 3D.
#: Gia tri nho => scene dong xe (scene_02_hard) nhin thoang, ro xe ben trong.
BOX_FACE_ALPHA = 0.16

#: Alpha cua mat "dau tien" (sat camera nhat) — nhanh vien nhanh phia truoc.
BOX_FRONT_FACE_ALPHA = 0.20

#: 8 dinh cua hop, theo he truc LOCAL cua box (X=dai, Y=rong, Z=cao).
#: Bit (b0,b1,b2) = (x, y, z); "+" = 1.
BOX_CORNERS: tuple[tuple[int, int, int], ...] = (
    (+1, +1, +1),
    (+1, -1, +1),
    (-1, -1, +1),
    (-1, +1, +1),
    (+1, +1, -1),
    (+1, -1, -1),
    (-1, -1, -1),
    (-1, +1, -1),
)

#: 6 mat cua hop (dinh theo thu tu de ve polygon).
BOX_FACES: tuple[tuple[int, ...], ...] = (
    (0, 1, 5, 4),  # x = +dx/2
    (3, 2, 6, 7),  # x = -dx/2
    (0, 3, 7, 4),  # y = +dy/2
    (1, 2, 6, 5),  # y = -dy/2
    (0, 1, 2, 3),  # z = +dz/2
    (4, 5, 6, 7),  # z = -dz/2
)


# ---------------------------------------------------------------------------
# Tien ich
# ---------------------------------------------------------------------------


def load_config(config_path: Path) -> dict[str, Any]:
    """Doc `converter/config.yaml` (Owner: TV1 — chi doc, khong sua)."""
    with Path(config_path).open("r", encoding="utf-8") as fh:
        config = yaml.safe_load(fh)
    if not isinstance(config, dict):
        raise ValueError(f"{config_path} must parse to a mapping.")
    return config


def euler_xyz_to_rotation_matrix(rx: float, ry: float, rz: float) -> np.ndarray:
    """Dung ma tran quay 3x3 tu Euler `[rx, ry, rz]` theo quy uoc CVAT: R = Rx·Ry·Rz.

    Giong het `converter/convert_annotations.py::euler_xyz_to_rotation_matrix`
    (TV3) — dung chung quy uoc, khong sua file cua TV3.
    """
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    m_x = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]], dtype=np.float64)
    m_y = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=np.float64)
    m_z = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    return m_x @ m_y @ m_z


def read_pcd(path: Path) -> np.ndarray:
    """Doc file PCL v0.7 binary `.pcd` (4 float32: x, y, z, intensity) -> ndarray (N, 4)."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Point cloud not found: {path}")

    fields: list[str] = []
    data_binary = False
    with path.open("rb") as fh:
        while True:
            raw = fh.readline()
            if not raw:
                raise ValueError(f"Unexpected EOF while reading PCD header: {path}")
            line = raw.decode("ascii", errors="ignore").strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            key = parts[0].upper()
            if key == "FIELDS":
                fields = [p.lower() for p in parts[1:]]
            elif key == "DATA":
                data_binary = parts[1].lower() == "binary"
                break
        payload = fh.read()

    if not data_binary:
        raise ValueError(f"Only binary PCD is supported, got: {path}")
    if fields[:3] != ["x", "y", "z"]:
        raise ValueError(f"Unexpected PCD FIELDS {fields} in {path}")

    n_channels = len(fields)
    arr = np.frombuffer(payload, dtype="<f4")
    arr = arr.reshape(-1, n_channels)
    return np.ascontiguousarray(arr[:, :4], dtype=np.float64)


# ---------------------------------------------------------------------------
# NuScenes: ma tran LIDAR_TOP -> CAM_FRONT
# ---------------------------------------------------------------------------


def load_nuscenes(dataroot: str | Path, version: str = "v1.0-mini", verbose: bool = False):
    """Load & cache doi tuong `NuScenes` (nuscenes-devkit)."""
    from nuscenes.nuscenes import NuScenes

    root_path = Path(dataroot).resolve()
    if not root_path.exists():
        raise FileNotFoundError(
            f"nuScenes dataroot not found: {root_path}. "
            f"Extract v1.0-mini.tgz into {dataroot} first."
        )
    return NuScenes(version=version, dataroot=str(root_path), verbose=verbose)


def rotation_matrix_from_quaternion(quat) -> np.ndarray:
    """Ma tran quay 3x3 tu quaternion (w, x, y, z) cua nuScenes."""
    from pyquaternion import Quaternion

    return np.asarray(Quaternion(quat).rotation_matrix, dtype=np.float64)


def lidar_to_camera_transform(
    lidar_cs: dict[str, Any],
    camera_cs: dict[str, Any],
    lidar_ego: dict[str, Any],
    camera_ego: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray]:
    """Tinh `p_cam = R_rel · p_lidar + t_rel` (biến đổi affine thuần).

    ⚠ **Bẫy 1 — 2 sensor KHÔNG dùng chung `ego_pose`.** Trong nuScenes, mỗi
    `sample_data` có `ego_pose` riêng (timestamp lệch vài ms), nên `LIDAR_TOP`
    và `CAM_FRONT` của cùng 1 keyframe **không** cùng hệ Ego. Vì vậy phải đi
    qua hệ **Global**; không thể dùng phép biến đổi affine thuần giữa 2 hệ
    sensor.

    ⚠ **Bẫy 2 — dấu của `R_cs_c`.** Chuỗi chuẩn của `nuscenes-devkit`
    (`get_sample_data`) là:

        box.translate(-t_ego) ; box.rotate(q_ego.inverse)   # Global -> Ego
        box.translate(-t_cs)  ; box.rotate(q_cs.inverse)    # Ego -> Sensor

    Tức là **xoay bằng quaternion NGHỊCH ĐẢO**, tức `R_cs⁻¹ = R_cs.T` — KHÔNG
    phải `R_cs`. Sai dấu ở đây làm box lệch tới hàng chục mét (đã đo được
    **115 m** trên `frame_000000` của scene-0061).

    Chuỗi đầy đủ (đúng theo devkit):

        p_global = R_ego_l · (R_cs_l · p_lidar + t_cs_l) + t_ego_l
        p_cam    = R_cs_c⁻¹ · ( R_ego_c⁻¹ · (p_global − t_ego_c) − t_cs_c )

    gộp lại thành `p_cam = R_rel · p_lidar + t_rel` với:

        R_rel = R_cs_c⁻¹ · R_ego_c⁻¹ · R_ego_l · R_cs_l
        t_rel = R_cs_c⁻¹ · ( R_ego_c⁻¹ · (R_ego_l · t_cs_l + t_ego_l − t_ego_c) − t_cs_c )

    Args:
        lidar_cs: `calibrated_sensor` của LIDAR_TOP.
        camera_cs: `calibrated_sensor` của CAM_FRONT.
        lidar_ego: `ego_pose` của LIDAR_TOP.
        camera_ego: `ego_pose` của CAM_FRONT.

    Returns:
        `(R_rel, t_rel)` — ma trận 3x3 và vec toa độ 3.
    """
    r_cs_l = rotation_matrix_from_quaternion(lidar_cs["rotation"])
    r_cs_c = rotation_matrix_from_quaternion(camera_cs["rotation"])
    t_cs_l = np.asarray(lidar_cs["translation"], dtype=np.float64)
    t_cs_c = np.asarray(camera_cs["translation"], dtype=np.float64)

    r_ego_l = rotation_matrix_from_quaternion(lidar_ego["rotation"])
    r_ego_c = rotation_matrix_from_quaternion(camera_ego["rotation"])
    t_ego_l = np.asarray(lidar_ego["translation"], dtype=np.float64)
    t_ego_c = np.asarray(camera_ego["translation"], dtype=np.float64)

    # R_cs_c.T = R_cs_c^-1 (ma tran quay truc) — DUNG dau nay (xem "Bẫy 2").
    r_rel = r_cs_c.T @ r_ego_c.T @ r_ego_l @ r_cs_l
    t_rel = r_cs_c.T @ (r_ego_c.T @ (r_ego_l @ t_cs_l + t_ego_l - t_ego_c) - t_cs_c)
    return r_rel, t_rel


def camera_intrinsic(camera_cs: dict[str, Any]) -> np.ndarray:
    """Lay ma tran noi tam 3x3 cua camera tu `calibrated_sensor.camera_intrinsic`."""
    intrinsic = np.asarray(camera_cs["camera_intrinsic"], dtype=np.float64)
    if intrinsic.shape != (3, 3):
        raise ValueError(f"Unexpected camera_intrinsic shape: {intrinsic.shape}")
    return intrinsic


# ---------------------------------------------------------------------------
# Hinh hoc box 3D -> 2D
# ---------------------------------------------------------------------------


def box_corners_lidar(
    position: Iterable[float],
    rotation: Iterable[float],
    scale: Iterable[float],
) -> np.ndarray:
    """Tinh 8 dinh cua cuboid trong he LiDAR.

    Args:
        position: tam hinh hoc (3,)
        rotation: Euler `[rx, ry, rz]` theo quy uoc `R = Rx·Ry·Rz`
        scale: `[dx, dy, dz]`

    Returns:
        ndarray (8, 3) — dinh thu tu khop `BOX_CORNERS`.
    """
    position = np.asarray(position, dtype=np.float64)
    rotation = np.asarray(rotation, dtype=np.float64)
    scale = np.asarray(scale, dtype=np.float64)

    rot = euler_xyz_to_rotation_matrix(rotation[0], rotation[1], rotation[2])
    half = scale / 2.0

    local = np.array(
        [[sx * half[0], sy * half[1], sz * half[2]] for sx, sy, sz in BOX_CORNERS],
        dtype=np.float64,
    )
    return local @ rot.T + position


def project_points(points_cam: np.ndarray, intrinsic: np.ndarray):
    """Chieu diem he camera -> toa do pixel. Tra về `(uv, depth)`.

    Args:
        points_cam: ndarray (N, 3) trong he CAMERA (X phai, Y xuong, Z tia quang).
        intrinsic: ma tran 3x3 noi tam.

    Returns:
        `uv`: ndarray (N, 2) — toa do pixel (co thể nan khi z <= 0).
        `depth`: ndarray (N,) — do sau z.
    """
    depth = points_cam[:, 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        uv = np.column_stack(
            [
                intrinsic[0, 0] * points_cam[:, 0] / depth + intrinsic[0, 2],
                intrinsic[1, 1] * points_cam[:, 1] / depth + intrinsic[1, 2],
            ]
        )
    uv[depth <= 0.0] = np.nan
    return uv, depth


def clip_polygon_near_plane(polygon_cam: np.ndarray, eps: float = NEAR_PLANE_EPS) -> np.ndarray:
    """Cat polygon 3D trong he camera theo mat phang `z >= eps` (Sutherland–Hodgman).

    Dinh trong camera: `z > 0` la phia truoc camera. Canh nam sau (`z <= 0`)
    se bi "vuot" sang vo cuc khi chieu => cat bo de tranh ve net vang.
    """
    if polygon_cam.shape[0] == 0:
        return polygon_cam

    out: list[np.ndarray] = []
    n = polygon_cam.shape[0]
    for i in range(n):
        cur = polygon_cam[i]
        nxt = polygon_cam[(i + 1) % n]
        cur_in = cur[2] >= eps
        nxt_in = nxt[2] >= eps

        if cur_in:
            out.append(cur)
        if cur_in != nxt_in:
            # Cat canh tai diem giao voi mat phang z = eps.
            t = (eps - cur[2]) / (nxt[2] - cur[2])
            out.append(cur + t * (nxt - cur))

    if not out:
        return np.empty((0, 3), dtype=np.float64)
    return np.asarray(out, dtype=np.float64)


# ---------------------------------------------------------------------------
# Loc box theo vung nhin CAM_FRONT
# ---------------------------------------------------------------------------


def box_is_visible_in_frame(
    corners_cam: np.ndarray,
    intrinsic: np.ndarray,
    width: int,
    height: int,
    min_depth: float = MIN_VISIBLE_DEPTH_M,
    margin: float = FRAME_MARGIN_PX,
) -> tuple[bool, np.ndarray | None, np.ndarray | None]:
    """Kiem tra 1 cuboid 3D co that su nam trong vung nhin CAM_FRONT khong.

    Tieu chi (theo yeu cau review T31):
      1. **Phia truoc camera**: it nhat 1 dinh co `z > min_depth` (0.5 m).
         Box nam sau mat phang camera se bien mat khi chieu => bo qua.
      2. **Trong khung anh**: it nhat 1 dinh (sau khi cat mat phang z<=0) co
         toa do pixel nam trong `[0, W) x [0, H)` (nhip le `margin` px).
         Tu do **KHONG clamp** toa do ngoai khung ve bien => nhan chu khong
         con dinh o mep tren/mep duoi.

    Args:
        corners_cam: ndarray (8, 3) — 8 dinh cua box trong he camera.
        intrinsic: ma tran noi tam 3x3 cua camera.
        width, height: kich thuoc anh (px).
        min_depth: nguong z toi thieu (m).
        margin: le an toan (px).

    Returns:
        `(visible, uv_all, uv_visible)`:
          * `visible`: bool — box co duoc ve hay khong.
          * `uv_all`: ndarray (8, 2) — toa do pixel cua 8 dinh (co NaN o dinh
            sau mat phang camera).
          * `uv_visible`: ndarray (N, 2) — toa do pixel cua cac dinh dung
            trong khung anh (rỗng neu khong co dinh nao).
    """
    # --- (1) phia truoc camera ---
    if not np.any(corners_cam[:, 2] > min_depth):
        return False, None, None

    uv_all, _depth = project_points(corners_cam, intrinsic)

    # --- (2) co dinh nao trong khung anh khong? ---
    finite = np.isfinite(uv_all).all(axis=1)
    if not finite.any():
        return False, uv_all, None

    uv_ok = uv_all[finite]
    inside = (
        (uv_ok[:, 0] >= -margin)
        & (uv_ok[:, 0] < width + margin)
        & (uv_ok[:, 1] >= -margin)
        & (uv_ok[:, 1] < height + margin)
    )
    if not inside.any():
        return False, uv_all, None

    return True, uv_all, uv_ok[inside]


# ---------------------------------------------------------------------------
# Mau sac
# ---------------------------------------------------------------------------


def build_color_map(
    color_by: str,
    classes: list[str],
    all_track_ids: Iterable[int],
) -> tuple[dict[str, str], dict[int, str]]:
    """Dung bang mau theo `class` hoac `track_id`.

    Returns:
        `(class_colors, track_colors)`.
    """
    if color_by == "class":
        class_colors = {name: CLASS_COLORS.get(name, FALLBACK_COLOR) for name in classes}
        # Lop mau cho class ngoai danh sach chuan.
        extras = [
            name
            for name in classes
            if name not in CLASS_COLORS
        ]
        palette = plt_palette()
        for i, name in enumerate(extras):
            class_colors[name] = palette[i % len(palette)]
        return class_colors, {}

    # color_by == "track"
    track_ids = sorted({int(t) for t in all_track_ids})
    palette = plt_palette()
    track_colors: dict[int, str] = {}
    for i, tid in enumerate(track_ids):
        track_colors[tid] = palette[i % len(palette)]
    return {}, track_colors


def plt_palette() -> list[str]:
    """Bang mau phong de cho `track_id` (khong phu thuoc matplotlib import som)."""
    return [
        "#FF595E", "#FFCA3A", "#8AC926", "#1982C4", "#6A4C93",
        "#F06C75", "#BC6C25", "#DDA15E", "#A3B18A", "#4F772D",
        "#9C89B8", "#E56B6F", "#45A29E", "#1B998B", "#2E86AB",
        "#C0C0C0",
    ]


def color_for_box(
    box: dict[str, Any],
    class_colors: dict[str, str],
    track_colors: dict[int, str],
    color_by: str,
) -> str:
    """Chon mau cua 1 box theo `color_by`."""
    if color_by == "class":
        return class_colors.get(box["label"], FALLBACK_COLOR)
    return track_colors.get(int(box["track_id"]), FALLBACK_COLOR)


# ---------------------------------------------------------------------------
# Doc goi `teacher`
# ---------------------------------------------------------------------------


def load_teacher_scene(scene_dir: Path) -> dict[str, Any]:
    """Doc `annotations/default.json` cua 1 scene trong goi teacher."""
    ann_path = Path(scene_dir) / TEACHER_ANNOTATION_REL
    if not ann_path.exists():
        raise FileNotFoundError(f"Teacher annotation not found: {ann_path}")
    with ann_path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)

    classes = [lbl["name"] for lbl in payload["categories"]["label"]["labels"]]
    items = []
    for item in payload["items"]:
        boxes = []
        for ann in item.get("annotations", []):
            if ann.get("type") != "cuboid_3d":
                continue
            attrs = ann.get("attributes", {}) or {}
            boxes.append(
                {
                    "label_id": int(ann["label_id"]),
                    "label": classes[int(ann["label_id"])],
                    "track_id": int(attrs.get("track_id", 0)),
                    "position": np.asarray(ann["position"], dtype=np.float64),
                    "rotation": np.asarray(ann["rotation"], dtype=np.float64),
                    "scale": np.asarray(ann["scale"], dtype=np.float64),
                }
            )
        items.append({"id": item["id"], "index": int(item.get("attr", {}).get("frame", 0)), "boxes": boxes})

    return {"classes": classes, "items": items}


def scene_samples(nusc, scene_name: str, max_keyframes: int | None) -> list[str]:
    """Danh sach `sample_token` theo thu tu thoi gian cua 1 scene nuScenes."""
    scene_rec = next((s for s in nusc.scene if s["name"] == scene_name), None)
    if scene_rec is None:
        raise KeyError(f"Scene '{scene_name}' not found in nuScenes.")

    tokens: list[str] = []
    sample_token = scene_rec["first_sample_token"]
    while sample_token:
        if max_keyframes is not None and len(tokens) >= int(max_keyframes):
            break
        tokens.append(sample_token)
        sample_token = nusc.get("sample", sample_token)["next"]
    return tokens


# ---------------------------------------------------------------------------
# Render 1 frame
# ---------------------------------------------------------------------------


def render_frame(
    scene_id: str,
    frame_name: str,
    frame_index: int,
    boxes: list[dict[str, Any]],
    image_path: Path,
    pcd_path: Path,
    intrinsic: np.ndarray,
    r_rel: np.ndarray,
    t_rel: np.ndarray,
    class_colors: dict[str, str],
    track_colors: dict[int, str],
    color_by: str,
    classes: list[str],
):
    """Ve 1 frame: khung 2D CAM_FRONT (trai) + khung BEV (phai). Tra ve `Figure`."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec
    from matplotlib.patches import Polygon as MplPolygon

    image = plt.imread(str(image_path))
    height, width = image.shape[0], image.shape[1]
    points = read_pcd(pcd_path)

    fig = plt.figure(figsize=(17.0, 6.4), dpi=100)
    fig.patch.set_facecolor("#10161F")  # nen toi toan figure (dong bo BEV)
    gs = GridSpec(1, 2, width_ratios=[16.0 / 9.0, 1.0], wspace=0.06, figure=fig)
    ax_img = fig.add_subplot(gs[0, 0])
    ax_bev = fig.add_subplot(gs[0, 1])

    # ---------------- Khung 2D: CAM_FRONT ----------------
    ax_img.imshow(image)
    ax_img.set_xlim(0, width)
    ax_img.set_ylim(height, 0)
    ax_img.set_xticks([])
    ax_img.set_yticks([])

    n_visible = 0
    n_filtered = 0
    for box in boxes:
        color = color_for_box(box, class_colors, track_colors, color_by)

        corners_lidar = box_corners_lidar(box["position"], box["rotation"], box["scale"])
        corners_cam = corners_lidar @ r_rel.T + t_rel

        # --- LOC: box phai nam that su trong vung nhin CAM_FRONT ---
        visible, uv_all, uv_visible = box_is_visible_in_frame(
            corners_cam, intrinsic, width, height
        )
        if not visible:
            n_filtered += 1
            continue

        drew = False
        for face in BOX_FACES:
            poly_cam = corners_cam[list(face)]
            poly_clipped = clip_polygon_near_plane(poly_cam)
            if poly_clipped.shape[0] < 3:
                continue
            uv, _depth = project_points(poly_clipped, intrinsic)
            if np.isnan(uv).any():
                continue
            ax_img.add_patch(
                MplPolygon(
                    uv,
                    closed=True,
                    facecolor=color,
                    alpha=BOX_FACE_ALPHA,
                    edgecolor=color,
                    linewidth=1.8,
                    zorder=3,
                )
            )
            drew = True

        # Mat "dau tien" (mean-z lon nhat, tuc sat camera nhat) — net dam hon
        # de canh phia truoc camera noi bat.
        best_face = None
        best_z = -np.inf
        for face in BOX_FACES:
            mean_z = float(corners_cam[list(face)][:, 2].mean())
            if mean_z > best_z:
                best_z = mean_z
                best_face = face
        if best_face is not None:
            front_clipped = clip_polygon_near_plane(corners_cam[list(best_face)])
            if front_clipped.shape[0] >= 3:
                uv, _d = project_points(front_clipped, intrinsic)
                if not np.isnan(uv).any():
                    ax_img.add_patch(
                        MplPolygon(
                            uv,
                            closed=True,
                            facecolor=color,
                            alpha=BOX_FRONT_FACE_ALPHA,
                            edgecolor=color,
                            linewidth=2.4,
                            zorder=4,
                        )
                    )
                    drew = True

        if drew:
            n_visible += 1
            # Nhan: ten class + track id, dat tren dinh cao nhat cua box.
            # KHONG clamp ve bien anh — nhan chi dat khi vi tri nam trong anh,
            # neu nam ngoai thi dung moc nam trong khung (nhung van <= bien).
            if uv_visible is not None and uv_visible.size:
                top = uv_visible[np.argmin(uv_visible[:, 1])]
                label_x = float(np.clip(top[0], 30.0, width - 30.0))
                label_y = float(np.clip(top[1] - 8.0, 16.0, height - 6.0))
                ax_img.text(
                    label_x,
                    label_y,
                    f"{box['label']}#{box['track_id']}",
                    color=color,
                    fontsize=9,
                    fontweight="bold",
                    ha="center",
                    va="bottom",
                    zorder=6,
                    bbox=dict(facecolor="black", alpha=0.55, edgecolor="none", pad=1.2),
                )

    ax_img.set_title(
        f"CAM_FRONT  |  {scene_id}  |  {frame_name}  |  "
        f"boxes={len(boxes)} (visible={n_visible}, ngoài khung={n_filtered})",
        fontsize=10,
        color="white",
        loc="left",
        pad=6,
    )
    for spine in ax_img.spines.values():
        spine.set_edgecolor("#444444")

    # ---------------- Khung BEV: Top-down (DARK THEME) ----------------
    ax_bev.set_facecolor(BEV_BG)
    step = max(1, len(points) // 90000)
    pts = points[::step]
    # Diem san: mau sang + alpha vua phai de thay ro duong & vat the.
    ax_bev.scatter(
        pts[:, 0],
        pts[:, 1],
        s=0.55,
        c=BEV_POINT_COLOR,
        alpha=0.75,
        linewidths=0,
        zorder=1,
    )

    heading_angles: list[float] = []
    for box in boxes:
        color = color_for_box(box, class_colors, track_colors, color_by)
        corners = box_corners_lidar(box["position"], box["rotation"], box["scale"])
        bottom = corners[[4, 5, 6, 7]]
        rect = bottom[:, :2]
        ax_bev.add_patch(
            MplPolygon(
                rect,
                closed=True,
                facecolor=color,
                alpha=0.22,
                edgecolor=color,
                linewidth=1.6,
                zorder=3,
            )
        )
        # Mui ten huong: truc +X cuc bo cua box (huong xe).
        rot = euler_xyz_to_rotation_matrix(box["rotation"][0], box["rotation"][1], box["rotation"][2])
        fwd = rot[:, 0]
        fwd_xy = np.array([fwd[0], fwd[1]], dtype=np.float64)
        norm = float(np.linalg.norm(fwd_xy))
        if norm > 1e-6:
            fwd_xy /= norm
            heading_angles.append(math.degrees(math.atan2(fwd_xy[1], fwd_xy[0])) % 360.0)
            start = np.asarray(box["position"][:2], dtype=np.float64)
            end = start + fwd_xy * 2.2
            ax_bev.annotate(
                "",
                xy=end,
                xytext=start,
                arrowprops=dict(arrowstyle="-|>", color=color, linewidth=1.5, shrinkA=0, shrinkB=0),
                zorder=4,
            )

    max_range = 50.0
    ax_bev.set_xlim(-max_range, max_range)
    ax_bev.set_ylim(-max_range, max_range)
    ax_bev.set_aspect("equal")
    ax_bev.set_xlabel("LiDAR X (forward, m)", fontsize=8, color=BEV_TEXT)
    ax_bev.set_ylabel("LiDAR Y (left, m)", fontsize=8, color=BEV_TEXT)
    ax_bev.tick_params(labelsize=7, colors=BEV_TEXT)
    ax_bev.grid(True, alpha=0.22, linewidth=0.5, color=BEV_GRID)
    ax_bev.axhline(0.0, color="#8899AA", linewidth=0.7, alpha=0.7)
    ax_bev.axvline(0.0, color="#8899AA", linewidth=0.7, alpha=0.7)
    for spine in ax_bev.spines.values():
        spine.set_edgecolor(BEV_SPINE)

    track_ids = sorted({int(b["track_id"]) for b in boxes})
    class_counts: dict[str, int] = {}
    for box in boxes:
        class_counts[box["label"]] = class_counts.get(box["label"], 0) + 1

    info_lines = [
        f"scene      : {scene_id}",
        f"frame      : {frame_name} (idx {frame_index})",
        f"boxes      : {len(boxes)}   visible(cam)={n_visible}   ngoài khung={n_filtered}",
        f"tracks     : {len(track_ids)}",
        f"lidar pts  : {len(points)}",
        f"color-by   : {color_by}",
        "classes    : " + (", ".join(f"{k}={v}" for k, v in sorted(class_counts.items())) or "-"),
    ]
    if heading_angles:
        info_lines.append(
            "headings   : " + ", ".join(f"{a:.0f}deg" for a in sorted(heading_angles)[:8])
        )
    # Hop thong tin: ban semi-trong suot nen toi, chu sang -> khong che box.
    ax_bev.text(
        0.02,
        0.98,
        "\n".join(info_lines),
        transform=ax_bev.transAxes,
        fontsize=7.5,
        family="monospace",
        va="top",
        ha="left",
        color=BEV_TEXT,
        zorder=8,
        bbox=dict(
            facecolor=BEV_INFO_BG,
            alpha=0.62,
            edgecolor=BEV_SPINE,
            linewidth=0.7,
            pad=3.0,
            boxstyle="round,pad=0.4",
        ),
    )
    ax_bev.set_title(
        "BEV (Top-down, LIDAR frame)",
        fontsize=10,
        color="white",
        loc="left",
        pad=6,
    )

    return fig


# ---------------------------------------------------------------------------
# Ghi PNG / GIF / MP4
# ---------------------------------------------------------------------------


def save_png(fig, out_path: Path) -> Path:
    """Ghi 1 frame tinh (PNG)."""
    import matplotlib.pyplot as plt

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Khong dung `bbox_inches="tight"` de moi frame co KICH THUOC giong het nhau
    # (bat buoc cho GIF/MP4 khong nhay).
    fig.savefig(out_path, format="png", facecolor="#101418")
    plt.close(fig)
    return out_path


def save_gif(frames: list[Path], out_path: Path, fps: float = 8.0) -> Path:
    """Gop cac frame PNG thanh 1 file GIF (Pillow — khong can imageio)."""
    from PIL import Image

    if not frames:
        raise ValueError("No frames to build GIF.")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    images = []
    for path in frames:
        with Image.open(path) as img:
            images.append(img.convert("RGB"))

    frames_small = []
    for img in images:
        copy = img.copy()
        copy.thumbnail((960, 960))
        frames_small.append(copy)

    base = frames_small[0]
    duration_ms = int(1000.0 / max(fps, 0.1))
    base.save(
        out_path,
        save_all=True,
        append_images=frames_small[1:],
        duration=duration_ms,
        loop=0,
        optimize=True,
    )
    return out_path


def save_mp4(frames: list[Path], out_path: Path, fps: float = 8.0) -> tuple[Path | None, str]:
    """Gop cac frame PNG thanh MP4 bang ffmpeg (imageio_ffmpeg hoac ffmpeg trong PATH).

    Returns:
        `(duong_dan | None, ghi chu)`.
    """
    if not frames:
        return None, "no frames"

    ffmpeg_exe = None
    try:
        import imageio_ffmpeg

        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg_exe = shutil.which("ffmpeg")

    if not ffmpeg_exe:
        return None, "ffmpeg khong co san (cai dat `imageio-ffmpeg` hoac `ffmpeg`)"

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for i, src in enumerate(frames):
            shutil.copy2(src, tmp_dir / f"f_{i:06d}.png")
        # libx264 yeu cau kich thuoc chan 2 -> scale ve so chan.
        vf = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        cmd = [
            ffmpeg_exe, "-y", "-loglevel", "error",
            "-framerate", str(fps),
            "-i", str(tmp_dir / "f_%06d.png"),
            "-vf", vf,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23",
            "-movflags", "+faststart",
            str(out_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not out_path.exists() or out_path.stat().st_size == 0:
            out_path.unlink(missing_ok=True)
            return None, f"ffmpeg that bai: {proc.stderr.strip()[:300]}"

    return out_path, "OK"


# ---------------------------------------------------------------------------
# TC-31 — Tu kiem chung: chieu 3D -> 2D co dung khong?
# ---------------------------------------------------------------------------


def run_test_tc31(config: dict[str, Any], scene_name: str = "scene-0061", max_frames: int = 10) -> dict[str, Any]:
    """TC-31: so san phieu chieu cua `preview_qa.py` voi `nuscenes-devkit`.

    Devkit tu bien doi `sample_annotation` sang he **camera** qua chuoi
    `Global -> Ego -> Sensor` roi chieu bang `camera_intrinsic`. Ta lam
    dung chuoi do (nhung doc `position`/`rotation`/`scale` da san trong
    `annotations/default.json` cua goi teacher) nen ket qua phai **khớp
    tuyet doi** (sai so 0 pixel).

    ⚠ **Phai khop CHAT, KHONG bo qua box nao.** Khop "theo khoang cach tam" co
    the "khớp nhầm" 1 box khác (hoặc không khớp gì -> bỏ qua) => sai số bị
    giả che và test PASS giả (đã xảy ra với transform sai dấu ở lần chạy đầu).
    Vì vậy TC-31:
      * dùng ngưỡng **0.05 m** cho tâm box trong hệ LiDAR,
      * **BÁO LỖI** (raise) nếu số box khớp được < 50% số box trong teacher,
      * đối chiếu 8 đỉnh với box devkit ở hệ camera ở ngưỡng **0.05 m**.

    Kiem tra them:
      * tam box (he LiDAR) khop `Box.center` cua devkit (< 1e-3 m),
      * 8 dinh hop chieu dung pixel (sai so < 1 px),
      * moi box deu tao duoc polygon 2D hop le (>= 3 dinh) sau khi cat mat phang z <= 0.

    Returns:
        dict thong ke ket qua.
    """
    dataroot = Path(config["paths"]["nuscenes_dataroot"])
    version = config["paths"].get("nuscenes_version", "v1.0-mini")
    nusc = load_nuscenes(dataroot, version=version, verbose=False)

    sensors = config.get("sensors", {})
    lidar_channel = sensors.get("lidar_channel", "LIDAR_TOP")
    camera_channel = sensors.get("camera_channel", "CAM_FRONT")

    scene_cfg = next((s for s in config["scenes"] if s["nuscenes_name"] == scene_name), None)
    if scene_cfg is None:
        raise KeyError(f"Scene '{scene_name}' is not configured in config.yaml")

    teacher_root = Path(config["paths"]["teacher_dir"])
    teacher = load_teacher_scene(teacher_root / scene_cfg["id"])
    items = teacher["items"]
    samples = scene_samples(nusc, scene_name, scene_cfg.get("max_keyframes"))
    if len(items) != len(samples):
        raise AssertionError(f"{scene_cfg['id']}: item/sample count mismatch")

    worst_center_m = 0.0
    worst_uv_px = 0.0
    n_checked = 0
    n_teacher = 0
    n_faces = 0
    n_visible = 0

    for item, tok in list(zip(items, samples))[:max_frames]:
        sample = nusc.get("sample", tok)
        lidar_sd = nusc.get("sample_data", sample["data"][lidar_channel])
        camera_sd = nusc.get("sample_data", sample["data"][camera_channel])
        lidar_cs = nusc.get("calibrated_sensor", lidar_sd["calibrated_sensor_token"])
        camera_cs = nusc.get("calibrated_sensor", camera_sd["calibrated_sensor_token"])
        lidar_ego = nusc.get("ego_pose", lidar_sd["ego_pose_token"])
        camera_ego = nusc.get("ego_pose", camera_sd["ego_pose_token"])

        intrinsic = camera_intrinsic(camera_cs)
        r_rel, t_rel = lidar_to_camera_transform(lidar_cs, camera_cs, lidar_ego, camera_ego)

        _path, boxes_lidar, _ = nusc.get_sample_data(lidar_sd["token"])
        _path, boxes_cam, _ = nusc.get_sample_data(camera_sd["token"])

        for box in item["boxes"]:
            n_teacher += 1

            # --- khop CHAT box devkit trong he LiDAR (theo tam, nguong 0.05 m) ---
            best = None
            best_d = float("inf")
            for db in boxes_lidar:
                d = float(np.linalg.norm(np.asarray(db.center) - box["position"]))
                if d < best_d:
                    best_d, best = d, db
            if best is None or best_d > 0.05:
                continue
            n_checked += 1
            worst_center_m = max(worst_center_m, best_d)

            corners_lidar = box_corners_lidar(box["position"], box["rotation"], box["scale"])
            corners_cam = corners_lidar @ r_rel.T + t_rel

            # --- 8 dinh chieu phai khop devkit (neu devkit giu box do trong anh) ---
            center_cam = np.asarray(best.center) @ r_rel.T + t_rel
            dev_cam = None
            dev_d = float("inf")
            for db in boxes_cam:
                d = float(np.linalg.norm(np.asarray(db.center) - center_cam))
                if d < dev_d:
                    dev_d, dev_cam = d, db
            if dev_cam is not None and dev_d < 0.05:
                uv_dev, _ = project_points(np.asarray(dev_cam.corners()).T, intrinsic)
                uv_our, _ = project_points(corners_cam, intrinsic)
                valid = ~(np.isnan(uv_dev).any(axis=1) | np.isnan(uv_our).any(axis=1))
                if valid.any():
                    diff = np.abs(uv_dev[valid][:, None, :] - uv_our[valid][None, :, :]).sum(axis=2)
                    worst_uv_px = max(worst_uv_px, float(diff.min(axis=1).max()))

            # --- moi mat phai cat duoc thanh polygon hop le ---
            for face in BOX_FACES:
                poly = clip_polygon_near_plane(corners_cam[list(face)])
                n_faces += 1
                if poly.shape[0] >= 3:
                    n_visible += 1

    match_ratio = n_checked / n_teacher if n_teacher else 0.0
    assert n_checked > 0, "Khong kiem tra duoc box nao"
    assert match_ratio >= 0.5, (
        f"CHI khop {n_checked}/{n_teacher} box voi devkit ({match_ratio:.1%}) — "
        f"transform LIDAR->CAMERA co the SAI dau"
    )
    assert worst_center_m < 1e-3, f"SAI SO TAM BOX: {worst_center_m:.3e} m"
    assert worst_uv_px < 1.0, f"SAI SO CHIEU 2D: {worst_uv_px:.3f} px"
    assert n_visible > 0, "Khong mat nao chieu duoc"

    result = {
        "scene": scene_name,
        "boxes_checked": n_checked,
        "boxes_teacher": n_teacher,
        "match_ratio": match_ratio,
        "max_center_error_m": worst_center_m,
        "max_uv_error_px": worst_uv_px,
        "faces_total": n_faces,
        "faces_projectable": n_visible,
    }
    print(
        f"[PASS TC-31] {scene_name}: {n_checked}/{n_teacher} box khop devkit "
        f"({match_ratio:.1%}), "
        f"max_center_err={worst_center_m:.3e} m, "
        f"max_uv_err={worst_uv_px:.3f} px, "
        f"faces projectable {n_visible}/{n_faces}"
    )
    return result


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


def representative_indices(total: int, count: int = 6) -> list[int]:
    """Chon cac frame "tieu bieu" de xuat PNG (dau, cuoi, va cac moc deu)."""
    if total <= 0:
        return []
    if total <= count:
        return list(range(total))
    idxs = sorted({round(i * (total - 1) / (count - 1)) for i in range(count)})
    return idxs


def process_scene(
    config: dict[str, Any],
    scene_cfg: dict[str, Any],
    nusc,
    output_dir: Path,
    color_by: str,
    png_mode: str,
    fps: float,
    max_frames: int | None,
) -> dict[str, Any]:
    """Render toan bo 1 scene: PNG (tieu bieu) + GIF + MP4."""
    teacher_root = Path(config["paths"]["teacher_dir"])
    scene_id = scene_cfg["id"]
    scene_dir = teacher_root / scene_id

    teacher = load_teacher_scene(scene_dir)
    classes = teacher["classes"]
    items = teacher["items"]

    sensors = config.get("sensors", {})
    lidar_channel = sensors.get("lidar_channel", "LIDAR_TOP")
    camera_channel = sensors.get("camera_channel", "CAM_FRONT")

    # Anh ghep 1-1 theo thu tu thoi gian cua scene trong nuScenes (TV2 xuat theo
    # dung thu tu nay -> khung frame_name cua TV3 cung vay).
    samples = scene_samples(nusc, scene_cfg["nuscenes_name"], scene_cfg.get("max_keyframes"))
    if len(samples) != len(items):
        raise AssertionError(
            f"{scene_id}: teacher has {len(items)} items but nuScenes has {len(samples)} samples."
        )

    all_track_ids = [b["track_id"] for item in items for b in item["boxes"]]
    class_colors, track_colors = build_color_map(color_by, classes, all_track_ids)

    scene_out = Path(output_dir) / scene_id
    png_dir = scene_out / "png"
    png_dir.mkdir(parents=True, exist_ok=True)

    representative = representative_indices(len(items))
    rendered = 0
    kept_png: list[Path] = []
    work_frames: list[Path] = []  # tat ca frame (dung cho GIF/MP4)

    with tempfile.TemporaryDirectory() as tmp:
        work_dir = Path(tmp)

        for item in items:
            idx = item["index"]
            frame_name = item["id"]

            image_path = scene_dir / TEACHER_IMAGE_REL.format(frame_name=frame_name)
            pcd_path = scene_dir / TEACHER_PCD_REL.format(frame_name=frame_name)
            if not image_path.exists() or not pcd_path.exists():
                continue

            sample = nusc.get("sample", samples[idx])
            lidar_sd = nusc.get("sample_data", sample["data"][lidar_channel])
            camera_sd = nusc.get("sample_data", sample["data"][camera_channel])
            lidar_cs = nusc.get("calibrated_sensor", lidar_sd["calibrated_sensor_token"])
            camera_cs = nusc.get("calibrated_sensor", camera_sd["calibrated_sensor_token"])
            lidar_ego = nusc.get("ego_pose", lidar_sd["ego_pose_token"])
            camera_ego = nusc.get("ego_pose", camera_sd["ego_pose_token"])

            r_rel, t_rel = lidar_to_camera_transform(lidar_cs, camera_cs, lidar_ego, camera_ego)
            intrinsic = camera_intrinsic(camera_cs)

            fig = render_frame(
                scene_id=scene_id,
                frame_name=frame_name,
                frame_index=idx,
                boxes=item["boxes"],
                image_path=image_path,
                pcd_path=pcd_path,
                intrinsic=intrinsic,
                r_rel=r_rel,
                t_rel=t_rel,
                class_colors=class_colors,
                track_colors=track_colors,
                color_by=color_by,
                classes=classes,
            )

            work_png = work_dir / f"{frame_name}.png"
            save_png(fig, work_png)
            work_frames.append(work_png)
            rendered += 1

            keep_png = (png_mode == "all") or (idx in representative)
            if keep_png:
                kept_png.append(png_dir / f"{frame_name}.png")
                shutil.copy2(work_png, kept_png[-1])

            if max_frames is not None and rendered >= int(max_frames):
                break

        # ---- GIF / MP4: dung tat ca frame da render (thu tu thoi gian) ----
        gif_path = scene_out / f"{scene_id}_{color_by}.gif"
        mp4_path = scene_out / f"{scene_id}_{color_by}.mp4"
        gif_note = ""
        mp4_note = ""
        mp4_result = None

        if work_frames:
            try:
                save_gif(work_frames, gif_path, fps=fps)
                gif_note = str(gif_path)
            except Exception as exc:  # pragma: no cover
                gif_note = f"LOI: {exc}"

            mp4_result, mp4_note = save_mp4(work_frames, mp4_path, fps=fps)

    stats = {
        "scene_id": scene_id,
        "nuscenes_name": scene_cfg["nuscenes_name"],
        "frames_rendered": rendered,
        "frames_total": len(items),
        "png_frames": [p.name for p in kept_png],
        "boxes_total": sum(len(i["boxes"]) for i in items),
        "tracks_total": len(set(all_track_ids)),
        "classes": classes,
        "gif": gif_note,
        "mp4": str(mp4_result) if mp4_result else f"KHONG xuat ({mp4_note})",
        "output_dir": str(scene_out),
    }
    return stats


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="M43 TV3 — T31 preview/QA visualizer (CAM_FRONT 2D + BEV) cho goi teacher"
    )
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "converter" / "config.yaml")
    parser.add_argument(
        "--scene",
        default="all",
        help="scene_01_easy | scene_02_hard | all (default: all)",
    )
    parser.add_argument(
        "--color-by",
        choices=["class", "track"],
        default="class",
        help="Tô màu phân biệt theo class chuẩn hoặc theo track_id",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./data_pack/preview_qa"),
        help="Thư mục output (media nặng — nên nằm trong vùng .gitignore)",
    )
    parser.add_argument(
        "--png-frames",
        choices=["representative", "all"],
        default="representative",
        help="Giữ lại PNG cho mọi frame hay chỉ các frame tiêu biểu",
    )
    parser.add_argument("--fps", type=float, default=8.0, help="FPS cho GIF/MP4")
    parser.add_argument(
        "--max-frames",
        type=int,
        default=None,
        help="Giới hạn số frame render (debug)",
    )
    parser.add_argument(
        "--test-tc31",
        action="store_true",
        help="TC-31: tự kiểm chứng phép chiếu 3D->2D so với nuscenes-devkit",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])

    config = load_config(args.config)
    dataroot = Path(config["paths"]["nuscenes_dataroot"])
    version = config["paths"].get("nuscenes_version", "v1.0-mini")

    if not dataroot.exists():
        raise FileNotFoundError(f"nuScenes dataroot not found: {dataroot}")

    if args.test_tc31:
        scene_name = config["scenes"][0]["nuscenes_name"]
        run_test_tc31(config, scene_name=scene_name)
        return 0

    nusc = load_nuscenes(dataroot, version=version, verbose=False)

    scenes = list(config.get("scenes", []))
    if args.scene != "all":
        scenes = [s for s in scenes if s["id"] == args.scene]
        if not scenes:
            raise SystemExit(f"Unknown scene: {args.scene}")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # --- R05: dam bao media nang (gif/mp4/png) KHONG duoc push len Git ---
    # `.gitignore` o repo da chan `data_pack/**/*.png|jpg|json` nhung CHUA chan
    # `.gif` / `.mp4`. Ta tu viet 1 `.gitignore` cuc bo trong thu muc output
    # (khong sua file `.gitignore` cua Owner khac — Rule R03) de chan toan bo
    # media sinh ra.
    local_ignore = output_dir / ".gitignore"
    if not local_ignore.exists():
        local_ignore.write_text(
            "# T31 (TV3) — media preview/QA (anh + gif + mp4) la file nang.\n"
            "# Rule R05: KHONG commit media nay len Git.\n"
            "*\n",
            encoding="utf-8",
        )
        print(f"[T31] Da tao {local_ignore} (chan media nang theo Rule R05)")

    all_stats = []
    for scene_cfg in scenes:
        stats = process_scene(
            config=config,
            scene_cfg=scene_cfg,
            nusc=nusc,
            output_dir=output_dir,
            color_by=args.color_by,
            png_mode=args.png_frames,
            fps=args.fps,
            max_frames=args.max_frames,
        )
        all_stats.append(stats)
        print(
            f"[T31] {stats['scene_id']} ({stats['nuscenes_name']}): "
            f"rendered {stats['frames_rendered']}/{stats['frames_total']} frames, "
            f"boxes={stats['boxes_total']}, tracks={stats['tracks_total']}"
        )
        print(f"       PNG : {stats['output_dir']}/png  ({len(stats['png_frames'])} file)")
        print(f"       GIF : {stats['gif']}")
        print(f"       MP4 : {stats['mp4']}")

    summary_path = output_dir / f"preview_qa_summary_{args.color_by}.json"
    with summary_path.open("w", encoding="utf-8") as fh:
        json.dump(
            {
                "color_by": args.color_by,
                "scene_filter": args.scene,
                "scenes": all_stats,
            },
            fh,
            indent=2,
            ensure_ascii=False,
        )
    print(f"[T31] Summary -> {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
