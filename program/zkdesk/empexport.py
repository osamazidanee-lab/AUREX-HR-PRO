# -*- coding: utf-8 -*-
"""100.39.1 — تصدير ملف الموظف الكامل (PDF / طباعة / صورة).

منطق بحت بلا واجهة: تعريف الأقسام والحقول، جمع بيانات موظف واحد من القاعدة، الإعدادات والقوالب المحفوظة لكل مستخدم.
الرسم والنافذة في gui/empexport.py.

الصلاحيات: الحقول الحساسة (الهوية، الهاتف، البريد، العنوان، الحسابات) ما بتنجمع أصلاً بدون employees.sensitive،
وقسم الرواتب ما بينجمع بدون employees.salary — مهما كان مفعّل بالقالب."""
import json
from datetime import date, timedelta

from . import attendance as A
from . import fieldperms as FP

# ------------------------------------------------------------------ الأقسام والحقول
# (مفتاح الحقل، العنوان، مفعّل افتراضياً، حساس)
PERSONAL = (("name_ar", "الاسم الكامل", 1, 0), ("name_en", "الاسم بالإنجليزي", 1, 0), ("nickname", "اسم الشهرة", 0, 0), ("mother_name", "اسم الأم", 0, 0),
            ("national_id", "رقم الهوية", 1, 1), ("passport_no", "رقم جواز السفر", 0, 1), ("birth_date", "تاريخ الميلاد", 1, 0), ("age", "العمر", 1, 0),
            ("birth_place", "مكان الميلاد", 0, 0), ("gender", "الجنس", 1, 0), ("nationality", "الجنسية", 1, 0), ("religion", "الديانة", 0, 0),
            ("blood_type", "فصيلة الدم", 0, 0), ("marital_status", "الحالة الاجتماعية", 1, 0), ("kids_count", "عدد الأبناء", 1, 0),
            ("dependents_count", "عدد المعالين", 0, 0), ("education", "المؤهل العلمي", 1, 0), ("major", "التخصص", 1, 0),
            ("phone", "الجوال", 1, 1), ("phone2", "هاتف إضافي", 0, 1), ("whatsapp", "واتساب", 0, 1), ("email", "البريد", 1, 1),
            ("governorate", "المحافظة", 1, 0), ("region", "المنطقة", 0, 0), ("address", "العنوان", 1, 1),
            ("emergency_name", "جهة الطوارئ", 1, 0), ("emergency_relation", "صلة القرابة", 0, 0), ("emergency_phone", "هاتف الطوارئ", 1, 1))
JOB = (("code", "الرقم الوظيفي", 1, 0), ("device_uid", "رقم البصمة", 1, 0), ("card_no", "رقم البطاقة", 0, 0), ("dept", "القسم", 1, 0),
       ("job_title", "المسمى الوظيفي", 1, 0), ("grade", "الدرجة", 1, 0), ("manager_name", "المدير المباشر", 1, 0), ("hire_date", "تاريخ التعيين", 1, 0),
       ("service", "مدة الخدمة", 1, 0), ("appoint_type", "نوع التعيين", 1, 0), ("job_category", "التصنيف الوظيفي", 0, 0), ("cost_center", "مركز التكلفة", 0, 0),
       ("work_location", "مكان العمل", 0, 0), ("shift", "الوردية", 1, 0), ("rest_days", "أيام الراحة", 1, 0), ("confirm_date", "تاريخ التثبيت", 0, 0),
       ("probation_end", "نهاية التجربة", 0, 0), ("contract_end", "نهاية العقد", 1, 0), ("last_promotion", "آخر ترقية", 0, 0), ("next_review", "التقييم القادم", 0, 0),
       ("insurance_no", "رقم التأمين", 0, 1), ("permit_no", "تصريح العمل", 0, 0), ("permit_exp", "انتهاء التصريح", 0, 0), ("iqama_exp", "انتهاء الهوية / الإقامة", 0, 0),
       ("passport_exp", "انتهاء الجواز", 0, 0), ("medical_exp", "انتهاء الفحص الطبي", 0, 0), ("prev_job", "المهنة السابقة", 0, 0),
       ("prev_employer", "جهة العمل السابقة", 0, 0), ("skills", "المهارات", 0, 0), ("languages", "اللغات", 0, 0), ("custody_note", "العهد", 0, 0), ("status", "الحالة", 1, 0))
