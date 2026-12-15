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

let vData = null, vIdx = 0, vPlaying = false, vSelTrack = null, vRendered = [], vLoadSeq = 0;
let ACTIVE_DIFF = null; // { id, pack_id, scene_id, title, ref_label, cmp_label, frames, issues }
let vFocus = null;       // lỗi đang được chọn trong danh sách { frame, ref_idx, cmp_idx }
let ISSUE_FILTER = 'all', ISSUE_ONLY_FRAME = false, _issueKey = '';

function trackCol(t){ return `hsl(${(Math.abs(t)*53)%360}, 85%, 62%)`; }
function pct(v){ return (v === null || v === undefined) ? '—' : `${(v * 100).toFixed(1)}%`; }
const NL = '\n';

/* --- Thành phần giao diện dùng chung: icon (nét kiểu Lucide), empty state, toast, mức điểm --- */
const IC = {
  trophy: '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0z"/><path d="M17 5h3v2a3 3 0 0 1-3 3M7 5H4v2a3 3 0 0 0 3 3"/>',
  compare: '<circle cx="6" cy="6" r="3"/><circle cx="18" cy="18" r="3"/><path d="M13 6h3a2 2 0 0 1 2 2v7M11 18H8a2 2 0 0 1-2-2V9"/>',
  database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  monitor: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  server: '<rect x="3" y="4" width="18" height="7" rx="1.5"/><rect x="3" y="13" width="18" height="7" rx="1.5"/><path d="M7 7.5h.01M7 16.5h.01"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  alert: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
  external: '<path d="M15 3h6v6M10 14 21 3M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
  eye: '<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>',
  box: '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5M12 22V12"/>',
  plug: '<path d="M12 22v-5M9 8V2M15 8V2M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  printer: '<path d="M6 9V2h12v7M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/>',
  play: '<path d="M7 4.5v15l12-7.5z"/>',
  pause: '<rect x="6" y="4.5" width="4" height="15" rx="1"/><rect x="14" y="4.5" width="4" height="15" rx="1"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  fit: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
  expand: '<path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/>',
  shrink: '<path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/>',
  moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/>',
  arrow: '<path d="M5 12h14M13 5l7 7-7 7"/>'
};
function ico(name, cls){ return `<svg class="ico${cls ? ' ' + cls : ''}" viewBox="0 0 24 24" aria-hidden="true">${IC[name] || ''}</svg>`; }
/* Empty state: nói rõ vì sao trống và cách làm cho có dữ liệu */
function emptyHtml(icon, title, desc, actionHtml, compact){
  return `<div class="empty${compact ? ' compact' : ''}"><div class="empty-ico">${ico(icon)}</div><div class="empty-title">${title}</div>${desc ? `<div class="empty-desc">${desc}</div>` : ''}${actionHtml || ''}</div>`;
}
function noticeHtml(tone, html){
  const icon = {ok: 'check', err: 'alert', warn: 'alert', info: 'info'}[tone] || 'info';
  return `<div class="notice ${tone}">${ico(icon)}<div>${html}</div></div>`;
}
function loadingHtml(text){ return `<div class="loading-line"><span class="spinner"></span>${text}</div>`; }
function toast(msg, tone){
  const host = document.getElementById('toastHost');
  if(!host) return;
  const el = document.createElement('div');
  el.className = 'toast ' + (tone || 'info');
  el.setAttribute('role', tone === 'err' ? 'alert' : 'status');
  el.innerHTML = ico({ok: 'check', err: 'alert', warn: 'alert'}[tone] || 'info') + `<div>${esc(msg)}</div>`;
  host.appendChild(el);
  setTimeout(() => { el.classList.add('leaving'); setTimeout(() => el.remove(), 180); }, tone === 'err' ? 6500 : 3800);
}
/* Mức điểm theo ngưỡng đang dùng của tool (≥85 đạt chứng chỉ, ≥65 đạt cơ bản) — chỉ để tô màu, không đổi điểm */
function scoreTone(s){ s = Number(s); return s >= 85 ? 'ok' : (s >= 65 ? 'warn' : 'err'); }
function fmtSize(mb){ if(mb === null || mb === undefined || isNaN(mb)) return '—'; return mb >= 1024 ? `${(mb/1024).toFixed(2)} GB` : `${Number(mb).toFixed(mb >= 100 ? 0 : 1)} MB`; }

function setBtnLoading(btn, loading, text){
  if(!btn) return;
  if(loading){
    if(!btn.dataset.origHtml) btn.dataset.origHtml = btn.innerHTML;
    btn.style.minWidth = btn.offsetWidth + 'px';   // giữ nguyên bề rộng: chữ đổi không làm nút nhảy
    btn.disabled = true;
    btn.classList.add('is-loading');
    btn.setAttribute('aria-busy', 'true');
    btn.innerHTML = `<span class="spinner"></span><span class="btn-label">${text}</span>`;
  } else {
    btn.disabled = false;
    btn.classList.remove('is-loading');
    btn.removeAttribute('aria-busy');
    if(btn.dataset.origHtml) btn.innerHTML = btn.dataset.origHtml;
    delete btn.dataset.origHtml;
    btn.style.minWidth = '';
    btn.classList.add('is-done');
    setTimeout(() => btn.classList.remove('is-done'), 450);
  }
}

/* --- THEME TOGGLE (LIGHT / DARK) & LIGHTBOX --- */
function applyTheme(dark){
  // Token màu đặt trên <html data-theme>; giữ class body.theme-dark cho mã cũ có thể dựa vào
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
  document.body.classList.toggle('theme-dark', !!dark);
  const btn = document.getElementById('btnTheme');
  if(btn){
    btn.innerHTML = ico(dark ? 'sun' : 'moon');
    btn.title = dark ? 'Giao diện sáng' : 'Giao diện tối';
  }
  try { if(bevLast) drawBev(); } catch(_) {}   // BEV vẽ bằng canvas: vẽ lại theo màu theme mới
}
/* Thu gọn thanh bên thành dải icon (màn hình rộng); lưu lựa chọn */
function applySidebarCollapse(on){
  document.body.classList.toggle('nav-collapsed', !!on);
  const b = document.getElementById('btnCollapse');
  if(b){ b.setAttribute('aria-pressed', on ? 'true' : 'false'); b.title = on ? 'Mở rộng thanh bên' : 'Thu gọn thanh bên'; b.setAttribute('aria-label', b.title); }
}
function toggleSidebarCollapse(){
  const next = !document.body.classList.contains('nav-collapsed');
  try { localStorage.setItem('m43_nav_collapsed', next ? '1' : '0'); } catch(_) {}
  applySidebarCollapse(next);
}
(function initSidebar(){ try { applySidebarCollapse(localStorage.getItem('m43_nav_collapsed') === '1'); } catch(_) {} })();
function toggleTheme(){
  const next = document.documentElement.getAttribute('data-theme') !== 'dark';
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
  if(foot) foot.textContent = FULL_MODE ? 'Full Mode · có công cụ mở rộng' : 'Teacher Core Mode';
  if(!FULL_MODE){
    CURRENT_ROLE = 'teacher';
    document.body.classList.remove('role-student');
    document.body.classList.add('role-teacher');
    const badge = document.getElementById('roleTopBadge');
    if(badge){ badge.className = 'pill ext-only'; badge.textContent = 'Giảng viên'; }
    syncViewerAccess();
  }
}

