# M43 — README Bài Nộp (`submission/README.md`)

## 1. Phiên bản công cụ & chuẩn tài liệu

- **CVAT:** `CVAT 2.81.0` (Docker Local `http://localhost:8080`, tương thích API v2 trên `https://app.cvat.ai`)
- **Định dạng dữ liệu 3D:** `Datumaro 3D 1.0`
- **Toolkit dự án:** `M43 Teaching Pack & M43 Studio v2.0` (`converter/` + `tools/m43_studio.py` + `Docker`)
- **Bộ dữ liệu chuẩn:** `nuScenes v1.0-mini` (`nuscenes-devkit 1.2.0`, Python 3.12; build lại cho ra annotation, `.pcd` và ảnh giống từng byte gói T19), hỗ trợ mở rộng Adapter `KITTI 3D` & `Custom Raw LiDAR (.pcd/.bin)`
- **Guideline giảng dạy:** `M43 Instructions v1.2` (`instructions/student_guide.md`, `instructions/teacher_guide.md`, `instructions/data/label.json`, 9 ảnh minh họa thật từ CVAT `2.81.0`)

---

## 2. Các lệnh chạy lại toàn bộ kết quả

```bash
# 1. Cài đặt môi trường
pip install -r requirements.txt

# 2. Kiểm tra cấu hình (TC-01) & self-test chống rò rỉ GT (TC-12) không cần dữ liệu gốc
python converter/build_pack.py --check-config --test-packaging

# 3. Chạy lại toàn bộ pipeline 1 lệnh sạch (TC-14): LiDAR + Camera + GT 3D + 4 ZIP + Verify GT < 1%
python converter/build_pack.py --config converter/config.yaml

# 4. (Tùy chọn) Đóng gói bản 6 camera 360° không ghi đè gói T19
python converter/build_pack.py --config converter/config.yaml --multi-cam

# 5. Kiểm toán chống rò rỉ GT & xuất SHA-256 data_pack/MANIFEST.json (T19)
python converter/build_pack.py --audit-packs

# 6. Chấm bài học viên tự động (T32) & chạy bộ 27/27 test kiểm chứng (thêm `--cvat-export <file export thật>` để chạy đủ 27; không có file này thì chạy 25 test)
python qa/t32_grade_student/test_grade_student.py --packs data_pack/teacher
python tools/prep_demo_data.py
python converter/grade_student.py \
  --student data_pack/demo_kit/HocVien_A_Gioi.zip \
  --teacher data_pack/teacher/scene_01_easy_teacher.zip \
  --out-dir data_pack/grading_runs/check_submission

# 7. Khởi chạy Web App M43 Studio v2 (Local hoặc Docker)
python tools/m43_studio.py
# hoặc: docker compose up -d
```

---

## 3. Phân công & Đóng góp của các thành viên

| Thành viên | Vai trò | Đóng góp |
|---|---|---|
| **TV1 — Dương Quốc Anh** | Lead & Tích hợp | Thiết kế kiến trúc pipeline 1 lệnh (`converter/build_pack.py`, `config.yaml`), đóng gói chống rò rỉ GT & `MANIFEST.json` SHA-256 (`T19`), tích hợp `M43 Studio v2` (Multi-Dataset Adapters, CVAT Local/Online API, Batch Class Grading & Plagiarism, Cross-QA Consensus GT, Visual Diff 6-Cam, Docker), quản lý Git `main` (0 conflict) & slide/tài liệu demo. |
| **TV2 — Trương Duy Anh** | Dữ liệu & Media | Chuyển đổi mây điểm LiDAR `.pcd.bin` (5 kênh) → `.pcd` (4 kênh chuẩn CVAT), đồng bộ thời gian LiDAR ↔ Camera (1-cam & 6-cam), tối ưu nén JPEG `quality=80` và kiểm định media (`converter/lidar_media.py`, `T16`). |
| **TV3 — Nguyễn Bình Anh** | Lõi 3D & Converter | Xây dựng bộ chuyển đổi hệ tọa độ `Global → Ego → LiDAR` (`converter/convert_annotations.py`), sửa gốc `BUG-05` (`attributes.track_id` khôi phục `72 + 98` tracks), sửa `BUG-06` (đủ 3 góc Euler `Rx·Ry·Rz`), phát triển module chiếu 3D lên camera + BEV `converter/preview_qa.py` (`T31`, fix `BUG-15`, sai số `0.033 px`). |
| **TV4 — Hà Tiến Trịnh** | QA & Metrics | Xây dựng bộ kiểm định định lượng GT Fidelity `converter/verify_gt.py` (`0.00%` JSON / `0.51%` sau CVAT), thực hiện Baseline QA (`T11`) & Pilot QA trên CVAT `2.81.0` (`T18`, 14/14 TC PASS), phát hiện `BUG-07` (làm tròn 2 chữ số thập phân của CVAT), phát triển công cụ chấm bài tự động `converter/grade_student.py` (`T32`, 27/27 test PASS, gồm 2 test trên file export thật từ CVAT 2.81.0) & review tài liệu (`T23`). |
| **TV5 — Lê Hoàng Đức** | Tài liệu & UX | Biên soạn trọn bộ tài liệu giảng dạy (`instructions/README.md`, `student_guide.md`, `teacher_guide.md`, `label.json` 6 lớp chuẩn), chụp & chú thích 9 ảnh thao tác thực tế trên CVAT `2.81.0` (bao gồm hướng dẫn phím `O` Outside giữ track) và hoàn thiện quy cách bàn giao `data_pack/README.md`. |

---

## 4. Liên kết bàn giao & Kiểm chứng nhanh

- **GitHub Repository (`main`):** https://github.com/QuocAnh-bit/M43-nuscenes-teaching-pack (nhánh dự phòng v1: `backup/pre-upgrade-v1`)
- **Drive 4 gói ZIP chính thức (`T19`, SHA-256):** https://drive.google.com/drive/folders/1zRj46c2Pl5nwcj8AVaQFxH-mZNLtD7vB
- **Drive Preview QA 3D+BEV (`T31`):** https://drive.google.com/drive/folders/17v-uVvYmPl95Ki-v2d0ZTuqvPKpUy878
- **Hướng dẫn Demo M43 Studio v2:** [docs/HUONG_DAN_DEMO_M43_V2.md](../docs/HUONG_DAN_DEMO_M43_V2.md)
