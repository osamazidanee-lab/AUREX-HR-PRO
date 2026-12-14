"""ربط الجوال: اقتران، توقيع الطلبات، جدار الحماية، البيانات، وخادم TLS حقيقي."""
import os, sys, json, ssl, hashlib, time, urllib.request, urllib.error
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import mobile, schema
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); r.add_shift("ص"); r.set_setting("mobile_enabled", "1"); r.set_setting("mgr_pair_account", "0"); r.set_setting("pair_vcode", "0"); return r


def pair(st, ip="192.168.1.5"):
    code = st.new_code()
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps({"code": code, "vcode": st.vcode, "name": "جوالي", "dev": "abc", "cert": mobile.CERT_APP_SHA256}).encode(), {}, ip)[2])
    assert st.pending_list() and st.decide(out["pair_id"], True, [k for k, _ in mobile.MGR_PERMS])
    r = json.loads(mobile.handle(st, "POST", "/api/v1/pair/status", json.dumps(out).encode(), {}, ip)[2])
    assert r["status"] == "approved"
    return r["device_id"], r["secret"]


def call(st, did, secret, method, path, body=b"", ip="192.168.1.5", ts=None, nonce=None):
    ts = int(ts or time.time()); nonce = nonce or os.urandom(8).hex()
    h = {"X-Device": did, "X-Ts": str(ts), "X-Nonce": nonce, "X-Sig": mobile.sign(secret, method, path, ts, nonce, body)}
    return mobile.handle(st, method, path, body, h, ip)


def emp_pair_call(st, code, pin, dev="هاتفي", ip="192.168.1.9"):
    body = json.dumps({"code": code, "pin": pin, "dev": dev}).encode()
    status, _, raw = mobile.handle(st, "POST", "/api/v1/pair/emp", body, {}, ip)
    return status, json.loads(raw)


def emp_call(st, did, secret, method, path, body=b"", ip="192.168.1.9", ts=None, nonce=None):
    ts = int(ts or time.time()); nonce = nonce or os.urandom(8).hex()
    h = {"X-EmpDevice": did, "X-Ts": str(ts), "X-Nonce": nonce, "X-Sig": mobile.sign(secret, method, path, ts, nonce, body)}
    return mobile.handle(st, method, path, body, h, ip)


def test_emp_pair_rejects_wrong_pin():
    repo = mk(); eid = repo.add_employee(code="7", name_ar="سارة", hourly_rate=10, salary_type="hourly")
    repo.set_employee_pin(eid, "4321")
    st = mobile.State(repo)
    before = len(st.shield.fails.get("192.168.1.9", []))
    with pytest.raises(mobile.ApiError) as e:
        emp_pair_call(st, "7", "0000")
    assert e.value.status == 403 and "غير صحيح" in e.value.msg
    assert len(st.shield.fails.get("192.168.1.9", [])) > before


def test_emp_pair_checkin_and_status():
    repo = mk(); eid = repo.add_employee(code="7", name_ar="سارة", hourly_rate=10, salary_type="hourly")
    repo.set_employee_pin(eid, "4321")
    st = mobile.State(repo)
    status, out = emp_pair_call(st, "7", "4321")
    assert status == 200
    did, secret = out["emp_device_id"], out["secret"]
    assert out["name"] == "سارة"
    today = date.today().isoformat()
    before = [p for p in repo.punches(today + " 00:00:00", today + " 23:59:59") if p["code"] == "7"]
    st2, _, b2 = emp_call(st, did, secret, "POST", "/api/v1/checkin")
    assert st2 == 200
    assert json.loads(b2)["ok"] is True
    rows = repo.db.q("SELECT code,ts,source FROM punches WHERE code=? ORDER BY ts DESC", ("7",))
    assert rows and rows[0]["source"] == "mobile"
    after = [p for p in repo.punches(today + " 00:00:00", today + " 23:59:59") if p["code"] == "7"]
    assert len(after) == len(before) + 1
    st3, _, b3 = emp_call(st, did, secret, "POST", "/api/v1/checkin_status")
    assert st3 == 200
    stat = json.loads(b3)
    assert stat["count"] >= 1 and stat["last"]


