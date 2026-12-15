# Bàn giao dự án M43 / BoxCoach3D

Tài liệu này dành cho người tiếp tục phát triển dự án. Đọc hết phần 1–4 trước khi sửa code.

---

## 1. Dự án là gì

**BoxCoach3D (M43)** là bộ bài học gán nhãn hộp 3D trên LiDAR, kèm một web app tên **Studio**. Giảng viên dùng Studio để:

- **Quản lý bộ đề**:
  - Bộ nuScenes có sẵn đáp án gốc.
  - Bộ dữ liệu riêng ("dữ liệu trắng", chưa có nhãn): PandaSet, Data-VF, CARLA.
- **Tạo đáp án cho dữ liệu trắng** bằng cách cho nhiều người vẽ độc lập, gộp bài lại (đáp án đồng thuận), rồi giảng viên duyệt và phê duyệt.
- **Giao bài cho học viên** (qua CVAT), **chấm điểm** so với đáp án, và **soi lỗi** (Visual Diff, Soi 3D, mô phỏng hành trình 3D).

Nguyên tắc cốt lõi: **đáp án luôn do người vẽ và người duyệt tạo ra. Máy không tự gán nhãn.** Hình học (hành trình xe, mặt đường) chỉ được tính từ dữ liệu đo.

---

## 2. Chạy thử

| Mục | Giá trị |
|---|---|
| Thư mục repo | `M43-nuscenes-teaching-pack` |
| Nhánh đang làm | `feat/integrate-consensus-review`, tạo ngày 15/12/2026 từ `feat/consensus-gt` (`6109ab4`, đã chứa trọn `feat/review-lidar-fit`), đã lấy thêm favicon và logo của `main` (chép tay, không merge). **Chưa push.** Mọi việc mới làm tiếp trên nhánh này, không tạo thêm nhánh cho từng tính năng |
| Nhánh gốc | `feat/consensus-gt` (đã push lên GitHub, **chưa merge vào `main`**). Gộp vào `main` chỉ còn 1 xung đột: dòng `style.css` trong `<head>` của `tools/studio_ui/index.html`, chọn bản của nhánh này |
| Bản sao lưu đã push | nhánh `backup/pre-consensus-20261214`, tag `v-bao-ve-20261213` |
| Chạy Studio | `python tools\m43_studio.py --port 8765 --no-browser`, rồi mở http://127.0.0.1:8765 |
| Python có pandas (PandaSet) | chạy bằng `python -P` (không dùng `-I`, vì pandas nằm trong user site-packages) |

- Sửa file `.py` thì phải **khởi động lại server**.
- Sửa UI thì phải **tăng mã cache-bust** (hiện là `20261215-cam01`). Mã này xuất hiện ở `tools/studio_ui/index.html`, `tools/studio_ui/app.js` (2 chỗ) và `tools/studio_ui/drive/index.html`, và phải trùng nhau ở cả ba file. Lệnh đổi nhanh:
  `sed -i 's/20261215-cam01/<mã-mới>/g' tools/studio_ui/index.html tools/studio_ui/drive/index.html tools/studio_ui/app.js`
- Trên Windows, chạy test và script có in tiếng Việt thì đặt `PYTHONUTF8=1` (Git Bash: `export PYTHONUTF8=1`; PowerShell: `$env:PYTHONUTF8 = '1'`), nếu không sẽ gặp `UnicodeEncodeError`.

### Lấy code về máy mới

```
git clone https://github.com/QuocAnh-bit/M43-nuscenes-teaching-pack.git
cd M43-nuscenes-teaching-pack
git checkout feat/consensus-gt
pip install -r requirements.txt
```

### Những thứ git KHÔNG mang theo (phải lấy riêng)

| Thứ | Cách lấy |
|---|---|
| `nuScenes-mini/` và các `.zip` bộ đề T19 (`data_pack/student`, `data_pack/teacher`) | Xin anh copy qua USB/Drive, hoặc tải lại nuScenes-mini |
| `data_pack/packs/` (Data-VF, PandaSet, CARLA…) | Xin anh copy; hoặc dựng lại (cả hai script **không tự tải dữ liệu**, phải có sẵn thư mục gốc):<br>• `python -P converter/make_pandaset_demo.py --data <thư mục PandaSet> --seqs 001 002 --pack data_pack/packs/He_thong_PandaSet_6Cam`<br>• `python converter/make_vf_demo.py --data <thư mục Data-VF chứa sequence_XX> --refs <ref_A.json> <ref_B.json> --pack data_pack/packs/He_thong_DataVF_6Cam`. Nhãn tham chiếu `ref_A.json`, `ref_B.json` nằm ở thư mục `d14_154/` của repo DAY14 PointPillarsPrelabel; **không** dùng các file `pred_*.json` ở đó (là dự đoán của AI) |
| `data_pack/studio_state/` | Không cần, chỉ là dữ liệu thử; Studio tự tạo |
| `.cvat_secrets.json` | Tự tạo bằng tài khoản CVAT của mình. **Không** gửi file này qua chat hay commit |

