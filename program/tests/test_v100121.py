"""100.12.1: إصلاحات وضع الشبكة — ترخيص كل جهاز منفصل على القاعدة المشتركة، عناوين بديلة للفرع، وقت السيرفر للنبض،
رقم سري للربط 6 خانات، ورقم بصمة لا يتكرر لو أضاف جهازان موظفاً بنفس الوقت."""
import json, os, sys
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import licensing, netsys, schema, sqlsrv
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def test_license_keys_are_per_machine_on_shared_server(monkeypatch):
    db = Db.sqlite(); schema.create(db)
    monkeypatch.setattr(licensing.lic, "machine_id", lambda: "PC-A")
    L = licensing.Licensing(db, path="/nonexistent/license.dat")
    assert L._mkey("last_seen") == "last_seen"                          # جهاز منفرد: المفتاح القديم كما هو
    L._put("react_epoch", licensing.REACTIVATION_EPOCH)                 # جهاز فُعّل قبل 100.12.1 (المفتاح العام فقط)
    db.kind = "mssql"
    a = L._mkey("last_seen")
    monkeypatch.setattr(licensing.lic, "machine_id", lambda: "PC-B")
    b = L._mkey("last_seen")
    assert a == "last_seen@PC-A" and b == "last_seen@PC-B" and a != b   # ساعة جهاز لا تقفل جهازاً آخر
    # لا يُطلب منه تفعيل جديد بعد التحديث
    assert int(L._get(L._mkey("react_epoch"), "") or L._get("react_epoch", "0")) == licensing.REACTIVATION_EPOCH


def test_branch_tries_other_server_addresses_and_remembers(tmp_path):
    cf = str(tmp_path / "conn.json")
    cfg = {"server": "192.168.1.5,1433", "database": "D", "cred": "x", "role": "branch",
           "servers": ["192.168.1.5,1433", "MAINPC,1433", "MAINPC\\SQLEXPRESS"]}
    netsys.write_conf(cf, cfg); tried = []

    def connect(sv):
        tried.append(sv)
        if sv != "MAINPC,1433":
            raise OSError("down")
        return "DB"
    assert sqlsrv._open_with_fallback(cf, cfg, {}, connect) == "DB"
    assert tried == ["192.168.1.5,1433", "MAINPC,1433"]
    assert netsys.read_conf(cf)["server"] == "MAINPC,1433"              # يبدأ بالعنوان الناجح المرة القادمة
    with pytest.raises(OSError):
        sqlsrv._open_with_fallback(cf, cfg, {}, lambda sv: (_ for _ in ()).throw(OSError("all down")))
    main = dict(cfg, role="main"); tried.clear()                        # الرئيسي لا يجرّب عناوين الفروع
    with pytest.raises(OSError):
        sqlsrv._open_with_fallback(cf, main, {}, lambda sv: (tried.append(sv), (_ for _ in ()).throw(OSError("x")))[1])
    assert tried == ["192.168.1.5,1433"]


def test_heartbeat_uses_db_clock():
    db = Db.sqlite(); schema.create(db)
    assert isinstance(netsys.db_now(db), datetime)
    assert netsys.heartbeat(db, "branch", "hr", "100.12.1", host="PC2") and netsys.clients(db)[0]["online"]


def test_join_pin_at_least_six(tmp_path):
    from zkdesk import crypto
    cf = str(tmp_path / "c.json")
    netsys.write_conf(cf, {"server": ".\\SQLEXPRESS", "database": "D", "role": "main",
                           "cred": crypto.seal(crypto.subkey(KEY, "sqlpw"), json.dumps({"login": "l", "pwd": "p"}), b"conn")})
    with pytest.raises(ValueError, match="6"):
        netsys.make_join_code(cf, KEY, "12345")
    assert netsys.read_join_code(netsys.make_join_code(cf, KEY, "123456", ["10.0.0.1,1433"]), "123456")["master"] == KEY


def test_device_uid_taken_by_other_pc_is_reassigned():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    s = r.next_device_uid()                                             # نافذتان مفتوحتان على جهازين اقترحتا نفس الرقم
    a = r.add_employee(code="1", name_ar="أ", device_uid=s)
    b = r.add_employee(code="2", name_ar="ب", device_uid=s)
    ua, ub = int(r.employee(a)["device_uid"]), int(r.employee(b)["device_uid"])
    assert ua == s and ub != ua and ub > 0
    c = r.add_employee(code="40", name_ar="ج", device_uid=40)            # رقم حر يُحترم كما أدخله المستخدم
    assert int(r.employee(c)["device_uid"]) == 40
