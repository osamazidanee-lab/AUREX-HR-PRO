"""101.1.0 — التحديث بيوصل كل المستخدمين: الفحص عند الفتح ما عاد مشروط بصلاحية النسخ الاحتياطي، والبرنامج المفتوح
لأيام بيعيد الفحص كل 6 ساعات، و«لاحقاً» ما بيرجّع نفس النسخة قبل 6 ساعات."""
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget

from zkdesk import selfupdate
from zkdesk.gui import updateprompt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _pump(sec=1.5):
    app = QApplication.instance()
    end = time.time() + sec
    while time.time() < end:
        app.processEvents(); time.sleep(0.02)


def test_start_check_not_gated_by_backup_permission():
    src = open(os.path.join(ROOT, "zkdesk", "gui", "app.py"), encoding="utf-8").read()
    i = src.index("updateprompt.check_on_start(win, repo, VERSION)")
    assert 'win.can("backup")' not in src[i - 200:i]


def test_prompt_shown_then_not_repeated_within_window(monkeypatch):
    QApplication.instance() or QApplication([])
    shown = []
    monkeypatch.setattr(selfupdate, "check", lambda v, timeout=6: {"version": "101.9.0", "url": "x", "sha256": "0" * 64})
    monkeypatch.setattr(updateprompt.UpdatePrompt, "exec", lambda self: shown.append(self.info["version"]) or 0)
    win = QWidget()
    st = updateprompt.check_on_start(win, None, "101.1.0", every_hours=6)
    _pump()
    assert shown == ["101.9.0"]
    assert win._upd_recheck.interval() == 6 * 3600 * 1000
    win._upd_recheck.timeout.emit(); _pump()
    assert shown == ["101.9.0"]                       # نفس النسخة ما بترجع قبل 6 ساعات
    st["shown"]["101.9.0"] -= 7 * 3600
    win._upd_recheck.timeout.emit(); _pump()
    assert shown == ["101.9.0", "101.9.0"]


def test_no_prompt_when_up_to_date(monkeypatch):
    QApplication.instance() or QApplication([])
    shown = []
    monkeypatch.setattr(selfupdate, "check", lambda v, timeout=6: None)
    monkeypatch.setattr(updateprompt.UpdatePrompt, "exec", lambda self: shown.append(1) or 0)
    win = QWidget()
    updateprompt.check_on_start(win, None, "101.1.0"); _pump(1)
    assert shown == []
