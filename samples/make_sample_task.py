#!/usr/bin/env python3
"""T04 — Tao task mau CVAT 3D tu 1 keyframe nuScenes-mini (File Owner: TV4).

Xuat keyframe dau tien cua scene-0061 thanh:
  pointcloud/frame_000000.pcd                    (x y z intensity, bo cot ring_index)
  related_images/frame_000000_pcd/CAM_FRONT.jpg
va nen thanh 1 file zip de upload len CVAT. In ra GT cac xe da doi sang he LiDAR
(Global -> Ego -> LiDAR) va dem lai so diem trong box de doi chieu voi num_lidar_pts.

Chi can numpy + pyquaternion (khong can nuscenes-devkit).
Cach chay (tu thu muc goc repo):
  python samples/make_sample_task.py data/nuScenes-mini data/t04_sample/sample.zip data/t04_sample/work
"""
import json, os, shutil, sys, zipfile
import numpy as np
from pyquaternion import Quaternion

root, out_zip, work = sys.argv[1], sys.argv[2], sys.argv[3]
T = lambda n: json.load(open(f"{root}/v1.0-mini/{n}.json"))

scene = next(s for s in T("scene") if s["name"] == "scene-0061")
sd_all = T("sample_data")
ego = {e["token"]: e for e in T("ego_pose")}
cs = {c["token"]: c for c in T("calibrated_sensor")}
inst = {i["token"]: i for i in T("instance")}
cat = {c["token"]: c["name"] for c in T("category")}

st = scene["first_sample_token"]
lid = next(d for d in sd_all if d["sample_token"] == st and d["filename"].startswith("samples/LIDAR_TOP/"))
cam = next(d for d in sd_all if d["sample_token"] == st and d["filename"].startswith("samples/CAM_FRONT/"))

# .pcd.bin nuScenes = 5 float32/diem (x, y, z, intensity, ring_index) -> giu 4 cot dau
pts = np.fromfile(f"{root}/{lid['filename']}", dtype=np.float32).reshape(-1, 5)[:, :4]
e, c = ego[lid["ego_pose_token"]], cs[lid["calibrated_sensor_token"]]

shutil.rmtree(work, ignore_errors=True)
os.makedirs(f"{work}/pointcloud")
os.makedirs(f"{work}/related_images/frame_000000_pcd")
with open(f"{work}/pointcloud/frame_000000.pcd", "w") as f:
    f.write("VERSION 0.7\nFIELDS x y z intensity\nSIZE 4 4 4 4\nTYPE F F F F\nCOUNT 1 1 1 1\n"
            f"WIDTH {len(pts)}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {len(pts)}\nDATA ascii\n")
    np.savetxt(f, pts, fmt="%.4f")
shutil.copy(f"{root}/{cam['filename']}", f"{work}/related_images/frame_000000_pcd/CAM_FRONT.jpg")

gts = []
for a in T("sample_annotation"):
    if a["sample_token"] != st:
        continue
    name = cat[inst[a["instance_token"]]["category_token"]]
    if not name.startswith("vehicle.") or a["num_lidar_pts"] < 10:
        continue
    # Global -> Ego
    center = Quaternion(e["rotation"]).inverse.rotate(np.array(a["translation"]) - np.array(e["translation"]))
    q = Quaternion(e["rotation"]).inverse * Quaternion(a["rotation"])
    # Ego -> LiDAR
    center = Quaternion(c["rotation"]).inverse.rotate(center - np.array(c["translation"]))
    q = Quaternion(c["rotation"]).inverse * q
    w, l, h = a["size"]                      # nuScenes: width, length, height
    yaw = q.yaw_pitch_roll[0]                # radian, quanh truc Z
    loc = (pts[:, :3] - center) @ q.rotation_matrix
    inside = int(np.sum((abs(loc[:, 0]) <= l / 2) & (abs(loc[:, 1]) <= w / 2) & (abs(loc[:, 2]) <= h / 2)))
    gts.append(dict(cls=name, ann=a["token"][:8], center=[round(float(x), 3) for x in center],
                    l=l, w=w, h=h, yaw=round(float(yaw), 4), num_lidar_pts=a["num_lidar_pts"], counted=inside))

os.makedirs(os.path.dirname(out_zip), exist_ok=True)
with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
    for dp, _, fs in os.walk(work):
        for fn in fs:
            full = os.path.join(dp, fn)
            z.write(full, os.path.relpath(full, work))
print(f"points={len(pts)}  zip={out_zip}")
for g in gts:
    print(g)
