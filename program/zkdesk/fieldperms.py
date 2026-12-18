"""100.41.0: صلاحيات على مستوى الحقل/العمود — لكل حقل حسّاس (راتب، بدلات، حساب بنكي، هوية، هاتف...) أربع درجات:
مخفي (ما بيطلع أبداً: لا بالشاشة ولا بالتقارير ولا بالتصدير ولا بالجوال)، مقنّع (بيطلع ••••)، عرض (قراءة بس)، وتعديل.

مكان واحد بيقرّر: كل صفحة/تصدير/رد جوال/تقرير بيسأل هون (level / show / scrub / table / editable).
الافتراضي لأي مستخدم ما إلو إعداد = نفس سلوك البرنامج قبل هالإصدار (مشتق من employees.salary / employees.sensitive /
payroll / loans)، فما في شي بيتغيّر عند الترقية. المدير (role=admin أو perms='*') بيشوف ويعدّل كل شي دايماً.
التخزين: عمود users.field_perms = JSON بالفروقات عن الافتراضي بس {"phone": 1, ...} — فلو تغيّرت صلاحياته العامة
بعدين، الحقول اللي ما لمسها المدير بتلحقها."""
import json

HIDDEN, MASK, VIEW, EDIT = 0, 1, 2, 3
MASKED = "••••"
LEVELS = ((HIDDEN, "مخفي"), (MASK, "مقنّع ••••"), (VIEW, "عرض"), (EDIT, "تعديل"))
LEVEL_NAME = dict(LEVELS)

# (المفتاح، الاسم، المجموعة، أعمدة جدول الموظفين، مفاتيح النتائج المحسوبة/ردود الجوال، عناوين أعمدة الجداول، أعمدة تعديل فقط)
# المجموعة بتحدد الافتراضي: personal = employees.sensitive · free = بلا قيد قديم · money = employees.salary/payroll ·
# pay = نتيجة محسوبة (عرض بس، ما في «تعديل») · loans = السلف.
FIELDS = (
    ("base_salary", "الراتب الأساسي والأجر", "money", ("base_salary", "hourly_rate", "salary_from"),
     ("contract", "base_due", "gross"), ("الأساسي", "الراتب الأساسي", "الراتب", "الأجر", "الأجر بالساعة", "إجمالي الأساسي", "الراتب الحالي", "الراتب الجديد"), ("salary_type",)),
    ("allowances", "البدلات والعلاوات", "money", ("allowances", "allow_json"),
     ("allow", "cola"), ("بدلات", "البدلات", "البدلات والعلاوات", "منها غلاء معيشة"), ()),
    ("deductions", "الخصومات والاستقطاعات", "money", ("deduct_json",),
     ("deduct", "other_deduct", "deduct_other", "ins", "tax", "deduction"), ("خصم الغياب", "خصومات", "الخصومات", "تأمين", "ضريبة", "الاستقطاعات", "إجمالي الاستقطاعات", "خصم"), ()),
    ("ot_pay", "أجر الإضافي", "money", ("ot_rate", "ot_weekday", "ot_holiday"),
     ("ot_pay", "ot_manual", "ot_cost", "ot_amount", "late_cost"), ("أجر الإضافي", "إضافي يدوي", "سعر ساعة الإضافي", "تكلفة الإضافي"), ()),
    ("bonuses", "المكافآت والعمولات", "money", ("commission_pct", "attend_bonus", "annual_bonus"),
     ("bonus",), ("مكافآت", "المكافآت", "إضافي ومكافآت"), ()),
    ("bank", "الحساب البنكي و IBAN", "money", ("bank_name", "bank_account", "bank_iban", "bank_address", "bank_accounts", "wallet_provider", "wallet_no", "bank_split"),
     ("iban",), ("رقم الحساب", "الحساب البنكي", "رقم الحساب البنكي", "IBAN", "الآيبان", "البنك", "المحفظة"), ()),
    ("loans", "السلف والأقساط", "loans", (), ("loan", "loans_new_amount", "loan_installment", "loan_remaining"),
     ("قسط السلفة", "قسط سلفة", "قسط", "السلفة", "السلف", "المتبقي من السلف"), ()),
    ("net_pay", "صافي الراتب", "pay", (), ("net", "total_net"), ("الصافي", "صافي الراتب", "إجمالي الصافي"), ()),
    ("national_id", "رقم الهوية والجواز", "personal", ("national_id", "passport_no"), (), ("رقم الهوية", "الهوية", "الرقم الوطني", "رقم الجواز"), ()),
    ("phone", "رقم الهاتف", "personal", ("phone", "phone2", "whatsapp", "emergency_phone"), (), ("الهاتف", "رقم الهاتف", "الجوال", "واتساب", "هاتف الطوارئ"), ()),
    ("email", "البريد الإلكتروني", "personal", ("email",), (), ("البريد", "البريد الإلكتروني"), ()),
    ("address", "العنوان", "personal", ("address",), (), ("العنوان",), ()),
    ("birth_date", "تاريخ الميلاد", "free", ("birth_date",), (), ("تاريخ الميلاد",), ()),
    ("id_photo", "صورة الهوية", "free", ("id_photo_b64",), (), (), ()),
)
KEYS = tuple(f[0] for f in FIELDS)
LABEL = {f[0]: f[1] for f in FIELDS}
GROUP = {f[0]: f[2] for f in FIELDS}
COMPUTED = tuple(k for k in KEYS if GROUP[k] in ("pay", "loans"))        # ما إلها «تعديل» (نتيجة حساب)
MONEY = tuple(k for k in KEYS if GROUP[k] in ("money", "pay", "loans") and k != "bank")
COL = {}                                   # عمود/مفتاح → الحقل
for _f in FIELDS:
    for _c in _f[3] + _f[4]:
        COL[_c] = _f[0]
