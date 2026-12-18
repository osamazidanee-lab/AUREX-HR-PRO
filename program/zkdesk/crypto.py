"""تشفير الحقول الحساسة وكلمة سر حساب SQL بمفتاح مشتق من «كود قاعدة البيانات» (32 بايت من license.verify_dbcode)."""
import base64, os
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

PREFIX = "enc1:"


class BadKey(Exception):
    pass


def subkey(master, label):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"zkdesk4", info=label.encode()).derive(master)


def seal(key, text, aad=b""):
    n = os.urandom(12)
    return PREFIX + base64.urlsafe_b64encode(n + AESGCM(key).encrypt(n, text.encode("utf-8"), aad)).decode()


def unseal(key, token, aad=b""):
    if not token.startswith(PREFIX):
        return token                      # قيمة قديمة غير مشفّرة
    try:                                  # 100.51.1: قيمة مقطوعة/تالفة = BadKey (مش ValueError/binascii بيوقّع الشاشة)
        raw = base64.urlsafe_b64decode(token[len(PREFIX):])
        if len(raw) < 28:
            raise BadKey("البيانات المشفّرة تالفة")
        return AESGCM(key).decrypt(raw[:12], raw[12:], aad).decode("utf-8")
    except (InvalidTag, ValueError, UnicodeDecodeError):
        raise BadKey("المفتاح غير صحيح أو البيانات تالفة")


class Fields:
    """يشفّر/يفك حقول محددة. الحقل يُربط بـ AAD باسمه حتى لا تُنقل قيمة مشفّرة من حقل لآخر."""
    def __init__(self, master):
        self.k = subkey(master, "fields")

    def enc(self, name, value):
        return seal(self.k, "" if value is None else str(value), name.encode()) if value not in (None, "") else ""

    def dec(self, name, token):
        return unseal(self.k, token, name.encode()) if token else ""

    def dec_num(self, name, token):
        v = self.dec(name, token)
        try:
            return float(v) if v else 0.0
        except ValueError:
            return 0.0
