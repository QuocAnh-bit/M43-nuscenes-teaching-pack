# Checklist test UX (TC-13) — TV5 đóng vai học viên

Mục tiêu: một người mới làm theo `student_guide.md` vẽ thử 3–5 frame (Scene 1 và Scene 2) mà không vướng mắc; hướng dẫn và ảnh khớp giao diện thực tế.

## Trước khi test
- [x] Đã tải gói chính thức T19 từ Drive (4 ZIP + `MANIFEST.json`), kiểm tra `Get-FileHash` khớp SHA-256 trong `MANIFEST.json`
- [x] Đã ghi link Drive vào `README.md` và `student_guide.md`
- [x] Đã `git pull origin main`, đang ở nhánh riêng của TV5

## Khi làm theo hướng dẫn (ghi lại từng bước)
| Bước trong guide | Làm được? | Vướng mắc / chỗ guide sai | Ảnh chụp |
|---|---|---|---|
| Tạo task, upload ZIP | Đạt | | `instructions/images/task_create.png`, `zip_upload.png` |
| Upload ZIP ~20 MB: thời gian chờ, có báo lỗi hay không | Đạt | | `instructions/images/zip_upload.png` |
| Thấy point cloud + ảnh CAM_FRONT | Đạt | | `instructions/images/view.png`, `camera_compare.png` |
| Task có đủ frame (Scene 1: 39, Scene 2: 40) | Đạt | | `instructions/images/view.png` |
| Thêm nhãn / chọn class | Đạt | | `instructions/images/label.png` |
| Vẽ cuboid (Scene 1) | Đạt | | `instructions/images/box.png` |
| Chỉnh yaw theo ảnh CAM_FRONT | Đạt | | `instructions/images/direction.png` |
| Vật thể bị che khuất | Đạt | | |
| Giữ track qua các frame (Scene 2) | Đạt | | |
| Lưu / export / nộp bài | Đạt | | |
| Thấy đủ 6 label đúng thứ tự (car, truck, bus, pedestrian, motorcycle, bicycle) | Đạt | | |
| Nhận ra đầu xe trên point cloud (nhờ ảnh CAM_FRONT) | Đạt | | |
| Phím tắt / thao tác dễ nhầm (ghi lại phím nào, bước nào) | Đạt | Dễ quên chỉnh hướng, bật hiển thị hướng ở góc dưới bên phải (Cuboid orientation) | |
| Gói student không có `annotations/` hay file đáp án | Đạt | | |
| Môi trường kiểm thử thực tế | Đạt | Thực hiện trên CVAT local 2.81.0 (cùng phiên bản với QA T18) | |

## Sau khi test
- [x] Điền ảnh chụp vào guide, sửa chỗ sai
- [x] Ghi kết quả TC-13 (PASS/FAIL, số liệu, link bằng chứng) vào `Check_Test_KetQua`, chỉ sửa dòng TV5
- [x] Log việc vào `Nhat_Ky_Cong_Viec`
- [x] Nhờ TV4 rà chéo số frame, tên file, chỉ số (T23)