SALARY = (("salary_type", "نوع الراتب", 1, 0), ("base", "الراتب الأساسي / أجر الساعة", 1, 0), ("allowances", "البدلات", 1, 0), ("ot_rate", "أجر ساعة الإضافي", 0, 0),
          ("m_ot", "العمل الإضافي", 1, 0), ("m_bonus", "المكافآت", 0, 0), ("m_deduct", "الخصومات", 1, 0), ("m_inst", "قسط السلف", 1, 0),
          ("m_remaining", "باقي السلف", 1, 0), ("m_net", "صافي آخر راتب", 1, 0), ("bank_name", "البنك", 1, 0), ("bank_account", "رقم الحساب", 1, 1),
          ("bank_iban", "الآيبان", 0, 1), ("_table", "جدول السلف", 0, 0))
LEAVES = (("ent", "الرصيد السنوي", 1, 0), ("used", "المأخوذ", 1, 0), ("left", "المتبقي", 1, 0), ("sick", "إجازات مرضية", 1, 0), ("last", "آخر إجازة", 1, 0),
          ("pending", "طلبات معلقة", 1, 0), ("_table", "جدول الإجازات", 0, 0))
ATT_SUM = (("present", "أيام حضور", 1, 0), ("late", "تأخير", 1, 0), ("absent", "غياب", 1, 0), ("ot", "ساعات إضافية", 1, 0), ("hours", "إجمالي الساعات", 1, 0),
           ("leave", "إجازات", 0, 0))
ATT_LOG = (("date", "التاريخ", 1, 0), ("day", "اليوم", 1, 0), ("in", "دخول", 1, 0), ("out", "خروج", 1, 0), ("hours", "الساعات", 1, 0), ("late", "تأخير", 0, 0),
           ("ot", "إضافي", 0, 0), ("device", "الجهاز", 0, 0), ("status", "الحالة", 1, 0))
ERRANDS = (("date", "التاريخ", 1, 0), ("kind", "النوع", 1, 0), ("out", "من", 1, 0), ("back", "إلى", 1, 0), ("reason", "السبب", 1, 0), ("status", "الحالة", 0, 0))
WARNINGS = (("date", "التاريخ", 1, 0), ("title", "العنوان", 1, 0), ("detail", "التفاصيل", 1, 0), ("state", "الحالة", 1, 0))
REVIEWS = (("date", "التاريخ", 1, 0), ("title", "التقييم", 1, 0), ("detail", "الملاحظات", 1, 0), ("state", "النتيجة", 1, 0))
DOCS = (("files", "الملفات المرفقة", 1, 0), ("contracts", "العقود", 1, 0))
SIGS = (("s_emp", "توقيع الموظف", 1, 0), ("s_mgr", "المدير المباشر", 1, 0), ("s_hr", "الموارد البشرية", 1, 0), ("s_gm", "المدير العام", 0, 0))

# (المفتاح، العنوان، الأيقونة، النوع، الحقول، الصلاحية، مفعّل افتراضياً)
SECTIONS = (("personal", "البيانات الشخصية", "users", "kv", PERSONAL, "", 1),
            ("job", "البيانات الوظيفية", "brief", "kv", JOB, "", 1),
            ("salary", "الرواتب والمستحقات", "wallet", "kv", SALARY, "employees.salary", 1),
            ("leaves", "الإجازات", "leave", "kv", LEAVES, "", 1),
            ("att_sum", "ملخص الدوام", "chart", "tiles", ATT_SUM, "", 1),
            ("att_log", "سجل الدوام التفصيلي", "timer", "table", ATT_LOG, "", 1),
            ("errands", "الأذونات والمهام", "door", "table", ERRANDS, "", 1),
            ("warnings", "الإنذارات والمخالفات", "alert", "table", WARNINGS, "", 0),
            ("reviews", "تقييم الأداء", "star", "table", REVIEWS, "", 0),
            ("docs", "المستندات المرفقة", "folder", "docs", DOCS, "", 1),
            ("sigs", "خانات التوقيع", "edit", "sigs", SIGS, "", 1))
