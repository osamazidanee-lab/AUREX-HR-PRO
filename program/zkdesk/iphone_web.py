# -*- coding: utf-8 -*-
"""100.54.0: واجهة تطبيق المدير على الآيفون (Safari) — صفحة واحدة بملفات منفصلة (بدون أي سكربت أو تنسيق داخل الصفحة،
فسياسة الأمان CSP بتمنع أي كود مزروع). التصميم المعتمد: رأس كحلي، بطاقات بيضاء، وشريط أزرار سفلي."""
import json

from .iphone_icons import ICON_180, ICON_512

HTML = """<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"><meta name="apple-mobile-web-app-title" content="AUREX HR">
<meta name="theme-color" content="#0B1B3A"><meta name="format-detection" content="telephone=no">
<link rel="apple-touch-icon" href="/icon-180.png"><link rel="manifest" href="/manifest.webmanifest">
<link rel="stylesheet" href="/app.css"><title>AUREX HR</title></head>
<body><div id="app"><div class="splash"><div class="logo">A</div></div></div><div id="toast" class="toast"></div>
<script src="/app.js"></script></body></html>"""

CSS = r"""
*{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent}
html,body{height:100%;background:#F4F7FC}
body{font-family:-apple-system,"SF Arabic","Geeza Pro",system-ui,sans-serif;color:#0F172A;direction:rtl;-webkit-text-size-adjust:100%;overscroll-behavior-y:none}
button,input,select{font:inherit;color:inherit}
.splash{height:100vh;display:flex;align-items:center;justify-content:center;background:#0B1B3A}
.logo{width:84px;height:84px;border-radius:24px;background:linear-gradient(150deg,#F3D98A,#D9B14F);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:40px;color:#0B1B3A;box-shadow:0 10px 24px rgba(0,0,0,.25)}
.auth{min-height:100vh;background:linear-gradient(180deg,#0F2A5F 0%,#0B1B3A 44%,#F4F7FC 44.1%);padding:calc(env(safe-area-inset-top) + 40px) 22px 30px}
.brand{text-align:center;color:#fff}.brand .logo{margin:0 auto 12px}.brand h1{font-size:24px;font-weight:800}.brand p{font-size:15px;opacity:.85}
.panel{background:#fff;border-radius:24px;padding:22px 18px;margin-top:34px;box-shadow:0 14px 34px rgba(15,23,42,.14)}
.panel h2{font-size:19px;font-weight:800;color:#0B1B3A}.panel .muted{margin-top:2px}
.muted{font-size:13px;color:#64748B;line-height:1.6}
.field{display:block;width:100%;height:52px;border:1.5px solid #CBD5E1;border-radius:14px;background:#fff;padding:0 14px;font-size:16px;margin-top:12px;outline:0}
.field:focus{border:2px solid #2563EB}
.btn{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;height:52px;border:0;border-radius:14px;font-weight:800;font-size:16.5px;margin-top:16px}
.primary{background:#2563EB;color:#fff;box-shadow:0 8px 18px rgba(37,99,235,.28)}.primary:active{background:#1D4ED8}
.ghost{background:#EEF2FF;color:#1E3A8A}.danger{background:#fff;color:#B91C1C;border:1.5px solid #FCA5A5}
.btn[disabled]{opacity:.55}
.secure{display:flex;align-items:center;justify-content:center;gap:6px;margin-top:14px;font-size:12.5px;color:#15803D;font-weight:700}
.big-ico{width:78px;height:78px;border-radius:24px;margin:4px auto 12px;display:flex;align-items:center;justify-content:center;background:#EEF2FF;color:#1D4ED8}
.center{text-align:center}
.steps{margin-top:14px;counter-reset:s}.steps li{list-style:none;display:flex;gap:10px;align-items:flex-start;padding:9px 0;border-top:1px solid #F1F5F9;font-size:14.5px;line-height:1.5}
.steps li:first-child{border-top:0}.steps li:before{counter-increment:s;content:counter(s);flex:none;width:24px;height:24px;border-radius:12px;background:#2563EB;color:#fff;font-size:13px;font-weight:800;display:flex;align-items:center;justify-content:center}
.shell{min-height:100vh;padding-bottom:calc(86px + env(safe-area-inset-bottom))}
.top{background:linear-gradient(160deg,#0F2A5F,#0B1B3A);color:#fff;padding:calc(env(safe-area-inset-top) + 12px) 20px 20px;border-radius:0 0 28px 28px}
.hdr{display:flex;justify-content:space-between;align-items:center}.t1{font-size:14px;opacity:.8}.t2{font-size:23px;font-weight:800}
.sub2{font-size:12.5px;opacity:.75;margin-top:4px}
.icb{width:42px;height:42px;border-radius:14px;background:rgba(255,255,255,.12);display:flex;align-items:center;justify-content:center;border:0;color:#fff;position:relative}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:16px}
.st{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.14);border-radius:16px;padding:9px 4px 7px;text-align:center}
.st b{display:block;font-size:22px;font-weight:800;line-height:1.2}.st span{font-size:12px;opacity:.85}
.c-or{color:#FDBA74}.c-rd{color:#FCA5A5}.c-bl{color:#93C5FD}
.page{padding:0 16px}
.ptitle{padding:calc(env(safe-area-inset-top) + 14px) 20px 10px;display:flex;justify-content:space-between;align-items:center}
.ptitle b{font-size:28px;font-weight:800;color:#0B1B3A}
.back{display:flex;align-items:center;gap:4px;color:#2563EB;font-size:16px;font-weight:700;background:none;border:0;padding:calc(env(safe-area-inset-top) + 14px) 16px 4px}
.card{background:#fff;border:1px solid #E2E8F0;border-radius:20px;padding:14px;margin-top:14px;box-shadow:0 2px 8px rgba(15,23,42,.04)}
.ch{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px}.ch b{font-size:16px;font-weight:800;color:#0B1B3A}
.ch a,.link{font-size:13px;color:#2563EB;font-weight:700;background:none;border:0}
.li{display:flex;align-items:center;gap:11px;padding:9px 0;border-top:1px solid #F1F5F9}.li:first-of-type{border-top:0}
button.li{width:100%;background:none;border-left:0;border-right:0;border-bottom:0;text-align:right}
.av{width:40px;height:40px;border-radius:13px;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:800;font-size:15px;flex:none}
.nm{flex:1;min-width:0}.nm b{display:block;font-size:15px;font-weight:700;line-height:1.35;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.nm span{font-size:12.5px;color:#64748B;display:block}
.pill{font-size:12px;font-weight:700;padding:3px 10px;border-radius:20px;white-space:nowrap}
.g{background:#DCFCE7;color:#15803D}.o{background:#FFEDD5;color:#C2410C}.r{background:#FEE2E2;color:#B91C1C}.b{background:#DBEAFE;color:#1D4ED8}.y{background:#FEF3C7;color:#A16207}.s{background:#F1F5F9;color:#475569}
.alert{display:flex;gap:10px;align-items:center;background:#FFFBEB;border-color:#FDE68A}
.tabs{position:fixed;left:0;right:0;bottom:0;background:rgba(255,255,255,.97);-webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px);border-top:1px solid #E2E8F0;display:flex;justify-content:space-around;padding:7px 4px calc(6px + env(safe-area-inset-bottom));z-index:5}
.tab{display:flex;flex-direction:column;align-items:center;gap:2px;font-size:11px;font-weight:700;color:#94A3B8;background:none;border:0;width:68px;position:relative}
.tab.on{color:#1D4ED8}
.dot{position:absolute;top:-3px;left:12px;min-width:18px;height:18px;border-radius:9px;background:#EF4444;color:#fff;font-size:11px;font-weight:800;display:flex;align-items:center;justify-content:center;padding:0 4px;border:2px solid #fff}
.icb .dot{top:4px;left:4px;border-color:#0B1B3A}
.seg{display:flex;background:#E8EDF5;border-radius:13px;padding:3px;margin:0 16px;overflow-x:auto}
.seg button{flex:1;white-space:nowrap;font-size:13px;font-weight:700;color:#475569;padding:7px 8px;border-radius:10px;border:0;background:none}
.seg .on{background:#fff;color:#0B1B3A;box-shadow:0 1px 4px rgba(15,23,42,.12)}
.meta{font-size:13.5px;color:#475569;margin:8px 0 10px;line-height:1.65}
.btns{display:flex;gap:8px}.btns .btn{margin-top:0;height:44px;font-size:15px}
.ok{background:#16A34A;color:#fff}
.search{display:flex;align-items:center;gap:8px;height:44px;border-radius:13px;background:#E8EDF5;padding:0 12px;margin:0 16px;color:#64748B}
.search input{flex:1;border:0;background:none;font-size:16px;outline:0}
.kv{display:flex;justify-content:space-between;gap:10px;font-size:14px;padding:8px 0;border-top:1px solid #F1F5F9}.kv:first-of-type{border-top:0}
.kv span{color:#64748B}.kv b{font-weight:700;text-align:left}
.bar{height:8px;border-radius:4px;background:#E2E8F0;overflow:hidden;margin-top:6px}.bar i{display:block;height:100%;background:linear-gradient(90deg,#2563EB,#60A5FA);border-radius:4px}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:14px}
.gi{background:#fff;border:1px solid #E2E8F0;border-radius:18px;padding:12px 4px 10px;display:flex;flex-direction:column;align-items:center;gap:7px;font-size:13px;font-weight:700;color:#0F172A;position:relative}
.gt{width:46px;height:46px;border-radius:14px;display:flex;align-items:center;justify-content:center;color:#fff}
.empty{text-align:center;color:#94A3B8;font-size:14px;padding:26px 10px}
.ehead{text-align:center;padding:18px 14px}.ehead .av{width:76px;height:76px;border-radius:24px;font-size:30px;margin:0 auto 8px}
.ehead h3{font-size:20px;font-weight:800}.chips{display:flex;gap:8px;justify-content:center;margin-top:10px;flex-wrap:wrap}
.month{display:flex;align-items:center;justify-content:space-between;margin:2px 16px 0;background:#fff;border:1px solid #E2E8F0;border-radius:14px;padding:6px}
.month b{font-size:15px}.month button{width:38px;height:34px;border-radius:10px;border:0;background:#F1F5F9;color:#1E3A8A}
.tbl{width:100%;border-collapse:collapse;font-size:13px}.tbl th{color:#64748B;font-weight:700;text-align:right;padding:6px 4px;border-bottom:1px solid #E2E8F0}
.tbl td{padding:8px 4px;border-bottom:1px solid #F1F5F9}.tbl td.n,.tbl th.n{text-align:center;font-variant-numeric:tabular-nums}
.toast{position:fixed;left:16px;right:16px;bottom:calc(96px + env(safe-area-inset-bottom));background:#0F172A;color:#fff;border-radius:14px;padding:12px 14px;font-size:14px;font-weight:700;text-align:center;opacity:0;transform:translateY(10px);transition:all .25s;pointer-events:none;z-index:9}
.toast.show{opacity:1;transform:none}
.spin{width:22px;height:22px;border:3px solid #CBD5E1;border-top-color:#2563EB;border-radius:50%;animation:sp 0.8s linear infinite;margin:30px auto}
@keyframes sp{to{transform:rotate(360deg)}}
.sw{width:50px;height:30px;border-radius:15px;background:#CBD5E1;border:0;position:relative;flex:none}.sw:after{content:"";position:absolute;top:3px;right:3px;width:24px;height:24px;border-radius:12px;background:#fff;transition:all .2s}
.sw.on{background:#16A34A}.sw.on:after{right:23px}
.bg1{background:linear-gradient(150deg,#3B82F6,#1D4ED8)}.bg2{background:linear-gradient(150deg,#14B8A6,#0D9488)}.bg3{background:linear-gradient(150deg,#A78BFA,#7C3AED)}
.bg4{background:linear-gradient(150deg,#FB923C,#EA580C)}.bg5{background:linear-gradient(150deg,#F472B6,#DB2777)}.bg6{background:linear-gradient(150deg,#34D399,#059669)}
.bg7{background:linear-gradient(150deg,#FACC15,#CA8A04)}.bg8{background:linear-gradient(150deg,#94A3B8,#475569)}.bg9{background:linear-gradient(150deg,#38BDF8,#0284C7)}
"""

