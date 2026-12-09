# T23 — Rà soát chéo tài liệu `instructions/` với gói dữ liệu & số liệu `verify_gt.py`

- Người thực hiện: TV4 (QA & Metrics) — ngày 05/12/2026
- Tài liệu được rà: nhánh `feat/TV5-T12-docs-skeleton` @ `ded57d0` ("Complete T22 documentation") — **chưa merge vào main**
- Dữ liệu đối chiếu: gói chính thức T19 trên Drive `M43-T19-Official-Teaching-Pack` (4 ZIP + `MANIFEST.json` + `build_summary.json`)
- Công cụ: `qa_t23_crosscheck.py` (thư mục này), `converter/verify_gt.py` (main), CVAT 2.81.0 local (task Pilot T18)

## 1. Kết luận

**Vòng 1 (05/12/2026): CHƯA ĐẠT — cần TV5 sửa rồi TV4 retest. Cập nhật vòng 3 (10/12/2026): ĐẠT, xem mục 7.**

Phần dữ liệu khớp hoàn toàn với tài liệu: tên file, số frame, cấu trúc ZIP, SHA-256, dung lượng, bộ lọc GT, số liệu `verify_gt.py`. Phần tài liệu còn 6 nhóm lỗi (BUG-09 → BUG-14). Có 2 lỗi mức Cao, làm học viên không làm theo được hướng dẫn:

- 5 ảnh minh họa bị gãy link.
- File nhãn `label.json` rỗng.

Chạy lại kiểm tra: `python qa/t23_docs_review/qa_t23_crosscheck.py --packs data_pack/t23_official --docs instructions` (kết quả lưu ở `t23_crosscheck.json`).

## 2. Đối chiếu dữ liệu ↔ tài liệu (đều ĐẠT)

| Hạng mục | Tài liệu ghi | Thực tế đo trên gói chính thức | Kết quả |
|---|---|---|---|
| SHA-256 4 ZIP (README §4) | theo `MANIFEST.json` | 4/4 khớp | Đạt |
| Dung lượng | 20.28 / 20.30 / 19.85 / 19.88 MB | 20.28 / 20.30 / 19.85 / 19.88 MiB | Đạt |
| Số frame | Scene 1: 39, Scene 2: 40 | 39 pcd + 39 jpg; 40 pcd + 40 jpg | Đạt |
| Số file student (README §3) | 2 × số frame (78) | 78 / 80 file | Đạt |
| Cấu trúc ZIP (README §3, teacher_guide §1) | `pointcloud/…`, `related_images/<frame>_pcd/CAM_FRONT.jpg`; teacher `annotations/default.json`, `point_clouds/default/`, `related_images/default/<frame>/image_0.jpg` | đúng từng đường dẫn | Đạt |
| Student không lộ đáp án | không có `annotations/` | 0 file JSON trong 2 ZIP student | Đạt |
| Student và teacher dùng chung dữ liệu | — | 79/79 `.pcd` và 79/79 ảnh giống hệt từng byte | Đạt |
| Thứ tự nhãn | `car, truck, bus, pedestrian, motorcycle, bicycle` | đúng thứ tự `config.yaml` (label_id 0–5) | Đạt |
| Lọc `num_lidar_pts < 5` | đã lọc | số điểm nhỏ nhất trong box = 5 (cả 2 scene) | Đạt |
| Lọc xa quá 60 m | đã lọc | xa nhất 59.94 m / 57.88 m | Đạt |
| `track_id` cố định theo `instance_token` | — | `verify_gt`: 0 track tách, 0 instance nhiều track | Đạt |
| Số track | README: scene-0103 có 98 đối tượng | 72 track (Scene 1) / 98 track (Scene 2) | Đạt |
| `verify_gt.py` (teacher_guide §5) | 0.0%, cả 2 scene đạt | Chạy lại trên ZIP tải từ Drive: 0.0%; 687/687 và 956/956 box khớp GT | Đạt |
| Lệch thời gian LiDAR–camera | 40.14 ms / 37.76 ms | khớp `build_summary.json` | Đạt |
| Đường dẫn dữ liệu gốc, thư viện (README §5) | `./data/nuScenes-mini`, 7 thư viện | khớp `config.yaml` và `requirements.txt` | Đạt |
| Ảnh chụp minh họa (9 file) | — | đều là ảnh thật từ CVAT, khớp giao diện | Đạt (nhưng 5 link bị gãy, xem BUG-09) |

