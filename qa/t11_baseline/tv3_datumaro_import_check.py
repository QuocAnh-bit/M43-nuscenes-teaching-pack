#!/usr/bin/env python3
"""Validate the converter's Datumaro 3D JSON against the real `datumaro` library.

CVAT imports the teacher pack with the `datumaro` library, so this is the
closest offline proxy for "will CVAT accept this file?". Checks:
  * schema/attribute validation passes (no unknown-attribute errors),
  * every annotation is a cuboid_3d with position/rotation/scale,
  * rotation is carried through unchanged (3 Euler components),
  * attributes.track_id survives the import,
  * track reconstruction from track_id yields the expected number of tracks.

Run from repo root:  python qa/t11_baseline/tv3_datumaro_import_check.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import traceback
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from converter.convert_annotations import build_datumaro_3d  # noqa: E402

try:
    from datumaro.components.dataset import Dataset
except Exception as exc:  # pragma: no cover
    print(f"[SKIP] datumaro khong khoi dong: {exc}")
    raise SystemExit(0)

CLASSES = ["car", "truck", "bus", "pedestrian", "motorcycle", "bicycle"]

failures: list[str] = []
checks = 0


def check(cond: bool, msg: str) -> None:
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"  [FAIL] {msg}")


def make_payload():
    """3 frames x 2 objects with tilt, plus a frame where object B is missing."""
    rng_frames = []
    per_frame = {}
    for fi in range(3):
        fname = f"frame_{fi:06d}"
        rng_frames.append({"index": fi, "frame_name": fname})
        boxes = []
        for ti, (label, label_id, track_id, tilt) in enumerate(
            [
                ("car", 0, 0, (0.02, -0.06, 0.7)),
                ("pedestrian", 3, 1, (-0.03, 0.04, 0.5)),
            ]
        ):
            if fi == 2 and track_id == 1:
                continue  # object filtered out mid-track -> gap (CVAT inserts `outside`)
            boxes.append(
                {
                    "label": label,
                    "label_id": label_id,
                    "position": [float(fi * 3 + ti), float(ti * 2), 0.7],
                    "rotation": list(tilt),
                    "scale": [4.7, 1.9, 1.6],
                    "group": track_id,
                }
            )
        per_frame[fname] = boxes
    return build_datumaro_3d(rng_frames, per_frame, CLASSES)


def main() -> int:
    print("=== Datumaro 3D import check (library used by CVAT) ===")
    payload = make_payload()

    # NOTE về `media_type`:
    #   `datumaro` >= 1.13 dùng Rust page mapper với schema chặt hơn bản CVAT
    #   2.81.0 dùng. Cụ thể:
    #     * top-level "info": {} bị từ chối ("Unknown key: Matching variant not
    #       found at pos: 10") — bản export gốc từ CVAT 2.81.0
    #       (samples/cvat_datumaro3d_sample.json) cũng bị từ chối y hệt, nên
    #       đây là khác biệt phiên bản thư viện, KHÔNG phải lỗi file.
    #     * phải khai báo "media_type" (giá trị số của MediaType enum;
    #       POINT_CLOUD = 6) vì item có point_cloud (mặc định mapper là
    #       "image").
    #   Ta bỏ "info" + thêm "media_type" chỉ để kiểm tra phần annotation/track;
    #   file converter xuất ra giữ nguyên "info": {} để khớp mẫu CVAT.
    payload.pop("info", None)
    payload["media_type"] = 6  # MediaType.POINT_CLOUD

    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        ann_dir = td_path / "annotations"
        ann_dir.mkdir(parents=True)
        out_json = ann_dir / "default.json"
        out_json.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")

        # Media stub: datumaro requires the referenced .pcd / .jpg to exist,
        # otherwise it raises "Unexpected media type ...". Nội dung không quan
        # trọng — ta chỉ kiểm tra schema/annotation.
        pc_dir = td_path / "point_clouds" / "default"
        img_dir = td_path / "related_images" / "default"
        pc_dir.mkdir(parents=True)
        img_dir.mkdir(parents=True)
        for item in payload["items"]:
            (pc_dir / f"{item['id']}.pcd").write_bytes(b"# .PCD v0.7\n")
            (img_dir / item["id"]).mkdir(parents=True, exist_ok=True)
            (img_dir / item["id"] / "image_0.jpg").write_bytes(b"\xff\xd8\xff")

        try:
            # Đúng đường dẫn CVAT dùng cho "Datumaro 3D" import
            # (cvat/apps/dataset_manager/formats/datumaro.py::_import_3d):
            #   dataset = StreamDataset.import_from(temp_dir, "datumaro", env=dm_env)
            dataset = Dataset.import_from(str(td_path), "datumaro")
        except Exception as exc:
            print(f"  [FAIL] datumaro khong import duoc: {exc}")
            traceback.print_exc()
            return 1
        check(True, "import ok")

        subsets = dataset.subsets()
        check("default" in subsets, f"expected 'default' subset, got {subsets}")
        items = list(dataset.get_subset("default"))
        check(len(items) == 3, f"expected 3 items, got {len(items)}")

        n_ann = 0
        tracks = defaultdict(list)
        # Map: item.id -> rotation values we wrote, to compare after import
        written_rot = {
            it["id"]: [a["rotation"] for a in it["annotations"]] for it in payload["items"]
        }
        for item in items:
            expected_rot = written_rot.get(item.id, [])
            exp_i = 0
            for ann in item.annotations:
                n_ann += 1
                check(ann.type.name == "cuboid_3d", f"not cuboid_3d: {ann.type}")
                check(len(ann.position) == 3, "position not 3 comps")
                check(len(ann.rotation) == 3, "rotation not 3 comps")
                check(len(ann.scale) == 3, "scale not 3 comps")
                # group must be 0 (CVAT ignores it for 3D)
                check(ann.group == 0, f"group != 0 after import: {ann.group}")
                # track_id must survive as an attribute
                check(
                    "track_id" in ann.attributes,
                    f"attributes.track_id lost on import: {sorted(ann.attributes)}",
                )
                check(ann.attributes.get("keyframe") is True, "keyframe lost")
                check(ann.attributes.get("outside") is False, "outside lost")
                # rotation values must survive the import unchanged
                if exp_i < len(expected_rot):
                    exp = expected_rot[exp_i]
                    for i in range(3):
                        check(
                            abs(ann.rotation[i] - exp[i]) < 1e-6,
                            f"rotation[{i}] changed on import: {ann.rotation[i]} != {exp[i]}",
                        )
                    exp_i += 1
                if "track_id" in ann.attributes:
                    tracks[ann.attributes["track_id"]].append(item.id)

        check(n_ann == 5, f"expected 5 annotations, got {n_ann}")
        check(len(tracks) == 2, f"expected 2 distinct track_id, got {len(tracks)}")
        check(
            sorted(tracks.keys()) == [0, 1],
            f"track_id values not as expected: {sorted(tracks.keys())}",
        )
        print(f"  imported {n_ann} annotations, {len(tracks)} tracks from track_id")

        # rotation must NOT be flattened to [0,0,yaw]
        rot0 = items[0].annotations[0].rotation
        check(
            abs(rot0[0]) > 0 and abs(rot0[1]) > 0,
            f"rotation flattened to yaw-only: {rot0}",
        )
        print(f"  rotation preserved as full Euler: {[round(v, 5) for v in rot0]}")

    print(f"\n=== {checks - len(failures)}/{checks} checks passed ===")
    if failures:
        print(f"!!! {len(failures)} FAILURES")
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
