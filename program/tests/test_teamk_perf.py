"""Team K (الأداء): تسريع كشف الحضور ولوحة المشاوير بلا أي تغيير بالنتائج."""
import os, sys
from datetime import date, datetime, timedelta
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import attendance as A, errands, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def _ref_m(s):
    h, m = str(s).split(":")[:2]
    return int(h) * 60 + int(m)


def test_m_same_as_reference_and_cache_safe():
    for s in ("08:00", "00:00", "23:59", "7:5", "16:30:00", "08:00", "00:00"):
        assert A._m(s) == _ref_m(s)
    for bad in ("", "8", "aa:bb", None, 5):
        with pytest.raises((ValueError, TypeError)):
            _ref_m(bad)
        with pytest.raises((ValueError, TypeError)):
            A._m(bad)
    assert "aa:bb" not in A._M_CACHE and A._M_CACHE["00:00"] == 0


def test_day_row_first_last_equal_strftime():
    sh = {"name": "x", "start_t": "08:00", "end_t": "16:00"}
    d = date(2026, 11, 2)
    for f, l in ((datetime(2026, 11, 2, 0, 0, 5), datetime(2026, 11, 2, 9, 7)), (datetime(2026, 11, 2, 7, 59, 59), datetime(2026, 11, 3, 1, 2)),
                 (datetime(2026, 11, 2, 12, 0), datetime(2026, 11, 2, 23, 59, 59))):
        r = A.day_row(d, sh, [l, f], today=date(2026, 12, 1))
        assert r["first"] == f.strftime("%H:%M") and r["last"] == l.strftime("%H:%M")


def test_month_all_same_with_cold_and_warm_cache():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    night = r.add_shift("ليلية", "22:00", "06:00")
    for i in range(1, 6):
        r.add_employee(code=str(i), name_ar="م %d" % i, shift_id=night if i % 2 else None, base_salary=1000 + i, salary_type="monthly")
    rows, d = [], date(2026, 10, 1)
    while d.month == 10:
        for i in range(1, 6):
            if (i + d.day) % 7:
                rows += [(str(i), "%s %02d:%02d:07" % (d, 7 + i % 3 if i % 2 == 0 else 21, (i * d.day) % 60), 0, 0),
                         (str(i), "%s %02d:%02d:00" % (d + timedelta(days=i % 2), 16 if i % 2 == 0 else 6, (i + d.day) % 60), 0, 1)]
        d += timedelta(days=1)
    r.add_punches(0, rows, "sync")
    A._M_CACHE.clear()
    cold = A.month_all(r, "2026-10", today=date(2026, 12, 1))
    warm = A.month_all(r, "2026-10", today=date(2026, 12, 1))
    assert [x["rows"] for x in cold] == [x["rows"] for x in warm] and len(cold) == 5
    for x in cold:                                         # الأوقات المعروضة = أول/آخر بصمة منسوبة لليوم بصيغة strftime
        for row in x["rows"]:
            assert row["first"] == "" or (len(row["first"]) == 5 and row["first"][2] == ":")


def test_errands_board_names_same_as_employees_and_scope():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    d1, d2 = r.add_department("أ"), r.add_department("ب")
    a = r.add_employee(code="1", name_ar="سارة", dept_id=d1)
    b = r.add_employee(code="2", name_ar="", name_en="Omar", dept_id=d2)
    c = r.add_employee(code="3", name_ar="", name_en="", dept_id=d2, active=0)
    now = datetime(2026, 12, 19, 10, 0)
    for e in (a, b, c):
        db.insert("errands", {"emp_id": e, "day": "2026-12-19", "kind": "work", "place": "x", "expected": "", "note": "", "status": "out",
                              "out_ts": "2026-12-19 09:00:00", "back_ts": ""})
    out = errands.board(r, now)["out"]
    ref = {e["id"]: e["name"] for e in r.employees(False)}
    assert [x["emp"] for x in out] == [ref[a], ref[b], ref[c]] == ["سارة", "Omar", "3"]
    r.scope = {d2}
    assert [x["emp"] for x in errands.board(r, now)["out"]] == ["Omar", "3"]
