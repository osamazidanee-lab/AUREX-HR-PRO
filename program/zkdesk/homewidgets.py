"""100.41.0 — «معرض الأدوات» للشاشة الرئيسية واللوحات (بلا واجهة: يُختبر وحده).

كل أداة: مفتاح، عنوان، وصف، تصنيف، أيقونة خطية، طريقة عرض، والقسم الذي تحتاج صلاحيته (أدوات الرواتب لا تظهر لمن لا
يملك صلاحية الرواتب). أدوات «الدوام» تُحسب من تغذية الرئيسية التي تُجلب أصلاً (بلا أي استعلام إضافي)؛ الباقي له دالة
تحميل خفيفة تُنادى من خيط خلفي فقط، وأي خطأ فيها يعرض «تعذّر التحميل» بدل أن يكسر الشاشة."""
import time
from datetime import date, datetime, timedelta

from . import homecustom

CATS = (("", "الكل"), ("att", "الدوام"), ("fin", "المالية"), ("emp", "الموظفين"), ("dev", "الأجهزة"),
        ("appr", "الاعتمادات"), ("rep", "التقارير"), ("gen", "عام"))
CAT_NAME = dict(CATS)

# (المفتاح، العنوان، الوصف، التصنيف، الأيقونة، العرض، القسم المطلوب، العرض×الارتفاع على اللوحة الحرّة)
# العرض: num رقم كبير · list قائمة · bars أشرطة · approve قائمة باعتماد سريع · clock ساعة · notes ملاحظات · shortcuts أيقونات · lib بطاقة دوام
WIDGETS = [
    ("payroll_cost", "تكلفة رواتب الشهر", "رقم + مقارنة بالشهر الماضي", "fin", "money", "num", "payroll", (3, 2)),
    ("payroll_by_dept", "تكلفة الرواتب حسب القسم", "أشرطة لكل قسم (الشهر الماضي)", "fin", "chart", "bars", "payroll", (6, 4)),
    ("open_loans", "السلف المفتوحة", "المجموع والمتبقي وقسط الشهر", "fin", "bank", "num", "loans", (3, 2)),
    ("loan_requests", "طلبات السلف", "من تطبيق الجوال بانتظار الرد", "fin", "wallet", "list", "loans", (4, 3)),
    ("payday", "موعد صرف الرواتب", "كم يوم باقي على الرواتب", "fin", "cal", "num", "payroll", (3, 2)),
    ("payroll_state", "حالة إقفال الشهر", "مراجعة ← اعتماد ← دفع ← إقفال", "fin", "lock", "num", "payclose", (3, 2)),
    ("ot_pending", "إضافي بانتظار الاعتماد", "مع زر اعتماد سريع", "appr", "timer", "approve", "overtime", (4, 3)),
    ("leaves_pending", "إجازات بانتظار الموافقة", "آخر الطلبات المعلّقة", "appr", "leave", "list", "leaves", (4, 3)),
    ("esign_pending", "مستندات للتوقيع", "عقود وتعهدات بانتظار الموظف", "appr", "scroll", "num", "esign", (3, 2)),
    ("headcount", "عدد الموظفين", "الفعّالون الآن", "emp", "users", "num", "employees", (3, 2)),
    ("by_dept", "الموظفون حسب القسم", "أشرطة لكل قسم", "emp", "building", "bars", "employees", (5, 3)),
    ("new_hires", "تعيينات هذا الشهر", "موظفون جدد", "emp", "useradd", "list", "employees", (3, 2)),
    ("birthdays", "أعياد ميلاد هذا الشهر", "أعياد الميلاد هذا الشهر", "emp", "cake", "list", "employees", (4, 3)),
    ("contracts_ending", "عقود تنتهي هذا الشهر", "تنبيه قبل انتهاء العقد", "emp", "scroll", "list", "contracts", (4, 3)),
    ("docs_ending", "وثائق تنتهي قريباً", "هويات وجوازات وتصاريح خلال 30 يوم", "emp", "report", "list", "followup", (4, 3)),
    ("devices", "حالة أجهزة البصمة", "متصل / غير متصل وبصمات اليوم", "dev", "finger", "list", "devices", (4, 3)),
    ("devices_off", "أجهزة لم تُسحب", "أكثر من ساعتين بلا سحب", "dev", "alert", "num", "devices", (3, 2)),
    ("punches_today", "بصمات اليوم", "عدد البصمات المسحوبة اليوم", "dev", "clockin", "num", "devices", (3, 2)),
    ("recent_changes", "آخر التعديلات", "من عدّل ماذا ومتى", "rep", "scroll", "list", "audit", (5, 3)),
    ("audit_today", "عمليات اليوم", "عدد العمليات بسجل التدقيق اليوم", "rep", "shield", "num", "audit", (3, 2)),
    ("holidays", "العطل القادمة", "أقرب العطل الرسمية", "gen", "cal", "list", "", (4, 3)),
    ("clock", "ساعة وتاريخ", "الوقت الآن والتاريخ", "gen", "clockin", "clock", "", (3, 2)),
    ("notes", "ملاحظات", "نص حر لمكتبك", "gen", "note", "notes", "", (4, 3)),
    ("shortcuts", "أيقونات اختصار", "صمّم أيقوناتك بنفسك", "gen", "star", "shortcuts", "", (12, 2)),
]
# بطاقات الدوام الجاهزة (نفس «المكتبة» القديمة) تظهر بالمعرض تحت «الدوام»
for _i, _s in enumerate(homecustom.LIBRARY):
    WIDGETS.append(("lib:%d" % _i, _s["title"], dict(homecustom.VIZ)[_s["viz"]], "att", homecustom.icon(_s["source"]), "lib", "reports", (4, 3)))
