"""100.17.5: ربط جهاز فرعي — عنوان «IP:1433» يُصحَّح، العناوين المغلقة تُتخطّى بسرعة، ورسالة واضحة بدل التجمّد."""
import json, os
import pytest
from zkdesk import netsys


def test_normalize_server():
    assert netsys.normalize_server("172.18.18.252:1433") == "172.18.18.252,1433"
    assert netsys.normalize_server(" 172.18.18.252 ، 1433 ") == "172.18.18.252,1433"
    assert netsys.normalize_server("MAIN-PC\\SQLEXPRESS") == "MAIN-PC\\SQLEXPRESS"
    assert netsys.normalize_server("192.168.1.10,1433") == "192.168.1.10,1433"
    assert netsys._hostport("192.168.1.10,1433") == ("192.168.1.10", 1433) and netsys._hostport("PC\\SQLEXPRESS") == ("PC", None)


def test_join_skips_closed_ports_fast_and_reports(tmp_path):
    data = {"servers": ["10.0.0.9,1433", "OLD-PC,1433"], "database": "D", "login": "l", "pwd": "p", "master": os.urandom(32), "main": "MAIN"}
    seen, probed, used = [], [], []
    class FakeDb:
        def one(self, *a): return {"ok": 1}
    def connect(sv, d, l, p):
        used.append(sv); return FakeDb()
    db, master, sv = netsys.join_network(str(tmp_path / "c.json"), str(tmp_path / "k.json"), data, "branch-Pass1", "172.18.18.252:1433",
                                         connect=connect, progress=seen.append, probe=lambda h, p: probed.append((h, p)) or h == "172.18.18.252")
    assert sv == "172.18.18.252,1433" and used == ["172.18.18.252,1433"] and seen[0] == "172.18.18.252,1433"
    with pytest.raises(ConnectionError) as e:
        netsys.join_network(str(tmp_path / "c2.json"), str(tmp_path / "k2.json"), data, "branch-Pass1", "172.18.18.252:1433",
                            connect=connect, probe=lambda h, p: False)
    msg = str(e.value)
    assert "172.18.18.252,1433" in msg and "10.0.0.9,1433" in msg and "Private" in msg and used == ["172.18.18.252,1433"]   # لم يُنتظر أي اتصال SQL


def test_join_without_device_password(monkeypatch):
    """100.17.6: على ويندوز لا تُطلب «كلمة سر هذا الجهاز» — تُولَّد وتُحفظ بحساب ويندوز، ويفتح البرنامج على شاشة الدخول."""
    import time
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk import vault
    from zkdesk.gui import netpage
    saved = {}
    monkeypatch.setattr(vault, "supported", lambda: True)
    monkeypatch.setattr(vault, "remember", lambda n, t: saved.setdefault(n, t) or True)
    monkeypatch.setattr(netpage, "say", lambda *a, **k: None)
    monkeypatch.setattr(netsys, "read_join_code", lambda c, p: {"servers": ["10.0.0.9,1433"], "database": "D", "login": "l", "pwd": "p", "master": b"k" * 32, "main": "MAIN"})
    got = {}
    monkeypatch.setattr(netsys, "join_network", lambda cf, kf, data, pw, sv, **kw: got.update(pw=pw) or ("DB", b"k" * 32, "10.0.0.9,1433"))
    jd = netpage.JoinDialog(); assert jd.auto_pw and jd.pw.isHidden() and jd.pw2.isHidden()
    jd.code.setPlainText("AUREXNET1:x"); jd.pin.setText("2468"); jd.go()
    t = time.time()
    while jd.db is None and time.time() - t < 5:
        app.processEvents(); time.sleep(0.02)
    assert jd.db == "DB" and len(got["pw"]) >= 30 and saved["dbpass"] == got["pw"]


def test_check_connection_button(monkeypatch):
    """100.17.7: زر فحص الاتصال قبل الربط."""
    import time
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import netpage
    assert netsys.check_servers(["10.0.0.1:1433", "10.0.0.1,1433", "h"], probe=lambda h, p: p == 1433 and h == "10.0.0.1") == [("10.0.0.1,1433", True), ("h", False)]
    monkeypatch.setattr(netsys, "test_tcp", lambda h, p, t=3: h == "10.0.0.9")
    jd = netpage.JoinDialog(); jd.test_conn(); assert "اكتب عنوان" in jd.err.text()
    jd.server.setText("10.0.0.9:1433"); jd.test_conn()
    t = time.time()
    while not jd.test_btn.isEnabled() and time.time() - t < 5:
        app.processEvents(); time.sleep(0.02)
    app.processEvents(); assert "✓ 10.0.0.9,1433: متصل" in jd.err.text()
    jd.server.setText("10.0.0.5"); jd.test_conn()
    t = time.time()
    while ("جارِ" in jd.err.text() or "جارٍ" in jd.err.text()) and time.time() - t < 5:
        app.processEvents(); time.sleep(0.02)
    assert "✗ 10.0.0.5" in jd.err.text()
