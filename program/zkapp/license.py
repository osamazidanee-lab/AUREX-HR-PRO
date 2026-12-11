"""التفعيل وكود قاعدة البيانات (Ed25519، مربوطان برقم الجهاز).
البرنامج يحمل المفتاح العام فقط؛ المفتاح الخاص عند المالك في «مدير التراخيص».
الترخيص يحمل: اسم العميل، تاريخ الانتهاء، الميزات المسموحة، حد الموظفين، حد الأجهزة."""
import hashlib, hmac, time
from datetime import date
from . import db, license_pub, licformat as lf
from .config import SEEN_PATH

_cache = {"t": 0, "v": None, "info": None}
b32d = lf.b32d
_b32d = lf.b32d


def telegram_bot():
    return (getattr(license_pub, "TELEGRAM_BOT", "") or "").strip().lstrip("@")


def owner_email():
    return (getattr(license_pub, "OWNER_EMAIL", "") or "").strip()


def machine_id():
    raw = ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            raw = winreg.QueryValueEx(k, "MachineGuid")[0]
    except Exception:
        try:
            raw = open("/etc/machine-id").read().strip()
        except Exception:
            import uuid
            raw = str(uuid.getnode())
    h = hashlib.sha256(("zkpro|" + raw).encode()).hexdigest().upper()[:12]
    return "-".join(h[i:i + 4] for i in (0, 4, 8))


def _pub():
    pub = (license_pub.PUBLIC_KEY or "").strip()
    return lf.pub_from_text(pub) if pub else None


# ------------------------------------------------------------------ كود قاعدة البيانات
def verify_dbcode(text, mid=None):
    """يرجع (ok, رسالة, مفتاح AES-256 أو None)."""
    pk = _pub()
    if pk is None:
        return False, "النسخة غير مجهّزة بالمفتاح العام (أعد البناء بـ build.bat)", None
    try:
        sig = lf.verify_dbcode(text, pk, mid or machine_id())
    except lf.LicError as e:
        return False, str(e), None
    return True, "ok", lf.derive_db_key(sig)


def verify_sqlcode(text, mid=None, today=None):
    """كود المالك لإدارة SQL Server: (ok, رسالة, تاريخ الانتهاء أو None)."""
    pk = _pub()
    if pk is None:
        return False, "النسخة غير مجهّزة بالمفتاح العام (أعد البناء بـ build.bat)", None
    try:
        until = lf.verify_sqlcode(text, pk, mid or machine_id(), today)
    except lf.LicError as e:
        return False, str(e), None
    return True, "ok", until


def key_from_sig(sig):
    return lf.derive_db_key(sig)


# ------------------------------------------------------------------ كود التفعيل
def parse(text, mid=None):
    """يرجع (ok, رسالة, info|None) - info يتضمن الميزات والحدود."""
    pk = _pub()
    if pk is None:
        return False, "النسخة غير مجهّزة بمفتاح الترخيص (أعد البناء بـ build.bat)", None
    try:
        info = lf.parse_activation(text, pk, mid or machine_id())
    except lf.LicError as e:
        return False, str(e), None
    if info["exp"] and date.today() > info["exp"]:
        return False, "انتهت صلاحية الترخيص بتاريخ %s" % info["exp"].isoformat(), info
    return True, "ok", info


def verify(text, mid=None):
    """(ok, رسالة, تاريخ الانتهاء) - للتوافق مع بقية البرنامج."""
    ok, msg, info = parse(text, mid)
    return ok, msg, (info or {}).get("exp")


# ------------------------------------------------------------------ حماية من إرجاع التاريخ
def _seen_mac(n):
    return hmac.new(machine_id().encode(), str(n).encode(), "sha256").hexdigest()[:16]


def _file_seen():
    try:
        n, mac = open(SEEN_PATH).read().split(":")
        return int(n) if hmac.compare_digest(mac, _seen_mac(int(n))) else 0
    except Exception:
        return 0


def _touch_seen(now):
    try:
        with open(SEEN_PATH, "w") as f:
            f.write("%d:%s" % (now, _seen_mac(now)))
    except OSError:
        pass


def status(force=False):
    now = time.time()
    if not force and _cache["v"] and now - _cache["t"] < 15:
        return _cache["v"]
    key = db.meta_get("license")
    info = None
    if not key:
        v = (False, "البرنامج غير مفعّل", None)
    else:
        ok, msg, info = parse(key)
        v = (ok, msg, (info or {}).get("exp"))
        if ok:
            last = max(int(db.meta_get("last_seen", "0") or 0), _file_seen())
            if last and now < last - 86400:
                v = (False, "تم اكتشاف تغيير في تاريخ الجهاز - صحّح التاريخ", v[2])
            elif now - last > 60:
                db.meta_put("last_seen", int(now))
                _touch_seen(int(now))
    _cache.update(t=now, v=v, info=info if v[0] else None)
    return v


def info():
    """معلومات الترخيص الفعّال أو None."""
    status()
    return _cache["info"]


def has(feature):
    i = info()
    return bool(i and feature in i["features"])


def limits():
    i = info() or {}
    return i.get("max_emp", 0), i.get("max_dev", 0)


def activate(text):
    ok, msg, _ = parse(text)
    text = lf.extract_code(text, lf.TAG_ACT)
    if ok:
        db.meta_put("license", lf.clean_code(text))
        db.meta_put("last_seen", int(time.time()))
        _touch_seen(int(time.time()))
    status(force=True)
    return ok, msg
