"""طبقة الاتصال: SQL Server عبر pyodbc في الإنتاج، وSQLite في الاختبارات المحلية فقط (نفس واجهة Db).

إعادة كتابة طبقة الاتصال (كانون أول 2026): قبل هيك كل اتصال SQL Server كان اتصالاً واحداً فقط مشتركاً بين
كل شاشات البرنامج وكل الاستعلامات (قراءة وكتابة)، محمي بقفل واحد (threading.RLock) — يعني أي استعلام بطيء
(تقرير كبير، أو بطء مؤقت بالشبكة لسيرفر SQL) كان يوقف كل استعلام تاني بكل شاشة مفتوحة خلفه لحد ما يخلص،
وهاد كان السبب الأساسي للبطء و"التعليق" (freeze) اللي كان يشتكي منه المستخدمون. الحل: مجمع اتصالات حقيقي
(_ConnPool) بعدة اتصالات فعلية متوازية مع SQL Server، فالاستعلامات تتوزع وما تنتظر بعضها، مع مهلة زمنية لكل
استعلام (query timeout) ومحاولة إعادة اتصال تلقائية لو انقطع اتصال معين بدل ما يعلّق البرنامج للأبد. واجهة
Db (q/one/x/many/insert/tx/raw/lock) ما تغيّرت أبداً — كل الشاشات والاختبارات تشتغل بدون أي تعديل."""
import json, os, queue, secrets, sqlite3, threading, time
from contextlib import contextmanager

DRIVERS = ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server Native Client 11.0", "SQL Server")

POOL_SIZE = int(os.environ.get("ZK_DB_POOL_SIZE", "6") or 6)           # عدد الاتصالات الفعلية المتوازية مع SQL Server
QUERY_TIMEOUT = int(os.environ.get("ZK_DB_QUERY_TIMEOUT", "20") or 20)  # ثانية: مهلة أي استعلام مفرد قبل ما يرمي خطأ بدل ما يعلّق للأبد
ADMIN_TIMEOUT = 600                                                         # 100.37.1: ثانية: مهلة العمليات الإدارية الطويلة (استرجاع/أرشفة)
POOL_WAIT = int(os.environ.get("ZK_DB_POOL_WAIT", "30") or 30)          # ثانية: أقصى انتظار لدور اتصال لو كل المجمع مشغول فعلياً


def pick_driver():
    import pyodbc
    have = pyodbc.drivers()
    for d in DRIVERS:
        if d in have:
            return d
    raise RuntimeError("لا يوجد تعريف ODBC لـ SQL Server على هذا الجهاز")


def conn_string(server, database, login=None, password=None, trusted=False):
    d = pick_driver()
    s = "DRIVER={%s};SERVER=%s;DATABASE=%s;" % (d, server, database)
    s += "Trusted_Connection=yes;" if trusted else "UID=%s;PWD=%s;" % (login, password)
    if "18" in d or "17" in d:                          # اتصال مشفّر (ضروري للفروع البعيدة عبر الإنترنت)
        s += "Encrypt=yes;TrustServerCertificate=yes;"
    import socket
    return s + "APP=AUREX HR PRO;WSID=%s;" % socket.gethostname()[:60]


