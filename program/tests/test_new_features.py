"""طلبات السلف من الجوال، المناسبات، الأكثر التزاماً، القسيمة الأسبوعية."""
import os, sys, json
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pytest
from zkdesk import backup, hrx, mobile, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db
from test_mobile import mk, emp_call, emp_pair_call


def repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def test_loan_request_approve_reject_and_limits():
    r = repo(); eid = r.add_employee(code="1", name_ar="أحمد")
    for bad in (("0", 2), (-5, 2), ("nan", 2), ("inf", 2), (100, 0), (100, 99)):
        with pytest.raises(ValueError):
            hrx.add_loan_request(r, eid, *bad)
    rid = hrx.add_loan_request(r, eid, 1000, 3, "علاج")
    with pytest.raises(ValueError):
        hrx.add_loan_request(r, eid, 5, 1)                       # طلب معلّق واحد فقط
    assert r.db.one("SELECT amount FROM hr_loan_requests")["amount"] != "1000.0"   # مشفّر
    assert hrx.loan_requests(r)[0]["amount"] == 1000
    hrx.decide_loan_request(r, rid, True, "admin", date(2026, 12, 8))
    loan = r.loans()[0]
    assert loan["amount"] == 1000 and loan["installment"] == 333.34 and loan["start_month"] == "2027-01"
    with pytest.raises(ValueError):
        hrx.decide_loan_request(r, rid, True)                    # لا تُعتمد مرتين
    hrx.decide_loan_request(r, hrx.add_loan_request(r, eid, 50, 1), False)
    assert len(r.loans()) == 1 and not hrx.loan_requests(r)


def test_loan_requests_backup_and_delete():
    r = repo(); eid = r.add_employee(code="1", name_ar="أحمد")
    hrx.add_loan_request(r, eid, 70, 2)
    blob = backup.make(r, "p"); r.delete_employee(eid); assert not hrx.loan_requests(r)
    backup.restore(r, blob, "p"); assert hrx.loan_requests(r)[0]["amount"] == 70


def test_loan_request_from_phone_needs_signature():
    r = mk(); eid = r.add_employee(code="7", name_ar="سارة"); r.set_employee_pin(eid, "4321")
    st = mobile.State(r)
    with pytest.raises(mobile.ApiError):
        mobile.handle(st, "POST", "/api/v1/checkin/loan", b'{"amount":10,"months":1}', {}, "192.168.1.9")
    _, out = emp_pair_call(st, "7", "4321")
    body = json.dumps({"amount": 200, "months": 2, "emp_id": 999}).encode()
    status, _, _ = emp_call(st, out["emp_device_id"], out["secret"], "POST", "/api/v1/checkin/loan", body)
    assert status == 200 and hrx.loan_requests(r)[0]["emp_id"] == eid
    with pytest.raises(mobile.ApiError) as e:
        emp_call(st, out["emp_device_id"], out["secret"], "POST", "/api/v1/checkin/loan", b'{"amount":"x","months":1}')
    assert e.value.status == 400


def test_occasions():
    r = repo()
    r.add_employee(code="1", name_ar="أ", birth_date="1990-12-10", hire_date="2020-01-02")
    r.add_employee(code="2", name_ar="ب", birth_date="سيئ", hire_date="2026-12-09")
    out = hrx.occasions(r, 30, date(2026, 12, 8))
    assert [(o[0], o[2]) for o in out] == [(2, "أ"), (25, "أ")]
    assert "7 سنة" in out[1][3]


def test_committed_order():
    x = lambda n, p, a, ld, lm: {"emp": {"name": n}, "s": {"present": p, "absent": a, "late_days": ld, "late_min": lm}}
    got = hrx.committed([x("ج", 20, 2, 0, 0), x("ب", 22, 0, 1, 5), x("أ", 22, 0, 0, 0), x("د", 0, 0, 0, 0)])
    assert [g[0] for g in got] == ["أ", "ب", "ج"]


def test_week_pay():
    r = repo(); r.add_shift("ص")
    eid = r.add_employee(code="1", name_ar="أ", salary_type="monthly", base_salary=5200)
    assert hrx.week_start(date(2026, 12, 8)) == date(2026, 12, 5)          # السبت
    assert hrx.week_start(date(2026, 12, 5)) == date(2026, 12, 5)
    w = hrx.week_pay(r, r.employee(eid), date(2026, 11, 28), date(2026, 12, 8))
    assert len(w["rows"]) == 7 and w["end"] == "2026-12-04"
    assert w["pay"]["gross"] == pytest.approx(1200)
    assert w["s"]["absent"] == w["s"]["work_days"] and w["pay"]["net"] == pytest.approx(0, abs=0.01)


def test_checkin_page_has_loan_screen():
    assert "screenLoan" in mobile.CHECKIN_PAGE and "/checkin/loan" in mobile.CHECKIN_PAGE
