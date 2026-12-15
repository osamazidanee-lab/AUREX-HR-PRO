"""100.36.0: سرعة الاتصال بالجوالات — اتصال دائم (keep-alive)، ضغط gzip، ETag/304، انتظار التغيير، شاشة رئيسية بطلب واحد،
طلب مجمّع لتطبيق المدير، وزمن استجابة كل جوال."""
import gzip, http.client, json, os, socket, ssl, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import livesig, mobile
from test_mobile import mk, pair, call, emp_pair_call, emp_call


def _emp(st, repo, code="7"):
    eid = repo.add_employee(code=code, name_ar="سارة", hourly_rate=10, salary_type="hourly"); repo.set_employee_pin(eid, "4321")
    _, out = emp_pair_call(st, code, "4321")
    return out["emp_device_id"], out["secret"]


def test_settings_and_audit_writes_do_not_wake_phones_but_data_writes_do():
    repo = mk(); v = livesig.version()
    repo.set_setting("x_test", "1"); repo.audit("t", "x")
    assert livesig.version() == v                                         # آخر ظهور/إعدادات لا توقظ الجوالات
    repo.add_employee(code="55", name_ar="خالد", hourly_rate=1, salary_type="hourly")
    assert livesig.wait(v, 2) > v                                        # 100.37.0: فوراً أو بآخر نافذة التجميع (0.6 ث)


def test_wait_returns_at_once_on_change_and_times_out_otherwise():
    time.sleep(2 * livesig.WINDOW + .3)                                  # 100.37.0: ما في إيقاظ مجمّع معلّق من اختبار قبله
    v = livesig.version()
    t = time.time(); assert livesig.wait(v, 0.3) == v and time.time() - t >= 0.25
    threading.Timer(0.2, livesig.bump).start()
    t = time.time(); assert livesig.wait(v, 5) > v and time.time() - t < 2


def test_emp_wait_and_home_in_one_call():
    repo = mk(); st = mobile.State(repo); did, secret = _emp(st, repo)
    s, _, b = emp_call(st, did, secret, "GET", "/api/v1/checkin/wait")       # بلا v: النسخة الحالية فوراً
    v = json.loads(b)["v"]; assert s == 200 and v == livesig.version()
    threading.Timer(0.3, lambda: emp_call(st, did, secret, "POST", "/api/v1/checkin")).start()
    t = time.time(); s, _, b = emp_call(st, did, secret, "GET", "/api/v1/checkin/wait?v=%d" % v)
    assert json.loads(b)["v"] > v and time.time() - t < 5                  # البصمة أيقظت الانتظار فوراً
    s, _, b = emp_call(st, did, secret, "POST", "/api/v1/checkin/home")
    h = json.loads(b)
    assert h["status"]["count"] >= 1 and "broadcasts" in h["inbox"] and h["v"] >= v


def test_manager_batch_and_wait_keep_permissions():
    repo = mk(); st = mobile.State(repo); did, secret = pair(st)
    s, _, b = call(st, did, secret, "GET", "/api/v1/batch?p=/api/v1/me,/api/v1/now,/api/v1/app/apk,/api/v1/nothing")
    r = json.loads(b)["r"]
    assert "error" not in r["/api/v1/me"] and "error" not in r["/api/v1/now"]
    assert r["/api/v1/app/apk"]["error"] == "غير مسموح" and r["/api/v1/nothing"]["status"] == 404
    s, _, b = call(st, did, secret, "GET", "/api/v1/wait")
    assert json.loads(b)["v"] == livesig.version()


def test_rtt_saved_on_device():
    repo = mk(); st = mobile.State(repo); did, secret = _emp(st, repo)
    ts = int(time.time()); n = os.urandom(8).hex(); p = "/api/v1/checkin_status"
    h = {"X-EmpDevice": did, "X-Ts": str(ts), "X-Nonce": n, "X-Sig": mobile.sign(secret, "POST", p, ts, n, b""), "X-Rtt": "42"}
    mobile.handle(st, "POST", p, b"", h, "192.168.1.9")
    assert st.emp_devices()[did]["rtt"] == 42


def test_real_server_keepalive_gzip_and_etag(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    repo = mk(); srv = mobile.Server(repo, 0)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); srv.port = s.getsockname()[1]; s.close()
    srv.start()
    try:
        st = srv.state; did, secret = pair(st, "127.0.0.1")
        for i in range(40):
            repo.add_employee(code=str(100 + i), name_ar="موظف رقم %d" % i, hourly_rate=1, salary_type="hourly")
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
        c = http.client.HTTPSConnection("127.0.0.1", srv.port, context=ctx, timeout=5)

        def get(path, extra=None):
            ts = int(time.time()); n = os.urandom(8).hex()
            h = {"X-Device": did, "X-Ts": str(ts), "X-Nonce": n, "X-Sig": mobile.sign(secret, "GET", path, ts, n, b""), "Accept-Encoding": "gzip", **(extra or {})}
            c.request("GET", path, headers=h); r = c.getresponse(); return r, r.read()

        r, raw = get("/api/v1/employees")
        assert r.status == 200 and r.getheader("Content-Encoding") == "gzip"
        data = gzip.decompress(raw); assert len(raw) < len(data) and json.loads(data)
        sock = c.sock
        r2, raw2 = get("/api/v1/employees", {"If-None-Match": r.getheader("ETag")})
        assert r2.status == 304 and raw2 == b""                               # لم يتغيّر شيء: بلا جسم
        assert c.sock is sock                                                 # نفس الاتصال المشفّر (بلا مصافحة جديدة)
    finally:
        srv.stop()


def test_ping_advertises_live_for_new_apps():
    repo = mk(); st = mobile.State(repo)
    assert json.loads(mobile.handle(st, "GET", "/api/v1/ping", b"", {}, "192.168.1.9")[2])["live"] == 1