JS = r"""
"use strict";
const $=s=>document.querySelector(s), app=$("#app");
let CSRF="", ME=null, PERMS=[], TAB="home", TIMER=null, COUNT=0;
const esc=s=>String(s==null?"":s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const ICON={home:'<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/>',inbox:'<path d="M4 4h16v16H4z"/><path d="M4 14h5l1 3h4l1-3h5"/>',
users:'<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><circle cx="17" cy="9" r="2.6"/><path d="M16.5 14.6c2.6.2 4.3 1.9 5 4.9"/>',
chart:'<path d="M4 20V10M10 20V4M16 20v-7M21 20H3"/>',grid:'<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
bell:'<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20a2 2 0 0 0 4 0"/>',lock:'<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
face:'<path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2"/><path d="M9 9.5v1M15 9.5v1M12 9.5v3.5h-1M9.5 16c1.5 1.2 3.5 1.2 5 0"/>',
search:'<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',check:'<path d="M5 12.5l4.5 4.5L19 7.5"/>',x:'<path d="M6 6l12 12M18 6L6 18"/>',
clock:'<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',finger:'<path d="M8 20c-1-2-1.5-4-1.5-7a5.5 5.5 0 0 1 11 0v1"/><path d="M12 13v2c0 2 .5 3.5 1.5 5"/><path d="M9.5 12.5a2.5 2.5 0 0 1 5 0V15"/>',
dev:'<rect x="6" y="3" width="12" height="18" rx="2.5"/><path d="M10 17.5h4"/>',server:'<rect x="4" y="4" width="16" height="7" rx="2"/><rect x="4" y="13" width="16" height="7" rx="2"/><path d="M8 7.5h.01M8 16.5h.01"/>',
logout:'<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 16l-4-4 4-4M6 12h10"/>',chev:'<path d="M9 6l6 6-6 6"/>',share:'<path d="M12 3v12M8 7l4-4 4 4"/><path d="M6 11H5v10h14V11h-1"/>',
plus:'<rect x="4" y="4" width="16" height="16" rx="3.5"/><path d="M12 8v8M8 12h8"/>',live:'<circle cx="12" cy="12" r="2.5"/><path d="M7.5 7.5a6.4 6.4 0 0 0 0 9M16.5 7.5a6.4 6.4 0 0 1 0 9M4.6 4.6a10.5 10.5 0 0 0 0 14.8M19.4 4.6a10.5 10.5 0 0 1 0 14.8"/>',
sync:'<path d="M20 11a8 8 0 0 0-14.5-4.5L4 8M4 13a8 8 0 0 0 14.5 4.5L20 16"/><path d="M4 4v4h4M20 20v-4h-4"/>'};
const ic=(n,s=22,w=1.9)=>'<svg width="'+s+'" height="'+s+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="'+w+'" stroke-linecap="round" stroke-linejoin="round">'+(ICON[n]||"")+'</svg>';
const COLORS=["bg1","bg2","bg3","bg4","bg5","bg6","bg7","bg8","bg9"];
const av=(name,id)=>'<div class="av '+COLORS[Math.abs(Number(id)||String(name).length)%COLORS.length]+'">'+esc(String(name||"؟").trim().charAt(0))+'</div>';
const has=p=>PERMS.indexOf(p)>=0;
const MONTHS=["كانون الثاني","شباط","آذار","نيسان","أيار","حزيران","تموز","آب","أيلول","تشرين الأول","تشرين الثاني","كانون الأول"];
const monthName=ym=>{const a=String(ym||"").split("-");return a.length>1?MONTHS[Number(a[1])-1]+" "+a[0]:esc(ym)};
const dt=s=>'<bdi>'+esc(s)+'</bdi>';
function toast(t){const e=$("#toast");e.textContent=t;e.classList.add("show");clearTimeout(e._t);e._t=setTimeout(()=>e.classList.remove("show"),2600)}
async function api(path,body,opt){
  const o={method:body===undefined?"GET":"POST",headers:{},credentials:"same-origin",cache:"no-store"};
  if(body!==undefined){o.headers["Content-Type"]="application/json";o.headers["X-CSRF"]=CSRF;o.body=JSON.stringify(body)}
  let r;try{r=await fetch(path,o)}catch(e){throw new Error("تعذّر الاتصال بالبرنامج. تأكد من الإنترنت")}
  let j={};try{j=await r.json()}catch(e){}
  if(!r.ok){const err=new Error(j.error||"حدث خطأ");err.code=j.code||"";err.status=r.status;
    if(r.status===401&&j.code==="login"&&!(opt&&opt.quiet)){start();}
    throw err}
  return j}
const m=(p,b)=>api("/api/m/"+p,b);
function bufToB64u(b){let s="";new Uint8Array(b).forEach(x=>s+=String.fromCharCode(x));return btoa(s).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"")}
function b64uToBuf(s){s=s.replace(/-/g,"+").replace(/_/g,"/");while(s.length%4)s+="=";const b=atob(s),u=new Uint8Array(b.length);for(let i=0;i<b.length;i++)u[i]=b.charCodeAt(i);return u}
const standalone=()=>window.navigator.standalone===true||matchMedia("(display-mode: standalone)").matches;
function busy(btn,on,label){if(!btn)return;btn.disabled=on;if(label)btn.innerHTML=label}

// ---------------------------------------------------------------- الدخول والربط
function authShell(inner){app.innerHTML='<div class="auth"><div class="brand"><div class="logo">A</div><h1>AUREX HR PRO</h1><p>لوحة المدير</p></div><div class="panel">'+inner+'</div></div>'}
const secureLine='<div class="secure">'+ic("lock",15,2.2)+' اتصال مشفّر وشهادة موثوقة</div>';
async function start(){
  clearInterval(TIMER);
  const h=location.hash||"", mt=h.match(/enroll=([A-Za-z0-9_\-]+)/);
  if(mt){return enroll(mt[1])}
  let st;try{st=await api("/api/state")}catch(e){authShell('<h2>تعذّر الاتصال</h2><p class="muted">'+esc(e.message)+'</p><button class="btn primary" id="rt">إعادة المحاولة</button>');$("#rt").onclick=start;return}
  if(st.device&&st.bio)return lockScreen(st);
  if(st.device)return pwScreen(st);
  authShell('<div class="big-ico">'+ic("dev",38)+'</div><h2 class="center">هذا الآيفون غير مربوط</h2><p class="muted center">اطلب من مدير النظام رمز ربط من البرنامج على الكمبيوتر: «الأجهزة» ثم «تطبيق الآيفون» ثم «إضافة آيفون»، وامسح الرمز بكاميرا الآيفون.</p>'+secureLine);
}
async function enroll(tok){
  let info;try{info=await api("/api/enroll",{token:tok})}catch(e){history.replaceState(null,"","/");authShell('<h2>رمز الربط غير صالح</h2><p class="muted">'+esc(e.message)+'</p>'+secureLine);return}
  authShell('<h2>ربط هذا الآيفون</h2><p class="muted">بحساب «'+esc(info.name)+'». ادخل كلمة سر حسابك بالبرنامج مرة واحدة، وبعدها الدخول بالوجه أو البصمة.</p>'+
    '<input class="field" id="u" value="'+esc(info.user)+'" readonly autocomplete="username"><input class="field" id="p" type="password" placeholder="كلمة السر" autocomplete="current-password">'+
    '<button class="btn primary" id="go">ربط ودخول</button>'+secureLine);
  $("#p").focus();
  const go=async()=>{const b=$("#go");busy(b,true,"جارٍ الربط…");
    try{const r=await api("/api/login",{u:info.user,p:$("#p").value,token:tok,device:deviceName()});CSRF=r.csrf;history.replaceState(null,"","/");
      if(r.need_passkey)return passkeySetup();return afterLogin()}
    catch(e){busy(b,false,"ربط ودخول");toast(e.message)}};
  $("#go").onclick=go;$("#p").onkeydown=e=>{if(e.key==="Enter")go()};
}
function deviceName(){const ua=navigator.userAgent;return /iPad/.test(ua)?"iPad":/iPhone/.test(ua)?"iPhone":"جهاز"}
function passkeySetup(){
  authShell('<div class="big-ico">'+ic("face",40)+'</div><h2 class="center">الدخول بالوجه أو البصمة</h2><p class="muted center">فعّل Face ID أو Touch ID لهذا التطبيق. المفتاح بيضل داخل الآيفون وما بيطلع منه أبداً.</p><button class="btn primary" id="go">'+ic("face",22)+' تفعيل الآن</button>'+secureLine);
  $("#go").onclick=async()=>{const b=$("#go");busy(b,true,"بانتظار الوجه أو البصمة…");
    try{const o=await api("/api/passkey/reg-options",{});
      const c=await navigator.credentials.create({publicKey:{challenge:b64uToBuf(o.challenge),rp:o.rp,user:{id:b64uToBuf(o.user.id),name:o.user.name,displayName:o.user.displayName},
        pubKeyCredParams:o.pubKeyCredParams,timeout:o.timeout,attestation:"none",authenticatorSelection:o.authenticatorSelection}});
      await api("/api/passkey/register",{id:c.id,response:{clientDataJSON:bufToB64u(c.response.clientDataJSON),attestationObject:bufToB64u(c.response.attestationObject)}});
      toast("تم تفعيل الدخول بالوجه");afterLogin()}
    catch(e){busy(b,false,ic("face",22)+" تفعيل الآن");toast(e.name==="NotAllowedError"?"تم الإلغاء، جرّب مرة ثانية":e.message)}};
}
function lockScreen(st){
  authShell('<div class="big-ico">'+ic("face",40)+'</div><h2 class="center">'+esc(st.company||"AUREX HR PRO")+'</h2><p class="muted center">ادخل بالوجه أو البصمة</p><button class="btn primary" id="go">'+ic("face",22)+' دخول</button>'+(st.pw_login?'<button class="btn ghost" id="pw">الدخول بكلمة السر</button>':'')+secureLine);
  $("#go").onclick=async()=>{const b=$("#go");busy(b,true,"بانتظار الوجه أو البصمة…");
    try{const o=await api("/api/passkey/login-options",{});
      const a=await navigator.credentials.get({publicKey:{challenge:b64uToBuf(o.challenge),rpId:o.rpId,timeout:o.timeout,userVerification:"required",allowCredentials:o.allowCredentials.map(x=>({type:x.type,id:b64uToBuf(x.id)}))}});
      const r=await api("/api/passkey/login",{id:a.id,response:{clientDataJSON:bufToB64u(a.response.clientDataJSON),authenticatorData:bufToB64u(a.response.authenticatorData),signature:bufToB64u(a.response.signature)}});
      CSRF=r.csrf;afterLogin()}
    catch(e){busy(b,false,ic("face",22)+" دخول");toast(e.name==="NotAllowedError"?"تم الإلغاء":e.message)}};
  if($("#pw"))$("#pw").onclick=()=>pwScreen(st);
}
function pwScreen(st){
  authShell('<h2>تسجيل الدخول</h2><p class="muted">بحساب مستخدم البرنامج نفسه</p><input class="field" id="u" value="'+esc(st.user||"")+'" autocomplete="username" autocapitalize="none"><input class="field" id="p" type="password" placeholder="كلمة السر" autocomplete="current-password"><button class="btn primary" id="go">دخول</button>'+secureLine);
  const go=async()=>{const b=$("#go");busy(b,true,"جارٍ الدخول…");
    try{const r=await api("/api/login",{u:$("#u").value,p:$("#p").value});CSRF=r.csrf;if(r.need_passkey)return passkeySetup();afterLogin()}
    catch(e){busy(b,false,"دخول");toast(e.message);if(e.code==="use_passkey")start()}};
  $("#go").onclick=go;$("#p").onkeydown=e=>{if(e.key==="Enter")go()};
}
async function afterLogin(){
  try{ME=await api("/api/me");CSRF=ME.csrf;const mm=await m("me");PERMS=mm.perms||[];ME.currency=mm.currency||"";ME.company=ME.company||mm.company}
  catch(e){return start()}
  if(!standalone()&&!localStorage.getItem("install_seen"))return installHint();
  shell(location.hash.replace("#","")||"home");
}
function installHint(){
  authShell('<h2>أضفه للشاشة الرئيسية</h2><p class="muted">حتى يفتح متل التطبيق وتوصلك الإشعارات:</p><ol class="steps"><li>اضغط زر المشاركة '+ic("share",18)+' أسفل Safari</li><li>اختر «إضافة إلى الشاشة الرئيسية»</li><li>افتح AUREX HR من أيقونته الجديدة</li></ol><button class="btn ghost" id="go">لاحقاً، تابع من Safari</button>');
  $("#go").onclick=()=>{localStorage.setItem("install_seen","1");shell("home")};
}

// ---------------------------------------------------------------- الهيكل والشريط السفلي
function shell(tab){
  TAB=["home","inbox","emps","reports","more"].indexOf(tab)>=0?tab:"home";
  const t=[["home","home","الرئيسية"],["inbox","inbox","الطلبات"],["emps","users","الموظفون"],["reports","chart","التقارير"],["more","grid","المزيد"]];
  app.innerHTML='<div class="shell" id="view"></div><nav class="tabs">'+t.map(x=>'<button class="tab'+(x[0]===TAB?" on":"")+'" data-t="'+x[0]+'">'+(x[0]==="inbox"&&COUNT?'<span class="dot">'+COUNT+'</span>':"")+ic(x[1],25)+x[2]+'</button>').join("")+'</nav>';
  app.querySelectorAll(".tab").forEach(b=>b.onclick=()=>{history.replaceState(null,"","#"+b.dataset.t);shell(b.dataset.t)});
  clearInterval(TIMER);
  ({home:home,inbox:inbox,emps:emps,reports:reports,more:more})[TAB]();
  if(TAB==="home"||TAB==="inbox")TIMER=setInterval(()=>{if(!document.hidden)({home:home,inbox:inbox})[TAB](true)},30000);
}
const view=()=>$("#view");
const loading=()=>'<div class="spin"></div>';
function setCount(n){COUNT=n||0;const t=app.querySelector('.tab[data-t="inbox"]');if(t){const d=t.querySelector(".dot");if(d)d.remove();if(COUNT)t.insertAdjacentHTML("afterbegin",'<span class="dot">'+COUNT+'</span>')}}
function greet(){const h=new Date().getHours();return h<12?"صباح الخير":"مساء الخير"}
function fail(e){view().insertAdjacentHTML("beforeend",'<div class="card empty">'+esc(e.message)+'</div>')}

// ---------------------------------------------------------------- الرئيسية
async function home(quiet){
  if(!quiet)view().innerHTML='<div class="top"><div class="hdr"><div><div class="t1">'+greet()+'</div><div class="t2">'+esc(ME.name)+'</div></div><button class="icb" id="bell">'+ic("bell",22)+'</button></div><div class="sub2">'+esc(ME.company||"")+'</div><div class="stats" id="stats"></div></div><div class="page" id="hb">'+loading()+'</div>';
  if($("#bell"))$("#bell").onclick=()=>shell("inbox");
  try{
    const [now,ib,live]=await Promise.all([m("now"),has("requests")?m("inbox"):Promise.resolve({count:0}),has("live")?m("live?period=month"):Promise.resolve(null)]);
    setCount(ib.count);
    const leave=live&&live.totals?live.totals.leave:0;
    const lateN=Math.max(now.late||0,live&&live.items?live.items.filter(x=>x.late>0&&(x.state==="in"||x.state==="left")).length:0);
    $("#stats").innerHTML='<div class="st"><b>'+(now.inside||0)+'</b><span>داخل</span></div><div class="st"><b class="c-or">'+lateN+'</b><span>متأخر</span></div><div class="st"><b class="c-rd">'+(now.absent||0)+'</b><span>غائب</span></div><div class="st"><b class="c-bl">'+(leave||0)+'</b><span>إجازة</span></div>';
    let h="";
    if(ib.count)h+='<button class="card alert li" id="goin">'+ic("inbox",24)+'<div class="nm"><b>'+ib.count+' طلبات بانتظار قرارك</b><span>'+esc(kindsLine(ib))+'</span></div><span class="pill y">عرض</span></button>';
    if(live&&live.items){
      const order={in:0,left:1,none:2,leave:3,off:4};const it=live.items.slice().sort((a,b)=>(order[a.state]-order[b.state])||(a.first||"").localeCompare(b.first||""));
      h+='<div class="card"><div class="ch"><b>المداومون الآن</b><button class="link" id="allv">عرض الكل</button></div>'+it.slice(0,8).map(liveRow).join("")+(it.length?"":'<div class="empty">لا يوجد موظفون</div>')+'</div>';
    }
    if(now.absent_list&&now.absent_list.length)h+='<div class="card"><div class="ch"><b>الغائبون اليوم</b></div>'+now.absent_list.slice(0,10).map(x=>'<div class="li">'+av(x.name||x,x.id)+'<div class="nm"><b>'+esc(x.name||x)+'</b><span>'+esc(x.dept||"لم تُسجَّل له بصمة")+'</span></div><span class="pill r">غائب</span></div>').join("")+'</div>';
    $("#hb").innerHTML=h||'<div class="card empty">لا توجد بيانات اليوم</div>';
    if($("#goin"))$("#goin").onclick=()=>shell("inbox");
    if($("#allv"))$("#allv").onclick=()=>liveAll(live);
    $("#hb").querySelectorAll("[data-e]").forEach(b=>b.onclick=()=>empCard(b.dataset.e));
  }catch(e){if(!quiet){$("#hb").innerHTML="";fail(e)}}
}
const STATE={in:["داخل","g"],left:["انصرف","s"],none:["لم يبصم","r"],leave:["إجازة","b"],off:["عطلة","s"]};
function liveRow(x){const s=STATE[x.state]||["",""];let p=s[0],k=s[1];if(x.state==="in"&&x.late>0){p="متأخر "+Math.round(x.late)+" د";k="o"}
  return '<button class="li" data-e="'+x.id+'">'+av(x.name,x.id)+'<div class="nm"><b>'+esc(x.name)+'</b><span>'+esc([x.dept,x.first?("دخل "+x.first):""].filter(Boolean).join(" · "))+'</span></div><span class="pill '+k+'">'+esc(p)+'</span></button>'}
function liveAll(live){
  view().innerHTML='<button class="back" id="bk">'+ic("chev",20,2.4)+' الرئيسية</button><div class="ptitle"><b>الدوام المباشر</b></div><div class="page"><div class="card">'+live.items.map(liveRow).join("")+'</div></div>';
  $("#bk").onclick=()=>shell("home");view().querySelectorAll("[data-e]").forEach(b=>b.onclick=()=>empCard(b.dataset.e));
}
const KINDS={leaves:"إجازة",errands:"مشوار",loans:"سلفة",ots:"إضافي",fixes:"تصحيح بصمة",swaps:"تبديل وردية",asks:"طلب للإدارة"};
function kindsLine(ib){return Object.keys(KINDS).filter(k=>(ib[k]||[]).length).map(k=>KINDS[k]).join(" · ")}

// ---------------------------------------------------------------- الطلبات
let INF="all";
async function inbox(quiet){
  if(!has("requests")){view().innerHTML='<div class="ptitle"><b>الطلبات</b></div><div class="page"><div class="card empty">حسابك لا يملك صلاحية الطلبات</div></div>';return}
  if(!quiet)view().innerHTML='<div class="ptitle"><b>الطلبات</b><span class="pill r" id="cnt"></span></div><div class="seg" id="seg"></div><div class="page" id="ib">'+loading()+'</div>';
  try{
    const ib=await m("inbox");setCount(ib.count);$("#cnt").textContent=ib.count?ib.count+" بانتظارك":"";
    const kinds=Object.keys(KINDS).filter(k=>(ib[k]||[]).length);
    $("#seg").innerHTML=['all'].concat(kinds).map(k=>'<button class="'+(INF===k?"on":"")+'" data-k="'+k+'">'+(k==="all"?"الكل":KINDS[k])+'</button>').join("");
    $("#seg").querySelectorAll("button").forEach(b=>b.onclick=()=>{INF=b.dataset.k;inbox()});
    const rows=[];kinds.forEach(k=>{if(INF==="all"||INF===k)(ib[k]||[]).forEach(x=>rows.push([k,x]))});
    $("#ib").innerHTML=rows.length?rows.map(([k,x])=>reqCard(k,x)).join(""):'<div class="card empty">'+ic("check",30)+'<br>لا توجد طلبات بانتظارك</div>';
    $("#ib").querySelectorAll("[data-a]").forEach(b=>b.onclick=()=>decide(b.dataset.k,b.dataset.i,b.dataset.a,b));
  }catch(e){if(!quiet){$("#ib").innerHTML="";fail(e)}}
}
function money(v){return v==null?"":Number(v).toLocaleString("en-US",{maximumFractionDigits:2})+" "+(ME.currency||"")}
function reqCard(k,x){
  let meta="";
  if(k==="leaves")meta=esc(x.kind||"")+" · من "+dt(x.start)+" إلى "+dt(x.end)+" · "+esc(x.days)+" أيام"+(x.note?"<br>"+esc(x.note):"");
  else if(k==="loans")meta=(x.amount!=null?"المبلغ "+esc(money(x.amount))+" · ":"")+esc(x.months||1)+" أقساط"+(x.note?"<br>"+esc(x.note):"");
  else if(k==="ots")meta=dt(x.day)+" · "+esc(x.hours)+" ساعة"+(x.note?"<br>"+esc(x.note):"");
  else if(k==="fixes")meta=dt(x.day)+" "+dt(x.t||"")+(x.reason?"<br>"+esc(x.reason):"");
  else if(k==="swaps")meta="مع "+esc(x["with"]||"")+" · "+dt(x.day)+(x.note?"<br>"+esc(x.note):"");
  else if(k==="asks")meta=esc(x.kind_label||"")+" · "+esc(x.subject||"")+(x.body?"<br>"+esc(x.body):"");
  else if(k==="errands")meta=esc(x.reason||x.note||x.place||"")+(x.out_at?" · "+esc(x.out_at):"");
  const who=x.emp||x.name||"";
  return '<div class="card"><div class="li">'+av(who,x.emp_id||x.id)+'<div class="nm"><b>'+esc(who)+'</b><span>'+dt(x.created||"")+'</span></div><span class="pill b">'+KINDS[k]+'</span></div><div class="meta">'+meta+'</div>'+
    '<div class="btns"><button class="btn ok" data-a="approve" data-k="'+k+'" data-i="'+x.id+'">'+ic("check",19,2.6)+'موافقة</button><button class="btn danger" data-a="reject" data-k="'+k+'" data-i="'+x.id+'">'+ic("x",17,2.6)+'رفض</button></div></div>';
}
async function decide(k,id,act,btn){
  let reply="";
  if(act==="reject"){reply=prompt("سبب الرفض (اختياري):","");if(reply===null)return}
  btn.disabled=true;
  try{const r=await m("inbox/"+k+"/"+id,{action:act,reply:reply||""});toast(r.already?"تمت معالجة الطلب مسبقاً":(act==="approve"?"تمت الموافقة":"تم الرفض"));inbox()}
  catch(e){btn.disabled=false;toast(e.message)}
}

// ---------------------------------------------------------------- الموظفون
let EMPS=[];
async function emps(){
  if(!has("employees")){view().innerHTML='<div class="ptitle"><b>الموظفون</b></div><div class="page"><div class="card empty">حسابك لا يملك صلاحية الموظفين</div></div>';return}
  view().innerHTML='<div class="ptitle"><b>الموظفون</b></div><div class="search">'+ic("search",20)+'<input id="q" placeholder="ابحث بالاسم أو الرقم" autocomplete="off"></div><div class="page" id="el">'+loading()+'</div>';
  try{EMPS=await m("employees");drawEmps("");$("#q").oninput=e=>drawEmps(e.target.value.trim())}catch(e){$("#el").innerHTML="";fail(e)}
}
function drawEmps(q){
  const l=EMPS.filter(x=>!q||String(x.name).indexOf(q)>=0||String(x.code)===q);
  $("#el").innerHTML='<div class="card">'+(l.length?l.slice(0,200).map(x=>{const s=STATE[x.state]||["",""];return '<button class="li" data-e="'+x.id+'">'+av(x.name,x.id)+'<div class="nm"><b>'+esc(x.name)+'</b><span>'+esc([x.job,"رقم "+x.code].filter(Boolean).join(" · "))+'</span></div>'+(s[0]?'<span class="pill '+s[1]+'">'+s[0]+'</span>':"")+'</button>'}).join(""):'<div class="empty">لا توجد نتائج</div>')+'</div>';
  $("#el").querySelectorAll("[data-e]").forEach(b=>b.onclick=()=>empCard(b.dataset.e));
}
function hm(sec){sec=Math.max(0,Math.round(sec||0));return Math.floor(sec/3600)+" س "+Math.floor(sec%3600/60)+" د"}
async function empCard(id){
  const from=TAB;view().innerHTML='<button class="back" id="bk">'+ic("chev",20,2.4)+' رجوع</button><div class="page" id="ec">'+loading()+'</div>';
  $("#bk").onclick=()=>shell(from);window.scrollTo(0,0);
  try{const c=await m("employees/"+encodeURIComponent(id));const lv=c.live||{};const s=STATE[lv.state]||["",""];
    let h='<div class="card ehead">'+av(c.name,id)+'<h3>'+esc(c.name)+'</h3><div class="muted">رقم '+esc(c.code)+'</div><div class="chips">'+(s[0]?'<span class="pill '+s[1]+'">'+s[0]+'</span>':"")+(lv.open_from?'<span class="pill b">دخل '+esc(String(lv.open_from).slice(11,16))+'</span>':"")+'</div></div>';
    if(lv.state)h+='<div class="card"><div class="ch"><b>اليوم</b></div><div class="kv"><span>ساعات اليوم</span><b>'+hm(lv.today_sec)+'</b></div><div class="kv"><span>المطلوب اليوم</span><b>'+esc(lv.day_req_hours||0)+' س</b></div></div>';
    const pct=c.work_days?Math.min(100,Math.round(100*(c.days_worked||0)/c.work_days)):0;
    h+='<div class="card"><div class="ch"><b>'+monthName(c.month)+'</b></div><div class="kv"><span>أيام الحضور</span><b>'+esc(c.days_worked)+' من '+esc(c.work_days)+'</b></div><div class="bar"><i id="pb"></i></div><div class="kv"><span>أيام الغياب</span><b>'+esc(c.absent)+'</b></div><div class="kv"><span>أيام التأخير</span><b>'+esc(c.late_days)+'</b></div><div class="kv"><span>أيام الإجازة</span><b>'+esc(c.leave_days)+'</b></div><div class="kv"><span>ساعات العمل</span><b>'+esc(c.hours)+'</b></div><div class="kv"><span>ساعات إضافية</span><b>'+esc(c.ot_hours)+'</b></div></div>';
    if(c.money)h+='<div class="card"><div class="ch"><b>الراتب التقديري</b></div><div class="kv"><span>الراتب حسب العقد</span><b>'+money(c.contract)+'</b></div><div class="kv"><span>أجر الإضافي</span><b>'+money(c.ot_pay)+'</b></div><div class="kv"><span>قسط السلفة</span><b>'+money(c.loan_installment)+'</b></div><div class="kv"><span>الصافي حتى اليوم</span><b>'+money(c.net)+'</b></div></div>';
    $("#ec").innerHTML=h;const pb=$("#pb");if(pb)pb.style.width=pct+"%";
  }catch(e){$("#ec").innerHTML="";fail(e)}
}

// ---------------------------------------------------------------- التقارير
let MONTH="";
function shiftMonth(ym,d){const [y,mo]=ym.split("-").map(Number);const t=new Date(y,mo-1+d,1);return t.getFullYear()+"-"+String(t.getMonth()+1).padStart(2,"0")}
async function reports(){
  if(!has("reports")){view().innerHTML='<div class="ptitle"><b>التقارير</b></div><div class="page"><div class="card empty">حسابك لا يملك صلاحية التقارير</div></div>';return}
  if(!MONTH){const d=new Date();MONTH=d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")}
  view().innerHTML='<div class="ptitle"><b>التقارير</b></div><div class="month"><button id="pv">'+ic("chev",18,2.4)+'</button><b>'+monthName(MONTH)+'</b><button id="nx" class="flip">'+ic("chev",18,2.4)+'</button></div><div class="page" id="rp">'+loading()+'</div>';
  $("#pv").onclick=()=>{MONTH=shiftMonth(MONTH,-1);reports()};$("#nx").onclick=()=>{MONTH=shiftMonth(MONTH,1);reports()};
  try{const r=await m("reports/monthly?month="+MONTH);let h="";
    const e=r.employees||[];const tot=e.reduce((a,x)=>({d:a.d+(x.days||0),ab:a.ab+(x.absent||0),l:a.l+(x.late_min||0),o:a.o+(x.ot||0)}),{d:0,ab:0,l:0,o:0});
    h+='<div class="card"><div class="ch"><b>ملخص الشهر</b></div><div class="kv"><span>أيام الحضور (الكل)</span><b>'+tot.d+'</b></div><div class="kv"><span>أيام الغياب</span><b>'+tot.ab+'</b></div><div class="kv"><span>دقائق التأخير</span><b>'+tot.l+'</b></div><div class="kv"><span>ساعات إضافية</span><b>'+Math.round(tot.o*10)/10+'</b></div>'+(r.money?'<div class="kv"><span>إجمالي صافي الرواتب</span><b>'+money(r.total_net)+'</b></div>':"")+'</div>';
    h+='<div class="card"><div class="ch"><b>الحضور حسب الموظف</b></div><table class="tbl"><tr><th>الموظف</th><th class="n">حضور</th><th class="n">غياب</th><th class="n">تأخير (د)</th></tr>'+e.map(x=>'<tr><td>'+esc(x.name)+'</td><td class="n">'+esc(x.days)+'</td><td class="n">'+esc(x.absent)+'</td><td class="n">'+esc(x.late_min)+'</td></tr>').join("")+'</table></div>';
    if(r.money&&(r.payroll||[]).length)h+='<div class="card"><div class="ch"><b>الرواتب</b></div><table class="tbl"><tr><th>الموظف</th><th class="n">الإجمالي</th><th class="n">الصافي</th></tr>'+r.payroll.map(x=>'<tr><td>'+esc(x.name)+'</td><td class="n">'+money(x.gross)+'</td><td class="n">'+money(x.net)+'</td></tr>').join("")+'</table></div>';
    $("#rp").innerHTML=h}catch(e){$("#rp").innerHTML="";fail(e)}
}

// ---------------------------------------------------------------- المزيد
async function more(){
  const items=[];
  if(has("live"))items.push(["live","الدوام المباشر","bg6","live"]);
  if(has("devices"))items.push(["dev","أجهزة البصمة","bg8","devices"]);
  if(has("server"))items.push(["server","حالة النظام","bg1","system"]);
  view().innerHTML='<div class="ptitle"><b>المزيد</b></div><div class="page"><div class="grid3">'+items.map(x=>'<button class="gi" data-g="'+x[3]+'"><div class="gt '+x[2]+'">'+ic(x[0],24,2)+'</div>'+x[1]+'</button>').join("")+'</div>'+
   '<div class="card"><div class="ch"><b>هذا الآيفون</b></div><div class="li"><div class="nm"><b>الدخول بالوجه أو البصمة</b><span>'+(ME.bio?"مفعّل":"غير مفعّل")+'</span></div><span class="pill '+(ME.bio?"g":"s")+'">'+(ME.bio?"مفعّل":"لا")+'</span></div>'+
   '<div class="li"><div class="nm"><b>الإشعارات</b><span id="pst">'+(ME.push?"مفعّلة على هذا الآيفون":"تصلك الطلبات الجديدة والتنبيهات فوراً")+'</span></div><button class="sw'+(ME.push?" on":"")+'" id="psw"></button></div></div>'+
   '<div class="card"><div class="kv"><span>الحساب</span><b>'+esc(ME.user)+'</b></div><div class="kv"><span>الجهاز</span><b>'+esc(ME.device)+'</b></div></div>'+
   '<button class="btn danger" id="out">'+ic("logout",20)+' تسجيل الخروج</button><div class="secure">'+ic("lock",15,2.2)+' اتصال مشفّر · AUREX HR PRO</div></div>';
  view().querySelectorAll("[data-g]").forEach(b=>b.onclick=()=>({live:async()=>liveAll(await m("live?period=month")),devices:devicesView,system:systemView})[b.dataset.g]());
  $("#psw").onclick=togglePush;
  $("#out").onclick=async()=>{try{await api("/api/logout",{})}catch(e){}CSRF="";start()};
}
async function togglePush(){
  const sw=$("#psw");
  if(ME.push){try{await api("/api/push/unsubscribe",{});const reg=await navigator.serviceWorker.ready;const s=await reg.pushManager.getSubscription();if(s)await s.unsubscribe()}catch(e){}ME.push=false;sw.classList.remove("on");$("#pst").textContent="متوقفة";return}
  if(!("serviceWorker" in navigator)||!("PushManager" in window)){toast(standalone()?"الإشعارات تحتاج iOS 16.4 أو أحدث":"أضف التطبيق للشاشة الرئيسية أولاً، ثم فعّل الإشعارات من داخله");return}
  try{const p=await Notification.requestPermission();if(p!=="granted"){toast("لم يتم السماح بالإشعارات من الإعدادات");return}
    const reg=await navigator.serviceWorker.ready;const s=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:b64uToBuf(ME.vapid)});
    const j=s.toJSON();await api("/api/push/subscribe",{endpoint:j.endpoint,keys:j.keys});ME.push=true;sw.classList.add("on");$("#pst").textContent="مفعّلة على هذا الآيفون";toast("تم تفعيل الإشعارات")}
  catch(e){toast(e.message||"تعذّر تفعيل الإشعارات")}
}
async function devicesView(){
  view().innerHTML='<button class="back" id="bk">'+ic("chev",20,2.4)+' المزيد</button><div class="ptitle"><b>أجهزة البصمة</b></div><div class="page" id="dv">'+loading()+'</div>';$("#bk").onclick=()=>shell("more");
  try{const d=await m("devices");const l=d.devices||[];
    $("#dv").innerHTML='<div class="card">'+(l.length?l.map(x=>'<div class="li"><div class="gt '+(x.online||x.ok?"bg6":"bg8")+'">'+ic("finger",22,2)+'</div><div class="nm"><b>'+esc(x.name||x.ip)+'</b><span>'+esc([x.ip,x.last||x.last_pull||""].filter(Boolean).join(" · "))+'</span></div><span class="pill '+(x.online||x.ok?"g":"r")+'">'+(x.online||x.ok?"متصل":"غير متصل")+'</span></div>').join(""):'<div class="empty">لا توجد أجهزة</div>')+'</div>'+(d.sync?'<div class="muted center">'+esc(d.sync)+'</div>':"")+
      '<button class="btn primary" id="pull"'+(d.busy?" disabled":"")+'>'+ic("sync",20)+(d.busy?" السحب جارٍ…":" سحب البصمات الآن")+'</button>';
    $("#pull").onclick=async()=>{try{await m("devices/pull",{});toast("بدأ سحب البصمات");devicesView()}catch(e){toast(e.message)}}}catch(e){$("#dv").innerHTML="";fail(e)}
}
async function systemView(){
  view().innerHTML='<button class="back" id="bk">'+ic("chev",20,2.4)+' المزيد</button><div class="ptitle"><b>حالة النظام</b></div><div class="page" id="sv">'+loading()+'</div>';$("#bk").onclick=()=>shell("more");
  try{const s=await m("system");
    $("#sv").innerHTML='<div class="card"><div class="kv"><span>قاعدة البيانات</span><b>'+esc(s.engine)+'</b></div><div class="kv"><span>الحجم</span><b>'+esc(s.size_mb)+' MB</b></div><div class="kv"><span>الأجهزة المتصلة</span><b>'+esc(s.online)+'</b></div><div class="kv"><span>آخر نسخة احتياطية</span><b>'+(s.backup_days==null?"لا يوجد":(s.backup_days===0?"اليوم":"قبل "+esc(s.backup_days)+" يوم"))+'</b></div><div class="kv"><span>منافذ مكشوفة للخطر</span><b>'+esc(s.ports_risk)+'</b></div></div>'}catch(e){$("#sv").innerHTML="";fail(e)}
}

if("serviceWorker" in navigator){navigator.serviceWorker.register("/sw.js").catch(()=>{})}
window.addEventListener("pageshow",e=>{if(e.persisted)start()});
start();
"""

