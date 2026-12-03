# Hướng dẫn cho giảng viên — Import đáp án, chấm điểm, đối chiếu GT

> Trạng thái: **KHUNG (T12)**. Hoàn thiện ở T22.

## 1. Nội dung gói teacher/

- `annotations/default.json`: đáp án GT (Datumaro 3D 1.0), 6 class: `car`, `truck`, `bus`, `pedestrian`, `motorcycle`, `bicycle`.
- `point_clouds/default/frame_XXXXXX.pcd`: point cloud.
- `related_images/default/frame_XXXXXX/image_0.jpg`: ảnh CAM_FRONT.

Đáp án đã lọc theo `config.yaml`: chỉ giữ 6 class, bỏ box có `num_lidar_pts < 5` và box xa quá 60 m (`max_distance_m`); các vật thể ngoài 6 class (barrier, cone...) không có trong GT. `track_id` là số nguyên cố định theo `instance_token` xuyên suốt scene.

## 2. Import gói teacher lên CVAT

`TODO` (xác nhận trên CVAT thật, kèm `[CHÈN ẢNH]`):

1. Tạo task/upload dữ liệu cho scene cần xem.
2. Import annotation định dạng **Datumaro 3D**.
3. Mở job, kiểm tra hiển thị đủ frame và ảnh CAM_FRONT.
4. Bật hiển thị đáp án GT để đối chiếu (`TODO`: thao tác cụ thể trên CVAT, ví dụ mở task teacher cạnh task học viên).

## 3. Cách chấm bài của học viên

`TODO`: chốt cùng nhóm. Các tiêu chí gợi ý:

| Tiêu chí | Mô tả | Điểm |
|---|---|---|
| Vị trí & kích thước | Box ôm khít cụm điểm, so với GT | `TODO` |
| Hướng (yaw) | Không lệch 90° hoặc ngược 180° | `TODO` |
| Nhãn class | Đúng 1 trong 6 class chuẩn | `TODO` |
| Đáy box | Đáy box chạm mặt đất, không lơ lửng/chìm | `TODO` |
| Tracking (Scene 2) | Giữ ổn định track_id | `TODO` |
| Độ đầy đủ | Không bỏ sót vật thể hợp lệ | `TODO` |

## 4. Đối chiếu với GT

`TODO`: cách đặt bài học viên cạnh đáp án (hai task song song hoặc export rồi so sánh).

## 5. Chỉ số chất lượng của GT (tham khảo)

Mục tiêu của nhóm: sai số số điểm LiDAR trong box so với `num_lidar_pts` gốc **< 1%**, đo bằng `converter/verify_gt.py`.

Lưu ý khi đối chiếu bài học viên với GT: CVAT làm tròn 2 chữ số thập phân khi export. Trên mẫu T04 (31 box), sai lệch do làm tròn gồm: tâm trung bình 0.51 cm (tối đa 0.68 cm), yaw trung bình 0.13° (tối đa 0.32°), kích thước tối đa 0.5 cm, số điểm trong box trung bình 0.59% (tối đa 8.3%, nặng nhất ở người đi bộ và box ít điểm). Vì vậy đừng yêu cầu học viên khớp tuyệt đối với GT. `TODO`: điền số liệu Pilot do TV4 đo và ngưỡng chấm (đề xuất của T04: tâm < 1 cm, yaw < 0.5° khi so round-trip).

## 6. Lưu ý khi dạy

- Giữ gói teacher riêng với học viên, **tuyệt đối không phát lẫn** (gói student không được chứa `annotations/`).
- Gợi ý lỗi học viên hay mắc: box lệch hướng, nhầm chiều dài/rộng, đổi track khi vật thể bị che.
