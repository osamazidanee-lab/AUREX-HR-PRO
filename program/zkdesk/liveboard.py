"""لوحة الدوام المباشرة (100.16.0): حالة كل موظف الآن + عدّاد ساعات اليوم + ساعات وأيام الدوام من بداية الفترة،
مع تنبيهات: أكمل ساعات اليوم (ذهبي)، اقترب من حد الشهر (برتقالي)، تجاوز حد الشهر (أحمر يومض)، نسي بصمة الخروج، وناقص ساعات.

المنطق هنا بلا واجهة (يُختبر وحده ويُستعمل أيضاً لتطبيق الجوال وتنبيهات تيليجرام)."""
import json
from datetime import date, datetime, timedelta

from . import attendance as A

DEFAULTS = {"live_warn_pct": 90, "live_forgot_hours": 14, "live_under_hours": 8, "live_month_limit": 0}
PERIODS = (("month", "من بداية الشهر"), ("week", "هذا الأسبوع"), ("prev", "الشهر الماضي"))


def cfg(repo):
    out = {}
    for k, d in DEFAULTS.items():
        try:
            out[k] = float(repo.setting(k, "") or d)
        except (TypeError, ValueError):
            out[k] = float(d)
    return out


def limits(repo):
    """حدود شهرية خاصة لموظفين بعينهم: {رقم الموظف الداخلي: ساعات}."""
    try:
        d = json.loads(repo.setting("live_limits", "{}") or "{}")
        return {int(k): float(v) for k, v in d.items() if float(v) > 0}
    except (ValueError, TypeError, AttributeError):
        return {}


def set_limit(repo, emp_id, hours):
    d = limits(repo)
    if hours and float(hours) > 0:
        d[int(emp_id)] = float(hours)
    else:
        d.pop(int(emp_id), None)
    repo.set_setting("live_limits", json.dumps({str(k): v for k, v in d.items()}))


def shift_hours(sh):
    """ساعات العمل المطلوبة بيوم الوردية (النهاية − البداية − الاستراحة)."""
    sh = {**A.DEFAULT_SHIFT, **{k: v for k, v in (sh or {}).items() if v is not None}}
    a, b = A._m(sh["start_t"]), A._m(sh["end_t"])
    if b <= a:
        b += 1440
    return max(0.0, (b - a - int(sh.get("break_min") or 0)) / 60.0)


def _dedupe(ts, gap=60):
    """بصمات اليوم بلا التكرار (الجهاز قد يسجّل نفس البصمة مرتين خلال ثوانٍ)."""
    out = []
    for t in sorted(ts):
        if not out or (t - out[-1]).total_seconds() >= gap:
            out.append(t)
    return out


def period_range(period, today):
    """(الشهر YYYY-MM، من، إلى) لفترة العرض."""
    if period == "prev":
        last = today.replace(day=1) - timedelta(days=1)
        return last.strftime("%Y-%m"), last.replace(day=1), last
    if period == "week":
        start = today - timedelta(days=(today.weekday() + 2) % 7)        # الأسبوع يبدأ السبت
        start = max(start, today.replace(day=1))
        return today.strftime("%Y-%m"), start, today
    return today.strftime("%Y-%m"), today.replace(day=1), today


