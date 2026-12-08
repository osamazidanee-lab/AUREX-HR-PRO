"""تأكيد أن الاتصال بجهاز البصمة يستخدم ترميز cp1256 (Windows-1256) لا UTF-8 الافتراضي في pyzk،
وإلا يُقصّ الاسم العربي أو يظهر مشوّهاً (حقل الاسم على الجهاز بايتات ثابتة، وcp1256 بايت واحد لكل حرف عربي)."""
from zkdesk import zkdevice


class FakeZK:
    captured = {}

    def __init__(self, ip, **kw):
        FakeZK.captured = dict(kw, ip=ip)

    def connect(self):
        return self


def test_factory_uses_cp1256_encoding(monkeypatch):
    import sys, types
    fake_mod = types.ModuleType("zk")
    fake_mod.ZK = FakeZK
    monkeypatch.setitem(sys.modules, "zk", fake_mod)
    dev = {"ip": "10.0.0.5", "port": "4370", "password": ""}
    zkdevice._conn(dev)
    assert FakeZK.captured.get("encoding") == "cp1256"
