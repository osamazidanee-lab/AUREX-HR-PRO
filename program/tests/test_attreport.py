"""بحث الموظفين وتقارير فهرس الحضور."""
import os, sys
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import attreport, hrx, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); r.add_shift("ص")
    a = r.add_employee(code="1015", name_ar="أسامة"); b = r.add_employee(code="10150", name_ar="فاطمة"); c = r.add_employee(code="7", name_ar="يحيى")
    r.add_punches(1, [("1015", "2026-11-29 08:00:00", 0, 0), ("1015", "2026-11-29 16:00:00", 0, 1), ("7", "2026-11-29 09:00:00", 0, 0)])
    return r, a, b, c


def test_match():
    r, a, b, c = mk(); emps = r.employees()
    ids = lambda q: [e["id"] for e in hrx.match_employees(emps, q)]
    assert ids("1015") == [a, b] and ids("10150") == [b]                 # الرقم المطابق أولاً
    assert ids("اسامه") == [a] and ids("يحيي") == [c] and ids("لا يوجد") == []
    assert len(ids("  ")) == 3


def test_build_scopes_and_kinds():
    r, a, b, c = mk(); d = date(2026, 11, 29)
    one = attreport.build(r, "detail", [a], d, d)
    assert one["headers"] == attreport.DETAIL and len(one["rows"]) == 1 and one["rows"][0][3] == "08:00" and one["count"] == 1
    two = attreport.build(r, "detail", [a, c], d, d)
    assert two["headers"][0] == "الموظف" and len(two["rows"]) == 2 and len(two["kinds"]) == 2
    full = attreport.build(r, "summary", None, d, d)
    assert full["count"] == 3 and full["rows"][-1][1] == "الإجمالي" and full["rows"][-1][2] == 1 and full["totals"]["present"] == 1      # بصمة واحدة = يوم ناقص لا يُعدّ حضوراً
    mx = attreport.build(r, "matrix", [a], d, d)
    assert mx["headers"] == ["اسم الموظف", "29/11"] and mx["rows"][0][1] != "0"
    assert len(attreport.build(r, "log", [a], d, d)["rows"]) == 2 and len(attreport.build(r, "log", None, d, d)["rows"]) == 3
    empty = attreport.build(r, "summary", [], d, d)                      # لا أحد محدد = لا بيانات (ليس الكل)
    assert empty["rows"] == [] and empty["count"] == 0


def test_recent_punches_returns_newest_only():
    r, a, b, c = mk()
    got = r.recent_punches(2)
    assert [p["ts"] for p in got] == ["2026-11-29 16:00:00", "2026-11-29 09:00:00"]