EDIT_COLS = {}                             # عمود ← الحقل (للتعديل: يشمل أعمدة «تعديل فقط» مثل نوع الراتب)
for _f in FIELDS:
    for _c in _f[3] + _f[6]:
        EDIT_COLS[_c] = _f[0]
HEADER = {}
for _f in FIELDS:
    for _h in _f[5]:
        HEADER[_h] = _f[0]

# أدوار جاهزة للحقول (الأسماء من التصميم: محاسب، موارد بشرية، مدير قسم، مشرف)
PRESETS = {
    "accountant": ("محاسب", {"base_salary": EDIT, "allowances": EDIT, "deductions": EDIT, "ot_pay": EDIT, "bonuses": EDIT, "bank": EDIT,
                             "loans": VIEW, "net_pay": VIEW, "national_id": VIEW, "phone": VIEW, "email": VIEW,
                             "address": MASK, "birth_date": MASK, "id_photo": HIDDEN}),
    "hr": ("موارد بشرية", {"base_salary": VIEW, "allowances": VIEW, "deductions": VIEW, "ot_pay": VIEW, "bonuses": VIEW, "bank": MASK,
                           "loans": VIEW, "net_pay": VIEW, "national_id": EDIT, "phone": EDIT, "email": EDIT,
                           "address": EDIT, "birth_date": EDIT, "id_photo": EDIT}),
    "dept_manager": ("مدير قسم", {"base_salary": HIDDEN, "allowances": HIDDEN, "deductions": HIDDEN, "ot_pay": MASK, "bonuses": HIDDEN, "bank": HIDDEN,
                                  "loans": HIDDEN, "net_pay": HIDDEN, "national_id": MASK, "phone": VIEW, "email": VIEW,
                                  "address": HIDDEN, "birth_date": VIEW, "id_photo": HIDDEN}),
    "supervisor": ("مشرف", {"base_salary": HIDDEN, "allowances": HIDDEN, "deductions": HIDDEN, "ot_pay": HIDDEN, "bonuses": HIDDEN, "bank": HIDDEN,
                            "loans": HIDDEN, "net_pay": HIDDEN, "national_id": MASK, "phone": VIEW, "email": MASK,
                            "address": HIDDEN, "birth_date": MASK, "id_photo": HIDDEN}),
}


def _cap(k, lv):
    lv = max(HIDDEN, min(EDIT, int(lv)))
    return min(lv, VIEW) if k in COMPUTED else lv


def is_admin(user):
    from . import perms
    return "*" in perms.parse(user) if user else False


def defaults(granted):
    """درجات كل الحقول حسب الصلاحيات القديمة = سلوك البرنامج قبل 100.41.0."""
    from . import perms
    if callable(granted):                                   # دالة صلاحيات صفحة (page.can)
        can = granted
    elif "*" in granted:
        return {k: _cap(k, EDIT) for k in KEYS}
    else:
        can = lambda k: perms.can(granted, k)
    sal, pay, sens = can("employees.salary"), can("payroll"), can("employees.sensitive")
    out = {}
    for k in KEYS:
        g = GROUP[k]
        if g == "personal":
            out[k] = EDIT if sens else MASK
        elif g == "free":
            out[k] = EDIT
        elif g == "money":
            out[k] = EDIT if sal else VIEW if pay else HIDDEN
            if out[k] == HIDDEN and k in ("bonuses", "deductions", "ot_pay") and can("adjust"):
                out[k] = VIEW                               # صفحة المكافآت والخصومات كانت تبيّن مبالغها قبل 100.41.0
        elif g == "pay":
            out[k] = VIEW if (sal or pay) else HIDDEN
        else:                                               # loans
            out[k] = VIEW if (sal or pay or can("loans")) else HIDDEN
        out[k] = _cap(k, out[k])
    return out


