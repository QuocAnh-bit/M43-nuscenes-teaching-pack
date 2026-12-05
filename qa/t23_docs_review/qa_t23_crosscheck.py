"""T23 - Rà soát chéo tài liệu instructions/ với gói dữ liệu chính thức (T19) và số liệu verify_gt.py.

Cách chạy (từ gốc repo):
    python qa/t23_docs_review/qa_t23_crosscheck.py \
        --packs data_pack/t23_official \
        --docs instructions \
        --out qa/t23_docs_review/t23_crosscheck.json

--packs: thư mục chứa 4 ZIP tải từ Drive "M43-T19-Official-Teaching-Pack" + MANIFEST.json + build_summary.json.
--docs : thư mục instructions/ cần rà (ví dụ bản trên nhánh của TV5).
Thêm --no-verify để bỏ bước chạy lại verify_gt.py (cần nuScenes-mini gốc ở ./data/nuScenes-mini).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from converter.verify_gt import count_points_in_box, read_pcd_xyz, verify_scene_gt  # noqa: E402

SCENES = ["scene_01_easy", "scene_02_hard"]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_packs(packs: Path, config: dict) -> dict:
    manifest = json.loads((packs / "MANIFEST.json").read_text(encoding="utf-8"))
    out: dict = {"zips": {}, "scenes": {}}
    for entry in manifest["packs"]:
        name = Path(entry["file"].replace("\\", "/")).name
        z = packs / name
        r = {"exists": z.exists()}
        if z.exists():
            r["sha256_ok"] = sha256(z) == entry["sha256"]
            r["size_mib"] = round(z.stat().st_size / 2**20, 2)
            r["size_mib_ok"] = abs(r["size_mib"] - entry["size_mb"]) < 0.01
            names = zipfile.ZipFile(z).namelist()
            r["pcd"] = sum(n.endswith(".pcd") for n in names)
            r["jpg"] = sum(n.endswith(".jpg") for n in names)
            r["json"] = [n for n in names if n.endswith(".json")]
            r["counts_ok"] = r["pcd"] == entry["pcd_count"] and r["jpg"] == entry["image_count"]
            if entry["role"] == "student":
                r["no_gt_leak"] = not r["json"] and not any("annotation" in n for n in names)
        out["zips"][name] = r

    classes = config["classes"]
    max_d = float(config["filtering"]["max_distance_m"])
    min_pts = int(config["filtering"]["min_lidar_pts"])
    for sid in SCENES:
        st = zipfile.ZipFile(packs / f"{sid}_student.zip")
        te = zipfile.ZipFile(packs / f"{sid}_teacher.zip")
        s = {}
        # student / teacher dùng chung dữ liệu
        pcd_same = all(
            st.read(f"pointcloud/{Path(n).name}") == te.read(n)
            for n in te.namelist() if n.endswith(".pcd")
        )
        img_same = all(
            st.read(f"related_images/{n.split('/')[2]}_pcd/CAM_FRONT.jpg") == te.read(n)
            for n in te.namelist() if n.endswith(".jpg")
        )
        s["student_teacher_media_identical"] = pcd_same and img_same
        d = json.loads(te.read("annotations/default.json"))
        labels = [c["name"] for c in d["categories"]["label"]["labels"]]
        s["label_order_matches_config"] = labels == classes
        s["label_attributes"] = d["categories"]["label"].get("attributes")
        s["frames"] = len(d["items"])
        per_class, tracks, occl = Counter(), defaultdict(set), Counter()
        frames_of_track = defaultdict(list)
        dists, pts_min, low_pts = [], None, []
        with tempfile.TemporaryDirectory() as tmp:
            for it in d["items"]:
                pcd = Path(tmp) / "f.pcd"
                pcd.write_bytes(te.read(f"point_clouds/default/{it['point_cloud']['path']}"))
                xyz = read_pcd_xyz(pcd)
                fidx = int(it["id"].split("_")[-1])
                for a in it["annotations"]:
                    lab = labels[a["label_id"]]
                    per_class[lab] += 1
                    tid = a["attributes"]["track_id"]
                    tracks[lab].add(tid)
                    frames_of_track[tid].append(fidx)
                    occl[bool(a["attributes"].get("occluded"))] += 1
                    dists.append(float(np.hypot(a["position"][0], a["position"][1])))
                    n = count_points_in_box(xyz, a["position"], a["rotation"], a["scale"])
                    pts_min = n if pts_min is None else min(pts_min, n)
                    if n < min_pts:
                        low_pts.append((it["id"], lab, tid, n))
        s["boxes"] = sum(per_class.values())
        s["boxes_per_class"] = dict(per_class)
        s["tracks"] = sum(len(v) for v in tracks.values())
        s["tracks_per_class"] = {k: len(v) for k, v in tracks.items()}
        s["classes_present"] = [c for c in classes if per_class[c]]
        s["occluded_true"] = occl[True]
        s["max_xy_distance_m"] = round(max(dists), 2)
        s["distance_ok"] = max(dists) <= max_d + 1e-6
        s["min_points_in_box"] = pts_min
        s["boxes_below_min_pts"] = low_pts[:10]
        s["boxes_below_min_pts_count"] = len(low_pts)
        gaps = {t: f for t, f in frames_of_track.items() if max(f) - min(f) + 1 != len(set(f))}
        s["tracks_with_gaps"] = len(gaps)
        out["scenes"][sid] = s
    return out


def run_verify(packs: Path, config: dict) -> dict:
    res = {}
    for sc in config["scenes"]:
        sid = sc["id"]
        with tempfile.TemporaryDirectory() as tmp:
            zipfile.ZipFile(packs / f"{sid}_teacher.zip").extractall(tmp)
            r = verify_scene_gt(config, sc, Path(tmp))
        res[sid] = {k: r.get(k) for k in ("passed", "mean_point_error_pct", "max_point_error_pct", "frames", "boxes_json", "boxes_gt", "boxes_matched", "tracks", "max_center_err_m", "max_rotation_err_deg")}
    return res


IMG_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)#]+)\)")


def check_docs(docs: Path, build_pack_src: str) -> dict:
    out = {}
    flags = set(re.findall(r'"(--[a-z-]+)"', build_pack_src))
    for md in sorted(docs.glob("*.md")):
        text = md.read_text(encoding="utf-8")
        lines = text.splitlines()
        r = {
            "todo_lines": [i + 1 for i, l in enumerate(lines) if "TODO" in l],
            "skeleton_status_lines": [i + 1 for i, l in enumerate(lines) if "KHUNG (T12)" in l],
            "tab_char_lines": [i + 1 for i, l in enumerate(lines) if "\t" in l],
            "broken_images": [],
            "broken_links": [],
            "unknown_cli_flags": [],
        }
        for i, l in enumerate(lines):
            for target in IMG_RE.findall(l):
                if not target.startswith("http") and not (md.parent / target).exists():
                    r["broken_images"].append((i + 1, target))
            for target in LINK_RE.findall(l):
                if not target.startswith("http") and not (md.parent / target).exists():
                    r["broken_links"].append((i + 1, target))
            if "build_pack.py" in l:
                for f in re.findall(r"(--[a-z-]+)", l):
                    if f not in flags:
                        r["unknown_cli_flags"].append((i + 1, f))
        out[md.name] = r
    out["empty_files"] = [str(p.relative_to(docs)) for p in docs.rglob("*") if p.is_file() and p.stat().st_size == 0]
    out["build_pack_flags"] = sorted(flags)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--packs", type=Path, default=Path("data_pack/t23_official"))
    ap.add_argument("--docs", type=Path, default=Path("instructions"))
    ap.add_argument("--config", type=Path, default=Path("converter/config.yaml"))
    ap.add_argument("--out", type=Path, default=Path("qa/t23_docs_review/t23_crosscheck.json"))
    ap.add_argument("--build-pack", type=Path, default=REPO / "converter" / "build_pack.py",
                    help="build_pack.py dùng để đối chiếu cờ CLI trong tài liệu")
    ap.add_argument("--no-verify", action="store_true")
    a = ap.parse_args()
    config = yaml.safe_load(a.config.read_text(encoding="utf-8"))
    report = {"packs": check_packs(a.packs, config)}
    if not a.no_verify:
        report["verify_gt"] = run_verify(a.packs, config)
    report["docs"] = check_docs(a.docs, a.build_pack.read_text(encoding="utf-8"))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
