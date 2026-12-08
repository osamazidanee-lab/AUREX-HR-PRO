"""منطق الحضور والرواتب والأجهزة والتصدير (بدون واجهة)."""
import os, sys
from datetime import date, datetime
from types import SimpleNamespace as NS
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import attendance as A, export, schema, zkdevice
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


def test_day_rules():
    sh = {"start_t": "08:00", "end_t": "16:00", "grace_min": 10, "break_min": 0, "ot_mult": 1.5, "weekend": "4,5"}
    D = lambda d, t: datetime.strptime("2026-11-%02d %s" % (d, t), "%Y-%m-%d %H:%M")
    r = A.day_row(date(2026, 11, 2), sh, [D(2, "08:05"), D(2, "16:30")], today=date(2026, 12, 1))
    assert r["status"] == "حاضر" and r["late"] == 0 and r["ot"] == 0.5 and r["hours"] == 8.42
    r = A.day_row(date(2026, 11, 3), sh, [D(3, "08:30"), D(3, "15:00")], today=date(2026, 12, 1)); assert r["late"] == 30 and r["early"] == 60 and r["status"] == "متأخر"
    assert A.day_row(date(2026, 11, 4), sh, [D(4, "08:00")], today=date(2026, 12, 1))["status"] == "بصمة ناقصة"
    assert A.day_row(date(2026, 11, 5), sh, [], today=date(2026, 12, 1))["status"] == "غياب"
    assert A.day_row(date(2026, 11, 6), sh, [], today=date(2026, 12, 1))["status"] == "عطلة أسبوعية"
    assert A.day_row(date(2026, 11, 9), sh, [], "عيد", date(2026, 12, 1))["status"].startswith("عطلة رسمية")
    assert A.day_row(date(2026, 11, 7), sh, [D(7, "09:00"), D(7, "13:00")], today=date(2026, 12, 1))["kind"] == "offwork"


def test_payroll_and_month():
    repo = mk(); repo.add_shift("ص")
    e1 = repo.add_employee(code="1", name_ar="ساعة", hourly_rate=10, salary_type="hourly", allowances=50)
    e2 = repo.add_employee(code="2", name_ar="شهري", base_salary=2100, salary_type="monthly")
    repo.add_punches(1, [("1", "2026-11-02 08:00:00", 0, 0), ("1", "2026-11-02 17:00:00", 0, 0), ("2", "2026-11-02 08:00:00", 0, 0), ("2", "2026-11-02 16:00:00", 0, 0)])
    res = {x["emp"]["code"]: x for x in A.month_all(repo, "2026-11", today=date(2026, 11, 1))}
    assert res["1"]["s"]["hours"] == 9 and res["1"]["s"]["ot"] == 1 and res["1"]["pay"]["net"] == round(8 * 10 + 1 * 15 + 50, 2)
    assert res["2"]["s"]["absent"] == 0 and res["2"]["pay"]["net"] == 2100        # لا غياب حتى 1/11
    late = {x["emp"]["code"]: x for x in A.month_all(repo, "2026-11", today=date(2026, 12, 1))}
    assert late["2"]["s"]["absent"] > 0 and late["2"]["pay"]["net"] < 2100


def test_punch_dedupe_and_holidays():
    repo = mk()
    assert repo.add_punches(1, [("1", "2026-11-02 08:00:00", 0, 0), ("1", "2026-11-02 08:00:00", 0, 0)]) == 1
    assert repo.add_punches(1, [("1", "2026-11-02 08:00:00", 0, 0), ("1", "2026-11-02 09:00:00", 0, 0)]) == 1
    repo.add_holiday("2026-11-09", "عيد"); assert repo.holidays()[0]["name"] == "عيد"


class U:
    def __init__(s, uid, name, card=0): s.user_id, s.name, s.card, s.uid, s.privilege = str(uid), name, card, int(uid), 0


class FakeConn:
    sent = []
    def get_users(s): return [U(5, "Omar", 77), U(6, "ليلى")]
    def get_attendance(s): return [NS(user_id="5", timestamp=datetime(2026, 11, 2, 8, 0), status=1, punch=0), NS(user_id="5", timestamp=datetime(2026, 11, 2, 16, 0), status=1, punch=1)]
    def get_serialnumber(s): return "SN9"
    def get_time(s): return datetime.now()
    def set_user(s, **k): FakeConn.sent.append(k)
    def set_time(s, t): FakeConn.t = t
    def enable_device(s): pass
    def disconnect(s): pass


