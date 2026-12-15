const T=THREE,pi=Math.PI,V=(...a)=>new T.Vector3(...a),mix=(a,b,u)=>a+(b-a)*u
const yawMix=(a,b,u)=>a+Math.atan2(Math.sin(b-a),Math.cos(b-a))*u
const root=$('world'),renderer=new T.WebGLRenderer({antialias:true,alpha:false,powerPreference:'high-performance'})
renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap
renderer.shadowMap.autoUpdate=false
renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.08
root.prepend(renderer.domElement)
const scene=new T.Scene(),eye=new T.PerspectiveCamera(48,1,.15,340)
scene.background=new T.Color(0xc9dceb)
scene.fog=new T.FogExp2(0xd2e2ef,.0085)
const sky=new T.Mesh(new T.SphereGeometry(250,36,24),new T.ShaderMaterial({
 side:T.BackSide,depthWrite:false,
 vertexShader:'varying vec3 dir;void main(){dir=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
 fragmentShader:`varying vec3 dir;
 float hash(vec2 n){return fract(sin(dot(n,vec2(12.9898,4.1414)))*43758.5453);}
 float noise(vec2 uv){vec2 f=fract(uv),p=floor(uv);f=f*f*(3.-2.*f);return mix(mix(hash(p),hash(p+vec2(1.,0.)),f.x),mix(hash(p+vec2(0.,1.)),hash(p+vec2(1.)),f.x),f.y);}
 void main(){vec3 rd=normalize(dir);vec2 q=rd.xz/(max(rd.y,0.)+.02)*2.;
 float cl=noise(q)*.55+noise(q*2.)*.28+noise(q*5.)*.13+noise(q*12.)*.04;
 vec3 color=mix(vec3(.82,.89,.95),vec3(.19,.45,.72),smoothstep(.02,.62,rd.y));
 gl_FragColor=vec4(mix(color,vec3(.96,.97,.99),smoothstep(.44,.82,cl)*smoothstep(.06,.26,rd.y)),1.);
 #include <colorspace_fragment>
 }`
}))
scene.add(sky)
scene.add(new T.HemisphereLight(0xf6f9ff,0xa59f98,1.52))
const sun=new T.DirectionalLight(0xfff1dc,2.35)
sun.castShadow=true;sun.shadow.mapSize.set(1536,1536)
Object.assign(sun.shadow.camera,{near:5,far:230,left:-40,right:40,top:40,bottom:-40})
sun.shadow.camera.updateProjectionMatrix()
sun.shadow.bias=-.00022;sun.shadow.normalBias=.038;sun.shadow.radius=1.4
scene.add(sun,sun.target)
let shadowDirty=true,lastSunX=NaN,lastSunZ=NaN,lastShadowMs=0
const rim=new T.DirectionalLight(0xcbe2ff,.78);rim.position.set(6,9,10);scene.add(rim)

const shadowMap=document.createElement('canvas');shadowMap.width=shadowMap.height=128
const sh=shadowMap.getContext('2d'),grad=sh.createRadialGradient(64,64,12,64,64,64)
grad.addColorStop(0,'rgba(12,20,26,.72)');grad.addColorStop(.55,'rgba(20,28,35,.36)');grad.addColorStop(1,'rgba(15,22,27,0)')
sh.fillStyle=grad;sh.fillRect(0,0,128,128)
const shadowMat=new T.MeshBasicMaterial({map:new T.CanvasTexture(shadowMap),transparent:true,depthWrite:false})
function shadow(g,w,l){const o=new T.Mesh(new T.PlaneGeometry(w,l),shadowMat);o.position.y=.032;o.rotation.x=-pi/2;g.add(o);return o}

const ego=makeHeroCar(),actors=new T.Group(),models={},pool={},used={},roadCache=new Map()
shadow(ego,4.22,7.26)
ego.traverse(o=>{if(o.isMesh&&!o.material.transparent)o.castShadow=o.receiveShadow=true})
scene.add(ego,actors)

// Reconstructed LiDAR + 6-camera 3D environment layer (world static or per-frame discrete)
const envRoot=new T.Group();envRoot.name='env-root';scene.add(envRoot)
let envPayload=null,envWorldObj=null,envFrameObjs=new Map(),envSampleY=()=>0
let envSceneKey='',warmTimer=null
let isDetailedNuScenes=false

// 4 display modes: 'realistic' (default), 'inspect', 'compare', 'lidar'
let viewMode='realistic'
let showLayerRef=true,showLayerCmp=true
// 5 camera views: 'chase' (default), 'top', 'cockpit', 'overview', 'target'
let camMode='chase'
// 3 graphics presets: 'low', 'medium', 'high'
let gfxQuality='high'
// Selected object (via click or error list)
let pickedObj=null

