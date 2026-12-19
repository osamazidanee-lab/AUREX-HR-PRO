"""Team E: أجهزة البصمة والأبواب (ضبط الساعات، مهلة حالة باب ZKTeco)."""
import os, sys
from datetime import datetime
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import automation, doors, schema, zkdevice
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


def test_clock_sync_skips_dahua_door_devices(monkeypatch):
    r = mk()
    r.save_device(None, "مدخل", "10.0.0.1")
    r.save_device(None, "باب داهوا", "10.0.0.2", 80, brand="dahua")
    called = []
    monkeypatch.setattr(zkdevice, "set_time", lambda d, factory=None: called.append(d["name"]))
    res = automation.sync_clocks(r, now=datetime(2026, 12, 19, 6, 5))
    assert called == ["مدخل"]
    assert res == [("مدخل", True, "ضُبطت")]
    assert "لم يرد" not in r.setting("time_sync_status", "")


def test_clock_sync_real_dahua_was_failing_before():
    """بدون التخطي: zkdevice.set_time على Dahua يرفض دائماً، وهذا سبب الفشل اليومي."""
    import pytest
    with pytest.raises(RuntimeError):
        zkdevice.set_time({"brand": "dahua", "ip": "10.0.0.2", "port": 80})


def test_zk_door_offline_uses_quick_precheck(monkeypatch):
    """جهاز ZKTeco مطفأ: الحالة/الفتح يرجعان «غير متصل» بعد فحص سريع بمهلة الأبواب، بلا اتصال كامل بمهلة 30 ثانية."""
    seen = []
    monkeypatch.setattr(zkdevice, "reachable", lambda dev, timeout=3: seen.append(timeout) or False)

    def no_full_connect(dev):
        raise AssertionError("full 30s connect attempted")
    monkeypatch.setattr(zkdevice, "_factory", no_full_connect)
    dev = {"brand": "zkteco", "ip": "10.0.0.9", "port": 4370, "punch_mode": "door"}
    st = doors.status(dev)
    assert st["online"] is False and st["state"] == "offline"
    res = doors.open_door(dev)
    assert res["ok"] is False and res["msg"] == doors.MSG_OFFLINE
    assert seen and all(t == doors.TIMEOUT for t in seen)
