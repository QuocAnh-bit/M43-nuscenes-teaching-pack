# Kết quả chấm bài — bai_mo_phong_scene_01_easy.zip

- Đáp án: `scene_01_easy_teacher.zip`
- Frame được chấm: 39 (học viên có vẽ ở 39 frame)
- Box: GT 687 · học viên 668 · ghép được 668 · TP 631 · FP 0 · FN 19

## Điểm: **95.0 / 100**

| Tiêu chí | Trọng số | Tỉ lệ đạt | Điểm (thang 100) |
|---|---|---|---|
| Vị trí & kích thước (3D IoU đạt ngưỡng class) | 20% | 98.20% | 23.11 |
| Hướng (yaw) — sai <= 15°, không lệch 90° / ngược 180° | 20% | 98.95% | 23.28 |
| Nhãn class đúng | 30% | 95.96% | 33.87 |
| Đáy box chạm mặt đất (lệch đáy <= 20 cm) | 10% | 100.00% | 11.76 |
| Tracking — giữ ổn định track_id (chỉ Scene 2) | 15% | — | không chấm |
| Độ đầy đủ — không bỏ sót vật thể (recall) | 5% | 97.23% | 5.72 |

_Không chấm Tracking (Scene 1): điểm quy về thang 100 trên tổng trọng số 85%._

**Hệ số phủ 97.23%** = ghép được / (ghép được + sót + thừa) = 668 / (668 + 19 + 0). Điểm rubric 97.74 × hệ số phủ = **95.04**.

## Chỉ số

- Precision 94.46% · Recall 91.85% · F1 93.14% (TP = ghép được + đúng class + 3D IoU >= 0.5 với xe, >= 0.3 với người/xe máy/xe đạp; tiêu chí Độ đầy đủ chỉ tính box có ghép được, nên có thể cao hơn Recall)
- BEV IoU trung bình 70.29% · 3D IoU trung bình 67.92%
- Sai yaw: trung bình 4.18°, trung vị 1.98°; lệch ~90°: 0 box; ngược ~180°: 7 box
- Nhầm dài/rộng: 0 box

### Theo class

| Class | GT | Học viên | TP | Precision | Recall | F1 |
|---|---|---|---|---|---|---|
| car | 158 | 155 | 153 | 98.71% | 96.84% | 97.76% |
| truck | 153 | 147 | 143 | 97.28% | 93.46% | 95.33% |
| bus | 7 | 9 | 6 | 66.67% | 85.71% | 75.00% |
| pedestrian | 333 | 306 | 295 | 96.41% | 88.59% | 92.33% |
| motorcycle | 24 | 41 | 24 | 58.54% | 100.00% | 73.85% |
| bicycle | 12 | 10 | 10 | 100.00% | 83.33% | 90.91% |

### Box cần xem lại (tệ nhất)

| Frame | GT | Học viên | 3D IoU | Sai yaw (°) | Lệch đáy (m) |
|---|---|---|---|---|---|
| frame_000026 | pedestrian#24 | pedestrian | 0.22 | 5.8 | +0.03 |
| frame_000018 | pedestrian#58 | pedestrian | 0.24 | 4.7 | -0.03 |
| frame_000022 | pedestrian#58 | motorcycle | 0.26 | 2.2 | -0.07 |
| frame_000011 | pedestrian#11 | pedestrian | 0.26 | 0.1 | +0.01 |
| frame_000012 | pedestrian#35 | pedestrian | 0.26 | 0.0 | +0.01 |
| frame_000022 | pedestrian#56 | pedestrian | 0.27 | 4.8 | -0.00 |
| frame_000015 | pedestrian#43 | pedestrian | 0.28 | 2.3 | +0.06 |
| frame_000008 | pedestrian#22 | pedestrian | 0.28 | 3.0 | -0.06 |
| frame_000024 | pedestrian#36 | pedestrian | 0.28 | 6.6 | +0.04 |
| frame_000019 | pedestrian#58 | motorcycle | 0.28 | 0.7 | +0.02 |
| frame_000011 | pedestrian#33 | pedestrian | 0.28 | 1.4 | +0.03 |
| frame_000034 | pedestrian#55 | pedestrian | 0.29 | 1.4 | +0.03 |
| frame_000013 | bicycle#42 | car | 0.43 | 1.2 | +0.04 |
| frame_000031 | pedestrian#61 | motorcycle | 0.44 | 0.9 | +0.06 |
| frame_000037 | pedestrian#57 | motorcycle | 0.47 | 4.2 | -0.03 |
