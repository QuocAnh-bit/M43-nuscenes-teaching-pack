"""Phần duyệt đáp án đồng thuận (mục 6.3, 6.4, 6.5 của tài liệu bàn giao):
chỉ sửa một khung, dời/xoay vật ít người vẽ trước khi thêm, duyệt hàng loạt, hồ sơ tự duyệt khi phê duyệt,
trả lại đúng chỗ sai và khi gộp lại chỉ duyệt vật đã đổi."""
import json
import math
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.studio_cards import (CardDecisions, CardEdits, apply_edits, carry_over, clean_audit, clean_edit,  # noqa: E402
                                kept_decisions, match_tracks, return_fixes)
from tools.studio_review import ReviewStore  # noqa: E402


def ann(tid, x, y, yaw=0.0):
    return {"id": 0, "type": "cuboid_3d", "attributes": {"track_id": tid, "outside": False}, "group": 0,
            "label_id": 0, "position": [x, y, 1.0], "rotation": [0.0, 0.0, yaw], "scale": [4.0, 2.0, 1.5]}


def scene():
    return {"categories": {"label": {"labels": [{"name": "car", "parent": "", "attributes": []}]}},
            "items": [{"id": "f0", "annotations": [ann(1, 10, 0)]},
                      {"id": "f1", "annotations": [ann(1, 11, 0)]},
                      {"id": "f2", "annotations": [ann(1, 12, 0)]}]}


CONS = {"key": "t1", "kind": "consensus", "track": 1, "frame": "f1"}
MINO = {"key": "g0_7", "kind": "minority", "frame": "f1",
        "_src": {"An": {"f1": ["pedestrian", 7, 3, 3, 0.9, 0.7, 0.6, 1.7, 0, 0, math.pi / 2]}}}


def person(who, **kw):
    base = {"who": who, "selected": True, "label": "car", "du": 0, "dv": 0, "dz": 0, "dyaw": 0, "L": 4, "W": 2, "H": 1.5}
    return {**base, **kw}


def ov(*frames):
    """Bản gộp: mỗi phần tử là {mã khung: [(track, x, y), ...]}."""
    out = {"frames": {}}
    for fid, rows in frames:
        out["frames"][fid] = {"ref": [["car", t, x, y, 0.0, 4.0, 2.0, 1.5, 0, 0, 0.0] for t, x, y in rows]}
    return out


