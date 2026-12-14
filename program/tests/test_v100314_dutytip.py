"""100.31.3 — مربع ساعة الدوام عند مرور الماوس على موظف في «المداومون الآن»."""
import os
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _item(state="in", mins=125):
    now = datetime.now(); st = now - timedelta(minutes=mins)
    return {"id": 1, "code": "NN-1", "name": "زياد علي", "dept": "المبيعات", "state": state, "first": st,
            "last": now - timedelta(minutes=5) if state == "left" else None, "open_from": st if state == "in" else None,
            "closed_sec": (mins - 5) * 60.0 if state == "left" else 0.0, "today_sec": 0.0, "late": 12, "day_req": 8,
            "day_pct": 20, "day_done": False, "month_hours": 120.5, "limit": 208, "month_over": False}


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_tip_paints_and_places_without_covering_card():
    _app()
    from PySide6.QtCore import QRectF
    from zkdesk.gui.homecards import DutyTip
    for st in ("in", "left"):
        t = DutyTip(); card = QRectF(500, 300, 190, 64)
        t.show_for(_item(st), card, True)
        assert not t.geometry().intersects(card.toRect())
        img = t.grab(); assert img.width() == DutyTip.W and img.height() == DutyTip.H
        t.hide()


def test_tip_flips_above_near_screen_bottom():
    _app()
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QGuiApplication
    from zkdesk.gui.homecards import DutyTip
    g = QGuiApplication.primaryScreen().availableGeometry()
    t = DutyTip(); card = QRectF(g.center().x(), g.bottom() - 80, 190, 64)
    t.show_for(_item(), card, False)
    assert t.geometry().bottom() <= card.top() and t.geometry().bottom() <= g.bottom()
    t.hide()


def test_clock_angles():
    from zkdesk.gui.homecards import DutyTip
    assert DutyTip._hand(12) == 0 and DutyTip._hand(15) == 90 and DutyTip._hand(18.5) == 195


def test_grid_hover_shows_and_hides_tip():
    app = _app()
    from zkdesk.gui.homecards import DutyShowGrid
    g = DutyShowGrid(); g.resize(1200, 230); g.show(); app.processEvents(); g.set_items([_item()]); g.paused = True
    g._rects = g._layout(); g._hover = 0; g._sync_tip(True)
    assert g._tipw.isVisible() and g._tipw.item is g.items[0]
    g._hover = -1; g._sync_tip(True); assert not g._tipw.isVisible()
    g.hide()


def test_new_strings_translated():
    from zkdesk import i18n
    for s in ("دخل الساعة", "ينتهي دوامه", "مدة الدوام", "ساعات الشهر", "تأخير اليوم", "العقرب = الآن", "باقي", "أكمل يومه"):
        assert i18n.T(s, "en") != s
