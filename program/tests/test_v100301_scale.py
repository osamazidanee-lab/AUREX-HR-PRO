"""100.30.1 — 5000 موظف: كل تسريع يعطي نفس النتيجة حرفياً (نقارن بالطريق القديم البطيء)، ونقيس عدد/شكل الاستعلامات لا الزمن."""
import os, sys
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from test_v100292_speed import Spy, mk                                  # noqa: E402
from zkdesk import appctl, attendance as A, errands, health, i18n, liveboard, mobile, summary   # noqa: E402

MONTH = "2026-11"
TODAY = date(2026, 12, 13)


def _with_deductions(r, paid=False):
    """استراحات من الجوال (2/3) على أيام متتالية منها استراحة بلا رجوع، وإذن خروج بلا رجوع آخر يوم من الشهر السابق،
    ومشوار خاص — حالات تعبر حدود الأيام والأشهر."""
    appctl.set_cfg(r, {"break_paid": 1 if paid else 0, "break_over_late": 1, "break_count": 1, "break_min": 15})
    rows = [("1", "2026-11-05 12:00:00", 1, 2), ("1", "2026-11-05 12:40:00", 1, 3),
            ("1", "2026-11-06 12:00:00", 1, 2),                                   # بلا رجوع: حتى نهاية اليوم
            ("1", "2026-11-07 12:00:00", 1, 3),                                   # رجوع يتيم (يوم آخر)
            ("4", "2026-10-31 15:00:00", 1, 4),                                   # إذن بلا رجوع آخر يوم من أكتوبر
            ("4", "2026-11-01 09:00:00", 1, 5), ("4", "2026-11-02 11:00:00", 1, 4), ("4", "2026-11-02 11:20:00", 1, 5),
            ("4", "2026-11-30 15:00:00", 1, 4), ("4", "2026-12-01 09:00:00", 1, 5)]
    r.add_punches(1, rows[:4], source="mobile"); r.add_punches(1, rows[4:])
    r.db.insert("errands", {"emp_id": 3, "day": "2026-11-09", "kind": "private", "place": "x", "expected": "12:00", "note": "", "status": "done",
                            "out_ts": "2026-11-09 10:00:00", "back_ts": "2026-11-09 10:45:00", "created": "2026-11-09 09:00:00", "decided_by": ""})
    return r


def _strip(res):
    return [(x["emp"]["id"], x["rows"], x["s"], x["x"], x["pay"]) for x in res]


def _days(m, a, b):
    return {eid: {d: v for d, v in days.items() if a.isoformat() <= d <= b.isoformat()} for eid, days in m.items()}


def _nonempty(m):
    return {k: v for k, v in m.items() if v}


def test_private_map_window_matches_full_history():
    for paid in (False, True):
        r = _with_deductions(mk(5), paid)
        full = errands.private_map(r)
        for a, b in ((date(2026, 11, 1), date(2026, 11, 30)), (date(2026, 11, 6), date(2026, 11, 6)), (date(2026, 10, 31), date(2026, 11, 2)),
                     (date(2026, 12, 1), date(2026, 12, 31))):
            win = errands.private_map(r, a, b)
            assert _nonempty(win) == _nonempty(_days(full, a, b))
            for eid in (1, 3, 4, 5):
                e = r.employee(eid)
                one = errands.private_map(r, a, b, e)
                assert one.get(eid, {}) == _days(full, a, b).get(eid, {}) and set(one) <= {eid}
        assert full.get(1) and full.get(4) and full.get(3)                        # الحالات موجودة فعلاً


def test_private_map_window_queries_are_bounded(monkeypatch):
    r = _with_deductions(mk(3))
    spy = Spy(monkeypatch)
    errands.private_map(r, date(2026, 11, 1), date(2026, 11, 30), r.employee(1))
    q = [(s, p) for _, s, p in spy.sql if "FROM punches" in s]
    assert len(q) == 2 and all("ts>=?" in s and "ts<?" in s and "code=?" in s for s, _ in q)
    assert all(p[:2] == ("2026-11-01 00:00:00", "2026-12-01 00:00:00") for _, p in q)
    assert spy.count("SELECT id, code FROM employees") == 0                     # موظف واحد: بلا قراءة كل الأرقام


