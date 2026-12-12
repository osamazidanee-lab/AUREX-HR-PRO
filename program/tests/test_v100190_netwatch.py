"""100.19.0: اكتشاف السيرفر لو تغيّر عنوانه، مؤشر الاتصال والتنبيهات، الصيانة الليلية، وسجل جودة الشبكة."""
import os, sys, json, socket
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta
import pytest
from zkdesk import netdisc, netsys, netwatch, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); netsys.ensure_table(db); netwatch.ensure(db); return Repo(db, KEY)


# ------------------------------------------------------------------ اكتشاف السيرفر
def test_signed_reply_cannot_be_spoofed():
    rep = netdisc.make_reply(KEY, "abc123", "ZK", host="SRV", ips=["192.168.1.50"])
    assert netdisc.read_reply(KEY, "abc123", rep)["ips"] == ["192.168.1.50"]
    assert netdisc.read_reply(KEY, "other", rep) is None                       # إعادة تشغيل رد قديم
    assert netdisc.read_reply(bytes(32), "abc123", rep) is None               # جهاز غريب بلا مفتاح القاعدة
    fake = json.loads(rep); body = json.loads(fake["b"]); body["ips"] = ["6.6.6.6"]; fake["b"] = json.dumps(body, sort_keys=True)
    assert netdisc.read_reply(KEY, "abc123", json.dumps(fake).encode()) is None


def test_responder_and_broadcast_on_loopback():
    r = netdisc.Responder(KEY, "ZKDB", port=47499)
    if not r.start():
        pytest.skip("UDP غير متاح")
    try:
        found = netdisc.broadcast_find(KEY, "ZKDB", wait=1.0, port=47499, targets=["127.0.0.1"])
        assert found and found[0]["db"] == "ZKDB" and found[0]["host"] == netsys.hostname()
        assert netdisc.broadcast_find(KEY, "OTHER", wait=0.5, port=47499, targets=["127.0.0.1"]) == []
        assert netdisc.broadcast_find(bytes(32), "ZKDB", wait=0.5, port=47499, targets=["127.0.0.1"]) == []
    finally:
        r.stop()


def test_rediscover_updates_address(tmp_path):
    cf = str(tmp_path / "conn.json")
    netsys.write_conf(cf, {"kind": "mssql", "role": "branch", "server": "192.168.1.20,1433", "database": "ZK", "main": "SRV"})
    up = {("192.168.1.77", 1433)}
    probe = lambda h, p: (h, p) in up
    # DNS لا يعرف الاسم، والنداء يجد السيرفر بعنوانه الجديد
    def nodns(n):
        raise OSError
    new = netdisc.rediscover(cf, KEY, probe=probe, resolver=nodns,
                             finder=lambda k, db: [{"host": "SRV", "ips": ["192.168.1.77"], "port": 1433, "db": "ZK", "from": "192.168.1.77"}])
    assert new == "192.168.1.77,1433" and netsys.read_conf(cf)["server"] == new and netsys.read_conf(cf)["server_prev"] == "192.168.1.20,1433"
    assert netdisc.rediscover(cf, KEY, probe=probe, finder=lambda k, db: []) is None        # العنوان المحفوظ يعمل: لا تغيير
    netsys.write_conf(cf, {"kind": "mssql", "role": "branch", "server": "192.168.1.20,1433", "database": "ZK", "main": "SRV"})
    assert netdisc.rediscover(cf, KEY, probe=probe, resolver=lambda n: "192.168.1.77", finder=lambda k, db: []) == "192.168.1.77,1433"   # عبر اسم الجهاز
    netsys.write_conf(cf, {"kind": "mssql", "role": "main", "server": "x"})
    assert netdisc.rediscover(cf, KEY, probe=probe) is None                    # السيرفر نفسه لا يبحث


def test_db_retarget():
    from zkdesk import sqlsrv
    pool = sqlsrv._ConnPool("DRIVER={x};SERVER=192.168.1.20,1433;DATABASE=ZK;", 2)
    db = Db(type("R", (), {"close": lambda s: None})(), "mssql", pool)
    assert db.retarget("192.168.1.77,1433") and "SERVER=192.168.1.77,1433;" in pool.connstr and "DATABASE=ZK;" in pool.connstr


