# -*- coding: utf-8 -*-
"""100.54.0: تطبيق المدير على الآيفون من Safari (بدون App Store) — خادم مستقل خاص بالآيفون.

طبقات الحماية:
  ① رابط HTTPS بشهادة موثوقة (Let's Encrypt عبر الاسم الثابت) — بدونها Safari يرفض الدخول بالوجه والإشعارات.
  ② ما في دخول بدون «رمز ربط» لمرة واحدة بيطلعه المدير من البرنامج (صالح 15 دقيقة، لحساب محدد).
  ③ كلمة سر حساب البرنامج مرة وحدة عند الربط، وبعدها الدخول بالوجه أو البصمة (مفتاح مرور ما بيطلع من الآيفون).
  ④ الجلسة: كوكي HttpOnly + Secure + SameSite=Strict ورمز CSRF لكل طلب تعديل، بتنتهي بعد 30 دقيقة بلا استعمال
     أو 12 ساعة، وبتنلغى فوراً إذا تغيّرت كلمة سر الحساب أو انوقف أو انلغى الجهاز.
  ⑤ صلاحيات الحساب الحالية ونطاق أقسامه وإخفاء الحقول بكل طلب (نفس طبقة تطبيق المدير الأندرويد بالضبط).
  ⑥ حظر العنوان بعد محاولات خاطئة متكررة، حد للاتصالات، ورؤوس أمان صارمة (CSP، HSTS، منع الإطار).
  ⑦ سجل تدقيق لكل ربط ودخول وخروج، وإشعار للمدير عند ربط جهاز جديد.
البيانات نفسها من نفس دوال تطبيق المدير (mobile._mgr_route) — مصدر واحد، فما في سلوك مختلف بين الأندرويد والآيفون."""
import hashlib
import json
import os
import secrets
import ssl
import threading
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

from . import mobile, webauthn, webpush
from .mobile import ApiError, ceq

SETTINGS_DEF = {"iphone_enabled": "0", "iphone_port": "8790", "iphone_ext_port": "443", "iphone_domain": "", "iphone_bio": "1", "iphone_push": "1"}
ENROLL_TTL = 15 * 60
IDLE = 30 * 60
ABS = 12 * 3600
MAX_DEVICES = 50
BAN_FAILS, BAN_WINDOW, BAN_SECS = 8, 15 * 60, 30 * 60
DEV_COOKIE, SES_COOKIE = "axd", "axs"
# مسارات تطبيق المدير المسموحة من الآيفون (الباقي، مثل تنزيل APK أو تغيير PIN الأندرويد، مش إله معنى هون)
ALLOWED = ("me", "now", "live", "alerts", "events", "inbox", "employees", "reports/monthly", "analytics", "system", "devices", "devices/pull",
           "requests", "errands", "announce", "punch", "backup", "ask", "doors", "doors/open", "approvals")


def setting(repo, k):
    return repo.setting(k, SETTINGS_DEF.get(k, ""))


def domain(repo):
    d = (setting(repo, "iphone_domain") or "").strip().lower()
    if d and "." not in d:
        d += ".duckdns.org"
    return d


def origin(repo):
    p = int(float(setting(repo, "iphone_ext_port") or 443))
    return "https://%s%s" % (domain(repo), "" if p == 443 else ":%d" % p)


def link(repo):
    return origin(repo) + "/"


def _h(s):
    return hashlib.sha256(str(s).encode("utf-8")).hexdigest()


def _now():
    return time.time()


# ---------------------------------------------------------------- الأجهزة ورموز الربط (بالقاعدة: البرنامج والخدمة يشوفوها)
_dlock = threading.RLock()


