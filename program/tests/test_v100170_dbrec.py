"""100.17.0: استرجاع كلمة سر قاعدة البيانات عبر مالك البرنامج (كود [ZK-REC] من مدير التراخيص)."""
import json, os
from datetime import date, timedelta

import pytest
from cryptography.hazmat.primitives import serialization as S
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from zkapp import licformat as lf
from zkdesk import crypto, dbpass, dbrec

MID = "05C0-16B1-1218"


def _keys():
    pr = Ed25519PrivateKey.generate(); return pr, pr.public_key()


def test_x25519_conversion_matches():
    pr, pu = _keys()
    a = lf.x25519_priv_from_ed(pr).public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)
    assert a == lf.x25519_pub_from_ed(pu).public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)


def test_full_recovery(tmp_path):
    pr, pu = _keys(); kf = str(tmp_path / "dbkey.json")
    master = dbpass.create(kf, "Old-Passw0rd", os.urandom(32))
    assert dbrec.ensure(kf, master, pu, MID) and dbrec.available(kf, MID)
    tok = dbrec.request_token(kf, MID); assert len(tok) == 58 and tok.startswith("rec05C016B11218")
    mid, code = lf.make_reccode(pr, "/start " + tok)                          # مدير التراخيص (رسالة تيليجرام)
    assert mid == MID
    msg = lf.owner_code_message(lf.TAG_REC, code, lf.pub_key_id(pu), "كود استرجاع")
    with pytest.raises(ValueError):
        dbrec.recover(kf, msg, "123", pu, MID)                                # كلمة ضعيفة
    got = dbrec.recover(kf, "مرحبا\n" + msg + "\nشكراً", "New-Passw0rd", pu, MID)
    assert got == master and dbpass.unlock(kf, "New-Passw0rd") == master
    with pytest.raises(crypto.BadKey):
        dbpass.unlock(kf, "Old-Passw0rd")
    with pytest.raises(ValueError, match="لا يطابق"):                         # النسخة تبدّلت: نفس الكود لا يعمل مرة ثانية
        dbrec.recover(kf, msg, "Other-Passw0rd", pu, MID)


def test_wrong_machine_wrong_owner_expired(tmp_path):
    pr, pu = _keys(); kf = str(tmp_path / "k.json")
    master = dbpass.create(kf, "Old-Passw0rd"); dbrec.ensure(kf, master, pu, MID)
    _, code = lf.make_reccode(pr, dbrec.request_token(kf, MID), day=date.today())
    with pytest.raises(ValueError, match="لجهاز آخر"):
        dbrec.recover(kf, "[ZK-REC]\n" + code, "New-Passw0rd", pu, "05C0-16B1-1219")
    pr2, _ = _keys(); _, fake = lf.make_reccode(pr2, dbrec.request_token(kf, MID))
    with pytest.raises(ValueError, match="غير صالح"):
        dbrec.recover(kf, "[ZK-REC]\n" + fake, "New-Passw0rd", pu, MID)
    _, old = lf.make_reccode(pr, dbrec.request_token(kf, MID), day=date.today() - timedelta(days=3))
    with pytest.raises(ValueError, match="انتهت صلاحية"):
        dbrec.recover(kf, "[ZK-REC]\n" + old, "New-Passw0rd", pu, MID)
    assert dbpass.unlock(kf, "Old-Passw0rd") == master                        # لا شيء تغيّر بعد المحاولات الفاشلة


def test_escrow_never_holds_plain_key_and_auto_created(tmp_path, monkeypatch):
    pr, pu = _keys(); kf = str(tmp_path / "k.json")
    monkeypatch.setattr(dbrec, "_ctx", lambda: (pu, MID))
    master = dbpass.create(kf, "Old-Passw0rd")                                 # تُنشأ تلقائياً مع كلمة السر
    raw = open(dbrec.path(kf), encoding="utf-8").read()
    assert master.hex() not in raw and lf._b64u(master) not in raw and json.loads(raw)["mid"] == MID
    os.remove(dbrec.path(kf)); assert not dbrec.available(kf, MID)
    dbpass.unlock(kf, "Old-Passw0rd"); assert dbrec.available(kf, MID)         # وتُعاد عند أول فتح ناجح
    monkeypatch.setattr(dbrec, "_ctx", lambda: (None, MID)); os.remove(dbrec.path(kf))
    assert dbpass.unlock(kf, "Old-Passw0rd") == master and not dbrec.available(kf, MID)   # بلا مفتاح مالك: الفتح لا يتأثر


def test_request_mail_parsed_by_manager_format():
    pr, pu = _keys(); es = lf.rec_escrow(pu, os.urandom(32), MID)
    body = dbrec.request_mail(lf.rec_request_token(MID, es), MID, "MAIN-PC")
    assert "[ZK-REC-REQ]" in body and lf.parse_rec_token(body)[0] == MID


def test_dialog_builds(tmp_path, qapp=None):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import dbrec_ui
    pr, pu = _keys(); kf = str(tmp_path / "k.json"); m = dbpass.create(kf, "Old-Passw0rd"); dbrec.ensure(kf, m, pu, MID)
    d = dbrec_ui.DbRecoverDialog(kf, None, pu, MID); assert d.ready and d.ok.isEnabled()
    _, code = lf.make_reccode(pr, dbrec.request_token(kf, MID))
    d.code.setPlainText("[ZK-REC]\n" + code); d.p1.setText("New-Passw0rd"); d.p2.setText("New-Passw0rd"); d.go()
    assert d.key == m and d.result() == 1
    d2 = dbrec_ui.DbRecoverDialog(str(tmp_path / "none.json"), None, pu, MID); assert not d2.ready and not d2.ok.isEnabled()
