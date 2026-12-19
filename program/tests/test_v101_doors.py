"""101: التحكم بالأبواب (Hikvision ISAPI، Dahua CGI، ZKTeco pyzk) + سجل التدقيق + صفحة «الأبواب والتحكم بالدخول»."""
import os, sys, threading, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import requests
from zkdesk import doors

KEY = bytes(range(32))


# ------------------------------------------------------------------ أدوات وهمية
class Resp:
    def __init__(self, text="", status=200, js=None):
        self.text, self.status_code, self._js = text, status, js

    def json(self):
        if self._js is None:
            raise ValueError("no json")
        return self._js

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError("%d" % self.status_code, response=self)


class FakeHttp:
    """بديل requests.Session: يسجّل الطلبات ويرد حسب أول جزء مطابق من الرابط."""

    def __init__(self, routes=None, fail=None):
        self.routes, self.fail, self.calls = routes or {}, fail, []

    def _hit(self, method, url, **kw):
        self.calls.append((method, url, kw.get("data"), kw.get("headers")))
        if self.fail is not None:
            raise self.fail
        for part, resp in self.routes.items():
            if part in url:
                return resp
        return Resp("", 404)

    def get(self, url, **kw):
        return self._hit("GET", url, **kw)

    def put(self, url, **kw):
        return self._hit("PUT", url, **kw)


class FakeHikSession:
    """نفس شكل hikdevice._Session (base + s + get) بلا شبكة."""

    def __init__(self, http):
        self.base, self.s = "http://10.0.0.5:80", http

    def get(self, path, **kw):
        r = self.s.get(self.base + path, **kw); r.raise_for_status(); return r


def hik(routes=None, fail=None):
    http = FakeHttp(routes, fail)
    return http, (lambda dev: FakeHikSession(http))


HIK = {"id": 1, "name": "البوابة الرئيسية", "ip": "10.0.0.5", "port": 80, "brand": "hikvision", "punch_mode": "door",
       "http_user": "admin", "http_pass": "x"}
DAH = {"id": 2, "name": "باب المستودع", "ip": "10.0.0.6", "port": 80, "brand": "dahua", "punch_mode": "attendance",
       "http_user": "admin", "http_pass": "x"}
ZKD = {"id": 3, "name": "باب الإدارة", "ip": "10.0.0.7", "port": 4370, "brand": "zkteco", "punch_mode": "door", "password": 0}


def _repo():
    from zkdesk import schema
    from zkdesk.repo import Repo
    from zkdesk.sqlsrv import Db
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


def _audits(r):
    return [x["what"] for x in r.audit_list(50) if x["what"].startswith(doors.AUDIT_TAG)]


# ------------------------------------------------------------------ Hikvision
@pytest.mark.parametrize("mode,cmd", [("open", "open"), ("close", "close"), ("always_open", "alwaysOpen"),
                                      ("always_closed", "alwaysClose"), ("normal", "close")])
def test_hik_commands_exact_url_and_xml(mode, cmd):
    http, f = hik({"/RemoteControl/door/": Resp("<ResponseStatus><statusCode>1</statusCode></ResponseStatus>")})
    res = doors.open_door(HIK, 2, factory=f) if mode == "open" else doors.set_mode(HIK, mode, 2, factory=f)
    assert res["ok"], res
    m, url, data, headers = http.calls[-1]
    assert m == "PUT" and url == "http://10.0.0.5:80/ISAPI/AccessControl/RemoteControl/door/2"
    assert data.decode() == ('<RemoteControlDoor version="2.0" xmlns="http://www.isapi.org/ver20/XMLSchema">'
                             '<cmd>%s</cmd></RemoteControlDoor>' % cmd)
    assert headers["Content-Type"] == "application/xml"


def test_hik_refused_and_unsupported():
    bad = "<ResponseStatus><statusCode>4</statusCode><subStatusCode>notSupport</subStatusCode></ResponseStatus>"
    _, f = hik({"/RemoteControl/": Resp(bad)})
    assert doors.open_door(HIK, factory=f) == {"ok": False, "msg": doors.MSG_UNSUPPORTED}
    _, f = hik({"/RemoteControl/": Resp("<ResponseStatus><statusCode>6</statusCode></ResponseStatus>")})
    assert doors.open_door(HIK, factory=f)["msg"] == doors.MSG_REFUSED
    _, f = hik({"/RemoteControl/": Resp("", 401)})
    assert doors.open_door(HIK, factory=f)["msg"] == doors.MSG_AUTH
    _, f = hik(fail=requests.ConnectionError("refused"))
    assert doors.open_door(HIK, factory=f)["msg"] == doors.MSG_OFFLINE


