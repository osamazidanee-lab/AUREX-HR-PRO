"""قوالب وتنسيق مدير التراخيص (نمط رسمي فاتح بألوان الشعار)."""
T = {}
CSS = r"""
:root{--bg:#eef2fb;--card:rgba(255,255,255,.82);--ink:#16203a;--mut:#667090;--bd:rgba(30,50,110,.13);--blue:#3b6bff;--vio:#8a3ffc;--org:#ff7a3d;
--ok:#12a36a;--warn:#e08a00;--bad:#d9364b;--grad:linear-gradient(90deg,#2f7bff,#8a3ffc 45%,#ff4f7b 75%,#ff9a3d)}
*{box-sizing:border-box}html,body{margin:0}
body{font-family:"Segoe UI",Tahoma,"Noto Naskh Arabic",Arial,sans-serif;color:var(--ink);background:
radial-gradient(900px 500px at 90% -10%,rgba(138,63,252,.16),transparent),radial-gradient(800px 500px at -5% 105%,rgba(47,123,255,.18),transparent),var(--bg);min-height:100vh;font-size:15px}
a{color:var(--blue);text-decoration:none}h1{font-size:24px;margin:0}h2{font-size:18px;margin:0 0 12px}h3{font-size:15px;margin:14px 0 8px}
.shell{display:flex;min-height:100vh}
.side{width:248px;background:#fff;border-left:1px solid var(--bd);padding:18px 14px;display:flex;flex-direction:column;gap:4px;position:sticky;top:0;height:100vh;box-shadow:0 0 40px rgba(40,60,140,.07)}
.side .logo{display:block;margin:0 auto 6px;width:100%;max-width:190px;height:auto}
.side .bar{height:4px;border-radius:4px;background:var(--grad);margin:6px 0 14px}
.side a.nav{display:flex;align-items:center;gap:10px;padding:11px 13px;border-radius:12px;color:var(--ink);font-weight:600}
.side a.nav:hover{background:#f0f3ff}.side a.nav.on{background:linear-gradient(90deg,rgba(59,107,255,.14),rgba(138,63,252,.10));color:#2a45c9}
.side svg{width:20px;height:20px;stroke:currentColor;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;flex:none}
.side .sp{flex:1}.side small{color:var(--mut);text-align:center;line-height:1.6;font-size:11.5px}
.main{flex:1;padding:26px 32px;min-width:0}
.head{display:flex;align-items:center;gap:14px;margin-bottom:18px}.head .sp{flex:1}
.card{background:var(--card);backdrop-filter:blur(12px);border:1px solid var(--bd);border-radius:18px;padding:20px;box-shadow:0 8px 30px rgba(40,60,140,.07)}
.grid{display:grid;gap:16px}.g4{grid-template-columns:repeat(4,1fr)}.g2{grid-template-columns:1fr 1fr}.g3{grid-template-columns:repeat(3,1fr)}
@media(max-width:1000px){.g4,.g3{grid-template-columns:1fr 1fr}.g2{grid-template-columns:1fr}.side{width:200px}}
.stat{position:relative;overflow:hidden}.stat b{display:block;font-size:34px;line-height:1.1;margin-top:4px}.stat span{color:var(--mut)}
.stat:before{content:"";position:absolute;inset:0 0 auto 0;height:4px;background:var(--grad)}
label{display:block;font-weight:600;margin:12px 0 5px}
input,select,textarea{width:100%;padding:11px 13px;border:1px solid var(--bd);border-radius:12px;background:#fff;font:inherit;color:var(--ink)}
input:focus,select:focus,textarea:focus{outline:2px solid rgba(59,107,255,.35);border-color:var(--blue)}
input[type=checkbox],input[type=radio]{width:auto}
.ltr{direction:ltr;text-align:left;font-family:Consolas,"Courier New",monospace}
button,.btn{display:inline-flex;align-items:center;gap:8px;padding:11px 20px;border:0;border-radius:12px;background:linear-gradient(135deg,#3b6bff,#8a3ffc);color:#fff;font:inherit;font-weight:700;cursor:pointer;text-decoration:none}
button:hover,.btn:hover{filter:brightness(1.08)}.btn.ghost{background:#fff;color:var(--ink);border:1px solid var(--bd)}.btn.red{background:linear-gradient(135deg,#e0405a,#ff7a3d)}.btn.sm{padding:6px 12px;font-size:13px;border-radius:9px}
table{width:100%;border-collapse:collapse}th,td{padding:11px 10px;text-align:right;border-bottom:1px solid var(--bd)}th{color:var(--mut);font-size:13px;font-weight:600}tr:hover td{background:rgba(59,107,255,.04)}
.badge{display:inline-block;padding:3px 11px;border-radius:20px;font-size:12.5px;font-weight:700}
.badge.active{background:#dff7ec;color:#0b7a4f}.badge.soon{background:#fff0d1;color:#9a6200}.badge.expired{background:#fde0e4;color:#a8243a}.badge.archived{background:#e8eaf2;color:#5a6280}
.msg{padding:12px 16px;border-radius:14px;margin-bottom:14px;background:#e6edff;border:1px solid #c8d6ff}.msg.error{background:#fde6ea;border-color:#f6b9c3;color:#8e1f31}.msg.ok{background:#def6ea;border-color:#a9e3c6;color:#0b6040}
.feats{display:grid;grid-template-columns:1fr 1fr;gap:8px}.feat{display:flex;gap:10px;align-items:center;padding:10px 12px;border:1px solid var(--bd);border-radius:12px;background:#fff;font-weight:500;margin:0}
.feat:has(input:checked){border-color:var(--blue);background:#eef2ff}
.chips{display:flex;gap:8px;flex-wrap:wrap}.chip{padding:5px 12px;border-radius:20px;background:#eef1fb;border:1px solid var(--bd);font-size:13px}.chip.off{opacity:.45;text-decoration:line-through}
.code{background:#101a38;color:#d7e3ff;padding:14px;border-radius:14px;word-break:break-all;line-height:1.8;font-size:13px;direction:ltr;text-align:left;font-family:Consolas,"Courier New",monospace;user-select:all}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.row .sp{flex:1}
.center{max-width:470px;margin:6vh auto}.center .logo{display:block;margin:0 auto 12px;max-width:230px}.center h1{text-align:center;margin-bottom:6px}.center p.s{text-align:center;color:var(--mut);margin-top:0}
.mut{color:var(--mut)}.steps{counter-reset:s;padding:0;list-style:none}.steps li{counter-increment:s;padding:8px 44px 8px 0;position:relative}.steps li:before{content:counter(s);position:absolute;right:0;top:6px;width:30px;height:30px;border-radius:50%;background:var(--grad);color:#fff;display:grid;place-items:center;font-weight:700}
.pw{height:6px;border-radius:6px;background:#e3e7f5;margin-top:6px;overflow:hidden}.pw i{display:block;height:100%;width:0;background:var(--bad);transition:.2s}
.warnbox{background:#fff6e0;border:1px solid #f1d08a;border-radius:14px;padding:12px 16px;color:#7a5200}
.seg{display:flex;gap:8px;flex-wrap:wrap}.seg label{margin:0;padding:8px 14px;border:1px solid var(--bd);border-radius:12px;background:#fff;font-weight:600;cursor:pointer}.seg label:has(input:checked){border-color:var(--blue);background:#eef2ff}
footer{margin-top:28px;color:var(--mut);font-size:12.5px;text-align:center}
.hide{display:none!important}
"""
ICONS = {"home": '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/>', "plus": '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
         "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><path d="M16 4.6a3.5 3.5 0 010 6.8M18 14.4c2 .7 3.5 2.4 3.5 5.6"/>',
         "db": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
         "cog": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>',
         "lock": '<rect x="4" y="10" width="16" height="11" rx="3"/><path d="M8 10V7a4 4 0 018 0v3"/>'}
