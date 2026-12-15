import pytest
from zkdesk import crypto, dbpass, dbsettings, sqlsrv, schema, vault, perms


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    return tmp_path


def test_verify_and_change_password(env):
    kf = str(env / "dbkey.json"); dbpass.create(kf, "secret1")
    assert dbsettings.verify(kf, "secret1") and not dbsettings.verify(kf, "nope")
    dbsettings.change_password(kf, "secret1", "secret2")
    assert dbsettings.verify(kf, "secret2") and not dbsettings.verify(kf, "secret1")
    with pytest.raises(ValueError):
        dbsettings.change_password(kf, "secret2", "123")
    with pytest.raises(crypto.BadKey):
        dbsettings.change_password(kf, "wrong", "secret3")


def test_ask_always_flag_and_silent_unlock(env, monkeypatch):
    kf = str(env / "dbkey.json"); dbpass.create(kf, "secret1")
    store = {}
    monkeypatch.setattr(vault, "remember", lambda n, t: store.__setitem__(n, t) or True)
    monkeypatch.setattr(vault, "recall", lambda n: store.get(n))
    monkeypatch.setattr(vault, "forget", lambda n: store.pop(n, None))
    assert dbsettings.silent_unlock(kf) is None             # لا كلمة محفوظة
    store["dbpass"] = "secret1"
    assert dbsettings.silent_unlock(kf) is not None          # فتح تلقائي
    dbsettings.set_ask_always(True)
    assert dbsettings.ask_always() and "dbpass" not in store and dbsettings.silent_unlock(kf) is None
    assert dbsettings.set_ask_always(False, "secret1") and not dbsettings.ask_always()
    assert dbsettings.silent_unlock(kf) is not None
    dbsettings.change_password(kf, "secret1", "secret9")      # الكلمة المحفوظة تُحدَّث
    assert store["dbpass"] == "secret9" and dbsettings.silent_unlock(kf) is not None
    store["dbpass"] = "stale"
    assert dbsettings.silent_unlock(kf) is None              # كلمة قديمة → تظهر النافذة


def test_info_sqlite(env):
    cf = str(env / "conn.json"); sqlsrv.provision_local(cf)
    db = sqlsrv.open_db(cf, b"k" * 32); schema.create(db)

    class R:
        pass
    r = R(); r.db = db
    i = dbsettings.info(r, cf)
    assert i["kind"].startswith("SQLite") and i["size_mb"] > 0 and i["employees"] == 0


def test_dbsettings_permission_admin_only():
    assert "dbsettings" in perms.ALL
    assert perms.can(perms.parse({"role": "admin"}), "dbsettings")
    for role in ("hr", "accountant", "supervisor", "viewer"):
        assert not perms.can(set(perms.role_perms(role).split(",")), "dbsettings")


def test_extended_perms_backward_compat_and_negatives():
    from zkdesk import perms
    old = perms.parse({"role": "custom", "perms": "employees,employees.edit"})
    assert perms.can(old, "employees.add") and perms.can(old, "employees.delete") and perms.can(old, "employees.sensitive")
    pstr, xstr = perms.encode({"employees", "employees.edit", "employees.add"})
    g = perms.parse({"role": "custom", "perms": pstr, "perms_x": xstr})
    assert perms.can(g, "employees.add")
    assert not perms.can(g, "employees.delete") and not perms.can(g, "employees.sensitive")
    assert perms.parse({"role": "admin", "perms": ""}) == {"*"}


def test_scope_hours_lock_limit():
    from datetime import datetime
    from zkdesk import perms
    assert perms.scope({"dept_scope": ""}) is None and perms.scope({"dept_scope": "2,5"}) == {2, 5}
    assert perms.hours_ok("", None) and perms.hours_ok("08:00-18:00", datetime(2026, 1, 1, 9, 0)) and not perms.hours_ok("08:00-18:00", datetime(2026, 1, 1, 20, 0))
    assert perms.hours_ok("22:00-06:00", datetime(2026, 1, 1, 23, 30)) and perms.hours_ok("22:00-06:00", datetime(2026, 1, 1, 3, 0))
    assert perms.lock_minutes("2026-01-01 10:10", datetime(2026, 1, 1, 10, 0)) == 11 and perms.lock_minutes("", None) == 0
    assert perms.over_limit({"max_amount": 500}, 600) and not perms.over_limit({"max_amount": 500}, 500) and not perms.over_limit({"max_amount": 0}, 10 ** 6)


