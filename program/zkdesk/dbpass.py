"""كلمة سر قاعدة البيانات: يضعها المستخدم داخل البرنامج عند أول تشغيل ويُطلب إدخالها عند كل فتح.
مفتاح البيانات الحقيقي (32 بايت عشوائي) محفوظ مغلّفاً بمفتاح مشتق من كلمة السر (scrypt)، فتغيير كلمة السر لا يعيد تشفير البيانات."""
import base64, hashlib, json, os
from . import crypto

MIN_LEN = 6


def _kek(pw, salt):
    return hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=2 ** 15, r=8, p=1, dklen=32, maxmem=2 ** 27)


def exists(path):
    return os.path.exists(path)


def check_strength(pw):
    if len(pw or "") < MIN_LEN:
        return "كلمة سر قاعدة البيانات %d أحرف على الأقل" % MIN_LEN
    return ""


def _write(path, salt, kek, master):
    wrapped = crypto.seal(kek, base64.b64encode(master).decode(), b"dbkey")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    open(tmp, "w", encoding="utf-8").write(json.dumps({"v": 1, "salt": base64.b64encode(salt).decode(), "wrapped": wrapped}))
    os.replace(tmp, path)


def create(path, pw, master=None):
    bad = check_strength(pw)
    if bad:
        raise ValueError(bad)
    master = master or os.urandom(32)
    salt = os.urandom(16)
    _write(path, salt, _kek(pw, salt), master)
    _escrow(path, master)
    return master


def _escrow(path, master):
    """100.17.0: نسخة استرجاع لمفتاح البيانات مشفّرة لمفتاح المالك (انظر dbrec.py). لا تفشل الفتح أبداً."""
    try:
        from . import dbrec
        dbrec.ensure(path, master)
    except Exception:
        pass


def unlock(path, pw):
    """يرجع مفتاح البيانات أو يرمي crypto.BadKey عند كلمة سر خاطئة."""
    cfg = json.load(open(path, encoding="utf-8"))
    kek = _kek(pw, base64.b64decode(cfg["salt"]))
    master = base64.b64decode(crypto.unseal(kek, cfg["wrapped"], b"dbkey"))
    _escrow(path, master)
    return master


def change(path, old, new):
    bad = check_strength(new)
    if bad:
        raise ValueError(bad)
    master = unlock(path, old)
    salt = os.urandom(16)
    _write(path, salt, _kek(new, salt), master)