Thống kê GT để giảng viên tham khảo (nên đưa vào teacher_guide):

| Scene | Box | Track | car | truck | bus | pedestrian | motorcycle | bicycle |
|---|---|---|---|---|---|---|---|---|
| scene_01_easy (scene-0061) | 687 | 72 | 158 | 153 | 7 | 333 | 24 | 12 |
| scene_02_hard (scene-0103) | 956 | 98 | 511 | 24 | **0** | 393 | 8 | 20 |

Kiểm tra thêm trên CVAT (task Pilot T18): GT có các track bị ngắt giữa chừng, khi vật thể tạm dưới 5 điểm hoặc ra xa quá 60 m.

- Số track bị ngắt: 44 track ở mỗi scene.
- Số track chỉ có 1 frame: 12 track ở mỗi scene.
- CVAT tự chèn keyframe `outside` vào chỗ ngắt: 135 + 140 keyframe.
- Số box hiển thị khớp đúng GT: 687 và 956 box, không có box nội suy thừa. Dữ liệu không lỗi, nhưng tài liệu chưa giải thích điểm này (BUG-13).

## 3. Lỗi tài liệu (ghi vào `Log_Loi_QA`)

| Mã | Mức độ | File / dòng | Lỗi | Đề xuất sửa |
|---|---|---|---|---|
| BUG-09 | Cao | `student_guide.md` dòng 57–59; `teacher_guide.md` dòng 16; `instructions/data/label.json` | 5 link ảnh bị thừa đuôi `.png.png` (`label`, `box`, `direction`, `upload_button`, `anno_format`), nên không hiện ảnh. File `label.json` rỗng (0 byte), trong khi bước 3 mục 2 bảo học viên copy file này vào mục Raw. | Sửa link thành `images/<tên>.png`. Điền `label.json` theo mẫu `label_raw_suggested.json` trong thư mục này, và ghi rõ là copy *nội dung* file. |
| BUG-10 | Trung bình | README dòng 5, 53; student dòng 3, 14, 43, 70; teacher dòng 3 | Tài liệu vẫn ghi "KHUNG (T12)" (3 file) và còn 6 dòng chứa `TODO`, dù sheet đã đánh dấu T21/T22 "Hoàn thành". Việc ghi chú scene-0103 không có bus (đã hứa khi đóng BUG-08) chưa có. Dòng 44, 46 chứa ký tự tab. | Bỏ dòng trạng thái. Trả lời các TODO theo `config.yaml`: `vehicle.construction` và `vehicle.trailer` tính là truck; xe cứu thương, xe cảnh sát tính là car; xe lăn, xe đẩy, thiết bị di chuyển cá nhân tính là pedestrian; box dưới 5 điểm thì bỏ qua. Gắn link Drive vào README. Chốt workspace CVAT. Ghi rõ Scene 2 không có bus. |
| BUG-11 | Trung bình | student §9; teacher §2, §4 | Mục nộp bài không nói định dạng export, trong khi chấm và so GT (kể cả `grade_student.py` ở T32) cần **Datumaro 3D 1.0**. Teacher §2 chưa nói tạo task từ ZIP nào và upload ZIP nào làm annotation. Teacher §4 mới có một câu tạm. | Student §9: Menu → Export job dataset → **Datumaro 3D 1.0**, tên file `<scene>_<họ tên>.zip`. Teacher §2: tạo task bằng `*_student.zip` (nhãn cùng thứ tự) → Menu → Upload annotations → Datumaro 3D 1.0 → chọn nguyên `*_teacher.zip` (đã kiểm ở T18: 0 lỗi). Viết đầy đủ §4. |
| BUG-12 | Trung bình | teacher §5 dòng 40–42 | Đang dùng số của mẫu T04 (31 box, tối đa 8.3%), chưa có số Pilot T18. Ghi CVAT làm tròn "khi export", nhưng thực tế CVAT làm tròn ngay khi import (BUG-07). Ngưỡng "tâm < 1 cm, yaw < 0.5°" là ngưỡng kiểm tra GT, nếu dùng để chấm học viên thì không ai đạt. Bảng điểm §3 có mục Tracking 15% chỉ áp dụng cho Scene 2, nên Scene 1 chưa rõ cách quy về 100%. | Thay bằng số T18 sau CVAT: sai số số điểm trung bình 0.51%, tâm ≤ 0.83 cm, kích thước ≤ 0.5 cm, góc ≤ 0.48°, box người đi bộ nhỏ lệch tới 33% (6 → 8 điểm). Ghi rõ 1 cm / 0.5° chỉ dùng kiểm GT. Với box dưới 20 điểm, chấm theo chênh lệch ±2 điểm. Ngưỡng chấm học viên (IoU, độ lệch yaw) sẽ chốt ở T32. Chia lại trọng số cho Scene 1. |
| BUG-13 | Trung bình | student §7; teacher §3 | Chưa hướng dẫn trường hợp vật thể biến mất rồi xuất hiện lại. GT có 44 track bị ngắt và 12 track chỉ 1 frame ở mỗi scene; CVAT thể hiện bằng `outside`. Học viên dễ xóa box hoặc tạo track mới, dẫn đến lệch `track_id`. GT có `occluded = false` cho mọi box, nên ô occluded không dùng để chấm. | Student §7: khi vật ra khỏi tầm nhìn hoặc còn dưới 5 điểm, bật **Outside** (phím `O`) thay vì xóa; khi vật quay lại thì tắt Outside trên cùng track. Teacher §3: ghi rõ không chấm `occluded`, và track ngắt là đúng với GT. |
| BUG-14 | Thấp | README §5 dòng 80–86; `ux_test_checklist.md` | Bảng cờ `build_pack.py` đã cũ: thiếu `--audit-packs` (T19) và `--no-verify`; `--verify` giờ đã chạy mặc định. Checklist đánh dấu "đã ghi link Drive vào README" và "đã điền ảnh", nhưng README còn TODO và ảnh bị gãy link. Dòng app.cvat.ai để trống, trong khi guide lại hướng học viên dùng app.cvat.ai (ảnh chụp đều từ CVAT local). Dùng `[v]` thay cho `[x]`; viết sai `instruction/images`. Dòng TC-13 trên sheet chưa có kết quả thực tế, ngày và bằng chứng. | Cập nhật bảng cờ theo `build_pack.py --help`. Sửa checklist cho đúng thực tế. Test thử trên app.cvat.ai, hoặc ghi rõ là dùng CVAT local 2.81.0. Bổ sung bằng chứng cho TC-13. |

