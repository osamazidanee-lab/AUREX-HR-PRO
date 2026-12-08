"""تذكّر مفتاح قاعدة البيانات على هذا الجهاز فقط عبر Windows DPAPI (مرتبط بحساب ويندوز الحالي).
إن لم يكن ويندوز أو فشل DPAPI يُطلب الكود في كل تشغيل - وهذا سلوك آمن."""
import os
from .config import VAULT_PATH

ENTROPY = b"zkpro3-vault"


def _dpapi(data, protect):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def mk(b):
        buf = ctypes.create_string_buffer(b, len(b))
        return BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    fn.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    inb, k1 = mk(data)
    ent, k2 = mk(ENTROPY)
    out = BLOB()
    if not fn(ctypes.byref(inb), None, ctypes.byref(ent), None, None, 0, ctypes.byref(out)):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def supported():
    return os.name == "nt"


def remember(sig):
    if not supported():
        return False
    try:
        with open(VAULT_PATH, "wb") as f:
            f.write(_dpapi(sig, True))
        return True
    except Exception:
        return False


def recall():
    if not supported() or not os.path.exists(VAULT_PATH):
        return None
    try:
        return _dpapi(open(VAULT_PATH, "rb").read(), False)
    except Exception:
        return None


def forget():
    try:
        os.remove(VAULT_PATH)
    except OSError:
        pass
