"""100.24.0: جدار حماية AUREX — حظر بعد 3 محاولات، كود التحقق 8 أحرف، كلمة سر حساب المدير، جدار كل جهاز، ويندوز والمايكروتك."""
import os, sys, json, time
from datetime import datetime, date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import mobile, schema, shield as SH
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo

PUB = "185.220.101.47"


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); r.add_shift("ص")
    r.set_setting("mobile_enabled", "1"); r.set_setting("mobile_public", "1"); r.set_setting("shield_win", "0")
    return r


def wait_threads():
    time.sleep(0.05)


# ------------------------------------------------------------------ قلب الجدار
def test_three_fails_ban_with_escalation_and_log():
    r = mk(); now = [1000.0]; s = SH.Shield(r, now=lambda: now[0])
    assert s.record(PUB, "sig")["action"] == "watch"
    w = s.record(PUB, "sig"); assert w["action"] == "watch" and w["left"] == 1
    b = s.record(PUB, "sig"); assert b["action"] == "ban" and b["dur"] == "24 ساعة"
    assert s.is_banned(PUB)
    log = s.log_rows(); assert log[0]["action"].startswith("حُظر") and "3 محاولات" in log[0]["reason"]
    assert any(x["action"] == "مراقبة — تحذير" for x in log)
    now[0] += 86401; assert not s.is_banned(PUB)                       # انتهى اليوم
    for _ in range(3):
        s.record(PUB, "pair")
    assert s.bans()[PUB]["dur"] == "7 أيام"                            # المرة الثانية تتصاعد
    s.unban(PUB, note="جوال خالد"); assert not s.is_banned(PUB)
    assert s.log_rows()[0]["action"] == "فُك الحظر" and "جوال خالد" in s.log_rows()[0]["reason"]


def test_lan_whitelist_never_banned_and_trap_instant():
    r = mk(); s = SH.Shield(r)
    for _ in range(6):
        assert s.record("192.168.1.20", "sig")["action"] == "safe"
    assert not s.is_banned("192.168.1.20")
    r.set_setting("shield_whitelist", json.dumps(["37.8.0.0/16"]))
    for _ in range(5):
        s.record("37.8.112.54", "sig")
    assert not s.is_banned("37.8.112.54")
    assert s.record("45.155.205.233", "trap")["action"] == "ban"          # فخ = فوري
    r.set_setting("shield_max", "5")
    for _ in range(4):
        assert s.record("5.5.5.5", "sig")["action"] == "watch"
    assert s.record("5.5.5.5", "sig")["action"] == "ban"


def test_window_resets_old_attempts():
    r = mk(); now = [0.0]; s = SH.Shield(r, now=lambda: now[0])
    s.record(PUB, "sig"); s.record(PUB, "sig"); now[0] += 601
    assert s.record(PUB, "sig")["action"] == "watch"                    # المحاولات القديمة خارج نافذة الـ10 دقائق


def test_banned_ip_blocked_by_mobile_server():
    r = mk(); st = mobile.State(r)
    for _ in range(3):
        with pytest.raises(mobile.ApiError):
            mobile.handle(st, "GET", "/api/v1/now", b"", {"X-Device": "q", "X-Ts": "1", "X-Nonce": "12345678", "X-Sig": "z"}, PUB)
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "GET", "/api/v1/ping", b"", {}, PUB)
    assert e.value.status == 403 and "محظور" in e.value.msg


# ------------------------------------------------------------------ كود التحقق 8 أحرف + حساب المدير
def _pair(st, code, ip=PUB, **kw):
    body = {"code": code, "name": "جوال المدير", "dev": "S24", "cert": mobile.CERT_APP_SHA256, **kw}
    return json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps(body).encode(), {}, ip)[2])


def test_manager_pair_needs_vcode_and_account_password():
    r = mk(); r.add_user("osama", "أسامة زيدان", "S3cret!pass", "admin", "*")
    st = mobile.State(r); code = st.new_code(); v = st.vcode
    assert len(v) == 8 and not set(v) & set("O0I1")
    with pytest.raises(mobile.ApiError) as e:
        _pair(st, code)
    assert e.value.status == 428 and "8 أحرف" in e.value.msg
    with pytest.raises(mobile.ApiError) as e:
        _pair(st, code, vcode=v)
    assert e.value.status == 428 and "كلمة سر" in e.value.msg
    with pytest.raises(mobile.ApiError) as e:
        _pair(st, code, vcode=v, u="osama", p="wrong")
    assert e.value.status == 403
    st2 = mobile.State(r); code = st2.new_code(user="osama")
    out = _pair(st2, code, ip="192.168.1.5", vcode=st2.vcode[:4] + "-" + st2.vcode[4:].lower(), u="osama", p="S3cret!pass")
    p = st2.pending_list()[0]; assert p["user"] == "osama" and p["user_name"] == "أسامة زيدان"
    assert st2.decide(out["pair_id"], True)
    dev = list(st2.devices().values())[0]; assert dev["user"] == "osama" and "كود" in dev["how"]


