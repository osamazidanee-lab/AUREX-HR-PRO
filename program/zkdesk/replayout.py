"""100.41.0 — إعدادات «التقارير»: لكل تقرير رئيسي الأعمدة الظاهرة وترتيبها وعرضها، سطر المجموع، مين بيشوفه،
والإرسال التلقائي كـ PDF على تيليجرام.

التخزين بإعدادين JSON (جدول meta، نفس SQLite وSQL Server):
  rep_layout = {المفتاح: {"cols": [[العمود، ظاهر 0/1، العرض s|n|w], ...], "total": 0/1, "roles": [الأدوار]}}
  rep_sched  = {المفتاح: {"on": 0/1, "freq": daily|weekly|monthly, "time": "HH:MM", "wday": 0..6, "mday": 1..28}}
بلا إعداد لتقرير = شكله الأصلي بالضبط (كل الأعمدة بترتيبها، والمجموع زي ما كان).

البريد الإلكتروني: ما في بالبرنامج مرسِل بريد (SMTP) — فالإرسال التلقائي على تيليجرام بس."""
import html as _html
import json
from datetime import date, datetime, timedelta

WIDTHS = (("s", "ضيّق"), ("n", "عادي"), ("w", "عريض"))
WIDTH_K = {"s": 0.7, "n": 1.0, "w": 1.6}
GROUP_COL = {"الدوام": "#1D4ED8", "مالي": "#B45309", "الموارد": "#047857"}
EMAIL_SUPPORTED = False            # ما في مرسِل بريد بالكود

# (المفتاح، العنوان، المجموعة، بادئات اسم ملف التصدير، القسم، يخفي الصفحة؟، الأعمدة، المجموع افتراضياً، إرسال تلقائي؟)
REPORTS = (
    ("attendance", "الحضور الشهري", "الدوام", ("attendance_", "تقرير الحضور"), "reports", True,
     ("الرقم", "الموظف", "أيام الحضور", "الغياب", "أيام التأخير", "دقائق التأخير", "الساعات", "الإضافي", "إجازات", "بصمات ناقصة"), False, True),
    ("discipline", "الانضباط الشهري", "الدوام", ("discipline_", "الانضباط الشهري"), "discipline", True,
     ("الترتيب", "الموظف", "الرقم", "الدرجة", "التقدير", "أيام الدوام", "حضور", "غياب", "ناقصة", "تأخير (أيام)", "دقائق التأخير", "خروج مبكر (أيام)"), False, False),
    ("overtime", "الإضافي", "الدوام", ("overtime_", "اعتماد الإضافي"), "overtime", False,
     ("الموظف", "اليوم", "إضافي البصمة", "الساعات المطلوبة", "المعتمد", "الحالة", "ملاحظة"), False, False),
    ("payroll", "كشف الرواتب", "مالي", ("payroll_", "كشف الرواتب"), "payroll", True,
     ("الرقم", "الموظف", "النوع", "الساعات", "غياب+بدون راتب", "إضافي آلي (س)", "الأساسي", "أجر الإضافي", "إضافي يدوي", "بدلات", "مكافآت",
      "خصم الغياب", "خصومات", "قسط السلفة", "تأمين", "ضريبة", "الصافي"), True, True),
    ("loans", "السلف والأقساط", "مالي", ("loans", "السلف والقروض"), "loans", False,
     ("الموظف", "المبلغ", "القسط", "أول شهر", "المسدّد", "المتبقي", "الحالة", "ملاحظة"), False, True),
    ("adjust", "المكافآت والخصومات", "مالي", ("adjust_", "المكافآت والخصومات"), "adjust", False,
     ("الموظف", "الشهر", "النوع", "الساعات", "سعر الساعة", "المبلغ", "ملاحظة"), False, False),
    ("ledger", "كشف حساب الموظفين", "مالي", ("ledger_", "كشف حساب الموظفين"), "ledger", True,
     ("الرقم", "الموظف", "القسم", "إجمالي المدين", "إجمالي الدائن", "الرصيد"), False, False),
    ("leaves", "الإجازات", "الموارد", ("leaves", "الإجازات"), "leaves", False,
     ("الموظف", "النوع", "من", "إلى", "الأيام", "الحالة", "ملاحظة"), False, False),
    ("employees", "قائمة الموظفين", "الموارد", ("employees", "قائمة الموظفين"), "employees", False,
     ("الرقم", "الاسم", "رقم البصمة", "التحقق", "القسم", "المسمى", "الوردية", "الهاتف", "الراتب", "الحالة"), False, False),
)
BY_KEY = {r[0]: r for r in REPORTS}
# أسماء أعمدة كشف الرواتب PDF (payroll_html) ← أسماء الكشف على الشاشة
ALIASES = {"إضافي (س)": "إضافي آلي (س)", "غياب": "غياب+بدون راتب", "قسط سلفة": "قسط السلفة"}
ROLE_SCOPED = "scoped"             # «مدير القسم (قسمه بس)» = أي مستخدم محصور بقسم
_USER = [None]
_MEMO = {}