Chưa có các thư mục dữ liệu thì Studio vẫn chạy, chỉ thiếu bộ đề.

---

## 3. Quy tắc không được vi phạm

1. **Không dùng AI gán nhãn sẵn** cho người vẽ. Hình học chỉ được tính từ dữ liệu đo. Bài mô phỏng hoặc bài mẫu phải ghi rõ là **DEMO**. Hậu quả lỗi trong phần minh họa luôn ghi "Mô phỏng minh họa (không phải kết quả đo thực tế)".
2. **Không đổi logic chấm điểm, cách gộp GT và cách tính điểm** nếu chủ dự án chưa đồng ý.
3. **Không** ghi đè hoặc xóa các ZIP T19 chính thức (`data_pack/student/`, `data_pack/teacher/`), `MANIFEST.json` và `M43_Test_Dashboard.html`. **Không** chạy `build_pack` đè lên bộ đề chính thức.
4. **Không** stage hoặc commit những thứ sau:
   - `RULES.md`
   - `converter/gt_audit.py`
   - `nuScenes-mini/`
   - `*.zip`
   - `.cvat_secrets.json`
   - `data_pack/packs/`
   - `data_pack/studio_state/` (thư mục này chưa có trong `.gitignore`, nhớ đừng `git add -A`; luôn add theo từng đường dẫn)
5. **Giữ Core Mode làm chế độ mặc định.** Không nới lỏng bảo mật:
   - Route `/files/` chỉ phục vụ allowlist trong `tools/studio_security.py`. `PUBLIC_ROOTS` gồm `data_pack`, `instructions/images` và `qa/t18_pilot`; thư mục `studio_state` bị chặn.
   - Dữ liệu duyệt và sửa tay nằm trong `data_pack/studio_state/` và không được phục vụ qua `/files/`.
6. **Phải hỏi chủ dự án trước khi** push, merge, mở PR hoặc deploy lên VPS. Không hỏi và không xử lý mật khẩu VPS, token CVAT hay access key qua chat.
7. Toàn bộ chữ trên giao diện dùng **tiếng Việt**.
8. Khi chủ dự án **hỏi ý kiến** thì chỉ trả lời. Chỉ bắt tay làm khi được bảo **"làm"**.

---

## 4. Test bắt buộc sau mỗi lần sửa `tools/`

```
python qa/studio_tests/test_studio_security.py   # 33/33
python qa/studio_tests/test_studio_owner.py      # 12/12
python qa/studio_tests/test_studio_access.py     # 19/19
python qa/studio_tests/test_drive_grading.py     # OK
python qa/studio_tests/test_consensus_gt.py      # 17/17
python qa/studio_tests/test_review_workflow.py   # OK
python qa/studio_tests/test_studio_review.py     # OK
python qa/studio_tests/test_card_edits.py        # 4/4
python qa/studio_tests/test_card_fit.py          # 11/11  Ôm sát điểm LiDAR
python qa/studio_tests/test_label_assign.py      # 11/11  giao nhiệm vụ gán nhãn trên CVAT (CVAT giả)
python qa/studio_tests/test_card_camera.py       # 5/5    chiếu hộp đã sửa lên ảnh (cần node trong PATH)
python qa/studio_tests/test_review_flow.py       # 7/7    chỉ sửa khung này, dời/xoay vật ít người vẽ, duyệt hàng loạt,
                                                 #        hồ sơ tự duyệt, trả lại đúng chỗ sai, gộp lại chỉ duyệt vật đã đổi
```

Chạy tất cả một lượt (Git Bash): `export PYTHONUTF8=1; for t in qa/studio_tests/test_*.py; do echo "$t: $(python $t 2>&1 | tail -1)"; done`

`test_studio_access.py` trước đây thỉnh thoảng lỗi `ConnectionAbortedError [WinError 10053]` ở bước X3. Đã sửa (server đọc bỏ thân request bị từ chối trước khi trả 403/401, `_discard_body` trong `tools/m43_studio.py`). Nếu lỗi này quay lại thì đó là lỗi thật, không phải chập chờn.

Test T32 chạy với `--packs data_pack/teacher`. Chạy xong thì khôi phục kết quả: `git checkout qa/t32_grade_student/test_results.json`.

---

## 5. Những gì đã có

### 5.1 Bộ đề và dữ liệu (đã commit)

