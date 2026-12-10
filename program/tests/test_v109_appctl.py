"""10.9.0: الاستراحة من جوال الموظف، وصلاحيات تطبيق الموظفين وإعداداته من البرنامج الرئيسي."""
import json
from datetime import date, datetime, timedelta
import pytest
from test_mobile import mk, emp_pair_call, emp_call
from zkdesk import appctl, attendance as A, errands, mobile


def setup():
    repo = mk(); eid = repo.add_employee(code="7", name_ar="سارة", hourly_rate=10, salary_type="hourly")
    repo.set_employee_pin(eid, "4321")
    st = mobile.State(repo)
    _, out = emp_pair_call(st, "7", "4321")
    did, sec = out["emp_device_id"], out["secret"]

    def post(path, data=None):
        return json.loads(emp_call(st, did, sec, "POST", "/api/v1/" + path, json.dumps(data or {}).encode())[2])
    return repo, eid, post


def test_defaults_keep_old_behaviour():
    repo, eid, post = setup()
    p = appctl.allowed(repo, eid)
    assert {"errand", "break", "leave", "loan", "payslip", "month", "fix", "swap", "ask", "offline"} <= p
    assert "team" not in p                                     # جديدة: للمشرف والإداري فقط
    d = post("checkin_status")
    assert d["role"] == "employee" and "break" in d["perms"] and d["cfg"]["break_min"] == 30
    assert d["brk"]["open"] == "" and d["brk"]["left"] == 2


def test_break_cycle_does_not_count_as_checkout():
    repo, eid, post = setup()
    with pytest.raises(mobile.ApiError) as e:
        post("checkin/break/start")
    assert "دخولك" in e.value.msg
    assert post("checkin")["state"] == "in"
    d = post("checkin/break/start")
    assert d["brk"]["open"] and d["state"] == "in" and d["count"] == 1      # بصمة الاستراحة ليست خروجاً
    with pytest.raises(mobile.ApiError):
        post("checkin/break/start")                            # استراحة مفتوحة
    with pytest.raises(mobile.ApiError) as e:
        post("checkin")                                        # لا خروج أثناء الاستراحة
    assert "استراحة" in e.value.msg
    with pytest.raises(mobile.ApiError):
        post("checkin/errand", {"kind": "work", "place": "البنك", "expected": "23:59"})
    d = post("checkin/break/end")
    assert d["brk"]["open"] == "" and d["brk"]["count"] == 1 and d["brk"]["left"] == 1
    assert [x["k"] for x in d["events"]].count("break_out") == 1
    with pytest.raises(mobile.ApiError):
        post("checkin/break/end")


def test_break_count_limit():
    repo, eid, post = setup()
    appctl.set_cfg(repo, {"break_count": 1})
    post("checkin"); post("checkin/break/start"); post("checkin/break/end")
    with pytest.raises(mobile.ApiError) as e:
        post("checkin/break/start")
    assert "استنفدت" in e.value.msg


def test_permissions_role_and_override_enforced_by_server():
    repo, eid, post = setup()
    appctl.set_roles(repo, {"employee": ["leave", "month"], "supervisor": appctl.SVC, "admin": appctl.SVC})
    assert post("checkin_status")["perms"] == ["leave", "month"]
    post("checkin")                                            # الدخول والخروج متاحان دائماً
    for path in ("checkin/break/start", "checkin/loan", "checkin/payslip", "checkin/fix", "checkin/team"):
        with pytest.raises(mobile.ApiError) as e:
            post(path, {})
        assert e.value.status == 403, path
    with pytest.raises(mobile.ApiError) as e:
        post("checkin/errand", {"kind": "work", "place": "البنك", "expected": "23:59"})
    assert e.value.status == 403
    appctl.set_employee(repo, eid, "employee", add=["break"], remove=["month"])
    assert post("checkin_status")["perms"] == ["break", "leave"]
    assert post("checkin/break/start")["brk"]["open"]
    with pytest.raises(mobile.ApiError):
        post("checkin/month")
    appctl.set_employee(repo, eid, "supervisor")
    assert "team" in post("checkin_status")["perms"]
    assert "items" in post("checkin/team")


