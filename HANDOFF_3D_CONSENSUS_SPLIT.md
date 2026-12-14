# HANDOFF — Tách Bàn so sánh Đồng thuận khỏi Soi 3D + Sửa map 3D xấu/giật

Repo: `C:\Users\ADMIN\.gemini\antigravity\scratch\M43-nuscenes-teaching-pack` · Branch `feat/consensus-gt` · Studio `http://127.0.0.1:8765`
Cập nhật: 2026-12-15 00:42 (+07)

## Yêu cầu gốc của người dùng
> "thiết kế tách thế nào cho phần so sánh đồng thuận tách riêng ra so với phần soi 3d một cách hợp lý mượt nhất, hiện tại khi tôi ấn play ảnh dựng 3d rất xấu và rất giật, map k hoàn chỉnh"

## Nguyên nhân đã chẩn đoán
1. **Lẫn UX:** Nút "Hành trình 3D" trong `t-consensus` gọi `openDrive()` → nhảy sang tab `t-viewer` (Soi 3D chấm bài), mất ngữ cảnh phê duyệt.
2. **Giật:** `vf_mau15` là 15 khung RỜI (`localOnly`, 0.5 s/khung). Khi Play, `ensureFrameEnv()` dựng lại geometry mới trên main thread mỗi 0.5 s; shadow map 2048 render lại mỗi frame; `#boxLabels` tạo/xóa DOM mỗi frame; `photo()` decode 6 ảnh + animation zoom mỗi lần đổi khung.
3. **Map xấu/thủng:** road grid chỉ tam giác hóa ô có điểm LiDAR (lỗ do vòng quét + bóng xe); công trình là khối Lego trục thẳng + texture cửa sổ hoạt hình, có khối nằm sát/đè xe.

## ĐÃ XONG (chưa kiểm thử trên trình duyệt)
| File | Thay đổi |
|---|---|
| `converter/adapters/scene_reconstructor.py` | **Viết lại v4** (`_CACHE_VER="v4"`). Đầu ra mới mỗi slice: `roadPolys` (polygon đường đã làm mượt Chaikin, lấp lỗ <48 m², đóng khe vòng quét ~6 m, chặn bởi barrier thật), `terrain` (lưới 1.6 m: `y_cm` + `rgb` base64), `structures` 11 phần tử `[x,z,w,d,y0,h,yaw,r,g,b,kind]` xoay theo `minAreaRect`, cách đường ≥1.45 m, lọc bỏ điểm trong mọi hộp nhãn. `py_compile` OK. **Format cũ (`roadGrid`, `curbs`) không còn.** |
| `tools/studio_ui/drive/env.js` | **Viết lại v4**: đọc `roadPolys`+`terrain` → mesh đường liền (ShapeGeometry chia nhỏ theo địa hình, nội suy bilinear), bó vỉa/vỉa hè ribbon gộp 1 draw call, nhà xoay theo yaw + mái, cây 2 khối cầu mềm, kiểm tra OBB không đè xe. Vẫn đọc được structures 10 phần tử cũ. |
| `tools/studio_ui/drive/drive.js` | `shadowMap.autoUpdate=false` + `shadowDirty` (cập nhật khi mặt trời dịch ≥3 m / đổi khung / 80 ms lúc play), shadow 1536; dựng nền khung rời **trước** bằng `scheduleWarmDiscreteFrames()` (giữ tới 42 khung, không evict giữa chừng); tái dùng env/road khi đổi lớp cùng cảnh (`envSceneKey`, `roadCache.sceneKey`); `#boxLabels` dùng pool 18 div + `translate3d`. |
| `tools/studio_ui/drive/player.js` | Ảnh thumbnail giữ `<img>` cố định (chỉ đổi `src`), prefetch 5 khung kế tiếp có throttle, canvas camera 640×360 (1280 khi phóng to), bỏ zoom animation khi đang play; khung rời phát 0.25× (≈2 s/khung) và hiện "Khung i / N"; không tự Play khung rời; idle repaint giới hạn ~18 fps; `resetSceneState()` + message mới `m43-drive-switch` (đổi lớp không nạp lại iframe) và `m43-consensus-preset` (`{viewMode,camMode}`); đồng thuận mặc định mở chế độ `inspect`/`compare`; `d.embeddedConsensus` ẩn nút Quay lại. |
| `tools/studio_ui/drive/index.html` | `.boxTag` dùng transform; canvas `#focus` 640×360. |
| `tools/studio_ui/index.html` | `#t-consensus` đã tái cấu trúc: subtabs `#stConsBuild` / `#stConsInspect`; `#consensusBuildPane` (gộp bài + `#cgResult` + công cụ cũ); `#consensusInspectPane` **hidden** chứa `#reviewQueue` + `#consensusCompareDeck` (pills `#consensusScenePills`, `#consensusPills`, preset `setConsensusPreset('3d'|'bev'|'lidar')`, stage `#consensusStage`, overlay `#consensusOverlay`, `#consensusStageMsg`). |

