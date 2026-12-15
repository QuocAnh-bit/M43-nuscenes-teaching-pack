#!/usr/bin/env python
"""Ảnh camera trên thẻ chiếu lại hộp đã sửa: phép chiếu trong trình duyệt (cards.js, chạy bằng node) phải trùng
phép chiếu phía server (_project_boxes_for_cam) của chính hộp sau khi áp chỗ sửa (_shape).

Chạy: python qa/studio_tests/test_card_camera.py   (cần node trong PATH)
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))
os.environ["M43_STATE_DIR"] = tempfile.mkdtemp(prefix="m43_cam_state_")

from tools import m43_studio as ms  # noqa: E402
from tools.studio_cards import _shape  # noqa: E402


def js_functions() -> str:
    """Lấy nguyên văn CORNERS, euler, camPoly từ cards.js (không chép lại công thức trong test)."""
    src = (REPO / "tools" / "studio_ui" / "cards.js").read_text(encoding="utf-8")
    corners = re.search(r"const CORNERS = .*?;\n", src).group(0)
    euler = re.search(r"function euler\(.*?\n  }\n", src, re.S).group(0)
    cam = re.search(r"function camPoly\(.*?\n  }\n", src, re.S).group(0)
    return corners + euler + cam


def calib() -> dict:
    """Camera nhìn về phía trước xe (trục x LiDAR), lệch nhẹ, giống calib/<cảnh>.json của bộ đề riêng."""
    a = 0.05
    r_lidar_to_cam = np.array([[0, -1, 0], [0, 0, -1], [1, 0, 0]], dtype=float)  # x trước -> z camera
    rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    k = np.array([[800.0, 0, 800], [0, 800.0, 425], [0, 0, 1]])
    return {"CAM_FRONT.jpg": (r_lidar_to_cam @ rz, np.array([0.1, -0.3, -0.2]), k, 1600, 850)}


def main() -> int:
    node = shutil.which("node")
    if not node:
        print("==> BỎ QUA: không có node để chạy cards.js")
        return 0
    ok = 0
    c = ["car", 7, 14.0, 2.5, -0.6, 4.4, 1.9, 1.6, 0.0, 0.02, 0.4]  # nhãn | track | x y z | L W H | rx ry yaw
    card = {"camera": {"file": "CAM_FRONT.jpg", "box": [c[2], c[3], c[4], c[8], c[9], c[10]], "crop": [0, 0, 10, 10]}}
    built = {"cards": [card, {"camera": {"file": "CAM_BACK.jpg"}}, {"camera": None}]}
    ms._attach_card_cameras(built, calib())
    cam = built["cards"][0]["camera"]
    assert len(cam["P"]) == 3 and len(cam["P"][0]) == 4 and cam["size"] == [1600, 850], cam
    assert "P" not in built["cards"][1]["camera"]  # camera không có trong hiệu chuẩn: giữ nguyên như cũ
    ok += 1

    r_rel, t_rel, k_mat, w, h = calib()["CAM_FRONT.jpg"]
    edits = [{"du": 0, "dv": 0, "dz": 0, "dyaw": 0, "L": c[5], "W": c[6], "H": c[7]},           # không sửa
             {"du": 0.35, "dv": -0.2, "dz": 0.1, "dyaw": 0.12, "L": 4.1, "W": 1.8, "H": 1.45},  # ôm sát / kéo
             {"du": -1.0, "dv": 0.6, "dz": -0.15, "dyaw": -0.4, "L": 5.0, "W": 2.2, "H": 1.9}]
    js = js_functions() + f"""
const c = {{camera: {json.dumps(cam)}}};
console.log(JSON.stringify({json.dumps(edits)}.map(b => camPoly(c, b))));
"""
    out = subprocess.run([node, "-e", js], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    polys = json.loads(out.stdout)
    for e, poly in zip(edits, polys):
        ann = {"position": [c[2], c[3], c[4]], "rotation": [c[8], c[9], c[10]], "scale": [c[5], c[6], c[7]]}
        _shape(ann, {"off": [e["du"], e["dv"], e["dz"], e["dyaw"]], "size": [e["L"], e["W"], e["H"]]}, None)
        box = ["car", 7, *ann["position"], *ann["scale"], *ann["rotation"]]
        ref = ms._project_boxes_for_cam([box], r_rel, t_rel, k_mat, w, h)
        assert ref and poly, (e, ref, poly)
        err = max(abs(a - b) for a, b in zip(poly, ref[0][1]))
        assert err < 0.2, (e, err)   # server làm tròn 0.1 px
        ok += 1

    # hộp ra sau camera: không vẽ (trả null) thay vì vẽ hình méo
    js2 = js_functions() + f"""
const c = {{camera: {json.dumps(cam)}}};
console.log(JSON.stringify(camPoly(c, {{du: -16, dv: 0, dz: 0, dyaw: 0, L: 4, W: 2, H: 1.5}})));
console.log(JSON.stringify(camPoly({{camera: {{box: [0,0,0,0,0,0]}}}}, {{du: 0, dv: 0, dz: 0, dyaw: 0, L: 4, W: 2, H: 1.5}})));
"""
    out2 = subprocess.run([node, "-e", js2], capture_output=True, text=True, timeout=60)
    assert out2.stdout.split() == ["null", "null"], out2
    ok += 1
    print(f"==> {ok}/5 test PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
