# Kiểm tra bộ scene thứ hai (khác bộ T19) — TV4

- Ngày kiểm tra: 10/12/2026
- Mục đích: gói chính thức chỉ dùng 2 scene (scene-0061, scene-0103). Kiểm tra converter, kiểm định GT và bộ chấm bài trên **4 scene khác hẳn** để chắc kết quả không chỉ đúng với 2 scene đã tinh chỉnh.
- Công cụ: `nuscenes-devkit` 1.2.0, Python 3.12.10. Dữ liệu: nuScenes `v1.0-mini` gốc.
- Gồm 2 phần: (A) kiểm tra phía converter và bộ chấm; (B) round-trip qua **CVAT local 2.81.0 thật**: import → export ngược → đo trên chính file export (mục 3).

## 1. Scene được chọn

| Scene (id thử) | nuScenes | Đặc điểm | Frame | Box GT | Track | Class (car / truck / bus / ped / moto / bike) |
|---|---|---|---:|---:|---:|---|
| `scene_03_day_bus` | scene-0757 | Giao lộ đông, xe buýt, xe đạp | 40 | 317 | 23 | 167 / 98 / 23 / 19 / 0 / 10 |
| `scene_04_day_truck_bike` | scene-0553 | Chờ ở giao lộ, xe tải lớn, xe đạp, người qua đường | 40 | 601 | 24 | 207 / 93 / 45 / 246 / 0 / 10 |
| `scene_05_night_construction` | scene-1077 | Ban đêm, xe công trình, tốc độ cao | 40 | 328 | 53 | 302 / 7 / 15 / 0 / 4 / 0 |
| `scene_06_night_pmd` | scene-1100 | Ban đêm, người đi bộ, scooter, PMD | 40 | 576 | 29 | 215 / 0 / 40 / 275 / 46 / 0 |
| **Tổng** | | | **160** | **1.822** | **129** | |

Hai scene ban đêm là điều kiện mà bộ T19 (cả hai scene ban ngày) chưa có.

## 2. Kết quả

| Kiểm tra | Kết quả |
|---|---|
| `build_pack.py` (1 lệnh, 4 scene) | PASS, ~29 giây |
| GT fidelity (`verify_gt.py`) | 4/4 scene: sai số số điểm TB **0.0%** (ngưỡng < 1%), 0 box lệch |
| Lệch tâm / kích thước / góc lớn nhất | ≤ 8.35e-07 m / 0 m / 4.78e-05° |
| Class sai, track thiếu `track_id`, track lẫn instance, instance tách track | 0 / 0 / 0 / 0 ở cả 4 scene |
| Lệch thời gian LiDAR–camera lớn nhất | 36.17 – 39.01 ms (T19: 40.14 / 37.76 ms) |
| Kiểm toán chống rò rỉ GT (`--audit-packs`) | 8 ZIP, **0 GT leak** |
| Kiểm tra độc lập | 4 gói student: 80 file (40 `.pcd` + 40 ảnh), 0 file `.json` / `annotations`; `zipfile.testzip()` sạch cả 8 ZIP |
| Bộ test chấm bài T32, ghép scene 04 + 05 vào vai Scene 1 / Scene 2 | **25/25 PASS** |
| Bộ test chấm bài T32, ghép scene 03 + 06 | **25/25 PASS** |

Bộ test T32 viết sẵn theo tên `scene_01_easy` / `scene_02_hard` nên khi chạy, các gói thử được copy sang thư mục tạm với hai tên đó. Chỉ có 25 test vì 2 test còn lại cần file export thật từ CVAT của scene_01, không áp dụng cho scene mới.

## 3. Round-trip qua CVAT local 2.81.0 (sai số "sau CVAT")

