"""شاشات الجوال الجديدة: حضوري الشهري، الإجازات، الراتب، الإشعارات."""
from datetime import date, datetime, timedelta
import pytest
from test_mobile import mk
from zkdesk import mobile


def emp(repo):
    return repo.add_employee(code="7", name_ar="سارة", hourly_rate=10, salary_type="hourly")


def test_month_summary_and_calendar():
    repo = mk(); eid = emp(repo)
    r = mobile.emp_month(repo, eid)
    assert r["month"] == date.today().strftime("%Y-%m") and r["days"] and set(r) >= {"present", "absent", "late_days", "hours", "days"}
    with pytest.raises(mobile.ApiError):
        mobile.emp_month(repo, eid, "bad")


def test_leaves_balance_and_list():
    repo = mk(); eid = emp(repo)
    d = (date.today() + timedelta(days=5)).isoformat()
    mobile.do_leave_request(repo, eid, {"kind": "annual", "start": d, "end": d})
    r = mobile.emp_leaves(repo, eid)
    assert r["items"][0]["status"] == "pending" and "left" in r
    lid = repo.leaves(eid)[0]["id"]; repo.set_leave_status(lid, "approved", "m")
    assert any("وافق" in n["t"] for n in mobile.emp_inbox(repo, eid)["items"])


def test_payslip_and_switch():
    repo = mk(); eid = emp(repo)
    r = mobile.emp_payslip(repo, eid)
    assert "net" in r and r["requests"] == []
    mobile.do_loan_request(repo, eid, {"amount": 300, "months": 3})
    assert mobile.emp_payslip(repo, eid)["requests"][0]["status"] == "pending"
    repo.set_setting("mobile_payslip", "0")
    with pytest.raises(mobile.ApiError):
        mobile.emp_payslip(repo, eid)


def test_notice_and_forgotten_checkout():
    repo = mk(); eid = emp(repo)
    repo.set_setting("mobile_notice", "دوام العيد الخميس"); repo.set_setting("mobile_notice_day", date.today().isoformat())
    y = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d 08:00:00")
    repo.add_punches(0, [("7", y, 0, 0)], "sync")
    items = mobile.emp_inbox(repo, eid)["items"]
    assert items[0]["i"] == "📣" and any("لم تسجّل خروجك" in n["t"] for n in items)
