"""Thẻ từng vật để duyệt đáp án đồng thuận không cần 3D.

Mỗi thẻ là một vật (một mã theo dõi của bản gộp, hoặc một vật chỉ vài người vẽ), lấy ở khung mà các bài vẽ
lệch nhau nhiều nhất. Thẻ gồm:
  - hộp đồng thuận và hộp của từng người vẽ, đổi về hệ toạ độ của chính vật (u: dọc chiều dài, v: ngang, z: cao)
  - điểm LiDAR quanh vật trong cùng hệ đó, để vẽ 3 góc chiếu: trên (u, v), hông (u, z), trước (v, z)
  - ảnh camera thấy vật rõ nhất và khung chiếu của từng hộp trên ảnh đó
Chỉ dùng dữ liệu đo và các bài vẽ đã nộp, không sinh nhãn.

Quyết định trên từng thẻ (đạt / cần sửa + ghi chú) lưu riêng theo bản đồng thuận:
  <state>/card_reviews/<review_id>.json
"""
from __future__ import annotations

import json
import math
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np

LEVEL_ORDER = {"low": 0, "minority": 1, "medium": 2, "high": 3}
MAX_POINTS = 2600
_ID = re.compile(r"[0-9a-f]{32}")
_KEY = re.compile(r"[a-z0-9_]{1,64}")


def _yaw(b: list[Any]) -> float:
    return float(b[10])


def _local(b: list[Any], c: list[Any]) -> dict[str, Any]:
    """Hộp b trong hệ của hộp c (tâm c, trục u theo hướng c)."""
    yc = _yaw(c)
    dx, dy = float(b[2]) - float(c[2]), float(b[3]) - float(c[3])
    cu, su = math.cos(yc), math.sin(yc)
    dyaw = (_yaw(b) - yc + math.pi) % (2 * math.pi) - math.pi
    return {"label": b[0], "du": round(dx * cu + dy * su, 3), "dv": round(-dx * su + dy * cu, 3),
            "dz": round(float(b[4]) - float(c[4]), 3), "L": round(float(b[5]), 3), "W": round(float(b[6]), 3),
            "H": round(float(b[7]), 3), "dyaw": round(dyaw, 4)}


def _crop(points: np.ndarray | None, c: list[Any], half: tuple[float, float, float]) -> list[list[int]]:
    if points is None or not len(points):
        return []
    p = np.asarray(points)[:, :3]
    yc = _yaw(c)
    d = p - np.array([c[2], c[3], c[4]], dtype=float)
    u = d[:, 0] * math.cos(yc) + d[:, 1] * math.sin(yc)
    v = -d[:, 0] * math.sin(yc) + d[:, 1] * math.cos(yc)
    z = d[:, 2]
    keep = (np.abs(u) < half[0]) & (np.abs(v) < half[1]) & (np.abs(z) < half[2])
    loc = np.c_[u[keep], v[keep], z[keep]]
    if len(loc) > MAX_POINTS:
        loc = loc[np.linspace(0, len(loc) - 1, MAX_POINTS).astype(int)]
    return np.round(loc * 100).astype(int).tolist()


def _poly_bbox(flat: list[float]) -> tuple[float, float, float, float]:
    xs, ys = flat[0::2], flat[1::2]
    return min(xs), min(ys), max(xs), max(ys)


def _best_cam(proj: dict[str, list], idx: int, size: tuple[int, int]) -> tuple[str, list[float]] | None:
    """Camera thấy hộp rõ nhất: diện tích khung chiếu nằm trong ảnh lớn nhất."""
    best, area = None, 0.0
    for cam, rows in (proj or {}).items():
        for i, flat in rows:
            if i != idx:
                continue
            x0, y0, x1, y1 = _poly_bbox(flat)
            vis = max(0.0, min(x1, size[0]) - max(x0, 0)) * max(0.0, min(y1, size[1]) - max(y0, 0))
            full = max(1.0, (x1 - x0) * (y1 - y0))
            score = vis * (vis / full)  # ưu tiên ảnh thấy trọn vật
            if score > area:
                best, area = (cam, flat), score
    return best


def project_points(pts: np.ndarray | None, r_rel: np.ndarray, t_rel: np.ndarray, k_mat: np.ndarray):
    """(u, v, độ sâu) của mọi điểm LiDAR phía trước camera; dùng lại cho mọi vật cùng khung, cùng camera."""
    if pts is None or not len(pts):
        return None
    pc = pts[:, :3] @ r_rel.T + t_rel
    pc = pc[pc[:, 2] > 0.5]
    pp = pc @ k_mat.T
    return pp[:, 0] / pp[:, 2], pp[:, 1] / pp[:, 2], pc[:, 2]


def cam_occlusion(pts: np.ndarray | None, box: list[Any], r_rel: np.ndarray, t_rel: np.ndarray, k_mat: np.ndarray,
                  size: tuple[int, int], proj: Any = False) -> tuple[float, float]:
    """Mức vật bị che trong ảnh một camera, đo bằng LiDAR cùng khung: chiếu mọi điểm lên ảnh, lấy phần giữa khung
    chữ nhật của hộp, đếm tỉ lệ điểm nằm GẦN camera hơn hẳn vật (tường, cổng, xe đỗ phía trước). Chỉ là phép chiếu
    hình học. Trả (tỉ lệ bị che 0..1, diện tích khung chiếu); 1.0 khi vật sau camera hoặc ra ngoài mép ảnh."""
    x, y, z, l, w, h, yaw = (float(box[i]) for i in (2, 3, 4, 5, 6, 7, 10))
    ctr = r_rel @ np.array([x, y, z]) + t_rel
    if ctr[2] <= 1.0:
        return 1.0, 0.0
    c, sn = math.cos(yaw), math.sin(yaw)
    corners = np.array([[x + c * a * l / 2 - sn * b * w / 2, y + sn * a * l / 2 + c * b * w / 2, z + e * h / 2]
                        for a in (-1, 1) for b in (-1, 1) for e in (-1, 1)])
    cc = corners @ r_rel.T + t_rel
    if (cc[:, 2] <= 0.3).any():
        return 1.0, 0.0
    uv = cc @ k_mat.T
    uv = uv[:, :2] / uv[:, 2:3]
    u0, v0 = uv.min(0)
    u1, v1 = uv.max(0)
    full = max(1.0, (u1 - u0) * (v1 - v0))
    inside = max(0.0, min(u1, size[0]) - max(u0, 0)) * max(0.0, min(v1, size[1]) - max(v0, 0))
    if inside < 0.6 * full:
        return 1.0, inside
    if proj is False:
        proj = project_points(pts, r_rel, t_rel, k_mat)
    if proj is None:
        return 0.0, full
    pu, pv, pz = proj
    mu, mv = 0.15 * (u1 - u0), 0.15 * (v1 - v0)
    sel = (pu > u0 + mu) & (pu < u1 - mu) & (pv > v0 + mv) & (pv < v1 - mv)
    depth = pz[sel]
    if len(depth) < 8:
        return 0.0, full
    return float(np.mean(depth < ctr[2] - max(l, w) / 2 - 1.0)), full


OCC_OK, OCC_HEAVY = 0.35, 0.8