def snapshot(repo, now=None, period="month", emp_id=None):
    """قائمة بحالة كل موظف نشط. كل عنصر dict (انظر المفاتيح بالأسفل) — لا يعتمد على الواجهة."""
    now = now or datetime.now(); today = now.date()
    c = cfg(repo); lim = limits(repo)
    month, d_from, d_to = period_range(period, today)
    live = period != "prev"
    depts = {d["id"]: d["name_ar"] for d in repo.departments()}
    shifts = {x["id"]: x for x in repo.shifts()}; dflt = next((x for x in shifts.values() if x["active"]), None)
    pats = {x["id"]: x for x in repo.patterns()}
    ctx = {}                                                                      # 100.29.2: الحسابان يتشاركان القراءات الثابتة
    full = A.month_all(repo, month, emp_id, today=today, ctx=ctx)                # الشهر كاملاً: المطلوب الشهري + حد الشهر
    part = full if (d_from.day == 1 and period != "week") else A.month_all(repo, month, emp_id, today=today, d_from=d_from, d_to=d_to, ctx=ctx)
    todayp = {}
    if live:
        t0, t1 = today.isoformat() + " 00:00:00", (today + timedelta(days=1)).isoformat() + " 00:00:00"
        # 100.30.1: موظف واحد (شاشة الدوام بتطبيق الموظف) ← بصماته هو فقط اليوم بدل بصمات كل الشركة
        plist = ([p for x in full for p in repo.punches_of(x["emp"]["code"], t0, t1)] if (emp_id and hasattr(repo, "punches_of"))
                 else repo.punches(t0, t1))
        for p in plist:
            todayp.setdefault(p["code"], []).append(A._parse_ts(p["ts"]))
    by_id = {x["emp"]["id"]: x for x in part}
    out = []
    for x in full:
        e = x["emp"]; px = by_id.get(e["id"], x)
        fn = A.resolver(e, shifts, pats, dflt)

        def hrs(d, fn=fn):                                                 # 100.30.1: وردية اليوم تُحسب مرة لا مرتين
            sh = fn(d)
            return shift_hours(sh) if sh is not None else 0.0
        # ---- المطلوب: أيام العمل المجدولة له (بلا عطل/راحة/إجازات)
        req_month = req_sofar = 0.0; work_days = present_days = 0; dots = []
        for r in x["rows"]:
            d = date.fromisoformat(r["date"]); k = r["kind"]
            if k in ("off", "leave", "unpaid"):
                continue
            if k == "offwork":                                           # عمل في يوم عطلة: يُحسب له حضوراً بلا مطلوب
                if d_from <= d <= d_to:
                    present_days += 1; work_days += 1; dots.append(1)
                continue
            h = hrs(d); req_month += h
            if d_from <= d <= d_to and d <= today:
                req_sofar += h; work_days += 1
                here = k in ("present", "late", "incomplete") or (k == "pending" and e["code"] in todayp)
                present_days += 1 if here else 0
                if d < today or here:
                    dots.append(1 if here else 0)
        # ---- اليوم
        ts = _dedupe(todayp.get(e["code"], [])) if live else []
        trow = next((r for r in x["rows"] if r["date"] == today.isoformat()), None) if live else None
        tk = (trow or {}).get("kind", "")
        sh_today = fn(today) if live else None
        day_req = shift_hours(sh_today) if sh_today is not None else 0.0
        first = ts[0] if ts else None; last = ts[-1] if ts else None
        if ts:
            state = "in" if len(ts) % 2 == 1 else "left"
        elif tk in ("leave", "unpaid"):
            state = "leave"
        elif tk == "off":
            state = "off"
        else:
            state = "none" if live else "past"
        closed = sum(((ts[i + 1] - ts[i]).total_seconds() for i in range(0, len(ts) - 1, 2)), 0.0)   # فترات مكتملة دخول→خروج
        open_from = ts[-1] if state == "in" else None                    # العدّاد الحي يبدأ من آخر دخول
        today_sec = closed + ((now - open_from).total_seconds() if open_from else 0.0)
        late = 0
        if first is not None and sh_today is not None:
            shd = {**A.DEFAULT_SHIFT, **{k: v for k, v in sh_today.items() if v is not None}}
            lm = first.hour * 60 + first.minute - A._m(shd["start_t"])
            late = lm if lm > int(shd["grace_min"]) else 0
        # ---- ساعات الفترة: المحسوبة من محرك الحضور + الجزء الحي من اليوم
        hours = float(px["s"]["hours"])
        if live and ts and d_from <= today <= d_to:
            engine_today = float((trow or {}).get("hours") or 0.0)
            hours += max(0.0, today_sec / 3600.0 - engine_today)
        month_hours = float(x["s"]["hours"]) + (max(0.0, today_sec / 3600.0 - float((trow or {}).get("hours") or 0.0)) if (live and ts) else 0.0)
        limit = lim.get(e["id"]) or (c["live_month_limit"] if c["live_month_limit"] > 0 else req_month)
        over = max(0.0, month_hours - limit) if limit > 0 else 0.0
        pct_month = 100.0 * month_hours / limit if limit > 0 else 0.0
        ot_hour = float(x["pay"].get("ot_rate") or 0.0)                  # أجر ساعة الإضافي كما يحسبه محرك الرواتب (شامل المعامل)
        day_sec_req = day_req * 3600.0
        out.append({
            "id": e["id"], "code": e["code"], "name": e["name"], "dept": depts.get(e.get("dept_id"), "بلا قسم"), "dept_id": e.get("dept_id"),
            "state": state, "first": first, "last": last, "open_from": open_from, "closed_sec": closed, "today_sec": today_sec, "late": late,
            "day_req": day_req, "day_pct": min(999.0, 100.0 * today_sec / day_sec_req) if day_sec_req else 0.0,
            "day_done": bool(day_sec_req and today_sec >= day_sec_req), "day_over_sec": max(0.0, today_sec - day_sec_req) if day_sec_req else 0.0,
            "hours": round(hours, 2), "req_sofar": round(req_sofar, 2), "month_hours": round(month_hours, 2), "limit": round(limit, 2),
            "month_pct": pct_month, "month_over": over > 0.01, "over_hours": round(over, 2),
            "month_warn": (not over > 0.01) and limit > 0 and pct_month >= c["live_warn_pct"],
            "over_cost": round(over * ot_hour, 2),
            "days": present_days, "work_days": work_days, "dots": dots,
            "forgot": state == "in" and today_sec >= c["live_forgot_hours"] * 3600.0,
            "under": round(req_sofar - hours, 2) if (req_sofar - hours) >= c["live_under_hours"] and state != "leave" else 0.0,
            "custom_limit": e["id"] in lim})
    return out