## 4. Ghi chú khác (không tính lỗi)

- Nhánh của TV5 chậm hơn main 17 commit. Nhánh chỉ sửa `instructions/`, không trùng file với main, nên merge sẽ không conflict. Nên mở PR sau khi sửa BUG-09 → BUG-14. Tên nhánh vẫn là `T12-docs-skeleton` trong khi nội dung là T20–T22.
- Repo chưa có `README.md` ở thư mục gốc (trang GitHub đang trống). Đề xuất cho T24 (TV1): thêm README gốc trỏ tới `instructions/README.md`.
- Tài liệu đang dẫn link Drive của TV1. Mọi số liệu ở trên đều đo trên đúng 4 ZIP tải từ link đó (khớp SHA-256).

## 5. File trong thư mục

| File | Nội dung |
|---|---|
| `README.md` | Báo cáo này |
| `qa_t23_crosscheck.py` | Script kiểm tra tự động: ZIP, SHA, cấu trúc, GT, `verify_gt`, link ảnh, TODO, cờ CLI |
| `t23_crosscheck.json` | Kết quả chạy script trên gói chính thức và nhánh TV5 @ ded57d0 |
| `label_raw_suggested.json` | Nội dung gợi ý cho `instructions/data/label.json` (dán vào mục Raw khi tạo task CVAT) |

