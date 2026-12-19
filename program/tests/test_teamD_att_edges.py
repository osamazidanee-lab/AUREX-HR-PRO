"""101.1 — حواف بداية المدى في حساب الحضور: وردية ليلية من الجدول الذكي بآخر يوم بالشهر السابق، ودخول 23:xx
لوردية تبدأ 00:00 بأول يوم بالشهر. الشهر المقفل يبقى كما أُقفل."""
import os, sys
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import attendance as A, attreport, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

TODAY = date(2026, 5, 20)


def _repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def _row(res, iso):
    return next(r for r in res["rows"] if r["date"] == iso)


def _roster_night_repo():
    r = _repo(); day_id = r.add_shift("صباحي", weekend=""); night_id = r.add_shift("ليلي", "22:00", "06:00", weekend="")
    eid = r.add_employee(code="5", name_ar="سامي", shift_id=day_id, salary_type="hourly", hourly_rate=10)
    r.save_roster([(eid, "2026-03-31", night_id), (eid, "2026-04-01", 0)])
    r.add_punches(1, [("5", "2026-03-31 21:55:00", 0, 0), ("5", "2026-04-01 06:05:00", 0, 1),
                      ("5", "2026-04-02 08:00:00", 0, 0), ("5", "2026-04-02 16:00:00", 0, 1)])
    return r, eid


def test_roster_night_on_last_day_exit_not_counted_on_next_month():
    r, eid = _roster_night_repo()
    mar = A.month_all(r, "2026-03", today=TODAY)[0]
    assert (_row(mar, "2026-03-31")["first"], _row(mar, "2026-03-31")["last"]) == ("21:55", "06:05")
    for res in (A.month_all(r, "2026-04", today=TODAY)[0], A.month_all(r, "2026-04", eid, today=TODAY)[0]):
        d1 = _row(res, "2026-04-01")
        assert d1["kind"] == "off" and d1["n"] == 0
        assert res["s"]["incomplete"] == 0 and res["s"]["work_days"] == 29
    rows = attreport.build(r, "detail", [eid], date(2026, 4, 1), date(2026, 4, 2))["rows"]
    assert rows[0][3] == "" and rows[1][3:5] == ("08:00", "16:00")


def test_shift_starting_at_midnight_first_day_takes_previous_evening_entry():
    r = _repo(); z = r.add_shift("فجر", "00:00", "08:00", weekend="")
    eid = r.add_employee(code="6", name_ar="رامي", shift_id=z, salary_type="hourly", hourly_rate=10)
    r.add_punches(1, [("6", "2026-03-31 23:55:00", 0, 0), ("6", "2026-04-01 08:00:00", 0, 1)])
    for res in (A.month_all(r, "2026-04", today=TODAY)[0], A.month_all(r, "2026-04", eid, today=TODAY)[0]):
        d1 = _row(res, "2026-04-01")
        assert (d1["kind"], d1["first"], d1["last"], d1["hours"]) == ("present", "23:55", "08:00", 8.08)
    assert _row(A.month_all(r, "2026-03", today=TODAY)[0], "2026-03-31")["kind"] == "absent"
    rows = attreport.build(r, "detail", [eid], date(2026, 4, 1), date(2026, 4, 1))["rows"]
    assert rows[0][3:5] == ("23:55", "08:00")


def test_closed_month_keeps_its_old_result():
    r, eid = _roster_night_repo()
    r.payroll_set_state("2026-04", "closed")
    res = A.month_all(r, "2026-04", today=TODAY)[0]
    assert _row(res, "2026-04-01")["kind"] == "incomplete"           # كما كان وقت الإقفال
