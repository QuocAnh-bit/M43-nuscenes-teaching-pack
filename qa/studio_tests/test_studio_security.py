#!/usr/bin/env python
"""Test kiểm soát truy cập của M43 Studio (route /files/, header Host, Origin, CORS).

Chạy (từ thư mục gốc repo):  python qa/studio_tests/test_studio_security.py

Phần A kiểm tra hàm thuần trên một cây thư mục giả. Phần B dựng Studio thật trên cổng ngẫu nhiên
(thư mục trạng thái tạm, không đụng `data_pack/studio_state` thật) rồi gọi HTTP.
File mồi tạo ở thư mục gốc repo / data_pack chỉ để thử và được xóa khi xong.
"""
from __future__ import annotations

import http.client
import json
import os
import sys
import tempfile
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))

_TMP_STATE = tempfile.mkdtemp(prefix="m43_sec_state_")
os.environ["M43_STATE_DIR"] = _TMP_STATE  # phải đặt trước khi import m43_studio

from tools.studio_security import host_allowed, origin_allowed, resolve_public_file  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


def part_a() -> None:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "repo"
        for rel in ("data_pack/pack/a.txt", "data_pack/studio_state/assignments.json", "instructions/images/i.png",
                    "instructions/README.md", "qa/t18_pilot/q.jpg", "qa/t32/x.json", "tools/m43_studio.py",
                    "converter/config.yaml", ".cvat_secrets.json", ".git/config", "data_pack/.hidden.txt",
                    "data_pack/sub/.env"):
            f = root / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("x", encoding="utf-8")
        ok = lambda rel, **k: resolve_public_file(rel, root, **k) is not None  # noqa: E731

        check("A1 cho phép file trong data_pack/", ok("data_pack/pack/a.txt"))
        check("A2 cho phép ảnh hướng dẫn và ảnh QC", ok("instructions/images/i.png") and ok("qa/t18_pilot/q.jpg"))
        check("A3 chặn file bí mật ở thư mục gốc (.cvat_secrets.json)", not ok(".cvat_secrets.json"))
        check("A4 chặn .git/", not ok(".git/config"))
        check("A5 chặn mã nguồn và config", not ok("tools/m43_studio.py") and not ok("converter/config.yaml"))
        check("A6 chặn file ngoài danh sách cho phép (instructions/README.md, qa/t32)", not ok("instructions/README.md") and not ok("qa/t32/x.json"))
        check("A7 chặn file ẩn kể cả trong data_pack", not ok("data_pack/.hidden.txt") and not ok("data_pack/sub/.env"))
        check("A8 chặn studio_state (tên học viên, lịch sử chấm)", not ok("data_pack/studio_state/assignments.json"))
        check("A9 chặn ../ (thô, mã hóa %2e%2e, dấu \\)",
              not ok("data_pack/../.cvat_secrets.json") and not ok("%2e%2e/%2e%2e/etc/passwd")
              and not ok("data_pack\\..\\.cvat_secrets.json") and not ok("data_pack/%2e%2e/.cvat_secrets.json"))
        check("A10 chặn đường dẫn tuyệt đối và NUL", not ok("C:/Windows/win.ini") and not ok("/etc/passwd") and not ok("data_pack/a.txt\x00.png"))
        check("A11 không giải mã hai lần (decode=False)", not ok("data_pack/%2e%2e/.cvat_secrets.json", decode=False))
        check("A12 rỗng / thư mục không phải file", not ok("") and not ok("data_pack") and not ok("data_pack/pack"))

    check("A13 Host loopback hợp lệ", all(host_allowed(h) for h in ("127.0.0.1:8765", "localhost:8765", "LOCALHOST", "[::1]:8765")))
    check("A14 Host lạ bị từ chối", not host_allowed("evil.example.com") and not host_allowed("evil.example.com:8765")
          and not host_allowed("127.0.0.1.evil.com:8765") and not host_allowed("192.168.1.5:8765"))
    check("A15 Host khai báo thêm và --allow-any-host", host_allowed("m43.lop.local:8765", {"m43.lop.local"})
          and host_allowed("bat-ky", allow_any=True))
    check("A16 Origin cùng nguồn / không có Origin hợp lệ", origin_allowed(None, "127.0.0.1:8765")
          and origin_allowed("http://127.0.0.1:8765", "127.0.0.1:8765"))
    check("A17 Origin chéo trang hoặc 'null' bị từ chối", not origin_allowed("http://evil.example.com", "127.0.0.1:8765")
          and not origin_allowed("null", "127.0.0.1:8765") and not origin_allowed("http://localhost:8765", "127.0.0.1:8765"))