def test_kind_ts_index_created_and_used():
    r = mk(2)
    assert ("ix_punch_kind_ts", "punches", "punch, ts, source, code") in health.INDEXES
    assert health.missing_indexes(r.db) == []
    plan = " ".join(str(x) for x in r.db.raw.execute("EXPLAIN QUERY PLAN SELECT code,ts,punch FROM punches WHERE punch IN (4,5) "
                                                    "AND ts>=? AND ts<? ORDER BY ts", ("2026-11-01", "2026-12-01")).fetchall())
    assert "ix_punch_kind_ts" in plan


def _slow_month_all(r, month, emp_id=None, **kw):
    """الطريق القديم: كل الموظفين ثم التصفية، وخصم كل التاريخ."""
    res = A.month_all(r, month, **kw)
    return [x for x in res if x["emp"]["id"] == emp_id] if emp_id else res


def test_month_all_one_employee_and_ranges_match_slow_path():
    r = _with_deductions(mk(6))
    r.db.x("UPDATE employees SET active=0 WHERE id=6")                                         # معطَّل له بصمات بشهر منتهٍ يبقى بالكشف
    for month in (MONTH, "2026-12"):
        everyone = _strip(A.month_all(r, month, today=TODAY))
        for eid in range(1, 7):
            one = _strip(A.month_all(r, month, eid, today=TODAY))
            assert one == [x for x in everyone if x[0] == eid]
    assert any(x[0] == 6 for x in _strip(A.month_all(r, MONTH, today=TODAY)))
    assert _strip(A.month_all(r, MONTH, 6, today=TODAY))                        # ونفس القاعدة للموظف الواحد
    assert _strip(A.month_all(r, "2026-12", 6, today=TODAY)) == []             # شهر غير منتهٍ: المعطَّل لا يظهر
    # مدى جزئي: الأيام نفسها كما في الشهر الكامل
    full = {x[0]: x[1] for x in _strip(A.month_all(r, MONTH, today=TODAY))}
    part = _strip(A.month_all(r, MONTH, today=TODAY, d_from=date(2026, 11, 5), d_to=date(2026, 11, 9)))
    for eid, rows, *_ in part:
        assert rows == [z for z in full[eid] if "2026-11-05" <= z["date"] <= "2026-11-09"]


def test_month_all_one_employee_reads_only_that_employee(monkeypatch):
    r = mk(6)
    spy = Spy(monkeypatch)
    A.month_all(r, MONTH, 3, today=TODAY)
    assert spy.count("SELECT * FROM employees WHERE id=?") == 1
    assert spy.count("SELECT * FROM employees ORDER BY") == 0 and spy.count("SELECT id, code FROM employees") == 0
    assert all("code=?" in s for _, s, _ in spy.sql if "FROM punches" in s)


def test_adjustments_and_loans_grouped_same_totals():
    r = mk(6)
    for i in range(1, 7):
        r.add_adjustment(i, MONTH, "bonus", 10.1 * i); r.add_adjustment(i, MONTH, "deduction", 3.3); r.add_adjustment(i, MONTH, "overtime", 7.5, hours=1.5)
        r.add_loan(i, 600, 55.5, "2026-10")
    res = A.month_all(r, MONTH, today=TODAY)
    adj, loans = r.adjustments(MONTH), r.loans()
    for x in res:
        eid = x["emp"]["id"]; mine = [z for z in adj if z["emp_id"] == eid]
        assert x["x"]["bonus"] == sum(z["amount"] for z in mine if z["kind"] == "bonus")
        assert x["x"]["ot_hours"] == sum(z["hours"] for z in mine if z["kind"] == "overtime")
        assert x["x"]["loan"] == sum(r.loan_due(l, MONTH) for l in loans if l["emp_id"] == eid)


