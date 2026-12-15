"""تحكم المدير بتطبيق الموظفين من البرنامج الرئيسي (10.9.0): صلاحيات الخدمات حسب الدور مع استثناء لكل موظف،
وإعدادات البصمات والاستراحة والإذن والعدّاد والتذكيرات. تُرسل للجوال مع كل مزامنة (emp_day) ويتحقق منها الخادم.

التخزين بجدول meta (repo.setting) كنصوص JSON — بلا تعديل لمخطط قاعدة البيانات:
  app_roles     {role: [service, ...]}      صلاحيات كل دور
  app_emp_role  {emp_id: role}               دور الموظف (الافتراضي employee)
  app_emp_over  {emp_id: {"add": [...], "del": [...]}}   استثناءات تتقدّم على الدور
  app_cfg       {key: value}                 الإعدادات
"""
import json

SERVICES = [("errand", "خروج بإذن ورجوع"), ("break", "الاستراحة"), ("leave", "طلب إجازة"), ("loan", "طلب سلفة"), ("payslip", "كشف الراتب"),
            ("month", "حضوري الشهري"), ("fix", "تصحيح بصمة"), ("swap", "تبديل وردية"), ("ask", "طلب للإدارة"), ("offline", "التسجيل دون اتصال"),
            ("team", "فريقي (حضور القسم)"), ("ot", "طلب إضافي")]
SVC = [k for k, _ in SERVICES]
SVC_AR = dict(SERVICES)

ROLES = [("employee", "موظف"), ("supervisor", "مشرف"), ("admin", "إداري")]
ROLE_KEYS = [k for k, _ in ROLES]
ROLE_AR = dict(ROLES)

# الافتراضي يطابق سلوك الإصدارات السابقة: كل الخدمات لكل الموظفين، و«فريقي» (جديدة) للمشرف والإداري فقط
# 100.38.0: خدمات أُضيفت بعد ما كان الحفظ يسجّل الخدمات المعروفة وقتها. صلاحيات محفوظة قبلها ما بتعرفها،
# فبتاخد الافتراضي تبعها للدور (بدل ما تنقفل عن الكل بصمت) لحد ما المدير يحفظ الصلاحيات من جديد.
LEGACY_SVC = [k for k in SVC if k != "ot"]

DEFAULT_ROLES = {"employee": [k for k in SVC if k != "team"], "supervisor": list(SVC), "admin": list(SVC)}

# (المفتاح، النص، النوع، الافتراضي، الحد الأدنى، الحد الأعلى، اللاحقة)
CFG = [
    ("break_count", "عدد الاستراحات يومياً", "int", 2, 0, 6, ""),
    ("break_min", "مدة كل استراحة", "int", 30, 5, 180, " دقيقة"),
    ("break_alert", "تنبيه قبل نهاية الاستراحة", "int", 2, 0, 30, " دقيقة"),
    ("break_paid", "الاستراحة مدفوعة", "bool", 1, 0, 1, ""),
    ("break_over_late", "تجاوز مدة الاستراحة يُخصم من الساعات", "bool", 1, 0, 1, ""),
    ("errand_approval", "الخروج بإذن يحتاج موافقة المدير", "bool", 1, 0, 1, ""),
    ("errand_max_min", "أقصى مدة للإذن (0 = بلا حد)", "int", 0, 0, 600, " دقيقة"),
    ("errand_month_max", "أقصى عدد أذونات في الشهر (0 = بلا حد)", "int", 0, 0, 60, ""),
    ("counter", "العدّاد الكبير يعرض", "choice", "left", 0, 0, ""),
    ("remind_before", "تذكير قبل بداية الدوام (0 = بلا تذكير)", "int", 15, 0, 120, " دقيقة"),
    ("remind_end", "تذكير عند نهاية الدوام", "bool", 1, 0, 1, ""),
    ("remind_none", "تذكير إن لم يسجّل الموظف دخوله", "bool", 1, 0, 1, ""),
    ("punch_sound", "صوت عند كل بصمة", "bool", 1, 0, 1, ""),
    ("bio_confirm", "تأكيد بالبصمة أو الوجه قبل كل تسجيل", "bool", 1, 0, 1, ""),
]
CFG_KEYS = {c[0]: c for c in CFG}
COUNTER_CHOICES = [("left", "المتبقي من الدوام"), ("worked", "ساعات العمل")]


