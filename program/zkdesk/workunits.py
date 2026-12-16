# -*- coding: utf-8 -*-
"""100.18.0 — الفروع المستقلة (وحدات العمل) داخل نفس الشركة.

مثال: 20 موظف في مكان عمل ثاني مستقل. على السيرفر يُنشأ «فرع مستقل» فيه:
  • أقسامه (موظفوه = موظفو هذه الأقسام).
  • أجهزة البصمة الخاصة به.
  • طرق البصمة المسموحة: جهاز البصمة / بصمة الجوال (ونطاق موقع خاص بالفرع لبصمة الجوال).
  • مستخدمون (اسم مستخدم + كلمة سر) لا يرون إلا موظفي الفرع وأجهزته: رواتبهم، حضورهم، إجازاتهم، سلفهم، وكل حقوقهم.
يُبنى على «نطاق الأقسام» الموجود للمستخدمين (dept_scope) — فكل شاشات البرنامج والرواتب تتقيّد تلقائياً.
يُحفظ بإعداد واحد (work_units) — بلا تغيير على جداول القاعدة."""
import json

KEY = "work_units"

# قوالب صلاحيات جاهزة لمستخدمي الفرع
UNIT_ROLES = {
    "manager": ("مدير الفرع — الرواتب والحضور وكل حقوق الموظفين",
                ["employees", "employees.edit", "employees.add", "employees.salary", "employees.sensitive", "shifts", "leaves", "leaves.approve",
                 "loans", "adjust", "devices", "devices.ops", "reports", "punch.manual", "payroll", "export"]),
    "accountant": ("محاسب رواتب الفرع", ["employees", "employees.salary", "reports", "payroll", "loans", "adjust", "export"]),
    "supervisor": ("مشرف حضور الفرع", ["employees", "shifts", "leaves", "devices", "devices.ops", "reports", "punch.manual"]),
    "viewer": ("مشاهدة فقط", ["employees", "reports", "devices"]),
}


def _norm(u):
    def ids(v):
        return sorted({int(x) for x in (v or []) if str(x).lstrip("-").isdigit()})
    geo = u.get("geo") or None
    if geo:
        try:
            geo = {"lat": float(geo["lat"]), "lon": float(geo["lon"]), "radius": float(geo.get("radius") or 150)}
        except (KeyError, TypeError, ValueError):
            geo = None
    return {"id": int(u.get("id") or 0), "name": str(u.get("name") or "").strip()[:80], "depts": ids(u.get("depts")),
            "devices": ids(u.get("devices")), "device_punch": bool(u.get("device_punch", True)),
            "mobile_punch": bool(u.get("mobile_punch", True)), "geo": geo, "notes": str(u.get("notes") or "")[:300]}


def load(repo):
    try:
        raw = json.loads(repo.setting(KEY, "[]") or "[]")
    except ValueError:
        raw = []
    return [_norm(u) for u in raw if isinstance(u, dict)]


def save_all(repo, units):
    repo.set_setting(KEY, json.dumps([_norm(u) for u in units], ensure_ascii=False))


def upsert(repo, unit):
    """يضيف/يعدّل فرعاً. يمنع تكرار الاسم، وتكرار القسم أو الجهاز بين فرعين."""
    u = _norm(unit)
    if not u["name"]:
        raise ValueError("اكتب اسم الفرع")
    if not u["depts"]:
        raise ValueError("اختر قسماً واحداً على الأقل لموظفي الفرع")
    units = [x for x in load(repo) if x["id"] != u["id"]]
    for x in units:
        if x["name"] == u["name"]:
            raise ValueError("يوجد فرع بنفس الاسم")
        if set(x["depts"]) & set(u["depts"]):
            raise ValueError("بعض الأقسام تابعة لفرع «%s» — القسم يتبع فرعاً واحداً فقط" % x["name"])
        if set(x["devices"]) & set(u["devices"]):
            raise ValueError("بعض الأجهزة تابعة لفرع «%s»" % x["name"])
    if not u["id"]:
        u["id"] = max([x["id"] for x in units] + [0]) + 1
    units.append(u)
    save_all(repo, sorted(units, key=lambda x: x["id"]))
    return u


