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
    "viewer": ("مشاهدة فقط", ["employees", "reports", "devices", "-act.*.add", "-act.*.edit", "-act.*.delete", "-act.*.approve"]),
    "data_entry": ("مدخل بيانات", ["employees", "employees.edit", "employees.add", "departments", "leaves", "punch.manual", "reports", "export", "-act.*.delete"]),
    "custom": ("مخصّص", []),
}


# مفاتيح مضافة بالإصدار 10.4 تُخزَّن بعمود perms_x. كلٌّ منها «مشتق» من مفتاح قديم فيبقى سلوك المستخدمين الحاليين كما هو،
# ويُسحب بتخزين «-المفتاح». مثال: مستخدم عنده employees.edit يملك الإضافة والحذف تلقائياً حتى تُسحبا منه صراحةً.
IMPLIED = {"employees.add": "employees.edit", "employees.delete": "employees.edit", "employees.sensitive": "employees", "employees.hours": "employees.edit"}
EXT = tuple(IMPLIED)


# ---- 100.16.0: تحكم تفصيلي بظهور كل قسم لكل مستخدم («sec.<القسم>»).
# كل مفتاح مشتق من صلاحية القسم الأصلية فيبقى المستخدمون الحاليون كما هم؛ المدير يسحب قسماً بعينه (يُخزَّن «-sec.x»)
# أو يمنح قسماً واحداً دون صلاحيته الأصلية (يُخزَّن «sec.x») فيعمل ذلك القسم وحده.
SECTION_GROUP = "ظهور الأقسام (تحكم تفصيلي بكل قسم)"
FREE_SECTIONS = ("guide", "help", "contactus")          # متاحة للجميع دائماً
SECTION_BASE = {}
MENU_GROUPS = []          # 100.32.0: [(اسم المجموعة، (مفاتيح الأقسام))] بترتيب القائمة — تضبطها الواجهة


def sec(key):
    return "sec." + key


def register_sections(sections):
    """sections: {مفتاح القسم: (العنوان، الصلاحية الأصلية)} — تستدعيها الواجهة مرة عند التحميل."""
    global GROUPS, ALL, LABEL, EXT
    items = []
    for k, (title, base) in sections.items():
        if k in FREE_SECTIONS:
            continue
        SECTION_BASE[k] = base; IMPLIED[sec(k)] = base; items.append((sec(k), "قسم: %s" % title))
    GROUPS = [g for g in GROUPS if g[0] != SECTION_GROUP] + [(SECTION_GROUP, items)]
    ALL = [k for _, it in GROUPS for k, _ in it]
    LABEL = {k: t for _, it in GROUPS for k, t in it}
    EXT = tuple(IMPLIED)


def can_section(granted, key):
    """هل يظهر القسم لهذا المستخدم؟"""
    if key in FREE_SECTIONS or key == "home":
        return True
    if sec(key) in IMPLIED:
        return can(granted, sec(key))
    return can(granted, SECTION_BASE.get(key, key))


def page_can(granted, section, key):
    """صلاحية إجراء داخل صفحة قسم: الصلاحية نفسها، أو — إن مُنح القسم وحده صراحةً — صلاحيته الأصلية داخله فقط."""
    if can(granted, key):
        return True
    return bool(section) and key == SECTION_BASE.get(section) and sec(section) in granted and ("-" + key) not in granted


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
    ext += sorted(k for k in checked if str(k).startswith("-act."))        # 100.32.0: منع عملية داخل قسم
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


# ---- 100.32.0: صلاحية كل عملية داخل كل قسم (إضافة/تعديل/حذف/اعتماد/طباعة وتصدير).
# الافتراضي «مسموح» (نفس سلوك المستخدمين الحاليين)، والمدير يمنع عملية بعينها بتخزين «-act.<القسم>.<العملية>» بعمود perms_x،
# أو «-act.*.<العملية>» لمنعها بكل الأقسام (أدوار جاهزة مثل «مشاهدة فقط» و«مدخل بيانات»).
ACTIONS = (("add", "إضافة"), ("edit", "تعديل"), ("delete", "حذف"), ("approve", "اعتماد"), ("export", "طباعة وتصدير"))
APPROVE_SECTIONS = ("leaves", "loans", "adjust", "esign", "payroll", "eos", "payclose", "overtime")


