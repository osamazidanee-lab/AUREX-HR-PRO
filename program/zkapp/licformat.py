"""صيغة التراخيص المشتركة بين البرنامج (يتحقق فقط بالمفتاح العام) ومدير التراخيص (يوقّع بالمفتاح الخاص).

كود التفعيل = Base32( payload + توقيع Ed25519 ) حيث payload:
  رقم الجهاز 6 بايت | تاريخ الانتهاء 3 بايت (أيام منذ 2020-01-01، 0 = بلا انتهاء) | الميزات 2 بايت
  | حد الموظفين 2 بايت (0 = بلا حد) | حد الأجهزة 1 بايت (0 = بلا حد) | رقم تسلسلي عشوائي 8 بايت (يُستعمل مرة واحدة)
  | طول الاسم 1 بايت | اسم العميل UTF-8
كود التفعيل هو الكود الوحيد: كلمة سر قاعدة البيانات يضعها المستخدم داخل البرنامج.
(make_dbcode/verify_dbcode تبقيان فقط لنسخة الويب 3.1 القديمة.)
"""
import base64
from datetime import date, timedelta

EPOCH = date(2020, 1, 1)
MAGIC = b"ZKLIC5"
MAGIC_DB = b"ZKDB3"
MAGIC_SQL = b"ZKSQL1"   # 100.12.0: كود المالك لفتح لوحة إدارة SQL Server (جهاز + يوم، صالح 48 ساعة)
SIG = 64

FEATURES = [("hr", "الموارد البشرية (أقسام، إجازات، سلف)"), ("payroll", "الرواتب"), ("shifts", "الورديات والعطل"),
            ("devices", "أجهزة البصمة وسحب المستخدمين"), ("biometrics", "طرق التسجيل (إصبع/كف/كلمة مرور)"),
            ("reports", "تقارير الدوام"), ("export", "تصدير Excel / PDF"), ("backup", "النسخ الاحتياطي"),
            ("users", "تعدد المستخدمين والصلاحيات"), ("audit", "سجل التدقيق")]
FKEYS = [k for k, _ in FEATURES]
PRESETS = {"basic": ("أساسي", ["reports", "export", "devices", "shifts"]),
           "standard": ("قياسي", ["reports", "export", "devices", "shifts", "hr", "biometrics", "backup", "users"]),
           "full": ("كامل", FKEYS)}


class LicError(Exception):
    pass


def b32(b):
    return base64.b32encode(b).decode().rstrip("=")


_CONF = {"0": "O", "1": "I", "8": "B"}


def clean_code(s):
    """ينظّف الكود الملصق: يحذف المسافات والرموز الخفية (RTL/ZWSP) وعلامات التنسيق، ويصحّح 0/1/8 المتشابهة."""
    import unicodedata
    s = unicodedata.normalize("NFKC", str(s)).upper()
    s = "".join(_CONF.get(ch, ch) for ch in s)
    return "".join(ch for ch in s if ("A" <= ch <= "Z") or ("2" <= ch <= "7"))


def b32d(s):
    s = clean_code(s)
    if not s:
        raise LicError("الكود فارغ")
    try:
        return base64.b32decode(s + "=" * ((-len(s)) % 8))
    except Exception:
        raise LicError("صيغة الكود غير صحيحة")


def group(b):
    s = b32(b)
    return "-".join(s[i:i + 5] for i in range(0, len(s), 5))


def mid_bytes(mid):
    h = str(mid).replace("-", "").replace(" ", "").strip()
    if len(h) != 12 or any(c not in "0123456789abcdefABCDEF" for c in h):
        raise LicError("رقم الجهاز غير صحيح (الصيغة XXXX-XXXX-XXXX من 12 خانة 0-9 و A-F)")
    return bytes.fromhex(h)


def fmt_mid(b):
    h = b.hex().upper()
    return "-".join(h[i:i + 4] for i in (0, 4, 8))