def test_device_flow():
    repo = mk(); did = repo.save_device(None, "D1", "10.0.0.2"); dev = repo.device(did)
    f = lambda d: NS(connect=lambda: FakeConn())
    r = zkdevice.collect(repo, dev, 0, f); assert r["new"] == 2 and r["new_users"] == 2
    assert repo.device(did)["serial"] == "SN9"
    assert {e["code"]: e for e in repo.employees()}["6"]["name_ar"] == "ليلى" and {e["code"]: e for e in repo.employees()}["5"]["name_en"] == "Omar"
    assert zkdevice.collect(repo, dev, 0, f)["new"] == 0                      # لا تكرار
    p = zkdevice.push_users(repo, dev, f); assert p["sent"] == 2 and FakeConn.sent[0]["user_id"] in ("5", "6")
    zkdevice.set_time(dev, f); assert FakeConn.t
    steps = zkdevice.test(dev, f); assert all(ok for _, ok, _ in steps)
    lim = mk(); d2 = lim.device(lim.save_device(None, "x", "1.1.1.1"))
    assert zkdevice.collect(lim, d2, 1, f)["skipped"] == 1                    # حد الترخيص


def test_export(tmp_path):
    export.to_csv(str(tmp_path / "a.csv"), ["a", "b"], [(1, "ع")]); assert "ع" in open(tmp_path / "a.csv", encoding="utf-8-sig").read()
    try:
        import openpyxl
    except ImportError:
        return
    export.to_xlsx(str(tmp_path / "a.xlsx"), ["a", "b"], [(1, 2)]); assert openpyxl.load_workbook(str(tmp_path / "a.xlsx")).active["A4"].value == 1      # سطرا عنوان ثم الرأس


def test_rotation_pattern_3_evening_3_morning():
    repo = mk(); m = repo.add_shift("صباحي", "08:00", "16:00"); e = repo.add_shift("مسائي", "14:00", "22:00")
    pid = repo.save_pattern(None, "3 صباحي / 3 مسائي / 2 راحة", [m, m, m, e, e, e, 0, 0])
    emp = repo.add_employee(code="9", name_ar="تناوب", hourly_rate=10, pattern_id=pid, pattern_start="2026-11-01")
    ps = []
    for day in range(1, 9):                            # دورة كاملة من 8 أيام
        if day in (7, 8): continue                      # أيام الراحة بلا بصمات
        a, b = ("08:00", "16:00") if day <= 3 else ("14:00", "22:00")
        ps += [("9", "2026-11-%02d %s:00" % (day, a), 0, 0), ("9", "2026-11-%02d %s:00" % (day, b), 0, 0)]
    repo.add_punches(1, ps)
    r = A.month_all(repo, "2026-11", today=date(2026, 11, 8))[0]
    rows = {x["date"]: x for x in r["rows"]}
    assert rows["2026-11-01"]["shift"] == "صباحي" and rows["2026-11-04"]["shift"] == "مسائي" and rows["2026-11-07"]["status"] == "يوم راحة (تناوب)"
    assert rows["2026-11-04"]["status"] == "حاضر" and rows["2026-11-04"]["late"] == 0     # دخل 14:00 والوردية مسائية
    assert r["s"]["absent"] == 0 and r["s"]["present"] == 6
    assert rows["2026-11-09"]["shift"] == "صباحي"                                           # الدورة تتكرر


