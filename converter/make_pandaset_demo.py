"""Bộ đề liền mạch PandaSet (6 camera, 10 khung/giây) cho Đáp án đồng thuận, không dùng nuScenes.

Mỗi chuỗi PandaSet -> một cảnh ps_<chuỗi> trong <pack>:
  student/                 dữ liệu để giao vẽ trên CVAT (không kèm nhãn)
  calib/<scene>_geometry.json   hành trình xe theo tư thế ĐO của bộ dữ liệu + mặt đường từ LiDAR
  calib/<scene>_cloud/     điểm LiDAR tô màu camera để dựng cảnh khi duyệt
  kiem_chung/<scene>_reference.zip   nhãn của PandaSet, CHỈ để kiểm chứng sau khi gộp
  bai_mau/<scene>/*.zip    5 bài vẽ mẫu (giỏi, khá, trung bình, ẩu, chép) sinh từ nhãn tham chiếu: DEMO

Chạy:
  python converter/make_pandaset_demo.py --data <Data-PandaSet> --seqs 001 002 \
      --pack data_pack/packs/He_thong_PandaSet_6Cam --frames 40
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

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
                    help="chỉ sinh lại 5 bài mẫu DEMO từ kiem_chung/<cảnh>_reference.zip, không dựng lại gói")
    ap.add_argument("--seqs", nargs="+", required=True)
    ap.add_argument("--pack", type=Path, required=True)
    ap.add_argument("--frames", type=int, default=40)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    if a.samples_only:
        for s in a.seqs:
            write_samples(a.pack, f"ps_{s}", a.pack / "kiem_chung" / f"ps_{s}_reference.zip", a.seed)
            print(f"ps_{s}: đã sinh lại 5 bài mẫu")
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