def improve_card_cameras(built: dict[str, Any], overview: dict[str, Any] | None, calib_at: Callable[[str], dict],
                         points: Callable[[str], np.ndarray | None], frames_order: list[str], img_base: str,
                         img_size: tuple[int, int] = (1600, 900)) -> None:
    """Ảnh camera trên thẻ phải THẤY vật. Với mỗi vật của đáp án, mỗi camera nhìn thấy nó: tìm khung ít bị che nhất
    (đo bằng LiDAR, xem cam_occlusion) -> danh sách "alts" để giảng viên bấm đổi camera trên thẻ. Ảnh mặc định bị che
    nhiều thì tự đổi sang ảnh ít bị che nhất; vẫn bị che thì ghi rõ để xem theo 3 hình LiDAR.
    Chỉ đổi ẢNH minh hoạ: không đổi hộp, không đổi đáp án."""
    frames = (overview or {}).get("frames") or {}
    pos = {f: i for i, f in enumerate(frames_order)}
    proj_cache: dict[tuple[str, str], Any] = {}

    def occ_of(f: str, cfile: str, box: list[Any]) -> tuple[float, float]:
        cal = calib_at(f).get(cfile)
        if not cal:
            return 1.0, 0.0
        r, t, k, w, h = cal
        if (f, cfile) not in proj_cache:
            proj_cache[(f, cfile)] = project_points(points(f), r, t, k)
        return cam_occlusion(None, box, r, t, k, (w, h), proj_cache[(f, cfile)])

    def view(f: str, b: list[Any], cfile: str, flat: list[float], occ: float) -> dict[str, Any]:
        x0, y0, x1, y1 = _poly_bbox(flat)
        pad = max(24.0, 0.25 * max(x1 - x0, y1 - y0))
        return {"url": f"{img_base}/{f}/{cfile}", "cam": Path(cfile).stem, "file": cfile, "frame": f,
                "crop": [round(v, 1) for v in (max(0, x0 - pad), max(0, y0 - pad), min(img_size[0], x1 + pad),
                                               min(img_size[1], y1 + pad))],
                "poly": flat, "people": [], "occ": round(occ, 2),
                "box": [round(float(v), 5) for v in (b[2], b[3], b[4], b[8], b[9], b[10])]}

    def note_for(occ: float) -> str:
        if occ >= OCC_HEAVY:
            return "vật bị che phần lớn trong ảnh, xem theo 3 hình LiDAR"
        return "vật bị che một phần trong ảnh" if occ >= OCC_OK else ""

    def fill_all(card: dict[str, Any], alts: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Đủ mọi camera của cảnh: camera không thấy vật vẫn có nút, mở ảnh gốc ở khung của thẻ (không vẽ hộp)."""
        fid = card.get("frame")
        have = {a["file"] for a in alts}
        cur = card.get("camera")
        if cur and cur.get("file") not in have and not cur.get("frame"):
            alts.append({k: v for k, v in cur.items() if k not in ("alts", "orig", "note", "P", "size")}
                        | {"frame": fid, "occ": cur.get("occ", 0.0)})
            have.add(cur["file"])
        for cfile, (_, _, _, w, h) in sorted(calib_at(fid).items()):
            if cfile not in have:
                alts.append({"url": f"{img_base}/{fid}/{cfile}", "cam": Path(cfile).stem, "file": cfile, "frame": fid,
                             "crop": [0, 0, w, h], "poly": None, "people": [], "occ": None, "none": True})
        return alts

    for card in built.get("cards") or []:
        cam, fid = card.get("camera"), card.get("frame")
        if card.get("kind") != "consensus":
            alts = fill_all(card, [])
            if cam:
                cam["alts"] = alts
            elif alts:
                card["camera"] = dict(alts[0]) | {"note": "không camera nào thấy vật ở khung này", "alts": alts}
            if cam:   # vật ít người vẽ: chỉ có ảnh ở khung của thẻ, ghi chú nếu bị che
                d0 = next((d for d in card.get("drawn") or [] if not d.get("missing")), None)
                bx = cam.get("box")
                if d0 and bx:
                    box = [card["label"], card["track"], bx[0], bx[1], bx[2], d0["L"], d0["W"], d0["H"], bx[3], bx[4], bx[5]]
                    note = note_for(occ_of(fid, cam.get("file") or "", box)[0])
                    if note:
                        cam["note"] = note
            continue
        # mọi (khung, camera) thấy vật -> mỗi camera giữ khung ít bị che nhất, gần khung thẻ nhất
        per_cam: dict[str, tuple] = {}
        here = None
        for f2, row in frames.items():
            idx = next((i for i, b in enumerate(row.get("ref") or []) if b[1] == card.get("track")), None)
            if idx is None:
                continue
            b2 = row["ref"][idx]
            for cfile, rows in (row.get("ref_proj") or {}).items():
                flat = next((fl for i, fl in rows if i == idx), None)
                if not flat:
                    continue
                o2, area = occ_of(f2, cfile, b2)
                if o2 >= 1.0:
                    continue
                key = (round(o2, 1), abs(pos.get(f2, 0) - pos.get(fid, 0)) // 5, -area)
                if f2 == fid and cam and cfile == cam.get("file"):
                    here = o2
                if cfile not in per_cam or key < per_cam[cfile][0]:
                    per_cam[cfile] = (key, o2, f2, b2, flat)
        alts = [view(f2, b2, cfile, flat, o2) for cfile, (_, o2, f2, b2, flat) in per_cam.items()]
        alts.sort(key=lambda v: (v["occ"], v["cam"]))
        occ = here if here is not None else 1.0
        if cam:
            cam["occ"] = round(occ, 2)
            if note_for(occ):
                cam["note"] = note_for(occ)
        best = alts[0] if alts else None
        if best and best["occ"] < min(OCC_OK, occ - 0.15):
            swap = dict(best)
            swap["note"] = f"ảnh lấy ở {best['frame']} vì ở khung này xe bị che; chỉ vẽ hộp đáp án"
            if cam:
                swap["orig"] = {k: v for k, v in cam.items() if k != "alts"}
            card["camera"] = swap
        alts = fill_all(card, alts)
        if card.get("camera") is None and alts:
            card["camera"] = dict(alts[0]) | {"note": "không camera nào thấy vật"}
        if card.get("camera") is not None:
            card["camera"]["alts"] = alts
        # không camera nào thấy rõ ở bất kỳ khung nào: loại vật chỉ dựa vào LiDAR -> không cho tự duyệt
        seen = [a["occ"] for a in alts if not a.get("none") and a.get("occ") is not None]
        card["lidar_only"] = not seen or min(seen) >= OCC_HEAVY


def build_cards(record: dict[str, Any], load_diff: Callable[[str], dict | None],
                scene: dict[str, Any], points: Callable[[str], np.ndarray | None],
                img_size: tuple[int, int] = (1600, 900)) -> dict[str, Any]:
    result = record.get("result") or {}
    overview = load_diff(result.get("overview_id") or "")
    if not overview:
        return {"ok": False, "error": "Không tìm thấy bản gộp của lần đồng thuận này."}
    people = []
    for r in result.get("ranking") or []:
        d = load_diff(r.get("diff_id") or "") if r.get("diff_id") else None
        if d:
            people.append({"name": r["name"], "selected": r.get("status") == "selected", "diff": d})
    frames_order = list(overview["frames"])
    img_base = scene.get("img_base_url", "")

    # 1) Vật của bản gộp: gom theo mã theo dõi, chọn khung các bài lệch nhau nhiều nhất (IoU thấp nhất)
    tracks: dict[Any, tuple[float, str, int]] = {}
    for fid, fr in overview["frames"].items():
        conf = fr.get("conf") or []
        for i, b in enumerate(fr.get("ref") or []):
            row = conf[i] if i < len(conf) else None
            level = row[2] if row else "high"
            iou = float(row[4]) if row and row[4] is not None else 1.0
            rank = LEVEL_ORDER.get(level, 3) + iou  # thấp hơn = cần xem trước
            key = b[1]
            if key not in tracks or rank < tracks[key][0]:
                tracks[key] = (rank, fid, i)
    cards = []
    for track, (rank, fid, i) in tracks.items():
        fr = overview["frames"][fid]
        c = fr["ref"][i]
        row = (fr.get("conf") or [None] * (i + 1))[i] if i < len(fr.get("conf") or []) else None
        drawn = []
        for p in people:
            pf = p["diff"]["frames"].get(fid) or {}
            ref = pf.get("ref") or []
            ci = next((k for k, rb in enumerate(ref) if rb[1] == track), None)
            mj = next((m[1] for m in (pf.get("matched") or []) if ci is not None and m[0] == ci), None)
            if mj is None:
                drawn.append({"who": p["name"], "selected": p["selected"], "missing": True})
                continue
            sb = pf["cmp"][mj]
            drawn.append({"who": p["name"], "selected": p["selected"], **_local(sb, c), "_proj": (pf.get("cmp_proj"), mj)})
        cards.append(_card(f"t{track}", "consensus", fid, c, row, drawn, fr.get("ref_proj"), i, img_base, img_size,
                           points))
    track_frames: dict[Any, int] = {}
    for fr in overview["frames"].values():
        for b in fr.get("ref") or []:
            track_frames[b[1]] = track_frames.get(b[1], 0) + 1
    for c in cards:
        c["frames_n"] = track_frames.get(c["track"], 1)
    # 2) Vật chỉ vài người vẽ (không vào bản gộp): gom cùng một vật xuyên các khung.
    #    Mỗi người một mã theo dõi; hai người vẽ cùng chỗ trong cùng khung thì nối nhóm.
    parent: dict[tuple, tuple] = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    boxes_at: dict[str, list[tuple[tuple, int, int, list]]] = {}   # fid -> [(node, person, k, box)]
    minority_at = {fid: fr.get("cmp") or [] for fid, fr in overview["frames"].items()}
    # Mã theo dõi của người vẽ -> vật của bản gộp (qua các khung đã ghép được). Hộp ít người vẽ thuộc một vật
    # đã có trong đáp án chỉ là khung bị thiếu của vật đó, không tách thành vật mới.
    owner: dict[tuple, Any] = {}
    for pi, p in enumerate(people):
        for pf in p["diff"]["frames"].values():
            for ri, ci in pf.get("matched") or []:
                tr = pf["cmp"][ci][1]
                if isinstance(tr, int) and tr >= 0:
                    owner.setdefault((pi, tr), pf["ref"][ri][1])
    gaps: dict[Any, set] = {}
    for pi, p in enumerate(people):
        for fid, pf in p["diff"]["frames"].items():
            used = {m[1] for m in (pf.get("matched") or [])}
            anchors = minority_at.get(fid) or []
            for k, sb in enumerate(pf.get("cmp") or []):
                # Chỉ lấy hộp trùng chỗ một vật ít người vẽ của bản gộp (không lấy hộp lệch của vật đã có trong đáp án).
                if k in used or not any(math.hypot(sb[2] - a[2], sb[3] - a[3]) < 1.0 for a in anchors):
                    continue
                node = (pi, sb[1]) if isinstance(sb[1], int) and sb[1] >= 0 else (pi, fid, k)
                if node in owner:
                    gaps.setdefault(owner[node], set()).add(fid)
                    continue
                find(node)
                boxes_at.setdefault(fid, []).append((node, pi, k, sb))
    for fid, rows in boxes_at.items():
        for x in range(len(rows)):
            for y in range(x + 1, len(rows)):
                (na, pa, _, ba), (nb, pb, _, bb) = rows[x], rows[y]
                if pa != pb and math.hypot(ba[2] - bb[2], ba[3] - bb[3]) < 1.5:
                    parent[find(na)] = find(nb)
    groups: dict[tuple, dict[str, list]] = {}
    for fid, rows in boxes_at.items():
        for node, pi, k, sb in rows:
            groups.setdefault(find(node), {}).setdefault(fid, []).append((pi, k, sb))
    for root_node, by_frame in groups.items():
        fids = sorted(by_frame, key=lambda f: frames_order.index(f) if f in frames_order else 0)
        most = max(len({pi for pi, _, _ in by_frame[f]}) for f in fids)
        best = [f for f in fids if len({pi for pi, _, _ in by_frame[f]}) == most]
        fid = best[len(best) // 2]
        here = {}
        for pi, k, sb in by_frame[fid]:
            here.setdefault(pi, (k, sb))
        ref_pi = min(here)
        b = here[ref_pi][1]
        drawn = []
        for pi, p in enumerate(people):
            if pi in here:
                k, sb = here[pi]
                pf = p["diff"]["frames"].get(fid) or {}
                drawn.append({"who": p["name"], "selected": p["selected"], **_local(sb, b), "_proj": (pf.get("cmp_proj"), k)})
            else:
                drawn.append({"who": p["name"], "selected": p["selected"], "missing": True})
        voters = sorted({pi for f in fids for pi, _, _ in by_frame[f]})
        row = [len(voters), len(people), "minority",
               f"Chỉ {len(voters)}/{len(people)} người vẽ vật này, chưa vào bản gộp", None]
        pi0 = root_node[0]
        tail = abs(root_node[1]) if len(root_node) == 2 else f"{frames_order.index(root_node[1]) if root_node[1] in frames_order else 0}_{root_node[2]}"
        proj = (people[ref_pi]["diff"]["frames"].get(fid) or {}).get("cmp_proj")
        card = _card(f"g{pi0}_{tail}", "minority", fid, b, row, drawn, proj, here[ref_pi][0], img_base, img_size,
                     points, ref_box=False)
        card["frames_n"] = len(fids)
        # Hộp gốc của từng người trong nhóm, dùng khi giảng viên chọn "thêm vào đáp án theo người X".
        card["_src"] = {people[pi]["name"]: {f: sb for f in fids for q, _, sb in by_frame[f] if q == pi} for pi in voters}
        cards.append(card)
    for c in cards:
        if c["kind"] == "consensus" and gaps.get(c["track"]):
            c["gap_frames"] = sorted(gaps[c["track"]], key=lambda f: frames_order.index(f) if f in frames_order else 0)
    cards.sort(key=lambda c: (LEVEL_ORDER.get(c["level"], 3), c["iou"] if c["iou"] is not None else 1.0,
                              frames_order.index(c["frame"]) if c["frame"] in frames_order else 0))
    return {"ok": True, "review_id": record["id"], "scene_id": record.get("scene_id"), "demo": bool(record.get("demo")),
            "labels": sorted({c["label"] for c in cards}),
            "people": [{"name": p["name"], "selected": p["selected"]} for p in people], "cards": cards}


def _card(key, kind, fid, c, row, drawn, proj, idx, img_base, img_size, points, ref_box=True):
    ext = [max([float(c[5])] + [d["L"] + 2 * abs(d["du"]) for d in drawn if not d.get("missing")]) / 2 + 1.2,
           max([float(c[6])] + [d["W"] + 2 * abs(d["dv"]) for d in drawn if not d.get("missing")]) / 2 + 1.2,
           max([float(c[7])] + [d["H"] + 2 * abs(d["dz"]) for d in drawn if not d.get("missing")]) / 2 + 0.8]
    cam = _best_cam(proj, idx, img_size)
    polys = []
    if cam:
        for d in drawn:
            pr = d.pop("_proj", None)
            if pr and pr[0]:
                hit = next((flat for i, flat in (pr[0].get(cam[0]) or []) if i == pr[1]), None)
                if hit:
                    polys.append({"who": d["who"], "poly": hit})
    for d in drawn:
        d.pop("_proj", None)
    cam_out = None
    if cam:
        x0, y0, x1, y1 = _poly_bbox(cam[1])
        for p in polys:
            a = _poly_bbox(p["poly"])
            x0, y0, x1, y1 = min(x0, a[0]), min(y0, a[1]), max(x1, a[2]), max(y1, a[3])
        pad = max(24.0, 0.25 * max(x1 - x0, y1 - y0))
        crop = [max(0, x0 - pad), max(0, y0 - pad), min(img_size[0], x1 + pad), min(img_size[1], y1 + pad)]
        cam_out = {"url": f"{img_base}/{fid}/{cam[0]}", "cam": Path(cam[0]).stem, "crop": [round(v, 1) for v in crop],
                   "poly": cam[1] if ref_box else None, "people": polys, "file": cam[0],
                   # hộp mốc của thẻ ở khung này (x y z rx ry yaw): trình duyệt chiếu lại hộp đã sửa lên ảnh
                   "box": [round(float(v), 5) for v in (c[2], c[3], c[4], c[8], c[9], c[10])]}
    return {"key": key, "kind": kind, "frame": fid, "label": c[0], "track": c[1],
            "at": [round(float(c[2]), 3), round(float(c[3]), 3), round(float(c[4]), 3)],
            "level": row[2] if row else "high", "reason": (row[3] if row else "") or "",
            "votes": [row[0], row[1]] if row else None, "iou": row[4] if row else None,
            "cons": {"L": float(c[5]), "W": float(c[6]), "H": float(c[7])} if ref_box else None,
            "drawn": drawn, "half": [round(v, 2) for v in ext], "pts": _crop(points(fid), c, tuple(ext)), "camera": cam_out}


class CardDecisions:
    """Quyết định từng thẻ: {"<key>": {"status": "ok"|"fix", "note": str, "at": iso}}."""

    def __init__(self, root: Path):
        self.root = Path(root) / "card_reviews"
        self.lock = threading.Lock()

    def _path(self, review_id: str) -> Path:
        if not isinstance(review_id, str) or not _ID.fullmatch(review_id):
            raise ValueError("Mã bản đồng thuận không hợp lệ.")
        return self.root / f"{review_id}.json"

    def get(self, review_id: str) -> dict[str, Any]:
        p = self._path(review_id)
        try:
            return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
        except (OSError, ValueError):
            return {}

    def set(self, review_id: str, key: str, status: str, note: str = "") -> dict[str, Any]:
        return self.set_many(review_id, [key], status, note)

    def set_many(self, review_id: str, keys: list[str], status: str, note: str = "") -> dict[str, Any]:
        """Cùng một quyết định cho nhiều thẻ (duyệt hàng loạt), ghi một lần."""
        if not isinstance(keys, list) or not keys or len(keys) > 5000 or \
                not all(isinstance(k, str) and _KEY.fullmatch(k) for k in keys):
            raise ValueError("Mã thẻ không hợp lệ.")
        if status not in ("ok", "fix", "clear"):
            raise ValueError("Quyết định không hợp lệ.")
        note = str(note or "").strip()[:300]
        if status == "fix" and not note:
            raise ValueError("Hãy ghi cần sửa gì.")
        at = datetime.now(timezone.utc).isoformat()
        with self.lock:
            data = self.get(review_id)
            for key in keys:
                if status == "clear":
                    data.pop(key, None)
                else:
                    data[key] = {"status": status, "note": note, "at": at}
            if len(data) > 5000:
                raise ValueError("Quá nhiều thẻ.")
            self._write(review_id, data)
            return data

    def _write(self, review_id: str, data: dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        p = self._path(review_id)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)

    def started(self, review_id: str) -> bool:
        return self._path(review_id).is_file()

    def seed(self, review_id: str, data: dict[str, Any]) -> None:
        """Ghi quyết định ban đầu (giữ từ lần trước) cho bản gộp mới, chỉ khi chưa có quyết định nào."""
        with self.lock:
            if not self.started(review_id):
                self._write(review_id, data)


_LABEL = re.compile(r"[a-z][a-z0-9_]{0,31}")


def _num(v, lo, hi):
    if type(v) not in (int, float) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError("Số đo không hợp lệ.")
    return float(v)


def clean_edit(edit: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
    """Kiểm tra một chỗ sửa tay trước khi lưu. Chỉ nhận số do giảng viên nhập hoặc hộp của người vẽ."""
    op = edit.get("op")
    out: dict[str, Any] = {"op": op}
    if card["kind"] == "consensus" and op not in ("set", "delete"):
        raise ValueError("Thao tác không hợp lệ với vật của bản gộp.")
    if card["kind"] == "minority" and op != "add":
        raise ValueError("Vật ít người vẽ chỉ có thể thêm vào đáp án.")
    if edit.get("frame") is not None:
        # "Chỉ sửa khung này": chỉ nhận đúng khung đang hiện trên thẻ
        if card["kind"] != "consensus" or edit["frame"] != card.get("frame"):
            raise ValueError("Khung sửa không hợp lệ.")
        out["frame"] = card["frame"]
    if op == "delete":
        return out
    if edit.get("size") is not None:
        size = edit["size"]
        if not isinstance(size, list) or len(size) != 3:
            raise ValueError("Kích thước không hợp lệ.")
        out["size"] = [round(_num(v, 0.05, 30), 3) for v in size]
    if op in ("set", "add") and (op == "set" or edit.get("off") is not None):
        off = edit.get("off") or [0, 0, 0, 0]
        if not isinstance(off, list) or len(off) != 4:
            raise ValueError("Độ dời không hợp lệ.")
        out["off"] = [round(_num(off[0], -10, 10), 3), round(_num(off[1], -10, 10), 3),
                      round(_num(off[2], -5, 5), 3), round(_num(off[3], -math.pi, math.pi), 4)]
    if op == "add":
        who = edit.get("who")
        if who not in (card.get("_src") or {}):
            raise ValueError("Chọn một người đã vẽ vật này.")
        out["who"] = who
    if edit.get("label") is not None:
        if not isinstance(edit["label"], str) or not _LABEL.fullmatch(edit["label"]):
            raise ValueError("Loại vật không hợp lệ.")
        out["label"] = edit["label"]
    if op == "set" and not out.get("size") and not any(out["off"]) and not out.get("label"):
        raise ValueError("Chưa có gì thay đổi.")
    return out


class CardEdits:
    """Chỗ sửa tay theo từng bản đồng thuận: {"edits": {key: edit}, "log": [{key, prev, at}]}."""

    def __init__(self, root: Path):
        self.root = Path(root) / "card_edits"
        self.lock = threading.Lock()

    def _path(self, review_id: str) -> Path:
        if not isinstance(review_id, str) or not _ID.fullmatch(review_id):
            raise ValueError("Mã bản đồng thuận không hợp lệ.")
        return self.root / f"{review_id}.json"

    def get(self, review_id: str) -> dict[str, Any]:
        p = self._path(review_id)
        try:
            data = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
        except (OSError, ValueError):
            data = {}
        return {"edits": data.get("edits") or {}, "log": data.get("log") or []}

    def _write(self, review_id: str, data: dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        p = self._path(review_id)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)

    def set(self, review_id: str, key: str, edit: dict[str, Any] | None) -> dict[str, Any]:
        if not isinstance(key, str) or not _KEY.fullmatch(key):
            raise ValueError("Mã thẻ không hợp lệ.")
        with self.lock:
            data = self.get(review_id)
            data["log"].append({"key": key, "prev": data["edits"].get(key), "at": datetime.now(timezone.utc).isoformat()})
            data["log"] = data["log"][-500:]
            if edit is None:
                data["edits"].pop(key, None)
            else:
                data["edits"][key] = edit
            self._write(review_id, data)
            return data

    def set_many(self, review_id: str, items: dict[str, dict[str, Any]]) -> dict[str, Any]:
        if not items or len(items) > 5000 or not all(isinstance(k, str) and _KEY.fullmatch(k) for k in items):
            raise ValueError("Mã thẻ không hợp lệ.")
        at = datetime.now(timezone.utc).isoformat()
        with self.lock:
            data = self.get(review_id)
            for key, edit in items.items():
                data["log"].append({"key": key, "prev": data["edits"].get(key), "at": at})
                data["edits"][key] = edit
            data["log"] = data["log"][-max(500, len(items) + 100):]
            self._write(review_id, data)
            return data

    def undo(self, review_id: str, key: str) -> dict[str, Any]:
        with self.lock:
            data = self.get(review_id)
            for i in range(len(data["log"]) - 1, -1, -1):
                if data["log"][i]["key"] == key:
                    prev = data["log"].pop(i)["prev"]
                    if prev is None:
                        data["edits"].pop(key, None)
                    else:
                        data["edits"][key] = prev
                    break
            else:
                data["edits"].pop(key, None)
            self._write(review_id, data)
            return data

    def copy(self, src: str, dst: str) -> None:
        with self.lock:
            self._write(dst, self.get(src))


def _shape(ann: dict[str, Any], edit: dict[str, Any], label_id: int | None) -> None:
    if edit.get("size"):
        ann["scale"] = list(edit["size"])
    du, dv, dz, dyaw = edit.get("off") or (0, 0, 0, 0)
    yaw = float(ann["rotation"][2])
    pos = ann["position"]
    ann["position"] = [round(pos[0] + du * math.cos(yaw) - dv * math.sin(yaw), 5),
                       round(pos[1] + du * math.sin(yaw) + dv * math.cos(yaw), 5), round(pos[2] + dz, 5)]
    ann["rotation"] = [ann["rotation"][0], ann["rotation"][1], round((yaw + dyaw + math.pi) % (2 * math.pi) - math.pi, 6)]
    if label_id is not None:
        ann["label_id"] = label_id


def apply_edits(data: dict[str, Any], edits: dict[str, dict], cards: dict[str, dict]) -> int:
    """Áp các chỗ sửa tay lên đáp án Datumaro (sửa tại chỗ). Trả về số hộp sau khi sửa."""
    labels = data["categories"]["label"]["labels"]

    def lid(name: str | None) -> int | None:
        if not name:
            return None
        for i, obj in enumerate(labels):
            if obj["name"] == name:
                return i
        labels.append({"name": name, "parent": "", "attributes": []})
        return len(labels) - 1

    items = {it["id"]: it for it in data["items"]}
    tids = [a.get("attributes", {}).get("track_id", 0) for it in data["items"] for a in it["annotations"]]
    next_tid = max([t for t in tids if isinstance(t, int)] + [0]) + 1
    for key in sorted(edits):
        edit, card = edits[key], cards.get(key)
        if not card:
            continue
        if card["kind"] == "consensus":
            tid = card["track"]
            label_id = lid(edit.get("label"))
            only = edit.get("frame")
            for it in data["items"]:
                if only is not None and it["id"] != only:
                    continue
                keep = []
                for ann in it["annotations"]:
                    if ann.get("attributes", {}).get("track_id") == tid:
                        if edit["op"] == "delete":
                            continue
                        _shape(ann, edit, label_id)
                    keep.append(ann)
                it["annotations"] = keep
        elif edit["op"] == "add":
            src = (card.get("_src") or {}).get(edit["who"]) or {}
            tid, next_tid = next_tid, next_tid + 1
            for fid, sb in src.items():
                it = items.get(fid)
                if it is None:
                    continue
                ann = {"id": len(it["annotations"]), "type": "cuboid_3d",
                       "attributes": {"occluded": False, "track_id": tid, "keyframe": True, "outside": False},
                       "group": 0, "label_id": lid(edit.get("label") or sb[0]),
                       "position": [float(sb[2]), float(sb[3]), float(sb[4])],
                       "rotation": [float(sb[8]), float(sb[9]), float(sb[10])],
                       "scale": [float(sb[5]), float(sb[6]), float(sb[7])]}
                _shape(ann, {"size": edit.get("size"), "off": edit.get("off")}, None)
                it["annotations"].append(ann)
    for it in data["items"]:
        for i, ann in enumerate(it["annotations"]):
            ann["id"] = i
    return sum(len(it["annotations"]) for it in data["items"])


FIT_FRAMES = 30        # số khung tối đa gom điểm cho một vật
FIT_MAX_POINTS = 12000


def _ground_local(p: np.ndarray, c: list[Any], plane: tuple[np.ndarray, float] | None) -> float | None:
    """Độ cao mặt đất dưới vật, trong hệ của hộp c (0 = tâm hộp). Ưu tiên điểm thấp quanh vật, rồi mới tới mặt đường.
    Bỏ giá trị vô lý (cao hơn đáy hộp 40 cm hoặc thấp hơn 50 cm): quanh vật có thể không thấy mặt đất mà chỉ thấy
    xe khác, tường, dải phân cách."""
    bottom = -float(c[7]) / 2

    def sane(g: float | None) -> float | None:
        return g if g is not None and bottom - 0.5 < g < bottom + 0.4 else None
    g = sane(_ground_ring(p, c))
    if g is not None:
        return g
    if plane is not None and abs(float(plane[0][2])) > 0.5:
        n, off = plane
        zg = -(float(n[0]) * float(c[2]) + float(n[1]) * float(c[3]) + off) / float(n[2])
        return sane(zg - float(c[4]))
    return None


def _ground_ring(p: np.ndarray, c: list[Any]) -> float | None:
    yc = _yaw(c)
    d = p[:, :3] - np.array([c[2], c[3], c[4]], dtype=float)
    u = d[:, 0] * math.cos(yc) + d[:, 1] * math.sin(yc)
    v = -d[:, 0] * math.sin(yc) + d[:, 1] * math.cos(yc)
    near = (np.abs(u) < float(c[5]) / 2 + 1.5) & (np.abs(v) < float(c[6]) / 2 + 1.5) & (np.abs(d[:, 2]) < float(c[7]) + 1.5)
    ring = near & ((np.abs(u) > float(c[5]) / 2 + 0.3) | (np.abs(v) > float(c[6]) / 2 + 0.3)) & (d[:, 2] < 0)
    if int(ring.sum()) >= 20:
        # Mặt đất quanh vật có thể nghiêng (lề, rãnh): khớp mặt phẳng z = a·u + b·v + c cho lớp điểm thấp,
        # bỏ điểm lệch, rồi lấy độ cao ngay dưới tâm vật (c).
        ru, rv, rz = u[ring], v[ring], d[ring, 2]
        low = rz <= np.percentile(rz, 40)
        ru, rv, rz = ru[low], rv[low], rz[low]
        sol = None
        for _ in range(3):
            if len(rz) < 12:
                break
            A = np.c_[ru, rv, np.ones(len(rz))]
            sol = np.linalg.lstsq(A, rz, rcond=None)[0]
            ok = np.abs(A @ sol - rz) < 0.08
            if ok.all():
                break
            ru, rv, rz = ru[ok], rv[ok], rz[ok]
        if sol is not None and abs(sol[0]) < 0.25 and abs(sol[1]) < 0.25:
            return float(sol[2])
        return float(np.median(d[ring, 2][d[ring, 2] <= np.percentile(d[ring, 2], 25)]))
    return None


def _box_r(p: np.ndarray, c: list[Any]) -> np.ndarray:
    """Khoảng cách chuẩn hoá của từng điểm tới tâm hộp c: <= 1 là nằm trong hộp (chuẩn max theo nửa kích thước)."""
    yc = _yaw(c)
    d = p[:, :3] - np.array([c[2], c[3], c[4]], dtype=float)
    u = d[:, 0] * math.cos(yc) + d[:, 1] * math.sin(yc)
    v = -d[:, 0] * math.sin(yc) + d[:, 1] * math.cos(yc)
    h = [max(float(c[i]) / 2, 0.05) for i in (5, 6, 7)]
    return np.maximum(np.maximum(np.abs(u) / h[0], np.abs(v) / h[1]), np.abs(d[:, 2]) / h[2])


def _drop_neighbours(p: np.ndarray, b: list[Any], others: list[list[Any]], half: tuple[float, float, float]) -> np.ndarray:
    """Bỏ điểm thuộc vật khác đứng sát (vd hai người đi bộ cạnh nhau): điểm nằm trong hộp đáp án của vật khác ở
    cùng khung và gần vật đó hơn vật đang xét. Chỉ dùng hộp đã có trong đáp án, không đoán."""
    yc = _yaw(b)
    d = p[:, :3] - np.array([b[2], b[3], b[4]], dtype=float)
    u = d[:, 0] * math.cos(yc) + d[:, 1] * math.sin(yc)
    v = -d[:, 0] * math.sin(yc) + d[:, 1] * math.cos(yc)
    near = p[(np.abs(u) < half[0]) & (np.abs(v) < half[1]) & (np.abs(d[:, 2]) < half[2])]
    if not len(near) or not others:
        return near
    mine, drop = _box_r(near, b), np.zeros(len(near), dtype=bool)
    for o in others:
        r = _box_r(near, o)
        drop |= (r <= 1.0) & (r < mine)
    return near[~drop]


def gather_fit_points(overview: dict[str, Any], track: Any, points: Callable[[str], np.ndarray | None],
                      half: tuple[float, float, float],
                      plane: Callable[[np.ndarray], tuple[np.ndarray, float]] | None = None) -> dict[str, Any]:
    """Gom điểm LiDAR của một vật qua nhiều khung, mỗi khung đổi về hệ của hộp đáp án ở chính khung đó.
    Trả {"pts": mảng N×3 (m), "ground": độ cao mặt đất (m, hệ của hộp) hoặc None, "frames": số khung}."""
    seen = [(fid, b) for fid, fr in overview["frames"].items() for b in fr.get("ref") or [] if b[1] == track]
    others = {fid: [o for o in fr.get("ref") or [] if o[1] != track] for fid, fr in overview["frames"].items()}
    if len(seen) > FIT_FRAMES:
        seen = [seen[i] for i in np.linspace(0, len(seen) - 1, FIT_FRAMES).astype(int)]
    chunks, grounds, views, used = [], [], [], 0
    for fid, b in seen:
        p = points(fid)
        if p is None or not len(p):
            continue
        p = np.asarray(p, dtype=float)
        used += 1
        loc = np.asarray(_crop(_drop_neighbours(p, b, others.get(fid) or [], half), b, half),
                         dtype=float).reshape(-1, 3) / 100.0
        chunks.append(loc)
        # hướng từ vật tới cảm biến LiDAR (gốc của khung), trong hệ của hộp: biết mặt nào bị khuất
        yb, dist = _yaw(b), math.hypot(float(b[2]), float(b[3]))
        if dist > 1e-6:
            sx, sy = -float(b[2]) / dist, -float(b[3]) / dist
            views.append((sx * math.cos(yb) + sy * math.sin(yb), -sx * math.sin(yb) + sy * math.cos(yb)))
        pl = None
        if plane is not None:
            try:
                pl = plane(p[:, :3])
            except (ValueError, IndexError):
                pl = None
        g = _ground_local(p, b, pl)
        if g is not None:
            grounds.append(g)
    pts = np.concatenate(chunks) if chunks else np.zeros((0, 3))
    if len(pts) > FIT_MAX_POINTS:
        pts = pts[np.linspace(0, len(pts) - 1, FIT_MAX_POINTS).astype(int)]
    view = None
    if views:
        mu, mv = float(np.mean([w[0] for w in views])), float(np.mean([w[1] for w in views]))
        view = (mu, mv) if math.hypot(mu, mv) > 0.3 else None  # nhìn từ nhiều phía: coi như thấy đủ
    return {"pts": pts, "ground": float(np.median(grounds)) if grounds else None, "frames": used, "view": view}


def fit_box(pts: np.ndarray, ground: float | None, box: dict[str, float], margin: float = 0.25,
            pad: float = 0.05, min_points: int = 10, partial: float = 0.75,
            view: tuple[float, float] | None = None) -> dict[str, Any]:
    """Co hộp cho vừa khít điểm LiDAR bên trong, GIỮ NGUYÊN hướng xe. Chỉ là phép tính trên số đo, không phải AI.
    box: {du, dv, dz, dyaw, L, W, H} trong hệ của vật (m, rad). Điểm xét: trong hộp hiện tại nới thêm `margin`,
    cao hơn mặt đất 12 cm. Dài/rộng lấy phân vị 2–98% cộng `pad`; đỉnh lấy điểm cao thứ k (tia trên cao thưa);
    đáy đặt lên mặt đất nếu đo được.
    LiDAR chỉ thấy mặt quay về phía cảm biến. Có `view` (hướng từ vật tới cảm biến, hệ của vật): chiều nào cảm biến
    nhìn dọc theo (trong 60°) thì chỉ áp mặt gần vào điểm đo, mặt xa (bị khuất) giữ chỗ cũ, chỉ nới ra khi điểm vượt
    quá. Không có `view`: chiều nào điểm phủ chưa tới `partial` kích thước cũ thì giữ kích thước cũ, áp vào cạnh có điểm."""
    du, dv, dz, yaw = (float(box[k]) for k in ("du", "dv", "dz", "dyaw"))
    L, W, H = (float(box[k]) for k in ("L", "W", "H"))
    if not all(math.isfinite(v) for v in (du, dv, dz, yaw, L, W, H)) or min(L, W, H) <= 0:
        raise ValueError("Hộp hiện tại không hợp lệ.")
    if ground is not None and not dz - H / 2 - 0.5 < ground < dz - H / 2 + 0.4:
        ground = None
    p = np.asarray(pts, dtype=float).reshape(-1, 3)
    cs, sn = math.cos(yaw), math.sin(yaw)
    x = (p[:, 0] - du) * cs + (p[:, 1] - dv) * sn
    y = -(p[:, 0] - du) * sn + (p[:, 1] - dv) * cs
    z = p[:, 2]
    floor = ground + 0.12 if ground is not None else dz - H / 2 + 0.1
    keep = (np.abs(x) < L / 2 + margin) & (np.abs(y) < W / 2 + margin) & (z > floor) & (z < dz + H / 2 + margin)
    n = int(keep.sum())
    if n < min_points:
        raise ValueError(f"Chỉ có {n} điểm LiDAR trong hộp, chưa đủ để ôm sát. Hãy sửa tay.")
    x, y, z = x[keep], y[keep], z[keep]
    z0 = float(np.percentile(z, 2))
    # Tia LiDAR ở trên cao rất thưa (nóc xe buýt, xe tải chỉ có một vài hàng điểm): phân vị 98% sẽ cắt mất nóc.
    # Đỉnh lấy điểm cao thứ k (k = 0,5% số điểm, ít nhất 3) để vẫn bỏ được vài điểm nhiễu lẻ.
    z1 = float(np.sort(z)[-max(3, int(0.005 * len(z)))])
    # không đo được mặt đất: giữ đáy cũ, chỉ hạ xuống nếu có điểm thấp hơn (phần dưới có thể bị che)
    bottom = (ground if ground < z0 else float(z0) - pad) if ground is not None else min(dz - H / 2, float(z0) - pad)
    top = float(z1) + pad
    notes, kept = [], []
    if n < 40 and top < dz + H / 2:
        # vật xa, chỉ vài hàng tia quét trúng: không đủ điểm để biết đỉnh, giữ đỉnh cũ
        top = dz + H / 2
        notes.append(f"Chỉ có {n} điểm LiDAR (vật xa) nên giữ đỉnh cũ.")
    if top - bottom < partial * H and ground is not None and z0 > ground + 0.5:
        # phần dưới bị che (hàng rào, xe khác) nên không tin được phần trên: giữ đỉnh cũ, chỉ đặt đáy lên mặt đất.
        # Hộp chỉ vẽ quá cao thì vẫn thấy điểm sát đất (bánh xe), nên vẫn co xuống bình thường.
        top = max(top, dz + H / 2)
        kept.append("cao")
    nH = top - bottom

    vu = vv = 0.0
    if view is not None:
        n_v = math.hypot(*view) or 1.0
        a, b = view[0] / n_v, view[1] / n_v
        vu, vv = a * cs + b * sn, -a * sn + b * cs  # đổi sang hệ của hộp đang sửa

    def axis(vals: np.ndarray, old: float, name: str, look: float) -> tuple[float, float]:
        lo, hi = (float(v) for v in np.percentile(vals, [2, 98]))
        if abs(look) > 0.5:
            kept.append(name)
            if look < 0:   # cảm biến ở phía âm: mặt âm thấy được, mặt dương bị khuất
                near, far = lo - pad, max(old / 2, hi + pad)
            else:
                near, far = hi + pad, min(-old / 2, lo - pad)
            return max(abs(far - near), 0.1), (near + far) / 2
        size = hi - lo + 2 * pad
        if size >= partial * old:
            return size, (lo + hi) / 2
        kept.append(name)
        # chỉ thấy một phía: giữ kích thước cũ, áp vào cạnh có điểm gần cạnh cũ hơn
        if abs(hi + pad - old / 2) <= abs(lo - pad + old / 2):
            return old, hi + pad - old / 2
        return old, lo - pad + old / 2
    nL, cx = axis(x, L, "dài", vu)
    nW, cy = axis(y, W, "rộng", vv)
    if kept:
        notes.append(f"LiDAR chỉ thấy một phía theo chiều {' và '.join(kept)}: đã áp mặt thấy được vào điểm đo, "
                     "mặt bị khuất giữ như cũ. Hãy kiểm lại phía bị khuất.")
    if ground is None:
        notes.append("Không đo được mặt đất quanh vật nên giữ đáy cũ.")
    return {"du": round(du + cx * cs - cy * sn, 3), "dv": round(dv + cx * sn + cy * cs, 3),
            "dz": round((bottom + top) / 2, 3), "dyaw": round(yaw, 4),
            "L": round(max(nL, 0.1), 3), "W": round(max(nW, 0.1), 3), "H": round(max(nH, 0.1), 3),
            "points": n, "ground": ground is not None, "notes": notes}


def copy_decisions(store: CardDecisions, src: str, dst: str) -> None:
    data = store.get(src)
    if data:
        store.root.mkdir(parents=True, exist_ok=True)
        store._path(dst).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


# --- Hồ sơ tự duyệt, trả lại đúng chỗ sai, gộp lại chỉ duyệt vật đã đổi -------------------------------------

LABEL_VI = {"car": "Ô tô", "truck": "Xe tải", "bus": "Xe buýt", "pedestrian": "Người đi bộ", "motorcycle": "Xe máy",
            "bicycle": "Xe đạp", "trailer": "Rơ-moóc", "construction_vehicle": "Xe công trình", "barrier": "Rào chắn",
            "traffic_cone": "Cọc giao thông"}
# Ngưỡng "lệch" giống bảng so trên thẻ (tools/studio_ui/cards.js, TOL)
TOL = {"L": 0.3, "W": 0.2, "H": 0.2, "pos": 0.4, "z": 0.25, "yaw": 10.0}


def card_name(card: dict[str, Any]) -> str:
    return LABEL_VI.get(card["label"], card["label"]) + (f" #{card['track']}" if card["kind"] == "consensus" else "")


def person_issues(d: dict[str, Any], card: dict[str, Any]) -> list[str]:
    """Các chỗ một người vẽ lệch so với hộp đáp án của thẻ (rỗng = khớp)."""
    if d.get("missing"):
        return ["Không vẽ"]
    cons = card.get("cons")
    if not cons:
        return []
    out = []
    yaw = abs((float(d["dyaw"]) + math.pi) % (2 * math.pi) - math.pi) * 180 / math.pi
    if yaw > TOL["yaw"]:
        out.append("Ngược đầu xe" if yaw > 150 else f"Lệch hướng {round(yaw)}°")
    for k, more, less in (("L", "Dài", "Ngắn"), ("W", "Rộng", "Hẹp"), ("H", "Cao", "Thấp")):
        diff = float(d[k]) - float(cons[k])
        if abs(diff) > TOL[k]:
            out.append(f"{more if diff > 0 else less} hơn {abs(diff):.2f} m")
    pos = math.hypot(float(d["du"]), float(d["dv"]))
    if pos > TOL["pos"]:
        out.append(f"Tâm lệch {pos:.2f} m")
    if abs(float(d["dz"])) > TOL["z"]:
        out.append(f"Đáy {'cao' if d['dz'] > 0 else 'thấp'} hơn {round(abs(float(d['dz'])) * 100)} cm")
    if d.get("label") != card["label"]:
        out.append(f"Gán là {LABEL_VI.get(d.get('label'), d.get('label'))}")
    return out


def return_fixes(cards: list[dict[str, Any]], decisions: dict[str, Any], edits: dict[str, Any]) -> list[dict[str, Any]]:
    """Danh sách vật cần người vẽ sửa (đánh "cần sửa" mà giảng viên chưa tự sửa), kèm lỗi của từng người."""
    out = []
    for c in cards:
        dec = decisions.get(c["key"])
        if not dec or dec.get("status") != "fix" or c["key"] in edits:
            continue
        people = []
        for d in c["drawn"]:
            if c["kind"] == "minority":
                issues = ["Không vẽ vật này"] if d.get("missing") else ["Có vẽ vật này (ít người vẽ)"]
            else:
                issues = person_issues(d, c)
            if issues:
                people.append({"who": d["who"], "issues": issues})
        out.append({"key": c["key"], "name": card_name(c), "kind": c["kind"], "frame": c["frame"],
                    "frames_n": c.get("frames_n", 1), "note": dec.get("note", ""), "people": people})
    return out


def clean_audit(raw: Any, cards: list[dict[str, Any]], decisions: dict[str, Any], edits: dict[str, Any]) -> dict[str, Any]:
    """Hồ sơ tự duyệt lưu kèm khi phê duyệt: ngưỡng đã dùng, vật tự duyệt, mẫu kiểm. Số liệu duyệt tay đếm ở máy chủ."""
    keys = {c["key"] for c in cards}
    out: dict[str, Any] = {"cards": len(cards),
                           "ok": sum(1 for k, v in decisions.items() if k in keys and v.get("status") == "ok"),
                           "fix": sum(1 for k, v in decisions.items() if k in keys and v.get("status") == "fix"),
                           "kept": sum(1 for k, v in decisions.items() if k in keys and v.get("kept")),
                           "edits": sum(1 for k in edits if k in keys)}
    if not isinstance(raw, dict):
        return out
    cfg = raw.get("auto") if isinstance(raw.get("auto"), dict) else {}
    auto = {"on": bool(cfg.get("on"))}
    if "aql" in cfg:
        auto["aql"] = bool(cfg["aql"])
    for k, lo, hi in (("pos", 0, 5), ("size", 0, 100), ("yaw", 0, 90), ("sample", 0, 100)):
        v = cfg.get(k)
        if type(v) in (int, float) and math.isfinite(v) and lo <= v <= hi:
            auto[k] = round(float(v), 3)

    def key_list(name: str) -> list[str]:
        v = raw.get(name)
        return sorted({k for k in v if isinstance(k, str) and k in keys})[:5000] if isinstance(v, list) else []
    out.update(auto=auto, broken=bool(raw.get("broken")), auto_keys=key_list("auto_keys"),
               sample_keys=key_list("sample_keys"))
    out["auto_n"] = len(out["auto_keys"])
    # nghiệm thu lô theo ISO 2859-1 (AQL 2,5): cỡ lô, cỡ mẫu, số lỗi chấp nhận, số mẫu phải sửa
    aql = raw.get("aql") if isinstance(raw.get("aql"), dict) else None
    if aql:
        clean = {}
        for k in ("lot", "n", "ac", "defects"):
            v = aql.get(k)
            if type(v) is int and 0 <= v <= 100000:
                clean[k] = v
        if isinstance(aql.get("letter"), str) and re.fullmatch(r"[A-R]", aql["letter"]):
            clean["letter"] = aql["letter"]
        if clean:
            clean["level"] = 2.5
            out["aql"] = clean
    out["samples_checked"] = sum(1 for k in out["sample_keys"] if k in decisions or k in edits)
    return out


def _box_of(row: list[Any]) -> tuple[float, ...]:
    return tuple(float(v) for v in row[2:8]) + (float(row[10]),)


def _same_box(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    dyaw = abs((a[6] - b[6] + math.pi) % (2 * math.pi) - math.pi)
    return (math.dist(a[:3], b[:3]) < 0.05 and max(abs(a[i] - b[i]) for i in (3, 4, 5)) < 0.03
            and dyaw < math.radians(1))


def match_tracks(old: dict[str, Any], new: dict[str, Any]) -> dict[Any, tuple[Any, bool]]:
    """Ghép vật của bản gộp mới với bản gộp lần trước: cùng loại, tâm gần nhau (< 0,5 m) ở đa số khung chung.
    Trả {mã mới: (mã cũ, không đổi?)}. Không đổi = có ở đúng các khung cũ và hộp ở mọi khung gần như trùng."""
    def per_track(ov):
        out: dict[Any, dict[str, list]] = {}
        for fid, fr in ov["frames"].items():
            for b in fr.get("ref") or []:
                out.setdefault(b[1], {})[fid] = b
        return out
    olds, news = per_track(old), per_track(new)
    votes: dict[tuple, int] = {}
    for nt, nf in news.items():
        for fid, nb in nf.items():
            for ot, of in olds.items():
                ob = of.get(fid)
                if ob is not None and ob[0] == nb[0] and math.hypot(ob[2] - nb[2], ob[3] - nb[3]) < 0.5:
                    votes[(nt, ot)] = votes.get((nt, ot), 0) + 1
    out, used = {}, set()
    for (nt, ot), n in sorted(votes.items(), key=lambda kv: -kv[1]):
        if nt in out or ot in used or n * 2 < min(len(news[nt]), len(olds[ot])):
            continue
        used.add(ot)
        same = set(news[nt]) == set(olds[ot]) and all(_same_box(_box_of(news[nt][f]), _box_of(olds[ot][f]))
                                                     for f in news[nt])
        out[nt] = (ot, same)
    return out


def carry_over(old_cards: list[dict[str, Any]], new_cards: list[dict[str, Any]], tracks: dict[Any, tuple[Any, bool]],
               old_decisions: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """So bản gộp mới với lần đã trả lại: {mã thẻ mới: {"from", "same", "status", "note"}}.
    Vật đã "Đạt" mà không đổi thì giữ quyết định; vật lần trước cần sửa thì luôn phải xem lại."""
    by_track = {c["track"]: c for c in old_cards if c["kind"] == "consensus"}
    minority_old = [c for c in old_cards if c["kind"] == "minority"]
    out: dict[str, dict[str, Any]] = {}
    for c in new_cards:
        old, same = None, False
        if c["kind"] == "consensus" and c["track"] in tracks:
            ot, same = tracks[c["track"]]
            old = by_track.get(ot)
        elif c["kind"] == "minority":
            old = next((o for o in minority_old if o["frame"] == c["frame"] and o["label"] == c["label"]
                        and math.dist(o.get("at") or (1e9,) * 3, c.get("at") or (0,) * 3) < 0.3), None)
            same = bool(old) and old.get("votes") == c.get("votes") and old.get("frames_n") == c.get("frames_n")
        if old is None:
            continue
        dec = old_decisions.get(old["key"]) or {}
        out[c["key"]] = {"from": old["key"], "same": bool(same), "status": dec.get("status"), "note": dec.get("note", "")}
    return out


def kept_decisions(carry: dict[str, dict[str, Any]]) -> dict[str, Any]:
    at = datetime.now(timezone.utc).isoformat()
    return {k: {"status": "ok", "note": "Giữ quyết định lần trước: vật không đổi", "at": at, "kept": True}
            for k, v in carry.items() if v["same"] and v["status"] == "ok"}