@pytest.mark.parametrize("ws,state", [
    ({"doorLockStatus": [0], "doorStatus": [4], "magneticStatus": [0]}, "closed"),
    ({"doorLockStatus": [1], "doorStatus": [4], "magneticStatus": [1]}, "open"),
    ({"doorLockStatus": [1], "doorStatus": [2], "magneticStatus": [0]}, "held"),
    ({"doorLockStatus": [0], "doorStatus": [3], "magneticStatus": [0]}, "closed"),
    ({"doorLockStatus": [0], "doorStatus": [4], "magneticStatus": [3]}, "forced"),
    ({"doorLockStatus": [4]}, "forced"),
    ({"doorStatus": [1]}, "unknown"),
    ({}, "unknown"),
    ({"doorLockStatus": ["1"], "magneticStatus": ["0"]}, "open"),
])
def test_hik_status_parsing(ws, state):
    http, f = hik({"AcsWorkStatus": Resp(js={"AcsWorkStatus": ws})})
    st = doors.status(HIK, 1, factory=f)
    assert st["online"] and st["state"] == state and st["detail"]
    assert http.calls[-1][1] == "http://10.0.0.5:80/ISAPI/AccessControl/AcsWorkStatus?format=json"


def test_hik_status_second_door_and_errors():
    _, f = hik({"AcsWorkStatus": Resp(js={"AcsWorkStatus": {"magneticStatus": [0, 1]}})})
    assert doors.status(HIK, 2, factory=f)["state"] == "open"
    assert doors.status(HIK, 3, factory=f)["state"] == "unknown"          # باب غير موجود بالرد
    _, f = hik(fail=requests.Timeout("timed out"))
    assert doors.status(HIK, factory=f) == {"online": False, "state": "offline", "detail": doors.MSG_OFFLINE}
    _, f = hik({"AcsWorkStatus": Resp("", 401)})
    st = doors.status(HIK, factory=f)
    assert st["online"] and st["state"] == "unknown" and st["detail"] == doors.MSG_AUTH


def test_hik_test_steps_no_open_unless_asked():
    routes = {"deviceInfo": Resp(js={"DeviceInfo": {"model": "DS-K1T671"}}),
              "AcsWorkStatus": Resp(js={"AcsWorkStatus": {"magneticStatus": [0]}}),
              "/RemoteControl/": Resp("<statusCode>1</statusCode>")}
    http, f = hik(routes)
    steps = doors.test(HIK, factory=f)
    assert [s[0] for s in steps] == ["تسجيل الدخول للجهاز", "قراءة حالة الباب"] and all(s[1] for s in steps)
    assert "DS-K1T671" in steps[0][2] and not any(c[0] == "PUT" for c in http.calls)
    r = _repo()
    steps = doors.test(HIK, open=True, repo=r, user="admin", factory=f)
    assert steps[-1][0] == "تجربة فتح الباب" and steps[-1][1] and any(c[0] == "PUT" for c in http.calls)
    assert len(_audits(r)) == 1
    _, f = hik({"deviceInfo": Resp("", 401)})
    steps = doors.test(HIK, factory=f)
    assert steps == [("تسجيل الدخول للجهاز", False, doors.MSG_AUTH)]


# ------------------------------------------------------------------ Dahua
def dah(routes=None, fail=None):
    http = FakeHttp(routes, fail)
    return http, (lambda dev: http)


def test_dahua_open_close_modes_exact_urls():
    http, f = dah({"cgi-bin": Resp("OK\r\n")})
    assert doors.open_door(DAH, 1, factory=f)["ok"]
    assert http.calls[-1][:2] == ("GET", "http://10.0.0.6:80/cgi-bin/accessControl.cgi?action=openDoor&channel=1&UserID=101&Type=Remote")
    assert doors.set_mode(DAH, "close", 2, factory=f)["ok"]
    assert http.calls[-1][1] == "http://10.0.0.6:80/cgi-bin/accessControl.cgi?action=closeDoor&channel=2"
    for mode, val in (("always_open", "Open"), ("always_closed", "Close"), ("normal", "Normal")):
        assert doors.set_mode(DAH, mode, 2, factory=f)["ok"]
        assert http.calls[-1][1] == "http://10.0.0.6:80/cgi-bin/configManager.cgi?action=setConfig&AccessControl[1].State=%s" % val


