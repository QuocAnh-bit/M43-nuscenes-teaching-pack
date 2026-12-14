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
    print(f"==> {ok}/9 test PASS")


if __name__ == "__main__":
    main()