## 6. Retest vòng 2 — 05/12/2026 (main @ `c34f8fa`, sau khi TV5 sửa và TV1 merge)

Chạy lại `qa_t23_crosscheck.py` trên `instructions/` của main: 0 link ảnh gãy, 0 TODO, 0 dòng "KHUNG (T12)", 0 file rỗng, cờ CLI khớp `build_pack.py`. Dữ liệu không đổi (vẫn 4 ZIP T19, SHA-256 khớp).

`instructions/data/label.json` mới: 6 nhãn đúng thứ tự. Mình đã thử tạo task trên CVAT 2.81.0 local bằng đúng nội dung này: được chấp nhận và tạo ra 6 nhãn `cuboid` đúng thứ tự. Task thử đã được xóa ngay sau đó.

| Lỗi | Kết quả retest | Ghi chú |
|---|---|---|
| BUG-09 | Đã sửa → **Closed** | 5 link ảnh hiện đúng; `label.json` dùng được |
| BUG-10 | Đã sửa → **Closed** | Bỏ "KHUNG"/TODO; có mapping truck/car/pedestrian; ghi Scene 2 không có bus; chốt CVAT local |
| BUG-11 | **Mở lại** | Student §9 đã ghi Datumaro 3D 1.0. Teacher §2 bước 1 vẫn chưa nói tạo task bằng `*_student.zip` và upload `*_teacher.zip` làm annotation. Teacher §4 vẫn chỉ có 1 câu tạm. |
| BUG-12 | **Mở lại** | Số T18, dung sai ±2 điểm và ghi chú về ngưỡng đã đúng. Còn thiếu cách quy điểm Scene 1, vì mục Tracking 15% chỉ áp dụng Scene 2 nên Scene 1 tối đa 85%. |
| BUG-13 | **Mở lại** | Student §7 đã hướng dẫn Outside, nhưng ghi chú dành cho giảng viên ("Teacher mục 3: không chấm occluded; track ngắt là đúng với GT") lại bị dán vào student_guide; teacher_guide §3 chưa có. |
| BUG-14 | Đã sửa → **Closed** | Bảng cờ đúng; checklist dùng `[x]`, ghi CVAT local 2.81.0; TC-13 đã có bằng chứng |

Lỗi mới:

