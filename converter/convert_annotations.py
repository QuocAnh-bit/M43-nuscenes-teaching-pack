#!/usr/bin/env python3
"""T06 / T09 — nuScenes 3D annotations -> CVAT Datumaro 3D converter for M43.

File Owner: TV3 (Lõi 3D & Converter) — Rule R03 / R04 / R07.

Locked interface with `converter/build_pack.py` (TV1, commit 46aa5b0):
    export_scene_annotations(config: dict, scene_cfg: dict, frames: list[dict], out_json: Path) -> dict
        Writes Datumaro 3D JSON to `out_json` and returns summary stats.

`frames` is the ordered list produced by TV2 (`converter/lidar_media.py`):
    [{"index": 0, "frame_name": "frame_000000", "sample_token": "...", "lidar_token": "...", ...}, ...]

===========================================================================
T06 — TOÁN HỌC: CHUỖI BIẾN ĐỔI TỌA ĐỘ & QUY ƯỚC GÓC / KÍCH THƯỚC BOX
===========================================================================

1) HỆ TOẠ ĐỘ TRONG nuScenes
--------------------------
nuScenes định nghĩa 3 hệ toạ độ lồng nhau, mỗi hệ gắn với một frame vật lý:

  * Global  — gốc toả độ "thế giới" của bản đồ, dùng cho bản đồ HD.
              Mọi `sample_annotation.translation` (tâm box) và
              `sample_annotation.rotation` (hướng box) đều được biểu diễn
              trong hệ này.

  * Ego    — gắn với `ego_pose`: gốc là vị trí của sensor chủ động (xe),
              Z hướng lên trời, X là hướng tiến của xe.
              `ego_pose.rotation` (quaternion) mô tả phương hướng của xe so với Global.

  * Sensor (LiDAR) — gắn với `calibrated_sensor`: gốc là tâm quang học của
              LIDAR_TOP, X hướng tiến của tia quét đầu tiên, Y sang trái,
              Z lên trên. Đây là hệ mà file `.pcd` của TV2 nằm trong đó.

2) CHUỖI BIẾN ĐỔI: GLOBAL -> EGO -> LIDAR_TOP
---------------------------------------------
Biến đổi **điểm** từ Global sang hệ Ego (phép quay + tịnh tiến):

        p_ego = R_ego⁻¹ · (p_global − t_ego)

  trong đó R_ego = ma trận quay 3×3 từ quaternion `ego_pose.rotation`,
  t_ego = `ego_pose.translation`. Quy ước quaternion của nuScenes là
  (w, x, y, z) và biểu diễn phép quay **thụ động** (chuyển vector từ hệ
  con sang hệ cha bằng nghịch đảo), nên phải dùng `Quaternion(...).inverse`.

Biến đổi **điểm** từ Ego sang hệ LiDAR:

        p_lidar = R_cs⁻¹ · (p_ego − t_cs)

  với R_cs = ma trận quay từ `calibrated_sensor.rotation`, t_cs =
  `calibrated_sensor.translation`.

Do `t_cs` là **độ dời** (offset) của tâm LiDAR so với tâm Ego trong hệ Ego,
nên phép tịnh tiến này là bắt buộc — nếu chỉ quay mà bỏ qua tịnh tiến, tâm box
sẽ lệch vài chục centimet và "ôm" point cloud không khít.

Vậy tổng hợp (dùng cho cả tâm và hướng):

        p_lidar = R_cs⁻¹ · ( R_ego⁻¹ · (p_global − t_ego) − t_cs )

3) BIẾN ĐỔI HƯỚNG (QUATERNION)
------------------------------
Hướng của box cũng phải đi qua đúng chuỗi frame. Vì phép quay quanh một trục
đi qua gốc của frame, phép quay chỉ cần nhân quaternion (không cần tịnh tiến):

        q_lidar = q_cs⁻¹ · q_ego⁻¹ · q_global

  với q_ego = `ego_pose.rotation`, q_cs = `calibrated_sensor.rotation`,
  q_global = `sample_annotation.rotation`.

Đây chính là thứ tự nhân trong nuscenes-devkit (`nusc.get_sample_data()`):

        box.translate(-np.array(ego_pose.translation))
        box.rotate(Quaternion(ego_pose.rotation).inverse)
        box.translate(-np.array(cs.translation))
        box.rotate(Quaternion(cs.rotation).inverse)

(lưu ý devkit **dịch trước rồi xoay sau**, tức `R⁻¹(p − t)` — tương đương
với công thức ở mục 2. Xem thêm mục 7 về cách đọc đúng API của devkit).

4) QUATERNION -> EULER (YAW QUANH TRỤC Z)
-----------------------------------------
Quy ước yaw-pitch-roll của nuScenes (`pyquaternion`):

        yaw   = góc quanh trục Z (trục hướng lên), tính theo chiều ngược
                chiều kim đồng hồ khi nhìn từ trên xuống.
        pitch = góc nghiêng về phía trước (quanh trục Y)
        roll  = góc nghiêng về bên phải (quanh trục X)

Về mặt toán học, với quaternion (w, x, y, z) và quy ước yaw-pitch-roll của
pyquaternion:

        roll  = atan2(2(w·x + y·z), 1 − 2(x² + y²))
        pitch = asin( 2(w·y − z·x)  )
        yaw   = atan2(2(w·z + x·y), 1 − 2(y² + z²))

        (trong đó yaw là góc quanh trục Z, tính theo chiều ngược chiều kim
         đồng hồ nhìn từ trên xuống; yaw ∈ (−π, π])

Trong code ta dùng trực tiếp `q.yaw_pitch_roll[0]` của `pyquaternion` — đây
chính là biểu thức `atan2(2(w·z + x·y), 1 − 2(y² + z²))` ở trên.

**Vì sao CVAT nhận `rotation = [rx, ry, rz]` mà ta đặt `rx = ry = 0`?**
Vì yaw là góc quanh trục Z, mà trục Z của CVAT (Datumaro 3D) trùng với trục Z
của LiDAR (cả hai đều hướng lên). Vì vậy **rz = yaw**, còn rx (pitch quanh X)
và ry (roll quanh Y) bằng 0. Box trên mặt đất luôn chỉ xoay quanh Z.

Đơn vị: **radian** (CVAT Datumaro 3D dùng radian cho `rotation`).
Không cần cộng/trừ offset nào (không có "yaw offset" giống một số dataset khác).

5) THỨ TỰ KÍCH THƯỚC BOX — `[dx, dy, dz]`
-------------------------------------------
Đây là điểm hay sai nhất. nuScenes lưu `sample_annotation.size` theo thứ tự:

        size = [width (w), length (l), height (h)]

còn Datumaro 3D (`scale`) đòi hỏi theo thứ tự:

        scale = [dx (dài), dy (rộng), dz (cao)]

=> **phải đảo w và l**:

        scale = [l, w, h]  ==  [size[1], size[0], size[2]]

Kiểm chứng (samples/gt_lidar_frame_000017.json): một xe `vehicle.car` có
`size = [1.907, 4.727, 1.957]` (w, l, h) và `scale = [4.727, 1.907, 1.957]`
(l, w, h) — đúng như CVAT export `samples/cvat_datumaro3d_sample.json`.

6) VỊ TRÍ TÂM BOX — `translation` LÀ TÂM HÌNH HỘC
--------------------------------------------------
nuScenes định nghĩa `sample_annotation.translation` là **tâm hình hộc**
(center of the box) — KHÔNG phải tâm ở đáy.

Điều này đã được kiểm chứng trực tiếp trên source nuscenes-devkit 1.1.9
(`nuscenes/utils/data_classes.py`, class `Box`):

    def corners(self, wlh_factor=1.0):
        w, l, h = self.wlh * wlh_factor
        x_corners = l / 2 * np.array([1,  1,  1,  1, -1, -1, -1, -1])
        y_corners = w / 2 * np.array([1, -1, -1,  1,  1, -1, -1,  1])
        z_corners = h / 2 * np.array([1,  1, -1, -1,  1,  1, -1, -1])
        corners = np.vstack((x_corners, y_corners, z_corners))   # <- đối xứng quanh 0
        corners = np.dot(self.orientation.rotation_matrix, corners)
        corners[0, :] = corners[0, :] + x                        # <- cộng Box.center
        ...

Vì `z_corners` đối xứng quanh 0 và được cộng thẳng `Box.center`, nên
**`Box.center` chính là tâm hình hộc**. Không cần hiệu chỉnh +/- h/2 nào.

=> `position` đưa vào CVAT = `Box.center` sau khi biến đổi frame = đúng tâm
hình hộc trong hệ LiDAR.

7) HAI CÁCH BIẾN ĐỔI — TAY VÀ NUSCENES-DEVKIT
---------------------------------------------
**Cách A (tay, dùng trong module này):**

        p_lidar = R_cs⁻¹ · ( R_ego⁻¹ · (p_global − t_ego) − t_cs )

**Cách B (nuscenes-devkit, `nusc.get_sample_data(lidar_sd_token)`):**

        box.translate(-t_ego) ; box.rotate(q_ego.inverse)   # Global -> Ego
        box.translate(-t_cs)  ; box.rotate(q_cs.inverse)    # Ego -> Sensor

Hai cách **tương đương toán học**: `translate` rồi `rotate` bằng quaternion
nghịch đảo chính là `R⁻¹(p − t)`.

Lưu ý quan trọng khi đọc devkit: `nusc.get_boxes(sample_data_token)` **KHÔNG**
biến đổi frame — nó chỉ trả về `Box` ở hệ Global. Phép biến đổi frame nằm
riêng trong `get_sample_data()`. Module này dùng `get_sample_data()` cho
đường đối chiếu, và hàm `cross_check_against_devkit()` kiểm tra hai cách khớp
nhau tới ~1e-14 m.

8) BỘ LỌC (theo `converter/config.yaml`)
--------------------------------------
  * `class_mapping`: 23 class chi tiết của nuScenes -> 6 class chuẩn
    (`car, truck, bus, pedestrian, motorcycle, bicycle`). Class không nằm
    trong bảng mapping (barrier, trafficcone, debris, pushable_pullable,
    animal, ...) bị **loại bỏ** (không phải map sang `None` -> vẫn giữ).
  * `min_lidar_pts`: loại box có `num_lidar_pts < min_lidar_pts` (mặc định 5)
    — box quá xa hoặc bị che khuất hoàn toàn không có điểm LiDAR nào.
  * `max_distance_m`: loại box có khoảng cách gốc > ngưỡng (mặc định 60 m),
    tính bằng `hypot(x, y)` của tâm box trong hệ LiDAR.

9) `track_id` — ĐỊNH DANH ỔN ĐỊNH XUYÊN SUỐT CÁC FRAME
-------------------------------------------------------
CVAT dùng `group` để gom các annotation cùng một track trong các frame liên
tiếp. Ta ánh xạ `instance_token` (mã 32 hex của nuScenes) -> số nguyên
`track_id` **nhỏ nhất liên tiếp từ 0**, theo thứ tự xuất hiện lần đầu
trong scene (đi tuần tự frame tăng dần, trong mỗi frame theo thứ tự thời gian
của annotation). Nhờ vậy:
  * cùng một `instance_token` luôn cho cùng một `track_id` trong mọi frame
    (đúng yêu cầu "duy trì track_id" của scene-0103);
  * `track_id` là số nguyên liên tục, thuận tiện cho CVAT hiển thị track;
  * không phụ thuộc thứ tự khóa trong dict => chạy lại cho kết quả giống hệt.

10) ĐỊNH DẠNG ĐẦU RA — Datumaro 3D (`annotations/default.json`)
---------------------------------------------------------------
Cấu trúc bám đúng mẫu CVAT (`samples/cvat_datumaro3d_sample.json`):

    {
      "info": {},
      "categories": {
        "label": {"labels": [{"name": "car", "parent": "", "attributes": []}, ...],
                  "label_groups": [], "attributes": ["occluded"]},
        "points": {"items": []}
      },
      "items": [
        {"id": "frame_000000",
         "annotations": [{"id": 0, "type": "cuboid_3d", "attributes": {"occluded": false},
                          "group": <track_id>, "label_id": <0..5>,
                          "position": [x, y, z], "rotation": [0, 0, yaw],
                          "scale": [l, w, h]}],
         "attr": {"frame": 0},
         "point_cloud": {"path": "frame_000000.pcd"},
         "related_images": [{"path": "image_0.jpg"}]}
      ]
    }

  * `label_id` = chỉ số **0-based** trong `config["classes"]`
    (car=0, truck=1, bus=2, pedestrian=3, motorcycle=4, bicycle=5).
  * `items[].id` = tên frame **không đuôi file** (`frame_000000`) — khớp với
    `frame_name_template` của TV2 (Rule R07).
  * `items[].point_cloud.path` = `<frame_name>.pcd` (khớp file TV2 xuất).
  * `items[].related_images[].path` = `image_0.jpg` (tên ảnh đã được đổi
    sang `image_0.jpg` trong gói export Datumaro 3D của CVAT).

===========================================================================
T09 — CÁC HÀM CHÍNH
===========================================================================
  * `export_scene_annotations(config, scene_cfg, frames, out_json) -> dict`
        Hàm mà `build_pack.py` gọi. Ghi JSON + trả về thống kê.
  * `convert_sample_annotations(...)` -> list[dict]
        Biến đổi 1 frame, trả về các box đã lọc (dùng cho test 1 frame).
  * `build_track_id_map(...)` -> dict[str, int]
        Ánh xạ `instance_token` -> `track_id` ổn định.
  * `build_datumaro_3d(...)` -> dict
        Gom các frame thành cấu trúc JSON Datumaro 3D.
  * `run_test_tc05(config)` -> None
        TC-05: chạy thử trên **1 frame duy nhất** (`frame_000000` của
        `scene-0061`) để TV3 kiểm tra trước khi mở Pull Request.

===========================================================================
DÙNG THỬ
===========================================================================
    python converter/convert_annotations.py --test-tc05
    python converter/convert_annotations.py --export
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import yaml

# ---------------------------------------------------------------------------
# Hằng số & cấu hình đọc từ converter/config.yaml (Owner: TV1)
# ---------------------------------------------------------------------------

#: Số class chuẩn trong `config["classes"]`; `label_id` = chỉ số 0-based.
DEFAULT_CLASSES = ("car", "truck", "bus", "pedestrian", "motorcycle", "bicycle")

#: Tên file ảnh trong gói export Datumaro 3D của CVAT (samples/README.md §2).
CVAT_RELATED_IMAGE_NAME = "image_0.jpg"

#: Loại annotation 3D của CVAT Datumaro 3D.
CUBOID_3D_TYPE = "cuboid_3d"

_NUSC_CACHE: dict[tuple[str, str], Any] = {}


# ---------------------------------------------------------------------------
# Tiện ích
# ---------------------------------------------------------------------------


def load_config(config_path: Path) -> dict[str, Any]:
    """Đọc `converter/config.yaml` (không sửa file này — Owner: TV1)."""
    with Path(config_path).open("r", encoding="utf-8") as fh:
        config = yaml.safe_load(fh)
    if not isinstance(config, dict):
        raise ValueError(f"{config_path} must parse to a mapping.")
    return config


def load_nuscenes(dataroot: str | Path, version: str = "v1.0-mini", verbose: bool = False):
    """Load & cache đối tượng `NuScenes` (nuscenes-devkit)."""
    from nuscenes.nuscenes import NuScenes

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


def frame_name_for(config: dict[str, Any], index: int) -> str:
    """Sinh tên frame theo `sensors.frame_name_template` (Rule R07)."""
    template = config.get("sensors", {}).get("frame_name_template", "frame_{index:06d}")
    return template.format(index=index)


def annotations_for_sample(nusc, sample_token: str) -> list[dict[str, Any]]:
    """Trả về list annotation của 1 sample, theo đúng thứ tự nuScenes trả về.

    Dùng `sample["anns"]` (reverse index do nuscenes-devkit dựng sẵn) rồi
    `nusc.get("sample_annotation", token)` cho từng bản ghi.

    Lưu ý: `nusc.get("sample_annotation", X)` là getter **một bản ghi theo
    token**, không phải getter theo `sample_token` — gọi sai sẽ ném KeyError.
    """
    sample = nusc.get("sample", sample_token)
    return [nusc.get("sample_annotation", token) for token in sample["anns"]]


# ---------------------------------------------------------------------------
# T06 (phần toán học) — Quaternion -> Euler yaw quanh trục Z
# ---------------------------------------------------------------------------


def quaternion_yaw(q) -> float:
    """Trả về **yaw (radian) quanh trục Z** của một quaternion.

    Công thức (quy ước yaw-pitch-roll của `pyquaternion` / nuScenes):

        yaw = atan2(2(w·z + x·y), 1 − 2(y² + z²))

    với quaternion (w, x, y, z). Tương đương `q.yaw_pitch_roll[0]`.

    Tham khảo: samples/gt_lidar_frame_000017.json -> `rotation = [0, 0, yaw]`.
    """
    w, x, y, z = q.w, q.x, q.y, q.z
    return float(math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z)))


def quaternion_to_euler_xyz(q) -> list[float]:
    """Quaternion -> Euler `[rx, ry, rz]` (radian) theo thứ tự CVAT Datumaro 3D.

    * `rz` = yaw  = góc quanh trục Z  -> `atan2(2(wz + xy), 1 − 2(y² + z²))`
    * `ry` = pitch (theo quy ước ZYX của nuscenes) -> `asin(2(wy − zx))`
    * `rx` = roll  -> `atan2(2(wx + yz), 1 − 2(x² + y²))`

    Với box nằm trên mặt đất, `rx` và `ry` bằng 0, nên CVAT nhận `[0, 0, yaw]`.
    """
    w, x, y, z = q.w, q.x, q.y, q.z

    # --- roll (quanh trục X) ---
    sin_roll_cos_pitch = 2.0 * (w * x + y * z)
    cos_roll_cos_pitch = 1.0 - 2.0 * (x * x + y * y)
    roll = math.atan2(sin_roll_cos_pitch, cos_roll_cos_pitch)

    # --- pitch (quanh trục Y) ---
    sin_pitch = 2.0 * (w * y - z * x)
    sin_pitch = max(-1.0, min(1.0, sin_pitch))
    pitch = math.asin(sin_pitch)

    # --- yaw (quanh trục Z) ---
    sin_yaw_cos_pitch = 2.0 * (w * z + x * y)
    cos_yaw_cos_pitch = 1.0 - 2.0 * (y * y + z * z)
    yaw = math.atan2(sin_yaw_cos_pitch, cos_yaw_cos_pitch)

    return [float(roll), float(pitch), float(yaw)]


def scale_from_nuscenes_size(size) -> list[float]:
    """Đổi `sample_annotation.size` (w, l, h) -> CVAT `scale` (dx=l, dy=w, dz=h).

    nuScenes:  size = [width, length, height]
    Datumaro:  scale = [dài,   rộng,   cao  ]

    => **đảo w và l**: `scale = [size[1], size[0], size[2]]`
    """
    w, l, h = (float(v) for v in size)
    return [l, w, h]


# ---------------------------------------------------------------------------
# T06/T09 — Biến đổi Global -> Ego -> LiDAR_TOP
# ---------------------------------------------------------------------------


def transform_box_to_lidar(
    global_translation,
    global_rotation,
    ego_pose: dict[str, Any],
    calibrated_sensor: dict[str, Any],
):
    """Biến đổi 1 box từ hệ Global sang hệ LIDAR_TOP.

    Trả về `(center_lidar, q_lidar, size)` với:
      * `center_lidar`: ndarray (3,) — tâm box trong hệ LiDAR (m).
      * `q_lidar`: quaternion — hướng box trong hệ LiDAR.
      * `size`: (w, l, h) nguyên bản của nuScenes.

    Công thức (xem phần T06 ở đầu file):

        p_lidar = R_cs⁻¹ · ( R_ego⁻¹ · (p_global − t_ego) − t_cs )
        q_lidar = q_cs⁻¹ · q_ego⁻¹ · q_global
    """
    from pyquaternion import Quaternion

    q_ego = Quaternion(ego_pose["rotation"])
    q_cs = Quaternion(calibrated_sensor["rotation"])
    t_ego = np.asarray(ego_pose["translation"], dtype=np.float64)
    t_cs = np.asarray(calibrated_sensor["translation"], dtype=np.float64)

    # --- Tâm: Global -> Ego -> LiDAR ---
    p_global = np.asarray(global_translation, dtype=np.float64)
    p_ego = q_ego.inverse.rotate(p_global - t_ego)
    p_lidar = q_cs.inverse.rotate(p_ego - t_cs)

    # --- Hướng: nhân quaternion (phép quay quanh gốc) ---
    q_global = Quaternion(global_rotation)
    q_lidar = q_cs.inverse * q_ego.inverse * q_global

    return p_lidar, q_lidar


def box_from_devkit(
    nusc,
    sample_token: str,
    annotation: dict[str, Any],
) -> tuple[np.ndarray, Any, tuple[float, float, float]]:
    """Tam & huong box trong he LiDAR, **lay truc tiep tu nuscenes-devkit**.

    Dung `nusc.get_sample_data(lidar_sd_token)` — ham nay tra ve cac `Box`
    da duoc devkit bien doi sang he toa do cua sensor (LIDAR_TOP).

    Hai diem can luu y khi doc devkit (da kiem chung tren devkit 1.1.9):

    1. `nusc.get_boxes(sample_data_token)` **KHONG** bien doi frame — no chi
       tra ve `Box` o he Global. Chuyen doi frame duoc thuc hien rieng trong
       `get_sample_data()`, theo dung thu tu:

           box.translate(-t_ego) ; box.rotate(q_ego.inverse)   # Global -> Ego
           box.translate(-t_cs)  ; box.rotate(q_cs.inverse)    # Ego -> Sensor

       Day chinh la "dich truoc, xoay sau" — tuong duong cong thuc:

           p_sensor = R_cs^-1 . ( R_ego^-1 . (p_global - t_ego) - t_cs )

    2. `Box.center` cua devkit la **tam hinh hoc** cua hop (khong phai tam o
       day): `Box.corners()` bo tri `z_corners = h/2` doi xung quanh `center`.
       Do do `Box.center` sau khi bien doi frame chinh la gia tri ma ta can
       dua vao `position` cua CVAT — khong can hieu chinh them nua.
    """
    sample = nusc.get("sample", sample_token)
    lidar_sd_token = sample["data"]["LIDAR_TOP"]
    _data_path, boxes, _intrinsic = nusc.get_sample_data(lidar_sd_token)
    target = next(b for b in boxes if b.token == annotation["token"])

    size_wlh = np.asarray(target.wlh, dtype=np.float64)  # (w, l, h)
    center = np.asarray(target.center, dtype=np.float64)
    return center, target.orientation, (float(size_wlh[0]), float(size_wlh[1]), float(size_wlh[2]))


def cross_check_against_devkit(
    nusc,
    sample_token: str,
    annotation: dict[str, Any],
    ego: dict[str, Any],
    cs: dict[str, Any],
) -> dict[str, float]:
    """So tam & yaw tinh tay voi ket qua cua nuscenes-devkit.

    Ham nay la **bang chung** cho viec chuoi bien doi Global -> Ego -> LiDAR
    trong docstring T06 la dung: hai cach phai khop nhau toi ~1e-6 m va
    ~1e-6 rad.
    """
    manual_center, manual_q = transform_box_to_lidar(
        annotation["translation"], annotation["rotation"], ego, cs
    )
    devkit_center, devkit_q, _size = box_from_devkit(nusc, sample_token, annotation)

    center_err = float(np.linalg.norm(manual_center - devkit_center))
    yaw_err = abs(quaternion_yaw(manual_q) - quaternion_yaw(devkit_q))
    return {
        "center_error_m": center_err,
        "yaw_error_rad": yaw_err,
        "manual_center": [float(v) for v in manual_center],
        "devkit_center": [float(v) for v in devkit_center],
    }



# ---------------------------------------------------------------------------
# Lọc & mapping
# ---------------------------------------------------------------------------


def map_nuscenes_class(nuscenes_class: str, class_mapping: dict[str, Any]) -> str | None:
    """Map 1 class chi tiết của nuScenes sang 1 trong 6 class chuẩn.

    Trả về `None` nếu class không nằm trong bảng mapping (vd `movable_object.barrier`,
    `vehicle.moving_construction`...) -> box bị loại bỏ hoàn toàn.
    """
    mapped = class_mapping.get(nuscenes_class)
    if mapped is None:
        return None
    if mapped not in DEFAULT_CLASSES:
        raise ValueError(
            f"class_mapping['{nuscenes_class}'] = '{mapped}' is not one of {list(DEFAULT_CLASSES)}"
        )
    return str(mapped)


def passes_filter(
    num_lidar_pts: int,
    distance_m: float,
    min_lidar_pts: int,
    max_distance_m: float | None,
) -> str | None:
    """Kiểm tra 2 ngưỡng lọc. Trả về `None` nếu box hợp lệ, else lý do bị loại."""
    if num_lidar_pts < min_lidar_pts:
        return "few_points"
    if max_distance_m is not None and distance_m > max_distance_m:
        return "too_far"
    return None


# ---------------------------------------------------------------------------
# T09 — Ánh xạ instance_token -> track_id ổn định
# ---------------------------------------------------------------------------


def build_track_id_map(
    nusc,
    scene_cfg: dict[str, Any],
    frames: list[dict[str, Any]],
    class_mapping: dict[str, Any],
    min_lidar_pts: int,
    max_distance_m: float | None,
) -> dict[str, int]:
    """Dựng bảng `instance_token -> track_id` (số nguyên, ổn định xuyên scene).

    Quy tắc: duyệt frame theo thứ tự thời gian; trong mỗi frame duyệt các
    annotation theo thứ tự nuScenes trả về; `track_id` được cấp lần đầu
    xuất hiện, tăng dần từ 0.

    Chỉ những instance **vượt qua bộ lọc** mới được cấp `track_id` — nhờ vậy
    `track_id` trong JSON là liên tục, không có lỗ hổng, và cùng một instance
    luôn cho cùng một `track_id` ở mọi frame (yêu cầu của scene-0103).
    """
    track_ids: dict[str, int] = {}

    for frame in frames:
        sample_token = frame["sample_token"]
        sample = nusc.get("sample", sample_token)
        lidar_sd = nusc.get("sample_data", sample["data"]["LIDAR_TOP"])
        cs = nusc.get("calibrated_sensor", lidar_sd["calibrated_sensor_token"])
        ego = nusc.get("ego_pose", lidar_sd["ego_pose_token"])

        for ann in annotations_for_sample(nusc, sample_token):
            instance_token = ann["instance_token"]
            if instance_token in track_ids:
                continue

            category = nusc.get("category", nusc.get("instance", instance_token)["category_token"])
            if map_nuscenes_class(category["name"], class_mapping) is None:
                continue

            center, _q = transform_box_to_lidar(
                ann["translation"], ann["rotation"], ego, cs
            )
            distance = float(math.hypot(center[0], center[1]))
            if passes_filter(ann["num_lidar_pts"], distance, min_lidar_pts, max_distance_m):
                continue

            track_ids[instance_token] = len(track_ids)

    return track_ids


# ---------------------------------------------------------------------------
# T09 — Biến đổi 1 frame
# ---------------------------------------------------------------------------


def convert_sample_annotations(
    nusc,
    sample_token: str,
    class_mapping: dict[str, Any],
    classes: list[str],
    min_lidar_pts: int,
    max_distance_m: float | None,
    track_ids: dict[str, int] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Biến đổi toàn bộ annotation của 1 sample thành box ở hệ LiDAR.

    Trả về `(boxes, skipped)`:
      * `boxes`: list dict, mỗi dict gồm `position`, `rotation`, `scale`,
        `label`, `label_id`, `group` (track_id), `instance_token`, ...
      * `skipped`: đếm số box bị loại theo từng lý do
        (`unmapped`, `few_points`, `too_far`).

    Sắp xếp output theo `(label_id, distance_m)` — **khớp đúng thứ tự** của
    mẫu CVAT (`samples/gt_lidar_frame_000017.json`), giúp đối chiếu 1-1.
    """
    sample = nusc.get("sample", sample_token)
    lidar_sd = nusc.get("sample_data", sample["data"]["LIDAR_TOP"])
    cs = nusc.get("calibrated_sensor", lidar_sd["calibrated_sensor_token"])
    ego = nusc.get("ego_pose", lidar_sd["ego_pose_token"])

    boxes: list[dict[str, Any]] = []
    skipped = {"unmapped": 0, "few_points": 0, "too_far": 0}

    for ann in annotations_for_sample(nusc, sample_token):
        instance = nusc.get("instance", ann["instance_token"])
        category = nusc.get("category", instance["category_token"])
        raw_class = category["name"]

        label = map_nuscenes_class(raw_class, class_mapping)
        if label is None:
            skipped["unmapped"] += 1
            continue

        center, q_lidar = transform_box_to_lidar(
            ann["translation"], ann["rotation"], ego, cs
        )

        distance = float(math.hypot(center[0], center[1]))
        reason = passes_filter(ann["num_lidar_pts"], distance, min_lidar_pts, max_distance_m)
        if reason is not None:
            skipped[reason] += 1
            continue

        yaw = quaternion_yaw(q_lidar)
        label_id = classes.index(label)

        boxes.append(
            {
                "ann_token": ann["token"],
                "instance_token": ann["instance_token"],
                "nuscenes_class": raw_class,
                "label": label,
                "label_id": label_id,
                "position": [float(v) for v in center],
                "rotation": [0.0, 0.0, float(yaw)],
                "scale": scale_from_nuscenes_size(ann["size"]),
                "num_lidar_pts": int(ann["num_lidar_pts"]),
                "dist_m": round(distance, 2),
            }
        )

    boxes.sort(key=lambda b: (b["label_id"], b["dist_m"]))

    if track_ids is not None:
        for box in boxes:
            box["group"] = int(track_ids.get(box["instance_token"], -1))

    return boxes, skipped


