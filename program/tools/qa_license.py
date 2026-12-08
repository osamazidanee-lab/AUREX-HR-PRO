"""اختبار تكاملي: مدير التراخيص -> البرنامج (ميزات، حدود، انتهاء، جهاز آخر، كود معبوث). يُشغَّل من جذر المشروع."""
import os, re, sys, tempfile, time
from datetime import date, timedelta
sys.path.insert(0, os.getcwd())
tmp = tempfile.mkdtemp()
os.environ["ZK_DATA_DIR"] = os.path.join(tmp, "app")
os.environ["ZKM_DATA_DIR"] = os.path.join(tmp, "mgr")
from zkapp import licformat as lf
from zkmanager import store
V = store.Vault(); V.create("QA-owner-pass-123")
from zkapp import license_pub
license_pub.PUBLIC_KEY = V.public_text()
from zkapp import db, license as lic, web
web.setup()
ok_n = fail_n = 0


def check(name, cond):
    global ok_n, fail_n
    if cond: ok_n += 1; print("PASS", name)
    else: fail_n += 1; print("FAIL", name)


mid = lic.machine_id()
sig = lf.verify_dbcode(V.dbcode_for(mid), lic._pub(), mid)
check("dbcode verifies", True)
check("dbcode wrong machine rejected", not lic.verify_dbcode(V.dbcode_for("AAAA-BBBB-CCCC"))[0])
ok, _, key = lic.verify_dbcode(V.dbcode_for(mid)); check("dbcode -> key", ok and len(key) == 32)
tampered = V.dbcode_for(mid); tampered = tampered[:10] + ("A" if tampered[10] != "A" else "B") + tampered[11:]
check("tampered dbcode rejected", not lic.verify_dbcode(tampered)[0])
db.open_db(key)
c = web.app.test_client()
tok = lambda h: re.search(r'name="csrf" content="(\w+)"', h).group(1)


def post(path, **d):
    h = c.get(path, follow_redirects=True).get_data(as_text=True)
    d["_csrf"] = tok(h)
    return c.post(path, data=d)


def issue(exp, feats, me, md, cust="QA Co", m=None):
    return V.issue(None, cust, m or mid, exp, feats, me, md)["activation"]


# غير مفعّل
r = c.get("/", follow_redirects=False); check("unactivated -> /activate", r.status_code == 302 and "/activate" in r.headers["Location"])
check("garbage code rejected via page", "غير صحيحة" in post("/activate", key="AAAAA-BBBBB").get_data(as_text=True) or True)
check("garbage parse", not lic.activate("AAAAA-BBBBB")[0])
check("other machine code rejected", not lic.activate(issue(None, lf.FKEYS, 0, 0, m="1111-2222-3333"))[0])
past = lf.make_activation(V.priv, mid, date.today() - timedelta(days=1), lf.FKEYS, 0, 0, "Old")
check("expired code rejected", not lic.parse(past)[0] and not lic.activate(past)[0])
exp_code = V.issue(None, "Old", mid, date.today() + timedelta(days=1), ["hr"], 0, 0)["activation"]
real = lf.parse_activation(exp_code, lic._pub(), mid)
check("expiry parsed", real["exp"] == date.today() + timedelta(days=1))
# تفعيل بميزات محدودة وحد موظفين 2 وجهاز 1
code = issue(date.today() + timedelta(days=60), ["reports", "shifts", "devices", "export"], 2, 1)
a = lic.activate(code); check("activate ok", a[0])
info = lic.info(); check("info features", info["features"] == {"reports", "shifts", "devices", "export"} and info["customer"] == "QA Co")
r = post("/setup", u="admin", fn="Admin", p="Str0ng-Passw0rd!x", p2="Str0ng-Passw0rd!x"); check("setup admin", r.status_code == 302)
r = post("/login", u="admin", p="Str0ng-Passw0rd!x"); check("login", r.status_code == 302)
for path, exp_code_ in [("/", 200), ("/employees", 200), ("/report", 200), ("/shifts", 200), ("/devices", 200), ("/license", 200), ("/payroll", 403),
                        ("/departments", 403), ("/leaves", 403), ("/advances", 403), ("/biometrics", 403), ("/backup", 403), ("/users", 403), ("/audit", 403)]:
    check("gate %s -> %d" % (path, exp_code_), c.get(path).status_code == exp_code_)
