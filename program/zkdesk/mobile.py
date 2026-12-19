"""ربط تطبيق الجوال (OZ_HR Mobile) بالبرنامج: خادم HTTPS محلي + اقتران بكود + توقيع كل طلب.

الأمان (طبقات):
  1) التشفير: HTTPS بشهادة ذاتية؛ التطبيق يثبّت بصمتها (تصل في رمز QR) فلا يمكن اعتراضها.
  2) الاقتران: كود من 8 أرقام، صالح 5 دقائق ولمرة واحدة، قفل بعد 5 محاولات خاطئة، وموافقة صريحة من المدير على الكمبيوتر.
  3) سرّ لكل جهاز لا يُرسل بعد الاقتران: كل طلب يُوقَّع (HMAC-SHA256 + وقت + nonce) فلا يُعاد استخدامه ولا يُنسخ.
  4) جدار حماية: شبكات خاصة فقط افتراضياً، حد طلبات لكل عنوان، وحظر مؤقت بعد محاولات فاشلة.
  5) إلغاء أي جهاز فوراً، وكل عملية كتابة تُسجَّل في سجل التدقيق.
لا علاقة لهذه الوحدة بالتفعيل/الترخيص إطلاقاً (لا تقرأ ولا تكتب أي شيء منه).
"""
import copy, gzip, hashlib, hmac, ipaddress, json, os, re, secrets, socket, ssl, sys, threading, time, unicodedata
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from . import attendance as A
from . import appctl, errands, phonebox, shield as SH, summary
from . import punchkinds as PK
from . import perms as _perms
from . import fieldperms

API = "/api/v1"
CODE_TTL, PAIR_TTL, SKEW = 300, 180, 120
DELIVER_TTL = 120          # 100.43.1: نتيجة الموافقة/الرفض بتضل تنسلّم للجوال دقيقتين (لو ضاع الرد الأول ما بيضيع الربط)
CLOCK_MAX = 7 * 86400      # 100.43.1: أكبر فرق ساعة بين الجوال والكمبيوتر منتعلّمه (أسبوع)
MAX_BODY = 64 * 1024
PRUNE_EVERY, PRUNE_MAX, PAIR_IPB_MAX = 60, 20000, 4096   # 100.37.1: تنظيف قواميس العناوين بالذاكرة
GZIP_MIN = 700                       # 100.36.0: ضغط الردود الأكبر من هذا الحجم
REQ_DEADLINE = 20                    # 100.39.1: ثانية: أقصى مدة لاستلام طلب كامل (أو إرسال الرد) — ضد الاتصالات اللي «بتنقّط» البيانات
FLOOD_PER_MIN = 120                  # طلبات بالدقيقة لكل عنوان (أو لكل جوال مربوط)
FLOOD_NAT_PER_MIN = 2400             # 100.39.1: سقف عنوان واحد لكل الجوالات المربوطة وراه (راوتر الشركة/NAT الساعة 8 الصبح)
CERT_APP_SHA256 = "25c39549d32b78cac18539f24be7e8dd953d27fa145b9afc6a94e4f9032fbbcb"   # بصمة شهادة توقيع تطبيق OZ_HR Mobile الرسمي


def ceq(a, b):
    """100.37.1: مقارنة ثابتة الزمن كبايتات — compare_digest على نص فيه حرف غير ASCII يرمي TypeError (خطأ 500)."""
    return hmac.compare_digest(str(a if a is not None else "").encode("utf-8"), str(b if b is not None else "").encode("utf-8"))


def app_cert_ok(cert):
    if not CERT_APP_SHA256:
        return True
    c = (cert or "").lower().encode()
    return any(hmac.compare_digest(c, x.lower().encode()) for x in (CERT_APP_SHA256,) if x)


def unscoped(repo, scope=None):
    """نسخة سطحية من المستودع بنطاق أقسام مستقل (None = كل الموظفين). repo.scope يضبطه البرنامج لمستخدم سطح المكتب
    الحالي، فلا يجوز أن يحجب موظفي الأقسام الأخرى عن خادم الجوال وتيليجرام والتنبيهات (تعمل بخيوط أخرى).
    لا نغيّر repo.scope مؤقتاً (غير آمن مع الخيوط)؛ النسخة تتشارك اتصال القاعدة وذاكرة فك التشفير نفسها."""
    if scope is None and getattr(repo, "_mobile_view", False):
        return repo
    r = copy.copy(repo)
    try:
        r.scope = scope; r._mobile_view = scope is None
        r._server_view = True            # 100.41.0: تعديلات هالنسخة من خيوط الخادم ما بترجع لمستخدم سطح المكتب (Repo._who)
        r.fields = None                  # 100.41.0: درجات حقول مستخدم سطح المكتب ما بتنطبق على الخادم (كل رد بيتصفّى بحساب جواله)
    except Exception:
        return repo
    return r


RESET_DIGITS = 8                                            # 100.30.1 (R7): كود استرجاع كلمة سر تطبيق المدير
VC_ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"              # 100.24.0: بدون O/0 و I/1 لتجنّب الخلط
VC_MAX = 3


def new_vcode():
    return "".join(secrets.choice(VC_ALPHA) for _ in range(8))


def norm_vcode(v):
    return "".join(ch for ch in str(v or "").upper() if ch.isalnum())[:8]


UNLINKED_MSG = "تم إلغاء ربط هذا الجوال من برنامج AUREX HR PRO، اطلب من المدير ربطه من جديد"


PIN_MAX_FAILS, PIN_WINDOW, PIN_LOCK = 10, 3600, 3600
PIN_LOCK_MSG = "محاولات خاطئة كثيرة على رقم هذا الموظف، قُفل الربط بالرمز الشخصي مؤقتاً. حاول بعد ساعة أو اطلب رمز QR من الإدارة"


def _pin_fails(repo):
    try:
        d = json.loads(repo.setting("emp_pin_fails", "{}") or "{}")
        return d if isinstance(d, dict) else {}
    except (ValueError, TypeError):
        return {}


def _pin_key(repo, code):
    """100.37.1: مفتاح قفل الرمز الشخصي = معرّف الموظف الفعلي لا النص المكتوب. على SQL Server (ترتيب غير حساس لحالة
    الأحرف) «abc» و«ABC» نفس الموظف، فكان كل شكل يأخذ عدّاداً جديداً. نفس استعلام check_employee_pin تماماً.
    رقم لا يطابق أي موظف = "" (لا عدّاد: لا يوجد من يُحمى، ولا يكبر الإعداد بمفاتيح عشوائية)."""
    c = str(code or "").strip()
    if not c:
        return ""
    try:
        r = repo.db.one("SELECT id FROM employees WHERE code=?", (c,))
    except Exception:
        return "c:" + unicodedata.normalize("NFKC", c).casefold()[:32]      # تعذّر الاستعلام: نص موحَّد على الأقل
    return "e:%s" % r["id"] if r else ""


def _key_locked(d, key, t):
    f = d.get(key) if key else None
    try:
        return max(0, int(float((f or {}).get("until", 0) or 0) - t))
    except (TypeError, ValueError, AttributeError):
        return 0


def pin_locked(repo, code, now=None):
    """ثوانٍ متبقية على قفل الرمز الشخصي لهذا الموظف (0 = غير مقفل)."""
    return _key_locked(_pin_fails(repo), _pin_key(repo, code), now or time.time())


def _save_pin_fails(repo, d, t):
    d = {k: v for k, v in d.items() if isinstance(v, dict) and ((v.get("until") or 0) > t or any(isinstance(x, (int, float)) and x > t - PIN_WINDOW for x in (v.get("n") or [])))}
    try:
        repo.set_setting("emp_pin_fails", json.dumps(d))
    except Exception:
        pass


def check_pin_guarded(repo, code, pin, now=None):
    """100.29.2 (أمان): رقم الموظف + الرمز الشخصي مع قفل لكل موظف (لا لكل عنوان IP/محادثة فقط): 10 محاولات خاطئة
    خلال ساعة على نفس رقم الموظف = قفل ساعة من كل الطرق (الجوال وتيليجرام). قبل هذا كان القفل لكل عنوان أو محادثة
    فقط، فيمكن تخمين رمز من 4 أرقام بتبديل العناوين/المحادثات. يرجع (eid أو None، مقفل؟).
    100.37.1: العدّاد على معرّف الموظف (_pin_key) لا على النص المكتوب، والمحاولة تُحتسب قبل فحص الرمز وتحت
    SHARED_LOCK — كانت الطلبات المتوازية تقرأ نفس العدّاد قبل أن يكتبه أحد فتتجاوز حد العشر محاولات."""
    from .repo import SHARED_LOCK
    t = now or time.time(); key = _pin_key(repo, code)
    if not key:
        return repo.check_employee_pin(code, pin), False
    with SHARED_LOCK:
        d = _pin_fails(repo); f = d.get(key) if isinstance(d.get(key), dict) else {}
        hits = [x for x in (f.get("n") or []) if isinstance(x, (int, float)) and x > t - PIN_WINDOW]
        if _key_locked(d, key, t) or len(hits) >= PIN_MAX_FAILS:
            return None, True
        d[key] = {"n": hits + [t], "until": 0}                       # حجز المحاولة قبل الفحص
        _save_pin_fails(repo, d, t)
    eid = repo.check_employee_pin(code, pin)
    with SHARED_LOCK:
        d = _pin_fails(repo)
        if eid is not None:
            if key in d:
                d.pop(key, None); _save_pin_fails(repo, d, t)
            return eid, False
        f = d.get(key) if isinstance(d.get(key), dict) else {}
        hits = [x for x in (f.get("n") or []) if isinstance(x, (int, float)) and x > t - PIN_WINDOW]
        if t not in hits:                                              # سُجّل نجاح بالتوازي فمُسح الحجز: نحتسب هذا الخطأ من جديد
            hits.append(t); hits.sort()
        locked = len(hits) >= PIN_MAX_FAILS
        d[key] = {"n": [] if locked else hits[-PIN_MAX_FAILS:], "until": (t + PIN_LOCK) if locked else (f.get("until") or 0)}
        _save_pin_fails(repo, d, t)
    if locked:
        try:
            repo.audit("mobile", "قفل الرمز الشخصي لرقم الموظف %s ساعة بعد %d محاولات خاطئة" % (str(code or "").strip()[:32], PIN_MAX_FAILS))
        except Exception:
            pass
    return None, locked


class ApiError(Exception):
    def __init__(self, status, msg, code=""):
        super().__init__(msg); self.status, self.msg, self.code = status, msg, code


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
        from datetime import timezone
        now = datetime.now(timezone.utc)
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


# 100.30.2: «تطبيق الموظف من داخل شبكة الشركة فقط» — تعريف صارم لشبكة الشركة (أضيق من is_private أعلاه):
# بلا 100.64/10 (شبكة مزوّد الخدمة CGNAT/Tailscale، ليست شبكة الشركة) وبلا أي عنوان عام. المدير يضيف شبكات أخرى
# للشركة (فروع/VLAN بعناوين غير مألوفة) من إعداد emp_lan_nets.
LAN_NETS = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "127.0.0.0/8",
                                                   "::1/128", "fc00::/7", "fe80::/10"))
LAN_NET_MIN_PREFIX = {4: 8, 6: 32}                         # شبكة إضافية أوسع من هذا تُهمَل (0.0.0.0/0 كانت ستفتح الإنترنت كله)
LAN_ONLY_CODE = "lan_only"
OUTSIDE_LOG_EVERY = 600                                    # سطر واحد في سجل الحماية لكل عنوان خارجي كل 10 دقائق


def parse_lan_nets(text):
    """نص الشبكات الإضافية (مفصولة بفاصلة/مسافة/سطر) ← (قائمة شبكات صالحة، قائمة المرفوض)."""
    nets, bad = [], []
    for tok in str(text or "").replace("،", ",").replace("؛", ",").replace(";", ",").replace("\n", ",").replace(" ", ",").split(","):
        tok = tok.strip()
        if not tok:
            continue
        try:
            n = ipaddress.ip_network(tok, strict=False)
        except ValueError:
            bad.append(tok); continue
        if n.prefixlen < LAN_NET_MIN_PREFIX[n.version]:
            bad.append(tok); continue
        nets.append(n)
    return nets, bad


def lan_nets(repo):
    """شبكات الشركة الإضافية التي أضافها المدير (emp_lan_nets)."""
    try:
        return tuple(parse_lan_nets(repo.setting("emp_lan_nets", ""))[0])
    except Exception:
        return ()


def is_lan(ip, extra=()):
    """هل العنوان من شبكة الشركة؟ العنوان هو عنوان طرف الاتصال الحقيقي (socket) — لا يُقرأ من أي رأس HTTP.
    الصيغ المضمَّنة ::ffff:a.b.c.d تُفك أولاً (في بايثون 3.11 كانت كلها «خاصة» حتى ::ffff:8.8.8.8)."""
    try:
        a = ipaddress.ip_address(str(ip or "").strip())
    except ValueError:
        return False
    if a.version == 6 and a.ipv4_mapped is not None:
        a = a.ipv4_mapped
    if a.version == 6 and getattr(a, "scope_id", None):
        a = ipaddress.IPv6Address(str(a).split("%", 1)[0])
    return any(a.version == n.version and a in n for n in (*LAN_NETS, *extra))


def emp_path(path):
    """طلبات تطبيق/صفحة حضور الموظف (لا تطبيق المدير): الربط بالرمز الشخصي أو QR، البصمة، الاستراحة، المشاوير،
    الطلبات، كشف الراتب، التوقيع، تحديث التطبيق... كلها تحت /api/v1/checkin* و /api/v1/pair/emp* وصفحة /checkin."""
    return path.startswith("/checkin") or path.startswith(API + "/checkin") or path.startswith(API + "/pair/emp")


def sign(secret, method, path, ts, nonce, body=b""):
    msg = "\n".join([method.upper(), path, str(ts), nonce, hashlib.sha256(body).hexdigest()]).encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


