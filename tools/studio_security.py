"""Kiểm soát truy cập cho M43 Studio (không phụ thuộc thư viện ngoài, dễ test).

Studio không có đăng nhập, nên các lớp bảo vệ ở đây giữ cho nó chỉ phục vụ đúng thứ cần phục vụ:

- `resolve_public_file`: danh sách cho phép (allowlist) cho route /files/. Trước đây route này phục vụ MỌI file
  trong repo, kể cả `.cvat_secrets.json` (token CVAT), `.git/` và mã nguồn.
- `host_allowed`: chỉ nhận header `Host` là loopback (chặn DNS rebinding) trừ khi người dùng khai báo thêm.
- `origin_allowed`: chặn request chéo trang (CSRF / đọc API từ trang web khác).
- `access_cookie_ok`: khi Studio được mở ra mạng (--allowed-host / --allow-any-host), mọi request phải có
  cookie mã truy cập giảng viên (M43_ACCESS_KEY). Nếu không, ai có link cũng xem được đáp án 3D.
"""
from __future__ import annotations

import hmac
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from urllib.parse import unquote, urlparse

# Chỉ các thư mục này được phục vụ qua /files/ (giao diện chỉ cần: gói dữ liệu, ảnh hướng dẫn, ảnh QC).
PUBLIC_ROOTS: tuple[str, ...] = ("data_pack", "instructions/images", "qa/t18_pilot")
# Thư mục không bao giờ được phục vụ dù nằm trong PUBLIC_ROOTS (trạng thái giao bài: tên học viên, lịch sử chấm).
BLOCKED_DIR_NAMES: frozenset[str] = frozenset({"studio_state"})

LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})


def resolve_public_file(rel: str, repo_root: Path, decode: bool = True) -> Path | None:
    """Trả về đường dẫn thật nếu `rel` (tương đối repo_root) được phép phục vụ, ngược lại None."""
    if decode:
        rel = unquote(rel)
    if not rel or "\x00" in rel:
        return None
    parts = [p for p in rel.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or ".." in parts:
        return None
    # File / thư mục bắt đầu bằng dấu chấm (.git, .cvat_secrets.json, .env ...) không bao giờ được phục vụ.
    if any(p.startswith(".") for p in parts):
        return None
    if any(p.lower() in BLOCKED_DIR_NAMES for p in parts):
        return None
    root = repo_root.resolve()
    try:
        target = (root / Path(*parts)).resolve()
    except (OSError, ValueError):
        return None
    if not target.is_file():
        return None
    for pub in PUBLIC_ROOTS:
        base = (root / pub).resolve()
        if target.is_relative_to(base):
            sub = target.relative_to(root).parts  # kiểm tra lại sau khi resolve (symlink)
            if any(p.startswith(".") or p.lower() in BLOCKED_DIR_NAMES for p in sub):
                return None
            return target
    return None


def _hostname(host_header: str) -> str:
    h = host_header.strip().lower()
    if h.startswith("["):  # IPv6: [::1]:8765
        end = h.find("]")
        return h[1:end] if end != -1 else h
    if h.count(":") == 1:
        return h.rsplit(":", 1)[0]
    return h


def host_allowed(host_header: str | None, extra_hosts: set[str] | frozenset[str] = frozenset(), allow_any: bool = False) -> bool:
    """Header Host phải là loopback (hoặc nằm trong danh sách khai báo). Thiếu Host (HTTP/1.0) coi là hợp lệ."""
    if allow_any or not host_header:
        return True
    name = _hostname(host_header)
    return name in LOOPBACK_HOSTS or name in {h.lower() for h in extra_hosts}


def origin_allowed(origin: str | None, host_header: str | None) -> bool:
    """Nếu trình duyệt gửi `Origin` thì phải cùng nguồn với chính Studio. Không có Origin (curl, script, điều hướng) thì cho qua."""
    if origin is None:
        return True
    if origin.strip().lower() == "null" or not host_header:
        return False
    return urlparse(origin).netloc.lower() == host_header.strip().lower()


ACCESS_COOKIE = "m43_access"


def access_cookie_ok(cookie_header: str | None, access_key: str) -> bool:
    """Mã truy cập rỗng = chạy cục bộ, không cần cookie. Ngược lại so sánh hằng thời gian."""
    if not access_key:
        return True
    if not cookie_header:
        return False
    try:
        jar = SimpleCookie()
        jar.load(cookie_header)
    except CookieError:
        return False
    morsel = jar.get(ACCESS_COOKIE)
    return morsel is not None and hmac.compare_digest(morsel.value.encode(), access_key.encode())
