"""محرك الحضور والرواتب (دوال نقية قابلة للاختبار): بصمات → سجل يومي → ملخص شهري → راتب.
الورديات الليلية (نهايتها قبل بدايتها) مدعومة: بصمات الصباح التالي تُنسب ليوم الوردية السابق."""
import calendar
from datetime import date, datetime, timedelta

from . import errands

FMT = "%Y-%m-%d %H:%M:%S"
DAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
DEFAULT_SHIFT = {"start_t": "08:00", "end_t": "16:00", "grace_min": 10, "break_min": 0, "ot_mult": 1.5, "weekend": "4,5"}


_M_CACHE = {}


def _m(s):
    # 101.x (الأداء): نفس الناتج؛ نص الوقت المتكرر ("08:00") يُحوَّل مرة واحدة بدل ملايين المرات بكشف سنة لآلاف الموظفين
    if type(s) is str:
        v = _M_CACHE.get(s)
        if v is not None:
            return v
    h, m = str(s).split(":")[:2]
    v = int(h) * 60 + int(m)
    if type(s) is str and len(_M_CACHE) < 4096:
        _M_CACHE[s] = v
    return v


def month_range(month):
    y, mo = int(month[:4]), int(month[5:7])
    return date(y, mo, 1), date(y, mo, calendar.monthrange(y, mo)[1])


def extend_end(s):
    """نافذة جلب البصمات تمتد 12 ساعة بعد نهاية المدى ليُحتسب خروج الوردية الليلية لآخر يوم."""
    return (datetime.strptime(s, FMT) + timedelta(hours=12)).strftime(FMT)


def rates_for_month(hist, month, current):
    """100.37.2: (تأمين، ضريبة) للشهر من سجل التغييرات [[من_شهر، تأمين، ضريبة], ...]؛ بلا سجل = النسب الحالية."""
    got = None
    for row in hist or ():
        try:
            if str(row[0]) <= str(month)[:7]:
                got = (float(row[1]), float(row[2]))
        except (TypeError, ValueError, IndexError):
            continue
    return got if got is not None else tuple(current)


def next_month_start(month):
    d = month_range(month)[1] + timedelta(days=1)
    return d.isoformat() + " 00:00:00"


def is_weekend(d, shift):
    return str(d.weekday()) in str(shift.get("weekend", "")).split(",")


ALL_OFF = {**DEFAULT_SHIFT, "weekend": "0,1,2,3,4,5,6"}


def _merged(shift):
    """الوردية بعد دمجها مع الافتراضي (القيم الفارغة None تُهمل) + مجموعة أيام عطلتها — كما يحسبها day_row."""
    sh = {**DEFAULT_SHIFT, **{k: v for k, v in (shift or {}).items() if v is not None}}
    return sh, frozenset(str(sh.get("weekend", "")).split(","))


_ALL_OFF_M = None


LONE_REST_FROM = None      # 100.51.1: تاريخ سريان قاعدة «بصمة واحدة في يوم الراحة» (يضبطه Repo من الإعدادات)