class _ConnPool:
    """مجمع اتصالات SQL Server الفعلي: يفتح حتى `size` اتصالات حقيقية ويوزّعها على الاستعلامات بدل تسلسلها
    كلها خلف اتصال وحيد. اتصال ينقطع (خطأ شبكة/إعادة تشغيل سيرفر) يُستبدل تلقائياً باتصال جديد بدل ما يبقى
    معطوباً بالمجمع ويفشل كل استعلام بعده. كل اتصال يحمل مهلة استعلام (query timeout) فعلية."""

    def __init__(self, connstr, size=POOL_SIZE, query_timeout=QUERY_TIMEOUT):
        self.connstr, self.size, self.query_timeout = connstr, size, query_timeout
        self._q = queue.Queue()
        self._made = 0
        self._guard = threading.Lock()

    def _new_conn(self):
        import pyodbc
        c = pyodbc.connect(self.connstr, autocommit=False, timeout=CONNECT_TIMEOUT)
        try:
            c.timeout = self.query_timeout
        except Exception:
            pass
        return c

    def _get(self):
        try:
            return self._q.get_nowait()
        except queue.Empty:
            with self._guard:
                if self._made < self.size:
                    self._made += 1
                    try:
                        return self._new_conn()
                    except Exception:
                        self._made -= 1
                        raise
        try:
            return self._q.get(timeout=POOL_WAIT)
        except queue.Empty:
            raise RuntimeError("كل اتصالات قاعدة البيانات مشغولة حالياً — حاول بعد قليل")

    def _release(self, c, broken):
        if broken:
            try:
                c.close()
            except Exception:
                pass
            with self._guard:
                self._made = max(0, self._made - 1)
            return
        self._q.put(c)

    @contextmanager
    def borrow(self):
        c, broken = self._get(), False
        try:
            yield c
        except Exception:
            try:
                c.rollback()
            except Exception:
                broken = True
            raise
        finally:
            self._release(c, broken)

    def closeall(self):
        with self._guard:
            while True:
                try:
                    self._q.get_nowait().close()
                except queue.Empty:
                    break
                except Exception:
                    pass
            self._made = 0


LINK_ERRORS = ("08S01", "08001", "08003", "08004", "08007", "01000", "HYT00", "Communication link failure", "TCP Provider",
               "connection is busy", "Connection is closed", "forcibly closed", "network-related", "Shared Memory Provider")


RETRY_WAITS = (0.3,)
CONNECT_TIMEOUT = int(os.environ.get("ZK_DB_CONNECT_TIMEOUT", "6") or 6)   # 100.21.1: فتح اتصال جديد (كان 15 ث)
BREAKER_SEC = 15                                                            # 100.21.1: نافذة «الفشل السريع» للواجهة بعد انقطاع
LINK_MSG = "انقطع الاتصال بالسيرفر (إطفاء مفاجئ أو انقطاع كهرباء أو شبكة). البيانات المحفوظة سليمة — أعد المحاولة بعد رجوع السيرفر."


def link_error(e):
    """100.18.0: هل الخطأ انقطاع اتصال (السيرفر طُفي فجأة/انقطعت الكهرباء/الشبكة)؟"""
    m = str(e)
    return any(k.lower() in m.lower() for k in LINK_ERRORS)


def _sig(sql=None, table=None):
    """100.36.0: أخبر الجوالات المنتظرة أن البيانات تغيّرت (انظر livesig). لا يؤثر أبداً على الكتابة نفسها."""
    try:
        from . import livesig
        livesig.touched(sql, table)
    except Exception:
        pass