def devices(repo):
    try:
        d = json.loads(repo.setting("iphone_devices", "") or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _save_devices(repo, d):
    repo.set_setting("iphone_devices", json.dumps(d, ensure_ascii=False))


def update_device(repo, did, fn):
    with _dlock:
        d = devices(repo)
        if did not in d:
            return None
        fn(d[did]); _save_devices(repo, d)
        return d[did]


def revoke(repo, did, by=""):
    with _dlock:
        d = devices(repo); dev = d.pop(did, None)
        if dev is None:
            return False
        _save_devices(repo, d)
    try:
        repo.audit("iphone", "إلغاء ربط آيفون «%s» للحساب %s%s" % (dev.get("name", ""), dev.get("user", ""), (" بواسطة " + by) if by else ""))
    except Exception:
        pass
    return True


def device_list(repo):
    out = []
    for did, v in devices(repo).items():
        out.append({"id": did, "name": v.get("name", ""), "user": v.get("user", ""), "created": v.get("created", ""), "last": v.get("last", ""),
                    "ip": v.get("ip", ""), "bio": bool(v.get("cred")), "push": bool(v.get("push"))})
    return sorted(out, key=lambda x: x["created"], reverse=True)


def new_enroll(repo, username, by=""):
    """رمز ربط لمرة واحدة لحساب محدد (صالح 15 دقيقة) ← (الرمز، الرابط الكامل)."""
    u = repo.db.one("SELECT id, username, active FROM users WHERE username=?", (str(username).strip().lower(),))
    if not u or not int(u.get("active") or 0):
        raise ValueError("الحساب غير موجود أو موقوف")
    if len(devices(repo)) >= MAX_DEVICES:
        raise ValueError("وصلت للحد الأقصى من أجهزة الآيفون (%d)، ألغِ جهازاً قديماً أولاً" % MAX_DEVICES)
    tok = secrets.token_urlsafe(24); t = _now()
    with _dlock:
        e = _enrolls(repo); e = {k: v for k, v in e.items() if v.get("exp", 0) > t}
        e[_h(tok)] = {"user": u["username"], "exp": t + ENROLL_TTL, "by": by}
        repo.set_setting("iphone_enroll", json.dumps(e))
    try:
        repo.audit("iphone", "إنشاء رمز ربط آيفون للحساب %s%s" % (u["username"], (" بواسطة " + by) if by else ""))
    except Exception:
        pass
    return tok, link(repo) + "#enroll=" + tok


def _enrolls(repo):
    try:
        e = json.loads(repo.setting("iphone_enroll", "") or "{}")
        return e if isinstance(e, dict) else {}
    except ValueError:
        return {}


def _enroll_get(repo, tok, consume=False):
    if not tok or len(str(tok)) > 100:
        return None
    with _dlock:
        e = _enrolls(repo); k = _h(tok); v = e.get(k)
        if not v or v.get("exp", 0) < _now():
            return None
        if consume:
            e.pop(k, None); repo.set_setting("iphone_enroll", json.dumps(e))
        return v


# ---------------------------------------------------------------- الحالة بالذاكرة (جلسات، تحديات، حظر)
class State:
    def __init__(self, repo, now=_now):
        self.repo, self.now = repo, now
        self.lock = threading.Lock(); self.sessions = {}; self.chal = {}; self.fails = {}; self.banned = {}

    # -- الحظر
    def banned_now(self, ip):
        with self.lock:
            return self.banned.get(ip, 0) > self.now()

    def fail(self, ip, what=""):
        t = self.now()
        with self.lock:
            lst = [x for x in self.fails.get(ip, []) if x > t - BAN_WINDOW] + [t]
            self.fails[ip] = lst
            if len(lst) >= BAN_FAILS:
                self.banned[ip] = t + BAN_SECS; self.fails.pop(ip, None)
                hit = True
            else:
                hit = False
        if hit:
            mobile._notify(self.repo, "security", "حظر عنوان على رابط الآيفون", "العنوان %s انحظر 30 دقيقة بعد محاولات دخول خاطئة متكررة%s" % (ip, (" (" + what + ")") if what else ""))

    # -- التحديات
    def put_chal(self, key, val):
        with self.lock:
            t = self.now(); self.chal = {k: v for k, v in self.chal.items() if v[1] > t}
            self.chal[key] = (val, t + 120)

    def take_chal(self, key):
        with self.lock:
            v = self.chal.pop(key, None)
        return v[0] if v and v[1] > self.now() else ""

    # -- الجلسات
    def new_session(self, did, user_row, stage):
        sid, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24); t = self.now()
        with self.lock:
            self.sessions = {k: v for k, v in self.sessions.items() if v["abs"] > t and v["idle"] > t}
            self.sessions[sid] = {"did": did, "uid": user_row["id"], "user": user_row["username"], "stage": stage, "csrf": csrf,
                                  "pw": mobile.dash_pw_fp(user_row), "abs": t + ABS, "idle": t + IDLE}
        return sid, csrf

    def end(self, sid):
        with self.lock:
            return self.sessions.pop(sid, None)

    def end_device(self, did):
        with self.lock:
            for k in [k for k, v in self.sessions.items() if v["did"] == did]:
                self.sessions.pop(k, None)


