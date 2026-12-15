const labels={car:'Ô tô con',suv:'Xe SUV',truck:'Xe tải',bus:'Xe buýt',motorcycle:'Xe máy',pedestrian:'Người đi bộ',bicycle:'Xe đạp',traffic_cone:'Cọc tiêu',cone:'Cọc tiêu',barrier:'Rào chắn','movable_object.barrier':'Rào chắn',construction_vehicle:'Xe công trình',trailer:'Rơ-moóc'}
const descriptions={
 swap:['Kiểm tra dài/rộng','Có dấu hiệu đảo chiều dài và chiều rộng.','Đối chiếu cạnh dài với trục dọc của vật thể.'],
 noid:['Thiếu ID','Khó nối hộp này với cùng vật thể ở khung kế tiếp.','Kiểm tra track_id trước khi xuất bài.'],
 miss:['Bỏ sót vật thể','Thiếu nhãn đối tượng có thật trong cảnh.','Đối chiếu hai khung liền kề, bổ sung hộp và giữ đúng Track ID.'],
 fp:['Vẽ thừa vật thể','Đặt hộp ở vị trí không có đối tượng thực tế.','Kiểm tra các góc camera và LiDAR gốc trước khi xóa hộp.'],
 class:['Sai phân loại','Gán nhầm lớp đối tượng giữa hai loại phương tiện/vật thể.','Kiểm tra góc camera rõ nhất rồi sửa nhãn lớp.'],
 yaw:['Sai hướng quay','Mũi xe hoặc hướng cơ thể bị xoay lệch so với thực tế.','Đối chiếu đầu và đuôi qua các khung liên tiếp rồi xoay lại hộp.'],
 pos:['Sai vị trí','Tâm hoặc vùng bao hộp 3D lệch khỏi cụm điểm thực tế.','Căn lại tâm và kích thước hộp theo cụm điểm LiDAR.'],
 bottom:['Sai độ cao đáy','Đáy hộp không khớp mặt đường (bị trôi nổi hoặc chìm).','Kiểm tra mặt cắt cạnh bên và điều chỉnh đáy hộp sát mặt đường.'],
 empty:['Khung trống','Toàn bộ vật thể của khung này bị thiếu trong bài nộp.','Kiểm tra lại khung và dữ liệu xuất từ CVAT.'],
 idsw:['Sai Track ID / Đổi ID','Một vật thể bị tách thành hai danh tính khác nhau qua các khung.','Theo dõi cùng vật thể qua các khung, khôi phục Track ID cũ.'],
 review:['Độ tin cậy thấp','Các bài vẽ chưa thống nhất về hộp này nên cần xét duyệt.','Xem camera, mô phỏng 3D và LiDAR gốc trước khi phê duyệt.'],
 minority:['Thiểu số người vẽ','Chỉ một số ít người vẽ vật này nên chưa đưa vào đáp án đồng thuận.','Kiểm tra trên 6 camera và LiDAR gốc để quyết định giữ hay bỏ.'],
 size:['Sai kích thước','Dài, rộng hoặc cao nằm ngoài khoảng hợp lý hoặc lệch đáp án.','Đo lại theo cụm điểm LiDAR và đối chiếu camera.'],
 resize:['Đổi kích thước','Cùng một vật nhưng kích thước thay đổi bất thường giữa các khung.','Giữ một kích thước thống nhất cho toàn bộ Track ID.'],
 flip:['Lật hướng 180°','Hướng xoay đảo gần 180° chỉ sau một khung.','Đối chiếu đầu và đuôi xe ở các khung liền kề.'],
 turn:['Xoay quá nhanh','Xe xoay hướng vượt mức vật lý hợp lý giữa hai khung.','Kiểm tra hướng quay ở khung trước và sau.'],
 jump:['Dịch chuyển bất thường','Vật thể nhảy vị trí nhanh bất thường giữa hai khung.','Kiểm tra xem Track ID có bị gán nhầm sang vật thể khác không.'],
 backward:['Ngược chiều di chuyển','Xe đang chạy nhưng hướng hộp quay ngược chiều đi.','Xoay hộp 180° cho đúng hướng mũi xe.'],
 hollow:['Hộp rỗng','Gần như không có điểm LiDAR trong hộp.','Di chuyển hộp về đúng cụm điểm vật thể hoặc xóa hộp thừa.']
}

let RN='Đáp án',CN='Bài học viên'
let consensusView='',canSwitch=true
const consensusNames={high:'Tin cậy cao',medium:'Tin cậy vừa',low:'Tin cậy thấp',minority:'Thiểu số người vẽ',matched:'Khớp',clean:'Không có cờ',flagged:'Có cảnh báo',difference:'Khác biệt',included:'Trong bản gộp',unpaired:'Chưa ghép'}
const safeText=t=>{const s=document.createElement('span');s.textContent=t;return s.innerHTML}
const lower=t=>t.charAt(0).toLowerCase()+t.slice(1)

function legendHtml(){
 const row=(c,t)=>'<span><i style="--c:'+c+'"></i>'+safeText(t)+'</span>'
 if(consensusView==='overview')return '<b>Độ tin cậy bản gộp</b>'+row('#16d96b','Tin cậy cao')+row('#ffb000','Tin cậy vừa')+row('#ff2338','Tin cậy thấp · cần xem')+(F?.some(f=>f.cmp.length)?row('#a45cff','Thiểu số người vẽ'):'')
 if(consensusView==='flags')return '<b>Kiểm tra từng hộp</b>'+row('#ff6a1f','Có cảnh báo')+row('#1fd8ff','Không có cờ')
 if(viewMode==='compare')return '<b>So sánh 2 lớp</b>'+row('#1fd8ff',RN)+row('#ffa336',CN)+row('#ff2338','Bỏ sót')+row('#e23cf5','Vẽ thừa')
 return '<b>Chú thích khung nhãn</b>'+row('#16d96b','Khớp')+row('#ff6a1f','Sai vị trí / hướng / loại')+row('#e23cf5','Vẽ thừa')+row('#ff2338','Bỏ sót')+row('#1fd8ff',RN)
}

