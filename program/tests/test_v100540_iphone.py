"""100.54.0: تطبيق المدير على الآيفون (Safari): الربط برمز لمرة واحدة، الدخول بالوجه (WebAuthn)، الجلسة، الإشعارات (Web Push)."""
import base64
import hashlib
import json
import os
import struct

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from zkdesk import iphone, iphone_web, mobile, schema, webauthn, webpush
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

PW = "S3cret!pass-9"
DOM = "alnoor-hr.duckdns.org"
ORIGIN = "https://" + DOM


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); r.add_shift("ص")
    r.add_department("المبيعات")
    r.add_employee(code="1", name_ar="أحمد", salary_type="monthly", base_salary=3000, hourly_rate=14, dept_id=1)
    r.add_user("boss", "المدير", PW, "admin", "*")
    r.set_setting("iphone_domain", "alnoor-hr"); r.set_setting("iphone_enabled", "1")
    mobile._now_cache.clear(); mobile._live_cache.clear()
    return r


# ------------------------------------------------------------------ أداة مصادقة وهمية (Face ID)
def _cbor(o):
    def head(major, n):
        if n < 24:
            return bytes([major << 5 | n])
        if n < 256:
            return bytes([major << 5 | 24, n])
        return bytes([major << 5 | 25]) + struct.pack(">H", n)
    if isinstance(o, bool):
        return b"\xf5" if o else b"\xf4"
    if isinstance(o, int):
        return head(0, o) if o >= 0 else head(1, -1 - o)
    if isinstance(o, bytes):
        return head(2, len(o)) + o
    if isinstance(o, str):
        e = o.encode(); return head(3, len(e)) + e
    if isinstance(o, dict):
        return head(5, len(o)) + b"".join(_cbor(k) + _cbor(v) for k, v in o.items())
    raise TypeError(o)