def day_row(d, shift, times, holiday=None, today=None, leave=None, rest=False, away=None, _pre=None, _iso=None):
    """times: بصمات اليوم (datetime). leave: (kind, paid) لإجازة معتمدة. rest: يوم راحة بنظام التناوب.
    _pre/_iso (100.30.1، داخلي لـ range_rows): الوردية المدموجة مسبقاً (_merged) ونص التاريخ — نفس النتيجة بلا إعادة الحساب لكل يوم."""
    global _ALL_OFF_M
    today = today or date.today()
    if rest:
        if _ALL_OFF_M is None:
            _ALL_OFF_M = (ALL_OFF, frozenset(str(ALL_OFF.get("weekend", "")).split(",")))
        sh, wk = _ALL_OFF_M
    else:
        sh, wk = _pre or _merged(shift)
    times = sorted(times)
    r = {"date": _iso or d.isoformat(), "day": DAYS_AR[d.weekday()], "first": "", "last": "", "hours": 0.0, "late": 0, "early": 0, "ot": 0.0,
         "status": "", "n": len(times), "errand": 0, "kind": "", "shift": (shift or {}).get("name", "") if not rest else "راحة"}
    weekend = str(d.weekday()) in wk
    off = weekend or bool(holiday)
    if not times:
        # العطلة/الراحة أولاً: الإجازة تُحتسب على أيام العمل فقط (لا تُخصم بدون راتب على عطلة ولا تُعدّ يوم عمل)
        if holiday:
            r.update(status="عطلة رسمية: %s" % holiday, kind="off")
        elif rest:
            r.update(status="يوم راحة (تناوب)", kind="off")
        elif weekend:
            r.update(status="عطلة أسبوعية", kind="off")
        elif leave:
            lab = "إجازة %s" % LEAVE_AR.get(leave[0], "")
            r.update(status=lab, kind="leave" if leave[1] else "unpaid")
        elif d > today:
            r.update(status="", kind="future")
        elif d == today:
            r.update(status="لم يبصم بعد", kind="pending")
        else:
            r.update(status="غياب", kind="absent")
        return r
    f, l = times[0], times[-1]
    # 101.x (الأداء): = strftime("%H:%M") حرفياً؛ strftime بيستورد وحدة time مع كل نداء (وPySide بيعترض كل استيراد)
    # فكان ثلث وقت كشف الحضور/الرواتب/الرسوم لآلاف الموظفين
    r["first"], r["last"] = "%02d:%02d" % (f.hour, f.minute), "%02d:%02d" % (l.hour, l.minute)
    if (l - f).total_seconds() < 60:
        if off and LONE_REST_FROM is not None and d >= LONE_REST_FROM:
            # 100.51.1: بصمة واحدة في يوم راحة الموظف (حسب ورديته أو ملفه أو التناوب) أو عطلة رسمية: لا تُعدّ يوم عمل
            # (كانت تُنقص أجر اليوم فيقل خصم الغياب). تبقى ظاهرة في التقرير ليراجعها المسؤول.
            r.update(status="%s: بصمة واحدة" % ("عطلة رسمية" if holiday else "يوم راحة"), kind="off", lone=True); return r
        r.update(status="بصمة ناقصة", kind="incomplete"); return r
    start, end = _m(sh["start_t"]), _m(sh["end_t"])
    if end <= start:                                  # وردية ليلية تعبر منتصف الليل
        end += 1440
    fm, lm = (f.date() - d).days * 1440 + f.hour * 60 + f.minute, (l.date() - d).days * 1440 + l.hour * 60 + l.minute
    # المشاوير الخاصة تُخصم: الجزء الواقع بين أول بصمة وآخر بصمة فقط
    # 100.37.1: الفترات المتداخلة (مشوار + خروج بإذن لنفس الطلعة مثلاً) تُدمج قبل الجمع — لا خصم مزدوج
    gone = _union_sec(away, f, l) / 60
    r["errand"] = int(round(gone))
    worked = max(0, (l - f).total_seconds() / 60 - int(sh["break_min"]) - gone)
    r["hours"] = round(worked / 60, 2)
    if off:
        r["ot"] = r["hours"]; r.update(status="عمل في عطلة", kind="offwork"); return r
    r["late"] = fm - start if fm - start > int(sh["grace_min"]) else 0
    r["early"] = end - lm if lm < end else 0
    r["ot"] = min(round(max(0, lm - end) / 60, 2), r["hours"])   # الإضافي لا يتجاوز ساعات اليوم الفعلية (بعد الاستراحة)
    r.update(status="متأخر" if r["late"] else "حاضر", kind="late" if r["late"] else "present")
    return r


def _union_sec(away, f, l):
    """100.37.1: مجموع ثواني اتحاد الفترات بعد قصّها على [f, l] — المتداخل يُحسب مرة واحدة (غير المتداخل: نفس الجمع)."""
    segs = sorted((max(a, f), min(b, l)) for a, b in (away or []) if min(b, l) > max(a, f))
    tot, ca, cb = 0.0, None, None
    for a, b in segs:
        if cb is None or a > cb:
            if cb is not None:
                tot += (cb - ca).total_seconds()
            ca, cb = a, b
        elif b > cb:
            cb = b
    if cb is not None:
        tot += (cb - ca).total_seconds()
    return tot


LEAVE_AR = {"annual": "سنوية", "sick": "مرضية", "emergency": "طارئة", "unpaid": "بدون راتب", "other": "أخرى"}


def _parse_ts(ts):
    """تحويل نص البصمة لوقت — fromisoformat أسرع بنحو 10 مرات من strptime (مهم مع مئات آلاف البصمات)."""
    s = str(ts)[:19]
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return datetime.strptime(s, FMT)


