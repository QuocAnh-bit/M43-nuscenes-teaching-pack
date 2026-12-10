# Hướng Dẫn Demo M43 Studio v2 Cho Mentor / Hội Đồng

> **Phiên bản áp dụng:** `main` (**M43 Studio v2**) · **Nhánh dự phòng an toàn:** `backup/pre-upgrade-v1`  
> **Định vị sản phẩm khi trình bày:** *Nền tảng Đào tạo, Kiểm định, Chấm thi & Sản xuất Ground Truth Gán nhãn 3D LiDAR (Benchmark + Consensus + 6-Cam Sensor Fusion QA) — 100% mã nguồn mở, tự chủ bằng Docker.*

---

## 1. Dữ Liệu & Môi Trường Cần Chuẩn Bị (Làm trước giờ G 15 phút)

### 1.1. Các nguồn dữ liệu & đường dẫn bàn giao bắt buộc
| Hạng mục | Đường dẫn / Link | Mục đích khi demo |
|---|---|---|
| **GitHub chính thức (`main`)** | https://github.com/QuocAnh-bit/M43-nuscenes-teaching-pack | Chứng minh code sạch, 0 conflict, kiến trúc tách Backend/Frontend + Docker. |
| **Drive 4 gói ZIP T19 (chính thức)** | https://drive.google.com/drive/folders/1zRj46c2Pl5nwcj8AVaQFxH-mZNLtD7vB | 4 file ZIP chuẩn (`scene_01_easy`, `scene_02_hard`, Student/Teacher) + `MANIFEST.json` SHA-256. |
| **Drive T31 Preview QA (GIF/MP4)** | https://drive.google.com/drive/folders/17v-uVvYmPl95Ki-v2d0ZTuqvPKpUy878 | Ảnh/GIF/MP4 kiểm định 3D+BEV dự phòng nếu máy chiếu lag. |
| **Google Sheet quản lý dự án** | https://docs.google.com/spreadsheets/d/1EOn2iSspHJmnWMhtbHiVbON0L-mCBBbY9a6ryM3OL_0/edit | Chứng minh tiến độ, ma trận kiểm thử 14/14 TC PASS & bug log đã fix. |
| **Dữ liệu gốc `nuScenes-mini`** | Đặt tại `data/nuScenes-mini/v1.0-mini/` (~4 GB) | Dùng để quét 10 scenes, build bộ đề mới 6-cam và tính ma trận chiếu `0.033 px`. |
| **Bộ đề 6 Camera dựng sẵn** | `data_pack/packs/Demo_6Cam_Full/` | Dựng sẵn `scene_01_easy` + `scene_02_hard` đủ 6 cam (mở web tự chọn sẵn bộ này). |
| **Bộ file test chấm & QA chéo** | `data_pack/demo_kit/` (tạo bằng 1 lệnh bên dưới) | 5 file `.zip` mẫu để bấm demo Mục 3 (Chấm lẻ / Chấm cả lớp / Chống chép bài) & Mục 4 (QA Chéo). |
| **Slide trình chiếu & Video dự phòng** | `docs/M43_Demo_Slides.html` & `docs/M43_Demo_Walkthrough.mp4` | Trình chiếu 10 trang KPI & clip dự phòng có giọng thuyết minh tiếng Việt. |

### 1.2. Bộ lệnh khởi động chuẩn (chạy trong PowerShell tại thư mục repo)
```powershell
# 1. Cập nhật code mới nhất (nếu chạy trên máy thành viên khác)
git pull origin main

# 2. (Nếu máy chưa có bộ đề Demo_6Cam_Full) Build 1 lần trong ~15 giây:
#    -> Mở web Mục 1, tick scene-0103 + scene-0655, đặt tên Demo_6Cam_Full, tick "Đủ 6 Camera 360°"

# 3. Sinh nhanh bộ 5 file test chấm & QA chéo (~2 giây) vào data_pack/demo_kit/
python tools/prep_demo_data.py

# 4. Chạy M43 Studio v2 (tự mở trình duyệt tại http://127.0.0.1:8765)
python tools/m43_studio.py
```

*(Tùy chọn chạy bằng **Docker** để chứng minh khả năng đóng gói triển khai: `docker compose up -d` → mở `http://localhost:8765`.)*

*(Nếu demo **Mục 2 — Kết nối CVAT Local**, bật thêm Docker CVAT trước giờ G: `docker compose up -d` tại thư mục cài CVAT → kiểm tra `http://localhost:8080` vào được bình thường.)*

