/* Student error simulation & illustrative ADAS perception-risk overlay.
   All consequence visuals and explanations are strictly labeled as illustrative
   simulations, never presented as measured ground-truth outcomes. */
const {errorImpactSummary,createErrorSimOverlay}=(()=>{
 const T=THREE,pi=Math.PI
 const SIM_PREFIX='Mô phỏng minh họa hậu quả (không phải kết quả đo thực tế): '

 function errorImpactSummary(kind,objLabel){
  const name=objLabel||'vật thể'
  switch(kind){
   case 'miss':
   case 'empty':
    return SIM_PREFIX+`Nếu mô hình nhận thức bỏ sót ${name} như nhãn thiếu này, hệ thống ADAS có thể không phát hiện chướng ngại vật trên đường đi và phản ứng phanh muộn.`
   case 'fp':
   case 'hollow':
    return SIM_PREFIX+`Hộp thừa (${name}) tại vùng trống có thể khiến mô hình học nhầm vật cản giả và kích hoạt phanh gấp không cần thiết (phantom braking).`
   case 'yaw':
   case 'flip':
   case 'backward':
   case 'turn':
    return SIM_PREFIX+`Hướng quay của ${name} bị lệch khiến bộ dự đoán quỹ đạo ước lượng sai chiều di chuyển (ví dụ tưởng xe đang đi ra xa thành đang lao tới).`
   case 'pos':
   case 'jump':
    return SIM_PREFIX+`Vị trí tâm của ${name} bị lệch làm sai khoảng cách an toàn thực tế, ảnh hưởng trực tiếp đến ước lượng thời gian va chạm (TTC).`
   case 'size':
   case 'resize':
   case 'swap':
    return SIM_PREFIX+`Kích thước hoặc trục dài/rộng của ${name} bị sai làm hệ thống đánh giá sai khoảng hở khi chuyển làn hoặc vượt xe.`
   case 'bottom':
    return SIM_PREFIX+`Độ cao đáy hộp của ${name} không khớp mặt đường làm sai ước lượng độ cao và khoảng cách hình chiếu camera-LiDAR.`
   case 'class':
    return SIM_PREFIX+`Phân loại nhầm ${name} khiến mô hình áp dụng sai giả định tốc độ và hành vi chuyển động (người đi bộ khác hoàn toàn ô tô).`
   case 'idsw':
   case 'noid':
    return SIM_PREFIX+`Mất hoặc đổi Track ID khiến hệ thống theo dõi coi cùng một ${name} thành vật thể mới xuất hiện, làm gián đoạn dự đoán vận tốc.`
   case 'review':
   case 'minority':
    return SIM_PREFIX+`Hộp có độ tin cậy thấp hoặc chỉ thiểu số người vẽ; nếu đưa trực tiếp vào kho đề chưa qua duyệt có thể làm sai lệch tiêu chuẩn chấm.`
   default:
    return SIM_PREFIX+`Sai lệch nhãn ở ${name} có thể làm giảm độ tin cậy của mô hình nhận thức 3D khi suy luận ngoài thực tế.`
  }
 }

 function createErrorSimOverlay(scene){
  const root=new T.Group()
  root.name='error-sim-overlay'
  root.visible=false
  scene.add(root)

  // 1. Pulsing ground hazard ring
  const ringMat=new T.MeshBasicMaterial({color:0xff3b2f,transparent:true,opacity:.72,side:T.DoubleSide,depthWrite:false,fog:false})
  const ring=new T.Mesh(new T.RingGeometry(.85,1.08,48),ringMat)
  ring.rotation.x=-pi/2;ring.position.y=.08;ring.renderOrder=11
  root.add(ring)

  // 2. Vertical attention beacon column (subtle translucent cone)
  const beaconMat=new T.MeshBasicMaterial({color:0xff5a2a,transparent:true,opacity:.14,side:T.DoubleSide,depthWrite:false,fog:false})
  const beacon=new T.Mesh(new T.CylinderGeometry(.25,1.05,4.2,24,1,true),beaconMat)
  beacon.position.y=2.15;beacon.renderOrder=10
  root.add(beacon)

  // 3. Illustrative blind-spot / risk corridor from Ego to missed target
  const beamGeo=new T.PlaneGeometry(1,1)
  const beamMat=new T.MeshBasicMaterial({color:0xff2a3c,transparent:true,opacity:.26,side:T.DoubleSide,depthWrite:false,fog:false})
  const beam=new T.Mesh(beamGeo,beamMat)
  beam.rotation.x=-pi/2;beam.renderOrder=9
  root.add(beam)

  // 4. Displacement vector line between ref and student box centers
  const linkGeo=new T.BufferGeometry().setFromPoints([new T.Vector3(),new T.Vector3()])
  const linkMat=new T.LineBasicMaterial({color:0xffd447,transparent:true,opacity:.95,depthTest:false})
  const link=new T.Line(linkGeo,linkMat)
  link.renderOrder=19
  root.add(link)

  // 5. Dual heading arrows (ref cyan vs student red-orange)
  function makeArrow(hex){
   const g=new T.Group(),m=new T.MeshBasicMaterial({color:hex,transparent:true,opacity:.95,depthTest:false,fog:false})
   const s=new T.Mesh(new T.BoxGeometry(.12,.05,1.15),m)
   const h=new T.Mesh(new T.ConeGeometry(.24,.48,12),m)
   s.position.z=-.58;h.position.z=-1.34;h.rotation.x=-pi/2
   s.renderOrder=h.renderOrder=21
   g.add(s,h)
   return g
  }
  const arrowRef=makeArrow(0x28f0e8),arrowCmp=makeArrow(0xff4228)
  root.add(arrowRef,arrowCmp)

  function update(ctx){
   const {issue,refBox,cmpBox,egoPos,baseY,now}=ctx||{}
   if(!issue||(!refBox&&!cmpBox)){root.visible=false;return}
   root.visible=true
   const kinds=issue.kinds||[]
   const isMiss=kinds.includes('miss')||kinds.includes('empty')
   const isFp=kinds.includes('fp')||kinds.includes('hollow')
   const isYaw=kinds.includes('yaw')||kinds.includes('flip')||kinds.includes('backward')||kinds.includes('turn')
   const main=refBox||cmpBox
   const y0=Number.isFinite(baseY)?baseY:0
   const pulse=.5+.5*Math.sin((now||performance.now())*.0065)

   // Ring & beacon color by error class
   const accent=isMiss?0xff2438:isFp?0xd946ef:isYaw?0xff6a1a:0xffb020
   ringMat.color.setHex(accent);beaconMat.color.setHex(accent)
   const rad=Math.max(1.0,Math.hypot(main[5]||2,main[6]||1.5)*.62)
   ring.position.set(main[2],y0+.08,main[3])
   ring.scale.setScalar(rad*(.95+pulse*.12))
   ringMat.opacity=.55+pulse*.35

   beacon.position.set(main[2],y0+2.15,main[3])
   beacon.scale.set(rad*.78,1,rad*.78)
   beaconMat.opacity=.09+pulse*.09

   // Blind-spot risk beam for missed objects when ego is present
   if(isMiss&&egoPos&&Math.hypot(main[2]-egoPos.x,main[3]-egoPos.z)>1.8){
    const dx=main[2]-egoPos.x,dz=main[3]-egoPos.z,dist=Math.hypot(dx,dz)
    beam.visible=true
    beam.position.set((egoPos.x+main[2])*.5,y0+.06,(egoPos.z+main[3])*.5)
    beam.rotation.set(-pi/2,0,0)
    beam.rotation.z=-Math.atan2(dx,dz)
    beam.scale.set(Math.min(2.6,Math.max(1.1,main[6]||1.2)),dist,1)
    beamMat.opacity=.18+pulse*.14
   }else{
    beam.visible=false
   }

   // Displacement connector if both ref and cmp exist and differ
   if(refBox&&cmpBox&&Math.hypot(refBox[2]-cmpBox[2],refBox[3]-cmpBox[3])>.12){
    link.visible=true
    const p=link.geometry.attributes.position
    p.setXYZ(0,refBox[2],y0+refBox[7]*.55,refBox[3])
    p.setXYZ(1,cmpBox[2],y0+cmpBox[7]*.55,cmpBox[3])
    p.needsUpdate=true
   }else{
    link.visible=false
   }

   // Dual heading arrows on yaw/orientation errors
   if(isYaw&&(refBox||cmpBox)){
    if(refBox){
     arrowRef.visible=true
     arrowRef.position.set(refBox[2],y0+refBox[7]+.28,refBox[3])
     arrowRef.rotation.y=refBox[4]
     arrowRef.scale.setScalar(Math.max(.9,refBox[5]*.45))
    }else arrowRef.visible=false
    if(cmpBox){
     arrowCmp.visible=true
     arrowCmp.position.set(cmpBox[2],y0+cmpBox[7]+.46,cmpBox[3])
     arrowCmp.rotation.y=cmpBox[4]
     arrowCmp.scale.setScalar(Math.max(.9,cmpBox[5]*.45))
    }else arrowCmp.visible=false
   }else{
    arrowRef.visible=arrowCmp.visible=false
   }
  }

  return {root,update}
 }

 return {errorImpactSummary,createErrorSimOverlay}
})()