def range_rows(shift, punches, a, b, holidays=None, today=None, leaves=None, errands=None):
    """متل month_rows بالضبط لكن بمدى تواريخ حر (a..b ضمناً) بدل حصره بشهر كامل — يسمح ببحث/تقرير حضور
    موظف لأي مدى (أسبوع، مدى مخصص، أو حتى يوم واحد) بلا تكرار منطق day_row."""
    holidays, leaves, errands = holidays or {}, leaves or {}, errands or {}
    if any(not v for v in holidays.values()):        # 100.51.1: عطلة محفوظة بلا اسم كانت تُعامل كيوم دوام (غياب وخصم)
        holidays = {k: (v or "عطلة") for k, v in holidays.items()}
    by, over = {}, {}

    def overnight(day):
        sh = shift(day) if callable(shift) else shift
        return bool(sh) and _m(sh.get("end_t", "16:00")) <= _m(sh.get("start_t", "08:00")) if sh and sh.get("end_t") and sh.get("start_t") else False

    def cutoff(day):
        """دقيقة اليوم التي قبلها تُنسب بصمة الصباح لوردية الأمس الليلية (None = لا وردية ليلية أمس).
        100.37.1: إن كان لليوم نفسه دوام صباحي (تناوب/جدول ذكي) يبدأ بعد نهاية ليلة الأمس، الفاصل منتصف المسافة بينهما —
        فبصمة دخول الصباح ما تنزل على الليلة. غير ذلك (نفس الوردية كل يوم، راحة، عطلة): الظهر كما كان."""
        pk = day - timedelta(days=1)
        if not overnight(pk):
            return None
        if holidays.get(day.isoformat()):
            return 720
        sh = shift(day) if callable(shift) else shift
        if not sh:
            return 720
        msh, wk = _merged(sh)
        prev = shift(pk) if callable(shift) else shift
        cs, pe = _m(msh["start_t"]), _m(prev["end_t"])
        # 100.39.1: وردية ليلية بتبدأ قبل الظهر (مطعم 10:00 → 02:00) — نفس الوردية كل يوم كمان: بصمة دخول 10:00 كانت
        # تنحسب خروج لليلة الأمس (قبل الظهر = للأمس)، فكل يوم يطلع 8 ساعات إضافي والباقي غياب. الفاصل منتصف المسافة.
        if str(day.weekday()) in wk or cs >= 720 or cs <= pe:
            return 720
        return (pe + cs) / 2.0
    def early(nd, tm):
        """100.51.1: وردية بتبلش بين 00:00 و02:00 (مثلاً 00:00 → 08:00): بصمة الدخول 23:55 بتصير بتاريخ الأمس فكانت
        تنحسب بصمة يتيمة للأمس واليوم الصح غياب. بتنسب لليوم التالي إذا كانت قبل بدايته بساعتين أو أقل،
        واليوم الحالي ما عنده دوام بيمتد لهالوقت (مش ليلي ونهايته قبل البصمة بساعة على الأقل)."""
        if holidays.get(nd.isoformat()):
            return False
        nsh = shift(nd) if callable(shift) else shift
        if not nsh or not nsh.get("start_t"):
            return False
        ns = _m(nsh["start_t"])
        if ns >= 120 or (1440 - tm) + ns > 120:
            return False
        cd = nd - timedelta(days=1)
        if overnight(cd):
            return False
        csh = shift(cd) if callable(shift) else shift
        return not (csh and csh.get("end_t") and _m(csh["end_t"]) > tm - 60)
    for ts in punches:
        t = ts if isinstance(ts, datetime) else _parse_ts(ts)
        k = t.date()
        if t.hour < 12:                               # صباح بعد وردية ليلية الأمس → يُنسب للأمس
            if k not in over:
                over[k] = cutoff(k)
            c_ = over[k]
            if c_ is not None and t.hour * 60 + t.minute + t.second / 60.0 < c_:
                k = k - timedelta(days=1)
        elif t.hour >= 22 and early(k + timedelta(days=1), t.hour * 60 + t.minute):
            k = k + timedelta(days=1)                 # 100.51.1: دخول قبل وردية بتبلش بعد نص الليل → لليوم التالي
        by.setdefault(k, []).append(t)
    # 100.30.1 (5000 موظف): الوردية المدموجة تُحسب مرة لكل كائن وردية (لا لكل يوم)، ونص التاريخ مرة لكل يوم،
    # و«اليوم» مرة واحدة، والملخص بمرور واحد على الأيام — نفس الأرقام حرفياً (نفس ترتيب الجمع).
    today = today or date.today()
    pre, call = {}, callable(shift)
    rows, d, one = [], a, timedelta(days=1)
    while d <= b:
        sh = shift(d) if call else shift
        rest = call and sh is None
        m = None
        if not rest:
            k = id(sh)
            hit = pre.get(k)
            if hit is None or hit[0] is not sh:
                hit = pre[k] = (sh, _merged(sh))
            m = hit[1]
        iso = d.isoformat()
        away = errands.get(iso)
        if errands:                                   # 100.37.1: مشاوير/أذونات بعد منتصف الليل لوردية ليلية — تُقصّ على بصمات اليوم في day_row
            nx = errands.get((d + one).isoformat())
            if nx:
                away = list(away or []) + list(nx)
        rows.append(day_row(d, sh, by.get(d, []), holidays.get(iso), today, leaves.get(iso), rest=rest, away=away, _pre=m, _iso=iso)); d += one
    work_days = present = absent = late_days = late_min = early_min = hours = ot = incomplete = leave_days = unpaid_days = errand_min = 0
    for r in rows:
        k = r["kind"]
        if k not in ("off", "offwork"):
            work_days += 1; errand_min += r["errand"]
        if k in ("present", "late", "offwork"):
            present += 1
        elif k == "absent":
            absent += 1
        elif k == "incomplete":
            incomplete += 1
        elif k == "leave":
            leave_days += 1
        elif k == "unpaid":
            unpaid_days += 1
        if r["late"]:
            late_days += 1
        late_min += r["late"]; early_min += r["early"]; hours += r["hours"]; ot += r["ot"]
    s = {"present": present, "absent": absent, "late_days": late_days, "late_min": late_min, "early_min": early_min,
         "hours": round(hours, 2), "ot": round(ot, 2), "incomplete": incomplete, "work_days": work_days,
         "leave_days": leave_days, "unpaid_days": unpaid_days, "errand_min": errand_min}
    return rows, s


def month_rows(shift, punches, month, holidays=None, today=None, leaves=None, errands=None):
    """shift: dict أو دالة d→dict|None (None = يوم راحة بالتناوب). leaves: {YYYY-MM-DD: (kind, paid)}."""
    a, b = month_range(month)
    return range_rows(shift, punches, a, b, holidays, today, leaves, errands)