### 1.3. Mở sẵn 3 tab trình duyệt trước khi gọi Thầy
1. **Tab 1:** `docs/M43_Demo_Slides.html` (Slide tổng quan 10 trang).
2. **Tab 2:** `http://127.0.0.1:8765` (**M43 Studio v2** — kiểm tra góc trên đã chọn sẵn `Bộ đề: Demo_6Cam_Full`).
3. **Tab 3:** `http://localhost:8080` (**CVAT Local 2.81.0** đã đăng nhập sẵn, mở sẵn 1 Job 3D để show `truck#4` nếu Thầy hỏi xem trực tiếp trong CVAT).

---

## 2. Kịch Bản Demo 10 Phút Chi Tiết (Bấm Nút Nào — Nói Câu Gì)

### Mở đầu (`0:00 – 1:15`) — Chốt KPI & Định vị sản phẩm
- **Màn hình:** Mở `docs/M43_Demo_Slides.html` (Slide 1–3).
- **Câu nói ăn điểm:**
  > *"Thưa Thầy, M43 không chỉ dừng ở script chuyển đổi dữ liệu `nuScenes-mini` sang CVAT, mà nhóm đã hoàn thiện thành **M43 Studio v2** gồm **2 nhánh thực tế**: (1) Đào tạo, giao bài & chấm thi gán nhãn 3D tự động trên dữ liệu có GT, và (2) QA chéo 2 người vẽ để sản xuất Ground Truth sạch cho dữ liệu LiDAR riêng chưa có nhãn. Toàn bộ đạt **14/14 TC PASS**, sai số GT sau CVAT chỉ **0.51%** (< 1% KPI), **170 track** liên tục, **0 lộ đáp án** và chạy nhẹ hoàn toàn trên CPU."*

---

### Màn 1 (`1:15 – 2:45`) — Đa nguồn dữ liệu & Đóng gói Bộ Đề Không Ghi Đè (**Mục 1**)
- **Thao tác trên `http://127.0.0.1:8765` → Sidebar Mục 1 (`📦 1. Tạo & Quản Lý Bộ Đề`):**
  1. Chỉ vào **3 thẻ Plug-in Adapter**: `nuScenes`, `KITTI 3D`, và `Dữ liệu LiDAR riêng / ROS2 (.pcd/.bin)` (bấm thử qua lại để thấy kiến trúc rắc cắm đa nguồn, bảng 10 scenes nuScenes được giữ cache không mất).
  2. Chỉ sang cột phải **`Kho Bộ Đề Hiện Có`**: nhấn mạnh bản chính thức `T19 (1-Cam)` và `Demo_6Cam_Full (6-Cam)` lưu tách thư mục riêng (`data_pack/packs/`), **không bao giờ ghi đè bộ cũ**, có mã băm `SHA-256` & nút **`✅ Self-Test (0 GT Leak)`**.
  3. *(Nếu còn dư thời gian)* Bấm **`✅ Self-Test (0 GT Leak)`** cho Thầy thấy output `PASS` ngay trực tiếp.
- **Câu nói ăn điểm:**
  > *"Giảng viên muốn ra nhiều mã đề khác nhau (ngày/đêm/mưa/ngã tư) hoặc cắm thêm dữ liệu KITTI hay LiDAR tự quay ngoài thực tế đều làm trực tiếp tại đây; mỗi bộ đề nằm tách thư mục độc lập, đảm bảo 0% lộ đáp án ở gói Student."*

---

### Màn 2 (`2:45 – 4:15`) — Soi Trực Quan 6 Camera 360° (`0.033 px`) (**Mục 5**)
- **Thao tác → Sidebar Mục 5 (`🛰️ 5. Soi 6-Cam & Visual Diff`):**
  1. Kiểm tra đang chọn **`Demo_6Cam_Full` → `scene_01_easy`**, tích **`Quỹ đạo Track`** và **`Chiếu 3D lên 6 Camera`**.
  2. Bấm **`▶ Phát`** cho chạy vài giây, sau đó bấm **`⏸ Dừng`** và **click trực tiếp vào `truck #4`** trên bản đồ BEV bên trái → hộp xe tải sáng viền trắng đồng bộ trên cả BEV, `CAM_FRONT` và `CAM_FRONT_LEFT`, dưới BEV hiện đủ tọa độ, kích thước và góc **Euler `[rx, ry, rz]`**.
  3. Chuyển sang **`scene_02_hard`** (giao lộ đông đúc, 98 tracks) cho chạy 3–4 giây để chứng minh đủ 6 góc cam trước/sau đều khớp.
