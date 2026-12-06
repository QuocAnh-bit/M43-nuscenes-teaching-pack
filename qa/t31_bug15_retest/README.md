# Retest BUG-15 — Phép chiếu cuboid 3D → ảnh CAM_FRONT trong `converter/preview_qa.py` (T31)

- Người retest: TV4 (QA & Metrics) — ngày 05/12/2026
- Code được kiểm: nhánh `feat/TV3-T31-preview-qa` @ `82ce0bd` (chưa merge main)
- Dữ liệu: nuScenes-mini gốc + gói teacher chính thức T19 (tải từ Drive, SHA-256 khớp `MANIFEST.json`)

## Kết luận: **ĐẠT → đóng BUG-15**

Công thức đã sửa `R_rel = R_cs_c.T · R_ego_c.T · R_ego_l · R_cs_l` khớp tuyệt đối với `nuscenes-devkit` trên **toàn bộ** 2 scene. Công thức cũ (dùng `R_cs_c`) lệch tới 114 m, đúng như TV3 mô tả trong BUG-15.

## 1. Chạy lại test của TV3 (TC-16)

`python converter/preview_qa.py --test-tc31` cho kết quả giống báo cáo của TV3:

- 112/112 box khớp devkit.
- Sai lệch tâm lớn nhất 7.59e-07 m.
- Sai lệch pixel lớn nhất 0.033 px.

## 2. Kiểm tra độc lập của QA (`qa_bug15_projection.py`)

Test của TV3 chỉ chạy 10 frame đầu của scene-0061 và ghép box theo khoảng cách tâm. QA kiểm chặt hơn:

- Chạy đủ 2 scene, toàn bộ keyframe.
- Ghép box theo đúng `annotation_token`: lấy box devkit trong hệ LiDAR, chuyển sang hệ camera bằng hàm `lidar_to_camera_transform` của `preview_qa.py`, rồi so với box devkit trong hệ camera (`BoxVisibility.NONE`).
- Thêm một test âm tính: công thức cũ trước khi sửa phải bị phát hiện là sai.

| Chỉ số | scene_01_easy | scene_02_hard |
|---|---|---|
| Frame | 39 | 40 |
| Cặp annotation devkit đã so | 4 699 | 2 090 |
| Lệch 8 đỉnh 3D lớn nhất (hệ camera) | 2.6e-13 m | 1.8e-13 m |
| Lệch pixel lớn nhất (box có đủ 8 đỉnh trước camera) | 3.1e-08 px (2 304 box) | 2.1e-08 px (1 142 box) |
| Box gói teacher ghép được với devkit | 687/687 | 956/956 |
| Lệch đỉnh box gói teacher (Euler `[rx, ry, rz]`) so với devkit | 4.3e-06 m | 3.2e-06 m |
| Test âm tính: công thức cũ `R_cs_c` | lệch 114.0 m → bị bắt | lệch 110.5 m → bị bắt |

Kết quả lưu trong `bug15_retest.json`. Lệnh chạy, từ gốc repo của nhánh T31, sau khi giải nén 2 ZIP teacher vào `data_pack/teacher/<scene>/`:

```
python qa/t31_bug15_retest/qa_bug15_projection.py --teacher-dir data_pack/teacher
```

## 3. Kiểm tra bằng mắt

Mình chạy `python converter/preview_qa.py --scene all`: render đủ 39/39 và 40/40 frame, xuất PNG, GIF và MP4. Box khớp vật thể trên ảnh CAM_FRONT: xe tải, ô tô, người đi bộ đều đúng vị trí và đúng hướng. Không còn box trôi ra giữa đường hay dạt lên viền ảnh.

- `QC_scene_01_easy_frame_000000_projection.jpg`
- `QC_scene_02_hard_frame_000023_projection.jpg`

## 4. Góp ý cho TV3 (không chặn, không tính lỗi)

- Mô tả của BUG-15 trên sheet ghi TC-31 "khớp theo annotation_token", nhưng code thực tế vẫn ghép theo tâm box (ngưỡng 0.05 m). Kết quả vẫn đúng, chỉ nên sửa lại mô tả cho khớp code.
- Nên cho `--test-tc31` chạy đủ 2 scene và mọi frame (hiện mặc định chỉ chạy scene-0061, 10 frame).
- Ở khung BEV, bảng thông tin góc trên đè lên vài box ở xa phía trước. Một số nhãn trên ảnh 2D chồng lên nhau (ví dụ `pedestrian#11` và `car#13`). Đây chỉ là chuyện hiển thị.