def payroll(emp, shift, s, x=None):
    """راتب شهر. x: بنود إضافية {bonus, deduction, ot_hours, ot_amount, loan, ins_pct, tax_pct}.
    بالساعة: الساعات العادية × الأجر. شهري: الأساسي − (غياب + إجازة بدون راتب) × الأجر اليومي.
    الإضافي الآلي (من البصمات): بسعر ساعة الإضافي الخاص بالموظف إن وُجد، وإلا الأجر × معامل الوردية."""
    x = {"bonus": 0, "deduction": 0, "ot_hours": 0, "ot_amount": 0, "loan": 0, "ins_pct": 0, "tax_pct": 0, **(x or {})}
    sh = {**DEFAULT_SHIFT, **{k: v for k, v in (shift or {}).items() if v is not None}}
    rate, base, allow = float(emp.get("hourly_rate") or 0), float(emp.get("base_salary") or 0), float(emp.get("allowances") or 0)
    ot_rate = float(emp.get("ot_rate") or 0)
    mult = float(sh["ot_mult"])
    sched_h = max(0.25, (((_m(sh["end_t"]) - _m(sh["start_t"])) % 1440 or 1440) - int(sh["break_min"])) / 60)
    if emp.get("salary_type") == "monthly":
        wd = max(1, s["work_days"])
        daily = base / wd
        gross = base
        deduct_abs = round(daily * (s["absent"] + s.get("unpaid_days", 0)), 2)
        deduct_abs = round(deduct_abs + daily / sched_h * s.get("errand_min", 0) / 60, 2)      # مشاوير خاصة
        if '"_cola_abs"' in str(emp.get("allow_json") or ""):                                   # بدل الغلاء يُخصم منه بنسبة الغياب
            deduct_abs = round(deduct_abs + cola_part(emp, allow) * (s["absent"] + s.get("unpaid_days", 0)) / wd, 2)
        auto_rate = ot_rate or (daily / sched_h) * mult
    else:
        # 100.38.0: الإضافي غير المعتمد (ot_wait) ما بينحسب لا إضافي ولا ساعات عادية
        gross = round(max(0.0, s["hours"] - s["ot"] - s.get("ot_wait", 0)) * rate + s.get("leave_days", 0) * sched_h * rate, 2)   # + الإجازة المدفوعة
        deduct_abs = 0.0
        auto_rate = ot_rate or rate * mult
    ot_auto = round(s["ot"] * auto_rate, 2)
    # 100.41.0 (النظام المالي): خصم التأخير — للموظف الشهري بس (اللي بالساعة دقائق تأخيره أصلاً ما بتندفع)، ولما تكون
    # القاعدة مفعّلة لهالشهر وخيار «خصم التأخير من الراتب» عند الموظف شغّال. افتراضياً مطفي فالرواتب زي قبل بالضبط.
    late_ded = 0.0
    lr = x.get("late_rule")
    if lr and lr.get("on") and emp.get("salary_type") == "monthly" and str(emp.get("late_deduct", 1)) not in ("0", "0.0", "False"):
        from .finrules import late_amount
        late_ded = late_amount(s.get("late_min", 0), base / max(1, s["work_days"]) / sched_h, lr)
    taxable_base = gross - deduct_abs - late_ded + allow
    ins = round(taxable_base * float(x["ins_pct"]) / 100, 2)
    tax = round(max(0.0, taxable_base + ot_auto + x["ot_amount"] + x["bonus"] - ins) * float(x["tax_pct"]) / 100, 2)
    raw = round(gross - deduct_abs - late_ded + allow + ot_auto + x["ot_amount"] + x["bonus"] - x["deduction"] - x["loan"] - ins - tax, 2)
    net, rdiff = raw, 0.0
    if x.get("round"):                                   # 100.41.0: تقريب الصافي (النظام المالي)، والفرق سطر ظاهر بالقسيمة
        from .finrules import round_net
        net = round_net(raw, x["round"]); rdiff = round(net - raw, 2)
    return {"gross": round(gross, 2), "deduct": deduct_abs, "cola": cola_part(emp, allow), "ot_pay": ot_auto, "ot_manual": round(x["ot_amount"], 2), "ot_manual_hours": x["ot_hours"], "allow": round(allow, 2),
            "bonus": round(x["bonus"], 2), "other_deduct": round(x["deduction"], 2), "loan": round(x["loan"], 2), "ins": ins, "tax": tax, "net": net, "ot_rate": round(auto_rate, 2),
            "late_ded": late_ded, "round_diff": rdiff}


def cola_part(emp, allow):
    """جزء «بدل غلاء المعيشة» من إجمالي البدلات (10.10.0). يُخزَّن ضمن allow_json بالمفتاح cola ويدخل بالبدلات أصلاً،
    فهنا نفصله فقط ليظهر سطراً مستقلاً بالقسيمة — بالتناسب إن كانت البدلات مقسومة لمدى جزئي من الشهر."""
    import json
    try:
        al = json.loads(emp.get("allow_json") or "{}")
        cola, tot = float(al.get("cola") or 0), sum(float(v or 0) for k, v in al.items() if not str(k).startswith("_"))
    except (ValueError, TypeError, AttributeError):
        return 0.0
    if cola <= 0 or tot <= 0 or allow <= 0:
        return 0.0
    return round(min(allow, cola * allow / tot), 2)