WIDGETS = tuple(WIDGETS)
BY_KEY = {w[0]: w for w in WIDGETS}


def meta(key):
    w = BY_KEY.get(key)
    if w is None:
        return None
    return {"key": w[0], "title": w[1], "desc": w[2], "cat": w[3], "icon": w[4], "kind": w[5], "perm": w[6], "size": w[7]}


def lib_spec(key):
    """مواصفات بطاقة الدوام لمفتاح «lib:N»."""
    try:
        return dict(homecustom.LIBRARY[int(str(key).split(":")[1])])
    except (IndexError, ValueError):
        return None


def permitted(key, can_sec):
    """مراجعة أمنية 100.41.0: هل المستخدم بيقدر يشوف هالأداة؟ (لوحة دور جهّزها المدير أو إعداد محفوظ ممكن يحمل أداة
    من قسم ما إله صلاحيته — ما بتنحمّل بياناتها أبداً.) مفتاح مش معروف = لا."""
    w = BY_KEY.get(key)
    if w is None:
        return False
    if not w[6]:
        return True
    try:
        return bool(can_sec(w[6]))
    except Exception:
        return False


# 100.41.0: أدوات المال وحقلها الحسّاس (fieldperms) — المخفي ما بيطلع بالمعرض ولا بيتحمّل، والمقنّع أرقامه ••••
FIELD = {"payroll_cost": "net_pay", "payroll_by_dept": "net_pay", "open_loans": "loans", "loan_requests": "loans", "birthdays": "birth_date"}


def allowed(key, can_sec, lv=None):
    """هل يقدر هالمستخدم يشوف الأداة: صلاحية قسمها، وحقلها المالي مش «مخفي» عنه."""
    from . import fieldperms as FP
    w = BY_KEY.get(key)
    if w is None:
        return False
    if w[6] and not can_sec(w[6]):
        return False
    f = FIELD.get(key)
    return not (f and lv is not None and not FP.visible(lv, f))


def available(can_sec, lv=None):
    """الأدوات المسموحة لهذا المستخدم (can_sec(قسم) → صح/خطأ؛ lv = درجات الحقول)."""
    return [meta(w[0]) for w in WIDGETS if allowed(w[0], can_sec, lv)]


