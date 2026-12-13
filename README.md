# BoxCoach3D (M43) — nuScenes-mini → 3D Annotation Teaching Pack (CVAT Datumaro 3D)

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

## 6. Giấy phép & nguồn dữ liệu

- **Dữ liệu gốc:** [nuScenes](https://www.nuscenes.org/) (bản `v1.0-mini`) do **Motional AD Inc.** công bố, theo giấy phép **CC BY-NC-SA 4.0** kèm *Dataset Terms* (xem file `LICENSE` nằm trong thư mục dữ liệu `data/nuScenes-mini/`). Dữ liệu **chỉ được dùng phi thương mại**.
- **Gói dẫn xuất:** các file `*_student.zip`, `*_teacher.zip` (point cloud `.pcd`, ảnh camera, annotation GT) được tạo từ nuScenes nên chịu cùng điều khoản: dùng cho giảng dạy / nghiên cứu phi thương mại, phải ghi công nguồn, và chia sẻ lại theo cùng giấy phép (ShareAlike). Khi chia sẻ link Drive công khai, kèm theo lời ghi công này.
- **Ghi công:** H. Caesar et al., *nuScenes: A multimodal dataset for autonomous driving*, CVPR 2020.
- **Không ngụ ý được bảo trợ:** theo Dataset Terms, không được trình bày rằng Motional tham gia, tài trợ hay chứng thực dự án này.
- **Dữ liệu cá nhân:** nếu cần gỡ thông tin cá nhân trong dữ liệu nuScenes, dùng biểu mẫu *Takedown Request* của nuScenes (xem `LICENSE`).

## 7. Giới hạn đã biết

| Chủ đề | Giới hạn | Tham chiếu |
| :--- | :--- | :--- |
| Phạm vi dữ liệu | Gói chính thức chỉ có 2 scene (`scene-0061`, `scene-0103`) trong 10 scene của nuScenes-mini. Đã kiểm tra thêm 4 scene khác (kể cả ban đêm) qua CVAT thật, kết quả cùng mức. Thêm scene qua `converter/config.yaml`. | [qa/extra_scenes_check](qa/extra_scenes_check/README.md) |
| Phân bố class | Mỗi scene không có đủ 6 class: `scene_02_hard` không có `bus`; trong 4 scene thử thêm có scene không có người đi bộ, hoặc không có truck / xe đạp. Chọn scene làm đề theo class cần luyện. | `BUG-08`, bảng ở báo cáo trên |
| Sai số số điểm sau CVAT | Trung bình `0.50%` (< 1%), nhưng box ít điểm LiDAR (dưới khoảng 20 điểm) có thể lệch 30–36% (ví dụ 14 → 9 điểm). Vì vậy không chấm học viên theo số điểm tuyệt đối với box nhỏ (dung sai ±2 điểm). | `T18`, `teacher_guide.md` §5 |
| CVAT làm tròn | CVAT làm tròn 0.01 ngay khi import nên GT hiển thị lệch nhẹ: tâm ≤ 0.85 cm, kích thước ≤ 0.5 cm, góc ≤ 0.48°. | `BUG-07` |
| Track bị ngắt | Mỗi scene có track tạm ẩn (vật thể dưới 5 điểm LiDAR hoặc xa quá 60 m); CVAT biểu diễn bằng `outside`. Đây là hành vi đúng với GT. | `BUG-13` |
| Thuộc tính `occluded` | Trong GT nuScenes chuyển đổi mọi box đều `occluded = false`, nên không chấm thuộc tính này. | `teacher_guide.md` §3 |
| Bộ chấm bài | 3D IoU bỏ qua pitch/roll (học viên vẽ trên CVAT có `rx = ry = 0`). Ghép box theo cách tham lam (khớp Hungarian trên bài mô phỏng). Chỉ số tracking CLEAR-MOT không phạt việc gộp 2 vật vào 1 track nếu ID không đổi. | `qa/t32_grade_student/README.md` §4 |
| Camera | Mặc định chỉ `CAM_FRONT` (1-cam, ~20 MB mỗi scene); 6 camera là chế độ mở rộng `--multi-cam` (~48 MB mỗi scene). | `T29/T30` |
| Thử nghiệm với học viên | Chưa chạy pilot với nhóm học viên thật: mới có TV5 đóng vai học viên (`TC-13`), bài mô phỏng và 1 export thật từ CVAT cho bộ chấm. | `instructions/ux_test_checklist.md` |
| Môi trường đã kiểm thử | CVAT `2.81.0` chạy local; Studio kết nối CVAT Online (`app.cvat.ai`) mới thử với tài khoản và tổ chức thử. Gói miễn phí của CVAT Online giới hạn số task (đã gặp mức 3 task trong tổ chức thử), nên Studio có nút **Xóa task** để giải phóng sau khi chấm. | `tools/m43_studio.py` |
| M43 Studio | Không có đăng nhập riêng (danh tính = tài khoản CVAT đã kết nối; bài và điểm tách theo tài khoản đó, nhưng đây chỉ là lọc hiển thị, chưa phải phân quyền, và dữ liệu lưu bằng file JSON nên nhiều giảng viên dùng đồng thời cần đăng nhập + database khi deploy); chạy cục bộ (`127.0.0.1`), chưa thiết kế để công khai ra internet. Mặc định chỉ nhận header `Host` loopback và request cùng nguồn, `/files/` chỉ phục vụ `data_pack/` và ảnh hướng dẫn; `docker-compose` chỉ mở cổng trên máy chủ (`127.0.0.1`). Mở cho máy khác cần `--allowed-host` / `M43_ALLOWED_HOSTS`. Mật khẩu / token CVAT chỉ giữ trong tab trình duyệt (`sessionStorage`), không ghi ra đĩa, không có trong log; vẫn thấy được trong F12 của chính tab đó (Application → Session Storage, Network → Payload). | `qa/studio_tests/test_studio_security.py` |

Chi tiết README bài nộp & lệnh tái lập đầy đủ xem tại [submission/README.md](submission/README.md) và hướng dẫn demo tại [docs/HUONG_DAN_DEMO_M43_V2.md](docs/HUONG_DAN_DEMO_M43_V2.md).
