"""100.15.2: إصلاحات خادم الجوال وتيليجرام والتعاميم (مصافحة TLS، حجم الطلب، نطاق الأقسام، عدّ المحاولات،
الإذن دون اتصال، دخول اللوحة، سباق حفظ الأجهزة، فريق المشرف، مفاتيح خدمات تيليجرام، مدخلات phonebox)."""
import json, os, socket, ssl, sys, threading, time, urllib.request
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from test_mobile import mk, emp_pair_call, emp_call
from zkdesk import appctl, automation, errands, mobile, phonebox, tgreq

IP = "192.168.1.9"


def emp(repo, code="7", pin="4321", **kw):
    eid = repo.add_employee(code=code, name_ar="موظف" + code, hourly_rate=10, salary_type="hourly", **kw)
    repo.set_employee_pin(eid, pin)
    return eid


def paired(st, code="7", pin="4321", ip=IP):
    s, out = emp_pair_call(st, code, pin, ip=ip)
    assert s == 200
    return out["emp_device_id"], out["secret"]


def post(st, did, sec, path, obj=None, ip=IP):
    body = json.dumps(obj).encode() if obj is not None else b""
    s, _, raw = emp_call(st, did, sec, "POST", path, body, ip=ip)
    return s, json.loads(raw)


# ---------- 1) المصافحة في خيط الاتصال: اتصال TCP خامل لا يجمّد الخادم
@pytest.fixture
def live(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    repo = mk(); srv = mobile.Server(repo, 0)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); srv.port = s.getsockname()[1]; s.close()
    srv.start()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    yield srv, ctx
    srv.stop()


def _ping(srv, ctx):
    return json.loads(urllib.request.urlopen("https://127.0.0.1:%d/api/v1/ping" % srv.port, context=ctx, timeout=4).read())


def test_idle_tcp_connection_does_not_block_server(live):
    srv, ctx = live
    idle = socket.create_connection(("127.0.0.1", srv.port))       # بلا ClientHello
    junk = socket.create_connection(("127.0.0.1", srv.port)); junk.sendall(b"GET / HTTP/1.0\r\n\r\n")   # مصافحة فاشلة
    try:
        time.sleep(0.3)
        t = time.time()
        assert _ping(srv, ctx)["app"] == "OZ_HR"
        assert time.time() - t < 3
        assert _ping(srv, ctx)["ok"] is True
    finally:
        idle.close(); junk.close()


# ---------- 2) Content-Length سالب أو غير رقمي
def _raw_post(srv, ctx, clen):
    c = ctx.wrap_socket(socket.create_connection(("127.0.0.1", srv.port), timeout=5))
    try:
        c.sendall(b"POST /api/v1/pair HTTP/1.1\r\nHost: x\r\nContent-Length: " + clen + b"\r\n\r\n")
        return c.recv(200).split(b"\r\n", 1)[0]
    finally:
        c.close()


def test_bad_content_length_rejected(live):
    srv, ctx = live
    assert b" 400 " in _raw_post(srv, ctx, b"-1")
    assert b" 413 " in _raw_post(srv, ctx, str(mobile.MAX_BODY + 1).encode())
    assert b" 400 " in _raw_post(srv, ctx, b"abc")
    assert _ping(srv, ctx)["ok"] is True


# ---------- 3) نطاق أقسام مستخدم سطح المكتب لا يؤثر على الخادم/تيليجرام/التنبيهات
def _two_depts(repo):
    d1, d2 = repo.add_department("أ"), repo.add_department("ب")
    e1 = emp(repo, "1", dept_id=d1); e2 = emp(repo, "2", dept_id=d2)
    return d1, d2, e1, e2


def test_desktop_scope_does_not_leak_into_mobile_server():
    repo = mk(); d1, d2, e1, e2 = _two_depts(repo)
    st = mobile.State(repo)
    did, sec = paired(st, "2")
    repo.scope = {d1}                                              # ما يفعله البرنامج عند دخول مستخدم مقيَّد بقسم
    s, out = post(st, did, sec, "/api/v1/checkin", {})
    assert s == 200 and out["ok"]
    s, out = emp_pair_call(st, "2", "4321", ip="192.168.1.10")       # الاقتران بالرمز لا ينهار (كان 500)
    assert s == 200
    assert repo.scope == {d1} and repo.employee(e2) is None          # نطاق سطح المكتب نفسه لم يتغير
    assert mobile.unscoped(repo).employee(e2)["id"] == e2 and mobile.unscoped(repo).db is repo.db


