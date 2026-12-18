"""100.39.1 — الشبكة والأداء: الواجهة ما بتتجمّد لما يوقع اتصال SQL Server، حفظ الجدول الذكي والعمليات الجماعية دفعة وحدة،
التحديث بين الأجهزة ما بيعيد تحميل الصفحات على كل بصمة جوال، خادم الجوال بلا تأخير Nagle وبمهلة كلية للطلب، والأجهزة
بتنسحب بالتوازي."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import io
import json
import random
import socket
import ssl
import threading
import time
import types

import pytest

from zkdesk import automation, mobile, schema, sqlsrv, zkdevice
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


# ================================================================== 1) انقطاع SQL Server
class _Cur:
    def __init__(self, conn):
        self.conn, self.description, self.rowcount, self.fast_executemany = conn, None, 1, False

    def execute(self, sql, p=()):
        self.conn.st["exec"] += 1
        if self.conn.st["down"] or self.conn.dead:
            self.conn.dead = True
            if self.conn.st["mode"] == "blackhole":
                time.sleep(self.conn.st["hang"])
                raise RuntimeError("('HYT00', '[HYT00] Query timeout expired')")
            raise RuntimeError("('08S01', '[08S01] Communication link failure')")
        self.description = [("x",)]
        return self

    def executemany(self, sql, rows):
        return self.execute(sql)

    def fetchall(self):
        return [(1,)]

    def fetchone(self):
        return (1,)


class _Conn:
    def __init__(self, st):
        self.st, self.dead, self.timeout = st, False, 0

    def cursor(self):
        return _Cur(self)

    def commit(self):
        if self.dead:
            raise RuntimeError("08S01 Communication link failure")

    def rollback(self):
        if self.dead:
            raise RuntimeError("08S01 dead")

    def close(self):
        pass


def _fake_server(monkeypatch, mode="reset", hang=0.0):
    """Db على SQL Server وهمي: المجمع والاتصال الإداري (raw) والـ pyodbc كلهم وهميين."""
    st = {"down": False, "mode": mode, "hang": hang, "exec": 0, "connects": [], "timeouts": []}

    def connect(connstr, autocommit=False, timeout=15):
        st["connects"].append(timeout)
        if st["down"]:
            if st["mode"] == "blackhole":
                time.sleep(st["hang"])
                raise RuntimeError("('HYT00', '[HYT00] Login timeout expired')")
            raise RuntimeError("('08001', 'TCP Provider: No connection could be made')")
        return _Conn(st)
    monkeypatch.setitem(sys.modules, "pyodbc", types.SimpleNamespace(connect=connect, drivers=lambda: [], Error=RuntimeError))
    monkeypatch.setattr(sqlsrv, "RETRY_WAITS", (0,))
    monkeypatch.setattr(sqlsrv, "PROBE_WAITS", (0.05,))
    db = Db.mssql("DRIVER={x};SERVER=s;DATABASE=d;")
    return db, st


def test_all_writes_and_tx_fast_fail_after_link_drop(monkeypatch):
    """بعد أول انقطاع: q/x/insert/many/tx من الواجهة كلها بترفض فوراً بلا ولا محاولة اتصال (قبل insert/many كانت 6 ث وtx 35 ث)."""
    db, st = _fake_server(monkeypatch)
    monkeypatch.setattr(sqlsrv, "PROBE_WAITS", (60,))                    # الفحص بالخلفية ما يتدخّل بهالاختبار
    assert db.q("SELECT 1") == [{"x": 1}]
    st["down"] = True
    with pytest.raises(ConnectionError):
        db.q("SELECT 1")
    assert db.link_down
    n_conn, n_exec = len(st["connects"]), st["exec"]
    t0 = time.monotonic()
    for fn in (lambda: db.q("SELECT 1"), lambda: db.x("UPDATE t SET a=1"), lambda: db.insert("audit", {"a": 1}),
               lambda: db.many("INSERT INTO t VALUES(?)", [(1,)])):
        with pytest.raises(ConnectionError) as e:
            fn()
        assert "البيانات المحفوظة سليمة" in str(e.value)
    with pytest.raises(ConnectionError):
        with db.tx():
            pass
    assert time.monotonic() - t0 < 0.2
    assert len(st["connects"]) == n_conn and st["exec"] == n_exec           # ولا طلب واحد للسيرفر المنقطع


def test_insert_and_many_mark_link_down(monkeypatch):
    """insert/many كانوا يرموا خطأ pyodbc خام وما يعلّموا الانقطاع — هلق نفس رسالة الانقطاع وبتشغّل الفشل السريع."""
    db, st = _fake_server(monkeypatch)
    monkeypatch.setattr(sqlsrv, "PROBE_WAITS", (60,))
    db.q("SELECT 1"); st["down"] = True
    with pytest.raises(ConnectionError):
        db.insert("audit", {"a": 1})
    assert db.link_down
    db2, st2 = _fake_server(monkeypatch)
    monkeypatch.setattr(sqlsrv, "PROBE_WAITS", (60,))
    db2.q("SELECT 1"); st2["down"] = True
    with pytest.raises(ConnectionError):
        db2.many("INSERT INTO t VALUES(?)", [(1,), (2,)])
    assert db2.link_down


def test_fast_fail_stays_until_background_probe_succeeds(monkeypatch):
    """ما في نافذة 15 ثانية ثابتة: الواجهة بتضل ترفض فوراً لحد ما فحص الخلفية يلاقي السيرفر رجع، وبعدها كل شي طبيعي."""
    db, st = _fake_server(monkeypatch)
    monkeypatch.setattr(sqlsrv, "PROBE_WAITS", (0.1,))
    db.q("SELECT 1"); st["down"] = True
    with pytest.raises(ConnectionError):
        db.q("SELECT 1")
    db._down_until = time.time() - 3600                                     # «مر وقت طويل» — قبل كانت الواجهة ترجع تدفع المهلة
    n = len(st["connects"])
    with pytest.raises(ConnectionError):
        db.q("SELECT 1")
    assert len(st["connects"]) == n
    time.sleep(0.4)
    assert db.link_down                                                     # السيرفر لسا منقطع: الفحص ما نجح
    assert db._probe is not None and db._probe.is_alive()
    st["down"] = False
    t0 = time.monotonic()
    while db.link_down and time.monotonic() - t0 < 5:
        time.sleep(0.02)
    assert not db.link_down
    assert db.q("SELECT 1") == [{"x": 1}]
    db.close()


def test_gui_thread_uses_short_timeouts_workers_keep_long(monkeypatch):
    db, st = _fake_server(monkeypatch)
    db.q("SELECT 1")
    assert st["connects"][-1] == min(sqlsrv.CONNECT_TIMEOUT, sqlsrv.GUI_CONNECT_TIMEOUT)    # فتح اتصال من الواجهة: مهلة قصيرة
    seen = []
    orig = db._pool._get

    def spy():
        c = orig(); seen.append(c); return c
    monkeypatch.setattr(db._pool, "_get", spy)
    db.q("SELECT 1")
    assert seen[-1].timeout == sqlsrv.GUI_TIMEOUT
    db._pool.closeall()
    th = threading.Thread(target=lambda: db.q("SELECT 1")); th.start(); th.join()
    assert seen[-1].timeout == sqlsrv.QUERY_TIMEOUT and st["connects"][-1] == sqlsrv.CONNECT_TIMEOUT
    db.q("SELECT 1")                                                        # نفس الاتصال رجع للواجهة: رجعت المهلة القصيرة
    assert seen[-1].timeout == sqlsrv.GUI_TIMEOUT


def test_blackhole_gui_pays_one_short_timeout_not_retry(monkeypatch):
    """الشبكة «بالعة» الطلب: الواجهة بتدفع مهلة وحدة بس (بلا إعادة محاولة + فتح اتصال جديد = كان 26 ثانية)."""
    db, st = _fake_server(monkeypatch, "blackhole", hang=0.3)
    monkeypatch.setattr(sqlsrv, "FAST_FAIL_SEC", 0.1)
    monkeypatch.setattr(sqlsrv, "PROBE_WAITS", (60,))
    db.q("SELECT 1"); st["down"] = True
    n = len(st["connects"]); t0 = time.monotonic()
    with pytest.raises(ConnectionError):
        db.q("SELECT 1")
    assert time.monotonic() - t0 < 0.55 and len(st["connects"]) == n     # بلا فتح اتصال جديد
    # والاتصال القديم الميت بسرعة (السيرفر رجع بعد إعادة تشغيل) لسا بيعيد المحاولة وبينجح بلا أي رسالة
    db3, st3 = _fake_server(monkeypatch)
    db3.q("SELECT 1")
    for c in list(db3._pool._q.queue):
        c.dead = True
    assert db3.q("SELECT 1") == [{"x": 1}] and not db3.link_down


def test_pool_exhaustion_is_quick_clear_arabic_error_on_gui(monkeypatch):
    db, st = _fake_server(monkeypatch)
    monkeypatch.setattr(sqlsrv, "GUI_POOL_WAIT", 0.2)
    monkeypatch.setattr(sqlsrv, "POOL_WAIT", 0.6)
    held = [db._pool._get() for _ in range(db._pool.size)]                 # كل الاتصالات عند خيوط تانية (تقرير طويل مثلاً)
    t0 = time.monotonic()
    with pytest.raises(sqlsrv.PoolBusy) as e:
        db.q("SELECT 1")
    assert time.monotonic() - t0 < 0.5 and "مشغول" in str(e.value)
    out = {}

    def worker():
        t = time.monotonic()
        try:
            db.q("SELECT 1")
        except sqlsrv.PoolBusy:
            out["t"] = time.monotonic() - t
    th = threading.Thread(target=worker); th.start(); th.join()
    assert out["t"] >= 0.5                                                  # الخلفية بتستنى المهلة الأطول
    for c in held:
        db._pool._release(c, False)
    assert db.q("SELECT 1") == [{"x": 1}]


def test_sqlite_path_untouched():
    r = mk(); db = r.db
    assert db._pool is None
    i = db.insert("departments", {"name_ar": "قسم"})
    assert i and db.many("INSERT INTO holidays(day, name) VALUES(?,?)", [("2026-01-01", "a"), ("2026-01-02", "b")]) == 2
    with db.tx():
        r.raw_x("INSERT INTO holidays(day, name) VALUES(?,?)", ("2026-01-03", "c"))
    assert db.one("SELECT COUNT(*) AS n FROM holidays")["n"] == 3
    db._mark(False)                                                         # SQLite: ولا خيط فحص
    assert db._probe is None


def test_disconnect_sim_numbers(monkeypatch):
    """أرقام المحاكاة (مقاسة بالثواني الحقيقية): أول استعلام من الواجهة على شبكة بالعة ≤ مهلة الواجهة، وكل اللي بعده فوري."""
    db, st = _fake_server(monkeypatch, "blackhole", hang=0.25)
    monkeypatch.setattr(sqlsrv, "FAST_FAIL_SEC", 0.1)
    monkeypatch.setattr(sqlsrv, "PROBE_WAITS", (60,))
    db.q("SELECT 1"); st["down"] = True
    t0 = time.monotonic()
    for fn in (lambda: db.q("SELECT 1"), lambda: db.insert("a", {"b": 1}), lambda: db.many("X", [(1,)]), lambda: db.x("U")):
        with pytest.raises(ConnectionError):
            fn()
    assert time.monotonic() - t0 < 0.5


def test_link_hook_shows_busy_message():
    from zkdesk.gui import app as gui
    src = open(gui.__file__, encoding="utf-8").read()
    assert "sqlsrv.PoolBusy" in src and "sqlsrv.BUSY_MSG" in src


# ================================================================== 2) الجدول الذكي والعمليات الجماعية دفعة وحدة
def _old_save_roster(r, cells, clear_from=None, clear_to=None, emp_ids=None):
    """الخوارزمية القديمة حرفياً (طلب لكل خانة) — مرجع للمقارنة."""
    with r.db.tx():
        if clear_from and clear_to:
            for i in list(emp_ids or {c[0] for c in cells}):
                r.raw_x("DELETE FROM roster WHERE emp_id=? AND day>=? AND day<=?", (i, str(clear_from), str(clear_to)))
        for eid, iso, sid in cells:
            r.raw_x("DELETE FROM roster WHERE emp_id=? AND day=?", (eid, iso))
            r.raw_x("INSERT INTO roster(emp_id, day, shift_id) VALUES(?,?,?)", (eid, iso, int(sid or 0)))


def _dump(r):
    return sorted((x["emp_id"], str(x["day"]), x["shift_id"]) for x in r.db.q("SELECT emp_id, day, shift_id FROM roster"))


def test_save_roster_batched_matches_old_results():
    rnd = random.Random(391)
    for trial in range(25):
        a, b = mk(), mk()
        seed = [(rnd.randint(1, 12), "2026-12-%02d" % rnd.randint(1, 28), rnd.randint(0, 4)) for _ in range(60)]
        seed = list({(e, d): (e, d, s) for e, d, s in seed}.values())
        for r in (a, b):
            r.save_roster(seed)
        cells = [(rnd.randint(1, 12), "2026-12-%02d" % rnd.randint(1, 28), rnd.choice([0, 1, 2, None])) for _ in range(rnd.randint(0, 80))]
        kw = {}
        if trial % 3:
            kw = {"clear_from": "2026-12-07", "clear_to": "2026-12-13"}
            if trial % 2:
                kw["emp_ids"] = rnd.sample(range(1, 13), rnd.randint(1, 12))
        _old_save_roster(a, cells, **kw)
        b.save_roster(cells, **kw)
        assert _dump(a) == _dump(b), trial
        b.clear_roster("2026-12-01", "2026-12-10", [1, 2, 3])
        for i in (1, 2, 3):
            a.db.x("DELETE FROM roster WHERE emp_id=? AND day>=? AND day<=?", (i, "2026-12-01", "2026-12-10"))
        assert _dump(a) == _dump(b)


def test_save_roster_round_trips_constant():
    from datetime import date, timedelta
    from zkdesk import roster
    r = mk(); sid = r.add_shift("صباحية")
    for i in range(1, 301):
        r.add_employee(code=str(i), name_ar="م %d" % i, shift_id=sid)
    plan = roster.generate(r, date.today() + timedelta(days=7), None, 1)
    calls = {"n": 0}
    for name in ("raw_x", "raw_many"):
        f = getattr(r, name)
        setattr(r, name, (lambda f: lambda *a, **k: calls.__setitem__("n", calls["n"] + 1) or f(*a, **k))(f))
    n = roster.apply(r, plan)
    assert n >= 2000 and calls["n"] <= 4                                    # كانت 4500 طلب
    assert len(r.db.q("SELECT emp_id FROM roster")) == n


def test_bulk_activate_and_adjustments_batched():
    r = mk()
    ids = [r.add_employee(code=str(i), name_ar="م %d" % i) for i in range(1, 1201)]
    n = {"x": 0, "many": 0}
    ox, om = r.db.x, r.db.many
    r.db.x = lambda *a, **k: n.__setitem__("x", n["x"] + 1) or ox(*a, **k)
    r.db.many = lambda *a, **k: n.__setitem__("many", n["many"] + 1) or om(*a, **k)
    r.set_employees_active(ids, False)
    # 1200 موظف = 3 دفعات (+ تحديث واحد لمرساة سلسلة سجل التعديلات بعد الدفعة — 100.41.0)
    assert n["x"] <= 4 and all(not e["active"] for e in r.employees(active_only=False))
    r.set_employees_active(ids[:5], True)
    assert sum(1 for e in r.employees(active_only=False) if e["active"]) == 5
    n["many"] = 0
    r.add_adjustments(ids[:300], "2026-12", "bonus", 10, 0, "مكافأة")
    assert n["many"] == 2                    # 100.41.0: دفعة للسطور + دفعة وحدة لسجل التعديلات (مش 300 طلب)
    ref = mk(); rid = ref.add_employee(code="1", name_ar="م")
    ref.add_adjustment(rid, "2026-12", "bonus", 10, 0, "مكافأة")
    a = [x for x in r.adjustments("2026-12") if x["emp_id"] == ids[0]][0]; b = ref.adjustments("2026-12")[0]
    assert (a["kind"], a["amount"], a["hours"], a["note"], a["month"]) == (b["kind"], b["amount"], b["hours"], b["note"], b["month"])
    assert len(r.adjustments("2026-12")) == 300
    with pytest.raises(ValueError):
        r.add_adjustments(ids[:2], "2026-12", "x", 1)
    r.db.x("INSERT INTO payroll_close(month, status) VALUES(?, 'closed')", ("2026-11",))
    assert r.month_closed("2026-11")
    with pytest.raises(ValueError):                                         # الشهر المقفل بيضل محمي
        r.add_adjustments(ids[:2], "2026-11", "bonus", 1)


def test_roster_apply_runs_in_background(monkeypatch):
    from datetime import date, timedelta
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import pages, smart_pages, theme
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    pages.SYNC = True
    r = mk(); sid = r.add_shift("صباحية")
    for i in range(1, 6):
        r.add_employee(code=str(i), name_ar="م %d" % i, shift_id=sid)
    monkeypatch.setattr(smart_pages, "say", lambda *a, **k: None)

    class Lic:
        def has(self, f): return True
    p = smart_pages.RosterPage(r, Lic())
    p.day.setDate(date.today() + timedelta(days=7)); p.generate()
    assert p.plan and p.apply_b.isEnabled()
    jobs = []
    monkeypatch.setattr(smart_pages, "run_bg", lambda owner, fn, cb: jobs.append((fn, cb)))
    p.apply()
    assert len(jobs) == 1 and not p.apply_b.isEnabled() and "جاري" in p.foot.text()
    p.apply(); assert len(jobs) == 1                                        # ضغطة تانية وهو شغّال ما بتعمل إشي
    fn, cb = jobs[0]; cb(fn(), None)
    assert p.plan is None and r.roster_map()
    p.deleteLater()


# ================================================================== 3) التحديث بين الأجهزة
def _ls_window():
    from PySide6.QtWidgets import QApplication, QWidget
    from zkdesk.gui import livesync
    qa = QApplication.instance() or QApplication([])

    class Pg:
        def __init__(self):
            self.n = 0

        def refresh(self):
            self.n += 1

    class W(QWidget):
        pass
    w = W(); w.user = {"username": "admin"}; w.pages = {k: Pg() for k in ("payroll", "employees", "attsearch", "leaves")}
    w.cur = "employees"
    return qa, w, livesync.LiveSync(w)


def test_livesync_ignores_phone_checkins_except_punch_pages():
    qa, w, ls = _ls_window()
    ls.timer.stop()
    checkins = [{"id": i, "usr": "mobile", "what": "تسجيل بصمة عبر صفحة الجوال: موظف %d" % i} for i in range(1, 6)]
    checkins.append({"id": 6, "usr": "mobile", "what": "📍 موقع بصمة أحمد: 31.50000, 34.40000"})
    checkins.append({"id": 7, "usr": "mobile", "what": "دخول لوحة المدير على الجوال: سامي من 10.0.0.5"})
    ls.last = 0
    for page in ("employees", "payroll", "leaves"):
        w.cur = page; ls._on_rows(("rows", checkins))
        assert w.pages[page].n == 0, page
    w.cur = "attsearch"; ls._on_rows(("rows", checkins))
    assert w.pages["attsearch"].n == 1                                     # صفحة البصمات نفسها بتتحدّث
    w.cur = "leaves"; ls._on_rows(("rows", [{"id": 8, "usr": "mobile", "what": "طلب إجازة من جوال الموظف: أحمد (2026-12-20 → 2026-12-21)"}]))
    assert w.pages["leaves"].n == 1                                        # طلب جوال حقيقي بيحدّث
    w.cur = "employees"; ls._on_rows(("rows", [{"id": 9, "usr": "hr2", "what": "تعديل موظف"}]))
    assert w.pages["employees"].n == 1
    ls._on_rows(("rows", [{"id": 10, "usr": "admin", "what": "تعديل موظف"}]))     # تعديلاتي أنا ما بتحدّث
    assert w.pages["employees"].n == 1
    w.deleteLater()


def test_livesync_debounces_heavy_pages(monkeypatch):
    from zkdesk.gui import livesync
    monkeypatch.setattr(livesync, "HEAVY_MIN_SEC", 0.4)
    qa, w, ls = _ls_window()
    ls.timer.stop(); ls.last = 0
    w.cur = "payroll"
    for i in range(1, 6):
        ls._on_rows(("rows", [{"id": i, "usr": "hr2", "what": "سلفة"}]))
    assert w.pages["payroll"].n == 1 and ls.pend.isActive()                 # أول تغيير فوراً، والباقي تحديث واحد مؤجّل
    t0 = time.monotonic()
    while time.monotonic() - t0 < 2 and w.pages["payroll"].n < 2:
        qa.processEvents(); time.sleep(0.01)
    assert w.pages["payroll"].n == 2
    qa.processEvents(); time.sleep(0.5); qa.processEvents()
    assert w.pages["payroll"].n == 2
    w.cur = "employees"                                                     # الصفحات الخفيفة بتضل سريعة
    for i in range(10, 13):
        ls._on_rows(("rows", [{"id": i, "usr": "hr2", "what": "تعديل"}]))
    assert w.pages["employees"].n == 3
    assert livesync.HEAVY_MIN_SEC >= 0.4 and "payroll" in livesync.HEAVY_PAGES
    w.deleteLater()


def test_livesync_default_heavy_window_is_30s():
    from zkdesk.gui import livesync
    assert livesync.HEAVY_MIN_SEC >= 30 and {"payroll", "reports", "ledger"} <= set(livesync.HEAVY_PAGES)


# ================================================================== 4+6) خادم الجوال
def _handler(st, path="/api/v1/ping"):
    h = mobile._H.__new__(mobile._H)
    h.server = types.SimpleNamespace(state=st)
    h.headers = {"Content-Length": "0"}; h.path = path; h.client_address = ("192.168.1.5", 5555)
    h.rfile = io.BytesIO(b""); h.request_version = "HTTP/1.1"; h.command = "GET"; h.requestline = "GET %s HTTP/1.1" % path
    writes = []

    class W:
        def write(self, b):
            writes.append(bytes(b)); return len(b)

        def flush(self):
            pass
    h.wfile = W(); h._headers_buffer = []
    return h, writes


def test_response_headers_and_body_in_one_write():
    r = mk(); r.set_setting("mobile_enabled", "1"); st = mobile.State(r)
    h, writes = _handler(st)
    h._do("GET")
    assert len(writes) == 1 and writes[0].startswith(b"HTTP/1.1 200") and writes[0].endswith(b'"live": 1}')


def _server():
    r = mk(); r.set_setting("mobile_enabled", "1")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = mobile.Server(r, port); srv.start(); time.sleep(0.2)
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    return srv, port, ctx


def _get(c):
    c.sendall(b"GET /api/v1/ping HTTP/1.1\r\nHost: x\r\n\r\n"); buf = b""
    while b"\r\n\r\n" not in buf:
        buf += c.recv(4096)
    head, rest = buf.split(b"\r\n\r\n", 1)
    n = int([l.split(b":")[1] for l in head.split(b"\r\n") if l.lower().startswith(b"content-length")][0])
    while len(rest) < n:
        rest += c.recv(4096)
    return head.split(b"\r\n")[0]


def test_keepalive_requests_not_delayed_by_nagle():
    srv, port, ctx = _server()
    try:
        c = ctx.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=5)); _get(c)
        t = time.perf_counter()
        for _ in range(20):
            assert _get(c).startswith(b"HTTP/1.1 200")
        per = (time.perf_counter() - t) * 1000 / 20
        c.close()
        assert per < 20, per                                                # كان ~44 ms لكل طلب (Nagle + delayed ACK)
    finally:
        srv.stop()


def test_slow_trickling_request_is_cut_at_deadline(monkeypatch):
    monkeypatch.setattr(mobile, "REQ_DEADLINE", 1.5)
    srv, port, ctx = _server()
    try:
        c = ctx.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=8))
        c.sendall(b"GET /api/v1/ping HTTP/1.1\r\n")
        t0 = time.monotonic(); closed = False
        while time.monotonic() - t0 < 6:
            try:
                c.sendall(b"X-a: b\r\n")                                    # بايتات كل 0.3 ث — أقل بكتير من مهلة القراءة (10 ث)
                c.settimeout(0.3)
                if c.recv(10) == b"":
                    closed = True; break
            except socket.timeout:
                continue
            except (OSError, ssl.SSLError):
                closed = True; break
        took = time.monotonic() - t0
        assert closed and took < 4, took
        c2 = ctx.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=5))   # الطلب العادي ما بيتأثر
        assert _get(c2).startswith(b"HTTP/1.1 200"); c2.close()
    finally:
        srv.stop()


def test_long_processing_is_not_cut_by_receive_deadline(monkeypatch):
    """المهلة على استلام الطلب وإرسال الرد بس — المعالجة الطويلة (انتظار التحديثات) ما بتنقطع."""
    monkeypatch.setattr(mobile, "REQ_DEADLINE", 1.0)
    orig = mobile.handle

    def slow(*a, **k):
        time.sleep(1.8); return orig(*a, **k)
    monkeypatch.setattr(mobile, "handle", slow)
    srv, port, ctx = _server()
    try:
        c = ctx.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=8))
        assert _get(c).startswith(b"HTTP/1.1 200"); c.close()
    finally:
        srv.stop()


def _emp_device(st, did="dev-%d"):
    devs = st.emp_devices()
    devs[did] = {"emp_id": 1, "name": "x", "dev": "", "created": "", "last_seen": "", "ip": "", "active": True}
    st._save_emp(devs)
    return did


def test_nat_many_paired_phones_behind_one_ip_not_flooded():
    r = mk(); st = mobile.State(r)
    ip = "192.168.1.1"
    phones = [_emp_device(st, "p%02d" % i) for i in range(30)]
    for _ in range(10):                                                     # 30 جوال × 10 طلبات = 300 طلب بالدقيقة من نفس العنوان
        for p in phones:
            st.firewall(ip, {"X-EmpDevice": p})
    assert not st.shield.is_banned(ip)
    for _ in range(mobile.FLOOD_PER_MIN - 10):                             # جوال واحد مجنون: إله حدّه الخاص
        st.firewall(ip, {"X-EmpDevice": phones[0]})
    with pytest.raises(mobile.ApiError) as e:
        st.firewall(ip, {"X-EmpDevice": phones[0]})
    assert e.value.status == 429


def test_unpaired_or_fake_device_header_keeps_per_ip_limit():
    r = mk(); st = mobile.State(r)
    ip = "192.168.1.77"
    with pytest.raises(mobile.ApiError) as e:
        for i in range(mobile.FLOOD_PER_MIN + 5):
            st.firewall(ip, {"X-EmpDevice": "fake-%d" % i})                   # رقم جوال مش مربوط: ما بيفتح عدّاد جديد
    assert e.value.status == 429
    st2 = mobile.State(mk()); did = _emp_device(st2, "gone")
    devs = st2.emp_devices(); devs[did]["active"] = False; st2._save_emp(devs)
    with pytest.raises(mobile.ApiError):
        for _ in range(mobile.FLOOD_PER_MIN + 5):
            st2.firewall("192.168.1.78", {"X-EmpDevice": did})


def test_nat_connection_cap_raised():
    assert mobile._Srv.max_per_ip >= 64 and mobile._Srv.max_conns == 400


# ================================================================== 5) سحب الأجهزة بالتوازي
class _Att:
    def __init__(self, uid, ts):
        from datetime import datetime
        self.user_id, self.timestamp, self.status, self.punch = uid, datetime.strptime(ts, "%Y-%m-%d %H:%M:%S"), 0, 0


class _User:
    def __init__(self, uid, name):
        self.user_id, self.name, self.privilege, self.card, self.uid = uid, name, 0, 0, int(uid)


def _factory(plan, starts, t0):
    class Dev:
        def __init__(self, d):
            self.d = d

        def connect(self):
            starts[self.d["name"]] = time.monotonic() - t0
            p = plan[self.d["name"]]
            if p == "hang":
                time.sleep(0.6); raise OSError("timed out")
            if p == "boom":
                raise OSError("timed out")
            return self

        def get_users(self):
            return [_User("77", "سامي"), _User(self.d["name"][-1], "أحمد")]

        def get_attendance(self):
            return [_Att("77", "2026-12-14 08:0%s:00" % self.d["name"][-1])]

        def get_serialnumber(self):
            return "SN"

        def disconnect(self):
            pass

        def enable_device(self):
            pass
    return lambda d: Dev(d)


def test_devices_pulled_in_parallel_good_one_not_delayed():
    r = mk()
    for n in ("a-hung1", "a-hung2", "a-hung3", "z-good4"):
        r.save_device(None, n, "10.0.0.%s" % n[-1])
    plan = {"a-hung1": "hang", "a-hung2": "hang", "a-hung3": "hang", "z-good4": "ok"}
    starts = {}; t0 = time.monotonic()
    res = automation.sync_all(r, 0, _factory(plan, starts, t0))
    took = time.monotonic() - t0
    assert starts["z-good4"] < 0.3 and took < 1.5                            # كانت متسلسلة: 3 × مهلة قبل الجهاز السليم
    assert [x[0] for x in res] == ["a-hung1", "a-hung2", "a-hung3", "z-good4"]
    assert [x[1] for x in res] == [False, False, False, True] and "timed out" in res[0][2]
    assert "1/4" in r.setting("sync_status")


def test_parallel_store_is_thread_safe_no_duplicate_employees():
    r = mk()
    for i in range(1, 7):
        r.save_device(None, "dev%d" % i, "10.0.0.%d" % i)
    plan = {"dev%d" % i: "ok" for i in range(1, 7)}
    res = automation.sync_all(r, 0, _factory(plan, {}, time.monotonic()))
    assert all(ok for _, ok, _ in res), res
    codes = [e["code"] for e in r.employees(active_only=False)]
    assert codes.count("77") == 1 and len(codes) == len(set(codes))
    assert len(r.db.q("SELECT id FROM punches")) == 6                      # بصمة من كل جهاز (وأجهزة مختلفة)


def test_unreachable_device_fails_fast_with_clear_message(monkeypatch):
    r = mk(); r.save_device(None, "مطفي", "10.255.255.1")
    seen = []
    monkeypatch.setattr(zkdevice, "reachable", lambda d, timeout=3: seen.append(d["ip"]) or False)
    monkeypatch.setattr(zkdevice, "_factory", lambda d: pytest.fail("ما لازم نحاول الاتصال الكامل"))
    t0 = time.monotonic()
    res = automation.sync_all(r)
    assert time.monotonic() - t0 < 1 and res[0][1] is False and "لا يستجيب" in res[0][2] and seen == ["10.255.255.1"]
    assert zkdevice.PRECHECK_SEC <= 3


def test_reachable_real_socket():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(1); port = s.getsockname()[1]
    try:
        assert zkdevice.reachable({"ip": "127.0.0.1", "port": port}, 1)
    finally:
        s.close()
    assert not zkdevice.reachable({"ip": "127.0.0.1", "port": port}, 1)


def test_repeatedly_failing_device_backs_off_in_auto_only():
    automation._fails.clear()
    r = mk(); r.save_device(None, "خربان", "10.0.0.9")
    calls = []

    def boom(d):
        calls.append(1); raise OSError("timed out")
    for _ in range(automation.BACKOFF_AFTER):
        automation.sync_all(r, 0, boom, auto=True)
    assert len(calls) == automation.BACKOFF_AFTER
    res = automation.sync_all(r, 0, boom, auto=True)
    assert len(calls) == automation.BACKOFF_AFTER and res[0][1] is False and "متوقف مؤقتاً" in res[0][2]
    automation.sync_all(r, 0, boom)                                         # «سحب الآن» اليدوي دايماً بيجرّب
    assert len(calls) == automation.BACKOFF_AFTER + 1
    did = r.devices()[0]["id"]
    automation._fails[did] = (automation._fails[did][0], time.time() - 1)  # خلصت مدة التأجيل
    automation.sync_all(r, 0, boom, auto=True)
    assert len(calls) == automation.BACKOFF_AFTER + 2
    automation._fails[did] = (automation._fails[did][0], time.time() - 1)
    good = lambda d: type("C", (), {"connect": lambda s: s, "get_users": lambda s: [], "get_attendance": lambda s: [],
                                    "get_serialnumber": lambda s: "", "disconnect": lambda s: None, "enable_device": lambda s: None})()
    assert automation.sync_all(r, 0, good, auto=True)[0][1] is True and did not in automation._fails
    assert automation._backoff_min(3) == 5 and automation._backoff_min(20) == 60
    automation._fails.clear()


def test_tick_uses_auto_backoff(monkeypatch):
    seen = {}
    monkeypatch.setattr(automation, "sync_all", lambda *a, **k: seen.update(k) or [])
    monkeypatch.setattr(automation, "DEFAULT_ON", True)
    r = mk(); r.save_device(None, "باب", "10.0.0.2")
    automation.tick(r)
    assert seen.get("auto") is True


def test_devices_page_probe_parallel(monkeypatch):
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import pages, theme
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    pages.SYNC = True
    r = mk()
    for i in range(20):
        r.save_device(None, "جهاز %02d" % i, "10.9.0.%d" % (i + 1))

    class Lic:
        info = {"features": ["hr"], "name": "x", "exp": None}
        def limits(self): return (0, 0)
        def has(self, f): return True
    p = pages.DevicesPage(r, Lic())
    lock = threading.Lock(); active = [0, 0]

    def slow(addr, timeout=None):
        with lock:
            active[0] += 1; active[1] = max(active[1], active[0])
        time.sleep(0.15)
        with lock:
            active[0] -= 1
        raise OSError("timed out")
    monkeypatch.setattr(socket, "create_connection", slow)
    t0 = time.monotonic(); p._probe_all(); took = time.monotonic() - t0
    assert took < 1.0 and active[1] > 4, (took, active)                    # متسلسل: 20 × 0.15 = 3 ث
    assert p.c_off.big.text() == "20" and p.c_on.big.text() == "0"
    p.deleteLater()


# ================================================================== الترجمة
def test_new_strings_translated():
    from zkdesk import i18n_en
    blk = getattr(i18n_en, "_P391_NET", "")
    keys = {l.partition("|")[0] for l in blk.strip("\n").splitlines()}
    assert "ما زبط حفظ الجدول: %s" in keys and sqlsrv.BUSY_MSG                # الكتلة الأصلية باقية للتوافق
    import re
    from zkdesk import i18n
    for k in ("جاري اعتماد الجدول وحفظه… لحظات", "تعذّر حفظ الجدول: %s", sqlsrv.BUSY_MSG):   # 100.52: النص صار بالفصحى
        assert not re.search(r"[؀-ۿ]", i18n.T(k, "en")), k
    assert any("ما بيرد على" in k for k in keys) and any("متوقف مؤقتاً" in k for k in keys)
    for k in keys:
        assert i18n_en.EXTRA[k].count("%") == k.count("%"), k
