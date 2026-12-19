"""الصلاحيات: مفاتيح تفصيلية + أدوار جاهزة. المدير (role=admin أو perms='*') يملك كل شيء."""
GROUPS = [
    ("الموظفون", [("employees", "عرض الموظفين"), ("employees.edit", "تعديل بيانات الموظفين"), ("employees.add", "إضافة موظف جديد"), ("employees.delete", "حذف موظف"), ("employees.sensitive", "رؤية الهوية والهاتف والبريد والعنوان"), ("employees.hours", "تعديل وقت دوام موظف محدد"), ("employees.salary", "رؤية وتعديل الأجور والرواتب الأساسية")]),
    ("الهيكل والدوام", [("departments", "الأقسام"), ("shifts", "الورديات ونظام التناوب والعطل (عرض وتعديل)")]),
    ("الإجازات والسلف", [("leaves", "عرض الإجازات وتسجيلها"), ("leaves.approve", "اعتماد/رفض الإجازات"), ("loans", "السلف والقروض"), ("adjust", "المكافآت والخصومات والساعات الإضافية")]),
    ("الحضور والأجهزة", [("devices", "عرض أجهزة البصمة"), ("devices.ops", "عمليات الجهاز (سحب/إرسال/ضبط الوقت)"), ("reports", "تقارير الحضور"), ("punch.manual", "إضافة بصمة يدوية"), ("punch.edit", "تعديل وحذف البصمات (بسبب إجباري)"), ("doors.control", "فتح الأبواب والتحكم بها عن بُعد")]),
    ("الرواتب", [("payroll", "كشف الرواتب"), ("payroll.rules", "إعدادات الرواتب والإجازات")]),
    ("الإدارة", [("export", "التصدير (Excel/PDF/CSV)"), ("users", "المستخدمون والصلاحيات"), ("audit", "سجل التدقيق"), ("audit.undo", "التراجع عن تعديل من سجل التعديلات"), ("license", "صفحة الترخيص"), ("backup", "النسخ الاحتياطي والاسترجاع"), ("dbsettings", "إعدادات قاعدة البيانات (كلمة المرور والنسخ والاسترجاع)"), ("automation", "التقارير الآلية (تيليجرام) والسحب التلقائي")]),
    # 100.42.0: مشاهدة كاميرات الأقسام — مطفية للكل افتراضياً (ولا دور جاهز فيه)، وبحدود أقسام المستخدم
    ("الكاميرات", [("cameras.view", "مشاهدة كاميرات الأقسام المباشرة (أقسامه فقط، بلا تسجيل)")]),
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
IMPLIED = {"employees.add": "employees.edit", "employees.delete": "employees.edit", "employees.sensitive": "employees", "employees.hours": "employees.edit",
           "punch.edit": "punch.manual"}                  # 100.41.0: تعديل/حذف البصمة لمن عنده إضافة بصمة يدوية (بيتسحب لحاله)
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
    ext += sorted(k for k in checked if is_apr_key(k))                    # 101.1.0: بموافقة المدير (عمليات وحقول)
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


def over_limit(user, amount, repo=None):
    """True إن تجاوز المبلغ حد المستخدم (0 = بلا حد). 100.41.0: مع repo = الحد الفعلي (الشخصي، وإلا «حد الاعتماد» العام)."""
    if repo is not None:
        from . import finrules
        lim = finrules.user_limit(repo, user)
    else:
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
    d[name] = sorted(k for k in checked if k in ALL or str(k).startswith("-act.") or is_apr_key(k))
    repo.set_setting("role_templates", json.dumps(d, ensure_ascii=False))


def delete_template(repo, name):
    import json
    d = templates(repo)
    d.pop(name, None)
    repo.set_setting("role_templates", json.dumps(d, ensure_ascii=False))


# ---- 100.29.2: حدود من يدير المستخدمين وهو ليس مدير نظام (صلاحية «users» وحدها)
def is_admin_user(user):
    return "*" in parse(user)


def manage_error(actor, target=None, new_granted=None, new_extra=None):
    """يرجع نص خطأ إن كان «actor» لا يحق له هذا التعديل، وإلا "". مدير النظام يحق له كل شيء.
    غير المدير: لا ينشئ/يرقّي مدير نظام، لا يعدّل/يحذف/يغيّر كلمة سر حساب مدير نظام، ولا يمنح صلاحية لا يملكها هو.
    100.39.1: ولا قيوداً أوسع من قيوده (new_extra: dept_scope، max_amount، login_hours؛ والمنع التفصيلي من new_granted)."""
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
        bad = limits_error(actor, g, new_extra)
        if bad:
            return bad
    return ""


# ---- 100.39.1: من يدير المستخدمين وهو مش مدير نظام ما بيعطي غيره أكثر من حدوده هو: المنع التفصيلي للعمليات (-act.*)،
# نطاق الأقسام، حد المبالغ، وساعات الدخول — قبل كانت المقارنة على المفاتيح بس فيعمل حساب بلا قيوده ويدخل فيه.
def _hours_set(spec):
    """دقائق اليوم المسموحة بصيغة «HH:MM-HH:MM» (None = كل اليوم)."""
    spec = str(spec or "").strip()
    if not spec or "-" not in spec:
        return None
    try:
        a, b = ((lambda h, m: int(h) * 60 + int(m))(*x.strip().split(":", 1)) for x in spec.split("-", 1))
    except (ValueError, TypeError):
        return None
    if not (0 <= a < 1440 and 0 <= b < 1440):
        return None
    return set(range(a, b + 1)) if a <= b else set(range(a, 1440)) | set(range(0, b + 1))


def _T(ar):
    try:
        from .i18n import T
        return T(ar)
    except Exception:
        return ar


def limits_error(actor, new_granted, extra=None):
    """نص خطأ إن كان الحساب الجديد/المعدّل أوسع من قيود «actor» (غير مدير النظام)، وإلا ""."""
    if actor is None or is_admin_user(actor):
        return ""
    mine, g, ex = parse(actor), set(new_granted or ()), extra or {}
    if "*" in g:
        return "منح صلاحية «مدير النظام» لمدير نظام فقط"
    secs = list(SECTION_BASE)
    for d in sorted(denied_acts(mine)):
        parts = d[len("-act."):].split(".")
        if len(parts) != 2:
            continue
        s, a = parts
        if s == "*":
            leak = [x for x in secs if can_section(g, x) and act_ok(g, x, a)] if secs else ([] if not act_ok(g, "*", a) else ["*"])
        else:
            leak = [s] if (can_section(g, s) if s in SECTION_BASE else True) and act_ok(g, s, a) else []
        if leak:
            return _T("حسابك ممنوع من «%s»، فلا يمكنك منحها لغيرك. اتركها ممنوعة لديه أيضاً.") % _T(dict(ACTIONS).get(a, a))
    sa = scope(actor)
    if sa is not None:
        sn = scope({"dept_scope": ex.get("dept_scope", "")})
        if sn is None or not sn <= sa:
            return "يجب أن يكون نطاق الأقسام ضمن أقسامك فقط (لا يمكنك منح «كل الأقسام» أو قسم ليس ضمن صلاحيتك)"
    lim = float((actor or {}).get("max_amount") or 0)
    if lim > 0:
        nl = float(ex.get("max_amount") or 0)
        if nl <= 0 or nl > lim:
            return _T("يجب أن يكون حد المبالغ %g أو أقل (حدّك أنت)، و«بلا حد» لمدير النظام فقط") % lim
    ha = _hours_set((actor or {}).get("login_hours"))
    if ha is not None:
        hn = _hours_set(ex.get("login_hours"))
        if hn is None or not hn <= ha:
            return _T("ساعات الدخول لازم تكون ضمن ساعاتك أنت (%s)") % str(actor.get("login_hours"))
    # 100.41.0: ولا حقول أوضح من حقوله (اللي مخفي عنه ما بيعطيه «عرض» لغيره، واللي «عرض» عنده ما بيعطيه «تعديل»)
    from . import fieldperms
    new_lv = fieldperms.levels({"role": "custom", "perms": ",".join(sorted(x for x in g if not str(x).startswith("-"))),
                                "perms_x": ",".join(sorted(x for x in g if str(x).startswith("-"))), "field_perms": ex.get("field_perms", "")})
    wide = fieldperms.wider(actor, new_lv)
    if wide:
        return _T("لا يمكنك منح صلاحية على حقول أوسع من صلاحيتك: %s") % _T("، ").join(_T(fieldperms.LABEL[k]) for k in wide[:5])
    # 101.1.0: ما بيشيل «بموافقة المدير» عن غيره بعملية أو حقل هو نفسه بيحتاج فيه موافقة
    for op, label, base in APPROVAL_OPS:
        if needs_approval(mine, op) and can(g, base) and not needs_approval(g, op):
            return _T("عملية «%s» تحتاج موافقة المدير في حسابك، فلا يمكنك منحها لغيرك مباشرة.") % _T(label)
    for f in fieldperms.KEYS:
        if needs_field_approval(mine, f) and new_lv.get(f, 0) >= fieldperms.EDIT and not needs_field_approval(g, f):
            return _T("تعديل «%s» يحتاج موافقة المدير في حسابك، فلا يمكنك منحه لغيرك مباشرة.") % _T(fieldperms.LABEL[f])
    return ""


def change_summary(before, after):
    """ملخّص قصير لتعديل حساب بسجل التدقيق: الدور، الصلاحيات، الحالة، القيود (بلا كلمات سر)."""
    b, a, out = before or {}, after or {}, []
    if str(b.get("full_name") or "") != str(a.get("full_name") or ""):
        out.append("الاسم")
    if str(b.get("role") or "") != str(a.get("role") or ""):
        out.append("الدور %s→%s" % (b.get("role") or "-", a.get("role") or "-"))
    gb, ga = parse(b), parse(a)
    if gb != ga:
        if "*" in gb or "*" in ga:
            out.append("الصلاحيات %s→%s" % ("كل شيء" if "*" in gb else len(gb), "كل شيء" if "*" in ga else len(ga)))
        else:
            add, rem = sorted(ga - gb), sorted(gb - ga)
            out.append("الصلاحيات" + (" +%s" % ",".join(add[:6]) if add else "") + (" -%s" % ",".join(rem[:6]) if rem else ""))
    if bool(int(b.get("active") or 0)) != bool(int(a.get("active") or 0)):
        out.append("الحالة %s→%s" % ("نشط" if int(b.get("active") or 0) else "موقوف", "نشط" if int(a.get("active") or 0) else "موقوف"))
    if str(b.get("field_perms") or "") != str(a.get("field_perms") or ""):          # 100.41.0
        out.append("صلاحيات الحقول")
    for k, t in (("dept_scope", "الأقسام"), ("max_amount", "حد المبالغ"), ("login_hours", "ساعات الدخول")):
        x, y = b.get(k), a.get(k)
        if k == "max_amount":
            x, y = float(x or 0), float(y or 0)
        if str(x or "") != str(y or ""):
            out.append("%s %s→%s" % (t, x or "-", y or "-"))
    return "، ".join(out)


# ---- 101.1.0: «بموافقة المدير» — عملية مسموحة للمستخدم بس ما بتنحفظ إلا بعد موافقة المدير (انظر approvals).
# بتنخزّن «apr.<العملية>» بعمود perms_x. المدير (perms='*') ما بيحتاج موافقة أبداً. العملية لازم تكون مسموحة أصلاً
# (الصلاحية نفسها)، و«apr» بيحوّلها من «مباشر» لـ«بموافقة المدير»؛ «ممنوع» = بدون الصلاحية.
APR_PREFIX = "apr."
APPROVAL_OPS = (
    ("punch.add", "إضافة بصمة يدوية", "punch.manual"),
    ("punch.edit", "تعديل وقت بصمة", "punch.edit"),
    ("punch.delete", "حذف بصمة", "punch.edit"),
    ("emp.edit", "تعديل بيانات موظف", "employees.edit"),
    ("emp.active", "إيقاف موظف أو إعادة تفعيله", "employees.edit"),
)
APPROVAL_LABEL = {k: t for k, t, _ in APPROVAL_OPS}
APPROVAL_BASE = {k: b for k, _, b in APPROVAL_OPS}


def apr_key(op):
    return APR_PREFIX + op


def needs_approval(granted, op):
    """True = العملية بتنحفظ كطلب لحد ما يوافق المدير."""
    g = set(granted or ())
    return "*" not in g and op in APPROVAL_LABEL and apr_key(op) in g


def op_mode(granted, op):
    """«direct» أو «approval» أو «denied» لعملية من APPROVAL_OPS."""
    if not can(granted, APPROVAL_BASE.get(op, op)):
        return "denied"
    return "approval" if needs_approval(granted, op) else "direct"


# ---- 101.1.0: «بموافقة المدير» على مستوى الحقل: «apr.field.<الحقل>» (حقول fieldperms). تعديل الحقل نفسه بيضل حسب درجته
# (fieldperms: لازم «تعديل»)، وهاد بيحوّل حفظ تعديله لطلب ينتظر موافقة المدير.
FIELD_APR = APR_PREFIX + "field."


def field_apr_key(field):
    return FIELD_APR + str(field)


def is_apr_key(key):
    """مفتاح «بموافقة المدير» معروف (عملية من APPROVAL_OPS أو حقل من fieldperms)."""
    k = str(key or "")
    if not k.startswith(APR_PREFIX):
        return False
    if k.startswith(FIELD_APR):
        from . import fieldperms
        return k[len(FIELD_APR):] in fieldperms.LABEL
    return k[len(APR_PREFIX):] in APPROVAL_LABEL


def needs_field_approval(granted, field_key):
    """True = تعديل هالحقل بينحفظ كطلب لحد ما يوافق المدير. مدير النظام أبداً."""
    g = set(granted or ())
    return "*" not in g and is_apr_key(field_apr_key(field_key)) and field_apr_key(field_key) in g
