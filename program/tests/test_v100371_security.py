"""100.37.1 — مراجعة أمان: قفل الرمز الشخصي على معرّف الموظف، تنظيف عدّادات الاقتران والطلبات، خروج لوحة الجوال
وإلغاء جلساتها عند تغيير كلمة السر، ربط فتح مدير التراخيص بالجلسة، مقارنة الأسرار كبايتات، ومهلة طلب الربط."""
import json, os, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import mobile, schema
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); r.add_shift("ص")
    r.set_setting("mobile_enabled", "1"); r.set_setting("mgr_pair_account", "0"); r.set_setting("pair_vcode", "0")
    return r


def nocase(r):
    """يحاكي ترتيب SQL Server غير الحساس لحالة الأحرف على SQLite لاستعلام رقم الموظف."""
    orig = r.db.one

    def one(sql, params=()):
        if "FROM employees WHERE code=?" in sql:
            sql = sql.replace("WHERE code=?", "WHERE code=? COLLATE NOCASE")
        return orig(sql, params)
    r.db.one = one
    return r


def _emp(r, code="ab12", pin="4455"):
    eid = r.add_employee(code=code, name_ar="علي", hourly_rate=10, salary_type="hourly"); r.set_employee_pin(eid, pin)
    return eid


# ------------------------------------------------------------------ S1: قفل الرمز الشخصي على الموظف لا على النص
def test_pin_lock_keyed_on_employee_not_typed_case():
    r = nocase(mk()); eid = _emp(r)
    variants = ["ab12", "AB12", "Ab12", "aB12", " ab12 ", "AB12 ", "ab12", "Ab12", "AB12", "aB12"]
    assert r.check_employee_pin("AB12", "4455") == eid                     # المحاكاة تعمل: نفس الموظف بأي حالة أحرف
    for i, c in enumerate(variants[:mobile.PIN_MAX_FAILS]):
        assert mobile.check_pin_guarded(r, c, "%04d" % i)[0] is None
    assert mobile.check_pin_guarded(r, "ab12", "4455") == (None, True)     # الصحيح مقفل الآن بأي شكل كُتب
    assert mobile.check_pin_guarded(r, "AB12", "4455") == (None, True)
    assert mobile.pin_locked(r, "Ab12") > 0
    d = json.loads(r.setting("emp_pin_fails", "{}"))
    assert list(d) == ["e:%d" % eid]                                      # عدّاد واحد لهذا الموظف


def test_pin_unknown_or_fullwidth_code_creates_no_counter():
    r = nocase(mk()); _emp(r)
    for c in ("ａｂ１２", "zz99", "ab12\u200b"):
        assert mobile.check_pin_guarded(r, c, "0000") == (None, False)
    assert json.loads(r.setting("emp_pin_fails", "{}") or "{}") == {}


def test_pin_parallel_attempts_cannot_exceed_limit(monkeypatch):
    r = mk(); _emp(r, "77")
    calls = []

    def slow(code, pin):
        calls.append(pin); time.sleep(0.05); return None
    monkeypatch.setattr(r, "check_employee_pin", slow)
    out = []
    th = [threading.Thread(target=lambda i=i: out.append(mobile.check_pin_guarded(r, "77", "%04d" % i))) for i in range(40)]
    [t.start() for t in th]; [t.join() for t in th]
    assert len(calls) <= mobile.PIN_MAX_FAILS                            # كانت كل الأربعين تُفحص
    assert mobile.pin_locked(r, "77") > 0