def test_emp_device_revoked_cannot_checkin():
    repo = mk(); eid = repo.add_employee(code="9", name_ar="علي", hourly_rate=10, salary_type="hourly")
    repo.set_employee_pin(eid, "1234")
    st = mobile.State(repo)
    _, out = emp_pair_call(st, "9", "1234")
    did, secret = out["emp_device_id"], out["secret"]
    st.revoke_emp(did)
    with pytest.raises(mobile.ApiError) as e:
        st.verify_emp("POST", "/api/v1/checkin", {"X-EmpDevice": did, "X-Ts": str(int(time.time())), "X-Nonce": os.urandom(8).hex(), "X-Sig": "x"}, b"", "192.168.1.9")
    assert e.value.status == 410                       # 100.17.1: «أُلغي ربط هذا الجوال» بوضوح بدل 401 العامة


def emp_qr_pair_call(st, token, dev="هاتفي", cert=None, ip="192.168.1.9"):
    body = json.dumps({"token": token, "dev": dev, "cert": cert if cert is not None else mobile.CERT_APP_SHA256}).encode()
    status, _, raw = mobile.handle(st, "POST", "/api/v1/pair/emp/qr", body, {}, ip)
    return status, json.loads(raw)


def test_emp_qr_pair_and_checkin():
    repo = mk(); eid = repo.add_employee(code="4", name_ar="مريم", hourly_rate=10, salary_type="hourly")
    st = mobile.State(repo)
    srv = mobile.Server(repo, 8787); srv.fingerprint = "f" * 64
    payload = json.loads(srv.qr_payload_emp(st.emp_qr_token(eid)))
    assert payload["ec"] and payload["f"] == "f" * 64 and payload["p"] == 8787
    status, out = emp_qr_pair_call(st, payload["ec"])
    assert status == 200 and out["name"] == "مريم"
    did, secret = out["emp_device_id"], out["secret"]
    st2, _, b2 = emp_call(st, did, secret, "POST", "/api/v1/checkin")
    assert st2 == 200 and json.loads(b2)["ok"] is True


def test_emp_qr_token_is_one_time_and_expires():
    repo = mk(); eid = repo.add_employee(code="5", name_ar="خالد", hourly_rate=10, salary_type="hourly")
    st = mobile.State(repo)
    token = st.emp_qr_token(eid)
    status, _ = emp_qr_pair_call(st, token)
    assert status == 200
    with pytest.raises(mobile.ApiError) as e:
        emp_qr_pair_call(st, token)                      # إعادة استعمال نفس الرمز مرفوضة
    assert e.value.status == 403
    clock = [1000.0]
    st2 = mobile.State(repo, now=lambda: clock[0])
    token2 = st2.emp_qr_token(eid)
    clock[0] += 700                                       # بعد أكثر من 10 دقائق (600 ثانية) من التوليد
    with pytest.raises(mobile.ApiError) as e:
        st2.emp_pair_qr(token2, "هاتفي", mobile.CERT_APP_SHA256, "192.168.1.9")
    assert e.value.status == 403


def test_emp_qr_pair_rejects_bad_cert():
    repo = mk(); eid = repo.add_employee(code="6", name_ar="نور", hourly_rate=10, salary_type="hourly")
    st = mobile.State(repo)
    token = st.emp_qr_token(eid)
    with pytest.raises(mobile.ApiError) as e:
        emp_qr_pair_call(st, token, cert="deadbeef")
    assert e.value.status == 403


def test_pair_and_signed_requests():
    repo = mk(); e = repo.add_employee(code="1", name_ar="أحمد", hourly_rate=10, salary_type="hourly")
    st = mobile.State(repo); did, sec = pair(st)
    now = json.loads(call(st, did, sec, "GET", "/api/v1/now")[2])
    assert now["absent"] >= 0 and "date" in now
    emps = json.loads(call(st, did, sec, "GET", "/api/v1/employees")[2]); assert emps[0]["name"] == "أحمد"
    card = json.loads(call(st, did, sec, "GET", "/api/v1/employees/%d" % e)[2]); assert card["name"] == "أحمد"
    rep = json.loads(call(st, did, sec, "GET", "/api/v1/reports/monthly?month=2026-11")[2]); assert rep["month"] == "2026-11"
    assert st.devices()[did]["active"] and st.devices()[did]["last_seen"]
    # السر يُسلَّم مرة واحدة فقط
    with pytest.raises(mobile.ApiError):
        mobile.handle(st, "POST", "/api/v1/pair/status", json.dumps({"pair_id": "x", "poll": "y"}).encode(), {}, "192.168.1.5")


