"""Bộ demo "Đáp án đồng thuận" trên dữ liệu riêng Data-VF (không phải nuScenes), 6 camera.

Làm 3 việc, KHÔNG dùng AI gán nhãn:
1. Đóng gói các khung có nhãn tham chiếu do người sửa trên CVAT (ref_A/ref_B.json của bài Day14)
   thành cảnh <scene> trong bộ đề (chỉ dữ liệu, không kèm đáp án).
2. Lưu nhãn tham chiếu riêng ở <pack>/kiem_chung/<scene>_reference.zip: Studio chỉ dùng để KIỂM CHỨNG
   đáp án đồng thuận sau khi gộp, không bao giờ dùng khi gộp.
3. Sinh 5 bài vẽ mẫu (giỏi, khá, trung bình, ẩu, một bài chép) vào <pack>/bai_mau/<scene>/ để bấm
   "Thử với bài mẫu" hoặc tự tải lên như bài thật. Đây là dữ liệu demo, không phải bài của người thật.

Chạy:
  python converter/make_vf_demo.py --data <Data-VF> --refs <ref_A.json> <ref_B.json> \
      --pack data_pack/packs/He_thong_DataVF_6Cam --scene vf_mau15
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from converter.adapters.multicam_adapter import M43_CLASSES, build_multicam_pack, lidar_rotation  # noqa: E402
from converter.consensus_sim import simulate_annotators  # noqa: E402
from converter.grade_student import load_datumaro  # noqa: E402

CLASS_MAP = {"car": "car", "van": "car", "truck": "truck", "bus": "bus", "pedestrian": "pedestrian",
             "cyclist": "bicycle", "bicycle": "bicycle", "motorcycle": "motorcycle", "tricycle": "motorcycle"}
FILE_NAMES = ["Nguoi_ve_1_Gioi", "Nguoi_ve_2_Kha", "Nguoi_ve_3_TrungBinh", "Nguoi_ve_4_Au", "Nguoi_ve_5_ChepBai1"]


def _datumaro_zip(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("annotations/default.json", json.dumps(data, ensure_ascii=False))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True, help="thư mục Data-VF (chứa sequence_XX)")
    ap.add_argument("--refs", type=Path, nargs="+", required=True)
    ap.add_argument("--pack", type=Path, required=True)
    ap.add_argument("--scene", default="vf_mau15")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    frames: dict[str, list[dict]] = {}
    for ref in a.refs:
        frames.update(json.loads(ref.read_text(encoding="utf-8"))["frames"])
    names = sorted(frames, key=lambda n: tuple(int(x) for x in re.findall(r"\d+", n)))
    picks = []
    for n in names:
        seq, idx = (int(x) for x in re.fullmatch(r"s(\d+)f(\d+)", n).groups())
        sdir = a.data / f"sequence_{seq:02d}"
        stamps = sorted(p.stem for p in (sdir / "lidar").glob("*.bin"))
        picks.append((sdir, stamps[idx]))

    out = build_multicam_pack(picks[0][0], a.pack, a.scene, picks=picks)
    print("goi de:", out)

    calib = json.loads((picks[0][0] / "calib.json").read_text(encoding="utf-8"))["calib"]
    rot = lidar_rotation(calib)
    dyaw = math.atan2(rot[1, 0], rot[0, 0])
    items, tid = [], 0
    skipped = 0
    for fi, n in enumerate(names):
        anns = []
        for b in frames[n]:
            cls = CLASS_MAP.get(str(b["label"]).lower())
            if cls is None:
                skipped += 1
                continue
            tid += 1  # khung rời nhau: mỗi hộp là một vật riêng
            p = rot @ np.array([b["x"], b["y"], b["z"]], dtype=float)
            yaw = (b["yaw"] + dyaw + math.pi) % (2 * math.pi) - math.pi
            anns.append({"id": len(anns) + 1, "type": "cuboid_3d", "group": 0, "label_id": M43_CLASSES.index(cls),
                         "position": [round(float(v), 4) for v in p], "rotation": [0.0, 0.0, round(yaw, 5)],
                         "scale": [round(b["length"], 4), round(b["width"], 4), round(b["height"], 4)],
                         "attributes": {"track_id": tid, "occluded": bool(b.get("occluded")), "keyframe": True,
                                        "outside": False}})
        items.append({"id": f"frame_{fi:06d}", "annotations": anns, "attr": {"frame": fi},
                      "point_cloud": {"path": f"pointcloud/frame_{fi:06d}.pcd"}})
    cats = {"label": {"labels": [{"name": c, "parent": "", "attributes": []} for c in M43_CLASSES],
                      "attributes": ["occluded", "track_id", "keyframe", "outside"]}}
    ref = {"info": {"source": "Data-VF", "role": "reference", "note": "nhãn do người sửa trên CVAT (Day14)",
                    "frames": names}, "categories": cats, "items": items}
    ref_zip = a.pack / "kiem_chung" / f"{a.scene}_reference.zip"
    _datumaro_zip(ref_zip, ref)
    print("nhan kiem chung:", ref_zip, sum(len(i["annotations"]) for i in items), "hop", f"(bo qua {skipped})")

    demo_dir = a.pack / "bai_mau" / a.scene
    if demo_dir.exists():
        shutil.rmtree(demo_dir)
    for fname, (_, data) in zip(FILE_NAMES, simulate_annotators(load_datumaro(ref_zip), seed=a.seed)):
        _datumaro_zip(demo_dir / f"{fname}.zip", data)
    print("bai mau:", sorted(p.name for p in demo_dir.iterdir()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
