# -*- coding: utf-8 -*-
"""100.18 (مدير التراخيص) / 100.23 (البرنامج) — التحكم السحابي بالتراخيص. ملف مشترك بين البرنامجين (نسخة مطابقة).

قناتان، كلتاهما بلا سيرفر خاص:
1) من المالك إلى البرامج: ملف control.json في مستودع التحديثات العام، موقّع Ed25519 بمفتاح التراخيص نفسه.
   فيه لكل ترخيص (بالرقم التسلسلي فقط — بلا أسماء): الحالة (يعمل/مجمّد/ملغى)، الباقة، الميزات المسموحة، وردود الدعم
   مشفّرة بمفتاح مشتق من كود تفعيل ذلك العميل (لا يقرؤها غيره). البرنامج يرفض أي ملف غير موقّع أو أقدم من المحفوظ.
2) من البرامج إلى المالك: «نبضة» كل 6 ساعات (النسخة، عدد الموظفين، آخر فتح…) وتذاكر الدعم — تُرسل لموضوع على ntfy.sh
   مشفّرة لمفتاح المالك العام (X25519 + AES-GCM) ومختومة بمفتاح مشتق من كود التفعيل، فلا يقرؤها إلا المالك
   ولا يستطيع أحد تزويرها باسم عميل.
"""
import base64
import hashlib
import json
import os
import time
import zlib

VERSION = 1
CHECK_HOURS = 6
GRACE_DAYS = 7
CONTROL_FILE = "control.json"
RELAY = "https://ntfy.sh"
STATES = ("active", "frozen", "revoked")
# مزايا تُدار عن بُعد (لا تحتاج مكاناً بكود التفعيل): مفتوحة افتراضياً إن لم يذكرها ملف التحكم
SMART = [("mobile", "تطبيقا الجوال (المدير والموظف)"), ("ask", "اسأل AUREX"), ("predict", "التحليلات التنبؤية"),
         ("roster", "الجدول الذكي"), ("esign", "التوقيع الإلكتروني"), ("units", "الفروع المستقلة"), ("extacc", "الوصول من خارج الشركة"),
         ("network", "الشبكة والأجهزة الفرعية")]
SMART_KEYS = [k for k, _ in SMART]


def _b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _b64d(s):
    s = str(s or "").strip()
    return base64.urlsafe_b64decode(s + "=" * ((-len(s)) % 4))


def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


# ------------------------------------------------------------------ 1) ملف التحكم الموقّع
def payload(doc):
    return b"AUREXCTL1|" + canon({k: v for k, v in doc.items() if k != "sig"})


def sign(priv, doc):
    d = dict(doc, v=VERSION); d.pop("sig", None)
    d["sig"] = base64.b64encode(priv.sign(payload(d))).decode()
    return d


def verify(doc, pub):
    """dict صالح أو None."""
    from cryptography.exceptions import InvalidSignature
    if not isinstance(doc, dict) or pub is None:
        return None
    try:
        pub.verify(base64.b64decode(doc.get("sig") or ""), payload(doc))
    except (InvalidSignature, ValueError, TypeError):
        return None
    return doc


def entry(doc, serial):
    return ((doc or {}).get("lic") or {}).get(str(serial or "").upper())


def state(doc, serial):
    e = entry(doc, serial)
    s = (e or {}).get("s", "active")
    return s if s in STATES else "active"


def smart_allowed(doc, serial, key):
    """ميزة ذكية مسموحة؟ — بلا ذكر بالملف = مسموحة (سلوك النسخ السابقة)."""
    e = entry(doc, serial)
    if e and isinstance(e.get("smart"), list):
        return key in e["smart"]
    return True


# ------------------------------------------------------------------ مفاتيح مشتقة من كود التفعيل (يعرفه العميل والمالك فقط)
def _code_key(code, label):
    c = "".join(ch for ch in str(code or "").upper() if ch.isalnum())
    return hashlib.sha256(label + c.encode()).digest()