let road,roadTrack,follow=true
function guide(d){
 let shape=[],idx=[]
 for(let [i,p] of d.path.entries()){
  const [,x,z,a]=p
  for(let s of [-1,1])shape.push(x+s*1.08*Math.cos(a),.038,z-s*1.08*Math.sin(a),p[4],s)
  const k=i*2;if(i)idx.push(k-2,k-1,k,k,k-1,k+1)
 }
 const attr=new T.InterleavedBuffer(new Float32Array(shape),5),geo=new T.BufferGeometry()
 geo.setAttribute('position',new T.InterleavedBufferAttribute(attr,3,0));geo.setAttribute('coords',new T.InterleavedBufferAttribute(attr,2,3));geo.setIndex(idx)
 return new T.Mesh(geo,new T.ShaderMaterial({
   uniforms:{pos:{value:0}},transparent:true,depthWrite:false,side:T.DoubleSide,
   vertexShader:'attribute vec2 coords; varying vec2 uv2d;void main(){uv2d=coords;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
   fragmentShader:`varying vec2 uv2d;uniform float pos;
   void main(){float u=abs(uv2d.y),dist=uv2d.x-pos;
    float edge=smoothstep(.90,.95,u);
    float opacity=(.20+edge*.65)*smoothstep(1.4,4.0,dist)*(1.-smoothstep(20.,36.,dist));
    gl_FragColor=vec4(mix(vec3(.02,.32,.98),vec3(.12,.68,1.),edge),opacity);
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
 for(const r of resources)if(r?.dispose)r.dispose()
}
function clearReconstructedEnv(){
 if(warmTimer){clearTimeout(warmTimer);warmTimer=null}
 if(envWorldObj){envRoot.remove(envWorldObj.group);disposeEnvGroup(envWorldObj.group);envWorldObj=null}
 for(const e of envFrameObjs.values()){envRoot.remove(e.group);disposeEnvGroup(e.group)}
 envFrameObjs.clear()
 envSampleY=()=>0
}
function buildOneFrameEnv(fid){
 if(!envPayload?.frames||!fid||envFrameObjs.has(fid))return
 const slice=envPayload.frames[fid]
 if(!slice)return
 const fr=F?.find(x=>x.id===fid)
 const dynBoxes=fr?[...(fr.ref||[]),...(fr.cmp||[])]:[]
 const built=buildReconstructedEnv(slice,{quality:gfxQuality,skipRoad:false,dynamicBoxes:dynBoxes,egoPath:[[0,0]]})
 built.group.visible=false
 envRoot.add(built.group)
 envFrameObjs.set(fid,built)
 // Only evict on huge >42-frame discrete datasets; 15-40 frame packs stay 100% pre-built in GPU memory!
 if(envFrameObjs.size>42){
  const activeId=F?.[index]?.id
  for(const firstKey of envFrameObjs.keys()){
   if(firstKey!==fid&&firstKey!==activeId){
    const old=envFrameObjs.get(firstKey)
    envRoot.remove(old.group);disposeEnvGroup(old.group);envFrameObjs.delete(firstKey)
    break
   }
  }
 }
}
function scheduleWarmDiscreteFrames(){
 if(warmTimer){clearTimeout(warmTimer);warmTimer=null}
 if(!envPayload?.frames||!F||F.length>42)return
 const step=()=>{
  warmTimer=null
  if(!envPayload?.frames||!F)return
  if(drag){warmTimer=setTimeout(step,60);return}
  const nextFrame=F.find(fr=>envPayload.frames[fr.id]&&!envFrameObjs.has(fr.id))
  if(!nextFrame)return
  buildOneFrameEnv(nextFrame.id)
  warmTimer=setTimeout(step,14)
 }
 warmTimer=setTimeout(step,22)
}
function rebuildReconstructedEnv(){
 clearReconstructedEnv()
 if(!envPayload||isDetailedNuScenes)return
 if(envPayload.world){
  const allDyn=F?F.flatMap(fr=>[...(fr.ref||[]),...(fr.cmp||[])]):[]
  envWorldObj=buildReconstructedEnv(envPayload.world,{quality:gfxQuality,skipRoad:false,dynamicBoxes:allDyn,egoPath:d?.path})
  envRoot.add(envWorldObj.group)
  envSampleY=envWorldObj.sampleY
  if(road)road.visible=false
 }else if(envPayload.frames&&F?.[index]){
  ensureFrameEnv(F[index].id)
  scheduleWarmDiscreteFrames()
 }
 shadowDirty=true
 paint()
}
function ensureFrameEnv(fid){
 if(!envPayload?.frames||!fid)return
 const slice=envPayload.frames[fid]
 if(!slice){envSampleY=()=>0;return}
 if(!envFrameObjs.has(fid))buildOneFrameEnv(fid)
 for(const [id,e] of envFrameObjs)e.group.visible=(id===fid)
 const cur=envFrameObjs.get(fid)
 if(cur){
  cur.group.visible=true
  envSampleY=cur.sampleY
 }
 if(road)road.visible=false
 if(frameRoadOn)frameRoadOn.visible=false
}

function loadEnvironment(d){
 const nextKey=(d.packId||'')+'|'+(d.id||'')
 // Reuse already-built 3D street map instantly when switching comparisons on the same scene!
 if(envPayload&&envSceneKey===nextKey&&(envWorldObj||envFrameObjs.size)){
  if(envPayload.capabilities&&typeof updateEnvMeta==='function')updateEnvMeta(envPayload.capabilities)
  if(envWorldObj&&road)road.visible=false
  else if(envPayload.frames&&F?.[index])ensureFrameEnv(F[index].id)
  shadowDirty=true
  return
 }
 envSceneKey=nextKey
 envPayload=null;clearReconstructedEnv()
 if(!d.envUrl)return
 const targetKey=nextKey
 fetch(d.envUrl).then(r=>r.ok?r.json():null).then(res=>{
  if(!res?.ok||!res.env||envSceneKey!==targetKey)return
  envPayload=res.env
  if(res.env.capabilities&&typeof updateEnvMeta==='function')updateEnvMeta(res.env.capabilities)
  rebuildReconstructedEnv()
 }).catch(()=>{})
}

// Only fill short 1-2 frame LiDAR occlusion gaps on CONTINUOUS sequences (never on discrete frames!)
function fillGaps(d){
 if(d.localOnly)return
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
 const sceneKey=(d.packId||'')+'|'+(d.id||'')
 const sameEnv=!!(envPayload&&envSceneKey===sceneKey&&(envWorldObj||envFrameObjs.size))
 if(road){scene.remove(road);scene.remove(roadTrack)}
 scene.environment=null
 if(!sameEnv)clearReconstructedEnv()
 for(const [source,cached] of roadCache)if(source!==d&&cached.sceneKey!==sceneKey){
   releaseRoad(cached);roadCache.delete(source)
 }
 // Clear stale clouds only when switching to a different scene
 if(!sameEnv){
  for(const e of clouds.values()){if(e.pts){scene.remove(e.pts);e.pts.geometry.dispose()}}
  clouds.clear();cloudOn=null
 }
 rings.visible=outline.visible=heading.visible=inspection.visible=false
 ego.visible=actors.visible=false
 const boston=d.name==='scene-0103'
 isDetailedNuScenes=!d.localOnly&&(boston||d.name==='scene-0061')&&d.frames?.length===(boston?40:39)
   &&(d.path?.length||0)>=d.frames.length&&Math.hypot(d.path[0][1],d.path[0][2])<.1
 const c=d.frames[Math.min(11,d.frames.length-1)].ego
 sun.target.position.set(c[0],0,c[1]);sun.position.set(c[0]-56,93,c[1]-42)
 sun.target.updateMatrixWorld()
 shadowDirty=true;lastSunX=NaN;lastSunZ=NaN
 let reusedEntry=null
 for(const [src,cached] of roadCache)if(cached.sceneKey===sceneKey){reusedEntry=cached;break}
 if(reusedEntry&&!roadCache.has(d)){
  roadCache.set(d,reusedEntry)
 }else if(!roadCache.has(d)){
  let street=new T.Group();streets(street,d);scene.add(street)
  const target=new T.WebGLCubeRenderTarget(128,{type:T.HalfFloatType})
  const capture=new T.CubeCamera(.2,300,target)
  capture.position.set(c[0],1.5,c[1])
  capture.update(renderer,scene)
  const bake=new T.PMREMGenerator(renderer)
  const env=bake.fromCubemap(target.texture)
  target.dispose();bake.dispose()
  roadCache.set(d,{street,env,ribbon:guide(d),sceneKey})
 }
 if(d.kind!=='consensus'&&!d.localOnly)fillGaps(d)
 for(let [j,f] of d.frames.entries())for(let k of ['ref','cmp']){
  const last=d.frames[j-1]
  for(let b of f[k]){
   let q=!d.localOnly&&last?.[k].find(a=>a[1]===b[1]&&a[0]===b[0])
   b[10]=q?q[10]+Math.hypot(q[2]-b[2],q[3]-b[3]):0
  }
 }
 const set=roadCache.get(d);road=set.street;roadTrack=set.ribbon;scene.environment=set.env.texture
 road.visible=!(sameEnv&&!isDetailedNuScenes);scene.add(road,roadTrack)
 ego.visible=actors.visible=true
 shadowDirty=true
 loadEnvironment(d)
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

// Student Error Simulation & Illustrative ADAS Consequence overlay
const errorSim=createErrorSimOverlay(scene)

const inspection=new T.Group()
scene.add(inspection)
function inspectionBox(color,dashed){
 const group=new T.Group(),frame=new T.Group(),direction=new T.Group()
 inspection.add(group);group.add(frame,direction)
 const ink=new T.MeshBasicMaterial({color,transparent:true,depthTest:false,depthWrite:false,fog:false})
 const rimM=new T.MeshBasicMaterial({color:0x122133,transparent:true,opacity:.82,depthTest:false,depthWrite:false,fog:false})
 const edges=new T.BoxGeometry(),matrix=new T.Matrix4(),step=dashed?6:1
 const edgePairs=[rimM,ink].map((m,i)=>{
   const o=new T.InstancedMesh(edges,m,12*step)
   o.frustumCulled=false;o.renderOrder=15+(dashed?2:0)+i;frame.add(o)
   return o
 })
 const fill=new T.Mesh(edges,new T.MeshBasicMaterial({color,transparent:true,opacity:.11,depthTest:false,depthWrite:false,fog:false}))
 fill.renderOrder=14;group.add(fill)
 const line=new T.Mesh(new T.BoxGeometry(.085,.045,.78),ink),head=new T.Mesh(new T.ConeGeometry(.165,.34,12),ink)
 line.position.z=-.39;head.position.z=-.92;head.rotation.x=-pi/2;head.renderOrder=line.renderOrder=20
 direction.add(line,head)
 return (b,y,thickness,ghost,yaw,tint=color)=>{
   group.visible=!!b
   if(!b)return
   ink.color.setHex(tint);fill.material.color.setHex(tint)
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

function boxBase(f,key,index,b){
 const y=f.boxY?.[key]?.[index]
 if(Number.isFinite(y))return Math.max(-.35,Math.min(1.5,y-b[7]/2))
 return envSampleY(b[2],b[3])
}

function focusPair(f,issue,key){
 if(typeof inspectTarget==='undefined'||!inspectTarget||!issue)return null
 const ref=f.ref[issue.ref_idx],cmp=f.cmp[issue.cmp_idx]
 if(!ref&&!cmp)return null
 const primary=ref||cmp,visible=f[key][key==='ref'?issue.ref_idx:issue.cmp_idx]
 const dz=ref&&cmp?(Number.isFinite(issue.dz_cm)?issue.dz_cm/100:(cmp[9]-cmp[7]/2)-(ref[9]-ref[7]/2)):0
 const x=ref&&cmp?(ref[2]+cmp[2])/2:primary[2],z=ref&&cmp?(ref[3]+cmp[3])/2:primary[3]
 const consensus=d.kind==='consensus'
 const yr=ref?boxBase(f,'ref',issue.ref_idx,ref):envSampleY(x,z)
 const yc=cmp&&Number.isFinite(f.boxY?.cmp?.[issue.cmp_idx])?boxBase(f,'cmp',issue.cmp_idx,cmp):yr+dz
 const floor=Math.min(ref?yr:yc,cmp?yc:yr),roof=Math.max(ref?yr+ref[7]:floor,cmp?yc+cmp[7]:floor)
 const halfHeight=(roof-floor)*.5,halfWidth=Math.max(...[ref,cmp].filter(Boolean).map(b=>Math.hypot(x-b[2],z-b[3])+Math.hypot(b[5],b[6])/2))
 const radius=Math.max(1.1,Math.hypot(halfWidth,halfHeight))
 const dist=radius*3.34*zoom/Math.min(1,Math.max(.34,eye.aspect))
 const width=dist*.0037,yaw=issue.kinds.includes('yaw')||issue.kinds.includes('flip')||issue.kinds.includes('backward')
 const tint=consensus&&(consensusView==='overview'||consensusView==='flags')
 const c1=tint&&ref?wireColor('ref',ref,issue.ref_idx,f,key):undefined
 const c2=tint&&cmp?wireColor('cmp',cmp,issue.cmp_idx,f,key):undefined
 markGT(showLayerRef?ref:null,yr,width,!visible,yaw,c1??undefined)
 markSubmission(showLayerCmp?cmp:null,yc,width,!visible,yaw,c2??undefined)
 if(consensus){
   $('legRef').style.setProperty('--ink','#'+(c1??0x34f5ed).toString(16).padStart(6,'0'))
   $('legCmp').style.setProperty('--ink','#'+(c2??0xff8a24).toString(16).padStart(6,'0'))
 }
 const a=primary[4]+orbit+(camMode==='top'?0:.73),pitch=camMode==='top'?pi/2-.001:.46
 const y=floor+halfHeight
 eye.position.set(x+Math.sin(a)*dist*Math.cos(pitch),y+Math.sin(pitch)*dist,z+Math.cos(a)*dist*Math.cos(pitch))
 look.set(x,y,z);eye.lookAt(look)
 return {x,z,dz,yr,yc,label:visible||primary,ghost:!visible,anchor:V(x,roof+radius*.14,z)}
}

// InstancedMesh for bounding-box wireframes + heading pointers in Inspect / Compare / LiDAR modes
const WIRE_MAX=12*280
const wires=new T.InstancedMesh(new T.BoxGeometry(1,1,1),new T.MeshBasicMaterial({color:0xffffff,transparent:true,opacity:.96,depthWrite:false,fog:false,toneMapped:false}),WIRE_MAX)
wires.instanceColor=new T.InstancedBufferAttribute(new Float32Array(WIRE_MAX*3),3)
wires.frustumCulled=false;wires.renderOrder=12;wires.count=0;scene.add(wires)

const DIR_MAX=260
const dirStems=new T.InstancedMesh(new T.BoxGeometry(.09,.045,1),new T.MeshBasicMaterial({color:0xffffff,transparent:true,opacity:.95,depthWrite:false,fog:false}),DIR_MAX)
dirStems.instanceColor=new T.InstancedBufferAttribute(new Float32Array(DIR_MAX*3),3)
dirStems.frustumCulled=false;dirStems.renderOrder=13;dirStems.count=0;scene.add(dirStems)

const WIRE={ok:0x16d96b,err:0xff6a1f,fp:0xe23cf5,miss:0xff2338,ref:0x1fd8ff,cmp:0xffa336,hi:0x16d96b,md:0xffb000,lo:0xff2338,minor:0xa45cff}
const wm=new T.Matrix4(),wq=new T.Quaternion(),wv=new T.Vector3(),ws=new T.Vector3(),wcol=new T.Color(),UP=new T.Vector3(0,1,0)
let overlayOn=true

function wireBox(n,X,Z,yaw,b,color,th,y=0){
 const dims=[b[6],b[7],b[5]]
 wq.setFromAxisAngle(UP,yaw);wcol.setHex(color)
 for(let a=0;a<3;a++)for(const u of [-1,1])for(const v of [-1,1]){
  if(n>=WIRE_MAX)return n
  const j=(a+1)%3,k=(a+2)%3,p=[0,0,0],s=[th,th,th]
  p[j]=u*dims[j]/2;p[k]=v*dims[k]/2;s[a]=dims[a]+th
  wv.set(p[0],p[1],p[2]).applyQuaternion(wq);wv.x+=X;wv.y+=dims[1]/2+y;wv.z+=Z
  wm.compose(wv,wq,ws.set(s[0],s[1],s[2]));wires.setMatrixAt(n,wm);wires.setColorAt(n,wcol);n++
 }
 return n
}
function dirArrow(m,X,Z,yaw,b,color,y=0){
 if(m>=DIR_MAX)return m
 const len=Math.max(.85,b[5]*.45)
 wq.setFromAxisAngle(UP,yaw);wcol.setHex(color)
 wv.set(0,b[7]+.12,-b[5]*.5-len*.45).applyQuaternion(wq)
 wv.x+=X;wv.y+=y;wv.z+=Z
 wm.compose(wv,wq,ws.set(1,1,len))
 dirStems.setMatrixAt(m,wm);dirStems.setColorAt(m,wcol)
 return m+1
}

function wireColor(set,b,i,f,key){
 const st=b[8]
 if(st==='fill')return null
 if(set==='ref'){
  if(!showLayerRef&&viewMode==='compare')return null
  const c=f.conf?.[i]
  if(c)return WIRE[{high:'hi',medium:'md',low:'lo'}[c[2]]]??WIRE.ref
  if(st==='miss'||st==='only_a')return WIRE.miss
  if(st==='err')return WIRE.err
  if(viewMode==='compare')return WIRE.ref
  if(viewMode==='inspect'||viewMode==='lidar')return WIRE.ref
  return key==='cmp'?WIRE.ref:null
 }
 if(!showLayerCmp&&viewMode==='compare')return null
 if(st==='only_b')return WIRE.minor
 if(st==='fp')return WIRE.fp
 if(st==='err'||st==='conflict')return WIRE.err
 if(viewMode==='compare')return WIRE.cmp
 if(viewMode==='inspect'||viewMode==='lidar')return WIRE.ok
 return key==='ref'?WIRE.ok:null
}

function drawWires(f,next,u,key,pair,cx,cz){
 let n=0,m=0
 const wantWires=!pair&&((viewMode==='inspect'||viewMode==='compare')||(viewMode==='lidar'&&overlayOn))
 if(wantWires){
  const th=camMode==='top'?.15:.065
  const showArrows=(viewMode==='inspect'||viewMode==='compare')
  for(const set of ['ref','cmp']){
   if(viewMode==='compare'){
    if(set==='ref'&&!showLayerRef)continue
    if(set==='cmp'&&!showLayerCmp)continue
   }else if(viewMode==='inspect'&&set!==key&&!d.kind?.includes('consensus')){
    // In inspect mode, show boxes of the active layer (plus missed boxes)
    continue
   }
   for(const [i,b] of f[set].entries()){
    const color=wireColor(set,b,i,f,key)
    if(color==null)continue
    const id=b[1],to=d.localOnly||d.kind==='consensus'||id==null||id===-1?b:next[set].find(q=>q[1]===id&&q[0]===b[0])??b
    const X=mix(b[2],to[2],u),Z=mix(b[3],to[3],u),yaw=yawMix(b[4],to[4],u)
    if(Math.hypot(X-cx,Z-cz)>85)continue
    const y=boxBase(f,set,i,b)
    n=wireBox(n,X,Z,yaw,b,color,th,y)
    if(showArrows)m=dirArrow(m,X,Z,yaw,b,color,y)
   }
  }
 }
 wires.count=n;wires.instanceMatrix.needsUpdate=true;wires.instanceColor.needsUpdate=true
 dirStems.count=m;dirStems.instanceMatrix.needsUpdate=true;dirStems.instanceColor.needsUpdate=true
}

// Zero-allocation pooled 3D-to-2D label container for Inspect mode (Track ID, class, dims, yaw)
const boxLabelsEl=$('boxLabels')
const LABEL_MAX=18
const labelPool=boxLabelsEl?Array.from({length:LABEL_MAX},()=>{
 const el=document.createElement('div')
 el.className='boxTag';el.hidden=true
 boxLabelsEl.appendChild(el)
 return {el,text:'',active:false}
}):[]
function updateBoxLabels(f,next,u,key,pair,cx,cz){
 if(!boxLabelsEl)return
 if(viewMode!=='inspect'||pair){
  if(!boxLabelsEl.hidden){
   for(const it of labelPool)it.el.hidden=true
   boxLabelsEl.hidden=true
  }
  return
 }
 boxLabelsEl.hidden=false
 const w=root.clientWidth||1,h=root.clientHeight||1
 const list=f[key]||[]
 let shownCnt=0
 for(const [i,b] of list.entries()){
  if(b[8]==='fill'||shownCnt>=LABEL_MAX)continue
  const id=b[1],to=d.localOnly||d.kind==='consensus'||id==null||id===-1?b:next[key].find(q=>q[1]===id&&q[0]===b[0])??b
  const X=mix(b[2],to[2],u),Z=mix(b[3],to[3],u)
  if(Math.hypot(X-cx,Z-cz)>45)continue
  const y=boxBase(f,key,i,b)+b[7]+.35
  const p=V(X,y,Z).project(eye)
  if(p.z>=1||p.z<=-1||Math.abs(p.x)>.93||Math.abs(p.y)>.90)continue
  const slot=labelPool[shownCnt++]
  const isAct=!!(pickedObj&&pickedObj.set===key&&pickedObj.idx===i)
  if(slot.active!==isAct){slot.active=isAct;slot.el.classList.toggle('active',isAct)}
  const deg=Math.round(((yawMix(b[4],to[4],u)*180/pi)%360+360)%360)
  const cls=labels[b[0]]||b[0]
  const txt=cls+(id>=0?' #'+id:'')+' · '+b[5].toFixed(1)+'×'+b[6].toFixed(1)+'×'+b[7].toFixed(1)+'m · '+deg+'°'
  if(slot.text!==txt){slot.text=txt;slot.el.textContent=txt}
  const px=Math.round((1+p.x)*.5*w),py=Math.round((1-p.y)*.5*h)
  slot.el.style.transform='translate3d('+px+'px,'+py+'px,0) translate(-50%,-100%)'
  slot.el.hidden=false
 }
 for(let k=shownCnt;k<LABEL_MAX;k++)labelPool[k].el.hidden=true
}

let orbit=0,pitchBias=0,panX=0,panZ=0,zoom=1,drag=null,dragMoved=false,lowQuality=false
const ranges=new T.Group()
for(const r of [10,20,30,50]){
 const ring=new T.Mesh(new T.RingGeometry(r-.14,r+.14,160),new T.MeshBasicMaterial({color:0x2bb3c0,transparent:true,opacity:.72,depthWrite:false,side:T.DoubleSide,polygonOffset:true,polygonOffsetFactor:-4,polygonOffsetUnits:-4,fog:false}))
 ring.rotation.x=-pi/2;ring.position.y=.12;ring.renderOrder=8;ranges.add(ring)
 const c=document.createElement('canvas');c.width=128;c.height=56
 const g=c.getContext('2d');g.fillStyle='rgba(16,35,63,.82)';g.beginPath();g.roundRect(4,6,120,44,14);g.fill()
 g.fillStyle='#fff';g.font='600 30px Segoe UI, sans-serif';g.textAlign='center';g.textBaseline='middle';g.fillText(r+' m',64,29)
 for(const a of [pi*.25,pi*1.25]){
  const label=new T.Sprite(new T.SpriteMaterial({map:new T.CanvasTexture(c),depthTest:false,transparent:true}))
  label.scale.set(2.6,1.14,1);label.position.set(Math.cos(a)*r,.9,Math.sin(a)*r);label.renderOrder=9;ranges.add(label)
 }
}
scene.add(ranges)
let rangeOn=false // Hidden by default in clean Tesla Realistic mode; toggleable anytime
let flying=false,flight=null,lastShot='',look=new T.Vector3(),tmpLook=new T.Vector3(),shown={pos:new T.Vector3(),look:new T.Vector3()}
let smoothCamPos=null,smoothCamLook=null

root.oncontextmenu=e=>{if(e.target===renderer.domElement)e.preventDefault()}
root.onpointerdown=e=>{
 if(e.target!==renderer.domElement)return
 const isPan=e.button===2||e.shiftKey
 drag={x:e.clientX,y:e.clientY,orbit,pitchBias,panX,panZ,isPan}
 dragMoved=false
 root.setPointerCapture(e.pointerId)
}
root.onpointermove=e=>{
 if(!drag)return
 const dx=e.clientX-drag.x,dy=e.clientY-drag.y
 if(Math.hypot(dx,dy)>4)dragMoved=true
 if(drag.isPan){
  const s=.045*zoom
  panX=drag.panX-dx*s*Math.cos(orbit)-dy*s*Math.sin(orbit)
  panZ=drag.panZ+dx*s*Math.sin(orbit)-dy*s*Math.cos(orbit)
 }else{
  orbit=drag.orbit-dx*.008
  pitchBias=clamp(drag.pitchBias+dy*.005,-.32,.68)
 }
 paint()
}
root.onpointerup=e=>{
 if(drag&&!dragMoved&&e.button===0)pickObjectAt(e)
 drag=null
}
root.onpointercancel=()=>drag=null
root.onwheel=e=>{e.preventDefault();zoom=clamp(zoom+e.deltaY*.001,.48,2.4);paint()}

function pickObjectAt(event){
 if(!F||!F[index])return
 const rect=renderer.domElement.getBoundingClientRect(),ray=new T.Raycaster()
 ray.setFromCamera({x:(event.clientX-rect.left)*2/rect.width-1,y:1-(event.clientY-rect.top)*2/rect.height},eye)
 const bounds=new T.Box3(V(-.5,-.5,-.5),V(.5,.5,.5)),local=new T.Ray(),matrix=new T.Matrix4(),hit=V()
 const frame=F[index]
 let bestDist=Infinity,found=null
 const sets=viewMode==='compare'?['ref','cmp']:[mode==='student'?'cmp':'ref','ref','cmp']
 const tried=new Set()
 for(const set of sets){
  if(tried.has(set))continue;tried.add(set)
  for(const [i,b] of (frame[set]||[]).entries()){
   if(!b||b[8]==='fill')continue
   matrix.compose(V(b[2],boxBase(frame,set,i,b)+b[7]/2,b[3]),new T.Quaternion().setFromAxisAngle(UP,b[4]),V(b[6],b[7],b[5]))
   local.copy(ray.ray).applyMatrix4(matrix.clone().invert())
   if(local.intersectBox(bounds,hit)){
    const dist=hit.applyMatrix4(matrix).distanceToSquared(eye.position)
    if(dist<bestDist){bestDist=dist;found={set,idx:i,box:b,frameId:frame.id}}
   }
  }
 }
 if(!found)return
 pickedObj=found
 // If object corresponds to an issue/review row in this frame, select it; otherwise smoothly glide camera to it
 const matchedRow=(byFrame[index]||[]).find(r=>(found.set==='ref'&&r.issue.ref_idx===found.idx)||(found.set==='cmp'&&r.issue.cmp_idx===found.idx))
 if(matchedRow&&typeof selectClickedRow==='function'){
  selectClickedRow(matchedRow,found)
 }else{
  setCamMode('target')
  if(typeof showPickedInfo==='function')showPickedInfo(found)
 }
}

function applyGraphicsQuality(q){
 gfxQuality=q
 lowQuality=(q==='low')
 renderer.shadowMap.enabled=(q!=='low')
 const sz=q==='high'?1536:1024
 sun.shadow.mapSize.set(sz,sz)
 if(sun.shadow.map){sun.shadow.map.dispose();sun.shadow.map=null}
 shadowDirty=true
 if(envPayload)rebuildReconstructedEnv()
 resize()
}

function resize(){
 const w=root.clientWidth,h=root.clientHeight
 const maxPR=gfxQuality==='low'?1:gfxQuality==='medium'?1.25:1.6
 renderer.setPixelRatio(Math.min(devicePixelRatio||1,maxPR));renderer.setSize(w,h,false)
 eye.aspect=Math.max(.1,w/Math.max(1,h));eye.updateProjectionMatrix();paint()
}
function lighten(){
 if(gfxQuality==='high')applyGraphicsQuality('medium')
 else if(gfxQuality==='medium')applyGraphicsQuality('low')
}
function egoAt(t){
 const points=d.path
 if(points.length<2||d.localOnly)return {x:0,z:0,a:0,s:0,speed:0,steer:0}
 let i=clamp(Math.floor(t*20),0,points.length-2)
 while(i>0&&points[i][0]>t)i--
 while(i<points.length-2&&points[i+1][0]<=t)i++
 const p=points[i],q=points[i+1],r=clamp((t-p[0])/Math.max(.0001,q[0]-p[0]),0,1)
 const k=points[Math.max(0,i-5)],l=points[Math.min(points.length-1,i+5)]
 const dt=Math.max(.001,l[0]-k[0]),ds=l[4]-k[4]
 return {x:mix(p[1],q[1],r),z:mix(p[2],q[2],r),a:yawMix(p[3],q[3],r),s:mix(p[4],q[4],r),
 speed:ds/dt,steer:Math.abs(ds)>.05?clamp(Math.atan2((yawMix(k[3],l[3],1)-k[3])*2.83,ds),-.55,.55):0}
}

// Fallback per-frame road polygon (used only while reconstructed LiDAR mesh is still loading)
const frameRoadMat=new T.MeshStandardMaterial({color:0x555e68,roughness:.9,metalness:.03,side:T.DoubleSide})
let frameRoadOn=null
function frameRoad(f){
 if(envPayload?.frames?.[f.id]){if(frameRoadOn)frameRoadOn.visible=false;return}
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

// Raw 6-camera colored LiDAR points (ONLY shown when user switches to Mode D: 'lidar')
const cloudMat=new T.PointsMaterial({size:.15,vertexColors:true,sizeAttenuation:true})
const clouds=new Map()
let cloudOn=null
function loadCloud(f){
 if(!f?.cloud||clouds.has(f.id))return
 const entry={pts:null};clouds.set(f.id,entry)
 fetch(f.cloud.url).then(async r=>{
  if(!r.ok)return null
  const hdrN=Number(r.headers.get('X-Cloud-Points'))
  const hdrO=r.headers.get('X-Cloud-Origin')
  const buf=await r.arrayBuffer()
  return {buf,n:hdrN||f.cloud.n,origin:hdrO?hdrO.split(',').map(Number):f.cloud.origin}
 }).then(res=>{
  if(!res||!res.buf||!res.n)throw Error('LiDAR')
  if(clouds.get(f.id)!==entry)return
  const n=res.n,q=new Int16Array(res.buf,0,n*3),c=new Uint8Array(res.buf,n*6,n*3)
  const pos=new Float32Array(n*3),col=new Float32Array(n*3)
  for(let i=0;i<n*3;i++){pos[i]=q[i]/100;col[i]=c[i]/255}
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.BufferAttribute(pos,3));g.setAttribute('color',new T.BufferAttribute(col,3))
  const pts=new T.Points(g,cloudMat)
  pts.position.set(res.origin[0]||0,0,res.origin[1]||0);pts.visible=false;pts.frustumCulled=false
  scene.add(pts);entry.pts=pts;entry.n=n
  if(cloudOn===f.id&&viewMode==='lidar'){pts.visible=true;paint()}
 }).catch(()=>{entry.failed=true;if(cloudOn===f.id&&clouds.get(f.id)===entry)paint()})
}
// Cảnh tĩnh thật: điểm tô màu của mọi khung gộp theo hành trình (nhà, cây, vỉa hè, xe đỗ). Hiện ở mọi chế độ.
const staticMat=new T.PointsMaterial({size:.2,vertexColors:true,sizeAttenuation:true,fog:false})
let staticPts=null,staticFor=null
function sceneStatic(){
 const sc=d.staticCloud
 if(staticFor!==d){
  staticFor=d
  if(staticPts){scene.remove(staticPts);staticPts.geometry.dispose();staticPts=null}
  if(sc?.url)fetch(sc.url).then(r=>r.ok?r.arrayBuffer():null).then(buf=>{
   if(!buf||staticFor?.staticCloud!==sc)return
   const n=sc.n,q=new Int16Array(buf,0,n*3),c=new Uint8Array(buf,n*6,n*3)
   const pos=new Float32Array(n*3),col=new Float32Array(n*3)
   for(let i=0;i<n*3;i++){pos[i]=q[i]/100;col[i]=c[i]/255}
   const g=new T.BufferGeometry()
   g.setAttribute('position',new T.BufferAttribute(pos,3));g.setAttribute('color',new T.BufferAttribute(col,3))
   staticPts=new T.Points(g,staticMat);staticPts.frustumCulled=false;scene.add(staticPts);paint()
  }).catch(()=>{})
 }
 if(staticPts)staticPts.visible=viewMode!=='lidar'
}
function frameCloud(f,next){
 sceneStatic()
 const wantCloud=(viewMode==='lidar')
 for(const [id,e] of clouds)if(e.pts)e.pts.visible=(wantCloud&&id===f.id)
 cloudOn=wantCloud&&f.cloud?f.id:null
 if(wantCloud){
  loadCloud(f);loadCloud(next)
  const idx=d.frames.indexOf(f)
  for(const [id,e] of clouds){const j=d.frames.findIndex(x=>x.id===id);if(Math.abs(j-idx)>3){if(e.pts){scene.remove(e.pts);e.pts.geometry.dispose()}clouds.delete(id)}}
 }
 const status=$('cloudStatus')
 if(wantCloud){
  const entry=clouds.get(f.id)
  const ptsCount=entry?.n||f.cloud?.n||0
  const text=!f.cloud?'Bộ đề này chưa có tệp điểm LiDAR gốc':entry?.failed?'Chưa tải được điểm LiDAR':entry?.pts?'LiDAR gốc · '+ptsCount.toLocaleString('vi-VN')+' điểm':'Đang tải điểm LiDAR gốc…'
  status.hidden=false
  if(status.textContent!==text)status.textContent=text
 }else{
  status.hidden=true
 }
}

function resolveModelKind(kind,b){
 if(kind==='car'&&(b[7]>=1.68||b[6]>=2.04))return 'suv'
 return kind
}
function scaleTrafficModel(obj,modelKind,b){
 if(modelKind==='car')obj.scale.set(b[6]/1.96,b[7]/1.55,b[5]/4.7)
 else if(modelKind==='suv')obj.scale.set(b[6]/2.08,b[7]/1.76,b[5]/4.74)
 else if(modelKind==='truck'||modelKind==='bus'||modelKind==='trailer'||modelKind==='construction_vehicle')obj.scale.set(b[6]/2.36,b[7]/3.26,b[5]/8)
 else if(modelKind==='pedestrian')obj.scale.setScalar(b[7]/1.74)
 else if(modelKind==='traffic_cone'||modelKind==='cone')obj.scale.set(Math.max(.5,b[6]/.48),Math.max(.5,b[7]/.78),Math.max(.5,b[5]/.48))
 else if(modelKind==='barrier'||modelKind==='movable_object.barrier')obj.scale.set(Math.max(.5,b[6]/.6),Math.max(.5,b[7]/.88),Math.max(.5,b[5]/1.86))
 else obj.scale.set(b[6]/.7,b[7]/1.65,b[5]/1.95)
}

function drawWorld(f,next,u,issue,show){
 const interpU=d.localOnly?0:u
 if(envPayload?.frames)ensureFrameEnv(f.id)
 frameRoad(f);frameCloud(f,next)
 const key=show==='student'?'cmp':'ref',focus=key==='cmp'?issue?.cmp_idx:issue?.ref_idx
 const pair=focusPair(f,issue,key)
 const consensus=d.kind==='consensus'
 const lidarOnly=(viewMode==='lidar')
 cloudMat.size=pair?.065:.14
 inspection.visible=!!pair
 const decor=road?.children.find(child=>child.name==='street-decor')
 if(decor)decor.visible=!pair&&!lidarOnly
 if(envRoot)envRoot.visible=!lidarOnly

 let {x,z,a,s,speed,steer}=egoAt(t)
 const egoY=envSampleY(x,z)
 const prev=egoAt(t-.275),after=egoAt(t+.21)
 const sx=pair?Math.round(pair.x):Math.round((x-7*Math.sin(a))/3)*3
 const sz=pair?Math.round(pair.z):Math.round((z-7*Math.cos(a))/3)*3
 const nowMs=performance.now()
 if(renderer.shadowMap.enabled&&(shadowDirty||sx!==lastSunX||sz!==lastSunZ||(playing&&!d.localOnly&&nowMs-lastShadowMs>80))){
  sun.target.position.set(sx,egoY,sz);sun.position.set(sx-56,egoY+93,sz-42)
  sun.target.updateMatrixWorld()
  renderer.shadowMap.needsUpdate=true
  lastSunX=sx;lastSunZ=sz;lastShadowMs=nowMs;shadowDirty=false
 }
 $('km').textContent=d.localOnly||d.path.length<2?'—':Math.round(speed*3.6)

 ego.visible=!pair&&camMode!=='cockpit'&&!lidarOnly
 ego.position.set(x-Math.sin(a)*1.24,egoY+.012,z-Math.cos(a)*1.24);ego.rotation.y=a
 ego.userData.animate(s,steer,prev.speed-after.speed>.32)

 ranges.position.set(x,egoY,z);ranges.visible=rangeOn&&!pair
 if(roadTrack){roadTrack.material.uniforms.pos.value=s;roadTrack.visible=!pair&&follow&&!d.localOnly&&d.path.length>1&&!lidarOnly}

 // Camera positioning across 5 modes
 if(!pair){
  let tgtPos=V(),tgtLook=V()
  if(camMode==='cockpit'){
   const cx=x-Math.sin(a)*.85,cz=z-Math.cos(a)*.85
   tgtPos.set(cx,egoY+1.42,cz)
   tgtLook.set(cx-Math.sin(a+orbit*.65)*24,egoY+1.25-pitchBias*8,cz-Math.cos(a+orbit*.65)*24)
  }else if(camMode==='top'){
   const tx=x-Math.sin(a)*8+panX,tz=z-Math.cos(a)*8+panZ
   tgtPos.set(tx+Math.sin(a+orbit)*.12,egoY+54*zoom,tz+Math.cos(a+orbit)*.12)
   tgtLook.set(tx,egoY,tz)
  }else if(camMode==='overview'){
   const tx=x-Math.sin(a)*12+panX,tz=z-Math.cos(a)*12+panZ
   const dir=a+.68+orbit,dist=28*zoom,pitch=clamp(.52+pitchBias,.16,1.38)
   tgtPos.set(tx+Math.sin(dir)*dist*Math.cos(pitch),egoY+Math.sin(pitch)*dist,tz+Math.cos(dir)*dist*Math.cos(pitch))
   tgtLook.set(tx,egoY+.6,tz)
  }else if(camMode==='target'&&(pickedObj||issue)){
   const tb=pickedObj&&pickedObj.frameId===f.id?pickedObj.box:(issue?(f.ref[issue.ref_idx]||f.cmp[issue.cmp_idx]):null)
   if(tb){
    const by=envSampleY(tb[2],tb[3])
    const dir=tb[4]+.75+orbit,dist=Math.max(5.5,Math.hypot(tb[5],tb[6])*2.6)*zoom,pitch=clamp(.38+pitchBias,.12,1.3)
    tgtPos.set(tb[2]+Math.sin(dir)*dist*Math.cos(pitch),by+tb[7]*.5+Math.sin(pitch)*dist,tb[3]+Math.cos(dir)*dist*Math.cos(pitch))
    tgtLook.set(tb[2],by+tb[7]*.45,tb[3])
   }else{
    const dir=a+orbit,dist=9.2*zoom
    tgtPos.set(x+Math.sin(dir)*dist,egoY+4.1*zoom,z+Math.cos(dir)*dist)
    tgtLook.set(x-Math.sin(a)*10.5,egoY+.4,z-Math.cos(a)*10.5)
   }
  }else{
   // Default 'chase': elevated behind Ego Vehicle with Tesla-style forward look
   const dir=(d.localOnly?0:yawMix(egoAt(t-.64).a,a,.025))+orbit
   const dist=9.0*zoom,h=clamp(4.15+pitchBias*4.2,1.6,18)*zoom
   tgtPos.set(x+panX+Math.sin(dir)*dist,egoY+h,z+panZ+Math.cos(dir)*dist)
   tgtLook.set(x+panX-Math.sin(a)*11.5,egoY+.45,z+panZ-Math.cos(a)*11.5)
  }
  eye.position.copy(tgtPos)
  look.copy(tgtLook)
  eye.lookAt(look)
 }

 // Smooth flight transitions between camera views / inspected targets
 const shot=pair?'p'+f.id+'|'+issue.ref_idx+'|'+issue.cmp_idx:camMode==='target'?'tg'+(pickedObj?.idx??issue?.ref_idx??issue?.cmp_idx??0):camMode
 if(shot!==lastShot){
  if(lastShot&&!matchMedia('(prefers-reduced-motion: reduce)').matches)flight={pos:shown.pos.clone(),look:shown.look.clone(),start:performance.now()}
  lastShot=shot
 }
 flying=false
 if(flight){
  const fu=Math.min(1,(performance.now()-flight.start)/(consensus?360:720)),k=fu*fu*(3-2*fu)
  if(fu<1){
   flying=true
   eye.position.lerpVectors(flight.pos,eye.position,k)
   eye.lookAt(tmpLook.lerpVectors(flight.look,look,k))
  }else flight=null
 }
 shown.pos.copy(eye.position);shown.look.copy(flying?tmpLook:look)
 scene.fog.density=camMode==='top'||lidarOnly?.0035:.0082
 sky.position.copy(eye.position);eye.updateMatrixWorld()

 // Render 3D Vehicle / Pedestrian / Cone / Barrier Models
 for(let o of actors.children)o.visible=false
 for(let k in used)used[k]=0
 let anchor=null
 const renderSet=viewMode==='compare'?(showLayerRef?'ref':showLayerCmp?'cmp':null):key
 if(!lidarOnly&&renderSet){
  const list=f[renderSet]||[]
  for(const [i,b] of list.entries()){
   const selected=pair&&renderSet===key&&i===focus
   const kind=b[0],id=b[1]
   const to=d.localOnly||consensus||selected||id==null||id===-1?b:next[renderSet].find(q=>q[1]===id&&q[0]===kind)??b
   const X=mix(b[2],to[2],interpU),Z=mix(b[3],to[3],interpU)
   if(pair&&!selected){
    const dx=eye.position.x-pair.x,dz=eye.position.z-pair.z
    const r=clamp(((X-pair.x)*dx+(Z-pair.z)*dz)/Math.max(.001,dx*dx+dz*dz),0,1)
    if(Math.hypot(X-pair.x-r*dx,Z-pair.z-r*dz)<.7+.5*Math.hypot(b[5],b[6]))continue
   }
   if(!selected&&Math.hypot(X-(pair?.x??x),Z-(pair?.z??z))>85)continue
   const modelKind=resolveModelKind(kind,b)
   const variant=modelKind==='car'&&b[7]>1.62?(id===13?1:4):Math.abs(id|0)%6,code=modelKind+variant
   if(!models[code]){models[code]=trafficModel(modelKind,variant);models[code].traverse(o=>{if(o.isMesh&&!o.material.transparent)o.castShadow=o.receiveShadow=true});pool[code]=[];used[code]=0}
   const ix=used[code]++
   if(!pool[code][ix]){let o=models[code].clone(true);actors.add(o);pool[code].push(o)}
   const y=selected?(key==='cmp'?pair.yc:pair.yr):boxBase(f,renderSet,i,b)
   const obj=pool[code][ix];obj.visible=true;obj.position.set(X,y,Z);obj.rotation.y=yawMix(b[4],to[4],interpU)
   scaleTrafficModel(obj,modelKind,b)
   const spd=d.localOnly?0:Math.hypot(to[2]-b[2],to[3]-b[3])/Math.max(.01,next.t-f.t)
   animateTraffic(obj,modelKind,d.localOnly?0:mix(b[10]||0,to[10]||0,interpU),spd)
   if(!pair&&renderSet===key&&i===focus){
     anchor=V(X,y+b[7]+.39,Z)
     rings.position.set(X,y,Z);rings.scale.setScalar(Math.max(.8,Math.hypot(b[5],b[6])*.52))
     outline.position.set(X,y+b[7]/2,Z);outline.rotation.y=obj.rotation.y;outline.scale.set(b[6],b[7],b[5])
     heading.position.set(X,y+.22,Z);heading.rotation.y=obj.rotation.y;heading.scale.setScalar(Math.max(1.25,b[5]*.74))
   }
  }
 }

 // Update Student Error Simulation & Illustrative ADAS Consequence 3D visuals
 if(issue&&(!consensus||inspectTarget)){
  const rBox=issue.ref_idx!=null?f.ref[issue.ref_idx]:null
  const cBox=issue.cmp_idx!=null?f.cmp[issue.cmp_idx]:null
  const refB=rBox||cBox
  const bY=refB?boxBase(f,rBox?'ref':'cmp',rBox?issue.ref_idx:issue.cmp_idx,refB):0
  errorSim.update({issue,refBox:rBox,cmpBox:cBox,egoPos:{x,z},baseY:bY,now:performance.now()})
 }else{
  errorSim.update(null)
 }

 drawWires(f,next,interpU,key,pair,pair?.x??x,pair?.z??z)
 updateBoxLabels(f,next,interpU,key,pair,pair?.x??x,pair?.z??z)
 rings.visible=outline.visible=!!anchor&&!errorSim.root.visible
 heading.visible=!!anchor&&issue?.kinds?.includes('yaw')
 let badge=$('target');badge.hidden=true
 if(pair)anchor=pair.anchor
 if(anchor){
  const p=anchor.project(eye)
  if(p.z<1&&p.z>-1&&Math.abs(p.x)<.86&&Math.abs(p.y)<.86){
   badge.hidden=false;badge.style.left=(1+p.x)*50+'%';badge.style.top=(1-p.y)*50+'%'
   const b=pair?.label??f[key][focus]
   const ghost=pair?.ghost?(key==='cmp'?'Thiếu hộp · ':'Hộp thừa · '):''
   const errTxt=issue?.kinds?.[0]&&descriptions[issue.kinds[0]]?' · '+descriptions[issue.kinds[0]][0]:''
   badge.textContent='Khung '+index+' · '+ghost+(labels[b[0]]||b[0])+(b[1]>=0?' #'+b[1]:'')+errTxt
  }
 }
 renderer.render(scene,eye)
}
