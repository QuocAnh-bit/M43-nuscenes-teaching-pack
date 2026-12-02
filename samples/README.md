# T04 — Mẫu đích CVAT Datumaro 3D

File mốc chuẩn để TV2 (`lidar_media.py`) và TV3 (`convert_annotations.py`) đối chiếu. Owner: TV4.

## Nguồn
- CVAT **2.81.0** (bản local). Khi import lên app.cvat.ai ở T11 cần kiểm tra lại xem bản online có đọc đúng cấu trúc này không.
- Dữ liệu: nuScenes `v1.0-mini`, **scene-0061**, keyframe đầu tiên, `LIDAR_TOP` + `CAM_FRONT`.
- Task CVAT: `M43-T04-sample`, label `car`, `truck`. Có 2 cuboid đặt đúng theo GT nuScenes (đã đổi sang hệ LiDAR).
- Tạo lại gói upload: `python samples/make_sample_task.py data/nuScenes-mini data/t04_sample/sample.zip data/t04_sample/work`

## 1. Cấu trúc gói UPLOAD lên CVAT (đã import thành công, ảnh CAM_FRONT hiển thị đúng)
```
sample.zip
├── pointcloud/frame_000000.pcd
└── related_images/frame_000000_pcd/CAM_FRONT.jpg
```
- Thư mục ảnh phải tên là `<tên file pcd>_pcd/`.
- `.pcd` dạng ASCII, `FIELDS x y z intensity`. Đọc `.pcd.bin` bằng `reshape(-1, 5)[:, :4]` (bỏ cột ring_index).

## 2. Cấu trúc gói EXPORT Datumaro 3D 1.0 (= cấu trúc gói teacher cần sinh ra)
```
export.zip
├── annotations/default.json
├── point_clouds/default/frame_000000.pcd
└── related_images/default/frame_000000/image_0.jpg
```
**Khác với khung đang dùng trong `build_pack.py`:**
- Có thêm thư mục subset `default/` dưới `point_clouds/` và `related_images/`.
- Thư mục ảnh là `frame_000000/` (không có hậu tố `_pcd`), ảnh đổi tên thành `image_0.jpg`.

→ TV1 xem lại `STUDENT_ALLOWED_TOP_DIRS` và self-test TC-12. TV2 chọn một trong hai cấu trúc (upload hoặc Datumaro) cho thống nhất.

## 3. Schema `annotations/default.json` (xem `cvat_datumaro3d_sample.json`)
- `categories.label.labels`: danh sách label. **`label_id` = chỉ số 0-based trong danh sách này** (car=0, truck=1).
- `items[].id` = tên frame không có đuôi (`frame_000000`).
- `items[].point_cloud.path` = `frame_000000.pcd`. `items[].related_images[].path` = `image_0.jpg`.
- `items[].attr.frame` = số thứ tự frame.
- Mỗi box: `"type": "cuboid_3d"`, kèm `position`, `rotation`, `scale`, `label_id`, `group`, `attributes.occluded`.

## 4. Quy ước tọa độ (đã kiểm chứng trực quan trên CVAT, box ôm khít point cloud ở cả 3 view)
| Trường | Ý nghĩa | Lấy từ nuScenes (sau khi đổi Global → Ego → LiDAR) |
|---|---|---|
| `position` | tâm box (m), hệ LiDAR | `box.center` |
| `rotation` | `[rx, ry, rz]` radian, yaw = `rz` | `[0, 0, yaw]`, yaw = `q.yaw_pitch_roll[0]`, **không cần offset** |
| `scale` | `[dài, rộng, cao]` | `[l, w, h]`, tức **đảo w và l** so với `size` (w, l, h) của nuScenes |

Kiểm chứng: đếm điểm LiDAR trong box sau khi đổi tọa độ khớp **100%** với `num_lidar_pts` gốc (truck 495/495, car 45/45, car 15/15).

## 5. Lưu ý cho đo GT fidelity (TV4, T15)
- CVAT **làm tròn 2 chữ số thập phân** khi export: yaw 1.5952 → 1.6 (lệch khoảng 0.3°), scale 2.877 → 2.88. Round-trip qua CVAT không giữ nguyên số gốc. Nên đặt ngưỡng sai số (ví dụ tâm < 1 cm, yaw < 0.5°) thay vì so bằng tuyệt đối.
- Chỉ số "số điểm trong box" không phát hiện được box bị xoay ngược 180°. Cần so thêm yaw hoặc kiểm tra hướng xe khi Visual QC.