def enc_for(code, text):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    n = os.urandom(12)
    return _b64(n + AESGCM(_code_key(code, b"AUREX-SUP1|")).encrypt(n, str(text).encode("utf-8"), b"sup"))


def dec_for(code, blob):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        b = _b64d(blob)
        return AESGCM(_code_key(code, b"AUREX-SUP1|")).decrypt(b[:12], b[12:], b"sup").decode("utf-8")
    except Exception:
        return None


# ------------------------------------------------------------------ 2) النبضة والتذاكر (مختومة لمفتاح المالك)
def topic(pub):
    from cryptography.hazmat.primitives import serialization
    raw = pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return "aurex-" + hashlib.sha256(b"AUREX-TOPIC|" + raw).hexdigest()[:24]


def seal(owner_pub, serial, code, kind, data):
    """رسالة من البرنامج للمالك. kind: hb (نبضة) | sup (تذكرة دعم) | mv (طلب نقل)."""
    import hmac
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from .licformat import x25519_pub_from_ed
    body = canon({"k": kind, "s": str(serial).upper(), "t": int(time.time()), "d": data})
    mac = hmac.new(_code_key(code, b"AUREX-HB1|"), body, hashlib.sha256).digest()[:16]
    plain = zlib.compress(mac + body, 9)
    eph = X25519PrivateKey.generate()
    shared = eph.exchange(x25519_pub_from_ed(owner_pub))
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=b"aurex-seal", info=b"AUREXSEAL1").derive(shared)
    n = os.urandom(12)
    epub = eph.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return "AX1." + _b64(epub + n + AESGCM(key).encrypt(n, plain, b"AUREXSEAL1"))


def unseal(owner_priv, blob, code_of):
    """code_of(serial) → كود تفعيل ذلك العميل أو None. يرجع dict أو None (مزوّر/تالف/لعميل غير معروف)."""
    import hmac
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from .licformat import x25519_priv_from_ed
    try:
        if not str(blob).startswith("AX1."):
            return None
        b = _b64d(str(blob)[4:])
        shared = x25519_priv_from_ed(owner_priv).exchange(X25519PublicKey.from_public_bytes(b[:32]))
        key = HKDF(algorithm=hashes.SHA256(), length=32, salt=b"aurex-seal", info=b"AUREXSEAL1").derive(shared)
        plain = zlib.decompress(AESGCM(key).decrypt(b[32:44], b[44:], b"AUREXSEAL1"), bufsize=65536)
        mac, body = plain[:16], plain[16:]
        msg = json.loads(body.decode("utf-8"))
        code = code_of(msg.get("s"))
        if not code or not hmac.compare_digest(mac, hmac.new(_code_key(code, b"AUREX-HB1|"), body, hashlib.sha256).digest()[:16]):
            return None
        return msg
    except Exception:
        return None


# ------------------------------------------------------------------ النقل (يُمرَّر opener للاختبار بلا إنترنت)
def _open(req, timeout, opener):
    import urllib.request
    return (opener or urllib.request.urlopen)(req, timeout=timeout)


def post(pub, blob, relay=RELAY, timeout=8, opener=None):
    import urllib.request
    req = urllib.request.Request("%s/%s" % (relay, topic(pub)), data=blob.encode("ascii"), method="POST",
                                 headers={"User-Agent": "AUREX-HR-PRO", "Content-Type": "text/plain"})
    with _open(req, timeout, opener) as r:
        return 200 <= getattr(r, "status", 200) < 300


def pull(pub, since="12h", relay=RELAY, timeout=15, opener=None):
    """قائمة نصوص الرسائل المختومة على موضوع المالك منذ since (ntfy يحتفظ بها 12 ساعة)."""
    import urllib.request
    req = urllib.request.Request("%s/%s/json?poll=1&since=%s" % (relay, topic(pub), since), headers={"User-Agent": "AUREX-HR-PRO"})
    out = []
    with _open(req, timeout, opener) as r:
        for line in r.read().decode("utf-8", "replace").splitlines():
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if m.get("event") == "message" and m.get("message"):
                out.append((m.get("id"), int(m.get("time") or 0), m["message"]))
    return out
