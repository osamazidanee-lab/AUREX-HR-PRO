"""100.37.1: أداء وصحة الواجهة — نداءات الخيوط الخلفية للواجهة، مؤقّتات الصفحات والحركات المخفية، البحث بلا تحميل
كل الموظفين مع كل حرف، العدّ الرخيص، وقائمة الحالات بلا تجميد."""
import os, sys, threading, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
pytest.importorskip("PySide6")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication, QStackedWidget, QVBoxLayout, QWidget

APP = QApplication.instance() or QApplication([])
KEY = bytes(range(32))


class FakeLic:
    info = {"features": ["hr"], "name": "اختبار", "exp": None}
    def limits(self): return (2, 1)
    def has(self, f): return True


def _repo(n=3):
    from zkdesk import schema
    from zkdesk.repo import Repo
    from zkdesk.sqlsrv import Db
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    dep = r.add_department("المحاسبة"); r.add_shift("صباحية")
    names = ["أحمد", "سارة", "خالد", "منى", "يوسف"]
    for i in range(n):
        r.add_employee(code=str(100 + i), name_ar=names[i % len(names)], hourly_rate=10, salary_type="hourly", dept_id=dep)
    return r


def _pump(cond, secs=5.0):
    end = time.time() + secs
    while time.time() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return cond()


class _Count:
    """غلاف يعدّ نداءات دالة بالمستودع (repo.employees مثلاً) بدون ما يغيّر نتيجتها."""
    def __init__(self, obj, name):
        self.n, self.obj, self.name, self.orig = 0, obj, name, getattr(obj, name)

        def wrap(*a, **k):
            self.n += 1
            return self.orig(*a, **k)
        setattr(obj, name, wrap)

    def undo(self):
        setattr(self.obj, self.name, self.orig)


def _host(page):
    """صفحة داخل QStackedWidget مثل النافذة الرئيسية + صفحة ثانية للتبديل لها."""
    win = QWidget(); st = QStackedWidget(win); QVBoxLayout(win).addWidget(st)
    other = QWidget(); st.addWidget(other); st.addWidget(page); st.setCurrentWidget(other)
    win.show(); APP.processEvents()
    return win, st, other


@pytest.fixture(scope="module")
def win(tmp_path_factory):
    from zkdesk.gui import app as gui, pages, theme
    old_dir, old_sync = os.environ.get("ZK_DESK_DIR"), pages.SYNC
    os.environ["ZK_DESK_DIR"] = str(tmp_path_factory.mktemp("zk"))
    pages.SYNC = True
    theme.apply(APP)
    r = _repo(); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")
    w = gui.MainWindow(r, FakeLic(), {"id": 1, "username": "admin", "full_name": "مدير", "role": "admin", "perms": "*"})
    pages.SYNC = False
    yield w
    for t in ("_idle_timer",):
        try:
            getattr(w, t).stop()
        except Exception:
            pass
    w.hide(); pages.SYNC = old_sync
    if old_dir is None:
        os.environ.pop("ZK_DESK_DIR", None)
    else:
        os.environ["ZK_DESK_DIR"] = old_dir


# ------------------------------------------------------------------ G1
def test_singleshot_from_plain_thread_never_fires():
    """توثيق سبب الإصلاح: singleShot من خيط threading عادي ما بيشتغل (ما في حلقة أحداث Qt بهالخيط)."""
    from PySide6.QtCore import QTimer
    hit = []
    t = threading.Thread(target=lambda: QTimer.singleShot(0, lambda: hit.append(1))); t.start(); t.join()
    _pump(lambda: hit, 0.3)
    assert hit == []


def test_ui_call_from_plain_thread_runs_on_gui_thread(win):
    got = []
    t = threading.Thread(target=lambda: win.ui_call.emit(lambda: got.append(threading.current_thread() is threading.main_thread())))
    t.start(); t.join()
    assert _pump(lambda: got) and got == [True]


def test_pwreset_tick_reaches_the_gui(win, monkeypatch):
    from zkdesk import pwreset
    rows = [{"username": "u1", "asked": "2026-12-15 10:00"}]
    monkeypatch.setattr(pwreset, "pending", lambda db: rows)
    shown = []
    monkeypatch.setattr(win, "_pwreset_show", lambda r: shown.append((r, threading.current_thread() is threading.main_thread())))
    win._pwr_busy = False; win._pwreset_tick()
    assert _pump(lambda: shown) and shown == [(rows, True)]


