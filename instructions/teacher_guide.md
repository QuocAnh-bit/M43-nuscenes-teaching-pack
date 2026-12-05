# Hướng dẫn cho giảng viên — Import đáp án, chấm điểm, đối chiếu GT

## 1. Nội dung gói teacher/

- `annotations/default.json`: đáp án GT (Datumaro 3D 1.0), 6 class: `car`, `truck`, `bus`, `pedestrian`, `motorcycle`, `bicycle`.
- `point_clouds/default/frame_XXXXXX.pcd`: point cloud.
- `related_images/default/frame_XXXXXX/image_0.jpg`: ảnh CAM_FRONT.

Đáp án đã lọc theo `config.yaml`: chỉ giữ 6 class, bỏ box có `num_lidar_pts < 5` và box xa quá 60 m (`max_distance_m`); các vật thể ngoài 6 class (barrier, cone...) không có trong GT. `track_id` là số nguyên cố định theo `instance_token` xuyên suốt scene.

## 2. Import gói teacher lên CVAT

1. Tạo task/upload dữ liệu cho scene cần xem.
2. Import annotation định dạng **Datumaro 3D**. ![Menu/Upload annotation](images/upload_button.png)![chọn định dạng](images/anno_format.png)
3. Mở job, kiểm tra hiển thị đủ frame và ảnh CAM_FRONT.
4. Bật hiển thị đáp án GT để đối chiếu ( mở task teacher cạnh task học viên).

## 3. Cách chấm bài của học viên


| Tiêu chí | Mô tả | Điểm |
|---|---|---|
| Vị trí & kích thước | Box ôm khít cụm điểm, so với GT | 20%|
| Hướng (yaw) | Không lệch 90° hoặc ngược 180° | 20% |
| Nhãn class | Đúng 1 trong 6 class chuẩn | 30% |
| Đáy box | Đáy box chạm mặt đất, không lơ lửng/chìm | 10% |
| Tracking (Scene 2) | Giữ ổn định track_id | 15% |
| Độ đầy đủ | Không bỏ sót vật thể hợp lệ | 5%|

## 4. Đối chiếu với GT

cách đặt bài học viên cạnh đáp án (hai task song song hoặc export rồi so sánh).

## 5. Chỉ số chất lượng của GT (tham khảo)

Mục tiêu của nhóm: sai số số điểm LiDAR trong box so với num_lidar_pts gốc < 1%, đo bằng converter/verify_gt.py.

Trước khi qua CVAT, trên gói chính thức (T19, build ngày 05/12/2026), cả 2 scene đều đạt với mean_point_error_pct = 0.0% (scene_01_easy: 39 frame, scene_02_hard: 40 frame). Độ lệch thời gian lớn nhất giữa LiDAR và camera là 40.14 ms (scene_01_easy) và 37.76 ms (scene_02_hard).

Sau khi qua CVAT (số Pilot T18): CVAT làm tròn số thập phân ngay khi import (BUG-07), nên GT hiển thị trên CVAT lệch nhẹ so với GT gốc. Sai số số điểm trong box trung bình 0.51%, tâm lệch tối đa 0.83 cm, kích thước lệch tối đa 0.5 cm, góc lệch tối đa 0.48°. Box người đi bộ nhỏ có thể lệch tới 33% (ví dụ 6 → 8 điểm). Vì vậy đừng yêu cầu học viên khớp tuyệt đối với GT, và với box có dưới 20 điểm LiDAR chỉ chấm với dung sai ±2 điểm.

Các ngưỡng tâm < 1 cm và yaw < 0.5° là ngưỡng dùng để kiểm tra chất lượng GT của nhóm, không dùng để chấm điểm học viên.

## 6. Lưu ý khi dạy

- Giữ gói teacher riêng với học viên, **tuyệt đối không phát lẫn** (gói student không được chứa `annotations/`).
- Gợi ý lỗi học viên hay mắc: box lệch hướng, nhầm chiều dài/rộng, đổi track khi vật thể bị che.
