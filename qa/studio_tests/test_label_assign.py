#!/usr/bin/env python
"""Giao nhiệm vụ gán nhãn (đáp án đồng thuận) cho nhiều người một lượt, dùng CVAT giả (không cần CVAT thật).

Chạy: python qa/studio_tests/test_label_assign.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))
os.environ["M43_STATE_DIR"] = tempfile.mkdtemp(prefix="m43_label_state_")

from tools import m43_studio as ms  # noqa: E402


class FakeCVAT:
    def __init__(self, org="lop3d", existing=(), fail_upload_for=()):
        self.org = org
        self.tasks = [{"id": 900 + i, "name": n} for i, n in enumerate(existing)]
        self.fail_upload_for = set(fail_upload_for)
        self.assigned: list[tuple[int, int]] = []
        self.created: list[str] = []

    def list_members(self):
        return [{"user_id": 1, "username": "gv_an", "role": "owner"},
                {"user_id": 2, "username": "hv_binh", "role": "worker"},
                {"user_id": 3, "username": "hv_chi", "role": "worker"}]

    def find_tasks_by_name(self, name):
        return [t for t in self.tasks if t["name"] == name]

    def create_task(self, name, labels, assignee=None):
        tid = 1000 + len(self.tasks)
        self.tasks.append({"id": tid, "name": name})
        self.created.append(name)
        return {"id": tid}

    def upload_student_zip(self, tid, path):
        if any(f"-{u}" in t["name"] for t in self.tasks if t["id"] == tid for u in self.fail_upload_for):
            raise RuntimeError("upload hỏng")
        return {"url": f"http://cvat/tasks/{tid}"}

    def assign_task(self, tid, uid):
        self.assigned.append((tid, uid))


def main() -> int:
    ok = 0
    with tempfile.TemporaryDirectory() as tmp:
        zp = Path(tmp) / "vf_s01_student.zip"
        zp.write_bytes(b"zip")
        call = lambda c, body: ms._cvat_assign_label(c, body, [], "DataVF", "vf_s01", zp)  # noqa: E731

        # 1) giao nhiều người một lượt: mỗi người một task riêng, đúng tên, được gán đúng người
        c = FakeCVAT()
        r = call(c, {"user_ids": [2, 3]})
        assert r["ok"] and r["assigned"] == 2 and r["skipped"] == 0 and r["errors"] == 0, r
        assert c.created == ["M43-QA-DataVF-vf_s01-hv_binh", "M43-QA-DataVF-vf_s01-hv_chi"]
        assert sorted(u for _, u in c.assigned) == [2, 3]
        ok += 1

        # 2) người đã có task của cảnh này thì bỏ qua (không lỗi, không tạo trùng), người khác vẫn được giao
        c = FakeCVAT(existing=["M43-QA-DataVF-vf_s01-hv_binh"])
        r = call(c, {"user_ids": [2, 3, 3]})
        assert r["assigned"] == 1 and r["skipped"] == 1 and len(r["results"]) == 2, r
        assert c.created == ["M43-QA-DataVF-vf_s01-hv_chi"]
        assert r["results"][0] == {"user_id": 2, "username": "hv_binh", "status": "skipped", "task_id": 900}
        ok += 1

        # 3) một người lỗi không làm dừng người còn lại; người ngoài tổ chức báo lỗi riêng
        c = FakeCVAT(fail_upload_for=["hv_binh"])
        r = call(c, {"user_ids": [2, 99, 3]})
        st = {x["user_id"]: x["status"] for x in r["results"]}
        assert st == {2: "error", 99: "error", 3: "assigned"} and r["ok"] and r["errors"] == 2, r
        ok += 1

        # 4) cách gọi cũ một người (user_id) vẫn chạy, trả task_id như trước
        c = FakeCVAT()
        r = call(c, {"user_id": 3})
        assert r["ok"] and r["task_id"] == 1000 and r["url"] == "http://cvat/tasks/1000", r
        ok += 1

        # 5) đầu vào sai bị chặn: rỗng, không phải số, quá nhiều người, tài khoản cá nhân (không tổ chức)
        for body, cli in [({"user_ids": []}, FakeCVAT()), ({"user_ids": ["2"]}, FakeCVAT()),
                          ({"user_ids": list(range(1, 60))}, FakeCVAT()), ({"user_ids": [2]}, FakeCVAT(org=""))]:
            try:
                call(cli, body)
            except ValueError:
                continue
            raise AssertionError(f"Không chặn: {body}")
        ok += 1
    print(f"==> {ok}/5 test PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
