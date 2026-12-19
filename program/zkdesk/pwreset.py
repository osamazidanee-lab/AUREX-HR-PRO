"""100.16.2: استرجاع كلمة سر مستخدم البرنامج (الجهاز الرئيسي، سيرفر SQL، والأجهزة الفرعية).

المسار: المستخدم يضغط «نسيت كلمة السر؟» بشاشة الدخول ← يُحفظ طلب في قاعدة البيانات المشتركة ← مدير النظام (على أي جهاز:
رئيسي أو فرعي) يرى الطلب بصفحة «المستخدمون» ويصدر كوداً من 8 أرقام (100.30.1؛ كان 6) ← المستخدم يكتب الكود ويختار كلمة سر جديدة.
الكود: صالح 15 دقيقة، لمرة واحدة، يُلغى بعد 5 محاولات خاطئة، ولا يُحفظ إلا مُجزّأً (hash). كل شيء يُسجَّل بسجل التدقيق.
يعمل على اتصال القاعدة الخام (قبل تسجيل الدخول لا يوجد Repo)."""
import hashlib, hmac, json, secrets
from datetime import datetime, timedelta

KEY = "cfg_pw_resets"
FMT = "%Y-%m-%d %H:%M:%S"
CODE_MIN, ASK_HOURS, MAX_BAD = 15, 24, 5
# 100.30.1 (R7): الأكواد الجديدة 8 أرقام (أرقام فقط ليسهل نطقها) وتُحفظ بـ PBKDF2 (لا SHA-256 مرة واحدة): من يقرأ القاعدة
# لا يجرّب 100 مليون كود خلال صلاحية الكود (15 دقيقة). كود 6 أرقام صدر قبل التحديث يبقى مقبولاً حتى تنتهي صلاحيته.
CODE_DIGITS, KDF_ITER = 8, 120_000


def _load(db):
    try:
        r = db.one("SELECT v FROM meta WHERE k=?", (KEY,))
        d = json.loads(r["v"]) if r and r["v"] else {}
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(db, d):
    v = json.dumps(d, ensure_ascii=False)
    if db.one("SELECT v FROM meta WHERE k=?", (KEY,)):
        db.x("UPDATE meta SET v=? WHERE k=?", (v, KEY))
    else:
        db.insert("meta", {"k": KEY, "v": v})


def _audit(db, usr, what, now):
    try:
        from . import auditchain
        auditchain.write(db, usr, what, now.strftime(FMT))
    except Exception:
        pass


def _hash(username, code, salt, kdf=""):
    if kdf == "pbkdf2":
        return hashlib.pbkdf2_hmac("sha256", ("%s|%s" % (username, code)).encode(), salt.encode(), KDF_ITER).hex()
    return hashlib.sha256(("%s|%s|%s" % (salt, username, code)).encode()).hexdigest()     # أكواد ما قبل 100.30.1


def _t(s):
    try:
        return datetime.strptime(s, FMT)
    except (ValueError, TypeError):
        return None


def _clean(d, now):
    """يحذف الطلبات القديمة (24 ساعة) والأكواد المنتهية التي لم تُستعمل."""
    for u in list(d):
        r = d[u]; asked, exp = _t(r.get("asked")), _t(r.get("exp"))
        if r.get("hash"):
            if not exp or now > exp:
                d.pop(u)
        elif not asked or now - asked > timedelta(hours=ASK_HOURS):
            d.pop(u)
    return d


def _user(db, username):
    r = db.one("SELECT id,username,full_name,role,perms,active FROM users WHERE username=?", (str(username or "").strip().lower(),))
    return dict(r) if r else None


def request(db, username, pc="", now=None):
    """طلب استرجاع من شاشة الدخول. لا يكشف إن كان الاسم موجوداً (يرجع دائماً بلا خطأ)؛ يُحفظ فقط لمستخدم نشط."""
    now = now or datetime.now(); u = _user(db, username)
    if not u or not u["active"]:
        _audit(db, str(username or "")[:40], "طلب استرجاع كلمة سر لاسم غير موجود/معطّل", now); return False
    d = _clean(_load(db), now)
    if d.get(u["username"], {}).get("hash"):
        return True                                           # صدر له كود وما زال صالحاً: لا يُلغى بطلب جديد
    d[u["username"]] = {"asked": now.strftime(FMT), "pc": str(pc or "")[:60]}
    _save(db, d); _audit(db, u["username"], "طلب استرجاع كلمة المرور من شاشة الدخول (%s)" % (pc or "—"), now)
    return True


