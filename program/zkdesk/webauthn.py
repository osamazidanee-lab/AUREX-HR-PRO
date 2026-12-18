# -*- coding: utf-8 -*-
"""100.54.0: الدخول بالوجه أو البصمة (Face ID / Touch ID) لتطبيق الآيفون — مفاتيح المرور (Passkeys / WebAuthn).

المفتاح الخاص ما بيطلع من الآيفون أبداً؛ الخادم بيحفظ المفتاح العام بس، وبيتأكد بكل دخول من توقيع الجهاز على تحدٍّ
عشوائي جديد، ومن إنه الوجه أو البصمة انطلبت فعلاً (UV)، ومن إن الطلب جاي من عنوان البرنامج نفسه (origin و rpId)."""
import base64
import hashlib
import json
import os
import struct

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec


class WebAuthnError(ValueError):
    pass


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def unb64u(s):
    s = str(s or "")
    try:
        return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    except Exception:
        raise WebAuthnError("ترميز غير صالح")


# ---------------------------------------------------------------- CBOR (الجزء اللي بتستعمله WebAuthn فقط)
def cbor_decode(data):
    v, i = _cbor(memoryview(bytes(data)), 0, 0)
    return v, i


def _cbor(b, i, depth):
    if depth > 16 or i >= len(b):
        raise WebAuthnError("CBOR غير صالح")
    ib = b[i]; i += 1
    mt, ai = ib >> 5, ib & 0x1F
    if ai < 24:
        n = ai
    elif ai in (24, 25, 26, 27):
        size = {24: 1, 25: 2, 26: 4, 27: 8}[ai]
        if i + size > len(b):
            raise WebAuthnError("CBOR ناقص")
        n = int.from_bytes(b[i:i + size], "big"); i += size
    else:
        raise WebAuthnError("CBOR غير مدعوم")
    if mt == 0:
        return n, i
    if mt == 1:
        return -1 - n, i
    if mt in (2, 3):
        if i + n > len(b):
            raise WebAuthnError("CBOR ناقص")
        raw = bytes(b[i:i + n]); i += n
        return (raw if mt == 2 else raw.decode("utf-8")), i
    if mt == 4:
        if n > 1000:
            raise WebAuthnError("CBOR كبير")
        out = []
        for _ in range(n):
            v, i = _cbor(b, i, depth + 1); out.append(v)
        return out, i
    if mt == 5:
        if n > 1000:
            raise WebAuthnError("CBOR كبير")
        out = {}
        for _ in range(n):
            k, i = _cbor(b, i, depth + 1); v, i = _cbor(b, i, depth + 1); out[k] = v
        return out, i
    if mt == 7:
        return {20: False, 21: True, 22: None}.get(ai), i
    raise WebAuthnError("CBOR غير مدعوم")


# ---------------------------------------------------------------- التحقق
def challenge():
    return b64u(os.urandom(32))


def _client(cdj_b64, kind, chal, origin):
    raw = unb64u(cdj_b64)
    try:
        c = json.loads(raw.decode("utf-8"))
    except Exception:
        raise WebAuthnError("بيانات المتصفح غير صالحة")
    if c.get("type") != kind:
        raise WebAuthnError("نوع العملية غير صحيح")
    if not chal or c.get("challenge") != chal:
        raise WebAuthnError("انتهت صلاحية الطلب، جرّب مرة ثانية")
    if c.get("origin") != origin:
        raise WebAuthnError("العنوان غير مطابق")
    return raw


def _auth_data(ad, rp_id):
    if len(ad) < 37:
        raise WebAuthnError("بيانات الجهاز ناقصة")
    if ad[:32] != hashlib.sha256(rp_id.encode("utf-8")).digest():
        raise WebAuthnError("اسم الموقع غير مطابق")
    flags = ad[32]
    if not flags & 0x01:
        raise WebAuthnError("لم يتم تأكيد وجود المستخدم")
    if not flags & 0x04:
        raise WebAuthnError("لم يتم التحقق بالوجه أو البصمة")
    return flags, struct.unpack(">I", ad[33:37])[0]


def verify_register(data, chal, origin, rp_id):
    """تسجيل مفتاح مرور جديد ← {"id", "x", "y", "count"} (كلها نصوص/أرقام قابلة للحفظ)."""
    resp = (data or {}).get("response") or {}
    _client(resp.get("clientDataJSON"), "webauthn.create", chal, origin)
    att, _ = cbor_decode(unb64u(resp.get("attestationObject")))
    if not isinstance(att, dict) or not isinstance(att.get("authData"), bytes):
        raise WebAuthnError("بيانات التسجيل غير صالحة")
    ad = att["authData"]
    flags, count = _auth_data(ad, rp_id)
    if not flags & 0x40 or len(ad) < 55:
        raise WebAuthnError("الجهاز لم يرسل مفتاحاً")
    n = struct.unpack(">H", ad[53:55])[0]
    cred = ad[55:55 + n]
    if len(cred) != n or not n:
        raise WebAuthnError("معرّف المفتاح ناقص")
    key, _ = cbor_decode(ad[55 + n:])
    if not isinstance(key, dict) or key.get(1) != 2 or key.get(3) != -7 or key.get(-1) != 1:
        raise WebAuthnError("نوع المفتاح غير مدعوم")
    x, y = key.get(-2), key.get(-3)
    if not (isinstance(x, bytes) and isinstance(y, bytes) and len(x) == 32 and len(y) == 32):
        raise WebAuthnError("المفتاح غير صالح")
    _pub(b64u(x), b64u(y))                              # يتأكد إنه نقطة صحيحة على المنحنى
    if b64u(cred) != str(data.get("id") or b64u(cred)):
        raise WebAuthnError("معرّف المفتاح غير مطابق")
    return {"id": b64u(cred), "x": b64u(x), "y": b64u(y), "count": count}


def _pub(x, y):
    try:
        return ec.EllipticCurvePublicNumbers(int.from_bytes(unb64u(x), "big"), int.from_bytes(unb64u(y), "big"), ec.SECP256R1()).public_key()
    except ValueError:
        raise WebAuthnError("المفتاح غير صالح")


def verify_login(data, chal, origin, rp_id, cred):
    """تحقق دخول بمفتاح مرور محفوظ ← عدّاد التوقيع الجديد."""
    resp = (data or {}).get("response") or {}
    if str((data or {}).get("id") or "") != cred.get("id"):
        raise WebAuthnError("هذا المفتاح غير مسجّل لهذا الجهاز")
    cdj = _client(resp.get("clientDataJSON"), "webauthn.get", chal, origin)
    ad = unb64u(resp.get("authenticatorData"))
    _flags, count = _auth_data(ad, rp_id)
    sig = unb64u(resp.get("signature"))
    try:
        _pub(cred["x"], cred["y"]).verify(sig, ad + hashlib.sha256(cdj).digest(), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        raise WebAuthnError("توقيع الجهاز غير صحيح")
    old = int(cred.get("count") or 0)
    if (count or old) and count <= old:                 # مفاتيح الآيفون بترجع 0 دايماً؛ غيرها لازم يزيد (منع النسخ)
        raise WebAuthnError("عدّاد المفتاح غير متوقع — احذف الجهاز وأعد إضافته")
    return count
