"""100.33.0 — مين إجازة بكرة، الإشعارات (صوت/جرس/تكرار/كتم)، البصمة بعد السحب، مربعات الصح، شكل الوقت، وأدوار المستخدم."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import json
import time
import pytest
pytest.importorskip("PySide6")
from datetime import date, timedelta


def _repo():
    from zkdesk import schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def _app():
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import theme
    a = QApplication.instance() or QApplication([]); theme.apply(a); return a


def test_who_off_weekly_leave_and_label():
    from zkdesk import attendance as A
    r = _repo(); sid = r.add_shift("صباحي", "08:00", "16:00", weekend="4,5")
    a = r.add_employee(code="1", name_ar="أحمد", shift_id=sid)
    b = r.add_employee(code="2", name_ar="سارة", shift_id=sid)
    fri = date(2026, 12, 18); sun = date(2026, 12, 20)
    off = {e["code"]: k for e, k, _ in A.who_off(r, fri)}
    assert off == {"1": "weekly", "2": "weekly"}
    lid = r.add_leave(b, "sick", sun.isoformat(), sun.isoformat())
    r.set_leave_status(lid, "approved")
    res = A.who_off(r, sun)
    assert [(e["code"], k) for e, k, _ in res] == [("2", "leave")]
    assert res[0][2] == "مرضية"                                     # اسم النوع مش «sick»
    assert a  # الأول عنده دوام الأحد


def test_notify_tomorrow_once_snooze_without_repeat_and_mute(monkeypatch):
    _app()
    from zkdesk.gui import notify
    r = _repo(); sid = r.add_shift("صباحي", "08:00", "16:00", weekend=str((date.today() + timedelta(days=1)).weekday()))
    r.add_employee(code="1", name_ar="أحمد", shift_id=sid)
    r.set_setting("notif_tmr_at", "00:00"); r.set_setting("notif_repeat", "0"); r.set_setting("notif_sound", "0")
    shown = []
    monkeypatch.setattr(notify.Center, "alert", lambda self, it, popup=True: shown.append(it["id"]))
    c = notify.Center(None, r, "admin")
    it = c._check_tomorrow()
    assert it and it["rows"][0]["kind"] == "weekly" and c.count() == 1 and shown == [it["id"]]
    assert c._check_tomorrow() is None                              # مرة وحدة باليوم
    c.snooze(it["id"], 0); r.set_setting("notif_" + "admin", json.dumps([{**c.store.load()[0], "snooze": time.time() - 1}]))
    c._check_repeat(); assert len(shown) == 2                       # «ذكّرني بعد ساعة» بيرجع حتى لو التكرار مطفي
    c.seen(it["id"]); assert c.count() == 0
    c2 = notify.Center(None, r, "user2"); c2.mute_today()
    assert c2._check_tomorrow() is None                             # الكتم لهالمستخدم بس
    c3 = notify.Center(None, r, "user3"); assert c3._check_tomorrow() is not None


def test_nobody_off_checked_once_per_day(monkeypatch):
    _app()
    from zkdesk.gui import notify
    r = _repo(); sid = r.add_shift("كل الأيام", "08:00", "16:00", weekend="")
    r.add_employee(code="1", name_ar="أحمد", shift_id=sid)
    r.set_setting("notif_tmr_at", "00:00")
    calls = []
    real = notify.tomorrow_rows
    monkeypatch.setattr(notify, "tomorrow_rows", lambda repo, day=None: (calls.append(1), real(repo, day))[1])
    c = notify.Center(None, r, "admin")
    assert c._check_tomorrow() is None and c._check_tomorrow() is None and len(calls) == 1


def test_pull_stores_fingerprints_and_employee_column(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk.gui import pages, emppage
    from zkdesk import zkdevice
    pages.SYNC = True
    r = _repo(); r.add_employee(code="1", name_ar="أحمد"); r.add_employee(code="2", name_ar="سارة")
    r.save_device(None, "بوابة", "192.0.2.5", 4370); did = r.devices()[0]["id"]
    monkeypatch.setattr(zkdevice, "pull_users", lambda *a, **k: {"total": 2, "new": 0, "updated": 2, "skipped": 0, "failed": [], "bad_names": []})
    monkeypatch.setattr(zkdevice, "read_methods", lambda d, f=None: {"ok": True, "users": {"1": {"fingers": 2, "pw": False, "card": False},
                                                                                          "2": {"fingers": 0, "pw": False, "card": False}}, "caps": {}})
    pg = pages.DevicesPage(r, type("L", (), {"limits": lambda s: (0, 0)})())
    pg.need = lambda *a: True; pg.selected_id = did
    pg.on_pull()
    cache = json.loads(r.setting("devmeth_%s" % did, ""))
    assert cache["pulled"] and cache["users"]["1"]["fingers"] == 2
    st = {pg.mt.item(i, 1).text(): pg.mt.item(i, 7).text() for i in range(pg.mt.rowCount())}
    assert "على الجهاز" in st["أحمد"] and "ما إله بصمة" in st["سارة"]
    fp = emppage.fp_on_devices(r)
    assert fp["_known"] and fp["1"] == 2 and fp["2"] == 0


def test_checkbox_qss_and_timepick_ltr():
    a = _app()
    from PySide6.QtCore import Qt, QTime
    from zkdesk.gui import theme, pages
    q = theme.check_qss(False)
    assert "#15803D" in q and "tick.png" in q and "dash.png" in q and "check_qss" not in a.styleSheet()
    assert "#15803D" in a.styleSheet()
    t = pages.TimePick("08:30"); t.setLayoutDirection(Qt.RightToLeft)
    assert t.box.layoutDirection() == Qt.LeftToRight and t.time() == QTime(8, 30)


def test_user_dialog_role_cards_sensitive_toggles_and_search(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk.gui import hr_pages, app as gapp  # noqa: F401  (يسجّل الأقسام)
    from zkdesk import perms
    r = _repo()
    d = hr_pages.UserDialog(r, None)
    i = d.role.findData("accountant"); d.role_cards.btns[i].click()
    assert d.role.currentData() == "accountant" and d.role_cards.btns[i].isChecked()
    d.role_cards.btns[i].click(); assert d.role_cards.btns[i].isChecked()     # الضغط مرة ثانية ما بيلغي الاختيار
    assert isinstance(d.cb["employees.salary"], hr_pages.QCheckBox) and d.cb["employees.salary"].isChecked()
    assert "employees.salary" in d.checked()
    d.cb["employees.salary"].setChecked(False); assert "employees.salary" not in d.checked()
    if d._rows:
        d._filter_rows("zzz-لا-يوجد")
        assert not any(gh.isVisibleTo(d) for gh, _ in d._rows)
        d._filter_rows("")
    assert perms
