"""Bộ đề liền mạch PandaSet (6 camera, 10 khung/giây) cho Đáp án đồng thuận, không dùng nuScenes.

Mỗi chuỗi PandaSet -> một cảnh ps_<chuỗi> trong <pack>:
  student/                 dữ liệu để giao vẽ trên CVAT (không kèm nhãn)
  calib/<scene>_geometry.json   hành trình xe theo tư thế ĐO của bộ dữ liệu + mặt đường từ LiDAR
  calib/<scene>_cloud/     điểm LiDAR tô màu camera để dựng cảnh khi duyệt
  kiem_chung/<scene>_reference.zip   nhãn của PandaSet, CHỈ để kiểm chứng sau khi gộp
  bai_mau/<scene>/*.zip    6 bài vẽ mẫu (giỏi, khá, trung bình, ẩu, chép, lệch hệ thống) sinh từ nhãn tham chiếu: DEMO
  canh_bay/<scene>_canh_bay.zip   đáp án 4 khung cách đều (DEMO) để thử mục Cảnh bẫy

Chạy:
  python converter/make_pandaset_demo.py --data <Data-PandaSet> --seqs 001 002 \
      --pack data_pack/packs/He_thong_PandaSet_6Cam --frames 40
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from converter.adapters.lidar_geometry import write_scene_cloud, write_scene_geometry  # noqa: E402
from converter.adapters.multicam_adapter import M43_CLASSES, build_multicam_pack, lidar_rotation  # noqa: E402
from converter.adapters.pandaset_adapter import measured_poses, reference_items, stage_sequence  # noqa: E402
from converter.consensus_sim import DEMO_CLEAR_PROFILES, simulate_annotators  # noqa: E402
from converter.grade_student import load_datumaro  # noqa: E402
from converter.pandaset_frame_calib import frame_calib  # noqa: E402

FILE_NAMES = ["Nguoi_ve_1_Gioi", "Nguoi_ve_2_Kha", "Nguoi_ve_3_TrungBinh", "Nguoi_ve_4_Au", "Nguoi_ve_5_ChepBai1"]
LABEL = "PandaSet · LiDAR + 6 camera liền mạch (10 khung/giây)"


def _zip(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("annotations/default.json", json.dumps(data, ensure_ascii=False))


def write_samples(pack: Path, scene: str, ref_zip: Path, seed: int) -> None:
    """5 bài vẽ mẫu DEMO: sai số nhỏ, lỗi có chủ đích theo cả track để thẻ duyệt nào cũng chỉ ra lỗi rõ."""
    demo = pack / "bai_mau" / scene
    if demo.exists():
        shutil.rmtree(demo)
    for name, (_, data) in zip(FILE_NAMES, simulate_annotators(load_datumaro(ref_zip), seed=seed,
                                                               profiles=DEMO_CLEAR_PROFILES)):
        _zip(demo / f"{name}.zip", data)
    write_trap_demo(pack, scene, ref_zip, seed)


def write_trap_demo(pack: Path, scene: str, ref_zip: Path, seed: int) -> None:
    """DEMO cho mục Cảnh bẫy.

    - bai_mau/<cảnh>/Nguoi_ve_6_LechHeThong.zip: người vẽ hiểu sai quy ước một cách NHẤT QUÁN (đầu xe quay ngược
      180°, hộp to hơn ~30%). Vì sai đều mọi khung nên luật vật lý gần như không bắt được, và vẫn trùng chỗ với
      người khác nên điểm đồng thuận cao: không có bẫy thì bài này được gộp.
    - canh_bay/<cảnh>_canh_bay.zip: đáp án của 4 khung cách đều (lấy từ nhãn tham chiếu), để nộp ở mục Cảnh bẫy.
      Trên 4 khung này bài lệch hệ thống chỉ được khoảng 75 điểm, dưới ngưỡng 80 nên bị loại.
    """
    rng = np.random.default_rng(seed + 6)
    ref = load_datumaro(ref_zip)
    biased = copy.deepcopy(ref)
    biased.setdefault("info", {})["role"] = "demo_annotator"
    for it in biased["items"]:
        for a in it["annotations"]:
            yaw = float(a["rotation"][2])
            length, width, height = (float(v) for v in a["scale"])
            a["scale"] = [length * 1.3, width * 1.3, height * 1.15]
            a["position"][0] = float(a["position"][0]) + 0.3 * math.cos(yaw) + float(rng.normal(0, 0.03))
            a["position"][1] = float(a["position"][1]) + 0.3 * math.sin(yaw) + float(rng.normal(0, 0.03))
            a["position"][2] = float(a["position"][2]) + height * 0.075
            a["rotation"][2] = math.atan2(math.sin(yaw + math.pi), math.cos(yaw + math.pi))
    _zip(pack / "bai_mau" / scene / "Nguoi_ve_6_LechHeThong.zip", biased)
    items = sorted(ref["items"], key=lambda it: (it.get("attr") or {}).get("frame", 0))
    k = max(1, len(items) // 4)
    keep = {it["id"] for it in items[k // 2::k][:4]}
    gold = copy.deepcopy(ref)
    gold.setdefault("info", {})["role"] = "gold_demo"
    for it in gold["items"]:
        if it["id"] not in keep:
            it["annotations"] = []
    _zip(pack / "canh_bay" / f"{scene}_canh_bay.zip", gold)


def build(seq: Path, pack: Path, scene: str, start: int, frames: int, seed: int) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / seq.name
        staged = stage_sequence(seq, stage, start, frames)
        out = build_multicam_pack(stage, pack, scene, max_frames=frames, label=LABEL)
        calib = json.loads((stage / "calib.json").read_text(encoding="utf-8"))["calib"]
    rot = lidar_rotation(calib)
    # camera chụp lệch thời điểm với LiDAR: thêm R, t riêng từng khung để hộp chiếu lên ảnh không trượt
    cal_p = pack / "calib" / f"{scene}.json"
    cal_p.write_text(json.dumps(frame_calib(seq, cal_p), indent=1, ensure_ascii=False), encoding="utf-8")
    # hành trình đo (GPS/INS của bộ dữ liệu) thay cho ICP; mặt đường vẫn tính từ LiDAR
    geo_p = pack / "calib" / f"{scene}_geometry.json"
    poses = measured_poses(staged, rot)
    geo_p.write_text(json.dumps({"poses": poses, "icp_fit": [1.0] * len(poses)}), encoding="utf-8")
    geo = write_scene_geometry(pack, scene, reuse_poses=True)
    cloud = write_scene_cloud(pack, scene)

    items = reference_items(seq, staged, rot, M43_CLASSES)
    cats = {"label": {"labels": [{"name": c, "parent": "", "attributes": []} for c in M43_CLASSES],
                      "attributes": ["occluded", "track_id", "keyframe", "outside"]}}
    ref = {"info": {"source": f"PandaSet {seq.name}", "role": "reference",
                    "note": "nhãn của PandaSet (CC BY 4.0), chỉ dùng để kiểm chứng"},
           "categories": cats, "items": items}
    ref_zip = pack / "kiem_chung" / f"{scene}_reference.zip"
    _zip(ref_zip, ref)
    write_samples(pack, scene, ref_zip, seed)
    return {**out, "geometry": geo, "cloud": cloud, "ref_boxes": sum(len(i["annotations"]) for i in items),
            "tracks": len({a["attributes"]["track_id"] for i in items for a in i["annotations"]})}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path)
    ap.add_argument("--samples-only", action="store_true",
                    help="chỉ sinh lại 6 bài mẫu DEMO và tệp cảnh bẫy từ kiem_chung/<cảnh>_reference.zip, không dựng lại gói")
    ap.add_argument("--seqs", nargs="+", required=True)
    ap.add_argument("--pack", type=Path, required=True)
    ap.add_argument("--frames", type=int, default=40)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    if a.samples_only:
        for s in a.seqs:
            write_samples(a.pack, f"ps_{s}", a.pack / "kiem_chung" / f"ps_{s}_reference.zip", a.seed)
            print(f"ps_{s}: đã sinh lại 6 bài mẫu và tệp cảnh bẫy")
        return 0
    if a.data is None:
        ap.error("cần --data khi dựng gói")
    for s in a.seqs:
        print(json.dumps(build(a.data / s, a.pack, f"ps_{s}", a.start, a.frames, a.seed), ensure_ascii=False))
    (a.pack / "NGUON_DU_LIEU.txt").write_text(
        "PandaSet - Scale AI & Hesai Photonics, giấy phép CC BY 4.0 (kèm điều khoản sử dụng của bộ dữ liệu).\n"
        "https://pandaset.org\nNhãn tham chiếu trong kiem_chung/ lấy từ PandaSet; bài trong bai_mau/ là bài DEMO.\n",
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
