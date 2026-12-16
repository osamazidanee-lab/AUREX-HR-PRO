# -*- coding: utf-8 -*-
"""100.22.0 — التحليلات الذكية والتنبؤية (كلها محلية، بلا إنترنت):
  • نسبة الالتزام الشهرية ومقارنتها بالشهر السابق.
  • خريطة التأخير: يوم الأسبوع × ساعة الوصول.
  • الأكثر تأخيراً وغياباً مع التكلفة.
  • توقّع ساعات وتكلفة الإضافي لآخر الشهر وللأشهر القادمة (متوسط مرجّح + المعدل الحالي).
  • مؤشر خطر الاستقالة لكل موظف مع الأسباب (غياب/تأخير متزايد، إجازات بلا راتب، إنذارات، أقدمية).
النتيجة تُحفظ مؤقتاً 10 دقائق لأن حساب عدة أشهر ثقيل مع بيانات كبيرة."""
import time
from datetime import date, datetime

from . import attendance as A

DAYS = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
HOURS = list(range(6, 19))
_cache = {}


def prev_month(m, k=1):
    y, mo = int(m[:4]), int(m[5:7]) - k
    while mo < 1:
        mo += 12; y -= 1
    return "%04d-%02d" % (y, mo)


TTL = 600
_CAP = 3                     # 100.37.2: أشهر خام بالذاكرة كحد أقصى (الحالي + السابق للخريطة) — باقي الأشهر ملخّصات صغيرة
_scache = {}


def _prune(c, cap):
    """100.37.2: الذاكرة المؤقتة ما كانت تنمسح أبداً: كل يوم جديد (أو كل قاعدة) يضيف 6 أشهر خام كاملة لكل الموظفين
    (عشرات الميجابايتات) — والسيرفر شغّال أسابيع بلا إغلاق ← الذاكرة تكبر كل يوم. هلق المنتهي يُمسح والعدد محدود."""
    now = time.time()
    for k in [k for k, v in c.items() if now - v[0] >= TTL]:
        del c[k]
    while len(c) > cap:
        del c[min(c, key=lambda k: c[k][0])]


def _month(repo, m, today=None, ctx=None):
    key = (id(repo), m, (today or date.today()).isoformat())
    c = _cache.get(key)
    if c and time.time() - c[0] < TTL:
        return c[1]
    data = A.month_all(repo, m, today=today, ctx=ctx)
    _cache[key] = (time.time(), data); _prune(_cache, _CAP)
    return data


def _summary(repo, m, today=None, ctx=None):
    """ملخّص شهر سابق (صغير) بدل الاحتفاظ بصفوف كل الموظفين لكل يوم — نفس النتيجة، ذاكرة أقل بكثير."""
    key = (id(repo), m, (today or date.today()).isoformat())
    c = _scache.get(key)
    if c and time.time() - c[0] < TTL:
        return c[1]
    hit = _cache.get(key)
    data = month_summary(hit[1] if hit and time.time() - hit[0] < TTL else A.month_all(repo, m, today=today, ctx=ctx))
    _scache[key] = (time.time(), data); _prune(_scache, 64)
    return data


def month_summary(rows_all):
    """← {present, late, absent, compliance, late_min, ot_hours, ot_cost, net, per:{emp_id: {...}}}"""
    tot = {"present": 0, "late": 0, "absent": 0, "late_min": 0, "ot_hours": 0.0, "ot_cost": 0.0, "net": 0.0, "per": {}}
    for r in rows_all:
        e, rows, pay = r["emp"], r["rows"], r["pay"]
        p = sum(1 for x in rows if x["kind"] == "present"); l = sum(1 for x in rows if x["kind"] == "late")
        ab = sum(1 for x in rows if x["kind"] == "absent"); lm = sum(x["late"] for x in rows)
        unpaid = sum(1 for x in rows if x["kind"] == "unpaid")
        ot_cost = float(pay.get("ot_pay", 0)) + float(pay.get("ot_manual", 0))
        tot["present"] += p; tot["late"] += l; tot["absent"] += ab; tot["late_min"] += lm
        tot["ot_hours"] += float(r["s"].get("ot", 0)); tot["ot_cost"] += ot_cost; tot["net"] += float(pay.get("net", 0))
        tot["per"][e["id"]] = {"name": e.get("name") or e.get("name_ar", ""), "dept_id": e.get("dept_id"), "late_n": l, "late_min": lm, "absent": ab,
                               "unpaid": unpaid, "ot": float(r["s"].get("ot", 0)), "ot_cost": round(ot_cost, 2), "days": p + l,
                               "late_cost": round(lm / 60.0 * _hour_rate(e, r), 2), "hire": e.get("hire_date", "")}
    worked = tot["present"] + tot["late"] + tot["absent"]
    tot["compliance"] = round(100.0 * tot["present"] / worked, 1) if worked else 100.0
    tot["ot_cost"] = round(tot["ot_cost"], 2); tot["ot_hours"] = round(tot["ot_hours"], 1); tot["net"] = round(tot["net"], 2)
    return tot


