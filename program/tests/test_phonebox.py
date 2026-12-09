from datetime import date, datetime, timedelta
import pytest
from test_mobile import mk
from zkdesk import mobile, phonebox


def emp(repo, code="7"):
    return repo.add_employee(code=code, name_ar="سارة" + code)


def test_broadcast_routes_and_ack():
    repo = mk(); eid = emp(repo); e = repo.employee(eid)
    phonebox.send_broadcast(repo, "للجميع", via="both")
    phonebox.send_broadcast(repo, "داخلي فقط", via="lan")
    phonebox.send_broadcast(repo, "خارجي فقط", via="ext")
    assert [b["t"] for b in phonebox.broadcasts_for(repo, e, True)] == ["داخلي فقط", "للجميع"]
    assert [b["t"] for b in phonebox.broadcasts_for(repo, e, False)] == ["خارجي فقط", "للجميع"]
    b = phonebox.broadcasts_for(repo, e, True)[0]
    assert not b["read"]
    mobile.do_phone_request(repo, eid, "ack", {"id": b["id"]})
    assert phonebox.broadcasts_for(repo, e, True)[0]["read"]
    rep = phonebox.broadcast_report(repo, [e])
    assert rep[0]["read"] + rep[1]["read"] == 1
    with pytest.raises(ValueError):
        phonebox.send_broadcast(repo, "  ")


def test_broadcast_scope_emp():
    repo = mk(); a, b = emp(repo, "1"), emp(repo, "2")
    phonebox.send_broadcast(repo, "لك وحدك", scope="emp", target=str(a))
    assert phonebox.broadcasts_for(repo, repo.employee(a), True) and not phonebox.broadcasts_for(repo, repo.employee(b), True)


def test_fix_request_adds_punch_on_approval():
    repo = mk(); eid = emp(repo)
    day = (date.today() - timedelta(days=1)).isoformat()
    mobile.do_phone_request(repo, eid, "fix", {"day": day, "t": "17:05", "kind": "out", "reason": "نسيت"})
    fx = phonebox.fixes(repo, "pending")[0]
    phonebox.decide_fix(repo, fx["id"], True, "m")
    assert any(p["code"] == "7" and p["source"] == "mobile-fix" for p in repo.punches(day + " 00:00:00", day + " 23:59:59"))
    with pytest.raises(mobile.ApiError):
        mobile.do_phone_request(repo, eid, "fix", {"day": "2020-01-01", "t": "09:00", "kind": "in"})


def test_swap_flow():
    repo = mk(); eid = emp(repo)
    mobile.do_phone_request(repo, eid, "swap", {"with": "أحمد", "day": date.today().isoformat()})
    phonebox.decide_swap(repo, phonebox.swaps(repo, "pending")[0]["id"], False, "m")
    assert any("رُفض" in n["t"] for n in mobile.emp_inbox(repo, eid)["items"])


def test_geofence_modes():
    repo = mk(); eid = emp(repo)
    repo.set_setting("geo_lat", "31.5"); repo.set_setting("geo_lon", "34.45"); repo.set_setting("geo_radius", "150")
    far = [31.6, 34.45]
    repo.set_setting("geo_mode", "off"); mobile.do_checkin(repo, eid, {"g": far})
    repo2 = mk(); e2 = emp(repo2)
    for k, v in (("geo_lat", "31.5"), ("geo_lon", "34.45"), ("geo_radius", "150"), ("geo_mode", "block")): repo2.set_setting(k, v)
    with pytest.raises(mobile.ApiError):
        mobile.do_checkin(repo2, e2, {"g": far})
    with pytest.raises(mobile.ApiError):
        mobile.do_checkin(repo2, e2, {})
    assert mobile.do_checkin(repo2, e2, {"g": [31.5001, 34.4501]})["ok"]
    repo2.set_setting("geo_mode", "warn")
    assert phonebox.geo_check(repo2, far)[0] is True and phonebox.geo_check(repo2, far)[1]


def test_status_has_shift_keys():
    repo = mk(); eid = emp(repo)
    r = mobile.emp_day(repo, repo.employee(eid))
    assert "shift_start" in r and "shift_end" in r


def test_ask_flow():
    repo = mk(); eid = emp(repo)
    mobile.do_phone_request(repo, eid, "ask", {"kind": "doc", "subject": "شهادة راتب", "body": "للبنك"})
    a = phonebox.asks(repo, "pending")
    assert len(a) == 1 and a[0]["kind"] == "doc"
    assert mobile.do_phone_request(repo, eid, "fixes", {})["asks"][0]["subject"] == "شهادة راتب"
    phonebox.decide_ask(repo, a[0]["id"], True, "m", "جاهزة غداً")
    assert phonebox.asks(repo, "approved")[0]["reply"] == "جاهزة غداً"
    assert any("جاهزة غداً" in n["t"] for n in mobile.emp_inbox(repo, eid)["items"])
