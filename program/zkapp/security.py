import hashlib, hmac, os, secrets, threading, time
from datetime import datetime
from . import db
from .config import TS_FMT

PERMS = {"employees": "الموظفون (إضافة وتعديل)", "hr": "الموارد البشرية (أقسام، إجازات، سلف)",
         "shifts": "الورديات وتفعيلها", "devices": "أجهزة البصمة وسحب المستخدمين",
         "punches": "البصمات (عرض وإضافة يدوية)", "reports": "تقارير الدوام", "export": "تصدير Excel / PDF",
         "payroll": "الرواتب (عرض وتعديل)", "payroll_approve": "اعتماد الرواتب وصرفها",
         "users": "إدارة المستخدمين", "backup": "النسخ الاحتياطي", "settings": "الإعدادات والترخيص", "audit": "سجل التدقيق"}
ROLES = {"admin": ("مدير النظام", list(PERMS)),
         "hr": ("مدير موارد بشرية", ["employees", "hr", "shifts", "devices", "punches", "reports", "export", "payroll"]),
         "accountant": ("محاسب رواتب", ["payroll", "payroll_approve", "reports", "export"]),
         "supervisor": ("مشرف", ["employees", "punches", "reports", "export"]),
         "viewer": ("مشاهدة فقط", ["reports"])}


def hash_pw(pw):
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "s1$%s$%s" % (salt.hex(), h.hex())


def check_pw(pw, stored):
    try:
        _, salt, h = stored.split("$")
        c = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(c.hex(), h)
    except Exception:
        return False


_DUMMY = []


def check_user_pw(row, pw):
    """100.29.2: مثل check_pw لكن لمستخدم قد لا يكون موجوداً: يحسب scrypt دائماً (نفس الزمن تقريباً)
    فلا يكشف زمن الرد إن كان اسم المستخدم موجوداً."""
    if not _DUMMY:
        _DUMMY.append(hash_pw(secrets.token_hex(8)))
    stored = (row or {}).get("pass_hash") if row else None
    ok = check_pw(str(pw or ""), stored or _DUMMY[0])
    return bool(row) and bool(stored) and ok


def strong_enough(pw, username=""):
    if len(pw) < 8:
        return "كلمة السر يجب ألا تقل عن 8 أحرف"
    if pw.isdigit() or pw.isalpha():
        return "كلمة السر يجب أن تجمع بين أحرف وأرقام"
    if username and username.lower() in pw.lower():
        return "كلمة السر يجب ألا تحتوي اسم المستخدم"
    if pw.lower() in ("password1", "12345678a", "admin123", "qwerty123", "abc12345"):
        return "كلمة السر شائعة جداً"
    return ""


def user_perms(u):
    if u["role"] == "admin":
        return set(PERMS)
    return {p for p in (u["perms"] or "").split(",") if p in PERMS}


# ---- قفل المحاولات الفاشلة (لكل مفتاح) + إبطاء عام ----
_fails, _flock = {}, threading.Lock()
MAX_FAILS, LOCK_SECONDS = 5, 300


def locked(*keys):
    now = time.time()
    with _flock:
        return max([(_fails.get(k, (0, 0))[1] - now) for k in keys] + [0])


def fail(*keys):
    now = time.time()
    with _flock:
        for k in keys:
            n, until = _fails.get(k, (0, 0))
            n += 1
            _fails[k] = (0, now + LOCK_SECONDS) if n >= MAX_FAILS else (n, until)


def ok_login(*keys):
    with _flock:
        for k in keys:
            _fails.pop(k, None)


# ---- سجل تدقيق مترابط (hash chain) ----
_alock = threading.Lock()


def _h(prev, ts, user, action, detail):
    return hashlib.sha256(("%s|%s|%s|%s|%s" % (prev, ts, user, action, detail)).encode()).hexdigest()


def audit(user, action, detail=""):
    with _alock:
        last = db.one("SELECT hash FROM audit ORDER BY id DESC LIMIT 1")
        prev = last["hash"] if last else "GENESIS"
        ts = datetime.now().strftime(TS_FMT)
        db.x("INSERT INTO audit(ts,user,action,detail,prev,hash) VALUES(?,?,?,?,?,?)",
             (ts, user or "-", action, detail, prev, _h(prev, ts, user or "-", action, detail)))


def verify_audit():
    prev = "GENESIS"
    for r in db.q("SELECT * FROM audit ORDER BY id"):
        if r["prev"] != prev or r["hash"] != _h(prev, r["ts"], r["user"], r["action"], r["detail"]):
            return False, r["id"]
        prev = r["hash"]
    return True, 0


def new_session_secret():
    return secrets.token_bytes(32)      # يتغير كل تشغيل: كل الجلسات تُغلق عند إعادة تشغيل البرنامج
