"""100.29.2 — مراجعة أمان (ب): خادم الجوال، تيليجرام، الشبكة وتوزيع التحديث على الفروع.
كل اختبار هنا يثبت ثغرة كانت موجودة ثم أُغلقت (انظر SECURITY_B_REPORT.md)."""
import json, os, socket, ssl, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import mobile, schema, netsys, netdisc, portmon, extaccess
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); r.add_shift("ص")
    r.set_setting("mobile_enabled", "1"); r.set_setting("mgr_pair_account", "0"); r.set_setting("pair_vcode", "0")
    return r


def _pair_mgr(st, ip="192.168.1.5"):
    code = st.new_code()
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps({"code": code, "name": "x", "dev": "d", "cert": mobile.CERT_APP_SHA256}).encode(), {}, ip)[2])
    st.decide(out["pair_id"], True, [k for k, _ in mobile.MGR_PERMS])
    r = json.loads(mobile.handle(st, "POST", "/api/v1/pair/status", json.dumps(out).encode(), {}, ip)[2])
    return r["device_id"], r["secret"]


def _call(st, did, secret, method, path, body=b"", ip="192.168.1.5"):
    ts = int(time.time()); nonce = os.urandom(8).hex()
    h = {"X-Device": did, "X-Ts": str(ts), "X-Nonce": nonce, "X-Sig": mobile.sign(secret, method, path, ts, nonce, body)}
    return mobile.handle(st, method, path, body, h, ip)


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def _ping(port, timeout=4):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    return json.loads(urllib.request.urlopen("https://127.0.0.1:%d/api/v1/ping" % port, context=ctx, timeout=timeout).read())


# ------------------------------------------------------------------ 1) خادم الجوال: DoS قبل الدخول
def test_idle_tcp_connection_does_not_freeze_mobile_server(tmp_path, monkeypatch):
    """كانت مصافحة TLS داخل accept() بخيط الاستماع الوحيد: اتصال TCP صامت واحد يوقف الخادم لكل الجوالات."""
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    srv = mobile.Server(mk(), 0); srv.port = _free_port(); srv.start()
    try:
        assert _ping(srv.port)["app"] == "OZ_HR"
        idle = [socket.create_connection(("127.0.0.1", srv.port)) for _ in range(3)]
        time.sleep(0.3)
        t = time.time(); assert _ping(srv.port, timeout=3)["ok"] is True and time.time() - t < 2.5
        for s in idle:
            s.close()
    finally:
        srv.stop()


def _raw(port, req, wait=3):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    c = ctx.wrap_socket(socket.create_connection(("127.0.0.1", port)))
    c.settimeout(wait); c.sendall(req)
    try:
        return c.recv(4096)
    finally:
        c.close()


def test_negative_or_bad_content_length_rejected(tmp_path, monkeypatch):
    """Content-Length: -1 كان يتجاوز حد الحجم (64 ك.ب) ويقرأ بلا حد حتى انقطاع الاتصال."""
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    srv = mobile.Server(mk(), 0); srv.port = _free_port(); srv.start()
    try:
        for cl in (b"-1", b"abc", b"+5"):
            out = _raw(srv.port, b"POST /api/v1/pair HTTP/1.1\r\nHost: x\r\nContent-Length: " + cl + b"\r\n\r\n" + b"A" * 70000)
            assert out.startswith(b"HTTP/1.1 400"), (cl, out[:40])
        out = _raw(srv.port, b"POST /api/v1/pair HTTP/1.1\r\nHost: x\r\nContent-Length: 99999\r\n\r\n")
        assert out.startswith(b"HTTP/1.1 413")
    finally:
        srv.stop()


def test_connection_caps_per_ip():
    srv = mobile._Srv.__new__(mobile._Srv)
    mobile._Srv.__init__.__wrapped__ if hasattr(mobile._Srv.__init__, "__wrapped__") else None
    import threading
    srv._cl = threading.Lock(); srv._active = {}; srv._total = 0
    closed = []
    srv.shutdown_request = lambda r: closed.append(r)
    started = []
    import socketserver
    orig = socketserver.ThreadingMixIn.process_request
    socketserver.ThreadingMixIn.process_request = lambda self, r, a: started.append(r)
    try:
        for i in range(srv.max_per_ip + 3):
            srv.process_request("r%d" % i, ("10.0.0.9", 1000 + i))
        assert len(started) == srv.max_per_ip and len(closed) == 3
        srv._done("10.0.0.9")
        srv.process_request("again", ("10.0.0.9", 1))
        assert started[-1] == "again"
        srv.process_request("other", ("10.0.0.10", 1))                      # عنوان آخر غير متأثر
        assert started[-1] == "other"
    finally:
        socketserver.ThreadingMixIn.process_request = orig