def _json(repo, key, default):
    try:
        v = json.loads(repo.setting(key, "") or "null")
    except (ValueError, TypeError):
        v = None
    return v if isinstance(v, type(default)) else default


def _put(repo, key, v):
    repo.set_setting(key, json.dumps(v, ensure_ascii=False))


# ------------------------------------------------------------------ الصلاحيات
def roles(repo):
    """{role: set(services)} — دور غير مخزّن يأخذ الافتراضي."""
    raw = _json(repo, "app_roles", {})
    known = set(raw.get("_known") or LEGACY_SVC)
    out = {}
    for r in ROLE_KEYS:
        got = {s for s in raw.get(r, DEFAULT_ROLES[r]) if s in SVC}
        if r in raw:
            got |= {s for s in DEFAULT_ROLES[r] if s not in known}
        out[r] = got
    return out


def set_roles(repo, mapping):
    d = {r: [s for s in SVC if s in set(mapping.get(r, ()))] for r in ROLE_KEYS}
    d["_known"] = list(SVC)
    _put(repo, "app_roles", d)


def emp_role(repo, eid):
    r = _json(repo, "app_emp_role", {}).get(str(eid), "employee")
    return r if r in ROLE_KEYS else "employee"


def overrides(repo, eid):
    o = _json(repo, "app_emp_over", {}).get(str(eid)) or {}
    return {"add": {s for s in o.get("add", []) if s in SVC}, "del": {s for s in o.get("del", []) if s in SVC}}


def set_employee(repo, eid, role, add=(), remove=()):
    """دور الموظف واستثناءاته. add: مسموحة له حتى لو منعها دوره. remove: ممنوعة عنه حتى لو سمح بها دوره."""
    if role not in ROLE_KEYS:
        raise ValueError("دور غير معروف")
    rm = _json(repo, "app_emp_role", {}); rm[str(eid)] = role; _put(repo, "app_emp_role", rm)
    add, remove = [s for s in SVC if s in set(add)], [s for s in SVC if s in set(remove) and s not in set(add)]
    om = _json(repo, "app_emp_over", {})
    if add or remove:
        om[str(eid)] = {"add": add, "del": remove}
    else:
        om.pop(str(eid), None)
    _put(repo, "app_emp_over", om)


def forget_employee(repo, eid):
    for key in ("app_emp_role", "app_emp_over"):
        m = _json(repo, key, {})
        if m.pop(str(eid), None) is not None:
            _put(repo, key, m)


def allowed(repo, eid):
    """الخدمات المسموحة فعلاً لهذا الموظف."""
    s = set(roles(repo)[emp_role(repo, eid)])
    o = overrides(repo, eid)
    s = (s | o["add"]) - o["del"]
    if repo.setting("mobile_payslip", "1") != "1":       # المفتاح القديم بصفحة ربط الجوال ما زال يعمل
        s.discard("payslip")
    return s


def can(repo, eid, svc):
    return svc in allowed(repo, eid)


def ordered(svcs):
    return [s for s in SVC if s in svcs]


# ------------------------------------------------------------------ الإعدادات
def cfg(repo):
    raw = _json(repo, "app_cfg", {})
    out = {}
    for k, _, kind, dflt, lo, hi, _suf in CFG:
        v = raw.get(k, dflt)
        if kind == "bool":
            v = 1 if v in (1, True, "1", "true") else 0
        elif kind == "int":
            try:
                v = max(lo, min(hi, int(v)))
            except (ValueError, TypeError):
                v = dflt
        elif kind == "choice":
            v = v if v in dict(COUNTER_CHOICES) else dflt
        out[k] = v
    return out


def set_cfg(repo, values):
    cur = cfg(repo)
    cur.update({k: v for k, v in (values or {}).items() if k in CFG_KEYS})
    _put(repo, "app_cfg", cur)
    return cfg(repo)


def payload(repo, eid):
    """ما يُرسل للجوال مع كل مزامنة."""
    return {"perms": ordered(allowed(repo, eid)), "role": emp_role(repo, eid), "cfg": cfg(repo)}