def test_wrong_vcode_three_times_cancels_and_bans():
    r = mk(); r.set_setting("mgr_pair_account", "0"); st = mobile.State(r); code = st.new_code()
    with pytest.raises(mobile.ApiError) as e:
        _pair(st, code, vcode="AAAAAAAA")
    assert "بقيت محاولتان" in e.value.msg
    with pytest.raises(mobile.ApiError) as e:
        _pair(st, code, vcode="AAAAAAAA")
    assert "بقيت محاولة واحدة" in e.value.msg
    with pytest.raises(mobile.ApiError) as e:
        _pair(st, code, vcode="AAAAAAAA")
    assert "3 مرات" in e.value.msg and st.code == ""
    assert st.shield.is_banned(PUB)


def test_qr_payload_flags():
    r = mk(); srv = mobile.Server(r, 8787); srv.fingerprint = "f" * 64
    code = srv.state.new_code(); d = json.loads(srv.qr_payload(code, "lan"))
    assert d["vc"] == 1 and d["ua"] == 1 and srv.state.vcode not in json.dumps(d)          # الكود ليس داخل الرمز
    eid = r.add_employee(code="5", name_ar="يوسف", hourly_rate=10, salary_type="hourly")
    tok, v = srv.state.emp_qr_new(eid); d = json.loads(srv.qr_payload_emp(tok, "lan"))
    assert d["vc"] == 1 and v not in json.dumps(d)


def test_employee_qr_with_vcode():
    r = mk(); r.set_setting("emp_net", "all"); eid = r.add_employee(code="5", name_ar="يوسف", hourly_rate=10, salary_type="hourly")
    st = mobile.State(r); tok, v = st.emp_qr_new(eid)
    call = lambda vc: json.loads(mobile.handle(st, "POST", "/api/v1/pair/emp/qr", json.dumps({"token": tok, "dev": "Pixel 8", "cert": mobile.CERT_APP_SHA256, "vcode": vc}).encode(), {}, PUB)[2])
    with pytest.raises(mobile.ApiError) as e:
        call("")
    assert e.value.status == 428
    with pytest.raises(mobile.ApiError):
        call("ZZZZZZZZ")
    out = call(v)
    assert out["name"] == "يوسف"
    d = st.emp_devices()[out["emp_device_id"]]; assert d["pol"]["lan"] and "كود" in d["how"]
    with pytest.raises(mobile.ApiError):
        call(v)                                                                # لمرة واحدة


def test_vcode_optional_inside_lan_when_disabled():
    r = mk(); r.set_setting("pair_vcode_lan", "0"); eid = r.add_employee(code="5", name_ar="يوسف", hourly_rate=10, salary_type="hourly")
    st = mobile.State(r); tok, v = st.emp_qr_new(eid)
    out = st.emp_pair_qr(tok, "x", mobile.CERT_APP_SHA256, "192.168.1.9", "")
    assert out["name"] == "يوسف"


# ------------------------------------------------------------------ جدار كل جهاز
def test_device_policy():
    r = mk(); r.set_setting("emp_net", "all"); eid = r.add_employee(code="5", name_ar="يوسف", hourly_rate=10, salary_type="hourly")
    d = {"emp_id": eid, "name": "يوسف", "pol": dict(mobile.DEFAULT_POL)}
    assert mobile.device_policy_block(r, d, PUB) == ""
    d["pol"]["ext"] = False; assert "خارج الشركة" in mobile.device_policy_block(r, d, PUB)
    assert mobile.device_policy_block(r, d, "192.168.1.9") == ""
    d["pol"] = dict(mobile.DEFAULT_POL, until="2026-01-01"); assert "انتهت" in mobile.device_policy_block(r, d, PUB, now=datetime(2026, 6, 1, 10))
    r.update_employee(eid, contract_end="2026-03-01")
    d["pol"] = dict(mobile.DEFAULT_POL); assert "انتهت" in mobile.device_policy_block(r, d, PUB, now=datetime(2026, 6, 1, 10))
    r.update_employee(eid, contract_end="")
    d["paused"] = True; assert "متوقف" in mobile.device_policy_block(r, d, PUB)


