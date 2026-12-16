"""100.41.0 — أزرار النافذة: تصغير (—) وإغلاق (✕) بدائرة الدخول، وشريط عنوان ويندوز يتبع الوضع الليلي."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import pytest
pytest.importorskip("PySide6")


def test_round_controls_has_min_and_close():
    from PySide6.QtWidgets import QApplication, QDialog
    from zkdesk.gui import design2
    QApplication.instance() or QApplication([])
    d = QDialog(); hits = []
    row, cl = design2.round_controls(d, lambda: hits.append("x"))
    assert d.min_dot.kind == "minus" and cl.kind == "x"
    cl.click(); assert hits == ["x"]
    assert design2.ICONS["minus"]


def test_login_dialog_shows_both_dots():
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import theme
    from zkdesk.gui import app as gui
    from test_v100350 import _repo
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    r = _repo(); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")
    d = gui.LoginDialog(r.db, False)
    assert getattr(d, "min_dot", None) is not None and d.close_dot is not None
    d.close()


def test_titlebar_noop_off_windows(monkeypatch):
    from PySide6.QtWidgets import QApplication, QWidget
    from zkdesk.gui import titlebar
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(sys, "platform", "linux")
    assert titlebar.set_dark(QWidget(), True) is False
    titlebar.follow(QApplication.instance(), True)      # ما بيوقع


def test_english_tooltips():
    from zkdesk import i18n
    assert i18n.T("تصغير", "en") == "Minimize"
