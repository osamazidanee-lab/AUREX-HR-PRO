"""ربط تطبيق الجوال (OZ_HR Mobile) بالبرنامج: خادم HTTPS محلي + اقتران بكود + توقيع كل طلب.

الأمان (طبقات):
  1) التشفير: HTTPS بشهادة ذاتية؛ التطبيق يثبّت بصمتها (تصل في رمز QR) فلا يمكن اعتراضها.
  2) الاقتران: كود من 8 أرقام، صالح 5 دقائق ولمرة واحدة، قفل بعد 5 محاولات خاطئة، وموافقة صريحة من المدير على الكمبيوتر.
  3) سرّ لكل جهاز لا يُرسل بعد الاقتران: كل طلب يُوقَّع (HMAC-SHA256 + وقت + nonce) فلا يُعاد استخدامه ولا يُنسخ.
  4) جدار حماية: شبكات خاصة فقط افتراضياً، حد طلبات لكل عنوان، وحظر مؤقت بعد محاولات فاشلة.
  5) إلغاء أي جهاز فوراً، وكل عملية كتابة تُسجَّل في سجل التدقيق.
لا علاقة لهذه الوحدة بالتفعيل/الترخيص إطلاقاً (لا تقرأ ولا تكتب أي شيء منه).
"""
import copy, hashlib, hmac, ipaddress, json, os, secrets, socket, ssl, threading, time
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from . import attendance as A
from . import appctl, errands, phonebox, summary
from . import punchkinds as PK

API = "/api/v1"
CODE_TTL, PAIR_TTL, SKEW = 300, 180, 120
MAX_BODY = 64 * 1024
CERT_APP_SHA256 = "25c39549d32b78cac18539f24be7e8dd953d27fa145b9afc6a94e4f9032fbbcb"   # بصمة شهادة توقيع تطبيق OZ_HR Mobile الرسمي


def app_cert_ok(cert):
    if not CERT_APP_SHA256:
        return True
    c = (cert or "").lower().encode()
    return any(hmac.compare_digest(c, x.lower().encode()) for x in (CERT_APP_SHA256,) if x)


def unscoped(repo, scope=None):
    """نسخة سطحية من المستودع بنطاق أقسام مستقل (None = كل الموظفين). repo.scope يضبطه البرنامج لمستخدم سطح المكتب
    الحالي، فلا يجوز أن يحجب موظفي الأقسام الأخرى عن خادم الجوال وتيليجرام والتنبيهات (تعمل بخيوط أخرى).
    لا نغيّر repo.scope مؤقتاً (غير آمن مع الخيوط)؛ النسخة تتشارك اتصال القاعدة وذاكرة فك التشفير نفسها."""
    if getattr(repo, "scope", None) == scope:
        return repo
    r = copy.copy(repo); r.scope = scope
    return r


class ApiError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg); self.status, self.msg = status, msg


def data_dir():
    d = os.environ.get("ZK_DESK_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4")
    os.makedirs(d, exist_ok=True)
    return d


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1)); return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def public_ip(opener=None):
    """يكتشف عنوان IP الخارجي لهذا الإنترنت (يحتاج اتصالاً). يرجع نصاً أو يرمي ValueError."""
    import urllib.request
    last = None
    for url in ("https://api.ipify.org", "https://ipv4.icanhazip.com"):
        try:
            raw = (opener or (lambda u: urllib.request.urlopen(u, timeout=8).read()))(url)
            ip = (raw.decode() if isinstance(raw, bytes) else str(raw)).strip()
            ipaddress.ip_address(ip)
            return ip
        except Exception as e:
            last = e
    raise ValueError("تعذّر معرفة العنوان الخارجي (تحقق من الإنترنت): %s" % str(last)[:60])


def clean_host(h):
    """يقبل IP أو اسم نطاق فقط (يرفض الروابط والمسافات والرموز)."""
    h = (h or "").strip()
    if not h:
        return ""
    try:
        ipaddress.ip_address(h); return h
    except ValueError:
        pass
    import re
    if re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+", h):
        return h.lower()
    raise ValueError("العنوان غير صالح: اكتب IP أو اسم نطاق فقط")


