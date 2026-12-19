"""100.41.0 — «النظام المالي»: كل القواعد المالية بمكان واحد.

القاعدة الأساسية: هالملف ما بيخترع نسخة ثانية من أي قيمة موجودة. الإعدادات اللي كانت موجودة (رمز العملة واسمها، عملة
ملف البنك، نسب التأمين والضريبة بسجلها الشهري 100.37.2، اعتماد الإضافي بسجله 100.39.1) بتنقرأ وبتنكتب بنفس مفاتيحها
ونفس دوالها. الجديد بس اللي ما كان إله مكان:
  - تقريب صافي الراتب، وخصم التأخير — بسجل شهري (التغيير بيسري من أول شهر مفتوح، والأشهر المقفلة ما بتتغيّر).
  - بداية السنة المالية، الدورة والمعاملات الافتراضية للموظف الجديد، طرق الدفع المسموحة، أقصى قسط للسلفة،
    حد الاعتماد الافتراضي، ومراكز التكلفة.
كل الإعدادات الجديدة افتراضها «زي قبل بالضبط» (بلا تقريب، بلا خصم تأخير، بلا حدود)."""
import json
from datetime import date

ROUND_STEPS = (0.0, 0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 5.0)
PAY_METHODS = (("bank", "تحويل بنكي"), ("cash", "نقداً"), ("cheque", "شيك"), ("wallet", "محفظة إلكترونية"))
PAY_CYCLES = (("monthly", "شهري"), ("semi", "نصف شهري"), ("weekly", "أسبوعي"))
MONTHS_AR = ("كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول", "تشرين الأول", "تشرين الثاني", "كانون الأول")
LATE_OFF = {"on": 0, "mult": 1.0, "free": 0}


# ------------------------------------------------------------------ سجل شهري عام (نفس قاعدة التأمين والضريبة)
def _first_open(repo, today=None):
    from .otreq import _first_open as fo
    return fo(repo, today)


def _hist(repo, key):
    h = [r for r in repo._json_setting(key, []) if isinstance(r, list) and len(r) == 2]
    return sorted(h, key=lambda r: str(r[0]))


def _hist_at(hist, month, default):
    got = default
    for fm, val in hist or ():
        if str(fm) <= str(month)[:7]:
            got = val
    return got


def _hist_set(repo, key, value, today=None):
    """يسجّل قيمة جديدة من أول شهر مفتوح؛ الأشهر قبله بتضل بقيمتها. يرجع الشهر اللي بيسري منه."""
    from .repo import SHARED_LOCK
    with SHARED_LOCK:
        h = _hist(repo, key)
        m = _first_open(repo, today)
        cur = _hist_at(h, m, _DEFAULTS[key])
        if cur == value:
            return m
        if not h:                                  # أول تغيير: كل الأشهر قبل بتضل على الافتراضي القديم
            h = [["0000-00", _DEFAULTS[key]]]
        h = [r for r in h if str(r[0]) < m] + [[m, value]]
        repo._set_json_setting(key, h)
        return m


_DEFAULTS = {"net_round_hist": 0.0, "late_rule_hist": dict(LATE_OFF)}


