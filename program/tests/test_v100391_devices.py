"""100.39.1: التواصل مع جهاز البصمة — تسجيل الوجه/الإصبع/كلمة المرور/الكارت من البرنامج (ZKTeco وHikvision)."""
import os, sys, time
from types import SimpleNamespace as NS
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import schema, zkdevice, hikdevice
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo

KEY = bytes(range(32))


def _repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


def _U(uid, user_id, privilege=0, password="", group_id="", card=0, name="x"):
    return NS(uid=uid, user_id=str(user_id), privilege=privilege, password=password, group_id=group_id, card=card, name=name)


class ZK:
    """جهاز ZKTeco وهمي: بيسجّل الأوامر اللي وصلته."""
    def __init__(self, users=(), refuse=(), temps=None, faces=3, grow=True):
        self.users = {u.uid: u for u in users}; self.refuse = set(refuse); self.temps = set(temps or ())
        self.faces, self.grow, self.calls, self.sent_ids = faces, grow, [], []

    def get_users(self): return list(self.users.values())
    def set_user(self, uid, name, privilege, password, group_id, user_id, card):
        self.calls.append(("set", uid, user_id)); self.users[uid] = _U(uid, user_id, privilege, password, group_id, card, name)
    def get_user_template(self, uid, temp_id=0, user_id=""):
        return NS(template=b"T", size=1) if (uid, temp_id) in self.temps else None
    def delete_user_template(self, uid=0, temp_id=0, user_id=""):
        self.calls.append(("del", uid, temp_id)); self.temps.discard((uid, temp_id)); return True
    def enroll_user(self, uid=0, temp_id=0, user_id=""):
        self.calls.append(("enroll", uid, temp_id, user_id)); return True
    def read_sizes(self):
        if self.grow and any(c[0] == "start" for c in self.calls):
            self.faces = 4
    def cancel_capture(self): self.calls.append(("cancel",))
    def verify_user(self): self.calls.append(("verify",))
    def reg_event(self, x): self.calls.append(("reg",))
    def _ZK__send_command(self, cmd, data=b""):
        fid = data[24]; self.sent_ids.append(fid)
        if fid in self.refuse:
            return {"status": False}
        self.calls.append(("start", fid)); return {"status": True}


@pytest.fixture
def fast(monkeypatch):
    monkeypatch.setattr(zkdevice, "_conn", lambda dev, factory=None: factory)
    monkeypatch.setattr(zkdevice, "_bye", lambda c: None)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    t = [0.0]
    monkeypatch.setattr(time, "time", lambda: t.__setitem__(0, t[0] + 5) or t[0])
    zkdevice._BUSY.clear()


def _emp(r, code="8", **kw):
    return r.employee(r.add_employee(code=code, name_ar="سعد", **kw))


def test_face_opens_face_screen_with_111_first(fast):
    r = _repo(); dev = ZK()
    res = zkdevice.enroll_employee(r, {"ip": "1"}, _emp(r), zkdevice.FACE_ID, dev)
    assert res["ok"] is True and dev.sent_ids == [111]                    # أمر شاشة تسجيل الوجه بأجهزة الوجه الحديثة
    assert ("verify",) in dev.calls                                     # ورجع لوضع البصم العادي


def test_face_falls_back_to_50_on_old_firmware(fast):
    r = _repo(); dev = ZK(refuse={111})
    assert zkdevice.enroll_employee(r, {"ip": "1"}, _emp(r), zkdevice.FACE_ID, dev)["ok"] is True
    assert dev.sent_ids == [111, 50]


def test_face_refused_by_device_gives_clear_message(fast):
    r = _repo(); dev = ZK(refuse={111, 50})
    res = zkdevice.enroll_employee(r, {"ip": "1"}, _emp(r), zkdevice.FACE_ID, dev)
    assert not res["ok"] and "شاشة تسجيل الوجه" in res["msg"]


