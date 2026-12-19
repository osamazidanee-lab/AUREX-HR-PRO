"""101.0.0: فتح الأبواب من جوال المدير (الآيفون والأندرويد): القائمة والحالة والفتح، والصلاحية."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from zkdesk import doors, iphone, mobile  # noqa: E402
from tests.test_v100410_attr import PW, _call, _mgr_paired, mk, on_thread  # noqa: E402


def _setup(monkeypatch, perms):
    r = mk()
    r.add_user("hala", "Hala", PW, "custom", perms)
    did = r.save_device(None, "بوابة المستودع", "192.168.1.70", 80, 0, "dahua", "admin", "x")
    calls = []
    monkeypatch.setattr(doors, "status", lambda dev, door=1, factory=None: {"online": True, "state": "closed", "detail": ""})

    def fake_open(dev, door=1, seconds=None, repo=None, user="", factory=None):
        calls.append((dev["id"], door, user)); return {"ok": True, "msg": "تم فتح الباب"}
    monkeypatch.setattr(doors, "open_door", fake_open)
    return r, did, calls


def test_dahua_device_is_door_only(monkeypatch):
    r, did, _ = _setup(monkeypatch, "doors.control")
    d = [x for x in r.devices() if x["name"] == "بوابة المستودع"][0]
    assert d["brand"] == "dahua" and d["punch_mode"] == "door"
    assert d in doors.door_devices(r) or any(x["id"] == d["id"] for x in doors.door_devices(r))


def test_manager_phone_lists_and_opens_door(monkeypatch):
    r, _, calls = _setup(monkeypatch, "doors.control,devices")
    st, pid, sec = _mgr_paired(r, "hala")
    code, _, body = on_thread(_call, st, pid, sec, "GET", "/api/v1/doors")
    assert code == 200
    out = json.loads(body)
    assert len(out["doors"]) == 1 and out["doors"][0]["state"] == "closed" and out["doors"][0]["label"] == "مغلق"
    dd = out["doors"][0]
    code, _, body = on_thread(_call, st, pid, sec, "POST", "/api/v1/doors/open", json.dumps({"id": dd["id"], "door": 1, "action": "open"}).encode())
    assert code == 200 and json.loads(body)["ok"] is True
    assert calls and calls[0][1] == 1 and "hala" in calls[0][2]


def _code(fn, *a):
    try:
        return on_thread(fn, *a)[0]
    except mobile.ApiError as ex:
        return ex.status


def test_manager_phone_without_door_permission_is_refused(monkeypatch):
    r, _, calls = _setup(monkeypatch, "reports")
    st, pid, sec = _mgr_paired(r, "hala")
    assert _code(_call, st, pid, sec, "GET", "/api/v1/doors") == 403
    assert _code(_call, st, pid, sec, "POST", "/api/v1/doors/open", json.dumps({"id": 1, "door": 1}).encode()) == 403
    assert not calls


def test_unknown_door_and_bad_action(monkeypatch):
    r, _, calls = _setup(monkeypatch, "doors.control")
    st, pid, sec = _mgr_paired(r, "hala")
    assert _code(_call, st, pid, sec, "POST", "/api/v1/doors/open", json.dumps({"id": 999, "door": 1}).encode()) == 404
    assert _code(_call, st, pid, sec, "POST", "/api/v1/doors/open", json.dumps({"id": 1, "door": 1, "action": "boom"}).encode()) == 400
    assert not calls


def test_iphone_proxy_allows_doors():
    assert "doors" in iphone.ALLOWED and "doors/open" in iphone.ALLOWED
    assert ("doors", "فتح الأبواب وحالتها") in mobile.MGR_PERMS


def test_iphone_lists_and_opens_door_through_safari_proxy(monkeypatch):
    from tests.test_v100540_iphone import enroll, mk as imk
    from zkdesk import iphone_web
    r = imk(); st = iphone.State(r)
    r.save_device(None, "البوابة", "192.168.1.70", 80, 0, "dahua", "admin", "x")
    calls = []
    monkeypatch.setattr(doors, "status", lambda dev, door=1, factory=None: {"online": True, "state": "forced", "detail": ""})
    monkeypatch.setattr(doors, "open_door", lambda dev, door=1, seconds=None, repo=None, user="", factory=None: calls.append(user) or {"ok": True, "msg": "تم فتح الباب."})
    s, fid, tok = enroll(r, st)
    c, j = s.req("GET", "/api/m/doors")
    assert c == 200 and j["doors"][0]["label"] == "يوجد خلل في الباب"
    c, j = s.req("POST", "/api/m/doors/open", {"id": j["doors"][0]["id"], "door": 1, "action": "open"})
    assert c == 200 and j["ok"] and calls
    assert "doorsView" in iphone_web.JS and "فتح الباب" in iphone_web.JS
