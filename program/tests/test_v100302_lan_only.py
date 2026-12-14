"""100.30.2: تطبيق الموظف يعمل فقط من داخل شبكة الشركة (بوابة قبل أي تحقق، سجل محدود التكرار، بلا حظر)،
وجوالات المدير لا تتأثر. + «جوال واحد لكل موظف» يشمل الربط بالرمز الشخصي."""
import io, json, os, sys, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import mobile, netlink, schema
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo

PUB = "185.220.101.47"
LAN = "192.168.10.44"
CGNAT = "100.64.12.7"
WALL = "جدار الشبكة"


def mk(public="1"):
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); r.add_shift("ص")
    r.set_setting("mobile_enabled", "1"); r.set_setting("mobile_public", public); r.set_setting("shield_win", "0"); r.set_setting("pair_vcode_lan", "0")
    return r


def emp(r, code="5", name="يوسف"):
    return r.add_employee(code=code, name_ar=name, hourly_rate=10, salary_type="hourly")


def paired(r, st, eid):
    tok, _ = st.emp_qr_new(eid)
    out = st.emp_pair_qr(tok, "Pixel", mobile.CERT_APP_SHA256, LAN, "")
    return out["emp_device_id"], out["secret"]


def signed(did, sec, method, path, body=b"", hdr="X-EmpDevice"):
    ts, nonce = int(time.time()), os.urandom(8).hex()
    return {hdr: did, "X-Ts": str(ts), "X-Nonce": nonce, "X-Sig": mobile.sign(sec, method, path, ts, nonce, body)}


def wall_rows(st):
    return [x for x in st.shield.log_rows() if x.get("by") == WALL]


# ------------------------------------------------------------------ تصنيف العناوين
@pytest.mark.parametrize("ip", ["10.1.2.3", "172.16.0.1", "172.31.255.255", "192.168.1.1", "169.254.7.7", "127.0.0.1",
                                "::1", "fd12:3456::1", "fc00::5", "fe80::1", "fe80::1%eth0", "::ffff:192.168.1.5", "::ffff:10.0.0.9", "::ffff:127.0.0.1"])
def test_lan_addresses(ip):
    assert mobile.is_lan(ip)


@pytest.mark.parametrize("ip", ["172.32.0.1", "172.15.255.255", "100.64.0.1", "100.127.255.254", CGNAT, "8.8.8.8", PUB, "0.0.0.0", "255.255.255.255",
                                "::ffff:8.8.8.8", "::ffff:100.64.0.1", "2001:4860:4860::8888", "2002:c0a8:101::1", "64:ff9b::c0a8:101", "::", "",
                                None, "garbage", "192.168.1.1, 8.8.8.8", " 8.8.8.8"])
def test_not_lan_addresses(ip):
    assert not mobile.is_lan(ip)


def test_extra_company_networks_parsing_and_limits():
    nets, bad = mobile.parse_lan_nets("100.64.5.0/24, 203.0.113.0/24؛ bad\n0.0.0.0/0 ::/0 2001:db8::/48، 7.0.0.0/7")
    assert [str(n) for n in nets] == ["100.64.5.0/24", "203.0.113.0/24", "2001:db8::/48"]
    assert bad == ["bad", "0.0.0.0/0", "::/0", "7.0.0.0/7"]                        # الأوسع من /8 (أو /32 لـ IPv6) مرفوض
    assert mobile.is_lan("100.64.5.9", nets) and not mobile.is_lan("100.64.6.1", nets)
    assert mobile.is_lan("::ffff:203.0.113.9", nets) and mobile.is_lan("2001:db8::7", nets)
    r = mk(); r.set_setting("emp_lan_nets", "203.0.113.0/24, nonsense, 0.0.0.0/0")
    assert [str(n) for n in mobile.lan_nets(r)] == ["203.0.113.0/24"]


# ------------------------------------------------------------------ البوابة على مستوى الطلب
EMP_REQS = [("GET", "/checkin"), ("POST", "/api/v1/pair/emp"), ("POST", "/api/v1/pair/emp/qr"), ("POST", "/api/v1/checkin"),
            ("POST", "/api/v1/checkin/break/start"), ("POST", "/api/v1/checkin/payslip"), ("POST", "/api/v1/checkin/errand/start"),
            ("POST", "/api/v1/checkin/sign/list"), ("POST", "/api/v1/checkin/leave"), ("POST", "/api/v1/checkin_status"),
            ("GET", "/api/v1/checkin/app/apk"), ("GET", "/api/v1/checkin/app/version"), ("POST", "/api/v1/checkin/inbox?x=1")]


