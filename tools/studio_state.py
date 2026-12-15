"""Lưu trạng thái M43 Studio xuống đĩa (JSON) để F5 / khởi động lại server không mất dữ liệu.

Không cần cơ sở dữ liệu: dữ liệu nhỏ, một giảng viên dùng một máy. Mọi file nằm trong
`data_pack/studio_state/` (đã nằm trong .gitignore qua `data_pack/**/*.json`). KHÔNG lưu mật khẩu / API token.

  assignments.json   bài đã giao: học viên ↔ task CVAT ↔ bộ đề / scene, trạng thái, điểm gần nhất
                     (mỗi bản ghi có `owner` = tài khoản CVAT của giảng viên; mỗi giảng viên chỉ thấy lớp của mình)
  history.json       các lần chấm cả lớp (bảng điểm, đường dẫn báo cáo)
  diffs/<id>.json    dữ liệu Visual Diff của từng bài đã chấm (để mở lại sau F5 / restart)
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()
MAX_DIFFS_ON_DISK = 60
MAX_HISTORY = 50


class StudioState:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.diff_dir = self.root / "diffs"

    # ---- JSON helpers (ghi nguyên tử: ghi file tạm rồi thay thế) ----
    def _read(self, name: str, default: Any) -> Any:
        p = self.root / name
        with _LOCK:
            if not p.exists():
                return default
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return default

    def _write(self, p: Path, data: Any) -> None:
        with _LOCK:
            p.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=p.name + ".", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False)
                os.replace(tmp, p)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)

    # ---- bài đã giao ----
    def assignments(self) -> list[dict[str, Any]]:
        return self._read("assignments.json", [])

    def save_assignments(self, items: list[dict[str, Any]]) -> None:
        self._write(self.root / "assignments.json", items)

    def update_assignments(self, fn) -> list[dict[str, Any]]:
        """Đọc - sửa - ghi trong một khóa để hai request song song không đè nhau."""
        with _LOCK:
            items = self.assignments()
            out = fn(items)
            items = items if out is None else out
            self.save_assignments(items)
            return items

    # ---- lịch sử chấm ----
    def history(self) -> list[dict[str, Any]]:
        return self._read("history.json", [])

    def add_history(self, entry: dict[str, Any]) -> None:
        with _LOCK:
            items = [h for h in self.history() if h.get("id") != entry.get("id")]
            items.insert(0, entry)
            self._write(self.root / "history.json", items[:MAX_HISTORY])

    def claim_history(self, pred, owner: str) -> None:
        """Gán 'owner' cho các lần chấm cũ (lưu từ bản chưa có owner) thỏa pred."""
        with _LOCK:
            items = self.history()
            hit = [h for h in items if pred(h)]
            if hit:
                for h in hit:
                    h["owner"] = owner
                self._write(self.root / "history.json", items)

    # ---- Visual Diff ----
    def save_diff(self, diff_id: str, payload: dict[str, Any]) -> None:
        # Saved reviews can reference many comparisons. The rolling grade cache
        # must neither evict those comparisons nor be flushed by opening a review.
        if payload.get("kind") == "consensus":
            self._write(self.root / "review_diffs" / f"{diff_id}.json", payload)
            return
        self._write(self.diff_dir / f"{diff_id}.json", payload)
        with _LOCK:
            files = sorted(self.diff_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in files[MAX_DIFFS_ON_DISK:]:
                try:
                    old.unlink()
                except OSError:
                    pass

    def load_diff(self, diff_id: str) -> dict[str, Any] | None:
        if not diff_id.isalnum():
            return None
        p = self.diff_dir / f"{diff_id}.json"
        if not p.exists():
            p = self.root / "review_diffs" / f"{diff_id}.json"
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