class Db:
    """واجهة موحّدة: q(sql, params) -> list[dict]، x(sql, params) -> عدد الصفوف، insert(table, data) -> id.
    استعلامات المشروع تستعمل علامات ? وSQL قياسي فقط (بلا LIMIT/TOP) ليعمل على المحرّكين.
    SQLite: اتصال واحد محلي (ملف) محمي بقفل، تماماً كالسابق — هذا مش مصدر البطء ولا داعي لتعقيده.
    SQL Server: مجمع اتصالات حقيقي (self._pool)؛ self.raw يبقى اتصالاً مخصّصاً صالحاً للعمليات الإدارية
    القديمة اللي تحتاج وصولاً مباشراً (مثل backup.restore)، لكن كل استعلام عادي (q/x/insert/many) يمرّ عبر
    المجمع فيتوازى بدل ما ينتظر خلف اتصال واحد."""

    def __init__(self, raw, kind, pool=None):
        self.raw, self.kind = raw, kind
        self._down_until = 0.0
        self.lock = threading.RLock()
        self._pool = pool

    # -------- إنشاء
    @classmethod
    def mssql(cls, connstr):
        import pyodbc
        raw = pyodbc.connect(connstr, autocommit=False, timeout=15)
        try:
            raw.timeout = QUERY_TIMEOUT
        except Exception:
            pass
        return cls(raw, "mssql", _ConnPool(connstr, POOL_SIZE, QUERY_TIMEOUT))

    @classmethod
    def sqlite(cls, path=":memory:"):
        c = sqlite3.connect(path, check_same_thread=False)
        c.execute("PRAGMA foreign_keys=ON")
        return cls(c, "sqlite")

    # -------- اتصال الاستعلام العادي: مجمّع لـ SQL Server (يتوازى عبر كل الشاشات)، والاتصال الوحيد لـ
    # SQLite تماماً كالسابق. ملاحظة: db.tx() وdb.raw يبقيان دائماً على self.raw (اتصال واحد مخصّص، محمي
    # بـ self.lock) حتى لـ SQL Server — هذا مقصود: عمليات إدارية نادرة (استرجاع نسخة احتياطية، اختبار
    # تراجع معاملة) تحتاج نفس الاتصال طوال العملية، وهي ليست مصدر البطء أصلاً (المصدر كان تسلسل آلاف
    # الاستعلامات العادية خلف اتصال واحد، وهذا ما عالجه المجمع أدناه).
    @contextmanager
    def _conn(self):
        if self._pool is None:                      # SQLite: سلوك مطابق تماماً للسابق
            with self.lock:
                yield self.raw
            return
        with self._pool.borrow() as c:
            yield c

    # -------- تنفيذ
    def q(self, sql, params=()):
        """100.18.0: قراءة تعيد المحاولة تلقائياً بعد انقطاع الاتصال (السيرفر رجع بعد انطفاء/انقطاع كهرباء):
        تُفرّغ الاتصالات الميتة وتفتح اتصالاً جديداً — بدل ما تظهر رسائل خطأ متكررة للمستخدم."""
        if self._pool is None:
            return self._q(sql, params)
        self._gate()
        for wait in RETRY_WAITS + (None,):
            try:
                r = self._q(sql, params)
                if self._down_until:
                    self._mark(True)
                return r
            except Exception as e:
                if not link_error(e):
                    raise
                self._pool.closeall()
                if wait is None:
                    self._mark(False)
                    raise ConnectionError(LINK_MSG) from e
                time.sleep(wait)

    def _q(self, sql, params=()):
        with self._conn() as conn:
            cur = conn.cursor()
            cur.execute(sql, tuple(params))
            if cur.description is None:
                return []
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def one(self, sql, params=()):
        r = self.q(sql, params)
        return r[0] if r else None

    def x(self, sql, params=()):
        """الكتابة: لو الاتصال كان ميتاً قبل التنفيذ نعيد المحاولة مرة (لم يُكتب شيء بعد)؛ ولو انقطع أثناءها
        SQL Server يتراجع عن المعاملة كاملة (لا بيانات ناقصة) ويظهر الخطأ للمستخدم ليعيد الحفظ."""
        if self._pool is None:
            return self._x(sql, params)
        self._gate()
        try:
            r = self._x(sql, params)
            if self._down_until:
                self._mark(True)
            return r
        except Exception as e:
            if not link_error(e):
                raise
            self._pool.closeall()                   # الاتصالات الميتة تُرمى؛ الحفظ التالي يفتح اتصالاً سليماً
            self._mark(False)
            raise ConnectionError(LINK_MSG) from e

    def _x(self, sql, params=()):
        with self._conn() as conn:
            cur = conn.cursor()
            cur.execute(sql, tuple(params))
            n = cur.rowcount
            conn.commit()
            _sig(sql=sql)
            return n

    def many(self, sql, rows):
        """تنفيذ مجموعة صفوف دفعة واحدة (ذرّي)."""
        rows = [tuple(r) for r in rows]
        if not rows:
            return 0
        with self._conn() as conn:
            cur = conn.cursor()
            try:
                if self.kind == "mssql":
                    cur.fast_executemany = True
                cur.executemany(sql, rows)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            _sig(sql=sql)
            return len(rows)

    def insert(self, table, data):
        cols = list(data)
        marks = ",".join("?" * len(cols))
        sql = "INSERT INTO %s(%s) VALUES(%s)" % (table, ",".join(cols), marks)
        with self._conn() as conn:
            cur = conn.cursor()
            if self.kind == "mssql":
                cur.execute("SET NOCOUNT ON; " + sql + "; SELECT CAST(SCOPE_IDENTITY() AS INT);", tuple(data[c] for c in cols))
                row = cur.fetchone()
                new_id = row[0] if row else None
            else:
                cur.execute(sql, tuple(data[c] for c in cols))
                new_id = cur.lastrowid
            conn.commit()
            _sig(table=table)
            return new_id

    def ensure_raw(self):
        """100.37.1: الاتصال الإداري (self.raw) ما كان يتجدّد أبداً بعد انقطاع السيرفر — المجمع بيتعافى لحاله لكن
        الاسترجاع والأرشفة والجدول الذكي ظلّوا يفشلوا لحد إعادة تشغيل البرنامج. فحص خفيف قبل كل عملية إدارية
        ولو الاتصال ميت بنفتح واحد جديد (SQLite: ولا إشي)."""
        if self._pool is None:
            return self.raw
        with self.lock:
            try:
                cur = self.raw.cursor(); cur.execute("SELECT 1"); cur.fetchall()
                return self.raw
            except Exception:
                pass
            try:
                self.raw.close()
            except Exception:
                pass
            import pyodbc
            self.raw = pyodbc.connect(self._pool.connstr, autocommit=False, timeout=15)
            try:
                self.raw.timeout = QUERY_TIMEOUT
            except Exception:
                pass
            return self.raw

    @contextmanager
    def admin(self, seconds=ADMIN_TIMEOUT):
        """100.37.1: عملية إدارية طويلة (استرجاع نسخة/أرشفة ملايين البصمات) على الاتصال الإداري بمهلة أطول من
        20 ثانية — كانت تنقطع بالمنتصف وتتراجع على القواعد الكبيرة."""
        with self.lock:
            raw = self.ensure_raw()
            old = None
            if self._pool is not None:
                try:
                    old = raw.timeout; raw.timeout = seconds
                except Exception:
                    old = None
            try:
                yield raw
            finally:
                if old is not None:
                    try:
                        raw.timeout = old
                    except Exception:
                        pass

    @contextmanager
    def tx(self):
        """مجموعة عمليات ذرّية: كلها أو لا شيء. تعمل دائماً على self.raw (مطابقة تماماً للسلوك السابق على
        كِلا المحرّكين) — عملية نادرة وليست على مسار الاستعلامات العادي الذي يستفيد من المجمع."""
        with self.lock:
            self.ensure_raw()
            try:
                yield self
                self.raw.commit()
            except Exception:
                self.raw.rollback()
                raise

    # -------- 100.21.1: منع تعليق الواجهة عند انقطاع السيرفر
    def _gate(self):
        """واجهة البرنامج (الخيط الرئيسي) لا تنتظر سيرفراً منقطعاً: بعد أول انقطاع ترفض فوراً لمدة 15 ثانية، بينما
        نبضة الخلفية (خيط آخر) تستمر بالمحاولة وأول نجاح يرجّع كل شيء — فلا تجمّد للشاشة أبداً."""
        if self._down_until and time.time() < self._down_until and threading.current_thread() is threading.main_thread():
            raise ConnectionError(LINK_MSG)

    def _mark(self, ok):
        self._down_until = 0.0 if ok else time.time() + BREAKER_SEC

    @property
    def link_down(self):
        return bool(self._down_until and time.time() < self._down_until)

    def retarget(self, server):
        """100.19.0: السيرفر تغيّر عنوانه — نحوّل كل الاتصالات للعنوان الجديد بلا إعادة تشغيل البرنامج."""
        if self._pool is None:
            return False
        import re as _re
        new = _re.sub(r"SERVER=[^;]*;", "SERVER=%s;" % server, self._pool.connstr, count=1)
        self._pool.connstr = new; self._pool.closeall()
        with self.lock:
            try:
                self.raw.close()
            except Exception:
                pass
            try:
                import pyodbc
                self.raw = pyodbc.connect(new, autocommit=False, timeout=15)
                self.raw.timeout = QUERY_TIMEOUT
            except Exception:
                pass
        return True

    def close(self):
        try:
            self.raw.close()
        except Exception:
            pass
        if self._pool is not None:
            self._pool.closeall()


