"""100.16.2: استرجاع كلمة سر مستخدم البرنامج — طلب من شاشة الدخول، كود من المدير، وكود المالك لمدير النظام."""
import os
from datetime import datetime, timedelta

import pytest

from zkapp import security
from zkdesk import pwreset, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

NOW = datetime(2026, 12, 12, 10, 0, 0)
PW = "Str0ng-Passw0rd!x"


def _repo():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.add_user("admin", "مدير النظام", PW, "admin", "*"); r.add_user("sara", "سارة", PW, "hr", "employees")
    return r


def _ok(r, user, pw):
    row = r.db.one("SELECT pass_hash FROM users WHERE username=?", (user,))
    return security.check_pw(pw, row["pass_hash"])


def test_request_issue_redeem():
    r = _repo(); db = r.db
    assert pwreset.request(db, "nobody", "PC1", NOW) is False and pwreset.pending(db, NOW) == []          # لا يُحفظ لاسم غير موجود
    assert pwreset.request(db, " SARA ", "BRANCH-2", NOW) is True
    p = pwreset.pending(db, NOW); assert len(p) == 1 and p[0]["username"] == "sara" and p[0]["pc"] == "BRANCH-2" and not p[0]["admin"]
    code = pwreset.issue(db, "sara", "admin", NOW)
    assert len(code) == 8 and code.isdigit() and pwreset.pending(db, NOW) == [] and code not in db.one("SELECT v FROM meta WHERE k=?", (pwreset.KEY,))["v"]
    with pytest.raises(ValueError, match="غير صحيح"):
        pwreset.redeem(db, "sara", "000000" if code != "000000" else "111111", "New-Passw0rd!9", NOW)
    with pytest.raises(ValueError):
        pwreset.redeem(db, "sara", code, "123", NOW)                                                       # كلمة ضعيفة: الكود يبقى صالحاً
    db.x("UPDATE users SET fail_count=3, locked_until='2099-01-01 00:00' WHERE username='sara'")
    assert pwreset.redeem(db, "sara", code[:3] + " " + code[3:], "New-Passw0rd!9", NOW + timedelta(minutes=5)) is True
    assert _ok(r, "sara", "New-Passw0rd!9") and not _ok(r, "sara", PW)
    u = db.one("SELECT fail_count, locked_until FROM users WHERE username='sara'"); assert int(u["fail_count"] or 0) == 0 and not u["locked_until"]   # يُفك القفل
    with pytest.raises(ValueError, match="لا يوجد كود"):
        pwreset.redeem(db, "sara", code, "Other-Passw0rd!9", NOW)                                          # لمرة واحدة
    assert any("الاسترجاع" in a["what"] for a in db.q("SELECT what FROM audit"))


def test_expiry_attempts_cancel():
    r = _repo(); db = r.db
    code = pwreset.issue(db, "sara", "admin", NOW)
    with pytest.raises(ValueError, match="لا يوجد كود"):
        pwreset.redeem(db, "sara", code, "New-Passw0rd!9", NOW + timedelta(minutes=16))                    # انتهى بعد 15 دقيقة
    code = pwreset.issue(db, "sara", "admin", NOW); wrong = "000000" if code != "000000" else "111111"
    for i in range(5):
        with pytest.raises(ValueError):
            pwreset.redeem(db, "sara", wrong, "New-Passw0rd!9", NOW)
    with pytest.raises(ValueError, match="لا يوجد كود"):
        pwreset.redeem(db, "sara", code, "New-Passw0rd!9", NOW)                                            # أُلغي بعد 5 محاولات
    assert _ok(r, "sara", PW)
    pwreset.request(db, "sara", "", NOW); pwreset.cancel(db, "sara", "admin", NOW); assert pwreset.pending(db, NOW) == []
    pwreset.request(db, "sara", "", NOW); assert pwreset.pending(db, NOW + timedelta(hours=25)) == []      # الطلب ينتهي بعد 24 ساعة
    with pytest.raises(ValueError):
        pwreset.issue(db, "ghost", "admin", NOW)


def test_owner_reset_admin_only():
    r = _repo(); db = r.db
    with pytest.raises(ValueError, match="مدير النظام فقط"):
        pwreset.owner_reset(db, "sara", "New-Passw0rd!9", NOW)
    assert pwreset.owner_reset(db, "admin", "Owner-Passw0rd!9", NOW) and _ok(r, "admin", "Owner-Passw0rd!9")


def test_login_forgot_dialog_and_admin_requests(monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import app as gui, pwreset_ui
    r = _repo(); shown = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: shown.append(a[2]) or QMessageBox.Ok))
    ld = gui.LoginDialog(r.db, False)
    assert any(b.text() in ("نسيت كلمة السر؟", "نسيت كلمة المرور؟", "Forgot password?") for b in ld.findChildren(QPushButton))
    d = pwreset_ui.ForgotDialog(ld, r.db, "sara"); d.ask()
    assert [p["username"] for p in pwreset.pending(r.db)] == ["sara"]
    rq = pwreset_ui.RequestsDialog(None, r, "admin"); assert rq.lst.count() == 1 and rq._cur() == "sara"
    rq.issue(); code = "".join(ch for ch in shown[-1].split("\n\n")[2] if ch.isdigit()); assert len(code) == 8 and rq._cur() is None
    d.code.setText(code); d.p1.setText("New-Passw0rd!9"); d.p2.setText("nope"); d.change(); assert d.done_user is None
    d.p2.setText("New-Passw0rd!9"); d.change(); assert d.done_user == "sara" and _ok(r, "sara", "New-Passw0rd!9")
    ld.u.setText("sara"); ld.p.setText("New-Passw0rd!9"); ld.go(); assert ld.user and ld.user["username"] == "sara"