def live_seconds(item, now=None):
    """ثواني دوام اليوم لحظياً (للعدّاد الذي يمشي بلا إعادة حساب من القاعدة)."""
    if item.get("open_from"):
        return item["closed_sec"] + ((now or datetime.now()) - item["open_from"]).total_seconds()
    return item["today_sec"]


def totals(items, now=None):
    ins = [i for i in items if i["state"] == "in"]
    return {"in": len(ins), "left": sum(1 for i in items if i["state"] == "left"), "none": sum(1 for i in items if i["state"] == "none"),
            "leave": sum(1 for i in items if i["state"] == "leave"), "off": sum(1 for i in items if i["state"] == "off"),
            "day_done": sum(1 for i in items if i["day_done"]), "month_over": sum(1 for i in items if i["month_over"]),
            "month_warn": sum(1 for i in items if i["month_warn"]), "forgot": sum(1 for i in items if i["forgot"]),
            "today_sec": sum(live_seconds(i, now) for i in items), "over_cost": round(sum(i["over_cost"] for i in items), 2),
            "over_hours": round(sum(i["over_hours"] for i in items), 2)}


def fmt_hms(sec, seconds=True):
    sec = int(max(0, sec)); h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return "%02d:%02d:%02d" % (h, m, s) if seconds else "%02d:%02d" % (h, m)


SORTS = (("state", "المداومون أولاً"), ("long", "الأطول دواماً اليوم"), ("hours", "الأكثر ساعات بالفترة"), ("alert", "التنبيهات أولاً"), ("name", "الاسم"))
_ORDER = {"in": 0, "left": 1, "none": 2, "leave": 3, "off": 4, "past": 5}


def arrange(items, show="all", dept=None, query="", sort="state", now=None):
    q = (query or "").strip()
    out = [i for i in items if (show == "all" or (show == "in") == (i["state"] == "in")) and (dept in (None, "", 0) or i["dept_id"] == dept)
           and (not q or q in i["name"] or q in str(i["code"]))]
    if sort == "long":
        out.sort(key=lambda i: -live_seconds(i, now))
    elif sort == "hours":
        out.sort(key=lambda i: -i["hours"])
    elif sort == "alert":
        out.sort(key=lambda i: (-(4 * i["month_over"] + 3 * i["forgot"] + 2 * i["month_warn"] + i["day_done"]), _ORDER.get(i["state"], 9), i["name"]))
    elif sort == "name":
        out.sort(key=lambda i: i["name"])
    else:
        out.sort(key=lambda i: (_ORDER.get(i["state"], 9), -live_seconds(i, now), i["name"]))
    return out


STATE_AR = {"in": "داخل الدوام", "left": "غادر", "none": "لم يبصم", "leave": "إجازة", "off": "عطلة / راحة", "past": "—"}


