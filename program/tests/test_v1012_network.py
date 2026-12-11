"""10.12.0: نظام الشبكة — جهاز رئيسي (SQL Server) وأجهزة فرعية: رمز الربط، الربط، نقل البيانات، النبض، سكربت التثبيت."""
import json, os, sys
from datetime import datetime, timedelta
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import crypto, dbpass, netsys, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def _main_conf(tmp_path):
    """conn.json لجهاز رئيسي (SQL Server) بحساب اتصال مشفّر بمفتاح البيانات."""
    cf = str(tmp_path / "conn.json")
    blob = crypto.seal(crypto.subkey(KEY, "sqlpw"), json.dumps({"login": "zkapp_1", "pwd": "S3cret!"}), b"conn")
    netsys.write_conf(cf, {"server": ".\\SQLEXPRESS", "database": "ZKAttendancePro4", "cred": blob, "role": "main"})
    return cf


def test_roles(tmp_path):
    cf = str(tmp_path / "c.json")
    assert netsys.role(cf) == "single"
    netsys.write_conf(cf, {"kind": "sqlite", "file": "x.db"}); assert netsys.role(cf) == "single" and netsys.automation_allowed(cf)
    netsys.write_conf(cf, {"server": ".\\SQLEXPRESS", "database": "d", "cred": "x"}); assert netsys.role(cf) == "main"
    netsys.write_conf(cf, {"server": "10.0.0.9,1433", "database": "d", "cred": "x"}); assert netsys.role(cf) == "branch"
    assert not netsys.automation_allowed(cf)
    netsys.set_role(cf, "main"); assert netsys.role(cf) == "main"


def test_join_code_roundtrip_and_wrong_pin(tmp_path):
    cf = _main_conf(tmp_path)
    code = netsys.make_join_code(cf, KEY, "654321", ["192.168.1.10,1433"])
    assert code.startswith(netsys.JOIN_MAGIC) and "S3cret" not in code
    d = netsys.read_join_code(code[:40] + "\n" + code[40:], "654321")        # يتحمّل فواصل الأسطر عند اللصق
    assert d["master"] == KEY and d["login"] == "zkapp_1" and d["servers"] == ["192.168.1.10,1433"]
    with pytest.raises(ValueError, match="الرقم السري"):
        netsys.read_join_code(code, "0000")
    with pytest.raises(ValueError):
        netsys.read_join_code("hello", "654321")
    with pytest.raises(ValueError):
        netsys.make_join_code(cf, KEY, "1234")                                # رقم سري أقل من 6 خانات (100.12.1)
    lf = str(tmp_path / "l.json"); netsys.write_conf(lf, {"kind": "sqlite", "file": "x.db"})
    with pytest.raises(ValueError):
        netsys.make_join_code(lf, KEY, "654321")                                # جهاز منفرد لا يصدر رموزاً


def test_join_network_tries_addresses_and_saves_branch(tmp_path):
    cf = _main_conf(tmp_path); code = netsys.make_join_code(cf, KEY, "999999", ["10.0.0.1,1433", "10.0.0.2,1433"])
    data = netsys.read_join_code(code, "999999")
    bf, kf = str(tmp_path / "b" / "conn.json"), str(tmp_path / "b" / "dbkey.json")
    tried = []

    def connect(sv, dbname, login, pwd):
        tried.append(sv)
        if sv != "10.0.0.2,1433":
            raise OSError("no route")
        db = Db.sqlite(); schema.create(db); return db
    db, master, sv = netsys.join_network(bf, kf, data, "branchpw", connect=connect)
    assert sv == "10.0.0.2,1433" and tried == ["10.0.0.1,1433", "10.0.0.2,1433"] and master == KEY
    cfg = netsys.read_conf(bf); assert cfg["role"] == "branch" and cfg["server"] == sv
    assert dbpass.unlock(kf, "branchpw") == KEY                              # نفس مفتاح البيانات بكلمة سر محلية
    assert json.loads(crypto.unseal(crypto.subkey(KEY, "sqlpw"), cfg["cred"], b"conn"))["login"] == "zkapp_1"
    with pytest.raises(ConnectionError):
        netsys.join_network(bf, kf, data, "branchpw", connect=lambda *a: (_ for _ in ()).throw(OSError("down")))
    with pytest.raises(ValueError):
        netsys.join_network(bf, kf, data, "123", connect=connect)             # كلمة سر محلية ضعيفة


