"""100.30.1: إصلاحات أمنية لخادم الجوال.
F16 جوال المدير الجديد يبدأ بصلاحيات الحساب المرتبط ونطاق أقسامه (لا الكل) — F17 «الآن» حسب الصلاحية بنفس شكل الرد —
F20 تعليم تعميم كمقروء فقط إن أُرسل للموظف — R7 أكواد الاسترجاع 8 أرقام (والقديمة 6 مقبولة حتى تنتهي) — F22 علامة الموقع الوهمي."""
import json
import secrets
import time
from datetime import date, datetime, timedelta

import pytest

from zkdesk import errands, mobile, phonebox, pwreset, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

ALL = [k for k, _ in mobile.MGR_PERMS]
PW = "S3cret!pass-9"


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); r.add_shift("ص")
    r.add_department("المبيعات"); r.add_department("المخازن")              # 1, 2
    for code, name, dept in (("1", "أحمد", 1), ("2", "سارة", 1), ("3", "منى", 2), ("4", "خالد", 2)):
        r.add_employee(code=code, name_ar=name, salary_type="monthly", base_salary=3000, hourly_rate=14, dept_id=dept)
    today = date.today().isoformat()
    r.add_punches(0, [("1", today + " 08:00:00", 0, 0), ("1", today + " 12:00:00", 0, 0), ("3", today + " 08:30:00", 0, 0)], "manual")   # أحمد انصرف، منى موجودة
    r.set_setting("mobile_enabled", "1"); r.set_setting("pair_vcode", "0")
    mobile._now_cache.clear(); mobile._live_cache.clear()
    return r


def _user(r, name, perms, depts=""):
    r.add_user(name, name.title(), PW, "custom" if perms != "*" else "admin", perms)
    if depts:
        uid = r.db.one("SELECT id FROM users WHERE username=?", (name,))["id"]
        r.set_user_extra(uid, {"dept_scope": depts})


def _pair(st, user="", pw="", decide_perms=None):
    code = st.new_code()
    body = {"code": code, "name": "جوال", "dev": "S24", "cert": mobile.CERT_APP_SHA256, "u": user, "p": pw}
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps(body).encode(), {}, "192.168.1.5")[2])
    assert st.decide(out["pair_id"], True, decide_perms)
    res = json.loads(mobile.handle(st, "POST", "/api/v1/pair/status", json.dumps(out).encode(), {}, "192.168.1.5")[2])
    return res, st.devices()[res["device_id"]]


def _call(st, dev, method, path, body=None):
    raw = json.dumps(body).encode() if body is not None else b""
    ts = str(int(time.time())); nonce = secrets.token_hex(8)
    h = {"X-Device": dev["device_id"], "X-Ts": ts, "X-Nonce": nonce, "X-Sig": mobile.sign(dev["secret"], method, path, int(ts), nonce, raw)}
    return json.loads(mobile.handle(st, method, path, raw, h, "192.168.1.5")[2])


def _err(fn, *a):
    with pytest.raises(mobile.ApiError) as ex:
        fn(*a)
    return ex.value


# ------------------------------------------------------------------ F16
def test_new_pairing_takes_account_perms_and_dept_scope():
    r = mk(); _user(r, "boss1", "employees,reports,leaves,leaves.approve", depts="1")
    st = mobile.State(r)
    dev, d = _pair(st, "boss1", PW)
    assert d["perms"] == ["live", "employees", "requests", "reports"] and d["depts"] == [1] and d["account"] == "boss1"
    me = _call(st, dev, "GET", "/api/v1/me")
    assert me["perms"] == d["perms"] and [x["id"] for x in me["depts"]] == [1]
    assert {e["name"] for e in _call(st, dev, "GET", "/api/v1/employees")} == {"أحمد", "سارة"}
    now = _call(st, dev, "GET", "/api/v1/now")
    names = {x["name"] for k in ("absent_list", "left_list", "late_list") for x in now[k]}
    assert "منى" not in names and "خالد" not in names and now["inside"] == 0 and [x["name"] for x in now["left_list"]] == ["أحمد"]
    assert {i["name"] for i in _call(st, dev, "GET", "/api/v1/live")["items"]} == {"أحمد", "سارة"}
    assert _err(_call, st, dev, "GET", "/api/v1/employees/3").status == 404                 # موظف قسم آخر
    for path in ("/api/v1/system", "/api/v1/backup"):                                     # ليست من صلاحيات الحساب
        assert _err(_call, st, dev, "GET" if path.endswith("system") else "POST", path).status == 403


