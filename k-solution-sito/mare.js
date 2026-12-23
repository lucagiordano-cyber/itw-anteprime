const INVIO='';
(function(){
'use strict';
const one=selector=>document.querySelector(selector);
const internal=document.body.classList.contains('interna');
const btn=one('.menu-btn'),menu=one('#menu'),products=one('.prodotti');
function mobileMenu(open){
  btn.setAttribute('aria-expanded',String(open));
  btn.setAttribute('aria-label',open?'Chiudi il menu':'Apri il menu');
  menu.classList.toggle('aperto',open);
  if(!open)products.open=false;
}
btn.addEventListener('click',()=>mobileMenu(!menu.classList.contains('aperto')));
menu.addEventListener('click',e=>{if(e.target.closest('a'))mobileMenu(false)});
document.addEventListener('click',e=>{if(!products.contains(e.target))products.open=false});
document.addEventListener('focusin',e=>{
  if(!products.contains(e.target))products.open=false;
  if(!menu.contains(e.target)&&!btn.contains(e.target))mobileMenu(false);
});
document.addEventListener('keydown',e=>{
  if(e.key!=='Escape')return;
  if(products.open){products.open=false;products.querySelector('summary').focus()}
  else if(menu.classList.contains('aperto')){mobileMenu(false);btn.focus()}
});
matchMedia('(max-width:820px)').addEventListener('change',()=>mobileMenu(false));
btn.closest('header').classList.add('pronta');

// Il pulsante rimane disabilitato finché non è registrata la gestione dell'invio.
function contacts(form){
  const button=form.querySelector('button'), label=button.textContent;
  const fields=form.elements, confirmation=one('.conferma');
  const topic=new URLSearchParams(location.search).get('per');
  if(['locale','casa','collaborazione'].includes(topic))fields.per.value=topic;
  const checks={
    nome:value=>value?0:339,
    telefono:value=>!value?340:/^\+?[\d ()./-]+$/.test(value)&&/^\d{6,15}$/.test(value.replace(/\D/g,''))?0:341,
    email:value=>!value||(!fields.email.validity.typeMismatch&&/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value))?0:342,
    per:value=>value?0:343,
    privacy:()=>fields.privacy.checked?0:344
  };
  function validate(key){
    const inputs=form.querySelectorAll('[name="'+key+'"]');
    const code=checks[key](fields[key].value.trim());
    const container=inputs[0].closest('.campo,fieldset')||inputs[0].closest('label').parentNode;
    for(const error of container.querySelectorAll('.errore'))error.hidden=error.id!=='err'+code;
    for(const input of inputs){
      if(code){
        input.setAttribute('aria-invalid','true');
        input.setAttribute('aria-describedby','err'+code);
      }else{
        input.removeAttribute('aria-invalid');
        input.removeAttribute('aria-describedby');
      }
    }
    return code?inputs[0]:null;
  }
  for(const input of form.querySelectorAll('[aria-describedby]'))input.removeAttribute('aria-describedby');
  form.addEventListener('input',e=>{
    if(e.target.hasAttribute('aria-invalid'))validate(e.target.name);
  });
  const failure=one('#err345');
  failure.setAttribute('role','alert');
  form.addEventListener('submit',async e=>{
    e.preventDefault();
    if(button.disabled)return;
    failure.hidden=true;
    const invalid=Object.keys(checks).map(validate).find(Boolean);
    if(invalid){invalid.focus();return}
    button.disabled=true;
    button.textContent='Invio in corso…';
    try{
      if(INVIO){
        const result=await fetch(INVIO,{method:'POST',body:new FormData(form)});
        if(!result.ok)throw new Error();
      }else{
        console.log('anteprima: nessun invio');
        const riga=confirmation.querySelector('p'); if(riga)riga.textContent='Questa è un\'anteprima: la richiesta non è stata inviata.';
        await new Promise(resolve=>setTimeout(resolve,350));
      }
      form.hidden=true;
      confirmation.hidden=false;
      confirmation.focus();
    }catch{
      failure.hidden=false;
      button.disabled=false;
      button.textContent=label;
    }
  });
  form.noValidate=true;
  button.disabled=false;
}
if(one('#richiesta'))contacts(one('#richiesta'));

// La linea e il ritaglio condividono la stessa curva. Il cursore è un range nativo.
function comparison(box){
  const range=box.querySelector('input'),before=box.querySelector('figure');
  const line=box.querySelector('polyline');
  function render(){
    const x=Number(range.value);
    const points=[];
    for(let i=0;i<=64;i++){
      const y=i*100/64;
      const offset=Math.min(1,x,100-x)*(.36*Math.sin(y*.17+x*.08)+.15*Math.sin(y*.31));
      points.push([(x+offset).toFixed(3),y]);
    }
    before.style.clipPath='polygon(0 0,'+points.map(([a,b])=>a+'% '+b+'%').join(',')+',0 100%)';
    line.setAttribute('points',points.map(p=>p.join(',')).join(' '));
    box.style.setProperty('--taglio',x+'%');
    range.setAttribute('aria-valuetext','Prima '+x+'%, Da oggi '+(100-x)+'%');
  }
  range.addEventListener('input',render);
  render();
  range.hidden=false;
  box.classList.add('attivo');
}
if(one('.confronto'))comparison(one('.confronto'));

const seaTarget=[0,0,0,0],seaNow=[0,0,0,0];
let pace=1;
for(const group of document.querySelectorAll('.elenco')){
  const entries=[...group.querySelectorAll('details')];
  function update(active){
    if(active.open)for(const other of entries)if(other!==active)other.open=false;
    if(!group.classList.contains('acque'))return;
    const selected=entries.findIndex(el=>el.open);
    pace=[.48,1.58,1,.94][selected]||1;
    seaTarget[1]=[.46,1.5,1,1.1][selected]||1;
    seaTarget[2]=Number(selected===2);
    seaTarget[3]=Number(selected===3);
  }
  for(const entry of entries)entry.addEventListener('toggle',()=>update(entry));
  update(entries[0]);
}
if(!seaTarget[1])seaTarget[1]=1;
seaNow[1]=seaTarget[1];

const returnLight=one('[data-luce]');
function descent(){
  const h=innerHeight;
  const distance=returnLight?returnLight.getBoundingClientRect().top+scrollY:document.documentElement.scrollHeight;
  const start=Math.max(h*.55,distance-h);
  const dive=Math.min(1,Math.max(0,scrollY/start));
  const rise=Math.min(1,Math.max(0,(scrollY-start)/(h*.86)));
  seaTarget[0]=Math.sin(dive*Math.PI*.5)*(1-rise*rise*(3-2*rise));
}
if(internal){
  descent();
  window.addEventListener('scroll',descent,{passive:true});
  window.addEventListener('resize',descent);
  if('ResizeObserver' in window)new ResizeObserver(descent).observe(document.body);
}

const hero=document.querySelector('#hero'), canvas=document.querySelector('#mare');
const photos=Array.from(document.querySelectorAll('.foto'));
const reduce=matchMedia('(prefers-reduced-motion: reduce)');
const param=new URLSearchParams(location.search).get('t');
const still=param!==null && param.trim()!=='' && Number.isFinite(+param) && +param>=0;
const time=still?Number(param):0;
document.documentElement.classList.toggle('fermo',still);

if(internal&&!reduce.matches&&!still&&'IntersectionObserver' in window){
  const entryObserver=new IntersectionObserver(items=>{
    for(const item of items)if(item.isIntersecting){
      item.target.classList.add('emerge');
      entryObserver.unobserve(item.target);
    }
  },{rootMargin:'0px 0px -6%'});
  for(const el of document.querySelectorAll('main>section:not(.apertura,.passi),.passi li'))entryObserver.observe(el);
}

// Stesso tratto della clip, con fotogramma deterministico anche durante l'ingresso.
const video=document.querySelector('video'), start=.5, stop=2.15, delay=2.2;
let played=false, resumeVideo=false;
if(video){
  function cue(){video.currentTime=still?Math.min(stop,start+Math.max(0,time-delay)):start}
  if(video.readyState)cue();
  else video.addEventListener('loadedmetadata',cue,{once:true});
  function limit(){
    if(video.currentTime>=stop){video.pause();return}
    if(!video.paused&&!document.hidden)requestAnimationFrame(limit);
  }
  function play(resume=false){
    if(still||reduce.matches||document.hidden||!video.paused)return;
    played=true;
    if(!resume)cue();
    video.play().then(limit).catch(()=>{});
  }
  if(!still){
    setTimeout(()=>{if(!played)play()},delay*1000);
    for(const name of ['mouseenter','touchstart','focus']){
      // Una volta sola: ripartire a ogni passaggio faceva saltare viso e occhi (Luca 23/12 17:20).
      video.closest('.ing,.film').addEventListener(name,()=>{if(!played)play()},{passive:true});
    }
    document.addEventListener('visibilitychange',()=>{
      if(document.hidden){resumeVideo=!video.paused;video.pause()}
      else if(resumeVideo){resumeVideo=false;play(true)}
      else if(!played&&performance.now()>delay*1000)play();
    });
  }
}


const quadVS=`#version 300 es
precision highp float;
out vec2 uv;
void main(){
  uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
  gl_Position=vec4(uv*2.-1.,0.,1.);
}`;

// Equazione delle onde a passo fisso. R e G sono due altezze successive.
// Il bordo assorbe l'energia prima che torni verso il centro.
const waveFS=`#version 300 es
precision highp float;
uniform highp sampler2D state;
uniform vec4 impulse;
in vec2 uv;
out vec4 result;
void main(){
  vec2 size=vec2(textureSize(state,0));
  vec2 dx=vec2(1./size.x,0.),dy=vec2(0.,1./size.y);
  vec2 h=texture(state,uv).rg;
  float lap=texture(state,uv+dx).r+texture(state,uv-dx).r+
            texture(state,uv+dy).r+texture(state,uv-dy).r-4.*h.x;
  vec2 edge=min(uv,1.-uv)*size;
  float drag=mix(.76,.985,smoothstep(0.,7.,min(edge.x,edge.y)));
  vec2 p=(uv-impulse.xy)*size/impulse.z;
  float r=dot(p,p);
  float kick=impulse.w*(1.-r)*exp(-r);
  float nextH=h.x+(h.x-h.y)*drag+.42*lap+kick;
  result=vec4(nextH,h.x,0.,1.);
}`;

// Fasci di raggi paralleli rifratti da una superficie di onde direzionali.
// Due profondità, direzioni e fasi indipendenti. La mesh si estende oltre lo schermo.
const sunVS=`#version 300 es
precision highp float;
uniform vec2 viewport;
uniform float unitSize;
uniform vec4 grid;
uniform vec4 swell[20];
out vec2 origin;
flat out vec2 layer;
void main(){
  int stride=int(grid.x);
  vec2 pos=vec2(gl_VertexID%stride,gl_VertexID/stride)*grid.zw-grid.yy;
  bool farPlane=gl_InstanceID==1;
  vec2 stretch=vec2(.81,.615)*(farPlane?1.57:1.)*unitSize;
  vec2 p=pos/stretch;
  if(farPlane)p+=vec2(321.,-148.);
  vec2 bend=vec2(0.);
  for(int i=0;i<20;i++){
    vec4 s=swell[i];
    float angle=dot(s.xy,p)+s.w*(farPlane?-.63:1.);
    bend+=s.xy*(s.z*sin(angle));
  }
  origin=pos;
  layer=farPlane?vec2(0.,1.):vec2(1.,0.);
  gl_Position=vec4(2.*(pos+bend*stretch)/viewport-1.,0.,1.);
}`;

const sunFS=`#version 300 es
precision highp float;
uniform vec2 texels;
in vec2 origin;
flat in vec2 layer;
out vec4 result;
void main(){
  // La stessa energia si concentra dove si riduce l'area della proiezione.
  vec2 x=dFdx(origin),y=dFdy(origin);
  float gain=abs(x.x*y.y-x.y*y.x)*texels.x*texels.y;
  result=vec4(layer*min(.92,gain*.093),0.,0.);
}`;

const seaFS=`#version 300 es
precision highp float;
uniform highp sampler2D lightMap,state;
uniform vec2 viewport;
uniform float seconds,unitSize,shore;
uniform vec4 boxes[7];
uniform vec4 immersion;
in vec2 uv;
out vec4 result;
float shadow(vec2 p,vec4 rect,float softness){
  vec2 d=max(rect.xy-p,p-rect.zw);
  vec2 offset=max(d,0.)/softness;
  return exp(-dot(offset,offset)*3.3);
}
vec3 compressLight(vec3 color,vec3 cap){
  vec3 shoulder=cap*.67;
  vec3 white=cap-shoulder;
  return min(color,shoulder)+white*(1.-exp(-max(vec3(0.),color-shoulder)/white));
}
vec2 blurLight(vec2 st,vec2 delta){
  return .25*(texture(lightMap,st+delta).rg+texture(lightMap,st-delta).rg+
              texture(lightMap,st+vec2(delta.x,-delta.y)).rg+
              texture(lightMap,st+vec2(-delta.x,delta.y)).rg);
}
void main(){
  vec2 pixel=uv*viewport;
  vec2 screen=vec2(pixel.x,viewport.y-pixel.y);
  vec2 cell=1./vec2(textureSize(state,0));
  vec2 dx=vec2(cell.x,0.),dy=vec2(0.,cell.y);
  vec2 normal=vec2(texture(state,uv+dx).r-texture(state,uv-dx).r,
                   texture(state,uv+dy).r-texture(state,uv-dy).r);
  vec2 slope=normal/(1.+length(normal)*1.7);
  vec2 p=pixel/unitSize;
  vec2 drift=vec2(sin(dot(p,vec2(.027,.043))+seconds*.37),
                  sin(dot(p,vec2(.018,-.033))-seconds*.27));
  vec2 st=uv+(66.*slope+3.1*drift)*unitSize/viewport;
  vec2 stepUV=1./vec2(textureSize(lightMap,0));
  vec2 sharp=blurLight(st,stepUV*.56);
  vec2 middle=textureLod(lightMap,st,1.05).rg;
  vec2 wide=textureLod(lightMap,st,2.4).rg;
  float caustic=dot(vec3(sharp.r,middle.r,wide.r),vec3(.29,.34,.37))+
                 dot(vec3(sharp.g,middle.g,wide.g),vec3(.06,.19,.27));
  vec2 q=vec2(st.x,1.-st.y);
  vec2 ray=(q-vec2(.94,.025))*vec2(1.13,1.42);
  float sun=exp(-3.45*dot(ray,ray));
  float depth=pow(max(0.,1.-q.y),1.35);
  float rolling=sin(dot(p,vec2(.009,.013))+seconds*.19)+
                .65*sin(dot(p,vec2(-.017,.007))-seconds*.27);
  vec3 water=mix(vec3(4.,42.,48.),vec3(10.,92.,94.),depth)/255.;
  water=mix(water,vec3(28.,142.,138.)/255.,sun);
  water*=1.+rolling*(.033+.042*sun);
  float reach=.11+.32*depth+.87*sun;
  water+=vec3(.083,.12,.068)*sun*sun*(.78+.22*rolling);
  float focus=max(0.,caustic-.085);
  vec3 light=vec3(.40,.81,.62)*focus+
             vec3(1.,.80,.45)*smoothstep(.11,.68,focus)*.45;
  float glint=dot(slope,vec2(.52,.85));
  vec3 rgb=water+reach*light+vec3(.51,.83,.68)*glint*(.63+sun);
  // Nelle interne la luce si rarefà in profondità e riaffiora in chiusura.
  if(immersion.x>=0.){
    float z=immersion.x;
    float warm=immersion.z, clearWater=immersion.w;
    float beam=.32+.68*sun;
    vec3 base=mix(water*.82,vec3(.007,.097,.127),z*.89);
    base+=beam*(warm*vec3(.28,.11,.015)+clearWater*vec3(.03,.13,.115));
    vec3 sparks=light*immersion.y*mix(.81,.23,z)*smoothstep(.0,.06+z*.24,focus);
    sparks+=vec3(.19,.34,.29)*glint;
    vec3 hue=mix(vec3(1.),vec3(1.7,.85,.39),warm);
    rgb=compressLight(base+sparks*hue*(.32+reach),vec3(.29,.375,.385));
    result=vec4(mix(vec3(.006,.055,.067),rgb,smoothstep(0.,.78,seconds)),1.);
    return;
  }
  // Il limite vale anche nei punti di massima concentrazione della luce.
  float small=max(shadow(screen,boxes[0],78.*unitSize),shadow(screen,boxes[1],98.*unitSize));
  small=max(small,shadow(screen,boxes[2],76.*unitSize));
  small=max(small,smoothstep(shore-52.,shore,screen.y));
  float title=0.;
  for(int i=3;i<7;i++)title=max(title,shadow(screen,boxes[i],81.*unitSize));
  vec3 quiet=water*.90+light*.32+vec3(.18,.29,.26)*glint;
  rgb=mix(rgb,compressLight(quiet,vec3(.34,.454,.45)),title);
  rgb=mix(rgb,compressLight(water*.9+light*.031,vec3(.15,.375,.385)),small);
  float arrival=smoothstep(0.,.94,seconds-.18*length(ray));
  rgb=mix(vec3(.006,.055,.067),rgb,arrival);
  result=vec4(rgb,1.);
}`;

function ocean(gl){
  function shader(type,src){
    const sh=gl.createShader(type);
    gl.shaderSource(sh,src);
    gl.compileShader(sh);
    if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS)){
      throw new Error(gl.getShaderInfoLog(sh)||'Compilazione shader fallita');
    }
    return sh;
  }
  function program(vertex,fragment,names){
    const id=gl.createProgram();
    for(const sh of [shader(gl.VERTEX_SHADER,vertex),shader(gl.FRAGMENT_SHADER,fragment)]){
      gl.attachShader(id,sh);gl.deleteShader(sh);
    }
    gl.linkProgram(id);
    if(!gl.getProgramParameter(id,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(id));
    const locations={id};
    for(const name of names.split(' '))locations[name]=gl.getUniformLocation(id,name);
    return locations;
  }
  const waves=program(quadVS,waveFS,'state impulse');
  const sun=program(sunVS,sunFS,'viewport unitSize grid swell[0] texels');
  const sea=program(quadVS,seaFS,'viewport unitSize seconds state lightMap boxes[0] shore immersion');
  const index=gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,index);
  const target=()=>({tex:gl.createTexture(),fb:gl.createFramebuffer()});
  let front=target(),back=target();
  const light=target();
  function allocate(buffer,w,h,isLight=false){
    buffer.w=w;buffer.h=h;
    gl.bindTexture(gl.TEXTURE_2D,buffer.tex);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,isLight?gl.LINEAR_MIPMAP_LINEAR:gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    if(isLight)gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
    else gl.texImage2D(gl.TEXTURE_2D,0,gl.RG16F,w,h,0,gl.RG,gl.HALF_FLOAT,null);
    gl.bindFramebuffer(gl.FRAMEBUFFER,buffer.fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,buffer.tex,0);
    if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw new Error('Texture non disponibile');
    gl.clear(gl.COLOR_BUFFER_BIT);
  }
  gl.disable(gl.DITHER);
  gl.blendFunc(gl.ONE,gl.ONE);
  gl.useProgram(sea.id);
  gl.uniform1i(sea.state,0);gl.uniform1i(sea.lightMap,1);
  gl.useProgram(waves.id);gl.uniform1i(waves.state,0);
  let width,height,count,unit,layout,stepRate,life=0,steps=0,drop=null;
  const spectrum=new Float32Array(80);
  const phases=[];
  for(let i=0;i<20;i++){
    const angle=i*2.39996323+.35*Math.sin(i*13.8);
    const k=2*Math.PI/(66+139*Math.pow((i*7%20)/19,1.45));
    spectrum.set([k*Math.cos(angle),k*Math.sin(angle),(.35-.11*(k/.095))/(k*k),0],4*i);
    phases.push((.21+k*3.1)*(i%3?-1:1));
  }

  function measure(seconds){
    const bounds=hero.getBoundingClientRect();
    const w=Math.round(bounds.width),h=Math.round(bounds.height);
    const mobile=w<=820||matchMedia('(pointer:coarse)').matches;
    const dpr=Math.min(devicePixelRatio||1,1.5,Math.sqrt(2350000/(w*h)));
    const cw=Math.round(w*dpr),ch=Math.round(h*dpr);
    if(w!==width||h!==height||canvas.width!==cw||canvas.height!==ch){
      width=w;height=h;
      canvas.width=cw;canvas.height=ch;
      unit=Math.max(.56,Math.min(w/1050,h/730,1.45));
      stepRate=mobile?90:120;
      const cell=mobile?Math.max(5.1,w/128,h/206):Math.max(6.5,w/288,h/190);
      gl.activeTexture(gl.TEXTURE0);
      for(const field of [front,back])allocate(field,Math.ceil(w/cell),Math.ceil(h/cell));
      const scale=mobile ? .84 : .72;
      allocate(light,Math.ceil(w*scale),Math.ceil(h*scale),true);
      const pad=Math.ceil(unit*96);
      const pitch=Math.max(3.55*unit,Math.sqrt((w+2*pad)*(h+2*pad)/(mobile?65000:120000)));
      const nx=Math.ceil((w+2*pad)/pitch),ny=Math.ceil((h+2*pad)/pitch);
      count=nx*ny*6;
      const indices=new Uint32Array(count);
      let offset=0;
      for(let y=0;y<ny;y++)for(let x=0;x<nx;x++){
        const a=y*(nx+1)+x, b=a+nx+1;
        indices[offset++]=a;indices[offset++]=a+1;indices[offset++]=b;
        indices[offset++]=b;indices[offset++]=a+1;indices[offset++]=b+1;
      }
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,indices,gl.STATIC_DRAW);
      gl.useProgram(sun.id);
      gl.uniform4f(sun.grid,nx+1,pad,(w+2*pad)/nx,(h+2*pad)/ny);
      gl.uniform2f(sun.texels,light.w/w,light.h/h);
      gl.uniform2f(sun.viewport,w,h);gl.uniform1f(sun.unitSize,unit);
      gl.useProgram(sea.id);
      gl.uniform2f(sea.viewport,w,h);gl.uniform1f(sea.unitSize,unit);
      // Ricostruisci l'onda iniziale solo per uno scatto o per il primo fotogramma.
      steps=(!layout||still)&&seconds<3?0:Math.max(1,Math.floor(seconds*stepRate));
      life=0;drop=null;
    }
    if(internal){layout=[];return}
    const local=r=>[r.left-bounds.left,r.top-bounds.top,r.right-bounds.left,r.bottom-bounds.top];
    layout=photos.map(el=>local(el.getBoundingClientRect()));
    const rect=sel=>local(document.querySelector(sel).getBoundingClientRect());
    const boxes=[rect('.logo'),rect(width<=820?'.menu-btn':'.menu'),rect('.sotto')];
    // Un rettangolo per riga effettiva, anche quando il font locale finisce di caricarsi.
    const lines=[];
    const walker=document.createTreeWalker(document.querySelector('h1'),NodeFilter.SHOW_TEXT);
    const range=document.createRange();
    while(walker.nextNode()){
      if(!walker.currentNode.textContent.trim())continue;
      range.selectNodeContents(walker.currentNode);
      for(const r of range.getClientRects()){
        if(!r.width)continue;
        const b=local(r), prior=lines.find(line=>Math.abs(line[1]-b[1])<4);
        if(prior){
          prior[0]=Math.min(prior[0],b[0]);prior[2]=Math.max(prior[2],b[2]);
          prior[3]=Math.max(prior[3],b[3]);
        }else lines.push(b);
      }
    }
    if(lines.length>4||!lines.length)boxes.push(rect('h1'));
    else boxes.push(...lines);
    while(boxes.length<7)boxes.push([-1000,-1000,-1000,-1000]);
    gl.useProgram(sea.id);
    gl.uniform4fv(sea['boxes[0]'],new Float32Array(boxes.flat()));
    gl.uniform1f(sea.shore,layout[0][3]-4);
  }

  function disturb(x,y,press){
    drop=[x,1-y,press?2.45:1.85,press ? .49 : .14];
  }
  function propagate(seconds){
    const until=Math.floor(seconds*stepRate);
    // Dopo una pausa lunga il campo torna a riposo senza rallentare la rivelazione.
    if(!still&&until-steps>stepRate*.4){
      steps=until-1;
      life=0;
      gl.bindFramebuffer(gl.FRAMEBUFFER,front.fb);
      gl.clear(gl.COLOR_BUFFER_BIT);
    }
    gl.useProgram(waves.id);
    gl.viewport(0,0,front.w,front.h);
    gl.activeTexture(gl.TEXTURE0);
    while(steps<until){
      if(steps===0)drop=[.5,.5,3.8,1.12];
      if(drop)life=3*stepRate;
      if(!life){steps=until;break}
      gl.bindFramebuffer(gl.FRAMEBUFFER,back.fb);
      gl.bindTexture(gl.TEXTURE_2D,front.tex);
      if(drop)gl.uniform4fv(waves.impulse,drop);
      else gl.uniform4f(waves.impulse,0,0,1,0);
      gl.drawArrays(gl.TRIANGLES,0,3);
      const prev=front;front=back;back=prev;
      steps++;life--;drop=null;
      if(!life)gl.clear(gl.COLOR_BUFFER_BIT);
    }
  }

  function draw(seconds){
    propagate(seconds);
    for(let i=0;i<20;i++)spectrum[i*4+3]=i*17.273+seconds*phases[i];
    gl.bindFramebuffer(gl.FRAMEBUFFER,light.fb);
    gl.viewport(0,0,light.w,light.h);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(sun.id);
    gl.uniform4fv(sun['swell[0]'],spectrum);
    gl.enable(gl.BLEND);
    gl.drawElementsInstanced(gl.TRIANGLES,count,gl.UNSIGNED_INT,0,2);
    gl.disable(gl.BLEND);
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    gl.viewport(0,0,canvas.width,canvas.height);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D,light.tex);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D,front.tex);
    gl.useProgram(sea.id);
    gl.uniform1f(sea.seconds,seconds);
    if(internal){
      for(let i=0;i<4;i++)seaNow[i]+=(seaTarget[i]-seaNow[i])*(still?1:.085);
      gl.uniform4fv(sea.immersion,seaNow);
    }else gl.uniform4f(sea.immersion,-1,0,0,0);
    gl.drawArrays(gl.TRIANGLES,0,3);
    if(internal)return;
    if(seconds<1.85){
      const feather=65*unit;
      const t=Math.max(0,(seconds-.12)/1.73);
      const radius=(.5*Math.hypot(width,height)+feather*2)*t-feather;
      photos.forEach((photo,i)=>{
        const x=width/2-layout[i][0],y=height/2-layout[i][1];
        const gradient='radial-gradient(circle at '+x+'px '+y+'px, black '+radius+'px, transparent '+(radius+feather)+'px)';
        photo.style.webkitMaskImage=gradient;
        photo.style.maskImage=gradient;
      });
    }else if(photos[0].style.maskImage||photos[0].style.webkitMaskImage)unmask();
  }
  return {draw,measure,disturb};
}