def scrub(key, data, lv=None):
    """أرقام أداة مالية حسب درجة حقلها: مخفي = لا شي، مقنّع = ••••، عرض = كما هي."""
    from . import fieldperms as FP
    f = FIELD.get(key)
    if not f or lv is None or not isinstance(data, dict) or FP.can_view(lv, f):
        return data
    if not FP.visible(lv, f):
        return {"hidden": True}
    d = dict(data)
    if key == "payroll_cost":
        d.update(value=FP.MASKED, delta=None)
    elif key == "payroll_by_dept":
        d["bars"] = [(n, 1) for n, _v in d.get("bars") or []]; d["masked"] = True       # الأسماء بس، بلا مبالغ
    elif key == "open_loans":
        d.update(value=FP.MASKED, sub="")
    elif key == "birthdays":
        d["rows"] = [(a, FP.MASKED, "") for a, _b, _c in d.get("rows") or []]
    elif key == "loan_requests":
        d["rows"] = [(str(t).rsplit(" · ", 1)[0] + " · " + FP.MASKED, r, c) for t, r, c in d.get("rows") or []]
    return d

MONEY_FIELD = FIELD                                           # اسم قديم


def search(items, q="", cat=""):
    q = str(q or "").strip().lower()
    out = []
    for m in items:
        if cat and m["cat"] != cat:
            continue
        if q and q not in (m["title"] + " " + m["desc"] + " " + CAT_NAME.get(m["cat"], "")).lower():
            continue
        out.append(m)
    return out


def ttl(key):
    """كل كم ثانية تُحدَّث الأداة (الرواتب ثقيلة: كل 10 دقائق)."""
    return 600 if key in ("payroll_cost", "payroll_by_dept") else (30 if key in ("ot_pending", "leaves_pending", "loan_requests") else 90)


# ---------------------------------------------------------------- التحميل (خيط خلفي فقط)
_CACHE = {}


def _cached(key, secs, fn):
    hit = _CACHE.get(key)
    if hit and time.monotonic() - hit[0] < secs:
        return hit[1]
    v = fn(); _CACHE[key] = (time.monotonic(), v)
    return v


def _prev_month(m):
    y, mo = int(m[:4]), int(m[5:7])
    return "%04d-%02d" % ((y - 1, 12) if mo == 1 else (y, mo - 1))


def _pay_months(repo, today):
    """صافي الرواتب لهذا الشهر وللشهر الماضي وتوزيع الماضي على الأقسام — محفوظ 10 دقائق (الحساب ثقيل)."""
    from . import attendance as A
    cur = today.strftime("%Y-%m"); prev = _prev_month(cur)

    def work():
        ctx, out = {}, {}
        for m in (prev, cur):
            res = A.month_all(repo, m, ctx=ctx)
            deps = {}
            for x in res:
                deps[x["emp"].get("dept_id")] = deps.get(x["emp"].get("dept_id"), 0) + float(x["pay"]["net"])
            out[m] = (sum(float(x["pay"]["net"]) for x in res), deps, len(res))
        return out
    return cur, prev, _cached(("pay", id(repo), cur), 600, work)


def _n(v):
    return "{:,.0f}".format(float(v or 0))


def load(repo, key, today=None, lv=None):
    """بيانات أداة: {"value", "unit", "sub", "delta", "rows": [(نص، يمين، لون)], "bars": [(اسم، رقم)], "items": [...]}.
    lv = درجات حقول المستخدم (fieldperms)؛ None = من الجلسة (repo.fields)."""
    from . import fieldperms as FP
    lv = lv if lv is not None else FP.of(repo)
    if FIELD.get(key) and lv is not None and not FP.visible(lv, FIELD[key]):
        return {"hidden": True}                              # ولا حتى بنحسب الرواتب
    return scrub(key, _load(repo, key, today), lv)