_HM = __import__("re").compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def custom_hours(emp):
    """(بداية، نهاية) «HH:MM» لدوام خاص بالموظف، أو None إن لم يُضبط أو كان غير صالح."""
    a, b = str(emp.get("work_start") or "").strip(), str(emp.get("work_end") or "").strip()
    if _HM.match(a) and _HM.match(b) and a != b:
        fmt = lambda x: "%02d:%s" % (int(x.split(":")[0]), x.split(":")[1])
        return fmt(a), fmt(b)
    return None


def day_plan(emp):
    """«5=08:00-16:00;6=08:00-16:00» → {5: ("08:00","16:00"), …}. فارغ أو غلط = {} (حسب الوردية)."""
    out = {}
    for part in str((emp or {}).get("day_hours") or "").split(";"):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        try:
            a, b = v.split("-", 1); wd = int(k)
            A_, B_ = [x.strip() for x in (a, b)]
            if 0 <= wd <= 6 and _m(A_) is not None and _m(B_) is not None:
                out[wd] = ("%02d:%s" % (int(A_.split(":")[0]), A_.split(":")[1][:2]), "%02d:%s" % (int(B_.split(":")[0]), B_.split(":")[1][:2]))
        except (ValueError, IndexError):
            continue
    return out


def plan_str(plan):
    return ";".join("%d=%s-%s" % (k, a, b) for k, (a, b) in sorted(plan.items()))


def resolver(emp, shifts, patterns, dflt, over=None):
    """دالة d→وردية اليوم (None = راحة) حسب نظام التناوب أو الوردية الثابتة، مع وقت الدوام الخاص بالموظف إن وُجد.
    over: {iso: shift_id} من الجدول الذكي (100.22.0) يتقدّم على الكل — 0 = راحة."""
    base0 = _resolver(emp, shifts, patterns, dflt)
    if over:
        def base(d, _b=base0):
            sid = over.get(d.isoformat())
            if sid is None:
                return _b(d)
            if not sid:
                return None
            sh = shifts.get(sid)
            return {**sh, "weekend": ""} if sh else _b(d)
    else:
        base = base0
    plan = day_plan(emp)
    if plan:                                            # 100.32.0: دوام خاص لكل يوم يغلب الوردية (إلا يوم محدّد بالجدول الذكي)
        def by_day(d, _b=base):
            if over and d.isoformat() in over:
                return _b(d)
            hm = plan.get(d.weekday())
            if not hm:
                return None                             # يوم راحة لهذا الموظف
            sh = _b(d) or {}
            extra = {}
            if emp.get("late_grace") not in (None, ""):
                extra["grace_min"] = int(emp.get("late_grace") or 0)
            if emp.get("break_min") not in (None, ""):
                extra["break_min"] = int(emp.get("break_min") or 0)
            return {**DEFAULT_SHIFT, **sh, "start_t": hm[0], "end_t": hm[1], "weekend": "", **extra}
        return by_day
    ch = custom_hours(emp)
    if not ch:
        return base

    def fn(d):
        sh = base(d)
        if sh is None:                                  # يوم راحة بالتناوب يبقى راحة
            return None
        extra = {}
        if emp.get("late_grace") not in (None, ""):
            extra["grace_min"] = int(emp.get("late_grace") or 0)
        if emp.get("break_min") not in (None, ""):
            extra["break_min"] = int(emp.get("break_min") or 0)
        return {**DEFAULT_SHIFT, **sh, "start_t": ch[0], "end_t": ch[1], **extra}
    return fn


def _resolver(emp, shifts, patterns, dflt):
    pat = patterns.get(emp.get("pattern_id")) if emp.get("pattern_id") else None
    if pat and emp.get("pattern_start") and pat["cyc"]:
        try:
            start = date.fromisoformat(emp["pattern_start"])
        except ValueError:
            start = None
        if start:
            cyc = pat["cyc"]
            return lambda d: (None if cyc[(d - start).days % len(cyc)] == 0 else (shifts.get(cyc[(d - start).days % len(cyc)]) or dflt or DEFAULT_SHIFT))
    fixed = shifts.get(emp.get("shift_id")) or dflt or DEFAULT_SHIFT   # بلا وردية معرّفة: الدوام الافتراضي (لا راحة كل الأيام)
    rd_ = str(emp.get("rest_days") or "").strip()
    if rd_ and fixed:                                 # أيام راحة خاصة بالموظف (حسب طبيعة عمله)
        fixed = {**fixed, "weekend": rd_}
    elif rd_ and not fixed:
        fixed = {**DEFAULT_SHIFT, "weekend": rd_}
    return lambda d: fixed


def _ot_approval(repo, c):
    """100.38.0: هل الإضافي محتاج اعتماد؟ يُقرأ مرة لكل دفعة (ctx).
    100.39.1: بيرجع دالة day->bool حسب شهر تفعيل الميزة (الأشهر قبلها، خصوصاً المقفلة، ما بتتغيّر)، أو None."""
    if "ot_appr" not in c:
        try:
            from . import otreq
            c["ot_appr"] = otreq.active_fn(repo)
        except Exception:
            c["ot_appr"] = None
    return c["ot_appr"]


