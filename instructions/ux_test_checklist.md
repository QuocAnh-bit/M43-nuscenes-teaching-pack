# Checklist test UX (TC-13) — TV5 đóng vai học viên

Mục tiêu: một người mới làm theo `student_guide.md` vẽ thử 3–5 frame (Scene 1 và Scene 2) mà không vướng mắc; hướng dẫn và ảnh khớp giao diện thực tế.

## Trước khi test
- [ ] Có gói student chính thức (sau T19) và đã ghi link Drive
- [ ] Đã `git pull origin main`, đang ở nhánh riêng của TV5

## Khi làm theo hướng dẫn (ghi lại từng bước)
| Bước trong guide | Làm được? | Vướng mắc / chỗ guide sai | Ảnh chụp |
|---|---|---|---|
| Tạo task, upload ZIP | | | |
| Thấy point cloud + ảnh CAM_FRONT | | | |
| Thêm nhãn / chọn class | | | |
| Vẽ cuboid (Scene 1) | | | |
| Chỉnh yaw theo ảnh CAM_FRONT | | | |
| Vật thể bị che khuất | | | |
| Giữ track qua các frame (Scene 2) | | | |
| Lưu / export / nộp bài | | | |
| Thấy đủ 6 label đúng thứ tự (car, truck, bus, pedestrian, motorcycle, bicycle) | | | |
| Nhận ra đầu xe trên point cloud (nhờ ảnh CAM_FRONT) | | | |
| Phím tắt / thao tác dễ nhầm (ghi lại phím nào, bước nào) | | | |
| Gói student không có `annotations/` hay file đáp án | | | |
| Chạy trên app.cvat.ai: import và hiển thị giống bản local (CVAT 2.81.0) | | | |

## Sau khi test
- [ ] Điền ảnh chụp vào guide, sửa chỗ sai
- [ ] Ghi kết quả TC-13 (PASS/FAIL, số liệu, link bằng chứng) vào `Check_Test_KetQua`, chỉ sửa dòng TV5
- [ ] Log việc vào `Nhat_Ky_Cong_Viec`
- [ ] Nhờ TV4 rà chéo số frame, tên file, chỉ số (T23)
