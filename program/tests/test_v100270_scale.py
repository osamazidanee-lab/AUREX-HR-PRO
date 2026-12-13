"""100.27.0: حجم أيقونات الرئيسية وخطّها (تلقائي/يدوي بحدود)، بطاقات لوحة الدوام المختصرة، وحساب حالات الرئيسية بالخلفية."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db
from zkdesk.gui import uiscale as U


def mk():
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def test_auto_by_screen_and_limits():
    r = mk()
    assert U.is_auto(r)
    assert U.icon_pct(r, 1366) == 100 and U.icon_pct(r, 1920) == 125 and U.icon_pct(r, 3840) == 140
    U.save(r, icon=500, font=10)
    assert U.icon_pct(r, 1366) == U.ICON_MAX and U.font_pct(r, 1366) == U.FONT_MIN and not U.is_auto(r)
    U.save(r, auto=True); assert U.is_auto(r)


def test_layout_and_fits():
    gc, per = U.layout(1310, 100, 100); assert gc == 3 and per >= 4          # لابتوب: 3 مجموعات بالعرض
    gc, per = U.layout(1310, 160, 170); assert gc in (1, 2)
    assert U.fits(1310, 100, 100)[0]
    ok, msg = U.fits(500, 160, 170); assert not ok and "لا يزبط" in msg
    assert U.max_icon_fit(500, 170) < U.ICON_MAX
    ic, lab, tw, th = U.metrics(100, 100); assert lab >= 12 and th > ic + 2 * lab


def test_home_layout_follows_setting(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import app as gui, pages
    pages.SYNC = True
    r = mk(); r.add_shift("ص"); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")

    class Lic:
        info = {"features": ["hr", "payroll", "devices"], "name": "x", "exp": None}
        def limits(self): return (100, 5)
        def has(self, f): return True
    w = gui.MainWindow(r, Lic(), {"id": 1, "username": "admin", "full_name": "مدير", "role": "admin", "perms": "*"})
    w.resize(1366, 760); w._fit_home()
    t0 = w.home_tiles[0]; small = (t0.icon_size, t0.label_px, t0.height())
    U.save(r, icon=140, font=140); w.apply_home_scale()
    assert t0.icon_size > small[0] and t0.label_px > small[1] and t0.height() > small[2]
    assert all(t.label_px >= 12 for t in w.home_tiles)


def test_live_card_sizes():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from datetime import datetime
    from zkdesk.gui import livepage
    g = livepage.LiveGrid(size="normal"); g.resize(1300, 600)
    it = {"id": 1, "name": "أحمد خالد", "dept": "المحاسبة", "state": "in", "first": datetime.now().replace(hour=7, minute=40), "last": None, "late": 0,
          "month_over": False, "forgot": False, "day_done": False, "month_warn": False, "under": 0, "today_sec": 3600, "day_req": 8, "hours": 10.0, "limit": 184,
          "month_hours": 10.0, "over_hours": 0, "over_cost": 0, "days": 2, "work_days": 22, "dots": [1, 1], "live_from": None}
    g.set_items([dict(it, id=i) for i in range(60)])
    n_normal = sum(1 for r in g.rects if r.y() < 600)
    g.set_size("compact"); n_compact = sum(1 for r in g.rects if r.y() < 600)
    assert n_compact >= 2 * n_normal
    g.grab()                                                                   # الرسم لا يفشل بالحجم المختصر