| Mã | Mức độ | File / dòng | Lỗi | Đề xuất sửa |
|---|---|---|---|---|
| BUG-16 | Cao | `student_guide.md` dòng 88 (§9), dòng 73 (§7) | §9 bảo học viên "mở teacher.zip upload annotation" sau khi export. Học viên không được có gói teacher, và nếu làm theo thì bài của học viên bị ghi đè bằng đáp án. Dòng 73 lộ ghi chú chấm bài dành cho giảng viên. | §9 chỉ giữ: Export job dataset → Datumaro 3D 1.0 → đặt tên `<scene>_<họ tên>.zip` → nộp. Chuyển 2 ghi chú dành cho giảng viên sang teacher_guide §2 và §3. |
| BUG-17 | Thấp | `instructions/README.md` dòng 68; `student_guide.md` dòng 13, 29, 68 | README vẫn ghi `open3d>=0.18.0` là thư viện cần thiết, trong khi T24 đã chuyển open3d sang tùy chọn trong `requirements.txt`. Student §1 chỉ ghi "Cvat local" (không có phiên bản và cách cài). Đường dẫn `instructions\data\label.json` dùng dấu `\`. §6 có câu bắt đầu bằng khoảng trắng và chữ thường. | Bỏ open3d khỏi danh sách bắt buộc. Ghi "CVAT 2.81.0 chạy local (localhost:8080)". Dùng `instructions/data/label.json`. Viết lại câu ở §6. |

**TC-15: vẫn FAIL** (còn BUG-11, 12, 13 chưa sửa xong, và có thêm BUG-16, 17). Sẽ retest vòng 3 sau khi TV5 sửa.

## 7. Retest vòng 3 — 10/12/2026 (nhánh `docs/test-count-extra-scenes` @ `ab1ad10`, trên nền `main` đã có tài liệu sửa của TV5)

**Kết luận: ĐẠT → đóng BUG-11, BUG-12, BUG-13, BUG-16, BUG-17. TC-15 chuyển từ FAIL sang PASS.**

Chạy lại `qa_t23_crosscheck.py` trên `instructions/` hiện tại (kết quả: `t23_crosscheck_retest3.json`):
- Dữ liệu: 4/4 ZIP T19 khớp SHA-256, dung lượng, số frame; student 0 file JSON (0 GT leak). `verify_gt` trên ZIP tải từ Drive: 0.0%, 687/687 và 956/956 box, 72 + 98 track.
- Tài liệu: 0 link ảnh gãy, 0 `TODO`, 0 dòng "KHUNG (T12)", 0 ký tự tab, 0 file rỗng (trừ `.gitkeep`), 0 cờ CLI lạ (bảng cờ khớp `build_pack.py --help`).

Các lỗi nội dung mà script không bắt được, kiểm tra trực tiếp trên văn bản:

| Lỗi | Kết quả retest | Bằng chứng |
|---|---|---|
| BUG-11 | Đã sửa → **Closed** | `teacher_guide.md` §2: tạo task bằng `*_student.zip` (nhãn đúng thứ tự), rồi Menu → Upload annotations → Datumaro 3D 1.0 → chọn nguyên `*_teacher.zip`. §4 đã viết đủ 2 cách đối chiếu và lệnh `grade_student.py`. |
| BUG-12 | Đã sửa → **Closed** | §5 dùng số T18 (sai số điểm 0.51%, tâm ≤ 0.83 cm, kích thước ≤ 0.5 cm, góc ≤ 0.48°, box nhỏ lệch tới 33%), dung sai ±2 điểm cho box dưới 20 điểm, ghi rõ ngưỡng 1 cm / 0.5° không dùng để chấm. §3 có cách quy điểm Scene 1 về thang 100 (chia cho 85%). |
| BUG-13 | Đã sửa → **Closed** | `student_guide.md` §7 hướng dẫn bật Outside (phím `O`) thay vì xóa box; `teacher_guide.md` §3 ghi không chấm `occluded` và track bị ngắt là đúng với GT. |
| BUG-16 | Đã sửa → **Closed** | `student_guide.md` §9 chỉ còn: Export job dataset → Datumaro 3D 1.0 → đặt tên `<scene>_<họ tên>.zip` → nộp. Không còn nhắc `teacher.zip`; 2 ghi chú dành cho giảng viên đã chuyển sang `teacher_guide.md`. |
| BUG-17 | Đã sửa → **Closed** | `instructions/README.md`: `open3d` chỉ còn là tùy chọn; `student_guide.md` §1 ghi "CVAT 2.81.0 chạy local (`http://localhost:8080`)"; không còn đường dẫn dùng dấu `\`. |

Thay đổi mới trong vòng này (không phải lỗi): `teacher_guide.md` thêm mục 6 "Giao bài & chấm cả lớp bằng M43 Studio" (các mục sau đánh số lại, mục "Lưu ý khi dạy" thành mục 7). Script không báo lỗi trên mục mới.

Ghi chú nhỏ, không tính lỗi: `student_guide.md` mục 9 vẫn hướng dẫn học viên export và nộp file; khi lớp dùng M43 Studio để giao bài thì học viên không cần bước này (đã giải thích ở `teacher_guide.md` §6).
