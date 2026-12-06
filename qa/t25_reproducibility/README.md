# T25 — Kiểm tra Tái lập Đóng gói ZIP & Link Chia sẻ Google Drive

- **Ngày kiểm tra:** `06/12/2026`
- **Thư mục Google Drive chính thức (`T19`):** https://drive.google.com/drive/folders/1zRj46c2Pl5nwcj8AVaQFxH-mZNLtD7vB *(đã bật chia sẻ công khai `anyone: reader`)*

## Kết quả kiểm chứng tái lập

| Hạng mục kiểm tra | Kết quả | Chi tiết |
| :--- | :---: | :--- |
| Tải lại ZIP từ Google Drive công khai | **PASS** | `scene_01_easy_student.zip` (`20.28 MB`) tải về khớp tuyệt đối SHA-256 `2e2ff6a8fccd8df6fa633c3ddcd8eaa8e161952fcf4a3a03fefdd60d9a72f555` (4/4 file trên Drive cũng đã được xác thực SHA-256 tại `qa/t23_docs_review/t23_crosscheck.json`). |
| Tái lập 4 ZIP mới từ `build_pack.py` (sau `T26` & `T29/T30`) | **PASS** | 4/4 file ZIP hợp lệ (`zipfile.testzip() is None`), khớp `MANIFEST.json`, `0.0%` sai số GT (`1.643` box, `170` track). |
| Chống rò rỉ GT trong `student/` (`TC-12`) | **PASS** | `0` file `annotations/` hoặc `*.json` trong cả 2 gói student (1-cam & 6-cam). |
| Tái lập chế độ mở rộng Multi-Camera (`--multi-cam`) | **PASS** | `scene_01_easy`: 39 `.pcd` + 234 ảnh (6 góc, `47.96 MB`), `scene_02_hard`: 40 `.pcd` + 240 ảnh (6 góc, `45.92 MB`), `0.0%` sai số GT, `0 GT leak`. |