def act_key(section, action):
    return "act.%s.%s" % (section, action)


def act_ok(granted, section, action):
    if "*" in granted or not section or not action:
        return True
    return not ({"-" + act_key(section, action), "-" + act_key("*", action)} & set(granted))


def action_of(key):
    """صلاحية قديمة → نوع العملية (للمنع التفصيلي داخل القسم)."""
    k = str(key or "")
    if k == "export":
        return "export"
    for suf, a in ((".add", "add"), (".delete", "delete"), (".approve", "approve"), (".edit", "edit"), (".ops", "edit"), (".manual", "add")):
        if k.endswith(suf):
            return a
    return None


_TXT = (("delete", ("حذف", "Delete")), ("approve", ("اعتماد", "موافقة", "رفض", "Approve", "Reject")),
        ("export", ("طباعة", "PDF", "Excel", "تصدير", "Print", "Export")), ("edit", ("تعديل", "Edit")),
        ("add", ("إضافة", "جديد", "استيراد", "Add", "New", "Import")))


def action_of_text(text):
    """نص زر → نوع العملية (حذف قبل الإضافة: «حذف المحدد» لا تُعدّ إضافة).
    100.32.1: ما بين القوسين وصف مش عملية («إصلاح (بدون حذف بيانات)» مش حذف)، و«تجديد» مش «جديد»،
    والكلمات الإنجليزية كاملة فقط (Address مش Add، Renew مش New)."""
    import re
    t = re.sub(r"\([^)]*\)", " ", str(text or "")).replace("تجديد", " ")
    for a, words in _TXT:
        for w in words:
            if (re.search(r"\b%s\b" % w, t) if w.isascii() else w in t):
                return a
    return None


def denied_acts(granted):
    return {x for x in granted if str(x).startswith("-act.")}


def save_template(repo, name, checked):
    import json
    name = (name or "").strip()
    if not name or len(name) > 40:
        raise ValueError("اسم القالب مطلوب (حتى 40 حرفاً)")
    d = templates(repo)
    d[name] = sorted(k for k in checked if k in ALL or str(k).startswith("-act."))
    repo.set_setting("role_templates", json.dumps(d, ensure_ascii=False))


def delete_template(repo, name):
    import json
    d = templates(repo)
    d.pop(name, None)
    repo.set_setting("role_templates", json.dumps(d, ensure_ascii=False))


# ---- 100.29.2: حدود من يدير المستخدمين وهو ليس مدير نظام (صلاحية «users» وحدها)
def is_admin_user(user):
    return "*" in parse(user)


def manage_error(actor, target=None, new_granted=None):
    """يرجع نص خطأ إن كان «actor» لا يحق له هذا التعديل، وإلا "". مدير النظام يحق له كل شيء.
    غير المدير: لا ينشئ/يرقّي مدير نظام، لا يعدّل/يحذف/يغيّر كلمة سر حساب مدير نظام، ولا يمنح صلاحية لا يملكها هو."""
    if actor is None or is_admin_user(actor):
        return ""
    mine = parse(actor)
    if not can(mine, "users"):
        return "ليس لديك صلاحية إدارة المستخدمين"
    if target and is_admin_user(target):
        return "حساب مدير النظام لا يعدّله إلا مدير نظام"
    if new_granted is not None:
        g = set(new_granted)
        if "*" in g:
            return "منح صلاحية «مدير النظام» لمدير نظام فقط"
        extra = sorted(k for k in effective(g) if not can(mine, k))
        if extra:
            return "لا يمكنك منح صلاحيات لا تملكها: %s" % "، ".join(LABEL.get(k, k) for k in extra[:6])
    return ""
