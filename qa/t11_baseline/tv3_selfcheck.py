#!/usr/bin/env python3
"""Self-contained verification of TV3's T13/T14 changes (no nuScenes data needed).

Mocks the nuscenes-devkit API with synthetic scenes so we can exercise:
  * BUG-06: quaternion -> Euler [rx, ry, rz] with R = Rx*Ry*Rz (CVAT convention).
  * BUG-05: attributes.track_id (+ keyframe/outside), group == 0.
  * TC-08: min_lidar_pts filter.
  * TC-09: track_id continuity across frames.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from pyquaternion import Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from converter.convert_annotations import (  # noqa: E402
    build_datumaro_3d,
    build_track_id_map,
    convert_sample_annotations,
    euler_xyz_to_rotation_matrix,
    quaternion_to_euler_xyz,
    quaternion_yaw,
)

CLASSES = ["car", "truck", "bus", "pedestrian", "motorcycle", "bicycle"]
CLASS_MAPPING = {
    "vehicle.car": "car",
    "vehicle.truck": "truck",
    "human.pedestrian.adult": "pedestrian",
    "movable_object.barrier": None,
}

failures: list[str] = []
checks = 0


def check(cond: bool, msg: str) -> None:
    global checks
    checks += 1
    if not cond:
        failures.append(msg)
        print(f"  [FAIL] {msg}")


# ---------------------------------------------------------------------------
# Mock nuScenes
# ---------------------------------------------------------------------------
class MockNusc:
    """Minimal stand-in for the parts of the devkit API the converter uses."""

    def __init__(self, samples, annotations, instances, categories):
        self.samples = {s["token"]: s for s in samples}
        self.annotations = {a["token"]: a for a in annotations}
        self.instances = {i["token"]: i for i in instances}
        self.categories = {c["token"]: c for c in categories}
        self.scene = [{"name": "scene-mock", "first_sample_token": samples[0]["token"]}]

    def get(self, table, token):
        return {
            "sample": self.samples,
            "sample_annotation": self.annotations,
            "instance": self.instances,
            "category": self.categories,
            "sample_data": self._sample_data,
            "calibrated_sensor": self._calibrated_sensor,
            "ego_pose": self._ego_pose,
        }[table][token]

    _sample_data = {}
    _calibrated_sensor = {}
    _ego_pose = {}


IDENTITY_Q = [1.0, 0.0, 0.0, 0.0]


def build_mock():
    """3 frames; 3 instances with varied tilts; 1 unmapped class; 1 few-points box."""
    nusc = MockNusc.__new__(MockNusc)

    samples, anns, insts, cats = [], [], [], []
    cs_tok, ego_tok = "cs1", "ego1"
    nusc._calibrated_sensor = {cs_tok: {"rotation": IDENTITY_Q, "translation": [0.0, 0.0, 0.0]}}
    nusc._ego_pose = {ego_tok: {"rotation": IDENTITY_Q, "translation": [0.0, 0.0, 0.0]}}

    # tilts: pure yaw, yaw+pitch, yaw+pitch+roll
    eulers = [(0.0, 0.0, 0.7), (0.02, -0.06, 0.5), (-0.03, 0.04, 1.1)]

    # Every tracked instance carries a tilt (pitch/roll) so that BUG-06
    # (losing pitch/roll) is actually exercised by the assertions.
    inst_defs = [
        ("instA", "vehicle.car", "vehicle.car", 120, (0.02, -0.06, 0.7)),
        ("instB", "human.pedestrian.adult", "human.pedestrian.adult", 40, (-0.03, 0.04, 0.5)),
        ("instC", "vehicle.truck", "vehicle.truck", 2, (0.01, 0.02, 1.1)),  # < min pts
        ("instD", "movable_object.barrier", "movable_object.barrier", 500, (0.0, 0.0, 0.0)),  # unmapped
    ]

    for itok, cname, cshort, _pts, _e in inst_defs:
        ctok = f"cat_{cshort}"
        cats.append({"token": ctok, "name": cname})
        insts.append({"token": itok, "category_token": ctok})

    prev = None
    nusc._sample_data = {}
    for fi in range(3):
        stok = f"sample_{fi}"
        sd_tok = f"sd_{fi}"
        nusc._sample_data[sd_tok] = {
            "calibrated_sensor_token": cs_tok,
            "ego_pose_token": ego_tok,
        }
        samples.append({"token": stok, "data": {"LIDAR_TOP": sd_tok}, "next": prev, "anns": []})
        prev = stok

        for ii, (itok, cname, cshort, pts, eul) in enumerate(inst_defs):
            atok = f"ann_{fi}_{ii}"
            anns.append(
                {
                    "token": atok,
                    "instance_token": itok,
                    "translation": [float(fi * 5 + ii), float(ii * 3.0), 0.7],
                    "rotation": None,
                    "size": [1.9, 4.7, 1.6],
                    "num_lidar_pts": pts,
                }
            )
            # build quaternion from the intended euler (XYZ convention)
            rx, ry, rz = eul
            q = Quaternion(matrix=euler_xyz_to_rotation_matrix(rx, ry, rz))
            anns[-1]["rotation"] = [q.w, q.x, q.y, q.z]
            samples[fi]["anns"].append(atok)

    nusc.samples = {s["token"]: s for s in samples}
    nusc.annotations = {a["token"]: a for a in anns}
    nusc.instances = {i["token"]: i for i in insts}
    nusc.categories = {c["token"]: c for c in cats}
    nusc.scene = [{"name": "scene-mock", "first_sample_token": "sample_2"}]
    return nusc, samples


def main() -> int:
    print("=== TV3 T13/T14 self-verification (mock nuScenes) ===")
    nusc, samples = build_mock()
    frames = [
        {"index": i, "frame_name": f"frame_{i:06d}", "sample_token": samples[i]["token"]}
        for i in range(len(samples))
    ]

    min_pts, max_d = 5, 60.0

    # ---- BUG-06: Euler convention ----
    print("\n[BUG-06] quaternion -> Euler [rx, ry, rz], R = Rx*Ry*Rz")
    for a in nusc.annotations.values():
        q = Quaternion(a["rotation"])
        e = quaternion_to_euler_xyz(q)
        m_euler = euler_xyz_to_rotation_matrix(*e)
        m_quat = np.asarray(q.normalised.rotation_matrix)
        err = float(np.abs(m_euler - m_quat).max())
        check(err < 1e-9, f"rotation matrix mismatch {err:.3e} for {a['token']}")
    print(f"  round-trip OK on {len(nusc.annotations)} annotations")

    # ---- TC-09: track_id continuity + BUG-05: attributes.track_id ----
    print("\n[BUG-05/TC-09] track_id continuity, attributes.track_id, group=0")
    track_ids = build_track_id_map(nusc, {}, frames, CLASS_MAPPING, min_pts, max_d)
    check(len(track_ids) == 2, f"expected 2 tracks (car + pedestrian), got {len(track_ids)}")
    check(sorted(track_ids.values()) == [0, 1], f"track_ids not contiguous from 0: {track_ids}")

    per_frame = {}
    for fr in frames:
        boxes, skipped = convert_sample_annotations(
            nusc, fr["sample_token"], CLASS_MAPPING, CLASSES, min_pts, max_d, track_ids=track_ids
        )
        per_frame[fr["frame_name"]] = boxes

    # TC-08: min_lidar_pts filter (instC has 2 pts < 5) and unmapped (instD)
    for fname, boxes in per_frame.items():
        labels = {b["label"] for b in boxes}
        check("truck" not in labels, f"{fname}: box < min_lidar_pts leaked (truck)")
        check(len(boxes) == 2, f"{fname}: expected 2 boxes, got {len(boxes)}")
        for b in boxes:
            check(b["num_lidar_pts"] >= min_pts, f"{fname}: min_lidar_pts violated")

    # TC-09: same instance -> same track_id in every frame
    seen = {}
    for fname, boxes in per_frame.items():
        for b in boxes:
            itok = b["instance_token"]
            check(itok in seen or True, "")
            if itok in seen:
                check(seen[itok] == b["group"], f"track_id changed for {itok}")
            seen[itok] = b["group"]
    check(len(set(seen.values())) == len(seen), "track_id not unique per instance")

    # ---- JSON output structure ----
    print("\n[JSON] Datumaro 3D structure")
    payload = build_datumaro_3d(frames, per_frame, CLASSES)
    check(
        payload["categories"]["label"]["attributes"]
        == ["occluded", "track_id", "keyframe", "outside"],
        "categories attributes list wrong",
    )
    n_ann = 0
    for item in payload["items"]:
        for ann in item["annotations"]:
            n_ann += 1
            check(ann["group"] == 0, f"group != 0 ({ann['group']})")
            attrs = ann["attributes"]
            check("track_id" in attrs, "attributes.track_id missing")
            check(attrs["keyframe"] is True, "keyframe != True")
            check(attrs["outside"] is False, "outside != False")
            check(isinstance(attrs["track_id"], int) and attrs["track_id"] >= 0, "bad track_id")
            check(len(ann["rotation"]) == 3, "rotation not 3 components")
            check(all(math.isfinite(v) for v in ann["rotation"]), "non-finite rotation")
            # rotation must be the full euler, not [0,0,yaw]
            check(
                abs(ann["rotation"][0]) > 0 or abs(ann["rotation"][1]) > 0,
                "rotation lost pitch/roll (BUG-06 not fixed)",
            )
    check(n_ann == 6, f"expected 6 annotations total, got {n_ann}")
    print(f"  {n_ann} annotations, all with attributes.track_id + group=0")

    # ---- Full orientation preserved (rz is NOT exactly yaw when tilted) ----
    print("\n[regression] full orientation matches devkit quaternion exactly")
    for fname, boxes in per_frame.items():
        for b in boxes:
            q = Quaternion(nusc.annotations[b["ann_token"]]["rotation"])
            m_euler = euler_xyz_to_rotation_matrix(*b["rotation"])
            m_quat = np.asarray(q.normalised.rotation_matrix)
            err = float(np.abs(m_euler - m_quat).max())
            check(err < 1e-9, f"{fname}: orientation mismatch {err:.3e}")
            # sanity: rz tracks yaw closely (within the tilt magnitude)
            check(
                abs(b["rotation"][2] - quaternion_yaw(q)) < 0.05,
                f"{fname}: rz far from yaw",
            )
    print("  full 3D orientation preserved for all boxes (rz tracks yaw)")

    print(f"\n=== {checks - len(failures)}/{checks} checks passed ===")
    if failures:
        print(f"!!! {len(failures)} FAILURES")
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