def roles():
    """[(المفتاح، الاسم)] للأدوار اللي ممكن تشوف تقرير."""
    from . import perms
    out = [(k, v[0]) for k, v in perms.ROLES.items() if k != "custom"]
    return out + [(ROLE_SCOPED, "مدير القسم (قسمه فقط)")]


def set_user(user):
    _USER[0] = user


def _load(repo, key):
    raw = repo.setting(key, "") or ""
    m = _MEMO.get(key)
    if m is not None and m[0] == raw:
        return m[1]
    try:
        v = json.loads(raw or "{}")
    except ValueError:
        v = {}
    v = v if isinstance(v, dict) else {}
    _MEMO[key] = (raw, v)
    return v


def layouts(repo):
    return _load(repo, "rep_layout")


def schedules(repo):
    return _load(repo, "rep_sched")


def layout(repo, key):
    """شكل تقرير كامل (مع الافتراضات): {"cols": [[h, show, w]], "total": bool, "roles": [...]}."""
    r = BY_KEY[key]
    got = layouts(repo).get(key) or {}
    cols, seen = [], set()
    for c in got.get("cols") or ():
        if isinstance(c, (list, tuple)) and len(c) >= 1 and c[0] in r[6] and c[0] not in seen:
            cols.append([c[0], 1 if (len(c) < 2 or c[1]) else 0, c[2] if len(c) > 2 and c[2] in WIDTH_K else "n"]); seen.add(c[0])
    cols += [[h, 1, "n"] for h in r[6] if h not in seen]            # عمود جديد بالبرنامج بعد الحفظ: ظاهر بآخر الترتيب
    rl = [x for x in (got.get("roles") or []) if isinstance(x, str)]
    return {"cols": cols, "total": bool(got.get("total", r[7])), "roles": rl}


def save_layouts(repo, data, by=""):
    """data: {المفتاح: layout}. بيحفظ بس اللي اختلف عن الافتراضي (أخف وأوضح)."""
    out = {}
    for key, lay in (data or {}).items():
        if key not in BY_KEY:
            continue
        r = BY_KEY[key]
        cols = [[c[0], 1 if c[1] else 0, c[2] if c[2] in WIDTH_K else "n"] for c in lay.get("cols") or () if c and c[0] in r[6]]
        default = [[h, 1, "n"] for h in r[6]]
        item = {}
        if cols and cols != default:
            item["cols"] = cols
        if bool(lay.get("total", r[7])) != r[7]:
            item["total"] = 1 if lay.get("total") else 0
        rl = sorted({x for x in lay.get("roles") or () if x and x != "admin"})
        if rl:
            item["roles"] = rl
        if item:
            out[key] = item
    repo.set_setting("rep_layout", json.dumps(out, ensure_ascii=False))
    repo.audit(by or "system", "تعديل إعدادات التقارير (الأعمدة والصلاحيات)")