# ---------------------------------------------------------------------------
# T09 — Dựng JSON Datumaro 3D
# ---------------------------------------------------------------------------


def build_datumaro_3d(
    frames: list[dict[str, Any]],
    per_frame_boxes: dict[str, list[dict[str, Any]]],
    classes: list[str],
) -> dict[str, Any]:
    """Gom các frame thành cấu trúc JSON Datumaro 3D giống hệt CVAT export.

    * `categories.label.labels` giữ **đúng thứ tự** `config["classes"]` — vì
      `label_id` là chỉ số 0-based trong danh sách này.
    * `items[].id` = tên frame không đuôi (`frame_000000`).
    * `items[].point_cloud.path` = `<frame_name>.pcd` (khớp file của TV2).
    * `items[].related_images[].path` = `image_0.jpg`.
    """
    labels = [{"name": name, "parent": "", "attributes": []} for name in classes]

    items: list[dict[str, Any]] = []
    for frame in frames:
        frame_name = frame["frame_name"]
        boxes = per_frame_boxes.get(frame_name, [])

        annotations: list[dict[str, Any]] = []
        for idx, box in enumerate(boxes):
            annotations.append(
                {
                    "id": idx,
                    "type": CUBOID_3D_TYPE,
                    "attributes": {"occluded": False},
                    "group": int(box.get("group", 0)),
                    "label_id": int(box["label_id"]),
                    "position": [round(float(v), 6) for v in box["position"]],
                    "rotation": [round(float(v), 6) for v in box["rotation"]],
                    "scale": [round(float(v), 6) for v in box["scale"]],
                }
            )

        items.append(
            {
                "id": frame_name,
                "annotations": annotations,
                "attr": {"frame": int(frame["index"])},
                "point_cloud": {"path": f"{frame_name}.pcd"},
                "related_images": [{"path": CVAT_RELATED_IMAGE_NAME}],
            }
        )

    return {
        "info": {},
        "categories": {
            "label": {
                "labels": labels,
                "label_groups": [],
                "attributes": ["occluded"],
            },
            "points": {"items": []},
        },
        "items": items,
    }


