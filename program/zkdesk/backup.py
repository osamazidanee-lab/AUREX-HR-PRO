"""نسخ احتياطي مشفّر بكلمة سر (يضعها المستخدم أول تسجيل دخول) واسترجاع كامل أو لقسم واحد.
الحقول الحساسة تُفكّ داخل النسخة (المحمية بكلمة السر) وتُعاد تشفيرها بمفتاح القاعدة الحالي عند الاسترجاع،
فتعمل النسخة حتى على جهاز/قاعدة بمفتاح مختلف."""
import base64, gzip, hashlib, json, os, re
from datetime import datetime
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"ZKBK2"                    # الصيغة القديمة: scrypt n=2^15 ثابت — تُقرأ دائماً
MAGIC3 = b"ZKBK3"                   # 100.30.1 (R3): بايت بعد المقدمة = log2(n) لـ scrypt، فتُرفع القوة لاحقاً دون كسر القديم
LOGN_NEW = 17                       # 2^17 (128MB ذاكرة، توصية OWASP) للنسخ الجديدة
MIN_PW = 8                          # الحد الأدنى لكلمة سر نسخ جديدة (القديمة بأي طول تبقى تفتح نسخها)
# أولاً الجداول الأب؛ الحذف بعكس الترتيب
TABLES = ["users", "departments", "shifts", "patterns", "employees", "roster", "devices", "holidays", "punches", "punches_archive", "leaves", "loans", "adjustments", "audit", "hr_warnings", "hr_custody", "hr_reviews", "hr_files", "hr_loan_requests", "errands", "contracts", "emp_ledger", "salary_changes", "payroll_close", "change_log", "ot_requests", "cameras"]
# اسم الحقل المشفّر لكل عمود (AAD)
ENC = {"employees": {c: c for c in ("phone", "national_id", "email", "bank_account", "bank_iban", "bank_accounts", "wallet_no",
                                    "hourly_rate", "base_salary", "allowances", "ot_rate")},
       "contracts": {"salary": "salary"},
       "loans": {"amount": "loan_amount", "installment": "loan_inst"}, "adjustments": {"amount": "adj_amount"},
       "hr_files": {"data": "file_data"}, "hr_loan_requests": {"amount": "loan_amount"},
       "emp_ledger": {"debit": "led_debit", "credit": "led_credit"}, "salary_changes": {"old_val": "sal_old", "new_val": "sal_new"},
       "payroll_close": {"snap": "pay_snap"},
       "change_log": {"old_val": "chg_old", "new_val": "chg_new", "meta": "chg_meta"}}
# أقسام النسخة الجزئية: اسم القسم -> جداوله (الأب أولاً)
SECTIONS = {"employees": ["employees"], "departments": ["departments"], "shifts": ["shifts", "patterns", "holidays", "roster"], "leaves": ["leaves", "errands"], "loans": ["loans", "hr_loan_requests"],
            "adjust": ["adjustments", "ot_requests"], "devices": ["devices"], "reports": ["punches", "punches_archive"], "users": ["users"], "audit": ["audit", "change_log"],
            "warnings": ["hr_warnings"], "custody": ["hr_custody"], "reviews": ["hr_reviews"], "files": ["hr_files"], "contracts": ["contracts"],
            "ledger": ["emp_ledger"], "raises": ["salary_changes"], "payclose": ["payroll_close"], "cameras": ["cameras"]}


# 100.37.1: جداول ممكن ما تكون موجودة بالقاعدة (الأرشيف بينعمل أول أرشفة) — ما بتوقف النسخة ولا الاسترجاع
OPTIONAL = ("punches_archive", "cameras")
# 100.37.1: على SQL Server المفاتيح الأجنبية شغّالة وقت الاسترجاع: مسح الموظفين بيمسح إجازاتهم وسلفهم وتسوياتهم (CASCADE)،
# ومسح الأقسام/الورديات بيفضّي قسم ووردية كل موظف (SET NULL). لما يسترجع قسم لحاله، بنحفظ هالبيانات المرتبطة وبنرجعها.
CASCADE_KIDS = {"employees": (("leaves", "emp_id"), ("loans", "emp_id"), ("adjustments", "emp_id"))}
SETNULL_KIDS = {"departments": (("employees", "dept_id"),), "shifts": (("employees", "shift_id"),)}