def save_schedules(repo, data, by=""):
    out = {}
    for key, s in (data or {}).items():
        if key not in BY_KEY or not BY_KEY[key][8] or not isinstance(s, dict):
            continue
        out[key] = {"on": 1 if s.get("on") else 0, "freq": s.get("freq") if s.get("freq") in ("daily", "weekly", "monthly") else "monthly",
                    "time": str(s.get("time") or "10:00")[:5], "wday": int(s.get("wday") or 0) % 7, "mday": min(28, max(1, int(s.get("mday") or 1)))}
    repo.set_setting("rep_sched", json.dumps(out, ensure_ascii=False))
    repo.audit(by or "system", "تعديل الإرسال التلقائي للتقارير")


# ------------------------------------------------------------------ مين بيشوف
def allowed(repo, key, user=None):
    user = user if user is not None else _USER[0]
    if key not in BY_KEY or user is None:
        return True
    rl = layout(repo, key)["roles"]
    if not rl:
        return True
    if user.get("role") == "admin" or str(user.get("perms", "")).strip() == "*":
        return True
    if user.get("role") in rl:
        return True
    return ROLE_SCOPED in rl and bool(str(user.get("dept_scope") or "").strip())


def section_ok(repo, section, user=None):
    """صفحة تقرير بحت (كشف الرواتب، الحضور، كشف الحساب، الانضباط) بتختفي عن اللي ممنوع يشوفه."""
    for r in REPORTS:
        if r[4] == section and r[5] and not allowed(repo, r[0], user):
            return False
    return True


def key_for(name="", title=""):
    for r in REPORTS:
        for p in r[3]:
            if (name and str(name).startswith(p)) or (title and str(title).startswith(p)):
                return r[0]
    return None


# ------------------------------------------------------------------ تطبيق الشكل على جدول
def _canon(h):
    from .i18n import T
    h = str(h)
    return ALIASES.get(h, h), h, T(h)


def _is_total(row):
    return bool(row) and any(str(c).strip() in ("الإجمالي", "المجموع", "Total") or "الإجمالي" in str(c) for c in list(row)[:3])


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        s = str(v).replace(",", "").strip()
        return float(s) if s and s.lstrip("-").replace(".", "", 1).isdigit() else None
    except ValueError:
        return None


def apply(repo, key, headers, rows):
    """(الأعمدة، الصفوف، العروض) حسب شكل التقرير. عمود مش بالكتالوج بيضل ظاهر بآخر الجدول."""
    if key not in BY_KEY or not headers:
        return list(headers), [list(r) for r in rows], None
    lay = layout(repo, key)
    from .i18n import T
    idx = {}
    for i, h in enumerate(headers):
        for alt in _canon(h):
            idx.setdefault(alt, i)
        for c in BY_KEY[key][6]:                 # العنوان مترجم (وضع English)
            if T(c) == str(h):
                idx.setdefault(c, i)
    order, widths, used = [], [], set()
    for h, show, w in lay["cols"]:
        i = idx.get(h)
        if i is None or i in used:
            continue
        used.add(i)
        if show:
            order.append(i); widths.append(WIDTH_K.get(w, 1.0))
    for i in range(len(headers)):
        if i not in used:
            order.append(i); widths.append(1.0)
    if not order:                                # ما بنطلّع تقرير فاضي من الأعمدة
        order, widths = list(range(len(headers))), [1.0] * len(headers)
    body = [list(r) for r in rows]
    tot = body.pop() if body and _is_total(body[-1]) else None
    pick = lambda r: [r[i] if i < len(r) else "" for i in order]
    out = [pick(r) for r in body]
    nh = [headers[i] for i in order]
    if lay["total"] and out:
        if tot is not None:
            out.append(pick(tot))
        else:
            sums, lab = [], None
            for j in range(len(order)):
                vals = [_num(r[j]) for r in out]
                ok = all(v is not None for v in vals) and nh[j] not in ("الرقم", "الترتيب", "رقم البصمة", "الشهر", "أول شهر", "اليوم", "من", "إلى")
                sums.append(round(sum(vals), 2) if ok else None)
                if not ok and lab is None and nh[j] not in ("الرقم", "الترتيب"):
                    lab = j
            row = ["" if s is None else ("%.2f" % s if any(isinstance(r[j], str) and "." in r[j] for r in out[:5]) else (int(s) if float(s).is_integer() else s))
                   for j, s in enumerate(sums)]
            row[lab if lab is not None else 0] = "الإجمالي"
            out.append(row)
    tw = sum(widths) or 1.0
    return nh, out, [round(100.0 * w / tw, 1) for w in widths]


