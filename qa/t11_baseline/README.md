# T11 — Báo cáo QA gói Baseline (TV4)

- Ngày test: 03/12/2026
- Code: `main` @ `38b9c8e` (sau khi merge T07, T08, T09, T10)
- Dữ liệu: nuScenes `v1.0-mini`, scene-0061 (`scene_01_easy`) và scene-0103 (`scene_02_hard`)
- Công cụ: CVAT local 2.81.0
- Task CVAT: #35 `M43-T11-baseline-scene_01_easy`, #36 `M43-T11-baseline-scene_02_hard`, #37 `M43-T11-fixcheck-scene_02` (bản thử cách sửa)

## 1. Kết quả tổng hợp (cột "Kết quả Baseline" — Checkpoint_Metrics)

| KPI | Mục tiêu Pilot | Baseline | Đánh giá |
|---|---|---|---|
| Import success (student/) | 100% frame + ảnh | **100%** — 79/79 frame (39 + 40), 79/79 ảnh CAM_FRONT hiển thị | Đạt |
| Import success (teacher/) | 100%, 0 lỗi schema | **100%** — 2/2 gói import xong, 0 lỗi schema, 1643/1643 box (687 + 956) | Đạt |
| GT fidelity (định lượng) | sai số số điểm < 1% | **2.59%** (scene_01 1.63%, scene_02 3.27%), max 100% ở box ít điểm | **Chưa đạt** → BUG-06 |
| GT fidelity (định tính) | box ôm khít, đúng heading | Box ôm khít, đúng hướng ở các frame kiểm tra (ảnh `QC_scene02_f20_car418_om_khit.jpg`) | Đạt |
| Tracking (track_id) | 100% object giữ track_id | **0 track** sau khi import (toàn bộ là shape rời) | **Chưa đạt** → BUG-05 |

Các kiểm tra tĩnh khác (đều đạt):
- Cấu trúc ZIP student/teacher đúng mẫu T04; gói student **không lộ GT** (0 file annotation/json).
- `.pcd` header `FIELDS x y z intensity`; pcd ↔ ảnh khớp 1-1 ở cả 2 gói.
- `categories.label` đúng thứ tự `config.classes`; `items[].id`, `point_cloud.path`, `related_images.path`, `attr.frame` đúng.
- Số box mỗi frame khớp 100% với GT nuScenes sau khi lọc; class khớp 100%; lệch tâm < 0.001 mm.
- Phân bố class: scene_01 — car 158, truck 153, bus 7, pedestrian 333, motorcycle 24, bicycle 12; scene_02 — car 511, pedestrian 393, truck 24, motorcycle 8, bicycle 20, **bus 0**.

## 2. Danh sách lỗi (thay 3 dòng mẫu BUG-01..03 trong Log_Loi_QA)

### BUG-04 — Lệnh build trong tài liệu bị BLOCKED — Mức độ: Cao — Xử lý: TV1
- Chạy đúng lệnh trong sheet/TC-14 `python converter/build_pack.py` → in `[BLOCKED] Chua du module...` dù `lidar_media.py` và `convert_annotations.py` đã có.
- Nguyên nhân: chạy file như script thì Python lấy `converter/` làm thư mục gốc, nên `import converter.lidar_media` lỗi `ModuleNotFoundError: No module named 'converter'`; `_load_optional_module` nuốt lỗi và báo nhầm là thiếu module.
- Tạm thời: `python -m converter.build_pack` chạy được (build 2 scene trong ~11 s).
- Đề xuất: thêm `sys.path.insert(0, str(Path(__file__).resolve().parent.parent))` đầu `build_pack.py`, hoặc đổi tài liệu sang `python -m converter.build_pack`; và in lỗi thật thay vì "chưa đủ module".

### BUG-05 — track_id bị mất khi import vào CVAT — Mức độ: Cao (Blocker cho TC-09) — Xử lý: TV3
- `convert_annotations.py` ghi track_id vào trường `group`. CVAT **bỏ qua** `group` khi import Datumaro 3D: cả 1643 box về `group = 0`, 0 track (ảnh `BUG_track_id_mat_scene02_f20_cuboid_shape.jpg`, danh sách hiện "CUBOID SHAPE").
- Đã thử cách sửa trên task #37: ghi `attributes.track_id = <id>` (kèm `keyframe: true`, `outside: false`), `group = 0` → CVAT tạo **98 track** (đúng 98 instance của scene_02), 956/956 box hiển thị đúng; CVAT tự thêm 140 mốc `outside` ở chỗ object bị lọc giữa chừng, nên không sinh box "ma" (ảnh `FIX_track_id_attr_scene02_98_tracks.jpg`).
- Lưu ý: 44 track ở mỗi scene có lỗ hổng (scene_01 thiếu 158 frame, scene_02 thiếu 106 frame giữa track) do lọc `min_lidar_pts`; cách trên xử lý đúng.