def pending(db, now=None):
    """طلبات تنتظر قرار المدير: [{username, full_name, asked, pc}]."""
    now = now or datetime.now(); out = []
    for u, r in sorted(_clean(_load(db), now).items()):
        if not r.get("hash"):
            x = _user(db, u)
            if x and x["active"]:
                out.append({"username": u, "full_name": x["full_name"], "asked": r.get("asked", ""), "pc": r.get("pc", ""), "admin": x["role"] == "admin" or x["perms"] == "*"})
    return out


def issue(db, username, by, now=None):
    """المدير يصدر كود الاسترجاع لهذا المستخدم (حتى بلا طلب مسبق). يرجع الكود ليُعطى لصاحبه."""
    now = now or datetime.now(); u = _user(db, username)
    if not u or not u["active"]:
        raise ValueError("المستخدم غير موجود أو معطّل")
    code = "%0*d" % (CODE_DIGITS, secrets.randbelow(10 ** CODE_DIGITS)); salt = secrets.token_hex(16)
    d = _clean(_load(db), now)
    d[u["username"]] = {"asked": d.get(u["username"], {}).get("asked", ""), "hash": _hash(u["username"], code, salt, "pbkdf2"), "salt": salt, "kdf": "pbkdf2",
                        "exp": (now + timedelta(minutes=CODE_MIN)).strftime(FMT), "bad": 0, "by": str(by)[:40]}
    _save(db, d); _audit(db, str(by), "إصدار كود استرجاع كلمة المرور للمستخدم «%s»" % u["username"], now)
    return code


def cancel(db, username, by="", now=None):
    now = now or datetime.now(); d = _load(db)
    if d.pop(str(username or "").strip().lower(), None) is not None:
        _save(db, d); _audit(db, str(by), "رفض/إلغاء طلب استرجاع كلمة المرور للمستخدم «%s»" % username, now)


def _set_password(db, u, new_password, now, how):
    from zkapp import security
    bad = security.strong_enough(new_password, u["username"])
    if bad:
        raise ValueError(bad)
    db.x("UPDATE users SET pass_hash=?, fail_count=0, locked_until='' WHERE id=?", (security.hash_pw(new_password), u["id"]))
    _audit(db, u["username"], "تغيير كلمة المرور عبر الاسترجاع (%s)" % how, now)


def redeem(db, username, code, new_password, now=None):
    """المستخدم يكتب الكود وكلمة السر الجديدة. يرفع ValueError برسالة واضحة عند أي خطأ."""
    now = now or datetime.now(); u = _user(db, username)
    d = _clean(_load(db), now); r = d.get(u["username"]) if u else None
    if not u or not u["active"] or not r or not r.get("hash"):
        _save(db, d); raise ValueError("لا يوجد كود استرجاع صالح لهذا المستخدم، اطلب كوداً جديداً من مدير النظام")
    given = "".join(str(code or "").split()).replace("-", "")
    if not hmac.compare_digest(_hash(u["username"], given, r.get("salt", ""), r.get("kdf", "")), r["hash"]):
        r["bad"] = int(r.get("bad") or 0) + 1
        if r["bad"] >= MAX_BAD:
            d.pop(u["username"]); _save(db, d); _audit(db, u["username"], "إلغاء كود الاسترجاع بعد %d محاولات خاطئة" % MAX_BAD, now)
            raise ValueError("محاولات كثيرة خاطئة: أُلغي الكود. اطلب كوداً جديداً من مدير النظام")
        _save(db, d); raise ValueError("الكود غير صحيح (المحاولة %d من %d)" % (r["bad"], MAX_BAD))
    _set_password(db, u, new_password, now, "كود من %s" % (r.get("by") or "المدير"))        # كلمة ضعيفة ترفع خطأ ويبقى الكود
    d.pop(u["username"], None); _save(db, d)
    return True


def admins(db):
    """100.17.1: حسابات مدير النظام النشطة [(username, full_name)] — تُعرض فقط بعد التحقق من كود المالك
    (المالك نسي اسم المستخدم نفسه)."""
    rows = db.q("SELECT username, full_name FROM users WHERE active=1 AND (role='admin' OR perms='*') ORDER BY id")
    return [(r["username"], r["full_name"] or "") for r in rows]


