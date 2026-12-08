"""الدوام اليومي (ورديات عادية وليلية)، الإجازات، والرواتب (بالساعة أو شهري) مع السلف والتأمين والضريبة."""
import calendar, json
from collections import defaultdict
from datetime import date, datetime, time as dtime, timedelta
from . import db
from .config import TS_FMT

DAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
LEAVE_KINDS = {"annual": ("سنوية", True), "sick": ("مرضية", True), "emergency": ("طارئة", True),
               "unpaid": ("بدون راتب", False), "other": ("أخرى", True)}
METHODS = {"finger": "بصمة إصبع", "palm": "بصمة كف (يد)", "password": "كلمة مرور", "card": "بطاقة", "face": "وجه"}
METHOD_CAT = {0: "password", 1: "finger", 2: "card", 15: "face", 25: "palm"}
SALARY_TYPES = {"hourly": "بالساعة", "monthly": "شهري ثابت"}


def method_cat(m):
    return "manual" if m == -1 else METHOD_CAT.get(m, "other")


def method_label(m):
    return "يدوي" if m == -1 else METHODS.get(METHOD_CAT.get(m), "أخرى (%s)" % m)


def month_bounds(month):
    y, m = int(month[:4]), int(month[5:7])
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def _t(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


# ------------------------------------------------------------------ الورديات
def shifts_map():
    return {r["id"]: dict(r) for r in db.q("SELECT * FROM shifts")}


def default_shift(sm):
    act = [k for k in sorted(sm) if sm[k]["active"]]
    k = act[0] if act else (min(sm) if sm else None)
    return sm[k] if k else {"start": "08:00", "end": "16:00", "grace_min": 10, "break_min": 0, "ot_mult": 1.5, "weekend": "4,5", "active": 1}


def resolve_shift(emp, sm):
    if db.get("shifts_enabled", "1") != "1":
        return default_shift(sm)
    sh = sm.get(emp["shift_id"])
    return sh if sh and sh["active"] else default_shift(sm)


def geom(sh):
    """(بداية بالدقائق، المدة، ليلية؟، دقيقة الفاصل بين يومين عمل)"""
    s, e = _t(sh["start"]), _t(sh["end"])
    dur = (e - s) % 1440 or 1440
    return s, dur, e <= s, int((s + dur + (1440 - dur) / 2) % 1440)


def shift_day(ts, sh):
    return (ts - timedelta(minutes=geom(sh)[3])).date()


def weekend_set(sh):
    return {int(x) for x in str(sh["weekend"]).split(",") if x.strip().isdigit()}


def holidays_set(d1, d2):
    return {r["day"] for r in db.q("SELECT day FROM holidays WHERE day BETWEEN ? AND ?", (d1.isoformat(), d2.isoformat()))}


# ------------------------------------------------------------------ الإجازات
def leave_map(code, d1, d2):
    out = {}
    for r in db.q("SELECT * FROM leaves WHERE code=? AND status='approved' AND end>=? AND start<=?", (code, d1.isoformat(), d2.isoformat())):
        d, e = max(date.fromisoformat(r["start"]), d1), min(date.fromisoformat(r["end"]), d2)
        while d <= e:
            out[d.isoformat()] = r["kind"]
            d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ البصمات اليومية
def allowed_methods(emp):
    return {m for m in str(emp["auth_methods"] or "").split(",") if m}


def punches_by_day(emp, d1, d2, sh):
    s, dur, ov, bnd = geom(sh)
    lo = datetime.combine(d1, dtime(0)) + timedelta(minutes=bnd)
    hi = datetime.combine(d2 + timedelta(days=1), dtime(0)) + timedelta(minutes=bnd)
    strict = db.get("strict_methods", "0") == "1"
    ok = allowed_methods(emp)
    out = defaultdict(list)
    for r in db.q("SELECT ts, method FROM punches WHERE code=? AND ts>=? AND ts<? ORDER BY ts",
                  (emp["code"], lo.strftime(TS_FMT), hi.strftime(TS_FMT))):
        cat = method_cat(r["method"])
        if strict and cat not in ("manual", "other") and cat not in ok:
            continue
        t = datetime.strptime(r["ts"], TS_FMT)
        out[shift_day(t, sh).isoformat()].append(t)
    return out


def day_row(d, pts, shift, is_holiday, min_gap, ot_min, leave=None):
    s, dur, ov, bnd = geom(shift)
    brk = int(shift["break_min"] or 0)
    expected = max(0, dur - brk) / 60.0
    weekend = d.weekday() in weekend_set(shift)
    start_dt = datetime.combine(d, dtime(0)) + timedelta(minutes=s)
    end_dt = start_dt + timedelta(minutes=dur)
    row = {"date": d, "day": DAYS_AR[d.weekday()], "n": len(pts), "first": None, "last": None, "worked": 0.0,
           "normal": 0.0, "ot": 0.0, "late": 0, "early": 0, "status": "", "off": weekend or is_holiday, "leave": None,
           "overnight": ov}
    if pts:
        row["first"], row["last"] = pts[0], pts[-1]
    if len(pts) >= 2 and (pts[-1] - pts[0]) >= timedelta(minutes=min_gap):
        worked = max(0.0, ((pts[-1] - pts[0]).total_seconds() / 60 - brk) / 60.0)
        row["worked"] = round(worked, 2)
        if row["off"]:
            row["ot"] = round(worked, 2)           # العمل في العطلة كله إضافي
            row["status"] = "عمل في عطلة"
        else:
            late = (pts[0] - start_dt).total_seconds() / 60
            row["late"] = int(round(late)) if late > int(shift["grace_min"] or 0) else 0
            row["early"] = max(0, int(round((end_dt - pts[-1]).total_seconds() / 60)))
            ot = max(0.0, worked - expected)
            row["ot"] = round(ot, 2) if ot * 60 >= ot_min else 0.0
            row["normal"] = round(min(worked, expected), 2)
            row["status"] = "متأخر" if row["late"] else "حاضر"
    elif pts:
        row["status"] = "بصمة ناقصة"
    elif row["off"]:
        row["status"] = "عطلة رسمية" if is_holiday else "عطلة أسبوعية"
    elif leave:
        paid = LEAVE_KINDS.get(leave, ("", True))[1]
        row["leave"] = "paid" if paid else "unpaid"
        row["status"] = "إجازة" if paid else "إجازة بدون راتب"
    else:
        row["status"] = "غياب"
    return row


def employee_days(emp, d1, d2, sm=None, hol=None):
    sm = sm or shifts_map()
    hol = hol if hol is not None else holidays_set(d1, d2)
    shift = resolve_shift(emp, sm)
    min_gap, ot_min = int(db.get("min_gap_min", "5") or 5), int(db.get("ot_min_minutes", "15") or 15)
    pts = punches_by_day(emp, d1, d2, shift)
    lv = leave_map(emp["code"], d1, d2)
    rows, d = [], d1
    while d <= d2:
        rows.append(day_row(d, pts.get(d.isoformat(), []), shift, d.isoformat() in hol, min_gap, ot_min, lv.get(d.isoformat())))
        d += timedelta(days=1)
    return rows


def totals(rows):
    return {"present": sum(1 for r in rows if r["worked"] > 0 and not r["off"]),
            "absent": sum(1 for r in rows if r["status"] == "غياب"),
            "incomplete": sum(1 for r in rows if r["status"] == "بصمة ناقصة"),
            "leave_paid": sum(1 for r in rows if r["leave"] == "paid"),
            "leave_unpaid": sum(1 for r in rows if r["leave"] == "unpaid"),
            "late_days": sum(1 for r in rows if r["late"]), "late_min": sum(r["late"] for r in rows),
            "worked": round(sum(r["worked"] for r in rows), 2), "normal": round(sum(r["normal"] for r in rows), 2),
            "ot": round(sum(r["ot"] for r in rows), 2)}


# ------------------------------------------------------------------ الرواتب
def _fnum(k, d=0.0):
    try:
        return float(db.get(k, str(d)) or d)
    except ValueError:
        return d


def advance_due(code, month):
    idx = int(month[:4]) * 12 + int(month[5:7])
    tot = 0.0
    for a in db.q("SELECT * FROM advances WHERE code=?", (code,)):
        s = int(a["start_month"][:4]) * 12 + int(a["start_month"][5:7])
        if s <= idx < s + max(1, int(a["months"])):
            tot += a["amount"] / max(1, int(a["months"]))
    return round(tot, 2)


def pay_row(emp, month, rows, sm):
    emp = dict(emp)
    t = totals(rows)
    shift = resolve_shift(emp, sm)
    s, dur, ov, bnd = geom(shift)
    exp_h = max(0.01, (dur - int(shift["break_min"] or 0)) / 60.0)
    mult = float(shift["ot_mult"] or 1)
    mdays = int(min(31, max(20, _fnum("month_days", 30))))
    allow = round(float(emp["allowances"] or 0), 2)
    adj = db.one("SELECT * FROM adjustments WHERE code=? AND month=?", (emp["code"], month))
    bonus, ded = (adj["bonus"], adj["deduction"]) if adj else (0.0, 0.0)
    stype = emp["salary_type"] if emp["salary_type"] in SALARY_TYPES else "hourly"
    late_on = db.get("late_deduct", "0") == "1"
    leave_pay = absence_ded = late_ded = 0.0
    if stype == "monthly":
        sal = float(emp["base_salary"] or 0)
        daily = sal / mdays
        hourly = daily / exp_h
        base, rate = round(sal, 2), round(hourly, 4)
        otpay = round(t["ot"] * hourly * mult, 2)
        absence_ded = round((t["absent"] + t["leave_unpaid"]) * daily, 2)
        late_ded = round(t["late_min"] / 60.0 * hourly, 2) if late_on else 0.0
    else:
        rate = float(emp["hourly_rate"] or 0)
        base = round(t["normal"] * rate, 2)
        otpay = round(t["ot"] * rate * mult, 2)
        leave_pay = round(t["leave_paid"] * exp_h * rate, 2)
    adv = advance_due(emp["code"], month)
    insurance = round((base + allow) * _fnum("insurance_pct") / 100.0, 2)
    gross = round(base + otpay + allow + leave_pay + bonus, 2)
    tax = round(max(0.0, gross - insurance - absence_ded - late_ded) * _fnum("tax_pct") / 100.0, 2)
    net = round(gross - absence_ded - late_ded - ded - adv - insurance - tax, 2)
    return {"emp": emp, "t": t, "stype": stype, "rate": rate, "ot_mult": mult, "base": base, "otpay": otpay,
            "allow": allow, "leave_pay": leave_pay, "bonus": bonus, "ded": ded, "absence_ded": absence_ded,
            "late_ded": late_ded, "adv": adv, "insurance": insurance, "tax": tax, "gross": gross,
            "note": adj["note"] if adj else "", "net": net}


def payroll(month, only_code=None, live=False):
    """يرجع (قائمة الرواتب, سجل الاعتماد أو None). الشهر المعتمد يُقرأ من نسخة مجمّدة لا تتأثر بأي تعديل لاحق."""
    run = db.one("SELECT * FROM payroll_runs WHERE month=?", (month,))
    if run and not live:
        pays = json.loads(run["snapshot"])
        return ([p for p in pays if p["emp"]["code"] == only_code] if only_code else pays), run
    d1, d2 = month_bounds(month)
    sm, hol = shifts_map(), holidays_set(d1, d2)
    sql, a = "SELECT * FROM v_emp WHERE active=1", ()
    if only_code:
        sql, a = "SELECT * FROM v_emp WHERE code=?", (only_code,)
    out = []
    for emp in db.q(sql + " ORDER BY CAST(code AS INTEGER), code", a):
        rows = employee_days(emp, d1, d2, sm, hol)
        out.append(pay_row(emp, month, rows, sm) | {"days": rows})
    return out, run


def approve(month, user):
    pays, _ = payroll(month, live=True)
    snap = [{k: v for k, v in p.items() if k != "days"} for p in pays]
    db.x("INSERT INTO payroll_runs(month,status,approved_by,approved_at,total,snapshot) VALUES(?,?,?,?,?,?) "
         "ON CONFLICT(month) DO UPDATE SET status='approved',approved_by=excluded.approved_by,approved_at=excluded.approved_at,"
         "total=excluded.total,snapshot=excluded.snapshot,paid_at=''",
         (month, "approved", user, datetime.now().strftime(TS_FMT), round(sum(p["net"] for p in pays), 2), json.dumps(snap, ensure_ascii=False)))
    return len(pays)


# ------------------------------------------------------------------ حالة اليوم (للوحة)
def today_status():
    now = datetime.now()
    sm = shifts_map()
    hol_today = holidays_set(now.date() - timedelta(days=1), now.date())
    first = defaultdict(list)
    for r in db.q("SELECT code, ts FROM punches WHERE ts>=? ORDER BY ts", ((now - timedelta(days=2)).strftime(TS_FMT),)):
        first[r["code"]].append(datetime.strptime(r["ts"], TS_FMT))
    s = {"emps": 0, "present": 0, "late": 0, "waiting": 0, "leave": 0}
    for e in db.q("SELECT * FROM employees WHERE active=1"):
        s["emps"] += 1
        sh = resolve_shift(e, sm)
        st, dur, ov, bnd = geom(sh)
        d = shift_day(now, sh)
        if d.weekday() in weekend_set(sh) or d.isoformat() in hol_today:
            continue
        if leave_map(e["code"], d, d):
            s["leave"] += 1
            continue
        lo = datetime.combine(d, dtime(0)) + timedelta(minutes=bnd)
        pts = [p for p in first.get(e["code"], []) if p >= lo]
        if pts:
            s["present"] += 1
            if (pts[0] - (datetime.combine(d, dtime(0)) + timedelta(minutes=st))).total_seconds() / 60 > int(sh["grace_min"] or 0):
                s["late"] += 1
        else:
            s["waiting"] += 1
    return s