@pytest.mark.parametrize("method,path", EMP_REQS)
def test_every_employee_request_refused_from_outside_before_auth(method, path, monkeypatch):
    r = mk(); st = mobile.State(r)
    boom = lambda *a, **k: (_ for _ in ()).throw(AssertionError("لا تحقق قبل البوابة"))
    for fn in ("verify_emp", "emp_pair", "emp_pair_qr", "verify"):
        monkeypatch.setattr(st, fn, boom)
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, method, path, b'{"code":"5","pin":"1234"}', {}, PUB)
    # الربط 403؛ طلبات الجوال المربوط 503 حتى لا يحذف التطبيق القديم بصمات الأوفلاين المخزّنة
    want = 403 if path.startswith("/api/v1/pair/emp") else 503
    assert e.value.status == want and e.value.code == "lan_only" and e.value.msg == netlink.LAN_ONLY_MSG
    assert "داخل الشركة" in e.value.msg and "Wi-Fi" in e.value.msg
    assert not st.shield.is_banned(PUB) and not st.shield.fails and not st.fails     # لا يُحتسب محاولة اختراق


def test_cgnat_and_mapped_public_are_outside_even_when_firewall_lets_them_in():
    r = mk(public="0"); st = mobile.State(r)                                         # الجدار العام يسمح بـ 100.64/10 (Tailscale للمدير)
    for ip in (CGNAT, "100.100.1.1"):
        with pytest.raises(mobile.ApiError) as e:
            mobile.handle(st, "POST", "/api/v1/checkin_status", b"", {}, ip)
        assert e.value.code == "lan_only"
    r2 = mk(); st2 = mobile.State(r2)
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st2, "POST", "/api/v1/pair/emp", b"{}", {}, "::ffff:8.8.8.8")
    assert e.value.code == "lan_only"


def test_lan_requests_pass_the_gate_and_work():
    r = mk(); eid = emp(r); st = mobile.State(r); did, sec = paired(r, st, eid)
    for ip in (LAN, "10.0.0.8", "::ffff:192.168.10.44", "fd00::44"):
        code, _, out = mobile.handle(st, "POST", "/api/v1/checkin_status", b"", signed(did, sec, "POST", "/api/v1/checkin_status"), ip)
        assert code == 200 and "state" in json.loads(out)
    assert mobile.handle(st, "GET", "/checkin", b"", {}, LAN)[0] == 200


def test_off_allows_outside_again():
    r = mk(); r.set_setting("emp_net", "all"); eid = emp(r); st = mobile.State(r)
    tok, _ = st.emp_qr_new(eid)
    r.set_setting("pair_vcode", "0")
    code, _, out = mobile.handle(st, "POST", "/api/v1/pair/emp/qr", json.dumps({"token": tok, "dev": "x", "cert": mobile.CERT_APP_SHA256}).encode(), {}, PUB)
    j = json.loads(out); assert code == 200 and j["emp_device_id"]
    h = signed(j["emp_device_id"], j["secret"], "POST", "/api/v1/checkin_status")
    assert mobile.handle(st, "POST", "/api/v1/checkin_status", b"", h, PUB)[0] == 200
    assert not wall_rows(st)


def test_default_is_on():
    r = mk(); assert netlink.emp_lan_only(r)


def test_extra_networks_setting_lets_branch_in():
    r = mk(public="0"); r.set_setting("emp_lan_nets", "100.64.12.0/24"); eid = emp(r); st = mobile.State(r); did, sec = paired(r, st, eid)
    h = signed(did, sec, "POST", "/api/v1/checkin_status")
    assert mobile.handle(st, "POST", "/api/v1/checkin_status", b"", h, CGNAT)[0] == 200
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "POST", "/api/v1/checkin_status", b"", signed(did, sec, "POST", "/api/v1/checkin_status"), "100.64.13.1")
    assert e.value.code == "lan_only"


def test_header_spoofing_is_ignored():
    r = mk(); eid = emp(r); st = mobile.State(r); did, sec = paired(r, st, eid)
    spoof = {"X-Forwarded-For": "192.168.1.5", "X-Real-IP": "192.168.1.5", "Forwarded": "for=192.168.1.5", "X-Client-IP": "10.0.0.1",
             "True-Client-IP": "127.0.0.1", "CF-Connecting-IP": "192.168.1.5", "Host": "192.168.1.2"}
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "POST", "/api/v1/checkin_status", b"", {**spoof, **signed(did, sec, "POST", "/api/v1/checkin_status")}, PUB)
    assert e.value.code == "lan_only"
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "POST", "/api/v1/pair/emp", b"{}", spoof, PUB)
    assert e.value.code == "lan_only"
    h = {"X-Forwarded-For": PUB, **signed(did, sec, "POST", "/api/v1/checkin_status")}       # والعكس: رأس عام لا يرفض جوالاً داخلياً
    assert mobile.handle(st, "POST", "/api/v1/checkin_status", b"", h, LAN)[0] == 200


