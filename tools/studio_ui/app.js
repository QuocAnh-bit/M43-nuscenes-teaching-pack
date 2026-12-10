/* M43 Studio v2 Frontend — Clean Modular App */
const COLORS = {
  car: '#38bdf8', truck: '#fbbf24', bus: '#34d399',
  pedestrian: '#c084fc', motorcycle: '#fb7185', bicycle: '#a3e635'
};
const BOX_EDGES = [[0,1],[1,2],[2,3],[3,0],[4,5],[5,6],[6,7],[7,4],[0,4],[1,5],[2,6],[3,7]];
const IMG_CACHE = {};

let ALL_PACKS = [];
let ALL_ADAPTERS = [];
let ACTIVE_PACK_ID = 'default';
let ACTIVE_ADAPTER = 'nuscenes';
const SCAN_CACHE = {};

let vData = null, vIdx = 0, vPlaying = false, vTimer = null, vSelTrack = null, vRendered = [], vLoadSeq = 0;
let ACTIVE_DIFF = null; // { id, pack_id, scene_id, title, ref_label, cmp_label, frames, issues }
let vFocus = null;       // lỗi đang được chọn trong danh sách { frame, ref_idx, cmp_idx }
let ISSUE_FILTER = 'all', ISSUE_ONLY_FRAME = false, _issueKey = '';

function trackCol(t){ return `hsl(${(Math.abs(t)*53)%360}, 85%, 62%)`; }
function pct(v){ return (v === null || v === undefined) ? '—' : `${(v * 100).toFixed(1)}%`; }

