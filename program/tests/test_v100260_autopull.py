"""100.26.0: السحب التلقائي كل 30 دقيقة بمفتاح تفعيل/إيقاف + ربط أزرار الجهاز بنوع الحركة
(حضور، انصراف، استراحة، رجوع، إذن، رجوع إذن) + قراءة حالة Hikvision + ملخّص السحب حسب النوع."""
import os, sys
from datetime import datetime
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import automation, hikdevice, punchkinds as PK, schema, zkdevice
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


@pytest.fixture(autouse=True)
def _default_on(monkeypatch):
    monkeypatch.setattr(automation, "DEFAULT_ON", True)      # الافتراضي الحقيقي بالبرنامج


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY); r.add_shift("ص"); return r


def test_default_on_every_30_minutes_and_switch():
    r = mk(); r.save_device(None, "مدخل", "10.0.0.1")
    assert automation.auto_on(r) and automation.interval(r) == 30
    t0 = datetime(2026, 12, 13, 8, 0)
    assert len(automation.due_devices(r, t0)) == 1
    automation.set_auto(r, False)
    assert automation.interval(r) == 0 and automation.due_devices(r, t0) == []
    assert automation.next_pull(r, r.devices()[0], t0) == "—"
    automation.set_auto(r, True, 45); assert automation.interval(r) == 45
    automation.set_auto(r, True, 0); assert automation.interval(r) == 1              # لا أقل من دقيقة


def test_tick_pulls_every_half_hour(monkeypatch):
    r = mk(); r.save_device(None, "مدخل", "10.0.0.1"); got = []
    monkeypatch.setattr(zkdevice, "collect", lambda repo, dev, limit=0, factory=None: got.append(1) or {"new": 0, "kinds": {}})
    automation.tick(r, now=datetime(2026, 12, 13, 8, 0)); assert len(got) == 1
    automation.tick(r, now=datetime(2026, 12, 13, 8, 29)); assert len(got) == 1
    automation.tick(r, now=datetime(2026, 12, 13, 8, 30)); assert len(got) == 2
    automation.set_auto(r, False)
    automation.tick(r, now=datetime(2026, 12, 13, 9, 30)); assert len(got) == 2


def test_map_validation_and_translation():
    r = mk()
    assert PK.load_map(r) == {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5}
    with pytest.raises(ValueError):
        PK.save_map(r, {PK.BREAK_OUT: 1})                                            # مكرر مع الانصراف
    with pytest.raises(ValueError):
        PK.save_map(r, {PK.PERMIT_OUT: 300})
    PK.save_map(r, {PK.PERMIT_OUT: 6, PK.PERMIT_IN: 7})
    tr = PK.translator(r)
    assert tr(6) == PK.PERMIT_OUT and tr(7) == PK.PERMIT_IN and tr(255) == PK.DEFAULT and tr(4) == PK.DEFAULT


def test_collect_stores_all_six_kinds_with_summary():
    r = mk(); r.save_device(None, "مدخل", "10.0.0.1"); dev = r.devices()[0]
    PK.save_map(r, {PK.PERMIT_OUT: 6, PK.PERMIT_IN: 7})

    class A:
        def __init__(s, uid, t, p): s.user_id, s.timestamp, s.status, s.punch = uid, datetime.strptime(t, "%Y-%m-%d %H:%M"), 1, p

    class C:
        def connect(s): return s
        def get_users(s): return []
        def get_attendance(s):
            d = "2026-12-13 "
            return [A("1", d + "08:00", 0), A("1", d + "10:00", 6), A("1", d + "10:20", 7), A("1", d + "12:00", 2),
                    A("1", d + "12:30", 3), A("1", d + "16:00", 1)]
        def get_serialnumber(s): return "X"
        def enable_device(s): pass
        def disconnect(s): pass
    res = zkdevice.collect(r, dev, 0, lambda d: C())
    assert res["new"] == 6 and res["kinds"] == {"in": 1, "midout": 1, "midin": 1, "bout": 1, "bin": 1, "out": 1}
    assert PK.summary_ar(res["kinds"]).startswith("حضور 1، انصراف 1")
    assert zkdevice.collect(r, dev, 0, lambda d: C())["new"] == 0                    # لا تكرار عند السحب التالي
    log = sorted(r.punch_log("2026-12-13", "2026-12-14"), key=lambda x: x["ts"])
    assert [p["kind"] for p in log] == ["in", "midout", "midin", "bout", "bin", "out"]


def test_sync_status_shows_kinds(monkeypatch):
    r = mk(); r.save_device(None, "مدخل", "10.0.0.1")
    monkeypatch.setattr(zkdevice, "collect", lambda repo, dev, limit=0, factory=None: {"new": 3, "kinds": {"in": 2, "bout": 1}})
    res = automation.sync_all(r)
    assert res[0][1] and "حضور 2" in res[0][2] and "خروج استراحة 1" in res[0][2]


def test_hikvision_attendance_status_is_read():
    p = hikdevice._HikPunch({"employeeNoString": "5", "time": "2026-12-13T12:00:00+02:00", "attendanceStatus": "breakOut"})
    assert p.punch == PK.BREAK_OUT
    assert hikdevice._HikPunch({"employeeNoString": "5", "time": "2026-12-13T12:00:00", "attendanceStatus": "overtimeIn"}).punch == PK.PERMIT_OUT
    assert hikdevice._HikPunch({"employeeNoString": "5", "time": "2026-12-13T12:00:00"}).punch == PK.DEFAULT


def test_auto_page_switch_and_states_tab():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import sys_pages
    r = mk()

    class L:
        info = {"features": ["hr"], "name": "x", "exp": None}
        def limits(self): return (2, 1)
        def has(self, f): return True
    ap = sys_pages.AutoPage(r, L()); ap.refresh()
    assert ap.auto_on.isChecked() and ap.sync.value() == 30
    ap.need = lambda *_: True
    ap.auto_on.setChecked(False); ap.sync.setValue(20); ap.st_spin[PK.PERMIT_OUT].setValue(9)
    import zkdesk.gui.sys_pages as sp
    sp.say = lambda *a, **k: None
    assert ap.save() is True
    assert not automation.auto_on(r) and int(r.num_setting("sync_min")) == 20 and PK.load_map(r)[PK.PERMIT_OUT] == 9
    ap.st_spin[PK.PERMIT_IN].setValue(9); assert ap.save() is False                  # تكرار يُرفض