def test_rejects_bad_signature_replay_and_old_timestamp():
    repo = mk(); st = mobile.State(repo); did, sec = pair(st)
    with pytest.raises(mobile.ApiError) as e:
        call(st, did, "غلط", "GET", "/api/v1/now"); assert e.value.status == 401
    n = "n" * 16; call(st, did, sec, "GET", "/api/v1/now", nonce=n)
    with pytest.raises(mobile.ApiError):
        call(st, did, sec, "GET", "/api/v1/now", nonce=n)                      # إعادة إرسال
    with pytest.raises(mobile.ApiError):
        call(st, did, sec, "GET", "/api/v1/now", ts=time.time() - 1000)        # وقت قديم
    with pytest.raises(mobile.ApiError):
        mobile.handle(st, "GET", "/api/v1/now", b"", {}, "192.168.1.5")        # بلا توقيع
    # تعديل المسار بعد التوقيع يُرفض
    ts, nonce = int(time.time()), "m" * 16
    h = {"X-Device": did, "X-Ts": str(ts), "X-Nonce": nonce, "X-Sig": mobile.sign(sec, "GET", "/api/v1/now", ts, nonce)}
    with pytest.raises(mobile.ApiError):
        mobile.handle(st, "GET", "/api/v1/employees", b"", h, "192.168.1.5")


def test_pair_code_lock_expiry_and_single_use():
    repo = mk(); now = [1000.0]; st = mobile.State(repo, now=lambda: now[0])
    code = st.new_code()
    for _ in range(5):
        with pytest.raises(mobile.ApiError):
            st.pair("00000000" if code != "00000000" else "11111111", "x", "d", mobile.CERT_APP_SHA256, "192.168.1.5")
    with pytest.raises(mobile.ApiError) as e:
        st.pair(code, "x", "d", mobile.CERT_APP_SHA256, "192.168.1.5"); assert e.value.status == 429          # قُفل حتى الكود الصحيح
    now[0] += 901; code = st.new_code(); st.pair(code, "x", "d", mobile.CERT_APP_SHA256, "192.168.1.5")
    with pytest.raises(mobile.ApiError):
        st.pair(code, "y", "d", mobile.CERT_APP_SHA256, "192.168.1.5")                                         # لمرة واحدة
    code = st.new_code(); now[0] += 301
    with pytest.raises(mobile.ApiError):
        st.pair(code, "z", "d", mobile.CERT_APP_SHA256, "192.168.1.5")                                         # انتهت صلاحيته


def test_firewall_public_ip_and_ratelimit_and_disabled():
    repo = mk(); st = mobile.State(repo)
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "GET", "/api/v1/ping", b"", {}, "8.8.8.8"); assert e.value.status == 403
    assert mobile.handle(st, "GET", "/api/v1/ping", b"", {}, "100.100.1.1")[0] == 200       # Tailscale
    for _ in range(8):
        with pytest.raises(mobile.ApiError):
            mobile.handle(st, "GET", "/api/v1/now", b"", {"X-Device": "q", "X-Ts": "1", "X-Nonce": "12345678", "X-Sig": "z"}, "10.0.0.9")
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "GET", "/api/v1/ping", b"", {}, "10.0.0.9"); assert e.value.status == 429   # حظر العنوان
    repo.set_setting("mobile_enabled", "0")
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "GET", "/api/v1/ping", b"", {}, "192.168.1.7"); assert e.value.status == 503


def test_revoke_and_leave_approval_idempotent():
    repo = mk(); e = repo.add_employee(code="1", name_ar="أحمد", hourly_rate=10, salary_type="hourly")
    lid = repo.add_leave(e, "annual", "2026-12-08", "2026-12-10")
    st = mobile.State(repo); did, sec = pair(st)
    assert json.loads(call(st, did, sec, "GET", "/api/v1/requests")[2])[0]["emp"] == "أحمد"
    b = json.dumps({"action": "approve"}).encode()
    call(st, did, sec, "POST", "/api/v1/requests/%d" % lid, b); assert repo.leaves()[0]["status"] == "approved"
    assert json.loads(call(st, did, sec, "POST", "/api/v1/requests/%d" % lid, b)[2]).get("already")
    st.revoke(did)
    with pytest.raises(mobile.ApiError):
        call(st, did, sec, "GET", "/api/v1/now")