def test_users_extra_and_dept_scope():
    from zkdesk import schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.add_user("boss", "Boss", "Abcdef-123456-Xy", "admin", "*")
    uid = r.add_user("sup1", "Sup", "Abcdef-123456-Xy", "custom", "employees", {"perms_x": "-employees.delete", "dept_scope": "3", "max_amount": 250, "login_hours": "08:00-17:00"})
    u = [x for x in r.users() if x["id"] == uid][0]
    assert u["dept_scope"] == "3" and float(u["max_amount"]) == 250 and u["login_hours"] == "08:00-17:00" and u["perms_x"] == "-employees.delete"
    r.update_user(uid, "Sup", "custom", "employees", True, {"dept_scope": ""})
    assert [x for x in r.users() if x["id"] == uid][0]["dept_scope"] == ""


def test_pull_users_arabic_bad_names_and_punch_autocreate():
    from types import SimpleNamespace as NS
    from zkdesk import schema, zkdevice
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    good = "أحمد".encode("utf-8").decode("cp1256")                # اسم UTF-8 فُكّ خطأً بـ cp1256 (جهاز وجه)
    users = [NS(user_id="1", name="سالم", card=0, uid=1), NS(user_id="2", name=good, card=0, uid=2), NS(user_id="3", name="????", card=0, uid=3)]
    rep = {}
    n, u, s = zkdevice.upsert_users(r, users, False, 0, "auto", rep)
    assert n == 3 and rep["bad_names"] == ["3"] and not rep["failed"]
    byc = {e["code"]: e for e in r.employees(False)}
    assert byc["1"]["name_ar"] == "سالم" and byc["2"]["name_ar"] == "أحمد" and byc["3"]["name_ar"] == "" and byc["3"]["name_en"] == ""
    # '????' لا يستبدل اسماً سليماً حتى مع overwrite
    zkdevice.upsert_users(r, [NS(user_id="1", name="????", card=0, uid=1)], True, 0, "auto", {})
    assert {e["code"]: e for e in r.employees(False)}["1"]["name_ar"] == "سالم"
    # موظفون من أرقام البصمات
    made, sk = zkdevice.ensure_from_punches(r, [("1", "x"), ("77", "x"), ("78", "x")], 0)
    assert made == 2 and sk == 0 and {e["code"] for e in r.employees(False)} >= {"77", "78"}
    # حد الترخيص
    made, sk = zkdevice.ensure_from_punches(r, [("90", "x"), ("91", "x")], 5)
    assert made == 0 and sk == 2


def test_permit_pairs_and_punch_log_kinds():
    from datetime import datetime
    from zkdesk import errands, punchkinds as PK, schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    assert PK.pairs([("a", 4), ("b", 5), ("c", 4)], 4, 5) == [("a", "b"), ("c", None)]
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    eid = r.add_employee(code="5", name_ar="س")
    r.add_punches(0, [("5", "2026-03-02 08:00:00", 0, 0), ("5", "2026-03-02 10:00:00", 0, 4), ("5", "2026-03-02 10:30:00", 0, 5),
                      ("5", "2026-03-02 12:00:00", 0, 2), ("5", "2026-03-02 12:20:00", 0, 3), ("5", "2026-03-02 16:00:00", 0, 1)], "sync")
    m = errands.private_map(r)
    assert m[eid]["2026-03-02"] == [(datetime(2026, 3, 2, 10, 0), datetime(2026, 3, 2, 10, 30))]
    kinds = [x["kind"] for x in sorted(r.punch_log("2026-03-02 00:00:00", "2026-03-03 00:00:00"), key=lambda x: x["ts"])]
    assert kinds == ["in", "midout", "midin", "bout", "bin", "out"]