def test_dahua_status_and_errors():
    for txt, state in (("Info.status=Close\r\n", "closed"), ("Info.status=Open", "open"), ("Info.status=Break", "forced"), ("weird", "unknown")):
        http, f = dah({"getDoorStatus": Resp(txt)})
        assert doors.status(DAH, 3, factory=f)["state"] == state
        assert http.calls[-1][1] == "http://10.0.0.6:80/cgi-bin/accessControl.cgi?action=getDoorStatus&channel=3"
    _, f = dah({"cgi-bin": Resp("Error\r\nBad Request!", 400)})
    assert doors.open_door(DAH, factory=f)["msg"] == doors.MSG_REFUSED
    _, f = dah({"cgi-bin": Resp("Error")})
    assert doors.open_door(DAH, factory=f)["msg"] == doors.MSG_REFUSED
    _, f = dah({"cgi-bin": Resp("", 401)})
    assert doors.open_door(DAH, factory=f)["msg"] == doors.MSG_AUTH
    _, f = dah(fail=requests.ConnectionError("refused"))
    assert doors.status(DAH, factory=f)["state"] == "offline"
    assert doors.open_door(DAH, factory=f)["msg"] == doors.MSG_OFFLINE


def test_dahua_https_fallback_and_https_port():
    class Http(FakeHttp):
        def get(self, url, **kw):
            self.calls.append(("GET", url, None, None))
            if url.startswith("http://"):
                raise requests.ConnectionError("refused")
            return Resp("OK")
    h = Http(); assert doors.open_door(DAH, factory=lambda d: h)["ok"]
    assert [c[1][:8] for c in h.calls] == ["http://1", "https://"]
    h = Http(); assert doors.open_door({**DAH, "port": 443}, factory=lambda d: h)["ok"]
    assert len(h.calls) == 1 and h.calls[0][1].startswith("https://10.0.0.6:443/")


def test_dahua_test_steps():
    _, f = dah({"getDoorStatus": Resp("Info.status=Close"), "openDoor": Resp("OK")})
    steps = doors.test(DAH, factory=f)
    assert [s[1] for s in steps] == [True, True] and "مغلق" in steps[1][2]
    steps = doors.test(DAH, open=True, factory=f)
    assert steps[-1] == ("تجربة فتح الباب", True, "تم فتح الباب.")
    _, f = dah(fail=requests.ConnectionError("x"))
    assert doors.test(DAH, factory=f) == [("تسجيل الدخول للجهاز", False, doors.MSG_OFFLINE)]


# ------------------------------------------------------------------ ZKTeco
class FakeZK:
    def __init__(self, fail_connect=None, unlock_ok=True):
        self.fail_connect, self.unlock_ok, self.unlocked, self.closed = fail_connect, unlock_ok, [], False

    def connect(self):
        if self.fail_connect:
            raise self.fail_connect
        return self

    def unlock(self, time=3):
        self.unlocked.append(time)
        if not self.unlock_ok:
            raise Exception("Can't open door")
        return True

    def get_device_name(self):
        return "SpeedFace"

    def enable_device(self):
        pass

    def disconnect(self):
        self.closed = True


def test_zk_unlock_status_and_modes():
    z = FakeZK(); f = lambda dev: z
    assert doors.open_door(ZKD, seconds=5, factory=f)["ok"] and z.unlocked == [5] and z.closed
    assert doors.open_door(ZKD, factory=f)["ok"] and z.unlocked[-1] == 3
    st = doors.status(ZKD, factory=f)
    assert st["online"] and st["state"] == "unknown"
    for m in ("always_open", "always_closed", "close", "normal"):
        assert doors.set_mode(ZKD, m, factory=f) == {"ok": False, "msg": "هذا الموديل يدعم الفتح المؤقت فقط."}
    assert doors.set_mode(ZKD, "fly", factory=f)["msg"] == doors.MSG_BAD_MODE
    z2 = FakeZK(unlock_ok=False)
    assert doors.open_door(ZKD, factory=lambda d: z2)["msg"] == doors.MSG_REFUSED and z2.closed