class BackupError(Exception):
    pass


def _key(pw, salt, logn=15):
    if not 14 <= int(logn) <= 20:
        raise BackupError("هذا ليس ملف نسخة احتياطية صالح")
    return hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=2 ** int(logn), r=8, p=1, dklen=32, maxmem=2 ** (int(logn) + 11))


def pw_error(pw):
    """رسالة خطأ لكلمة سر نسخ جديدة ضعيفة، أو "" إن كانت مقبولة."""
    return "" if len(pw or "") >= MIN_PW else "كلمة سر النسخ الاحتياطي %d أحرف على الأقل" % MIN_PW


def is_backup_blob(head):
    return bytes(head[:5]) in (MAGIC, MAGIC3)


# 100.42.0: كلمة سر الكاميرا ما بتنفك داخل النسخة: بتنختم من جديد بمفتاح مشتق من كلمة سر النسخة (طبقة فوق تشفير الملف)،
# فلو حدا فتح ملف النسخة ما بيلاقيها نص واضح، وبالاسترجاع بتنفك وبتنختم بمفتاح القاعدة الجديدة.
CAM_SALT = "cam_salt"


def _cam_key(pw, salt):
    return hashlib.scrypt(str(pw).encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def _cam_seal(repo, rows, pw, salt):
    from . import crypto
    k = _cam_key(pw, salt) if pw else None
    for r in rows:
        tok = r.get("pass_enc") or ""
        clear = ""
        if tok and k is not None:
            try:
                clear = repo.f.dec("cam_pass", tok)
            except Exception:
                clear = ""
        r["pass_enc"] = crypto.seal(k, clear, b"cam_pass") if (clear and k is not None) else ""


def _cam_open(repo, rows, pw, salt):
    from . import crypto
    k = _cam_key(pw, salt) if (pw and salt) else None
    for r in rows:
        tok = r.get("pass_enc") or ""
        clear = ""
        if tok and k is not None:
            try:
                clear = crypto.unseal(k, tok, b"cam_pass")
            except Exception:
                clear = ""
        r["pass_enc"] = repo.f.enc("cam_pass", clear) if clear else ""


def dump(repo, tables=None, pw=None, admin=True):
    """pw: كلمة سر النسخة (لختم كلمات سر الكاميرات؛ بدونها بتنشال). admin=False: بلا جدول الكاميرات أبداً."""
    tables = [t for t in (tables or TABLES) if admin or t not in ADMIN_ONLY_DUMP]
    db, out = repo.db, {}
    cam_salt = os.urandom(16)
    for t in tables:
        if t in OPTIONAL and not _exists(db, t):
            continue
        rows = db.q("SELECT * FROM %s ORDER BY 1" % t)
        for r in rows:
            for col, name in ENC.get(t, {}).items():
                r[col] = repo.f.dec(name, r.get(col, "")) if r.get(col) else ""
            for k, v in list(r.items()):
                if isinstance(v, bool):
                    r[k] = int(v)
            if t in ("audit", "change_log"):  # 100.30.1: توقيع السلسلة مرتبط بمفتاح هذه القاعدة — لا يُنقل (والنسخ تبقى تُسترجع بالنسخ الأقدم)
                r.pop("prev", None); r.pop("mac", None)
        if t == "cameras":
            _cam_seal(repo, rows, pw, cam_salt)
        out[t] = rows
    cfg = db.q("SELECT k,v FROM meta WHERE k LIKE 'cfg\\_%' ESCAPE '\\'")
    # 100.51.1: كود المالك (يفتح إدارة SQL Server ويُنشئ حساب مدير) لا يُنسخ للنسخة الاحتياطية — أي مستخدم لديه صلاحية النسخ كان يقرأه منها
    cfg = [r for r in cfg if r.get("k") not in BACKUP_SKIP_CFG]
    data = {"v": 2, "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "tables": out, "cfg": cfg}
    if "cameras" in out:
        data[CAM_SALT] = base64.b64encode(cam_salt).decode("ascii")
    return data


BACKUP_SKIP_CFG = {"cfg_sql_owner_code", "cfg_pw_resets"}


def _exists(db, t):
    try:
        if db.kind == "mssql":
            return bool(db.one("SELECT OBJECT_ID(?) AS i", (t,))["i"])
        return bool(db.one("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (t,)))
    except Exception:
        return False


def _ensure_optional(cur, kind, t):
    """ينشئ جدولاً اختيارياً ناقصاً قبل استرجاعه (نفس شكل health.archive_punches)."""
    if t != "punches_archive":
        return
    if kind == "mssql":
        cur.execute("IF OBJECT_ID('punches_archive') IS NULL CREATE TABLE punches_archive(id INT NOT NULL, "
                    "device_id INT NOT NULL DEFAULT 0, code NVARCHAR(30) NOT NULL, ts NVARCHAR(19) NOT NULL, "
                    "status INT NOT NULL DEFAULT 0, punch INT NOT NULL DEFAULT 0, source NVARCHAR(30) NOT NULL DEFAULT 'sync')")
    else:
        cur.execute("CREATE TABLE IF NOT EXISTS punches_archive AS SELECT id,device_id,code,ts,status,punch,source FROM punches WHERE 0")


def _is_identity(cur, t):
    cur.execute("SELECT COLUMNPROPERTY(OBJECT_ID(?), 'id', 'IsIdentity')", (t,))
    row = cur.fetchone()
    return bool(row and row[0] == 1)


def _fetch(cur, sql, params=()):
    cur.execute(sql, params)
    cols = [d[0] for d in cur.description]
    return cols, [tuple(r) for r in cur.fetchall()]


def seal(data, pw):
    if not pw:
        raise BackupError("كلمة سر النسخة الاحتياطية مطلوبة")
    salt, nonce = os.urandom(16), os.urandom(12)
    raw = gzip.compress(json.dumps(data, ensure_ascii=False).encode("utf-8"))
    head = MAGIC3 + bytes([LOGN_NEW])
    return head + salt + nonce + AESGCM(_key(pw, salt, LOGN_NEW)).encrypt(nonce, raw, head)


def open_blob(blob, pw):
    if blob.startswith(MAGIC3) and len(blob) >= 46:                # 100.30.1: المعاملات محفوظة داخل الملف
        head, logn = blob[:6], blob[5]
        salt, nonce, body = blob[6:22], blob[22:34], blob[34:]
    elif blob.startswith(MAGIC) and len(blob) >= 45:                 # نسخ ما قبل 100.30.1
        head, logn = MAGIC, 15
        salt, nonce, body = blob[5:21], blob[21:33], blob[33:]
    else:
        raise BackupError("هذا ليس ملف نسخة احتياطية صالح")
    try:
        raw = AESGCM(_key(pw, salt, logn)).decrypt(nonce, body, head)
    except InvalidTag:
        raise BackupError("كلمة سر النسخة الاحتياطية غير صحيحة أو الملف تالف")
    return json.loads(gzip.decompress(raw).decode("utf-8"))


def make(repo, pw, tables=None, admin=True):
    return seal(dump(repo, tables, pw, admin), pw)


def default_name(label="all"):
    return "ZK-backup-%s-%s.zkbak" % (label, datetime.now().strftime("%Y%m%d-%H%M%S"))


def write_file(path, blob):
    """كتابة ذرّية: ملف مؤقت ثم استبدال — لا يبقى ملف فارغ/مقطوع ولا تُتلف نسخة سابقة بنفس الاسم عند الفشل."""
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return path


# 100.29.2: جداول/إعدادات لا يسترجعها إلا مدير النظام: ملف النسخة يصنعه أي شخص بكلمة سر يختارها، فاسترجاع المستخدمين
# أو الإعدادات (منها طلبات استرجاع كلمة السر) من مستخدم عنده صلاحية «النسخ» فقط = يصنع لنفسه حساب مدير أو يمسح سجل التدقيق.
ADMIN_ONLY = ("users", "audit", "change_log", "cameras")       # 100.39.1: سجل التعديلات بالقيم زي سجل التدقيق · 100.42.0: الكاميرات
ADMIN_ONLY_DUMP = ("cameras",)                       # 100.42.0: نسخة يعملها غير مدير النظام ما فيها الكاميرات أصلاً
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
# 100.39.1: جداول مربوطة بالموظف بعمود emp_id (نفس Repo.EMP_TABLES بدون البصمات + الجدول الذكي)
EMP_ID_TABLES = ("leaves", "loans", "adjustments", "contracts", "emp_ledger", "salary_changes", "hr_warnings", "hr_custody",
                 "hr_reviews", "hr_files", "hr_loan_requests", "errands", "ot_requests", "roster")


def restore(repo, blob, pw, tables=None, admin=True):
    """يستبدل محتوى الجداول المطلوبة بما في النسخة (عملية ذرّية). يرجع عدد الصفوف المستعادة.
    admin=False: لا تُسترجع جداول المستخدمين وسجل التدقيق ولا الإعدادات (cfg_)."""
    data = open_blob(blob, pw)
    have = data["tables"]
    if not isinstance(have, dict):
        raise BackupError("هذا ليس ملف نسخة احتياطية صالح")
    full = tables is None or set(TABLES) <= set(tables)       # يشمل نسخاً أقدم ينقصها بعض الجداول
    tables = [t for t in (tables or TABLES) if t in have and t in TABLES and (admin or t not in ADMIN_ONLY)]
    if not admin:
        full = False
    if not tables:
        raise BackupError("النسخة لا تحتوي هذا القسم" if admin else "استرجاع هذا القسم لمدير النظام فقط")
    if "cameras" in tables:                                  # 100.42.0: كلمات سر الكاميرات بمفتاح هالقاعدة
        try:
            salt = base64.b64decode(str(data.get(CAM_SALT) or ""))
        except Exception:
            salt = b""
        _cam_open(repo, [r for r in (have["cameras"] or []) if isinstance(r, dict)], pw, salt)
    for t in tables:                                          # أسماء الأعمدة من الملف: معرّفات فقط (لا حقن SQL)
        for r in have[t] or []:
            if not isinstance(r, dict) or not all(isinstance(c, str) and _IDENT.match(c) for c in r):
                raise BackupError("ملف النسخة الاحتياطية تالف أو معدّل")
    db, n = repo.db, 0
    with db.admin() as raw:                                    # 100.37.1: اتصال متجدّد ومهلة أطول
        cur = raw.cursor()
        try:
            if db.kind == "sqlite":
                # PRAGMA foreign_keys لا يعمل داخل معاملة مفتوحة (كتابة سابقة فشلت تتركها مفتوحة على الاتصال المشترك)،
                # فكان استرجاع قسم الموظفين يمسح إجازاتهم وسلفهم (CASCADE) واسترجاع الأقسام يفرّغ قسم كل موظف (SET NULL).
                if raw.in_transaction:
                    raw.commit()
                cur.execute("PRAGMA foreign_keys=OFF")
                cur.execute("PRAGMA foreign_keys")
                if (cur.fetchone() or (1,))[0]:
                    raise BackupError("تعذّر تجهيز القاعدة للاسترجاع، أعد المحاولة")
            for t in tables:
                if t in OPTIONAL:
                    _ensure_optional(cur, db.kind, t)
            kept, nulls = [], []                                # 100.37.1: بيانات مرتبطة مش ضمن الاسترجاع (SQL Server)
            if db.kind == "mssql":
                for t in tables:
                    for kid, col in CASCADE_KIDS.get(t, ()):
                        if kid not in tables:
                            kept.append((kid, col, t) + _fetch(cur, "SELECT * FROM %s" % kid))
                    for kid, col in SETNULL_KIDS.get(t, ()):
                        if kid not in tables:
                            nulls.append((kid, col, t, _fetch(cur, "SELECT id,%s FROM %s WHERE %s IS NOT NULL" % (col, kid, col))[1]))
            for t in reversed(tables):
                cur.execute("DELETE FROM %s" % t)
            # 100.39.1: استرجاع قسم (إجازات/سلف/…) بدون الموظفين: صفوف موظف انحذف بعد النسخة بتنترك — على SQL Server
            # كانت تفشّل استرجاع القسم كله (قيد الموظف)، وعلى SQLite كانت تضل يتيمة وتبيّن بالعدّادات
            emp_ids = None if "employees" in tables else {r[0] for r in _fetch(cur, "SELECT id FROM employees")[1]}
            for t in tables:
                rows = have[t]
                if rows and emp_ids is not None and t in EMP_ID_TABLES and "emp_id" in rows[0]:
                    rows = [r for r in rows if r.get("emp_id") in emp_ids]
                if not rows:
                    continue
                cols = list(rows[0])
                ident = db.kind == "mssql" and "id" in cols and _is_identity(cur, t)
                if ident:
                    cur.execute("SET IDENTITY_INSERT %s ON" % t)
                sql = "INSERT INTO %s(%s) VALUES(%s)" % (t, ",".join(cols), ",".join("?" * len(cols)))
                for r in rows:
                    vals = []
                    for c in cols:
                        v = r[c]
                        if c in ENC.get(t, {}) and v not in (None, ""):
                            v = repo.f.enc(ENC[t][c], v)
                        vals.append(v)
                    cur.execute(sql, tuple(vals)); n += 1
                if ident:
                    cur.execute("SET IDENTITY_INSERT %s OFF" % t)
            for kid, col, parent, cols, rows in kept:         # نرجع الإجازات/السلف/التسويات لموظفين لسا موجودين
                ids = {r[0] for r in _fetch(cur, "SELECT id FROM %s" % parent)[1]}
                ci = cols.index(col)
                cur.execute("DELETE FROM %s" % kid)
                ident = "id" in cols and _is_identity(cur, kid)
                if ident:
                    cur.execute("SET IDENTITY_INSERT %s ON" % kid)
                ins = "INSERT INTO %s(%s) VALUES(%s)" % (kid, ",".join(cols), ",".join("?" * len(cols)))
                for r in rows:
                    if r[ci] in ids:
                        cur.execute(ins, r)
                if ident:
                    cur.execute("SET IDENTITY_INSERT %s OFF" % kid)
            for kid, col, parent, pairs in nulls:              # نرجع قسم/وردية كل موظف لو لسا موجودة
                ids = {r[0] for r in _fetch(cur, "SELECT id FROM %s" % parent)[1]}
                for rid, val in pairs:
                    if val in ids:
                        cur.execute("UPDATE %s SET %s=? WHERE id=?" % (kid, col), (val, rid))
            if "employees" in tables:                         # 100.39.1: موظفين انضافوا بعد النسخة راحوا — بياناتهم كمان
                for t in EMP_ID_TABLES:
                    if t not in tables:
                        try:
                            cur.execute("DELETE FROM %s WHERE emp_id NOT IN (SELECT id FROM employees)" % t)
                        except Exception:
                            if db.kind == "mssql":
                                raise
            if "change_log" in tables:                       # 100.41.0: الأسطر المسترجعة بلا توقيع — مرساة الذيل القديمة ما عادت إلها معنى
                cur.execute("DELETE FROM meta WHERE k=?", ("chg_anchor",))
            if full:
                # 100.51.1: كود المالك وسجل استرجاع كلمات السر يبقيان كما هما على هذا الجهاز (لا يُمسحان ولا يُستبدلان من النسخة)
                cur.execute("SELECT v FROM meta WHERE k=?", ("cfg_lone_rest_from",)); _lr = cur.fetchone()
                cur.execute("DELETE FROM meta WHERE k LIKE 'cfg\\_%%' ESCAPE '\\' AND k NOT IN (%s)" % ",".join("?" * len(BACKUP_SKIP_CFG)), tuple(sorted(BACKUP_SKIP_CFG)))
                keys = set()
                for r in data.get("cfg", []):
                    if str(r.get("k", "")).startswith("cfg_") and r.get("k") not in BACKUP_SKIP_CFG:     # 100.29.2: إعدادات cfg_ فقط (لا مفاتيح/أسرار أخرى)
                        cur.execute("INSERT INTO meta(k,v) VALUES(?,?)", (r["k"], r["v"])); keys.add(r["k"])
                if _lr and "cfg_lone_rest_from" not in keys:      # 100.53.0: نسخة أقدم بلا هالتاريخ: يضل تاريخ هالجهاز (رواتب الأشهر القديمة ما بتتغيّر)
                    cur.execute("INSERT INTO meta(k,v) VALUES(?,?)", ("cfg_lone_rest_from", _lr[0]))
            raw.commit()
        except Exception:
            raw.rollback(); raise
        finally:
            if db.kind == "sqlite":
                cur.execute("PRAGMA foreign_keys=ON")
    repo.__dict__.pop("_cfg", None)                          # 100.53.0: على SQL Server الإعدادات مخزّنة 15 ثانية: بعد الاسترجاع تنقرا من جديد فوراً
    if "change_log" in tables:                               # 100.41.0: نختم أسطر السجل المسترجعة بمفتاح هالقاعدة
        try:
            from . import auditchain
            auditchain.resign_chg(db)
        except Exception:
            pass
    return n


def _cfg_path():
    base = os.environ.get("ZK_DESK_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4")
    return os.path.join(base, "backup_dir.txt")


def default_backup_dir():
    base = os.environ.get("ZK_DESK_DIR")
    return os.path.join(base, "backups") if base else os.path.join(os.path.expanduser("~"), "Documents", "ZKAttendanceBackups")


def backup_dir():
    """مجلد النسخ؛ قابل للتغيير (set_backup_dir) ليشير مثلاً لمجلد Google Drive/OneDrive متزامن، فتُرفع النسخ المشفّرة للسحابة تلقائياً دون أي حساب إضافي."""
    d = ""
    try:
        d = open(_cfg_path(), encoding="utf-8").read().strip()
    except OSError:
        pass
    if not d:
        d = default_backup_dir()
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        d = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "ZKAttendancePro4", "backups"); os.makedirs(d, exist_ok=True)
    return d


def set_backup_dir(d):
    """يحفظ مجلد النسخ الجديد (ينشئه إن لم يوجد) ويرجع (نجاح، رسالة خطأ إن فشل)."""
    d = (d or "").strip()
    try:
        os.makedirs(d, exist_ok=True)
        test = os.path.join(d, ".zkwrite_test")
        open(test, "w").write("ok"); os.remove(test)
    except OSError as e:
        return False, str(e)
    os.makedirs(os.path.dirname(_cfg_path()), exist_ok=True)
    tmp = _cfg_path() + ".tmp"
    open(tmp, "w", encoding="utf-8").write(d); os.replace(tmp, _cfg_path())
    return True, ""


def is_cloud_synced(d):
    """تخمين بسيط: هل المسار داخل مجلد Google Drive أو OneDrive معروف على هذا الجهاز؟"""
    low = (d or "").lower()
    return any(k in low for k in ("google drive", "googledrive", "onedrive", "icloud", "dropbox"))


def auto_backup(repo, keep=10):
    """نسخة تلقائية كاملة عند الإغلاق بكلمة السر المحفوظة؛ تُبقي آخر `keep` نسخ تلقائية فقط."""
    pw = repo.backup_pw()
    if not pw:
        return None
    d = backup_dir()
    path = os.path.join(d, "ZK-auto-%s.zkbak" % datetime.now().strftime("%Y%m%d-%H%M%S"))
    write_file(path, make(repo, pw))          # تُبنى النسخة أولاً؛ أي فشل لا يترك ملفاً فارغاً
    autos = sorted(x for x in os.listdir(d) if x.startswith("ZK-auto-") and x.endswith(".zkbak"))
    for old in autos[:-keep]:
        try:
            os.remove(os.path.join(d, old))
        except OSError:
            pass
    return path


def list_backups():
    d = backup_dir()
    out = []
    for x in sorted(os.listdir(d), reverse=True):
        if x.endswith(".zkbak"):
            fp = os.path.join(d, x)
            out.append((x, datetime.fromtimestamp(os.path.getmtime(fp)).strftime("%Y-%m-%d %H:%M"), os.path.getsize(fp) // 1024, fp))
    return out
