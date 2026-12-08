CSS = r"""
:root{--h:230;--rad:22px}
html[data-theme=dark]{color-scheme:dark;--bg1:#080c1c;--bg2:#121a3a;--ink:#eef2ff;--mut:#9eabcb;--glass:rgba(255,255,255,.065);--glass2:rgba(255,255,255,.12);--bd:rgba(255,255,255,.15);--sh:0 14px 44px rgba(0,0,0,.4);--inp:rgba(255,255,255,.07);--row:rgba(255,255,255,.045);--ok:#3ddc97;--warn:#ffc857;--bad:#ff6b7a;--b1:#5b7cff;--b2:#b04cff;--b3:#14d6c4}
html[data-theme=light]{color-scheme:light;--bg1:#dfe7ff;--bg2:#f6ecff;--ink:#1a2142;--mut:#59658a;--glass:rgba(255,255,255,.55);--glass2:rgba(255,255,255,.85);--bd:rgba(255,255,255,.95);--sh:0 14px 44px rgba(70,90,180,.2);--inp:rgba(255,255,255,.75);--row:rgba(255,255,255,.45);--ok:#0e9f66;--warn:#c27c00;--bad:#d62f45;--b1:#4a6bff;--b2:#a23cf0;--b3:#00b3a4}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;min-height:100vh;font-family:"Segoe UI",Tahoma,"Noto Sans Arabic",Arial,sans-serif;font-size:14px;color:var(--ink);background:linear-gradient(135deg,var(--bg1),var(--bg2));background-attachment:fixed;overflow-x:hidden}
.blobs{position:fixed;inset:0;z-index:-1;overflow:hidden;pointer-events:none}
.blobs i{position:absolute;border-radius:50%;filter:blur(90px);opacity:.5;animation:fl 22s ease-in-out infinite}
.blobs i:nth-child(1){width:46vw;height:46vw;background:var(--b1);top:-14vw;right:-10vw}
.blobs i:nth-child(2){width:40vw;height:40vw;background:var(--b2);bottom:-16vw;left:-8vw;animation-delay:-7s}
.blobs i:nth-child(3){width:30vw;height:30vw;background:var(--b3);top:38%;left:34%;opacity:.28;animation-delay:-13s}
@keyframes fl{0%,100%{transform:translate(0,0) scale(1)}50%{transform:translate(4vw,3vw) scale(1.12)}}
.ic{width:1.15em;height:1.15em;flex:none;vertical-align:-.2em}
a{color:inherit;text-decoration:none}
.glass,.card,.box{background:var(--glass);-webkit-backdrop-filter:blur(22px) saturate(170%);backdrop-filter:blur(22px) saturate(170%);border:1px solid var(--bd);border-radius:var(--rad);box-shadow:var(--sh),inset 0 1px 0 rgba(255,255,255,.2)}
.card,.box{padding:18px}
/* ---------- الهيكل ---------- */
.shell{display:flex;min-height:100vh}
.rail{position:fixed;inset-block:14px;inset-inline-start:14px;width:72px;z-index:30;display:flex;flex-direction:column;align-items:center;gap:10px;padding:14px 8px;border-radius:26px}
.rail a{width:50px;height:50px;border-radius:16px;display:grid;place-items:center;color:var(--ink);text-decoration:none;position:relative;transition:.2s;font-size:22px}
.rail a:hover{background:var(--glass2);transform:translateY(-2px)}
.rail a.on{background:linear-gradient(145deg,hsl(var(--h) 90% 65%/.95),hsl(calc(var(--h) + 40) 85% 55%/.9));color:#fff;box-shadow:0 8px 22px hsl(var(--h) 90% 50%/.5)}
.rail a span{position:absolute;inset-inline-start:62px;background:var(--glass2);backdrop-filter:blur(14px);padding:5px 10px;border-radius:10px;white-space:nowrap;font-size:12px;opacity:0;pointer-events:none;transition:.15s;border:1px solid var(--bd)}
.rail a:hover span{opacity:1}.rail .sp{flex:1}
.wrap{flex:1;min-width:0;padding:18px 18px 40px;margin-inline-start:100px}
.top{display:flex;align-items:center;gap:10px;padding:10px 14px;margin-bottom:20px;border-radius:20px;flex-wrap:wrap}
.top .crumb{display:flex;align-items:center;gap:8px;font-weight:600}.top .crumb small{color:var(--mut);font-weight:400}
.top .sp{flex:1}.chip{display:inline-flex;align-items:center;gap:6px;padding:7px 12px;border-radius:14px;background:var(--glass2);border:1px solid var(--bd);font-size:13px;text-decoration:none;color:var(--ink);cursor:pointer;font-family:inherit}
.chip:hover{filter:brightness(1.15)}#clock{font-variant-numeric:tabular-nums;direction:ltr}
main{max-width:1500px;margin:auto}
.ph{display:flex;align-items:center;gap:12px;margin:0 0 16px;flex-wrap:wrap}.ph h1{margin:0;font-size:24px;display:flex;align-items:center;gap:10px}.ph .sp{flex:1}
h2{margin:0 0 12px;font-size:16px;display:flex;align-items:center;gap:8px}
/* ---------- البلاطات الزجاجية ---------- */
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(128px,1fr));gap:14px}
.tile{display:flex;flex-direction:column;align-items:center;text-align:center;gap:8px;padding:16px 8px 14px;border-radius:22px;text-decoration:none;color:var(--ink);background:var(--glass);border:1px solid var(--bd);backdrop-filter:blur(16px);transition:.22s;position:relative}
.tile:hover{transform:translateY(-5px) scale(1.02);background:var(--glass2);box-shadow:0 18px 40px hsl(var(--h) 80% 40%/.35)}
.tile .ico,.gh .ico{width:66px;height:66px;border-radius:21px;display:grid;place-items:center;color:#fff;font-size:31px;background:linear-gradient(145deg,hsl(var(--h) 92% 68%),hsl(calc(var(--h) + 45) 85% 52%));box-shadow:0 10px 24px hsl(var(--h) 90% 45%/.5),inset 0 1px 0 rgba(255,255,255,.55),inset 0 -6px 12px hsl(var(--h) 90% 30%/.25)}
.tile b{font-size:14px}.tile small{color:var(--mut);font-size:11.5px;line-height:1.35;min-height:1.35em}
.tile .bd{position:absolute;top:8px;inset-inline-end:8px;background:var(--bad);color:#fff;border-radius:10px;font-size:11px;padding:1px 7px}
.groups{align-items:start;display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:18px}
.grp{padding:18px;border-radius:28px;position:relative;overflow:hidden}
.grp.hr{grid-column:1/-1;border-color:hsl(var(--h) 90% 70%/.55);background:linear-gradient(135deg,hsl(var(--h) 90% 60%/.16),var(--glass));box-shadow:0 0 0 1px hsl(var(--h) 90% 70%/.25),var(--sh),0 0 60px hsl(var(--h) 90% 55%/.2)}
.gh{display:flex;align-items:center;gap:14px;margin-bottom:16px}.gh .ico{width:56px;height:56px;font-size:27px;border-radius:18px}
.gh h2{margin:0;font-size:19px}.gh small{color:var(--mut);display:block;margin-top:2px}.gh a.more{margin-inline-start:auto}
.hr .gh .ico{width:70px;height:70px;font-size:34px}.hr .gh h2{font-size:23px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin-bottom:18px}
.stat{padding:16px 18px;border-radius:22px;display:flex;align-items:center;gap:14px}.stat .ico{width:46px;height:46px;border-radius:15px;font-size:22px;display:grid;place-items:center;color:#fff;background:linear-gradient(145deg,hsl(var(--h) 92% 66%),hsl(calc(var(--h) + 45) 85% 50%))}
.stat b{display:block;font-size:26px;line-height:1}.stat span{color:var(--mut);font-size:12.5px}
.hello{display:flex;align-items:center;gap:14px;margin-bottom:18px;flex-wrap:wrap}.hello h1{margin:0;font-size:26px}.hello p{margin:2px 0 0;color:var(--mut)}
/* ---------- نماذج وجداول ---------- */
.row{display:grid;grid-template-columns:1fr 1fr;gap:16px}.row3{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px}
table{width:100%;border-collapse:separate;border-spacing:0 6px}
th,td{padding:10px 12px;text-align:right;white-space:nowrap;vertical-align:middle}
th{color:var(--mut);font-weight:600;font-size:12px;letter-spacing:.2px}
td{background:var(--row)}td:first-child{border-radius:0 14px 14px 0}td:last-child{border-radius:14px 0 0 14px}tr:hover td{background:var(--glass2)}
.scroll{overflow-x:auto;border-radius:20px;padding:4px 10px;background:var(--glass);border:1px solid var(--bd);backdrop-filter:blur(18px)}
input,select,textarea{font:inherit;color:var(--ink);padding:9px 12px;border:1px solid var(--bd);border-radius:13px;background:var(--inp);outline:none;transition:.15s;min-width:0}
input:focus,select:focus,textarea:focus{border-color:hsl(var(--h) 90% 65%);box-shadow:0 0 0 3px hsl(var(--h) 90% 65%/.25)}
option{color:#111}input[type=checkbox]{accent-color:hsl(var(--h) 90% 60%);width:17px;height:17px;padding:0}
button,.btn{font:inherit;display:inline-flex;align-items:center;gap:7px;padding:9px 16px;border:0;border-radius:13px;color:#fff;cursor:pointer;text-decoration:none;background:linear-gradient(135deg,var(--b1),var(--b2));box-shadow:0 8px 20px rgba(91,124,255,.35);transition:.18s}
button:hover,.btn:hover{transform:translateY(-1px);filter:brightness(1.1)}button:disabled{opacity:.5}
button.g,.btn.g{background:var(--glass2);color:var(--ink);box-shadow:none;border:1px solid var(--bd)}button.r,.btn.r{background:linear-gradient(135deg,#ff5d73,#d62f45);box-shadow:0 8px 20px rgba(214,47,69,.35)}
button.ok,.btn.okb{color:#fff;background:linear-gradient(135deg,#25c585,#0e9f66);box-shadow:0 8px 20px rgba(14,159,102,.35)}.btn.sm,button.sm{padding:5px 11px;font-size:12.5px;border-radius:10px}
.bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:14px}
.form{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:14px}.form label{display:flex;flex-direction:column;gap:5px;color:var(--mut);font-size:12px}
.chk{flex-direction:row!important;align-items:center;gap:8px!important;color:var(--ink)!important;font-size:13.5px!important}
.msg{padding:12px 16px;border-radius:16px;margin-bottom:12px;background:rgba(91,124,255,.2);border:1px solid rgba(91,124,255,.4)}.msg.error{background:rgba(255,107,122,.18);border-color:rgba(255,107,122,.45)}.msg.ok{background:rgba(61,220,151,.16);border-color:rgba(61,220,151,.4)}
.ok{color:var(--ok)}.warn{color:var(--warn)}.bad{color:var(--bad)}.off,.mut{color:var(--mut)}small{color:var(--mut)}
.badge{display:inline-flex;align-items:center;gap:5px;padding:3px 10px;border-radius:20px;font-size:12px;background:var(--glass2);border:1px solid var(--bd)}.badge.ok{background:rgba(61,220,151,.15)}.badge.warn{background:rgba(255,200,87,.16)}.badge.bad{background:rgba(255,107,122,.16)}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:var(--mut);margin-inline-start:6px}.dot.connected{background:var(--ok);box-shadow:0 0 10px var(--ok)}.dot.error{background:var(--bad)}.dot.connecting{background:var(--warn)}
#live{list-style:none;margin:0;padding:0;max-height:340px;overflow:auto}#live li{padding:9px 12px;margin-bottom:6px;border-radius:14px;background:var(--row);display:flex;justify-content:space-between;gap:8px;animation:pop .4s}
@keyframes pop{from{opacity:0;transform:translateY(-8px)}}
.step{padding:7px 0;border-bottom:1px dashed var(--bd)}.mid{font-size:22px;font-weight:700;direction:ltr;user-select:all;margin:10px 0;letter-spacing:1px;word-break:break-all}
.perms{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:8px;margin:10px 0}
.auth{display:flex;gap:6px;flex-wrap:wrap}.auth i{display:inline-grid;place-items:center;width:28px;height:28px;border-radius:9px;background:var(--glass2);border:1px solid var(--bd);font-size:15px;font-style:normal}
.switch{display:flex;align-items:center;gap:14px;flex-wrap:wrap}.switch .state{font-size:18px;font-weight:700}
.center{max-width:560px;margin:7vh auto;text-align:center;padding:30px}.center .logo{width:84px;height:84px;margin:0 auto 14px;font-size:40px;border-radius:26px;display:grid;place-items:center;color:#fff;background:linear-gradient(145deg,var(--b1),var(--b2));box-shadow:0 16px 40px rgba(91,124,255,.5),inset 0 1px 0 rgba(255,255,255,.5)}
.center .form{text-align:right}.center h1{margin:0 0 6px}
.brandplate{background:#fff;border-radius:22px;padding:12px 18px;margin:0 auto 16px;max-width:340px;box-shadow:0 14px 40px rgba(0,0,0,.35)}.brandplate img{width:100%;display:block}
.railogo{width:46px;height:46px;border-radius:14px;margin-bottom:4px}
.foot{display:flex;align-items:center;justify-content:center;gap:10px;margin-top:30px;color:var(--mut);font-size:12.5px}.foot img{width:24px;height:24px;border-radius:7px}
.chips{display:flex;gap:8px;flex-wrap:wrap}.kv{display:grid;grid-template-columns:auto 1fr;gap:8px 18px}.kv dt{color:var(--mut)}.kv dd{margin:0}
@media(max-width:900px){.row{grid-template-columns:1fr}.groups{grid-template-columns:1fr}.wrap{margin-inline-start:0;padding-bottom:100px}
.rail{inset-block:auto 10px;inset-inline:10px;width:auto;flex-direction:row;justify-content:space-around;padding:8px;border-radius:22px}.rail .sp{display:none}.rail a span{display:none}}
@media print{.rail,.top,.blobs{display:none}.wrap{margin:0}body{background:#fff;color:#000}}
"""
JS = r"""
(function(){
var csrf=(document.querySelector('meta[name=csrf]')||{}).content||'';
function post(url){return fetch(url,{method:'POST',headers:{'X-CSRF':csrf}}).then(function(r){return r.json()});}
document.addEventListener('submit',function(e){var f=e.target;var c=f.getAttribute('data-confirm');if(c&&!confirm(c)){e.preventDefault();return;}
 var b=f.querySelector('button[data-busy]');if(b){setTimeout(function(){b.disabled=true;b.textContent=b.getAttribute('data-busy');},0);}});
document.addEventListener('click',function(e){
 var tg=e.target.closest('[data-theme-toggle]');if(tg){var n=document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark';document.documentElement.setAttribute('data-theme',n);try{localStorage.setItem('zk-theme',n);}catch(x){}return;}
 var t=e.target.closest('[data-copy]');if(t){try{navigator.clipboard.writeText(t.getAttribute('data-copy'));}catch(x){}t.textContent='تم النسخ ✓';return;}
 var b=e.target.closest('.js-test');if(b){var box=document.getElementById('res-'+b.getAttribute('data-id'));box.textContent='جاري الفحص...';b.disabled=true;
  post('/devices/'+b.getAttribute('data-id')+'/test').then(function(j){box.textContent='';(j.steps||[]).forEach(function(s){
   var d=document.createElement('div');d.className='step';var m=document.createElement('b');m.className=s.ok?'ok':'bad';m.textContent=(s.ok?'✓ ':'✗ ')+s.name+(s.ms!==null&&s.ms!==undefined?' ('+s.ms+' ms)':'')+': ';
   d.appendChild(m);d.appendChild(document.createTextNode(s.msg));box.appendChild(d);});
   if(j.error){box.textContent=j.error;}}).catch(function(){box.textContent='فشل الفحص';}).then(function(){b.disabled=false;});}
});
setTimeout(function(){document.querySelectorAll('.msg').forEach(function(m){m.style.display='none'})},10000);
var ck=document.getElementById('clock');if(ck){var tick0=function(){var d=new Date();ck.textContent=d.toLocaleTimeString('en-GB');};tick0();setInterval(tick0,1000);}
var live=document.getElementById('live');
if(live){var since=0,first=true;
 function render(p,top){var li=document.createElement('li');var a=document.createElement('span');a.textContent=p.name+' ('+p.code+')';var b=document.createElement('span');b.className='mut';b.textContent=p.method+' · '+p.time+' · '+p.device;li.appendChild(a);li.appendChild(b);
  if(top&&live.firstChild)live.insertBefore(li,live.firstChild);else live.appendChild(li);}
 function tick(){fetch('/api/live?since='+since).then(function(r){return r.json()}).then(function(j){
  if(first){j.punches.forEach(function(p){render(p,false)});first=false;}else{j.punches.slice().reverse().forEach(function(p){render(p,true)});}
  since=j.max;var d=document.getElementById('devs');if(d){d.textContent='';j.devices.forEach(function(x){var r=document.createElement('div');r.className='step';
   var s=document.createElement('span');s.className='dot '+x.state;r.appendChild(s);r.appendChild(document.createTextNode(' '+x.name+' — '+x.msg));d.appendChild(r);});}
  }).catch(function(){});}
 tick();setInterval(tick,2500);}
})();
"""
THEME_JS = r"""(function(){var t='dark';try{t=localStorage.getItem('zk-theme')||document.documentElement.getAttribute('data-theme')||'dark';}catch(x){}document.documentElement.setAttribute('data-theme',t);})();"""
