/* Duyệt đáp án đồng thuận theo từng vật (không cần 3D).
   - Tự duyệt vật mà đa số người vẽ khớp nhau (và bỏ qua hộp chỉ 1 người vẽ), rút ngẫu nhiên một phần để kiểm.
   - Mỗi vật duyệt một lần cho cả cảnh; người duyệt sửa được hộp đáp án tại chỗ (kéo, xoay, gõ số, lấy theo người).
   - Có chỗ sửa thì lưu thành bản chờ duyệt mới rồi phê duyệt như cũ. Máy không tự gán nhãn. */
(() => {
  const el = id => document.getElementById(id);
  const PALETTE = ['#2563eb', '#16a34a', '#d97706', '#db2777', '#7c3aed', '#0891b2', '#65a30d', '#dc2626'];
  const EDIT_COLOR = '#facc15';
  const LEVEL = {low: ['Lệch nhiều', 'red'], minority: ['Ít người vẽ', 'purple'], medium: ['Lệch vừa', 'amber'], high: ['Khớp', 'ok']};
  const LABEL = {car: 'Ô tô', truck: 'Xe tải', bus: 'Xe buýt', pedestrian: 'Người đi bộ', motorcycle: 'Xe máy', bicycle: 'Xe đạp',
    trailer: 'Rơ-moóc', construction_vehicle: 'Xe công trình', barrier: 'Rào chắn', traffic_cone: 'Cọc giao thông'};
  // Ngưỡng hiển thị "lệch" trong bảng so (mét / độ)
  const TOL = {L: 0.3, W: 0.2, H: 0.2, pos: 0.4, z: 0.25, yaw: 10};
  const AUTO_DEFAULT = {on: true, pos: 0.3, size: 10, yaw: 10, aql: true};
  let auto = {...AUTO_DEFAULT};
  try { Object.assign(auto, JSON.parse(localStorage.getItem('m43_auto_review') || '{}')); } catch(_) {}
  let data = null, reviewId = '', cur = 0, showAll = false, showAuto = false, busy = false, seq = 0, colors = {};
  let editing = null, curKey = null, drawQueued = false;
  const batch = {label: '', issue: '', who: '', take: '', open: false};   // bộ lọc + duyệt hàng loạt
  const fitCache = new Map();   // key -> {pts, frames}: điểm LiDAR gom nhiều khung, giữ lại sau khi lưu   // curKey: giữ đúng vật đang xem khi danh sách đổi thứ tự   // {key, L, W, H, du, dv, dz, dyaw, label}
  const images = new Map();

  const name = c => (LABEL[c.label] || c.label) + (c.kind === 'consensus' ? ' #' + c.track : '');
  const decisionOf = c => data?.decisions?.[c.key];
  const editOf = c => data?.edits?.[c.key];
  function img(url){
    if(!images.has(url)){
      const im = new Image(); im.src = url;
      images.set(url, im.decode().then(() => im).catch(() => null));
      if(images.size > 60) images.delete(images.keys().next().value);
    }
    return images.get(url);
  }

  /* --- hộp đáp án hiệu lực (sau sửa tay) trong hệ của vật --- */
  function baseBox(c){ return c.cons ? {du:0, dv:0, dz:0, dyaw:0, L:c.cons.L, W:c.cons.W, H:c.cons.H, label:c.label} : null; }
  // Vật ít người vẽ đã thêm vào đáp án: hộp của người được chọn, cộng độ dời/xoay theo hướng hộp đó
  function addBox(c, e){
    const d = c.drawn.find(x => x.who === e.who && !x.missing);
    if(!d) return null;
    const [ou, ov, oz, oy] = e.off || [0,0,0,0], cs = Math.cos(d.dyaw), sn = Math.sin(d.dyaw);
    return {du: d.du + ou*cs - ov*sn, dv: d.dv + ou*sn + ov*cs, dz: d.dz + oz, dyaw: d.dyaw + oy,
      L: e.size?.[0] ?? d.L, W: e.size?.[1] ?? d.W, H: e.size?.[2] ?? d.H, label: e.label || d.label};
  }
  function effBox(c){
    const b = baseBox(c), e = editOf(c);
    if(!b) return e?.op === 'add' ? addBox(c, e) : null;
    if(!e || e.op !== 'set') return b;
    const [du, dv, dz, dyaw] = e.off || [0,0,0,0];
    return {du, dv, dz, dyaw, L: e.size?.[0] ?? b.L, W: e.size?.[1] ?? b.W, H: e.size?.[2] ?? b.H, label: e.label || b.label};
  }
  // Hộp người vẽ d so với hộp mốc r (cả hai trong hệ của vật)
  function rel(d, r){
    const x = d.du - r.du, y = d.dv - r.dv, cs = Math.cos(-r.dyaw), sn = Math.sin(-r.dyaw);
    return {du: x*cs - y*sn, dv: x*sn + y*cs, dz: d.dz - r.dz, dyaw: ((d.dyaw - r.dyaw + Math.PI) % (2*Math.PI) + 2*Math.PI) % (2*Math.PI) - Math.PI};
  }
  /* So một người với đáp án: các điểm lệch (rỗng = khớp) */
  function diffs(d, c){
    if(d.missing) return [{k: 'miss', t: 'Không vẽ'}];
    const r = effBox(c);
    if(!r) return [];
    const o = rel(d, r), out = [];
    const dl = d.L - r.L, dw = d.W - r.W, dh = d.H - r.H;
    const yaw = Math.abs(o.dyaw) * 180 / Math.PI, pos = Math.hypot(o.du, o.dv);
    if(yaw > TOL.yaw) out.push({k: 'yaw', t: yaw > 150 ? 'Ngược đầu xe' : `Lệch hướng ${Math.round(yaw)}°`});
    if(Math.abs(dl) > TOL.L) out.push({k: 'L', t: `${dl > 0 ? 'Dài' : 'Ngắn'} hơn ${Math.abs(dl).toFixed(2)} m`});
    if(Math.abs(dw) > TOL.W) out.push({k: 'W', t: `${dw > 0 ? 'Rộng' : 'Hẹp'} hơn ${Math.abs(dw).toFixed(2)} m`});
    if(Math.abs(dh) > TOL.H) out.push({k: 'H', t: `${dh > 0 ? 'Cao' : 'Thấp'} hơn ${Math.abs(dh).toFixed(2)} m`});
    if(pos > TOL.pos) out.push({k: 'pos', t: `Tâm lệch ${pos.toFixed(2)} m`});
    if(Math.abs(o.dz) > TOL.z) out.push({k: 'z', t: `Đáy ${o.dz > 0 ? 'cao' : 'thấp'} hơn ${Math.round(Math.abs(o.dz) * 100)} cm`});
    if(d.label !== r.label) out.push({k: 'cls', t: `Gán là ${LABEL[d.label] || d.label}`});
    return out;
  }
  const shownPeople = c => c.drawn.filter(d => !d.missing && (showAll || !c.cons || diffs(d, c).length));

  /* --- tự duyệt + kiểm ngẫu nhiên --- */
  function hash(s){ let h = 2166136261; for(let i = 0; i < s.length; i++){ h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return (h >>> 0) % 1000 / 10; }
  function ptsInside(c){
    if(!c.cons) return 0;
    const L = c.cons.L * 50, W = c.cons.W * 50, H = c.cons.H * 50;
    return c.pts.filter(p => Math.abs(p[0]) < L && Math.abs(p[1]) < W && Math.abs(p[2]) < H).length;
  }
  // Lý do tự duyệt, hoặc '' nếu cần người xem
  function autoReason(c){
    if(!auto.on || editOf(c)) return '';
    // Chỉ đếm phiếu của các bài ĐƯỢC GỘP: bài chép (trùng hệt bài gốc) và bài điểm thấp không được tính là
    // một người đồng ý độc lập, nếu không bài chép sẽ tự "bỏ phiếu" cho bài nó chép.
    const pool = c.drawn.some(d => d.selected) ? c.drawn.filter(d => d.selected) : c.drawn;
    const n = pool.length, need = Math.floor(n / 2) + 1;
    if(c.kind === 'minority'){
      const has = pool.filter(d => !d.missing).length;
      if(n < 3 || has > 1) return '';
      return has ? `Chỉ 1/${n} bài được gộp có vật này, các bài khác đều không thấy` : 'Chỉ bài không được gộp có vật này';
    }
    if(c.level === 'low') return '';
    // không camera nào nhìn rõ vật ở bất kỳ khung nào: loại vật chưa kiểm được bằng ảnh, giảng viên phải xem
    if(c.lidar_only) return '';
    const agree = pool.filter(d => !d.missing && d.label === c.label && Math.hypot(d.du, d.dv) < auto.pos &&
      Math.abs(d.dyaw) * 180 / Math.PI < auto.yaw &&
      ['L','W','H'].every(k => Math.abs(d[k] - c.cons[k]) / c.cons[k] * 100 < auto.size)).length;
    if(agree < need) return '';
    if(ptsInside(c) < 5) return '';
    return `${agree}/${n} người khớp nhau trong ngưỡng, hộp có ${ptsInside(c)} điểm LiDAR`;
  }
  /* Nghiệm thu lô tự duyệt theo ISO 2859-1, lấy mẫu một lần, kiểm tra thường, mức kiểm tra chung II, AQL 2,5.
     Lô = các vật đủ điều kiện tự duyệt. Cỡ lô -> cỡ mẫu n và số lỗi được chấp nhận Ac (Re = Ac + 1).
     Lô nhỏ (≤ 25 vật) dùng phương án n = 5, Ac = 0 theo mũi tên của bảng; lô nhỏ hơn 5 thì kiểm hết. */
  const AQL_PLAN = [[25, 'C', 5, 0], [50, 'D', 8, 0], [90, 'E', 13, 1], [150, 'F', 20, 1], [280, 'G', 32, 2],
    [500, 'H', 50, 3], [1200, 'J', 80, 5], [3200, 'K', 125, 7], [Infinity, 'L', 200, 10]];
  function aqlPlan(lot){
    const [, letter, n, ac] = AQL_PLAN.find(r => lot <= r[0]);
    return {lot, letter, n: Math.min(n, lot), ac, re: ac + 1};
  }
  let sampleMemo = {key: '', set: new Set(), plan: aqlPlan(0)};
  function sampling(){
    const key = reviewId + JSON.stringify(auto) + (data?.cards || []).length;
    if(sampleMemo.key === key) return sampleMemo;
    const lot = (data?.cards || []).filter(c => autoReasonRaw(c));
    const plan = aqlPlan(lot.length);
    // Mẫu ngẫu nhiên nhưng cố định theo lần gộp: n vật có mã băm nhỏ nhất
    const pick = auto.aql ? lot.slice().sort((a, b) => hash(reviewId + a.key) - hash(reviewId + b.key) || (a.key < b.key ? -1 : 1)).slice(0, plan.n) : [];
    sampleMemo = {key, set: new Set(pick.map(c => c.key)), plan: auto.aql ? plan : {...plan, n: 0}};
    return sampleMemo;
  }
  const isSample = c => sampling().set.has(c.key);
  // Số mẫu bị đánh "cần sửa" hoặc phải sửa tay >= Re: lô không đạt, tự duyệt mất tin cậy, đưa hết về duyệt tay
  function sampleDefects(){ return (data?.cards || []).filter(c => isSample(c) && (decisionOf(c)?.status === 'fix' || editOf(c))).length; }
  function autoBroken(){ const {plan} = sampling(); return plan.n > 0 && sampleDefects() >= plan.re; }
  function autoReasonRaw(c){ const e = data.edits; data.edits = {}; const r = autoReason(c); data.edits = e; return r; }
  const kept = c => !!decisionOf(c)?.kept && !editOf(c);
  function bucket(){
    const broken = autoBroken(), need = [], autos = [], keep = [];
    for(const c of data.cards){
      const r = broken ? '' : autoReason(c);
      if(kept(c)) keep.push(c);
      else if(r && !isSample(c)) autos.push(c); else need.push(c);
    }
    return {need, autos, kept: keep, broken};
  }
  /* --- lọc theo loại vật / kiểu lệch / người vẽ (cũng là nhóm để duyệt hàng loạt) --- */
  const filtering = () => !!(batch.label || batch.issue || batch.who);
  function matches(c){
    if(batch.label && c.label !== batch.label) return false;
    if(batch.issue === 'minority') return c.kind === 'minority' && (!batch.who || c.drawn.some(d => d.who === batch.who && !d.missing));
    const ppl = c.drawn.filter(d => !batch.who || d.who === batch.who);
    if(batch.issue) return c.kind === 'consensus' && ppl.some(d => diffs(d, c).some(x => x.k === batch.issue));
    if(batch.who) return c.kind === 'minority' ? ppl.some(d => !d.missing) : ppl.some(d => diffs(d, c).length);
    return true;
  }
  const filtered = list => filtering() ? list.filter(matches) : list;
  const order = () => { const b = bucket(); return filtered(showAuto ? [...b.need, ...b.autos, ...b.kept] : b.need); };

  async function renderConsensusCards(rec){
    const host = el('consensusCards');
    if(!host) return;
    const id = rec?.result?.overview_id ? rec.id : '';
    if(!id){ host.hidden = true; data = null; reviewId = ''; return; }
    host.hidden = false;
    if(id === reviewId && data) return paint();
    reviewId = id; data = null; cur = 0; showAuto = false; editing = null; curKey = null;
    const my = ++seq;
    host.innerHTML = `<div class="skel" role="status" aria-live="polite"><i></i><i></i><div class="skel-row"><i></i><i></i></div><small>Đang dựng thẻ từng vật…</small></div>`;
    try {
      const d = await (await fetch('/api/consensus/cards?review=' + encodeURIComponent(id))).json();
      if(my !== seq) return;
      if(!d.ok) throw new Error(d.error || 'Không dựng được thẻ.');
      data = d;
      colors = Object.fromEntries(d.people.map((p, i) => [p.name, PALETTE[i % PALETTE.length]]));
      const first = order().findIndex(c => !decisionOf(c) && !editOf(c));
      cur = first < 0 ? 0 : first;
      paint();
    } catch(err){
      if(my === seq) host.innerHTML = noticeHtml('err', esc(err.message));
    }
  }

  const reviewed = c => !!(decisionOf(c) || editOf(c));
  function paint(){
    const host = el('consensusCards');
    const {need, autos, kept: keep, broken} = bucket();
    const list = filtered(showAuto ? [...need, ...autos, ...keep] : need);
    const shownNeed = filtered(need).length;
    if(curKey){ const i = list.findIndex(x => x.key === curKey); if(i >= 0) cur = i; }
    cur = Math.max(0, Math.min(cur, list.length - 1));
    const c = list[cur];
    curKey = c?.key || null;
    const seen = need.filter(reviewed).length;
    // Một con số duy nhất cho "cần xem" ở mọi khung của trang
    document.querySelectorAll('[data-need-count]').forEach(n => { n.textContent = `${need.length} vật`; });
    const fixes = data.cards.filter(x => decisionOf(x)?.status === 'fix' && !editOf(x));
    const samples = need.filter(x => !broken && autoReason(x) && isSample(x));
    const {plan} = sampling(), defects = sampleDefects(), checked = samples.filter(reviewed).length;
    const aqlLine = !auto.on || !auto.aql || !plan.n ? '' : broken
      ? ''
      : checked < samples.length
        ? ` Nghiệm thu AQL 2,5: kiểm ${plan.n}/${plan.lot} vật mẫu, đạt nếu ≤ ${plan.ac} mẫu phải sửa (đã xem ${checked}/${samples.length}, ${defects} phải sửa).`
        : ` <b class="vc-okt">Lô tự duyệt đạt AQL 2,5:</b> ${defects}/${plan.n} mẫu phải sửa, ngưỡng ${plan.ac}.`;
    host.innerHTML = `
      <div class="vc-auto">
        <div class="vc-auto-sum">${auto.on && !broken
          ? `<b>${autos.length}</b> vật tự duyệt (mọi người khớp nhau, hoặc chỉ 1 người vẽ).${keep.length ? ` <b>${keep.length}</b> vật giữ "Đạt" từ lần duyệt trước vì không đổi.` : ''} Còn <b>${need.length}</b> vật cần xem, trong đó ${samples.length} vật là mẫu nghiệm thu.${aqlLine}`
          : broken ? `<b class="vc-fix">Lô tự duyệt không đạt AQL 2,5:</b> ${defects}/${plan.n} mẫu phải sửa (cho phép ${plan.ac}), nên mọi vật phải duyệt tay.`
          : `Tự duyệt đang tắt: mọi vật phải duyệt tay.`}</div>
        <details class="vc-auto-cfg"><summary>Ngưỡng tự duyệt</summary>
          <label><input type="checkbox" id="vcAutoOn"${auto.on ? ' checked' : ''}/> Bật tự duyệt</label>
          <label>Tâm lệch dưới <input type="number" id="vcAutoPos" min="0.05" max="1" step="0.05" value="${auto.pos}"/> m</label>
          <label>Kích thước lệch dưới <input type="number" id="vcAutoSize" min="2" max="30" step="1" value="${auto.size}"/> %</label>
          <label>Hướng lệch dưới <input type="number" id="vcAutoYaw" min="2" max="30" step="1" value="${auto.yaw}"/> °</label>
          <label title="ISO 2859-1, lấy mẫu một lần, kiểm tra thường, mức II. Cỡ mẫu theo số vật tự duyệt."><input type="checkbox" id="vcAutoSample"${auto.aql ? ' checked' : ''}/> Nghiệm thu lô theo AQL 2,5 (mẫu ${plan.n}/${plan.lot}, chữ mã ${plan.letter})</label>
        </details>
        ${batchHtml(need)}
      </div>
      <div class="vc-main">
        <aside class="vc-list" aria-label="Danh sách vật">
          <div class="vc-list-head"><b>${seen}/${need.length}</b> vật cần xem đã duyệt${data.demo ? ' <span class="pill warn">DEMO</span>' : ''}
            ${filtering() ? `<small class="vc-filter-on">Đang lọc: ${shownNeed}/${need.length} vật cần xem</small>` : ''}
            <div class="vc-bar"><i style="width:${need.length ? 100 * seen / need.length : 100}%"></i></div></div>
          <div class="vc-rows" role="listbox">${list.map((x, i) => rowHtml(x, i, !need.includes(x))).join('')}</div>
          ${autos.length + keep.length ? `<button type="button" class="vc-toggle-high" id="vcAutoList">${showAuto ? 'Ẩn' : 'Xem'} ${autos.length + keep.length} vật ${keep.length ? (autos.length ? 'tự duyệt / giữ từ lần trước' : 'giữ từ lần trước') : 'tự duyệt'}</button>` : ''}
        </aside>
        <section class="vc-detail">${c ? detailHtml(c, list.length, !need.includes(c)) : `<div class="muted vc-empty">${filtering() ? 'Không có vật nào khớp bộ lọc.' : 'Không còn vật nào cần xem.'}</div>`}</section>
      </div>
      ${finalHtml(need.length, seen, fixes)}`;
    host.querySelectorAll('.vc-row').forEach(r => r.onclick = () => { cur = +r.dataset.i; curKey = null; editing = null; paint(); });
    bindBatch(need);
    if(el('vcAutoList')) el('vcAutoList').onclick = () => { showAuto = !showAuto; paint(); };
    const cfg = {vcAutoOn: 'on', vcAutoPos: 'pos', vcAutoSize: 'size', vcAutoYaw: 'yaw', vcAutoSample: 'aql'};
    for(const [id, k] of Object.entries(cfg)) el(id).onchange = e => {
      auto[k] = k === 'on' || k === 'aql' ? e.target.checked : Math.max(0, Number(e.target.value) || 0);
      try { localStorage.setItem('m43_auto_review', JSON.stringify(auto)); } catch(_) {}
      const open = host.querySelector('.vc-auto-cfg').open;
      paint(); host.querySelector('.vc-auto-cfg').open = open;
    };
    const act = host.querySelector('.vc-rows .active');
    if(act){ const box = act.parentElement; box.scrollTop = Math.max(0, act.offsetTop - box.offsetTop - box.clientHeight / 2); }
    if(c) bindDetail(c);
    bindFinal(fixes);
  }

  /* Gộp lại sau khi trả lại: cho biết lần trước quyết định gì và vật có đổi không */
  function prevHtml(c, dec){
    const p = data.carry?.[c.key];
    if(!p) return '';
    if(dec?.kept) return `<div class="vc-prev">↺ Giữ "Đạt" từ lần duyệt trước vì hộp đáp án không đổi. Bấm Hoàn tác để xem lại.</div>`;
    if(p.status === 'fix') return `<div class="vc-prev fix">↺ <b>Lần trước cần sửa:</b> ${esc(p.note)} · ${p.same
      ? 'Hộp đáp án <b>chưa thay đổi</b> so với lần trước.' : 'Hộp đáp án <b>đã thay đổi</b> sau khi người vẽ sửa.'}</div>`;
    if(p.status === 'ok' && !p.same) return `<div class="vc-prev">↺ Lần trước "Đạt", nay hộp đáp án đã thay đổi nên cần xem lại.</div>`;
    return '';
  }

  /* --- Lọc & duyệt hàng loạt: chọn một nhóm vật theo loại / kiểu lệch / người vẽ rồi áp một quyết định --- */
  const ISSUES = [['yaw', 'Lệch hướng, ngược đầu'], ['L', 'Dài / ngắn'], ['W', 'Rộng / hẹp'], ['H', 'Cao / thấp'],
    ['pos', 'Tâm lệch'], ['z', 'Đáy lệch'], ['cls', 'Sai loại'], ['miss', 'Có người không vẽ'], ['minority', 'Ít người vẽ']];
  const batchTargets = need => filtered(need).filter(c => !reviewed(c));
  function takeEdit(c, who){
    const d = c.drawn.find(x => x.who === who && !x.missing);
    if(!d) return null;
    if(c.kind === 'minority') return {op: 'add', who};
    const b = baseBox(c), sizeChanged = ['L','W','H'].some(k => Math.abs(d[k] - b[k]) > 0.004);
    return {op: 'set', size: sizeChanged ? [d.L, d.W, d.H] : null, off: [d.du, d.dv, d.dz, d.dyaw], label: d.label !== c.label ? d.label : null};
  }
  function batchHtml(need){
    const teacher = CURRENT_ROLE === 'teacher', on = filtering();
    const labels = [...new Set(need.map(c => c.label))].sort();
    const opt = (pairs, v, all) => `<option value="">${all}</option>` + pairs.map(([k, t]) => `<option value="${esc(k)}"${k === v ? ' selected' : ''}>${esc(t)}</option>`).join('');
    const people = data.people.map(p => [p.name, p.name]);
    const targets = batchTargets(need), takeN = batch.take ? targets.filter(c => takeEdit(c, batch.take)).length : 0;
    return `<details class="vc-batch" id="vcBatch"${batch.open ? ' open' : ''}><summary>Lọc &amp; duyệt hàng loạt${on ? ' <span class="pill info">đang lọc</span>' : ''}</summary>
      <div class="vc-batch-row">
        <label>Loại vật <select id="vbLabel">${opt(labels.map(l => [l, LABEL[l] || l]), batch.label, 'Mọi loại')}</select></label>
        <label>Kiểu lệch <select id="vbIssue">${opt(ISSUES, batch.issue, 'Mọi kiểu')}</select></label>
        <label>Người vẽ <select id="vbWho">${opt(people, batch.who, 'Mọi người')}</select></label>
        ${on ? '<button type="button" class="btn sm ghost" id="vbClear">Bỏ lọc</button>' : ''}
      </div>
      ${teacher && on ? `<div class="vc-batch-row vc-batch-act">
        <span><b>${targets.length}</b> vật cần xem chưa duyệt khớp bộ lọc</span>
        <button type="button" class="btn sm" id="vbOk"${targets.length ? '' : ' disabled'}>Đạt ${targets.length} vật</button>
        <input type="text" id="vbNote" maxlength="300" placeholder="Lỗi chung để trả lại người vẽ"/>
        <button type="button" class="btn sm" id="vbFix"${targets.length ? '' : ' disabled'}>Trả lại ${targets.length} vật</button>
        <label>Lấy hộp của <select id="vbTake">${opt(people, batch.take, 'chọn người')}</select></label>
        <button type="button" class="btn sm" id="vbTakeBtn"${takeN ? '' : ' disabled'}>Áp cho ${takeN} vật</button>
      </div>` : on ? '' : '<small class="muted">Chọn loại vật, kiểu lệch hoặc người vẽ để lọc danh sách, rồi duyệt cả nhóm một lần.</small>'}
    </details>`;
  }
  function bindBatch(need){
    const box = el('vcBatch');
    if(!box) return;
    box.ontoggle = () => { batch.open = box.open; };
    const pick = (id, k) => { if(el(id)) el(id).onchange = e => { batch[k] = e.target.value; cur = 0; curKey = null; editing = null; paint(); }; };
    pick('vbLabel', 'label'); pick('vbIssue', 'issue'); pick('vbWho', 'who'); pick('vbTake', 'take');
    if(el('vbClear')) el('vbClear').onclick = () => { Object.assign(batch, {label: '', issue: '', who: ''}); paint(); };
    const targets = batchTargets(need);
    if(el('vbOk')) el('vbOk').onclick = () => batchCall(`Đánh "Đạt" cho ${targets.length} vật?`, targets,
      {keys: targets.map(c => c.key), status: 'ok'});
    if(el('vbFix')) el('vbFix').onclick = () => {
      const note = el('vbNote').value.trim();
      if(!note){ el('vbNote').focus(); toast('Ghi ngắn lỗi chung của nhóm này rồi bấm lại.', 'warn'); return; }
      batchCall(`Trả lại ${targets.length} vật cho người vẽ sửa?`, targets, {keys: targets.map(c => c.key), status: 'fix', note});
    };
    if(el('vbTakeBtn')) el('vbTakeBtn').onclick = () => {
      const group = targets.filter(c => takeEdit(c, batch.take));
      const rows = group.map(c => ({key: c.key, edit: takeEdit(c, batch.take)}));
      const nMin = group.filter(c => c.kind === 'minority').length;
      batchCall(`Đặt hộp đáp án theo hộp của ${batch.take} cho ${rows.length} vật?`, group, {edits: rows},
        (nMin ? `${nMin} vật ít người vẽ sẽ được thêm vào đáp án theo hộp của người này. ` : '') + 'Mỗi vật vẫn hoàn tác riêng được.');
    };
  }
  async function batchCall(title, cards, body, note){
    if(busy || CURRENT_ROLE !== 'teacher' || !cards.length) return;
    const ok = await m43Confirm({title, message: 'Áp cùng một quyết định cho cả nhóm vật đang lọc.',
      items: cards.slice(0, 8).map(c => `${name(c)} · ${c.frame}`).concat(cards.length > 8 ? [`… và ${cards.length - 8} vật khác`] : []),
      note: note || 'Mỗi vật vẫn hoàn tác riêng được trên thẻ của nó.', confirmText: 'Áp dụng', tone: 'warn'});
    if(!ok || busy) return;
    busy = true;
    try {
      const d = await (await fetch('/api/consensus/card_batch', {method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({review: reviewId, ...body})})).json();
      if(!d.ok) throw new Error(d.error || 'Không lưu được.');
      if(d.decisions) data.decisions = d.decisions;
      if(d.edits){ data.edits = d.edits; data.edits_pending = true; }
      toast(`Đã áp cho ${d.done} vật` + (d.skipped ? `, bỏ qua ${d.skipped} vật không đổi gì` : '') + '.', 'ok');
    } catch(err){ toast(err.message, 'err'); }
    finally { busy = false; paint(); }
  }

  /* Hồ sơ tự duyệt gửi kèm khi phê duyệt: ngưỡng đã dùng, vật tự duyệt, mẫu nghiệm thu AQL */
  function consensusAudit(id){
    if(!data || id !== reviewId) return null;
    const {autos, broken} = bucket();
    const {plan} = sampling();
    return {auto: {...auto}, broken, auto_keys: autos.map(c => c.key),
      sample_keys: data.cards.filter(c => autoReasonRaw(c) && isSample(c)).map(c => c.key),
      aql: {level: 2.5, letter: plan.letter, lot: plan.lot, n: plan.n, ac: plan.ac, defects: sampleDefects()}};
  }

  function rowHtml(c, i, isAuto){
    const dec = decisionOf(c), ed = editOf(c);
    const [, tone] = LEVEL[c.level] || LEVEL.high;
    const prevFix = data.carry?.[c.key]?.status === 'fix' && !dec && !ed ? '<span class="vc-mark fix" title="Lần trước cần sửa">↺</span>' : '';
    const mark = ed ? '<span class="vc-mark edit">✎ sửa</span>' : dec?.kept ? '<span class="vc-mark auto" title="Giữ Đạt từ lần trước">cũ</span>' :
      dec ? (dec.status === 'ok' ? '<span class="vc-mark ok">✓</span>' : '<span class="vc-mark fix">!</span>') : prevFix ||
      isAuto ? '<span class="vc-mark auto">tự</span>' : (auto.on && autoReason(c) && isSample(c) ? '<span class="vc-mark sample">mẫu</span>' : '');
    return `<button type="button" role="option" class="vc-row${i === cur ? ' active' : ''}${dec || ed || isAuto ? ' done' : ''}" data-i="${i}" aria-selected="${i === cur}">
      <i class="vc-dot ${tone}"></i><span class="vc-row-t"><b>${esc(name(c))}</b><small>${esc(shortReason(c))}</small></span>${mark}</button>`;
  }
  function shortReason(c){
    if(c.kind === 'minority') return `Chỉ ${c.votes?.[0]}/${c.votes?.[1]} người vẽ`;
    const bad = c.drawn.filter(d => diffs(d, c).some(x => x.k !== 'miss')).length;
    const miss = c.drawn.filter(d => d.missing).length;
    return [c.lidar_only ? 'Chỉ thấy bằng LiDAR' : '', bad ? `${bad} người lệch` : '', miss ? `${miss} người không vẽ` : ''].filter(Boolean).join(' · ') || 'Mọi người khớp';
  }

  function detailHtml(c, total, isAuto){
    const [lvl, tone] = LEVEL[c.level] || LEVEL.high;
    const dec = decisionOf(c), ed = editOf(c), minority = c.kind === 'minority';
    const r = effBox(c);
    const canEdit = CURRENT_ROLE === 'teacher';
    const rows = c.drawn.map((d, i) => {
      const ds = diffs(d, c), ok = !ds.length;
      const take = d.missing || !canEdit ? '' : minority
        ? `<button type="button" class="btn sm" data-add="${i}" title="Thêm vật này vào đáp án, dùng hộp của ${esc(d.who)} ở mọi khung họ vẽ">Thêm theo hộp này</button>`
        : `<button type="button" class="btn sm ghost" data-take="${i}" title="Đặt hộp đáp án theo hộp của ${esc(d.who)}">Lấy hộp này</button>`;
      return `<tr class="${d.missing ? 'miss' : ok ? 'ok' : 'bad'}"><th><i style="background:${colors[d.who]}"></i>${esc(d.who)}${d.selected ? '' : ' <small>(không gộp)</small>'}</th>
        <td>${d.missing ? '—' : `${d.L.toFixed(2)} × ${d.W.toFixed(2)} × ${d.H.toFixed(2)}`}</td>
        <td>${ok ? (minority ? '<span class="muted">Có vẽ</span>' : '<span class="vc-okt">✓ Khớp đáp án</span>') : ds.map(x => `<span class="vc-chip${x.k === 'miss' ? ' miss' : ''}">${esc(x.t)}</span>`).join('')}</td>
        <td class="vc-take">${take}</td></tr>`;
    }).join('');
    const hidden = c.drawn.filter(d => !d.missing).length - shownPeople(c).length;
    const why = autoReason(c);
    const span = c.frames_n > 1 ? `Có ở ${c.frames_n} khung, sửa một lần áp cho cả ${c.frames_n} khung${minority ? '' : ' (hoặc chọn chỉ sửa khung này)'}.` : '';
    const prev = prevHtml(c, dec);
    const gaps = c.gap_frames?.length ? ` Ở ${c.gap_frames.length} khung chỉ ít người vẽ vật này (${esc(c.gap_frames.slice(0, 3).join(', '))}${c.gap_frames.length > 3 ? '…' : ''}).` : '';
    return `<header class="vc-dhead">
        <div><h3>${esc(name(c))} <span class="pill ${tone}">${lvl}</span>${isAuto ? ' <span class="pill ok">Tự duyệt</span>' : why && isSample(c) ? ' <span class="pill info">Mẫu nghiệm thu AQL</span>' : ''}</h3>
          <small class="vc-line" title="${esc(c.frame)} · ${minority ? 'Chưa có trong đáp án. Hãy quyết định đây có phải vật thật không.' : esc(c.reason || 'Mọi người vẽ gần như trùng nhau')}">${esc(c.frame)} · ${minority ? 'Chưa có trong đáp án. Hãy quyết định đây có phải vật thật không.' : esc(c.reason || 'Mọi người vẽ gần như trùng nhau')}</small>
          ${c.lidar_only ? '<small class="vc-why vc-line" title="Không camera nào nhìn rõ vật này ở bất kỳ khung nào, nên chưa kiểm được loại vật bằng ảnh. Hãy xem đám điểm ở 3 hình LiDAR.">Chỉ thấy bằng LiDAR: không camera nào nhìn rõ vật này, nên không tự duyệt.</small>' : ''}
          ${why ? `<small class="vc-why vc-line" title="Điều kiện tự duyệt: ${esc(why)}.">Điều kiện tự duyệt: ${esc(why)}.</small>` : ''}
          ${span || gaps ? `<small class="vc-why vc-line" title="${esc(String(span + gaps).replace(/<[^>]*>/g, ''))}">${span}${gaps}</small>` : ''}</div>
        <div class="vc-nav"><button type="button" class="btn sm" id="vcPrev" title="Vật trước (K)"${cur ? '' : ' disabled'}>‹ Trước</button>
          <span>${cur + 1}/${total}</span>
          <button type="button" class="btn sm" id="vcNext" title="Vật sau (J)"${cur < total - 1 ? '' : ' disabled'}>Sau ›</button></div>
      </header>
      <div class="vc-views${editing ? ' editing' : ''}">
        <figure class="vc-cam"><canvas width="640" height="400"></canvas><figcaption>Ảnh ${esc(c.camera?.cam || '(không camera nào thấy rõ vật)')}${camNote(c, ed)}</figcaption>${camPicker(c)}</figure>
        <div class="vc-side">
        ${prev}
        ${r && canEdit && !editing && ed?.op !== 'delete' ? `<div class="vc-tools"><span class="vc-tools-k">Hộp đáp án</span>
          <button type="button" class="btn sm" id="vcEdit">${minority ? 'Dời, xoay hộp' : 'Sửa hộp'}</button>
          ${minority ? '' : `<button type="button" class="btn sm" id="vcFit" title="Co hộp cho vừa khít điểm LiDAR (giữ hướng xe, đáy chạm mặt đất). Chỉ điền sẵn vào bộ sửa.">Ôm sát LiDAR</button>
          <button type="button" class="btn sm ghost danger-text" id="vcDelete" title="Bỏ vật này khỏi đáp án ở mọi khung">Xoá vật</button>`}</div>` : ''}
      ${editing ? editorHtml(c) : ''}
      ${ed ? `<div class="vc-edited">✎ <b>Đã sửa tay:</b> ${esc(describeEdit(c, ed))}
        <span class="spacer"></span><button type="button" class="btn sm ghost" id="vcEditUndo">Hoàn tác</button></div>` : ''}
      <table class="vc-table"><thead><tr><th>Người vẽ</th><th>Dài × Rộng × Cao (m)</th><th>So với đáp án</th><th></th></tr></thead><tbody>
        ${r ? `<tr class="cons"><th><i class="vc-cons-i"${ed ? ` style="border-color:${EDIT_COLOR}"` : ''}></i>Đáp án ${ed ? 'sau khi sửa' : 'đồng thuận'}</th><td>${r.L.toFixed(2)} × ${r.W.toFixed(2)} × ${r.H.toFixed(2)}</td><td class="muted">Mốc so sánh</td>
          <td class="vc-take"></td></tr>` : ''}
        ${rows}</tbody></table>
      ${r ? `<label class="vc-showall"><input type="checkbox" id="vcAll"${showAll ? ' checked' : ''}/> Vẽ cả người khớp lên hình${hidden > 0 ? ` (đang ẩn ${hidden} người khớp cho đỡ rối)` : ''}</label>` : ''}
      ${editing || ed ? '' : `<div class="vc-act">
        ${dec ? `<div class="vc-dec ${dec.status}">${dec.status === 'ok' ? (minority ? '✓ Không phải vật, bỏ qua' : '✓ Đạt') : '! Cần người vẽ sửa: ' + esc(dec.note)}<button type="button" class="btn sm ghost" id="vcUndo">Hoàn tác</button></div>` : `
        <button type="button" class="btn primary" id="vcOk" title="Phím A">${minority ? 'Không phải vật' : 'Đạt'} <kbd>A</kbd></button>
        <input type="text" id="vcNote" maxlength="300" placeholder="${minority ? 'Hoặc ghi chú để người vẽ xem lại' : 'Hoặc ghi lỗi để trả lại người vẽ sửa'}" />
        <button type="button" class="btn" id="vcFix" title="Phím S">Trả lại người vẽ <kbd>S</kbd></button>`}
      </div>`}
        </div>
        <div class="vc-three">
          <figure><canvas data-view="top" width="300" height="300"></canvas><figcaption>Từ trên <small>· vạch giữa = đầu xe</small></figcaption></figure>
          <figure><canvas data-view="side" width="300" height="300"></canvas><figcaption>Từ hông <small>· dài, cao</small></figcaption></figure>
          <figure><canvas data-view="front" width="300" height="300"></canvas><figcaption>Từ trước <small>· rộng, đáy</small></figcaption></figure>
          ${fitCache.get(`${reviewId}|${c.key}`) ? `<p class="vc-fit-src">Đang hiện điểm LiDAR gom từ ${fitCache.get(`${reviewId}|${c.key}`).frames} khung (đã dùng để ôm sát).</p>` : ''}
        </div>
      </div>`;
  }
  function describeEdit(c, e){
    if(e.op === 'delete') return e.frame ? `xoá hộp ở khung ${e.frame}, các khung khác giữ nguyên` : 'xoá vật này khỏi đáp án ở mọi khung';
    const parts = [];
    if(e.op === 'add'){
      const d = c.drawn.find(x => x.who === e.who) || {};
      const [du, dv, dz, dyaw] = e.off || [0,0,0,0];
      if(e.size && d.L) parts.push(`kích thước ${e.size.map(v => v.toFixed(2)).join('×')} m`);
      if(Math.hypot(du, dv) > 0.005) parts.push(`dời tâm ${Math.round(Math.hypot(du, dv) * 100)} cm`);
      if(Math.abs(dz) > 0.005) parts.push(`${dz > 0 ? 'nâng' : 'hạ'} ${Math.round(Math.abs(dz) * 100)} cm`);
      if(Math.abs(dyaw) > 0.001) parts.push(`xoay ${(dyaw * 180 / Math.PI).toFixed(1).replace(".0", "")}°`);
      if(e.label) parts.push(`loại ${LABEL[e.label] || e.label}`);
      return `thêm vào đáp án theo hộp của ${e.who}` + (parts.length ? ', ' + parts.join(', ') : '');
    }
    const b = baseBox(c);
    if(e.size) parts.push(`kích thước ${b.L.toFixed(2)}×${b.W.toFixed(2)}×${b.H.toFixed(2)} → ${e.size.map(v => v.toFixed(2)).join('×')} m`);
    const [du, dv, dz, dyaw] = e.off || [0,0,0,0];
    if(Math.hypot(du, dv) > 0.005) parts.push(`dời tâm ${Math.round(Math.hypot(du, dv) * 100)} cm`);
    if(Math.abs(dz) > 0.005) parts.push(`${dz > 0 ? 'nâng' : 'hạ'} ${Math.round(Math.abs(dz) * 100)} cm`);
    if(Math.abs(dyaw) > 0.001) parts.push(`xoay ${(dyaw * 180 / Math.PI).toFixed(1).replace(".0", "")}°`);
    if(e.label) parts.push(`loại ${LABEL[e.label] || e.label}`);
    return parts.join(', ') + (e.frame ? ` (chỉ khung ${e.frame})` : c.frames_n > 1 ? ` (áp cho ${c.frames_n} khung)` : '');
  }
  function editorHtml(c){
    const e = editing, minority = c.kind === 'minority', labels = [...new Set([...(data.labels || []), ...Object.keys(LABEL)])];
    const f = (id, label, v, step) => `<label><span>${label}</span><input type="number" data-ed="${id}" step="${step}" value="${v}"/></label>`;
    return `<div class="vc-editor">
      <div class="vc-ed-top"><b>Đang sửa hộp</b><span>Kéo trên 3 hình LiDAR: thân = dời, ô vuông = kích thước, núm tròn = xoay. Giữ Shift để chỉnh tinh.</span></div>
      <div class="vc-ed-groups">
        <fieldset><legend>Kích thước · m</legend>${f('L','Dài',e.L.toFixed(2),0.05,'')}${f('W','Rộng',e.W.toFixed(2),0.05,'')}${f('H','Cao',e.H.toFixed(2),0.05,'')}</fieldset>
        <fieldset><legend>Dời tâm · cm</legend>${f('du','Dọc',Math.round(e.du * 100),5,'')}${f('dv','Ngang',Math.round(e.dv * 100),5,'')}${f('dz','Nâng',Math.round(e.dz * 100),5,'')}</fieldset>
        <fieldset><legend>Hướng &amp; loại</legend>${f('dyaw','Xoay °',(e.dyaw * 180 / Math.PI).toFixed(1),1,'')}
          <label><span>Loại</span><select data-ed="label">${labels.map(l => `<option value="${esc(l)}"${l === e.label ? ' selected' : ''}>${esc(LABEL[l] || l)}</option>`).join('')}</select></label></fieldset>
      </div>
      ${!minority && c.frames_n > 1 ? `<label class="vc-only"><input type="checkbox" id="vcEdOnly"${e.only ? ' checked' : ''}/> Chỉ sửa khung này (${esc(c.frame)}), ${c.frames_n - 1} khung còn lại giữ nguyên</label>` : ''}
      ${minority ? `<p class="vc-fit-note">Dời, xoay hộp của ${esc(e.who)} trước khi thêm vào đáp án. Áp cho mọi khung người này vẽ.</p>` : ''}
      ${e.fit ? `<p class="vc-fit-note">${esc(e.fit)}</p>` : ''}
      <div class="vc-ed-act"><button type="button" class="btn primary" id="vcEdSave">Lưu chỗ sửa <kbd>Enter</kbd></button>${minority ? '' : '<button type="button" class="btn" id="vcEdFit" title="Co hộp cho vừa khít điểm LiDAR gom từ nhiều khung, giữ hướng xe, đáy chạm mặt đất">Ôm sát LiDAR</button>'}${e.only ? '<button type="button" class="btn ghost danger-text" id="vcEdDelFrame" title="Bỏ hộp của vật này chỉ ở khung đang xem">Xoá hộp ở khung này</button>' : ''}<button type="button" class="btn ghost" id="vcEdCancel">Huỷ <kbd>Esc</kbd></button>
        <details class="vc-keys"><summary>Phím tắt</summary><span>Mũi tên: dời 2 cm (Shift 10 cm) · Q/E: xoay 0,5° (Shift 2°) · PageUp/PageDown: nâng hạ 2 cm</span></details></div>
    </div>`;
  }

  function bindDetail(c){
    el('vcPrev').onclick = () => move(-1);
    el('vcNext').onclick = () => move(1);
    if(el('vcAll')) el('vcAll').onchange = e => { showAll = e.target.checked; paint(); };
    if(el('vcUndo')) el('vcUndo').onclick = () => decide(c, 'clear');
    if(el('vcOk')) el('vcOk').onclick = () => decide(c, 'ok');
    if(el('vcFix')) el('vcFix').onclick = () => {
      const note = el('vcNote').value.trim();
      if(!note){ el('vcNote').focus(); toast('Ghi ngắn người vẽ cần sửa gì rồi bấm lại.', 'warn'); return; }
      decide(c, 'fix', note);
    };
    if(el('vcNote')) el('vcNote').onkeydown = e => { if(e.key === 'Enter') el('vcFix').click(); };
    el('consensusCards').querySelectorAll('[data-camv]').forEach(b => { b.onclick = () => pickCam(c, +b.dataset.camv); });
    if(el('vcEdit')) el('vcEdit').onclick = () => {
      const ed = editOf(c);
      editing = {key: c.key, ...effBox(c), only: !!ed?.frame, who: ed?.op === 'add' ? ed.who : undefined}; paint();
    };
    if(el('vcDelete')) el('vcDelete').onclick = () => saveEdit(c, {op: 'delete'});
    if(el('vcFit')) el('vcFit').onclick = () => fitCall(c);
    if(el('vcEdFit')) el('vcEdFit').onclick = () => fitCall(c);
    if(el('vcEditUndo')) el('vcEditUndo').onclick = () => editCall(c, {undo: true});
    const host = el('consensusCards');
    host.querySelectorAll('[data-take]').forEach(b => b.onclick = () => {
      const d = c.drawn[+b.dataset.take];
      editing = {key: c.key, du: d.du, dv: d.dv, dz: d.dz, dyaw: d.dyaw, L: d.L, W: d.W, H: d.H, label: d.label};
      paint();
    });
    host.querySelectorAll('[data-add]').forEach(b => b.onclick = () => saveEdit(c, {op: 'add', who: c.drawn[+b.dataset.add].who}));
    if(editing){
      host.querySelectorAll('[data-ed]').forEach(inp => inp.oninput = () => {
        const k = inp.dataset.ed, v = inp.value;
        if(k === 'label') editing.label = v;
        else if(k === 'dyaw') editing.dyaw = (Number(v) || 0) * Math.PI / 180;
        else if(['du','dv','dz'].includes(k)) editing[k] = (Number(v) || 0) / 100;
        else editing[k] = Math.max(0.05, Number(v) || 0.05);
        editing.fit = '';
        redraw(c);
      });
      el('vcEdSave').onclick = () => {
        const e = editing;
        if(c.kind === 'minority'){   // thêm vật ít người vẽ: độ dời/xoay tính theo hộp của người được chọn
          const d = c.drawn.find(x => x.who === e.who && !x.missing);
          if(!d) return;
          const o = rel(e, d), sizeChanged = ['L','W','H'].some(k => Math.abs(e[k] - d[k]) > 0.004);
          return saveEdit(c, {op: 'add', who: e.who, size: sizeChanged ? [e.L, e.W, e.H] : null,
            off: [o.du, o.dv, o.dz, o.dyaw], label: e.label !== d.label ? e.label : null});
        }
        const b = baseBox(c);
        const sizeChanged = ['L','W','H'].some(k => Math.abs(e[k] - b[k]) > 0.004);
        saveEdit(c, {op: 'set', size: sizeChanged ? [e.L, e.W, e.H] : null, off: [e.du, e.dv, e.dz, e.dyaw],
          label: e.label !== c.label ? e.label : null, frame: e.only ? c.frame : null});
      };
      if(el('vcEdOnly')) el('vcEdOnly').onchange = ev => { editing.only = ev.target.checked; paint(); };
      if(el('vcEdDelFrame')) el('vcEdDelFrame').onclick = () => saveEdit(c, {op: 'delete', frame: c.frame});
      el('vcEdCancel').onclick = () => { editing = null; paint(); };
    }
    if(CURRENT_ROLE === 'teacher' && (c.cons || editOf(c)?.op === 'add') && editOf(c)?.op !== 'delete')
      host.querySelectorAll('canvas[data-view]').forEach(cv => bindDrag(cv, c));
    redraw(c);
    loadFitPoints(c);
  }
  // Vật đã sửa: tải điểm LiDAR gom nhiều khung để hình sau khi lưu/tải lại vẫn hiện đúng đám điểm đã dùng để chỉnh
  const fitLoading = new Set();   // đã thử tải (thành công hay không) thì không gọi lại
  async function loadFitPoints(c){
    const id = `${reviewId}|${c.key}`, ed = editOf(c);
    if(ed?.op !== 'set' || fitCache.has(id) || fitLoading.has(id)) return;
    fitLoading.add(id);
    try {
      const b = effBox(c);
      const res = await fetch('/api/consensus/card_fit', {method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({review: reviewId, key: c.key, box: {du: b.du, dv: b.dv, dz: b.dz, dyaw: b.dyaw, L: b.L, W: b.W, H: b.H}})});
      const d = await res.json();
      if(d.ok && d.pts?.length){
        fitCache.set(id, {pts: d.pts, frames: d.frames});
        if(order()[cur]?.key === c.key && !editing) paint();
      }
    } catch(_){ /* không có thì giữ điểm của một khung; không thử lại */ }
  }
  function redrawSoon(c){
    if(drawQueued) return;
    drawQueued = true;
    requestAnimationFrame(() => { drawQueued = false; if(el('consensusCards').querySelector('.vc-detail')) redraw(c); });
  }
  function redraw(c){
    const detail = el('consensusCards').querySelector('.vc-detail');
    detail.querySelectorAll('canvas[data-view]').forEach(cv => drawView(cv, c, cv.dataset.view));
    drawCamera(detail.querySelector('.vc-cam canvas'), c);
  }
  function syncInputs(){
    const set = (k, v) => { const i = el('consensusCards').querySelector(`[data-ed="${k}"]`); if(i) i.value = v; };
    set('du', Math.round(editing.du * 100)); set('dv', Math.round(editing.dv * 100)); set('dz', Math.round(editing.dz * 100));
    set('dyaw', (editing.dyaw * 180 / Math.PI).toFixed(1));
    set('L', editing.L.toFixed(2)); set('W', editing.W.toFixed(2)); set('H', editing.H.toFixed(2));
  }
  /* Kéo trực tiếp trên 3 hình: thân hộp = dời, cạnh = đổi kích thước, núm tròn (hình từ trên) = xoay */
  function toView(cv, e){
    const r = cv.getBoundingClientRect(), k = cv.width / r.width, s = cv._scale;
    return [((e.clientX - r.left) * k - cv.width / 2) / s, (cv.height / 2 - (e.clientY - r.top) * k) / s, 14 / s];
  }
  function hit(view, box, a, b, tol){
    if(view === 'top'){
      const cs = Math.cos(box.dyaw), sn = Math.sin(box.dyaw);
      const hx = box.du + cs * (box.L / 2 + 0.6), hy = box.dv + sn * (box.L / 2 + 0.6);
      if(Math.hypot(a - hx, b - hy) < tol * 1.4) return 'rot';
      const x = (a - box.du) * cs + (b - box.dv) * sn, y = -(a - box.du) * sn + (b - box.dv) * cs;
      if(Math.abs(x) > box.L / 2 + tol || Math.abs(y) > box.W / 2 + tol) return '';
      const m = (Math.abs(x - box.L / 2) < tol ? 'xp' : Math.abs(x + box.L / 2) < tol ? 'xn' : '') +
                (Math.abs(y - box.W / 2) < tol ? 'yp' : Math.abs(y + box.W / 2) < tol ? 'yn' : '');
      return m || 'move';
    }
    const [c0, half] = view === 'side' ? [box.du, box.L / 2] : [box.dv, box.W / 2];
    const x = a - c0, z = b - box.dz;
    if(Math.abs(x) > half + tol || Math.abs(z) > box.H / 2 + tol) return '';
    const h = view === 'side' ? ['xp', 'xn'] : ['yp', 'yn'];
    const m = (Math.abs(x - half) < tol ? h[0] : Math.abs(x + half) < tol ? h[1] : '') +
              (Math.abs(z - box.H / 2) < tol ? 'zp' : Math.abs(z + box.H / 2) < tol ? 'zn' : '');
    return m || 'move';
  }
  const CURSOR = {move: 'move', rot: 'grab', xp: 'ew-resize', xn: 'ew-resize', yp: 'ns-resize', yn: 'ns-resize',
    zp: 'ns-resize', zn: 'ns-resize'};
  function dragStep(view, mode, e, da, db, a, b){
    const cs = Math.cos(e.dyaw), sn = Math.sin(e.dyaw);
    if(mode === 'rot'){ e.dyaw = Math.atan2(b - e.dv, a - e.du); return; }
    if(mode === 'move'){
      if(view === 'top'){ e.du += da; e.dv += db; }
      else if(view === 'side'){ e.du += da; e.dz += db; }
      else { e.dv += da; e.dz += db; }
      return;
    }
    // trục dọc thân (x) và ngang (y) của hộp; ở hình hông/trước coi hướng xoay nhỏ
    const dx = view === 'top' ? da * cs + db * sn : view === 'side' ? da : 0;
    const dy = view === 'top' ? -da * sn + db * cs : view === 'front' ? da : 0;
    // kéo cạnh dương (+d) hay cạnh âm (−d) thì cạnh đó dời đúng d, cạnh đối diện đứng yên; trả độ dời thực của cạnh
    const grow = (k, sign, d) => { const v = Math.max(0.1, e[k] + sign * d); const used = (v - e[k]) * sign; e[k] = v; return used; };
    if(mode.includes('xp') || mode.includes('xn')){
      const used = grow('L', mode.includes('xp') ? 1 : -1, dx);
      const sh = used / 2;   // used = phần cạnh đang kéo đã đi theo con trỏ: tâm luôn theo nửa đó, cạnh đối diện đứng yên
      if(view === 'top'){ e.du += cs * sh; e.dv += sn * sh; } else e.du += sh;
    }
    if(mode.includes('yp') || mode.includes('yn')){
      const used = grow('W', mode.includes('yp') ? 1 : -1, dy);
      const sh = used / 2;
      if(view === 'top'){ e.du += -sn * sh; e.dv += cs * sh; } else e.dv += sh;
    }
    if(mode.includes('zp') || mode.includes('zn')){
      const used = grow('H', mode.includes('zp') ? 1 : -1, db);
      e.dz += used / 2;
    }
  }
  function bindDrag(cv, c){
    const view = cv.dataset.view;
    cv.onpointermove = e => {
      if(cv._dragging) return;
      const box = editing?.key === c.key ? editing : effBox(c);
      const [a, b, tol] = toView(cv, e);
      cv.style.cursor = CURSOR[hit(view, box, a, b, tol)] || 'default';
    };
    cv.onpointerdown = e => {
      const box = editing?.key === c.key ? editing : effBox(c);
      let [a, b, tol] = toView(cv, e);
      const mode = hit(view, box, a, b, tol);
      if(!mode) return;
      e.preventDefault();
      const opened = !editing || editing.key !== c.key;
      if(opened){ const ed = editOf(c); editing = {key: c.key, ...effBox(c), only: !!ed?.frame, who: ed?.op === 'add' ? ed.who : undefined}; }
      const canvas = () => el('consensusCards').querySelector(`canvas[data-view="${view}"]`);
      const move = m => {
        const cvs = canvas(); if(!cvs) return;
        cvs._dragging = true;
        const [a2, b2] = toView(cvs, m), f = m.shiftKey ? 0.2 : 1;   // giữ Shift: kéo chậm 5 lần để chỉnh tinh
        dragStep(view, mode, editing, (a2 - a) * f, (b2 - b) * f, a2, b2);
        if(editing.fit){ editing.fit = ''; const n = el('consensusCards').querySelector('.vc-fit-note'); if(n) n.remove(); }
        a = a2; b = b2;
        syncInputs(); redrawSoon(c);
      };
      const up = () => {
        window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up);
        const cvs = canvas(); if(cvs) cvs._dragging = false;
        if(opened){ const y = window.scrollY; paint(); window.scrollTo(0, y); }
      };
      window.addEventListener('pointermove', move); window.addEventListener('pointerup', up);
    };
    if(view === 'top') cv.onwheel = e => {
      if(!editing || editing.key !== c.key) return;
      e.preventDefault();
      editing.dyaw += (e.deltaY > 0 ? 1 : -1) * Math.PI / 180;
      syncInputs(); redrawSoon(c);
    };
  }
  async function editCall(c, body){
    if(busy) return;
    busy = true;
    try {
      const res = await fetch('/api/consensus/card_edit', {method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({review: reviewId, key: c.key, ...body})});
      const d = await res.json();
      if(!d.ok) throw new Error(d.error || 'Không lưu được.');
      data.edits = d.edits;
      data.edits_pending = true;
      editing = null;
    } catch(err){ toast(err.message, 'err'); }
    finally { busy = false; paint(); }
  }
  const saveEdit = (c, edit) => editCall(c, {edit});
  /* Ôm sát điểm LiDAR: phép tính hình học trên số đo (không phải AI). Chỉ điền sẵn vào bộ sửa, chưa lưu. */
  async function fitCall(c){
    if(busy) return;
    const cur = editing?.key === c.key ? editing : {key: c.key, ...effBox(c)};
    const box = {du: cur.du, dv: cur.dv, dz: cur.dz, dyaw: cur.dyaw, L: cur.L, W: cur.W, H: cur.H};
    busy = true;
    for(const id of ['vcFit', 'vcEdFit']) if(el(id)){ el(id).disabled = true; el(id).textContent = 'Đang tính…'; }
    try {
      const res = await fetch('/api/consensus/card_fit', {method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({review: reviewId, key: c.key, box})});
      const d = await res.json();
      if(!d.ok) throw new Error(d.error || 'Không ôm sát được.');
      const fit = `Đã ôm sát theo ${d.points} điểm LiDAR ở ${d.frames} khung` +
        (d.ground ? ', đáy đặt lên mặt đất đo được' : '') + '. Kiểm lại trên 3 hình rồi bấm "Lưu chỗ sửa".' +
        (d.notes?.length ? ' ' + d.notes.join(' ') : '');
      fitCache.set(`${reviewId}|${c.key}`, {pts: d.pts, frames: d.frames});
      editing = {key: c.key, label: cur.label, ...d.box, fit, fitPts: d.pts, fitFrames: d.frames};
    } catch(err){ toast(err.message, 'err'); }
    finally { busy = false; paint(); }
  }
  function move(step){
    editing = null;
    cur = Math.max(0, Math.min(order().length - 1, cur + step)); curKey = null;
    paint();
  }
  function nextTodo(){
    const list = order();
    const after = list.findIndex((x, i) => i > cur && !reviewed(x));
    const any = list.findIndex(x => !reviewed(x));
    if(after >= 0) cur = after; else if(any >= 0) cur = any;
    curKey = null;
  }
  async function decide(c, status, note = ''){
    if(busy || CURRENT_ROLE !== 'teacher') return;
    busy = true;
    try {
      const res = await fetch('/api/consensus/card_decision', {method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({review: reviewId, key: c.key, status, note})});
      const d = await res.json();
      if(!d.ok) throw new Error(d.error || 'Không lưu được.');
      data.decisions = d.decisions;
      if(status !== 'clear') nextTodo();
    } catch(err){ toast(err.message, 'err'); }
    finally { busy = false; paint(); }
  }

  /* Bước cuối: có chỗ sửa tay thì lưu bản mới; không thì phê duyệt để bản này thành đáp án chính của cảnh */
  function finalHtml(total, seen, fixes){
    const can = !!el('reviewApprove');
    const left = total - seen, nEdits = Object.keys(data.edits || {}).length;
    let text, btn = '';
    if(nEdits && data.edits_pending){
      text = `Có <b>${nEdits} chỗ sửa tay</b>. Lưu thành bản mới (bản gộp + chỗ sửa) rồi phê duyệt bản đó.`;
      btn = `<button type="button" class="btn primary" id="vcApply">Lưu bản đã sửa</button>`;
    } else if(data.demo) text = '<b>Bản DEMO</b> chỉ để thử quy trình, không phê duyệt thành đáp án được.' + (nEdits ? ` Bản này đã gồm ${nEdits} chỗ sửa tay.` : '');
    else if(!can) text = 'Bản này đã được quyết định. Trạng thái xem ở khung "Kiểm từng vật &amp; phê duyệt" phía trên.';
    else if(fixes.length){
      text = `Có <b>${fixes.length} vật cần người vẽ sửa</b>. Trả lại để họ sửa, sau đó gộp lại và duyệt lần nữa.`;
      btn = `<button type="button" class="btn" id="vcReturn">Trả lại kèm ${fixes.length} lỗi</button>`;
    } else if(left){
      text = `Còn <b>${left} vật</b> chưa xem. Nên xem hết trước khi phê duyệt.`;
      btn = `<button type="button" class="btn" id="vcApprove">Vẫn phê duyệt</button>`;
    } else {
      text = 'Đã xem hết các vật cần xem.' + (nEdits ? ` Bản này đã gồm ${nEdits} chỗ sửa tay.` : '');
      btn = `<button type="button" class="btn primary" id="vcApprove">Phê duyệt làm đáp án chính</button>`;
    }
    const done = !left && !fixes.length && !(nEdits && data.edits_pending);
    return `<footer class="vc-final">
      <ol class="vc-steps"><li class="${done ? 'done' : 'now'}">Xem và sửa từng vật</li><li class="${done ? 'now' : ''}">Phê duyệt</li><li>Thành đáp án chính của cảnh, dùng để chấm bài</li></ol>
      <div class="vc-final-row"><p>${text}</p>${btn}</div></footer>`;
  }
  function bindFinal(fixes){
    if(el('vcApprove')) el('vcApprove').onclick = () => el('reviewApprove')?.click();
    if(el('vcReturn')) el('vcReturn').onclick = () => {
      const note = el('reviewNote');
      if(!note) return;
      note.value = fixes.map(c => `${name(c)} (${c.frame}): ${decisionOf(c).note}`).join('; ').slice(0, 500);
      el('reviewReturn')?.click();
    };
    if(el('vcApply')) el('vcApply').onclick = async () => {
      if(busy) return;
      busy = true; el('vcApply').disabled = true;
      try {
        const d = await (await fetch('/api/consensus/apply_edits', {method:'POST', headers:{'Content-Type':'application/json'},
          body: JSON.stringify({review: reviewId})})).json();
        if(!d.ok) throw new Error(d.error || 'Không lưu được bản đã sửa.');
        toast(`Đã lưu bản mới gồm ${d.edits} chỗ sửa tay (${d.boxes} hộp). Kiểm lại rồi phê duyệt.`, 'ok');
        busy = false;
        await refreshStatus();
        window.reviewFocusRecordId?.(d.review_id);
      } catch(err){ toast(err.message, 'err'); busy = false; paint(); }
    };
  }

  // Khi đang sửa: mũi tên dời 2 cm (Shift: 10 cm) theo hình "Từ trên", Q/E xoay 0,5°, PageUp/PageDown nâng/hạ 2 cm,
  // Enter lưu, Esc huỷ
  document.addEventListener('keydown', e => {
    const host = el('consensusCards');
    if(!data || !editing || !host || host.offsetParent === null) return;
    if(e.target.closest?.('input,textarea,select,[contenteditable]') || e.ctrlKey || e.metaKey || e.altKey) return;
    const c = (data.cards || []).find(x => x.key === editing.key); if(!c) return;
    const st = e.shiftKey ? 0.10 : 0.02, k = e.key.toLowerCase();
    const mv = {arrowleft: [-st, 0, 0], arrowright: [st, 0, 0], arrowup: [0, st, 0], arrowdown: [0, -st, 0],
      pageup: [0, 0, st], pagedown: [0, 0, -st]}[k];
    if(mv){ editing.du += mv[0]; editing.dv += mv[1]; editing.dz += mv[2]; }
    else if(k === 'q' || k === 'e') editing.dyaw += (k === 'q' ? 1 : -1) * (e.shiftKey ? 2 : 0.5) * Math.PI / 180;
    else if(k === 'enter' && el('vcEdSave')){ el('vcEdSave').click(); e.preventDefault(); return; }
    else if(k === 'escape' && el('vcEdCancel')){ el('vcEdCancel').click(); e.preventDefault(); return; }
    else return;
    e.preventDefault(); syncInputs(); redrawSoon(c);
  });
  // Phím tắt: J/K hoặc ←/→ chuyển vật, A đạt, S ghi lỗi
  document.addEventListener('keydown', e => {
    const host = el('consensusCards');
    if(!data || editing || !host || host.hidden || host.offsetParent === null) return;
    if(e.target.closest?.('input,textarea,select,[contenteditable]') || e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if(k === 'j' || k === 'arrowright'){ move(1); e.preventDefault(); }
    else if(k === 'k' || k === 'arrowleft'){ move(-1); e.preventDefault(); }
    else if(k === 'a' && el('vcOk')){ el('vcOk').click(); e.preventDefault(); }
    else if(k === 's' && el('vcNote')){ el('vcNote').focus(); e.preventDefault(); }
  });

  /* --- vẽ --- */
  function drawView(cv, c, view){
    const ctx = cv.getContext('2d'), W = cv.width, H = cv.height;
    ctx.fillStyle = '#0b1220'; ctx.fillRect(0, 0, W, H);
    const ax = {top: [0, 1], side: [0, 2], front: [1, 2]}[view];
    const depthAx = {top: 2, side: 1, front: 0}[view];
    const s = Math.min((W - 20) / (2 * c.half[ax[0]]), (H - 20) / (2 * c.half[ax[1]]));
    cv._scale = s;
    const X = a => W / 2 + a * s, Y = b => H / 2 - b * s;
    const fitPts = (editing?.key === c.key && editing.fitPts) || fitCache.get(`${reviewId}|${c.key}`)?.pts || null;
    for(const p of (fitPts || c.pts)){
      const t = Math.max(0, Math.min(1, (p[depthAx] / 100 + c.half[depthAx]) / (2 * c.half[depthAx])));
      ctx.fillStyle = `hsl(${190 - t * 150},90%,${55 + t * 12}%)`;
      ctx.fillRect(X(p[ax[0]] / 100) - 1.2, Y(p[ax[1]] / 100) - 1.2, 2.4, 2.4);
    }
    const rect = (d, color, width, dash) => {
      ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = width; ctx.setLineDash(dash || []);
      if(view === 'top'){
        const cu = Math.cos(d.dyaw), su = Math.sin(d.dyaw);
        const pts = [[1,1],[1,-1],[-1,-1],[-1,1]].map(([i,j]) => [d.du + i*d.L/2*cu - j*d.W/2*su, d.dv + i*d.L/2*su + j*d.W/2*cu]);
        ctx.beginPath(); pts.forEach(([a,b], k) => k ? ctx.lineTo(X(a), Y(b)) : ctx.moveTo(X(a), Y(b))); ctx.closePath(); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(X(d.du), Y(d.dv)); ctx.lineTo(X(d.du + d.L/2*cu), Y(d.dv + d.L/2*su)); ctx.stroke();
      } else {
        const cu = Math.abs(Math.cos(d.dyaw)), su = Math.abs(Math.sin(d.dyaw));
        const w = view === 'side' ? d.L*cu + d.W*su : d.L*su + d.W*cu;
        const cx = view === 'side' ? d.du : d.dv;
        ctx.strokeRect(X(cx - w/2), Y(d.dz + d.H/2), w*s, d.H*s);
      }
      ctx.restore();
    };
    shownPeople(c).forEach(d => rect(d, colors[d.who], 2));
    const ed = editOf(c), b = baseBox(c);
    if(editing && editing.key === c.key){
      if(b) rect(b, '#ffffff', 1.5, [5, 4]);
      rect(editing, EDIT_COLOR, 3.2);
      handles(ctx, view, editing, X, Y);
    } else if(b && ed?.op === 'delete'){
      rect(b, '#ef4444', 2.5, [6, 4]);
    } else if(b && ed){
      rect(effBox(c), EDIT_COLOR, 3.2);
    } else if(b) rect(b, '#ffffff', 3.2);
    else if(ed?.op === 'add'){ const a = effBox(c); if(a) rect(a, EDIT_COLOR, 3.2); }
    ctx.strokeStyle = '#94a3b8'; ctx.lineWidth = 1.5; ctx.setLineDash([]); ctx.beginPath(); ctx.moveTo(10, H - 10); ctx.lineTo(10 + s, H - 10); ctx.stroke();
    ctx.fillStyle = '#cbd5e1'; ctx.font = '12px system-ui'; ctx.fillText('1 m', 12, H - 15);
  }
  // Núm kéo: giữa mỗi cạnh (đổi kích thước) và núm tròn ở đầu xe (xoay)
  function handles(ctx, view, e, X, Y){
    ctx.save(); ctx.fillStyle = EDIT_COLOR; ctx.strokeStyle = '#0b1220'; ctx.lineWidth = 1.5;
    const sq = (a, b) => { ctx.beginPath(); ctx.rect(X(a) - 6, Y(b) - 6, 12, 12); ctx.fill(); ctx.stroke(); };
    if(view === 'top'){
      const cs = Math.cos(e.dyaw), sn = Math.sin(e.dyaw);
      const P = (x, y) => [e.du + x * cs - y * sn, e.dv + x * sn + y * cs];
      [[e.L/2,0],[-e.L/2,0],[0,e.W/2],[0,-e.W/2]].forEach(([x, y]) => sq(...P(x, y)));
      const [hx, hy] = P(e.L / 2 + 0.6, 0), [ex, ey] = P(e.L / 2, 0);
      ctx.beginPath(); ctx.moveTo(X(ex), Y(ey)); ctx.lineTo(X(hx), Y(hy)); ctx.strokeStyle = EDIT_COLOR; ctx.stroke();
      ctx.beginPath(); ctx.arc(X(hx), Y(hy), 8, 0, Math.PI * 2); ctx.fill(); ctx.strokeStyle = '#0b1220'; ctx.stroke();
    } else {
      const c0 = view === 'side' ? e.du : e.dv, half = view === 'side' ? e.L / 2 : e.W / 2;
      [[c0 + half, e.dz], [c0 - half, e.dz], [c0, e.dz + e.H / 2], [c0, e.dz - e.H / 2]].forEach(([a, b]) => sq(a, b));
    }
    ctx.restore();
  }
  /* --- chiếu hộp đã sửa lên ảnh camera: hộp trong hệ của vật -> hệ LiDAR của khung -> ảnh (P = K·[R|t]) --- */
  const CORNERS = [[.5,.5,-.5],[.5,-.5,-.5],[.5,-.5,.5],[.5,.5,.5],[-.5,.5,-.5],[-.5,-.5,-.5],[-.5,-.5,.5],[-.5,.5,.5]];
  function euler(rx, ry, rz){   // cùng quy ước _euler_xyz_matrix phía server: Rx·Ry·Rz
    const [a, b, g] = [rx, ry, rz], ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b), cg = Math.cos(g), sg = Math.sin(g);
    return [[cb*cg, -cb*sg, sb], [ca*sg + sa*sb*cg, ca*cg - sa*sb*sg, -sa*cb], [sa*sg - ca*sb*cg, sa*cg + ca*sb*sg, ca*cb]];
  }
  function camPoly(c, b){
    const cam = c.camera;
    if(!cam?.P || !cam.box || !b) return null;
    const [x, y, z, rx, ry, rz] = cam.box, cs = Math.cos(rz), sn = Math.sin(rz), P = cam.P;
    const p = [x + b.du*cs - b.dv*sn, y + b.du*sn + b.dv*cs, z + b.dz], R = euler(rx, ry, rz + b.dyaw), out = [];
    for(const [cu, cv, cw] of CORNERS){
      const l = [cu*b.L, cv*b.W, cw*b.H];
      const q = [0, 1, 2].map(i => R[i][0]*l[0] + R[i][1]*l[1] + R[i][2]*l[2] + p[i]);
      const r = [0, 1, 2].map(i => P[i][0]*q[0] + P[i][1]*q[1] + P[i][2]*q[2] + P[i][3]);
      if(r[2] <= 0.15) return null;   // góc hộp ra sau camera: không vẽ được
      out.push(r[0] / r[2], r[1] / r[2]);
    }
    return out;
  }
  // Hộp hiệu lực cần vẽ màu sửa trên ảnh (null = không có chỗ sửa nào)
  function camEditBox(c){
    if(editing?.key === c.key) return editing;
    const ed = editOf(c);
    if(ed?.op === 'set' && baseBox(c)) return effBox(c);
    if(ed?.op === 'add') return effBox(c);
    return null;
  }
  /* Chọn camera khác: mỗi camera thấy vật, ở khung nó ít bị che nhất (đo bằng LiDAR phía máy chủ). Chỉ đổi ảnh. */
  /* Đủ 6 camera, thứ tự cố định. Mỗi camera mở ở khung nó thấy vật rõ nhất (đo bằng LiDAR phía máy chủ);
     camera không thấy vật vẫn mở được ảnh gốc ở khung của thẻ. Chỉ đổi ảnh minh hoạ, không đổi hộp. */
  const CAM_ORDER = ['FRONT_LEFT', 'FRONT', 'FRONT_RIGHT', 'BACK_LEFT', 'BACK', 'BACK_RIGHT'];
  const CAM_VI = {FRONT: 'Trước', FRONT_LEFT: 'Trước trái', FRONT_RIGHT: 'Trước phải', BACK: 'Sau', BACK_LEFT: 'Sau trái', BACK_RIGHT: 'Sau phải'};
  const camKey = v => String(v.cam || '').replace(/^CAM_/, '');
  function camViews(c){
    const base = c._cam0 || c.camera; if(!base) return [];
    const by = new Map();
    for(const v of base.alts || []) if(!by.has(v.file)) by.set(v.file, v);
    const rank = v => { const i = CAM_ORDER.indexOf(camKey(v)); return i < 0 ? 99 : i; };
    return [...by.values()].sort((a, b) => rank(a) - rank(b) || camKey(a).localeCompare(camKey(b)));
  }
  function camState(v){
    if(v.none) return ['none', 'không thấy vật'];
    const o = v.occ ?? 0;
    return o >= 0.8 ? ['bad', 'bị che'] : o >= 0.35 ? ['mid', 'che một phần'] : ['ok', 'nhìn rõ'];
  }
  function camPicker(c){
    const vs = camViews(c);
    if(vs.length < 2) return '';
    const on = c.camera?.file;
    return `<div class="vc-campick" role="group" aria-label="Chọn camera">${vs.map((v, i) => {
      const [st, txt] = camState(v), f = v.frame || c.frame, act = v.file === on;
      const name = CAM_VI[camKey(v)] || camKey(v);
      return `<button type="button" class="vc-camb ${st}${act ? ' on' : ''}" data-camv="${i}" aria-pressed="${act}" title="${esc(v.cam)} · ${txt}${f !== c.frame ? ` · ảnh ở ${esc(f)}` : ''}"><i></i>${esc(name)}</button>`;
    }).join('')}</div>`;
  }
  function pickCam(c, i){
    const v = camViews(c)[i];
    if(!v) return;
    if(!c._cam0) c._cam0 = c.camera;
    const base = c._cam0, f = v.frame || c.frame;
    if(v.file === base.file && f === (base.frame || c.frame)) c.camera = base;
    else c.camera = { ...v, alts: base.alts,
      note: v.none ? 'camera này không thấy vật, ảnh gốc ở khung của thẻ' : (f !== c.frame ? `ảnh ở ${f}; chỉ vẽ hộp đáp án` : camState(v)[0] === 'ok' ? '' : `vật ${camState(v)[1]}`) };
    const fig = el('consensusCards').querySelector('.vc-cam');
    if(fig){
      fig.querySelector('figcaption').innerHTML = `Ảnh ${esc(c.camera.cam)}${camNote(c, null)}`;
      fig.querySelectorAll('[data-camv]').forEach(b => { const a = +b.dataset.camv === i; b.classList.toggle('on', a); b.setAttribute('aria-pressed', a); });
      drawCamera(fig.querySelector('canvas'), c);
    }
  }
  function camNote(c, ed){
    if(!c.camera) return '';
    if(c.camera.note && !(ed || editing?.key === c.key)) return ` · ${esc(c.camera.note)}`;
    if(ed?.op === 'delete' && !editing) return ' · nét đỏ = vật đã bỏ khỏi đáp án';
    if(!(ed || editing?.key === c.key)) return '';
    if(!c.camera.P) return c.camera.frame ? ` · ảnh của ${esc(c.camera.frame)}, hiện hộp trước khi sửa` : ' · ảnh hiện hộp trước khi sửa (cảnh chưa có hiệu chuẩn camera)';
    return editing?.key === c.key ? ' · vàng = hộp đang sửa, nét đứt = hộp cũ' : ' · vàng = đáp án đã sửa';
  }
  async function drawCamera(cv, c){
    if(!cv) return;
    const ctx = cv.getContext('2d');
    ctx.fillStyle = '#0b1220'; ctx.fillRect(0, 0, cv.width, cv.height);
    if(!c.camera) return;
    const im = await img(c.camera.url);
    if(!im || !cv.isConnected) return;
    let [x0, y0, x1, y1] = c.camera.crop;
    const edPoly = camPoly(c, camEditBox(c));
    const frozen = editing?.key === c.key ? editing._crop : null;
    if(frozen) [x0, y0, x1, y1] = frozen;
    else if(edPoly){   // nới khung cắt cho đủ hộp mới (không thu nhỏ, để ảnh không nhảy khi kéo)
      const [iw, ih] = c.camera.size || [1600, 900], xs = edPoly.filter((_, i) => i % 2 === 0), ys = edPoly.filter((_, i) => i % 2 === 1);
      x0 = Math.max(0, Math.min(x0, Math.min(...xs) - 16)); y0 = Math.max(0, Math.min(y0, Math.min(...ys) - 16));
      x1 = Math.min(iw, Math.max(x1, Math.max(...xs) + 16)); y1 = Math.min(ih, Math.max(y1, Math.max(...ys) + 16));
    }
    const want = cv.width / cv.height, have = (x1 - x0) / (y1 - y0);
    if(have > want){ const h = (x1 - x0) / want, cy = (y0 + y1) / 2; y0 = cy - h/2; y1 = cy + h/2; }
    else { const w = (y1 - y0) * want, cx = (x0 + x1) / 2; x0 = cx - w/2; x1 = cx + w/2; }
    if(editing?.key === c.key && !editing._crop){   // nới sẵn quanh vật rồi giữ khung cắt cố định suốt lúc sửa
      const mx = (x1 - x0) * 0.3, my = (y1 - y0) * 0.3;
      editing._crop = [x0 - mx, y0 - my, x1 + mx, y1 + my];
      [x0, y0, x1, y1] = editing._crop;
    }
    const k = cv.width / (x1 - x0), sx = im.naturalWidth / 1600;
    ctx.drawImage(im, x0 * sx, y0 * sx, (x1 - x0) * sx, (y1 - y0) * sx, 0, 0, cv.width, cv.height);
    const EDGES = [[0,1],[1,2],[2,3],[3,0],[4,5],[5,6],[6,7],[7,4],[0,4],[1,5],[2,6],[3,7]];
    const poly = (flat, color, width, dash) => {
      ctx.setLineDash(dash || []);
      ctx.strokeStyle = color; ctx.lineWidth = width; ctx.beginPath();
      for(const [a, b] of EDGES){ ctx.moveTo((flat[2*a] - x0) * k, (flat[2*a+1] - y0) * k); ctx.lineTo((flat[2*b] - x0) * k, (flat[2*b+1] - y0) * k); }
      ctx.stroke();
    };
    const show = new Set(shownPeople(c).map(d => d.who));
    (c.camera.people || []).filter(p => show.has(p.who)).forEach(p => poly(p.poly, colors[p.who], 2));
    const ed = editOf(c), isEditing = editing?.key === c.key;
    if(c.camera.poly){
      if(edPoly && isEditing) poly(c.camera.poly, '#ffffff', 1.5, [6, 4]);
      else if(edPoly){ /* đã lưu: chỉ vẽ hộp mới */ }
      else if(ed?.op === 'delete' && !isEditing) poly(c.camera.poly, '#ef4444', 2.5, [6, 4]);
      else poly(c.camera.poly, '#ffffff', 3);
    }
    if(edPoly) poly(edPoly, EDIT_COLOR, 3);
    ctx.setLineDash([]);
  }

  Object.assign(window, {renderConsensusCards, consensusAudit});
})();