class State:
    """حالة الخادم: الأكواد، طلبات الاقتران، الأجهزة، حدود الطلبات والحظر."""
    def __init__(self, repo, now=time.time):
        repo = unscoped(repo)                                         # 100.29.2: بلا نطاق أقسام مستخدم الكمبيوتر
        self.repo, self.now = repo, now
        self.lock = threading.RLock()
        self.code, self.code_exp, self.code_bad, self.locked_until = "", 0, 0, 0
        self.pending = {}                # pair_id -> {name, dev, ip, exp, secret_poll, status, device_id, secret}
        self.nonces = {}                 # nonce -> expiry
        self.hits, self.fails, self.blocked = {}, {}, {}
        self.resets = {}                 # did -> {asked, code, exp, bad} استرجاع كلمة سر تطبيق المدير
        self.emp_qr = {}                 # token -> {eid, exp, v, bad} لتفعيل تطبيق حضور الموظف بمسح QR من البرنامج
        self.vcode, self.vbad, self.code_user = "", 0, None   # 100.24.0: كود التحقق (8 أحرف) المنفصل عن رمز QR
        self.outside_logged = {}         # 100.30.2: ip -> آخر تسجيل لمحاولة من خارج شبكة الشركة (سجل واحد كل 10 دقائق)
        self.shield = SH.Shield(repo, now)
        self.shield.on_ban = lambda ip, dur, why: _notify(repo, "security", "حظر عنوان IP (%s)" % dur, "%s · %s" % (ip, why))

    # ---------- 100.24.0: كود التحقق
    def vcode_needed(self, ip=None):
        if self.repo.setting("pair_vcode", "1") != "1":
            return False
        if ip is not None and is_private(ip, False) and self.repo.setting("pair_vcode_lan", "1") != "1":
            return False
        return True

    def _check_vcode(self, expect, given, bad, ip):
        """يرجع عدد الأخطاء الجديد أو None إن كان صحيحاً. يرمي ApiError برسالة توضح المحاولات المتبقية."""
        if ceq(norm_vcode(given), expect):                         # 100.37.1: كبايتات (حرف عربي كان يعطي 500)
            return None
        bad += 1; r = self.fail(ip, "vcode", "%d من %d" % (bad, VC_MAX))
        left = VC_MAX - bad
        if left <= 0 or r.get("action") == "ban":
            return -1
        raise ApiError(403, "كود التحقق غير صحيح: %s" % ("بقيت محاولة واحدة، بعدها يُلغى الكود ويُحظر هذا الاتصال" if left == 1 else "بقيت محاولتان"))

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

    # ---------- 100.16.1: استرجاع كلمة سر تطبيق المدير عبر البرنامج (طلب من الجوال ← كود من البرنامج ← إدخاله بالجوال)
    def reset_request(self, did):
        """الجوال (ما زال مرتبطاً وموقّعاً) يطلب الاسترجاع: يظهر الطلب بصفحة «ربط الجوال» ليصدر المدير الكود."""
        t = self.now()
        with self.lock:
            r = self.resets.get(did) or {}
            if r.get("asked") and t - r["asked"] < 20:
                return                                           # لا تكرار خلال ثوانٍ
            self.resets[did] = {"asked": t, "code": "", "exp": 0, "bad": 0}
        self.repo.audit("mobile", "طلب استرجاع كلمة سر التطبيق من جوال: %s" % self.devices().get(did, {}).get("name", did))

    def reset_list(self):
        """طلبات استرجاع لم يُصدر لها كود بعد (تنتهي بعد 30 دقيقة)."""
        t = self.now(); devs = self.devices()
        with self.lock:
            for k in [k for k, v in self.resets.items() if (t > v["exp"] if v.get("code") else t - v.get("asked", t) > 1800)]:
                self.resets.pop(k)
            return [{"did": k, "name": devs.get(k, {}).get("name", k)} for k, v in self.resets.items() if v.get("asked") and not v.get("code")]

    def reset_code(self, did):
        """المدير يصدر كوداً من 8 أرقام لهذا الجوال (100.30.1: كان 6): صالح 10 دقائق ولمرة واحدة. يُعطى لصاحب الجوال
        هاتفياً/وجهاً لوجه. أرقام فقط ليسهل نطقه، وخانة الكود بتطبيق المدير رقمية بلا حد للطول فتقبل الثمانية."""
        devs = self.devices()
        if did not in devs or not devs[did].get("active"):
            return ""
        code = "%0*d" % (RESET_DIGITS, secrets.randbelow(10 ** RESET_DIGITS))
        with self.lock:
            self.resets[did] = {"asked": 0, "code": code, "exp": self.now() + 600, "bad": 0}
        self.repo.audit("mobile", "إصدار كود استرجاع كلمة سر لجوال: %s" % devs[did]["name"])
        return code

    def reset_confirm(self, did, code):
        t = self.now()
        with self.lock:
            r = self.resets.get(did)
            if not r or not r.get("code") or t > r["exp"]:
                raise ApiError(403, "لا يوجد كود استرجاع صالح، اطلب كوداً جديداً من مدير النظام")
            if not ceq("".join(str(code or "").split()).replace("-", ""), r["code"]):     # «1234 5678» كما يُقرأ (100.37.1: كبايتات)
                r["bad"] += 1
                if r["bad"] >= 5:
                    self.resets.pop(did, None); raise ApiError(403, "محاولات كثيرة خاطئة: اطلب كوداً جديداً")
                raise ApiError(403, "الكود غير صحيح")
            self.resets.pop(did, None)                           # لمرة واحدة
        self.repo.audit("mobile", "استُرجعت كلمة سر التطبيق لجوال: %s" % self.devices().get(did, {}).get("name", did))
        return {"ok": True}

    def set_perms(self, did, perms):
        """صلاحيات جوال مدير محدد (None = كل شيء)."""
        with self.lock:
            devs = self.devices()
            if did not in devs:
                return
            devs[did]["perms"] = None if perms is None else [k for k in _MGR_KEYS if k in perms]
            self._save(devs)
        self.repo.audit("mobile", "تعديل صلاحيات جوال: %s" % devs[did]["name"])

    def _touch(self, load, save, did, ip, rtt=None):
        """100.17.1: تحديث «آخر ظهور» لجهاز واحد فقط على نسخة حديثة من القائمة وتحت القفل. قبل هذا كان كل طلب من
        الجوال يحمّل القائمة كاملة ثم يكتبها كاملة — فإن ضغط المدير «إلغاء الربط» بين التحميل والكتابة، رجعت النسخة
        القديمة وظهر الجوال مربوطاً من جديد. يرجع None إن أُلغي ربط الجهاز."""
        from .repo import SHARED_LOCK
        with self.lock, SHARED_LOCK:                             # 100.37.1: نفس قفل حذف الموظف وإلغاء الربط من الشاشة
            devs = load(); d = devs.get(did)
            if not d or not d.get("active"):
                return None
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            # 100.39.1: الكتابة بس إذا تغيّر شي فعلاً (الدقيقة/العنوان/الزمن) — 200 موظف بنفس الدقيقة كانوا يعيدوا
            # كتابة القائمة كاملة بكل طلب ويتزاحموا على قفل القاعدة
            dirty = d.get("last_seen") != now or d.get("ip") != ip
            d["last_seen"] = now; d["ip"] = ip; devs[did] = d
            try:                                                 # 100.36.0: زمن استجابة آخر طلب من هذا الجوال (مللي ثانية)
                r = int(str(rtt or "").strip() or 0)
                if 0 < r < 60000:
                    dirty = dirty or not d.get("rtt")            # الزمن بيتحدّث مع أول كتابة بالدقيقة الجاية
                    d["rtt"] = r
            except ValueError:
                pass
            seen = list(d.get("ips") or [])
            if ip not in seen:                                   # 100.21.0: دخول من عنوان خارجي جديد = إشعار حماية
                d["ips"] = (seen + [ip])[-10:]; dirty = True
                if not is_private(ip, False) and seen:
                    _notify(self.repo, "security", "دخول من عنوان خارجي جديد", "%s · %s" % (d.get("name", ""), ip))
            if dirty:
                try:
                    save(devs)
                except Exception:
                    pass
            return d

    def revoke(self, did):
        with self.lock:
            devs = self.devices()
            if did not in devs:
                return False
            devs[did]["active"] = False; self._save(devs); self.repo.set_secret("mdev_" + did, "")
        self.repo.audit("mobile", "إلغاء ربط جهاز: %s" % devs[did]["name"])
        return True

    # ---------- جوالات الموظفين لتسجيل الدخول/الخروج (صفحة /checkin — منفصلة عن تطبيق المدير أعلاه)
    def emp_devices(self):
        try:
            return json.loads(self.repo.setting("mobile_emp_devices", "{}"))
        except ValueError:
            return {}

    def _save_emp(self, devs):
        self.repo.set_setting("mobile_emp_devices", json.dumps(devs, ensure_ascii=False))

    def _emp_lan_gate(self, ip):
        """100.25.0: ربط جوال الموظف من داخل الشركة فقط (إلا إذا اختار المدير «داخل + خارج»).
        100.30.2: بتعريف is_lan الصارم (بلا 100.64/10) وتسجيل محدود التكرار."""
        from . import netlink
        if netlink.emp_lan_only(self.repo) and not is_lan(ip, lan_nets(self.repo)):
            self.emp_outside(ip, "محاولة ربط جوال موظف")
            raise ApiError(403, netlink.LAN_ONLY_MSG, LAN_ONLY_CODE)

    def emp_outside(self, ip, what):
        """100.30.2: تسجيل محاولة استخدام تطبيق الموظف من خارج شبكة الشركة في سجل جدار الحماية — سطر واحد لكل
        عنوان كل 10 دقائق (التطبيق يكرر طلباته كل دقيقة فلا يُغرق السجل). لا حظر: موظف في بيته ليس مهاجماً، والحظر
        يبقى لمحاولات الدخول الخاطئة فقط (fail)."""
        t = self.now()
        with self.lock:
            last = self.outside_logged.get(ip)
            if last is not None and t - last < OUTSIDE_LOG_EVERY:
                return False
            if len(self.outside_logged) > 512:
                self.outside_logged = {k: v for k, v in self.outside_logged.items() if t - v < OUTSIDE_LOG_EVERY}
                if len(self.outside_logged) > 4096:
                    self.outside_logged = {}
            self.outside_logged[ip] = t
        try:
            self.shield.log("policy", ip, "%s من خارج شبكة الشركة" % what, "رُفض", "تطبيق الموظف يعمل من داخل شبكة الشركة فقط", by="جدار الشبكة")
        except Exception:
            pass
        return True

    def emp_lan_check(self, path, headers, ip):
        """100.30.2: بوابة «داخل شبكة الشركة فقط» لكل طلبات تطبيق الموظف، قبل أي تحقق توقيع أو عمل على القاعدة.
        العنوان هو عنوان طرف الاتصال (socket) — رؤوس X-Forwarded-For وأمثالها لا تُقرأ إطلاقاً. جوالات المدير لا تمر
        من هنا. الاستثناء الوحيد: جوال استثناه المدير صراحةً («السماح من خارج الشركة» بصفحة الشبكة) — يكمل إلى التحقق
        من التوقيع، ثم جدار الجهاز يتحقق من الاستثناء مرة ثانية بعد إثبات هوية الجهاز."""
        from . import netlink
        if not emp_path(path) or not netlink.emp_lan_only(self.repo) or is_lan(ip, lan_nets(self.repo)):
            return
        did = str(headers.get("X-EmpDevice", "") or "") if path.startswith(API + "/checkin") else ""
        d = self.emp_devices().get(did) if did else None
        if d and d.get("active") and not netlink.ext_exception_block(d):
            return
        what = "محاولة ربط جوال موظف" if path.startswith(API + "/pair/emp") else ("طلب من جوال %s" % d.get("name", "") if d and d.get("active") else "طلب من تطبيق الموظف")
        self.emp_outside(ip, what)
        # طلبات جوال مربوط تأخذ 503 لا 403: تطبيق الموظف (حتى 2.2.0) يحذف البصمات المخزّنة أوفلاين عند أي 4xx غير
        # 401/429، أما 5xx فيبقيها ويعيد إرسالها لما يرجع الجوال لشبكة الشركة. الرسالة العربية تظهر في الحالتين.
        raise ApiError(403 if path.startswith(API + "/pair/emp") else 503, netlink.LAN_ONLY_MSG, LAN_ONLY_CODE)

    def emp_pair(self, code, pin, dev, ip):
        """ربط جوال الموظف بسجله مباشرة (بلا موافقة يدوية — الرمز الشخصي الصحيح هو نفسه التفويض)،
        بنفس قفل محاولات الكود الخاطئ (self.fail) المستعمل لباقي نقاط النهاية."""
        self._emp_lan_gate(ip)
        eid, locked = check_pin_guarded(self.repo, code, pin)          # 100.29.2: قفل لكل موظف + لكل عنوان
        if locked:
            self.fail(ip, "pin", "رقم موظف مقفل"); raise ApiError(429, PIN_LOCK_MSG)
        if eid is None:
            self.fail(ip, "pin"); raise ApiError(403, "رقم الموظف أو الرمز الشخصي غير صحيح")
        e = self.repo.employee(eid)
        did, secret = secrets.token_hex(6), secrets.token_urlsafe(32)
        with self.lock:
            devs = self.emp_devices()
            if self.repo.setting("emp_one_phone", "1") == "1":                # 100.30.2: «جوال واحد لكل موظف» يشمل الربط بالرمز الشخصي أيضاً
                for odid, od in devs.items():                                  # (كان يتجاوزه: كل ربط بالرمز يضيف جهازاً جديداً ويبقي القديم فعّالاً)
                    if od.get("active") and od.get("emp_id") == eid:
                        od["active"] = False; self.repo.set_secret("medev_" + odid, "")
            devs[did] = {"emp_id": eid, "name": e["name"], "dev": (dev or "")[:64], "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "last_seen": "", "ip": ip, "active": True,
                         "pol": dict(DEFAULT_POL)}
            self._save_emp(devs); self.repo.set_secret("medev_" + did, secret)
        self.repo.audit("mobile", "ربط جوال حضور للموظف: %s" % e["name"])
        return {"emp_device_id": did, "secret": secret, "name": e["name"]}

    def emp_qr_new(self, eid):
        """100.24.0: رمز QR + كود تحقق من 8 أحرف يُعطى للموظف بطريق منفصل. يرجع (token, vcode)."""
        token = self.emp_qr_token(eid)
        with self.lock:
            v = new_vcode(); self.emp_qr[token].update(v=v, bad=0)
        return token, v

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

    def emp_pair_qr(self, token, dev, app_cert, ip, vcode=""):
        """ربط تطبيق حضور الموظف (APK) عبر رمز QR يولَّده المدير — بديل مسار الرمز الشخصي emp_pair()،
        بنفس التحقق من بصمة توقيع التطبيق الرسمي المستعمل بالاقتران العادي (مفتاح التوقيع نفسه لكلا التطبيقين)."""
        self._emp_lan_gate(ip)
        t = self.now()
        with self.lock:
            for k in [k for k, v in self.emp_qr.items() if v["exp"] < t]:
                self.emp_qr.pop(k)
            info = self.emp_qr.get(token)
        if not info:
            self.fail(ip, "qr"); raise ApiError(403, "رمز QR غير صالح أو منتهي، ولّد رمزاً جديداً من البرنامج")
        if not app_cert_ok(app_cert):
            self.fail(ip, "app"); raise ApiError(403, "نسخة التطبيق غير معتمدة")
        if info.get("v") and self.vcode_needed(ip):
            if not norm_vcode(vcode):
                raise ApiError(428, "أدخل كود التحقق (8 أحرف) الظاهر على شاشة البرنامج")
            try:
                bad = self._check_vcode(info["v"], vcode, info.get("bad", 0), ip)
            except ApiError:
                with self.lock:
                    info["bad"] = info.get("bad", 0) + 1
                raise
            if bad == -1:
                with self.lock:
                    self.emp_qr.pop(token, None)
                raise ApiError(403, "كود التحقق خاطئ 3 مرات، أُلغي الرمز وحُظر هذا الاتصال. اطلب رمزاً جديداً من الإدارة")
        with self.lock:
            if self.emp_qr.pop(token, None) is None:
                raise ApiError(403, "رمز QR غير صالح أو منتهي، ولّد رمزاً جديداً من البرنامج")
        e = self.repo.employee(info["eid"])
        if not e or not e["active"]:
            raise ApiError(404, "الموظف غير موجود أو معطَّل")
        did, secret = secrets.token_hex(6), secrets.token_urlsafe(32)
        with self.lock:
            devs = self.emp_devices()
            if self.repo.setting("emp_one_phone", "1") == "1":                # 100.24.0: جوال واحد لكل موظف — الربط الجديد يلغي القديم
                for odid, od in devs.items():
                    if od.get("active") and od.get("emp_id") == e["id"]:
                        od["active"] = False; self.repo.set_secret("medev_" + odid, "")
            devs[did] = {"emp_id": e["id"], "name": e["name"], "dev": (dev or "")[:64], "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "last_seen": "", "ip": ip, "active": True,
                         "how": "QR + كود 8 أحرف" if info.get("v") else "QR", "pol": dict(DEFAULT_POL)}
            self._save_emp(devs); self.repo.set_secret("medev_" + did, secret)
        self.repo.audit("mobile", "ربط جوال حضور عبر QR للموظف: %s" % e["name"])
        self.shield.log("link", ip, "ربط جوال موظف: %s (%s)" % (e["name"], (dev or "")[:40]), "رُبط", "رمز QR%s صحيح" % (" + كود التحقق" if info.get("v") else ""), by="الموظف")
        return {"emp_device_id": did, "secret": secret, "name": e["name"]}

    def revoke_emp(self, did):
        with self.lock:
            devs = self.emp_devices()
            if did not in devs:
                return False
            devs[did]["active"] = False; self._save_emp(devs); self.repo.set_secret("medev_" + did, "")
        self.repo.audit("mobile", "إلغاء ربط جوال حضور: %s" % devs[did]["name"])
        return True

    def _clock(self, kind, did, d, ts):
        """100.43.1: ساعة الجوال غلط (مش تلقائية، أو منطقة زمنية غلط) كانت تخلّي كل طلب موقّع ينرفض «غير مصرّح» — الكمبيوتر وافق
        والجوال ما بيشتغل، وبعد 8 رفضات عنوانه بينحظر ربع ساعة. التوقيع هون صحيح أصلاً (بسرّ الجهاز نفسه)، فمنتعلّم فرق ساعة هالجهاز
        مرة وحدة (لحد أسبوع) ومنقيس عليه — والحماية من إعادة الإرسال (nonce + نافذة SKEW) بتضل متل ما هي. إذا الساعة رجعت مضبوطة
        بينمسح الفرق. التعلّم بأول طلب بعد الربط بس (قبل أي «آخر ظهور») — جهاز شغّال وساعته مضبوطة ما بيقبل طلب قديم. يرجع الطابع الزمني بعد التصحيح أو يرفض 401."""
        now = self.now()
        if abs(now - ts) <= SKEW:
            if d.get("clk"):
                self._set_clk(kind, did, 0)
            return ts
        off = int(d.get("clk") or 0)
        if off and abs(now - (ts + off)) <= SKEW:
            return ts + off
        if not off and not d.get("last_seen") and abs(now - ts) <= CLOCK_MAX:     # أول طلب بعد الربط بس (مش إعادة إرسال قديم لجهاز شغّال)
            self._set_clk(kind, did, int(now - ts))
            return now
        raise ApiError(401, "غير مصرّح: ساعة الجوال مختلفة عن الكمبيوتر، اضبط الوقت تلقائياً")

    def _set_clk(self, kind, did, off):
        from .repo import SHARED_LOCK
        load, save = (self.emp_devices, self._save_emp) if kind == "emp" else (self.devices, self._save)
        with self.lock, SHARED_LOCK:
            devs = load(); d = devs.get(did)
            if not d or not d.get("active"):
                return
            if off:
                d["clk"] = off
            else:
                d.pop("clk", None)
            save(devs)

    def verify_emp(self, method, path, headers, body, ip):
        """نفس آلية verify() (توقيع HMAC + طابع زمني + nonce لمرة واحدة) لكن لجوالات الموظفين
        (X-EmpDevice بدل X-Device، سرّ medev_ بدل mdev_)."""
        did, ts, nonce, sig = (headers.get("X-EmpDevice", ""), headers.get("X-Ts", ""), headers.get("X-Nonce", ""), headers.get("X-Sig", ""))
        try:
            ts = int(ts)
        except ValueError:
            self.fail(ip, "unsigned"); raise ApiError(401, "طلب غير موقّع")
        devs = self.emp_devices(); d = devs.get(did)
        if d and not d.get("active"):
            raise ApiError(410, UNLINKED_MSG)
        secret = self.repo.secret("medev_" + did) if d and d.get("active") else ""
        if not secret or len(nonce) < 8 or not sig:
            self.fail(ip, "unsigned"); raise ApiError(401, "غير مصرّح")
        if not ceq(sig, sign(secret, method, path, ts, nonce, body)):     # 100.37.1: كبايتات (رأس بحرف غير ASCII كان 500)
            self.fail(ip, "sig"); raise ApiError(401, "توقيع غير صحيح")
        ts = self._clock("emp", did, d, ts)
        with self.lock:
            t = self.now()
            for k in [k for k, v in self.nonces.items() if v < t]:
                self.nonces.pop(k)
            if nonce in self.nonces:
                self.fail(ip, "replay"); raise ApiError(401, "طلب مكرر")
            self.nonces[nonce] = t + 2 * SKEW
        d = self._touch(self.emp_devices, self._save_emp, did, ip, headers.get("X-Rtt"))
        if d is None:
            raise ApiError(410, UNLINKED_MSG)
        if not _emp_active(self.repo, d.get("emp_id")):   # 100.51.1: موظف موقوف ما بيوصله تعاميم ولا بيانات (كان يُرفض بالبصمة فقط)
            raise ApiError(403, EMP_OFF_MSG)
        why = device_policy_block(self.repo, d, ip)
        if why:
            self.shield.log("policy", ip, "طلب من جوال %s" % d.get("name", ""), "رُفض", why, by="جدار الجهاز")
            from . import netlink
            raise ApiError(403, why, LAN_ONLY_CODE if why == netlink.LAN_ONLY_MSG else "")
        self.repo.set_acting(emp_actor(self.repo, d.get("emp_id")), phone_pc(d.get("name"), ip))     # 100.41.0
        return did, d

    # ---------- الكود
    def new_code(self, user=None):
        """كود الربط (داخل رمز QR) + كود تحقق منفصل من 8 أحرف (self.vcode) يُعطى للمدير شفهياً.
        user: اسم مستخدم البرنامج الذي سيُربط جواله (اختياري — يجب أن يطابق ما يُدخل على الجوال)."""
        with self.lock:
            self.code = "%08d" % secrets.randbelow(10 ** 8); self.code_bad = 0
            self.vcode, self.vbad, self.code_user = new_vcode(), 0, (user or None)
            self.code_exp = self.now() + int(self.repo.num_setting("mgr_code_ttl", 180) or 180)
            return self.code

    def pair(self, code, name, dev, app_cert, ip, vcode="", user="", pw=""):
        t = self.now()
        with self.lock:
            # 100.30.0: القفل لكل عنوان (5 أخطاء = 15 دقيقة لذلك العنوان فقط)، فلا يستطيع شخص واحد يصل للمنفذ أن يمنع
            # المدير من ربط جواله. والكود نفسه يُلغى بعد 30 خطأ من كل العناوين (8 أرقام وصلاحية 3 دقائق: لا تخمين عملياً).
            ipb = getattr(self, "pair_ip_bad", None)
            if ipb is None:
                ipb = self.pair_ip_bad = {}
            # 100.37.1: العدّاد لنافذة 15 دقيقة من آخر خطأ (كان ما دون الخمسة يبقى للأبد فيتراكم ويكبر القاموس بلا حد)
            ipb = {k: v for k, v in ipb.items() if v[1] > t}
            if len(ipb) > PAIR_IPB_MAX:                                # سقف للذاكرة: نُبقي المقفلين أولاً ثم الأحدث
                ipb = dict(sorted(ipb.items(), key=lambda kv: (kv[1][0] >= 5, kv[1][1]))[-PAIR_IPB_MAX:])
            self.pair_ip_bad = ipb
            if t < self.locked_until or (ipb.get(ip, [0, 0])[0] >= 5 and t < ipb[ip][1]):
                raise ApiError(429, "الاقتران مقفل مؤقتاً بسبب محاولات خاطئة")
            if not self.code or t > self.code_exp:
                raise ApiError(403, "لا يوجد كود صالح: أنشئ كوداً جديداً من البرنامج")
            if not ceq(code, self.code):                             # 100.37.1: كبايتات
                self.code_bad += 1
                n = ipb.get(ip, [0, 0])[0] + 1
                ipb[ip] = [n, t + 900]
                if self.code_bad >= 30:
                    self.code = ""
                self.fail(ip, "pair"); raise ApiError(403, "الكود غير صحيح")
            ipb.pop(ip, None)                                            # 100.37.1: كود صحيح = يبدأ عدّاد هذا العنوان من الصفر
            if not app_cert_ok(app_cert):
                self.fail(ip, "app"); raise ApiError(403, "نسخة التطبيق غير معتمدة")
        if self.vcode and self.vcode_needed(ip):                       # الطبقة 2: كود التحقق المنفصل
            if not norm_vcode(vcode):
                raise ApiError(428, "أدخل كود التحقق (8 أحرف) الظاهر على شاشة البرنامج")
            try:
                bad = self._check_vcode(self.vcode, vcode, self.vbad, ip)
            except ApiError:
                with self.lock:
                    self.vbad += 1
                raise
            if bad == -1:
                with self.lock:
                    self.code, self.vcode = "", ""
                raise ApiError(403, "كود التحقق خاطئ 3 مرات، أُلغي الكود وحُظر هذا الاتصال. اطلب كوداً جديداً")
        acct = None
        if self.repo.setting("mgr_pair_account", "1") == "1":         # الطبقة 3: كلمة سر حساب المدير بالبرنامج
            acct = self._check_account(user, pw, ip)
        with self.lock:
            if not self.code:
                raise ApiError(403, "لا يوجد كود صالح: أنشئ كوداً جديداً من البرنامج")
            self.code, self.vcode = "", ""                           # لمرة واحدة
            pid, poll = secrets.token_hex(8), secrets.token_urlsafe(24)
            self.pending[pid] = {"name": (name or "جوال")[:40], "dev": (dev or "")[:64], "ip": ip, "exp": t + PAIR_TTL, "poll": poll, "status": "pending",
                                 "user": (acct or {}).get("username", ""), "user_name": (acct or {}).get("full_name", ""), "vc": True,
                                 "for_user": str(self.code_user or "").strip().lower()}      # 100.30.1: الحساب المحدد للكود (إن وُجد)
        self.repo.audit("mobile", "طلب ربط جوال: %s من %s" % (self.pending[pid]["name"], ip))
        _notify(self.repo, "security", "طلب ربط جوال جديد", "%s من %s، وافق أو ارفض من البرنامج" % (self.pending[pid]["name"], ip))
        return {"pair_id": pid, "poll": poll}

    def _check_account(self, user, pw, ip):
        from zkapp import security
        u = str(user or "").strip().lower()[:64]
        if not u or not pw:
            raise ApiError(428, "أدخل اسم المستخدم وكلمة سر حسابك في برنامج AUREX")
        if self.code_user and u != str(self.code_user).lower():
            self.fail(ip, "login", "حساب غير الحساب المحدد"); raise ApiError(403, "هذا الكود مخصص لحساب مستخدم آخر")
        if security.locked("mpair:" + u, "mpairip:" + ip):              # 100.29.2: قفل لكل حساب (لا لكل عنوان فقط)
            raise ApiError(429, "محاولات كثيرة خاطئة لهذا الحساب، حاول بعد دقائق")
        r = self.repo.db.one("SELECT * FROM users WHERE username=? AND active=1", (u,))
        r = dict(r) if r else None
        if not security.check_user_pw(r, pw):
            security.fail("mpair:" + u, "mpairip:" + ip)
            self.fail(ip, "login", u); raise ApiError(403, "اسم المستخدم أو كلمة السر غير صحيحة")       # النص يقرأه تطبيق الأندرويد المثبّت («كلمة السر»)
        security.ok_login("mpair:" + u, "mpairip:" + ip)
        _account_gate(r)
        return r

    def pending_list(self):
        t = self.now()
        with self.lock:
            for k in [k for k, v in self.pending.items() if v["exp"] < t]:
                self.pending.pop(k)
            return [{"pair_id": k, "name": v["name"], "ip": v["ip"], "user": v.get("user", ""), "user_name": v.get("user_name", ""), "dev": v.get("dev", "")}
                    for k, v in self.pending.items() if v["status"] == "pending"]

    def pair_defaults(self, pid):
        """100.30.1 (F16): الصلاحيات ونطاق الأقسام التي يبدأ بها جوال هذا الطلب عند الموافقة:
        مرتبط بحساب ← صلاحيات ذلك الحساب في البرنامج نفسها (بلا زيادة) ونطاق أقسامه. بلا حساب ← المجموعة الآمنة.
        يرجع {"perms": [...], "depts": [...] أو None، "account": اسم الحساب أو ""، "cap": هل الصلاحيات سقف لا يُتجاوز}."""
        with self.lock:
            p = dict(self.pending.get(pid) or {})
        u = p.get("user") or p.get("for_user") or ""
        if not u:
            return {"perms": list(SAFE_MGR_PERMS), "depts": None, "account": "", "cap": False}
        try:
            r = self.repo.db.one("SELECT * FROM users WHERE username=? AND active=1", (u,))
        except Exception:
            r = None
        if not r:                                                      # الحساب حُذف/عُطّل بين الطلب والموافقة: لا شيء
            return {"perms": [], "depts": None, "account": u, "cap": True}
        r = dict(r); sc = _perms.scope(r)
        return {"perms": account_mgr_perms(r), "depts": sorted(sc) if sc else None, "account": u, "cap": True}

    def decide(self, pid, ok, perms=None):
        """موافقة/رفض طلب ربط. perms: ما اختاره المالك على الشاشة (اختياري). 100.30.1 (F16): الجوال الجديد يبدأ
        بصلاحيات الحساب المرتبط ونطاق أقسامه — ما يختاره المالك يُقصّ على صلاحيات الحساب (يستطيع التوسيع لاحقاً صراحةً
        من زر «الصلاحيات»). بلا حساب: ما اختاره المالك، وإلا المجموعة الآمنة SAFE_MGR_PERMS."""
        dflt = self.pair_defaults(pid) if ok else None
        with self.lock:
            p = self.pending.get(pid)
            if not p or p["status"] != "pending":
                return False
            if p.get("exp", 0) < self.now():                             # 100.37.1: الطلب صالح 3 دقائق (PAIR_TTL) — لا موافقة بعدها
                self.pending.pop(pid, None); return False
            if not ok:
                p.update(status="rejected", exp=self.now() + DELIVER_TTL); return True
            if perms is None:
                use = dflt["perms"]
            else:
                use = [k for k in _MGR_KEYS if k in perms and (not dflt["cap"] or k in dflt["perms"])]
            did, secret = secrets.token_hex(6), secrets.token_urlsafe(32)
            devs = self.devices(); devs[did] = {"name": p["name"], "dev": p["dev"], "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "last_seen": "", "ip": p["ip"], "active": True,
                                                "user": p.get("user", ""), "user_name": p.get("user_name", ""), "how": "QR + كود 8 أحرف + كلمة سر الحساب" if p.get("user") else "QR + كود",
                                                "perms": use, "account": dflt["account"]}
            if dflt["depts"]:
                devs[did]["depts"] = dflt["depts"]
            self._save(devs); self.repo.set_secret("mdev_" + did, secret)
            p.update(status="approved", device_id=did, secret=secret, exp=self.now() + DELIVER_TTL)     # 100.43.1: مهلة تسليم جديدة بعد الموافقة
        self.repo.audit("mobile", "تمت الموافقة على ربط جوال: %s" % p["name"])
        self.shield.log("link", p["ip"], "ربط جوال مدير: %s %s" % (p["name"], ("— " + p.get("user", "")) if p.get("user") else ""), "رُبط", "كل الطبقات صحيحة + موافقة المالك", by="المالك")
        return True

    def poll(self, pid, poll):
        with self.lock:
            p = self.pending.get(pid)
            if not p or not ceq(p["poll"], poll or ""):              # 100.37.1: كبايتات
                raise ApiError(404, "طلب غير موجود أو انتهى")
            if p.get("exp", 0) < self.now():                            # 100.37.1: انتهت المهلة (100.43.1: ومهلة التسليم بعد القرار)
                self.pending.pop(pid, None); raise ApiError(404, "طلب غير موجود أو انتهى")
            # 100.43.1: كان يُسلَّم مرة وحدة وينمسح — لو ضاع الرد بالطريق (واي فاي ضعيف، تبديل شبكة) الكمبيوتر بيقول «مربوط» والجوال
            # ما استلم شي. هلق نفس الجواب بيتسلّم لكل سؤال بنفس رمز الانتظار السري لحتى تخلص مهلة التسليم (دقيقتين).
            if p["status"] == "approved":
                return {"status": "approved", "device_id": p["device_id"], "secret": p["secret"]}
            if p["status"] == "rejected":
                return {"status": "rejected"}
            return {"status": "pending"}

    # ---------- جدار الحماية
    def _known_device(self, headers):
        """100.39.1: رقم جوال مربوط وفعّال من رأس الطلب (X-EmpDevice أو X-Device) — لعدّ الطلبات لكل جوال بدل كل عنوان.
        بس للعدّ: التوقيع والتحقق الكامل بيضلوا زي ما هم بـ verify/verify_emp."""
        if not headers:
            return ""
        e, m = str(headers.get("X-EmpDevice") or ""), str(headers.get("X-Device") or "")
        if not e and not m:
            return ""
        try:
            t = time.monotonic(); kc = getattr(self, "_known", None)
            if kc is None or t - kc[0] > 10:                            # نسخة 10 ثواني — بلا طلب إضافي للقاعدة مع كل طلب جوال
                kc = self._known = (t, {k for k, v in self.emp_devices().items() if (v or {}).get("active")},
                                    {k for k, v in self.devices().items() if (v or {}).get("active")})
            if e and e in kc[1]:
                return "e:" + e
            if m and m in kc[2]:
                return "m:" + m
        except Exception:
            pass
        return ""

    def firewall(self, ip, headers=None):
        t = self.now()
        if not is_private(ip, self.repo.setting("mobile_public", "0") == "1"):
            raise ApiError(403, "العنوان غير مسموح")
        if not is_private(ip, False) and self.repo.setting("ext_hours_only", "0") == "1":          # 100.21.0: الخارجي وقت الدوام فقط
            from . import perms as _p
            if not _p.hours_ok(self.repo.setting("ext_hours", "06:00-20:00") or "06:00-20:00"):
                raise ApiError(403, "الوصول من خارج الشركة متاح وقت الدوام فقط")
        if self.shield.is_banned(ip):                                   # 100.24.0: جدار حماية AUREX
            raise ApiError(403, "هذا الاتصال محظور بسبب محاولات مشبوهة، تواصل مع مدير النظام")
        flood = False
        dev = self._known_device(headers)
        with self.lock:
            self._prune(t)
            if self.blocked.get(ip, 0) > t:
                raise ApiError(429, "محظور مؤقتاً")
            # 100.39.1: كل الجوالات ورا راوتر الشركة بتطلع بنفس العنوان — جوال مربوط إله عدّاده الخاص (120/دقيقة)، والعنوان
            # كله سقف أعلى بكتير. الطلبات من غير جوال مربوط (اقتران، صفحات...) بتضل على عدّاد العنوان العادي 120/دقيقة.
            keys = ((ip + "|" + dev, FLOOD_PER_MIN), (ip + "|*", FLOOD_NAT_PER_MIN)) if dev else ((ip, FLOOD_PER_MIN),)
            for k, lim in keys:
                h = [x for x in self.hits.get(k, []) if x > t - 60] + [t]; self.hits[k] = h
                if len(h) > lim:
                    flood = True
        if flood:
            self.shield.record(ip, "flood", "%d طلب بالدقيقة" % len(h))
            raise ApiError(429, "طلبات كثيرة")

    def _prune(self, t):
        """100.37.1: تنظيف دوري (تحت self.lock) لقواميس العناوين: كانت hits/fails/blocked تحتفظ بكل عنوان مرّ يوماً
        (قائمته لا تُفلتر إلا عند طلبه التالي) فتكبر الذاكرة بلا حد مع عناوين كثيرة متغيرة."""
        if t - getattr(self, "_pruned", 0) < PRUNE_EVERY and len(self.hits) <= PRUNE_MAX:
            return
        self._pruned = t
        self.hits = {k: v for k, v in self.hits.items() if v and v[-1] > t - 60}
        self.fails = {k: v for k, v in self.fails.items() if v and v[-1] > t - 600}
        self.blocked = {k: v for k, v in self.blocked.items() if v > t}
        self.nonces = {k: v for k, v in self.nonces.items() if v >= t}
        self.dash = {k: v for k, v in getattr(self, "dash", {}).items() if v.get("exp", 0) > t}
        if len(self.hits) > PRUNE_MAX:                                   # فيضان عناوين حقيقي خلال دقيقة: نُبقي الأحدث فقط
            self.hits = dict(sorted(self.hits.items(), key=lambda kv: kv[1][-1])[-PRUNE_MAX:])

    def fail(self, ip, kind="other", detail=""):
        """محاولة فاشلة: تُسجَّل في جدار الحماية (3 محاولات = حظر بالإعداد الافتراضي)."""
        r = self.shield.record(ip, kind, detail)
        if r.get("action") in ("off", "safe"):                          # الجدار مطفأ أو عنوان داخلي: قفل مؤقت لطيف (8 محاولات = 15 دقيقة)
            t = self.now()
            with self.lock:
                f = [x for x in self.fails.get(ip, []) if x > t - 600] + [t]; self.fails[ip] = f
                if len(f) >= 8:
                    self.blocked[ip] = t + 900; self.fails[ip] = []
                    _notify(self.repo, "security", "حظر عنوان بعد محاولات خاطئة", "%s محظور 15 دقيقة" % ip)
        return r

    # ---------- التحقق من توقيع الطلب
    def verify(self, method, path, headers, body, ip):
        did, ts, nonce, sig = (headers.get("X-Device", ""), headers.get("X-Ts", ""), headers.get("X-Nonce", ""), headers.get("X-Sig", ""))
        try:
            ts = int(ts)
        except ValueError:
            self.fail(ip, "unsigned"); raise ApiError(401, "طلب غير موقّع")
        devs = self.devices(); d = devs.get(did)
        if d and not d.get("active"):                                # 100.17.1: جوال أُلغي ربطه — رسالة واضحة بلا احتساب محاولة فاشلة
            raise ApiError(410, UNLINKED_MSG)
        secret = self.repo.secret("mdev_" + did) if d and d.get("active") else ""
        if not secret or len(nonce) < 8 or not sig:
            self.fail(ip, "unsigned"); raise ApiError(401, "غير مصرّح")
        if not ceq(sig, sign(secret, method, path, ts, nonce, body)):     # 100.37.1: كبايتات (رأس بحرف غير ASCII كان 500)
            self.fail(ip, "sig"); raise ApiError(401, "توقيع غير صحيح")
        ts = self._clock("mgr", did, d, ts)
        with self.lock:
            t = self.now()
            for k in [k for k, v in self.nonces.items() if v < t]:
                self.nonces.pop(k)
            if nonce in self.nonces:
                self.fail(ip, "replay"); raise ApiError(401, "طلب مكرر")
            self.nonces[nonce] = t + 2 * SKEW
        d = self._touch(self.devices, self._save, did, ip, headers.get("X-Rtt"))
        if d is None:                                                # أُلغي الربط أثناء هذا الطلب
            raise ApiError(410, UNLINKED_MSG)
        self.repo.set_acting(mgr_actor(d, {"username": d.get("account")} if d.get("account") else None), phone_pc(d.get("name"), ip))   # 100.41.0
        return did, d


