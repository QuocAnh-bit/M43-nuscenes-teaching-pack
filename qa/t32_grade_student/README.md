# T32 — `converter/grade_student.py`: chấm bài học viên tự động

- Người thực hiện: TV4 (QA & Metrics), ngày 06/12/2026. Rule R03: TV4 sở hữu file mới `converter/grade_student.py`.
- Đầu vào: bài học viên export từ CVAT (Datumaro 3D 1.0) và đáp án gói teacher chính thức T19 (tải từ Drive, SHA-256 khớp `MANIFEST.json`).
- Đầu ra: `grading_report.json` (đủ số liệu) và `grading_report.md` (bảng điểm cho giảng viên đọc).

## 1. Cách dùng

```bash
# Scene 2: tự bật chấm Tracking vì tên file có scene_02 / hard / 0103
python converter/grade_student.py --student Scene2_<ten>.zip --teacher scene_02_hard_teacher.zip --out-dir grading/scene2_<ten>
# Scene 1: không chấm Tracking, điểm quy về thang 100 trên 85%
python converter/grade_student.py --student Scene1_<ten>.zip --teacher scene_01_easy_teacher.zip --out-dir grading/scene1_<ten>
# Bài thử chỉ vẽ vài frame: chỉ chấm các frame đã vẽ
python converter/grade_student.py ... --only-annotated-frames
python converter/grade_student.py --self-test
```

Chỉ dùng `numpy` (đã có trong `requirements.txt`), không cần thư viện mới.

## 2. Chấm như thế nào

| Bước | Cách làm |
|---|---|
| Đọc file | Đọc `annotations/default.json` từ file `.zip`, thư mục hoặc file `.json`. Bỏ qua box `outside = true` (CVAT ẩn box khi vật ra khỏi tầm nhìn). So nhãn theo **tên**, nên học viên tạo nhãn khác thứ tự vẫn chấm đúng. Frame được ghép theo id `frame_xxxxxx`, kể cả khi id có dạng `pointcloud/frame_xxxxxx.pcd`. |
| Ghép box | Trong từng frame, không phân biệt class (để còn đo được lỗi gán nhầm nhãn). Hai box được coi là cùng một vật thể nếu BEV IoU ≥ 0.1 hoặc tâm cách nhau ≤ 1 m. Ghép tham lam 1-1, ưu tiên cặp có IoU cao nhất. |
| IoU | BEV IoU: hai hình chữ nhật xoay giao nhau trên mặt xy. 3D IoU: diện tích giao BEV × phần chồng theo trục z, chia cho hợp thể tích. Góc yaw lấy từ ma trận xoay R = Rx·Ry·Rz, giống `verify_gt.py`. |
| TP (Precision / Recall / F1 theo class) | Ghép được, đúng class và 3D IoU ≥ 0.5 (car, truck, bus) hoặc ≥ 0.3 (pedestrian, motorcycle, bicycle). |
| Yaw | Sai số (°) trên từng cặp; đếm riêng box lệch khoảng 90° (45–135°) và box ngược khoảng 180° (> 135°). |
| Tracking | ID switches theo chuẩn CLEAR-MOT: track học viên ghép với một track GT bị đổi so với lần ghép trước thì tính 1 lần. Kèm MOTA và tỉ lệ track GT giữ được 1 ID. Box vẽ rời, không có `track_id`, thì mỗi box tính là một ID riêng. |
| Điểm | Theo bảng điểm `teacher_guide.md` mục 3: vị trí & kích thước 20 · yaw (≤ 15°) 20 · class 30 · đáy box (≤ 20 cm) 10 · tracking 15 (chỉ Scene 2) · độ đầy đủ 5. Scene 1 chia cho 85 để quy về thang 100 (lấp chỗ BUG-12 đang mở). |

## 3. Double-check: 27/27 test PASS và đối chiếu độc lập khớp

Chạy lại bằng:

```
python qa/t32_grade_student/test_grade_student.py --packs data_pack/t23_official --cvat-export <export_thật_scene_01.zip>
```

Kết quả lưu ở `test_results.json`. Nếu bỏ `--cvat-export` thì bộ test chạy 25 test (không có 2 test trên file export thật).