def test_json_error_body_has_arabic_message_and_code():
    r = mk(); st = mobile.State(r)

    class Stub:
        server = type("S", (), {"state": st})()
        headers = {"Content-Length": "0", "X-Forwarded-For": "192.168.1.5"}
        path = "/api/v1/checkin_status"; client_address = (PUB, 5555)
        rfile = io.BytesIO(b""); wfile = io.BytesIO(); sent = []
        def send_response(self, c): self.sent.append(c)
        def send_header(self, k, v): pass
        def end_headers(self): pass
    s = Stub(); mobile._H._do(s, "POST")
    j = json.loads(s.wfile.getvalue().decode("utf-8"))
    assert s.sent == [503] and j == {"error": netlink.LAN_ONLY_MSG, "code": "lan_only"}


# ------------------------------------------------------------------ الربط الخارجي
def test_external_pairing_refused_for_employee_but_not_manager():
    r = mk(); r.set_setting("mobile_external", "213.6.209.122:55449"); eid = emp(r)
    srv = mobile.Server(r, 8787); srv.fingerprint = "f" * 64
    assert "x" not in json.loads(srv.qr_payload_emp("tok", "ext"))                      # رمز الموظف بلا عنوان خارجي
    assert json.loads(srv.qr_payload("12345678", "ext"))["h"] == "213.6.209.122:55449"   # رمز المدير كما هو
    st = srv.state; tok, v = st.emp_qr_new(eid)
    body = json.dumps({"token": tok, "dev": "x", "cert": mobile.CERT_APP_SHA256, "vcode": v}).encode()
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "POST", "/api/v1/pair/emp/qr", body, {}, PUB)
    assert e.value.code == "lan_only" and tok in st.emp_qr                               # الرمز لم يُستهلك
    r.set_employee_pin(eid, "4321")
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "POST", "/api/v1/pair/emp", json.dumps({"code": "5", "pin": "4321"}).encode(), {}, PUB)
    assert e.value.code == "lan_only" and not st.emp_devices()
    # اقتران المدير من الخارج لا يمر ببوابة الموظف (كود خاطئ ← رفض عادي، لا lan_only)
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "POST", "/api/v1/pair", json.dumps({"code": "00000000"}).encode(), {}, PUB)
    assert e.value.code != "lan_only"


def test_manager_signed_requests_unaffected_from_outside():
    r = mk(); st = mobile.State(r)
    did, sec = "abcdef123456", "s" * 43
    st._save({did: {"name": "جوال المدير", "dev": "x", "active": True, "perms": None, "created": "", "last_seen": "", "ip": ""}})
    r.set_secret("mdev_" + did, sec)
    for ip in (PUB, CGNAT):
        code, _, out = mobile.handle(st, "GET", "/api/v1/me", b"", signed(did, sec, "GET", "/api/v1/me", hdr="X-Device"), ip)
        assert code == 200
    assert not wall_rows(st)


# ------------------------------------------------------------------ السجل: مرة كل 10 دقائق لكل عنوان وبلا حظر
def test_outside_attempts_logged_rate_limited_never_banned():
    r = mk(); now = [10_000.0]; st = mobile.State(r, now=lambda: now[0])
    for _ in range(40):
        with pytest.raises(mobile.ApiError):
            mobile.handle(st, "POST", "/api/v1/checkin_status", b"", {}, PUB)
    rows = wall_rows(st); assert len(rows) == 1
    assert rows[0]["kind"] == "policy" and rows[0]["ip"] == PUB and rows[0]["action"] == "رُفض" and "خارج شبكة الشركة" in rows[0]["what"]
    with pytest.raises(mobile.ApiError):
        mobile.handle(st, "POST", "/api/v1/pair/emp", b"{}", {}, "8.8.8.8")              # عنوان آخر = سطر آخر
    assert len(wall_rows(st)) == 2 and "ربط" in wall_rows(st)[0]["what"]
    now[0] += 599
    with pytest.raises(mobile.ApiError):
        mobile.handle(st, "POST", "/api/v1/checkin", b"", {}, PUB)
    assert len(wall_rows(st)) == 2
    now[0] += 2
    with pytest.raises(mobile.ApiError):
        mobile.handle(st, "POST", "/api/v1/checkin", b"", {}, PUB)
    assert len(wall_rows(st)) == 3
    assert not st.shield.is_banned(PUB) and not st.shield.bans() and not st.blocked