| Bộ | Nơi lưu | Ghi chú |
|---|---|---|
| nuScenes (T19 chính thức + các bộ bài) | `data_pack/student`, `data_pack/teacher`, `data_pack/packs/*` | Có đáp án gốc, luôn là đề chính |
| Data-VF 6 camera | `data_pack/packs/He_thong_DataVF_6Cam` | Adapter `converter/adapters/multicam_adapter.py`; ảnh được khử méo ống kính; trục LiDAR xoay 180° quanh z; cảnh `vf_mau15` là DEMO (`converter/make_vf_demo.py`) |
| PandaSet 6 camera, 10 khung/giây | `data_pack/packs/He_thong_PandaSet_6Cam` | Adapter `converter/adapters/pandaset_adapter.py`, dựng bằng `converter/make_pandaset_demo.py --data <thư mục đã tải>`; dữ liệu gốc tải từ mirror Hugging Face `georghess/pandaset`; giấy phép CC BY 4.0; cảnh ps_001 và ps_002 có bài mẫu nên là DEMO |
| CARLA | bộ thử | Mô phỏng, không phải nuScenes |

- Bộ dữ liệu riêng được nhận ra nhờ file `SOURCE.txt` chứa chữ `own`; tên hiển thị lấy từ `LABEL.txt`.
- Adapter nhiều camera `multicam_adapter.py` (`build_multicam_pack`, có hiệu chuẩn camera) **chưa có trên giao diện**: tab "Quản lý bộ đề" chỉ có nuScenes, KITTI và `custom_pcd` (chỉ LiDAR + ảnh, bỏ qua hiệu chuẩn). Muốn dựng cảnh Data-VF trắng (không bài mẫu) thì gọi `build_multicam_pack` rồi `write_scene_geometry`, `write_scene_cloud`, `write_scene_static` từ Python. Đề xuất nhập dữ liệu bằng ZIP đang chờ duyệt, xem 7.1.
- `kiem_chung/` chứa nhãn tham chiếu, **chỉ dùng để kiểm chứng phương pháp**, không dùng khi gộp. `bai_mau/` chứa bài vẽ mẫu (DEMO).

### 5.2 Hình học và dựng cảnh từ LiDAR (đã commit, `converter/adapters/lidar_geometry.py`)

- Hành trình xe tính bằng ICP điểm–mặt phẳng (PandaSet dùng pose đo sẵn). Mặt đường tính từ các điểm mặt đất (`calib/<cảnh>_geometry.json`).
- Đám điểm tô màu từ 6 camera, mỗi khung một tệp: `write_scene_cloud` → `calib/<cảnh>_cloud/*.bin`.
- `write_scene_static`: ghép các khung thành một nền tĩnh (`static.bin`) để Soi 3D luôn thấy cảnh.
- Mô phỏng 3D (`tools/studio_drive.py`, `tools/studio_ui/drive/*`) chỉ mở khi đã có nhãn: có đáp án, có bài đã chấm, hoặc có kết quả đồng thuận.

### 5.3 Trang "Tạo & duyệt đáp án"

Hai mục menu cũ ("Đáp án đồng thuận" và "Kiểm tra & phê duyệt") đã gộp thành **một trang**, không còn 3D trong trang này:

1. **Thanh 4 bước:** Thu bài vẽ → Gộp đáp án → Kiểm từng vật → Phê duyệt.
2. **Bảng cảnh:** chỉ liệt kê **dữ liệu trắng** (nuScenes không cần duyệt). Mỗi cảnh hiện một trạng thái: Chưa gộp / Chờ kiểm / Đã trả lại / Đã duyệt vN / DEMO.
3. **Nạp bài và gộp:**
   - Chấm **không cần đáp án**: 50% hợp lý vật lý + 50% khớp với người khác, và loại bài chép.
   - Gộp đáp án: vật được đa số vẽ thì vào đáp án, vị trí lấy trung vị.
   - Code gộp: `converter/consensus_gt.py`.
4. Mở trang ra **không hiện sẵn dữ liệu**. Phải bấm "Mở lần gộp gần nhất", hoặc vừa gộp xong, thì kết quả mới hiện.

File chính: `tools/studio_ui/index.html` (khối `#t-consensus`), `tools/studio_ui/review.js` (hàng đợi duyệt, bảng cảnh), `tools/studio_ui/app.js` (`renderConsensusGt`, `setConsensusStep`), `tools/studio_review.py` (lưu và phê duyệt hồ sơ).

### 5.4 Thẻ từng vật

- Backend: `tools/studio_cards.py`.
  - `build_cards` dựng thẻ, `CardDecisions` lưu quyết định, `CardEdits`, `clean_edit` và `apply_edits` xử lý sửa tay.
  - Endpoint: `GET /api/consensus/cards?review=<id>`, `POST /api/consensus/card_decision`, `POST /api/consensus/card_edit`, `POST /api/consensus/apply_edits`.
- Frontend: `tools/studio_ui/cards.js`, kiểu ở `tools/studio_ui/review.css`.
- **Mỗi vật một thẻ cho cả cảnh**, lấy ở khung mà các bài lệch nhau nhiều nhất. Thẻ gồm:
  - ảnh camera cắt sát vật, cùng 3 góc LiDAR: trên, hông, trước;
  - hộp đồng thuận màu trắng đậm, mỗi người vẽ một màu;
  - bảng so chỉ đánh dấu chỗ lệch (lệch hướng, dài/ngắn hơn, đáy cao/thấp hơn, không vẽ).