def month_all(repo, month, emp_id=None, today=None, d_from=None, d_to=None, ctx=None):
    """يحسب ملخص كل الموظفين النشطين (أو واحد) لشهر: [{emp, shift, rows, s, pay, x}]
    ctx (100.29.2): قاموس فارغ يُمرَّر لكل استدعاءات نفس الدفعة (تحليلات سنة كاملة، توقّعات، ملخص عدة أشهر) فتُقرأ
    البيانات غير المرتبطة بالشهر (الورديات، العطل، الإجازات، خصم الإذن/الاستراحة، السلف، الموظفون) مرة واحدة فقط."""
    c = ctx if ctx is not None else {}
    # 100.39.1: موظف واحد ← إجازاته وسلفه هو بس (نفس النتيجة؛ تطبيق الموظف تحت الضغط كان يقرأ الكل). السياق بيتذكّر
    # لمين قرأ ("one")؛ إذا انطلب بعدين موظف تاني أو الكل بنفس السياق، بيرجع يقرأ الكل
    one = emp_id or None
    if "shifts" in c and c.get("one") is not None and c["one"] != one:
        for k in ("lm", "loans", "loans_by"):
            c.pop(k, None)
        c["one"] = None; one = None
        c["lm"] = repo.leave_map()
    if "shifts" not in c:
        c["one"] = one
        c["shifts"] = {s["id"]: s for s in repo.shifts()}
        c["pats"] = {p["id"]: p for p in repo.patterns()}
        c["hol"] = {h["day"]: h["name"] for h in repo.holidays()}
        c["lm"] = repo.leave_map(one) if one else repo.leave_map()
    shifts, pats, hol, lm = c["shifts"], c["pats"], c["hol"], c["lm"]
    dflt = next((s for s in shifts.values() if s["active"]), None)
    ra_, rb_ = month_range(month)
    # 101.1: أول يوم بالمدى يحتاج وردية اليوم السابق (ليلية من الجدول الذكي) وبصمات ما قبل منتصف الليل (وردية 00:00).
    # الشهر المقفل يبقى كما حُسب وقت إقفاله.
    edge = _edge_fix(repo, c, month)
    rmap = repo.roster_map((ra_ - timedelta(days=1 if edge else 0)).isoformat(), (rb_ + timedelta(days=1)).isoformat()) if hasattr(repo, "roster_map") else {}
    if "loans" not in c:
        c["loans"] = repo.loans(c.get("one")) if c.get("one") else repo.loans()
        c["ins_tax"] = (repo.num_setting("ins_pct", 0), repo.num_setting("tax_pct", 0))
        # 100.37.2: نسب التأمين والضريبة حسب الشهر — تغييرها بيسري من الشهر الحالي، والأشهر السابقة (خصوصاً المقفلة)
        # بتضل محسوبة بنسبها وقتها. بدون سجل (ما تغيّرت النسب من هالنسخة) = النسبة الحالية لكل الأشهر زي قبل.
        c["ins_tax_hist"] = repo.ins_tax_hist() if hasattr(repo, "ins_tax_hist") else []
    loans = c["loans"]; adj = repo.adjustments(month)
    # 100.30.1: تجميع التعديلات والسلف حسب الموظف مرة واحدة بدل مسحهما لكل موظف (5000 × عدد البنود)
    adj_by, loans_by = {}, c.get("loans_by")
    for z in adj:
        adj_by.setdefault(z["emp_id"], []).append(z)
    if loans_by is None:
        loans_by = {}
        for l in loans:
            loans_by.setdefault(l["emp_id"], []).append(l)
        c["loans_by"] = loans_by
    ins, tax = rates_for_month(c.get("ins_tax_hist"), month, c["ins_tax"])
    fr = c.setdefault("fin", {})                       # 100.41.0: قواعد النظام المالي للشهر (تقريب، خصم تأخير)
    if month not in fr:
        try:
            from . import finrules
            fr[month] = finrules.month_ctx(repo, month) if hasattr(repo, "_json_setting") else (0.0, None)
        except Exception:
            fr[month] = (0.0, None)
    r_step, l_rule = fr[month]
    a, _ = month_range(month)
    ma, mb = month_range(month)
    custom = bool(d_from and d_to)
    if custom:
        ra, rb = max(ma, d_from), min(mb, d_to)
        if rb < ra:
            ra, rb = ma, mb; custom = False
        frac = ((rb - ra).days + 1) / float((mb - ma).days + 1)
    # 100.29.2 (فحص الأداء): نافذة البصمات بقدر المطلوب فقط — موظف واحد: بصماته هو فقط (بفهرس code, ts) بدل بصمات
    # كل الشركة للشهر؛ مدى مخصص (لوحة اليوم/أسبوع): أيام المدى فقط (+12 ساعة للوردية الليلية كالشهر الكامل). النتيجة مطابقة.
    p_from, p_to = _p_from(a, edge), extend_end(next_month_start(month))
    if custom:
        p_from, p_to = _p_from(ra, edge), extend_end((rb + timedelta(days=1)).isoformat() + " 00:00:00")
    if emp_id:
        # 100.30.1 (5000 موظف): موظف واحد ← سجلّه هو فقط (repo.employee بنفس نطاق الأقسام ويشمل المعطَّل كـ employees(False))
        # بدل فك تشفير كل الموظفين بصورهم ثم التصفية. قاعدة المعطَّل/المخالصة بالأسفل كما هي.
        if "emps" in c:
            emps = [dict(e) for e in c["emps"] if e["id"] == emp_id]
        else:
            one = c.setdefault("emp_one", {})
            if emp_id not in one:
                one[emp_id] = repo.employee(emp_id)
            emps = [dict(one[emp_id])] if one[emp_id] else []
    elif ctx is None:
        emps = repo.employees(False)
    else:
        if "emps" not in c:
            c["emps"] = repo.employees(False)
        emps = [dict(e) for e in c["emps"]]              # نسخة لكل شهر: لا يتشارك شهران نفس قاموس الموظف
    # خصم الإذن/الاستراحة/المشوار الخاص لأيام المدى فقط (ولموظف واحد إن طُلب) — 100.30.1، يُحفظ بالـ ctx حسب النافذة
    w_a, w_b = (ra, rb) if custom else (ma, mb)
    ekey = (w_a, w_b, emp_id if emp_id else None)
    emc = c.setdefault("em_w", {})
    if ekey not in emc:
        # 100.37.1: +يوم بعد المدى — مشوار/إذن بعد منتصف ليل آخر يوم لوردية ليلية (يُقصّ على بصمات اليوم، فالدوام النهاري لا يتأثر)
        emc[ekey] = errands.private_map(repo, w_a, w_b + timedelta(days=1), emps[0] if (emp_id and emps) else None) if (emps or not emp_id) else {}
    em = emc[ekey]
    allp = {}
    if emp_id and hasattr(repo, "punches_of"):
        plist = [p for e in emps for p in repo.punches_of(e["code"], p_from, p_to)]
    elif emp_id and not emps:
        plist = []
    else:
        plist = repo.punches(p_from, p_to)
    for p in plist:
        allp.setdefault(p["code"], []).append(p["ts"])
    out = []
    # موظف أُوقف (مثلاً بعد مخالصة) يبقى بكشف شهر منتهٍ عمل فيه (له بصمات)، إلا شهر مخالصته وما بعده (رواتبها بالمخالصة)
    if "settled" not in c:
        c["settled"] = {s.get("emp_id"): str(s.get("date") or "")[:7] for s in repo.settlements()}
    settled = c["settled"]
    past = mb < (today or date.today())
    emps = [e for e in emps if e.get("active") or (past and e["code"] in allp and month < (settled.get(e["id"]) or "9999-99"))]
    if "sal_ch" not in c:
        by = {}
        try:
            for r in (repo.salary_changes() if hasattr(repo, "salary_changes") else []):
                by.setdefault(r["emp_id"], []).append(r)
        except Exception:
            by = {}
        c["sal_ch"] = by
    sal_ch = c["sal_ch"]
    # 100.38.0: اعتماد الإضافي — لما يكون مفعّل، إضافي كل يوم بينحسب بقدر المعتمد له بس (otreq)
    amap, act = None, (_ot_approval(repo, c) if emps else None)
    if act is not None and (act(w_a.isoformat()) or act(w_b.isoformat())):
        akey = (w_a, w_b)
        am = c.setdefault("ot_am", {})
        if akey not in am:
            from . import otreq
            am[akey] = otreq.approved_map(repo, w_a.isoformat(), w_b.isoformat())
        amap = am[akey]
    for e in emps:
        fn = resolver(e, shifts, pats, dflt, rmap.get(e["id"]))
        if custom:
            rows, s = range_rows(fn, allp.get(e["code"], []), ra, rb, hol, today, lm.get(e["id"]), em.get(e["id"]))
        else:
            rows, s = month_rows(fn, allp.get(e["code"], []), month, hol, today, lm.get(e["id"]), em.get(e["id"]))
        if amap is not None:
            from . import otreq
            otreq.apply(rows, s, amap.get(e["id"]), act)
        # تحسين أداء: كنا نستدعي fn(date) مرتين لكل يوم (بالشرط وبالقيمة) ونُعيد تحليل التاريخ من نص —
        # مع شركة فيها مئات الموظفين × أيام الشهر هذا يتضاعف بسرعة ويُبطئ فتح كشف الرواتب. نحسبها مرّة
        # واحدة فقط لكل يوم بدل تكرارها.
        rep = None
        for r in rows:
            if r["kind"] in ("present", "late"):
                sh_of_day = fn(date.fromisoformat(r["date"]))
                if sh_of_day:
                    rep = sh_of_day; break
        rep = rep or fn(a) or dflt
        mine = adj_by.get(e["id"], ())
        x = {"bonus": sum(z["amount"] for z in mine if z["kind"] == "bonus"), "deduction": sum(z["amount"] for z in mine if z["kind"] == "deduction"),
             "ot_hours": sum(z["hours"] for z in mine if z["kind"] == "overtime"), "ot_amount": sum(z["amount"] for z in mine if z["kind"] == "overtime"),
             "loan": sum(Repo_loan_due(l, month) for l in loans_by.get(e["id"], ())), "ins_pct": ins, "tax_pct": tax,
             "round": r_step, "late_rule": l_rule}
        pe = e
        if sal_ch.get(e["id"]):         # 100.35.3: الراتب حسب تاريخ الزيادة — الزيادة ما بتغيّر الأشهر قبلها، وبنص الشهر بالتناسب
            fld = "hourly_rate" if e.get("salary_type") == "hourly" else "base_salary"
            pe = {**e, fld: repo.salary_at(e, ra if custom else ma, rb if custom else mb, sal_ch[e["id"]])}
        if custom:                      # مدى مخصص: الأساسي والبدلات بالتناسب، ولا سلف/تعديلات يدوية (هي للشهر الكامل)
            pe = {**pe, "base_salary": float(pe.get("base_salary") or 0) * frac, "allowances": float(e.get("allowances") or 0) * frac}
            x = {**x, "bonus": 0, "deduction": 0, "ot_hours": 0, "ot_amount": 0, "loan": 0}
        out.append({"emp": e, "shift": rep, "rows": rows, "s": s, "x": x, "pay": payroll(pe, rep, s, x)})
    return out