def test_rate_limit_memory_is_bounded():
    r = mk(); now = [1.0]; st = mobile.State(r, now=lambda: now[0])
    st.shield.log = lambda *a, **k: None
    for i in range(5000):
        st.emp_outside("8.%d.%d.%d" % (i // 65536, (i // 256) % 256, i % 256), "x")
    assert len(st.outside_logged) <= 4097


# ------------------------------------------------------------------ الاستثناء الصريح لجوال محدد يبقى كما هو
def test_device_exception_still_honoured_only_with_valid_signature():
    r = mk(); eid = emp(r); st = mobile.State(r); did, sec = paired(r, st, eid)
    netlink.set_ext_exception(st, did, True)
    assert mobile.handle(st, "POST", "/api/v1/checkin_status", b"", signed(did, sec, "POST", "/api/v1/checkin_status"), PUB)[0] == 200
    bad = signed(did, "wrong-secret", "POST", "/api/v1/checkin_status")
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "POST", "/api/v1/checkin_status", b"", bad, PUB)
    assert e.value.status == 401 and e.value.code != "lan_only"                          # توقيع مزوّر يُحتسب محاولة كالمعتاد
    with pytest.raises(mobile.ApiError) as e:                                            # الاستثناء لا يشمل الربط
        mobile.handle(st, "POST", "/api/v1/pair/emp", b"{}", {"X-EmpDevice": did}, PUB)
    assert e.value.code == "lan_only"
    netlink.set_ext_exception(st, did, False)
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "POST", "/api/v1/checkin_status", b"", signed(did, sec, "POST", "/api/v1/checkin_status"), PUB)
    assert e.value.code == "lan_only"


def test_device_policy_treats_cgnat_as_outside():
    r = mk(); eid = emp(r); st = mobile.State(r); did, _ = paired(r, st, eid)
    d = st.emp_devices()[did]
    assert mobile.device_policy_block(r, d, LAN) == ""
    assert mobile.device_policy_block(r, d, CGNAT) == netlink.LAN_ONLY_MSG


# ------------------------------------------------------------------ جوال واحد لكل موظف يشمل الربط بالرمز الشخصي
def test_pin_pairing_respects_one_phone_per_employee():
    r = mk(); eid = emp(r); r.set_employee_pin(eid, "4321"); st = mobile.State(r)
    a = st.emp_pair("5", "4321", "web-1", LAN); b = st.emp_pair("5", "4321", "web-2", LAN)
    devs = st.emp_devices()
    assert not devs[a["emp_device_id"]]["active"] and devs[b["emp_device_id"]]["active"] and r.secret("medev_" + a["emp_device_id"]) == ""
    r.set_setting("emp_one_phone", "0"); c = st.emp_pair("5", "4321", "web-3", LAN)
    assert st.emp_devices()[b["emp_device_id"]]["active"] and st.emp_devices()[c["emp_device_id"]]["active"]


# ------------------------------------------------------------------ الواجهة
def test_settings_page_network_option_and_extra_nets():
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([]); assert _app is not None
    from zkdesk.gui import shield_pages, pages
    pages.SYNC = True; pages.LAST_MSG.clear()
    r = mk(); p = shield_pages.EmpLinkPage(r, None, None); p.refresh()
    assert p.net_lan.isChecked() and "داخل شبكة الشركة" in p.net_lan.text() and p.net_extra.text() == ""
    p.net_extra.setText("10.20.0.0/16, 0.0.0.0/0"); p.save_net()
    assert pages.LAST_MSG[-1][2] is True and r.setting("emp_lan_nets", "") == ""         # واسعة جداً ← لا حفظ
    p.net_extra.setText("10.20.0.0/16 ، 172.31.5.0/24"); p.net_all.setChecked(True); p.save_net()
    assert r.setting("emp_lan_nets") == "10.20.0.0/16, 172.31.5.0/24" and r.setting("emp_net") == "all"
    p.refresh(); assert p.net_all.isChecked() and p.net_extra.text() == "10.20.0.0/16, 172.31.5.0/24"



# ------------------------------------------------------------------ كود الاسترجاع: فرق المناطق الزمنية
def test_reccode_issued_tomorrow_accepted_old_refused(tmp_path):
    from datetime import date, timedelta
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from zkapp import licformat as lf
    from zkdesk import dbpass, dbrec
    mid = "05C0-16B1-1218"
    pr = Ed25519PrivateKey.generate(); pu = pr.public_key(); kf = str(tmp_path / "k.json")
    master = dbpass.create(kf, "Old-Passw0rd"); dbrec.ensure(kf, master, pu, mid)
    tok = dbrec.request_token(kf, mid); today = date(2026, 12, 14)
    _, code = lf.make_reccode(pr, tok, day=today + timedelta(days=1))          # صدر «غداً» بتوقيت المالك
    assert lf.verify_reccode(code, pu, mid, today=today)
    _, old = lf.make_reccode(pr, tok, day=today - timedelta(days=2))
    with pytest.raises(lf.LicError):
        lf.verify_reccode(old, pu, mid, today=today)
    _, far = lf.make_reccode(pr, tok, day=today + timedelta(days=2))
    with pytest.raises(lf.LicError):
        lf.verify_reccode(far, pu, mid, today=today)