| Nhóm | Test | Kết quả |
|---|---|---|
| Hình học | So với **shapely** trên 3000 cặp box xoay ngẫu nhiên | Lệch tối đa 5.6e-16 (BEV), 4.4e-16 (3D) |
| | So với **Monte Carlo** 400 000 điểm, 6 cặp | Lệch tối đa 0.005 |
| | Tính tay: box 4×2 xoay 90° | BEV IoU = 1/3 đúng |
| GT thật | GT so với chính nó (2 scene) | 100 điểm, 687/687 và 956/956 TP, 0 ID switch |
| | GT làm tròn 2 chữ số như CVAT | 100 điểm; 3D IoU nhỏ nhất 0.968 / 0.954 |
| Lỗi biết trước (scene_02) | Dịch 2 m theo thân xe (60 car) | IoU khớp công thức (l−d)/(l+d) ở cả 60 box; TP = 956 − 60 |
| | Ngược 180° (30 box), lệch 90° (20 box) | Đếm đúng 30 / 20; tỉ lệ yaw đạt đúng 0.9477 |
| | Đổi nhãn 25 car thành truck | Tỉ lệ class đúng 0.9738; precision của truck đúng 0.4898; ma trận nhầm car→truck = 25 |
| | Bỏ sót 40 box, thêm 15 box thừa | FN 40, FP 15; recall và precision đúng công thức |
| | **P7–P9 (BUG-18)**: chỉ vẽ ~10% box (chuẩn); vẽ đủ + thêm 100% box thừa; sót 40 + thừa 15 | Điểm 10.0 (trước: 94.7); điểm 50.0 (trước: 100); hệ số phủ đúng công thức ghép/(ghép+sót+thừa) |
| | Hạ 0.5 m 10 box; đảo dài/rộng 12 box | Đáy: đúng 10 box sai; nhầm dài/rộng: phát hiện 12/12 |
| Tracking | Đổi ID giữa chừng 5 track | ID switch = 5; 93/98 track giữ 1 ID |
| | Bài vẽ rời không có `track_id` | ID switch = 858 = Σ(số frame của track − 1) |
| | Thiếu 1 box giữa track | FN 1, ID switch 0 |
| Định dạng | id frame khác dạng, đảo thứ tự item, nhãn khác thứ tự, box `outside`, bài chỉ vẽ 5 frame, đưa nhầm gói student | Chấm đúng; với gói student thì báo lỗi rõ ràng |
| **Export thật** | File export Datumaro 3D 1.0 từ **CVAT 2.81.0 local** (task Pilot scene_01_easy) | 100 điểm, 687/687 TP, 3D IoU trung bình 0.987, 72/72 track giữ 1 ID |
| | Bài mô phỏng học viên (nhiễu tâm 15 cm, yaw 3°, kích thước ±8%, bỏ sót 3%, sai nhãn 2%, ngược đầu 1%) | 95.0 điểm (97.7 trước khi có hệ số phủ; rubric 97.74 × phủ 97.23%); FN = số box bỏ sót (19); phát hiện đủ 7/7 box ngược đầu. Báo cáo mẫu ở `example_report/` |
| **Đối chiếu độc lập** | Viết lại từ đầu bằng shapely + Hungarian (scipy) trên cùng bài mô phỏng (`crosscheck_hungarian_shapely.py`) | 668 cặp, 631 TP, **khớp hoàn toàn** với `grade_student.py` |

### Lỗi BUG-18 đã sửa: box sót / vẽ thừa gần như không bị trừ điểm

Các tiêu chí rubric (vị trí, yaw, class, đáy) chỉ tính trên box **đã ghép** với GT; FP không vào tiêu chí nào, FN chỉ ảnh hưởng tiêu chí "Độ đầy đủ" (5%). Kiểm chứng trên `scene_01_easy_teacher.zip` (Scene 1):

| Bài thử | Điểm trước khi sửa | Điểm sau khi sửa |
|---|---|---|
| Chỉ vẽ ~10% box, đều chuẩn tuyệt đối (Recall 11%) | **94.78** | 10.62 |
| Vẽ đủ 687 box + thêm 687 box thừa (Precision 50%) | **100.00** | 50.00 |
| Bài chuẩn | 100.00 | 100.00 |

Cách sửa: giữ nguyên 6 tiêu chí và trọng số (nên bảng điểm trong tài liệu học viên không đổi), điểm cuối = điểm rubric × **hệ số phủ** = `ghép được / (ghép được + sót + thừa)`. Bài vẽ đủ và không thừa có hệ số 1.0 nên điểm không đổi (export thật vẫn 100/100). Báo cáo ghi thêm `score_raw` (trước nhân) và `coverage_factor`. Muốn xem cách tính cũ: `cfg={"coverage_penalty": False}` (khóa trong `DEFAULTS`). Công thức này do TV4 đề xuất, cần lead và TV5 thống nhất; `instructions/teacher_guide.md` mục 3 đã thêm một dòng mô tả.

## 4. Giới hạn và việc còn lại

- **Chưa chấm được bài thật của TV5 (T20)**, vì trong repo và trên Drive chưa có file export của TV5. Khi TV5 gửi file (Menu → Export job dataset → Datumaro 3D 1.0) thì chạy lệnh ở mục 1 và ghi kết quả vào TC-17.
- 3D IoU bỏ qua pitch/roll (GT chỉ nghiêng vài độ; khi học viên vẽ trên CVAT thì rx = ry = 0).
- Ghép tham lam có thể khác Hungarian ở vài cặp sát nhau. Trên bài mô phỏng, kết quả hai cách trùng 100%.
- CLEAR-MOT không phạt trường hợp học viên gộp 2 vật thể thật vào 1 track nếu ID không nhảy. Trường hợp này vẫn bị trừ ở tiêu chí ghép box (FN/FP).
- Các ngưỡng (IoU 0.5/0.3, yaw 15°, đáy 20 cm) nằm trong `DEFAULTS` ở đầu file. Nếu giảng viên muốn chỉnh, nên thống nhất với TV5 và ghi vào `teacher_guide.md`.
