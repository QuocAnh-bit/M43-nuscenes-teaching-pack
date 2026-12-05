# Hướng dẫn cho giảng viên — Import đáp án, chấm điểm, đối chiếu GT

> Trạng thái: **KHUNG (T12)**. Hoàn thiện ở T22.

## 1. Nội dung gói teacher/

- `annotations/default.json`: đáp án GT (Datumaro 3D 1.0), 6 class: `car`, `truck`, `bus`, `pedestrian`, `motorcycle`, `bicycle`.
- `point_clouds/default/frame_XXXXXX.pcd`: point cloud.
- `related_images/default/frame_XXXXXX/image_0.jpg`: ảnh CAM_FRONT.

Đáp án đã lọc theo `config.yaml`: chỉ giữ 6 class, bỏ box có `num_lidar_pts < 5` và box xa quá 60 m (`max_distance_m`); các vật thể ngoài 6 class (barrier, cone...) không có trong GT. `track_id` là số nguyên cố định theo `instance_token` xuyên suốt scene.

## 2. Import gói teacher lên CVAT

1. Tạo task/upload dữ liệu cho scene cần xem.
2. Import annotation định dạng **Datumaro 3D**. ![Menu/Upload annotation](images/upload_button.png.png)![chọn định dạng](images/anno_format.png.png)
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

Mục tiêu của nhóm: sai số số điểm LiDAR trong box so với `num_lidar_pts` gốc **< 1%**, đo bằng `converter/verify_gt.py`.

Lưu ý khi đối chiếu bài học viên với GT: CVAT làm tròn 2 chữ số thập phân khi export. Trên mẫu T04 (31 box), sai lệch do làm tròn gồm: tâm trung bình 0.51 cm (tối đa 0.68 cm), yaw trung bình 0.13° (tối đa 0.32°), kích thước tối đa 0.5 cm, số điểm trong box trung bình 0.59% (tối đa 8.3%, nặng nhất ở người đi bộ và box ít điểm). Vì vậy đừng yêu cầu học viên khớp tuyệt đối với GT. Kết quả `verify_gt.py` trên gói chính thức (T19, build ngày 05/12/2026): cả 2 scene đạt, `mean_point_error_pct` = 0.0% (scene_01_easy: 39 frame, scene_02_hard: 40 frame). Con số này đo trên GT **trước khi** đưa qua CVAT, nên chưa gồm sai lệch do CVAT làm tròn ở trên. Độ lệch thời gian lớn nhất giữa LiDAR và camera là 40.14 ms (scene_01_easy) và 37.76 ms (scene_02_hard).

ngưỡng chấm cho bài học viên (đề xuất của T04): tâm < 1 cm, yaw < 0.5° khi so round-trip.

## 6. Lưu ý khi dạy

- Giữ gói teacher riêng với học viên, **tuyệt đối không phát lẫn** (gói student không được chứa `annotations/`).
- Gợi ý lỗi học viên hay mắc: box lệch hướng, nhầm chiều dài/rộng, đổi track khi vật thể bị che.