const icons={
 range:'M12 12m-2 0a2 2 0 1 0 4 0a2 2 0 1 0-4 0M12 12m-6 0a6 6 0 1 0 12 0a6 6 0 1 0-12 0M12 12m-10 0a10 10 0 1 0 20 0a10 10 0 1 0-20 0',
 trace:'M6 20c-4-9 12-8 10-16M17 20c-4-5 5-8 4-16M12 20v-2m-1-3 2-2m3-3 1-2',
 shrink:'M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6',
 full:'M4 9V4h5 M15 4h5v5 M20 15v5h-5 M9 20H4v-5',
 reset:'M3 12a9 9 0 1 0 3-6.7L3 8m0-5v5h5',
 wide:'M3 4h18v16H3z M15 4v16',
 overlay:'M4 8h10v10H4z M10 4h10v10h-4 M10 4v4',
 prev:'M5 5v14M19 5L8 12l11 7z',step:'M19 5v14M5 5l11 7-11 7z',pause:'M6 5h4v14H6z M14 5h4v14h-4z',play:'M6 4l13 8-13 8z'
}
function icon(id,key=id){const el=$(id);if(el)el.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+icons[key]+'"/></svg>'}
for(let id of ['full','reset','prev','step'])icon(id)
icon('expand','full')

const cameraLabels={CAM_FRONT_LEFT:'Trước trái',CAM_FRONT:'Phía trước',CAM_FRONT_RIGHT:'Trước phải',CAM_BACK_LEFT:'Sau trái',CAM_BACK:'Phía sau',CAM_BACK_RIGHT:'Sau phải',image_0:'Phía trước'}
let view={cam:-1,img:null,at:[1,0,0]},held=null,acked=new Set(),slow=0,d,F,t=0,index=0,mode='teacher',playing=false,auto=false,cam=0,prevTime=0,all=[],manual=null,replayEnd=null,active=null,end=0,cache=new Map(),seq=0,oldFrame=-1
let tiles=[],tileImgs=[],names=[],cameraKey='',camsExpanded=false,lastIdlePaint=0

function front(f){
 return Math.max(0,f.cams.findIndex(c=>/^(CAM_FRONT|image_0)\./i.test(c)))
}
function setupCameras(f){
 const key=JSON.stringify(f.cams)
 if(key===cameraKey)return
 cameraKey=key
 names=f.cams.map(c=>cameraLabels[c.split('.')[0]]||c.split('.')[0])
 $('camTitle').textContent=names.length?names.length+' camera':'Thiếu ảnh'
 if(consensusView)$('camTitle').disabled=!names.length
 $('cams').replaceChildren()
 tileImgs=[]
 tiles=names.map((name,k)=>{
  const b=document.createElement('button'),label=document.createElement('span'),im=new Image()
  im.decoding='async'
  b.className='tile';label.textContent=name;b.append(im,label)
  b.onclick=()=>{cam=k;photo()}
  $('cams').append(b);tileImgs.push(im);return b
 })
 syncCamVisibility(f)
 if(cam>=names.length)cam=front(f)
}
function syncCamVisibility(f){
 const hasCams=!!f?.cams?.length
 const hideAll=reviewing||!hasCams
 $('camCollapseBar').hidden=hideAll||names.length<2
 $('maincam').hidden=hideAll
 $('cams').hidden=hideAll||!camsExpanded||names.length<2
 $('toggleCams').textContent=camsExpanded?'Thu gọn '+names.length+' cam':'Mở '+names.length+' cam'
 $('toggleCams').setAttribute('aria-pressed',camsExpanded)
}

