"""سجل الأكواد المستهلكة: كل كود تفعيل له رقم تسلسلي يُستعمل مرة واحدة.
يُحفظ السجل خارج مجلد التثبيت (Registry + ProgramData) فلا يمحوه حذف البرنامج؛ لذلك الكود القديم لا يعمل بعد إعادة التثبيت
ويُطلب كود جديد. الإدخالات موقّعة بـ HMAC مرتبط برقم الجهاز فلا يمكن تزويرها بسهولة."""
import hashlib, hmac, os

REG_PATH = r"Software\ZKAttendancePro\c"


def _dir():
    base = os.environ.get("ZK_CONSUMED_DIR") or os.path.join(os.environ.get("PROGRAMDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro")
    return base


def _mac(mid, serial):
    return hmac.new(("zkc|" + mid).encode(), serial.encode(), hashlib.sha256).hexdigest()[:12]


def _file():
    return os.path.join(_dir(), ".zkc")


def _load_file(mid):
    out = set()
    try:
        for ln in open(_file(), encoding="ascii"):
            s, _, m = ln.strip().partition(":")
            if s and hmac.compare_digest(m, _mac(mid, s)):
                out.add(s)
    except OSError:
        pass
    return out


def _load_reg(mid):
    out = set()
    if os.name != "nt" or os.environ.get("ZK_CONSUMED_DIR"):
        return out
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH) as k:
            i = 0
            while True:
                name, val, _ = winreg.EnumValue(k, i); i += 1
                if hmac.compare_digest(str(val), _mac(mid, name)):
                    out.add(name)
    except OSError:
        pass
    return out


def used(mid):
    return _load_file(mid) | _load_reg(mid)


def is_used(mid, serial):
    return serial in used(mid)


def mark(mid, serial):
    m = _mac(mid, serial)
    try:
        os.makedirs(_dir(), exist_ok=True)
        with open(_file(), "a", encoding="ascii") as f:
            f.write("%s:%s\n" % (serial, m))
    except OSError:
        pass
    if os.name == "nt" and not os.environ.get("ZK_CONSUMED_DIR"):
        try:
            import winreg
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_PATH) as k:
                winreg.SetValueEx(k, serial, 0, winreg.REG_SZ, m)
        except OSError:
            pass
