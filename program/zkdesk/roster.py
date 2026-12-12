# -*- coding: utf-8 -*-
"""100.22.0 — جدول الورديات الذكي: «توزيع تلقائي» لأسبوع كامل.

القواعد:
  • الحد الأدنى من الموظفين لكل وردية (تحدده لكل وردية).
  • الإجازات المعتمدة والعطل الرسمية تُحترم.
  • أيام راحة أسبوعية لكل موظف (افتراضي يوم واحد) — لا أحد يعمل أكثر من 7 − الراحة.
  • راحة كافية بين الورديات: لا وردية صباحية بعد ليلية مباشرة (أقل من 11 ساعة بينهما).
  • العدالة: الليلي ويوم الجمعة يتوزعان على الكل حسب ما أخذه كل موظف في آخر 8 أسابيع.
  • من لم يحتجه الحد الأدنى يأخذ ورديته المعتادة.
النتيجة معاينة قبل الاعتماد، ويمكن تعديل أي خانة."""
import random
from datetime import date, timedelta

from . import attendance as A

MIN_REST_H = 11


def _mins(t):
    try:
        h, m = str(t or "00:00").split(":")[:2]
        return int(h) * 60 + int(m)
    except ValueError:
        return 0


def is_night(sh):
    if not sh:
        return False
    s, e = _mins(sh.get("start_t")), _mins(sh.get("end_t"))
    return e <= s or s >= 18 * 60


def rest_ok(prev_sh, sh):
    """هل الراحة بين نهاية وردية أمس وبداية وردية اليوم كافية؟"""
    if not prev_sh or not sh:
        return True
    end = _mins(prev_sh.get("end_t")) + (1440 if is_night(prev_sh) and _mins(prev_sh.get("end_t")) <= _mins(prev_sh.get("start_t")) else 0)
    start = 1440 + _mins(sh.get("start_t"))
    return start - end >= MIN_REST_H * 60


def week_days(day):
    """الأسبوع يبدأ السبت (مثل جدول الدوام)."""
    start = day - timedelta(days=(day.weekday() + 2) % 7)
    return [start + timedelta(days=i) for i in range(7)]


def history(repo, start, weeks=8):
    """عدد الليالي والجمعات لكل موظف في آخر أسابيع (للعدالة)."""
    a = (start - timedelta(days=7 * weeks)).isoformat(); b = (start - timedelta(days=1)).isoformat()
    shifts = {s["id"]: s for s in repo.shifts()}
    out = {}
    for eid, days in repo.roster_map(a, b).items():
        n = f = 0
        for iso, sid in days.items():
            if sid and is_night(shifts.get(sid)):
                n += 1
            if sid and date.fromisoformat(iso).weekday() == 4:
                f += 1
        out[eid] = {"night": n, "fri": f}
    return out