def remove(repo, uid):
    save_all(repo, [x for x in load(repo) if x["id"] != int(uid)])


def unit_of_dept(units, dept_id):
    for u in units:
        if dept_id in u["depts"]:
            return u
    return None


def unit_of_emp(repo, e, units=None):
    if not e:
        return None
    return unit_of_dept(units if units is not None else load(repo), e.get("dept_id"))


def mobile_allowed(repo, e):
    u = unit_of_emp(repo, e)
    return True if u is None else u["mobile_punch"]


def geo_for(repo, e):
    """نطاق موقع بصمة الجوال الخاص بفرع الموظف (lat, lon, radius) أو None = نطاق الشركة العام."""
    u = unit_of_emp(repo, e)
    if u and u["geo"]:
        return u["geo"]["lat"], u["geo"]["lon"], u["geo"]["radius"]
    return None


def scope_devices(units, scope, devices):
    """أجهزة البصمة الظاهرة لمستخدم مقيّد بأقسام: أجهزة فروعه فقط (لو لا يوجد فرع يغطيه: كما كان سابقاً)."""
    if not scope:
        return devices
    mine = [u for u in units if set(u["depts"]) & set(scope)]
    if not mine:
        return devices
    ids = {d for u in mine for d in u["devices"]}
    return [d for d in devices if d.get("id") in ids]


def unit_users(repo, unit):
    """مستخدمو الفرع = من نطاق أقسامهم ضمن أقسام الفرع."""
    from . import perms
    out = []
    for us in repo.users():
        sc = perms.scope(us)
        if sc and sc <= set(unit["depts"]):
            out.append(us)
    return out


def add_unit_user(repo, unit, username, full_name, password, role_key, actor=None):
    """ينشئ مستخدماً للفرع: لا يرى إلا موظفي الفرع وأجهزته، بصلاحيات القالب المختار.
    100.39.1: «actor» غير مدير النظام: المستخدم الجديد بيورث منعه التفصيلي وحد مبالغه وساعات دخوله، وأقسام الفرع
    لازم تكون ضمن أقسامه — ما بيقدر يعمل حساب أوسع منه."""
    from . import perms
    title, keys = UNIT_ROLES[role_key]
    base = set(keys)                                     # + ظهور أقسام هذه الصلاحيات (sec.*) حتى لا تُسحب بالترميز
    checked = base | {k for k in perms.ALL if k.startswith("sec.") and perms.can(base, k)}
    extra = {"dept_scope": ",".join(str(d) for d in unit["depts"])}
    if actor is not None and not perms.is_admin_user(actor):
        from . import finrules                          # 100.41.0: حدّه الفعلي (الشخصي، وإلا «حد الاعتماد» العام)
        actor = finrules.effective_actor(repo, actor)
        checked |= perms.denied_acts(perms.parse(actor))
        extra["max_amount"] = float(actor.get("max_amount") or 0)
        extra["login_hours"] = str(actor.get("login_hours") or "")
    legacy, ext = perms.encode(checked)
    extra["perms_x"] = ext
    bad = perms.manage_error(actor, None, perms.parse({"role": "custom", "perms": legacy, "perms_x": ext}), extra)
    if bad:
        raise ValueError(bad)
    uid = repo.add_user(username, full_name or title, password, "custom", legacy, extra)
    repo.audit("units", "مستخدم جديد %s لفرع «%s» (%s)" % (username, unit["name"], title))
    return uid


def summary(repo, unit, employees=None, devices=None):
    emps = employees if employees is not None else repo.employees_unscoped(True)
    n = len([e for e in emps if e.get("dept_id") in unit["depts"]])
    devs = devices if devices is not None else repo.devices()
    names = [d.get("name") or d.get("ip") for d in devs if d.get("id") in unit["devices"]]
    return {"employees": n, "devices": names, "users": len(unit_users(repo, unit))}