### BUG-06 — Bỏ góc nghiêng (pitch/roll) làm sai số số điểm vượt KPI — Mức độ: Cao (KPI) — Xử lý: TV3 (T13), TV4 cập nhật mẫu
- JSON chỉ ghi `rotation = [0, 0, yaw]`. Trong hệ LiDAR, box nuScenes nghiêng tới 3.4° (scene_01) và 5.8° (scene_02), trung bình 2.3–2.7°.
- Hệ quả: đếm điểm trong box sai **1.63% / 3.27%**, 497/1643 box lệch, box nhỏ có thể lệch 100% (ví dụ 1 xe 6 điểm → 0 điểm).
- Đối chứng: đếm bằng quaternion đầy đủ → sai số 0.000% (đúng 100%), nên lỗi chỉ đến từ việc bỏ pitch/roll.
- Đã thử: `rotation = [rx, ry, rz]` Euler thứ tự XYZ (R = Rx·Ry·Rz) tính từ quaternion → sai số **0.000% trên 1003 box** (offline); CVAT nhận và lưu rx, ry khi import (task #37). Cần TV3 xác nhận trực quan thêm trên CVAT ở T13.
- Ghi chú: quy ước `rotation = [0, 0, yaw]` trong `samples/README.md` (T04) là của TV4 và chưa đủ — TV4 sẽ cập nhật lại mục 4.

### BUG-07 — CVAT làm tròn 2 chữ số khi import — Mức độ: Thấp (thông tin) — Xử lý: TV4 (T15)
- Giá trị lưu trong CVAT bị làm tròn 0.01 (m, rad) ngay khi import (không chỉ khi export). Với rx/ry, 0.01 rad ≈ 0.57°.
- `verify_gt.py` nên đo số điểm trên JSON đầu ra của converter; kiểm tra sau CVAT dùng ngưỡng (tâm ≤ 1 cm, góc ≤ 0.6°).

### BUG-08 — scene_02 (Hard) không có box `bus` — Mức độ: Thấp — Xử lý: TV1/TV5
- Sau lọc, scene-0103 có 0 box bus. Không phải lỗi code; cần ghi rõ trong tài liệu học viên rằng Scene 2 không có bus (hoặc chấp nhận trong TC-08).

## 3. TC-06 — Kết quả thực tế
Import 2 gói student lên CVAT 2.81.0: 79/79 frame, 79/79 ảnh CAM_FRONT (100%). Import 2 gói teacher (Datumaro 3D 1.0): 0 lỗi schema, 1643/1643 box, class khớp 100%, box ôm khít đúng heading. Lỗi Baseline: track_id mất khi import (BUG-05), sai số số điểm 2.59% > 1% do bỏ pitch/roll (BUG-06), lệnh build bị BLOCKED (BUG-04). → **PASS** (đã ghi nhận đủ tỷ lệ import và danh sách lỗi Baseline vào Log_Loi_QA).

## 4. Tái lập
```
python -m converter.build_pack
```
Script kiểm tra tĩnh dùng cho báo cáo này: so từng box trong `annotations/default.json` với GT nuScenes (sau lọc theo config), đếm điểm LiDAR trong box, kiểm tra cấu trúc ZIP và nhãn.

## 5. Ảnh bằng chứng
| Ảnh | Nội dung |
|---|---|
| ![](BUG_track_id_mat_scene02_f20_cuboid_shape.jpg) | BUG-05: gói teacher gốc, scene_02 frame 20 — mọi object là "CUBOID SHAPE", không có track |
| ![](FIX_track_id_attr_scene02_98_tracks.jpg) | BUG-05 (thử sửa): dùng `attributes.track_id` → 98 "CUBOID TRACK" |
| ![](QC_scene02_f20_car418_om_khit.jpg) | Visual QC: scene_02 frame 20, xe #418 ôm khít point cloud ở 3 view, đúng hướng |

## 6. Script kiểm tra
- `qa_static.py`: kiểm tra tĩnh 2 gói (cấu trúc ZIP, nhãn, số box, lệch tâm/yaw, sai số số điểm, rò rỉ GT). Chạy: `python qa/t11_baseline/qa_static.py` sau khi build.
- `qa_dig.py`: so sai số số điểm giữa xoay đầy đủ (quaternion) và chỉ yaw để tìm nguyên nhân BUG-06. Chạy: `python qa/t11_baseline/qa_dig.py`.
- Cả hai chạy từ thư mục gốc repo, cần `nuscenes-devkit` và dữ liệu ở `data/nuScenes-mini`.
