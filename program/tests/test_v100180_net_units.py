"""100.18.0: فحص الشبكة والسرعة، فحص وإصلاح SQL، الصمود عند انقطاع السيرفر، والفروع المستقلة."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import json
import pytest
from zkdesk import netdiag, perms, schema, sqldoctor, sqlsrv, workunits, mobile
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


# ------------------------------------------------------------------ الشبكة
def test_stats_and_grades():
    s = netdiag.stats([1.0, 2.0, None, 3.0])
    assert s["min"] == 1.0 and s["max"] == 3.0 and s["loss"] == 25.0 and s["avg"] == 2.0
    assert netdiag.stats([None, None])["loss"] == 100.0
    assert netdiag.grade_latency(1)[0] == "ok" and netdiag.grade_latency(30)[0] == "warn" and netdiag.grade_latency(None)[0] == "bad"
    assert netdiag.grade_speed(50)[1] == "ممتازة" and netdiag.grade_speed(1)[0] == "bad"


def test_parse_ping_any_language():
    en = "Reply from 10.0.0.5: bytes=32 time=3ms TTL=128\nReply from 10.0.0.5: bytes=32 time<1ms TTL=128\nRequest timed out."
    assert netdiag.parse_ping(en) == [3.0, 1.0]
    ar = "رد من 10.0.0.5: البايت=32 الوقت=4مللي ث TTL=128\nرد من 10.0.0.5: البايت=32 الوقت<1مللي ث TTL=128"
    assert netdiag.parse_ping(ar) == [4.0, 1.0]
    lx = "64 bytes from 10.0.0.5: icmp_seq=1 ttl=64 time=0.41 ms"
    assert netdiag.parse_ping(lx) == [0.5]
    assert netdiag.ping("10.0.0.5", 3, runner=lambda h, c: en) == [3.0, 1.0, None]


def test_full_run(tmp_path):
    r = mk(); cf = str(tmp_path / "conn.json"); json.dump({"server": "10.0.0.9,1433", "role": "branch"}, open(cf, "w"))
    clients = [{"host": "PC-1", "role": "main", "ip": "10.0.0.9", "usr": "admin", "version": "100.18.0", "site": "المقر", "last_seen": "2026-12-12 10:00:00", "online": True},
               {"host": "PC-2", "role": "branch", "ip": "10.0.0.7", "usr": "", "version": "", "site": "", "last_seen": "2026-12-11 10:00:00", "online": False}]
    rep = netdiag.run(r.db, cf, "branch", probe=lambda h, p, t: 1.2 if (h, p) == ("10.0.0.9", 1433) else None,
                      pinger=lambda h, c: "Reply from x: bytes=32 time=2ms TTL=128\n" * c, clients_fn=lambda db: clients)
    assert rep["server"] == "10.0.0.9:1433" and rep["tcp"]["avg"] == 1.2 and rep["tcp"]["loss"] == 0
    assert rep["devices"][0]["ping"]["avg"] == 2.0 and rep["devices"][1]["ping"] is None
    assert rep["score"] >= 85 and "ممتازة" in rep["advice"][0]
    down = netdiag.run(r.db, cf, "branch", probe=lambda h, p, t: None, clients_fn=lambda db: [])
    assert down["score"] == 0 and "لا يرد" in down["advice"][0]


# ------------------------------------------------------------------ SQL
def test_sqldoctor_sqlite():
    r = mk()
    res = sqldoctor.check(r.db)
    assert res[0]["key"] == "checkdb" and res[0]["status"] == sqldoctor.OK
    out = sqldoctor.repair(r.db, ["indexes", "stats"])
    assert [t for t, _ in out] == ["إنشاء الفهارس الناقصة", "تحديث الإحصائيات"]


class FakeMs:
    kind = "mssql"

    def __init__(self, opts):
        self.opts, self.calls = opts, []

    def one(self, sql, params=()):
        if "sys.databases" in sql:
            return self.opts
        if "suspect_pages" in sql or "blocking_session_id" in sql:
            return {"n": 0}
        if "dm_db_log_space_usage" in sql:
            return {"mb": 5000.0, "pct": 90.0}
        if "dm_os_volume_stats" in sql:
            return {"free_gb": 50.0, "total_gb": 200.0, "drv": "C:\\"}
        if "dm_db_stats_properties" in sql:
            return {"n": 0}
        raise RuntimeError("no")

    def q(self, sql, params=()):
        if "sys.indexes" in sql and "dm_db_index_physical_stats" not in sql:
            return [{"name": n} for n, _, _ in sqldoctor.health.INDEXES]
        return []


def test_sqldoctor_mssql_checks_and_fixes():
    o = {"state_desc": "ONLINE", "user_access_desc": "MULTI_USER", "recovery_model_desc": "FULL", "page_verify_option_desc": "TORN_PAGE_DETECTION",
         "ac": 1, "ash": 0, "rcsi": 0, "si": 0, "asy": 0, "trt": 0, "lrw": "LOG_BACKUP"}
    db = FakeMs(o)
    res = sqldoctor.check(db, checkdb_fn=lambda d, deep: (True, ""), service_fn=lambda: ("manual", True))
    st = {r["key"]: r["status"] for r in res}
    assert st["checkdb"] == "ok" and st["checksum"] == "warn" and st["rcsi"] == "warn" and st["autoclose"] == "bad"
    assert st["service"] == "bad" and st["log"] == "warn" and st["recovery_time"] == "warn"
    keys = sqldoctor.fix_keys(res)
    assert {"options", "log", "service"} <= set(keys)
    ran = []
    out = sqldoctor.repair(db, ["options", "log"], backup_fn=lambda: ran.append("bk"), ex=lambda s: ran.append(s))
    assert ran[0] == "bk" and any("PAGE_VERIFY CHECKSUM" in s for s in ran) and any("READ_COMMITTED_SNAPSHOT ON" in s for s in ran)
    assert "ALTER DATABASE CURRENT SET RECOVERY SIMPLE" in ran and not any("DELETE" in s.upper() or "DROP" in s.upper() for s in ran[1:])
    bad = sqldoctor.repair(db, ["repair"], backup_fn=lambda: (_ for _ in ()).throw(RuntimeError("x")))
    assert "لم يُنفَّذ أي إصلاح" in bad[0][1]


def test_checkdb_corruption_reported():
    db = FakeMs({"state_desc": "ONLINE"})
    ok, msg = sqldoctor.checkdb(db, runner=lambda s: (_ for _ in ()).throw(RuntimeError("Msg 8928 Object ID 5: page could not be processed")))
    assert ok is False and "8928" in msg


# ------------------------------------------------------------------ انقطاع السيرفر
class _Cur:
    def __init__(self, conn):
        self.conn, self.description, self.rowcount = conn, None, 1

    def execute(self, sql, p=()):
        if self.conn.dead:
            raise RuntimeError("('08S01', '[08S01] Communication link failure')")
        self.description = [("x",)]

    def fetchall(self):
        return [(1,)]


class _Conn:
    def __init__(self, dead):
        self.dead = dead

    def cursor(self):
        return _Cur(self)

    def commit(self):
        pass

    def rollback(self):
        if self.dead:
            raise RuntimeError("dead")

    def close(self):
        pass


def test_read_survives_server_restart(monkeypatch):
    monkeypatch.setattr(sqlsrv, "RETRY_WAITS", (0,))
    pool = sqlsrv._ConnPool("x", 2)
    made = []
    pool._new_conn = lambda: made.append(1) or _Conn(dead=len(made) == 1)       # أول اتصال ميت (السيرفر طُفي) والتالي سليم
    db = Db(None, "mssql", pool)
    assert db.q("SELECT 1") == [{"x": 1}] and len(made) == 2
    pool2 = sqlsrv._ConnPool("x", 2); pool2._new_conn = lambda: _Conn(dead=True)
    db2 = Db(None, "mssql", pool2)
    with pytest.raises(ConnectionError) as e:
        db2.x("UPDATE t SET a=1")
    assert "البيانات المحفوظة سليمة" in str(e.value)
    with pytest.raises(ConnectionError):
        db2.q("SELECT 1")


# ------------------------------------------------------------------ الفروع المستقلة
def test_units_scope_devices_mobile_geo():
    r = mk()
    d1, d2 = r.add_department("الإدارة"), r.add_department("فرع الصناعية")
    dv1, dv2 = r.save_device(None, "جهاز المقر", "10.0.0.20"), r.save_device(None, "جهاز الفرع", "10.0.1.20")
    e1 = r.add_employee(code="1", name_ar="أحمد", dept_id=d1); e2 = r.add_employee(code="2", name_ar="سامي", dept_id=d2)
    with pytest.raises(ValueError):
        workunits.upsert(r, {"name": "فرع", "depts": []})
    u = workunits.upsert(r, {"name": "فرع الصناعية", "depts": [d2], "devices": [dv2], "mobile_punch": False,
                             "geo": {"lat": 31.5, "lon": 34.4, "radius": 200}})
    with pytest.raises(ValueError):
        workunits.upsert(r, {"name": "آخر", "depts": [d2]})                 # القسم لفرع واحد فقط
    workunits.add_unit_user(r, u, "branch2", "مدير الفرع", "Br@nch2026!x", "manager")
    us = [x for x in r.users() if x["username"] == "branch2"][0]
    assert perms.scope(us) == {d2} and len(workunits.unit_users(r, u)) == 1
    g = perms.granted(us) if hasattr(perms, "granted") else None
    r.scope = perms.scope(us)
    assert [e["name"] for e in r.employees()] == ["سامي"] and [d["name"] for d in r.devices()] == ["جهاز الفرع"]
    r.scope = None
    assert len(r.devices()) == 2
    assert workunits.mobile_allowed(r, r.employee(e1)) and not workunits.mobile_allowed(r, r.employee(e2))
    with pytest.raises(mobile.ApiError) as ex:
        mobile.do_checkin(r, e2, {})
    assert "غير مفعّلة لفرعك" in str(ex.value.args)
    assert workunits.geo_for(r, r.employee(e2)) == (31.5, 34.4, 200.0) and workunits.geo_for(r, r.employee(e1)) is None
    from zkdesk import phonebox
    assert phonebox.geo_check(r, [31.5, 34.4], (31.5, 34.4, 200.0))[0] is True
    assert phonebox.geo_check(r, [31.6, 34.4], (31.5, 34.4, 200.0))[0] is False        # نطاق الفرع يُفرض حتى لو نطاق الشركة مطفأ
    workunits.remove(r, u["id"]); assert workunits.load(r) == []


def test_pages_build(tmp_path):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import netdiag_page, units_page
    r = mk(); cf = str(tmp_path / "c.json"); json.dump({"server": "127.0.0.1,1", "role": "main"}, open(cf, "w"))
    d = r.add_department("فرع"); workunits.upsert(r, {"name": "فرع ب", "depts": [d]})

    class W:
        net_role = "main"
    p = netdiag_page.NetDiagPage(r, None, W(), cf)
    p.show_net({"score": 92, "tcp": netdiag.stats([1, 1.2, 0.9]), "sql": netdiag.stats([2, 2.1]), "speed": 64.0,
                "devices": [{"host": "SRV", "role": "main", "ip": "10.0.0.9", "site": "", "user": "admin", "last_seen": "x", "online": True, "me": True, "ping": None}],
                "advice": ["ممتاز"]})
    assert p.t_dev.rowCount() == 1 and "92" in p.k_score.val.text()
    p.show_sql(sqldoctor.check(r.db)); assert p.t_sql.rowCount() >= 2
    up = units_page.UnitsPage(r, None); up.refresh(); assert up.grid.count() == 1
    dlg = units_page.UnitDialog(r, None); assert dlg.depts.count() == 1
