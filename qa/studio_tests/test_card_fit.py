"""Nút "Ôm sát điểm LiDAR": co hộp theo điểm đo, giữ hướng xe, đáy chạm mặt đất. Không dùng AI."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.studio_cards import fit_box, gather_fit_points  # noqa: E402


def car_points(cx, cy, yaw, L=4.2, W=1.8, H=1.5, ground=-1.0, n=1500, seed=0, slope=0.0):
    """Điểm trên bề mặt một hộp xe đặt trên mặt đất z=ground, cộng điểm mặt đất xung quanh (hệ thế giới)."""
    rng = np.random.default_rng(seed)
    u = rng.uniform(-L / 2, L / 2, n)
    v = rng.choice([-W / 2, W / 2], n) * rng.uniform(0.9, 1.0, n)
    z = ground + rng.uniform(0.25, H, n)
    car = np.c_[cx + u * math.cos(yaw) - v * math.sin(yaw), cy + u * math.sin(yaw) + v * math.cos(yaw), z]
    gx, gy = rng.uniform(cx - 6, cx + 6, 3000), rng.uniform(cy - 6, cy + 6, 3000)
    g = np.c_[gx, gy, ground + slope * (gy - cy) + rng.normal(0, 0.01, 3000)]  # mặt đất có thể nghiêng
    return np.vstack([car, g])


def ped_points(cx, cy, n=400, seed=0, ground=-1.0):
    """Điểm trên thân một người đi bộ (trụ bán kính ~0.2 m, cao 1.7 m) đứng trên mặt đất."""
    rng = np.random.default_rng(seed)
    a, rad = rng.uniform(0, 2 * math.pi, n), rng.uniform(0.15, 0.25, n)
    return np.c_[cx + rad * np.cos(a), cy + rad * np.sin(a), ground + rng.uniform(0.05, 1.7, n)]


def main():
    ok = 0
    # 1) hộp đáp án lệch tâm, quá to, lơ lửng -> ôm sát về đúng xe, giữ hướng, đáy chạm đất
    yaw = 0.6
    pts = car_points(20.0, 5.0, yaw)
    ref = ["car", 7, 20.4, 5.3, 0.2, 5.0, 2.4, 2.2, 0, 0, yaw]  # nhãn | track | x y z | L W H | rx ry yaw
    overview = {"frames": {"f0": {"ref": [ref]}, "f1": {"ref": [ref]}}}
    got = gather_fit_points(overview, 7, lambda fid: pts, (5.0, 3.5, 3.0))
    assert got["frames"] == 2 and len(got["pts"]) > 1000
    assert got["ground"] is not None and abs(got["ground"] - (-1.0 - 0.2)) < 0.05, got["ground"]
    box = {"du": 0, "dv": 0, "dz": 0, "dyaw": 0, "L": 5.0, "W": 2.4, "H": 2.2}
    assert got["view"] is not None and got["view"][0] < -0.5  # cảm biến ở phía sau xe (theo trục dọc)
    fit = fit_box(got["pts"], got["ground"], box)  # không có hướng cảm biến: ôm cả hai phía
    assert fit["dyaw"] == 0 and fit["ground"]
    assert abs(fit["L"] - 4.2) < 0.25 and abs(fit["W"] - 1.8) < 0.25 and abs(fit["H"] - 1.5) < 0.2, fit
    # tâm xe thật nằm ở (-0.4, -0.3) trong hệ thế giới so với hộp -> đổi về hệ của hộp
    dx, dy = 20.0 - 20.4, 5.0 - 5.3
    eu, ev = dx * math.cos(yaw) + dy * math.sin(yaw), -dx * math.sin(yaw) + dy * math.cos(yaw)
    assert abs(fit["du"] - eu) < 0.15 and abs(fit["dv"] - ev) < 0.15, (fit, eu, ev)
    bottom = fit["dz"] - fit["H"] / 2
    assert abs(bottom - (-1.2)) < 0.05, bottom  # đáy đúng mặt đất (ground -1.0, tâm hộp z=0.2)
    ok += 1
    # 2) giữ đúng hướng hiện tại do giảng viên xoay, kể cả khi đã xoay
    fit2 = fit_box(got["pts"], got["ground"], {**box, "dyaw": 0.05})
    assert fit2["dyaw"] == 0.05
    ok += 1
    # 3) không có mặt đất: đáy lấy theo điểm thấp nhất, có ghi chú
    fit3 = fit_box(got["pts"], None, {**box, "dz": 0.0})
    assert not fit3["ground"] and fit3["notes"]
    ok += 1
    # 4) quá ít điểm hoặc hộp hỏng thì báo lỗi, không đoán
    for bad_pts, bad_box in [(np.zeros((3, 3)), box), (got["pts"], {**box, "L": float("nan")})]:
        try:
            fit_box(bad_pts, None, bad_box)
        except ValueError:
            continue
        raise AssertionError("Không báo lỗi")
    ok += 1
    # 5) LiDAR chỉ thấy nửa sau của xe: giữ chiều dài cũ, áp hộp vào cạnh sau (không co mất nửa bị khuất)
    half = got["pts"][got["pts"][:, 0] < -0.3]
    fit5 = fit_box(half, got["ground"], {**box, "L": 4.3, "du": eu, "dv": ev})
    assert fit5["L"] == 4.3 and any("một phía" in n for n in fit5["notes"]), fit5
    rear = fit5["du"] - fit5["L"] / 2
    true_rear = eu - 4.2 / 2
    assert abs(rear - true_rear) < 0.2, (rear, true_rear)
    ok += 1
    # 6) có hướng cảm biến (nhìn từ phía sau): mặt sau áp vào điểm đo, mặt trước bị khuất giữ chỗ cũ
    fit6 = fit_box(got["pts"], got["ground"], box, view=got["view"])
    front, rear6 = fit6["du"] + fit6["L"] / 2, fit6["du"] - fit6["L"] / 2
    assert abs(front - 2.5) < 0.02, fit6                       # mặt trước của hộp cũ (L=5.0)
    assert abs(rear6 - (eu - 2.1)) < 0.2, (rear6, eu - 2.1)   # mặt sau thật của xe
    assert abs(fit6["W"] - 1.8) < 0.25 and any("bị khuất" in n for n in fit6["notes"]), fit6
    ok += 1
    # 7) mặt đất nghiêng 15% sang ngang: đáy lấy đúng độ cao mặt đất ngay dưới tâm vật
    pts7 = car_points(20.0, 5.0, yaw, slope=0.15, seed=3)
    got7 = gather_fit_points(overview, 7, lambda fid: pts7, (5.0, 3.5, 3.0))
    assert abs(got7["ground"] - (-1.0 + 0.15 * 0.3 - 0.2)) < 0.08, got7["ground"]
    ok += 1
    # 8) bị che phần dưới và nóc (chỉ thấy dải giữa thân): giữ đỉnh cũ, không làm xe thấp đi
    mid = got["pts"][(got["pts"][:, 2] > -0.6) & (got["pts"][:, 2] < -0.2)]
    fit8 = fit_box(mid, got["ground"], box)
    assert abs((fit8["dz"] + fit8["H"] / 2) - 1.1) < 0.02 and fit8["H"] > 2.0, fit8   # đỉnh cũ: dz 0 + H/2 1.1
    ok += 1
    # 9) vật xa, chỉ vài chục điểm ở thân dưới: giữ đỉnh cũ
    few = got["pts"][(got["pts"][:, 2] > -1.0) & (got["pts"][:, 2] < -0.6)][:25]
    fit9 = fit_box(few, got["ground"], {**box, "H": 1.6, "dz": -0.4})
    assert abs((fit9["dz"] + fit9["H"] / 2) - 0.4) < 0.02 and any("vật xa" in n for n in fit9["notes"]), fit9
    ok += 1
    # 10) hai người đi bộ đứng sát nhau (tâm cách 0.6 m): không nuốt điểm của người bên cạnh đã có hộp riêng
    rng = np.random.default_rng(1)
    gnd = np.c_[rng.uniform(4, 16, 3000), rng.uniform(-6, 6, 3000), -1.0 + rng.normal(0, .01, 3000)]
    pts10 = np.vstack([ped_points(10, 0, seed=1), ped_points(10, 0.6, seed=2), gnd])
    a = ["pedestrian", 3, 10.05, 0.05, -0.1, 0.9, 0.9, 1.9, 0, 0, 0.0]
    b = ["pedestrian", 4, 10.0, 0.62, -0.1, 0.7, 0.7, 1.9, 0, 0, 0.0]
    ov10 = {"frames": {"f0": {"ref": [a, b]}}}
    got10 = gather_fit_points(ov10, 3, lambda fid: pts10, (2.0, 2.0, 2.0))
    fit10 = fit_box(got10["pts"], got10["ground"], {"du": 0, "dv": 0, "dz": 0, "dyaw": 0, "L": 0.9, "W": 0.9, "H": 1.9},
                    view=got10["view"])
    assert fit10["W"] < 0.7 and abs(fit10["dv"] - (-0.05)) < 0.12, fit10   # rộng thật 0.5 m, tâm thật lệch -5 cm
    ok += 1
    # 11) xe tải 10 m, nửa trước bị xe khác che, cảm biến phía sau: mặt sau áp vào điểm, giữ chiều dài cũ
    tr = car_points(20, 8, 0.0, L=10, W=2.5, H=3.4, n=4000, seed=5)
    vis = tr[~((tr[:, 0] > 21) & (tr[:, 2] > -0.99))]
    t = ["truck", 9, 20.2, 8.1, 0.75, 10.3, 2.7, 3.6, 0, 0, 0.0]
    got11 = gather_fit_points({"frames": {"f0": {"ref": [t]}}}, 9, lambda fid: vis, (6.5, 3.0, 3.0))
    fit11 = fit_box(got11["pts"], got11["ground"], {"du": 0, "dv": 0, "dz": 0, "dyaw": 0, "L": 10.3, "W": 2.7, "H": 3.6},
                    view=got11["view"])
    assert fit11["L"] > 10.0 and abs((fit11["du"] - fit11["L"] / 2) - (-5.2)) < 0.2, fit11   # mặt sau thật ở -5.2 m
    assert abs(fit11["W"] - 2.5) < 0.25 and abs(fit11["H"] - 3.4) < 0.25, fit11
    ok += 1
    print(f"==> {ok}/11 test PASS")


if __name__ == "__main__":
    main()
