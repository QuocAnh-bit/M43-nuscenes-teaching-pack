// Geometry follows the local coordinate frame shared by the map and ego poses.
function streets(g,d){
 const boston=d.name==='scene-0103',groups=new Map(),tmp=new T.Object3D()
 const finitePoint=p=>Array.isArray(p)&&Number.isFinite(p[0])&&Number.isFinite(p[1])
 const ring=p=>Array.isArray(p)&&p.length>=3&&p.every(finitePoint)
 const roads=d.localOnly?[]:(d.roads||[]).filter(p=>Array.isArray(p)&&ring(p[0]))
 const path=d.localOnly?[]:(d.path||[]).map(p=>[p[1],p[2]]).filter(finitePoint)
 if(!path.length)path.push([0,0])
 const bounds=new T.Box2()
 for(const [x,z] of path)bounds.expandByPoint(new T.Vector2(x,z))
 const centre=bounds.getCenter(new T.Vector2()).divideScalar(10).round().multiplyScalar(10)
 const size=bounds.getSize(new T.Vector2())
 const width=Math.ceil((size.x+280)/20)*20,depth=Math.ceil((size.y+280)/20)*20
 // When the map is missing, use a metric reference plane instead of fabricating a road.
 // drive.js overlays its measured trajectory only if ego poses are available.
 if(!roads.length){
   const floor=new T.Mesh(new T.PlaneGeometry(width,depth),new T.MeshLambertMaterial({color:0x465563}))
   floor.rotation.x=-pi/2;floor.position.set(centre.x,-.018,centre.y);floor.receiveShadow=true;g.add(floor)
   const minor=[],major=[]
   for(let x=-width/2;x<=width/2;x+=2)(x%10?minor:major).push(x,0,-depth/2,x,0,depth/2)
   for(let z=-depth/2;z<=depth/2;z+=2)(z%10?minor:major).push(-width/2,0,z,width/2,0,z)
   for(const [points,color] of [[minor,0x63778b],[major,0x8c9eae]]){
     const geo=new T.BufferGeometry()
     geo.setAttribute('position',new T.Float32BufferAttribute(points,3))
     const grid=new T.LineSegments(geo,new T.LineBasicMaterial({color}))
     grid.position.set(centre.x,-.011,centre.y);g.add(grid)
   }
   return
 }
 // The illustrated streets were authored for complete, zero-origin nuScenes recordings.
 const detailed=(boston||d.name==='scene-0061')&&d.frames?.length===(boston?40:39)
   &&path.length>=d.frames.length&&Math.hypot(...path[0])<.1
 let seed=324
 const rand=()=>((seed=(Math.imul(1664525,seed)+1013904223)>>>0)/4294967296)
 const tex=(w,h,draw)=>{
   const c=document.createElement('canvas');c.width=w;c.height=h;draw(c.getContext('2d'),w,h)
   const t=new T.CanvasTexture(c);t.colorSpace=T.SRGBColorSpace;t.wrapS=t.wrapT=T.RepeatWrapping;t.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());return t
 }
 const box=new T.BoxGeometry(),pole=new T.CylinderGeometry(1,1,1,10),cone=new T.CylinderGeometry(.155,.5,1,12),sphere=new T.SphereGeometry(1,9,6)
 const solid=new T.MeshLambertMaterial({side:T.DoubleSide}),lite=new T.MeshBasicMaterial({side:T.DoubleSide})
 function item(geo,color,x,y,z,w,h,l,angle=0,m=solid,rx=0,rz=0,cast=true){
   tmp.position.set(x,y,z);tmp.rotation.set(rx,angle,rz,'YXZ');tmp.scale.set(w,h,l);tmp.updateMatrix()
   const key=geo.uuid+m.uuid+cast
   if(!groups.has(key))groups.set(key,{geo,m,cast,rows:[]})
   groups.get(key).rows.push([tmp.matrix.clone(),new T.Color(color)])
 }
 function flush(){
   for(let {geo,m,cast,rows} of groups.values()){
     const ins=new T.InstancedMesh(geo,m,rows.length)
     rows.forEach(([mx,c],j)=>{ins.setMatrixAt(j,mx);ins.setColorAt(j,c)})
     ins.castShadow=cast;ins.receiveShadow=true;g.add(ins)
   }
 }
 const B=(...a)=>item(box,...a)
 const P=(c,x,z,h,r=.06,y=0)=>item(pole,c,x,y+h*.5,z,r,h,r)
 function span(c,x,z,X,Z,y,w,h,cast=true){
   const s=Math.hypot(X-x,Z-z)
   B(c,(x+X)*.5,y,(z+Z)*.5,w,h,s,Math.atan2(X-x,Z-z),solid,0,0,cast)
 }
 const white=0xe9e8e2,grey=0x969696,black=0x2d363b,steel=0x677780,yellow=0xf0b845
 function line(pts,c=white,w=.13,dash=0,space=0,off=0,y=.014,h=.012){
   for(let j=1;j<pts.length;j++){
    let [x,z]=pts[j-1],[X,Z]=pts[j],s=Math.hypot(X-x,Z-z),dx=(X-x)/s,dz=(Z-z)/s
    for(let i=0;i<s-.025;i+=dash?dash+space:s){
      const end=dash?Math.min(s,i+dash):s
      span(c,x+dx*i-dz*off,z+dz*i+dx*off,x+dx*end-dz*off,z+dz*end+dx*off,y,w,h,false)
    }
   }
 }
 function curb(pts,stripe=false){
   line(pts,0xb6b5ad,.29,0,0,0,.047,.155)
   if(stripe)line(pts,0x414347,.305,1,1,0,.054,.156)
   line(pts,0x45474a,.12,0,0,-.18,.011,.008)
 }
 function double(pts){for(let side of [-1,1])line(pts,yellow,.095,0,0,.112*side)}
 function crossing(x,z,a,count,w,len,gap){
   for(let j=0;j<count;j++){
    let r=(j-(count-1)/2)*(w+gap)
    B(white,x+Math.cos(a)*r,.016,z-Math.sin(a)*r,w,.015,len,a,solid,0,0,false)
   }
 }
 function surface(tiled){
   let t=tex(1024,1024,(ctx,W,H)=>{
    const px=ctx.createImageData(W,H),ar=px.data
    for(let k=0;k<W*H*4;k+=4){
      const r=rand(),u=(tiled?175:104)+(r-.5)*(tiled?28:47)+(rand()-.5)*19+(r>.995?22:0)
      ar[k]=u+(tiled?5:-2);ar[k+1]=u;ar[k+2]=u+(tiled?-5:3);ar[k+3]=255
    }
    ctx.putImageData(px,0,0)
    for(let j=0;j<1350;j++){
      ctx.beginPath();ctx.fillStyle=rand()<.5?'#3945560d':'#b7b6aa0f'
      ctx.ellipse(rand()*W,rand()*H,rand()*55,rand()*30,rand(),0,2*pi);ctx.fill()
    }
    if(tiled){
     for(let j=0;j<12;j++)for(let k=0;k<12;k++){
      let size=W/12;ctx.strokeStyle='#7c7b7a';ctx.lineWidth=1.4;ctx.strokeRect(j*size,k*size,size,size)
      ctx.fillStyle='rgba(67,58,52,'+rand()*.105+')';ctx.fillRect(j*size,k*size,size,size)
     }
    }else{
     for(let j=0;j<13;j++){
      let x=rand()*W,y=rand()*H,theta=rand()*pi*2;ctx.strokeStyle='#191a2030';ctx.lineWidth=rand()*1.3+.45
      ctx.beginPath();ctx.moveTo(x,y)
      for(let k=0;k<15;k++){theta+=rand()-.5;x+=Math.cos(theta)*rand()*18;y+=Math.sin(theta)*rand()*18;ctx.lineTo(x,y)}
      ctx.stroke()
     }
    }
   });t.repeat.set(1/9,1/9);return new T.MeshLambertMaterial({map:t,side:T.DoubleSide})
 }
 const bitumen=surface(false),tiles=surface(true)
 function plane(geom,m,y,x=0,z=0){
   let mesh=new T.Mesh(geom,m);mesh.rotation.x=pi/2;mesh.position.set(x,y,z);mesh.receiveShadow=true;g.add(mesh)
 }
 const w=detailed?600:width,h=detailed?600:depth
 const slab=new T.PlaneGeometry(w,h),uv=slab.attributes.uv
 for(let i=0;i<4;i++)uv.setXY(i,uv.getX(i)*w,uv.getY(i)*h)
 plane(slab,tiles,-.028,detailed?0:centre.x,detailed?0:centre.y)
 for(let [p,...holes] of roads){
   const shape=new T.Shape(p.map(([x,z])=>new T.Vector2(x,z)))
   for(const hole of holes)if(ring(hole))shape.holes.push(new T.Path(hole.map(([x,z])=>new T.Vector2(x,z))))
   plane(new T.ShapeGeometry(shape),bitumen,0)
 }
 if(!detailed){
   // Trace only observed drivable-area boundaries. Exclude distant crop edges
   // and edges crossing the recorded vehicle footprint due to map alignment.
   for(const polygon of roads)for(const pts of polygon){
     if(!ring(pts))continue
     for(let i=0;i<pts.length;i++){
       const [x,z]=pts[i],[X,Z]=pts[(i+1)%pts.length],dx=X-x,dz=Z-z
       const length2=dx*dx+dz*dz
       if(length2<.01)continue
       let nearest2=Infinity
       for(const [px,pz] of path){
         const t=Math.max(0,Math.min(1,((px-x)*dx+(pz-z)*dz)/length2))
         nearest2=Math.min(nearest2,(px-x-dx*t)**2+(pz-z-dz*t)**2)
         if(nearest2<1.3**2)break
       }
       if(nearest2<1.3**2||nearest2>62**2)continue
       span(0x51575b,x,z,X,Z,.006,.43,.009,false)
       span(0xc8c7bf,x,z,X,Z,.046,.23,.14,false)
     }
   }
   flush()
   return
 }
 // Keep the measured road independent of decorative facades and street props.
 const decor=new T.Group()
 decor.name='street-decor'
 g.add(decor)
 g=decor
 const grassTexture=tex(512,512,ctx=>{
   ctx.fillStyle='#707f43';ctx.fillRect(0,0,512,512)
   for(let i=0;i<56000;i++){
    ctx.fillStyle='hsla('+(62+rand()*30)+',34%,'+(19+rand()*43)+'%,.5)'
    ctx.fillRect(rand()*512,rand()*512,1.3+rand()*3,rand()*7)
   }
 })
 grassTexture.repeat.set(.16,.16)
 const grass=new T.MeshLambertMaterial({map:grassTexture,side:T.DoubleSide})
 function patch(pts,m,h){plane(new T.ShapeGeometry(new T.Shape(pts.map(([x,z])=>new T.Vector2(x,z)))),m,h)}
 // Directional contact shading, cobbled shoulders and repairs.
 const drain=tex(256,256,ctx=>{
   ctx.fillStyle='#4f5050';ctx.fillRect(0,0,256,256)
   ctx.strokeStyle='#30343a';ctx.lineWidth=6
   for(const r of [100,118]){ctx.beginPath();ctx.arc(128,128,r,0,pi*2);ctx.stroke()}
   for(let i=0;i<130;i++){ctx.fillStyle='#636464';let x=rand()*170-85,y=rand()*170-85;if(x*x+y*y<8500)ctx.fillRect(x+128,y+128,9,4)}
 })
 const sewer=new T.MeshLambertMaterial({map:drain})
 const holes=boston?[[3,-24],[4,-37],[11,-70],[13,-106]]:[[1,-20],[-3.8,-49],[-18,-68.4],[-34,-71.2]]
 for(let [x,z] of holes){
  const o=new T.Mesh(new T.CircleGeometry(.37,32),sewer);o.rotation.x=-pi/2;o.position.set(x,.014,z);o.receiveShadow=true;g.add(o)
 }
 // Facades. Window glass includes pale sky, opposite buildings and occasional drawn blinds.
 const facades=[]
 function facade(k){
   if(facades[k])return facades[k]
   let brick=k===2,concrete=k===1
   const t=tex(1024,1024,(ctx,W,H)=>{
    ctx.fillStyle=['#587584','#c3c4bf','#8c5342','#c1b59f'][k];ctx.fillRect(0,0,W,H)
    if(brick)for(let j=0;j<128;j++)for(let i=-1;i<43;i++){
     ctx.fillStyle='hsl('+(10+rand()*10)+' 34% '+(31+rand()*15)+'%)'
     ctx.fillRect(24*i+12*(j%2),8*j,23,7)
    }
    for(let r=0;r<4;r++)for(let c=0;c<8;c++){
     let x=c*128,y=r*256,dx=brick?22:concrete?4:k===0?2:16,dy=brick?34:concrete?82:k===0?6:46
     ctx.fillStyle='#44474a';ctx.fillRect(x+dx-3,y+dy-4,134-2*dx,264-2*dy)
     const grad=ctx.createLinearGradient(0,y+dy,0,y+256-dy)
     grad.addColorStop(0,brick?'#51616a':'#849ea8');grad.addColorStop(.58,'#425561');grad.addColorStop(1,brick?'#222c36':'#263e48')
     ctx.fillStyle=grad;ctx.fillRect(x+dx,y+dy,128-2*dx,256-2*dy)
     ctx.fillStyle='rgba(12,20,37,'+rand()*.35+')';ctx.fillRect(x+dx,y+dy,128-2*dx,256-2*dy)
     if(rand()<.35){ctx.fillStyle=brick?'#c7b99888':'#a3b7bd77';ctx.fillRect(x+dx,y+dy,128-2*dx,Math.floor((256-2*dy)*rand()))}
     if(brick||k===3){
      ctx.fillStyle='#131d28';ctx.fillRect(x+62,y+dy,4,256-2*dy);ctx.fillRect(x+dx,y+128,128-2*dx,5)
      ctx.fillStyle='#b09981';ctx.fillRect(x+dx-6,y+256-dy,140-2*dx,9)
     }
     ctx.fillStyle='#101a2430';ctx.fillRect(x,y+246,128,10)
     ctx.fillStyle='#ffffff55';ctx.fillRect(x,y,128,2)
    }
   })
   return facades[k]=new T.MeshLambertMaterial({map:t})
 }
 function building(x,z,W,H,D,a,k){
   const geo=new T.BoxGeometry(W,H,D),uv=geo.attributes.uv
   for(let i=0;i<uv.count;i++)uv.setXY(i,uv.getX(i)*Math.max(1,Math.round((i<8?D:W)/15)),uv.getY(i)*Math.max(1,Math.round(H/14)))
   const o=new T.Mesh(geo,facade(k));o.rotation.y=a;o.position.set(x,H/2,z);o.castShadow=o.receiveShadow=true;g.add(o)
   const trim=k===2?0xb29881:0xb5bab9
   B(trim,x,H+.12,z,W+.55,.37,D+.55,a)
   B(0x777575,x,.33,z,W+.24,.65,D+.24,a)
   B(0xa5a6a0,x,H+1.01,z,W*.57,1.9,D*.43,a)
   for(let h=3.6;h<H;h+=k===0?7:10.5)B(trim,x,h,z,W+.27,.17,D+.27,a)
   for(let s of [-1,1]){
     for(let j=-W/2+.3;j<W/2;j+=k===0?6:8){
       let X=x+Math.cos(a)*j+Math.sin(a)*D/2*s,Z=z-Math.sin(a)*j+Math.cos(a)*D/2*s
       B(trim,X,2,Z,.39,4,.64,a)
       if(k===0)B(0xe3e3dc,X,5,Z,.43,11.5,.56,a,solid,0,j%12>0?.46:-.46)
     }
   }
 }
 // Canopy textures are painted on crossed planes. Each branch has highlights on its sunlit side.
 const foliage=[]
 function leaves(variant){
   if(foliage[variant])return foliage[variant]
   let t=tex(512,512,(ctx,w,h)=>{
    for(let j=0;j<260;j++){
      const a=rand()*pi*2,r=Math.sqrt(rand()),x=254+Math.sin(a)*r*188,y=247+Math.cos(a)*r*175
      let shade=(1-y/h)*18+rand()*12+variant*3
      for(let i=0;i<82;i++){
       const k=rand()*2*pi,u=rand()**.6
       const dx=x+Math.cos(k)*u*50,dy=y+Math.sin(k)*u*56
       ctx.fillStyle='hsl('+(86+variant*9+rand()*17)+' '+(23+rand()*18)+'% '+(9+shade+(y-dy)*.16+rand()*10)+'%)'
       ctx.beginPath();ctx.ellipse(dx,dy,3+rand()*8,2+rand()*4,rand()*pi,0,pi*2);ctx.fill()
      }
    }
   })
   return foliage[variant]=new T.MeshBasicMaterial({map:t,side:T.DoubleSide,alphaTest:.44})
 }
 const panel=new T.PlaneGeometry()
 function branch(x,y,z,X,Y,Z,r){
   let p=V(X-x,Y-y,Z-z),q=new T.Quaternion().setFromUnitVectors(V(0,1,0),p.clone().normalize())
   let e=new T.Euler().setFromQuaternion(q,'YXZ')
   item(pole,0x554b40,(x+X)/2,(y+Y)/2,(z+Z)/2,r,p.length(),r,e.y,solid,e.x,e.z)
 }
 function tree(x,z,s=1){
   s*=.91+rand()*.22
   P(0x514639,x,z,4.75*s,.175*s)
   for(let j=0;j<5;j++){
    let a=j*2.4,xx=x+Math.cos(a)*1.52*s,zz=z+Math.sin(a)*1.52*s,y=(4.8+rand()*1.7)*s
    branch(x,2.25*s,z,xx,y,zz,.089*s)
    for(let i=0;i<3;i++)item(panel,0xffffff,xx,y,zz,5.85*s,4.62*s,1,a+i*1.047,leaves(j%3),i===1?.65:-.25)
   }
   item(panel,0xffffff,x,6.6*s,z,6*s,4.7*s,1,rand()*pi,leaves(1),.2)
 }
 function lamp(x,z,s){
   P(black,x,z,.52,.134);P(steel,x,z,6.85,.066)
   B(steel,x+s*1.02,6.82,z,2.1,.095,.1);B(0x343b3e,x+s*2.02,6.8,z,.91,.145,.38)
   B(0xffffed,x+s*2.02,6.72,z,.85,.035,.34)
 }
 function signal(x,z,over=0){
   P(black,x,z,over?5.9:3.65,.079)
   if(over)B(black,x+over/2,5.7,z,Math.abs(over),.115,.115)
   const h=over?5.45:3.06
   x+=over
   B(0x151d20,x,h,z,.506,1.38,.286)
   for(const y of [0,1,2])item(sphere,y===2?0x50ffaf:0x38282a,x,h+.43-y*.43,z+.158,.164,.164,.045,0,lite)
 }
 function barriers(x,z,X,Z){
   let n=Math.ceil(Math.hypot(X-x,Z-z)/1.55),a=Math.atan2(X-x,Z-z)
   for(let j=0;j<n;j++){
    const u=(j+.5)/n,b=mix(x,X,u),v=mix(z,Z,u),c=j%2?0xece9df:0xef5623
    B(c,b,.17,v,.71,.34,1.49,a);B(c,b,.51,v,.4,.53,1.49,a)
    B(0xd9cbb6,b,.794,v,.23,.035,.56,a)
   }
 }
 if(!boston){
   // The map has a cutout at the shoulder. Fill up to the observed kerb only.
   patch([[-6,11],[-6.42,-14],[-4.9,-43],[-5.4,-48.7],[-8.4,-55.8],[-10.4,-59.2],[-13.7,-62.8],[-22,-65.1],[-36,-66.3],[-36,-68.36],[-17,-68.5],[-1,-57],[.45,11]],bitumen,.004)
   line([[.7,12],[1.22,0],[2.06,-22],[1.31,-40],[.55,-45]],white,.143,2.35,3.45)
   line([[3.2,13],[3.2,0],[5.1,-44]],white,.143,2.35,3.45)
   line([[-2.72,5],[-2.64,-26],[-2.2,-37]],white,.119,1.4,3.15)
   line([[5,-47],[5.5,-59]],white,.13,2.2,3.8)
   line([[-12,-69.45],[-64,-71.5]],white,.134,2.6,3.8)
   line([[-8,-79],[-74,-81]],white,.13,2.3,4)
   line([[-8,-76],[-74,-78]],white,.13,2.3,4)
   double([[-5.39,10],[-5.94,-13],[-4.31,-42],[-4.6,-48],[-6.2,-53.5],[-7.5,-55]])
   double([[-10.01,-59.55],[-13.71,-63.06],[-16.2,-64.35],[-20.6,-65.45],[-24,-66.15],[-36,-66.8]])
   double([[-41.3,-66.88],[-79,-68.3]])
   crossing(-6.15,-59.4,.52,5,.56,2.65,.421)
   line([[-7.63,-56.78],[-3.05,-59.34]],white,.28)
   line([[-1.38,-38.3],[-1.21,-41.5],[-2.6,-42.62]],white,.265)
   line([[-2.48,-41.6],[-2.93,-42.91],[-1.48,-42.94]],white,.26)
   line([[3,-59.19],[9.62,-59.6]],white,.32)
   let outer=[[-5.83,14],[-6.32,-13.3],[-4.64,-42],[-4.94,-48.4],[-6.55,-53.5],[-7.94,-55.63],[-10.32,-59.32],[-13.83,-62.74],[-16.23,-64.05],[-20.4,-65.18],[-24.2,-65.83],[-36,-66.44]]
   curb(outer,true);curb([[-41,-66.5],[-76,-67.9]],true)
   const median=[[1.71,-44.7],[2.52,-60],[-2.7,-60.4],[-1,-56.3],[.64,-52],[1.5,-47],[1.71,-44.7]]
   patch([[.9,-43.71],[3.11,-44.62],[3.7,-60.51],[-3.2,-60.8],[-1.5,-56.3],[.39,-52],[1,-47]],bitumen,.005)
   patch(median,grass,.09);curb(median,true)
   const tip=[[-3.88,-62.22],[-3.47,-64.85],[-7.35,-65.34],[-3.88,-62.22]]
   patch(tip,tiles,.11);curb(tip,true)
   signal(1.95,-59);signal(10.3,-59.3)
   P(steel,-6.26,-64.87,2.68,.053)
   function tri(w,c,z){const o=new T.Mesh(new T.CircleGeometry(w,3,-pi/2),new T.MeshBasicMaterial({color:c,side:T.DoubleSide}));o.position.set(-6.26,2.44,z);g.add(o)}
   tri(.634,0xd53018,-64.77);tri(.467,0xffffff,-64.756)
   barriers(6.49,7,8.3,-39);barriers(-6,-72.9,-21,-73.4)
   for(let j=0;j<11;j++){
    const x=-22-j*3.45,z=-70.92-j*.142
    B(black,x,.047,z,.5,.083,.5)
    item(cone,0xe95b17,x,.44,z,.402,.766,.402);item(cone,white,x,.526,z,.241,.144,.241)
   }
   // Construction equipment visible beyond the crossing.
   B(0x27313a,-11,.52,-75,5.02,1.03,2.94)
   B(0xeb891b,-11,1.51,-75,4.69,1.12,2.79)
   B(0x354650,-9.82,2.73,-74.51,1.79,1.71,1.39)
   B(0xe59832,-9.82,3.62,-74.5,2,.16,1.58)
   B(0xd67b21,-9.09,4.16,-75.4,.51,5.51,.42,0,solid,0,-.55)
   B(0xd67b21,-6.58,4.95,-75.4,.43,4.25,.41,0,solid,0,.58)
   B(0x393f47,-5.32,2.94,-75.4,.81,1.12,.92)
   building(-25,-17,61,33,23,pi/2,0);building(-33,-52.1,12,16,26,pi/2,3)
   building(36,-17,75,21,25,pi/2,1)
   building(-38,-105,93,29,25,-.036,1);building(44,-109,45,43,25,-.034,0)
   building(-65,-48,39,31,22,-.028,0);building(-110,-52,43,26,27,pi/2,3)
   building(-110,-104,38,36,25,pi/2,0)
   for(let j=0;j<8;j++){
    tree(-8.6+rand(),8-j*8,1.3);tree(17.7+rand(),11-j*9,1.41)
    tree(12-j*10,-88,1.41)
    if(j>1&&j!==4)tree(-12-j*8,-61.92-j*.35,1.22)
    if(j>2){tree(-10-j*8.8,-87,.92);tree(-2-j*9.4,-73.97,1.07)}
   }
   for(let j=0;j<4;j++){lamp(-6.92,-j*15.8,1);lamp(10,-j*15.8,-1);lamp(-21-j*14,-63.68,-1)}
   for(let i=0;i<34;i++){
    let x=-10.7-i*.52,z=-53-i*.26
    item(sphere,rand()<.5?0x637942:0x586d41,x,.52,z,.77,.61+rand()*.4,.71)
    if(i%4===0){P(steel,x,z+.5,1.1,.037);B(0x939e9f,x-.98,1.06,z,2.35,.068,.053,-.46)}
   }
   for(let j=0;j<6;j++){
    let x=-12-j*7,z=-49-j*1.5
    if(j!==1)tree(x,z,.86)
   }
   patch([[-7.55,-52],[-5.19,-46.7],[-6.26,-21],[-7.03,10],[-11.21,10],[-10.91,-49.23]],grass,.012)
   patch([[-18,-60.26],[-34,-64],[-35.21,-62.1],[-19,-58.92]],grass,.009)
 }else{
   patch([[-25,-40],[31,-33],[29,-27],[-29,-34]],bitumen,.004)
   for(let seg of [[[-1.95,16],[-1.95,0],[-1.6,-15],[0,-26]],[[3,-42],[7.5,-63]],[[10.3,-75],[23.8,-137]]])double(seg)
   line([[8.3,-42],[11.65,-60]],white,.132)
   line([[12,-75],[23,-129]],white,.146,2.6,3.9,2.73)
   crossing(2.19,-30.4,-.197,11,.67,3.81,.59)
   line([[-4.88,-29.15],[9,-26.33]],white,.3)
   line([[1.91,-63.67],[14.5,-61.14]],white,.238)
   curb([[-7.18,12],[-7.21,-15],[-6.38,-25],[-5.62,-28]])
   curb([[4.63,12],[4.65,-13],[5.86,-18],[7.8,-24]])
   for(let s of [-1,1]){
    curb([[3+7*s,-41],[7.3+7*s,-62]])
    curb([[10.1+8.4*s,-75],[25.7+8.4*s,-146]])
    building(-1.3+s*19,-8,36,18,14,pi/2-.078,s===1?2:3)
    building(5.7+s*19,-52+s*3.92,22,23,16,pi/2-.204,s===1?2:3)
    for(let j=0;j<4;j++)building(14+j*5.56+s*20.7,-91-j*26+s*4.26,25,17+(j%3)*4,16,pi/2-.208,j%2?3:2)
    for(let j=0;j<11;j++){
      if(j===3||j===6)continue
      let z=-j*12.3,x=Math.max(-1.9,-z*.21-5.5)
      lamp(x+s*8,z,-s)
      if(j%2===0)tree(x+s*9.6,z+2.9,.84)
    }
   }
   signal(-5,-29,3.96);signal(11.51,-40,-3.16);signal(16.5,-71,-2.64)
   building(37,-174,65,26,12,-.2,1)
 }
 for(let j=0;j<12;j++)building(-130+j*22,-192,20,26+rand()*46,24,0,j%4)
 flush()
}
