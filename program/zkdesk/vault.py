"""تذكّر كلمات سر OZ_HR (قاعدة البيانات، تسجيل الدخول) على هذا الجهاز فقط، عبر Windows DPAPI
المرتبط بحساب ويندوز الحالي وحده. لا تُحفظ أي كلمة سر كنص صريح أبداً: الملف المحفوظ لا يُفك تشفيره
إلا من نفس حساب ويندوز على نفس الجهاز، فنسخه لجهاز آخر أو لحساب آخر عديم الفائدة.
إن لم يكن ويندوز، أو فشل DPAPI لأي سبب، تُطلب كلمة السر في كل مرة كالمعتاد - وهذا سلوك آمن."""
import os

ENTROPY = b"ozhr-remember-v1"


def _dir():
    return os.environ.get("ZK_DESK_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4")


def _path(name):
    d = os.path.join(_dir(), "remember")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "%s.bin" % name)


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


def remember(name, text):
    """يحفظ النص مشفّراً بـ DPAPI (مرتبط بحساب ويندوز الحالي فقط). يرجع True لو نجح الحفظ فعلاً."""
    if not supported() or not text:
        return False
    try:
        with open(_path(name), "wb") as f:
            f.write(_dpapi(text.encode("utf-8"), True))
        return True
    except Exception:
        return False


def recall(name):
    """يرجع النص المحفوظ سابقاً، أو None إن لم يوجد أو تعذّر فك التشفير (جهاز/حساب مختلف مثلاً)."""
    p = _path(name)
    if not supported() or not os.path.exists(p):
        return None
    try:
        return _dpapi(open(p, "rb").read(), False).decode("utf-8")
    except Exception:
        return None


def forget(name):
    try:
        os.remove(_path(name))
    except OSError:
        pass
