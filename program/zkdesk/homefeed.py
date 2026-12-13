"""100.28.0 — بيانات بطاقات الشاشة الرئيسية الجديدة (التصميم المعتمد رقم 1 / شكل D):
تنبيهات ذكية، توقّع غياب الغد، مناسبات اليوم، مباشر من البوابات، مهامي اليوم.
كل الدوال قراءة فقط وخفيفة، وتُستدعى من خيط خلفي؛ أي خطأ في مصدر واحد لا يُسقط البقية."""
from datetime import date, datetime, timedelta

WEEKS_BACK = 8          # توقّع الغد: متوسط آخر 8 أسابيع لنفس اليوم من الأسبوع
WORKDAY_MIN = 0.2       # يوم «دوام» تاريخياً إذا بصم فيه 20% من الموظفين على الأقل (وإلا يُعتبر عطلة)


def _safe(fn, default):
    try:
        return fn()
    except Exception:
        return default


def _codes_by_day(repo, start, end_excl):
    """{YYYY-MM-DD: {أكواد من بصموا}} لمدى زمني."""
    out = {}
    for r in repo.punches(start.isoformat(), end_excl.isoformat()):
        out.setdefault(str(r["ts"])[:10], set()).add(str(r["code"]))
    return out


def _approved_leave_ids(repo, day):
    d = day.isoformat()
    return {r["emp_id"] for r in repo.leaves() if r.get("status") == "approved" and str(r.get("start_d") or "") <= d <= str(r.get("end_d") or r.get("start_d") or "")}


def forecast_tomorrow(repo, today=None):
    """توقّع غياب الغد من سجل البصمة نفسه: لكل يوم مماثل (نفس اليوم من الأسبوع) خلال آخر 8 أسابيع نحسب من لم
    يبصم من الموظفين الحاليين، ونأخذ المتوسط لكل قسم. الإجازات المعتمدة للغد تُعرض منفصلة لأنها معروفة مسبقاً.
    يرجع dict: day, workday, expected, by_dept[(القسم، العدد)], leaves, samples."""
    today = today or date.today()
    tomorrow = today + timedelta(days=1)
    emps = [e for e in repo.employees() if e.get("code")]
    depts = {d["id"]: d.get("name_ar") or d.get("name") or "" for d in _safe(repo.departments, [])}
    leaves = _safe(lambda: _approved_leave_ids(repo, tomorrow), set())
    res = {"day": tomorrow.isoformat(), "workday": True, "expected": 0, "by_dept": [], "leaves": len(leaves), "samples": 0}
    if not emps:
        return res
    same = [tomorrow - timedelta(days=7 * k) for k in range(1, WEEKS_BACK + 1)]
    seen = _codes_by_day(repo, same[-1], same[0] + timedelta(days=1))
    worked = [d for d in same if len(seen.get(d.isoformat(), ())) >= max(1, WORKDAY_MIN * len(emps))]
    res["samples"] = len(worked)
    if not worked:                                   # لا دوام بهذا اليوم تاريخياً (عطلة أسبوعية) أو لا سجل كافٍ
        res["workday"] = not seen          # بصمات قليلة بهذا اليوم = عطلة أسبوعية؛ لا بصمات إطلاقاً = سجل غير كافٍ
        return res
    miss = {}
    for e in emps:
        if e["id"] in leaves:
            continue
        hire = str(e.get("hire_date") or "")
        days = [d for d in worked if not hire or hire <= d.isoformat()]
        if not days:
            continue
        rate = sum(1 for d in days if str(e["code"]) not in seen.get(d.isoformat(), ())) / len(days)
        k = depts.get(e.get("dept_id"), "") or "بدون قسم"
        miss[k] = miss.get(k, 0.0) + rate
    res["by_dept"] = sorted(((k, int(round(v))) for k, v in miss.items() if round(v) > 0), key=lambda x: -x[1])[:4]
    res["expected"] = int(round(sum(miss.values())))
    return res


def occasions_soon(repo, days=7, today=None):
    """مناسبات اليوم والأسبوع: [(بعد كم يوم، الاسم، الوصف)] — عيد ميلاد، ذكرى تعيين، أول يوم عمل."""
    from . import hrx
    today = today or date.today()
    out = [(n, name, what) for n, _day, name, what in _safe(lambda: hrx.occasions(repo, days, today), [])]
    t = today.isoformat()
    for e in _safe(repo.employees, []):
        if str(e.get("hire_date") or "") == t:
            out.append((0, e.get("name") or e.get("name_ar") or "", "أول يوم عمل"))
    return sorted(out)[:5]


