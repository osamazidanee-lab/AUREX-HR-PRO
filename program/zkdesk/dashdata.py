"""بيانات «لوحة المدير على الجوال» (100.10.1): ملخص اليوم الحي — حضور، تأخير، غياب، إجازات، الأجهزة، والتنبيهات.
يُقدَّم عبر خادم الجوال على الجهاز الرئيسي (https://IP:8787/dash) بتسجيل دخول بحساب مستخدم البرنامج."""
from datetime import datetime, timedelta


def today_summary(repo, now=None):
    from . import attendance as A
    now = now or datetime.now(); day = now.date()
    depts = {d["id"]: d["name_ar"] for d in repo.departments()}
    shifts = {x["id"]: x for x in repo.shifts()}; dflt = next((x for x in shifts.values() if x["active"]), None)
    pats = {x["id"]: x for x in repo.patterns()}
    present, late, absent, leave, waiting, off = [], [], [], [], [], 0
    dep = {}
    for x in A.month_all(repo, day.strftime("%Y-%m"), today=day, d_from=day, d_to=day):
        e = x["emp"]; r = next((z for z in x["rows"] if z["date"] == day.isoformat()), None)
        if not r:
            continue
        k = r["kind"]; dn = depts.get(e.get("dept_id"), "بلا قسم")
        if k == "off":
            off += 1; continue
        d = dep.setdefault(dn, {"in": 0, "all": 0}); d["all"] += 1
        lt = int(r["late"] or 0)
        if r["first"] and not lt and r["kind"] == "incomplete":       # بصمة دخول واحدة حتى الآن: نحسب التأخير منها
            sh = {**A.DEFAULT_SHIFT, **{k: v for k, v in (A.resolver(e, shifts, pats, dflt)(day) or {}).items() if v is not None}}
            st = A._m(sh["start_t"]); fm = A._m(r["first"])
            lt = fm - st if fm - st > int(sh["grace_min"]) else 0
        item = {"name": e["name"], "code": e["code"], "dept": dn, "first": r["first"] or "",
                "last": (r["last"] if r["last"] != r["first"] else "") or "", "late": lt}
        if r["first"]:
            d["in"] += 1; present.append(item)
            if lt:
                late.append(item)
        elif k in ("leave", "unpaid"):
            leave.append(item)
        elif k == "absent":
            absent.append(item)
        else:
            waiting.append(item)                     # لم يبصم حتى الآن
    ps = repo.punches(day.isoformat() + " 00:00:00", (day + timedelta(days=1)).isoformat() + " 00:00:00")
    sched = len(present) + len(absent) + len(waiting)
    devs = [{"name": d["name"], "last": (d.get("last_sync") or "")[:16], "door": (d.get("punch_mode") or "") == "door"} for d in repo.devices()]
    try:
        from . import anomalies
        tamper = sum(1 for c in anomalies.scan(repo, day, day)[0] if c["level"] == "high")
    except Exception:
        tamper = 0
    late.sort(key=lambda x: -x["late"]); present.sort(key=lambda x: x["first"])
    return {"time": now.strftime("%Y-%m-%d %H:%M"), "day": day.isoformat(), "company": repo.setting("company", "") or repo.setting("company_name", "") or "AUREX HR PRO",
            "counts": {"present": len(present), "late": len(late), "absent": len(absent), "leave": len(leave), "waiting": len(waiting), "off": off,
                       "rate": round(100.0 * len(present) / sched) if sched else 0, "punches": len(ps)},
            "present": present[:300], "late": late[:100], "absent": absent[:200], "leave": leave[:100], "waiting": waiting[:200],
            "depts": [{"name": k, **v} for k, v in sorted(dep.items())], "devices": devs,
            "sync": repo.setting("sync_status", ""), "clock": repo.setting("time_sync_status", ""), "tamper": tamper}