const clamp=(i,a,b)=>Math.max(a,Math.min(b,i))
let sensor=0,closeup=true,prefetchTimer=null
function getImages(i){
 if(!F||i<0||i>=F.length)return []
 if(!cache.has(i)){
  const list=F[i].urls.map(url=>{const im=new Image();im.decoding='async';im.src=url;return im})
  cache.set(i,list)
 }
 for(const k of cache.keys())if(k<sensor-3||k>sensor+7)cache.delete(k)
 return cache.get(i)
}
function prefetch(i){
 if(prefetchTimer){clearTimeout(prefetchTimer);prefetchTimer=null}
 let nextIdx=i+1
 const step=()=>{
  prefetchTimer=null
  if(!F||nextIdx>Math.min(F.length-1,i+5))return
  if(!cache.has(nextIdx)){
   const list=getImages(nextIdx)
   // Decode main front camera silently off-thread so playback never stalls on JPEG decode
   const fc=front(F[nextIdx])
   if(list[fc]?.decode)list[fc].decode().catch(()=>{})
  }
  nextIdx++
  prefetchTimer=setTimeout(step,24)
 }
 prefetchTimer=setTimeout(step,12)
}
function photo(){
 const ticket=++seq,imgs=getImages(sensor),f=F?.[index],e=active?.issue
 if(!f)return
 setupCameras(f)
 if(!imgs.length||reviewing)return
 const projections=f.proj
 const focusEl=$('focus')
 const wantW=$('maincam').classList.contains('large')?1280:640
 const wantH=wantW===1280?720:360
 if(focusEl.width!==wantW){focusEl.width=wantW;focusEl.height=wantH}
 const scale=wantW/800
 const ctx=focusEl.getContext('2d')
 // Update persistent thumbnail <img> src only when URL actually changed (zero DOM node replacement!)
 for(let k=0;k<tiles.length;k++){
  tiles[k].setAttribute('aria-pressed',cam===k)
  const u=f.urls[k]||''
  if(camsExpanded&&tileImgs[k]&&tileImgs[k].dataset.u!==u){
   tileImgs[k].dataset.u=u
   tileImgs[k].src=u
  }
 }
 function render(){
  if(ticket!==seq)return
  const mainImg=imgs[cam]
  if(!mainImg?.naturalWidth){
   ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,focusEl.width,focusEl.height)
   $('camName').textContent=names[cam]+' · Đang tải ảnh…';$('magnify').hidden=true
   return
  }
  let which=mode==='teacher'||!f.graded?0:1, key=which?'cmp_idx':'ref_idx'
  let uv=e&&projections[cam]?.[which]?.[e[key]]
  let box=e&&(projections[cam]?.[0]?.[e.ref_idx]||projections[cam]?.[1]?.[e.cmp_idx])
  let zoom=1,x0=0,y0=0
  if(box&&closeup&&!playing){
   const X=box.filter((_,k)=>!(k%2)),Y=box.filter((_,k)=>k%2)
   const w=Math.max(...X)-Math.min(...X),h=Math.max(...Y)-Math.min(...Y)
   zoom=clamp(Math.min(680/w,378/h),1,3.45)
   x0=clamp((Math.max(...X)+Math.min(...X))/4-400/zoom,0,800-800/zoom)
   y0=clamp((Math.max(...Y)+Math.min(...Y))/4-225/zoom,0,450-450/zoom)
  }
  const paintAt=(zoom,x0,y0)=>{
   view.at=[zoom,x0,y0]
   ctx.setTransform(scale,0,0,scale,0,0);ctx.shadowBlur=0
   ctx.drawImage(mainImg,-x0*zoom,-y0*zoom,800*zoom,450*zoom)
   $('camName').textContent=names[cam]+(zoom>1.01?' · '+zoom.toFixed(1).replace('.',',')+'×':e&&!box?' · Không thấy hộp ở góc này':'')
   $('magnify').hidden=!box||playing
   $('magnify').textContent=zoom>1.01?'Toàn cảnh':'Phóng to'
   const cube=(raw,width,color,alpha)=>{
    const q=raw.map((p,k)=>(p-2*(k%2?y0:x0))*zoom),pt=i=>[q[i*2]/2,q[i*2+1]/2]
    ctx.globalAlpha=alpha;ctx.lineWidth=width;ctx.strokeStyle=color;ctx.shadowColor='#000';ctx.shadowBlur=alpha<1||playing?0:3
    ctx.beginPath()
    for(let k=0;k<8;k++){
     ctx.moveTo(...pt(k));ctx.lineTo(...pt((k+1)%4+(k>=4?4:0)))
     if(k<4){ctx.moveTo(...pt(k));ctx.lineTo(...pt(k+4))}
    }
    ctx.stroke();ctx.globalAlpha=1
    return q
   }
   if(viewMode==='compare'){
    if(showLayerRef)for(const [k,raw] of Object.entries(projections[cam]?.[0]||{}))cube(raw,1.7,'#50ffde',e&&+k===e.ref_idx?1:.62)
    if(showLayerCmp)for(const [k,raw] of Object.entries(projections[cam]?.[1]||{}))cube(raw,1.7,'#ffe15d',e&&+k===e.cmp_idx?1:.62)
   }else{
    const color=which?'#ffe15d':'#50ffde'
    for(const [k,raw] of Object.entries(projections[cam]?.[which]||{}))if(!e||+k!==e[key])cube(raw,1.6,color,.62)
    if(uv){
     uv=cube(uv,2.6,color,1)
     const xs=uv.filter((_,i)=>i%2===0).map(x=>x/2),ys=uv.filter((_,i)=>i%2).map(y=>y/2)
     let X=clamp(Math.min(...xs),3,648),Y=clamp(Math.min(...ys)-42,3,410)
     ctx.fillStyle=which?'#76450c':'#005e52';ctx.fillRect(X,Y,148,38);ctx.shadowBlur=0;ctx.fillStyle='#fff';ctx.font='600 23px Segoe UI'
     const track=f[which?'cmp':'ref'][e[key]][1]
     const short=consensusView==='reference'?(which?'Bản gộp':'Tham chiếu'):consensusView==='overview'?(which?'Thiểu số':'Bản gộp'):consensusView==='flags'||which?'Bài':consensusView?'Đồng thuận':'GT'
     ctx.fillText(short+(track>=0?' #'+track:''),X+8,Y+27,132)
    }
   }
  }
  const goal=[zoom,x0,y0],from=view.cam===cam&&view.img===mainImg?view.at:[1,0,0]
  view={cam,img:mainImg,at:from}
  if(playing||from.every((v,k)=>Math.abs(v-goal[k])<.01)){paintAt(...goal);return}
  const start=performance.now(),dur=380
  const step=now=>{
   if(ticket!==seq||playing)return
   const u=Math.min(1,(now-start)/dur),k=u*u*(3-2*u)
   paintAt(...goal.map((g,n)=>from[n]+(g-from[n])*k))
   if(u<1)requestAnimationFrame(step)
  }
  step(start)
 }
 const activeImg=imgs[cam]
 if(activeImg?.complete&&activeImg.naturalWidth)render()
 else if(activeImg){
  activeImg.addEventListener('load',render,{once:true})
  activeImg.addEventListener('error',render,{once:true})
 }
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
function title(it){return (consensusView?consensusNames[it.kind]||desc(it)[0]:(it.warning?'Lưu ý · ':'')+desc(it)[0])+' · '+objectName(it.issue)}
function inFilter(l){return !filter||l.kind===filter||filter==='pending'&&l.pending}

