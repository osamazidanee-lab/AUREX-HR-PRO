"""100.29.0 — التصميم المعتمد الثاني: دائرة C (دخول/قفل/تحميل/بدء)، الرأس الجديد، البحث المنسدل، شريط الحالات."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication


def _app():
    return QApplication.instance() or QApplication([])


def _repo():
    from zkdesk import schema
    from zkdesk.repo import Repo
    from zkdesk.sqlsrv import Db
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.add_department("المبيعات")
    r.add_employee(code="7", name_ar="أحمد سالم", dept_id=1)
    r.add_user("admin", "أسامة زيدان", "Str0ng-Passw0rd!x", "admin", "*")
    return r


def test_icons_and_circle_paint():
    _app()
    from zkdesk.gui import design2
    pm = design2.pix("search", 24, "#0B1430")
    assert not pm.isNull() and pm.width() == 48                             # 24 × 2 (حدة على الشاشات عالية الدقة)
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainter, QPixmap
    img = QPixmap(300, 300); img.fill(Qt.transparent); p = QPainter(img)
    c = design2.paint_circle(p, QRectF(0, 0, 300, 300), design2.NetField(), 1.0, "v1"); p.end()
    assert abs(c.width() - c.height()) < .5 and c.width() > 280
    assert img.toImage().pixelColor(2, 2).alpha() == 0                      # الزاوية شفافة: النافذة دائرة فقط


def test_login_round_window_and_lock():
    _app()
    from zkdesk.gui import app as gui
    r = _repo()
    ld = gui.LoginDialog(r.db, False)
    assert ld.windowFlags() & Qt.FramelessWindowHint and ld.testAttribute(Qt.WA_TranslucentBackground)
    assert hasattr(ld, "close_dot") and hasattr(ld, "logo_spin")
    lk = gui.LoginDialog(r.db, False, lock_user="admin")
    assert lk.u.isReadOnly() and lk.u.text() == "admin"


def test_circle_loader_runs_real_steps():
    _app()
    from zkdesk.gui import app as gui, design2
    r = _repo()
    ld = design2.CircleLoader(gui._loading_steps(r), gui._oz_pixmap(), "أسامة", gui.VERSION_TAG, gui.T)
    ld.setAttribute(Qt.WA_DontShowOnScreen, True)
    out = ld.run(); ld.finish()
    assert out["الموظفون"] == 1 and "قاعدة البيانات" in out and ld.ring.v == 100
    assert ld.rows[0][0].state == "ok" and ld.rows[-1][0].state == "ok"
    ld.close()


def test_header_search_popup_and_status_bar():
    _app()
    from zkdesk.gui import app as gui
    r = _repo()

    class Lic:
        info = {"features": ["hr", "payroll", "devices"], "name": "x", "exp": None}
        def limits(self): return (100, 5)
        def has(self, f): return True
    user = {"id": 1, "username": "admin", "full_name": "أسامة زيدان", "role": "admin", "perms": "*"}
    w = gui.MainWindow(r, Lic(), user)
    assert w.clock.t.text() and ":" in w.clock.t.text() and w.clock.d.text()
    assert w.menu_btn.isHidden() and w.avatar_btn.role
    w.search_pop.set_data(emps=[{"name": "أحمد سالم", "code": "7", "dept": "المبيعات"}], sections=[("employees", "الموظفون", "users")])
    w.gsearch.setText("أحمد"); assert w.search_pop.list.count() == 1
    w.gsearch.setText("الموظف"); assert w.search_pop.list.count() == 1
    w.set_health_alerts(["x", "y", "z"]); assert w.health_btn.icon_name == "alert" and "3" in w.health_btn.text()
    w.set_health_alerts([]); assert w.health_btn.icon_name == "pulse"
    assert {"in", "left", "late", "absent", "leave", "errand"} <= set(w.status_tiles)
    tabs = [t.text() for t, _ in w.nav_tabs]
    assert tabs and all(not t[0] in "👥🕒💰🔌🛡⚙" for t in tabs)              # الرموز التعبيرية صارت أيقونات ذهبية
    w._closing_restore = True; w.hide(); w.deleteLater()


def test_translations_v100290():
    from zkdesk import i18n
    for s in ("الآن من البوابات", "أفضل الموظفين", "تجهيز الواجهة", "أهلاً، %s", "النتائج (%d)", "شاشة بالبرنامج"):
        assert i18n.T(s, lang="en") != s, s


def test_home_body_fills_from_snapshot():
    _app()
    from zkdesk.gui import homecards
    hb = homecards.HomeBody()
    items = [{"name": "أحمد سالم", "dept": "المبيعات", "state": "in", "open_from": None, "closed_sec": 0, "today_sec": 3600, "late": 5,
              "day_pct": 40, "day_done": False, "month_over": False, "month_hours": 20.5},
             {"name": "سارة", "dept": "المحاسبة", "state": "left", "open_from": None, "closed_sec": 0, "today_sec": 28800, "late": 0,
              "day_pct": 100, "day_done": True, "month_over": True, "month_hours": 200}]
    hb.duty.fill(items); hb.ratio.fill(items)
    assert hb.duty.grid.items and len(hb.duty.grid.items) == 1                 # «على رأس العمل» افتراضياً
    hb.duty.set_mode("all"); assert len(hb.duty.grid.items) == 2
    assert hb.ratio.ring.pct == 100 and hb.ratio.vals["late"].text() == "1"
    assert homecards.DutyGrid.tag(items[1])[1] == "#DC2626"                     # تجاوز الشهر أحمر
    hb.devices.fill({"devices": [{"name": "بوابة", "ip": "1.2.3.4", "online": True, "today": 7}], "interval": 30, "next": "2000-01-01 00:00:00"})
    assert hb.devices.count.text()                                               # «الآن» لأن الموعد فات
    hb.pending.fill([{"icon": "leave", "title": "طلبات إجازة", "sub": "بانتظار الموافقة", "value": 0, "target": "leaves"},
                     {"icon": "wallet", "title": "رواتب ديسمبر", "sub": "موعد الصرف 28 ديسمبر", "value": 15, "target": "payroll", "chip": True}])
    assert hb.pending.body.count() == 2                                          # الصفر يُخفى، والراتب يظهر (+ مسافة)
    hb.security.set_health(["x"]); assert hb.security.banner.objectName() == "secwarn"


def test_activation_round_circle():
    _app()
    from zkdesk.gui import app as gui

    class Lic:
        def activate(self, code): return False, "x"
    d = gui.ActivateDialog(Lic(), "")
    assert d.width() == d.height() and d.windowFlags() & Qt.FramelessWindowHint and d.code.placeholderText()