def test_scoped_phone_requests_and_decisions_stay_in_its_departments():
    r = mk(); _user(r, "boss1", "employees,leaves.approve,automation", depts="1"); st = mobile.State(r)
    dev, _d = _pair(st, "boss1", PW)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    mine, other = r.add_leave(2, "annual", tomorrow, tomorrow, ""), r.add_leave(3, "annual", tomorrow, tomorrow, "")
    phonebox.add_fix(r, r.employee(4), date.today().isoformat(), "08:00", "in", "نسيت")
    er_other = errands.request(r, 3, "work", "البنك", "14:30")
    assert [x["id"] for x in _call(st, dev, "GET", "/api/v1/requests")] == [mine]
    box = _call(st, dev, "GET", "/api/v1/inbox")
    assert [x["id"] for x in box["leaves"]] == [mine] and box["fixes"] == [] and all(x["emp"] != "منى" for x in box["errands"] + box["out"])
    assert _err(_call, st, dev, "POST", "/api/v1/inbox/leaves/%d" % other, {"action": "approve"}).status == 403
    assert _err(_call, st, dev, "POST", "/api/v1/requests/%d" % other, {"action": "approve"}).status == 403
    assert next(l for l in r.leaves() if l["id"] == other)["status"] == "pending"
    assert _call(st, dev, "POST", "/api/v1/inbox/leaves/%d" % mine, {"action": "approve"}) == {"ok": True}
    rid = er_other if isinstance(er_other, int) else r.db.one("SELECT MAX(id) AS m FROM errands")["m"]
    assert _err(_call, st, dev, "POST", "/api/v1/errands/%d" % rid, {"action": "approve"}).status == 403
    assert _err(_call, st, dev, "POST", "/api/v1/inbox/errands/%d" % rid, {"action": "approve"}).status == 403
    assert r.db.one("SELECT status FROM errands WHERE id=?", (rid,))["status"] == "pending"
    fid = phonebox.fixes(r, "pending")[0]["id"]
    assert _err(mobile.inbox_decide, mobile.unscoped(r, {1}), "fixes", fid, True, "x").status == 403
    # التعميم: لأقسامه فقط
    assert _err(_call, st, dev, "POST", "/api/v1/announce", {"text": "للكل"}).status == 403
    assert _err(_call, st, dev, "POST", "/api/v1/announce", {"text": "للمخازن", "scope": "dept", "target": "2"}).status == 403
    assert _call(st, dev, "POST", "/api/v1/announce", {"text": "للمبيعات", "scope": "dept", "target": "1"})["ok"]


def test_owner_ticks_are_capped_by_account_and_admin_gets_all():
    r = mk(); _user(r, "clerk", "employees"); _user(r, "boss", "*"); st = mobile.State(r)
    _dev, d = _pair(st, "clerk", PW, decide_perms=ALL)                     # المالك ترك كل المربعات معلّمة
    assert d["perms"] == ["employees"] and "depts" not in d
    _dev, d = _pair(st, "boss", PW)
    assert d["perms"] == ALL and "depts" not in d
    # التوسيع الصريح لاحقاً من زر «الصلاحيات» ما زال ممكناً
    did = next(k for k, v in st.devices().items() if v.get("user") == "clerk")
    st.set_perms(did, ["employees", "live"]); assert mobile.dev_perms(st.devices()[did]) == ["live", "employees"]