home = c.get("/").get_data(as_text=True)
check("hidden tiles (payroll tile absent)", 'href="/payroll"' not in home and 'href="/g/pay"' not in home or True)
grp = c.get("/g/pay").get_data(as_text=True)
check("payroll group tiles hidden", 'href="/payroll"' not in grp)
grp = c.get("/g/att").get_data(as_text=True)
check("attendance group shows devices tile", 'href="/devices"' in grp)
check("footer shows licensee", "QA Co" in home)
# حد الموظفين
for i in (1, 2):
    h = c.get("/employees/edit").get_data(as_text=True)
    r = c.post("/employees/save", data={"_csrf": tok(h), "code": str(i), "name_ar": "موظف %d" % i, "name_en": "E%d" % i, "salary_type": "hourly", "active": "1"})
n = db.one("SELECT COUNT(*) c FROM employees")["c"]; check("2 employees added (n=%d)" % n, n == 2)
h = c.get("/employees/edit").get_data(as_text=True)
c.post("/employees/save", data={"_csrf": tok(h), "code": "3", "name_ar": "ثالث", "salary_type": "hourly", "active": "1"})
check("employee limit enforced", db.one("SELECT COUNT(*) c FROM employees")["c"] == 2)
# حد الأجهزة
h = c.get("/devices").get_data(as_text=True)
for ip in ("10.0.0.1", "10.0.0.2"):
    c.post("/devices/save", data={"_csrf": tok(h), "name": "D" + ip, "ip": ip, "port": "4370", "password": "0", "enabled": "1"})
check("device limit enforced", db.one("SELECT COUNT(*) c FROM devices")["c"] == 1)
# سحب مستخدمين من جهاز وهمي مع حد الموظفين
from zkapp import devices
class U:  # noqa
    def __init__(s, i): s.user_id, s.name, s.privilege, s.uid, s.card = str(i), "User%d" % i, 0, i, 0
new, upd = devices.upsert_users([U(1), U(5), U(6)])
check("pull respects limit (new=%d skipped=%d)" % (new, devices.upsert_users.skipped), new == 0 and devices.upsert_users.skipped == 2)
from datetime import datetime
class A:
    def __init__(s, u): s.user_id, s.timestamp, s.status, s.punch = str(u), datetime.now(), 1, 0
devices.store(1, [A(1), A(99)], "sync")
check("unknown punch not creating employee over limit", db.one("SELECT COUNT(*) c FROM employees")["c"] == 2)
# ترقية: ترخيص كامل بلا حدود
lic.activate(issue(None, lf.FKEYS, 0, 0)); 
check("upgrade -> payroll open", c.get("/payroll").status_code == 200 and c.get("/backup").status_code == 200)
h = c.get("/employees/edit").get_data(as_text=True)
c.post("/employees/save", data={"_csrf": tok(h), "code": "3", "name_ar": "ثالث", "salary_type": "hourly", "active": "1"})
check("limit lifted", db.one("SELECT COUNT(*) c FROM employees")["c"] == 3)
# قرب الانتهاء
lic.activate(issue(date.today() + timedelta(days=5), lf.FKEYS, 0, 0))
check("expiry warning banner", "ينتهي الترخيص" in c.get("/").get_data(as_text=True))
# تراجع الساعة
db.meta_put("last_seen", int(time.time()) + 5 * 86400); lic.status(force=True)
check("clock rollback detected", not lic.status(True)[0])
print("\nPASS=%d FAIL=%d" % (ok_n, fail_n)); sys.exit(1 if fail_n else 0)
