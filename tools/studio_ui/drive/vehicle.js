// Original electric fastback. Coordinates in metres, rear faces +Z.
function makeHeroCar() {
  const T = THREE, car = new T.Group(), sides = [-1, 1], tau = Math.PI * 2
  const sat = a => Math.min(1, Math.max(0, a))
  const lerp = (a,b,t) => a + (b-a)*t
  const smooth = t => sat(t)**2*(3-2*sat(t))
  const pbr = (color, metalness=.15, roughness=.35, envMapIntensity=.75) =>
    new T.MeshStandardMaterial({color,metalness,roughness,envMapIntensity,side:T.DoubleSide})
  const lamp = color => new T.MeshBasicMaterial({color,side:T.DoubleSide})
  const blue = new T.MeshPhysicalMaterial({color:0x085ec7,roughness:.24,metalness:.45,
    clearcoat:1,clearcoatRoughness:.1,envMapIntensity:1.44,side:T.DoubleSide})
  const glass=pbr(0x21304b,.38,.1,1.73), trim=pbr(0x101723,.3,.33,.37)
  const gap=pbr(0x062048,.4,.4,.3), chrome=pbr(0xbecde0,.63,.25,1.08)
  const black=pbr(0x10131a,.1,.8,.32), graphite=pbr(0x263345,.6,.28)
  const lens=pbr(0x740617,.5,.2,.4), rear=lamp(0xff1838), led=lamp(0xff6072)
  const brake=lamp(0x800b18),white=lamp(0xf9feff)
  const v = xyz => new T.Vector3(...xyz)
  function put(g,geo,material,x=0,y=0,z=0) {
    const mesh=new T.Mesh(geo,material)
    mesh.position.set(x,y,z)
    g.add(mesh)
    return mesh
  }
  function patch(n,m,mat,point,g=car) {
    const a=[],indices=[]
    for(let j=0;j<=m;j++)for(let i=0;i<=n;i++){
      a.push(...point(i/n,j/m))
      const k=j*(n+1)+i
      if(i&&j)indices.push(k-n-2,k-n-1,k,k-n-2,k,k-1)
    }
    const geo=new T.BufferGeometry()
    geo.setAttribute('position',new T.Float32BufferAttribute(a,3))
    geo.setIndex(indices)
    geo.computeVertexNormals()
    return put(g,geo,mat)
  }
  function line(material,r,points,g=car) {
    const curve=new T.CatmullRomCurve3(points.map(v),false,'centripetal')
    return put(g,new T.TubeGeometry(curve,Math.max(4,points.length*2),r,6),material)
  }
  const sample=(n,fn)=>Array.from({length:n+1},(_,i)=>fn(i/n))
  function box(g,m,x,y,z,w,h,l) {
    return put(g,new T.BoxGeometry(w,h,l),m,x,y,z)
  }
  function ellipse(m,x,y,z,w,h,l) {
    const o=put(car,new T.SphereGeometry(1,20,10),m,x,y,z)
    o.scale.set(w,h,l)
    return o
  }
  // Cubic interpolation preserves tangent continuity across body sections.
  function spline(points) {
    return t=>{
      let i=0
      while(i<points.length-2 && t>points[i+1][0])i++
      const [a,x]=points[i], [b,y]=points[i+1]
      const [l,h]=points[Math.max(0,i-1)], [r,k]=points[Math.min(i+2,points.length-1)]
      const u=sat((t-a)/(b-a))
      return lerp(x,y,smooth(u))+u*(1-u)*(b-a)*((1-u)*(y-h)/(b-l)-u*(k-x)/(r-a))
    }
  }
  const W=spline([[-2.22,.833],[-2.08,.91],[-1.53,.967],[-.68,.923],[.3,.937],
    [1.37,.985],[1.86,.97],[2.1,.94],[2.23,.871]])
  const H=spline([[-2.22,.649],[-1.98,.77],[-1.56,.845],[-1.18,.864],[-.72,.848],
    [.13,.877],[.87,.926],[1.6,1.008],[2.03,1.006],[2.23,1.023]])
  const archZ=[-1.45,1.455],radius=.353
  const arch=z=>Math.min(...archZ.map(k=>Math.abs(z-k)))
  const bottom=z=>{
    const d=arch(z)
    return d<.403?radius+Math.sqrt(.403**2-d*d):lerp(.353,.185,smooth((d-.403)/.033))
  }
  const roll=x=>.156*(1-Math.abs(x)**3.6)
  const wrap=(z,x)=>z+Math.sign(z)*roll(x)*smooth((Math.abs(z)-1.56)/.65)
  const cross=t=>1-.07*(1-smooth(t/.39))-.017*Math.sin(t*Math.PI)**2-.024*t**10
  function side(z,t,s,offset=0) {
    return [s*(W(z)*cross(t)+offset),lerp(bottom(z),H(z),t),z]
  }
  function deck(z,x) {
    const crown=.068*(1-x*x)+.015*Math.sin(Math.abs(x)*Math.PI)**2
    const crease=.035*Math.exp(-(((Math.abs(x)-.75)/.16)**2))*smooth((-z-.85)/.8)
    return [x*W(z)*cross(1),H(z)+crown+crease,wrap(z,x)]
  }
  // Dense rings along wheel openings avoid straight-sided wheel arches.
  const stations=sample(100,u=>lerp(-2.22,2.23,u))
  for(const z of archZ)for(const s of sides){
    for(let i=0;i<=10;i++)stations.push(z+s*.403*Math.sin((i+.5)*Math.PI/21))
    for(let i=1;i<=5;i++)stations.push(z+s*(.403+.033*i/5))
  }
  const zs=[...new Set(stations)].sort((a,b)=>a-b),nz=zs.length-1
  const zAt=u=>zs[Math.round(u*nz)]
  patch(24,nz,blue,(x,u)=>deck(zAt(u),x*2-1))
  for(const s of sides){
    patch(nz,12,blue,(u,t)=>side(zAt(u),t,s))
    patch(nz,1,black,(u,t)=>{
      const z=zAt(u)
      return [s*W(z)*lerp(cross(0),.71,t),bottom(z)-t*.009,z]
    })
    for(const c of archZ){
      const lip=sample(26,u=>{
        const a=Math.PI*u
        const z=c+.402*Math.cos(a)
        return [s*(W(z)*cross(0)+.021),radius+.402*Math.sin(a),z]
      })
      line(black,.018,lip)
      line(blue,.016,lip.map(([x,y,z])=>[x+s*.005,y+.014,z]))
    }
    line(gap,.005,sample(24,u=>side(lerp(-1.84,1.89,u),.895,s,.005)))
    line(blue,.02,sample(12,u=>side(lerp(-1.007,1.009,u),.068,s,.01)))
    line(graphite,.019,sample(12,u=>side(lerp(-1.007,1.009,u),.009,s,.01)))
    for(const z of [-.923,.18,1.08]){
      line(gap,.005,sample(12,t=>side(z-.092*(1-t),t,s,.006)))
    }
    for(const z of [-.09,.835]){
      ellipse(trim,s*(W(z)-.011),H(z)-.106,z,.018,.022,.105)
      ellipse(chrome,s*W(z),H(z)-.106,z,.013,.012,.09)
    }
    line(gap,.004,sample(10,t=>deck(lerp(-2.2,-1.13,t),s*lerp(.53,.75,t))))
  }
  box(car,black,0,.194,0,1.47,.064,4.37)
  // Curved outer ends and integrated wraparound LED signatures.
  function cap(s,x,t,offset=0){
    const z=s>0?2.23:-2.22
    const edge=deck(z,x)
    const y=lerp(bottom(z),edge[1],t)
    return [x*W(z)*cross(t),y,edge[2]+s*(offset+(.018*Math.sin(t*Math.PI*2)-.085*(1-smooth(t/.29)))*(1-x*x))]
  }
  for(const s of sides)patch(36,24,blue,(x,t)=>cap(s,2*x-1,t))
  function band(s,mat,x0,x1,y0,y1,offset,n=28) {
    patch(n,3,mat,(u,v)=>{
      const x=lerp(x0,x1,u)
      return cap(s,x,lerp(y0(u),y1(u),v),offset)
    })
  }
  band(1,trim,-.99,.99,u=>.606+.096*(2*u-1)**4,u=>.8+.052*(2*u-1)**4,.009)
  band(1,rear,-.97,.97,u=>.71+.072*(2*u-1)**4,u=>.736+.072*(2*u-1)**4,.014)
  band(1,graphite,-.968,.968,u=>.012,u=>.114+.16*(2*u-1)**4,.018)
  band(-1,trim,-.945,.945,u=>.028,u=>.258+.036*Math.cos(u*Math.PI*4),.022)
  for(const s of sides){
    band(1,lens,.365*s,.991*s,u=>.677-.038*Math.sin(Math.PI*u),u=>.779+.051*u,.018)
    band(1,rear,.377*s,.969*s,u=>.7+.055*u**3,u=>.745+.069*u**3,.022)
    band(1,led,.442*s,.964*s,u=>.731+.064*u**3,u=>.75+.066*u**3,.026)
    band(1,brake,.553*s,.965*s,u=>.651+.04*u*u,u=>.69+.043*u*u,.023)
    band(1,rear,.7*s,.91*s,u=>.269+.052*u,u=>.289+.052*u,.02)
    line(rear,.013,[cap(1,s*.967,.774,.024),side(2.222,.775,s,.009),side(2.06,.78,s,.011)])
    band(-1,trim,.36*s,.99*s,u=>.572+.057*u,u=>.774+.093*u,.01)
    band(-1,white,.42*s,.963*s,u=>.68+.069*u,u=>.755+.073*u,.022)
    line(white,.012,[cap(-1,s*.963,.796,.022),side(-2.208,.778,s,.011),side(-2.043,.794,s,.01)])
  }
  line(trim,.014,sample(22,t=>{const [x,y,z]=deck(2.226,t*1.94-.97);return [x,y+.012,z]}))
  for(let i=-3;i<=3;i++)box(car,trim,i*.13,.236,2.263,.022,.103,.161)
  const plate=document.createElement('canvas');plate.width=512;plate.height=136
  const cx=plate.getContext('2d')
  cx.fillStyle='#e1e7ee';cx.fillRect(0,0,512,136)
  cx.fillStyle='#132030';cx.textAlign='center';cx.font='bold 119px Arial';cx.fillText('M 4 3',256,111)
  cx.fillStyle='#2055b5';cx.fillRect(0,0,35,136)
  const tex=new T.CanvasTexture(plate);tex.colorSpace=T.SRGBColorSpace
  box(car,trim,0,.559,2.4,.509,.157,.016)
  put(car,new T.PlaneGeometry(.486,.13),new T.MeshBasicMaterial({map:tex}),0,.559,2.411)
  for(const s of sides)line(chrome,.007,[[s*.065,.959,2.386],[s*.024,.93,2.386],[0,.948,2.386]])
  // A continuous crown from windshield to the wraparound hatch glass.
  const roofH=spline([[-1.303,.897],[-.974,1.098],[-.49,1.365],[-.135,1.454],
    [.356,1.482],[.736,1.447],[1.01,1.391],[1.479,1.233],[2.02,1.04]])
  const roofW=spline([[-1.303,.823],[-.76,.758],[-.19,.706],[.49,.684],
    [1.064,.704],[1.604,.736],[2.02,.75]])
  const roof=(z,x,r=0)=>[roofW(z)*x,roofH(z)-.065*x*x+r,z+(z<-.45?.182*smooth((-z-.45)/.85):-.142*smooth((z-.96)/1.06))*x*x]
  patch(24,45,glass,(x,t)=>roof(lerp(-1.303,2.02,t),2*x-1))
  for(const z of [-.389,.819]){
    line(trim,.016,sample(16,u=>roof(z,2*u-1,.004)))
  }
  function windowEdge(z,s,u){
    const [x,y,w]=roof(z,s)
    const b=deck(w,s*.971)
    return [lerp(x,b[0],u)+s*.023*Math.sin(Math.PI*u),lerp(y,b[1]-.014,u),w]
  }
  for(const s of sides){
    patch(40,6,glass,(u,t)=>windowEdge(lerp(-1.303,2.02,u),s,t))
    patch(42,4,blue,(u,t)=>{
      const z=lerp(-1.29,2.01,u)
      return roof(z,s*lerp(.916,1,t),.008+Math.sin(t*Math.PI)*.006)
    })
    patch(35,3,blue,(u,t)=>{
      const p=windowEdge(lerp(-1.298,2.017,u),s,t*.086)
      p[0]+=s*.005
      p[1]+=.008*(1-t)
      return p
    })
    patch(15,8,blue,(u,t)=>{
      const p=windowEdge(lerp(1.22+.292*t,2.015,u),s,t)
      p[0]+=s*.01;return p
    })
    line(trim,.04,sample(10,t=>windowEdge(.165+.067*t,s,t)))
    line(chrome,.008,sample(24,t=>windowEdge(lerp(-1.25,1.583,t),s,.97)))
    line(black,.025,sample(8,t=>windowEdge(lerp(-1.26,-.366,t),s,.092)))
    line(trim,.031,[[s*.85,.966,-.753],[s*.975,1.007,-.759],[s*1.052,1.031,-.765]])
    ellipse(trim,s*1.019,1.02,-.771,.142,.061,.089)
    ellipse(blue,s*1.019,1.051,-.774,.144,.049,.093)
    ellipse(chrome,s*1.026,1.036,-.704,.101,.036,.013)
  }
  line(brake,.013,sample(12,t=>roof(.951,.82*t-.41,.012)))
  // Baked contact shadow with separate patches directly under each tyre.
  const canvas=document.createElement('canvas')
  canvas.width=256;canvas.height=448
  const c=canvas.getContext('2d')
  c.fillStyle='rgba(7,14,27,.68)';c.filter='blur(16px)'
  c.fillRect(61,60,134,328)
  c.filter='blur(5px)'
  for(const s of sides)for(const z of archZ)c.fillRect(128+s*64-10,224+z*72-15,20,30)
  const contact=new T.MeshBasicMaterial({map:new T.CanvasTexture(canvas),transparent:true,depthWrite:false})
  put(car,new T.PlaneGeometry(3.54,6.19),contact,0,.051,0).rotation.x=-Math.PI/2
  // Merge by material while keeping the four wheel pivots independent.
  function merge(g) {
    const sets=new Map()
    for(const o of [...g.children]){
      if(!o.isMesh||o.material.map)continue
      o.updateMatrix()
      const geo=o.geometry
      geo.applyMatrix4(o.matrix)
      if(!sets.has(o.material))sets.set(o.material,{p:[],n:[],i:[]})
      const {p,n,i}=sets.get(o.material),start=p.length/3
      for(const j of geo.index.array)i.push(start+j)
      p.push(...geo.attributes.position.array);n.push(...geo.attributes.normal.array)
      g.remove(o);geo.dispose()
    }
    for(const [m,{p,n,i}] of sets){
      const geo=new T.BufferGeometry()
      geo.setAttribute('position',new T.Float32BufferAttribute(p,3))
      geo.setAttribute('normal',new T.Float32BufferAttribute(n,3))
      geo.setIndex(i)
      put(g,geo,m)
    }
  }
  merge(car)
  const wheels=[]
  for(const z of archZ)for(const s of sides){
    const pivot=new T.Group(),hub=new T.Group()
    pivot.position.set(s*.823,radius,z)
    car.add(pivot);pivot.add(hub)
    const disk=(mat,x,r,w)=>put(hub,new T.CylinderGeometry(r,r,w,40),mat,s*x).rotation.z=Math.PI/2
    disk(black,0,radius,.213);disk(graphite,.109,.267,.014)
    disk(black,.117,.235,.012);disk(chrome,.131,.061,.015)
    put(hub,new T.TorusGeometry(.251,.008,6,40),chrome,s*.12).rotation.y=Math.PI/2
    for(let k=0;k<5;k++){
      const a=k*tau/5
      for(const sign of sides)line(chrome,.014,[[s*.133,.04*Math.cos(a),.04*Math.sin(a)],
        [s*.138,.164*Math.cos(a+.09*sign),.164*Math.sin(a+.09*sign)],
        [s*.121,.25*Math.cos(a+.235*sign),.25*Math.sin(a+.235*sign)]],hub)
    }
    merge(hub)
    wheels.push({pivot,hub,front:z<0})
  }
  car.userData.animate=(distanceMetres=0,steerRadians=0,braking=false)=>{
    for(const {hub,pivot,front} of wheels){
      hub.rotation.x=-distanceMetres/radius
      if(front)pivot.rotation.y=steerRadians
    }
    brake.color.setHex(braking?0xff2638:0x800b18)
    led.color.setHex(braking?0xffdad4:0xff6072)
  }
  return car
}