NAV = [("/", "لوحة التحكم", "home"), ("/new", "ترخيص جديد", "plus"), ("/customers", "العملاء والتراخيص", "users"),
       ("/dbcode", "كود قاعدة البيانات", "db"), ("/sqlcode", "كود إدارة SQL Server", "db"), ("/revoked", "إلغاء التراخيص", "lock"), ("/settings", "الإعدادات والنسخ", "cog")]
T["base.html"] = r"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="csrf" content="{{ csrf_token() }}"><title>{{ title }} - مدير التراخيص</title><link rel="icon" href="/static/favicon.ico"><link rel="stylesheet" href="/static/app.css"></head><body>
{% if shell %}<div class="shell"><aside class="side"><img class="logo" src="/static/logo.jpg" alt="Osama Zidan"><div class="bar"></div>
{% for u,l,i in nav %}<a class="nav {{ 'on' if (request.path==u or (u!='/' and request.path.startswith(u))) }}" href="{{ u }}"><svg viewBox="0 0 24 24">{{ icons[i]|safe }}</svg>{{ l }}</a>{% endfor %}
<div class="sp"></div><a class="nav" href="/lock"><svg viewBox="0 0 24 24">{{ icons['lock']|safe }}</svg>قفل البرنامج</a><small>مدير التراخيص v{{ version }}<br>Osama Zidan · IT &amp; Communication Technology</small></aside>
<div class="main"><div class="head"><h1>{{ title }}</h1><div class="sp"></div>{% block actions %}{% endblock %}</div>
{% for cat,m in get_flashed_messages(with_categories=true) %}<div class="msg {{ cat }}">{{ m }}</div>{% endfor %}{% block body %}{% endblock %}<footer>© Osama Zidan - IT &amp; Communication Technology · المفتاح الخاص لا يغادر هذا الجهاز</footer></div></div>
{% else %}<div class="center card"><img class="logo" src="/static/logo.jpg" alt="Osama Zidan">{% for cat,m in get_flashed_messages(with_categories=true) %}<div class="msg {{ cat }}">{{ m }}</div>{% endfor %}{% block bare %}{% endblock %}</div>{% endif %}
<script src="/static/app.js"></script></body></html>"""
T["setup.html"] = r"""{% extends 'base.html' %}{% block bare %}<h1>الإعداد الأول</h1><p class="s">أنشئ كلمة سر المالك. ستحمي مفتاحك الخاص وسجل عملائك.</p>
<form method="post">{{ csrf() }}<label>كلمة سر المالك (10 أحرف فأكثر)</label><input type="password" name="pw" id="pw1" minlength="10" required autofocus><div class="pw"><i id="pwbar"></i></div>
<label>أعد كتابتها</label><input type="password" name="pw2" minlength="10" required>
<div class="warnbox" style="margin:14px 0">⚠ لا توجد طريقة لاسترجاع كلمة السر. إن نسيتها يضيع المفتاح الخاص ولن تستطيع إصدار تراخيص لنفس النسخة. احفظ نسخة احتياطية من الإعدادات بعد الإنشاء.</div>
<button style="width:100%;justify-content:center">إنشاء المفتاح وبدء الاستخدام</button></form>{% endblock %}"""
T["unlock.html"] = r"""{% extends 'base.html' %}{% block bare %}<h1>مدير التراخيص</h1><p class="s">أدخل كلمة سر المالك</p>
<form method="post">{{ csrf() }}<label>كلمة السر</label><input type="password" name="pw" required autofocus><br><br><button style="width:100%;justify-content:center">دخول</button></form>{% endblock %}"""
T["dash.html"] = r"""{% extends 'base.html' %}{% block actions %}<a class="btn" href="/new">+ ترخيص جديد</a>{% endblock %}{% block body %}
<div class="grid g4"><div class="card stat"><span>إجمالي التراخيص</span><b>{{ s.total }}</b></div><div class="card stat"><span>سارية</span><b style="color:var(--ok)">{{ s.active }}</b></div>
<div class="card stat"><span>تنتهي خلال 30 يوماً</span><b style="color:var(--warn)">{{ s.soon }}</b></div><div class="card stat"><span>منتهية</span><b style="color:var(--bad)">{{ s.expired }}</b></div></div><br>
<div class="grid g2"><div class="card"><h2>تحتاج متابعة</h2>{% if need %}<table><tr><th>العميل</th><th>الانتهاء</th><th></th></tr>{% for c in need %}<tr><td>{{ c.customer }}</td><td>{{ c.exp }}</td><td><a class="btn sm" href="/customers/{{ c.id }}">تجديد</a></td></tr>{% endfor %}</table>{% else %}<p class="mut">لا توجد تراخيص قريبة الانتهاء ✔</p>{% endif %}</div>
<div class="card"><h2>آخر النشاطات</h2>{% for l in log %}<div class="row" style="padding:6px 0;border-bottom:1px solid var(--bd)"><span class="mut ltr" style="font-size:12px">{{ l.ts }}</span><span>{{ l.what }}</span></div>{% else %}<p class="mut">لا نشاط بعد.</p>{% endfor %}</div></div><br>
<div class="card"><h2>طريقة العمل</h2><ol class="steps"><li>العميل يشغّل البرنامج ويرسل لك <b>رقم الجهاز</b> (XXXX-XXXX-XXXX).</li><li>من «ترخيص جديد» اكتب اسمه وارقم الجهاز واختر المدة والميزات والحدود.</li><li>أرسل له <b>كود التفعيل</b> و<b>كود قاعدة البيانات</b>. لا يعملان إلا على ذلك الجهاز.</li></ol></div>{% endblock %}"""
T["new.html"] = r"""{% extends 'base.html' %}{% block body %}<form method="post" class="grid g2">{{ csrf() }}<input type="hidden" name="cid" value="{{ c.id if c else '' }}">
<div class="card"><h2>بيانات العميل</h2><label>اسم العميل / الشركة</label><input name="customer" maxlength="60" required value="{{ c.customer if c }}">
<label>رقم الجهاز (من شاشة البرنامج)</label><input class="ltr" name="mid" id="mid" placeholder="XXXX-XXXX-XXXX" maxlength="14" required value="{{ c.mid if c }}">
<label>الهاتف (اختياري)</label><input name="phone" maxlength="30" value="{{ c.phone if c }}"><label>ملاحظات (اختياري)</label><textarea name="notes" rows="3">{{ c.notes if c }}</textarea>
<h3>مدة الترخيص</h3><div class="seg"><label><input type="radio" name="mode" value="months" {{ 'checked' if mode=='months' }}> بالأشهر</label><label><input type="radio" name="mode" value="date" {{ 'checked' if mode=='date' }}> حتى تاريخ</label><label><input type="radio" name="mode" value="never" {{ 'checked' if mode=='never' }}> بلا انتهاء</label></div>
<div id="m-months" style="margin-top:10px"><select name="months">{% for m in (1,3,6,12,24,36,60) %}<option value="{{ m }}" {{ 'selected' if m==12 }}>{{ m }} شهر</option>{% endfor %}</select></div>
<div id="m-date" class="hide" style="margin-top:10px"><input type="date" name="date" value="{{ dval }}"></div></div>
<div class="card"><h2>الصلاحيات والحدود</h2><div class="row" style="margin-bottom:8px"><span class="mut">قالب سريع:</span>{% for k,(n,fs) in presets.items() %}<button type="button" class="btn ghost sm" data-preset="{{ fs|join(',') }}">{{ n }}</button>{% endfor %}</div>
<div class="feats">{% for k,n in feats %}<label class="feat"><input type="checkbox" name="f" value="{{ k }}" {{ 'checked' if k in sel }}> {{ n }}</label>{% endfor %}</div>
<div class="grid g2"><div><label>أقصى عدد موظفين (0 = بلا حد)</label><input type="number" name="max_emp" min="0" max="65535" value="{{ c.max_emp if c else 0 }}"></div>
<div><label>أقصى عدد أجهزة بصمة (0 = بلا حد)</label><input type="number" name="max_dev" min="0" max="255" value="{{ c.max_dev if c else 0 }}"></div></div><br>
<button>{{ 'إصدار الكود الجديد' if renew else 'إصدار كود التفعيل' }}</button></div></form>{% endblock %}"""
T["result.html"] = r"""{% extends 'base.html' %}{% block actions %}<a class="btn ghost" href="/customers/{{ c.id }}/file">⬇ تحميل ملف الأكواد</a><a class="btn ghost" href="/customers">العملاء</a>{% endblock %}{% block body %}
<div class="card"><div class="row"><div><h2 style="margin:0">{{ c.customer }}</h2><span class="mut ltr">{{ c.mid }}</span></div><div class="sp"></div><span class="badge {{ st }}">{{ stl }}</span></div>
<p>الانتهاء: <b>{{ c.exp or 'بلا انتهاء' }}</b> · الموظفون: <b>{{ c.max_emp or 'غير محدود' }}</b> · الأجهزة: <b>{{ c.max_dev or 'غير محدود' }}</b></p>
<div class="chips">{% for k,n in feats %}<span class="chip {{ '' if k in c.features else 'off' }}">{{ n }}</span>{% endfor %}</div></div><br>
<div class="grid g2"><div class="card"><div class="row"><h2 style="margin:0">1) كود التفعيل</h2><div class="sp"></div><button class="btn sm" data-copy="#act">نسخ</button></div><br><div class="code" id="act">{{ c.activation }}</div></div>
<div class="card"><div class="row"><h2 style="margin:0">2) كود قاعدة البيانات</h2><div class="sp"></div><button class="btn sm" data-copy="#dbc">نسخ</button></div><br><div class="code" id="dbc">{{ c.dbcode }}</div>
<p class="mut">يُستعمل عند أول تشغيل لفتح/إنشاء قاعدة البيانات المشفّرة. احتفظ به: نفس الكود يفتح نفس القاعدة دائماً على هذا الجهاز.</p></div></div><br>
<div class="card"><h2>تعليمات العميل</h2><ol class="steps"><li>شغّل البرنامج ← الصق <b>كود قاعدة البيانات</b> ← افتح.</li><li>ستظهر صفحة التفعيل: الصق <b>كود التفعيل</b> ← فعّل.</li></ol></div>{% endblock %}"""
T["customers.html"] = r"""{% extends 'base.html' %}{% block actions %}<a class="btn ghost" href="/customers.csv">⬇ تصدير CSV</a><a class="btn" href="/new">+ ترخيص جديد</a>{% endblock %}{% block body %}
<div class="card"><div class="row"><input id="q" placeholder="بحث بالاسم أو رقم الجهاز أو الهاتف..." style="max-width:380px"><select id="sf" style="max-width:200px"><option value="">كل الحالات</option><option value="active">ساري</option><option value="soon">قريب الانتهاء</option><option value="expired">منتهي</option><option value="archived">مؤرشف</option></select></div><br>
<table id="tbl"><tr><th>العميل</th><th>رقم الجهاز</th><th>الانتهاء</th><th>موظفون</th><th>أجهزة</th><th>الحالة</th><th></th></tr>
{% for c,st,stl,days in rows %}<tr data-st="{{ st }}" data-s="{{ (c.customer ~ ' ' ~ c.mid ~ ' ' ~ c.phone)|lower }}"><td><b>{{ c.customer }}</b><br><small class="mut">{{ c.phone }}</small></td><td class="ltr">{{ c.mid }}</td>
<td>{{ c.exp or 'بلا انتهاء' }}{% if days is not none %}<br><small class="mut">{{ ('بعد %d يوم' % days) if days>=0 else ('منذ %d يوم' % -days) }}</small>{% endif %}</td><td>{{ c.max_emp or '∞' }}</td><td>{{ c.max_dev or '∞' }}</td><td><span class="badge {{ st }}">{{ stl }}</span></td><td><a class="btn sm ghost" href="/customers/{{ c.id }}">فتح</a></td></tr>
{% else %}<tr><td colspan="7" class="mut">لا توجد تراخيص بعد.</td></tr>{% endfor %}</table></div>{% endblock %}"""
T["customer.html"] = r"""{% extends 'base.html' %}{% block actions %}<a class="btn" href="/new?from={{ c.id }}">تعديل الصلاحيات / تجديد مخصّص</a>{% endblock %}{% block body %}
<div class="grid g2"><div class="card"><div class="row"><h2 style="margin:0">{{ c.customer }}</h2><div class="sp"></div><span class="badge {{ st }}">{{ stl }}</span></div>
<p class="ltr mut">{{ c.mid }}</p><p>الانتهاء: <b>{{ c.exp or 'بلا انتهاء' }}</b> · موظفون: <b>{{ c.max_emp or 'غير محدود' }}</b> · أجهزة: <b>{{ c.max_dev or 'غير محدود' }}</b></p>
<div class="chips">{% for k,n in feats %}<span class="chip {{ '' if k in c.features else 'off' }}">{{ n }}</span>{% endfor %}</div>
<h3>تجديد سريع (نفس الصلاحيات)</h3><form method="post" action="/customers/{{ c.id }}/renew" class="row">{{ csrf() }}<select name="months" style="max-width:150px">{% for m in (1,3,6,12,24,36) %}<option value="{{ m }}" {{ 'selected' if m==12 }}>{{ m }} شهر</option>{% endfor %}</select><button>تجديد من اليوم</button></form>
<h3>بيانات الاتصال</h3><form method="post" action="/customers/{{ c.id }}/info">{{ csrf() }}<input name="phone" value="{{ c.phone }}" placeholder="الهاتف"><br><br><textarea name="notes" rows="3" placeholder="ملاحظات">{{ c.notes }}</textarea><br><br><button class="btn ghost">حفظ</button></form></div>
<div class="card"><h2>الأكواد الحالية</h2><div class="row"><b>كود التفعيل</b><div class="sp"></div><button class="btn sm" data-copy="#act">نسخ</button><a class="btn sm ghost" href="/customers/{{ c.id }}/file">⬇ ملف</a></div><div class="code" id="act" style="margin:8px 0 16px">{{ c.activation }}</div>
<div class="row"><b>كود قاعدة البيانات</b><div class="sp"></div><button class="btn sm" data-copy="#dbc">نسخ</button></div><div class="code" id="dbc" style="margin-top:8px">{{ c.dbcode }}</div></div></div><br>
<div class="card"><h2>سجل الإصدارات</h2><table><tr><th>التاريخ</th><th>الانتهاء</th><th>موظفون</th><th>أجهزة</th><th>عدد الميزات</th></tr>{% for h in c.history|reverse %}<tr><td class="ltr">{{ h.ts }}</td><td>{{ h.exp or 'بلا انتهاء' }}</td><td>{{ h.max_emp or '∞' }}</td><td>{{ h.max_dev or '∞' }}</td><td>{{ h.features|length }}</td></tr>{% endfor %}</table></div><br>
<div class="card row"><form method="post" action="/customers/{{ c.id }}/archive">{{ csrf() }}<button class="btn ghost">{{ 'إلغاء الأرشفة' if c.archived else 'أرشفة' }}</button></form>
<form method="post" action="/customers/{{ c.id }}/delete" data-confirm="حذف سجل هذا العميل نهائياً من المدير؟ (الكود الذي أُرسل له يبقى يعمل)">{{ csrf() }}<button class="btn red">حذف السجل</button></form>
<span class="mut">ملاحظة: التراخيص تعمل دون إنترنت، لذلك الأرشفة/الحذف تؤثر على سجلك فقط ولا توقف نسخة العميل قبل انتهاء مدتها. للتحكم بالمدة أصدر تراخيص قصيرة وجدّدها.</span></div>{% endblock %}"""
T["dbcode.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="card" style="max-width:640px"><p class="mut">لإعادة إصدار كود قاعدة البيانات لجهاز معيّن (مثلاً عند إعادة تثبيت البرنامج) دون إصدار ترخيص جديد.</p>
<form method="post">{{ csrf() }}<label>رقم الجهاز</label><input class="ltr" name="mid" id="mid" placeholder="XXXX-XXXX-XXXX" maxlength="14" required value="{{ mid or '' }}"><br><br><button>إصدار الكود</button></form>
{% if code %}<h3>كود قاعدة البيانات لـ <span class="ltr">{{ mid }}</span></h3><div class="code" id="dbc">{{ code }}</div><br><button class="btn sm" data-copy="#dbc">نسخ</button>{% endif %}</div>{% endblock %}"""
T["sqlcode.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="card" style="max-width:640px"><p class="mut">كود خاص بك أنت فقط (المالك) لفتح «لوحة إدارة SQL Server» داخل برنامج الزبون: تغيير الخادم، عدد الاتصالات، المهلات، الأرشفة والصيانة. الكود مربوط برقم جهاز الزبون وصالح 48 ساعة فقط.</p>
<form method="post">{{ csrf() }}<label>رقم الجهاز (يظهر بلوحة SQL Server داخل البرنامج)</label><input class="ltr" name="mid" placeholder="XXXX-XXXX-XXXX" maxlength="14" required value="{{ mid or '' }}"><br><br><button>إصدار كود المالك</button></form>
{% if code %}<h3>كود إدارة SQL Server لـ <span class="ltr">{{ mid }}</span></h3><div class="code" id="sqc" style="white-space:pre-wrap">{{ code }}</div><br><button class="btn sm" data-copy="#sqc">نسخ</button>{% endif %}</div>{% endblock %}"""
T["revoked.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="card"><p class="mut">لإيقاف نسخة مسروقة أو زبون لم يدفع: اضغط «إلغاء» بجانبه، ثم نزّل ملف <b>revoked.json</b> وارفعه لمستودع التحديثات (يستبدل الملف القديم). كل جهاز عليه هذا الترخيص يتوقف عند أول اتصال بالإنترنت ويطلب كوداً جديداً. الملف موقّع بمفتاحك فلا يمكن تزويره.</p>
<div class="row"><a class="btn" href="/revoked.json">⬇ تنزيل revoked.json ({{ n }} كود ملغى)</a><a class="btn ghost" href="{{ upload }}" target="_blank">⬆ فتح صفحة الرفع على GitHub</a></div></div><br>
<div class="card"><table><tr><th>العميل</th><th>رقم الجهاز</th><th>الحالة</th><th></th></tr>{% for c, st in rows %}<tr><td>{{ c.customer }}</td><td class="ltr">{{ c.mid }}</td><td>{{ 'ملغى ⛔' if c.revoked else 'فعّال' }}</td>
<td><form method="post" action="/revoked/{{ c.id }}">{{ csrf() }}<input type="hidden" name="on" value="{{ '0' if c.revoked else '1' }}"><button class="btn sm {{ '' if c.revoked else 'red' }}">{{ 'إعادة التفعيل' if c.revoked else 'إلغاء الترخيص' }}</button></form></td></tr>{% endfor %}</table></div>{% endblock %}"""
T["settings.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="grid g2"><div class="card"><h2>المفتاح العام</h2><p class="mut">هذا المفتاح يُدمج في البرنامج عند البناء (لا سر فيه). لا تُصدر كوداً لنسخة بُنيت بمفتاح مختلف.</p><div class="code" id="pub">{{ pub }}</div><br><div class="row"><button class="btn sm" data-copy="#pub">نسخ</button><span class="mut ltr" style="font-size:12px">{{ pubfile }}</span></div></div>
<div class="card"><h2>تغيير كلمة السر</h2><form method="post" action="/settings/password">{{ csrf() }}<label>الحالية</label><input type="password" name="old" required><label>الجديدة (10 أحرف فأكثر)</label><input type="password" name="new" minlength="10" required><br><br><button>تغيير</button></form></div></div><br>
<div class="grid g2"><div class="card"><h2>نسخة احتياطية</h2><p class="mut">ملف مشفّر بكلمة السر يحوي المفتاح الخاص وسجل العملاء. احفظه خارج هذا الجهاز (فلاش / سحابة). <b>بدونه ستفقد القدرة على الإصدار إن تعطل الجهاز.</b></p><a class="btn" href="/settings/backup">⬇ تنزيل النسخة الاحتياطية</a></div>
<div class="card"><h2>استعادة نسخة</h2><form method="post" action="/settings/restore" enctype="multipart/form-data">{{ csrf() }}<label>ملف النسخة</label><input type="file" name="f" required><label>كلمة سر تلك النسخة</label><input type="password" name="pw" required><br><br><button class="btn red" data-confirm-btn="سيتم استبدال المفتاح والسجل الحاليين. متابعة؟">استعادة</button></form></div></div><br>
<div class="card"><h2>عن البرنامج</h2><p>مدير التراخيص v{{ version }} · Ed25519 للتوقيع · AES-256-GCM + scrypt لحماية المفتاح والسجل · يعمل بالكامل دون إنترنت.</p><p class="mut">مجلد البيانات: <span class="ltr">{{ datadir }}</span></p></div>{% endblock %}"""
T["error.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="card"><h2>{{ msg }}</h2><a class="btn" href="/">الرئيسية</a></div>{% endblock %}"""

JS = r"""
(function(){
var tok=(document.querySelector('meta[name=csrf]')||{}).content||'';
function $(s,r){return (r||document).querySelector(s)}function $$(s,r){return [].slice.call((r||document).querySelectorAll(s))}
$$('[data-copy]').forEach(function(b){b.addEventListener('click',function(){var el=$(b.getAttribute('data-copy'));var t=(el.value||el.textContent).trim();
 function ok(){var o=b.textContent;b.textContent='تم النسخ ✔';setTimeout(function(){b.textContent=o},1400)}
 if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(t).then(ok,fb)}else fb();
 function fb(){var r=document.createRange();r.selectNodeContents(el);var s=getSelection();s.removeAllRanges();s.addRange(r);try{document.execCommand('copy');ok()}catch(e){}}})});
$$('[data-preset]').forEach(function(b){b.addEventListener('click',function(){var set=b.getAttribute('data-preset').split(',');$$('input[name=f]').forEach(function(c){c.checked=set.indexOf(c.value)>=0})})});
$$('form[data-confirm]').forEach(function(f){f.addEventListener('submit',function(e){if(!confirm(f.getAttribute('data-confirm')))e.preventDefault()})});
$$('[data-confirm-btn]').forEach(function(b){b.addEventListener('click',function(e){if(!confirm(b.getAttribute('data-confirm-btn')))e.preventDefault()})});
var mode=$$('input[name=mode]');function sm(){var v=(mode.filter(function(x){return x.checked})[0]||{}).value;var a=$('#m-months'),d=$('#m-date');if(a){a.classList.toggle('hide',v!=='months');d.classList.toggle('hide',v!=='date')}}
mode.forEach(function(r){r.addEventListener('change',sm)});sm();
var mid=$('#mid');if(mid)mid.addEventListener('input',function(){var h=mid.value.toUpperCase().replace(/[^0-9A-F]/g,'').slice(0,12);mid.value=h.replace(/(.{4})(?=.)/g,'$1-')});
var p1=$('#pw1');if(p1)p1.addEventListener('input',function(){var v=p1.value,s=0;if(v.length>=10)s++;if(v.length>=14)s++;if(/[A-Z]/.test(v)&&/[a-z]/.test(v))s++;if(/\d/.test(v))s++;if(/[^\w]/.test(v))s++;var b=$('#pwbar');b.style.width=(s*20)+'%';b.style.background=s<3?'#d9364b':s<4?'#e08a00':'#12a36a'});
var q=$('#q'),sf=$('#sf');function filt(){var t=(q.value||'').toLowerCase(),s=sf.value;$$('#tbl tr[data-s]').forEach(function(r){r.classList.toggle('hide',!(r.getAttribute('data-s').indexOf(t)>=0&&(!s||r.getAttribute('data-st')===s)))})}
if(q){q.addEventListener('input',filt);sf.addEventListener('change',filt)}
function ping(){fetch('/api/ping',{method:'POST',headers:{'X-ZKM':tok}}).catch(function(){})}ping();setInterval(ping,5000);
window.addEventListener('pagehide',function(){try{navigator.sendBeacon('/api/bye?t='+encodeURIComponent(tok))}catch(e){}});
})();
"""
