"""Offline parity checks. Run: python qa/studio_tests/test_drive_grading.py"""
from __future__ import annotations

import json
import math
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from converter.consensus_qa import build_student_vs_teacher_diff  # noqa: E402
from converter.grade_student import grade, rotation_matrix_xyz  # noqa: E402
from tools.studio_drive import _read_region, build_drive  # noqa: E402


def box(track=1, x=0, *, yaw=0, dz=0, label=0, outside=False):
    return {"type": "cuboid_3d", "label_id": label, "position": [x, 8, dz],
            "rotation": [0, 0, math.radians(yaw)], "scale": [4, 2, 2],
            "attributes": {"track_id": track, "outside": outside}}


def data(*frames):
    return {"categories": {"label": {"labels": [{"name": "car"}, {"name": "truck"}]}},
            "items": [{"id": f"frame_{i:06d}", "attr": {"frame": i}, "annotations": boxes}
                      for i, boxes in enumerate(frames)]}


class DriveGradingTests(unittest.TestCase):
    def test_native_map_crop_across_png_chunks(self):
        def chunk(kind, payload):
            return (struct.pack(">I", len(payload)) + kind + payload
                    + struct.pack(">I", zlib.crc32(kind+payload)))

        w, h = 141, 97
        header = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
        pixels = [bytes(255 if x % 9 < y % 8 else 0 for x in range(w)) for y in range(h)]
        lines = [b"\x01" + bytes((v - (row[i-1] if i else 0)) % 256 for i, v in enumerate(row))
                 if y % 2 else b"\x00" + row for y, row in enumerate(pixels)]
        data = zlib.compress(b"".join(lines))
        png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", data[:43])
               + chunk(b"IDAT", data[43:]) + chunk(b"IEND", b""))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "map.png"
            path.write_bytes(png)
            region = _read_region(path, (12, 7, 124, 69), (w, h))
        self.assertEqual(region.tobytes(), b"".join(row[12:124] for row in pixels[7:69]))

    def compare(self, gt, student, **options):
        report = grade(gt, student, **options)
        files = {Path("teacher"): gt, Path("student"): student}
        with patch("converter.consensus_qa.load_datumaro", side_effect=files.__getitem__):
            rows = build_student_vs_teacher_diff(Path("student"), Path("teacher"), report=report)
        graded = {f["frame"]: f for f in report["per_frame"]}
        self.assertEqual(set(rows), {f["id"] for f in gt["items"]})
        for fid, row in rows.items():
            self.assertEqual(row["graded"], fid in graded)
            self.assertEqual(row["stats"], graded.get(fid))
            if fid not in graded:
                self.assertFalse(row["issues"])
                continue
            for kind, key in (("miss", "fn"), ("fp", "fp")):
                self.assertEqual(sum(kind in e["kinds"] for e in row["issues"]), graded[fid][key])
            self.assertEqual(len(row["matched"]), graded[fid]["matched"])
        for p in report["worst_pairs"]:
            self.assertIn([p["ref_idx"], p["cmp_idx"]], rows[p["frame"]]["matched"])
        return report, list(rows.values())

    def test_moved_box_and_multi_criterion_match(self):
        report, rows = self.compare(data([box(), box(2, 10)]),
                                    data([box(2, 25), box(yaw=90, dz=.3, label=1)]))
        self.assertEqual((report["tp"], report["matched_pairs"], report["fn"], report["fp"]),
                         (0, 1, 1, 1))
        self.assertEqual(report["per_class"]["car"]["fn"], 1)
        issue = next(e for e in rows[0]["issues"] if "class" in e["kinds"])
        self.assertEqual(set(issue["kinds"]), {"class", "pos", "yaw", "bottom"})
        self.assertEqual(rows[0]["cmp"][issue["cmp_idx"]][1], 1)

    def test_advisories_do_not_count_as_extra_failures(self):
        student = box(None)
        student["scale"] = [2, 4, 2]
        report, rows = self.compare(data([box()]), data([student]), tracking="on")
        self.assertEqual(report["lw_swapped"], 1)
        self.assertEqual([e["kinds"] for e in rows[0]["warnings"]], [["swap"], ["noid"]])
        self.assertEqual([e["kinds"] for e in rows[0]["issues"]], [["pos"]])

    def test_rubric_rounding_and_tp(self):
        report, rows = self.compare(data([box()], [box()]),
                                    data([box(yaw=15.004, dz=.2004)], [box(yaw=15.006, dz=.2006)]))
        self.assertEqual(report["tp"], 2)
        self.assertFalse(rows[0]["issues"])
        self.assertEqual(set(rows[1]["issues"][0]["kinds"]), {"yaw", "bottom"})

    def test_tracking_after_gap_and_renamed_cvat_frames(self):
        gt = data([box()], [box(), box(2, 12)], [box()], [box()])
        student = data([box(8)], [], [box(9)], [box(None)])
        for i, item in enumerate(student["items"]):
            item["id"] = f"renamed_{i}"
        student["items"].reverse()
        report, rows = self.compare(gt, student, tracking="on")
        self.assertEqual(len(rows[1]["issues"]), 2)
        events = [e for row in rows for e in row["issues"] if "idsw" in e["kinds"]]
        self.assertEqual(events, report["tracking"]["events"])
        self.assertEqual([(e["frame"], e["track"], e["prev_track"], e["st_track"]) for e in events],
                         [("frame_000002", 1, 8, 9), ("frame_000003", 1, 9, None)])
        self.assertEqual(report["tracking"]["id_switches"], 2)

    def test_filtered_frames_and_local_replay(self):
        gt = data([box()], [box()])
        report, rows = self.compare(gt, data([box(outside=True)], [box(3, 10)]), only_annotated=True)
        self.assertEqual([r["graded"] for r in rows], [False, True])
        self.assertEqual(rows[0]["ref"][0][11], "hit")
        scene_key = {"pack_id": "default", "scene_id": "tiny"}
        scene = dict(scene_key, img_base_url="/files/data_pack/teacher/tiny/related_images/default",
                     frames=[{"id": f["id"], "cams": ["image_0.jpg"]} for f in gt["items"]])
        diff = dict(scene_key, frames={f["id"]: r for f, r in zip(gt["items"], rows)},
                    issues=[e for r in rows for e in r["issues"]], tracking=report["tracking"],
                    score_100=report["score_100"], grade=report)
        replay = build_drive(diff, scene, None, [], rotation_matrix_xyz)
        self.assertTrue(replay["localOnly"])
        self.assertEqual(replay["roads"], [])
        self.assertEqual([f["graded"] for f in replay["frames"]], [False, True])
        self.assertEqual(replay["frames"][1]["issues"], rows[1]["issues"])
        self.assertEqual(replay["frames"][1]["ref"][0][2:4], [0, -8])
        json.dumps(replay, allow_nan=False)
        blank, _ = self.compare(gt, data([], []), only_annotated=True)
        self.assertEqual(blank["frames_graded"], 0)


if __name__ == "__main__":
    unittest.main()
