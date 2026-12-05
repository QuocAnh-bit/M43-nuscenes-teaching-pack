# Checklist test UX (TC-13) — TV5 đóng vai học viên

Mục tiêu: một người mới làm theo `student_guide.md` vẽ thử 3–5 frame (Scene 1 và Scene 2) mà không vướng mắc; hướng dẫn và ảnh khớp giao diện thực tế.

## Trước khi test
- [v] Đã tải gói chính thức T19 từ Drive (4 ZIP + `MANIFEST.json`), kiểm tra `Get-FileHash` khớp SHA-256 trong `MANIFEST.json`
- [v] Đã ghi link Drive vào `README.md` và `student_guide.md`
- [v] Đã `git pull origin main`, đang ở nhánh riêng của TV5

## Khi làm theo hướng dẫn (ghi lại từng bước)
| Bước trong guide | Làm được? | Vướng mắc / chỗ guide sai | Ảnh chụp |
|---|---|---|---|
| Tạo task, upload ZIP |v | |ở folder instruction/images |
| Upload ZIP ~20 MB: thời gian chờ, có báo lỗi hay không | v| |ở folder instruction/images |
| Thấy point cloud + ảnh CAM_FRONT | v| |ở folder instruction/images |
| Task có đủ frame (Scene 1: 39, Scene 2: 40) |v | | ở folder instruction/images|
| Thêm nhãn / chọn class | v| |ở folder instruction/images |
| Vẽ cuboid (Scene 1) |v | |ở folder instruction/images |
| Chỉnh yaw theo ảnh CAM_FRONT | v| |ở folder instruction/images |
| Vật thể bị che khuất |v | | |
| Giữ track qua các frame (Scene 2) |v | | |
| Lưu / export / nộp bài |v | | |
| Thấy đủ 6 label đúng thứ tự (car, truck, bus, pedestrian, motorcycle, bicycle) | v| | |
| Nhận ra đầu xe trên point cloud (nhờ ảnh CAM_FRONT) | v| | |
| Phím tắt / thao tác dễ nhầm (ghi lại phím nào, bước nào) |v | dễ quên chỉnh hướng, bật hiển thị hướng ở góc dưới bên phải (Cuboid orientation)| |
| Gói student không có `annotations/` hay file đáp án | v| | |
| Chạy trên app.cvat.ai: import và hiển thị giống bản local (CVAT 2.81.0) | | | |

## Sau khi test
- [v] Điền ảnh chụp vào guide, sửa chỗ sai
- [v] Ghi kết quả TC-13 (PASS/FAIL, số liệu, link bằng chứng) vào `Check_Test_KetQua`, chỉ sửa dòng TV5
- [v] Log việc vào `Nhat_Ky_Cong_Viec`
- [ ] Nhờ TV4 rà chéo số frame, tên file, chỉ số (T23)