# ---------------------------------------------------------------- بيانات الواجهة
# ---------------------------------------------------------------- تطبيق المدير 1.4.0 (100.16.1)
MGR_PERMS = (("live", "لوحة الدوام المباشرة"), ("employees", "الموظفون وبطاقاتهم"), ("requests", "الطلبات والموافقات"), ("reports", "التقارير الشهرية"),
             ("payroll", "مبالغ الرواتب والسلف"), ("announce", "إرسال التعاميم"), ("limits", "تعديل حد ساعات الموظف"),
             # 100.21.0: كل ما عند المدير على الجوال
             ("server", "حالة السيرفر والشبكة وإشعاراتها"), ("security", "تنبيهات الحماية والاختراق"), ("devices", "أجهزة البصمة وسحب البصمات الآن"),
             ("punch", "إضافة بصمة يدوية لموظف"), ("backup", "نسخة احتياطية الآن"),
             ("doors", "فتح الأبواب وحالتها"))
_MGR_KEYS = tuple(k for k, _ in MGR_PERMS)


# 100.30.1 (F16): صلاحية جوال المدير ← صلاحية البرنامج المقابلة لها (أي واحدة تكفي). الجوال الجديد المرتبط بحساب
# يبدأ بما يقابل صلاحيات ذلك الحساب فقط.
MGR_FROM_ACCOUNT = {"live": ("reports",), "employees": ("employees",), "requests": ("leaves.approve",), "reports": ("reports",),
                    "payroll": ("payroll", "employees.salary"), "announce": ("automation",), "limits": ("employees.hours",),
                    "server": ("dbsettings",), "security": ("automation",), "devices": ("devices.ops",), "punch": ("punch.manual",), "backup": ("backup",),
                    "doors": ("doors.control",)}
