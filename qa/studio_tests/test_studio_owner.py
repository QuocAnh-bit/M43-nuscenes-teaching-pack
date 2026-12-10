#!/usr/bin/env python
"""Test cách ly dữ liệu theo giảng viên (mỗi tài khoản CVAT = một lớp) của M43 Studio.

Chạy (từ thư mục gốc repo):  python qa/studio_tests/test_studio_owner.py

Dùng thư mục trạng thái tạm (M43_STATE_DIR) và đối tượng CVAT giả, không cần CVAT thật, không đụng `data_pack/studio_state`.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))
os.environ["M43_STATE_DIR"] = tempfile.mkdtemp(prefix="m43_owner_state_")

from tools import m43_studio as ms  # noqa: E402

RESULTS: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(ok)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


def fake(user: str, org: str = "lop3d", url: str = "https://app.cvat.ai"):
    return SimpleNamespace(public_url=url, username=user, org=org, list_jobs=lambda tid: [])


def rec(i: int, owner: str | None, org: str = "lop3d", base: str = "https://app.cvat.ai") -> dict:
    r = {"id": f"a{i}", "base": base, "org": org, "pack_id": "p", "scene_id": "scene_01", "username": f"hv{i}",
         "user_id": i, "task_id": 100 + i, "state": "assigned", "last_grade": None}
    if owner is not None:
        r["owner"] = owner
    return r


def main() -> int:
    S = ms.STATE
    S.save_assignments([rec(1, "gv_a"), rec(2, "gv_a"), rec(3, "gv_b"), rec(4, None), rec(5, None, org="khac")])
    S.add_history({"id": "r_a", "owner": "gv_a", "org": "lop3d", "at": "x"})
    S.add_history({"id": "r_b", "owner": "gv_b", "org": "lop3d", "at": "y"})
    S.add_history({"id": "r_old", "org": "lop3d", "at": "z"})
    S.add_history({"id": "r_old_khac", "org": "khac", "at": "z"})

    a, b = fake("GV_A"), fake("gv_b")
    check("1 giảng viên A chỉ thấy bài của A (không phân biệt hoa thường)", sorted(x["id"] for x in ms._assignments_for(a)) == ["a1", "a2"])
    check("2 giảng viên B chỉ thấy bài của B", [x["id"] for x in ms._assignments_for(b)] == ["a3"])
    check("3 tài khoản lạ không thấy gì", ms._assignments_for(fake("gv_c")) == [])
    check("4 bài chưa có owner không hiện cho ai", all(x["id"] not in ("a4", "a5") for u in (a, b) for x in ms._assignments_for(u)))
    check("5 lịch sử chấm cũng tách theo owner", [h["id"] for h in ms._history_for(a)] == ["r_a"] and [h["id"] for h in ms._history_for(b)] == ["r_b"])
    check("6 cùng tên nhưng khác tổ chức không lẫn", ms._assignments_for(fake("gv_a", org="khac")) == [])

    n = ms._claim_legacy(fake("gv_c"))
    claimed = {x["id"] for x in ms._assignments_for(fake("gv_c"))}
    check("7 dữ liệu cũ (chưa owner) gán cho tài khoản đầu tiên kết nối đúng CVAT + tổ chức", n == 1 and claimed == {"a4"}, f"n={n}")
    check("8 bài cũ của tổ chức khác không bị cướp", all(x["id"] != "a5" for x in ms._assignments_for(fake("gv_c"))))
    check("9 lịch sử cũ cùng tổ chức được gán, khác tổ chức thì không",
          [h["id"] for h in ms._history_for(fake("gv_c"))] == ["r_old"])
    check("10 tài khoản kết nối sau không lấy lại bài đã có chủ", ms._claim_legacy(fake("gv_d")) == 0 and ms._assignments_for(fake("gv_d")) == [])

    # adopt: task do giảng viên khác tạo không được nhận về lớp này
    S.save_assignments([])
    tasks = [
        {"id": 1, "name": "M43-p-scene_01-hv1", "assignee_id": 7, "assignee": "hv1", "owner": "gv_a", "url": "u1"},
        {"id": 2, "name": "M43-p-scene_01-hv2", "assignee_id": 8, "assignee": "hv2", "owner": "gv_b", "url": "u2"},
    ]
    got = ms._adopt_from_cvat(fake("gv_a"), tasks)
    mine = ms._assignments_for(fake("gv_a"))
    check("11 khôi phục từ CVAT chỉ nhận task do chính giảng viên tạo", got == 1 and [x["task_id"] for x in mine] == [1], f"got={got}")
    check("12 task của giảng viên khác không hiện cho B qua khôi phục của A", ms._assignments_for(fake("gv_b")) == [])

    n_ok = sum(1 for _, ok in RESULTS if ok)
    print(f"\n==> {n_ok}/{len(RESULTS)} test PASS")
    return 0 if n_ok == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
