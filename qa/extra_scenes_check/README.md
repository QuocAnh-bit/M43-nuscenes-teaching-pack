# Kiểm tra bộ scene thứ hai (khác bộ T19) — TV4

- Ngày kiểm tra: 10/12/2026
- Mục đích: gói chính thức chỉ dùng 2 scene (scene-0061, scene-0103). Kiểm tra converter, kiểm định GT và bộ chấm bài trên **4 scene khác hẳn** để chắc kết quả không chỉ đúng với 2 scene đã tinh chỉnh.
- Công cụ: `nuscenes-devkit` 1.2.0, Python 3.12.10. Dữ liệu: nuScenes `v1.0-mini` gốc.
- Chưa import vào CVAT (chỉ kiểm tra phía converter và bộ chấm). Sai số "sau CVAT" (làm tròn 0.01, BUG-07) chưa đo cho các scene này.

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

## 3. Nhận xét

- Không có lỗi mới. Converter, kiểm định GT, chống rò rỉ và bộ chấm hoạt động giống bộ T19 trên cả cảnh ban đêm.
- Phân bố class lệch theo từng scene (ví dụ scene-1077 chỉ có 4 xe máy, không có người đi bộ; scene-1100 không có truck và xe đạp). Khi chọn scene làm đề thi nên xem bảng ở mục 1 để đề có đủ class cần luyện, giống ghi chú "scene_02 không có bus" ở BUG-08.
- scene_05 có 53 track trên 328 box (0.16 track/box, bộ T19 khoảng 0.10), tức nhiều vật thể xuất hiện ngắn; nếu dùng làm đề tracking thì giảng viên nên biết.

## 4. Chạy lại

```bash
python converter/build_pack.py --config qa/extra_scenes_check/config_extra_scenes.yaml
python converter/build_pack.py --config qa/extra_scenes_check/config_extra_scenes.yaml --audit-packs
# Chấm thử: copy 2 teacher zip bất kỳ thành scene_01_easy_teacher.zip và scene_02_hard_teacher.zip vào 1 thư mục
python qa/t32_grade_student/test_grade_student.py --packs <thư_mục_đó> --out <file_kết_quả>.json --example-dir <thư_mục_ví_dụ>
```
Dùng `--out` và `--example-dir` trỏ ra ngoài `qa/t32_grade_student/` để không ghi đè kết quả đã commit.