def test_range_rows_fast_path_matches_day_row():
    sh = {"name": "x", "start_t": "08:00", "end_t": "16:00", "grace_min": 5, "break_min": 30, "ot_mult": 1.5, "weekend": "4", "id": 1}
    rot = lambda d: None if d.day % 3 == 0 else (sh if d.day % 2 else {**sh, "start_t": "09:00", "weekend": None})
    ps = ["2026-11-%02d 08:%02d:00" % (d, d) for d in range(1, 29)] + ["2026-11-%02d 17:00:00" % d for d in range(1, 29) if d % 4]
    for shift in (sh, rot):
        rows, s = A.range_rows(shift, ps, date(2026, 11, 1), date(2026, 11, 30), {"2026-11-20": "عطلة"}, TODAY, {"2026-11-10": ("annual", 1)})
        by = {}
        for p in ps:
            by.setdefault(p[:10], []).append(A._parse_ts(p))
        d = date(2026, 11, 1)
        for row in rows:
            x = shift(d) if callable(shift) else shift
            ref = A.day_row(d, x, by.get(d.isoformat(), []), {"2026-11-20": "عطلة"}.get(d.isoformat()), TODAY,
                            {"2026-11-10": ("annual", 1)}.get(d.isoformat()), rest=callable(shift) and x is None)
            assert row == ref
            d += timedelta(days=1)
        assert s["hours"] == round(sum(z["hours"] for z in rows), 2) and s["work_days"] == sum(1 for z in rows if z["kind"] not in ("off", "offwork"))


def test_liveboard_employee_matches_everyone(monkeypatch):
    r = _with_deductions(mk(5, "2026-12"))
    now = datetime(2026, 12, 13, 11, 0)
    r.add_punches(1, [(str(i), "2026-12-13 08:0%d:00" % i, 1, 0) for i in range(1, 5)])
    every = {i["id"]: i for i in liveboard.snapshot(r, now)}
    for eid in range(1, 6):
        spy = Spy(monkeypatch)
        one = liveboard.snapshot(r, now, emp_id=eid)
        assert one == [every[eid]]
        assert spy.count("SELECT code,ts,device_id,source FROM punches WHERE ts>=?") == 0     # بصمات الموظف فقط
        monkeypatch.undo()
        assert liveboard.employee_hours(r, eid, now)


def test_days_rows_open_month_uses_range_same_rows(monkeypatch):
    r = mk(5, "2026-12")
    t = date(2026, 12, 13)
    acc = summary._days_rows(r, t, t, t)
    ref = {}
    for x in A.month_all(r, "2026-12", None, t):
        ref[x["emp"]["id"]] = [z for z in x["rows"] if z["date"] == t.isoformat()]
    assert {k: v[1] for k, v in acc.items()} == ref


def test_now_data_cached_until_new_punch():
    r = mk(4, date.today().strftime("%Y-%m"))
    mobile._now_cache.clear()
    a = mobile.now_data(r)
    assert mobile.now_data(r) == {**a, "time": mobile.now_data(r)["time"]}
    r.add_punches(1, [("1", date.today().isoformat() + " 07:00:00", 1, 0)])          # بصمة جديدة تُبطل الذاكرة
    b = mobile.now_data(r)
    assert b == {k: v for k, v in mobile._now_data(r).items() if k != "time"} | {"time": b["time"]}


def test_employee_names_same_as_employees_with_scope():
    r = mk(5)
    r.update_employee(2, name_ar="", name_en="Bob"); r.update_employee(3, name_ar="", name_en="")
    assert r.employee_names(False) == {e["id"]: e["name"] for e in r.employees(False)}
    r.scope = {1}
    assert r.employee_names(False) == {e["id"]: e["name"] for e in r.employees(False)} and r.employee_names(False)
    r.scope = None


def test_dec_cache_ignores_photo_but_returns_current_photo():
    r = mk(2)
    r.db.x("UPDATE employees SET photo_b64=? WHERE id=1", ("AAAA",))
    assert r.employee(1)["photo_b64"] == "AAAA"
    r.db.x("UPDATE employees SET photo_b64=? WHERE id=1", ("BBBB",))
    e = r.employee(1)
    assert e["photo_b64"] == "BBBB" and list(e) == list(r.employees(False)[0])
    assert all(v is None for k, v in next(iter(r._dec_cache.values())).items() if k in r.PHOTO_COLS)


def test_get_lang_cached_and_set_lang_immediate(tmp_path, monkeypatch):
    monkeypatch.setattr(i18n, "_PATH", str(tmp_path / "lang.txt"))
    assert i18n.get_lang() == "ar"
    i18n.set_lang("en")
    assert i18n.get_lang() == "en"
    calls = []
    real = open
    monkeypatch.setattr("builtins.open", lambda *a, **k: calls.append(a) or real(*a, **k))
    for _ in range(100):
        i18n.T("الموظفون")
    assert not calls
    monkeypatch.undo()
    monkeypatch.setattr(i18n, "_PATH", str(tmp_path / "lang.txt"))
    i18n.set_lang("ar")
    assert i18n.get_lang() == "ar"
