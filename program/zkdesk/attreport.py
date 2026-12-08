"""تقارير فهرس الحضور (بلا واجهة): يوم بيوم، ملخص لكل موظف، مصفوفة ساعات، سجل بصمات — لموظف أو مجموعة أو الكل."""
from datetime import timedelta
from . import attendance as A

DETAIL = ["التاريخ", "اليوم", "الوردية", "دخول", "خروج", "الساعات", "تأخير (د)", "خروج مبكر (د)", "إضافي (س)", "الحالة"]
SUMMARY = ["الرقم", "الموظف", "أيام حضور", "غياب", "أيام تأخير", "تأخير (د)", "خروج مبكر (د)", "الساعات", "إضافي (س)", "إجازات"]
LOG = ["الوقت", "الموظف", "القسم", "الجهاز", "الحالة"]
KIND_AR = {"in": "دخول", "out": "خروج", "midout": "خروج بإذن", "midin": "عودة من إذن", "mid": "حركة إضافية"}
KIND_COL = {"in": "#16a34a", "out": "#2563EB", "midout": "#ca8a04", "midin": "#0d9488", "mid": "#ca8a04"}
LOG_LIMIT = 5000


def build(repo, kind, ids, a, b):
    """ids: None = كل الموظفين النشطين. يعيد {headers, rows, kinds, totals, count, truncated}."""
    emps = repo.employees()
    if ids is not None:
        wanted = set(ids); emps = [e for e in emps if e["id"] in wanted]
    start, end = a.isoformat() + " 00:00:00", (b + timedelta(days=1)).isoformat() + " 00:00:00"
    shifts = {s["id"]: s for s in repo.shifts()}; dflt = next((s for s in shifts.values() if s["active"]), None)
    pats = {p["id"]: p for p in repo.patterns()}; hol = {h["day"]: h["name"] for h in repo.holidays()}; leaves = repo.leave_map()
    by_code = {}
    for p in repo.punches(start, end):
        by_code.setdefault(p["code"], []).append(p["ts"])
    totals = dict.fromkeys(("present", "absent", "late_days", "hours", "ot"), 0)
    per = []
    for e in emps:
        rows, s = A.range_rows(A.resolver(e, shifts, pats, dflt), by_code.get(e["code"], []), a, b, hol, None, leaves.get(e["id"]))
        for k in totals:
            totals[k] += s[k]
        per.append((e, rows, s))
    out = {"kinds": None, "totals": totals, "count": len(emps), "truncated": False}
    if kind == "detail":
        many = len(emps) != 1
        out["headers"] = (["الموظف"] if many else []) + DETAIL
        out["rows"], out["kinds"] = [], []
        for e, rows, _ in per:
            for r in rows:
                line = (r["date"], r["day"], r["shift"], r["first"], r["last"], r["hours"] or "", r["late"] or "", r["early"] or "", r["ot"] or "", r["status"])
                out["rows"].append(((e["name"],) if many else ()) + line); out["kinds"].append(r["kind"])
    elif kind == "summary":
        out["headers"] = SUMMARY
        out["rows"] = [(e["code"], e["name"], s["present"], s["absent"], s["late_days"], s["late_min"], s["early_min"], round(s["hours"], 2), round(s["ot"], 2),
                        s["leave_days"] + s["unpaid_days"]) for e, _, s in per]
        if len(per) > 1:
            cols = list(zip(*out["rows"]))[2:]
            out["rows"].append(("", "الإجمالي") + tuple(round(sum(c), 2) for c in cols))
    elif kind == "matrix":
        days = [a + timedelta(days=i) for i in range((b - a).days + 1)]
        out["headers"] = ["اسم الموظف"] + [d.strftime("%d/%m") for d in days]
        out["rows"] = []
        for e, rows, _ in per:
            hours = {r["date"]: r["hours"] or 0 for r in rows}
            out["rows"].append([e["name"]] + ["%g" % hours.get(d.isoformat(), 0) for d in days])
    else:
        out["headers"] = LOG
        if ids is None:
            log = repo.punch_log(start, end, None, limit=LOG_LIMIT)
            out["truncated"] = len(log) >= LOG_LIMIT
        else:
            log = []
            for e in emps:
                part = repo.punch_log(start, end, e["id"], limit=LOG_LIMIT)
                out["truncated"] = out["truncated"] or len(part) >= LOG_LIMIT
                log += part
            log.sort(key=lambda r: r["ts"], reverse=True)
        out["rows"] = [(r["ts"], r["name"], r["dept"], r["device"], KIND_AR.get(r["kind"], "")) for r in log]
        out["kinds"] = [r["kind"] for r in log]
    return out