def test_zk_errors_and_test_steps():
    from zk.exception import ZKNetworkError, ZKErrorResponse
    f = lambda dev: FakeZK(fail_connect=ZKNetworkError("can't reach device"))
    assert doors.status(ZKD, factory=f)["state"] == "offline"
    assert doors.open_door(ZKD, factory=f)["msg"] == doors.MSG_OFFLINE
    f = lambda dev: FakeZK(fail_connect=ZKErrorResponse("Unauthenticated"))
    assert doors.open_door(ZKD, factory=f)["msg"] == doors.MSG_ZK_AUTH
    z = FakeZK(); steps = doors.test(ZKD, factory=lambda d: z)
    assert [s[1] for s in steps] == [True, True] and "SpeedFace" in steps[0][2] and not z.unlocked
    steps = doors.test(ZKD, open=True, factory=lambda d: z)
    assert steps[-1][1] and z.unlocked == [3]


# ------------------------------------------------------------------ تدقيق وصلاحيات وأجهزة وأحداث
def test_every_action_is_audited():
    r = _repo()
    _, f = hik({"/RemoteControl/": Resp("<statusCode>1</statusCode>")})
    doors.open_door(HIK, 1, repo=r, user="مدير", factory=f)
    doors.set_mode(HIK, "always_open", 1, repo=r, user="مدير", factory=f)
    _, bad = hik(fail=requests.ConnectionError("x"))
    doors.open_door(HIK, 1, repo=r, user="مدير", factory=bad)
    rows = [x for x in r.audit_list(50) if x["what"].startswith(doors.AUDIT_TAG)]
    assert len(rows) == 3 and all(x["usr"] == "مدير" for x in rows)
    whats = [x["what"] for x in rows]
    assert any("فتح الباب" in w and "البوابة الرئيسية" in w and "10.0.0.5" in w and "الباب 1" in w and w.endswith("تم") for w in whats)
    assert any("إبقاء الباب مفتوحاً" in w for w in whats)
    assert any(("فشل: " + doors.MSG_OFFLINE) in w for w in whats)
    assert all("—" not in w for w in whats)


def test_can_control():
    from zkdesk import perms
    assert doors.can_control({"role": "admin", "perms": ""})
    assert doors.can_control({"role": "custom", "perms": "*"})
    assert doors.can_control({"role": "custom", "perms": "devices,doors.control"})
    assert not doors.can_control({"role": "hr", "perms": "devices,devices.ops"})
    assert doors.can_control("doors.control") and not doors.can_control("devices")
    assert not doors.can_control(None)

    class P:
        def can(self, k):
            return k == doors.PERM
    assert doors.can_control(P())
    assert perms.can({"doors.control"}, doors.PERM)


