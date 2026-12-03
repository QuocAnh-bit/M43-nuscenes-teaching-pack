# T04 — Mẫu đích CVAT Datumaro 3D

File mốc chuẩn để TV2 (`lidar_media.py`) và TV3 (`convert_annotations.py`) đối chiếu. Owner: TV4.

| File | Nội dung |
|---|---|
| `cvat_datumaro3d_sample.json` | `annotations/default.json` export từ CVAT: 1 frame, 31 cuboid, đủ 6 class |
| `gt_lidar_frame_000017.json` | GT gốc nuScenes của cùng frame, đã đổi sang hệ LiDAR, chưa làm tròn (đáp án để so) |
| `make_sample_task.py` | Script sinh gói upload + file GT ở trên, đọc chung `converter/config.yaml` |

## Nguồn
- CVAT **2.81.0** (bản local). Ở T11 cần import lại lên app.cvat.ai để kiểm tra bản online đọc đúng.
- nuScenes `v1.0-mini`, **scene-0061, keyframe 17** → `frame_000017`. Chọn frame này vì có **đủ 6 class**.
- Áp đúng bộ lọc trong `config.yaml` (`class_mapping`, `min_lidar_pts=5`, `max_distance_m=60`): còn **31 box**
  (car 4, truck 7, bus 1, pedestrian 17, motorcycle 1, bicycle 1). Bỏ: 87 box ngoài 6 class (barrier, cone…), 30 box < 5 điểm.
- Task CVAT `M43-T04-sample-v2`: 6 label tạo **đúng thứ tự `config.classes`**, 31 cuboid đặt theo GT, kiểm tra trực quan (xe, xe tải, người đi bộ đều ôm khít point cloud ở 3 view).
- Tạo lại: `python samples/make_sample_task.py --scene scene-0061 --frame 17`

## 1. Cấu trúc gói UPLOAD lên CVAT (import thành công, ảnh CAM_FRONT hiển thị đúng)
```
sample.zip
├── pointcloud/frame_000017.pcd
└── related_images/frame_000017_pcd/CAM_FRONT.jpg
```
- Thư mục ảnh phải tên là `<tên file pcd>_pcd/`.
- `.pcd` dạng ASCII, `FIELDS x y z intensity`. Đọc `.pcd.bin` bằng `reshape(-1, 5)[:, :4]` (bỏ cột ring_index).

## 2. Cấu trúc gói EXPORT Datumaro 3D 1.0 (= cấu trúc gói teacher cần sinh ra)
```
export.zip
├── annotations/default.json
├── point_clouds/default/frame_000017.pcd
└── related_images/default/frame_000017/image_0.jpg
```
**Khác với khung đang dùng trong `build_pack.py`:**
- Có thêm thư mục subset `default/` dưới `point_clouds/` và `related_images/`.
- Thư mục ảnh là `frame_000017/` (không có hậu tố `_pcd`), ảnh đổi tên thành `image_0.jpg`.

→ TV1 xem lại `STUDENT_ALLOWED_TOP_DIRS` và self-test TC-12. TV2 chọn một trong hai cấu trúc (upload hoặc Datumaro) cho thống nhất.

## 3. Schema `annotations/default.json`
- `categories.label.labels`: danh sách label. **`label_id` = chỉ số 0-based trong danh sách này**, phải đúng thứ tự `config.classes`:
  `car=0, truck=1, bus=2, pedestrian=3, motorcycle=4, bicycle=5` (đã kiểm: 31/31 box khớp).
- `items[].id` = tên frame không có đuôi (`frame_000017`). `items[].attr.frame` = số thứ tự frame trong task.
- `items[].point_cloud.path` = `frame_000017.pcd`. `items[].related_images[].path` = `image_0.jpg`.
- Mỗi box: `"type": "cuboid_3d"`, kèm `position`, `rotation`, `scale`, `label_id`, `group`, `attributes.occluded`.
- **Cập nhật T11/T14:** `track_id` phải ghi trong `attributes` (`"track_id": <int>, "keyframe": true, "outside": false`), `group = 0`. Ghi `track_id` vào `group` thì CVAT bỏ qua khi import (BUG-05).

## 4. Quy ước tọa độ (cập nhật 03/12 sau T11 — BUG-06)
| Trường | Ý nghĩa | Lấy từ nuScenes (sau khi đổi Global → Ego → LiDAR) |
|---|---|---|
| `position` | tâm box (m), hệ LiDAR | `box.center` |
| `rotation` | `[rx, ry, rz]` radian, **R = Rx(rx)·Ry(ry)·Rz(rz)** (Euler thứ tự XYZ) | Tách **đủ 3 góc** từ ma trận xoay của quaternion: `ry = asin(R[0,2])`, `rx = atan2(-R[1,2], R[2,2])`, `rz = atan2(-R[0,1], R[0,0])`. **Không** dùng `[0, 0, yaw]` |
| `scale` | `[dài, rộng, cao]` | `[l, w, h]`, tức **đảo w và l** so với `size` (w, l, h) của nuScenes |

> **Sửa so với bản T04 đầu tiên:** bản trước ghi `rotation = [0, 0, yaw]`. Cách này bỏ mất pitch/roll: trong hệ LiDAR box nuScenes nghiêng tới 3–6°,
> làm sai số số điểm trong box lên 1.64% (scene_01) / 3.24% (scene_02) ở bản Baseline (T11, BUG-06). Dùng đủ 3 góc thì sai số = 0%
> (kiểm bằng `converter/verify_gt.py`, T15). Riêng file mẫu `cvat_datumaro3d_sample.json` được tạo theo quy ước cũ (`rx = ry = 0`) nên chỉ dùng để xem schema, không dùng làm chuẩn góc.

Kiểm chứng: đếm điểm LiDAR trong box (trước khi qua CVAT) khớp **31/31** với `num_lidar_pts` gốc khi dùng quaternion đầy đủ.

## 5. Kết quả round-trip qua CVAT (GT gốc → CVAT → export) — quan trọng cho T15
CVAT **làm tròn 2 chữ số thập phân** khi export. So export với GT gốc trên 31 box:

| Chỉ số | Kết quả |
|---|---|
| Lệch tâm | TB 0.51 cm, max 0.68 cm |
| Lệch yaw | TB 0.13°, max 0.32° |
| Lệch kích thước | max 0.5 cm |
| **Sai số số điểm trong box** | **TB 0.59 %, max 8.3 %** (5/31 box lệch, nặng nhất là người đi bộ và box ít điểm) |

→ Chỉ riêng việc làm tròn đã tốn ~0.6 % trong ngưỡng KPI "< 1 %". Đề xuất cho `verify_gt.py`:
- Đo sai số số điểm trên dữ liệu **trước** khi đưa qua CVAT (converter → JSON), còn round-trip CVAT chỉ kiểm tra tâm/yaw/kích thước với ngưỡng (ví dụ tâm < 1 cm, yaw < 0.5°).
- Hoặc báo cáo tách riêng hai con số để mentor thấy phần sai số do CVAT làm tròn.
- Chỉ số "số điểm trong box" không phát hiện được box xoay ngược 180° → so thêm yaw.
