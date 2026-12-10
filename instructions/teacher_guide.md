# Hướng dẫn cho giảng viên — Import đáp án, chấm điểm, đối chiếu GT

## 1. Nội dung gói teacher/

- `annotations/default.json`: đáp án GT (Datumaro 3D 1.0), 6 class: `car`, `truck`, `bus`, `pedestrian`, `motorcycle`, `bicycle`.
- `point_clouds/default/frame_XXXXXX.pcd`: point cloud.
- `related_images/default/frame_XXXXXX/image_0.jpg`: ảnh CAM_FRONT.

Đáp án đã lọc theo `config.yaml`: chỉ giữ 6 class, bỏ box có `num_lidar_pts < 5` và box xa quá 60 m (`max_distance_m`); các vật thể ngoài 6 class (barrier, cone...) không có trong GT. `track_id` là số nguyên cố định theo `instance_token` xuyên suốt scene.

## 2. Import gói teacher lên CVAT

1. Tạo task mới từ gói **`*_student.zip`** (`scene_01_easy_student.zip` hoặc `scene_02_hard_student.zip`) và tạo đủ 6 nhãn theo đúng thứ tự `car, truck, bus, pedestrian, motorcycle, bicycle` (dán nội dung `instructions/data/label.json` vào mục `Raw`).
2. Sau khi tạo task xong, vào **Menu → Upload annotations**, chọn định dạng **Datumaro 3D 1.0** và tải lên **nguyên file `*_teacher.zip`** (`scene_01_easy_teacher.zip` hoặc `scene_02_hard_teacher.zip`, đã kiểm chứng tại `T18`: 0 lỗi schema). ![Menu/Upload annotation](images/upload_button.png)![chọn định dạng](images/anno_format.png)
3. Mở job, kiểm tra hiển thị đủ frame, ảnh CAM_FRONT, 3D cuboid ôm khít và danh sách `CUBOID TRACK`.
4. Bật hiển thị đáp án GT để đối chiếu với bài làm của học viên.

## 3. Cách chấm bài của học viên

| Tiêu chí | Mô tả | Trọng số (Scene 2) | Quy đổi Scene 1 |
|---|---|---:|---:|
| Vị trí & kích thước | Box ôm khít cụm điểm (3D IoU ≥ 0.5 xe / ≥ 0.3 người, xe máy, xe đạp) | 20% | 23.53% |
| Hướng (yaw) | Sai số ≤ 15°, không lệch 90° hoặc ngược 180° | 20% | 23.53% |
| Nhãn class | Đúng 1 trong 6 class chuẩn | 30% | 35.29% |
| Đáy box | Đáy box chạm mặt đất (lệch đáy ≤ 20 cm) | 10% | 11.76% |
| Tracking (chỉ Scene 2) | Giữ ổn định `track_id` (đo ID switches) | 15% | *Không chấm* |
| Độ đầy đủ | Không bỏ sót vật thể hợp lệ (recall) | 5% | 5.88% |

**Quy ước chấm điểm quan trọng:**
- **Quy điểm Scene 1 về thang 100:** Vì tiêu chí Tracking (15%) chỉ áp dụng cho Scene 2, điểm Scene 1 được chia cho tổng trọng số `85%` để quy về thang `100` (khớp với công thức trong `converter/grade_student.py`).
- **Hệ số phủ (box sót / vẽ thừa):** Các tiêu chí trên chỉ đo chất lượng của box đã ghép được với GT, nên điểm cuối = điểm rubric × `ghép được / (ghép được + sót + thừa)`. Bài vẽ đủ và không thừa có hệ số 1.0 (không đổi điểm). Ví dụ: chỉ vẽ 10% số box thì điểm ≈ 10; vẽ đủ nhưng thêm 100% box thừa thì điểm giảm một nửa.
- **Không chấm thuộc tính `occluded`:** Trong GT nuScenes chuyển đổi, mọi box đều có `occluded = false`, nên không trừ điểm nếu học viên không tick `occluded`.
- **Track bị ngắt là đúng với GT:** Mỗi scene có 44 track tạm ẩn ở một số frame (do vật thể `< 5` điểm LiDAR hoặc `> 60 m`) và được CVAT biểu diễn bằng keyframe `outside = true` — đây là hành vi đúng với GT.