- **Câu nói ăn điểm:**
  > *"CVAT gốc không tự chiếu hộp 3D lên ảnh 2D vì định dạng Datumaro 3D không lưu ma trận camera. Mục 5 của M43 dùng đúng ma trận nội/ngoại tham (`K`, `R_rel`, `t_rel` sau khi fix `BUG-15`, sai số chỉ **0.033 px**) giúp giảng viên kiểm chứng trực quan độ khớp 3D–2D trên đủ 6 camera và quỹ đạo track trước khi giao bài."*

---

### Màn 3 (`4:15 – 5:45`) — Giao Bài & Chấm Trực Tiếp Với CVAT (**Mục 2**)
- **Thao tác → Sidebar Mục 2 (`2. Giao Bài & CVAT`):**
  1. Chỉ 2 nút chuyển nhanh **`💻 CVAT Local (localhost:8080)` ↔ `☁️ CVAT Online (app.cvat.ai)`** (hỗ trợ cả Username/Password và API Token).
  2. Bấm **Kết nối** (nhập tổ chức và tài khoản / API Token) → danh sách học viên của tổ chức và các bài đã giao hiện ra ngay.
  3. Phần **2. Giao bài cho lớp**: chọn scene, tick học viên (danh sách lấy từ tổ chức CVAT, tự ẩn giảng viên / quản trị viên) → bấm **Giao bài cho học viên đã chọn**: mỗi người 1 task riêng, gán đúng tài khoản, 0 GT. Nút **Tạo Task Đáp Án (Teacher)** tạo task đáp án; nhánh QA chéo (2 người vẽ độc lập) vẫn có ở phía dưới.
  4. Phần **3. Bài đã giao**: trạng thái học viên tự cập nhật mỗi 30 giây (*Đang làm* → *Học viên báo xong*). Tick các bài rồi bấm **Chấm các bài đã chọn →**: Studio nhảy sang **Mục 3, tab `Từ CVAT`** (bấm **Kéo về & chấm** để chấm cả lớp ngay, bảng điểm có link **Báo cáo** và **Soi lỗi**). Quay lại Mục 2 bấm **Chốt bài / Thu hồi quyền / Xóa task** để kết thúc và dọn CVAT. Dữ liệu lưu bền, F5 không mất; khi chưa kết nối CVAT vẫn xem được điểm đã lưu.
- **Câu nói ăn điểm:**
  > *"M43 gọi REST API v2 của CVAT 2.81.0: giao bài theo tổ chức cho từng học viên, tự theo dõi ai đã làm xong, kéo bài về chấm tự động hàng loạt rồi dọn task, tất cả bằng vài cú click và không mất dữ liệu khi tải lại trang."*

---

### Màn 4 (`5:45 – 7:45`) — Chấm Chi Tiết, Visual Diff 6-Cam, Chấm Cả Lớp & Chống Chép Bài (**Mục 3**)
*(Dùng sẵn 3 file trong `data_pack/demo_kit/` vừa tạo ở Bước 1.2!)*

- **Bước 4A — Chấm 1 bài chi tiết + Visual Diff + In Chứng Chỉ:**
  1. Vào **Mục 3 (`🎓 3. Chấm Bài & Xếp Hạng Lớp`)** → Tab con **`1 file .zip`** (Mục 3 còn có tab **`Từ CVAT`** cho bài giao qua Studio).
  2. Chọn file **`data_pack/demo_kit/HocVien_C_CanSua.zip`**, Đáp án Teacher = `scene_01_easy_teacher.zip` → bấm **`🎓 Chấm Bài Thật Ngay`**.
  3. Chỉ cho Thầy bảng điểm trực quan (Điểm tổng, 4 thẻ KPI, thanh Rubric màu, bảng từng lớp, Top 8 hộp vẽ sai nhiều nhất).
  4. **ĐIỂM "WOW":** Bấm trực tiếp vào **dòng đầu tiên của bảng Top hộp sai** (hoặc nút **`🔍 Soi Visual Diff (6-Cam)`**) → web tự nhảy sang Mục 5, vẽ chồng **nét đứt xanh (Đáp án Teacher)** với **khung đỏ đậm (Hộp học viên vẽ sai)** ngay trên BEV và đủ 6 camera!
  5. Quay lại Mục 3, bấm **`🖨️ In Chứng Chỉ PDF`** để cho Thầy thấy mẫu phiếu đánh giá/chứng nhận in ra PDF chuyên nghiệp.