SW = r"""
self.addEventListener("install",e=>self.skipWaiting());
self.addEventListener("activate",e=>e.waitUntil(self.clients.claim()));
self.addEventListener("push",e=>{let d={};try{d=e.data.json()}catch(x){d={title:"AUREX HR",body:e.data?e.data.text():""}}
  e.waitUntil(self.registration.showNotification(d.title||"AUREX HR",{body:d.body||"",tag:d.tag||"",icon:"/icon-180.png",badge:"/icon-180.png",data:{url:d.url||"/"},lang:"ar",dir:"rtl"}))});
self.addEventListener("notificationclick",e=>{e.notification.close();const url=(e.notification.data&&e.notification.data.url)||"/";
  e.waitUntil(self.clients.matchAll({type:"window",includeUncontrolled:true}).then(l=>{for(const c of l){if("focus" in c){c.navigate(url);return c.focus()}}return self.clients.openWindow(url)}))});
"""

MANIFEST = json.dumps({"name": "AUREX HR PRO", "short_name": "AUREX HR", "start_url": "/", "scope": "/", "display": "standalone", "lang": "ar", "dir": "rtl",
                       "background_color": "#0B1B3A", "theme_color": "#0B1B3A",
                       "icons": [{"src": "/icon-180.png", "sizes": "180x180", "type": "image/png"}, {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"}]},
                      ensure_ascii=False)

_H = HTML.encode("utf-8")
FILES = {"/": ("text/html; charset=utf-8", _H), "/index.html": ("text/html; charset=utf-8", _H),
         "/app.css": ("text/css; charset=utf-8", CSS.encode("utf-8") + b".flip svg{transform:scaleX(-1)}"),
         "/app.js": ("text/javascript; charset=utf-8", JS.encode("utf-8")), "/sw.js": ("text/javascript; charset=utf-8", SW.encode("utf-8")),
         "/manifest.webmanifest": ("application/manifest+json; charset=utf-8", MANIFEST.encode("utf-8")),
         "/icon-180.png": ("image/png", ICON_180), "/icon-512.png": ("image/png", ICON_512)}