## 4. Đối chiếu với GT & Chấm bài tự động

Giảng viên có thể kết hợp **2 cách**:
1. **Đối chiếu trực quan trên CVAT:** Mở song song 2 tab trình duyệt (tab Task học viên và tab Task đáp án `teacher`) ở cùng số thứ tự frame để soi nhanh góc yaw, độ ôm khít box trên 3 góc nhìn Top/Side/Front và sự ổn định của `track_id`.
2. **Chấm điểm tự động bằng `converter/grade_student.py` (`T32`):** Nhận file `<scene>_<họ tên>.zip` học viên export từ CVAT (Datumaro 3D 1.0) và chạy 1 lệnh:
   ```bash
   python converter/grade_student.py \
     --student Scene1_NguyenVanA.zip \
     --teacher data_pack/teacher/scene_01_easy_teacher.zip \
     --out-dir grading/scene1_NguyenVanA
   ```
   Script tự động tính 3D/BEV IoU, Precision/Recall/F1 theo class, sai số yaw, ID switches và xuất `grading_report.md` (kèm bảng điểm rubric & danh sách box tệ nhất cần góp ý cho học viên) + `grading_report.json`. *(Nếu học viên mới vẽ thử vài frame, thêm cờ `--only-annotated-frames`.)*

## 5. Chỉ số chất lượng của GT (tham khảo)

Mục tiêu của nhóm: sai số số điểm LiDAR trong box so với num_lidar_pts gốc < 1%, đo bằng converter/verify_gt.py.

Trước khi qua CVAT, trên gói chính thức (T19, build ngày 05/12/2026), cả 2 scene đều đạt với mean_point_error_pct = 0.0% (scene_01_easy: 39 frame, scene_02_hard: 40 frame). Độ lệch thời gian lớn nhất giữa LiDAR và camera là 40.14 ms (scene_01_easy) và 37.76 ms (scene_02_hard).

Sau khi qua CVAT (số Pilot T18): CVAT làm tròn số thập phân ngay khi import (BUG-07), nên GT hiển thị trên CVAT lệch nhẹ so với GT gốc. Sai số số điểm trong box trung bình 0.51%, tâm lệch tối đa 0.83 cm, kích thước lệch tối đa 0.5 cm, góc lệch tối đa 0.48°. Box người đi bộ nhỏ có thể lệch tới 33% (ví dụ 6 → 8 điểm). Vì vậy đừng yêu cầu học viên khớp tuyệt đối với GT, và với box có dưới 20 điểm LiDAR chỉ chấm với dung sai ±2 điểm.

Các ngưỡng tâm < 1 cm và yaw < 0.5° là ngưỡng dùng để kiểm tra chất lượng GT của nhóm, không dùng để chấm điểm học viên.

## 6. Giao bài & chấm cả lớp bằng M43 Studio (tùy chọn)

Nếu lớp có tài khoản CVAT riêng, **M43 Studio** giúp giao bài, theo dõi và chấm hàng loạt thay vì làm thủ công từng task (các bước ở mục 2 và 4 vẫn dùng được).

Khởi chạy: `python tools/m43_studio.py` rồi mở `http://127.0.0.1:8765`, vào mục **2. Giao Bài & CVAT** để giao và quản lý bài, rồi mục **3. Chấm Bài** để chấm.

