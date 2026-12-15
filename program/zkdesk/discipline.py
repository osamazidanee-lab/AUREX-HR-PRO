"""درجة الانضباط الشهرية (100.38.0): علامة من 100 لكل موظف من حضوره بالشهر، مع ترتيب وموظف الشهر.

بتنحسب من أيام الدوام اللي مرّت بس (بدون العطل والراحة والإجازات المعتمدة وأيام الشهر الجاية):
  - الحضور      50 نقطة: حصة أيام الحضور من أيام الدوام (البصمة الناقصة بنص يوم، والغياب صفر).
  - الوصول بالوقت 30 نقطة: حصة أيام الحضور بدون تأخير، وكل ساعة تأخير بالشهر بتنقص نقطة كمان (لحد 10).
  - الانصراف     20 نقطة: حصة أيام الحضور بدون خروج مبكر.
موظف الشهر = الأعلى درجة من اللي اشتغلوا نص أيام الدوام عالأقل؛ والتعادل بينحسم بأقل دقائق تأخير ثم أكثر ساعات عمل."""

from datetime import date

W_ATT, W_LATE, W_EARLY = 50.0, 30.0, 20.0
LATE_HOUR_PENALTY, LATE_PENALTY_MAX = 1.0, 10.0
MIN_SHARE = 0.5                    # أقل حصة من أيام الدوام ليدخل الموظف بمنافسة موظف الشهر

COUNTED = ("present", "late", "absent", "incomplete")
GRADES = ((90, "ممتاز"), (80, "جيد جداً"), (70, "جيد"), (60, "مقبول"), (0, "ضعيف"))


def grade(score):
    if score is None:
        return "—"
    return next(t for lim, t in GRADES if score >= lim)


def score_rows(rows, today=None):
    """درجة موظف من صفوف شهره (attendance). يرجع قاموس الدرجة وتفاصيلها، والدرجة None إن ما في أيام دوام مرّت.
    اليوم الحالي ما بيدخل إلا إذا خلص (بصمة دخول بس اليوم = لسا بالدوام، مش بصمة ناقصة)."""
    t = (today or date.today()).isoformat()
    days = present = half = absent = late_days = early_days = 0
    late_min = early_min = 0
    hours = 0.0
    for r in rows:
        k = r.get("kind")
        if k not in COUNTED or (k == "incomplete" and str(r.get("date", "")) >= t):
            continue
        days += 1
        if k == "absent":
            absent += 1; continue
        if k == "incomplete":
            half += 1; continue
        present += 1
        hours += float(r.get("hours") or 0)
        if r.get("late"):
            late_days += 1; late_min += int(r["late"])
        if r.get("early"):
            early_days += 1; early_min += int(r["early"])
    out = {"days": days, "present": present, "incomplete": half, "absent": absent, "late_days": late_days, "late_min": late_min,
           "early_days": early_days, "early_min": early_min, "hours": round(hours, 2), "score": None, "att": 0.0, "time": 0.0, "leave": 0.0}
    if not days:
        return out
    att = W_ATT * (present + 0.5 * half) / days
    tm = W_LATE * (1 - late_days / present) if present else 0.0
    tm = max(0.0, tm - min(LATE_PENALTY_MAX, LATE_HOUR_PENALTY * late_min / 60.0))
    lv = W_EARLY * (1 - early_days / present) if present else 0.0
    out.update(att=round(att, 1), time=round(tm, 1), leave=round(lv, 1), score=int(round(att + tm + lv)))
    return out


def ranking(month_data, today=None):
    """ترتيب الشهر من نتيجة attendance.month_all: [{emp, rank, score, grade, eligible, ...تفاصيل}] الأعلى أول.
    اللي ما إلهم أيام دوام بالشهر (إجازة كاملة مثلاً) بييجوا بالآخر بدون ترتيب."""
    items = []
    for x in month_data:
        d = score_rows(x["rows"], today)
        e = x["emp"]
        items.append({"emp": e, "name": e.get("name", ""), "code": e.get("code", ""), "dept_id": e.get("dept_id"), **d, "grade": grade(d["score"])})
    most = max((i["days"] for i in items), default=0)
    for i in items:
        i["eligible"] = i["score"] is not None and most > 0 and i["days"] >= most * MIN_SHARE
    scored = sorted((i for i in items if i["score"] is not None), key=lambda i: (-i["score"], i["late_min"], -i["hours"], i["name"]))
    rank, prev = 0, None
    for n, i in enumerate(scored, 1):
        key = (i["score"], i["late_min"])
        if key != prev:
            rank, prev = n, key
        i["rank"] = rank
    rest = sorted((i for i in items if i["score"] is None), key=lambda i: i["name"])
    for i in rest:
        i["rank"] = None
    return scored + rest


def employee_of_month(ranked):
    return next((i for i in ranked if i.get("eligible")), None)


def summary(ranked):
    """أرقام عامة للشهر: متوسط الدرجة، وعدد كل تقدير."""
    sc = [i["score"] for i in ranked if i["score"] is not None]
    by = {}
    for i in ranked:
        if i["score"] is not None:
            by[i["grade"]] = by.get(i["grade"], 0) + 1
    return {"count": len(sc), "avg": round(sum(sc) / len(sc), 1) if sc else None, "grades": by}