# ------------------------------------------------------------------ سجل الجودة والمؤشر
def test_quality_log_series_and_trim():
    r = mk(); db = r.db; base = datetime(2026, 12, 12, 8, 0)
    for i in range(12):
        netwatch.record(db, "PC-1", 1.0, 2.0 + i, base + timedelta(minutes=5 * i))
    netwatch.record(db, "PC-2", None, None, base)
    netwatch.record(db, "PC-2", 3.0, 300.0, base + timedelta(minutes=5))
    s = netwatch.series(db, "2026-12-12")
    assert s["PC-1"][0][0] == 480 and s["PC-2"][0] == (480, 300.0)
    sm = netwatch.summary(db, "2026-12-12")
    assert sm["PC-2"]["down"] == 1 and sm["PC-1"]["max"] == 13.0
    w = netwatch.worst(db, "2026-12-12")
    assert w[0][0] == "PC-2"
    netwatch.record(db, "OLD", 1, 1, datetime(2026, 10, 1))
    assert netwatch.trim(db, datetime(2026, 12, 12)) == 1
    assert netwatch.level(2) == "ok" and netwatch.level(80) == "slow" and netwatch.level(None) == "down" and netwatch.level(5, False) == "down"
    tcp, sql = netwatch.measure(db)
    assert tcp is None and sql is not None


# ------------------------------------------------------------------ التنبيهات
def test_alerts_sql_down_branch_off_slow():
    r = mk(); sent = []
    r.set_setting("tg_token", "x")
    a = netwatch.Alerts(r, sender=sent.append); a.conf = {"token": "t", "chat": "c"}
    now = datetime(2026, 12, 12, 10, 0)
    assert a.beat(False, now) is None and a.beat(False, now) is True and "متوقف" in sent[-1]
    a.beat(False, now); assert len(sent) == 1                                       # لا تكرار
    a.beat(True, now); assert "رجع" in sent[-1]
    db = r.db
    db.x("INSERT INTO net_clients(host, role, usr, version, ip, last_seen, first_seen, site) VALUES(?,?,?,?,?,?,?,?)",
         ("BR-1", "branch", "", "", "10.0.0.7", "2026-12-12 09:50:00", "2026-12-12 08:00:00", "فرع"))
    db.x("INSERT INTO net_clients(host, role, usr, version, ip, last_seen, first_seen, site) VALUES(?,?,?,?,?,?,?,?)",
         ("BR-OLD", "branch", "", "", "10.0.0.8", "2026-12-10 09:50:00", "2026-12-01 08:00:00", ""))
    for i in range(3):
        netwatch.record(db, "BR-2", 1, 400.0, now - timedelta(minutes=3 * i))
    out = a.check(db, now)
    assert "off:BR-1" in out and "off:BR-OLD" not in out and "slow:BR-2" in out
    assert a.check(db, now) == []                                                    # لا تكرار خلال 6 ساعات
    assert a.check(db, datetime(2026, 12, 12, 22, 0)) == []                          # خارج الدوام
    r.set_setting("net_alerts", "0"); a2 = netwatch.Alerts(r, sender=sent.append); a2.conf = a.conf
    assert a2.check(db, now) == []


# ------------------------------------------------------------------ الصيانة الليلية
def test_nightly_maintenance():
    r = mk()
    g = lambda k, d="": r.setting(k, d)
    assert not netwatch.maint_due(g, datetime(2026, 12, 12, 1, 0))
    assert netwatch.maint_due(g, datetime(2026, 12, 12, 2, 45))
    assert not netwatch.maint_due(g, datetime(2026, 12, 12, 9, 0))
    lines, text = netwatch.nightly(r, datetime(2026, 12, 11, 2, 45), checkdb_fn=lambda db, deep: (True, ""))   # جمعة
    assert any("فحص السلامة الكامل: سليم" in x for x in lines) and "الصيانة الليلية" in text
    assert r.setting("maint_last") == "2026-12-11"
    assert netwatch.maint_due(g, datetime(2026, 12, 12, 2, 45)) and not netwatch.maint_due(g, datetime(2026, 12, 11, 3, 0))
    r.set_setting("maint_auto", "0"); assert not netwatch.maint_due(g, datetime(2026, 12, 12, 2, 45))
    lines, _ = netwatch.nightly(r, datetime(2026, 12, 12, 2, 45))
    assert not any("فحص السلامة" in x for x in lines)                                # ليس جمعة


def test_page_quality_chart():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import netdiag_page
    r = mk()
    netwatch.record(r.db, "PC-1", 1.0, 2.0, datetime.now())

    class W:
        net_role = "main"
    p = netdiag_page.NetDiagPage(r, None, W(), "/nonexistent")
    p.show_quality(netwatch.series(r.db, datetime.now().date().isoformat()), netwatch.summary(r.db, datetime.now().date().isoformat()), [])
    assert p.t_q.rowCount() == 1
    p.chart.resize(800, 260); p.chart.grab()
    p.m_on.setChecked(False); p.save_maint = p.save_maint
