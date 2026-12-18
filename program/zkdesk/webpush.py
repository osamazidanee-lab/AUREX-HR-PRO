# -*- coding: utf-8 -*-
"""100.54.0: إشعارات تطبيق الآيفون (Web Push) — تشفير RFC 8291 (aes128gcm) وتوقيع VAPID (RFC 8292).

محتوى الإشعار مشفّر لجهاز واحد بمفاتيحه، فخدمة الإشعارات (Apple) بتنقله بس وما بتقدر تقرأه. والإرسال مسموح فقط
لخدمات الإشعارات المعروفة (منع استعمال البرنامج لطلب أي عنوان على الإنترنت)."""
import json
import os
import struct
import time
import urllib.error
import urllib.parse
import urllib.request

from cryptography.hazmat.primitives import hashes, hmac, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .webauthn import b64u, unb64u

PUSH_HOSTS = ("web.push.apple.com", "fcm.googleapis.com", "updates.push.services.mozilla.com", "notify.windows.com")


def allowed_endpoint(url):
    try:
        u = urllib.parse.urlsplit(str(url or ""))
    except ValueError:
        return False
    h = (u.hostname or "").lower()
    return u.scheme == "https" and not u.port and any(h == x or h.endswith("." + x) for x in PUSH_HOSTS) and len(str(url)) < 1024


def _hmac(key, data):
    h = hmac.HMAC(key, hashes.SHA256()); h.update(data); return h.finalize()


def raw_pub(key):
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def new_vapid():
    """مفتاح VAPID جديد (PEM نص) — يُحفظ مشفّراً كسرّ بالقاعدة."""
    k = ec.generate_private_key(ec.SECP256R1())
    return k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode("ascii")


def load_vapid(pem):
    return serialization.load_pem_private_key(pem.encode("ascii") if isinstance(pem, str) else pem, None)


def vapid_public(pem):
    return b64u(raw_pub(load_vapid(pem)))


def encrypt(payload, p256dh, auth, salt=None, as_key=None, rs=4096):
    """RFC 8291 — يرجع جسم الطلب المشفّر (رأس aes128gcm + سجل واحد)."""
    ua_pub = unb64u(p256dh) if isinstance(p256dh, str) else p256dh
    auth = unb64u(auth) if isinstance(auth, str) else auth
    if len(ua_pub) != 65 or ua_pub[0] != 4 or len(auth) != 16:
        raise ValueError("مفاتيح الاشتراك غير صالحة")
    as_key = as_key or ec.generate_private_key(ec.SECP256R1())
    as_pub = raw_pub(as_key)
    shared = as_key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub))
    prk_key = _hmac(auth, shared)
    ikm = _hmac(prk_key, b"WebPush: info\x00" + ua_pub + as_pub + b"\x01")
    salt = salt or os.urandom(16)
    prk = _hmac(salt, ikm)
    cek = _hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if len(data) > rs - 17 - 86:
        raise ValueError("الإشعار أطول من المسموح")
    ct = AESGCM(cek).encrypt(nonce, data + b"\x02", None)
    return salt + struct.pack(">I", rs) + bytes([len(as_pub)]) + as_pub + ct


def vapid_header(pem, endpoint, sub, now=None, ttl=12 * 3600):
    key = load_vapid(pem)
    u = urllib.parse.urlsplit(endpoint)
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    body = b64u(json.dumps({"aud": "%s://%s" % (u.scheme, u.netloc), "exp": int((now or time.time()) + ttl), "sub": sub}, separators=(",", ":")).encode())
    r, s = decode_dss_signature(key.sign((head + "." + body).encode("ascii"), ec.ECDSA(hashes.SHA256())))
    jwt = head + "." + body + "." + b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return "vapid t=%s, k=%s" % (jwt, b64u(raw_pub(key)))


def send(sub, payload, pem, contact, opener=None, timeout=10):
    """يرسل إشعاراً واحداً ← "ok" أو "gone" (الاشتراك انتهى: احذفه) أو "error"."""
    ep = (sub or {}).get("endpoint", "")
    if not allowed_endpoint(ep):
        return "gone"
    try:
        body = encrypt(payload, sub["p256dh"], sub["auth"])
    except (KeyError, ValueError):
        return "gone"
    req = urllib.request.Request(ep, data=body, method="POST", headers={
        "TTL": "86400", "Urgency": "high", "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream",
        "Authorization": vapid_header(pem, ep, contact)})
    try:
        with (opener or urllib.request.build_opener()).open(req, timeout=timeout) as r:
            return "ok" if 200 <= r.status < 300 else "error"
    except urllib.error.HTTPError as e:
        return "gone" if e.code in (404, 410) else "error"
    except Exception:
        return "error"
