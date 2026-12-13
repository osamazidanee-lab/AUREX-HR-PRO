"""100.29.2 — مراجعة أمنية (الجزء A): اختبارات تمنع رجوع الثغرات التي أُصلحت.

1) تحديث الأجهزة الفرعية من القاعدة المشتركة يحتاج توقيع Ed25519 بمفتاح التحديثات (لا يكفي وجود السجل والبصمة).
2) التنزيل في مجلد مؤقت خاص + إعادة فحص البصمة لحظة التشغيل.
3) الاسترجاع من نسخة احتياطية بيد غير المدير لا يمس المستخدمين/سجل التدقيق/الإعدادات، وأسماء الأعمدة معرّفات فقط.
4) صلاحية «المستخدمون» وحدها لا تسمح بترقية أحد لمدير نظام أو تعديل حساب مدير أو منح صلاحيات لا يملكها صاحبها.
5) كود المالك [ZK-SQL] لاسترجاع حساب المدير يُستعمل مرة واحدة ولا يُقبل كود فتح إدارة SQL المحفوظ.
6) دخول الشبكة (لوحة المدير/ربط الجوال) يحترم قفل الحساب وساعات الدخول، ولا يكشف وجود الاسم بزمن الرد."""
import base64, hashlib, json, os, sys
from datetime import date, datetime, timedelta
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from cryptography.hazmat.primitives import serialization as _s
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from zkapp import licformat as lf, security
from zkdesk import backup, netsys, perms, protect, pwreset, schema, selfupdate
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY); return r


@pytest.fixture
def upd_key(monkeypatch):
    k = Ed25519PrivateKey.generate()
    monkeypatch.setattr(protect, "UPDATE_PUB", base64.b64encode(k.public_key().public_bytes(_s.Encoding.Raw, _s.PublicFormat.Raw)).decode())
    return k


def _sign(k, version, url, sha):
    return base64.b64encode(k.sign(protect.manifest_payload({"version": version, "url": url, "sha256": sha}))).decode()


def _exe(tmp_path, name="AUREX_HR_PRO_Setup_100.30.0.exe"):
    p = tmp_path / name; p.write_bytes(b"MZ" + os.urandom(4000))
    return p, hashlib.sha256(p.read_bytes()).hexdigest()


# ---------------------------------------------------------------- 1) تحديث الفروع موقّع فقط
def test_branch_rejects_unsigned_row_planted_in_db(tmp_path, upd_key):
    """المهاجم يملك الكتابة بالقاعدة المشتركة: يزرع مثبّتاً بصمته صحيحة ورقم نسخة أعلى و«إلزامي» — يجب أن يُرفض."""
    r = mk(); netsys.ensure_table(r.db)
    evil = b"MZ-evil-payload" * 100
    r.db.x("INSERT INTO net_update(id, version, sha256, notes, size, published, forced, data) VALUES(1,?,?,?,?,?,?,?)",
           ("999.0.0", hashlib.sha256(evil).hexdigest(), "", len(evil), "2026-12-13 10:00:00", 1, evil))
    assert netsys.update_info(r.db)["signed"] is False
    assert netsys.branch_needs_update(r.db, "100.29.0") is None                    # لا نافذة تحديث (ولا عدّ تنازلي إلزامي)
    with pytest.raises(ValueError):
        netsys.fetch_update(r.db, str(tmp_path / "dl"))
    assert not (tmp_path / "dl").exists() or not any(os.scandir(tmp_path / "dl"))


def test_branch_rejects_forged_signature_and_swapped_fields(tmp_path, upd_key):
    r = mk(); netsys.ensure_table(r.db)
    exe, sha = _exe(tmp_path); url = "https://example.invalid/a.exe"
    good = _sign(upd_key, "100.30.0", url, sha)
    with pytest.raises(ValueError):                                                 # الرئيسي نفسه لا ينشر غير الموقّع
        netsys.publish_update(r.db, str(exe), "100.30.0", sha)
    other = Ed25519PrivateKey.generate()
    with pytest.raises(ValueError):                                                 # موقّع بمفتاح آخر
        netsys.publish_update(r.db, str(exe), "100.30.0", sha, url=url, sig=_sign(other, "100.30.0", url, sha))
    netsys.publish_update(r.db, str(exe), "100.30.0", sha, "n", url=url, sig=good)
    # تعديل رقم النسخة أو الرابط بالقاعدة يكسر التوقيع
    r.db.x("UPDATE net_update SET version='101.0.0' WHERE id=1")
    assert netsys.branch_needs_update(r.db, "100.29.0") is None
    with pytest.raises(ValueError):
        netsys.fetch_update(r.db, str(tmp_path / "dl"))
    # استبدال الملف ببصمة جديدة مع إبقاء التوقيع القديم
    r.db.x("UPDATE net_update SET version='100.30.0', data=?, sha256=? WHERE id=1", (b"MZ-other", hashlib.sha256(b"MZ-other").hexdigest()))
    with pytest.raises(ValueError):
        netsys.fetch_update(r.db, str(tmp_path / "dl"))


