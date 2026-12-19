"""101.x — الرئيسية بنافذة 1152 بكسل: التحية «صباح الخير، أسامة» كاملة (بطاقة المستخدم تصير صورة فقط بالنوافذ الضيقة)،
وأسماء الحالات بشريط الأرقام («الموجودون الآن»، «لم يبصموا»…) لا تنقصّ: الأيقونة تختفي إذا كانت ستقصّ الاسم."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _qa():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _need(item):
    from PySide6.QtGui import QFont, QFontMetricsF
    f, fs = item._light_fonts()
    return QFontMetricsF(f).horizontalAdvance(item.title)


@pytest.mark.parametrize("rtl", [True, False])
def test_dock_titles_fit_in_narrow_tiles(rtl):
    _qa()
    from PySide6.QtCore import QRectF, Qt
    from zkdesk.gui.bg import DockItem
    old = DockItem.LIGHT; DockItem.LIGHT = True
    try:
        for key, title, act in (("in", "الموجودون الآن", False), ("errand", "في مهمة عمل", False), ("absent", "لم يبصموا", False),
                                ("live", "الدوام المباشر", True), ("best", "الأكثر التزاماً", True), ("in", "Present now", False)):
            it = DockItem(key, title, "", "present", "#16A34A", action=act); it.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
            for wd in (110, 118, 160):
                it.resize(wd, 52); R = QRectF(it.rect()).adjusted(1, 1, -1, -1)
                s, ix, tx = it._light_geom(R, rtl)
                assert _need(it) <= tx.width() + 0.5, (title, wd, s, tx.width())
                if wd >= 160:
                    assert s > 0                                   # بالمكان الواسع الأيقونة باقية
            it.resize(100, 52); it.grab()                          # الرسم نفسه يشتغل بلا أخطاء
    finally:
        DockItem.LIGHT = old


def test_user_card_compact_toggles_width():
    _qa()
    from zkdesk.gui.design2 import UserCard
    c = UserCard("أسامة زيدان", "مدير النظام")
    full = c.width(); assert full > 120
    c.compact(True); assert c.width() == 62; c.grab()
    c.compact(False); assert c.width() == full


def test_main_window_greeting_fits_at_1152(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    qa = _qa()
    from zkdesk import schema
    from zkdesk.repo import Repo
    from zkdesk.sqlsrv import Db
    from zkdesk.gui import app as gui, pages, theme
    pages.SYNC = True; theme.apply(qa)
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    pages.set_active_repo(r)

    class FakeLic:
        info = {"features": ["hr", "payroll", "devices"], "name": "x", "exp": None}
        def limits(self): return (0, 0)
        def has(self, f): return True
    w = gui.MainWindow(r, FakeLic(), {"id": 1, "username": "admin", "full_name": "أسامة", "role": "admin", "perms": "*"})
    try:
        w.show(); qa.processEvents()
        w.setMinimumSize(1100, 600); w.resize(1152, 700)
        for _ in range(4):
            qa.processEvents()
        g = w.greet
        assert g.fontMetrics().horizontalAdvance(g.text()) <= g.contentsRect().width(), (g.text(), g.width())
        assert w.avatar_btn.compact_on
        from PySide6.QtCore import QRectF, Qt
        from zkdesk.gui.bg import DockItem
        tiles = [t for t in w.dock.findChildren(DockItem) if t.isVisible()]
        assert len(tiles) >= 6
        for t in tiles:                                            # كل أسماء شريط الأرقام كاملة بعرضها الحقيقي
            s, ix, tx = t._light_geom(QRectF(t.rect()).adjusted(1, 1, -1, -1), t.layoutDirection() == Qt.RightToLeft)
            assert _need(t) <= tx.width() + 0.5, (t.title, t.width())
        w.resize(1600, 900)
        for _ in range(3):
            qa.processEvents()
        assert not w.avatar_btn.compact_on
    finally:
        w._backup_done = True; w.close(); w.deleteLater()
