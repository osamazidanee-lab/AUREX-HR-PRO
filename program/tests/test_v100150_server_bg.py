"""100.15.0: السيرفر يعمل بالخلفية دائماً، والتحويل إلى سيرفر SQL لا يتم إلا بكود المالك (تيليجرام/بريد)."""
import os
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from tests.test_v100120 import _data, _repo


def test_wanted_and_background_user():
    from zkdesk.gui import bgmode
    r = _repo(); r.add_user("boss", "مدير", "Str0ng-Passw0rd!x", "admin", "*")
    assert bgmode.wanted(r, "main") and not bgmode.wanted(r, "single") and not bgmode.wanted(r, "branch")
    r.set_setting("run_bg", "0"); assert not bgmode.wanted(r, "main")
    r.set_setting("run_bg", "1"); assert bgmode.wanted(r, "single")
    u = bgmode.background_user(r.db, r.setting); assert u["username"] == "boss"
    assert bgmode.started_in_background(["x.exe", "--background"]) and not bgmode.started_in_background(["x.exe"])
    assert "--background" in bgmode.exe_command()


def test_promote_requires_owner_code(monkeypatch):
    from PySide6.QtWidgets import QApplication, QDialog
    QApplication.instance() or QApplication([])
    from zkdesk.gui import syscenter
    r = _repo()
    d = syscenter.OwnerCodeDialog(None, r)
    d.code.setPlainText("[ZK-SQL] كود-خاطئ")
    d.check()
    assert d.result() != QDialog.Accepted and d.msg.text()
    # بلا كود محفوظ: الحوار يظهر، والإلغاء = لا تحويل
    monkeypatch.setattr(syscenter.OwnerCodeDialog, "exec", lambda self: QDialog.Rejected)
    assert syscenter.require_owner_code(None, r) is False
    # كود محفوظ وما زال صالحاً: لا حاجة للحوار
    monkeypatch.setattr(syscenter, "owner_until", lambda repo: "2099-01-01")
    assert syscenter.require_owner_code(None, r) is True


def test_promote_button_blocked_without_code(monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import netpage, syscenter
    from zkdesk import netsys
    calls = []
    monkeypatch.setattr(netsys, "is_windows", lambda: True)
    monkeypatch.setattr(syscenter, "require_owner_code", lambda *a, **k: calls.append("gate") or False)
    monkeypatch.setattr(netpage, "InstallDialog", lambda *a, **k: calls.append("install"))
    p = netpage.NetworkPage.__new__(netpage.NetworkPage)
    p.repo, p.need, p.log = _repo(), (lambda k: True), (lambda *a: None)
    netpage.NetworkPage.promote(p)
    assert calls == ["gate"]


def test_close_hides_to_tray_in_background_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import app as gui, bgmode, pages, theme
    pages.SYNC = True
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    monkeypatch.setattr(bgmode, "set_autostart", lambda on: True)
    monkeypatch.setattr(bgmode, "keep_awake", lambda on: True)

    class FakeTray:
        def __init__(self, win, icon): self.hidden = 0; self.tray = self
        def note_hidden(self): self.hidden += 1
        def showMessage(self, *a): pass
        Information = 1
        def remove(self): pass
    monkeypatch.setattr(bgmode, "Tray", FakeTray)
    from PySide6.QtWidgets import QSystemTrayIcon
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    r = _repo(); _data(r); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")

    class FakeLic:
        info = {"features": ["hr"], "name": "x", "exp": None}
        def limits(self): return (0, 0)
        def has(self, f): return True
    w = gui.MainWindow(r, FakeLic(), {"id": 1, "username": "admin", "full_name": "مدير", "role": "admin", "perms": "*"})
    try:
        assert w.enable_background()
        w.show(); w.close()
        assert not w.isVisible() and w._in_tray and w.tray.hidden == 1      # ✕ = إخفاء، البرنامج ما زال شغّالاً
        w.disable_background(); assert not w._bg_mode
    finally:
        w._backup_done = True; w.close(); qa.setQuitOnLastWindowClosed(True)


def test_health_sql_service_items():
    from zkdesk import health

    class D:
        kind = "mssql"
    auto = [i for i in health.server_bg_items(D(), lambda k, d="": "1", svc=lambda: ("auto", True), autostart=True) if i["key"] != "os"]
    assert [i["status"] for i in auto] == [health.OK, health.OK]
    bad = [i for i in health.server_bg_items(D(), lambda k, d="": "", svc=lambda: ("manual", False)) if i["key"] == "sql_service"]
    assert bad[0]["status"] == health.BAD and "يدوي" in bad[0]["detail"]
    st = health.sql_service_state(runner=lambda a: "START_TYPE : 2 AUTO_START" if a[1] == "qc" else "STATE : 4 RUNNING")
    assert st == ("auto", True)


def test_sql_plan_by_windows_build():
    from zkdesk import netsys
    assert netsys.sql_plan(14393)[0] == "2022" and netsys.sql_plan(14393)[2] is True      # Server 2016 / Win10 1607
    assert netsys.sql_plan(17763)[0] == "2025" and netsys.sql_plan(26100)[0] == "2025"   # Server 2019+ / Win10 1809+ / Win11
    s22 = netsys.install_script("w", "w/s.exe", "w/o.msi", "pw", "acct", "w/st", sql_ver="2022", net48="w/n.exe")
    s25 = netsys.install_script("w", "w/s.exe", "w/o.msi", "pw", "acct", "w/st", sql_ver="2025")
    assert "NET Framework" in s22 and "RebootRequiredCheck" in s22 and "AZUREEXTENSIONENABLED" not in s22
    assert "NET Framework" not in s25 and "AZUREEXTENSIONENABLED" in s25


def test_os_item_support():
    from zkdesk import health
    assert health.os_item(14393, "Windows Server 2016")["status"] == health.OK
    assert "2022" in health.os_item(14393, "Windows Server 2016")["detail"]
    assert health.os_item(9600, "Windows 8.1")["status"] == health.BAD
    assert health.os_item(22631, "Windows 11")["status"] == health.OK


def test_update_picks_build_for_this_windows(monkeypatch):
    from zkdesk import selfupdate, protect
    data = {"version": "9.9.9", "url": "u-modern", "sha256": "a" * 64, "sig": "s1", "notes": "n",
            "legacy": {"version": "9.9.9", "url": "u-2016", "sha256": "b" * 64, "sig": "s2"}}
    monkeypatch.setattr(protect, "verify_update", lambda m, pub=None: m.get("sig") in ("s1", "s2"))
    assert selfupdate.pick_build(data, 14393)["url"] == "u-2016"          # Server 2016 / Win10 1607
    assert selfupdate.pick_build(data, 17763)["url"] == "u-modern"        # Server 2019+ / Win10 1809+
    assert selfupdate.pick_build(data, 26100)["url"] == "u-modern"
    assert selfupdate.pick_build(data, 14393)["notes"] == "n"
    del data["legacy"]
    assert selfupdate.pick_build(data, 14393) is None                     # لا نرسل نسخة حديثة لجهاز قديم