function setBtnLoading(btn, loading, text){
  if(!btn) return;
  if(loading){
    if(!btn.dataset.origHtml) btn.dataset.origHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span>${text}`;
  } else {
    btn.disabled = false;
    if(btn.dataset.origHtml) btn.innerHTML = btn.dataset.origHtml;
  }
}

/* --- THEME TOGGLE (LIGHT / DARK) & LIGHTBOX --- */
function applyTheme(dark){
  document.body.classList.toggle('theme-dark', !!dark);
  const btn = document.getElementById('btnTheme');
  if(btn){
    btn.innerHTML = dark
      ? '<svg class="ico ico-sm" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg> <span class="lbl">Sáng</span>'
      : '<svg class="ico ico-sm" viewBox="0 0 24 24"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg> <span class="lbl">Tối</span>';
  }
}
function toggleTheme(){
  const next = !document.body.classList.contains('theme-dark');
  try { localStorage.setItem('m43_theme', next ? 'dark' : 'light'); } catch(_) {}
  applyTheme(next);
}
(function initTheme(){
  try { applyTheme(localStorage.getItem('m43_theme') === 'dark'); } catch(_) { applyTheme(false); }
})();
function openImgModal(src){
  const m = document.getElementById('imgModal'), p = document.getElementById('imgModalPic');
  if(m && p){ p.src = src; m.style.display = 'flex'; }
}
window.addEventListener('keydown', e => {
  if(e.key === 'Escape'){
    const m = document.getElementById('imgModal');
    if(m && m.style.display === 'flex') m.style.display = 'none';
  }
});

/* --- ROLE SWITCHER & SIDEBAR NAVIGATION --- */
let CURRENT_ROLE = 'teacher';
let FULL_MODE = new URLSearchParams(window.location.search).get('mode') === 'full';

function applyFeatureMode(isFull){
  FULL_MODE = !!isFull;
  document.body.classList.toggle('mode-core', !FULL_MODE);
  document.body.classList.toggle('mode-full', FULL_MODE);
  const foot = document.getElementById('modeFootText');
  if(foot) foot.textContent = FULL_MODE ? 'M43 Full Mode (All Extensions)' : 'M43 Teacher Studio · nuScenes-mini';
  if(!FULL_MODE){
    CURRENT_ROLE = 'teacher';
    document.body.classList.remove('role-student');
    document.body.classList.add('role-teacher');
    const badge = document.getElementById('roleTopBadge');
    if(badge){ badge.className = 'pill amber'; badge.textContent = 'TEACHER STUDIO'; }
    syncViewerAccess();
  }
}

function setRole(role){
  if(!FULL_MODE && role === 'student') return;
  CURRENT_ROLE = role;
  document.body.classList.remove('role-student', 'role-teacher');
  document.body.classList.add(`role-${role}`);
  const bStu = document.getElementById('btnRoleStudent');
  const bTea = document.getElementById('btnRoleTeacher');
  bStu.classList.toggle('active', role === 'student');
  bTea.classList.toggle('active', role === 'teacher');
  bStu.setAttribute('aria-pressed', role === 'student' ? 'true' : 'false');
  bTea.setAttribute('aria-pressed', role === 'teacher' ? 'true' : 'false');
  document.getElementById('roleSubTitle').textContent = role === 'student' ? 'Cổng Tự Học 3D (Học Viên)' : 'Công Cụ Giảng Viên & QA 3D';
  const badge = document.getElementById('roleTopBadge');
  if(badge){
    badge.className = role === 'student' ? 'pill' : 'pill amber';
    badge.textContent = role === 'student' ? 'CHẾ ĐỘ HỌC VIÊN' : 'TEACHER STUDIO';
  }
  if(role === 'student'){
    switchGradeSub('single');
    openTab('t-learn');
  } else {
    openTab('t-packs');
  }
  syncViewerAccess();
}

function syncViewerAccess(){
  const locked = (FULL_MODE && CURRENT_ROLE === 'student' && !ACTIVE_DIFF);
  const lockEl = document.getElementById('studentViewerLock');
  const mainEl = document.getElementById('viewerMainWrap');
  if(lockEl) lockEl.style.display = locked ? 'block' : 'none';
  if(mainEl) mainEl.style.display = locked ? 'none' : 'block';
  return !locked;
}

/* Menu trượt cho màn hình nhỏ (<= 1024px): mở bằng nút ☰, đóng bằng lớp phủ / Esc / chọn mục */
const NAV_BREAK = window.matchMedia('(max-width: 1024px)');
function navIsDrawer(){ return NAV_BREAK.matches; }
function openNav(){
  if(!navIsDrawer()) return;
  document.body.classList.add('nav-open');
  document.getElementById('btnNav').setAttribute('aria-expanded', 'true');
  const first = document.querySelector('#sidebar .nav-btn.active') || document.querySelector('#sidebar .nav-btn');
  if(first) setTimeout(() => first.focus(), 30);
}
function closeNav(restoreFocus){
  if(!document.body.classList.contains('nav-open')) return;
  document.body.classList.remove('nav-open');
  const b = document.getElementById('btnNav');
  b.setAttribute('aria-expanded', 'false');
  if(restoreFocus) b.focus();
}
function toggleNav(){ document.body.classList.contains('nav-open') ? closeNav(true) : openNav(); }
NAV_BREAK.addEventListener('change', () => closeNav());
window.addEventListener('keydown', e => { if(e.key === 'Escape') closeNav(true); });

function openTab(tabId){
  closeNav();
  try { localStorage.setItem('m43_tab', tabId); } catch(_) {}
  document.querySelectorAll('.nav-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tabId));
  document.querySelectorAll('.pane').forEach(p => p.classList.toggle('active', p.id === tabId));
  if(tabId === 't-grade' && CURRENT_ROLE === 'student') switchGradeSub('single');
  if(tabId === 't-viewer'){
    if(syncViewerAccess() && !vData) loadScene();
  }
}
document.querySelectorAll('.nav-btn').forEach(b => b.addEventListener('click', () => openTab(b.dataset.tab)));

function switchGradeSub(mode){
  if(CURRENT_ROLE === 'student') mode = 'single';   // học viên chỉ có chấm 1 file
  const panes = {cvat: ['stCvat', 'gradeCvatPane', 'block'], single: ['stSingle', 'gradeSinglePane', 'grid'], batch: ['stBatch', 'gradeBatchPane', 'block']};
  Object.keys(panes).forEach(k => {
    const [btn, pane, disp] = panes[k];
    document.getElementById(btn).classList.toggle('active', k === mode);
    document.getElementById(pane).style.display = k === mode ? disp : 'none';
  });
  if(mode === 'cvat') renderGradeTable();
}

/* --- STATUS, ADAPTERS & PACKS --- */
function getActivePack(){
  return ALL_PACKS.find(p => p.id === ACTIVE_PACK_ID) || ALL_PACKS[0];
}

function renderAdapters(){
  const wrap = document.getElementById('adapterGrid');
  const tagMap = { nuscenes: '6-CAM · GT', kitti: 'KITTI · GT', custom_pcd: 'RAW · NO GT' };
  wrap.innerHTML = ALL_ADAPTERS.map(a => `
    <div class="adapter-card ${a.id === ACTIVE_ADAPTER ? 'active' : ''}" role="button" tabindex="0" onclick="selectAdapter('${a.id}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();selectAdapter('${a.id}');}">
      <div class="a-title"><span>${a.name}</span><span class="pill" style="margin-left:auto;font-size:10px;padding:1px 7px;">${tagMap[a.id]||'PLUGIN'}</span></div>
      <div class="a-desc">${a.description}</div>
    </div>
  `).join('');
  const cur = ALL_ADAPTERS.find(a => a.id === ACTIVE_ADAPTER);
  if(cur){
    document.getElementById('dsPath').value = cur.default_path;
    document.getElementById('dsVer').style.display = (ACTIVE_ADAPTER === 'nuscenes') ? 'inline-block' : 'none';
    document.getElementById('wrapMultiCam').style.display = (ACTIVE_ADAPTER === 'nuscenes') ? 'inline-flex' : 'none';
  }
}

function selectAdapter(id){
  ACTIVE_ADAPTER = id;
  renderAdapters();
  if(SCAN_CACHE[id]){
    document.getElementById('sceneScanWrap').innerHTML = SCAN_CACHE[id];
  } else {
    document.getElementById('sceneScanWrap').innerHTML = '<div class="muted" style="padding:12px;">Bấm <strong>🔍 Quét dữ liệu</strong> để nạp danh sách scene từ nguồn này.</div>';
  }
}

function populatePackSelectors(){
  const sel = document.getElementById('activePackSelect');
  sel.innerHTML = ALL_PACKS.map(p => `<option value="${p.id}" ${p.id===ACTIVE_PACK_ID?'selected':''}>${p.label} (${p.student_zips.length} đề)</option>`).join('');
  document.getElementById('packCount').textContent = ALL_PACKS.length;

  document.getElementById('allPacksWrap').innerHTML = `<table>
    <thead><tr><th>Tên Bộ Đề</th><th>Thư mục</th><th class="nowrap">Gói ZIP</th><th></th></tr></thead>
    <tbody>${ALL_PACKS.map(p => `<tr style="${p.id===ACTIVE_PACK_ID?'background:rgba(56,189,248,0.1);':''}">
      <td><strong>${p.label}</strong></td>
      <td><code class="path-cell" title="${p.rel_root}">${p.rel_root}</code></td>
      <td class="nowrap">${p.student_zips.length} stu / ${p.teacher_zips.length} tea</td>
      <td class="nowrap"><button class="btn sm ${p.id===ACTIVE_PACK_ID?'primary':''}" onclick="selectPack('${p.id}')">${p.id===ACTIVE_PACK_ID?'✔ Đang chọn':'Chọn'}</button></td>
    </tr>`).join('')}</tbody></table>`;

  renderActivePackDetails();
}

function selectPack(pid){
  ACTIVE_PACK_ID = pid;
  document.getElementById('activePackSelect').value = pid;
  populatePackSelectors();
  if(document.getElementById('t-viewer').classList.contains('active')) loadScene();
}
function onPackChange(){ selectPack(document.getElementById('activePackSelect').value); }

function renderActivePackDetails(){
  const p = getActivePack();
  if(!p) return;
  try { localStorage.setItem('m43_pack', ACTIVE_PACK_ID); } catch(_) {}
  document.getElementById('activePackMeta').textContent = `${p.rel_root}/ · ${p.student_zips.length} Student · ${p.teacher_zips.length} Teacher`;

  const sceneIds = (p.teacher_zips.length ? p.teacher_zips.map(z => z.replace(/_teacher\.zip$/, '')) : p.student_zips.map(z => z.replace(/_student\.zip$/, '')));
  const optHtml = sceneIds.map(s => `<option value="${s}">${s}</option>`).join('');
  document.getElementById('cvatScene').innerHTML = optHtml;
  document.getElementById('gradeScene').innerHTML = optHtml;
  document.getElementById('vScene').innerHTML = optHtml;
  document.getElementById('consScene').innerHTML = `<option value="">(Không chọn — chỉ QA hộp 3D)</option>` + optHtml;

  const teaHtml = p.teacher_zips.map(z => `<option value="${z}">${z}</option>`).join('');
  document.getElementById('teacherSelect').innerHTML = teaHtml;
  document.getElementById('batchTeacherSelect').innerHTML = teaHtml;

  if(p.manifest && p.manifest.packs){
    document.getElementById('packTableWrap').innerHTML = `<table>
      <thead><tr><th>Gói ZIP</th><th>Frames / Ảnh</th><th>Size</th><th>SHA-256</th><th>Tải</th></tr></thead>
      <tbody>${p.manifest.packs.map(x => `<tr>
        <td><code>${x.scene_id}_${x.role}.zip</code></td>
        <td>${x.pcd_count} / ${x.image_count}</td>
        <td>${x.size_mb} MB</td>
        <td><code>${x.sha256.slice(0,10)}...</code></td>
        <td><a class="btn sm" aria-label="Tải ${x.scene_id}_${x.role}.zip" href="/files/${x.file.replace(/\\/g,'/')}" download>Tải</a></td>
      </tr>`).join('')}</tbody></table>`;
  } else {
    const zlist = [...p.student_zips.map(z => `student/${z}`), ...p.teacher_zips.map(z => `teacher/${z}`)];
    document.getElementById('packTableWrap').innerHTML = zlist.length
      ? zlist.map(z => `<div style="margin-bottom:4px;"><code>${p.rel_root}/${z}</code> <a class="btn sm" href="/files/${p.rel_root}/${z}" download>⬇</a></div>`).join('')
      : '<span class="muted">Bộ đề này chưa có file ZIP.</span>';
  }
}

async function refreshStatus(selectId){
  const res = await fetch('/api/status');
  const st = await res.json();
  const urlFull = new URLSearchParams(window.location.search).get('mode') === 'full';
  applyFeatureMode(Boolean(st.full_mode || urlFull));
  document.getElementById('envBadge').innerHTML = st.in_docker
    ? '<span class="pill cyan">Docker Container</span>'
    : '<span class="pill">Local Python</span>';
  const ns = document.getElementById('nuscStatus');
  ns.textContent = st.nuscenes_ready ? 'nuScenes-mini sẵn sàng' : 'Chưa có data/nuScenes-mini';
  ALL_ADAPTERS = st.adapters || [];
  ALL_PACKS = st.packs || [];
  if(selectId){
    ACTIVE_PACK_ID = selectId;
  } else if(ACTIVE_PACK_ID === 'default'){
    let saved = null;
    try { saved = localStorage.getItem('m43_pack'); } catch(_) {}
    if(saved && ALL_PACKS.some(p => p.id === saved)) ACTIVE_PACK_ID = saved;
    else if(ALL_PACKS.some(p => p.id === 'Demo_6Cam_Full')) ACTIVE_PACK_ID = 'Demo_6Cam_Full';
  }
  renderAdapters();
  populatePackSelectors();
}

/* --- SECTION 1: SCAN & BUILD --- */
async function scanDataset(){
  const btn = document.getElementById('btnScan');
  setBtnLoading(btn, true, 'Đang quét...');
  const wrap = document.getElementById('sceneScanWrap');
  wrap.innerHTML = '<div class="muted" style="padding:12px;"><span class="spinner"></span>Đang quét nguồn dữ liệu...</div>';
  try {
    const res = await fetch('/api/dataset/scan', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({
        adapter: ACTIVE_ADAPTER,
        dataroot: document.getElementById('dsPath').value.trim(),
        version: document.getElementById('dsVer').value.trim()
      })
    });
    const d = await res.json();
    if(!d.ok){ wrap.innerHTML = `<div style="padding:12px; color:var(--red);">✘ ${d.error}</div>`; return; }
    const html = `<table>
      <thead><tr><th>Chọn</th><th class="nowrap">Scene / Đoạn</th><th class="nowrap">Frames</th><th>Nhãn / Điều kiện</th><th>Mô tả</th></tr></thead>
      <tbody>${d.scenes.map((s,i) => `<tr>
        <td><input type="checkbox" class="sc-chk" value="${s.name}" ${i<2?'checked':''} /></td>
        <td class="nowrap"><code>${s.name}</code></td>
        <td class="nowrap">${s.nbr_samples}</td>
        <td class="nowrap"><span style="color:var(--amber); font-size:12px;">${s.tags}</span></td>
        <td class="muted">${s.description}</td>
      </tr>`).join('')}</tbody></table>`;
    SCAN_CACHE[ACTIVE_ADAPTER] = html;
    wrap.innerHTML = html;
  } finally { setBtnLoading(btn, false); }
}

async function runBuildPackSet(){
  const selected = Array.from(document.querySelectorAll('.sc-chk:checked')).map(el => el.value);
  const packName = document.getElementById('newPackName').value.trim() || `${ACTIVE_ADAPTER}_${new Date().toISOString().slice(11,19).replace(/:/g,'')}`;
  const body = {
    adapter: ACTIVE_ADAPTER,
    pack_name: packName,
    dataroot: document.getElementById('dsPath').value.trim(),
    version: document.getElementById('dsVer').value.trim(),
    selected_scenes: selected,
    max_keyframes: +document.getElementById('optMaxKf').value || 40,
    min_lidar_pts: +document.getElementById('optMinPts').value || 5,
    max_distance_m: +document.getElementById('optMaxDist').value || 60,
    multi_cam: document.getElementById('optMultiCam').checked,
    verify: document.getElementById('optVerify').checked
  };
  const btn = document.getElementById('btnBuild');
  const log = document.getElementById('buildLog');
  document.getElementById('buildLogBox').open = true;
  setBtnLoading(btn, true, 'Đang đóng gói...');
  let sec = 0;
  log.textContent = `⏳ Đang đóng gói bộ đề mới [${packName}] từ nguồn ${ACTIVE_ADAPTER} (0s)...`;
  const tm = setInterval(() => { sec++; log.textContent = `⏳ Đang đóng gói bộ đề mới [${packName}] (${sec}s)... không ghi đè bộ cũ...`; }, 1000);
  try {
    const res = await fetch('/api/build_pack_set', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body) });
    const d = await res.json();
    log.textContent = `[pack=${d.pack_id || ''}] [exit=${d.returncode}] (${sec}s)\n${d.stdout || ''}${d.stderr ? '\n--- STDERR ---\n' + d.stderr : ''}`;
    if(d.ok && d.pack_id){
      document.getElementById('newPackName').value = '';
      await refreshStatus(d.pack_id);
    }
  } catch(e){ log.textContent = '✘ Lỗi: ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); }
}

async function runSelfTest(){
  const log = document.getElementById('buildLog');
  document.getElementById('buildLogBox').open = true;
  log.textContent = '⏳ Đang chạy Self-Test (0 GT Leak)...';
  const res = await fetch('/api/selftest', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const d = await res.json();
  log.textContent = `[exit=${d.returncode}]\n${d.stdout || ''}${d.stderr || ''}`;
}

/* --- SECTION 2: CVAT LOCAL & ONLINE --- */
function setCvatPreset(mode){
  document.getElementById('cvatUrl').value = (mode === 'online') ? 'https://app.cvat.ai' : 'http://localhost:8080';
  markCvatPreset();
}
function markCvatPreset(){
  const online = /app\.cvat\.ai/i.test(document.getElementById('cvatUrl').value);
  document.getElementById('btnPresetLocal').className = online ? 'btn sm' : 'btn sm primary';
  document.getElementById('btnPresetOnline').className = online ? 'btn sm primary' : 'btn sm';
}

function cvatCreds(){
  return {
    pack_id: ACTIVE_PACK_ID,
    base_url: document.getElementById('cvatUrl').value.trim(),
    username: document.getElementById('cvatUser').value.trim(),
    password: document.getElementById('cvatPass').value,
    api_token: document.getElementById('cvatToken').value.trim(),
    org: document.getElementById('cvatOrg').value.trim()
  };
}

function renderCvatTasks(tasks){
  const btnBatch = document.getElementById('btnCvatBatch');
  if(!tasks || !tasks.length){
    document.getElementById('cvatTaskTable').innerHTML = '<span class="muted">Chưa có Task nào trên CVAT.</span>';
    btnBatch.style.display = 'none';
    return;
  }
  btnBatch.style.display = 'inline-flex';
  document.getElementById('cvatTaskTable').innerHTML = `<table>
    <thead><tr><th><input type="checkbox" onchange="document.querySelectorAll('.cvat-t-chk').forEach(c=>c.checked=this.checked)" /></th><th>ID</th><th>Tên Task</th><th>Frames</th><th>Thao tác</th></tr></thead>
    <tbody>${tasks.map(t => {
      const isAns = String(t.name).startsWith('M43-ANSWER-');   // task đáp án của giảng viên: không chấm
      return `<tr>
      <td>${isAns ? '' : `<input type="checkbox" class="cvat-t-chk" value="${t.id}" />`}</td>
      <td><strong>#${t.id}</strong></td>
      <td>${esc(t.name)} ${isAns ? '<span class="pill amber">Đáp án</span>' : (t.assignee ? `<span class="pill">${esc(t.assignee)}</span>` : '')}</td>
      <td>${t.size}</td>
      <td style="white-space:nowrap;">
        <a class="btn sm" href="${esc(t.url)}" target="_blank">🔗 Mở</a>
        ${isAns ? `<button class="btn sm" onclick="cvatDeleteAnswer(${t.id}, '${String(t.name).replace(/'/g,'')}')">Xóa</button>` : `<button class="btn green sm" onclick="cvatGradeTask(${t.id}, '${String(t.name).replace(/'/g,'')}')">🎓 Chấm</button>`}
      </td>
    </tr>`; }).join('')}</tbody></table>`;
}

/* Nút Kết nối <-> Ngắt kết nối. Ngắt: xóa mật khẩu / token khỏi ô nhập và khỏi tab, ẩn dữ liệu lớp (dữ liệu vẫn nằm trên đĩa) */
function cvatConnToggle(){ CVAT_ONLINE ? cvatDisconnect() : cvatConnect(); }
function cvatDisconnect(){
  try { sessionStorage.removeItem('m43_cvat_secret'); } catch(_) {}
  document.getElementById('cvatPass').value = '';
  document.getElementById('cvatToken').value = '';
  CVAT_USER = ''; CVAT_MEMBERS = [];
  setCvatOnline(false); renderMembers();
  document.getElementById('cvatConnMsg').innerHTML = 'Đã ngắt kết nối. Mật khẩu / token đã được xóa khỏi tab này. Nhập lại rồi bấm <strong>Kết nối</strong> để tiếp tục.';
  document.getElementById('cvatLog').textContent = 'Đã ngắt kết nối CVAT.';
}
async function cvatConnect(){
  const log = document.getElementById('cvatLog'), msg = document.getElementById('cvatConnMsg'), btn = document.getElementById('btnCvatConn');
  const creds = cvatCreds();
  saveCvatForm();
  setCvatOnline(false);   // đang đổi / nối lại tài khoản: bỏ dữ liệu lớp cũ khỏi màn hình
  setBtnLoading(btn, true, 'Đang kết nối...');
  let sec = 0;
  msg.innerHTML = `<span style="color:var(--cyan);font-weight:700;"><span class="spinner"></span>Đang kết nối tới ${creds.base_url} (0s)...</span>`;
  log.textContent = `⏳ Đang đăng nhập & tải danh sách Task từ ${creds.base_url}...`;
  const tm = setInterval(() => { sec++; msg.innerHTML = `<span style="color:var(--cyan);font-weight:700;"><span class="spinner"></span>Đang kết nối tới ${creds.base_url} (${sec}s)...</span>`; }, 1000);
  try {
    const res = await fetch('/api/cvat/connect', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(creds) });
    const d = await res.json();
    if(d.ok){
      msg.innerHTML = `<span style="color:var(--green);font-weight:700;">✔ Đã kết nối ${esc(d.base_url)}${d.org ? ' · tổ chức ' + esc(d.org) : ''} (${d.tasks.length} Task, ${(d.members||[]).length} thành viên)</span>`;
      log.textContent = `✔ Kết nối CVAT thành công (${sec}s)! Đã tải ${d.tasks.length} Task.` + (d.recovered ? `
↺ Đã khôi phục ${d.recovered} bài đã giao từ CVAT.` : '') + (d.warning ? `\n⚠ ${d.warning}` : '');
      renderCvatTasks(d.tasks);
      CVAT_MEMBERS = d.members || [];
      CVAT_ASSIGN = d.assignments || [];
      CVAT_USER = d.username || '';
      CVAT_ONLINE = true; CVAT_ONLINE_URL = d.base_url;
      if(d.last_run){ LAST_RUN = d.last_run; document.getElementById('cvatGradeOut').innerHTML = renderRunHtml(d.last_run); }
      renderMembers(); renderAssignments();
    } else {
      setCvatOnline(false);
      msg.innerHTML = `<span style="color:var(--red);">✘ ${d.error}</span>`;
      log.textContent = '✘ ' + d.error;
    }
  } catch(e){ setCvatOnline(false); msg.innerHTML = `<span style="color:var(--red);">✘ ${e}</span>`; log.textContent = '✘ ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); updateConnChip(); }
}

async function cvatAssignStudent(){
  const log = document.getElementById('cvatLog'), btn = document.getElementById('btnAssignStu');
  const stuName = document.getElementById('cvatStudentName').value.trim();
  if(!stuName){
    log.textContent = '⚠ Hãy nhập Tên học viên / Mã lớp trước khi tạo Task giao bài (vd: NguyenVanA).';
    document.getElementById('cvatStudentName').focus();
    return;
  }
  setBtnLoading(btn, true, 'Đang tạo Task...');
  let sec = 0;
  const tm = setInterval(() => { sec++; log.textContent = `⏳ Đang tạo Task Student & upload ZIP (${sec}s)...`; }, 1000);
  try {
    const payload = Object.assign(cvatCreds(), { scene_id: document.getElementById('cvatScene').value, student_name: stuName });
    const res = await fetch('/api/cvat/assign_student', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    log.textContent = d.ok ? `✔ ĐÃ GIAO BÀI (${sec}s)!\n• Task #${d.task_id}: ${d.task_name}\n• Link: ${d.url}` : ('✘ ' + d.error);
    if(d.tasks) renderCvatTasks(d.tasks);
  } catch(e){ log.textContent = '✘ ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); }
}

async function cvatCreateTeacher(){
  const log = document.getElementById('cvatLog'), btn = document.getElementById('btnCreateTea');
  setBtnLoading(btn, true, 'Đang tạo Đáp Án...');
  let sec = 0;
  const tm = setInterval(() => { sec++; log.textContent = `⏳ Đang tạo Task Đáp Án & nạp GT 3D (${sec}s)...`; }, 1000);
  try {
    const payload = Object.assign(cvatCreds(), { scene_id: document.getElementById('cvatScene').value });
    const res = await fetch('/api/cvat/create_teacher', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    log.textContent = d.ok ? (d.existed ? `ℹ Task đáp án này đã có sẵn, không tạo thêm.
• Task #${d.task_id}: ${d.task_name}
• Link: ${d.url}` : `✔ ĐÃ TẠO TASK ĐÁP ÁN (${sec}s)!
• Task #${d.task_id}: ${d.task_name}
• Link: ${d.url}`) : ('✘ ' + d.error);
    if(d.tasks) renderCvatTasks(d.tasks);
  } catch(e){ log.textContent = '✘ ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); }
}

async function cvatCreateQaPair(){
  const log = document.getElementById('cvatLog'), btn = document.getElementById('btnCreatePair');
  setBtnLoading(btn, true, 'Đang tạo cặp A+B...');
  let sec = 0;
  const tm = setInterval(() => { sec++; log.textContent = `⏳ Đang nhân bản 2 Task độc lập cho Người A & B (${sec}s)...`; }, 1000);
  try {
    const payload = Object.assign(cvatCreds(), {
      scene_id: document.getElementById('cvatScene').value,
      annotator_a: document.getElementById('qaNameA').value.trim() || 'NguoiA',
      annotator_b: document.getElementById('qaNameB').value.trim() || 'NguoiB'
    });
    const res = await fetch('/api/cvat/create_qa_pair', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    if(d.ok){
      log.textContent = `✔ ĐÃ TẠO CẶP TASK QA CHÉO (${sec}s)!\n` + d.created.map(c => `• ${c.who}: Task #${c.task_id} -> ${c.url}`).join('\n');
      if(d.tasks) renderCvatTasks(d.tasks);
    } else { log.textContent = '✘ ' + d.error; }
  } catch(e){ log.textContent = '✘ ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); }
}

async function cvatGradeTask(taskId, taskName){
  const log = document.getElementById('cvatLog'), out = document.getElementById('cvatGradeOut');
  let sec = 0;
  out.innerHTML = `<div class="alert-cyan"><span class="spinner"></span>Đang xuất bài từ CVAT Task #${taskId} &amp; chấm tự động...</div>`;
  const tm = setInterval(() => { sec++; log.textContent = `⏳ Đang kéo & chấm Task #${taskId} (${sec}s)...`; }, 1000);
  try {
    const payload = Object.assign(cvatCreds(), { task_id: taskId, scene_id: document.getElementById('cvatScene').value });
    const res = await fetch('/api/cvat/grade_task', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    if(d.ok){
      const sc = d.report_json?.score_100;
      log.textContent = `✔ ĐÃ CHẤM XONG TASK #${taskId} (${sec}s) — ĐIỂM: ${sc !== undefined ? sc.toFixed(1) + '/100' : 'OK'}`;
      out.innerHTML = renderGradeCardHtml(d, `KẾT QUẢ CHẤM TASK #${taskId} — ${taskName || ''}`, taskName || `Task #${taskId}`);
    } else {
      log.textContent = '✘ ' + (d.error || d.stderr);
      out.innerHTML = `<div class="alert-red">✘ ${d.error || d.stderr}</div>`;
    }
  } catch(e){ log.textContent = '✘ ' + e; }
  finally { clearInterval(tm); }
}

async function cvatBatchGrade(){
  const tids = Array.from(document.querySelectorAll('.cvat-t-chk:checked')).map(c => +c.value);
  const out = document.getElementById('cvatGradeOut');
  if(!tids.length){ out.innerHTML = '<div class="alert-red">⚠ Hãy tích chọn ít nhất 1 Task trong bảng phía trên để chấm hàng loạt.</div>'; return; }
  const btn = document.getElementById('btnCvatBatch');
  setBtnLoading(btn, true, `Đang chấm ${tids.length} Task...`);
  out.innerHTML = `<div class="alert-cyan"><span class="spinner"></span>Đang kéo &amp; chấm ${tids.length} Task từ CVAT + Quét chống chép bài...</div>`;
  try {
    const payload = Object.assign(cvatCreds(), { task_ids: tids, scene_id: document.getElementById('cvatScene').value });
    const res = await fetch('/api/cvat/batch_grade', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    out.innerHTML = d.ok ? renderBatchHtml(d) : `<div class="alert-red">✘ ${d.error}</div>`;
  } finally { setBtnLoading(btn, false); }
}


/* --- Hộp thoại xác nhận / thông báo dùng chung (thay confirm()/alert()) --- */
const DLG_ICONS = {
  danger: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v5M14 11v5"/></svg>',
  warn: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/></svg>',
  info: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/></svg>'
};
/* m43Confirm({title, message, items, note, confirmText, cancelText, tone}) -> Promise<boolean>
   tone: 'danger' (xóa, không hoàn tác) | 'warn' | 'info'. Với danger/warn, focus mặc định ở nút Hủy. */
function m43Confirm(o){ return m43Dialog(Object.assign({cancelText: 'Hủy', tone: 'info', confirmText: 'Đồng ý'}, o)); }
function m43Alert(o){ return m43Dialog(Object.assign({cancelText: '', tone: 'info', confirmText: 'Đã hiểu'}, o)).then(() => undefined); }
function m43Dialog(o){
  return new Promise(resolve => {
    const dlg = document.getElementById('m43Dialog');
    if(!dlg || typeof dlg.showModal !== 'function'){ resolve(o.cancelText ? window.confirm([o.title, o.message].filter(Boolean).join('\n')) : (window.alert(o.title + ' ' + (o.message || '')), true)); return; }
    const tone = o.tone || 'info';
    dlg.dataset.tone = tone;
    document.getElementById('m43DlgIcon').innerHTML = DLG_ICONS[tone] || DLG_ICONS.info;
    document.getElementById('m43DlgTitle').textContent = o.title || '';
    document.getElementById('m43DlgDesc').textContent = o.message || '';
    document.getElementById('m43DlgNote').textContent = o.note || '';
    const list = document.getElementById('m43DlgList');
    list.innerHTML = (o.items || []).map(x => `<li>${esc(x)}</li>`).join('');
    const ok = document.getElementById('m43DlgOk'), cancel = document.getElementById('m43DlgCancel');
    ok.textContent = o.confirmText || 'Đồng ý';
    ok.className = 'btn ' + (tone === 'danger' ? 'danger' : (tone === 'warn' ? 'amber' : 'primary'));
    cancel.textContent = o.cancelText || '';
    cancel.style.display = o.cancelText ? '' : 'none';
    ok.onclick = () => dlg.close('ok');
    cancel.onclick = () => dlg.close('cancel');
    dlg.onclick = e => { if(e.target === dlg && o.cancelText) dlg.close('cancel'); };   // bấm ra ngoài = hủy
    dlg.addEventListener('close', () => resolve(dlg.returnValue === 'ok'), {once: true});
    dlg.returnValue = '';
    dlg.showModal();
    (o.cancelText && tone !== 'info' ? cancel : ok).focus();   // thao tác nguy hiểm: mặc định focus vào Hủy
  });
}

/* --- CVAT: giao bài theo tổ chức, thu hồi / chốt, kéo về chấm cả lớp; trạng thái lưu ở server --- */
let CVAT_MEMBERS = [], CVAT_ASSIGN = [], CVAT_EXTRA = [];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function saveCvatForm(){
  try {
    localStorage.setItem('m43_cvat', JSON.stringify({
      url: document.getElementById('cvatUrl').value.trim(),
      org: document.getElementById('cvatOrg').value.trim(),
      user: document.getElementById('cvatUser').value.trim()
    }));
    // mật khẩu / token chỉ giữ trong tab này (F5 không mất, đóng tab là xóa), không bao giờ ghi ra đĩa
    sessionStorage.setItem('m43_cvat_secret', JSON.stringify({
      pass: document.getElementById('cvatPass').value,
      token: document.getElementById('cvatToken').value.trim()
    }));
  } catch(_) {}
}
function restoreCvatForm(){
  let hasSecret = false;
  try {
    const f = JSON.parse(localStorage.getItem('m43_cvat') || 'null');
    if(f){
      document.getElementById('cvatUrl').value = f.url || document.getElementById('cvatUrl').value;
      document.getElementById('cvatOrg').value = f.org || '';
      document.getElementById('cvatUser').value = f.user || '';
    }
    const sec = JSON.parse(sessionStorage.getItem('m43_cvat_secret') || 'null');
    if(sec){
      document.getElementById('cvatPass').value = sec.pass || '';
      document.getElementById('cvatToken').value = sec.token || '';
      hasSecret = !!(sec.token || (sec.pass && f && f.user));
    }
  } catch(_) {}
  markCvatPreset();
  return hasSecret;
}
function normBase(u){ return String(u || '').trim().replace(/\/+$/, '').toLowerCase(); }

function renderMembers(){
  const box = document.getElementById('cvatMembers');
  if(!box) return;
  const scene = document.getElementById('cvatScene').value;
  const have = new Set(CVAT_ASSIGN.filter(a => a.pack_id === ACTIVE_PACK_ID && a.scene_id === scene && (a.state === 'assigned' || a.state === 'closed')).map(a => a.user_id));
  const known = new Set(CVAT_MEMBERS.map(m => m.username.toLowerCase()));
  const showAll = document.getElementById('cvatShowAll').checked;
  const rows = [...CVAT_MEMBERS.filter(m => showAll || m.role === 'worker'), ...CVAT_EXTRA.filter(u => !known.has(u.toLowerCase())).map(u => ({user_id: null, username: u, name: '', role: 'nhập tay'}))];
  if(!rows.length){ box.innerHTML = CVAT_MEMBERS.length ? '<span class="muted">Tổ chức chưa có học viên (role worker). Mời học viên vào tổ chức trên CVAT, hoặc nhập username bên dưới.</span>' : '<span class="muted">Kết nối CVAT và nhập tổ chức để tải danh sách học viên, hoặc nhập username bên dưới.</span>'; return; }
  box.innerHTML = rows.map(m => {
    const done = m.user_id && have.has(m.user_id);
    return `<label style="display:flex;gap:8px;align-items:center;padding:3px 0;">
      <input type="checkbox" class="cvat-m-chk" data-user="${esc(m.username)}" data-uid="${m.user_id ?? ''}" ${done ? 'disabled' : ''} />
      <strong>${esc(m.username)}</strong> <span class="muted">${esc(m.name)}</span> <span class="pill">${esc(m.role)}</span>
      ${done ? '<span class="pill cyan">đã giao</span>' : ''}</label>`;
  }).join('');
}
function addManualStudent(){
  const inp = document.getElementById('cvatExtraUser');
  const u = inp.value.trim();
  if(!u) return;
  if(!CVAT_EXTRA.includes(u)) CVAT_EXTRA.push(u);
  inp.value = '';
  renderMembers();
  const chk = Array.from(document.querySelectorAll('.cvat-m-chk')).find(c => c.dataset.user === u);
  if(chk) chk.checked = true;
}

function asgStatus(a){
  if(a.missing) return '<span class="pill red">Task đã bị xóa</span>';
  if(a.state === 'revoked') return '<span class="pill amber">Đã thu hồi</span>';
  if(a.state === 'closed') return '<span class="pill cyan">Đã chốt</span>';
  const m = {'new': 'Chưa làm', 'in progress': 'Đang làm', 'completed': 'Học viên báo xong', 'rejected': 'Bị trả lại'};
  const txt = m[a.job_state] || 'Đã giao';
  const col = a.job_state === 'completed' ? '' : (a.job_state === 'in progress' ? 'cyan' : 'amber');
  return `<span class="pill ${col}">${txt}</span>${a.refresh_error ? ' <span class="muted" title="' + esc(a.refresh_error) + '">⚠</span>' : ''}`;
}
function renderAssignments(){
  renderGradeTable(); updateConnChip();
  const box = document.getElementById('cvatAssignTable');
  if(!box) return;
  const list = CVAT_ASSIGN;
  /* Mục 2 là nơi quản lý (cần CVAT): chưa kết nối thì không hiện bản lưu cũ để khỏi nhầm trạng thái. Điểm đã lưu xem ở Mục 3. */
  if(!CVAT_ONLINE){ box.innerHTML = '<span class="muted">Kết nối CVAT để xem và quản lý bài đã giao của lớp bạn.</span>'; return; }
  if(!list.length){ box.innerHTML = '<span class="muted">Chưa giao bài nào cho tổ chức / CVAT này.</span>'; return; }
  const keep = new Set(selectedAssignIds());   // giữ nguyên các ô đã tích khi bảng tự cập nhật
  box.innerHTML = `<table>
    <thead><tr><th><input type="checkbox" onchange="document.querySelectorAll('.cvat-a-chk').forEach(c=>c.checked=this.checked)" /></th>
    <th>Học viên</th><th>Task</th><th>Trạng thái</th><th>Điểm</th></tr></thead>
    <tbody>${list.map(a => {
      const g = a.last_grade;
      const grade = g ? `<strong title="Xem chi tiết ở mục 3. Chấm Bài">${Number(g.score).toFixed(1)}</strong>` : '<span class="muted">—</span>';
      return `<tr><td><input type="checkbox" class="cvat-a-chk" value="${esc(a.id)}" ${keep.has(a.id) ? 'checked' : ''} /></td>
        <td><strong class="asg-user" title="${esc(a.username)}">${esc(a.username)}</strong></td>
        <td class="nowrap" title="Bộ đề: ${esc(a.pack_id)}"><a href="${esc(a.url)}" target="_blank">#${a.task_id}</a><div class="muted" style="font-size:11px;">${esc(a.scene_id)}</div></td>
        <td>${asgStatus(a)}</td><td class="nowrap">${grade}</td></tr>`;
    }).join('')}</tbody></table>`;
}
/* /files/<đường dẫn>.md  ->  trang báo cáo đã dựng HTML (/report?file=...) */
function reportHref(u){
  const m = /^\/files\/(.+\.md)$/i.exec(String(u || ''));
  return m ? '/report?file=' + encodeURIComponent(decodeURIComponent(m[1])) : u;
}
function asgNote(msg, kind){
  const el = document.getElementById('asgNote');
  if(!el) return;
  el.style.color = kind === 'err' ? 'var(--color-destructive)' : (kind === 'ok' ? 'var(--green)' : 'var(--muted)');
  el.textContent = msg || '';
}
/* --- Mục 3 > Từ CVAT: một bảng điểm duy nhất cho bài đã giao --- */
let LAST_RUN = null, GRADE_PRESEL = new Set(), CVAT_ONLINE = false, CVAT_ONLINE_URL = '', CVAT_USER = '';
const NEEDS_CVAT = ['asgAuto', 'btnAsgRefresh', 'btnAsgClose', 'btnAsgDelete', 'btnAsgRevoke', 'btnAsgGrade', 'btnCvatBatch',
                    'btnAssignBatch', 'btnCreateTea', 'btnAssignStu', 'btnCreatePair'];
/* Bài đã giao / điểm thuộc về tài khoản CVAT đang đăng nhập: chưa kết nối thì không hiện gì (mỗi giảng viên một lớp) */
function setCvatOnline(on, url){
  CVAT_ONLINE = !!on; if(url) CVAT_ONLINE_URL = url;
  if(!CVAT_ONLINE){
    CVAT_ASSIGN = []; LAST_RUN = null; GRADE_PRESEL = new Set();
    const out = document.getElementById('cvatGradeOut'); if(out) out.innerHTML = '';
    const tt = document.getElementById('cvatTaskTable'); if(tt) tt.innerHTML = 'Kết nối CVAT để tải danh sách Task.';
    const bb = document.getElementById('btnCvatBatch'); if(bb) bb.style.display = 'none';
    gradeNote('');
  }
  renderAssignments();
}
/* Chip "đã kết nối / chưa kết nối" + làm mờ các nút bắt buộc phải có CVAT (Diff, Báo cáo vẫn dùng được offline) */
function updateConnChip(){
  document.querySelectorAll('.conn-chip').forEach(el => {
    if(CVAT_ONLINE){ el.className = 'conn-chip pill'; el.textContent = '● Đã kết nối' + (CVAT_USER ? ' · ' + CVAT_USER : ''); el.title = CVAT_ONLINE_URL; }
    else {
      el.className = 'conn-chip pill amber';
      el.textContent = '○ Chưa kết nối CVAT';
      el.title = 'Kết nối ở Mục 2 để xem bài đã giao và điểm của lớp bạn.';
    }
  });
  const cb = document.getElementById('btnCvatConn');
  if(cb && !cb.querySelector('.spinner')){   // không đụng vào nút lúc đang quay "Đang kết nối..."
    cb.textContent = CVAT_ONLINE ? 'Ngắt kết nối' : 'Kết nối';
    cb.className = CVAT_ONLINE ? 'btn amber' : 'btn primary';
  }
  NEEDS_CVAT.forEach(id => {
    const b = document.getElementById(id);
    if(!b || b.querySelector('.spinner')) return;   // đang quay spinner: để setBtnLoading lo
    b.disabled = !CVAT_ONLINE;
  });
}
function gradeNote(msg, kind){
  const el = document.getElementById('gradeCvatNote');
  if(!el) return;
  el.style.color = kind === 'err' ? 'var(--color-destructive)' : (kind === 'ok' ? 'var(--green)' : 'var(--muted)');
  el.textContent = msg || '';
}
function selectedGradeIds(){ return Array.from(document.querySelectorAll('.cvat-g-chk:checked')).map(c => c.value); }
function onCvatSceneChange(){ const g = document.getElementById('gradeScene'); if(g) g.value = document.getElementById('cvatScene').value; renderMembers(); renderGradeTable(); }
function onGradeSceneChange(){ document.getElementById('cvatScene').value = document.getElementById('gradeScene').value; GRADE_PRESEL = new Set(); renderMembers(); renderGradeTable(); }
function gradeMetrics(a){
  const g = a.last_grade;
  let iou = g.iou3d, fn = g.fn, fp = g.fp;
  if(iou === undefined && LAST_RUN && LAST_RUN.id === g.run_id){   // bản lưu cũ chưa có chỉ số: lấy từ lần chấm gần nhất
    const r = (LAST_RUN.rows || []).find(x => x.ok && x.assignment_id === a.id);
    if(r){ iou = r.iou3d; fn = r.fn; fp = r.fp; }
  }
  return {iou: iou ?? null, fn: fn ?? null, fp: fp ?? null};
}
function renderGradeTable(){
  const box = document.getElementById('cvatGradeTable');
  if(!box) return;
  if(!CVAT_ONLINE){ box.innerHTML = '<span class="muted">Kết nối CVAT ở Mục 2 để xem bài đã giao và điểm của lớp bạn (mỗi giảng viên chỉ thấy lớp của tài khoản mình).</span>'; return; }
  const scene = document.getElementById('gradeScene').value;
  const list = CVAT_ASSIGN.filter(a => a.scene_id === scene);
  if(!list.length){
    box.innerHTML = `<span class="muted">${CVAT_ASSIGN.length ? `Chưa có bài nào của scene ${esc(scene)}.` : 'Chưa giao bài nào cho tổ chức / CVAT này.'} Giao bài ở Mục 2.</span>`;
    return;
  }
  const keep = new Set(selectedGradeIds()); GRADE_PRESEL.forEach(i => keep.add(i)); GRADE_PRESEL = new Set();
  box.innerHTML = `<table>
    <thead><tr><th><input type="checkbox" onchange="document.querySelectorAll('.cvat-g-chk').forEach(c=>c.checked=this.checked)" /></th>
    <th>Học viên</th><th>Task</th><th>Trạng thái</th><th>Điểm</th><th>F1</th><th>3D IoU</th><th>Sót / Thừa</th><th></th></tr></thead>
    <tbody>${list.map(a => {
      const g = a.last_grade, m = g ? gradeMetrics(a) : null;
      const cells = g
        ? `<td style="font-weight:800;">${Number(g.score).toFixed(1)}</td><td>${pct(g.f1)}</td><td>${m.iou ?? '—'}</td><td>${m.fn ?? '—'} / ${m.fp ?? '—'}</td>
           <td class="nowrap"><button class="btn sm primary" onclick="openVisualDiff('${esc(g.diff_id)}')">Soi lỗi</button> <a class="btn sm" href="${esc(reportHref(g.md_url))}" target="_blank">Báo cáo</a></td>`
        : '<td colspan="5"><span class="muted">Chưa chấm</span></td>';
      return `<tr><td><input type="checkbox" class="cvat-g-chk" value="${esc(a.id)}" ${keep.has(a.id) ? 'checked' : ''} /></td>
        <td><strong class="asg-user" title="${esc(a.username)}">${esc(a.username)}</strong></td>
        <td class="nowrap"><a href="${esc(a.url)}" target="_blank">#${a.task_id}</a></td>
        <td>${asgStatus(a)}</td>${cells}</tr>`;
    }).join('')}</tbody></table>`;
}
/* Mục 2 -> Mục 3: chuyển các bài đã tích sang tab "Từ CVAT" */
function goGradeFromAssign(){
  const ids = selectedAssignIds();
  if(ids.length){
    const picked = CVAT_ASSIGN.filter(a => ids.includes(a.id));
    const scene = picked[0].scene_id, same = picked.filter(a => a.scene_id === scene);
    document.getElementById('cvatScene').value = scene; document.getElementById('gradeScene').value = scene; renderMembers();
    GRADE_PRESEL = new Set(same.map(a => a.id));
    openTab('t-grade'); switchGradeSub('cvat');
    if(same.length < picked.length) gradeNote(`Các bài thuộc nhiều scene: chỉ chọn ${same.length} bài của ${scene}. Chấm scene khác riêng.`, 'err');
    else gradeNote(`Đã chọn ${same.length} bài từ Mục 2. Bấm Kéo về & chấm.`);
  } else { openTab('t-grade'); switchGradeSub('cvat'); gradeNote(''); }
}
function selectedAssignIds(){ return Array.from(document.querySelectorAll('.cvat-a-chk:checked')).map(c => c.value); }

async function cvatPost(path, extra){
  const res = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(Object.assign(cvatCreds(), extra || {}))});
  return res.json();
}

async function cvatAssignBatch(){
  const log = document.getElementById('cvatLog'), btn = document.getElementById('btnAssignBatch');
  const students = Array.from(document.querySelectorAll('.cvat-m-chk:checked')).map(c => ({username: c.dataset.user, user_id: c.dataset.uid ? +c.dataset.uid : null}));
  if(!students.length){ log.textContent = '⚠ Hãy tích chọn ít nhất 1 học viên trong danh sách.'; return; }
  setBtnLoading(btn, true, `Đang giao ${students.length} bài...`);
  let sec = 0;
  const tm = setInterval(() => { sec++; log.textContent = `⏳ Đang tạo task, nạp ZIP và gán ${students.length} học viên (${sec}s)... Mỗi bài có thể mất vài chục giây.`; }, 1000);
  try {
    const d = await cvatPost('/api/cvat/assign_batch', {scene_id: document.getElementById('cvatScene').value, students});
    if(d.ok){
      log.textContent = `${d.created ? '✔' : '⚠'} Đã giao ${d.created}/${students.length} bài (${sec}s)\n` + d.results.map(r =>
        r.ok ? `• ${r.username}: task #${r.task_id} ✔` : `• ${r.username}: ${r.skipped ? 'bỏ qua' : '✘'} ${r.error}${r.task_id && !r.skipped ? ' (task #' + r.task_id + ' đã tạo nhưng chưa hoàn tất — kiểm tra trên CVAT)' : ''}`).join('\n');
      CVAT_ASSIGN = d.assignments || [];
      renderAssignments(); renderMembers();
    } else { log.textContent = '✘ ' + d.error; }
  } catch(e){ log.textContent = '✘ ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); }
}

const ASG_LABEL = {'new': 'Chưa làm', 'in progress': 'Đang làm', 'completed': 'Học viên báo xong', 'rejected': 'Bị trả lại'};
let ASG_BUSY = false, ASG_LAST = 0;
function cvatHasCreds(){
  const c = cvatCreds();
  return !!(c.api_token || (c.username && c.password));
}
/* silent = true: lần tự động, không bật spinner / không ghi log, chỉ báo khi có thay đổi */
async function cvatRefreshAssign(silent){
  silent = silent === true;
  const log = document.getElementById('cvatLog'), btn = document.getElementById('btnAsgRefresh');
  if(ASG_BUSY) return;
  if(!CVAT_ASSIGN.length){ if(!silent) asgNote('Chưa có bài nào để làm mới. Giao bài trước, hoặc bấm Kết nối để khôi phục từ CVAT.', 'err'); return; }
  if(silent && !cvatHasCreds()) return;
  ASG_BUSY = true;
  if(!silent){ setBtnLoading(btn, true, 'Đang cập nhật...'); asgNote('Đang hỏi CVAT trạng thái...'); }
  const before = Object.fromEntries(CVAT_ASSIGN.map(a => [a.id, a.job_state]));
  try {
    const d = await cvatPost('/api/cvat/refresh_assignments', {});
    ASG_LAST = Date.now();
    if(d.ok){
      CVAT_ASSIGN = d.assignments || []; setCvatOnline(true); renderAssignments(); renderMembers();
      const changed = CVAT_ASSIGN.filter(a => a.id in before && before[a.id] !== a.job_state);
      const t = new Date().toLocaleTimeString();
      if(changed.length) asgNote(`${t} · ` + changed.map(a => `${a.username}: ${ASG_LABEL[before[a.id]] || 'chưa rõ'} → ${ASG_LABEL[a.job_state] || a.job_state || 'chưa rõ'}`).join(' · '), 'ok');
      else asgNote(silent ? `Tự động cập nhật lúc ${t} · không có thay đổi` : `Đã cập nhật ${CVAT_ASSIGN.length} bài (${t}).`, silent ? '' : 'ok');
      if(!silent) log.textContent = `✔ Đã cập nhật trạng thái ${CVAT_ASSIGN.length} bài từ CVAT.`;
    } else if(!silent){ log.textContent = 'Lỗi: ' + d.error; asgNote('Lỗi: ' + d.error, 'err'); }
    else asgNote('Tự động cập nhật thất bại: ' + d.error, 'err');
  } catch(e){ if(!silent){ log.textContent = 'Lỗi: ' + e; asgNote('Lỗi: ' + e, 'err'); } }
  finally { ASG_BUSY = false; if(!silent) setBtnLoading(btn, false); }
}
/* Tự động cập nhật: CVAT không đẩy thông báo về máy giảng viên, nên hỏi lại định kỳ (1 request cho cả lớp) */
function asgAutoTick(){
  const auto = document.getElementById('asgAuto');
  if(!auto || !auto.checked || document.hidden) return;
  const pane = document.getElementById('t-cvat');
  if(!pane || !pane.classList.contains('active')) return;
  cvatRefreshAssign(true);
}
function onAsgAutoChange(){
  try { localStorage.setItem('m43_asg_auto', document.getElementById('asgAuto').checked ? '1' : '0'); } catch(_) {}
  if(document.getElementById('asgAuto').checked) asgAutoTick();
}
setInterval(asgAutoTick, 30000);
document.addEventListener('visibilitychange', () => { if(!document.hidden && Date.now() - ASG_LAST > 30000) asgAutoTick(); });
try { if(localStorage.getItem('m43_asg_auto') === '0') document.getElementById('asgAuto').checked = false; } catch(_) {}

async function cvatGradeAssigned(){
  const out = document.getElementById('cvatGradeOut'), log = document.getElementById('cvatLog'), btn = document.getElementById('btnAsgGrade');
  const ids = selectedGradeIds();
  const scene = document.getElementById('gradeScene').value;
  const target = ids.length ? ids.length : CVAT_ASSIGN.filter(a => a.pack_id === ACTIVE_PACK_ID && a.scene_id === scene).length;
  if(!target){ gradeNote(CVAT_ASSIGN.length ? `Không có bài nào của scene ${scene} (bộ đề ${ACTIVE_PACK_ID}). Đổi bộ đề / scene hoặc tích chọn bài cần chấm.` : 'Chưa giao bài nào. Hãy giao bài ở Mục 2 trước.', 'err'); return; }
  gradeNote(`Đang chấm ${target} bài...`);
  setBtnLoading(btn, true, `Đang chấm ${target} bài...`);
  out.innerHTML = `<div class="alert-cyan"><span class="spinner"></span>Đang kéo ${target} bài từ CVAT, chấm điểm và dựng Visual Diff...</div>`;
  try {
    const d = await cvatPost('/api/cvat/grade_assignments', {scene_id: scene, assignment_ids: ids});
    if(d.ok){
      LAST_RUN = d.run;
      CVAT_ASSIGN = d.assignments || CVAT_ASSIGN; renderAssignments();
      out.innerHTML = renderRunHtml(d.run);
      log.textContent = `✔ Đã chấm ${d.run.graded}/${d.run.count} bài. Điểm trung bình: ${d.run.avg_score ?? '—'}`;
      gradeNote(`Đã chấm ${d.run.graded}/${d.run.count} bài, điểm trung bình ${d.run.avg_score ?? '—'}. Kết quả ở bảng bên trên.`, d.run.graded ? 'ok' : 'err');
    } else { out.innerHTML = `<div class="alert-red">Lỗi: ${esc(d.error)}</div>`; gradeNote('Lỗi: ' + d.error, 'err'); }
  } catch(e){ out.innerHTML = `<div class="alert-red">Lỗi: ${esc(e)}</div>`; gradeNote('Lỗi: ' + e, 'err'); }
  finally { setBtnLoading(btn, false); }
}

async function cvatFinish(action){
  const log = document.getElementById('cvatLog');
  const ids = selectedAssignIds();
  if(!ids.length){ asgNote('Hãy tích chọn ít nhất 1 bài trong bảng bên dưới trước khi ' + (action === 'close' ? 'chốt bài.' : 'thu hồi quyền.'), 'err'); return; }
  const n = ids.length;
  const ok = await m43Confirm(action === 'close'
    ? {title: `Chốt ${n} bài?`, message: 'Mọi job của các bài đã chọn sẽ chuyển sang trạng thái Completed / Acceptance trên CVAT.', confirmText: 'Chốt bài', tone: 'warn'}
    : {title: `Thu hồi quyền ${n} bài?`, message: 'Học viên sẽ không còn thấy bài trên CVAT. Giảng viên vẫn chấm được bình thường.', confirmText: 'Thu hồi quyền', tone: 'warn'});
  if(!ok) return;
  try {
    const d = await cvatPost('/api/cvat/finish_assignments', {action, assignment_ids: ids});
    if(d.ok){
      CVAT_ASSIGN = d.assignments || CVAT_ASSIGN; renderAssignments(); renderMembers();
      log.textContent = d.results.map(r => `• ${r.username}: ${r.ok ? '✔' : '✘ ' + r.error}`).join('\n');
      const okN = d.results.filter(r => r.ok).length;
      asgNote(`${action === 'close' ? 'Đã chốt' : 'Đã thu hồi quyền'} ${okN}/${d.results.length} bài.`, okN === d.results.length ? 'ok' : 'err');
    } else { log.textContent = 'Lỗi: ' + d.error; asgNote('Lỗi: ' + d.error, 'err'); }
  } catch(e){ log.textContent = 'Lỗi: ' + e; asgNote('Lỗi: ' + e, 'err'); }
}

async function cvatDeleteAssigned(){
  const log = document.getElementById('cvatLog');
  const ids = selectedAssignIds();
  if(!ids.length){ asgNote('Hãy tích chọn ít nhất 1 bài cần xóa trong bảng bên dưới.', 'err'); return; }
  const picked = CVAT_ASSIGN.filter(a => ids.includes(a.id));
  const ungraded = picked.filter(a => !a.last_grade);
  if(!await m43Confirm({
    title: `Xóa ${picked.length} task trên CVAT?`,
    message: 'Bài làm của học viên trên CVAT sẽ mất vĩnh viễn, không khôi phục được. Điểm, báo cáo và Visual Diff đã chấm vẫn được giữ trong tool.',
    items: picked.map(a => `${a.username} (task #${a.task_id})`),
    confirmText: 'Xóa task', tone: 'danger'})) return;
  let force = false;
  if(ungraded.length){
    if(!await m43Confirm({
      title: `${ungraded.length} bài chưa chấm`,
      message: 'Xóa lúc này sẽ mất bài làm mà chưa có điểm nào được lưu.',
      items: ungraded.map(a => a.username),
      note: 'Hành động này không thể hoàn tác.',
      confirmText: 'Vẫn xóa', tone: 'danger'})) return;
    force = true;
  }
  asgNote('Đang xóa task trên CVAT...');
  try {
    const d = await cvatPost('/api/cvat/delete_tasks', {assignment_ids: ids, force});
    if(d.ok){
      CVAT_ASSIGN = d.assignments || []; renderAssignments(); renderMembers(); if(d.tasks) renderCvatTasks(d.tasks);
      const okN = d.results.filter(r => r.ok).length;
      log.textContent = d.results.map(r => `• ${r.label}: ${r.ok ? 'đã xóa' + (r.note ? ' (' + r.note + ')' : '') : 'Lỗi: ' + r.error}`).join(NL);
      asgNote(`Đã xóa ${okN}/${d.results.length} task trên CVAT.`, okN === d.results.length ? 'ok' : 'err');
    } else { log.textContent = 'Lỗi: ' + d.error; asgNote('Lỗi: ' + d.error, 'err'); }
  } catch(e){ log.textContent = 'Lỗi: ' + e; asgNote('Lỗi: ' + e, 'err'); }
}
async function cvatDeleteAnswer(tid, name){
  const log = document.getElementById('cvatLog');
  if(!await m43Confirm({
    title: 'Xóa task đáp án?',
    message: `Task "${name}" (#${tid}) sẽ bị xóa khỏi CVAT. Có thể tạo lại bất cứ lúc nào bằng nút "Tạo Task Đáp Án".`,
    confirmText: 'Xóa task', tone: 'danger'})) return;
  try {
    const d = await cvatPost('/api/cvat/delete_tasks', {answer_task_ids: [tid]});
    if(d.ok){
      if(d.tasks) renderCvatTasks(d.tasks);
      log.textContent = d.results.map(r => `• ${r.label}: ${r.ok ? 'đã xóa' : 'Lỗi: ' + r.error}`).join(NL);
    } else log.textContent = 'Lỗi: ' + d.error;
  } catch(e){ log.textContent = 'Lỗi: ' + e; }
}

/* Tóm tắt lần chấm gần nhất. Điểm từng học viên nằm ở bảng "Từ CVAT" phía trên, ở đây chỉ báo lỗi + xếp hạng / chống chép */
function renderRunHtml(run){
  const rows = run.rows || [];
  const errs = rows.filter(r => !r.ok);
  const errHtml = errs.length ? `<div class="alert-red" style="margin:8px 0;">${errs.map(r => `<div><strong>${esc(r.student)}</strong>: ${esc(r.error)}</div>`).join('')}</div>` : '';
  const detail = (run.batch && !run.batch.error && run.batch.rows) ? `<details class="log-box"><summary>Xếp hạng, chống chép bài &amp; xuất CSV</summary>${renderBatchHtml(run.batch)}</details>` : '';
  return `<h3>Lần chấm gần nhất <span class="muted" style="font-weight:400;">· ${esc(run.at)} · ${esc(run.scene_id)} · ${run.graded}/${run.count} bài · TB ${run.avg_score ?? '—'}</span></h3>${errHtml}${detail}`;
}

/* --- Khôi phục trạng thái sau F5 --- */
async function restoreStudioState(){
  const hasSecret = restoreCvatForm();
  renderAssignments(); renderMembers();   // chưa kết nối: chỉ hiện lời nhắc kết nối
  if(hasSecret) cvatConnect();   // nối lại CVAT ngầm bằng thông tin còn trong tab
}
function restoreUiState(){
  try {
    const t = localStorage.getItem('m43_tab');
    const btn = t && document.querySelector(`.nav-btn[data-tab="${t}"]`);
    if(btn && btn.offsetParent !== null) openTab(t);
  } catch(_) {}
}

/* --- SECTION 0: GUIDED LEARNING HELPERS --- */
function updateLearnChecklist(){
  const chks = Array.from(document.querySelectorAll('.learn-chk'));
  const done = chks.filter(c => c.checked).length;
  const msg = document.getElementById('learnCheckMsg');
  if(done === chks.length){
    msg.innerHTML = '<span style="color:var(--green);font-weight:700;">✔ Xuất sắc! Bạn đã hoàn tất 4/4 bước rà soát — sẵn sàng nộp bài nhận điểm &amp; Chứng Chỉ!</span>';
    document.getElementById('learnProgBar').style.width = '70%';
    document.getElementById('learnProgBadge').textContent = 'Sẵn sàng thi · 70%';
  } else {
    msg.innerHTML = `Đã kiểm tra: <strong>${done} / ${chks.length}</strong> mục.`;
    document.getElementById('learnProgBar').style.width = `${25 + done * 10}%`;
  }
}

async function openSceneInViewer(sceneId){
  openTab('t-viewer');
  const sel = document.getElementById('vScene');
  if(Array.from(sel.options).some(o => o.value === sceneId)){
    sel.value = sceneId;
  }
  await loadScene();
}

function buildGuidedFeedbackHtml(r, diffId){
  const tips = [];
  const sc = Number(r.score_100 ?? 0);
  const rubMap = {};
  for(const x of (r.rubric || [])) rubMap[x.key] = x;

  if(r.yaw_err_deg?.flipped_180 > 0){
    tips.push(`🔄 <strong>Xoay ngược đầu xe 180° (${r.yaw_err_deg.flipped_180} hộp):</strong> Hãy kiểm tra lại mũi tên đầu xe trên khung Top (mặt xanh hướng về phía trước).`);
  } else if(rubMap.yaw && rubMap.yaw.ratio !== null && rubMap.yaw.ratio < 0.90){
    tips.push(`🧭 <strong>Lệch hướng Yaw (${pct(rubMap.yaw.ratio)} đạt):</strong> Góc xoay trung bình đang lệch ${r.yaw_err_deg?.mean ?? '—'}° (yêu cầu ≤ 15°). Hãy chỉnh sát cạnh xe hơn ở khung Top.`);
  }
  if(rubMap.position_size && rubMap.position_size.ratio !== null && rubMap.position_size.ratio < 0.88){
    tips.push(`📐 <strong>Vị trí &amp; kích thước 3D IoU (${pct(rubMap.position_size.ratio)} đạt):</strong> Một số hộp bị lệch tâm hoặc thiếu chiều dài/rộng — bấm soi trên Visual Diff 6-Cam để chỉnh ôm sát viền xe.`);
  }
  if(rubMap.class && rubMap.class.ratio !== null && rubMap.class.ratio < 0.95){
    tips.push(`🏷️ <strong>Nhầm nhãn Class (${pct(rubMap.class.ratio)} đạt):</strong> Hãy nhìn kỹ ảnh camera 2D trước khi chốt nhãn <code>car / truck / bus</code>.`);
  }
  if(rubMap.bottom && rubMap.bottom.ratio !== null && rubMap.bottom.ratio < 0.95){
    tips.push(`⬇️ <strong>Đáy hộp chưa chạm mặt đường (${pct(rubMap.bottom.ratio)} đạt):</strong> Kiểm tra lại khung chiếu Side &amp; Front để kéo đáy hộp sát mặt đường (≤ 20 cm).`);
  }
  // Find most missed class
  let worstCls = null, worstFn = 0;
  for(const [c, pc] of Object.entries(r.per_class || {})){
    const fn = Math.max(0, (pc.gt || 0) - (pc.tp || 0));
    if(fn > worstFn){ worstFn = fn; worstCls = c; }
  }
  if(worstCls && worstFn >= 3){
    tips.push(`👀 <strong>Bỏ sót nhiều <code>${worstCls}</code> (${worstFn} hộp):</strong> Hãy quét kỹ các góc camera phụ (<code>CAM_BACK</code>, <code>CAM_FRONT_LEFT</code>) để không bỏ lỡ vật thể nhỏ.`);
  }
  if(r.tracking?.id_switches > 0){
    tips.push(`🔗 <strong>Nhảy Track ID (${r.tracking.id_switches} lần IDSW):</strong> Hãy dùng chế độ Track và bấm phím <code>O</code> (Outside) khi vật thể bị khuất thay vì tạo hộp mới.`);
  }
  if(!tips.length){
    tips.push(`🏆 <strong>Kỹ năng xuất sắc (${sc.toFixed(1)}/100)!</strong> Bạn đã làm chủ toàn bộ tiêu chí 3D IoU, hướng Yaw, chạm đáy và phân loại — đủ điều kiện cấp Chứng Chỉ 3D Annotator!`);
  }

  // Update Guided Learning progress bar if student passed >= 85!
  if(sc >= 85){
    const bar = document.getElementById('learnProgBar');
    const bdg = document.getElementById('learnProgBadge');
    const txt = document.getElementById('learnProgText');
    if(bar) bar.style.width = '100%';
    if(bdg){ bdg.className = 'pill'; bdg.textContent = '🏆 Hoàn thành 100% · Đã mở khóa Chứng Chỉ!'; }
    if(txt) txt.innerHTML = `Chúc mừng! Bạn đã đạt <strong style="color:var(--green);">${sc.toFixed(1)}/100</strong> — đã đủ chuẩn cấp Chứng Chỉ 3D Annotator!`;
  }

  const firstWorst = (r.worst_pairs && r.worst_pairs.length) ? r.worst_pairs[0].frame : null;
  const jumpBtn = (diffId && firstWorst)
    ? `<button class="btn primary sm" style="margin-top:8px;" onclick="openVisualDiff('${diffId}', '${firstWorst}')">🔍 Mở ngay frame lỗi nặng nhất (${firstWorst}) trên 6 Camera</button>`
    : '';
  return `
    <div style="background:var(--color-primary-soft); border:1px solid rgba(15,118,110,0.35); border-radius:10px; padding:12px 14px; margin-bottom:12px;">
      <div style="font-weight:700; color:var(--color-primary); margin-bottom:6px;">Tóm Tắt Lỗi Cần Góp Ý (Tự động theo bảng Rubric)</div>
      <div style="display:flex; flex-direction:column; gap:5px; font-size:12.5px;">${tips.map(t => `<div>${t}</div>`).join('')}</div>
      ${jumpBtn}
    </div>
  `;
}

/* --- SECTION 3: EXECUTIVE SCORECARD, CERTIFICATE PDF & BATCH GRADING --- */
function printCertificate(studentName, score, f1, iou, yaw, certStatus){
  const w = window.open('', '_blank', 'width=860,height=640');
  const today = new Date().toLocaleDateString('vi-VN');
  const pass = score >= 85;
  w.document.write(`<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Phiếu Đánh Giá M43 — ${studentName}</title>
  <style>
    body{font-family:'Segoe UI',sans-serif;background:#f8fafc;color:#0f172a;padding:36px;}
    .cert{max-width:740px;margin:0 auto;background:#fff;border:6px double ${pass?'#059669':'#0284c7'};border-radius:16px;padding:34px 40px;box-shadow:0 10px 30px rgba(0,0,0,.08);}
    .top{display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #e2e8f0;padding-bottom:14px;margin-bottom:20px;}
    h1{margin:0;font-size:22px;color:#0f172a;} .sub{font-size:13px;color:#64748b;}
    .badge{padding:6px 14px;border-radius:999px;font-weight:800;font-size:13px;background:${pass?'#d1fae5':'#fef3c7'};color:${pass?'#065f46':'#92400e'};}
    .score{font-size:52px;font-weight:900;color:${pass?'#059669':'#0284c7'};margin:12px 0;}
    .grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0;}
    .box{background:#f1f5f9;border-radius:10px;padding:12px;text-align:center;}
    .box .v{font-size:20px;font-weight:800;color:#0f172a;} .box .l{font-size:12px;color:#64748b;}
    .foot{display:flex;justify-content:space-between;margin-top:28px;padding-top:14px;border-top:1px solid #e2e8f0;font-size:12.5px;color:#475569;}
    @media print { .no-print{display:none;} body{background:#fff;padding:0;} .cert{box-shadow:none;} }
  </style></head><body>
  <div class="cert">
    <div class="top">
      <div><h1>PHIẾU ĐÁNH GIÁ &amp; CHỨNG NHẬN GÁN NHÃN 3D LIDAR</h1><div class="sub">Hệ thống M43 Studio · Chuẩn CVAT Datumaro 3D 1.0</div></div>
      <div class="badge">${certStatus}</div>
    </div>
    <p style="font-size:15px;">Học viên / Ứng viên: <strong style="font-size:18px;">${studentName}</strong></p>
    <div class="score">${Number(score).toFixed(1)} <span style="font-size:22px;color:#64748b;">/ 100 điểm</span></div>
    <div class="grid">
      <div class="box"><div class="v">${f1}</div><div class="l">Độ chính xác F1</div></div>
      <div class="box"><div class="v">${iou}</div><div class="l">3D IoU trung bình</div></div>
      <div class="box"><div class="v">${yaw}</div><div class="l">Sai số hướng Yaw TB</div></div>
    </div>
    <p style="font-size:13.5px;color:#334155;">${pass
      ? '✔ Đủ điều kiện cấp chứng nhận thực hành gán nhãn 3D LiDAR (đạt ngưỡng ≥ 85/100) và tham gia dự án gán nhãn dữ liệu thực tế.'
      : '⚠ Cần xem lại các khung hình sai lệch trên Visual Diff (6 Camera) và thực hành bổ sung trước khi cấp chứng nhận.'}</p>
    <div class="foot">
      <div>Ngày cấp: <strong>${today}</strong></div>
      <div>Xác thực tự động bởi <strong>M43 Auto-Grader (T32)</strong></div>
    </div>
  </div>
  <div class="no-print" style="text-align:center;margin-top:18px;">
    <button onclick="window.print()" style="padding:10px 22px;background:#0284c7;color:#fff;border:none;border-radius:8px;font-weight:700;cursor:pointer;font-size:14px;">🖨️ In / Lưu thành PDF</button>
  </div></body></html>`);
  w.document.close();
}

function renderGradeCardHtml(d, title, studentName){
  const r = d.report_json;
  if(!r){
    return `<pre class="term">${(d.report_md || d.stdout || '').replace(/</g,'&lt;')}</pre>`;
  }
  const sc = Number(r.score_100 ?? 0);
  const scCol = sc >= 85 ? 'var(--green)' : (sc >= 65 ? 'var(--amber)' : 'var(--red)');
  const rank = sc >= 85 ? '🏆 ĐẠT CHỨNG CHỈ (≥85)' : (sc >= 65 ? '🟡 ĐẠT CƠ BẢN' : '🔴 CẦN VẼ LẠI');
  const sName = (studentName || 'HocVien').replace(/'/g, '');

  const rubricRows = (r.rubric || []).map(item => {
    const ratio = item.ratio;
    const barW = ratio === null || ratio === undefined ? 0 : Math.min(100, Math.round(ratio * 100));
    const barCol = barW >= 85 ? '#34d399' : (barW >= 60 ? '#fbbf24' : '#f87171');
    return `<tr>
      <td><strong>${item.criterion}</strong></td>
      <td class="muted">${item.weight}%</td>
      <td style="min-width:120px;">${ratio === null ? '<span class="muted">Quy đổi</span>' : `
        <div style="display:flex;align-items:center;gap:8px;">
          <div style="flex:1;height:8px;background:#1e293b;border-radius:99px;overflow:hidden;"><div style="width:${barW}%;height:100%;background:${barCol};"></div></div>
          <span style="font-weight:700;color:${barCol};min-width:44px;text-align:right;">${pct(ratio)}</span>
        </div>`}</td>
      <td style="font-weight:800;text-align:right;">${item.points === null ? '—' : item.points.toFixed(2)}</td>
    </tr>`;
  }).join('');

  const classRows = Object.entries(r.per_class || {})
    .filter(([, c]) => (c.gt || 0) > 0 || (c.pred || 0) > 0)
    .map(([name, c]) => `<tr>
      <td><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${COLORS[name]||'#38bdf8'};margin-right:6px;"></span><strong>${name}</strong></td>
      <td>${c.gt}</td><td>${c.pred}</td><td style="color:var(--green);font-weight:700;">${c.tp}</td><td>${pct(c.f1)}</td>
    </tr>`).join('');

  const worstRows = (r.worst_pairs || []).slice(0, 8).map(w => {
    const gLbl = w.gt_label || w.gt_class || '—';
    const sLbl = w.st_label || w.st_class || '—';
    const tid = (w.gt_track !== undefined && w.gt_track !== null) ? ` <span class="muted">#${w.gt_track}</span>` : '';
    const dot = `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${COLORS[gLbl]||'#38bdf8'};margin-right:6px;"></span>`;
    const jump = d.diff_id ? `class="clickable" title="Bấm để soi frame này trên 6 Camera" onclick="openVisualDiff('${d.diff_id}', '${w.frame}')"` : '';
    return `<tr ${jump}>
      <td><code>${w.frame}</code></td>
      <td>${dot}<strong>${gLbl}</strong>${tid}${w.class_ok ? '' : ` → <span style="color:var(--red);font-weight:700;">${sLbl}</span>`}</td>
      <td style="color:${w.iou_ok?'var(--green)':'var(--red)'};font-weight:700;">${(w.iou_3d ?? 0).toFixed(2)}</td>
      <td style="color:${(w.yaw_err_deg??0)<=15?'var(--green)':'var(--amber)'};">${(w.yaw_err_deg ?? 0).toFixed(1)}°</td>
      <td>${((w.bottom_dz_m ?? 0)*100).toFixed(0)} cm</td>
    </tr>`;
  }).join('');

  return `
    <div style="background:var(--hero-grad);border:1px solid ${scCol};border-radius:12px;padding:16px 18px;margin-bottom:14px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <div>
          <div class="muted" style="font-size:11.5px;text-transform:uppercase;">${title}</div>
          <div style="display:flex;align-items:baseline;gap:10px;margin-top:4px;">
            <span style="font-size:34px;font-weight:900;color:${scCol};line-height:1;">${sc.toFixed(1)}<span style="font-size:16px;color:var(--muted);"> / 100</span></span>
            <span style="font-size:11.5px;font-weight:800;padding:4px 10px;border-radius:999px;background:rgba(255,255,255,0.08);color:${scCol};">${rank}</span>
          </div>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${d.diff_id ? `<button class="btn primary sm" onclick="openVisualDiff('${d.diff_id}')">Soi Visual Diff (6-Cam)</button>` : ''}
          <button class="btn amber sm ext-only" onclick="printCertificate('${sName}', ${sc}, '${pct(r.f1)}', '${r.mean_iou_3d ?? '—'}', '${r.yaw_err_deg?.mean ?? '—'}°', '${rank}')">In Chứng Chỉ PDF</button>
          <a class="btn green sm" href="${d.md_url}" download>⬇ .md</a>
          <a class="btn sm" href="${d.json_url}" download>⬇ .json</a>
        </div>
      </div>
      <div class="grid4" style="margin-top:12px;">
        <div class="kpi-card"><div class="k-lbl">Hộp 3D (HV / GT)</div><div class="k-val">${r.student_boxes}/${r.gt_boxes}</div><div class="k-sub">TP ${r.tp} · FP ${r.fp} · FN ${r.fn}</div></div>
        <div class="kpi-card"><div class="k-lbl">Độ chuẩn F1</div><div class="k-val" style="color:var(--cyan);">${pct(r.f1)}</div><div class="k-sub">P ${pct(r.precision)} · R ${pct(r.recall)}</div></div>
        <div class="kpi-card"><div class="k-lbl">3D IoU &amp; Yaw TB</div><div class="k-val" style="color:var(--green);">${r.mean_iou_3d ?? '—'}</div><div class="k-sub">Yaw TB: ${r.yaw_err_deg?.mean ?? '—'}°</div></div>
        <div class="kpi-card"><div class="k-lbl">Frames &amp; IDSW</div><div class="k-val" style="color:var(--amber);">${r.frames_with_student_boxes}/${r.frames_graded}</div><div class="k-sub">IDSW: ${r.tracking?.id_switches ?? 0}</div></div>
      </div>
    </div>
    ${buildGuidedFeedbackHtml(r, d.diff_id)}
    <div style="margin-bottom:12px;"><h3>📋 Điểm từng tiêu chí Rubric</h3>
      <table><thead><tr><th>Tiêu chí</th><th>Trọng số</th><th>Tỷ lệ đạt</th><th style="text-align:right;">Điểm</th></tr></thead><tbody>${rubricRows}</tbody></table>
      ${(r.coverage_factor !== undefined && r.coverage_factor < 1) ? `<div style="margin-top:8px;font-size:12.5px;padding:8px 12px;border-radius:10px;background:rgba(251,191,36,0.1);border:1px solid rgba(251,191,36,0.35);">⚠️ <strong>Hệ số phủ ${(r.coverage_factor*100).toFixed(1)}%</strong> = ghép được / (ghép được + sót + thừa) = ${r.matched_pairs} / (${r.matched_pairs} + ${r.fn} + ${r.fp}). Điểm rubric ${(r.score_raw ?? 0).toFixed(2)} × hệ số phủ = <strong>${(r.score_100 ?? 0).toFixed(2)}</strong>.</div>` : ''}
    </div>
    ${classRows ? `<div style="margin-bottom:12px;"><h3>🏷️ Theo từng lớp vật thể</h3>
      <table><thead><tr><th>Class</th><th>GT</th><th>Học viên</th><th>TP</th><th>F1</th></tr></thead><tbody>${classRows}</tbody></table></div>` : ''}
    ${worstRows ? `<div style="margin-bottom:10px;"><h3>⚠️ Top hộp sai nhiều nhất ${d.diff_id ? '<span class="muted" style="font-weight:400;">(bấm vào dòng để soi trên 6 Camera)</span>' : ''}</h3>
      <table><thead><tr><th>Frame</th><th>Nhãn (GT → HV)</th><th>3D IoU</th><th>Lệch Yaw</th><th>Lệch đáy</th></tr></thead><tbody>${worstRows}</tbody></table></div>` : ''}
    <details class="log-box"><summary>📄 Xem báo cáo Markdown gốc</summary><pre class="term">${(d.report_md||'').replace(/</g,'&lt;')}</pre></details>
  `;
}

function renderBatchHtml(d){
  const plagHtml = (d.plagiarism_alerts && d.plagiarism_alerts.length)
    ? `<div class="alert-red"><strong>🚨 CẢNH BÁO CHỐNG CHÉP BÀI (${d.plagiarism_alerts.length} cặp trùng khớp &gt;99.5%):</strong><br/>` +
      d.plagiarism_alerts.map(p => `• <strong>${p.student_a}</strong> ↔ <strong>${p.student_b}</strong>: giống nhau <strong>${p.similarity_pct}%</strong> (${p.matched_boxes} hộp 3D trùng khít)`).join('<br/>') + `</div>`
    : `<div class="alert-cyan">✔ Đã quét chéo toàn bộ bài nộp: <strong>0 cặp nghi vấn sao chép bài!</strong></div>`;

  const missedTxt = (d.common_errors?.top_missed_classes || []).map(x => `${x.class} (${x.missed})`).join(', ') || 'Không đáng kể';
  return `
    ${plagHtml}
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
        <h3 style="margin:0;">🏆 Bảng Xếp Hạng Lớp (${d.count} học viên)</h3>
        <a class="btn green" href="${d.csv_url}" download>⬇ Xuất Bảng Điểm Excel (.csv)</a>
      </div>
      <div class="grid4" style="margin-bottom:14px;">
        <div class="kpi-card"><div class="k-lbl">Điểm TB Cả Lớp</div><div class="k-val" style="color:var(--cyan);">${d.avg_score}</div><div class="k-sub">Thang điểm 100</div></div>
        <div class="kpi-card"><div class="k-lbl">Đạt Chứng Chỉ (≥85)</div><div class="k-val" style="color:var(--green);">${d.cert_passed} / ${d.count}</div><div class="k-sub">${d.count ? Math.round(d.cert_passed*100/d.count) : 0}% lớp đạt</div></div>
        <div class="kpi-card"><div class="k-lbl">Lỗi Sai Hướng / Sai Nhãn</div><div class="k-val" style="color:var(--amber);">${d.common_errors.yaw_error_rate_pct}% / ${d.common_errors.class_error_rate_pct}%</div><div class="k-sub">Tỷ lệ trên tổng hộp khớp</div></div>
        <div class="kpi-card"><div class="k-lbl">Lớp Hay Bị Vẽ Sót Nhất</div><div class="k-val" style="font-size:14px;color:var(--red);">${missedTxt}</div><div class="k-sub">Gợi ý giảng viên nhấn mạnh</div></div>
      </div>
      <table>
        <thead><tr><th>Hạng</th><th>Học viên / File</th><th>Điểm</th><th>Xếp loại</th><th>F1</th><th>3D IoU</th><th>Yaw TB</th><th class="ext-only">In Phiếu</th></tr></thead>
        <tbody>${(d.rows || []).map((r, i) => `<tr>
          <td><strong>#${i+1}</strong></td>
          <td><strong>${r.student}</strong></td>
          <td style="font-weight:900;color:${r.score_100>=85?'var(--green)':(r.score_100>=65?'var(--amber)':'var(--red)')};">${r.score_100.toFixed(1)}</td>
          <td><span class="pill ${r.score_100>=85?'':'amber'}">${r.cert}</span></td>
          <td>${pct(r.f1)}</td>
          <td>${r.mean_iou_3d ?? '—'}</td>
          <td>${r.mean_yaw_deg ?? '—'}°</td>
          <td class="ext-only"><button class="btn sm" onclick="printCertificate('${r.student.replace(/'/g,'')}', ${r.score_100}, '${pct(r.f1)}', '${r.mean_iou_3d ?? '—'}', '${r.mean_yaw_deg ?? '—'}°', '${r.cert}')">PDF</button></td>
        </tr>`).join('')}</tbody>
      </table>
    </div>
  `;
}

async function runGradeTests(){
  const log = document.getElementById('gradeLog');
  log.textContent = '⏳ Đang chạy bộ test chấm bài...';
  const res = await fetch('/api/run_grade_tests', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const d = await res.json();
  log.textContent = `[exit=${d.returncode}]\n${d.stdout || ''}${d.stderr || ''}`;
}

async function runRealGrade(){
  const f = document.getElementById('studentFile').files[0];
  const errBox = document.getElementById('gradeErrBox');
  errBox.innerHTML = '';
  if(!f){ errBox.innerHTML = '<div class="alert-red" style="margin-top:6px;">⚠ Hãy chọn file .zip hoặc .json bài làm học viên trước khi chấm.</div>'; return; }
  const btn = document.getElementById('btnGrade'), log = document.getElementById('gradeLog');
  setBtnLoading(btn, true, 'Đang chấm bài...');
  try {
    const fd = new FormData();
    fd.append('student_file', f);
    fd.append('pack_id', ACTIVE_PACK_ID);
    fd.append('teacher_zip', document.getElementById('teacherSelect').value);
    fd.append('only_annotated', document.getElementById('optOnlyAnn').checked ? '1' : '0');
    const res = await fetch('/api/grade', { method:'POST', body: fd });
    const d = await res.json();
    log.textContent = `[exit=${d.returncode}]\n${d.stdout || ''}${d.stderr || ''}`;
    document.getElementById('gradeReportWrap').innerHTML = renderGradeCardHtml(d, `KẾT QUẢ CHẤM FILE: ${f.name}`, f.name);
  } finally { setBtnLoading(btn, false); }
}

async function runBatchGrade(){
  const files = document.getElementById('batchFiles').files;
  const wrap = document.getElementById('batchResultWrap');
  if(!files.length){ wrap.innerHTML = '<div class="alert-red">⚠ Hãy chọn ít nhất 1 file bài làm học viên (.zip / .json) để chấm cả lớp.</div>'; return; }
  const btn = document.getElementById('btnBatchGrade');
  setBtnLoading(btn, true, `Đang chấm ${files.length} bài...`);
  wrap.innerHTML = `<div class="alert-cyan"><span class="spinner"></span>Đang chấm ${files.length} bài học viên &amp; chạy kiểm tra chống chép bài...</div>`;
  try {
    const fd = new FormData();
    for(const f of files) fd.append('student_files', f);
    fd.append('pack_id', ACTIVE_PACK_ID);
    fd.append('teacher_zip', document.getElementById('batchTeacherSelect').value);
    const res = await fetch('/api/batch_grade', { method:'POST', body: fd });
    const d = await res.json();
    wrap.innerHTML = d.ok ? renderBatchHtml(d) : `<div class="alert-red">✘ ${d.error}</div>`;
  } finally { setBtnLoading(btn, false); }
}

/* --- SECTION 4: BRANCH 2 CROSS-QA & CONSENSUS GT --- */
async function runConsensusQa(){
  const fa = document.getElementById('consFileA').files[0];
  const fb = document.getElementById('consFileB').files[0];
  const wrap = document.getElementById('consensusResultWrap');
  if(!fa || !fb){ wrap.innerHTML = '<div class="alert-red">⚠ Hãy chọn đủ cả 2 file bài vẽ độc lập: Người A và Người B (.zip / .json).</div>'; return; }
  const btn = document.getElementById('btnRunCons');
  setBtnLoading(btn, true, 'Đang QA chéo & hợp nhất...');
  wrap.innerHTML = `<div class="alert-cyan"><span class="spinner"></span>Đang so khớp 3D IoU giữa Người A &amp; Người B và hợp nhất Consensus GT...</div>`;
  try {
    const fd = new FormData();
    fd.append('file_a', fa);
    fd.append('file_b', fb);
    fd.append('pack_id', ACTIVE_PACK_ID);
    fd.append('scene_id', document.getElementById('consScene').value || 'scene_01_easy');
    fd.append('iou_agree', document.getElementById('consIou').value);
    fd.append('yaw_agree', document.getElementById('consYaw').value);
    const res = await fetch('/api/consensus_qa', { method:'POST', body: fd });
    const d = await res.json();
    if(!d.ok){ wrap.innerHTML = `<div class="alert-red">✘ ${d.error}</div>`; return; }

    const confRows = (d.conflicts || []).map(c => `<tr class="clickable" onclick="openVisualDiff('${d.diff_id}', '${c.frame}')">
      <td><code>${c.frame}</code></td>
      <td><strong>${c.label_a}</strong> vs <strong>${c.label_b}</strong></td>
      <td style="color:var(--red);font-weight:700;">${c.iou_3d}</td>
      <td style="color:var(--amber);">${c.yaw_err_deg}°</td>
      <td class="muted">${c.reason}</td>
    </tr>`).join('');

    wrap.innerHTML = `
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
          <h3 style="margin:0;">🤝 Kết Quả QA Chéo: ${d.file_a} ↔ ${d.file_b}</h3>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn primary sm" onclick="openVisualDiff('${d.diff_id}')">🔍 Soi Visual Diff (A vs B trên 6-Cam)</button>
            <a class="btn green sm" href="${d.consensus_zip_url}" download>⬇ Tải Consensus GT (.zip Train AI)</a>
            <a class="btn sm" href="${d.consensus_json_url}" download>⬇ consensus_gt.json</a>
          </div>
        </div>
        <div class="grid4" style="margin-bottom:14px;">
          <div class="kpi-card"><div class="k-lbl">Độ Đồng Thuận (Agreement F1)</div><div class="k-val" style="color:var(--green);">${pct(d.agreement_f1)}</div><div class="k-sub">Consensus Rate: ${pct(d.consensus_rate)}</div></div>
          <div class="kpi-card"><div class="k-lbl">🟢 Chốt Tự Động → Consensus GT</div><div class="k-val" style="color:var(--cyan);">${d.agreed_boxes} box</div><div class="k-sub">3D Box Fusion đã hợp nhất</div></div>
          <div class="kpi-card"><div class="k-lbl">🟡 Mâu Thuẫn Cần Duyệt</div><div class="k-val" style="color:var(--amber);">${d.conflict_boxes} box</div><div class="k-sub">Lệch nhãn: ${d.class_mismatches} · IoU TB ${d.mean_iou_3d}</div></div>
          <div class="kpi-card"><div class="k-lbl">🔴 Chỉ 1 Người Vẽ (Sót/Thừa)</div><div class="k-val" style="color:var(--red);">${d.only_a_boxes} A / ${d.only_b_boxes} B</div><div class="k-sub">Yaw lệch TB: ${d.mean_yaw_err_deg}°</div></div>
        </div>
        <h3>🟡 Danh Sách Hộp Mâu Thuẫn Cần Reviewer Chốt <span class="muted" style="font-weight:400;">(bấm vào dòng để soi trên 6 Camera)</span></h3>
        ${confRows ? `<table><thead><tr><th>Frame</th><th>Nhãn (A vs B)</th><th>3D IoU</th><th>Lệch Yaw</th><th>Lý do mâu thuẫn</th></tr></thead><tbody>${confRows}</tbody></table>`
          : '<div class="alert-cyan">✔ Không có hộp mâu thuẫn nào — 2 người vẽ đồng thuận tuyệt đối!</div>'}
      </div>
    `;
  } finally { setBtnLoading(btn, false); }
}

/* --- SECTION 5: LIVE 6-CAM VIEWER & VISUAL DIFF --- */
async function openVisualDiff(diffId, jumpFrameId){
  const res = await fetch(`/api/diff?id=${encodeURIComponent(diffId)}`);
  const d = await res.json();
  if(!d.ok){ await m43Alert({title: 'Không tải được Visual Diff', message: d.error || 'Dữ liệu Visual Diff không còn trên máy chủ. Hãy chấm lại bài để tạo lại.', tone: 'warn'}); return; }
  ACTIVE_DIFF = d; vFocus = null; ISSUE_FILTER = 'all'; _issueKey = '';
  if(d.pack_id && d.pack_id !== ACTIVE_PACK_ID){
    ACTIVE_PACK_ID = d.pack_id;
    populatePackSelectors();
  }
  const vSel = document.getElementById('vScene');
  if(d.scene_id && Array.from(vSel.options).some(o => o.value === d.scene_id)) vSel.value = d.scene_id;
  syncViewerAccess();
  openTab('t-viewer');
  await loadScene(jumpFrameId);
}

function clearVisualDiff(){
  ACTIVE_DIFF = null; vFocus = null;
  renderIssuePanel();
  document.getElementById('diffBanner').style.display = 'none';
  drawViewer();
}

async function loadScene(jumpFrameId){
  const sid = document.getElementById('vScene').value;
  if(!sid) return;
  const mySeq = ++vLoadSeq;
  vSelTrack = null;
  document.getElementById('vFrameText').textContent = `⏳ Đang tải ${ACTIVE_PACK_ID} / ${sid}...`;
  document.getElementById('vBoxInfo').textContent = 'Click vào bất kỳ hộp 3D nào trên BEV để soi tọa độ, kích thước, Euler và làm nổi bật trên 6 Camera.';
  const res = await fetch(`/api/scene?pack=${encodeURIComponent(ACTIVE_PACK_ID)}&id=${encodeURIComponent(sid)}`);
  const d = await res.json();
  if(mySeq !== vLoadSeq) return; // Discard stale response
  vData = d;
  if(vData.error){ document.getElementById('vBoxInfo').textContent = vData.error; return; }
  vIdx = 0;
  if(jumpFrameId){
    const found = vData.frames.findIndex(f => f.id === jumpFrameId);
    if(found >= 0) vIdx = found;
  }
  document.getElementById('vSlider').max = Math.max(0, vData.frames.length - 1);
  document.getElementById('vSlider').value = vIdx;
  drawViewer();
}

function vSet(i){ if(!vData) return; vIdx = Math.max(0, Math.min(vData.frames.length-1, i)); document.getElementById('vSlider').value = vIdx; drawViewer(); }
function vStep(d){ if(!vData) return; vSet((vIdx + d + vData.frames.length) % vData.frames.length); }
function toggleVPlay(){ vPlaying = !vPlaying; document.getElementById('vPlayBtn').textContent = vPlaying ? '⏸ Dừng' : '▶ Phát'; if(vPlaying) vTimer = setInterval(()=>vStep(1), 320); else clearInterval(vTimer); }
function w2c(x, y, W, H){ return [W/2 + (x/58)*(W/2-22), H/2 - (y/58)*(H/2-22)]; }

// ===== Zoom / Pan cho 6 camera (kiểu CVAT) =====
// Mỗi camera có view riêng {s: mức zoom, tx, ty: dịch chuyển, đơn vị px logic}. Giữ theo tên camera nên không mất khi chạy frame.
const CAM_VIEW = {};
const CAM_CUR = {s: 1, tx: 0, ty: 0, cw: 480, ch: 270};
const CAM_MAX_ZOOM = 12;
function camView(name){ return CAM_VIEW[name] || (CAM_VIEW[name] = {s: 1, tx: 0, ty: 0}); }
function camClamp(v, cw, ch){
  v.s = Math.max(1, Math.min(CAM_MAX_ZOOM, v.s));
  v.tx = Math.min(0, Math.max(cw * (1 - v.s), v.tx));
  v.ty = Math.min(0, Math.max(ch * (1 - v.s), v.ty));
}
function camRedraw(canvas){
  // Chưa zoom: cho phép cuộn trang bằng 1 ngón; đã zoom: ngón tay dùng để kéo ảnh
  if(canvas._cam) canvas.style.touchAction = camView(canvas._cam).s > 1 ? 'none' : 'pan-y';
  if(canvas._raf) return;
  canvas._raf = requestAnimationFrame(() => {
    canvas._raf = 0;
    if(canvas._args) drawCamWith3D(canvas, ...canvas._args);
  });
}
function camZoomAt(canvas, factor, mx, my){
  const v = camView(canvas._cam), cw = canvas._cw, ch = canvas._ch;
  const ns = Math.max(1, Math.min(CAM_MAX_ZOOM, v.s * factor));
  const r = ns / v.s;
  v.tx = mx - (mx - v.tx) * r;
  v.ty = my - (my - v.ty) * r;
  v.s = ns;
  camClamp(v, cw, ch);
  camRedraw(canvas);
}
function camReset(canvas){ const v = camView(canvas._cam); v.s = 1; v.tx = 0; v.ty = 0; camRedraw(canvas); }
function camToggleBig(cell){
  cell.classList.toggle('big');
  const cv = cell.querySelector('canvas');
  cell.querySelector('.cam-big').textContent = cell.classList.contains('big') ? '⤡' : '⛶';
  camRedraw(cv);
}
function camBindEvents(canvas, cell){
  const pos = e => {
    const r = canvas.getBoundingClientRect();
    return [(e.clientX - r.left) * canvas._cw / r.width, (e.clientY - r.top) * canvas._ch / r.height, canvas._cw / r.width];
  };
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    const [mx, my] = pos(e);
    const dy = Math.max(-400, Math.min(400, e.deltaY * (e.deltaMode === 1 ? 33 : 1)));
    camZoomAt(canvas, Math.exp(-dy * 0.002), mx, my);   // 1 nấc chuột (~100) ≈ x1.22; touchpad mượt theo độ cuộn
  }, {passive: false});
  canvas.style.touchAction = 'pan-y';   // chưa zoom: vuốt dọc vẫn cuộn được trang
  let drag = null;
  const ptrs = new Map();   // các ngón / chuột đang chạm: 1 điểm = kéo, 2 điểm = chụm để zoom
  let pinch = null;
  const mid = () => { const [a, b] = [...ptrs.values()]; return {x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) || 1}; };
  canvas.addEventListener('pointerdown', e => {
    if(e.pointerType === 'mouse' && e.button !== 0 && e.button !== 1) return;
    ptrs.set(e.pointerId, {x: e.clientX, y: e.clientY});
    try { canvas.setPointerCapture(e.pointerId); } catch(_) {}
    if(ptrs.size === 2){ drag = null; pinch = {d: mid().d}; }
    else if(ptrs.size === 1){
      const v = camView(canvas._cam);
      drag = {x: e.clientX, y: e.clientY, tx: v.tx, ty: v.ty};
      canvas.classList.add('panning');
    }
    if(e.pointerType === 'mouse' || camView(canvas._cam).s > 1 || ptrs.size > 1) e.preventDefault();
  });
  canvas.addEventListener('pointermove', e => {
    if(ptrs.has(e.pointerId)) ptrs.set(e.pointerId, {x: e.clientX, y: e.clientY});
    if(pinch && ptrs.size === 2){
      const m = mid(), r = canvas.getBoundingClientRect(), k = canvas._cw / r.width;
      camZoomAt(canvas, m.d / pinch.d, (m.x - r.left) * k, (m.y - r.top) * k);
      pinch.d = m.d;
      return;
    }
    if(!drag) return;
    const k = pos(e)[2], v = camView(canvas._cam);
    v.tx = drag.tx + (e.clientX - drag.x) * k;
    v.ty = drag.ty + (e.clientY - drag.y) * k;
    camClamp(v, canvas._cw, canvas._ch);
    camRedraw(canvas);
  });
  const end = e => {
    ptrs.delete(e.pointerId);
    pinch = null;
    if(ptrs.size === 1){   // nhấc 1 ngón: ngón còn lại tiếp tục kéo, không nhảy ảnh
      const [p] = [...ptrs.values()], v = camView(canvas._cam);
      drag = {x: p.x, y: p.y, tx: v.tx, ty: v.ty};
    } else if(ptrs.size === 0){ drag = null; canvas.classList.remove('panning'); }
  };
  canvas.addEventListener('pointerup', end);
  canvas.addEventListener('pointercancel', end);
  canvas.addEventListener('dblclick', () => camReset(canvas));
  cell.querySelector('.cam-in').onclick = () => camZoomAt(canvas, 1.5, canvas._cw / 2, canvas._ch / 2);
  cell.querySelector('.cam-out').onclick = () => camZoomAt(canvas, 1 / 1.5, canvas._cw / 2, canvas._ch / 2);
  cell.querySelector('.cam-fit').onclick = () => camReset(canvas);
  cell.querySelector('.cam-big').onclick = () => camToggleBig(cell);
}
function camResetAll(){
  for(const k of Object.keys(CAM_VIEW)){ CAM_VIEW[k].s = 1; CAM_VIEW[k].tx = 0; CAM_VIEW[k].ty = 0; }
  document.querySelectorAll('#camGrid canvas').forEach(camRedraw);
}

function drawProjectedWireframe(ctx, flat, sx, sy, col, dashed, lw, tag){
  const pts = [];
  for(let i = 0; i < 8; i++) pts.push([flat[i*2] * sx, flat[i*2+1] * sy]);
  ctx.save();
  if(dashed) ctx.setLineDash([5 / CAM_CUR.s, 4 / CAM_CUR.s]);
  ctx.fillStyle = col;
  ctx.globalAlpha = dashed ? 0.08 : 0.16;
  ctx.beginPath();
  ctx.moveTo(pts[0][0], pts[0][1]); ctx.lineTo(pts[1][0], pts[1][1]);
  ctx.lineTo(pts[2][0], pts[2][1]); ctx.lineTo(pts[3][0], pts[3][1]);
  ctx.closePath(); ctx.fill();

  ctx.globalAlpha = 1;
  ctx.strokeStyle = col;
  ctx.lineWidth = lw / CAM_CUR.s;
  ctx.beginPath();
  for(const [a, c] of BOX_EDGES){ ctx.moveTo(pts[a][0], pts[a][1]); ctx.lineTo(pts[c][0], pts[c][1]); }
  ctx.stroke();
  ctx.restore();

  if(tag){
    let minY = 1e9, topX = 0;
    for(const [px, py] of pts){ if(py < minY){ minY = py; topX = px; } }
    const k = CAM_CUR.s;
    // chỉ vẽ nhãn khi đỉnh hộp nằm trong vùng đang nhìn thấy
    const vx = topX * k + CAM_CUR.tx, vy = minY * k + CAM_CUR.ty;
    if(vx > 0 && vx < CAM_CUR.cw && vy > 0 && vy < CAM_CUR.ch){
      ctx.font = `bold ${10 / k}px Consolas`;
      const tw = ctx.measureText(tag).width + 6 / k;
      ctx.fillStyle = 'rgba(7,11,20,0.8)';
      ctx.fillRect(topX - 2 / k, minY - 14 / k, tw, 14 / k);
      ctx.fillStyle = col;
      ctx.fillText(tag, topX + 1 / k, minY - 3 / k);
    }
  }
}

function drawCamWith3D(canvas, imgUrl, camName, fr, mode, show3D, diffFrame){
  canvas._args = [imgUrl, camName, fr, mode, show3D, diffFrame];
  const render = (img) => {
    const cw = canvas._cw, ch = canvas._ch, K = canvas._k;
    const v = camView(camName);
    camClamp(v, cw, ch);
    Object.assign(CAM_CUR, {s: v.s, tx: v.tx, ty: v.ty, cw, ch});
    const ctx = canvas.getContext('2d');
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
    // toạ độ logic (cw x ch) -> pixel thật, kèm zoom/pan
    ctx.setTransform(K * v.s, 0, 0, K * v.s, K * v.tx, K * v.ty);
    ctx.drawImage(img, 0, 0, cw, ch);
    const sx = cw / (img.naturalWidth || 1600);
    const sy = ch / (img.naturalHeight || 900);

    if(show3D){
      if(diffFrame){
        const foc = (vFocus && vFocus.frame === fr.id) ? vFocus : null;
        // Reference / Teacher GT: nét đứt xanh; box bị SÓT (học viên không vẽ) = nét đứt vàng đậm
        for(const [bIdx, flat] of (diffFrame.ref_proj?.[camName] || [])){
          const b = diffFrame.ref[bIdx];
          if(!b) continue;
          const miss = (b[11] === 'miss' || b[11] === 'only_a');
          if(foc && foc.ref_idx === bIdx) drawProjectedWireframe(ctx, flat, sx, sy, '#ffffff', false, 5.5, null);
          drawProjectedWireframe(ctx, flat, sx, sy, miss ? '#fbbf24' : '#34d399', true, miss ? 2.6 : 1.5,
            miss ? `${b[11] === 'miss' ? 'SÓT' : 'CHỈ A'} ${b[0]}#${b[1]}` : null);
        }
        // Student / Annotator B (xanh dương = đúng, đỏ = sai / thừa / mâu thuẫn)
        for(const [bIdx, flat] of (diffFrame.cmp_proj?.[camName] || [])){
          const b = diffFrame.cmp[bIdx];
          if(!b) continue;
          const st = b[11];
          const bad = (st === 'err' || st === 'conflict' || st === 'fp' || st === 'only_b');
          const tag = st === 'fp' ? `THỪA ${b[0]}` : (st === 'err' ? `SAI ${b[0]}#${b[1]}` : (bad ? `!${b[0]}` : `${b[0]}#${b[1]}`));
          if(foc && foc.cmp_idx === bIdx) drawProjectedWireframe(ctx, flat, sx, sy, '#ffffff', false, 5.5, null);
          drawProjectedWireframe(ctx, flat, sx, sy, bad ? '#f87171' : '#38bdf8', false, bad ? 2.4 : 1.5, tag);
        }
      } else if(fr.proj && fr.proj[camName]){
        for(const [bIdx, flat] of fr.proj[camName]){
          const b = fr.boxes[bIdx];
          if(!b) continue;
          const sel = (vSelTrack !== null && b[1] === vSelTrack);
          const col = sel ? '#ffffff' : (mode === 'track' ? trackCol(b[1]) : (COLORS[b[0]] || '#38bdf8'));
          drawProjectedWireframe(ctx, flat, sx, sy, col, false, sel ? 2.8 : 1.5, `${b[0]}#${b[1]}`);
        }
      }
    }
    // phần overlay (tên cam, mức zoom) vẽ ở hệ toạ độ màn hình, không bị phóng
    ctx.setTransform(K, 0, 0, K, 0, 0);
    const cname = camName.replace('.jpg','');
    if(v.s > 1.001){
      const zt = `x${v.s.toFixed(1)}`;
      ctx.font = 'bold 11px Consolas';
      const zw = ctx.measureText(zt).width + 12;
      ctx.fillStyle = 'rgba(7,11,20,0.82)'; ctx.fillRect(cw - zw - 6, ch - 26, zw, 20);
      ctx.fillStyle = '#fbbf24'; ctx.fillText(zt, cw - zw, ch - 12);
    }
    ctx.font = 'bold 11px Consolas';
    ctx.fillStyle = 'rgba(7,11,20,0.82)';
    ctx.fillRect(6, 6, ctx.measureText(cname).width + 16, 20);
    ctx.fillStyle = '#38bdf8';
    ctx.fillText(cname, 12, 20);
  };

  if(IMG_CACHE[imgUrl] && IMG_CACHE[imgUrl].complete) render(IMG_CACHE[imgUrl]);
  else {
    const im = IMG_CACHE[imgUrl] || new Image();
    im.onload = () => render(im);
    im.src = imgUrl;
    IMG_CACHE[imgUrl] = im;
  }
}

/* --- Danh sách lỗi của Visual Diff (Học viên vs Teacher) + nhảy tới box & zoom --- */
const ISSUE_KINDS = {
  miss:   {label: 'SÓT',          color: '#fbbf24', hint: 'Đáp án có, học viên không vẽ'},
  fp:     {label: 'THỪA',         color: '#f87171', hint: 'Học viên vẽ, đáp án không có'},
  class:  {label: 'SAI CLASS',    color: '#c084fc', hint: 'Nhầm nhãn'},
  pos:    {label: 'LỆCH VỊ TRÍ',  color: '#fb923c', hint: '3D IoU dưới ngưỡng class'},
  yaw:    {label: 'SAI YAW',      color: '#38bdf8', hint: 'Sai hướng > 15°'},
  bottom: {label: 'LỆCH ĐÁY',     color: '#a3e635', hint: 'Đáy box lệch mặt đất > 20 cm'},
  empty:  {label: 'FRAME TRỐNG',  color: '#94a3b8', hint: 'Học viên chưa vẽ gì ở frame này'},
};

function renderIssuePanel(){
  const box = document.getElementById('issuePanel');
  if(!box) return;
  const issues = (ACTIVE_DIFF && ACTIVE_DIFF.issues) || [];
  if(!ACTIVE_DIFF || !issues.length){ box.style.display = 'none'; box.innerHTML = ''; _issueKey = ''; return; }
  const curFrame = (vData && vData.frames && vData.frames[vIdx]) ? vData.frames[vIdx].id : '';
  const key = [ACTIVE_DIFF.id, ISSUE_FILTER, ISSUE_ONLY_FRAME, ISSUE_ONLY_FRAME ? curFrame : '', vFocus ? `${vFocus.frame}:${vFocus.ref_idx}:${vFocus.cmp_idx}` : ''].join('|');
  if(key === _issueKey) return;
  _issueKey = key;
  const counts = {};
  for(const i of issues) for(const k of i.kinds) counts[k] = (counts[k] || 0) + 1;
  const frameNo = id => { const f = vData?.frames?.findIndex(x => x.id === id); return (f >= 0) ? f + 1 : id; };
  const rows = [];
  issues.forEach((it, gi) => {
    if(ISSUE_FILTER !== 'all' && !it.kinds.includes(ISSUE_FILTER)) return;
    if(ISSUE_ONLY_FRAME && it.frame !== curFrame) return;
    rows.push([gi, it]);
  });
  const chips = ['all', ...Object.keys(ISSUE_KINDS).filter(k => counts[k])].map(k => {
    const on = ISSUE_FILTER === k;
    const col = k === 'all' ? '#38bdf8' : ISSUE_KINDS[k].color;
    const n = k === 'all' ? issues.length : counts[k];
    const lbl = k === 'all' ? 'TẤT CẢ' : ISSUE_KINDS[k].label;
    const tip = k === 'all' ? '' : ` title="${ISSUE_KINDS[k].hint}"`;
    return `<button class="chip-btn${on ? ' on' : ''}"${tip} style="--c:${col}" onclick="setIssueFilter('${k}')">${lbl} <b>${n}</b></button>`;
  }).join('');
  const LIMIT = 300;
  const body = rows.slice(0, LIMIT).map(([gi, it]) => {
    const badges = it.kinds.map(k => `<span class="issue-badge" style="--c:${ISSUE_KINDS[k]?.color || '#94a3b8'}">${ISSUE_KINDS[k]?.label || k}</span>`).join('');
    const who = it.label ? `<strong>${it.label}</strong>${it.track !== null && it.track !== undefined && it.track >= 0 ? ` <span class="muted">#${it.track}</span>` : ''}` : '<span class="muted">—</span>';
    const sel = (vFocus && vFocus.gi === gi) ? ' selected' : '';
    return `<tr class="clickable${sel}" onclick="focusIssue(${gi})" title="Bấm để nhảy tới frame, chọn camera thấy rõ nhất và zoom vào box"><td><code>#${frameNo(it.frame)}</code></td><td>${badges}</td><td style="white-space:nowrap;">${who}</td><td class="muted" style="font-size:11.5px;">${it.detail || ''}</td></tr>`;
  }).join('');
  box.style.display = 'block';
  box.innerHTML = `
    <h3 style="margin-top:14px;">⚠️ Danh sách lỗi (${issues.length}) <span class="muted" style="font-weight:400;font-size:11.5px;">bấm một dòng để zoom vào box</span></h3>
    <div class="chip-row">${chips}
      <label class="muted" style="font-size:12px;margin-left:auto;"><input type="checkbox" ${ISSUE_ONLY_FRAME ? 'checked' : ''} onchange="setIssueOnlyFrame(this.checked)" /> Chỉ frame này</label></div>
    <div class="issue-scroll"><table><thead><tr><th>Frame</th><th>Lỗi</th><th>Vật thể</th><th>Chi tiết</th></tr></thead><tbody>${body || '<tr><td colspan="4" class="muted">Không có lỗi nào khớp bộ lọc.</td></tr>'}</tbody></table></div>
    ${rows.length > LIMIT ? `<div class="muted" style="font-size:11.5px;margin-top:4px;">Hiện ${LIMIT}/${rows.length} dòng đầu — hãy dùng bộ lọc để thu hẹp.</div>` : ''}`;
}
function setIssueFilter(k){ ISSUE_FILTER = k; _issueKey = ''; renderIssuePanel(); }
function setIssueOnlyFrame(v){ ISSUE_ONLY_FRAME = !!v; _issueKey = ''; renderIssuePanel(); }

// Chọn camera mà box chiếu lên lớn nhất (đã cắt theo khung ảnh); trả về {cam, bbox logic}
function bestCamForBox(fr, diffFrame, isRef, idx){
  const projMap = isRef ? diffFrame.ref_proj : diffFrame.cmp_proj;
  let best = null;
  for(const cam of fr.cams){
    const ent = (projMap?.[cam] || []).find(e => e[0] === idx);
    if(!ent) continue;
    const im = IMG_CACHE[`${vData.img_base_url}/${fr.id}/${cam}`];
    const nw = (im && im.naturalWidth) || 1600, nh = (im && im.naturalHeight) || 900;
    const cw = fr.cams.length > 1 ? 480 : 960, ch = fr.cams.length > 1 ? 270 : 540;
    const sx = cw / nw, sy = ch / nh, flat = ent[1];
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for(let i = 0; i < 8; i++){ const x = flat[i*2]*sx, y = flat[i*2+1]*sy; x0 = Math.min(x0,x); x1 = Math.max(x1,x); y0 = Math.min(y0,y); y1 = Math.max(y1,y); }
    const cx0 = Math.max(0, x0), cy0 = Math.max(0, y0), cx1 = Math.min(cw, x1), cy1 = Math.min(ch, y1);
    if(cx1 <= cx0 || cy1 <= cy0) continue;
    const area = (cx1 - cx0) * (cy1 - cy0);
    if(!best || area > best.area) best = {cam, area, x0: cx0, y0: cy0, x1: cx1, y1: cy1, cw, ch};
  }
  return best;
}

function focusIssue(gi){
  const it = ACTIVE_DIFF?.issues?.[gi];
  if(!it || !vData) return;
  const fidx = vData.frames.findIndex(f => f.id === it.frame);
  if(fidx < 0) return;
  if(vPlaying) toggleVPlay();
  vFocus = {gi, frame: it.frame, ref_idx: it.ref_idx, cmp_idx: it.cmp_idx};
  vSet(fidx);
  const fr = vData.frames[fidx];
  const df = ACTIVE_DIFF.frames[fr.id];
  // thu nhỏ mọi camera về vừa khung, rồi zoom vào camera tốt nhất
  for(const k of Object.keys(CAM_VIEW)){ CAM_VIEW[k].s = 1; CAM_VIEW[k].tx = 0; CAM_VIEW[k].ty = 0; }
  document.querySelectorAll('#camGrid .cam-cell').forEach(c => { c.classList.remove('big'); const b = c.querySelector('.cam-big'); if(b) b.textContent = '⛶'; });
  let target = null;
  if(df){
    const useRef = it.ref_idx !== null && it.ref_idx !== undefined;
    const idx = useRef ? it.ref_idx : it.cmp_idx;
    if(idx !== null && idx !== undefined){
      const best = bestCamForBox(fr, df, useRef, idx) || (useRef ? bestCamForBox(fr, df, false, it.cmp_idx) : null);
      if(best){
        const bw = Math.max(8, best.x1 - best.x0), bh = Math.max(8, best.y1 - best.y0);
        const v = camView(best.cam);
        v.s = Math.max(1, Math.min(6, Math.min(best.cw / (bw * 2.4), best.ch / (bh * 2.4))));
        v.tx = best.cw / 2 - ((best.x0 + best.x1) / 2) * v.s;
        v.ty = best.ch / 2 - ((best.y0 + best.y1) / 2) * v.s;
        camClamp(v, best.cw, best.ch);
        target = fr.cams.indexOf(best.cam);
      }
    }
  }
  _issueKey = '';
  drawViewer();
  if(target !== null && target >= 0){
    const cell = document.getElementById(`camCv_${target}`)?.parentElement;
    if(cell){
      cell.classList.add('big');
      const b = cell.querySelector('.cam-big'); if(b) b.textContent = '⤡';
      document.querySelectorAll('#camGrid canvas').forEach(camRedraw);
      cell.scrollIntoView({behavior: 'smooth', block: 'nearest'});
    }
  }
}

function drawViewer(){
  if(!vData || !vData.frames || !vData.frames.length) return;
  const fr = vData.frames[vIdx];
  const mode = document.getElementById('vColor').value;
  const show3D = document.getElementById('vProj3D').checked;
  const diffFrame = (ACTIVE_DIFF && ACTIVE_DIFF.frames) ? ACTIVE_DIFF.frames[fr.id] : null;

  const banner = document.getElementById('diffBanner');
  const hint = document.getElementById('diffHintBanner');
  if(ACTIVE_DIFF){
    banner.style.display = 'flex';
    if(hint) hint.style.display = 'none';
    document.getElementById('diffBannerText').innerHTML = `<strong>🔍 ${ACTIVE_DIFF.title}</strong> &nbsp;|&nbsp; <span style="color:var(--green);">┄ Nét đứt xanh: ${ACTIVE_DIFF.ref_label}</span> &nbsp;·&nbsp; <span style="color:var(--cyan);">▬ Xanh dương: Khớp</span> &nbsp;·&nbsp; <span style="color:var(--amber);font-weight:700;">┄ Vàng đậm: SÓT (không vẽ)</span> &nbsp;·&nbsp; <span style="color:var(--red);font-weight:700;">▬ Đỏ đậm: Sai lệch / Mâu thuẫn / Vẽ thừa</span>`;
    renderIssuePanel();
  } else {
    banner.style.display = 'none';
    if(hint) hint.style.display = 'flex';
  }

  if(ACTIVE_DIFF) renderIssuePanel();
  document.getElementById('vFrameText').textContent = `${fr.id} (${vIdx+1}/${vData.frames.length}) · ${fr.boxes.length} boxes · ${fr.cams.length} cam`;

  const cg = document.getElementById('camGrid');
  cg.classList.toggle('multi', fr.cams.length > 1);   // số cột do CSS quyết định theo bề rộng màn hình
  const cw = fr.cams.length > 1 ? 480 : 960;
  const ch = fr.cams.length > 1 ? 270 : 540;
  const K = fr.cams.length > 1 ? 3 : 1.5;   // backing store lớn hơn để zoom vẫn nét
  if(cg.dataset.cams !== fr.cams.join(',')){
    cg.dataset.cams = fr.cams.join(',');
    cg.innerHTML = fr.cams.map((c, idx) => `<div class="cam-cell">
      <canvas id="camCv_${idx}" width="${cw*K}" height="${ch*K}" class="cam-img"></canvas>
      <div class="cam-tools">
        <button class="cam-in" title="Phóng to">＋</button><button class="cam-out" title="Thu nhỏ">－</button>
        <button class="cam-fit" title="Về vừa khung (hoặc double-click)">⟲</button><button class="cam-big" title="Mở rộng ô này">⛶</button>
      </div></div>`).join('');
    fr.cams.forEach((c, idx) => {
      const cvCam = document.getElementById(`camCv_${idx}`);
      Object.assign(cvCam, {_cam: c, _cw: cw, _ch: ch, _k: K});
      camBindEvents(cvCam, cvCam.parentElement);
    });
  }
  fr.cams.forEach((c, idx) => {
    const cvCam = document.getElementById(`camCv_${idx}`);
    if(cvCam) drawCamWith3D(cvCam, `${vData.img_base_url}/${fr.id}/${c}`, c, fr, mode, show3D, diffFrame);
  });

  // BEV canvas
  const cv = document.getElementById('bev'), ctx = cv.getContext('2d'), W = cv.width, H = cv.height;
  ctx.clearRect(0,0,W,H);
  ctx.strokeStyle = 'rgba(56,189,248,0.14)';
  for(const r of [15,30,45,58]){ const px = (r/58)*(W/2-22); ctx.beginPath(); ctx.arc(W/2,H/2,px,0,Math.PI*2); ctx.stroke(); }
  ctx.fillStyle = '#fff'; ctx.fillRect(W/2-4, H/2-9, 8, 18);

  const scPx = (W/2-22)/58;
  vRendered = [];
  if(diffFrame){
    const foc = (vFocus && vFocus.frame === fr.id) ? vFocus : null;
    diffFrame.ref.forEach((b, bi) => {
      const [cls,tid,x,y,z,l,w,h,rx,ry,rz,st] = b;
      const [cx,cy] = w2c(x,y,W,H);
      const bw = Math.max(6, l*scPx), bh = Math.max(4, w*scPx);
      const miss = (st === 'miss' || st === 'only_a');
      ctx.save(); ctx.translate(cx,cy); ctx.rotate(-rz);
      if(foc && foc.ref_idx === bi){ ctx.setLineDash([]); ctx.strokeStyle = '#fff'; ctx.lineWidth = 6; ctx.strokeRect(-bw/2-2,-bh/2-2,bw+4,bh+4); }
      ctx.setLineDash(miss ? [6,3] : [4,3]);
      ctx.strokeStyle = miss ? '#fbbf24' : '#34d399'; ctx.lineWidth = miss ? 2.8 : 1.6; ctx.strokeRect(-bw/2,-bh/2,bw,bh);
      ctx.restore();
      if(miss){ ctx.fillStyle = '#fde68a'; ctx.font = 'bold 11px Consolas'; ctx.fillText(`SÓT ${cls}`, cx+5, cy-5); }
    });
    diffFrame.cmp.forEach((b, bi) => {
      const [cls,tid,x,y,z,l,w,h,rx,ry,rz,st] = b;
      const [cx,cy] = w2c(x,y,W,H);
      const bw = Math.max(6, l*scPx), bh = Math.max(4, w*scPx);
      const bad = (st === 'err' || st === 'conflict' || st === 'fp' || st === 'only_b');
      const col = bad ? '#f87171' : '#38bdf8';
      ctx.save(); ctx.translate(cx,cy); ctx.rotate(-rz);
      if(foc && foc.cmp_idx === bi){ ctx.strokeStyle = '#fff'; ctx.lineWidth = 6; ctx.strokeRect(-bw/2-2,-bh/2-2,bw+4,bh+4); }
      ctx.fillStyle = col; ctx.globalAlpha = bad ? 0.35 : 0.18; ctx.fillRect(-bw/2,-bh/2,bw,bh);
      ctx.globalAlpha = 1; ctx.strokeStyle = col; ctx.lineWidth = bad ? 2.6 : 1.5; ctx.strokeRect(-bw/2,-bh/2,bw,bh);
      ctx.beginPath(); ctx.moveTo(0,0); ctx.lineTo(bw/2+6,0); ctx.stroke();
      ctx.restore();
      if(bad){ ctx.fillStyle = '#fecaca'; ctx.font = 'bold 11px Consolas'; ctx.fillText(st === 'fp' ? `THỪA ${cls}` : `!${cls}`, cx+5, cy-5); }
      vRendered.push({cx,cy,r:Math.max(12,Math.hypot(bw,bh)/2),b});
    });
    return;
  }

  if(document.getElementById('vTrails').checked){
    const tm = {};
    for(let f=Math.max(0,vIdx-8); f<=vIdx; f++) for(const b of vData.frames[f].boxes) (tm[b[1]] = tm[b[1]] || []).push([b[2],b[3],b[0]]);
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

updateConnChip();
refreshStatus().then(() => { scanDataset(); restoreStudioState(); restoreUiState(); });