def test_desktop_scope_does_not_leak_into_telegram_and_alerts(monkeypatch):
    repo = mk(); d1, d2, e1, e2 = _two_depts(repo)
    repo.set_setting("tg_links", json.dumps({"55": e2}))
    repo.scope = {d1}
    sent = []
    monkeypatch.setattr(tgreq, "say", lambda tok, chat, text, opener=None, buttons=None: sent.append(text))
    tgreq.on_message(repo, {"token": "T", "chat": "900"}, {"chat": {"id": 55, "type": "private"}, "text": "/status"})
    assert "طلباتي" in sent[-1] and "غير مربوطة" not in sent[-1]
    seen = []
    monkeypatch.setattr(automation.tgreport, "run_due", lambda r, now=None, opener=None: seen.append(len(r.employees())) or [])
    monkeypatch.setattr(automation.tgreport, "poll_commands", lambda r, opener=None: 0)
    automation.tick(repo, now=datetime(2026, 12, 11, 3, 0))
    assert seen == [2] and repo.scope == {d1}


def test_dash_data_uses_dash_users_own_scope():
    from zkapp import security
    repo = mk(); d1, d2, e1, e2 = _two_depts(repo)
    repo.db.insert("users", {"username": "boss", "full_name": "م", "pass_hash": security.hash_pw("Str0ng!Pass"), "role": "admin", "perms": "*", "created": "x"})
    repo.db.insert("users", {"username": "sub", "full_name": "م", "pass_hash": security.hash_pw("Str0ng!Pass"), "role": "admin", "perms": "*", "created": "x", "dept_scope": str(d2)})
    repo.scope = {d1}
    st = mobile.State(repo); ip = "192.168.1.61"

    def total(u):
        tok = json.loads(mobile.handle(st, "POST", "/dash/login", json.dumps({"u": u, "p": "Str0ng!Pass"}).encode(), {}, ip)[2])["token"]
        c = json.loads(mobile.handle(st, "GET", "/dash/data", b"", {"X-Dash": tok}, ip)[2])["counts"]
        return c["present"] + c["absent"] + c["waiting"] + c["leave"] + c["off"]
    assert total("boss") == 2 and total("sub") == 1


# ---------- 4) الرمز الخاطئ يُعدّ مرة واحدة
def test_wrong_pin_counted_once():
    repo = mk(); emp(repo); st = mobile.State(repo)
    with pytest.raises(mobile.ApiError):
        emp_pair_call(st, "7", "0000")
    assert len(st.fails[IP]) == 1
    with pytest.raises(mobile.ApiError):
        mobile.handle(st, "POST", "/api/v1/pair/emp/qr", json.dumps({"token": "nope"}).encode(), {}, IP)
    assert len(st.fails[IP]) == 2


# ---------- 5) المشوار: وقت الجوال يحتاج صلاحية «دون اتصال»، والرجوع لا يسبق الخروج
def _out_on_errand(repo, st):
    eid = emp(repo); did, sec = paired(st)
    assert post(st, did, sec, "/api/v1/checkin", {})[0] == 200
    rid = errands.request(repo, eid, "work", "البنك", "23:59")
    assert errands.decide(repo, rid, True, "م")
    return eid, did, sec


def test_errand_offline_time_needs_permission():
    repo = mk(); st = mobile.State(repo); eid, did, sec = _out_on_errand(repo, st)
    appctl.set_employee(repo, eid, "employee", remove=["offline"])
    t = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with pytest.raises(mobile.ApiError) as e:
        post(st, did, sec, "/api/v1/checkin/errand/start", {"t": t})
    assert e.value.status == 403
    assert errands.latest(repo, eid)["status"] == "approved"


