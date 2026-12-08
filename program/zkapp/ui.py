"""قوالب الواجهة الزجاجية (RTL). لا يوجد أي كود inline لأن سياسة CSP تمنعه."""
from .ui_css import CSS, JS, THEME_JS

T = {}

T["base.html"] = r"""<!doctype html><html lang="ar" dir="rtl" data-theme="{{ theme }}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="csrf" content="{{ csrf_token() }}"><title>{{ title or 'نظام الحضور والموارد البشرية' }}</title><link rel="icon" href="/static/favicon.ico"><script src="/static/theme.js"></script><link rel="stylesheet" href="/static/app.css"></head><body>
{{ sprite }}<div class="blobs"><i></i><i></i><i></i></div>
{% if user %}<div class="shell"><nav class="rail glass"><img class="railogo" src="/static/mark.png" alt=""><a href="/" class="{{ 'on' if request.path=='/' }}" style="--h:230">{{ ic('grid') }}<span>الرئيسية</span></a>
{% for g in groups %}{% if g.visible %}<a href="/g/{{ g.key }}" class="{{ 'on' if grp and grp.key==g.key }}" style="--h:{{ g.hue }}">{{ ic(g.icon) }}<span>{{ g.title }}</span></a>{% endif %}{% endfor %}
<div class="sp"></div><a href="/logout" style="--h:350">{{ ic('logout') }}<span>تسجيل الخروج</span></a></nav>
<div class="wrap" style="--h:{{ grp.hue if grp else 230 }}"><header class="top glass"><a class="chip" href="/">{{ ic('home') }} الرئيسية</a>
<div class="crumb">{% if grp %}<a href="/g/{{ grp.key }}">{{ grp.title }}</a><small>›</small>{% endif %}<b>{{ title }}</b></div><div class="sp"></div>
<span class="chip" id="clock"></span><button class="chip" data-theme-toggle type="button">{{ ic('sun') }}<span>السمة</span></button>
<span class="chip">{{ ic('user') }} {{ user.full_name or user.username }}</span></header>{% endif %}
<main>{% if licwarn %}<div class="msg error">{{ licwarn }}</div>{% endif %}{% for cat,m in get_flashed_messages(with_categories=true) %}<div class="msg {{ cat }}">{{ m }}</div>{% endfor %}{% block body %}{% endblock %}</main>
{% if user %}<footer class="foot"><img src="/static/mark.png" alt="">Osama Zidan · IT &amp; Communication Technology · v{{ version }}{% if licinfo and licinfo.customer %} · مرخّص لـ {{ licinfo.customer }}{% endif %}</footer></div></div>{% endif %}<script src="/static/app.js"></script></body></html>"""

