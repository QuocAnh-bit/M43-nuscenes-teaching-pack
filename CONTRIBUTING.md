# Quy tắc làm việc & Chống Conflict (M43 — nuScenes-mini 3D Teaching Pack)

> Đồng bộ với tab **`Rule_Chong_Conflict`** trên Google Sheet quản lý nhóm.

## 1. Quyền sở hữu File (File Ownership — Rule R03)
| File / Thư mục | Owner | Quy tắc |
| --- | --- | --- |
| `converter/config.yaml` | `TV1` | Khóa cấu trúc key sau GĐ1; đề xuất sửa qua PR |
| `converter/build_pack.py` | `TV1` | Ghép nối pipeline tổng & đóng gói ZIP |
| `converter/lidar_media.py` | `TV2` | Xử lý `.pcd.bin → .pcd` & đồng bộ ảnh `CAM_FRONT` |
| `converter/convert_annotations.py` | `TV3` | Tọa độ `Global → Ego → LiDAR`, `yaw`, lọc box & JSON |
| `converter/verify_gt.py` | `TV4` | Đo định lượng GT fidelity (`< 1%`) |
| `data_pack/` | `TV1` | **KHÔNG commit `.pcd` / `.zip` / `.jpg` lên Git** |
| `instructions/` | `TV5` | Tài liệu `README`, `student_guide`, `teacher_guide` |
| `samples/` | `TV4` | File JSON mẫu đích export từ CVAT |

## 2. 8 Quy tắc vàng Git Workflow
1. **R01 — Nhánh riêng**: Cấm push thẳng `main`. Tạo nhánh theo chuẩn `feat/TVx-Txx-mo-ta` hoặc `fix/TVx-BUGxx-mo-ta`.
2. **R02 — Pull trước khi code**: Luôn chạy `git pull origin main` trước khi tạo nhánh mới và trước khi mở PR.
3. **R03 — Tôn trọng File Ownership**: Không sửa file của Owner khác trong cùng PR.
4. **R04 — Khóa Interface**: Bám đúng chữ ký hàm đã khai báo đầu file `converter/build_pack.py`.
5. **R05 — Cấm commit file nặng**: `.gitignore` đã chặn `nuScenes-mini/`, `*.pcd`, `*.pcd.bin`, `*.zip`.
6. **R06 — PR kèm kết quả Test**: Ghi rõ `TC-xx` đã `PASS` trong tab `Check_Test_KetQua` trước khi merge.
7. **R07 — Đồng bộ tên frame**: Dùng đúng `frame_name_template` trong `converter/config.yaml` (`frame_000000`).
8. **R08 — Chống conflict trên Sheet**: Chỉ cập nhật dòng mang `Mã TV` của mình; không sửa ô công thức nền xanh.