def test_errand_back_before_out_rejected():
    repo = mk(); st = mobile.State(repo); eid, did, sec = _out_on_errand(repo, st)
    assert post(st, did, sec, "/api/v1/checkin/errand/start", {})[0] == 200
    early = (datetime.now() - timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")
    with pytest.raises(mobile.ApiError) as e:
        post(st, did, sec, "/api/v1/checkin/errand/back", {"t": early})
    assert e.value.status == 400
    assert errands.latest(repo, eid)["status"] == "out"
    assert post(st, did, sec, "/api/v1/checkin/errand/back", {})[0] == 200


# ---------- 6) دخول لوحة الجوال: قفل الحساب وساعات الدخول وعدّاد الأخطاء مثل البرنامج
def _dash_user(repo, **kw):
    from zkapp import security
    repo.db.insert("users", {"username": "boss", "full_name": "م", "pass_hash": security.hash_pw("Str0ng!Pass"), "role": "admin", "perms": "*", "created": "x", **kw})


def _dash_login(st, p, ip):
    return mobile.handle(st, "POST", "/dash/login", json.dumps({"u": "boss", "p": p}).encode(), {}, ip)


def test_dash_login_lockout_counts_and_honors_locked_until():
    # 100.39.1: اللوحة لها عدّاد خاص (بالذاكرة) — أخطاء الجوال ما بتقفل دخول البرنامج على الكمبيوتر، لكن قفل البرنامج بيسري على اللوحة
    from zkapp import security
    repo = mk(); _dash_user(repo); st = mobile.State(repo)
    security.ok_login("dash:boss")
    for i in range(5):
        ip = "192.168.2.%d" % (10 + i)
        with pytest.raises(mobile.ApiError) as e:
            _dash_login(st, "bad", ip)
        assert e.value.status == 401
        u = repo.db.one("SELECT fail_count, locked_until FROM users WHERE username='boss'")
        assert (u["fail_count"], u["locked_until"]) == (0, "")              # دخول البرنامج ما تأثّر
    with pytest.raises(mobile.ApiError) as e:
        _dash_login(st, "Str0ng!Pass", "192.168.2.40")              # اللوحة موقوفة مؤقتاً لهالاسم
    assert e.value.status == 429
    security.ok_login("dash:boss")
    repo.db.x("UPDATE users SET locked_until='2999-01-01 00:00', fail_count=0 WHERE username='boss'")
    with pytest.raises(mobile.ApiError) as e:
        _dash_login(st, "Str0ng!Pass", "192.168.2.41")              # الحساب مقفل من البرنامج: اللوحة بتحترم القفل
    assert e.value.status == 429
    repo.db.x("UPDATE users SET locked_until='', fail_count=3 WHERE username='boss'")
    assert _dash_login(st, "Str0ng!Pass", "192.168.2.41")[0] == 200
    assert repo.db.one("SELECT fail_count FROM users WHERE username='boss'")["fail_count"] == 3     # ما بيصفّر عدّاد البرنامج


def test_dash_login_hours():
    n = datetime.now()
    win = "%s-%s" % ((n + timedelta(hours=2)).strftime("%H:%M"), (n + timedelta(hours=3)).strftime("%H:%M"))
    repo = mk(); _dash_user(repo, login_hours=win); st = mobile.State(repo)
    with pytest.raises(mobile.ApiError) as e:
        _dash_login(st, "Str0ng!Pass", "192.168.2.50")
    assert e.value.status == 403


# ---------- 7) تحديث آخر ظهور لا يكتب فوق اقتران أو إلغاء متزامن
def test_verify_does_not_overwrite_concurrent_pairing_or_revoke():
    repo = mk(); emp(repo); emp(repo, "8", "5555"); st = mobile.State(repo)
    did, sec = paired(st)
    real = st.emp_devices; hook = {"fn": None}

    def racing():
        out = real()
        fn, hook["fn"] = hook["fn"], None
        if fn:
            fn()                                     # جهاز آخر يُقترن/يُلغى بين قراءة verify وحفظها
        return out
    st.emp_devices = racing
    other = {}
    hook["fn"] = lambda: other.update(zip(("did", "sec"), paired(st, "8", "5555", ip="192.168.1.11")))
    assert post(st, did, sec, "/api/v1/checkin_status")[0] == 200
    devs = real()
    assert other["did"] in devs and devs[other["did"]]["active"] and devs[did]["last_seen"]
    hook["fn"] = lambda: st.revoke_emp(did)
    with pytest.raises(mobile.ApiError) as e:
        post(st, did, sec, "/api/v1/checkin_status")
    assert e.value.status == 401 and real()[did]["active"] is False


def test_device_saves_are_serialized_under_lock():
    repo = mk(); emp(repo); st = mobile.State(repo)
    did, sec = paired(st)
    st.lock.acquire()
    try:
        th = threading.Thread(target=st.revoke_emp, args=(did,)); th.start(); th.join(0.3)
        assert th.is_alive() and st.emp_devices()[did]["active"]      # الإلغاء ينتظر القفل
    finally:
        st.lock.release()
    th.join(3); assert st.emp_devices()[did]["active"] is False


# ---------- 8) مشرف بلا قسم لا يرى كل الموظفين
def test_team_empty_for_supervisor_without_department():
    repo = mk(); boss = emp(repo, "1"); emp(repo, "2"); emp(repo, "3")
    appctl.set_employee(repo, boss, "supervisor")
    assert mobile.emp_team(repo, boss) == {"items": [], "in": 0, "total": 0}
    d = repo.add_department("أ"); repo.update_employee(boss, dept_id=d); emp(repo, "4", dept_id=d)
    assert [x["name"] for x in mobile.emp_team(repo, boss)["items"]] == ["موظف4"]


# ---------- 9) تيليجرام يحترم مفاتيح الخدمات وحدود الإذن
def _tg(repo, eid):
    repo.set_setting("tg_links", json.dumps({"55": eid}))
    sent = []
    say = lambda tok, chat, text, opener=None, buttons=None: sent.append(text)
    msg = lambda t: tgreq.on_message(repo, {"token": "T", "chat": "900"}, {"chat": {"id": 55, "type": "private"}, "text": t})
    return sent, say, msg


def test_telegram_respects_service_switches(monkeypatch):
    repo = mk(); eid = emp(repo)
    sent, say, msg = _tg(repo, eid); monkeypatch.setattr(tgreq, "say", say)
    msg("/loan")                                                     # بدأ قبل الإطفاء
    appctl.set_employee(repo, eid, "employee", remove=["leave", "loan", "errand"])
    for cmd in ("/leave", "/errand"):
        msg(cmd); assert "غير مفعّلة" in sent[-1]
    msg("/loan"); assert "غير مفعّلة" in sent[-1]
    from zkdesk import hrx
    assert hrx.loan_requests(repo) == []


def test_telegram_errand_uses_mobile_limits(monkeypatch):
    repo = mk(); eid = emp(repo)
    sent, say, msg = _tg(repo, eid); monkeypatch.setattr(tgreq, "say", say)
    appctl.set_cfg(repo, {"errand_month_max": 1, "errand_approval": 0})
    tgreq._set_state(repo, "55", {"step": "errand_back", "kind": "work", "place": "البنك"})
    msg("23:59")
    assert "تلقائياً" in sent[-1] and errands.latest(repo, eid)["status"] == "approved"
    errands.move(repo, eid, "cancel")
    repo.db.x("UPDATE errands SET status='done'")
    tgreq._set_state(repo, "55", {"step": "errand_back", "kind": "work", "place": "البنك"})
    msg("23:59")
    assert "الحد الشهري" in sent[-1]
    assert repo.db.one("SELECT COUNT(*) AS n FROM errands")["n"] == 1


# ---------- 10) مدخلات phonebox
def test_geo_check_bad_payload_is_not_500():
    repo = mk()
    repo.set_setting("geo_mode", "block"); repo.set_setting("geo_lat", "24.7"); repo.set_setting("geo_lon", "46.7")
    for g in ({}, {"0": 1}, "24.7,46.7", [24.7], None, 5):
        ok, why = phonebox.geo_check(repo, g)
        assert ok is False and "لم يصل" in why


def test_ack_only_existing_broadcasts():
    repo = mk(); b = phonebox.send_broadcast(repo, "تعميم")
    phonebox.ack(repo, 1, b["id"])
    with pytest.raises(ValueError):
        phonebox.ack(repo, 1, 999)
    assert set(json.loads(repo.setting("bc_reads", "{}"))) == {str(b["id"])}


def test_decide_fix_missing_employee_raises_valueerror():
    repo = mk(); eid = emp(repo); e = repo.employee(eid)
    phonebox.add_fix(repo, e, datetime.now().strftime("%Y-%m-%d"), "08:00", "in", "نسيت")
    fid = phonebox.fixes(repo)[0]["id"]
    repo.db.x("DELETE FROM employees WHERE id=?", (eid,))
    with pytest.raises(ValueError) as ex:
        phonebox.decide_fix(repo, fid, True, "م")
    assert "غير موجود" in str(ex.value)
    assert phonebox.fixes(repo)[0]["status"] == "pending"
    phonebox.decide_fix(repo, fid, False, "م")                       # الرفض ما زال ممكناً
    assert phonebox.fixes(repo)[0]["status"] == "rejected"
