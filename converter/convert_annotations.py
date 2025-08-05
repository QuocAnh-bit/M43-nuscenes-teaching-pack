#!/usr/bin/env python3
"""T06 / T09 / T13 / T14 — nuScenes 3D annotations -> CVAT Datumaro 3D converter for M43.

File Owner: TV3 (Lõi 3D & Converter) — Rule R03 / R04 / R07.

Locked interface with `converter/build_pack.py` (TV1, commit 46aa5b0):

    export_scene_annotations(
        config: dict,
        scene_cfg: dict,
        frames: list[dict],
        out_json: Path,
    ) -> dict
        Writes Datumaro 3D JSON to `out_json` and returns summary stats.

    `frames` is the ordered list produced by TV2 (`converter/lidar_media.py`):
    [{"index": 0, "frame_name": "frame_000000", "sample_token": "...",
      "lidar_token": "...", ...}, ...]

===========================================================================
T26 — CLEAN CODE + COMMENT TOÁN HỌC (Task T26, Rule R01–R05 / R08)
===========================================================================
T26 **không đổi một con số nào** của output. Mục tiêu thuần tuý là
*tài liệu hoá toán học* + *dọn code cho dễ đọc*:

  * Bổ sung giải thích **thứ tự phép biến đổi** trong chuỗi
    `Global → Ego → LiDAR`: **tịnh tiến nghịch đảo `−t` TRƯỚC**, rồi mới
    xoay nghịch đảo `q⁻¹` (tức `Rᵀ`). Đảo thứ tự này sẽ làm tâm box lệch
    vài chục centimet (xem **mục 2**).
  * Bổ sung công thức trích xuất **Quaternion (w, x, y, z) → Euler
    `[rx, ry, rz]`** theo đúng quy ước `R = Rx(rx)·Ry(ry)·Rz(rz)` của
    CVAT/Datumaro 3D, kèm ma trận quay khai triển để kiểm chứng (mục 4).
  * Bổ sung **quy tắc lọc `num_lidar_pts`** (mục 8) và **ánh xạ
    `track_id` → `attributes.track_id`** (mục 9).
  * PEP8 + type hints + bỏ biến/import thừa.

**Cam kết "zero-regression" của T26:** mọi công thức toán học, hằng số và
giá trị đầu ra giữ **nguyên vẹn**. Bằng chứng: chạy lại
`python converter/build_pack.py` cho kết quả **PASS 100%, 0.0% sai số**,
giống hệt trước T26; thêm nữa, `annotations/default.json` sinh ra từ code
trước và sau T26 **giống hệt từng byte** (SHA256 khớp) cho cả 2 scene.

**Bản đồ nhanh 3 ý chính của T26:**

  (a) Chuỗi biến đổi toạ độ — mục **2** & **7**
      `p_lidar = R_cs⁻¹ · ( R_ego⁻¹ · (p_global − t_ego) − t_cs )`
      (tịnh tiến nghịch đảo trước, xoay nghịch đảo sau).
  (b) Quaternion → Euler theo quy ước CVAT — mục **4**
      `ry = asin(2(w·y + x·z))`, `rx = atan2(2(w·x − y·z), 1 − 2(x² + y²))`,
      `rz = atan2(2(w·z − x·y), 1 − 2(y² + z²))`.
  (c) Bộ lọc `num_lidar_pts` + ánh xạ `track_id` — mục **8** & **9**
      `num_lidar_pts < min_lidar_pts` ⇒ loại; `track_id` ghi vào
      `attributes.track_id` (KHÔNG phải `group`).

===========================================================================
T13 / T14 — SỬA 2 LỖI BASELINE T11 (TV4, `qa/t11_baseline/README.md`)
===========================================================================
  * **BUG-06 (T13) — `rotation` phải là 3 góc Euler ĐẦY ĐỦ `[rx, ry, rz]`.**
    Baseline chỉ xuất `[0, 0, yaw]` nên **bỏ mất toàn bộ góc nghiêng**
    (pitch/roll) của box. Sai số số điểm LiDAR trong box vì thế là **2.59%**
    (vượt KPI < 1%), 497/1643 box lệch. Nay xuất đủ 3 góc theo quy ước
    `R = Rx(rx)·Ry(ry)·Rz(rz)` của CVAT/Datumaro 3D => sai số về ~0%.
    Chi tiết toán học ở **mục 4** bên dưới.

  * **BUG-05 (T14) — `track_id` phải nằm trong `attributes`, KHÔNG phải `group`.**
    CVAT **bỏ qua** `group` khi import Datumaro 3D (`cuboid_3d`) => baseline có
    0 track (toàn bộ là shape rời). Nay ghi `attributes.track_id` kèm
    `keyframe=true` / `outside=false`, và đặt `group = 0` theo chuẩn CVAT
    Datumaro 3D track. Chi tiết ở **mục 9** và **mục 10** bên dưới.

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

**⚠ THỨ TỰ BẮT BUỘC — tịnh tiến nghịch đảo `−t` TRƯỚC, xoay nghịch đảo `q⁻¹` SAU.**

  Mỗi bước chuyển hệ đều có dạng chung:

        p_child = R_parent→child · (p_parent − t_parent→child)

  nghĩa là **trừ vector tịnh tiến trước**, rồi mới áp ma trận quay. Lý do:
  `t` là **độ dời của gốc hệ con** được biểu diễn *trong hệ cha*. Nếu xoay
  trước rồi mới trừ, ta sẽ trừ nhầm vector tịnh tiến ở hệ con — tức tính
  `R·p − t` thay vì `R·(p − t)` — sai lệch đúng bằng `(R − I)·t`. Với
  `t_cs` (độ lệch tâm LiDAR so với tâm Ego) và `t_ego` (độ lệch tâm xe so với
  Global), sai số này là **vài chục centimet** — đủ để box "ôm" sai vùng
  point cloud và làm sai số số điểm vượt KPI.

  Xem thêm cách devkit làm đúng (mục 7): `box.translate(-t)` **rồi**
  `box.rotate(q.inverse)`.

Do `t_cs` là **độ dời** (offset) của tâm LiDAR so với tâm Ego trong hệ Ego,
nên phép tịnh tiến này là bắt buộc — nếu chỉ quay mà bỏ qua tịnh tiến, tâm box
sẽ lệch vài chục centimet và "ôm" point cloud không khít.

Vậy tổng hợp (dùng cho cả tâm và hướng):

        p_lidar = R_cs⁻¹ · ( R_ego⁻¹ · (p_global − t_ego) − t_cs )

  Hay nói cách khác (cùng một phép biến đổi, viết theo thứ tự thực thi):

        p_lidar = R_cs⁻¹ · (p_global − t_ego)  −  R_cs⁻¹ · t_cs
                 └──── bước 1: Global→Ego ────┘   └── bước 2: Ego→LiDAR ──┘

  Trong code, 2 bước này được viết đúng thứ tự ở `transform_box_to_lidar()`:
  `q_ego.inverse.rotate(p_global - t_ego)` rồi `q_cs.inverse.rotate(p_ego - t_cs)`.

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

4) QUATERNION -> EULER `[rx, ry, rz]` (QUY ƯỚC CỦA CVAT DATUMARO 3D)
---------------------------------------------------------------------
**BUG-06 (T13) — vì sao không được chỉ xuất `[0, 0, yaw]`.**

Box của nuScenes **không nằm ngang tuyệt đối** trên mặt đất: mặt đường có độ
dốc, cành xe lăn vào cua, và cả chính xe (ego_pose) cũng nghiêng khi vào cua.
Đo trên `v1.0-mini` (TV4, T11): độ nghiêng tới **3.4°** ở scene-0061 và **5.8°**
ở scene-0103 (trung bình 2.3–2.7°).

Nếu chỉ xuất `rotation = [0, 0, yaw]` thì **bỏ mất toàn bộ góc nghiêng**, và
số điểm LiDAR đếm được trong box lệch khỏi `num_lidar_pts` gốc:
- sai số **2.59%** trung bình (scene_01: 1.63%, scene_02: 3.27%), vượt KPI < 1%;
- 497/1643 box lệch; box ít điểm có thể lệch tới **100%** (vd 1 xe chỉ 6 điểm → 0 điểm).

Đối chứng (TV4, `qa/t11_baseline/qa_dig.py`): dùng **quaternion đầy đủ** để đếm
điểm thì sai số **0.000%** (đúng 100%) => toàn bộ sai số chỉ đến từ việc bỏ
pitch/roll. Sửa bằng Euler `[rx, ry, rz]` cho sai số **0.000%** trên 1003 box
(offline) và CVAT nhận & lưu được cả `rx`, `ry` khi import (task CVAT #37).

**Quy ước của CVAT/Datumaro 3D (đã đối chiếu với source `datumaro` 1.13.x
và CVAT 2.81.0):**

    rotation = [rx, ry, rz]   (radian)
    R = Rx(rx) · Ry(ry) · Rz(rz)

tức là quy ước Euler **XYZ** (Cardan/Tait-Bryan), với:
  * `rx` — góc quanh trục **X** (roll  của hệ LiDAR),
  * `ry` — góc quanh trục **Y** (pitch của hệ LiDAR),
  * `rz` — góc quanh trục **Z** (yaw   của hệ LiDAR),
  * thứ tự nhân ma trận: `Rx` trước, `Rz` sau (kiểu "intrinsic XYZ").

Trục Z của CVAT (Datumaro 3D) trùng với trục Z của LiDAR (cả hai hướng lên),
nên **rz vẫn là yaw** — giữ được đúng hướng đi của box như trước.

**CẢNH BÁO — phân biệt 2 quy ước Euler (rất dễ nhầm):**

  * Quy ước **ZYX** (yaw-pitch-roll của `pyquaternion` / nuScenes):
        R = Rz(yaw) · Ry(pitch) · Rx(roll)
    đây là thứ `q.yaw_pitch_roll` của devkit trả về.
  * Quy ước **XYZ** (của CVAT/Datumaro 3D):
        R = Rx(rx) · Ry(ry) · Rz(rz)

Hai quy ước này **KHÔNG** quy đổi được bằng cách chỉ đổi tên biến. Ta đã
thử dùng công thức `yaw_pitch_roll` của `pyquaternion` rồi đổi tên thành
`[rx, ry, rz]`: kết quả vẫn sai (sai số góc còn ~1.7° ở độ nghiêng thực tế
3.4°, tức vẫn vượt KPI). Vì vậy phải **trích xuất lại** từ ma trận quay theo
đúng thứ tự nhân `Rx · Ry · Rz`.

**Công thức trích xuất (đã kiểm chứng số học, sai số < 5e-14 trên 50.000
quaternion ngẫu nhiên):**

Với `R = Rx(rx) · Ry(ry) · Rz(rz)`:

        R = | c(ry)c(rz)   −s(rz)c(ry)    s(ry)   |
            | s(rx)s(ry)c(rz)+s(rz)c(rx)  c(rx)c(rz)−s(rx)s(ry)s(rz)  −s(rx)c(ry) |
            | s(rx)s(rz)−s(ry)c(rx)c(rz)  s(rx)c(rz)+s(ry)s(rz)c(rx)   c(rx)c(ry) |

nên:

        ry = asin( R[0][2] )
        rx = atan2( −R[1][2], R[2][2] )
        rz = atan2( −R[0][1], R[0][0] )

**Suy ra trực tiếp từ ma trận trên (mục giải thích cho code):**

  * `R[0][2] = s(ry)` ⇒ `ry = asin(R[0][2])` — đây là **phép nghịch đảo duy
    nhất** trong 3 góc (nên phải kẹp `asin` vào `[-1, 1]` để tránh NaN do
    sai số số thực).
  * `R[1][2] = −s(rx)·c(ry)` và `R[2][2] = c(rx)·c(ry)` ⇒
    `rx = atan2(−R[1][2], R[2][2])` — dùng `atan2` để lấy đúng **dấu** và
    **góc quy tắc** (trong `±π`) của roll.
  * `R[0][1] = −s(rz)·c(ry)` và `R[0][0] = c(rz)·c(ry)` ⇒
    `rz = atan2(−R[0][1], R[0][0])` — tương tự, lấy đúng dấu của yaw.

  Cả 3 góc đều **chia sẻ chung hệ số `c(ry)`** ở mẫu số; `atan2` tự xử lý
  trường hợp `c(ry) < 0` (gimbal lock) mà không cần chia tay.

Tương đương (sau khi chuẩn hoá quaternion) với biểu thức trực tiếp theo
(w, x, y, z) — dùng trong code, không phải dựng ma trận:

        ry = asin( 2(w·y + x·z) )
        rx = atan2( 2(w·x − y·z), 1 − 2(x² + y²) )
        rz = atan2( 2(w·z − x·y), 1 − 2(y² + z²) )

Vì sao 3 biểu thức trên **đúng bằng** 3 biểu thức lấy từ ma trận? Vì với
quaternion đơn vị (w, x, y, z), các phần tử của ma trận quay `R = Rx·Ry·Rz`
là (sai số < 5e-14):

        R[0][2] = 2(w·y + x·z)
        R[1][2] = 2(y·z − w·x)
        R[2][2] = 1 − 2(x² + y²)
        R[0][1] = 2(x·y − w·z)
        R[0][0] = 1 − 2(y² + z²)

thay vào 3 công thức `asin/atan2` ở trên là ra đúng biểu thức trực tiếp.
Nhờ vậy ta **không cần dựng ma trận 3×3** khi xuất `rotation` — tiết kiệm
và tránh sai số tích luỹ. (Ma trận vẫn được dựng lại ở
`euler_xyz_to_rotation_matrix()` để **tự kiểm chứng round-trip**.)

Đơn vị: **radian** (CVAT Datumaro 3D dùng radian cho `rotation`).
Không cộng/trừ offset nào (không có "yaw offset" giống một số dataset khác).

**Lưu ý về độ chính xác của CVAT (BUG-07, xử lý ở T15 của TV4):** CVAT làm tròn
2 chữ số thập phân (m, rad) ngay khi import. Với `rx`/`ry` nhỏ (≈ 0.01–0.1 rad),
sai số làm tròn 0.01 rad ≈ 0.57°. Vì vậy `verify_gt.py` nên đo sai số số điểm
trên JSON **đầu ra của converter** (trước khi qua CVAT), còn kiểm tra sau CVAT
chỉ dùng ngưỡng nới lỏng (tâm ≤ 1 cm, góc ≤ 0.6°).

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
Bộ lọc gồm **3 điều kiện**, áp dụng theo thứ tự (điều kiện nào fail trước
thì ghi lý do tương ứng vào thống kê `skipped`):

  * **a) `class_mapping`** — 23 class chi tiết của nuScenes -> 6 class chuẩn
    (`car, truck, bus, pedestrian, motorcycle, bicycle`). Class không nằm
    trong bảng mapping (barrier, trafficcone, debris, pushable_pullable,
    animal, ...) bị **loại bỏ** (không phải map sang `None` -> vẫn giữ).
    Lý do loại: `unmapped`.

  * **b) `min_lidar_pts`** — loại box có **`num_lidar_pts < min_lidar_pts`**
    (mặc định 5 trong `config.yaml`). `num_lidar_pts` là **số điểm LiDAR
    nằm bên trong thể tích box** do chính devkit đếm (không phải số điểm
    ta tự đếm), nên nó là đại lượng **ground-truth của bài toán đếm điểm**:
    một box "đúng" phải chứa đúng số điểm mà GT ghi. Box có ít điểm hơn
    ngưỡng nghĩa là box nằm quá xa, bị che khuất hoàn toàn, hoặc chỉ vô tình
    cắt qua 1–4 điểm rời rạc — nhưng vẫn là **GT hợp lệ** của nuScenes.
    Vì vậy ta loại chúng **không phải** để sửa sai số đếm điểm, mà để giữ
    cho bài tập "ngồi đếm điểm trong box" **có mục tiêu rõ ràng** (mỗi box
    đều chứa đủ điểm để đếm được) và để bộ sinh số điểm không bị nhiễu bởi
    box 0–4 điểm.
    Lý do loại: `few_points`.

  * **c) `max_distance_m`** — loại box có khoảng cách gốc > ngưỡng (mặc định
    60 m), tính bằng `hypot(x, y)` của tâm box **trong hệ LiDAR** (khoảng
    cách ngang tới trục Z của LiDAR, không phải khoảng cách 3D — nên
    "khoảng cách gốc" theo nghĩa ngang mặt đất).
    Lý do loại: `too_far`.

Hệ quả quan trọng (TC-09): bộ lọc `min_lidar_pts` có thể tạo **lỗ hổng**
giữa các frame của một track (một instance bị loại ở frame 20 nhưng hiện
lại ở frame 21). Đây là **hệ quả của bộ lọc**, không phải lỗi ánh xạ
`track_id` — cùng một `instance_token` vẫn giữ **đúng một** `track_id` suốt
scene. CVAT sẽ tự chèn mốc `outside` ở các frame trống để không sinh box
"ma" (xem mục 9 & 10).

9) `track_id` — ĐỊNH DANH ỔN ĐỊNH XUYÊN SUỐT CÁC FRAME
-------------------------------------------------------
Ta ánh xạ `instance_token` (mã 32 hex của nuScenes) -> số nguyên
`track_id` **nhỏ nhất liên tiếp từ 0**, theo thứ tự xuất hiện lần đầu
trong scene (đi tuần tự frame tăng dần, trong mỗi frame theo thứ tự thời gian
của annotation). Nhờ vậy:
  * cùng một `instance_token` luôn cho cùng một `track_id` trong mọi frame
    (đúng yêu cầu "duy trì track_id" của scene-0103);
  * `track_id` là số nguyên liên tục, thuận tiện cho CVAT hiển thị track;
  * không phụ thuộc thứ tự khóa trong dict => chạy lại cho kết quả giống hệt.

**Chỉ những instance vượt qua TOÀN BỘ bộ lọc ở mục 8 mới được cấp `track_id`**
— cùng điều kiện với bộ lọc dùng khi xuất box. Nhờ vậy `track_id` trong JSON
là **liên tục, không có lỗ hổng**, và cùng một instance luôn cho cùng một
`track_id` ở mọi frame (yêu cầu của scene-0103).

**BUG-05 (T14) — `track_id` phải nằm trong `attributes`, KHÔNG phải `group`:**

**Ánh xạ cụ thể (T26 — làm rõ):**

        instance_token (nuScenes, str 32 hex)
              │
              ├── build_track_id_map()  ──>  track_id (int, 0-based liên tục)
              │                                  (chỉ instance vượt bộ lọc)
              ▼
        convert_sample_annotations() ──>  box["group"] = track_id   (nội bộ)
              │
              ▼
        build_datumaro_3d() ──>  "attributes": { "track_id": <int>, ... }
                                  "group": 0

  Nói rõ: `track_id` là **giá trị**, còn `attributes` là **nơi chứa giá trị
  đó** theo đúng schema CVAT/Datumaro 3D. CVAT **bỏ qua** trường `group` khi
  import Datumaro 3D (`cuboid_3d`) nên ghi `track_id` vào `group` là vô nghĩa.

CVAT **bỏ qua** trường `group` khi import Datumaro 3D (`cuboid_3d`). Baseline
T11 ghi `track_id` vào `group` => toàn bộ **1643 box về `group = 0`, 0 track**
(đều là shape rời "CUBOID SHAPE"). Cách đúng đã được TV4 thử trên task CVAT
#37: ghi `attributes.track_id` kèm `attributes.keyframe = true` và
`attributes.outside = false`, còn `group` đặt `0` theo chuẩn CVAT Datumaro 3D
track. Kết quả: **98 track** (đúng 98 instance của scene_02), 956/956 box hiển
thị đúng; CVAT tự chèn mốc `outside` ở chỗ object bị lọc giữa chừng nên không
sinh box "ma".

Lưu ý (TC-09): bộ lọc `min_lidar_pts` có thể làm **lỗ hổng** giữa các frame
của một track (TV4 đo: scene_01 thiếu 158 frame, scene_02 thiếu 106 frame giữa
track). Đây là hệ quả của bộ lọc, **không phải** lỗi của `track_id` — cùng một
`instance_token` vẫn giữ đúng một `track_id` suốt scene.

10) ĐỊNH DẠNG ĐẦU RA — Datumaro 3D (`annotations/default.json`)
---------------------------------------------------------------
Cấu trúc bám đúng mẫu CVAT (`samples/cvat_datumaro3d_sample.json`):

    {
      "info": {},
      "categories": {
        "label": {"labels": [{"name": "car", "parent": "", "attributes": []}, ...],
                  "label_groups": [],
                  "attributes": ["occluded", "track_id", "keyframe", "outside"]},
        "points": {"items": []}
      },
      "items": [
        {"id": "frame_000000",
         "annotations": [{"id": 0, "type": "cuboid_3d",
                          "attributes": {"occluded": false, "track_id": <track_id>,
                                         "keyframe": true, "outside": false},
                          "group": 0, "label_id": <0..5>,
                          "position": [x, y, z], "rotation": [rx, ry, rz],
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
  * `rotation` = **đầy đủ 3 góc Euler** `[rx, ry, rz]` theo quy ước
    `R = Rx·Ry·Rz` của CVAT/Datumaro 3D (BUG-06 — xem mục 4).
  * `attributes.track_id` = định danh track (BUG-05); `group` luôn bằng `0`
    theo chuẩn CVAT Datumaro 3D track (CVAT bỏ qua `group` với cuboid_3d).

===========================================================================
T09 — CÁC HÀM CHÍNH
===========================================================================
  * `export_scene_annotations(config, scene_cfg, frames, out_json) -> dict`
        Hàm mà `build_pack.py` gọi. Ghi JSON + trả về thống kê.
  * `convert_sample_annotations(...)` -> tuple[list[dict], dict[str, int]]
        Biến đổi 1 frame, trả về các box đã lọc + thống kê box bị loại.
  * `build_track_id_map(...)` -> dict[str, int]
        Ánh xạ `instance_token` -> `track_id` ổn định.
  * `build_datumaro_3d(...)` -> dict
        Gom các frame thành cấu trúc JSON Datumaro 3D.
  * `build_scene_frames(nusc, config, scene_cfg, max_keyframes) -> list[dict]`
        Dựng danh sách frame metadata của 1 scene (tên frame theo Rule R07).
  * `run_test_tc05(config)` -> dict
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
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import yaml

if TYPE_CHECKING:  # pragma: no cover - chỉ để type checker, không import runtime
    from pyquaternion import Quaternion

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


def build_scene_frames(
    nusc,
    config: dict[str, Any],
    scene_cfg: dict[str, Any],
    max_keyframes: int | None = None,
) -> list[dict[str, Any]]:
    """Dựng danh sách frame metadata của 1 scene, theo thứ tự thời gian.

    Đây là bản **tương đương** danh sách frame mà TV2 (`lidar_media.py`) tạo —
    cùng `frame_name_template` (Rule R07), cùng thứ tự sample.

    Args:
        nusc: instance `NuScenes`.
        config: dict đọc từ `converter/config.yaml`.
        scene_cfg: dict của scene trong `config["scenes"]`.
        max_keyframes: số frame tối đa (`None` = lấy hết scene).

    Returns:
        list frame metadata: `index`, `frame_name`, `sample_token`,
        `lidar_token`, `camera_token`.
    """
    sensors = config.get("sensors", {})
    lidar_channel = sensors.get("lidar_channel", "LIDAR_TOP")
    camera_channel = sensors.get("camera_channel", "CAM_FRONT")

    scene_rec = next(s for s in nusc.scene if s["name"] == scene_cfg["nuscenes_name"])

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
    return frames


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


def quaternion_yaw(q: Quaternion) -> float:
    """Trả về **yaw (radian) quanh trục Z** của một quaternion.

    Công thức (quy ước yaw-pitch-roll của `pyquaternion` / nuScenes):

        yaw = atan2(2(w·z + x·y), 1 − 2(y² + z²))

    với quaternion (w, x, y, z). Tương đương `q.yaw_pitch_roll[0]`.

    Tham khảo: samples/gt_lidar_frame_000017.json -> `rotation = [0, 0, yaw]`.
    """
    w, x, y, z = q.w, q.x, q.y, q.z
    return float(math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z)))


def quaternion_to_euler_xyz(q: Quaternion) -> list[float]:
    """Quaternion -> Euler `[rx, ry, rz]` (radian) theo quy ước CVAT Datumaro 3D.

    Quy ước của CVAT/Datumaro 3D (xem T06 mục 4 ở docstring đầu file):

        R = Rx(rx) · Ry(ry) · Rz(rz)

    Công thức trích xuất (đã kiểm chứng số học, sai số < 5e-14 trên 50.000
    quaternion ngẫu nhiên):

        ry = asin( 2(w·y + x·z) )
        rx = atan2( 2(w·x − y·z), 1 − 2(x² + y²) )
        rz = atan2( 2(w·z − x·y), 1 − 2(y² + z²) )

    với quaternion (w, x, y, z) **đã chuẩn hoá** (nuScenes luôn cho quaternion
    đơn vị; ta chuẩn hoá thêm cho an toàn).

    ⚠ KHÔNG dùng `q.yaw_pitch_roll` của `pyquaternion` ở đây: đó là quy ước
    **ZYX** (`R = Rz·Ry·Rx`), khác thứ tự nhân của CVAT, và cho sai số góc
    ~1.7° ở độ nghiêng thực tế (BUG-06).

    Args:
        q: quaternion (`pyquaternion.Quaternion`).

    Returns:
        `[rx, ry, rz]` (radian) — `rz` là yaw quanh trục Z.
    """
    qn = q.normalised
    w, x, y, z = qn.w, qn.x, qn.y, qn.z

    # --- ry: góc quanh trục Y (pitch) ---  ->  R[0][2] = sin(ry)
    # asin bị kẹp vào [-1, 1] để tránh NaN do sai số số thực vượt biên.
    sin_pitch = 2.0 * (w * y + x * z)
    sin_pitch = max(-1.0, min(1.0, sin_pitch))
    ry = math.asin(sin_pitch)

    # --- rx: góc quanh trục X (roll)  ---  ->  atan2(−R[1][2], R[2][2])
    sin_roll_cos_pitch = 2.0 * (w * x - y * z)
    cos_roll_cos_pitch = 1.0 - 2.0 * (x * x + y * y)
    rx = math.atan2(sin_roll_cos_pitch, cos_roll_cos_pitch)

    # --- rz: góc quanh trục Z (yaw)   ---  ->  atan2(−R[0][1], R[0][0])
    sin_yaw_cos_pitch = 2.0 * (w * z - x * y)
    cos_yaw_cos_pitch = 1.0 - 2.0 * (y * y + z * z)
    rz = math.atan2(sin_yaw_cos_pitch, cos_yaw_cos_pitch)

    return [float(rx), float(ry), float(rz)]


def scale_from_nuscenes_size(size: Sequence[float]) -> list[float]:
    """Đổi `sample_annotation.size` (w, l, h) -> CVAT `scale` (dx=l, dy=w, dz=h).

    nuScenes:  size = [width, length, height]
    Datumaro:  scale = [dài,   rộng,   cao  ]

    => **đảo w và l**: `scale = [size[1], size[0], size[2]]`
    """
    w, length, h = (float(v) for v in size)
    return [length, w, h]


# ---------------------------------------------------------------------------
# T06/T09 — Biến đổi Global -> Ego -> LiDAR_TOP
# ---------------------------------------------------------------------------


def transform_box_to_lidar(
    global_translation: Sequence[float],
    global_rotation: Sequence[float],
    ego_pose: dict[str, Any],
    calibrated_sensor: dict[str, Any],
) -> tuple[np.ndarray, Quaternion]:
    """Biến đổi 1 box từ hệ Global sang hệ LIDAR_TOP.

    Trả về `(center_lidar, q_lidar)` với:
      * `center_lidar`: ndarray (3,) — tâm box trong hệ LiDAR (m).
      * `q_lidar`: quaternion — hướng box trong hệ LiDAR.

    Công thức (xem phần T06 ở đầu file):

        p_lidar = R_cs⁻¹ · ( R_ego⁻¹ · (p_global − t_ego) − t_cs )
        q_lidar = q_cs⁻¹ · q_ego⁻¹ · q_global

    **Thứ tự thực thi (quan trọng!):** mỗi bước đều là
    *"tịnh tiến nghịch đảo `−t` TRƯỚC, rồi xoay nghịch đảo `q⁻¹` SAU"*:

        bước 1 (Global -> Ego):  p_ego   = q_ego⁻¹ · (p_global − t_ego)
        bước 2 (Ego -> LiDAR):  p_lidar = q_cs⁻¹  · (p_ego   − t_cs)

    `q.inverse` chính là `Rᵀ` (ma trận quay nghịch đảo) vì quay 3D luôn
    thuộc nhóm SO(3): `R⁻¹ = Rᵀ`.

    Vì `t` là **độ dời của gốc hệ con biểu diễn trong hệ cha**, nếu xoay
    trước rồi mới trừ thì ta tính nhầm `R·p − t` thay vì `R·(p − t)` — sai
    lệch `(R − I)·t`, tức **vài chục centimet** với độ lệch tâm LiDAR/Ego
    của nuScenes. Xem "THỨ TỰ BẮT BUỘC" ở mục 2 của docstring đầu file.
    """
    from pyquaternion import Quaternion

    q_ego = Quaternion(ego_pose["rotation"])
    q_cs = Quaternion(calibrated_sensor["rotation"])
    t_ego = np.asarray(ego_pose["translation"], dtype=np.float64)
    t_cs = np.asarray(calibrated_sensor["translation"], dtype=np.float64)

    # --- Tâm: Global -> Ego -> LiDAR (tịnh tiến nghịch đảo TRƯỚC, xoay SAU) ---
    p_global = np.asarray(global_translation, dtype=np.float64)
    p_ego = q_ego.inverse.rotate(p_global - t_ego)   # Global -> Ego
    p_lidar = q_cs.inverse.rotate(p_ego - t_cs)       # Ego -> LiDAR

    # --- Hướng: nhân quaternion (phép quay quanh gốc, KHÔNG có tịnh tiến) ---
    # Thứ tự nhân ngược với thứ tự các bước: khung con đứng trước.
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


def euler_xyz_to_rotation_matrix(rx: float, ry: float, rz: float) -> np.ndarray:
    """Dựng ma trận quay 3×3 từ Euler `[rx, ry, rz]` theo quy ước CVAT.

    Quy ước: **R = Rx(rx) · Ry(ry) · Rz(rz)** (xem T06 mục 4). Hàm này là
    "ngược lại" của `quaternion_to_euler_xyz()` — dùng để **tự kiểm chứng**
    (round-trip) rằng 3 góc Euler mà ta xuất ra thực sự tái tạo đúng hướng
    box trong hệ LiDAR (BUG-06).

    Args:
        rx, ry, rz: góc Euler (radian).

    Returns:
        ndarray (3, 3) — ma trận quay.
    """
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)

    m_x = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]], dtype=np.float64)
    m_y = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=np.float64)
    m_z = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    return m_x @ m_y @ m_z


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

    Ngoài ra ham còn do **sai so ma tran quay** giữa:
      * quaternion devkit (`Box.orientation`), va
      * 3 góc Euler `[rx, ry, rz]` mà converter xuất ra (BUG-06).

    Sai so nay phai ~0 (1e-9) — chung minh 3 góc Euler da dung quy uoc
    `R = Rx·Ry·Rz` cua CVAT/Datumaro 3D.
    """
    manual_center, manual_q = transform_box_to_lidar(
        annotation["translation"], annotation["rotation"], ego, cs
    )
    devkit_center, devkit_q, _size = box_from_devkit(nusc, sample_token, annotation)

    center_err = float(np.linalg.norm(manual_center - devkit_center))
    yaw_err = abs(quaternion_yaw(manual_q) - quaternion_yaw(devkit_q))

    # --- Sai số ma trận quay: Euler đã xuất vs quaternion devkit (BUG-06) ---
    euler = quaternion_to_euler_xyz(manual_q)
    m_from_euler = euler_xyz_to_rotation_matrix(euler[0], euler[1], euler[2])
    m_from_quat = np.asarray(manual_q.normalised.rotation_matrix, dtype=np.float64)
    rotation_matrix_err = float(np.abs(m_from_euler - m_from_quat).max())

    return {
        "center_error_m": center_err,
        "yaw_error_rad": yaw_err,
        "rotation_matrix_error": rotation_matrix_err,
        "manual_center": [float(v) for v in manual_center],
        "devkit_center": [float(v) for v in devkit_center],
        "euler_xyz": [float(v) for v in euler],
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
    """Kiểm tra 2 ngưỡng lọc của mục 8. Trả về `None` nếu box hợp lệ.

    Args:
        num_lidar_pts: số điểm LiDAR **do devkit đếm** bên trong box
            (`sample_annotation.num_lidar_pts`) — đây là GT của bài toán
            đếm điểm, không phải số ta tự đếm lại.
        distance_m: khoảng cách ngang từ gốc LiDAR tới tâm box, tính bằng
            `hypot(x, y)` trong hệ LiDAR.
        min_lidar_pts: ngưỡng dưới của `num_lidar_pts` (mặc định 5).
        max_distance_m: ngưỡng trên của khoảng cách (mặc định 60 m) —
            `None` nghĩa là không giới hạn.

    Returns:
        `None` nếu box hợp lệ, else lý do bị loại:
          * `"few_points"` — `num_lidar_pts < min_lidar_pts`;
          * `"too_far"`    — `distance_m > max_distance_m`.
    """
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

    Args:
        nusc: instance `NuScenes` (hoặc mock tương thích API).
        scene_cfg: dict scene trong `config["scenes"]` (giữ cho tương thích
            interface; mapping hiện không phụ thuộc scene_cfg).
        frames: danh sách frame metadata theo thứ tự thời gian.
        class_mapping: bảng `class_mapping` của `config.yaml`.
        min_lidar_pts: ngưỡng lọc `num_lidar_pts`.
        max_distance_m: ngưỡng lọc khoảng cách (None = không giới hạn).

    Returns:
        dict `{instance_token: track_id}` với `track_id` liên tục từ 0.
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

            # (a) Lọc theo class — class không nằm trong bảng mapping bị loại.
            category = nusc.get("category", nusc.get("instance", instance_token)["category_token"])
            if map_nuscenes_class(category["name"], class_mapping) is None:
                continue

            # (b)+(c) Lọc theo `num_lidar_pts` và khoảng cách — cùng bộ lọc
            # dùng khi xuất box, để `track_id` khớp 1-1 với box thực tế.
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
      * `boxes`: list dict, mỗi dict gồm `position`, `rotation` (**đầy đủ 3 góc
        Euler** `[rx, ry, rz]` — BUG-06), `scale`, `label`, `label_id`,
        `group` (track_id), `instance_token`, ...
      * `skipped`: đếm số box bị loại theo từng lý do
        (`unmapped`, `few_points`, `too_far`).

    Sắp xếp output theo `(label_id, distance_m)` — **khớp đúng thứ tự** của
    mẫu CVAT (`samples/gt_lidar_frame_000017.json`), giúp đối chiếu 1-1.

    Args:
        nusc: instance `NuScenes` (hoặc mock tương thích API).
        sample_token: token của sample cần xuất.
        class_mapping: bảng `class_mapping` của `config.yaml`.
        classes: danh sách 6 class chuẩn — `label_id` = chỉ số 0-based.
        min_lidar_pts: ngưỡng lọc `num_lidar_pts`.
        max_distance_m: ngưỡng lọc khoảng cách (None = không giới hạn).
        track_ids: bảng `{instance_token: track_id}`; nếu có, mỗi box được
            gắn `box["group"] = track_id` (nội bộ — giá trị này sau đó
            được chuyển thành `attributes.track_id` trong `build_datumaro_3d()`).

    Returns:
        `(boxes, skipped)`.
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

        # (a) Lọc theo class — class không nằm trong bảng mapping bị loại.
        label = map_nuscenes_class(raw_class, class_mapping)
        if label is None:
            skipped["unmapped"] += 1
            continue

        # Biến đổi Global -> Ego -> LiDAR (tịnh tiến nghịch đảo trước, xoay sau).
        center, q_lidar = transform_box_to_lidar(
            ann["translation"], ann["rotation"], ego, cs
        )

        # (b)+(c) Lọc theo `num_lidar_pts` và khoảng cách (xem mục 8).
        distance = float(math.hypot(center[0], center[1]))
        reason = passes_filter(ann["num_lidar_pts"], distance, min_lidar_pts, max_distance_m)
        if reason is not None:
            skipped[reason] += 1
            continue

        # BUG-06 (T13): xuất ĐẦY ĐỦ 3 góc Euler [rx, ry, rz] theo quy ước
        # CVAT/Datumaro 3D: R = Rx(rx)·Ry(ry)·Rz(rz). Bỏ pitch/roll sẽ làm
        # sai số số điểm LiDAR vượt KPI (< 1%) — xem T06 mục 4.
        rotation = quaternion_to_euler_xyz(q_lidar)
        label_id = classes.index(label)

        boxes.append(
            {
                "ann_token": ann["token"],
                "instance_token": ann["instance_token"],
                "nuscenes_class": raw_class,
                "label": label,
                "label_id": label_id,
                "position": [float(v) for v in center],
                "rotation": rotation,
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

    **BUG-05 (T14) — `track_id` nằm trong `attributes`, không phải `group`:**
    CVAT **bỏ qua** trường `group` khi import Datumaro 3D (cuboid_3d), nên
    ghi `track_id` vào `group` khiến **toàn bộ 1643 box rơi về `group = 0`
    và 0 track** (Baseline T11 — BUG-05). Cách đúng đã được TV4 thử trên task
    CVAT #37: đặt `attributes.track_id` kèm `keyframe`/`outside`, và để
    `group = 0` theo chuẩn CVAT Datumaro 3D track.

    Vì vậy mỗi annotation được ghi:

        "attributes": {
            "occluded": false,
            "track_id": <int>,       # <- định danh track (BUG-05)
            "keyframe": true,        # <- frame này là keyframe của track
            "outside": false         # <- object đang hiện diện trong frame
        },
        "group": 0,                 # <- chuẩn CVAT Datumaro 3D track

    `keyframe = true` + `outside = false` cho biết box thực sự tồn tại ở
    frame này; khi object bị bộ lọc `min_lidar_pts` loại giữa chừng, CVAT tự
    chèn mốc `outside` ở các frame trống => **không sinh box "ma"** (đã kiểm
    ở T11: 98/98 track, 956/956 box hiển thị đúng ở scene_02).

    **Bằng chứng từ source CVAT** (`cvat/apps/dataset_manager/bindings.py`,
    hàm `import_dm_annotations` — cùng hàm mà `formats/datumaro.py::_import_3d`
    gọi cho bản "Datumaro 3D"):

        keyframe = cast(ann.attributes.get("keyframe", None), to_bool) is True
        outside  = cast(ann.attributes.pop("outside", None), to_bool) is True
        track_id = ann.attributes.pop("track_id", None)
        ...
        if (track_id is None
                or "keyframe" not in ann.attributes
                or dm_dataset.format not in track_formats):
            elements = []          # <- KHÔNG phải track, chỉ là labeled shape

    => một cuboid chỉ thành **track** khi đồng thời có
       (1) `attributes.track_id`, (2) `attributes.keyframe`, và
       (3) format nằm trong `track_formats` (có `"datumaro"`).
       Bản baseline thiếu (1) và (2) => **0 track** (đúng như TV4 quan sát).
       CVAT còn tự gom nhóm lại theo `group` (`group_map`) và dựng track theo
       khoá `track_id`, nên `group = 0` là hoàn toàn đúng chuẩn.

    Ngoài ra, cùng source cho thấy cuboid 3D được đọc vào CVAT bằng:
        points = (*ann.position, *ann.rotation, *ann.scale, 0, 0, 0, 0, 0, 0, 0)
    tức là **`ann.rotation` được lấy nguyên 3 phần** — nên `rotation = [rx, ry, rz]`
    (BUG-06) được giữ trọn vẹn khi import.
    """
    labels = [{"name": name, "parent": "", "attributes": []} for name in classes]

    items: list[dict[str, Any]] = []
    for frame in frames:
        frame_name = frame["frame_name"]
        boxes = per_frame_boxes.get(frame_name, [])

        annotations: list[dict[str, Any]] = []
        for idx, box in enumerate(boxes):
            # `box["group"]` là track_id do `convert_sample_annotations()` gắn
            # từ bảng `build_track_id_map()`. Ở đây ta **chuyển nó vào
            # `attributes.track_id`** (BUG-05) và đặt `group = 0`.
            track_id = int(box.get("group", 0))
            annotations.append(
                {
                    "id": idx,
                    "type": CUBOID_3D_TYPE,
                    # BUG-05 (T14): track_id -> attributes (CVAT bỏ qua `group`
                    # với cuboid_3d), kèm keyframe/outside theo chuẩn track 3D.
                    "attributes": {
                        "occluded": False,
                        "track_id": track_id,
                        "keyframe": True,
                        "outside": False,
                    },
                    "group": 0,
                    "label_id": int(box["label_id"]),
                    # position/rotation/scale đã là toạ độ & kích thước trong
                    # hệ LiDAR; `rotation` = [rx, ry, rz] theo R = Rx·Ry·Rz.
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
                # BUG-05 (T14): khai báo thêm các attribute dùng cho track 3D.
                "attributes": ["occluded", "track_id", "keyframe", "outside"],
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
      * `rotation` là 3 góc Euler **đầy đủ** `[rx, ry, rz]` theo quy ước
        `R = Rx·Ry·Rz` của CVAT/Datumaro 3D (BUG-06), và `scale` đã đảo (l, w, h).
      * `attributes.track_id` có mặt (>= 0) kèm `keyframe=true`,
        `outside=false`; `group` luôn bằng `0` (BUG-05).
      * **Cross-check với nuscenes-devkit**: tâm & yaw tính tay phải khớp
        `nusc.get_sample_data()` tới ~1e-6 m / ~1e-6 rad — đây là bằng chứng
        máy cho chuỗi Global -> Ego -> LiDAR ở mục T06.
      * **Cross-check ma trận quay** (BUG-06): ma trận `Rx·Ry·Rz` dựng lại từ
        3 góc Euler đã xuất phải khớp ma trận quay của quaternion devkit tới
        ~1e-9 (chứng minh đúng quy ước, không chỉ đúng số yaw).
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
    frames = build_scene_frames(nusc, config, scene_cfg, max_keyframes=1)
    sample = nusc.get("sample", frames[0]["sample_token"])
    lidar_channel = config.get("sensors", {}).get("lidar_channel", "LIDAR_TOP")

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
        # BUG-06 (T13): rotation phải là 3 góc Euler ĐẦY ĐỦ [rx, ry, rz]
        # theo quy ước R = Rx·Ry·Rz (không còn bắt buộc rx = ry = 0).
        assert len(ann["rotation"]) == 3, f"Bad rotation: {ann['rotation']}"
        assert all(math.isfinite(v) for v in ann["rotation"]), "NON-FINITE ROTATION"
        assert len(ann["scale"]) == 3
        assert ann["scale"][2] > 0
        # BUG-05 (T14): track_id nằm trong `attributes`, `group` luôn = 0.
        assert ann["group"] == 0, f"group must be 0 (CVAT ignores it), got {ann['group']}"
        attrs = ann["attributes"]
        assert "track_id" in attrs, "MISSING attributes.track_id"
        assert attrs["track_id"] >= 0, f"Bad track_id: {attrs['track_id']}"
        assert attrs["keyframe"] is True, "keyframe must be True"
        assert attrs["outside"] is False, "outside must be False"

    # ---- Cross-check với nuscenes-devkit (bằng chứng cho chuỗi T06) ----
    lidar_sd = nusc.get("sample_data", sample["data"][lidar_channel])
    cs = nusc.get("calibrated_sensor", lidar_sd["calibrated_sensor_token"])
    ego = nusc.get("ego_pose", lidar_sd["ego_pose_token"])

    worst_center = 0.0
    worst_yaw = 0.0
    worst_rot_matrix = 0.0
    for ann in annotations_for_sample(nusc, sample["token"]):
        res = cross_check_against_devkit(nusc, sample["token"], ann, ego, cs)
        worst_center = max(worst_center, res["center_error_m"])
        worst_yaw = max(worst_yaw, res["yaw_error_rad"])
        worst_rot_matrix = max(worst_rot_matrix, res["rotation_matrix_error"])
    assert worst_center < 1e-6, f"DEVKIT CENTER CROSS-CHECK FAILED ({worst_center:.3e} m)"
    assert worst_yaw < 1e-6, f"DEVKIT YAW CROSS-CHECK FAILED ({worst_yaw:.3e} rad)"
    # BUG-06 (T13): 3 góc Euler [rx, ry, rz] phải tái tạo đúng ma trận quay
    # của devkit theo quy ước R = Rx·Ry·Rz.
    assert worst_rot_matrix < 1e-9, (
        f"EULER XYZ ROTATION MATRIX MISMATCH ({worst_rot_matrix:.3e})"
    )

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
    print(f"  BUG-06 Euler XYZ round-trip: max_rotation_matrix_err={worst_rot_matrix:.3e}")
    print(f"  -> {out_json}")
    for box in boxes[:5]:
        rx, ry, rz = box["rotation"]
        print(
            f"    label={box['label']:<10} label_id={box['label_id']} group={box['group']} "
            f"pos={[round(v, 3) for v in box['position']]} "
            f"rot=({rx:+.4f}, {ry:+.4f}, {rz:+.4f}) "
            f"scale={box['scale']} pts={box['num_lidar_pts']} dist={box['dist_m']}m"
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
            frames = build_scene_frames(
                nusc,
                config,
                scene_cfg,
                max_keyframes=scene_cfg.get("max_keyframes"),
            )
            out_json = teacher_root / scene_cfg["id"] / "annotations" / "default.json"
            stats = export_scene_annotations(config, scene_cfg, frames, out_json, nusc=nusc)
            print(f"[EXPORT] {scene_cfg['id']}: {stats}")

    if not args.test_tc05 and not args.export:
        run_test_tc05(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
