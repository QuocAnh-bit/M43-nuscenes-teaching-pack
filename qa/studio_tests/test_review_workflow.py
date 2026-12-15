"""Teacher approval → training catalog → grading and 3D, using only temporary synthetic packs.

Run from the repository root: python qa/studio_tests/test_review_workflow.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools import m43_studio as studio  # noqa: E402


def annotations(x=None):
    boxes = [] if x is None else [
        {"id": 0, "label_id": 0, "type": "cuboid_3d", "attributes": {"track_id": 3},
         "position": [x, 12, 0], "rotation": [0, 0, 0], "scale": [4, 2, 2]}
    ]
    return {"categories": {"label": {"labels": [{"name": "car"}]}},
            "items": [{"id": "frame_000000", "attr": {"frame": 0}, "annotations": boxes}]}


def archive(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("annotations/default.json", json.dumps(data))
    return path


class ReviewWorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        data = self.work / "data_pack"
        state = studio.StudioState(data / "studio_state")
        config = self.work / "config.yaml"
        config.write_text("{}", encoding="utf-8")
        self.store = studio.ReviewStore(state.root)
        env = patch.multiple(studio, REPO_ROOT=self.work, DATA_PACK=data, PACKS_ROOT=data / "packs",
                             BASE_CONFIG_PATH=config, GRADING_OUT=data / "grading_runs", STATE=state,
                             REVIEWS=self.store, _SCENE_GT_CACHE={}, _DIFF_STORE={}, _NUSC_CACHE={},
                             _resolve_nusc_scene=lambda cfg, sid: (None, []))
        env.start()
        self.addCleanup(env.stop)
        # Reference pack uses the existing teacher ZIP path.
        self.teacher = archive(data / "teacher" / "official_teacher.zip", annotations(7))
        self.root = data / "packs" / "mine"
        self.root.mkdir(parents=True)
        (self.root / "SOURCE.txt").write_text("own", encoding="utf-8")
        for sid in ("target", "draft"):
            student = self.root / "student"
            sidecar = student / sid / "annotations" / "default.json"
            sidecar.parent.mkdir(parents=True)
            sidecar.write_text(json.dumps(annotations()), encoding="utf-8")
            with zipfile.ZipFile(student / f"{sid}_student.zip", "w") as zf:
                zf.writestr("pointcloud/frame_000000.pcd", b"fixture")
        # An old teacher ZIP in an own pack must never substitute for approval.
        archive(self.root / "teacher" / "target_teacher.zip", annotations(99))

    def candidate(self, x):
        data = annotations(x)
        src = self.work / "consensus_gt.json"
        src.write_text(json.dumps(data), encoding="utf-8")
        result = {"ok": True, "frames": ["frame_000000"], "consensus": {"boxes": 1}}
        return self.store.register("mine", "target", "upload", False, result, src,
                                   archive(self.work / "consensus_gt.zip", data), self.root)

    def test_catalog_return_then_approval(self):
        row = self.candidate(2)
        official, preparation = studio._catalogs()
        self.assertIn("mine", [p["id"] for p in preparation])
        self.assertEqual([p["id"] for p in official], ["default"])
        self.assertEqual(studio._answer("default", "official"), self.teacher)
        self.assertTrue(studio._render_drive("default", "official")["ok"])
        self.assertIsNone(studio._answer("mine", "target"))
        returned = self.store.decide(row["id"], "return", "Kiểm tra vị trí", self.root)
        self.assertEqual(returned["status"], "returned")
        self.assertIsNone(studio._answer("mine", "target"))
        self.store.decide(self.candidate(3)["id"], "approve", "", self.root)
        official, _ = studio._catalogs()
        pack = next(p for p in official if p["id"] == "mine")
        self.assertEqual(pack["student_zips"], ["target_student.zip"])
        self.assertEqual(pack["teacher_zips"], ["target_teacher.zip"])
        self.assertEqual(pack["approved_versions"], {"target": 1})
        self.assertIsNone(studio._answer("mine", "draft"))
        self.assertFalse(studio._render_drive("mine", "draft")["ok"])

    def test_zip_only_consensus_uses_lidar_order_without_student_labels(self):
        with zipfile.ZipFile(self.root / "student" / "raw_student.zip", "w") as zf:
            zf.writestr("annotations/default.json", json.dumps(annotations(99)))
            for idx in (1, 0):
                zf.writestr(f"pointcloud/frame_{idx:06}.pcd", b"fixture")
        frames = studio._load_scene_gt("mine", "raw")["frames"]
        self.assertEqual([f["id"] for f in frames], ["frame_000000", "frame_000001"])
        self.assertFalse(any(f["boxes"] for f in frames))
        self.assertFalse(studio._render_drive("mine", "raw")["ok"])
        ref = [["car", 3, 1, 12, 0, 4, 2, 2, 0, 0, 0, "hit"]]
        diff = {f["id"]: {"ref": ref, "cmp": []} for f in frames}
        did = studio._store_visual_diff("mine", "raw", "Draft", "Consensus", "Minority",
                                        diff, kind="consensus", mode="overview")
        drive = studio._drive_payload(did)["drive"]
        self.assertEqual([f["ref"][0][2] for f in drive["frames"]], [1, 1])
        self.assertIsNone(studio._answer("mine", "raw"))

    def test_candidate_preview_grading_and_version_cache(self):
        pending = self.candidate(1)
        self.assertFalse(studio._render_drive("mine", "target")["ok"])
        self.assertFalse(studio._load_scene_gt("mine", "target")["frames"][0]["boxes"])
        # A teacher may inspect the candidate while grading is still disabled.
        frames = {"frame_000000": {"ref": [["car", 3, 1, 12, 0, 4, 2, 2, 0, 0, 0, "hit"]],
                                   "cmp": [], "issues": []}}
        did = studio._store_visual_diff("mine", "target", "Draft", "Consensus", "Minority",
                                        frames, kind="consensus")
        self.assertEqual(studio._drive_payload(did)["drive"]["frames"][0]["ref"][0][2], 1)
        self.assertIsNone(studio._answer("mine", "target"))
        self.store.decide(pending["id"], "approve", "", self.root)
        v1 = studio._answer("mine", "target")
        preview = studio._render_drive("mine", "target")["drive"]
        self.assertTrue(preview["preview"])
        self.assertEqual(preview["frames"][0]["ref"][0][2], 1)
        submission = archive(self.work / "student.zip", annotations(1))
        report = studio.grade(studio.load_datumaro(v1), studio.load_datumaro(submission))
        self.assertEqual(report["score_100"], 100)
        diff = studio.build_student_vs_teacher_diff(submission, v1, report=report)
        graded = studio._store_visual_diff("mine", "target", "Grade", "Teacher GT", "Student",
                                           diff, report=report)
        candidate = self.candidate(10)
        self.assertEqual(studio._answer("mine", "target"), v1)
        self.store.decide(candidate["id"], "approve", "", self.root)
        self.assertEqual(studio._answer("mine", "target", 1), v1)
        self.assertNotEqual(studio._answer("mine", "target"), v1)
        self.assertEqual(studio._render_drive("mine", "target")["drive"]["frames"][0]["ref"][0][2], 10)
        historic = studio._drive_payload(graded)["drive"]
        self.assertEqual(historic["score"], 100)
        self.assertEqual(historic["frames"][0]["ref"][0][2], 1)
        self.assertEqual(historic["frames"][0]["cmp"][0][2], 1)


if __name__ == "__main__":
    unittest.main()