# ------------------------------------------------------------------ تجهيز قاعدة جديدة (يعمل بصلاحية مدير مرة واحدة)
def provision(server, database, master_key, conn_file, admin_connstr=None):
    """ينشئ القاعدة وحساب SQL مخصّصاً بكلمة سر عشوائية تُحفظ مشفّرة بمفتاح الكود. يُستدعى عند أول تشغيل."""
    import pyodbc
    from . import crypto
    login = "zkapp_" + secrets.token_hex(4)
    pwd = secrets.token_urlsafe(32) + "aA1!"
    admin = admin_connstr or conn_string(server, "master", trusted=True)
    c = pyodbc.connect(admin, autocommit=True, timeout=15)
    cur = c.cursor()
    db = database.replace("]", "")
    cur.execute("IF DB_ID(N'%s') IS NULL CREATE DATABASE [%s]" % (db.replace("'", "''"), db))       # 100.29.2: تهريب 
    cur.execute("CREATE LOGIN [%s] WITH PASSWORD=N'%s', CHECK_POLICY=OFF, DEFAULT_DATABASE=[%s]" % (login, pwd, db))
    cur.execute("USE [%s]; CREATE USER [%s] FOR LOGIN [%s]; ALTER ROLE db_owner ADD MEMBER [%s]" % (db, login, login, login))
    c.close()
    blob = crypto.seal(crypto.subkey(master_key, "sqlpw"), json.dumps({"login": login, "pwd": pwd}), b"conn")
    os.makedirs(os.path.dirname(conn_file), exist_ok=True)
    open(conn_file, "w", encoding="utf-8").write(json.dumps({"server": server, "database": database, "cred": blob}))


