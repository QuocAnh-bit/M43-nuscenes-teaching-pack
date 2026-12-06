# Hướng dẫn cho học viên — Vẽ 3D cuboid trên CVAT


## 0. Mục tiêu bài thực hành

- **Scene 1 (Easy):** vẽ đúng 3D cuboid cho từng vật thể trên point cloud.
- **Scene 2 (Hard):** giữ **cùng một track** cho cùng một vật thể xuyên suốt các frame, kể cả khi bị che khuất.

Thời lượng dự kiến: 2h

## 1. Chuẩn bị

- CVAT 2.81.0 chạy local (`http://localhost:8080`).
- Gói dữ liệu student (bản chính thức T19) link Drive: https://drive.google.com/drive/folders/1zRj46c2Pl5nwcj8AVaQFxH-mZNLtD7vB

| Gói | Scene | Số frame | Dung lượng |
|---|---|---|---|
| `scene_01_easy_student.zip` | Easy (scene-0061) | 39 | khoảng 20 MB |
| `scene_02_hard_student.zip` | Hard (scene-0103) | 40 | khoảng 20 MB |

- Gói student chỉ có point cloud và ảnh CAM_FRONT, **không có đáp án**.
- **Không giải nén** ZIP, upload nguyên file. Mỗi file khoảng 20 MB nên upload có thể mất một lúc, hãy chờ đến khi CVAT báo xử lý xong.
- Làm Scene 1 xong rồi mới sang Scene 2.

## 2. Tạo Task và upload dữ liệu

1. Vào **Tasks → Create new task**. ![task_create](images/task_create.png)
2. Đặt tên task, ví dụ `Scene1_Easy_<tên bạn>`.
3. Thêm nhãn (label) theo bảng class ở mục 3, **tạo đúng thứ tự** `car, truck, bus, pedestrian, motorcycle, bicycle` (khớp thứ tự trong `config.yaml`). Cách thêm nhanh toàn bộ nhãn: copy nội dung file `instructions/data/label.json` dán vào mục `Raw` trong giao diện tạo task.
4. Ở phần chọn file, upload ZIP student. ![zip_upload](images/zip_upload.png)
5. Bấm Submit, chờ CVAT xử lý rồi mở Job.

Kiểm tra sau khi mở: thấy point cloud 3D và ảnh CAM_FRONT trong khung ảnh liên quan, và task có đủ số frame (Scene 1: 39, Scene 2: 40). Nếu không thấy ảnh, xem mục 8.

## 3. Bảng class

Dùng đúng 6 nhãn sau, **đúng chính tả và theo thứ tự**:

| STT | Nhãn | Lưu ý phân biệt |
|---|---|---|
| 1 | `car` | Xe con, SUV, xe 4 bánh cỡ nhỏ (dài khoảng 4–5 m), bao gồm cả xe cứu thương (`vehicle.emergency.ambulance`) và xe cảnh sát (`vehicle.emergency.police`). Nhỏ và thấp hơn rõ rệt so với `truck` và `bus`. |
| 2 | `truck` | Xe tải, xe thùng, xe công trình (`vehicle.construction`) và xe đầu kéo/rơ-moóc (`vehicle.trailer`): dài và cao hơn `car`, box phải ôm cả thùng xe. Khác `bus` ở chỗ không có dãy cửa sổ chở khách. |
| 3 | `bus` | Xe buýt: rất dài, cao, thân xe liền khối có dãy cửa sổ, thường dài hơn nhiều so với `truck`. Nhìn ảnh CAM_FRONT để chắc chắn. *(Lưu ý: `scene_02_hard` / `scene-0103` sau lọc có `0` box `bus` theo `BUG-08`.)* |
| 4 | `pedestrian` | Người đi bộ (bao gồm cả trẻ em, công nhân, cảnh sát, xe đẩy, xe lăn, `personal_mobility`): box nhỏ, đứng thẳng, ít điểm LiDAR nên dễ bị đặt lệch. Hãy đối chiếu ảnh CAM_FRONT để xác định đúng vị trí và hướng. |
| 5 | `motorcycle` | Xe máy, mô tô: lớn và dày hơn `bicycle`, nhiều điểm LiDAR hơn. |
| 6 | `bicycle` | Xe đạp: rất mảnh, ít điểm LiDAR, dễ nhầm với `motorcycle`. |

