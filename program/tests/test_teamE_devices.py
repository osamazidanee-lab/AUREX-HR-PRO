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