def test_owner_forgot_username_too(monkeypatch):
    """100.17.1: المالك نسي اسم المستخدم وكلمة السر معاً — بعد كود المالك يُختار حساب المدير تلقائياً."""
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import pwreset_ui, syscenter
    r = _repo()
    assert pwreset.admins(r.db) == [("admin", "مدير النظام")]
    d = pwreset_ui.ForgotDialog(None, r.db, "")
    d.p1.setText("Brand-New-Pass9"); d.p2.setText("Brand-New-Pass9")
    monkeypatch.setattr(syscenter.OwnerCodeDialog, "exec", lambda self: QDialog.Accepted)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    d.owner()
    assert d.done_user == "admin" and d.u.text() == "admin" and _ok(r, "admin", "Brand-New-Pass9")
    d2 = pwreset_ui.ForgotDialog(None, r.db, ""); d2.p1.setText("x"); d2.p2.setText("y")
    called = []
    monkeypatch.setattr(syscenter.OwnerCodeDialog, "exec", lambda self: called.append(1) or QDialog.Accepted)
    d2.owner(); assert not called                                         # بلا كلمة سر جديدة صحيحة لا يُطلب الكود


def test_owner_new_account_keeps_data(monkeypatch):
    """100.17.1: اسم مستخدم جديد + كلمة سر جديدة بكود المالك ← حساب مدير جديد، والبيانات كما هي."""
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import pwreset_ui, syscenter
    r = _repo(); n_emp = len(r.employees())
    with pytest.raises(ValueError):
        pwreset.owner_account(r.db, "sara", "Brand-New-Pass9")                # اسم موظف غير مدير
    with pytest.raises(ValueError):
        pwreset.owner_account(r.db, "أسامة", "Brand-New-Pass9")               # أحرف عربية
    d = pwreset_ui.ForgotDialog(None, r.db, "Osama.Owner")
    d.p1.setText("Brand-New-Pass9"); d.p2.setText("Brand-New-Pass9")
    monkeypatch.setattr(syscenter.OwnerCodeDialog, "exec", lambda self: QDialog.Accepted)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    d.owner()
    u = r.db.one("SELECT role, perms, active FROM users WHERE username='osama.owner'")
    assert d.done_user == "osama.owner" and u["role"] == "admin" and u["perms"] == "*" and _ok(r, "osama.owner", "Brand-New-Pass9")
    assert _ok(r, "admin", PW) and len(r.employees()) == n_emp                                  # الحساب القديم والبيانات كما هي
    assert pwreset.owner_account(r.db, "osama.owner", "Another-Pass77")[0] == "reset" and _ok(r, "osama.owner", "Another-Pass77")


def test_owner_code_box_with_real_code(monkeypatch):
    """100.17.3: ① طلب الكود بلا أي شرط ② لصق الكود ③ اسم مستخدم وكلمة سر جديدة ← حساب مدير جديد، البيانات كما هي."""
    from PySide6.QtWidgets import QApplication, QMessageBox
    from PySide6.QtGui import QDesktopServices
    app = QApplication.instance() or QApplication([])
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from zkapp import license as lic, licformat as lf
    from zkdesk.gui import pwreset_ui
    pr = Ed25519PrivateKey.generate(); mid = lic.machine_id()
    monkeypatch.setattr(lic, "_pub", lambda: pr.public_key())
    monkeypatch.setattr(lic, "telegram_bot", lambda: "OsamaZidanIT_bot")
    opened = []; monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    r = _repo(); n_emp = len(r.employees()); d = pwreset_ui.ForgotDialog(None, r.db, "")
    d.req_tg()                                                                    # ① بلا اسم ولا كلمة سر
    assert opened and opened[-1].endswith("start=sql" + mid.replace("-", "")) and "Start" in d.omsg.text()
    d.owner_confirm(); assert "الخطوة ②" in d.omsg.text() and d.done_user is None
    d.ocode.setPlainText("[ZK-SQL]\nAAAAA-BBBBB"); d.ou.setText("new.boss"); d.op1.setText("Brand-New-Pass9"); d.op2.setText("Brand-New-Pass9")
    d.owner_confirm(); assert d.done_user is None                                 # كود خاطئ
    d.ocode.setPlainText(lf.owner_code_message(lf.TAG_SQL, lf.make_sqlcode(pr, mid), lf.pub_key_id(pr.public_key()), "كود المالك"))
    d.op2.setText("x"); d.owner_confirm(); assert "متطابقتين" in d.omsg.text() and d.done_user is None
    d.op2.setText("Brand-New-Pass9"); d.owner_confirm()
    assert d.done_user == "new.boss" and _ok(r, "new.boss", "Brand-New-Pass9") and _ok(r, "admin", PW) and len(r.employees()) == n_emp
