/* Real Travel 64 — seasonal decoration, no dependencies. */
(function(){
'use strict';
const ID='rt64-holiday-2026';
if(document.getElementById(ID))return;
const config={enabled:true, end:'2027-01-15T00:00:00+03:00',snow:true,hat:true};
if(!config.enabled||Date.now()>=Date.parse(config.end))return;
function init(){
if(document.getElementById(ID))return;
const root=document.createElement('div');root.id=ID;root.setAttribute('aria-hidden','true');
Object.assign(root.style,{position:'fixed',inset:'0',pointerEvents:'none',zIndex:'9990',overflow:'hidden'});
const shadow=root.attachShadow({mode:'open'});
shadow.innerHTML=`<style>
:host{pointer-events:none!important}*{box-sizing:border-box;pointer-events:none!important}
canvas{position:absolute;inset:0;width:100%;height:100%}.garland{position:absolute;top:0;left:0;width:100%;height:34px;background-repeat:repeat-x;background-size:240px 34px}.lights{position:absolute;top:0;left:0;width:100%;height:32px;display:flex;justify-content:space-around;overflow:hidden}.bulb{flex:none;width:7px;height:10px;border-radius:60%;margin-top:17px;background:var(--c);box-shadow:0 0 8px var(--c);animation:glow 2.4s ease-in-out infinite alternate;animation-delay:var(--d)}@keyframes glow{from{opacity:.45}to{opacity:1}}.hat{position:absolute;width:34px;height:29px;transform:rotate(-18deg)}@media(max-width:600px){.garland{height:23px;background-size:170px 23px}.bulb{width:5px;height:7px;margin-top:11px}.hat{width:25px;height:22px}}@media(prefers-reduced-motion:reduce){.bulb{animation:none}canvas{display:none}}
</style><div class="garland"></div><div class="lights"></div><canvas></canvas>`;
const garland=shadow.querySelector('.garland');
let branches='';for(let x=0;x<240;x+=12){for(let j=0;j<7;j++){const a=j*3;branches+=`<path d="M${x} 3 Q${x-10+a} ${10+j} ${x-21+a} ${21+j%4}" stroke="${['#174b35','#276548','#397c51'][j%3]}" stroke-width="2.4" fill="none" stroke-linecap="round"/><path d="M${x} 3 Q${x+10-a} ${10+j} ${x+21-a} ${21+j%4}" stroke="${['#123f30','#286749','#4b8b59'][j%3]}" stroke-width="2" fill="none" stroke-linecap="round"/>`;}}
const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="240" height="34" viewBox="0 0 240 34"><path d="M0 4 Q60 12 120 4 T240 4" fill="none" stroke="#174b35" stroke-width="7"/>${branches}</svg>`;
garland.style.backgroundImage='url("data:image/svg+xml,'+encodeURIComponent(svg)+'")';
const lights=shadow.querySelector('.lights');const colors=['#ffd47b','#ff7770','#7dd9ff','#a8f3a4'];
function bulbs(){lights.replaceChildren();for(let i=0;i<Math.max(8,Math.ceil(innerWidth/42));i++){const b=document.createElement('i');b.className='bulb';b.style.setProperty('--c',colors[i%4]);b.style.setProperty('--d',-(i%7)*.34+'s');lights.append(b);}}
document.body.append(root);bulbs();
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
const canvas=shadow.querySelector('canvas'),ctx=canvas.getContext('2d');let flakes=[],w=0,h=0,raf=0,last=0;
function resize(){w=innerWidth;h=innerHeight;const d=Math.min(devicePixelRatio||1,2);canvas.width=w*d;canvas.height=h*d;if(ctx)ctx.setTransform(d,0,0,d,0,0);flakes=Array.from({length:w<600?18:40},()=>({x:Math.random()*w,y:Math.random()*h,r:1+Math.random()*2,v:12+Math.random()*22,p:Math.random()*6.28}));bulbs();positionHat();}
function frame(t){raf=0;if(!root.isConnected||document.hidden||reduced.matches||!config.snow||!ctx)return;const dt=Math.min((t-(last||t))/1000,.05);last=t;ctx.clearRect(0,0,w,h);for(const f of flakes){f.y+=f.v*dt;f.x+=Math.sin(t/1800+f.p)*9*dt;if(f.y>h+5){f.y=-5;f.x=Math.random()*w;}ctx.beginPath();ctx.arc(f.x,f.y,f.r,0,Math.PI*2);ctx.fillStyle='rgba(255,255,255,.82)';ctx.shadowColor='rgba(60,100,110,.45)';ctx.shadowBlur=3;ctx.fill();}raf=requestAnimationFrame(frame);}
function sync(){if(raf)cancelAnimationFrame(raf);raf=0;last=0;if(ctx)ctx.clearRect(0,0,w,h);if(config.snow&&!document.hidden&&!reduced.matches&&ctx)raf=requestAnimationFrame(frame);}
let hat=null;function positionHat(){if(!config.hat)return;const logo=document.querySelector('.trvtmpl-header a[href="/"] img, .trvtmpl-header img[class*="logo"], header img[class*="logo"], header a[href="/"] img');if(!logo||!logo.getBoundingClientRect().width){if(hat)hat.hidden=true;return;}const r=logo.getBoundingClientRect();if(!hat){hat=document.createElement('div');hat.className='hat';hat.innerHTML='<svg viewBox="0 0 48 40"><path d="M5 30 Q9 4 25 4 Q37 4 42 21 L33 19 L30 31Z" fill="#bd2939"/><rect x="3" y="27" width="32" height="9" rx="4" fill="#fff"/><circle cx="42" cy="22" r="6" fill="#fff"/></svg>';shadow.append(hat);}hat.hidden=r.bottom<0||r.top>h;hat.style.left=Math.max(0,r.left-3)+'px';hat.style.top=Math.max(0,r.top-8)+'px';}
resize();sync();window.addEventListener('resize',resize,{passive:true});window.addEventListener('scroll',positionHat,{passive:true});window.addEventListener('load',positionHat,{once:true});document.addEventListener('visibilitychange',sync);reduced.addEventListener('change',sync);
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
