"""T11 — Tim nguyen nhan sai so so diem trong box (TV4, BUG-06).

Voi moi box GT da loc, so sanh so diem LiDAR dem duoc khi dung quaternion day du (devkit
points_in_box) va khi chi dung yaw, kem goc nghieng pitch/roll lon nhat.

Chay tu thu muc goc repo:
  python qa/t11_baseline/qa_dig.py
"""
import json, zipfile, numpy as np, yaml, collections
from pyquaternion import Quaternion
from nuscenes.nuscenes import NuScenes
from nuscenes.utils.geometry_utils import points_in_box
R="."; cfg=yaml.safe_load(open(f"{R}/converter/config.yaml"))
nusc=NuScenes("v1.0-mini",dataroot=f"{R}/data/nuScenes-mini",verbose=False)
for sc in cfg["scenes"]:
    scene=next(s for s in nusc.scene if s["name"]==sc["nuscenes_name"]); st=scene["first_sample_token"]
    full=[];yawonly=[];tilt=[];worst=[]
    while st:
        s=nusc.get("sample",st); lid=s["data"]["LIDAR_TOP"]; _,boxes,_=nusc.get_sample_data(lid)
        pts=np.fromfile(nusc.get_sample_data_path(lid),dtype=np.float32).reshape(-1,5)[:,:3]
        for b in boxes:
            ann=nusc.get("sample_annotation",b.token)
            if cfg["class_mapping"].get(b.name) is None or ann["num_lidar_pts"]<5 or np.hypot(*b.center[:2])>60: continue
            nf=int(points_in_box(b,pts.T).sum())
            y,p,r=b.orientation.yaw_pitch_roll
            q=Quaternion(axis=[0,0,1],angle=y); loc=(pts-b.center)@q.rotation_matrix; w,l,h=b.wlh
            ny=int(np.sum((abs(loc[:,0])<=l/2)&(abs(loc[:,1])<=w/2)&(abs(loc[:,2])<=h/2)))
            g=ann["num_lidar_pts"]; full.append(abs(nf-g)/g*100); yawonly.append(abs(ny-g)/g*100)
            tilt.append(max(abs(np.degrees(p)),abs(np.degrees(r))))
            worst.append((abs(ny-g)/g*100,b.name,g,ny,nf,round(np.degrees(p),2),round(np.degrees(r),2)))
        st=s["next"]
    print(sc["id"],"boxes",len(full),"| full-rotation err mean %.3f%% max %.1f%%"%(np.mean(full),max(full)),
          "| yaw-only err mean %.3f%% max %.1f%%"%(np.mean(yawonly),max(yawonly)),"| tilt max %.2f deg, mean %.2f"%(max(tilt),np.mean(tilt)))
    print("  worst:",sorted(worst,reverse=True)[:4])