def _hour_rate(e, r):
    try:
        if (e.get("salary_type") or "hourly") == "hourly":
            return float(e.get("hourly_rate") or 0)
        # 100.39.1: سجل الوردية ما فيه "hours"، فكانت دايماً 8 — صارت من وقت البداية والنهاية والاستراحة زي كشف الرواتب
        sh = r["shift"] or {}
        try:
            h = max(0.25, (((A._m(sh["end_t"]) - A._m(sh["start_t"])) % 1440 or 1440) - int(sh.get("break_min") or 0)) / 60)
        except (KeyError, TypeError, ValueError):
            h = 8.0
        wd = max(1, r["s"].get("work_days", 26))
        return float(e.get("base_salary") or 0) / wd / h
    except Exception:
        return 0.0


def heatmap(rows_all):
    """عدد مرات التأخير: {(weekday, hour): n} — weekday حسب date.weekday()."""
    out = {}
    for r in rows_all:
        for x in r["rows"]:
            if x["kind"] == "late" and x.get("first"):
                d = date.fromisoformat(x["date"]); h = int(x["first"][:2])
                out[(d.weekday(), h)] = out.get((d.weekday(), h), 0) + 1
    return out


def top(per, key, n=5):
    rows = sorted(((v[key], k, v) for k, v in per.items() if v.get(key)), key=lambda t: -t[0])[:n]
    return [dict(v, id=k) for _, k, v in rows]


def forecast_ot(history, cur_hours, cur_cost, elapsed, total):
    """history: [(hours, cost)] للأشهر السابقة (الأقدم أولاً). يرجع توقّع آخر الشهر الحالي + 3 أشهر قادمة."""
    if total <= 0:
        total = 1
    run_h = cur_hours / max(1, elapsed) * total if elapsed else 0.0
    run_c = cur_cost / max(1, elapsed) * total if elapsed else 0.0
    if history:
        w = list(range(1, len(history) + 1)); sw = float(sum(w))
        avg_h = sum(h * k for (h, _), k in zip(history, w)) / sw
        avg_c = sum(c * k for (_, c), k in zip(history, w)) / sw
    else:
        avg_h, avg_c = run_h, run_c
    k = min(1.0, elapsed / float(total)) if total else 0
    end_h = round(k * run_h + (1 - k) * avg_h, 1); end_c = round(k * run_c + (1 - k) * avg_c, 2)
    trend = 0.0
    if len(history) >= 2 and history[0][1] > 0:
        trend = (history[-1][1] - history[0][1]) / max(1, len(history) - 1) / history[0][1]
    trend = max(-0.15, min(0.15, trend))
    nxt = [round(end_c * (1 + trend) ** (i + 1), 2) for i in range(3)]
    return {"end_hours": end_h, "end_cost": end_c, "next": nxt, "trend_pct": round(trend * 100, 1)}