- Khung nào chỉ vài người vẽ một vật **đã có trong đáp án** thì được ghép vào thẻ của vật đó. Những vật chỉ ít người vẽ thì gom xuyên khung bằng union-find.
- Phím tắt: J/K chuyển vật, A là Đạt, S là ghi lỗi.

### 5.5 Giảm duyệt tay

- **Tự duyệt** chạy ở phía client, các ngưỡng chỉnh được và lưu trong `localStorage` (`m43_auto_review`).
  - Một vật được tự "Đạt" khi đa số người vẽ khớp nhau (tâm lệch < 0,3 m, kích thước lệch < 10%, hướng lệch < 10°), vật không ở mức lệch nhiều, và hộp có ≥ 5 điểm LiDAR.
  - Hộp **chỉ 1 người vẽ** (trên tổng số ≥ 3 người) được tự bỏ qua.
- **Kiểm ngẫu nhiên 5%** số vật tự duyệt, chọn theo hash cố định nên lần nào mở cũng ra cùng các mẫu. Nếu một mẫu bị đánh cần sửa hoặc phải sửa tay thì **tự duyệt tắt hẳn** và mọi vật quay về duyệt tay.
- Trên cảnh DEMO PandaSet ps_001, số vật cần xem giảm từ 161 xuống khoảng 56.

### 5.6 Giảng viên sửa tay

- **Kéo trực tiếp trên 3 hình LiDAR:**
  - kéo thân hộp để dời;
  - kéo ô vuông giữa cạnh để đổi dài, rộng, cao (cạnh đối diện đứng yên);
  - kéo núm tròn ở đầu xe, hoặc lăn chuột trên hình "Từ trên", để xoay.
  - Ngoài ra có thể gõ số và đổi loại vật.
- Các nút khác:
  - **Lấy hộp này** đặt đáp án theo hộp của một người vẽ.
  - **Xoá** bỏ vật khỏi đáp án ở mọi khung.
  - **Thêm theo hộp này** đưa vật ít người vẽ vào đáp án.
  - **Hoàn tác**: mọi chỗ sửa đều ghi lịch sử nên hoàn tác được.
- Chỗ sửa **áp cho mọi khung của vật**: kích thước và loại vật giữ nguyên, độ dời và độ xoay tính theo hướng của hộp ở từng khung.
- **Lưu bản đã sửa** tạo một **hồ sơ chờ duyệt mới**, gồm bản gộp gốc cộng các chỗ sửa (`_apply_card_edits` trong `tools/m43_studio.py`). Sau đó phê duyệt bản đó như bình thường.
  - Bản mới luôn áp chỗ sửa lên **bản gộp gốc** (`base_zip_url`), nên không bị áp chồng hai lần.
- Khi phê duyệt:
  - đáp án thành **phiên bản vN** của cảnh;
  - cảnh xuất hiện trong thanh chọn bộ đề, gồm gói học viên (`<cảnh>_student.zip`, không nhãn) và gói giảng viên (`<cảnh>_teacher.zip`, là đáp án đã duyệt);
  - cảnh chưa duyệt và bản DEMO không lộ ra.

### 5.7 Luồng tổng thể của bộ đề không có GT sẵn

```
1 Nạp dữ liệu trắng (LiDAR + 6 camera)
→ 2 Giao cùng 1 cảnh cho ≥ 3 người vẽ độc lập (CVAT), thu tệp .zip
→ 3 Studio chấm KHÔNG cần đáp án (vật lý + khớp nhau, loại bài chép)
→ 4 Gộp bài tốt nhất → đáp án ứng viên
→ 5 Chia từng vật: Tự duyệt (khớp, hoặc chỉ 1 người vẽ; có 5% mẫu kiểm) | Cần xem
→ 6 Giảng viên xem thẻ: Đạt | Sửa tay (→ lưu bản mới) | Trả lại người vẽ (→ quay lại bước 2)
→ 7 Phê duyệt → đáp án chính vN
→ 8 Vào thanh chọn bộ đề → giao bài học viên → chấm CÓ đáp án
(nuScenes có đáp án gốc → vào thẳng bước 8)
```

### 5.8 Nút "Ôm sát điểm LiDAR" (đã làm, mục 6.1 cũ)

