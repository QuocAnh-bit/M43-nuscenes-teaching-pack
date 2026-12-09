# M43 — nuScenes-mini 3D Teaching Pack

Bộ tài liệu dạy gán nhãn **3D cuboid** trên CVAT, dùng dữ liệu nuScenes-mini (LiDAR + ảnh CAM_FRONT).

## 1. Gói này gồm gì

| Thành phần | Mô tả |
|---|---|
| `<scene_id>_student.zip` (thư mục `data_pack/student/`) | Gói cho học viên: chỉ có point cloud + ảnh CAM_FRONT, **không có đáp án** |
| `<scene_id>_teacher.zip` (thư mục `data_pack/teacher/`) | Gói cho giảng viên: có `annotations/default.json` (đáp án GT, định dạng Datumaro 3D 1.0) |
| `instructions/` | Thư mục này: README, `student_guide.md`, `teacher_guide.md`, `ux_test_checklist.md` |

Dữ liệu gồm 2 scene, tổng 79 keyframe:

| Scene | Mức độ | Số frame | Ghi chú |
|---|---|---|---|
| `scene-0061` | Easy | 39 | Ban ngày, đường thẳng |
| `scene-0103` | Hard | 40 | Giao lộ đông, người đi bộ/xe máy, che khuất (98 đối tượng), không có bus |

Box có `num_lidar_pts < 5` đã được lọc khỏi đáp án. Nhãn dùng 6 class chuẩn, theo thứ tự trong `converter/config.yaml`: `car`, `truck`, `bus`, `pedestrian`, `motorcycle`, `bicycle`.

## 2. Bắt đầu nhanh

- **Học viên:** đọc [`student_guide.md`](student_guide.md).
- **Giảng viên:** đọc [`teacher_guide.md`](teacher_guide.md).
- **Người kiểm thử UX (TV5):** dùng [`ux_test_checklist.md`](ux_test_checklist.md).

## 3. Cấu trúc file ZIP

Student (`*_student.zip`, upload lên CVAT):

```
pointcloud/frame_000000.pcd
related_images/frame_000000_pcd/CAM_FRONT.jpg
...
```

Teacher (`*_teacher.zip`, Datumaro 3D 1.0):

```
annotations/default.json
point_clouds/default/frame_000000.pcd
related_images/default/frame_000000/image_0.jpg
...
```

Mỗi gói student của một scene có số file = 2 × số frame (ví dụ scene-0061: 39 `.pcd` + 39 `.jpg` = 78 file). Tên frame theo mẫu `frame_000000`.

## 4. Tải dữ liệu

Gói chính thức (`T19`, build ngày 05/12/2026) nằm trên Google Drive công khai: [M43-T19-Official-Teaching-Pack](https://drive.google.com/drive/folders/1zRj46c2Pl5nwcj8AVaQFxH-mZNLtD7vB) (dữ liệu nặng không đẩy trực tiếp lên GitHub).

| Gói | Số frame (pcd + ảnh) | Dung lượng | SHA-256 |
|---|---|---|---|
| `scene_01_easy_student.zip` | 39 + 39 | 20.28 MB | `2e2ff6a8fccd8df6fa633c3ddcd8eaa8e161952fcf4a3a03fefdd60d9a72f555` |
| `scene_01_easy_teacher.zip` | 39 + 39 | 20.30 MB | `82af6479ae2bf4e2fd433b74bab7ac45e8cd1787cb7516d5e6e4e19905b1bd3a` |
| `scene_02_hard_student.zip` | 40 + 40 | 19.85 MB | `f88f5e985d07231195d47ec135e7e475bb37b2e56bcfa13c8b7a24c482f9bf34` |
| `scene_02_hard_teacher.zip` | 40 + 40 | 19.88 MB | `23737d61ed56232b2a0834137d3c612cf6e63a9b789c7b3371a94f2a542fbcfe` |

Số liệu lấy từ `MANIFEST.json`. Gói student đã qua kiểm tra không lộ đáp án (`gt_leak_checked: true`). Kiểm tra tải đủ và không lỗi file bằng PowerShell: `Get-FileHash <tên file> -Algorithm SHA256`.

## 5. Dành cho người dựng lại gói (tùy chọn)

```bash
pip install -r requirements.txt
```

Thư viện cần thiết (theo `requirements.txt`): `nuscenes-devkit==1.2.0`, `numpy==1.26.4`, `pyyaml==6.0.2`, `pyquaternion==0.9.9`, `Pillow==11.3.0`, `tqdm==4.70.1` (phiên bản ghim, đã kiểm chứng với Python 3.12; build lại cho ra dữ liệu giống từng byte gói T19) (và `open3d>=0.18.0` tùy chọn cho kiểm tra TC-03).

Trước khi chạy, đặt dữ liệu nuScenes-mini gốc (phiên bản `v1.0-mini`) vào `./data/nuScenes-mini` (theo `paths.nuscenes_dataroot` trong `converter/config.yaml`). Dữ liệu này không có trong repo.

Chạy dựng gói (đầu ra nằm trong `./data_pack/`). Mặc định, sau khi dựng xong sẽ tự chạy `converter/verify_gt.py` để kiểm độ chính xác GT:

```bash
python converter/build_pack.py
```

Các cờ của `build_pack.py`:

| Lệnh | Tác dụng |
|---|---|
| `python converter/build_pack.py --config <đường dẫn>` | Dùng file config khác (mặc định `converter/config.yaml`) |
| `python converter/build_pack.py --check-config` | Chỉ kiểm tra `config.yaml` (TC-01) |
| `python converter/build_pack.py --test-packaging` | Tự kiểm tra gói student không lộ đáp án (TC-12) |
| `python converter/build_pack.py --audit-packs` | Kiểm tra các gói ZIP student/teacher đã dựng (TC-12) và xuất `data_pack/MANIFEST.json` (T19) |
| `python converter/build_pack.py --verify` | Chạy `verify_gt.py` sau khi dựng (hiện đã bật mặc định) |
| `python converter/build_pack.py --no-verify` | Bỏ qua bước tự động chạy `verify_gt.py` |

Cần có dữ liệu nuScenes-mini gốc ở đường dẫn nêu trên để chạy đầy đủ.

## 6. Nhóm thực hiện

| Mã | Vai trò |
|---|---|
| TV1 | Lead & tích hợp |
| TV2 | Dữ liệu & media |
| TV3 | Lõi 3D & converter |
| TV4 | QA & metrics |
| TV5 | Tài liệu & UX |