def test_net_beat_paints_indicator_on_gui_thread(win, monkeypatch):
    from zkdesk.gui import app as gui
    painted = []
    monkeypatch.setattr(win.repo.db, "kind", "mssql", raising=False)
    monkeypatch.setattr(win, "net_role", "branch", raising=False)
    monkeypatch.setattr(gui.netsys, "heartbeat", lambda *a, **k: False)
    monkeypatch.setattr(gui.netsys, "site_name", lambda *a, **k: "")
    monkeypatch.setattr(win, "_paint_net", lambda ok, ms=None: painted.append((ok, threading.current_thread() is threading.main_thread())))
    win._net_fails = -100; win._beat_busy = False; win._net_beat()
    assert _pump(lambda: painted) and painted[0] == (False, True)


# ------------------------------------------------------------------ G6
def test_status_dialog_computes_off_the_gui_thread(win, monkeypatch):
    from zkdesk.gui import pages
    monkeypatch.setattr(pages, "SYNC", False)
    seen, shown = [], []
    monkeypatch.setattr(win, "_status_data", lambda: seen.append(threading.current_thread() is threading.main_thread()) or {k: [] for k in ("in", "left", "late", "absent", "leave", "errand")})
    monkeypatch.setattr(win, "_status_dialog_show", lambda key: shown.append(key))
    win._sd_busy = False; win._status_dialog("late")
    assert shown == []                                  # ما انتظر الحساب على خيط الواجهة
    assert _pump(lambda: shown) and shown == ["late"] and seen == [False]
    assert win._status_cache["late"] == []


# ------------------------------------------------------------------ G4
def test_home_dashboard_timer_idle_while_hidden(win):
    assert win.dash.isHidden() and not win.dash.timer.isActive()


def test_dashboard_timer_follows_visibility():
    from zkdesk.gui import pages
    p = pages.DashboardPage(_repo(), FakeLic(), compact=True, mini=True)
    w, st, other = _host(p)
    assert not p.timer.isActive()
    st.setCurrentWidget(p); APP.processEvents(); assert p.timer.isActive() and p.timer.interval() == 30000
    st.setCurrentWidget(other); APP.processEvents(); assert not p.timer.isActive()
    w.close()


