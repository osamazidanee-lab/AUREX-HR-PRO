"""أذونات المشاوير: القواعد، واجهات الجوال، وأثرها على الساعات والراتب."""
import json
from datetime import date, datetime, timedelta
import pytest
from test_mobile import mk, pair, call, emp_pair_call, emp_call
from zkdesk import attendance as A, errands, mobile

NOW = datetime(2026, 3, 2, 10, 0, 0)          # يوم اثنين


def emp(repo, **kw):
    eid = repo.add_employee(code="7", name_ar="سارة", **{"hourly_rate": 10, "salary_type": "hourly", **kw})
    repo.set_employee_pin(eid, "4321")
    return eid


def trip(repo, eid, kind, a="10:00", b="12:00", day="2026-03-02"):
    t = lambda hm: datetime.strptime(day + " " + hm, "%Y-%m-%d %H:%M")
    rid = errands.request(repo, eid, kind, "البلدية", "13:00", now=t(a))
    assert errands.decide(repo, rid, True, "م", now=t(a))
    errands.move(repo, eid, "start", now=t(a))
    if b:
        errands.move(repo, eid, "back", now=t(b))


def test_lifecycle_rules():
    repo = mk(); eid = emp(repo)
    with pytest.raises(ValueError):
        errands.request(repo, eid, "x", "هنا", "12:00", now=NOW)
    with pytest.raises(ValueError):
        errands.request(repo, eid, "work", "", "12:00", now=NOW)
    with pytest.raises(ValueError):
        errands.request(repo, eid, "work", "هنا", "25:00", now=NOW)
    rid = errands.request(repo, eid, "work", "البلدية", "12:00", now=NOW)
    with pytest.raises(ValueError):              # مشوار مفتوح واحد
        errands.request(repo, eid, "work", "البنك", "12:00", now=NOW)
    with pytest.raises(ValueError):              # لا بدء قبل الموافقة
        errands.move(repo, eid, "start", now=NOW)
    assert errands.board(repo, NOW)["pending"][0]["emp"] == "سارة"
    assert not errands.decide(repo, rid, True, now=NOW + timedelta(days=1))
    assert errands.decide(repo, rid, False, now=NOW) and not errands.decide(repo, rid, True, now=NOW)
    errands.request(repo, eid, "work", "البنك", "12:00", now=NOW)
    errands.move(repo, eid, "cancel", now=NOW)
    assert errands.latest(repo, eid, NOW)["status"] == "cancelled"


@pytest.mark.parametrize("kind,hours", [("work", 8.0), ("private", 6.0)])
def test_hours(kind, hours):
    repo = mk(); eid = emp(repo)
    repo.add_punches(0, [("7", "2026-03-02 08:00:00", 0, 0), ("7", "2026-03-02 16:00:00", 0, 0)], "mobile")
    trip(repo, eid, kind)
    r = A.month_all(repo, "2026-03", eid, date(2026, 3, 2))[0]
    row = r["rows"][1]
    assert (row["first"], row["last"], row["hours"]) == ("08:00", "16:00", hours)
    assert r["pay"]["gross"] == hours * 10


def test_private_without_return_is_cut_at_last_punch():
    repo = mk(); eid = emp(repo)
    repo.add_punches(0, [("7", "2026-03-02 08:00:00", 0, 0), ("7", "2026-03-02 15:00:00", 0, 0)], "device")
    trip(repo, eid, "private", "14:00", None)
    row = A.month_all(repo, "2026-03", eid, date(2026, 3, 2))[0]["rows"][1]
    assert row["errand"] == 60 and row["hours"] == 6.0


def test_monthly_salary_deducts_private_only():
    base = {"salary_type": "monthly", "base_salary": 1000, "hourly_rate": 0}
    s = {"work_days": 20, "absent": 0, "unpaid_days": 0, "hours": 0, "ot": 0, "errand_min": 120}
    assert A.payroll(base, None, s)["deduct"] == 12.5          # 50 يومياً ÷ 8 ساعات × 2
    assert A.payroll(base, None, {**s, "errand_min": 0})["deduct"] == 0


def test_api_flow():
    repo = mk(); emp(repo); st = mobile.State(repo)
    _, out = emp_pair_call(st, "7", "4321")
    did, sec = out["emp_device_id"], out["secret"]

    def post(path, data=None):
        return json.loads(emp_call(st, did, sec, "POST", "/api/v1/" + path, json.dumps(data or {}).encode())[2])

    ask = {"kind": "private", "place": "البنك", "expected": "23:59"}
    with pytest.raises(mobile.ApiError) as e:
        post("checkin/errand", ask)
    assert "حضورك" in e.value.msg
    assert post("checkin")["state"] == "in"
    assert post("checkin/errand", ask)["errand"]["status"] == "pending"

    mdid, msec = pair(st)
    board = json.loads(call(st, mdid, msec, "GET", "/api/v1/errands")[2])
    rid = board["pending"][0]["id"]
    ok = json.dumps({"action": "approve"}).encode()
    assert json.loads(call(st, mdid, msec, "POST", "/api/v1/errands/%d" % rid, ok)[2]) == {"ok": True}
    assert json.loads(call(st, mdid, msec, "POST", "/api/v1/errands/%d" % rid, ok)[2])["already"]
    assert post("checkin/errand/start")["errand"]["status"] == "out"
    assert json.loads(call(st, mdid, msec, "GET", "/api/v1/errands")[2])["out"][0]["emp"] == "سارة"
    back = post("checkin/errand/back")
    assert back["errand"]["status"] == "done" and back["count"] == 1      # المشوار لا يضيف بصمات
    assert post("checkin_status")["errand"]["status"] == "done"


def test_employee_cannot_approve_and_punch_closes_trip():
    repo = mk(); eid = emp(repo); st = mobile.State(repo)
    _, out = emp_pair_call(st, "7", "4321")
    with pytest.raises(mobile.ApiError) as e:
        emp_call(st, out["emp_device_id"], out["secret"], "GET", "/api/v1/errands")
    assert e.value.status in (401, 403)
    errands.request(repo, eid, "work", "البنك", "12:00")
    mobile.do_checkin(repo, eid)
    assert errands.latest(repo, eid)["status"] == "cancelled"