def test_non_object_json_is_400_not_500():
    st = mobile.State(mk())
    for body in (b"[]", b"\"x\"", b"5"):
        with pytest.raises(mobile.ApiError) as e:
            mobile.handle(st, "POST", "/api/v1/pair", body, {}, "192.168.1.5")
        assert e.value.status == 400
        with pytest.raises(mobile.ApiError) as e:
            mobile.handle(st, "POST", "/dash/login", body, {}, "192.168.1.5")
        assert e.value.status == 400


# ------------------------------------------------------------------ 2) صلاحيات جوال المدير: مبالغ الرواتب
def test_employee_card_hides_all_salary_amounts_without_payroll_perm():
    """جوال بصلاحية «الموظفون» فقط كان يستلم الراتب التعاقدي/الأجر بالساعة والمستحق والبدلات والإضافي والمكافآت والخصومات."""
    r = mk(); eid = r.add_employee(code="5", name_ar="سامي", hourly_rate=37.5, salary_type="hourly")
    st = mobile.State(r); did, sec = _pair_mgr(st)
    st.set_perms(did, ["employees"])
    c = json.loads(_call(st, did, sec, "GET", "/api/v1/employees/%d" % eid)[2])
    assert c["money"] is False and c["name"] == "سامي"
    for k in ("contract", "base_due", "allow", "ot_pay", "bonus", "deduct_other", "net", "loans_new_amount", "loan_installment", "loan_remaining"):
        assert c.get(k, 0) == 0, k
    st.set_perms(did, ["employees", "payroll"])
    c2 = json.loads(_call(st, did, sec, "GET", "/api/v1/employees/%d" % eid)[2])
    assert c2["money"] is True and c2["contract"] == 37.5


# ------------------------------------------------------------------ 3) نطاق الأقسام لا يتسرّب من جلسة الكمبيوتر
def test_mobile_server_ignores_desktop_department_scope():
    r = mk()
    d1 = r.db.insert("departments", {"name_ar": "أ"}) if "departments" in [x["name"] for x in r.db.q("SELECT name FROM sqlite_master WHERE type='table'")] else 1
    eid = r.add_employee(code="7", name_ar="سارة", hourly_rate=10, salary_type="hourly")
    r.db.x("UPDATE employees SET dept_id=? WHERE id=?", (d1, eid))
    r.set_employee_pin(eid, "4321")
    st = mobile.State(r)
    r.scope = {d1 + 999}                                                   # مستخدم محدود بقسم آخر سجّل دخوله على الكمبيوتر
    assert r.employee(eid) is None                                         # الكمبيوتر يطبّق نطاقه كما كان
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair/emp", json.dumps({"code": "7", "pin": "4321"}).encode(), {}, "192.168.1.9")[2])
    did, sec = out["emp_device_id"], out["secret"]
    ts, nonce = int(time.time()), os.urandom(8).hex()
    h = {"X-EmpDevice": did, "X-Ts": str(ts), "X-Nonce": nonce, "X-Sig": mobile.sign(sec, "POST", "/api/v1/checkin", ts, nonce, b"")}
    status, _, raw = mobile.handle(st, "POST", "/api/v1/checkin", b"", h, "192.168.1.9")
    assert status == 200 and json.loads(raw)["ok"] is True                  # كان 404 «الموظف غير موجود»
    assert r.scope == {d1 + 999}                                           # نطاق الكمبيوتر لم يتغيّر
    assert mobile.unscoped(st.repo) is st.repo