def test_no_account_defaults_to_safe_set_and_code_user_is_used():
    r = mk(); r.set_setting("mgr_pair_account", "0"); st = mobile.State(r)
    _dev, d = _pair(st)
    assert d["perms"] == list(mobile.SAFE_MGR_PERMS) == ["live", "requests"] and "depts" not in d
    _dev, d = _pair(st, decide_perms=["live", "employees", "payroll"])      # المالك اختار صراحةً (لا حساب ليُقصّ عليه)
    assert d["perms"] == ["live", "employees", "payroll"]
    _user(r, "sup", "employees,reports", depts="2")                       # كود مخصص لحساب، وطبقة كلمة السر مطفأة
    code = st.new_code(user="sup")
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps({"code": code, "name": "ج", "cert": mobile.CERT_APP_SHA256}).encode(), {}, "192.168.1.5")[2])
    assert st.pair_defaults(out["pair_id"]) == {"perms": ["live", "employees", "reports"], "depts": [2], "account": "sup", "cap": True}


def test_account_disabled_before_approval_gets_nothing():
    r = mk(); _user(r, "gone", "*"); st = mobile.State(r)
    code = st.new_code()
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps({"code": code, "name": "ج", "cert": mobile.CERT_APP_SHA256, "u": "gone", "p": PW}).encode(), {}, "192.168.1.5")[2])
    r.db.x("UPDATE users SET active=0 WHERE username='gone'")
    st.decide(out["pair_id"], True, ALL)
    assert next(iter(st.devices().values()))["perms"] == []


def test_existing_devices_keep_their_permissions_and_see_everyone():
    r = mk(); st = mobile.State(r); did, secret = "olddev000001", "s" * 40
    r.set_setting("mobile_devices", json.dumps({did: {"name": "قديم", "active": True, "user": "", "how": "QR + كود"}}))   # ربط قبل 100.30.1
    r.set_secret("mdev_" + did, secret)
    dev = {"device_id": did, "secret": secret}
    assert _call(st, dev, "GET", "/api/v1/me")["perms"] == ALL and mobile.dev_scope(st.devices()[did]) is None
    assert len(_call(st, dev, "GET", "/api/v1/employees")) == 4
    st.set_perms(did, ["employees"]); d = st.devices()[did]
    assert mobile.dev_perms(d) == ["employees"] and mobile.dev_scope(d) is None


def test_now_and_live_caches_do_not_leak_between_scopes():
    r = mk(); full = mobile.now_data(r)
    assert full["inside"] == 1 and [x["name"] for x in full["left_list"]] == ["أحمد"]
    part = mobile.now_data(mobile.unscoped(r, {2}))
    assert part["inside"] == 1 and part["left_list"] == []
    assert mobile.now_data(r) == {**full, "time": mobile.now_data(r)["time"]}                # الذاكرة للكل لم تُستبدل بنسخة القسم
    assert len(mobile.live_data(mobile.unscoped(r, {2}))["items"]) == 2 and len(mobile.live_data(r)["items"]) == 4


# ------------------------------------------------------------------ F17
def test_now_needs_live_or_employees_and_keeps_shape():
    r = mk(); r.set_setting("mgr_pair_account", "0"); st = mobile.State(r)
    dev, _d = _pair(st, decide_perms=["requests"])
    full = mobile.now_data(r)
    lim = _call(st, dev, "GET", "/api/v1/now")
    assert set(full) <= set(lim) and lim["restricted"] is True and lim["date"] == date.today().isoformat() and lim["time"]
    assert lim["absent_list"] == lim["late_list"] == lim["left_list"] == [] and lim["inside"] == lim["absent"] == lim["late"] == lim["left"] == 0
    for perm in ("live", "employees"):
        st.set_perms(dev["device_id"], [perm])
        got = _call(st, dev, "GET", "/api/v1/now")
        assert "restricted" not in got and got["inside"] == full["inside"] == 1 and got["left_list"] == full["left_list"] != []


