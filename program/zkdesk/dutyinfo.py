"""100.41.0 — بيانات «بطاقة الموظف» اللي بتنفتح بكبسة على أي اسم بلوحة «المداومون الآن» (بلا واجهة: تُختبر وحدها).

تُقرأ بخيط خلفي (الواجهة لا تتجمّد): الاسم الرباعي، الرقم، القسم، الوظيفة، الوردية، أول/آخر بصمة مع اسم الجهاز وكل بصمات
اليوم، الساعات لحد هلق والتأخير، الشهر الحالي (أيام الحضور، مرات التأخير، الإضافي المعتمد)، رصيد الإجازة، الطلبات المعلّقة،
السلفة المفتوحة، الجوال مخفي الوسط، تاريخ التعيين، المدير، وطرق البصمة المسجّلة.
كل جزء حسّاس محكوم بصلاحية المستخدم (perms): ما بيُقرأ أصلاً إذا ما إله صلاحية، وبيرجع None."""
from datetime import datetime, timedelta

from . import liveboard as L

METHODS = (("finger", "بصمة إصبع"), ("palm", "بصمة كف"), ("password", "كلمة مرور"), ("card", "بطاقة"), ("face", "وجه"))
LEAVE_AR = {"annual": "سنوية", "sick": "مرضية", "unpaid": "بلا راتب", "emergency": "طارئة", "errand": "مهمة"}