- Nút **Ôm sát LiDAR** trên thẻ và **Ôm sát điểm LiDAR** trong bộ sửa hộp. Endpoint `POST /api/consensus/card_fit`; tính toán ở `gather_fit_points`, `fit_box` trong `tools/studio_cards.py`. Phép tính hình học trên số đo, **không dùng AI**.
- Gom điểm của vật qua tối đa 30 khung, đổi về hệ của hộp ở từng khung. Bỏ điểm nằm trong hộp đáp án của **vật khác** ở cùng khung (vd hai người đi bộ đứng sát nhau).
- Đáy đặt lên mặt đất đo quanh vật (khớp mặt phẳng lớp điểm thấp, bỏ giá trị vô lý). Đỉnh lấy điểm cao thứ k (tia trên cao thưa). Giữ nguyên hướng xe.
- Dùng hướng tới cảm biến: mặt thấy được áp vào điểm, mặt bị khuất giữ chỗ cũ. Phần dưới bị che, hoặc vật xa ít điểm, thì giữ đỉnh cũ. Dưới 10 điểm thì báo lỗi, không đoán.
- Kết quả chỉ **điền sẵn vào bộ sửa** kèm ghi chú; 3 hình hiện đúng các điểm đã dùng. Giảng viên vẫn phải bấm "Lưu chỗ sửa".
- Trên `vf_mau15` (169 vật): 166 vật ôm được, 3 vật quá ít điểm. **Giới hạn:** vật đứng sát một vật **chưa có hộp** trong đáp án vẫn bị gom điểm của vật đó (vd người đứng sau xe đạp không có hộp); giảng viên thấy trên ảnh camera và sửa tay.

### 5.9 Ảnh camera trên thẻ hiện hộp sau khi sửa (đã làm, mục đầu của 6.5 cũ)

- Server gắn vào mỗi thẻ ma trận chiếu `P = K·[R|t]` của camera đang hiện (từ `calib/<cảnh>.json`) và vị trí hộp mốc ở khung đó (`_attach_card_cameras` trong `tools/m43_studio.py`).
- Trình duyệt tự chiếu hộp đang sửa, đã lưu, hoặc vừa "Ôm sát" lên ảnh (`camPoly` trong `cards.js`), cập nhật ngay khi kéo. Hộp mới màu vàng, hộp cũ nét đứt trắng, vật bị xoá nét đứt đỏ.
- Cảnh không có `calib/<cảnh>.json` thì ảnh giữ hộp cũ và chú thích ghi rõ lý do.

### 5.10 Phân công gán nhãn trên CVAT (khối "Phân công gán nhãn trên CVAT" ở trang Tạo & duyệt đáp án)

- Chọn **nhiều người** một lượt: tìm theo username/họ tên; mặc định chỉ hiện học viên (vai trò `worker` trong tổ chức CVAT), có ô "Hiện cả giảng viên"; "Chọn tất cả học viên" không bao giờ tự chọn giảng viên và bỏ qua người đã có task.
- Khi mở khối này, Studio đọc trước ai đã có task của cảnh (`/api/cvat/label_tasks`): nhãn "Đã có #id" hoặc "Task rỗng #id"; ô "Ẩn người đã có task".
- Mỗi người một task riêng tên `M43-QA-<bộ đề>-<cảnh>-<username>`, giao lần lượt có tiến trình. Người đã có task thì bỏ qua; task trùng tên nhưng rỗng thì báo lỗi rõ. Có nút "Giao lại cho N người bị lỗi".
- Tải dữ liệu lên CVAT lỗi thì **báo lỗi và xoá task vừa tạo** (`_create_loaded_task`, dùng chung cho cả tab Giao bài). Trước đây lỗi tải lên bị nuốt và Studio vẫn báo thành công. CVAT còn đang xử lý gói lớn sau 120 giây thì vẫn tính là đã giao, có ghi chú "đang xử lý".
- Cần kết nối CVAT bằng **tổ chức**. **Chưa thử với CVAT thật có tổ chức**, mới thử bằng CVAT giả trong test và trên trình duyệt.

### 5.11 Phần duyệt làm thêm ngày 15/12/2026 (mục 6.3, 6.4 và phần còn lại của 6.5 cũ)

- **Chỉ sửa khung này.** Trong bộ sửa hộp của vật có ở nhiều khung có ô "Chỉ sửa khung này (frame_X)". Tích ô thì chỗ sửa chỉ áp cho khung đang xem, khung khác giữ nguyên; có thêm nút "Xoá hộp ở khung này". Chỗ sửa lưu trường `frame` (`clean_edit`, `apply_edits` trong `tools/studio_cards.py`). Chưa có đặt mốc ở vài khung rồi nội suy.
- **Dời, xoay vật ít người vẽ.** Sau khi bấm "Thêm theo hộp này", thẻ có nút "Dời, xoay hộp" (kéo trên 3 hình hoặc gõ số). Độ dời/xoay tính theo hướng hộp của người được chọn và áp cho mọi khung người đó vẽ (chỗ sửa `op: add` có thêm `off`).
- **Hồ sơ tự duyệt khi phê duyệt.** Khi bấm Phê duyệt, trình duyệt gửi ngưỡng tự duyệt đang dùng, danh sách vật tự duyệt và mẫu kiểm ngẫu nhiên (`consensusAudit` trong `cards.js`). Máy chủ chỉ nhận mã thẻ có thật, tự đếm số vật đạt / cần sửa / sửa tay (`clean_audit`), rồi lưu vào hồ sơ duyệt (trường `audit` trong `reviews/index.json`). Bản đã duyệt hiện dòng "Hồ sơ duyệt".
- **Trả lại đúng chỗ sai.** Khi trả lại, máy chủ lưu danh sách vật đánh "cần sửa" mà giảng viên chưa tự sửa, kèm lỗi của từng người vẽ (`return_fixes`, trường `fixes`). Bản bị trả lại hiện **phiếu sửa riêng cho từng người vẽ** (vật, khung, lỗi, ghi chú của giảng viên) và nút "Sao chép phiếu". Chưa gửi kèm ảnh thẻ.
- **Gộp lại chỉ duyệt vật đã đổi.** Gộp lại một cảnh mà lần gần nhất bị trả lại thì bản mới nhớ `prev_review`. Lần đầu mở thẻ, Studio ghép từng vật với lần trước (`match_tracks`: cùng loại, tâm gần nhau ở đa số khung chung, chịu được mã theo dõi đổi số; vật ít người vẽ ghép theo khung, loại và tâm), lưu ở `card_reviews/<id>.carry.json`:
  - vật lần trước "Đạt" và hộp không đổi → giữ "Đạt" (nhãn "cũ"), không nằm trong "Cần xem", bấm Hoàn tác thì xem lại được;
  - vật lần trước cần sửa → luôn phải xem lại, thẻ ghi lý do cũ và hộp đã đổi hay chưa;
  - vật đã đổi hoặc mới → duyệt như thường.
  Chỗ sửa tay của lần trước **không** tự mang sang.
