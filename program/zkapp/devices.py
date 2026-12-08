"""التعامل مع أجهزة ZKTeco: التقاط مباشر (live) + جمع الدفعات + فحص الاتصال + ضبط الوقت."""
import re, socket, threading, time
from contextlib import contextmanager
from datetime import datetime
from . import db
from .config import TS_FMT

_AR = re.compile("[\u0600-\u06FF]")

try:
    from zk import ZK
except ImportError:      # يسمح بتشغيل الواجهة حتى لو المكتبة غير موجودة
    ZK = None

LOCKS, PAUSE, STOPS, THREADS, STATE = {}, {}, {}, {}, {}
_g = threading.Lock()
_stop_all = threading.Event()


def _ensure(did):
    with _g:
        LOCKS.setdefault(did, threading.Lock())
        PAUSE.setdefault(did, threading.Event())


def _state(did, state, msg=""):
    STATE[did] = {"state": state, "msg": msg, "ts": datetime.now().strftime("%H:%M:%S")}


def _dev(did):
    d = db.one("SELECT * FROM devices WHERE id=?", (did,))
    if not d:
        raise RuntimeError("الجهاز غير موجود")
    return d


def connect(d, timeout=8):
    if ZK is None:
        raise RuntimeError("مكتبة pyzk غير مثبتة")
    return ZK(d["ip"], port=int(d["port"]), timeout=timeout, password=int(d["password"] or 0),
              force_udp=False, ommit_ping=True).connect()


def _safe_disconnect(c):
    try:
        if c:
            c.disconnect()
    except Exception:
        pass


@contextmanager
def exclusive(did, timeout=20):
    """يوقف الالتقاط المباشر مؤقتاً لأن معظم الأجهزة تقبل اتصالاً واحداً فقط."""
    _ensure(did)
    PAUSE[did].set()
    got = LOCKS[did].acquire(timeout=timeout)
    try:
        if not got:
            raise RuntimeError("الجهاز مشغول حالياً، أعد المحاولة بعد لحظات")
        yield
    finally:
        if got:
            LOCKS[did].release()
        PAUSE[did].clear()


def _room():
    """عدد الموظفين الجدد المسموح بهم حسب الترخيص (None = بلا حد)."""
    from . import license as lic
    mx = lic.limits()[0]
    if not mx:
        return None
    return max(0, mx - db.one("SELECT COUNT(*) c FROM employees")["c"])


def store(did, atts, source):
    rows, codes = [], set()
    for a in atts:
        if not getattr(a, "timestamp", None):
            continue
        code = str(a.user_id)
        codes.add(code)
        rows.append((did, code, a.timestamp.strftime(TS_FMT), int(a.status or 0), int(a.punch or 0), source))
    if codes:
        room = _room()
        with db.tx() as c:
            known = {r["code"] for r in c.execute("SELECT code FROM employees")}
            new = sorted(codes - known)
            if room is not None:
                new = new[:room]
            c.executemany("INSERT OR IGNORE INTO employees(code) VALUES(?)", [(k,) for k in new])
        if room is not None:   # لا نحفظ بصمات لموظفين خارج حد الترخيص
            rows = [r for r in rows if r[1] in known or r[1] in new]
    return db.insert_punches(rows)


def upsert_users(users, overwrite=False):
    """يدمج مستخدمي الجهاز في جدول الموظفين: الاسم يُوزَّع تلقائياً عربي/إنجليزي حسب الحروف.
    overwrite=False: لا يغيّر أي اسم أو رقم بطاقة موجود مسبقاً في البرنامج."""
    new = upd = 0
    room = _room()
    upsert_users.skipped = 0
    with db.tx() as c:
        for u in users:
            code = str(u.user_id).strip()
            if not code:
                continue
            nm = (u.name or "").strip()
            col = "name_ar" if _AR.search(nm) else "name_en"
            card = str(u.card) if getattr(u, "card", 0) else ""
            row = c.execute("SELECT * FROM employees WHERE code=?", (code,)).fetchone()
            if row is None:
                if room is not None and new >= room:
                    upsert_users.skipped += 1
                    continue
                c.execute("INSERT INTO employees(code,%s,card_no,device_privilege,device_uid) VALUES(?,?,?,?,?)" % col,
                          (code, nm, card, int(u.privilege or 0), int(u.uid or 0)))
                new += 1
                continue
            sets, vals = ["device_uid=?", "device_privilege=?"], [int(u.uid or 0), int(u.privilege or 0)]
            if nm and (overwrite or not row[col]):
                sets.append(col + "=?"); vals.append(nm)
            if card and (overwrite or not row["card_no"]):
                sets.append("card_no=?"); vals.append(card)
            c.execute("UPDATE employees SET %s WHERE code=?" % ",".join(sets), vals + [code])
            upd += 1
    return new, upd


