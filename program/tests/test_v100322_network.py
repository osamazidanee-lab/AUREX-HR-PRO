"""100.32.2: إصلاحات وضع الشبكة — الفرع يجرّب العناوين المحفوظة من رمز الربط عند البحث عن الرئيسي، رسالة «الجهاز
الرئيسي غير متاح» مع إعادة المحاولة، وقت السيرفر لحالة «متصل الآن»، ورقم بصمة لا يتكرر لو أضاف جهازان موظفاً بنفس الوقت."""
import os, sys
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import netdisc, netsys, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def _branch(tmp_path, **kw):
    cf = str(tmp_path / "conn.json")
    cfg = {"kind": "mssql", "role": "branch", "server": "192.168.1.5,1433", "database": "ZK", "main": "SRV"}
    cfg.update(kw); netsys.write_conf(cf, cfg)
    return cf


def test_rediscover_tries_saved_join_code_addresses(tmp_path):
    cf = _branch(tmp_path, servers=["192.168.1.5,1433", "vpn.example.lan,14330", "SRV\\SQLEXPRESS"])
    up = {("vpn.example.lan", 14330)}                                     # فرع بعيد: النداء العام لا يصل، الـ VPN يعمل
    new = netdisc.rediscover(cf, KEY, probe=lambda h, p: (h, p) in up, finder=lambda k, db: [],
                             resolver=lambda n: (_ for _ in ()).throw(OSError("no dns")))
    assert new == "vpn.example.lan,14330"
    assert netsys.read_conf(cf)["server"] == "vpn.example.lan,14330"      # يبدأ بالعنوان الناجح المرة القادمة


def test_rediscover_signed_reply_still_first(tmp_path):
    cf = _branch(tmp_path, servers=["192.168.1.5,1433", "192.168.1.9,1433"])
    up = {("192.168.1.9", 1433), ("192.168.1.77", 1433)}
    signed = [{"host": "SRV", "ips": ["192.168.1.77"], "port": 1433, "db": "ZK", "from": "192.168.1.66"}]
    new = netdisc.rediscover(cf, KEY, probe=lambda h, p: (h, p) in up, finder=lambda k, db: signed, resolver=lambda n: "1.1.1.1")
    assert new == "192.168.1.77,1433"                                     # الرد الموقّع قبل العناوين المحفوظة


def test_rediscover_main_role_unchanged(tmp_path):
    cf = _branch(tmp_path, role="main", servers=["10.0.0.9,1433"])
    assert netdisc.rediscover(cf, KEY, probe=lambda h, p: True, finder=lambda k, db: []) is None


def test_heartbeat_and_clients_use_db_clock():
    db = Db.sqlite(); schema.create(db)
    assert isinstance(netsys.db_now(db), datetime)
    assert netsys.heartbeat(db, "branch", "hr", "100.32.2", host="PC2") and netsys.clients(db)[0]["online"]


class _FakeMs:
    """قاعدة SQL Server وهمية: GETDATE يرجع وقت السيرفر."""
    kind = "mssql"
    def one(self, sql, args=()):
        return {"t": "2030-01-02 03:04:05"}


def test_db_now_reads_server_time():
    assert netsys.db_now(_FakeMs()) == datetime(2030, 1, 2, 3, 4, 5)


def test_device_uid_taken_by_other_pc_is_reassigned():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    s = r.next_device_uid()                                               # نافذتان مفتوحتان على جهازين اقترحتا نفس الرقم
    a = r.add_employee(code="1", name_ar="أ", device_uid=s)
    b = r.add_employee(code="2", name_ar="ب", device_uid=s)
    ua, ub = int(r.employee(a)["device_uid"]), int(r.employee(b)["device_uid"])
    assert ua == s and ub != ua and ub > 0
    c = r.add_employee(code="40", name_ar="ج", device_uid=40)              # رقم حر يُحترم كما أدخله المستخدم
    assert int(r.employee(c)["device_uid"]) == 40


def test_unreachable_dialog_strings_translated():
    from zkdesk import i18n_en
    for s in ("الجهاز الرئيسي غير متاح", "إعادة المحاولة", "• جرّبنا كل عناوين السيرفر المحفوظة:"):
        assert s in i18n_en.EXTRA