- **Lọc & duyệt hàng loạt.** Khối "Lọc & duyệt hàng loạt" trên danh sách vật: lọc theo loại vật, kiểu lệch (lệch hướng, dài/ngắn, rộng/hẹp, cao/thấp, tâm, đáy, sai loại, có người không vẽ, ít người vẽ) và người vẽ. Danh sách chỉ còn các vật khớp. Với các vật cần xem **chưa duyệt** khớp bộ lọc: "Đạt N vật", "Trả lại N vật" (một ghi chú chung), "Lấy hộp của X → Áp cho N vật" (vật ít người vẽ thì thêm theo hộp của X). Có hộp xác nhận; mỗi vật vẫn hoàn tác riêng. Endpoint `POST /api/consensus/card_batch` (`set_many` của `CardDecisions`, `CardEdits`).
- **Đã kiểm trên trình duyệt** (cảnh DEMO `vf_mau15`, `scene_0103`): lọc lệch hướng ra 23/77 vật, "Lấy hộp của Nguoi_ve_1_Gioi" áp cho 22 vật; chỉ sửa khung này; dời 30 cm, xoay 15° một vật ít người vẽ; phiếu sửa và hồ sơ duyệt hiển thị đúng (dựng bằng hồ sơ giả phía trình duyệt). **Chưa thử** phê duyệt, trả lại rồi gộp lại trên dữ liệu thật, vì cảnh DEMO không phê duyệt hay trả lại được; phần máy chủ có test ở `test_review_flow.py`.

---

## 6. Hướng làm tiếp cho phần duyệt (đề xuất, xếp theo thứ tự nên làm)

### 6.1 Nút "Ôm sát điểm LiDAR": **đã làm**, xem 5.8.

### 6.2 AI chỉ ở bước giảng viên duyệt (tuỳ chọn, cần chủ dự án đồng ý nới quy tắc)

- Người vẽ **không bao giờ** thấy hộp AI. Hộp AI **không được tính phiếu** và **không tự vào đáp án**.
- AI chỉ dùng để **gắn cờ**:
  - AI thấy vật mà không ai vẽ thì đưa vật đó vào "Cần xem".
  - Đáp án lệch nhiều so với AI thì bỏ vật đó khỏi diện tự duyệt.
- Trên thẻ có **lớp gợi ý AI**, mặc định tắt, màu riêng, kèm nút "Lấy hộp AI". Lịch sử phải ghi rõ "sửa theo gợi ý AI".
- **Mô hình:** một mô hình nhận dạng 3D trên LiDAR, ví dụ CenterPoint hoặc PointPillars (OpenPCDet / MMDetection3D), học sẵn trên nuScenes.
- **Deploy:**
  - PyTorch và mô hình chiếm khoảng 2–4 GB, chạy cần thêm vài GB RAM. Trên VPS không có GPU, mỗi khung mất vài giây (đây là ước lượng, chưa đo).
  - **Chạy một lần cho cả cảnh ngay sau khi gộp**, như một việc chạy nền, rồi lưu kết quả (ví dụ `studio_state/ai_hints/<review_id>.json`). Không chạy theo từng lần bấm.
  - Cách gọn nhất là chạy trên máy có GPU rồi tải kết quả lên, hoặc dựng một tiến trình chạy AI riêng, để Studio vẫn nhẹ.
  - AI hỏng hoặc chưa chạy thì việc duyệt vẫn bình thường.

### 6.3 Trả lại đúng chỗ sai: **đã làm**, xem 5.11. Còn lại: gửi kèm ảnh thẻ trong phiếu sửa; gửi phiếu thẳng qua CVAT (ghi chú vào job của từng người).