# ------------------------------------------------------------------ جمع البيانات
def collect(did):
    d = _dev(did)
    t0 = time.time()
    with exclusive(did):
        conn = None
        try:
            conn = connect(d)
            users = conn.get_users() or []
            atts = conn.get_attendance() or []
            try:
                serial = conn.get_serialnumber() or ""
            except Exception:
                serial = d["serial"]
        finally:
            _safe_disconnect(conn)
    new = store(did, atts, "sync")
    upsert_users(users)
    db.x("UPDATE devices SET last_sync=?, serial=? WHERE id=?", (datetime.now().strftime(TS_FMT), serial, did))
    _state(did, "connected" if d["live"] else "idle", "آخر جمع: %d سجل جديد" % new)
    return {"new": new, "total": len(atts), "users": len(users), "seconds": round(time.time() - t0, 1)}


# ------------------------------------------------------------------ فحص الاتصال
def test_connection(did):
    d = _dev(did)
    steps = []

    def add(name, ok, msg, ms=None):
        steps.append({"name": name, "ok": ok, "msg": msg, "ms": ms})
        return ok

    t = time.time()
    try:
        socket.create_connection((d["ip"], int(d["port"])), timeout=4).close()
        add("الوصول إلى الشبكة", True, "المنفذ %s على %s مفتوح" % (d["port"], d["ip"]), int((time.time() - t) * 1000))
    except Exception as e:
        add("الوصول إلى الشبكة", False, "لا يمكن الوصول إلى %s:%s (%s). تحقق من الـ IP والكابل وأن الجهاز على نفس الشبكة."
            % (d["ip"], d["port"], e.__class__.__name__))
        return steps
    try:
        with exclusive(did):
            conn = None
            try:
                t = time.time()
                try:
                    conn = connect(d)
                except Exception as e:
                    hint = " (غالباً كلمة سر الاتصال خاطئة)" if "uth" in str(e) else ""
                    add("الاتصال بالجهاز", False, "فشل: %s%s" % (e, hint))
                    return steps
                add("الاتصال بالجهاز", True, "تم الاتصال بنجاح", int((time.time() - t) * 1000))
                info = []
                for label, fn in (("الاسم", "get_device_name"), ("السيريال", "get_serialnumber"), ("الفيرموير", "get_firmware_version")):
                    try:
                        info.append("%s: %s" % (label, getattr(conn, fn)()))
                    except Exception:
                        pass
                add("معلومات الجهاز", bool(info), " | ".join(info) or "تعذّرت قراءة المعلومات")
                try:
                    dt = conn.get_time()
                    diff = int(abs((datetime.now() - dt).total_seconds()))
                    add("ساعة الجهاز", diff < 120, "وقت الجهاز %s (فرق %d ثانية عن الكمبيوتر)%s"
                        % (dt.strftime(TS_FMT), diff, "" if diff < 120 else " — اضغط «ضبط الوقت»"))
                except Exception as e:
                    add("ساعة الجهاز", False, "تعذّرت قراءة الوقت: %s" % e)
                try:
                    conn.read_sizes()
                    add("البيانات المخزنة", True, "المستخدمون: %s | البصمات: %s | سجلات الحضور: %s"
                        % (getattr(conn, "users", "?"), getattr(conn, "fingers", "?"), getattr(conn, "records", "?")))
                except Exception as e:
                    add("البيانات المخزنة", False, str(e))
            finally:
                _safe_disconnect(conn)
    except Exception as e:
        add("الاتصال بالجهاز", False, str(e))
    return steps


def pull_users(did, overwrite=False):
    """سحب مستخدمي الجهاز (الأرقام والأسماء والبطاقات) إلى البرنامج."""
    d = _dev(did)
    with exclusive(did):
        conn = None
        try:
            conn = connect(d)
            users = conn.get_users() or []
        finally:
            _safe_disconnect(conn)
    new, upd = upsert_users(users, overwrite)
    return {"total": len(users), "new": new, "updated": upd, "skipped": getattr(upsert_users, "skipped", 0)}


