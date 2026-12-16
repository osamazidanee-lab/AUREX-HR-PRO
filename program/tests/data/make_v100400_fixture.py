"""يبني قاعدة 100.40.0 واقعية بكود 100.40.0 نفسه ويكتب صفوفها الخام (مشفّرة بمفتاح الاختبار) + مخرجات 100.40.0 المتوقعة
+ نسخة احتياطية حقيقية من 100.40.0 — يستعملها tests/test_v100410_upgrade.py.
إعادة التوليد:  git worktree add /tmp/v400 16cdb33
                python tests/data/make_v100400_fixture.py /tmp/v400/program tests/data/v100400_fixture.json.gz"""
import base64, gzip, json, os, sys, random
from datetime import date, datetime, timedelta
PROG = sys.argv[1]; OUT = sys.argv[2]
sys.path.insert(0, PROG)
from zkdesk import schema, uiprefs, otreq, attendance as A, summary, perms, backup
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))
TODAY = date(2026, 12, 16)
random.seed(7)
db = Db.sqlite(); schema.create(db); r = Repo(db, KEY); r.actor = "admin"
r.set_setting("currency_symbol", "₪"); r.set_setting("company_name", "شركة الاختبار")
r.set_ins_tax(7, 5, today=date(2026, 8, 1))
d1 = r.add_department("الإدارة"); d2 = r.add_department("المبيعات"); d3 = r.add_department("المستودع")
s1 = r.add_shift("صباحي", "08:00", "16:00", 10, 30, 1.5, "4,5"); s2 = r.add_shift("مسائي", "14:00", "22:00", 5, 0, 1.25, "5")
emps = []
for i in range(12):
    monthly = i % 3 != 2
    kw = dict(code=str(101 + i), name_ar="موظف %d" % (i + 1), name_en="Emp %d" % (i + 1), dept_id=(d1, d2, d3)[i % 3], shift_id=(s1, s2)[i % 2],
              hire_date="2024-0%d-01" % (1 + i % 9), salary_type="monthly" if monthly else "hourly", phone="0599%06d" % i, national_id="40%07d" % i,
              email="e%d@x.ps" % i, base_salary=3000 + 250 * i if monthly else 0, hourly_rate=0 if monthly else 18 + i, allowances=150 * (i % 4),
              ot_rate=0 if i % 4 else 30, address="رام الله %d" % i, birth_date="1990-0%d-1%d" % (1 + i % 9, i % 9))
    emps.append(r.add_employee(**kw))
dev = r.save_device(None, "بوابة المدخل", "192.168.1.201")
dev = r.db.q("SELECT id FROM devices")[0]["id"]
rows = []
for m in ("2026-09", "2026-10", "2026-11", "2026-12"):
    y, mo = int(m[:4]), int(m[5:])
    d = date(y, mo, 1)
    while d.month == mo and d < TODAY:
        if d.weekday() not in (4,):
            for i, eid in enumerate(emps):
                if random.random() < 0.08:
                    continue                             # غياب
                st = 8 if i % 2 == 0 else 14
                late = random.choice([0, 0, 0, 3, 12, 25, 40])
                tin = datetime(d.year, d.month, d.day, st, 0) + timedelta(minutes=late - 5)
                tout = datetime(d.year, d.month, d.day, st + 8, 0) + timedelta(minutes=random.choice([-20, 0, 5, 45, 90]))
                rows.append((str(101 + i), tin.strftime("%Y-%m-%d %H:%M:%S"), 0, 0))
                if random.random() > 0.03:
                    rows.append((str(101 + i), tout.strftime("%Y-%m-%d %H:%M:%S"), 0, 1))
        d += timedelta(days=1)
r.add_punches(dev, rows)
# إجازات، سلف، تسويات، إضافي
r.add_leave(emps[0], "annual", "2026-09-14", "2026-09-16", "سفر", "approved", "admin")
r.add_leave(emps[1], "sick", "2026-10-05", "2026-10-06", "", "approved", "admin")
r.add_leave(emps[2], "annual", "2026-11-20", "2026-11-22", "", "pending", "admin")
r.add_leave(emps[3], "unpaid", "2026-11-03", "2026-11-04", "", "approved", "admin")
r.add_loan(emps[0], 1200, 200, "2026-09", "سلفة")
r.add_loan(emps[4], 900, 300, "2026-10")
l3 = r.add_loan(emps[5], 500, 125, "2026-09"); r.stop_loan(l3, True)
r.add_adjustment(emps[1], "2026-09", "bonus", 250, 0, "مكافأة")
r.add_adjustment(emps[2], "2026-10", "deduction", 75.5, 0, "تلف")
r.add_adjustment(emps[3], "2026-11", "overtime", 120, 6, "جرد")
r.add_adjustments(emps[6:9], "2026-11", "bonus", 100, 0, "عيد")
otreq.set_enabled(r, True, "admin", today=date(2026, 9, 1))
otreq.approve_worked(r, emps[0], "2026-11-10", 2.5, "admin")
otreq.approve_worked(r, emps[6], "2026-10-12", 1.5, "admin")
otreq.approve_worked(r, emps[7], "2026-11-12", 3, "admin", approve=False)
r.ledger_add(emps[0], "2026-10-15", "عهدة", "R1", debit=50)
# تعديلات بسجل التعديلات (الصيغة القديمة: بلا جهاز/سبب/توقيع)
for eid, ch in ((emps[0], {"phone": "0599111222", "job_title": "محاسب"}), (emps[1], {"base_salary": 3600.0}), (emps[2], {"dept_id": d1}),
                (emps[4], {"national_id": "401234567", "allowances": 99.0})):
    old = r._employee_any(eid) if hasattr(r, "_employee_any") else r.employee(eid)
    r.update_employee(eid, **ch); r.log_emp_edit(old, ch, "admin")