def parse_json(raw):
    try:
        d = json.loads(raw or "{}") if isinstance(raw, str) else dict(raw or {})
    except (ValueError, TypeError):
        return {}
    out = {}
    for k, v in (d.items() if isinstance(d, dict) else ()):
        if k in LABEL:
            try:
                out[k] = _cap(k, int(v))
            except (TypeError, ValueError):
                continue
    return out


def levels(user):
    """درجات المستخدم الفعلية {حقل: درجة}، أو None = بلا أي قيد (مدير النظام أو بلا مستخدم)."""
    from . import perms
    if not user:
        return None
    g = perms.parse(user)
    if "*" in g:
        return None
    lv = defaults(g)
    lv.update(parse_json((user.get("field_perms") if hasattr(user, "get") else "") or ""))
    return lv


def encode(chosen, granted):
    """من اختيار الجدول إلى نص التخزين: الفروقات عن الافتراضي بس ("" = كله افتراضي)."""
    if "*" in set(granted or ()):
        return ""
    base = defaults(set(granted or ()))
    diff = {k: _cap(k, v) for k, v in (chosen or {}).items() if k in LABEL and _cap(k, v) != base.get(k)}
    return json.dumps(diff, sort_keys=True) if diff else ""


def of(obj):
    """درجات الجلسة: من المستودع (repo.fields) أو من صفحة/نافذة عندها repo. None = بلا قيد."""
    if obj is None:
        return None
    if isinstance(obj, dict) and all(k in LABEL for k in obj):
        return obj
    lv = getattr(obj, "fields", None)
    if isinstance(lv, dict):
        return lv
    repo = getattr(obj, "repo", None)
    return getattr(repo, "fields", None) if repo is not None else None


def for_page(page):
    """درجات صفحة/نافذة: درجات الجلسة (repo.fields) إن وُجدت، وإلا الافتراضي من صلاحيات الصفحة نفسها (page.can)."""
    lv = getattr(getattr(page, "repo", None), "fields", None)
    if isinstance(lv, dict):
        return lv
    can = getattr(page, "can", None)
    if not callable(can):
        return None
    try:
        d = defaults(can)
    except Exception:
        return None
    return None if all(d[k] == _cap(k, EDIT) for k in KEYS) else d


def level(lv, field):
    lv = of(lv) if not (lv is None or isinstance(lv, dict)) else lv
    if lv is None:
        return EDIT
    return lv.get(field, EDIT)


def col_level(lv, col):
    f = COL.get(col) or EDIT_COLS.get(col)
    return level(lv, f) if f else EDIT


def can_view(lv, field):
    return level(lv, field) >= VIEW


def can_edit(lv, field):
    return level(lv, field) >= EDIT and field not in COMPUTED


def visible(lv, field):
    """هل الحقل بيظهر أصلاً (ولو مقنّع)؟"""
    return level(lv, field) >= MASK


def show(lv, field, value, empty=""):
    """قيمة جاهزة للعرض: الأصلية، أو •••• (مقنّع)، أو "" (مخفي)."""
    lvl = level(lv, field)
    if lvl >= VIEW:
        return value
    if lvl == MASK:
        return MASKED if value not in (None, "", 0, 0.0) else empty
    return empty


def show_col(lv, col, value, empty=""):
    f = COL.get(col)
    return show(lv, f, value, empty) if f else value


def scrub(obj, lv):
    """نسخة من قاموس/قائمة (متداخلة) بلا الحقول المخفية والمقنّعة بـ ••••. أساس ردود الجوال والتقارير."""
    if lv is None:
        return obj
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            f = COL.get(k) if isinstance(k, str) else None
            if f is not None and not isinstance(v, (dict, list, tuple)):
                lvl = level(lv, f)
                if lvl == HIDDEN:
                    continue
                if lvl == MASK:
                    out[k] = MASKED if v not in (None, "", 0, 0.0) else v
                    continue
            elif f is not None and level(lv, f) < VIEW:
                continue                                    # قائمة/قاموس كامل تحت مفتاح محمي (مثل bank_accounts)
            out[k] = scrub(v, lv)
        return out
    if isinstance(obj, list):
        return [scrub(x, lv) for x in obj]
    if isinstance(obj, tuple):
        return tuple(scrub(x, lv) for x in obj)
    return obj


def row(lv, emp):
    """سطر موظف للعرض (بيانات الموظف من repo.employees())."""
    return scrub(dict(emp), lv) if lv is not None and emp is not None else emp