def test_face_reenrol_is_unknown_not_failure(fast):
    r = _repo(); dev = ZK(grow=False)                                   # استبدال وجه: العدد ما بيزيد
    res = zkdevice.enroll_employee(r, {"ip": "1"}, _emp(r), zkdevice.FACE_ID, dev, replace=True)
    assert res.get("unknown") and not res["ok"]
    res = zkdevice.enroll_employee(r, {"ip": "1"}, _emp(r, "9"), zkdevice.FACE_ID, ZK(grow=False))
    assert res["ok"] is False and not res.get("unknown")                 # وجه جديد وما زاد العدد = ما وصل وجه


def test_finger_already_registered_asks_then_replaces(fast):
    r = _repo(); e = _emp(r); uid = int(e["device_uid"])
    dev = ZK(users=[_U(uid, "8")], temps={(uid, 1)})
    res = zkdevice.enroll_employee(r, {"ip": "1"}, e, 1, dev)
    assert res.get("exists") and not any(c[0] in ("enroll", "del") for c in dev.calls)   # ما انمسح شي قبل الموافقة
    res = zkdevice.enroll_employee(r, {"ip": "1"}, e, 1, dev, replace=True)
    assert res["ok"] and ("del", uid, 1) in dev.calls and ("enroll", uid, 1, "8") in dev.calls


def test_employee_added_at_device_panel_is_not_duplicated(fast):
    r = _repo(); e = _emp(r, "15")
    dev = ZK(users=[_U(3, "15")])                                       # انضاف من لوحة الجهاز برقم داخلي 3
    res = zkdevice.enroll_employee(r, {"ip": "1"}, e, 0, dev)
    assert res["ok"] and res["uid"] == 3
    assert not [c for c in dev.calls if c[0] == "set"] and ("enroll", 3, 0, "15") in dev.calls
    assert int(r.employee(e["id"])["device_uid"]) == 3
    zkdevice.push_users(r, {"ip": "1"}, dev, ["15"])
    assert sorted(u.uid for u in dev.users.values() if u.user_id == "15") == [3]


def test_two_enrolments_on_same_device_blocked(fast):
    r = _repo(); zkdevice._BUSY.add("1:None")
    res = zkdevice.enroll_employee(r, {"ip": "1"}, _emp(r), 0, ZK())
    assert not res["ok"] and "جارية" in res["msg"]


def test_timeout_message_is_arabic(fast):
    class Slow(ZK):
        def enroll_user(self, **k):
            import socket
            raise socket.timeout("timed out")
    r = _repo(); res = zkdevice.enroll_employee(r, {"ip": "1"}, _emp(r), 0, Slow())
    assert not res["ok"] and "لم يستجب" in res["msg"]
    assert not zkdevice._BUSY                                           # الجهاز ما بيضل «مشغول» بعد الفشل


def test_password_keeps_card_and_admin_and_validates(fast):
    r = _repo(); e = _emp(r, "7"); uid = int(e["device_uid"])
    dev = ZK(users=[_U(uid, "7", privilege=14, card=5566)])
    assert "أرقام فقط" in zkdevice.set_device_password(r, {}, e, "12ab", dev)["msg"]
    assert "أرقام فقط" in zkdevice.set_device_password(r, {}, e, "123456789", dev)["msg"]
    res = zkdevice.set_device_password(r, {}, e, "2468", dev)
    u = dev.users[uid]
    assert res["ok"] and (u.password, u.privilege, u.card) == ("2468", 14, 5566)
    assert zkdevice.set_device_password(r, {}, e, "", dev)["cleared"] and dev.users[uid].password == ""


def test_card_number_validated_and_reported(fast):
    r = _repo(); e = _emp(r, "7")
    assert "أطول" in zkdevice.set_device_card(r, {}, dict(e, card_no="99999999999"), ZK())["msg"]
    assert "أرقام" in zkdevice.set_device_card(r, {}, dict(e, card_no="12a"), ZK())["msg"]
    r.update_employee(e["id"], card_no="123456")
    dev = ZK(); res = zkdevice.set_device_card(r, {}, r.employee(e["id"]), dev)
    assert res["ok"] and [u.card for u in dev.users.values()] == [123456]
    assert zkdevice.capture_card({"brand": "zkteco"})["unsupported"]


