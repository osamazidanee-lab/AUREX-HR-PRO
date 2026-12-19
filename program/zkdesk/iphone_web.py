# -*- coding: utf-8 -*-
"""100.54.0: واجهة تطبيق المدير على الآيفون (Safari) — صفحة واحدة بملفات منفصلة (بدون أي سكربت أو تنسيق داخل الصفحة،
فسياسة الأمان CSP بتمنع أي كود مزروع). التصميم المعتمد (100.55.0): رأس كحلي وذهبي فخم بأيقونات، و«المداومون الآن» بـ3 أقسام جنب بعض متل شاشة الكمبيوتر، ووضع ليلي تلقائي."""
import hashlib
import json

from .iphone_icons import ICON_180, ICON_512

HTML = """<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"><meta name="apple-mobile-web-app-title" content="AUREX HR">
<meta name="theme-color" content="#16244F"><meta name="format-detection" content="telephone=no">
<link rel="apple-touch-icon" href="/icon-180.png"><link rel="manifest" href="/manifest.webmanifest">
<link rel="stylesheet" href="/app.css?v=@V@"><title>AUREX HR</title></head>
<body><div id="app"><div class="splash"><div class="logo">A</div></div></div><div id="toast" class="toast"></div>
<script src="/app.js?v=@V@"></script></body></html>"""

