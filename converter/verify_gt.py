#!/usr/bin/env python3
"""T15 — Do GT fidelity tu dong cho goi teacher (File Owner: TV4 — Rule R03 / R04).

Interface khoa o build_pack.py:
    verify_scene_gt(config: dict, scene_cfg: dict, teacher_dir: Path) -> dict
        Tra ve {"mean_point_error_pct": float, "passed": bool, ...}

Cach do (doc lap voi convert_annotations.py, lay GT truc tiep tu nuscenes-devkit):
  1. Doc `annotations/default.json` + `point_clouds/default/<frame>.pcd` trong thu muc teacher (staging).
  2. Lay GT nuScenes cua tung keyframe da doi sang he LIDAR_TOP bang `nusc.get_sample_data()`,
     loc theo config (class_mapping, min_lidar_pts, max_distance_m).
  3. Ghep tung box JSON voi box GT gan nhat (theo tam), roi do:
       - so diem LiDAR trong box JSON (dung DU 3 GOC: R = Rx(rx)·Ry(ry)·Rz(rz), quy uoc CVAT/Datumaro 3D)
         so voi `num_lidar_pts` goc  -> mean_point_error_pct (KPI Pilot < 1%);
       - lech tam, lech kich thuoc (scale = [l, w, h]), lech goc xoay (goc giua 2 ma tran xoay);
       - dung class, du so box moi frame;
       - track_id: moi track_id ung voi dung 1 instance nuScenes va nguoc lai (BUG-05).
  4. Ghi bao cao `verify_report.json` vao thu muc teacher.

Luu y BUG-07: do tren JSON dau ra cua converter (6 chu so thap phan). Sau khi qua CVAT, gia tri bi
lam tron 0.01 nen chi kiem tra bang nguong, khong dung con so nay.

Chay doc lap (TC-10), sau khi da build goi:
    python converter/build_pack.py
    python converter/verify_gt.py --config converter/config.yaml
Hoac trong pipeline:
    python converter/build_pack.py --verify
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Nguong mac dinh; co the ghi de trong config.yaml muc `verification`.
DEFAULT_THRESHOLDS = {
    "max_point_error_pct": 1.0,   # KPI Pilot: sai so so diem trung binh < 1%
    "max_center_err_m": 0.01,     # lech tam toi da (m)
    "max_size_err_m": 0.01,       # lech kich thuoc toi da (m)
    "max_rotation_err_deg": 0.6,  # lech goc xoay toi da (do)
    "match_radius_m": 0.5,        # ban kinh ghep box JSON <-> GT
}

_NUSC_CACHE: dict[tuple[str, str], Any] = {}


# ---------------------------------------------------------------- helpers
def _thresholds(config: dict[str, Any]) -> dict[str, float]:
    th = dict(DEFAULT_THRESHOLDS)
    for k, v in (config.get("verification") or {}).items():
        if k in th:
            th[k] = float(v)
    return th


def _load_nuscenes(config: dict[str, Any]):
    from nuscenes.nuscenes import NuScenes

    root = Path(config["paths"]["nuscenes_dataroot"])
    if not root.is_absolute():
        root = (REPO_ROOT / root).resolve()
    ver = config["paths"].get("nuscenes_version", "v1.0-mini")
    key = (str(root), ver)
    if key not in _NUSC_CACHE:
        _NUSC_CACHE[key] = NuScenes(version=ver, dataroot=str(root), verbose=False)
    return _NUSC_CACHE[key]


def rotation_matrix_xyz(rx: float, ry: float, rz: float) -> np.ndarray:
    """R = Rx(rx) · Ry(ry) · Rz(rz) — quy uoc cuboid 3D cua CVAT/Datumaro 3D."""
    cx, sx = np.cos(rx), np.sin(rx)
    cy, sy = np.cos(ry), np.sin(ry)
    cz, sz = np.cos(rz), np.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rx @ Ry @ Rz


def count_points_in_box(points_xyz: np.ndarray, center, rotation, scale) -> int:
    """Dem diem nam trong cuboid (center, rotation=[rx, ry, rz], scale=[l, w, h])."""
    R = rotation_matrix_xyz(*rotation)
    local = (points_xyz - np.asarray(center)) @ R  # = R^T · (p - c)
    half = np.asarray(scale) / 2.0
    return int(np.all(np.abs(local) <= half, axis=1).sum())


def rotation_angle_deg(R1: np.ndarray, R2: np.ndarray) -> float:
    """Goc nho nhat giua 2 ma tran xoay (do)."""
    cos = (np.trace(R1.T @ R2) - 1.0) / 2.0
    return float(np.degrees(np.arccos(np.clip(cos, -1.0, 1.0))))


def read_pcd_xyz(pcd_path: Path) -> np.ndarray:
    """Doc file .pcd (DATA ascii hoac binary, truong float32) -> mang (N, 3)."""
    raw = pcd_path.read_bytes()
    end = raw.index(b"DATA")
    end = raw.index(b"\n", end) + 1
    header = raw[:end].decode("ascii", errors="ignore")
    fields = re.search(r"FIELDS (.+)", header).group(1).split()
    n = int(re.search(r"POINTS (\d+)", header).group(1))
    mode = re.search(r"DATA (\w+)", header).group(1)
    if mode == "binary":
        pts = np.frombuffer(raw[end:end + n * 4 * len(fields)], dtype="<f4").reshape(n, len(fields))
    elif mode == "ascii":
        pts = np.loadtxt(raw[end:].decode().splitlines(), dtype=np.float32).reshape(n, len(fields))
    else:
        raise ValueError(f"{pcd_path}: DATA {mode} chua ho tro")
    idx = [fields.index(a) for a in ("x", "y", "z")]
    return pts[:, idx].astype(np.float64)


def _gt_boxes_for_sample(nusc, sample, config):
    """GT da loc, o he LIDAR_TOP: list[(box, ann_record, mapped_class)]."""
    cmap = config["class_mapping"]
    filt = config["filtering"]
    min_pts = int(filt.get("min_lidar_pts", 1))
    max_d = float(filt.get("max_distance_m", 1e9))
    lidar_token = sample["data"][config["sensors"].get("lidar_channel", "LIDAR_TOP")]
    _, boxes, _ = nusc.get_sample_data(lidar_token)
    out = []
    for b in boxes:
        ann = nusc.get("sample_annotation", b.token)
        cls = cmap.get(b.name)
        if cls is None or ann["num_lidar_pts"] < min_pts:
            continue
        if float(np.hypot(b.center[0], b.center[1])) > max_d:
            continue
        out.append((b, ann, cls))
    return out


# ---------------------------------------------------------------- main API
def verify_scene_gt(config: dict[str, Any], scene_cfg: dict[str, Any], teacher_dir: Path) -> dict[str, Any]:
    """Do GT fidelity cho 1 scene. Interface khoa o build_pack.py (R04)."""
    teacher_dir = Path(teacher_dir)
    th = _thresholds(config)
    ann_path = teacher_dir / "annotations" / "default.json"
    if not ann_path.exists():
        raise FileNotFoundError(f"Khong thay {ann_path}. Chay `python converter/build_pack.py` truoc.")
    data = json.loads(ann_path.read_text(encoding="utf-8"))
    labels = [l["name"] for l in data["categories"]["label"]["labels"]]
    classes = list(config["classes"])

    nusc = _load_nuscenes(config)
    scene = next(s for s in nusc.scene if s["name"] == scene_cfg["nuscenes_name"])
    sample_tokens = []
    tok = scene["first_sample_token"]
    while tok:
        sample_tokens.append(tok)
        tok = nusc.get("sample", tok)["next"]

    pt_err, center_err, size_err, rot_err = [], [], [], []
    issues: list[str] = []
    n_json = n_gt = n_matched = 0
    class_wrong = 0
    track_to_inst: dict[int, set] = {}
    inst_to_track: dict[str, set] = {}
    missing_track = 0
    worst: list[tuple] = []

    for item in data["items"]:
        frame = item["id"]
        m = re.search(r"(\d+)$", frame)
        fi = int(item.get("attr", {}).get("frame", int(m.group(1)) if m else 0))
        if fi >= len(sample_tokens):
            issues.append(f"{frame}: khong co keyframe tuong ung trong {scene['name']}")
            continue
        sample = nusc.get("sample", sample_tokens[fi])
        gt = _gt_boxes_for_sample(nusc, sample, config)
        pcd_path = teacher_dir / "point_clouds" / "default" / item["point_cloud"]["path"]
        if not pcd_path.exists():
            issues.append(f"{frame}: thieu {pcd_path.name}")
            continue
        pts = read_pcd_xyz(pcd_path)

        anns = item["annotations"]
        n_json += len(anns)
        n_gt += len(gt)
        if len(anns) != len(gt):
            issues.append(f"{frame}: {len(anns)} box JSON / {len(gt)} box GT")
        used = set()
        for a in anns:
            c = np.asarray(a["position"], dtype=float)
            best, best_d = None, None
            for j, (b, _, _) in enumerate(gt):
                if j in used:
                    continue
                d = float(np.linalg.norm(b.center - c))
                if best_d is None or d < best_d:
                    best, best_d = j, d
            if best is None or best_d > th["match_radius_m"]:
                issues.append(f"{frame}: box id={a.get('id')} khong ghep duoc voi GT")
                continue
            used.add(best)
            n_matched += 1
            b, ann, cls = gt[best]

            if labels[a["label_id"]] != cls or labels[a["label_id"]] not in classes:
                class_wrong += 1
            w, l, h = b.wlh
            center_err.append(best_d)
            size_err.append(float(np.max(np.abs(np.asarray(a["scale"]) - np.array([l, w, h])))))
            rot_err.append(rotation_angle_deg(rotation_matrix_xyz(*a["rotation"]), b.orientation.rotation_matrix))

            n_in = count_points_in_box(pts, a["position"], a["rotation"], a["scale"])
            e = abs(n_in - ann["num_lidar_pts"]) / ann["num_lidar_pts"] * 100.0
            pt_err.append(e)
            if e > 0:
                worst.append((round(e, 2), frame, cls, ann["num_lidar_pts"], n_in))

            tid = (a.get("attributes") or {}).get("track_id")
            if tid is None:
                missing_track += 1
            else:
                track_to_inst.setdefault(int(tid), set()).add(ann["instance_token"])
                inst_to_track.setdefault(ann["instance_token"], set()).add(int(tid))

    split_tracks = sum(1 for v in track_to_inst.values() if len(v) > 1)
    split_inst = sum(1 for v in inst_to_track.values() if len(v) > 1)
    mean_pt = float(np.mean(pt_err)) if pt_err else float("nan")

    checks = {
        "point_error_ok": bool(pt_err) and mean_pt < th["max_point_error_pct"],
        "all_boxes_matched": n_matched == n_json == n_gt,
        "class_ok": class_wrong == 0,
        "center_ok": bool(center_err) and max(center_err) <= th["max_center_err_m"],
        "size_ok": bool(size_err) and max(size_err) <= th["max_size_err_m"],
        "rotation_ok": bool(rot_err) and max(rot_err) <= th["max_rotation_err_deg"],
        "track_id_ok": missing_track == 0 and split_tracks == 0 and split_inst == 0,
    }
    report = {
        "scene_id": scene_cfg["id"],
        "nuscenes_name": scene_cfg["nuscenes_name"],
        "frames": len(data["items"]),
        "boxes_json": n_json,
        "boxes_gt": n_gt,
        "boxes_matched": n_matched,
        "mean_point_error_pct": round(mean_pt, 4),
        "max_point_error_pct": round(float(np.max(pt_err)), 2) if pt_err else None,
        "boxes_with_point_error": int(sum(e > 0 for e in pt_err)),
        "max_center_err_m": float(max(center_err)) if center_err else None,
        "max_size_err_m": float(max(size_err)) if size_err else None,
        "max_rotation_err_deg": float(max(rot_err)) if rot_err else None,
        "class_wrong": class_wrong,
        "tracks": len(track_to_inst),
        "boxes_missing_track_id": missing_track,
        "tracks_with_many_instances": split_tracks,
        "instances_with_many_tracks": split_inst,
        "thresholds": th,
        "checks": checks,
        "passed": all(checks.values()),
        "worst_boxes": sorted(worst, reverse=True)[:5],
        "issues": issues[:20],
    }
    (teacher_dir / "verify_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


# ---------------------------------------------------------------- CLI (TC-10)
def _print_report(r: dict[str, Any]) -> None:
    ok = "PASS" if r["passed"] else "FAIL"
    print(f"[{ok}] {r['scene_id']} ({r['nuscenes_name']}): {r['frames']} frame, "
          f"{r['boxes_matched']}/{r['boxes_gt']} box ghep duoc")
    print(f"   sai so so diem TB = {r['mean_point_error_pct']}% (nguong < {r['thresholds']['max_point_error_pct']}%), "
          f"max = {r['max_point_error_pct']}%, {r['boxes_with_point_error']} box lech")
    print(f"   lech tam max = {r['max_center_err_m']:.2e} m | kich thuoc max = {r['max_size_err_m']:.2e} m | "
          f"goc xoay max = {r['max_rotation_err_deg']:.2e} do")
    print(f"   class sai = {r['class_wrong']} | track = {r['tracks']}, thieu track_id = {r['boxes_missing_track_id']}, "
          f"track lan instance = {r['tracks_with_many_instances']}, instance tach track = {r['instances_with_many_tracks']}")
    failed = [k for k, v in r["checks"].items() if not v]
    if failed:
        print(f"   check FAIL: {failed}")
    for line in r["issues"][:5]:
        print(f"   - {line}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="T15 — verify GT fidelity cua goi teacher (TC-10)")
    ap.add_argument("--config", type=Path, default=Path("converter/config.yaml"))
    ap.add_argument("--scene", help="Chi kiem tra 1 scene id (vd scene_01_easy)")
    args = ap.parse_args(argv)

    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    teacher_root = Path(config["paths"]["teacher_dir"])
    reports, all_pts = [], []
    for scene_cfg in config["scenes"]:
        if args.scene and scene_cfg["id"] != args.scene:
            continue
        r = verify_scene_gt(config, scene_cfg, teacher_root / scene_cfg["id"])
        _print_report(r)
        reports.append(r)
        all_pts.append((r["mean_point_error_pct"], r["boxes_matched"]))

    if not reports:
        print("Khong co scene nao duoc kiem tra.")
        return 1
    total = sum(n for _, n in all_pts)
    overall = sum(e * n for e, n in all_pts) / total if total else float("nan")
    passed = all(r["passed"] for r in reports)
    print(f"== TONG: sai so so diem TB (theo so box) = {overall:.4f}% | {'PASS' if passed else 'FAIL'} TC-10")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
