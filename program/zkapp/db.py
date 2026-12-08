"""قاعدة بيانات SQLite مشفّرة بالكامل (AES-256-GCM).

الملف على القرص مشفّر دائماً. عند الفتح بالمفتاح الصحيح تُحمَّل القاعدة في الذاكرة فقط،
وتُكتب للقرص مشفّرة (كتابة ذرّية) كل ثانيتين عند وجود تغيير، وعند الإيقاف.
لا يوجد أي ملف غير مشفّر على القرص في أي لحظة.
"""
import os, shutil, sqlite3, threading, time
from contextlib import contextmanager
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from .config import DB_PATH

MAGIC = b"ZKDB3\x01"


class BadKey(Exception):
    pass


class Locked(Exception):
    pass


_lock = threading.RLock()
_c = None
_key = None
_dirty = False
_last_bak = 0.0
_thread = None
_stop = threading.Event()

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL DEFAULT '', pass_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'viewer', perms TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1,
  created TEXT, last_login TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS departments(
  id INTEGER PRIMARY KEY, name_ar TEXT NOT NULL UNIQUE, name_en TEXT NOT NULL DEFAULT '', manager TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS shifts(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_en TEXT NOT NULL DEFAULT '',
  start TEXT NOT NULL DEFAULT '08:00', end TEXT NOT NULL DEFAULT '16:00',
  grace_min INTEGER NOT NULL DEFAULT 10, break_min INTEGER NOT NULL DEFAULT 0,
  ot_mult REAL NOT NULL DEFAULT 1.5, weekend TEXT NOT NULL DEFAULT '4,5', active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS employees(
  id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL,
  name_ar TEXT NOT NULL DEFAULT '', name_en TEXT NOT NULL DEFAULT '',
  dept_id INTEGER REFERENCES departments(id) ON DELETE SET NULL,
  job_title TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '',
  national_id TEXT NOT NULL DEFAULT '', hire_date TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
  shift_id INTEGER REFERENCES shifts(id) ON DELETE SET NULL,
  salary_type TEXT NOT NULL DEFAULT 'hourly', hourly_rate REAL NOT NULL DEFAULT 0,
  base_salary REAL NOT NULL DEFAULT 0, allowances REAL NOT NULL DEFAULT 0,
  auth_methods TEXT NOT NULL DEFAULT 'finger,palm,password,card,face',
  card_no TEXT NOT NULL DEFAULT '', device_privilege INTEGER NOT NULL DEFAULT 0, device_uid INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1);
CREATE VIEW IF NOT EXISTS v_emp AS SELECT e.*,
  COALESCE(NULLIF(e.name_ar,''), NULLIF(e.name_en,''), e.code) AS name,
  COALESCE(d.name_ar,'') AS dept FROM employees e LEFT JOIN departments d ON d.id=e.dept_id;
CREATE TABLE IF NOT EXISTS devices(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, ip TEXT NOT NULL, port INTEGER NOT NULL DEFAULT 4370,
  password INTEGER NOT NULL DEFAULT 0, serial TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1,
  live INTEGER NOT NULL DEFAULT 1, last_sync TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS punches(
  id INTEGER PRIMARY KEY, device_id INTEGER, code TEXT NOT NULL, ts TEXT NOT NULL,
  method INTEGER NOT NULL DEFAULT 0, state INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'sync',
  UNIQUE(device_id, code, ts));
CREATE INDEX IF NOT EXISTS ix_punch_code_ts ON punches(code, ts);
CREATE INDEX IF NOT EXISTS ix_punch_ts ON punches(ts);
CREATE TABLE IF NOT EXISTS holidays(day TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS leaves(
  id INTEGER PRIMARY KEY, code TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'annual', start TEXT NOT NULL, end TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'approved', note TEXT NOT NULL DEFAULT '', by TEXT NOT NULL DEFAULT '', created TEXT);
CREATE INDEX IF NOT EXISTS ix_leave_code ON leaves(code, start);
CREATE TABLE IF NOT EXISTS advances(
  id INTEGER PRIMARY KEY, code TEXT NOT NULL, amount REAL NOT NULL, start_month TEXT NOT NULL,
  months INTEGER NOT NULL DEFAULT 1, note TEXT NOT NULL DEFAULT '', by TEXT NOT NULL DEFAULT '', created TEXT);
CREATE TABLE IF NOT EXISTS adjustments(
  code TEXT NOT NULL, month TEXT NOT NULL, bonus REAL NOT NULL DEFAULT 0, deduction REAL NOT NULL DEFAULT 0,
  note TEXT NOT NULL DEFAULT '', PRIMARY KEY(code, month));
CREATE TABLE IF NOT EXISTS payroll_runs(
  month TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'approved', approved_by TEXT, approved_at TEXT,
  paid_at TEXT NOT NULL DEFAULT '', total REAL NOT NULL DEFAULT 0, snapshot TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, user TEXT, action TEXT, detail TEXT, prev TEXT, hash TEXT);
"""

DEFAULTS = {"company": "اسم الشركة", "currency": "₪", "auto_sync_min": "60", "min_gap_min": "5",
            "ot_min_minutes": "15", "idle_minutes": "60", "shifts_enabled": "1", "month_days": "30",
            "late_deduct": "0", "insurance_pct": "0", "tax_pct": "0", "strict_methods": "0", "theme": "dark"}


# ------------------------------------------------------------------ التشفير
def seal(data, key):
    nonce = os.urandom(12)
    return MAGIC + nonce + AESGCM(key).encrypt(nonce, data, MAGIC)


def unseal(blob, key):
    if blob[:len(MAGIC)] != MAGIC:
        raise BadKey("الملف ليس قاعدة بيانات صالحة")
    try:
        return AESGCM(key).decrypt(blob[len(MAGIC):len(MAGIC) + 12], blob[len(MAGIC) + 12:], MAGIC)
    except InvalidTag:
        raise BadKey("كود قاعدة البيانات غير صحيح أو الملف تالف")


# ------------------------------------------------------------------ الفتح والكتابة
def exists():
    return os.path.exists(DB_PATH)


def is_open():
    return _c is not None


def _prepare(c):
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")


def open_db(key):
    """يفتح القاعدة (أو ينشئها إن لم تكن موجودة). يرمي BadKey عند كود خاطئ."""
    global _c, _key, _thread
    with _lock:
        if _c is not None:
            return
        c = sqlite3.connect(":memory:", check_same_thread=False)
        if os.path.exists(DB_PATH):
            with open(DB_PATH, "rb") as f:
                data = unseal(f.read(), key)
            c.deserialize(data)
        _prepare(c)
        _c, _key = c, key
        init()
        flush(force=True)
        if _thread is None or not _thread.is_alive():
            _stop.clear()
            _thread = threading.Thread(target=_flusher, daemon=True, name="db-flusher")
            _thread.start()


def init():
    with _lock:
        _c.executescript(SCHEMA)
        for k, v in DEFAULTS.items():
            _c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        if not _c.execute("SELECT 1 FROM shifts LIMIT 1").fetchone():
            _c.execute("INSERT INTO shifts(name,name_en) VALUES('الدوام الرسمي','Regular shift')")
        _c.commit()
        _mark()


def _mark():
    global _dirty
    _dirty = True


def snapshot():
    """بايتات قاعدة بيانات SQLite كاملة (غير مشفّرة) - للاستخدام الداخلي فقط."""
    with _lock:
        _need()
        return _c.serialize()


def flush(force=False):
    global _dirty, _last_bak
    with _lock:
        if _c is None or not (_dirty or force):
            return
        blob = seal(_c.serialize(), _key)
        tmp = DB_PATH + ".tmp"
        with open(tmp, "wb") as f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(DB_PATH) and time.time() - _last_bak > 600:
            try:
                shutil.copyfile(DB_PATH, DB_PATH + ".bak")
                _last_bak = time.time()
            except OSError:
                pass
        os.replace(tmp, DB_PATH)
        _dirty = False


def _flusher():
    while not _stop.wait(2):
        try:
            flush()
        except Exception:
            pass


def close():
    global _c, _key
    with _lock:
        flush(force=True)
        _stop.set()
        if _c is not None:
            _c.close()
        _c = _key = None


def replace_all(data):
    """يستبدل محتوى القاعدة بالكامل ببايتات SQLite (بعد التحقق)."""
    global _c
    with _lock:
        _need()
        t = sqlite3.connect(":memory:")
        t.deserialize(data)
        if t.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("قاعدة البيانات داخل النسخة تالفة")
        t.execute("SELECT count(*) FROM users"); t.execute("SELECT count(*) FROM punches")
        keep = {k: meta_get(k) for k in ("license", "last_seen")}
        _prepare(t)
        old, _c = _c, t
        old.close()
        init()
        for k, v in keep.items():
            if v:
                meta_put(k, v)
        flush(force=True)


# ------------------------------------------------------------------ الاستعلامات
def _need():
    if _c is None:
        raise Locked("قاعدة البيانات مقفلة")


def q(sql, a=()):
    with _lock:
        _need()
        return _c.execute(sql, a).fetchall()


def one(sql, a=()):
    r = q(sql, a)
    return r[0] if r else None


def x(sql, a=()):
    with _lock:
        _need()
        cur = _c.execute(sql, a)
        _c.commit()
        _mark()
        return cur.lastrowid


@contextmanager
def tx():
    """معاملة ذرّية: with db.tx() as c: c.execute(...)"""
    with _lock:
        _need()
        try:
            yield _c
            _c.commit()
            _mark()
        except Exception:
            _c.rollback()
            raise


def insert_punches(rows):
    """INSERT OR IGNORE دفعة واحدة؛ يرجع عدد السجلات الجديدة فعلاً."""
    if not rows:
        return 0
    with tx() as c:
        before = c.total_changes
        c.executemany("INSERT OR IGNORE INTO punches(device_id,code,ts,method,state,source) VALUES(?,?,?,?,?,?)", rows)
        return c.total_changes - before


def get(key, default=""):
    r = one("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else default


def put(key, value):
    x("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


def meta_get(key, default=""):
    r = one("SELECT value FROM meta WHERE key=?", (key,))
    return r["value"] if r else default


def meta_put(key, value):
    x("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
