# Hướng dẫn cho học viên — Vẽ 3D cuboid trên CVAT

> Trạng thái: **KHUNG (T12)**. Các bước thao tác cụ thể và ảnh chụp sẽ được điền ở T20–T21 sau khi test thực tế. Mục `TODO` = cần xác nhận trên giao diện CVAT thật.

## 0. Mục tiêu bài thực hành

- **Scene 1 (Easy):** vẽ đúng 3D cuboid cho từng vật thể trên point cloud.
- **Scene 2 (Hard):** giữ **cùng một track** cho cùng một vật thể xuyên suốt các frame, kể cả khi bị che khuất.

Thời lượng dự kiến: `TODO`.

## 1. Chuẩn bị

- Tài khoản CVAT (https://app.cvat.ai). `TODO`: workspace nào (Personal hay Organization Cohort5A) — chờ Mentor chốt.
- Gói dữ liệu student: `scene_01_easy_student.zip` và `scene_02_hard_student.zip` (`TODO`: link Drive; xác nhận tên file khi TV1 xuất gói chính thức ở T19).
- **Không giải nén** ZIP, upload nguyên file.

## 2. Tạo Task và upload dữ liệu

1. Vào **Tasks → Create new task**. `[CHÈN ẢNH]`
2. Đặt tên task, ví dụ `Scene1_Easy_<tên bạn>`.
3. Thêm nhãn (label) theo bảng class ở mục 3, **tạo đúng thứ tự** `car, truck, bus, pedestrian, motorcycle, bicycle` (khớp thứ tự trong `config.yaml`). `TODO`: cách thêm nhanh toàn bộ nhãn.
4. Ở phần chọn file, upload ZIP student. `[CHÈN ẢNH]`
5. Bấm Submit, chờ CVAT xử lý rồi mở Job.

Kiểm tra sau khi mở: thấy point cloud 3D và ảnh CAM_FRONT trong khung ảnh liên quan. Nếu không thấy ảnh, xem mục 8.

## 3. Bảng class

Dùng đúng 6 nhãn sau, **đúng chính tả và theo thứ tự**:

| STT | Nhãn | Lưu ý phân biệt |
|---|---|---|
| 1 | `car` | `TODO` (bổ sung sau khi test trên dữ liệu thật) |
| 2 | `truck` | `TODO` |
| 3 | `bus` | `TODO` |
| 4 | `pedestrian` | `TODO` |
| 5 | `motorcycle` | `TODO` (phân biệt với `bicycle`) |
| 6 | `bicycle` | `TODO` |

## 4. Làm quen giao diện 3D

`TODO` (kèm `[CHÈN ẢNH]` cho từng mục):

- Các khung nhìn: 3D, Top, Side, Front.
- Cách xoay, zoom, di chuyển trong khung 3D.
- Đối chiếu với ảnh CAM_FRONT để biết vật thể là gì.

## 5. Vẽ một cuboid

1. Chọn công cụ vẽ cuboid, chọn nhãn. `TODO`
2. Đặt box lên cụm điểm của vật thể. `TODO`
3. Chỉnh vị trí, kích thước (dài/rộng/cao) cho ôm khít. Kiểm tra ở cả 3 khung nhìn Top, Side, Front.
4. **Chỉnh hướng (yaw):** xoay box quanh trục Z sao cho đầu box trùng chiều di chuyển của vật thể. Xem khung Top-down và ảnh CAM_FRONT để xác nhận. `[CHÈN ẢNH]`

Tiêu chí box đạt:
- Ôm sát cụm điểm, không thừa/thiếu nhiều; đáy box chạm mặt đất.
- Đúng nhãn.
- Đúng hướng (không lệch 90°, không ngược 180°).

## 6. Vật thể bị che khuất

`TODO` (xác nhận quy ước với nhóm): quy tắc gán nhãn khi vật thể bị che một phần/hoàn toàn, khi nào bỏ qua (gợi ý theo đáp án: box ít hơn 5 điểm LiDAR đã được loại).

## 7. Giữ track xuyên suốt các frame (Scene 2)

- Mỗi vật thể thật = **một track**. Qua frame sau, tiếp tục dùng track đó, không tạo track mới.
- Khi vật thể bị che rồi xuất hiện lại, nối lại về đúng track cũ.
- `TODO`: thao tác nhảy frame, nội suy (interpolation), tạo/nối track trên CVAT. `[CHÈN ẢNH]`

## 8. Lỗi thường gặp

| Hiện tượng | Gợi ý xử lý |
|---|---|
| Màn hình 3D đen hoặc báo lỗi đọc file | Kiểm tra lại file ZIP đã tải đủ chưa, thử upload lại |
| Chỉ có point cloud, không có ảnh 2D | Báo nhóm (TV2): có thể sai cấu trúc `related_images/` |
| Box xoay ngang thân xe hoặc đầu xe quay ngược | Chỉnh lại yaw theo mục 5 |
| Box bị vuông/mập bất thường | Kiểm tra lại dài/rộng, đừng đổi chỗ hai chiều |
| Cùng một xe bị đổi track sang ID khác | Gộp về track cũ theo mục 7 |

## 9. Lưu và nộp bài

`TODO`: cách lưu (Save), export định dạng nào, nộp cho ai/ở đâu.
