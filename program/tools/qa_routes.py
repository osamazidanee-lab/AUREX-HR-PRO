"""يمرّ على كل صفحات GET في البرنامج (ترخيص كامل) ويتأكد أنه لا يوجد خطأ 500."""
import os, re, sys, tempfile
from datetime import datetime
sys.path.insert(0, os.getcwd())
tmp = tempfile.mkdtemp(); os.environ["ZK_DATA_DIR"] = tmp + "/a"; os.environ["ZKM_DATA_DIR"] = tmp + "/m"
from zkmanager import store
V = store.Vault(); V.create("QA-owner-pass-123")
from zkapp import license_pub, licformat as lf
license_pub.PUBLIC_KEY = V.public_text()
from zkapp import db, license as lic, web
web.setup(); mid = lic.machine_id()
ok, _, key = lic.verify_dbcode(V.dbcode_for(mid)); db.open_db(key)
lic.activate(V.issue(None, "QA", mid, None, lf.FKEYS, 0, 0)["activation"])
c = web.app.test_client(); tok = lambda h: re.search(r'name="csrf" content="(\w+)"', h).group(1)
h = c.get("/setup", follow_redirects=True).get_data(as_text=True)
c.post("/setup", data={"_csrf": tok(h), "u": "admin", "p": "Str0ng-Passw0rd!x", "p2": "Str0ng-Passw0rd!x"})
h = c.get("/login").get_data(as_text=True); c.post("/login", data={"_csrf": tok(h), "u": "admin", "p": "Str0ng-Passw0rd!x"})
db.x("INSERT INTO employees(code,name_ar,name_en,hourly_rate,salary_type) VALUES('7','أحمد','Ahmad',25,'hourly')")
db.insert_punches([(1, "7", datetime.now().replace(hour=h_, minute=1, second=0).strftime("%Y-%m-%d %H:%M:%S"), 1, 0, "sync") for h_ in (8, 16)])
bad = []; n = 0
paths = [r.rule for r in web.app.url_map.iter_rules() if "GET" in r.methods and not r.arguments and r.rule not in ("/logout", "/lock")]
paths += ["/g/hr", "/g/att", "/g/pay", "/g/rep", "/g/adm", "/payslip/7", "/payroll/adjust/7", "/employees/edit?id=1", "/report?month=" + datetime.now().strftime("%Y-%m"),
          "/report/export?emp=7&fmt=xlsx", "/report/export?emp=7&fmt=pdf", "/payroll/export?fmt=xlsx"]
for p in sorted(set(paths)):
    r = c.get(p); n += 1
    if r.status_code >= 500 or (r.status_code >= 400 and r.status_code not in (400, 404)):
        bad.append((p, r.status_code))
    print(r.status_code, p)
print("\nchecked", n, "pages; server errors:", bad); sys.exit(1 if bad else 0)
