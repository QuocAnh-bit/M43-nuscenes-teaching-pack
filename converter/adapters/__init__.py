"""Multi-dataset adapter registry for M43 Studio.

Pluggable sources:
  1. `nuscenes`: nuScenes-mini / v1.0-trainval (1-cam or 6-cam + full GT).
  2. `kitti`: KITTI 3D Object Detection (`velodyne/*.bin`, `image_2/*.png`, `label_2/*.txt`, `calib/*.txt`).
  3. `custom_pcd`: Raw LiDAR `.pcd`/`.bin` + optional `images/` folder (unlabeled private data for Consensus GT).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class AdapterInfo:
    id: str
    name: str
    description: str
    has_gt: bool
    default_path: str
    supported_modes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "has_gt": self.has_gt,
            "default_path": self.default_path,
            "supported_modes": self.supported_modes,
        }


from converter.adapters.kitti_adapter import build_kitti_pack, scan_kitti  # noqa: E402
from converter.adapters.custom_pcd_adapter import build_custom_pcd_pack, scan_custom_pcd  # noqa: E402

ADAPTER_CATALOG: list[AdapterInfo] = [
    AdapterInfo(
        id="nuscenes",
        name="nuScenes (mini / trainval)",
        description="Bộ dữ liệu chuẩn xe tự hành 6 camera 360° + LiDAR 32 tia + đầy đủ Ground Truth & Tracking.",
        has_gt=True,
        default_path="./data/nuScenes-mini",
        supported_modes=["1-cam", "6-cam"],
    ),
    AdapterInfo(
        id="kitti",
        name="KITTI 3D Object Detection",
        description="Cắm trực tiếp thư mục KITTI (`velodyne/*.bin`, `image_2/*.png`, `label_2/*.txt`, `calib/*.txt`) sang Datumaro 3D 1.0.",
        has_gt=True,
        default_path="./data/kitti",
        supported_modes=["1-cam"],
    ),
    AdapterInfo(
        id="custom_pcd",
        name="Dữ liệu LiDAR riêng / ROS2 (.pcd / .bin)",
        description="Thư mục mây điểm `.pcd`/`.bin` + ảnh camera tự quay (chưa có nhãn GT) để giao 2 người vẽ QA chéo & tạo Consensus GT.",
        has_gt=False,
        default_path="./data/custom_raw",
        supported_modes=["student-only"],
    ),
]


def list_adapters() -> list[dict[str, Any]]:
    return [a.to_dict() for a in ADAPTER_CATALOG]


__all__ = [
    "AdapterInfo",
    "ADAPTER_CATALOG",
    "list_adapters",
    "scan_kitti",
    "build_kitti_pack",
    "scan_custom_pcd",
    "build_custom_pcd_pack",
]
