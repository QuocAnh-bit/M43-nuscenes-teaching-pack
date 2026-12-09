# M43 — nuScenes-mini → 3D Annotation Teaching Pack (CVAT Datumaro 3D)

Bộ công cụ & gói dữ liệu giảng dạy gán nhãn **3D Cuboid trên dữ liệu LiDAR + Camera (`nuScenes-mini`)**, đóng gói sẵn hai phiên bản tách biệt **Student** (không lộ đáp án) và **Teacher** (đủ Ground Truth 3D + `track_id` chuẩn **CVAT Datumaro 3D 1.0**).

## 1. Tải nhanh gói chính thức (`T19` — Đã kiểm chứng Pilot CVAT 2.81.0)

- **Google Drive công khai (4 gói ZIP + `MANIFEST.json` SHA-256 + `build_summary.json`):** [M43-T19-Official-Teaching-Pack](https://drive.google.com/drive/folders/1zRj46c2Pl5nwcj8AVaQFxH-mZNLtD7vB)
- **Tài liệu hướng dẫn sử dụng:**
  - Tổng quan gói & quy trình: [instructions/README.md](instructions/README.md)
  - Hướng dẫn học viên (vẽ 3D cuboid & giữ `track_id`): [instructions/student_guide.md](instructions/student_guide.md)
  - Hướng dẫn giảng viên (import đáp án & chấm bài): [instructions/teacher_guide.md](instructions/teacher_guide.md)
  - Quy cách bàn giao gói dữ liệu: [data_pack/README.md](data_pack/README.md)
  - Slide demo báo cáo Baseline → Pilot (`T27`): [docs/M43_Demo_Slides.html](docs/M43_Demo_Slides.html) *(mở trực tiếp bằng trình duyệt)*
  - Tool Demo tương tác trực tiếp (3D/BEV Radar + Pipeline động + Chấm bài tự động): [docs/M43_Interactive_Demo.html](docs/M43_Interactive_Demo.html) *(mở trực tiếp bằng trình duyệt, không cần server)*
  - **M43 Studio (Web App chạy thật toàn bộ pipeline, chấm bài upload ZIP & soi BEV+Camera):** chạy `python tools/m43_studio.py` → mở `http://127.0.0.1:8765`

## 2. Chạy lại toàn bộ pipeline bằng 1 lệnh duy nhất (`TC-14`)

```bash
# 1. Cài đặt thư viện
pip install -r requirements.txt

# 2. Đặt bộ nuScenes-mini (v1.0-mini) vào ./data/nuScenes-mini

# 3. Chạy 1 lệnh duy nhất: convert LiDAR/CAM_FRONT + chuyển đổi GT 3D + đóng gói 4 ZIP + verify GT fidelity
python converter/build_pack.py

# 4. (Tùy chọn) Kiểm tra chống rò rỉ GT (TC-12) & xuất SHA-256 data_pack/MANIFEST.json
python converter/build_pack.py --audit-packs
```

Các cờ hữu ích khác:
- `python converter/build_pack.py --check-config --test-packaging` — kiểm tra `config.yaml` (`TC-01`) và self-test chống rò rỉ GT (`TC-12`) không cần tải `nuScenes-mini`.
- `python converter/build_pack.py --no-verify` — chỉ đóng gói ZIP, bỏ qua bước `verify_gt.py`.

## 3. Kết quả kiểm chứng Pilot (`T18` — Baseline → Pilot)

| KPI | Mục tiêu | Baseline (`T11`) | **Pilot (`T18` / `T19`)** | Đánh giá |
| :--- | :---: | :---: | :---: | :---: |
| Import `student/` (CVAT 2.81.0) | 100% frame + ảnh, 0 lộ GT | 100% | **100%** (79/79 frame + ảnh `CAM_FRONT`, 0 lộ GT) | Đạt |
| Import `teacher/` (Datumaro 3D 1.0) | 100%, 0 lỗi schema | 100%, 0 track | **100%** (1.643/1.643 box, đủ 3 góc `rx/ry/rz`) | Đạt |
| GT Fidelity (sai số điểm LiDAR) | `< 1%` | 2.59% (FAIL) | **`0.00%`** (JSON) / **`0.51%`** (sau CVAT) | **Đạt** |
| Duy trì `track_id` | 100% giữ ID xuyên frame | 0 track (FAIL) | **72 + 98 tracks** (0 gộp/tách instance) | **Đạt** |

Chi tiết báo cáo QA: [qa/t18_pilot/README.md](qa/t18_pilot/README.md) · [qa/t23_docs_review/README.md](qa/t23_docs_review/README.md) · kiểm tra thêm 4 scene khác bộ T19 (0.0% sai số JSON, 0.50% sau CVAT thật, 0 lộ GT): [qa/extra_scenes_check/README.md](qa/extra_scenes_check/README.md).

## 4. Cấu trúc Repository

```text
M43-nuscenes-teaching-pack/
├── converter/
│   ├── config.yaml              # Cấu hình 2 scenes, 6 class chuẩn, lọc >= 5 điểm LiDAR (TV1)
│   ├── build_pack.py            # Pipeline 1 lệnh + đóng gói tách student/teacher + audit (TV1)
│   ├── lidar_media.py           # Convert .pcd.bin (5ch) -> .pcd (4ch) & nén đồng bộ CAM_FRONT (TV2)
│   ├── convert_annotations.py   # Global -> Ego -> LiDAR, Euler [rx,ry,rz], track_id (TV3)
│   ├── verify_gt.py             # Đo sai số định lượng GT fidelity < 1% (TV4)
│   ├── preview_qa.py            # [Mở rộng T31] Chiếu 3D box lên CAM_FRONT + BEV xuất PNG/GIF/MP4 (TV3)
│   └── grade_student.py         # [Mở rộng T32] Chấm bài học viên tự động 3D/BEV IoU, Yaw, IDSW (TV4)
├── instructions/                # Trọn bộ tài liệu học viên, giảng viên, label.json & 9 ảnh CVAT (TV5)
├── data_pack/                   # Nơi xuất 4 ZIP chính thức, build_summary.json & MANIFEST.json
├── samples/                     # Mẫu JSON Datumaro 3D chuẩn trích từ CVAT 2.81.0 (TV4)
├── qa/                          # Báo cáo & bằng chứng QA Baseline (T11), Pilot (T18), Docs (T23)
├── submission/README.md         # README bài nộp chuẩn (lệnh chạy lại, phiên bản & bảng đóng góp)
├── tools/                       # M43 Studio v2, CVAT Client (Local/Online), Extension 3D->2D
├── Dockerfile                   # Đóng gói triển khai M43 Studio v2 bằng Docker
└── requirements.txt             # Danh sách thư viện chuẩn để tái lập môi trường sạch
```

## 5. Phiên bản & Đóng góp thành viên (`CVAT 2.81.0 · Datumaro 3D 1.0 · M43 Studio v2`)

| Thành viên | Vai trò | Đóng góp |
|---|---|---|
| **TV1 — Dương Quốc Anh** | Lead & Tích hợp | Pipeline 1 lệnh (`build_pack.py`, `config.yaml`), đóng gói `T19` SHA-256, `M43 Studio v2` (Adapters, CVAT Local/Online, Chấm cả lớp & Chống chép bài, QA chéo Consensus GT, Visual Diff 6-Cam, Docker), quản lý Git & tài liệu demo. |
| **TV2 — Trương Duy Anh** | Dữ liệu & Media | Chuyển đổi LiDAR `.pcd.bin` → `.pcd`, đồng bộ thời gian LiDAR ↔ Camera (1-cam & 6-cam), tối ưu nén JPEG `quality=80` (`lidar_media.py`, `T16`). |
| **TV3 — Nguyễn Bình Anh** | Lõi 3D & Converter | Chuyển đổi tọa độ `Global → Ego → LiDAR` (`convert_annotations.py`), fix `BUG-05` (`72 + 98` tracks), fix `BUG-06` (Euler `Rx·Ry·Rz`), chiếu 3D lên camera + BEV `preview_qa.py` (`T31`, `0.033 px`). |
| **TV4 — Hà Tiến Trịnh** | QA & Metrics | Kiểm định định lượng `verify_gt.py` (`0.00%` / `0.51%`), Baseline (`T11`) & Pilot QA (`T18`, 14/14 TC PASS), phát hiện `BUG-07`, công cụ chấm bài tự động `grade_student.py` (`T32`, 27/27 test PASS, gồm 2 test trên file export thật từ CVAT 2.81.0). |
| **TV5 — Lê Hoàng Đức** | Tài liệu & UX | Trọn bộ `instructions/` (`student_guide.md`, `teacher_guide.md`, `label.json`, 9 ảnh CVAT `2.81.0` thực tế) & quy cách bàn giao `data_pack/README.md`. |

Chi tiết README bài nộp & lệnh tái lập đầy đủ xem tại [submission/README.md](submission/README.md) và hướng dẫn demo tại [docs/HUONG_DAN_DEMO_M43_V2.md](docs/HUONG_DAN_DEMO_M43_V2.md).
