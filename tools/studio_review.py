"""Teacher review queue. The pack is read-only, snapshots live in Studio state."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import threading
import uuid
import zipfile
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path


_LOCK = threading.RLock()
_ANN = "annotations/default.json"


def _now():
    return datetime.now(timezone.utc).isoformat()


def _validate_ids(pack_id, scene_id):
    if not all(isinstance(x, str) and re.fullmatch(r"[a-zA-Z0-9_-]+", x)
               for x in (pack_id, scene_id)):
        raise ValueError("Mã bộ đề hoặc cảnh không hợp lệ.")


def _status(root, pack_id, scene_id, source, demo):
    if (demo or source in ("demo", "sim") or (root / "bai_mau" / scene_id).is_dir()
            or re.search(r"(?:^|[_-])(?:demo|sim|mau)\d*(?:$|[_-])", scene_id, re.I)):
        return "demo"
    marker = root / "SOURCE.txt"
    if (pack_id == "default" or source != "upload" or not marker.is_file()
            or marker.read_text(encoding="utf-8-sig").strip().lower() != "own"):
        return "reference"
    return "pending"


def _digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


@lru_cache(maxsize=64)
def _pack_digest(path, stat_key):
    # Large student ZIPs need one streaming read per revision.
    return _digest(path)


def _signature(root, sid):
    student = root / "student" / f"{sid}_student.zip"
    if not student.is_file():
        raise ValueError("Không tìm thấy gói đề học viên.")
    paths = [student, root / "student" / sid / _ANN, root / "calib" / f"{sid}.json",
             root / "calib" / f"{sid}_geometry.json", root / "config_used.yaml",
             root / "teacher" / f"{sid}_teacher.zip"]
    parts = []
    for path in paths:
        if path.is_file():
            stat = path.stat()
            key = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
            parts.append(_pack_digest(path.resolve(), key))
        else:
            parts.append(None)
    return parts


def _frames(root, sid):
    with zipfile.ZipFile(root / "student" / f"{sid}_student.zip") as archive:
        names = [Path(n).stem for n in archive.namelist() if n.lower().endswith(".pcd")]
    # Same canonical order as converter.consensus_gt.points_from_student_zip.
    order = sorted(names, key=lambda n: (int(m[1]) if (m := re.search(r"(\d+)$", n)) else 0, n))
    if not order or len(order) != len(set(order)):
        raise ValueError("Gói học viên thiếu khung LiDAR hoặc trùng mã khung.")
    sidecar = root / "student" / sid / _ANN
    if sidecar.is_file():
        items = json.loads(sidecar.read_text(encoding="utf-8"))["items"]
        if [it["id"] for it in items] != order:
            raise ValueError("Thứ tự khung trong Studio và gói học viên không khớp.")
    return order


def _candidate(root, sid, result, json_path, zip_path):
    """Validate both generated artifacts and rebuild only Datumaro annotations."""
    data = json.loads(json_path.read_text(encoding="utf-8"))
    with zipfile.ZipFile(zip_path) as archive:
        if archive.namelist().count(_ANN) != 1 or json.loads(archive.read(_ANN)) != data:
            raise ValueError("ZIP và JSON đồng thuận không khớp.")
    order = _frames(root, sid)
    if result.get("frames", order) != order:
        raise ValueError("Danh sách khung đồng thuận không khớp với gói đề.")
    labels = [obj["name"] for obj in data["categories"]["label"]["labels"]]
    if not labels or len(set(labels)) != len(labels) or not all(isinstance(n, str) and n for n in labels):
        raise ValueError("Danh sách nhãn đồng thuận không hợp lệ.")
    positions = {fid: i for i, fid in enumerate(order)}
    items = {}
    count = 0
    for item in data["items"]:
        fid = item["id"]
        if (fid in items or fid not in positions
                or item.get("attr", {}).get("frame", positions[fid]) != positions[fid]):
            raise ValueError("Khung đồng thuận không hợp lệ hoặc không thuộc gói đề.")
        anns = item["annotations"]
        if not isinstance(anns, list):
            raise ValueError("Danh sách hộp không hợp lệ.")
        for ann in anns:
            attrs = ann.get("attributes", {})
            if (ann["type"] != "cuboid_3d" or type(ann["label_id"]) is not int
                    or not 0 <= ann["label_id"] < len(labels) or attrs.get("outside")
                    or ("track_id" in attrs and type(attrs["track_id"]) is not int)):
                raise ValueError("Nhãn hoặc mã theo dõi không hợp lệ.")
            for field in ("position", "rotation", "scale"):
                vec = ann[field]
                if (not isinstance(vec, list) or len(vec) != 3
                        or not all(type(v) in (int, float) and math.isfinite(v) for v in vec)
                        or (field == "scale" and min(vec) <= 0)):
                    raise ValueError("Hình học hộp 3D không hợp lệ.")
            count += 1
        items[fid] = anns
    if not count or count != result["consensus"]["boxes"]:
        raise ValueError("Không có hộp được chấp nhận hoặc số hộp không khớp báo cáo.")
    data["items"] = [{"id": fid, "attr": {"frame": i}, "annotations": items.get(fid, [])}
                     for i, fid in enumerate(order)]
    return json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")


def _public(row):
    return {k: v for k, v in row.items() if not k.startswith("_")}


class ReviewStore:
    def __init__(self, state_root: Path):
        self.directory = Path(state_root) / "reviews"
        self.index = self.directory / "index.json"

    def _rows(self):
        try:
            return json.loads(self.index.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []

    def _save(self, rows):
        self.directory.mkdir(parents=True, exist_ok=True)
        tmp = self.directory / f".{uuid.uuid4().hex}.tmp"
        try:
            tmp.write_text(json.dumps(rows, ensure_ascii=False, allow_nan=False), encoding="utf-8")
            os.replace(tmp, self.index)
        finally:
            tmp.unlink(missing_ok=True)

    def _snapshot(self, row):
        _validate_ids(row["pack_id"], row["scene_id"])
        if not re.fullmatch(r"[a-f0-9]{32}", row["id"]):
            raise ValueError("Mã hồ sơ không hợp lệ.")
        path = self.directory / row["id"] / (row["scene_id"] + "_teacher.zip")
        if not path.resolve().is_relative_to(self.directory.resolve()):
            raise ValueError("Đường dẫn hồ sơ không hợp lệ.")
        return path

    def register(self, pack_id, scene_id, source, demo, result, consensus_json: Path,
                 consensus_zip: Path, root: Path) -> dict:
        _validate_ids(pack_id, scene_id)
        if not result.get("ok"):
            raise ValueError("Chỉ lưu kết quả gộp thành công.")
        demo = bool(demo or result.get("demo") or result.get("source") in ("sim", "demo"))
        status = _status(root, pack_id, scene_id, source, demo)
        row = dict(id=uuid.uuid4().hex, pack_id=pack_id, scene_id=scene_id, source=source,
                   demo=status == "demo", status=status, created_at=_now(), decided_at=None,
                   note="", version=None, result=copy.deepcopy(result))
        if status == "pending":
            try:
                signature = _signature(root, scene_id)
                payload = _candidate(root, scene_id, result, consensus_json, consensus_zip)
                if signature != _signature(root, scene_id):
                    raise ValueError("Bộ đề đã thay đổi khi lưu hồ sơ. Hãy gộp lại.")
            except (OSError, KeyError, TypeError, AttributeError, OverflowError, zipfile.BadZipFile) as exc:
                raise ValueError("Gói đề hoặc tệp đồng thuận không hợp lệ.") from exc
            path = self._snapshot(row)
            path.parent.mkdir(parents=True, exist_ok=False)
            with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(_ANN, payload)
            row.update(_signature=signature, _digest=_digest(path))
        with _LOCK:
            rows = self._rows()
            if status == "demo":
                # Bản DEMO không vào bộ đề: mỗi cảnh chỉ giữ một lượt demo, chạy lại thì thay lượt cũ
                rows = [r for r in rows if not (r.get("status") == "demo"
                        and r["pack_id"] == pack_id and r["scene_id"] == scene_id)]
            self._save([row, *rows])
        return _public(row)

    def prune_demo(self) -> int:
        """Xoá các lượt DEMO cũ, mỗi (bộ, cảnh) chỉ giữ lượt mới nhất. Không đụng lượt thật."""
        with _LOCK:
            rows, seen, keep = self._rows(), set(), []
            for r in rows:  # mới nhất đứng trước
                key = (r["pack_id"], r["scene_id"])
                if r.get("status") == "demo":
                    if key in seen:
                        continue
                    seen.add(key)
                keep.append(r)
            if len(keep) != len(rows):
                self._save(keep)
            return len(rows) - len(keep)

    def list(self) -> list[dict]:
        with _LOCK:
            return [_public(row) for row in self._rows()]

    def get(self, id: str) -> dict:
        with _LOCK:
            return _public(self._find(self._rows(), id))

    @staticmethod
    def _find(rows, id):
        for row in rows:
            if row["id"] == id:
                return row
        raise ValueError("Không tìm thấy hồ sơ duyệt.")

    def _verified(self, row, root):
        sid = row["scene_id"]
        if _status(root, row["pack_id"], sid, row["source"], row["demo"]) != "pending":
            raise ValueError("Chỉ có thể dùng bài nộp thật của bộ dữ liệu riêng.")
        path = self._snapshot(row)
        if row["_signature"] != _signature(root, sid):
            raise ValueError("Bộ đề đã thay đổi. Hãy gộp và duyệt lại.")
        if not path.is_file() or _digest(path) != row["_digest"]:
            raise ValueError("Tệp đáp án đã bị thay đổi hoặc không còn tồn tại.")
        return path

    def decide(self, id, action, note, root: Path, extra: dict | None = None) -> dict:
        if action not in ("approve", "return") or not isinstance(note, str):
            raise ValueError("Quyết định duyệt không hợp lệ.")
        note = note.strip()
        if action == "return" and not note:
            raise ValueError("Hãy ghi lý do trả lại.")
        with _LOCK:
            rows = self._rows()
            row = self._find(rows, id)
            if row["status"] != "pending":
                raise ValueError("Hồ sơ này không ở trạng thái chờ duyệt.")
            if action == "approve":
                self._verified(row, root)
                version = 0
                for old in rows:
                    if old["pack_id"] == row["pack_id"] and old["scene_id"] == row["scene_id"]:
                        version = max(version, old["version"] or 0)
                        if old["status"] == "approved":
                            old["status"] = "superseded"
                row.update(status="approved", version=version + 1)
            else:
                row.update(status="returned")
            row.update(decided_at=_now(), note=note)
            if extra:
                # hồ sơ tự duyệt (khi phê duyệt) hoặc danh sách vật cần sửa (khi trả lại)
                row.update({k: v for k, v in extra.items() if k in ("audit", "fixes")})
            self._save(rows)
            return _public(row)

    def _active(self, pack_id, scene_id, root, version):
        _validate_ids(pack_id, scene_id)
        if version is not None and (type(version) is not int or version < 1):
            raise ValueError("Phiên bản đáp án không hợp lệ.")
        for row in self._rows():
            if row["pack_id"] != pack_id or row["scene_id"] != scene_id:
                continue
            if version is None and row["status"] != "approved":
                continue
            if version is not None and (row["version"] != version or row["status"] not in ("approved", "superseded")):
                continue
            try:
                return self._verified(row, root), row["version"]
            except (OSError, ValueError):
                break
        return None, None

    def approved(self, pack_id, scene_id, root: Path, version=None) -> Path | None:
        with _LOCK:
            return self._active(pack_id, scene_id, root, version)[0]

    def version(self, pack_id, scene_id, root: Path) -> int | None:
        with _LOCK:
            return self._active(pack_id, scene_id, root, None)[1]
