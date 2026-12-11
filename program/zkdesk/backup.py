"""نسخ احتياطي مشفّر بكلمة سر (يضعها المستخدم أول تسجيل دخول) واسترجاع كامل أو لقسم واحد.
الحقول الحساسة تُفكّ داخل النسخة (المحمية بكلمة السر) وتُعاد تشفيرها بمفتاح القاعدة الحالي عند الاسترجاع،
فتعمل النسخة حتى على جهاز/قاعدة بمفتاح مختلف."""
import gzip, hashlib, json, os
from datetime import datetime
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"ZKBK2"
# أولاً الجداول الأب؛ الحذف بعكس الترتيب
TABLES = ["users", "departments", "shifts", "patterns", "employees", "devices", "holidays", "punches", "leaves", "loans", "adjustments", "audit", "hr_warnings", "hr_custody", "hr_reviews", "hr_files", "hr_loan_requests", "errands", "contracts"]
# اسم الحقل المشفّر لكل عمود (AAD)
ENC = {"employees": {c: c for c in ("phone", "national_id", "email", "bank_account", "bank_iban", "bank_accounts", "wallet_no",
                                    "hourly_rate", "base_salary", "allowances", "ot_rate")},
       "contracts": {"salary": "salary"},
       "loans": {"amount": "loan_amount", "installment": "loan_inst"}, "adjustments": {"amount": "adj_amount"},
       "hr_files": {"data": "file_data"}, "hr_loan_requests": {"amount": "loan_amount"}}
# أقسام النسخة الجزئية: اسم القسم -> جداوله (الأب أولاً)
SECTIONS = {"employees": ["employees"], "departments": ["departments"], "shifts": ["shifts", "patterns", "holidays"], "leaves": ["leaves", "errands"], "loans": ["loans", "hr_loan_requests"],
            "adjust": ["adjustments"], "devices": ["devices"], "reports": ["punches"], "users": ["users"], "audit": ["audit"],
            "warnings": ["hr_warnings"], "custody": ["hr_custody"], "reviews": ["hr_reviews"], "files": ["hr_files"], "contracts": ["contracts"]}


class BackupError(Exception):
    pass


def _key(pw, salt):
    return hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=2 ** 15, r=8, p=1, dklen=32, maxmem=2 ** 27)


def _cols(db, table):
    if db.kind == "mssql":
        return [r["COLUMN_NAME"] for r in db.q("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME=? ORDER BY ORDINAL_POSITION", (table,))]
    return [r["name"] for r in db.q("PRAGMA table_info(%s)" % table)]


def dump(repo, tables=None):
    tables = tables or TABLES
    db, out = repo.db, {}
    for t in tables:
        rows = db.q("SELECT * FROM %s ORDER BY 1" % t)
        for r in rows:
            for col, name in ENC.get(t, {}).items():
                r[col] = repo.f.dec(name, r.get(col, "")) if r.get(col) else ""
            for k, v in list(r.items()):
                if isinstance(v, bool):
                    r[k] = int(v)
        out[t] = rows
    cfg = db.q("SELECT k,v FROM meta WHERE k LIKE 'cfg\\_%' ESCAPE '\\'")
    return {"v": 2, "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "tables": out, "cfg": cfg}


def seal(data, pw):
    if not pw:
        raise BackupError("كلمة سر النسخة الاحتياطية مطلوبة")
    salt, nonce = os.urandom(16), os.urandom(12)
    raw = gzip.compress(json.dumps(data, ensure_ascii=False).encode("utf-8"))
    return MAGIC + salt + nonce + AESGCM(_key(pw, salt)).encrypt(nonce, raw, MAGIC)


def open_blob(blob, pw):
    if not blob.startswith(MAGIC) or len(blob) < 45:
        raise BackupError("هذا ليس ملف نسخة احتياطية صالح")
    salt, nonce, body = blob[5:21], blob[21:33], blob[33:]
    try:
        raw = AESGCM(_key(pw, salt)).decrypt(nonce, body, MAGIC)
    except InvalidTag:
        raise BackupError("كلمة سر النسخة الاحتياطية غير صحيحة أو الملف تالف")
    return json.loads(gzip.decompress(raw).decode("utf-8"))


def make(repo, pw, tables=None):
    return seal(dump(repo, tables), pw)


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


def restore(repo, blob, pw, tables=None):
    """يستبدل محتوى الجداول المطلوبة بما في النسخة (عملية ذرّية). يرجع عدد الصفوف المستعادة."""
    data = open_blob(blob, pw)
    have = data["tables"]
    full = tables is None or set(TABLES) <= set(tables)       # يشمل نسخاً أقدم ينقصها بعض الجداول
    tables = [t for t in (tables or TABLES) if t in have]
    if not tables:
        raise BackupError("النسخة لا تحتوي هذا القسم")
    db, n = repo.db, 0
    with db.lock:
        cur = db.raw.cursor()
        try:
            if db.kind == "sqlite":
                cur.execute("PRAGMA foreign_keys=OFF")
            for t in reversed(tables):
                cur.execute("DELETE FROM %s" % t)
            for t in tables:
                rows = have[t]
                if not rows:
                    continue
                cols = list(rows[0])
                if db.kind == "mssql" and "id" in cols:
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
                if db.kind == "mssql" and "id" in cols:
                    cur.execute("SET IDENTITY_INSERT %s OFF" % t)
            if full:
                cur.execute("DELETE FROM meta WHERE k LIKE 'cfg\\_%' ESCAPE '\\'")
                for r in data.get("cfg", []):
                    cur.execute("INSERT INTO meta(k,v) VALUES(?,?)", (r["k"], r["v"]))
            db.raw.commit()
        except Exception:
            db.raw.rollback(); raise
        finally:
            if db.kind == "sqlite":
                cur.execute("PRAGMA foreign_keys=ON")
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