def generate(repo, day, min_staff=None, rest_days=1, emp_ids=None, seed=None):
    """← {days:[iso], grid:{emp_id:{iso: shift_id|0|'leave'|'holiday'}}, warnings:[...], counts:{iso:{sid:n}}}"""
    rnd = random.Random(seed)
    days = week_days(day)
    shifts = {s["id"]: s for s in repo.shifts() if s.get("active", 1)}
    allsh = {s["id"]: s for s in repo.shifts()}
    pats = {p["id"]: p for p in repo.patterns()}
    dflt = next(iter(shifts.values()), None)
    emps = [e for e in repo.employees() if not emp_ids or e["id"] in emp_ids]
    hol = {h["day"]: h["name"] for h in repo.holidays()}
    lm = repo.leave_map()
    hist = history(repo, days[0])
    min_staff = {int(k): int(v) for k, v in (min_staff or {}).items() if int(v or 0) > 0 and int(k) in shifts}
    max_work = 7 - max(0, min(6, int(rest_days)))
    grid = {e["id"]: {} for e in emps}
    worked = {e["id"]: 0 for e in emps}
    night_cnt = {e["id"]: hist.get(e["id"], {}).get("night", 0) for e in emps}
    fri_cnt = {e["id"]: hist.get(e["id"], {}).get("fri", 0) for e in emps}
    home = {e["id"]: A._resolver(e, allsh, pats, dflt) for e in emps}
    warnings = []
    prev = {e["id"]: None for e in emps}
    # كم يوم متبقٍّ لكل موظف (لتوزيع الراحة بذكاء)
    avail_days = {e["id"]: sum(1 for d in days if d.isoformat() not in hol and d.isoformat() not in lm.get(e["id"], {})) for e in emps}
    for di, d in enumerate(days):
        iso = d.isoformat(); left_days = 7 - di
        free = []
        for e in emps:
            if iso in hol:
                grid[e["id"]][iso] = "holiday"
            elif iso in lm.get(e["id"], {}):
                grid[e["id"]][iso] = "leave"
            else:
                free.append(e)
        if iso in hol:
            prev = {k: None for k in prev}; continue
        taken = set()
        order = sorted(min_staff.items(), key=lambda kv: (not is_night(shifts[kv[0]]), -kv[1]))       # الليلي أولاً (الأصعب)
        for sid, need in order:
            sh = shifts[sid]
            cand = [e for e in free if e["id"] not in taken and worked[e["id"]] < max_work and rest_ok(prev[e["id"]], sh)]
            cand.sort(key=lambda e: (night_cnt[e["id"]] if is_night(sh) else 0, fri_cnt[e["id"]] if d.weekday() == 4 else 0,
                                     worked[e["id"]], -(avail_days[e["id"]]), rnd.random()))
            got = cand[:need]
            for e in got:
                grid[e["id"]][iso] = sid; taken.add(e["id"]); worked[e["id"]] += 1
                if is_night(sh):
                    night_cnt[e["id"]] += 1
                if d.weekday() == 4:
                    fri_cnt[e["id"]] += 1
            if len(got) < need:
                warnings.append("%s %s: «%s» يحتاج %d ومتاح %d" % (A.DAYS_AR[d.weekday()], iso, sh.get("name", ""), need, len(got)))
        for e in free:
            if e["id"] in taken:
                continue
            must_rest_left = (max_work - worked[e["id"]])
            own = home[e["id"]](d)
            if worked[e["id"]] >= max_work or own is None or (not min_staff and A.is_weekend(d, own)):
                grid[e["id"]][iso] = 0; continue
            if must_rest_left < left_days and d.weekday() == 4 and min_staff:
                grid[e["id"]][iso] = 0; continue                      # راحة الجمعة لمن لا يحتاجه الحد الأدنى
            if not rest_ok(prev[e["id"]], own) and min_staff:
                grid[e["id"]][iso] = 0; continue
            sid = own.get("id") if own.get("id") in shifts else (dflt or {}).get("id")
            grid[e["id"]][iso] = sid or 0
            if sid:
                worked[e["id"]] += 1
        for e in emps:
            v = grid[e["id"]].get(iso)
            prev[e["id"]] = shifts.get(v) if isinstance(v, int) and v else None
    # ضمان أيام الراحة: من بقي بلا راحة كافية تُحوَّل أيامه ذات الفائض لراحة
    counts = _counts(grid, days, shifts)
    for e in emps:
        rests = sum(1 for d in days if grid[e["id"]].get(d.isoformat()) in (0, "leave", "holiday"))
        need_rest = max(0, int(rest_days) - rests)
        for d in sorted(days, key=lambda x: -_surplus(counts, x.isoformat(), grid[e["id"]].get(x.isoformat()), min_staff)):
            if need_rest <= 0:
                break
            v = grid[e["id"]].get(d.isoformat())
            if isinstance(v, int) and v and _surplus(counts, d.isoformat(), v, min_staff) > 0:
                grid[e["id"]][d.isoformat()] = 0; counts[d.isoformat()][v] -= 1; need_rest -= 1
    return {"days": [d.isoformat() for d in days], "grid": grid, "warnings": warnings, "counts": _counts(grid, days, shifts),
            "names": {e["id"]: e.get("name") or e.get("name_ar", "") for e in emps}, "shifts": {k: v.get("name", "") for k, v in shifts.items()}}


def _counts(grid, days, shifts):
    out = {d.isoformat(): {sid: 0 for sid in shifts} for d in days}
    for g in grid.values():
        for iso, v in g.items():
            if isinstance(v, int) and v and v in out.get(iso, {}):
                out[iso][v] += 1
    return out


def _surplus(counts, iso, sid, min_staff):
    if not (isinstance(sid, int) and sid):
        return -99
    return counts.get(iso, {}).get(sid, 0) - min_staff.get(sid, 0)


def apply(repo, plan, emp_ids=None):
    cells = []
    for eid, g in plan["grid"].items():
        for iso, v in g.items():
            if isinstance(v, int):
                cells.append((int(eid), iso, v))
    repo.save_roster(cells, plan["days"][0], plan["days"][-1], emp_ids or [int(k) for k in plan["grid"]])
    return len(cells)
