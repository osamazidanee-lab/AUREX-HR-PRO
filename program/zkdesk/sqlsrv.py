"""طبقة الاتصال: SQL Server عبر pyodbc في الإنتاج، وSQLite في الاختبارات المحلية فقط (نفس واجهة Db).

إعادة كتابة طبقة الاتصال (كانون أول 2026): قبل هيك كل اتصال SQL Server كان اتصالاً واحداً فقط مشتركاً بين
كل شاشات البرنامج وكل الاستعلامات (قراءة وكتابة)، محمي بقفل واحد (threading.RLock) — يعني أي استعلام بطيء
(تقرير كبير، أو بطء مؤقت بالشبكة لسيرفر SQL) كان يوقف كل استعلام تاني بكل شاشة مفتوحة خلفه لحد ما يخلص،
وهاد كان السبب الأساسي للبطء و"التعليق" (freeze) اللي كان يشتكي منه المستخدمون. الحل: مجمع اتصالات حقيقي
(_ConnPool) بعدة اتصالات فعلية متوازية مع SQL Server، فالاستعلامات تتوزع وما تنتظر بعضها، مع مهلة زمنية لكل
استعلام (query timeout) ومحاولة إعادة اتصال تلقائية لو انقطع اتصال معين بدل ما يعلّق البرنامج للأبد. واجهة
Db (q/one/x/many/insert/tx/raw/lock) ما تغيّرت أبداً — كل الشاشات والاختبارات تشتغل بدون أي تعديل."""
import json, os, queue, secrets, sqlite3, threading, time, weakref
from contextlib import contextmanager

DRIVERS = ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server Native Client 11.0", "SQL Server")

POOL_SIZE = int(os.environ.get("ZK_DB_POOL_SIZE", "6") or 6)           # عدد الاتصالات الفعلية المتوازية مع SQL Server
QUERY_TIMEOUT = int(os.environ.get("ZK_DB_QUERY_TIMEOUT", "20") or 20)  # ثانية: مهلة أي استعلام مفرد قبل ما يرمي خطأ بدل ما يعلّق للأبد
ADMIN_TIMEOUT = 600                                                         # 100.37.1: ثانية: مهلة العمليات الإدارية الطويلة (استرجاع/أرشفة)
POOL_WAIT = int(os.environ.get("ZK_DB_POOL_WAIT", "30") or 30)          # ثانية: أقصى انتظار لدور اتصال لو كل المجمع مشغول فعلياً
# 100.39.1: خيط الواجهة ما بيستنى السيرفر متل خيوط الخلفية — لو الشبكة «بلعت» الاتصال (VPN/شبكة وقعت بلا رد) كانت
# الشاشة تتجمّد ~26 ثانية (مهلة 20 + إعادة محاولة + 6 فتح اتصال). هلق: مهلة قصيرة لاستعلامات الواجهة، وانتظار قصير لدور
# اتصال، والخلفية بتضل على المهلة الطويلة (تقارير كبيرة، سحب الأجهزة...).
GUI_TIMEOUT = int(os.environ.get("ZK_DB_GUI_TIMEOUT", "12") or 12)        # ثانية: مهلة استعلام من خيط الواجهة
# 100.40.0: كانت 4 ثواني — قصيرة لاستعلام عادي بينتظر قفل من جهاز تاني (إقفال رواتب مثلاً) أو سيرفر بطيء شوي،
# فكانت تطلع «انقطع الاتصال» على الفاضي. انقطاع الشبكة الحقيقي بيكلّف هالمهلة مرة وحدة، وبعدها رد فوري لحد ما يرجع.
GUI_CONNECT_TIMEOUT = int(os.environ.get("ZK_DB_GUI_CONNECT_TIMEOUT", "4") or 4)   # فتح اتصال جديد من الواجهة
GUI_POOL_WAIT = 3                                                           # ثانية: انتظار الواجهة لدور اتصال قبل رسالة واضحة
PROBE_WAITS = (1.5, 3, 5, 8, 10)                                            # ثواني بين محاولات فحص رجوع السيرفر بالخلفية (آخرها بيتكرر)
BUSY_MSG = "السيرفر مشغول الآن بعمليات أخرى (كل اتصالات قاعدة البيانات مستعملة). انتظر قليلاً ثم حاول مرة أخرى، البيانات سليمة."