def apply_cols(repo, key, names):
    """لكشف الرواتب PDF (payroll_html): الأعمدة الظاهرة بالترتيب. names: أسماء أعمدة الكشف. يرجع فهارس."""
    if key not in BY_KEY:
        return list(range(len(names)))
    lay = layout(repo, key)
    pos = {}
    for i, n in enumerate(names):
        pos.setdefault(ALIASES.get(n, n), i)
    order, used = [], set()
    for h, show, _w in lay["cols"]:
        i = pos.get(h)
        if i is None:
            continue
        used.add(i)
        if show:
            order.append(i)
    order += [i for i in range(len(names)) if i not in used]
    return order or list(range(len(names)))


# ------------------------------------------------------------------ بيانات التقارير للإرسال التلقائي (بدون واجهة)
def _month_for(freq, today):
    if freq == "monthly":
        return (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    return today.strftime("%Y-%m")


def data(repo, key, month):
    """(العنوان، الأعمدة، الصفوف) لتقرير بشهر — نفس أعمدة الصفحة."""
    from . import attendance as A
    r = BY_KEY[key]
    if key == "attendance":
        res = A.month_all(repo, month)
        rows = [(x["emp"]["code"], x["emp"]["name"], x["s"]["present"], x["s"]["absent"], x["s"]["late_days"], x["s"]["late_min"], x["s"]["hours"], x["s"]["ot"],
                 x["s"]["leave_days"] + x["s"]["unpaid_days"], x["s"]["incomplete"]) for x in res]
        return "تقرير الحضور %s" % month, list(r[6]), rows
    if key == "payroll":
        res = A.month_all(repo, month)
        rows = [(x["emp"]["code"], x["emp"]["name"], "بالساعة" if x["emp"]["salary_type"] == "hourly" else "شهري", x["s"]["hours"], x["s"]["absent"] + x["s"]["unpaid_days"], x["s"]["ot"],
                 x["pay"]["gross"], x["pay"]["ot_pay"], x["pay"]["ot_manual"], x["pay"]["allow"], x["pay"]["bonus"], x["pay"]["deduct"],
                 round(x["pay"]["other_deduct"] + x["pay"].get("late_ded", 0), 2), x["pay"]["loan"], x["pay"]["ins"], x["pay"]["tax"], x["pay"]["net"]) for x in res]
        if rows:
            rows.append(("", "الإجمالي") + ("",) * 14 + (round(sum(z[-1] for z in rows), 2),))
        return "كشف الرواتب %s" % month, list(r[6]), rows
    if key == "loans":
        names = repo.employee_names(False); now = date.today().strftime("%Y-%m"); rows = []
        for l in repo.loans():
            paid = repo.loan_paid(l, now); left = max(0.0, l["amount"] - paid)
            rows.append((names.get(l["emp_id"], "؟"), "%.2f" % l["amount"], "%.2f" % l["installment"], l["start_month"], "%.2f" % paid, "%.2f" % left,
                         "موقوفة" if l["stopped"] else ("مسدّدة" if left <= 0 else "جارية"), l["note"]))
        return "السلف والقروض", list(r[6]), rows
    raise ValueError("التقرير لا يدعم الإرسال التلقائي")


# ------------------------------------------------------------------ الجدولة
def due(repo, now=None):
    now = now or datetime.now(); hm, today = now.strftime("%H:%M"), now.date().isoformat()
    out = []
    for key, s in schedules(repo).items():
        if key not in BY_KEY or not s.get("on"):
            continue
        if hm < str(s.get("time") or "10:00") or repo.setting("rep_last_" + key, "") == today:
            continue
        f = s.get("freq")
        if f == "weekly" and now.weekday() != int(s.get("wday") or 0):
            continue
        if f == "monthly" and now.day != int(s.get("mday") or 1):
            continue
        out.append(key)
    return out


def _channel_guard(repo, headers, rows, widths):
    """مراجعة أمنية 100.41.0: التقرير المجدول بيروح لمجموعة تيليجرام — نفس «حقول تقارير تيليجرام» (fieldperms.channel)
    اللي بتحكم رسائل البوت: العمود المخفي بينشال كله (والإجمالي معه)، والمقنّع بيصير ••••."""
    from . import fieldperms
    lv = fieldperms.channel(repo)
    if lv is None:
        return headers, rows, widths
    fl = [fieldperms.header_field(h) for h in headers]
    keep = [i for i, f in enumerate(fl) if not f or fieldperms.level(lv, f) >= fieldperms.MASK]
    h2, r2 = fieldperms.table(lv, list(headers), rows)
    if widths and len(widths) == len(headers):
        ws = [widths[i] for i in keep]; tw = sum(ws) or 1.0
        widths = [round(100.0 * x / tw, 1) for x in ws]
    else:
        widths = None
    return h2, r2, widths


def send_pdf(repo, key, render, opener=None, now=None, mark=True):
    """يبني التقرير PDF (بأعمدته المختارة) ويبعته لتيليجرام المدير. render(path, title, headers, rows, widths)."""
    import os
    import tempfile
    from . import tgreport
    c = tgreport.conf(repo)
    if not (c["token"] and c["chat"]):
        raise tgreport.SendError("أدخل توكن البوت ورقم المحادثة أولاً (من «الأجهزة ‹ إعدادات الأجهزة»)")
    now = now or datetime.now()
    s = schedules(repo).get(key) or {}
    month = _month_for(s.get("freq", "monthly"), now.date())
    title, h, rows = data(repo, key, month)
    h2, rows2, w = apply(repo, key, h, rows)
    h2, rows2, w = _channel_guard(repo, h2, rows2, w)
    fd, path = tempfile.mkstemp(prefix="aurex_%s_" % key, suffix=".pdf"); os.close(fd)
    try:
        render(path, title, h2, rows2, w)
        tgreport.send_doc(c["token"], c["chat"], path, "📄 <b>%s</b>%s" % (_html.escape(title), (" — " + _html.escape(c["company"])) if c.get("company") else ""),
                          opener, "%s_%s.pdf" % (key, month))
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if mark:
        repo.set_setting("rep_last_" + key, now.date().isoformat())
    return title


def run_due(repo, now=None, opener=None, render=None):
    """من automation.tick (خيط خلفي). render=None ← كاتب PDF البرنامج نفسه."""
    keys = due(repo, now)
    if not keys:
        return []
    if render is None:
        from .gui import pdf as P

        def render(path, title, h, rows, w):
            P.write(path, P.page(title, P.table(h, rows, bool(rows) and _is_total(rows[-1]), widths=w)), len(h) > 7)
    res = []
    for key in keys:
        try:
            t = send_pdf(repo, key, render, opener, now); res.append((key, True, t))
            repo.audit("auto", "تقرير %s أُرسل PDF على تيليجرام" % BY_KEY[key][1])
        except Exception as e:
            res.append((key, False, str(e)))
            repo.set_setting("tg_last_error", "%s %s: %s" % ((now or datetime.now()).strftime("%Y-%m-%d %H:%M"), key, str(e)[:160]))
    return res
