"""تقارير فهرس الحضور (بلا واجهة): يوم بيوم، ملخص لكل موظف، مصفوفة ساعات، سجل بصمات — لموظف أو مجموعة أو الكل."""
from datetime import timedelta
from . import attendance as A, errands

DETAIL = ["التاريخ", "اليوم", "الوردية", "دخول", "خروج", "الساعات", "تأخير (د)", "خروج مبكر (د)", "إضافي (س)", "الحالة"]
SUMMARY = ["الرقم", "الموظف", "أيام حضور", "غياب", "أيام تأخير", "تأخير (د)", "خروج مبكر (د)", "الساعات", "إضافي (س)", "إجازات"]
LOG = ["الوقت", "الموظف", "القسم", "الجهاز", "الحالة"]
KIND_AR = {"in": "دخول", "out": "خروج", "midout": "خروج بإذن", "midin": "عودة من إذن", "mid": "حركة إضافية"}
# تلوين البصمات اليدوية: أخضر = دخول وخروج يدويان، أصفر = خروج يدوي (الدخول من الجهاز)، أحمر = بصمة يدوية وحيدة (غياب سُجّل يدوياً)
MAN_COL = {"man_full": "#16a34a", "man_exit": "#ca8a04", "man_only": "#dc2626"}
MAN_AR = {"man_full": "يدوي كامل", "man_exit": "خروج يدوي", "man_only": "بصمة يدوية وحيدة"}
DEV_PALETTE = ("#2563EB", "#16a34a", "#d97706", "#7c3aed", "#0d9488", "#dc2626", "#db2777", "#0891b2")
KIND_COL = {"in": "#16a34a", "out": "#2563EB", "midout": "#ca8a04", "midin": "#0d9488", "mid": "#ca8a04"}
LOG_LIMIT = 5000


def build(repo, kind, ids, a, b):
    """ids: None = كل الموظفين النشطين. يعيد {headers, rows, kinds, totals, count, truncated}."""
    emps = repo.employees()
    if ids is not None:
        wanted = set(ids); emps = [e for e in emps if e["id"] in wanted]
    start, end = a.isoformat() + " 00:00:00", (b + timedelta(days=1)).isoformat() + " 00:00:00"
    devs = {d["id"]: d["name"] for d in repo.devices()}; dev_col = {i: DEV_PALETTE[n % len(DEV_PALETTE)] for n, i in enumerate(sorted(devs))}
    shifts = {s["id"]: s for s in repo.shifts()}; dflt = next((s for s in shifts.values() if s["active"]), None)
    pats = {p["id"]: p for p in repo.patterns()}; hol = {h["day"]: h["name"] for h in repo.holidays()}; leaves = repo.leave_map()
    emap = errands.private_map(repo)
    by_code, flags = {}, {}
    for p in repo.punches(start, A.extend_end(end)):
        by_code.setdefault(p["code"], []).append(p["ts"])
        flags.setdefault((p["code"], str(p["ts"])[:10]), []).append((str(p["ts"])[:19], p.get("source") == "manual", p.get("device_id")))
    multi = len({f[2] for v in flags.values() for f in v if not f[1]}) > 1
    totals = dict.fromkeys(("present", "absent", "late_days", "hours", "ot"), 0)
    per = []
    for e in emps:
        rows, s = A.range_rows(A.resolver(e, shifts, pats, dflt), by_code.get(e["code"], []), a, b, hol, None, leaves.get(e["id"]), emap.get(e["id"]))
        for k in totals:
            totals[k] += s[k]
        per.append((e, rows, s))
    out = {"kinds": None, "totals": totals, "count": len(emps), "truncated": False}
    if kind == "detail":
        many = len(emps) != 1
        out["headers"] = (["الموظف"] if many else []) + DETAIL + (["الجهاز"] if multi else [])
        out["rows"], out["kinds"] = [], []
        for e, rows, _ in per:
            for r in rows:
                fl = sorted(flags.get((e["code"], r["date"]), []))
                mk = ""
                if fl and any(f[1] for f in fl):
                    mk = "man_full" if all(f[1] for f in fl) and len(fl) > 1 else "man_only" if len(fl) == 1 else "man_exit" if fl[-1][1] else "man_full"
                status = r["status"] + (" — %s" % MAN_AR[mk] if mk else "")
                line = (r["date"], r["day"], r["shift"], r["first"], r["last"], r["hours"] or "", r["late"] or "", r["early"] or "", r["ot"] or "", status)
                if multi:
                    names = []
                    for f in fl:
                        n = "يدوي" if f[1] else devs.get(f[2], "")
                        if n and n not in names:
                            names.append(n)
                    line += (" ← ".join(names),)
                out["rows"].append(((e["name"],) if many else ()) + line); out["kinds"].append(mk or r["kind"])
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
        out["colors"] = [dev_col.get(r.get("device_id")) for r in log]
        out["legend"] = [(devs[i], dev_col[i]) for i in sorted(devs)] if len(devs) > 1 else []
    return out
