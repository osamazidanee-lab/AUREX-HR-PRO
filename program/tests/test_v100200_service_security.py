"""100.20.0: وضع الخدمة، صيانة SQL عند التشغيل، الصيانة التلقائية أثناء العمل، وحماية المنافذ."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import netsec, netsys, netwatch, schema, sqldoctor, sqlrecover, svcmode
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); netsys.ensure_table(db); netwatch.ensure(db); return Repo(db, KEY)


# ------------------------------------------------------------------ وضع الخدمة
def test_service_marker_single_instance():
    m = svcmode.hold_marker(47498)
    if m is None:
        pytest.skip("المنفذ مستخدم")
    try:
        assert svcmode.service_running(47498) and svcmode.hold_marker(47498) is None
    finally:
        m.close()
    assert not svcmode.service_running(47498)
    assert svcmode.is_service(["x", "--service"]) and not svcmode.is_service(["x"])


def test_service_task_script_never_stores_password():
    s = svcmode.install_script("C:\\t\\st.txt", exe="C:\\AUREX\\AUREX_HR_PRO.exe", args="--service")
    assert "Get-Credential" in s and "-AtStartup" in s and "-RunLevel Highest" in s and "RestartCount 999" in s
    assert "--service" in s and "Out-File" not in s.split("$p = $c")[1].split("Register")[0]           # كلمة السر لا تُكتب لأي ملف
    assert "$p = $null" in s
    assert "Unregister-ScheduledTask" in svcmode.remove_script("x")
    assert svcmode.task_installed(runner=lambda a: 0) and not svcmode.task_installed(runner=lambda a: 1)


# ------------------------------------------------------------------ صيانة SQL عند التشغيل
def test_heal_states():
    st = {"s": "RECOVERY_PENDING", "u": "MULTI_USER"}; ran = []

    def q(sql):
        return [{"state_desc": st["s"], "user_access_desc": st["u"]}]

    def x(sql):
        ran.append(sql)
        if "SET ONLINE" in sql:
            st["s"] = "ONLINE"
    ok, log = sqlrecover.heal(q, x, "ZK", sleep=lambda s: None)
    assert ok and any("SET ONLINE" in r for r in ran) and not any("ALLOW_DATA_LOSS" in r for r in ran)
    # تلف: ONLINE يفشل أول مرة ← EMERGENCY + REPAIR_REBUILD الآمن فقط
    st.update(s="SUSPECT"); ran.clear(); calls = {"n": 0}

    def x2(sql):
        ran.append(sql)
        if "SET ONLINE" in sql:
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("cannot")
            st["s"] = "ONLINE"
    ok, log = sqlrecover.heal(q, x2, "ZK", sleep=lambda s: None)
    assert ok and any("REPAIR_REBUILD" in r for r in ran) and any("MULTI_USER" in r for r in ran)
    assert not any("ALLOW_DATA_LOSS" in r for r in ran)
    # وضع مستخدم واحد عالق
    st.update(s="ONLINE", u="SINGLE_USER"); ran.clear()

    def x3(sql):
        ran.append(sql); st["u"] = "MULTI_USER"
    assert sqlrecover.heal(q, x3, "ZK", sleep=lambda s: None)[0] and "MULTI_USER" in ran[0]
    # لا يمكن إصلاحه بأمان: لا حذف، ويطلب نسخة
    st.update(s="SUSPECT", u="MULTI_USER")

    def bad(sql):
        raise RuntimeError("no")
    ok, log = sqlrecover.heal(q, bad, "ZK", sleep=lambda s: None)
    assert not ok and "نسخة احتياطية" in log[-1]


def test_boot_recover_starts_service_and_waits(tmp_path):
    cf = str(tmp_path / "c.json")
    netsys.write_conf(cf, {"kind": "mssql", "role": "main", "server": "localhost,1433", "database": "ZK"})
    up = {"v": False}; started = []

    def starter(name):
        started.append(name); up["v"] = True; return True
    q = lambda sql: [{"state_desc": "ONLINE", "user_access_desc": "MULTI_USER"}]
    ok, log = sqlrecover.boot_recover(cf, probe=lambda h, p: up["v"], starter=starter, runner=lambda sv: (type("C", (), {"close": lambda s: None})(), q, lambda s: None),
                                      sleep=lambda s: None)
    assert ok and started and "تم" in log[0]
    up["v"] = False
    ok, log = sqlrecover.boot_recover(cf, probe=lambda h, p: False, starter=lambda n: False, sleep=lambda s: None, port_wait=0)
    assert not ok and "لم يرد" in log[-1]
    netsys.write_conf(cf, {"kind": "mssql", "role": "branch", "server": "x"})
    assert sqlrecover.boot_recover(cf) == (False, [])                 # الجهاز الفرعي لا يصلح السيرفر


# ------------------------------------------------------------------ الصيانة التلقائية أثناء العمل
def test_auto_heal_defers_disruptive_work():
    r = mk(); fixed = []
    res = [{"key": "indexes", "group": "", "title": "فهارس", "status": "warn", "detail": "", "fix": "indexes"},
           {"key": "rcsi", "group": "", "title": "قراءة", "status": "warn", "detail": "", "fix": "options"},
           {"key": "checkdb", "group": "", "title": "سلامة", "status": "bad", "detail": "", "fix": "repair"}]
    done, alert = netwatch.auto_heal(r, check_fn=lambda: res, fixer=lambda keys: fixed.extend(keys) or [("x", "تم")])
    assert fixed == ["indexes"] and "repair" not in fixed and alert and "الليلة" in alert
    assert r.setting("heal_repair") == "1" and r.setting("heal_options") == "1"
    done, alert = netwatch.auto_heal(r, check_fn=lambda: [], fixer=lambda k: [])
    assert done == [] and alert is None


def test_nightly_repairs_when_flagged():
    r = mk(); r.set_setting("heal_repair", "1"); called = []
    from datetime import datetime
    lines, _ = netwatch.nightly(r, datetime(2026, 12, 13, 2, 45), checkdb_fn=lambda db, deep: called.append(deep) or (True, ""))
    assert called == [True] and r.setting("heal_repair") == "0"


# ------------------------------------------------------------------ حماية المنافذ
def test_port_rules_and_conf(tmp_path):
    with pytest.raises(ValueError):
        netsec.check_port(80)
    with pytest.raises(ValueError):
        netsec.check_port(8787, 8787)
    with pytest.raises(ValueError):
        netsec.check_port(70000)
    assert netsec.check_port("41733") == 41733
    cf = str(tmp_path / "c.json")
    netsys.write_conf(cf, {"kind": "mssql", "role": "main", "server": "localhost,1433", "database": "ZK"})
    assert netsec.sql_port(cf) == 1433
    assert netsec.set_port_in_conf(cf, 41733) == "localhost,41733" and netsec.sql_port(cf) == 41733
    netsys.write_conf(cf, {"kind": "mssql", "role": "main", "server": ".\\SQLEXPRESS", "database": "ZK"})
    netsec.set_port_in_conf(cf, 41733)
    assert netsys.read_conf(cf)["server"] == ".\\SQLEXPRESS" and netsec.sql_port(cf) == 41733
    assert all(a.endswith(",41733") for a in netsys.server_addresses(netsys.conf_port(cf))[:-1])


def test_harden_script_content():
    s = netsec.harden_script(41733)
    assert "TcpPort -Value '41733'" in s and "TcpDynamicPorts -Value ''" in s and "remoteip=localsubnet" in s
    assert "profile=private,domain" in s and "SQLBrowser" in s and "'xp_cmdshell',0" in s and "Restart-Service" in s
    s2 = netsec.harden_script(41733, subnet_only=False, browser_off=False, cmdshell_off=False)
    assert "localsubnet" not in s2 and "SQLBrowser" not in s2 and "xp_cmdshell" not in s2


def test_security_audit():
    r = mk()
    import tempfile
    cf = os.path.join(tempfile.mkdtemp(), "c.json")
    netsys.write_conf(cf, {"kind": "mssql", "role": "main", "server": "localhost,1433"})
    res = {x["key"]: x for x in netsec.audit(r.db, cf, 8787, fw=(True, False), browser=True)}
    assert res["port"]["status"] == "warn" and res["firewall"]["status"] == "warn" and res["browser"]["status"] == "warn"
    netsys.write_conf(cf, {"kind": "mssql", "role": "main", "server": "localhost,41733"})
    res = {x["key"]: x for x in netsec.audit(r.db, cf, None, fw=(True, True), browser=False)}
    assert all(x["status"] in ("ok", "info") for x in res.values())
    out = "Rule Name: AUREX HR PRO SQL\nRemoteIP:                             LocalSubnet\n"
    assert netsec.firewall_scope(runner=lambda: out) == (True, True)
    assert netsec.firewall_scope(runner=lambda: out.replace("LocalSubnet", "Any")) == (True, False)
    assert netsec.firewall_scope(runner=lambda: "No rules match") == (False, False)


def test_responder_reports_current_port():
    from zkdesk import netdisc
    rsp = netdisc.Responder(KEY, "ZK", port=47497, sql_port=lambda: 41733)
    if not rsp.start():
        pytest.skip("UDP")
    try:
        f = netdisc.broadcast_find(KEY, "ZK", wait=1.0, port=47497, targets=["127.0.0.1"])
        assert f and f[0]["port"] == 41733
    finally:
        rsp.stop()


def test_secsrv_page(tmp_path):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import secsrv_page
    r = mk(); cf = str(tmp_path / "c.json"); netsys.write_conf(cf, {"kind": "mssql", "role": "main", "server": "localhost,1433"})

    class W:
        net_role = "main"
    p = secsrv_page.SecSrvPage(r, None, W(), cf)
    p.show_svc(True, True); assert not p.b_on.isVisibleTo(p) and "مفعّل" in p.svc_chip.text()
    p.show_svc(False, False); assert p.b_on.isVisibleTo(p)
    p.show_checks(netsec.audit(r.db, cf, None, fw=(True, False), browser=True)); assert p.t.rowCount() >= 3
    assert p.port.value() == 1433


# ------------------------------------------------------------------ السرعة
def test_settings_one_roundtrip_on_sql_server():
    class FakeDb:
        kind = "mssql"

        def __init__(self):
            self.n, self.meta = 0, {"cfg_a": "1", "cfg_b": "x"}

        def q(self, sql, params=()):
            self.n += 1; return [{"k": k, "v": v} for k, v in self.meta.items()]

        def one(self, sql, params=()):
            self.n += 1; v = self.meta.get(params[0]); return {"v": v} if v is not None else None

        def x(self, sql, params=()):
            self.meta[params[1]] = params[0]; return 1

        def insert(self, t, d):
            self.meta[d["k"]] = d["v"]
    db = FakeDb(); r = Repo(db, KEY); db.n = 0          # 100.53.0: قراءة تاريخ «بصمة يوم الراحة» مرة عند الفتح، والعدّ للإعدادات بعدها
    assert r.setting("a") == "1" and r.setting("b") == "x" and r.setting("zz", "d") == "d" and db.n == 1
    r.set_setting("a", "2"); assert r.setting("a") == "2"
    r.set_setting("new", "v"); assert r.setting("new") == "v"


def test_banner_animation_stops_by_itself():
    from PySide6.QtWidgets import QApplication, QFrame
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui.bg import BannerFX, AnimatedBackground
    f = QFrame(); f.resize(400, 120); fx = BannerFX(f); f.show(); app.processEvents()
    assert fx.timer.isActive()
    for _ in range(BannerFX.RUN_TICKS + 2):
        fx._tick()
    assert not fx.timer.isActive()
    BannerFX.ENABLED = False; fx._play(); assert not fx.timer.isActive(); BannerFX.ENABLED = True
    bg = AnimatedBackground(); bg.show(); bg.set_theme("home")
    assert not bg.findChildren(type(fx.timer))                                   # 100.28.0: الخلفية ثابتة — بلا أي مؤقّت
    from zkdesk.gui import glassui
    glassui.shadow(f); assert f.graphicsEffect() is None                         # لا ظل ثقيل على البطاقات


def test_ui_never_waits_on_dead_server(monkeypatch):
    """100.21.1: بعد انقطاع، الواجهة ترفض فوراً 15 ثانية بدل انتظار مهلة الاتصال مع كل شاشة؛ الخلفية تعيد الاتصال."""
    import threading, time
    from zkdesk import sqlsrv
    monkeypatch.setattr(sqlsrv, "RETRY_WAITS", (0,))
    pool = sqlsrv._ConnPool("x", 2); calls = []

    class Dead:
        def cursor(self):
            raise RuntimeError("('08S01', 'Communication link failure')")
        def rollback(self):
            raise RuntimeError("dead")
        def close(self):
            pass
    state = {"up": False}
    import test_v100180_net_units as T
    pool._new_conn = lambda: calls.append(1) or (T._Conn(dead=False) if state["up"] else Dead())
    db = Db(None, "mssql", pool)
    with pytest.raises(ConnectionError):
        db.q("SELECT 1")
    n = len(calls); t0 = time.time()
    with pytest.raises(ConnectionError):
        db.q("SELECT 1")                                          # فوري — بلا محاولة اتصال جديدة
    assert len(calls) == n and time.time() - t0 < 0.1 and db.link_down
    state["up"] = True; out = {}
    th = threading.Thread(target=lambda: out.setdefault("r", db.q("SELECT 1"))); th.start(); th.join()
    assert out["r"] == [{"x": 1}] and not db.link_down                # نبضة الخلفية رجّعت الاتصال
    assert db.q("SELECT 1") == [{"x": 1}]
