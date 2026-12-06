(() => {
  "use strict";

  const STUDIO_BASE = "http://127.0.0.1:8765";
  const COLORS = {
    car: "#38bdf8",
    truck: "#fbbf24",
    bus: "#34d399",
    pedestrian: "#c084fc",
    motorcycle: "#fb7185",
    bicycle: "#a3e635",
  };
  const BOX_EDGES = [
    [0, 1], [1, 2], [2, 3], [3, 0],
    [4, 5], [5, 6], [6, 7], [7, 4],
    [0, 4], [1, 5], [2, 6], [3, 7],
  ];
  const UNIT_CORNERS = [
    [0.5, 0.5, -0.5], [0.5, -0.5, -0.5], [0.5, -0.5, 0.5], [0.5, 0.5, 0.5],
    [-0.5, 0.5, -0.5], [-0.5, -0.5, -0.5], [-0.5, -0.5, 0.5], [-0.5, 0.5, 0.5],
  ];
  const CAM_LIST = [
    "AUTO", "CAM_FRONT", "CAM_FRONT_LEFT", "CAM_FRONT_RIGHT",
    "CAM_BACK", "CAM_BACK_LEFT", "CAM_BACK_RIGHT",
  ];

  const state = {
    enabled: true,
    taskId: null,
    jobId: null,
    labelMap: {},       // label_id -> name
    calData: null,      // /api/calibration response
    annData: null,      // /api/jobs/<jid>/annotations response
    sceneOverride: "",
    camOverride: "AUTO",
    lastFrame: -1,
    hud: null,
    overlayMap: new WeakMap(), // targetEl -> canvas
    lastSyncMs: 0,
  };

  function parseJobUrl() {
    const m = window.location.pathname.match(/\/tasks\/(\d+)\/jobs\/(\d+)/);
    return m ? { taskId: m[1], jobId: m[2] } : null;
  }

  function eulerXYZ(rx, ry, rz) {
    const cx = Math.cos(rx), sx = Math.sin(rx);
    const cy = Math.cos(ry), sy = Math.sin(ry);
    const cz = Math.cos(rz), sz = Math.sin(rz);
    // R = Rx * Ry * Rz (matches CVAT & M43 BUG-06 convention)
    return [
      [cy * cz, -cy * sz, sy],
      [cx * sz + sx * sy * cz, cx * cz - sx * sy * sz, -sx * cy],
      [sx * sz - cx * sy * cz, sx * cz + cx * sy * sz, cx * cy],
    ];
  }

  function mat3MulVec(M, v) {
    return [
      M[0][0] * v[0] + M[0][1] * v[1] + M[0][2] * v[2],
      M[1][0] * v[0] + M[1][1] * v[1] + M[1][2] * v[2],
      M[2][0] * v[0] + M[2][1] * v[1] + M[2][2] * v[2],
    ];
  }

  function projectCuboid(box, camCal) {
    // box: { px, py, pz, rx, ry, rz, l, w, h }
    const Rbox = eulerXYZ(box.rx, box.ry, box.rz);
    const R = camCal.R, t = camCal.t, K = camCal.K;
    const pts = [];
    let anyIn = false;
    for (const u of UNIT_CORNERS) {
      const loc = [u[0] * box.l, u[1] * box.w, u[2] * box.h];
      const rot = mat3MulVec(Rbox, loc);
      const pl = [rot[0] + box.px, rot[1] + box.py, rot[2] + box.pz];
      const pc = mat3MulVec(R, pl);
      pc[0] += t[0]; pc[1] += t[1]; pc[2] += t[2];
      if (pc[2] <= 0.15) return null;
      const u2 = (K[0][0] * pc[0] + K[0][1] * pc[1] + K[0][2] * pc[2]) / pc[2];
      const v2 = (K[1][0] * pc[0] + K[1][1] * pc[1] + K[1][2] * pc[2]) / pc[2];
      if (u2 >= -80 && u2 <= camCal.w + 80 && v2 >= -80 && v2 <= camCal.h + 80) anyIn = true;
      pts.push([u2, v2]);
    }
    return anyIn ? pts : null;
  }

  function lerpAngle(a, b, alpha) {
    let diff = ((b - a + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
    return a + diff * alpha;
  }

  function getCuboidsForFrame(frameIdx) {
    if (!state.annData) return [];
    const out = [];

    // 1. Standalone 3D shapes (student single-frame boxes)
    for (const s of state.annData.shapes || []) {
      if (s.type !== "cuboid" || s.frame !== frameIdx || !s.points || s.points.length < 9) continue;
      const p = s.points;
      out.push({
        label: state.labelMap[s.label_id] || "object",
        tid: s.id ?? 0,
        px: p[0], py: p[1], pz: p[2],
        rx: p[3], ry: p[4], rz: p[5],
        l: p[6], w: p[7], h: p[8],
      });
    }

    // 2. 3D tracks (interpolated between keyframes, respecting `outside`)
    for (const tr of state.annData.tracks || []) {
      const kfs = (tr.shapes || []).filter((sh) => sh.type === "cuboid" && sh.points && sh.points.length >= 9);
      if (!kfs.length) continue;
      kfs.sort((a, b) => a.frame - b.frame);
      let prev = null, next = null;
      for (const kf of kfs) {
        if (kf.frame <= frameIdx) prev = kf;
        if (kf.frame > frameIdx && !next) next = kf;
      }
      if (!prev || prev.outside) continue;
      let p = prev.points;
      if (prev.frame < frameIdx && next && !prev.outside) {
        const alpha = (frameIdx - prev.frame) / (next.frame - prev.frame);
        const q = next.points;
        p = [
          p[0] + (q[0] - p[0]) * alpha,
          p[1] + (q[1] - p[1]) * alpha,
          p[2] + (q[2] - p[2]) * alpha,
          lerpAngle(p[3], q[3], alpha),
          lerpAngle(p[4], q[4], alpha),
          lerpAngle(p[5], q[5], alpha),
          p[6] + (q[6] - p[6]) * alpha,
          p[7] + (q[7] - p[7]) * alpha,
          p[8] + (q[8] - p[8]) * alpha,
        ];
      }
      out.push({
        label: state.labelMap[tr.label_id] || "object",
        tid: tr.id ?? 0,
        px: p[0], py: p[1], pz: p[2],
        rx: p[3], ry: p[4], rz: p[5],
        l: p[6], w: p[7], h: p[8],
      });
    }
    return out;
  }

  function getCurrentFrameIndex() {
    const inp = document.querySelector(".cvat-player-frame-selector input, input.ant-input-number-input");
    if (inp && inp.value !== "") {
      const n = parseInt(inp.value, 10);
      if (!Number.isNaN(n)) return n;
    }
    return 0;
  }

  function detectCamNameForElement(el) {
    if (state.camOverride !== "AUTO") return state.camOverride;
    // Stay strictly inside this single camera card (stop once we find a single camera name!)
    let cur = el;
    for (let depth = 0; depth < 5 && cur; depth++) {
      const txt = ((cur.innerText || "") + " " + (cur.getAttribute?.("title") || "") + " " + (cur.getAttribute?.("alt") || "")).toUpperCase();
      // Match whole token so CAM_BACK does not collide with sibling CAM_BACK_LEFT
      const matches = txt.match(/\b(CAM_FRONT_LEFT|CAM_FRONT_RIGHT|CAM_BACK_LEFT|CAM_BACK_RIGHT|CAM_FRONT|CAM_BACK)\b/g);
      if (matches && matches.length === 1) return matches[0];
      if (matches && matches.length > 1) break; // Escaped into multi-card container!
      cur = cur.parentElement;
    }
    return "CAM_FRONT";
  }

  function findContextImageTargets() {
    const candidates = new Set();
    const selectors = [
      ".cvat-context-image-wrapper img",
      ".cvat-context-image-wrapper canvas:not(.m43-overlay-canvas)",
      ".cvat-canvas3d-context-image img",
      ".cvat-canvas3d-context-image canvas:not(.m43-overlay-canvas)",
      "[class*='context-image'] img",
      "[class*='context-image'] canvas:not(.m43-overlay-canvas)",
      "[class*='related-image'] img",
      "img[src*='context_image']",
    ];
    for (const sel of selectors) {
      document.querySelectorAll(sel).forEach((el) => {
        const r = el.getBoundingClientRect();
        if (r.width >= 80 && r.height >= 50) candidates.add(el);
      });
    }
    return Array.from(candidates);
  }

  function getOrCreateOverlay(targetEl) {
    let cv = state.overlayMap.get(targetEl);
    if (cv && cv.isConnected) return cv;
    cv = document.createElement("canvas");
    cv.className = "m43-overlay-canvas";
    // Attach to document.body with position:fixed so CVAT's flex/transform layout never shifts coordinates!
    cv.style.cssText = "position:fixed; pointer-events:none; z-index:9990; left:0; top:0;";
    document.body.appendChild(cv);
    state.overlayMap.set(targetEl, cv);
    return cv;
  }

  function renderOverlays() {
    const targets = findContextImageTargets();
    const activeSet = new Set();
    if (!state.enabled || !state.calData || !state.calData.ok) {
      document.querySelectorAll("canvas.m43-overlay-canvas").forEach((c) => {
        const ctx = c.getContext("2d");
        if (ctx) ctx.clearRect(0, 0, c.width, c.height);
      });
      return;
    }

    const frameIdx = getCurrentFrameIndex();
    const frameCal = state.calData.frames[Math.min(frameIdx, state.calData.frames.length - 1)];
    if (!frameCal) return;
    const boxes = getCuboidsForFrame(frameIdx);

    for (const el of targets) {
      const cv = getOrCreateOverlay(el);
      if (!cv) continue;
      activeSet.add(cv);
      const elRect = el.getBoundingClientRect();
      const camName = detectCamNameForElement(el);
      const camCal = frameCal[camName] || frameCal["CAM_FRONT"];
      if (!camCal) continue;

      // Compute exact image rect inside element (handling object-fit: contain)
      const natW = el.naturalWidth || camCal.w || 1600;
      const natH = el.naturalHeight || camCal.h || 900;
      const natAspect = natW / natH;
      const elAspect = elRect.width / elRect.height;
      let drawW = elRect.width, drawH = elRect.height, offX = 0, offY = 0;
      if (elAspect > natAspect) {
        drawH = elRect.height;
        drawW = drawH * natAspect;
        offX = (elRect.width - drawW) / 2;
      } else {
        drawW = elRect.width;
        drawH = drawW / natAspect;
        offY = (elRect.height - drawH) / 2;
      }

      cv.style.left = `${elRect.left + offX}px`;
      cv.style.top = `${elRect.top + offY}px`;
      cv.style.width = `${drawW}px`;
      cv.style.height = `${drawH}px`;
      const iw = Math.max(1, Math.round(drawW));
      const ih = Math.max(1, Math.round(drawH));
      if (cv.width !== iw || cv.height !== ih) {
        cv.width = iw;
        cv.height = ih;
      }

      const ctx = cv.getContext("2d");
      ctx.clearRect(0, 0, iw, ih);
      const sx = iw / camCal.w;
      const sy = ih / camCal.h;

      let visibleCount = 0;
      for (const box of boxes) {
        const pts2d = projectCuboid(box, camCal);
        if (!pts2d) continue;
        visibleCount++;
        const col = COLORS[box.label] || "#38bdf8";
        const pts = pts2d.map(([u, v]) => [u * sx, v * sy]);

        // Translucent front face
        ctx.fillStyle = col;
        ctx.globalAlpha = 0.16;
        ctx.beginPath();
        ctx.moveTo(pts[0][0], pts[0][1]);
        ctx.lineTo(pts[1][0], pts[1][1]);
        ctx.lineTo(pts[2][0], pts[2][1]);
        ctx.lineTo(pts[3][0], pts[3][1]);
        ctx.closePath();
        ctx.fill();

        // 12 edges
        ctx.globalAlpha = 1;
        ctx.strokeStyle = col;
        ctx.lineWidth = 1.8;
        ctx.beginPath();
        for (const [a, b] of BOX_EDGES) {
          ctx.moveTo(pts[a][0], pts[a][1]);
          ctx.lineTo(pts[b][0], pts[b][1]);
        }
        ctx.stroke();

        // Label badge
        let minY = 9999, topX = 0;
        for (const [px, py] of pts) {
          if (py < minY) { minY = py; topX = px; }
        }
        if (topX > 0 && topX < iw && minY > 0 && minY < ih) {
          const tag = `${box.label}#${box.tid}`;
          ctx.font = "bold 11px Consolas, monospace";
          const tw = ctx.measureText(tag).width + 6;
          ctx.fillStyle = "rgba(7,11,20,0.82)";
          ctx.fillRect(topX - 2, Math.max(0, minY - 14), tw, 14);
          ctx.fillStyle = col;
          ctx.fillText(tag, topX + 1, Math.max(11, minY - 3));
        }
      }

      // Small corner indicator
      ctx.fillStyle = "rgba(7,11,20,0.78)";
      ctx.fillRect(6, 6, 175, 18);
      ctx.fillStyle = "#34d399";
      ctx.font = "bold 11px Consolas, monospace";
      ctx.fillText(`M43 3D: ${camName} (${visibleCount})`, 10, 19);
    }

    document.querySelectorAll("canvas.m43-overlay-canvas").forEach((c) => {
      if (!activeSet.has(c)) c.remove();
    });
    updateHudStatus(`Frame ${frameIdx} · ${boxes.length} box 3D · ${targets.length} cam`);
  }

  async function fetchAnnotations(force = false) {
    if (!state.jobId) return;
    const now = Date.now();
    if (!force && now - state.lastSyncMs < 1500) return;
    state.lastSyncMs = now;
    try {
      const res = await fetch(`/api/jobs/${state.jobId}/annotations`, { credentials: "include" });
      if (res.ok) {
        state.annData = await res.json();
        renderOverlays();
      }
    } catch (_) {}
  }

  async function fetchCalibration(sceneHint) {
    try {
      const res = await fetch(`${STUDIO_BASE}/api/calibration?scene=${encodeURIComponent(sceneHint)}`);
      const d = await res.json();
      if (d.ok) {
        state.calData = d;
        populateSceneSelect(d.available || [], d.scene);
        renderOverlays();
      } else {
        updateHudStatus(`Lỗi calib: ${d.error || "M43 Studio chưa chạy"}`);
      }
    } catch (_) {
      updateHudStatus("Hãy bật M43 Studio (localhost:8765)!");
    }
  }

  async function initForJob(taskId, jobId) {
    state.taskId = taskId;
    state.jobId = jobId;
    ensureHud();
    updateHudStatus("Đang nạp cấu hình 3D...");
    let taskName = "scene-0103";
    try {
      const res = await fetch(`/api/tasks/${taskId}`, { credentials: "include" });
      if (res.ok) {
        const t = await res.json();
        taskName = t.name || taskName;
      }
      const lres = await fetch(`/api/labels?task_id=${taskId}&page_size=100`, { credentials: "include" });
      if (lres.ok) {
        const ld = await lres.json();
        state.labelMap = {};
        for (const l of ld.results || []) state.labelMap[l.id] = l.name;
      }
    } catch (_) {}
    await fetchCalibration(state.sceneOverride || taskName);
    await fetchAnnotations(true);
  }

  function ensureHud() {
    if (state.hud && state.hud.isConnected) return;
    const div = document.createElement("div");
    div.id = "m43-cvat-hud";
    div.style.cssText = [
      "position:fixed", "bottom:12px", "left:12px", "z-index:99999",
      "background:rgba(11,18,34,0.94)", "color:#e2e8f0", "border:1px solid #38bdf8",
      "border-radius:10px", "padding:8px 11px", "font:12px/1.4 'Segoe UI',sans-serif",
      "box-shadow:0 8px 24px rgba(0,0,0,0.45)", "display:flex", "flex-wrap:wrap",
      "align-items:center", "gap:7px", "max-width:620px",
    ].join(";");
    div.innerHTML = `
      <strong style="color:#38bdf8;">🎯 M43 3D→2D</strong>
      <label style="cursor:pointer;"><input type="checkbox" id="m43Toggle" checked /> Hiện 3D</label>
      <select id="m43SceneSel" style="background:#162038;color:#e2e8f0;border:1px solid #334155;border-radius:5px;padding:2px 5px;font-size:11.5px;"></select>
      <select id="m43CamSel" style="background:#162038;color:#e2e8f0;border:1px solid #334155;border-radius:5px;padding:2px 5px;font-size:11.5px;">
        ${CAM_LIST.map((c) => `<option value="${c}">${c}</option>`).join("")}
      </select>
      <button id="m43SyncBtn" style="background:#0284c7;color:#fff;border:none;border-radius:5px;padding:3px 8px;cursor:pointer;font-weight:700;font-size:11.5px;">🔄 Sync Ctrl+S</button>
      <span id="m43Status" style="color:#34d399;font-size:11.5px;">Sẵn sàng</span>
    `;
    document.body.appendChild(div);
    state.hud = div;

    div.querySelector("#m43Toggle").addEventListener("change", (e) => {
      state.enabled = e.target.checked;
      renderOverlays();
    });
    div.querySelector("#m43SceneSel").addEventListener("change", (e) => {
      state.sceneOverride = e.target.value;
      fetchCalibration(state.sceneOverride);
    });
    div.querySelector("#m43CamSel").addEventListener("change", (e) => {
      state.camOverride = e.target.value;
      renderOverlays();
    });
    div.querySelector("#m43SyncBtn").addEventListener("click", () => fetchAnnotations(true));
  }

  function populateSceneSelect(scenes, current) {
    const sel = document.getElementById("m43SceneSel");
    if (!sel || !scenes.length) return;
    sel.innerHTML = scenes.map((s) => `<option value="${s}" ${s === current ? "selected" : ""}>${s}</option>`).join("");
  }

  function updateHudStatus(msg) {
    const el = document.getElementById("m43Status");
    if (el) el.textContent = msg;
  }

  // Re-sync immediately when user presses Ctrl+S in CVAT
  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      setTimeout(() => fetchAnnotations(true), 600);
      setTimeout(() => fetchAnnotations(true), 1600);
    }
  });

  // Poll URL, frame changes, and periodic live sync (every 2s)
  setInterval(() => {
    const info = parseJobUrl();
    if (!info) {
      if (state.hud) { state.hud.remove(); state.hud = null; }
      state.jobId = null;
      return;
    }
    if (info.jobId !== state.jobId) {
      initForJob(info.taskId, info.jobId);
      return;
    }
    const f = getCurrentFrameIndex();
    if (f !== state.lastFrame) {
      state.lastFrame = f;
      renderOverlays();
    } else {
      renderOverlays();
    }
  }, 250);

  setInterval(() => {
    if (state.jobId && state.enabled) fetchAnnotations(false);
  }, 2200);
})();