# جوال بلا حساب مرتبط (طبقة كلمة سر الحساب مطفأة ولا حساب محدد للكود): عرض الدوام واستقبال الطلبات والبت فيها فقط —
# بلا مبالغ ولا عمليات نظام. المالك يضيف غيرها صراحةً قبل الموافقة أو بعدها.
SAFE_MGR_PERMS = ("live", "requests")


def account_mgr_perms(user):
    """صلاحيات جوال المدير المقابلة لصلاحيات حساب البرنامج (المدير العام = الكل)."""
    g = _perms.parse(user)
    return [k for k in _MGR_KEYS if any(_perms.can(g, x) for x in MGR_FROM_ACCOUNT.get(k, ()))]


def dev_scope(dev):
    """100.30.1 (F16): نطاق أقسام جوال المدير (مجموعة أرقام) أو None = كل الأقسام (كل الأجهزة المرتبطة قبل هذا الإصدار)."""
    ids = {int(x) for x in ((dev or {}).get("depts") or []) if str(x).isdigit()}
    return ids or None


# 100.39.1: جوال المدير المرتبط بحساب بيتبع صلاحيات الحساب الحالية مع كل طلب (قبل كانت تنسخ مرة وحدة وقت الربط:
# حساب موقوف أو محذوف كان جواله يضل يوافق، وصلاحية «requests» كانت تسمح باعتماد السلف والإضافي حتى لو الحساب ممنوع منهم).
ACCOUNT_OFF_MSG = "الحساب المرتبط بهذا الجوال موقوف أو محذوف، راجع المدير"
# نوع الطلب ← (صلاحيات البرنامج، أي وحدة تكفي)، (أقسام لازم ما يكون ممنوع عنها «اعتماد»)
KIND_NEED = {"leaves": (("leaves.approve",), ("leaves",)), "errands": (("leaves.approve",), ("leaves",)),
             "loans": (("loans",), ("loans",)), "ots": (("adjust",), ("overtime", "adjust")),
             "fixes": (("automation",), ()), "swaps": (("automation",), ()), "asks": (("automation",), ())}


def _month_q(q):
    """100.51.1: الشهر من رابط الطلب لازم يكون YYYY-MM (كان «month=bad» يعطي خطأ 500)."""
    m = str((q or {}).get("month") or "")
    if not m:
        return ""
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m):
        raise ApiError(400, "صيغة الشهر غير صحيحة (YYYY-MM)")
    return m


EMP_OFF_MSG = "حسابك كموظف موقوف حالياً: راجع الإدارة"


def _emp_active(repo, eid):
    try:
        r = repo.db.one("SELECT active FROM employees WHERE id=?", (int(eid),))
    except (TypeError, ValueError):
        return False
    except Exception:
        return True                                    # تعذّر القراءة: لا نقفل الجوال بسبب خلل مؤقت بالقاعدة
    return bool(r) and bool(int(r.get("active") or 0))


def dev_account(repo, dev):
    """حساب البرنامج المرتبط بالجوال (قاموس) أو None لجوال بلا حساب. حساب موقوف/محذوف = 403."""
    u = (dev or {}).get("account") or ""
    if not u:
        return None
    try:
        r = repo.db.one("SELECT * FROM users WHERE username=?", (u,))
    except Exception:                                  # 100.39.1: القاعدة مش متاحة = رفض (قبل كان يرجع «بلا حساب» فيشتغل بصلاحيات الجوال كاملة)
        raise ApiError(503, "تعذّر التحقق من الحساب المرتبط بهذا الجوال. حاول مرة أخرى بعد قليل.")
    if not r or not int(r.get("active") or 0):
        raise ApiError(403, ACCOUNT_OFF_MSG)
    _account_gate(r)                                   # 100.51.1: الحساب المقفل أو خارج ساعات الدخول مرفوض بكل طلب (مش بس عند الربط)
    return dict(r)


def cap_dev(dev, user):
    """صلاحيات ونطاق الجوال ∩ صلاحيات ونطاق الحساب الحاليين."""
    if user is None:
        return dev
    allow = set(account_mgr_perms(user))
    d = dict(dev); d["perms"] = [k for k in dev_perms(dev) if k in allow]
    us, ds = _perms.scope(user), dev_scope(dev)
    if us:
        d["depts"] = sorted(us & ds) if ds else sorted(us)
        if not d["depts"]:                             # ما في تقاطع بين أقسام الجوال وأقسام الحساب الحالية
            raise ApiError(403, "أقسام حسابك تغيّرت وما عاد في قسم مشترك مع هذا الجوال، راجع المدير")
    return d


def kind_ok(user, kind):
    """هل الحساب بيقدر يعتمد هالنوع من الطلبات من البرنامج نفسه؟ جوال بلا حساب = حسب صلاحيات الجوال بس."""
    if user is None:
        return True
    keys, secs = KIND_NEED.get(kind, ((), ()))
    g = _perms.parse(user)
    return any(_perms.can(g, k) for k in keys) and all(_perms.act_ok(g, x, "approve") for x in secs)


def dev_perms(dev):
    """صلاحيات جوال المدير. بلا تحديد = كل شيء (الأجهزة المرتبطة قبل 100.16.1 تبقى كما هي)."""
    p = (dev or {}).get("perms")
    return list(_MGR_KEYS) if p is None else [k for k in _MGR_KEYS if k in p]


def dev_need(dev, key):
    if key not in dev_perms(dev):
        raise ApiError(403, "هذه الخدمة غير مسموحة لهذا الجوال، عدّل صلاحياته من «ربط الجوال» بالبرنامج")


def _notify(repo, kind, title, text=""):
    try:
        from . import events
        events.push(repo, kind, title, text)
    except Exception:
        pass


# ---------------------------------------------------------------- 100.21.0: خدمات المدير الإضافية
_jobs = {"pull": False, "backup": False}


