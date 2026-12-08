"""منطق الإصدار 5: كود تفعيل واحد يُستعمل مرة، كلمة سر القاعدة، نسخ احتياطي مشفّر، ترخيص بملف."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from datetime import date, timedelta
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from zkapp import license as lic, licformat as lf, license_pub
from zkdesk import backup, consumed, crypto, dbpass, schema
from zkdesk.licensing import Licensing
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_CONSUMED_DIR", str(tmp_path / "pd")); monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path / "app"))
    k = Ed25519PrivateKey.generate()
    from cryptography.hazmat.primitives import serialization
    monkeypatch.setattr(license_pub, "PUBLIC_KEY", lf.b32(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)))
    db = Db.sqlite(); schema.create(db)
    return k, db, tmp_path


def test_single_use_code_and_reinstall(env):
    k, db, tmp = env
    mid = lic.machine_id()
    code = lf.make_activation(k, mid, date.today() + timedelta(days=30), ["hr"], 5, 1, "عميل")
    lc = Licensing(db, str(tmp / "app" / "license.dat"))
    assert lc.status()[0] is False
    assert lc.activate(code)[0] is True and lc.has("hr") and lc.info["serial"]
    assert Licensing(db, lc.path).status()[0] is True                    # يبقى مفعّلاً بعد إعادة التشغيل
    os.remove(lc.path)                                                  # = حذف البرنامج (المزيل يحذف license.dat)
    lc2 = Licensing(db, lc.path); assert lc2.status()[0] is False
    ok, m = lc2.activate(code); assert not ok and "استُعمل" in m          # الكود القديم مرفوض
    code2 = lf.make_activation(k, mid, None, ["hr"], 0, 0, "عميل")
    assert lc2.activate(code2)[0] is True                                # كود جديد يعمل
    assert Licensing(db, lc.path).status()[0] is True


def test_wrong_machine_and_garbage(env):
    k, db, tmp = env
    lc = Licensing(db, str(tmp / "l.dat"))
    assert not lc.activate(lf.make_activation(k, "AAAA-BBBB-CCCC", None, ["hr"]))[0]
    assert not lc.activate("garbage")[0] and not lc.activate("")[0]
    assert not os.path.exists(lc.path)


def test_consumed_tamper_ignored(env, tmp_path):
    k, db, tmp = env
    mid = lic.machine_id(); consumed.mark(mid, "AABBCCDD00112233"); assert consumed.is_used(mid, "AABBCCDD00112233")
    assert not consumed.is_used("0000-0000-0001", "AABBCCDD00112233")        # مربوط برقم الجهاز
    f = consumed._file(); open(f, "a").write("1122334455667788:000000000000\n"); assert not consumed.is_used(mid, "1122334455667788")


def test_dbpass_roundtrip(tmp_path):
    p = str(tmp_path / "dbkey.json")
    key = dbpass.create(p, "secret1")
    assert dbpass.unlock(p, "secret1") == key
    with pytest.raises(crypto.BadKey):
        dbpass.unlock(p, "wrong")
    with pytest.raises(ValueError):
        dbpass.create(str(tmp_path / "x.json"), "abc")
    dbpass.change(p, "secret1", "newpass9"); assert dbpass.unlock(p, "newpass9") == key
    with pytest.raises(crypto.BadKey):
        dbpass.unlock(p, "secret1")


def mkrepo(key):
    db = Db.sqlite(); schema.create(db); return Repo(db, key)


def test_backup_restore_across_keys(tmp_path):
    r = mkrepo(bytes(range(32)))
    did = r.add_department("المحاسبة"); sid = r.add_shift("ص")
    e = r.add_employee(code="7", name_ar="سارة", phone="0599", hourly_rate=15, salary_type="hourly", dept_id=did, shift_id=sid)
    r.add_loan(e, 600, 100, "2026-11"); r.add_adjustment(e, "2026-11", "bonus", 0, 50, "n"); r.add_punches(0, [("7", "2026-11-02 08:00:00", 0, 0)], "manual")
    r.set_setting("company", "شركة الاختبار"); r.audit("admin", "x")
    blob = backup.make(r, "pw-1")
    assert b"0599" not in blob and "سارة".encode() not in blob                                 # مشفّر
    r2 = mkrepo(bytes(range(1, 33)))                                                     # قاعدة بمفتاح مختلف
    n = backup.restore(r2, blob, "pw-1"); assert n >= 6
    e2 = r2.employees()[0]
    assert e2["phone"] == "0599" and e2["hourly_rate"] == 15 and r2.setting("company") == "شركة الاختبار"
    assert r2.loans()[0]["amount"] == 600 and r2.db.one("SELECT COUNT(*) c FROM punches")["c"] == 1
    assert r2.db.one("SELECT amount FROM adjustments")["amount"].startswith("enc1:")        # أُعيد تشفيرها بمفتاح القاعدة الجديدة
    with pytest.raises(backup.BackupError):
        backup.restore(r2, blob, "bad")
    with pytest.raises(backup.BackupError):
        backup.restore(r2, b"junk" * 20, "pw-1")
    bad = bytearray(blob); bad[-5] ^= 1
    with pytest.raises(backup.BackupError):
        backup.restore(r2, bytes(bad), "pw-1")


def test_partial_restore_and_auto_backup(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    r = mkrepo(bytes(range(32))); r.add_employee(code="1", name_ar="أ"); r.add_employee(code="2", name_ar="ب")
    blob = backup.make(r, "p", backup.SECTIONS["employees"])
    r.db.x("DELETE FROM employees WHERE code=?", ("2",)); r.add_department("قسم")
    assert backup.restore(r, blob, "p", backup.SECTIONS["employees"]) == 2
    assert len(r.employees()) == 2 and len(r.departments()) == 1                       # الأقسام لم تُمسّ
    r.set_backup_pw("Zq-secret-9"); assert r.backup_pw() == "Zq-secret-9" and "secret" not in str(r.db.one("SELECT v FROM meta WHERE k='bkpw'"))
    for i in range(12):
        monkeypatch.setattr(backup, "datetime", type("D", (), {"now": staticmethod(lambda i=i: __import__("datetime").datetime(2026, 1, 1 + i, 10)), "fromtimestamp": __import__("datetime").datetime.fromtimestamp}))
        backup.auto_backup(r)
    assert len([x for x in os.listdir(backup.backup_dir()) if x.startswith("ZK-auto-")]) == 10
    assert backup.list_backups()