def ensure_cert(d=None):
    """شهادة TLS ذاتية (تُنشأ مرة واحدة). ترجع (مسار الشهادة، مسار المفتاح، بصمة SHA-256 بالهيكس)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    d = d or data_dir(); cp, kp = os.path.join(d, "mobile_cert.pem"), os.path.join(d, "mobile_key.pem")
    if not (os.path.exists(cp) and os.path.exists(kp)):
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "OZ_HR")])
        now = datetime.utcnow()
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=3650)).sign(key, hashes.SHA256()))
        with open(kp, "wb") as f:
            f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        try:
            os.chmod(kp, 0o600)
        except OSError:
            pass
        with open(cp, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))
    from cryptography.hazmat.primitives.serialization import Encoding
    with open(cp, "rb") as f:
        der = x509.load_pem_x509_certificate(f.read()).public_bytes(Encoding.DER)
    return cp, kp, hashlib.sha256(der).hexdigest()


def is_private(ip, allow_public=False):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if allow_public:
        return True
    return a.is_private or a.is_loopback or a.is_link_local or a in ipaddress.ip_network("100.64.0.0/10")   # 100.64/10 = Tailscale


def sign(secret, method, path, ts, nonce, body=b""):
    msg = "\n".join([method.upper(), path, str(ts), nonce, hashlib.sha256(body).hexdigest()]).encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


class State:
    """حالة الخادم: الأكواد، طلبات الاقتران، الأجهزة، حدود الطلبات والحظر."""
    def __init__(self, repo, now=time.time):
        self.repo, self.now = repo, now
        self.lock = threading.RLock()
        self.code, self.code_exp, self.code_bad, self.locked_until = "", 0, 0, 0
        self.pending = {}                # pair_id -> {name, dev, ip, exp, secret_poll, status, device_id, secret}
        self.nonces = {}                 # nonce -> expiry
        self.hits, self.fails, self.blocked = {}, {}, {}
        self.emp_qr = {}                 # token -> {eid, exp} لتفعيل تطبيق حضور الموظف بمسح QR من البرنامج

    @property
    def repo(self):
        """المستودع بلا نطاق أقسام مستخدم سطح المكتب: الخادم يخدم كل الموظفين."""
        return unscoped(self._repo)

    @repo.setter
    def repo(self, r):
        self._repo = r

    # ---------- الأجهزة (تُحفظ في الإعدادات؛ أسرارها مشفّرة بمفتاح القاعدة)
    def devices(self):
        try:
            return json.loads(self.repo.setting("mobile_devices", "{}"))
        except ValueError:
            return {}

    def _save(self, devs):
        self.repo.set_setting("mobile_devices", json.dumps(devs, ensure_ascii=False))

    def revoke(self, did):
        with self.lock:
            devs = self.devices()
            if did in devs:
                devs[did]["active"] = False; self._save(devs); self.repo.set_secret("mdev_" + did, "")
        if did in devs:
            self.repo.audit("mobile", "إلغاء ربط جهاز: %s" % devs[did]["name"])

    # ---------- جوالات الموظفين لتسجيل الدخول/الخروج (صفحة /checkin — منفصلة عن تطبيق المدير أعلاه)
    def emp_devices(self):
        try:
            return json.loads(self.repo.setting("mobile_emp_devices", "{}"))
        except ValueError:
            return {}

    def _save_emp(self, devs):
        self.repo.set_setting("mobile_emp_devices", json.dumps(devs, ensure_ascii=False))

    def emp_pair(self, code, pin, dev, ip):
        """ربط جوال الموظف بسجله مباشرة (بلا موافقة يدوية — الرمز الشخصي الصحيح هو نفسه التفويض)،
        بنفس قفل محاولات الكود الخاطئ (self.fail) المستعمل لباقي نقاط النهاية."""
        eid = self.repo.check_employee_pin(code, pin)
        if eid is None:
            self.fail(ip); raise ApiError(403, "رقم الموظف أو الرمز الشخصي غير صحيح")
        e = self.repo.employee(eid)
        did, secret = secrets.token_hex(6), secrets.token_urlsafe(32)
        with self.lock:
            devs = self.emp_devices()
            devs[did] = {"emp_id": eid, "name": e["name"], "dev": (dev or "")[:64], "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "last_seen": "", "ip": ip, "active": True}
            self._save_emp(devs); self.repo.set_secret("medev_" + did, secret)
        self.repo.audit("mobile", "ربط جوال حضور للموظف: %s" % e["name"])
        return {"emp_device_id": did, "secret": secret, "name": e["name"]}

    def emp_qr_token(self, eid):
        """رمز تفعيل جوال حضور لمرة واحدة (صالح 10 دقائق) يولّده المدير من تطبيق سطح المكتب لموظف محدَّد
        ويظهره كرمز QR؛ مسح الموظف للرمز بتطبيق الحضور هو نفسه التفويض (بلا حاجة لإدخال رمز شخصي)."""
        t = self.now()
        with self.lock:
            for k in [k for k, v in self.emp_qr.items() if v["exp"] < t]:
                self.emp_qr.pop(k)
            token = secrets.token_urlsafe(24)
            self.emp_qr[token] = {"eid": eid, "exp": t + 600}
            return token

    def emp_pair_qr(self, token, dev, app_cert, ip):
        """ربط تطبيق حضور الموظف (APK) عبر رمز QR يولَّده المدير — بديل مسار الرمز الشخصي emp_pair()،
        بنفس التحقق من بصمة توقيع التطبيق الرسمي المستعمل بالاقتران العادي (مفتاح التوقيع نفسه لكلا التطبيقين)."""
        t = self.now()
        with self.lock:
            for k in [k for k, v in self.emp_qr.items() if v["exp"] < t]:
                self.emp_qr.pop(k)
            info = self.emp_qr.pop(token, None)
        if not info:
            self.fail(ip); raise ApiError(403, "رمز QR غير صالح أو منتهي — ولّد رمزاً جديداً من البرنامج")
        if not app_cert_ok(app_cert):
            self.fail(ip); raise ApiError(403, "نسخة التطبيق غير معتمدة")
        e = self.repo.employee(info["eid"])
        if not e or not e["active"]:
            raise ApiError(404, "الموظف غير موجود أو معطَّل")
        did, secret = secrets.token_hex(6), secrets.token_urlsafe(32)
        with self.lock:
            devs = self.emp_devices()
            devs[did] = {"emp_id": e["id"], "name": e["name"], "dev": (dev or "")[:64], "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "last_seen": "", "ip": ip, "active": True}
            self._save_emp(devs); self.repo.set_secret("medev_" + did, secret)
        self.repo.audit("mobile", "ربط جوال حضور عبر QR للموظف: %s" % e["name"])
        return {"emp_device_id": did, "secret": secret, "name": e["name"]}

    def revoke_emp(self, did):
        with self.lock:
            devs = self.emp_devices()
            if did in devs:
                devs[did]["active"] = False; self._save_emp(devs); self.repo.set_secret("medev_" + did, "")
        if did in devs:
            self.repo.audit("mobile", "إلغاء ربط جوال حضور: %s" % devs[did]["name"])

    def verify_emp(self, method, path, headers, body, ip):
        """نفس آلية verify() (توقيع HMAC + طابع زمني + nonce لمرة واحدة) لكن لجوالات الموظفين
        (X-EmpDevice بدل X-Device، سرّ medev_ بدل mdev_)."""
        did, ts, nonce, sig = (headers.get("X-EmpDevice", ""), headers.get("X-Ts", ""), headers.get("X-Nonce", ""), headers.get("X-Sig", ""))
        try:
            ts = int(ts)
        except ValueError:
            self.fail(ip); raise ApiError(401, "طلب غير موقّع")
        devs = self.emp_devices(); d = devs.get(did)
        secret = self.repo.secret("medev_" + did) if d and d.get("active") else ""
        if not secret or abs(self.now() - ts) > SKEW or len(nonce) < 8 or not sig:
            self.fail(ip); raise ApiError(401, "غير مصرّح")
        if not hmac.compare_digest(sig, sign(secret, method, path, ts, nonce, body)):
            self.fail(ip); raise ApiError(401, "توقيع غير صحيح")
        with self.lock:
            t = self.now()
            for k in [k for k, v in self.nonces.items() if v < t]:
                self.nonces.pop(k)
            if nonce in self.nonces:
                self.fail(ip); raise ApiError(401, "طلب مكرر")
            self.nonces[nonce] = t + 2 * SKEW
            return did, self._touch(self.emp_devices, self._save_emp, did, ip)

    # ---------- الكود
    def new_code(self):
        with self.lock:
            self.code = "%08d" % secrets.randbelow(10 ** 8); self.code_exp = self.now() + CODE_TTL; self.code_bad = 0
            return self.code

    def pair(self, code, name, dev, app_cert, ip):
        t = self.now()
        with self.lock:
            if t < self.locked_until:
                raise ApiError(429, "الاقتران مقفل مؤقتاً بسبب محاولات خاطئة")
            if not self.code or t > self.code_exp:
                raise ApiError(403, "لا يوجد كود صالح — أنشئ كوداً جديداً من البرنامج")
            if not hmac.compare_digest(str(code), self.code):
                self.code_bad += 1
                if self.code_bad >= 5:
                    self.locked_until = t + 900; self.code = ""
                raise ApiError(403, "الكود غير صحيح")
            if not app_cert_ok(app_cert):
                raise ApiError(403, "نسخة التطبيق غير معتمدة")
            self.code = ""                                   # لمرة واحدة
            pid, poll = secrets.token_hex(8), secrets.token_urlsafe(24)
            self.pending[pid] = {"name": (name or "جوال")[:40], "dev": (dev or "")[:64], "ip": ip, "exp": t + PAIR_TTL, "poll": poll, "status": "pending"}
        self.repo.audit("mobile", "طلب ربط جوال: %s من %s" % (self.pending[pid]["name"], ip))
        return {"pair_id": pid, "poll": poll}

    def pending_list(self):
        t = self.now()
        with self.lock:
            for k in [k for k, v in self.pending.items() if v["exp"] < t]:
                self.pending.pop(k)
            return [{"pair_id": k, "name": v["name"], "ip": v["ip"]} for k, v in self.pending.items() if v["status"] == "pending"]

    def decide(self, pid, ok):
        with self.lock:
            p = self.pending.get(pid)
            if not p or p["status"] != "pending":
                return False
            if not ok:
                p["status"] = "rejected"; return True
            did, secret = secrets.token_hex(6), secrets.token_urlsafe(32)
            devs = self.devices(); devs[did] = {"name": p["name"], "dev": p["dev"], "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "last_seen": "", "ip": p["ip"], "active": True}
            self._save(devs); self.repo.set_secret("mdev_" + did, secret)
            p.update(status="approved", device_id=did, secret=secret)
        self.repo.audit("mobile", "تمت الموافقة على ربط جوال: %s" % p["name"])
        return True

    def poll(self, pid, poll):
        with self.lock:
            p = self.pending.get(pid)
            if not p or not hmac.compare_digest(p["poll"], poll or ""):
                raise ApiError(404, "طلب غير موجود أو انتهى")
            if p["status"] == "approved":
                self.pending.pop(pid); return {"status": "approved", "device_id": p["device_id"], "secret": p["secret"]}     # يُسلَّم مرة واحدة
            if p["status"] == "rejected":
                self.pending.pop(pid); return {"status": "rejected"}
            return {"status": "pending"}

    # ---------- جدار الحماية
    def firewall(self, ip):
        t = self.now()
        if not is_private(ip, self.repo.setting("mobile_public", "0") == "1"):
            raise ApiError(403, "العنوان غير مسموح")
        with self.lock:
            if self.blocked.get(ip, 0) > t:
                raise ApiError(429, "محظور مؤقتاً")
            h = [x for x in self.hits.get(ip, []) if x > t - 60] + [t]; self.hits[ip] = h
            if len(h) > 120:
                raise ApiError(429, "طلبات كثيرة")

    def fail(self, ip):
        t = self.now()
        with self.lock:
            f = [x for x in self.fails.get(ip, []) if x > t - 600] + [t]; self.fails[ip] = f
            if len(f) >= 8:
                self.blocked[ip] = t + 900; self.fails[ip] = []

    # ---------- التحقق من توقيع الطلب
    def verify(self, method, path, headers, body, ip):
        did, ts, nonce, sig = (headers.get("X-Device", ""), headers.get("X-Ts", ""), headers.get("X-Nonce", ""), headers.get("X-Sig", ""))
        try:
            ts = int(ts)
        except ValueError:
            self.fail(ip); raise ApiError(401, "طلب غير موقّع")
        devs = self.devices(); d = devs.get(did)
        secret = self.repo.secret("mdev_" + did) if d and d.get("active") else ""
        if not secret or abs(self.now() - ts) > SKEW or len(nonce) < 8 or not sig:
            self.fail(ip); raise ApiError(401, "غير مصرّح")
        if not hmac.compare_digest(sig, sign(secret, method, path, ts, nonce, body)):
            self.fail(ip); raise ApiError(401, "توقيع غير صحيح")
        with self.lock:
            t = self.now()
            for k in [k for k, v in self.nonces.items() if v < t]:
                self.nonces.pop(k)
            if nonce in self.nonces:
                self.fail(ip); raise ApiError(401, "طلب مكرر")
            self.nonces[nonce] = t + 2 * SKEW
            return did, self._touch(self.devices, self._save, did, ip)

    def _touch(self, load, save, did, ip):
        """يحدّث آخر ظهور للجهاز بقراءة حديثة تحت القفل (لا يكتب فوق اقتران أو إلغاء متزامن).
        إن أُلغي الجهاز بين التحقق والتحديث يُرفض الطلب."""
        with self.lock:
            devs = load(); d = devs.get(did)
            if not d or not d.get("active"):
                raise ApiError(401, "غير مصرّح")
            d["last_seen"] = datetime.now().strftime("%Y-%m-%d %H:%M"); d["ip"] = ip
            try:
                save(devs)
            except Exception:
                pass
            return d


# ---------------------------------------------------------------- بيانات الواجهة
def now_data(repo, day=None):
    day = day or date.today()
    acc = _days_rows(repo, day)
    out = {"date": day.isoformat(), "time": datetime.now().strftime("%H:%M"), "inside": 0, "left": 0, "late": 0, "absent": 0, "absent_list": [], "late_list": [], "left_list": []}
    for emp, drs in sorted(acc.values(), key=lambda x: x[0]["code"]):
        r = drs[0]
        if r["kind"] == "absent":
            out["absent"] += 1; out["absent_list"].append({"name": emp["name"], "code": emp["code"]})
        elif r["first"]:
            if r["last"] != r["first"]:
                out["left"] += 1; out["left_list"].append({"name": emp["name"], "code": emp["code"], "last": r["last"]})
            else:
                out["inside"] += 1
            if r["kind"] == "late" or r["late"]:
                out["late"] += 1; out["late_list"].append({"name": emp["name"], "first": r["first"], "late": r["late"]})
    return out


def _days_rows(repo, day):
    return summary._days_rows(repo, day, day, day)


def employees_data(repo, day=None):
    day = day or date.today(); acc = _days_rows(repo, day); out = []
    for e in repo.employees():
        row = acc.get(e["id"], (e, [{}]))[1][0] if e["id"] in acc else {}
        state = "none"
        if row:
            if row.get("kind") == "absent":
                state = "absent"
            elif row.get("first"):
                state = "late" if row.get("kind") == "late" else ("in" if row["last"] == row["first"] else "left")
            else:
                state = row.get("kind") or "none"
        out.append({"id": e["id"], "code": e["code"], "name": e["name"], "job": e.get("job_title", ""), "state": state})
    return out


def report_data(repo, month):
    rows_e, rows_p, net = [], [], 0.0
    for r in sorted(A.month_all(repo, month), key=lambda x: x["emp"]["code"]):
        s, p = r["s"], r["pay"]
        late = sum(x["late"] for x in r["rows"])
        rows_e.append({"name": r["emp"]["name"], "days": sum(1 for x in r["rows"] if x["kind"] in ("present", "late", "offwork")), "absent": s["absent"], "late_min": late, "ot": s["ot"]})
        rows_p.append({"name": r["emp"]["name"], "gross": p["gross"], "deduct": round(p["deduct"] + p["other_deduct"] + p["ins"] + p["tax"], 2), "loan": p["loan"], "net": p["net"]})
        net += p["net"]
    return {"month": month, "employees": rows_e, "payroll": rows_p, "total_net": round(net, 2)}


def requests_data(repo):
    names = {e["id"]: e["name"] for e in repo.employees(False)}
    return [{"id": l["id"], "kind": repo.LEAVE_KINDS.get(l["kind"], (l["kind"], 0))[0], "emp": names.get(l["emp_id"], "؟"), "start": l["start_d"], "end": l["end_d"], "days": l["days"], "note": l["note"]}
            for l in repo.leaves() if l["status"] == "pending"]


def apk_path():
    return os.path.join(data_dir(), "OZ_HR_Mobile.apk")


def checkin_apk_path():
    return os.path.join(data_dir(), "AUREX_HR_Checkin.apk")


def checkin_status(repo, code):
    """آخر دخول/خروج اليوم لهذا الموظف — تُعرض بصفحة /checkin بعد كل تسجيل."""
    rows = _day_punches(repo, code, date.today())
    return {"count": len(rows), "first": rows[0][11:16] if rows else "", "last": rows[-1][11:16] if rows else ""}


OFFLINE_MAX_AGE, OFFLINE_SKEW = timedelta(hours=48), timedelta(minutes=2)


def event_time(t, now=None):
    """وقت ضغط الموظف دون اتصال (من ساعة الجوال): يُرفض المستقبل وما هو أقدم من يومين."""
    now = now or datetime.now()
    try:
        d = datetime.strptime(str(t)[:19], A.FMT)
    except (ValueError, TypeError):
        raise ApiError(400, "وقت التسجيل غير صالح")
    if d > now + OFFLINE_SKEW:
        raise ApiError(400, "وقت التسجيل في المستقبل — اضبط ساعة الجوال")
    if d < now - OFFLINE_MAX_AGE:
        raise ApiError(400, "التسجيل أقدم من يومين — راجع المدير")
    return d


BREAK_STATES = (PK.BREAK_OUT, PK.BREAK_IN)


def _day_rows(repo, code, day):
    """[(ts, punch, source)] لبصمات اليوم لهذا الموظف، مرتّبة. punch: حالة البصمة (0 عادي، 2/3 استراحة...)."""
    rows = repo.db.q("SELECT ts,punch,source FROM punches WHERE code=? AND ts>=? AND ts<? ORDER BY ts",
                     (str(code), day.isoformat() + " 00:00:00", (day + timedelta(days=1)).isoformat() + " 00:00:00"))
    return [(str(r["ts"])[:19], int(r.get("punch") or 0), r.get("source") or "") for r in rows]


def _day_punches(repo, code, day, io_only=True):
    """أوقات بصمات الدخول/الخروج لليوم. بصمات الاستراحة (حالتا 2 و3) لا تُعدّ دخولاً ولا خروجاً."""
    return [t for t, k, _ in _day_rows(repo, code, day) if not io_only or k not in BREAK_STATES]


def _punch_exists(repo, code, ts):
    return ts in _day_punches(repo, code, datetime.strptime(ts, A.FMT).date(), io_only=False)


def breaks_today(repo, code, day=None):
    """[(بداية، نهاية|None)] لاستراحات اليوم."""
    return PK.pairs([(t, k) for t, k, _ in _day_rows(repo, code, day or date.today()) if k in BREAK_STATES], PK.BREAK_OUT, PK.BREAK_IN)


def break_info(repo, e, now=None):
    """حالة الاستراحة لشاشة الجوال: المفتوحة الآن، والمستعمل، والمتبقي من العدد."""
    now = now or datetime.now(); c = appctl.cfg(repo)
    lst = breaks_today(repo, e["code"], now.date())
    used = 0
    for a, b in lst:
        ta = datetime.strptime(a, A.FMT); tb = datetime.strptime(b, A.FMT) if b else now
        used += max(0, int((tb - ta).total_seconds() // 60))
    op = lst[-1][0] if lst and lst[-1][1] is None else ""
    ends = (datetime.strptime(op, A.FMT) + timedelta(minutes=c["break_min"])).strftime("%H:%M") if op else ""
    return {"open": op[11:16], "open_ts": op, "ends": ends, "count": len(lst), "max_count": c["break_count"], "minutes": c["break_min"],
            "alert": c["break_alert"], "used_min": used, "left": max(0, c["break_count"] - len(lst))}


def do_break(repo, eid, action, data=None):
    """بدء استراحة (start) أو الرجوع منها (end) من جوال الموظف. تُحفظ كبصمة بحالة 2/3 مثل مفاتيح أجهزة ZKTeco."""
    e = repo.employee(eid)
    if not e or not e["active"]:
        raise ApiError(404, "الموظف غير موجود أو معطَّل")
    t = (data or {}).get("t")
    when = event_time(t) if t else datetime.now()
    if t and not appctl.can(repo, eid, "offline"):
        raise ApiError(403, "التسجيل دون اتصال غير مفعّل لحسابك")
    info = break_info(repo, e, when)
    if action == "start":
        if not appctl.can(repo, eid, "break"):
            raise ApiError(403, "الاستراحة غير مفعّلة لحسابك")
        if day_state(repo, e["code"], when.date()) != "in":
            raise ApiError(409, "سجّل دخولك أولاً")
        if info["open"]:
            raise ApiError(409, "أنت في استراحة الآن")
        er = errands.latest(repo, eid, when)
        if er and er["status"] == "out":
            raise ApiError(409, "أنت خارج بإذن — سجّل رجوعك أولاً")
        if info["left"] <= 0:
            raise ApiError(409, "استنفدت استراحات اليوم (%d)" % info["max_count"])
        state, label = PK.BREAK_OUT, "بدء استراحة"
    elif action == "end":
        if not info["open"]:
            raise ApiError(409, "لا توجد استراحة مفتوحة")
        state, label = PK.BREAK_IN, "رجوع من الاستراحة"
    else:
        raise ApiError(400, "إجراء غير معروف")
    taken = set(_day_punches(repo, e["code"], when.date(), io_only=False))
    if taken:
        when = max(when, datetime.strptime(max(taken), A.FMT) + timedelta(seconds=1))   # بعد آخر بصمة دائماً، بلا تصادم بالثانية نفسها
    ts = when.strftime(A.FMT)
    repo.add_punches(0, [(e["code"], ts, 0, state)], "mobile-offline" if t else "mobile")
    repo.audit("mobile", "%s من جوال الموظف: %s" % (label, e["name"]))
    return {"ok": True, "name": e["name"], "time": ts[11:16], **emp_day(repo, e)}


def _once_a_day(repo, code, day, when):
    """دخول واحد وخروج واحد باليوم: لا تكرار. الثالثة، أو الثانية خلال دقيقة من الأولى، تُرفض."""
    ts = _day_punches(repo, code, day)
    if len(ts) >= 2:
        raise ApiError(409, "سجّلت دخولك وخروجك اليوم — لا يُسمح بتكرار التسجيل")
    if ts and abs((when - datetime.strptime(ts[0], A.FMT)).total_seconds()) < 60:
        raise ApiError(409, "تم تسجيل الدخول للتو — انتظر دقيقة قبل تسجيل الخروج")


def do_checkin(repo, eid, data=None):
    """بصمة من جوال الموظف. مع المفتاح t = تسجيل محفوظ دون اتصال (وقت الضغط من الجوال، مصدره mobile-offline
    ويظهر للمدير بعلامة مراجعة). التكرار آمن: نفس (الموظف، الوقت) لا يُسجَّل مرتين."""
    e = repo.employee(eid)
    if not e or not e["active"]:
        raise ApiError(404, "الموظف غير موجود أو معطَّل")
    ok, why = phonebox.geo_check(repo, (data or {}).get("g"))
    if not ok:
        raise ApiError(403, "لا يمكن التسجيل: " + why)
    if why:
        repo.audit("mobile", "تنبيه موقع: %s — %s" % (e["name"], why))
    t = (data or {}).get("t")
    if t and not appctl.can(repo, eid, "offline"):
        raise ApiError(403, "التسجيل دون اتصال غير مفعّل لحسابك")
    if break_info(repo, e)["open"] and not t:
        raise ApiError(409, "أنت في استراحة — سجّل رجوعك من الاستراحة أولاً")
    if t:
        d = event_time(t)
        ts = d.strftime(A.FMT)
        if not _punch_exists(repo, e["code"], ts):
            _once_a_day(repo, e["code"], d.date(), d)
        repo.add_punches(0, [(e["code"], ts, 0, 0)], "mobile-offline")
        errands.close_on_punch(repo, eid, d)
        repo.audit("mobile", "تسجيل بصمة دون اتصال من جوال الموظف: %s — وقت الضغط %s — وصل %s" % (e["name"], ts, datetime.now().strftime("%Y-%m-%d %H:%M")))
        return {"ok": True, "name": e["name"], "time": ts[11:16], "offline": True, **emp_day(repo, e)}
    _once_a_day(repo, e["code"], date.today(), datetime.now())
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    repo.add_punches(0, [(e["code"], now, 0, 0)], "mobile")
    errands.close_on_punch(repo, eid)
    repo.audit("mobile", "تسجيل بصمة عبر صفحة الجوال: %s" % e["name"])
    return {"ok": True, "name": e["name"], "time": now[11:16], **emp_day(repo, e)}


def day_state(repo, code, day=None):
    """none: لم يحضر. in: على رأس عمله. out: سجّل خروجه (بصمتان بينهما دقيقة فأكثر، كما يحسبها محرك الحضور).
    بصمات الاستراحة لا تُحسب هنا."""
    ts = _day_punches(repo, code, day or date.today())
    if not ts:
        return "none"
    gap = datetime.strptime(ts[-1], A.FMT) - datetime.strptime(ts[0], A.FMT)
    return "out" if gap.total_seconds() >= 60 else "in"


def day_events(repo, e):
    """الخط الزمني لليوم لشاشة السجل: دخول، خروج بإذن، عودة، خروج. off=True للتسجيل الذي وصل دون اتصال."""
    today = date.today()
    rows = [{"ts": t, "source": src} for t, k, src in _day_rows(repo, e["code"], today) if k not in BREAK_STATES]
    ev = []
    for a, b in breaks_today(repo, e["code"], today):
        ev.append({"k": "break_out", "t": a[11:16], "label": "بدء استراحة", "off": False})
        if b:
            ev.append({"k": "break_in", "t": b[11:16], "label": "رجوع من الاستراحة", "off": False})
    if rows:
        ev.append({"k": "in", "t": str(rows[0]["ts"])[11:16], "label": "تسجيل دخول", "off": rows[0].get("source") == "mobile-offline"})
        last = rows[-1]
        if (datetime.strptime(str(last["ts"])[:19], A.FMT) - datetime.strptime(str(rows[0]["ts"])[:19], A.FMT)).total_seconds() >= 60:
            ev.append({"k": "out", "t": str(last["ts"])[11:16], "label": "تسجيل خروج", "off": last.get("source") == "mobile-offline"})
    er = errands.latest(repo, e["id"])
    if er:
        if er["out_ts"]:
            ev.append({"k": "errand_out", "t": er["out_ts"][11:16], "label": "خروج بإذن — %s" % er["place"], "off": False})
        if er["back_ts"]:
            ev.append({"k": "errand_back", "t": er["back_ts"][11:16], "label": "عودة من الإذن", "off": False})
    ev.sort(key=lambda x: x["t"])
    return ev


def emp_shift(repo, e):
    """بداية ونهاية وردية اليوم (لعدّاد الساعات والتذكيرات بالتطبيق)."""
    try:
        shifts = {x["id"]: x for x in repo.shifts()}
        dflt = next((x for x in shifts.values() if x["active"]), None)
        pats = {x["id"]: x for x in repo.patterns()}
        sh = A.resolver(e, shifts, pats, dflt)(date.today())
        if sh:
            return {"shift_start": str(sh.get("start_t", ""))[:5], "shift_end": str(sh.get("end_t", ""))[:5]}
    except Exception:
        pass
    return {"shift_start": "", "shift_end": ""}


def emp_day(repo, e):
    """كل ما تحتاجه شاشة تطبيق الموظف."""
    return {**checkin_status(repo, e["code"]), "state": day_state(repo, e["code"]), "errand": errands.public(errands.latest(repo, e["id"])), "events": day_events(repo, e),
            **emp_shift(repo, e), "brk": break_info(repo, e), **appctl.payload(repo, e["id"]), "now": datetime.now().strftime(A.FMT)}


def errand_request(repo, e, data, need_in=True):
    """طلب إذن خروج بكل قيود الإدارة (مفتاح الخدمة، الاستراحة، أقصى مدة، الحد الشهري، الموافقة التلقائية).
    مشترك بين تطبيق الجوال وتيليجرام (need_in=False هناك: الطلب قد يسبق الحضور). يرجع رقم الطلب."""
    eid = e["id"]
    if not appctl.can(repo, eid, "errand"):
        raise ApiError(403, "الخروج بإذن غير مفعّل لحسابك")
    if need_in and day_state(repo, e["code"]) == "none":
        raise ValueError("سجّل حضورك أولاً")
    if break_info(repo, e)["open"]:
        raise ValueError("أنت في استراحة — سجّل رجوعك أولاً")
    c = appctl.cfg(repo); now = datetime.now()
    exp = str(data.get("expected", "")).strip()
    if c["errand_max_min"] and len(exp) == 5 and exp[2] == ":" and exp.replace(":", "").isdigit():
        mins = int(exp[:2]) * 60 + int(exp[3:]) - (now.hour * 60 + now.minute)
        if mins > c["errand_max_min"]:
            raise ValueError("أقصى مدة للإذن %d دقيقة" % c["errand_max_min"])
    if c["errand_month_max"]:
        n = repo.db.one("SELECT COUNT(*) AS n FROM errands WHERE emp_id=? AND day LIKE ? AND status IN ('pending','approved','out','done')", (eid, now.strftime("%Y-%m") + "%"))
        if int((n or {}).get("n") or 0) >= c["errand_month_max"]:
            raise ValueError("وصلت الحد الشهري للأذونات (%d)" % c["errand_month_max"])
    rid = errands.request(repo, eid, data.get("kind", ""), data.get("place", ""), data.get("expected", ""), data.get("note", ""))
    if not c["errand_approval"]:
        errands.decide(repo, rid, True, "تلقائي (لا يحتاج موافقة)")
    return rid


def do_errand(repo, eid, action, data):
    """طلب مشوار أو بدؤه أو الرجوع منه أو إلغاؤه، من جوال الموظف."""
    e = repo.employee(eid)
    if not e or not e["active"]:
        raise ApiError(404, "الموظف غير موجود أو معطَّل")
    try:
        if action == "request":
            errand_request(repo, e, data)
        else:
            if action == "start" and break_info(repo, e)["open"]:
                raise ValueError("أنت في استراحة — سجّل رجوعك أولاً")
            when = None
            if data.get("t") and action in ("start", "back"):
                if not appctl.can(repo, eid, "offline"):
                    raise ApiError(403, "التسجيل دون اتصال غير مفعّل لحسابك")
                when = event_time(data["t"])
                er = errands.latest(repo, eid, when)
                if action == "back" and er and er.get("out_ts") and when.strftime(A.FMT) < str(er["out_ts"])[:19]:
                    raise ValueError("وقت الرجوع قبل وقت الخروج")
            errands.move(repo, eid, action, when)
    except ValueError as ex:
        raise ApiError(400, str(ex))
    repo.audit("mobile", "مشوار (%s) من جوال الموظف: %s" % (action, e["name"]))
    return {"ok": True, **emp_day(repo, e)}


def do_leave_request(repo, eid, data):
    e = repo.employee(eid)
    if not e or not e["active"]:
        raise ApiError(404, "الموظف غير موجود أو معطَّل")
    mine = repo.leaves(eid)
    if sum(1 for x in mine if x["status"] == "pending") >= 3:
        raise ApiError(429, "لديك 3 طلبات معلّقة، انتظر الرد عليها")
    a, b = str(data.get("start", "")), str(data.get("end", ""))
    try:
        if len(a) != 10 or len(b) != 10 or (datetime.strptime(b, "%Y-%m-%d") - datetime.strptime(a, "%Y-%m-%d")).days > 90:
            raise ValueError("تحقق من التواريخ (90 يوماً كحد أقصى)")
        if any(x["status"] != "rejected" and x["start_d"] <= b and a <= x["end_d"] for x in mine):
            raise ValueError("يوجد طلب أو إجازة بنفس الفترة")
        repo.add_leave(eid, str(data.get("kind", "")), a, b, note=str(data.get("note", ""))[:200])
    except ValueError as ex:
        raise ApiError(400, str(ex))
    repo.audit("mobile", "طلب إجازة من جوال الموظف: %s (%s → %s)" % (e["name"], a, b))
    return {"ok": True}


def do_loan_request(repo, eid, data):
    from . import hrx
    e = repo.employee(eid)
    if not e or not e["active"]:
        raise ApiError(404, "الموظف غير موجود أو معطَّل")
    try:
        hrx.add_loan_request(repo, eid, data.get("amount"), data.get("months"), data.get("note", ""))
    except (ValueError, TypeError) as ex:
        raise ApiError(400, str(ex) if isinstance(ex, ValueError) else "بيانات غير صالحة")
    repo.audit("mobile", "طلب سلفة من جوال الموظف: %s" % e["name"])
    return {"ok": True}


def do_phone_request(repo, eid, what, data):
    e = repo.employee(eid)
    if not e or not e["active"]:
        raise ApiError(404, "الموظف غير موجود أو معطَّل")
    try:
        if what == "ack":
            phonebox.ack(repo, eid, data.get("id"))
        elif what == "fix":
            phonebox.add_fix(repo, e, data.get("day"), data.get("t"), data.get("kind"), data.get("reason"))
            repo.audit("mobile", "طلب تصحيح بصمة من جوال الموظف: %s" % e["name"])
        elif what == "swap":
            phonebox.add_swap(repo, e, data.get("with"), data.get("day"), data.get("note"))
            repo.audit("mobile", "طلب تبديل وردية من جوال الموظف: %s" % e["name"])
        elif what == "ask":
            phonebox.add_ask(repo, e, data.get("kind"), data.get("subject"), data.get("body"))
            repo.audit("mobile", "طلب للإدارة من جوال الموظف: %s" % e["name"])
        elif what == "fixes":
            return {"fixes": phonebox.fixes(repo, emp_id=eid)[-8:], "swaps": phonebox.swaps(repo, emp_id=eid)[-8:], "asks": phonebox.asks(repo, emp_id=eid)[-8:]}
    except (ValueError, TypeError) as ex:
        raise ApiError(400, str(ex))
    return {"ok": True}


def emp_month(repo, eid, month=None):
    """ملخص حضور الموظف لشهر + حالة كل يوم لتقويم التطبيق."""
    month = month or date.today().strftime("%Y-%m")
    try:
        datetime.strptime(month, "%Y-%m")
    except (ValueError, TypeError):
        raise ApiError(400, "شهر غير صالح")
    res = A.month_all(repo, month, eid)
    if not res:
        raise ApiError(404, "لا توجد بيانات")
    r = res[0]; s = r["s"]
    kinds = {"present": "g", "late": "y", "absent": "r", "leave": "l", "unpaid": "l", "off": "o", "offwork": "g", "holiday": "o", "incomplete": "y"}
    days = [{"d": int(str(row["date"])[8:10]) or i + 1, "k": kinds.get(row["kind"], "")} for i, row in enumerate(r["rows"])]
    return {"month": month, "present": s["present"], "absent": s["absent"], "late_days": s["late_days"], "leave_days": s["leave_days"],
            "work_days": s["work_days"], "hours": s["hours"], "ot": s["ot"], "days": days}


def emp_leaves(repo, eid):
    ent, used, left = repo.annual_balance(eid, date.today().year)
    items = [{"id": x["id"], "kind": repo.LEAVE_KINDS.get(x["kind"], (x["kind"], True))[0], "start": x["start_d"], "end": x["end_d"], "days": x["days"], "status": x["status"]}
             for x in repo.leaves(eid)[:15]]
    return {"entitled": ent, "used": used, "left": left, "items": items}


def emp_payslip(repo, eid, month=None):
    from . import hrx, summary
    if repo.setting("mobile_payslip", "1") != "1":
        raise ApiError(403, "عرض الراتب على الجوال غير مفعّل من الإدارة")
    month = month or date.today().strftime("%Y-%m")
    try:
        datetime.strptime(month, "%Y-%m")
    except (ValueError, TypeError):
        raise ApiError(400, "شهر غير صالح")
    c = summary.employee_card(repo, eid, month)
    if not c:
        raise ApiError(404, "لا توجد بيانات")
    reqs = [{"amount": r["amount"], "months": r["months"], "status": r["status"], "created": r["created"][:10]}
            for st in ("pending", "approved", "rejected") for r in hrx.loan_requests(repo, st) if r["emp_id"] == eid][:8]
    return {"month": month, "name": c["name"], "contract": c["contract"], "base_due": c["base_due"], "allow": c["allow"], "ot_pay": c["ot_pay"], "bonus": c["bonus"],
            "deduct": c["deduct_other"], "installment": c["loan_installment"], "remaining": c["loan_remaining"],
            "net": c["net"], "requests": reqs}


def emp_inbox(repo, eid, internal=True):
    """إشعارات الموظف: قرارات المدير على طلباته، تعميم الشركة، وتذكير بنسيان الخروج أمس."""
    out = []
    cut = (date.today() - timedelta(days=14)).isoformat()
    for x in repo.leaves(eid):
        if x["status"] != "pending" and str(x.get("created", ""))[:10] >= cut:
            out.append({"i": "✅" if x["status"] == "approved" else "❌", "t": "%s طلب إجازتك (%s → %s)" % ("وافق المدير على" if x["status"] == "approved" else "رفض المدير", x["start_d"], x["end_d"]), "d": str(x.get("created", ""))[:10]})
    from . import hrx
    for st, ok in (("approved", True), ("rejected", False)):
        for r in hrx.loan_requests(repo, st):
            if r["emp_id"] == eid and str(r.get("created", ""))[:10] >= cut:
                out.append({"i": "💰" if ok else "❌", "t": "%s طلب سلفتك (%s)" % ("وافق المدير على" if ok else "رفض المدير", r["amount"]), "d": str(r["created"])[:10]})
    e = repo.employee(eid)
    y = date.today() - timedelta(days=1)
    ts = _day_punches(repo, e["code"], y) if e else []
    if len(ts) == 1:
        out.append({"i": "⏰", "t": "لم تسجّل خروجك أمس — راجع المدير", "d": y.isoformat()})
    for x in phonebox.fixes(repo, emp_id=eid):
        if x["status"] != "pending" and x["created"][:10] >= cut:
            out.append({"i": "✅" if x["status"] == "approved" else "❌", "t": "%s طلب تصحيح بصمتك (%s %s)" % ("اعتُمد" if x["status"] == "approved" else "رُفض", x["day"], x["t"]), "d": x["created"][:10]})
    for x in phonebox.swaps(repo, emp_id=eid):
        if x["status"] != "pending" and x["created"][:10] >= cut:
            out.append({"i": "🔁" if x["status"] == "approved" else "❌", "t": "%s طلب تبديل الوردية مع %s" % ("اعتُمد" if x["status"] == "approved" else "رُفض", x["with"]), "d": x["created"][:10]})
    for x in phonebox.asks(repo, emp_id=eid):
        if x["status"] != "pending" and x["created"][:10] >= cut:
            out.append({"i": "✅" if x["status"] == "approved" else "❌", "t": "%s طلبك للإدارة: %s%s" % ("قُبل" if x["status"] == "approved" else "رُفض", x["subject"], (" — " + x["reply"]) if x.get("reply") else ""), "d": x["created"][:10]})
    note = repo.setting("mobile_notice", "").strip()
    if note:
        out.insert(0, {"i": "📣", "t": note[:300], "d": repo.setting("mobile_notice_day", "")})
    out.sort(key=lambda z: z["d"], reverse=True)
    return {"items": out[:20], "broadcasts": phonebox.broadcasts_for(repo, e, internal)}


CHECKIN_PAGE = """<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>AUREX HR PRO — تسجيل حضور</title>
<style>
  :root{--bg:#f5f8ff;--card:#ffffff;--txt:#1e293b;--muted:#64748b}
  *{box-sizing:border-box} body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
    background:linear-gradient(135deg,#eef4ff,#f3eeff);font-family:'Segoe UI',Tahoma,sans-serif;color:var(--txt);padding:16px}
  .card{background:#ffffff;border:1px solid #dbe4f5;border-radius:18px;padding:28px 22px;
    width:100%;max-width:380px;text-align:center;box-shadow:0 10px 30px rgba(37,99,235,.15)}
  h1{font-size:20px;margin:0 0 4px;color:var(--txt)} .sub{color:var(--muted);font-size:13px;margin:0 0 20px}
  select{width:100%;padding:12px;margin:8px 0;border-radius:10px;background:#f8faff;color:var(--txt);font-size:16px}
  input{width:100%;padding:12px;margin:8px 0;border-radius:10px;border:1px solid #c7d7fe;
    background:#f8faff;color:var(--txt);font-size:16px;text-align:center}
  button{width:100%;padding:13px;margin:8px 0;border:none;border-radius:12px;font-size:16px;font-weight:700;cursor:pointer}
  .primary{background:linear-gradient(135deg,#7c3aed,#2563eb);color:#fff}
  .in{background:#16a34a;color:#fff} .out{background:#dc2626;color:#fff}
  .msg{margin-top:14px;font-size:14px;min-height:20px} .ok{color:#059669} .err{color:#e11d48} .loan{background:#d97706;color:#fff}
  .name{font-size:17px;font-weight:700;margin-bottom:2px} .times{color:var(--muted);font-size:13px;margin-bottom:16px}
  a.reset{color:var(--muted);font-size:12px;display:block;margin-top:14px;text-decoration:underline;cursor:pointer}
</style></head><body>
<div class="card" id="card"></div>
<script>
const API="/api/v1";
const store={get:k=>localStorage.getItem(k),set:(k,v)=>localStorage.setItem(k,v),del:k=>localStorage.removeItem(k)};
const $ = sel => document.querySelector(sel);
function render(html){ $("#card").innerHTML = html; }
function esc(v){ return String(v==null?"":v).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }
function buf2hex(b){return [...new Uint8Array(b)].map(x=>x.toString(16).padStart(2,"0")).join("")}
async function hmac(secret, msg){
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), {name:"HMAC", hash:"SHA-256"}, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, enc.encode(msg));
  return buf2hex(sig);
}
async function sha256hex(bytes){ return buf2hex(await crypto.subtle.digest("SHA-256", bytes)); }

async function signedFetch(path, bodyObj, extraHeaders){
  const body = bodyObj ? JSON.stringify(bodyObj) : "";
  const bodyBytes = new TextEncoder().encode(body);
  const ts = Math.floor(Date.now()/1000);
  const nonce = buf2hex(crypto.getRandomValues(new Uint8Array(12)));
  const bodyHash = await sha256hex(bodyBytes);
  const msg = ["POST", path, ts, nonce, bodyHash].join("\\n");
  const sig = await hmac(store.get("mh_secret"), msg);
  const headers = Object.assign({"Content-Type":"application/json","X-Ts":String(ts),"X-Nonce":nonce,"X-Sig":sig}, extraHeaders||{});
  const r = await fetch(path, {method:"POST", headers, body});
  const j = await r.json().catch(()=>({}));
  if(!r.ok) throw new Error(j.error || ("خطأ " + r.status));
  return j;
}

// بوابة بصمة/وجه الجوال نفسه قبل أي تسجيل: نسجّل مفتاح أمان بمصادقة المنصّة (Face ID / بصمة الجهاز) مرة
// واحدة عند الربط، ثم نطلب تأكيده (يفتح نفس شاشة البصمة/الوجه) قبل كل تسجيل — بلا أي اتصال بجهاز البصمة
// الفعلي بالمكتب (غير ممكن تقنياً من متصفح)، لكنه يربط كل تسجيل بجهاز هذا الموظف تحديداً + بصمته/وجهه هو
// بالذات لفتح الجوال، كما طلب المستخدم.
async function biometricRegister(name){
  if(!window.PublicKeyCredential) return null;
  try{
    const cred = await navigator.credentials.create({publicKey:{
      challenge: crypto.getRandomValues(new Uint8Array(32)),
      rp:{name:"AUREX HR PRO"}, user:{id:crypto.getRandomValues(new Uint8Array(16)), name:name, displayName:name},
      pubKeyCredParams:[{type:"public-key",alg:-7},{type:"public-key",alg:-257}],
      authenticatorSelection:{authenticatorAttachment:"platform", userVerification:"required"}, timeout:60000
    }});
    return cred ? buf2hex(cred.rawId) : null;
  }catch(e){ return null; }
}
async function biometricVerify(credIdHex){
  if(!window.PublicKeyCredential || !credIdHex) return true;   // لا دعم بالجهاز/المتصفح: تخطَّ البوابة بدل تعطيل الصفحة بالكامل
  try{
    const id = new Uint8Array(credIdHex.match(/.{2}/g).map(h=>parseInt(h,16)));
    await navigator.credentials.get({publicKey:{challenge:crypto.getRandomValues(new Uint8Array(32)),
      allowCredentials:[{type:"public-key", id}], userVerification:"required", timeout:60000}});
    return true;
  }catch(e){ return false; }
}

function screenPair(err){
  render(`
    <h1>AUREX HR PRO</h1><p class="sub">تسجيل حضور وانصراف بالجوال — أدخل رقم موظفك ورمزك الشخصي أول مرة فقط</p>
    <input id="code" placeholder="رقم الموظف" inputmode="numeric">
    <input id="pin" placeholder="الرمز الشخصي" inputmode="numeric" type="password" maxlength="8">
    <button class="primary" onclick="doPair()">ربط هذا الجوال</button>
    <div class="msg ${err?'err':''}">${esc(err)}</div>`);
}
window.doPair = async function(){
  const code = $("#code").value.trim(), pin = $("#pin").value.trim();
  if(!code || !pin) return screenPair("أدخل رقم الموظف والرمز الشخصي");
  try{
    const r = await fetch(API+"/pair/emp", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({code, pin, dev:navigator.userAgent.slice(0,60)})});
    const j = await r.json();
    if(!r.ok) return screenPair(j.error || "تعذّر الربط");
    store.set("mh_id", j.emp_device_id); store.set("mh_secret", j.secret); store.set("mh_name", j.name);
    const credId = await biometricRegister(j.name);
    if(credId) store.set("mh_cred", credId);
    screenMain();
  }catch(e){ screenPair("تعذّر الاتصال بالبرنامج"); }
};

function screenMain(msg, ok){
  render(`
    <h1>AUREX HR PRO</h1>
    <div class="name">👋 ${esc(store.get("mh_name"))}</div>
    <div class="times" id="times">جاري التحميل...</div>
    <button class="in" onclick="punch()">✅ تسجيل حضور</button>
    <button class="out" onclick="punch()">⏹ تسجيل انصراف</button>
    <button class="primary" onclick="screenLeave()">📅 طلب إجازة</button>
    <button class="loan" onclick="screenLoan()">💰 طلب سلفة</button>
    <div class="msg ${ok===false?'err':ok===true?'ok':''}">${esc(msg)}</div>
    <a class="reset" onclick="doReset()">فصل هذا الجوال</a>`);
  refreshTimes();
}
window.screenLeave = function(err){
  render(`
    <h1>طلب إجازة</h1>
    <select id="kind"><option value="annual">سنوية</option><option value="sick">مرضية</option><option value="emergency">طارئة</option><option value="unpaid">بدون راتب</option><option value="other">أخرى</option></select>
    <p class="sub">من</p><input id="from" type="date">
    <p class="sub">إلى</p><input id="to" type="date">
    <input id="note" placeholder="ملاحظة (اختياري)" maxlength="200">
    <button class="primary" onclick="sendLeave()">إرسال الطلب</button>
    <div class="msg ${err?'err':''}" id="lmsg"></div>
    <a class="reset" onclick="screenMain()">رجوع</a>`);
  if(err) $("#lmsg").textContent = err;
};
window.sendLeave = async function(){
  const body = {kind:$("#kind").value, start:$("#from").value, end:$("#to").value, note:$("#note").value};
  if(!body.start || !body.end) return screenLeave("حدّد تاريخ البداية والنهاية");
  try{ await signedFetch(API+"/checkin/leave", body, {"X-EmpDevice": store.get("mh_id")}); screenMain("أُرسل طلب الإجازة، بانتظار موافقة الإدارة", true); }
  catch(e){ screenLeave(e.message); }
};
window.screenLoan = function(err){
  render(`
    <h1>طلب سلفة</h1>
    <input id="amount" type="number" min="1" inputmode="decimal" placeholder="المبلغ">
    <input id="months" type="number" min="1" max="36" inputmode="numeric" placeholder="على كم شهر؟">
    <input id="lnote" placeholder="السبب (اختياري)" maxlength="200">
    <button class="primary" onclick="sendLoan()">إرسال الطلب</button>
    <div class="msg ${err?'err':''}" id="lmsg"></div>
    <a class="reset" onclick="screenMain()">رجوع</a>`);
  if(err) $("#lmsg").textContent = err;
};
window.sendLoan = async function(){
  const body = {amount:Number($("#amount").value), months:parseInt($("#months").value,10), note:$("#lnote").value};
  if(!body.amount || !body.months) return screenLoan("أدخل المبلغ وعدد الأشهر");
  try{ await signedFetch(API+"/checkin/loan", body, {"X-EmpDevice": store.get("mh_id")}); screenMain("أُرسل طلب السلفة، بانتظار موافقة الإدارة", true); }
  catch(e){ screenLoan(e.message); }
};
window.doReset = function(){ store.del("mh_id"); store.del("mh_secret"); store.del("mh_name"); store.del("mh_cred"); screenPair(); };
async function refreshTimes(){
  try{ const j = await signedFetch(API+"/checkin_status", null, {"X-EmpDevice": store.get("mh_id")});
    $("#times").textContent = j.first ? ("أول حضور " + j.first + (j.last!==j.first? " — آخر بصمة " + j.last : "")) : "لا توجد بصمة اليوم بعد"; }catch(e){}
}
window.punch = async function(){
  render_loading();
  const credOk = await biometricVerify(store.get("mh_cred"));
  if(!credOk){ screenMain("تعذّر التحقق ببصمة/وجه الجوال — حاول مجدداً", false); return; }
  try{
    const j = await signedFetch(API+"/checkin", {}, {"X-EmpDevice": store.get("mh_id")});
    screenMain("تم تسجيل الوقت " + j.time + " ✓", true);
  }catch(e){ screenMain(e.message, false); }
};
function render_loading(){ const t=$("#times"); if(t) t.textContent = "⏳ ..."; }

if(store.get("mh_secret")) screenMain(); else screenPair();
</script>
</body></html>"""


def need(repo, eid, svc):
    """الخادم يرفض أي خدمة لم يسمح بها المدير، حتى لو أُرسل الطلب من خارج التطبيق."""
    if not appctl.can(repo, eid, svc):
        raise ApiError(403, "خدمة «%s» غير مفعّلة لحسابك — راجع الإدارة" % appctl.SVC_AR.get(svc, svc))


def emp_team(repo, eid):
    """«فريقي» للمشرف: حالة زملاء القسم اليوم."""
    me = repo.employee(eid)
    out = []
    if not me or not me.get("dept_id"):            # مشرف بلا قسم: لا فريق (لا يرى كل الموظفين)
        return {"items": [], "in": 0, "total": 0}
    for x in repo.employees(False):
        if not x["active"] or x["id"] == eid or x.get("dept_id") != me.get("dept_id"):
            continue
        st_ = day_state(repo, x["code"]); er = errands.latest(repo, x["id"]); br = break_info(repo, x)
        lab = {"none": "لم يحضر", "in": "على رأس عمله", "out": "انصرف"}[st_]
        if br["open"]:
            st_, lab = "break", "في استراحة منذ " + br["open"]
        elif er and er["status"] == "out":
            st_, lab = "errand", "خارج بإذن منذ " + er["out_ts"][11:16]
        out.append({"name": x["name"], "state": st_, "label": lab, "first": checkin_status(repo, x["code"])["first"]})
    order = {"in": 0, "break": 1, "errand": 2, "none": 3, "out": 4}
    out.sort(key=lambda z: (order.get(z["state"], 9), z["name"]))
    return {"items": out[:200], "in": sum(1 for z in out if z["state"] in ("in", "break", "errand")), "total": len(out)}


DASH_TTL = 12 * 3600
DASH_MAX_FAILS = 5


def dash_allowed(u):
    """لوحة المدير: مدير النظام، أو من يملك صلاحية تقارير الدوام."""
    from zkapp import security
    return (u.get("perms") or "") == "*" or "reports" in security.user_perms(u)


def dash_route(st, method, path, body, headers, ip, J):
    """لوحة المدير على الجوال (100.10.1): صفحة + دخول بحساب مستخدم البرنامج + بيانات اليوم."""
    from . import dashdata, perms
    from zkapp import security
    if method == "GET" and path in ("/dash", "/dash/"):
        return 200, "text/html; charset=utf-8", dashdata.DASH_HTML.encode("utf-8")
    if method == "POST" and path == "/dash/login":
        try:
            data = json.loads(body.decode("utf-8")) if body else {}
        except ValueError:
            raise ApiError(400, "JSON غير صالح")
        u = str(data.get("u", "")).strip().lower()[:64]; pw = str(data.get("p", ""))[:256]
        if security.locked("dash:" + u, "daship:" + ip):
            raise ApiError(429, "محاولات كثيرة — حاول بعد دقائق")
        r = st.repo.db.one("SELECT * FROM users WHERE username=? AND active=1", (u,))
        r = dict(r) if r else None
        if r and perms.lock_minutes(r.get("locked_until")):          # نفس قفل الحساب في دخول البرنامج
            raise ApiError(429, "الحساب مقفل مؤقتاً بسبب محاولات دخول خاطئة")
        if not r or not security.check_pw(pw, r["pass_hash"]):
            security.fail("dash:" + u, "daship:" + ip); st.fail(ip)
            if r:                                                       # 5 محاولات خاطئة = قفل 15 دقيقة (مثل البرنامج)
                fc = int(r.get("fail_count") or 0) + 1
                lock = (datetime.now() + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M") if fc >= DASH_MAX_FAILS else ""
                try:
                    st.repo.db.x("UPDATE users SET fail_count=?, locked_until=? WHERE id=?", (0 if lock else fc, lock, r["id"]))
                except Exception:
                    pass
                if lock:
                    try:
                        from . import protect
                        protect.record_incident("قفل حساب «%s» بعد %d محاولات دخول خاطئة (لوحة الجوال)" % (u, fc))
                    except Exception:
                        pass
            raise ApiError(401, "بيانات الدخول غير صحيحة")
        if not perms.hours_ok(r.get("login_hours")):
            raise ApiError(403, "حسابك مسموح له بالدخول فقط بين %s" % str(r.get("login_hours")).replace("-", " و "))
        if not dash_allowed(r):
            raise ApiError(403, "هذا الحساب لا يملك صلاحية تقارير الدوام")
        security.ok_login("dash:" + u, "daship:" + ip)
        try:
            st.repo.db.x("UPDATE users SET fail_count=0, locked_until='' WHERE id=?", (r["id"],))
        except Exception:
            pass
        tok = secrets.token_urlsafe(32)
        with st.lock:
            t = st.now(); st.dash = {k: v for k, v in getattr(st, "dash", {}).items() if v["exp"] > t}
            st.dash[tok] = {"uid": r["id"], "user": u, "exp": t + DASH_TTL}
        try:
            st.repo.audit("mobile", "دخول لوحة المدير على الجوال: %s من %s" % (u, ip))
        except Exception:
            pass
        return J({"token": tok, "user": r.get("full_name") or u})
    if method == "GET" and path == "/dash/data":
        tok = headers.get("X-Dash", "")
        with st.lock:
            ses = getattr(st, "dash", {}).get(tok)
        if not ses or ses["exp"] < st.now():
            raise ApiError(401, "انتهت الجلسة — ادخل من جديد")
        r = st.repo.db.one("SELECT * FROM users WHERE id=? AND active=1", (ses["uid"],))
        if not r or not dash_allowed(dict(r)):
            raise ApiError(401, "الحساب لم يعد مسموحاً")
        return J(dashdata.today_summary(unscoped(st.repo, perms.scope(dict(r)))))   # نطاق أقسام مستخدم اللوحة نفسه، لا مستخدم سطح المكتب
    raise ApiError(404, "غير موجود")


def handle(st, method, raw_path, body, headers, ip):
    """يعالج طلباً ويرجع (status, content_type, bytes). كل الأخطاء ApiError."""
    st.firewall(ip)
    u = urlparse(raw_path); path, q = u.path, {k: v[0] for k, v in parse_qs(u.query).items()}
    J = lambda o, s=200: (s, "application/json; charset=utf-8", json.dumps(o, ensure_ascii=False).encode("utf-8"))
    if st.repo.setting("mobile_enabled", "0") != "1":
        raise ApiError(503, "الربط غير مفعّل")
    if method == "GET" and path == API + "/ping":
        return J({"ok": True, "app": "OZ_HR"})
    if method == "GET" and path == "/checkin":
        return 200, "text/html; charset=utf-8", CHECKIN_PAGE.encode("utf-8")
    if path.startswith("/dash"):
        return dash_route(st, method, path, body, headers, ip, J)
    try:
        data = json.loads(body.decode("utf-8")) if body else {}
    except ValueError:
        raise ApiError(400, "JSON غير صالح")
    if method == "POST" and path == API + "/pair":
        try:
            return J(st.pair(str(data.get("code", "")), str(data.get("name", "")), str(data.get("dev", "")), str(data.get("cert", "")), ip))
        except ApiError:
            st.fail(ip); raise
    if method == "POST" and path == API + "/pair/status":
        return J(st.poll(str(data.get("pair_id", "")), str(data.get("poll", ""))))
    if method == "POST" and path == API + "/pair/emp":                # emp_pair يعدّ المحاولة الخاطئة بنفسه (مرة واحدة)
        return J(st.emp_pair(str(data.get("code", "")), str(data.get("pin", "")), str(data.get("dev", "")), ip))
    if method == "POST" and path == API + "/pair/emp/qr":
        return J(st.emp_pair_qr(str(data.get("token", "")), str(data.get("dev", "")), str(data.get("cert", "")), ip))
    if method == "POST" and path == API + "/checkin":
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        return J(do_checkin(st.repo, info["emp_id"], data))
    if method == "POST" and path in (API + "/checkin/break/start", API + "/checkin/break/end"):
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        with st.lock:
            return J(do_break(st.repo, info["emp_id"], path.rsplit("/", 1)[1], data))
    if method == "POST" and path == API + "/checkin/team":
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        need(st.repo, info["emp_id"], "team")
        return J(emp_team(st.repo, info["emp_id"]))
    if method == "POST" and path == API + "/checkin/leave":
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        need(st.repo, info["emp_id"], "leave")
        return J(do_leave_request(st.repo, info["emp_id"], data))
    if method == "POST" and path in (API + "/checkin/ack", API + "/checkin/fix", API + "/checkin/swap", API + "/checkin/ask", API + "/checkin/fixes"):
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        what = path.rsplit("/", 1)[1]
        if what in ("fix", "swap", "ask"):
            need(st.repo, info["emp_id"], what)
        return J(do_phone_request(st.repo, info["emp_id"], path.rsplit("/", 1)[1], data))
    if method == "POST" and path == API + "/checkin/inbox":
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        return J(emp_inbox(st.repo, info["emp_id"], is_private(ip)))
    if method == "POST" and path in (API + "/checkin/month", API + "/checkin/leaves", API + "/checkin/payslip"):
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        need(st.repo, info["emp_id"], {"month": "month", "leaves": "leave", "payslip": "payslip"}[path.rsplit("/", 1)[1]])
        fn = {"month": emp_month, "leaves": emp_leaves, "payslip": emp_payslip}[path.rsplit("/", 1)[1]]
        return J(fn(st.repo, info["emp_id"], *([data.get("month")] if path.rsplit("/", 1)[1] in ("month", "payslip") else [])))
    if method == "POST" and path == API + "/checkin/loan":
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        need(st.repo, info["emp_id"], "loan")
        return J(do_loan_request(st.repo, info["emp_id"], data))
    if method == "POST" and path == API + "/checkin_status":
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        e = st.repo.employee(info["emp_id"])
        if not e:
            return J({"count": 0, "first": "", "last": "", "state": "none", "errand": None})
        return J(emp_day(st.repo, e))
    if method == "POST" and path in tuple(API + "/checkin/errand" + x for x in ("", "/start", "/back", "/cancel")):
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        action = "request" if path.endswith("/errand") else path.rsplit("/", 1)[1]
        with st.lock:                      # يمنع طلبين متزامنين من فتح مشوارين
            return J(do_errand(st.repo, info["emp_id"], action, data))
    if method == "GET" and path == API + "/checkin/app/version":
        st.verify_emp(method, raw_path, headers, body, ip)
        p = checkin_apk_path()
        return J({"version": st.repo.setting("mobile_checkin_apk_version", ""), "size": os.path.getsize(p) if os.path.exists(p) else 0,
                  "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else ""})
    if method == "GET" and path == API + "/checkin/app/apk":
        st.verify_emp(method, raw_path, headers, body, ip)
        p = checkin_apk_path()
        if not os.path.exists(p):
            raise ApiError(404, "لا يوجد تحديث منشور")
        return 200, "application/vnd.android.package-archive", open(p, "rb").read()
    did, dev = st.verify(method, raw_path, headers, body, ip)
    repo = st.repo
    if method == "GET" and path == API + "/now":
        return J(now_data(repo))
    if method == "GET" and path == API + "/employees":
        return J(employees_data(repo))
    if method == "GET" and path.startswith(API + "/employees/"):
        try:
            eid = int(path.rsplit("/", 1)[1])
        except ValueError:
            raise ApiError(400, "رقم غير صالح")
        c = summary.employee_card(repo, eid, q.get("month") or date.today().strftime("%Y-%m"))
        if not c:
            raise ApiError(404, "غير موجود")
        return J(c)
    if method == "GET" and path == API + "/reports/monthly":
        return J(report_data(repo, q.get("month") or date.today().strftime("%Y-%m")))
    if method == "GET" and path == API + "/errands":
        return J(errands.board(repo))
    if method == "POST" and path.startswith(API + "/errands/"):
        try:
            rid = int(path.rsplit("/", 1)[1])
        except ValueError:
            raise ApiError(400, "رقم غير صالح")
        act = data.get("action")
        if act not in ("approve", "reject"):
            raise ApiError(400, "إجراء غير معروف")
        if not errands.decide(repo, rid, act == "approve", "mobile:" + dev["name"]):
            return J({"ok": True, "already": True})
        repo.audit("mobile", "%s مشوار #%d من جوال %s" % ("موافقة على" if act == "approve" else "رفض", rid, dev["name"]))
        return J({"ok": True})
    if method == "GET" and path == API + "/requests":
        return J(requests_data(repo))
    if method == "POST" and path.startswith(API + "/requests/"):
        try:
            lid = int(path.rsplit("/", 1)[1])
        except ValueError:
            raise ApiError(400, "رقم غير صالح")
        act = data.get("action")
        if act not in ("approve", "reject"):
            raise ApiError(400, "إجراء غير معروف")
        l = next((x for x in repo.leaves() if x["id"] == lid), None)
        if not l or l["status"] != "pending":
            return J({"ok": True, "already": True})               # idempotent: مُعالج سابقاً
        repo.set_leave_status(lid, "approved" if act == "approve" else "rejected", "mobile:" + dev["name"])
        repo.audit("mobile", "%s طلب إجازة #%d من جوال %s" % ("موافقة على" if act == "approve" else "رفض", lid, dev["name"]))
        return J({"ok": True})
    if method == "GET" and path == API + "/app/version":
        p = apk_path()
        return J({"version": repo.setting("mobile_apk_version", ""), "size": os.path.getsize(p) if os.path.exists(p) else 0,
                  "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else ""})
    if method == "GET" and path == API + "/app/apk":
        p = apk_path()
        if not os.path.exists(p):
            raise ApiError(404, "لا يوجد تحديث منشور")
        return 200, "application/vnd.android.package-archive", open(p, "rb").read()
    raise ApiError(404, "غير موجود")


class _H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 10
    server_version = "OZ_HR"
    sys_version = ""

    def log_message(self, *a):
        pass

    def _do(self, method):
        st = self.server.state
        try:
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise ApiError(400, "Content-Length غير صالح")
            if n < 0 or n > MAX_BODY:
                raise ApiError(413, "كبير")
            body = self.rfile.read(n) if n else b""
            code, ctype, out = handle(st, method, self.path, body, self.headers, self.client_address[0])
        except ApiError as e:
            code, ctype, out = e.status, "application/json; charset=utf-8", json.dumps({"error": e.msg}, ensure_ascii=False).encode("utf-8")
        except Exception:
            code, ctype, out = 500, "application/json", b'{"error":"internal"}'
        self.send_response(code)
        for k, v in (("Content-Type", ctype), ("Content-Length", str(len(out))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                     ("Referrer-Policy", "no-referrer"), ("Connection", "close")):
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(out)

    def do_GET(self):
        self._do("GET")

    def do_POST(self):
        self._do("POST")


class _TLSServer(ThreadingHTTPServer):
    """مقبس الاستماع عادي؛ مصافحة TLS تتم داخل خيط كل اتصال وبمهلة، فاتصال خامل واحد لا يجمّد الخادم."""
    daemon_threads = True
    ctx = None
    HANDSHAKE_TIMEOUT = 10

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(self.HANDSHAKE_TIMEOUT)
            request = self.ctx.wrap_socket(request, server_side=True)
        except (OSError, ValueError):              # ssl.SSLError فرع من OSError
            self.shutdown_request(request)
            return
        super().process_request_thread(request, client_address)


class Server:
    def __init__(self, repo, port=8787):
        self.repo, self.port, self.state, self.httpd, self.thread = repo, port, State(repo), None, None
        self.fingerprint = ""

    def start(self):
        if self.httpd:
            return
        cp, kp, self.fingerprint = ensure_cert()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.minimum_version = ssl.TLSVersion.TLSv1_2; ctx.load_cert_chain(cp, kp)
        h = _TLSServer(("0.0.0.0", self.port), _H); h.state = self.state; h.ctx = ctx
        self.httpd = h; self.thread = threading.Thread(target=h.serve_forever, daemon=True); self.thread.start()

    def stop(self):
        if self.httpd:
            self.httpd.shutdown(); self.httpd.server_close(); self.httpd = None

    def _hosts(self, mode):
        """mode: lan = العنوان الداخلي فقط، ext = العنوان الخارجي فقط، auto = الداخلي ثم الخارجي احتياطياً."""
        x = self.repo.setting("mobile_external", "")
        if mode == "lan":
            return {"h": lan_ip()}
        if mode == "ext":
            if not x:
                raise ValueError("اكتب العنوان الخارجي أولاً (خيارات متقدمة).")
            return {"h": x}
        d = {"h": lan_ip()}
        if x:
            d["x"] = x                       # عنوان خارجي احتياطي: يجرّبه التطبيق إن لم يجد الكمبيوتر على الشبكة المحلية
        return d

    def qr_payload(self, code, mode="auto"):
        d = {"v": 1, **self._hosts(mode), "p": self.port, "c": code, "f": self.fingerprint}
        return json.dumps(d, separators=(",", ":"))

    def qr_payload_emp(self, token, mode="auto"):
        """نفس شكل qr_payload() لكن لتطبيق حضور الموظف (مفتاح ec بدل c — رمز تفعيل وليس كود اقتران)."""
        d = {"v": 1, **self._hosts(mode), "p": self.port, "ec": token, "f": self.fingerprint}
        return json.dumps(d, separators=(",", ":"))
