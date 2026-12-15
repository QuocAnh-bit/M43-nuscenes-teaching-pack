/* Kiểm tra đáp án đồng thuận. Bộ nguồn và cảnh làm việc độc lập với bộ đề chính thức. */
(() => {
  const el = id => document.getElementById(id);
  const names = {
    pending: 'Chờ duyệt', approved: 'Đã phê duyệt', returned: 'Đã trả lại',
    superseded: 'Đã thay thế', demo: 'DEMO', reference: 'Tham khảo'
  };
  let packs = [], records = [], packId = '', scene = '', selected = '', busy = false;
  let active = null, pendingFocus = false, demoSamples = [], previousSource = '';
  let opened = '';   // chỉ hiện kết quả khi người dùng mở một lần gộp hoặc vừa gộp xong
  const pack = () => packs.find(p => p.id === packId);
  const scenes = p => (p?.student_zips || []).filter(z => /^[A-Za-z0-9_-]+_student\.zip$/.test(z)).map(z => z.slice(0,-12));
  const isDemo = r => r.demo || r.result?.demo || r.status === 'demo' ||
    packs.find(p => p.id === r.pack_id)?.demo_scenes?.includes(r.scene_id) ||
    [r.source, r.result?.source].some(s => s === 'sim' || s === 'demo');
  const canDecide = r => r && r.status === 'pending' && !isDemo(r) && r.result?.ok;
  const pending = () => records.filter(canDecide);
  // Trạng thái một cảnh: [nhãn, màu, giải thích]
  function sceneState(p, sid){
    if(p.demo_scenes?.includes(sid)) return ['DEMO','','Cảnh minh họa, không phê duyệt được'];
    const v = p.approved_versions?.[sid];
    const last = records.find(r => r.pack_id === p.id && r.scene_id === sid && !isDemo(r));
    if(last && canDecide(last)) return ['Chờ kiểm','warn','Đã gộp, đang chờ kiểm từng vật và phê duyệt'];
    if(v) return ['Đã duyệt v' + v,'ok','Đã thành đáp án chính, có trong bộ đề'];
    if(last?.status === 'returned') return ['Đã trả lại','red','Cần người vẽ sửa rồi gộp lại'];
        return ['Chưa gộp','','Chưa có bài vẽ nào được gộp'];
  }
  const current = () => records.filter(r => r.pack_id === packId && r.scene_id === scene);
  const label = r => (isDemo(r) ? names.demo : names[r.status] || 'Đã lưu') + (r.version ? ' · v' + r.version : '');
  const setOptions = (select, pairs, value) => {
    select.replaceChildren(...pairs.map(([id,text]) => new Option(text,id)));
    if(pairs.some(([id]) => id === value)) select.value = value;
  };
  function reviewSyncActions(){
    const p = pack();
    const hasTeacher = !!(p?.approved_versions?.[scene] || p?.teacher_zips?.includes(scene + '_teacher.zip'));
    const n = /^scene_0*(\d+)_(?:easy|hard)$/i.exec(scene);
    const sample = p?.demo_scenes?.includes(scene) || (p?.source !== 'own' && n &&
      demoSamples.filter(file => Number(/scene_?0*(\d+)/i.exec(file)?.[1] || 1) === Number(n[1])).length >= 2);
    for(const [id,available,label,title] of [
      ['btnCgSim',hasTeacher,'DEMO · 5 bài mô phỏng','Cần đáp án có sẵn hoặc phiên bản đã duyệt để mô phỏng.'],
      ['btnCgDemo',sample,'DEMO · Bài mẫu','Cảnh này chưa có đủ bài mẫu.']
    ]){
      const btn = el(id);
      if(!btn || btn.hasAttribute('aria-busy')) continue;
      btn.disabled = !available;
      btn.textContent = label;
      btn.title = available ? 'Chỉ minh họa, không thể phê duyệt.' : title;
    }
  }
  function syncSource(){
    const key = JSON.stringify([packId,scene]);
    if(previousSource && key !== previousSource) el('cgFiles').value = '';
    previousSource = key;
    reviewSyncActions();
    window.reviewWorkChanged?.(packId,scene);
  }
  function showSource(){
    const host = el('reviewSource');
    const p = pack();
    if(!p){
      host.innerHTML = noticeHtml('info','Chưa có dữ liệu trắng nào. Nạp dữ liệu LiDAR + camera chưa có nhãn ở Kho dữ liệu gốc để bắt đầu. Bộ nuScenes đã có đáp án gốc nên không cần duyệt.');
      el('cgScene').replaceChildren();
      scene = '';
      syncSource();
      return;
    }
    const ids = scenes(p);
    if(!ids.includes(scene)) scene = ids[0] || '';
    setOptions(el('cgScene'), ids.map(s => [s,s]), scene);
    // Chỉ lấy tên ZIP học viên trong danh sách do máy chủ trả về.
    const zip = scene + '_student.zip';
    const root = String(p.rel_root || '').replaceAll('\\','/');
    const url = /^data_pack(?:\/packs\/[\w-]+)?$/.test(root) && p.student_zips.includes(zip)
      ? '/files/' + root + '/student/' + encodeURIComponent(zip) : '';
    const board = ids.map(sid => {
      const st = sceneState(p, sid);
      return `<button type="button" class="sb-scene${sid === scene ? ' on' : ''}" data-scene="${esc(sid)}" title="${esc(st[2])}">
        <b>${esc(sid)}</b><span class="pill ${st[1]}">${esc(st[0])}</span></button>`;
    }).join('');
    const done = ids.filter(sid => p.approved_versions?.[sid]).length;
    host.innerHTML = `<div class="panel sb">
      <div class="sb-top">
        <label class="field"><span>Dữ liệu nguồn</span><select id="workPack"></select></label>
        <div class="sb-sum">${ids.length > (p.demo_scenes?.length || 0)
          ? `<b>${done}/${ids.length - (p.demo_scenes?.length || 0)}</b> cảnh đã phê duyệt · chỉ cảnh đã phê duyệt mới vào bộ đề`
          : 'Các cảnh ở đây đều là DEMO (bài mẫu), chỉ để thử quy trình, không vào bộ đề'}</div>
        ${url ? `<a id="reviewStudentZip" class="btn sm soft" href="${esc(url)}" download title="${esc(zip)}">${ico('download','ico-sm')}Tải đề ${esc(scene)} cho người vẽ</a>` : ''}
      </div>
      <div class="sb-scenes" role="group" aria-label="Chọn cảnh">${board}</div>
    </div>`;
    if(el('cgSceneName')) el('cgSceneName').textContent = scene;
    host.querySelectorAll('[data-scene]').forEach(b => b.onclick = () => {
      el('cgScene').value = b.dataset.scene; reviewSceneChanged();
    });
    const select = el('workPack');
    for(const own of [true]){
      const group = document.createElement('optgroup');
      group.label = 'Dữ liệu trắng (chưa có nhãn)';
      for(const source of packs.filter(x => (x.source === 'own') === own)){
        const count = records.filter(r => r.pack_id === source.id && canDecide(r)).length;
        group.append(new Option(packName(source) + (count ? ' · ' + count + ' chờ duyệt' : ''),source.id));
      }
      if(group.children.length) select.append(group);
    }
    select.value = packId;
    select.onchange = () => {
      packId = select.value;
      scene = scenes(pack())[0] || '';
      selected = '';
      showSource(); showQueue();
    };
    syncSource();
  }

  function summary(c){
    const counts = [c.high,c.medium,c.low].map(n => Math.max(0,Number(n) || 0));
    const total = counts.reduce((a,b) => a+b,0);
    const levels = ['Cao','Vừa','Thấp'];
    return `<div class="rv-confidence">
      <b>Độ tin cậy · ${esc(c.boxes ?? total)} hộp</b>
      <div class="rv-bar" aria-hidden="true">${counts.map(n => `<i style="flex:${n}"></i>`).join('')}</div>
      <div class="rv-counts">${counts.map((n,i) => `<span>${levels[i]} <b>${n}</b></span>`).join('')}</div>
      <small>Số vật cần xem: <b data-need-count>xem danh sách bên dưới</b></small>
    </div>`;
  }
  function decisionHtml(r){
    if(isDemo(r)) return noticeHtml('warn','<strong>DEMO · Chỉ xem và đối chiếu.</strong> Để phê duyệt, chọn một cảnh dữ liệu riêng ngoài bộ mẫu và gộp các bài vẽ thực tế.');
    if(canDecide(r)) return `<div class="rv-decision">
      <label class="field"><span>Nhận xét <span class="hint">Bắt buộc khi trả lại</span></span>
        <input type="text" id="reviewNote" maxlength="500" placeholder="Ví dụ: Kiểm tra lại hướng xe ở khung 12" /></label>
      <button type="button" class="btn" id="reviewReturn">Trả lại để sửa</button>
      <button type="button" class="btn primary" id="reviewApprove">${ico('check','ico-sm')}Phê duyệt</button>
    </div>`;
    const text = ({
      approved: 'Đã duyệt để dùng làm đáp án.', returned: 'Cần sửa bài vẽ và gộp lại.',
      superseded: 'Bản cũ được giữ lại để đối chiếu.', reference: 'Chỉ dùng để đối chiếu với đáp án tham chiếu.'
    })[r.status] || 'Bản này chỉ để xem.';
    return `<div class="rv-record"><strong>${text}</strong> ${esc(fmtWhen(r.decided_at))}${r.note ? `<p>${esc(r.note)}</p>` : ''}
      ${auditHtml(r.audit)}${fixesHtml(r)}</div>`;
  }
  // Hồ sơ lúc phê duyệt: tự duyệt dùng ngưỡng nào, bao nhiêu vật, đã kiểm bao nhiêu mẫu
  function auditHtml(a){
    if(!a) return '';
    const t = a.auto || {};
    const q = a.aql;
    const lotText = q ? `nghiệm thu AQL 2,5 (ISO 2859-1, chữ mã ${esc(q.letter || '?')}): lô ${q.lot ?? '?'} vật, mẫu ${q.n ?? '?'}, cho phép ${q.ac ?? '?'} lỗi, ${q.defects ?? 0} mẫu phải sửa`
      : t.sample != null ? `kiểm ngẫu nhiên ${t.sample}%` : 'không nghiệm thu mẫu';
    const autoText = !t.on ? 'Tự duyệt tắt.' : a.broken ? `Lô tự duyệt không đạt, nên mọi vật đã duyệt tay${q ? ` (${q.defects}/${q.n} mẫu phải sửa, cho phép ${q.ac})` : ''}.`
      : `Tự duyệt <b>${a.auto_n ?? 0}</b> vật (tâm lệch < ${t.pos} m, kích thước < ${t.size}%, hướng < ${t.yaw}°), ${lotText}: đã xem <b>${a.samples_checked ?? 0}/${(a.sample_keys || []).length}</b> mẫu.`;
    return `<p class="rv-audit"><b>Hồ sơ duyệt:</b> ${a.cards} vật. ${autoText} Duyệt tay: ${a.ok} đạt${a.kept ? ` (${a.kept} giữ từ lần trước)` : ''}, ${a.fix} cần sửa, ${a.edits} chỗ sửa tay.</p>`;
  }
  // Trả lại đúng chỗ sai: phiếu sửa riêng cho từng người vẽ, sao chép gửi cho họ
  function fixSheets(r){
    const by = new Map();
    for(const f of r.fixes || []) for(const p of f.people || []){
      if(!by.has(p.who)) by.set(p.who, []);
      by.get(p.who).push(`- ${f.name} · khung ${f.frame}${f.frames_n > 1 ? ` (vật có ở ${f.frames_n} khung)` : ''}: ${p.issues.join(', ')}. Giảng viên ghi: ${f.note}`);
    }
    return [...by].map(([who, lines]) => [who, `Phiếu sửa bài · ${r.scene_id} · ${who}\n${lines.join('\n')}`, lines.length]);
  }
  function fixesHtml(r){
    if(!r.fixes?.length) return '';
    const sheets = fixSheets(r);
    return `<div class="rv-fixes"><p><b>${r.fixes.length} vật cần sửa</b> · phiếu sửa cho ${sheets.length} người vẽ. Khi họ nộp lại và gộp lại, vật đã "Đạt" mà không đổi sẽ giữ quyết định, chỉ cần xem lại vật đã đổi hoặc lần trước cần sửa.</p>
      ${sheets.map(([who, text, n], i) => `<details><summary>${esc(who)} · ${n} chỗ cần sửa</summary><pre>${esc(text)}</pre>
        <button type="button" class="btn sm" data-copy-fix="${i}">Sao chép phiếu</button></details>`).join('')}</div>`;
  }
  function showQueue(){
    const host = el('reviewQueue');
    const list = current();
    const previous = active;
    const draft = el('reviewNote')?.value || '';
    const prevTarget = el('reviewTarget')?.value;
    active = list.find(r => r.id === selected) || list.find(canDecide) || list[0] || null;
    selected = active?.id || '';
    const todo = pending();
    const others = todo.filter(r => r.id !== selected);
    window.setConsensusStep?.(active && opened === active.id ? 'inspect' : 'build');
    if(active && opened !== active.id){
      const n = list.length, last = list[0];
      el('cgResult').replaceChildren();
      window.renderConsensusPills?.([], []); window.renderConsensusCards?.(null);
      host.innerHTML = `<div class="panel rv-closed"><div class="panel-body">
        <div><b>${esc(scene)}</b> đã gộp ${n} lần · gần nhất ${esc(fmtWhen(last.created_at))} · <span class="pill ${canDecide(last) ? 'warn' : isDemo(last) ? '' : last.status === 'approved' ? 'ok' : ''}">${esc(label(last))}</span>
          <small>Nạp bài vẽ mới ở trên để gộp lại, hoặc mở lần gộp đã lưu để kiểm từng vật và phê duyệt.</small></div>
        <button type="button" class="btn primary" id="reviewOpen">${ico('eye','ico-sm')}${canDecide(active) ? 'Mở để kiểm và phê duyệt' : 'Mở lần gộp gần nhất'}</button>
      </div></div>`;
      el('reviewOpen').onclick = () => {
        opened = active.id; showQueue();
        // thẻ từng vật dựng xong mới cuộn tới, để thẻ nằm gọn trong màn hình
        let tries = 0;
        const land = () => { const cards = el('consensusCards'); if(cards.querySelector('.vc-detail') || ++tries > 60) (cards.hidden ? el('consensusInspectPane') : cards).scrollIntoView({block:'start'}); else setTimeout(land, 100); };
        land();
      };
      return;
    }
    const state = active?.status;
    const tone = isDemo(active || {}) || state === 'pending' ? 'warn' : state === 'approved' ? 'ok' : state === 'returned' ? 'red' : '';
    host.innerHTML = `<section class="panel" aria-labelledby="reviewTitle">
      <header class="panel-head">
        <h3 id="reviewTitle" tabindex="-1"><span class="pl-num">3</span>Kiểm từng vật &amp; phê duyệt</h3>
        ${active ? `<span class="pill ${tone}">${esc(label(active))}</span>` : ''}
        <span class="spacer"></span>
        ${others.length ? `<button class="btn sm soft" type="button" id="reviewNext">Bản chờ duyệt khác (${others.length}) ${ico('arrow','ico-sm')}</button>` : ''}
      </header>
      ${active ? `<div class="panel-body">
        <div class="rv-triage">
          <div class="rv-history"><label class="field"${list.length > 1 ? '' : ' hidden'}><span>Lịch sử · ${esc(scene)}</span><select id="reviewHistory"></select></label>
            ${list.length > 1 ? '' : `<b class="rv-one">${esc(scene)} · gộp lúc ${esc(fmtWhen(active.created_at))}</b>`}
            <small>${esc(packName(pack()))} · ${esc(active.result?.selected?.length ?? 0)} bài được gộp</small></div>
          ${summary(active.result?.consensus || {})}
          <select id="reviewTarget" hidden aria-hidden="true"></select>
        </div>
        ${decisionHtml(active)}
        <div id="reviewFeedback" role="status" aria-live="polite"></div>
      </div>` : '<div class="panel-body muted">Cảnh này chưa có bản lưu. Sau khi gộp, hãy kiểm tra các hộp ít người vẽ trước khi duyệt.</div>'}
    </section>`;
    if(others.length) el('reviewNext').onclick = () => focusRecord(todo[(todo.indexOf(active)+1) % todo.length]);
    el('cgResult').replaceChildren();
    if(!active){ window.renderConsensusPills?.([], []); window.renderConsensusCards?.(null); return; }
    window.renderConsensusCards?.(active);
    setOptions(el('reviewHistory'),list.map((r,i) => [r.id,`Lần ${list.length-i} · ${fmtWhen(r.created_at)} · ${label(r)}`]),selected);
    const otherScenes = records.filter(r => r.pack_id !== packId || r.scene_id !== scene);
    if(otherScenes.length){
      const group = document.createElement('optgroup');
      group.label = 'Các cảnh khác';
      for(const r of otherScenes){
        const name = packName(packs.find(p => p.id === r.pack_id));
        group.append(new Option(name + ' · ' + r.scene_id + ' · ' + fmtWhen(r.created_at) + ' · ' + label(r),r.id));
      }
      el('reviewHistory').append(group);
    }
    el('reviewHistory').onchange = e => focusRecord(records.find(r => r.id === e.target.value));
    const result = active.result || {};
    const targets = [[result.overview_id,'Tổng quan đáp án đồng thuận'],
      [result.reference_id,'Nhãn tham chiếu ↔ Đồng thuận'],
      ...(result.ranking || []).map(r => [r.diff_id,r.name + ' · So với đồng thuận']),
      ...(result.ranking || []).map(r => [r.flags_id,r.name + ' · Cờ cần kiểm tra'])].filter(([id]) => id);
    setOptions(el('reviewTarget'),targets,previous?.id === selected ? prevTarget : null);
    const short = text => text.replace(' · So với đồng thuận','').replace('Tổng quan đáp án đồng thuận','Bản gộp').replace('Nhãn tham chiếu ↔ Đồng thuận','Tham chiếu ↔ Gộp');
    const sceneRows = [...new Map(records.filter(r => r.pack_id === packId).map(r => [r.scene_id, r])).values()]
      .map(r => [r.id, r.scene_id, r.scene_id + (canDecide(r) ? ' · chờ duyệt' : ''), r.scene_id === scene]);
    window.renderConsensusPills?.(targets.map(([id,text]) => [id, short(text)]), sceneRows);
    host.querySelectorAll('[data-view]').forEach(btn => {
      btn.disabled = !targets.length;
      btn.onclick = () => {
        const id = el('reviewTarget').value;
        if(!id || CURRENT_ROLE !== 'teacher') return;
        if(btn.dataset.view === '3d') return openConsensusInspector(id);
        returnButton = btn;
        const back = el('driveGrade');
        if(back) back.textContent = 'Về đáp án đồng thuận';
        openVisualDiff(id);
      };
    });
    const sheets = fixSheets(active);
    host.querySelectorAll('[data-copy-fix]').forEach(b => b.onclick = async () => {
      try { await navigator.clipboard.writeText(sheets[+b.dataset.copyFix][1]); toast('Đã sao chép phiếu sửa.', 'ok'); }
      catch(_){ toast('Không sao chép được, hãy bôi đen nội dung phiếu để chép.', 'warn'); }
    });
    if(canDecide(active)){
      if(previous?.id === selected) el('reviewNote').value = draft;
      el('reviewApprove').onclick = () => decide('approve');
      el('reviewReturn').onclick = () => decide('return');
    }
    if(result.ranking || result.ok) renderConsensusGt(result,scene);
  }
  async function decide(action){
    const r = active;
    if(busy || CURRENT_ROLE !== 'teacher' || !canDecide(r)) return;
    const input = el('reviewNote'), note = input.value.trim();
    const approve = action === 'approve';
    if(!approve && !note){
      el('reviewFeedback').textContent = 'Hãy ghi rõ lý do để người vẽ biết cần sửa gì.';
      input.focus();
      return;
    }
    const confirmed = await m43Confirm({
      title: approve ? 'Phê duyệt bản đồng thuận này?' : 'Trả lại bản này để sửa?',
      message: packName(pack()) + ' · ' + scene + ' · ' + fmtWhen(r.created_at),
      items: note ? [note] : [],
      note: approve ? 'Phiên bản được duyệt sẽ dùng làm đáp án của cảnh này.' : 'Lý do sẽ được lưu trong lịch sử kiểm tra.',
      confirmText: approve ? 'Phê duyệt' : 'Trả lại', tone: 'warn'
    });
    if(!confirmed || busy || r !== active || CURRENT_ROLE !== 'teacher') return;
    busy = true;
    const controls = [el('reviewApprove'),el('reviewReturn'),input];
    controls.forEach(control => control.disabled = true);
    el('reviewFeedback').textContent = 'Đang lưu quyết định…';
    try {
      const res = await fetch('/api/review/decision',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({id:r.id,action,note,audit:approve ? window.consensusAudit?.(r.id) || null : null})
      });
      const data = await res.json();
      if(!res.ok || !data.ok) throw new Error(data.error || 'Không lưu được quyết định.');
      r.status = approve ? 'approved' : 'returned';
      r.note = note; r.version = data.version;
      if(active === r) showQueue();
      toast(approve ? 'Đã duyệt đáp án' + (data.version ? ' v' + data.version : '') : 'Đã trả lại để sửa','ok');
      await refreshStatus();
    } catch(err){
      if(r === active && el('reviewFeedback')) el('reviewFeedback').textContent = err.message;
      else toast(err.message,'err');
    } finally {
      busy = false;
      controls.forEach(control => control.disabled = false);
    }
  }
  function selectRecord(r){
    if(r) opened = r.id;
    if(r && active?.id !== r.id){
      packId = r.pack_id; scene = r.scene_id; selected = r.id;
      showSource(); showQueue();
    }
  }
  function reviewSelectDiff(id){
    if(!id) return;
    const record = records.find(({result:r}) => r?.overview_id === id || r?.reference_id === id ||
      r?.ranking?.some(row => row.diff_id === id || row.flags_id === id));
    if(!record) return;
    selectRecord(record);
    el('reviewTarget').value = id;
  }
  function focusRecord(r){
    selectRecord(r);
    const queue = el('reviewQueue');
    el('reviewTitle')?.focus({preventScroll:true});
    queue.scrollIntoView({block:'start'});
  }
  function reviewQueueFocus(){
    if(CURRENT_ROLE !== 'teacher') return;
    // openTab('t-review') gọi lại hàm này khi bước So sánh đã mở, nên chỉ chuyển bước khi cần.
    if(!el('t-consensus').classList.contains('active')){ openTab('t-consensus'); return; }
    if(!el('reviewTitle') && packs.length) showQueue();
    if(!el('reviewTitle')){ pendingFocus = true; return; }
    pendingFocus = false;
    focusRecord(canDecide(active) ? active : pending()[0] || active || records[0]);
  }
  function reviewInit(st){
    demoSamples = st.demo_samples || [];
    // Chỉ dữ liệu trắng (chưa có nhãn) mới cần gộp và duyệt; nuScenes luôn là đề chính có đáp án gốc.
    packs = (st.work_packs || st.packs || []).filter(p => p.source === 'own' && scenes(p).length);
    records = (st.reviews || []).filter(r => packs.some(p => p.id === r.pack_id && scenes(p).includes(r.scene_id)))
      .sort((a,b) => String(b.created_at).localeCompare(String(a.created_at)));
    if(!pack()){
      const first = pending()[0] || records[0];
      packId = first?.pack_id || packs.find(p => p.source === 'own')?.id || packs[0]?.id || '';
      scene = first?.scene_id || '';
      selected = first?.id || '';
    }
    showSource(); showQueue();
    if(pendingFocus) reviewQueueFocus();
  }
  function reviewSceneChanged(){
    scene = el('cgScene').value; selected = ''; opened = '';
    showSource(); showQueue();
  }
  async function reviewAfterRun(d, sourcePack, sourceScene){
    const here = () => sourcePack === packId && sourceScene === scene;
    if(!d.ok){
      if(here()){
        // Tránh ghép nút duyệt của lần trước với bảng điểm của lần gộp lỗi.
        active = null;
        el('reviewQueue').innerHTML = `<div class="row"><span class="muted">Lần gộp này chưa tạo được bản để duyệt.</span><button type="button" id="reviewRestore" class="btn sm">Xem lại lịch sử</button></div>`;
        el('reviewRestore').onclick = showQueue;
        renderConsensusGt(d,sourceScene);
      }
      else toast(d.error || 'Không gộp được bài vẽ.','err');
      return;
    }
    if(here()){ selected = d.review_id || ''; opened = selected; }
    await refreshStatus();
    if(!here()) return;
    if(active?.id !== d.review_id || !d.review_id){
      const saved = current().find(r => r.result?.overview_id === d.overview_id);
      if(saved){ selected = opened = saved.id; showQueue(); }
      else {
        active = null; selected = '';
        el('reviewQueue').innerHTML = noticeHtml('warn','Chưa đọc được bản lưu. Hãy làm mới trước khi phê duyệt.');
        renderConsensusGt(d,scene);
      }
    }
    if(el('t-consensus').classList.contains('active')) focusRecord(active);
  }
  const reviewFocusRecordId = id => focusRecord(records.find(r => r.id === id));
  const reviewActiveOverview = () => active?.result?.overview_id || '';
  Object.assign(window,{reviewActiveOverview,reviewFocusRecordId,reviewInit,workPackId:() => packId,reviewSceneChanged,reviewAfterRun,reviewQueueFocus,reviewSyncActions,reviewSelectDiff});
})();