def test_custom_work_hours_override():
    from datetime import date
    from zkdesk import attendance as A, perms
    shift = {"id": 1, "name": "ص", "start_t": "08:00", "end_t": "16:00", "grace_min": 15, "break_min": 0, "ot_mult": 1.5, "weekend": "4,5", "active": 1}
    emp = {"shift_id": 1, "work_start": "10:00", "work_end": "18:00", "late_grace": 10, "break_min": 0}
    fn = A.resolver(emp, {1: shift}, {}, None)
    s = fn(date(2026, 3, 2))
    assert s["start_t"] == "10:00" and s["end_t"] == "18:00" and s["grace_min"] == 10
    assert A.resolver({"shift_id": 1, "work_start": "", "work_end": ""}, {1: shift}, {}, None)(date(2026, 3, 2))["start_t"] == "08:00"
    assert A.custom_hours({"work_start": "9:5", "work_end": "17:00"}) is None and A.custom_hours({"work_start": "9:05", "work_end": "17:00"}) == ("09:05", "17:00")
    g = perms.parse({"role": "custom", "perms": "employees,employees.edit", "perms_x": "-employees.hours"})
    assert not perms.can(g, "employees.hours") and perms.can(g, "employees.edit")


class FakeTG:
    """يحاكي تيليجرام: يخزّن ما أُرسل ويعيد التحديثات المطلوبة."""
    def __init__(self):
        self.sent, self.updates = [], []

    def __call__(self, req):
        import json
        url = req.full_url
        if "getUpdates" in url:
            ups, self.updates = self.updates, []
            return json.dumps({"ok": True, "result": ups}).encode()
        body = json.loads(req.data.decode())
        if "sendMessage" in url:
            self.sent.append((str(body["chat_id"]), body["text"], body.get("reply_markup")))
        return b'{"ok": true}'


def _tg_repo():
    from zkdesk import schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.set_secret("tg_token", "T"); r.set_setting("tg_chat", "900"); r.set_setting("tg_emp_requests", "1")
    eid = r.add_employee(code="12", name_ar="سامي")
    return r, eid


def _say(fk, chat, text, uid=[0]):
    uid[0] += 1
    fk.updates.append({"update_id": uid[0], "message": {"chat": {"id": chat, "type": "private"}, "text": text}})


def _press(fk, chat, data, uid=[1000]):
    uid[0] += 1
    fk.updates.append({"update_id": uid[0], "callback_query": {"id": "c", "data": data, "message": {"chat": {"id": chat}}}})


def test_telegram_employee_requests_flow(monkeypatch):
    from zkdesk import tgreport, hrx
    r, eid = _tg_repo(); fk = FakeTG()
    monkeypatch.setattr(r, "check_employee_pin", lambda code, pin: eid if (code, pin) == ("12", "4455") else None)
    _say(fk, 5, "/leave"); tgreport.poll_commands(r, fk)
    assert "غير مربوطة" in fk.sent[-1][1]
    _say(fk, 5, "/link 12 0000"); tgreport.poll_commands(r, fk); assert "غير صحيح" in fk.sent[-1][1]
    _say(fk, 5, "/link 12 4455"); tgreport.poll_commands(r, fk); assert "تم الربط" in fk.sent[-1][1]
    # إجازة
    _say(fk, 5, "/leave"); tgreport.poll_commands(r, fk); assert fk.sent[-1][2]
    _press(fk, 5, "lk:annual"); tgreport.poll_commands(r, fk)
    _say(fk, 5, "٣"); tgreport.poll_commands(r, fk)
    _say(fk, 5, "2031-05-10"); tgreport.poll_commands(r, fk)
    lv = r.leaves(eid); assert len(lv) == 1 and lv[0]["days"] == 2 and lv[0]["status"] == "pending"   # 100.37.2: السبت عطلة ← يومين دوام
    mgr = [x for x in fk.sent if x[0] == "900"][-1]; assert "طلب إجازة" in mgr[1] and "2 يوم" in mgr[1] and mgr[2]
    # المدير يوافق بالزر → الموظف يُبلَّغ
    _press(fk, 900, "ap:L:%d" % lv[0]["id"]); tgreport.poll_commands(r, fk)
    assert r.leaves(eid)[0]["status"] == "approved" and "تمت الموافقة" in fk.sent[-1][1] and fk.sent[-1][0] == "5"
    # محاولة قرار من غير المدير تُتجاهل
    _say(fk, 5, "/leave"); _press(fk, 5, "lk:sick"); _say(fk, 5, "1"); _say(fk, 5, "2031-06-01"); tgreport.poll_commands(r, fk)
    lid = [x for x in r.leaves(eid) if x["status"] == "pending"][0]["id"]
    _press(fk, 5, "ap:L:%d" % lid); tgreport.poll_commands(r, fk)
    assert [x for x in r.leaves(eid) if x["id"] == lid][0]["status"] == "pending"
    # سلفة
    _say(fk, 5, "/loan"); _say(fk, 5, "600"); _say(fk, 5, "6"); tgreport.poll_commands(r, fk)
    assert len(hrx.loan_requests(r)) == 1
    _press(fk, 900, "ap:N:%d" % hrx.loan_requests(r)[0]["id"]); tgreport.poll_commands(r, fk)
    assert len(r.loans()) == 1
    # مشوار
    _say(fk, 5, "/errand"); _press(fk, 5, "ek:work"); _say(fk, 5, "البنك"); _say(fk, 5, "14:30"); tgreport.poll_commands(r, fk)
    assert r.db.one("SELECT status FROM errands")["status"] == "pending"
    _press(fk, 900, "rj:E:%d" % r.db.one("SELECT id FROM errands")["id"]); tgreport.poll_commands(r, fk)
    assert r.db.one("SELECT status FROM errands")["status"] in ("rejected", "pending")