def editable(lv, data):
    """التعديلات المسموح كتابتها بس: الحقول اللي درجتها أقل من «تعديل» بتنشال (ما بتنكتب ولا بتنمحى)."""
    if lv is None:
        return dict(data)
    return {k: v for k, v in data.items() if k not in EDIT_COLS or can_edit(lv, EDIT_COLS[k])}


def worst(lv, fields):
    """أقل درجة بين عدة حقول (رقم مجمّع أو محسوب من أكثر من حقل بيتبع أضعفها)."""
    if isinstance(fields, str):
        fields = (fields,)
    return min((level(lv, f) for f in fields), default=EDIT)


def agg(lv, fields, value, hidden=None):
    """قيمة مجمّعة/محسوبة بتكشف حقول: كلها «عرض» = القيمة، أي واحد مقنّع = ••••، أي واحد مخفي = hidden
    (نفس قاعدة بطاقات كشف الرواتب PDF)."""
    w = worst(lv, fields)
    return value if w >= VIEW else (MASKED if w == MASK else hidden)


def header_field(h, extra=None):
    from .i18n import T
    h = str(h or "").strip()
    for ar, k in (extra or {}).items():               # عناوين خاصة بصفحة (مثل «من/إلى» بسجل الزيادات)
        if h == ar or h == T(ar, "en"):
            return k
    f = HEADER.get(h)
    if f:
        return f
    for ar, k in HEADER.items():
        if T(ar, "en") == h:
            return k
    return None


def table(lv, headers, rows, extra=None):
    """حارس كل التصديرات والطباعة (Excel/PDF/CSV): الأعمدة المخفية بتنشال، والمقنّعة بتصير ••••.
    extra = {عنوان: حقل} لعناوين عامة معناها حسّاس بصفحة معيّنة («المبلغ» بالسلف...)."""
    if lv is None or not headers:
        return list(headers), [list(r) for r in rows]
    fl = [header_field(h, extra) for h in headers]
    keep = [i for i, f in enumerate(fl) if not f or level(lv, f) >= MASK]
    mask = {i for i, f in enumerate(fl) if f and level(lv, f) == MASK}
    hs = [headers[i] for i in keep]
    out = []
    for r in rows:
        r = list(r)
        out.append([(MASKED if (i in mask and str(r[i]).strip() not in ("", "0", "0.0", "0.00", "—", "-")) else r[i]) if i < len(r) else "" for i in keep])
    return hs, out


def missing(lv, fields=MONEY):
    """أسماء الحقول المطلوبة اللي المستخدم ما بيقدر يشوفها (لمستندات كاملة مثل القسيمة)."""
    from .i18n import T
    return [T(LABEL[f]) for f in fields if level(lv, f) < VIEW]


def restricted(lv):
    return lv is not None and any(lv.get(k, EDIT) < _cap(k, EDIT) for k in KEYS)


# ---- قناة تيليجرام (البوت بيبعت لمجموعة مش لمستخدم): إعداد tg_field_perms، الافتراضي = كل شي ظاهر (السلوك القديم)
def channel(repo, name="tg"):
    raw = ""
    try:
        raw = repo.setting("%s_field_perms" % name, "") or ""
    except Exception:
        pass
    d = parse_json(raw)
    if not d:
        return None
    lv = {k: _cap(k, VIEW) for k in KEYS}
    lv.update({k: min(v, VIEW) for k, v in d.items()})
    return lv


def set_channel(repo, chosen, name="tg"):
    d = {k: min(_cap(k, v), VIEW) for k, v in (chosen or {}).items() if k in LABEL}
    d = {k: v for k, v in d.items() if v < VIEW}
    repo.set_setting("%s_field_perms" % name, json.dumps(d, sort_keys=True) if d else "")


def wider(actor, new_levels):
    """الحقول اللي الحساب الجديد بيشوفها/بيعدّلها أكثر من «actor» (مدير مستخدمين مش مدير نظام)."""
    mine = levels(actor)
    if mine is None or new_levels is None:
        return [] if mine is None else list(KEYS)
    return [k for k in KEYS if new_levels.get(k, EDIT) > mine.get(k, EDIT)]


def summary(lv):
    """«ما بيشوف: ... · مقنّع: ...» للملخّص بنافذة المستخدم."""
    from .i18n import T
    if lv is None:
        return ""
    hid = [T(LABEL[k]) for k in KEYS if lv.get(k) == HIDDEN]
    msk = [T(LABEL[k]) for k in KEYS if lv.get(k) == MASK]
    parts = []
    if hid:
        parts.append(T("لا يطّلع على:") + " " + T("، ").join(hid))
    if msk:
        parts.append(T("مقنّع:") + " " + T("، ").join(msk))
    return "  ·  ".join(parts)
