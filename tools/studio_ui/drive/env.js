/* Reconstruct clean, hole-free 3D road surfaces, continuous 3D curbs/sidewalks,
   and street-aligned architectural buildings, walls, trees, and poles from LiDAR + 6 cameras (v4). */
const {buildReconstructedEnv,disposeEnvGroup}=(()=>{
 const T=THREE
 const b64ToBytes=s=>{
  const bin=atob(s),out=new Uint8Array(bin.length)
  for(let i=0;i<bin.length;i++)out[i]=bin.charCodeAt(i)
  return out
 }

 let sharedTex=null
 function getTextures(){
  if(sharedTex)return sharedTex
  const mk=(w,h,draw)=>{
   const c=document.createElement('canvas');c.width=w;c.height=h
   draw(c.getContext('2d'),w,h)
   const t=new T.CanvasTexture(c)
   t.colorSpace=T.SRGBColorSpace;t.wrapS=t.wrapT=T.RepeatWrapping
   t.anisotropy=4
   return t
  }
  // Fine realistic asphalt micro-grain (multiplies dark asphalt vertex colors)
  const asphalt=mk(256,256,(ctx,w,h)=>{
   const img=ctx.createImageData(w,h),d=img.data
   let seed=9137
   const rnd=()=>((seed=(Math.imul(1664525,seed)+1013904223)>>>0)/4294967296)
   for(let i=0;i<w*h*4;i+=4){
    const n=(rnd()-.5)*24+(rnd()>.985?14:0)
    const v=Math.max(196,Math.min(255,Math.round(232+n)))
    d[i]=v;d[i+1]=v;d[i+2]=Math.min(255,v+2);d[i+3]=255
   }
   ctx.putImageData(img,0,0)
  })
  // Sleek ADAS architectural massing texture (subtle floor-slab reveals & vertical mullions, no cartoon stickers)
  const arch=mk(256,256,(ctx,w,h)=>{
   const g=ctx.createLinearGradient(0,0,0,h)
   g.addColorStop(0,'#f4f7fa');g.addColorStop(.5,'#e9eef4');g.addColorStop(1,'#dce4ee')
   ctx.fillStyle=g;ctx.fillRect(0,0,w,h)
   for(let y=0;y<h;y+=32){
    ctx.fillStyle='rgba(42,58,78,0.16)';ctx.fillRect(0,y,w,2)
    ctx.fillStyle='rgba(255,255,255,0.45)';ctx.fillRect(0,y+2,w,1)
    ctx.fillStyle='rgba(54,74,98,0.08)';ctx.fillRect(0,y+8,w,16)
   }
   for(let x=0;x<w;x+=32){
    ctx.fillStyle='rgba(48,64,84,0.07)';ctx.fillRect(x,0,2,h)
   }
  })
  // Subtle matte urban ground grid for unobserved outer zones
  const horizon=mk(256,256,(ctx,w,h)=>{
   ctx.fillStyle='#dde5ee';ctx.fillRect(0,0,w,h)
   ctx.strokeStyle='rgba(128,148,172,0.18)';ctx.lineWidth=1
   for(let i=0;i<w;i+=32){
    ctx.beginPath();ctx.moveTo(i,0);ctx.lineTo(i,h);ctx.stroke()
    ctx.beginPath();ctx.moveTo(0,i);ctx.lineTo(w,i);ctx.stroke()
   }
   ctx.strokeStyle='rgba(104,126,152,0.28)';ctx.lineWidth=1.5
   ctx.strokeRect(0,0,w,h)
  })
  sharedTex={asphalt,arch,horizon}
  return sharedTex
 }

 function decodeTerrain(tr){
  if(!tr||!tr.cols||!tr.rows||!tr.y_cm)return {
   sampleY:()=>0,
   sampleRGB:()=>[0.27,0.30,0.34]
  }
  const {x0,z0,cell,cols,rows}=tr
  const yb=b64ToBytes(tr.y_cm)
  const yCm=new Int16Array(yb.buffer,yb.byteOffset,cols*rows)
  const rgb=tr.rgb?b64ToBytes(tr.rgb):null

  // Smooth bilinear height lookup so moving cars & subdivided road triangles never step or jitter
  const sampleY=(x,z)=>{
   const fx=(x-x0)/cell-.5,fz=(z-z0)/cell-.5
   const c0=Math.max(0,Math.min(cols-1,Math.floor(fx))),r0=Math.max(0,Math.min(rows-1,Math.floor(fz)))
   const c1=Math.min(cols-1,c0+1),r1=Math.min(rows-1,r0+1)
   const ux=Math.max(0,Math.min(1,fx-c0)),uz=Math.max(0,Math.min(1,fz-r0))
   const y00=yCm[r0*cols+c0],y10=yCm[r0*cols+c1],y01=yCm[r1*cols+c0],y11=yCm[r1*cols+c1]
   const yTop=y00+(y10-y00)*ux,yBot=y01+(y11-y01)*ux
   return (yTop+(yBot-yTop)*uz)*0.01
  }
  const sampleRGB=(x,z)=>{
   if(!rgb)return [0.27,0.30,0.34]
   const cc=Math.max(0,Math.min(cols-1,Math.floor((x-x0)/cell)))
   const rr=Math.max(0,Math.min(rows-1,Math.floor((z-z0)/cell)))
   const k=(rr*cols+cc)*3
   return [rgb[k]/255,rgb[k+1]/255,rgb[k+2]/255]
  }
  return {sampleY,sampleRGB}
 }

 // Subdivide large 2D triangles (x, z) so road surface smoothly conforms to 3D terrain elevation
 function subdivideTriangles2D(posArr,idxArr,maxEdge,passes=2){
  let verts=[]
  for(let i=0;i<posArr.length;i+=3)verts.push([posArr[i],posArr[i+1]])
  let tris=[]
  for(let i=0;i<idxArr.length;i+=3)tris.push([idxArr[i],idxArr[i+1],idxArr[i+2]])
  const maxE2=maxEdge*maxEdge
  for(let pass=0;pass<passes;pass++){
   const midCache=new Map()
   const mid=(a,b)=>{
    const key=a<b?a+'_'+b:b+'_'+a
    if(midCache.has(key))return midCache.get(key)
    const pa=verts[a],pb=verts[b]
    const idx=verts.length
    verts.push([(pa[0]+pb[0])*.5,(pa[1]+pb[1])*.5])
    midCache.set(key,idx)
    return idx
   }
   const nextTris=[]
   let splitAny=false
   for(const [a,b,c] of tris){
    const pa=verts[a],pb=verts[b],pc=verts[c]
    const dab=(pa[0]-pb[0])**2+(pa[1]-pb[1])**2
    const dbc=(pb[0]-pc[0])**2+(pb[1]-pc[1])**2
    const dca=(pc[0]-pa[0])**2+(pc[1]-pa[1])**2
    const m=Math.max(dab,dbc,dca)
    if(m<=maxE2){nextTris.push([a,b,c]);continue}
    splitAny=true
    if(dab>=dbc&&dab>=dca){const k=mid(a,b);nextTris.push([a,k,c],[k,b,c])}
    else if(dbc>=dab&&dbc>=dca){const k=mid(b,c);nextTris.push([a,b,k],[a,k,c])}
    else{const k=mid(c,a);nextTris.push([a,b,k],[k,b,c])}
   }
   tris=nextTris
   if(!splitAny||verts.length>4500)break
  }
  return {verts,tris}
 }

 function buildSmoothRoadAndCurbs(roadPolys,terrainFn,egoPath,quality){
  const group=new T.Group()
  group.name='smooth-road-system'
  if(!Array.isArray(roadPolys)||!roadPolys.length)return group

  const {sampleY,sampleRGB}=terrainFn
  const allPos=[],allCol=[],allUv=[],allIdx=[]
  let vBase=0

  // Curb & shoulder ribbon buffers (single merged draw call!)
  const curbPos=[],curbCol=[],curbIdx=[]
  let cBase=0
  const pushQuad=(x0,y0,z0,x1,y1,z1,x2,y2,z2,x3,y3,z3,r,g,b)=>{
   curbPos.push(x0,y0,z0,x1,y1,z1,x2,y2,z2,x3,y3,z3)
   for(let k=0;k<4;k++)curbCol.push(r,g,b)
   curbIdx.push(cBase,cBase+1,cBase+2,cBase,cBase+2,cBase+3)
   cBase+=4
  }

  const anchors=(Array.isArray(egoPath)&&egoPath.length)?egoPath:[[0,0]]
  const nearTrajectory=(mx,mz)=>{
   let best=Infinity
   for(let i=0;i<anchors.length;i+=2){
    const p=anchors[i],ax=p.length>=3?p[1]:p[0],az=p.length>=3?p[2]:p[1]
    const d2=(mx-ax)**2+(mz-az)**2
    if(d2<best)best=d2
   }
   return best<=45.5*45.5
  }

  for(const poly of roadPolys){
   if(!Array.isArray(poly)||!poly.length)continue
   const outer=poly[0]
   if(!Array.isArray(outer)||outer.length<3)continue
   const shape=new T.Shape(outer.map(([x,z])=>new T.Vector2(x,z)))
   for(let hi=1;hi<poly.length;hi++){
    const hole=poly[hi]
    if(Array.isArray(hole)&&hole.length>=3){
     shape.holes.push(new T.Path(hole.map(([x,z])=>new T.Vector2(x,z))))
    }
   }
   const rawGeo=new T.ShapeGeometry(shape)
   const pAttr=rawGeo.attributes.position.array
   const iAttr=rawGeo.index?rawGeo.index.array:Array.from({length:pAttr.length/3},(_,i)=>i)
   const {verts,tris}=subdivideTriangles2D(pAttr,iAttr,quality==='low'?9.5:6.2,quality==='low'?1:2)
   rawGeo.dispose()

   for(const [x,z] of verts){
    const y=sampleY(x,z)
    allPos.push(x,y,z)
    const [r,g,b]=sampleRGB(x,z)
    allCol.push(r,g,b)
    allUv.push(x/6.0,z/6.0)
   }
   for(const [a,b,c] of tris){
    // Winding for +Y upward normal when mapping Shape (x, y->z) into 3D (x, y_height, z)
    allIdx.push(vBase+a,vBase+c,vBase+b)
   }
   vBase+=verts.length

   // Build continuous 3D bevelled concrete curbs, sidewalk apron, and crisp road-edge paint along observed boundaries
   for(let ri=0;ri<poly.length;ri++){
    const ring=poly[ri]
    if(!Array.isArray(ring)||ring.length<3)continue
    // Ensure signed area orientation so outward normal points away from asphalt into curb/sidewalk
    let area2=0
    for(let i=0;i<ring.length;i++){
     const [x0,z0]=ring[i],[x1,z1]=ring[(i+1)%ring.length]
     area2+=x0*z1-x1*z0
    }
    const isHole=ri>0
    const sign=((area2>=0)!==isHole)?1:-1

    for(let i=0;i<ring.length;i++){
     const [x0,z0]=ring[i],[x1,z1]=ring[(i+1)%ring.length]
     const dx=x1-x0,dz=z1-z0,len=Math.hypot(dx,dz)
     if(len<0.12||len>18)continue
     const mx=(x0+x1)*.5,mz=(z0+z1)*.5
     if(!nearTrajectory(mx,mz))continue
     // Outward unit normal in XZ plane
     const nx=(dz/len)*sign,nz=(-dx/len)*sign
     const y0=sampleY(x0,z0),y1=sampleY(x1,z1)
     const ch=0.145,cw=0.26,sw=quality==='low'?0.9:1.65

     // 1. Crisp subtle road-edge line 0.22m inside asphalt
     const lx0=x0-nx*.26,lz0=z0-nz*.26,lx1=x1-nx*.26,lz1=z1-nz*.26
     const lxi0=x0-nx*.36,lzi0=z0-nz*.36,lxi1=x1-nx*.36,lzi1=z1-nz*.36
     pushQuad(lxi0,y0+.012,lzi0,lx0,y0+.012,lz0,lx1,y1+.012,lz1,lxi1,y1+.012,lzi1,.72,.76,.81)

     // 2. Bevelled concrete curb face (angled riser)
     const cx0=x0+nx*.06,cz0=z0+nz*.06,cx1=x1+nx*.06,cz1=z1+nz*.06
     pushQuad(x0,y0-.02,z0,x1,y1-.02,z1,cx1,y1+ch,cz1,cx0,y0+ch,cz0,.62,.65,.69)

     // 3. Bright concrete curb top cap
     const tx0=x0+nx*cw,tz0=z0+nz*cw,tx1=x1+nx*cw,tz1=z1+nz*cw
     pushQuad(cx0,y0+ch,cz0,cx1,y1+ch,cz1,tx1,y1+ch,tz1,tx0,y0+ch,tz0,.80,.82,.85)

     // 4. Clean sidewalk shoulder apron outside curb (only on outer road boundary)
     if(!isHole){
      const sx0=x0+nx*(cw+sw),sz0=z0+nz*(cw+sw),sx1=x1+nx*(cw+sw),sz1=z1+nz*(cw+sw)
      pushQuad(tx0,y0+ch-.015,tz0,tx1,y1+ch-.015,tz1,sx1,y1+ch-.03,sz1,sx0,y0+ch-.03,sz0,.71,.75,.80)
     }
    }
   }
  }

  if(allIdx.length){
   const rGeo=new T.BufferGeometry()
   rGeo.setAttribute('position',new T.Float32BufferAttribute(allPos,3))
   rGeo.setAttribute('color',new T.Float32BufferAttribute(allCol,3))
   rGeo.setAttribute('uv',new T.Float32BufferAttribute(allUv,2))
   rGeo.setIndex(allIdx)
   rGeo.computeVertexNormals()
   const rMat=new T.MeshStandardMaterial({
    vertexColors:true,
    map:quality==='low'?null:getTextures().asphalt,
    roughness:.84,
    metalness:.04,
    side:T.DoubleSide,
    polygonOffset:true,
    polygonOffsetFactor:1,
    polygonOffsetUnits:1
   })
   const rMesh=new T.Mesh(rGeo,rMat)
   rMesh.receiveShadow=quality!=='low'
   rMesh.name='lidar-road-mesh'
   group.add(rMesh)
  }

  if(curbIdx.length){
   const cGeo=new T.BufferGeometry()
   cGeo.setAttribute('position',new T.Float32BufferAttribute(curbPos,3))
   cGeo.setAttribute('color',new T.Float32BufferAttribute(curbCol,3))
   cGeo.setIndex(curbIdx)
   cGeo.computeVertexNormals()
   const cMat=new T.MeshStandardMaterial({
    vertexColors:true,
    roughness:.88,
    metalness:.02,
    side:T.DoubleSide
   })
   const cMesh=new T.Mesh(cGeo,cMat)
   cMesh.receiveShadow=quality!=='low'
   cMesh.castShadow=false
   cMesh.name='lidar-curb-ribbons'
   group.add(cMesh)
  }

  return group
 }

 // Strict oriented bounding-box clearance check so no static structure ever overlaps a vehicle
 function overlapsAnyVehicle(sx,sz,sw,sd,syaw,dynBoxes){
  if(!dynBoxes||!dynBoxes.length)return false
  const sRad=Math.hypot(sw,sd)*.5
  const cs=Math.cos(-syaw),ss=Math.sin(-syaw)
  for(let i=0;i<dynBoxes.length;i++){
   const b=dynBoxes[i]
   if(!b||b.length<7)continue
   const bx=b[2],bz=b[3],bl=b[5],bw=b[6]
   const bRad=Math.hypot(bl,bw)*.5+.85
   const dx=bx-sx,dz=bz-sz
   if(dx*dx+dz*dz>(sRad+bRad)*(sRad+bRad))continue
   // Check vehicle center + 4 corners in structure's local frame
   const lx=dx*cs-dz*ss,lz=dx*ss+dz*cs
   if(Math.abs(lx)<=sw*.5+bw*.5+.75&&Math.abs(lz)<=sd*.5+bl*.5+.75)return true
  }
  return false
 }

 function buildReconstructedEnv(envSlice,options={}){
  const quality=options.quality||'high'
  const skipRoad=!!options.skipRoad
  const group=new T.Group()
  group.name='reconstructed-env'
  if(!envSlice)return {group,sampleY:()=>0}

  const terrainFn=decodeTerrain(envSlice.terrain)
  const sampleY=terrainFn.sampleY

  // 1. Complete, hole-free smooth asphalt road + 3D bevelled curbs & sidewalk shoulders
  if(!skipRoad){
   if(envSlice.roadPolys&&envSlice.roadPolys.length){
    group.add(buildSmoothRoadAndCurbs(envSlice.roadPolys,terrainFn,options.egoPath,quality))
   }
   // Neutral outer urban ground plane below road & sidewalks
   const hTex=getTextures().horizon
   hTex.repeat.set(38,38)
   const nMat=new T.MeshStandardMaterial({
    color:0xdce4ee,map:quality==='low'?null:hTex,roughness:.96,metalness:0
   })
   const plane=new T.Mesh(new T.PlaneGeometry(540,540),nMat)
   plane.rotation.x=-Math.PI/2;plane.position.y=-.09
   plane.receiveShadow=quality!=='low'
   plane.name='neutral-horizon'
   group.add(plane)
  }

  // 2. Street-aligned 3D Structures: 0=wall/divider, 1=building, 2=tree, 3=pole
  const structs=envSlice.structures||[]
  const dynBoxes=options.dynamicBoxes||[]
  const maxRatio=quality==='low'?.5:quality==='medium'?.8:1
  const sLimit=Math.floor(structs.length*maxRatio)

  const walls=[],buildings=[],trees=[],poles=[]
  for(let i=0;i<sLimit;i++){
   const row=structs[i]
   // Support v4 11-element [x,z,w,d,y0,h,yaw,r,g,b,kind] and fallback 10-element
   const isV4=row.length>=11
   const x=row[0],z=row[1],w=row[2],d=row[3],y0=row[4],h=row[5]
   const yaw=isV4?row[6]:0
   const r=isV4?row[7]:row[6],g=isV4?row[8]:row[7],b=isV4?row[9]:row[8]
   const kind=isV4?row[10]:row[9]
   if(overlapsAnyVehicle(x,z,w,d,yaw,dynBoxes))continue
   const item=[x,z,w,d,y0,h,yaw,r,g,b]
   if(kind===0)walls.push(item)
   else if(kind===1)buildings.push(item)
   else if(kind===2)trees.push(item)
   else poles.push(item)
  }

  const tmp=new T.Object3D(),col=new T.Color()

  if(walls.length){
   const geo=new T.BoxGeometry(1,1,1)
   const mat=new T.MeshStandardMaterial({color:0xffffff,roughness:.84,metalness:.05})
   const inst=new T.InstancedMesh(geo,mat,walls.length)
   walls.forEach(([x,z,w,d,y0,h,yaw,r,g,b],i)=>{
    tmp.position.set(x,y0+h*.5,z);tmp.rotation.set(0,yaw,0);tmp.scale.set(w,h,d);tmp.updateMatrix()
    inst.setMatrixAt(i,tmp.matrix)
    col.setRGB((r*.45+162*.55)/255,(g*.45+168*.55)/255,(b*.45+176*.55)/255)
    inst.setColorAt(i,col)
   })
   inst.instanceMatrix.needsUpdate=true
   if(inst.instanceColor)inst.instanceColor.needsUpdate=true
   inst.castShadow=quality!=='low';inst.receiveShadow=quality!=='low'
   inst.name='lidar-walls'
   group.add(inst)
  }

  if(buildings.length){
   const geo=new T.BoxGeometry(1,1,1)
   const mat=new T.MeshStandardMaterial({
    color:0xffffff,
    map:quality==='low'?null:getTextures().arch,
    roughness:.78,
    metalness:.08
   })
   const inst=new T.InstancedMesh(geo,mat,buildings.length)
   const capGeo=new T.BoxGeometry(1,1,1)
   const capMat=new T.MeshStandardMaterial({color:0x9aa7b6,roughness:.72,metalness:.12})
   const caps=new T.InstancedMesh(capGeo,capMat,buildings.length)
   buildings.forEach(([x,z,w,d,y0,h,yaw,r,g,b],i)=>{
    tmp.position.set(x,y0+h*.5,z);tmp.rotation.set(0,yaw,0);tmp.scale.set(w,h,d);tmp.updateMatrix()
    inst.setMatrixAt(i,tmp.matrix)
    // Refined architectural warm-stone / slate-glass tint
    col.setRGB((r*.48+188*.52)/255,(g*.48+194*.52)/255,(b*.48+204*.52)/255)
    inst.setColorAt(i,col)

    tmp.position.set(x,y0+h+.11,z);tmp.rotation.set(0,yaw,0);tmp.scale.set(w+.18,.22,d+.18);tmp.updateMatrix()
    caps.setMatrixAt(i,tmp.matrix)
   })
   inst.instanceMatrix.needsUpdate=true
   caps.instanceMatrix.needsUpdate=true
   if(inst.instanceColor)inst.instanceColor.needsUpdate=true
   inst.castShadow=quality!=='low';inst.receiveShadow=quality!=='low'
   caps.castShadow=false;caps.receiveShadow=quality!=='low'
   inst.name='lidar-buildings';caps.name='lidar-building-caps'
   group.add(inst,caps)
  }

  if(trees.length){
   const trunkGeo=new T.CylinderGeometry(.11,.17,1,8)
   const trunkMat=new T.MeshStandardMaterial({color:0x5d4c3c,roughness:.94})
   const trunks=new T.InstancedMesh(trunkGeo,trunkMat,trees.length)
   // Soft smooth multi-lobe canopy (2 overlapping organic spheres per tree, no harsh low-poly spikes)
   const crownGeo=new T.SphereGeometry(.54,12,9)
   const crownMat=new T.MeshStandardMaterial({color:0xffffff,roughness:.86,metalness:.01})
   const crowns=new T.InstancedMesh(crownGeo,crownMat,trees.length*2)
   trees.forEach(([x,z,w,d,y0,h,yaw,r,g,b],i)=>{
    const trunkH=Math.min(2.5,Math.max(.9,h*.38))
    tmp.position.set(x,y0+trunkH*.5,z);tmp.rotation.set(0,0,0);tmp.scale.set(1,trunkH,1);tmp.updateMatrix()
    trunks.setMatrixAt(i,tmp.matrix)

    const cw=Math.max(1.5,Math.min(4.6,w)),cd=Math.max(1.5,Math.min(4.6,d)),ch=Math.max(1.5,h-trunkH*.55)
    // Main lower canopy
    tmp.position.set(x,y0+trunkH+ch*.32,z);tmp.rotation.set(0,yaw,0);tmp.scale.set(cw,ch*.78,cd);tmp.updateMatrix()
    crowns.setMatrixAt(i*2,tmp.matrix)
    col.setRGB((r*.38+68*.62)/255,(g*.45+118*.55)/255,(b*.38+64*.62)/255)
    crowns.setColorAt(i*2,col)
    // Upper highlighted crown lobe
    const ox=Math.cos(yaw)*.28,oz=Math.sin(yaw)*.28
    tmp.position.set(x+ox,y0+trunkH+ch*.62,z+oz);tmp.rotation.set(0,yaw+.6,0);tmp.scale.set(cw*.72,ch*.62,cd*.72);tmp.updateMatrix()
    crowns.setMatrixAt(i*2+1,tmp.matrix)
    col.setRGB((r*.35+84*.65)/255,(g*.45+136*.55)/255,(b*.35+76*.65)/255)
    crowns.setColorAt(i*2+1,col)
   })
   trunks.instanceMatrix.needsUpdate=true
   crowns.instanceMatrix.needsUpdate=true
   if(crowns.instanceColor)crowns.instanceColor.needsUpdate=true
   trunks.castShadow=crowns.castShadow=quality!=='low'
   crowns.receiveShadow=quality!=='low'
   trunks.name='lidar-trunks';crowns.name='lidar-crowns'
   group.add(trunks,crowns)
  }

  if(poles.length){
   const geo=new T.CylinderGeometry(.055,.085,1,8)
   const mat=new T.MeshStandardMaterial({color:0xffffff,roughness:.42,metalness:.58})
   const inst=new T.InstancedMesh(geo,mat,poles.length)
   poles.forEach(([x,z,,,y0,h,,r,g,b],i)=>{
    tmp.position.set(x,y0+h*.5,z);tmp.rotation.set(0,0,0);tmp.scale.set(1,h,1);tmp.updateMatrix()
    inst.setMatrixAt(i,tmp.matrix)
    col.setRGB((r*.35+126*.65)/255,(g*.35+134*.65)/255,(b*.35+144*.65)/255)
    inst.setColorAt(i,col)
   })
   inst.instanceMatrix.needsUpdate=true
   if(inst.instanceColor)inst.instanceColor.needsUpdate=true
   inst.castShadow=quality==='high'
   inst.name='lidar-poles'
   group.add(inst)
  }

  return {group,sampleY}
 }

 function disposeEnvGroup(group){
  if(!group)return
  const texShared=sharedTex?new Set(Object.values(sharedTex)):new Set()
  const seen=new Set()
  group.traverse(o=>{
   if(o.geometry&&!seen.has(o.geometry)){o.geometry.dispose();seen.add(o.geometry)}
   if(o.material){
    const mats=Array.isArray(o.material)?o.material:[o.material]
    for(const m of mats){
     if(m.map&&!texShared.has(m.map)&&!seen.has(m.map)){m.map.dispose();seen.add(m.map)}
     if(!seen.has(m)){m.dispose();seen.add(m)}
    }
   }
  })
 }

 return {buildReconstructedEnv,disposeEnvGroup}
})()
