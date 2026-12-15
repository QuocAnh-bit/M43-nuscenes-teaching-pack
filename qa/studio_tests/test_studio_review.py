"""Synthetic GT review regression tests. Run python qa/studio_tests/test_studio_review.py."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.studio_review import ReviewStore  # noqa: E402


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        work = Path(tmp.name)
        self.state = work / "studio_state"
        self.store = ReviewStore(self.state)
        self.root = work / "user_pack"
        (self.root / "student").mkdir(parents=True)
        (self.root / "SOURCE.txt").write_text("own", encoding="utf-8")
        self.student = self.root / "student" / "seq_student.zip"
        with zipfile.ZipFile(self.student, "w") as zf:
            for i in (2, 0, 1):
                zf.writestr(f"pointcloud/frame_{i:06d}.pcd", b"fixture")
        self.src = work / "consensus_gt.json"
        self.archive = work / "consensus_gt.zip"
        self.data = {
            "categories": {"label": {"labels": [{"name": "car"}]}},
            "items": [{"id": "frame_000001", "attr": {"frame": 1}, "annotations": [
                {"type": "cuboid_3d", "label_id": 0, "attributes": {"track_id": 7},
                 "position": [0, 10, 0], "rotation": [0, 0, 0], "scale": [4, 2, 2]}
            ]}],
        }
        self.result = {"ok": True, "frames": [f"frame_{i:06d}" for i in range(3)],
                       "consensus": {"boxes": 1}}

    def candidate(self, source="upload", demo=False, sid="seq"):
        self.src.write_text(json.dumps(self.data), encoding="utf-8")
        with zipfile.ZipFile(self.archive, "w") as zf:
            zf.writestr("annotations/default.json", self.src.read_bytes())
        return self.store.register("user_pack", sid, source, demo, self.result,
                                   self.src, self.archive, self.root)

    def approve(self, row):
        return self.store.decide(row["id"], "approve", "", self.root)

    def active(self, version=None):
        return self.store.approved("user_pack", "seq", self.root, version)

    def test_private_version_and_padded_frames(self):
        row = self.candidate()
        self.assertEqual(row["status"], "pending")
        self.assertIsNone(self.active())
        self.src.write_text("changed after registration", encoding="utf-8")
        self.approve(row)
        self.store = ReviewStore(self.state)
        path = self.active()
        self.assertEqual(path, self.state / "reviews" / row["id"] / "seq_teacher.zip")
        self.assertFalse((self.root / "teacher").exists())
        with zipfile.ZipFile(path) as zf:
            self.assertEqual(zf.namelist(), ["annotations/default.json"])
            items = json.loads(zf.read("annotations/default.json"))["items"]
        self.assertEqual([i["id"] for i in items], self.result["frames"])
        self.assertEqual([len(i["annotations"]) for i in items], [0, 1, 0])
        self.assertEqual(self.store.version("user_pack", "seq", self.root), 1)
        self.assertNotIn("_digest", self.store.list()[0])
        self.assertIsNone(self.store.approved("other_pack", "seq", self.root))

    def test_return_and_replacement(self):
        first = self.approve(self.candidate())
        v1 = self.active()
        rejected = self.candidate()
        with self.assertRaises(ValueError):
            self.store.decide(rejected["id"], "return", "  ", self.root)
        out = self.store.decide(rejected["id"], "return", "  Thiếu xe  ", self.root)
        self.assertEqual((out["status"], out["note"]), ("returned", "Thiếu xe"))
        with self.assertRaises(ValueError):
            self.approve(rejected)
        self.assertEqual(self.active(), v1)
        newer = self.candidate()
        self.assertEqual(self.active(), v1)
        self.assertEqual(self.approve(newer)["version"], 2)
        self.assertEqual(self.store.get(first["id"])["status"], "superseded")
        self.assertEqual(self.active(1), v1)
        self.assertNotEqual(self.active(), v1)
        self.assertIsNone(self.active(3))

    def test_demo_and_reference_never_approved(self):
        for row in (self.candidate("demo"), self.candidate("sim"), self.candidate(demo=True),
                    self.candidate(sid="vf_mau15")):
            self.assertEqual(row["status"], "demo")
            with self.assertRaises(ValueError):
                self.approve(row)
        (self.root / "SOURCE.txt").write_text("nuscenes", encoding="utf-8")
        ref = self.candidate()
        self.assertEqual(ref["status"], "reference")
        with self.assertRaises(ValueError):
            self.approve(ref)
        self.assertIsNone(self.active())

    def test_reject_empty_invalid_or_mismatched(self):
        item = self.data["items"][0]
        item["id"] = "unrelated"
        with self.assertRaises(ValueError):
            self.candidate()
        item["id"] = "frame_000001"
        item["annotations"][0]["scale"][0] = -1
        with self.assertRaises(ValueError):
            self.candidate()
        item["annotations"] = []
        self.result["consensus"]["boxes"] = 0
        with self.assertRaises(ValueError):
            self.candidate()
        self.assertFalse(self.store.list())

    def test_stale_pack(self):
        self.approve(self.candidate())
        pending = self.candidate()
        with zipfile.ZipFile(self.student, "a") as zf:
            zf.writestr("pointcloud/frame_000003.pcd", b"new")
        self.assertIsNone(self.active())
        self.assertIsNone(self.active(1))
        self.assertIsNone(self.store.version("user_pack", "seq", self.root))
        with self.assertRaises(ValueError):
            self.approve(pending)

    def test_changed_snapshot(self):
        self.approve(self.candidate())
        self.active().write_bytes(b"tampered")
        self.assertIsNone(self.active())

    def test_parallel_approval(self):
        rows = [self.candidate() for _ in range(2)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            versions = sorted(r["version"] for r in pool.map(self.approve, rows))
        self.assertEqual(versions, [1, 2])
        self.assertEqual(sum(r["status"] == "approved" for r in self.store.list()), 1)


if __name__ == "__main__":
    unittest.main()