class PoolBusy(RuntimeError):
    """100.39.1: كل اتصالات المجمع مشغولة — رسالة عربية واضحة بدل خطأ خام بعد 30 ثانية تجمّد."""


_SLOW = threading.local()


def _gui():
    """خيط الواجهة بمهلة قصيرة — إلا جوّا slow(): تجهيز القاعدة وترقيتها والنقل بياخدوا وقت مشروع حتى لو من الواجهة."""
    return threading.current_thread() is threading.main_thread() and not getattr(_SLOW, "n", 0)


@contextmanager
def slow():
    """100.40.0: عمليات طويلة مقصودة (إنشاء/ترقية الجداول، النقل، الاسترجاع) بالمهلة العادية بدل 4 ثواني.
    بدونها كان البرنامج يفشل يفتح على سيرفر بطيء لأن ترقية الجداول عند الفتح بتاخد أكثر من 4 ثواني."""
    _SLOW.n = getattr(_SLOW, "n", 0) + 1
    try:
        yield
    finally:
        _SLOW.n -= 1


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
        c = pyodbc.connect(self.connstr, autocommit=False, timeout=min(CONNECT_TIMEOUT, GUI_CONNECT_TIMEOUT) if _gui() else CONNECT_TIMEOUT)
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
                can = self._made < self.size
                if can:
                    self._made += 1
            if can:                                     # 100.39.1: فتح الاتصال برّا القفل — اتصال بطيء ما بيوقف باقي الخيوط
                try:
                    return self._new_conn()
                except Exception:
                    with self._guard:
                        self._made -= 1
                    raise
        try:
            return self._q.get(timeout=GUI_POOL_WAIT if _gui() else POOL_WAIT)
        except queue.Empty:
            raise PoolBusy(BUSY_MSG)

    def _timeout_for_thread(self, c):
        """100.39.1: نفس الاتصال بياخد مهلة قصيرة لو استعمله خيط الواجهة، والمهلة العادية للخلفية."""
        try:
            want = min(self.query_timeout, GUI_TIMEOUT) if _gui() else self.query_timeout
            if getattr(c, "timeout", None) != want:
                c.timeout = want
        except Exception:
            pass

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
        self._timeout_for_thread(c)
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
BREAKER_SEC = 15                                                            # 100.21.1 (قديم): صار «الفشل السريع» لحد ما ينجح فحص الخلفية — 100.39.1
FAST_FAIL_SEC = 1.0                                                         # 100.39.1: خطأ أسرع من هيك = اتصال قديم ميت (نعيد المحاولة)؛ أبطأ = الشبكة بالعة الطلب
LINK_MSG = "انقطع الاتصال بالسيرفر (إطفاء مفاجئ أو انقطاع كهرباء أو شبكة). البيانات المحفوظة سليمة — أعد المحاولة بعد رجوع السيرفر."


def link_error(e):
    """100.18.0: هل الخطأ انقطاع اتصال (السيرفر طُفي فجأة/انقطعت الكهرباء/الشبكة)؟"""
    m = str(e)
    return any(k.lower() in m.lower() for k in LINK_ERRORS)