def test_door_devices_and_today_events():
    from datetime import datetime
    r = _repo()
    r.add_employee(code="77", name_ar="سامر")
    d1 = r.save_device(0, "البوابة", "10.0.0.5", 80, brand="hikvision", punch_mode="door")
    d2 = r.save_device(0, "حضور", "10.0.0.9", 4370, punch_mode="attendance")
    d3 = r.save_device(0, "حضور 2", "10.0.0.10", 4370, punch_mode="attendance")
    assert [d["id"] for d in doors.door_devices(r)] == [d1]
    doors.flag_door(r, d3)
    assert sorted(d["id"] for d in doors.door_devices(r)) == sorted([d1, d3]) and d2 not in [d["id"] for d in doors.door_devices(r)]
    doors.flag_door(r, d3, False)
    assert [d["id"] for d in doors.door_devices(r)] == [d1]
    r.db.x("UPDATE devices SET brand='dahua' WHERE id=?", (d2,))             # Dahua = جهاز أبواب دائماً
    assert d2 in [d["id"] for d in doors.door_devices(r)]
    assert doors.door_count(r, {"id": d1}) == 1
    r.set_setting(doors.DOOR_COUNT_KEY % d1, "2"); assert doors.door_count(r, {"id": d1}) == 2
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    r.audit("جهاز: البوابة", "فتح باب: الموظف رقم 77 الساعة %s" % now)
    r.audit("جهاز: البوابة", "فتح باب: الموظف رقم 88 الساعة 2001-01-01 08:00:00")          # يوم آخر
    _, bad = hik(fail=requests.ConnectionError("x"))
    doors.open_door({**HIK, "id": d1, "name": "البوابة"}, repo=r, user="مدير", factory=bad)
    _, good = hik({"/RemoteControl/": Resp("<statusCode>1</statusCode>")})
    doors.open_door({**HIK, "id": d1, "name": "البوابة"}, repo=r, user="مدير", factory=good)
    ev = doors.today_events(r, 10)
    punches = [e for e in ev if e["kind"] == "punch"]
    remote = [e for e in ev if e["kind"] == "remote"]
    assert len(punches) == 1 and punches[0]["name"] == "سامر" and punches[0]["device"] == "البوابة" and punches[0]["code"] == "77"
    assert len(remote) == 2 and {e["ok"] for e in remote} == {True, False}
    failed = [e for e in remote if not e["ok"]][0]
    assert failed["msg"] == doors.MSG_OFFLINE and failed["device"] == "البوابة" and failed["user"] == "مدير"
    assert remote[0]["method_ar"] == "فتح عن بُعد" and remote[0]["action"] == "فتح الباب"
    s = doors.summary([{"online": True, "state": "open"}, {"online": True, "state": "held"}, {"online": False, "state": "offline"}], ev)
    assert s == {"online": 2, "open": 2, "entries": 2, "denied": 1, "offline": 1}
    assert len(doors.today_events(r, 1)) == 1


def test_methods_and_messages_are_clean_arabic():
    assert doors.METHODS == {"face": "الوجه", "finger": "البصمة", "palm": "كف اليد", "card": "الكرت",
                             "pin": "الرمز السري", "qr": "رمز QR", "remote": "فتح عن بُعد"}
    import unicodedata
    texts = [v for k, v in vars(doors).items() if k.startswith("MSG_")] + list(doors.STATES.values()) + list(doors.ACTIONS.values())
    for t in texts:
        assert "—" not in t and not any(unicodedata.category(ch) == "So" for ch in t), t


# ------------------------------------------------------------------ الصفحة
APP = None


def _app():
    global APP
    from PySide6.QtWidgets import QApplication
    APP = QApplication.instance() or QApplication([])
    return APP


def _pump(cond, secs=5.0):
    end = time.time() + secs
    while time.time() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def _page(monkeypatch, r, sts=None):
    _app()
    from zkdesk.gui import doors_page, pages
    monkeypatch.setattr(pages, "SYNC", True)
    sts = sts or {}
    monkeypatch.setattr(doors, "status", lambda dev, door=1, factory=None: sts.get(dev["id"], {"online": True, "state": "closed", "detail": "الباب مغلق."}))
    return doors_page.DoorsPage(r, None)


def test_page_empty_and_with_doors(monkeypatch):
    r = _repo()
    p = _page(monkeypatch, r)
    assert not p.cards and not p.hint.isHidden() and p.k_online.big.text() == "0"
    d1 = r.save_device(0, "البوابة", "10.0.0.5", 80, brand="hikvision", punch_mode="door")
    d2 = r.save_device(0, "الإدارة", "10.0.0.7", 4370, punch_mode="door")
    p2 = _page(monkeypatch, r, {d2: {"online": False, "state": "offline", "detail": doors.MSG_OFFLINE}})
    assert set(p2.cards) == {(d1, 1), (d2, 1)}
    c1, c2 = p2.cards[(d1, 1)], p2.cards[(d2, 1)]
    assert c1.art.state == "closed" and c2.art.state == "offline"
    assert p2.k_online.big.text() == "1" and p2.k_off.big.text() == "1"
    assert not c2.b_retry.isHidden() and c1.b_retry.isHidden() and not c2.b_open.isEnabled() and c1.b_open.isEnabled()
    assert c2.b_hold.isHidden() and not c1.b_hold.isHidden()                   # ZKTeco: فتح مؤقت فقط
    p2.resize(1300, 900); p2.show(); APP.processEvents(); assert not p2.grab().isNull()
    for st in doors_page_states():
        c1.set_status({"online": st != "offline", "state": st, "detail": ""}); assert not c1.art.grab().isNull()
    p.close(); p2.close()