def test_daily_pdf_does_not_refresh_hidden_dashboard(win, monkeypatch):
    from zkdesk.gui import app as gui
    calls = []
    monkeypatch.setattr(win.dash, "refresh", lambda: calls.append(1))
    monkeypatch.setattr(gui.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    win._daily_pdf()
    assert calls == []


# ------------------------------------------------------------------ مؤقّت الظهور
def test_vis_timer_starts_on_show_stops_on_hide():
    from zkdesk.gui import theme
    ticks, shows = [], []
    w = QWidget(); t = theme.vis_timer(w, 20, lambda: ticks.append(1), on_show=lambda: shows.append(1))
    assert not t.isActive()
    w.show(); APP.processEvents(); assert t.isActive() and shows == [1]
    assert _pump(lambda: len(ticks) >= 2, 2)
    w.hide(); APP.processEvents(); assert not t.isActive()
    n = len(ticks); _pump(lambda: False, 0.15); assert len(ticks) == n
    w2 = QWidget(); w2.show(); APP.processEvents()
    assert theme.vis_timer(w2, 50, lambda: None).isActive()     # الودجت ظاهر أصلاً: يبدأ فوراً
    w2.close()


# ------------------------------------------------------------------ G2
def test_door_gates_timer_only_while_visible(monkeypatch):
    from zkdesk.gui import pages, sys_pages
    monkeypatch.setattr(pages, "SYNC", True)
    r = _repo(); emp = _Count(r, "employees")
    p = sys_pages.DoorGatesPage(r, FakeLic())
    assert p.h_g.big.text() == "0" and emp.n == 0            # بلا بوابات: ما في داعي لفك تشفير الموظفين
    w, st, other = _host(p)
    assert not p._timer.isActive()
    st.setCurrentWidget(p); APP.processEvents(); assert p._timer.isActive() and p._timer.interval() == 60000
    st.setCurrentWidget(other); APP.processEvents(); assert not p._timer.isActive()
    w.close()


def test_door_gates_reads_db_off_the_gui_thread(monkeypatch):
    from zkdesk.gui import pages, sys_pages
    monkeypatch.setattr(pages, "SYNC", True)
    r = _repo(); p = sys_pages.DoorGatesPage(r, FakeLic())
    monkeypatch.setattr(pages, "SYNC", False)
    where = []
    orig = r.devices
    monkeypatch.setattr(r, "devices", lambda: where.append(threading.current_thread() is threading.main_thread()) or orig())
    p.refresh()
    assert _pump(lambda: where and not p._busy) and where == [False]


# ------------------------------------------------------------------ G3
def test_letters_typing_does_not_reload_all_employees():
    from zkdesk.gui import extra_pages
    r = _repo(); p = extra_pages.LettersPage(r, FakeLic())
    assert "أحمد" in p.view.toPlainText() or p.html
    emp, one = _Count(r, "employees"), _Count(r, "employee")
    for ch in "بنك فلسطين":
        p.to.setText(p.to.text() + ch)
    assert emp.n == 0 and one.n == 0                          # ما في بناء مع كل حرف
    assert _pump(lambda: one.n == 1, 2) and emp.n == 0         # بناء واحد بعد التوقّف، بسطر الموظف بس
    assert "بنك فلسطين" in p.html
    p.to.setText("بنك القدس"); p._flush()                       # الحفظ/الطباعة فوراً بعد الكتابة: يبني قبلها
    assert "بنك القدس" in p.html and emp.n == 0
    emp.undo(); one.undo()


def test_letters_skips_inactive_employee_like_before():
    from zkdesk.gui import extra_pages
    r = _repo(1); p = extra_pages.LettersPage(r, FakeLic())
    eid = p.emp.currentData(); r.set_employee_active(eid, False); p.build()
    assert p.html == "" and "اختر موظفاً" in p.view.toPlainText()


def test_emplink_search_filters_in_memory():
    from zkdesk.gui import shield_pages
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from test_mobile import mk
    r = mk()
    for i, n in enumerate(("أحمد", "سارة", "خالد")):
        r.add_employee(code=str(10 + i), name_ar=n, hourly_rate=10, salary_type="hourly")
    p = shield_pages.EmpLinkPage(r, None, None); p.refresh()
    assert p.lst.count() == 3
    emp = _Count(r, "employees")
    for ch in "سارة":
        p.q.setText(p.q.text() + ch)
    assert emp.n == 0 and p.lst.count() == 3                  # لسا ما انفلترت (بانتظار توقّف الكتابة)
    assert _pump(lambda: p.lst.count() == 1, 2) and "سارة" in p.lst.item(0).text()
    p.flt.setCurrentIndex(2); p.q.setText(""); p.fill()        # الفلتر من الذاكرة كمان
    assert emp.n == 0 and p.lst.count() == 3
    p.refresh(); assert emp.n == 1                             # التحديث يعيد التحميل مرة
    emp.undo()


# ------------------------------------------------------------------ G7
def test_link_pages_tick_only_while_visible():
    from zkdesk.gui import shield_pages
    from test_mobile import mk
    r = mk()
    for cls in (shield_pages.MgrLinkPage, shield_pages.EmpLinkPage):
        p = cls(r, None, None); p.refresh()
        w, st, other = _host(p)
        assert not p.tm.isActive()
        st.setCurrentWidget(p); APP.processEvents(); assert p.tm.isActive()
        st.setCurrentWidget(other); APP.processEvents(); assert not p.tm.isActive()
        w.close()


# ------------------------------------------------------------------ G5 + WallWindow
def test_liveboard_skips_minute_reload_while_hidden(monkeypatch):
    from zkdesk.gui import livepage, pages
    monkeypatch.setattr(pages, "SYNC", True)
    r = _repo(); p = livepage.LivePage(r, None)
    calls = []; monkeypatch.setattr(p, "reload", lambda: calls.append(1))
    assert not p._sec.isActive()
    p._minute(); assert calls == []                            # مخفية وبلا تنبيهات تيليجرام: ما في حساب
    w, st, other = _host(p); st.setCurrentWidget(p); APP.processEvents()
    assert p._sec.isActive()
    p._minute(); assert calls == [1]
    st.setCurrentWidget(other); APP.processEvents(); assert not p._sec.isActive()
    p.win = type("W", (), {"net_role": "main"})()             # تنبيهات اللوحة لتيليجرام مفعّلة: تضل تشتغل بالخلفية
    r.set_setting("tg_chat", "123"); p._minute(); assert calls == [1, 1]
    p.win.net_role = "branch"; p._minute(); assert calls == [1, 1]
    w.close()


def test_wall_window_deletes_on_close_and_stops_clock(monkeypatch):
    from zkdesk.gui import livepage, pages
    monkeypatch.setattr(pages, "SYNC", True)
    from PySide6.QtCore import Qt
    p = livepage.LivePage(_repo(), None)
    ww = livepage.WallWindow(p); assert ww.testAttribute(Qt.WA_DeleteOnClose)
    ww.show(); APP.processEvents(); assert ww._t.isActive()
    p._wall = ww; assert p._wall_open()
    ww.hide(); APP.processEvents(); assert not ww._t.isActive() and not p._wall_open()
    ww.close(); APP.processEvents()
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not p._wall_open()                                  # انحذفت: ما بترمي خطأ


# ------------------------------------------------------------------ G10
def test_network_page_timer_only_while_visible():
    from zkdesk.gui import netpage
    p = netpage.NetworkPage(_repo(), FakeLic(), None, "100.37.1")
    w, st, other = _host(p)
    assert not p._timer.isActive()
    st.setCurrentWidget(p); APP.processEvents(); assert p._timer.isActive()
    st.setCurrentWidget(other); APP.processEvents(); assert not p._timer.isActive()
    w.close()


def test_network_clients_query_off_the_gui_thread(monkeypatch):
    from zkdesk.gui import netpage, pages
    r = _repo(); p = netpage.NetworkPage(r, FakeLic(), None, "100.37.1")
    monkeypatch.setattr(r.db, "kind", "mssql", raising=False)
    where = []
    monkeypatch.setattr(netpage.netsys, "clients", lambda db: where.append(threading.current_thread() is threading.main_thread()) or [
        {"host": "PC1", "site": "", "role": "branch", "usr": "a", "version": "100.37.1", "ip": "10.0.0.2", "last_seen": "2026-12-15 10:00:00", "online": True}])
    monkeypatch.setattr(pages, "SYNC", False)
    p.refresh_clients()
    assert _pump(lambda: p.h_on.big.text() == "1") and where == [False]


# ------------------------------------------------------------------ G9
def test_emp_count_and_names_match_full_load():
    from zkdesk.gui import pages
    r = _repo(4); ids = [e["id"] for e in r.employees()]; r.set_employee_active(ids[0], False)
    emp = _Count(r, "employees")
    assert pages.emp_count(r) == 3 and pages.emp_count(r, False) == 4 and emp.n == 0
    names = pages.emp_names(r, False); emp.undo()
    assert names == {e["id"]: e["name"] for e in r.employees(active_only=False)}
    r.scope = {-1}                                             # نطاق أقسام المستخدم يُحترم كمان
    assert pages.emp_count(r) == len(r.employees()) == 0


def test_employee_report_lookup_reads_one_row():
    from zkdesk.gui import hrplus
    r = _repo(3); ids = [e["id"] for e in r.employees()]; r.set_employee_active(ids[1], False)
    emp = _Count(r, "employees")
    assert hrplus._active_emp(r, ids[0])["id"] == ids[0]
    assert hrplus._active_emp(r, ids[1]) is None               # المعطَّل ما بيفتح (مثل القديم: employees() النشطين)
    assert emp.n == 0
    emp.undo()


def test_raises_preview_does_not_requery():
    from zkdesk.gui import paypages
    r = _repo(3)
    emp, sal = _Count(r, "employees"), _Count(r, "salary_changes")
    p = paypages.RaisesPage(r, FakeLic())
    assert emp.n == 1 and sal.n == 1                           # مرة وحدة عند البناء
    for v in (6, 7, 8, 9, 10):
        p.val.setValue(v)
    assert p.pt.rowCount() == 1                                 # «موظف واحد» افتراضياً
    p.mode.setCurrentIndex(1); p.scope.setCurrentIndex(2)      # كل الموظفين
    assert emp.n == 1 and sal.n == 1 and p.pt.rowCount() == 3
    p.refresh(); assert emp.n == 2 and sal.n == 2
    emp.undo(); sal.undo()


# ------------------------------------------------------------------ G11
def test_animations_idle_while_hidden():
    from zkdesk.gui import brandfx, galaxy, homecards

    class _G:
        page = 0
        def pages(self): return 3
        def progress(self): return 0.5
    for w, t in ((lambda g: (g, g.timer))(galaxy.Galaxy()), (lambda h: (h, h.tm))(galaxy.Heartbeat()),
                 (lambda pi: (pi, pi.tm))(galaxy.PulseIcon("active", "#34D399", "#059669")),
                 (lambda rg: (rg, rg.timer))(brandfx.Rings(None, 100)), (lambda f: (f, f._t))(homecards._ShowFoot(_G()))):
        assert not t.isActive(), type(w).__name__
        w.show(); APP.processEvents(); assert t.isActive(), type(w).__name__
        w.hide(); APP.processEvents(); assert not t.isActive(), type(w).__name__
        w.close()


def test_livegrid_blink_idle_while_hidden():
    from zkdesk.gui import livepage
    g = livepage.LiveGrid(); assert not g._t.isActive()
    g.show(); APP.processEvents(); assert g._t.isActive()
    g.hide(); APP.processEvents(); assert not g._t.isActive()
    g.close()
