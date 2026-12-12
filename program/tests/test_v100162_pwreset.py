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
    assert len(code) == 6 and code.isdigit() and pwreset.pending(db, NOW) == [] and code not in db.one("SELECT v FROM meta WHERE k=?", (pwreset.KEY,))["v"]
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
    assert any(b.text() in ("نسيت كلمة السر؟", "Forgot password?") for b in ld.findChildren(QPushButton))
    d = pwreset_ui.ForgotDialog(ld, r.db, "sara"); d.ask()
    assert [p["username"] for p in pwreset.pending(r.db)] == ["sara"]
    rq = pwreset_ui.RequestsDialog(None, r, "admin"); assert rq.lst.count() == 1 and rq._cur() == "sara"
    rq.issue(); code = "".join(ch for ch in shown[-1].split("\n\n")[2] if ch.isdigit()); assert len(code) == 6 and rq._cur() is None
    d.code.setText(code); d.p1.setText("New-Passw0rd!9"); d.p2.setText("nope"); d.change(); assert d.done_user is None
    d.p2.setText("New-Passw0rd!9"); d.change(); assert d.done_user == "sara" and _ok(r, "sara", "New-Passw0rd!9")
    ld.u.setText("sara"); ld.p.setText("New-Passw0rd!9"); ld.go(); assert ld.user and ld.user["username"] == "sara"