function reviewRows(f,i){
 const notes=new Map(),pairs=new Map(f.matched||[]),used=new Set()
 for(const e of [...f.issues,...(f.warnings||[])]){
   if(e.ref_idx!=null&&e.cmp_idx!=null)pairs.set(e.ref_idx,e.cmp_idx)
   const k=e.ref_idx==null?'c'+e.cmp_idx:'r'+e.ref_idx
   if(!notes.has(k))notes.set(k,[])
   notes.get(k).push(e)
 }
 const rows=[]
 function add(r,c){
   const b=f.ref[r]||f.cmp[c]
   if(!b||b[8]==='fill')return
   if(c!=null)used.add(c)
   const flags=[...(r==null?[]:notes.get('r'+r)||[]),...(c==null?[]:notes.get('c'+c)||[])]
   const kinds=[...new Set(flags.flatMap(e=>e.kinds))]
   const conf=f.conf?.[r],overview=consensusView==='overview'
   let kind
   if(overview)kind=r==null?'minority':conf?.[2]||'included'
   else if(consensusView==='flags')kind=flags.length?'flagged':'clean'
   else kind=flags.length?'difference':r!=null&&c!=null?'matched':'unpaired'
   const pending=flags.length>0||['low','minority','unpaired'].includes(kind)
   const issue={...flags[0],ref_idx:r,cmp_idx:c,label:b[0],track:b[1],kinds}
   const item={i,start:f.t,issue,kind,conf,flags,pending}
   rows.push(item)
 }
 f.ref.forEach((b,r)=>add(r,pairs.get(r)??null))
 f.cmp.forEach((b,c)=>{if(!used.has(c))add(null,c)})
 rows.sort((a,b)=>Number(b.pending)-Number(a.pending))
 for(const l of rows){
   l.id=all.length;all.push(l)
   counts.set(l.kind,(counts.get(l.kind)||0)+1)
 }
 return rows
}
function summary(l){
 const notes=l.flags.map(e=>e.detail||e.kinds.map(k=>descriptions[k]?.[0]||k).join(', '))
 if(l.conf){
   const [votes,total,level,why,iou]=l.conf
   const parts=[votes+'/'+total+' phiếu']
   if(Number.isFinite(iou))parts.push('IoU TB '+num(iou))
   if(!notes.length&&typeof why==='string'&&why)parts.push(why)
   return [...parts,...notes].join(' · ')
 }
 if(notes.length)return notes.join(' · ')
 return {matched:'Hai lớp có hộp tương ứng',clean:'Chưa phát hiện bất thường',unpaired:'Không có thông tin ghép cặp'}[l.kind]||''
}
function detail(it){
 if(consensusView)return summary(it)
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
 syncCamVisibility(F[index])
 if(on){run(false);renderCases()}
 else photo()
}
function renderCases(){
 filtered=(onlyHere?byFrame[index]:all).filter(inFilter)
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
 if(!filtered.length)frag.append(consensusView?'Không có hộp phù hợp. Đổi bộ lọc hoặc chọn khung khác.':'Không có lỗi theo bộ lọc này.')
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

function setViewMode(m){
 viewMode=m
 shadowDirty=true
 for(const btn of document.querySelectorAll('#modeBar button'))btn.setAttribute('aria-pressed',btn.dataset.mode===m)
 const cmpMode=(m==='compare')
 $('compareLayers').hidden=!cmpMode
 root.classList.toggle('hasCompareBar',cmpMode)
 $('olegend').innerHTML=legendHtml()
 $('olegend').hidden=!(m==='inspect'||m==='compare'||(m==='lidar'&&overlayOn))
 if(m==='compare'){
  showLayerRef=$('chkRef').checked;showLayerCmp=$('chkCmp').checked
 }
 paint();note();photo()
}
function setCamMode(cm){
 camMode=cm
 for(const btn of document.querySelectorAll('#camBar button'))btn.setAttribute('aria-pressed',btn.dataset.cam===cm)
 if(cm!=='target'){orbit=0;pitchBias=0;panX=0;panZ=0;zoom=1}
 else{orbit=0;pitchBias=0;zoom=1}
 if(cm!=='target'&&inspectTarget){inspectTarget=false;note()}
 paint()
}
function updateEnvMeta(caps){
 if(!caps)return
 const el=$('envNotice')
 if(el){
  el.textContent=caps.notice||''
  el.hidden=!caps.notice
 }
}
function selectClickedRow(row,found){
 pickedObj=found
 if(consensusView){filter=$('kind').value='';renderCases()}
 jump(row)
}
function showPickedInfo(found){
 const b=found.box
 const deg=Math.round(((b[4]*180/Math.PI)%360+360)%360)
 $('reason').textContent='Đang theo dõi · '+(labels[b[0]]||b[0])+(b[1]>=0?' #'+b[1]:'')
 $('impact').textContent='Khung '+index+' ('+F[index].id+') · Dài '+num(b[5])+'m × Rộng '+num(b[6])+'m × Cao '+num(b[7])+'m · Hướng '+deg+'°'
 $('simImpact').hidden=true
 $('fix').textContent='Kéo trái để xoay quanh vật thể, cuộn để thu phóng, bấm "Sau xe" để quay lại góc bám xe.'
}

function consensusNote(a,f,here){
 const pending=here.filter(l=>l.pending).length
 const selected=a?.issue
 const hasRef=selected?.ref_idx!=null,hasCmp=selected?.cmp_idx!=null
 $('frameStats').textContent=f.id+' · '+here.length+' hộp · '+pending+' cần xem'
 $('note').classList.toggle('hot',!!a?.pending)
 $('flag').classList.toggle('accepted',!a?.pending)
 $('flag').hidden=!a||!inspectTarget
 $('legend').hidden=!a||!inspectTarget
 $('legRef').hidden=!hasRef;$('legCmp').hidden=!hasCmp
 $('compare').hidden=!a||!canSwitch||!hasRef||!hasCmp
 $('compare').textContent=consensusView==='compare'?(mode==='teacher'?'Xem bài học viên':'Xem đồng thuận'):(mode==='teacher'?'Xem lớp 2':'Xem lớp 1')
 $('compare').title=mode==='teacher'?CN:RN
 $('again').hidden=true
 $('locate').textContent=inspectTarget?'Toàn cảnh':'Soi hộp 3D'
 $('next').textContent='Hộp sau'+(a&&filtered.includes(a)?' '+(filtered.indexOf(a)+1)+'/'+filtered.length:' ›')
 if(!a){
   $('reason').textContent=here.length?'Chưa có hộp đúng bộ lọc':'Khung này trống'
   $('impact').textContent='Đổi bộ lọc độ tin cậy hoặc chọn khung khác để tiếp tục.'
   $('simImpact').hidden=true
   $('fix').textContent=''
   return
 }
 const e=a.issue
 $('flag').textContent='Khung '+index+' · '+title(a)
 $('reason').textContent=title(a)
 $('impact').textContent=summary(a)
 $('simImpact').hidden=true
 const dims=(b)=>b.slice(5,8).map(num).join(' × ')+' m'
 const parts=[]
 if(hasRef)parts.push((hasCmp?RN+': ':'')+dims(f.ref[e.ref_idx]))
 if(hasCmp)parts.push((hasRef?CN+': ':'')+dims(f.cmp[e.cmp_idx]))
 $('fix').textContent='Kích thước (D × R × C): '+parts.join('  |  ')
 $('bigReason').textContent=title(a)
 $('bigImpact').textContent=summary(a)+' · '+$('fix').textContent
}

function note(){
 const a=active,f=F[index],stats=f.stats,here=byFrame[index]
 $('note').classList.toggle('hot',!!a)
 $('teacherBox').hidden=$('flag').hidden=!a
 $('compare').textContent=mode==='teacher'?(d.kind==='consensus'?'Xem lớp kia':'Xem bài học viên'):(d.kind==='consensus'?'Xem '+lower(RN):'Xem đáp án chuẩn')
 $('locate').hidden=!a
 $('locate').textContent=inspectTarget?'Về góc bám xe':'Soi lỗi 3D'
 $('locate').setAttribute('aria-pressed',inspectTarget)
 $('legend').hidden=!a||!inspectTarget
 root.classList.toggle('inspecting',!!a&&inspectTarget)
 $('caption').hidden=!!(a&&inspectTarget)
 if(consensusView){consensusNote(a,f,here);return}
 $('again').hidden=!all.length
 $('again').textContent=a?'Phát lại đoạn lỗi':'Tới lỗi đầu'
 $('compare').hidden=d.preview||!f.graded
 $('frameStats').textContent=f.id+' · '+(d.preview?f.ref.filter(b=>b[8]!=='fill').length+' hộp đáp án':!f.graded?'Ngoài phạm vi chấm':
   f.conf?f.ref.filter(b=>b[8]!=='fill').length+' hộp đáp án · '+here.length+' chỗ cần xem':
   here.filter(l=>!l.warning).length+' lỗi'+(stats?' · TP '+stats.tp+' · FN '+stats.fn+' · FP '+stats.fp:''))
 $('frameStats').title=stats?'Đáp án '+stats.gt+' · Bài làm '+stats.student+' · Ghép cặp '+stats.matched:''
 $('next').textContent='Lỗi tiếp'+(a&&filtered.includes(a)?' '+(filtered.indexOf(a)+1)+'/'+filtered.length:' ›')
 if(!a){
  const upcoming=adjacent(1)
  $('reason').textContent=d.preview?'Đáp án · '+d.id:!f.graded?'Khung chưa chấm':here.length?'Không có lỗi thuộc loại đang lọc':'Khung này không có lỗi'
  $('impact').textContent=d.preview?'Chấm bài học viên với đáp án này để xem mô phỏng từng lỗi trên hành trình.':
    !f.graded?'Khung này không được tính vào điểm. Chỉ hiển thị hộp đáp án.':
    upcoming?'Lỗi tiếp theo ở '+F[upcoming.i].id+' · '+title(upcoming):'Đã xem hết các khung theo bộ lọc.'
  $('simImpact').hidden=true
  $('fix').textContent='Bấm ? ở góc trên để xem cách điều khiển và phím tắt.'
  return
 }
 const [kind,impact,fix]=desc(a)
 const prefix='Khung '+index+' · '+kind+(a.issue.track!=null&&a.issue.track!==-1?' · ID #'+a.issue.track:'')
 $('flag').textContent=prefix+(inspectTarget?' · '+objectName(a.issue):playing?' · chậm '+num(rate())+'×':'')
 $('reason').textContent='Khung '+index+' · '+title(a)
 $('impact').textContent=detail(a)+'. '+impact
 $('simImpact').hidden=false
 $('simImpactText').textContent=errorImpactSummary(a.kind,labels[a.issue.label]||a.issue.label).replace(/^Mô phỏng minh họa hậu quả \(không phải kết quả đo thực tế\):\s*/,'')
 $('fix').textContent='Cách sửa: '+fix+(a.warning?' (Lưu ý tham khảo, không trừ điểm riêng.)':'')
 $('bigReason').textContent=f.id+' · '+title(a)
 $('bigImpact').textContent=$('impact').textContent+' | '+errorImpactSummary(a.kind,labels[a.issue.label]||a.issue.label)
}

function stamp(x){return String(Math.floor(x/60)).padStart(2,'0')+':'+String(Math.floor(x%60)).padStart(2,'0')+','+Math.floor((x+.00001)*10)%10}
function rate(){
 const normal=+$('speed').value
 // Discrete non-continuous frames (nominal 0.5s spacing): step calmly at 2.0s/frame at 1x instead of frantic 0.5s thrash!
 if(d?.localOnly)return normal*.25
 // Automatically slow down when playing near or onto an error frame (Section 5)
 if(manual||replayEnd!=null)return Math.min(.25,normal)
 if(active&&!active.warning&&!consensusView)return Math.min(.35,normal)
 return normal
}

function paint(){
 if(!F)return
 index=0
 while(index<F.length-1&&F[index+1].t<=t+.000001)index++
 const f=F[index],n=F[Math.min(index+1,F.length-1)],u=n===f?0:clamp((t-f.t)/(n.t-f.t),0,1)
 const items=byFrame[index]
 const a=items.find(l=>l.id===focusId)??items.find(inFilter)??null
 const moved=oldFrame!==index,changed=active!==a
 if(moved||changed){
  shadowDirty=true
  active=a;sensor=index;oldFrame=index
  const issue=a&&{ref_idx:a.issue.ref_idx,cmp_idx:a.issue.cmp_idx,kind:a.issue.kinds[0]||a.kind}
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
 $('time').textContent=d?.localOnly?('Khung '+(index+1)+' / '+F.length):(stamp(t)+' / '+stamp(end))
 $('seek').value=t
 drawWorld(f,n,u,consensusView&&!inspectTarget?null:a?.issue,f.graded?mode:'teacher')
}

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
  slow=slow*.95+(dt>.032?.05:0)
  if(slow>.68&&gfxQuality!=='low'&&!userQuality){slow=0;lighten();autoLowered()}
  const stop=replayEnd??manual?.start??end
  t=Math.min(stop,t+dt*rate())
  if(t>=stop){
   if(manual){
    inspectTarget=true;focusId=manual.id;manual=null;replayEnd=null
    t=F[active?.i??index].t
   }else{
    replayEnd=null
   }
   run(false)
  }else{
   paint()
   if(auto&&!manual&&replayEnd==null&&active&&!active.warning&&!acked.has(active.id))hold(active)
  }
 }else if(flying){
  paint()
 }else if(errorSim.root.visible&&now-lastIdlePaint>55){
  lastIdlePaint=now;paint()
 }
 requestAnimationFrame(tick)
}
function move(to){
 held=null;manual=null;replayEnd=null;focusId=null;inspectTarget=false;t=clamp(to,0,end);run(false)
}
// Replay plays segment BEFORE and AFTER the error (Section 5)
function jump(l,replay=false){
 if(!l)return
 held=null
 focusId=l.id
 if(replay&&!d.localOnly&&end>0){
  manual=null
  replayEnd=Math.min(end,l.start+1.2)
  inspectTarget=false
  t=Math.max(0,l.start-1.6)
  orbit=0;pitchBias=0;zoom=1
  setMode(l.kind==='fp'||(l.issue.ref_idx==null&&l.issue.cmp_idx!=null)?'student':'teacher')
  cam=chooseCam(F[l.i],l.issue)
  run(true)
  return
 }
 manual=null;replayEnd=null;inspectTarget=true
 t=l.start;orbit=0;pitchBias=0;zoom=1
 setMode(l.kind==='fp'||(l.issue.ref_idx==null&&l.issue.cmp_idx!=null)?'student':'teacher')
 cam=chooseCam(F[l.i],l.issue)
 run(false)
}
function setMode(m){
 if(consensusView&&!canSwitch)m=F.some(f=>f.ref.length)?'teacher':'student'
 mode=m;shadowDirty=true;$('ref').setAttribute('aria-pressed',m==='teacher');$('cmp').setAttribute('aria-pressed',m==='student')
 paint();note();photo()
}

