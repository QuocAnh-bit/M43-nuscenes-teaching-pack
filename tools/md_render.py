"""Dựng Markdown (tập con dùng trong báo cáo chấm bài) thành trang HTML tự đủ, chỉ dùng stdlib.

Hỗ trợ: tiêu đề #, đoạn văn, danh sách - / 1., bảng |, trích dẫn >, đường kẻ ---, **đậm**, _nghiêng_, `code`.
Mọi nội dung được escape HTML trước khi chèn thẻ, nên không thể chèn script từ file báo cáo.
"""
from __future__ import annotations

import html
import re

_INLINE_CODE = re.compile(r"`([^`]+)`")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![\w*])_(.+?)_(?![\w*])")


def _inline(text: str) -> str:
    out = html.escape(text, quote=False)
    codes: list[str] = []

    def stash(m: re.Match[str]) -> str:
        codes.append(f"<code>{m.group(1)}</code>")
        return f"\x00{len(codes) - 1}\x00"

    out = _INLINE_CODE.sub(stash, out)
    out = _BOLD.sub(r"<strong>\1</strong>", out)
    out = _ITALIC.sub(r"<em>\1</em>", out)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], out)


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def markdown_to_html(md: str) -> str:
    lines = md.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    i = 0
    para: list[str] = []

    def flush() -> None:
        if para:
            out.append("<p>" + _inline(" ".join(para)) + "</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            flush(); i += 1; continue
        m = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m:
            flush(); lv = len(m.group(1)); out.append(f"<h{lv}>{_inline(m.group(2))}</h{lv}>"); i += 1; continue
        if re.match(r"^-{3,}$", s):
            flush(); out.append("<hr>"); i += 1; continue
        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?[\s:|-]+\|?$", lines[i + 1].strip()) and "-" in lines[i + 1]:
            flush()
            head = _cells(s); i += 2; rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(_cells(lines[i])); i += 1
            out.append("<div class='tw'><table><thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table></div>")
            continue
        if re.match(r"^([-*]|\d+\.)\s+", s):
            flush(); ordered = bool(re.match(r"^\d+\.", s)); items = []
            while i < len(lines) and re.match(r"^([-*]|\d+\.)\s+", lines[i].strip()):
                items.append(re.sub(r"^([-*]|\d+\.)\s+", "", lines[i].strip())); i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{_inline(t)}</li>" for t in items) + f"</{tag}>")
            continue
        if s.startswith(">"):
            flush(); quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip().lstrip(">").strip()); i += 1
            out.append("<blockquote>" + _inline(" ".join(quote)) + "</blockquote>"); continue
        para.append(s); i += 1
    flush()
    return "\n".join(out)


_PAGE = """<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
:root{{--bg:#F8FAFC;--card:#fff;--fg:#0F172A;--muted:#475569;--border:#CBD5E1;--soft:#F1F5F9;--accent:#0F766E}}
.dark{{--bg:#0B1120;--card:#131E33;--fg:#F8FAFC;--muted:#94A3B8;--border:#334155;--soft:#1B2842;--accent:#14B8A6}}
body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 'Fira Sans','Segoe UI',system-ui,sans-serif}}
main{{max-width:900px;margin:28px auto;padding:28px 32px;background:var(--card);border:1px solid var(--border);border-radius:12px}}
h1{{font-size:24px;margin:0 0 14px}}h2{{font-size:19px;margin:26px 0 10px;padding-top:6px;border-top:1px solid var(--border)}}h3{{font-size:16px}}
p{{margin:8px 0}}ul,ol{{padding-left:22px}}li{{margin:3px 0}}code{{background:var(--soft);padding:1px 6px;border-radius:5px;font:13px 'Fira Code',Consolas,monospace}}
.tw{{overflow-x:auto;margin:12px 0}}table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{border:1px solid var(--border);padding:7px 10px;text-align:left}}
th{{background:var(--soft)}}blockquote{{margin:10px 0;padding:6px 14px;border-left:3px solid var(--accent);background:var(--soft);color:var(--muted)}}hr{{border:0;border-top:1px solid var(--border)}}
.bar{{max-width:900px;margin:18px auto 0;display:flex;gap:10px;justify-content:space-between;align-items:center;font-size:13px;color:var(--muted)}}
.bar a,.bar button{{color:var(--accent);background:none;border:1px solid var(--border);border-radius:8px;padding:5px 12px;text-decoration:none;cursor:pointer;font:inherit}}
@media (max-width:640px){{main{{margin:12px;padding:16px 14px}}.bar{{margin:12px 12px 0;flex-wrap:wrap}}h1{{font-size:20px}}h2{{font-size:17px}}}}
@media print{{.bar{{display:none}}main{{border:0;margin:0;padding:0}}body{{background:#fff;color:#000}}}}
</style></head><body><div class="bar"><span>Báo cáo chấm bài · M43 Studio</span><span><a href="{raw}" download>Tải file .md</a> <button onclick="window.print()">In / Lưu PDF</button></span></div>
<main>{body}</main>
<script>try{{if(localStorage.getItem('m43_theme')==='dark')document.documentElement.classList.add('dark')}}catch(e){{}}</script></body></html>"""


def render_report_page(md: str, title: str, raw_url: str) -> str:
    return _PAGE.format(title=html.escape(title), body=markdown_to_html(md), raw=html.escape(raw_url, quote=True))