def _perf(kind, sql, t0):
    """100.51.0: مسجّل العمليات البطيئة — قياس رخيص؛ التسجيل بس لما تتجاوز الحد (perf.record)."""
    ms = (time.perf_counter() - t0) * 1000.0
    if ms >= 150.0:
        try:
            from . import perf
            perf.record(kind, sql, ms, gui=_gui())
        except Exception:
            pass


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
        self._down_until = 0.0                      # 100.39.1: وقت الانقطاع (0 = متصل) — صار علامة «منقطع لحد ما يرجع»
        self.lock = threading.RLock()
        self._pool = pool
        self._probe = None
        self._closed = False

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
            t0 = time.monotonic()
            try:
                r = self._q(sql, params)
                if self._down_until:
                    self._mark(True)
                return r
            except Exception as e:
                if not link_error(e):
                    raise
                self._pool.closeall()
                # 100.39.1: إعادة المحاولة بتفيد بس لما الخطأ سريع (اتصال قديم مات وسكّر — السيرفر رجع بعد إعادة تشغيل).
                # لو الخطأ أخد وقت (الشبكة بالعة الطلب لحد المهلة) فالإعادة على خيط الواجهة = تجمّد تاني بلا فايدة.
                if wait is None or (_gui() and time.monotonic() - t0 > FAST_FAIL_SEC):
                    self._mark(False)
                    raise ConnectionError(LINK_MSG) from e
                time.sleep(wait)

    def _q(self, sql, params=()):
        t0 = time.perf_counter()
        with self._conn() as conn:
            cur = conn.cursor()
            cur.execute(sql, tuple(params))
            if cur.description is None:
                _perf("q", sql, t0)
                return []
            cols = [c[0] for c in cur.description]
            out = [dict(zip(cols, r)) for r in cur.fetchall()]
        _perf("q", sql, t0)
        return out

    def one(self, sql, params=()):
        r = self.q(sql, params)
        return r[0] if r else None

    def x(self, sql, params=()):
        """الكتابة: لو الاتصال كان ميتاً قبل التنفيذ نعيد المحاولة مرة (لم يُكتب شيء بعد)؛ ولو انقطع أثناءها
        SQL Server يتراجع عن المعاملة كاملة (لا بيانات ناقصة) ويظهر الخطأ للمستخدم ليعيد الحفظ."""
        if self._pool is None:
            return self._x(sql, params)
        return self._guarded(self._x, sql, params)

    def _guarded(self, fn, *a):
        """100.39.1: كل كتابة (x/insert/many) بتمرّ على نفس بوابة «الفشل السريع» وبتعلّم الانقطاع — قبل كانت insert/many
        تتجاوزها فتتجمّد الواجهة 6 ثواني مع كل حفظ والسيرفر منقطع."""
        self._gate()
        try:
            r = fn(*a)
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
        t0 = time.perf_counter()
        with self._conn() as conn:
            cur = conn.cursor()
            cur.execute(sql, tuple(params))
            n = cur.rowcount
            conn.commit()
            _sig(sql=sql)
        _perf("x", sql, t0)
        return n

    def many(self, sql, rows):
        """تنفيذ مجموعة صفوف دفعة واحدة (ذرّي)."""
        rows = [tuple(r) for r in rows]
        if not rows:
            return 0
        if self._pool is None:
            return self._many(sql, rows)
        return self._guarded(self._many, sql, rows)

    def _many(self, sql, rows):
        t0 = time.perf_counter()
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
        _perf("many", sql, t0)
        return len(rows)

    def insert(self, table, data):
        if self._pool is None:
            return self._insert(table, data)
        return self._guarded(self._insert, table, data)

    def _insert(self, table, data):
        cols = list(data)
        marks = ",".join("?" * len(cols))
        sql = "INSERT INTO %s(%s) VALUES(%s)" % (table, ",".join(cols), marks)
        t0 = time.perf_counter()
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
        _perf("insert", sql, t0)
        return new_id

    def ensure_raw(self):
        """100.37.1: الاتصال الإداري (self.raw) ما كان يتجدّد أبداً بعد انقطاع السيرفر — المجمع بيتعافى لحاله لكن
        الاسترجاع والأرشفة والجدول الذكي ظلّوا يفشلوا لحد إعادة تشغيل البرنامج. فحص خفيف قبل كل عملية إدارية
        ولو الاتصال ميت بنفتح واحد جديد (SQLite: ولا إشي)."""
        if self._pool is None:
            return self.raw
        gui = _gui()
        with self.lock:
            try:
                if gui:                             # 100.39.1: فحص الاتصال الإداري من الواجهة بمهلة قصيرة
                    self.raw.timeout = min(QUERY_TIMEOUT, GUI_TIMEOUT)
                cur = self.raw.cursor(); cur.execute("SELECT 1"); cur.fetchall()
                return self.raw
            except Exception:
                pass
            finally:
                try:
                    if gui:
                        self.raw.timeout = QUERY_TIMEOUT
                except Exception:
                    pass
            try:
                self.raw.close()
            except Exception:
                pass
            import pyodbc
            self.raw = pyodbc.connect(self._pool.connstr, autocommit=False, timeout=min(15, GUI_CONNECT_TIMEOUT) if gui else 15)
            try:
                self.raw.timeout = QUERY_TIMEOUT
            except Exception:
                pass
            return self.raw

    @contextmanager
    def admin(self, seconds=ADMIN_TIMEOUT):
        """100.37.1: عملية إدارية طويلة (استرجاع نسخة/أرشفة ملايين البصمات) على الاتصال الإداري بمهلة أطول من
        20 ثانية — كانت تنقطع بالمنتصف وتتراجع على القواعد الكبيرة."""
        with slow(), self.lock:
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
        if self._pool is not None:
            self._gate()                            # 100.39.1: كانت 35 ثانية تجمّد على الواجهة والسيرفر منقطع
        with self.lock:
            try:
                self.ensure_raw()
            except Exception as e:
                if self._pool is not None and link_error(e):
                    self._mark(False)
                    raise ConnectionError(LINK_MSG) from e
                raise
            gui = self._pool is not None and _gui()
            try:
                if gui:
                    self.raw.timeout = min(QUERY_TIMEOUT, GUI_TIMEOUT)
            except Exception:
                gui = False
            try:
                yield self
                self.raw.commit()
            except Exception:
                try:
                    self.raw.rollback()
                except Exception:
                    pass
                raise
            finally:
                if gui:
                    try:
                        self.raw.timeout = QUERY_TIMEOUT
                    except Exception:
                        pass

    # -------- 100.21.1: منع تعليق الواجهة عند انقطاع السيرفر
    def _gate(self):
        """واجهة البرنامج (الخيط الرئيسي) لا تنتظر سيرفراً منقطعاً: بعد أول انقطاع ترفض فوراً، بينما فحص بالخلفية
        (وأي استعلام من خيط تاني) يضل يحاول، وأول نجاح يرجّع كل شيء — فلا تجمّد للشاشة أبداً.
        100.39.1: قبل كانت النافذة 15 ثانية ثابتة — بعدها الواجهة ترجع تدفع 12 ثانية تجمّد والسيرفر لسا منقطع."""
        if self._down_until and _gui():
            self._ensure_probe()
            raise ConnectionError(LINK_MSG)

    def _mark(self, ok):
        if ok:
            self._down_until = 0.0
            return
        if not self._down_until:
            self._down_until = time.time()
        self._ensure_probe()

    @property
    def link_down(self):
        return bool(self._down_until)

    def _ensure_probe(self):
        """100.39.1: خيط واحد بالخلفية يفحص رجوع السيرفر (SELECT 1 بمهلة الخلفية) بفواصل متزايدة لحد ما ينجح."""
        if self._pool is None or self._closed:
            return
        p = self._probe
        if p is not None and p.is_alive():
            return
        ref = weakref.ref(self)
        p = threading.Thread(target=_probe_loop, args=(ref,), name="db-link-probe", daemon=True)
        self._probe = p
        p.start()

    def probe_once(self):
        """محاولة واحدة: True لو السيرفر رد (وبترجّع الواجهة للعمل)."""
        try:
            self._q("SELECT 1")
        except Exception:
            try:
                self._pool.closeall()
            except Exception:
                pass
            return False
        self._mark(True)
        return True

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
        self._closed = True
        try:
            self.raw.close()
        except Exception:
            pass
        if self._pool is not None:
            self._pool.closeall()


def _probe_loop(ref):
    """خيط فحص رجوع السيرفر (100.39.1): ما بيمسك مرجعاً قوياً لـ Db بين المحاولات، فبيوقف لحاله لو انسكّرت القاعدة."""
    i = 0
    while True:
        time.sleep(PROBE_WAITS[min(i, len(PROBE_WAITS) - 1)])
        i += 1
        db = ref()
        if db is None or db._closed or not db._down_until:
            return
        try:
            if db.probe_once():
                return
        except Exception:
            pass
        del db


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
