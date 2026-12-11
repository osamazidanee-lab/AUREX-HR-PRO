"""100.13.0: الحماية — سلامة الملفات الموقّعة، التحديثات الموقّعة، إلغاء التراخيص عن بعد، ومنع التصحيح."""
import base64, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
pytest.importorskip("cryptography")
from cryptography.hazmat.primitives import serialization as S
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from zkdesk import protect, schema
from zkdesk.sqlsrv import Db


def _keypair():
    k = Ed25519PrivateKey.generate()
    pub = base64.b64encode(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)).decode()
    return k, pub


def test_integrity_manifest_detects_tamper(tmp_path, monkeypatch):
    k, pub = _keypair(); monkeypatch.setattr(protect, "UPDATE_PUB", pub)
    base = tmp_path
    files = {}
    for i in range(12):
        d = base / "zkdesk"; d.mkdir(exist_ok=True)
        f = d / ("m%d.cpython-311-x86_64-linux-gnu.so" % i); f.write_bytes(b"code%d" % i); files["zkdesk.m%d" % i] = str(f)
    m = protect.make_manifest(str(base), lambda b: base64.b64encode(k.sign(b)).decode())
    assert set(m["mods"]) == set(files)
    origin = lambda name: files.get(name)
    assert protect.check_integrity(m, origin=origin) == (True, "ok")
    open(files["zkdesk.m3"], "wb").write(b"patched")                       # تعديل وحدة
    ok, why = protect.check_integrity(m, origin=origin); assert not ok and "معدّلة" in why
    open(files["zkdesk.m3"], "wb").write(b"code3")
    ok, why = protect.check_integrity(m, origin=lambda n: files[n].replace(".so", ".py") if n == "zkdesk.m5" else files[n])
    assert not ok and "مستبدلة" in why                                     # استبدال بكود Python
    bad = dict(m, mods=dict(m["mods"], **{"zkdesk.m0": "0" * 64}))
    assert protect.check_integrity(bad, origin=origin)[1] == "توقيع سلامة البرنامج غير صحيح"   # تزوير البصمات
    assert not protect.check_integrity(m, pub=Ed25519PrivateKey.generate().public_key(), origin=origin)[0]


def test_startup_guard_dev_mode_and_debugger(monkeypatch):
    assert protect.startup_guard() == (True, "dev")
    monkeypatch.setattr(protect.sys, "frozen", True, raising=False)
    monkeypatch.setattr(protect, "debugger_attached", lambda: True)
    assert not protect.startup_guard()[0]


def test_signed_update_manifest(monkeypatch):
    from zkdesk import selfupdate
    k, pub = _keypair(); monkeypatch.setattr(protect, "UPDATE_PUB", pub)
    m = {"version": "999.0.0", "url": "https://x/a.exe", "sha256": "AB" * 32, "notes": "n"}
    m["sig"] = base64.b64encode(k.sign(protect.manifest_payload(m))).decode()
    assert protect.verify_update(m)
    assert not protect.verify_update(dict(m, url="https://evil/a.exe"))
    assert not protect.verify_update(dict(m, sha256="00" * 32))

    class R:
        def __init__(self, d): self.d = d
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps(self.d).encode()
    monkeypatch.setattr(selfupdate, "MANIFEST_URL", "https://x/latest.json")
    monkeypatch.setattr(selfupdate.urllib.request, "urlopen", lambda *a, **kw: R(m))
    assert selfupdate.check("1.0.0")["version"] == "999.0.0"
    monkeypatch.setattr(selfupdate.urllib.request, "urlopen", lambda *a, **kw: R(dict(m, url="https://evil/a.exe")))
    assert selfupdate.check("1.0.0") is None and "غير موقّع" in selfupdate.LAST_ERROR


def test_update_repo_is_public_releases_repo():
    from zkdesk import selfupdate
    assert selfupdate.MANIFEST_URL.endswith("AUREX-HR-PRO-Releases/main/latest.json")


def test_remote_revocation(monkeypatch):
    from zkapp import licformat as lf
    k = Ed25519PrivateKey.generate(); pub = k.public_key()
    db = Db.sqlite(); schema.create(db)

    def doc(serials, ts):
        return {"serials": serials, "ts": ts, "sig": base64.b64encode(k.sign(lf.revoked_payload(serials, ts))).decode()}
    d1 = doc(["AAAA1111BBBB2222"], "2026-12-11T10:00:00")
    assert protect.check_revoked(db, "aaaa1111bbbb2222", pub, d1)
    assert not protect.check_revoked(db, "CCCC", pub, d1)
    forged = dict(d1, serials=["CCCC"])                                     # تزوير القائمة
    assert protect.parse_revoked(forged, pub) is None
    # بلا إنترنت: تُستعمل آخر قائمة صالحة محفوظة؛ وقائمة أقدم لا تحل محل الأحدث
    assert protect.check_revoked(db, "AAAA1111BBBB2222", pub, {"bad": 1})
    old = doc([], "2026-01-01T00:00:00")
    protect.check_revoked(db, "X", pub, old)
    assert protect.check_revoked(db, "AAAA1111BBBB2222", pub, {"x": 0})


def test_licensing_blocks_revoked(tmp_path, monkeypatch):
    from zkdesk import licensing
    db = Db.sqlite(); schema.create(db)
    lc = licensing.Licensing(db, str(tmp_path / "license.dat"))
    open(lc.path, "w").write("CODE")
    lc._put("react_epoch", licensing.REACTIVATION_EPOCH)
    monkeypatch.setattr(licensing.lic, "parse", lambda t: (True, "ok", {"serial": "S1", "features": [], "exp": None}))
    assert lc.status()[0]
    monkeypatch.setattr(licensing.protect if hasattr(licensing, "protect") else protect, "check_revoked", lambda db, s, p, d=None: s == "S1")
    monkeypatch.setattr(licensing.lic, "_pub", lambda: None)
    assert lc.check_revoked()
    ok, msg = lc.status()
    assert not ok and "أُلغي" in msg and not os.path.exists(lc.path)


def test_manager_revoked_doc_verifies(tmp_path, monkeypatch):
    pytest.importorskip("flask")
    from zkapp import licformat as lf
    from zkmanager import store
    k = Ed25519PrivateKey.generate()
    v = store.Vault.__new__(store.Vault) if hasattr(store, "Vault") else None
    if v is None:
        pytest.skip("no Vault class")
    v.priv, v.reg, v.opened = k, {"customers": [], "log": [], "revoked": ["S2", "S1"]}, 9e18
    v._need = lambda: None
    d = v.revoked_doc()
    assert protect.parse_revoked(d, k.public_key()) == {"S1", "S2"}


def test_incidents_and_security_alert(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    from zkdesk import health, tgreport
    from zkdesk.repo import Repo
    protect.record_incident("محاولة تفعيل بكود غير صالح")
    protect.record_incident("منع تشغيل البرنامج: وحدة معدّلة")
    inc = protect.take_incidents()
    assert len(inc) == 2 and protect.take_incidents() == []
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); sent = []
    monkeypatch.setattr(tgreport, "conf", lambda repo: {"token": "t", "chat": "c"})
    monkeypatch.setattr(tgreport, "send", lambda tok, chat, text, opener=None: sent.append(text))
    assert health.security_alert(r, inc) and "تنبيه أمني" in sent[0] and "وحدة معدّلة" in sent[0]