# ------------------------------------------------------------------ F20
def test_ack_only_broadcasts_sent_to_that_employee():
    r = mk(); e1 = r.employee(1)                                                         # قسم 1
    b_all = phonebox.send_broadcast(r, "للكل")
    b_mine = phonebox.send_broadcast(r, "للمبيعات", scope="dept", target="1")
    b_other = phonebox.send_broadcast(r, "للمخازن", scope="dept", target="2")
    b_emp = phonebox.send_broadcast(r, "لمنى", scope="emp", target="3")
    b_me = phonebox.send_broadcast(r, "لأحمد", scope="emp", target="1")
    for b in (b_all, b_mine, b_me):
        phonebox.ack(r, 1, b["id"], e1)
    for b in (b_other, b_emp):
        with pytest.raises(ValueError):
            phonebox.ack(r, 1, b["id"], e1)
        with pytest.raises(mobile.ApiError) as ex:
            mobile.do_phone_request(r, 1, "ack", {"id": b["id"]})
        assert ex.value.status == 400
    reads = phonebox._reads(r)
    assert all(1 in reads[str(b["id"])] for b in (b_all, b_mine, b_me)) and not any(str(b["id"]) in reads for b in (b_other, b_emp))
    phonebox.ack(r, 3, b_emp["id"])                                                       # بلا تمرير الموظف: يُقرأ من القاعدة
    assert 3 in phonebox._reads(r)[str(b_emp["id"])]
    with pytest.raises(ValueError):
        phonebox.ack(r, 999, b_mine["id"])                                                # موظف غير موجود: التعاميم العامة فقط


# ------------------------------------------------------------------ R7
NOW = datetime(2026, 12, 13, 10, 0, 0)


def test_pwreset_new_codes_are_8_digits_and_hashed_slowly():
    r = mk(); _user(r, "clerk", "employees"); db = r.db
    code = pwreset.issue(db, "clerk", "admin", NOW)
    raw = pwreset._load(db)["clerk"]
    assert len(code) == 8 and code.isdigit() and raw["kdf"] == "pbkdf2" and code not in json.dumps(raw)
    with pytest.raises(ValueError):
        pwreset.redeem(db, "clerk", code[:6], "Brand-New-Pass9", NOW)                      # أول 6 أرقام لا تكفي
    assert pwreset.redeem(db, "clerk", code[:4] + " " + code[4:], "Brand-New-Pass9", NOW)   # كما يُقرأ «1234 5678»


def test_pwreset_pending_6_digit_code_still_works_until_expiry():
    r = mk(); _user(r, "clerk", "employees"); db = r.db
    salt = "ab12cd34ef56ab78"; old = "482913"
    legacy = {"asked": "", "hash": pwreset._hash("clerk", old, salt), "salt": salt, "exp": (NOW + timedelta(minutes=10)).strftime(pwreset.FMT), "bad": 0, "by": "admin"}
    pwreset._save(db, {"clerk": dict(legacy)})
    assert pwreset.redeem(db, "clerk", old, "Brand-New-Pass9", NOW)
    pwreset._save(db, {"clerk": dict(legacy)})                                            # منتهٍ: مرفوض
    with pytest.raises(ValueError):
        pwreset.redeem(db, "clerk", old, "Brand-New-Pass9", NOW + timedelta(minutes=11))


def test_pwreset_attempt_limit_kept():
    r = mk(); _user(r, "clerk", "employees"); db = r.db
    code = pwreset.issue(db, "clerk", "admin", NOW)
    wrong = "%08d" % ((int(code) + 1) % 10 ** 8)
    for i in range(pwreset.MAX_BAD):
        with pytest.raises(ValueError):
            pwreset.redeem(db, "clerk", wrong, "Brand-New-Pass9", NOW)
    with pytest.raises(ValueError):                                                       # أُلغي الكود بعد 5 أخطاء
        pwreset.redeem(db, "clerk", code, "Brand-New-Pass9", NOW)