def system_data(repo):
    """حالة السيرفر للمدير: القاعدة، الشبكة، الأجهزة المتصلة، آخر نسخة، الصيانة، الحماية."""
    from . import health, netsys, netwatch
    from datetime import timedelta
    out = {"version": getattr(sys.modules.get("zkdesk.gui.app"), "VERSION", ""), "sql": True}
    try:
        info = health.server_info(repo.db)
        out.update(engine=info.get("engine", ""), size_mb=round(float(info.get("size_mb") or 0), 1), limit_mb=float(info.get("limit_mb") or 0))
    except Exception:
        out["sql"] = False
    try:
        t0 = time.perf_counter(); repo.db.one("SELECT 1 AS x"); out["sql_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    except Exception:
        out["sql"] = False
    cl = netsys.clients(repo.db)
    out["clients"] = [{"host": c["host"], "role": c.get("role", ""), "site": c.get("site", ""), "user": c.get("usr", ""), "online": bool(c.get("online")),
                       "last_seen": str(c.get("last_seen", ""))[:16]} for c in cl]
    out["online"] = sum(1 for c in cl if c.get("online"))
    try:
        since = (datetime.now() - timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
        rows = repo.db.q("SELECT AVG(sql_ms) AS a, SUM(CASE WHEN ok=0 THEN 1 ELSE 0 END) AS d FROM net_quality WHERE ts>=?", (since,))
        a = rows[0]["a"] if rows else None
        out["net_ms"] = round(float(a), 1) if a is not None else None
        out["net_down"] = int((rows[0]["d"] or 0) if rows else 0)
        out["net_level"] = netwatch.level(out["net_ms"]) if a is not None else ""
    except Exception:
        out["net_ms"] = None
    b = health.last_backup_age_days()
    out["backup_days"] = None if b is None else round(float(b), 1)
    out["maint"] = repo.setting("maint_report", "") or ""
    out["sync"] = repo.setting("sync_status", "") or ""
    out["svc"] = repo.setting("svc_mode", "0") == "1"
    out["ports_risk"] = int(float(repo.setting("ports_risk", "0") or 0))
    out["external"] = repo.setting("ext_on", "0") == "1"
    out["busy"] = dict(_jobs)
    return out


def doors_data(repo, factory=None):
    """101.0.0: قائمة الأبواب وحالة كل باب لجوال المدير (الآيفون والأندرويد)."""
    from . import doors
    from concurrent.futures import ThreadPoolExecutor
    items = []
    for d in doors.door_devices(repo):
        for n in range(1, doors.door_count(repo, d) + 1):
            items.append((d, n))

    def one(it):
        d, n = it
        st = doors.status(d, n, factory=factory)
        state = st.get("state") or "unknown"
        name = d.get("name") or d.get("ip") or ""
        return {"id": int(d["id"]), "door": n, "name": name if n == 1 else "%s (%d)" % (name, n),
                "brand": {"hikvision": "Hikvision", "dahua": "Dahua"}.get(doors.brand_of(d), "ZKTeco"), "state": state, "online": bool(st.get("online")),
                "label": doors.STATES.get(state, "غير معروف"), "detail": st.get("detail") or "", "last": ""}
    if not items:
        return {"doors": [], "can_open": True}
    with ThreadPoolExecutor(max_workers=min(8, len(items))) as ex:
        out = list(ex.map(one, items))
    return {"doors": out, "can_open": True}


def door_action(repo, data, by, factory=None):
    from . import doors
    try:
        did, n = int(data.get("id")), int(data.get("door") or 1)
    except (TypeError, ValueError):
        raise ApiError(400, "طلب غير صالح")
    act = data.get("action") or "open"
    if act not in doors.MODES:
        raise ApiError(400, "طلب غير صالح")
    dev = next((d for d in doors.door_devices(repo) if int(d["id"]) == did), None)
    if not dev or not (1 <= n <= doors.door_count(repo, dev)):
        raise ApiError(404, "الباب غير موجود")
    who = "%s (الجوال)" % by
    r = doors.open_door(dev, n, repo=repo, user=who, factory=factory) if act == "open" else doors.set_mode(dev, act, n, repo=repo, user=who, factory=factory)
    return {"ok": bool(r.get("ok")), "msg": r.get("msg") or ""}


def devices_data(repo):
    from . import health
    out = []
    for d in health.check_devices(repo):
        out.append({"name": d["name"], "ip": d["ip"], "online": d["ms"] is not None, "ms": d["ms"]})
    return {"devices": out, "sync": repo.setting("sync_status", "") or "", "busy": _jobs["pull"]}


def start_pull(repo, by):
    """سحب البصمات من كل الأجهزة الآن (بالخلفية) — النتيجة تصل إشعاراً."""
    from . import automation, events
    if _jobs["pull"]:
        return {"ok": True, "busy": True}
    _jobs["pull"] = True

    def work():
        try:
            res = automation.sync_all(repo)
            bad = [n for n, o, _ in res if not o]
            events.push(repo, "devices", "سحب البصمات: %d/%d جهاز بنجاح" % (len(res) - len(bad), len(res)),
                        ("لا يرد: " + "، ".join(bad)) if bad else "؛ ".join("%s: %s" % (n, m) for n, _, m in res)[:300])
            repo.audit("mobile", "سحب البصمات الآن من %s" % by)
        except Exception as e:
            events.push(repo, "devices", "تعذّر سحب البصمات", str(e)[:200])
        finally:
            _jobs["pull"] = False
    threading.Thread(target=repo.carry(work), daemon=True).start()                 # 100.41.0: نفس فاعل الطلب على الخيط الجديد
    return {"ok": True, "started": True}


def start_backup(repo, by):
    from . import backup, events
    if _jobs["backup"]:
        return {"ok": True, "busy": True}
    _jobs["backup"] = True

    def work():
        try:
            ok = backup.auto_backup(repo, int(repo.num_setting("backup_keep", 10)))
            events.push(repo, "backup", "تمت النسخة الاحتياطية" if ok else "تعذّرت النسخة الاحتياطية",
                        "" if ok else "لا توجد كلمة سر للنسخ الاحتياطي على السيرفر")
            repo.audit("mobile", "نسخة احتياطية من الجوال %s" % by)
        except Exception as e:
            events.push(repo, "backup", "تعذّرت النسخة الاحتياطية", str(e)[:200])
        finally:
            _jobs["backup"] = False
    threading.Thread(target=repo.carry(work), daemon=True).start()
    return {"ok": True, "started": True}


def manual_punch(repo, data, by):
    """بصمة يدوية من جوال المدير (مصدرها manager-mobile وتظهر بسجل التدقيق)."""
    try:
        eid = int(data.get("emp_id")); t = str(data.get("time") or "").strip()
        d = str(data.get("day") or date.today().isoformat()).strip()
        ts = datetime.strptime("%s %s" % (d, t[:5]), "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        raise ApiError(400, "بيانات البصمة غير صالحة")
    if ts > datetime.now() + timedelta(minutes=5) or ts < datetime.now() - timedelta(days=62):
        raise ApiError(400, "الوقت خارج المسموح (آخر شهرين حتى الآن)")
    e = repo.employee(eid)
    if not e:
        raise ApiError(404, "الموظف غير موجود")
    kind = 1 if data.get("kind") == "out" else 0
    try:
        n = repo.add_punches(0, [(e["code"], ts.strftime("%Y-%m-%d %H:%M:%S"), kind, kind)], "manager-mobile")
    except ValueError as ex:
        raise ApiError(400, str(ex))
    _live_cache.clear()
    repo.log_manual_punch(e["code"], ts.strftime("%Y-%m-%d %H:%M:%S"), "خروج" if kind else "دخول", "بصمة يدوية من جوال المدير", by)
    repo.audit("mobile", "بصمة يدوية %s للموظف %s %s من %s" % ("خروج" if kind else "دخول", e["name"], ts.strftime("%Y-%m-%d %H:%M"), by))
    return {"ok": True, "new": n}


# 100.29.2 (أمان): مفاتيح المبالغ في بطاقة الموظف — تُصفَّر لجوال مدير بلا صلاحية «مبالغ الرواتب والسلف».
# قبل هذا كان الراتب التعاقدي/الأجر بالساعة والمستحق والبدلات والإضافي والمكافآت والخصومات تصل لأي جوال بصلاحية «الموظفون».
CARD_MONEY_KEYS = ("contract", "base_due", "allow", "ot_pay", "bonus", "deduct_other", "net", "loans_new_amount", "loan_installment", "loan_remaining")


def me_data(repo, dev):
    _v = getattr(sys.modules.get("zkdesk.gui.app"), "VERSION", "")          # بلا استيراد الواجهة من الخادم
    return {"name": dev.get("name", ""), "perms": dev_perms(dev), "version": _v, "company": repo.setting("company_name", ""),
            "currency": repo.setting("currency_symbol", "") or "₪", "depts": [{"id": d["id"], "name": d["name_ar"]} for d in repo.departments()]}


def _live_item(i, money=True):
    hm = lambda t: t.strftime("%H:%M") if t else ""
    o = {k: i[k] for k in ("id", "code", "name", "dept", "dept_id", "state", "late", "day_req", "day_done", "hours", "req_sofar", "month_hours", "limit", "month_over",
                           "over_hours", "month_warn", "days", "work_days", "forgot", "under", "custom_limit")}
    o.update(first=hm(i["first"]), last=hm(i["last"]), open_from=i["open_from"].strftime(A.FMT) if i["open_from"] else "", closed_sec=int(i["closed_sec"]),
             today_sec=int(i["today_sec"]), month_pct=round(i["month_pct"], 1), over_cost=i["over_cost"] if money else 0)
    return o


_live_cache = {}


def _ckey(repo):
    """100.30.1: مفتاح الذاكرة المؤقتة = القاعدة + نطاق الأقسام (جوال مقيّد بقسم لا يرى ما خُزّن لجوال يرى الكل والعكس).
    قبل هذا كان المفتاح id(repo) — ومع نسخ المستودع المقيّدة لكل طلب قد يُعاد استعمال الرقم نفسه لنسخة بنطاق آخر."""
    sc = getattr(repo, "scope", None)
    return (id(getattr(repo, "db", repo)), tuple(sorted(sc)) if sc else None)


def _same_db(c, repo):
    """العنصر المخزَّن يحفظ مرجعاً لمستودعه، فلا يُعاد استعمال رقم قاعدته لقاعدة أخرى ما دام مخزَّناً."""
    return len(c) < 3 or getattr(c[2], "db", c[2]) is getattr(repo, "db", repo)


def live_data(repo, period="month", money=True, now=None, ttl=20):
    """لوحة الدوام المباشرة للجوال (نفس حساب البرنامج). تُخزَّن ثوانيَ قليلة حتى لا يُعاد الحساب مع كل جوال."""
    from . import liveboard
    if period not in ("month", "week", "prev"):
        period = "month"
    key = (_ckey(repo), period); t = time.time(); c = _live_cache.get(key)
    if now is None and c and t - c[0] < ttl and _same_db(c, repo):
        items = c[1]
    else:
        items = liveboard.snapshot(repo, now, period); _live_cache[key] = (t, items, repo)
    n = now or datetime.now(); tot = liveboard.totals(items, n)
    if not money:
        tot["over_cost"] = 0
    tot["today_sec"] = int(tot["today_sec"])
    return {"now": n.strftime(A.FMT), "time": n.strftime("%H:%M"), "date": n.date().isoformat(), "period": period, "totals": tot,
            "currency": repo.setting("currency_symbol", "") or "₪", "items": [_live_item(i, money) for i in liveboard.arrange(items, sort="state", now=n)]}


def alerts_data(repo, now=None):
    """تنبيهات اللوحة بمفاتيح ثابتة — الجوال يُشعِر مرة واحدة لكل مفتاح."""
    from . import liveboard
    n = now or datetime.now(); day, month = n.date().isoformat(), n.strftime("%Y-%m"); out = []
    key = (_ckey(repo), "month"); c = _live_cache.get(key)
    fresh = bool(c and time.time() - c[0] < 60 and _same_db(c, repo))
    items = c[1] if (now is None and fresh) else liveboard.snapshot(repo, now)
    if now is None:
        _live_cache[key] = (time.time(), items, repo) if not fresh else c
    for i in items:
        if i["month_over"]:
            out.append({"key": "over:%d:%s" % (i["id"], month), "kind": "month_over", "name": i["name"], "text": "تجاوز ساعات الشهر (%g من %g س)" % (i["month_hours"], i["limit"])})
        if i["forgot"]:
            out.append({"key": "forgot:%d:%s" % (i["id"], day), "kind": "forgot", "name": i["name"], "text": "عدّاده يعمل منذ %s، ربما نسي بصمة الخروج" % liveboard.fmt_hms(i["today_sec"], False)})
        if i["day_done"] and i["state"] == "in":
            out.append({"key": "done:%d:%s" % (i["id"], day), "kind": "day_done", "name": i["name"], "text": "أكمل ساعات اليوم وما زال في الدوام"})
        if i["month_warn"]:
            out.append({"key": "warn:%d:%s" % (i["id"], month), "kind": "month_warn", "name": i["name"], "text": "اقترب من حد ساعات الشهر (%d%%)" % int(i["month_pct"])})
    return out


def inbox_data(repo, money=True, user=None):
    """كل ما ينتظر قرار المدير بمكان واحد: إجازات، مشاوير، سلف، تصحيح بصمة، تبديل وردية، طلبات للإدارة.
    user (100.39.1): حساب الجوال — الأنواع اللي ما بيقدر يعتمدها بتطلع فاضية."""
    from . import hrx
    names = {e["id"]: e["name"] for e in repo.employees(False)}
    er = errands.board(repo)
    loans = []
    sc = getattr(repo, "scope", None)                   # 100.30.1 (F16): نطاق أقسام الجوال
    mine = (lambda rows: [x for x in rows if x.get("emp_id") in names]) if sc else (lambda rows: rows)
    for r in mine(hrx.loan_requests(repo)):
        loans.append({"id": r["id"], "emp": names.get(r["emp_id"], "؟"), "amount": r.get("amount", 0) if money else None, "months": r.get("months", 0), "note": r.get("note", "")})
    pick = lambda rows, *ks: [{"id": x["id"], "emp": x.get("name", ""), "created": x.get("created", ""), **{k: x.get(k, "") for k in ks}} for x in rows]
    out = {"leaves": requests_data(repo), "errands": er["pending"], "out": er["out"], "loans": loans,
           "fixes": pick(mine(phonebox.fixes(repo, "pending")), "day", "t", "kind", "reason"), "swaps": pick(mine(phonebox.swaps(repo, "pending")), "with", "day", "note"),
           "asks": [{**x, "kind_label": phonebox.ASK_KINDS.get(x.get("kind"), x.get("kind", ""))} for x in pick(mine(phonebox.asks(repo, "pending")), "kind", "subject", "body")]}
    from . import otreq                                 # 100.38.0: طلبات الإضافي (خارج count: تطبيقات المدير القديمة ما بتعرضها)
    out["ots"] = [{"id": r["id"], "emp": names.get(r["emp_id"], "؟"), "day": r["day"], "hours": r["hours"], "note": r["note"], "created": r["created"]}
                  for r in otreq.requests(repo, "pending") if r["emp_id"] in names]
    for k in KIND_NEED:
        if not kind_ok(user, k):
            out[k] = []
    out["count"] = sum(len(out[k]) for k in ("leaves", "errands", "loans", "fixes", "swaps", "asks"))
    return out


def _scope_need(repo, emp_id):
    if not _in_scope(repo, emp_id):
        raise ApiError(403, "هذا الطلب لموظف خارج أقسام هذا الجوال")


def _errand_emp(repo, rid):
    """رقم موظف المشوار (None إن لم يوجد — errands.decide يتولى الرد عندها)."""
    if not getattr(repo, "scope", None):
        return None
    r = repo.db.one("SELECT emp_id FROM errands WHERE id=?", (rid,))
    return r["emp_id"] if r else None


def inbox_decide(repo, kind, rid, approve, by, reply="", user=None):
    """قرار موحّد. يرجع False إن كان الطلب مُعالجاً من قبل (idempotent)."""
    from . import hrx
    label = {"leaves": "طلب إجازة", "errands": "مشوار", "loans": "طلب سلفة", "fixes": "تصحيح بصمة", "swaps": "تبديل وردية", "asks": "طلب للإدارة", "ots": "طلب إضافي"}.get(kind)
    if not label:
        raise ApiError(404, "نوع طلب غير معروف")
    if not kind_ok(user, kind):
        raise ApiError(403, "ليس لديك صلاحية اعتماد %s" % label)
    try:
        if kind == "leaves":
            l = next((x for x in repo.leaves() if x["id"] == rid), None)
            if not l or l["status"] != "pending":
                return False
            _scope_need(repo, l["emp_id"])
            repo.set_leave_status(rid, "approved" if approve else "rejected", by)
        elif kind == "errands":
            if _errand_emp(repo, rid) is not None:
                _scope_need(repo, _errand_emp(repo, rid))
            if not errands.decide(repo, rid, approve, by):
                return False
        elif kind == "ots":
            from . import otreq
            x = otreq.get(repo, rid)
            if not x or x["status"] != "pending":
                return False
            _scope_need(repo, x["emp_id"])
            if not otreq.decide(repo, rid, approve, by):
                return False
        elif kind == "loans":
            x = next((x for x in hrx.loan_requests(repo) if x["id"] == rid), None)
            if not x:
                return False
            _scope_need(repo, x["emp_id"])
            hrx.decide_loan_request(repo, rid, approve, by)
        else:
            lst, fn = {"fixes": (phonebox.fixes, phonebox.decide_fix), "swaps": (phonebox.swaps, phonebox.decide_swap), "asks": (phonebox.asks, phonebox.decide_ask)}[kind]
            x = next((x for x in lst(repo, "pending") if x["id"] == rid), None)
            if not x:
                return False
            _scope_need(repo, x.get("emp_id"))
            fn(repo, rid, approve, by, str(reply or "")[:300]) if kind == "asks" else fn(repo, rid, approve, by)
    except ValueError as ex:
        raise ApiError(400, str(ex))
    repo.audit("mobile", "%s %s #%d من %s" % ("موافقة على" if approve else "رفض", label, rid, by))
    return True


_now_cache = {}


# ---------------------------------------------------------------- 101.1.0: طلبات «بموافقة المدير» من الجوال
APR_NEED_ACCOUNT = "طلبات الموافقة تحتاج جوالاً مرتبطاً بحساب مستخدم في البرنامج"
APR_SNOOZE = ("10m", "1h", "shift", "tomorrow")


def _apr_wait(created, now):
    try:
        return max(0, int((now - datetime.strptime(str(created)[:19], "%Y-%m-%d %H:%M:%S")).total_seconds() // 60))
    except (TypeError, ValueError):
        return 0


def _apr_item(r, now, until=""):
    return {"id": r["id"], "op": r.get("op"), "op_label": r.get("op_label"), "title": r.get("title") or r.get("op_label"),
            "usr": r.get("usr"), "who": r.get("usr_name") or r.get("usr"), "emp_id": r.get("emp_id") or 0,
            "old": r.get("old_txt") or "", "new": r.get("new_txt") or "", "reason": r.get("reason") or "",
            "created": r.get("created") or "", "wait_min": _apr_wait(r.get("created"), now), "snoozed_until": until}


def approvals_data(repo, user, now=None):
    """الطلبات المعلّقة اللي بيقدر حساب الجوال يقرّر فيها (ضمن أقسام الجوال)، الأقدم أولاً. المؤجّلة بقائمة لحالها."""
    from . import approvals
    if not user:
        raise ApiError(403, APR_NEED_ACCOUNT)
    n = now or datetime.now()
    sn = approvals._snooze_map(repo, user["username"])
    t = n.strftime("%Y-%m-%d %H:%M:%S")
    items, later = [], []
    for r in approvals.pending(repo, user):
        if int(r.get("emp_id") or 0) and not _in_scope(repo, r["emp_id"]):
            continue
        until = str(sn.get(str(r["id"])) or "")
        (later if until > t else items).append(_apr_item(r, n, until if until > t else ""))
    can = _perms.is_admin_user(user) or bool(items or later) or user["username"] in _apr_all_approvers(repo)
    return {"items": items, "snoozed": later, "count": len(items), "can": can, "undo": False}


def _apr_all_approvers(repo):
    try:
        d = json.loads(repo.setting("apr_approvers", "{}") or "{}")
    except ValueError:
        return set()
    return {str(x) for v in (d.values() if isinstance(d, dict) else ()) if isinstance(v, list) for x in v}


def _apr_until(when, now=None):
    from . import approvals
    n = now or datetime.now()
    if when == "10m":
        return n + timedelta(minutes=10)
    if when == "1h":
        return n + timedelta(hours=1)
    if when == "shift":
        return approvals.end_of_shift(n)
    if when == "tomorrow":
        return approvals.tomorrow_morning(n)
    raise ApiError(400, "وقت التأجيل غير صالح")


def approval_decide(repo, user, rid, data, dev_name=""):
    """موافقة أو رفض (بسبب اختياري) أو تأجيل («لاحقاً») لطلب واحد. القرار دائماً من approvals.approve/reject."""
    from . import approvals
    if not user:
        raise ApiError(403, APR_NEED_ACCOUNT)
    act = str(data.get("action") or "")
    if act not in ("approve", "reject", "snooze"):
        raise ApiError(400, "إجراء غير معروف")
    req = approvals.get(repo, rid)
    if not req:
        raise ApiError(404, "الطلب غير موجود")
    if not approvals.can_decide(repo, user, req):
        raise ApiError(403, "ليس لديك صلاحية البت في هذا الطلب")
    if int(req.get("emp_id") or 0):
        _scope_need(repo, req["emp_id"])
    if req["status"] != "pending":
        return {"ok": True, "already": True, "status": req["status"], "status_label": req.get("status_label")}
    if act == "snooze":
        until = approvals.snooze(repo, user["username"], rid, until=_apr_until(str(data.get("when") or "10m")))
        repo.audit("mobile", "تأجيل طلب الموافقة #%d حتى %s من جوال %s" % (rid, until, dev_name))
        return {"ok": True, "status": "pending", "snoozed_until": until}
    try:
        if act == "approve":
            out = approvals.approve(repo, user, rid)
        else:
            out = approvals.reject(repo, user, rid, str(data.get("reason") or "")[:400])
    except (ValueError, PermissionError) as ex:
        raise ApiError(400, str(ex))
    _live_cache.clear(); _now_cache.clear()
    repo.audit("mobile", "%s طلب الموافقة #%d (%s) من جوال %s" % ("موافقة على" if act == "approve" else "رفض", rid, req.get("title") or "", dev_name))
    return {"ok": True, "status": out["status"], "status_label": out.get("status_label"), "undo": False}


def approval_events(repo, user, evs):
    """أحداث «طلب موافقة جديد» اللي بتخص هالحساب بس: الطلب لسا معلّق وهو بيقدر يقرّر فيه."""
    from . import approvals
    if not user:
        return []
    out = []
    for e in evs:
        if e.get("kind") != "approvals":
            continue
        req = approvals.get(repo, e.get("ref") or 0) if e.get("ref") else None
        if req and req["status"] == "pending" and approvals.can_decide(repo, user, req) and (not int(req.get("emp_id") or 0) or _in_scope(repo, req["emp_id"])):
            out.append(dict(e, ref=req["id"]))
    return out


def now_data(repo, day=None, ttl=20):
    """100.30.1: «الآن» لتطبيق المدير تُخزَّن ثوانيَ قليلة (مثل لوحة الدوام live_data) — مع 5000 موظف كان كل مدير يعيد
    حساب يوم الشركة كلها مع كل تحديث."""
    if day is not None:
        return _now_data(repo, day)
    try:                                     # أي بصمة جديدة (جهاز/جوال) تُبطل الذاكرة فوراً: أكبر رقم بصمة (مفتاح أساسي، فوري)
        top = (repo.db.one("SELECT MAX(id) AS m FROM punches") or {}).get("m")
    except Exception:
        top = time.time()
    key, t = (_ckey(repo), date.today(), top), time.time()
    c = _now_cache.get(key)
    if c and _same_db(c, repo) and t - c[0] < ttl:
        return {**c[1], "time": datetime.now().strftime("%H:%M")}
    out = _now_data(repo, None)
    for k in [k for k, v in _now_cache.items() if k[1:] != key[1:] or t - v[0] >= ttl]:      # يوم/بصمة أقدم أو منتهي
        _now_cache.pop(k, None)
    _now_cache[key] = (t, out, repo)
    return out


NOW_PERMS = ("live", "employees")          # 100.30.1 (F17): من يرى «الآن» (من حضر/غاب/تأخر/انصرف بالأسماء)


def now_for(repo, dev):
    """100.30.1 (F17): «الآن» بحسب صلاحيات الجوال. قبل هذا كان أي جوال مدير مرتبط يرى من حضر ومن غاب ومن تأخر بالأسماء
    حتى لو سُحبت منه «لوحة الدوام» و«الموظفون». الآن: بلا إحداهما = نفس شكل الرد (التاريخ والوقت والمفاتيح كلها) بأعداد
    صفرية وقوائم فارغة، فتطبيق المدير القديم (الشاشة الرئيسية وفحص الإشعارات Notify.kt) يعمل دون أخطاء ولا يُشعر بأحد."""
    if any(k in dev_perms(dev) for k in NOW_PERMS):
        return now_data(repo)
    n = datetime.now()
    return {"date": n.date().isoformat(), "time": n.strftime("%H:%M"), "inside": 0, "left": 0, "late": 0, "absent": 0,
            "absent_list": [], "late_list": [], "left_list": [], "restricted": True}


def _now_data(repo, day=None):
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
    sc = getattr(repo, "scope", None)                   # 100.30.1 (F16): جوال مقيّد بأقسام يرى طلبات موظفي أقسامه فقط
    return [{"id": l["id"], "kind": repo.LEAVE_KINDS.get(l["kind"], (l["kind"], 0))[0], "emp": names.get(l["emp_id"], "؟"), "start": l["start_d"], "end": l["end_d"], "days": l["days"], "note": l["note"]}
            for l in repo.leaves() if l["status"] == "pending" and (not sc or l["emp_id"] in names)]


def _in_scope(repo, emp_id):
    """100.30.1 (F16): هل الموظف ضمن نطاق أقسام هذا الجوال؟ (بلا نطاق = نعم دائماً)."""
    if not getattr(repo, "scope", None):
        return True
    try:
        return repo.employee(int(emp_id)) is not None
    except (TypeError, ValueError):
        return False


def apk_path():
    return os.path.join(data_dir(), "OZ_HR_Mobile.apk")


def checkin_apk_path():
    return os.path.join(data_dir(), "AUREX_HR_Checkin.apk")


# ---------------------------------------------------------------- 100.24.1: التطبيقات داخل البرنامج تُنشر للجوالات تلقائياً
def _ver(v):
    try:
        return tuple(int(x) for x in str(v or "0").strip().split("."))
    except ValueError:
        return (0,)


def bundled_apk_dirs():
    out = []
    if getattr(sys, "frozen", False):
        out.append(os.path.join(os.path.dirname(sys.executable), "apk"))
    out.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "apk"))
    return out


def auto_publish_apks(repo, dirs=None):
    """ينشر تطبيقي الموظف والمدير المرفقين مع البرنامج إن كانا أحدث من المنشور (أو لم يُنشر شيء).
    الجوالات ترى التحديث عند اتصالها وتثبّته فوق النسخة القديمة. يرجع [(التطبيق، النسخة)] لما نُشر."""
    import re, shutil
    done = []
    for d in (dirs or bundled_apk_dirs()):
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            m = re.match(r"AUREX_HR_PRO_(Checkin|Mobile)_(\d+(?:\.\d+)+)\.apk$", f)
            if not m:
                continue
            kind, ver = m.groups()
            key, dst = ("mobile_checkin_apk_version", checkin_apk_path()) if kind == "Checkin" else ("mobile_apk_version", apk_path())
            cur = repo.setting(key, "")
            if _ver(ver) > _ver(cur) or (_ver(ver) == _ver(cur) and not os.path.exists(dst)):
                shutil.copyfile(os.path.join(d, f), dst + ".tmp"); os.replace(dst + ".tmp", dst)
                repo.set_setting(key, ver); done.append((kind, ver))
                try:
                    repo.audit("mobile", "نشر تلقائي لتحديث %s %s من حزمة البرنامج" % ("تطبيق الموظف" if kind == "Checkin" else "تطبيق المدير", ver))
                except Exception:
                    pass
        break                                              # أول مجلد موجود فقط (المثبّت قبل مجلد التطوير)
    return done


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
        raise ApiError(400, "وقت التسجيل في المستقبل: اضبط ساعة الجوال")
    if d < now - OFFLINE_MAX_AGE:
        raise ApiError(400, "التسجيل أقدم من يومين: راجع المدير")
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
    from . import netlink                                 # 100.30.1 (F22): علامة الموقع الوهمي تُحترم في الاستراحة كالبصمة
    if netlink.gps_mode_for(repo, e) != "off":
        _refuse_fake_gps(repo, e, data, "استراحة")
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
            raise ApiError(409, "أنت خارج بإذن: سجّل رجوعك أولاً")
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
        raise ApiError(409, "سجّلت دخولك وخروجك اليوم: لا يُسمح بتكرار التسجيل")
    if ts and abs((when - datetime.strptime(ts[0], A.FMT)).total_seconds()) < 60:
        raise ApiError(409, "تم تسجيل الدخول للتو: انتظر دقيقة قبل تسجيل الخروج")


def _refuse_fake_gps(repo, e, data, what):
    """علامة «موقع وهمي» (mk) التي يرسلها تطبيق الحضور: تُرفض حسب إعداد «رفض الموقع الوهمي» (geo_nofake، مفعّل افتراضياً)."""
    if (data or {}).get("mk") and repo.setting("geo_nofake", "1") == "1":
        repo.audit("mobile", "رفض %s بموقع وهمي (Fake GPS): %s" % (what, e["name"]))
        raise ApiError(403, "تم كشف موقع وهمي (Fake GPS)، أوقف برنامج تغيير الموقع وأعد المحاولة")


def do_checkin(repo, eid, data=None):
    """بصمة من جوال الموظف. مع المفتاح t = تسجيل محفوظ دون اتصال (وقت الضغط من الجوال، مصدره mobile-offline
    ويظهر للمدير بعلامة مراجعة). التكرار آمن: نفس (الموظف، الوقت) لا يُسجَّل مرتين."""
    e = repo.employee(eid)
    if not e or not e["active"]:
        raise ApiError(404, "الموظف غير موجود أو معطَّل")
    from . import workunits                               # 100.18.0: طرق البصمة ونطاق الموقع حسب فرع الموظف
    if not workunits.mobile_allowed(repo, e):
        raise ApiError(403, "بصمة الجوال غير مفعّلة لفرعك، سجّل على جهاز البصمة")
    from . import netlink                                 # 100.25.0: الموقع حسب خيار مدير النظام (معطّل/تسجيل/إلزامي) + استثناء موظفين
    gmode = netlink.gps_mode_for(repo, e); g = (data or {}).get("g")
    if gmode != "off":
        _refuse_fake_gps(repo, e, data, "بصمة")
        ok, why = phonebox.geo_check(repo, g, workunits.geo_for(repo, e))
        if not ok:
            repo.audit("mobile", "رفض بصمة خارج النطاق: %s، %s" % (e["name"], why))
            raise ApiError(403, ("أنت " + why + " البصمة مسموحة داخل نطاق الشركة فقط") if "خارج" in why else "لا يمكن التسجيل: " + why + " فعّل الموقع (GPS) في الجوال")
        if why:
            repo.audit("mobile", "تنبيه موقع: %s، %s" % (e["name"], why))
        if g:
            try:
                repo.audit("mobile", "موقع بصمة %s: %.5f, %.5f" % (e["name"], float(g[0]), float(g[1])))
            except (TypeError, ValueError, IndexError):
                pass
    t = (data or {}).get("t")
    if t and not appctl.can(repo, eid, "offline"):
        raise ApiError(403, "التسجيل دون اتصال غير مفعّل لحسابك")
    if break_info(repo, e)["open"] and not t:
        raise ApiError(409, "أنت في استراحة: سجّل رجوعك من الاستراحة أولاً")
    if t:
        d = event_time(t)
        ts = d.strftime(A.FMT)
        if not _punch_exists(repo, e["code"], ts):
            _once_a_day(repo, e["code"], d.date(), d)
        repo.add_punches(0, [(e["code"], ts, 0, 0)], "mobile-offline")
        errands.close_on_punch(repo, eid, d)
        repo.audit("mobile", "تسجيل بصمة دون اتصال من جوال الموظف: %s، وقت الضغط %s، وصل %s" % (e["name"], ts, datetime.now().strftime("%Y-%m-%d %H:%M")))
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
            ev.append({"k": "errand_out", "t": er["out_ts"][11:16], "label": "خروج بإذن: %s" % er["place"], "off": False})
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


# ---------------------------------------------------------------- 100.24.0: جدار حماية لكل جهاز
DEFAULT_POL = {"lan": True, "ext": True, "hours": False, "grace": 30, "contract": True, "until": "", "xok": False, "xuntil": ""}


def device_pol(d):
    return {**DEFAULT_POL, **((d or {}).get("pol") or {})}


def device_policy_block(repo, d, ip, now=None):
    """سبب رفض الطلب حسب جدار هذا الجهاز، أو "" إن كان مسموحاً."""
    pol = device_pol(d); now = now or datetime.now()
    if d.get("paused"):
        return "هذا الجوال متوقف مؤقتاً من الإدارة"
    internal = is_lan(ip, lan_nets(repo))                # 100.30.2: بلا 100.64/10 — ليست شبكة الشركة
    if internal and not pol["lan"]:
        return "هذا الجوال غير مسموح له من داخل الشركة"
    if not internal:
        from . import netlink                                # 100.25.0: داخل الشركة فقط + استثناء أجهزة محددة
        if netlink.emp_lan_only(repo):
            why = netlink.ext_exception_block(d, now)
            if why:
                return why
        elif not pol["ext"]:
            return "هذا الجوال غير مسموح له من خارج الشركة، اتصل بشبكة الشركة"
    e = repo.employee(d.get("emp_id")) if d.get("emp_id") else None
    end = str(pol.get("until") or "")
    if pol.get("contract", True) and e and str(e.get("contract_end") or "").strip():
        ce = str(e["contract_end"]).strip()[:10]
        end = min(end, ce) if end else ce
    if end:
        try:
            if now.date() > datetime.strptime(end[:10], "%Y-%m-%d").date():
                return "انتهت مدة عقد/صلاحية هذا الجوال (%s)، راجع الإدارة" % end[:10]
        except ValueError:
            pass
    if pol["hours"] and e:
        sh = emp_shift(repo, e)
        a, b = sh.get("shift_start", ""), sh.get("shift_end", "")
        if not a or not b:
            return "لا توجد وردية لك اليوم، الجوال مغلق خارج الدوام"
        try:
            g = timedelta(minutes=int(pol.get("grace") or 0))
            st = datetime.combine(now.date(), datetime.strptime(a, "%H:%M").time()) - g
            en = datetime.combine(now.date(), datetime.strptime(b, "%H:%M").time()) + g
            if en <= st:                                     # وردية تعبر منتصف الليل
                en += timedelta(days=1)
                if now < st - timedelta(hours=12):
                    st -= timedelta(days=1); en -= timedelta(days=1)
            if not (st <= now <= en):
                return "الجوال مغلق خارج وقت دوامك (%s – %s)" % (a, b)
        except ValueError:
            pass
    return ""


def unlink_idle(state, days=30, now=None):
    """100.24.0: فصل جوالات المدير غير المستخدمة منذ N يوماً. يرجع عدد الجوالات المفصولة."""
    now = now or datetime.now(); n = 0
    for did, d in list(state.devices().items()):
        if not d.get("active"):
            continue
        ref = d.get("last_seen") or d.get("created") or ""
        try:
            if (now - datetime.strptime(ref[:16], "%Y-%m-%d %H:%M")).days >= days and state.revoke(did):
                state.shield.log("link", d.get("ip", ""), "فصل جوال مدير %s تلقائياً" % d.get("name", ""), "فُصل", "لم يُستخدم %d يوماً" % days, by="النظام"); n += 1
        except ValueError:
            continue
    return n


def set_device_pol(state, did, pol=None, paused=None):
    with state.lock:
        devs = state.emp_devices()
        if did not in devs:
            return False
        if pol is not None:
            devs[did]["pol"] = {**device_pol(devs[did]), **{k: v for k, v in pol.items() if k in DEFAULT_POL}}
        if paused is not None:
            devs[did]["paused"] = bool(paused)
        state._save_emp(devs)
    state.repo.audit("mobile", "تعديل جدار جوال: %s" % devs[did]["name"])
    return True


def emp_day(repo, e):
    """كل ما تحتاجه شاشة تطبيق الموظف."""
    return {**checkin_status(repo, e["code"]), "state": day_state(repo, e["code"]), "errand": errands.public(errands.latest(repo, e["id"])), "events": day_events(repo, e),
            **emp_shift(repo, e), "brk": break_info(repo, e), **appctl.payload(repo, e["id"]), "hours": emp_hours(repo, e), "now": datetime.now().strftime(A.FMT),
            "gps": __import__("zkdesk.netlink", fromlist=["x"]).gps_mode_for(repo, e)}


def emp_hours(repo, e):
    """100.16.0: ساعات دوام الموظف (اليوم + من بداية الشهر + المطلوب) لشاشة الدوام بالتطبيق. لا يُفشل الشاشة أبداً."""
    try:
        from . import liveboard
        return liveboard.employee_hours(repo, e["id"])
    except Exception:
        return {}


def errand_request(repo, e, data, need_in=True):
    """طلب إذن خروج بكل قيود الإدارة (مفتاح الخدمة، الاستراحة، أقصى مدة، الحد الشهري، الموافقة التلقائية).
    مشترك بين تطبيق الجوال وتيليجرام (need_in=False هناك: الطلب قد يسبق الحضور). يرجع رقم الطلب."""
    eid = e["id"]
    if not appctl.can(repo, eid, "errand"):
        raise ApiError(403, "الخروج بإذن غير مفعّل لحسابك")
    if need_in and day_state(repo, e["code"]) == "none":
        raise ValueError("سجّل حضورك أولاً")
    if break_info(repo, e)["open"]:
        raise ValueError("أنت في استراحة: سجّل رجوعك أولاً")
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
                raise ValueError("أنت في استراحة: سجّل رجوعك أولاً")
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


def do_ot_request(repo, eid, data):
    """100.38.0: طلب إضافي من جوال الموظف: {day, hours, note}. list=1 يرجّع طلباته."""
    from . import otreq
    e = repo.employee(eid)
    if not e or not e["active"]:
        raise ApiError(404, "الموظف غير موجود أو معطَّل")
    if data.get("list"):
        return {"enabled": otreq.enabled(repo), "items": [{"day": r["day"], "hours": r["hours"], "status": r["status"], "status_ar": otreq.STATUS_AR[r["status"]]}
                                                          for r in otreq.requests(repo, None, eid)[:10] if r["src"] != "manager"]}
    try:
        otreq.add(repo, e, data.get("day"), data.get("hours"), data.get("note", ""), "phone")
    except (ValueError, TypeError) as ex:
        raise ApiError(400, str(ex) if isinstance(ex, ValueError) else "بيانات غير صالحة")
    return {"ok": True}


def do_phone_request(repo, eid, what, data):
    e = repo.employee(eid)
    if not e or not e["active"]:
        raise ApiError(404, "الموظف غير موجود أو معطَّل")
    try:
        if what == "ack":
            phonebox.ack(repo, eid, data.get("id"), e)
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
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", str(month)):       # 100.51.1: «2026-1» كان يُقبل
        raise ApiError(400, "شهر غير صالح")
    res = A.month_all(repo, month, eid)
    if not res:
        raise ApiError(404, "لا توجد بيانات")
    r = res[0]; s = r["s"]
    kinds = {"present": "g", "late": "y", "absent": "r", "leave": "l", "unpaid": "l", "off": "o", "offwork": "g", "holiday": "o", "incomplete": "y"}
    days = [{"d": int(str(row["date"])[8:10]) or i + 1, "k": kinds.get(row["kind"], "")} for i, row in enumerate(r["rows"])]
    from . import discipline                            # 100.38.0: درجة الانضباط والإضافي غير المعتمد
    sc = discipline.score_rows(r["rows"])
    return {"month": month, "present": s["present"], "absent": s["absent"], "late_days": s["late_days"], "leave_days": s["leave_days"],
            "work_days": s["work_days"], "hours": s["hours"], "ot": s["ot"], "ot_wait": s.get("ot_wait", 0), "score": sc["score"],
            "grade": discipline.grade(sc["score"]), "days": days}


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
            out.append({"i": "✓" if x["status"] == "approved" else "✗", "t": "%s طلب إجازتك (%s → %s)" % ("وافق المدير على" if x["status"] == "approved" else "رفض المدير", x["start_d"], x["end_d"]), "d": str(x.get("created", ""))[:10]})
    from . import hrx
    for st, ok in (("approved", True), ("rejected", False)):
        for r in hrx.loan_requests(repo, st):
            if r["emp_id"] == eid and str(r.get("created", ""))[:10] >= cut:
                out.append({"i": "•" if ok else "✗", "t": "%s طلب سلفتك (%s)" % ("وافق المدير على" if ok else "رفض المدير", r["amount"]), "d": str(r["created"])[:10]})
    from . import otreq                                 # 100.38.0: قرار المدير على طلب الإضافي
    for r in otreq.requests(repo, None, eid):
        if r["status"] != "pending" and r["src"] != "manager" and str(r.get("decided", ""))[:10] >= cut:
            ok = r["status"] == "approved"
            out.append({"i": "•" if ok else "✗", "t": "%s طلب الإضافي ليوم %s (%s ساعة)" % ("وافق المدير على" if ok else "رفض المدير", r["day"], r["hours"]),
                        "d": str(r["decided"])[:10]})
    e = repo.employee(eid)
    y = date.today() - timedelta(days=1)
    ts = _day_punches(repo, e["code"], y) if e else []
    if len(ts) == 1:
        out.append({"i": "•", "t": "لم تسجّل خروجك أمس: راجع المدير", "d": y.isoformat()})
    for x in phonebox.fixes(repo, emp_id=eid):
        if x["status"] != "pending" and x["created"][:10] >= cut:
            out.append({"i": "✓" if x["status"] == "approved" else "✗", "t": "%s طلب تصحيح بصمتك (%s %s)" % ("اعتُمد" if x["status"] == "approved" else "رُفض", x["day"], x["t"]), "d": x["created"][:10]})
    for x in phonebox.swaps(repo, emp_id=eid):
        if x["status"] != "pending" and x["created"][:10] >= cut:
            out.append({"i": "✓" if x["status"] == "approved" else "✗", "t": "%s طلب تبديل الوردية مع %s" % ("اعتُمد" if x["status"] == "approved" else "رُفض", x["with"]), "d": x["created"][:10]})
    for x in phonebox.asks(repo, emp_id=eid):
        if x["status"] != "pending" and x["created"][:10] >= cut:
            out.append({"i": "✓" if x["status"] == "approved" else "✗", "t": "%s طلبك للإدارة: %s%s" % ("قُبل" if x["status"] == "approved" else "رُفض", x["subject"], (" — " + x["reply"]) if x.get("reply") else ""), "d": x["created"][:10]})
    note = repo.setting("mobile_notice", "").strip()
    if note:
        out.insert(0, {"i": "•", "t": note[:300], "d": repo.setting("mobile_notice_day", "")})
    out.sort(key=lambda z: z["d"], reverse=True)
    return {"items": out[:20], "broadcasts": phonebox.broadcasts_for(repo, e, internal)}


CHECKIN_PAGE = """<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>AUREX HR PRO: تسجيل حضور</title>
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
  .msg{margin-top:14px;font-size:14px;min-height:20px} .ok{color:#059669} .err{color:#e11d48} .loan{background:#d97706;color:#fff} .otb{background:#0f766e;color:#fff}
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
// واحدة عند الربط، ثم نطلب تأكيده (يفتح نفس شاشة البصمة/الوجه) قبل كل تسجيل، بلا أي اتصال بجهاز البصمة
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
    <h1>AUREX HR PRO</h1><p class="sub">تسجيل حضور وانصراف بالجوال، أدخل رقم موظفك ورمزك الشخصي أول مرة فقط</p>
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
    <div class="name"> ${esc(store.get("mh_name"))}</div>
    <div class="times" id="times">جارٍ التحميل...</div>
    <button class="in" onclick="punch()"> تسجيل حضور</button>
    <button class="out" onclick="punch()"> تسجيل انصراف</button>
    <button class="primary" onclick="screenLeave()"> طلب إجازة</button>
    <button class="loan" onclick="screenLoan()"> طلب سلفة</button>
    <button class="otb" onclick="screenOt()"> طلب إضافي</button>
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
window.screenOt = function(err){
  render(`
    <h1>طلب إضافي</h1>
    <p class="sub">اليوم</p><input id="oday" type="date">
    <input id="ohours" type="number" min="0.25" max="16" step="0.25" inputmode="decimal" placeholder="كم ساعة؟">
    <input id="onote" placeholder="السبب (اختياري)" maxlength="200">
    <button class="primary" onclick="sendOt()">إرسال الطلب</button>
    <div class="msg ${err?'err':''}" id="lmsg"></div>
    <a class="reset" onclick="screenMain()">رجوع</a>`);
  $("#oday").value = new Date(Date.now() - new Date().getTimezoneOffset()*60000).toISOString().slice(0,10);
  if(err) $("#lmsg").textContent = err;
};
window.sendOt = async function(){
  const body = {day:$("#oday").value, hours:Number($("#ohours").value), note:$("#onote").value};
  if(!body.day || !body.hours) return screenOt("حدّد اليوم وعدد الساعات");
  try{ await signedFetch(API+"/checkin/ot", body, {"X-EmpDevice": store.get("mh_id")}); screenMain("أُرسل طلب الإضافي، بانتظار موافقة الإدارة", true); }
  catch(e){ screenOt(e.message); }
};
window.doReset = function(){ store.del("mh_id"); store.del("mh_secret"); store.del("mh_name"); store.del("mh_cred"); screenPair(); };
async function refreshTimes(){
  try{ const j = await signedFetch(API+"/checkin_status", null, {"X-EmpDevice": store.get("mh_id")});
    $("#times").textContent = j.first ? ("أول حضور " + j.first + (j.last!==j.first? "، آخر بصمة " + j.last : "")) : "لا توجد بصمة اليوم بعد"; }catch(e){}
}
window.punch = async function(){
  render_loading();
  const credOk = await biometricVerify(store.get("mh_cred"));
  if(!credOk){ screenMain("تعذّر التحقق ببصمة/وجه الجوال، حاول مجدداً", false); return; }
  try{
    const j = await signedFetch(API+"/checkin", {}, {"X-EmpDevice": store.get("mh_id")});
    screenMain("تم تسجيل الوقت " + j.time + " ✓", true);
  }catch(e){ screenMain(e.message, false); }
};
function render_loading(){ const t=$("#times"); if(t) t.textContent = " ..."; }

if(store.get("mh_secret")) screenMain(); else screenPair();
</script>
</body></html>"""


def need(repo, eid, svc):
    """الخادم يرفض أي خدمة لم يسمح بها المدير، حتى لو أُرسل الطلب من خارج التطبيق."""
    if not appctl.can(repo, eid, svc):
        raise ApiError(403, "خدمة «%s» غير مفعّلة لحسابك، راجع الإدارة" % appctl.SVC_AR.get(svc, svc))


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


def _account_gate(r):
    """100.29.2: نفس قيود شاشة الدخول بالبرنامج: الحساب المقفل بعد محاولات خاطئة، وساعات الدخول المسموحة."""
    from . import perms
    mins = perms.lock_minutes((r or {}).get("locked_until"))
    if mins:
        raise ApiError(403, "الحساب مقفل مؤقتاً بسبب محاولات دخول خاطئة. حاول بعد %d دقيقة." % mins)
    if not perms.hours_ok((r or {}).get("login_hours")):
        raise ApiError(403, "حسابك مسموح له بالدخول فقط بين %s." % str(r.get("login_hours")).replace("-", " و "))


def dash_pw_fp(u):
    """100.37.1: بصمة كلمة سر الحساب الحالية — الجلسة مربوطة بها، فتغيير كلمة السر (أو إعادة تعيينها) يُنهي كل جلسات
    اللوحة المفتوحة بها فوراً. لا تُرسل للجوال ولا تُحفظ إلا بذاكرة الخادم."""
    return hashlib.sha256(("aurex-dash|%s" % ((u or {}).get("pass_hash") or "")).encode("utf-8")).hexdigest()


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
        if not isinstance(data, dict):
            raise ApiError(400, "JSON غير صالح")
        u = str(data.get("u", "")).strip().lower()[:64]; pw = str(data.get("p", ""))[:256]
        # 100.39.1: عدّاد فشل خاص باللوحة (بالذاكرة: الاسم، الاسم+العنوان، العنوان) — قبل كانت اللوحة تكتب على
        # fail_count/locked_until نفسها تبع دخول البرنامج، فأي حدا من برّا يغلط 5 مرات بيقفل دخول المدير على الكمبيوتر.
        keys = ("dash:" + u, "dashuip:%s|%s" % (u, ip), "daship:" + ip)
        if security.locked(*keys):
            raise ApiError(429, "محاولات كثيرة: حاول بعد دقائق")
        r = st.repo.db.one("SELECT * FROM users WHERE username=? AND active=1", (u,))
        r = dict(r) if r else None
        if r and perms.lock_minutes(r.get("locked_until")):              # الحساب المقفل (من البرنامج) لا يجرّب كلمات سر أصلاً
            raise ApiError(429, "الحساب مقفل مؤقتاً بسبب محاولات دخول خاطئة")
        if not security.check_user_pw(r, pw):
            security.fail(*keys); st.fail(ip, "login", u)
            if r and security.locked("dash:" + u):
                try:
                    from . import protect
                    protect.record_incident("إيقاف دخول لوحة الجوال للحساب «%s» مؤقتاً بعد %d محاولات خاطئة (آخرها من %s)، دخول البرنامج ما تأثّر" % (u, DASH_MAX_FAILS, ip))
                except Exception:
                    pass
            raise ApiError(401, "بيانات الدخول غير صحيحة")
        _account_gate(r)
        if not dash_allowed(r):
            raise ApiError(403, "هذا الحساب لا يملك صلاحية تقارير الدوام")
        security.ok_login(*keys)                                         # 100.39.1: ما بيصفّر عدّاد دخول البرنامج
        tok = secrets.token_urlsafe(32)
        with st.lock:
            t = st.now(); st.dash = {k: v for k, v in getattr(st, "dash", {}).items() if v["exp"] > t}
            st.dash[tok] = {"uid": r["id"], "user": u, "exp": t + DASH_TTL, "pw": dash_pw_fp(r)}     # 100.37.1: مربوطة بكلمة السر الحالية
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
            raise ApiError(401, "انتهت الجلسة: ادخل من جديد")
        r = st.repo.db.one("SELECT * FROM users WHERE id=? AND active=1", (ses["uid"],))
        if r and not ceq(ses.get("pw", ""), dash_pw_fp(dict(r))):     # 100.37.1: تغيّرت كلمة السر بعد الدخول = الجلسة ملغاة
            with st.lock:
                getattr(st, "dash", {}).pop(tok, None)
            raise ApiError(401, "تغيّرت كلمة المرور: ادخل من جديد")
        if not r or not dash_allowed(dict(r)):
            raise ApiError(401, "الحساب لم يعد مسموحاً")
        return J(fieldperms.scrub(dashdata.today_summary(unscoped(st.repo, perms.scope(dict(r)))), fieldperms.levels(dict(r))))   # نطاق أقسام مستخدم اللوحة نفسه، لا مستخدم سطح المكتب
    if method == "POST" and path == "/dash/logout":                    # 100.37.1: خروج يلغي الرمز من الخادم نفسه (لا من المتصفح فقط)
        tok = headers.get("X-Dash", "")
        with st.lock:
            ses = getattr(st, "dash", {}).pop(tok, None) if tok else None
        if ses:
            try:
                st.repo.audit("mobile", "خروج من لوحة المدير على الجوال: %s من %s" % (ses.get("user", ""), ip))
            except Exception:
                pass
        return J({"ok": True})
    raise ApiError(404, "غير موجود")


def mgr_actor(dev, acct=None):
    """100.41.0: الفاعل بسجل التعديلات لطلب من جوال المدير: اسم مستخدم الحساب المربوط، وإلا اسم الجوال."""
    if acct and acct.get("username"):
        return str(acct["username"])
    return "جوال: %s" % ((dev or {}).get("name") or "؟")


def phone_pc(name, ip):
    """100.41.0: خانة «الجهاز» بسجل التعديلات لطلب جاي من جوال («جوال · Galaxy A54 · 10.0.0.5»)."""
    return " · ".join(x for x in ("جوال", str(name or "").strip()[:40], str(ip or "").strip()) if x)


def emp_actor(repo, eid):
    """100.41.0: «موظف: <رقمه>» — الفاعل لطلبات الموظف من جواله أو من تيليجرام."""
    try:
        e = repo.db.one("SELECT code FROM employees WHERE id=?", (int(eid),))
    except Exception:
        e = None
    return "موظف: %s" % ((e or {}).get("code") or eid)


def handle(st, method, raw_path, body, headers, ip):
    """يعالج طلباً ويرجع (status, content_type, bytes). كل الأخطاء ApiError.
    100.41.0: كل الطلب جوّا repo.acting — قبل التحقق «جوال · العنوان»، وبعده الحساب/الموظف الحقيقي (verify/verify_emp)،
    فما في تعديل من الخادم بينكتب باسم مستخدم سطح المكتب."""
    with st.repo.acting("جوال", phone_pc("", ip)):
        return _handle(st, method, raw_path, body, headers, ip)


def _handle(st, method, raw_path, body, headers, ip):
    st.firewall(ip, headers)
    u = urlparse(raw_path); path, q = u.path, {k: v[0] for k, v in parse_qs(u.query).items()}
    J = lambda o, s=200: (s, "application/json; charset=utf-8", json.dumps(o, ensure_ascii=False).encode("utf-8"))
    if st.repo.setting("mobile_enabled", "0") != "1":
        raise ApiError(503, "الربط غير مفعّل")
    st.emp_lan_check(path, headers, ip)                                # 100.30.2: تطبيق الموظف من داخل شبكة الشركة فقط
    if method == "GET" and path == API + "/ping":
        return J({"ok": True, "app": "OZ_HR", "live": 1})              # 100.36.0: التطبيقات 2.4.0 تستعمل /checkin/home و/checkin/wait فقط عند رؤية هذا
    if method == "GET" and path == "/checkin":
        return 200, "text/html; charset=utf-8", CHECKIN_PAGE.encode("utf-8")
    if path.startswith("/dash"):
        return dash_route(st, method, path, body, headers, ip, J)
    try:
        data = json.loads(body.decode("utf-8")) if body else {}
    except ValueError:
        raise ApiError(400, "JSON غير صالح")
    if not isinstance(data, dict):                                     # 100.29.2: [] أو "x" كانا يسببان خطأ 500
        raise ApiError(400, "JSON غير صالح")
    if method == "POST" and path == API + "/pair":
        return J(st.pair(str(data.get("code", "")), str(data.get("name", "")), str(data.get("dev", "")), str(data.get("cert", "")), ip,
                         str(data.get("vcode", "")), str(data.get("u", "")), str(data.get("p", ""))))
    if method == "POST" and path == API + "/pair/status":
        return J(st.poll(str(data.get("pair_id", "")), str(data.get("poll", ""))))
    if method == "POST" and path == API + "/pair/emp":
        return J(st.emp_pair(str(data.get("code", "")), str(data.get("pin", "")), str(data.get("dev", "")), ip))
    if method == "POST" and path == API + "/pair/emp/qr":
        return J(st.emp_pair_qr(str(data.get("token", "")), str(data.get("dev", "")), str(data.get("cert", "")), ip, str(data.get("vcode", ""))))
    if method == "POST" and path == API + "/checkin":
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        with st.lock:                                          # 100.51.1: ضغطتان متزامنتان ما بتسجّلا بصمتين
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
        return J(emp_inbox(st.repo, info["emp_id"], is_lan(ip, lan_nets(st.repo))))
    if method == "POST" and path in (API + "/checkin/month", API + "/checkin/leaves", API + "/checkin/payslip"):
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        need(st.repo, info["emp_id"], {"month": "month", "leaves": "leave", "payslip": "payslip"}[path.rsplit("/", 1)[1]])
        fn = {"month": emp_month, "leaves": emp_leaves, "payslip": emp_payslip}[path.rsplit("/", 1)[1]]
        return J(fn(st.repo, info["emp_id"], *([data.get("month")] if path.rsplit("/", 1)[1] in ("month", "payslip") else [])))
    if method == "POST" and path in (API + "/checkin/sign/list", API + "/checkin/sign/doc", API + "/checkin/sign", API + "/checkin/sign/reject"):
        did, info = st.verify_emp(method, raw_path, headers, body, ip)     # 100.22.0: التوقيع الإلكتروني
        from . import esign
        what = path.rsplit("/", 1)[1]
        try:
            if what == "list":
                return J({"docs": esign.for_emp(st.repo, info["emp_id"])})
            if what == "doc":
                d = esign.get(st.repo, data.get("id") or 0)
                if not d or d["emp_id"] != info["emp_id"]:
                    raise ApiError(404, "المستند غير موجود")
                return J({k: d.get(k) for k in ("id", "title", "body", "kind", "created", "status", "signed_at")})
            if what == "reject":
                return J(esign.reject(st.repo, info["emp_id"], data.get("id"), data.get("reason")))
            with st.lock:
                return J(esign.sign(st.repo, info["emp_id"], data.get("id"), data.get("sig"), data.get("name"), ip, did))
        except (ValueError, PermissionError) as e:
            raise ApiError(400, str(e))
    if method == "POST" and path == API + "/checkin/loan":
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        need(st.repo, info["emp_id"], "loan")
        return J(do_loan_request(st.repo, info["emp_id"], data))
    if method == "POST" and path == API + "/checkin/ot":                     # 100.38.0: طلب إضافي
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        need(st.repo, info["emp_id"], "ot")
        return J(do_ot_request(st.repo, info["emp_id"], data))
    if method == "GET" and path == API + "/checkin/wait":                  # 100.36.0: انتظار التغيير بدل السؤال كل دقيقة
        st.verify_emp(method, raw_path, headers, body, ip)
        return J({"v": livewait(q.get("v"))})
    if method == "POST" and path == API + "/checkin/home":                  # 100.36.0: الشاشة الرئيسية بطلب واحد
        did, info = st.verify_emp(method, raw_path, headers, body, ip)
        e = st.repo.employee(info["emp_id"])
        status = emp_day(st.repo, e) if e else {"count": 0, "first": "", "last": "", "state": "none", "errand": None}
        try:
            inbox = emp_inbox(st.repo, info["emp_id"], is_lan(ip, lan_nets(st.repo)))
        except ApiError:
            inbox = None
        from . import livesig
        return J({"status": status, "inbox": inbox, "v": livesig.version()})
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
    if method == "GET" and path == API + "/wait":                           # 100.36.0: انتظار التغيير (جوال المدير)
        return J({"v": livewait(q.get("v"))})
    if method == "GET" and path == API + "/batch":                          # 100.36.0: عدة شاشات بطلب واحد
        out = {}
        for sub in [x for x in (q.get("p") or "").split(",") if x][:8]:
            su = urlparse(sub)
            if not su.path.startswith(API + "/") or su.path in (API + "/batch", API + "/wait") or "/apk" in su.path:
                out[sub] = {"error": "غير مسموح"}; continue
            try:
                out[sub] = json.loads(_mgr_route(st, did, dev, "GET", su.path, {k: v[0] for k, v in parse_qs(su.query).items()}, {}, J)[2].decode("utf-8"))
            except ApiError as ex:
                out[sub] = {"error": ex.msg, "status": ex.status}
        from . import livesig
        return J({"r": out, "v": livesig.version()})
    return _mgr_route(st, did, dev, method, path, q, data, J)


def livewait(v):
    """100.36.0: ينتظر حتى 20 ثانية تغيّراً في بيانات البرنامج (انظر livesig). v = آخر نسخة رآها الجوال."""
    from . import livesig
    try:
        v = int(v)
    except (TypeError, ValueError):
        return livesig.version()                                          # أول مرة: أعطه النسخة الحالية فوراً
    return livesig.wait(v, 20)


def _mgr_route(st, did, dev, method, path, q, data, J):
    """طلبات تطبيق المدير بعد التحقق من التوقيع (فُصلت في 100.36.0 لتُستعمل أيضاً من /batch)."""
    acct = dev_account(st.repo, dev)                                     # 100.39.1: صلاحيات الحساب الحالية مش وقت الربط
    dev = cap_dev(dev, acct)
    flv = fieldperms.levels(acct) if acct else None                     # 100.41.0: الحقول المخفية/المقنّعة لحساب هالجوال
    if flv is not None:
        J = (lambda o, s=200, _J=J: _J(fieldperms.scrub(o, flv), s))   # كل رد JSON بيمرّ من هون — المخفي ما بيطلع أبداً
    repo = unscoped(st.repo, dev_scope(dev))                              # 100.30.1 (F16): جوال مقيّد بأقسام حسابه
    money = "payroll" in dev_perms(dev); by = mgr_actor(dev, acct)              # 100.41.0: اسم الحساب المربوط (كان «mobile:اسم الجوال»)
    if method == "POST" and path == API + "/pin-reset/request":
        st.reset_request(did); return J({"ok": True})
    if method == "POST" and path == API + "/pin-reset/confirm":
        return J(st.reset_confirm(did, data.get("code")))
    if method == "GET" and path == API + "/me":
        return J(me_data(repo, dev))
    if method == "GET" and path == API + "/live":
        dev_need(dev, "live"); return J(live_data(repo, q.get("period") or "month", money))
    if method == "GET" and path == API + "/alerts":
        return J(alerts_data(repo) if "live" in dev_perms(dev) else [])
    if method == "GET" and path == API + "/events":                       # 100.21.0: إشعارات النظام والحماية
        from . import events
        evs = events.since(repo, q.get("since") or 0, dev_perms(dev))     # 101.1.0: «approvals» لمين بيقدر يقرّر بس
        evs = sorted(evs + approval_events(repo, acct, events.since(repo, q.get("since") or 0)), key=lambda e: e.get("id", 0))
        return J({"events": evs, "last": events.last_id(repo)})
    if method == "GET" and path == API + "/approvals":                     # 101.1.0: طلبات «بموافقة المدير»
        return J(approvals_data(repo, acct))
    if method == "POST" and path.startswith(API + "/approvals/"):
        try:
            rid = int(path.rsplit("/", 1)[1])
        except ValueError:
            raise ApiError(400, "رقم غير صالح")
        return J(approval_decide(repo, acct, rid, data, dev.get("name", "")))
    if method == "GET" and path == API + "/analytics":                      # 100.22.0: التحليلات التنبؤية
        dev_need(dev, "reports")
        from . import analytics
        a = analytics.build(repo, _month_q(q) or None)
        if not money:
            a["ot_cost"] = None; a["forecast"] = {k: (v if k in ("end_hours", "trend_pct") else None) for k, v in a["forecast"].items()}
            for r in a["top_late"]:
                r.pop("late_cost", None)
            for r in a["top_ot"]:
                r.pop("ot_cost", None)
            a["history"] = [{k: v for k, v in h.items() if k != "ot_cost"} for h in a["history"]]
        return J(a)
    if method == "POST" and path == API + "/ask":                           # 100.22.0: اسأل AUREX
        dev_need(dev, "reports")
        from . import assistant
        # 100.41.0: درجات حقول حساب هالجوال (النص ما بيمرّ من scrub) — {} = بلا قيد (مش درجات جلسة سطح المكتب)
        return J(assistant.ask(repo, str(data.get("q", ""))[:500], money, repo.secret("ai_key") or None, lv=flv if flv is not None else {}))
    if method == "GET" and path == API + "/system":
        dev_need(dev, "server"); return J(system_data(repo))
    if method == "GET" and path == API + "/devices":
        dev_need(dev, "devices"); return J(devices_data(repo))
    if method == "GET" and path == API + "/doors":
        dev_need(dev, "doors"); return J(doors_data(repo))
    if method == "POST" and path == API + "/doors/open":
        dev_need(dev, "doors"); return J(door_action(repo, data, by))
    if method == "POST" and path == API + "/devices/pull":
        dev_need(dev, "devices"); return J(start_pull(repo, by))
    if method == "POST" and path == API + "/punch":
        dev_need(dev, "punch"); return J(manual_punch(repo, data, by))
    if method == "POST" and path == API + "/backup":
        dev_need(dev, "backup"); return J(start_backup(repo, by))
    if method == "GET" and path == API + "/inbox":
        dev_need(dev, "requests"); return J(inbox_data(repo, money, acct))
    if method == "POST" and path.startswith(API + "/inbox/"):
        dev_need(dev, "requests")
        parts = path[len(API) + 7:].split("/")
        act = data.get("action")
        if len(parts) != 2 or not parts[1].isdigit() or act not in ("approve", "reject"):
            raise ApiError(400, "طلب غير صالح")
        ok = inbox_decide(repo, parts[0], int(parts[1]), act == "approve", by, data.get("reply", ""), acct)
        return J({"ok": True} if ok else {"ok": True, "already": True})
    if method == "POST" and path == API + "/announce":
        dev_need(dev, "announce")
        scope = data.get("scope") or "all"
        if dev_scope(dev) and not (scope == "dept" and str(data.get("target", "")).isdigit() and int(data.get("target")) in dev_scope(dev)):
            raise ApiError(403, "هذا الجوال مقيّد بأقسام: اختر قسماً من أقسامه للتعميم")          # 100.30.1 (F16)
        try:
            b = phonebox.send_broadcast(repo, data.get("text"), "both", scope if scope in ("all", "dept") else "all", data.get("target", ""), bool(data.get("sound", True)), by)
        except ValueError as ex:
            raise ApiError(400, str(ex))
        return J({"ok": True, "id": b["id"]})
    if method == "POST" and path.startswith(API + "/employees/") and path.endswith("/limit"):
        dev_need(dev, "limits")
        from . import liveboard
        try:
            eid = int(path.split("/")[-2]); hours = float(data.get("hours") or 0)
        except (ValueError, TypeError):
            raise ApiError(400, "قيمة غير صالحة")
        e = repo.employee(eid)
        if not e or hours < 0 or hours > 744:
            raise ApiError(400, "قيمة غير صالحة")
        liveboard.set_limit(repo, eid, hours); _live_cache.clear()
        repo.audit("mobile", "حد ساعات الشهر للموظف %s = %s من %s" % (e["name"], ("%g س" % hours) if hours else "تلقائي", by))
        return J({"ok": True})
    if method == "GET" and path == API + "/now":
        return J(now_for(repo, dev))
    if method == "GET" and path == API + "/employees":
        dev_need(dev, "employees"); return J(employees_data(repo))
    if method == "GET" and path.startswith(API + "/employees/"):
        try:
            eid = int(path.rsplit("/", 1)[1])
        except ValueError:
            raise ApiError(400, "رقم غير صالح")
        dev_need(dev, "employees")
        c = summary.employee_card(repo, eid, _month_q(q) or date.today().strftime("%Y-%m"))
        if not c:
            raise ApiError(404, "غير موجود")
        c = dict(c); c["money"] = money
        if not money:                                                   # 100.29.2: كل مبالغ الراتب (لا الصافي والسلف فقط)
            for k in CARD_MONEY_KEYS:
                if k in c:
                    c[k] = 0
        try:
            from . import liveboard
            c["live"] = emp_hours(repo, {"id": eid}); c["custom_limit"] = liveboard.limits(repo).get(eid, 0)
        except Exception:
            pass
        return J(c)
    if method == "GET" and path == API + "/reports/monthly":
        dev_need(dev, "reports")
        r = report_data(repo, _month_q(q) or date.today().strftime("%Y-%m")); r["money"] = money
        if not money:
            r["payroll"] = []; r["total_net"] = 0
        return J(r)
    if path.startswith(API + "/errands") or path.startswith(API + "/requests"):
        dev_need(dev, "requests")
    if method == "GET" and path == API + "/errands":
        return J(errands.board(repo) if kind_ok(acct, "errands") else [])
    if method == "POST" and path.startswith(API + "/errands/"):
        try:
            rid = int(path.rsplit("/", 1)[1])
        except ValueError:
            raise ApiError(400, "رقم غير صالح")
        act = data.get("action")
        if act not in ("approve", "reject"):
            raise ApiError(400, "إجراء غير معروف")
        if not kind_ok(acct, "errands"):
            raise ApiError(403, "ليس لديك صلاحية اعتماد المشاوير")
        if getattr(repo, "scope", None) and _errand_emp(repo, rid) is not None:
            _scope_need(repo, _errand_emp(repo, rid))
        if not errands.decide(repo, rid, act == "approve", by):
            return J({"ok": True, "already": True})
        repo.audit("mobile", "%s مشوار #%d من جوال %s" % ("موافقة على" if act == "approve" else "رفض", rid, dev["name"]))
        return J({"ok": True})
    if method == "GET" and path == API + "/requests":
        return J(requests_data(repo) if kind_ok(acct, "leaves") else [])
    if method == "POST" and path.startswith(API + "/requests/"):
        try:
            lid = int(path.rsplit("/", 1)[1])
        except ValueError:
            raise ApiError(400, "رقم غير صالح")
        act = data.get("action")
        if act not in ("approve", "reject"):
            raise ApiError(400, "إجراء غير معروف")
        if not kind_ok(acct, "leaves"):                        # 100.51.1: نفس قيد /inbox/leaves (كان هذا المسار القديم يتخطاه)
            raise ApiError(403, "ليس لديك صلاحية اعتماد طلبات الإجازة")
        l = next((x for x in repo.leaves() if x["id"] == lid), None)
        if not l or l["status"] != "pending":
            return J({"ok": True, "already": True})               # idempotent: مُعالج سابقاً
        _scope_need(repo, l["emp_id"])
        try:
            repo.set_leave_status(lid, "approved" if act == "approve" else "rejected", by)
        except ValueError as ex:
            raise ApiError(400, str(ex))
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

    def setup(self):
        # 100.29.2 (أمان): مصافحة TLS هنا داخل خيط الطلب وبمهلة، لا داخل accept() بخيط الاستماع الوحيد. قبل هذا كان
        # اتصال TCP واحد صامت (بلا أي بيانات) يوقف خادم الجوال كله إلى ما لا نهاية — لكل الجوالات، ومن الإنترنت أيضاً.
        self.request.settimeout(self.timeout)
        try:                                                            # 100.39.1: بلا Nagle — الرد بيطلع فوراً (كان ~44 ms لكل طلب)
            self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except (OSError, AttributeError):
            pass
        _deadline(self, True)
        if isinstance(self.request, ssl.SSLSocket):
            self.request.do_handshake()
        super().setup()

    def handle_one_request(self):
        _deadline(self, True)                                           # 100.39.1: مهلة كلية لاستلام الطلب (مش بس لكل قراءة)
        try:
            super().handle_one_request()
        finally:
            _deadline(self, False)

    def _do(self, method):
        st = self.server.state
        try:
            raw_n = (self.headers.get("Content-Length") or "0").strip()
            if not raw_n.isdigit():                                     # 100.29.2: «-1» كان يقرأ بلا حد حتى انقطاع الاتصال
                raise ApiError(400, "طول غير صالح")
            n = int(raw_n)
            if n > MAX_BODY:
                raise ApiError(413, "كبير")
            body = self.rfile.read(n) if n else b""
            if len(body) != n:
                raise ApiError(400, "الطلب ناقص")
            _deadline(self, False)                                      # المعالجة نفسها (والانتظار الطويل للتحديثات) بلا مهلة استلام
            code, ctype, out = handle(st, method, self.path, body, self.headers, self.client_address[0])
        except ApiError as e:
            err = {"error": e.msg, **({"code": e.code} if getattr(e, "code", "") else {})}      # 100.30.2: رمز ثابت للتطبيق (مثل lan_only)
            code, ctype, out = e.status, "application/json; charset=utf-8", json.dumps(err, ensure_ascii=False).encode("utf-8")
        except Exception:
            code, ctype, out = 500, "application/json", b'{"error":"internal"}'
        extra = []
        if code == 200 and ctype.startswith("application/json"):
            # 100.36.0 (السرعة): بصمة المحتوى — إن كان عند الجوال نفس الرد بالذاكرة يرجع 304 بلا جسم
            tag = '"%s"' % hashlib.sha1(out).hexdigest()[:20]
            extra.append(("ETag", tag))
            if (self.headers.get("If-None-Match") or "").strip() == tag:
                code, out = 304, b""
        if out and len(out) >= GZIP_MIN and "gzip" in (self.headers.get("Accept-Encoding") or "") and (ctype.startswith("application/json") or ctype.startswith("text/")):
            out = gzip.compress(out, 5); extra += [("Content-Encoding", "gzip"), ("Vary", "Accept-Encoding")]
        self.send_response(code)
        for k, v in (("Content-Type", ctype), ("Content-Length", str(len(out))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                     ("Referrer-Policy", "no-referrer"), *extra):
            self.send_header(k, v)
        if code >= 400:
            self.close_connection = True                               # بعد خطأ نغلق؛ الطلبات الناجحة تُبقي الاتصال مفتوحاً (أسرع)
            self.send_header("Connection", "close")
        _deadline(self, True)                                           # إرسال الرد كمان إله مهلة كلية (جوال بيقرأ ببطء متعمّد)
        if isinstance(getattr(self, "_headers_buffer", None), list) and hasattr(self, "flush_headers"):
            self._headers_buffer.append(b"\r\n" + out); self.flush_headers()   # 100.39.1: الرؤوس والجسم بكتابة وحدة (سجل TLS واحد)
        else:
            self.end_headers(); self.wfile.write(out)

    def do_GET(self):
        self._do("GET")

    def do_POST(self):
        self._do("POST")


def _deadline(h, on):
    """100.39.1: تسجيل/إلغاء مهلة الطلب الكلية عند الخادم (إن وُجد — بديل الاختبارات ما عنده)."""
    srv = getattr(h, "server", None)
    fn = getattr(srv, "arm" if on else "disarm", None)
    if callable(fn):
        try:
            fn(h.request)
        except Exception:
            pass


class _Srv(ThreadingHTTPServer):
    """100.29.2 (أمان): حد للاتصالات المتزامنة (للعنوان الواحد وللكل) حتى لا يستهلك اتصال بطيء متعمّد (slowloris)
    خيوط البرنامج وذاكرته بلا حد. 100.36.0: الجوال يُبقي اتصالاً واحداً مفتوحاً (keep-alive) ويغلقه الخادم بعد 10 ثوانٍ خمول."""
    daemon_threads = True
    # 100.43.1: على ويندوز SO_REUSEADDR بيخلّي برنامجين (الواجهة وخدمة السيرفر بالخلفية) يفتحوا نفس المنفذ 8787 سوا — طلب الربط
    # بيوصل لواحد وسؤال «وافق؟» بيوصل للتاني، فالجوال ما بيعرف إنه انربط. هلق المنفذ حصري: التاني بيفشل وبيقول المنفذ مشغول.
    allow_reuse_address = os.name != "nt"
    max_conns, max_per_ip = 400, 64                                    # 100.36.0: اتصالات دائمة/انتظار لكل جوال
    # 100.39.1: كان 16 لكل عنوان — مكتب فيه 40 جوال ورا راوتر واحد (NAT) ما كانوا يقدروا يتصلوا كلهم الساعة 8. هلق 64، والاتصال
    # البطيء المتعمّد صار إله مهلة كلية (REQ_DEADLINE) فما بيقدر يحجز خيط للأبد.

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", -5), 1)
        super().server_bind()

    def __init__(self, *a, **kw):
        self._cl = threading.Lock(); self._active = {}; self._total = 0
        self._dl = {}; self._dl_lock = threading.Lock(); self._reaper = None; self._reaping = True
        super().__init__(*a, **kw)

    def arm(self, sock, secs=None):
        with self._dl_lock:
            self._dl[id(sock)] = (time.monotonic() + (secs or REQ_DEADLINE), sock)
            if self._reaper is None or not self._reaper.is_alive():
                self._reaper = threading.Thread(target=self._reap, name="mobile-deadline", daemon=True); self._reaper.start()

    def disarm(self, sock):
        with self._dl_lock:
            self._dl.pop(id(sock), None)

    def _reap(self):
        """خيط واحد بيقطع أي اتصال تجاوز مهلته الكلية (shutdown بيفك القراءة/الكتابة العالقة بخيط الطلب)."""
        while self._reaping:
            time.sleep(0.5)
            now = time.monotonic()
            with self._dl_lock:
                late = [(k, s) for k, (t, s) in self._dl.items() if t <= now]
                for k, _ in late:
                    self._dl.pop(k, None)
            for _, s in late:
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except Exception:
                    pass

    def server_close(self):
        self._reaping = False
        super().server_close()

    def process_request(self, request, client_address):
        ip = client_address[0]
        with self._cl:
            over = self._total >= self.max_conns or self._active.get(ip, 0) >= self.max_per_ip
            if not over:
                self._total += 1; self._active[ip] = self._active.get(ip, 0) + 1
        if over:
            self.shutdown_request(request); return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._done(ip); raise

    def _done(self, ip):
        with self._cl:
            self._total = max(0, self._total - 1)
            n = self._active.get(ip, 0) - 1
            if n > 0:
                self._active[ip] = n
            else:
                self._active.pop(ip, None)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._done(client_address[0])

    def handle_error(self, request, client_address):
        pass                                                           # مصافحة فاشلة/اتصال مقطوع: لا طباعة ولا انهيار


class Server:
    def __init__(self, repo, port=8787):
        repo = unscoped(repo)                                         # 100.29.2: بلا نطاق أقسام مستخدم الكمبيوتر
        self.repo, self.port, self.state, self.httpd, self.thread = repo, port, State(repo), None, None
        self.fingerprint = ""

    def start(self):
        if self.httpd:
            return
        try:
            auto_publish_apks(self.repo)                    # 100.24.1
        except Exception:
            pass
        cp, kp, self.fingerprint = ensure_cert()
        h = _Srv(("0.0.0.0", self.port), _H); h.state = self.state
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.minimum_version = ssl.TLSVersion.TLSv1_2; ctx.load_cert_chain(cp, kp)
        h.socket = ctx.wrap_socket(h.socket, server_side=True, do_handshake_on_connect=False)
        self.httpd = h; self.thread = threading.Thread(target=h.serve_forever, daemon=True); self.thread.start()

    def stop(self):
        if self.httpd:
            self.httpd.shutdown(); self.httpd.server_close(); self.httpd = None

    def _hosts(self, mode):
        """mode: lan = العنوان الداخلي فقط، ext = العنوان الخارجي فقط، auto = الداخلي ثم الخارجي احتياطياً."""
        x = self.repo.setting("mobile_external", "")
        if x and ":" not in x and self.repo.setting("ext_port", ""):            # 100.25.1: العنوان الخارجي بلا بورت ← البورت الخارجي المحفوظ
            x = "%s:%d" % (x, int(float(self.repo.setting("ext_port", "0") or 0)))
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
        if self.state.vcode and self.repo.setting("pair_vcode", "1") == "1":
            d["vc"] = 1                                         # 100.24.0: التطبيق يطلب كود التحقق (8 أحرف)
        if self.repo.setting("mgr_pair_account", "1") == "1":
            d["ua"] = 1                                         # ويطلب اسم المستخدم وكلمة سر حساب البرنامج
        return json.dumps(d, separators=(",", ":"))

    def qr_payload_emp(self, token, mode="auto"):
        """نفس شكل qr_payload() لكن لتطبيق حضور الموظف (مفتاح ec بدل c — رمز تفعيل وليس كود اقتران)."""
        from . import netlink
        if netlink.emp_lan_only(self.repo):
            mode = "lan"                                        # 100.25.0: رمز الموظف يحمل العنوان الداخلي فقط
        d = {"v": 1, **self._hosts(mode), "p": self.port, "ec": token, "f": self.fingerprint}
        if (self.state.emp_qr.get(token) or {}).get("v") and self.repo.setting("pair_vcode", "1") == "1":
            d["vc"] = 1
        return json.dumps(d, separators=(",", ":"))