# ------------------------------------------------------------------ قراءة للقواعد حسب الشهر (لمحرك الرواتب)
def round_step(repo, month):
    try:
        return float(_hist_at(_hist(repo, "net_round_hist"), month, 0.0) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def late_rule(repo, month):
    r = _hist_at(_hist(repo, "late_rule_hist"), month, LATE_OFF)
    if not isinstance(r, dict):
        return dict(LATE_OFF)
    try:
        return {"on": 1 if r.get("on") else 0, "mult": max(0.0, float(r.get("mult") or 1.0)), "free": max(0, int(r.get("free") or 0))}
    except (TypeError, ValueError):
        return dict(LATE_OFF)


def month_ctx(repo, month):
    """قواعد الشهر لمحرك الرواتب: (خطوة التقريب، قاعدة التأخير). بتنقرأ مرة لكل دفعة."""
    return round_step(repo, month), late_rule(repo, month)


def round_net(net, step):
    """تقريب الصافي لأقرب خطوة (0 = بلا تقريب)."""
    step = float(step or 0)
    if step <= 0:
        return round(net, 2)
    from decimal import ROUND_HALF_UP, Decimal
    q = (Decimal(str(net)) / Decimal(str(step))).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return round(float(q * Decimal(str(step))), 2)


def late_amount(late_min, hour_rate, rule):
    """خصم التأخير للشهر: (دقائق التأخير − المسموح بالشهر) × أجر الدقيقة × المعامل."""
    if not rule or not rule.get("on"):
        return 0.0
    mins = max(0, int(late_min or 0) - int(rule.get("free") or 0))
    return round(mins / 60.0 * float(hour_rate or 0) * float(rule.get("mult") or 1.0), 2)


# ------------------------------------------------------------------ قواعد عامة (بلا سجل شهري)
def _f(repo, k, d):
    try:
        return float(repo.setting(k, d) or d)
    except (TypeError, ValueError):
        return float(d)


def fiscal_start(repo):
    return min(12, max(1, int(_f(repo, "fiscal_start", 1))))


def fiscal_year(repo, day=None):
    """(بداية، نهاية) السنة المالية اللي فيها اليوم."""
    from datetime import timedelta
    day = day or date.today(); m0 = fiscal_start(repo)
    y = day.year if day.month >= m0 else day.year - 1
    a = date(y, m0, 1)
    b = date(y + 1, m0, 1) - timedelta(days=1)
    return a, b


def pay_methods(repo):
    v = [x for x in str(repo.setting("pay_methods", "") or "").split(",") if x]
    keys = [k for k, _ in PAY_METHODS]
    v = [x for x in v if x in keys]
    return v or ["bank", "cash", "cheque"]


def cost_centers(repo):
    v = repo._json_setting("cost_centers", [])
    return [str(x).strip() for x in v if str(x).strip()]


def approve_limit(repo):
    return max(0.0, _f(repo, "approve_limit", 0))


def user_limit(repo, user):
    """حد مبلغ السلفة/التسوية بدون اعتماد لمستخدم: حدّه الشخصي، وإلا الحد العام. المدير بلا حد."""
    u = user or {}
    if u.get("role") == "admin" or str(u.get("perms", "")).strip() == "*":
        return 0.0
    own = float(u.get("max_amount") or 0)
    if own > 0:
        return own
    try:
        return approve_limit(repo)
    except Exception:
        return 0.0


def limit_msg(repo, limit):
    """100.41.0: رسالة واضحة لما المبلغ يتجاوز حد الاعتماد — بتقول من وين جاي الحد (حدّ الحساب أو حد الاعتماد العام)."""
    from .i18n import T
    try:
        glob = approve_limit(repo)
    except Exception:
        glob = 0.0
    if glob > 0 and abs(float(limit) - glob) < 0.005:
        return T("المبلغ أكبر من «حد الاعتماد» العام (%.2f) من «الرواتب ‹ إعدادات الرواتب». ليس لحسابك حد خاص، فيُطبَّق عليه الحد العام: يحتاج اعتماد مدير النظام.") % float(limit)
    return T("المبلغ يتجاوز الحد المسموح لحسابك (%.2f). يحتاج اعتماد مدير النظام.") % float(limit)


def effective_actor(repo, user):
    """نسخة من حساب المستخدم بحدّه الفعلي (الشخصي أو العام) — لفحص «ما بيعطي غيره أكثر من حدّه»."""
    if not hasattr(user, "get"):
        return user
    u = dict(user)
    try:
        u["max_amount"] = user_limit(repo, u)
    except Exception:
        pass
    return u


def loan_max_pct(repo):
    return min(100.0, max(0.0, _f(repo, "loan_max_pct", 0)))


def loan_check(repo, emp, installment):
    """رسالة خطأ لو القسط أكبر من النسبة المسموحة من راتب الموظف الشهري، وإلا ""."""
    pct = loan_max_pct(repo)
    if pct <= 0 or not emp:
        return ""
    if emp.get("salary_type") == "hourly":
        base = float(emp.get("hourly_rate") or 0) * 8 * 26
    else:
        base = float(emp.get("base_salary") or 0) + float(emp.get("allowances") or 0)
    if base <= 0:
        return ""
    cap = round(base * pct / 100.0, 2)
    if float(installment) > cap + 0.004:
        return "القسط الشهري (%.2f) أكبر من الحد المسموح %g%% من الراتب (%.2f)." % (float(installment), pct, cap)
    return ""


# ------------------------------------------------------------------ لقطة كاملة للصفحة + الحفظ
def snapshot(repo):
    """كل قيم الصفحة من مفاتيحها الأصلية."""
    from . import otreq
    m = _first_open(repo)
    lr = late_rule(repo, m)
    return {"currency_symbol": (repo.setting("currency_symbol", "") or "").strip(), "currency_name": repo.setting("currency_name", "") or "",
            "currency_sub": repo.setting("currency_sub", "") or "", "bank_currency": repo.setting("bank_currency", "ILS") or "ILS",
            "net_round": round_step(repo, m), "fiscal_start": fiscal_start(repo),
            "pay_cycle_default": repo.setting("pay_cycle_default", "monthly") or "monthly", "pay_day_default": int(_f(repo, "pay_day_default", 0)),
            "ins_pct": round(repo.num_setting("ins_pct", 0), 2), "tax_pct": round(repo.num_setting("tax_pct", 0), 2),
            "ot_weekday_default": _f(repo, "ot_weekday_default", 1.5), "ot_holiday_default": _f(repo, "ot_holiday_default", 2.0),
            "ot_approval": otreq.enabled(repo), "late_on": bool(lr["on"]), "late_mult": float(lr["mult"]), "late_free": int(lr["free"]),
            "pay_methods": ",".join(pay_methods(repo)), "loan_max_pct": loan_max_pct(repo), "approve_limit": approve_limit(repo),
            "cost_centers": "\n".join(cost_centers(repo))}


PLAIN = ("currency_symbol", "currency_name", "currency_sub", "bank_currency", "fiscal_start", "pay_cycle_default", "pay_day_default",
         "ot_weekday_default", "ot_holiday_default", "pay_methods", "loan_max_pct", "approve_limit")


def save(repo, new, old=None, by=""):
    """يكتب بس اللي تغيّر عن old، كلٌّ بطريقته الأصلية. يرجع قائمة أسماء ما تغيّر (للتدقيق)."""
    from . import otreq
    old = old or {}
    done = []
    plain = {k: new[k] for k in PLAIN if k in new and new[k] != old.get(k)}
    if plain:                                       # 100.41.0 (الأداء): كل الإعدادات العادية بدفعة وحدة
        if hasattr(repo, "set_settings"):
            repo.set_settings(plain)
        else:
            for k, v in plain.items():
                repo.set_setting(k, v)
        done += list(plain)
    if (new.get("ins_pct"), new.get("tax_pct")) != (old.get("ins_pct"), old.get("tax_pct")):
        repo.set_ins_tax(new["ins_pct"], new["tax_pct"]); done.append("ins_tax")
    if "ot_approval" in new and bool(new["ot_approval"]) != bool(old.get("ot_approval")):
        otreq.set_enabled(repo, bool(new["ot_approval"]), by); done.append("ot_approval")
    if "net_round" in new and float(new["net_round"]) != float(old.get("net_round", -1)):
        _hist_set(repo, "net_round_hist", float(new["net_round"])); done.append("net_round")
    lr = {"on": 1 if new.get("late_on") else 0, "mult": float(new.get("late_mult") or 1.0), "free": int(new.get("late_free") or 0)}
    lo = {"on": 1 if old.get("late_on") else 0, "mult": float(old.get("late_mult") or 1.0), "free": int(old.get("late_free") or 0)} if old else None
    if "late_on" in new and lr != lo:
        _hist_set(repo, "late_rule_hist", lr); done.append("late_rule")
    if "cost_centers" in new and new["cost_centers"] != old.get("cost_centers"):
        cc = []
        for x in str(new["cost_centers"]).splitlines():
            x = x.strip()
            if x and x not in cc:
                cc.append(x)
        repo._set_json_setting("cost_centers", cc); done.append("cost_centers")
    if done:
        repo.audit(by or "system", "تعديل النظام المالي: " + "، ".join(done))
        _log(repo, done, new, old, by)
    return done


# 100.41.0: كل تغيير بالنظام المالي بيغيّر أرقام الرواتب (التقريب، خصم التأخير، التأمين...) — فبينكتب كمان بسجل التعديلات
# (نوع «رواتب»، قبل وبعد) زي حالة إقفال الشهر، مش بسجل التدقيق بس.
LABELS = {"currency_symbol": "رمز العملة", "currency_name": "اسم العملة", "currency_sub": "الكسر", "bank_currency": "عملة ملف البنك",
          "fiscal_start": "بداية السنة المالية", "pay_cycle_default": "دورة الرواتب الافتراضية", "pay_day_default": "يوم الصرف الافتراضي",
          "ot_weekday_default": "معامل الإضافي العادي", "ot_holiday_default": "معامل إضافي العطل", "pay_methods": "طرق الدفع",
          "loan_max_pct": "أقصى قسط للسلفة %", "approve_limit": "حد الاعتماد", "ins_tax": "التأمين والضريبة %", "ot_approval": "اعتماد الإضافي",
          "net_round": "تقريب صافي الراتب", "late_rule": "خصم التأخير", "cost_centers": "مراكز التكلفة"}


def _txt(k, d):
    d = d or {}
    if k == "ins_tax":
        return "%g / %g" % (float(d.get("ins_pct") or 0), float(d.get("tax_pct") or 0)) if d else ""
    if k == "late_rule":
        if not d:
            return ""
        if not d.get("late_on"):
            return "معطّل"
        return "×%g بعد %d دقيقة بالشهر" % (float(d.get("late_mult") or 1), int(d.get("late_free") or 0))
    if k == "ot_approval":
        return ("مفعّل" if d.get(k) else "معطّل") if d else ""
    if k == "net_round":
        return ("%g" % float(d[k]) if float(d[k] or 0) else "بلا تقريب") if k in d else ""
    if k == "cost_centers":
        return "، ".join(x.strip() for x in str(d.get(k) or "").splitlines() if x.strip())
    v = d.get(k, "")
    return "%g" % v if isinstance(v, float) else str(v)


def _log(repo, done, new, old, by=""):
    fn = getattr(repo, "log_changes", None)
    if fn is None:
        return
    try:
        fn([("salary", 0, 0, "النظام المالي · " + LABELS.get(k, k), _txt(k, old), _txt(k, new)) for k in done], by)
    except Exception:
        pass


def dumps(v):
    return json.dumps(v, ensure_ascii=False)