- **Bước 4B — Chấm cả lớp hàng loạt + Chống chép bài + Xuất Excel:**
  1. Chuyển sang tab con **`Nhiều file .zip + Chống chép + Excel`**.
  2. Bấm chọn **cùng lúc cả 3 file** trong `data_pack/demo_kit/`: `HocVien_A_Gioi.zip`, `HocVien_B_ChepBai.zip`, `HocVien_C_CanSua.zip` → bấm **`🚀 Chấm Cả Lớp & Xuất Excel`**.
  3. **ĐIỂM "WOW" THỨ 2:** Hiện ngay **cảnh báo đỏ `🚨 CẢNH BÁO CHỐNG CHÉP BÀI: HocVien_A_Gioi.zip ↔ HocVien_B_ChepBai.zip giống nhau 100%`**, kèm Bảng xếp hạng lớp, Thống kê lỗi hay mắc nhất cả lớp và nút **`⬇ Xuất Bảng Điểm Excel (.csv)`**!

---

### Màn 5 (`7:45 – 9:15`) — Nhánh 2: QA Chéo 2 Người Vẽ & Tạo `Consensus GT` (**Mục 4**)
*(Dùng sẵn 2 file `NguoiA_DocLap.zip` & `NguoiB_DocLap.zip` trong `data_pack/demo_kit/`!)*

- **Thao tác → Sidebar Mục 4 (`🤝 4. QA Chéo & Consensus GT`):**
  1. Chọn **Người A** = `NguoiA_DocLap.zip`, **Người B** = `NguoiB_DocLap.zip`, Scene đối chiếu = `scene_01_easy`.
  2. Bấm **`🤝 Chạy QA Chéo & Tạo Consensus GT`**.
  3. Chỉ 4 thẻ kết quả chi tiết: **Độ đồng thuận (`Agreement F1`)**, **🟢 Hộp tự chốt 3D Box Fusion → `consensus_gt.zip`**, **🟡 Hộp mâu thuẫn cần Reviewer duyệt**, và **🔴 Hộp chỉ 1 người vẽ (sót/thừa)**.
  4. Bấm vào 1 dòng trong bảng mâu thuẫn → nhảy thẳng sang **Visual Diff (A vs B trên 6-Cam)** cho Reviewer nhìn và chốt!
- **Câu nói ăn điểm:**
  > *"Đây là mô hình **Benchmark + Consensus** chuẩn của Labelbox và Scale AI: với dữ liệu LiDAR riêng chưa có đáp án, 2 nhân viên vẽ độc lập, hệ thống tự hợp nhất các hộp đồng thuận cao thành `consensus_gt.zip` để đưa đi train AI (giảm 70–80% công sức duyệt tay) và chỉ đẩy các hộp mâu thuẫn cho chuyên gia soi trên Visual Diff."*

---

### Kết thúc (`9:15 – 10:00`) — Tổng kết Docker, Tài liệu & Mở Q&A
- Nhắc nhanh đã đóng gói **`Dockerfile` + `docker-compose.yml`** chạy 1 lệnh song song CVAT Local (0 đồng bản quyền, không cần GPU), kèm bộ tài liệu `instructions/` (9 ảnh thật) và `qa/` đầy đủ bằng chứng → Cảm ơn Thầy và mời đặt câu hỏi.

---

## 3. Gợi Ý Phân Vai 5 Thành Viên Khi Bảo Vệ

| Thành viên | Phần phụ trách trong 10 phút |
|---|---|
| **TV1 (Quốc Anh — Lead)** | Mở đầu 4 KPI (`0:00–1:15`) + Màn 1 Đa nguồn Adapter & Quản lý bộ đề + Điều phối Q&A kiến trúc/Docker. |
| **TV2 (Duy Anh — Data & Media)** | Màn 2 Đồng bộ LiDAR ↔ 6 Camera, tối ưu JPEG, không ghi đè & `MANIFEST.json` SHA-256. |
| **TV3 (Bình Anh — Core 3D)** | Giải thích fix gốc `BUG-05/06/15`, chiếu 3D lên 6 cam `0.033 px` & thuật toán 3D Box Fusion `Consensus GT`. |
| **TV4 (Tiến Trịnh — QA & Metrics)** | Màn 3–5 Demo CVAT Local, Chấm tự động T32, Visual Diff, Chấm cả lớp/Chống chép bài & QA Chéo. |
| **TV5 (Hoàng Đức — Docs & UX)** | Show bộ `instructions/` (9 ảnh thật, phím `O` Outside), mẫu Phiếu Chứng Chỉ PDF & chốt link bàn giao. |

---

## 4. Bộ 8 Câu Hỏi Phản Biện Khó Của Thầy & Cách Trả Lời Ăn Điểm

