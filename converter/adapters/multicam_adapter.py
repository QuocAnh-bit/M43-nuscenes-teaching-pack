"""Bộ dữ liệu riêng nhiều camera (LiDAR .bin + cameras/camXX/*.jpg + calib.json) -> bộ đề M43 6 camera.

Bố cục đầu vào (một chuỗi, ví dụ Data-VF/sequence_01):
  <seq>/lidar/<timestamp>.bin            float32 x y z intensity
  <seq>/cameras/<cam>/<timestamp>.jpg    cùng mốc thời gian với LiDAR
  <seq>/calib.json                       {"calib": {"<cam>": {"cam_to_velo": 4x4, "cam_intrinsic": 3x3}}}

Đầu ra giống bộ nuScenes 6 camera để giao trên CVAT, nhưng KHÔNG có đáp án:
  student/<scene>_student.zip            pointcloud/frame_XXXXXX.pcd + related_images/frame_XXXXXX_pcd/CAM_*.jpg
  student/<scene>/...                    bản giải nén để Studio xem ảnh
  calib/<scene>.json                     LiDAR -> camera cho từng ảnh (Studio dùng để chiếu hộp lên ảnh)
  SOURCE.txt                             "own": bộ của hệ thống, không phải nuScenes

Trục LiDAR được xoay về chuẩn của Studio (giống nuScenes LIDAR_TOP: x sang phải, y về trước, z lên trên).
Tên camera được đặt theo hướng nhìn thật tính từ hiệu chuẩn, không đoán theo số hiệu.
"""
from __future__ import annotations

import io
import json
import math
import shutil
import zipfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np

M43_CLASSES = ["car", "truck", "bus", "pedestrian", "motorcycle", "bicycle"]
SLOTS = ["CAM_FRONT", "CAM_FRONT_RIGHT", "CAM_BACK_RIGHT", "CAM_BACK", "CAM_BACK_LEFT", "CAM_FRONT_LEFT"]
SLOT_DEG = {"CAM_FRONT": 0, "CAM_FRONT_RIGHT": 55, "CAM_BACK_RIGHT": 110, "CAM_BACK": 180,
            "CAM_BACK_LEFT": -110, "CAM_FRONT_LEFT": -55}


def _pcd_bytes(pts: np.ndarray) -> bytes:
    n = len(pts)
    head = ("# .PCD v0.7 - Point Cloud Data file format\nVERSION 0.7\nFIELDS x y z intensity\nSIZE 4 4 4 4\n"
            "TYPE F F F F\nCOUNT 1 1 1 1\n"
            f"WIDTH {n}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {n}\nDATA binary\n").encode("ascii")
    return head + pts.astype(np.float32).tobytes()


def lidar_rotation(calib: dict[str, Any]) -> np.ndarray:
    """Ma trận xoay từ hệ LiDAR gốc sang hệ Studio (x phải, y trước, z lên)."""
    fwd = _forward_axis(calib)
    yaw = math.atan2(fwd[0], fwd[1])
    c, s = math.cos(yaw), math.sin(yaw)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def _forward_axis(calib: dict[str, Any]) -> np.ndarray:
    """Hướng "trước xe" trong hệ LiDAR gốc: hướng nhìn của camera có trục quang gần song song mặt đất nhất
    và nằm giữa các camera (camera trước thường có cặp trái/phải đối xứng hai bên)."""
    dirs = {c: np.asarray(v["cam_to_velo"], dtype=np.float64)[:3, 2] for c, v in calib.items()}
    best, score = None, -1e9
    for c, d in dirs.items():
        d2 = d[:2] / (np.linalg.norm(d[:2]) + 1e-9)
        # camera trước: có nhiều camera khác nhìn chếch về cùng phía (trước-trái, trước-phải)
        s = sum(float(np.dot(d2, o[:2] / (np.linalg.norm(o[:2]) + 1e-9))) for o in dirs.values())
        if s > score:
            best, score = d2, s
    return np.array([best[0], best[1], 0.0])


def _assign_slots(calib: dict[str, Any], fwd: np.ndarray, rot: np.ndarray) -> dict[str, str]:
    """Gán mỗi camera gốc vào 1 trong 6 vị trí theo góc nhìn (sau khi xoay về chuẩn Studio)."""
    ang = {}
    for c, v in calib.items():
        d = rot @ np.asarray(v["cam_to_velo"], dtype=np.float64)[:3, 2]
        ang[c] = math.degrees(math.atan2(d[0], d[1]))  # 0 = trước, dương = bên phải
    out: dict[str, str] = {}
    for slot in SLOTS:
        cand = sorted((abs((ang[c] - SLOT_DEG[slot] + 180) % 360 - 180), c) for c in ang if c not in out.values())
        if cand and cand[0][0] < 50:
            out[slot] = cand[0][1]
    return out


def _undistort_map(cal: dict[str, Any], size: tuple[int, int], cache: dict[str, Any], cam: str):
    """Bảng khử méo (k1 k2 p1 p2 k3) và ma trận nội mới của ảnh đã khử méo (cắt bỏ viền đen)."""
    k = np.asarray(cal["cam_intrinsic"], dtype=np.float64)
    d = np.asarray(cal.get("distortion") or [], dtype=np.float64)
    if not d.size or not np.any(np.abs(d) > 1e-6):
        cache[cam] = (k, None)
        return cache[cam]
    new_k, _ = cv2.getOptimalNewCameraMatrix(k, d, size, 0, size)
    maps = cv2.initUndistortRectifyMap(k, d, None, new_k, size, cv2.CV_32FC1)
    cache[cam] = (new_k, maps)
    return cache[cam]


