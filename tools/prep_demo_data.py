#!/usr/bin/env python3
"""Generate a complete, realistic Demo Test Kit in `data_pack/demo_kit/` (in ~2s)
so ANY teammate can immediately demo M43 Studio v2 to the Mentor/Committee:
  - HocVien_A_Gioi.zip      (~96.7/100 -> Dat Chung Chi)
  - HocVien_B_ChepBai.zip   (identical to A -> triggers Red Plagiarism Alert live!)
  - HocVien_C_CanSua.zip    (~74-80/100 -> rich mistakes for Visual Diff 6-Cam & Cross-QA)
  - NguoiA_DocLap.zip       (Annotator A for Branch 2 Cross-QA & Consensus GT)
  - NguoiB_DocLap.zip       (Annotator B for Branch 2 Cross-QA & Consensus GT)
"""
from __future__ import annotations

import json
import random
import shutil
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "data_pack" / "demo_kit"


def _find_teacher_json() -> Path:
    cands = [
        REPO_ROOT / "data_pack" / "packs" / "Demo_6Cam_Full" / "teacher" / "scene_01_easy" / "annotations" / "default.json",
        REPO_ROOT / "data_pack" / "teacher" / "scene_01_easy" / "annotations" / "default.json",
    ]
    for c in cands:
        if c.is_file():
            return c
    raise FileNotFoundError(
        "Không thấy đáp án teacher scene_01_easy! Hãy build bộ đề trước "
        "(python converter/build_pack.py --config converter/config.yaml)."
    )


def _perturb_and_zip(
    base_data: dict,
    out_zip: Path,
    seed: int,
    xy_jit: float,
    yaw_jit: float,
    drop_every: int,
    bad_every: int,
    cls_err_every: int,
) -> None:
    rng = random.Random(seed)
    data = json.loads(json.dumps(base_data))
    labels = [l["name"] for l in data["categories"]["label"]["labels"]]
    car_id = labels.index("car") if "car" in labels else 0
    idx = 0
    out_items = []
    for item in data["items"]:
        anns = []
        for a in item.get("annotations", []):
            if a.get("type") != "cuboid_3d":
                continue
            idx += 1
            if drop_every and (idx % drop_every == 0):
                continue
            b = json.loads(json.dumps(a))
            b["position"][0] += rng.uniform(-xy_jit, xy_jit)
            b["position"][1] += rng.uniform(-xy_jit, xy_jit)
            b["position"][2] += rng.uniform(-0.04, 0.04)
            b["rotation"][2] += rng.uniform(-yaw_jit, yaw_jit)
            if bad_every and (idx % bad_every == 0):
                b["position"][0] += rng.choice([-0.65, 0.65])
                b["rotation"][2] += rng.choice([-0.55, 0.55])
            if cls_err_every and (idx % cls_err_every == 0):
                b["label_id"] = car_id
            anns.append(b)
        out_items.append({"id": item["id"], "annotations": anns})
    data["items"] = out_items
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("annotations/default.json", json.dumps(data, ensure_ascii=False))


def main() -> int:
    tea_json = _find_teacher_json()
    base_data = json.loads(tea_json.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    f_a = OUT_DIR / "HocVien_A_Gioi.zip"
    f_b = OUT_DIR / "HocVien_B_ChepBai.zip"
    f_c = OUT_DIR / "HocVien_C_CanSua.zip"
    f_qa_a = OUT_DIR / "NguoiA_DocLap.zip"
    f_qa_b = OUT_DIR / "NguoiB_DocLap.zip"

    # 1. HocVien A (~96/100 -> Dat Chung Chi)
    _perturb_and_zip(base_data, f_a, seed=43, xy_jit=0.14, yaw_jit=0.07, drop_every=27, bad_every=19, cls_err_every=31)
    # 2. HocVien B (copy of A -> triggers Plagiarism Alert >99.5%)
    shutil.copy2(f_a, f_b)
    # 3. HocVien C (~75-82/100 -> clear errors for Visual Diff 6-Cam)
    _perturb_and_zip(base_data, f_c, seed=99, xy_jit=0.28, yaw_jit=0.18, drop_every=9, bad_every=6, cls_err_every=11)
    # 4. Cross-QA Annotator A & Annotator B (independent noise for Consensus GT)
    _perturb_and_zip(base_data, f_qa_a, seed=101, xy_jit=0.12, yaw_jit=0.06, drop_every=25, bad_every=23, cls_err_every=41)
    _perturb_and_zip(base_data, f_qa_b, seed=202, xy_jit=0.15, yaw_jit=0.08, drop_every=21, bad_every=17, cls_err_every=29)

    print(f"[PASS DEMO KIT] Đã tạo đủ 5 file test demo tại: {OUT_DIR}")
    for p in (f_a, f_b, f_c, f_qa_a, f_qa_b):
        print(f"  - {p.name} ({p.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