Với mỗi scene, `cvat_roundtrip.py` tạo task, upload `*_student.zip`, upload nguyên `*_teacher.zip` làm annotation (Datumaro 3D 1.0), **export ngược từ CVAT**, rồi đo bằng `verify_gt.py` trên chính file export và chấm bằng `grade_student.py`. Task test do script tạo đã được xóa hết sau khi chạy (#56–#59). Kết quả đầy đủ: `roundtrip_results.json`.

| Scene | Box ghép được | Sai số điểm TB | Box lệch điểm | Lệch tâm max | Lệch kích thước max | Lệch góc max | Track | Điểm chấm / ID switch |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `scene_03_day_bus` | 317/317 | 0.566% | 90/317 | 0.78 cm | 0.50 cm | 0.470° | 23 | 100.0 / 0 |
| `scene_04_day_truck_bike` | 601/601 | 0.478% | 156/601 | 0.77 cm | 0.50 cm | 0.424° | 24 | 100.0 / 0 |
| `scene_05_night_construction` | 328/328 | 0.292% | 24/328 | 0.83 cm | 0.50 cm | 0.460° | 53 | 100.0 / 0 |
| `scene_06_night_pmd` | 576/576 | 0.594% | 88/576 | 0.85 cm | 0.50 cm | 0.441° | 29 | 100.0 / 0 |
| **Tổng** | **1.822/1.822** | **0.497%** | 358/1.822 | ≤ 0.85 cm | ≤ 0.50 cm | ≤ 0.470° | 129 | 100.0 / 0 |

- Cả 4 scene đạt KPI sai số điểm < 1% và các ngưỡng kiểm GT (tâm ≤ 1 cm, kích thước ≤ 1 cm, góc ≤ 0.6°). Class sai 0, track bị tách/gộp 0, `track_id` giữ nguyên đủ 129 track. 3D IoU trung bình khi chấm lại export: 0.984 – 0.992.
- So với bộ T19 sau CVAT (0.51%, tâm ≤ 0.83 cm, góc ≤ 0.48°): cùng mức, không thấy khác biệt do ban đêm hay loại scene.
- Sai số lớn nhất vẫn nằm ở box ít điểm, giống ghi chú ở T18: ví dụ car 14 → 9 điểm (35.7%), pedestrian 7 → 5 điểm (28.6%), car 23 → 16 điểm (30.4%). Đó là hệ quả của làm tròn 0.01 của CVAT (BUG-07), không phải lỗi converter.
- Kiểm tra độ tin cậy của cách đo: chạy cùng phép đo trên file export thật của scene_01 (bộ T19, task Pilot #42) ra 0.37%, lệch tâm 0.83 cm, góc 0.484°, 72 track; khớp số mô phỏng T18 (0.38%). Nghĩa là phép mô phỏng làm tròn của T18 chính xác.

## 4. Nhận xét

- Không có lỗi mới. Converter, kiểm định GT, chống rò rỉ và bộ chấm hoạt động giống bộ T19 trên cả cảnh ban đêm.
- Phân bố class lệch theo từng scene (ví dụ scene-1077 chỉ có 4 xe máy, không có người đi bộ; scene-1100 không có truck và xe đạp). Khi chọn scene làm đề thi nên xem bảng ở mục 1 để đề có đủ class cần luyện, giống ghi chú "scene_02 không có bus" ở BUG-08.
- scene_05 có 53 track trên 328 box (0.16 track/box, bộ T19 khoảng 0.10), tức nhiều vật thể xuất hiện ngắn; nếu dùng làm đề tracking thì giảng viên nên biết.

## 5. Chạy lại

```bash
python converter/build_pack.py --config qa/extra_scenes_check/config_extra_scenes.yaml
python converter/build_pack.py --config qa/extra_scenes_check/config_extra_scenes.yaml --audit-packs
# Round-trip qua CVAT (cần CVAT chạy ở localhost:8080; script hỏi username/mật khẩu bằng getpass, tự xóa task test)
python qa/extra_scenes_check/cvat_roundtrip.py
# Chấm thử: copy 2 teacher zip bất kỳ thành scene_01_easy_teacher.zip và scene_02_hard_teacher.zip vào 1 thư mục
python qa/t32_grade_student/test_grade_student.py --packs <thư_mục_đó> --out <file_kết_quả>.json --example-dir <thư_mục_ví_dụ>
```
Dùng `--out` và `--example-dir` trỏ ra ngoài `qa/t32_grade_student/` để không ghi đè kết quả đã commit.
