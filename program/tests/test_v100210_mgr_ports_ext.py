"""100.21.0: إشعارات وخدمات جوال المدير، مراقبة البورتات، الوصول من خارج الشركة، وتسجيل الخروج."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta
import pytest
from zkdesk import events, extaccess, mobile, netsys, netwatch, portmon, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); netsys.ensure_table(db); netwatch.ensure(db); return Repo(db, KEY)


# ------------------------------------------------------------------ الأحداث
def test_events_perms_and_since():
    r = mk()
    a = events.push(r, "server", "SQL متوقف", "x"); b = events.push(r, "security", "دخول خاطئ"); c = events.push(r, "devices", "سحب")
    assert (a, b, c) == (1, 2, 3) and events.last_id(r) == 3
    assert [e["id"] for e in events.since(r, 1)] == [2, 3]
    assert [e["kind"] for e in events.since(r, 0, ["server"])] == ["server"]
    for i in range(250):
        events.push(r, "server", "e%d" % i)
    assert len(events.since(r, 0)) == events.MAX and events.last_id(r) == 253


def test_alerts_feed_manager_phone_even_without_telegram():
    r = mk(); a = netwatch.Alerts(r); a.conf = None
    assert a.beat(False) is None and a.beat(False) is True
    ev = events.since(r, 0)
    assert ev and "SQL Server متوقف" in ev[-1]["title"]


# ------------------------------------------------------------------ خدمات المدير
def test_manager_services():
    r = mk(); eid = r.add_employee(code="5", name_ar="رامي")
    assert {"server", "security", "devices", "punch", "backup"} <= set(mobile.dev_perms({}))          # الجوالات بلا تحديد: كل شيء
    assert "server" not in mobile.dev_perms({"perms": ["live"]})                                       # المحدّد: كما حدّده المدير
    sd = mobile.system_data(r)
    assert sd["sql"] and "clients" in sd and "backup_days" in sd
    now = datetime.now().replace(second=0, microsecond=0) - timedelta(minutes=10)
    out = mobile.manual_punch(r, {"emp_id": eid, "day": now.date().isoformat(), "time": now.strftime("%H:%M"), "kind": "in"}, "mobile:x")
    assert out["new"] == 1
    with pytest.raises(mobile.ApiError):
        mobile.manual_punch(r, {"emp_id": eid, "time": "99:99"}, "x")
    with pytest.raises(mobile.ApiError):
        mobile.manual_punch(r, {"emp_id": eid, "day": (datetime.now() + timedelta(days=2)).date().isoformat(), "time": "08:00"}, "x")
    assert mobile.devices_data(r)["devices"] == []


def test_external_hours_only_firewall(monkeypatch):
    r = mk(); st = mobile.State(r)
    r.set_setting("mobile_public", "1"); r.set_setting("ext_hours_only", "1"); r.set_setting("ext_hours", "00:00-00:01")
    from zkdesk import perms
    monkeypatch.setattr(perms, "hours_ok", lambda spec, now=None: False)
    with pytest.raises(mobile.ApiError) as e:
        st.firewall("82.213.47.115")
    assert "وقت الدوام" in e.value.msg
    st.firewall("192.168.1.30")                                         # الداخلي مسموح دائماً


# ------------------------------------------------------------------ البورتات
RAW = {"ports": [
    {"p": "TCP", "port": 3389, "addr": "0.0.0.0", "proc": "svchost"},
    {"p": "TCP", "port": 445, "addr": "0.0.0.0", "proc": "System"},
    {"p": "TCP", "port": 41733, "addr": "0.0.0.0", "proc": "sqlservr"},
    {"p": "TCP", "port": 8787, "addr": "0.0.0.0", "proc": "AUREX_HR_PRO"},
    {"p": "TCP", "port": 5432, "addr": "127.0.0.1", "proc": "postgres"},
    {"p": "UDP", "port": 61234, "addr": "0.0.0.0", "proc": "chrome"},
    {"p": "TCP", "port": 5985, "addr": "0.0.0.0", "proc": "System"}],
    "rules": [
    {"n": "Remote Desktop", "act": "Allow", "proto": "TCP", "lp": "3389", "ra": "Any"},
    {"n": "File Sharing", "act": "Allow", "proto": "TCP", "lp": "445", "ra": "LocalSubnet"},
    {"n": "AUREX HR PRO SQL", "act": "Allow", "proto": "TCP", "lp": "41733", "ra": "LocalSubnet"},
    {"n": "WinRM", "act": "Allow", "proto": "TCP", "lp": "5985", "ra": "Any"},
    {"n": "AUREX Block TCP 5985", "act": "Block", "proto": "TCP", "lp": "5985", "ra": "Any"}]}


def test_port_analysis():
    items = {i["port"]: i for i in portmon.analyze(RAW, 41733, 8787)}
    assert items[3389]["exposure"] == "all" and items[3389]["level"] == "bad"
    assert items[445]["exposure"] == "lan" and items[445]["level"] == "warn"
    assert items[41733]["protected"] and items[41733]["level"] == "ok"
    assert items[5432]["exposure"] == "local" and items[5432]["level"] == "ok"
    assert items[5985]["exposure"] == "blocked"
    assert items[8787]["exposure"] == "closed"
    assert 61234 not in items                                            # منفذ مؤقت
    order = [i["port"] for i in portmon.analyze(RAW, 41733, 8787)]
    assert order[0] == 3389
    sm = portmon.summary(list(items.values()))
    assert sm["high"] == 1 and sm["score"] < 100


def test_port_actions_protect_app_ports():
    with pytest.raises(ValueError):
        portmon.validate([{"op": "close", "proto": "TCP", "port": 41733}], 41733, 8787)
    with pytest.raises(ValueError):
        portmon.validate([{"op": "allow_ip", "proto": "TCP", "port": 3389, "ip": "abc"}])
    ok = portmon.validate([{"op": "restrict", "proto": "TCP", "port": 41733}, {"op": "allow_ip", "proto": "TCP", "port": 3389, "ip": "192.168.1.50"}], 41733)
    s = portmon.action_script(ok + [{"op": "close", "proto": "TCP", "port": 23}, {"op": "undo", "proto": "TCP", "port": 23}])
    assert "RemoteAddress LocalSubnet" in s and "RemoteAddress '192.168.1.50'" in s and "-Action Block -Protocol TCP -LocalPort 23" in s
    assert "Remove-NetFirewallRule -DisplayName 'AUREX Block TCP 23'" in s and "RemoteAddress Any" in s
    acts = portmon.fix_all_actions(portmon.analyze(RAW, 41733, 8787))
    assert {"op": "close", "proto": "TCP", "port": 3389} in acts and all(a["port"] != 41733 for a in acts)


def test_port_watch_notifies_new():
    r = mk(); got = []
    items = portmon.analyze(RAW, 41733, 8787)
    assert portmon.watch(r, items, lambda t, x: got.append(x)) == [] and not got       # أول فحص = أساس
    raw2 = json.loads(json.dumps(RAW)); raw2["ports"].append({"p": "TCP", "port": 5900, "addr": "0.0.0.0", "proc": "vnc"})
    raw2["rules"].append({"n": "VNC", "act": "Allow", "proto": "TCP", "lp": "5900", "ra": "Any"})
    new = portmon.watch(r, portmon.analyze(raw2, 41733, 8787), lambda t, x: got.append(x))
    assert new == ["TCP/5900"] and "VNC" in got[0]
    assert int(r.setting("ports_risk")) >= 2


# ------------------------------------------------------------------ الوصول الخارجي
def test_ip_classes():
    assert extaccess.classify_ip("82.213.47.115") == "public" and extaccess.classify_ip("100.70.1.2") == "cgnat"
    assert extaccess.classify_ip("192.168.1.1") == "private" and extaccess.classify_ip("x") == "none"


def test_enable_upnp_and_cgnat_and_manual():
    r = mk(); r.set_setting("mobile_port", "8787"); added = []
    ops = {"public_ip": lambda: "82.213.47.115", "discover": lambda: "http://192.168.1.1:5000/desc.xml",
           "control_url": lambda d: ("http://192.168.1.1:5000/ctl", "urn:schemas-upnp-org:service:WANIPConnection:1"),
           "router_ip": lambda: "82.213.47.115", "add": lambda: added.append(1) or True, "duck": lambda d, t, ip: True}
    rep = extaccess.enable(r, "upnp", 48787, "aurex-osama", "x" * 36, lan_ip="192.168.1.10", ops=ops)
    assert rep["ok"] and added and rep["address"] == "aurex-osama.duckdns.org:48787"
    assert r.setting("mobile_external") == "aurex-osama.duckdns.org:48787" and r.setting("mobile_public") == "1" and r.setting("ext_on") == "1"
    ops2 = dict(ops, router_ip=lambda: "100.70.3.4")
    rep2 = extaccess.enable(mk(), "upnp", 48787, ops=ops2, lan_ip="192.168.1.10")
    assert not rep2["ok"] and rep2["cgnat"] and "CGNAT" in rep2["steps"][-1]
    rep3 = extaccess.enable(mk(), "manual", 48787, ops={"public_ip": lambda: "82.1.1.1"}, lan_ip="192.168.1.10")
    assert rep3["ok"] and "Port Forwarding" in rep3["steps"][0] and rep3["address"] == "82.1.1.1:48787"
    rep4 = extaccess.enable(mk(), "tunnel", ops={"public_ip": lambda: "", "tailscale": lambda: "100.101.1.5"})
    assert rep4["ok"] and rep4["address"].startswith("100.101.1.5:")
    deleted = []
    extaccess.disable(r, ops={"delete": lambda: deleted.append(1)})
    assert deleted and r.setting("ext_on") == "0" and r.setting("mobile_public") == "0"


def test_upnp_soap_and_desc():
    xml = b"""<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><device><deviceList><device><serviceList><service>
<serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType><controlURL>/ctl/IPConn</controlURL></service></serviceList></device></deviceList></device></root>"""
    url, st = extaccess.control_url("http://192.168.1.1:5000/rootDesc.xml", fetch=lambda u: xml)
    assert url == "http://192.168.1.1:5000/ctl/IPConn" and "WANIPConnection" in st
    sent = []
    extaccess.add_mapping(url, st, 48787, "192.168.1.10", 8787, post=lambda u, a, b: sent.append((a, b)) or "")
    assert sent[0][0] == "AddPortMapping" and "<NewExternalPort>48787</NewExternalPort>" in sent[0][1] and "<NewInternalClient>192.168.1.10<" in sent[0][1]
    assert extaccess.router_external_ip(url, st, post=lambda u, a, b: "<NewExternalIPAddress>82.1.2.3</NewExternalIPAddress>") == "82.1.2.3"
    with pytest.raises(ValueError):
        extaccess.duckdns_update("bad name!", "x")


def test_renew_updates_on_ip_change():
    r = mk(); r.set_setting("ext_on", "1"); r.set_setting("ext_last", json.dumps({"public": "1.1.1.1"}))
    r.set_setting("ext_upnp", json.dumps({"url": "u", "st": "s", "port": 48787, "lan": "192.168.1.10"}))
    out = extaccess.renew(r, ops={"add": lambda: True, "public_ip": lambda: "2.2.2.2"})
    assert out["upnp"] and out["ip_changed"] == ("1.1.1.1", "2.2.2.2")


# ------------------------------------------------------------------ الواجهة
def test_pages_and_footer(tmp_path):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import guard_pages
    r = mk(); cf = str(tmp_path / "c.json"); netsys.write_conf(cf, {"kind": "mssql", "role": "main", "server": "localhost,41733"})

    class W:
        net_role = "main"
    p = guard_pages.PortsPage(r, None, W(), cf)
    p.show_items(portmon.analyze(RAW, 41733, 8787)); assert p.t.rowCount() == 6
    prot = [cb for it, cb in p.combos if it["port"] == 41733][0]
    assert prot.findData("close") < 0 and prot.findData("restrict") >= 0
    e = guard_pages.ExtAccessPage(r, None, None, cf); e.refresh(); assert "داخل الشركة" in e.st_chip.text()
