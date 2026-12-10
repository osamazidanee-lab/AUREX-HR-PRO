"""الصلاحيات: مفاتيح تفصيلية + أدوار جاهزة. المدير (role=admin أو perms='*') يملك كل شيء."""
GROUPS = [
    ("الموظفون", [("employees", "عرض الموظفين"), ("employees.edit", "تعديل بيانات الموظفين"), ("employees.add", "إضافة موظف جديد"), ("employees.delete", "حذف موظف"), ("employees.sensitive", "رؤية الهوية والهاتف والبريد والعنوان"), ("employees.hours", "تعديل وقت دوام موظف محدد"), ("employees.salary", "رؤية وتعديل الأجور والرواتب الأساسية")]),
    ("الهيكل والدوام", [("departments", "الأقسام"), ("shifts", "الورديات ونظام التناوب والعطل (عرض وتعديل)")]),
    ("الإجازات والسلف", [("leaves", "عرض الإجازات وتسجيلها"), ("leaves.approve", "اعتماد/رفض الإجازات"), ("loans", "السلف والقروض"), ("adjust", "المكافآت والخصومات والساعات الإضافية")]),
    ("الحضور والأجهزة", [("devices", "عرض أجهزة البصمة"), ("devices.ops", "عمليات الجهاز (سحب/إرسال/ضبط الوقت)"), ("reports", "تقارير الحضور"), ("punch.manual", "إضافة بصمة يدوية")]),
    ("الرواتب", [("payroll", "كشف الرواتب"), ("payroll.rules", "قواعد الرواتب (تأمين/ضريبة/رصيد الإجازة)")]),
    ("الإدارة", [("export", "التصدير (Excel/PDF/CSV)"), ("users", "المستخدمون والصلاحيات"), ("audit", "سجل التدقيق"), ("license", "صفحة الترخيص"), ("backup", "النسخ الاحتياطي والاسترجاع"), ("dbsettings", "إعدادات قاعدة البيانات (كلمة السر والنسخ والاسترجاع)"), ("automation", "التقارير الآلية (تيليجرام) والسحب التلقائي")]),
]
ALL = [k for _, items in GROUPS for k, _ in items]
LABEL = {k: t for _, items in GROUPS for k, t in items}

ROLES = {
    "admin": ("مدير النظام (كل شيء)", ["*"]),
    "hr": ("مدير موارد بشرية", ["employees", "employees.edit", "employees.salary", "departments", "shifts", "leaves", "leaves.approve", "loans", "adjust", "reports", "punch.manual", "export", "devices"]),
    "accountant": ("محاسب رواتب", ["employees", "employees.salary", "reports", "payroll", "payroll.rules", "loans", "adjust", "export"]),
    "supervisor": ("مشرف حضور", ["employees", "shifts", "leaves", "devices", "devices.ops", "reports", "punch.manual"]),
    "viewer": ("مشاهدة فقط", ["employees", "reports", "devices"]),
    "custom": ("مخصّص", []),
}


# مفاتيح مضافة بالإصدار 10.4 تُخزَّن بعمود perms_x. كلٌّ منها «مشتق» من مفتاح قديم فيبقى سلوك المستخدمين الحاليين كما هو،
# ويُسحب بتخزين «-المفتاح». مثال: مستخدم عنده employees.edit يملك الإضافة والحذف تلقائياً حتى تُسحبا منه صراحةً.
IMPLIED = {"employees.add": "employees.edit", "employees.delete": "employees.edit", "employees.sensitive": "employees", "employees.hours": "employees.edit"}
EXT = tuple(IMPLIED)


def encode(checked):
    """من المفاتيح المؤشَّرة بالنافذة إلى (perms، perms_x)."""
    if "*" in checked:
        return "*", ""
    legacy = ",".join(k for k in ALL if k not in EXT and k in checked)
    ext = []
    for k in EXT:
        if k in checked:
            ext.append(k)
        elif IMPLIED[k] in checked:
            ext.append("-" + k)
    return legacy, ",".join(ext)


def effective(granted):
    """المفاتيح الفعلية المؤشَّرة بالنافذة (تشمل المشتقة)."""
    return {k for k in ALL if can(granted, k)}


def scope(user):
    """مجموعة أرقام الأقسام المسموحة للمستخدم، أو None = كل الأقسام."""
    raw = str((user or {}).get("dept_scope") or "").strip()
    ids = {int(x) for x in raw.split(",") if x.strip().isdigit()}
    return ids or None


def hours_ok(spec, now=None):
    """هل الوقت الحالي ضمن «HH:MM-HH:MM»؟ (فارغ = دائماً؛ يدعم عبور منتصف الليل)."""
    spec = str(spec or "").strip()
    if not spec or "-" not in spec:
        return True
    from datetime import datetime
    try:
        a, b = (datetime.strptime(x.strip(), "%H:%M").time() for x in spec.split("-", 1))
    except ValueError:
        return True
    t = (now or datetime.now()).time()
    return (a <= t <= b) if a <= b else (t >= a or t <= b)


def lock_minutes(locked_until, now=None):
    """دقائق القفل المتبقية (0 = غير مقفل)."""
    from datetime import datetime
    try:
        end = datetime.strptime(str(locked_until or "")[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return 0
    d = (end - (now or datetime.now())).total_seconds()
    return int(d // 60) + 1 if d > 0 else 0


def over_limit(user, amount):
    """True إن تجاوز المبلغ حد المستخدم (0 = بلا حد)."""
    lim = float((user or {}).get("max_amount") or 0)
    return lim > 0 and abs(float(amount or 0)) > lim


def parse(user):
    if not user:
        return set()
    if user.get("role") == "admin" or str(user.get("perms", "")).strip() == "*":
        return {"*"}
    g = {x for x in str(user.get("perms", "")).split(",") if x}
    g |= {x for x in str(user.get("perms_x", "") or "").split(",") if x}
    return g


def can(granted, key):
    if "*" in granted:
        return True
    if "-" + key in granted:
        return False
    if key in granted:
        return True
    par = IMPLIED.get(key)
    return bool(par and par in granted)


def role_perms(role):
    p = ROLES.get(role, ("", []))[1]
    return "*" if p == ["*"] else ",".join(p)


# ---- قوالب أدوار يحفظها المدير (إعداد role_templates بصيغة JSON: الاسم → قائمة المفاتيح)
def templates(repo):
    import json
    try:
        d = json.loads(repo.setting("role_templates", "{}") or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def save_template(repo, name, checked):
    import json
    name = (name or "").strip()
    if not name or len(name) > 40:
        raise ValueError("اسم القالب مطلوب (حتى 40 حرفاً)")
    d = templates(repo)
    d[name] = sorted(k for k in checked if k in ALL)
    repo.set_setting("role_templates", json.dumps(d, ensure_ascii=False))


def delete_template(repo, name):
    import json
    d = templates(repo)
    d.pop(name, None)
    repo.set_setting("role_templates", json.dumps(d, ensure_ascii=False))