def doors_page_states():
    return ["closed", "open", "held", "forced", "offline", "unknown"]


def test_page_open_calls_driver_and_confirms_hold(monkeypatch):
    r = _repo()
    d1 = r.save_device(0, "البوابة", "10.0.0.5", 80, brand="hikvision", punch_mode="door")
    p = _page(monkeypatch, r); p.username = "مدير"
    from zkdesk.gui import doors_page, pages
    calls = []
    monkeypatch.setattr(doors, "open_door", lambda dev, door=1, seconds=None, repo=None, user="", factory=None:
                        calls.append(("open", dev["id"], door, user, repo is r)) or {"ok": True, "msg": "تم فتح الباب."})
    monkeypatch.setattr(doors, "set_mode", lambda dev, mode, door=1, repo=None, user="", factory=None:
                        calls.append((mode, dev["id"], door, user, repo is r)) or {"ok": True, "msg": "ok"})
    bg = []
    real = pages.run_bg
    monkeypatch.setattr(pages, "run_bg", lambda owner, fn, cb: bg.append(fn) or real(owner, fn, cb))
    c = p.cards[(d1, 1)]
    c.b_open.click()
    assert calls[0] == ("open", d1, 1, "مدير", True) and bg and c.msg.text() == "تم فتح الباب."
    monkeypatch.setattr(doors_page, "ask", lambda *a: False)
    p.do_action(c, "always_open"); assert len(calls) == 1                     # رفض التأكيد: لا أمر
    monkeypatch.setattr(doors_page, "ask", lambda *a: True)
    p.do_action(c, "always_open"); assert calls[-1][0] == "always_open"
    p.do_action(c, "close"); assert calls[-1][0] == "close"                    # القفل بلا تأكيد
    # فشل الأمر: رسالة خطأ
    pages.LAST_MSG.clear()
    monkeypatch.setattr(doors, "open_door", lambda *a, **k: {"ok": False, "msg": doors.MSG_OFFLINE})
    c.b_open.click()
    assert pages.LAST_MSG and pages.LAST_MSG[-1][1] == doors.MSG_OFFLINE and pages.LAST_MSG[-1][2] is True
    # بلا صلاحية: الأزرار معطلة والأمر لا يُرسل
    p.can = lambda k: k != doors.PERM
    c.set_busy(False); assert not c.b_open.isEnabled()
    n = len(calls); p.do_action(c, "open"); assert len(calls) == n
    p.close()


def test_page_open_runs_off_gui_thread(monkeypatch):
    r = _repo()
    d1 = r.save_device(0, "البوابة", "10.0.0.5", 80, brand="hikvision", punch_mode="door")
    p = _page(monkeypatch, r)
    from zkdesk.gui import pages
    monkeypatch.setattr(pages, "SYNC", False)
    where = []
    monkeypatch.setattr(doors, "open_door", lambda *a, **k: where.append(threading.current_thread() is threading.main_thread()) or {"ok": True, "msg": "تم فتح الباب."})
    c = p.cards[(d1, 1)]
    c.b_open.click()
    assert not c.b_open.isEnabled()                                            # مشغول أثناء الإرسال
    assert _pump(lambda: c.msg.text() == "تم فتح الباب." and not p._st_busy) and where == [False]
    assert _pump(lambda: c.b_open.isEnabled())
    p.close()


def test_page_connection_test(monkeypatch):
    r = _repo()
    d1 = r.save_device(0, "البوابة", "10.0.0.5", 80, brand="hikvision", punch_mode="door")
    p = _page(monkeypatch, r)
    monkeypatch.setattr(doors, "test", lambda dev, door=1, open=False, repo=None, user="", factory=None:
                        [("تسجيل الدخول للجهاز", True, "ok"), ("قراءة حالة الباب", False, "x")])
    c = p.cards[(d1, 1)]
    c.b_test.click()
    assert p.last_test and p.last_test[1][1] is False and "خلل" in c.msg.text()
    from zkdesk.gui import doors_page
    dlg = doors_page.TestDialog(p, "فحص", p.last_test); assert not dlg.grab().isNull()
    p.close()