### 6.4 Duyệt hàng loạt: **đã làm**, xem 5.11.

### 6.5 Giới hạn hiện tại nên khắc phục

- ~~Ảnh camera trên thẻ vẫn hiện hộp trước khi sửa.~~ **Đã làm**, xem 5.9.
- ~~Chỗ sửa áp cùng một độ dời cho mọi khung.~~ **Đã có "Chỉ sửa khung này"**, xem 5.11. Còn lại: đặt mốc ở vài khung rồi nội suy; xem và sửa được các khung khác ngay trên thẻ (thẻ hiện chỉ một khung).
- ~~Tự duyệt chưa được lưu vào hồ sơ khi phê duyệt.~~ **Đã làm**, xem 5.11.
- ~~Với vật ít người vẽ, chưa dời hay xoay được hộp trước khi thêm vào đáp án.~~ **Đã làm**, xem 5.11.
- Gộp lại sau khi trả lại không mang theo chỗ sửa tay của lần trước; giảng viên phải sửa lại nếu cần.

---

## 7. Việc khác có thể làm (hỏi chủ dự án trước)

- Mở PR từ `feat/consensus-gt` vào `main`, rồi deploy lên VPS.
- Phần Mô phỏng 3D có bản viết lại dựng cảnh v4 (`converter/adapters/scene_reconstructor.py`, `tools/studio_ui/drive/env.js`). Ghi chú gốc ở `HANDOFF_3D_CONSENSUS_SPLIT.md`; phần này **chưa được kiểm kỹ trên trình duyệt**, cần thử lại trước khi deploy.
- Đóng gói thêm các sequence 03–05 của Data-VF. Dựng thêm cảnh PandaSet có bài vẽ **thật** để chạy luồng phê duyệt thật từ đầu đến cuối.
- Thêm nút bật/tắt lớp điểm LiDAR trong Mô phỏng 3D cho máy yếu.


### 7.1 Đề xuất chờ duyệt: Nhập dữ liệu nguồn bằng ZIP (chờ Lead Quốc Anh duyệt)

Trạng thái: **ĐỀ XUẤT, CHƯA LÀM.** Ngày ghi: 15/12/2026. Người ghi: trinhht.

Sửa ngày 15/12/2026: bản trước ghi sai rằng repo chưa có bộ dựng bộ đề nhiều camera. Thực tế đã có `converter/adapters/multicam_adapter.py`, chỉ chưa được đưa lên giao diện. Mục 7.1.1, 7.1.2.1 và 7.1.3 đã sửa theo đúng hiện trạng.

#### 7.1.1 Vấn đề

Ô "Dữ liệu nguồn" ở trang Tạo & duyệt đáp án chỉ liệt kê các thư mục có sẵn trong `data_pack/packs/` trên máy chạy Studio. Thư mục này không có trong repo vì bị `.gitignore` loại ra. Giảng viên không tự thêm dữ liệu từ máy mình được.

Có hai cách thêm dữ liệu, cả hai đều không hợp với giảng viên:

- **Tab "Quản lý bộ đề"** (quét, rồi đóng gói): giảng viên phải gõ đường dẫn thư mục **trên máy chủ**. Khi Studio chạy trên VPS thì giảng viên không đưa file lên được.
- **Chép thư mục vào `data_pack/packs/`**: chỉ người quản trị máy chủ làm được.

Ngoài ra, trên giao diện chỉ có 3 bộ chuyển đổi: nuScenes, KITTI và dữ liệu tự có (`converter/adapters/custom_pcd_adapter.py`). Bộ chuyển đổi dữ liệu tự có chỉ đọc file LiDAR và ảnh, **bỏ qua thông số camera và vị trí xe**. Vì vậy:

- hộp vẽ không chiếu được lên camera;
- các khung hình không nối liền theo không gian.

Repo **đã có sẵn** phần dựng bộ đề nhiều camera đầy đủ, nhưng **chưa nối vào giao diện**:

- `converter/adapters/multicam_adapter.py` (`build_multicam_pack`): đọc hiệu chuẩn camera, khử méo ống kính, tự đặt tên camera theo hướng nhìn thật, xuất gói học viên và `calib/<cảnh>.json`.
- `converter/adapters/lidar_geometry.py`: tính hành trình xe bằng ICP và mặt đường từ chính LiDAR (`write_scene_geometry`), dựng đám điểm tô màu và nền tĩnh (`write_scene_cloud`, `write_scene_static`).

Bộ `He_thong_DataVF_6Cam` dựng bằng `converter/make_vf_demo.py`. Bộ thử `DataVF_6Cam_thu` dựng bằng một script thử ngắn chỉ gọi lại các hàm trên. Muốn dựng bộ mới hiện phải chạy Python trên máy chủ.

#### 7.1.2 Đề xuất