SEC = {s[0]: s for s in SECTIONS}
MONEY = {"salary": ("base", "allowances", "ot_rate", "m_ot", "m_bonus", "m_deduct", "m_inst", "m_remaining", "m_net")}
MASK = {"national_id", "passport_no", "bank_account", "bank_iban", "insurance_no"}

RANGES = (("30", "آخر 30 يوماً"), ("month", "الشهر الحالي"), ("prev", "الشهر السابق"), ("90", "آخر 3 أشهر"), ("year", "هذه السنة"), ("custom", "فترة مخصّصة"))

OPTS = dict(fmt="pdf", range="30", a="", b="", mask_ids=1, hide_money=0, watermark=1, password=0, photo=1, qr=1, stamp=1, color=1, paper="A4", orient="portrait", lang="ar")


def default_cfg():
    return dict(OPTS, preset="full", order=[s[0] for s in SECTIONS], on={s[0]: bool(s[6]) for s in SECTIONS},
                fields={s[0]: {f[0]: bool(f[2]) for f in s[4]} for s in SECTIONS})


def _preset(on, fields=None, **opt):
    c = default_cfg(); c["on"] = {k: k in on for k in c["on"]}
    for sec, fs in (fields or {}).items():
        c["fields"][sec] = {k: k in fs for k in c["fields"][sec]}
    c.update(opt); return c


# القوالب الجاهزة
PRESETS = (("full", "الملف الكامل"), ("bank", "للبنك"), ("employee", "للموظف"), ("attendance", "دوام فقط"))


def preset(key):
    if key == "bank":
        return _preset(("personal", "job", "salary", "sigs"),
                       {"personal": ("name_ar", "name_en", "national_id", "birth_date", "nationality", "phone", "address"),
                        "job": ("code", "dept", "job_title", "hire_date", "service", "appoint_type", "status"),
                        "salary": ("salary_type", "base", "allowances", "m_net", "bank_name", "bank_account", "bank_iban"),
                        "sigs": ("s_hr", "s_gm")}, preset="bank", mask_ids=0, qr=1, stamp=1)
    if key == "employee":
        return _preset(("personal", "job", "salary", "leaves", "att_sum", "att_log", "errands", "sigs"),
                       {"sigs": ("s_emp", "s_hr")}, preset="employee", mask_ids=1)
    if key == "attendance":
        return _preset(("att_sum", "att_log", "errands", "sigs"), {"sigs": ("s_emp", "s_mgr")}, preset="attendance")
    return default_cfg()


def merge(cfg):
    """إعدادات محفوظة من نسخة أقدم: نكمّل أي قسم/حقل/خيار جديد بقيمته الافتراضية ونسقط المجهول."""
    base = default_cfg()
    if not isinstance(cfg, dict):
        return base
    for k in OPTS:
        if k in cfg:
            base[k] = cfg[k]
    base["preset"] = cfg.get("preset", "full")
    order = [k for k in (cfg.get("order") or []) if k in SEC]
    base["order"] = order + [k for k in base["order"] if k not in order]
    for k in SEC:
        if isinstance(cfg.get("on"), dict) and k in cfg["on"]:
            base["on"][k] = bool(cfg["on"][k])
        fs = (cfg.get("fields") or {}).get(k)
        if isinstance(fs, dict):
            for f in base["fields"][k]:
                if f in fs:
                    base["fields"][k][f] = bool(fs[f])
    return base


# ------------------------------------------------------------------ الحفظ لكل مستخدم
def _key(user, what):
    return "empexp.%s.%s" % (what, (user or "_").strip().lower()[:60])


def load_cfg(repo, user):
    try:
        return merge(json.loads(repo.setting(_key(user, "cfg"), "") or "{}"))
    except (ValueError, TypeError):
        return default_cfg()


def save_cfg(repo, user, cfg):
    repo.set_setting(_key(user, "cfg"), json.dumps(cfg, ensure_ascii=False))