## 4. Làm quen giao diện 3D

- Các khung nhìn: 3D, Top, Side, Front.![khung nhìn: ](images/view.png)
- Cách xoay, zoom, di chuyển trong khung 3D: giữ chuột trái để xoay, giữ chuột phải để di chuyển
- Đối chiếu với ảnh CAM_FRONT để biết vật thể là gì.![đối chiếu camera trước](images/camera_compare.png)

## 5. Vẽ một cuboid

1. Chọn công cụ vẽ cuboid, chọn nhãn. ![chọn class để vẽ cuboid](images/label.png)
2. Đặt box lên cụm điểm của vật thể (double-click) ![đặt box vào vật](images/box.png)
3. **Chỉnh hướng (yaw):** xoay box quanh trục Z sao cho đầu box trùng chiều di chuyển của vật thể. Xem khung Top-down và ảnh CAM_FRONT để xác nhận. ![chỉnh hướng](images/direction.png)
4. Chỉnh vị trí, kích thước (dài/rộng/cao) cho ôm khít. Kiểm tra ở cả 3 khung nhìn Top, Side, Front.


Tiêu chí box đạt:
- Ôm sát cụm điểm, không thừa/thiếu nhiều; đáy box chạm mặt đất.
- Đúng nhãn.
- Đúng hướng (không lệch 90°, không ngược 180°).

## 6. Vật thể bị che khuất

Quy tắc gán nhãn khi vật thể bị che một phần hoặc hoàn toàn: vẫn vẽ box bám theo cụm điểm nhìn thấy nếu còn từ **5 điểm LiDAR trở lên** (trong tầm `60 m`); bỏ qua (không vẽ hoặc bật Outside) nếu vật thể bị che khuất hoàn toàn / còn ít hơn 5 điểm LiDAR.

## 7. Giữ track xuyên suốt các frame (Scene 2)

- Mỗi vật thể thật = **một track**. Qua frame sau, tiếp tục dùng track đó, không tạo track mới.
- Khi vật thể ra khỏi tầm nhìn hoặc còn `< 5` điểm LiDAR thì bật **Outside** (phím `O`) thay vì xóa box; khi vật thể xuất hiện lại thì tắt **Outside** để tiếp tục giữ đúng track cũ.
- Cần đặt keyframe ở các giai đoạn vật đổi hướng/vận tốc, rồi quay lại tinh chỉnh các frame được nội suy.

## 8. Lỗi thường gặp

| Hiện tượng | Gợi ý xử lý |
|---|---|
| Màn hình 3D đen hoặc báo lỗi đọc file | Kiểm tra lại file ZIP đã tải đủ chưa, thử upload lại |
| Chỉ có point cloud, không có ảnh 2D | Báo nhóm (TV2): có thể sai cấu trúc `related_images/` |
| Box xoay ngang thân xe hoặc đầu xe quay ngược | Chỉnh lại yaw theo mục 5 |
| Box bị vuông/mập bất thường | Kiểm tra lại dài/rộng, đừng đổi chỗ hai chiều |
| Cùng một xe bị đổi track sang ID khác | Gộp về track cũ theo mục 7 |

## 9. Lưu và nộp bài

Nhấn **Menu → Export job dataset**, chọn định dạng **Datumaro 3D 1.0**, đặt tên file theo mẫu `<scene>_<họ tên>.zip` (ví dụ `scene_01_easy_NguyenVanA.zip`) và nộp cho giảng viên.