def test_migrate_copies_everything_with_same_key():
    src = Db.sqlite(); schema.create(src); r = Repo(src, KEY)
    d = r.add_department("المبيعات"); s = r.add_shift("صباحية")
    eid = r.add_employee(code="7", name_ar="أحمد", dept_id=d, shift_id=s, base_salary=3210, phone="0599")
    r.add_punches(1, [("7", "2026-12-10 08:00:00", 1, 0), ("7", "2026-12-10 16:00:00", 1, 1)])
    r.add_loan(eid, 500, 100, "2026-12"); r.set_setting("company_name", "شركة"); r.audit("admin", "x")
    dst = Db.sqlite(); log = []
    counts = netsys.migrate(src, dst, lambda t, p: log.append(p))
    assert counts["employees"] == 1 and counts["punches"] == 2 and log[-1] == 100
    assert not netsys.verify_copy(src, dst)
    r2 = Repo(dst, KEY); e = r2.employee(eid)
    assert e["name"] == "أحمد" and float(e["base_salary"]) == 3210 and e["phone"] == "0599"      # الحقول المشفّرة سليمة
    assert r2.setting("company_name") == "شركة" and r2.loans()[0]["amount"] == 500
    netsys.migrate(src, dst); assert len(r2.employees()) == 1                                   # إعادة النقل لا تكرّر


def test_heartbeat_and_clients():
    db = Db.sqlite(); schema.create(db)
    assert netsys.heartbeat(db, "main", "admin", "10.12.0", host="SERVER")
    assert netsys.heartbeat(db, "branch", "hr", "10.11.0", host="PC2")
    assert netsys.heartbeat(db, "branch", "hr2", "10.12.0", host="PC2")                         # تحديث لا تكرار
    db.x("UPDATE net_clients SET last_seen=? WHERE host=?", ((datetime.now() - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S"), "SERVER"))
    rows = {r["host"]: r for r in netsys.clients(db)}
    assert len(rows) == 2 and rows["PC2"]["online"] and rows["PC2"]["usr"] == "hr2" and not rows["SERVER"]["online"]
    netsys.forget_client(db, "PC2"); assert [r["host"] for r in netsys.clients(db)] == ["SERVER"]


def test_install_script_and_status(tmp_path):
    st = str(tmp_path / "status.txt")
    ps = netsys.install_script(str(tmp_path), "C:\\t\\SQL2025-SSEI-Expr.exe", "C:\\t\\msodbcsql18.msi", "Pw'1aA!", "PC\\owner", st)
    for must in ("/ACTION=Download", "/MEDIATYPE=Core", "/IACCEPTSQLSERVERLICENSETERMS", "/INSTANCENAME=SQLEXPRESS", "/SECURITYMODE=SQL", "/TCPENABLED=1",
                 "/AZUREEXTENSIONENABLED=0", "TcpPort -Value '1433'", "localport=1433", "IACCEPTMSODBCSQLLICENSETERMS=YES", "DONE|0", "FAIL|", "Pw''1aA!"):
        assert must in ps, must
    assert "$args" not in ps                                                  # متغيّر محجوز في PowerShell
    assert netsys.read_status(st)[1].startswith("بانتظار")
    open(st, "w", encoding="utf-8").write("15|تنزيل\n50|تثبيت\n"); assert netsys.read_status(st)[:3] == (50, "تثبيت", False)
    open(st, "a", encoding="utf-8").write("FAIL|exit 1\n"); p, t, done, err = netsys.read_status(st); assert done and err == "exit 1"
    open(st, "w", encoding="utf-8").write("100|DONE\nDONE|0\n"); assert netsys.read_status(st)[2:] == (True, None)
    assert netsys.SQL_SSEI_URL.startswith("https://download.microsoft.com/") and netsys.SQL_SSEI_URL.endswith("SQL2025-SSEI-Expr.exe")


def test_server_addresses():
    a = netsys.server_addresses()
    assert a[-1].endswith("\\SQLEXPRESS") and any(x.endswith(",1433") for x in a)


def test_network_page_and_dialogs(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import netpage, pages
    cf = _main_conf(tmp_path); monkeypatch.setattr(netpage, "_paths", lambda: (cf, str(tmp_path / "k.json")))
    pages.SYNC = True; db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    L = type("L", (), {"limits": lambda self: (0, 0), "info": {}})()
    pg = netpage.NetworkPage(r, L, None, "10.12.0"); pg.resize(1300, 800); pg.show(); pg.refresh(); app.processEvents()
    assert pg.h_role.big.text() == "رئيسي" and pg.act_box.count() >= 3
    netsys.set_role(cf, "branch"); pg.refresh(); assert pg.h_role.big.text() == "فرعي"
    pd = netpage.PairDialog(None, KEY); pd.pin.setText("246810"); pd.make()
    assert netsys.read_join_code(pd.code.toPlainText(), "246810")["master"] == KEY
    jd = netpage.JoinDialog(); jd.code.setPlainText("bad"); jd.pin.setText("1"); jd.pw.setText("abcdef"); jd.pw2.setText("abcdef"); jd.go()
    assert jd.err.text() and jd.db is None
    netpage.InstallDialog(None, migrate=False)
