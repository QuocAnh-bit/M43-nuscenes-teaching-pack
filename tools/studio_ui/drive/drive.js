const T=THREE,pi=Math.PI,V=(...a)=>new T.Vector3(...a),mix=(a,b,u)=>a+(b-a)*u
const yawMix=(a,b,u)=>a+Math.atan2(Math.sin(b-a),Math.cos(b-a))*u
const root=$('world'),renderer=new T.WebGLRenderer({antialias:true,alpha:false,powerPreference:'high-performance'})
renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFShadowMap
renderer.shadowMap.autoUpdate=true
root.prepend(renderer.domElement)
const scene=new T.Scene(),eye=new T.PerspectiveCamera(49,1,.15,300)
scene.background=new T.Color(0xcbdde9)
scene.fog=new T.FogExp2(0xd0e1ee,.011)
const sky=new T.Mesh(new T.SphereGeometry(230,36,24),new T.ShaderMaterial({
 side:T.BackSide,depthWrite:false,
 vertexShader:'varying vec3 dir;void main(){dir=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
 fragmentShader:`varying vec3 dir;
 float hash(vec2 n){return fract(sin(dot(n,vec2(12.9898,4.1414)))*43758.5453);}
 float noise(vec2 uv){vec2 f=fract(uv),p=floor(uv);f=f*f*(3.-2.*f);return mix(mix(hash(p),hash(p+vec2(1.,0.)),f.x),mix(hash(p+vec2(0.,1.)),hash(p+vec2(1.)),f.x),f.y);}
 void main(){vec3 rd=normalize(dir);vec2 q=rd.xz/(max(rd.y,0.)+.02)*2.;
 float cl=noise(q)*.55+noise(q*2.)*.28+noise(q*5.)*.13+noise(q*12.)*.04;
 vec3 color=mix(vec3(.78,.86,.92),vec3(.17,.423,.68),smoothstep(.02,.6,rd.y));
 gl_FragColor=vec4(mix(color,vec3(.94,.96,.98),smoothstep(.43,.8,cl)*smoothstep(.06,.26,rd.y)),1.);
 #include <colorspace_fragment>
 }`
}))
scene.add(sky)
scene.add(new T.HemisphereLight(0xf3f7ff,0xafa79f,1.47))
const sun=new T.DirectionalLight(0xffefda,2.53)
sun.castShadow=true;sun.shadow.mapSize.set(2048,2048)
Object.assign(sun.shadow.camera,{near:5,far:230,left:-41,right:41,top:41,bottom:-41})
sun.shadow.camera.updateProjectionMatrix()
sun.shadow.bias=-.00016;sun.shadow.normalBias=.035;sun.shadow.radius=1.45
scene.add(sun,sun.target)
const rim=new T.DirectionalLight(0xd0e3ff,.72);rim.position.set(3,6,6);scene.add(rim)
const shadowMap=document.createElement('canvas');shadowMap.width=shadowMap.height=128
const sh=shadowMap.getContext('2d'),grad=sh.createRadialGradient(64,64,12,64,64,64)
grad.addColorStop(0,'rgba(12,20,26,.77)');grad.addColorStop(.55,'rgba(20,28,35,.4)');grad.addColorStop(1,'rgba(15,22,27,0)')
sh.fillStyle=grad;sh.fillRect(0,0,128,128)
const shadowMat=new T.MeshBasicMaterial({map:new T.CanvasTexture(shadowMap),transparent:true,depthWrite:false})
function shadow(g,w,l){const o=new T.Mesh(new T.PlaneGeometry(w,l),shadowMat);o.position.y=.044;o.rotation.x=-pi/2;g.add(o);return o}
const ego=makeHeroCar(),actors=new T.Group(),models={},pool={},used={},roadCache=new Map()
shadow(ego,4.22,7.26)
ego.traverse(o=>{if(o.isMesh&&!o.material.transparent)o.castShadow=o.receiveShadow=true})
scene.add(ego,actors)
let road,roadTrack,follow=true
function guide(d){
 let shape=[],idx=[]
 for(let [i,p] of d.path.entries()){
  const [,x,z,a]=p
  for(let s of [-1,1])shape.push(x+s*1.08*Math.cos(a),.032,z-s*1.08*Math.sin(a),p[4],s)
  const k=i*2;if(i)idx.push(k-2,k-1,k,k,k-1,k+1)
 }
 const attr=new T.InterleavedBuffer(new Float32Array(shape),5),geo=new T.BufferGeometry()
 geo.setAttribute('position',new T.InterleavedBufferAttribute(attr,3,0));geo.setAttribute('coords',new T.InterleavedBufferAttribute(attr,2,3));geo.setIndex(idx)
 return new T.Mesh(geo,new T.ShaderMaterial({
   uniforms:{pos:{value:0}},transparent:true,depthWrite:false,side:T.DoubleSide,
   vertexShader:'attribute vec2 coords; varying vec2 uv2d;void main(){uv2d=coords;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
   fragmentShader:`varying vec2 uv2d;uniform float pos;
   void main(){float u=abs(uv2d.y),dist=uv2d.x-pos;
    float edge=smoothstep(.915,.95,u);
    float opacity=(.19+edge*.63)*smoothstep(1.55,4.1,dist)*(1.-smoothstep(19.,34.,dist));
    gl_FragColor=vec4(mix(vec3(.015,.26,.97),vec3(.075,.56,1.),edge),opacity);
    #include <colorspace_fragment>
   }`
 }))
}
function releaseRoad({street,ribbon,env}){
 const resources=new Set([env])
 for(const group of [street,ribbon])group.traverse(obj=>{
   if(obj.isInstancedMesh)resources.add(obj)
   if(obj.geometry)resources.add(obj.geometry)
   if(obj.material){
     resources.add(obj.material)
     if(obj.material.map)resources.add(obj.material.map)
   }
 })
 for(const r of resources)r.dispose()
}
// Đáp án bỏ hộp ở khung có dưới 5 điểm LiDAR (bị che), nên một xe đang thấy rõ trên 6 camera có thể
// mất 1-2 khung rồi hiện lại: trong 3D trông như nhấp nháy. Chỉ để hiển thị, nối liền mỗi track giữa
// hai lần xuất hiện bằng hộp nội suy (đánh dấu 'fill', thêm vào cuối mảng nên chỉ số lỗi không đổi).
// Với bài làm, không nối ở khung đáp án báo "bỏ sót" gần đó, để lỗi thiếu hộp vẫn nhìn thấy.
function fillGaps(d){
 const F=d.frames
 for(const key of ['ref','cmp']){
  const seen=new Map()
  F.forEach((f,i)=>f[key].forEach(b=>{if(b[1]==null||b[1]===-1)return;const k=b[0]+'|'+b[1];if(!seen.has(k))seen.set(k,[]);seen.get(k).push([i,b])}))
  for(const list of seen.values())for(let n=1;n<list.length;n++){
   const [i0,a]=list[n-1],[i1,b]=list[n]
   if(i1-i0<2||i1-i0>12)continue
   for(let j=i0+1;j<i1;j++){
    const u=(F[j].t-F[i0].t)/Math.max(.001,F[i1].t-F[i0].t),x=mix(a[2],b[2],u),z=mix(a[3],b[3],u)
    if(key==='cmp'&&F[j].issues.some(e=>e.kinds.includes('miss')&&F[j].ref[e.ref_idx]&&Math.hypot(F[j].ref[e.ref_idx][2]-x,F[j].ref[e.ref_idx][3]-z)<2.5))continue
    const box=a.slice()
    box[2]=x;box[3]=z;box[4]=yawMix(a[4],b[4],u)
    for(const q of [5,6,7,9])box[q]=mix(a[q],b[q],u)
    box[8]='fill';F[j][key].push(box)
   }
  }
 }
}
function buildRoad(d){
 if(road){scene.remove(road);scene.remove(roadTrack)}
 scene.environment=null
 for(const [source,cached] of roadCache)if(source!==d){
   releaseRoad(cached);roadCache.delete(source)
 }
 rings.visible=outline.visible=heading.visible=inspection.visible=false
 ego.visible=actors.visible=false
 const c=d.frames[Math.min(11,d.frames.length-1)].ego
 sun.target.position.set(c[0],0,c[1]);sun.position.set(c[0]-56,93,c[1]-42)
 renderer.shadowMap.needsUpdate=true
 if(!roadCache.has(d)){
  let street=new T.Group();streets(street,d);scene.add(street)
  const target=new T.WebGLCubeRenderTarget(128,{type:T.HalfFloatType})
  const capture=new T.CubeCamera(.2,300,target)
  capture.position.set(c[0],1.5,c[1])
  renderer.shadowMap.autoUpdate=false;capture.update(renderer,scene);renderer.shadowMap.autoUpdate=true
  const bake=new T.PMREMGenerator(renderer)
  const env=bake.fromCubemap(target.texture)
  target.dispose();bake.dispose()
  roadCache.set(d,{street,env,ribbon:guide(d)})
  fillGaps(d)
  for(let [j,f] of d.frames.entries())for(let k of ['ref','cmp']){
   const last=d.frames[j-1]
   for(let b of f[k]){
    let q=last?.[k].find(a=>a[1]===b[1]&&a[0]===b[0])
    b[10]=q?q[10]+Math.hypot(q[2]-b[2],q[3]-b[3]):0
   }
  }
 }
 const set=roadCache.get(d);road=set.street;roadTrack=set.ribbon;scene.environment=set.env.texture;scene.add(road,roadTrack)
 ego.visible=actors.visible=true
 renderer.shadowMap.needsUpdate=true
}
const rings=new T.Group(),outline=new T.LineSegments(new T.EdgesGeometry(new T.BoxGeometry()),new T.LineBasicMaterial({color:0xff561d,depthTest:false,transparent:true}))
const heading=new T.Group(),arrowMat=new T.MeshBasicMaterial({color:0xffcc3f,transparent:true,depthTest:false})
const stem=new T.Mesh(new T.BoxGeometry(.106,.052,.87),arrowMat),tip=new T.Mesh(new T.ConeGeometry(.224,.466,12),arrowMat)
stem.position.z=-.43;tip.position.z=-1;tip.rotation.x=-pi/2;tip.renderOrder=stem.renderOrder=13
heading.add(stem,tip);scene.add(heading)
outline.renderOrder=10
for(let r of [1,1.27]){
 let o=new T.Mesh(new T.RingGeometry(r-.097,r,64),new T.MeshBasicMaterial({color:r===1?0xff5121:0xffc88b,side:T.DoubleSide}));o.rotation.x=-pi/2;o.position.y=.149;rings.add(o)
}
scene.add(rings,outline)
// Inspection uses metric edges so both overlays remain readable on projectors.
// The student's dashes reveal the reference even for perfectly coincident boxes.
const inspection=new T.Group()
scene.add(inspection)
function inspectionBox(color,dashed){
 const group=new T.Group(),frame=new T.Group(),direction=new T.Group()
 inspection.add(group);group.add(frame,direction)
 const ink=new T.MeshBasicMaterial({color,transparent:true,depthTest:false,depthWrite:false,fog:false})
 const rim=new T.MeshBasicMaterial({color:0x122133,transparent:true,opacity:.82,depthTest:false,depthWrite:false,fog:false})
 const edges=new T.BoxGeometry(),matrix=new T.Matrix4(),step=dashed?6:1
 const edgePairs=[rim,ink].map((m,i)=>{
   const o=new T.InstancedMesh(edges,m,12*step)
   o.frustumCulled=false;o.renderOrder=15+(dashed?2:0)+i;frame.add(o)
   return o
 })
 const fill=new T.Mesh(edges,new T.MeshBasicMaterial({color,transparent:true,opacity:.105,depthTest:false,depthWrite:false,fog:false}))
 fill.renderOrder=14;group.add(fill)
 const line=new T.Mesh(new T.BoxGeometry(.085,.045,.78),ink),head=new T.Mesh(new T.ConeGeometry(.165,.34,12),ink)
 line.position.z=-.39;head.position.z=-.92;head.rotation.x=-pi/2;head.renderOrder=line.renderOrder=20
 direction.add(line,head)
 return (b,y,thickness,ghost,yaw)=>{
   group.visible=!!b
   if(!b)return
   group.position.set(b[2],y+b[7]/2,b[3]);group.rotation.y=b[4]
   const dims=[b[6],b[7],b[5]]
   fill.scale.set(...dims);fill.visible=ghost
   ink.opacity=ghost?.78:1
   direction.visible=yaw
   direction.position.y=b[7]/2+.12
   direction.scale.setScalar(Math.max(.95,b[5]*.67))
   edgePairs.forEach((mesh,layer)=>{
     let i=0
     const w=thickness*(layer?1:1.85)
     for(let axis=0;axis<3;axis++)for(let u of [-1,1])for(let v of [-1,1]){
       const size=[w,w,w],p=[0,0,0]
       const j=(axis+1)%3,k=(axis+2)%3
       p[j]=u*dims[j]/2;p[k]=v*dims[k]/2
       size[axis]=dims[axis]/step*(dashed?.61:1)+w*.4
       for(let s=0;s<step;s++){
         p[axis]=dims[axis]*((s+.5)/step-.5)
         mesh.setMatrixAt(i++,matrix.makeScale(...size).setPosition(...p))
       }
     }
     mesh.instanceMatrix.needsUpdate=true
   })
 }
}
const markGT=inspectionBox(0x34f5ed,false),markSubmission=inspectionBox(0xff8a24,true)
function focusPair(f,issue,key){
 if(typeof inspectTarget==='undefined'||!inspectTarget||!issue)return null
 const ref=f.ref[issue.ref_idx],cmp=f.cmp[issue.cmp_idx]
 if(!ref&&!cmp)return null
 const primary=ref||cmp,visible=f[key][key==='ref'?issue.ref_idx:issue.cmp_idx]
 const dz=ref&&cmp?(Number.isFinite(issue.dz_cm)?issue.dz_cm/100:(cmp[9]-cmp[7]/2)-(ref[9]-ref[7]/2)):0
 const x=ref&&cmp?(ref[2]+cmp[2])/2:primary[2],z=ref&&cmp?(ref[3]+cmp[3])/2:primary[3]
 const floor=Math.min(0,dz),roof=Math.max(ref?.[7]||0,cmp?cmp[7]+dz:0)
 const halfHeight=(roof-floor)*.5,halfWidth=Math.max(...[ref,cmp].filter(Boolean).map(b=>Math.hypot(x-b[2],z-b[3])+Math.hypot(b[5],b[6])/2))
 const radius=Math.max(1.1,Math.hypot(halfWidth,halfHeight))
 const dist=radius*3.34*zoom/Math.min(1,Math.max(.34,eye.aspect))
 const width=dist*.0037,yaw=issue.kinds.includes('yaw')
 markGT(ref,0,width,!visible,yaw);markSubmission(cmp,dz,width,!visible,yaw)
 const a=primary[4]+orbit+(topView?0:.73),pitch=topView?pi/2-.001:.48
 const y=floor+halfHeight
 eye.position.set(x+Math.sin(a)*dist*Math.cos(pitch),y+Math.sin(pitch)*dist,z+Math.cos(a)*dist*Math.cos(pitch))
 look.set(x,y,z);eye.lookAt(look)
 return {x,z,dz,label:visible||primary,ghost:!visible,anchor:V(x,roof+radius*.14,z)}
}
// Lớp so chồng: hộp của lớp còn lại (và hộp bị bỏ sót) vẽ khung màu theo trạng thái ngay khi đang chạy,
// không cần bật/tắt giữa hai lớp. Một InstancedMesh cho mọi cạnh, màu theo từng cạnh.
const WIRE_MAX=12*260
const wires=new T.InstancedMesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial({color:0xffffff,transparent:true,opacity:.97,depthWrite:false,fog:false,toneMapped:false}),WIRE_MAX)
wires.instanceColor=new T.InstancedBufferAttribute(new Float32Array(WIRE_MAX*3),3)
wires.frustumCulled=false;wires.renderOrder=12;wires.count=0;scene.add(wires)
const WIRE={ok:0x16d96b,err:0xff6a1f,fp:0xe23cf5,miss:0xff2338,ref:0x1fd8ff,hi:0x16d96b,md:0xffb000,lo:0xff2338,minor:0xa45cff}
const wm=new T.Matrix4(),wq=new T.Quaternion(),wv=new T.Vector3(),ws=new T.Vector3(),wcol=new T.Color(),UP=new T.Vector3(0,1,0)
let overlayOn=true
function wireBox(n,X,Z,yaw,b,color,th){
 const dims=[b[6],b[7],b[5]]
 wq.setFromAxisAngle(UP,yaw);wcol.setHex(color)
 for(let a=0;a<3;a++)for(const u of [-1,1])for(const v of [-1,1]){
  if(n>=WIRE_MAX)return n
  const j=(a+1)%3,k=(a+2)%3,p=[0,0,0],s=[th,th,th]
  p[j]=u*dims[j]/2;p[k]=v*dims[k]/2;s[a]=dims[a]+th
  wv.set(p[0],p[1],p[2]).applyQuaternion(wq);wv.x+=X;wv.y+=dims[1]/2;wv.z+=Z
  wm.compose(wv,wq,ws.set(s[0],s[1],s[2]));wires.setMatrixAt(n,wm);wires.setColorAt(n,wcol);n++
 }
 return n
}
// Màu khung của một hộp; null = không vẽ khung (xe 3D của lớp đang xem đã thể hiện hộp này).
function wireColor(set,b,i,f,key){
 const st=b[8]
 if(st==='fill')return null
 if(set==='ref'){
  const c=f.conf?.[i]
  if(c)return WIRE[{high:'hi',medium:'md',low:'lo'}[c[2]]]??WIRE.ref
  if(st==='miss'||st==='only_a')return WIRE.miss
  if(st==='err')return WIRE.err
  return key==='cmp'?WIRE.ref:null
 }
 if(st==='only_b')return WIRE.minor
 if(st==='fp')return WIRE.fp
 if(st==='err'||st==='conflict')return WIRE.err
 return key==='ref'?WIRE.ok:null
}
function drawWires(f,next,u,key,pair,cx,cz){
 let n=0
 if(overlayOn&&!pair){
  const th=topView?.16:.07
  for(const set of ['ref','cmp'])for(const [i,b] of f[set].entries()){
   const color=wireColor(set,b,i,f,key)
   if(color==null)continue
   const id=b[1],to=id==null||id===-1?b:next[set].find(q=>q[1]===id&&q[0]===b[0])??b
   const X=mix(b[2],to[2],u),Z=mix(b[3],to[3],u)
   if(Math.hypot(X-cx,Z-cz)>80)continue
   n=wireBox(n,X,Z,yawMix(b[4],to[4],u),b,color,th)
  }
 }
 wires.count=n;wires.instanceMatrix.needsUpdate=true;wires.instanceColor.needsUpdate=true
}
let orbit=0,topView=false,zoom=1,drag=null,lowQuality=false
// Vòng khoảng cách 10/20/30/50 m quanh xe LiDAR (tâm là cảm biến), có nhãn mét, để ước lượng
// vật thể ở xa hay gần. Chỉ dịch theo xe, không xoay, như vòng đo trên bản đồ.
const ranges=new T.Group()
for(const r of [10,20,30,50]){
 const ring=new T.Mesh(new T.RingGeometry(r-.15,r+.15,160),new T.MeshBasicMaterial({color:0x2bb3c0,transparent:true,opacity:.85,depthWrite:false,side:T.DoubleSide,polygonOffset:true,polygonOffsetFactor:-4,polygonOffsetUnits:-4,fog:false}))
 ring.rotation.x=-pi/2;ring.position.y=.13;ring.renderOrder=8;ranges.add(ring)
 const c=document.createElement('canvas');c.width=128;c.height=56
 const g=c.getContext('2d');g.fillStyle='rgba(16,35,63,.82)';g.beginPath();g.roundRect(4,6,120,44,14);g.fill()
 g.fillStyle='#fff';g.font='600 30px Segoe UI, sans-serif';g.textAlign='center';g.textBaseline='middle';g.fillText(r+' m',64,29)
 for(const a of [pi*.25,pi*1.25]){
  const label=new T.Sprite(new T.SpriteMaterial({map:new T.CanvasTexture(c),depthTest:false,transparent:true}))
  label.scale.set(2.6,1.14,1);label.position.set(Math.cos(a)*r,.9,Math.sin(a)*r);label.renderOrder=9;ranges.add(label)
 }
}
scene.add(ranges)
let rangeOn=true
let flying=false,flight=null,lastShot='',look=new T.Vector3(),tmpLook=new T.Vector3(),shown={pos:new T.Vector3(),look:new T.Vector3()}
root.onpointerdown=e=>{if(e.target!==renderer.domElement)return;drag=[e.clientX,orbit];root.setPointerCapture(e.pointerId)}
root.onpointermove=e=>{if(drag){orbit=drag[1]-(e.clientX-drag[0])*.009;paint()}}
root.onpointerup=root.onpointercancel=()=>drag=null
root.onwheel=e=>{e.preventDefault();zoom=Math.min(1.73,Math.max(.69,zoom+e.deltaY*.001));paint()}
function resize(){
 const w=root.clientWidth,h=root.clientHeight
 renderer.setPixelRatio(Math.min(devicePixelRatio,lowQuality?1:1.5));renderer.setSize(w,h,false)
 eye.aspect=w/h;eye.updateProjectionMatrix();paint()
}
// Máy yếu (card đồ họa tích hợp, máy chiếu 4K): giảm độ nét bóng và độ phân giải để giữ chuyển động mượt.
function lighten(){
 sun.shadow.mapSize.set(1024,1024)
 if(sun.shadow.map){sun.shadow.map.dispose();sun.shadow.map=null}
 renderer.shadowMap.needsUpdate=true
}
function egoAt(t){
 const points=d.path
 if(points.length<2||d.localOnly)return {x:0,z:0,a:0,s:0,speed:0,steer:0}
 let i=clamp(Math.floor(t*20),0,points.length-2)
 while(i>0&&points[i][0]>t)i--
 while(i<points.length-2&&points[i+1][0]<=t)i++
 const p=points[i],q=points[i+1],r=clamp((t-p[0])/(q[0]-p[0]),0,1)
 const k=points[Math.max(0,i-5)],l=points[Math.min(points.length-1,i+5)]
 return {x:mix(p[1],q[1],r),z:mix(p[2],q[2],r),a:yawMix(p[3],q[3],r),s:mix(p[4],q[4],r),
 speed:(l[4]-k[4])/(l[0]-k[0]),steer:Math.atan2((yawMix(k[3],l[3],1)-k[3])*2.83,l[4]-k[4])}
}
// Khung rời (không có hành trình): mặt đường riêng của từng khung, tính từ điểm LiDAR mặt đất.
const frameRoadMat=new T.MeshLambertMaterial({color:0x5b6168,side:T.DoubleSide})
let frameRoadOn=null
function frameRoad(f){
 if(frameRoadOn&&frameRoadOn!==f._road)frameRoadOn.visible=false
 if(!f.road?.length){frameRoadOn=null;return}
 if(!f._road){
  const g=new T.Group()
  for(const [p,...holes] of f.road){
   if(!Array.isArray(p)||p.length<3)continue
   const shape=new T.Shape(p.map(([x,z])=>new T.Vector2(x,z)))
   for(const h of holes)if(Array.isArray(h)&&h.length>=3)shape.holes.push(new T.Path(h.map(([x,z])=>new T.Vector2(x,z))))
   const m=new T.Mesh(new T.ShapeGeometry(shape),frameRoadMat);m.rotation.x=pi/2;m.position.y=-.004;m.receiveShadow=true;g.add(m)
  }
  f._road=g;scene.add(g)
 }
 f._road.visible=true;frameRoadOn=f._road
}
// Dựng cảnh: điểm LiDAR thật của khung đang xem, tô màu bằng 6 camera (không phải nhãn).
const cloudMat=new T.PointsMaterial({size:.17,vertexColors:true,sizeAttenuation:true})
const clouds=new Map()
let cloudOn=null
function loadCloud(f){
 if(!f?.cloud||clouds.has(f.id))return
 const entry={pts:null};clouds.set(f.id,entry)
 fetch(f.cloud.url).then(r=>r.ok?r.arrayBuffer():null).then(buf=>{
  if(!buf)return
  const n=f.cloud.n,q=new Int16Array(buf,0,n*3),c=new Uint8Array(buf,n*6,n*3)
  const pos=new Float32Array(n*3),col=new Float32Array(n*3)
  for(let i=0;i<n*3;i++){pos[i]=q[i]/100;col[i]=c[i]/255}
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.BufferAttribute(pos,3));g.setAttribute('color',new T.BufferAttribute(col,3))
  const pts=new T.Points(g,cloudMat);pts.position.set(f.cloud.origin[0],0,f.cloud.origin[1]);pts.visible=false;pts.frustumCulled=false
  scene.add(pts);entry.pts=pts
  if(cloudOn===f.id)pts.visible=true
 }).catch(()=>{})
}
function frameCloud(f,next){
 if(!f?.cloud)return
 for(const [id,e] of clouds)if(e.pts)e.pts.visible=id===f.id
 cloudOn=f.id;loadCloud(f);loadCloud(next)
 const idx=d.frames.indexOf(f)
 for(const [id,e] of clouds){const j=d.frames.findIndex(x=>x.id===id);if(Math.abs(j-idx)>3&&e.pts){scene.remove(e.pts);e.pts.geometry.dispose();clouds.delete(id)}}
}
function drawWorld(f,next,u,issue,show){
 frameRoad(f);frameCloud(f,next)
 const key=show==='student'?'cmp':'ref',focus=key==='cmp'?issue?.cmp_idx:issue?.ref_idx
 const pair=focusPair(f,issue,key)
 inspection.visible=!!pair
 const decor=road.children.find(child=>child.name==='street-decor')
 if(decor)decor.visible=!pair
 ego.visible=!pair
 let {x,z,a,s,speed,steer}=egoAt(t)
 const prev=egoAt(t-.275),after=egoAt(t+.21)
 const sx=pair?pair.x:Math.round((x-7*Math.sin(a))*24)/24,sz=pair?pair.z:Math.round((z-7*Math.cos(a))*24)/24
 sun.target.position.set(sx,0,sz);sun.position.set(sx-56,93,sz-42)
 $('km').textContent=d.localOnly||d.path.length<2?'—':Math.round(speed*3.6)
 ego.position.set(x-Math.sin(a)*1.24,.012,z-Math.cos(a)*1.24);ego.rotation.y=a
 ego.userData.animate(s,steer,prev.speed-after.speed>.32)
 ranges.position.set(x,0,z);ranges.visible=rangeOn&&!pair&&!d.localOnly
 roadTrack.material.uniforms.pos.value=s;roadTrack.visible=!pair&&follow&&!d.localOnly&&d.path.length>1
 if(!pair){
   const dir=yawMix(egoAt(t-.64).a,a,.025)+orbit,dist=(topView?.06:8.68)*zoom
   const tx=topView?x-10*Math.sin(a):x,tz=topView?z-10*Math.cos(a):z
   eye.position.set(tx+Math.sin(dir)*dist,(topView?56:4.04)*zoom,tz+Math.cos(dir)*dist)
   look.set(tx-Math.sin(a)*(topView?0:10.5),0,tz-Math.cos(a)*(topView?0:10.5));eye.lookAt(look)
 }
 // Đổi giữa bám xe và soi lỗi: bay mượt trong ~1 giây thay vì nhảy góc ngay.
 const shot=pair?'p'+f.id+'|'+issue.ref_idx+'|'+issue.cmp_idx:topView?'top':'follow'
 if(shot!==lastShot){
  if(lastShot)flight={pos:shown.pos.clone(),look:shown.look.clone(),start:performance.now()}
  lastShot=shot
 }
 flying=false
 if(flight){
  const u=Math.min(1,(performance.now()-flight.start)/1000),k=u*u*(3-2*u)
  if(u<1){
   flying=true
   eye.position.lerpVectors(flight.pos,eye.position,k)
   eye.lookAt(tmpLook.lerpVectors(flight.look,look,k))
  }else flight=null
 }
 shown.pos.copy(eye.position);shown.look.copy(flying?tmpLook:look)
 scene.fog.density=topView?.005:.0108
 sky.position.copy(eye.position);eye.updateMatrixWorld()
 for(let o of actors.children)o.visible=false
 for(let k in used)used[k]=0
 let anchor=null
 for(const [i,b] of f[key].entries()){
  const selected=pair&&i===focus
  const kind=b[0],id=b[1],to=selected||id==null||id===-1?b:next[key].find(q=>q[1]===id&&q[0]===kind)??b
  const X=mix(b[2],to[2],u),Z=mix(b[3],to[3],u)
  if(pair&&!selected){
   // Clear the line of sight to both boxes, including the empty space of a missed box.
   const dx=eye.position.x-pair.x,dz=eye.position.z-pair.z
   const r=clamp(((X-pair.x)*dx+(Z-pair.z)*dz)/Math.max(.001,dx*dx+dz*dz),0,1)
   if(Math.hypot(X-pair.x-r*dx,Z-pair.z-r*dz)<.7+.5*Math.hypot(b[5],b[6]))continue
  }
  if(!selected&&Math.hypot(X-(pair?.x??x),Z-(pair?.z??z))>80)continue
  const variant=kind==='car'&&b[7]>1.75?(id===13?1:4):Math.abs(id)%6,code=kind+variant
  if(!models[code]){models[code]=trafficModel(kind,variant);models[code].traverse(o=>{if(o.isMesh&&!o.material.transparent)o.castShadow=o.receiveShadow=true});pool[code]=[];used[code]=0}
  const ix=used[code]++
  if(!pool[code][ix]){let o=models[code].clone(true);actors.add(o);pool[code].push(o)}
  const obj=pool[code][ix];obj.visible=true;obj.position.set(X,selected&&key==='cmp'?pair.dz:0,Z);obj.rotation.y=yawMix(b[4],to[4],u)
  if(kind==='car')obj.scale.set(b[6]/1.96,b[7]/1.55,b[5]/4.7)
  if(kind==='truck'||kind==='bus')obj.scale.set(b[6]/2.36,b[7]/3.26,b[5]/8)
  if(kind==='pedestrian')obj.scale.setScalar(b[7]/1.74)
  if(kind==='motorcycle'||kind==='bicycle')obj.scale.set(b[6]/.7,b[7]/1.65,b[5]/1.95)
  animateTraffic(obj,kind,mix(b[10],to[10],u),Math.hypot(to[2]-b[2],to[3]-b[3])/Math.max(.01,next.t-f.t))
  if(!pair&&i===focus){
    anchor=V(X,b[7]+.39,Z)
    rings.position.set(X,0,Z);rings.scale.setScalar(Math.max(.8,Math.hypot(b[5],b[6])*.52))
    outline.position.set(X,b[7]/2,Z);outline.rotation.y=obj.rotation.y;outline.scale.set(b[6],b[7],b[5])
    heading.position.set(X,.22,Z);heading.rotation.y=obj.rotation.y;heading.scale.setScalar(Math.max(1.25,b[5]*.74))
  }
 }
 drawWires(f,next,u,key,pair,pair?.x??x,pair?.z??z)
 rings.visible=outline.visible=!!anchor
 heading.visible=!!anchor&&issue.kinds.includes('yaw')
 let badge=$('target');badge.hidden=true
 if(pair)anchor=pair.anchor
 if(anchor){
  const p=anchor.project(eye)
  if(p.z<1&&p.z>-1&&Math.abs(p.x)<.84&&Math.abs(p.y)<.86){
   badge.hidden=false;badge.style.left=(1+p.x)*50+'%';badge.style.top=(1-p.y)*50+'%'
   const b=pair?.label??f[key][focus]
   const ghost=pair?.ghost?(key==='cmp'?'Thiếu hộp · ':'Hộp thừa · '):''
   badge.textContent=ghost+(labels[b[0]]||b[0])+(b[1]>=0?' · #'+b[1]:'')
  }
 }
 renderer.render(scene,eye)
}
