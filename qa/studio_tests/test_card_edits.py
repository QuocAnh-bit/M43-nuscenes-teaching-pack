"""Chỗ sửa tay của giảng viên trên thẻ từng vật: kiểm tra đầu vào và cách áp lên đáp án Datumaro."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.studio_cards import apply_edits, clean_edit  # noqa: E402


def ann(tid, x, y, yaw=0.0, label=0):
    return {"id": 0, "type": "cuboid_3d", "attributes": {"track_id": tid, "outside": False}, "group": 0,
            "label_id": label, "position": [x, y, 1.0], "rotation": [0.0, 0.0, yaw], "scale": [4.0, 2.0, 1.5]}


def scene():
    return {"categories": {"label": {"labels": [{"name": "car", "parent": "", "attributes": []}]}},
            "items": [{"id": "f0", "annotations": [ann(1, 10, 0, math.pi / 2), ann(2, 0, 5)]},
                      {"id": "f1", "annotations": [ann(1, 11, 0, math.pi / 2)]}]}


CONS = {"key": "t1", "kind": "consensus", "track": 1}
MINO = {"key": "g0_7", "kind": "minority", "_src": {"An": {"f1": ["pedestrian", 7, 3, 3, 0.9, 0.7, 0.6, 1.7, 0, 0, 0.5]}}}


def main():
    ok = 0
    # 1) sửa kích thước + dời theo hướng xe, áp cho mọi khung của vật
    d = scene()
    e = clean_edit({"op": "set", "size": [4.5, 2.0, 1.5], "off": [1.0, 0, -0.2, 0.1]}, CONS)
    n = apply_edits(d, {"t1": e}, {"t1": CONS})
    a0, a1 = d["items"][0]["annotations"][0], d["items"][1]["annotations"][0]
    assert n == 3 and a0["scale"] == [4.5, 2.0, 1.5] and a1["scale"] == [4.5, 2.0, 1.5]
    assert abs(a0["position"][1] - 1.0) < 1e-6 and abs(a0["position"][0] - 10) < 1e-6  # yaw 90°: dời dọc = +y
    assert abs(a0["position"][2] - 0.8) < 1e-6 and abs(a0["rotation"][2] - (math.pi / 2 + 0.1)) < 1e-6
    assert d["items"][0]["annotations"][1]["position"] == [0, 5, 1.0]  # vật khác không đổi
    ok += 1
    # 2) xoá vật khỏi mọi khung
    d = scene()
    assert apply_edits(d, {"t1": clean_edit({"op": "delete"}, CONS)}, {"t1": CONS}) == 1
    ok += 1
    # 3) thêm vật ít người vẽ theo hộp của một người, nhãn mới được thêm vào danh mục
    d = scene()
    assert apply_edits(d, {"g0_7": clean_edit({"op": "add", "who": "An"}, MINO)}, {"g0_7": MINO}) == 4
    added = d["items"][1]["annotations"][-1]
    assert added["attributes"]["track_id"] == 3 and d["categories"]["label"]["labels"][added["label_id"]]["name"] == "pedestrian"
    assert [a["id"] for a in d["items"][1]["annotations"]] == [0, 1]
    ok += 1
    # 4) đầu vào sai bị chặn
    for bad, card in [({"op": "add", "who": "An"}, CONS), ({"op": "set", "size": [0, 1, 1]}, CONS),
                      ({"op": "set", "off": [99, 0, 0, 0]}, CONS), ({"op": "set"}, CONS),
                      ({"op": "add", "who": "Binh"}, MINO), ({"op": "set", "label": "Xe<script>", "off": [0.1, 0, 0, 0]}, CONS)]:
        try:
            clean_edit(bad, card)
        except ValueError:
            continue
        raise AssertionError(f"Không chặn: {bad}")
    ok += 1
    print(f"==> {ok}/4 test PASS")


if __name__ == "__main__":
    main()
