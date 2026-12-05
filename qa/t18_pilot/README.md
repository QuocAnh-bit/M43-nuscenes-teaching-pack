# T18 — QA gói Pilot trên CVAT (TV4)

- Ngày test: 04/12/2026
- Code: `main` @ `1867975` (đã có T13–T17)
- Build: `python converter/build_pack.py --verify` → PASS, 41 s, `data_pack/build_summary.json`
- Công cụ: CVAT local 2.81.0
- Task CVAT: #42 `M43-T18-pilot-scene_01_easy`, #43 `M43-T18-pilot-scene_02_hard`

## 1. Kết quả KPI Pilot (cột "Kết quả Pilot" — Checkpoint_Metrics)

| KPI | Mục tiêu | Baseline (T11) | **Pilot (T18)** | Đánh giá |
|---|---|---|---|---|
| Import success (student/) | 100% frame + ảnh | 100% | **100%** — 79/79 frame (39 + 40), 79/79 ảnh CAM_FRONT, 0 lộ GT | Đạt |
| Import success (teacher/) | 100%, 0 lỗi schema | 100%, 0 track | **100%** — import nguyên gói teacher ZIP (Datumaro 3D 1.0), 0 lỗi, 1643/1643 box | Đạt |
| GT fidelity (định lượng) | sai số số điểm < 1% | 2.59% | **0.00%** trên JSON converter; **0.51%** sau khi qua CVAT (scene_01 0.38%, scene_02 0.60%) | Đạt |
| GT fidelity (định tính) | box ôm khít, đúng heading | Đạt | Box ôm khít point cloud ở 3 view, khớp ảnh CAM_FRONT (ảnh QC) | Đạt |
| Tracking (track_id) | 100% giữ track_id | 0 track | **72 + 98 track**, 0 track gộp/tách instance; CVAT tự thêm 135 + 140 mốc `outside` ở chỗ object bị lọc | Đạt |

## 2. Chi tiết kiểm tra

**Gói ZIP (tĩnh):** cấu trúc student/teacher đúng mẫu T04; student 78/80 file, teacher 79/81 file; 0 file annotation trong student; sync LiDAR ↔ CAM_FRONT lệch tối đa 40 ms (scene_01) / 38 ms (scene_02).

**Sau khi import vào CVAT** (so giá trị CVAT lưu với `annotations/default.json`):
- 687/687 và 956/956 box ghép được, class đúng 100%, mỗi `track_id` ứng đúng 1 track CVAT.
- CVAT lưu đủ 3 góc: 822 / 1096 mốc track có `rx`, `ry` ≠ 0 (BUG-06 đã hết).
- Giá trị CVAT lệch JSON tối đa 0.005 (đúng mức làm tròn 2 chữ số — BUG-07).

**Sai số sau CVAT** (đo bằng `converter/verify_gt.py` trên JSON đã làm tròn 2 chữ số như CVAT):

| | scene_01_easy | scene_02_hard | Ngưỡng |
|---|---|---|---|
| Sai số số điểm TB | 0.38% | 0.60% | < 1% |
| Box có lệch số điểm | 93/687 | 156/956 | — |
| Lệch tâm max | 0.83 cm | 0.83 cm | ≤ 1 cm |
| Lệch kích thước max | 0.50 cm | 0.50 cm | ≤ 1 cm |
| Lệch góc max | 0.48° | 0.48° | ≤ 0.6° |

Ghi chú: lệch số điểm sau CVAT tập trung ở người đi bộ và box ít điểm (ví dụ pedestrian 6 điểm → 8 điểm, 33%), vì sai lệch làm tròn 0.5 cm cũng đủ đổi vài điểm ở biên box. Đây là giới hạn của CVAT, không phải lỗi converter; nên nhắc trong `teacher_guide.md` khi chấm bài bằng số điểm.

## 3. TC-11 — Kết quả thực tế
Import gói Pilot lên CVAT 2.81.0: student 79/79 frame + ảnh CAM_FRONT (100%); teacher import nguyên ZIP Datumaro 3D, 0 lỗi schema, 1643/1643 box, 72 + 98 track, đủ 3 góc. Sai số số điểm 0.00% (JSON) / 0.51% (sau CVAT) < 1%; lệch tâm ≤ 0.83 cm, góc ≤ 0.48°. Visual QC: box ôm khít, đúng heading, track giữ ID qua các frame. → **PASS** (đạt KPI Pilot, Checkpoint GĐ3).

## 4. Ảnh bằng chứng
| Ảnh | Nội dung |
|---|---|
| ![](QC_scene02_f20_98_cuboid_track_cam_front.jpg) | scene_02 frame 20: 98 "CUBOID TRACK", ảnh CAM_FRONT hiển thị |
| ![](QC_scene01_f00_truck_track4_om_khit.jpg) | scene_01 frame 0: xe tải (track 4) ôm khít point cloud 3 view, khớp ảnh camera |
| ![](QC_scene01_f15_truck_track4_giu_track.jpg) | scene_01 frame 15: cùng xe tải vẫn là track 4 |

## 5. Lỗi mới
Không có lỗi Blocker mới. Một ghi chú cho TV5 (tài liệu): mục "Ghi chú" ở phần 2 về sai số số điểm sau CVAT ở box nhỏ.