# ------------------------------------------------------------------ الدخول والقفل
T["unlock.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="card glass center"><div class="brandplate"><img src="/static/logo.jpg" alt="Osama Zidan"></div>
<h1>{{ 'فتح قاعدة البيانات' if exists else 'إنشاء قاعدة بيانات جديدة' }}</h1>
<p class="mut">قاعدة البيانات SQL مخزّنة على هذا الجهاز <b>مشفّرة بالكامل (AES-256)</b> ولا تُفتح إلا بكود قاعدة البيانات الذي يصدره لك مالك البرنامج لهذا الجهاز تحديداً.</p>
<p>رقم هذا الجهاز:</p><div class="mid">{{ mid }}</div><button type="button" class="g" data-copy="{{ mid }}">{{ ic('file') }} نسخ رقم الجهاز</button><p class="mut" style="margin-top:10px">نسيت الكود أو لا يعمل؟ أرسل <b>رقم الجهاز</b> أعلاه إلى المالك ليصدر لك كوداً جديداً لنفس الجهاز.</p><p class="mut" style="margin-top:10px"><a href="/request">أو أرسل طلب التفعيل بالبريد إلى المالك ←</a></p>
<form method="post" style="margin-top:18px">{{ csrf() }}<div class="form"><label>كود قاعدة البيانات<textarea name="dbcode" rows="4" style="direction:ltr" placeholder="الصق الكود هنا" required></textarea></label>
{% if dpapi %}<label class="chk"><input type="checkbox" name="remember" checked> تذكّر الكود على هذا الجهاز (محمي بحساب ويندوز)</label>{% endif %}</div>
<button>{{ ic('lock') }} {{ 'فتح' if exists else 'إنشاء وفتح' }}</button></form>{% if reason %}<p class="bad">{{ reason }}</p>{% endif %}</div>{% endblock %}"""

T["login.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="card glass center" style="max-width:440px"><div class="brandplate"><img src="/static/logo.jpg" alt="Osama Zidan"></div><h1>{{ company }}</h1><p class="mut">نظام الحضور والموارد البشرية</p>
<form method="post">{{ csrf() }}<div class="form"><label>اسم المستخدم<input name="u" autofocus required autocomplete="username"></label>
<label>كلمة السر<input name="p" type="password" required autocomplete="current-password"></label></div><button>{{ ic('lock') }} دخول</button></form></div>{% endblock %}"""

T["setup.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="card glass center" style="max-width:480px"><div class="brandplate"><img src="/static/logo.jpg" alt="Osama Zidan"></div><h1>إنشاء حساب المدير</h1>
<p class="mut">أول مستخدم في النظام (صلاحيات كاملة). كلمة السر 8 أحرف على الأقل وتجمع أحرفاً وأرقاماً.</p>
<form method="post">{{ csrf() }}<div class="form"><label>الاسم الكامل<input name="fn" required></label><label>اسم المستخدم (إنجليزي)<input name="u" required dir="ltr"></label><label>كلمة السر<input name="p" type="password" required autocomplete="new-password"></label>
<label>تأكيد كلمة السر<input name="p2" type="password" required autocomplete="new-password"></label></div><button>{{ ic('check') }} إنشاء</button></form></div>{% endblock %}"""

T["activate.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="card glass center"><div class="brandplate"><img src="/static/logo.jpg" alt="Osama Zidan"></div><h1>تفعيل البرنامج</h1>
<p class="mut">لا يعمل البرنامج إلا بكود تفعيل يصدره مالكه لهذا الجهاز فقط. أرسل له رقم الجهاز:</p><div class="mid">{{ mid }}</div>
<button type="button" class="g" data-copy="{{ mid }}">{{ ic('file') }} نسخ رقم الجهاز</button><p class="mut" style="margin-top:10px">نسيت الكود أو لا يعمل؟ أرسل <b>رقم الجهاز</b> أعلاه إلى المالك ليصدر لك كوداً جديداً لنفس الجهاز.</p><p class="mut" style="margin-top:10px"><a href="/request">أو أرسل طلب التفعيل بالبريد إلى المالك ←</a></p>
<form method="post" style="margin-top:16px">{{ csrf() }}<textarea name="key" rows="4" style="width:100%;direction:ltr" placeholder="الصق كود التفعيل هنا" required></textarea><br><br><button>{{ ic('check') }} تفعيل</button></form>
{% if reason %}<p class="bad">{{ reason }}</p>{% endif %}</div>{% endblock %}"""

# ------------------------------------------------------------------ الرئيسية والمجموعات
T["home.html"] = r"""{% extends 'base.html' %}{% block body %}
<div class="hello"><div><h1>مرحباً، {{ user.full_name or user.username }} 👋</h1><p>{{ company }} · هيكلية البرنامج كاملة بالأسفل - اضغط على أي أيقونة للدخول</p></div></div>
<div class="stats">
<div class="stat glass" style="--h:230"><span class="ico">{{ ic('users') }}</span><div><b>{{ s.emps }}</b><span>الموظفون</span></div></div>
<div class="stat glass" style="--h:150"><span class="ico">{{ ic('check') }}</span><div><b>{{ s.present }}</b><span>حضروا اليوم</span></div></div>
<div class="stat glass" style="--h:40"><span class="ico">{{ ic('clock') }}</span><div><b>{{ s.late }}</b><span>متأخرون</span></div></div>
<div class="stat glass" style="--h:300"><span class="ico">{{ ic('eye') }}</span><div><b>{{ s.waiting }}</b><span>لم يبصموا بعد</span></div></div>
<div class="stat glass" style="--h:190"><span class="ico">{{ ic('sun') }}</span><div><b>{{ s.leave }}</b><span>في إجازة</span></div></div></div>
<div class="groups">{% for g in groups %}{% if g.visible %}<section class="grp glass {{ 'hr' if g.special }}" style="--h:{{ g.hue }}">
<div class="gh"><span class="ico">{{ ic(g.icon) }}</span><div><h2>{{ g.title }}</h2><small>{{ g.desc }}</small></div><a class="chip more" href="/g/{{ g.key }}">فتح القسم {{ ic('arrow') }}</a></div>
<div class="tiles">{% for it in g.tiles %}{% if tile_ok(it) %}{{ tile(it.url, it.label, it.icon, g.hue, it.desc) }}{% endif %}{% endfor %}</div></section>{% endif %}{% endfor %}</div>
<div class="row" style="margin-top:18px"><section class="box"><h2>{{ ic('activity') }} آخر البصمات (مباشر)</h2><ul id="live"></ul></section>
<section class="box"><h2>{{ ic('device') }} حالة الأجهزة</h2><div id="devs"></div></section></div>{% endblock %}"""

T["group.html"] = r"""{% extends 'base.html' %}{% block body %}<section class="grp glass {{ 'hr' if grp.special }}" style="--h:{{ grp.hue }}">
<div class="gh"><span class="ico">{{ ic(grp.icon) }}</span><div><h2>{{ grp.title }}</h2><small>{{ grp.desc }}</small></div></div>
<div class="tiles">{% for it in grp.tiles %}{% if tile_ok(it) %}{{ tile(it.url, it.label, it.icon, grp.hue, it.desc) }}{% endif %}{% endfor %}</div></section>
{% if extra %}<div class="stats" style="margin-top:18px">{% for k,v,i in extra %}<div class="stat glass" style="--h:{{ grp.hue }}"><span class="ico">{{ ic(i) }}</span><div><b>{{ v }}</b><span>{{ k }}</span></div></div>{% endfor %}</div>{% endif %}{% endblock %}"""

T["live.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('activity') }} البصمات المباشرة</h1><div class="sp"></div>
{% if can('devices') %}<form method="post" action="/devices/collect_all" data-confirm="جمع البيانات من كل الأجهزة الآن؟">{{ csrf() }}<button data-busy="جاري الجمع...">{{ ic('refresh') }} جمع البيانات من كل الأجهزة</button></form>{% endif %}</div>
<div class="row"><section class="box"><h2>{{ ic('fingerprint') }} كل بصمة تظهر لحظة حدوثها</h2><ul id="live"></ul></section><section class="box"><h2>{{ ic('device') }} الأجهزة</h2><div id="devs"></div></section></div>{% endblock %}"""

# ------------------------------------------------------------------ الموظفون
T["employees.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('users') }} الموظفون</h1><div class="sp"></div>
{% if can('employees') %}<a class="btn" href="/employees/edit">{{ ic('user-plus') }} موظف جديد</a>{% endif %}</div>
<form class="bar" method="get"><input name="q" placeholder="بحث بالاسم أو الرقم أو الهاتف" value="{{ q }}"><select name="dept"><option value="">كل الأقسام</option>{% for d in depts %}<option value="{{ d.id }}" {{ 'selected' if dept==d.id|string }}>{{ d.name_ar }}</option>{% endfor %}</select>
<select name="st"><option value="">الكل</option><option value="1" {{ 'selected' if st=='1' }}>فعّال</option><option value="0" {{ 'selected' if st=='0' }}>موقوف</option></select><button class="g">{{ ic('search') }} بحث</button></form>
<div class="scroll"><table><tr><th>رقم المستخدم</th><th>الاسم بالعربي</th><th>Name (English)</th><th>القسم</th><th>المسمى</th><th>الراتب</th><th>الوردية</th><th>طرق التسجيل</th><th>الحالة</th><th></th></tr>
{% for r in rows %}<tr><td><b>{{ r.code }}</b></td><td>{{ r.name_ar or '—' }}</td><td dir="ltr" style="text-align:right">{{ r.name_en or '—' }}</td><td>{{ r.dept or '—' }}</td><td>{{ r.job_title or '—' }}</td>
<td>{{ stypes.get(r.salary_type,'') }}</td><td>{{ shift_names.get(r.shift_id,'-') }}</td><td>{{ auth_chips(r.auth_methods) }}</td><td><span class="badge {{ 'ok' if r.active else 'bad' }}">{{ 'فعّال' if r.active else 'موقوف' }}</span></td>
<td>{% if can('employees') %}<a class="btn g sm" href="/employees/edit?id={{ r.id }}">{{ ic('edit') }} تعديل</a>{% endif %}</td></tr>{% else %}<tr><td colspan="10" class="mut">لا يوجد موظفون. أضف موظفاً أو اسحب المستخدمين من جهاز البصمة.</td></tr>{% endfor %}</table></div>
<p class="mut">{{ rows|length }} موظف</p>{% endblock %}"""

T["employee.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('user') }} {{ 'تعديل موظف' if e else 'موظف جديد' }}</h1></div>
<form method="post" action="/employees/save">{{ csrf() }}<input type="hidden" name="id" value="{{ e.id if e else '' }}">
<div class="row3"><section class="card"><h2>{{ ic('id') }} البيانات الأساسية</h2><div class="form">
<label>رقم المستخدم (نفسه على جهاز البصمة)<input name="code" required value="{{ e.code if e else '' }}" {{ 'readonly' if e }}></label>
<label>الاسم بالعربي<input name="name_ar" value="{{ e.name_ar if e else '' }}"></label><label>Name in English<input name="name_en" dir="ltr" value="{{ e.name_en if e else '' }}"></label>
<label>رقم الهوية<input name="national_id" value="{{ e.national_id if e else '' }}"></label><label>الهاتف<input name="phone" value="{{ e.phone if e else '' }}"></label><label>البريد<input name="email" dir="ltr" value="{{ e.email if e else '' }}"></label></div></section>
<section class="card"><h2>{{ ic('briefcase') }} الوظيفة والدوام</h2><div class="form"><label>القسم<select name="dept_id"><option value="">— بدون —</option>{% for d in depts %}<option value="{{ d.id }}" {{ 'selected' if e and e.dept_id==d.id }}>{{ d.name_ar }}</option>{% endfor %}</select></label>
<label>المسمى الوظيفي<input name="job_title" value="{{ e.job_title if e else '' }}"></label><label>تاريخ التعيين<input type="date" name="hire_date" value="{{ e.hire_date if e else '' }}"></label>
<label>الوردية<select name="shift_id">{% for s in shifts %}<option value="{{ s.id }}" {{ 'selected' if e and e.shift_id==s.id }} {{ 'disabled' if not s.active }}>{{ s.name }}{{ ' (معطّلة)' if not s.active }}</option>{% endfor %}</select></label>
<label class="chk"><input type="checkbox" name="active" {{ 'checked' if (not e) or e.active }}> موظف فعّال</label></div></section>
<section class="card"><h2>{{ ic('dollar') }} الراتب</h2><div class="form"><label>نوع الراتب<select name="salary_type">{% for k,v in stypes.items() %}<option value="{{ k }}" {{ 'selected' if e and e.salary_type==k }}>{{ v }}</option>{% endfor %}</select></label>
<label>سعر الساعة (للراتب بالساعة)<input name="hourly_rate" type="number" step="0.01" min="0" value="{{ e.hourly_rate if e else 0 }}"></label>
<label>الراتب الشهري (للراتب الثابت)<input name="base_salary" type="number" step="0.01" min="0" value="{{ e.base_salary if e else 0 }}"></label>
<label>بدلات شهرية ثابتة (سكن/مواصلات)<input name="allowances" type="number" step="0.01" min="0" value="{{ e.allowances if e else 0 }}"></label></div></section>
<section class="card"><h2>{{ ic('fingerprint') }} البصمة وطرق التسجيل المصرّح بها</h2><div class="perms">{% for k,v in methods.items() %}<label class="chk"><input type="checkbox" name="auth" value="{{ k }}" {{ 'checked' if k in cur }}> {{ ic(micon[k]) }} {{ v }}</label>{% endfor %}</div>
<div class="form"><label>رقم البطاقة<input name="card_no" dir="ltr" value="{{ e.card_no if e else '' }}"></label><label>صلاحية على الجهاز<select name="priv"><option value="0" {{ 'selected' if not e or e.device_privilege==0 }}>مستخدم عادي</option><option value="14" {{ 'selected' if e and e.device_privilege==14 }}>مدير الجهاز</option></select></label></div>
<p class="mut">تسجيل البصمة نفسها (إصبع/كف) يتم على الجهاز. هنا تحدد الطرق المصرّح للموظف بالتبصيم بها؛ أي بصمة بطريقة غير مصرّحة تُعلَّم في سجل البصمات.</p></section></div>
<section class="card" style="margin-top:16px"><div class="form"><label>ملاحظات<textarea name="notes" rows="2">{{ e.notes if e else '' }}</textarea></label></div></section>
<div class="bar" style="margin-top:14px"><button>{{ ic('check') }} حفظ</button><a class="btn g" href="/employees">إلغاء</a></div></form>{% endblock %}"""

T["departments.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('building') }} الأقسام</h1></div>
<form method="post" action="/departments/save" class="card">{{ csrf() }}<input type="hidden" name="id" value="{{ e.id if e else '' }}"><h2>{{ 'تعديل قسم' if e else 'إضافة قسم' }}</h2>
<div class="form"><label>اسم القسم بالعربي<input name="name_ar" required value="{{ e.name_ar if e else '' }}"></label><label>Department (English)<input name="name_en" dir="ltr" value="{{ e.name_en if e else '' }}"></label><label>مدير القسم<input name="manager" value="{{ e.manager if e else '' }}"></label></div>
<button>{{ ic('check') }} حفظ</button> {% if e %}<a class="btn g" href="/departments">إلغاء</a>{% endif %}</form><br>
<div class="scroll"><table><tr><th>القسم</th><th>English</th><th>المدير</th><th>عدد الموظفين</th><th></th></tr>{% for r in rows %}<tr><td>{{ r.name_ar }}</td><td dir="ltr" style="text-align:right">{{ r.name_en }}</td><td>{{ r.manager }}</td><td>{{ r.n }}</td>
<td><a class="btn g sm" href="/departments?edit={{ r.id }}">{{ ic('edit') }}</a> <form method="post" action="/departments/{{ r.id }}/delete" style="display:inline" data-confirm="حذف القسم؟ (يبقى الموظفون بدون قسم)">{{ csrf() }}<button class="r sm">{{ ic('trash') }}</button></form></td></tr>{% endfor %}</table></div>{% endblock %}"""

T["leaves.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('sun') }} الإجازات</h1></div>
<form method="post" action="/leaves/save" class="card">{{ csrf() }}<h2>تسجيل إجازة</h2><div class="form"><label>الموظف<select name="code" required>{% for e in emps %}<option value="{{ e.code }}">{{ e.code }} - {{ e.name }}</option>{% endfor %}</select></label>
<label>النوع<select name="kind">{% for k,v in kinds.items() %}<option value="{{ k }}">{{ v[0] }}{{ '' if v[1] else ' (بدون راتب)' }}</option>{% endfor %}</select></label><label>من<input type="date" name="start" required></label><label>إلى<input type="date" name="end" required></label>
<label>الحالة<select name="status"><option value="approved">معتمدة</option><option value="pending">بانتظار الاعتماد</option></select></label><label>ملاحظة<input name="note"></label></div><button>{{ ic('check') }} حفظ</button></form><br>
<div class="scroll"><table><tr><th>الموظف</th><th>النوع</th><th>من</th><th>إلى</th><th>الأيام</th><th>الحالة</th><th>ملاحظة</th><th></th></tr>{% for r in rows %}<tr><td>{{ r.code }} - {{ r.name }}</td><td>{{ kinds.get(r.kind,(r.kind,))[0] }}</td><td>{{ r.start }}</td><td>{{ r.end }}</td><td>{{ r.days }}</td>
<td><span class="badge {{ {'approved':'ok','pending':'warn','rejected':'bad'}[r.status] }}">{{ {'approved':'معتمدة','pending':'بانتظار','rejected':'مرفوضة'}[r.status] }}</span></td><td>{{ r.note }}</td><td>
{% if r.status!='approved' %}<form method="post" action="/leaves/{{ r.id }}/status" style="display:inline">{{ csrf() }}<input type="hidden" name="st" value="approved"><button class="ok sm">اعتماد</button></form>{% endif %}
{% if r.status=='pending' %}<form method="post" action="/leaves/{{ r.id }}/status" style="display:inline">{{ csrf() }}<input type="hidden" name="st" value="rejected"><button class="g sm">رفض</button></form>{% endif %}
<form method="post" action="/leaves/{{ r.id }}/delete" style="display:inline" data-confirm="حذف الإجازة؟">{{ csrf() }}<button class="r sm">{{ ic('trash') }}</button></form></td></tr>{% else %}<tr><td colspan="8" class="mut">لا توجد إجازات</td></tr>{% endfor %}</table></div>
<p class="mut">الإجازة المعتمدة تظهر في تقرير الدوام بدل «غياب». المدفوعة تُحتسب براتب كامل، وغير المدفوعة تُخصم من الراتب الشهري.</p>{% endblock %}"""

T["advances.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('wallet') }} السلف</h1></div>
<form method="post" action="/advances/save" class="card">{{ csrf() }}<h2>تسجيل سلفة</h2><div class="form"><label>الموظف<select name="code" required>{% for e in emps %}<option value="{{ e.code }}">{{ e.code }} - {{ e.name }}</option>{% endfor %}</select></label>
<label>المبلغ<input name="amount" type="number" step="0.01" min="0.01" required></label><label>عدد الأقساط (أشهر)<input name="months" type="number" min="1" max="60" value="1"></label><label>يبدأ الخصم من شهر<input type="month" name="start_month" value="{{ month }}" required></label><label>ملاحظة<input name="note"></label></div>
<button>{{ ic('check') }} حفظ</button></form><br><div class="scroll"><table><tr><th>الموظف</th><th>المبلغ</th><th>الأقساط</th><th>القسط الشهري</th><th>من شهر</th><th>ملاحظة</th><th></th></tr>
{% for r in rows %}<tr><td>{{ r.code }} - {{ r.name }}</td><td>{{ '%.2f'|format(r.amount) }}</td><td>{{ r.months }}</td><td>{{ '%.2f'|format(r.amount/r.months) }}</td><td>{{ r.start_month }}</td><td>{{ r.note }}</td>
<td><form method="post" action="/advances/{{ r.id }}/delete" data-confirm="حذف السلفة؟">{{ csrf() }}<button class="r sm">{{ ic('trash') }}</button></form></td></tr>{% else %}<tr><td colspan="7" class="mut">لا توجد سلف</td></tr>{% endfor %}</table></div>
<p class="mut">القسط يُخصم تلقائياً من كشف الراتب في كل شهر من أشهر التقسيط.</p>{% endblock %}"""

# ------------------------------------------------------------------ الورديات والعطل
T["shifts.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('layers') }} الورديات</h1></div>
<div class="card glass" style="margin-bottom:16px"><form method="post" action="/shifts/system" class="switch">{{ csrf() }}<span class="state {{ 'ok' if enabled else 'off' }}">نظام الورديات: {{ 'مفعّل' if enabled else 'غير مفعّل' }}</span>
<input type="hidden" name="on" value="{{ '0' if enabled else '1' }}"><button class="{{ 'g' if enabled else 'ok' }}">{{ ic('power') }} {{ 'تعطيل النظام' if enabled else 'تفعيل النظام' }}</button>
<small>عند التعطيل يُطبَّق دوام واحد (أول وردية فعّالة) على كل الموظفين. عند التفعيل لكل موظف ورديته.</small></form></div>
<form method="post" action="/shifts/save" class="card">{{ csrf() }}<h2>{{ 'تعديل وردية' if e else 'إضافة وردية' }}</h2><input type="hidden" name="id" value="{{ e.id if e else '' }}">
<div class="form"><label>الاسم<input name="name" required value="{{ e.name if e else '' }}"></label><label>Name (English)<input name="name_en" dir="ltr" value="{{ e.name_en if e else '' }}"></label>
<label>بداية الدوام<input type="time" name="start" required value="{{ e.start if e else '08:00' }}"></label><label>نهاية الدوام<input type="time" name="end" required value="{{ e.end if e else '16:00' }}"></label>
<label>سماح التأخير (دقيقة)<input type="number" name="grace" min="0" value="{{ e.grace_min if e else 10 }}"></label><label>استراحة تُخصم (دقيقة)<input type="number" name="brk" min="0" value="{{ e.break_min if e else 0 }}"></label>
<label>معامل الإضافي<input type="number" step="0.05" min="1" name="ot" value="{{ e.ot_mult if e else 1.5 }}"></label></div>
<p class="mut">إن كانت النهاية أصغر من البداية (مثل 22:00 إلى 06:00) تُعتبر وردية ليلية تعبر منتصف الليل. أيام العطلة الأسبوعية:</p><div class="bar">{% for i,n in days %}<label class="chk"><input type="checkbox" name="wk" value="{{ i }}" {{ 'checked' if (e.weekend if e else '4,5').split(',')|select('equalto', i|string)|list }}> {{ n }}</label>{% endfor %}</div>
<label class="chk"><input type="checkbox" name="active" {{ 'checked' if (not e) or e.active }}> الوردية مفعّلة</label><br><button>{{ ic('check') }} حفظ</button> {% if e %}<a class="btn g" href="/shifts">إلغاء</a>{% endif %}</form><br>
<div class="scroll"><table><tr><th>الوردية</th><th>من</th><th>إلى</th><th>سماح</th><th>استراحة</th><th>الإضافي</th><th>العطلة</th><th>الموظفون</th><th>الحالة</th><th></th></tr>
{% for r in rows %}<tr><td><b>{{ r.name }}</b> {% if r.overnight %}<span class="badge">🌙 ليلية</span>{% endif %}</td><td>{{ r.start }}</td><td>{{ r.end }}</td><td>{{ r.grace_min }}</td><td>{{ r.break_min }}</td><td>×{{ r.ot_mult }}</td><td>{{ weekend_text(r.weekend) }}</td><td>{{ r.n }}</td>
<td><span class="badge {{ 'ok' if r.active else 'bad' }}">{{ 'مفعّلة' if r.active else 'معطّلة' }}</span></td><td><a class="btn g sm" href="/shifts?edit={{ r.id }}">{{ ic('edit') }}</a>
<form method="post" action="/shifts/{{ r.id }}/toggle" style="display:inline">{{ csrf() }}<button class="g sm">{{ 'تعطيل' if r.active else 'تفعيل' }}</button></form>
<form method="post" action="/shifts/{{ r.id }}/delete" style="display:inline" data-confirm="حذف الوردية؟">{{ csrf() }}<button class="r sm">{{ ic('trash') }}</button></form></td></tr>{% endfor %}</table></div>{% endblock %}"""

T["holidays.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('calendar') }} العطل الرسمية</h1></div>
<form method="post" class="card bar">{{ csrf() }}<input type="date" name="day" required><input name="name" placeholder="اسم العطلة" required><button>{{ ic('plus') }} إضافة</button></form><br>
<div class="scroll"><table><tr><th>التاريخ</th><th>الاسم</th><th></th></tr>{% for r in rows %}<tr><td>{{ r.day }}</td><td>{{ r.name }}</td><td><form method="post" action="/holidays/delete" style="display:inline">{{ csrf() }}<input type="hidden" name="day" value="{{ r.day }}"><button class="r sm">{{ ic('trash') }}</button></form></td></tr>{% endfor %}</table></div>{% endblock %}"""

# ------------------------------------------------------------------ الأجهزة والبصمات
T["devices.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('device') }} أجهزة البصمة</h1></div>
<form method="post" action="/devices/save" class="card">{{ csrf() }}<h2>{{ 'تعديل جهاز' if e else 'إضافة جهاز' }}</h2><input type="hidden" name="id" value="{{ e.id if e else '' }}">
<div class="form"><label>الاسم<input name="name" required value="{{ e.name if e else '' }}"></label><label>عنوان IP<input name="ip" required dir="ltr" value="{{ e.ip if e else '192.168.1.201' }}"></label>
<label>المنفذ<input name="port" type="number" value="{{ e.port if e else 4370 }}"></label><label>كلمة سر الاتصال (0 = بدون)<input name="password" type="number" value="{{ e.password if e else 0 }}"></label>
<label class="chk"><input type="checkbox" name="enabled" {{ 'checked' if (not e) or e.enabled }}> مفعّل</label><label class="chk"><input type="checkbox" name="live" {{ 'checked' if (not e) or e.live }}> التقاط مباشر للبصمات</label></div>
<button>{{ ic('check') }} حفظ</button> {% if e %}<a class="btn g" href="/devices">إلغاء</a>{% endif %}</form><br>
{% for d in rows %}<div class="card" style="margin-bottom:14px"><div class="bar"><b>{{ ic('device') }} {{ d.name }}</b><span dir="ltr" class="mut">{{ d.ip }}:{{ d.port }}</span>
<span><span class="dot {{ st.get(d.id,{}).get('state','') }}"></span> {{ st.get(d.id,{}).get('msg','—') }}</span><span class="mut">آخر جمع: {{ d.last_sync or '—' }}</span></div>
<div class="bar"><button type="button" class="js-test g" data-id="{{ d.id }}">{{ ic('wifi') }} فحص الاتصال</button>
<form method="post" action="/devices/{{ d.id }}/collect">{{ csrf() }}<button data-busy="جاري الجمع...">{{ ic('refresh') }} جمع البصمات</button></form>
<form method="post" action="/devices/{{ d.id }}/pull" data-confirm="سحب المستخدمين (الأرقام والأسماء والبطاقات) من الجهاز؟ لن تُستبدل أسماء مدخلة في البرنامج.">{{ csrf() }}<button class="g" data-busy="جاري السحب...">{{ ic('download') }} سحب المستخدمين من الجهاز</button></form>
<form method="post" action="/devices/{{ d.id }}/push" data-confirm="إرسال الموظفين الفعّالين إلى الجهاز؟ سيُحدَّث اسم وبطاقة كل مستخدم يحمل نفس الرقم.">{{ csrf() }}<button class="g" data-busy="جاري الإرسال...">{{ ic('upload') }} إرسال الموظفين للجهاز</button></form>
<form method="post" action="/devices/{{ d.id }}/settime">{{ csrf() }}<button class="g">{{ ic('clock') }} ضبط الوقت</button></form>
<a class="btn g" href="/devices?edit={{ d.id }}">{{ ic('edit') }} تعديل</a><form method="post" action="/devices/{{ d.id }}/delete" data-confirm="حذف الجهاز (البصمات المحفوظة تبقى)؟">{{ csrf() }}<button class="r">{{ ic('trash') }}</button></form></div>
<div id="res-{{ d.id }}"></div></div>{% endfor %}{% endblock %}"""

T["punches.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('list') }} سجل البصمات</h1></div>
<form class="bar" method="get"><input type="date" name="d1" value="{{ d1 }}"><input type="date" name="d2" value="{{ d2 }}"><input name="code" placeholder="رقم الموظف" value="{{ code }}"><button class="g">{{ ic('search') }} بحث</button></form>
{% if can('punches') %}<form method="post" action="/punches/add" class="card bar">{{ csrf() }}<b>بصمة يدوية:</b><input name="code" placeholder="الرقم" required><input type="datetime-local" name="ts" required><button>{{ ic('plus') }} إضافة</button></form><br>{% endif %}
<div class="scroll"><table><tr><th>#</th><th>الرقم</th><th>الاسم</th><th>الوقت</th><th>طريقة التسجيل</th><th>الجهاز</th><th>المصدر</th></tr>{% for r in rows %}<tr><td>{{ r.id }}</td><td>{{ r.code }}</td><td>{{ r.name or '' }}</td><td dir="ltr">{{ r.ts }}</td>
<td>{{ ic(r.micon) }} {{ r.mlabel }} {% if r.unauth %}<span class="badge bad">غير مصرّح</span>{% endif %}</td><td>{{ r.dev or '—' }}</td><td>{{ r.source }}</td></tr>{% endfor %}</table></div>
<p class="mut">يُعرض أحدث {{ rows|length }} سجل (حد أقصى 500).</p>{% endblock %}"""

T["biometrics.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('fingerprint') }} طرق التسجيل (بصمة إصبع / كف / كلمة مرور)</h1></div>
<div class="stats">{% for k,v in methods.items() %}<div class="stat glass" style="--h:{{ loop.index*50+180 }}"><span class="ico">{{ ic(micon[k]) }}</span><div><b>{{ usage.get(k,0) }}</b><span>{{ v }} (30 يوماً)</span></div></div>{% endfor %}
<div class="stat glass" style="--h:350"><span class="ico">{{ ic('alert') }}</span><div><b>{{ unauth }}</b><span>بصمات غير مصرّحة</span></div></div></div>
<form method="post" action="/biometrics/save">{{ csrf() }}<div class="scroll"><table><tr><th>الرقم</th><th>الاسم</th>{% for k,v in methods.items() %}<th>{{ ic(micon[k]) }} {{ v }}</th>{% endfor %}</tr>
{% for r in rows %}<tr><td>{{ r.code }}<input type="hidden" name="ids" value="{{ r.id }}"></td><td>{{ r.name_ar or r.name_en or '—' }}{% if r.name_ar and r.name_en %} <small dir="ltr">/ {{ r.name_en }}</small>{% endif %}</td>
{% for k in methods %}<td><input type="checkbox" name="m{{ r.id }}" value="{{ k }}" {{ 'checked' if k in r.auth_methods.split(',') }}></td>{% endfor %}</tr>{% endfor %}</table></div>
<div class="bar" style="margin-top:14px"><button>{{ ic('check') }} حفظ الصلاحيات</button></div></form>
<p class="mut">حدّد لكل موظف طرق التبصيم المسموحة. من «الإعدادات» يمكنك تفعيل «استبعاد البصمات غير المصرّحة من حساب الدوام والراتب»؛ وإلا تبقى محسوبة وتُعلَّم فقط.</p>{% endblock %}"""

# ------------------------------------------------------------------ التقارير والرواتب
T["report.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('chart') }} تقرير الدوام</h1></div>
<form class="bar" method="get"><select name="emp">{% for e in emps %}<option value="{{ e.code }}" {{ 'selected' if e.code==sel }}>{{ e.code }} - {{ e.name }}</option>{% endfor %}</select><input type="month" name="month" value="{{ month }}"><button class="g">{{ ic('eye') }} عرض</button>
{% if sel and can('export') %}<a class="btn g" href="/report/export?emp={{ sel }}&month={{ month }}&fmt=xlsx">{{ ic('download') }} Excel</a><a class="btn g" href="/report/export?emp={{ sel }}&month={{ month }}&fmt=pdf">{{ ic('download') }} PDF</a>
<a class="btn g" href="/report/export_all?month={{ month }}&fmt=xlsx">كل الموظفين (ZIP Excel)</a><a class="btn g" href="/report/export_all?month={{ month }}&fmt=pdf">كل الموظفين (ZIP PDF)</a>{% endif %}</form>
{% if rows %}<div class="stats"><div class="stat glass" style="--h:150"><span class="ico">{{ ic('check') }}</span><div><b>{{ t.present }}</b><span>أيام الحضور</span></div></div><div class="stat glass" style="--h:350"><span class="ico">{{ ic('x') }}</span><div><b>{{ t.absent }}</b><span>أيام الغياب</span></div></div>
<div class="stat glass" style="--h:190"><span class="ico">{{ ic('sun') }}</span><div><b>{{ t.leave_paid + t.leave_unpaid }}</b><span>أيام إجازة</span></div></div><div class="stat glass" style="--h:230"><span class="ico">{{ ic('clock') }}</span><div><b>{{ t.worked }}</b><span>ساعات العمل</span></div></div>
<div class="stat glass" style="--h:40"><span class="ico">{{ ic('award') }}</span><div><b>{{ t.ot }}</b><span>ساعات إضافية</span></div></div><div class="stat glass" style="--h:300"><span class="ico">{{ ic('alert') }}</span><div><b>{{ t.late_min }}</b><span>دقائق التأخير</span></div></div></div>
<div class="scroll"><table><tr><th>التاريخ</th><th>اليوم</th><th>الحالة</th><th>الدخول</th><th>الخروج</th><th>ساعات العمل</th><th>إضافي</th><th>تأخير (د)</th><th>البصمات</th></tr>
{% for r in rows %}<tr><td>{{ r.date }}</td><td>{{ r.day }}</td><td class="{{ cls(r.status) }}">{{ r.status }}</td><td>{{ r.first.strftime('%H:%M') if r.first else '-' }}</td><td>{{ r.last.strftime('%H:%M') if r.last else '-' }}{{ ' 🌙' if r.overnight and r.last and r.last.date()!=r.date }}</td>
<td>{{ '%.2f'|format(r.worked) }}</td><td>{{ '%.2f'|format(r.ot) }}</td><td>{{ r.late or '' }}</td><td>{{ r.n }}</td></tr>{% endfor %}</table></div>{% endif %}{% endblock %}"""

T["payroll.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('dollar') }} الرواتب</h1>
<span class="badge {{ 'ok' if run and run.status=='paid' else ('warn' if run else '') }}">{{ ('مصروف ' + run.paid_at) if run and run.status=='paid' else (('معتمد · ' + run.approved_by + ' · ' + run.approved_at) if run else 'مسودة (غير معتمد)') }}</span></div>
<form class="bar" method="get"><input type="month" name="month" value="{{ month }}"><button class="g">{{ ic('eye') }} عرض</button>
{% if can('export') %}<a class="btn g" href="/payroll/export?month={{ month }}&fmt=xlsx">{{ ic('download') }} Excel</a><a class="btn g" href="/payroll/export?month={{ month }}&fmt=pdf">{{ ic('download') }} PDF</a>{% endif %}
{% if can('payroll_approve') %}{% if not run %}<button type="submit" formmethod="post" formaction="/payroll/approve?month={{ month }}" class="ok">{{ ic('check') }} اعتماد الشهر</button>
{% else %}{% if run.status!='paid' %}<button type="submit" formmethod="post" formaction="/payroll/pay?month={{ month }}" class="ok">{{ ic('wallet') }} تحديد كمصروف</button>{% endif %}
<button type="submit" formmethod="post" formaction="/payroll/reopen?month={{ month }}" class="r" data-confirm="إعادة فتح الشهر المعتمد؟">{{ ic('refresh') }} إعادة فتح</button>{% endif %}{% endif %}<input type="hidden" name="_csrf" value="{{ csrf_token() }}"></form>
<div class="stats"><div class="stat glass" style="--h:150"><span class="ico">{{ ic('dollar') }}</span><div><b>{{ '%.2f'|format(total) }}</b><span>إجمالي صافي الرواتب {{ currency }}</span></div></div><div class="stat glass" style="--h:230"><span class="ico">{{ ic('users') }}</span><div><b>{{ pays|length }}</b><span>موظف</span></div></div></div>
<div class="scroll"><table><tr><th>الرقم</th><th>الاسم</th><th>النوع</th><th>حضور</th><th>ساعات</th><th>إضافي</th><th>الأساسي</th><th>أجر الإضافي</th><th>بدلات</th><th>مكافأة</th><th>غياب/تأخير</th><th>سلف</th><th>تأمين/ضريبة</th><th>خصم</th><th>الصافي</th><th></th></tr>
{% for p in pays %}<tr><td>{{ p.emp.code }}</td><td>{{ p.emp.name }}</td><td>{{ stypes.get(p.stype,'') }}</td><td>{{ p.t.present }}</td><td>{{ '%.2f'|format(p.t.normal) }}</td><td>{{ '%.2f'|format(p.t.ot) }}</td><td>{{ '%.2f'|format(p.base) }}</td><td>{{ '%.2f'|format(p.otpay) }}</td>
<td>{{ '%.2f'|format(p.allow + p.leave_pay) }}</td><td>{{ p.bonus }}</td><td class="bad">{{ '%.2f'|format(p.absence_ded + p.late_ded) }}</td><td class="bad">{{ '%.2f'|format(p.adv) }}</td><td class="bad">{{ '%.2f'|format(p.insurance + p.tax) }}</td><td class="bad">{{ p.ded }}</td><td><b>{{ '%.2f'|format(p.net) }}</b></td>
<td>{% if not run and can('payroll') %}<a class="btn g sm" href="/payroll/adjust/{{ p.emp.code }}?month={{ month }}">{{ ic('award') }}</a> {% endif %}{% if can('export') %}<a class="btn g sm" href="/payslip/{{ p.emp.code }}?month={{ month }}">{{ ic('file') }} قسيمة</a>{% endif %}</td></tr>{% endfor %}</table></div>
<p class="mut">الشهر المعتمد يُجمَّد: أي تعديل لاحق على الأسعار أو البصمات لا يغيّر كشفه إلا بعد «إعادة فتح».</p>{% endblock %}"""

T["adjust.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('award') }} مكافأة / خصم — {{ emp.name }} ({{ month }})</h1></div>
<form method="post" class="card">{{ csrf() }}<div class="form"><label>مكافأة<input name="bonus" type="number" step="0.01" min="0" value="{{ a.bonus if a else 0 }}"></label>
<label>خصم<input name="ded" type="number" step="0.01" min="0" value="{{ a.deduction if a else 0 }}"></label><label>ملاحظة<input name="note" value="{{ a.note if a else '' }}"></label></div><button>{{ ic('check') }} حفظ</button> <a class="btn g" href="/payroll?month={{ month }}">رجوع</a></form>{% endblock %}"""

# ------------------------------------------------------------------ الإدارة
T["users.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('shield') }} المستخدمون والصلاحيات</h1></div>
<form method="post" action="/users/save" class="card">{{ csrf() }}<h2>{{ 'تعديل مستخدم' if e else 'إضافة مستخدم' }}</h2><input type="hidden" name="id" value="{{ e.id if e else '' }}">
<div class="form"><label>الاسم الكامل<input name="full_name" value="{{ e.full_name if e else '' }}"></label><label>اسم المستخدم (للدخول)<input name="username" required dir="ltr" value="{{ e.username if e else '' }}" {{ 'readonly' if e }}></label>
<label>{{ 'كلمة سر جديدة (اتركها فارغة بلا تغيير)' if e else 'كلمة السر' }}<input name="password" type="password" {{ '' if e else 'required' }} autocomplete="new-password"></label>
<label>الدور<select name="role">{% for k,v in roles.items() %}<option value="{{ k }}" {{ 'selected' if e and e.role==k }}>{{ v[0] }}</option>{% endfor %}</select></label>
<label class="chk"><input type="checkbox" name="active" {{ 'checked' if (not e) or e.active }}> فعّال</label></div>
<p class="mut">الصلاحيات (مدير النظام يملك الكل تلقائياً؛ لبقية الأدوار فعّل ما يلزم):</p><div class="perms">{% for k,v in perms.items() %}<label class="chk"><input type="checkbox" name="perm" value="{{ k }}" {{ 'checked' if k in cur }}> {{ v }}</label>{% endfor %}</div>
<button>{{ ic('check') }} حفظ</button> {% if e %}<a class="btn g" href="/users">إلغاء</a>{% endif %}</form><br>
<div class="scroll"><table><tr><th>المستخدم</th><th>الاسم</th><th>الدور</th><th>آخر دخول</th><th>الحالة</th><th></th></tr>{% for r in rows %}<tr><td>{{ r.username }}</td><td>{{ r.full_name }}</td><td>{{ roles[r.role][0] if r.role in roles else r.role }}</td><td dir="ltr">{{ r.last_login or '—' }}</td>
<td><span class="badge {{ 'ok' if r.active else 'bad' }}">{{ 'فعّال' if r.active else 'موقوف' }}</span></td><td><a class="btn g sm" href="/users?edit={{ r.id }}">{{ ic('edit') }} تعديل</a></td></tr>{% endfor %}</table></div>{% endblock %}"""

T["backup.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('database') }} النسخ الاحتياطي</h1></div><div class="row">
<form method="post" action="/backup/create" class="card">{{ csrf() }}<h2>{{ ic('download') }} نسخة مشفّرة للتنزيل</h2><p class="mut">تُشفّر بكلمة سر تختارها. بدونها لا يمكن فتح النسخة، فاحفظها جيداً.</p>
<div class="form"><label>كلمة سر النسخة<input type="password" name="pw" required minlength="8" autocomplete="new-password"></label></div><button data-busy="جاري التجهيز...">{{ ic('download') }} تنزيل نسخة مشفّرة</button></form>
<form method="post" action="/backup/restore" enctype="multipart/form-data" class="card" data-confirm="سيتم استبدال كل البيانات الحالية بالنسخة. متابعة؟">{{ csrf() }}<h2>{{ ic('upload') }} استعادة نسخة</h2>
<div class="form"><label>الملف (.zkb)<input type="file" name="f" required></label><label>كلمة السر<input type="password" name="pw" required></label></div><button class="r">{{ ic('upload') }} استعادة</button></form></div>
<br><div class="card"><h2>{{ ic('clock') }} النسخ التلقائية اليومية (مشفّرة)</h2><p class="mut">تُحفظ في: {{ folder }} (آخر 14 يوماً)</p>{% for f in autos %}<form method="post" action="/backup/restore_auto" class="bar" data-confirm="استعادة هذه النسخة؟ ستُستبدل البيانات الحالية.">{{ csrf() }}<input type="hidden" name="name" value="{{ f }}"><span dir="ltr">{{ f }}</span><button class="g sm">استعادة</button></form>{% else %}<div class="mut">لا يوجد بعد</div>{% endfor %}</div>{% endblock %}"""

T["audit.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('eye') }} سجل التدقيق</h1><span class="badge {{ 'ok' if ok else 'bad' }}">سلامة السجل: {{ 'سليم - لم يُعبث به' if ok else 'تم اكتشاف تعديل عند السجل رقم %d' % bad }}</span></div>
<div class="scroll"><table><tr><th>#</th><th>الوقت</th><th>المستخدم</th><th>الإجراء</th><th>التفاصيل</th></tr>{% for r in rows %}<tr><td>{{ r.id }}</td><td dir="ltr">{{ r.ts }}</td><td>{{ r.user }}</td><td>{{ r.action }}</td><td>{{ r.detail }}</td></tr>{% endfor %}</table></div>{% endblock %}"""

T["security.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('lock') }} مركز الحماية</h1></div><div class="row3">
{% for ok,title,desc in checks %}<div class="card"><h2><span class="{{ 'ok' if ok else 'bad' }}">{{ ic('check' if ok else 'alert') }}</span> {{ title }}</h2><p class="mut">{{ desc }}</p></div>{% endfor %}</div><br>
<div class="card"><h2>{{ ic('key') }} بيانات هذا الجهاز</h2><dl class="kv"><dt>رقم الجهاز</dt><dd dir="ltr"><b>{{ mid }}</b></dd><dt>الترخيص</dt><dd>{{ lic[1] if not lic[0] else 'مفعّل' }} · الانتهاء: {{ lic[2] or 'بلا انتهاء' }}</dd></dl>
{% if remembered %}<form method="post" action="/security/forget" data-confirm="سيُطلب كود قاعدة البيانات في كل تشغيل. متابعة؟">{{ csrf() }}<button class="g">{{ ic('lock') }} نسيان الكود المحفوظ على هذا الجهاز</button></form>{% endif %}</div>{% endblock %}"""

T["settings.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('sliders') }} الإعدادات</h1></div><form method="post" class="card">{{ csrf() }}
<h2>{{ ic('building') }} عام</h2><div class="form"><label>اسم الشركة<input name="company" value="{{ s.company }}"></label><label>رمز العملة<input name="currency" value="{{ s.currency }}"></label>
<label>إغلاق الجلسة عند الخمول (دقيقة)<input type="number" name="idle_minutes" min="5" value="{{ s.idle_minutes }}"></label></div>
<h2>{{ ic('clock') }} الدوام والبصمة</h2><div class="form"><label>جمع تلقائي كل (دقيقة، 5 فأكثر)<input type="number" name="auto_sync_min" min="5" value="{{ s.auto_sync_min }}"></label>
<label>أقل فرق بين أول وآخر بصمة لاعتبار اليوم حضوراً (دقيقة)<input type="number" name="min_gap_min" min="1" value="{{ s.min_gap_min }}"></label><label>أقل مدة تُحتسب إضافي (دقيقة)<input type="number" name="ot_min_minutes" min="0" value="{{ s.ot_min_minutes }}"></label>
<label class="chk"><input type="checkbox" name="strict_methods" {{ 'checked' if s.strict_methods=='1' }}> استبعاد البصمات غير المصرّحة من الحساب</label></div>
<h2 id="pay">{{ ic('dollar') }} قواعد الرواتب</h2><div class="form"><label>أيام الشهر لحساب اليومية (للراتب الثابت)<input type="number" name="month_days" min="20" max="31" value="{{ s.month_days }}"></label>
<label>نسبة تأمين الموظف %<input type="number" step="0.01" min="0" max="50" name="insurance_pct" value="{{ s.insurance_pct }}"></label><label>نسبة الضريبة %<input type="number" step="0.01" min="0" max="60" name="tax_pct" value="{{ s.tax_pct }}"></label>
<label class="chk"><input type="checkbox" name="late_deduct" {{ 'checked' if s.late_deduct=='1' }}> خصم دقائق التأخير من الراتب الثابت</label></div><button>{{ ic('check') }} حفظ</button></form>
<br><form method="post" action="/password" class="card">{{ csrf() }}<h2>{{ ic('key') }} تغيير كلمة سري</h2><div class="form"><label>الحالية<input type="password" name="old" required></label><label>الجديدة<input type="password" name="new" required></label></div><button>تغيير</button></form>
{% if can('settings') %}<br><form method="post" action="/shutdown" class="card" data-confirm="إيقاف البرنامج؟ لن تُلتقط البصمات المباشرة حتى تشغّله مجدداً (ما يُخزَّن على الجهاز يُجمع لاحقاً).">{{ csrf() }}<h2>{{ ic('power') }} إيقاف البرنامج</h2><button class="r">{{ ic('power') }} إيقاف</button></form>{% endif %}{% endblock %}"""

T["request.html"] = r"""{% extends 'base.html' %}{% block body %}<style>.reqf label{display:block;margin:10px 0 4px;text-align:right}.reqf input{width:100%;box-sizing:border-box}#reqbody{font-size:12px;line-height:1.6;word-break:break-all}</style><div class="card glass center reqf"><div class="brandplate"><img src="/static/logo.jpg" alt="Osama Zidan"></div><h1>طلب التفعيل</h1>
{% if tg %}<a class="btn" href="{{ tg }}" target="_blank" rel="noopener">✈ طلب الأكواد عبر تيليجرام (رد تلقائي)</a><p class="mut">يفتح تيليجرام ويُرسل رقم جهازك؛ اكتب اسم منشأتك وستصلك الأكواد في المحادثة. ثم انسخها والصقها في صفحة التفعيل.</p><hr>{% endif %}
<p class="mut">أو بالبريد: اكتب بياناتك ثم أرسل الطلب إلى المالك. سيصلك الرد بالأكواد على بريدك.</p>
<form method="get" action="/request"><label>اسم الشركة / الاسم</label><input name="name" value="{{ name }}" required maxlength="60"><label>الهاتف</label><input name="phone" value="{{ phone }}" maxlength="30">
<label>بريدك الإلكتروني (لاستلام الأكواد)</label><input name="email" type="email" value="{{ email }}" maxlength="80" required><br><br><button>{{ ic('check') }} تجهيز رسالة الطلب</button></form>
{% if body %}<h3>رسالة الطلب</h3><pre class="mid" id="reqbody" style="white-space:pre-wrap;direction:ltr;text-align:left">{{ body }}</pre>
{% if link %}<a class="btn" href="{{ link }}">فتح البريد وإرسال الطلب إلى {{ to }}</a>{% else %}<p class="bad">لم يُضبط بريد المالك في هذه النسخة. انسخ الرسالة وأرسلها له بأي وسيلة.</p>{% endif %}
<button type="button" class="g" data-copy="{{ body }}">نسخ الرسالة</button>{% endif %}
<p class="mut" style="margin-top:12px">رقم هذا الجهاز: <b dir="ltr">{{ mid }}</b></p></div>{% endblock %}"""

T["license.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="ph"><h1>{{ ic('key') }} الترخيص</h1></div>
<div class="card"><p>الحالة: <b class="{{ 'ok' if st[0] else 'bad' }}">{{ 'مفعّل' if st[0] else st[1] }}</b></p>
<p>رقم هذا الجهاز: <b dir="ltr">{{ mid }}</b></p>
{% if li %}<p>المرخّص له: <b>{{ li.customer or '—' }}</b></p><p>الانتهاء: {{ li.exp or 'بلا انتهاء' }}</p>
<p>حد الموظفين: <b>{{ li.max_emp or 'غير محدود' }}</b> (الحالي: {{ n_emp }}) &nbsp;|&nbsp; حد الأجهزة: <b>{{ li.max_dev or 'غير محدود' }}</b> (الحالي: {{ n_dev }})</p>
<h3>الميزات المشمولة</h3><div class="chips">{% for k, nm in feats %}<span class="chip {{ 'ok' if k in li.features else 'off' }}">{{ ic('check') if k in li.features else ic('lock') }} {{ nm }}</span> {% endfor %}</div>
{% endif %}</div><br>
<form method="post" class="card">{{ csrf() }}<h2>تجديد / ترقية / استبدال الكود</h2><textarea name="key" rows="3" style="width:100%;direction:ltr" required></textarea><br><br><button>{{ ic('check') }} حفظ الكود</button></form>{% endblock %}"""

T["error.html"] = r"""{% extends 'base.html' %}{% block body %}<div class="card glass center"><div class="logo">{{ ic('alert') }}</div><h1>{{ code }}</h1><p>{{ msg }}</p><a class="btn" href="/">{{ ic('home') }} الرئيسية</a></div>{% endblock %}"""
