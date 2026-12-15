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
    def __init__(self, org="lop3d", existing=(), fail_upload_for=(), empty=(), pending_for=()):
        self.org = org
        self.tasks = [{"id": 900 + i, "name": n, "size": 0 if n in empty else 60} for i, n in enumerate(existing)]
        self.fail_upload_for = set(fail_upload_for)
        self.pending_for = set(pending_for)
        self.deleted: list[int] = []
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
        self.tasks.append({"id": tid, "name": name, "size": 0})
        self.created.append(name)
        return {"id": tid}

    def _who(self, tid):
        return next(t["name"] for t in self.tasks if t["id"] == tid).rsplit("-", 1)[1]

    def upload_student_zip(self, tid, path):
        if self._who(tid) in self.fail_upload_for:
            raise RuntimeError("upload hỏng")
        pending = self._who(tid) in self.pending_for
        if not pending:
            next(t for t in self.tasks if t["id"] == tid)["size"] = 60
        return {"url": f"http://cvat/tasks/{tid}", "pending": pending}

    def find_tasks_by_prefix(self, prefix):
        return [{**t, "url": f"http://cvat/tasks/{t['id']}"} for t in self.tasks if t["name"].startswith(prefix)]

    def delete_task(self, tid):
        self.deleted.append(tid)
        self.tasks = [t for t in self.tasks if t["id"] != tid]
        return True

    def assign_task(self, tid, uid):
        self.assigned.append((tid, uid))


def test_upload_wait() -> int:
    """upload_student_zip: CVAT báo thất bại phải ném lỗi (trước đây bị nuốt và vẫn báo thành công)."""
    import cvat_client as cc

    def client(rq_status, size_after):
        c = cc.CVATClient.__new__(cc.CVATClient)
        c.public_url = "http://cvat"
        n = {"get": 0}

        def req(method, path, body=None, content_type=None):
            if path.endswith("/data"):
                return 202, {"rq_id": "r1"}
            if path.startswith("/api/requests/"):
                return 200, {"status": rq_status, "message": "zip hỏng"}
            n["get"] += 1
            return 200, {"size": size_after if n["get"] >= 2 else 0}
        c._req = req
        return c

    zp = Path(tempfile.mkdtemp()) / "a.zip"
    zp.write_bytes(b"x")
    sleep, cc.time.sleep = cc.time.sleep, (lambda s: None)
    try:
        for st, size in (("failed", 0), ("finished", 0)):
            try:
                client(st, size).upload_student_zip(5, zp, wait_sec=5)
            except cc.CVATUploadError:
                continue
            raise AssertionError(f"Không báo lỗi khi CVAT trả {st}, size={size}")
        assert client("started", 60).upload_student_zip(5, zp, wait_sec=5)["pending"] is False
        assert client("started", 0).upload_student_zip(5, zp, wait_sec=0)["pending"] is True
    finally:
        cc.time.sleep = sleep
    return 1


def test_prefix_paging() -> int:
    """find_tasks_by_prefix đọc hết các trang và chỉ giữ task đúng tiền tố (search của CVAT là tìm chuỗi con)."""
    import cvat_client as cc
    c = cc.CVATClient.__new__(cc.CVATClient)
    c.public_url = "http://cvat"
    pages = {
        "p1": {"results": [{"id": 1, "name": "M43-QA-P-s1-hv_a", "size": 60}, {"id": 2, "name": "X-M43-QA-P-s1-hv_b"}],
               "next": "http://cvat:8080/api/tasks?page=2&search=M43-QA-P-s1-&page_size=100"},
        "p2": {"results": [{"id": 3, "name": "M43-QA-P-s1-hv_c", "size": 0}], "next": None},
    }
    seen = []

    def req(method, path, body=None, content_type=None):
        seen.append(path)
        return 200, pages["p2" if "page=2" in path else "p1"]
    c._req = req
    got = c.find_tasks_by_prefix("M43-QA-P-s1-")
    assert [(t["id"], t["size"]) for t in got] == [(1, 60), (3, 0)] and len(seen) == 2, (got, seen)
    assert seen[1].startswith("/api/tasks?page=2"), seen
    return 1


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

        # 3b) tải lỗi thì xoá task vừa tạo: lần giao lại tạo task mới, không bị "bỏ qua" vì task rỗng trùng tên
        c = FakeCVAT(fail_upload_for=["hv_binh"])
        r = call(c, {"user_ids": [2]})
        assert r["results"][0]["status"] == "error" and c.deleted == [1000] and "Đã xoá task #1000" in r["error"], r
        c.fail_upload_for.clear()
        r = call(c, {"user_ids": [2]})
        assert r["results"][0]["status"] == "assigned", r
        ok += 1

        # 3c) task trùng tên nhưng rỗng (lần trước hỏng): báo lỗi rõ ràng, không bỏ qua, không tạo trùng
        name = "M43-QA-DataVF-vf_s01-hv_binh"
        c = FakeCVAT(existing=[name], empty=[name])
        r = call(c, {"user_ids": [2]})
        assert r["results"][0]["status"] == "error" and "chưa có dữ liệu" in r["error"] and not c.created, r
        ok += 1

        # 3d) CVAT còn đang xử lý (gói lớn) thì vẫn tính là đã giao, có cờ pending để báo lại
        c = FakeCVAT(pending_for=["hv_chi"])
        r = call(c, {"user_ids": [2, 3]})
        assert [x.get("pending") for x in r["results"]] == [False, True] and r["assigned"] == 2 and not c.deleted, r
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
        ok += test_upload_wait()

        # 6) đọc trước ai đã có task của cảnh: đúng cảnh, đúng người, biết task nào rỗng; tài khoản cá nhân thì rỗng
        c = FakeCVAT(existing=["M43-QA-DataVF-vf_s01-hv_binh", "M43-QA-DataVF-vf_s01-hv_chi", "M43-QA-DataVF-vf_s02-hv_dung",
                               "M43-DataVF-vf_s01-hv_dung"], empty=["M43-QA-DataVF-vf_s01-hv_chi"])
        r = ms._cvat_label_tasks(c, "DataVF", "vf_s01")
        assert [(t["username"], t["size"] > 0) for t in r["tasks"]] == [("hv_binh", True), ("hv_chi", False)], r
        assert ms._cvat_label_tasks(FakeCVAT(org="", existing=["M43-QA-DataVF-vf_s01-hv_binh"]), "DataVF", "vf_s01")["tasks"] == []
        ok += 1
        ok += test_prefix_paging()
    print(f"==> {ok}/11 test PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