def test_device_hours_window(monkeypatch):
    r = mk(); r.set_setting("emp_net", "all"); eid = r.add_employee(code="5", name_ar="يوسف", hourly_rate=10, salary_type="hourly")
    monkeypatch.setattr(mobile, "emp_shift", lambda repo, e: {"shift_start": "08:00", "shift_end": "17:00"})
    d = {"emp_id": eid, "name": "يوسف", "pol": dict(mobile.DEFAULT_POL, hours=True, grace=30)}
    day = date(2026, 12, 13)
    assert mobile.device_policy_block(r, d, PUB, now=datetime.combine(day, datetime.strptime("07:35", "%H:%M").time())) == ""
    assert "خارج وقت دوامك" in mobile.device_policy_block(r, d, PUB, now=datetime.combine(day, datetime.strptime("21:10", "%H:%M").time()))
    monkeypatch.setattr(mobile, "emp_shift", lambda repo, e: {"shift_start": "", "shift_end": ""})
    assert "لا توجد وردية" in mobile.device_policy_block(r, d, PUB)


def test_policy_block_logged_not_counted_as_attack():
    # 100.30.2: مع «داخل الشبكة فقط» (الافتراضي) يُرفض الطلب الخارجي قبل التوقيع من «جدار الشبكة» — هنا نختبر جدار الجهاز نفسه
    r = mk(); r.set_setting("emp_net", "all"); eid = r.add_employee(code="5", name_ar="يوسف", hourly_rate=10, salary_type="hourly")
    st = mobile.State(r); tok, v = st.emp_qr_new(eid)
    out = st.emp_pair_qr(tok, "x", mobile.CERT_APP_SHA256, "192.168.1.9", v); did, sec = out["emp_device_id"], out["secret"]
    assert mobile.set_device_pol(st, did, {"ext": False})
    ts, nonce = int(time.time()), os.urandom(8).hex()
    h = {"X-EmpDevice": did, "X-Ts": str(ts), "X-Nonce": nonce, "X-Sig": mobile.sign(sec, "POST", "/api/v1/checkin", ts, nonce, b"")}
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "POST", "/api/v1/checkin", b"", h, PUB)
    assert e.value.status == 403 and not st.shield.is_banned(PUB)
    assert st.shield.log_rows()[0]["by"] == "جدار الجهاز"


# ------------------------------------------------------------------ ويندوز والمايكروتك
def test_windows_rules_commands():
    r = mk(); cmds = []
    run = lambda c: (cmds.append(c), (0, "Ok."))[1]
    s = SH.Shield(r, runner=run); s.ban(PUB, "sig", "اختبار")
    res = SH.win_apply(r, 8787, runner=run, shield=s)
    assert all(ok for _, ok, _ in res)
    adds = [c for c in cmds if "add" in c]
    mob = next(c for c in adds if "name=AUREX Mobile" in c); assert "action=allow" in mob and "localport=8787" in mob
    rdp = next(c for c in adds if "name=AUREX Close RDP" in c); assert "action=block" in rdp and any(x.startswith("remoteip=1.0.0.0-") for x in rdp)
    assert "192.168.0.0" not in " ".join(rdp)                                    # الشبكة الداخلية غير مغلقة
    bl = next(c for c in adds if "name=AUREX Block-List" in c); assert "remoteip=" + PUB in bl
    assert any(x["kind"] == "port" and x["action"] == "أُغلق من الإنترنت" for x in s.log_rows())


def test_public_ranges_exclude_private():
    pr = SH.public_ranges()
    assert "9.255.255.255" in pr and "11.0.0.0" in pr and "10.0.0.1" not in pr