def attrition(cur, prevs, warnings=None, today=None):
    """مؤشر خطر الاستقالة 0-100 لكل موظف مع الأسباب. cur/prevs: per من month_summary."""
    today = today or date.today(); warnings = warnings or {}
    out = []
    for eid, v in cur.items():
        score, why = 0, []
        hist = [p.get(eid) for p in prevs if p.get(eid)]
        ab_avg = sum(h["absent"] for h in hist) / len(hist) if hist else 0
        lt_avg = sum(h["late_n"] for h in hist) / len(hist) if hist else 0
        if v["absent"] >= 2 and v["absent"] > ab_avg * 1.5:
            score += 30; why.append("غياب متزايد (%d مقابل %.1f)" % (v["absent"], ab_avg))
        if v["late_n"] >= 3 and v["late_n"] > lt_avg * 1.5:
            score += 20; why.append("تأخير متزايد")
        if v["unpaid"] + sum(h.get("unpaid", 0) for h in hist) >= 2:
            score += 20; why.append("إجازات بلا راتب")
        if warnings.get(eid):
            score += min(20, 10 * warnings[eid]); why.append("إنذارات (%d)" % warnings[eid])
        try:
            yrs = (today - date.fromisoformat(v.get("hire") or "")).days / 365.0
            if 1.5 <= yrs <= 3.5:
                score += 10; why.append("فترة شائعة للتنقل (%.1f سنة)" % yrs)
        except ValueError:
            pass
        if v["ot"] > 30:
            score += 10; why.append("إرهاق: إضافي %.0f س" % v["ot"])
        if score >= 30:
            out.append({"id": eid, "name": v["name"], "score": min(100, score), "level": "عالي" if score >= 60 else "متوسط", "why": why})
    return sorted(out, key=lambda x: -x["score"])


def _workdays_progress(month, today):
    """(أيام العمل المنقضية، أيام عمل الشهر) — بدون أيام الجمعة."""
    a, b = A.month_range(month)
    days = [date.fromordinal(a.toordinal() + i) for i in range((b - a).days + 1)]
    work = [d for d in days if d.weekday() != 4]
    return sum(1 for d in work if d <= today), len(work)


def warnings_count(repo):
    try:
        return {r["emp_id"]: int(r["n"]) for r in repo.db.q("SELECT emp_id, COUNT(*) AS n FROM hr_warnings GROUP BY emp_id")}
    except Exception:
        return {}


def build(repo, month=None, months_back=5, today=None):
    """التقرير الكامل للصفحة والجوال والمساعد."""
    today = today or date.today(); month = month or today.strftime("%Y-%m")
    ctx = {}                                          # 100.29.2: البيانات الثابتة تُقرأ مرة واحدة لكل الأشهر
    cur_rows = _month(repo, month, today, ctx)
    cur = month_summary(cur_rows)
    prevs = [_summary(repo, prev_month(month, k), today, ctx) for k in range(months_back, 0, -1)]
    last = prevs[-1] if prevs else None
    el, tot = _workdays_progress(month, today)
    fc = forecast_ot([(p["ot_hours"], p["ot_cost"]) for p in prevs if p["ot_hours"] or p["ot_cost"]], cur["ot_hours"], cur["ot_cost"], el, tot)
    hm = heatmap(cur_rows) if sum(1 for _ in cur_rows) else {}
    if not hm and last is not None:
        hm = heatmap(_month(repo, prev_month(month), today))
    peak = max(((sum(n for (wd, _), n in hm.items() if wd == d), d) for d in range(7)), default=(0, None))
    return {"month": month, "compliance": cur["compliance"], "compliance_prev": last["compliance"] if last else None,
            "late_total": cur["late"], "absent_total": cur["absent"], "ot_hours": cur["ot_hours"], "ot_cost": cur["ot_cost"],
            "forecast": fc, "history": [{"month": prev_month(month, k), "ot_hours": p["ot_hours"], "ot_cost": p["ot_cost"], "compliance": p["compliance"]}
                                        for k, p in zip(range(months_back, 0, -1), prevs)],
            "heatmap": {"%d:%d" % k: v for k, v in hm.items()}, "peak_day": DAYS[peak[1]] if peak[0] else "",
            "top_late": top(cur["per"], "late_min"), "top_absent": top(cur["per"], "absent"), "top_ot": top(cur["per"], "ot"),
            "risk": attrition(cur["per"], [p["per"] for p in prevs], warnings_count(repo), today),
            "generated": datetime.now().strftime("%Y-%m-%d %H:%M")}
