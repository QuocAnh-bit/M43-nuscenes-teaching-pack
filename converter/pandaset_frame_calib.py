"""Hiệu chuẩn LiDAR -> camera RIÊNG TỪNG KHUNG cho cảnh PandaSet đã dựng (calib/<scene>.json).

Vì sao cần: PandaSet chụp mỗi camera ở một thời điểm khác lúc LiDAR quét, nên phép biến đổi camera -> LiDAR
(tư thế đo của camera so với tư thế đo của LiDAR) đổi theo từng khung khi xe chạy. Dùng một ma trận cho cả
chuỗi làm hộp đúng điểm LiDAR nhưng chiếu lên ảnh bị trượt. Script này chỉ THÊM khoá "frames" vào file hiệu
chuẩn (R, t của từng camera ở từng khung, tính từ tư thế ĐO của bộ dữ liệu); không động tới LiDAR, ảnh, nhãn.

Chạy:
  python converter/pandaset_frame_calib.py --data <Data-PandaSet> --pack data_pack/packs/He_thong_PandaSet_6Cam
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from converter.adapters.multicam_adapter import lidar_rotation  # noqa: E402
from converter.adapters.pandaset_adapter import _pose  # noqa: E402


def frame_calib(seq: Path, calib_path: Path) -> dict:
    """Trả về file hiệu chuẩn đã thêm "frames": [{slot: {"R", "t"}}] theo đúng thứ tự "timestamps"."""
    cal = json.loads(calib_path.read_text(encoding="utf-8"))
    stamps = json.loads((seq / "lidar" / "timestamps.json").read_text())
    by_ms = {f"{round(s * 1000):d}": i for i, s in enumerate(stamps)}
    idx = []
    for ts in cal["timestamps"]:
        ms = ts.split("/")[-1]
        if ms not in by_ms:
            raise ValueError(f"Không khớp được khung {ts} với dữ liệu PandaSet gốc.")
        idx.append(by_ms[ms])
    lid = [_pose(p) for p in json.loads((seq / "lidar" / "poses.json").read_text())]
    srcs = {slot: c["source_camera"] for slot, c in cal["cameras"].items()}
    cam = {s: [_pose(p) for p in json.loads((seq / "camera" / s / "poses.json").read_text())] for s in set(srcs.values())}
    # hướng xoay về hệ Studio tính y như lúc dựng gói (khung giữa), để R khớp với điểm LiDAR đã lưu
    mid = idx[len(idx) // 2]
    rot = lidar_rotation({s: {"cam_to_velo": (np.linalg.inv(lid[mid]) @ cam[s][mid]).tolist()} for s in cam})
    frames = []
    for i in idx:
        row = {}
        for slot, s in srcs.items():
            v2c = np.linalg.inv(cam[s][i]) @ lid[i]
            row[slot] = {"R": (v2c[:3, :3] @ rot.T).round(8).tolist(), "t": v2c[:3, 3].round(6).tolist()}
        frames.append(row)
    cal["frames"] = frames
    cal["frames_note"] = "R, t riêng từng khung theo tư thế đo của camera và LiDAR (thứ tự như timestamps)"
    return cal


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True, help="thư mục Data-PandaSet (chứa 001, 002, ...)")
    ap.add_argument("--pack", type=Path, required=True)
    a = ap.parse_args()
    done = 0
    for p in sorted((a.pack / "calib").glob("ps_*.json")):
        if p.stem.endswith("_geometry"):
            continue
        seq = a.data / p.stem.split("_", 1)[1]
        if not (seq / "lidar" / "poses.json").is_file():
            print(f"bỏ qua {p.name}: không thấy {seq}")
            continue
        cal = frame_calib(seq, p)
        p.write_text(json.dumps(cal, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"{p.name}: {len(cal['frames'])} khung x {len(cal['cameras'])} camera")
        done += 1
    return 0 if done else 1


if __name__ == "__main__":
    raise SystemExit(main())
