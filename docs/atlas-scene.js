async function start3D(){
 const [THREE,{OrbitControls}]=await Promise.all([import('three'),import('three/addons/controls/OrbitControls.js')]);
 const world=$('#world'), overlay=$('#overlay');
 const renderer=new THREE.WebGLRenderer({antialias:true,alpha:false});
 renderer.setPixelRatio(Math.min(window.devicePixelRatio,1.65));renderer.outputColorSpace=THREE.SRGBColorSpace;
 world.prepend(renderer.domElement);renderer.domElement.setAttribute('aria-label','3D scene, also navigable using the camera preset buttons');
 const scene=new THREE.Scene();scene.background=new THREE.Color('#091521');scene.fog=new THREE.FogExp2('#091521',.007);
 const camera=new THREE.PerspectiveCamera(47,1,.1,260);
 const controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=!reduced;controls.dampingFactor=.085;controls.minDistance=5;controls.maxDistance=140;controls.maxPolarAngle=Math.PI/2-.035;
 scene.add(new THREE.HemisphereLight('#d9ebff','#39526c',2.45));const sun=new THREE.DirectionalLight('#eaf7ff',2.1);sun.position.set(-20,53,30);scene.add(sun);
 const g=new THREE.GridHelper(180,90,0x296279,0x173044);g.position.y=-.25;scene.add(g);
 const campus=new THREE.Group(),flows=new THREE.Group(),cutaway=new THREE.Group();scene.add(campus,flows,cutaway);cutaway.visible=false;
 const vec=(x=0,y=0,z=0)=>new THREE.Vector3(x,y,z), look=vec(), dest=vec(), materialCache=new Map(), boxGeometry=new THREE.BoxGeometry(1,1,1);
 function mat(color,bright=false){const key=`${color}:${bright}`;if(!materialCache.has(key))materialCache.set(key,bright?new THREE.MeshBasicMaterial({color}):new THREE.MeshStandardMaterial({color,roughness:.65,metalness:.26}));return materialCache.get(key);}
 function box(parent,x,y,z,w,h,d,c,bright=false){const o=new THREE.Mesh(boxGeometry,mat(c,bright));o.position.set(x,y,z);o.scale.set(w,h,d);parent.add(o);return o;}
 function shape(parent,geometry,x,y,z,color,bright=false){const mesh=new THREE.Mesh(geometry,mat(color,bright));mesh.position.set(x,y,z);parent.add(mesh);return mesh;}
 function wire(parent,w,h,d,x,y,z,color){const e=new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(w,h,d)),new THREE.LineBasicMaterial({color}));e.position.set(x,y,z);parent.add(e);return e;}
 const labelData=[],pick=[],anchors={};
 function label(text,pos,color,id,isZone=false,onlyCut=false){const e=button(text,isZone?()=>zoneView(id):()=>selectNode(id),isZone?'zone-label':'node-label');e.style.setProperty('--label',color);overlay.append(e);labelData.push({e,pos,id,isZone,onlyCut});}
 const accents=['#274f69','#6f4738','#28614e','#4c436d','#743f51','#2d4d70','#615433'];
 for(const [i,[name,,color,x,z]] of zones.entries()){
  const w=i===4?15.7:14.8,d=i===4?12.5:i===0?15.1:12.3;
  box(campus,x,.02,z,w,.5,d,accents[i]);wire(campus,w,.53,d,x,.028,z,color);
  box(campus,x,.31,z+d/2-.32,w-.65,.075,.075,color,true);
  label(`${i+1} · ${name}`,vec(x,.38,z+d/2+1.05),color,i,true);
 }
 function rack(p,c,count=4){box(p,0,1.42,0,1.6,2.8,1.42,'#263f54');wire(p,1.63,2.8,1.44,0,1.42,0,c);for(let i=0;i<count;i++){const y=.48+i*(2/count);box(p,0,y,.72,1.45,.29,.12,'#0e2031');box(p,.52,y,.789,.17,.08,.025,c,true);box(p,-.31,y,.79,.53,.056,.025,'#506c81');}return 2.85;}
 function station(id,p,color,i){
  if(id==='array'||id==='fit'){box(p,0,.24,0,2.4,.4,1.9,accents[i]);for(let j=0;j<6;j++){const h=id==='fit'?.4+(j%3)*.36:.73;box(p,(j%3-1)*.68,.46+h/2,(Math.floor(j/3)-.5)*.8,.52,h,.62,color,j%3===0);}return 1.95;}
  if(id==='kpi'||id==='rag'){box(p,0,.27,0,2.3,.28,2.2,'#294f53');box(p,0,.55,0,1.25,.42,1.15,accents[i]);for(let j=0;j<7;j++){box(p,-.52+j*.17,.9,0,.072,.46,1.16,'#9bafbf');for(const sign of [-1,1])box(p,-.65+j*.21,.48,sign*.77,.09,.08,.28,color,true)}return 1.35;}
  if(id==='web'||id==='media'||id==='dns'){
   box(p,0,.4,0,1.7,.5,1.2,'#203d56');box(p,0,1.14,0,.24,1.4,.28,'#345979');box(p,0,1.62,0,2.13,1.22,.19,'#195272');wire(p,2.14,1.23,.2,0,1.62,0,color);for(let a=0;a<3;a++)box(p,-.31+a*.19,1.36+a*.19,.11,1.17,.064,.03,color,true);return 2.35;
  }
  if(id==='worker'){for(let j=-1;j<=1;j++){const row=new THREE.Group();row.position.x=j*1.05;row.scale.setScalar(.66);p.add(row);rack(row,color,5);}return 2.08;}
  if(['ctl','rpc','vip'].includes(id)){
   shape(p,new THREE.CylinderGeometry(.7,1,2.5,6),0,1.39,0,accents[i]);for(let a=0;a<4;a++)shape(p,new THREE.TorusGeometry(.78+(3-a)*.06,.029,8,24),0,.54+a*.59,0,color,true).rotation.x=Math.PI/2;
   shape(p,new THREE.OctahedronGeometry(.47),0,3.04,0,color,true);return 3.55;
  }
  if(['input','out','summary','status','release'].includes(id)){
   for(let j=0;j<3;j++){shape(p,new THREE.CylinderGeometry(.85,.85,.39,18),0,.46+j*.52,0,accents[i]);shape(p,new THREE.TorusGeometry(.858,.035,8,24),0,.47+j*.52,0,color,true).rotation.x=Math.PI/2;}
   return 1.84;
  }
  if(['build','push','convert','clean','stage','target','mudp','kpi','plot','mount','cage'].includes(id)){
   for(let j=0;j<3;j++){box(p,0,.36+j*.47,0,1.65-j*.19,.31,1.46-j*.16,accents[i]);wire(p,1.66-j*.19,.32,1.47-j*.16,0,.36+j*.47,0,color);}
   if(id==='target')shape(p,new THREE.OctahedronGeometry(.25),0,1.9,0,color,true);return id==='target'?2.22:1.55;
  }
  return rack(p,color);
 }
 for(const [id,n] of Object.entries(nodes)){
  const [i,dx,dz,title]=n,[,,color,x,z]=zones[i];const p=new THREE.Group();p.position.set(x+dx,.32,z+dz);campus.add(p);
  const h=station(id,p,color,i);const pos=p.position.clone().add(vec(0,h,0));anchors[id]=pos;
  const hit=box(p,0,h/2,0,id==='worker'?3.4:2.2,h,1.9,color);hit.material=new THREE.MeshBasicMaterial({visible:false});hit.userData.id=id;pick.push(hit);
  label(title,pos.clone().add(vec(0,.35,0)),color,id);
  if(id==='login'){box(p,-1.15,.85,0,.16,.76,.16,'#fc5d76',true);box(p,1.15,.85,0,.16,.76,.16,'#58ed95',true);}
 }
 // Lit staging conveyor marks the factory aisle.
 for(let j=0;j<10;j++)box(campus,-30+j*1.27,.33,-9,.82,.05,.22,'#60483c');
 // The close-up separates the physical and software layers rather than implying identical machines.
 const [, , workerColor,wx,wz]=zones[4];cutaway.position.set(wx,.35,wz);
 wire(cutaway,10.6,9.3,6.3,0,4.65,0,'#68394b');
 for(let j=0;j<layers.length;j++){
  const [title,,id]=layers[j],y=8.2-j*1.65,c=['#f0a2b9','#d0b1fd','#72e9b0','#ffb56e','#79dbff'][j];
  box(cutaway,0,y,0,8.2,.36,5.1,'#213d55');wire(cutaway,8.21,.38,5.11,0,y,0,c);
  if(j===2){for(const x of [-2.25,2.25]){box(cutaway,x,y+.31,0,3.37,.14,3.65,'#245d53');for(let k=0;k<8;k++)box(cutaway,x+(k%4-.5*3)*.65,y+.43,(Math.floor(k/4)-.5)*1.25,.51,.13,.8,c,true);}}
  else for(let k=0;k<4;k++)box(cutaway,-2.61+k*1.74,y+.32,0,1.24,.31,2.16,c);
  const hit=box(cutaway,0,y+.15,0,8.2,.75,5.1,c);hit.material=new THREE.MeshBasicMaterial({visible:false});hit.userData.id=id;pick.push(hit);
  label(`${j+1} · ${title}`,vec(wx,y+.61,wz+2.55),c,id,false,true);
 }
 // No sensor-blade labels: logical execution layers are not physical sensor slots.
 let flight=false;
 function view(z,xray=false,instant=false){
  if(z===null){look.set(-1,0,5);const wide=world.clientWidth/Math.max(1,world.clientHeight);const scale=wide<1.5?Math.min(1.78,1.5/wide):1;dest.copy(vec(24,44,52).multiplyScalar(scale)).add(look);}
  else{const [,,,x,pz]=zones[z];look.set(x,xray?4:1.2,pz);dest.copy(look).add(xray?vec(13,10,19):vec(12,17,22));}
  flight=!instant&&!reduced;if(!flight){camera.position.copy(dest);controls.target.copy(look);controls.update();}
 }
 view(state.zone,state.xray,true);
 controls.addEventListener('start',()=>{flight=false;});
 let dirty=true;controls.addEventListener('change',()=>dirty=true);
 function resize(){const w=world.clientWidth,h=world.clientHeight;if(!w||!h)return;camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h,false);view(state.zone,state.xray,true);dirty=true;}
 new ResizeObserver(resize).observe(world);resize();
 const ray=new THREE.Raycaster(), cursor=new THREE.Vector2();let down=null;
 renderer.domElement.addEventListener('pointerdown',e=>{down=e.button===0?[e.clientX,e.clientY]:null;});
 renderer.domElement.addEventListener('pointercancel',()=>{down=null;});
 renderer.domElement.addEventListener('pointerup',e=>{if(!down)return;const distance=Math.hypot(e.clientX-down[0],e.clientY-down[1]);down=null;if(distance>6)return;const rect=renderer.domElement.getBoundingClientRect();cursor.set((e.clientX-rect.left)/rect.width*2-1,-((e.clientY-rect.top)/rect.height)*2+1);ray.setFromCamera(cursor,camera);const intersections=ray.intersectObjects(pick.filter(m=>state.xray?m.parent===cutaway:m.parent.parent===campus));if(intersections.length)selectNode(intersections[0].object.userData.id);});
 let flowKey='', activeCurve=null, activeMeshes=[];
 const starCanvas=document.createElement('canvas');starCanvas.width=64;starCanvas.height=64;const ctx=starCanvas.getContext('2d');const grad=ctx.createRadialGradient(32,32,1,32,32,31);grad.addColorStop(0,'rgba(255,255,255,1)');grad.addColorStop(.24,'rgba(255,255,255,.92)');grad.addColorStop(.47,'rgba(255,255,255,.45)');grad.addColorStop(1,'rgba(255,255,255,0)');ctx.fillStyle=grad;ctx.fillRect(0,0,64,64);const halo=new THREE.CanvasTexture(starCanvas);
 function refresh(){
  dirty=true;campus.visible=!state.xray;cutaway.visible=state.xray;flows.visible=!state.xray;
  for(const l of labelData){l.e.classList.toggle('active',!l.isZone&&l.id===state.selected);l.e.setAttribute('aria-pressed',String(l.isZone?l.id===state.zone:l.id===state.selected));}
  const key=`${state.scenario}/${state.variant}/${state.step}`;if(key===flowKey)return;flowKey=key;
  for(const child of [...flows.children]){child.geometry?.dispose();child.material?.dispose();flows.remove(child);}
  activeMeshes=[];activeCurve=null;
  const color=scenarios[state.scenario].color;
  route().forEach(([from,to],i)=>{
   if(i!==state.step)return;
   const start=anchors[from],end=anchors[to],span=start.distanceTo(end),raise=Math.min(8,1.35+span*.116),arch=start.clone().lerp(end,.5);arch.y+=raise;
   const vecPerp=vec(end.z-start.z,0,start.x-end.x).normalize().multiplyScalar(i%2?-1.1:1.1);arch.add(vecPerp);
   const curve=new THREE.QuadraticBezierCurve3(start,arch,end),active=i===state.step;
   const geo=new THREE.TubeGeometry(curve,Math.min(48,Math.ceil(span)+14),active?.105:.041,5,false);flows.add(new THREE.Mesh(geo,new THREE.MeshBasicMaterial({color,transparent:!active,opacity:active?1:.24,depthWrite:active})));
   if(!active)return;activeCurve=curve;
   for(const [id,r] of [[from,1.15],[to,1.5]]){const ring=new THREE.Mesh(new THREE.TorusGeometry(r,.085,6,40),new THREE.MeshBasicMaterial({color}));ring.rotation.x=Math.PI/2;ring.position.copy(anchors[id]);ring.position.y=.43;flows.add(ring);}
   for(const at of [.38,.85]){const cone=new THREE.Mesh(new THREE.ConeGeometry(.38,1.1,9),new THREE.MeshBasicMaterial({color}));cone.position.copy(curve.getPointAt(at));cone.quaternion.setFromUnitVectors(vec(0,1,0),curve.getTangentAt(at));flows.add(cone);}
   for(let j=0;j<5;j++){const sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:halo,color,transparent:true,blending:THREE.AdditiveBlending,depthWrite:false}));sprite.scale.setScalar(j===0?2.45:1.62);flows.add(sprite);activeMeshes.push(sprite);}
  });
 }
 const temp=vec();let width=0,height=0;
 function frame(dt,progress){
  if(document.hidden)return;
  if(flight){const a=1-Math.exp(-dt*5.7);camera.position.lerp(dest,a);controls.target.lerp(look,a);if(camera.position.distanceTo(dest)<.04){camera.position.copy(dest);controls.target.copy(look);flight=false;}}
  controls.update();if(!dirty&&!flight&&!state.playing)return;dirty=false;camera.updateMatrixWorld();if(activeCurve&&!state.xray)activeMeshes.forEach((s,j)=>{const u=(progress+.22-j*.071+1)%1;activeCurve.getPointAt(u,s.position);});
  width=world.clientWidth;height=world.clientHeight;
  const [from,to]=route()[state.step],used=[];const rank=l=>l.onlyCut?0:l.id===state.selected?1:l.id===from?2:l.id===to?3:l.isZone?5:4;
  for(const l of [...labelData].sort((a,b)=>rank(a)-rank(b))){
   const show=state.xray?l.onlyCut:!l.onlyCut&&(l.isZone||nodes[l.id][0]===state.zone||l.id===state.selected||route()[state.step].slice(0,2).includes(l.id));
   if(!show){l.e.hidden=true;continue;}
   temp.copy(l.pos).project(camera);const visible=temp.z>=-1&&temp.z<=1&&Math.abs(temp.x)<.98&&Math.abs(temp.y)<.96;
   l.e.hidden=!visible;if(!visible)continue;const text=l.isZone?`${l.id+1} · ${zones[l.id][0]}`:l.onlyCut?l.e.textContent:(l.id===from?'From: ':l.id===to?'To: ':'')+nodes[l.id][3];if(l.e.textContent!==text)l.e.textContent=text;const w=l.e.offsetWidth,h=l.e.offsetHeight,x=Math.max(2,Math.min(width-w-2,(1+temp.x)*width/2-w/2)),y=(1-temp.y)*height/2-h*.55;let placed=false;
   for(const dy of [0,-h-3,h+3]){const t=y+dy;if(t<2||t+h>height-2||used.some(([xl,yt,xr,yb])=>x<xr+2&&x+w>xl-2&&t<yb+2&&t+h>yt-2))continue;used.push([x,t,x+w,t+h]);l.e.style.transform=`translate(${Math.round(x)}px,${Math.round(t)}px)`;placed=true;break}l.e.hidden=!placed;
  }
  renderer.render(scene,camera);
 }
 renderer.domElement.addEventListener('webglcontextlost',()=>showFallback('WebGL context lost'),{once:true});sceneAPI={view,frame,refresh};refresh();updateStatus();
}
function showFallback(error){
 console.warn('3D unavailable',error);sceneStatus='2D reading mode · WebGL unavailable';sceneAPI=null;$('#world canvas')?.remove();$('#overlay').replaceChildren();
 $('#hint').textContent='Use the zones and step controls to explore without WebGL.';
 const flat=el('nav',undefined,'flat-map');flat.setAttribute('aria-label','2D fallback zone navigator');
 flat.append(el('h2','Campus directory'),el('p','Select a zone to see its components. The handoff card follows the same route as the 3D model.'));zones.forEach(([name,subtitle,color],i)=>{const b=button(`${i+1} · ${name} — ${subtitle}`,()=>zoneView(i),'wide');b.style.setProperty('--zone',color);flat.append(b);});
 $('#world').prepend(flat);updateStatus();
}
start3D().catch(showFallback);