def test_offline_permission():
    repo, eid, post = setup()
    appctl.set_employee(repo, eid, "employee", remove=["offline"])
    t = (datetime.now() - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
    with pytest.raises(mobile.ApiError) as e:
        post("checkin", {"t": t})
    assert e.value.status == 403


def test_old_payslip_switch_still_works():
    repo, eid, post = setup()
    repo.set_setting("mobile_payslip", "0")
    assert "payslip" not in appctl.allowed(repo, eid)


def test_errand_without_approval_and_monthly_cap():
    repo, eid, post = setup()
    appctl.set_cfg(repo, {"errand_approval": 0, "errand_month_max": 1})
    post("checkin")
    d = post("checkin/errand", {"kind": "work", "place": "البنك", "expected": "23:59"})
    assert d["errand"]["status"] == "approved"                 # لا يحتاج موافقة
    post("checkin/errand/start"); post("checkin/errand/back")
    with pytest.raises(mobile.ApiError) as e:
        post("checkin/errand", {"kind": "work", "place": "البلدية", "expected": "23:59"})
    assert "الحد الشهري" in e.value.msg


def test_cfg_is_clamped():
    repo = mk()
    c = appctl.set_cfg(repo, {"break_min": 9999, "break_count": -3, "counter": "zzz", "unknown": 1})
    assert c["break_min"] == 180 and c["break_count"] == 0 and c["counter"] == "left" and "unknown" not in c


def _hours(repo, eid, day):
    res = A.month_all(repo, day[:7], eid)
    return next(r for r in res[0]["rows"] if r["date"] == day)


def test_break_overrun_and_unpaid_deduction():
    repo = mk(); eid = repo.add_employee(code="7", name_ar="سارة", hourly_rate=10, salary_type="hourly")
    day = (date.today() - timedelta(days=1)).isoformat()
    rows = [("7", day + " 08:00:00", 0, 0), ("7", day + " 12:00:00", 0, 2), ("7", day + " 13:00:00", 0, 3), ("7", day + " 16:00:00", 0, 0)]
    repo.add_punches(0, rows, "mobile")
    appctl.set_cfg(repo, {"break_count": 1, "break_min": 30, "break_paid": 1, "break_over_late": 0})
    base = _hours(repo, eid, day)["hours"]
    appctl.set_cfg(repo, {"break_over_late": 1})                   # تجاوز 30 دقيقة يُخصم
    assert round(base - _hours(repo, eid, day)["hours"], 2) == 0.5
    appctl.set_cfg(repo, {"break_paid": 0})                        # غير مدفوعة: الساعة كلها تُخصم
    assert round(base - _hours(repo, eid, day)["hours"], 2) == 1.0


def test_control_page_saves_roles_cfg_and_employee(monkeypatch, tmp_path):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import appctl_page, pages, theme
    pages.SYNC = True
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    repo = mk(); eid = repo.add_employee(code="7", name_ar="سارة", hourly_rate=10, salary_type="hourly")
    p = appctl_page.AppControlPage(repo, None)
    row = [k for k, _ in appctl.SERVICES].index("loan")
    p.roles_t.item(row, 0).setCheckState(Qt.Unchecked)            # منع السلفة عن دور «موظف»
    p.fields["break_min"].setValue(45); p.fields["errand_approval"].setChecked(False)
    p.save()
    assert "loan" not in appctl.roles(repo)["employee"] and appctl.cfg(repo)["break_min"] == 45 and appctl.cfg(repo)["errand_approval"] == 0
    p.emp.setCurrentIndex(p.emp.findData(eid)); p.over["loan"].setCurrentIndex(p.over["loan"].findData("add")); p.role.setCurrentIndex(p.role.findData("supervisor"))
    p.save_emp()
    assert appctl.emp_role(repo, eid) == "supervisor" and "loan" in appctl.allowed(repo, eid)
    assert "سلفة" in p.eff.text()
