#!/usr/bin/env python3
"""T04 — Tao task mau CVAT 3D tu 1 keyframe nuScenes-mini (File Owner: TV4).

Doc converter/config.yaml de dung CHUNG class_mapping, thu tu classes, min_lidar_pts,
max_distance_m va frame_name_template voi pipeline cua nhom.

Dau ra:
  <out_zip>   goi upload CVAT:
                pointcloud/<frame>.pcd                      (x y z intensity, bo cot ring_index)
                related_images/<frame>_pcd/CAM_FRONT.jpg
  <gt_json>   GT da doi sang he LiDAR (Global -> Ego -> LiDAR), da gom class & loc,
              kem label_id (0-based theo config.classes) va so diem dem lai trong box.

Chi can numpy + pyquaternion + pyyaml (khong can nuscenes-devkit).
Cach chay (tu thu muc goc repo):
  python samples/make_sample_task.py --scene scene-0061 --frame 17 \
      --out-zip data/t04_sample/sample.zip --gt-json samples/gt_lidar_frame_000017.json
"""
import argparse, json, os, shutil, tempfile, zipfile
import numpy as np
import yaml
from pyquaternion import Quaternion

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="converter/config.yaml")
ap.add_argument("--scene", default="scene-0061")
ap.add_argument("--frame", type=int, default=17, help="chi so keyframe trong scene (0-based)")
ap.add_argument("--out-zip", default="data/t04_sample/sample.zip")
ap.add_argument("--gt-json", default="samples/gt_lidar_frame_000017.json")
args = ap.parse_args()

cfg = yaml.safe_load(open(args.config, encoding="utf-8"))
root = cfg["paths"]["nuscenes_dataroot"]
ver = cfg["paths"]["nuscenes_version"]
classes = cfg["classes"]
cmap = cfg["class_mapping"]
min_pts = cfg["filtering"]["min_lidar_pts"]
max_dist = cfg["filtering"]["max_distance_m"]
frame_name = cfg["sensors"]["frame_name_template"].format(index=args.frame)

T = lambda n: json.load(open(f"{root}/{ver}/{n}.json"))
scene = next(s for s in T("scene") if s["name"] == args.scene)
samples = {s["token"]: s for s in T("sample")}
sd_all = T("sample_data")
ego = {e["token"]: e for e in T("ego_pose")}
cs = {c["token"]: c for c in T("calibrated_sensor")}
inst = {i["token"]: i for i in T("instance")}
cat = {c["token"]: c["name"] for c in T("category")}

st = scene["first_sample_token"]
for _ in range(args.frame):
    st = samples[st]["next"]
lid = next(d for d in sd_all if d["sample_token"] == st and d["filename"].startswith("samples/LIDAR_TOP/"))
cam = next(d for d in sd_all if d["sample_token"] == st and d["filename"].startswith("samples/CAM_FRONT/"))

# .pcd.bin nuScenes = 5 float32/diem (x, y, z, intensity, ring_index) -> giu 4 cot dau
pts = np.fromfile(f"{root}/{lid['filename']}", dtype=np.float32).reshape(-1, 5)[:, :4]
e, c = ego[lid["ego_pose_token"]], cs[lid["calibrated_sensor_token"]]

gts, skipped = [], {"unmapped": 0, "few_points": 0, "too_far": 0}
for a in T("sample_annotation"):
    if a["sample_token"] != st:
        continue
    raw_cls = cat[inst[a["instance_token"]]["category_token"]]
    cls = cmap.get(raw_cls)
    if cls is None:
        skipped["unmapped"] += 1; continue
    if a["num_lidar_pts"] < min_pts:
        skipped["few_points"] += 1; continue
    # Global -> Ego -> LiDAR
    center = Quaternion(e["rotation"]).inverse.rotate(np.array(a["translation"]) - np.array(e["translation"]))
    q = Quaternion(e["rotation"]).inverse * Quaternion(a["rotation"])
    center = Quaternion(c["rotation"]).inverse.rotate(center - np.array(c["translation"]))
    q = Quaternion(c["rotation"]).inverse * q
    dist = float(np.hypot(center[0], center[1]))
    if dist > max_dist:
        skipped["too_far"] += 1; continue
    w, l, h = a["size"]                       # nuScenes: width, length, height
    yaw = float(q.yaw_pitch_roll[0])          # radian quanh truc Z
    loc = (pts[:, :3] - center) @ q.rotation_matrix
    counted = int(np.sum((abs(loc[:, 0]) <= l / 2) & (abs(loc[:, 1]) <= w / 2) & (abs(loc[:, 2]) <= h / 2)))
    gts.append(dict(
        ann_token=a["token"], instance_token=a["instance_token"], nuscenes_class=raw_cls,
        label=cls, label_id=classes.index(cls),
        position=[float(x) for x in center], rotation=[0.0, 0.0, yaw], scale=[l, w, h],
        num_lidar_pts=a["num_lidar_pts"], counted_pts=counted, dist_m=round(dist, 2)))
gts.sort(key=lambda g: (g["label_id"], g["dist_m"]))

with tempfile.TemporaryDirectory() as work:
    os.makedirs(f"{work}/pointcloud")
    os.makedirs(f"{work}/related_images/{frame_name}_pcd")
    with open(f"{work}/pointcloud/{frame_name}.pcd", "w") as f:
        f.write("VERSION 0.7\nFIELDS x y z intensity\nSIZE 4 4 4 4\nTYPE F F F F\nCOUNT 1 1 1 1\n"
                f"WIDTH {len(pts)}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {len(pts)}\nDATA ascii\n")
        np.savetxt(f, pts, fmt="%.4f")
    shutil.copy(f"{root}/{cam['filename']}", f"{work}/related_images/{frame_name}_pcd/CAM_FRONT.jpg")
    os.makedirs(os.path.dirname(args.out_zip) or ".", exist_ok=True)
    with zipfile.ZipFile(args.out_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for dp, _, fs in os.walk(work):
            for fn in fs:
                full = os.path.join(dp, fn)
                z.write(full, os.path.relpath(full, work))

json.dump(dict(scene=args.scene, frame_index=args.frame, frame_name=frame_name, sample_token=st,
               classes=classes, skipped=skipped, boxes=gts), open(args.gt_json, "w"), indent=1)

print(f"{args.scene} keyframe {args.frame} -> {frame_name}: {len(pts)} diem, {len(gts)} box, bo qua {skipped}")
by_cls = {}
for g in gts:
    by_cls[g["label"]] = by_cls.get(g["label"], 0) + 1
print("theo class:", by_cls)
bad = [g for g in gts if g["counted_pts"] != g["num_lidar_pts"]]
print(f"dem lai diem trong box khop num_lidar_pts: {len(gts) - len(bad)}/{len(gts)}")
for g in bad:
    print("  lech:", g["label"], g["num_lidar_pts"], "->", g["counted_pts"])