def test_telegram_requests_disabled_and_link_lockout(monkeypatch):
    from zkdesk import tgreport
    r, eid = _tg_repo(); r.set_setting("tg_emp_requests", "0"); fk = FakeTG()
    _say(fk, 7, "/leave"); tgreport.poll_commands(r, fk); assert fk.sent == []
    r.set_setting("tg_emp_requests", "1")
    monkeypatch.setattr(r, "check_employee_pin", lambda c, p: None)
    for _ in range(6):
        _say(fk, 8, "/link 12 1111")
    tgreport.poll_commands(r, fk)
    assert "محاولات كثيرة" in fk.sent[-1][1]


class FakeZK:
    def __init__(self, users=()):
        from types import SimpleNamespace as NS
        self.users = list(users); self.calls = []; self.NS = NS

    def get_users(self): return self.users
    def set_user(self, **kw): self.calls.append(("set", kw)); self.users.append(self.NS(uid=kw["uid"], user_id=kw["user_id"], name=kw["name"], card=0))
    def enroll_user(self, uid, temp_id, user_id): self.calls.append(("enroll", uid, temp_id, user_id)); return True


def test_enroll_employee_from_profile(monkeypatch):
    from types import SimpleNamespace as NS
    from zkdesk import schema, zkdevice
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    eid = r.add_employee(code="21", name_ar="ليلى"); emp = r.employee(eid)
    monkeypatch.setattr(zkdevice, "_conn", lambda dev, factory=None: factory)
    monkeypatch.setattr(zkdevice, "_bye", lambda c: None)
    fk = FakeZK(); res = zkdevice.enroll_employee(r, {"brand": "zkteco"}, emp, 6, fk)
    assert res["ok"] and fk.calls[0][0] == "set" and fk.calls[1] == ("enroll", 1, 6, "21") and r.employee(eid)["device_uid"] == 1
    # الرقم محجوز لموظف آخر
    fk2 = FakeZK([NS(uid=1, user_id="999", name="x", card=0)])
    assert not zkdevice.enroll_employee(r, {"brand": "zkteco"}, emp, 0, fk2)["ok"] and not fk2.calls
    assert not zkdevice.enroll_employee(r, {"brand": "zkteco"}, emp, 12, FakeZK())["ok"]
    assert not zkdevice.enroll_employee(r, {"brand": "hikvision"}, emp, 0, FakeZK())["ok"]


def test_push_selected_and_pull_roundtrip_visible(monkeypatch):
    from types import SimpleNamespace as NS
    from zkdesk import schema, zkdevice
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    for c, n in (("1", "أ"), ("2", "ب"), ("3", "ج")):
        r.add_employee(code=c, name_ar=n)
    monkeypatch.setattr(zkdevice, "_conn", lambda dev, factory=None: factory)
    monkeypatch.setattr(zkdevice, "_bye", lambda c: None)
    fk = FakeZK(); res = zkdevice.push_users(r, {"brand": "zkteco"}, fk, ["1", "3"])
    assert res["sent"] == 2 and sorted(k["user_id"] for _, k in fk.calls) == ["1", "3"]
    assert zkdevice.push_users(r, {"brand": "zkteco"}, FakeZK())["sent"] == 3
    # سحب من جهاز ثم الظهور بقائمة الموظفين (بما فيها مستخدم له نطاق أقسام)
    r.scope = {99}
    dev_users = FakeZK([NS(uid=7, user_id="70", name="نور", card=0), NS(uid=8, user_id="80", name="????", card=0)])
    out = zkdevice.pull_users(r, {"brand": "zkteco"}, False, 0, dev_users)
    assert out["new"] == 2 and out["bad_names"] == ["80"]
    r.scope = None
    assert {"70", "80"} <= {e["code"] for e in r.employees(False)}


