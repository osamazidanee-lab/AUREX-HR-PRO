"""سيرفر تجريبي لفحص التطبيقين على جوال افتراضي: بيانات وهمية وقاعدة بالذاكرة. يكتب إعدادات الربط في ملف."""
import base64, json, os, sys, tempfile, time
from datetime import date, timedelta

os.environ["ZK_DESK_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "program"))
from zkdesk import mobile, schema          # noqa: E402
from zkdesk.repo import Repo               # noqa: E402
from zkdesk.sqlsrv import Db               # noqa: E402

db = Db.sqlite(); schema.create(db)
repo = Repo(db, bytes(range(32))); repo.add_shift("صباحي"); repo.set_setting("mobile_enabled", "1")
sara = repo.add_employee(code="7", name_ar="سارة أحمد", salary_type="monthly", base_salary=3000)
repo.add_employee(code="8", name_ar="محمود خليل", salary_type="hourly", hourly_rate=10)
lina = repo.add_employee(code="9", name_ar="لينا يوسف", salary_type="hourly", hourly_rate=12)
repo.set_employee_pin(sara, "4321")
tomorrow = (date.today() + timedelta(days=1)).isoformat()
repo.add_leave(lina, "annual", tomorrow, tomorrow, "سفر")

srv = mobile.Server(repo, 8787); srv.start()
st = srv.state
p = st.pair(st.new_code(), "جوال الفحص", "e2e", mobile.CERT_APP_SHA256, "127.0.0.1")
st.decide(p["pair_id"], True)
m = st.poll(p["pair_id"], p["poll"])
e = st.emp_pair("7", "4321", "جوال الفحص", "127.0.0.1")
base = {"host": "10.0.2.2", "port": "8787", "fp": srv.fingerprint}
cfg = {"mgr": {**base, "device": m["device_id"], "secret": m["secret"]},
       "emp": {**base, "device": e["emp_device_id"], "secret": e["secret"], "name": e["name"]}}
for k, v in cfg.items():
    with open(sys.argv[1] + "." + k, "w") as f:
        f.write(base64.b64encode(json.dumps(v).encode()).decode())
print("ready", flush=True)
while True:
    time.sleep(60)