def owner_reset(db, username, new_password, now=None):
    """مدير النظام نسي كلمته ولا مدير آخر يصدر له كوداً: بعد التحقق من «كود المالك» لهذا الجهاز (خارج هذه الدالة)."""
    now = now or datetime.now(); u = _user(db, username)
    if not u or not u["active"]:
        raise ValueError("المستخدم غير موجود أو معطّل")
    if not (u["role"] == "admin" or u["perms"] == "*"):
        raise ValueError("كود المالك يُستعمل لحساب مدير النظام فقط، باقي المستخدمين يصدر لهم المدير كوداً")
    _set_password(db, u, new_password, now, "كود المالك")
    return True


def owner_account(db, username, new_password, now=None):
    """100.17.1: بعد التحقق من «كود المالك» (خارج هذه الدالة): المالك نسي اسم المستخدم وكلمة السر.
    اسم موجود لمدير ← تُغيَّر كلمة سره. اسم جديد ← يُنشأ حساب «مدير النظام» جديد بكل الصلاحيات.
    البيانات كلها تبقى كما هي (نفس القاعدة). يرجع ("reset"|"new", username)."""
    from zkapp import security
    now = now or datetime.now(); name = str(username or "").strip().lower()
    if not name or not name.replace("_", "").replace(".", "").isalnum() or not name.isascii():
        raise ValueError("اسم المستخدم: أحرف إنجليزية وأرقام فقط (مثل osama أو admin2)")
    u = _user(db, name)
    if u:
        if not u["active"] or not (u["role"] == "admin" or u["perms"] == "*"):
            raise ValueError("هذا الاسم مستخدم لحساب غير مدير، اختر اسماً جديداً")
        _set_password(db, u, new_password, now, "كود المالك")
        return "reset", name
    bad = security.strong_enough(new_password, name)
    if bad:
        raise ValueError(bad)
    db.insert("users", {"username": name, "full_name": "مالك البرنامج", "pass_hash": security.hash_pw(new_password), "role": "admin", "perms": "*",
                        "created": now.strftime("%Y-%m-%d %H:%M")})
    _audit(db, name, "إنشاء حساب مدير نظام جديد بكود المالك (نسيان اسم المستخدم وكلمة المرور)", now)
    return "new", name


# ---- 100.29.2: كود المالك [ZK-SQL] لاسترجاع حساب المدير يُستعمل مرة واحدة فقط
# نفس الكود صالح 48 ساعة ويُحفظ نصّه بالإعدادات حين يُستعمل لفتح إدارة SQL Server؛ بدون هذا القيد يستطيع أي شخص يصل
# لذلك الكود (رسالة تيليجرام/البريد، الإعدادات، نسخة احتياطية) أن ينشئ لنفسه حساب «مدير نظام» خلال الـ48 ساعة.
USED_KEY = "owner_codes_used"


def _code_fp(text):
    from zkapp import licformat as lf
    core = lf.clean_code(lf.extract_code(str(text or ""), lf.TAG_SQL))
    if not core:
        return ""
    # 100.51.1: البصمة من البايتات بعد فك base32 لا من النص — آخر حرف فيه بت زائد يتجاهله فك الترميز، فكان تغييره
    # يعطي نصاً مختلفاً بنفس التوقيع الصالح ويتخطى قيد «مرة واحدة».
    try:
        raw = lf.b32d(core)
    except Exception:
        raw = core.encode()
    return hashlib.sha256(b"aurex-owner|" + raw).hexdigest()


def _used(db):
    try:
        r = db.one("SELECT v FROM meta WHERE k=?", (USED_KEY,))
        d = json.loads(r["v"]) if r and r["v"] else []
        return [x for x in d if isinstance(x, str)] if isinstance(d, list) else []
    except Exception:
        return []


def owner_code_used(db, text):
    """True إن استُعمل هذا الكود من قبل (لاسترجاع حساب، أو هو كود فتح إدارة SQL Server المحفوظ)."""
    fp = _code_fp(text)
    if not fp:
        return False
    if fp in _used(db):
        return True
    try:
        r = db.one("SELECT v FROM meta WHERE k=?", ("cfg_sql_owner_code",))
        return bool(r and r["v"]) and _code_fp(r["v"]) == fp
    except Exception:
        return False


def mark_owner_code(db, text):
    fp = _code_fp(text)
    if not fp:
        return
    d = (_used(db) + [fp])[-200:]
    v = json.dumps(d)
    if db.one("SELECT v FROM meta WHERE k=?", (USED_KEY,)):
        db.x("UPDATE meta SET v=? WHERE k=?", (v, USED_KEY))
    else:
        db.insert("meta", {"k": USED_KEY, "v": v})