def feat_mask(keys):
    return sum(1 << FKEYS.index(k) for k in keys if k in FKEYS)


def feat_set(mask):
    return {k for i, k in enumerate(FKEYS) if mask >> i & 1}


def _name(customer):
    raw = (customer or "").strip().encode("utf-8")[:32]
    while raw:
        try:
            raw.decode("utf-8")
            break
        except UnicodeDecodeError:
            raw = raw[:-1]
    return raw


# ------------------------------------------------------------------ توقيع (المالك)
def make_activation(priv, mid, expiry, features, max_emp=0, max_dev=0, customer="", serial=None):
    """expiry: كائن date أو None (بلا انتهاء)."""
    if expiry is not None:
        n = (expiry - EPOCH).days
        if n <= 0 or n >= 1 << 24:
            raise LicError("تاريخ الانتهاء غير صالح")
    else:
        n = 0
    if not (0 <= int(max_emp) < 65536 and 0 <= int(max_dev) < 256):
        raise LicError("حد الموظفين 0-65535 وحد الأجهزة 0-255")
    nm = _name(customer)
    import os
    serial = serial if serial is not None else os.urandom(8)
    if len(serial) != 8:
        raise LicError("الرقم التسلسلي 8 بايت")
    payload = (mid_bytes(mid) + n.to_bytes(3, "big") + feat_mask(features).to_bytes(2, "big")
               + int(max_emp).to_bytes(2, "big") + int(max_dev).to_bytes(1, "big") + serial + bytes([len(nm)]) + nm)
    return group(payload + priv.sign(MAGIC + payload))


def make_dbcode(priv, mid):
    return group(priv.sign(MAGIC_DB + mid_bytes(mid)))


def make_sqlcode(priv, mid, day=None):
    """كود المالك لإدارة SQL Server على جهاز معيّن، صالح يوم إصداره واليوم التالي فقط."""
    n = ((day or date.today()) - EPOCH).days
    payload = mid_bytes(mid) + n.to_bytes(3, "big")
    return group(payload + priv.sign(MAGIC_SQL + payload))


# ------------------------------------------------------------------ تحقق (البرنامج)
def parse_activation(text, pub, mid=None):
    """يرجع dict بالمعلومات أو يرمي LicError برسالة عربية."""
    from cryptography.exceptions import InvalidSignature
    check_keyid(text, pub)
    raw = b32d(extract_code(text, TAG_ACT))
    if len(raw) < 6 + 3 + 2 + 2 + 1 + 8 + 1 + SIG:
        raise LicError("طول الكود غير صحيح - انسخه كاملاً")
    payload, sig = raw[:-SIG], raw[-SIG:]
    try:
        pub.verify(sig, MAGIC + payload)
    except (InvalidSignature, ValueError):
        raise LicError("كود التفعيل غير صالح: التوقيع لا يطابق مفتاح هذا البرنامج (%s). تأكد أن الكود كامل، "
                       "وإلا فالبرنامج مبني بمفتاح مختلف عن المدير." % pub_key_id(pub))
    ln = payload[22]
    if len(payload) != 23 + ln:
        raise LicError("كود التفعيل تالف")
    days = int.from_bytes(payload[6:9], "big")
    info = {"mid": fmt_mid(payload[:6]), "exp": (EPOCH + timedelta(days=days)) if days else None,
            "features": feat_set(int.from_bytes(payload[9:11], "big")), "max_emp": int.from_bytes(payload[11:13], "big"),
            "max_dev": payload[13], "serial": payload[14:22].hex().upper(), "customer": payload[23:23 + ln].decode("utf-8", "replace")}
    if mid is not None and payload[:6] != mid_bytes(mid):
        raise LicError("هذا الكود مخصص لجهاز آخر")
    return info


