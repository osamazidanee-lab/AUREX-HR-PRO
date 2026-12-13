# -*- coding: utf-8 -*-
"""100.23.0 — التحكم السحابي من برنامج التفعيل: تجميد، سماح بلا إنترنت، ميزات حسب الباقة، دعم فني."""
import io
import json
import time

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from zkapp import cloudctl as cc
from zkdesk import cloudclient, licensing, schema
from zkdesk.sqlsrv import Db

CODE = "ABCD-EFGH-IJKL-MNOP"


@pytest.fixture
def env(tmp_path, monkeypatch):
    k = Ed25519PrivateKey.generate()
    db = Db.sqlite(); schema.create(db)
    lc = licensing.Licensing(db, str(tmp_path / "license.dat"))
    open(lc.path, "w").write(CODE); lc.info = {"serial": "S1", "features": [], "exp": None}
    monkeypatch.setattr(cloudclient.lic, "_pub", lambda: k.public_key())
    return k, lc


def _op(doc):
    return lambda req, timeout=0: io.BytesIO(json.dumps(doc).encode())


def test_frozen_signed_only_and_no_rollback(env):
    k, lc = env
    assert cloudclient.state(lc)[0] == "active"
    forged = {"ts": "2027-01-01", "lic": {"S1": {"s": "frozen"}}, "sig": "AAAA"}
    assert not cloudclient.fetch(lc, _op(forged)) and cloudclient.state(lc)[0] == "active"      # غير موقّع = مرفوض
    d1 = cc.sign(k, {"ts": "2026-12-13T10:00:00Z", "lic": {"S1": {"s": "frozen", "smart": ["mobile"]}}})
    assert cloudclient.fetch(lc, _op(d1)) and cloudclient.state(lc)[0] == "frozen" and cloudclient.locked(lc)
    old = cc.sign(k, {"ts": "2026-12-01T10:00:00Z", "lic": {"S1": {"s": "active"}}})
    cloudclient.fetch(lc, _op(old)); assert cloudclient.state(lc)[0] == "frozen"                 # لا رجوع لملف أقدم
    d2 = cc.sign(k, {"ts": "2026-12-14T10:00:00Z", "lic": {"S1": {"s": "active", "smart": ["mobile", "ask"]}}})
    cloudclient.fetch(lc, _op(d2)); assert not cloudclient.locked(lc)
    assert cloudclient.allowed(lc, "ask") and not cloudclient.allowed(lc, "roster") and cloudclient.allowed(lc, "payroll")


def test_grace_only_after_online_once(env):
    k, lc = env
    d = cc.sign(k, {"ts": "2026-12-13T10:00:00Z", "enforce": True, "grace_days": 7, "lic": {}})
    lc._put("ctl_doc", json.dumps(d))                                  # وصل الملف مرة (عبر مزامنة) لكن بلا اتصال ناجح مسجّل
    assert cloudclient.state(lc, time.time() + 30 * 86400)[0] == "active"
    assert cloudclient.fetch(lc, _op(d))
    assert cloudclient.state(lc, time.time() + 3 * 86400)[0] == "grace"
    st, msg = cloudclient.state(lc, time.time() + 8 * 86400)
    assert st == "locked_offline" and "إعادة التحقق" in msg
    assert cloudclient.allowed(lc, "roster")                           # بلا ذكر بالملف = مفتوحة كالسابق


def test_ticket_heartbeat_and_reply(env):
    k, lc = env
    sent = []

    def op(req, timeout=0):
        sent.append(req.data.decode()); r = io.BytesIO(b"{}"); r.status = 200; return r
    assert cloudclient.send_ticket(lc, "جهاز البصمة لا يسحب", "من يومين", "100.23.0", opener=op)
    msg = cc.unseal(k, sent[-1], lambda s: CODE if s == "S1" else None)
    assert msg["k"] == "sup" and msg["d"]["subject"] == "جهاز البصمة لا يسحب"
    with pytest.raises(ValueError):
        cloudclient.send_ticket(lc, "", "", "100.23.0", opener=op)

    class R:
        def employees(self): return [1, 2, 3]
        def devices(self): return [1]
    cloudclient.mark_opened(lc)
    assert cloudclient.heartbeat(lc, R(), "100.23.0", opener=op)
    hb = cc.unseal(k, sent[-1], lambda s: CODE)
    assert hb["d"]["emp"] == 3 and hb["d"]["opened"] and "S1" == hb["s"]
    d = cc.sign(k, {"ts": "2026-12-13T11:00:00Z", "lic": {"S1": {"s": "active", "msg": [{"id": "r1", "t": "2026-12-13 11:00", "m": cc.enc_for(CODE, "افتح أجهزة البصمة")}]}}})
    cloudclient.fetch(lc, _op(d))
    assert cloudclient.replies(lc)[0]["text"] == "افتح أجهزة البصمة"
    assert cloudclient.mine(lc)[0]["subject"] == "جهاز البصمة لا يسحب"


def test_gui_lock_and_support_page(env, monkeypatch, qapp_or_skip=None):
    pytest.importorskip("PySide6")
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    k, lc = env
    from zkdesk.gui import cloud_ui
    from zkdesk.repo import Repo
    repo = Repo(lc.db, bytes(range(32)))
    p = cloud_ui.SupportPage(repo, lc); p.render()
    from PySide6.QtWidgets import QMainWindow

    class W(QMainWindow):
        pass
    w = W(); w.lc = lc; w.resize(900, 600); w.apply_cloud_state = lambda: None
    w.show(); ov = cloud_ui.LockOverlay(w); ov.show_state("frozen", "موقوفة")
    assert ov.isVisible() and "مؤقتاً" in ov.title.text()