1. **Hỏi: *"Sao các xe ô tô xa ở đầu đường (~50–65m) không có hộp 3D?"***
   - **Đáp:** Nhóm đã kiểm tra trực tiếp dữ liệu gốc `nuScenes`: cảm biến LiDAR 32 tia ở cự ly 48–65m chỉ bắn trúng `1–2` điểm (và 0 điểm ở >69m). Học viên nhìn mây điểm 3D không thể ước lượng kích thước xe, nên đề chuẩn lọc `min_lidar_pts ≥ 5` và `≤ 60m` (giảng viên vẫn chỉnh được xuống `1 điểm / 80m` ngay trên Mục 1 nếu muốn).
2. **Hỏi: *"Trong CVAT gốc không chiếu được hộp 3D lên ảnh 2D à?"***
   - **Đáp:** Đúng ạ, chuẩn `Datumaro 3D 1.0` của CVAT không lưu ma trận hiệu chuẩn camera (`K`, `R|t`), nên ảnh `related_images` trong CVAT chỉ là ảnh tham chiếu 2D. Nhóm đã giải quyết bằng **Mục 5 trên M43 Studio (`0.033 px`)** và làm thêm **Chrome/Edge Extension (`tools/cvat_3d_overlay_ext/`)** để chiếu trực tiếp lên ảnh 2D ngay trong CVAT.
3. **Hỏi: *"Hạ tầng M43 làm sao so được với Scale AI hay Labelbox?"***
   - **Đáp:** M43 không cạnh tranh quy mô toàn cầu, mà tối ưu cho **Trường đại học, Phòng Lab và SME (5–50 người)** với chi phí **0 đồng bản quyền** và **không cần GPU** (build 12.7s, chấm <0.3s trên CPU, 1 máy chủ 16–32 GB RAM chạy Docker `CVAT + M43 Studio` gánh mượt cả lớp 30–50 sinh viên). Khi mở rộng lớn hơn, lộ trình là tách Storage sang MinIO/S3, Queue sang Redis/Celery và DB sang PostgreSQL.
4. **Hỏi: *"Nếu dữ liệu có sẵn GT như nuScenes thì lấy bài học viên đi train AI làm gì?"***
   - **Đáp:** Với `nuScenes` (có GT), nhóm chỉ dùng cho **Nhánh 1 (Đào tạo & Thi sát hạch/Cấp chứng chỉ)**. Việc tạo GT để train AI nằm ở **Nhánh 2 (QA Chéo & Consensus GT)** dành riêng cho **dữ liệu LiDAR tự quay chưa có nhãn** (đưa vào qua Adapter `Custom Raw PCD`).
5. **Hỏi: *"Sinh viên copy file `default.json` của nhau nộp thì sao?"***
   - **Đáp:** Ở **Mục 3 — Chấm cả lớp**, hệ thống tự động so chéo 3D IoU giữa từng cặp bài nộp; nếu 2 bài trùng khớp tọa độ 3D `> 99.5%`, hệ thống bật cảnh báo đỏ **nghi vấn sao chép bài** ngay lập tức. Ngoài ra giảng viên có thể chia nhiều mã đề khác nhau từ 10 scenes.
6. **Hỏi: *"Sai số 0.51% sau khi đi qua CVAT từ đâu ra?"***
   - **Đáp:** Nhóm phát hiện lỗi hệ thống (`BUG-07`): CVAT tự làm tròn tọa độ 3D về 2 chữ số thập phân khi import/export. Trước khi qua CVAT, sai số JSON của nhóm là **0.00%**; sau khi qua CVAT chỉ **0.51%** (vượt xa ngưỡng KPI `< 1%`).
7. **Hỏi: *"Mất mạng lúc demo hoặc CVAT Docker gặp trục trặc thì xử lý thế nào?"***
   - **Đáp:** M43 Studio v2 chạy **100% offline cục bộ** (Mục 1, 3, 4, 5 không cần mạng và không phụ thuộc CVAT); riêng Mục 2 vẫn có sẵn file mẫu trong `data_pack/demo_kit/` để demo đầy đủ Chấm bài, Visual Diff, Chống chép bài, QA Chéo, cùng video thuyết minh dự phòng `docs/M43_Demo_Walkthrough.mp4`.
8. **Hỏi: *"Tại sao tạo thêm nhánh `backup/pre-upgrade-v1` trên Git?"***
   - **Đáp:** Theo quy trình quản trị rủi ro release: trước khi nâng cấp lớn lên v2, nhóm chốt nhánh backup bản v1 đã qua kiểm thử để luôn đảm bảo khả năng rollback trong 1 lệnh nếu cần.
