#!/usr/bin/env python3
"""Lightweight zero-dependency CVAT REST API v2 client for M43 Studio.

Supports CVAT Local 2.x (default http://localhost:8080):
  - Login with username/password (Token / Session auth)
  - List existing tasks
  - 1-click Create Student Task (auto 6 labels + upload *_student.zip)
  - 1-click Create Teacher Task (auto 6 labels + upload *_student.zip + upload *_teacher.zip Datumaro 3D 1.0)
  - 1-click Export Student Task (Datumaro 3D 1.0) directly for `converter/grade_student.py`
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


def _multipart_body(fields: dict[str, str], files: list[tuple[str, str, bytes, str]]) -> tuple[bytes, str]:
    boundary = "----M43StudioBoundary987654321"
    chunks: list[bytes] = []
    for k, v in fields.items():
        chunks.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8")
        )
    for field_name, filename, data, ctype in files:
        chunks.append(
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"{field_name}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n".encode("utf-8")
        )
        chunks.append(data)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


class CVATUploadError(RuntimeError):
    """CVAT báo chắc chắn là tải dữ liệu lên task thất bại (khác với còn đang xử lý)."""


class CVATClient:
    def __init__(
        self,
        base_url: str,
        username: str = "",
        password: str = "",
        api_token: str = "",
        timeout: int = 120,
        org: str = "",
    ) -> None:
        raw_url = base_url.rstrip("/")
        self.public_url = raw_url
        # If running inside Docker and user typed localhost/127.0.0.1, route to host.docker.internal
        parsed = urllib.parse.urlparse(raw_url)
        host = (parsed.hostname or "").lower()
        is_local = host in ("localhost", "127.0.0.1", "host.docker.internal")
        if is_local and Path("/.dockerenv").exists() and host in ("localhost", "127.0.0.1"):
            netloc = parsed.netloc.replace(host, "host.docker.internal", 1)
            self.base_url = urllib.parse.urlunparse(parsed._replace(netloc=netloc)).rstrip("/")
        else:
            self.base_url = raw_url

        self.username = username
        self.password = password
        self.timeout = timeout
        # Organization (slug). Có org thì mọi request (task/job/export...) chạy trong tổ chức đó.
        self.org = (org or "").strip()
        # Bypass system proxy only for localhost/Docker host; keep normal network for https://app.cvat.ai
        if is_local:
            self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        else:
            self._opener = urllib.request.build_opener()
        tok = (api_token or "").strip().strip('"\'').strip()
        for pre in ("Bearer ", "Token ", "bearer ", "token "):   # lỡ dán cả tiền tố
            if tok.startswith(pre):
                tok = tok[len(pre):].strip()
        self.token: str | None = tok or None
        # Khóa đăng nhập kiểu cũ dùng "Token <key>"; API token tạo trong Settings của CVAT Online dùng "Bearer <token>".
        self.auth_scheme = "Token"

    def _req(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        content_type: str | None = None,
        accept_binary: bool = False,
    ) -> tuple[int, Any]:
        url = f"{self.base_url}{path}" if path.startswith("/") else path
        headers: dict[str, str] = {}
        if self.token:
            headers["Authorization"] = f"{self.auth_scheme} {self.token}"
        if self.org:
            headers["X-Organization"] = self.org
        if content_type:
            headers["Content-Type"] = content_type
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                raw = resp.read()
                if accept_binary:
                    return resp.status, raw
                if not raw:
                    return resp.status, {}
                try:
                    return resp.status, json.loads(raw.decode("utf-8"))
                except json.JSONDecodeError:
                    return resp.status, raw.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            hint = ""
            if exc.code == 400 and path == "/api/auth/login":
                hint = (" → CVAT không nhận username/mật khẩu. Tài khoản đăng nhập bằng Google/GitHub không có mật khẩu CVAT:"
                        " hãy dùng API token (Settings → Security) và để trống ô mật khẩu.")
            raise RuntimeError(f"CVAT HTTP {exc.code} on {method} {self.public_url}{path}: {err_body[:400]}{hint}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Không kết nối được tới CVAT tại {self.public_url} ({exc.reason}). "
                f"Hãy kiểm tra CVAT Local (docker compose up -d) hoặc mạng tới app.cvat.ai."
            ) from exc

    def login(self) -> dict[str, Any]:
        if self.token:
            # Verify token works with a quick /api/users/self call
            try:
                _, me = self._req("GET", "/api/users/self")
            except RuntimeError as exc:
                if "HTTP 401" not in str(exc):
                    raise
                self.auth_scheme = "Bearer"   # thử lại với API token kiểu Bearer
                try:
                    _, me = self._req("GET", "/api/users/self")
                except RuntimeError as exc2:
                    detail = str(exc2)
                    if "HTTP 401" in detail:
                        raise RuntimeError(
                            f"Token bị {self.public_url} từ chối (401: token không hợp lệ). Thường do: dán thiếu ký tự hoặc"
                            " dính dấu cách/ngoặc; token đã bị thu hồi hoặc hết hạn; token tạo ở máy chủ CVAT khác với địa chỉ"
                            " đang nhập. Tạo token mới ở Settings → Security, bấm nút copy rồi dán lại.") from exc2
                    raise RuntimeError(f"Token được nhận nhưng CVAT báo lỗi khác: {detail}") from exc2
            if isinstance(me, dict) and me.get("username"):
                self.username = me["username"]
            return {"key": self.token, "user": self.username}
        payload = json.dumps({"username": self.username, "password": self.password}).encode("utf-8")
        _, data = self._req("POST", "/api/auth/login", body=payload, content_type="application/json")
        key = data.get("key") if isinstance(data, dict) else None
        if not key:
            raise RuntimeError(f"Dang nhap CVAT that bai: {data}")
        self.token = key
        return {"ok": True, "base_url": self.public_url, "username": self.username}

    def list_tasks(self, page_size: int = 30) -> list[dict[str, Any]]:
        _, data = self._req("GET", f"/api/tasks?page_size={page_size}&ordering=-id")
        results = data.get("results", []) if isinstance(data, dict) else []
        return [
            {
                "id": t["id"],
                "name": t["name"],
                "status": t.get("status", ""),
                "size": t.get("size", 0),
                "dimension": t.get("dimension", ""),
                "assignee_id": (t.get("assignee") or {}).get("id") if isinstance(t.get("assignee"), dict) else None,
                "assignee": (t.get("assignee") or {}).get("username") if isinstance(t.get("assignee"), dict) else None,
                "owner": (t.get("owner") or {}).get("username") if isinstance(t.get("owner"), dict) else None,
                "url": f"{self.public_url}/tasks/{t['id']}",
            }
            for t in results
        ]

    def find_tasks_by_name(self, name: str) -> list[dict[str, Any]]:
        """Task có tên đúng bằng `name` (lọc phía CVAT theo tên, so khớp chính xác ở đây)."""
        q = urllib.parse.urlencode({"name": name, "page_size": 50})
        _, data = self._req("GET", f"/api/tasks?{q}")
        results = data.get("results", []) if isinstance(data, dict) else []
        return [{"id": t["id"], "name": t["name"], "size": int(t.get("size") or 0)}
                for t in results if t.get("name") == name]

    def find_tasks_by_prefix(self, prefix: str, max_pages: int = 20) -> list[dict[str, Any]]:
        """Mọi task có tên bắt đầu bằng `prefix` (CVAT `search` tìm chuỗi con trong tên/chủ/người được giao;
        lọc lại đúng tiền tố ở đây). Đọc theo trang, tối đa `max_pages` trang 100 task."""
        out: list[dict[str, Any]] = []
        q = urllib.parse.urlencode({"search": prefix, "page_size": 100})
        path: str | None = f"/api/tasks?{q}"
        for _ in range(max_pages):
            if not path:
                break
            _, data = self._req("GET", path)
            if not isinstance(data, dict):
                break
            for t in data.get("results", []):
                if str(t.get("name", "")).startswith(prefix):
                    out.append({"id": t["id"], "name": t["name"], "size": int(t.get("size") or 0),
                                "url": f"{self.public_url}/tasks/{t['id']}"})
            nxt = data.get("next")
            path = (urllib.parse.urlsplit(nxt).path + "?" + urllib.parse.urlsplit(nxt).query) if nxt else None
        return out

    def create_task(self, name: str, labels: list[dict[str, Any]], assignee: int | None = None) -> dict[str, Any]:
        # Strip numeric `id` field when creating a fresh task so CVAT assigns clean IDs
        clean_labels = [
            {
                "name": l["name"],
                "color": l.get("color", "#38bdf8"),
                "type": l.get("type", "cuboid"),
                "attributes": l.get("attributes", []),
            }
            for l in labels
        ]
        body: dict[str, Any] = {"name": name, "labels": clean_labels}
        if assignee is not None:
            body["assignee_id"] = int(assignee)
        payload = json.dumps(body).encode("utf-8")
        _, data = self._req("POST", "/api/tasks", body=payload, content_type="application/json")
        return data

    # ---- Organization / giao bài / trạng thái ----
    def list_members(self, page_size: int = 100) -> list[dict[str, Any]]:
        """Thành viên của organization hiện tại: [{user_id, username, name, role, is_active}]."""
        if not self.org:
            return []
        _, data = self._req("GET", f"/api/memberships?page_size={page_size}")
        out: list[dict[str, Any]] = []
        for m in (data.get("results", []) if isinstance(data, dict) else []):
            u = m.get("user") or {}
            if not u.get("id"):
                continue  # lời mời chưa được chấp nhận
            full = f"{u.get('first_name', '')} {u.get('last_name', '')}".strip()
            out.append({
                "user_id": int(u["id"]),
                "username": u.get("username", ""),
                "name": full,
                "role": m.get("role", ""),
                "is_active": bool(m.get("is_active", True)),
            })
        return out

    def find_user(self, username: str) -> dict[str, Any] | None:
        """Tìm user theo username (dùng khi danh sách thành viên không đọc được)."""
        q = urllib.parse.quote(username)
        _, data = self._req("GET", f"/api/users?search={q}&page_size=20")
        for u in (data.get("results", []) if isinstance(data, dict) else []):
            if u.get("username", "").lower() == username.lower():
                return {"user_id": int(u["id"]), "username": u["username"]}
        return None

    def get_task(self, task_id: int) -> dict[str, Any]:
        _, data = self._req("GET", f"/api/tasks/{task_id}")
        return data if isinstance(data, dict) else {}

    def list_jobs(self, task_id: int) -> list[dict[str, Any]]:
        _, data = self._req("GET", f"/api/jobs?task_id={task_id}&page_size=50")
        out = []
        for j in (data.get("results", []) if isinstance(data, dict) else []):
            a = j.get("assignee") or {}
            out.append({
                "id": j["id"], "state": j.get("state", ""), "stage": j.get("stage", ""),
                "assignee_id": a.get("id") if isinstance(a, dict) else a,
                "assignee": a.get("username") if isinstance(a, dict) else None,
            })
        return out

    def list_all_jobs(self, max_pages: int = 20) -> dict[int, list[dict[str, Any]]]:
        """Mọi job trong tổ chức, gom theo task_id — chỉ 1 request / 100 job (dùng cho tự động cập nhật)."""
        by_task: dict[int, list[dict[str, Any]]] = {}
        page = 1
        while page <= max_pages:
            _, data = self._req("GET", f"/api/jobs?page_size=100&page={page}")
            results = data.get("results", []) if isinstance(data, dict) else []
            for j in results:
                a = j.get("assignee") or {}
                by_task.setdefault(int(j["task_id"]), []).append({
                    "id": j["id"], "state": j.get("state", ""), "stage": j.get("stage", ""),
                    "assignee_id": a.get("id") if isinstance(a, dict) else a,
                    "assignee": a.get("username") if isinstance(a, dict) else None,
                    "updated": j.get("updated_date"),
                })
            if not (isinstance(data, dict) and data.get("next")):
                break
            page += 1
        return by_task

    def patch_task(self, task_id: int, fields: dict[str, Any]) -> dict[str, Any]:
        _, data = self._req("PATCH", f"/api/tasks/{task_id}", body=json.dumps(fields).encode("utf-8"),
                            content_type="application/json")
        return data if isinstance(data, dict) else {}

    def patch_job(self, job_id: int, fields: dict[str, Any]) -> dict[str, Any]:
        _, data = self._req("PATCH", f"/api/jobs/{job_id}", body=json.dumps(fields).encode("utf-8"),
                            content_type="application/json")
        return data if isinstance(data, dict) else {}

    def assign_task(self, task_id: int, user_id: int | None) -> dict[str, Any]:
        """Gán task và mọi job của nó cho một user (None = bỏ gán / thu hồi quyền). Trả về trạng thái đọc lại."""
        self.patch_task(task_id, {"assignee_id": user_id})
        for j in self.list_jobs(task_id):
            self.patch_job(j["id"], {"assignee": user_id})
        task = self.get_task(task_id)
        a = task.get("assignee") or {}
        got = a.get("id") if isinstance(a, dict) else a
        if got != user_id:
            raise RuntimeError(f"CVAT không ghi nhận assignee của task #{task_id} (mong đợi {user_id}, nhận {got}).")
        return {"task_id": task_id, "assignee_id": got, "jobs": self.list_jobs(task_id)}

    def delete_task(self, task_id: int) -> bool:
        """Xóa task trên CVAT. Trả về False nếu task đã không còn (404)."""
        try:
            self._req("DELETE", f"/api/tasks/{task_id}")
            return True
        except RuntimeError as exc:
            if "HTTP 404" in str(exc):
                return False
            raise

    def finish_task(self, task_id: int) -> list[dict[str, Any]]:
        """Chốt bài: mọi job sang stage 'acceptance', state 'completed'."""
        for j in self.list_jobs(task_id):
            self.patch_job(j["id"], {"stage": "acceptance", "state": "completed"})
        return self.list_jobs(task_id)

    def upload_student_zip(self, task_id: int, student_zip: Path, wait_sec: int = 120) -> dict[str, Any]:
        zip_bytes = Path(student_zip).read_bytes()
        body, ctype = _multipart_body(
            fields={"image_quality": "70", "sorting_method": "lexicographical"},
            files=[("client_files[0]", Path(student_zip).name, zip_bytes, "application/zip")],
        )
        status, resp = self._req("POST", f"/api/tasks/{task_id}/data", body=body, content_type=ctype)
        rq_id = resp.get("rq_id") if isinstance(resp, dict) else None
        # Chờ CVAT xử lý dữ liệu. Thất bại thật thì ném lỗi (trước đây lỗi bị nuốt và vẫn báo thành công).
        # Hết giờ chờ mà CVAT vẫn đang xử lý (gói lớn) thì không coi là lỗi: trả pending=True để nơi gọi báo lại.
        deadline = time.time() + wait_sec
        pending = True
        while True:
            st = ""
            if rq_id:
                try:
                    _, rq = self._req("GET", f"/api/requests/{rq_id}")
                    st = rq.get("status", "") if isinstance(rq, dict) else ""
                except RuntimeError:
                    rq = {}   # CVAT bản cũ không có /api/requests: dựa vào số khung của task
                if st == "failed":
                    raise CVATUploadError(f"CVAT không xử lý được dữ liệu tải lên task #{task_id}: "
                                          f"{rq.get('message') or 'không rõ lý do'}")
            _, task_info = self._req("GET", f"/api/tasks/{task_id}")
            if int((task_info or {}).get("size", 0) or 0) > 0:
                pending = False
                break
            if st == "finished":
                raise CVATUploadError(f"CVAT báo xử lý xong nhưng task #{task_id} không có khung dữ liệu nào.")
            if time.time() >= deadline:
                break
            time.sleep(1.5)
        return {"http_status": status, "task_id": task_id, "url": f"{self.public_url}/tasks/{task_id}", "pending": pending}

    def upload_teacher_annotations(
        self, task_id: int, teacher_zip: Path, fmt: str = "Datumaro 3D 1.0", wait_sec: int = 120
    ) -> dict[str, Any]:
        q_fmt = urllib.parse.quote(fmt)
        zip_bytes = Path(teacher_zip).read_bytes()
        body, ctype = _multipart_body(
            fields={},
            files=[("annotation_file", Path(teacher_zip).name, zip_bytes, "application/zip")],
        )
        status, resp = self._req(
            "POST",
            f"/api/tasks/{task_id}/annotations?format={q_fmt}",
            body=body,
            content_type=ctype,
        )
        rq_id = resp.get("rq_id") if isinstance(resp, dict) else None
        if rq_id:
            deadline = time.time() + wait_sec
            while time.time() < deadline:
                _, rq = self._req("GET", f"/api/requests/{rq_id}")
                st = rq.get("status", "")
                if st == "finished":
                    break
                if st == "failed":
                    raise RuntimeError(f"CVAT annotation import failed: {rq.get('message', rq)}")
                time.sleep(1.2)
        return {"http_status": status, "task_id": task_id, "format": fmt}

    def export_task_annotations(
        self, task_id: int, out_zip: Path, fmt: str = "Datumaro 3D 1.0", wait_sec: int = 120
    ) -> Path:
        q_fmt = urllib.parse.quote(fmt)
        deadline = time.time() + wait_sec
        # CVAT 2.20+ (incl. 2.81.0): POST /api/tasks/{id}/dataset/export?save_images=False -> poll /api/requests/{rq_id} -> GET result_url
        init_path = f"/api/tasks/{task_id}/dataset/export?format={q_fmt}&save_images=False&use_default_location=true"
        _, resp = self._req("POST", init_path, body=b"{}", content_type="application/json")
        rq_id = resp.get("rq_id") if isinstance(resp, dict) else None
        if not rq_id:
            raise RuntimeError(f"CVAT export khong tra ve rq_id cho task #{task_id}: {resp}")

        result_url: str | None = None
        while time.time() < deadline:
            _, rq = self._req("GET", f"/api/requests/{rq_id}")
            st = rq.get("status", "") if isinstance(rq, dict) else ""
            if st == "finished":
                result_url = rq.get("result_url")
                break
            if st == "failed":
                raise RuntimeError(f"CVAT export task #{task_id} that bai: {rq.get('message', rq)}")
            time.sleep(1.0)

        if not result_url:
            raise RuntimeError(f"Het thoi gian cho CVAT export task #{task_id} ({fmt}).")

        status_dl, data_dl = self._req("GET", result_url, accept_binary=True)
        if status_dl != 200 or not isinstance(data_dl, (bytes, bytearray)) or len(data_dl) < 20:
            raise RuntimeError(f"Tai file export CVAT task #{task_id} that bai (HTTP {status_dl}).")
        out_zip.parent.mkdir(parents=True, exist_ok=True)
        out_zip.write_bytes(bytes(data_dl))
        return out_zip
