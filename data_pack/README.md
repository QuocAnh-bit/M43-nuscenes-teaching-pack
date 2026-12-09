# M43 — Official Teaching Pack (`data_pack/`)

Thư mục này chứa 2 gói đầu ra chính thức được sinh tự động từ pipeline [converter/build_pack.py](../converter/build_pack.py):

- `student/`: Gói bài tập cho **học viên** (CVAT 3D Upload) — **chỉ gồm** LiDAR `.pcd` và ảnh camera liên kết (`related_images/`), **tuyệt đối không chứa** `annotations/default.json` (đã kiểm chứng chống rò rỉ GT — `TC-12`).
- `teacher/`: Gói đáp án cho **giảng viên / QA** (CVAT Datumaro 3D 1.0) — gồm đầy đủ `annotations/default.json`, `point_clouds/default/*.pcd`, `related_images/default/*/*.jpg` và báo cáo định lượng `verify_report.json`.

> **Link tải bản đóng gói chính thức (`T19` — đã kiểm chứng `TC-12` 0 GT leak & `verify_gt.py` 0.00% sai số):**
> - **Google Drive (toàn bộ 4 gói ZIP + `MANIFEST.json` + `build_summary.json`):** [M43-T19-Official-Teaching-Pack](https://drive.google.com/drive/folders/1zRj46c2Pl5nwcj8AVaQFxH-mZNLtD7vB)
> - Các file `.zip` (~20 MB/file) được loại khỏi Git qua `.gitignore` để giữ repo nhẹ; có thể tái tạo 100% chỉ bằng 1 lệnh bên dưới hoặc tải trực tiếp từ Drive.

> **Giấy phép:** các gói được tạo từ nuScenes (Motional AD Inc., CC BY-NC-SA 4.0). Chỉ dùng phi thương mại, phải ghi công nguồn và chia sẻ theo cùng giấy phép. Chi tiết ở mục *Giấy phép & nguồn dữ liệu* của [README gốc](../README.md).

## 0. Danh mục 4 gói chính thức (`T19` — `MANIFEST.json`)

| Gói dữ liệu | Vai trò | Số frame / ảnh | Dung lượng | Kiểm tra GT | SHA256 (8 ký tự đầu) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `student/scene_01_easy_student.zip` | Học viên | 39 `.pcd` / 39 ảnh | `20.28 MB` | **0 lộ GT (`TC-12`)** | `2e2ff6a8` |
| `teacher/scene_01_easy_teacher.zip` | Giảng viên | 39 `.pcd` / 39 ảnh + GT | `20.30 MB` | **687 box, 72 track, 0.0% err** | `82af6479` |
| `student/scene_02_hard_student.zip` | Học viên | 40 `.pcd` / 40 ảnh | `19.85 MB` | **0 lộ GT (`TC-12`)** | `f88f5e98` |
| `teacher/scene_02_hard_teacher.zip` | Giảng viên | 40 `.pcd` / 40 ảnh + GT | `19.88 MB` | **956 box, 98 track, 0.0% err** | `23737d61` |

## 1. Cách tạo gói & tự động kiểm chứng (1 lệnh)

Đặt dữ liệu `nuScenes-mini` tại `./data/nuScenes-mini`, sau đó chạy:

```bash
python converter/build_pack.py
```

Pipeline sẽ tự động:
1. Convert `LIDAR_TOP` `.pcd.bin` (5 kênh) → `.pcd` nhị phân (4 kênh) & nén đồng bộ ảnh camera (`converter/lidar_media.py`).
2. Chuyển đổi GT 3D sang hệ `LIDAR_TOP` với đủ 3 góc Euler `[rx, ry, rz]`, lọc `min_lidar_pts >= 5`, ánh xạ `track_id` (`converter/convert_annotations.py`).
3. Đóng gói 4 file ZIP chính thức:
   - `data_pack/student/scene_01_easy_student.zip`
   - `data_pack/student/scene_02_hard_student.zip`
   - `data_pack/teacher/scene_01_easy_teacher.zip`
   - `data_pack/teacher/scene_02_hard_teacher.zip`
4. Tự động chạy `converter/verify_gt.py` xác nhận sai số GT fidelity `< 1%` và xuất `data_pack/build_summary.json`.

## 2. Kiểm tra gói trước khi bàn giao (`T19` / `TC-12`)

Chạy lệnh sau để kiểm tra đủ 4 file ZIP, xác nhận **0 rò rỉ GT** trong `student/`, khớp 1-1 frame LiDAR ↔ ảnh và xuất bảng checksum `data_pack/MANIFEST.json`:

```bash
python converter/build_pack.py --audit-packs
```

## 3. Kết quả kiểm chứng Pilot đã đạt (`T18` — CVAT 2.81.0)

| Scene | Khung hình | Số box GT | Số track | Import CVAT | Sai số điểm (JSON / sau CVAT) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `scene_01_easy` (`scene-0061`) | 39 | 687 | 72 | 100% | `0.00%` / `0.38%` (`< 1%`) |
| `scene_02_hard` (`scene-0103`) | 40 | 956 | 98 | 100% | `0.00%` / `0.60%` (`< 1%`) |
| **Tổng cộng** | **79** | **1.643** | **170** | **100%** | **`0.00%` / `0.51%` (PASS)** |