CSS = r"""
*{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent;min-width:0}
:root{--navy:#0A1630;--accent:#1F5EFF;--accent2:#5B8CFF;--gold:#C8992E;--ink:#0B1220;--mute:#6B7280;--bg:#F2F3F7;--card:#FFFFFF;--card2:#F7F8FB;--line:rgba(60,60,67,.12);--glass:rgba(255,255,255,.72);--glassb:rgba(255,255,255,.6);--track:#E6E9F0;--green:#16A34A;--red:#E5484D;--orange:#F5781E;--shadow:0 1px 2px rgba(16,24,40,.04),0 8px 24px rgba(16,24,40,.06)}
@media(prefers-color-scheme:dark){:root{--ink:#F3F4F6;--mute:#9CA3AF;--bg:#000;--card:#16181D;--card2:#1E2128;--line:rgba(255,255,255,.08);--glass:rgba(22,24,29,.72);--glassb:rgba(255,255,255,.08);--track:#2A2E37;--shadow:none;--accent:#5B8CFF}}
html,body{height:100%;background:var(--bg)}
body{font-family:-apple-system,"SF Arabic",system-ui,sans-serif;color:var(--ink);direction:rtl;-webkit-text-size-adjust:100%;overscroll-behavior-y:none;font-size:15.5px}
button,input{font:inherit;color:inherit}
.splash{height:100vh;display:flex;align-items:center;justify-content:center;background:var(--bg)}
.logo{width:92px;height:92px;border-radius:26px;background:linear-gradient(160deg,#2B6BFF,#0A1630);display:flex;align-items:center;justify-content:center;font-weight:700;font-size:42px;color:#fff;box-shadow:0 18px 40px rgba(31,94,255,.28)}
.auth{min-height:100vh;background:radial-gradient(90% 55% at 50% 0%,rgba(31,94,255,.16),transparent 70%),var(--bg);padding:calc(env(safe-area-inset-top) + 70px) 20px 30px;display:flex;flex-direction:column}
.brand{text-align:center}.brand .logo{margin:0 auto 18px}.brand h1{font-size:30px;font-weight:700}.brand p{font-size:15px;color:var(--mute);margin-top:4px}
.panel{background:var(--card);border-radius:28px;padding:24px 20px;margin-top:auto;box-shadow:var(--shadow)}
.panel h2{font-size:21px;font-weight:700}
.muted{font-size:13.5px;color:var(--mute);line-height:1.7}
.field{display:block;width:100%;height:54px;border:0;border-radius:14px;background:var(--card2);padding:0 16px;font-size:16px;margin-top:12px;outline:0}
.field:focus{box-shadow:0 0 0 2px var(--accent)}
.btn{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;height:54px;border:0;border-radius:16px;font-weight:600;font-size:17px;margin-top:14px}
.primary{background:var(--accent);color:#fff}
.ghost{background:var(--card2);color:var(--accent)}.danger{background:var(--card2);color:var(--red)}
.btn[disabled]{opacity:.5}
.secure{display:flex;align-items:center;justify-content:center;gap:6px;margin-top:16px;font-size:12.5px;color:var(--green);font-weight:600}
.big-ico{width:84px;height:84px;border-radius:26px;margin:0 auto 14px;display:flex;align-items:center;justify-content:center;background:rgba(31,94,255,.1);color:var(--accent)}
.center{text-align:center}
.steps li{list-style:none;display:flex;gap:10px;padding:11px 0;border-top:.5px solid var(--line);font-size:14.5px}
.shell{min-height:100vh;padding-bottom:calc(100px + env(safe-area-inset-bottom))}
.top{padding:calc(env(safe-area-inset-top) + 12px) 16px 6px;position:relative}
.hdr{display:flex;justify-content:space-between;align-items:center}
.who{display:flex;gap:12px;align-items:center}.me{width:44px;height:44px;border-radius:22px;background:linear-gradient(160deg,#2B6BFF,#0A1630);color:#fff;font-weight:700;font-size:18px;display:flex;align-items:center;justify-content:center}
.t1{font-size:13px;color:var(--mute)}.t2{font-size:30px;font-weight:700;line-height:1.2;letter-spacing:-.2px}.sub2{font-size:12.5px;color:var(--mute)}
.icb{width:42px;height:42px;border-radius:21px;background:var(--card);box-shadow:var(--shadow);display:flex;align-items:center;justify-content:center;color:var(--ink);position:relative;border:0}
.hero{display:flex;align-items:center;gap:16px;margin-top:16px;background:var(--card);border-radius:28px;padding:16px;box-shadow:var(--shadow)}
.ring{width:118px;height:118px;flex:none;position:relative}.ring svg{width:118px;height:118px;transform:rotate(-90deg)}
.ring svg circle:first-child{stroke:var(--track)}.ring svg circle:last-child{stroke:var(--accent)}
.ring b{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;font-size:30px;font-weight:700;line-height:1}
.ring b small{font-size:11.5px;color:var(--mute);font-weight:500;margin-top:4px}
.legend{flex:1;display:grid;grid-template-columns:1fr 1fr;gap:8px}
.lg{background:var(--card2);border-radius:16px;padding:9px 11px}
.lg b{display:block;font-size:22px;font-weight:700;line-height:1.1}.lg span{font-size:12px;color:var(--mute);display:flex;align-items:center;gap:5px}
.lg i{width:8px;height:8px;border-radius:4px;display:inline-block}
.page{padding:0 16px}
.quick{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:14px 16px 0}
.qa{background:var(--card);border-radius:22px;padding:12px 4px 10px;display:flex;flex-direction:column;align-items:center;gap:6px;font-size:12px;font-weight:600;border:0;box-shadow:var(--shadow);position:relative}
.qa .gt{width:40px;height:40px;border-radius:12px}
.ptitle{padding:calc(env(safe-area-inset-top) + 18px) 20px 12px;display:flex;justify-content:space-between;align-items:flex-end}
.ptitle b{font-size:34px;font-weight:700;line-height:1.1;letter-spacing:-.3px}
.back{display:flex;align-items:center;gap:4px;color:var(--accent);font-size:17px;font-weight:500;background:none;border:0;padding:calc(env(safe-area-inset-top) + 14px) 16px 4px}
.card{background:var(--card);border-radius:24px;padding:14px 16px;margin-top:14px;box-shadow:var(--shadow)}
.ch{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px}.ch b{font-size:18px;font-weight:700}
.ch a,.link{font-size:14px;color:var(--accent);font-weight:500;background:none;border:0}
.strip{display:flex;gap:12px;overflow-x:auto;scroll-snap-type:x mandatory;padding:4px 2px 6px;margin:0 -2px}
.strip::-webkit-scrollbar{display:none}
.pp{flex:none;width:72px;scroll-snap-align:start;text-align:center;background:none;border:0}
.pp .av{width:60px;height:60px;border-radius:30px;margin:0 auto 6px;font-size:21px;position:relative}
.pp .av:after{content:"";position:absolute;bottom:0;left:0;width:15px;height:15px;border-radius:8px;border:2.5px solid var(--card);background:var(--green)}
.pp.late .av:after{background:var(--orange)}.pp.left .av:after{background:#9CA3AF}
.pp b{display:block;font-size:12.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pp span{font-size:11.5px;color:var(--mute)}
.li{display:flex;align-items:center;gap:12px;padding:10px 0;border-top:.5px solid var(--line)}.li:first-of-type{border-top:0}
button.li{width:100%;background:none;border-left:0;border-right:0;border-bottom:0;text-align:right}
.av{width:42px;height:42px;border-radius:21px;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:600;font-size:16px;flex:none}
.nm{flex:1;min-width:0}.nm b{display:block;font-size:15.5px;font-weight:600;line-height:1.4;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.nm span{font-size:12.5px;color:var(--mute);display:block}
.pill{font-size:12px;font-weight:600;padding:4px 10px;border-radius:20px;white-space:nowrap}
.g{background:rgba(22,163,74,.12);color:#16A34A}.o{background:rgba(245,120,30,.14);color:#E0660E}.r{background:rgba(229,72,77,.12);color:#E5484D}.b{background:rgba(31,94,255,.12);color:var(--accent)}.y{background:rgba(200,153,46,.15);color:#A87C14}.s{background:var(--card2);color:var(--mute)}
.alert{display:flex;gap:12px;align-items:center;border:0;background:var(--card)}
.alert .gt{background:linear-gradient(160deg,#FFB547,#F5781E);color:#fff}
.tabs{position:fixed;left:16px;right:16px;bottom:calc(10px + env(safe-area-inset-bottom));background:var(--glass);-webkit-backdrop-filter:blur(24px) saturate(180%);backdrop-filter:blur(24px) saturate(180%);border:.5px solid var(--glassb);border-radius:30px;display:flex;justify-content:space-around;padding:6px;z-index:5;box-shadow:0 10px 30px rgba(16,24,40,.14)}
.tab{display:flex;flex-direction:column;align-items:center;gap:2px;font-size:10.5px;font-weight:600;color:var(--mute);background:none;border:0;flex:1;padding:7px 0;border-radius:24px;position:relative}
.tab.on{color:var(--accent);background:rgba(31,94,255,.1)}
.dot{position:absolute;top:1px;left:14px;min-width:18px;height:18px;border-radius:9px;background:var(--red);color:#fff;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;padding:0 5px}
.icb .dot{top:-3px;left:-3px}
.seg{display:flex;gap:4px;margin:0 16px;padding:3px;background:var(--card2);border-radius:12px;overflow-x:auto}.seg::-webkit-scrollbar{display:none}
@media(prefers-color-scheme:light){.seg{background:#E4E6EC}}
.seg button{flex:1 0 auto;white-space:nowrap;font-size:13.5px;font-weight:600;padding:7px 12px;border-radius:9px;border:0;background:none;color:var(--ink)}
.seg .on{background:var(--card);box-shadow:0 1px 4px rgba(0,0,0,.12)}
.req{position:relative}
.req:before{content:"";position:absolute;top:16px;right:16px;width:8px;height:8px;border-radius:4px;background:var(--accent);display:none}
.big{font-size:28px;font-weight:700;margin:6px 0 2px;letter-spacing:-.3px}
.meta{font-size:14px;color:var(--mute);margin:8px 0 12px;line-height:1.7}
.btns{display:flex;gap:10px}.btns .btn{margin-top:0;height:46px;font-size:15.5px;border-radius:14px}
.ok{background:var(--accent);color:#fff}
.search{display:flex;align-items:center;gap:8px;height:42px;border-radius:12px;background:#E4E6EC;padding:0 12px;margin:0 16px;color:var(--mute)}
@media(prefers-color-scheme:dark){.search{background:var(--card2)}}
.search input{flex:1;border:0;background:none;font-size:16px;outline:0}
.kv{display:flex;justify-content:space-between;gap:10px;font-size:15px;padding:11px 0;border-top:.5px solid var(--line)}.kv:first-of-type{border-top:0}
.kv span{color:var(--mute)}.kv b{font-weight:600}
.bar{height:8px;border-radius:4px;background:var(--track);overflow:hidden;margin:4px 0 6px}.bar i{display:block;height:100%;background:var(--accent);border-radius:4px}
.grid3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:6px}
.gi{background:var(--card);border:0;border-radius:22px;padding:16px 4px 14px;display:flex;flex-direction:column;align-items:center;gap:9px;font-size:13.5px;font-weight:600;box-shadow:var(--shadow)}
.gt{width:48px;height:48px;border-radius:14px;display:flex;align-items:center;justify-content:center;color:#fff}
.empty{text-align:center;color:var(--mute);font-size:14.5px;padding:30px 10px}
.ehead{text-align:center;padding:20px 14px 8px}
.ehead .av{width:92px;height:92px;border-radius:46px;font-size:34px;margin:0 auto 10px;box-shadow:0 10px 26px rgba(16,24,40,.18)}
.ehead h3{font-size:24px;font-weight:700}.chips{display:flex;gap:8px;justify-content:center;margin-top:12px;flex-wrap:wrap}
.month{display:flex;align-items:center;justify-content:space-between;margin:0 16px;background:var(--card);border-radius:18px;padding:6px;box-shadow:var(--shadow)}
.month b{font-size:16px;font-weight:600}.month button{width:42px;height:38px;border-radius:12px;border:0;background:var(--card2);color:var(--accent)}
.flip svg{transform:scaleX(-1)}
.tbl{width:100%;border-collapse:collapse;font-size:13.5px}.tbl th{color:var(--mute);font-weight:600;text-align:right;padding:8px 4px;border-bottom:.5px solid var(--line)}
.tbl td{padding:10px 4px;border-bottom:.5px solid var(--line)}.tbl td.n,.tbl th.n{text-align:center;font-variant-numeric:tabular-nums}
.toast{position:fixed;left:20px;right:20px;bottom:calc(100px + env(safe-area-inset-bottom));background:var(--glass);-webkit-backdrop-filter:blur(24px);backdrop-filter:blur(24px);color:var(--ink);border-radius:18px;padding:14px;font-size:14.5px;font-weight:600;text-align:center;opacity:0;transform:translateY(10px);transition:all .25s;pointer-events:none;z-index:9;box-shadow:0 10px 30px rgba(16,24,40,.18)}
.toast.show{opacity:1;transform:none}
.spin{width:26px;height:26px;border:3px solid var(--track);border-top-color:var(--accent);border-radius:50%;animation:sp .8s linear infinite;margin:34px auto}
@keyframes sp{to{transform:rotate(360deg)}}
.sw{width:51px;height:31px;border-radius:16px;background:#E4E6EC;border:0;position:relative;flex:none}.sw:after{content:"";position:absolute;top:2px;right:2px;width:27px;height:27px;border-radius:14px;background:#fff;box-shadow:0 2px 4px rgba(0,0,0,.2);transition:all .2s}
.sw.on{background:#34C759}.sw.on:after{right:22px}
.depts .dr{display:grid;grid-template-columns:5.5em minmax(0,1fr) 3em;gap:10px;align-items:center;padding:7px 0;font-size:13.5px}
.depts .dr span:last-child{text-align:left;font-weight:600}
.bg1{background:linear-gradient(160deg,#5B8CFF,#1F5EFF)}.bg2{background:linear-gradient(160deg,#2DD4BF,#0F766E)}.bg3{background:linear-gradient(160deg,#B79CFF,#7C3AED)}
.bg4{background:linear-gradient(160deg,#FFB547,#F5781E)}.bg5{background:linear-gradient(160deg,#FF8FC1,#DB2777)}.bg6{background:linear-gradient(160deg,#5EE6A8,#16A34A)}
.bg7{background:linear-gradient(160deg,#FFD66B,#C8992E)}.bg8{background:linear-gradient(160deg,#B6BCC8,#5B6472)}.bg9{background:linear-gradient(160deg,#6FD3FF,#0A84FF)}

@media(prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
.flipx{transform:scaleX(-1)}
.top{padding-bottom:4px}.t2{font-size:26px}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:12px 12px 0}
.kpi{background:var(--card);border-radius:18px;padding:10px 6px 9px;text-align:center;box-shadow:var(--shadow);border-top:3px solid var(--kc)}
.kpi b{display:block;font-size:24px;font-weight:700;line-height:1.15;color:var(--kc)}.kpi span{font-size:11.5px;color:var(--mute);font-weight:600}
.k-in{--kc:#16A34A}.k-late{--kc:#EA580C}.k-abs{--kc:#E5484D}.k-lv{--kc:#2563EB}
.reqbar{display:flex;align-items:center;gap:10px;width:calc(100% - 24px);margin:10px 12px 0;padding:10px 12px;border:0;border-radius:16px;background:linear-gradient(90deg,#FFF4DC,#FFE7B8);color:#7A4E00;text-align:right}
@media(prefers-color-scheme:dark){.reqbar{background:#2A2312;color:#FFD27A}}
.rb-n{min-width:32px;height:32px;border-radius:10px;background:#F59E0B;color:#fff;font-weight:700;display:flex;align-items:center;justify-content:center}
.rb-t{flex:1}.rb-t b{display:block;font-size:14.5px}.rb-t small{font-size:12px;opacity:.8}
.board{margin:12px 0 0;background:var(--card);border-radius:26px 26px 0 0;padding:14px 10px 16px;box-shadow:var(--shadow);min-height:60vh}
.bh{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:0 4px 10px}
.bh b{font-size:19px;font-weight:700;display:block}.bh small{font-size:12px;color:var(--mute);display:flex;align-items:center;gap:6px}
.live-dot{width:8px;height:8px;border-radius:4px;background:#16A34A;box-shadow:0 0 0 0 rgba(22,163,74,.5);animation:pulse 1.6s infinite}
@keyframes pulse{70%{box-shadow:0 0 0 7px rgba(22,163,74,0)}100%{box-shadow:0 0 0 0 rgba(22,163,74,0)}}
.bmode{display:flex;background:var(--card2);border-radius:11px;padding:3px;flex:none}
@media(prefers-color-scheme:light){.bmode{background:#ECEEF3}}
.bmode button{border:0;background:none;font-size:12px;font-weight:600;padding:6px 9px;border-radius:8px;color:var(--mute);white-space:nowrap}
.bmode .on{background:var(--card);color:var(--ink);box-shadow:0 1px 4px rgba(0,0,0,.12)}
.cols{display:grid;grid-auto-flow:column;grid-auto-columns:calc((100% - 16px)/3);gap:8px;overflow-x:auto;scroll-snap-type:x mandatory;align-items:start}
.cols::-webkit-scrollbar{display:none}
.col{scroll-snap-align:none;background:var(--card2);border-radius:18px;padding:6px;border-top:3px solid var(--dc)}
@media(prefers-color-scheme:light){.col{background:#F4F6FA}}
.col:nth-child(3n+1){scroll-snap-align:start}
.dh{padding:4px 3px 6px}
.dn{display:flex;align-items:center;gap:4px}.dn i{width:7px;height:7px;border-radius:4px;background:var(--dc);flex:none}
.dn b{font-size:13.5px;font-weight:700;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.dn span{font-size:11px;color:var(--mute);font-weight:600}
.dc{font-size:11px;color:var(--mute);margin-top:2px}.dc b{color:var(--dc);font-size:13px}
.dbar{height:5px;border-radius:3px;background:var(--track);margin:5px 0;overflow:hidden}.dbar i{display:block;height:100%;background:var(--dc);border-radius:3px}
.dp{display:flex;flex-wrap:wrap;gap:3px}.dp span{font-size:9.5px;font-weight:600;padding:1px 5px;border-radius:6px;white-space:nowrap}
.p-l{background:rgba(234,88,12,.12);color:#C2410C}.p-g{background:rgba(100,116,139,.14);color:var(--mute)}.p-n{background:rgba(229,72,77,.12);color:#E5484D}
.mc{display:block;width:100%;background:var(--card);border:0;border-radius:14px;padding:8px 6px 7px;margin-top:6px;text-align:center;box-shadow:0 1px 3px rgba(16,24,40,.06)}
.mc.left{opacity:.72}
.mn{display:block;font-size:12.5px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mr{position:relative;width:62px;height:62px;margin:5px auto 4px}.mr svg{width:62px;height:62px;transform:rotate(-90deg)}
.mr circle{fill:none;stroke-width:4.5;stroke-linecap:round}.mtr{stroke:var(--track)}
.mt{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;font-variant-numeric:tabular-nums;direction:ltr}
.min{display:flex;justify-content:space-between;align-items:center;font-size:10.5px;background:rgba(22,163,74,.1);color:#15803D;border-radius:7px;padding:2px 6px}
.min b{font-size:12px;font-variant-numeric:tabular-nums}
.mtag{display:block;margin-top:4px;font-size:10px;font-weight:600;border-radius:7px;padding:2px 0}
.mtag.lt{background:rgba(234,88,12,.12);color:#C2410C}.mtag.ok{background:rgba(37,99,235,.1);color:#2563EB}.mtag.gone{background:rgba(100,116,139,.14);color:var(--mute)}
.allg{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.allg .mc{margin-top:0;background:var(--card2)}
@media(prefers-color-scheme:light){.allg .mc{background:#F4F6FA}}
.pdots{display:flex;justify-content:center;gap:6px;margin-top:12px}.pdots i{width:7px;height:7px;border-radius:4px;background:var(--track);transition:all .2s}.pdots i.on{width:20px;background:var(--accent)}
.swipe{text-align:center;font-size:11.5px;color:var(--mute);margin-top:6px}
@media(min-width:700px){.cols{grid-auto-columns:calc((100% - 16px)/3)}.mr{width:76px;height:76px}.mr svg{width:76px;height:76px}.mt{font-size:13px}}

:root{--lux1:#0B1430;--lux2:#16244F;--gold:#D4AF5A;--gold2:#F2DC9B;--gold3:#B8893A}
header.lux{position:relative;overflow:hidden;color:#fff;padding:calc(env(safe-area-inset-top) + 14px) 16px 18px;border-radius:0 0 32px 32px;
 background:radial-gradient(120% 90% at 100% 0%,#24407F 0%,rgba(36,64,127,0) 55%),radial-gradient(90% 70% at 0% 100%,rgba(212,175,90,.22),rgba(212,175,90,0) 60%),linear-gradient(170deg,var(--lux2),var(--lux1) 70%);
 box-shadow:0 18px 40px rgba(11,20,48,.28)}
header.lux:before{content:"";position:absolute;inset:0;opacity:.07;pointer-events:none;
 background-image:radial-gradient(circle at 1px 1px,#fff 1px,transparent 0);background-size:16px 16px}
header.lux:after{content:"";position:absolute;left:0;right:0;bottom:0;height:2px;background:linear-gradient(90deg,transparent,var(--gold),transparent);opacity:.8}
header.lux>*{position:relative;z-index:1}
.lux .me{width:50px;height:50px;border-radius:25px;padding:2px;background:conic-gradient(from 210deg,var(--gold2),var(--gold3),var(--gold2),var(--gold))}
.lux .me span{width:100%;height:100%;border-radius:50%;background:var(--lux1);color:var(--gold2);display:flex;align-items:center;justify-content:center;font-weight:700;font-size:20px}
.lux .t1{color:var(--gold2);font-size:13px;opacity:.95}.lux .t2{color:#fff;font-size:24px;font-weight:700}
.lux .sub2{color:rgba(255,255,255,.7);font-size:12px;display:flex;align-items:center;gap:4px}.lux .sub2 svg{color:var(--gold)}
.lux .icb{background:rgba(255,255,255,.08);border:1px solid rgba(212,175,90,.45);color:var(--gold2);box-shadow:none}
.lux .icb .dot{border:2px solid var(--lux1)}
.today{margin-top:10px;font-size:12.5px;color:rgba(255,255,255,.65);letter-spacing:.2px}
.lux .kpis{margin:10px 0 0;gap:8px}
.lux .kpi{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);border-top:1px solid rgba(255,255,255,.12);-webkit-backdrop-filter:blur(12px);backdrop-filter:blur(12px);box-shadow:none;border-radius:18px;padding:10px 4px 9px}
.lux .kpi .ki{width:30px;height:30px;border-radius:10px;margin:0 auto 4px;display:flex;align-items:center;justify-content:center;color:var(--kc);background:color-mix(in srgb,var(--kc) 20%,transparent)}
.lux .kpi b{color:#fff;font-size:22px}.lux .kpi .kt{color:rgba(255,255,255,.72);font-size:11px;font-weight:600}
.lux .k-in{--kc:#4ADE80}.lux .k-late{--kc:#FDBA74}.lux .k-abs{--kc:#FCA5A5}.lux .k-lv{--kc:#93C5FD}
.qicons{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:4px;margin-top:14px}
.qicons button{background:none;border:0;display:flex;flex-direction:column;align-items:center;gap:6px;color:#fff}
.qic{position:relative;width:52px;height:52px;border-radius:18px;display:flex;align-items:center;justify-content:center;color:var(--lux1);
 background:linear-gradient(150deg,var(--gold2),var(--gold) 55%,var(--gold3));box-shadow:0 8px 18px rgba(212,175,90,.28),inset 0 1px 0 rgba(255,255,255,.6)}
.qic em{position:absolute;top:-5px;left:-5px;min-width:20px;height:20px;border-radius:10px;background:#E5484D;color:#fff;font-style:normal;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;padding:0 5px;border:2px solid var(--lux1)}
.qicons small{font-size:11.5px;font-weight:600;color:rgba(255,255,255,.88);white-space:nowrap}
.reqbar{background:linear-gradient(90deg,#FFF7E3,#FBE7B5);color:#6B4A0E;border:1px solid rgba(212,175,90,.5)}
.rb-n{background:linear-gradient(150deg,var(--gold),var(--gold3))}
.board{border-radius:28px;margin:12px 8px 0;border:1px solid rgba(212,175,90,.25)}
.bh b{font-size:20px;display:flex;align-items:center;gap:8px}
.bh b:before{content:"";width:4px;height:20px;border-radius:2px;background:linear-gradient(var(--gold2),var(--gold3))}
.bmode .on{background:var(--lux1);color:var(--gold2)}
.col{border-top:0;position:relative;overflow:hidden}
.col:before{content:"";position:absolute;top:0;left:0;right:0;height:3px;background:linear-gradient(90deg,var(--dc),color-mix(in srgb,var(--dc) 40%,var(--gold)))}
.mc{border:1px solid rgba(15,23,42,.05)}
.tabs{background:rgba(11,20,48,.9);border:1px solid rgba(212,175,90,.3)}
.tab{color:rgba(255,255,255,.55)}.tab.on{color:var(--lux1);background:linear-gradient(150deg,var(--gold2),var(--gold))}
.dot{border:2px solid var(--lux1)}

@media(prefers-color-scheme:dark){.reqbar{background:#241D0D;color:var(--gold2)}.mc{border-color:rgba(255,255,255,.04)}}
/* 101.1.0: طلبات «بموافقة المدير» */
.apr{padding:14px 14px 12px;transition:opacity .28s,transform .28s,max-height .32s,margin .32s,padding .32s;max-height:420px;overflow:hidden}
.apr.gone{opacity:0;transform:translateX(-30px);max-height:0;margin-top:0;padding-top:0;padding-bottom:0}
.apr .li{padding:0 0 10px;border:0}
.apr-open{display:block;width:100%;background:none;border:0;text-align:right;padding:0}
.chg{display:flex;align-items:center;gap:10px;background:var(--card2);border-radius:16px;padding:10px 12px;margin-bottom:12px}
@media(prefers-color-scheme:light){.chg{background:#F4F6FA}}
.chg .ct{flex:1;min-width:0;font-size:13.5px;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chg .cv{display:flex;align-items:center;gap:6px;flex:none;max-width:62%}
.ov{color:var(--red);text-decoration:line-through;font-size:13.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.nv{color:var(--green);font-weight:700;font-size:17px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.cv i{color:var(--mute);font-style:normal;font-size:12px}
.b3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.b3 .btn,.dact .btn{margin-top:0;height:44px;font-size:15px;border-radius:14px}
.okg{background:var(--green);color:#fff}.rjbtn{background:var(--red);color:#fff}.rj{background:rgba(229,72,77,.1);color:var(--red)}.lt{background:rgba(31,94,255,.08);color:var(--accent)}
@media(prefers-color-scheme:dark){.rj{background:rgba(229,72,77,.16)}.lt{background:rgba(91,140,255,.14)}}
.aprbar{display:flex;align-items:center;gap:10px;width:100%;margin-top:12px;padding:11px 12px;border:0;border-radius:18px;background:linear-gradient(90deg,#FFF1F1,#FFE3E3);color:#9B1C1C;text-align:right;border:1px solid rgba(229,72,77,.25)}
@media(prefers-color-scheme:dark){.aprbar{background:#2A1416;color:#FCA5A5}}
.aprbar .rb-n{background:linear-gradient(150deg,#F87171,#DC2626)}
.dhead{display:flex;align-items:center;gap:12px;padding:4px 20px 6px}
.dhead .av{width:54px;height:54px;border-radius:27px;font-size:22px}
.dhead b{display:block;font-size:24px;font-weight:700;line-height:1.25}.dhead span{font-size:13px;color:var(--mute)}
.dcard{padding:18px 18px 16px}
.dcard .k{font-size:13px;color:var(--mute)}.dcard .tt{font-size:17px;font-weight:700;margin-top:3px;line-height:1.5}
.bigchg{display:flex;align-items:center;justify-content:center;gap:14px;margin:18px 0 14px;padding-bottom:16px;border-bottom:.5px solid var(--line);flex-wrap:wrap}
.bigchg .ov{font-size:24px;max-width:none;white-space:normal}.bigchg .nv{font-size:38px;max-width:none;white-space:normal;line-height:1.15}
.bigchg i{font-style:normal;color:var(--mute);font-size:20px}
.bigchg.long .ov{font-size:17px}.bigchg.long .nv{font-size:22px}
.why{padding-top:10px;font-size:14px;color:var(--mute);line-height:1.7}.why b{color:var(--ink);font-weight:600}
.dact{position:fixed;left:0;right:0;bottom:0;background:var(--card);border-radius:28px 28px 0 0;padding:16px 16px calc(16px + env(safe-area-inset-bottom));box-shadow:0 -10px 30px rgba(16,24,40,.12);z-index:6}
.dact .btn{height:52px;font-size:17px;margin-top:10px}.dact .btn:first-child{margin-top:0}
.dact .two{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}.dact .two .btn{margin-top:0}
.dpad{height:250px}
.sheetbg{position:fixed;inset:0;background:rgba(10,22,48,.42);z-index:8;display:flex;align-items:flex-end;opacity:0;transition:opacity .2s}
.sheetbg.show{opacity:1}
.sheet{width:100%;background:var(--card);border-radius:28px 28px 0 0;padding:10px 16px calc(16px + env(safe-area-inset-bottom));transform:translateY(30px);transition:transform .22s}
.sheetbg.show .sheet{transform:none}
.sheet .grab{width:38px;height:5px;border-radius:3px;background:var(--track);margin:0 auto 12px}
.sheet h3{font-size:21px;font-weight:700}.sheet .sub{font-size:13px;color:var(--mute);margin-top:4px}
.sheet label{display:block;font-size:14px;font-weight:600;margin-top:14px}
.sheet textarea{display:block;width:100%;min-height:86px;border:0;border-radius:14px;background:var(--card2);padding:12px 14px;font:inherit;font-size:16px;margin-top:8px;outline:0;resize:none;color:inherit}
.sheet .btn{height:52px}
.toast.okt{background:#16A34A;color:#fff}.toast.bad{background:#DC2626;color:#fff}
.toast.okt,.toast.bad{top:calc(env(safe-area-inset-top) + 12px);bottom:auto;transform:translateY(-10px)}.toast.okt.show,.toast.bad.show{transform:none}
.aprbar small{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.aprbar .rb-t{min-width:0}
.done-ic{display:inline-flex;vertical-align:middle;margin-left:6px}
"""

