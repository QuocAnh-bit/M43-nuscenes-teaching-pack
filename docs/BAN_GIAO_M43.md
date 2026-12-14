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
| Nhánh đang làm | `feat/consensus-gt` (đã push lên GitHub, **chưa merge vào `main`**) |
| Bản sao lưu đã push | nhánh `backup/pre-consensus-20261214`, tag `v-bao-ve-20261213` |
| Chạy Studio | `python tools\m43_studio.py --port 8765 --no-browser`, rồi mở http://127.0.0.1:8765 |
| Python có pandas (PandaSet) | chạy bằng `python -P` (không dùng `-I`, vì pandas nằm trong user site-packages) |

- Sửa file `.py` thì phải **khởi động lại server**.
- Sửa UI thì phải **tăng mã cache-bust** (hiện là `20261215-adas11b`). Mã này xuất hiện ở `tools/studio_ui/index.html`, `tools/studio_ui/app.js` (2 chỗ) và `tools/studio_ui/drive/index.html`, và phải trùng nhau ở cả ba file. Lệnh đổi nhanh:
  `sed -i 's/20261215-adas11b/<mã-mới>/g' tools/studio_ui/index.html tools/studio_ui/drive/index.html tools/studio_ui/app.js`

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
| `data_pack/packs/` (Data-VF, PandaSet, CARLA…) | Xin anh copy; hoặc dựng lại: `python -P converter/make_pandaset_demo.py` (tự tải PandaSet từ Hugging Face), `python converter/make_vf_demo.py` (cần thư mục Data-VF gốc) |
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
```

Chạy tất cả một lượt: `for t in qa/studio_tests/test_*.py; do echo "$t: $(python $t 2>&1 | tail -1)"; done`

Test T32 chạy với `--packs data_pack/teacher`. Chạy xong thì khôi phục kết quả: `git checkout qa/t32_grade_student/test_results.json`.

---

## 5. Những gì đã có

### 5.1 Bộ đề và dữ liệu (đã commit)

| Bộ | Nơi lưu | Ghi chú |
|---|---|---|
| nuScenes (T19 chính thức + các bộ bài) | `data_pack/student`, `data_pack/teacher`, `data_pack/packs/*` | Có đáp án gốc, luôn là đề chính |
| Data-VF 6 camera | `data_pack/packs/He_thong_DataVF_6Cam` | Adapter `converter/adapters/multicam_adapter.py`; ảnh được khử méo ống kính; trục LiDAR xoay 180° quanh z; cảnh `vf_mau15` là DEMO (`converter/make_vf_demo.py`) |
| PandaSet 6 camera, 10 khung/giây | `data_pack/packs/He_thong_PandaSet_6Cam` | Adapter `converter/adapters/pandaset_adapter.py`, dựng bằng `converter/make_pandaset_demo.py`; dữ liệu gốc lấy từ mirror Hugging Face `georghess/pandaset` (đọc từng file bằng HTTP Range); giấy phép CC BY 4.0; cảnh ps_001 và ps_002 có bài mẫu nên là DEMO |
| CARLA | bộ thử | Mô phỏng, không phải nuScenes |

- Bộ dữ liệu riêng được nhận ra nhờ file `SOURCE.txt` chứa chữ `own`; tên hiển thị lấy từ `LABEL.txt`.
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

---

## 6. Hướng làm tiếp cho phần duyệt (đề xuất, xếp theo thứ tự nên làm)

### 6.1 Nút "Ôm sát điểm LiDAR" (nên làm trước)

- **Việc cần làm:** thêm vào bộ sửa hộp một nút tính lại hộp cho vừa khít các điểm LiDAR bên trong.
  - Giữ nguyên hướng xe.
  - Đáy kéo xuống chạm mặt đất. Dùng mặt đường trong `*_geometry.json`, hoặc phân vị thấp của z quanh vật.
  - Chiều cao, chiều dài và chiều rộng co theo phân vị 2–98% của điểm trong khung hộp, cộng thêm một khoảng nhỏ.
- **Lý do:** đây là phép tính hình học trên số đo thật, **không phải AI**, nên không vi phạm quy tắc. Nó chạy trong vài mili giây và không cần GPU. Phần lớn thao tác kéo tay của giảng viên sẽ được thay bằng một cú bấm.
- **Chỗ làm:**
  - Điểm của thẻ đã nằm sẵn trong hệ toạ độ của vật (`card.pts`, đơn vị cm) nên làm được ngay ở `cards.js`, trong `editorHtml` và `bindDetail`.
  - Nên gộp nhiều khung của cùng vật để đủ điểm. Việc này cần thêm API phía server dùng `points_from_student_zip` cùng hộp đáp án ở từng khung.
- Kết quả bấm nút chỉ **điền sẵn vào bộ sửa**. Giảng viên vẫn phải bấm "Lưu chỗ sửa".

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

### 6.3 Trả lại đúng chỗ sai

- Hiện nay "Trả lại" gửi một ghi chú chung, và sau khi gộp lại thì phải duyệt lại cả cảnh.
- Hướng làm:
  - Lưu danh sách vật cần sửa kèm khung và lý do, gửi cho từng người vẽ (có thể kèm ảnh thẻ).
  - Khi họ nộp lại, Studio gộp lại rồi **so với hồ sơ trước**, chỉ đưa lên "Cần xem" những vật đã thay đổi hoặc trước đó bị đánh cần sửa.
  - Các vật đã "Đạt" mà không đổi thì giữ quyết định cũ.

### 6.4 Duyệt hàng loạt

- Chọn nhiều thẻ theo bộ lọc (cùng kiểu lệch, cùng người vẽ ẩu, cùng loại vật) rồi áp một quyết định, hoặc áp "Lấy hộp của người X" cho cả nhóm.

### 6.5 Giới hạn hiện tại nên khắc phục

- Ảnh camera trên thẻ vẫn hiện **hộp trước khi sửa**. Cần chiếu lại hộp mới bằng hiệu chuẩn `calib/<cảnh>.json`, xem `_project_boxes_for_cam` trong `tools/m43_studio.py`.
- Chỗ sửa áp **cùng một độ dời cho mọi khung**. Nên có tuỳ chọn "chỉ sửa khung này", hoặc cho đặt mốc ở vài khung rồi nội suy.
- Tự duyệt chưa được **lưu vào hồ sơ khi phê duyệt**. Nên ghi các ngưỡng đã dùng, số vật tự duyệt và các mẫu đã kiểm, để sau này truy được.
- Với vật ít người vẽ, hiện chỉ đổi được kích thước hoặc loại. Chưa dời hay xoay được hộp đó trước khi thêm vào đáp án.

---

## 7. Việc khác có thể làm (hỏi chủ dự án trước)

- Mở PR từ `feat/consensus-gt` vào `main`, rồi deploy lên VPS.
- Phần Mô phỏng 3D có bản viết lại dựng cảnh v4 (`converter/adapters/scene_reconstructor.py`, `tools/studio_ui/drive/env.js`). Ghi chú gốc ở `HANDOFF_3D_CONSENSUS_SPLIT.md`; phần này **chưa được kiểm kỹ trên trình duyệt**, cần thử lại trước khi deploy.
- Đóng gói thêm các sequence 03–05 của Data-VF. Dựng thêm cảnh PandaSet có bài vẽ **thật** để chạy luồng phê duyệt thật từ đầu đến cuối.
- Thêm nút bật/tắt lớp điểm LiDAR trong Mô phỏng 3D cho máy yếu.

---

## 8. Cách làm việc với chủ dự án (anh Quốc Anh)

- Trao đổi bằng tiếng Việt, ngắn gọn, nói kết quả trước.
- Anh hỏi ý kiến thì chỉ trả lời; chỉ làm khi anh nói "làm".
- Push, merge, PR, deploy: luôn hỏi trước.
- Sau mỗi thay đổi giao diện: kiểm tra thật trên trình duyệt (kéo chuột thật, chụp ảnh), không chỉ chạy test.
