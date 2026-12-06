# M43 CVAT 3D-to-2D Live Overlay Extension

Extension nhỏ (Manifest V3) giúp **chiếu trực tiếp hộp 3D** (cả hộp **học sinh tự vẽ** lẫn **đáp án Teacher GT**) lên khung ảnh camera 2D (`related_images`) ngay trong giao diện **CVAT Local (`http://localhost:8080`)**.

## Cài đặt trong 10 giây (Chrome / Edge)
1. Đảm bảo **M43 Studio** đang chạy tại `http://127.0.0.1:8765` (để cung cấp ma trận hiệu chuẩn `K`, `R_rel`, `t_rel` chính xác `0.033 px`).
2. Mở Chrome / Edge, gõ vào thanh địa chỉ:
   - Chrome: `chrome://extensions`
   - Edge: `edge://extensions`
3. Bật công tắc **Developer mode** (Chế độ dành cho nhà phát triển) ở góc trên bên phải.
4. Bấm **Load unpacked** (Tải tiện ích đã giải nén) và chọn thư mục:
   `tools/cvat_3d_overlay_ext`
5. Mở bất kỳ Job 3D nào trên `http://localhost:8080` → góc dưới bên trái sẽ hiện thanh **`🎯 M43 3D→2D`** và toàn bộ hộp 3D sẽ tự động phóng thẳng lên ảnh camera 2D trong CVAT!

## Cách dùng cho Học sinh & Giáo viên
- **Giáo viên (Task Đáp án):** Mở Job là toàn bộ hộp 3D GT tự động hiện lên ảnh camera 2D theo từng frame.
- **Học sinh (Task Giao bài):** Học sinh vẽ hoặc kéo chỉnh hộp 3D trên mây điểm LiDAR, bấm **`Ctrl + S`** (Lưu trong CVAT) → sau ~0.6 giây hộp 3D của chính học sinh sẽ tự động phóng lên ảnh camera 2D trong CVAT để tự kiểm tra độ khớp!