def write_datumaro_json(payload: dict[str, Any], out_json: Path) -> Path:
    """Ghi JSON ra đĩa (UTF-8, indent=1) và trả về đường dẫn."""
    out_json = Path(out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    with out_json.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, ensure_ascii=False)
    return out_json


# ---------------------------------------------------------------------------
# Hàm chính mà `converter/build_pack.py` gọi (Rule R04 — khoá interface)
# ---------------------------------------------------------------------------


def export_scene_annotations(
    config: dict[str, Any],
    scene_cfg: dict[str, Any],
    frames: list[dict[str, Any]],
    out_json: Path,
    nusc=None,
) -> dict[str, Any]:
    """Sinh `annotations/default.json` (Datumaro 3D) cho 1 scene.

    Args:
        config: dict đọc từ `converter/config.yaml`.
        scene_cfg: dict của scene trong `config["scenes"]`.
        frames: list frame metadata do TV2 (`lidar_media.export_scene_media`) trả về.
        out_json: đường dẫn file JSON đầu ra.
        nusc: (tuỳ chọn) instance `NuScenes` đã load sẵn — tránh load lại.

    Returns:
        dict thống kê: `scene_id`, `frames`, `total_boxes`, `by_class`,
        `skipped`, `track_count`, `out_json`.
    """
    dataroot = Path(config["paths"]["nuscenes_dataroot"])
    version = config["paths"].get("nuscenes_version", "v1.0-mini")
    if nusc is None:
        nusc = load_nuscenes(dataroot=dataroot, version=version, verbose=False)

    classes = list(config.get("classes", DEFAULT_CLASSES))
    class_mapping = dict(config.get("class_mapping", {}))
    filtering = config.get("filtering", {})
    min_lidar_pts = int(filtering.get("min_lidar_pts", 1))
    max_distance_m = filtering.get("max_distance_m")
    max_distance_m = float(max_distance_m) if max_distance_m is not None else None

    # Bảng track_id phải ổn định xuyên suốt scene -> dựng trước, cho toàn bộ frame.
    track_ids = build_track_id_map(
        nusc, scene_cfg, frames, class_mapping, min_lidar_pts, max_distance_m
    )

    per_frame_boxes: dict[str, list[dict[str, Any]]] = {}
    total_skipped = {"unmapped": 0, "few_points": 0, "too_far": 0}
    by_class: dict[str, int] = {}

    for frame in frames:
        boxes, skipped = convert_sample_annotations(
            nusc,
            frame["sample_token"],
            class_mapping,
            classes,
            min_lidar_pts,
            max_distance_m,
            track_ids=track_ids,
        )
        per_frame_boxes[frame["frame_name"]] = boxes
        for key, value in skipped.items():
            total_skipped[key] += value
        for box in boxes:
            by_class[box["label"]] = by_class.get(box["label"], 0) + 1

    payload = build_datumaro_3d(frames, per_frame_boxes, classes)
    out_path = write_datumaro_json(payload, out_json)

    total_boxes = sum(len(v) for v in per_frame_boxes.values())
    stats = {
        "scene_id": scene_cfg.get("id"),
        "nuscenes_name": scene_cfg.get("nuscenes_name"),
        "frames": len(frames),
        "total_boxes": total_boxes,
        "by_class": by_class,
        "skipped": total_skipped,
        "track_count": len(track_ids),
        "out_json": str(out_path),
    }
    return stats