def _cookies(headers):
    out = {}
    for part in (headers.get("Cookie") or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k:
            out[k] = v
    return out


def _user(repo, username):
    r = repo.db.one("SELECT * FROM users WHERE username=? AND active=1", (str(username or "").strip().lower(),))
    return dict(r) if r else None


def _device_from_cookie(repo, headers):
    raw = _cookies(headers).get(DEV_COOKIE, "")
    did, _, sec = raw.partition(".")
    if not did or not sec:
        return None, None
    d = devices(repo).get(did)
    if not d or not ceq(d.get("sec", ""), _h(sec)):
        return None, None
    return did, d


def _cookie(name, val, max_age):
    return ("Set-Cookie", "%s=%s; Path=/; Max-Age=%d; Secure; HttpOnly; SameSite=Strict" % (name, val, max_age))


def _session(st, headers, method, full=True):
    sid = _cookies(headers).get(SES_COOKIE, "")
    with st.lock:
        s = st.sessions.get(sid)
    t = st.now()
    if not s or s["abs"] < t or s["idle"] < t:
        raise ApiError(401, "انتهت الجلسة، ادخل من جديد", "login")
    if method == "POST" and not ceq(headers.get("X-CSRF", ""), s["csrf"]):
        raise ApiError(403, "طلب غير موثوق")
    dev = devices(st.repo).get(s["did"])
    u = st.repo.db.one("SELECT * FROM users WHERE id=? AND active=1", (s["uid"],))
    if not dev or not u or not ceq(s["pw"], mobile.dash_pw_fp(dict(u))):
        st.end(sid)
        raise ApiError(401, "انتهت الجلسة، ادخل من جديد", "login")
    if full and s["stage"] != "full":
        raise ApiError(403, "فعّل الدخول بالوجه أولاً", "need_passkey")
    with st.lock:
        s["idle"] = t + IDLE
    return sid, s, dev, dict(u)


def _touch(repo, did, ip):
    def f(d):
        d["last"] = datetime.now().strftime("%Y-%m-%d %H:%M"); d["ip"] = ip
    update_device(repo, did, f)


def _json(body):
    try:
        data = json.loads(body.decode("utf-8")) if body else {}
    except (ValueError, UnicodeDecodeError):
        raise ApiError(400, "JSON غير صالح")
    if not isinstance(data, dict):
        raise ApiError(400, "JSON غير صالح")
    return data


def _vapid(repo):
    pem = repo.secret("iphone_vapid")
    if not pem:
        pem = webpush.new_vapid(); repo.set_secret("iphone_vapid", pem)
    return pem


def handle(st, method, raw_path, body, headers, ip):
    """← (status, content_type, bytes, extra_headers)."""
    from . import iphone_web
    if st.banned_now(ip):
        raise ApiError(429, "محاولات كثيرة، حاول بعد قليل")
    u = urlparse(raw_path); path, q = u.path, {k: v[0] for k, v in parse_qs(u.query).items()}
    if method == "GET" and path in iphone_web.FILES:
        ctype, data = iphone_web.FILES[path]
        return 200, ctype, data() if callable(data) else data, []
    if not path.startswith("/api/"):
        raise ApiError(404, "غير موجود")
    J = lambda o, s=200, extra=(): (s, "application/json; charset=utf-8", json.dumps(o, ensure_ascii=False).encode("utf-8"), list(extra))
    repo = st.repo
    with repo.acting("آيفون", "آيفون · %s" % ip):
        if method == "GET" and path == "/api/state":
            did, d = _device_from_cookie(repo, headers)
            return J({"device": bool(d), "bio": bool(d and d.get("cred")), "user": (d or {}).get("user", ""),
                      "pw_login": setting(repo, "iphone_bio") != "1" or not (d and d.get("cred")), "company": repo.setting("company_name", "")})
        data = _json(body) if method == "POST" else {}
        if method == "POST" and path == "/api/enroll":
            v = _enroll_get(repo, data.get("token"))
            if not v:
                st.fail(ip, "رمز ربط غير صالح"); raise ApiError(400, "رمز الربط غير صالح أو انتهت صلاحيته، اطلب رمزاً جديداً من البرنامج")
            r = _user(repo, v["user"])
            return J({"user": v["user"], "name": (r or {}).get("full_name") or v["user"]})
        if method == "POST" and path == "/api/login":
            return _login(st, data, headers, ip, J)
        if method == "POST" and path == "/api/passkey/login-options":
            did, d = _device_from_cookie(repo, headers)
            if not d or not d.get("cred"):
                raise ApiError(400, "هذا الآيفون غير مربوط، اطلب رمز ربط من البرنامج")
            ch = webauthn.challenge(); st.put_chal("get:" + did, ch)
            return J({"challenge": ch, "rpId": domain(repo), "timeout": 60000, "userVerification": "required",
                      "allowCredentials": [{"type": "public-key", "id": d["cred"]["id"]}]})
        if method == "POST" and path == "/api/passkey/login":
            did, d = _device_from_cookie(repo, headers)
            if not d or not d.get("cred"):
                raise ApiError(400, "هذا الآيفون غير مربوط")
            try:
                cnt = webauthn.verify_login(data, st.take_chal("get:" + did), origin(repo), domain(repo), d["cred"])
            except webauthn.WebAuthnError as e:
                st.fail(ip, "دخول بالوجه"); raise ApiError(401, str(e))
            r = _user(repo, d.get("user"))
            if not r:
                raise ApiError(403, "الحساب المرتبط بهذا الآيفون موقوف أو محذوف")
            mobile._account_gate(r)
            update_device(repo, did, lambda x: x["cred"].__setitem__("count", cnt))
            sid, csrf = st.new_session(did, r, "full"); _touch(repo, did, ip)
            repo.audit("iphone", "دخول بالوجه/البصمة من آيفون «%s» للحساب %s من %s" % (d.get("name", ""), r["username"], ip))
            return J({"ok": True, "csrf": csrf}, extra=[_cookie(SES_COOKIE, sid, ABS)])
        sid, s, d, urow = _session(st, headers, method, full=path not in ("/api/passkey/reg-options", "/api/passkey/register", "/api/logout", "/api/me"))
        if method == "POST" and path == "/api/passkey/reg-options":
            ch = webauthn.challenge(); st.put_chal("reg:" + s["did"], ch)
            return J({"challenge": ch, "rp": {"id": domain(repo), "name": "AUREX HR"},
                      "user": {"id": webauthn.b64u(s["did"].encode()), "name": urow["username"], "displayName": urow.get("full_name") or urow["username"]},
                      "pubKeyCredParams": [{"type": "public-key", "alg": -7}], "timeout": 60000, "attestation": "none",
                      "authenticatorSelection": {"authenticatorAttachment": "platform", "userVerification": "required", "residentKey": "preferred"}})
        if method == "POST" and path == "/api/passkey/register":
            try:
                cred = webauthn.verify_register(data, st.take_chal("reg:" + s["did"]), origin(repo), domain(repo))
            except webauthn.WebAuthnError as e:
                raise ApiError(400, str(e))
            update_device(repo, s["did"], lambda x: x.__setitem__("cred", cred))
            with st.lock:
                s["stage"] = "full"
            repo.audit("iphone", "تفعيل الدخول بالوجه/البصمة على آيفون «%s» للحساب %s" % (d.get("name", ""), urow["username"]))
            return J({"ok": True})
        if method == "POST" and path == "/api/logout":
            st.end(sid)
            return J({"ok": True}, extra=[_cookie(SES_COOKIE, "", 0)])
        if method == "GET" and path == "/api/me":
            return J({"user": urow["username"], "name": urow.get("full_name") or urow["username"], "device": d.get("name", ""), "stage": s["stage"],
                      "bio": bool(d.get("cred")), "push": bool(d.get("push")), "push_on": setting(repo, "iphone_push") == "1",
                      "vapid": webpush.vapid_public(_vapid(repo)), "company": repo.setting("company_name", ""), "csrf": s["csrf"]})
        if method == "POST" and path == "/api/push/subscribe":
            sub = {"endpoint": str(data.get("endpoint", "")), "p256dh": str((data.get("keys") or {}).get("p256dh", "")), "auth": str((data.get("keys") or {}).get("auth", ""))}
            if not webpush.allowed_endpoint(sub["endpoint"]) or not sub["p256dh"] or not sub["auth"]:
                raise ApiError(400, "اشتراك إشعارات غير صالح")
            update_device(repo, s["did"], lambda x: (x.__setitem__("push", sub), x.pop("seen", None)))
            return J({"ok": True})
        if method == "POST" and path == "/api/push/unsubscribe":
            update_device(repo, s["did"], lambda x: x.pop("push", None))
            return J({"ok": True})
        if path.startswith("/api/m/"):
            rest = path[len("/api/m/"):]
            if not any(rest == a or rest.startswith(a + "/") for a in ALLOWED):
                raise ApiError(404, "غير موجود")
            dev = {"name": "آيفون · %s" % d.get("name", ""), "account": urow["username"], "perms": None, "active": True}
            repo.set_acting(urow["username"], "آيفون · %s · %s" % (d.get("name", ""), ip))
            mj = lambda o, s=200: J(o, s)
            out = mobile._mgr_route(st, s["did"], dev, method, mobile.API + "/" + rest, q, data, mj)
            return out if len(out) == 4 else (out[0], out[1], out[2], [])
        raise ApiError(404, "غير موجود")


def _login(st, data, headers, ip, J):
    from zkapp import security
    repo = st.repo
    uname = str(data.get("u", "")).strip().lower()[:64]; pw = str(data.get("p", ""))[:256]; tok = str(data.get("token", ""))[:100]
    keys = ("iph:" + uname, "iphip:" + ip)
    if security.locked(*keys):
        raise ApiError(429, "محاولات كثيرة، حاول بعد دقائق")
    enroll = _enroll_get(repo, tok) if tok else None
    did, d = _device_from_cookie(repo, headers)
    if tok and not enroll:
        st.fail(ip, "رمز ربط"); raise ApiError(400, "رمز الربط غير صالح أو انتهت صلاحيته، اطلب رمزاً جديداً من البرنامج")
    if not enroll:
        if not d:
            st.fail(ip, "جهاز غير مربوط"); raise ApiError(403, "هذا الآيفون غير مربوط. اطلب من المدير رمز ربط من البرنامج", "not_linked")
        if setting(repo, "iphone_bio") == "1" and d.get("cred"):
            raise ApiError(403, "استعمل الدخول بالوجه أو البصمة", "use_passkey")
        if uname != d.get("user"):
            st.fail(ip, "حساب مختلف"); security.fail(*keys); raise ApiError(401, "بيانات الدخول غير صحيحة")
    elif uname != enroll["user"]:
        st.fail(ip, "حساب غير الرمز"); security.fail(*keys); raise ApiError(401, "رمز الربط هذا لحساب آخر")
    r = _user(repo, uname)
    from . import perms as P
    if r and P.lock_minutes(r.get("locked_until")):
        raise ApiError(429, "الحساب مقفل مؤقتاً بسبب محاولات دخول خاطئة")
    if not security.check_user_pw(r, pw):
        security.fail(*keys); st.fail(ip, "كلمة سر"); raise ApiError(401, "بيانات الدخول غير صحيحة")
    mobile._account_gate(r)
    if not mobile.account_mgr_perms(r):
        raise ApiError(403, "هذا الحساب لا يملك أي صلاحية لتطبيق المدير")
    security.ok_login(*keys)
    extra = []
    if enroll:
        if not _enroll_get(repo, tok, consume=True):
            raise ApiError(400, "رمز الربط استُعمل للتو")
        did, sec = secrets.token_hex(8), secrets.token_urlsafe(32)
        name = str(data.get("device", "") or "iPhone").strip()[:40] or "iPhone"
        with _dlock:
            all_d = devices(repo)
            all_d[did] = {"name": name, "user": r["username"], "sec": _h(sec), "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "last": "", "ip": ip}
            _save_devices(repo, all_d)
        d = all_d[did]; extra.append(_cookie(DEV_COOKIE, did + "." + sec, 400 * 86400))
        repo.audit("iphone", "ربط آيفون جديد «%s» بالحساب %s من %s" % (name, r["username"], ip))
        mobile._notify(repo, "security", "ربط آيفون جديد", "تم ربط «%s» بحساب %s من العنوان %s" % (name, r["username"], ip))
    stage = "need_passkey" if (setting(repo, "iphone_bio") == "1" and not d.get("cred")) else "full"
    sid, csrf = st.new_session(did, r, stage); _touch(repo, did, ip)
    extra.append(_cookie(SES_COOKIE, sid, ABS))
    repo.audit("iphone", "دخول بكلمة المرور من آيفون «%s» للحساب %s من %s" % (d.get("name", ""), r["username"], ip))
    return J({"ok": True, "csrf": csrf, "need_passkey": stage != "full"}, extra=extra)


# ---------------------------------------------------------------- الإشعارات
KIND_TITLE = {"leaves": "طلب إجازة", "errands": "طلب مشوار", "loans": "طلب سلفة", "fixes": "طلب تصحيح بصمة", "swaps": "طلب تبديل وردية",
              "asks": "طلب للإدارة", "ots": "طلب ساعات إضافية"}


def push_items(repo, dev_rec, acct):
    """الإشعارات الجديدة لجهاز واحد ← (قائمة الإشعارات، الحالة الجديدة لحفظها). أول مرة: بيحفظ الحالة بلا إشعارات."""
    dev = mobile.cap_dev({"name": "", "account": acct["username"], "perms": None}, acct)
    perms = mobile.dev_perms(dev); r = mobile.unscoped(repo, mobile.dev_scope(dev)); out = []
    keys = []
    if "requests" in perms:
        ib = mobile.inbox_data(r, "payroll" in perms, acct)
        for k, title in KIND_TITLE.items():
            for x in ib.get(k) or []:
                keys.append(("%s:%s" % (k, x.get("id")), title, x.get("emp") or x.get("name") or ""))
    apr = []                                                               # 101.1.0: طلبات «بموافقة المدير» اللي بيقدر يقرّر فيها
    try:
        for x in mobile.approvals_data(r, acct).get("items") or []:
            apr.append(("apr:%s" % x["id"], x))
    except Exception:
        apr = []
    from . import events
    last = events.last_id(repo); first = "seen" not in dev_rec
    seen = set(dev_rec.get("seen") or [])
    if not first:
        for key, title, who in keys:
            if key not in seen:
                out.append({"title": title, "body": who, "url": "/#inbox", "tag": key})
        for key, x in apr:
            if key not in seen:
                ch = ("من %s إلى %s" % (x["old"] or "-", x["new"] or "-")) if (x["old"] or x["new"]) else ""
                out.append({"title": "طلب موافقة: %s" % (x["op_label"] or x["title"]), "body": "، ".join(v for v in (x["who"], x["title"] if x["title"] != x["op_label"] else "", ch) if v),
                            "url": "/#apr/%s" % x["id"], "tag": key})
        for e in events.since(repo, dev_rec.get("evt", 0), perms):
            out.append({"title": e.get("title", ""), "body": e.get("text", ""), "url": "/#more", "tag": "evt:%s" % e.get("id")})
    if len(out) > 4:
        out = [{"title": "لديك %d إشعارات جديدة" % len(out), "body": "، ".join(x["title"] for x in out[:3]) + "…",
                "url": "/#apr" if any(x["tag"].startswith("apr:") for x in out) else "/#inbox", "tag": "many"}]
    return out, {"seen": ([k for k, _, _ in keys] + [k for k, _ in apr])[-300:], "evt": last}


def push_tick(repo, sender=None):
    """دورة إشعارات واحدة لكل الأجهزة (كل 30 ثانية من خيط الخادم)."""
    if setting(repo, "iphone_push") != "1":
        return 0
    sent = 0; pem = None
    for did, rec in list(devices(repo).items()):
        if not rec.get("push"):
            continue
        try:
            acct = mobile.dev_account(repo, {"account": rec.get("user")})
        except ApiError:
            continue
        if not acct:
            continue
        try:
            items, state = push_items(repo, rec, acct)
        except Exception:
            continue
        gone = False
        for it in items:
            pem = pem or _vapid(repo)
            res = (sender or webpush.send)(rec["push"], it, pem, "https://" + (domain(repo) or "aurex.local"))
            if res == "gone":
                gone = True; break
            sent += res == "ok"
        update_device(repo, did, lambda x: (x.update(state), x.pop("push", None) if gone else None))
    return sent


# ---------------------------------------------------------------- الشهادة
def cert_paths():
    d = mobile.data_dir()
    return os.path.join(d, "iphone_cert.pem"), os.path.join(d, "iphone_key.pem")


def cert_info(repo=None):
    cp, _ = cert_paths()
    try:
        with open(cp, "rb") as f:
            pem = f.read()
    except OSError:
        return {"trusted": False, "expires": None, "days": None}
    from . import acme
    exp = acme.cert_expiry(pem)
    from cryptography import x509
    try:
        c = x509.load_pem_x509_certificate(pem)
        trusted = c.issuer != c.subject
        names = [n.value for n in c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value] if trusted else []
    except Exception:
        trusted, names = False, []
    if repo is not None and trusted and domain(repo) and domain(repo) not in names:
        trusted = False                                          # شهادة لاسم قديم
    days = int((exp - datetime.now(timezone.utc)).total_seconds() // 86400) if exp else None
    return {"trusted": trusted and (days or 0) > 0, "expires": exp.strftime("%Y-%m-%d") if exp else None, "days": days}


def _self_signed():
    cp, kp = cert_paths()
    if os.path.exists(cp) and os.path.exists(kp):
        return cp, kp
    mcp, mkp, _ = mobile.ensure_cert()                           # مؤقتاً لحد ما تصدر الشهادة الموثوقة
    return mcp, mkp


def obtain_cert(repo, log=lambda s: None, directory=None, txt=None, opener=None, sleep=time.sleep):
    """يصدر/يجدّد شهادة Let's Encrypt للاسم الثابت ويحفظها ← تاريخ الانتهاء."""
    from . import acme
    dom = domain(repo)
    if not dom:
        raise ValueError("اكتب الاسم الثابت (DuckDNS) أولاً")
    tok = repo.secret("ddns_token")
    if not tok and txt is None:
        raise ValueError("اكتب رمز DuckDNS أولاً")
    kpem = repo.secret("iphone_acme_key")
    k = acme.load_key(kpem) if kpem else acme.new_key()
    if not kpem:
        repo.set_secret("iphone_acme_key", acme.key_pem(k).decode("ascii"))
    set_txt, clear = txt or acme.duckdns_txt(tok)
    c = acme.Client(k, directory or acme.LE, opener=opener, sleep=sleep)
    pem, key = c.issue(dom, set_txt, clear, log=log)
    cp, kp = cert_paths()
    with open(kp + ".new", "wb") as f:
        f.write(key)
    try:
        os.chmod(kp + ".new", 0o600)
    except OSError:
        pass
    with open(cp + ".new", "wb") as f:
        f.write(pem)
    os.replace(kp + ".new", kp); os.replace(cp + ".new", cp)
    repo.audit("iphone", "إصدار شهادة أمان موثوقة لرابط الآيفون %s" % dom)
    return acme.cert_expiry(pem)


# ---------------------------------------------------------------- الخادم
class _H(mobile._H):
    server_version = "AUREX"

    def _do(self, method):
        st = self.server.state
        extra = []
        try:
            raw_n = (self.headers.get("Content-Length") or "0").strip()
            if not raw_n.isdigit():
                raise ApiError(400, "طول غير صالح")
            n = int(raw_n)
            if n > 64 * 1024:
                raise ApiError(413, "كبير")
            body = self.rfile.read(n) if n else b""
            if len(body) != n:
                raise ApiError(400, "الطلب ناقص")
            mobile._deadline(self, False)
            code, ctype, out, extra = handle(st, method, self.path, body, self.headers, self.client_address[0])
        except ApiError as e:
            err = {"error": e.msg, **({"code": e.code} if getattr(e, "code", "") else {})}
            code, ctype, out = e.status, "application/json; charset=utf-8", json.dumps(err, ensure_ascii=False).encode("utf-8")
        except Exception:
            code, ctype, out = 500, "application/json", b'{"error":"internal"}'
        self.send_response(code)
        hdr = [("Content-Type", ctype), ("Content-Length", str(len(out))), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
               ("Referrer-Policy", "no-referrer"), ("Strict-Transport-Security", "max-age=31536000"),
               ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"),
               ("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; "
                                           "manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"),
               ("Cache-Control", "no-store" if not ctype.startswith(("image/", "text/css", "text/javascript")) else "max-age=3600")]
        for k, v in hdr + list(extra):
            self.send_header(k, v)
        if code >= 400:
            self.close_connection = True; self.send_header("Connection", "close")
        mobile._deadline(self, True)
        self.end_headers(); self.wfile.write(out)

    def do_HEAD(self):
        self.send_response(405); self.send_header("Content-Length", "0"); self.end_headers()


class Server:
    def __init__(self, repo, port=None):
        self.repo = mobile.unscoped(repo)
        self.port = int(port or float(setting(self.repo, "iphone_port") or 8790))
        self.state = State(self.repo); self.httpd = None; self.ctx = None; self._stop = threading.Event(); self.cert_mtime = 0

    def _load_cert(self):
        cp, kp = cert_paths()
        if not (os.path.exists(cp) and os.path.exists(kp)):
            cp, kp = _self_signed()
        self.ctx.load_cert_chain(cp, kp)
        try:
            self.cert_mtime = os.path.getmtime(cp)
        except OSError:
            self.cert_mtime = 0

    def start(self):
        if self.httpd:
            return
        h = mobile._Srv(("0.0.0.0", self.port), _H); h.state = self.state; h.max_per_ip = 24
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); self.ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        self._load_cert()
        h.socket = self.ctx.wrap_socket(h.socket, server_side=True, do_handshake_on_connect=False)
        self.httpd = h
        threading.Thread(target=h.serve_forever, name="iphone-http", daemon=True).start()
        threading.Thread(target=self._loop, name="iphone-push", daemon=True).start()

    def _loop(self):
        n = 0
        while not self._stop.wait(30):
            n += 1
            try:
                push_tick(self.repo)
            except Exception:
                pass
            try:                                                  # شهادة جديدة (تجديد) ← الاتصالات الجديدة بتستعملها فوراً
                cp, _ = cert_paths()
                if os.path.exists(cp) and os.path.getmtime(cp) != self.cert_mtime:
                    self._load_cert()
            except Exception:
                pass
            if n % 120 == 1:                                      # مرة كل ساعة: تجديد الشهادة قبل انتهائها بشهر
                try:
                    ci = cert_info(self.repo)
                    if domain(self.repo) and self.repo.secret("ddns_token") and (not ci["trusted"] or (ci["days"] or 0) < 30):
                        obtain_cert(self.repo)
                except Exception:
                    pass

    def stop(self):
        self._stop.set()
        if self.httpd:
            self.httpd.shutdown(); self.httpd.server_close(); self.httpd = None


# ---------------------------------------------------------------- فتح البورت على الراوتر
def router_open(repo, ops=None):
    """يفتح البورت الخارجي على الراوتر ويوجّهه لخادم الآيفون ← (نجح، رسالة).
    101.0.1: إذا كان المايكروتك مربوطاً بالبرنامج تُطبَّق القواعد عليه (بدل UPnP)، وعند تغيير البورت يُحذف التحويل القديم."""
    from . import extaccess, netsys, netlink
    ops = ops or {}
    ext = int(float(setting(repo, "iphone_ext_port") or 443)); internal = int(float(setting(repo, "iphone_port") or 8790))
    lan = (netsys.lan_ips() or [""])[0]
    if netlink.mt_on(repo):
        try:
            res = (ops.get("mt_apply") or netlink.mt_apply)(repo)
            bad = [x for x in res if not x[1]]
            if bad:
                return False, "المايكروتك: تعذّر تطبيق %d قاعدة: %s" % (len(bad), bad[0][2][:100])
            return True, "المايكروتك: تحويل البورت %d ← %s:%d مع قواعد الحماية" % (ext, repo.setting("mt_server", "") or lan, internal)
        except ValueError as e:
            return False, "تعذّر الدخول على المايكروتك: %s" % str(e)[:120]
    try:
        old = json.loads(repo.setting("iphone_upnp", "") or "{}")
    except ValueError:
        old = {}
    desc = (ops.get("discover") or extaccess.discover)()
    if not desc:
        return False, "الراوتر لا يدعم الفتح التلقائي (UPnP). افتح من الراوتر: البورت %d (TCP) ← %s البورت %d" % (ext, lan, internal)
    url, st = (ops.get("control_url") or extaccess.control_url)(desc)
    if not url:
        return False, "الراوتر لا يعرض خدمة فتح البورتات. افتح يدوياً: البورت %d ← %s:%d" % (ext, lan, internal)
    if old.get("port") and int(old["port"]) != ext and old.get("url"):
        try:
            (ops.get("delete") or extaccess.delete_mapping)(old["url"], old.get("st", st), int(old["port"]))
        except Exception:
            pass                                                   # يسقط وحده بعد انتهاء مدته (ساعتان)
    (ops.get("add") or extaccess.add_mapping)(url, st, ext, lan, internal)
    repo.set_setting("iphone_upnp", json.dumps({"url": url, "st": st, "port": ext, "lan": lan}))
    return True, "تم فتح البورت %d على الراوتر ← %s:%d" % (ext, lan, internal)


def win_open(repo, runner=None):
    """101.0.1: يفتح بورت خادم الآيفون على جدار حماية ويندوز (مع باقي قواعد البرنامج) ← (نجح، رسالة)."""
    from . import netsys, netlink, shield as SH
    if not (netsys.is_windows() or runner):
        return None, "ليس ويندوز"
    port = int(float(setting(repo, "iphone_port") or 8790))
    res = SH.win_apply(repo, netlink.int_port(repo), runner=runner)
    row = next((x for x in res if x[0] == "خادم تطبيق الآيفون"), None)
    if row and row[1]:
        return True, "جدار حماية ويندوز: البورت %d مفتوح" % port
    msg = (row[2] if row else "") or "تعذّر فتح البورت"
    return False, "جدار حماية ويندوز: %s. أو نفّذ في PowerShell كمسؤول: netsh advfirewall firewall add rule name=\"AUREX iPhone\" dir=in action=allow protocol=TCP localport=%d" % (msg, port)


def diagnose(repo, server_running=False, ops=None):
    """101.0.1: فحص الاتصال خطوة بخطوة ← [(الحالة ok/warn/bad/info، العنوان، التفصيل)]."""
    import socket
    from . import extaccess, netsys, netlink, shield as SH
    ops = ops or {}
    rows = []
    add = lambda st, t, d="": rows.append((st, t, d))
    on = setting(repo, "iphone_enabled") == "1"
    ext = int(float(setting(repo, "iphone_ext_port") or 443)); internal = int(float(setting(repo, "iphone_port") or 8790))
    add("ok" if on else "bad", "تطبيق الآيفون مفعّل", "" if on else "اضغط «حفظ وتشغيل»")
    listening = server_running
    if not listening:
        try:
            (ops.get("connect") or (lambda h, p: socket.create_connection((h, p), timeout=2).close()))("127.0.0.1", internal)
            listening = True
        except Exception:
            listening = False
    add("ok" if listening else "bad", "الخادم يستقبل على البورت %d" % internal,
        "" if listening else "البورت %d قد يكون مستعملاً من برنامج آخر: غيّر «بورت البرنامج» ثم «حفظ وتشغيل»" % internal)
    runner = ops.get("runner")
    if netsys.is_windows() or runner:
        try:
            st = SH.win_status(netlink.int_port(repo), runner=runner, iphone_port=internal)
            row = next((x for x in st if x[0] == "خادم تطبيق الآيفون"), None)
            okw = bool(row and row[2] == "مفتوح")
            add("ok" if okw else "bad", "جدار حماية ويندوز يسمح بالبورت %d" % internal, "" if okw else "اضغط «حفظ وتشغيل» والبرنامج يعمل كمسؤول")
        except Exception as e:
            add("warn", "جدار حماية ويندوز", str(e)[:100])
    d = domain(repo)
    pub = (ops.get("public_ip") or extaccess.public_ip)()
    add("ok" if pub else "bad", "عنوان الإنترنت للشركة", pub or "تعذّر معرفته: تحقق من الإنترنت")
    if d:
        try:
            resolved = (ops.get("resolve") or socket.gethostbyname)(d)
        except Exception:
            resolved = ""
        if not resolved:
            add("bad", "الاسم %s" % d, "لا يشير لأي عنوان: تأكد من الاسم والرمز في DuckDNS")
        elif pub and resolved != pub:
            add("bad", "الاسم %s" % d, "يشير إلى %s وعنوان الشركة %s: اضغط «حفظ وتشغيل» لتحديثه" % (resolved, pub))
        else:
            add("ok", "الاسم %s" % d, "يشير إلى %s" % resolved)
    else:
        add("bad", "الاسم الثابت", "اكتب الاسم الثابت من DuckDNS")
    wan = ""
    if netlink.mt_on(repo):
        try:
            mt = netlink._mt(repo, ops.get("mt_factory"))
            okm = netlink.mt_iphone_ok(repo, mt)
            add("ok" if okm else "bad", "تحويل البورت %d على المايكروتك" % ext, "" if okm else "اضغط «حفظ وتشغيل» فيُضاف التحويل")
            try:
                addrs = mt._req("GET", "ip/address") or []
                wan = next((str(a.get("address", "")).split("/")[0] for a in addrs if extaccess.classify_ip(str(a.get("address", "")).split("/")[0]) != "private"), "")
            except Exception:
                wan = ""
        except ValueError as e:
            add("bad", "الدخول على المايكروتك", str(e)[:120])
    else:
        try:
            u = json.loads(repo.setting("iphone_upnp", "") or "{}")
        except ValueError:
            u = {}
        if u.get("port") and int(u["port"]) == ext:
            add("ok", "تحويل البورت %d على الراوتر" % ext, "فُتح تلقائياً (UPnP)")
            try:
                wan = (ops.get("router_ip") or extaccess.router_external_ip)(u["url"], u["st"])
            except Exception:
                wan = ""
        else:
            add("warn", "تحويل البورت %d على الراوتر" % ext, "لم يُفتح تلقائياً: تأكد أنه محوّل يدوياً إلى %s:%d" % ((netsys.lan_ips() or ["عنوان السيرفر"])[0], internal))
    kind = extaccess.classify_ip(wan) if wan else ""
    if kind == "cgnat" or (kind == "private" and wan):
        add("bad", "عنوان الراوتر من الإنترنت %s" % wan,
            "ليس عنواناً حقيقياً (إنترنت مشترك أو راوتر قبل الراوتر): لا يصل أي اتصال من الخارج. اطلب من مزوّد الإنترنت عنوان IP حقيقياً أو حوّل البورت على الراوتر الأول")
    elif wan and pub and wan != pub:
        add("warn", "عنوان الراوتر %s يختلف عن عنوان الإنترنت %s" % (wan, pub), "قد يكون هناك راوتر آخر قبل هذا الراوتر")
    ci = cert_info(repo)
    add("ok" if ci["trusted"] else "bad", "شهادة الأمان", ("موثوقة حتى %s" % ci["expires"]) if ci["trusted"] else "لم تصدر بعد: اضغط «حفظ وتشغيل»")
    if d:
        try:
            okr, ms = (ops.get("reach") or extaccess.test_reach)("%s:%d" % (d, ext))
        except Exception:
            okr, ms = False, None
        add("ok" if okr else "warn", "الوصول إلى %s:%d" % (d, ext),
            ("وصل خلال %s ms" % ms) if okr else "لم يصل من داخل الشبكة. جرّب الرابط من آيفون على بيانات الجوال: بعض الراوترات لا تسمح بالوصول للعنوان الخارجي من الداخل")
    return rows


def router_renew(repo):
    from . import extaccess
    if setting(repo, "iphone_enabled") != "1":
        return
    try:
        u = json.loads(repo.setting("iphone_upnp", "") or "{}")
        if u.get("url") and extaccess.lan_http_url(u["url"]):
            extaccess.add_mapping(u["url"], u["st"], u["port"], u["lan"], int(float(setting(repo, "iphone_port") or 8790)))
    except Exception:
        pass
