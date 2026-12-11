"""100.15.2: إصلاحات المراجعة — النسخ الاحتياطي، بوابة كود المالك، الخلفية لكل جهاز، الترخيص لكل جهاز، الأرشفة،
النسخة الواحدة، وإعادة التشغيل."""
import base64
import os
import sys
from datetime import date, timedelta
from types import SimpleNamespace as NS

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import backup, health, licensing, protect, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db
from zkapp import licformat as lf


def _repo(key):
    db = Db.sqlite(); schema.create(db); return Repo(db, key)


def _qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


# ------------------------------------------------------------------ 1) النسخ: حقول البنك والعقود بمفتاح قاعدة مختلف
def test_backup_restores_bank_fields_and_contracts_on_other_key(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    a = _repo(b"A" * 32)
    eid = a.add_employee(code="1", name_ar="أحمد", phone="0599", bank_account="PS12345", bank_iban="IBAN99", wallet_no="W1")
    a.save_contract(None, emp_id=eid, no="C1", salary=500)
    blob = backup.make(a, "pw")
    b = _repo(b"B" * 32)
    assert backup.restore(b, blob, "pw") >= 2
    e = b.employees()[0]
    assert (e["bank_account"], e["bank_iban"], e["wallet_no"], e["phone"]) == ("PS12345", "IBAN99", "W1", "0599")
    cs = b.contracts()
    assert len(cs) == 1 and cs[0]["no"] == "C1" and float(cs[0]["salary"]) == 500
    # قسم العقود وحده
    assert backup.restore(b, backup.make(a, "pw", backup.SECTIONS["contracts"]), "pw", backup.SECTIONS["contracts"]) == 1


def test_old_backup_without_contracts_still_restores(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    a = _repo(b"A" * 32); a.add_employee(code="1", name_ar="أ")
    data = backup.dump(a, [t for t in backup.TABLES if t != "contracts"])   # نسخة أقدم بلا جدول العقود
    old_blob = backup.seal(data, "pw")
    b = _repo(b"B" * 32); eb = b.add_employee(code="9", name_ar="ب"); b.save_contract(None, emp_id=eb, no="KEEP", salary=1)
    backup.restore(b, old_blob, "pw")
    assert [e["code"] for e in b.employees()] == ["1"]
    assert [c["no"] for c in b.contracts()] == ["KEEP"]                    # لم يُمسح ما ليس في النسخة


# ------------------------------------------------------------------ 2) لا ملف فارغ عند فشل النسخ
def test_failed_backup_leaves_no_empty_file(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    r = _repo(b"A" * 32); r.set_backup_pw("pw-1")
    import datetime as _dt
    fixed = _dt.datetime(2026, 12, 11, 10, 30, 15)
    monkeypatch.setattr(backup, "datetime", type("D", (), {"now": staticmethod(lambda: fixed), "fromtimestamp": _dt.datetime.fromtimestamp}))
    good = backup.auto_backup(r)
    assert good.endswith("ZK-auto-20261211-103015.zkbak") and os.path.getsize(good) > 0
    before = open(good, "rb").read()

    def boom(*a, **k):
        raise RuntimeError("db down")
    monkeypatch.setattr(backup, "make", boom)
    with pytest.raises(RuntimeError):
        backup.auto_backup(r)                                               # نفس الثانية = نفس الاسم
    assert open(good, "rb").read() == before                               # النسخة السابقة لم تُقطع
    assert not [x for x in os.listdir(backup.backup_dir()) if x.endswith(".tmp")]
    assert len(backup.list_backups()) == 1

    _qapp()
    from zkdesk.gui import pages, sys_pages
    monkeypatch.setattr(pages, "SYNC", True)
    with pytest.raises(RuntimeError):
        sys_pages.do_backup(None, r, None, "all", "admin")
    assert len(backup.list_backups()) == 1 and not [x for x in os.listdir(backup.backup_dir()) if x.endswith(".tmp")]


# ------------------------------------------------------------------ 3) بوابة كود المالك عند أول تشغيل
def test_first_run_with_local_sql_server_requires_owner_code(tmp_path, monkeypatch):
    _qapp()
    from PySide6.QtWidgets import QDialog
    from zkdesk import sqlsrv
    from zkdesk.gui import app as gui, syscenter
    monkeypatch.setattr(gui, "CONN_FILE", str(tmp_path / "conn.json"))
    monkeypatch.setattr(gui, "DBKEY_FILE", str(tmp_path / "dbkey.json"))
    monkeypatch.setitem(gui._OWNER_GATE, "ok", None)
    txt = lambda v: NS(text=lambda: v)

    class FakeUnlock:
        MAX_FAILS = 5
        def __init__(self, first, db_path=None):
            self.pw, self.pw2, self.server = txt("Very-Str0ng-Passw0rd!"), txt("Very-Str0ng-Passw0rd!"), txt("")
            self.remember_pw = NS(isChecked=lambda: False)
        def exec(self): return QDialog.Accepted
    calls = []
    monkeypatch.setattr(gui, "UnlockDialog", FakeUnlock)
    monkeypatch.setattr(gui, "msg", lambda *a, **k: calls.append("msg"))
    monkeypatch.setattr(sqlsrv, "detect_server", lambda want: (".\\SQLEXPRESS", None))
    monkeypatch.setattr(sqlsrv, "provision", lambda *a, **k: calls.append("provision"))
    monkeypatch.setattr(syscenter, "require_owner_code", lambda *a, **k: calls.append("gate") or False)
    db, key = gui.start_db(None)
    assert "provision" not in calls and calls.count("gate") == 1
    assert db.kind == "sqlite" and gui.netsys.role(gui.CONN_FILE) == "single"

    # بالكود: يُجهَّز SQL Server
    os.remove(gui.CONN_FILE); os.remove(gui.DBKEY_FILE); calls.clear()
    monkeypatch.setitem(gui._OWNER_GATE, "ok", None)
    monkeypatch.setattr(syscenter, "require_owner_code", lambda *a, **k: calls.append("gate") or True)

    def prov(sv, name, key, conn):
        calls.append("provision"); sqlsrv.provision_local(conn)
    monkeypatch.setattr(sqlsrv, "provision", prov)
    gui.start_db(None)
    assert calls == ["gate", "provision"]


# ------------------------------------------------------------------ 4+5) الخلفية لكل جهاز
def test_background_setting_is_per_machine(monkeypatch):
    from zkapp import license as lic
    from zkdesk.gui import bgmode
    r = _repo(b"K" * 32)
    monkeypatch.setattr(lic, "machine_id", lambda: "MAIN-0000-0001")
    r.set_setting("run_bg", "1")                                           # المفتاح المشترك القديم (100.15.0)
    assert bgmode.wanted(r, "main") and bgmode.wanted(r, "single")         # ترحيل: يُحترم على الرئيسي/المنفرد
    bgmode.set_wanted(r, True, "boss")
    monkeypatch.setattr(lic, "machine_id", lambda: "BRAN-0000-0002")
    assert not bgmode.wanted(r, "branch") and not bgmode.is_set(r)        # الفرعي لا يتفعّل من المفتاح المشترك
    bgmode.set_wanted(r, False)                                            # الفرعي يلغيها عنده فقط
    monkeypatch.setattr(lic, "machine_id", lambda: "MAIN-0000-0001")
    assert bgmode.wanted(r, "main")
    bgmode.set_wanted(r, False); assert not bgmode.wanted(r, "main")
    monkeypatch.setattr(lic, "machine_id", lambda: "BRAN-0000-0002")
    bgmode.set_wanted(r, True, "x"); assert bgmode.wanted(r, "branch")     # تفعيل يدوي على الفرعي نفسه
    # فحص النظام يقرأ إعداد هذا الجهاز
    D = NS(kind="sqlite")
    r2 = _repo(b"K" * 32); r2.set_setting("run_bg", "1")
    def keys(role):                                                    # بند نظام التشغيل يظهر على ويندوز فقط
        return [i["key"] for i in health.server_bg_items(D, r2.setting, autostart=True, role=role) if i["key"] != "os"]
    assert keys("branch") == []
    assert keys("main")[0] == "bg_mode"


def test_background_user_only_active_admin(monkeypatch):
    from zkapp import license as lic
    from zkdesk.gui import bgmode
    monkeypatch.setattr(lic, "machine_id", lambda: "MAIN-0000-0001")
    r = _repo(b"K" * 32)
    r.add_user("viewer1", "مشاهد", "Str0ng-Passw0rd!x", "viewer", "")
    assert bgmode.background_user(r.db, r.setting) is None                # لا مدير فعّال = لا دخول تلقائي
    r.add_user("old", "مدير قديم", "Str0ng-Passw0rd!x", "admin", "*")
    r.add_user("boss", "مدير", "Str0ng-Passw0rd!x", "admin", "*")
    r.db.x("UPDATE users SET active=0 WHERE username='old'")
    assert bgmode.background_user(r.db, r.setting)["username"] == "boss"
    bgmode.set_wanted(r, True, "old")
    assert bgmode.background_user(r.db, r.setting)["username"] == "boss"  # المسمّى معطَّل → أول مدير فعّال


# ------------------------------------------------------------------ 6) الترخيص: الساعة والإلغاء لكل جهاز
def _dev(monkeypatch, db, d, name, now, seen):
    monkeypatch.setattr(licensing.lic, "machine_id", lambda: "MID-" + name)
    monkeypatch.setattr(licensing.lic, "_file_seen", lambda: seen[name])
    monkeypatch.setattr(licensing.lic, "_touch_seen", lambda n: seen.__setitem__(name, n))
    monkeypatch.setattr(licensing.time, "time", lambda: now)
    lc = licensing.Licensing(db, os.path.join(d, name + ".dat"))
    if not os.path.exists(lc.path):
        open(lc.path, "w").write("X")
    return lc


def test_future_clock_on_one_pc_does_not_lock_others(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    monkeypatch.setattr(licensing.lic, "parse", lambda t: (True, "ok", {"serial": "S", "features": [], "exp": None}))
    db = Db.sqlite(); schema.create(db)
    licensing.Licensing(db, str(tmp_path / "x"))._put("react_epoch", licensing.REACTIVATION_EPOCH)
    seen = {"A": 0, "B": 0}
    T = 1_800_000_000
    assert _dev(monkeypatch, db, str(tmp_path), "A", T, seen).status()[0]
    assert _dev(monkeypatch, db, str(tmp_path), "B", T + 3 * 86400, seen).status()[0]
    assert _dev(monkeypatch, db, str(tmp_path), "A", T + 600, seen).status()[0]
    # إرجاع ساعة الجهاز نفسه ما زال مكشوفاً
    ok, m = _dev(monkeypatch, db, str(tmp_path), "B", T, seen).status()
    assert not ok and "تاريخ" in m


def test_unrevoke_clears_flag_and_is_per_machine(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    k = Ed25519PrivateKey.generate(); pub = k.public_key()

    def doc(serials, ts):
        return {"serials": serials, "ts": ts, "sig": base64.b64encode(k.sign(lf.revoked_payload(serials, ts))).decode()}
    S = "AAAA1111BBBB2222"
    db = Db.sqlite(); schema.create(db)
    monkeypatch.setattr(licensing.lic, "parse", lambda t: (True, "ok", {"serial": S, "features": [], "exp": None}))
    monkeypatch.setattr(licensing.lic, "_pub", lambda: pub)
    monkeypatch.setattr(licensing.lic, "machine_id", lambda: "MID-A")
    lc = licensing.Licensing(db, str(tmp_path / "license.dat"))
    open(lc.path, "w").write("CODE"); lc._put("react_epoch", licensing.REACTIVATION_EPOCH)
    assert lc.status()[0]
    assert lc.check_revoked(doc([S], "2026-12-11T10:00:00"))
    assert lc._get("lic_revoked@MID-A") == S and lc._get("lic_revoked", "") == ""
    assert not lc.check_revoked(doc([], "2026-12-11T11:00:00"))           # المالك أعاد الترخيص
    assert lc._get("lic_revoked@MID-A") == ""
    assert lc.status()[0] and os.path.exists(lc.path)


# ------------------------------------------------------------------ 7) قائمة إلغاء أقدم لا تُستعمل
def test_older_signed_revocation_list_is_ignored():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    k = Ed25519PrivateKey.generate(); pub = k.public_key()

    def doc(serials, ts):
        return {"serials": serials, "ts": ts, "sig": base64.b64encode(k.sign(lf.revoked_payload(serials, ts))).decode()}
    db = Db.sqlite(); schema.create(db)
    S = "AAAA1111BBBB2222"
    assert protect.check_revoked(db, S, pub, doc([S], "2026-12-11T10:00:00"))
    assert protect.check_revoked(db, S, pub, doc([], "2026-01-01T00:00:00"))   # إعادة إرسال قائمة قديمة فارغة
    assert not protect.check_revoked(db, S, pub, doc([], "2026-12-12T00:00:00"))


# ------------------------------------------------------------------ 8) فحص الإلغاء والنافذة مخفية (وضع السيرفر)
def test_health_tick_checks_license_while_hidden(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    monkeypatch.setenv("AUREX_NO_CONFIRM", "1")
    qa = _qapp()
    from zkdesk.gui import app as gui, pages, theme
    monkeypatch.setattr(pages, "SYNC", True)
    theme.apply(qa)
    r = _repo(bytes(range(32))); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")
    calls = []

    class FakeLic:
        info = {"features": ["hr"], "customer": "x", "exp": None}
        def limits(self): return (0, 0)
        def has(self, f): return True
        def check_revoked(self): calls.append("revoked"); return True
        def status(self): calls.append("status"); return True, ""
    monkeypatch.setattr(health, "quick_alerts", lambda repo: calls.append("quick") or [])
    w = gui.MainWindow(r, FakeLic(), {"id": 1, "username": "admin", "full_name": "مدير", "role": "admin", "perms": "*"})
    try:
        w.hide(); assert not w.isVisible()                               # مخفية بالأيقونة (وضع السيرفر المقفل)
        w._health_tick()
        assert calls == ["revoked"]                                        # الإلغاء يُفحص، والفحص الكامل لا
    finally:
        w._backup_done = True; w._closing_restore = True; w.close()


# ------------------------------------------------------------------ 9) اسم الشركة على القسائم
def test_payslip_company_name_from_license_customer():
    from zkdesk.gui import pages
    r = _repo(b"K" * 32)
    assert pages.PayrollPage._company(NS(lc=NS(info={"customer": "شركة النور"}), repo=r)) == "شركة النور"
    r.set_setting("company_name", "شركة الإعدادات")
    assert pages.PayrollPage._company(NS(lc=NS(info=None), repo=r)) == "شركة الإعدادات"


# ------------------------------------------------------------------ 10) لصق كود مقتبس + كود «الغد» بتوقيت المالك
def test_extract_code_strips_quote_markers_and_sqlcode_tomorrow():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    k = Ed25519PrivateKey.generate(); pub = k.public_key()
    mid = "ABCD-EF01-2345"
    code = lf.make_sqlcode(k, mid, date.today())
    quoted = "> مرحباً\n> [ZK-SQL]\n> " + code + "\n>\n> شكراً"
    assert lf.extract_code(quoted, lf.TAG_SQL) == code
    assert lf.verify_sqlcode(quoted, pub, mid)
    tomorrow = lf.make_sqlcode(k, mid, date.today() + timedelta(days=1))
    assert lf.verify_sqlcode("[ZK-SQL]\n" + tomorrow, pub, mid)
    with pytest.raises(lf.LicError):
        lf.verify_sqlcode("[ZK-SQL]\n" + lf.make_sqlcode(k, mid, date.today() + timedelta(days=2)), pub, mid)
    with pytest.raises(lf.LicError):
        lf.verify_sqlcode("[ZK-SQL]\n" + lf.make_sqlcode(k, mid, date.today() - timedelta(days=2)), pub, mid)


# ------------------------------------------------------------------ 11) إعادة التشغيل بلا _MEIPASS2
def test_relaunch_env_and_args(monkeypatch):
    from zkdesk.gui import app as gui
    seen = {}
    monkeypatch.setattr("subprocess.Popen", lambda cmd, **kw: seen.update(cmd=cmd, env=kw["env"]))
    monkeypatch.setenv("_MEIPASS2", "C:/old")
    monkeypatch.setattr(sys, "argv", ["C:/AUREX/AUREX_HR_PRO.exe", "--background", "--netsetup=main"])
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    gui.relaunch(lambda a: not a.startswith("--netsetup"))
    assert seen["cmd"] == [sys.executable, "--background"]
    assert seen["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1" and "_MEIPASS2" not in seen["env"]
    monkeypatch.setattr(sys, "frozen", False)
    gui.relaunch()
    assert seen["cmd"] == [sys.executable, "C:/AUREX/AUREX_HR_PRO.exe", "--background", "--netsetup=main"]


# ------------------------------------------------------------------ 12) أرشفة البصمات
def test_archive_punches_atomic_and_repeatable():
    r = _repo(b"K" * 32)
    r.add_punches(1, [("1", "2020-01-01 08:00:00", 0, 0), ("1", "2020-02-01 08:00:00", 0, 0), ("1", "2026-01-01 08:00:00", 0, 0)])
    assert health.archive_punches(r.db, "2025-01-01") == 2
    r.add_punches(1, [("2", "2021-01-01 08:00:00", 0, 0)])
    assert health.archive_punches(r.db, "2025-01-01") == 1
    assert r.db.one("SELECT COUNT(*) AS c FROM punches_archive")["c"] == 3
    assert r.db.one("SELECT COUNT(*) AS c FROM punches")["c"] == 1
    assert health.archive_punches(r.db, "2025-01-01") == 0
    # أرشيف قديم أُنشئ بالطريقة السابقة (SELECT *) يبقى يعمل
    r2 = _repo(b"K" * 32)
    r2.db.x("CREATE TABLE punches_archive AS SELECT * FROM punches WHERE 0")
    r2.add_punches(1, [("1", "2020-01-01 08:00:00", 0, 0)])
    assert health.archive_punches(r2.db, "2025-01-01") == 1


# ------------------------------------------------------------------ 13) نسخة واحدة لكل مستخدم
def test_single_instance_guard(monkeypatch):
    qa = _qapp()
    from PySide6.QtCore import QDir
    from zkdesk.gui import app as gui
    name = "AUREX_TEST-%d" % os.getpid()
    assert "AUREX_HR_PRO-" in gui.instance_name()
    shown = []
    monkeypatch.setitem(gui._INSTANCE, "win", NS(show_from_tray=lambda: shown.append(1)))
    old = gui._INSTANCE.get("server")
    try:
        assert gui.single_instance(name) is True
        assert gui.single_instance(name) is False                          # نسخة ثانية: تطلب الإظهار وتخرج
        import time
        t0 = time.time()
        while not shown and time.time() - t0 < 5:
            qa.processEvents(); time.sleep(0.01)
        assert shown
        gui.release_single_instance()
        if os.name != "nt":                                                # اسم عالق من نسخة انهارت
            stale = os.path.join(QDir.tempPath(), name)
            open(stale, "w").close()
            assert gui.single_instance(name) is True
            gui.release_single_instance()
    finally:
        gui.release_single_instance(); gui._INSTANCE["server"] = old