def verify_dbcode(text, pub, mid):
    from cryptography.exceptions import InvalidSignature
    check_keyid(text, pub)
    sig = b32d(extract_code(text, TAG_DB))
    if len(sig) != SIG:
        raise LicError("طول الكود غير صحيح - انسخه كاملاً")
    try:
        pub.verify(sig, MAGIC_DB + mid_bytes(mid))
    except (InvalidSignature, ValueError):
        raise LicError("كود قاعدة البيانات غير صالح: إما أنه لجهاز آخر (جهازك %s) أو أن البرنامج مبني بمفتاح مختلف (%s)."
                       % (mid, pub_key_id(pub)))
    return sig


def revoked_payload(serials, ts):
    """100.13.0: نص قائمة التراخيص الملغاة الذي يوقّعه المالك (مدير التراخيص) ويتحقق منه البرنامج."""
    return ("AUREXREV1|%s|%s" % (ts, ",".join(sorted(str(s).upper() for s in serials)))).encode("utf-8")


def verify_sqlcode(text, pub, mid, today=None):
    """يتحقق من كود المالك: موقّع بمفتاحه، لنفس الجهاز، وصادر اليوم أو أمس. يرجع تاريخ الانتهاء."""
    from cryptography.exceptions import InvalidSignature
    check_keyid(text, pub)
    raw = b32d(extract_code(text, TAG_SQL))
    if len(raw) != 9 + SIG:
        raise LicError("طول كود المالك غير صحيح - انسخه كاملاً")
    payload, sig = raw[:9], raw[9:]
    try:
        pub.verify(sig, MAGIC_SQL + payload)
    except (InvalidSignature, ValueError):
        raise LicError("كود المالك غير صالح: لم يصدر من مدير التراخيص الخاص بهذا البرنامج")
    if payload[:6] != mid_bytes(mid):
        raise LicError("كود المالك مخصص لجهاز آخر (جهازك %s)" % mid)
    issued = EPOCH + timedelta(days=int.from_bytes(payload[6:9], "big"))
    today = today or date.today()
    # issued <= today + 1: كود صدر «غداً» بتوقيت المالك (فرق المناطق الزمنية) مقبول
    if not (issued - timedelta(days=1) <= today <= issued + timedelta(days=1)):
        raise LicError("انتهت صلاحية كود المالك (صدر %s وصالح 48 ساعة) — اطلب كوداً جديداً" % issued.isoformat())
    return issued + timedelta(days=1)


def derive_db_key(sig):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"zkpro3-db", info=b"aes-256-gcm").derive(sig)


def key_id(pub_bytes_or_text):
    """بصمة قصيرة للمفتاح العام (تظهر في المدير والبرنامج والرسائل لكشف عدم التطابق فوراً)."""
    import hashlib
    raw = pub_bytes_or_text if isinstance(pub_bytes_or_text, (bytes, bytearray)) else b32d(pub_bytes_or_text)
    h = hashlib.sha256(b"zk-keyid" + bytes(raw)).hexdigest()[:8].upper()
    return "KEY-%s-%s" % (h[:4], h[4:])