let surface=null,frame=0,last=null,elapsed=time,dirty=true,failed=false;
function unmask(){
  for(const photo of photos){
    photo.style.webkitMaskImage='';
    photo.style.maskImage='';
  }
}
function pause(){
  cancelAnimationFrame(frame);frame=0;last=null;
}
function fallback(error){
  pause();unmask();canvas.hidden=true;
  failed=true;
  if(error)console.warn('Superficie · fondo mare statico',error);
}
function tick(now){
  frame=0;
  if(document.hidden||reduce.matches||!surface||failed)return;
  try{
    if(!still&&last!==null)elapsed+=Math.max(0,now-last)*pace/1000;
    last=now;
    if(dirty){surface.measure(elapsed);dirty=false}
    surface.draw(elapsed);
    canvas.hidden=false;
    if(!still)frame=requestAnimationFrame(tick);
  }catch(error){fallback(error)}
}
function startOcean(){
  if(document.hidden||failed||reduce.matches||frame)return;
  try{
    if(!surface){
      const gl=canvas.getContext('webgl2',{alpha:false,antialias:false,depth:false,stencil:false,preserveDrawingBuffer:still});
      if(!gl||!(gl.getExtension('EXT_color_buffer_float')||gl.getExtension('EXT_color_buffer_half_float'))){fallback();return}
      surface=ocean(gl);
      // Lente d'acqua sulle foto spenta: deformava viso e occhi al passaggio (Luca 23/12 17:20).
    }
    dirty=true;
    tick(performance.now());
  }catch(error){fallback(error)}
}
function resize(){
  dirty=true;
  if(surface&&still&&!frame&&!document.hidden&&!reduce.matches&&!failed)frame=requestAnimationFrame(tick);
}
let lastX=-100,lastY=-100,lastEvent=-100;
function ripple(e){
  if(!surface||canvas.hidden||still||reduce.matches||document.hidden||menu.classList.contains('aperto'))return;
  const press=e.type==='pointerdown';
  if(!press&&(e.timeStamp-lastEvent<24||Math.hypot(e.clientX-lastX,e.clientY-lastY)<7))return;
  const box=hero.getBoundingClientRect();
  lastX=e.clientX;lastY=e.clientY;lastEvent=e.timeStamp;
  surface.disturb((lastX-box.left)/box.width,(lastY-box.top)/box.height,press);
}
if(!still){
  for(const event of ['pointermove','pointerdown'])(internal?document:hero).addEventListener(event,ripple,{passive:true});
}
document.addEventListener('visibilitychange',()=>{
  if(document.hidden)pause();
  else startOcean();
});
reduce.addEventListener('change',()=>{
  if(reduce.matches){
    pause();unmask();canvas.hidden=true;video?.pause();resumeVideo=false;
  }else startOcean();
});
canvas.addEventListener('webglcontextlost',event=>{
  event.preventDefault();surface=null;fallback();
});
canvas.addEventListener('webglcontextrestored',()=>{
  failed=false;startOcean();
});
window.addEventListener('resize',resize);
if('ResizeObserver' in window){
  const observer=new ResizeObserver(resize);
  for(const el of [hero,document.querySelector('.tit'),...photos])if(el)observer.observe(el);
}
if(document.fonts)document.fonts.ready.then(resize);
startOcean();

})();