function setupConsensus(){
 document.body.classList.add('consensus')
 const base=F.some(f=>f.ref.length),other=F.some(f=>f.cmp.length)
 canSwitch=base&&other
 if(!base&&other)mode='student'
 $('demoMark').hidden=!d.demo
 if(d.demo)$('demoMark').textContent='DEMO · Bài mô phỏng'
 $('lesson').hidden=true
 $('driveBack').textContent='‹ Quay lại'
 $('kind').setAttribute('aria-label','Lọc hộp theo độ tin cậy hoặc trạng thái')
 $('cases').setAttribute('aria-label','Danh sách hộp theo khung')
 $('backIssue').textContent='‹ Hộp trước'
 $('backIssue').title='Hộp trước'
 $('backIssue').setAttribute('aria-label','Hộp trước')
 $('bigReplay').hidden=true
 $('ref').textContent='1 · '+RN;$('ref').title=RN
 $('cmp').textContent='2 · '+CN;$('cmp').title=CN
 $('chkRefLbl').textContent=RN;$('chkCmpLbl').textContent=CN
 $('legend').classList.add('comparison')
 $('credit').textContent='Xét duyệt 3D đồng thuận · Chuyển 4 chế độ ở thanh trên để xem Mô phỏng thực tế, Kiểm tra nhãn, So sánh hoặc LiDAR gốc.'
 onlyHere=true
 let pending=0
 for(const [i,f] of F.entries()){
  const rows=byFrame[i]=reviewRows(f,i)
  const n=rows.filter(l=>l.pending).length
  pending+=n
  $('frame').add(new Option('Khung '+i+' · '+rows.length+' hộp'+(n?' · '+n+' cần xem':''),i))
  if(!n)continue
  const pin=document.createElement('button')
  pin.className='pin';pin.dataset.frame=i
  pin.dataset.tip=pin.title='Khung '+i+' · '+n+' hộp cần xem'
  pin.setAttribute('aria-label',pin.title);pin.style.left=f.t/Math.max(.001,end)*100+'%'
  pin.style.setProperty('--count',Math.min(16,4+Math.ceil(Math.sqrt(n)*3))+'px')
  pin.onclick=()=>{filter=$('kind').value='';jump(rows[0]);renderCases()}
  $('pins').append(pin)
 }
 $('totals').textContent=F.length+' khung · '+all.length+' hộp · '+pending+' cần xem'
 $('browse').textContent='Danh sách hộp'
 $('kind').add(new Option('Tất cả hộp ('+all.length+')',''))
 if(pending)$('kind').add(new Option('Cần xem ('+pending+')','pending'))
 for(const [k,n] of counts)$('kind').add(new Option((consensusNames[k]||k)+' ('+n+')',k))
 $('errorNav').hidden=!all.length
 $('here').title='Bật để lọc riêng khung hiện tại, tắt để duyệt tất cả các khung'
 filtered=byFrame[0]
}

