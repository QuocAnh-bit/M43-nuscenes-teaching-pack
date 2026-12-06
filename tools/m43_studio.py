#!/usr/bin/env python3
"""M43 Studio — Real local web application to run & use the M43 3D Teaching Pack pipeline.

Zero external web dependencies (uses Python stdlib http.server).
Capabilities:
  1. Run `converter/build_pack.py` (1-cam or 6-cam --multi-cam, with/without verify_gt) & `--audit-packs`.
  2. Upload a real student CVAT export `.zip` and run `converter/grade_student.py` live, returning rubric scores & reports.
  3. Inspect real synced `CAM_FRONT` images side-by-side with interactive BEV 3D GT cuboids & track trails.
  4. Run `converter/grade_student.py --self-test` / 22-test suite & open Demo Slides.

Usage:
  python tools/m43_studio.py            # Starts on http://127.0.0.1:8765
  python tools/m43_studio.py --port 8765 --no-browser
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import subprocess
import sys
import tempfile
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from tools.cvat_client import CVATClient

DATA_PACK = REPO_ROOT / "data_pack"
GRADING_OUT = DATA_PACK / "grading_runs"
LABELS_JSON = REPO_ROOT / "instructions" / "data" / "label.json"


def _run_py(args: list[str], timeout: int = 300) -> dict[str, Any]:
    cmd = [sys.executable, *args]
    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return {
        "cmd": " ".join(args),
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "ok": proc.returncode == 0,
    }


def _load_scene_gt(scene_id: str) -> dict[str, Any]:
    ann_path = DATA_PACK / "teacher" / scene_id / "annotations" / "default.json"
    if not ann_path.exists():
        return {"error": f"Chua co {ann_path}. Hay bam 'Build Pack' o Tab 1 truoc."}
    data = json.loads(ann_path.read_text(encoding="utf-8"))
    labels = [l["name"] for l in data["categories"]["label"]["labels"]]
    img_root = DATA_PACK / "teacher" / scene_id / "related_images" / "default"
    frames = []
    for item in data["items"]:
        fid = item["id"]
        fdir = img_root / fid
        cams = sorted(p.name for p in fdir.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}) if fdir.exists() else []
        boxes = []
        for a in item.get("annotations", []):
            if a.get("type") != "cuboid_3d":
                continue
            pos = [round(v, 2) for v in a["position"]]
            rot = [round(v, 3) for v in a["rotation"]]
            scl = [round(v, 2) for v in a["scale"]]
            tid = (a.get("attributes") or {}).get("track_id", -1)
            boxes.append([labels[a["label_id"]], int(tid), pos[0], pos[1], pos[2], scl[0], scl[1], scl[2], rot[0], rot[1], rot[2]])
        frames.append({"id": fid, "cams": cams, "boxes": boxes})
    return {"scene_id": scene_id, "labels": labels, "frames": frames}


def _status_payload() -> dict[str, Any]:
    summary_p = DATA_PACK / "build_summary.json"
    manifest_p = DATA_PACK / "MANIFEST.json"
    return {
        "repo_root": str(REPO_ROOT),
        "nuscenes_ready": (REPO_ROOT / "data" / "nuScenes-mini" / "v1.0-mini").exists(),
        "build_summary": json.loads(summary_p.read_text(encoding="utf-8")) if summary_p.exists() else None,
        "manifest": json.loads(manifest_p.read_text(encoding="utf-8")) if manifest_p.exists() else None,
        "teacher_zips": sorted(p.name for p in (DATA_PACK / "teacher").glob("*.zip")) if (DATA_PACK / "teacher").exists() else [],
        "student_zips": sorted(p.name for p in (DATA_PACK / "student").glob("*.zip")) if (DATA_PACK / "student").exists() else [],
    }


UI_HTML = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>M43 Studio — Real 3D Teaching Pack Tool</title>
<style>
  :root {
    --bg: #070b14; --panel: #0f1629; --panel2: #16203a; --border: #25345c;
    --text: #e8eef9; --muted: #8ea1c4; --cyan: #38bdf8; --green: #34d399;
    --amber: #fbbf24; --red: #f87171; --purple: #a78bfa;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: 'Segoe UI', system-ui, sans-serif; background: var(--bg); color: var(--text); min-height: 100vh; }
  header {
    background: linear-gradient(90deg, #0b1224, #121d38); border-bottom: 1px solid var(--border);
    padding: 14px 26px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .logo { width: 38px; height: 38px; border-radius: 10px; background: linear-gradient(135deg, var(--cyan), var(--green)); display: grid; place-items: center; font-weight: 900; color: #060913; }
  .brand h1 { font-size: 18px; font-weight: 800; }
  .brand p { font-size: 12px; color: var(--muted); }
  .pill { font-size: 12px; font-weight: 700; padding: 5px 11px; border-radius: 999px; background: rgba(52,211,153,0.15); color: var(--green); border: 1px solid rgba(52,211,153,0.4); }
  nav.tabs { display: flex; gap: 6px; padding: 10px 26px; background: #0a1020; border-bottom: 1px solid var(--border); overflow-x: auto; }
  .tab-btn { background: transparent; color: var(--muted); border: 1px solid transparent; padding: 8px 16px; border-radius: 10px; cursor: pointer; font-weight: 700; font-size: 13.5px; }
  .tab-btn.active { background: rgba(56,189,248,0.16); color: var(--cyan); border-color: rgba(56,189,248,0.45); }
  main { padding: 20px 26px 40px; max-width: 1460px; margin: 0 auto; }
  .pane { display: none; } .pane.active { display: block; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
  @media (max-width: 980px) { .grid2, .grid3 { grid-template-columns: 1fr; } }
  .card { background: var(--panel); border: 1px solid var(--border); border-radius: 14px; padding: 18px 20px; margin-bottom: 16px; }
  .card h2 { font-size: 17px; margin-bottom: 10px; color: #f8fafc; }
  .card h3 { font-size: 14.5px; margin-bottom: 8px; color: var(--cyan); }
  .muted { color: var(--muted); font-size: 13px; }
  .btn { background: var(--panel2); color: var(--text); border: 1px solid var(--border); padding: 8px 15px; border-radius: 8px; cursor: pointer; font-weight: 700; font-size: 13px; }
  .btn:hover { border-color: var(--cyan); color: var(--cyan); }
  .btn.primary { background: linear-gradient(135deg, #0284c7, #2563eb); border-color: #38bdf8; color: #fff; }
  .btn.green { background: linear-gradient(135deg, #059669, #10b981); border-color: #34d399; color: #04130d; }
  .btn:disabled { opacity: 0.5; cursor: wait; }
  .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 12px; }
  select, input[type=file] { background: var(--panel2); color: var(--text); border: 1px solid var(--border); border-radius: 8px; padding: 7px 10px; font-size: 13px; }
  pre.term {
    background: #050811; border: 1px solid var(--border); border-radius: 10px; padding: 12px;
    color: #a5f3fc; font-family: Consolas, monospace; font-size: 12.5px; max-height: 320px; overflow: auto; white-space: pre-wrap;
  }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }
  th { background: var(--panel2); color: var(--cyan); }
  canvas#bev { width: 100%; aspect-ratio: 1/1; max-height: 540px; background: radial-gradient(circle at center, #0d1830, #050811 75%); border: 1px solid var(--border); border-radius: 12px; cursor: crosshair; display: block; }
  .cam-img { width: 100%; border-radius: 10px; border: 1px solid var(--border); background: #050811; }
  .dot { width: 10px; height: 10px; border-radius: 3px; display: inline-block; margin-right: 4px; }
  .score-big { font-size: 40px; font-weight: 900; color: var(--green); }
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="logo">M43</div>
    <div>
      <h1>M43 Studio — Công Cụ Chạy Thật Pipeline &amp; Chấm Bài 3D</h1>
      <p id="repoInfo">Đang kết nối máy chủ cục bộ...</p>
    </div>
  </div>
  <div class="row" style="margin:0;">
    <span class="pill" id="nuscStatus">Đang kiểm tra nuScenes-mini...</span>
    <a class="btn" href="/files/docs/M43_Demo_Slides.html" target="_blank" style="text-decoration:none;">📽️ Slide Demo (T27)</a>
  </div>
</header>

<nav class="tabs">
  <button class="tab-btn active" onclick="openTab('t-cvat', this)">🔗 1. Giao Bài &amp; Chấm Trên CVAT Local (1-Click)</button>
  <button class="tab-btn" onclick="openTab('t-build', this)">🏗️ 2. Build &amp; Audit Pack (Chạy Thật)</button>
  <button class="tab-btn" onclick="openTab('t-grade', this)">🎓 3. Chấm Bài Upload ZIP (.zip)</button>
  <button class="tab-btn" onclick="openTab('t-viewer', this)">🛰️ 4. Soi 3D BEV + Ảnh Camera Thật</button>
  <button class="tab-btn" onclick="openTab('t-qa', this)">🧪 5. QA Suite &amp; Tải Gói ZIP</button>
</nav>

<main>
  <!-- TAB 0 (DEFAULT): 1-CLICK CVAT LOCAL -->
  <section id="t-cvat" class="pane active">
    <div class="grid2">
      <div class="card">
        <h2>🔌 Kết nối CVAT Local (<code>http://localhost:8080</code>)</h2>
        <div class="row">
          <input type="text" id="cvatUrl" value="http://localhost:8080" placeholder="CVAT URL" style="flex:1; min-width:190px; background:var(--panel2); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:7px 10px;" />
          <input type="text" id="cvatUser" placeholder="Username CVAT" style="width:150px; background:var(--panel2); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:7px 10px;" />
          <input type="password" id="cvatPass" placeholder="Password" style="width:150px; background:var(--panel2); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:7px 10px;" />
          <button class="btn primary" id="btnCvatConn" onclick="cvatConnect()">🔌 Kết nối</button>
        </div>
        <p class="muted" id="cvatConnMsg" style="margin-bottom:14px;">Nhập tài khoản CVAT local rồi bấm <strong>Kết nối</strong>. (Nếu CVAT chưa bật: chạy <code>docker compose up -d</code> trong thư mục cài CVAT.)</p>

        <h3>🚀 Giao bài 1-Click lên CVAT Local (Tự nạp 6 nhãn + Upload ZIP)</h3>
        <div class="row">
          <select id="cvatScene">
            <option value="scene_01_easy">scene_01_easy (Easy · 39 frames)</option>
            <option value="scene_02_hard">scene_02_hard (Hard · 40 frames)</option>
          </select>
          <input type="text" id="cvatStudentName" placeholder="Tên học viên / Lớp (vd: NguyenVanA)" style="flex:1; min-width:180px; background:var(--panel2); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:7px 10px;" />
        </div>
        <div class="row">
          <button class="btn primary" id="btnAssignStu" onclick="cvatAssignStudent()">🚀 Tạo Task Giao Bài (Student — 0 GT)</button>
          <button class="btn green" id="btnCreateTea" onclick="cvatCreateTeacher()">📘 Tạo Task Đáp Án (Teacher + GT)</button>
        </div>
        <pre class="term" id="cvatLog">Chưa thực hiện thao tác CVAT nào...</pre>
      </div>

      <div class="card">
        <h2>📋 Danh sách Task trên CVAT Local (Bấm mở hoặc Kéo chấm ngay)</h2>
        <div id="cvatTaskTable" class="muted">Kết nối CVAT bên trái để xem danh sách Task &amp; chấm trực tiếp chỉ với 1 click.</div>
        <div id="cvatGradeOut" style="margin-top:12px;"></div>
      </div>
    </div>
  </section>

  <!-- TAB 1: REAL BUILD & AUDIT -->
  <section id="t-build" class="pane">
    <div class="grid2">
      <div class="card">
        <h2>🚀 Chạy Pipeline Build thật (<code>converter/build_pack.py</code>)</h2>
        <div class="row">
          <label><input type="checkbox" id="optMultiCam" /> Bật 6 góc Camera (<code>--multi-cam</code>)</label>
          <label><input type="checkbox" id="optVerify" checked /> Tự động kiểm GT (<code>verify_gt.py</code>)</label>
        </div>
        <div class="row">
          <button class="btn primary" id="btnBuild" onclick="runBuild()">▶ Chạy Build Pack Thật</button>
          <button class="btn green" id="btnAudit" onclick="runAudit()">🔐 Chạy Audit SHA-256 &amp; TC-12</button>
          <button class="btn" onclick="runSelfTest()">⚡ Self-test Config &amp; Anti-GT-Leak</button>
        </div>
        <pre class="term" id="buildLog">Sẵn sàng. Bấm nút bên trên để chạy trực tiếp script Python thật trên máy này...</pre>
      </div>

      <div class="card">
        <h2>📦 Gói dữ liệu hiện có trong <code>data_pack/</code></h2>
        <div id="packTableWrap" class="muted">Đang tải thông tin MANIFEST.json...</div>
      </div>
    </div>
  </section>

  <!-- TAB 2: REAL AUTO-GRADER WITH ZIP UPLOAD -->
  <section id="t-grade" class="pane">
    <div class="grid2">
      <div class="card">
        <h2>📤 Upload bài học viên (.zip Datumaro 3D 1.0) &amp; Chấm thật</h2>
        <p class="muted" style="margin-bottom:12px;">Chọn file <code>.zip</code> học viên export từ CVAT (hoặc file <code>.json</code>), chọn gói đáp án tương ứng và bấm Chấm điểm.</p>
        <div class="row">
          <label style="width:100%; font-size:13px;">File bài làm học viên (.zip / .json):<br/>
            <input type="file" id="studentFile" accept=".zip,.json" style="width:100%; margin-top:4px;" />
          </label>
        </div>
        <div class="row">
          <label>Gói đáp án Teacher:
            <select id="teacherSelect">
              <option value="scene_01_easy_teacher.zip">scene_01_easy_teacher.zip (Scene 1 Easy)</option>
              <option value="scene_02_hard_teacher.zip">scene_02_hard_teacher.zip (Scene 2 Hard)</option>
            </select>
          </label>
          <label><input type="checkbox" id="optOnlyAnn" /> Chỉ chấm các frame học viên đã vẽ (<code>--only-annotated-frames</code>)</label>
        </div>
        <div class="row">
          <button class="btn primary" id="btnGrade" onclick="runRealGrade()">🎓 Chấm Bài Thật Ngay</button>
          <button class="btn" onclick="runGradeTests()">🧪 Chạy 22/22 Test Chấm Bài</button>
        </div>
        <pre class="term" id="gradeLog">Chưa chạy. Upload file .zip bài học viên hoặc bấm "Chạy 22/22 Test Chấm Bài"...</pre>
      </div>

      <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
          <h2>📊 Kết quả chấm điểm thật</h2>
          <div class="score-big" id="realScore">—</div>
        </div>
        <div id="gradeReportWrap" class="muted">Kết quả bảng điểm Rubric, Precision/Recall/F1 theo class và danh sách box cần góp ý sẽ hiện trực tiếp tại đây.</div>
      </div>
    </div>
  </section>

  <!-- TAB 3: LIVE BEV + REAL CAMERA IMAGE -->
  <section id="t-viewer" class="pane">
    <div class="card">
      <div class="row">
        <select id="vScene" onchange="loadScene()">
          <option value="scene_01_easy">scene_01_easy (scene-0061 · 39 frames)</option>
          <option value="scene_02_hard">scene_02_hard (scene-0103 · 40 frames)</option>
        </select>
        <button class="btn primary" id="vPlayBtn" onclick="toggleVPlay()">▶ Phát</button>
        <button class="btn" onclick="vStep(-1)">⏮</button>
        <button class="btn" onclick="vStep(1)">⏭</button>
        <select id="vColor" onchange="drawViewer()">
          <option value="class">Màu theo Class</option>
          <option value="track">Màu theo Track ID</option>
        </select>
        <label style="font-size:13px;"><input type="checkbox" id="vTrails" checked onchange="drawViewer()" /> Quỹ đạo Track</label>
        <span id="vFrameText" style="color:var(--cyan); font-weight:700;">—</span>
        <input type="range" id="vSlider" min="0" max="38" value="0" style="flex:1; min-width:160px;" oninput="vSet(+this.value)" />
      </div>
      <div class="grid2" style="align-items:start;">
        <div>
          <h3>🛰️ Bản đồ BEV 3D GT thật (Click 1 box để soi Euler [rx,ry,rz])</h3>
          <canvas id="bev" width="680" height="680"></canvas>
        </div>
        <div>
          <h3>📷 Ảnh Camera thật đồng bộ theo đúng Frame</h3>
          <div id="camGrid" class="grid2" style="gap:8px; margin-bottom:12px;"></div>
          <div style="background:var(--panel2); padding:12px; border-radius:10px; font-size:13px;" id="vBoxInfo">
            Click vào bất kỳ 3D cuboid nào trên bản đồ BEV bên trái để xem tọa độ LiDAR, kích thước, 3 góc Euler và track_id.
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- TAB 4: DOWNLOADS & QA -->
  <section id="t-qa" class="pane">
    <div class="grid2">
      <div class="card">
        <h2>📥 Tải trực tiếp 4 gói ZIP từ máy cục bộ</h2>
        <div id="dlLinks" class="row"></div>
        <h3 style="margin-top:12px;">Thư mục kiểm thử nhanh</h3>
        <div class="row">
          <button class="btn" onclick="runCmd('/api/run_verify')">✔ Chạy lại verify_gt.py (TC-10)</button>
          <button class="btn" onclick="runCmd('/api/run_grade_tests')">✔ Chạy 22/22 test grade_student.py</button>
        </div>
        <pre class="term" id="qaLog">Sẵn sàng chạy kiểm thử...</pre>
      </div>
      <div class="card">
        <h2>📋 Tóm tắt Build mới nhất (<code>build_summary.json</code>)</h2>
        <pre class="term" id="summaryJson" style="max-height:400px;">Đang tải...</pre>
      </div>
    </div>
  </section>
</main>

<script>
const COLORS = { car:'#38bdf8', truck:'#fbbf24', bus:'#34d399', pedestrian:'#c084fc', motorcycle:'#fb7185', bicycle:'#a3e635' };
function trackCol(t){ return `hsl(${(t*53)%360}, 85%, 62%)`; }

function openTab(id, btn){
  document.querySelectorAll('.pane').forEach(p=>p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b=>b.classList.remove('active'));
  document.getElementById(id).classList.add('active');
  btn.classList.add('active');
  if(id === 't-viewer' && !vData) loadScene();
}

async function refreshStatus(){
  const res = await fetch('/api/status');
  const st = await res.json();
  document.getElementById('repoInfo').textContent = `Repo: ${st.repo_root}`;
  const ns = document.getElementById('nuscStatus');
  ns.textContent = st.nuscenes_ready ? '✔ nuScenes-mini sẵn sàng' : '⚠ Chưa có data/nuScenes-mini';
  ns.style.color = st.nuscenes_ready ? 'var(--green)' : 'var(--amber)';

  if(st.manifest && st.manifest.packs){
    document.getElementById('packTableWrap').innerHTML = `<table>
      <thead><tr><th>Gói ZIP</th><th>Frames / Ảnh</th><th>Size</th><th>SHA-256</th><th>Tải</th></tr></thead>
      <tbody>${st.manifest.packs.map(p=>`<tr>
        <td><code>${p.scene_id}_${p.role}.zip</code></td>
        <td>${p.pcd_count} / ${p.image_count}</td>
        <td>${p.size_mb} MB</td>
        <td><code>${p.sha256.slice(0,10)}...</code></td>
        <td><a class="btn" style="padding:3px 8px; text-decoration:none;" href="/files/${p.file.replace(/\\/g,'/')}" download>⬇</a></td>
      </tr>`).join('')}</tbody></table>`;
  } else {
    document.getElementById('packTableWrap').textContent = 'Chưa có MANIFEST.json. Hãy bấm "Chạy Build Pack Thật" hoặc "Chạy Audit SHA-256 & TC-12".';
  }
  document.getElementById('summaryJson').textContent = st.build_summary ? JSON.stringify(st.build_summary, null, 2) : 'Chưa có build_summary.json';
  const dl = [];
  for(const z of st.student_zips) dl.push(`<a class="btn" style="text-decoration:none;" href="/files/data_pack/student/${z}" download>⬇ ${z}</a>`);
  for(const z of st.teacher_zips) dl.push(`<a class="btn green" style="text-decoration:none;" href="/files/data_pack/teacher/${z}" download>⬇ ${z}</a>`);
  document.getElementById('dlLinks').innerHTML = dl.join('') || '<span class="muted">Chưa có file ZIP nào.</span>';
}

async function postAction(url, body, logElId, btnId){
  const log = document.getElementById(logElId);
  const btn = btnId ? document.getElementById(btnId) : null;
  if(btn) btn.disabled = true;
  let sec = 0;
  log.textContent = '⏳ Đang chạy lệnh Python thật trên máy (0s)... vui lòng chờ (~13–30s)...';
  const timer = setInterval(() => {
    sec += 1;
    log.textContent = `⏳ Đang chạy lệnh Python thật trên máy (${sec}s)... vui lòng chờ (~13–30s)...`;
  }, 1000);
  try {
    const res = await fetch(url, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body||{}) });
    const d = await res.json();
    clearInterval(timer);
    log.textContent = `$ python ${d.cmd}\n[exit=${d.returncode}] (${sec}s)\n\n${d.stdout || ''}${d.stderr ? '\n--- STDERR ---\n' + d.stderr : ''}`;
    await refreshStatus();
  } catch(e) {
    clearInterval(timer);
    log.textContent = 'Lỗi kết nối: ' + e;
  } finally {
    clearInterval(timer);
    if(btn) btn.disabled = false;
  }
}

function runBuild(){
  postAction('/api/build', {
    multi_cam: document.getElementById('optMultiCam').checked,
    verify: document.getElementById('optVerify').checked
  }, 'buildLog', 'btnBuild');
}
function runAudit(){ postAction('/api/audit', {}, 'buildLog', 'btnAudit'); }
function runSelfTest(){ postAction('/api/selftest', {}, 'buildLog', null); }
function runGradeTests(){ postAction('/api/run_grade_tests', {}, 'gradeLog', null); }
function runCmd(url){ postAction(url, {}, 'qaLog', null); }

async function runRealGrade(){
  const f = document.getElementById('studentFile').files[0];
  if(!f){ alert('Hãy chọn file .zip hoặc .json bài làm của học viên trước!'); return; }
  const btn = document.getElementById('btnGrade');
  const log = document.getElementById('gradeLog');
  btn.disabled = true;
  log.textContent = '⏳ Đang upload và chấm bài thật bằng converter/grade_student.py...';
  try {
    const fd = new FormData();
    fd.append('student_file', f);
    fd.append('teacher_zip', document.getElementById('teacherSelect').value);
    fd.append('only_annotated', document.getElementById('optOnlyAnn').checked ? '1' : '0');
    const res = await fetch('/api/grade', { method:'POST', body: fd });
    const d = await res.json();
    log.textContent = `[exit=${d.returncode}]\n${d.stdout || ''}${d.stderr || ''}`;
    if(d.report_json){
      const r = d.report_json;
      const sc = r.score?.total ?? r.score_100 ?? '—';
      document.getElementById('realScore').textContent = typeof sc === 'number' ? `${sc.toFixed(1)} / 100` : sc;
      let html = '';
      if(d.md_url) html += `<div class="row"><a class="btn green" href="${d.md_url}" download style="text-decoration:none;">⬇ Tải grading_report.md</a><a class="btn" href="${d.json_url}" download style="text-decoration:none;">⬇ Tải grading_report.json</a></div>`;
      html += `<pre class="term" style="max-height:420px;">${(d.report_md || JSON.stringify(r, null, 2)).replace(/</g,'&lt;')}</pre>`;
      document.getElementById('gradeReportWrap').innerHTML = html;
    }
  } catch(e) {
    log.textContent = 'Lỗi chấm bài: ' + e;
  } finally {
    btn.disabled = false;
  }
}

// --- TAB 3: LIVE VIEWER ---
let vData = null, vIdx = 0, vPlaying = false, vTimer = null, vSelTrack = null, vRendered = [];
async function loadScene(){
  const sid = document.getElementById('vScene').value;
  const res = await fetch('/api/scene?id=' + encodeURIComponent(sid));
  vData = await res.json();
  if(vData.error){ alert(vData.error); return; }
  vIdx = 0; vSelTrack = null;
  const sl = document.getElementById('vSlider');
  sl.max = vData.frames.length - 1; sl.value = 0;
  drawViewer();
}
function vSet(i){ if(!vData) return; vIdx = Math.max(0, Math.min(vData.frames.length-1, i)); document.getElementById('vSlider').value = vIdx; drawViewer(); }
function vStep(d){ if(!vData) return; vSet((vIdx + d + vData.frames.length) % vData.frames.length); }
function toggleVPlay(){
  vPlaying = !vPlaying;
  document.getElementById('vPlayBtn').textContent = vPlaying ? '⏸ Dừng' : '▶ Phát';
  if(vPlaying) vTimer = setInterval(()=>vStep(1), 320); else clearInterval(vTimer);
}
function w2c(x, y, W, H){ return [W/2 + (x/58)*(W/2-22), H/2 - (y/58)*(H/2-22)]; }

function drawViewer(){
  if(!vData || !vData.frames) return;
  const fr = vData.frames[vIdx];
  const sid = vData.scene_id;
  document.getElementById('vFrameText').textContent = `${fr.id} (${vIdx+1}/${vData.frames.length}) · ${fr.boxes.length} boxes`;

  // Render real synced camera images
  const cg = document.getElementById('camGrid');
  cg.style.gridTemplateColumns = fr.cams.length > 1 ? '1fr 1fr 1fr' : '1fr';
  cg.innerHTML = fr.cams.map(c => `<div><img class="cam-img" src="/files/data_pack/teacher/${sid}/related_images/default/${fr.id}/${c}" /><div class="muted" style="text-align:center; font-size:11px;">${c}</div></div>`).join('');

  // Render BEV canvas
  const cv = document.getElementById('bev'), ctx = cv.getContext('2d'), W = cv.width, H = cv.height;
  const mode = document.getElementById('vColor').value;
  ctx.clearRect(0,0,W,H);
  ctx.strokeStyle = 'rgba(56,189,248,0.14)';
  for(const r of [15,30,45,58]){ const px = (r/58)*(W/2-22); ctx.beginPath(); ctx.arc(W/2,H/2,px,0,Math.PI*2); ctx.stroke(); }
  ctx.fillStyle = '#fff'; ctx.fillRect(W/2-4, H/2-9, 8, 18);

  if(document.getElementById('vTrails').checked){
    const tm = {};
    for(let f=Math.max(0,vIdx-8); f<=vIdx; f++){
      for(const b of vData.frames[f].boxes){ (tm[b[1]] = tm[b[1]] || []).push([b[2],b[3],b[0]]); }
    }
    for(const [tid, pts] of Object.entries(tm)){
      if(pts.length < 2) continue;
      ctx.strokeStyle = mode==='track' ? trackCol(+tid) : (COLORS[pts[0][2]] || '#38bdf8');
      ctx.globalAlpha = (+tid === vSelTrack) ? 0.95 : 0.35;
      ctx.lineWidth = (+tid === vSelTrack) ? 3 : 1.5;
      ctx.beginPath();
      pts.forEach((p,i)=>{ const [px,py]=w2c(p[0],p[1],W,H); if(i===0) ctx.moveTo(px,py); else ctx.lineTo(px,py); });
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  vRendered = [];
  const scPx = (W/2-22)/58;
  for(const b of fr.boxes){
    const [cls,tid,x,y,z,l,w,h,rx,ry,rz] = b;
    const [cx,cy] = w2c(x,y,W,H);
    const col = mode==='track' ? trackCol(tid) : (COLORS[cls] || '#38bdf8');
    const sel = tid === vSelTrack;
    ctx.save(); ctx.translate(cx,cy); ctx.rotate(-rz);
    const bw = Math.max(6, l*scPx), bh = Math.max(4, w*scPx);
    ctx.fillStyle = col; ctx.globalAlpha = sel ? 0.45 : 0.22; ctx.fillRect(-bw/2,-bh/2,bw,bh);
    ctx.globalAlpha = 1; ctx.strokeStyle = sel ? '#fff' : col; ctx.lineWidth = sel ? 2.6 : 1.6; ctx.strokeRect(-bw/2,-bh/2,bw,bh);
    ctx.beginPath(); ctx.moveTo(0,0); ctx.lineTo(bw/2+6,0); ctx.stroke();
    ctx.restore();
    if(sel || cls==='truck' || cls==='bus'){ ctx.fillStyle='#f8fafc'; ctx.font='bold 11px Consolas'; ctx.fillText(`${cls}#${tid}`, cx+5, cy-5); }
    vRendered.push({cx,cy,r:Math.max(12,Math.hypot(bw,bh)/2),b});
  }
}

document.getElementById('bev').addEventListener('click', e => {
  const rect = e.target.getBoundingClientRect();
  const mx = (e.clientX-rect.left)*(e.target.width/rect.width);
  const my = (e.clientY-rect.top)*(e.target.height/rect.height);
  let best = null, bd = 999;
  for(const it of vRendered){ const d = Math.hypot(mx-it.cx, my-it.cy); if(d < it.r+8 && d < bd){ best = it; bd = d; } }
  if(!best) return;
  const [cls,tid,x,y,z,l,w,h,rx,ry,rz] = best.b;
  vSelTrack = tid;
  document.getElementById('vBoxInfo').innerHTML = `<strong>${cls} #${tid}</strong> | Tâm: <code>(${x}, ${y}, ${z})m</code> | Kích thước: <code>${l}×${w}×${h}m</code> | Euler: <code>[${rx}, ${ry}, ${rz}]</code> (Yaw ${(rz*180/Math.PI).toFixed(1)}°)`;
  drawViewer();
});

refreshStatus();

// --- TAB 0: CVAT LOCAL 1-CLICK ---
function cvatCreds(){
  return {
    base_url: document.getElementById('cvatUrl').value.trim(),
    username: document.getElementById('cvatUser').value.trim(),
    password: document.getElementById('cvatPass').value
  };
}
function renderCvatTasks(tasks){
  if(!tasks || !tasks.length){
    document.getElementById('cvatTaskTable').innerHTML = '<span class="muted">Chưa có Task nào trên CVAT local.</span>';
    return;
  }
  document.getElementById('cvatTaskTable').innerHTML = `<table>
    <thead><tr><th>ID</th><th>Tên Task</th><th>Frames</th><th>Thao tác nhanh</th></tr></thead>
    <tbody>${tasks.map(t=>`<tr>
      <td><strong>#${t.id}</strong></td>
      <td>${t.name}</td>
      <td>${t.size}</td>
      <td style="white-space:nowrap;">
        <a class="btn" style="padding:4px 9px; text-decoration:none;" href="${t.url}" target="_blank">🔗 Mở CVAT</a>
        <button class="btn green" style="padding:4px 9px;" onclick="cvatGradeTask(${t.id}, '${t.name.replace(/'/g,'')}')">🎓 Chấm bài này</button>
      </td>
    </tr>`).join('')}</tbody></table>`;
}
async function cvatConnect(){
  const log = document.getElementById('cvatLog');
  const msg = document.getElementById('cvatConnMsg');
  const btn = document.getElementById('btnCvatConn');
  btn.disabled = true;
  log.textContent = '⏳ Đang đăng nhập & lấy danh sách Task từ CVAT local...';
  try {
    const res = await fetch('/api/cvat/connect', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(cvatCreds()) });
    const d = await res.json();
    if(d.ok){
      msg.innerHTML = `<span style="color:var(--green); font-weight:700;">✔ Đã kết nối CVAT (${d.base_url}) với tài khoản ${d.username} — tìm thấy ${d.tasks.length} Task.</span>`;
      log.textContent = `✔ Kết nối CVAT thành công (${d.tasks.length} Task). Sẵn sàng giao bài / tạo đáp án / chấm tự động!`;
      renderCvatTasks(d.tasks);
    } else {
      msg.innerHTML = `<span style="color:var(--red);">✘ ${d.error}</span>`;
      log.textContent = '✘ Lỗi kết nối: ' + d.error;
    }
  } finally { btn.disabled = false; }
}
async function cvatAssignStudent(){
  const btn = document.getElementById('btnAssignStu');
  const log = document.getElementById('cvatLog');
  btn.disabled = true;
  log.textContent = '⏳ Đang tạo Task Student (6 nhãn chuẩn + upload *_student.zip lên CVAT)...';
  try {
    const payload = Object.assign(cvatCreds(), {
      scene_id: document.getElementById('cvatScene').value,
      student_name: document.getElementById('cvatStudentName').value.trim() || 'HocVien'
    });
    const res = await fetch('/api/cvat/assign_student', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    if(d.ok){
      log.textContent = `✔ ĐÃ GIAO BÀI THÀNH CÔNG!\n• Task #${d.task_id}: ${d.task_name}\n• Link gửi học viên: ${d.url}\n• Đã nạp đủ 6 nhãn chuẩn + upload ${d.zip_name} (0 GT leak).`;
      if(d.tasks) renderCvatTasks(d.tasks);
    } else {
      log.textContent = '✘ Lỗi giao bài: ' + d.error;
    }
  } finally { btn.disabled = false; }
}
async function cvatCreateTeacher(){
  const btn = document.getElementById('btnCreateTea');
  const log = document.getElementById('cvatLog');
  btn.disabled = true;
  log.textContent = '⏳ Đang tạo Task Đáp Án Teacher (6 nhãn + upload student.zip + import Datumaro 3D teacher.zip)...';
  try {
    const payload = Object.assign(cvatCreds(), { scene_id: document.getElementById('cvatScene').value });
    const res = await fetch('/api/cvat/create_teacher', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    if(d.ok){
      log.textContent = `✔ ĐÃ TẠO TASK ĐÁP ÁN THÀNH CÔNG!\n• Task #${d.task_id}: ${d.task_name}\n• Link mở đáp án: ${d.url}\n• Đã import đầy đủ GT Datumaro 3D 1.0 (${d.teacher_zip}).`;
      if(d.tasks) renderCvatTasks(d.tasks);
    } else {
      log.textContent = '✘ Lỗi tạo Task đáp án: ' + d.error;
    }
  } finally { btn.disabled = false; }
}
async function cvatGradeTask(taskId, taskName){
  const log = document.getElementById('cvatLog');
  const out = document.getElementById('cvatGradeOut');
  log.textContent = `⏳ Đang kéo bài Task #${taskId} (${taskName}) từ CVAT & chấm tự động bằng grade_student.py...`;
  const sceneId = (taskName.toLowerCase().includes('02') || taskName.toLowerCase().includes('hard')) ? 'scene_02_hard' : document.getElementById('cvatScene').value;
  const payload = Object.assign(cvatCreds(), { task_id: taskId, scene_id: sceneId });
  const res = await fetch('/api/cvat/grade_task', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
  const d = await res.json();
  if(d.ok){
    log.textContent = `✔ ĐÃ CHẤM XONG TASK #${taskId}!\n${d.stdout || ''}`;
    out.innerHTML = `<div class="row"><a class="btn green" href="${d.md_url}" download style="text-decoration:none;">⬇ Tải grading_report.md</a><a class="btn" href="${d.json_url}" download style="text-decoration:none;">⬇ Tải grading_report.json</a></div><pre class="term" style="max-height:320px;">${(d.report_md || '').replace(/</g,'&lt;')}</pre>`;
  } else {
    log.textContent = '✘ Lỗi kéo/chấm bài: ' + (d.error || d.stderr);
  }
}
</script>
</body>
</html>
"""


