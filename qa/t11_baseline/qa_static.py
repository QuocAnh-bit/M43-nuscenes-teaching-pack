"""T11 — Kiem tra tinh goi Baseline (TV4).

So tung box trong annotations/default.json cua goi teacher voi GT nuScenes (sau khi loc theo
config.yaml), dem diem LiDAR trong box (chi dung yaw, giong CVAT hien tai), kiem tra cau truc ZIP,
nhan, track_id va lo GT trong goi student. In ra JSON tong hop theo tung scene.

Chay tu thu muc goc repo, sau khi da build goi:
  python -m converter.build_pack
  python qa/t11_baseline/qa_static.py
"""
import json, sys, zipfile, io, collections, re
import numpy as np, yaml
from pyquaternion import Quaternion
from nuscenes.nuscenes import NuScenes
R = "."  # chay tu thu muc goc repo
cfg = yaml.safe_load(open(f"{R}/converter/config.yaml"))
nusc = NuScenes(cfg["paths"]["nuscenes_version"], dataroot=f"{R}/data/nuScenes-mini", verbose=False)
sample_ref = json.load(open(f"{R}/samples/cvat_datumaro3d_sample.json"))
classes = cfg["classes"]; cmap = cfg["class_mapping"]
min_pts = cfg["filtering"]["min_lidar_pts"]; max_d = cfg["filtering"]["max_distance_m"]
report = {}
for sc in cfg["scenes"]:
    sid = sc["id"]; r = report[sid] = {"issues": []}
    S = zipfile.ZipFile(f"{R}/data_pack/student/{sid}_student.zip"); T = zipfile.ZipFile(f"{R}/data_pack/teacher/{sid}_teacher.zip")
    sn, tn = S.namelist(), T.namelist()
    r["student_files"] = len(sn); r["teacher_files"] = len(tn)
    # structure
    bad_s = [n for n in sn if not re.fullmatch(r"pointcloud/frame_\d{6}\.pcd|related_images/frame_\d{6}_pcd/CAM_FRONT\.jpg", n)]
    bad_t = [n for n in tn if not re.fullmatch(r"annotations/default\.json|point_clouds/default/frame_\d{6}\.pcd|related_images/default/frame_\d{6}/image_0\.jpg", n)]
    if bad_s: r["issues"].append(f"student: file sai cau truc {bad_s[:3]}")
    if bad_t: r["issues"].append(f"teacher: file sai cau truc {bad_t[:3]}")
    leak = [n for n in sn if "annotation" in n or n.endswith(".json")]
    r["gt_leak_student"] = leak
    s_pcd = sorted(n for n in sn if n.endswith(".pcd")); s_img = sorted(n for n in sn if n.endswith(".jpg"))
    t_pcd = sorted(n for n in tn if n.endswith(".pcd")); t_img = sorted(n for n in tn if n.endswith(".jpg"))
    scene = next(s for s in nusc.scene if s["name"] == sc["nuscenes_name"])
    r["nuscenes_keyframes"] = scene["nbr_samples"]; r["max_keyframes_cfg"] = sc["max_keyframes"]
    r["student_pcd"], r["student_img"], r["teacher_pcd"], r["teacher_img"] = len(s_pcd), len(s_img), len(t_pcd), len(t_img)
    fr_s = [re.search(r"frame_\d{6}", n).group() for n in s_pcd]; fr_si = [re.search(r"frame_\d{6}", n).group() for n in s_img]
    if fr_s != fr_si: r["issues"].append("student: pcd va anh khong khop 1-1")
    # pcd header check (first, last)
    for n in [s_pcd[0], s_pcd[-1]]:
        head = S.read(n)[:400].decode(errors="ignore")
        if "FIELDS x y z intensity" not in head: r["issues"].append(f"{n}: header FIELDS sai")
    # JSON
    J = json.loads(T.read("annotations/default.json"))
    labels = [l["name"] for l in J["categories"]["label"]["labels"]]
    r["labels_json"] = labels; r["labels_match_config"] = labels == classes
    ref_keys_item = set(sample_ref["items"][0].keys()); ref_keys_ann = set(sample_ref["items"][0]["annotations"][0].keys())
    items = J["items"]; r["json_items"] = len(items)
    missing_keys = set()
    for it in items:
        missing_keys |= ref_keys_item - set(it.keys())
        for a in it["annotations"]: missing_keys |= ref_keys_ann - set(a.keys())
    r["missing_keys_vs_T04"] = sorted(missing_keys)
    extra_keys = set()
    for it in items:
        for a in it["annotations"]: extra_keys |= set(a.keys()) - ref_keys_ann
    r["extra_ann_keys"] = sorted(extra_keys)
    ids = [it["id"] for it in items]
    if ids != [re.search(r"frame_\d{6}", n).group() for n in t_pcd]: r["issues"].append("teacher: items[].id khong khop danh sach pcd")
    frames_attr = [it.get("attr", {}).get("frame") for it in items]
    r["attr_frame_seq_ok"] = frames_attr == list(range(len(items)))
    pc_ok = all(it["point_cloud"]["path"] == f"{it['id']}.pcd" for it in items)
    ri_ok = all(it["related_images"] and it["related_images"][0]["path"] == "image_0.jpg" for it in items)
    r["point_cloud_path_ok"], r["related_image_path_ok"] = pc_ok, ri_ok
    # boxes vs nuScenes GT + point counts
    st = scene["first_sample_token"]; perr = []; n_box = 0; cls_cnt = collections.Counter(); mism = []
    tracks = collections.defaultdict(list); gt_count_total = 0; yaw_err = []; pos_err = []
    for fi, it in enumerate(items):
        sample = nusc.get("sample", st)
        lid = sample["data"]["LIDAR_TOP"]
        _, boxes, _ = nusc.get_sample_data(lid)
        pts = np.fromfile(nusc.get_sample_data_path(lid), dtype=np.float32).reshape(-1, 5)[:, :3]
        gt = {}
        for b in boxes:
            ann = nusc.get("sample_annotation", b.token); m = cmap.get(b.name)
            if m is None or ann["num_lidar_pts"] < min_pts or np.hypot(*b.center[:2]) > max_d: continue
            gt[ann["instance_token"]] = (b, ann, m)
        gt_count_total += len(gt)
        anns = it["annotations"]; n_box += len(anns)
        if len(anns) != len(gt): mism.append((it["id"], len(anns), len(gt)))
        # match by nearest center
        used = set()
        for a in anns:
            cls_cnt[labels[a["label_id"]]] += 1
            tid = a.get("attributes", {}).get("track_id", a.get("track_id"))
            if tid is not None: tracks[tid].append(fi)
            c = np.array(a["position"]); best = None
            for k, (b, ann, m) in gt.items():
                if k in used: continue
                d = np.linalg.norm(b.center - c)
                if best is None or d < best[0]: best = (d, k)
            if best is None: continue
            used.add(best[1]); b, ann, m = gt[best[1]]
            pos_err.append(best[0])
            dy = (a["rotation"][2] - b.orientation.yaw_pitch_roll[0] + np.pi) % (2*np.pi) - np.pi; yaw_err.append(abs(np.degrees(dy)))
            if labels[a["label_id"]] != m: r["issues"].append(f"{it['id']}: sai class {labels[a['label_id']]} vs {m}")
            q = Quaternion(axis=[0, 0, 1], angle=a["rotation"][2]); loc = (pts - c) @ q.rotation_matrix
            s = a["scale"]
            n = int(np.sum((abs(loc[:, 0]) <= s[0]/2) & (abs(loc[:, 1]) <= s[1]/2) & (abs(loc[:, 2]) <= s[2]/2)))
            perr.append(abs(n - ann["num_lidar_pts"]) / ann["num_lidar_pts"] * 100)
        st = sample["next"]
    r["boxes_json"] = n_box; r["boxes_gt_expected"] = gt_count_total; r["frames_box_count_mismatch"] = mism[:5]
    r["class_count"] = dict(cls_cnt)
    r["pos_err_max_m"] = float(max(pos_err)) if pos_err else None
    r["yaw_err_max_deg"] = float(max(yaw_err)) if yaw_err else None
    r["pt_err_mean_pct"] = round(float(np.mean(perr)), 4) if perr else None
    r["pt_err_max_pct"] = round(float(np.max(perr)), 2) if perr else None
    r["pt_boxes_off"] = int(sum(p > 0 for p in perr))
    r["track_ids"] = len(tracks)
    r["track_has_id_field"] = bool(tracks)
    gaps = [t for t, fs in tracks.items() if fs != list(range(fs[0], fs[-1]+1))]
    r["tracks_with_gaps"] = len(gaps)
    sample_ann = items[0]["annotations"][0] if items[0]["annotations"] else None
    r["example_annotation"] = sample_ann
print(json.dumps(report, indent=1, ensure_ascii=False, default=str))