def test_mobile_pin_reset_code_is_8_digits_with_limits():
    r = mk(); r.set_setting("mgr_pair_account", "0"); st = mobile.State(r)
    dev, _d = _pair(st, decide_perms=ALL); did = dev["device_id"]
    code = st.reset_code(did)
    assert len(code) == 8 and code.isdigit()
    assert _err(_call, st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": code[:6]}).status == 403
    assert _call(st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": code[:4] + " " + code[4:]}) == {"ok": True}
    code = st.reset_code(did)
    for _ in range(5):
        _err(_call, st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": "00000000" if code != "00000000" else "11111111"})
    assert "اطلب كوداً جديداً" in _err(_call, st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": code}).msg
    with st.lock:                                                                         # كود 6 أرقام صدر قبل التحديث
        st.resets[did] = {"asked": 0, "code": "123456", "exp": st.now() + 600, "bad": 0}
    assert _call(st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": "123456"}) == {"ok": True}


# ------------------------------------------------------------------ F22
def test_fake_gps_flag_refused_on_break_by_setting():
    r = mk(); eid = 1
    r.set_setting("geo_mode", "block"); r.set_setting("geo_lat", "31.504120"); r.set_setting("geo_lon", "34.466580"); r.set_setting("geo_radius", 150)
    ex = _err(mobile.do_break, r, eid, "start", {"g": [31.50415, 34.46660], "mk": 1})
    assert ex.status == 403 and "وهمي" in ex.msg
    r.set_setting("geo_nofake", "0")
    try:
        mobile.do_break(r, eid, "start", {"g": [31.50415, 34.46660], "mk": 1})
    except mobile.ApiError as e:
        assert "وهمي" not in e.msg
    r.set_setting("geo_nofake", "1"); r.set_setting("geo_mode", "off")                   # الموقع معطّل: لا فحص (كما في البصمة)
    try:
        mobile.do_break(r, eid, "end", {"mk": 1})
    except mobile.ApiError as e:
        assert "وهمي" not in e.msg


def test_link_page_ticks_follow_account_and_decide_saves_them(monkeypatch):
    """صفحة «ربط جوال المدير»: اختيار الطلب يعلّم صلاحيات حسابه فقط، والموافقة تحفظ ما عُلّم مع الربط نفسه."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QCheckBox
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import shield_pages
    r = mk(); _user(r, "clerk", "employees,reports"); st = mobile.State(r)
    code = st.new_code()
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps({"code": code, "name": "ج", "cert": mobile.CERT_APP_SHA256, "u": "clerk", "p": PW}).encode(), {}, "192.168.1.5")[2])
    page = type("P", (), {})()
    page.perm = {k: QCheckBox(k) for k in ALL}
    for c in page.perm.values():
        c.setChecked(True)
    shield_pages.MgrLinkPage._pair_defaults(page, st, out["pair_id"])
    assert {k for k, c in page.perm.items() if c.isChecked()} == {"live", "employees", "reports"} and not page.perm["payroll"].isEnabled()
    page.perm["reports"].setChecked(False)                                                # المالك ألغى واحدة
    srv = type("S", (), {"state": st})()
    page.srv = lambda: srv; page.win = None; page.tick = lambda: None; page.pend = None
    page.steps = type("X", (), {"set": lambda self, n: None})(); page.layer = [None] * 4
    page.code = type("X", (), {"set": lambda self, v: None})(); page.qr = type("X", (), {"clear": lambda self: None})()
    page._pair_defaults = lambda s, pid: shield_pages.MgrLinkPage._pair_defaults(page, s, pid)
    monkeypatch.setattr(shield_pages, "sel_data", lambda t: out["pair_id"])
    monkeypatch.setattr(shield_pages, "set_chip", lambda *a, **k: None)
    shield_pages.MgrLinkPage.decide(page, True)
    d = next(iter(st.devices().values()))
    assert d["perms"] == ["live", "employees"] and d["account"] == "clerk" and app