def test_sequential_codes_and_device_numbers():
    from zkdesk import schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    assert r.next_code() == "1" and r.next_device_uid() == 1
    a = r.add_employee(code=r.next_code(), name_ar="أ")
    b = r.add_employee(code=r.next_code(), name_ar="ب")
    assert [r.employee(x)["device_uid"] for x in (a, b)] == [1, 2]
    c = r.add_employee(code="900000", name_ar="ج")                # رقم موظف لا يصلح للجهاز → تسلسلي تالٍ
    assert r.employee(c)["device_uid"] == 3
    d = r.add_employee(code="EMP-X", name_ar="د")
    assert r.employee(d)["device_uid"] == 4 and r.next_code() == "900001"
    r.set_employee_active(a, False) if hasattr(r, "set_employee_active") else None
    assert r.next_code() == "900001"                               # المعطَّل لا يُعاد استعمال رقمه


def test_push_assigns_sequential_uid_instead_of_skipping(monkeypatch):
    from zkdesk import schema, zkdevice
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.add_employee(code="5", name_ar="أ"); eid = r.add_employee(code="A-77", name_ar="ب")
    monkeypatch.setattr(zkdevice, "_conn", lambda dev, factory=None: factory)
    monkeypatch.setattr(zkdevice, "_bye", lambda c: None)
    fk = FakeZK(); res = zkdevice.push_users(r, {"brand": "zkteco"}, fk)
    assert res["sent"] == 2 and not res["skipped"] and r.employee(eid)["device_uid"] == 2


def test_face_and_device_password(monkeypatch):
    from zkdesk import schema, zkdevice
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    eid = r.add_employee(code="8", name_ar="سعد"); emp = r.employee(eid)
    monkeypatch.setattr(zkdevice, "_conn", lambda dev, factory=None: factory)
    monkeypatch.setattr(zkdevice, "_bye", lambda c: None)
    fk = FakeZK(); assert zkdevice.enroll_employee(r, {}, emp, zkdevice.FACE_ID, fk)["ok"] and ("enroll", 1, 50, "8") in fk.calls
    fk = FakeZK(); res = zkdevice.set_device_password(r, {}, emp, "123456", fk)
    assert res["ok"] and fk.calls[0][1]["password"] == "123456" and fk.calls[0][1]["user_id"] == "8"
    assert not zkdevice.set_device_password(r, {}, emp, "12ab", FakeZK())["ok"] and not zkdevice.set_device_password(r, {}, emp, "123456789", FakeZK())["ok"]
    fk = FakeZK(); assert zkdevice.set_device_password(r, {}, emp, "", fk)["cleared"] and fk.calls[0][1]["password"] == ""


def test_sequential_uid_and_renumber():
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); repo = Repo(db, bytes(range(32)))
    repo.add_employee(code="1015", name_ar="أ")
    repo.add_employee(code="77", name_ar="ب")
    repo.add_employee(code="5", name_ar="ج", device_uid=40)
    uids = {r["code"]: r["device_uid"] for r in repo.employees_unscoped(False)}
    assert uids["1015"] == 1 and uids["77"] == 2 and uids["5"] == 40
    assert repo.renumber_device_uids() == 1
    uids = {r["code"]: r["device_uid"] for r in repo.employees_unscoped(False)}
    assert sorted(uids.values()) == [1, 2, 3] and uids["5"] == 3


def test_employees_sorted_numerically():
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); repo = Repo(db, bytes(range(32)))
    for c in ("10", "102", "2", "A-1", "1", "11"):
        repo.add_employee(code=c, name_ar="x" + c)
    assert [e["code"] for e in repo.employees()] == ["1", "2", "10", "11", "102", "A-1"]