def scan_multicam(seq: Path) -> dict[str, Any]:
    seq = Path(seq)
    if not (seq / "lidar").is_dir() or not (seq / "calib.json").is_file() or not (seq / "cameras").is_dir():
        return {"ok": False, "error": f"Cần lidar/, cameras/ và calib.json trong {seq}."}
    calib = json.loads((seq / "calib.json").read_text(encoding="utf-8"))["calib"]
    frames = sorted(p.stem for p in (seq / "lidar").glob("*.bin"))
    return {"ok": True, "frames": len(frames), "cameras": sorted(calib)}


def build_multicam_pack(seq: Path, pack_dir: Path, scene_id: str, max_frames: int = 40, step: int = 1,
                        img_w: int = 1600, label: str | None = None,
                        picks: list[tuple[Path, str]] | None = None) -> dict[str, Any]:
    """picks: chọn khung lẻ [(thư mục chuỗi, mốc thời gian)] thay cho chuỗi liên tục (cùng hiệu chuẩn)."""
    from PIL import Image

    seq, pack_dir = Path(seq), Path(pack_dir)
    scan = scan_multicam(seq)
    if not scan["ok"]:
        return scan
    calib = json.loads((seq / "calib.json").read_text(encoding="utf-8"))["calib"]
    fwd = _forward_axis(calib)
    # xoay quanh z để "trước xe" thành +y (x sang phải, như nuScenes LIDAR_TOP)
    yaw = math.atan2(fwd[0], fwd[1])
    c, s = math.cos(yaw), math.sin(yaw)
    rot = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
    slots = _assign_slots(calib, fwd, rot)

    if picks is None:
        stamps = sorted(p.stem for p in (seq / "lidar").glob("*.bin"))[::max(1, step)][:max_frames]
        picks = [(seq, ts) for ts in stamps]
    stamps = [f"{Path(d).name}/{ts}" for d, ts in picks]
    und: dict[str, Any] = {}
    stu = pack_dir / "student"
    work = stu / scene_id
    if work.exists():
        shutil.rmtree(work)
    img_root = work / "related_images" / "default"
    zpath = stu / f"{scene_id}_student.zip"
    zpath.parent.mkdir(parents=True, exist_ok=True)
    cams_out: dict[str, Any] = {}
    items = []
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as zf:
        for fi, (sdir, ts) in enumerate(picks):
            sdir = Path(sdir)
            fid = f"frame_{fi:06d}"
            pts = np.fromfile(sdir / "lidar" / f"{ts}.bin", dtype=np.float32).reshape(-1, 4).copy()
            pts[:, :3] = pts[:, :3] @ rot.T.astype(np.float32)
            zf.writestr(f"pointcloud/{fid}.pcd", _pcd_bytes(pts))
            for slot, cam in slots.items():
                src = sdir / "cameras" / cam / f"{ts}.jpg"
                if not src.is_file():
                    continue
                im = Image.open(src).convert("RGB")
                # Khử méo ống kính trước (ảnh gốc méo thùng mạnh ở mép), rồi mới thu nhỏ.
                k_src, dist = und.get(cam) or _undistort_map(calib[cam], im.size, und, cam)
                if dist is not None:
                    im = Image.fromarray(cv2.remap(np.asarray(im), *dist, interpolation=cv2.INTER_LINEAR))
                k = img_w / im.width
                im = im.resize((img_w, round(im.height * k)), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=82)
                zf.writestr(f"related_images/{fid}_pcd/{slot}.jpg", buf.getvalue())
                dst = img_root / fid / f"{slot}.jpg"
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(buf.getvalue())
                if slot not in cams_out:
                    c2v = np.asarray(calib[cam]["cam_to_velo"], dtype=np.float64)
                    v2c = np.linalg.inv(c2v)
                    kk = np.asarray(und[cam][0], dtype=np.float64).copy()
                    kk[:2] *= k
                    cams_out[slot] = {"source_camera": cam, "R": (v2c[:3, :3] @ rot.T).round(8).tolist(),
                                      "t": v2c[:3, 3].round(6).tolist(), "K": kk.round(4).tolist(),
                                      "width": im.width, "height": im.height}
            items.append({"id": fid, "annotations": [], "attr": {"frame": fi},
                          "point_cloud": {"path": f"pointcloud/{fid}.pcd"}})
    cats = {"label": {"labels": [{"name": n, "parent": "", "attributes": []} for n in M43_CLASSES], "attributes": []}}
    (work / "annotations").mkdir(parents=True, exist_ok=True)
    (work / "annotations" / "default.json").write_text(json.dumps(
        {"info": {"source": seq.name, "role": "student"}, "categories": cats, "items": items}, indent=1), encoding="utf-8")
    (pack_dir / "calib").mkdir(parents=True, exist_ok=True)
    (pack_dir / "calib" / f"{scene_id}.json").write_text(json.dumps(
        {"lidar_frame": "x phải, y trước, z lên (đã xoay từ dữ liệu gốc)", "cameras": cams_out,
         "timestamps": stamps}, indent=1, ensure_ascii=False), encoding="utf-8")
    (pack_dir / "SOURCE.txt").write_text("own", encoding="utf-8")
    if label:
        (pack_dir / "LABEL.txt").write_text(label, encoding="utf-8")
    return {"ok": True, "scene_id": scene_id, "frames": len(stamps), "cameras": {k: v["source_camera"] for k, v in cams_out.items()},
            "zip_mb": round(zpath.stat().st_size / 1e6, 1)}