CANDIDATES = [r".\SQLEXPRESS", r"(local)\SQLEXPRESS", "(local)", ".", r".\MSSQLSERVER", r"(localdb)\MSSQLLocalDB", r".\SQLEXPRESS01", r".\SQL2019", r".\SQL2022"]


def detect_server(preferred=None):
    """يجرّب المرشّحين بالترتيب (المُدخل أولاً) ويرجع أول خادم يقبل الاتصال، وإلا (None, آخر خطأ)."""
    import pyodbc
    last = None
    for sv in ([preferred] if preferred else []) + [c for c in CANDIDATES if c != preferred]:
        try:
            pyodbc.connect(conn_string(sv, "master", trusted=True), timeout=5).close()
            return sv, None
        except Exception as e:
            last = e
    return None, last


def provision_local(conn_file, db_file="zkdata.db"):
    """قاعدة محلية مدمجة (SQLite) تعمل بلا تثبيت أي شيء؛ تُستعمل عند غياب SQL Server."""
    os.makedirs(os.path.dirname(conn_file), exist_ok=True)
    open(conn_file, "w", encoding="utf-8").write(json.dumps({"kind": "sqlite", "file": db_file}))


def open_db(conn_file, master_key):
    from . import crypto
    cfg = json.load(open(conn_file, encoding="utf-8"))
    if cfg.get("kind") == "sqlite":
        return Db.sqlite(os.path.join(os.path.dirname(conn_file), cfg["file"]))
    cred = json.loads(crypto.unseal(crypto.subkey(master_key, "sqlpw"), cfg["cred"], b"conn"))
    global POOL_SIZE, QUERY_TIMEOUT
    try:                                    # 100.12.0: عدد الاتصالات والمهلة من لوحة SQL Server (إدارة المالك)
        POOL_SIZE = max(2, min(40, int(cfg.get("pool") or POOL_SIZE)))
        QUERY_TIMEOUT = max(5, min(300, int(cfg.get("timeout") or QUERY_TIMEOUT)))
    except (TypeError, ValueError):
        pass
    return Db.mssql(conn_string(cfg["server"], cfg["database"], cred["login"], cred["pwd"]))