def test_real_tls_server_with_pinned_fingerprint(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    repo = mk(); srv = mobile.Server(repo, 0)
    import socket
    s = socket.socket(); s.bind(("127.0.0.1", 0)); srv.port = s.getsockname()[1]; s.close()
    srv.start()
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
        r = urllib.request.urlopen("https://127.0.0.1:%d/api/v1/ping" % srv.port, context=ctx, timeout=5)
        assert json.loads(r.read())["app"] == "OZ_HR"
        der = ssl.get_server_certificate(("127.0.0.1", srv.port)); der = ssl.PEM_cert_to_DER_cert(der)
        assert hashlib.sha256(der).hexdigest() == srv.fingerprint                           # بصمة QR = بصمة الخادم
        # بروتوكول قديم مرفوض
        c2 = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); c2.check_hostname = False; c2.verify_mode = ssl.CERT_NONE; c2.maximum_version = ssl.TLSVersion.TLSv1_1
        with pytest.raises(Exception):
            urllib.request.urlopen("https://127.0.0.1:%d/api/v1/ping" % srv.port, context=c2, timeout=5)
    finally:
        srv.stop()


def test_activation_files_untouched():
    """وحدة الربط لا تستورد ولا تلمس التفعيل/الترخيص."""
    src = open(mobile.__file__, encoding="utf-8").read().lower()
    for w in ("licens", "license_pub", "consumed", "zklic"):
        assert w not in src.replace("لا علاقة لهذه الوحدة بالتفعيل/الترخيص", "")


def test_rejects_unofficial_app_signature():
    repo = mk(); st = mobile.State(repo); code = st.new_code()
    for bad in ("", "deadbeef"):
        with pytest.raises(mobile.ApiError) as e:
            st.pair(code, "x", "d", bad, "192.168.1.5"); assert e.value.status == 403


def test_external_address_and_payload():
    assert mobile.public_ip(lambda u: b"203.0.113.7\n") == "203.0.113.7"
    with pytest.raises(ValueError):
        mobile.public_ip(lambda u: b"<html>no</html>")
    assert mobile.clean_host(" Office.Example.com ") == "office.example.com" and mobile.clean_host("203.0.113.7") == "203.0.113.7" and mobile.clean_host("") == ""
    for bad in ("http://x.com", "a b", "x.com/path", "-bad.com", "nodots"):
        with pytest.raises(ValueError):
            mobile.clean_host(bad)
    repo = mk(); srv = mobile.Server(repo, 8787); srv.fingerprint = "f" * 64
    assert "x" not in json.loads(srv.qr_payload("12345678"))
    repo.set_setting("mobile_external", "203.0.113.7")
    d = json.loads(srv.qr_payload("12345678")); assert d["x"] == "203.0.113.7" and d["c"] == "12345678" and d["p"] == 8787


def test_only_known_app_signing_keys_are_accepted():
    assert mobile.app_cert_ok(mobile.CERT_APP_SHA256)
    assert not mobile.app_cert_ok("ab" * 32)
    assert not mobile.app_cert_ok("")


def test_qr_lan_and_external_modes_are_separate():
    repo = mk(); srv = mobile.Server(repo, 8787); srv.fingerprint = "f" * 64
    with pytest.raises(ValueError):
        srv.qr_payload("12345678", "ext")                      # لا عنوان خارجي بعد
    lan = json.loads(srv.qr_payload("12345678", "lan")); assert lan["h"] == mobile.lan_ip() and "x" not in lan
    repo.set_setting("mobile_external", "203.0.113.7")
    ext = json.loads(srv.qr_payload("12345678", "ext")); assert ext["h"] == "203.0.113.7" and "x" not in ext and ext["c"] == "12345678"
    lan = json.loads(srv.qr_payload("12345678", "lan")); assert lan["h"] == mobile.lan_ip() and "x" not in lan
    e = json.loads(srv.qr_payload_emp("tok", "ext")); assert e["h"] == mobile.lan_ip() and "x" not in e      # 100.25.0: الموظف داخل الشركة فقط
    repo.set_setting("emp_net", "all")
    e = json.loads(srv.qr_payload_emp("tok", "ext")); assert e["h"] == "203.0.113.7" and e["ec"] == "tok" and "x" not in e
    both = json.loads(srv.qr_payload("12345678")); assert both["h"] == mobile.lan_ip() and both["x"] == "203.0.113.7"