def test_branch_accepts_signed_into_private_folder(tmp_path, upd_key):
    r = mk(); netsys.ensure_table(r.db)
    exe, sha = _exe(tmp_path); url = "https://example.invalid/a.exe"
    netsys.publish_update(r.db, str(exe), "100.30.0", sha, "", True, url=url, sig=_sign(upd_key, "100.30.0", url, sha))
    info = netsys.branch_needs_update(r.db, "100.29.0")
    assert info and info["signed"] and info["forced"] and info["version"] == "100.30.0"
    a = netsys.fetch_update(r.db, str(tmp_path / "dl")); b = netsys.fetch_update(r.db, str(tmp_path / "dl"))
    assert open(a, "rb").read() == exe.read_bytes() and os.path.dirname(a) != os.path.dirname(b)   # مجلد جديد لكل تنزيل
    assert os.path.dirname(os.path.dirname(a)) == str(tmp_path / "dl")


def test_ensure_table_upgrades_old_net_update(upd_key):
    db = Db.sqlite()
    db.x("CREATE TABLE net_update(id INTEGER PRIMARY KEY, version TEXT NOT NULL, sha256 TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', "
         "size INTEGER NOT NULL DEFAULT 0, published TEXT NOT NULL DEFAULT '', forced INTEGER NOT NULL DEFAULT 0, data BLOB)")
    db.x("INSERT INTO net_update(id, version, sha256, data) VALUES(1,'100.1.0','00',x'00')")
    netsys.ensure_table(db)
    cols = {r["name"] for r in db.q("PRAGMA table_info(net_update)")}
    assert {"url", "sig"} <= cols
    assert netsys.update_info(db)["signed"] is False and db.one("SELECT version FROM net_update")["version"] == "100.1.0"


def test_auto_publish_carries_signature(tmp_path, upd_key):
    r = mk(); netsys.ensure_table(r.db)
    exe, sha = _exe(tmp_path); url = "https://example.invalid/a.exe"
    raw = {"version": "100.30.0", "url": url, "sha256": sha, "sig": _sign(upd_key, "100.30.0", url, sha), "notes": "x"}
    assert netsys.auto_publish(r.db, "100.30.0", check=lambda v: raw, download=lambda pick: str(exe)) == "100.30.0"
    assert netsys.update_info(r.db)["signed"] and netsys.fetch_update(r.db, str(tmp_path / "dl"))


def test_find_signed_for_manual_publish(tmp_path, upd_key):
    exe, sha = _exe(tmp_path); url = "https://example.invalid/a.exe"
    leg_exe, leg_sha = _exe(tmp_path, "AUREX_HR_PRO_Setup_100.30.0_2016.exe")
    doc = {"version": "100.30.0", "url": url, "sha256": sha, "sig": _sign(upd_key, "100.30.0", url, sha),
           "legacy": {"version": "100.30.0", "url": url + "2", "sha256": leg_sha, "sig": _sign(upd_key, "100.30.0", url + "2", leg_sha)}}
    assert netsys.find_signed(sha, [doc])["slot"] == 1
    assert netsys.find_signed(leg_sha, [doc])["slot"] == netsys.LEGACY_SLOT
    assert netsys.find_signed("ab" * 32, [doc]) is None
    bad = dict(doc, sig=_sign(Ed25519PrivateKey.generate(), "100.30.0", url, sha))
    assert netsys.find_signed(sha, [bad]) is None