## ⚠️ ĐANG DỞ — TRẠNG THÁI HIỆN TẠI BỊ HỎNG GIAO DIỆN
`app.js` **chưa có một dòng nào** xử lý các ID mới (grep = 0). Hệ quả:
- `#reviewQueue` (nút Phê duyệt/Trả lại) đang nằm trong pane `hidden` → **không thấy được**.
- `setConsensusPreset` chưa định nghĩa → bấm preset lỗi JS.
- Chưa có CSS cho `.cc-deck`, `.cc-toolbar`, `.cc-row`, `.cc-pills`, `#consensusStage`, `#consensusOverlay`.
- JS chưa được kiểm tra cú pháp (máy không có `node`) → cần mở trình duyệt xem Console.
- Studio đang chạy (task cũ) vẫn dùng code Python v3 → **phải restart**.

Nếu muốn quay về nhanh trạng thái chạy được: hoàn tác riêng khối `#t-consensus` trong `index.html` (đưa `#reviewQueue` ra ngoài, bỏ `hidden`), phần 3D v4 vẫn giữ được.

## VIỆC CÒN LẠI (theo thứ tự)
1. **`app.js` — `openTab`**: `t-review` hiện bị map sang `t-consensus`. Đổi thành: `t-consensus` → hiện `#consensusBuildPane`, ẩn `#consensusInspectPane`; `t-review` → ngược lại, active subtab tương ứng, đổi tiêu đề `#consensusHeroTitle`. Không gọi `closeDrive()`/`resetViewer()` phá iframe đồng thuận.
2. **Iframe đồng thuận riêng** (`openConsensusInspector(diffId, fid, issue)`): fetch `/api/drive` `{id}` → tạo `<iframe src="/ui/drive/index.html?v=...">` trong `#consensusStage`, gửi `{type:'m43-drive', drive:{...d.drive, embeddedConsensus:true}}`. Lần đổi lớp sau dùng `postMessage({type:'m43-drive-switch', drive})` lên iframe đã có. Nghe `m43-ready` để ẩn `#consensusOverlay`, `m43-error` để báo lỗi. **Không** đụng `ACTIVE_DIFF`/`vData`/`t-viewer`.
3. **`review.js` (file Codex — sửa tối thiểu)**: nút `data-view="3d"` → gọi `openConsensusInspector` thay `openDrive`; nút "BEV & camera" có thể giữ `openVisualDiff` hoặc đổi thành preset `bev`. Sau `showQueue()` dựng pills từ danh sách `targets` (overview / reference / từng người vẽ / cờ) vào `#consensusPills`; scene pills từ `records`. `reviewQueueFocus` và `reviewAfterRun` → `openTab('t-review')`.
4. **`app.js`**: định nghĩa `window.setConsensusPreset(p)` → toggle `.cc-preset.active` và `postMessage({type:'m43-consensus-preset', viewMode: p==='lidar'?'lidar':'inspect', camMode: p==='bev'?'top':'overview'})`. `driveButton()` trong bảng điểm đồng thuận (`renderConsensusGt`) cũng nên mở inspector thay vì `openDrive`.
5. **CSS** (thêm vào `review.css`): `#consensusStage{position:relative;height:max(560px,calc(100dvh - var(--topbar-h) - 220px));border-radius:var(--r-md);overflow:hidden}`, iframe 100%, overlay giống `#driveOverlay`, pills dạng chip.
6. **Cache-bust** đồng bộ 3 file sang `v=20261215-adas4`: `tools/studio_ui/index.html` (style.css, review.css, review.js, app.js), `tools/studio_ui/drive/index.html` (projector.css + 8 script), `tools/studio_ui/app.js` (`frame.src` dòng ~2213 + iframe mới).
7. **Restart Studio**: kill task cũ, chạy `python tools/m43_studio.py --port 8765 --no-browser`. Cache env v3 trong `data_pack/studio_state/env_cache/` tự bỏ qua (key đổi).
8. **122 test**: 7 file `qa/studio_tests/test_*.py` (97) + `python qa/t32_grade_student/test_grade_student.py --packs data_pack/teacher` (25), sau đó `git checkout -- qa/t32_grade_student/test_results.json`.
9. **Kiểm tra trình duyệt + chụp ảnh**: nuScenes `scene_01_easy` (đường bản đồ, không dùng env), Data-VF `vf_seq01` (liên tục — map v4 phải liền, không lỗ, nhà xoay đúng phố), `vf_mau15` (khung rời — Play không giật, đổi khung tức thì), bài học viên có lỗi (Dừng ở lỗi), và luồng Đồng thuận → Bàn so sánh → Phê duyệt không rời tab. Ảnh trước nằm ở `C:\Users\ADMIN\.gemini\antigravity\brain\bfe54399-4fc6-4600-8983-e25dc79e1f33\scratch\before_after\`.

## Quy tắc bắt buộc (giữ nguyên)
Không đổi logic chấm/GT/điểm; không AI auto-label; không ghi đè ZIP chính thức, `MANIFEST.json`, dashboard; không sửa `RULES.md`, `converter/gt_audit.py`; không nới bảo mật; giữ Core Mode; không push/merge/PR/deploy; giữ nguyên thay đổi chưa commit của Codex (`tools/studio_review.py`, `review.js`, `review.css`, 2 test review); toàn bộ UI tiếng Việt; hậu quả lỗi luôn ghi "Mô phỏng minh họa (không phải kết quả đo thực tế)".
