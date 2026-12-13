"""Kiểm thử mã truy cập giảng viên (M43_ACCESS_KEY) khi Studio được mở ra mạng.

Chạy: python qa/studio_tests/test_studio_access.py
"""
from __future__ import annotations

import http.client
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
os.environ["M43_STATE_DIR"] = tempfile.mkdtemp(prefix="m43_access_state_")

from tools.studio_security import access_cookie_ok  # noqa: E402

RESULTS: list[bool] = []
KEY = "lop-m43-test-key-2026"


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


def req(port: int, method: str, path: str, body: bytes | None = None, headers: dict | None = None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    c.request(method, path, body=body, headers={"Host": f"127.0.0.1:{port}", **(headers or {})})
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, dict(r.getheaders()), data


def main() -> int:
    check("C1 không đặt mã = chạy cục bộ như cũ", access_cookie_ok(None, ""))
    check("C2 có mã nhưng thiếu cookie bị từ chối", not access_cookie_ok(None, KEY))
    check("C3 cookie sai bị từ chối", not access_cookie_ok("m43_access=sai-ma-truy-cap", KEY))
    check("C4 cookie đúng được nhận", access_cookie_ok(f"theme=dark; m43_access={KEY}", KEY))
    check("C5 cookie hỏng không làm sập", not access_cookie_ok('m43_access="', KEY))

    from http.server import ThreadingHTTPServer
    from tools import m43_studio as ms

    # Extension chiếu hộp 3D (Origin chrome-extension://) chỉ được đọc thông số camera, không gì khác.
    srv = ThreadingHTTPServer(("127.0.0.1", 0), ms.M43Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ext = {"Origin": "chrome-extension://abcdefghijklmnop"}
    try:
        st, _, _ = req(port, "GET", "/api/calibration?scene=scene-0061", headers=ext)
        check("X1 Extension đọc được /api/calibration", st == 200, f"HTTP {st}")
        st, _, _ = req(port, "GET", "/files/data_pack/teacher/scene_01_easy_teacher.zip", headers=ext)
        check("X2 Extension không tải được file đáp án", st == 403, f"HTTP {st}")
        st, _, _ = req(port, "POST", "/api/drive", b'{"pack_id":"default","scene_id":"scene_01_easy"}',
                       {"Content-Type": "application/json", **ext})
        check("X3 Extension không gọi được /api/drive", st == 403, f"HTTP {st}")
        st, _, _ = req(port, "POST", "/api/calibration", b"{}", {"Content-Type": "application/json", **ext})
        check("X4 Extension chỉ được GET, không được POST", st == 403, f"HTTP {st}")
    finally:
        srv.shutdown()

    ms._ACCESS_KEY = KEY
    srv = ThreadingHTTPServer(("127.0.0.1", 0), ms.M43Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        drive = b'{"pack_id":"default","scene_id":"scene_01_easy"}'
        st, _, _ = req(port, "POST", "/api/drive", drive, {"Content-Type": "application/json"})
        check("D1 chưa nhập mã: /api/drive (đáp án 3D) bị chặn", st == 401, f"HTTP {st}")
        st, _, _ = req(port, "GET", "/files/data_pack/teacher/scene_01_easy_teacher.zip")
        check("D2 chưa nhập mã: /files/ bị chặn", st == 401, f"HTTP {st}")
        st, h, _ = req(port, "GET", "/")
        check("D3 chưa nhập mã: trang chủ chuyển sang /login", st == 303 and h.get("Location") == "/login", f"HTTP {st}")
        st, _, body = req(port, "GET", "/login")
        check("D4 trang /login mở được và không chứa mã", st == 200 and KEY.encode() not in body, f"HTTP {st}")
        st, h, _ = req(port, "POST", "/login", b"key=sai", {"Content-Type": "application/x-www-form-urlencoded"})
        check("D5 nhập sai mã không được cấp cookie", st == 401 and "Set-Cookie" not in h, f"HTTP {st}")
        st, h, _ = req(port, "POST", "/login", f"key={KEY}".encode(), {"Content-Type": "application/x-www-form-urlencoded"})
        cookie = h.get("Set-Cookie", "")
        check("D6 nhập đúng mã: cookie HttpOnly + SameSite=Strict",
              st == 303 and "HttpOnly" in cookie and "SameSite=Strict" in cookie, f"HTTP {st}")
        st, _, _ = req(port, "GET", "/api/status", headers={"Cookie": cookie.split(";")[0]})
        check("D7 có cookie đúng: API dùng bình thường", st == 200, f"HTTP {st}")
        st, _, _ = req(port, "POST", "/login", f"key={KEY}".encode(),
                       {"Content-Type": "application/x-www-form-urlencoded", "Origin": "http://evil.example"})
        check("D8 đăng nhập từ trang web khác bị chặn", st == 403, f"HTTP {st}")
    finally:
        srv.shutdown()
        ms._ACCESS_KEY = ""

    env = {**os.environ, "M43_ALLOWED_HOSTS": "m43.lop.local", "M43_ACCESS_KEY": ""}
    p = subprocess.run([sys.executable, str(REPO / "tools" / "m43_studio.py"), "--no-browser", "--port", "0"],
                       env=env, capture_output=True, text=True, timeout=120)
    check("E1 mở ra mạng mà chưa đặt mã: Studio từ chối khởi động", p.returncode == 2, f"exit {p.returncode}")
    env["M43_ACCESS_KEY"] = "ngan"
    p = subprocess.run([sys.executable, str(REPO / "tools" / "m43_studio.py"), "--no-browser", "--port", "0"],
                       env=env, capture_output=True, text=True, timeout=120)
    check("E2 mã quá ngắn bị từ chối", p.returncode == 2, f"exit {p.returncode}")

    print(f"==> {sum(RESULTS)}/{len(RESULTS)} test PASS")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