def live_feed(repo, n=5, today=None):
    """آخر حركات البوابات اليوم (أحدث أولاً) مع نوع الحركة واسم الجهاز."""
    from . import punchkinds as PK
    today = today or date.today()
    rows = _safe(lambda: repo.punch_log(today.isoformat(), (today + timedelta(days=1)).isoformat(), limit=n), [])
    return [{"time": str(r["ts"])[11:16], "name": r["name"], "device": r.get("device") or "", "kind": r["kind"],
             "label": PK.KIND_AR.get(r["kind"], r["kind"]), "color": PK.KIND_COL.get(r["kind"], "#64748B")} for r in rows]


def offline_devices(repo, hours=2, now=None):
    """أجهزة بصمة فعّالة لم تُسحب منذ أكثر من ساعتين (أو لم تُسحب أبداً)."""
    now = now or datetime.now()
    out = []
    for d in _safe(repo.devices, []):
        if not int(d.get("active", 1) or 0):
            continue
        ls = str(d.get("last_sync") or "")
        try:
            stale = (now - datetime.strptime(ls[:16], "%Y-%m-%d %H:%M")) > timedelta(hours=hours)
        except ValueError:
            stale = True
        if stale:
            out.append(d.get("name") or d.get("ip") or "")
    return out


def smart_alerts(repo, today=None):
    """تنبيهات تحتاج قراراً قبل أن تصير مشكلة: [(level, text_ar, fmt_arg, target_key)] — level: red/amber/violet."""
    from . import hrx
    today = today or date.today()
    out = []
    gone, soon, _pending = _safe(lambda: hrx.alerts(repo, today), (0, 0, 0))
    if gone:
        out.append(("red", "وثائق منتهية: %d", gone, "followup"))
    offline = offline_devices(repo)
    if offline:
        out.append(("amber", "أجهزة بصمة لم تُسحب منذ ساعتين: %d", len(offline), "devices"))
    if soon:
        out.append(("violet", "وثائق تنتهي خلال 60 يوماً: %d", soon, "followup"))
    try:
        lim = (today + timedelta(days=30)).isoformat(); t = today.isoformat()
        n = sum(1 for c in repo.contracts() if (c.get("status") or "active") == "active" and t <= str(c.get("end_d") or "")[:10] <= lim)
        if n:
            out.append(("violet", "عقود عمل تنتهي خلال 30 يوماً: %d", n, "contracts"))
    except Exception:
        pass
    return out


def my_tasks(repo, today=None):
    """مهامي اليوم من الطلبات والمستندات المعلّقة: [(text_ar, count, target_key, urgency)] — urgency: urgent/today/week."""
    from . import esign, hrx
    out = []
    _g, _s, pending = _safe(lambda: hrx.alerts(repo, today), (0, 0, 0))
    if pending:
        out.append(("الموافقة على طلبات الإجازة", pending, "leaves", "urgent"))
    loans = len(_safe(lambda: hrx.loan_requests(repo), []))
    if loans:
        out.append(("طلبات سلف من الجوال", loans, "loans", "today"))
    docs = len(_safe(lambda: esign.listing(repo, "pending"), []))
    if docs:
        out.append(("مستندات بانتظار توقيع الموظفين", docs, "esign", "today"))
    off = len(offline_devices(repo))
    if off:
        out.append(("فحص أجهزة البصمة غير المتصلة", off, "devices", "week"))
    return out


def week_attendance(repo, today=None):
    """حضور آخر 7 أيام: [(YYYY-MM-DD، عدد الموظفين الذين بصموا)] من الأقدم للأحدث."""
    today = today or date.today(); start = today - timedelta(days=6)
    seen = _codes_by_day(repo, start, today + timedelta(days=1))
    return [((start + timedelta(days=k)).isoformat(), len(seen.get((start + timedelta(days=k)).isoformat(), ()))) for k in range(7)]


def today_ratio(repo, today=None):
    """(بصموا اليوم، إجمالي الموظفين النشطين)."""
    today = today or date.today()
    seen = _codes_by_day(repo, today, today + timedelta(days=1)).get(today.isoformat(), set())
    codes = {str(e["code"]) for e in repo.employees() if e.get("code")}
    return len(seen & codes), len(codes)


def collect(repo, today=None):
    """كل بيانات البطاقات دفعة وحدة (لخيط خلفي واحد)."""
    return {"alerts": _safe(lambda: smart_alerts(repo, today), []), "forecast": _safe(lambda: forecast_tomorrow(repo, today), None),
            "occasions": _safe(lambda: occasions_soon(repo, today=today), []), "live": _safe(lambda: live_feed(repo, today=today), []),
            "tasks": _safe(lambda: my_tasks(repo, today), []), "week": _safe(lambda: week_attendance(repo, today), []),
            "ratio": _safe(lambda: today_ratio(repo, today), (0, 0))}