class M43Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return  # keep terminal clean

    def _send_json(self, obj: Any, status: int = 200) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, html: str) -> None:
        raw = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self._send_html(UI_HTML)
            return
        if parsed.path == "/api/status":
            self._send_json(_status_payload())
            return
        if parsed.path == "/api/scene":
            qs = parse_qs(parsed.query)
            sid = qs.get("id", ["scene_01_easy"])[0]
            self._send_json(_load_scene_gt(sid))
            return
        if parsed.path.startswith("/files/"):
            rel = parsed.path[len("/files/"):]
            target = (REPO_ROOT / rel).resolve()
            if not str(target).startswith(str(REPO_ROOT.resolve())) or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            ctype, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/grade":
            self._handle_grade_upload()
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}

        if parsed.path == "/api/build":
            args = ["converter/build_pack.py"]
            if body.get("multi_cam"):
                args.append("--multi-cam")
            if not body.get("verify", True):
                args.append("--no-verify")
            res = _run_py(args)
            if res["ok"]:
                aud = _run_py(["converter/build_pack.py", "--audit-packs"])
                res["stdout"] = (res["stdout"] or "") + "\n" + (aud["stdout"] or "")
                res["stderr"] = (res["stderr"] or "") + (aud["stderr"] or "")
            self._send_json(res)
            return
        if parsed.path == "/api/audit":
            self._send_json(_run_py(["converter/build_pack.py", "--audit-packs"]))
            return
        if parsed.path == "/api/selftest":
            self._send_json(_run_py(["converter/build_pack.py", "--check-config", "--test-packaging"]))
            return
        if parsed.path == "/api/run_verify":
            self._send_json(_run_py(["converter/verify_gt.py", "--config", "converter/config.yaml"]))
            return
        if parsed.path == "/api/run_grade_tests":
            self._send_json(_run_py(["qa/t32_grade_student/test_grade_student.py", "--packs", "data_pack/teacher"]))
            return
        if parsed.path.startswith("/api/cvat/"):
            self._handle_cvat_api(parsed.path, body)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Unknown API endpoint")

    def _handle_cvat_api(self, path: str, body: dict[str, Any]) -> None:
        try:
            client = CVATClient(
                base_url=str(body.get("base_url", "http://localhost:8080")),
                username=str(body.get("username", "")),
                password=str(body.get("password", "")),
            )
            client.login()

            if path == "/api/cvat/connect":
                self._send_json({"ok": True, "base_url": client.base_url, "username": client.username, "tasks": client.list_tasks()})
                return

            labels = json.loads(LABELS_JSON.read_text(encoding="utf-8"))
            scene_id = str(body.get("scene_id", "scene_01_easy"))
            stu_zip = DATA_PACK / "student" / f"{scene_id}_student.zip"
            tea_zip = DATA_PACK / "teacher" / f"{scene_id}_teacher.zip"

            if path == "/api/cvat/assign_student":
                if not stu_zip.exists():
                    raise FileNotFoundError(f"Khong thay {stu_zip}. Hay chay Build Pack o Tab 2 truoc.")
                stu_name = str(body.get("student_name", "HocVien")).strip() or "HocVien"
                tname = f"M43-{scene_id}-{stu_name}"
                task = client.create_task(tname, labels)
                tid = int(task["id"])
                up = client.upload_student_zip(tid, stu_zip)
                self._send_json(
                    {
                        "ok": True,
                        "task_id": tid,
                        "task_name": tname,
                        "zip_name": stu_zip.name,
                        "url": up["url"],
                        "tasks": client.list_tasks(),
                    }
                )
                return

            if path == "/api/cvat/create_teacher":
                if not stu_zip.exists() or not tea_zip.exists():
                    raise FileNotFoundError("Chua co du student/teacher ZIP trong data_pack/. Hay chay Build Pack o Tab 2 truoc.")
                tname = f"M43-ANSWER-{scene_id}"
                task = client.create_task(tname, labels)
                tid = int(task["id"])
                up = client.upload_student_zip(tid, stu_zip)
                client.upload_teacher_annotations(tid, tea_zip, fmt="Datumaro 3D 1.0")
                self._send_json(
                    {
                        "ok": True,
                        "task_id": tid,
                        "task_name": tname,
                        "teacher_zip": tea_zip.name,
                        "url": up["url"],
                        "tasks": client.list_tasks(),
                    }
                )
                return

            if path == "/api/cvat/grade_task":
                tid = int(body["task_id"])
                if not tea_zip.exists():
                    raise FileNotFoundError(f"Khong thay {tea_zip}.")
                GRADING_OUT.mkdir(parents=True, exist_ok=True)
                run_dir = Path(tempfile.mkdtemp(prefix=f"cvat_task_{tid}_", dir=str(GRADING_OUT)))
                exported_zip = client.export_task_annotations(tid, run_dir / f"cvat_task_{tid}_export.zip")
                res = _run_py(
                    [
                        "converter/grade_student.py",
                        "--student", str(exported_zip),
                        "--teacher", str(tea_zip),
                        "--out-dir", str(run_dir),
                    ]
                )
                rep_md = run_dir / "grading_report.md"
                rep_json = run_dir / "grading_report.json"
                if rep_md.exists():
                    res["report_md"] = rep_md.read_text(encoding="utf-8")
                    res["md_url"] = f"/files/{rep_md.relative_to(REPO_ROOT).as_posix()}"
                if rep_json.exists():
                    res["report_json"] = json.loads(rep_json.read_text(encoding="utf-8"))
                    res["json_url"] = f"/files/{rep_json.relative_to(REPO_ROOT).as_posix()}"
                self._send_json(res)
                return

            self._send_json({"ok": False, "error": f"Unknown CVAT endpoint: {path}"}, 404)
        except Exception as exc:
            self._send_json({"ok": False, "error": str(exc)}, 200)

    def _handle_grade_upload(self) -> None:
        ctype = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in ctype:
            self._send_json({"ok": False, "returncode": 1, "stderr": "Expected multipart/form-data"}, 400)
            return
        # Parse multipart safely without relying on removed cgi in Python 3.13+
        boundary = ctype.split("boundary=")[-1].strip().strip('"').encode("utf-8")
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        parts = raw.split(b"--" + boundary)
        fields: dict[str, str] = {}
        file_name = "student_upload.zip"
        file_bytes = b""
        for part in parts:
            if b"\r\n\r\n" not in part:
                continue
            head_raw, content = part.split(b"\r\n\r\n", 1)
            if content.endswith(b"\r\n"):
                content = content[:-2]
            head = head_raw.decode("utf-8", errors="replace")
            if 'name="student_file"' in head:
                if 'filename="' in head:
                    file_name = Path(head.split('filename="', 1)[1].split('"', 1)[0]).name or file_name
                file_bytes = content
            elif 'name="teacher_zip"' in head:
                fields["teacher_zip"] = content.decode("utf-8", errors="replace").strip()
            elif 'name="only_annotated"' in head:
                fields["only_annotated"] = content.decode("utf-8", errors="replace").strip()

        if not file_bytes:
            self._send_json({"ok": False, "returncode": 1, "stderr": "No student file uploaded"}, 400)
            return

        GRADING_OUT.mkdir(parents=True, exist_ok=True)
        run_dir = Path(tempfile.mkdtemp(prefix="run_", dir=str(GRADING_OUT)))
        stu_path = run_dir / file_name
        stu_path.write_bytes(file_bytes)
        teacher_zip = DATA_PACK / "teacher" / Path(fields.get("teacher_zip", "scene_01_easy_teacher.zip")).name

        args = [
            "converter/grade_student.py",
            "--student", str(stu_path),
            "--teacher", str(teacher_zip),
            "--out-dir", str(run_dir),
        ]
        if fields.get("only_annotated") == "1":
            args.append("--only-annotated-frames")

        res = _run_py(args)
        rep_json_p = run_dir / "grading_report.json"
        rep_md_p = run_dir / "grading_report.md"
        if rep_json_p.exists():
            res["report_json"] = json.loads(rep_json_p.read_text(encoding="utf-8"))
            res["json_url"] = f"/files/{rep_json_p.relative_to(REPO_ROOT).as_posix()}"
        if rep_md_p.exists():
            res["report_md"] = rep_md_p.read_text(encoding="utf-8")
            res["md_url"] = f"/files/{rep_md_p.relative_to(REPO_ROOT).as_posix()}"
        self._send_json(res)


def main() -> int:
    parser = argparse.ArgumentParser(description="M43 Studio — Real local web tool for M43 3D Teaching Pack")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), M43Handler)
    url = f"http://{args.host}:{args.port}"
    print(f"[M43 Studio] Running at {url} (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[M43 Studio] Stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
