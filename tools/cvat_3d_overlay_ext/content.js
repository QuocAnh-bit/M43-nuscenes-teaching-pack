(() => {
  "use strict";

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
    hudExpanded: false, // Default ultra-compact pill so it never blocks CVAT views
    taskId: null,
    jobId: null,
    labelMap: {},
    calData: null,
    annData: null,
    sceneOverride: "",
    camOverride: "AUTO",
    lastFrame: -1,
    hud: null,
    overlayMap: new WeakMap(),
    lastSyncMs: 0,
  };

  function parseJobUrl() {
    const m = window.location.pathname.match(/\/tasks\/(\d+)\/jobs\/(\d+)/);
    if (m) return { taskId: m[1], jobId: m[2] };
    const j = window.location.pathname.match(/\/jobs\/(\d+)/);
    if (j) return { taskId: null, jobId: j[1] };
    return null;
  }

  function eulerXYZ(rx, ry, rz) {
    const cx = Math.cos(rx), sx = Math.sin(rx);
    const cy = Math.cos(ry), sy = Math.sin(ry);
    const cz = Math.cos(rz), sz = Math.sin(rz);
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
    const diff = ((b - a + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
    return a + diff * alpha;
  }

  function getCuboidsForFrame(frameIdx) {
    if (!state.annData) return [];
    const out = [];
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
    let cur = el;
    for (let depth = 0; depth < 5 && cur; depth++) {
      const txt = ((cur.innerText || "") + " " + (cur.getAttribute?.("title") || "") + " " + (cur.getAttribute?.("alt") || "")).toUpperCase();
      const matches = txt.match(/\b(CAM_FRONT_LEFT|CAM_FRONT_RIGHT|CAM_BACK_LEFT|CAM_BACK_RIGHT|CAM_FRONT|CAM_BACK)\b/g);
      if (matches && matches.length === 1) return matches[0];
      if (matches && matches.length > 1) break;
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

        ctx.fillStyle = col;
        ctx.globalAlpha = 0.16;
        ctx.beginPath();
        ctx.moveTo(pts[0][0], pts[0][1]);
        ctx.lineTo(pts[1][0], pts[1][1]);
        ctx.lineTo(pts[2][0], pts[2][1]);
        ctx.lineTo(pts[3][0], pts[3][1]);
        ctx.closePath();
        ctx.fill();

        ctx.globalAlpha = 1;
        ctx.strokeStyle = col;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        for (const [a, b] of BOX_EDGES) {
          ctx.moveTo(pts[a][0], pts[a][1]);
          ctx.lineTo(pts[b][0], pts[b][1]);
        }
        ctx.stroke();

        let minY = 9999, topX = 0;
        for (const [px, py] of pts) {
          if (py < minY) { minY = py; topX = px; }
        }
        if (topX > 0 && topX < iw && minY > 0 && minY < ih) {
          const tag = `${box.label}#${box.tid}`;
          ctx.font = "bold 10px Consolas, monospace";
          const tw = ctx.measureText(tag).width + 5;
          ctx.fillStyle = "rgba(7,11,20,0.82)";
          ctx.fillRect(topX - 2, Math.max(0, minY - 12), tw, 12);
          ctx.fillStyle = col;
          ctx.fillText(tag, topX + 1, Math.max(10, minY - 2));
        }
      }

      ctx.fillStyle = "rgba(7,11,20,0.72)";
      ctx.fillRect(4, 4, 142, 15);
      ctx.fillStyle = "#34d399";
      ctx.font = "bold 10px Consolas, monospace";
      ctx.fillText(`M43: ${camName} (${visibleCount})`, 7, 14);
    }

    document.querySelectorAll("canvas.m43-overlay-canvas").forEach((c) => {
      if (!activeSet.has(c)) c.remove();
    });
    updateHudStatus(`F${frameIdx} · ${boxes.length}b`);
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

  function fetchCalibration(sceneHint) {
    return new Promise((resolve) => {
      if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.sendMessage) {
        chrome.runtime.sendMessage({ type: "M43_FETCH_CALIB", scene: sceneHint }, (resp) => {
          if (chrome.runtime.lastError || !resp || !resp.ok) {
            updateHudStatus("Bật Studio :8765");
            resolve();
            return;
          }
          const d = resp.data;
          if (d && d.ok) {
            state.calData = d;
            populateSceneSelect(d.available || [], d.scene);
            renderOverlays();
          } else {
            updateHudStatus("Lỗi calib");
          }
          resolve();
        });
      } else {
        updateHudStatus("Lỗi ext");
        resolve();
      }
    });
  }

  async function initForJob(taskId, jobId) {
    state.taskId = taskId;
    state.jobId = jobId;
    ensureHud();
    updateHudStatus("Đang nạp...");
    let taskName = "scene-0061";
    try {
      let tid = taskId;
      if (!tid) {
        const jres = await fetch(`/api/jobs/${jobId}`, { credentials: "include" });
        if (jres.ok) {
          const jd = await jres.json();
          tid = jd.task_id || null;
          state.taskId = tid;
        }
      }
      if (tid) {
        const res = await fetch(`/api/tasks/${tid}`, { credentials: "include" });
        if (res.ok) {
          const t = await res.json();
          taskName = t.name || taskName;
        }
        const lres = await fetch(`/api/labels?task_id=${tid}&page_size=100`, { credentials: "include" });
        if (lres.ok) {
          const ld = await lres.json();
          state.labelMap = {};
          for (const l of ld.results || []) state.labelMap[l.id] = l.name;
        }
      }
    } catch (_) {}
    await fetchCalibration(state.sceneOverride || taskName);
    await fetchAnnotations(true);
    // Auto-start compact Game Tour on first visit to a Job (can always replay via 🎮 Tour button)
    try {
      if (!localStorage.getItem("m43_tour_seen_v1")) {
        setTimeout(() => {
          if (state.jobId === jobId && !tour.active) startGameTour(0);
        }, 900);
      }
    } catch (_) {}
  }

  function makeDraggable(el, handle) {
    if (handle.dataset.m43DragBound) return;
    handle.dataset.m43DragBound = "1";
    let dx = 0, dy = 0, sx = 0, sy = 0, dragging = false;
    handle.style.cursor = "move";
    const onMove = (e) => {
      if (!dragging) return;
      const nx = Math.max(4, Math.min(window.innerWidth - el.offsetWidth - 4, dx + (e.clientX - sx)));
      const ny = Math.max(4, Math.min(window.innerHeight - el.offsetHeight - 4, dy + (e.clientY - sy)));
      el.style.left = `${nx}px`;
      el.style.top = `${ny}px`;
    };
    const onUp = () => {
      if (!dragging) return;
      dragging = false;
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    handle.addEventListener("mousedown", (e) => {
      if (e.target.tagName === "BUTTON" || e.target.tagName === "SELECT" || e.target.tagName === "INPUT") return;
      dragging = true;
      const r = el.getBoundingClientRect();
      el.style.left = `${r.left}px`;
      el.style.top = `${r.top}px`;
      el.style.right = "auto";
      el.style.bottom = "auto";
      sx = e.clientX;
      sy = e.clientY;
      dx = r.left;
      dy = r.top;
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
      e.preventDefault();
    });
  }

  function ensureHud() {
    if (state.hud && state.hud.isConnected) return;
    const div = document.createElement("div");
    div.id = "m43-cvat-hud";
    // Ultra-compact floating pill at bottom-left, collapsible & draggable
    div.style.cssText = [
      "position:fixed", "bottom:8px", "left:8px", "z-index:99999",
      "background:rgba(11,18,34,0.92)", "color:#e2e8f0", "border:1px solid rgba(56,189,248,0.65)",
      "border-radius:8px", "padding:4px 7px", "font:11px/1.3 'Segoe UI',sans-serif",
      "box-shadow:0 4px 14px rgba(0,0,0,0.4)", "display:flex", "align-items:center",
      "gap:5px", "user-select:none",
    ].join(";");
    div.innerHTML = `
      <span id="m43Drag" title="Kéo để di chuyển" style="color:#38bdf8;font-weight:800;white-space:nowrap;">🎯 M43</span>
      <button id="m43TourBtn" title="Mở Game Tour 7 bước" style="background:linear-gradient(135deg,#059669,#10b981);color:#04130d;border:none;border-radius:5px;padding:2px 7px;cursor:pointer;font-weight:800;font-size:10.5px;white-space:nowrap;">🎮 Tour</button>
      <span id="m43Status" style="color:#34d399;font-size:10.5px;white-space:nowrap;">OK</span>
      <button id="m43ExpandBtn" title="Mở rộng / Thu gọn tùy chọn 3D→2D" style="background:#162038;color:#cbd5e1;border:1px solid #334155;border-radius:4px;padding:1px 5px;cursor:pointer;font-size:10px;">⚙</button>
      <span id="m43Extra" style="display:none;align-items:center;gap:5px;">
        <label style="cursor:pointer;white-space:nowrap;"><input type="checkbox" id="m43Toggle" checked style="vertical-align:middle;" /> 3D</label>
        <select id="m43SceneSel" style="background:#162038;color:#e2e8f0;border:1px solid #334155;border-radius:4px;padding:1px 4px;font-size:10.5px;max-width:96px;"></select>
        <select id="m43CamSel" style="background:#162038;color:#e2e8f0;border:1px solid #334155;border-radius:4px;padding:1px 4px;font-size:10.5px;max-width:86px;">
          ${CAM_LIST.map((c) => `<option value="${c}">${c}</option>`).join("")}
        </select>
        <button id="m43SyncBtn" title="Đồng bộ lại hộp 3D (Ctrl+S)" style="background:#0284c7;color:#fff;border:none;border-radius:4px;padding:2px 6px;cursor:pointer;font-weight:700;font-size:10.5px;">🔄</button>
      </span>
    `;
    document.body.appendChild(div);
    state.hud = div;
    makeDraggable(div, div.querySelector("#m43Drag"));

    const extra = div.querySelector("#m43Extra");
    div.querySelector("#m43ExpandBtn").addEventListener("click", () => {
      state.hudExpanded = !state.hudExpanded;
      extra.style.display = state.hudExpanded ? "inline-flex" : "none";
    });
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
    div.querySelector("#m43TourBtn").addEventListener("click", () => {
      if (tour.active) stopGameTour();
      else startGameTour(0);
    });
  }

  /* =====================================================================
   * COMPACT GAME-STYLE GUIDED TUTORIAL INSIDE CVAT (7-STEP MINI SPOTLIGHT)
   * Detects BOTH keyboard (e.code — immune to Vietnamese IME!) AND real mouse/click/frame actions
   * ===================================================================== */
  const TOUR_STEPS = [
    {
      title: "1/7 · Xoay mây điểm LiDAR 3D",
      selectors: [".cvat-canvas3d-perspective", ".cvat-canvas-container canvas", "canvas"],
      body: "Giữ <strong>chuột trái</strong> xoay 3D, <strong>cuộn chuột</strong> zoom, hoặc bấm <code>U I O / J K L</code>.",
      tip: "🎮 Thử xoay/cuộn chuột vào khung 3D để qua nhiệm vụ!",
      quest: "cam3d",
    },
    {
      title: "2/7 · Căn 3 khung Top / Side / Front",
      selectors: [".cvat-canvas3d-orthographic-views", ".cvat-canvas3d-topview", "[class*='orthographic']"],
      body: "• <strong>Top:</strong> Chỉnh kích thước &amp; hướng đầu xe.<br/>• <strong>Side/Front:</strong> Kéo đáy hộp <strong>chạm mặt đường</strong>.",
      tip: "🎮 Click hoặc cuộn chuột vào 1 trong 3 khung dưới!",
      quest: "ortho",
    },
    {
      title: "3/7 · Soi ảnh Camera 2D đối chiếu",
      selectors: [".cvat-context-image-wrapper", ".cvat-canvas3d-context-image", "[class*='context-image']"],
      body: "Xem ảnh thật để phân biệt đúng 6 nhãn: <code>car, truck, bus, pedestrian, motorcycle, bicycle</code>.",
      tip: "🎮 Click vào khung ảnh Camera 2D bên phải để kiểm tra!",
      quest: "cam2d",
    },
    {
      title: "4/7 · Tạo hộp 3D (Chọn Track!)",
      selectors: [".cvat-tools-control", ".cvat-draw-cuboid-control", "aside.cvat-annotation-controls-sidebar"],
      body: "Bấm công cụ vẽ hộp bên trái (hoặc phím <code>N</code>), chọn Class &amp; chế độ <strong>Track</strong> để giữ <code>track_id</code>.",
      tip: "🎮 Bấm phím N hoặc click nút vẽ Cuboid thanh trái!",
      quest: "draw",
    },
    {
      title: "5/7 · Chuyển Frame & Bám xe chạy",
      selectors: [".cvat-player-controls", ".cvat-player-frame-selector", "header.cvat-annotation-header"],
      body: "Bấm phím <code>F</code> (tới) / <code>D</code> (lùi) hoặc nút chuyển frame phía trên để bám theo xe.",
      tip: "🎮 Bấm phím F / D hoặc bấm nút chuyển frame!",
      quest: "frame",
    },
    {
      title: "6/7 · Bí kíp sống còn: Phím O (Outside)",
      selectors: [".cvat-objects-sidebar", ".cvat-objects-sidebar-state-item"],
      body: "Khi xe khuất / &lt;5 điểm: <strong>KHÔNG XÓA TRACK!</strong> Chọn hộp và bấm <code>O</code> (<strong>Outside</strong>) để ẩn tạm.",
      tip: "🎮 Bấm phím O (hoặc click vào bảng Objects bên phải)!",
      quest: "outside",
    },
    {
      title: "7/7 · Lưu bài (Ctrl+S) & Soi lỗi trên Web",
      selectors: [".cvat-save-button", "button[title*='Save']", ".cvat-annotation-header-left-group"],
      body: "Nhấn <code>Ctrl + S</code> (hoặc bấm nút <strong>Save</strong>). Xong mở <strong>M43 Studio (:8765)</strong> để chấm &amp; soi 6-Cam!",
      tip: "🎮 Nhấn Ctrl + S hoặc bấm nút Save góc trên trái!",
      quest: "save",
    },
  ];

  const tour = { active: false, idx: 0, ring: null, card: null, badgeDone: false, drawArmed: false, userDragged: false, stepStartFrame: -1, ringRect: null };

  function unionRects(rects) {
    if (!rects.length) return null;
    let l = Infinity, t = Infinity, r = -Infinity, b = -Infinity;
    for (const x of rects) {
      if (x.width < 15 || x.height < 15) continue;
      l = Math.min(l, x.left);
      t = Math.min(t, x.top);
      r = Math.max(r, x.right);
      b = Math.max(b, x.bottom);
    }
    return l < r && t < b ? { left: l, top: t, right: r, bottom: b, width: r - l, height: b - t } : null;
  }

  function findStepRect(step) {
    // 1. Smart CVAT 2.81 semantic / geometry lookup per quest (much more reliable than CSS class guesses)
    if (step.quest === "cam3d") {
      let best = null, bestArea = 0;
      document.querySelectorAll("canvas:not(.m43-overlay-canvas)").forEach((c) => {
        const r = c.getBoundingClientRect();
        const area = r.width * r.height;
        if (r.width >= 240 && r.height >= 160 && area > bestArea) {
          bestArea = area;
          best = r;
        }
      });
      if (best) return best;
    } else if (step.quest === "ortho") {
      const rects = [];
      document.querySelectorAll(".cvat-canvas3d-topview, .cvat-canvas3d-sideview, .cvat-canvas3d-frontview, [class*='topview'], [class*='sideview'], [class*='frontview'], [class*='orthographic']").forEach((el) => {
        const r = el.getBoundingClientRect();
        if (r.width >= 40 && r.height >= 40) rects.push(r);
      });
      if (!rects.length) {
        // Fallback: smaller canvases near bottom of screen
        document.querySelectorAll("canvas:not(.m43-overlay-canvas)").forEach((c) => {
          const r = c.getBoundingClientRect();
          if (r.width >= 80 && r.height >= 40 && r.top > window.innerHeight * 0.55) rects.push(r);
        });
      }
      const u = unionRects(rects);
      if (u) return u;
    } else if (step.quest === "cam2d") {
      const targets = findContextImageTargets();
      const u = unionRects(targets.map((el) => el.getBoundingClientRect()));
      if (u) return u;
    } else if (step.quest === "frame") {
      const inp = document.querySelector(".cvat-player-frame-selector, input.ant-input-number-input");
      if (inp) {
        const host = inp.closest(".cvat-player-controls") || inp.closest("header") || inp.parentElement;
        if (host) {
          const r = host.getBoundingClientRect();
          if (r.width >= 60 && r.height >= 20) return r;
        }
      }
    } else if (step.quest === "save") {
      for (const btn of document.querySelectorAll("button, [role='button']")) {
        const txt = ((btn.innerText || "") + " " + (btn.getAttribute("title") || "")).toLowerCase();
        if (txt.includes("save")) {
          const r = btn.getBoundingClientRect();
          if (r.width >= 20 && r.height >= 20 && r.top < 120) return r;
        }
      }
    }

    // 2. CSS selector fallback
    for (const sel of step.selectors) {
      const el = document.querySelector(sel);
      if (el) {
        const r = el.getBoundingClientRect();
        if (r.width >= 20 && r.height >= 20) return r;
      }
    }
    return null;
  }

  function ensureTourUI() {
    if (!document.getElementById("m43-tour-style")) {
      const st = document.createElement("style");
      st.id = "m43-tour-style";
      // Lighter backdrop (0.24) + compact 268px mini-card so CVAT workspace stays unobstructed
      st.textContent = `
        @keyframes m43Pulse { 0%,100%{box-shadow:0 0 0 9999px rgba(4,8,18,0.24), 0 0 0 2px #38bdf8, 0 0 14px rgba(56,189,248,0.8);} 50%{box-shadow:0 0 0 9999px rgba(4,8,18,0.24), 0 0 0 3px #34d399, 0 0 18px rgba(52,211,153,0.9);} }
        #m43-tour-ring { position:fixed; pointer-events:none; z-index:99995; border-radius:8px; border:2px solid #38bdf8; transition:all .22s ease; animation:m43Pulse 1.8s infinite; }
        #m43-tour-card { position:fixed; z-index:99998; width:268px; max-width:86vw; background:rgba(13,23,44,0.96); color:#e2e8f0; border:1.5px solid #38bdf8; border-radius:10px; padding:10px 12px; box-shadow:0 10px 28px rgba(0,0,0,0.55); font:11.5px/1.42 'Segoe UI',sans-serif; transition:top .2s, left .2s; }
        #m43-tour-card code { background:#1e293b; color:#38bdf8; padding:0 4px; border-radius:3px; font-weight:700; font-size:11px; }
      `;
      document.head.appendChild(st);
    }
    if (!tour.ring || !tour.ring.isConnected) {
      tour.ring = document.createElement("div");
      tour.ring.id = "m43-tour-ring";
      document.body.appendChild(tour.ring);
    }
    if (!tour.card || !tour.card.isConnected) {
      tour.card = document.createElement("div");
      tour.card.id = "m43-tour-card";
      document.body.appendChild(tour.card);
    }
  }

  function stopGameTour(markSeen = true) {
    tour.active = false;
    tour.userDragged = false;
    if (markSeen) {
      try { localStorage.setItem("m43_tour_seen_v1", "1"); } catch (_) {}
    }
    if (tour.ring) { tour.ring.remove(); tour.ring = null; }
    if (tour.card) { tour.card.remove(); tour.card = null; }
  }

  function findMain3dCanvas() {
    let bestEl = null, bestArea = 0;
    document.querySelectorAll("canvas:not(.m43-overlay-canvas)").forEach((c) => {
      const r = c.getBoundingClientRect();
      const area = r.width * r.height;
      if (r.width >= 240 && r.height >= 160 && area > bestArea) {
        bestArea = area;
        bestEl = c;
      }
    });
    return bestEl;
  }

  function renderTourStep() {
    if (!tour.active) return;
    ensureTourUI();
    const step = TOUR_STEPS[tour.idx];
    const isDrawPlaceStage = step.quest === "draw" && tour.drawArmed && !tour.badgeDone;
    const r = isDrawPlaceStage ? findStepRect(TOUR_STEPS[0]) : findStepRect(step);
    const pct = Math.round(((tour.idx + 1) / TOUR_STEPS.length) * 100);
    tour.ringRect = r;

    if (r) {
      const pad = 4;
      tour.ring.style.display = "block";
      tour.ring.style.borderColor = tour.badgeDone ? "#34d399" : (isDrawPlaceStage ? "#fbbf24" : "#38bdf8");
      tour.ring.style.left = `${Math.max(2, r.left - pad)}px`;
      tour.ring.style.top = `${Math.max(2, r.top - pad)}px`;
      tour.ring.style.width = `${Math.min(window.innerWidth - 4, r.width + pad * 2)}px`;
      tour.ring.style.height = `${Math.min(window.innerHeight - 4, r.height + pad * 2)}px`;

      if (!tour.userDragged) {
        const cw = 268, ch = 185;
        let left, top;
        if (isDrawPlaceStage) {
          // Park the mini-card completely outside the main 3D canvas (far top-right) so user has 100% clear space to place cuboid!
          left = Math.max(10, window.innerWidth - cw - 14);
          top = 56;
        } else {
          left = r.right + 12;
          top = Math.max(52, r.top);
          if (left + cw > window.innerWidth - 10) left = Math.max(10, r.left - cw - 12);
          if (left < 10 || (left < r.right && left + cw > r.left)) {
            left = window.innerWidth - cw - 14;
            top = r.top > window.innerHeight / 2 ? 56 : window.innerHeight - ch - 46;
          }
          if (top + ch > window.innerHeight - 42) top = Math.max(52, window.innerHeight - ch - 44);
        }
        tour.card.style.left = `${left}px`;
        tour.card.style.top = `${top}px`;
      }
    } else {
      tour.ring.style.display = "none";
      if (!tour.userDragged) {
        tour.card.style.left = `${window.innerWidth - 282}px`;
        tour.card.style.top = "58px";
      }
    }

    tour.card.innerHTML = `
      <div id="m43TourHead" title="Kéo để di chuyển" style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;cursor:move;">
        <span style="font-size:10px;font-weight:800;color:#34d399;letter-spacing:.4px;">🎮 M43 TOUR v1.2.2 · ${pct}%</span>
        <button id="m43TourClose" title="Đóng (Esc)" style="background:transparent;border:none;color:#94a3b8;cursor:pointer;font-size:13px;font-weight:700;padding:0 2px;">✕</button>
      </div>
      <div style="height:3px;background:#1e293b;border-radius:99px;overflow:hidden;margin-bottom:7px;">
        <div style="width:${pct}%;height:100%;background:linear-gradient(90deg,#38bdf8,#34d399);transition:width .25s;"></div>
      </div>
      <div style="font-size:12.5px;font-weight:800;color:#f8fafc;margin-bottom:4px;">${step.title}</div>
      <div style="font-size:11.5px;color:#cbd5e1;margin-bottom:7px;">${step.body}</div>
      <div id="m43TourTip" style="background:${tour.badgeDone ? "rgba(16,185,129,0.22)" : (step.quest === "draw" && tour.drawArmed ? "rgba(251,191,36,0.18)" : "rgba(56,189,248,0.12)")};border:1px solid ${tour.badgeDone ? "#34d399" : (step.quest === "draw" && tour.drawArmed ? "#fbbf24" : "rgba(56,189,248,0.3)")};border-radius:6px;padding:5px 7px;font-size:11px;color:${tour.badgeDone ? "#6ee7b7" : (step.quest === "draw" && tour.drawArmed ? "#fde68a" : "#bae6fd")};margin-bottom:8px;">
        ${tour.badgeDone
          ? `✅ <strong>Xong nhiệm vụ ${tour.idx + 1}/${TOUR_STEPS.length}! Đang chuyển bước...</strong>`
          : (step.quest === "draw" && tour.drawArmed
              ? "🟡 <strong>Bước 2/2:</strong> Giờ hãy <strong>click vào khung LiDAR 3D</strong> để đặt hộp xuống!"
              : step.tip)}
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
        <button id="m43TourPrev" style="background:#1e293b;color:#e2e8f0;border:1px solid #334155;border-radius:5px;padding:3px 8px;cursor:pointer;font-weight:700;font-size:11px;" ${tour.idx === 0 ? "disabled" : ""}>←</button>
        <span style="font-size:10.5px;color:#94a3b8;">${tour.idx + 1} / ${TOUR_STEPS.length}</span>
        <button id="m43TourNext" style="background:linear-gradient(135deg,#0284c7,#10b981);color:#fff;border:none;border-radius:5px;padding:3px 10px;cursor:pointer;font-weight:800;font-size:11px;">${tour.idx === TOUR_STEPS.length - 1 ? "🏆 Xong" : "Tiếp →"}</button>
      </div>
    `;
    const head = tour.card.querySelector("#m43TourHead");
    makeDraggable(tour.card, head);
    head.addEventListener("mousedown", () => { tour.userDragged = true; }, { once: true });

    tour.card.querySelector("#m43TourClose").onclick = () => stopGameTour(true);
    tour.card.querySelector("#m43TourPrev").onclick = () => { if (tour.idx > 0) { tour.idx--; tour.badgeDone = false; tour.drawArmed = false; tour.userDragged = false; tour.stepStartFrame = getCurrentFrameIndex(); renderTourStep(); } };
    tour.card.querySelector("#m43TourNext").onclick = () => {
      if (tour.idx < TOUR_STEPS.length - 1) { tour.idx++; tour.badgeDone = false; tour.drawArmed = false; tour.userDragged = false; tour.stepStartFrame = getCurrentFrameIndex(); renderTourStep(); }
      else { stopGameTour(true); updateHudStatus("🏆 Xong Tour!"); }
    };
  }

  function completeCurrentQuest() {
    if (!tour.active || tour.badgeDone) return;
    tour.badgeDone = true;
    renderTourStep();
    const completedIdx = tour.idx;
    setTimeout(() => {
      if (tour.active && tour.badgeDone && tour.idx === completedIdx) {
        if (tour.idx < TOUR_STEPS.length - 1) {
          tour.idx++;
          tour.badgeDone = false;
          tour.drawArmed = false;
          tour.userDragged = false;
          tour.stepStartFrame = getCurrentFrameIndex();
          renderTourStep();
        } else {
          stopGameTour(true);
          updateHudStatus("🏆 Xong 7/7!");
        }
      }
    }, 1350);
  }

  function armDrawStage() {
    if (!tour.active || tour.badgeDone || tour.drawArmed) return;
    tour.drawArmed = true;
    tour.userDragged = false;
    renderTourStep();
    // Move keyboard/mouse focus directly onto CVAT's main 3D canvas so user can place cuboid immediately
    try {
      if (document.activeElement && document.activeElement.closest && document.activeElement.closest("#m43-tour-card")) {
        document.activeElement.blur();
      }
      const c3d = findMain3dCanvas();
      if (c3d) {
        if (!c3d.hasAttribute("tabindex")) c3d.setAttribute("tabindex", "-1");
        c3d.focus({ preventScroll: true });
      }
    } catch (_) {}
  }

  function startGameTour(stepIdx = 0) {
    tour.active = true;
    tour.idx = stepIdx;
    tour.badgeDone = false;
    tour.drawArmed = false;
    tour.userDragged = false;
    tour.stepStartFrame = getCurrentFrameIndex();
    renderTourStep();
  }

  window.addEventListener("resize", () => {
    if (tour.active) renderTourStep();
  });

  function isInsideTourOrHud(target) {
    return !!(target && target.closest && (target.closest("#m43-tour-card") || target.closest("#m43-cvat-hud")));
  }

  function matchesStepTarget(target, selectors) {
    if (!target || !target.closest) return false;
    for (const sel of selectors) {
      if (target.closest(sel)) return true;
    }
    return false;
  }

  // Capture-phase keyboard detection using BOTH e.code (immune to Vietnamese IME!) and e.key
  window.addEventListener("keydown", (e) => {
    if (!tour.active) return;
    if (e.key === "Escape" || e.code === "Escape") { stopGameTour(true); return; }
    const step = TOUR_STEPS[tour.idx];
    if (!step) return;
    const code = e.code || "";
    const k = (e.key || "").toLowerCase();
    let hit = false;
    if (step.quest === "cam3d") {
      hit = ["KeyU", "KeyI", "KeyO", "KeyJ", "KeyK", "KeyL", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(code);
    } else if (step.quest === "draw") {
      if (code === "KeyN" || k === "n") {
        // First N enters draw mode (don't jump yet!); only complete after placing box on 3D canvas!
        if (!tour.drawArmed) { armDrawStage(); return; }
      }
    } else if (step.quest === "frame") {
      hit = code === "KeyF" || code === "KeyD" || k === "f" || k === "d";
    } else if (step.quest === "outside") {
      hit = code === "KeyO" || k === "o";
    } else if (step.quest === "save") {
      hit = (e.ctrlKey || e.metaKey) && (code === "KeyS" || k === "s");
    }
    if (hit) completeCurrentQuest();
  }, true);

  function pointInSpotlight(clientX, clientY, pad = 22) {
    const r = tour.ringRect;
    if (!r) return false;
    return clientX >= r.left - pad && clientX <= r.right + pad && clientY >= r.top - pad && clientY <= r.bottom + pad;
  }

  function handlePointerAction(e) {
    if (!tour.active || tour.badgeDone || isInsideTourOrHud(e.target)) return;
    const step = TOUR_STEPS[tour.idx];
    if (!step) return;

    // Step 4 (draw): 2-stage flow — (1) click left Draw tool/Track arms stage 2; (2) click 3D canvas places the cuboid -> complete!
    if (step.quest === "draw") {
      if (!tour.drawArmed) {
        if (pointInSpotlight(e.clientX, e.clientY, 24) || matchesStepTarget(e.target, [".cvat-tools-control", ".cvat-draw-cuboid-control", "aside", ".cvat-draw-shape-popover"])) {
          armDrawStage();
        }
      } else {
        // Wait until user actually clicks on the 3D LiDAR canvas to place the cuboid!
        const c3d = findStepRect(TOUR_STEPS[0]);
        const in3d = c3d && e.clientX >= c3d.left && e.clientX <= c3d.right && e.clientY >= c3d.top && e.clientY <= c3d.bottom;
        if (in3d && !matchesStepTarget(e.target, [".cvat-draw-shape-popover", ".ant-popover"])) {
          completeCurrentQuest();
        }
      }
      return;
    }

    // Primary bulletproof check for other steps: user clicked/interacted directly inside the glowing spotlight!
    if (pointInSpotlight(e.clientX, e.clientY, 24)) {
      completeCurrentQuest();
      return;
    }
    if (step.quest === "cam3d" && matchesStepTarget(e.target, step.selectors)) completeCurrentQuest();
    else if (step.quest === "ortho" && matchesStepTarget(e.target, step.selectors)) completeCurrentQuest();
    else if (step.quest === "cam2d" && matchesStepTarget(e.target, step.selectors)) completeCurrentQuest();
    else if (step.quest === "frame" && matchesStepTarget(e.target, [".cvat-player-controls", ".cvat-player-next-button", ".cvat-player-previous-button", ".cvat-player-frame-selector"])) completeCurrentQuest();
    else if (step.quest === "outside" && matchesStepTarget(e.target, [".cvat-objects-sidebar", ".cvat-objects-sidebar-state-item", ".cvat-object-item-button-outside"])) completeCurrentQuest();
    else if (step.quest === "save" && matchesStepTarget(e.target, [".cvat-save-button", "button[title*='Save']", ".cvat-annotation-header-save-button"])) completeCurrentQuest();
  }

  // Trigger on pointerup/mouseup so drag/rotate on 3D canvas finishes smoothly before advancing!
  document.addEventListener("pointerup", handlePointerAction, true);
  document.addEventListener("wheel", (e) => {
    if (!tour.active || tour.badgeDone || isInsideTourOrHud(e.target)) return;
    const step = TOUR_STEPS[tour.idx];
    if (!step) return;
    if ((step.quest === "cam3d" || step.quest === "ortho") && (pointInSpotlight(e.clientX, e.clientY, 24) || matchesStepTarget(e.target, step.selectors))) {
      completeCurrentQuest();
    }
  }, { capture: true, passive: true });

  function ensureStandbyPill() {
    if (document.getElementById("m43-standby-pill")) return;
    const p = document.createElement("div");
    p.id = "m43-standby-pill";
    p.style.cssText = "position:fixed;bottom:8px;left:8px;z-index:99990;background:rgba(11,18,34,0.88);color:#94a3b8;border:1px solid rgba(56,189,248,0.45);border-radius:7px;padding:3px 8px;font:11px 'Segoe UI',sans-serif;pointer-events:none;";
    p.innerHTML = `<strong style="color:#38bdf8;">🎯 M43</strong> · Mở 1 <strong>Job 3D</strong> để chạy Hướng dẫn &amp; 3D→2D`;
    document.body.appendChild(p);
  }

  function removeStandbyPill() {
    const p = document.getElementById("m43-standby-pill");
    if (p) p.remove();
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

  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      setTimeout(() => fetchAnnotations(true), 600);
      setTimeout(() => fetchAnnotations(true), 1600);
    }
  });

  setInterval(() => {
    const info = parseJobUrl();
    if (!info) {
      if (state.hud) { state.hud.remove(); state.hud = null; }
      if (tour.active) stopGameTour(false);
      state.jobId = null;
      ensureStandbyPill();
      return;
    }
    removeStandbyPill();
    if (info.jobId !== state.jobId) {
      initForJob(info.taskId, info.jobId);
      return;
    }
    const f = getCurrentFrameIndex();
    if (f !== state.lastFrame) {
      state.lastFrame = f;
      if (tour.active && !tour.badgeDone && TOUR_STEPS[tour.idx]?.quest === "frame" && tour.stepStartFrame >= 0 && f !== tour.stepStartFrame) {
        completeCurrentQuest();
      }
    }
    renderOverlays();
  }, 250);

  setInterval(() => {
    if (state.jobId && state.enabled) fetchAnnotations(false);
  }, 2200);
})();