function setRole(role){
  if(!FULL_MODE && role === 'student') return;
  if(role !== CURRENT_ROLE) clearVisualDiff();
  CURRENT_ROLE = role;
  document.body.classList.remove('role-student', 'role-teacher');
  document.body.classList.add(`role-${role}`);
  const bStu = document.getElementById('btnRoleStudent');
  const bTea = document.getElementById('btnRoleTeacher');
  bStu.classList.toggle('active', role === 'student');
  bTea.classList.toggle('active', role === 'teacher');
  bStu.setAttribute('aria-pressed', role === 'student' ? 'true' : 'false');
  bTea.setAttribute('aria-pressed', role === 'teacher' ? 'true' : 'false');
  document.getElementById('roleSubTitle').textContent = role === 'student' ? 'Cổng tự học 3D (học viên)' : 'Đào tạo & QA 3D LiDAR';
  const badge = document.getElementById('roleTopBadge');
  if(badge){
    badge.className = role === 'student' ? 'pill cyan ext-only' : 'pill ext-only';
    badge.textContent = role === 'student' ? 'Chế độ học viên' : 'Giảng viên';
  }
  if(role === 'student'){
    switchGradeSub('single');
    openTab('t-learn');
  } else {
    openTab('t-home');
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

function openTab(tabId, deferScene = false){
  const review = tabId === 't-review';
  if(CURRENT_ROLE !== 'teacher' && (review || tabId === 't-consensus')) return;
  if(review) tabId = 't-consensus';
  if(tabId === 't-consensus') setConsensusStep(review ? 'inspect' : 'build');
  if(tabId !== 't-viewer' && ACTIVE_DIFF?.kind === 'consensus') resetViewer();
  if(tabId !== 't-viewer') closeDrive();
  closeNav();
  try { localStorage.setItem('m43_tab', tabId); } catch(_) {}
  document.querySelectorAll('.nav-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tabId));
  document.querySelectorAll('.pane').forEach(p => p.classList.toggle('active', p.id === tabId));
  document.body.classList.toggle('view-viewer', tabId === 't-viewer');   // Soi 3D: bỏ giới hạn bề rộng trang cho khung BEV + camera
  window.scrollTo(0, 0);
  updatePackCtx(tabId);
  if(tabId === 't-home') renderWorkspace();
  if(tabId === 't-consensus'){
    reviewWorkChanged(workPackId(),document.getElementById('cgScene').value);
    if(review) reviewQueueFocus();
  }
  if(tabId === 't-packs' && !document.querySelector('#sceneScanWrap table') && !document.querySelector('#btnScan[aria-busy]')) scanDataset();
  if(tabId === 't-grade' && CURRENT_ROLE === 'student') switchGradeSub('single');
  if(tabId === 't-viewer'){
    if(syncViewerAccess() && !vData && !deferScene) loadScene();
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
  const tagMap = { nuscenes: '6 cam · GT', kitti: 'KITTI · GT', custom_pcd: 'Raw · không GT' };
  wrap.innerHTML = ALL_ADAPTERS.map(a => `
    <div class="adapter-card ${a.id === ACTIVE_ADAPTER ? 'active' : ''}" role="button" tabindex="0" aria-pressed="${a.id === ACTIVE_ADAPTER}" onclick="selectAdapter('${a.id}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();selectAdapter('${a.id}');}">
      <div class="a-title"><span>${esc(a.name)}</span><span class="pill" style="margin-left:auto;">${tagMap[a.id] || 'Plugin'}</span></div>
      <div class="a-desc">${esc(a.description)}</div>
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
    document.getElementById('sceneScanWrap').innerHTML = emptyHtml('search', 'Chưa quét nguồn này', 'Bấm <strong>Quét dữ liệu</strong> để nạp danh sách scene.', '', true);
  }
  updateSceneSelCount();
}

/* Thông tin tóm tắt một bộ đề, chỉ lấy từ dữ liệu /api/status trả về (thư mục + MANIFEST) */
const PACK_GROUPS = [['nuscenes', 'nuScenes · Bộ chuẩn', 'có đáp án gốc'], ['own', 'Bộ của hệ thống', 'chỉ các cảnh đã phê duyệt']];
function packGroups(list){ return PACK_GROUPS.map(([k, t, sub]) => ({k, t, sub, items: list.filter(p => (p.source || 'nuscenes') === k)})).filter(g => g.items.length); }
function packName(p){ return String(p.label || p.id).replace(/^Bộ đề:\s*/, ''); }
function packScenes(p){ return p.teacher_zips.length ? p.teacher_zips.map(z => z.replace(/_teacher\.zip$/, '')) : p.student_zips.map(z => z.replace(/_student\.zip$/, '')); }
function packSizeMb(p){
  const list = p.manifest && Array.isArray(p.manifest.packs) ? p.manifest.packs : null;
  if(!list || !list.length) return null;
  return list.reduce((s, x) => s + (Number(x.size_mb) || 0), 0);
}

function populatePackSelectors(){
  const sel = document.getElementById('activePackSelect');
  sel.innerHTML = packGroups(ALL_PACKS).map(g => `<optgroup label="${esc(g.t)}">${g.items.map(p => `<option value="${esc(p.id)}" ${p.id===ACTIVE_PACK_ID?'selected':''}>${esc(packName(p))} · ${packScenes(p).length} scene</option>`).join('')}</optgroup>`).join('');
  document.getElementById('packCount').textContent = ALL_PACKS.length;

  const wrap = document.getElementById('allPacksWrap');
  wrap.innerHTML = ALL_PACKS.length ? `<table>
    <thead><tr><th>Bộ đề</th><th class="num">Dung lượng</th><th></th></tr></thead>
    <tbody>${packGroups(sortedPacks()).map(g => `<tr class="pack-group"><td colspan="3">${esc(g.t)} <span>· ${g.items.length} bộ · ${esc(g.sub)}</span></td></tr>` + g.items.map(p => {
      const on = p.id === ACTIVE_PACK_ID;
      return `<tr class="pack-row ${on ? 'is-active' : ''}" onclick="selectPack('${esc(p.id)}')" title="${esc(p.rel_root)}/">
      <td><div class="pk">${thumbHtml(p)}<div class="pk-txt"><strong>${esc(packName(p))}</strong><div class="cell-sub">${packScenes(p).length} cảnh · ${p.student_zips.length + p.teacher_zips.length} file ZIP</div></div></div></td>
      <td class="num nowrap">${fmtSize(packSizeMb(p))}</td>
      <td class="num">${on ? `<span class="pill info">${ico('check','ico-sm')}Đang dùng</span>` : `<button class="btn sm soft" onclick="event.stopPropagation(); selectPack('${esc(p.id)}')">Dùng</button>`}</td>
    </tr>`; }).join('')).join('')}</tbody></table>`
    : emptyHtml('box', 'Chưa có bộ đề nào', 'Quét nuScenes-mini và đóng gói bộ đề đầu tiên ở khung bên trái.');

  renderActivePackDetails();
  renderWorkspace();
}

/* Nút chọn bộ đề trên thanh trên cùng: bảng chọn có ảnh, số scene, dung lượng */
// Bộ đang dùng lên đầu, bộ chính thức kế tiếp, còn lại theo tên (Bài 1, Bài 2, ... đúng thứ tự số)
function sortedPacks(){
  const rank = p => p.id === ACTIVE_PACK_ID ? 0 : (p.id === 'default' ? 1 : 2);
  return [...ALL_PACKS].sort((a, b) => rank(a) - rank(b) || packName(a).localeCompare(packName(b), 'vi', {numeric: true}));
}
function renderPackMenu(){
  const m = document.getElementById('packMenu');
  if(!m) return;
  m.innerHTML = `<div class="pm-head">Chọn bộ đề <span>Dùng chung cho Giao bài, Chấm bài và Soi 3D</span></div>
    <div class="pm-list">${packGroups(sortedPacks()).map(g => `<div class="pm-group">${esc(g.t)} <span>${esc(g.sub)}</span></div>` + g.items.map(p => {
      const on = p.id === ACTIVE_PACK_ID;
      return `<button type="button" role="option" aria-selected="${on}" class="pm-item${on ? ' on' : ''}" onclick="pickPack('${esc(p.id)}')">
        ${thumbHtml(p)}<span class="pm-txt"><b>${esc(packName(p))}</b><small>${packScenes(p).length} cảnh · ${fmtSize(packSizeMb(p))} · ${esc(packScenes(p).slice(0, 2).join(', '))}</small></span>
        ${on ? `<span class="pm-check">${ico('check','ico-sm')}</span>` : ''}</button>`; }).join('')).join('')}</div>
    <button type="button" class="pm-foot" onclick="togglePackMenu(false); openTab('t-official')">${ico('box','ico-sm')}Mở Kho đề chính thức…</button>`;
}
function togglePackMenu(open){
  const m = document.getElementById('packMenu'), b = document.getElementById('packBtn');
  if(!m) return;
  open = open ?? m.hidden;
  m.hidden = !open; b.setAttribute('aria-expanded', open);
  if(open){ renderPackMenu(); m.querySelector('.pm-item.on, .pm-item')?.focus(); }
}
function pickPack(pid){
  togglePackMenu(false);
  if(pid === ACTIVE_PACK_ID) return;
  selectPack(pid);
  const p = getActivePack();
  toast(`Đã chuyển sang bộ đề “${packName(p)}”. Giao bài, Chấm bài và Soi 3D dùng bộ đề này.`, 'ok');
}
document.addEventListener('click', e => { if(!e.target.closest('.pack-picker')) togglePackMenu(false); });
document.addEventListener('keydown', e => {
  const m = document.getElementById('packMenu');
  if(!m || m.hidden) return;
  if(e.key === 'Escape'){ togglePackMenu(false); document.getElementById('packBtn').focus(); }
  if(e.key === 'ArrowDown' || e.key === 'ArrowUp'){
    const items = [...m.querySelectorAll('.pm-item')], i = items.indexOf(document.activeElement);
    items[(i + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length]?.focus(); e.preventDefault();
  }
});
function selectPack(pid){
  if(!ALL_PACKS.some(p => p.id === pid)) return;
  const replay = !drivePanel.hidden;
  if(pid !== ACTIVE_PACK_ID || ACTIVE_DIFF?.kind === 'consensus') resetViewer();
  ACTIVE_PACK_ID = pid;
  document.getElementById('activePackSelect').value = pid;
  populatePackSelectors();
  if(document.getElementById('t-viewer').classList.contains('active')) loadScene(null, {replay});
}
function onPackChange(){ selectPack(document.getElementById('activePackSelect').value); }

function renderActivePackDetails(){
  const p = getActivePack();
  if(!p) return;
  try { localStorage.setItem('m43_pack', ACTIVE_PACK_ID); } catch(_) {}
  const sceneIds = packScenes(p);
  const cams = sceneIds.length && p.manifest ? (heroCams(p, sceneIds[0])[0] === 'CAM_FRONT.jpg' ? ' · 6 camera' : ' · 1 camera') : '';
  document.getElementById('activePackMeta').textContent = p.source === 'own'
    ? `Đề chính thức · ${sceneIds.length} cảnh đã duyệt` : `nuScenes · ${sceneIds.length} cảnh${cams} · ${fmtSize(packSizeMb(p))}`;
  document.getElementById('packBtnName').textContent = packName(p);
  renderPackMenu();
  document.getElementById('activePackMeta').title = p.rel_root + '/';
  const zsub = document.getElementById('zipPanelSub');
  if(zsub) zsub.textContent = packName(p);

  const optHtml = sceneIds.map(s => `<option value="${esc(s)}">${esc(s)}</option>`).join('');
  document.getElementById('cvatScene').innerHTML = optHtml;
  document.getElementById('gradeScene').innerHTML = optHtml;
  const sceneSelect = document.getElementById('vScene');
  const before = sceneSelect.value;
  sceneSelect.innerHTML = optHtml;
  if(vData?.pack_id === ACTIVE_PACK_ID && sceneIds.includes(before)) sceneSelect.value = before;
  setViewerNotice(sceneIds.length ? '' : `Bộ đề “${packName(p)}” chưa có scene nào để soi. Chọn bộ đề khác ở thanh trên hoặc đóng gói bộ đề mới.`);
  document.getElementById('consScene').innerHTML = `<option value="">Không chọn (chỉ QA hộp 3D)</option>` + optHtml;
  if(ACTIVE_DIFF?.kind === 'consensus') setReviewScene(ACTIVE_DIFF);

  const teaHtml = p.teacher_zips.map(z => {
    const version = p.approved_versions?.[z.replace(/_teacher\.zip$/, '')];
    return `<option value="${esc(z)}">${esc(z)}${version ? ' · v'+version : ''}</option>`;
  }).join('');
  document.getElementById('teacherSelect').innerHTML = teaHtml;
  document.getElementById('batchTeacherSelect').innerHTML = teaHtml;

  const box = document.getElementById('packTableWrap');
  if(p.manifest && p.manifest.packs){
    box.innerHTML = `<table>
      <thead><tr><th>File</th><th class="num">Frame</th><th class="num">Dung lượng</th><th></th></tr></thead>
      <tbody>${p.manifest.packs.map(x => `<tr title="${esc(x.scene_id)}_${esc(x.role)}.zip · SHA-256 ${esc(x.sha256)}">
        <td><div class="zip-name"><b>${esc(x.scene_id)}</b>${x.role === 'teacher' ? '<span class="pill info">Đáp án</span>' : '<span class="pill">Học viên</span>'}</div></td>
        <td class="num" title="${x.pcd_count} khung LiDAR · ${x.image_count} ảnh camera">${x.pcd_count}</td>
        <td class="num nowrap">${fmtSize(x.size_mb)}</td>
        <td class="num"><a class="btn sm soft" aria-label="Tải ${esc(x.scene_id)}_${esc(x.role)}.zip" href="/files/${x.file.replace(/\\/g,'/')}" download>${ico('download','ico-sm')}Tải</a></td>
      </tr>`).join('')}</tbody></table>`;
  } else {
    const zlist = [...p.student_zips.map(z => ['student', z]), ...p.teacher_zips.map(z => ['teacher', z])];
    box.innerHTML = zlist.length
      ? `<table><thead><tr><th>Gói ZIP</th><th>Loại</th><th></th></tr></thead><tbody>${zlist.map(([role, z]) => `<tr>
          <td><code>${esc(z)}</code></td><td><span class="pill">${role === 'teacher' ? 'Đáp án' : 'Học viên'}</span></td>
          <td class="num"><a class="btn sm soft" aria-label="Tải ${esc(z)}" href="${esc(zipUrl(p, role, z))}" download="${esc(z)}">${ico('download','ico-sm')}Tải</a></td></tr>`).join('')}</tbody></table>
         <p class="hint" style="padding:8px 12px;">Bộ đề này không có MANIFEST.json nên không hiện được số frame, dung lượng và SHA-256.</p>`
      : emptyHtml('box', 'Bộ đề chưa có file ZIP', 'Đóng gói lại bộ đề này để tạo bản học viên và bản đáp án.', '', true);
  }
}

let STATUS = null, STATUS_ERR = '', STATUS_AT = null;
async function refreshStatus(selectId){
  const btn = document.getElementById('btnRefresh');
  setBtnLoading(btn, true, '<span class="lbl">Đang tải</span>');
  let st;
  try {
    const res = await fetch('/api/status');
    if(!res.ok) throw new Error(`HTTP ${res.status}`);
    st = await res.json();
    STATUS = st; STATUS_ERR = ''; STATUS_AT = new Date();
    const demoBtn = document.getElementById('btnDemoBatch');
    if(demoBtn){ const n = (st.demo_samples || []).length; demoBtn.hidden = !n || CURRENT_ROLE === 'student'; demoBtn.title = `Chấm ${n} bài mẫu có sẵn, không cần chọn file`; }
  } catch(e){
    STATUS_ERR = String(e && e.message || e); STATUS_AT = new Date();
    const ns = document.getElementById('nuscStatus');
    ns.className = 'status-chip sys-chip err'; ns.innerHTML = ico('alert', 'ico-sm') + 'Máy chủ không phản hồi';
    renderWorkspace();
    toast('Không đọc được trạng thái máy chủ Studio: ' + STATUS_ERR, 'err');
    return;
  } finally { setBtnLoading(btn, false); }
  const urlFull = new URLSearchParams(window.location.search).get('mode') === 'full';
  applyFeatureMode(Boolean(st.full_mode || urlFull));
  const ns = document.getElementById('nuscStatus');
  ns.className = 'status-chip sys-chip ' + (st.nuscenes_ready ? 'ok' : 'warn');
  ns.innerHTML = st.nuscenes_ready ? ico('check', 'ico-sm') + 'Hệ thống sẵn sàng' : ico('alert', 'ico-sm') + 'Thiếu nuScenes-mini';
  ns.title = st.nuscenes_ready ? 'Máy chủ Studio đang chạy, đã có data/nuScenes-mini/v1.0-mini' : 'Máy chủ đang chạy nhưng chưa có data/nuScenes-mini/v1.0-mini';
  ALL_ADAPTERS = st.adapters || [];
  ALL_PACKS = st.packs || [];
  if(selectId && ALL_PACKS.some(p => p.id === selectId)){
    ACTIVE_PACK_ID = selectId;
  } else if(ACTIVE_PACK_ID === 'default' || !ALL_PACKS.some(p => p.id === ACTIVE_PACK_ID)){
    ACTIVE_PACK_ID = ALL_PACKS[0]?.id || '';
    let saved = null;
    try { saved = localStorage.getItem('m43_pack'); } catch(_) {}
    if(saved && ALL_PACKS.some(p => p.id === saved)) ACTIVE_PACK_ID = saved;
    else if(ALL_PACKS.some(p => p.id === 'Demo_6Cam_Full')) ACTIVE_PACK_ID = 'Demo_6Cam_Full';
  }
  renderAdapters();
  const active = getActivePack();
  const staleScene = !!vData && ACTIVE_DIFF?.kind !== 'consensus' && (vData.pack_id !== ACTIVE_PACK_ID || !active || !packScenes(active).includes(vData.scene_id) ||
    (active.source === 'own' && !ACTIVE_DIFF && active.approved_versions?.[vData.scene_id] !== vData.answer_version));
  if(staleScene) resetViewer();
  populatePackSelectors();
  reviewInit(st);
  renderWorkCatalog(st);
  LAST_ST = st; renderTodo();
  if(staleScene && document.getElementById('t-viewer').classList.contains('active')) loadScene();
}

/* --- WORKSPACE (Tổng quan): chỉ hiện dữ liệu thật đã có; thiếu dữ liệu thì hiện trạng thái trống --- */
function fmtWhen(s){
  if(!s) return '';
  const d = new Date(String(s).replace(' ', 'T'));
  if(isNaN(d)) return String(s);
  const now = new Date(), sameDay = d.toDateString() === now.toDateString();
  return sameDay ? d.toLocaleTimeString('vi-VN', {hour: '2-digit', minute: '2-digit'}) : d.toLocaleDateString('vi-VN', {day: '2-digit', month: '2-digit'}) + ' ' + d.toLocaleTimeString('vi-VN', {hour: '2-digit', minute: '2-digit'});
}
function renderWorkspace(){
  const g = document.getElementById('wsGreeting');
  if(!g) return;
  const p = getActivePack();
  g.innerHTML = `Xin chào, ${CVAT_ONLINE && CVAT_USER ? esc(CVAT_USER) : 'Giảng viên'}!`;
  const sum = document.getElementById('wsSummary');
  if(STATUS_ERR && !STATUS) sum.textContent = 'Không đọc được trạng thái máy chủ Studio. Kiểm tra cửa sổ chạy m43_studio.py rồi bấm Làm mới.';
  else if(!STATUS) sum.textContent = 'Đang đọc trạng thái máy chủ…';
  else if(!p) sum.textContent = 'Chưa có bộ đề nào. Bắt đầu bằng việc quét nuScenes-mini và đóng gói bộ đề đầu tiên.';
  else {
    const graded = CVAT_ASSIGN.filter(a => a.last_grade).length;
    sum.innerHTML = `Bộ đề đang chọn: <strong>${esc(packName(p))}</strong> · ${packScenes(p).length} cảnh. ` +
      (CVAT_ONLINE ? `Lớp trên CVAT có ${CVAT_ASSIGN.length} bài đã giao, ${graded} bài đã chấm.` : 'Chưa kết nối CVAT trong phiên này.');
  }
  renderHero();

  // Trạng thái hệ thống: chỉ báo những gì đã thật sự kiểm tra
  const sys = document.getElementById('wsSys');
  const row = (icon, name, desc, tone, label, title) => `<li ${title ? `title="${esc(title)}"` : ''}>
    <span class="sys-ico">${ico(icon)}</span><span class="sys-k">${name}</span><span class="sys-d">${desc}</span>
    <span class="pill sq ${tone}">${tone === 'ok' ? ico('check', 'ico-sm') : ''}${label}</span></li>`;
  const rows = [];
  if(STATUS){
    rows.push(row('database', 'nuScenes-mini', STATUS.nuscenes_ready ? 'Bộ dữ liệu sẵn sàng' : 'Chưa có data/nuScenes-mini', STATUS.nuscenes_ready ? 'ok' : 'warn', STATUS.nuscenes_ready ? 'Sẵn sàng' : 'Thiếu', 'data/nuScenes-mini/v1.0-mini'));
  } else rows.push(row('database', 'nuScenes-mini', 'Chưa rõ', '', 'Chưa rõ'));
  rows.push(CVAT_ONLINE
    ? row('monitor', 'CVAT', `Đã kết nối (${esc(cvatHost(CVAT_ONLINE_URL))})`, 'ok', 'Đã kết nối', CVAT_ONLINE_URL)
    : row('monitor', 'CVAT', 'Chưa kết nối trong phiên này', '', 'Chưa kết nối', 'Kết nối ở mục Giao bài & CVAT'));
  rows.push(p ? row('box', 'Bộ đề đang chọn', esc(packName(p)), 'info', `${packScenes(p).length} cảnh`, p.rel_root)
              : row('box', 'Bộ đề đang chọn', 'Chưa có', '', '—'));
  if(STATUS_ERR) rows.push(row('server', 'Máy chủ Studio', esc(STATUS_ERR), 'err', 'Lỗi', STATUS_ERR));
  else if(STATUS) rows.push(row('server', 'Máy chủ Studio', `${STATUS.in_docker ? 'Docker' : 'Python local'} · ${FULL_MODE ? 'Full Mode' : 'Teacher Core'}`, 'ok', 'Online', 'Kiểm tra lúc ' + (STATUS_AT ? STATUS_AT.toLocaleTimeString('vi-VN') : '')));
  else rows.push(row('server', 'Máy chủ Studio', 'Đang kiểm tra…', '', '…'));
  sys.innerHTML = rows.join('');

  // Bộ đề gần đây (thứ tự server trả về), ảnh thu nhỏ lấy từ frame đầu của scene đầu tiên
  const wp = document.getElementById('wsPacks');
  document.getElementById('wsPackCount').textContent = STATUS ? `${ALL_PACKS.length} bộ` : '';
  if(!STATUS){ if(STATUS_ERR) wp.innerHTML = emptyHtml('alert', 'Không tải được danh sách bộ đề', esc(STATUS_ERR), '<button class="btn sm" onclick="refreshStatus()">Thử lại</button>', true); }
  else if(!ALL_PACKS.length) wp.innerHTML = emptyHtml('box', 'Chưa có bộ đề nào', 'Quét nuScenes-mini, chọn cảnh và đóng gói bộ đề đầu tiên.', `<button class="btn sm primary" onclick="openTab('t-packs')">Tạo bộ đề</button>`);
  else wp.innerHTML = `<table class="ws-pack-table"><thead><tr><th>Tên bộ đề</th><th class="num">Số cảnh</th><th class="num">Kích thước</th><th class="num">Thao tác</th></tr></thead><tbody>${
    ALL_PACKS.slice(0, 3).map(x => {
      const on = x.id === ACTIVE_PACK_ID, sc = packScenes(x), id = esc(x.id).replace(/'/g, '');
      const mb = packSizeMb(x);
      return `<tr class="${on ? 'is-active' : ''}">
        <td><div class="pk">${thumbHtml(x)}<div class="pk-txt"><strong title="${on ? 'Bộ đề đang chọn' : ''}">${esc(packName(x))}</strong><div class="cell-sub">${esc(sc.slice(0, 2).join(', '))}${sc.length > 2 ? '…' : ''}</div></div></div></td>
        <td class="num">${sc.length}</td><td class="num">${mb === null ? '—' : '~ ' + fmtSize(mb)}</td>
        <td class="num nowrap"><button class="btn sm soft" onclick="wsPackDetail('${id}')">Chi tiết</button>
          <button class="btn sm icon" onclick="wsPackView('${id}')" title="Soi 3D bộ đề này" aria-label="Soi 3D ${esc(packName(x))}">${ico('eye', 'ico-sm')}</button></td></tr>`;
    }).join('')}</tbody></table>`;

  renderCta(p);

  // Hoạt động gần đây: lần chấm cả lớp gần nhất + điểm từng bài (dữ liệu thật của tài khoản CVAT đang kết nối)
  const act = document.getElementById('wsActivity');
  if(!CVAT_ONLINE){
    act.innerHTML = emptyHtml('clock', 'Chưa có hoạt động để hiện', 'Lịch sử chấm bài gắn với tài khoản CVAT của từng giảng viên. Kết nối CVAT để xem hoạt động của lớp bạn.', `<button class="btn sm" onclick="openTab('t-cvat')">Kết nối CVAT</button>`, true);
    return;
  }
  const items = [];
  if(LAST_RUN) items.push({at: LAST_RUN.at, tone: LAST_RUN.graded ? '' : 'err', title: `Chấm cả lớp: ${LAST_RUN.graded}/${LAST_RUN.count} bài · ${esc(LAST_RUN.scene_id || '')}`, who: esc(CVAT_USER || '')});
  CVAT_ASSIGN.filter(a => a.last_grade && a.last_grade.at).forEach(a => items.push({
    at: a.last_grade.at, tone: scoreTone(a.last_grade.score), title: `Chấm bài task <a href="${esc(a.url)}" target="_blank" rel="noopener">#${a.task_id}</a> · <strong>${Number(a.last_grade.score).toFixed(1)}</strong> điểm`, who: esc(a.username)}));
  items.sort((x, y) => String(y.at).localeCompare(String(x.at)));
  const top = items.slice(0, 6);
  const today = new Date().toDateString();
  const allToday = top.every(i => { const d = new Date(String(i.at).replace(' ', 'T')); return !isNaN(d) && d.toDateString() === today; });
  act.innerHTML = top.length
    ? `<ul class="tl ${allToday ? 'short' : ''}">${top.map(i => `<li><span class="tl-time">${esc(fmtWhen(i.at))}</span><span class="tl-dot ${i.tone}"></span><span class="tl-text">${i.title}</span><span class="tl-who">${i.who}</span></li>`).join('')}</ul>`
    : emptyHtml('clock', 'Chưa chấm bài nào', 'Giao bài cho lớp, rồi kéo bài về chấm ở mục Chấm bài & Xếp hạng.', `<button class="btn sm" onclick="openTab('t-grade')">Sang Chấm bài</button>`, true);
}

function cvatHost(u){ try { return new URL(u).host; } catch(_) { return String(u || ''); } }
function wsPackDetail(pid){ selectPack(pid); openTab('t-official'); }
function wsPackView(pid){
  selectPack(pid);
  openTab('t-viewer');
  if(vData && vData.pack_id && vData.pack_id !== ACTIVE_PACK_ID && !ACTIVE_DIFF) loadScene();
}

/* Ảnh camera thật trong bộ đề: <rel_root>/<teacher|student>/<scene>/related_images/default/<frame>/<cam> */
function packImgBase(p, scene){
  const role = p.source !== 'own' && p.teacher_zips.length ? 'teacher' : 'student';
  return `/files/${String(p.rel_root).split('/').map(encodeURIComponent).join('/')}/${role}/${encodeURIComponent(scene)}/related_images/default`;
}
/* Tên file ảnh camera: bộ 6 camera lưu CAM_*.jpg, bộ 1 camera lưu image_0.jpg.
   Suy ra từ MANIFEST (số ảnh / số frame) để không phải đoán thử gây lỗi 404. */
function heroCams(p, scene){
  const m = p.manifest && Array.isArray(p.manifest.packs) ? p.manifest.packs.find(x => x.scene_id === scene) : null;
  if(m && Number(m.pcd_count) > 0) return Number(m.image_count) / Number(m.pcd_count) >= 2 ? ['CAM_FRONT.jpg'] : ['image_0.jpg'];
  return ['CAM_FRONT.jpg', 'image_0.jpg'];
}
function thumbHtml(p){
  const sc = packScenes(p)[0];
  if(!sc) return `<span class="pk-thumb none">${ico('box', 'ico-sm')}</span>`;
  const base = packImgBase(p, sc) + '/frame_000000/', cams = heroCams(p, sc);
  return `<img class="pk-thumb" loading="lazy" alt="" src="${base}${cams[0]}" ${cams[1] ? `data-alt="${base}${cams[1]}"` : ''} onerror="thumbFallback(this)" />`;
}
function thumbFallback(img){
  const alt = img.getAttribute('data-alt');
  if(alt){ img.removeAttribute('data-alt'); img.src = alt; return; }
  const sp = document.createElement('span');
  sp.className = 'pk-thumb none'; sp.innerHTML = ico('box', 'ico-sm');
  img.replaceWith(sp);
}

/* Banner Tổng quan: frame camera thật của bộ đề đang chọn + hộp 3D đáp án chiếu lên ảnh (từ /api/scene, server đã cache) */
let HERO_PACK = null, HERO_LAST = null;
const HERO_SCENE = {};
function loadImg(src){ return new Promise((ok, no) => { const im = new Image(); im.onload = () => ok(im); im.onerror = no; im.src = src; }); }
async function renderHero(){
  const box = document.getElementById('wsHeroMedia'), cap = document.getElementById('wsHeroCap');
  if(!box) return;
  const p = getActivePack();
  if(!p){ HERO_PACK = null; HERO_LAST = null; box.classList.remove('has-img'); cap.textContent = ''; return; }
  if(HERO_PACK === p.id){
    // khung ảnh có thể đã đổi kích thước (hoặc lúc vẽ đang ẩn ở tab khác): vẽ lại từ ảnh đã tải
    const cv = document.getElementById('wsHeroCanvas');
    if(HERO_LAST && cv && cv.width !== Math.round(cv.parentElement.clientWidth * Math.min(window.devicePixelRatio || 1, 2))) heroPaint(...HERO_LAST);
    return;
  }
  HERO_PACK = p.id;
  const scene = packScenes(p)[0];
  box.classList.remove('has-img'); cap.textContent = '';
  if(!scene) return;
  const base = packImgBase(p, scene);
  let im = null, cam = null;
  for(const c of heroCams(p, scene)){ try { im = await loadImg(`${base}/frame_000000/${c}`); cam = c; break; } catch(_) {} }
  if(HERO_PACK !== p.id || !im) return;
  heroPaint(im, null, null);
  box.classList.add('has-img');
  cap.textContent = `${scene} · frame_000000`;
  try {
    let sd = HERO_SCENE[p.id];
    if(!sd){
      const r = await fetch(`/api/scene?pack=${encodeURIComponent(p.id)}&id=${encodeURIComponent(scene)}`);
      sd = await r.json();
      if(sd && !sd.error) HERO_SCENE[p.id] = sd;
    }
    if(HERO_PACK !== p.id || !sd || sd.error || !Array.isArray(sd.frames)) return;
    // frame có nhiều hộp chiếu lên camera trước nhất
    let best = null, bestN = 0;
    for(const f of sd.frames){
      const c = f.cams.includes('CAM_FRONT.jpg') ? 'CAM_FRONT.jpg' : f.cams[0];
      const n = (f.proj && f.proj[c] || []).length;
      if(n > bestN){ bestN = n; best = [f, c]; }
    }
    if(!best) return;
    const [f, c] = best;
    const im2 = (f.id === 'frame_000000' && c === cam) ? im : await loadImg(`${sd.img_base_url}/${f.id}/${c}`);
    if(HERO_PACK !== p.id) return;
    heroPaint(im2, f, c);
    cap.textContent = `${scene} · ${f.id} · ${bestN} hộp 3D đáp án`;
  } catch(_) { /* giữ ảnh không có hộp */ }
}
function heroPaint(im, f, cam){
  HERO_LAST = [im, f, cam];
  const cv = document.getElementById('wsHeroCanvas');
  if(!cv || !cv.parentElement.clientWidth) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const W = Math.round(cv.parentElement.clientWidth * dpr), H = Math.round(cv.parentElement.clientHeight * dpr);
  cv.width = W; cv.height = H;
  const ctx = cv.getContext('2d');
  const nw = im.naturalWidth || 1600, nh = im.naturalHeight || 900;
  const s = Math.max(W / nw, H / nh), dw = nw * s, dh = nh * s;
  const ox = (W - dw) * 0.6, oy = (H - dh) * 0.55;
  ctx.clearRect(0, 0, W, H);
  ctx.drawImage(im, ox, oy, dw, dh);
  if(!f || !f.proj || !f.proj[cam]) return;
  ctx.save(); ctx.translate(ox, oy);
  for(const [bIdx, flat] of f.proj[cam]){
    const b = f.boxes[bIdx];
    if(!b || !flat || flat.length < 16) continue;
    const col = COLORS[b[0]] || '#38bdf8', pts = [];
    for(let i = 0; i < 8; i++) pts.push([flat[i*2] * s, flat[i*2+1] * s]);
    ctx.fillStyle = col; ctx.globalAlpha = 0.2;
    ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]); for(const i of [1, 2, 3]) ctx.lineTo(pts[i][0], pts[i][1]); ctx.closePath(); ctx.fill();
    ctx.globalAlpha = 1; ctx.strokeStyle = col; ctx.lineWidth = 1.6 * dpr;
    ctx.beginPath(); for(const [a, c] of BOX_EDGES){ ctx.moveTo(pts[a][0], pts[a][1]); ctx.lineTo(pts[c][0], pts[c][1]); } ctx.stroke();
  }
  ctx.restore();
}
let HERO_RT = null;
window.addEventListener('resize', () => { clearTimeout(HERO_RT); HERO_RT = setTimeout(() => { if(HERO_LAST) heroPaint(...HERO_LAST); }, 120); });

/* Thẻ "buổi học tiếp theo": gợi ý bước kế tiếp dựa trên trạng thái thật */
function wsNextStep(){
  if(!STATUS || !ALL_PACKS.length) return ['t-packs', 'Bước tiếp theo: quét nuScenes-mini và đóng gói bộ đề đầu tiên cho lớp.'];
  if(!CVAT_ONLINE) return ['t-cvat', 'Bước tiếp theo: kết nối CVAT để giao bài cho lớp và theo dõi tiến độ.'];
  const done = CVAT_ASSIGN.filter(a => !a.missing && a.state !== 'revoked' && a.job_state === 'completed' && !a.last_grade).length;
  if(done) return ['t-grade', `Có ${done} bài học viên đã báo xong nhưng chưa chấm. Kéo về chấm và xem Visual Diff.`];
  if(!CVAT_ASSIGN.length) return ['t-cvat', 'Lớp chưa có bài nào. Chọn cảnh và học viên để giao bài đầu tiên.'];
  return ['t-cvat', `Lớp đang có ${CVAT_ASSIGN.length} bài đã giao. Theo dõi trạng thái hoặc giao thêm bài mới.`];
}
function renderCta(){
  const t = document.getElementById('wsCtaText');
  if(t) t.textContent = wsNextStep()[1];
  renderTodo();
}
/* Tổng quan: "Việc cần làm tiếp" chỉ đếm từ dữ liệu đã có (trạng thái server, bài đã giao), không gọi thêm API */
var LAST_ST = null;
function renderTodo(){
  const box = document.getElementById('wsTodo');
  if(!box) return;
  const items = [];
  const st = LAST_ST || {};
  const pending = (st.reviews || []).filter(r => r.status === 'pending').length;
  if(pending) items.push(['t-consensus', 'check', `${pending} lần gộp đáp án chờ giảng viên duyệt`, 'Kiểm từng vật rồi phê duyệt hoặc trả lại', 'warn']);
  let noAnswer = 0;
  for(const p of (st.work_packs || []).filter(p => p.source === 'own'))
    for(const f of (p.student_zips || [])){
      const sid = f.replace(/_student\.zip$/, '');
      if(!p.demo_scenes?.includes(sid) && !p.approved_versions?.[sid] && !(st.reviews || []).some(r => r.pack_id === p.id && r.scene_id === sid)) noAnswer++;
    }
  if(noAnswer) items.push(['t-consensus', 'users', `${noAnswer} cảnh chưa có đáp án`, 'Giao cho ≥ 3 người vẽ độc lập rồi gộp', '']);
  const [tab, text] = wsNextStep();
  items.push([tab, 'arrow', text, '', 'info']);
  box.innerHTML = `<ul class="todo-list">${items.map(([t, ic, title, sub, tone], i) => `<li><button class="todo-item ${tone}" onclick="openTab('${t}')">
      <span class="todo-dot" aria-hidden="true"></span>
      <span class="todo-txt"><b>${esc(title)}</b>${sub ? `<small>${esc(sub)}</small>` : ''}</span>
      ${ico('arrow', 'ico-sm todo-go')}</button></li>`).join('')}</ul>`;
}
function wsCtaGo(){ openTab(wsNextStep()[0]); }

/* --- SECTION 1: SCAN & BUILD --- */
function updateSceneSelCount(){
  const el = document.getElementById('sceneSelCount');
  if(!el) return;
  const all = document.querySelectorAll('#sceneScanWrap .sc-chk');
  const on = document.querySelectorAll('#sceneScanWrap .sc-chk:checked').length;
  el.textContent = all.length ? `Đã chọn ${on} / ${all.length} cảnh` : '';
  // ô chọn thả xuống: tóm tắt các cảnh đang chọn
  const txt = document.getElementById('scenePickTxt');
  if(txt){
    const names = [...document.querySelectorAll('#sceneScanWrap .sc-chk:checked')].map(c => c.value);
    txt.textContent = !all.length ? 'Bấm Quét dữ liệu để nạp danh sách cảnh'
      : names.length ? names.join(', ') : 'Chưa chọn cảnh nào';
    txt.classList.toggle('muted', !names.length);
  }
  const head = document.getElementById('scAll');
  if(head){ head.checked = all.length > 0 && on === all.length; head.indeterminate = on > 0 && on < all.length; }
}
document.addEventListener('change', e => { if(e.target && (e.target.classList.contains('sc-chk') || e.target.id === 'scAll')) updateSceneSelCount(); });
// bấm vào bất kỳ đâu trên một dòng cảnh thì tích/bỏ tích dòng đó
document.addEventListener('click', e => {
  const tr = e.target.closest?.('#sceneScanWrap tbody tr');
  if(!tr || e.target.closest('input, label, a, button')) return;
  const c = tr.querySelector('.sc-chk'); if(!c) return;
  c.checked = !c.checked; c.dispatchEvent(new Event('change', {bubbles: true}));
});
// bấm ra ngoài hoặc Esc thì đóng ô chọn cảnh
document.addEventListener('click', e => { const d = document.getElementById('scenePick'); if(d?.open && !d.contains(e.target)) d.open = false; });
document.addEventListener('keydown', e => { const d = document.getElementById('scenePick'); if(e.key === 'Escape' && d?.open){ d.open = false; d.querySelector('summary').focus(); } });

async function scanDataset(){
  const btn = document.getElementById('btnScan');
  setBtnLoading(btn, true, 'Đang quét…');
  const wrap = document.getElementById('sceneScanWrap');
  wrap.innerHTML = loadingHtml('Đang quét nguồn dữ liệu…');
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
    if(!d.ok){ wrap.innerHTML = `<div style="padding:12px;">${noticeHtml('err', esc(d.error))}</div>`; return; }
    if(!d.scenes || !d.scenes.length){ wrap.innerHTML = emptyHtml('search', 'Không tìm thấy scene nào', 'Kiểm tra lại đường dẫn và phiên bản dữ liệu rồi quét lại.', '', true); return; }
    const html = `<table>
      <thead><tr><th class="check-col"><input type="checkbox" id="scAll" aria-label="Chọn tất cả cảnh" onchange="document.querySelectorAll('#sceneScanWrap .sc-chk').forEach(c=>c.checked=this.checked)" /></th><th>Cảnh</th><th>Mô tả</th></tr></thead>
      <tbody>${d.scenes.map((s,i) => `<tr>
        <td class="check-col"><input type="checkbox" class="sc-chk" id="sc_${i}" value="${esc(s.name)}" aria-label="Chọn ${esc(s.name)}" ${i<2?'checked':''} /></td>
        <td class="nowrap"><label for="sc_${i}" class="sc-name"><b>${esc(s.name)}</b><span>${s.nbr_samples} frame</span></label></td>
        <td><div class="scene-desc" title="${esc(s.description_en||'')}">${esc(s.description)}</div>
          <div class="sc-tags">${String(s.tags||'').split(', ').filter(Boolean).map(t => `<span class="sc-tag${t==='Đêm'?' night':''}">${esc(t)}</span>`).join('')}</div></td>
      </tr>`).join('')}</tbody></table>`;
    SCAN_CACHE[ACTIVE_ADAPTER] = html;
    wrap.innerHTML = html;
  } catch(e){
    wrap.innerHTML = `<div style="padding:12px;">${noticeHtml('err', 'Không quét được: ' + esc(e))}</div>`;
  } finally { setBtnLoading(btn, false); updateSceneSelCount(); }
}

function setBuildResult(tone, html){
  const el = document.getElementById('buildResult');
  if(el) el.innerHTML = html ? noticeHtml(tone, html) : '';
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
  setBtnLoading(btn, true, 'Đang đóng gói…');
  let sec = 0;
  setBuildResult('info', `Đang đóng gói <strong>${esc(packName)}</strong> từ ${selected.length} cảnh… (0 giây)`);
  log.textContent = `Đang đóng gói bộ đề mới [${packName}] từ nguồn ${ACTIVE_ADAPTER} (0s)...`;
  const tm = setInterval(() => { sec++; log.textContent = `Đang đóng gói bộ đề mới [${packName}] (${sec}s)... không ghi đè bộ cũ...`; setBuildResult('info', `Đang đóng gói <strong>${esc(packName)}</strong> từ ${selected.length} cảnh… (${sec} giây)`); }, 1000);
  try {
    const res = await fetch('/api/build_pack_set', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body) });
    const d = await res.json();
    log.textContent = `[pack=${d.pack_id || ''}] [exit=${d.returncode}] (${sec}s)\n${d.stdout || ''}${d.stderr ? '\n--- STDERR ---\n' + d.stderr : ''}`;
    if(d.ok && d.pack_id){
      document.getElementById('newPackName').value = '';
      setBuildResult('ok', `Đã đóng gói <strong>${esc(d.pack_id)}</strong> sau ${sec} giây.`);
      toast(`Đã đóng gói bộ đề ${d.pack_id}`, 'ok');
      await refreshStatus(d.pack_id);
    } else {
      setBuildResult('err', `Đóng gói không thành công (mã thoát ${esc(d.returncode ?? '—')}). ${esc(d.error || 'Xem log bên dưới.')}`);
    }
  } catch(e){ log.textContent = 'Lỗi: ' + e; setBuildResult('err', 'Lỗi: ' + esc(e)); }
  finally { clearInterval(tm); setBtnLoading(btn, false); }
}

async function runSelfTest(){
  const log = document.getElementById('buildLog'), btn = document.getElementById('btnSelfTest');
  document.getElementById('buildLogBox').open = true;
  log.textContent = 'Đang chạy Self-test (0 lộ GT)...';
  setBtnLoading(btn, true, 'Đang kiểm tra…');
  try {
    const res = await fetch('/api/selftest', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
    const d = await res.json();
    log.textContent = `[exit=${d.returncode}]\n${d.stdout || ''}${d.stderr || ''}`;
    setBuildResult(d.returncode === 0 ? 'ok' : 'err', d.returncode === 0 ? 'Self-test đạt: bản học viên không lộ đáp án.' : `Self-test không đạt (mã thoát ${esc(d.returncode)}). Xem log bên dưới.`);
  } catch(e){ log.textContent = 'Lỗi: ' + e; setBuildResult('err', 'Lỗi: ' + esc(e)); }
  finally { setBtnLoading(btn, false); }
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

/* Chọn 1 trong 2 cách đăng nhập: chỉ gửi trường của cách đã chọn để không lẫn token với mật khẩu. */
function setCvatAuth(mode){
  mode = mode === 'pass' ? 'pass' : 'token';
  const pane = document.getElementById('t-cvat');
  if(pane) pane.dataset.auth = mode;
  document.getElementById('authToken')?.classList.toggle('active', mode === 'token');
  document.getElementById('authPass')?.classList.toggle('active', mode === 'pass');
  try { localStorage.setItem('m43_cvat_auth', mode); } catch(_) {}
}
function cvatAuthMode(){ return document.getElementById('t-cvat')?.dataset.auth === 'pass' ? 'pass' : 'token'; }
function cvatCreds(){
  const tok = cvatAuthMode() === 'token';
  return {
    pack_id: ACTIVE_PACK_ID,
    base_url: document.getElementById('cvatUrl').value.trim(),
    username: tok ? '' : document.getElementById('cvatUser').value.trim(),
    password: tok ? '' : document.getElementById('cvatPass').value,
    api_token: tok ? document.getElementById('cvatToken').value.trim() : '',
    org: document.getElementById('cvatOrg').value.trim()
  };
}

function renderCvatTasks(tasks){
  const btnBatch = document.getElementById('btnCvatBatch');
  if(!tasks || !tasks.length){
    document.getElementById('cvatTaskTable').innerHTML = emptyHtml('list', 'Chưa có task nào trên CVAT', '', '', true);
    btnBatch.style.display = 'none';
    return;
  }
  btnBatch.style.display = 'inline-flex';
  document.getElementById('cvatTaskTable').innerHTML = `<table>
    <thead><tr><th class="check-col"><input type="checkbox" aria-label="Chọn tất cả task" onchange="document.querySelectorAll('.cvat-t-chk').forEach(c=>c.checked=this.checked)" /></th><th>ID</th><th>Tên task</th><th class="num">Frame</th><th></th></tr></thead>
    <tbody>${tasks.map(t => {
      const isAns = String(t.name).startsWith('M43-ANSWER-');   // task đáp án của giảng viên: không chấm
      const nm = String(t.name).replace(/['"\\<>]/g,'');
      return `<tr>
      <td class="check-col">${isAns ? '' : `<input type="checkbox" class="cvat-t-chk" value="${t.id}" aria-label="Chọn task ${t.id}" />`}</td>
      <td class="nowrap"><strong>#${t.id}</strong></td>
      <td>${esc(t.name)} ${isAns ? '<span class="pill">Đáp án</span>' : (t.assignee ? `<span class="pill">${esc(t.assignee)}</span>` : '')}</td>
      <td class="num">${t.size}</td>
      <td class="num">
        <a class="btn sm ghost" href="${esc(t.url)}" target="_blank" rel="noopener">${ico('external','ico-sm')}Mở</a>
        ${isAns ? `<button class="btn sm danger-ghost" onclick="cvatDeleteAnswer(${t.id}, '${nm}')">Xóa</button>` : `<button class="btn sm primary" onclick="cvatGradeTask(${t.id}, '${nm}')">Chấm</button>`}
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
  document.getElementById('cvatConnMsg').innerHTML = '<span class="dot"></span> Đã ngắt kết nối. Mật khẩu / token đã được xóa khỏi tab này.';
  toast('Đã ngắt kết nối CVAT', 'info'); renderWorkspace();
  document.getElementById('cvatLog').textContent = 'Đã ngắt kết nối CVAT.';
}
async function cvatConnect(){
  const log = document.getElementById('cvatLog'), msg = document.getElementById('cvatConnMsg'), btn = document.getElementById('btnCvatConn');
  const creds = cvatCreds();
  saveCvatForm();
  setCvatOnline(false);   // đang đổi / nối lại tài khoản: bỏ dữ liệu lớp cũ khỏi màn hình
  setBtnLoading(btn, true, 'Đang kết nối...');
  let sec = 0;
  msg.innerHTML = `<span class="spinner"></span> Đang kết nối tới ${esc(creds.base_url)} (0 giây)…`;
  log.textContent = `Đang đăng nhập & tải danh sách Task từ ${creds.base_url}...`;
  const tm = setInterval(() => { sec++; msg.innerHTML = `<span class="spinner"></span> Đang kết nối tới ${esc(creds.base_url)} (${sec} giây)…`; }, 1000);
  try {
    const res = await fetch('/api/cvat/connect', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(creds) });
    const d = await res.json();
    if(d.ok){
      msg.innerHTML = noticeHtml('ok', `Đã kết nối <strong>${esc(d.base_url)}</strong>${d.org ? ' · tổ chức ' + esc(d.org) : ''} · ${d.tasks.length} task, ${(d.members||[]).length} thành viên`);
      log.textContent = `✓ Kết nối CVAT thành công (${sec}s)! Đã tải ${d.tasks.length} Task.` + (d.recovered ? `
↺ Đã khôi phục ${d.recovered} bài đã giao từ CVAT.` : '') + (d.warning ? `\n! ${d.warning}` : '');
      renderCvatTasks(d.tasks);
      CVAT_MEMBERS = d.members || [];
      CVAT_ASSIGN = d.assignments || [];
      CVAT_USER = d.username || '';
      if(CVAT_USER && !d.org) CVAT_PICKED.add(CVAT_USER);   // tài khoản cá nhân: chọn sẵn chính mình
      CVAT_ONLINE = true; CVAT_ONLINE_URL = d.base_url;
      if(d.last_run){ LAST_RUN = d.last_run; document.getElementById('cvatGradeOut').innerHTML = renderRunHtml(d.last_run); }
      renderMembers(); renderAssignments(); renderWorkspace();
      Object.keys(LABEL_EXIST).forEach(k => delete LABEL_EXIST[k]); renderLabelMembers(); loadLabelTasks();
      toast(`Đã kết nối CVAT${d.username ? ' · ' + d.username : ''}`, 'ok');
    } else {
      setCvatOnline(false);
      msg.innerHTML = noticeHtml('err', esc(d.error));
      log.textContent = '✗ ' + d.error;
    }
  } catch(e){ setCvatOnline(false); msg.innerHTML = noticeHtml('err', esc(e)); log.textContent = '✗ ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); updateConnChip(); }
}

async function cvatAssignStudent(){
  const log = document.getElementById('cvatLog'), btn = document.getElementById('btnAssignStu');
  const stuName = document.getElementById('cvatStudentName').value.trim();
  if(!stuName){
    log.textContent = '! Hãy nhập Tên học viên / Mã lớp trước khi tạo Task giao bài (vd: NguyenVanA).';
    document.getElementById('cvatStudentName').focus();
    return;
  }
  setBtnLoading(btn, true, 'Đang tạo Task...');
  let sec = 0;
  const tm = setInterval(() => { sec++; log.textContent = `Đang tạo Task Student & upload ZIP (${sec}s)...`; }, 1000);
  try {
    const payload = Object.assign(cvatCreds(), { scene_id: document.getElementById('cvatScene').value, student_name: stuName });
    const res = await fetch('/api/cvat/assign_student', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    log.textContent = d.ok ? `✓ ĐÃ GIAO BÀI (${sec}s)!\n• Task #${d.task_id}: ${d.task_name}\n• Link: ${d.url}` : ('✗ ' + d.error);
    if(d.tasks) renderCvatTasks(d.tasks);
  } catch(e){ log.textContent = '✗ ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); }
}

async function cvatCreateTeacher(){
  const log = document.getElementById('cvatLog'), btn = document.getElementById('btnCreateTea');
  setBtnLoading(btn, true, 'Đang tạo Đáp Án...');
  let sec = 0;
  const tm = setInterval(() => { sec++; log.textContent = `Đang tạo Task Đáp Án & nạp GT 3D (${sec}s)...`; }, 1000);
  try {
    const payload = Object.assign(cvatCreds(), { scene_id: document.getElementById('cvatScene').value });
    const res = await fetch('/api/cvat/create_teacher', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    log.textContent = d.ok ? (d.existed ? `i Task đáp án này đã có sẵn, không tạo thêm.
• Task #${d.task_id}: ${d.task_name}
• Link: ${d.url}` : `✓ ĐÃ TẠO TASK ĐÁP ÁN (${sec}s)!
• Task #${d.task_id}: ${d.task_name}
• Link: ${d.url}`) : ('✗ ' + d.error);
    if(d.tasks) renderCvatTasks(d.tasks);
  } catch(e){ log.textContent = '✗ ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); }
}

async function cvatCreateQaPair(){
  const log = document.getElementById('cvatLog'), btn = document.getElementById('btnCreatePair');
  setBtnLoading(btn, true, 'Đang tạo cặp A+B...');
  let sec = 0;
  const tm = setInterval(() => { sec++; log.textContent = `Đang nhân bản 2 Task độc lập cho Người A & B (${sec}s)...`; }, 1000);
  try {
    const payload = Object.assign(cvatCreds(), {
      scene_id: document.getElementById('cvatScene').value,
      annotator_a: document.getElementById('qaNameA').value.trim() || 'NguoiA',
      annotator_b: document.getElementById('qaNameB').value.trim() || 'NguoiB'
    });
    const res = await fetch('/api/cvat/create_qa_pair', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    if(d.ok){
      log.textContent = `✓ ĐÃ TẠO CẶP TASK QA CHÉO (${sec}s)!\n` + d.created.map(c => `• ${c.who}: Task #${c.task_id} -> ${c.url}`).join('\n');
      if(d.tasks) renderCvatTasks(d.tasks);
    } else { log.textContent = '✗ ' + d.error; }
  } catch(e){ log.textContent = '✗ ' + e; }
  finally { clearInterval(tm); setBtnLoading(btn, false); }
}

async function cvatGradeTask(taskId, taskName){
  const log = document.getElementById('cvatLog'), out = document.getElementById('cvatGradeOut');
  let sec = 0;
  out.innerHTML = noticeHtml('info', `<span class="spinner"></span> Đang xuất bài từ CVAT task #${taskId} và chấm tự động…`);
  const tm = setInterval(() => { sec++; log.textContent = `Đang kéo & chấm Task #${taskId} (${sec}s)...`; }, 1000);
  try {
    const payload = Object.assign(cvatCreds(), { task_id: taskId, scene_id: document.getElementById('cvatScene').value });
    const res = await fetch('/api/cvat/grade_task', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    if(d.ok){
      const sc = d.report_json?.score_100;
      log.textContent = `✓ ĐÃ CHẤM XONG TASK #${taskId} (${sec}s) — ĐIỂM: ${sc !== undefined ? sc.toFixed(1) + '/100' : 'OK'}`;
      out.innerHTML = renderGradeCardHtml(d, `KẾT QUẢ CHẤM TASK #${taskId} — ${taskName || ''}`, taskName || `Task #${taskId}`);
    } else {
      log.textContent = '✗ ' + (d.error || d.stderr);
      out.innerHTML = noticeHtml('err', esc(d.error || d.stderr));
    }
  } catch(e){ log.textContent = '✗ ' + e; }
  finally { clearInterval(tm); }
}

async function cvatBatchGrade(){
  const tids = Array.from(document.querySelectorAll('.cvat-t-chk:checked')).map(c => +c.value);
  const out = document.getElementById('cvatGradeOut');
  if(!tids.length){ out.innerHTML = noticeHtml('warn', 'Hãy tích chọn ít nhất 1 task trong bảng để chấm hàng loạt.'); return; }
  const btn = document.getElementById('btnCvatBatch');
  setBtnLoading(btn, true, `Đang chấm ${tids.length} Task...`);
  out.innerHTML = noticeHtml('info', `<span class="spinner"></span> Đang kéo và chấm ${tids.length} task từ CVAT, quét chống chép bài…`);
  try {
    const payload = Object.assign(cvatCreds(), { task_ids: tids, scene_id: document.getElementById('cvatScene').value });
    const res = await fetch('/api/cvat/batch_grade', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await res.json();
    out.innerHTML = d.ok ? renderBatchHtml(d) : noticeHtml('err', esc(d.error));
  } catch(e){ out.innerHTML = noticeHtml('err', esc(e)); }
  finally { setBtnLoading(btn, false); }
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
let CVAT_MEMBERS = [], CVAT_ASSIGN = [];
/* Tài khoản học viên thêm tay: nhớ trong trình duyệt để lần sau chỉ việc tích và giao */
let CVAT_EXTRA = (() => { try { return JSON.parse(localStorage.getItem('m43_cvat_extra') || '[]'); } catch(_){ return []; } })();
const saveExtra = () => { try { localStorage.setItem('m43_cvat_extra', JSON.stringify(CVAT_EXTRA)); } catch(_){} };
const CVAT_PICKED = new Set();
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
  let authMode = null;
  try { authMode = localStorage.getItem('m43_cvat_auth'); } catch(_) {}
  if(!authMode) authMode = document.getElementById('cvatToken').value ? 'token' : (document.getElementById('cvatUser').value ? 'pass' : 'token');
  setCvatAuth(authMode);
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
  const listed = CVAT_MEMBERS.filter(m => showAll || m.role === 'worker');
  /* Tài khoản đang đăng nhập luôn có ở đầu danh sách: tài khoản cá nhân thì giao cho chính mình để demo */
  const me = CVAT_USER && !listed.some(m => m.username.toLowerCase() === CVAT_USER.toLowerCase())
    ? [{user_id: (CVAT_MEMBERS.find(m => m.username.toLowerCase() === CVAT_USER.toLowerCase()) || {}).user_id ?? null, username: CVAT_USER, name: '', role: 'bạn', self: true}] : [];
  known.add((CVAT_USER || '').toLowerCase());
  const rows = [...me, ...listed, ...CVAT_EXTRA.filter(u => !known.has(u.toLowerCase())).map(u => ({user_id: null, username: u, name: '', role: 'nhập tay'}))];
  if(!rows.length){ box.innerHTML = CVAT_MEMBERS.length ? '<span class="muted">Tổ chức chưa có học viên (role worker). Mời học viên vào tổ chức trên CVAT, hoặc thêm username bên dưới.</span>' : '<span class="muted">Kết nối CVAT và nhập tổ chức để tải danh sách học viên, hoặc thêm username bên dưới.</span>'; return; }
  box.innerHTML = rows.map(m => {
    const done = m.user_id && have.has(m.user_id);
    return `<label>
      <input type="checkbox" class="cvat-m-chk" data-user="${esc(m.username)}" data-uid="${m.user_id ?? ''}" ${done ? 'disabled' : (CVAT_PICKED.has(m.username) ? 'checked' : '')} onchange="pickMember(this)" />
      <span style="min-width:0;flex:1;"><strong>${esc(m.username)}</strong> <span class="muted">${esc(m.name)}</span></span>
      ${done ? '<span class="pill ok">Đã giao</span>' : (m.self ? '<span class="pill info">Bạn</span>' : `<span class="pill">${m.user_id ? esc(m.role) : 'tự thêm'}</span>`)}
      ${m.user_id || m.self ? '' : `<button type="button" class="x-btn" title="Bỏ tài khoản này khỏi danh sách" onclick="event.preventDefault();removeManualStudent(${esc(JSON.stringify(m.username))})">×</button>`}</label>`;
  }).join('');
  updateAssignBtn();
}
function addManualStudent(){
  const inp = document.getElementById('cvatExtraUser');
  const names = inp.value.split(/[\s,;]+/).map(s => s.replace(/^@/, '').trim()).filter(Boolean);
  if(!names.length){ inp.focus(); return; }
  names.forEach(u => {
    const hit = CVAT_MEMBERS.find(m => m.username.toLowerCase() === u.toLowerCase());
    const name = hit ? hit.username : u;
    if(!hit && !CVAT_EXTRA.some(x => x.toLowerCase() === u.toLowerCase())) CVAT_EXTRA.push(u);
    CVAT_PICKED.add(name);
  });
  saveExtra();
  inp.value = '';
  renderMembers();
  toast(`Đã thêm và chọn ${names.length} tài khoản. Bấm "Giao bài" là xong.`, 'ok');
}
function removeManualStudent(u){
  CVAT_EXTRA = CVAT_EXTRA.filter(x => x !== u); CVAT_PICKED.delete(u); saveExtra(); renderMembers();
}
function pickMember(c){ c.checked ? CVAT_PICKED.add(c.dataset.user) : CVAT_PICKED.delete(c.dataset.user); updateAssignBtn(); }
function toggleAllMembers(){
  const boxes = [...document.querySelectorAll('.cvat-m-chk:not(:disabled)')];
  const on = boxes.some(c => !c.checked);
  boxes.forEach(c => { c.checked = on; on ? CVAT_PICKED.add(c.dataset.user) : CVAT_PICKED.delete(c.dataset.user); });
  updateAssignBtn();
}
function updateAssignBtn(){
  const t = document.getElementById('assignBtnText'); if(!t) return;
  const n = document.querySelectorAll('.cvat-m-chk:checked').length;
  t.textContent = n ? `Giao bài cho ${n} học viên` : 'Giao bài cho học viên đã chọn';
}

function asgStatus(a){
  if(a.missing) return '<span class="pill err">Task đã bị xóa</span>';
  if(a.state === 'revoked') return '<span class="pill">Đã thu hồi</span>';
  if(a.state === 'closed') return '<span class="pill ok">Đã chốt</span>';
  const m = {'new': 'Chưa làm', 'in progress': 'Đang làm', 'completed': 'Học viên báo xong', 'rejected': 'Bị trả lại'};
  const txt = m[a.job_state] || 'Đã giao';
  const col = a.job_state === 'completed' ? 'ok' : (a.job_state === 'in progress' ? 'info' : (a.job_state === 'rejected' ? 'warn' : ''));
  return `<span class="pill ${col}">${txt}</span>${a.refresh_error ? ` <span style="color:var(--warn);display:inline-flex;vertical-align:middle;" title="${esc(a.refresh_error)}">${ico('alert','ico-sm')}</span>` : ''}`;
}
function renderAssignments(){
  renderGradeTable(); updateConnChip();
  const box = document.getElementById('cvatAssignTable');
  if(!box) return;
  const list = CVAT_ASSIGN;
  /* Mục 2 là nơi quản lý (cần CVAT): chưa kết nối thì không hiện bản lưu cũ để khỏi nhầm trạng thái. Điểm đã lưu xem ở Mục 3. */
  if(!CVAT_ONLINE){ box.innerHTML = `<div class="asg-guide">
      <div class="empty-ico">${ico('plug')}</div>
      <div class="empty-title">Chưa kết nối CVAT</div>
      <p class="empty-desc">Bài đã giao của lớp bạn sẽ hiện ở đây, kèm trạng thái làm bài và điểm.</p>
      <ol>
        <li><b>Lấy API token</b> trên app.cvat.ai: Settings → Security → Create token.</li>
        <li><b>Dán token</b> vào khung bên trái, điền tên tổ chức (nếu có) rồi bấm <b>Kết nối</b>.</li>
        <li><b>Chọn cảnh và học viên</b>, bấm Giao bài. Học viên vẽ trên CVAT, bạn chốt bài và chấm ở đây.</li>
      </ol>
      <button class="btn sm primary" onclick="document.getElementById(cvatAuthMode()==='token'?'cvatToken':'cvatUser').focus()">Bắt đầu kết nối</button>
    </div>`; return; }
  if(!list.length){ box.innerHTML = emptyHtml('list', 'Chưa giao bài nào', 'Chọn cảnh và học viên ở khung Giao bài cho lớp, rồi bấm Giao bài.', '', true); return; }
  const keep = new Set(selectedAssignIds());   // giữ nguyên các ô đã tích khi bảng tự cập nhật
  box.innerHTML = `<table>
    <thead><tr><th class="check-col"><input type="checkbox" aria-label="Chọn tất cả bài" onchange="document.querySelectorAll('.cvat-a-chk').forEach(c=>c.checked=this.checked)" /></th>
    <th>Học viên</th><th>Task · scene</th><th>Trạng thái</th><th class="num">Điểm</th></tr></thead>
    <tbody>${list.map(a => {
      const g = a.last_grade;
      const grade = g ? `<span class="score ${scoreTone(g.score)}" title="Xem chi tiết ở mục Chấm bài & Xếp hạng">${Number(g.score).toFixed(1)}</span>` : '<span class="muted">—</span>';
      return `<tr><td class="check-col"><input type="checkbox" class="cvat-a-chk" value="${esc(a.id)}" aria-label="Chọn bài ${esc(a.username)}" ${keep.has(a.id) ? 'checked' : ''} /></td>
        <td><strong class="asg-user" title="${esc(a.username)}">${esc(a.username)}</strong></td>
        <td class="nowrap" title="Bộ đề: ${esc(a.pack_id)}"><a href="${esc(a.url)}" target="_blank" rel="noopener">#${a.task_id}</a><div class="cell-sub">${esc(a.scene_id)}</div></td>
        <td>${asgStatus(a)}</td><td class="num">${grade}</td></tr>`;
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
    clearVisualDiff();
    CVAT_ASSIGN = []; LAST_RUN = null; GRADE_PRESEL = new Set();
    const out = document.getElementById('cvatGradeOut'); if(out) out.innerHTML = '';
    const tt = document.getElementById('cvatTaskTable'); if(tt) tt.innerHTML = 'Kết nối CVAT để tải danh sách Task.';
    const bb = document.getElementById('btnCvatBatch'); if(bb) bb.style.display = 'none';
    gradeNote('');
  }
  renderAssignments();
  renderLabelMembers();
}
/* Chip "đã kết nối / chưa kết nối" + làm mờ các nút bắt buộc phải có CVAT (Diff, Báo cáo vẫn dùng được offline) */
function updateConnChip(){
  document.querySelectorAll('.conn-chip').forEach(el => {
    if(CVAT_ONLINE){ el.innerHTML = `<span class="dot ok"></span>CVAT · ${esc(CVAT_USER || 'đã kết nối')}`; el.title = 'Đã kết nối ' + CVAT_ONLINE_URL; }
    else {
      el.innerHTML = '<span class="dot"></span>CVAT chưa kết nối';
      el.title = 'Kết nối ở mục Giao bài & CVAT để xem bài đã giao và điểm của lớp bạn.';
    }
  });
  const sub = document.getElementById('sideCvatSub');
  if(sub) sub.textContent = CVAT_ONLINE ? cvatHost(CVAT_ONLINE_URL) : 'Bấm để kết nối';
  const av = document.getElementById('topAvatar');
  if(av){
    if(CVAT_ONLINE && CVAT_USER){ av.textContent = CVAT_USER.trim().charAt(0).toUpperCase(); av.title = 'CVAT: ' + CVAT_USER; }
    else { av.innerHTML = '<svg class="ico" viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>'; av.title = 'Chưa kết nối CVAT'; }
  }
  const cb = document.getElementById('btnCvatConn');
  if(cb && !cb.querySelector('.spinner')){   // không đụng vào nút lúc đang quay "Đang kết nối..."
    cb.textContent = CVAT_ONLINE ? 'Ngắt kết nối' : 'Kết nối';
    cb.className = (CVAT_ONLINE ? 'btn' : 'btn primary') + ' block';
  }
  const pane = document.getElementById('t-cvat');
  if(pane) pane.classList.toggle('cvat-on', !!CVAT_ONLINE);
  const hasAsg = CVAT_ONLINE && (CVAT_ASSIGN || []).length > 0;
  document.querySelectorAll('#cvatSteps li').forEach(li => {
    const n = +li.dataset.step;
    const st = !CVAT_ONLINE ? (n === 1 ? 'now' : '') : (n === 1 ? 'done' : (n === 2 ? (hasAsg ? 'done' : 'now') : (hasAsg ? 'now' : '')));
    li.className = st;
  });
  NEEDS_CVAT.forEach(id => {
    const b = document.getElementById(id);
    if(!b || b.querySelector('.spinner')) return;   // đang quay spinner: để setBtnLoading lo
    b.disabled = !CVAT_ONLINE;
    // nút bị khoá thì nói lý do khi rê chuột (giữ lời gợi ý gốc để trả lại khi đã kết nối)
    if(b.dataset.tip === undefined) b.dataset.tip = b.title || '';
    b.title = CVAT_ONLINE ? b.dataset.tip : 'Cần kết nối CVAT trước (mục Giao bài & CVAT)';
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
  if(!CVAT_ONLINE){ box.innerHTML = emptyHtml('plug', 'Chưa kết nối CVAT', 'Mỗi giảng viên chỉ thấy lớp của tài khoản mình. Kết nối CVAT để xem bài đã giao và điểm.', `<button class="btn sm" onclick="openTab('t-cvat')">Kết nối CVAT</button>`, true); return; }
  const scene = document.getElementById('gradeScene').value;
  const list = CVAT_ASSIGN.filter(a => a.scene_id === scene);
  if(!list.length){
    box.innerHTML = emptyHtml('list', CVAT_ASSIGN.length ? `Chưa có bài nào của cảnh ${esc(scene)}` : 'Chưa giao bài nào', 'Giao bài ở mục Giao bài & CVAT, hoặc đổi scene.', `<button class="btn sm" onclick="openTab('t-cvat')">Sang Giao bài</button>`, true);
    return;
  }
  const keep = new Set(selectedGradeIds()); GRADE_PRESEL.forEach(i => keep.add(i)); GRADE_PRESEL = new Set();
  box.innerHTML = `<table>
    <thead><tr><th class="check-col"><input type="checkbox" aria-label="Chọn tất cả" onchange="document.querySelectorAll('.cvat-g-chk').forEach(c=>c.checked=this.checked)" /></th>
    <th>Học viên</th><th>Task</th><th>Trạng thái</th><th class="num">Điểm</th><th class="num">F1</th><th class="num">3D IoU</th><th class="num" title="Số hộp sót (FN) / thừa (FP)">Sót / Thừa</th><th></th></tr></thead>
    <tbody>${list.map(a => {
      const g = a.last_grade, m = g ? gradeMetrics(a) : null;
      const cells = g
        ? `<td class="num"><span class="score ${scoreTone(g.score)}">${Number(g.score).toFixed(1)}</span></td><td class="num">${pct(g.f1)}</td><td class="num">${m.iou ?? '—'}</td><td class="num">${m.fn ?? '—'} / ${m.fp ?? '—'}</td>
           <td class="num"><button class="btn sm soft" onclick="openVisualDiff('${esc(g.diff_id)}')">${ico('eye','ico-sm')}Soi lỗi</button> ${driveButton(g.diff_id)} <a class="btn sm ghost" href="${esc(reportHref(g.md_url))}" target="_blank" rel="noopener">${ico('file','ico-sm')}Báo cáo</a></td>`
        : '<td colspan="5"><span class="muted">Chưa chấm</span></td>';
      return `<tr><td class="check-col"><input type="checkbox" class="cvat-g-chk" value="${esc(a.id)}" aria-label="Chọn bài ${esc(a.username)}" ${keep.has(a.id) ? 'checked' : ''} /></td>
        <td><strong class="asg-user" title="${esc(a.username)}">${esc(a.username)}</strong></td>
        <td class="nowrap"><a href="${esc(a.url)}" target="_blank" rel="noopener">#${a.task_id}</a></td>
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
  if(!students.length){ log.textContent = '! Hãy tích chọn ít nhất 1 học viên trong danh sách.'; return; }
  setBtnLoading(btn, true, `Đang giao ${students.length} bài...`);
  let sec = 0;
  const tm = setInterval(() => { sec++; log.textContent = `Đang tạo task, nạp ZIP và gán ${students.length} học viên (${sec}s)... Mỗi bài có thể mất vài chục giây.`; }, 1000);
  try {
    const d = await cvatPost('/api/cvat/assign_batch', {scene_id: document.getElementById('cvatScene').value, students});
    if(d.ok){
      log.textContent = `${d.created ? '✓' : '!'} Đã giao ${d.created}/${students.length} bài (${sec}s)\n` + d.results.map(r =>
        r.ok ? `• ${r.username}: task #${r.task_id} ✓${r.note ? ' (' + r.note + ')' : ''}` : `• ${r.username}: ${r.skipped ? 'bỏ qua' : '✗'} ${r.error}${r.task_id && !r.skipped ? ' (task #' + r.task_id + ' đã tạo nhưng chưa hoàn tất — kiểm tra trên CVAT)' : ''}`).join('\n');
      CVAT_ASSIGN = d.assignments || [];
      d.results.forEach(r => { if(r.ok) CVAT_PICKED.delete(r.username); });
      renderAssignments(); renderMembers();
      toast(`Đã giao ${d.created}/${students.length} bài`, d.created === students.length ? 'ok' : 'err');
    } else { log.textContent = '✗ ' + d.error; }
  } catch(e){ log.textContent = '✗ ' + e; }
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
      if(!silent) log.textContent = `✓ Đã cập nhật trạng thái ${CVAT_ASSIGN.length} bài từ CVAT.`;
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
  out.innerHTML = noticeHtml('info', `<span class="spinner"></span> Đang kéo ${target} bài từ CVAT, chấm điểm và dựng Visual Diff…`);
  try {
    const d = await cvatPost('/api/cvat/grade_assignments', {scene_id: scene, assignment_ids: ids});
    if(d.ok){
      LAST_RUN = d.run;
      CVAT_ASSIGN = d.assignments || CVAT_ASSIGN; renderAssignments();
      out.innerHTML = renderRunHtml(d.run);
      log.textContent = `✓ Đã chấm ${d.run.graded}/${d.run.count} bài. Điểm trung bình: ${d.run.avg_score ?? '—'}`;
      gradeNote(`Đã chấm ${d.run.graded}/${d.run.count} bài, điểm trung bình ${d.run.avg_score ?? '—'}. Kết quả ở bảng bên trên.`, d.run.graded ? 'ok' : 'err');
      renderWorkspace();
    } else { out.innerHTML = noticeHtml('err', 'Lỗi: ' + esc(d.error)); gradeNote('Lỗi: ' + d.error, 'err'); }
  } catch(e){ out.innerHTML = noticeHtml('err', 'Lỗi: ' + esc(e)); gradeNote('Lỗi: ' + e, 'err'); }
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
      log.textContent = d.results.map(r => `• ${r.username}: ${r.ok ? '✓' : '✗ ' + r.error}`).join('\n');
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
  // Lịch sử cũ lưu diff_id trên từng bài, còn bảng xếp hạng có thứ tự riêng.
  const ranked = new Set((run.batch?.rows || []).map(r => r.diff_id));
  const replay = rows.filter(r => r.ok && r.diff_id && !ranked.has(r.diff_id))
    .map(r => driveButton(r.diff_id, 'Mô phỏng 3D · ' + r.student)).join('');
  const errs = rows.filter(r => !r.ok);
  const errHtml = errs.length ? noticeHtml('err', errs.map(r => `<div><strong>${esc(r.student)}</strong>: ${esc(r.error)}</div>`).join('')) : '';
  const detail = (run.batch && !run.batch.error && run.batch.rows) ? `<details class="disclose" open style="margin-top:4px;"><summary>Xếp hạng, chống chép bài &amp; xuất CSV</summary><div style="margin-top:10px;">${renderBatchHtml(run.batch)}</div></details>` : '';
  return `<div class="row" style="margin-bottom:8px;"><span class="section-title" style="margin:0;">Lần chấm gần nhất</span><span class="hint">${esc(fmtWhen(run.at))} · ${esc(run.scene_id)} · ${run.graded}/${run.count} bài · điểm TB ${run.avg_score ?? '—'}</span></div>${errHtml}${replay ? '<div class="drive-history teacher-only">' + replay + '</div>' : ''}${detail}`;
}

/* --- Khôi phục trạng thái sau F5 --- */
async function restoreStudioState(){
  const hasSecret = restoreCvatForm();
  renderAssignments(); renderMembers();   // chưa kết nối: chỉ hiện lời nhắc kết nối
  if(hasSecret) cvatConnect();   // nối lại CVAT ngầm bằng thông tin còn trong tab
}
function restoreUiState(){
  if(openLinkedDrive()) return;
  try {
    const t = localStorage.getItem('m43_tab');
    const btn = t && document.querySelector(`.nav-btn[data-tab="${t}"]`);
    if(btn && btn.offsetParent !== null) openTab(t); else openTab('t-home');
  } catch(_) {}
}

/* --- SECTION 0: GUIDED LEARNING HELPERS --- */
function updateLearnChecklist(){
  const chks = Array.from(document.querySelectorAll('.learn-chk'));
  const done = chks.filter(c => c.checked).length;
  const msg = document.getElementById('learnCheckMsg');
  if(done === chks.length){
    msg.innerHTML = '<span style="color:var(--ok);font-weight:600;">Đã rà soát đủ 4/4 mục, sẵn sàng nộp bài.</span>';
    document.getElementById('learnProgBar').style.width = '70%';
    document.getElementById('learnProgBadge').textContent = 'Sẵn sàng nộp · 70%';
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
    tips.push(`<strong>Xoay ngược đầu xe 180° (${r.yaw_err_deg.flipped_180} hộp):</strong> kiểm tra lại mũi tên đầu xe trên khung Top (mặt xanh hướng về phía trước).`);
  } else if(rubMap.yaw && rubMap.yaw.ratio !== null && rubMap.yaw.ratio < 0.90){
    tips.push(`<strong>Lệch hướng Yaw (${pct(rubMap.yaw.ratio)} đạt):</strong> góc xoay trung bình lệch ${r.yaw_err_deg?.mean ?? '—'}° (yêu cầu ≤ 15°). Chỉnh sát cạnh xe hơn ở khung Top.`);
  }
  if(rubMap.position_size && rubMap.position_size.ratio !== null && rubMap.position_size.ratio < 0.88){
    tips.push(`<strong>Vị trí &amp; kích thước 3D IoU (${pct(rubMap.position_size.ratio)} đạt):</strong> một số hộp lệch tâm hoặc thiếu chiều dài/rộng. Soi trên Visual Diff để chỉnh ôm sát viền xe.`);
  }
  if(rubMap.class && rubMap.class.ratio !== null && rubMap.class.ratio < 0.95){
    tips.push(`<strong>Nhầm nhãn class (${pct(rubMap.class.ratio)} đạt):</strong> nhìn kỹ ảnh camera 2D trước khi chốt nhãn <code>car / truck / bus</code>.`);
  }
  if(rubMap.bottom && rubMap.bottom.ratio !== null && rubMap.bottom.ratio < 0.95){
    tips.push(`<strong>Đáy hộp chưa chạm mặt đường (${pct(rubMap.bottom.ratio)} đạt):</strong> kiểm tra khung Side &amp; Front, kéo đáy hộp sát mặt đường (≤ 20 cm).`);
  }
  let worstCls = null, worstFn = 0;
  const hasFn = Object.values(r.per_class || {}).some(pc => pc.fn != null);
  for(const [c, pc] of Object.entries(r.per_class || {})){
    const fn = hasFn ? Number(pc.fn || 0) : Math.max(0, (pc.gt || 0) - (pc.tp || 0));
    if(fn > worstFn){ worstFn = fn; worstCls = c; }
  }
  if(worstCls && worstFn >= 3){
    tips.push(hasFn
      ? `<strong>Bỏ sót ${worstFn} hộp <code>${esc(worstCls)}</code>.</strong> Kiểm tra các góc camera và LiDAR để tìm vật thể bị bỏ qua.`
      : `<strong>${worstFn} hộp <code>${esc(worstCls)}</code> chưa đạt TP.</strong> Kiểm tra hộp còn thiếu, sai nhãn và độ khớp 3D.`);
  }
  if(r.tracking?.id_switches > 0){
    tips.push(`<strong>Nhảy Track ID (${r.tracking.id_switches} lần IDSW):</strong> dùng chế độ Track và bấm phím <code>O</code> (Outside) khi vật thể bị khuất thay vì tạo hộp mới.`);
  }
  const good = !tips.length;
  if(good){
    tips.push(`<strong>Bài làm tốt (${sc.toFixed(1)}/100):</strong> đạt toàn bộ tiêu chí 3D IoU, hướng Yaw, chạm đáy và phân loại.`);
  }

  // Lộ trình học viên (Full Mode): cập nhật tiến độ khi đạt ≥ 85
  if(sc >= 85){
    const bar = document.getElementById('learnProgBar');
    const bdg = document.getElementById('learnProgBadge');
    const txt = document.getElementById('learnProgText');
    if(bar) bar.style.width = '100%';
    if(bdg){ bdg.className = 'pill ok'; bdg.textContent = 'Hoàn thành · đã mở phiếu đánh giá'; }
    if(txt) txt.innerHTML = `Bạn đạt <strong style="color:var(--ok);">${sc.toFixed(1)}/100</strong>, đủ chuẩn phiếu đánh giá 3D Annotator.`;
  }

  const firstWorst = (r.worst_pairs && r.worst_pairs.length) ? r.worst_pairs[0].frame : null;
  const jumpBtn = (diffId && firstWorst)
    ? `<button class="btn sm" style="margin-top:10px;" onclick="openVisualDiff('${esc(diffId)}', '${esc(firstWorst)}')">${ico('eye','ico-sm')}Mở frame lỗi nặng nhất (${esc(firstWorst)}) trên 6 camera</button>`
    : '';
  return `<div><h4>Nhận xét theo rubric</h4><div class="tips"><ul>${tips.map(t => `<li class="${good ? 'good' : ''}">${ico(good ? 'check' : 'alert', 'ico-sm')}<div>${t}</div></li>`).join('')}</ul>${jumpBtn}</div></div>`;
}

/* --- SECTION 3: SCORECARD, PHIẾU ĐÁNH GIÁ (Full Mode) & CHẤM CẢ LỚP --- */
function printCertificate(studentName, score, f1, iou, yaw, certStatus){
  const w = window.open('', '_blank', 'width=860,height=640');
  const today = new Date().toLocaleDateString('vi-VN');
  const pass = score >= 85;
  w.document.write(`<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Phiếu đánh giá BoxCoach3D — ${esc(studentName)}</title>
  <style>
    body{font-family:'Segoe UI',system-ui,sans-serif;background:#f4f6f9;color:#0f172a;padding:36px;}
    .cert{max-width:740px;margin:0 auto;background:#fff;border:1px solid #cbd5e1;border-top:4px solid ${pass?'#0f766e':'#2563eb'};border-radius:10px;padding:34px 40px;}
    .top{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e2e8f0;padding-bottom:14px;margin-bottom:20px;gap:16px;}
    h1{margin:0;font-size:20px;} .sub{font-size:13px;color:#64748b;}
    .badge{padding:4px 12px;border-radius:999px;font-weight:600;font-size:12.5px;background:${pass?'#f0fdfa':'#fffbeb'};color:${pass?'#0f766e':'#b45309'};border:1px solid ${pass?'#99f6e4':'#fcd34d'};white-space:nowrap;}
    .score{font-size:48px;font-weight:700;color:#0f172a;margin:12px 0;font-variant-numeric:tabular-nums;}
    .grid{display:grid;grid-template-columns:repeat(3,1fr);border:1px solid #e2e8f0;border-radius:6px;margin:20px 0;}
    .box{padding:12px;text-align:center;} .box+.box{border-left:1px solid #e2e8f0;}
    .box .v{font-size:19px;font-weight:650;} .box .l{font-size:12px;color:#64748b;}
    .foot{display:flex;justify-content:space-between;margin-top:28px;padding-top:14px;border-top:1px solid #e2e8f0;font-size:12.5px;color:#475569;}
    @media print { .no-print{display:none;} body{background:#fff;padding:0;} }
  </style></head><body>
  <div class="cert">
    <div class="top">
      <div><h1>Phiếu đánh giá gán nhãn 3D LiDAR</h1><div class="sub">BoxCoach3D · chuẩn CVAT Datumaro 3D 1.0</div></div>
      <div class="badge">${esc(certStatus)}</div>
    </div>
    <p style="font-size:15px;">Học viên: <strong style="font-size:18px;">${esc(studentName)}</strong></p>
    <div class="score">${Number(score).toFixed(1)} <span style="font-size:20px;color:#64748b;font-weight:500;">/ 100</span></div>
    <div class="grid">
      <div class="box"><div class="v">${esc(f1)}</div><div class="l">F1</div></div>
      <div class="box"><div class="v">${esc(iou)}</div><div class="l">3D IoU trung bình</div></div>
      <div class="box"><div class="v">${esc(yaw)}</div><div class="l">Sai số Yaw trung bình</div></div>
    </div>
    <p style="font-size:13.5px;color:#334155;">${pass
      ? 'Đạt ngưỡng ≥ 85/100: đủ điều kiện xác nhận thực hành gán nhãn 3D LiDAR.'
      : 'Chưa đạt ngưỡng 85/100: cần xem lại các frame sai lệch trên Visual Diff 6 camera và thực hành bổ sung.'}</p>
    <div class="foot">
      <div>Ngày: <strong>${today}</strong></div>
      <div>Chấm tự động bởi <strong>M43 Auto-Grader (T32)</strong></div>
    </div>
  </div>
  <div class="no-print" style="text-align:center;margin-top:18px;">
    <button onclick="window.print()" style="padding:9px 20px;background:#2563eb;color:#fff;border:none;border-radius:6px;font-weight:600;cursor:pointer;font-size:14px;">In / Lưu PDF</button>
  </div></body></html>`);
  w.document.close();
}

function certLabel(sc){ return sc >= 85 ? 'Đạt chứng chỉ (≥ 85)' : (sc >= 65 ? 'Đạt cơ bản' : 'Cần vẽ lại'); }

function renderGradeCardHtml(d, title, studentName){
  const r = d.report_json;
  if(!r){
    return `<div class="grade-body">${d.ok === false && d.error ? noticeHtml('err', esc(d.error)) : ''}<pre class="term">${esc(d.report_md || d.stdout || d.stderr || 'Không có báo cáo.')}</pre></div>`;
  }
  const sc = Number(r.score_100 ?? 0);
  const tone = scoreTone(sc);
  const rank = certLabel(sc);
  const sName = (studentName || 'HocVien').replace(/['"\\<>]/g, '');

  const rubricRows = (r.rubric || []).map(item => {
    const ratio = item.ratio;
    const barW = ratio === null || ratio === undefined ? 0 : Math.min(100, Math.round(ratio * 100));
    const bt = barW >= 85 ? 'ok' : (barW >= 60 ? 'warn' : 'err');
    return `<tr>
      <td>${esc(item.criterion)}</td>
      <td class="num">${item.weight}%</td>
      <td style="min-width:160px;">${ratio === null ? '<span class="muted">Quy đổi</span>' : `<div class="bar-cell"><div class="bar"><i class="${bt}" style="width:${barW}%"></i></div><span class="num">${pct(ratio)}</span></div>`}</td>
      <td class="num"><strong>${item.points === null ? '—' : item.points.toFixed(2)}</strong></td>
    </tr>`;
  }).join('');

  const classRows = Object.entries(r.per_class || {})
    .filter(([, c]) => (c.gt || 0) > 0 || (c.pred || 0) > 0)
    .map(([name, c]) => `<tr>
      <td><span class="cls-dot" style="background:${COLORS[name]||'#38bdf8'}"></span>${esc(name)}</td>
      <td class="num">${c.gt}</td><td class="num">${c.pred}</td><td class="num">${c.tp}</td><td class="num">${pct(c.f1)}</td>
    </tr>`).join('');

  const worstRows = (r.worst_pairs || []).slice(0, 8).map(w => {
    const gLbl = w.gt_label || w.gt_class || '—';
    const sLbl = w.st_label || w.st_class || '—';
    const tid = (w.gt_track !== undefined && w.gt_track !== null) ? ` <span class="muted">#${w.gt_track}</span>` : '';
    const jump = d.diff_id ? `class="clickable" title="Bấm để soi frame này trên 6 camera" onclick="openVisualDiff('${esc(d.diff_id)}', '${esc(w.frame)}')"` : '';
    const yawE = w.yaw_err_deg ?? 0;
    const failed = !w.tp || w.yaw_ok === false || w.bottom_ok === false || w.lw_swapped;
    return `<tr ${jump}>
      <td><code>${esc(w.frame)}</code> ${failed ? driveButton(d.diff_id, '3D', w.frame, w) : ''}</td>
      <td><span class="cls-dot" style="background:${COLORS[gLbl]||'#38bdf8'}"></span>${esc(gLbl)}${tid}${w.class_ok ? '' : ` → <span style="color:var(--err);font-weight:600;">${esc(sLbl)}</span>`}</td>
      <td class="num"><span class="score ${w.iou_ok ? 'ok' : 'err'}">${(w.iou_3d ?? 0).toFixed(2)}</span></td>
      <td class="num"><span class="${yawE <= (r.thresholds?.yaw_ok_deg ?? 15) ? '' : 'score warn'}">${yawE.toFixed(2)}°</span></td>
      <td class="num">${((w.bottom_dz_m ?? 0)*100).toFixed(1)} cm</td>
    </tr>`;
  }).join('');

  const cov = (r.coverage_factor !== undefined && r.coverage_factor < 1)
    ? `<div class="coverage-note"><strong>Hệ số phủ ${(r.coverage_factor*100).toFixed(1)}%</strong> = ghép được / (ghép được + sót + thừa) = ${r.matched_pairs} / (${r.matched_pairs} + ${r.fn} + ${r.fp}). Điểm rubric ${(r.score_raw ?? 0).toFixed(2)} × hệ số phủ = <strong>${(r.score_100 ?? 0).toFixed(2)}</strong>.</div>` : '';

  return `
    <div class="grade-head">
      <div style="min-width:0;">
        <div class="grade-kicker">${esc(title)}</div>
        <div class="grade-score"><span class="big score ${tone}">${sc.toFixed(1)}</span><span class="of">/ 100</span><span class="pill ${tone}" style="margin-left:6px;">${rank}</span></div>
      </div>
      <div class="toolbar">
        ${d.diff_id ? `<button class="btn sm primary" onclick="openVisualDiff('${esc(d.diff_id)}')">${ico('eye','ico-sm')}Soi Visual Diff</button>` : ''}
        ${driveButton(d.diff_id)}
        <button class="btn sm ext-only" onclick="printCertificate('${esc(sName)}', ${sc}, '${pct(r.f1)}', '${r.mean_iou_3d ?? '—'}', '${r.yaw_err_deg?.mean ?? '—'}°', '${rank}')">${ico('printer','ico-sm')}In phiếu</button>
        ${d.md_url ? `<a class="btn sm" href="${esc(d.md_url)}" download>${ico('download','ico-sm')}.md</a>` : ''}
        ${d.json_url ? `<a class="btn sm" href="${esc(d.json_url)}" download>${ico('download','ico-sm')}.json</a>` : ''}
      </div>
    </div>
    <div class="grade-body">
      <div class="stat-strip">
        <div class="stat"><div class="k">Hộp 3D (HV / GT)</div><div class="v">${r.student_boxes} / ${r.gt_boxes}</div><div class="s">TP ${r.tp} · FP ${r.fp} · FN ${r.fn}</div></div>
        <div class="stat"><div class="k">F1</div><div class="v">${pct(r.f1)}</div><div class="s">P ${pct(r.precision)} · R ${pct(r.recall)}</div></div>
        <div class="stat"><div class="k">3D IoU trung bình</div><div class="v">${r.mean_iou_3d ?? '—'}</div><div class="s">Yaw TB ${r.yaw_err_deg?.mean ?? '—'}°</div></div>
        <div class="stat"><div class="k">Frame có hộp / đã chấm</div><div class="v">${r.frames_with_student_boxes} / ${r.frames_graded}</div><div class="s">IDSW ${r.tracking?.id_switches ?? 0}</div></div>
      </div>
      ${buildGuidedFeedbackHtml(r, d.diff_id)}
      <div><h4>Điểm từng tiêu chí rubric</h4>
        <div class="tbl-frame"><table><thead><tr><th>Tiêu chí</th><th class="num">Trọng số</th><th>Tỷ lệ đạt</th><th class="num">Điểm</th></tr></thead><tbody>${rubricRows}</tbody></table></div>
        ${cov}
      </div>
      ${classRows ? `<div><h4>Theo lớp vật thể</h4>
        <div class="tbl-frame"><table><thead><tr><th>Class</th><th class="num">GT</th><th class="num">Học viên</th><th class="num">TP</th><th class="num">F1</th></tr></thead><tbody>${classRows}</tbody></table></div></div>` : ''}
      ${worstRows ? `<div><h4>Hộp sai nhiều nhất ${d.diff_id ? '<span class="hint">bấm vào dòng để soi trên 6 camera</span>' : ''}</h4>
        <div class="tbl-frame"><table><thead><tr><th>Frame</th><th>Nhãn (GT → HV)</th><th class="num">3D IoU</th><th class="num">Lệch Yaw</th><th class="num">Lệch đáy</th></tr></thead><tbody>${worstRows}</tbody></table></div></div>` : ''}
      <details class="disclose"><summary>Báo cáo Markdown gốc</summary><pre class="term">${esc(d.report_md || '')}</pre></details>
    </div>
  `;
}

function renderBatchHtml(d){
  const plagHtml = (d.plagiarism_alerts && d.plagiarism_alerts.length)
    ? noticeHtml('err', `<strong>Nghi chép bài: ${d.plagiarism_alerts.length} cặp trùng khớp trên 99,5%</strong><div style="margin-top:4px;">` +
      d.plagiarism_alerts.map(p => `${esc(p.student_a)} ↔ ${esc(p.student_b)}: giống <strong>${p.similarity_pct}%</strong> (${p.matched_boxes} hộp 3D trùng khít)`).join('<br/>') + `</div>`)
    : noticeHtml('ok', 'Đã quét chéo toàn bộ bài nộp: không có cặp nghi chép bài.');

  const missedTxt = (d.common_errors?.top_missed_classes || []).map(x => `${x.class} (${x.missed})`).join(', ') || 'Không đáng kể';
  return `
    ${plagHtml}
    <div class="panel">
      <div class="panel-head">
        <h3>${ico('trophy','head-ico')}Bảng xếp hạng</h3><span class="sub">${d.count} học viên</span>
        <span class="spacer"></span>
        ${d.xlsx_url ? `<a class="btn sm primary" href="${esc(d.xlsx_url)}" download title="5 sheet: tổng hợp, 6 tiêu chí, theo loại đối tượng, theo khung, từng lỗi">${ico('download','ico-sm')}Điểm chi tiết (.xlsx)</a>` : ''}
        <a class="btn sm" href="${esc(d.csv_url)}" download>${ico('download','ico-sm')}Bảng xếp hạng (.csv)</a>
        ${d.per_student_zip_url ? `<a class="btn sm" href="${esc(d.per_student_zip_url)}" download title="Mỗi học viên một file Excel riêng, chỉ có bài của người đó">${ico('download','ico-sm')}Lỗi từng học viên (.zip)</a>` : ''}
      </div>
      <div class="panel-body" style="padding-bottom:0;">
        <div class="stat-strip">
          <div class="stat"><div class="k">Điểm TB cả lớp</div><div class="v">${d.avg_score}</div><div class="s">Thang 100</div></div>
          <div class="stat"><div class="k">Đạt chứng chỉ (≥ 85)</div><div class="v">${d.cert_passed} / ${d.count}</div><div class="s">${d.count ? Math.round(d.cert_passed*100/d.count) : 0}% lớp</div></div>
          <div class="stat"><div class="k">Sai hướng / sai nhãn</div><div class="v">${d.common_errors.yaw_error_rate_pct}% / ${d.common_errors.class_error_rate_pct}%</div><div class="s">Trên tổng hộp khớp</div></div>
          <div class="stat"><div class="k">Lớp hay bị sót nhất</div><div class="v" style="font-size:14px;" title="${esc(missedTxt)}">${esc(missedTxt)}</div><div class="s">Nên nhấn mạnh khi giảng</div></div>
        </div>
      </div>
      <div class="panel-body">
        <div class="tbl-frame"><table>
          <thead><tr><th class="num" style="width:56px;">Hạng</th><th>Học viên / file</th><th class="num">Điểm</th><th>Xếp loại</th><th class="num">F1</th><th class="num">3D IoU</th><th class="num">Yaw TB</th><th class="act-col">Xem &amp; tải</th></tr></thead>
          <tbody>${(d.rows || []).map((r, i) => `<tr>
            <td class="num"><span class="rank-no">${i+1}</span></td>
            <td class="student-cell"><strong title="${esc(r.student)}">${esc(String(r.student).replace(/\.zip$/i,''))}</strong>${r.drive_error ? `<div class="muted" style="font-size:12px;">Không dựng được 3D: ${esc(r.drive_error)}</div>` : ''}</td>
            <td class="num"><span class="score ${scoreTone(r.score_100)}">${r.score_100.toFixed(1)}</span></td>
            <td><span class="pill ${scoreTone(r.score_100)}">${esc(r.cert)}</span></td>
            <td class="num">${pct(r.f1)}</td>
            <td class="num">${r.mean_iou_3d ?? '—'}</td>
            <td class="num">${r.mean_yaw_deg ?? '—'}°</td>
            <td class="act-col"><div class="row-actions">${driveButton(r.diff_id, 'Mô phỏng')}${r.errors_xlsx_url ? `<a class="btn sm" href="${esc(r.errors_xlsx_url)}" download title="File Excel riêng của học viên này: điểm từng tiêu chí và từng lỗi">${ico('download','ico-sm')}Lỗi <span class="count">${r.error_count ?? 0}</span></a>` : ''}<button class="btn sm ghost ext-only" onclick="printCertificate('${esc(String(r.student).replace(/['"\\<>]/g,''))}', ${r.score_100}, '${pct(r.f1)}', '${r.mean_iou_3d ?? '—'}', '${r.mean_yaw_deg ?? '—'}°', '${esc(r.cert)}')">${ico('printer','ico-sm')}Phiếu</button></div></td>
          </tr>`).join('')}</tbody>
        </table></div>
      </div>
    </div>
  `;
}

async function runGradeTests(){
  const log = document.getElementById('gradeLog'), btn = document.getElementById('btnGradeTests');
  log.parentElement.open = true;
  log.textContent = 'Đang chạy bộ test chấm bài...';
  setBtnLoading(btn, true, 'Đang chạy test…');
  try {
    const res = await fetch('/api/run_grade_tests', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
    const d = await res.json();
    log.textContent = `[exit=${d.returncode}]\n${d.stdout || ''}${d.stderr || ''}`;
    toast(d.returncode === 0 ? 'Bộ test chấm bài: đạt' : `Bộ test chấm bài: không đạt (mã thoát ${d.returncode})`, d.returncode === 0 ? 'ok' : 'err');
  } catch(e){ log.textContent = 'Lỗi: ' + e; }
  finally { setBtnLoading(btn, false); }
}

async function runRealGrade(){
  const f = document.getElementById('studentFile').files[0];
  const errBox = document.getElementById('gradeErrBox');
  errBox.innerHTML = '';
  if(!f){ errBox.innerHTML = noticeHtml('warn', 'Hãy chọn file .zip hoặc .json bài làm học viên trước khi chấm.'); return; }
  if(!document.getElementById('teacherSelect').value){ errBox.innerHTML = noticeHtml('warn', 'Bộ đề đang chọn chưa có file đáp án Teacher. Chọn bộ đề khác ở thanh trên.'); return; }
  const btn = document.getElementById('btnGrade'), log = document.getElementById('gradeLog');
  const wrap = document.getElementById('gradeReportWrap');
  setBtnLoading(btn, true, 'Đang chấm bài…');
  wrap.innerHTML = loadingHtml(`Đang chấm ${esc(f.name)}…`);
  try {
    const fd = new FormData();
    fd.append('student_file', f);
    fd.append('pack_id', ACTIVE_PACK_ID);
    fd.append('teacher_zip', document.getElementById('teacherSelect').value);
    fd.append('only_annotated', document.getElementById('optOnlyAnn').checked ? '1' : '0');
    const res = await fetch('/api/grade', { method:'POST', body: fd });
    const d = await res.json();
    log.textContent = `[exit=${d.returncode}]\n${d.stdout || ''}${d.stderr || ''}`;
    wrap.innerHTML = renderGradeCardHtml(d, `Kết quả chấm file ${f.name}`, f.name);
  } catch(e){ wrap.innerHTML = `<div class="grade-body">${noticeHtml('err', 'Lỗi: ' + esc(e))}</div>`; }
  finally { setBtnLoading(btn, false); }
}

async function runBatchGrade(){
  const files = document.getElementById('batchFiles').files;
  const wrap = document.getElementById('batchResultWrap');
  if(!files.length){ wrap.innerHTML = noticeHtml('warn', 'Hãy chọn ít nhất 1 file bài làm (.zip / .json) để chấm cả lớp.'); return; }
  const btn = document.getElementById('btnBatchGrade');
  setBtnLoading(btn, true, `Đang chấm ${files.length} bài…`);
  batchLoading(wrap, files.length);
  try {
    const fd = new FormData();
    for(const f of files) fd.append('student_files', f);
    fd.append('pack_id', ACTIVE_PACK_ID);
    fd.append('teacher_zip', document.getElementById('batchTeacherSelect').value);
    const res = await fetch('/api/batch_grade', { method:'POST', body: fd });
    const d = await res.json();
    showBatchResult(wrap, d.ok ? renderBatchHtml(d) : noticeHtml('err', esc(d.error)));
  } catch(e){ wrap.innerHTML = noticeHtml('err', 'Lỗi: ' + esc(e)); }
  finally { setBtnLoading(btn, false); }
}

// Demo: chấm các bài mẫu có sẵn trên máy (Test Kit) theo đáp án đang chọn, không phải import file.
async function runDemoBatch(){
  const wrap = document.getElementById('batchResultWrap');
  const btn = document.getElementById('btnDemoBatch');
  setBtnLoading(btn, true, 'Đang chấm bài mẫu…');
  batchLoading(wrap, 5);
  try {
    const res = await fetch('/api/demo_batch', { method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ pack_id: ACTIVE_PACK_ID, teacher_zip: document.getElementById('batchTeacherSelect').value }) });
    const d = await res.json();
    showBatchResult(wrap, d.ok ? renderBatchHtml(d) : noticeHtml('err', esc(d.error)));
  } catch(e){ wrap.innerHTML = noticeHtml('err', 'Lỗi: ' + esc(e)); }
  finally { setBtnLoading(btn, false); }
}


/* Khung chờ khi chấm cả lớp: các bước + đồng hồ + bảng mờ, thay cho một dòng chữ đứng im. */
function batchLoading(wrap, n){
  const steps = ['Đọc bài nộp', `Chấm ${n} bài theo 6 tiêu chí`, 'Quét chống chép bài', 'Dựng mô phỏng 3D & file Excel'];
  wrap.innerHTML = `<div class="panel batch-wait" aria-busy="true">
    <div class="panel-head"><h3><span class="spinner"></span> Đang chấm cả lớp</h3><span class="muted" data-sec>0 giây</span></div>
    <div class="panel-body">
      <ol class="wait-steps">${steps.map((t, i) => `<li data-i="${i}">${t}</li>`).join('')}</ol>
      <div class="wait-bar"><i></i></div>
      <div class="skel-rows">${'<span class="skel"></span>'.repeat(5)}</div>
    </div></div>`;
  const box = wrap.querySelector('.batch-wait'), t0 = Date.now();
  const lis = [...box.querySelectorAll('li')], bar = box.querySelector('.wait-bar i');
  const tick = () => {
    if(!box.isConnected) return clearInterval(iv);
    const sec = (Date.now() - t0) / 1000;
    box.querySelector('[data-sec]').textContent = Math.floor(sec) + ' giây';
    const est = Math.max(6, n * 3);                       // ước lượng, không chặn: chỉ để thanh chạy đều
    const k = Math.min(lis.length - 1, Math.floor(sec / est * lis.length));
    lis.forEach((li, i) => li.className = i < k ? 'done' : (i === k ? 'now' : ''));
    bar.style.width = Math.min(92, 100 * (1 - Math.exp(-sec / est))) + '%';
  };
  const iv = setInterval(tick, 250); tick();
}
function showBatchResult(wrap, html){
  wrap.innerHTML = html;
  wrap.firstElementChild?.classList.add('fade-in');
}

/* --- QA CHÉO & CONSENSUS GT (Full Mode) --- */
async function runConsensusQa(){
  const fa = document.getElementById('consFileA').files[0];
  const fb = document.getElementById('consFileB').files[0];
  const wrap = document.getElementById('consensusResultWrap');
  if(!fa || !fb){ wrap.innerHTML = noticeHtml('warn', 'Hãy chọn đủ 2 file bài vẽ độc lập: Người A và Người B (.zip / .json).'); return; }
  const btn = document.getElementById('btnRunCons');
  setBtnLoading(btn, true, 'Đang QA chéo…');
  wrap.innerHTML = noticeHtml('info', '<span class="spinner"></span> Đang so khớp 3D IoU giữa Người A và Người B, hợp nhất Consensus GT…');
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
    if(!d.ok){ wrap.innerHTML = noticeHtml('err', esc(d.error)); return; }

    const confRows = (d.conflicts || []).map(c => `<tr class="clickable" onclick="openVisualDiff('${esc(d.diff_id)}', '${esc(c.frame)}')">
      <td><code>${esc(c.frame)}</code></td>
      <td>${esc(c.label_a)} <span class="muted">vs</span> ${esc(c.label_b)}</td>
      <td class="num"><span class="score err">${c.iou_3d}</span></td>
      <td class="num">${c.yaw_err_deg}°</td>
      <td class="muted">${esc(c.reason)}</td>
    </tr>`).join('');

    wrap.innerHTML = `
      <div class="panel">
        <div class="panel-head">
          <h3>${ico('compare','head-ico')}Kết quả QA chéo</h3><span class="sub">${esc(d.file_a)} ↔ ${esc(d.file_b)}</span>
          <span class="spacer"></span>
          <button class="btn sm" onclick="openVisualDiff('${esc(d.diff_id)}')">${ico('eye','ico-sm')}Soi A vs B trên 6 camera</button>
          <a class="btn sm primary" href="${esc(d.consensus_zip_url)}" download>${ico('download','ico-sm')}Consensus GT (.zip)</a>
          <a class="btn sm" href="${esc(d.consensus_json_url)}" download>${ico('download','ico-sm')}consensus_gt.json</a>
        </div>
        <div class="panel-body">
          <div class="stat-strip" style="margin-bottom:16px;">
            <div class="stat"><div class="k">Agreement F1</div><div class="v">${pct(d.agreement_f1)}</div><div class="s">Consensus rate ${pct(d.consensus_rate)}</div></div>
            <div class="stat"><div class="k">Đồng thuận → Consensus GT</div><div class="v">${d.agreed_boxes} hộp</div><div class="s">Đã hợp nhất 3D box</div></div>
            <div class="stat"><div class="k">Mâu thuẫn cần duyệt</div><div class="v" style="${d.conflict_boxes > 0 ? 'color:var(--warn);' : ''}">${d.conflict_boxes} hộp</div><div class="s">Lệch nhãn ${d.class_mismatches} · IoU TB ${d.mean_iou_3d}</div></div>
            <div class="stat"><div class="k">Chỉ 1 người vẽ</div><div class="v" style="${(d.only_a_boxes + d.only_b_boxes) > 0 ? 'color:var(--err);' : ''}">${d.only_a_boxes} A / ${d.only_b_boxes} B</div><div class="s">Yaw lệch TB ${d.mean_yaw_err_deg}°</div></div>
          </div>
          <h4 class="section-title">Hộp mâu thuẫn cần reviewer chốt <span class="hint" style="font-weight:400;">bấm vào dòng để soi trên 6 camera</span></h4>
          ${confRows ? `<div class="tbl-frame" style="max-height:420px;"><table><thead><tr><th>Frame</th><th>Nhãn (A vs B)</th><th class="num">3D IoU</th><th class="num">Lệch Yaw</th><th>Lý do</th></tr></thead><tbody>${confRows}</tbody></table></div>`
            : noticeHtml('ok', 'Không có hộp mâu thuẫn: 2 người vẽ đồng thuận hoàn toàn.')}
        </div>
      </div>
    `;
  } catch(e){ wrap.innerHTML = noticeHtml('err', 'Lỗi: ' + esc(e)); }
  finally { setBtnLoading(btn, false); }
}


/* --- TẠO ĐÁP ÁN ĐỒNG THUẬN: nhiều bài vẽ, không cần đáp án --- */
const CG_RULES = {size:'Kích thước vô lý', resize:'Đổi kích thước', flip:'Lật hướng', turn:'Xoay quá nhanh',
  jump:'Dịch chuyển vô lý', backward:'Ngược chiều chạy', hollow:'Hộp rỗng'};
function zipUrl(p,role,zip){
  if(p.source === 'own' && role === 'teacher'){
    const sid = zip.replace(/_teacher\.zip$/,'');
    return '/api/review/answer?' + new URLSearchParams({pack:p.id,scene:sid});
  }
  return '/files/' + p.rel_root + '/' + role + '/' + encodeURIComponent(zip);
}

function renderWorkCatalog(st){
  LABEL_WORK_PACKS = st.work_packs || [];
  const box = document.getElementById('workCatalog');
  box.replaceChildren();
  for(const p of (st.work_packs || []).filter(p => p.source === 'own')){
    const title = document.createElement('h3');
    title.textContent = packName(p);
    const grid = document.createElement('div');
    grid.className = 'work-grid';
    box.append(title, grid);
    for(const file of p.student_zips){
      const sid = file.replace(/_student\.zip$/,'');
      const row = document.createElement('div');
      row.className = 'work-row';
      const history = (st.reviews || []).filter(r => r.pack_id === p.id && r.scene_id === sid);
      const version = p.approved_versions?.[sid];
      const pending = history.some(r => r.status === 'pending');
      const state = p.demo_scenes?.includes(sid) ? 'DEMO' : pending ? 'Chờ duyệt' :
        history[0]?.status === 'returned' ? 'Đã trả lại' : version ? '' : 'Chờ gán nhãn';
      const label = [version && 'Đã duyệt v'+version, state].filter(Boolean).join(' · ');
      row.innerHTML = `<span><b>${esc(sid)}</b><small class="muted">${esc(label)}</small></span>
        <button class="btn sm soft">${pending ? 'Kiểm tra' : 'Mở cảnh'}</button>`;
      row.querySelector('button').onclick = () => {
        const source = document.getElementById('workPack');
        source.value = p.id;
        source.dispatchEvent(new Event('change'));
        document.getElementById('cgScene').value = sid;
        reviewSceneChanged();
        openTab('t-consensus');
        if(pending) reviewQueueFocus();
      };
      grid.append(row);
    }
  }
  if(!box.childElementCount) box.textContent = 'Chưa có bộ dữ liệu riêng.';
}
/* Phân công gán nhãn (tạo đáp án đồng thuận): chọn nhiều thành viên của tổ chức CVAT, mỗi người một task riêng.
   Học viên = vai trò "worker" trong tổ chức; giảng viên (owner/maintainer/supervisor) ẩn mặc định. */
let LABEL_PICKED = new Set(), LABEL_SCOPE = '', LABEL_WORK_PACKS = [];
const LABEL_DONE = {};   // kết quả giao theo cảnh: {'pack/scene': {user_id: {...}}}
const LABEL_EXIST = {};  // task đã có trên CVAT theo cảnh: {'pack/scene': {username: {task_id, size}}}
let LABEL_LOADING = '';
/* Người này đã có task (có dữ liệu) của cảnh đang chọn chưa: theo CVAT hoặc theo lượt giao vừa xong */
function labelHas(m){
  const d = LABEL_DONE[LABEL_SCOPE]?.[m.user_id];
  if(d) return d.status !== 'error';
  return (LABEL_EXIST[LABEL_SCOPE]?.[m.username]?.size || 0) > 0;
}
async function loadLabelTasks(force){
  const pack_id = workPackId(), scene_id = document.getElementById('cgScene').value, scope = pack_id + '/' + scene_id;
  if(!document.getElementById('labelWork')?.open || !scene_id || !CVAT_ONLINE || !labelMembers().length) return;
  if((LABEL_EXIST[scope] && !force) || LABEL_LOADING === scope) return;
  LABEL_LOADING = scope;
  const status = document.getElementById('labelStatus'), busy = () => document.getElementById('labelAssign').classList.contains('is-loading');
  if(!busy()) status.textContent = 'Đang kiểm tra ai đã có task của cảnh này trên CVAT…';
  try {
    const d = await cvatPost('/api/cvat/label_tasks', {pack_id, scene_id});
    if(!d.ok) throw new Error(d.error || 'Không đọc được danh sách task.');
    LABEL_EXIST[scope] = Object.fromEntries((d.tasks || []).map(t => [t.username, t]));
    if(!busy() && LABEL_SCOPE === scope) status.textContent = '';
  } catch(e){ if(!busy() && LABEL_SCOPE === scope) status.textContent = 'Chưa kiểm tra được task đã có: ' + e.message; }
  finally { if(LABEL_LOADING === scope) LABEL_LOADING = ''; }
  if(LABEL_SCOPE === scope) renderLabelMembers();
}
const LABEL_ROLE = {worker: 'Học viên', supervisor: 'Giám sát', maintainer: 'Quản lý', owner: 'Chủ tổ chức'};
const labelMembers = () => CVAT_ONLINE ? CVAT_MEMBERS.filter(m => m.user_id && m.username && m.is_active !== false) : [];
function labelVisible(){
  const q = (document.getElementById('labelSearch').value || '').trim().toLowerCase();
  const all = document.getElementById('labelShowAll').checked, hide = document.getElementById('labelHideDone').checked;
  return labelMembers().filter(m => (all || m.role === 'worker') && (!hide || !labelHas(m)) &&
    (!q || m.username.toLowerCase().includes(q) || (m.name || '').toLowerCase().includes(q)));
}
/* Ô chọn bộ đề chỉ nằm ở đầu các trang dùng nó (Giao bài, Chấm bài, Soi 3D, Lộ trình học viên);
   một phần tử duy nhất được chuyển vào trang đang mở nên cả 3 trang vẫn dùng chung một lựa chọn. */
const PACK_TABS = ['t-cvat', 't-grade', 't-viewer', 't-learn'];
function updatePackCtx(tabId){
  tabId = tabId || document.querySelector('.pane.active')?.id;
  const pick = document.querySelector('.pack-picker');
  if(!pick) return;
  const slot = PACK_TABS.includes(tabId) ? document.querySelector(`#${tabId} .pack-slot`) : null;
  if(slot){ if(pick.parentElement !== slot) slot.appendChild(pick); pick.hidden = false; }
  else { pick.hidden = true; togglePackMenu(false); }
}
function reviewWorkChanged(pack,scene){
  const scope = pack + '/' + scene;
  if(scope !== LABEL_SCOPE){
    LABEL_PICKED = new Set(); LABEL_SCOPE = scope;
    // đang giao cho cảnh khác thì giữ dòng tiến trình (lượt giao đó vẫn chạy tiếp)
    if(!document.getElementById('labelAssign').classList.contains('is-loading')) document.getElementById('labelStatus').textContent = '';
  }
  document.getElementById('labelTarget').textContent = 'Người gán nhãn · ' + (scene || '—');
  renderLabelMembers();
  loadLabelTasks();
}
function renderLabelMembers(){
  const box = document.getElementById('labelMembers'), search = document.getElementById('labelSearch');
  if(!box) return;
  const members = labelMembers();
  search.disabled = !members.length;
  const ids = new Set(members.map(m => m.user_id));
  LABEL_PICKED = new Set([...LABEL_PICKED].filter(id => ids.has(id)));
  const rows = labelVisible();
  if(!members.length){
    box.innerHTML = `<span class="muted">${CVAT_ONLINE ? 'Tổ chức CVAT chưa có thành viên, hoặc đang dùng tài khoản cá nhân. Hãy kết nối bằng tổ chức.' : 'Kết nối CVAT bằng tài khoản tổ chức để tải danh sách thành viên.'}</span>`;
  } else if(!rows.length){
    box.innerHTML = `<span class="muted">${search.value.trim() ? 'Không có ai khớp từ khoá tìm kiếm.' :
      document.getElementById('labelHideDone').checked ? 'Mọi người trong danh sách đều đã có task của cảnh này.' : 'Tổ chức chưa có học viên (vai trò worker). Bật "Hiện cả giảng viên" để xem mọi thành viên.'}</span>`;
  } else box.innerHTML = rows.map(m => {
    const ex = LABEL_EXIST[LABEL_SCOPE]?.[m.username];
    const done = LABEL_DONE[LABEL_SCOPE]?.[m.user_id] || (ex && (ex.size > 0
      ? {status: 'ok', short: 'Đã có #' + ex.task_id, text: 'Đã có task #' + ex.task_id + ' của cảnh này trên CVAT'}
      : {status: 'error', short: 'Task rỗng #' + ex.task_id, text: 'Task #' + ex.task_id + ' chưa có dữ liệu (lần giao trước tải lỗi hoặc CVAT còn đang xử lý). Kiểm tra trên CVAT; nếu hỏng thì xoá task rồi giao lại.'}));
    return `<label><input type="checkbox" class="label-m-chk" data-uid="${m.user_id}"${LABEL_PICKED.has(m.user_id) ? ' checked' : ''} onchange="pickLabelMember(this)" />
      <span class="label-who"><strong>${esc(m.username)}</strong> <span class="muted">${esc(m.name || '')}</span></span>
      ${done ? `<span class="pill ${done.status === 'error' ? 'warn' : 'ok'}" title="${esc(done.text)}">${esc(done.short)}</span>` : ''}
      <span class="pill">${esc(LABEL_ROLE[m.role] || m.role || 'Thành viên')}</span></label>`;
  }).join('');
  updateLabelAssign();
}
function pickLabelMember(c){ c.checked ? LABEL_PICKED.add(+c.dataset.uid) : LABEL_PICKED.delete(+c.dataset.uid); updateLabelAssign(); }
function toggleAllLabelMembers(on){
  // chỉ học viên đang hiện (sau khi lọc tìm kiếm); không bao giờ tự chọn giảng viên
  labelVisible().filter(m => m.role === 'worker' && (!on || !labelHas(m))).forEach(m => on ? LABEL_PICKED.add(m.user_id) : LABEL_PICKED.delete(m.user_id));
  renderLabelMembers();
}
function updateLabelAssign(){
  const n = LABEL_PICKED.size, btn = document.getElementById('labelAssign');
  const scene = document.getElementById('cgScene').value;
  const busy = btn.classList.contains('is-loading');
  if(!busy) btn.disabled = !n || !scene || CURRENT_ROLE !== 'teacher' || !CVAT_ONLINE;
  if(!busy) btn.textContent = n ? `Giao nhiệm vụ cho ${n} người` : 'Giao nhiệm vụ';
  const workers = labelVisible().filter(m => m.role === 'worker' && !labelHas(m));
  const errs = Object.entries(LABEL_DONE[LABEL_SCOPE] || {}).filter(([, d]) => d.status === 'error').length;
  const retry = document.getElementById('labelRetry');
  retry.style.display = !errs || busy ? 'none' : '';   // .btn đặt display nên thuộc tính hidden không có tác dụng
  retry.textContent = `Giao lại cho ${errs} người bị lỗi`;
  const all = document.getElementById('labelAll');
  all.disabled = !workers.length;
  all.checked = workers.length > 0 && workers.every(m => LABEL_PICKED.has(m.user_id));
  all.indeterminate = !all.checked && workers.some(m => LABEL_PICKED.has(m.user_id));
}
function retryLabelErrors(){
  LABEL_PICKED = new Set(Object.entries(LABEL_DONE[LABEL_SCOPE] || {}).filter(([, d]) => d.status === 'error').map(([id]) => +id));
  renderLabelMembers();
  assignLabelWork();
}
async function assignLabelWork(){
  const pack_id = workPackId(), scene_id = document.getElementById('cgScene').value;
  if(!LABEL_PICKED.size || !scene_id || CURRENT_ROLE !== 'teacher' || !CVAT_ONLINE) return;
  const byId = Object.fromEntries(labelMembers().map(m => [m.user_id, m]));
  const people = [...LABEL_PICKED].filter(id => byId[id]).map(id => byId[id]);
  const teachers = people.filter(m => m.role !== 'worker').length;
  const demo = LABEL_WORK_PACKS.find(p => p.id === pack_id)?.demo_scenes?.includes(scene_id);
  const ok = await m43Confirm({title: `Giao nhiệm vụ gán nhãn cho ${people.length} người?`, message: pack_id + ' · ' + scene_id,
    items: people.slice(0, 8).map(m => m.username + (m.role !== 'worker' ? ' (giảng viên)' : '')).concat(people.length > 8 ? [`… và ${people.length - 8} người nữa`] : []),
    note: `Studio tạo ${people.length} task CVAT riêng, mỗi task tải lên một bản gói dữ liệu của cảnh (mỗi người có thể mất vài chục giây). Ai đã có task của cảnh này sẽ được bỏ qua.` +
      (teachers ? ` Có ${teachers} giảng viên trong danh sách.` : '') +
      (demo ? ' Lưu ý: đây là cảnh DEMO, bài vẽ của cảnh này không phê duyệt thành đáp án được.' : ''),
    tone: demo ? 'warn' : 'info', confirmText: 'Giao nhiệm vụ'});
  if(!ok) return;
  const btn = document.getElementById('labelAssign'), status = document.getElementById('labelStatus');
  const scope = pack_id + '/' + scene_id, done = LABEL_DONE[scope] = LABEL_DONE[scope] || {};
  setBtnLoading(btn, true, 'Đang giao…');
  document.getElementById('labelRetry').style.display = 'none';
  const tally = {assigned: 0, skipped: 0, error: 0};
  let pend = 0;
  for(let i = 0; i < people.length; i++){
    const m = people[i];
    status.textContent = `Đang giao ${scene_id} ${i + 1}/${people.length}: ${m.username}…`;
    let r;
    try {
      const d = await cvatPost('/api/cvat/assign_label', {pack_id, scene_id, user_ids: [m.user_id]});
      r = d.results?.[0] || {status: 'error', error: d.error || 'Không giao được nhiệm vụ.'};
    } catch(e){ r = {status: 'error', error: e.message}; }
    tally[r.status] = (tally[r.status] || 0) + 1;
    if(r.pending) pend++;
    done[m.user_id] = r.status === 'assigned' ? {status: 'ok', short: 'Đã giao #' + r.task_id + (r.pending ? ' · đang xử lý' : ''),
        text: 'CVAT task #' + r.task_id + (r.pending ? '. CVAT còn đang xử lý dữ liệu, mở task sau ít phút.' : '')}
      : r.status === 'skipped' ? {status: 'ok', short: 'Đã có #' + r.task_id, text: 'Đã có task #' + r.task_id + ', bỏ qua'}
      : {status: 'error', short: 'Lỗi', text: r.error || 'Lỗi'};
    if(r.task_id && r.status !== 'error') (LABEL_EXIST[scope] = LABEL_EXIST[scope] || {})[m.username] = {task_id: r.task_id, size: r.pending ? 0 : 1};
    if(r.status !== 'error' && LABEL_SCOPE === scope) LABEL_PICKED.delete(m.user_id);   // đã đổi cảnh thì không đụng lựa chọn của cảnh mới
    renderLabelMembers();
  }
  setBtnLoading(btn, false);
  updateLabelAssign();
  status.textContent = [`${scene_id}: đã giao ${tally.assigned} người`, pend && `${pend} task CVAT còn đang xử lý dữ liệu`,
    tally.skipped && `bỏ qua ${tally.skipped} người đã có task`,
    tally.error && `${tally.error} người lỗi (rê chuột vào nhãn "Lỗi" để xem)`].filter(Boolean).join(' · ') + '.';
  toast(status.textContent, tally.error ? 'warn' : 'ok');
}

async function runConsensusGt(source){
  if(CURRENT_ROLE !== 'teacher') return;
  const pack = workPackId();
  const wrap = document.getElementById('cgResult');
  const scene = document.getElementById('cgScene').value;
  const files = [...document.getElementById('cgFiles').files];
  if(!scene){ wrap.innerHTML = noticeHtml('warn', 'Bộ đề đang chọn chưa có cảnh nào.'); return; }
  if(source === 'upload' && files.length < 2){
    wrap.innerHTML = noticeHtml('warn', 'Hãy chọn ít nhất 2 bài vẽ của cùng một cảnh (nên từ 3 bài). Muốn xem thử, bấm <b>Thử với 5 bài mô phỏng</b>.');
    return;
  }
  const btn = document.getElementById({upload:'btnCg', sim:'btnCgSim', demo:'btnCgDemo'}[source]);
  setBtnLoading(btn, true, 'Đang gộp…');
  wrap.innerHTML = noticeHtml('info', '<span class="spinner"></span> Đang soi lỗi từng bài, chọn bài tốt nhất và gộp đáp án… (khoảng 10 giây)');
  try {
    const fd = new FormData();
    fd.append('pack_id', pack);
    fd.append('scene_id', scene);
    fd.append('source', source);
    fd.append('min_score', document.getElementById('cgMin').value);
    fd.append('max_selected', document.getElementById('cgMax').value);
    if(source === 'upload') files.forEach(f => fd.append('files', f));
    const gold = document.getElementById('cgGold')?.files?.[0];
    fd.append('gold_min', document.getElementById('cgGoldMin')?.value || '80');
    if(gold) fd.append('gold', gold);
    else if(source !== 'upload' && document.getElementById('cgGoldDemo')?.checked) fd.append('gold', 'demo');
    const d = await (await fetch('/api/consensus_gt', {method:'POST', body:fd})).json();
    await reviewAfterRun(d,pack,scene);
  } catch(e){ await reviewAfterRun({ok:false,error:String(e)},pack,scene); }
  finally { setBtnLoading(btn, false); reviewSyncActions(); }
}
function renderConsensusGt(d, scene){
  const wrap = document.getElementById('cgResult');
  if(!d.ok && !d.ranking){ wrap.innerHTML = noticeHtml('err', esc(d.error || 'Không gộp được đáp án.')); return; }
  const flagChips = f => Object.entries(f || {}).map(([k, n]) => `<span class="pill sq cg-flag" title="${esc(CG_RULES[k] || k)}">${esc(CG_RULES[k] || k)} <b>${n}</b></span>`).join('') || '<span class="muted">Không có</span>';
  const v = d.validation, g = d.gold;
  const frameName = f => `khung ${esc(String(f).replace(/^frame_0*(?=\d)/, ''))}`;
  // khung bẫy có điểm thấp nhất của từng bài: giảng viên mở đúng khung đó để xem bài sai gì
  const goldWorst = (r, g) => {
    const fs = Object.entries(r.gold_frames || {});
    if(!fs.length) return '';
    const bad = fs.filter(([, s]) => s < g.min).sort((a, b) => a[1] - b[1]);
    const all = fs.map(([f, s]) => `${frameName(f)}: ${s}`).join('\n');
    return `<div class="cell-sub" title="${esc(all)}">${bad.length ? `sai ${bad.length}/${fs.length} khung: ${bad.map(([f]) => frameName(f).replace('khung ', '')).join(', ')}` : `đạt cả ${fs.length} khung`}</div>`;
  };
  const goldLine = g ? `<span class="pill amber">Chỉ giảng viên thấy</span><span>Khung bẫy: <b>${g.frames.map(frameName).join(', ')}</b> (${g.boxes} hộp đã biết đáp án). Bài nào dưới <b>${g.min}</b> điểm trên các khung này thì không được gộp. Đừng cho người vẽ biết đây là những khung nào.</span>` : '';
  const rows = (d.ranking || []).map(r => `<tr class="${r.status === 'selected' ? 'cg-sel' : 'cg-out'}">
      <td class="num">${r.rank}</td>
      <td><b>${esc(r.name)}</b><div class="cell-sub">${r.boxes} hộp${r.flag_boxes ? ` · ${r.flag_boxes} hộp bị gắn cờ` : ''}</div></td>
      <td class="num"><span class="score ${scoreTone(r.physics)}">${r.physics}</span></td>
      <td class="num"><span class="score ${scoreTone(r.peer)}">${r.peer}</span></td>
      <td class="num"><span class="score ${scoreTone(r.score)}" style="font-size:16px;">${r.score}</span></td>
      ${g ? `<td class="num"><span class="score ${r.gold == null ? '' : r.gold < g.min ? 'err' : scoreTone(r.gold)}">${r.gold ?? '—'}</span>${goldWorst(r, g)}</td>` : ''}
      <td><div class="cg-flags">${flagChips(r.flags)}</div>${Object.keys(r.shared_flags || {}).length ? `<div class="cell-sub" title="Đa số người khác vẽ vật đó cũng bị cùng cờ: đặc điểm của dữ liệu, không trừ điểm người vẽ">+ ${Object.values(r.shared_flags).reduce((a, b) => a + b, 0)} cờ chung cả nhóm (không trừ điểm)</div>` : ''}</td>
      <td>${r.status === 'selected' ? `<span class="pill ok">Được chọn</span>` : `<span class="pill ${r.duplicate_of ? 'red' : 'amber'}">${esc(r.reason)}</span>`}</td>
      ${v ? `<td class="num"><span class="score ${scoreTone(r.true_score)}">${r.true_score ?? '—'}</span></td>` : ''}
    </tr>`).join('');
  const copies = (d.copies || []).map(c => `<b>${esc(c.a)}</b> và <b>${esc(c.b)}</b> giống nhau ${c.similarity_pct}%`).join('<br>');
  const c = d.consensus || {};
  // Một khối duy nhất: dòng tóm tắt luôn hiện; số liệu chi tiết và bảng điểm người vẽ gập lại, bấm mới mở
  const demoLine = (d.source === 'demo' && d.check_source === 'reference'
    ? '<span class="pill">DEMO</span> Bài mẫu sinh tự động từ nhãn tham chiếu, không phải bài học viên. Bài "Lệch hệ thống" vẽ sai đều tay (ngược đầu xe, hộp to) nên chỉ cảnh bẫy bắt được.'
    : d.source === 'sim' ? '<span class="pill">DEMO</span> 5 bài mô phỏng sinh từ đáp án của bộ đề, chỉ để thử quy trình.' : '')
    + (g?.source === 'demo' ? ' Khung bẫy lấy từ nhãn tham chiếu, nên điểm kiểm chứng không còn độc lập hoàn toàn ở các khung này.' : '');
  const nCopies = (d.copies || []).length;
  const facts = d.ok ? [
    `Gộp từ <b>${d.selected.length}</b> bài`,
    `<b>${c.boxes}</b> hộp · ${c.tracks} vật`,
    `<b class="cg-need" data-need-count>—</b> cần giảng viên xem`,
    nCopies ? `<b class="cg-copy">${nCopies}</b> cặp bài chép nhau` : '',
    g ? `cảnh bẫy <b>${g.frames.length}</b> khung${g.source === 'demo' ? ' (DEMO)' : ''}, loại <b>${(d.ranking || []).filter(r => r.gold != null && r.gold < g.min).length}</b> bài` : '',
    v ? `kiểm chứng <b class="score ${scoreTone(v.score_100)}">${v.score_100}/100</b>` : '',
  ].filter(Boolean).map(t => `<span>${t}</span>`).join('<span class="cg-sep">·</span>') : '';
  const detail = d.ok ? `
        <details class="cg-more">
          <summary>Số liệu chi tiết${v ? ' và kiểm chứng phương pháp' : ''}</summary>
          <div class="stat-strip" style="--n:4;">
            <div class="stat"><div class="k">Đáp án</div><div class="v">${c.boxes} hộp</div><div class="s">${c.tracks} vật thể theo dõi · mỗi vật cần ≥ ${d.need_votes} phiếu</div></div>
            <div class="stat"><div class="k">Độ tin cậy</div><div class="v"><span class="cg-dot hi"></span>${c.high} <span class="cg-dot md"></span>${c.medium} <span class="cg-dot lo"></span>${c.low}</div><div class="s">cao · vừa · thấp</div></div>
            <div class="stat"><div class="k">Vật cần giảng viên xem</div><div class="v" style="color:var(--warn);" data-need-count>—</div><div class="s">sau khi tự duyệt; danh sách ở bước 3</div></div>
            <div class="stat"><div class="k">Soi lỗi lần cuối</div><div class="v">${c.final_flags} cờ</div><div class="s">trên đáp án đã gộp</div></div>
          </div>
          ${v ? `<div class="cg-proof">
            <div class="cg-proof-h">${ico('shield','ico-sm')}Kiểm chứng phương pháp <span class="hint">${d.check_source === 'reference' ? 'bộ này không có đáp án, Studio so thử với nhãn tham chiếu cất riêng (kiem_chung/); nhãn này không dùng khi gộp' : 'bộ đề này có sẵn đáp án thật nên Studio so thử; đáp án thật không dùng khi gộp'}</span></div>
            <div class="cg-proof-row">
              <div><b class="score ${scoreTone(v.score_100)}">${v.score_100}/100</b><small>đáp án đồng thuận so với đáp án thật</small></div>
              <div><b>${pct(v.precision)} · ${pct(v.recall)}</b><small>độ chính xác · độ phủ</small></div>
              <div><b>${v.best_single}/100</b><small>bài tốt nhất đơn lẻ</small></div>
              <div><b>${v.rank_corr ?? '—'}</b><small>thứ hạng không cần đáp án khớp thứ hạng thật (1 = khớp hoàn toàn)</small></div>
            </div>
          </div>` : ''}
        </details>` : noticeHtml('warn', esc(d.error));
  wrap.innerHTML = `
    <div class="panel cg-box">
      <div class="panel-head">
        <h3>${ico('check','head-ico')}Kết quả gộp</h3><span class="sub">${esc(scene)}</span>
        <span class="spacer"></span>
        ${d.ok ? `<a class="btn sm" href="${esc(d.consensus_zip_url)}" download>${ico('download','ico-sm')}${d.demo ? 'DEMO' : 'Bản gộp'} (.zip)</a>
        <a class="btn sm" href="${esc(d.report_url)}" download>${ico('download','ico-sm')}Báo cáo (.json)</a>` : ''}
      </div>
      <div class="panel-body">
        ${facts ? `<p class="cg-facts">${facts}</p>` : ''}
        ${demoLine ? `<p class="cg-demo">${demoLine}</p>` : ''}
        ${goldLine ? `<p class="cg-demo">${goldLine}</p>` : ''}
        ${detail}
        <details class="cg-more"${d.ok ? '' : ' open'}>
          <summary>Bảng điểm ${(d.ranking || []).length} người vẽ <span class="hint">không cần đáp án: 50% hợp lý vật lý + 50% đồng ý với người khác</span></summary>
          ${copies ? noticeHtml('warn', 'Phát hiện bài chép nhau, chỉ giữ một bài khi gộp:<br>' + copies) : ''}
          <div class="tbl-frame"><table class="cg-table"><thead><tr>
            <th class="num">Hạng</th><th>Người vẽ</th><th class="num" title="Phần trăm hộp không vi phạm quy luật vật lý">Hợp lý vật lý</th>
            <th class="num" title="Phần trăm vật thể mà bài này và các bài khác cùng vẽ">Đồng ý với người khác</th><th class="num">Tổng</th>
            ${g ? `<th class="num" title="Điểm trên ${g.frames.length} khung bẫy đã biết đáp án (${g.boxes} hộp); dưới ${g.min} thì không được gộp">Cảnh bẫy</th>` : ''}<th>Lỗi vật lý</th><th>Trạng thái</th>${v ? '<th class="num" title="Chỉ để kiểm chứng: điểm khi chấm với đáp án thật">Điểm thật</th>' : ''}
          </tr></thead><tbody>${rows}</tbody></table></div>
        </details>
      </div>
    </div>`;
  wrap.firstElementChild?.classList.add('fade-in');
}

/* Hành trình 3D. Dữ liệu chấm chỉ chuyển tới khung cùng nguồn của lần mở hiện tại. */
function driveButton(id, label = 'Mô phỏng 3D', fid, issue){
  if(!id || CURRENT_ROLE !== 'teacher') return '';
  const jump = fid ? `data-drive-frame="${esc(fid)}" data-drive-issue="${esc(JSON.stringify(issue || null))}" title="Mở mô phỏng 3D tại ${esc(fid)}"` : '';
  return `<button type="button" class="btn sm soft drive-launch teacher-only" data-drive-id="${esc(id)}" ${jump} onclick="event.stopPropagation(); openDrive(this.dataset.driveId, this.dataset.driveFrame, JSON.parse(this.dataset.driveIssue || 'null'), this)">${ico('play','ico-sm')}${esc(label)}</button>`;
}
const drivePanel = document.getElementById('drivePanel');
const driveTab = document.getElementById('driveTab');
const viewerClassic = document.getElementById('viewerClassic');
let driveRequest = null, diffRequestSeq = 0, returnButton = null;
function setDriveView(on){
  drivePanel.hidden = !on;
  viewerClassic.hidden = on || !vData?.frames?.length;
  document.getElementById('driveMax').hidden = !on;
  for(const btn of [driveTab,document.getElementById('bevTab')]){
    const selected = (btn === driveTab) === on;
    btn.classList.toggle('active', selected);
    btn.setAttribute('aria-pressed', String(selected));
  }
}
function closeDrive(redraw = true){
  ++diffRequestSeq;
  driveRequest?.abort();
  driveRequest = null;
  if(drivePanel.hidden) return;
  if(document.fullscreenElement === drivePanel) document.exitFullscreen().catch(() => {});
  drivePanel.querySelector('iframe')?.remove();
  setDriveView(false);
  if(redraw){
    if(vData?.frames?.length) drawViewer();
    else if(document.getElementById('t-viewer').classList.contains('active')) loadScene();
  }
}
function resetViewer(){
  closeDrive(false);
  if(ACTIVE_DIFF?.kind === 'consensus'){
    const scene = document.getElementById('vScene');
    scene.disabled = false;
    scene.replaceChildren(...(getActivePack() ? packScenes(getActivePack()) : []).map(s => new Option(s,s)));
    document.getElementById('driveGrade').textContent = 'Về chấm bài';
    returnButton = null;
  }
  if(vPlaying) toggleVPlay();
  ++vLoadSeq;
  vData = null; ACTIVE_DIFF = null; vFocus = null; vIdx = 0;
  driveTab.disabled = true;
  viewerClassic.hidden = true;
  document.getElementById('diffBanner').style.display = 'none';
  document.getElementById('diffHintBanner').style.display = 'none';
  renderIssuePanel();
}
function backToGrade(){
  if(ACTIVE_DIFF?.kind === 'consensus' || returnButton?.closest('#t-consensus')){
    const trigger = returnButton;
    openTab('t-consensus');
    document.getElementById('reviewQueue').scrollIntoView({block:'start'});
    if(trigger?.isConnected) trigger.focus({preventScroll:true});
    return;
  }
  const pane = returnButton?.closest('.pane');
  openTab(pane?.id || 't-grade');
  if(returnButton?.isConnected) returnButton.focus();
}
function driveFromViewer(){
  if(!drivePanel.hidden || driveTab.disabled) return;
  const fid = vData?.frames?.[vIdx]?.id;
  const focus = vFocus?.frame === fid ? ACTIVE_DIFF?.issues?.[vFocus.gi] : null;
  openDrive(ACTIVE_DIFF?.id, vIdx || focus ? fid : undefined, focus);
}
window.addEventListener('pagehide', () => closeDrive(false));

function driveStep(n, text){
  const overlay = document.getElementById('driveOverlay');
  overlay.dataset.state = 'load';
  overlay.classList.remove('leaving');
  overlay.style.setProperty('--dl-p', Math.min(100, n * 25) + '%');
  overlay.querySelectorAll('.dl-steps li').forEach((li, i) => li.className = i + 1 < n ? 'done' : (i + 1 === n ? 'now' : ''));
  document.getElementById('driveStatus').textContent = text;
}
async function openDrive(id, fid, issue, trigger){
  if(CURRENT_ROLE !== 'teacher') return;
  // Bảng đồng thuận có trình xem 3D riêng, không nhảy sang Soi 3D chấm bài.
  const body = id ? {id} : {pack_id:ACTIVE_PACK_ID, scene_id:document.getElementById('vScene').value};
  if(!id && !body.scene_id) return;
  if(trigger && !trigger.closest('#t-viewer')) returnButton = trigger;
  const back = document.getElementById('driveGrade');
  if(back) back.textContent = returnButton?.closest('#t-consensus') ? 'Về đáp án đồng thuận' : 'Về chấm bài';
  if(id && (ACTIVE_DIFF?.id !== id || !vData?.frames?.length)) resetViewer();
  else closeDrive(false);
  if(vPlaying) toggleVPlay();
  openTab('t-viewer', true);
  setDriveView(true);
  document.getElementById('driveTools').scrollIntoView({block:'start'});
  driveRequest = new AbortController();
  const {signal} = driveRequest;
  const live = () => !signal.aborted && !drivePanel.hidden && CURRENT_ROLE === 'teacher';
  const overlay = document.getElementById('driveOverlay'), status = document.getElementById('driveStatus');
  overlay.hidden = false;
  driveStep(1, 'Đang tải kết quả chấm và hành trình xe…');
  const fail = message => {
    if(!live()) return;
    driveRequest.abort();
    drivePanel.querySelector('iframe')?.remove();
    overlay.hidden = false;
    overlay.classList.remove('leaving');
    overlay.dataset.state = 'err';
    status.textContent = message || 'Không thể mở mô phỏng 3D. Hãy thử chấm lại bài.';
    document.getElementById('driveClose').focus();
  };
  const timer = setTimeout(() => fail('Mô phỏng 3D tải quá lâu. Hãy quay lại và thử lại.'), 90000);
  signal.addEventListener('abort', () => clearTimeout(timer), {once:true});
  try {
    const res = await fetch('/api/drive', {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body), signal
    });
    let d = await res.json();
    if(!live()) return;
    if(d.need_cvat) d = await cvatPost('/api/cvat/drive', body);
    if(!live()) return;
    if(!d.ok || !d.drive){ fail(d.error); return; }
    if(issue?.linked){
      const row = d.drive.frames.find(f => f.id === fid)?.issues.find(e =>
        e.track === issue.track && e.kinds.includes(issue.kind));
      if(!row){ fail('Không tìm thấy lỗi trong khung được liên kết.'); return; }
      issue = {...row, kinds:[issue.kind]};
    }
    if(id && ACTIVE_DIFF?.id !== id){
      const diff = await (await fetch('/api/diff?id=' + encodeURIComponent(id), {signal})).json();
      if(!live()) return;
      if(!diff.ok || (diff.ref_label !== 'Teacher GT' && diff.kind !== 'consensus') || !selectDiff(diff)){ fail(diff.error || 'Không tìm thấy cảnh của bài chấm.'); return; }
      driveStep(2, 'Đang nạp camera và khung hình LiDAR…');
      await loadScene(fid, {driveSignal:signal});
      if(!live()) return;
    }
    if(!vData?.frames?.length){ fail('Không thể tải cảnh của bài chấm.'); return; }
    if(fid){
      const target = vData.frames.findIndex(f => f.id === fid);
      if(target < 0){ fail('Không tìm thấy khung hình được chọn.'); return; }
      vIdx = target;
      const issues = ACTIVE_DIFF?.issues || [];
      const gi = issue ? issues.findIndex(it => it.frame === fid && (issue.kinds
        ? it.ref_idx === issue.ref_idx && it.cmp_idx === issue.cmp_idx && it.kinds[0] === issue.kinds[0]
        : it.label === issue.gt_label && it.track === issue.gt_track && (it.track != null ||
          (Math.abs(it.iou_3d - issue.iou_3d) < .001 && Math.abs(it.yaw_err_deg - issue.yaw_err_deg) < .1)))) : -1;
      vFocus = gi < 0 ? null : {gi,frame:fid,ref_idx:issues[gi].ref_idx,cmp_idx:issues[gi].cmp_idx};
      document.getElementById('vSlider').value = vIdx;
      renderIssuePanel();
    }
    document.getElementById('driveTools').scrollIntoView({block:'start'});
    const frame = document.createElement('iframe');
    frame.id = 'driveFrame';
    frame.title = 'Mô phỏng 3D';
    frame.allowFullscreen = true;
    frame.src = '/ui/drive/index.html?v=20261216-ux51';
    driveStep(3, 'Đang dựng cảnh 3D…');
    frame.classList.add('warming');
    window.addEventListener('message', e => {
      if(!live() || e.origin !== location.origin || e.source !== frame.contentWindow) return;
      if(e.data?.type === 'm43-close') closeDrive();
      else if(e.data?.type === 'm43-position'){
        const i = vData?.frames?.findIndex(f => f.id === e.data.frame);
        if(i >= 0){
          vIdx = i;
          const gi = e.data.issue ? ACTIVE_DIFF?.issues?.findIndex(it => it.frame === e.data.frame &&
            it.ref_idx === e.data.issue.ref_idx && it.cmp_idx === e.data.issue.cmp_idx && it.kinds.includes(e.data.issue.kind)) : -1;
          vFocus = gi >= 0 ? {gi, frame:e.data.frame, ref_idx:e.data.issue.ref_idx, cmp_idx:e.data.issue.cmp_idx} : null;
          document.getElementById('vSlider').value = i;
          _issueKey = '';
        }
      }
      else if(e.data?.type === 'm43-error') fail(e.data.error);
      else if(e.data?.type === 'm43-ready'){
        clearTimeout(timer);
        driveStep(4, 'Sẵn sàng');
        frame.classList.remove('warming');
        overlay.classList.add('leaving');               // mờ dần thay vì biến mất đột ngột
        setTimeout(() => { if(overlay.classList.contains('leaving')){ overlay.hidden = true; overlay.classList.remove('leaving'); } }, 320);
        frame.focus();
      }
    }, {signal});
    frame.addEventListener('load', () => {
      if(!live()) return;
      try {
        if(!frame.contentDocument?.querySelector('script')){ fail('Không tải được trình xem 3D.'); return; }
        frame.contentWindow.postMessage({type:'m43-drive', drive:d.drive, frame:fid, issue:issue || undefined}, location.origin);
      } catch(_){ fail('Không chuyển được dữ liệu cho trình xem 3D.'); }
    }, {once:true, signal});
    drivePanel.appendChild(frame);
  } catch(_){ fail('Không tải được mô phỏng 3D. Kiểm tra kết nối tới BoxCoach3D và thử lại.'); }
}

// A local bookmark carries only the stored comparison ID and an optional focus.
// openDrive performs the same access check as the grade report button.
function openLinkedDrive(){
  if(CURRENT_ROLE !== 'teacher') return false;
  const match = /^#drive\/([0-9a-f]{32})(?:\/(frame_\d+)(?:\/(miss|fp|pos|yaw|class|bottom|idsw)\/(\d+))?)?$/.exec(location.hash);
  if(!match) return false;
  const [,id,frame,kind,track] = match;
  openDrive(id, frame, kind ? {linked:true,kind,track:Number(track)} : null);
  return true;
}
window.addEventListener('hashchange', openLinkedDrive);

/* --- SECTION 5: LIVE 6-CAM VIEWER & VISUAL DIFF --- */
function resetAllCamZoom(){ camResetAll(); }   // tên cũ còn được gọi ở bản HTML trước
async function openVisualDiff(diffId, jumpFrameId){
  closeDrive();
  const seq = ++diffRequestSeq;
  let d;
  try {
    const res = await fetch(`/api/diff?id=${encodeURIComponent(diffId)}`);
    d = await res.json();
  } catch(_){ d = {ok:false}; }
  if(seq !== diffRequestSeq) return;
  if(!d.ok){ await m43Alert({title: 'Không tải được Visual Diff', message: d.error || 'Dữ liệu Visual Diff không còn trên máy chủ. Hãy chấm lại bài để tạo lại.', tone: 'warn'}); return; }
  if(!selectDiff(d)){ toast('Không tìm thấy bộ đề hoặc cảnh đã chấm.', 'warn'); return; }
  openTab('t-viewer', true);
  await loadScene(jumpFrameId);
}

function setReviewScene(d){
  const scene = document.getElementById('vScene');
  scene.replaceChildren(new Option((d.demo?'DEMO · ':'Duyệt · ')+d.scene_id, d.scene_id));
  scene.disabled = true;
  document.getElementById('driveGrade').textContent = 'Về phê duyệt';
}
function selectDiff(d){
  if(d.kind === 'consensus'){
    if(CURRENT_ROLE !== 'teacher' || !STATUS?.work_packs?.some(p =>
      p.id === d.pack_id && p.student_zips.includes(d.scene_id + '_student.zip'))) return false;
    ACTIVE_DIFF = d; vFocus = null; ISSUE_FILTER = 'all'; ISSUE_ONLY_FRAME = false; _issueKey = ''; issueLimit = 300;
    setReviewScene(d);
    reviewSelectDiff(d.id);
    syncViewerAccess();
    return true;
  }
  const pack = ALL_PACKS.find(p => p.id === d.pack_id);
  if(!pack || !packScenes(pack).includes(d.scene_id)) return false;
  ACTIVE_DIFF = d; vFocus = null; ISSUE_FILTER = 'all'; ISSUE_ONLY_FRAME = false; _issueKey = ''; issueLimit = 300;
  if(d.pack_id && d.pack_id !== ACTIVE_PACK_ID){
    ACTIVE_PACK_ID = d.pack_id;
    populatePackSelectors();
  }
  document.getElementById('vScene').value = d.scene_id;
  syncViewerAccess();
  return true;
}

function clearVisualDiff(){
  if(ACTIVE_DIFF?.kind === 'consensus'){ resetViewer(); openTab('t-consensus'); return; }
  closeDrive(false);
  returnButton = null;
  ACTIVE_DIFF = null; vFocus = null;
  renderIssuePanel();
  document.getElementById('diffBanner').style.display = 'none';
  drawViewer();
}

async function loadScene(jumpFrameId, {driveSignal, replay = !drivePanel.hidden} = {}){
  if(!driveSignal) closeDrive(false);
  if(vPlaying) toggleVPlay();
  const sid = document.getElementById('vScene').value;
  if(!sid){ resetViewer(); setViewerNotice('Chưa có scene để soi trong bộ đề đang chọn.'); return; }
  const sourcePack = ACTIVE_DIFF?.kind === 'consensus' ? ACTIVE_DIFF.pack_id : ACTIVE_PACK_ID;
  if(ACTIVE_DIFF && (ACTIVE_DIFF.scene_id !== sid || ACTIVE_DIFF.pack_id !== sourcePack)){
    ACTIVE_DIFF = null; vFocus = null;
  }
  if(!syncViewerAccess()) return;
  const mySeq = ++vLoadSeq;
  driveTab.disabled = true;
  vData = null; viewerClassic.hidden = true;
  document.getElementById('diffBanner').style.display = 'none';
  document.getElementById('diffHintBanner').style.display = 'none';
  document.getElementById('issuePanel').style.display = 'none';
  _issueKey = '';
  vSelTrack = null;
  document.getElementById('vFrameText').textContent = `Đang tải ${sid}…`;
  document.getElementById('vBoxInfo')._html = '';
  document.getElementById('vBoxInfo').textContent = 'Bấm một hộp trên BEV để xem thông số và làm nổi bật trên camera.';
  let d;
  try {
    const res = await fetch(`/api/scene?pack=${encodeURIComponent(sourcePack)}&id=${encodeURIComponent(sid)}`, {signal:driveSignal});
    d = await res.json();
  } catch(e){ d = {error: 'Không tải được scene: ' + e}; }
  if(mySeq !== vLoadSeq || driveSignal?.aborted || sid !== document.getElementById('vScene').value) return;
  vData = d;
  if(vData.error){ document.getElementById('vBoxInfo').innerHTML = noticeHtml('err', esc(vData.error)); document.getElementById('vFrameText').textContent = 'Lỗi tải scene'; setViewerNotice('Không tải được scene: ' + vData.error); return; }
  setViewerNotice('');
  vIdx = 0;
  if(jumpFrameId){
    const found = vData.frames.findIndex(f => f.id === jumpFrameId);
    if(found >= 0) vIdx = found;
  }
  document.getElementById('vSlider').max = Math.max(0, vData.frames.length - 1);
  document.getElementById('vSlider').value = vIdx;
  viewerClassic.hidden = !drivePanel.hidden;
  drawViewer();
  if(!driveSignal && replay && !driveTab.disabled && document.getElementById('t-viewer').classList.contains('active')) openDrive(ACTIVE_DIFF?.id);
}

function vSet(i){ if(!vData) return; vIdx = Math.max(0, Math.min(vData.frames.length-1, i)); document.getElementById('vSlider').value = vIdx; drawViewer(); }
function vStep(d){
  if(!vData) return;
  vSet((vIdx + d + vData.frames.length) % vData.frames.length);
  if(!vPlaying && d > 0) vPrefetch((vIdx + 1) % vData.frames.length, 2);   // bấm "frame sau" lần tới không phải chờ ảnh
}
function toggleVPlay(){
  vPlaying = !vPlaying;
  const b = document.getElementById('vPlayBtn');
  b.innerHTML = ico(vPlaying ? 'pause' : 'play'); b.title = vPlaying ? 'Dừng' : 'Phát'; b.setAttribute('aria-label', b.title);
  vPlayTok++;
  if(vPlaying) vPlayLoop(vPlayTok);
  else { vSetBuffering(false); vPf.queue = []; }   // dừng: không tải trước thêm (ảnh đang tải dở vẫn hoàn tất)
}

/* ===== Phát frame mượt: tải trước ảnh + đổi frame đồng bộ =====
   · nuScenes keyframe cách nhau 0,5 s → 1× = 2 frame/giây (đổi được 0.5× / 1× / 2× / 4×)
   · Trong lúc chờ nhịp kế tiếp, tải & giải mã sẵn ảnh 6 camera của vài frame phía trước
     (tối đa VPF_MAX request cùng lúc để không dồn server)
   · Chỉ sang frame mới khi đủ ảnh của frame đó → 6 camera và BEV đổi cùng lúc, không ô nào trễ / bỏ frame.
     Mạng chậm thì phát chậm lại (hiện "Đang tải") thay vì giật. */
const VPF_MAX = 6, VPF_AHEAD = 4, VPF_TIMEOUT = 8000;
let vPlayTok = 0, vPlaySpeed = (() => { try { const v = +localStorage.getItem('m43_play_speed'); return [0.5, 1, 2, 4].includes(v) ? v : 1; } catch(_) { return 1; } })();
const vPf = { queue: [], active: 0, wait: {} };   // wait[url] = Promise (resolve khi ảnh tải + giải mã xong, kể cả lỗi)

function vFrameUrls(i){
  const fr = vData && vData.frames && vData.frames[i];
  return fr ? fr.cams.map(c => `${vData.img_base_url}/${fr.id}/${c}`) : [];
}
function vImgReady(url){ const im = IMG_CACHE[url]; return !!(im && im.complete && !vPf.wait[url]); }
function vPfPump(){
  while(vPf.active < VPF_MAX && vPf.queue.length){
    const url = vPf.queue.shift();
    if(IMG_CACHE[url]) continue;
    vPf.active++;
    const im = new Image(); im.decoding = 'async';
    let done;
    vPf.wait[url] = new Promise(r => done = r);
    const fin = () => { delete vPf.wait[url]; vPf.active--; done(); vPfPump(); };
    im.onload = () => { (im.decode ? im.decode() : Promise.resolve()).catch(() => {}).then(fin); };
    im.onerror = fin;
    IMG_CACHE[url] = im;
    im.src = url;
  }
}
// Đặt lại hàng đợi theo thứ tự ưu tiên (frame gần trước); ảnh đang tải dở vẫn được giữ
function vPrefetch(from, count){
  if(!vData || !vData.frames) return;
  const n = vData.frames.length, q = [];
  for(let k = 0; k < Math.min(count, n); k++) for(const u of vFrameUrls((from + k) % n)) if(!IMG_CACHE[u] && !q.includes(u)) q.push(u);
  vPf.queue = q;
  vPfPump();
}
function vFrameReady(i){ return vFrameUrls(i).every(vImgReady); }
function vWaitFrame(i){
  const ps = vFrameUrls(i).map(u => vPf.wait[u] || (IMG_CACHE[u] && !IMG_CACHE[u].complete
    ? new Promise(r => { IMG_CACHE[u].addEventListener('load', r, {once: true}); IMG_CACHE[u].addEventListener('error', r, {once: true}); })
    : null)).filter(Boolean);
  return Promise.race([Promise.all(ps), new Promise(r => setTimeout(r, VPF_TIMEOUT))]);
}
function vSetBuffering(on){
  const el = document.getElementById('vBuffer');
  if(el) el.hidden = !on;
}
function vSetSpeed(v){
  vPlaySpeed = [0.5, 1, 2, 4].includes(+v) ? +v : 1;
  try { localStorage.setItem('m43_play_speed', String(vPlaySpeed)); } catch(_) {}
  const sel = document.getElementById('vSpeed');
  if(sel && +sel.value !== vPlaySpeed) sel.value = String(vPlaySpeed);
}
const vSleep = ms => new Promise(r => setTimeout(r, ms));
async function vPlayLoop(tok){
  let last = performance.now();
  const live = () => vPlaying && tok === vPlayTok;
  while(live()){
    if(!vData || !vData.frames || vData.frames.length < 2){ toggleVPlay(); break; }
    const ref = vData, next = (vIdx + 1) % vData.frames.length;
    vPrefetch(next, VPF_AHEAD);
    await vSleep(Math.max(0, last + 500 / vPlaySpeed - performance.now()));
    if(!live()) break;
    if(vData !== ref){ last = performance.now(); continue; }   // vừa đổi scene: tính lại frame kế tiếp
    if(!vFrameReady(next)){
      const t = setTimeout(() => { if(live()) vSetBuffering(true); }, 150);
      await vWaitFrame(next);
      clearTimeout(t); vSetBuffering(false);
      if(!live()) break;
      if(vData !== ref){ last = performance.now(); continue; }
    }
    vSet(next);
    last = performance.now();
  }
}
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
  setBigIcon(cell);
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
  cell.addEventListener('pointerdown', () => {   // ô camera đang thao tác: viền nhấn màu
    document.querySelectorAll('#camGrid .cam-cell.active').forEach(c => { if(c !== cell) c.classList.remove('active'); });
    cell.classList.add('active');
  });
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
function setBigIcon(cell){
  const b = cell.querySelector('.cam-big');
  if(!b) return;
  const big = cell.classList.contains('big');
  b.innerHTML = `<svg viewBox="0 0 24 24">${IC[big ? 'shrink' : 'expand']}</svg>`;
  b.title = big ? 'Thu nhỏ ô này' : 'Mở rộng ô này';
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
    // Tên camera và mức zoom nằm ở thanh tiêu đề của ô (HTML), không vẽ đè lên ảnh
    const cell = canvas.closest('.cam-cell');
    const zEl = cell && cell.querySelector('.vp-zoom');
    if(zEl){ zEl.textContent = `${Math.round(v.s * 100)}%`; zEl.classList.toggle('on', v.s > 1.001); }
  };

  const ci = IMG_CACHE[imgUrl];
  if(ci && ci.complete && ci.naturalWidth) render(ci);
  else if(ci && ci.complete){ /* ảnh lỗi (404…): bỏ qua, giữ ảnh đang có thay vì để drawImage báo lỗi */ }
  else {
    // Ảnh có thể đang được tải trước (vPrefetch): chờ cùng một đối tượng, không tải lại;
    // khi ảnh về muộn mà ô đã sang frame khác thì không vẽ đè ảnh cũ lên
    let im = IMG_CACHE[imgUrl];
    if(!im){ im = new Image(); im.decoding = 'async'; im.src = imgUrl; IMG_CACHE[imgUrl] = im; }
    im.addEventListener('load', () => { if(canvas._args && canvas._args[0] === imgUrl) render(im); }, {once: true});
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
  idsw:   {label: 'ĐỔI ID',       color: '#fa8e67', hint: 'Một vật thể đã ghép bị đổi ID theo dõi'},
};

let issueLimit = 300;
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
  const total = Object.values(counts).reduce((sum, n) => sum + n, 0);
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
  const body = rows.slice(0, issueLimit).map(([gi, it]) => {
    const badges = it.kinds.map(k => `<span class="issue-badge" style="--c:${ISSUE_KINDS[k]?.color || '#94a3b8'}">${esc(ISSUE_KINDS[k]?.label || k)}</span>`).join('');
    const who = it.label ? `<strong>${esc(it.label)}</strong>${it.track !== null && it.track !== undefined && it.track >= 0 ? ` <span class="muted">#${esc(it.track)}</span>` : ''}` : '<span class="muted">—</span>';
    const sel = (vFocus && vFocus.gi === gi) ? ' selected' : '';
    const issue = ISSUE_FILTER === 'all' ? it : {...it, kinds:[ISSUE_FILTER]};
    const replay = ACTIVE_DIFF.ref_label === 'Teacher GT' || ACTIVE_DIFF.kind === 'consensus' ? driveButton(ACTIVE_DIFF.id,'3D',it.frame,issue) : '';
    return `<tr class="clickable${sel}" onclick="focusIssue(${gi})" title="Bấm để nhảy tới frame, chọn camera thấy rõ nhất và zoom vào box"><td><code>${esc(it.frame)}</code> ${replay}</td><td>${badges}</td><td style="white-space:nowrap;">${who}</td><td class="muted" style="font-size:11.5px;">${esc(it.detail || '')}</td></tr>`;
  }).join('');
  box.style.display = 'block';
  box.innerHTML = `
    <h3>Danh sách lỗi <span class="pill">${total} lượt lỗi · ${issues.length} dòng</span> <span class="hint" style="font-weight:400;">Bấm một dòng để phóng to hộp</span></h3>
    <div class="chip-row">${chips}
      <label class="check" style="font-size:12px;margin-left:auto;"><input type="checkbox" ${ISSUE_ONLY_FRAME ? 'checked' : ''} onchange="setIssueOnlyFrame(this.checked)" /> Chỉ frame này</label></div>
    <div class="issue-scroll"><table><thead><tr><th>Frame</th><th>Lỗi</th><th>Vật thể</th><th>Chi tiết</th></tr></thead><tbody>${body || '<tr><td colspan="4" class="muted">Không có lỗi nào khớp bộ lọc.</td></tr>'}</tbody></table></div>
    ${rows.length > issueLimit ? `<button type="button" class="btn sm" onclick="showMoreIssues()">Xem thêm · Đã hiện ${issueLimit}/${rows.length}</button>` : ''}`;
}
function showMoreIssues(){
  const before = document.querySelector('#issuePanel .issue-scroll').scrollTop;
  issueLimit += 300; _issueKey = ''; renderIssuePanel();
  document.querySelector('#issuePanel .issue-scroll').scrollTop = before;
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
  closeDrive(false);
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
  document.querySelectorAll('#camGrid .cam-cell').forEach(c => { c.classList.remove('big'); setBigIcon(c); });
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
      setBigIcon(cell);
      document.querySelectorAll('#camGrid canvas').forEach(camRedraw);
      cell.scrollIntoView({behavior: 'smooth', block: 'nearest'});
    }
  }
}

// Lưới BEV: ô 10 m rất mờ, trục qua xe, vòng 10–50 m có nhãn khoảng cách, xe ego có mũi chỉ hướng.
// Cùng tỉ lệ w2c (58 m = mép khung) nên vị trí hộp không đổi.
// Thanh frame: vị trí / frame ID / số hộp / số camera tách thành từng ô (lấy từ scene đang mở)
function renderViewerStats(fr){
  const n = vData.frames.length;
  const ft = document.getElementById('vFrameText');
  ft.innerHTML = `<span class="fs-item"><span class="fs-k">Khung</span><b>${vIdx}</b><span class="fs-of">/ ${n - 1}</span></span>`
    + `<span class="fs-item fs-id">${esc(fr.id)}</span>`
    + `<span class="fs-item"><b>${fr.boxes.length}</b><span class="fs-k">hộp</span></span>`
    + `<span class="fs-item"><b>${fr.cams.length}</b><span class="fs-k">camera</span></span>`;
  ft.title = `Khung ${vIdx} · ${fr.id} · ${fr.boxes.length} hộp · ${fr.cams.length} camera`;
  const cc = document.getElementById('vCamCount');
  if(cc) cc.textContent = `${fr.cams.length} viewport`;
  const sl = document.getElementById('vSlider');
  if(sl) sl.style.setProperty('--p', n > 1 ? `${(vIdx / (n - 1)) * 100}%` : '0%');
}

// Dải "Chưa có dữ liệu" (bộ đề không có scene / tải scene lỗi); rỗng = ẩn
function setViewerNotice(msg){
  const el = document.getElementById('vNotice');
  if(!el) return;
  el.style.display = msg ? 'flex' : 'none';
  const t = document.getElementById('vNoticeText');
  if(t) t.textContent = msg || '';
}

// Toàn màn hình cho khung camera hoặc BEV (Esc để thoát)
function vwFullscreen(id){
  const el = document.getElementById(id);
  if(!el) return;
  if(document.fullscreenElement){ document.exitFullscreen(); return; }
  if(el.requestFullscreen) el.requestFullscreen().catch(e => toast('Trình duyệt không cho bật toàn màn hình: ' + e.message, 'warn'));
}
document.addEventListener('fullscreenchange', () => {
  document.querySelectorAll('#camGrid canvas').forEach(camRedraw);
});

function drawViewer(){
  if(!vData || !vData.frames || !vData.frames.length) return;
  const fr = vData.frames[vIdx];
  const mode = document.getElementById('vColor').value;
  const show3D = document.getElementById('vProj3D').checked;
  const diffFrame = (ACTIVE_DIFF && ACTIVE_DIFF.frames) ? ACTIVE_DIFF.frames[fr.id] : null;

  const banner = document.getElementById('diffBanner');
  const hint = document.getElementById('diffHintBanner');
  const review = ACTIVE_DIFF?.kind === 'consensus';
  const canInspect = ACTIVE_DIFF
    ? (review || ACTIVE_DIFF.ref_label === 'Teacher GT') && ACTIVE_DIFF.pack_id === vData.pack_id &&
      ACTIVE_DIFF.scene_id === vData.scene_id && Object.values(ACTIVE_DIFF.frames || {}).some(f => f.ref?.length || f.cmp?.length)
    : vData.pack_id === ACTIVE_PACK_ID && getActivePack()?.teacher_zips.includes(vData.scene_id + '_teacher.zip')
      && vData.frames.some(f => f.boxes.length);
  driveTab.disabled = CURRENT_ROLE !== 'teacher' || !canInspect || vData.scene_id !== document.getElementById('vScene').value;
  if(ACTIVE_DIFF){
    banner.style.display = 'flex';
    if(hint) hint.style.display = 'none';
    document.getElementById('diffBannerText').innerHTML = `<strong style="color:var(--text);">${esc(/^visual diff/i.test(ACTIVE_DIFF.title) ? ACTIVE_DIFF.title : 'Visual Diff · ' + ACTIVE_DIFF.title)}</strong>
      <span class="legend" style="margin-left:12px;">
        <span><i class="dash" style="border-color:#34d399"></i>${esc(ACTIVE_DIFF.ref_label)}</span>
        <span><i style="border-color:#38bdf8"></i>Khớp</span>
        <span><i class="dash" style="border-color:#fbbf24"></i>Sót (không vẽ)</span>
        <span><i style="border-color:#f87171"></i>Sai lệch / mâu thuẫn / thừa</span>
      </span>`;
    if(review){
      const tag = ACTIVE_DIFF.demo ? 'DEMO' : 'Kiểm tra đáp án';
      document.getElementById('diffBannerText').textContent =
        tag+' · '+ACTIVE_DIFF.scene_id+' · '+ACTIVE_DIFF.ref_label+' / '+ACTIVE_DIFF.cmp_label;
    }
    renderIssuePanel();
  } else {
    banner.style.display = 'none';
    if(hint){
      hint.style.display = 'flex';
      const noKey = !getActivePack()?.teacher_zips.length;
      document.getElementById('diffHintTag').textContent = noKey ? 'Chưa có đáp án' : 'Đáp án chuẩn';
      document.getElementById('diffHintText').textContent = noKey
        ? 'Bộ này chỉ có dữ liệu (LiDAR + camera). Giao cho nhiều người vẽ trên CVAT, rồi dùng Tạo & duyệt đáp án để tạo đáp án; Mô phỏng 3D mở khi đã có hộp để duyệt.'
        : 'Đang xem đáp án của giảng viên. Chấm một bài để bật Visual Diff (hộp học viên chồng lên đáp án).';
    }
  }

  if(ACTIVE_DIFF) renderIssuePanel();
  renderViewerStats(fr);

  const cg = document.getElementById('camGrid');
  cg.classList.toggle('multi', fr.cams.length > 1);   // số cột do CSS quyết định theo bề rộng màn hình
  const cw = fr.cams.length > 1 ? 480 : 960;
  const ch = fr.cams.length > 1 ? 270 : 540;
  const K = fr.cams.length > 1 ? 3 : 1.5;   // backing store lớn hơn để zoom vẫn nét
  if(cg.dataset.cams !== fr.cams.join(',')){
    cg.dataset.cams = fr.cams.join(',');
    cg.innerHTML = fr.cams.map((c, idx) => `<div class="cam-cell" data-cam="${esc(c)}">
      <div class="vp-head"><span class="vp-name">${esc(c.replace(/\.jpg$/i, ''))}</span><span class="vp-zoom" title="Mức zoom">100%</span>
      <div class="cam-tools">
        <button class="cam-in" title="Phóng to" aria-label="Phóng to"><svg viewBox="0 0 24 24">${IC.plus}</svg></button><button class="cam-out" title="Thu nhỏ" aria-label="Thu nhỏ"><svg viewBox="0 0 24 24">${IC.minus}</svg></button>
        <button class="cam-fit" title="Về vừa khung (hoặc double-click)" aria-label="Về vừa khung"><svg viewBox="0 0 24 24">${IC.fit}</svg></button><button class="cam-big" title="Mở rộng ô này" aria-label="Mở rộng ô này"><svg viewBox="0 0 24 24">${IC.expand}</svg></button>
      </div></div>
      <div class="vp-body"><canvas id="camCv_${idx}" width="${cw*K}" height="${ch*K}" class="cam-img"></canvas></div></div>`).join('');
    fr.cams.forEach((c, idx) => {
      const cvCam = document.getElementById(`camCv_${idx}`);
      Object.assign(cvCam, {_cam: c, _cw: cw, _ch: ch, _k: K});
      camBindEvents(cvCam, cvCam.closest('.cam-cell'));
    });
  }
  fr.cams.forEach((c, idx) => {
    const cvCam = document.getElementById(`camCv_${idx}`);
    if(cvCam) drawCamWith3D(cvCam, `${vData.img_base_url}/${fr.id}/${c}`, c, fr, mode, show3D, diffFrame);
  });

  drawBev(fr, mode, diffFrame);
}

/* =====================================================================
   LiDAR BEV — 2 kiểu xem trên cùng dữ liệu hộp của frame:
   · 3D: phối cảnh nghiêng (kéo để xoay, cuộn để zoom, double-click về mặc định), cuboid đặc có bóng đổ
   · 2D: nhìn từ trên, hình học/tỉ lệ y như trước (w2c, 58 m tới mép)
   Màu nền/lưới/nhãn theo theme sáng/tối; màu class/track/Visual Diff giữ nguyên bảng cũ
   (theme sáng chỉ đậm nét hơn cho đủ tương phản). Không đổi dữ liệu hay cách chọn hộp.
   ===================================================================== */
const BEV_DEF = { az: 0, el: 48 * Math.PI / 180, zoom: 1.75 };
const BEV_VIEW = Object.assign({ mode: (() => { try { return localStorage.getItem('m43_bev_mode') === '2d' ? '2d' : '3d'; } catch(_) { return '3d'; } })() }, BEV_DEF);
let bevLast = null;          // frame/mode/diff của lần vẽ gần nhất (để xoay/zoom chỉ vẽ lại BEV)
let bevDrag = null, bevMoved = false, bevRaf = 0;

function bevPal(){
  const light = document.documentElement.getAttribute('data-theme') !== 'dark';
  return light ? {
    light, bg: '#EEF2F7', ground: 'rgba(255,255,255,0.75)', grid: 'rgba(15,23,42,0.07)', axis: 'rgba(15,23,42,0.22)',
    ring: 'rgba(37,99,235,0.30)', ringFaint: 'rgba(37,99,235,0.16)', ringLbl: '#475569', ringLblBg: 'rgba(255,255,255,0.92)',
    text: '#0F172A', chip: 'rgba(255,255,255,0.95)', chipLine: 'rgba(15,23,42,0.16)', sel: '#0F172A', ego: '#2563EB',
    egoBody: '#334155', shadow: 'rgba(15,23,42,0.18)', fog: 'rgba(238,242,247,', dim: 0.4,
  } : {
    light, bg: '#0A1220', ground: 'rgba(30,48,78,0.35)', grid: 'rgba(148,163,184,0.06)', axis: 'rgba(148,163,184,0.2)',
    ring: 'rgba(96,141,255,0.32)', ringFaint: 'rgba(96,141,255,0.16)', ringLbl: '#94A3B8', ringLblBg: 'rgba(7,12,22,0.85)',
    text: '#F1F5F9', chip: 'rgba(10,18,32,0.92)', chipLine: 'rgba(148,163,184,0.28)', sel: '#FFFFFF', ego: '#60A5FA',
    egoBody: '#CBD5E1', shadow: 'rgba(0,0,0,0.5)', fog: 'rgba(10,18,32,', dim: 0.45,
  };
}
// Màu nét trên nền sáng: cùng sắc độ nhưng đậm hơn (bảng COLORS / trackCol giữ nguyên cho camera & legend)
function bevInk(c, pal){
  if(!pal.light) return c;
  if(c.startsWith('hsl')) return c.replace(/62%\)$/, '40%)');
  const n = parseInt(c.slice(1), 16), k = 0.64;
  return `rgb(${Math.round((n >> 16) * k)},${Math.round((n >> 8 & 255) * k)},${Math.round((n & 255) * k)})`;
}

function drawBevGrid(ctx, W, H, pal){
  const cx = W / 2, cy = H / 2, pxm = (W / 2 - 22) / 58;
  ctx.save();
  ctx.lineWidth = 1;
  ctx.strokeStyle = pal.grid;
  ctx.beginPath();
  for(let m = 10; m * pxm < W / 2; m += 10){
    for(const sg of [-1, 1]){
      const x = cx + sg * m * pxm, y = cy + sg * m * pxm;
      ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.moveTo(0, y); ctx.lineTo(W, y);
    }
  }
  ctx.stroke();
  ctx.strokeStyle = pal.axis;
  ctx.setLineDash([4, 6]);
  ctx.beginPath(); ctx.moveTo(cx, 0); ctx.lineTo(cx, H); ctx.moveTo(0, cy); ctx.lineTo(W, cy); ctx.stroke();
  ctx.setLineDash([]);
  ctx.font = '11px Consolas'; ctx.textBaseline = 'middle';
  for(const r of [10, 20, 30, 40, 50]){
    const px = r * pxm;
    ctx.strokeStyle = r % 20 === 0 ? pal.ring : pal.ringFaint;
    ctx.beginPath(); ctx.arc(cx, cy, px, 0, Math.PI * 2); ctx.stroke();
    const t = `${r} m`, tw = ctx.measureText(t).width;
    ctx.fillStyle = pal.ringLblBg; ctx.fillRect(cx + px * 0.7071 + 2, cy - px * 0.7071 - 8, tw + 6, 16);
    ctx.fillStyle = pal.ringLbl; ctx.fillText(t, cx + px * 0.7071 + 5, cy - px * 0.7071);
  }
  ctx.textBaseline = 'alphabetic';
  // xe ego (giữ kích thước cũ 8×18) + tam giác chỉ hướng phía trước
  ctx.fillStyle = pal.egoBody; ctx.fillRect(cx - 4, cy - 9, 8, 18);
  ctx.fillStyle = pal.ego;
  ctx.beginPath(); ctx.moveTo(cx, cy - 17); ctx.lineTo(cx - 5, cy - 11); ctx.lineTo(cx + 5, cy - 11); ctx.closePath(); ctx.fill();
  ctx.restore();
}

// Chip nhãn trên canvas (nền theo theme, vạch màu class bên trái)
function bevChip(ctx, x, y, text, col, pal, strong){
  ctx.save();
  ctx.font = `${strong ? 'bold ' : ''}11px Consolas`;
  const tw = ctx.measureText(text).width, w = tw + 14, h = 17;
  let bx = Math.round(x - w / 2), by = Math.round(y - h - 4);
  ctx.fillStyle = pal.chip; ctx.strokeStyle = strong ? col : pal.chipLine; ctx.lineWidth = strong ? 1.5 : 1;
  ctx.beginPath(); ctx.roundRect ? ctx.roundRect(bx, by, w, h, 4) : ctx.rect(bx, by, w, h); ctx.fill(); ctx.stroke();
  ctx.fillStyle = col; ctx.fillRect(bx + 3, by + 4, 2.5, h - 8);
  ctx.fillStyle = pal.text; ctx.textBaseline = 'middle'; ctx.fillText(text, bx + 9, by + h / 2 + 0.5);
  ctx.restore();
}

function drawBev(fr, mode, diffFrame){
  if(fr === undefined){
    if(!bevLast || !vData || !vData.frames || !vData.frames[vIdx]) return;
    ({fr, mode, diffFrame} = bevLast);
  }
  bevLast = {fr, mode, diffFrame};
  const cv = document.getElementById('bev'), ctx = cv.getContext('2d'), W = cv.width, H = cv.height;
  const pal = bevPal();
  const showLabels = !!(document.getElementById('vLabels') || {}).checked;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = pal.bg; ctx.fillRect(0, 0, W, H);
  vRendered = [];
  const panel = document.getElementById('bevPanel');
  if(panel) panel.classList.toggle('is-3d', BEV_VIEW.mode === '3d');
  if(BEV_VIEW.mode === '3d') drawBev3D(ctx, W, H, pal, fr, mode, diffFrame, showLabels);
  else drawBev2D(ctx, W, H, pal, fr, mode, diffFrame, showLabels);
  renderBevLegend(fr, mode, diffFrame);
  renderBoxInfo(fr, diffFrame);
  bevSyncCompass();
}

function drawBev2D(ctx, W, H, pal, fr, mode, diffFrame, showLabels){
  drawBevGrid(ctx, W, H, pal);
  const scPx = (W/2-22)/58;
  if(diffFrame){
    const foc = (vFocus && vFocus.frame === fr.id) ? vFocus : null;
    diffFrame.ref.forEach((b, bi) => {
      const [cls,tid,x,y,z,l,w,h,rx,ry,rz,st] = b;
      const [cx,cy] = w2c(x,y,W,H);
      const bw = Math.max(6, l*scPx), bh = Math.max(4, w*scPx);
      const miss = (st === 'miss' || st === 'only_a');
      ctx.save(); ctx.translate(cx,cy); ctx.rotate(-rz);
      if(foc && foc.ref_idx === bi){ ctx.setLineDash([]); ctx.strokeStyle = pal.sel; ctx.lineWidth = 6; ctx.strokeRect(-bw/2-2,-bh/2-2,bw+4,bh+4); }
      ctx.setLineDash(miss ? [6,3] : [4,3]);
      ctx.strokeStyle = bevInk(miss ? '#fbbf24' : '#34d399', pal); ctx.lineWidth = miss ? 2.8 : 1.6; ctx.strokeRect(-bw/2,-bh/2,bw,bh);
      ctx.restore();
      if(miss) bevChip(ctx, cx, cy - 4, `SÓT ${cls}`, bevInk('#fbbf24', pal), pal, true);
    });
    diffFrame.cmp.forEach((b, bi) => {
      const [cls,tid,x,y,z,l,w,h,rx,ry,rz,st] = b;
      const [cx,cy] = w2c(x,y,W,H);
      const bw = Math.max(6, l*scPx), bh = Math.max(4, w*scPx);
      const bad = (st === 'err' || st === 'conflict' || st === 'fp' || st === 'only_b');
      const col = bevInk(bad ? '#f87171' : '#38bdf8', pal);
      ctx.save(); ctx.translate(cx,cy); ctx.rotate(-rz);
      if(foc && foc.cmp_idx === bi){ ctx.strokeStyle = pal.sel; ctx.lineWidth = 6; ctx.strokeRect(-bw/2-2,-bh/2-2,bw+4,bh+4); }
      ctx.fillStyle = col; ctx.globalAlpha = bad ? 0.35 : 0.18; ctx.fillRect(-bw/2,-bh/2,bw,bh);
      ctx.globalAlpha = 1; ctx.strokeStyle = col; ctx.lineWidth = bad ? 2.6 : 1.5; ctx.strokeRect(-bw/2,-bh/2,bw,bh);
      ctx.beginPath(); ctx.moveTo(0,0); ctx.lineTo(bw/2+6,0); ctx.stroke();
      ctx.restore();
      if(bad) bevChip(ctx, cx, cy - 4, st === 'fp' ? `THỪA ${cls}` : `!${cls}`, col, pal, true);
      vRendered.push({cx,cy,r:Math.max(12,Math.hypot(bw,bh)/2),b});
    });
    return;
  }

  if(document.getElementById('vTrails').checked){
    const tm = {};
    for(let f=Math.max(0,vIdx-8); f<=vIdx; f++) for(const b of vData.frames[f].boxes) (tm[b[1]] = tm[b[1]] || []).push([b[2],b[3],b[0]]);
    for(const [tid, pts] of Object.entries(tm)){
      if(pts.length < 2) continue;
      ctx.strokeStyle = bevInk(mode==='track' ? trackCol(+tid) : (COLORS[pts[0][2]] || '#38bdf8'), pal);
      ctx.globalAlpha = (+tid === vSelTrack) ? 0.95 : 0.35;
      ctx.lineWidth = (+tid === vSelTrack) ? 3 : 1.5;
      ctx.beginPath();
      pts.forEach((p,i)=>{ const [px,py]=w2c(p[0],p[1],W,H); if(i===0) ctx.moveTo(px,py); else ctx.lineTo(px,py); });
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }
  const labels = [];
  for(const b of fr.boxes){
    const [cls,tid,x,y,z,l,w,h,rx,ry,rz] = b;
    const [cx,cy] = w2c(x,y,W,H);
    const col = bevInk(mode==='track' ? trackCol(tid) : (COLORS[cls] || '#38bdf8'), pal);
    const sel = tid === vSelTrack;
    ctx.save(); ctx.translate(cx,cy); ctx.rotate(-rz);
    const bw = Math.max(6, l*scPx), bh = Math.max(4, w*scPx);
    ctx.fillStyle = col; ctx.globalAlpha = sel ? 0.45 : 0.22; ctx.fillRect(-bw/2,-bh/2,bw,bh);
    ctx.globalAlpha = 1; ctx.strokeStyle = sel ? pal.sel : col; ctx.lineWidth = sel ? 2.6 : 1.6; ctx.strokeRect(-bw/2,-bh/2,bw,bh);
    ctx.beginPath(); ctx.moveTo(0,0); ctx.lineTo(bw/2+6,0); ctx.stroke();
    ctx.restore();
    if(sel || showLabels || cls==='truck' || cls==='bus') labels.push([cx, cy - 4, `${cls}#${tid}`, col, sel]);
    vRendered.push({cx,cy,r:Math.max(12,Math.hypot(bw,bh)/2),b});
  }
  for(const L of labels) bevChip(ctx, L[0], L[1], L[2], L[3], pal, L[4]);
}

// ---- 3D phối cảnh ----
// Camera quay quanh tâm ego: az = góc xoay quanh trục z, el = góc nhìn xuống (90° = nhìn thẳng từ trên).
function bevProjector(W, H, gz){
  const {az, el, zoom} = BEV_VIEW;
  const D = 120, F = (W / 2 - 22) * D / 58 * zoom;
  const ca = Math.cos(az), sa = Math.sin(az), ce = Math.cos(el), se = Math.sin(el);
  const oy = H * (0.5 + 0.06 * ce);
  return (x, y, z) => {
    const x1 = x * ca - y * sa, y1 = x * sa + y * ca, pz = z - gz;
    const zc = y1 * ce - pz * se + D;
    if(zc < 4) return null;
    const yc = y1 * se + pz * ce;
    return [W / 2 + F * x1 / zc, oy - F * yc / zc, zc];
  };
}
function bevGroundZ(boxes){
  const zs = boxes.map(b => b[4] - b[7] / 2).filter(Number.isFinite).sort((a, b) => a - b);
  if(!zs.length) return -1.8;
  const m = zs[Math.floor(zs.length / 2)];
  return Math.max(-3, Math.min(0.5, m));
}
function bevCorners(b){
  const [cls, tid, x, y, z, l, w, h, rx, ry, rz] = b;
  const c = Math.cos(rz), s = Math.sin(rz), zb = z - h / 2, zt = z + h / 2;
  const fp = [[l/2, w/2], [l/2, -w/2], [-l/2, -w/2], [-l/2, w/2]].map(([lx, ly]) => [x + lx * c - ly * s, y + lx * s + ly * c]);
  return { fp, zb, zt, x, y, z, l };
}
function bevPath(ctx, pts){ ctx.beginPath(); pts.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])); ctx.closePath(); }
function bevHull(pts){
  const p = pts.map(q => [q[0], q[1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if(p.length < 3) return p;
  const cr = (o, a, b) => (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0]);
  const lo = [], up = [];
  for(const q of p){ while(lo.length >= 2 && cr(lo[lo.length-2], lo[lo.length-1], q) <= 0) lo.pop(); lo.push(q); }
  for(const q of p.slice().reverse()){ while(up.length >= 2 && cr(up[up.length-2], up[up.length-1], q) <= 0) up.pop(); up.push(q); }
  return lo.slice(0, -1).concat(up.slice(0, -1));
}
function bevInPoly(x, y, poly){
  let ins = false;
  for(let i = 0, j = poly.length - 1; i < poly.length; j = i++){
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if(((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi)) ins = !ins;
  }
  return ins;
}

// Vẽ một cuboid đặc: bóng đổ trên mặt đất, các mặt tô mờ (mặt trên sáng hơn), cạnh rõ, mặt trước + mũi tên hướng
function bevCuboid(ctx, P, gz, b, o){
  const k = bevCorners(b);
  const B = k.fp.map(q => P(q[0], q[1], k.zb)), T = k.fp.map(q => P(q[0], q[1], k.zt));
  if(B.some(v => !v) || T.some(v => !v)) return null;
  const G = k.fp.map(q => P(q[0], q[1], gz));
  ctx.save();
  ctx.globalAlpha = o.alpha;
  if(G.every(Boolean) && !o.wire){ ctx.fillStyle = o.pal.shadow; bevPath(ctx, G); ctx.fill(); }
  const faces = [
    {p: [B[0], B[1], T[1], T[0]], front: true}, {p: [B[1], B[2], T[2], T[1]]},
    {p: [B[2], B[3], T[3], T[2]]}, {p: [B[3], B[0], T[0], T[3]]}, {p: T, top: true},
  ].map(f => (f.d = f.p.reduce((s, v) => s + v[2], 0) / f.p.length, f)).sort((a, b) => b.d - a.d);
  if(!o.wire){
    ctx.fillStyle = o.col;
    for(const f of faces){
      ctx.globalAlpha = o.alpha * (f.top ? o.fill * 1.6 : f.front ? o.fill * 1.25 : o.fill);
      bevPath(ctx, f.p); ctx.fill();
    }
  }
  ctx.globalAlpha = o.alpha;
  const E = [[B[0],B[1]],[B[1],B[2]],[B[2],B[3]],[B[3],B[0]],[T[0],T[1]],[T[1],T[2]],[T[2],T[3]],[T[3],T[0]],[B[0],T[0]],[B[1],T[1]],[B[2],T[2]],[B[3],T[3]]];
  const edges = () => { ctx.beginPath(); for(const [a, c] of E){ ctx.moveTo(a[0], a[1]); ctx.lineTo(c[0], c[1]); } ctx.stroke(); };
  ctx.lineJoin = 'round'; ctx.lineCap = 'round';
  if(o.dash) ctx.setLineDash(o.dash);
  if(o.halo){ ctx.strokeStyle = o.pal.sel; ctx.lineWidth = o.lw + 4; ctx.globalAlpha = o.alpha * 0.9; edges(); ctx.globalAlpha = o.alpha; }
  if(o.glow){ ctx.shadowColor = o.col; ctx.shadowBlur = 14; }
  ctx.strokeStyle = o.col; ctx.lineWidth = o.lw; edges();
  ctx.shadowBlur = 0; ctx.setLineDash([]);
  // mặt trước: đường chéo mảnh + mũi tên hướng trên nắp hộp
  ctx.lineWidth = Math.max(1.2, o.lw * 0.8);
  ctx.beginPath(); ctx.moveTo(T[0][0], T[0][1]); ctx.lineTo(B[1][0], B[1][1]); ctx.moveTo(T[1][0], T[1][1]); ctx.lineTo(B[0][0], B[0][1]); ctx.stroke();
  const c0 = P(k.x, k.y, k.zt), hd = P(k.x + Math.cos(b[10]) * (k.l / 2 + 1.2), k.y + Math.sin(b[10]) * (k.l / 2 + 1.2), k.zt);
  if(c0 && hd){ ctx.beginPath(); ctx.moveTo(c0[0], c0[1]); ctx.lineTo(hd[0], hd[1]); ctx.stroke(); }
  ctx.restore();
  const top = P(k.x, k.y, k.zt + 0.2);
  const ctr = P(k.x, k.y, k.z);
  return { poly: bevHull(B.concat(T)), top, depth: ctr ? ctr[2] : (B[0][2] + T[2][2]) / 2 };
}

function drawBevGround3D(ctx, W, H, pal, P, gz){
  ctx.save();
  // mặt đất trong bán kính 58 m
  const disc = [];
  for(let i = 0; i <= 96; i++){ const a = i / 96 * Math.PI * 2, v = P(58 * Math.cos(a), 58 * Math.sin(a), gz); if(v) disc.push(v); }
  if(disc.length > 3){ ctx.fillStyle = pal.ground; bevPath(ctx, disc); ctx.fill(); }
  // lưới 10 m
  ctx.lineWidth = 1; ctx.strokeStyle = pal.grid;
  ctx.beginPath();
  for(let m = -60; m <= 60; m += 10){
    for(const horiz of [false, true]){
      let open = false;
      for(let t = -60; t <= 60; t += 4){
        const v = horiz ? P(t, m, gz) : P(m, t, gz);
        if(!v){ open = false; continue; }
        if(open) ctx.lineTo(v[0], v[1]); else { ctx.moveTo(v[0], v[1]); open = true; }
      }
    }
  }
  ctx.stroke();
  // trục ego
  ctx.strokeStyle = pal.axis; ctx.setLineDash([4, 6]);
  ctx.beginPath();
  for(const [a, c] of [[[-58, 0], [58, 0]], [[0, -58], [0, 58]]]){
    const p = P(a[0], a[1], gz), q = P(c[0], c[1], gz);
    if(p && q){ ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]); }
  }
  ctx.stroke(); ctx.setLineDash([]);
  // vòng khoảng cách
  ctx.font = '11px Consolas'; ctx.textBaseline = 'middle';
  for(const r of [10, 20, 30, 40, 50]){
    ctx.strokeStyle = r % 20 === 0 ? pal.ring : pal.ringFaint; ctx.lineWidth = r % 20 === 0 ? 1.3 : 1;
    ctx.beginPath(); let open = false;
    for(let i = 0; i <= 96; i++){
      const a = i / 96 * Math.PI * 2, v = P(r * Math.cos(a), r * Math.sin(a), gz);
      if(!v){ open = false; continue; }
      if(open) ctx.lineTo(v[0], v[1]); else { ctx.moveTo(v[0], v[1]); open = true; }
    }
    ctx.stroke();
    const lp = P(r * 0.7071, r * 0.7071, gz);
    if(lp){
      const t = `${r} m`, tw = ctx.measureText(t).width;
      ctx.fillStyle = pal.ringLblBg; ctx.fillRect(lp[0] + 2, lp[1] - 8, tw + 6, 16);
      ctx.fillStyle = pal.ringLbl; ctx.fillText(t, lp[0] + 5, lp[1]);
    }
  }
  ctx.textBaseline = 'alphabetic';
  ctx.restore();
}

function drawBevEgo3D(ctx, P, gz, pal){
  const ego = ['ego', 0, 0, 0, gz + 0.8, 4.4, 1.9, 1.6, 0, 0, Math.PI / 2];
  bevCuboid(ctx, P, gz, ego, { col: pal.ego, fill: 0.22, alpha: 1, lw: 1.6, pal });
  // tam giác chỉ hướng phía trước trên mặt đất
  const a = P(0, 6.2, gz), l = P(-1.3, 3.6, gz), r = P(1.3, 3.6, gz);
  if(a && l && r){ ctx.save(); ctx.fillStyle = pal.ego; ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(l[0], l[1]); ctx.lineTo(r[0], r[1]); ctx.closePath(); ctx.fill(); ctx.restore(); }
}

function drawBev3D(ctx, W, H, pal, fr, mode, diffFrame, showLabels){
  const allBoxes = diffFrame ? diffFrame.ref.concat(diffFrame.cmp) : fr.boxes;
  const gz = bevGroundZ(allBoxes);
  const P = bevProjector(W, H, gz);
  drawBevGround3D(ctx, W, H, pal, P, gz);

  // sương mờ ở phía xa (phía trên khung) cho cảm giác chiều sâu
  const fog = ctx.createLinearGradient(0, 0, 0, H * 0.42);
  fog.addColorStop(0, pal.fog + '0.9)'); fog.addColorStop(1, pal.fog + '0)');
  ctx.fillStyle = fog; ctx.fillRect(0, 0, W, H * 0.42);

  const items = [];   // {b, depth, draw opts}
  const labels = [];
  const foc = (diffFrame && vFocus && vFocus.frame === fr.id) ? vFocus : null;
  if(diffFrame){
    diffFrame.ref.forEach((b, bi) => {
      const st = b[11], miss = (st === 'miss' || st === 'only_a');
      items.push({ b, o: { col: bevInk(miss ? '#fbbf24' : '#34d399', pal), wire: true, dash: miss ? [6, 3] : [4, 3], lw: miss ? 2.6 : 1.4, fill: 0, alpha: 1, halo: !!(foc && foc.ref_idx === bi), pal },
        label: miss ? [`SÓT ${b[0]}`, true] : null });
    });
    diffFrame.cmp.forEach((b, bi) => {
      const st = b[11], bad = (st === 'err' || st === 'conflict' || st === 'fp' || st === 'only_b');
      items.push({ b, pick: true, o: { col: bevInk(bad ? '#f87171' : '#38bdf8', pal), fill: bad ? 0.2 : 0.1, lw: bad ? 2.4 : 1.4, alpha: 1, glow: bad && !pal.light, halo: !!(foc && foc.cmp_idx === bi), pal },
        label: bad ? [st === 'fp' ? `THỪA ${b[0]}` : `!${b[0]}`, true] : (showLabels ? [`${b[0]}#${b[1]}`, false] : null) });
    });
  } else {
    if(document.getElementById('vTrails').checked){
      const tm = {};
      for(let f = Math.max(0, vIdx - 8); f <= vIdx; f++) for(const b of vData.frames[f].boxes) (tm[b[1]] = tm[b[1]] || []).push([b[2], b[3], b[0]]);
      ctx.save(); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      for(const [tid, pts] of Object.entries(tm)){
        if(pts.length < 2) continue;
        ctx.strokeStyle = bevInk(mode === 'track' ? trackCol(+tid) : (COLORS[pts[0][2]] || '#38bdf8'), pal);
        ctx.globalAlpha = (+tid === vSelTrack) ? 0.95 : 0.4;
        ctx.lineWidth = (+tid === vSelTrack) ? 3 : 1.6;
        ctx.beginPath(); let open = false;
        for(const p of pts){ const v = P(p[0], p[1], gz + 0.02); if(!v){ open = false; continue; } if(open) ctx.lineTo(v[0], v[1]); else { ctx.moveTo(v[0], v[1]); open = true; } }
        ctx.stroke();
      }
      ctx.restore();
    }
    const anySel = vSelTrack !== null && fr.boxes.some(b => b[1] === vSelTrack);
    for(const b of fr.boxes){
      const [cls, tid] = b, sel = tid === vSelTrack;
      const col = bevInk(mode === 'track' ? trackCol(tid) : (COLORS[cls] || '#38bdf8'), pal);
      items.push({ b, pick: true, o: { col, fill: sel ? 0.3 : 0.16, lw: sel ? 2.4 : 1.4, alpha: anySel && !sel ? pal.dim + 0.3 : 1, glow: sel, halo: sel, pal },
        label: (sel || showLabels || cls === 'truck' || cls === 'bus') ? [`${cls}#${tid}`, sel] : null });
    }
  }
  // xa trước, gần sau (ego chen vào đúng độ sâu của nó)
  for(const it of items){ const c = P(it.b[2], it.b[3], it.b[4]); it.depth = c ? c[2] : -1; }
  const egoD = (P(0, 0, gz + 0.8) || [0, 0, 0])[2];
  items.push({ ego: true, depth: egoD });
  items.sort((a, b) => b.depth - a.depth);
  for(const it of items){
    if(it.ego){ drawBevEgo3D(ctx, P, gz, pal); continue; }
    if(it.depth < 0) continue;
    const r = bevCuboid(ctx, P, gz, it.b, it.o);
    if(!r) continue;
    if(it.label && r.top) labels.push([r.top[0], r.top[1], it.label[0], it.o.col, it.label[1]]);
    if(it.pick && r.top){
      const cx = r.poly.reduce((s, q) => s + q[0], 0) / r.poly.length, cy = r.poly.reduce((s, q) => s + q[1], 0) / r.poly.length;
      vRendered.push({ cx, cy, r: 10, b: it.b, poly: r.poly, depth: r.depth });
    }
  }
  for(const L of labels) bevChip(ctx, L[0], L[1], L[2], L[3], pal, L[4]);
}

// ---- Legend: màu class (kèm số hộp trong frame) / track / trạng thái Visual Diff ----
const CLASS_VI = {car: 'Ô tô', truck: 'Xe tải', bus: 'Xe buýt', pedestrian: 'Người đi bộ', motorcycle: 'Xe máy', bicycle: 'Xe đạp', trailer: 'Rơ moóc', barrier: 'Rào chắn', traffic_cone: 'Cọc giao thông'};
function renderBevLegend(fr, mode, diffFrame){
  const el = document.getElementById('vLegend');
  if(!el) return;
  let html;
  if(diffFrame){
    const n = (arr, f) => arr.filter(f).length;
    const miss = n(diffFrame.ref, b => b[11] === 'miss' || b[11] === 'only_a');
    const bad = n(diffFrame.cmp, b => ['err', 'conflict', 'fp', 'only_b'].includes(b[11]));
    const ok = diffFrame.cmp.length - bad;
    html = `<span class="lg-item"><i class="lg-dash" style="--c:var(--d-ref)"></i>${esc(ACTIVE_DIFF.ref_label || 'Đáp án')}</span>`
      + `<span class="lg-item"><i style="--c:var(--d-match)"></i>Khớp<b>${ok}</b></span>`
      + `<span class="lg-item"><i class="lg-dash" style="--c:var(--d-miss)"></i>Sót<b>${miss}</b></span>`
      + `<span class="lg-item"><i style="--c:var(--d-extra)"></i>Thừa / sai<b>${bad}</b></span>`;
  } else if(mode === 'track'){
    html = `<span class="lg-note">Mỗi vật (Track ID) một màu · ${new Set(fr.boxes.map(b => b[1])).size} vật trong khung</span>`;
  } else {
    const cnt = {};
    for(const b of fr.boxes) cnt[b[0]] = (cnt[b[0]] || 0) + 1;
    html = Object.entries(COLORS).map(([k, c]) => `<span class="lg-item${cnt[k] ? '' : ' zero'}"><i style="--c:${c}"></i>${esc(CLASS_VI[k] || k)}<b>${cnt[k] || 0}</b></span>`).join('');
  }
  if(el.innerHTML !== html) el.innerHTML = html;
  el.dataset.mode = diffFrame ? 'diff' : mode;
}

// ---- Thẻ hộp đang chọn: cập nhật theo frame hiện tại của track đã chọn ----
function renderBoxInfo(fr, diffFrame){
  const card = document.getElementById('bevInfoCard'), box = document.getElementById('vBoxInfo');
  if(!card || !box) return;
  if(vSelTrack === null){ card.hidden = true; return; }
  card.hidden = false;
  const list = diffFrame ? diffFrame.cmp : fr.boxes;
  const b = list.find(q => q[1] === vSelTrack);
  const seen = vData.frames.filter(f => f.boxes.some(q => q[1] === vSelTrack)).length;
  const close = `<button class="bi-close" onclick="bevClearSel()" title="Bỏ chọn" aria-label="Bỏ chọn hộp"><svg viewBox="0 0 24 24"><path d="M18 6 6 18M6 6l12 12"/></svg></button>`;
  if(!b){
    setHtml(box, `<div class="bi-head"><strong>Track</strong><span class="bi-tid">#${esc(vSelTrack)}</span>${close}</div><div class="bi-empty">Không có trong frame này · có mặt ${seen}/${vData.frames.length} frame</div>`);
    return;
  }
  const [cls, tid, x, y, z, l, w, h, rx, ry, rz] = b;
  const dist = Math.hypot(x, y);
  setHtml(box, `<div class="bi-head"><span class="cls-dot" style="background:${COLORS[cls] || '#38bdf8'}"></span><strong>${esc(cls)}</strong><span class="bi-tid">#${esc(tid)}</span>${close}</div>
    <div class="bi-kpis"><span><b>${dist.toFixed(1)}</b> m tới ego</span><span><b>${(rz * 180 / Math.PI).toFixed(1)}°</b> yaw</span><span><b>${seen}</b>/${vData.frames.length} frame</span></div>
    <dl class="bi-grid"><dt>Tâm</dt><dd><code>(${x}, ${y}, ${z}) m</code></dd>
    <dt>Kích thước</dt><dd><code>${l}×${w}×${h} m</code></dd>
    <dt>Euler</dt><dd><code>[${rx}, ${ry}, ${rz}]</code></dd></dl>`);
}
// Chỉ ghi DOM khi nội dung đổi (BEV vẽ lại liên tục lúc xoay)
function setHtml(el, html){ if(el._html !== html){ el._html = html; el.innerHTML = html; } }
function bevClearSel(){
  vSelTrack = null;
  drawViewer();
}

// ---- Điều khiển góc nhìn ----
function bevSetMode(m){
  BEV_VIEW.mode = m === '2d' ? '2d' : '3d';
  try { localStorage.setItem('m43_bev_mode', BEV_VIEW.mode); } catch(_) {}
  document.querySelectorAll('[data-bev-mode]').forEach(b => {
    const on = b.dataset.bevMode === BEV_VIEW.mode;
    b.classList.toggle('active', on); b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
  const t = document.getElementById('bevModeText');
  if(t) t.textContent = BEV_VIEW.mode === '3d' ? 'Phối cảnh 3D' : 'Nhìn từ trên · vòng 10 m';
  drawBev();
}
function bevView(op){
  if(op === 'reset') Object.assign(BEV_VIEW, BEV_DEF);
  else if(op === 'top'){ BEV_VIEW.el = 89 * Math.PI / 180; BEV_VIEW.az = 0; }
  else if(op === 'in') BEV_VIEW.zoom = Math.min(4, BEV_VIEW.zoom * 1.2);
  else if(op === 'out') BEV_VIEW.zoom = Math.max(0.6, BEV_VIEW.zoom / 1.2);
  else if(op === 'left') BEV_VIEW.az -= Math.PI / 4;
  else if(op === 'right') BEV_VIEW.az += Math.PI / 4;
  if(BEV_VIEW.mode !== '3d'){ bevSetMode('3d'); return; }
  drawBev();
}
function bevSyncCompass(){
  const c = document.getElementById('bevCompass');
  if(c) c.style.transform = `rotate(${-BEV_VIEW.az}rad)`;
  const z = document.getElementById('bevZoomText');
  if(z) z.textContent = `${Math.round(BEV_VIEW.zoom / BEV_DEF.zoom * 100)}%`;
}
function bevRequestDraw(){ if(!bevRaf) bevRaf = requestAnimationFrame(() => { bevRaf = 0; drawBev(); }); }

(function bindBev(){
  const cv = document.getElementById('bev');
  cv.addEventListener('pointerdown', e => {
    bevMoved = false;
    if(BEV_VIEW.mode !== '3d' || e.button !== 0) return;
    bevDrag = { x: e.clientX, y: e.clientY, az: BEV_VIEW.az, el: BEV_VIEW.el, id: e.pointerId };
  });
  cv.addEventListener('pointermove', e => {
    if(!bevDrag || e.pointerId !== bevDrag.id) return;
    const dx = e.clientX - bevDrag.x, dy = e.clientY - bevDrag.y;
    if(!bevMoved && Math.hypot(dx, dy) < 4) return;
    if(!bevMoved){ bevMoved = true; try { cv.setPointerCapture(e.pointerId); } catch(_) {} cv.classList.add('orbiting'); }
    BEV_VIEW.az = bevDrag.az + dx * 0.008;
    BEV_VIEW.el = Math.max(18 * Math.PI / 180, Math.min(89 * Math.PI / 180, bevDrag.el + dy * 0.006));
    bevRequestDraw();
  });
  const end = () => { bevDrag = null; cv.classList.remove('orbiting'); };
  cv.addEventListener('pointerup', end); cv.addEventListener('pointercancel', end);
  cv.addEventListener('wheel', e => {
    if(BEV_VIEW.mode !== '3d') return;
    e.preventDefault();
    const dy = Math.max(-300, Math.min(300, e.deltaY * (e.deltaMode === 1 ? 33 : 1)));
    BEV_VIEW.zoom = Math.max(0.6, Math.min(4, BEV_VIEW.zoom * Math.exp(-dy * 0.0015)));
    bevRequestDraw();
  }, { passive: false });
  cv.addEventListener('dblclick', () => { if(BEV_VIEW.mode === '3d'){ Object.assign(BEV_VIEW, BEV_DEF); drawBev(); } });
  cv.addEventListener('click', e => {
    if(bevMoved){ bevMoved = false; return; }   // vừa kéo xoay, không tính là bấm chọn
    const rect = cv.getBoundingClientRect();
    const mx = (e.clientX - rect.left) * (cv.width / rect.width);
    const my = (e.clientY - rect.top) * (cv.height / rect.height);
    let best = null, bd = Infinity;
    for(const it of vRendered){
      if(it.poly){
        const inside = bevInPoly(mx, my, it.poly);
        const d = inside ? it.depth : Infinity;     // 3D: hộp gần camera nhất dưới con trỏ
        if(d < bd){ best = it; bd = d; }
      } else {
        const d = Math.hypot(mx - it.cx, my - it.cy);
        if(d < it.r + 8 && d < bd){ best = it; bd = d; }
      }
    }
    if(!best && BEV_VIEW.mode === '3d'){   // hộp nhỏ ở xa: nhận cả khi bấm sát bên cạnh
      for(const it of vRendered){ const d = Math.hypot(mx - it.cx, my - it.cy); if(d < 16 && d < bd){ best = it; bd = d; } }
    }
    if(!best) return;
    vSelTrack = best.b[1];
    drawViewer();
  });
  bevSetMode(BEV_VIEW.mode);
})();

updateConnChip();
vSetSpeed(vPlaySpeed);
refreshStatus().then(() => { scanDataset(); restoreStudioState(); restoreUiState(); });


/* --- BÀN SO SÁNH ĐỒNG THUẬN: trình xem 3D riêng trong tab Đồng thuận, độc lập với Soi 3D chấm bài --- */
let consensusStep = 'build', consensusFrame = null, consensusReq = null, consensusShownId = '';
function setConsensusStep(step){
  consensusStep = step === 'inspect' ? 'inspect' : 'build';
  const inspect = consensusStep === 'inspect';
  document.getElementById('consensusBuildPane').hidden = false;
  document.getElementById('consensusInspectPane').hidden = false;
  // Hai chế độ: "gộp" (bước 1-2) chỉ hiện giao đề, thu bài, kết quả gộp; "duyệt" (bước 3-4) đưa thẻ từng vật lên đầu, ẩn phần nạp bài
  const sec = document.getElementById('t-consensus');
  sec.classList.toggle('cs-inspect', inspect);
  sec.classList.toggle('cs-build', !inspect);
  // chế độ duyệt: khối thẻ từng vật đứng trước khối gộp (đổi chỗ trong DOM để cuộn tới đúng vị trí ngay)
  const buildPane = document.getElementById('consensusBuildPane'), inspPane = document.getElementById('consensusInspectPane');
  if(inspect && buildPane.nextElementSibling !== null && buildPane.compareDocumentPosition(inspPane) & Node.DOCUMENT_POSITION_FOLLOWING) buildPane.before(inspPane);
  if(!inspect && inspPane.compareDocumentPosition(buildPane) & Node.DOCUMENT_POSITION_FOLLOWING) buildPane.after(inspPane);
  document.querySelectorAll('#consensusSubtabs [data-step]').forEach(b => b.classList.toggle('active', b.dataset.step === consensusStep));
  const title = document.getElementById('consensusHeroTitle');
  if(title) title.textContent = 'Tạo & duyệt đáp án';
}
/* Bấm bước trên thanh quy trình: 1-2 về chế độ gộp, 3-4 sang chế độ duyệt (mở lần gộp nếu chưa mở) */
function consensusGo(n){
  // đợi bố cục đổi chế độ xong mới cuộn, nếu không sẽ cuộn tới vị trí cũ
  const go = id => setTimeout(() => document.getElementById(id)?.scrollIntoView({block:'start'}), 120);
  if(n <= 2){
    setConsensusStep('build');
    if(n === 1){ const lw = document.getElementById('labelWork'); if(lw && !lw.open) lw.open = true; go('reviewSource'); }
    else go('cgUpload');
    return;
  }
  const cards = document.getElementById('consensusCards');
  if(cards.hidden || !cards.childElementCount){ const open = document.getElementById('reviewOpen'); if(open){ open.click(); return; } }
  setConsensusStep('inspect');
  if(n === 4) setTimeout(() => (document.querySelector('.vc-final') || cards).scrollIntoView({block:'center'}), 120);
  else go(cards.hidden ? 'consensusInspectPane' : 'consensusCards');
}
function consensusStageMsg(text, state = 'load'){
  const overlay = document.getElementById('consensusOverlay');
  overlay.hidden = false; overlay.classList.remove('leaving');
  overlay.dataset.state = state;
  document.getElementById('consensusStageMsg').textContent = text;
  document.getElementById('btnConsGoBuild').hidden = state !== 'idle';
}
async function openConsensusInspector(id, fid, issue){
  if(CURRENT_ROLE !== 'teacher' || !id) return;
  // Bàn so sánh không còn khung 3D: mở cảnh ở tab Soi 3D.
  if(!document.getElementById('consensusStage')) return openDrive(id, fid, issue);
  if(document.getElementById('t-consensus').classList.contains('active')) setConsensusStep('inspect');
  else openTab('t-review');
  window.reviewSelectDiff?.(id);
  markConsensusPill(id);
  document.getElementById('consensusCompareDeck').scrollIntoView({block:'start'});
  consensusReq?.abort();
  consensusReq = new AbortController();
  const {signal} = consensusReq;
  consensusStageMsg('Đang tải lớp so sánh…');
  try {
    const d = await (await fetch('/api/drive', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({id}), signal})).json();
    if(signal.aborted) return;
    if(!d.ok || !d.drive){ consensusStageMsg(d.error || 'Không mở được lớp so sánh này.', 'err'); return; }
    const drive = {...d.drive, embeddedConsensus:true};
    consensusShownId = id;
    // Đã có trình xem: đổi lớp tại chỗ, không nạp lại iframe (giữ góc nhìn, không giật).
    if(consensusFrame?.isConnected && consensusFrame.dataset.ready === '1'){
      consensusFrame.contentWindow.postMessage({type:'m43-drive-switch', drive, frame:fid, issue:issue || undefined}, location.origin);
      return;
    }
    consensusFrame?.remove();
    const frame = document.createElement('iframe');
    frame.id = 'consensusFrame'; frame.title = 'Bàn so sánh đồng thuận 3D'; frame.allowFullscreen = true;
    frame.src = '/ui/drive/index.html?v=20261216-ux51';
    frame.addEventListener('load', () => {
      if(signal.aborted) return;
      try { frame.contentWindow.postMessage({type:'m43-drive', drive, frame:fid, issue:issue || undefined}, location.origin); }
      catch(_){ consensusStageMsg('Không chuyển được dữ liệu cho trình xem 3D.', 'err'); }
    }, {once:true});
    consensusFrame = frame;
    document.getElementById('consensusStage').appendChild(frame);
  } catch(err){
    if(!signal.aborted) consensusStageMsg('Không tải được lớp so sánh. Kiểm tra kết nối tới BoxCoach3D.', 'err');
  }
}
window.addEventListener('message', e => {
  if(!consensusFrame || e.origin !== location.origin || e.source !== consensusFrame.contentWindow) return;
  const type = e.data?.type;
  if(type === 'm43-ready'){
    consensusFrame.dataset.ready = '1';
    const overlay = document.getElementById('consensusOverlay');
    overlay.classList.add('leaving');
    setTimeout(() => { if(overlay.classList.contains('leaving')){ overlay.hidden = true; overlay.classList.remove('leaving'); } }, 320);
    const preset = document.querySelector('.cc-preset.active')?.dataset.preset;
    if(preset && preset !== '3d') setConsensusPreset(preset);
  }
  else if(type === 'm43-error'){ consensusFrame.remove(); consensusFrame = null; consensusStageMsg(e.data.error || 'Không dựng được cảnh 3D.', 'err'); }
  else if(type === 'm43-close' && document.fullscreenElement) document.exitFullscreen().catch(() => {});
});
function setConsensusPreset(p){
  document.querySelectorAll('.cc-preset').forEach(b => b.classList.toggle('active', b.dataset.preset === p));
  consensusFrame?.contentWindow?.postMessage({type:'m43-consensus-preset',
    viewMode: p === 'lidar' ? 'lidar' : 'inspect', camMode: p === 'bev' ? 'top' : 'overview'}, location.origin);
}
function markConsensusPill(id){
  document.querySelectorAll('#consensusPills .cc-pill').forEach(b => {
    const on = b.dataset.id === id;
    b.classList.toggle('active', on); b.setAttribute('aria-selected', on ? 'true' : 'false');
  });
}
// review.js gọi sau mỗi lần dựng hàng đợi: targets = [[diffId, nhãn]], scenes = [[recordId, cảnh, nhãn, đang chọn]].
function renderConsensusPills(targets, scenes){
  const pills = document.getElementById('consensusPills');
  if(!pills) return;
  pills.replaceChildren(...targets.map(([id, text]) => {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'cc-pill'; b.dataset.id = id; b.textContent = text;
    b.setAttribute('role', 'tab');
    b.onclick = () => openConsensusInspector(id);
    return b;
  }));
  document.getElementById('consensusTargetsRow').hidden = !targets.length;
  const scenePills = document.getElementById('consensusScenePills');
  scenePills.replaceChildren(...scenes.map(([rid, sceneId, text, on]) => {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'cc-pill' + (on ? ' active' : ''); b.textContent = text; b.title = sceneId;
    b.onclick = () => window.reviewFocusRecordId?.(rid);
    return b;
  }));
  markConsensusPill(consensusShownId);
  if(!targets.some(([id]) => id === consensusShownId)){
    consensusShownId = '';
    consensusFrame?.remove(); consensusFrame = null;
    consensusStageMsg(targets.length ? 'Chọn một lớp ở trên để đối chiếu trên cảnh 3D.' : 'Chọn một bản đồng thuận hoặc bấm "Tạo đáp án đồng thuận" để bắt đầu đối chiếu.', 'idle');
    document.getElementById('btnConsGoBuild').hidden = !!targets.length;
  }
}
Object.assign(window, {openConsensusInspector, setConsensusPreset, renderConsensusPills, setConsensusStep});