def mask_phone(v):
    """«079 ••• 4521»: أول 3 وآخر 4 أرقام بس."""
    s = "".join(ch for ch in str(v or "") if ch.isdigit() or ch == "+")
    if len(s) < 6:
        return "•" * len(s)
    return "%s ••• %s" % (s[:3], s[-4:])


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def employee_info(repo, emp_id, item=None, can=lambda k: True, now=None):
    """dict بكل بيانات البطاقة. item = عنصر liveboard الجاهز من اللوحة (إن وُجد) حتى ما نعيد حساب اليوم."""
    from . import attendance as A
    now = now or datetime.now(); today = now.date(); month = today.strftime("%Y-%m")
    e = repo.employee(emp_id)
    if e is None:
        return None
    if item is None:
        item = next(iter(_safe(lambda: L.snapshot(repo, now=now, emp_id=emp_id), []) or []), None) or {}
    depts = {d["id"]: d for d in _safe(repo.departments, [])}
    dep = depts.get(e.get("dept_id")) or {}
    out = {"id": e["id"], "code": e.get("code") or "", "name": e.get("name") or "", "dept": dep.get("name_ar") or item.get("dept") or "",
           "job": e.get("job_title") or "", "state": item.get("state") or "none", "item": item}
    # ---- الوردية اليوم
    def shift():
        shifts = {x["id"]: x for x in repo.shifts()}; dflt = next((x for x in shifts.values() if x["active"]), None)
        sh = A.resolver(e, shifts, {x["id"]: x for x in repo.patterns()}, dflt)(today)
        if sh is None:
            return "راحة اليوم"
        shd = {**A.DEFAULT_SHIFT, **{k: v for k, v in sh.items() if v is not None}}
        nm = str(sh.get("name") or "").strip()
        return ("%s  %s – %s" % (nm, shd["start_t"], shd["end_t"])).strip()
    out["shift"] = _safe(shift, "")
    # ---- بصمات اليوم بأسماء الأجهزة
    t0, t1 = today.isoformat() + " 00:00:00", (today + timedelta(days=1)).isoformat() + " 00:00:00"
    rows = _safe(lambda: repo.db.q("SELECT p.ts, p.source, d.name AS device_name FROM punches p LEFT JOIN devices d ON d.id=p.device_id "
                                   "WHERE p.code=? AND p.ts>=? AND p.ts<? ORDER BY p.ts", (str(e.get("code")), t0, t1)), []) or []
    pun = []
    for n, r in enumerate(rows):
        dev = r.get("device_name") or ("جوال" if str(r.get("source") or "").startswith("mobile") else ("يدوي" if r.get("source") in ("manual", "web", "edit") else ""))
        pun.append({"ts": str(r["ts"])[11:16], "dev": dev, "kind": "in" if n % 2 == 0 else "out"})
    out["punches"] = pun
    out["first"] = pun[0] if pun else None
    out["last"] = pun[-1] if len(pun) > 1 else None
    sec = L.live_seconds(item, now) if item.get("state") == "in" else float(item.get("today_sec") or 0)
    out["hours_sec"] = int(sec or 0); out["late"] = int(item.get("late") or 0)
    # ---- هالشهر
    def month_stats():
        x = (A.month_all(repo, month, e["id"], today=today) or [None])[0]
        s = (x or {}).get("s") or {}
        return {"present": int(item.get("days") or s.get("present") or 0), "work_days": int(item.get("work_days") or s.get("work_days") or 0),
                "late_days": int(s.get("late_days") or 0), "late_min": int(s.get("late_min") or 0)}
    out["month"] = _safe(month_stats, {"present": int(item.get("days") or 0), "work_days": int(item.get("work_days") or 0), "late_days": 0, "late_min": 0}) if can("reports") else None

    def ot():
        from . import otreq
        h = sum(float(r.get("hours") or 0) for r in otreq.requests(repo, status="approved", emp_id=e["id"], month=month))
        h += sum(float(a.get("hours") or 0) for a in repo.adjustments(month) if a.get("emp_id") == e["id"] and a.get("kind") == "overtime")
        return round(h, 2)
    out["ot_hours"] = _safe(ot, 0.0) if (can("reports") or can("adjust")) else None
    # ---- الإجازات والطلبات والسلف
    out["leave_left"] = _safe(lambda: repo.annual_balance(e["id"], today.year)[2]) if can("leaves") else None

    def pending():
        lst = []
        for lv in repo.leaves(e["id"]):
            if lv.get("status") == "pending":
                lst.append(("إجازة %s %s", (LEAVE_AR.get(lv.get("kind"), lv.get("kind") or ""), str(lv.get("start_d") or "")[:10])))
        if can("loans"):
            for r in repo.db.q("SELECT id FROM hr_loan_requests WHERE emp_id=? AND status='pending'", (e["id"],)):
                lst.append(("طلب سلفة", ()))
        from . import otreq
        for r in otreq.requests(repo, status="pending", emp_id=e["id"]):
            lst.append(("إضافي %s س (%s)", (r.get("hours"), r.get("day"))))
        return lst
    # كل طلب (النص، القيم) حتى تترجمه الواجهة
    out["pending"] = _safe(pending, []) if (can("leaves") or can("adjust")) else None
    out["loan_left"] = _safe(lambda: repo.loan_remaining(e["id"], month)) if can("loans") else None
    # 100.41.0: درجات الحقول (fieldperms) فوق صلاحيات الأقسام — المخفي ما بيطلع أبداً، والمقنّع بيطلع ••••
    from . import fieldperms as FP
    lv = FP.of(repo)
    if out["loan_left"] is not None and lv is not None:
        out["loan_left"] = None if not FP.visible(lv, "loans") else (out["loan_left"] if FP.can_view(lv, "loans") or not out["loan_left"] else FP.MASKED)
    if out["pending"] and lv is not None and not FP.visible(lv, "loans"):
        out["pending"] = [p for p in out["pending"] if p[0] != "طلب سلفة"]
    # ---- شخصي
    sens = can("employees.sensitive")
    out["phone"] = (mask_phone(e.get("phone")) if e.get("phone") else "") if sens else None
    if lv is not None:
        lvl = FP.level(lv, "phone")
        if lvl == FP.HIDDEN:
            out["phone"] = None
        elif lvl == FP.MASK:
            out["phone"] = FP.MASKED if e.get("phone") else ""
    out["hire"] = str(e.get("hire_date") or "")[:10] if can("employees") else None
    out["manager"] = (e.get("manager_name") or dep.get("manager") or "") if can("employees") else None
    have = [m for m in str(e.get("auth_methods") or "").split(",") if m]
    out["methods"] = [t for k, t in METHODS if k in have] if can("employees") else None
    return out
