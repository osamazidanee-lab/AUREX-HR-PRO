"""يتأكد أن: 1) جدول الأجهزة يقبل brand/http_user/http_pass بعد ترقية المخطط، 2) zkdevice.* يحوّل العمليات
لسائق Hikvision (hikdevice.py) تلقائياً عندما brand=='hikvision'، بمحاكاة استجابات ISAPI بلا شبكة حقيقية."""
import os, sys
from types import SimpleNamespace as NS
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import schema, zkdevice
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


class FakeHikSession:
    """يحاكي واجهة _Session (get/post/put) باستجابات ISAPI نموذجية، دون أي اتصال شبكة حقيقي."""
    put_body = None

    def __init__(self, dev):
        self.dev = dev

    def get(self, path, **kw):
        if "deviceInfo" in path:
            return NS(json=lambda: {"DeviceInfo": {"deviceName": "جهاز الاستقبال", "model": "DS-K1T341",
                                                     "serialNumber": "HIK123", "firmwareVersion": "V1.0"}})
        if "System/time" in path:
            return NS(json=lambda: {"Time": {"localTime": "2026-12-04T09:00:00+02:00"}})
        raise RuntimeError("unexpected GET " + path)

    def post(self, path, body=None, **kw):
        if "UserInfo/Search" in path:
            return NS(json=lambda: {"UserInfoSearch": {"UserInfo": [{"employeeNo": "11", "name": "Hik User"}],
                                                         "numOfMatches": 1}})
        if "AcsEvent" in path:
            return NS(json=lambda: {"AcsEvent": {"InfoList": [{"employeeNoString": "11",
                                                                "time": "2026-12-04T08:00:00+02:00"}],
                                                   "totalMatches": 1}})
        if "UserInfo/Record" in path:
            return NS(json=lambda: {})
        raise RuntimeError("unexpected POST " + path)

    def put(self, path, body=None, **kw):
        FakeHikSession.put_body = body
        return NS(json=lambda: {})


def test_save_device_brand_roundtrip():
    repo = mk()
    did = repo.save_device(None, "Hik1", "10.0.0.9", port=80, brand="hikvision", http_user="admin", http_pass="secret")
    dev = repo.device(did)
    assert dev["brand"] == "hikvision" and dev["http_user"] == "admin" and dev["http_pass"] == "secret"
    # جهاز بلا brand يبقى zkteco افتراضياً (توافق مع الأجهزة القديمة المحفوظة قبل هذا التحديث)
    did2 = repo.save_device(None, "Z1", "10.0.0.2")
    assert repo.device(did2)["brand"] == "zkteco"


def test_zkdevice_dispatches_to_hikvision():
    repo = mk()
    did = repo.save_device(None, "Hik1", "10.0.0.9", port=80, brand="hikvision", http_user="admin", http_pass="secret")
    dev = repo.device(did)
    f = lambda d: FakeHikSession(d)

    steps = zkdevice.test(dev, f)
    assert all(ok for _, ok, _ in steps)
    assert any("DS-K1T341" in m for _, _, m in steps)

    r = zkdevice.collect(repo, dev, 0, f)
    assert r["new"] == 1 and r["users"] == 1 and r["new_users"] == 1
    assert {e["code"] for e in repo.employees()} == {"11"}
    assert repo.device(did)["serial"] == "HIK123"

    p = zkdevice.push_users(repo, dev, f)
    assert p["sent"] == 1 and not p["skipped"]

    zkdevice.set_time(dev, f)
    assert FakeHikSession.put_body["Time"]["timeMode"] == "manual"


def test_zkteco_path_untouched_when_brand_default():
    """يتأكد أن إضافة brand لم تكسر مسار ZKTeco الافتراضي (بدون factory لـ Hikvision، لا يُستدعى hikdevice إطلاقاً)."""
    repo = mk()
    did = repo.save_device(None, "Z1", "10.0.0.2")
    dev = repo.device(did)
    assert zkdevice._is_hikvision(dev) is False