function resetSceneState(){
 playing=false;held=null;manual=null;replayEnd=null;focusId=null;active=null;pickedObj=null
 acked.clear();byFrame.length=0;all=[];filtered=[];counts.clear()
 filter='';onlyHere=false;inspectTarget=false;oldFrame=-1;t=0;index=0;sensor=0
 consensusView='';canSwitch=true;mode='teacher'
 document.body.classList.remove('consensus')
 $('frame').replaceChildren()
 $('kind').replaceChildren()
 $('pins').replaceChildren()
 $('ack').hidden=true
}

function openScene(payload,fid,issue){
 const keepTime=!!(F&&d&&d.packId===payload.packId&&d.id===payload.id&&!fid)
 const prevT=keepTime?t:0
 const prevCamMode=keepTime?camMode:'chase'
 if(F&&d&&(d.packId!==payload.packId||d.id!==payload.id)){cache.clear();cameraKey=''}
 resetSceneState()
 d=payload;F=d.frames;cam=front(F[0])
 // Trong Studio đã có tab "Camera & BEV" để quay lại: bỏ nút trùng
 $('driveBack').hidden=!!d.embeddedConsensus||parent!==window
 if(d.kind==='consensus')consensusView=d.consensusMode||(F.some(f=>f.conf)?'overview':d.grade?'compare':'flags')
 end=F.at(-1).t;$('seek').max=end
 for(const id of ['seek','prev','play','step'])$(id).disabled=end===0
 $('play').title=d.localOnly?'Tự chuyển từng khung rời (2 giây/khung)':'Phát hoặc dừng hành trình (Space)'
 RN=d.refName||'Đáp án chuẩn';CN=d.cmpName||'Bài học viên'
 $('ref').textContent=RN;$('cmp').textContent=CN
 $('chkRefLbl').textContent=RN;$('chkCmpLbl').textContent=CN
 $('legRef').textContent=RN;$('legCmp').textContent=CN
 $('submission').textContent=d.kind==='consensus'?(d.score!=null?d.score.toFixed(2).replace('.',',')+'/100 · ':'')+d.title+' · '+d.id:
   (d.score!=null?d.score.toFixed(2).replace('.',',')+'/100 · ':'')+d.label+' · '+d.id
 $('submission').title=$('submission').textContent
 const staticEgo=d.localOnly||d.path.length<2
 document.querySelector('.gauge').hidden=$('trace').hidden=staticEgo
 root.classList.toggle('noGauge',staticEgo)
 $('caption').textContent=d.localOnly?'Khung rời · Dựng bề mặt 3D từng khung (không nội suy liên khung)':
   d.roadSource==='lidar'?'Hành trình liên tục · Bề mặt đường & công trình tĩnh từ LiDAR + 6 camera':
   d.name?d.name+' · Môi trường 3D chuẩn hóa':'Môi trường 3D theo dữ liệu đo thực tế'
 if(d.envMeta)updateEnvMeta(d.envMeta)

 // Enable Compare mode button only when 2 layers exist
 const hasCmpLayer=F.some(f=>f.cmp&&f.cmp.length)
 $('mCompare').disabled=$('mCompare').hidden=!hasCmpLayer&&d.preview
 $('mLidar').disabled=$('mLidar').hidden=!F.some(f=>f.cloud)

 if(consensusView)setupConsensus()
 else{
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
   'TP '+g.tp+' · FN '+g.fn+' · FP '+g.fp+(d.tracking?.graded?' · Đổi ID '+d.tracking.id_switches:''):
   'Tổng hợp kết quả đối chiếu trên '+F.length+' khung.'
  $('browse').textContent=boxes+' hộp lỗi'+(all.length>errors?' +':'')
  $('browse').title=errors+' lượt lỗi trên '+boxes+' hộp'
  $('kind').add(new Option('Tất cả ('+all.length+' lượt)',''))
  for(const [k,n] of counts)$('kind').add(new Option((descriptions[k]?.[0]||k)+' ('+n+')',k))
  $('errorNav').hidden=$('lesson').hidden=!all.length
  $('browse').hidden=d.preview
  for(const id of ['backIssue','next','lesson'])$(id).disabled=!all.length
  $('lesson').title='Dừng ở '+byFrame.filter(l=>l.length).length+' khung có lỗi, bấm OK để đi tiếp'
  filtered=all
 }

 // Build road & start async LiDAR environment reconstruction BEFORE initial paint
 buildRoad(d)
 const defaultView=consensusView?(canSwitch&&consensusView==='compare'?'compare':'inspect'):'realistic'
 viewMode=defaultView
 setViewMode(defaultView)
 setCamMode(prevCamMode||'chase')
 if(keepTime)t=clamp(prevT,0,end)

 const at=F.findIndex(f=>f.id===fid)
 if(at>=0)t=F[at].t
 const target=issue&&byFrame[at]?.find(l=>{
  const e=l.issue
  if(consensusView)return issue.ref_idx!=null?e.ref_idx===issue.ref_idx:issue.cmp_idx!=null&&e.cmp_idx===issue.cmp_idx
  return issue.ref_idx!==undefined?e.ref_idx===issue.ref_idx&&e.cmp_idx===issue.cmp_idx&&(!issue.kinds||issue.kinds.includes(l.kind)):
    e.label===issue.gt_label&&e.track===issue.gt_track&&Math.abs(e.iou_3d-issue.iou_3d)<.001
 })
 if(consensusView){
  if(target)jump(target)
  else{inspectTarget=false;run(false)}
  browse(false)
  return
 }
 if(target)jump(target)
 else run(at<0&&end>0&&!d.localOnly&&!matchMedia('(prefers-reduced-motion: reduce)').matches)
 if(!F[index].cams.length&&!d.preview)browse(true)
 applyPrefs()
}