Thêm chức năng **"Nhập dữ liệu"**. Giảng viên tải lên một file ZIP, Studio **kiểm tra và báo thiếu** trước khi tạo bộ đề.

##### 7.1.2.1 Định dạng ZIP chuẩn (một ZIP = một cảnh)

Studio sẽ có trang hướng dẫn và một ZIP mẫu để giảng viên tải về. Định dạng bám theo đầu vào mà `multicam_adapter.py` đang nhận, để dùng lại code có sẵn:

| Mục | Bắt buộc? | Nếu thiếu |
|---|---|---|
| `lidar/<mốc thời gian>.bin` (float32 x y z intensity, mỗi khung một file) | **Bắt buộc** | Không tạo được bộ đề |
| `scene.json`: tên cảnh, đơn vị (m), số khung/giây | **Bắt buộc** | Không tạo được bộ đề |
| `calib.json`: `{"calib": {"<cam>": {"cam_to_velo": 4×4, "cam_intrinsic": 3×3, "distortion": [...]}}}` (`distortion` tuỳ chọn) | Bắt buộc **nếu có ảnh** | Chỉ xem được điểm LiDAR, không chiếu hộp lên camera |
| `cameras/<cam>/<mốc thời gian>.jpg` (cùng mốc với LiDAR) | Tuỳ chọn | Không có ảnh đối chiếu |
| `poses.json`: vị trí xe đo sẵn ở từng khung | Tuỳ chọn | Studio tự tính hành trình xe từ LiDAR bằng ICP (`lidar_geometry.py`, đã có). Có số đo sẵn thì chính xác hơn, nhất là đoạn đường ít vật mốc |

##### 7.1.2.2 Kiểm tra trước khi tạo bộ đề

Sau khi tải lên, Studio hiện bảng báo cáo chia ba mức:

- **Lỗi chặn:** không có LiDAR, file hỏng, sai đơn vị, ZIP chứa đường dẫn nguy hiểm, quá dung lượng.
- **Cảnh báo:** thiếu vị trí xe, thiếu ảnh ở một số khung, số camera khai báo trong `calib.json` khác số thư mục ảnh.
- **Thông tin:** số khung, số camera, dung lượng.

Nút "Tạo bộ đề" chỉ bật khi không còn lỗi chặn. Giảng viên có thể đánh dấu bộ đề là DEMO.

##### 7.1.2.3 Giữ đúng quy tắc dự án

- **Nhãn có sẵn trong file nhập thì bỏ qua và báo lại, không dùng làm đáp án.** Lý do: quy tắc "Không dùng AI gán nhãn sẵn"; đáp án chỉ lấy từ bài vẽ đồng thuận đã được duyệt.
- Chỉ giảng viên được nhập.
- Khi giải nén, Studio kiểm tra ZIP an toàn, có giới hạn dung lượng, và ghi thẳng ra đĩa.
- Không mở thêm đường dẫn nào trong `/files/`.
- Không đổi logic chấm điểm, cách gộp đáp án và cách tính điểm.
- Không đụng bộ đề chính thức T19.

#### 7.1.3 Thứ tự làm (sau khi được duyệt)

1. Đưa bộ dựng bộ đề nhiều camera **đã có** (`multicam_adapter.build_multicam_pack`, rồi `write_scene_geometry`, `write_scene_cloud`, `write_scene_static`) lên tab "Quản lý bộ đề" như một lựa chọn thứ tư, chạy với thư mục trên máy chủ. Phần tính toán đã có, việc chính là nối vào giao diện, báo tiến trình và kiểm thử.
2. Viết trang quy định định dạng, ZIP mẫu và bước kiểm tra báo thiếu. Bước này chỉ kiểm tra, chưa tạo bộ đề.
3. Làm phần tải lên và tạo bộ đề. Thử trên dữ liệu Data-VF thật.

#### 7.1.4 Cần Lead chốt

1. **Giới hạn dung lượng một lần tải:** đề xuất tối đa 2 GB. Gói `vf_s01` đã nén là 143 MB; dữ liệu gốc lớn hơn nhiều.
2. **Định dạng:** chỉ nhận định dạng chuẩn ở mục 7.1.2.1 (đề xuất làm trước), hay đọc thẳng định dạng gốc của Data-VF và PandaSet?
3. **Chế độ:** bật chức năng nhập ở Core Mode (chế độ mặc định) hay chỉ bật ở Full Mode?
4. Đồng ý để thành viên bắt đầu làm từ bước 1 trên nhánh `feat/review-lidar-fit`.

---

## 8. Cách làm việc với chủ dự án (anh Quốc Anh)

- Trao đổi bằng tiếng Việt, ngắn gọn, nói kết quả trước.
- Anh hỏi ý kiến thì chỉ trả lời; chỉ làm khi anh nói "làm".
- Push, merge, PR, deploy: luôn hỏi trước.
- Sau mỗi thay đổi giao diện: kiểm tra thật trên trình duyệt (kéo chuột thật, chụp ảnh), không chỉ chạy test.