def test_read_methods_lists_registered_fingers(fast):
    class D(ZK):
        def get_templates(self): return [NS(uid=1, fid=0), NS(uid=1, fid=6)]
    res = zkdevice.read_methods({}, D(users=[_U(1, "1")]))
    assert res["users"]["1"]["fids"] == [0, 6] and res["users"]["1"]["fingers"] == 2


# ---------------------------------------------------------------- Hikvision
class Hik:
    def __init__(self, dev=None, users=(), face_steps=("0", "50", "100")):
        self.users = set(users); self.log = []; self.face_steps = list(face_steps)

    def __call__(self, dev):                     # hikdevice._conn بينادي factory(dev)
        return self

    def get(self, path, **kw):
        self.log.append(("GET", path))
        if "CaptureCardInfo" in path:
            return NS(json=lambda: {"CardInfo": {"cardNo": "7788990"}})
        raise RuntimeError(path)

    def post(self, path, body=None, **kw):
        self.log.append(("POST", path, body))
        if "UserInfo/Search" in path:
            n = int(body["UserInfoSearchCond"]["EmployeeNoList"][0]["employeeNo"] in self.users)
            return NS(json=lambda: {"UserInfoSearch": {"numOfMatches": n}})
        if "UserInfo/Record" in path:
            self.users.add(body["UserInfo"]["employeeNo"])
        return NS(json=lambda: {"statusCode": 1})

    def post_raw(self, path, data, ctype="application/xml", **kw):
        self.log.append(("RAW", path, data))
        if "CaptureFingerPrint" in path:
            return NS(text='<CaptureFingerPrint xmlns="x"><fingerData>QUJD</fingerData><fingerNo>2</fingerNo></CaptureFingerPrint>')
        if "CaptureFaceData" in path:
            p = self.face_steps.pop(0) if self.face_steps else "100"
            url = "<faceDataUrl>http://dev/pic/1.jpg</faceDataUrl>" if p == "100" else ""
            return NS(text="<CaptureFaceData><captureProgress>%s</captureProgress>%s</CaptureFaceData>" % (p, url))
        raise RuntimeError(path)

    def put(self, path, body=None, **kw):
        self.log.append(("PUT", path, body)); return NS(json=lambda: {})


HDEV = {"brand": "hikvision", "ip": "10.0.0.9", "port": 80}


def test_hik_finger_capture_and_save(fast):
    r = _repo(); e = _emp(r, "11"); h = Hik()
    res = zkdevice.enroll_employee(r, HDEV, e, 1, h)
    assert res["ok"]
    raw = [x for x in h.log if x[0] == "RAW"][0]
    assert "CaptureFingerPrint" in raw[1] and "<fingerNo>2</fingerNo>" in raw[2]
    save = [x for x in h.log if x[0] == "POST" and "FingerPrintDownload" in x[1]][0][2]["FingerPrintCfg"]
    assert (save["employeeNo"], save["fingerPrintID"], save["fingerData"]) == ("11", 2, "QUJD")
    assert "11" in h.users                                              # انضاف الموظف قبل الالتقاط


def test_hik_face_waits_for_capture_then_records(fast, monkeypatch):
    monkeypatch.setattr(hikdevice.time, "sleep", lambda s: None)
    r = _repo(); e = _emp(r, "11"); h = Hik(users={"11"})
    res = zkdevice.enroll_employee(r, HDEV, e, zkdevice.FACE_ID, h)
    assert res["ok"]
    assert len([x for x in h.log if x[0] == "RAW"]) == 3                  # 0% → 50% → 100%
    rec = [x for x in h.log if x[0] == "POST" and "FaceDataRecord" in x[1]][0][2]
    assert rec["FPID"] == "11" and rec["faceURL"].endswith("1.jpg")