def push_users(did, codes=None):
    """إرسال موظفي البرنامج إلى الجهاز (رقم المستخدم + الاسم + البطاقة + الصلاحية).
    البصمات نفسها (إصبع/كف) تُسجَّل على الجهاز مباشرة ولا يمكن إنشاؤها من البرنامج.
    كثير من الأجهزة لا تعرض العربية، لذلك يُفضَّل الاسم الإنجليزي إن وُجد."""
    d = _dev(did)
    sql = "SELECT * FROM v_emp WHERE active=1"
    emps = [e for e in db.q(sql) if not codes or e["code"] in codes]
    sent, skipped = 0, []
    with exclusive(did):
        conn = None
        try:
            conn = connect(d)
            for e in emps:
                uid = int(e["device_uid"] or 0) or (int(e["code"]) if e["code"].isdigit() else 0)
                if not (0 < uid <= 65535):
                    skipped.append(e["code"])
                    continue
                name = (e["name_en"] or e["name_ar"] or e["code"])[:24]
                card = int(e["card_no"]) if str(e["card_no"]).isdigit() else 0
                conn.set_user(uid=uid, name=name, privilege=int(e["device_privilege"] or 0), password="",
                              group_id="", user_id=e["code"], card=card)
                sent += 1
        finally:
            _safe_disconnect(conn)
    return {"sent": sent, "skipped": skipped}


def set_time(did):
    d = _dev(did)
    with exclusive(did):
        conn = None
        try:
            conn = connect(d)
            conn.set_time(datetime.now())
        finally:
            _safe_disconnect(conn)


# ------------------------------------------------------------------ الالتقاط المباشر
def _live(did, stop):
    wait = 3
    while not stop.is_set() and not _stop_all.is_set():
        d = db.one("SELECT * FROM devices WHERE id=?", (did,))
        if not d or not d["enabled"] or not d["live"]:
            _state(did, "idle", "الالتقاط المباشر متوقف")
            break
        if PAUSE[did].is_set():
            stop.wait(1)
            continue
        err = False
        with LOCKS[did]:
            conn = None
            try:
                _state(did, "connecting", "جاري الاتصال...")
                conn = connect(d)
                _state(did, "connected", "متصل - ينتظر البصمات")
                wait = 3
                for att in conn.live_capture(new_timeout=3):
                    if stop.is_set() or _stop_all.is_set() or PAUSE[did].is_set():
                        conn.end_live_capture = True
                    if att is None:
                        continue
                    if store(did, [att], "live"):
                        _state(did, "connected", "آخر بصمة: %s" % att.timestamp.strftime("%H:%M:%S"))
            except Exception as e:
                err = True
                _state(did, "error", str(e)[:160])
            finally:
                _safe_disconnect(conn)
        stop.wait(wait if err else 1)
        if err:
            wait = min(wait * 2, 60)


def reconcile():
    """يشغّل/يوقف خيوط الالتقاط المباشر حسب جدول الأجهزة."""
    want = {r["id"] for r in db.q("SELECT id FROM devices WHERE enabled=1 AND live=1")}
    for did in want:
        _ensure(did)
        t = THREADS.get(did)
        if not t or not t.is_alive():
            ev = threading.Event()
            STOPS[did] = ev
            t = threading.Thread(target=_live, args=(did, ev), daemon=True, name="live-%d" % did)
            THREADS[did] = t
            t.start()
    for did in list(THREADS):
        if did not in want and did in STOPS:
            STOPS[did].set()
            THREADS.pop(did, None)
            if did not in {r["id"] for r in db.q("SELECT id FROM devices")}:
                STATE.pop(did, None)


def _scheduler():
    last = {}
    while not _stop_all.is_set():
        try:
            reconcile()
            mins = max(5, int(db.get("auto_sync_min", "60") or 60))
            for r in db.q("SELECT id FROM devices WHERE enabled=1"):
                if time.time() - last.get(r["id"], time.time()) >= mins * 60:
                    last[r["id"]] = time.time()
                    try:
                        collect(r["id"])
                    except Exception as e:
                        _state(r["id"], "error", "فشل الجمع الدوري: %s" % str(e)[:120])
                last.setdefault(r["id"], time.time())
        except Exception:
            pass
        _stop_all.wait(10)


def start_background():
    threading.Thread(target=_scheduler, daemon=True, name="device-scheduler").start()


def stop_background():
    _stop_all.set()
    for ev in STOPS.values():
        ev.set()
