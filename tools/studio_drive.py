"""Convert a teacher Visual Diff and the matching Studio scene to replay data.

The caller supplies already-authorized data. No submitted media paths or
annotation files are opened here. Road geometry uses the nuScenes map API.
"""
from __future__ import annotations

import math
import re
import zlib
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from threading import Lock
from urllib.parse import quote

import numpy as np
from pyquaternion import Quaternion


def _segment(value):
    if (not isinstance(value, str) or not value or value in (".", "..")
            or value.rstrip(" .") != value
            or re.search(r"[\\/:%\x00-\x1f]", value)):
        raise ValueError("Thành phần đường dẫn ảnh không hợp lệ.")
    return quote(value, safe="")


def _image_base(scene):
    pack, sid = scene["pack_id"], scene["scene_id"]
    root = "/files/data_pack/" + ("" if pack == "default" else f"packs/{pack}/")
    for role in ("teacher", "student"):
        base = f"{root}{role}/{sid}/related_images/default"
        if scene.get("img_base_url") == base:
            return "/" + "/".join(_segment(part) for part in base.split("/")[1:])
    raise ValueError("Đường dẫn ảnh không thuộc bộ đề đã chọn.")


_MAP_LOCK = Lock()


def _read_region(path, rect, size):
    """Stream the native 8-bit nuScenes PNGs instead of caching 1.2 GB city maps.

    The official masks use independent Sub-filtered rows. Decode batches up to
    the requested street, keeping only the rectangle. For small, differently
    encoded maps use Pillow's ordinary crop.
    """
    from PIL import Image
    left, top, right, bottom = rect
    width, height = size
    area = np.empty((bottom-top, right-left), dtype=np.uint8)
    stride = width + 1
    with open(path, "rb") as stream:
        header = stream.read(33)
        if header[:8] == b"\x89PNG\r\n\x1a\n" and header[24:29] == bytes([8, 0, 0, 0, 0]):
            decoder = zlib.decompressobj()
            tail, row = b"", 0
            while row < bottom:
                chunk = stream.read(8)
                length = int.from_bytes(chunk[:4], "big")
                if len(chunk) != 8 or length > 16*1024*1024 or chunk[4:] == b"IEND":
                    break
                data = stream.read(length)
                crc = int.from_bytes(stream.read(4), "big")
                if chunk[4:] != b"IDAT":
                    continue
                if zlib.crc32(data, zlib.crc32(b"IDAT")) != crc:
                    raise ValueError("Invalid PNG chunk")
                while data and row < bottom:
                    block = tail + decoder.decompress(data, stride*32)
                    data = decoder.unconsumed_tail
                    count = len(block)//stride
                    lines = np.frombuffer(block, np.uint8, count*stride).reshape(count, stride)
                    tail = block[count*stride:]
                    start, stop = max(row, top), min(row+count, bottom)
                    if start < stop:
                        rows = lines[start-row:stop-row]
                        if np.any(rows[:, 0] > 1):
                            break
                        pixels = rows[:, 1:right+1]
                        decoded = np.cumsum(pixels, axis=1, dtype=np.uint8)
                        decoded[rows[:, 0] == 0] = pixels[rows[:, 0] == 0]
                        area[start-top:stop-top] = decoded[:, left:]
                    row += count
                else:
                    continue
                break
            if row >= bottom:
                return area
    if width*height > 80_000_000:
        raise ValueError("Unsupported large map encoding")
    with Image.open(path) as image:
        return np.asarray(image.crop(rect).convert("L"))