function clearFilters(){filter=$('kind').value='';onlyHere=false;renderCases()}
function applyFilter(){focusId=null;manual=null;replayEnd=null;inspectTarget=false;run(false);renderCases();if(filtered.length)jump(filtered[0])}

// Event bindings
for(const btn of document.querySelectorAll('#modeBar button')){
 btn.onclick=()=>{if(!btn.disabled)setViewMode(btn.dataset.mode)}
}
$('chkRef').onchange=e=>{showLayerRef=e.target.checked;shadowDirty=true;paint();photo()}
$('chkCmp').onchange=e=>{showLayerCmp=e.target.checked;shadowDirty=true;paint();photo()}
for(const btn of document.querySelectorAll('#camBar button')){
 btn.onclick=()=>setCamMode(btn.dataset.cam)
}
$('quality').onchange=e=>{userQuality=true;applyGraphicsQuality(e.target.value);savePrefs()}
$('toggleCams').onclick=()=>{camsExpanded=!camsExpanded;syncCamVisibility(F[index]);savePrefs()}

$('kind').onchange=e=>{filter=e.target.value;applyFilter()}
$('here').onclick=()=>{onlyHere=!onlyHere;applyFilter()}
$('browse').onclick=()=>browse(true)
$('camTitle').onclick=()=>browse(false)
$('frame').onchange=e=>move(F[+e.target.value].t)
$('locate').onclick=()=>{
 if(!active)return
 if(consensusView&&!inspectTarget){jump(active);return}
 manual=null;replayEnd=null;inspectTarget=!inspectTarget;orbit=0;pitchBias=0;zoom=1;t=active.start;run(false)
}
$('again').onclick=()=>jump(active||adjacent(1),!!active)
$('compare').onclick=()=>setMode(mode==='teacher'?'student':'teacher')
$('bigReplay').onclick=()=>$('again').click()
$('magnify').onclick=()=>{closeup=!closeup;photo()}
$('expand').onclick=$('focus').onclick=()=>{
 const large=$('maincam').classList.toggle('large')
 icon('expand',large?'shrink':'full')
 photo()
}
$('range').onclick=()=>{rangeOn=!rangeOn;$('range').setAttribute('aria-pressed',rangeOn);paint();savePrefs()}
$('overlay').onclick=()=>{overlayOn=!overlayOn;$('overlay').setAttribute('aria-pressed',overlayOn);if(viewMode==='lidar')$('olegend').hidden=!overlayOn;paint();savePrefs()}
$('trace').onclick=()=>{follow=!follow;$('trace').setAttribute('aria-pressed',follow);paint();savePrefs()}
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
$('reset').onclick=()=>{inspectTarget=false;pickedObj=null;note();setCamMode('chase')}
$('wide').onclick=()=>{if(document.body.classList.contains('present'))present(false);$('wide').setAttribute('aria-pressed',document.body.classList.toggle('wide'));resize()}
$('lesson').onclick=()=>{auto=!auto;$('lesson').setAttribute('aria-pressed',auto);acked.clear();if(!auto){manual=null;replayEnd=null;if(held){held=null;$('ack').hidden=true}}note()}
$('ack').onclick=acknowledge
$('speed').onchange=()=>{note();savePrefs()}
$('full').onclick=async()=>{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}
document.addEventListener('keydown',e=>{
 if(e.code==='Escape'){
   if(closePops())return
   if($('maincam').classList.contains('large'))$('expand').click()
   else if(document.body.classList.contains('present'))present(false)
   else tellStudio('m43-close')
   return
 }
 if(e.code==='KeyP'&&innerWidth>1050&&!e.ctrlKey&&!e.altKey){$('present').click();return}
 if(e.code==='Space'&&e.target.matches('button')||e.target.matches('select,input')||e.altKey||e.ctrlKey)return
 if(held&&(e.code==='Enter'||e.code==='NumpadEnter')){e.preventDefault();acknowledge();return}
 if(e.key==='?'){e.preventDefault();togglePop('helpBtn');return}
 if(e.code==='KeyV'){e.preventDefault();cycleCam();return}
 const modeKeys={Digit1:'realistic',Digit2:'inspect',Digit3:'compare',Digit4:'lidar'}[e.code]
 if(modeKeys){const btn=document.querySelector(`#modeBar button[data-mode="${modeKeys}"]`);if(btn&&!btn.disabled){e.preventDefault();setViewMode(modeKeys);return}}
 const key={Space:'play',ArrowLeft:'prev',ArrowRight:'step',KeyC:'compare',KeyN:'next',KeyO:'overlay'}[e.code]
 if(key){e.preventDefault();$(key).click()}
})
new ResizeObserver(resize).observe(root)
let loopStarted=false
window.addEventListener('message',event=>{
 if(parent===window||event.source!==parent||event.origin!==location.origin)return
 const msg=event.data
 if(msg?.type==='m43-consensus-preset'&&F){
  if(msg.viewMode&&!document.querySelector(`#modeBar button[data-mode="${msg.viewMode}"]`)?.disabled)setViewMode(msg.viewMode)
  if(msg.camMode)setCamMode(msg.camMode)
  return
 }
 if(msg?.type!=='m43-drive'&&msg?.type!=='m43-drive-switch')return
 if(msg.type==='m43-drive'&&F)return
 try{
   openScene(msg.drive,msg.frame,msg.issue);resize()
   if(!loopStarted){loopStarted=true;requestAnimationFrame(tick)}
   $('loader').hidden=true
   tellStudio('m43-ready')
 }catch(err){console.error(err);failDrive()}
})