def table(items, now=None, currency="₪"):
    """(الرؤوس، الصفوف) للطباعة والتصدير."""
    heads = ["الرقم", "الموظف", "القسم", "الحالة", "دخول", "دوام اليوم", "ساعات الفترة", "المطلوب", "حد الشهر", "أيام الدوام", "أيام العمل", "تنبيه", "تكلفة الزيادة (%s)" % currency]
    rows = []
    for i in items:
        al = "تجاوز ساعات الشهر (+%g س)" % i["over_hours"] if i["month_over"] else ("نسي بصمة الخروج؟" if i["forgot"] else (
            "اقترب من حد الشهر" if i["month_warn"] else ("أكمل ساعات اليوم" if i["day_done"] else ("ناقص %g س" % i["under"] if i["under"] else ""))))
        rows.append((i["code"], i["name"], i["dept"], STATE_AR.get(i["state"], ""), i["first"].strftime("%H:%M") if i["first"] else "",
                     fmt_hms(live_seconds(i, now), False), i["hours"], i["req_sofar"], i["limit"], i["days"], i["work_days"], al, i["over_cost"] or ""))
    return heads, rows


# ------------------------------------------------------------------ تنبيهات تيليجرام (مرة واحدة لكل حدث)
def new_events(repo, items, now=None):
    """أحداث لم يُبلَّغ عنها بعد: تجاوز الشهر (مرة بالشهر)، أكمل اليوم / نسي الخروج (مرة باليوم)."""
    now = now or datetime.now(); day, month = now.date().isoformat(), now.strftime("%Y-%m")
    try:
        seen = json.loads(repo.setting("live_notified", "{}") or "{}")
    except ValueError:
        seen = {}
    seen = {k: v for k, v in seen.items() if k in (day, month)}             # تنظيف القديم
    ev = []
    for i in items:
        for flag, scope, text in (("month_over", month, "🔴 %s تجاوز ساعات الشهر (%g من %g س) — يستحق أجراً إضافياً" % (i["name"], i["month_hours"], i["limit"])),
                                  ("forgot", day, "❓ %s ما زال عدّاده يعمل منذ %s — ربما نسي بصمة الخروج" % (i["name"], fmt_hms(i["today_sec"], False))),
                                  ("day_done", day, "⏰ %s أكمل ساعات اليوم وما زال في الدوام" % i["name"])):
            if not i.get(flag) or (flag == "day_done" and i["state"] != "in"):
                continue
            key = "%s:%s" % (flag, i["id"])
            if key not in seen.setdefault(scope, []):
                seen[scope].append(key); ev.append(text)
    return ev, seen


def notify(repo, items, now=None, opener=None):
    """يرسل الأحداث الجديدة لتيليجرام المدير (إن كان مضبوطاً ومفعّلاً). يرجع عدد المُرسَل."""
    if (repo.setting("live_telegram", "1") or "1") != "1":
        return 0
    ev, seen = new_events(repo, items, now)
    if not ev:
        return 0
    from . import tgreport
    c = tgreport.conf(repo)
    if not (c["token"] and c["chat"]):
        return 0
    tgreport.send(c["token"], c["chat"], "⏱ <b>لوحة الدوام المباشرة — AUREX HR PRO</b>\n" + "\n".join("• %s" % tgreport.esc(t) for t in ev[:30]), opener)
    repo.set_setting("live_notified", json.dumps(seen))
    return len(ev)


def employee_hours(repo, emp_id, now=None):
    """ملخص ساعات موظف واحد لتطبيق الجوال (شاشة الدوام)."""
    now = now or datetime.now()
    it = next((i for i in snapshot(repo, now, emp_id=emp_id) if i["id"] == emp_id), None)
    if not it:
        return {}
    return {"state": it["state"], "today_sec": int(it["today_sec"]), "open_from": it["open_from"].strftime(A.FMT) if it["open_from"] else "",
            "closed_sec": int(it["closed_sec"]), "day_req_hours": it["day_req"], "day_done": it["day_done"],
            "month_hours": it["month_hours"], "month_required": it["limit"], "required_sofar": it["req_sofar"],
            "days": it["days"], "work_days": it["work_days"], "month_over": it["month_over"], "over_hours": it["over_hours"], "month_warn": it["month_warn"]}