def test_leaves_loans_adjustments_otrate():
    repo = mk(); repo.add_shift("ص")
    e = repo.add_employee(code="1", name_ar="أ", salary_type="monthly", base_salary=2200, ot_rate=30, allowances=100)
    repo.add_punches(1, [("1", "2026-11-02 08:00:00", 0, 0), ("1", "2026-11-02 18:00:00", 0, 0)])        # 2 ساعة إضافي
    repo.add_leave(e, "annual", "2026-11-03", "2026-11-04", status="approved", by="admin")
    repo.add_leave(e, "unpaid", "2026-11-08", "2026-11-08", status="approved")
    repo.add_leave(e, "sick", "2026-11-09", "2026-11-09")                                               # معلّقة: تُحسب غياباً
    repo.add_loan(e, 1000, 400, "2026-10"); repo.set_setting("ins_pct", 5); repo.set_setting("tax_pct", 0)
    repo.add_adjustment(e, "2026-11", "bonus", 80); repo.add_adjustment(e, "2026-11", "deduction", 20)
    repo.add_adjustment(e, "2026-11", "overtime", 3 * 25, 3, "جرد")   # 3 ساعات بسعر 25
    r = A.month_all(repo, "2026-11", today=date(2026, 11, 10))[0]
    assert r["s"]["leave_days"] == 2 and r["s"]["unpaid_days"] == 1 and r["s"]["ot"] == 2
    p = r["pay"]
    assert p["ot_pay"] == 60 and p["ot_manual"] == 75 and p["bonus"] == 80 and p["other_deduct"] == 20
    assert p["loan"] == 400 and repo.loan_due(repo.loans()[0], "2026-12") == 200 and repo.loan_due(repo.loans()[0], "2027-01") == 0 and repo.loan_due(repo.loans()[0], "2026-09") == 0
    daily = 2200 / r["s"]["work_days"]; absent_days = r["s"]["absent"] + 1
    assert abs(p["deduct"] - round(daily * absent_days, 2)) < 0.02
    exp = 2200 - p["deduct"] + 100 + 60 + 75 + 80 - 20 - 400 - round((2200 - p["deduct"] + 100) * 0.05, 2)
    assert abs(p["net"] - round(exp, 2)) < 0.02
    ent, used, left = repo.annual_balance(e, 2026); assert (ent, used, left) == (21, 2, 19)


def test_punch_log_multi_employee_filter():
    """punch_log تقبل الآن قائمة معرّفات موظفين وليس موظفاً واحداً فقط — يخدم تقرير الحضور المُجمَّع
    لعدة موظفين محدَّدين معاً (طلب المستخدم: "خانة موظفين كلهم أو عدد محدد من الموظفين")."""
    repo = mk()
    e1 = repo.add_employee(code="1", name_ar="أحمد"); e2 = repo.add_employee(code="2", name_ar="سارة"); e3 = repo.add_employee(code="3", name_ar="ليلى")
    repo.add_punches(1, [("1", "2026-11-02 08:00:00", 0, 0), ("2", "2026-11-02 08:05:00", 0, 0), ("3", "2026-11-02 08:10:00", 0, 0)])
    log_all = repo.punch_log("2026-11-01 00:00:00", "2026-11-03 00:00:00")
    assert len(log_all) == 3
    log_one = repo.punch_log("2026-11-01 00:00:00", "2026-11-03 00:00:00", e1)
    assert len(log_one) == 1 and log_one[0]["emp_id"] == e1
    log_two = repo.punch_log("2026-11-01 00:00:00", "2026-11-03 00:00:00", [e1, e3])
    assert {r["emp_id"] for r in log_two} == {e1, e3}


def test_users_permissions_audit():
    from zkdesk import perms
    repo = mk()
    a = repo.add_user("admin", "المدير", "Str0ng-Passw0rd!x", "admin", "*")
    h = repo.add_user("hr1", "موارد", "Another-Str0ng-1!zz", "hr", perms.role_perms("hr"))
    try:
        repo.add_user("hr1", "x", "Another-Str0ng-1!zz", "hr", ""); assert False
    except ValueError: pass
    try:
        repo.add_user("weak", "x", "123", "viewer", ""); assert False
    except ValueError: pass
    g = perms.parse({u["username"]: u for u in repo.users()}["hr1"])
    assert perms.can(g, "employees.edit") and not perms.can(g, "payroll") and not perms.can(g, "users")
    assert perms.can(perms.parse({"role": "admin"}), "anything")
    try:
        repo.update_user(a, "المدير", "viewer", "employees", True); assert False      # آخر مدير لا يُنزَّل
    except ValueError: pass
    try:
        repo.delete_user(a); assert False
    except ValueError: pass
    repo.delete_user(h)
    repo.audit("admin", "اختبار"); assert repo.audit_list()[0]["what"] == "اختبار"
    repo.set_setting("annual_days", 30); assert repo.num_setting("annual_days") == 30