def _req(port: int, method: str, path: str, headers: dict | None = None, body: bytes | None = None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    h = {"Host": f"127.0.0.1:{port}"}
    h.update(headers or {})
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    data = r.read()
    out = (r.status, {k.lower(): v for k, v in r.getheaders()}, data)
    c.close()
    return out


def part_b() -> None:
    from http.server import ThreadingHTTPServer

    from tools import m43_studio as ms

    decoy_secret = REPO / ".m43_test_secret.json"
    decoy_public = REPO / "data_pack" / "_m43_sec_test_public.txt"
    decoy_state = REPO / "data_pack" / "_m43_sec_test_dir"
    created = []
    try:
        decoy_secret.write_text('{"teacher_token": "NOT-A-REAL-TOKEN"}', encoding="utf-8"); created.append(decoy_secret)
        decoy_public.write_text("public ok", encoding="utf-8"); created.append(decoy_public)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), ms.M43Handler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        s, _, b = _req(port, "GET", "/files/data_pack/_m43_sec_test_public.txt")
        check("B1 /files/ vẫn phục vụ file hợp lệ trong data_pack/", s == 200 and b == b"public ok", f"HTTP {s}")
        s, _, b = _req(port, "GET", "/files/instructions/images/box.png")
        check("B2 /files/ vẫn phục vụ ảnh hướng dẫn", s == 200 and len(b) > 100, f"HTTP {s}")
        for p in ("/files/.m43_test_secret.json", "/files/.git/config", "/files/tools/m43_studio.py",
                  "/files/converter/config.yaml", "/files/%2e%2e/%2e%2e/Windows/win.ini",
                  "/files/data_pack/../.m43_test_secret.json", "/files/data_pack/%2e%2e/.m43_test_secret.json"):
            s, _, b = _req(port, "GET", p)
            check(f"B3 chặn {p}", s == 404 and b"NOT-A-REAL-TOKEN" not in b, f"HTTP {s}")
        s, h, _ = _req(port, "GET", "/api/state")
        check("B4 API không còn Access-Control-Allow-Origin", s == 200 and "access-control-allow-origin" not in h, f"HTTP {s}")
        s, _, _ = _req(port, "GET", "/api/state", {"Host": "evil.example.com"})
        check("B5 Host lạ bị 403 (DNS rebinding)", s == 403, f"HTTP {s}")
        s, _, _ = _req(port, "GET", "/api/state", {"Host": f"localhost:{port}"})
        check("B6 Host localhost vẫn dùng được", s == 200, f"HTTP {s}")
        s, _, _ = _req(port, "GET", "/api/state", {"Origin": "http://evil.example.com"})
        check("B7 GET chéo trang (Origin lạ) bị 403", s == 403, f"HTTP {s}")
        s, _, _ = _req(port, "POST", "/api/cvat/connect", {"Origin": "http://evil.example.com", "Content-Type": "text/plain"},
                       json.dumps({"base_url": "http://127.0.0.1:9"}).encode())
        check("B8 POST chéo trang (Origin lạ) bị 403", s == 403, f"HTTP {s}")
        s, _, b = _req(port, "POST", "/api/cvat/connect", {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json"},
                       json.dumps({"base_url": "http://127.0.0.1:9"}).encode())
        check("B9 POST cùng nguồn vẫn hoạt động", s == 200 and b'"ok"' in b, f"HTTP {s}")
        s, _, b = _req(port, "GET", "/report?file=.m43_test_secret.json")
        check("B10 /report không đọc được file ngoài báo cáo .md", s == 404 and b"NOT-A-REAL-TOKEN" not in b, f"HTTP {s}")
        srv.shutdown()
    finally:
        for f in created:
            try:
                f.unlink()
            except OSError:
                pass
        if decoy_state.exists():
            decoy_state.rmdir()


def main() -> int:
    part_a()
    part_b()
    n_ok = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n==> {n_ok}/{len(RESULTS)} test PASS")
    return 0 if n_ok == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