# ------------------------------------------------------------------ 4) تخمين الرمز الشخصي: قفل لكل موظف
def test_emp_pin_bruteforce_locked_per_employee_across_ips():
    r = mk(); eid = r.add_employee(code="12", name_ar="علي", hourly_rate=10, salary_type="hourly"); r.set_employee_pin(eid, "4455")
    st = mobile.State(r)
    for i in range(mobile.PIN_MAX_FAILS):
        with pytest.raises(mobile.ApiError):
            mobile.handle(st, "POST", "/api/v1/pair/emp", json.dumps({"code": "12", "pin": "%04d" % i}).encode(), {}, "10.1.%d.%d" % (i // 200, i % 200 + 1))
    with pytest.raises(mobile.ApiError) as e:                              # حتى الرمز الصحيح ومن عنوان جديد: مقفل
        mobile.handle(st, "POST", "/api/v1/pair/emp", json.dumps({"code": "12", "pin": "4455"}).encode(), {}, "10.9.9.9")
    assert e.value.status == 429
    assert mobile.pin_locked(r, "12") > 0
    eid2 = r.add_employee(code="13", name_ar="ليلى", hourly_rate=10, salary_type="hourly"); r.set_employee_pin(eid2, "1111")
    assert mobile.check_pin_guarded(r, "13", "1111") == (eid2, False)       # موظف آخر غير متأثر
    later = time.time() + mobile.PIN_LOCK + 5
    assert mobile.check_pin_guarded(r, "12", "4455", now=later) == (eid, False)


def test_successful_pin_resets_counter():
    r = mk(); eid = r.add_employee(code="20", name_ar="هدى", hourly_rate=10, salary_type="hourly"); r.set_employee_pin(eid, "2468")
    for _ in range(mobile.PIN_MAX_FAILS - 1):
        assert mobile.check_pin_guarded(r, "20", "0000") == (None, False)
    assert mobile.check_pin_guarded(r, "20", "2468") == (eid, False)
    assert mobile.check_pin_guarded(r, "20", "0000") == (None, False)       # العدّاد بدأ من جديد


def test_telegram_link_uses_the_same_employee_lock():
    from zkdesk import tgreq
    r = mk(); eid = r.add_employee(code="30", name_ar="رامي", hourly_rate=10, salary_type="hourly"); r.set_employee_pin(eid, "9753")
    sent = []
    conf = {"token": "T", "chat": "1"}
    op = lambda q: (sent.append(json.loads(q.data.decode())), b'{"ok":true}')[1]
    for i in range(mobile.PIN_MAX_FAILS):                                  # كل محاولة من محادثة مختلفة (حسابات تيليجرام متعددة)
        tgreq.on_message(r, conf, {"chat": {"id": 1000 + i, "type": "private"}, "text": "/link 30 %04d" % i}, op)
    tgreq.on_message(r, conf, {"chat": {"id": 5555, "type": "private"}, "text": "/link 30 9753"}, op)
    assert "محاولات خاطئة كثيرة" in sent[-1]["text"] and "5555" not in r.setting("tg_links", "{}")


def test_manager_pair_account_password_locked_per_account():
    from zkapp import security
    r = mk(); r.set_setting("mgr_pair_account", "1")
    r.db.insert("users", {"username": "boss", "pass_hash": security.hash_pw("Right-Pass-1"), "full_name": "B", "perms": "*", "active": 1})
    st = mobile.State(r)
    for k in list(security._fails):
        if k.startswith("mpair"):
            security._fails.pop(k)
    for i in range(security.MAX_FAILS):
        code = st.new_code()
        with pytest.raises(mobile.ApiError):
            st.pair(code, "x", "d", mobile.CERT_APP_SHA256, "192.168.7.%d" % (i + 1), user="boss", pw="wrong%d" % i)
    code = st.new_code()
    with pytest.raises(mobile.ApiError) as e:
        st.pair(code, "x", "d", mobile.CERT_APP_SHA256, "192.168.8.1", user="boss", pw="Right-Pass-1")
    assert e.value.status == 429
    for k in list(security._fails):
        if k.startswith("mpair"):
            security._fails.pop(k)


# ------------------------------------------------------------------ 5) توزيع التحديث على الفروع: توقيع
def test_net_update_prompt_never_autostarts_unsigned(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import updateprompt
    QApplication.instance() or QApplication([])
    r = mk()
    base = {"version": "100.31.0", "sha256": "0" * 64, "notes": "", "size": 1, "published": "", "forced": 1}
    p = updateprompt.NetUpdatePrompt(None, r, dict(base, signed=False), "100.29.0")
    assert p.forced is False and p.later.isVisibleTo(p) or not p.forced
    p2 = updateprompt.NetUpdatePrompt(None, r, dict(base, signed=True), "100.29.0")
    assert p2.forced is True
    p2.cd.stop()


# ------------------------------------------------------------------ 6) اكتشاف السيرفر: لا ثقة بعنوان المُرسِل غير الموقّع
def test_rediscover_ignores_unsigned_sender_address(tmp_path):
    cf = str(tmp_path / "conn.json")
    netsys.write_conf(cf, {"kind": "mssql", "role": "branch", "server": "192.168.1.20,1433", "database": "ZK", "main": "SRV"})
    up = {("192.168.1.66", 1433), ("192.168.1.77", 1433)}                   # 66 = جهاز المهاجم يستمع على 1433
    probe = lambda h, p: (h, p) in up
    relayed = [{"host": "SRV", "ips": ["192.168.1.77"], "port": 1433, "db": "ZK", "from": "192.168.1.66"}]
    new = netdisc.rediscover(cf, b"k" * 32, probe=probe, resolver=lambda n: "192.168.1.66", finder=lambda k, db: relayed)
    assert new == "192.168.1.77,1433"                                       # العنوان الموقّع، لا المُرسِل ولا DNS


# ------------------------------------------------------------------ 7) سكربت التثبيت لا يترك كلمة سر sa على القرص
def test_install_script_deletes_itself_and_workdir_random(tmp_path, monkeypatch):
    ps = netsys.install_script(str(tmp_path), "s.exe", "o.msi", "Sa-Secret-1aA!", "PC\\u", str(tmp_path / "st.txt"))
    assert "Remove-Item -LiteralPath $PSCommandPath" in ps and ps.index("finally") > ps.index("FAIL|")
    calls = []
    monkeypatch.setattr(netsys, "download", lambda url, path, progress=None: calls.append(path) or open(path, "wb").close())
    monkeypatch.setattr(netsys.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(netsys.tempfile, "tempdir", str(tmp_path))
    ms = "CN=Microsoft Corporation, O=Microsoft Corporation"
    ps1, status, sa = netsys.prepare_install(True, True, sig_runner=lambda c, e: "AUREXSIG|Valid|" + ms)
    d = os.path.dirname(ps1)
    assert os.path.basename(d).startswith("aurex_sql_") and not os.path.basename(d)[10:].isdigit()


# ------------------------------------------------------------------ 8) تحصينات صغيرة
def test_portmon_rejects_injected_protocol():
    with pytest.raises(ValueError):
        portmon.validate([{"op": "close", "proto": "TCP; Remove-Item C:\\x", "port": 3389}])
    with pytest.raises(ValueError):
        portmon.action_script([{"op": "close", "proto": "TCP -LocalPort 1; calc #", "port": 3389}])
    assert portmon.validate([{"op": "close", "proto": "tcp", "port": 3389}])


def test_upnp_urls_must_be_lan_http():
    assert extaccess.lan_http_url("http://192.168.1.1:5000/rootDesc.xml")
    for bad in ("file:///C:/Windows/win.ini", "http://8.8.8.8/x.xml", "ftp://192.168.1.1/x", "", "http:///x"):
        assert not extaccess.lan_http_url(bad), bad
    assert extaccess.control_url("file:///etc/passwd") == ("", "")
    r = mk(); r.set_setting("ext_on", "1"); r.set_setting("ext_upnp", json.dumps({"url": "http://8.8.4.4/ctl", "st": "x", "port": 48787, "lan": "1.2.3.4"}))
    out = extaccess.renew(r, {"public_ip": lambda: ""})
    assert "upnp" not in out                                                 # لا طلب لعنوان على الإنترنت محفوظ بالقاعدة


def test_pair_lock_is_per_ip_so_one_attacker_cannot_block_the_owner():
    repo = mk(); now = [1000.0]; st = mobile.State(repo, now=lambda: now[0])
    code = st.new_code(); bad = "00000000" if code != "00000000" else "11111111"
    for _ in range(5):
        with pytest.raises(mobile.ApiError):
            st.pair(bad, "x", "d", mobile.CERT_APP_SHA256, "203.0.113.9")
    with pytest.raises(mobile.ApiError) as e:
        st.pair(code, "x", "d", mobile.CERT_APP_SHA256, "203.0.113.9")
    assert e.value.status == 429                                          # المهاجم نفسه مقفول
    st.vcode = ""                                                         # (طبقة كود التحقق خارج هذا الاختبار)
    st.pair(code, "owner", "d2", mobile.CERT_APP_SHA256, "192.168.1.5")   # المدير من جهازه يربط عادي


def test_pair_code_dies_after_many_wrong_tries_from_many_ips():
    repo = mk(); now = [1000.0]; st = mobile.State(repo, now=lambda: now[0])
    code = st.new_code(); bad = "00000000" if code != "00000000" else "11111111"
    for i in range(30):
        with pytest.raises(mobile.ApiError):
            st.pair(bad, "x", "d", mobile.CERT_APP_SHA256, "198.51.100.%d" % (i + 1))
    with pytest.raises(mobile.ApiError) as e:
        st.pair(code, "x", "d", mobile.CERT_APP_SHA256, "192.168.1.5")
    assert e.value.status == 403                                          # الكود أُلغي