# 100.37.1: زر «خروج» يلغي الجلسة من الخادم (/dash/logout) لا من المتصفح فقط
DASH_HTML = r"""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>لوحة المدير — AUREX HR PRO</title><style>
*{box-sizing:border-box}body{margin:0;font-family:system-ui,"Segoe UI",Tahoma,sans-serif;background:#F1F5FF;color:#0B1B3F}
.top{background:linear-gradient(135deg,#0B1B3F,#1D4ED8 60%,#7C3AED);color:#fff;padding:18px 16px 54px;border-radius:0 0 26px 26px}
.top{position:relative}.out{position:absolute;left:14px;top:14px;border:1px solid rgba(255,255,255,.5);background:rgba(255,255,255,.15);color:#fff;border-radius:10px;padding:5px 10px;font-weight:800;font-size:12.5px}
.top h1{margin:0;font-size:20px}.top p{margin:2px 0 0;opacity:.85;font-size:13px}
.wrap{padding:0 12px 24px;margin-top:-40px}
.kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.k{background:#fff;border-radius:16px;padding:10px;text-align:center;box-shadow:0 6px 18px rgba(15,23,42,.08)}
.k b{display:block;font-size:24px}.k span{font-size:11.5px;color:#475569;font-weight:700}
.card{background:#fff;border-radius:18px;padding:12px 14px;margin-top:10px;box-shadow:0 6px 18px rgba(15,23,42,.06)}
.card h2{margin:0 0 8px;font-size:15px}
.row{display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid #EEF2F7;font-size:14px}.row:last-child{border:0}
.row small{color:#64748B}.pill{border-radius:10px;padding:1px 8px;font-size:12px;font-weight:700}
.bar{height:8px;background:#E5ECFB;border-radius:4px;overflow:hidden;margin-top:4px}.bar i{display:block;height:100%;background:linear-gradient(90deg,#2563EB,#7C3AED)}
.tabs{display:flex;gap:6px;overflow:auto;margin-top:10px}.tabs button{flex:none;border:0;border-radius:12px;padding:8px 12px;background:#fff;font-weight:800;color:#334155}
.tabs button.on{background:#2563EB;color:#fff}
#login{max-width:360px;margin:60px auto;background:#fff;border-radius:22px;padding:22px;box-shadow:0 12px 30px rgba(15,23,42,.12)}
input{width:100%;padding:12px;border:1px solid #CBD5E1;border-radius:12px;margin:6px 0 10px;font-size:15px}
.btn{width:100%;padding:12px;border:0;border-radius:12px;background:linear-gradient(90deg,#2563EB,#7C3AED);color:#fff;font-weight:800;font-size:15px}
.err{color:#B91C1C;font-weight:700;font-size:13px}.muted{color:#64748B;font-size:12px}
</style></head><body>
<div id="login"><h2 style="margin:0 0 4px">لوحة المدير</h2><p class="muted">ادخل بحساب مستخدم البرنامج</p>
<input id="u" placeholder="اسم المستخدم" autocomplete="username"><input id="p" type="password" placeholder="كلمة السر" autocomplete="current-password">
<button class="btn" onclick="login()">دخول</button><p id="e" class="err"></p></div>
<div id="app" style="display:none"><div class="top"><button class="out" id="out" onclick="logout()">خروج</button><h1 id="co">—</h1><p id="tm">—</p></div><div class="wrap">
<div class="kpis"><div class="k"><b id="kp" style="color:#047857">0</b><span>حاضرون</span></div><div class="k"><b id="kl" style="color:#B45309">0</b><span>متأخرون</span></div>
<div class="k"><b id="ka" style="color:#BE123C">0</b><span>غياب</span></div><div class="k"><b id="kv" style="color:#0F766E">0</b><span>إجازة</span></div>
<div class="k"><b id="kw" style="color:#475569">0</b><span>لم يبصموا بعد</span></div><div class="k"><b id="kr" style="color:#1D4ED8">0%</b><span>نسبة الحضور</span></div></div>
<div class="card" id="alerts"></div>
<div class="tabs"><button class="on" data-t="late">المتأخرون</button><button data-t="absent">الغياب</button><button data-t="present">الحاضرون</button><button data-t="waiting">لم يبصموا</button><button data-t="leave">الإجازات</button></div>
<div class="card"><div id="list"></div></div>
<div class="card"><h2>حسب القسم</h2><div id="dep"></div></div>
<div class="card"><h2>أجهزة البصمة</h2><div id="dev"></div><p class="muted" id="sync"></p></div>
<p class="muted" style="text-align:center">يتحدّث كل دقيقة · AUREX HR PRO · IT-OSAMA ZIDAN</p></div></div>
<script>
let T=localStorage.getItem("aurex_dash")||"",D=null,tab="late";
const $=id=>document.getElementById(id),esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
async function login(){$("e").textContent="";try{const r=await fetch("/dash/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({u:$("u").value,p:$("p").value})});
const j=await r.json();if(!r.ok)throw new Error(j.error||"خطأ");T=j.token;localStorage.setItem("aurex_dash",T);load()}catch(x){$("e").textContent=x.message}}
async function logout(){try{await fetch("/dash/logout",{method:"POST",headers:{"X-Dash":T}})}catch(x){}
T="";D=null;localStorage.removeItem("aurex_dash");$("app").style.display="none";$("login").style.display="block";$("p").value=""}
async function load(){if(!T)return;try{const r=await fetch("/dash/data",{headers:{"X-Dash":T}});const j=await r.json();
if(r.status==401){T="";localStorage.removeItem("aurex_dash");$("app").style.display="none";$("login").style.display="block";return}
if(!r.ok)throw new Error(j.error);D=j;draw()}catch(x){$("tm").textContent="تعذّر التحديث: "+x.message}}
function draw(){$("login").style.display="none";$("app").style.display="block";const c=D.counts;$("co").textContent=D.company;$("tm").textContent="آخر تحديث "+D.time;
$("kp").textContent=c.present;$("kl").textContent=c.late;$("ka").textContent=c.absent;$("kv").textContent=c.leave;$("kw").textContent=c.waiting;$("kr").textContent=c.rate+"%";
let al=[];if(D.tamper)al.push("🛡 "+D.tamper+" حالة بصمة مشبوهة اليوم");if(D.sync&&(D.sync.includes("⚠")||D.sync.includes("لم يرد:")))al.push("⚠ "+esc(D.sync));if(D.clock&&(D.clock.includes("⚠")||D.clock.includes("لم يرد:")))al.push("🕒 "+esc(D.clock));
$("alerts").style.display=al.length?"block":"none";$("alerts").innerHTML="<h2>تنبيهات</h2>"+al.map(a=>"<div class='row'>"+a+"</div>").join("");
list();$("dep").innerHTML=D.depts.map(d=>"<div style='margin:6px 0'><div class='row' style='border:0;padding:0'><b>"+esc(d.name)+"</b><small>"+d.in+"/"+d.all+"</small></div><div class='bar'><i style='width:"+(d.all?Math.round(100*d.in/d.all):0)+"%'></i></div></div>").join("");
$("dev").innerHTML=D.devices.map(d=>"<div class='row'><span>"+esc(d.name)+(d.door?" <small>(باب)</small>":"")+"</span><small>آخر سحب "+esc(d.last||"—")+"</small></div>").join("")||"<p class='muted'>لا يوجد أجهزة</p>";
$("sync").textContent=D.sync||""}
function list(){const L=D[tab]||[];$("list").innerHTML=L.length?L.map(x=>"<div class='row'><span><b>"+esc(x.name)+"</b><br><small>"+esc(x.dept)+"</small></span><span style='text-align:left'>"+
(tab=="late"?"<span class='pill' style='background:#FEF3C7;color:#B45309'>"+x.late+" د</span><br><small>"+esc(x.first)+"</small>":tab=="present"?"<small>دخول "+esc(x.first)+(x.last?"<br>خروج "+esc(x.last):"")+"</small>":"")+"</span></div>").join(""):"<p class='muted'>لا يوجد</p>"}
document.querySelectorAll(".tabs button").forEach(b=>b.onclick=()=>{document.querySelectorAll(".tabs button").forEach(x=>x.classList.remove("on"));b.classList.add("on");tab=b.dataset.t;if(D)list()});
if(T)load();setInterval(load,60000);
</script></body></html>"""