/* ===== Gọn nút & nhớ lựa chọn (12/2026) ===== */
let userQuality=false
const PREF_KEY='m43drive.prefs'
function loadPrefs(){try{return JSON.parse(localStorage.getItem(PREF_KEY))||{}}catch{return {}}}
function savePrefs(){
 try{localStorage.setItem(PREF_KEY,JSON.stringify({quality:userQuality?gfxQuality:undefined,speed:$('speed').value,cams:camsExpanded,
  trace:$('trace').getAttribute('aria-pressed')==='true',range:rangeOn,overlay:overlayOn,camMode,viewMode}))}catch{}
}
function applyPrefs(){
 const p=loadPrefs()
 if(p.quality&&p.quality!==gfxQuality){userQuality=true;$('quality').value=p.quality;applyGraphicsQuality(p.quality)}
 if(p.speed&&[...$('speed').options].some(o=>o.value===p.speed))$('speed').value=p.speed
 if(typeof p.cams==='boolean'&&p.cams!==camsExpanded){camsExpanded=p.cams;if(F)syncCamVisibility(F[index])}
 if(typeof p.range==='boolean'&&p.range!==rangeOn)$('range').click()
 if(typeof p.overlay==='boolean'&&p.overlay!==overlayOn)$('overlay').click()
 if(typeof p.trace==='boolean'&&!$('trace').hidden&&p.trace!==follow)$('trace').click()
 if(!consensusView&&p.viewMode&&p.viewMode!==viewMode){const b=document.querySelector(`#modeBar button[data-mode="${p.viewMode}"]`);if(b&&!b.disabled)setViewMode(p.viewMode)}
 if(p.camMode&&p.camMode!=='target'&&p.camMode!==camMode)setCamMode(p.camMode)
}
for(const btn of document.querySelectorAll('#modeBar button,#camBar button'))btn.addEventListener('click',()=>setTimeout(savePrefs))
const CAM_ORDER=['chase','top','cockpit','overview','target']
function cycleCam(){setCamMode(CAM_ORDER[(CAM_ORDER.indexOf(camMode)+1)%CAM_ORDER.length]);savePrefs()}
function closePops(except){
 let closed=false
 for(const [b,p] of [['layersBtn','layersMenu'],['helpBtn','helpPop']]){
  if(b===except||$(p).hidden)continue
  $(p).hidden=true;$(b).setAttribute('aria-expanded','false');closed=true
 }
 return closed
}
function togglePop(b){
 const p=$(b).getAttribute('aria-controls'),open=$(p).hidden
 closePops(b);$(p).hidden=!open;$(b).setAttribute('aria-expanded',String(open))
}
$('layersBtn').onclick=e=>{e.stopPropagation();togglePop('layersBtn')}
$('helpBtn').onclick=e=>{e.stopPropagation();togglePop('helpBtn')}
for(const p of ['layersMenu','helpPop'])$(p).addEventListener('click',e=>e.stopPropagation())
document.addEventListener('pointerdown',e=>{if(!e.target.closest('.pop-wrap'))closePops()})
let gfxToastTimer=null
function autoLowered(){
 $('quality').value=gfxQuality
 const el=$('gfxToast')
 el.textContent='Máy đang chậm: đã tự hạ đồ hoạ xuống '+($('quality').selectedOptions[0]?.textContent.replace('Đồ họa: ','').toLowerCase()||gfxQuality)+'.'
 el.hidden=false;clearTimeout(gfxToastTimer);gfxToastTimer=setTimeout(()=>el.hidden=true,4500)
}