def main():
    ok = 0
    # 1) "Chỉ sửa khung này": chỉ đổi hộp ở khung đang xem, khung khác giữ nguyên; xoá cũng chỉ ở khung đó
    d = scene()
    e = clean_edit({"op": "set", "off": [0.5, 0, 0, 0], "frame": "f1"}, CONS)
    assert e["frame"] == "f1"
    apply_edits(d, {"t1": e}, {"t1": CONS})
    xs = [it["annotations"][0]["position"][0] for it in d["items"]]
    assert xs == [10, 11.5, 12], xs
    d = scene()
    apply_edits(d, {"t1": clean_edit({"op": "delete", "frame": "f1"}, CONS)}, {"t1": CONS})
    assert [len(it["annotations"]) for it in d["items"]] == [1, 0, 1]
    for bad, card in [({"op": "set", "off": [0.1, 0, 0, 0], "frame": "f2"}, CONS),   # khung khác khung của thẻ
                      ({"op": "add", "who": "An", "frame": "f1"}, MINO)]:           # vật ít người vẽ không có phạm vi khung
        try:
            clean_edit(bad, card)
        except ValueError:
            continue
        raise AssertionError(f"Không chặn: {bad}")
    ok += 1

    # 2) Thêm vật ít người vẽ có dời/xoay: độ dời tính theo hướng hộp của người được chọn
    d = scene()
    e = clean_edit({"op": "add", "who": "An", "off": [1.0, 0, 0.1, 0.2], "size": [1.0, 0.7, 1.8]}, MINO)
    apply_edits(d, {"g0_7": e}, {"g0_7": MINO})
    a = d["items"][1]["annotations"][-1]
    assert abs(a["position"][0] - 3) < 1e-6 and abs(a["position"][1] - 4) < 1e-6, a["position"]  # yaw 90°: dọc = +y
    assert abs(a["position"][2] - 1.0) < 1e-6 and abs(a["rotation"][2] - (math.pi / 2 + 0.2)) < 1e-6
    assert a["scale"] == [1.0, 0.7, 1.8]
    assert "off" not in clean_edit({"op": "add", "who": "An"}, MINO)   # thêm như cũ vẫn được
    ok += 1

    # 3) Duyệt hàng loạt: ghi nhiều quyết định / chỗ sửa một lần, mỗi thẻ vẫn hoàn tác riêng
    with tempfile.TemporaryDirectory() as tmp:
        rid = "a" * 32
        dec = CardDecisions(Path(tmp))
        data = dec.set_many(rid, ["t1", "t2", "t3"], "ok")
        assert set(data) == {"t1", "t2", "t3"} and all(v["status"] == "ok" for v in data.values())
        try:
            dec.set_many(rid, ["t1"], "fix")   # trả lại phải có ghi chú
            raise AssertionError("Không chặn trả lại không ghi chú")
        except ValueError:
            pass
        try:
            dec.set_many(rid, ["T<1>"], "ok")
            raise AssertionError("Không chặn mã thẻ lạ")
        except ValueError:
            pass
        eds = CardEdits(Path(tmp))
        eds.set(rid, "t1", {"op": "delete"})
        eds.set_many(rid, {"t1": {"op": "set", "off": [1, 0, 0, 0]}, "t2": {"op": "set", "off": [2, 0, 0, 0]}})
        assert eds.undo(rid, "t1")["edits"]["t1"] == {"op": "delete"}   # về đúng chỗ sửa trước của t1
        assert "t2" in eds.get(rid)["edits"]
        assert not dec.started("b" * 32)
        dec.seed("b" * 32, {"t9": {"status": "ok", "kept": True}})
        dec.seed("b" * 32, {"t8": {"status": "ok"}})   # đã có quyết định: không ghi đè
        assert set(dec.get("b" * 32)) == {"t9"}
    ok += 1

    # 4) Trả lại đúng chỗ sai: chỉ vật "cần sửa" chưa được giảng viên tự sửa, kèm lỗi của từng người
    cards = [
        {"key": "t1", "kind": "consensus", "label": "car", "track": 1, "frame": "f1", "frames_n": 3,
         "cons": {"L": 4, "W": 2, "H": 1.5},
         "drawn": [person("An"), person("Binh", L=4.6, dz=0.4), person("Chi", dyaw=math.pi), {"who": "Dung", "missing": True}]},
        {"key": "t2", "kind": "consensus", "label": "car", "track": 2, "frame": "f0", "cons": {"L": 4, "W": 2, "H": 1.5},
         "drawn": [person("An")]},
        {"key": "g0_1", "kind": "minority", "label": "pedestrian", "track": 5, "frame": "f2", "cons": None,
         "drawn": [person("An", label="pedestrian"), {"who": "Binh", "missing": True}]},
    ]
    decisions = {"t1": {"status": "fix", "note": "Xe tải bị cắt đuôi"}, "t2": {"status": "fix", "note": "x"},
                 "g0_1": {"status": "fix", "note": "Có người đi bộ thật"}}
    fixes = return_fixes(cards, decisions, {"t2": {"op": "delete"}})
    assert [f["key"] for f in fixes] == ["t1", "g0_1"]   # t2 đã được giảng viên tự sửa
    who = {p["who"]: p["issues"] for p in fixes[0]["people"]}
    assert "An" not in who and who["Dung"] == ["Không vẽ"] and who["Chi"] == ["Ngược đầu xe"]
    assert who["Binh"] == ["Dài hơn 0.60 m", "Đáy cao hơn 40 cm"], who["Binh"]
    assert fixes[0]["name"] == "Ô tô #1" and fixes[0]["note"] == "Xe tải bị cắt đuôi"
    assert {p["who"] for p in fixes[1]["people"]} == {"An", "Binh"}
    ok += 1

    # 5) Hồ sơ tự duyệt: chỉ nhận ngưỡng hợp lệ và mã thẻ có thật; số duyệt tay đếm ở máy chủ
    audit = clean_audit({"auto": {"on": True, "pos": 0.3, "size": 10, "yaw": 10, "sample": 5, "evil": "<x>"},
                         "auto_keys": ["t2", "zzz", 5], "sample_keys": ["t1"], "broken": False},
                        cards, {"t1": {"status": "fix"}, "t2": {"status": "ok", "kept": True}}, {})
    assert audit["auto"] == {"on": True, "pos": 0.3, "size": 10.0, "yaw": 10.0, "sample": 5.0}
    assert audit["auto_keys"] == ["t2"] and audit["auto_n"] == 1 and audit["samples_checked"] == 1
    assert (audit["cards"], audit["ok"], audit["fix"], audit["kept"], audit["edits"]) == (3, 1, 1, 1, 0)
    assert clean_audit("rác", cards, {}, {})["cards"] == 3
    # nghiệm thu AQL 2,5: chỉ giữ số nguyên hợp lệ và chữ mã A..R
    q = clean_audit({"auto": {"on": True, "aql": True}, "aql": {"lot": 35, "n": 8, "ac": 0, "defects": 1, "letter": "D",
                                                                 "evil": "<x>"}}, cards, {}, {})
    assert q["auto"] == {"on": True, "aql": True} and q["aql"] == {"lot": 35, "n": 8, "ac": 0, "defects": 1, "letter": "D",
                                                                    "level": 2.5}, q
    assert "aql" not in clean_audit({"aql": {"lot": "x", "letter": "<b>"}}, cards, {}, {})
    ok += 1

    # 6) Gộp lại sau khi trả lại: ghép vật dù mã theo dõi đổi; không đổi + "Đạt" thì giữ, đã đổi thì phải xem lại
    old = ov(("f0", [(1, 10, 0), (2, 0, 5), (3, -8, 2)]), ("f1", [(1, 11, 0), (2, 0, 5)]))
    new = ov(("f0", [(7, 10, 0), (8, 0, 5.3), (9, 20, 20)]), ("f1", [(7, 11, 0), (8, 0, 5.3)]))
    tracks = match_tracks(old, new)
    assert tracks == {7: (1, True), 8: (2, False)}, tracks   # vật 3 biến mất, vật 9 mới
    old_cards = [{"key": f"t{t}", "kind": "consensus", "track": t, "frame": "f0", "label": "car"} for t in (1, 2, 3)]
    old_cards.append({"key": "g0_4", "kind": "minority", "frame": "f1", "label": "pedestrian", "at": [5, 5, 0],
                      "votes": [1, 3], "frames_n": 1})
    new_cards = [{"key": f"t{t}", "kind": "consensus", "track": t, "frame": "f0", "label": "car"} for t in (7, 8, 9)]
    new_cards.append({"key": "g1_2", "kind": "minority", "frame": "f1", "label": "pedestrian", "at": [5.1, 5, 0],
                      "votes": [1, 3], "frames_n": 1})
    old_dec = {"t1": {"status": "ok"}, "t2": {"status": "ok"}, "t3": {"status": "fix", "note": "x"},
               "g0_4": {"status": "ok"}}
    carry = carry_over(old_cards, new_cards, tracks, old_dec)
    assert carry["t7"] == {"from": "t1", "same": True, "status": "ok", "note": ""}
    assert carry["t8"]["same"] is False and "t9" not in carry
    assert carry["g1_2"]["from"] == "g0_4" and carry["g1_2"]["same"]
    kept = kept_decisions(carry)
    assert set(kept) == {"t7", "g1_2"} and all(v["kept"] and v["status"] == "ok" for v in kept.values())
    # vật lần trước cần sửa: không bao giờ tự giữ, kể cả khi không đổi
    carry2 = carry_over(old_cards, new_cards, {7: (3, True)}, old_dec)
    assert carry2["t7"]["status"] == "fix" and "t7" not in kept_decisions(carry2)
    ok += 1

    # 7) Hồ sơ duyệt lưu kèm quyết định: hồ sơ tự duyệt khi phê duyệt, danh sách vật cần sửa khi trả lại
    with tempfile.TemporaryDirectory() as tmp:
        root, state = Path(tmp) / "pack", Path(tmp) / "state"
        (root / "student" / "s1" / "annotations").mkdir(parents=True)
        (root / "SOURCE.txt").write_text("own", encoding="utf-8")
        data = scene()
        for i, it in enumerate(data["items"]):
            it["id"] = f"frame_{i:06d}"
        (root / "student" / "s1" / "annotations" / "default.json").write_text(
            json.dumps({**data, "items": [{"id": it["id"], "annotations": []} for it in data["items"]]}), encoding="utf-8")
        with zipfile.ZipFile(root / "student" / "s1_student.zip", "w") as z:
            for it in data["items"]:
                z.writestr(f"pointcloud/{it['id']}.pcd", b"x")
        src = Path(tmp) / "c.json"
        src.write_text(json.dumps(data), encoding="utf-8")
        cz = Path(tmp) / "c.zip"
        with zipfile.ZipFile(cz, "w") as z:
            z.writestr("annotations/default.json", json.dumps(data))
        store = ReviewStore(state)
        res = {"ok": True, "frames": [it["id"] for it in data["items"]], "consensus": {"boxes": 3}}
        r1 = store.register("mine", "s1", "upload", False, res, src, cz, root)
        out = store.decide(r1["id"], "return", "Sửa 1 vật", root, extra={"fixes": fixes, "rác": 1})
        assert out["fixes"] == fixes and "rác" not in out
        r2 = store.register("mine", "s1", "upload", False, res, src, cz, root)
        out = store.decide(r2["id"], "approve", "", root, extra={"audit": audit})
        assert out["status"] == "approved" and out["audit"]["auto_n"] == 1
        assert store.get(r2["id"])["audit"] == audit   # lưu bền, đọc lại được
    ok += 1
    print(f"==> {ok}/7 test PASS")


if __name__ == "__main__":
    main()