def test_pin_mobile_pair_case_variants_hit_same_lock():
    r = nocase(mk()); _emp(r)
    st = mobile.State(r)
    for i in range(mobile.PIN_MAX_FAILS):
        with pytest.raises(mobile.ApiError):
            mobile.handle(st, "POST", "/api/v1/pair/emp", json.dumps({"code": "ab12" if i % 2 else "AB12", "pin": "%04d" % i}).encode(), {},
                          "10.2.%d.%d" % (i // 200, i % 200 + 1))
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "POST", "/api/v1/pair/emp", json.dumps({"code": "aB12", "pin": "4455"}).encode(), {}, "10.9.9.8")
    assert e.value.status == 429


def test_telegram_link_case_variants_share_lock_and_fails_reset():
    from zkdesk import tgreq
    r = nocase(mk()); _emp(r, "tx30", "9753")
    sent = []
    conf = {"token": "T", "chat": "1"}
    op = lambda q: (sent.append(json.loads(q.data.decode())), b'{"ok":true}')[1]
    for i in range(mobile.PIN_MAX_FAILS):                                  # كل محاولة بشكل مختلف ومن محادثة مختلفة
        tgreq.on_message(r, conf, {"chat": {"id": 2000 + i, "type": "private"}, "text": "/link %s %04d" % ("TX30" if i % 2 else "tx30", i)}, op)
    tgreq.on_message(r, conf, {"chat": {"id": 7777, "type": "private"}, "text": "/link Tx30 9753"}, op)
    assert "محاولات خاطئة كثيرة" in sent[-1]["text"] and "7777" not in r.setting("tg_links", "{}")


def test_telegram_link_fail_counter_resets_on_success_and_prunes():
    from zkdesk import tgreq
    r = mk(); _emp(r, "31", "1357")
    r.set_setting("tg_link_fails", json.dumps({"old": {"n": 2, "until": 0, "t": time.time() - 10 * tgreq.LOCK_SEC}}))
    conf = {"token": "T", "chat": "1"}; op = lambda q: b'{"ok":true}'
    tgreq.on_message(r, conf, {"chat": {"id": 42, "type": "private"}, "text": "/link 31 0000"}, op)
    d = json.loads(r.setting("tg_link_fails"))
    assert "old" not in d and d["42"]["n"] == 1
    tgreq.on_message(r, conf, {"chat": {"id": 42, "type": "private"}, "text": "/link 31 1357"}, op)
    assert "42" not in json.loads(r.setting("tg_link_fails")) and "42" in r.setting("tg_links")


# ------------------------------------------------------------------ S4: عدّاد الاقتران وقواميس العناوين
def test_pair_ip_counter_has_window_and_resets_on_success():
    r = mk(); clock = [1_000_000.0]
    st = mobile.State(r, now=lambda: clock[0]); ip = "192.168.5.5"
    st.new_code()
    for _ in range(4):
        with pytest.raises(mobile.ApiError):
            st.pair("00000000x", "n", "d", mobile.CERT_APP_SHA256, ip)
    assert st.pair_ip_bad[ip][0] == 4
    clock[0] += 16 * 60                                                   # بعد نافذة الـ15 دقيقة يبدأ من جديد
    st.new_code()
    with pytest.raises(mobile.ApiError) as e:
        st.pair("00000000x", "n", "d", mobile.CERT_APP_SHA256, ip)
    assert e.value.status == 403 and st.pair_ip_bad[ip][0] == 1           # كان 5 = قفل
    code = st.new_code()
    st.pair(code, "n", "d", mobile.CERT_APP_SHA256, ip)
    assert ip not in st.pair_ip_bad                                       # النجاح يصفّر عدّاد هذا العنوان


def test_pair_ip_counter_pruned_for_many_ips():
    r = mk(); clock = [2_000_000.0]
    st = mobile.State(r, now=lambda: clock[0]); st.new_code()
    for i in range(25):                                                   # (الكود نفسه يُلغى بعد 30 خطأ)
        with pytest.raises(mobile.ApiError):
            st.pair("x", "n", "d", mobile.CERT_APP_SHA256, "192.168.%d.%d" % (i // 200, i % 200 + 1))
    assert len(st.pair_ip_bad) == 25
    clock[0] += 901; st.new_code()
    with pytest.raises(mobile.ApiError):
        st.pair("x", "n", "d", mobile.CERT_APP_SHA256, "192.168.9.9")
    assert list(st.pair_ip_bad) == ["192.168.9.9"]


def test_firewall_hits_and_blocks_are_pruned():
    r = mk(); clock = [3_000_000.0]
    st = mobile.State(r, now=lambda: clock[0])
    for i in range(300):
        st.firewall("10.7.%d.%d" % (i // 200, i % 200 + 1))
    st.blocked["10.8.0.1"] = clock[0] + 5; st.fails["10.8.0.2"] = [clock[0]]
    assert len(st.hits) == 300
    clock[0] += 700
    st.firewall("10.7.9.9")
    assert list(st.hits) == ["10.7.9.9"] and st.blocked == {} and st.fails == {}


# ------------------------------------------------------------------ S5: لوحة الجوال — خروج وإلغاء الجلسة بتغيير كلمة السر
def _dash(r):
    from zkapp import security
    r.db.insert("users", {"username": "boss", "full_name": "م", "pass_hash": security.hash_pw("Str0ng!Pass"), "role": "admin", "perms": "*", "created": "x"})
    st = mobile.State(r); ip = "192.168.1.70"
    tok = json.loads(mobile.handle(st, "POST", "/dash/login", json.dumps({"u": "boss", "p": "Str0ng!Pass"}).encode(), {}, ip)[2])["token"]
    return st, ip, tok


def test_dash_session_dies_when_password_changes():
    from zkapp import security
    r = mk(); st, ip, tok = _dash(r)
    assert mobile.handle(st, "GET", "/dash/data", b"", {"X-Dash": tok}, ip)[0] == 200
    assert tok not in json.dumps(st.dash[tok])                            # لا يُخزَّن الرمز داخل الجلسة
    r.db.x("UPDATE users SET pass_hash=? WHERE username='boss'", (security.hash_pw("N3w!Passw0rd"),))
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "GET", "/dash/data", b"", {"X-Dash": tok}, ip)
    assert e.value.status == 401 and tok not in st.dash


def test_dash_logout_revokes_token_and_page_has_button():
    from zkdesk import dashdata
    r = mk(); st, ip, tok = _dash(r)
    out = mobile.handle(st, "POST", "/dash/logout", b"", {"X-Dash": tok}, ip)
    assert out[0] == 200 and json.loads(out[2]) == {"ok": True}
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "GET", "/dash/data", b"", {"X-Dash": tok}, ip)
    assert e.value.status == 401
    assert mobile.handle(st, "POST", "/dash/logout", b"", {}, ip)[0] == 200     # بلا رمز: لا خطأ
    assert "/dash/logout" in dashdata.DASH_HTML and "logout()" in dashdata.DASH_HTML


def test_dash_password_fingerprint_not_in_responses():
    r = mk(); st, ip, tok = _dash(r)
    login = mobile.handle(st, "POST", "/dash/login", json.dumps({"u": "boss", "p": "Str0ng!Pass"}).encode(), {}, ip)[2].decode()
    assert "pass_hash" not in login and st.dash[tok]["pw"] not in login


# ------------------------------------------------------------------ M1: مقارنة الأسرار بنص غير ASCII = رفض لا خطأ 500
def test_non_ascii_secrets_rejected_cleanly():
    r = mk(); st = mobile.State(r); ip = "192.168.3.3"
    st.new_code()
    with pytest.raises(mobile.ApiError) as e:
        st.pair("١٢٣٤٥٦٧٨", "n", "d", mobile.CERT_APP_SHA256, ip)
    assert e.value.status == 403
    with pytest.raises(mobile.ApiError) as e:
        st.poll("nope", "é")
    assert e.value.status == 404
    h = {"X-Device": "x", "X-Ts": str(int(time.time())), "X-Nonce": "n" * 10, "X-Sig": "é" * 64}
    with pytest.raises(mobile.ApiError) as e:
        st.verify("GET", "/api/v1/me", h, b"", ip)
    assert e.value.status == 401
    st.resets["d1"] = {"asked": 0, "code": "12345678", "exp": time.time() + 600, "bad": 0}
    with pytest.raises(mobile.ApiError) as e:
        st.reset_confirm("d1", "١٢٣٤٥٦٧٨")
    assert e.value.status == 403
    assert mobile.ceq("é", "é") and not mobile.ceq("é", "e") and not mobile.ceq(None, "x")


def test_non_ascii_vcode_rejected_cleanly():
    r = mk(); r.set_setting("pair_vcode", "1"); r.set_setting("pair_vcode_lan", "1")
    st = mobile.State(r); code = st.new_code()
    with pytest.raises(mobile.ApiError) as e:
        st.pair(code, "n", "d", mobile.CERT_APP_SHA256, "192.168.3.4", vcode="عربيABCD")
    assert e.value.status == 403


# ------------------------------------------------------------------ M2: الموافقة على طلب ربط بعد انتهاء مهلته
def test_decide_rejects_expired_pair_request():
    r = mk(); clock = [4_000_000.0]
    st = mobile.State(r, now=lambda: clock[0]); code = st.new_code()
    out = st.pair(code, "n", "d", mobile.CERT_APP_SHA256, "192.168.4.4")
    clock[0] += mobile.PAIR_TTL + 1
    assert st.decide(out["pair_id"], True) is False
    assert st.devices() == {}
    with pytest.raises(mobile.ApiError) as e:
        st.poll(out["pair_id"], out["poll"])
    assert e.value.status == 404


def test_decide_within_ttl_still_works_and_poll_expired_pending():
    r = mk(); clock = [5_000_000.0]
    st = mobile.State(r, now=lambda: clock[0]); code = st.new_code()
    out = st.pair(code, "n", "d", mobile.CERT_APP_SHA256, "192.168.4.5")
    clock[0] += mobile.PAIR_TTL - 5
    assert st.decide(out["pair_id"], True) is True
    assert st.poll(out["pair_id"], out["poll"])["status"] == "approved"
    code = st.new_code()
    out = st.pair(code, "n", "d", mobile.CERT_APP_SHA256, "192.168.4.5")
    assert st.poll(out["pair_id"], out["poll"])["status"] == "pending"
    clock[0] += mobile.PAIR_TTL + 1
    with pytest.raises(mobile.ApiError):
        st.poll(out["pair_id"], out["poll"])


# ------------------------------------------------------------------ S6 + M1: مدير التراخيص — الفتح مربوط بالجلسة
@pytest.fixture
def mgr(tmp_path, monkeypatch):
    pytest.importorskip("flask")
    from zkmanager import store, app as A
    for name, fn in (("META", "meta.json"), ("KEYFILE", "owner_key.enc"), ("REGFILE", "customers.enc"), ("PUBFILE", "public_key.txt")):
        monkeypatch.setattr(store, name, str(tmp_path / fn))
    A.lock_vault(); A.STATE.update(fails=0, block_until=0.0, last_act=time.time())
    A.app.config["TESTING"] = True
    yield A
    A.lock_vault()


def _csrf(c):
    with c.session_transaction() as s:
        s["_csrf"] = "tok-123"
    return "tok-123"


def test_manager_unlock_bound_to_session(mgr):
    A = mgr
    owner = A.app.test_client(); t = _csrf(owner)
    assert owner.post("/setup", data={"_csrf": t, "pw": "Owner-Pass-1", "pw2": "Owner-Pass-1"}).status_code == 302
    assert A.V.unlocked and owner.get("/").status_code == 200
    other = A.app.test_client()                                           # عملية أخرى على نفس الجهاز بلا جلسة المالك
    for p in ("/", "/customers", "/customers.csv", "/settings/backup", "/settings", "/revoked.json"):
        rv = other.get(p)
        assert rv.status_code == 302 and rv.headers["Location"].endswith("/unlock"), p
    assert other.get("/lock").status_code == 302 and A.V.unlocked        # ولا تستطيع قفل خزنة المالك
    assert owner.get("/customers").status_code == 200
    t2 = _csrf(other)
    assert other.post("/unlock", data={"_csrf": t2, "pw": "wrong-password"}).status_code == 200
    assert other.get("/").status_code == 302
    assert other.post("/unlock", data={"_csrf": t2, "pw": "Owner-Pass-1"}).status_code == 302
    assert other.get("/").status_code == 200 and owner.get("/").status_code == 200
    owner.get("/lock")
    assert not A.V.unlocked and other.get("/").status_code == 302


def test_manager_non_ascii_csrf_is_400_not_500(mgr):
    A = mgr
    c = A.app.test_client(); _csrf(c)
    assert c.post("/setup", data={"_csrf": "تزوير", "pw": "x", "pw2": "x"}).status_code == 400
    assert c.post("/api/bye?t=%C3%A9").status_code == 204
    assert A.ceq("é", "é") and not A.ceq("é", "")