def user_templates(repo, user):
    try:
        d = json.loads(repo.setting(_key(user, "tpl"), "") or "{}")
        return {str(k): merge(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except (ValueError, TypeError):
        return {}


def save_template(repo, user, name, cfg):
    name = (name or "").strip()[:40]
    if not name:
        raise ValueError("اسم القالب مطلوب")
    d = user_templates(repo, user); d[name] = dict(cfg, preset="u:" + name)
    repo.set_setting(_key(user, "tpl"), json.dumps(d, ensure_ascii=False))


def delete_template(repo, user, name):
    d = user_templates(repo, user); d.pop(name, None)
    repo.set_setting(_key(user, "tpl"), json.dumps(d, ensure_ascii=False))


# ------------------------------------------------------------------ الفترة
def period(cfg, today=None):
    t = today or date.today(); r = cfg.get("range", "30")
    if r == "month":
        return t.replace(day=1), t
    if r == "prev":
        b = t.replace(day=1) - timedelta(days=1); return b.replace(day=1), b
    if r == "90":
        return t - timedelta(days=89), t
    if r == "year":
        return t.replace(month=1, day=1), t
    if r == "custom":
        try:
            a, b = date.fromisoformat(cfg.get("a") or ""), date.fromisoformat(cfg.get("b") or "")
            return (a, b) if a <= b else (b, a)
        except ValueError:
            pass
    return t - timedelta(days=29), t


# ------------------------------------------------------------------ أدوات صغيرة
def mask(v):
    s = str(v or "")
    return ("•" * 5 + s[-4:]) if len(s) > 4 else ("•" * len(s))


def _num(v):
    try:
        f = float(v or 0)
    except (TypeError, ValueError):
        return 0.0
    return f


def money(v, cur="₪"):
    f = _num(v)
    return ("%s %s" % ("{:,.2f}".format(f).rstrip("0").rstrip("."), cur)).strip()


def _service(hire, today=None):
    try:
        h = date.fromisoformat(str(hire)[:10])
    except ValueError:
        return ""
    t = today or date.today(); m = (t.year - h.year) * 12 + t.month - h.month - (1 if t.day < h.day else 0)
    if m < 0:
        return ""
    y, m = divmod(m, 12)
    parts = (["%d سنة" % y if y == 1 or y > 10 else "%d سنوات" % y] if y else []) + (["%d أشهر" % m if 2 < m < 11 else "%d شهر" % m] if m else [])
    return " و ".join(parts) or "أقل من شهر"


def _age(bd, today=None):
    try:
        b = date.fromisoformat(str(bd)[:10])
    except ValueError:
        return ""
    t = today or date.today(); n = t.year - b.year - ((t.month, t.day) < (b.month, b.day))
    return "%d سنة" % n if 0 < n < 120 else ""


DAYS = ("الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")
ERR_ST = {"pending": "بانتظار الموافقة", "approved": "موافق عليه", "out": "خارج الآن", "done": "منتهٍ", "rejected": "مرفوض", "cancelled": "ملغى"}
LV_ST = {"approved": "معتمدة", "pending": "معلقة", "rejected": "مرفوضة"}


# 100.41.0: مفتاح حقل بالملف ← حقل الصلاحيات (fieldperms). اللي مش هون بيتبع عمود الموظف نفسه (phone، national_id...)
KV_FIELD = {"base": "base_salary", "salary_type": "base_salary", "allowances": "allowances", "ot_rate": "ot_pay", "m_ot": "ot_pay", "m_bonus": "bonuses",
            "m_deduct": "deductions", "m_inst": "loans", "m_remaining": "loans", "m_net": "net_pay", "bank_name": "bank", "bank_account": "bank", "bank_iban": "bank",
            "age": "birth_date"}


def levels_for(repo, can):
    """درجات الحقول لهالتصدير: درجات الجلسة، وإلا الافتراضي من صلاحيات المستدعي (نفس السلوك القديم)."""
    lv = getattr(repo, "fields", None)
    if isinstance(lv, dict):
        return lv
    try:
        d = FP.defaults(can)
    except Exception:
        return None
    return None if all(d[k] >= FP.VIEW for k in FP.KEYS) else d


def apply_levels(out, lv):
    """المخفي بينشال من الملف (حتى عنوانه)، والمقنّع بيصير ••••."""
    if lv is None:
        return out
    for sec, d in out.items():
        kv = d.get("kv") if isinstance(d, dict) else None
        if not isinstance(kv, dict):
            continue
        hidden = set()
        for k in list(kv):
            f = KV_FIELD.get(k) or FP.COL.get(k)
            if not f:
                continue
            lvl = FP.level(lv, f)
            if lvl == FP.HIDDEN:
                kv.pop(k); hidden.add(k)
            elif lvl == FP.MASK and kv[k] not in ("", None):
                kv[k] = FP.MASKED
        d["_hidden"] = hidden
        if sec == "salary" and d.get("table"):
            lvl = FP.level(lv, "loans")
            if lvl == FP.HIDDEN:
                d.pop("table")
            elif lvl == FP.MASK:
                h, rows = d["table"]; d["table"] = (h, [[r[0], FP.MASKED, FP.MASKED] + list(r[3:]) for r in rows])
    return out


def allowed(can, sec):
    perm = SEC[sec][5]
    return not perm or bool(can(perm))


def field_list(sec, can):
    """حقول القسم المسموحة للمستخدم (الحساسة بتختفي بدون employees.sensitive)."""
    sens = bool(can("employees.sensitive"))
    return [f for f in SEC[sec][4] if sens or not f[3]]


# ------------------------------------------------------------------ جمع البيانات
def collect(repo, emp, a, b, can, today=None):
    """كل بيانات موظف واحد للفترة [a, b]. يرجع {"emp": ..., "sections": {key: {...}}}؛ الأقسام الممنوعة ما بتنجمع."""
    today = today or date.today()
    cur = repo.setting("currency_symbol", "₪") or "₪"
    e = dict(emp)
    sens = bool(can("employees.sensitive"))
    depts = {d["id"]: d["name_ar"] for d in repo.departments()}
    shifts = {s["id"]: s for s in repo.shifts()}
    sh = shifts.get(e.get("shift_id")) or next((s for s in shifts.values() if s.get("active")), None) or {}
    g = lambda k: "" if e.get(k) is None else str(e.get(k)).strip()
    out = {}

    pv = {k: g(k) for k, *_ in PERSONAL}
    pv["name_ar"] = g("name_ar") or g("name"); pv["age"] = _age(g("birth_date"), today)
    for k in ("kids_count", "dependents_count"):
        pv[k] = str(int(_num(pv[k]))) if pv[k] not in ("", "0") else pv[k]
    out["personal"] = {"kv": pv}

    rest = [DAYS[int(x)] for x in g("rest_days").split(",") if x.strip().isdigit() and 0 <= int(x) < 7]
    jv = {k: g(k) for k, *_ in JOB}
    jv.update(dept=depts.get(e.get("dept_id"), ""), service=_service(g("hire_date"), today), rest_days="، ".join(rest),
              shift=("%s ‎%s – %s‎" % (sh.get("name", ""), sh.get("start_t", ""), sh.get("end_t", ""))).strip() if sh else "",
              status="على رأس عمله" if e.get("active", 1) else "معطّل", device_uid=g("device_uid") if g("device_uid") not in ("", "0") else "")
    out["job"] = {"kv": jv}

    if allowed(can, "salary"):
        monthly = e.get("salary_type") == "monthly"
        sv = {"salary_type": "شهري" if monthly else "بالساعة",
              "base": money(e.get("base_salary"), cur) if monthly else money(e.get("hourly_rate"), cur) + " / س",
              "allowances": money(e.get("allowances"), cur), "ot_rate": money(e.get("ot_rate"), cur) if _num(e.get("ot_rate")) else "",
              "bank_name": g("bank_name"), "bank_account": g("bank_account") if sens else "", "bank_iban": g("bank_iban") if sens else ""}
        month = b.strftime("%Y-%m")
        try:
            from . import summary
            cd = summary.employee_card(repo, e["id"], month, today) or {}
        except Exception:
            cd = {}
        if cd:
            sv.update(m_ot=money(cd.get("ot_pay"), cur), m_bonus=money(cd.get("bonus"), cur),
                      m_deduct=money(_num(cd.get("deduct_other")), cur), m_inst=money(cd.get("loan_installment"), cur),
                      m_remaining=money(cd.get("loan_remaining"), cur), m_net=money(cd.get("net"), cur))
        loans = [l for l in repo.loans(e["id"]) if l["emp_id"] == e["id"]]
        out["salary"] = {"kv": sv, "month": month,
                         "table": (["البداية", "المبلغ", "القسط", "ملاحظة", "الحالة"],
                                   [[l["start_month"], money(l["amount"], cur), money(l["installment"], cur), l.get("note") or "",
                                     "موقوفة" if l.get("stopped") else "سارية"] for l in loans])}

    ent, used, left = repo.annual_balance(e["id"], b.year)
    lvs = [l for l in repo.leaves(e["id"]) if l["emp_id"] == e["id"]]
    appr = [l for l in lvs if l["status"] == "approved"]
    sick = sum(int(_num(l["days"])) for l in appr if l["kind"] == "sick" and str(l["start_d"])[:4] == str(b.year))
    last = max(appr, key=lambda l: l["start_d"]) if appr else None
    kinds = getattr(repo, "LEAVE_KINDS", {})
    out["leaves"] = {"kv": {"ent": "%g يوم" % _num(ent), "used": "%g يوم" % _num(used), "left": "%g يوم" % _num(left), "sick": "%d يوم" % sick,
                            "last": ("%s → %s" % (last["start_d"], last["end_d"])) if last else "—",
                            "pending": str(sum(1 for l in lvs if l["status"] == "pending")) or "0"},
                     "table": (["النوع", "من", "إلى", "الأيام", "الحالة"],
                               [[kinds.get(l["kind"], (l["kind"],))[0], l["start_d"], l["end_d"], str(l["days"]), LV_ST.get(l["status"], l["status"])]
                                for l in sorted(lvs, key=lambda l: l["start_d"], reverse=True) if str(l["end_d"]) >= a.isoformat() and str(l["start_d"]) <= b.isoformat()])}

    rows, st = [], {}
    try:
        c = A.range_ctx(repo, a, b, e)
        devs = {d["id"]: d["name"] for d in repo.devices()}
        mine = [p for p in repo.punches(c["p_from"], c["p_to"]) if p["code"] == e["code"]]
        src = {}
        for p in mine:
            s = str(p.get("source") or "")
            src.setdefault(str(p["ts"])[:10], "يدوي" if s == "manual" else ("جوال" if s.startswith("mobile") else devs.get(p.get("device_id"), "")))
        rows, st = A.ctx_rows(c, e, [p["ts"] for p in mine], a, b, today)
    except Exception:
        src = {}
    st = st or {}
    out["att_sum"] = {"tiles": [("present", "%d/%d" % (st.get("present", 0), st.get("work_days", 0)), "أيام حضور", "#0B1633"),
                                ("late", "%d" % st.get("late_days", 0), "تأخير · %d د" % st.get("late_min", 0), "#B45309"),
                                ("absent", "%d" % st.get("absent", 0), "غياب", "#B91C1C"),
                                ("ot", "%g" % round(_num(st.get("ot")), 2), "ساعات إضافية", "#1D4ED8"),
                                ("hours", "%g" % round(_num(st.get("hours")), 2), "إجمالي الساعات", "#0B1633"),
                                ("leave", "%d" % (st.get("leave_days", 0) + st.get("unpaid_days", 0)), "إجازات", "#0F766E")]}
    log = []
    for r in rows:
        if r.get("kind") == "future":
            continue
        k = r.get("kind"); stx = r.get("status") or "—"
        tone = {"present": "ok", "late": "lt", "absent": "ab"}.get(k, "off")
        if k in ("present", "late") and r.get("ot"):
            stx, tone = stx + " + إضافي", "ex"
        log.append({"date": r["date"], "day": r.get("day", ""), "in": r.get("first") or "—", "out": (r.get("last") if r.get("last") != r.get("first") else "") or "—",
                    "hours": ("%.2f" % r["hours"]) if r.get("hours") else "—", "late": ("%d د" % r["late"]) if r.get("late") else "",
                    "ot": ("%g س" % r["ot"]) if r.get("ot") else "", "device": src.get(r["date"], "") if r.get("first") else "", "status": stx, "_tone": tone})
    log.reverse()                                          # الأحدث أولاً مثل التصميم
    out["att_log"] = {"rows": log}

    try:
        from .errands import KINDS
        ers = repo.db.q("SELECT * FROM errands WHERE emp_id=? AND day>=? AND day<=? ORDER BY day DESC, id DESC", (e["id"], a.isoformat(), b.isoformat()))
    except Exception:
        KINDS, ers = {}, []
    out["errands"] = {"rows": [{"date": r["day"], "kind": KINDS.get(r["kind"], r["kind"]), "out": str(r.get("out_ts") or "")[11:16] or str(r.get("expected") or "")[:5],
                                "back": str(r.get("back_ts") or "")[11:16], "reason": " — ".join(x for x in (r.get("place") or "", r.get("note") or "") if x),
                                "status": ERR_ST.get(r.get("status"), r.get("status") or "")} for r in ers]}
    for sec, tbl in (("warnings", "hr_warnings"), ("reviews", "hr_reviews")):
        try:
            rs = repo.db.q("SELECT * FROM %s WHERE emp_id=? ORDER BY day DESC, id DESC" % tbl, (e["id"],))
        except Exception:
            rs = []
        out[sec] = {"rows": [{"date": r["day"], "title": r["title"], "detail": r.get("detail") or "", "state": r.get("state") or ""} for r in rs]}
    try:
        files = repo.db.q("SELECT id, name, size, created FROM hr_files WHERE emp_id=? ORDER BY id DESC", (e["id"],))
    except Exception:
        files = []
    try:
        cons = repo.db.q("SELECT no, kind, start_d, end_d FROM contracts WHERE emp_id=? ORDER BY id DESC", (e["id"],))
    except Exception:
        cons = []
    out["docs"] = {"files": [(f["name"], int(f.get("size") or 0), str(f.get("created") or "")[:10]) for f in files],
                   "contracts": [("عقد %s %s" % (c.get("kind") or "", c.get("no") or "")).strip() + ((" · %s → %s" % (c["start_d"], c["end_d"])) if c.get("start_d") else "")
                                 for c in cons]}
    out["sigs"] = {}
    meta = {"code": g("code"), "name": pv["name_ar"], "name_en": g("name_en"), "dept": jv["dept"], "job": g("job_title"), "status": jv["status"],
            "active": bool(e.get("active", 1)), "photo": g("photo_b64"), "branch": g("work_location"), "a": a, "b": b, "cur": cur}
    return {"emp": meta, "sections": apply_levels(out, levels_for(repo, can))}


def visible(cfg, sec, can):
    """القسم بيطلع بالملف؟ (مفعّل + مسموح + فيه حقل واحد مفعّل على الأقل)."""
    if sec not in SEC or not cfg["on"].get(sec) or not allowed(can, sec):
        return False
    return any(cfg["fields"][sec].get(f[0]) for f in field_list(sec, can))


def counts(cfg, sec, can):
    fl = field_list(sec, can)
    return sum(1 for f in fl if cfg["fields"][sec].get(f[0])), len(fl)


def file_no(meta, today=None):
    t = today or date.today()
    return "EMP-%s-%s" % (meta.get("code") or "0", t.strftime("%m%d"))


def verify_payload(meta, cfg, issued, by=""):
    """نص رمز QR: رقم الملف والموظف وتاريخ الإصدار ومين أصدره + بصمة قصيرة للتحقق من إن الملف ما انعدّل."""
    import hashlib
    base = "|".join(str(x) for x in ("AUREX-HR", file_no(meta, issued.date() if hasattr(issued, "date") else issued), meta.get("code"), meta.get("name"),
                                         issued.strftime("%Y-%m-%d %H:%M") if hasattr(issued, "strftime") else issued, by,
                                         ",".join(k for k in cfg["order"] if cfg["on"].get(k))))
    return base + "|" + hashlib.sha256(base.encode("utf-8")).hexdigest()[:12].upper()