@lru_cache(maxsize=16)
def _map_contours(path, mtime_ns, x, y, radius):
    import cv2
    from PIL import Image
    with Image.open(path) as img:
        width, height = img.size
    if width > 100_000 or height > 100_000 or radius > 6000:
        raise ValueError("Map extent exceeds local rendering limits")
    x0, x1 = max(0, x-radius), min(width, x+radius)
    y = height - y
    y0, y1 = max(0, y-radius), min(height, y+radius)
    if x1 <= x0 or y1 <= y0:
        raise ValueError("Scene outside map")
    area = _read_region(path, (x0, y0, x1, y1), (width, height))
    contours, tree = cv2.findContours(area, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    return x0, height-y0, contours, tree


def _road_polygons(nusc, log_token, base, transform, extent):
    try:
        import cv2
        mask = next(m["mask"] for m in nusc.map if log_token in m["log_tokens"])
        path = Path(mask.img_file)
        step = 0.1  # Native nuScenes semantic mask resolution, before resampling.
        x, y = (round(float(v)/step) for v in base[:2])
        radius = round((extent + 70) / step)
        with _MAP_LOCK:
            x0, y_top, contours, tree = _map_contours(path, path.stat().st_mtime_ns, x, y, radius)
    except (ImportError, AttributeError, KeyError, StopIteration, OSError, ValueError, IndexError,
            MemoryError, zlib.error):
        return []
    if tree is None:
        return []

    def polygon(contour):
        points = cv2.approxPolyDP(contour, 2, True).reshape(-1, 2).astype(float)
        points[:, 0] += x0
        points[:, 1] = y_top - points[:, 1]
        return np.round((points * step - base[:2]) @ transform[:2, :2].T, 3).tolist()

    polygons = {}
    for i, c in enumerate(contours):
        if tree[0, i, 3] < 0 and cv2.contourArea(c) >= 100:
            shell = polygon(c)
            if len(shell) >= 3:
                polygons[i] = [shell]
    for i, c in enumerate(contours):
        parent = int(tree[0, i, 3])
        if parent in polygons and cv2.contourArea(c) >= 70:
            hole = polygon(c)
            if len(hole) >= 3:
                polygons[parent].append(hole)
    return list(polygons.values())


def _rotation(obj):
    return Quaternion(obj["rotation"]).rotation_matrix


def _pose(nusc, lidar):
    pose = nusc.get("ego_pose", lidar["ego_pose_token"])
    return np.asarray(pose["translation"], dtype=float), _rotation(pose)


def _yaw(rotation):
    x, z = rotation[:2, 0]
    return round(math.atan2(-x, -z), 6)


def _motion(nusc, tokens, frames):
    """Resolve exactly the scene keyframes. Never extrapolate a short token list."""
    if not nusc or not tokens or len(tokens) < len(frames):
        return None
    keys = []
    for i, item in enumerate(frames):
        # Only use the ordered pack samples. Refuse gaps in numbered M43 frames.
        if re.fullmatch(r"frame_\d+", item["id"]) and int(item["id"][6:]) != i:
            return None
        sample = nusc.get("sample", tokens[i])
        if i == 0:
            scene_token = sample["scene_token"]
            rec = nusc.get("scene", scene_token)
            if rec["first_sample_token"] != tokens[0]:
                return None
        if sample["scene_token"] != scene_token or (i and sample["prev"] != tokens[i-1]):
            return None
        lidar = nusc.get("sample_data", sample["data"]["LIDAR_TOP"])
        if lidar["sample_token"] != tokens[i] or not lidar["is_key_frame"]:
            return None
        if keys and lidar["timestamp"] <= keys[-1]["timestamp"]:
            return None
        keys.append(lidar)

    base, initial = _pose(nusc, keys[0])
    angle = math.atan2(initial[1, 0], initial[0, 0])
    s, c = math.sin(angle), math.cos(angle)
    # First ego heading points down -Z, positive X is right.
    transform = np.array([[s, -c, 0], [-c, -s, 0], [0, 0, 1]])
    start, finish = keys[0]["timestamp"], keys[-1]["timestamp"]
    poses = []
    for key in keys:
        pos, rotation = _pose(nusc, key)
        location = transform @ (pos - base)
        orient = transform @ rotation
        sensor = nusc.get("calibrated_sensor", key["calibrated_sensor_token"])
        lidar_origin = location + orient @ sensor["translation"]
        poses.append((round((key["timestamp"]-start)/1e6, 5),
                      [*location[:2].round(4).tolist(), _yaw(orient)],
                      lidar_origin, orient @ _rotation(sensor)))

    # Follow LiDAR sweeps only between the first and last *pack* keyframes.
    current = keys[0]
    track, distance, key_index = [], 0., 0
    while True:
        pos, rotation = _pose(nusc, current)
        x, z = (transform @ (pos - base))[:2]
        if track:
            distance += math.hypot(x - last_x, z - last_z)
        last_x, last_z = x, z
        track.append([round((current["timestamp"]-start)/1e6, 5),
                      round(float(x), 4), round(float(z), 4),
                      _yaw(transform @ rotation), round(distance, 4)])
        if current["is_key_frame"]:
            if key_index >= len(keys) or current["token"] != keys[key_index]["token"]:
                return None
            key_index += 1
        if current["timestamp"] == finish:
            if key_index != len(keys):
                return None
            break
        nxt = nusc.get("sample_data", current["next"])
        if not current["timestamp"] < nxt["timestamp"] <= finish:
            return None
        current = nxt
    extent = max(math.hypot(*p[1][:2]) for p in poses)
    roads = _road_polygons(nusc, rec["log_token"], base, transform, extent)
    return rec["name"], poses, track, roads


def _switches(diff, frames):
    """Use the grader's matched indices only, never nearest-object inference."""
    report = diff.get("tracking") or {}
    if not report.get("graded") or not report.get("id_switches"):
        return []
    hist, events = {}, []
    for item in frames:
        fid = item["id"]
        pair = diff["frames"].get(fid, {})
        if pair.get("matched") is None:
            return []  # Pre-replay Visual Diff has only rounded geometry.
        for i, j in sorted(pair["matched"]):
            gt, st = pair["ref"][i], pair["cmp"][j]
            track = gt[1]
            if track == -1:
                continue
            sid = st[1] if st[1] != -1 else (fid, j)
            old = hist.get(track)
            if old is not None and old != sid:
                before = "thiếu" if isinstance(old, tuple) else old
                after = "thiếu" if isinstance(sid, tuple) else sid
                events.append(dict(frame=fid, kinds=["idsw"], label=gt[0], track=track,
                                   st_label=st[0], ref_idx=i, cmp_idx=j,
                                   detail=f"ID {before} → {after}"))
            hist[track] = sid
    if len(events) != report["id_switches"]:
        raise ValueError("Không xác định được khung đổi ID. Hãy chấm lại bài.")
    return events


def _own_motion(own, items):
    """Hành trình và mặt đường tính từ LiDAR (calib/<scene>_geometry.json) cho bộ không có nuScenes."""
    if not own or not own.get("continuous") or own.get("frames") != [item["id"] for item in items]:
        return None
    flip = np.diag([1., -1., 1.])  # hệ LiDAR khung 0 -> hệ trình phát (X phải, Z = -y)
    times = own.get("timestamps_s") or [i * 1.0 for i in range(len(items))]
    poses = []
    for t, T in zip(times, own["poses"]):
        T = np.asarray(T, dtype=float)
        origin, matrix = flip @ T[:3, 3], flip @ T[:3, :3]
        fwd = matrix @ np.array([0., 1., 0.])
        yaw = round(math.atan2(-fwd[0], -fwd[1]), 6)
        poses.append((float(t), [round(float(origin[0]), 4), round(float(origin[1]), 4), yaw], origin, matrix))
    return "", poses, _dense_track(poses), own.get("roads") or []


def _dense_track(poses, hz=20):
    """Hành trình dày 20 điểm/giây (như các lượt quét nuScenes) từ các khung thưa 1 điểm/giây.

    Nối bằng đường cong Catmull-Rom qua đúng vị trí đo ở mỗi khung, hướng xe lấy theo tiếp tuyến của
    đường cong, để xe chạy mượt thay vì đổi tốc độ và hướng đột ngột mỗi giây.
    """
    t = np.array([p[0] for p in poses], dtype=float)
    xy = np.array([p[1][:2] for p in poses], dtype=float)
    if len(t) < 2:
        return [[t[0], *xy[0].round(4).tolist(), poses[0][1][2], 0.0]] if len(t) else []
    # tiếp tuyến tại khung (sai phân trung tâm theo thời gian, đầu/cuối sai phân một phía)
    v = np.gradient(xy, t, axis=0)
    out, dist, last = [], 0.0, None
    yaw_prev = poses[0][1][2]
    for i in range(len(t) - 1):
        h = t[i + 1] - t[i]
        n = max(1, int(round(h * hz)))
        for k in range(n + (i == len(t) - 2)):
            u = k / n
            h00, h10, h01, h11 = 2*u**3 - 3*u**2 + 1, u**3 - 2*u**2 + u, -2*u**3 + 3*u**2, u**3 - u**2
            p = h00 * xy[i] + h10 * h * v[i] + h01 * xy[i + 1] + h11 * h * v[i + 1]
            d = (6*u**2 - 6*u) * xy[i] + (3*u**2 - 4*u + 1) * h * v[i] + (-6*u**2 + 6*u) * xy[i + 1] + (3*u**2 - 2*u) * h * v[i + 1]
            yaw = math.atan2(-d[0], -d[1]) if np.hypot(*d) > 1e-3 else yaw_prev
            yaw_prev = yaw
            if last is not None:
                dist += float(np.hypot(*(p - last)))
            last = p
            out.append([round(float(t[i] + u * h), 4), round(float(p[0]), 4), round(float(p[1]), 4),
                        round(yaw, 6), round(dist, 4)])
    return out


def build_drive(diff, scene, nusc, tokens, euler_matrix, own=None):
    """Build a JSON-serializable replay, preserving the active diff's indices."""
    items = scene.get("frames") or []
    if (not items or not scene.get("scene_id") or not scene.get("pack_id")
            or any(scene[k] != diff.get(k) for k in ("scene_id", "pack_id"))):
        raise ValueError("Bộ đề hoặc cảnh không khớp với bài đã chấm.")
    base = _image_base(scene)
    pairs = diff.get("frames") or {}
    ids = {item["id"] for item in items}
    if not ids.intersection(pairs):
        raise ValueError("Không có khung hình nào khớp với bài đã chấm.")
    if diff.get("grade") and (ids != set(pairs) or len(ids) != len(items)):
        raise ValueError("Danh sách khung của bộ đề đã thay đổi. Hãy chấm lại bài.")
    issues = defaultdict(list)
    for issue in diff.get("issues") or []:
        fid = issue["frame"]
        if fid not in ids:
            raise ValueError("Có lỗi nằm ngoài cảnh hiện tại. Hãy chấm lại bài.")
        if issue.get("kinds") == ["empty"]:  # Older saved Studio comparisons.
            for i, box in enumerate(pairs[fid]["ref"]):
                issues[fid].append(dict(issue, kinds=["miss"], label=box[0], track=box[1], ref_idx=i))
        else:
            issues[fid].append(issue)
    if not any("idsw" in issue.get("kinds", []) for issue in diff.get("issues") or []):
        for issue in _switches(diff, items):
            issues[issue["frame"]].append(issue)
    try:
        motion = _motion(nusc, tokens, items)
    except (KeyError, LookupError, ValueError, TypeError, AttributeError, OSError, ZeroDivisionError):
        motion = None
    road_source = "map" if motion else None
    if not motion:
        motion = _own_motion(own, items)
        road_source = "lidar" if motion else None
    frame_roads = (own or {}).get("frame_roads") if not motion and (own or {}).get("frames") == [i["id"] for i in items] else None
    if motion:
        name, poses, path, roads = motion
    else:
        # Local LiDAR coordinates only, at Studio's nominal keyframe cadence.
        # The fixed origin is a reference for inspection, not measured speed.
        name, roads = "", []
        poses = [(i*.5, [0, 0, 0], np.zeros(3), np.diag([1., -1., 1.]))
                 for i in range(len(items))]
        path = [[p[0], 0, 0, 0, 0] for p in poses]
    frames = []
    for item, (t, ego, origin, matrix) in zip(items, poses):
        fid = item["id"]
        row = pairs.get(fid, {})
        frame_base = f"{base}/{_segment(fid)}"
        cams = [c for c in item.get("cams", []) if c.lower().endswith((".jpg", ".jpeg", ".png"))]
        urls = [f"{frame_base}/{_segment(cam)}" for cam in cams]
        proj = [[dict((row.get(key) or {}).get(cam, []))
                 for key in ("ref_proj", "cmp_proj")] for cam in cams]
        frame = dict(id=fid, t=t, ego=ego, cams=cams, urls=urls, graded=row.get("graded", True),
                     stats=row.get("stats"), proj=proj, issues=issues[fid], warnings=row.get("warnings", []),
                     conf=row.get("conf"))
        frame["matched"] = row.get("matched") or []
        if frame_roads:
            frame["road"] = frame_roads[len(frames)]
        for key in ("ref", "cmp"):
            boxes = []
            for b in row.get(key) or []:
                pos = (origin + matrix @ b[2:5])[:2].round(3).tolist()
                heading = _yaw(matrix @ euler_matrix(*b[8:11]))
                boxes.append([b[0], b[1], *pos, heading, *b[5:8], b[11], b[4]])
            frame[key] = boxes
        frames.append(frame)
    consensus = diff.get("kind") == "consensus"
    return dict(id=scene["scene_id"], name=name, label=diff.get("cmp_label", ""),
                kind=diff.get("kind", "grade"), title=diff.get("title", "") if consensus else "",
                consensusMode=diff.get("consensusMode", ""), demo=bool(diff.get("demo")),
                refName=diff.get("ref_label") if consensus else "Đáp án",
                cmpName=diff.get("cmp_label") if consensus else "Bài học viên",
                preview=bool(diff.get("preview")), grade=diff.get("grade"), tracking=diff.get("tracking"),
                score=diff.get("score_100"), localOnly=not motion, roadSource=road_source or ("lidar" if frame_roads else None),
                frames=frames, roads=roads, path=path)