# ---------------------------------------------------------------------------
# TC-05 — Chạy thử trên 1 frame duy nhất (frame_000000 của scene-0061)
# ---------------------------------------------------------------------------


def run_test_tc05(config: dict[str, Any], scene_name: str = "scene-0061") -> dict[str, Any]:
    """TC-05: sinh & kiểm tra annotation cho **1 frame** (`frame_000000`).

    Frame đầu tiên của `scene-0061` tương ứng `frame_000000` theo
    `frame_name_template` — đây là frame mà TV3 muốn kiểm tra trước khi mở PR.

    Kiểm tra tự động:
      * JSON đúng schema Datumaro 3D (có `categories`, `items`, `point_cloud`).
      * `label_id` nằm trong khoảng `[0, len(classes))`.
      * `items[].id` khớp `frame_000000` và `point_cloud.path` khớp tên file TV2.
      * `rotation` có dạng `[0, 0, yaw]` và `scale` đã đảo (l, w, h).
      * **Cross-check với nuscenes-devkit**: tâm & yaw tính tay phải khớp
        `nusc.get_sample_data()` tới ~1e-6 m / ~1e-6 rad — đây là bằng chứng
        máy cho chuỗi Global -> Ego -> LiDAR ở mục T06.
      * Mọi box đều vượt qua bộ lọc (`num_lidar_pts >= min_lidar_pts`,
        `dist <= max_distance_m`) và nằm trong bộ 6 class chuẩn.
    """
    dataroot = Path(config["paths"]["nuscenes_dataroot"])
    version = config["paths"].get("nuscenes_version", "v1.0-mini")
    nusc = load_nuscenes(dataroot=dataroot, version=version, verbose=False)

    classes = list(config.get("classes", DEFAULT_CLASSES))
    class_mapping = dict(config.get("class_mapping", {}))
    filtering = config.get("filtering", {})
    min_lidar_pts = int(filtering.get("min_lidar_pts", 1))
    max_distance_m = filtering.get("max_distance_m")
    max_distance_m = float(max_distance_m) if max_distance_m is not None else None

    scene_cfg = next(
        (s for s in config["scenes"] if s["nuscenes_name"] == scene_name),
        None,
    )
    if scene_cfg is None:
        raise KeyError(f"Scene '{scene_name}' is not configured in config.yaml")

    # Dựng đúng 1 frame đầu tiên, giống hệt cách TV2 đặt tên.
    scene_rec = next(s for s in nusc.scene if s["name"] == scene_name)
    sample = nusc.get("sample", scene_rec["first_sample_token"])
    lidar_channel = config.get("sensors", {}).get("lidar_channel", "LIDAR_TOP")
    camera_channel = config.get("sensors", {}).get("camera_channel", "CAM_FRONT")

    frames = [
        {
            "index": 0,
            "frame_name": frame_name_for(config, 0),
            "sample_token": sample["token"],
            "lidar_token": sample["data"][lidar_channel],
            "camera_token": sample["data"][camera_channel],
        }
    ]

    track_ids = build_track_id_map(
        nusc, scene_cfg, frames, class_mapping, min_lidar_pts, max_distance_m
    )
    boxes, skipped = convert_sample_annotations(
        nusc,
        frames[0]["sample_token"],
        class_mapping,
        classes,
        min_lidar_pts,
        max_distance_m,
        track_ids=track_ids,
    )

    payload = build_datumaro_3d(frames, {frames[0]["frame_name"]: boxes}, classes)

    # ---- Assertions (TC-05) ----
    assert payload["categories"]["label"]["labels"][0]["name"] == classes[0]
    assert len(payload["items"]) == 1
    item = payload["items"][0]
    assert item["id"] == "frame_000000", f"Unexpected frame id: {item['id']}"
    assert item["point_cloud"]["path"] == "frame_000000.pcd"
    assert item["related_images"][0]["path"] == CVAT_RELATED_IMAGE_NAME
    assert item["attr"]["frame"] == 0
    for ann in item["annotations"]:
        assert ann["type"] == CUBOID_3D_TYPE
        assert 0 <= ann["label_id"] < len(classes), f"Bad label_id: {ann['label_id']}"
        assert len(ann["position"]) == 3
        assert len(ann["rotation"]) == 3 and ann["rotation"][0] == 0.0 and ann["rotation"][1] == 0.0
        assert len(ann["scale"]) == 3
        assert ann["scale"][2] > 0

    # ---- Cross-check với nuscenes-devkit (bằng chứng cho chuỗi T06) ----
    lidar_sd = nusc.get("sample_data", sample["data"][lidar_channel])
    cs = nusc.get("calibrated_sensor", lidar_sd["calibrated_sensor_token"])
    ego = nusc.get("ego_pose", lidar_sd["ego_pose_token"])

    worst_center = 0.0
    worst_yaw = 0.0
    for ann in annotations_for_sample(nusc, sample["token"]):
        res = cross_check_against_devkit(nusc, sample["token"], ann, ego, cs)
        worst_center = max(worst_center, res["center_error_m"])
        worst_yaw = max(worst_yaw, res["yaw_error_rad"])
    assert worst_center < 1e-6, f"DEVKIT CENTER CROSS-CHECK FAILED ({worst_center:.3e} m)"
    assert worst_yaw < 1e-6, f"DEVKIT YAW CROSS-CHECK FAILED ({worst_yaw:.3e} rad)"

    # ---- Kiểm tra bộ lọc ----
    assert all(b["num_lidar_pts"] >= min_lidar_pts for b in boxes), "BOX < min_lidar_pts LEAKED"
    assert all(b["label"] in classes for b in boxes), "UNKNOWN CLASS LEAKED"
    if max_distance_m is not None:
        assert all(b["dist_m"] <= max_distance_m for b in boxes), "BOX > max_dist LEAKED"
    assert len({b["group"] for b in boxes}) == len(boxes), "TRACK_ID NOT UNIQUE"
    assert all(b["group"] >= 0 for b in boxes), "TRACK_ID MISSING"

    # Ghi ra file để TV3 mở kiểm tra bằng mắt / bằng tool.
    out_json = Path(config["paths"].get("teacher_dir", "./data_pack/teacher")) / (
        f"{scene_cfg['id']}_tc05_frame_000000.json"
    )
    write_datumaro_json(payload, out_json)

    by_class: dict[str, int] = {}
    for box in boxes:
        by_class[box["label"]] = by_class.get(box["label"], 0) + 1

    print(f"[PASS TC-05] {scene_name} / frame_000000 ({frames[0]['sample_token']})")
    print(f"  boxes={len(boxes)}  by_class={by_class}")
    print(f"  skipped={skipped}")
    print(f"  track_ids={len(track_ids)}")
    print(f"  cross-check vs nuscenes-devkit: max_center_err={worst_center:.3e} m, "
          f"max_yaw_err={worst_yaw:.3e} rad")
    print(f"  -> {out_json}")
    for box in boxes[:5]:
        print(
            f"    label={box['label']:<10} label_id={box['label_id']} group={box['group']} "
            f"pos={[round(v, 3) for v in box['position']]} "
            f"yaw={round(box['rotation'][2], 4)} scale={box['scale']} "
            f"pts={box['num_lidar_pts']} dist={box['dist_m']}m"
        )
    if len(boxes) > 5:
        print(f"    ... (tổng {len(boxes)} box)")

    return {
        "scene": scene_name,
        "frame_name": "frame_000000",
        "sample_token": frames[0]["sample_token"],
        "boxes": len(boxes),
        "by_class": by_class,
        "skipped": skipped,
        "track_count": len(track_ids),
        "out_json": str(out_json),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="M43 TV3 — nuScenes 3D annotations -> CVAT Datumaro 3D converter"
    )
    parser.add_argument("--config", type=Path, default=Path("converter/config.yaml"))
    parser.add_argument(
        "--test-tc05",
        action="store_true",
        help="TC-05: chạy thử trên 1 frame duy nhất (frame_000000 của scene-0061)",
    )
    parser.add_argument(
        "--export",
        action="store_true",
        help="Sinh annotations/default.json cho mọi scene (dùng khi media của TV2 đã có)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    config = load_config(args.config)

    if args.test_tc05:
        run_test_tc05(config)
        if not args.export:
            return 0

    if args.export:
        dataroot = Path(config["paths"]["nuscenes_dataroot"])
        version = config["paths"].get("nuscenes_version", "v1.0-mini")
        nusc = load_nuscenes(dataroot=dataroot, version=version, verbose=False)
        teacher_root = Path(config["paths"]["teacher_dir"])
        for scene_cfg in config["scenes"]:
            scene_rec = next(s for s in nusc.scene if s["name"] == scene_cfg["nuscenes_name"])
            sample = nusc.get("sample", scene_rec["first_sample_token"])
            lidar_channel = config.get("sensors", {}).get("lidar_channel", "LIDAR_TOP")
            camera_channel = config.get("sensors", {}).get("camera_channel", "CAM_FRONT")
            max_keyframes = scene_cfg.get("max_keyframes")

            frames: list[dict[str, Any]] = []
            sample_token = scene_rec["first_sample_token"]
            idx = 0
            while sample_token:
                if max_keyframes is not None and idx >= int(max_keyframes):
                    break
                smp = nusc.get("sample", sample_token)
                frames.append(
                    {
                        "index": idx,
                        "frame_name": frame_name_for(config, idx),
                        "sample_token": sample_token,
                        "lidar_token": smp["data"][lidar_channel],
                        "camera_token": smp["data"][camera_channel],
                    }
                )
                sample_token = smp["next"]
                idx += 1

            out_json = teacher_root / scene_cfg["id"] / "annotations" / "default.json"
            stats = export_scene_annotations(config, scene_cfg, frames, out_json, nusc=nusc)
            print(f"[EXPORT] {scene_cfg['id']}: {stats}")

    if not args.test_tc05 and not args.export:
        run_test_tc05(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