class FaceID:
    def __init__(self, rp=DOM, origin=ORIGIN):
        self.k = ec.generate_private_key(ec.SECP256R1()); self.cid = os.urandom(16); self.count = 0; self.rp = rp; self.origin = origin

    def _cd(self, typ, chal):
        return json.dumps({"type": typ, "challenge": chal, "origin": self.origin}).encode()

    def create(self, chal, flags=0x45):
        n = self.k.public_key().public_numbers()
        cose = _cbor({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        ad = hashlib.sha256(self.rp.encode()).digest() + bytes([flags]) + struct.pack(">I", 0) + b"\0" * 16 + struct.pack(">H", 16) + self.cid + cose
        att = _cbor({"fmt": "none", "attStmt": {}, "authData": ad})
        return {"id": b64u(self.cid), "response": {"clientDataJSON": b64u(self._cd("webauthn.create", chal)), "attestationObject": b64u(att)}}

    def get(self, chal, flags=0x05):
        self.count += 1
        ad = hashlib.sha256(self.rp.encode()).digest() + bytes([flags]) + struct.pack(">I", self.count)
        cd = self._cd("webauthn.get", chal)
        sig = self.k.sign(ad + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64u(self.cid), "response": {"clientDataJSON": b64u(cd), "authenticatorData": b64u(ad), "signature": b64u(sig)}}


# ------------------------------------------------------------------ متصفح وهمي (Safari) بكوكيز
class Safari:
    def __init__(self, st, ip="5.6.7.8"):
        self.st = st; self.ip = ip; self.jar = {}; self.csrf = ""

    def req(self, method, path, body=None):
        raw = json.dumps(body).encode() if body is not None else b""
        h = {"Cookie": "; ".join("%s=%s" % kv for kv in self.jar.items())}
        if self.csrf:
            h["X-CSRF"] = self.csrf
        try:
            code, ctype, out, extra = iphone.handle(self.st, method, path, raw, h, self.ip)
        except mobile.ApiError as e:
            return e.status, {"error": e.msg, "code": getattr(e, "code", "")}
        for k, v in extra:
            if k == "Set-Cookie":
                name, _, rest = v.partition("="); val = rest.split(";")[0]
                if "Max-Age=0" in v:
                    self.jar.pop(name, None)
                else:
                    self.jar[name] = val
        j = json.loads(out) if ctype.startswith("application/json") else out
        if isinstance(j, dict) and j.get("csrf"):
            self.csrf = j["csrf"]
        return code, j


def enroll(r, st, fid=None):
    tok, url = iphone.new_enroll(r, "boss", "admin")
    assert url.startswith(ORIGIN + "/#enroll=")
    s = Safari(st)
    assert s.req("POST", "/api/enroll", {"token": tok})[1]["user"] == "boss"
    c, j = s.req("POST", "/api/login", {"u": "boss", "p": PW, "token": tok, "device": "iPhone"})
    assert c == 200 and j["need_passkey"] is True
    assert s.req("GET", "/api/m/now")[0] == 403                     # قبل تفعيل الوجه: ما في بيانات
    fid = fid or FaceID()
    o = s.req("POST", "/api/passkey/reg-options", {})[1]
    assert o["rp"]["id"] == DOM and o["authenticatorSelection"]["userVerification"] == "required"
    c, j = s.req("POST", "/api/passkey/register", fid.create(o["challenge"]))
    assert c == 200, j
    return s, fid, tok


def test_full_flow_enroll_faceid_data():
    r = mk(); st = iphone.State(r)
    s, fid, tok = enroll(r, st)
    c, now = s.req("GET", "/api/m/now")
    assert c == 200 and "inside" in now
    assert s.req("GET", "/api/m/employees")[1][0]["name"] == "أحمد"
    me = s.req("GET", "/api/me")[1]
    assert me["bio"] is True and me["vapid"]
    # بعد الخروج: كلمة السر وحدها مرفوضة، الوجه بيدخل
    s.req("POST", "/api/logout", {}); s.csrf = ""
    assert s.req("GET", "/api/m/now")[0] == 401
    st_ = s.req("GET", "/api/state")[1]
    assert st_["device"] and st_["bio"] and not st_["pw_login"]
    c, j = s.req("POST", "/api/login", {"u": "boss", "p": PW})
    assert c == 403 and j["code"] == "use_passkey"
    o = s.req("POST", "/api/passkey/login-options", {})[1]
    c, j = s.req("POST", "/api/passkey/login", fid.get(o["challenge"]))
    assert c == 200 and s.req("GET", "/api/m/now")[0] == 200
    # الرمز استُعمل: ما بيربط جهاز ثاني
    s2 = Safari(st, "9.9.9.9")
    assert s2.req("POST", "/api/login", {"u": "boss", "p": PW, "token": tok})[0] == 400


def test_security_rejections():
    r = mk(); st = iphone.State(r)
    s, fid, _ = enroll(r, st)
    # CSRF: طلب تعديل بدون الرمز مرفوض
    good = s.csrf; s.csrf = ""
    assert s.req("POST", "/api/logout", {})[0] == 403
    s.csrf = good
    # تحدي قديم/معاد مرفوض، وتوقيع من مفتاح آخر مرفوض
    s.req("POST", "/api/logout", {}); s.csrf = ""
    o = s.req("POST", "/api/passkey/login-options", {})[1]
    a = fid.get(o["challenge"])
    assert s.req("POST", "/api/passkey/login", a)[0] == 200
    s.req("POST", "/api/logout", {}); s.csrf = ""
    assert s.req("POST", "/api/passkey/login", a)[0] == 401                 # إعادة نفس الرد
    o = s.req("POST", "/api/passkey/login-options", {})[1]
    other = FaceID(); other.cid = fid.cid
    assert s.req("POST", "/api/passkey/login", other.get(o["challenge"]))[0] == 401
    # موقع مزيّف (origin مختلف) مرفوض
    o = s.req("POST", "/api/passkey/login-options", {})[1]
    fake = FaceID(origin="https://evil.example"); fake.k = fid.k; fake.cid = fid.cid; fake.count = 50
    assert s.req("POST", "/api/passkey/login", fake.get(o["challenge"]))[0] == 401
    # مسار غير مسموح من الآيفون
    o = s.req("POST", "/api/passkey/login-options", {})[1]; s.req("POST", "/api/passkey/login", fid.get(o["challenge"]))
    assert s.req("GET", "/api/m/batch")[0] == 404
    # بدون جهاز مربوط
    assert Safari(st, "1.1.1.1").req("POST", "/api/login", {"u": "boss", "p": PW})[1]["code"] == "not_linked"


def test_session_ends_on_password_change_and_revoke():
    r = mk(); st = iphone.State(r)
    s, fid, _ = enroll(r, st)
    uid = r.db.one("SELECT id FROM users WHERE username='boss'")["id"]
    r.set_password(uid, "New!pass-12345")
    assert s.req("GET", "/api/m/now")[0] == 401
    o = s.req("POST", "/api/passkey/login-options", {})[1]
    assert s.req("POST", "/api/passkey/login", fid.get(o["challenge"]))[0] == 200
    did = list(iphone.devices(r))[0]
    iphone.revoke(r, did, "admin")
    assert s.req("GET", "/api/m/now")[0] == 401
    assert s.req("POST", "/api/passkey/login-options", {})[0] == 400


def test_bad_enroll_tokens_ban_ip():
    r = mk(); st = iphone.State(r); s = Safari(st, "7.7.7.7")
    for _ in range(iphone.BAN_FAILS):
        s.req("POST", "/api/enroll", {"token": "nope"})
    assert s.req("GET", "/api/state")[0] == 429
    assert Safari(st, "8.8.8.8").req("GET", "/api/state")[0] == 200


def test_expired_enroll_token():
    r = mk(); st = iphone.State(r)
    tok, _ = iphone.new_enroll(r, "boss", "admin")
    e = json.loads(r.setting("iphone_enroll", "{}"))
    for v in e.values():
        v["exp"] = 1
    r.set_setting("iphone_enroll", json.dumps(e))
    assert Safari(st).req("POST", "/api/enroll", {"token": tok})[0] == 400


def test_static_files_and_headers():
    for p in ("/", "/app.js", "/app.css", "/sw.js", "/manifest.webmanifest", "/icon-180.png", "/icon-512.png"):
        assert p in iphone_web.FILES
    html = iphone_web.FILES["/"][1].decode()
    assert "<script>" not in html and "style=" not in html and "apple-touch-icon" in html
    assert "style=" not in iphone_web.JS                       # CSP: لا تنسيق داخلي
    assert json.loads(iphone_web.MANIFEST)["display"] == "standalone"
    assert iphone_web.FILES["/icon-180.png"][1][:8] == b"\x89PNG\r\n\x1a\n"


def test_push_tick_sends_new_requests_once():
    r = mk(); st = iphone.State(r)
    s, fid, _ = enroll(r, st)
    k = ec.generate_private_key(ec.SECP256R1())
    p256 = b64u(k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    assert s.req("POST", "/api/push/subscribe", {"endpoint": "https://evil.example/x", "keys": {"p256dh": p256, "auth": b64u(os.urandom(16))}})[0] == 400
    c, _ = s.req("POST", "/api/push/subscribe", {"endpoint": "https://web.push.apple.com/abc", "keys": {"p256dh": p256, "auth": b64u(os.urandom(16))}})
    assert c == 200
    sent = []
    snd = lambda sub, it, pem, contact: sent.append(it) or "ok"
    iphone.push_tick(r, snd)                                     # أول دورة: بتحفظ الحالة بس
    assert sent == []
    emp = r.db.one("SELECT id FROM employees")["id"]
    r.add_leave(emp, "annual", "2026-12-20", "2026-12-21", "")
    iphone.push_tick(r, snd)
    iphone.push_tick(r, snd)
    assert len(sent) == 1 and sent[0]["url"] == "/#inbox" and sent[0]["title"] == "طلب إجازة" and sent[0]["body"] == "أحمد"
    # الاشتراك المنتهي (رد 410 من Apple) بينشال
    r.add_leave(emp, "annual", "2026-12-25", "2026-12-26", "")
    iphone.push_tick(r, lambda *a: "gone")
    assert not list(iphone.devices(r).values())[0].get("push")


def test_webpush_rfc8291_vector_and_roundtrip():
    # RFC 8291 Appendix A
    as_priv = base64.urlsafe_b64decode("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw=")
    ua_pub = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
    auth = "BTBZMqHH6r4Tts7J_aSIgg"
    salt = base64.urlsafe_b64decode("DGv6ra1nlYgDCS1FRnbzlw==")
    k = ec.derive_private_key(int.from_bytes(as_priv, "big"), ec.SECP256R1())
    body = webpush.encrypt(b"When I grow up, I want to be a watermelon", ua_pub, auth, salt=salt, as_key=k)
    assert b64u(body) == ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")
    pem = webpush.new_vapid()
    h = webpush.vapid_header(pem, "https://web.push.apple.com/abc", "https://" + DOM)
    assert h.startswith("vapid t=") and ", k=" in h


def test_webauthn_rejects_without_user_verification():
    fid = FaceID(); ch = webauthn.challenge()
    with pytest.raises(webauthn.WebAuthnError):
        webauthn.verify_register(fid.create(ch, flags=0x41), ch, ORIGIN, DOM)       # بدون UV
    cred = webauthn.verify_register(fid.create(ch), ch, ORIGIN, DOM)
    ch2 = webauthn.challenge()
    with pytest.raises(webauthn.WebAuthnError):
        webauthn.verify_login(fid.get(ch2, flags=0x01), ch2, ORIGIN, DOM, cred)
    with pytest.raises(webauthn.WebAuthnError):
        webauthn.verify_login(fid.get(ch2), ch2, ORIGIN, "other.duckdns.org", cred)


def test_domain_and_link():
    r = mk()
    assert iphone.domain(r) == DOM and iphone.link(r) == ORIGIN + "/"
    r.set_setting("iphone_ext_port", "8443")
    assert iphone.origin(r) == ORIGIN + ":8443"


def test_router_open_messages():
    r = mk()
    ok, msg = iphone.router_open(r, {"discover": lambda: None})
    assert not ok and "443" in msg
    calls = []
    ok, msg = iphone.router_open(r, {"discover": lambda: "http://192.168.1.1/d.xml", "control_url": lambda d: ("http://192.168.1.1/c", "st"),
                                     "add": lambda *a: calls.append(a)})
    assert ok and calls and calls[0][2] == 443 and calls[0][4] == 8790


def test_desktop_page_builds_and_makes_qr(qapp=None):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import pages
    pages.SYNC = True
    from zkdesk.gui.iphone_page import IPhonePage
    r = mk(); r.set_setting("iphone_enabled", "0")
    p = IPhonePage(r, None, None)
    assert p.user.count() == 1 and p.link.text() == ORIGIN + "/"
    p.make()                                                       # بدون تشغيل: رسالة بلا رمز
    assert p._exp == 0
    r.set_setting("iphone_enabled", "1"); p.make()
    assert p._exp > 0 and p.qr.pixmap() is not None and not p.qr.pixmap().isNull()
    tok, _ = iphone.new_enroll(r, "boss")
    s = Safari(iphone.State(r)); s.req("POST", "/api/login", {"u": "boss", "p": PW, "token": tok, "device": "iPhone"})
    p.refresh()
    assert p.devs.rowCount() == 1 and p.devs.item(0, 1).text() == "boss"


# ------------------------------------------------------------------ 100.55.0: الشاشة الرئيسية الجديدة (التصميم الخامس)
def test_v100550_home_board_gets_every_field_it_draws():
    """«المداومون الآن» بـ3 أقسام: كل حقل بترسمه الواجهة لازم يوصل من الخادم، والعدّاد بيتحسب من ساعة الخادم."""
    from datetime import date, datetime, timedelta
    r = mk(); st = iphone.State(r)
    now0 = datetime.now(); s_dt = max(now0 - timedelta(hours=2), now0.replace(hour=0, minute=0, second=1, microsecond=0))
    t = date.today().isoformat(); start = s_dt.strftime("%H:%M:%S"); want = (now0 - s_dt).total_seconds()   # بعد نص الليل بيضل نفس اليوم
    r.add_punches(0, [("1", t + " " + start, 0, 0)], "manual"); mobile._live_cache.clear()
    s, fid, tok = enroll(r, st)
    c, live = s.req("GET", "/api/m/live?period=month")
    assert c == 200 and live["now"] and live["items"]
    x = live["items"][0]
    for k in ("id", "name", "dept", "state", "first", "last", "late", "day_req", "today_sec", "closed_sec", "open_from"):
        assert k in x, k
    assert x["dept"] == "المبيعات" and x["state"] == "in" and x["first"] == start[:5]
    assert x["open_from"] and want - 200 < x["today_sec"] < want + 200
    # نفس الحساب اللي بتعمله الواجهة: ثواني مغلقة + (ساعة الخادم - آخر دخول)
    fmt = "%Y-%m-%d %H:%M:%S"
    sec = x["closed_sec"] + (datetime.strptime(live["now"], fmt) - datetime.strptime(x["open_from"], fmt)).total_seconds()
    assert abs(sec - x["today_sec"]) < 5


def test_v100550_home_design_assets():
    js, css, html = iphone_web.JS, iphone_web.CSS, iphone_web.FILES["/"][1].decode()
    for k in ("function drawBoard", "حسب الأقسام", "كل الموظفين", "المداومون الآن", 'id="qi"', 'id="kp"', "data-dc", "setProperty(\"--dc\""):
        assert k in js, k
    assert 'style="' not in js                                  # CSP: الألوان والعرض بتنحط من الكود مش بالصفحة
    assert "prefers-color-scheme:dark" in css and ".cols{" in css and "header.lux" in css
    assert "googleapis" not in css and "@import" not in css and "url(http" not in css      # CSP 'self': ولا خط أو ملف من برّا
    assert ("/app.css?v=" + iphone_web.ASSET_V) in html and ("/app.js?v=" + iphone_web.ASSET_V) in html
    # الرابط مع ?v= بيوصل لنفس الملف
    r = mk(); st = iphone.State(r)
    code, ctype, body, _ = iphone.handle(st, "GET", "/app.js?v=" + iphone_web.ASSET_V, b"", {}, "1.2.3.4")
    assert code == 200 and body == iphone_web.FILES["/app.js"][1]
