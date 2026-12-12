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