def test_hik_password_card_and_capture(fast):
    r = _repo(); e = _emp(r, "11"); h = Hik(users={"11"})
    assert zkdevice.set_device_password(r, HDEV, e, "1234", h)["ok"]
    put = [x for x in h.log if x[0] == "PUT"][0]
    assert "UserInfo/Modify" in put[1] and put[2]["UserInfo"] == {"employeeNo": "11", "password": "1234"}
    cap = zkdevice.capture_card(HDEV, 30, h)
    assert cap == {"ok": True, "card": "7788990"}
    res = zkdevice.set_device_card(r, HDEV, dict(e, card_no=cap["card"]), h)
    body = [x for x in h.log if x[0] == "POST" and "CardInfo/Record" in x[1]][0][2]
    assert res["ok"] and body["CardInfo"]["cardNo"] == "7788990" and body["CardInfo"]["employeeNo"] == "11"


def test_hik_unsupported_model_message(fast):
    class Old(Hik):
        def post_raw(self, *a, **k):
            ex = RuntimeError("404"); ex.response = NS(status_code=404); raise ex
    r = _repo(); res = zkdevice.enroll_employee(r, HDEV, _emp(r, "11"), 0, Old())
    assert not res["ok"] and "لا يدعم" in res["msg"]


# ---------------------------------------------------------------- الواجهة
def _page(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    from test_v100350 import _win
    qa, r, w = _win()
    from zkdesk.gui import pages
    pages.SYNC = True
    w.open("devices"); pg = w.stack.currentWidget()
    pg = pg if hasattr(pg, "_enroll_with") else next(x for x in w.findChildren(pages.DevicesPage))
    return qa, r, w, pg, pages


def test_page_password_needs_matching_confirmation(tmp_path, monkeypatch, fast):
    qa, r, w, pg, pages = _page(tmp_path, monkeypatch)
    did = r.save_device(None, "Z1", "10.0.0.2"); pg.refresh(); pg.selected_id = did
    e = _emp(r, "21"); pg._picked = e
    sent = []
    monkeypatch.setattr(zkdevice, "set_device_password", lambda *a, **k: sent.append(a[3]) or {"ok": True})
    answers = iter([("1234", True), ("1243", True)])
    monkeypatch.setattr(pages.QInputDialog, "getText", staticmethod(lambda *a, **k: next(answers)), raising=False)
    from PySide6.QtWidgets import QInputDialog
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: next(answers)))
    pg.on_set_password()
    assert sent == []                                                    # ما تطابقوا = ما انبعث شي
    answers = iter([("1234", True), ("1234", True)]); pg._picked = e
    pg.on_set_password()
    assert sent == ["1234"] and pg._meth_cache(did)["users"]["21"]["pw"]
    from test_v100350 import _close
    _close(w)


def test_page_finger_picker_marks_registered_and_replaces(tmp_path, monkeypatch, fast):
    qa, r, w, pg, pages = _page(tmp_path, monkeypatch)
    did = r.save_device(None, "Z1", "10.0.0.2"); pg.refresh(); pg.selected_id = did
    e = _emp(r, "21")
    pg._meth_save(did, {"t": "x", "users": {"21": {"fingers": 1, "fids": [1]}}, "caps": {}})
    pg.refresh(); pg.selected_id = did; pg._fill_methods()
    row = [i for i, x in enumerate(pg._meth_rows) if x["code"] == "21"][0]
    seen = {}
    from PySide6.QtWidgets import QInputDialog

    def pick(parent, title, label, items, cur, editable):
        seen["items"], seen["cur"] = items, cur
        return items[1], True                                            # اختار الإصبع المسجّل
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(pick))
    monkeypatch.setattr(pages, "ask", lambda *a: True)
    calls = []
    monkeypatch.setattr(zkdevice, "enroll_employee", lambda repo, d, emp, f, fac=None, replace=False: calls.append((f, replace)) or {"ok": True})
    pg._meth_click(row, 3)
    assert seen["items"][1].startswith("✓") and seen["cur"] == 0          # أول إصبع فاضي هو الافتراضي
    assert calls == [(1, True)]
    assert pg._meth_cache(did)["users"]["21"]["fingers"] == 1            # الاستبدال ما بيزيد العدد
    from test_v100350 import _close
    _close(w)
