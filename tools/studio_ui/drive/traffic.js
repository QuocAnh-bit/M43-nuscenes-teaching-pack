/* Procedural traffic, metres, Y up and -Z forward. Parts sharing a pivot are
   combined so clones share immutable buffers and animate independently. */
const {trafficModel,animateTraffic}=(()=>{
 const T=THREE, pi=Math.PI, sides=[-1,1]
 const unitBox=new T.BoxGeometry(),unitBall=new T.SphereGeometry(1,10,7)
 const tyre=0x20232a,trim=0x29323b,glass=0x304051,silver=0xa6b3bb,led=0xff2835
 const bodyMaterial=new T.MeshStandardMaterial({vertexColors:true,roughness:.32,metalness:.28,envMapIntensity:1.05})
 const clothMaterial=new T.MeshStandardMaterial({vertexColors:true,roughness:.85,metalness:.02})
 const cyl=new T.CylinderGeometry(1,1,1,20),thin=new T.CylinderGeometry(1,1,1,8)
 class Part{
  constructor(){this.xyz=[];this.rgb=[];this.nrm=[];this.idx=[]}
  append(geo,color){
   const p=geo.attributes.position,n=geo.attributes.normal,start=this.xyz.length/3
   const c=new T.Color(color)
   for(let i=0;i<p.count;i++){
    this.xyz.push(p.getX(i),p.getY(i),p.getZ(i))
    this.nrm.push(n.getX(i),n.getY(i),n.getZ(i))
    this.rgb.push(c.r,c.g,c.b)
   }
   if(geo.index)for(let j of geo.index.array)this.idx.push(start+j)
   else for(let j=0;j<p.count;j++)this.idx.push(start+j)
   return this
  }
  mesh(parent,x=0,y=0,z=0,material=bodyMaterial){
   const geo=new T.BufferGeometry()
   for(let [k,arr] of [['position',this.xyz],['normal',this.nrm],['color',this.rgb]])
    geo.setAttribute(k,new T.Float32BufferAttribute(arr,3))
   geo.setIndex(this.idx)
   const m=new T.Mesh(geo,material);m.position.set(x,y,z);parent.add(m)
   return m
  }
  box(c,x,y,z,w,h,d,rx=0,ry=0,rz=0){
   this.append(unitBox.clone().scale(w,h,d).rotateX(rx).rotateY(ry).rotateZ(rz).translate(x,y,z),c)
  }
  oval(c,x,y,z,w,h,d,tilt=0){
   this.append(unitBall.clone().scale(w,h,d).rotateX(tilt).translate(x,y,z),c)
  }
  disc(c,x,r,w){this.append(cyl.clone().scale(r,w,r).rotateZ(pi/2).translate(x,0,0),c)}
  tube(c,p1,p2,r1,r2=r1){
   const a=new T.Vector3(...p1),b=new T.Vector3(...p2),v=b.clone().sub(a)
   const geo=r1===r2?thin.clone().scale(r1,v.length(),r1):new T.CylinderGeometry(r2,r1,v.length(),8)
   geo.applyQuaternion(new T.Quaternion().setFromUnitVectors(new T.Vector3(0,1,0),v.normalize()))
   const mid=a.lerp(b,.5);this.append(geo.translate(mid.x,mid.y,mid.z),c)
  }
  skin(c,rows){
   const n=rows[0].length,positions=rows.flat(2),indices=[]
   for(let i=0;i<rows.length;i++)for(let j=0;j<n;j++){
    const a=n*i+j,b=n*i+(j+1)%n
    if(i>0)indices.push(a-n,b-n,b,a-n,b,a)
    if(j>0&&j<n-1){
     if(!i)indices.push(0,b,a)
     if(i===rows.length-1)indices.push(i*n,a,b)
    }
   }
   const g=new T.BufferGeometry()
   g.setAttribute('position',new T.Float32BufferAttribute(positions,3))
   g.setIndex(indices);g.computeVertexNormals();this.append(g,c)
  }
  shell(c,sections){
   this.skin(c,sections.map(([z,w,b,h,t=.96])=>{
    const contour=[[0,0],[.9,0],[.975,.065],[1,.25],[1,.68],[.994,.79],[t,.94],[t*.92,.99],[0,1]]
    return contour.concat(contour.slice(1,-1).reverse().map(([u,v])=>[-u,v])).map(([u,v])=>[u*w,b+(h-b)*v,z])
   }))
  }
  body(c,rings){
   this.skin(c,rings.map(([y,w,d,z=0])=>Array.from({length:12},(_,k)=>[Math.cos(k*pi/6)*w,y,z-Math.sin(k*pi/6)*d])))
  }
 }
 function axle(g,z,r,half,thickness,spokes=5){
  const wheel=new Part()
  for(const sign of sides){
   const x=sign*(half-thickness/2)
   wheel.disc(tyre,x,r,thickness)
   wheel.disc(0x141820,sign*half,r*.79,.008)
   wheel.disc(silver,sign*(half+.006),r*.7,.01)
   wheel.disc(0x3b424b,sign*(half+.014),r*.61,.01)
   for(let i=0;i<spokes;i++){
    const a=i*2*pi/spokes
    wheel.box(0xc2ccd1,sign*(half+.024),Math.cos(a)*r*.37,Math.sin(a)*r*.37,.012,r*.587,r*.105,a)
   }
   wheel.disc(silver,sign*(half+.03),r*.22,.016)
  }
  wheel.mesh(g,0,r,z).userData.radius=r
 }
 function smallVehicle(g,v){
  const p=new Part(),van=v===1||v===4
  const paint=[0x929da9,0xe5e4de,0x40576c,0x983e40,0x84919a,0xc5bfb5][v]
  shadow(g,3.3,6.2)
  p.shell(paint,[[-2.35,.705,.235,.7],[-2.27,.862,.17,.79],[-2.09,.938,.169,.88],[-1.51,.955,.162,.963],[-.92,.935,.159,.983],[.91,.938,.163,1],[1.53,.954,.165,1.03],[2.16,.92,.184,1.015],[2.32,.849,.233,.945]])
  p.shell(glass,[[-1.345,.852,.904,.952],[-.585,.83,.916,1.44,.9],[-.22,.84,.929,1.529,.875],[.62,.846,.947,1.519,.875],van?[1.824,.851,.96,1.49,.88]:[.937,.85,.96,1.461,.866],van?[2.196,.855,.976,1.04]:[1.824,.859,.976,1.04]])
  p.shell(paint,[[-.57,.755,1.422,1.456],[-.22,.742,1.49,1.555],[.6,.741,1.5,1.55],van?[1.85,.76,1.44,1.522]:[.953,.736,1.42,1.488]])
  p.box(tyre,0,.211,0,1.57,.127,4.42)
  p.box(trim,0,.452,-2.35,1.055,.235,.025)
  p.box(0x303941,0,.639,-2.349,.72,.127,.024)
  p.box(0xdce3e4,0,.683,-2.365,.745,.019,.011)
  p.box(0xece9de,0,.425,-2.382,.392,.108,.012)
  p.box(trim,0,.329,2.314,1.541,.122,.067)
  p.box(0x666d74,0,.666,2.328,.495,.185,.029)
  p.box(0xffecd1,0,.676,2.35,.406,.112,.019)
  p.box(silver,0,.812,2.331,.94,.027,.022)
  p.oval(0xd6dce1,0,.883,2.326,.062,.036,.013)
  for(const s of sides){
   p.tube(paint,[s*.836,.938,-1.303],[s*.736,1.447,-.577],.052,.04)
   p.tube(paint,[s*.742,van?1.478:1.441,van?1.82:.922],[s*.827,1.003,van?2.174:1.797],.079,.104)
   p.box(trim,s*.838,1.186,.235,.026,.489,.103,0,0,s*.047)
   p.box(silver,s*.884,.966,.279,.028,.024,2.77)
   p.box(trim,s*.947,.231,0,.039,.092,2.38)
   for(const z of [.037,1.033])p.box(silver,s*.946,.846,z,.021,.027,.187)
   p.tube(trim,[s*.851,.958,-.79],[s*.988,1.028,-.804],.021)
   p.oval(paint,s*.997,1.034,-.81,.104,.059,.076)
   p.oval(0xb4c2c8,s*.999,1.035,-.766,.081,.043,.032)
   p.box(0xb3c5d5,s*.638,.686,-2.314,.416,.097,.049,0,-s*.24)
   p.box(0xfaffff,s*.638,.676,-2.341,.409,.035,.018,0,-s*.24)
   p.box(0x921627,s*.654,.801,2.32,.406,.119,.049,0,s*.101)
   p.box(led,s*.656,.826,2.345,.389,.027,.015,0,s*.101)
   p.box(0xfd3939,s*.705,.385,2.353,.166,.032,.017)
   if(van){
    p.box(trim,s*.838,1.206,1.253,.036,.482,.113)
    p.box(0x4b555f,s*.667,1.537,.627,.033,.035,2.154)
   }
  }
  p.mesh(g)
  for(let z of [-1.482,1.473])axle(g,z,.346,.968,.201)
 }
 function commercial(g,v,bus){
  const p=new Part(),paint=[0xdfdfd8,0x91a2b7,0x778ca1,0xc95c40,0xf0ece0,0xc0c6d1][v]
  shadow(g,4.13,10.4)
  p.box(tyre,0,.637,.183,2.112,.377,7.448)
  if(bus){
   p.shell(0xd1d6ce,[[-3.994,1.027,.356,2.954],[-3.738,1.171,.26,3.131],[3.784,1.175,.261,3.125],[3.973,1.064,.343,3.016]])
   p.box(0xb7bdc2,0,3.164,.718,1.65,.184,3.787)
   p.box(glass,0,1.988,-3.995,2.041,1.614,.02)
   p.box(glass,0,2.131,3.988,1.967,1.233,.027)
   p.box(0x167879,0,.718,0,2.341,.711,7.785)
   for(const s of sides){
    p.box(glass,s*1.167,2.103,0,.028,1.168,7.487)
    for(let j=-3;j<4;j++)p.box(trim,s*1.19,2.103,j,.03,1.168,.083)
    p.box(0xc85537,s*1.172,1.215,0,.017,.133,7.558)
   }
  }else{
   p.shell(paint,[[-3.989,1.019,.484,2.648],[-3.764,1.115,.401,2.894],[-2.107,1.115,.397,2.911],[-1.992,1.05,.477,2.87]])
   p.box(glass,0,1.923,-3.989,1.968,1.05,.019)
   p.box(0xc9cdd2,0,2.103,1.01,2.344,2.314,5.918)
   p.box(0x888e94,0,.953,1.016,2.351,.156,5.893)
   for(const s of sides){
    p.box(glass,s*1.121,1.933,-3.073,.018,.952,1.162)
    p.box(0x5d676a,s*1.113,1.276,-2.474,.031,.063,.146)
    p.box(0xe6e5e3,s*.56,2.095,3.977,1.076,2.15,.041)
    p.box(0x737b81,s*.314,2.094,4.01,.029,2.094,.025)
    for(let y of [1.263,2,2.876])p.box(0x7b8187,s*1.046,y,4.017,.177,.065,.04)
    for(let j=0;j<18;j++)p.box(0xbec1c4,s*1.175,2.137,-1.842+j*.335,.018,2.132,.04)
    p.box(0xe8b45e,s*1.184,1.169,1.014,.021,.049,5.751)
   }
   p.box(trim,0,1.057,-3.996,1.309,.497,.02)
   for(let k=0;k<4;k++)p.box(0x687482,0,.889+k*.102,-4.013,1.241,.039,.018)
  }
  p.box(0x515e66,0,.504,-3.966,2.178,.259,.11)
  p.box(0x626973,0,.484,3.963,2.248,.211,.088)
  p.box(0xe8c275,0,.506,4.018,.444,.118,.018)
  for(let s of sides){
   p.box(0xe6f4ff,s*.884,.711,-3.984,.318,.175,.063)
   p.box(0xf12624,s*.951,.767,3.981,.308,.125,.089)
   p.box(0xfdb33c,s*.951,.87,3.987,.308,.057,.097)
   p.tube(trim,[s*1.054,2.376,-3.646],[s*1.28,2.336,-3.903],.03)
   p.box(trim,s*1.268,2.079,-3.931,.173,.539,.101)
  }
  p.mesh(g)
  for(let z of [-2.723,2.477])axle(g,z,.495,1.197,.282,8)
 }
 function pedestrian(g,v){
  const shirt=[0x436180,0xe1e6ee,0x4f8984,0xc7bd45,0x893d3f,0x3d4959][v],skin=[0xaa704e,0xc68961,0xdfac86,0x946446,0xe9b396,0xa56d49][v]
  const pants=[0x343d4b,0x485e76,0x393834,0x384962,0x374155,0x997a5e][v],hair=0x342a24
  const chest=new Part()
  chest.oval(pants,0,.901,0,.176,.127,.122)
  chest.body(shirt,[[.889,.173,.139],[.988,.176,.134],[1.132,.161,.112],[1.298,.19,.122],[1.379,.201,.11],[1.426,.179,.103],[1.474,.072,.074]])
  chest.tube(skin,[0,1.433,0],[0,1.562,-.01],.06)
  chest.oval(skin,0,1.598,-.021,.096,.132,.108)
  chest.oval(skin,0,1.577,-.122,.02,.026,.024)
  chest.oval(hair,0,1.658,-.009,.106,.085,.123)
  chest.oval(hair,0,1.609,.049,.098,.093,.066)
  if(v===3){
   chest.oval(0xf7d355,0,1.675,-.01,.121,.077,.132)
   chest.oval(0xf8d964,0,1.635,-.026,.128,.011,.162)
   chest.body(0xe7edf5,[[1.055,.18,.14],[1.108,.173,.138]])
   for(let s of sides)chest.tube(0xd3dcdf,[s*.08,1.106,.108],[s*.114,1.42,.081],.022)
  }else if(v===1||v===4){
   chest.oval(0x363941,0,1.225,.142,.153,.219,.093)
   chest.oval(0x545968,0,1.178,.219,.113,.098,.031)
   for(let s of sides)chest.tube(0x292e39,[s*.119,1.423,-.066],[s*.086,1.129,-.113],.021)
  }
  shadow(g,.996,.951)
  const trunk=chest.mesh(g,0,0,0,clothMaterial)
  for(let s of sides){
   const leg=new Part()
   leg.tube(pants,[0,0,0],[0,-.405,0],.091,.063)
   leg.oval(pants,0,-.396,-.01,.068,.069,.072)
   const thigh=leg.mesh(trunk,s*.089,.903,0,clothMaterial)
   const shank=new Part()
   shank.tube(pants,[0,0,0],[0,-.409,0],.064,.046)
   shank.oval(pants,0,-.144,.013,.066,.153,.064)
   shank.oval(0x272b32,0,-.436,-.046,.064,.056,.132)
   shank.oval(0xb4b3ae,0,-.469,-.047,.065,.025,.133)
   shank.mesh(thigh,0,-.403,0,clothMaterial)
   const arm=new Part()
   arm.oval(shirt,0,-.042,0,.07,.096,.079)
   arm.tube(shirt,[0,0,0],[s*.021,-.186,.022],.065,.059)
   arm.tube(skin,[s*.021,-.175,.022],[s*.028,-.288,.036],.048,.041)
   arm.tube(skin,[s*.028,-.28,.036],[s*.021,-.529,-.04],.044,.031)
   arm.oval(skin,s*.019,-.564,-.058,.032,.067,.041,.194)
   arm.mesh(trunk,s*.191,1.373,0,clothMaterial)
  }
 }
 function cycle(g,v,motor){
  const p=new Part(),paint=[0xba3834,0xa4b3c0,0x405e7d,0x349081,0x734348,0x51595e][v]
  shadow(g,1.15,2.599)
  for(let s of sides){
   const wheel=new Part()
   wheel.append(new T.TorusGeometry(motor?.251:.306,motor?.077:.022,7,21).rotateY(pi/2),tyre)
   for(let j=0;j<6;j++)wheel.box(silver,0,0,0,.021,motor?.041:.009,.604,j*pi/6)
   wheel.disc(trim,0,motor?.137:.048,motor?.157:.08)
   wheel.mesh(g,0,.328,s*.646).userData.radius=.328
   p.tube(paint,[s*.081,.328,.646],[s*.054,.304,0],.027)
   p.tube(silver,[s*.082,.328,-.646],[s*.062,.996,-.417],.023)
  }
  p.tube(paint,[0,.311,0],[0,.87,-.462],.043)
  p.tube(paint,[0,.311,0],[0,.881,.17],.032)
  p.tube(paint,[0,.834,.153],[0,.833,-.451],.031)
  p.tube(paint,[0,.328,.646],[0,.812,.146],.024)
  p.oval(trim,0,.873,.209,motor?.205:.102,.058,motor?.421:.151)
  p.box(trim,0,1.002,-.422,.635,.037,.032)
  if(motor){
   p.oval(paint,0,.826,-.197,.212,.173,.341)
   p.oval(trim,0,.494,-.052,.191,.188,.278)
   p.oval(paint,0,.778,.51,.194,.106,.227)
   p.oval(0xf8efce,0,.919,-.588,.139,.114,.069)
   p.box(led,0,.812,.718,.175,.059,.057)
  }
  // Rider in a forward lean, with hands on the handlebars and feet on the pegs.
  p.oval(paint,0,1.193,.052,.188,.333,.141,-.337)
  p.oval(0x3b424d,0,1.534,-.093,.129,.139,.15)
  p.oval(motor?glass:0xb47854,0,1.506,-.197,.111,.088,.064)
  for(const s of sides){
   p.tube(trim,[s*.092,.945,.186],[s*.22,.744,-.202],.091,.072)
   p.tube(trim,[s*.22,.744,-.202],[s*.189,.357,0],.068,.051)
   p.oval(0x36363c,s*.19,.339,-.036,.058,.044,.121)
   p.tube(paint,[s*.155,1.35,-.012],[s*.233,1.107,-.177],.066,.054)
   p.tube(0x9f755c,[s*.233,1.107,-.177],[s*.269,1.002,-.422],.047,.035)
  }
  p.mesh(g)
 }
 function suvVehicle(g,v){
  const p=new Part()
  const paint=[0xdbe2ea,0x33475b,0x7d8a96,0x9e3c3c,0x274c5b,0xbfc5cc][v]
  shadow(g,3.6,6.5)
  // Higher ground clearance + bold SUV beltline & boxy rear cabin
  p.shell(paint,[[-2.38,.78,.31,.88],[-2.26,.94,.26,.98],[-2.02,1.02,.25,1.08],[-1.42,1.04,.24,1.14],[-.85,1.03,.24,1.16],[.95,1.03,.25,1.18],[1.62,1.04,.26,1.19],[2.16,.98,.28,1.14],[2.34,.88,.33,1.04]])
  p.shell(glass,[[-1.24,.91,1.08,1.16],[-.52,.89,1.10,1.68,.92],[.58,.89,1.12,1.72,.92],[1.78,.89,1.12,1.68,.91],[2.18,.89,1.12,1.18]])
  p.shell(paint,[[-.50,.84,1.66,1.72],[.58,.83,1.69,1.76],[1.80,.83,1.66,1.73]])
  // Lower black cladding & skid plates
  p.box(tyre,0,.28,0,1.74,.16,4.54)
  p.box(trim,0,.46,-2.38,1.38,.28,.04)
  p.box(silver,0,.30,-2.36,1.04,.11,.05)
  p.box(trim,0,.42,2.34,1.64,.22,.07)
  p.box(silver,0,.30,2.36,1.06,.10,.05)
  // Grille & plates
  p.box(0x232b34,0,.76,-2.38,.96,.24,.03)
  p.box(0xe6ecf2,0,.48,-2.40,.42,.11,.015)
  p.box(0xffecd1,0,.72,2.37,.42,.11,.02)
  for(const s of sides){
   // Roof rails
   p.box(silver,s*.72,1.78,.56,.045,.065,2.32)
   // Pillars & side cladding
   p.tube(paint,[s*.88,1.10,-1.20],[s*.80,1.68,-.52],.058,.048)
   p.tube(paint,[s*.80,1.68,1.76],[s*.88,1.12,2.14],.085,.105)
   p.box(trim,s*.89,1.38,.12,.03,.54,.11)
   p.box(trim,s*.89,1.38,1.18,.03,.54,.12)
   p.box(trim,s*1.02,.30,0,.045,.15,2.46)
   // Mirrors, headlights & LED taillights
   p.tube(trim,[s*.92,1.12,-.74],[s*1.08,1.20,-.76],.024)
   p.oval(paint,s*1.10,1.21,-.76,.11,.07,.085)
   p.box(0xf4fbff,s*.68,.84,-2.36,.44,.11,.05,0,-s*.20)
   p.box(0xa01828,s*.70,.94,2.35,.44,.14,.05,0,s*.10)
   p.box(led,s*.70,.97,2.37,.40,.04,.02,0,s*.10)
  }
  p.mesh(g)
  for(let z of [-1.48,1.48])axle(g,z,.40,1.04,.24,6)
 }
 function trafficCone(g){
  const p=new Part()
  shadow(g,.85,.85)
  p.box(tyre,0,.035,0,.46,.07,.46)
  p.append(new T.CylinderGeometry(.045,.20,.72,14).translate(0,.42,0),0xf25c19)
  p.append(new T.CylinderGeometry(.088,.138,.15,14).translate(0,.52,0),0xf7f9fb)
  p.append(new T.CylinderGeometry(.145,.180,.12,14).translate(0,.28,0),0xf7f9fb)
  p.mesh(g)
 }
 function barrierModel(g,v){
  const p=new Part(),red=v%2===0?0xe84a22:0xe69f1e
  shadow(g,1.1,2.2)
  // Jersey / safety barrier with reflective red-white stripes
  p.box(0x3a424c,0,.09,0,.58,.18,1.86)
  p.box(red,0,.48,0,.44,.62,1.82)
  for(let k=-2;k<=2;k++){
   const c=k%2===0?0xf6f8fa:red
   p.box(c,0,.64,k*.34,.46,.22,.28)
  }
  p.box(0xd7dde4,0,.84,0,.28,.08,1.76)
  p.mesh(g)
 }
 function trafficModel(kind,variant=0){
  const g=new T.Group(),v=Math.abs(variant|0)%6
  g.userData.phase=v*1.073
  if(kind==='pedestrian')pedestrian(g,v)
  else if(kind==='suv')suvVehicle(g,v)
  else if(kind==='car')smallVehicle(g,v)
  else if(kind==='bus'||kind==='truck'||kind==='trailer'||kind==='construction_vehicle')commercial(g,v,kind==='bus')
  else if(kind==='traffic_cone'||kind==='cone')trafficCone(g)
  else if(kind==='barrier'||kind==='movable_object.barrier')barrierModel(g,v)
  else cycle(g,v,kind==='motorcycle')
  return g
 }
 function animateTraffic(obj,kind,distanceMetres=0,speedMetresPerSec=0){
  if(kind==='traffic_cone'||kind==='cone'||kind==='barrier'||kind==='movable_object.barrier')return
  if(kind!=='pedestrian'){
   for(let child of obj.children)if(child.userData.radius)child.rotation.x=-distanceMetres/child.userData.radius
   return
  }
  const trunk=obj.children[1],strength=Math.min(1,Math.max(0,(Math.abs(speedMetresPerSec)-.08)/.97))
  const phase=distanceMetres*2*pi/1.362+obj.userData.phase
  const stride=Math.cos(phase)*strength
  trunk.rotation.y=.093*stride
  trunk.position.y=-.043*stride*stride
  for(let j=0;j<2;j++){
   const s=j===0?-1:1,leg=trunk.children[j*2],arm=trunk.children[j*2+1]
   const bend=Math.max(0,-s*Math.sin(phase))*strength
   leg.rotation.x=.386*stride*s+.351*bend+.021
   leg.children[0].rotation.x=-.046-.77*bend
   arm.rotation.x=-.334*stride*s+.044
  }
 }
 return {trafficModel,animateTraffic}
})()