def test_mikrotik_script_and_rest():
    txt = SH.mt_script("192.168.88.0/24", "192.168.88.10", 8787, 55449)
    assert "dst-port=55449" in txt and "to-ports=8787" in txt and "aurex_black" in txt and "AUREX-TRAP" in txt and "/ip service disable" in txt
    calls = []
    def http(method, url, body):
        calls.append((method, url, body))
        if url.endswith("system/resource"):
            return {"version": "7.16", "board-name": "hEX"}
        if method == "GET":
            return [{".id": "*1", "comment": "AUREX-NAT"}, {".id": "*2", "comment": "defconf"}] if "firewall/" in url and "address-list" not in url else [{".id": "*9", "address": PUB, "timeout": "23h", "comment": "AUREX-TRAP"}]
        return {}
    mt = SH.MikroTik("192.168.88.1", "aurex-api", "pw", http=http)
    assert mt.test()["version"] == "7.16"
    res = mt.apply("192.168.88.0/24", "192.168.88.10", 8787, 55449); assert res and all(ok for _, ok, _ in res)
    assert any(m == "DELETE" and u.endswith("/*1") for m, u, _ in calls) and not any(u.endswith("/*2") for m, u, _ in calls if m == "DELETE")
    mt.block("1.2.3.4", 86400, "x"); assert calls[-1][2]["timeout"] == "86400s" and calls[-1][2]["list"] == "aurex_black"
    r = mk(); s = SH.Shield(r); assert SH.mt_sync(s, mt) == 1 and s.bans()[PUB]["kind"] == "trap"
    assert SH._ros_secs("1d2h") == 93600 and SH._ros_secs("6d23:59:10") == 6 * 86400 + 86350


def test_one_phone_per_employee_and_idle_unlink():
    r = mk(); eid = r.add_employee(code="5", name_ar="يوسف", hourly_rate=10, salary_type="hourly")
    st = mobile.State(r)
    for _ in range(2):
        tok, v = st.emp_qr_new(eid); st.emp_pair_qr(tok, "x", mobile.CERT_APP_SHA256, "192.168.1.9", v)
    assert sum(1 for d in st.emp_devices().values() if d["active"]) == 1
    r.set_setting("mgr_pair_account", "0"); code = st.new_code()
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps({"code": code, "vcode": st.vcode, "name": "م", "dev": "d", "cert": mobile.CERT_APP_SHA256}).encode(), {}, "192.168.1.5")[2])
    st.decide(out["pair_id"], True)
    assert mobile.unlink_idle(st, 30, now=datetime.now() + timedelta(days=31)) == 1
    assert not any(d["active"] for d in st.devices().values())


def test_auto_publish_bundled_apks(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path / "data"))
    d = tmp_path / "apk"; d.mkdir()
    (d / "AUREX_HR_PRO_Checkin_2.1.1.apk").write_bytes(b"emp-211"); (d / "AUREX_HR_PRO_Mobile_2.1.0.apk").write_bytes(b"mgr-210"); (d / "notes.txt").write_text("x")
    r = mk(); r.set_setting("mobile_checkin_apk_version", "2.0.1"); r.set_setting("mobile_apk_version", "2.2.0")
    done = mobile.auto_publish_apks(r, [str(d)])
    assert done == [("Checkin", "2.1.1")]                                     # تطبيق المدير المنشور أحدث — لا يُستبدل
    assert open(mobile.checkin_apk_path(), "rb").read() == b"emp-211" and r.setting("mobile_checkin_apk_version") == "2.1.1"
    assert mobile.auto_publish_apks(r, [str(d)]) == []                        # لا إعادة نشر لنفس النسخة


def test_update_download_retries_newer_on_404(monkeypatch, tmp_path):
    from zkdesk import selfupdate as U
    import hashlib
    new = b"installer-100.24.1"; calls = []
    def fake_dl(info, progress=None):
        calls.append(info["version"])
        if info["version"] == "100.24.0":
            raise U.UpdateError("تعذّر التنزيل: HTTP Error 404: Not Found")
        p = tmp_path / "x.exe"; p.write_bytes(new); return str(p)
    monkeypatch.setattr(U, "_download", fake_dl)
    monkeypatch.setattr(U, "_fresh_info", lambda: {"version": "100.24.1", "url": "u2", "sha256": hashlib.sha256(new).hexdigest()})
    info = {"version": "100.24.0", "url": "u1", "sha256": "aa"}
    assert open(U.download(info), "rb").read() == new and info["version"] == "100.24.1" and calls == ["100.24.0", "100.24.1"]
    monkeypatch.setattr(U, "_fresh_info", lambda: None)
    with pytest.raises(U.UpdateError):
        U.download({"version": "100.24.0", "url": "u1", "sha256": "aa"})


def test_release_notes_only_latest_version():
    notes = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "RELEASE_NOTES.txt"), encoding="utf-8").read()
    assert sum(1 for l in notes.splitlines() if l.startswith("إصدار ")) == 1
