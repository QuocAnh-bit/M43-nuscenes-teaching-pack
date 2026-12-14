const labels={car:'Ô tô',truck:'Xe tải',bus:'Xe buýt',motorcycle:'Xe máy',pedestrian:'Người đi bộ',bicycle:'Xe đạp'}
const descriptions={
 swap:['Kiểm tra dài/rộng','Có dấu hiệu đảo chiều dài và chiều rộng.','Đối chiếu cạnh dài với trục dọc của vật thể.'],
 noid:['Thiếu ID','Khó nối hộp này với cùng vật thể ở khung kế tiếp.','Kiểm tra track_id trước khi xuất bài.'],
 miss:['Bỏ sót','Nếu thường xuyên thiếu nhãn, mô hình có thể khó nhận ra vật thể tương tự.','Đối chiếu hai khung liền kề, bổ sung hộp và giữ đúng ID.'],
 fp:['Vẽ thừa','Mẫu sai có thể khiến mô hình nhận diện nhầm một vật thể.','Kiểm tra các góc camera và LiDAR trước khi xóa hộp.'],
 class:['Sai loại','Mô hình có thể học nhầm đặc điểm của hai loại vật thể.','Kiểm tra góc nhìn rõ nhất rồi sửa nhãn lớp.'],
 yaw:['Sai hướng','Mũi xe hoặc hướng cơ thể bị xoay lệch. Hướng gán nhãn sai có thể làm sai ước lượng tư thế.','Đối chiếu đầu và đuôi ở vài khung rồi xoay lại hộp.'],
 pos:['Hộp lệch','Mô hình có thể học sai vị trí hoặc kích thước vật thể.','Căn lại tâm và kích thước hộp theo cụm điểm LiDAR.'],
 bottom:['Lệch đáy','Đáy hộp không khớp mặt tiếp xúc. Chiều cao và vị trí theo trục Z có thể bị học sai.','Kiểm tra góc bên và điều chỉnh đáy hộp.'],
 empty:['Khung trống','Toàn bộ vật thể của khung này bị thiếu trong bài nộp.','Kiểm tra lại khung và dữ liệu xuất từ CVAT.'],
 idsw:['Đổi ID','Một vật thể bị tách thành hai danh tính. Đường theo dõi của nó bị đứt và có thể bị đếm hai lần.','Theo dõi cùng vật thể qua các khung, khôi phục ID cũ.'],
 review:['Cần duyệt','Các bài vẽ chưa thống nhất về hộp này nên độ tin cậy thấp.','Xem camera và LiDAR rồi sửa hộp trong đáp án trước khi dùng làm đề.'],
 minority:['Ít người vẽ','Chỉ một số bài vẽ vật này nên chưa đưa vào đáp án.','Nếu vật có thật, thêm hộp vào đáp án; nếu không, bỏ qua.'],
 size:['Kích thước vô lý','Dài, rộng hoặc cao nằm ngoài khoảng thường gặp của loại vật thể này.','Đo lại theo cụm điểm LiDAR và kiểm tra loại vật thể.'],
 resize:['Đổi kích thước','Cùng một vật nhưng kích thước thay đổi giữa các khung. Vật thật không co giãn.','Dùng một kích thước cho cả track.'],
 flip:['Lật hướng','Hướng xoay gần 180° chỉ sau một khung.','Đối chiếu đầu và đuôi xe ở các khung liền kề.'],
 turn:['Xoay quá nhanh','Xe xoay hướng nhiều hơn mức có thể trong 0,5 giây.','Kiểm tra hướng ở khung trước và sau.'],
 jump:['Dịch chuyển vô lý','Vật di chuyển nhanh hơn tốc độ tối đa của loại này giữa hai khung.','Kiểm tra vị trí hoặc track_id có bị gán nhầm sang vật khác.'],
 backward:['Ngược chiều chạy','Xe đang chạy nhưng hộp quay đầu ngược hướng di chuyển.','Xoay hộp 180° cho đúng đầu xe.'],
 hollow:['Hộp rỗng','Gần như không có điểm LiDAR trong hộp: hộp đặt vào chỗ không có vật.','Di chuyển hộp tới cụm điểm của vật hoặc xóa hộp.']
}
// Nhãn hai lớp: bài chấm thường là Đáp án / Bài học viên; khi tạo đáp án đồng thuận thì theo tên từng bài.
let RN='Đáp án',CN='Bài học viên'
const lower=t=>t.charAt(0).toLowerCase()+t.slice(1)
function legendHtml(){
 const row=(c,t)=>'<span><i style="--c:'+c+'"></i>'+t+'</span>'
 if(d.frames.some(f=>f.conf))return '<b>Độ tin cậy của đáp án</b>'+row('#16d96b','Cao · đa số đồng ý')+row('#ffb000','Vừa')+row('#ff2338','Thấp · cần duyệt')+row('#a45cff','Chỉ vài người vẽ')
 if(!d.frames.some(f=>f.cmp.length))return '<b>Soi lỗi không đáp án</b>'+row('#ff6a1f','Hộp vi phạm quy luật vật lý')
 return '<b>So '+lower(CN)+' với '+lower(RN)+'</b>'+row('#16d96b','Khớp')+row('#ff6a1f','Sai vị trí, hướng hoặc loại')+row('#e23cf5','Vẽ thừa')+row('#ff2338','Bỏ sót')+row('#1fd8ff',RN+' (khi xem '+lower(CN)+')')
}
const icons={
 range:'M12 12m-2 0a2 2 0 1 0 4 0a2 2 0 1 0-4 0M12 12m-6 0a6 6 0 1 0 12 0a6 6 0 1 0-12 0M12 12m-10 0a10 10 0 1 0 20 0a10 10 0 1 0-20 0',
 trace:'M6 20c-4-9 12-8 10-16M17 20c-4-5 5-8 4-16M12 20v-2m-1-3 2-2m3-3 1-2',
 shrink:'M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6',
 full:'M4 9V4h5 M15 4h5v5 M20 15v5h-5 M9 20H4v-5',
 top:'M2 8l10-5 10 5-10 5z M2 12l10 5 10-5 M2 16l10 5 10-5',
 reset:'M3 11l2-6h14l2 6v7H3z M3 11h18 M7 14h1m8 0h1 M5 18v2m14-2v2',
 wide:'M3 4h18v16H3z M15 4v16',
 overlay:'M4 8h10v10H4z M10 4h10v10h-4 M10 4v4',
 prev:'M5 5v14M19 5L8 12l11 7z',step:'M19 5v14M5 5l11 7-11 7z',pause:'M6 5h4v14H6z M14 5h4v14h-4z',play:'M6 4l13 8-13 8z'
}
function icon(id,key=id){$(id).innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+icons[key]+'"/></svg>'}
for(let id of ['full','top','reset','wide','prev','step','trace','range','overlay'])icon(id)
icon('expand','full')
const cameraLabels={CAM_FRONT_LEFT:'Trước trái',CAM_FRONT:'Phía trước',CAM_FRONT_RIGHT:'Trước phải',CAM_BACK_LEFT:'Sau trái',CAM_BACK:'Phía sau',CAM_BACK_RIGHT:'Sau phải',image_0:'Phía trước'}
let view={cam:-1,img:null,at:[1,0,0]},held=null,acked=new Set(),slow=0,d,F,t=0,index=0,mode='teacher',playing=false,auto=false,cam=0,prevTime=0,all=[],manual=null,active=null,end=0,cache=new Map(),seq=0,oldFrame=-1
let tiles=[],names=[],cameraKey=''
function front(f){
 return Math.max(0,f.cams.findIndex(c=>/^(CAM_FRONT|image_0)\./i.test(c)))
}
function setupCameras(f){
 const key=JSON.stringify(f.cams)
 if(key===cameraKey)return
 cameraKey=key
 names=f.cams.map(c=>cameraLabels[c.split('.')[0]]||c.split('.')[0])
 $('camTitle').textContent=names.length?names.length+' camera':'Thiếu ảnh'
 $('cams').replaceChildren()
 tiles=names.map((name,k)=>{
  const b=document.createElement('button'),label=document.createElement('span')
  b.className='tile';label.textContent=name;b.append(new Image(),label)
  b.onclick=()=>{cam=k;photo()}
  $('cams').append(b);return b
 })
 $('cams').hidden=reviewing||names.length<2
 $('maincam').hidden=reviewing||!names.length
 if(cam>=names.length)cam=front(f)
}
const clamp=(i,a,b)=>Math.max(a,Math.min(b,i))
let sensor=0,closeup=true
function getImages(i){
 if(!cache.has(i)){
 const list=F[i].urls.map(url=>{let im=new Image();im.src=url;im.decode().catch(()=>{});return im})
 cache.set(i,list)
 }
 for(let k of cache.keys())if(k<sensor-2||k>sensor+4)cache.delete(k)
 return cache.get(i)
}
// Tải và giải mã trước ảnh 2 khung kế tiếp để khi phát, đổi khung không bị khựng.
function prefetch(i){
 for(let j=i+1;j<=Math.min(F.length-1,i+2);j++)if(!cache.has(j))
  cache.set(j,F[j].urls.map(url=>{let im=new Image();im.src=url;im.decode().catch(()=>{});return im}))
}
function photo(){
 let ticket=++seq,imgs=getImages(sensor),f=F[index],e=active?.issue
 setupCameras(f)
 if(!imgs.length||reviewing)return
 const projections=f.proj
 const ctx=$('focus').getContext('2d')
 function render(){
 if(ticket!==seq)return
 for(let [k,b] of tiles.entries()){
 b.setAttribute('aria-pressed',cam===k)
 if(b.firstChild!==imgs[k])b.replaceChild(imgs[k],b.firstChild)
 }
 if(!imgs[cam]?.naturalWidth){
  ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,1280,720)
  $('camName').textContent=names[cam]+' · Không tải được ảnh';$('magnify').hidden=true
  return
 }
 let which=mode==='teacher'||!f.graded?0:1, key=which?'cmp_idx':'ref_idx'
 let uv=e&&projections[cam][which][e[key]]
 let box=e&&(projections[cam][0][e.ref_idx]||projections[cam][1][e.cmp_idx])
 let zoom=1,x0=0,y0=0
 if(box&&closeup&&!playing){
   const X=box.filter((_,k)=>!(k%2)),Y=box.filter((_,k)=>k%2)
   const w=Math.max(...X)-Math.min(...X),h=Math.max(...Y)-Math.min(...Y)
   zoom=clamp(Math.min(680/w,378/h),1,3.45)
   x0=clamp((Math.max(...X)+Math.min(...X))/4-400/zoom,0,800-800/zoom)
   y0=clamp((Math.max(...Y)+Math.min(...Y))/4-225/zoom,0,450-450/zoom)
 }
 // Ảnh camera phóng dần vào hộp lỗi (và lùi dần ra) thay vì nhảy ngay sang ảnh đã phóng.
 const paintAt=(zoom,x0,y0)=>{
 view.at=[zoom,x0,y0]
 ctx.setTransform(1.6,0,0,1.6,0,0);ctx.shadowBlur=0
 ctx.drawImage(imgs[cam],-x0*zoom,-y0*zoom,800*zoom,450*zoom)
 $('camName').textContent=names[cam]+(zoom>1.01?' · '+zoom.toFixed(1).replace('.',',')+'×':e&&!box?' · Hộp lỗi ở camera khác':'')
 $('magnify').hidden=!box||playing
 $('magnify').textContent=zoom>1.01?'Toàn cảnh':'Phóng to'
 const cube=(raw,width,color,alpha)=>{
  const q=raw.map((p,k)=>(p-2*(k%2?y0:x0))*zoom),pt=i=>[q[i*2]/2,q[i*2+1]/2]
  ctx.globalAlpha=alpha;ctx.lineWidth=width;ctx.strokeStyle=color;ctx.shadowColor='#000';ctx.shadowBlur=alpha<1?0:3
  ctx.beginPath()
  for(let k=0;k<8;k++){
   ctx.moveTo(...pt(k));ctx.lineTo(...pt((k+1)%4+(k>=4?4:0)))
   if(k<4){ctx.moveTo(...pt(k));ctx.lineTo(...pt(k+4))}
  }
  ctx.stroke();ctx.globalAlpha=1
  return q
 }
 // Mọi hộp 3D của khung (đáp án hoặc bài làm) chiếu mờ lên ảnh; hộp đang soi lỗi vẽ đậm phía trên.
 const color=which?'#ffe15d':'#50ffde'
 for(const [k,raw] of Object.entries(projections[cam][which]||{}))if(!e||+k!==e[key])cube(raw,1.6,color,.62)
 if(!uv)return
 uv=cube(uv,2.6,color,1)
 const xs=uv.filter((_,i)=>i%2===0).map(x=>x/2),ys=uv.filter((_,i)=>i%2).map(y=>y/2)
 let X=clamp(Math.min(...xs),3,648),Y=clamp(Math.min(...ys)-42,3,410)
 ctx.fillStyle=which?'#76450c':'#005e52';ctx.fillRect(X,Y,148,38);ctx.shadowBlur=0;ctx.fillStyle='#fff';ctx.font='600 23px Segoe UI'
 ctx.fillText((which?'Bài #':'GT #')+f[which?'cmp':'ref'][e[key]][1],X+8,Y+27)
 }
 const goal=[zoom,x0,y0],from=view.cam===cam&&view.img===imgs[cam]?view.at:[1,0,0]
 view={cam,img:imgs[cam],at:from}
 if(from.every((v,k)=>Math.abs(v-goal[k])<.01)){paintAt(...goal);return}
 const start=performance.now(),dur=650
 const step=now=>{
  if(ticket!==seq)return
  const u=Math.min(1,(now-start)/dur),k=u*u*(3-2*u)
  paintAt(...goal.map((g,n)=>from[n]+(g-from[n])*k))
  if(u<1)requestAnimationFrame(step)
 }
 step(start)
 }
 if(imgs.every(im=>im.complete&&im.naturalWidth))render()
 else Promise.allSettled(imgs.map(im=>im.decode())).then(render)
 for(let i=1;i<=2&&sensor+i<F.length;i++)getImages(sensor+i)
}
function chooseCam(f,e){
 const ch=e.ref_idx!=null?0:1,k=ch?e.cmp_idx:e.ref_idx
 let best=0,chosen=front(f)
 f.proj.forEach((pr,j)=>{
 const pts=pr[ch][k];if(!pts)return
 const x=pts.filter((_,k)=>k%2===0),y=pts.filter((_,k)=>k%2)
 const area=Math.max(0,Math.min(1600,Math.max(...x))-Math.max(0,Math.min(...x)))*Math.max(0,Math.min(900,Math.max(...y))-Math.max(0,Math.min(...y)))
 if(area>best){chosen=j;best=area}
 })
 return chosen
}
const num=value=>Number(value).toLocaleString('vi-VN',{maximumFractionDigits:4})
const byFrame=[],counts=new Map()
let inspectTarget=false,reviewing=false,onlyHere=false,filter='',filtered=[],focusId=null
const objectName=e=>(labels[e.label]||e.label||'Vật thể')+(e.track!=null&&e.track!==-1?' #'+e.track:' · hộp '+((e.ref_idx??e.cmp_idx)+1))
function desc(it){return descriptions[it.kind]||[it.kind,it.issue.detail,'Kiểm tra lại khung này.']}
function title(it){return (it.warning?'Lưu ý · ':'')+desc(it)[0]+' · '+objectName(it.issue)}
function detail(it){
 const e=it.issue,q=d.grade?.thresholds
 switch(it.kind){
  case 'class':return (labels[e.st_label]||e.st_label)+' trong bài → '+(labels[e.label]||e.label)+' theo '+lower(RN)
  case 'yaw':return 'Lệch '+num(e.yaw_err_deg)+'°'+(q?' · tối đa '+num(q.yaw_ok_deg)+'°':'')
  case 'pos':return 'IoU 3D '+num(e.iou_3d)+(q?' · cần ≥ '+num(q.tp_iou_3d[e.label]??.5):'')
  case 'bottom':return 'Đáy '+(e.dz_cm>0?'cao':'thấp')+' hơn '+num(Math.abs(e.dz_cm))+' cm'+(q?' · tối đa '+num(q.bottom_ok_m*100)+' cm':'')
  case 'idsw':return e.detail
  case 'miss':return 'Thiếu hộp trong bài'+(!F[it.i].cmp.some(b=>b[8]!=='fill')?' · khung trống':'')
  case 'fp':return 'Không có hộp tương ứng trong '+lower(RN)
  default:return e.detail||''
 }
}
function browse(on){
 reviewing=on
 $('camTitle').setAttribute('aria-pressed',!on)
 $('browse').setAttribute('aria-pressed',on)
 $('review').hidden=!on
 $('maincam').hidden=on||!F[index].cams.length
 $('cams').hidden=on||F[index].cams.length<2
 if(on){run(false);renderCases()}
 else photo()
}
function renderCases(){
 filtered=(onlyHere?byFrame[index]:all).filter(l=>!filter||l.kind===filter)
 for(const id of ['backIssue','next'])$(id).disabled=!filtered.length
 $('here').setAttribute('aria-pressed',onlyHere)
 if(!reviewing)return
 const frag=document.createDocumentFragment()
 let last=-1
 for(const l of filtered){
  if(last!==l.i){
   const label=document.createElement('strong')
   label.textContent='Khung '+l.i+' · '+F[l.i].id
   frag.append(label);last=l.i
  }
  const b=document.createElement('button'),sub=document.createElement('small')
  b.id='error-'+l.id;b.dataset.kind=l.kind
  b.append(title(l));sub.textContent=detail(l);b.append(sub)
  b.onclick=()=>jump(l);frag.append(b)
 }
 if(!filtered.length)frag.append('Không có lỗi theo bộ lọc này.')
 $('cases').replaceChildren(frag);syncCases()
}
function syncCases(){
 if(!reviewing)return
 const list=$('cases')
 list.querySelector('[aria-current]')?.removeAttribute('aria-current')
 const row=active&&$('error-'+active.id)
 if(!row)return
 row.setAttribute('aria-current','true')
 const y=row.offsetTop-list.scrollTop
 if(y<34||y+row.offsetHeight>list.clientHeight)list.scrollTop=row.offsetTop-35
}
function adjacent(step){
 const pos=filtered.indexOf(active)
 if(pos<0)return step>0?filtered.find(l=>l.i>=index)||filtered[0]:filtered.findLast(l=>l.i<=index)||filtered.at(-1)
 return filtered[(pos+step+filtered.length)%filtered.length]
}
function note(){
 const a=active,f=F[index],stats=f.stats,here=byFrame[index]
 $('note').classList.toggle('hot',!!a)
 $('teacherBox').hidden=$('flag').hidden=!a
 $('compare').textContent=mode==='teacher'?(d.kind==='consensus'?'Xem lớp kia':'Xem bài'):(d.kind==='consensus'?'Xem '+lower(RN):'Xem đáp án')
 $('locate').hidden=!a
 $('locate').textContent=inspectTarget?'Bám xe':'Soi lỗi 3D'
 $('locate').setAttribute('aria-pressed',inspectTarget)
 $('legend').hidden=!a||!inspectTarget
 root.classList.toggle('inspecting',!!a&&inspectTarget)
 $('caption').hidden=!!(a&&inspectTarget)
 $('again').hidden=!all.length
 $('again').textContent=a?'Phát lại':'Tới lỗi'
 $('compare').hidden=d.preview||!f.graded
 $('frameStats').textContent=f.id+' · '+(d.preview?f.ref.filter(b=>b[8]!=='fill').length+' hộp đáp án':!f.graded?'Ngoài phạm vi chấm':
   f.conf?f.ref.filter(b=>b[8]!=='fill').length+' hộp đáp án · '+here.length+' chỗ cần xem':
   here.filter(l=>!l.warning).length+' lỗi'+(stats?' · TP '+stats.tp+' · FN '+stats.fn+' · FP '+stats.fp:''))
 $('frameStats').title=stats?'Đáp án '+stats.gt+' · Bài làm '+stats.student+' · Ghép cặp '+stats.matched:''
 $('next').textContent='Tiếp'+(a&&filtered.includes(a)?' '+(filtered.indexOf(a)+1)+'/'+filtered.length:' · lỗi sau')
 if(!a){
  const upcoming=adjacent(1)
  $('reason').textContent=d.preview?'Đáp án · '+d.id:!f.graded?'Khung chưa chấm':here.length?'Không có lỗi thuộc loại đang lọc':'Khung này không có lỗi'
  $('impact').textContent=d.preview?'Chấm bài học viên với đáp án này để xem từng lỗi trên hành trình.':
    !f.graded?'Khung này không được tính vào điểm. Chỉ hiện hộp đáp án.':
    upcoming?'Lỗi tiếp theo ở '+F[upcoming.i].id+' · '+title(upcoming):'Đã xem hết các khung theo bộ lọc.'
  $('fix').textContent=d.localOnly?'Thiếu hành trình xe. Vật thể hiển thị trong hệ tọa độ LiDAR.':
   !d.roads.length?'Thiếu bản đồ nền. Lưới mét thể hiện khoảng cách.':'Kéo để xoay cảnh, cuộn để thu phóng.'
  return
 }
 const [kind,impact,fix]=desc(a)
 const prefix='Khung '+index+' · '+kind
 $('flag').textContent=prefix+(inspectTarget?' · '+objectName(a.issue):playing?' · '+num(rate())+'×':'')
 $('reason').textContent=title(a)
 $('impact').textContent=detail(a)+'. '+impact
 $('fix').textContent=fix+(a.warning?' Đây là lưu ý, không trừ điểm riêng.':'')
 $('bigReason').textContent=f.id+' · '+title(a)
 $('bigImpact').textContent=$('impact').textContent+' '+fix
}
function stamp(x){return String(Math.floor(x/60)).padStart(2,'0')+':'+String(Math.floor(x%60)).padStart(2,'0')+','+Math.floor((x+.00001)*10)%10}
function rate(){
 const normal=+$('speed').value
 return (manual||auto&&active)?Math.min(.25,normal):normal
}
function paint(){
 if(!F)return
 index=0
 while(index<F.length-1&&F[index+1].t<=t+.000001)index++
 const f=F[index],n=F[Math.min(index+1,F.length-1)],u=n===f?0:clamp((t-f.t)/(n.t-f.t),0,1)
 const items=byFrame[index]
 const a=items.find(l=>l.id===focusId)??items.find(l=>!filter||l.kind===filter)??null
 const moved=oldFrame!==index,changed=active!==a
 if(moved||changed){
  active=a;sensor=index;oldFrame=index
  const issue=a&&{ref_idx:a.issue.ref_idx,cmp_idx:a.issue.cmp_idx,kind:a.kind}
  parent.postMessage({type:'m43-position',frame:f.id,issue},location.origin)
  if(a)cam=chooseCam(f,a.issue)
  else if(changed)cam=front(f)
  if(moved){
   $('frame').value=index
   document.querySelectorAll('#pins .pin').forEach(p=>p.classList.toggle('on',+p.dataset.frame===index))
   if(onlyHere)renderCases()
  }
  syncCases();note();photo();prefetch(index)
 }
 $('time').textContent=stamp(t)+' / '+stamp(end)
 $('seek').value=t
 drawWorld(f,n,u,a?.issue,f.graded?mode:'teacher')
}
// Chế độ "Dừng ở lỗi": gặp lỗi thì dừng hẳn, chuyển sang Soi lỗi 3D (hộp đáp án và hộp bài làm
// chồng lên nhau, ảnh camera phóng vào hộp lỗi). Bấm OK (hoặc Enter / Space) mới xem lỗi kế tiếp
// trong cùng khung, hết lỗi của khung thì phát tiếp.
function hold(l){
 held=l;focusId=l.id;inspectTarget=true
 $('ack').hidden=false
 run(false)
}
function acknowledge(){
 if(!held)return
 for(const l of byFrame[held.i])if(l.issue===held.issue)acked.add(l.id)
 const nextHere=byFrame[index].find(l=>!l.warning&&(!filter||l.kind===filter)&&!acked.has(l.id))
 if(nextHere){hold(nextHere);return}
 held=null;$('ack').hidden=true;focusId=null;inspectTarget=false
 run(true)
}
function run(on){
 if(on&&held){acknowledge();return}
 if(!on&&!held)$('ack').hidden=true
 if(on&&t>=end&&end>0){t=0;focusId=null;acked.clear()}
 if(on){
  inspectTarget=false
  if(reviewing)browse(false)
 }
 playing=on&&end>0;prevTime=performance.now();icon('play',playing?'pause':'play')
 $('play').setAttribute('aria-label',playing?'Tạm dừng':'Phát')
 paint();note();photo()
}
function tick(now){
 const dt=clamp((now-prevTime)/1000,0,.14);prevTime=now
 if(playing&&!document.hidden){
  slow=slow*.95+(dt>.026?.05:0)
  if(slow>.6&&!lowQuality){lowQuality=true;lighten();resize()}
  const stop=manual?.start??end
  t=Math.min(stop,t+dt*rate())
  if(t>=stop){
   if(manual){inspectTarget=true;focusId=manual.id;manual=null}
   run(false)
  }else{
   paint()
   if(auto&&!manual&&active&&!active.warning&&!acked.has(active.id))hold(active)
  }
 }else if(flying)paint()
 requestAnimationFrame(tick)
}
function move(to){
 held=null;manual=null;focusId=null;inspectTarget=false;t=clamp(to,0,end);run(false)
}
function jump(l,replay=false){
 if(!l)return
 held=null
 manual=replay?l:null;focusId=l.id;inspectTarget=!replay
 t=replay?Math.max(0,l.start-1.45):l.start
 orbit=0;zoom=1
 setMode(l.kind==='fp'||l.issue.ref_idx==null&&l.issue.cmp_idx!=null?'student':'teacher')
 cam=chooseCam(F[l.i],l.issue)
 if(replay&&t===l.start){manual=null;inspectTarget=true}
 run(!!manual)
}
function setMode(m){
 mode=m;$('ref').setAttribute('aria-pressed',m==='teacher');$('cmp').setAttribute('aria-pressed',m==='student')
 paint();note();photo()
}
function openScene(payload,fid,issue){
 d=payload;F=d.frames;cam=front(F[0])
 end=F.at(-1).t;$('seek').max=end
 for(const id of ['seek','prev','play','step'])$(id).disabled=end===0
 RN=d.refName||'Đáp án';CN=d.cmpName||'Bài học viên'
 $('ref').textContent=d.kind==='consensus'?RN:'Đáp án 3D';$('cmp').textContent=CN
 $('legRef').textContent=RN;$('legCmp').textContent=CN
 $('olegend').innerHTML=legendHtml();$('olegend').hidden=!overlayOn
 $('submission').textContent=d.kind==='consensus'?(d.score!=null?d.score.toFixed(1).replace('.',',')+'/100 · ':'')+d.title+' · '+d.id:
   (d.score!=null?d.score.toFixed(2).replace('.',',')+'/100 · ':'')+d.label+' · '+d.id
 $('submission').title=$('submission').textContent
 const staticEgo=d.localOnly||d.path.length<2
 document.querySelector('.gauge').hidden=$('trace').hidden=staticEgo
 $('caption').textContent=d.roadSource==='lidar'?(d.localOnly?'Khung rời · Mặt đường tính từ LiDAR':'Hành trình và mặt đường tính từ LiDAR'):d.localOnly?'Hệ LiDAR · Không có hành trình':!d.roads.length?'Lưới mét · Thiếu bản đồ':d.name+' · Phố minh họa'
 let boxes=0,errors=0
 F.forEach((f,i)=>{
  const rows=byFrame[i]=[],unique=new Set()
  const warnings=f.warnings||[]
  for(const e of [...f.issues,...warnings]){
   const warning=warnings.includes(e)
   if(!warning)unique.add(e.ref_idx!=null?'r'+e.ref_idx:'c'+e.cmp_idx)
   for(const kind of e.kinds){
    const l={i,start:f.t,issue:e,kind,warning,id:all.length}
    rows.push(l);all.push(l)
    counts.set(kind,(counts.get(kind)||0)+1)
   }
  }
  boxes+=unique.size
  const n=rows.filter(l=>!l.warning).length
  errors+=n
  const count=unique.size+' hộp lỗi'+(warnings.length?' · '+warnings.length+' lưu ý':'')
  $('frame').add(new Option('Khung '+i+(!d.preview?f.graded?' · '+count:' · chưa chấm':''),i))
  if(!rows.length)return
  const pin=document.createElement('button')
  pin.className='pin'
  pin.title=f.id+' · '+count
  pin.dataset.tip='Khung '+i+' · '+count
  pin.dataset.frame=i
  pin.setAttribute('aria-label','Tới khung '+i+', '+count)
  pin.style.left=f.t/Math.max(.001,end)*100+'%'
  pin.style.setProperty('--count',Math.min(16,4+Math.ceil(Math.sqrt(rows.length)*3))+'px')
  pin.onclick=()=>{clearFilters();jump(rows[0])}
  $('pins').append(pin)
 })
 const g=d.grade?.tp!=null?d.grade:null
 $('totals').textContent=g?errors+' lượt lỗi trên '+boxes+' hộp'+(errors<all.length?' · '+(all.length-errors)+' lưu ý':'')+' · '+g.frames_graded+'/'+F.length+' khung đã chấm. '+
 'TP '+g.tp+' · FN '+g.fn+' · FP '+g.fp+(d.tracking?.graded?' · Đổi ID '+d.tracking.id_switches:'')+
 (g.unmatched_student_frames?.length?' · '+g.unmatched_student_frames.length+' khung ngoài đề.':''):
 d.kind==='consensus'?boxes+' hộp cần xem · '+all.length+' mục trên '+F.length+' khung.':
 'Kết quả cũ. Chấm lại để đối chiếu đầy đủ các tiêu chí.'
 $('browse').textContent=boxes+' hộp lỗi'+(all.length>errors?' +':'')
 $('browse').title=errors+' lượt lỗi trên '+boxes+' hộp (một hộp có thể sai nhiều tiêu chí)'
 $('kind').add(new Option('Tất cả ('+all.length+' lượt)',''))
 for(const [k,n] of counts)$('kind').add(new Option((descriptions[k]?.[0]||k)+' ('+n+')',k))
 $('errorNav').hidden=$('lesson').hidden=!all.length
 $('browse').hidden=d.preview
 $('cmp').parentElement.hidden=d.preview||!F.some(f=>f.cmp.length)
 for(const id of ['backIssue','next','lesson'])$(id).disabled=!all.length
 $('lesson').title='Dừng ở '+byFrame.filter(l=>l.length).length+' khung có lỗi, bấm OK để đi tiếp'
 filtered=all
 buildRoad(d)
 const at=F.findIndex(f=>f.id===fid)
 if(at>=0)t=F[at].t
 const target=issue&&byFrame[at]?.find(l=>{
  const e=l.issue
  return issue.ref_idx!==undefined?e.ref_idx===issue.ref_idx&&e.cmp_idx===issue.cmp_idx&&(!issue.kinds||issue.kinds.includes(l.kind)):
    e.label===issue.gt_label&&e.track===issue.gt_track&&Math.abs(e.iou_3d-issue.iou_3d)<.001
 })
 if(target)jump(target)
 else run(at<0&&end>0&&!matchMedia('(prefers-reduced-motion: reduce)').matches)
 if(!F[index].cams.length&&!d.preview)browse(true)
}
function clearFilters(){
 filter=$('kind').value='';onlyHere=false;renderCases()
}
function applyFilter(){
 focusId=null;manual=null;inspectTarget=false;run(false)
 renderCases()
 if(filtered.length)jump(filtered[0])
}
$('kind').onchange=e=>{filter=e.target.value;applyFilter()}
$('here').onclick=()=>{onlyHere=!onlyHere;applyFilter()}
$('browse').onclick=()=>browse(true)
$('camTitle').onclick=()=>browse(false)
$('frame').onchange=e=>move(F[+e.target.value].t)
$('locate').onclick=()=>{
 if(!active)return
 manual=null;inspectTarget=!inspectTarget;orbit=0;zoom=1;t=active.start;run(false)
}
$('again').onclick=()=>jump(active||adjacent(1),!!active)
$('compare').onclick=()=>setMode(mode==='teacher'?'student':'teacher')
$('bigReplay').onclick=()=>$('again').click()
$('magnify').onclick=()=>{closeup=!closeup;photo()}
$('expand').onclick=$('focus').onclick=()=>{
 const large=$('maincam').classList.toggle('large')
 icon('expand',large?'shrink':'full')
}
$('range').onclick=()=>{rangeOn=!rangeOn;$('range').setAttribute('aria-pressed',rangeOn);paint()}
$('overlay').onclick=()=>{overlayOn=!overlayOn;$('overlay').setAttribute('aria-pressed',overlayOn);$('olegend').hidden=!overlayOn;paint()}
$('trace').onclick=()=>{follow=!follow;$('trace').setAttribute('aria-pressed',follow);$('caption').hidden=!follow;paint()}
function present(value){
 document.body.classList.toggle('present',value)
 $('present').setAttribute('aria-pressed',value);$('presentName').textContent=value?'Thoát trình chiếu':'Trình chiếu'
 if(value){if(reviewing)browse(false);document.body.classList.remove('wide');$('wide').setAttribute('aria-pressed',false)}
 resize()
}
$('present').onclick=()=>present(!document.body.classList.contains('present'))
window.addEventListener('resize',()=>{if(innerWidth<=1050&&document.body.classList.contains('present'))present(false)})
$('backIssue').onclick=()=>jump(adjacent(-1))
$('next').onclick=()=>jump(adjacent(1))
$('play').onclick=()=>run(!playing)
$('prev').onclick=()=>move(F[Math.max(0,index-1)].t)
$('step').onclick=()=>move(F[Math.min(F.length-1,index+1)].t)
$('seek').oninput=e=>move(+e.target.value)
$('ref').onclick=()=>setMode('teacher');$('cmp').onclick=()=>setMode('student')
$('top').onclick=()=>{topView=!topView;$('top').setAttribute('aria-pressed',topView);orbit=0;zoom=1;paint()}
$('reset').onclick=()=>{inspectTarget=false;note();topView=false;orbit=0;zoom=1;$('top').setAttribute('aria-pressed',false);paint()}
$('wide').onclick=()=>{if(document.body.classList.contains('present'))present(false);$('wide').setAttribute('aria-pressed',document.body.classList.toggle('wide'));resize()}
$('lesson').onclick=()=>{auto=!auto;$('lesson').setAttribute('aria-pressed',auto);acked.clear();if(!auto){manual=null;if(held){held=null;$('ack').hidden=true}}note()}
$('ack').onclick=acknowledge
$('speed').onchange=note
$('full').onclick=async()=>{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}
document.addEventListener('keydown',e=>{
 if(e.code==='Escape'){
   if($('maincam').classList.contains('large'))$('expand').click()
   else if(document.body.classList.contains('present'))present(false)
   else tellStudio('m43-close')
   return
 }
 if(e.code==='KeyP'&&innerWidth>1050&&!e.ctrlKey&&!e.altKey){$('present').click();return}
 if(e.code==='Space'&&e.target.matches('button')||e.target.matches('select,input')||e.altKey||e.ctrlKey)return
 if(held&&(e.code==='Enter'||e.code==='NumpadEnter')){e.preventDefault();acknowledge();return}
 const key={Space:'play',ArrowLeft:'prev',ArrowRight:'step',KeyC:'compare',KeyN:'next',KeyO:'overlay'}[e.code]
 if(key){e.preventDefault();$(key).click()}
})
new ResizeObserver(resize).observe(root)
window.addEventListener('message',event=>{
 if(parent===window||event.source!==parent||event.origin!==location.origin||event.data?.type!=='m43-drive'||F)return
 try{
   openScene(event.data.drive,event.data.frame,event.data.issue);resize();requestAnimationFrame(tick)
   $('loader').hidden=true
   tellStudio('m43-ready')
 }catch(err){console.error(err);failDrive()}
})