def _load(repo, key, today=None):
    today = today or date.today(); t = today.isoformat()
    if key == "payroll_cost":
        cur, prev, d = _pay_months(repo, today)
        a, b = d[cur][0], d[prev][0]
        delta = ((a - b) * 100.0 / b) if b else None
        return {"value": _n(a), "unit": "صافي", "sub": "%s · %d موظف" % (cur, d[cur][2]), "delta": delta, "delta_note": "عن الشهر الماضي"}
    if key == "payroll_by_dept":
        _cur, prev, d = _pay_months(repo, today)
        names = {x["id"]: x["name_ar"] for x in repo.departments()}
        bars = sorted(((names.get(k, "بدون قسم"), round(v)) for k, v in d[prev][1].items()), key=lambda r: -r[1])
        return {"bars": bars, "sub": prev}
    if key == "open_loans":
        # 100.51.1: بحدود أقسام المستخدم (كان يجمع سلف كل الشركة)
        ok_ = repo.employee_names() if repo.scope else None
        m = today.strftime("%Y-%m"); loans = [x for x in repo.loans() if not x.get("stopped") and (ok_ is None or x["emp_id"] in ok_)]
        left = inst = 0.0; n = 0
        for ln in loans:
            rem = max(0.0, float(ln["amount"]) - repo.loan_paid(ln, m, inclusive=False))
            if rem > 0.005:
                n += 1; left += rem; inst += min(rem, float(ln.get("installment") or 0))
        return {"value": _n(left), "unit": "متبقٍّ", "sub": "%d سلفة · قسط الشهر %s" % (n, _n(inst))}
    if key == "loan_requests":
        from . import hrx
        names = repo.employee_names()
        rows = [("%s · %s" % (names.get(r["emp_id"], "#%s" % r["emp_id"]), _n(r["amount"])), "%d شهر" % int(r.get("months") or 0), "#3B82F6")
                for r in hrx.loan_requests(repo) if r["emp_id"] in names]           # 100.51.1: بحدود الأقسام
        return {"rows": rows, "value": len(rows)}
    if key == "payday":
        from . import homefeed
        d, left = homefeed.payday(repo, today)
        return {"value": str(left), "unit": "يوم", "sub": "موعد الصرف %s" % d.isoformat()}
    if key == "payroll_state":
        m = today.strftime("%Y-%m"); st = repo.payroll_state(m) or {}
        names = {"open": "مفتوح", "review": "قيد المراجعة", "approved": "معتمد", "paid": "مدفوع", "closed": "مقفل"}
        return {"value": names.get(st.get("status") or "open", st.get("status") or "مفتوح"), "sub": m, "text": True}
    if key == "ot_pending":
        from . import otreq
        names = repo.employee_names()
        items = [{"id": r["id"], "text": "%s · %s" % (names.get(r["emp_id"], "#%s" % r["emp_id"]), r["day"][5:]), "right": "%s س" % r["hours"]}
                 for r in otreq.requests(repo, status="pending") if r["emp_id"] in names][:20]   # 100.51.1: بحدود الأقسام
        return {"items": items, "value": len(items), "off": not otreq.enabled(repo)}
    if key == "leaves_pending":
        names = repo.employee_names()
        rows = [("%s · %s" % (names.get(r["emp_id"], "#%s" % r["emp_id"]), str(r.get("start_d") or "")[5:]), str(r.get("kind") or ""), "#10B981")
                for r in repo.db.q("SELECT emp_id, start_d, kind FROM leaves WHERE status=? ORDER BY id DESC", ("pending",))[:20]
                if r["emp_id"] in names]
        return {"rows": rows, "value": len(rows)}
    if key == "esign_pending":
        from . import esign
        names = repo.employee_names()
        n = sum(1 for x in esign._all(repo) if x.get("status") == "pending" and (not repo.scope or x.get("emp_id") in names))
        return {"value": str(n), "sub": "بانتظار توقيع الموظف"}
    if key in ("headcount", "by_dept", "new_hires", "birthdays"):
        emps = repo.emp_brief()
        if key == "headcount":
            return {"value": str(len(emps)), "unit": "موظف", "sub": "الفعّالون"}
        if key == "by_dept":
            names = {x["id"]: x["name_ar"] for x in repo.departments()}; c = {}
            for e in emps:
                k = names.get(e.get("dept_id"), "بدون قسم"); c[k] = c.get(k, 0) + 1
            return {"bars": sorted(c.items(), key=lambda r: -r[1])}
        ids = {e["id"] for e in emps}; mm = today.strftime("-%m-")
        col = "hire_date" if key == "new_hires" else "birth_date"
        rows = []
        for r in repo.db.q("SELECT id, name_ar, %s AS d FROM employees WHERE active=1" % col):
            v = str(r.get("d") or "")
            if r["id"] not in ids or len(v) != 10:
                continue
            if (key == "new_hires" and v[:7] == today.strftime("%Y-%m")) or (key == "birthdays" and v[4:8] == mm):
                rows.append((r.get("name_ar") or "", v[5:], "#C99A2E" if v[8:] == t[8:] else ""))
        rows.sort(key=lambda r: r[1])
        return {"rows": rows, "value": len(rows)}
    if key == "contracts_ending":
        lim = (today.replace(day=28) + timedelta(days=4)).replace(day=1).isoformat()
        rows = [(c.get("name") or "", str(c.get("end_d") or "")[:10], "#E5484D" if str(c.get("end_d") or "") < t else "#F59E0B")
                for c in repo.contracts() if (c.get("status") or "active") == "active" and str(c.get("end_d") or "")[:10] and str(c.get("end_d"))[:10] < lim]
        rows.sort(key=lambda r: r[1])
        return {"rows": rows, "value": len(rows)}
    if key == "docs_ending":
        from . import homefeed
        rows = [("%s · %s" % (d["kind"], d["name"]), "%d يوم" % d["days"], "#E5484D" if d["days"] <= 7 else "#F59E0B") for d in homefeed.docs_panel(repo, today)]
        return {"rows": rows, "value": len(rows)}
    if key in ("devices", "devices_off"):
        from . import homefeed
        dv = homefeed.devices_panel(repo)["devices"]
        if key == "devices_off":
            off = [d for d in dv if not d["online"]]
            return {"value": str(len(off)), "sub": "من %d جهاز" % len(dv), "alert": bool(off)}
        return {"rows": [(d["name"] or d["ip"], "متصل" if d["online"] else "غير متصل", "#16A34A" if d["online"] else "#E5484D") for d in dv], "value": len(dv)}
    if key == "punches_today":
        nxt = (today + timedelta(days=1)).isoformat()
        r = repo.db.one("SELECT COUNT(*) AS n FROM punches WHERE ts>=? AND ts<?", (t, nxt)) or {}
        return {"value": _n(r.get("n") or 0), "unit": "بصمة", "sub": t}
    if key == "recent_changes":
        fn = getattr(repo, "recent_changes", None)
        rows = []
        for c in (fn(8) if fn else []):
            ts = str(c.get("ts") or ""); when = ts[11:16] if ts[:10] == t else ts[5:10]
            what = "%s %s" % (c.get("field") or c.get("entity") or "", ("· " + c["emp_name"]) if c.get("emp_name") else "")
            rows.append(("%s · %s" % (c.get("usr") or "", what.strip()), when, ""))
        return {"rows": rows, "value": len(rows)}
    if key == "audit_today":
        try:
            r = repo.db.one("SELECT COUNT(*) AS n FROM audit WHERE ts>=?", (t,)) or {}
            n = int(r.get("n") or 0)
        except Exception:
            n = 0
        return {"value": str(n), "unit": "عملية", "sub": t}
    if key == "holidays":
        rows = [(h.get("name") or "", str(h.get("day") or "")[:10], "") for h in repo.holidays() if str(h.get("day") or "") >= t][:6]
        return {"rows": rows, "value": len(rows)}
    return {}


def approve_ot(repo, rid, by):
    """زر «اعتماد» السريع على أداة الإضافي (الصلاحية تُفحص بالواجهة قبل الاستدعاء)."""
    from . import otreq
    r = next((x for x in otreq.requests(repo) if int(x["id"]) == int(rid)), None)
    if r is None or r["emp_id"] not in repo.employee_names():      # 100.51.1: طلب موظف برّا أقسام المستخدم
        raise ValueError("هذا الطلب خارج أقسامك")
    return otreq.decide(repo, int(rid), True, by=by)


def stamp():
    return datetime.now().strftime("%H:%M")