def _edge_fix(repo, c, month):
    """101.1: تصحيح حافة بداية المدى (وردية ليلية من الجدول الذكي بآخر يوم بالشهر السابق، ودخول 23:xx لوردية 00:00)
    لا يسري على شهر رواتبه مقفلة: نتائجه تبقى كما أُقفلت."""
    box = c.setdefault("edge_fix", {}) if c is not None else {}
    m = str(month)[:7]
    if m not in box:
        try:
            box[m] = not (hasattr(repo, "month_closed") and repo.month_closed(m))
        except Exception:
            box[m] = False
    return box[m]


def _p_from(a, edge):
    """بداية نافذة البصمات: من 22:00 بالليلة السابقة عند التصحيح (دخول قبل وردية تبدأ بعد منتصف الليل)."""
    return ((a - timedelta(days=1)).isoformat() + " 22:00:00") if edge else (a.isoformat() + " 00:00:00")


def range_ctx(repo, a, b, emp=None):
    """100.37.1: مدخلات الحضور لمدى [a..b] كما يقرأها كشف الرواتب (month_all) — الجدول الذكي، المشاوير/الأذونات/الاستراحات
    (+يوم للوردية الليلية)، العطل، الإجازات، ونافذة البصمات (+12 ساعة) — لتتطابق التقارير مع الراتب. emp: موظف واحد (أسرع)."""
    shifts = {s["id"]: s for s in repo.shifts()}
    edge = _edge_fix(repo, None, a.strftime("%Y-%m"))
    try:
        rmap = repo.roster_map((a - timedelta(days=1 if edge else 0)).isoformat(), (b + timedelta(days=1)).isoformat()) if hasattr(repo, "roster_map") else {}
    except Exception:
        rmap = {}
    return {"shifts": shifts, "pats": {p["id"]: p for p in repo.patterns()}, "dflt": next((s for s in shifts.values() if s["active"]), None),
            "hol": {h["day"]: h["name"] for h in repo.holidays()}, "lm": repo.leave_map(emp["id"]) if emp else repo.leave_map(), "rmap": rmap or {},   # 100.39.1: إجازاته هو بس
            "em": errands.private_map(repo, a, b + timedelta(days=1), emp),
            "p_from": _p_from(a, edge), "p_to": extend_end((b + timedelta(days=1)).isoformat() + " 00:00:00")}