r.log_manual_punch("101", "2026-11-25 08:00:00", "دخول", by="sara")
# المستخدمون بصلاحيات وحدود مختلفة
U = {}
U["admin"] = r.add_user("admin", "المدير", "Str0ng-Passw0rd!x", "admin", "*")
U["hr"] = r.add_user("hruser", "موارد", "Str0ng-Passw0rd!x", "hr", perms.role_perms("hr"), {"max_amount": 500})
U["acc"] = r.add_user("acc", "محاسب", "Str0ng-Passw0rd!x", "accountant", perms.role_perms("accountant"), {"max_amount": 0})
U["sup"] = r.add_user("sup", "مشرف", "Str0ng-Passw0rd!x", "supervisor", perms.role_perms("supervisor"), {"dept_scope": str(d2)})
U["pay"] = r.add_user("payonly", "رواتب بس", "Str0ng-Passw0rd!x", "custom", "employees,payroll,loans", {"max_amount": 1500})
U["nosens"] = r.add_user("nosens", "بلا حساس", "Str0ng-Passw0rd!x", "custom", "employees,employees.edit,reports", {"perms_x": "-employees.sensitive"})
U["view"] = r.add_user("viewer", "مشاهد", "Str0ng-Passw0rd!x", "viewer", perms.role_perms("viewer"), {"login_hours": "08:00-18:00"})
users = {u["username"]: u for u in r.db.q("SELECT * FROM users")}
# تخصيص الرئيسية
p = uiprefs.default(); p["cards"]["week"]["vis"] = False; p["cards"]["duty"]["size"] = "L"; p["duty_view"] = "all"; p["duty_period"] = 10
p["density"] = "compact"; p["font_scale"] = 110; p["order"] = {"bottom": ["quick", "docs", "coverage", "overtime"]}; p["dock"] = {"clock": False}
p["custom"] = [{"id": "c1", "source": "late", "viz": "list", "title": "متأخرين", "size": "M", "vis": True}]
p["layouts"] = {"صباحي": {"duty_view": "dept"}}
uiprefs.set_perm(r, users["hruser"]["id"], "full")
uiprefs.save(r, users["hruser"], p)
pd = uiprefs.default(); pd["duty_view"] = "all"; pd["cards"]["coverage"]["vis"] = False
uiprefs.save(r, users["admin"], pd, as_default=True)
# أشهر الرواتب: أيلول مقفل، تشرين الأول مدفوع، تشرين الثاني مفتوح
def calc(m):
    return A.month_all(r, m, today=TODAY)
res9 = calc("2026-09")
snap = {"checks": [], "tot": {"net": round(sum(x["pay"]["net"] for x in res9), 2)}, "rows": [{"code": x["emp"]["code"], "name": x["emp"]["name"], "net": x["pay"]["net"]} for x in res9]}
for st in ("reviewed", "approved", "paid"):
    r.payroll_set_state("2026-09", st, "admin")
r.payroll_set_state("2026-09", "closed", "admin", snap=snap)
for st in ("reviewed", "approved", "paid"):
    r.payroll_set_state("2026-10", st, "admin")

# ------------------------------------------------------------- المخرجات المتوقعة من 100.40.0
def pays(m):
    return [{"code": x["emp"]["code"], "pay": x["pay"]} for x in A.month_all(r, m, today=TODAY)]
exp = {"pay": {m: pays(m) for m in ("2026-09", "2026-10", "2026-11")},
       "state": {m: r.payroll_state(m) for m in ("2026-09", "2026-10", "2026-11")},
       "changes": [{k: x.get(k) for k in ("id", "ts", "usr", "entity", "ref_id", "emp_id", "field", "old_val", "new_val")} for x in r.change_log(None, 1000)],
       "users": r.users(),
       "parse": {u: sorted(perms.parse(users[u])) for u in users},
       "prefs": {u: uiprefs.load(r, users[u]) for u in users},
       "prefs_default": uiprefs.load(r, {"id": 0}),
       "report": {m: summary.monthly_payroll_report(r, m) for m in ("2026-09", "2026-11")},
       "card": summary.employee_card_text(r, "101", "2026-11"),
       "audit_ok": r.audit_verify()["ok"]}
tables = [x["name"] for x in db.q("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
raw = {t: db.q("SELECT * FROM %s ORDER BY 1" % t) for t in tables}
cols = {t: [c["name"] for c in db.q("PRAGMA table_info(%s)" % t)] for t in tables}
idx = sorted(x["name"] for x in db.q("SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'"))
BK_PW = "fixture-pass-100400"
blob = base64.b64encode(backup.make(r, BK_PW)).decode()
with gzip.open(OUT, "wt", encoding="utf-8") as f:
    json.dump({"version": "100.40.0", "today": TODAY.isoformat(), "tables": raw, "cols": cols, "indexes": idx, "expected": exp, "backup": blob, "backup_pw": BK_PW}, f, ensure_ascii=False, default=str, separators=(",", ":"))
print("tables", len(tables), {t: len(v) for t, v in raw.items() if v})