def pub_key_id(pub):
    from cryptography.hazmat.primitives import serialization
    return key_id(pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def check_keyid(text, pub):
    """إن كانت الرسالة تحمل سطر Key ID ويختلف عن مفتاح هذا البرنامج → خطأ واضح بدل «كود غير صالح»."""
    m = _re.search(r"KEY-([0-9A-F]{4})-([0-9A-F]{4})", str(text or "").upper())
    if m and pub is not None:
        mine = pub_key_id(pub)
        theirs = "KEY-%s-%s" % m.groups()
        if mine != theirs:
            raise LicError("الكود صادر من مفتاح مدير تراخيص مختلف (%s) عن مفتاح هذا البرنامج (%s). "
                           "هذه النسخة بُنيت بمفتاح قديم - اطلب نسخة جديدة من البرنامج." % (theirs, mine))


def pub_from_text(text):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    return Ed25519PublicKey.from_public_bytes(b32d(text))


# ------------------------------------------------------------------ البريد: صيغة الطلب والرد
import re as _re
from urllib.parse import quote as _quote

TAG_ACT = "ZK-ACT"      # [ZK-ACT] ثم كود التفعيل
TAG_DB = "ZK-DB"        # [ZK-DB] ثم كود قاعدة البيانات
TAG_SQL = "ZK-SQL"      # [ZK-SQL] ثم كود المالك لإدارة SQL Server
REQ_HEAD = "ZK Attendance Pro - Activation Request / طلب تفعيل"


def build_request(customer, phone, email, mid):
    """نص طلب التفعيل الذي يرسله العميل إلى بريد المالك."""
    return "\r\n".join([REQ_HEAD, "-" * 40, "Customer: " + (customer or "").strip(), "Phone: " + (phone or "").strip(),
                        "Email: " + (email or "").strip(), "Machine: " + mid, "-" * 40,
                        "الرجاء إصدار كود التفعيل لهذا الجهاز."])


def parse_request(text):
    """يستخرج بيانات العميل من نص طلب (حتى لو ألصق العميل البريد كاملاً). يرمي LicError إن لم يجد رقم الجهاز."""
    def grab(label):
        m = _re.search(r"^\s*" + label + r"\s*:\s*(.*?)\s*$", text or "", _re.M | _re.I)
        return m.group(1).strip() if m else ""
    mid_txt = grab("Machine")
    m = _re.search(r"\b([0-9A-Fa-f]{4})-([0-9A-Fa-f]{4})-([0-9A-Fa-f]{4})\b", mid_txt or text or "")
    if not m:
        raise LicError("لم أجد رقم الجهاز (Machine) في النص الملصق")
    return {"mid": "-".join(m.groups()).upper(), "customer": grab("Customer")[:60], "phone": grab("Phone")[:30], "email": grab("Email")[:80]}


def codes_email_body(customer, mid, exp, act_code, keyid=""):
    return "\r\n".join(["مرحباً %s," % (customer or ""), "",
                        "هذا كود تفعيل برنامج AUREX HR PRO لجهازك (%s):" % mid, "",
                        "[%s]" % TAG_ACT, act_code, "",
                        "تاريخ الانتهاء: %s" % (exp or "بلا انتهاء"),
                        ("Key ID: %s" % keyid) if keyid else "", "",
                        "الخطوات: انسخ هذه الرسالة ← افتح البرنامج ← اضغط «لصق من الحافظة» ← تفعيل.",
                        "الكود يعمل مرة واحدة فقط على هذا الجهاز؛ عند حذف البرنامج وتنزيله من جديد اطلب كوداً جديداً.", "",
                        "Osama Zidan - IT & Communication Technology"])


def extract_code(text, tag):
    """يلتقط الكود بعد [TAG] (للصق الرسالة كاملة): أسطر الكود فقط حتى أول سطر فارغ/نص آخر. وإلا يرجع النص كما هو."""
    t = str(text or "")
    m = _re.search(r"\[\s*" + _re.escape(tag) + r"\s*\]", t, _re.I)
    if not m:
        return t
    out = []
    for ln in t[m.end():].splitlines():
        raw = "".join(ch for ch in ln if not unicodedata_cat(ch))
        core = _re.sub(r"^[\s>]+", "", raw).strip().strip("`*_ ")   # أسطر مقتبسة من رد بريد («> ...»)
        if not core:
            if out:
                break
            continue
        if _re.fullmatch(r"[A-Za-z2-7\-\s]+", core) and ("-" in core or len(core) >= 20):
            out.append(core)
        else:
            break
    return "".join(out) if out else t


def unicodedata_cat(ch):
    import unicodedata
    return unicodedata.category(ch) in ("Cf", "Cc") and ch not in "\n\r\t"


def mailto(to, subject, body):
    return "mailto:%s?subject=%s&body=%s" % (_quote(to or "", safe="@"), _quote(subject, safe=""), _quote(body, safe=""))