def ctx_resolver(c, emp):
    """دالة d→وردية الموظف بنفس مدخلات الرواتب (مع الجدول الذكي)."""
    return resolver(emp, c["shifts"], c["pats"], c["dflt"], c["rmap"].get(emp["id"]))


def ctx_rows(c, emp, punches, a, b, today=None):
    """range_rows للموظف بنفس مدخلات الرواتب (range_ctx) — 100.37.1."""
    return range_rows(ctx_resolver(c, emp), punches, a, b, c["hol"], today, c["lm"].get(emp["id"]), c["em"].get(emp["id"]))


def Repo_loan_due(loan, month):
    from .repo import Repo
    return Repo.loan_due(loan, month)


def who_off(repo, day):
    """100.33.0: مين ما عنده دوام بيوم معيّن — [(الموظف، النوع، الوصف)] النوع: weekly / leave / holiday.
    الإجازة الأسبوعية من نظام دوامه (وردية، تناوب، دوام خاص، الجدول الذكي)، والإجازات المعتمدة من leave_map."""
    shifts = {s["id"]: s for s in repo.shifts()}
    pats = {p["id"]: p for p in repo.patterns()}
    dflt = next((s for s in shifts.values() if s.get("active", 1)), None)
    iso = day.isoformat()
    hol = {h["day"]: h["name"] for h in repo.holidays()}
    lm = repo.leave_map()
    try:
        over_all = repo.roster_map(iso, (day + timedelta(days=1)).isoformat()) if hasattr(repo, "roster_map") else {}
    except Exception:
        over_all = {}
    out = []
    for e in repo.employees():
        if not e.get("active", 1):
            continue
        lv = (lm.get(e["id"]) or {}).get(iso)
        if lv:
            kinds = getattr(repo, "LEAVE_KINDS", {}) or {}
            out.append((e, "leave", (kinds.get(lv[0]) or (str(lv[0] or ""),))[0]))
            continue
        if iso in hol:
            out.append((e, "holiday", hol[iso]))
            continue
        over = (over_all or {}).get(e["id"]) if isinstance(over_all, dict) else None
        sh = resolver(e, shifts, pats, dflt, over)(day)
        if sh is None or str(day.weekday()) in _merged(sh)[1]:     # نفس حساب الرواتب (الفارغ = عطلة الافتراضي)
            out.append((e, "weekly", ""))
    return out