JS = r"""
"use strict";
const $=s=>document.querySelector(s), app=$("#app");
let CSRF="", ME=null, PERMS=[], TAB="home", TIMER=null, COUNT=0, APRN=0, APR=null;
const esc=s=>String(s==null?"":s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const ICON={door:'<path d="M5 21V4a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v17"/><path d="M3 21h18"/><path d="M15 12h.01"/>',home:'<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/>',inbox:'<path d="M4 4h16v16H4z"/><path d="M4 14h5l1 3h4l1-3h5"/>',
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
Object.assign(ICON,{userin:'<circle cx="10" cy="8" r="3.6"/><path d="M3.5 20c.8-3.7 3.4-5.6 6.5-5.6 1.4 0 2.7.4 3.8 1.1"/><path d="M15.5 18l2 2 4-4.5"/>',
alarm:'<circle cx="12" cy="13" r="7.5"/><path d="M12 9.5V13l2.5 1.8M5 4.5 2.8 6.6M19 4.5l2.2 2.1"/>',
userx:'<circle cx="10" cy="8" r="3.6"/><path d="M3.5 20c.8-3.7 3.4-5.6 6.5-5.6 1.4 0 2.7.4 3.8 1.1"/><path d="M16.5 15.5l4.5 4.5M21 15.5l-4.5 4.5"/>',
plane:'<path d="M10.5 13.5 3 11l1.5-1.5 8 .5 4.5-5c1-1 2.6-1.2 3.3-.5s.5 2.3-.5 3.3l-5 4.5.5 8L13.8 21l-2.5-7.5z"/>',
wallet:'<rect x="3" y="6" width="18" height="13" rx="3"/><path d="M3 10h18M16 14.5h2"/>',
crown:'<path d="M3 8l4.5 4L12 5l4.5 7L21 8l-2 11H5z"/>',
shieldok:'<path d="M12 3l7.5 3v5.5c0 4.6-3.2 8.3-7.5 9.5-4.3-1.2-7.5-4.9-7.5-9.5V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>'});

const ic=(n,s=22,w=1.9)=>'<svg width="'+s+'" height="'+s+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="'+w+'" stroke-linecap="round" stroke-linejoin="round">'+(ICON[n]||"")+'</svg>';
const COLORS=["bg1","bg2","bg3","bg4","bg5","bg6","bg7","bg8","bg9"];
const av=(name,id)=>'<div class="av '+COLORS[Math.abs(Number(id)||String(name).length)%COLORS.length]+'">'+esc(String(name||"؟").trim().charAt(0))+'</div>';
const has=p=>PERMS.indexOf(p)>=0;
const MONTHS=["كانون الثاني","شباط","آذار","نيسان","أيار","حزيران","تموز","آب","أيلول","تشرين الأول","تشرين الثاني","كانون الأول"];
const monthName=ym=>{const a=String(ym||"").split("-");return a.length>1?MONTHS[Number(a[1])-1]+" "+a[0]:esc(ym)};
const dt=s=>'<bdi>'+esc(s)+'</bdi>';
function toast(t,k){const e=$("#toast");e.textContent=t;e.classList.remove("okt","bad");if(k)e.classList.add(k);e.classList.add("show");clearTimeout(e._t);e._t=setTimeout(()=>e.classList.remove("show"),2600)}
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
    '<input class="field" id="u" value="'+esc(info.user)+'" readonly autocomplete="username"><input class="field" id="p" type="password" placeholder="كلمة المرور" autocomplete="current-password">'+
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
  authShell('<div class="big-ico">'+ic("face",40)+'</div><h2 class="center">'+esc(st.company||"AUREX HR PRO")+'</h2><p class="muted center">ادخل بالوجه أو البصمة</p><button class="btn primary" id="go">'+ic("face",22)+' دخول</button>'+(st.pw_login?'<button class="btn ghost" id="pw">الدخول بكلمة المرور</button>':'')+secureLine);
  $("#go").onclick=async()=>{const b=$("#go");busy(b,true,"بانتظار الوجه أو البصمة…");
    try{const o=await api("/api/passkey/login-options",{});
      const a=await navigator.credentials.get({publicKey:{challenge:b64uToBuf(o.challenge),rpId:o.rpId,timeout:o.timeout,userVerification:"required",allowCredentials:o.allowCredentials.map(x=>({type:x.type,id:b64uToBuf(x.id)}))}});
      const r=await api("/api/passkey/login",{id:a.id,response:{clientDataJSON:bufToB64u(a.response.clientDataJSON),authenticatorData:bufToB64u(a.response.authenticatorData),signature:bufToB64u(a.response.signature)}});
      CSRF=r.csrf;afterLogin()}
    catch(e){busy(b,false,ic("face",22)+" دخول");toast(e.name==="NotAllowedError"?"تم الإلغاء":e.message)}};
  if($("#pw"))$("#pw").onclick=()=>pwScreen(st);
}
function pwScreen(st){
  authShell('<h2>تسجيل الدخول</h2><p class="muted">بحساب مستخدم البرنامج نفسه</p><input class="field" id="u" value="'+esc(st.user||"")+'" autocomplete="username" autocapitalize="none"><input class="field" id="p" type="password" placeholder="كلمة المرور" autocomplete="current-password"><button class="btn primary" id="go">دخول</button>'+secureLine);
  const go=async()=>{const b=$("#go");busy(b,true,"جارٍ الدخول…");
    try{const r=await api("/api/login",{u:$("#u").value,p:$("#p").value});CSRF=r.csrf;if(r.need_passkey)return passkeySetup();afterLogin()}
    catch(e){busy(b,false,"دخول");toast(e.message);if(e.code==="use_passkey")start()}};
  $("#go").onclick=go;$("#p").onkeydown=e=>{if(e.key==="Enter")go()};
}
async function afterLogin(){
  try{ME=await api("/api/me");CSRF=ME.csrf;const mm=await m("me");PERMS=mm.perms||[];ME.currency=mm.currency||"";ME.company=ME.company||mm.company}
  catch(e){return start()}
  if(!standalone()&&!localStorage.getItem("install_seen"))return installHint();
  route();
}
function route(){
  const h=location.hash.replace("#","");
  if(/^apr/.test(h)){const id=h.split("/")[1];shell("home");return id?aprDetail(+id):aprView()}
  shell(h||"home");
}
window.addEventListener("hashchange",()=>{if(ME&&CSRF&&/^#apr/.test(location.hash))route()});
function installHint(){
  authShell('<h2>أضفه للشاشة الرئيسية</h2><p class="muted">حتى يفتح متل التطبيق وتوصلك الإشعارات:</p><ol class="steps"><li>اضغط زر المشاركة '+ic("share",18)+' أسفل Safari</li><li>اختر «إضافة إلى الشاشة الرئيسية»</li><li>افتح AUREX HR من أيقونته الجديدة</li></ol><button class="btn ghost" id="go">لاحقاً، تابع من Safari</button>');
  $("#go").onclick=()=>{localStorage.setItem("install_seen","1");shell("home")};
}

// ---------------------------------------------------------------- الهيكل والشريط السفلي
function shell(tab){
  TAB=["home","inbox","emps","reports","more"].indexOf(tab)>=0?tab:"home";
  const t=[["home","home","الرئيسية"],["inbox","inbox","الطلبات"],["emps","users","الموظفون"],["reports","chart","التقارير"],["more","grid","المزيد"]];
  app.innerHTML='<div class="shell" id="view"></div><nav class="tabs">'+t.map(x=>'<button class="tab'+(x[0]===TAB?" on":"")+'" data-t="'+x[0]+'">'+(x[0]==="inbox"&&(COUNT+APRN)?'<span class="dot">'+(COUNT+APRN)+'</span>':"")+ic(x[1],25)+x[2]+'</button>').join("")+'</nav>';
  app.querySelectorAll(".tab").forEach(b=>b.onclick=()=>{history.replaceState(null,"","#"+b.dataset.t);shell(b.dataset.t)});
  clearInterval(TIMER);
  ({home:home,inbox:inbox,emps:emps,reports:reports,more:more})[TAB]();
  if(TAB==="home"||TAB==="inbox")TIMER=setInterval(()=>{if(!document.hidden)({home:home,inbox:inbox})[TAB](true)},30000);
}
const view=()=>$("#view");
const loading=()=>'<div class="spin"></div>';
function setCount(n,a){COUNT=n||0;if(a!=null)APRN=a||0;const k=COUNT+APRN,t=app.querySelector('.tab[data-t="inbox"]');if(t){const d=t.querySelector(".dot");if(d)d.remove();if(k)t.insertAdjacentHTML("afterbegin",'<span class="dot">'+k+'</span>')}
  const b=$("#bd");if(b){b.hidden=!k;b.textContent=k}}
const aprLoad=()=>m("approvals").catch(()=>({items:[],snoozed:[],count:0,can:false}));
function greet(){const h=new Date().getHours();return h<12?"صباح الخير":"مساء الخير"}
function fail(e){view().insertAdjacentHTML("beforeend",'<div class="card empty">'+esc(e.message)+'</div>')}

// ---------------------------------------------------------------- الرئيسية

function home(quiet){
  if(!quiet){const d=new Date(),DAYS=["الأحد","الاثنين","الثلاثاء","الأربعاء","الخميس","الجمعة","السبت"];
    view().innerHTML='<header class="lux"><div class="hdr"><div class="who"><div class="me"><span>'+esc(String(ME.name||"").charAt(0))+'</span></div><div><div class="t1">'+greet()+'</div><div class="t2">'+esc(ME.name)+'</div><div class="sub2">'+ic("crown",13,2)+' '+esc(ME.company||"")+'</div></div></div><button class="icb" id="bell">'+ic("bell",22)+'<span class="dot" id="bd" hidden></span></button></div>'+
    '<div class="today">'+DAYS[d.getDay()]+' · <bdi>'+d.getDate()+' '+monthName(d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0"))+'</bdi></div><div class="kpis" id="kp"></div><nav class="qicons" id="qi"></nav></header><div id="hb">'+loading()+'</div>'}
  if($("#bell"))$("#bell").onclick=()=>shell("inbox");
  return homeLoad(quiet);
}
let BOARD_MODE="dept", BOARD_TICK=null;
async function homeLoad(quiet){
  try{
    const [now,ib,live,ap]=await Promise.all([m("now"),has("requests")?m("inbox"):Promise.resolve({count:0}),has("live")?m("live?period=month"):Promise.resolve(null),aprLoad()]);
    APR=ap;setCount(ib.count,ap.count);
    const it=live&&live.items?live.items:[], srv=live&&live.now?Date.parse(live.now.replace(" ","T")):NaN;
    it.forEach(x=>{if(x.state==="in"&&x.open_from&&!isNaN(srv)){const o=Date.parse(x.open_from.replace(" ","T"));if(!isNaN(o))x.today_sec=Math.max(0,(x.closed_sec||0)+(srv-o)/1000)}});
    const leave=live&&live.totals?live.totals.leave:0;
    const lateN=it.filter(x=>x.late>0&&(x.state==="in"||x.state==="left")).length||now.late||0;
    const inside=it.filter(x=>x.state==="in").length||now.inside||0, left=it.filter(x=>x.state==="left").length;
    if($("#kp"))$("#kp").innerHTML=kpi(inside,"موجود الآن","k-in","userin")+kpi(lateN,"تأخروا","k-late","alarm")+kpi(now.absent||0,"غائب","k-abs","userx")+kpi(leave||0,"إجازة","k-lv","plane");
    const Q=[["shieldok","الموافقات","apr",ap.count,ap.can?"":"-"],["inbox","الطلبات","inbox",ib.count,"requests"],["sync","سحب البصمات","pull",0,"devices"],["chart","التقارير","reports",0,"reports"],["users","الموظفون","emps",0,"employees"],["door","الأبواب","doors",0,"doors"],["dev","الأجهزة","devs",0,"devices"]].filter(q=>q[4]===""||has(q[4])).slice(0,5);
    if($("#qi")){$("#qi").innerHTML=Q.map(q=>'<button data-q="'+q[2]+'"><span class="qic">'+ic(q[0],23,1.9)+(q[3]?'<em>'+q[3]+'</em>':'')+'</span><small>'+q[1]+'</small></button>').join("");
      $("#qi").querySelectorAll("button").forEach(b=>b.onclick=async()=>{const k=b.dataset.q;if(k==="inbox"||k==="reports"||k==="emps")return shell(k);if(k==="devs")return devicesView();if(k==="doors")return doorsView();if(k==="apr")return aprView();try{await m("devices/pull",{});toast("بدأ سحب البصمات من الأجهزة")}catch(e){toast(e.message)}})}
    let h='';
    if(ap.count)h+='<div class="page">'+aprBar(ap)+'</div>';
    h+='<section class="board"><div class="bh"><div><b>المداومون الآن</b><small><span class="live-dot"></span>'+inside+' موجودون · '+left+' انصرفوا</small></div>'+
       '<div class="bmode"><button data-m="dept"'+(BOARD_MODE==="dept"?' class="on"':'')+'>حسب الأقسام</button><button data-m="all"'+(BOARD_MODE==="all"?' class="on"':'')+'>كل الموظفين</button></div></div>'+
       '<div id="bb"></div></section>';
    $("#hb").innerHTML=h;
    if($("#goin"))$("#goin").onclick=()=>shell("inbox");
    if($("#goapr"))$("#goapr").onclick=()=>aprView();
    $("#hb").querySelectorAll(".bmode button").forEach(b=>b.onclick=()=>{BOARD_MODE=b.dataset.m;$("#hb").querySelectorAll(".bmode button").forEach(x=>x.classList.toggle("on",x===b));drawBoard(it)});
    if(!live)$("#bb").innerHTML='<div class="card empty">حسابك لا يملك صلاحية لوحة الدوام المباشرة</div>';else drawBoard(it);
    clearInterval(BOARD_TICK); const t0=Date.now();
    BOARD_TICK=setInterval(()=>{if(!document.querySelector(".board")){clearInterval(BOARD_TICK);return}
      const dt=Math.floor((Date.now()-t0)/1000);document.querySelectorAll(".mc[data-run]").forEach(c=>{const s=+c.dataset.sec+dt,q=c.querySelector(".mt");if(q)q.textContent=clock(s);const a=c.querySelector(".ma");if(a)a.setAttribute("stroke-dasharray",arcLen(s,+c.dataset.req))})},1000);
  }catch(e){if(!quiet){$("#hb").innerHTML="";fail(e)}}
}
function kpi(n,t,c,i){return '<div class="kpi '+c+'"><span class="ki">'+ic(i,18,2)+'</span><b>'+n+'</b><span class="kt">'+t+'</span></div>'}
function clock(s){s=Math.max(0,s|0);return Math.floor(s/3600)+":"+String(Math.floor(s%3600/60)).padStart(2,"0")+":"+String(s%60).padStart(2,"0")}
const RC=2*Math.PI*19;
function arcLen(s,req){const p=Math.min(1,s/((req||8)*3600));return (RC*p).toFixed(1)+" "+RC.toFixed(1)}
const DCOL=["#16A34A","#2563EB","#0D9488","#7C3AED","#EA580C","#DB2777","#0284C7","#CA8A04"];
function mini(x,col){
  const run=x.state==="in", sec=x.today_sec||0, req=x.day_req||8;
  let tag=x.late>0?'<span class="mtag lt">متأخر '+x.late+' د</span>':'<span class="mtag ok">بالوقت</span>';
  if(x.state==="left")tag='<span class="mtag gone">انصرف '+esc(x.last||"")+'</span>';
  return '<button class="mc'+(x.state==="left"?" left":"")+'" data-e="'+x.id+'"'+(run?' data-run="1"':'')+' data-sec="'+sec+'" data-req="'+req+'">'+
    '<b class="mn">'+esc(x.name)+'</b>'+
    '<div class="mr"><svg viewBox="0 0 46 46"><circle cx="23" cy="23" r="19" class="mtr"/><circle cx="23" cy="23" r="19" class="ma" stroke="'+(x.state==="left"?"#9CA3AF":col)+'" stroke-dasharray="'+arcLen(sec,req)+'"/></svg><span class="mt">'+clock(sec)+'</span></div>'+
    '<div class="min"><span>دخول</span><b>'+esc(x.first||"-")+'</b></div>'+tag+'</button>';
}
function drawBoard(it){
  const bb=$("#bb"); if(!bb)return;
  const on=it.filter(x=>x.state==="in"||x.state==="left").sort((a,b)=>(a.state==="left")-(b.state==="left")||(a.first||"").localeCompare(b.first||""));
  if(!on.length){bb.innerHTML='<div class="card empty">لم يبصم أحد اليوم بعد</div>';return}
  if(BOARD_MODE==="all"){
    bb.innerHTML='<div class="allg">'+on.map(x=>mini(x,"#2563EB")).join("")+'</div>';
  }else{
    const D={};it.forEach(x=>{const k=x.dept||"بلا قسم";(D[k]=D[k]||{all:[],on:[]}).all.push(x);if(x.state==="in"||x.state==="left")D[k].on.push(x)});
    const keys=Object.keys(D).sort((a,b)=>D[b].on.length-D[a].on.length);
    bb.innerHTML='<div class="cols" id="cols">'+keys.map((k,i)=>{const d=D[k],col=DCOL[i%DCOL.length],n=d.on.filter(x=>x.state==="in").length,
        late=d.on.filter(x=>x.late>0).length,gone=d.on.filter(x=>x.state==="left").length,none=d.all.length-d.on.length,pct=Math.round(100*d.on.length/d.all.length);
      const list=d.on.slice().sort((a,b)=>(a.state==="left")-(b.state==="left")||(a.first||"").localeCompare(b.first||""));
      return '<div class="col" data-dc="'+col+'"><div class="dh"><div class="dn"><i></i><b>'+esc(k)+'</b><span>'+pct+'%</span></div>'+
        '<div class="dc"><b>'+n+'</b> مداومين من '+d.all.length+'</div><div class="dbar"><i data-w="'+pct+'"></i></div>'+
        '<div class="dp"><span class="p-l">تأخروا '+late+'</span><span class="p-g">انصرفوا '+gone+'</span><span class="p-n">غير مداومين '+none+'</span></div></div>'+
        list.map(x=>mini(x,col)).join("")+'</div>'}).join("")+'</div>'+
      (keys.length>3?'<div class="pdots" id="pd">'+Array.from({length:Math.ceil(keys.length/3)},(_,i)=>'<i'+(i?'':' class="on"')+'></i>').join("")+'</div><div class="swipe">اسحب لباقي الأقسام</div>':'');
    const c=$("#cols");if(c&&keys.length>3)c.addEventListener("scroll",()=>{const p=Math.round(Math.abs(c.scrollLeft)/c.clientWidth);document.querySelectorAll("#pd i").forEach((x,i)=>x.classList.toggle("on",i===p))},{passive:true});
  }
  bb.querySelectorAll("[data-dc]").forEach(e=>e.style.setProperty("--dc",e.dataset.dc));
  bb.querySelectorAll("[data-w]").forEach(e=>e.style.width=e.dataset.w+"%");
  bb.querySelectorAll("[data-e]").forEach(b=>b.onclick=()=>empCard(b.dataset.e));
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
  if(!has("requests")){view().innerHTML='<div class="ptitle"><b>الطلبات</b></div><div class="page" id="apb"></div><div class="page"><div class="card empty">حسابك لا يملك صلاحية طلبات الموظفين</div></div>';
    const ap=await aprLoad();APR=ap;setCount(0,ap.count);if(ap.count){$("#apb").innerHTML=aprBar(ap);$("#goapr").onclick=()=>aprView()}return}
  if(!quiet)view().innerHTML='<div class="ptitle"><b>الطلبات</b><span class="pill r" id="cnt"></span></div><div class="seg" id="seg"></div><div class="page" id="ib">'+loading()+'</div>';
  try{
    const [ib,ap]=await Promise.all([m("inbox"),aprLoad()]);APR=ap;setCount(ib.count,ap.count);$("#cnt").textContent=ib.count?ib.count+" بانتظارك":"";
    if(!$("#apb"))$("#ib").insertAdjacentHTML("beforebegin",'<div class="page" id="apb"></div>');
    $("#apb").innerHTML=ap.count?aprBar(ap):"";if($("#goapr"))$("#goapr").onclick=()=>aprView();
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
  return '<div class="card req k-'+k+'">'+(k==="loans"&&x.amount!=null?'<div class="big">'+esc(money(x.amount))+'</div>':'')+'<div class="li">'+av(who,x.emp_id||x.id)+'<div class="nm"><b>'+esc(who)+'</b><span>'+dt(x.created||"")+'</span></div><span class="pill b">'+KINDS[k]+'</span></div><div class="meta">'+meta+'</div>'+
    '<div class="btns"><button class="btn ok" data-a="approve" data-k="'+k+'" data-i="'+x.id+'">'+ic("check",19,2.6)+'موافقة</button><button class="btn danger" data-a="reject" data-k="'+k+'" data-i="'+x.id+'">'+ic("x",17,2.6)+'رفض</button></div></div>';
}
async function decide(k,id,act,btn){
  let reply="";
  if(act==="reject"){reply=prompt("سبب الرفض (اختياري):","");if(reply===null)return}
  btn.disabled=true;
  try{const r=await m("inbox/"+k+"/"+id,{action:act,reply:reply||""});toast(r.already?"تمت معالجة الطلب مسبقاً":(act==="approve"?"تمت الموافقة":"تم الرفض"));inbox()}
  catch(e){btn.disabled=false;toast(e.message)}
}

// ---------------------------------------------------------------- 101.1.0: طلبات «بموافقة المدير»
function arAgo(n,one,two,few){return n===1?one:n===2?two:(n>=3&&n<=10?n+" "+few:n+" "+one)}
function ago(mins){mins=Math.max(0,mins|0);if(mins<1)return "الآن";
  if(mins<60)return "منذ "+arAgo(mins,"دقيقة","دقيقتين","دقائق");const h=Math.floor(mins/60);
  if(h<24)return "منذ "+arAgo(h,"ساعة","ساعتين","ساعات");return "منذ "+arAgo(Math.floor(h/24),"يوم","يومين","أيام")}
function aprBar(ap){const n=ap.count;return '<button class="aprbar" id="goapr"><span class="rb-n">'+n+'</span><span class="rb-t"><b>'+(n===1?"طلب تعديل بانتظار قرارك":n===2?"طلبا تعديل بانتظار قرارك":n+" طلبات تعديل بانتظار قرارك")+'</b><small>'+esc(ap.items.slice(0,3).map(x=>x.title).join("، "))+'</small></span>'+ic("chev",18,2.4)+'</button>'}
function chg(x){return '<span class="cv">'+(x.old?'<span class="ov">'+esc(x.old)+'</span><i>←</i>':'')+'<span class="nv">'+esc(x.new||"-")+'</span></span>'}
let APRF="now";
function aprCard(x){
  return '<div class="card apr" id="apr-'+x.id+'"><button class="apr-open" data-d="'+x.id+'"><div class="li">'+av(x.who,x.usr&&x.usr.length)+'<div class="nm"><b>'+esc(x.who)+'</b><span>'+esc(x.op_label)+' · '+ago(x.wait_min)+'</span></div>'+(x.snoozed_until?'<span class="pill s">حتى '+dt(String(x.snoozed_until).slice(11,16))+'</span>':'')+'</div>'+
    '<div class="chg"><span class="ct">'+esc(x.title)+'</span>'+chg(x)+'</div></button>'+
    '<div class="b3"><button class="btn okg" data-a="approve" data-i="'+x.id+'">موافقة</button><button class="btn rj" data-a="reject" data-i="'+x.id+'">رفض</button><button class="btn lt" data-a="later" data-i="'+x.id+'">لاحقاً</button></div></div>'}
async function aprView(quiet){
  clearInterval(TIMER);
  if(!quiet){view().innerHTML='<button class="back" id="bk">'+ic("chev",20,2.4)+' الطلبات</button><div class="ptitle"><b>طلبات الموافقة</b><span class="pill r" id="acnt"></span></div><div class="seg" id="aseg"></div><div class="page" id="al">'+loading()+'</div>';
    $("#bk").onclick=()=>{history.replaceState(null,"","#inbox");shell("inbox")};window.scrollTo(0,0);
    TIMER=setInterval(()=>{if(!document.hidden&&$("#al"))aprView(true)},30000)}
  try{const ap=await m("approvals");APR=ap;setCount(COUNT,ap.count);
    $("#acnt").textContent=ap.count?ap.count+" بانتظارك":"";
    $("#aseg").innerHTML='<button data-f="now" class="'+(APRF==="now"?"on":"")+'">بانتظار القرار</button><button data-f="later" class="'+(APRF==="later"?"on":"")+'">مؤجّلة'+(ap.snoozed.length?" ("+ap.snoozed.length+")":"")+'</button>';
    $("#aseg").querySelectorAll("button").forEach(b=>b.onclick=()=>{APRF=b.dataset.f;aprView()});
    const l=APRF==="later"?ap.snoozed:ap.items;
    $("#al").innerHTML=l.length?l.map(aprCard).join(""):'<div class="card empty">'+ic("check",30)+'<br>'+(APRF==="later"?"لا توجد طلبات مؤجّلة":"لا توجد طلبات بانتظار قرارك")+'</div>';
    aprWire($("#al"),l)}
  catch(e){if(!quiet){$("#al").innerHTML="";fail(e)}}
}
function aprWire(root,l){
  root.querySelectorAll("[data-d]").forEach(b=>b.onclick=()=>aprDetail(+b.dataset.d,l.find(x=>x.id===+b.dataset.d)));
  root.querySelectorAll("[data-a]").forEach(b=>b.onclick=()=>{const x=l.find(y=>y.id===+b.dataset.i);
    if(b.dataset.a==="approve")return aprDecide(x,"approve",{},b);
    if(b.dataset.a==="reject")return rejectSheet(x,b);
    laterSheet(x,b)})
}
function sheet(inner){const d=document.createElement("div");d.className="sheetbg";d.innerHTML='<div class="sheet"><div class="grab"></div>'+inner+'</div>';document.body.appendChild(d);
  requestAnimationFrame(()=>d.classList.add("show"));d.onclick=e=>{if(e.target===d)close()};
  function close(){d.classList.remove("show");setTimeout(()=>d.remove(),220)}d.close=close;return d}
function rejectSheet(x,btn){
  const d=sheet('<h3>رفض الطلب</h3><div class="sub">'+esc(x.title)+(x.old||x.new?' · '+esc(x.old||"-")+' ← '+esc(x.new||"-"):'')+'</div><label>سبب الرفض (اختياري)</label><textarea id="rr" maxlength="400"></textarea><button class="btn rjbtn" id="rgo">تأكيد الرفض</button><button class="btn ghost" id="rno">رجوع</button>');
  const go=d.querySelector("#rgo");
  d.querySelector("#rno").onclick=d.close;
  go.onclick=async()=>{go.disabled=true;const ok=await aprDecide(x,"reject",{reason:d.querySelector("#rr").value.trim()},btn);if(ok)d.close();else go.disabled=false}
}
function laterSheet(x,btn){
  const d=sheet('<h3>تذكير لاحقاً</h3><div class="sub">يختفي الطلب من قائمتك ويعود في الوقت المحدد</div>'+
    [["10m","بعد 10 دقائق"],["1h","بعد ساعة"],["shift","نهاية الدوام"],["tomorrow","صباح الغد"]].map(w=>'<button class="btn lt" data-w="'+w[0]+'">'+w[1]+'</button>').join("")+'<button class="btn ghost" id="lno">إلغاء</button>');
  d.querySelector("#lno").onclick=d.close;
  d.querySelectorAll("[data-w]").forEach(b=>b.onclick=async()=>{b.disabled=true;if(await aprDecide(x,"snooze",{when:b.dataset.w},btn))d.close();else b.disabled=false})
}
async function aprDecide(x,act,extra,btn){
  if(btn)btn.disabled=true;
  try{const r=await m("approvals/"+x.id,Object.assign({action:act},extra||{}));
    if(r.already)toast("تم البت في هذا الطلب مسبقاً: "+(r.status_label||""));
    else if(act==="approve")toast("تمت الموافقة وتطبيق التعديل","okt");
    else if(act==="reject")toast("تم رفض الطلب","bad");
    else toast("سيعود التذكير "+({"10m":"بعد 10 دقائق","1h":"بعد ساعة","shift":"في نهاية الدوام","tomorrow":"صباح الغد"}[extra.when]||""));
    const c=$("#apr-"+x.id);
    if(c){c.classList.add("gone");setTimeout(()=>{c.remove();aprView(true)},340)}
    else if($("#dview")){setTimeout(()=>{history.replaceState(null,"","#apr");aprView()},act==="snooze"?600:900)}
    return true}
  catch(e){if(btn)btn.disabled=false;toast(e.message,"bad");return false}
}
async function aprDetail(id,x){
  clearInterval(TIMER);
  view().innerHTML='<button class="back" id="bk">'+ic("chev",20,2.4)+' طلبات الموافقة</button><div id="dview">'+loading()+'</div>';
  $("#bk").onclick=()=>{history.replaceState(null,"","#apr");aprView()};window.scrollTo(0,0);
  if(!x){try{const ap=await m("approvals");APR=ap;setCount(COUNT,ap.count);x=ap.items.concat(ap.snoozed).find(y=>y.id===id)}catch(e){$("#dview").innerHTML="";return fail(e)}}
  if(!x){$("#dview").innerHTML='<div class="page"><div class="card empty">'+ic("check",30)+'<br>تم البت في هذا الطلب أو لم يعد بانتظار قرارك</div></div>';return}
  const long=String(x.old).length>8||String(x.new).length>8;
  $("#dview").innerHTML='<div class="dhead">'+av(x.who,x.usr&&x.usr.length)+'<div><b>'+esc(x.who)+'</b><span>طلب '+esc(x.op_label)+' · '+ago(x.wait_min)+'</span></div></div>'+
    '<div class="page"><div class="card dcard"><div class="k">'+esc(x.op_label)+'</div><div class="tt">'+esc(x.title)+'</div>'+
    ((x.old||x.new)?'<div class="bigchg'+(long?" long":"")+'">'+(x.old?'<span class="ov">'+esc(x.old)+'</span><i>←</i>':'')+'<span class="nv">'+esc(x.new||"-")+'</span></div>':'')+
    '<div class="why"><b>السبب:</b> '+esc(x.reason||"-")+'</div><div class="why"><b>وقت الطلب:</b> '+dt(String(x.created).slice(0,16))+'</div></div><div class="dpad"></div></div>'+
    '<div class="dact"><button class="btn okg" id="dok">'+ic("check",20,2.6)+' موافقة</button><button class="btn rj" id="drj">'+ic("x",18,2.6)+' رفض</button><div class="two"><button class="btn lt" id="d10">بعد 10 دقائق</button><button class="btn lt" id="d1h">بعد ساعة</button></div></div>';
  $("#dok").onclick=()=>aprDecide(x,"approve",{},$("#dok"));
  $("#drj").onclick=()=>rejectSheet(x,$("#drj"));
  $("#d10").onclick=()=>aprDecide(x,"snooze",{when:"10m"},$("#d10"));
  $("#d1h").onclick=()=>aprDecide(x,"snooze",{when:"1h"},$("#d1h"));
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
  if(has("doors"))items.push(["door","الأبواب","bg7","doors"]);
  if(has("devices"))items.push(["dev","أجهزة البصمة","bg8","devices"]);
  if(has("server"))items.push(["server","حالة النظام","bg1","system"]);
  view().innerHTML='<div class="ptitle"><b>المزيد</b></div><div class="page"><div class="grid3">'+items.map(x=>'<button class="gi" data-g="'+x[3]+'"><div class="gt '+x[2]+'">'+ic(x[0],24,2)+'</div>'+x[1]+'</button>').join("")+'</div>'+
   '<div class="card"><div class="ch"><b>هذا الآيفون</b></div><div class="li"><div class="nm"><b>الدخول بالوجه أو البصمة</b><span>'+(ME.bio?"مفعّل":"غير مفعّل")+'</span></div><span class="pill '+(ME.bio?"g":"s")+'">'+(ME.bio?"مفعّل":"لا")+'</span></div>'+
   '<div class="li"><div class="nm"><b>الإشعارات</b><span id="pst">'+(ME.push?"مفعّلة على هذا الآيفون":"تصلك الطلبات الجديدة والتنبيهات فوراً")+'</span></div><button class="sw'+(ME.push?" on":"")+'" id="psw"></button></div></div>'+
   '<div class="card"><div class="kv"><span>الحساب</span><b>'+esc(ME.user)+'</b></div><div class="kv"><span>الجهاز</span><b>'+esc(ME.device)+'</b></div></div>'+
   '<button class="btn danger" id="out">'+ic("logout",20)+' تسجيل الخروج</button><div class="secure">'+ic("lock",15,2.2)+' اتصال مشفّر · AUREX HR PRO</div></div>';
  view().querySelectorAll("[data-g]").forEach(b=>b.onclick=()=>({live:async()=>liveAll(await m("live?period=month")),devices:devicesView,doors:doorsView,system:systemView})[b.dataset.g]());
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
async function doorsView(){
  view().innerHTML='<button class="back" id="bk">'+ic("chev",20,2.4)+' المزيد</button><div class="ptitle"><b>الأبواب</b></div><div class="page" id="dr">'+loading()+'</div>';$("#bk").onclick=()=>shell("more");
  const ST={closed:["s","lock"],open:["g","check"],held:["o","clock"],forced:["r","alarm"],offline:["r","x"],unknown:["s","door"]};
  try{const d=await m("doors");const l=d.doors||[];
    $("#dr").innerHTML='<div class="card">'+(l.length?l.map((x,i)=>{const t=ST[x.state]||ST.unknown;return '<div class="li"><div class="gt '+(x.state==="open"?"bg6":x.state==="held"?"bg4":(x.state==="forced"||x.state==="offline")?"bg5":"bg9")+'">'+ic(t[1],22,2)+'</div><div class="nm"><b>'+esc(x.name)+'</b><span>'+esc([x.brand,x.last].filter(Boolean).join(" · "))+'</span></div><span class="pill '+t[0]+'">'+esc(x.label||"")+'</span></div>'+
      (x.state!=="offline"&&d.can_open!==false?'<button class="btn primary" data-o="'+i+'">'+ic("door",20)+' فتح الباب</button>':"")}).join(""):'<div class="empty">لا توجد أبواب مربوطة. اربطها من البرنامج على الكمبيوتر: الأجهزة ‹ الأبواب والتحكم بالدخول</div>')+'</div>'+
      '<button class="btn" id="rf">'+ic("sync",20)+' تحديث الحالة</button>';
    $("#rf").onclick=doorsView;
    $("#dr").querySelectorAll("[data-o]").forEach(b=>b.onclick=async()=>{const x=l[+b.dataset.o];b.disabled=true;try{const r=await m("doors/open",{id:x.id,door:x.door||1,action:"open"});toast(r.msg||("تم فتح الباب: "+x.name));setTimeout(doorsView,1500)}catch(e){toast(e.message);b.disabled=false}})}catch(e){$("#dr").innerHTML="";fail(e)}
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

# 100.55.0: رقم نسخة الملفات من محتواها، فالآيفون بياخد التصميم الجديد فوراً بعد التحديث بدل ما يضل على نسخة مخزّنة
ASSET_V = hashlib.sha1((CSS + JS).encode("utf-8")).hexdigest()[:10]
HTML = HTML.replace("@V@", ASSET_V)
_H = HTML.encode("utf-8")
FILES = {"/": ("text/html; charset=utf-8", _H), "/index.html": ("text/html; charset=utf-8", _H),
         "/app.css": ("text/css; charset=utf-8", CSS.encode("utf-8") + b".flip svg{transform:scaleX(-1)}"),
         "/app.js": ("text/javascript; charset=utf-8", JS.encode("utf-8")), "/sw.js": ("text/javascript; charset=utf-8", SW.encode("utf-8")),
         "/manifest.webmanifest": ("application/manifest+json; charset=utf-8", MANIFEST.encode("utf-8")),
         "/icon-180.png": ("image/png", ICON_180), "/icon-512.png": ("image/png", ICON_512)}