# ---------------------------------------------------------------- 2) التحديث عبر الإنترنت: مجلد خاص + فحص قبل التشغيل
def test_selfupdate_private_dir_and_recheck_before_run(tmp_path, monkeypatch):
    data = b"MZ installer bytes"; sha = hashlib.sha256(data).hexdigest()

    class R:
        headers = {"Content-Length": str(len(data))}
        sent = False

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=0):
            if self.sent:
                return b""
            self.sent = True
            return data
    monkeypatch.setattr(selfupdate.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(selfupdate.urllib.request, "urlopen", lambda *a, **k: R())
    p = selfupdate.download({"url": "https://x/f.exe", "sha256": sha, "version": "100.30.0/../../evil"})
    assert os.path.dirname(os.path.dirname(p)) == str(tmp_path) and "/" not in os.path.basename(p) and "\\" not in os.path.basename(p)
    ran = []
    monkeypatch.setattr(selfupdate.sys, "platform", "win32")
    monkeypatch.setattr(selfupdate.subprocess, "Popen", lambda *a, **k: ran.append(a))
    monkeypatch.setattr(selfupdate.os, "_exit", lambda c: ran.append("exit"))
    open(p, "wb").write(b"MZ swapped after verification")                         # استبدال بعد التحقق
    with pytest.raises(selfupdate.UpdateError):
        selfupdate.install_and_restart(p)
    assert ran == []
    open(p, "wb").write(data)
    selfupdate.install_and_restart(p)
    assert ran and ran[-1] == "exit"


# ---------------------------------------------------------------- 3) الاسترجاع بيد غير المدير
def _crafted_backup(repo, pw, extra_users=(), cfg=()):
    d = backup.dump(repo)
    d["tables"]["users"] = list(d["tables"]["users"]) + list(extra_users)
    d["tables"]["audit"] = []
    d["cfg"] = list(d["cfg"]) + list(cfg)
    return backup.seal(d, pw)


def test_non_admin_restore_cannot_plant_admin_or_wipe_audit(tmp_path):
    r = mk()
    r.add_user("boss", "مدير", "Kq7-Wzt-9182", "admin", "*")
    r.add_user("ops", "نسخ", "Lm4-Rty-5521", "custom", "backup")
    r.audit("boss", "عملية مهمة")
    r.add_employee(code="7", name_ar="س", phone="059")
    evil_admin = dict(backup.dump(r)["tables"]["users"][0])
    evil_admin.update(id=999, username="evil", pass_hash=security.hash_pw("Evil-Pass-1"), role="admin", perms="*")
    blob = _crafted_backup(r, "mine", [evil_admin], [{"k": "cfg_pw_resets", "v": "{}"}, {"k": "sec_tg_token", "v": "planted"}])
    n_users = len(r.users())
    r.db.x("DELETE FROM employees")
    assert backup.restore(r, blob, "mine", admin=False) >= 1
    assert len(r.users()) == n_users and not r.db.one("SELECT id FROM users WHERE username='evil'")
    assert any("عملية مهمة" in a["what"] for a in r.audit_list())
    assert not r.db.one("SELECT k FROM meta WHERE k='sec_tg_token'")
    assert r.employees()[0]["phone"] == "059"
    with pytest.raises(backup.BackupError):
        backup.restore(r, blob, "mine", tables=["users"], admin=False)
    # المدير يسترجع كل شيء كما كان (السلوك القديم) — لكن لا مفاتيح خارج cfg_
    backup.restore(r, blob, "mine")
    assert r.db.one("SELECT id FROM users WHERE username='evil'") and not r.db.one("SELECT k FROM meta WHERE k='sec_tg_token'")


def test_restore_rejects_sql_in_column_names():
    r = mk(); r.add_employee(code="1", name_ar="أ")
    d = backup.dump(r, ["employees"])
    d["tables"]["employees"] = [{"id": 5, "code": "9", "name_ar) VALUES(1,1); DROP TABLE users; --": "x"}]
    with pytest.raises(backup.BackupError):
        backup.restore(r, backup.seal(d, "p"), "p", ["employees"])
    assert r.db.q("SELECT id FROM users") is not None and len(r.employees()) == 1


def test_do_restore_uses_db_role(tmp_path, monkeypatch):
    from zkdesk.gui import sys_pages
    r = mk(); r.add_user("boss", "مدير", "Kq7-Wzt-9182", "admin", "*"); r.add_user("ops", "نسخ", "Lm4-Rty-5521", "custom", "backup")
    assert sys_pages._is_admin(r, "boss") and not sys_pages._is_admin(r, "ops") and not sys_pages._is_admin(r, "")
    seen = []
    monkeypatch.setattr(backup, "restore", lambda repo, blob, pw, tables=None, admin=True: seen.append(admin) or 1)
    monkeypatch.setattr(sys_pages, "say", lambda *a, **k: None)
    p = tmp_path / "b.zkbak"; p.write_bytes(b"x")
    sys_pages.do_restore(None, r, None, "all", "ops", str(p), "pw"); sys_pages.do_restore(None, r, None, "all", "boss", str(p), "pw")
    assert seen == [False, True]


# ---------------------------------------------------------------- 4) حدود صلاحية «المستخدمون»
def test_manage_error_rules():
    admin = {"role": "admin", "perms": "*"}
    mgr = {"role": "custom", "perms": "users,employees,employees.edit,reports"}
    target_admin = {"role": "admin", "perms": "*"}
    target_hr = {"role": "custom", "perms": "employees"}
    assert perms.manage_error(admin, target_admin, {"*"}) == ""
    assert perms.manage_error(None, None, {"*"}) == ""                              # استدعاءات قديمة بلا فاعل
    assert perms.manage_error(mgr, None, {"*"})                                     # لا ينشئ مدير نظام
    assert perms.manage_error(mgr, target_admin, {"reports"})                       # لا يعدّل حساب مدير
    assert perms.manage_error(mgr, target_admin)                                    # ولا يحذفه / يغيّر كلمة سره
    assert perms.manage_error(mgr, target_hr, {"payroll"})                          # لا يمنح صلاحية لا يملكها
    assert perms.manage_error(mgr, target_hr, {"employees", "employees.add", "reports"}) == ""   # employees.add مشتقة من employees.edit
    assert perms.manage_error({"role": "custom", "perms": "reports"}, target_hr, {"reports"})


def test_user_dialog_blocks_escalation():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import hr_pages
    r = mk(); r.add_user("boss", "مدير", "Kq7-Wzt-9182", "admin", "*")
    r.add_user("mgr", "مدير مستخدمين", "Pz8-Hub-77310", "custom", "users,reports")
    actor = dict(r.db.one("SELECT * FROM users WHERE username='mgr'"))
    msgs = []
    hr_pages.say = lambda *a, **k: msgs.append(a[1] if len(a) > 1 else "")
    d = hr_pages.UserDialog(r, None, actor=actor)
    d.u.setText("evil"); d.fn.setText("x"); d.pw.setText("Evil-Pass-1234"); d.role.setCurrentIndex(d.role.findData("admin")); d.save()
    assert not r.db.one("SELECT id FROM users WHERE username='evil'") and msgs
    boss = dict(r.db.one("SELECT * FROM users WHERE username='boss'"))
    d2 = hr_pages.UserDialog(r, boss, actor=actor); d2.pw.setText("Taken-Over-123"); d2.save()
    assert security.check_pw("Kq7-Wzt-9182", r.db.one("SELECT pass_hash FROM users WHERE username='boss'")["pass_hash"])
    d3 = hr_pages.UserDialog(r, actor, actor=actor); d3.role.setCurrentIndex(d3.role.findData("custom"))
    for k in ("payroll",):
        d3.cb[k].setChecked(True)
    d3.save()
    assert "payroll" not in perms.parse(dict(r.db.one("SELECT * FROM users WHERE username='mgr'")))


# ---------------------------------------------------------------- 5) كود المالك للاسترجاع مرة واحدة
def test_owner_code_single_use():
    r = mk(); k = Ed25519PrivateKey.generate()
    code = lf.owner_code_message(lf.TAG_SQL, lf.make_sqlcode(k, "AAAA-BBBB-CCCC"), lf.pub_key_id(k.public_key()), "كود المالك")
    assert not pwreset.owner_code_used(r.db, code)
    pwreset.mark_owner_code(r.db, code)
    assert pwreset.owner_code_used(r.db, code) and pwreset.owner_code_used(r.db, "[ZK-SQL]\n" + lf.make_sqlcode(k, "AAAA-BBBB-CCCC"))
    other = lf.make_sqlcode(k, "AAAA-BBBB-CCCC", date.today() - timedelta(days=1))
    assert not pwreset.owner_code_used(r.db, other)
    r.set_setting("sql_owner_code", "[ZK-SQL]\n" + other)                          # نفس كود فتح إدارة SQL المحفوظ
    assert pwreset.owner_code_used(r.db, other)
    assert not pwreset.owner_code_used(r.db, "") and not pwreset.owner_code_used(r.db, "نص بلا كود")


def test_owner_dialog_refuses_reused_code(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkapp import license as lic
    from zkdesk.gui import pwreset_ui
    r = mk(); r.add_user("boss", "مدير", "Kq7-Wzt-9182", "admin", "*")
    k = Ed25519PrivateKey.generate(); mid = "AAAA-BBBB-CCCC"
    monkeypatch.setattr(lic, "_pub", lambda: k.public_key()); monkeypatch.setattr(lic, "machine_id", lambda: mid)
    monkeypatch.setattr(pwreset_ui.QMessageBox, "information", lambda *a, **k: None)
    code = lf.owner_code_message(lf.TAG_SQL, lf.make_sqlcode(k, mid), lf.pub_key_id(k.public_key()), "كود المالك")
    r.set_setting("sql_owner_code", code)                                            # استُعمل لفتح إدارة SQL Server
    d = pwreset_ui.ForgotDialog(None, r.db, "")
    d.ocode.setPlainText(code); d.ou.setText("newboss"); d.op1.setText("Brand-New-Pass9"); d.op2.setText("Brand-New-Pass9")
    d.owner_confirm()
    assert d.done_user is None and not r.db.one("SELECT id FROM users WHERE username='newboss'") and "استُعمل" in d.omsg.text()
    r.set_setting("sql_owner_code", "")                                              # كود جديد لم يُستعمل: ينجح مرة واحدة
    d = pwreset_ui.ForgotDialog(None, r.db, "")
    d.ocode.setPlainText(code); d.ou.setText("newboss"); d.op1.setText("Brand-New-Pass9"); d.op2.setText("Brand-New-Pass9")
    d.owner_confirm()
    assert d.done_user == "newboss" and r.db.one("SELECT id FROM users WHERE username='newboss'")
    d = pwreset_ui.ForgotDialog(None, r.db, "")
    d.ocode.setPlainText(code); d.ou.setText("second"); d.op1.setText("Other-New-Pass9"); d.op2.setText("Other-New-Pass9")
    d.owner_confirm()
    assert d.done_user is None and not r.db.one("SELECT id FROM users WHERE username='second'")


# ---------------------------------------------------------------- 6) دخول الشبكة
def test_check_user_pw_constant_shape():
    h = security.hash_pw("Abc-12345")
    assert security.check_user_pw({"pass_hash": h}, "Abc-12345")
    assert not security.check_user_pw({"pass_hash": h}, "wrong")
    assert not security.check_user_pw(None, "Abc-12345") and not security.check_user_pw({"pass_hash": ""}, "")


def test_network_login_honours_lock_and_hours():
    from zkdesk import mobile
    with pytest.raises(mobile.ApiError):
        mobile._account_gate({"locked_until": (datetime.now() + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M"), "login_hours": ""})
    h = (datetime.now() + timedelta(hours=3)).hour
    with pytest.raises(mobile.ApiError):
        mobile._account_gate({"locked_until": "", "login_hours": "%02d:00-%02d:59" % (h, h)})
    mobile._account_gate({"locked_until": "", "login_hours": ""})


def test_legacy_owner_path_single_use(monkeypatch):
    """مسار نافذة كود المالك القديمة: يُفحص النص الذي تحقّقت منه النافذة فعلاً (حتى لو جاء من الحافظة)."""
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    QApplication.instance() or QApplication([])
    from zkdesk.gui import pwreset_ui, syscenter
    r = mk(); r.add_user("boss", "مدير", "Kq7-Wzt-9182", "admin", "*")
    k = Ed25519PrivateKey.generate(); code = "[ZK-SQL]\n" + lf.make_sqlcode(k, "AAAA-BBBB-CCCC")

    def accepted(self):
        self.verified = code
        return QDialog.Accepted
    monkeypatch.setattr(syscenter.OwnerCodeDialog, "exec", accepted)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    d = pwreset_ui.ForgotDialog(None, r.db, "boss"); d.p1.setText("Brand-New-Pass9"); d.p2.setText("Brand-New-Pass9"); d.owner()
    assert d.done_user == "boss" and pwreset.owner_code_used(r.db, code)
    d = pwreset_ui.ForgotDialog(None, r.db, "boss"); d.p1.setText("Again-New-Pass9"); d.p2.setText("Again-New-Pass9"); d.owner()
    assert d.done_user is None and security.check_pw("Brand-New-Pass9", r.db.one("SELECT pass_hash FROM users WHERE username='boss'")["pass_hash"])