1. **Kết nối CVAT:** chọn *CVAT Local* hoặc *CVAT Online*, nhập tổ chức (slug) nếu lớp dùng tổ chức, rồi username + password hoặc API Token và bấm **Kết nối**; khi đã kết nối, nút đổi thành **Ngắt kết nối** (xóa mật khẩu / token khỏi tab và ẩn dữ liệu lớp; nên bấm khi xong buổi hoặc trước khi chia sẻ màn hình). Mật khẩu / token chỉ giữ trong tab trình duyệt, không ghi ra đĩa.
2. **Giao bài:** chọn bộ đề và scene, tick các học viên (danh sách lấy từ thành viên tổ chức, mặc định ẩn giảng viên / quản trị viên), bấm **Giao bài cho học viên đã chọn**. Mỗi học viên nhận 1 task riêng tên `M43-<bộ đề>-<scene>-<username>`, đã gán đúng tài khoản và chỉ có point cloud + ảnh, không có đáp án. Nút **Tạo Task Đáp Án (Teacher)** tạo task đáp án riêng để đối chiếu; task này không nằm trong danh sách chấm.
3. **Theo dõi:** bảng **Bài đã giao** tự cập nhật trạng thái mỗi 30 giây khi tab đang mở (hoặc bấm **Làm mới trạng thái**): *Đang làm* → *Học viên báo xong* khi học viên chuyển job sang Completed.
4. **Chấm (mục 3, tab *Từ CVAT*):** tick các bài ở mục 2 rồi bấm **Chấm các bài đã chọn →** (hoặc vào thẳng mục 3), chọn scene và bấm **Kéo về & chấm**; không tick gì thì chấm tất cả bài của scene. Studio tự export bài từ CVAT (Datumaro 3D 1.0), chạy `converter/grade_student.py` và hiện điểm, F1, 3D IoU. Học viên **không cần export hay nộp file**. Một bảng điểm duy nhất (điểm, F1, 3D IoU, sót / thừa) kèm link **Báo cáo** (đọc ngay trên trình duyệt) và **Soi lỗi** (Visual Diff: vẽ chồng bài học viên lên đáp án trên BEV và 6 camera), cộng xếp hạng, chống chép bài và xuất `.csv`. Cũng ở mục 3: tab *1 file .zip* và *Nhiều file .zip* cho bài học viên nộp bằng file. **Mỗi giảng viên một lớp:** bài đã giao, điểm và lịch sử chấm gắn với tài khoản CVAT đã đăng nhập (trường `owner`), nên chỉ hiện sau khi **Kết nối** thành công và chỉ gồm bài của tài khoản đó. Chưa kết nối thì mục 2 và mục 3 đều ẩn dữ liệu (chip "Chưa kết nối CVAT") và các nút cần CVAT bị làm mờ. Dữ liệu cũ chưa có `owner` được gán cho tài khoản đầu tiên kết nối đúng CVAT + tổ chức đó.
5. **Kết thúc:** **Chốt bài** đặt job sang Completed / Acceptance; **Thu hồi quyền** bỏ gán để học viên không còn thấy bài; **Xóa task** xóa task đã chấm trên CVAT để giải phóng giới hạn gói (mặc định từ chối xóa bài chưa chấm; điểm, báo cáo và Visual Diff vẫn được giữ trong Studio).

Dữ liệu giao bài, lịch sử chấm và Visual Diff lưu ở `data_pack/studio_state/` (file JSON, không cần database), nên F5 hay khởi động lại không làm mất; khi kết nối lại CVAT, Studio tự khôi phục các bài đã giao từ tên task. Gói miễn phí của CVAT Online giới hạn số task (đã gặp mức 3 task trong tổ chức thử): nên xóa task sau khi chấm.

## 7. Lưu ý khi dạy

- Giữ gói teacher riêng với học viên, **tuyệt đối không phát lẫn** (gói student không được chứa `annotations/`).
- Gợi ý lỗi học viên hay mắc: box lệch hướng, nhầm chiều dài/rộng, đổi track khi vật thể bị che.
