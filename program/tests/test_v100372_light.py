"""100.37.2 — تخفيف الذاكرة + نسب الشهر المقفل + أيام الإجازة السنوية بأيام الدوام."""
import os, sys, time
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import analytics as AN, attendance as A, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))
PIC1 = "data:image/png;base64," + "A" * 40000 + "1"
PIC2 = "data:image/png;base64," + "A" * 40000 + "2"   # نفس الطول ونفس البداية — يختلف آخر حرف فقط


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    s = r.add_shift("صباحي", "08:00", "16:00")         # عطلة الجمعة والسبت
    r.add_department("الإدارة")
    r.add_employee(code="1", name_ar="أ", shift_id=s, dept_id=1, salary_type="monthly", base_salary=3000, photo_b64=PIC1)
    r.add_employee(code="2", name_ar="ب", shift_id=s, dept_id=1, salary_type="monthly", base_salary=3000)
    return r


# ------------------------------------------------------------------ الصور: نسخة وحدة بالذاكرة على SQLite
def test_photos_shared_between_reads_on_sqlite():
    r = mk()
    a, b = r.employees(), r.employees()
    pa = next(e for e in a if e["code"] == "1")["photo_b64"]
    pb = next(e for e in b if e["code"] == "1")["photo_b64"]
    assert pa == PIC1 and pa is pb                       # نفس النص بالذاكرة، مش نسختين
    assert next(e for e in a if e["code"] == "2").get("photo_b64") in (None, "")


def test_changed_photo_is_read_again():
    r = mk()
    eid = next(e["id"] for e in r.employees() if e["code"] == "1")
    r.employees()
    r.update_employee(eid, photo_b64=PIC2)
    assert r.employee(eid)["photo_b64"] == PIC2
    assert next(e for e in r.employees() if e["code"] == "1")["photo_b64"] == PIC2
    r.update_employee(eid, photo_b64="")
    assert not next(e for e in r.employees() if e["code"] == "1").get("photo_b64")


# ------------------------------------------------------------------ ذاكرة التحليلات محدودة
def test_analytics_cache_is_bounded():
    c = {}
    now = time.time()
    for i in range(10):
        c[i] = (now + i, i)
    c["old"] = (now - AN.TTL - 5, 0)
    AN._prune(c, 3)
    assert "old" not in c and sorted(c) == [7, 8, 9]


# ------------------------------------------------------------------ نسب التأمين والضريبة حسب الشهر
def test_rates_for_month():
    h = [["0000-00", 5, 10], ["2026-12", 7, 12]]
    assert A.rates_for_month(h, "2026-11", (7, 12)) == (5.0, 10.0)
    assert A.rates_for_month(h, "2026-12", (7, 12)) == (7.0, 12.0)
    assert A.rates_for_month([], "2026-11", (7, 12)) == (7, 12)


def test_closed_month_keeps_its_rates():
    r = mk()
    r.set_ins_tax(5, 10, today=date(2026, 10, 5))
    r.payroll_set_state("2026-11", "closed", by="t")
    r.set_ins_tax(7, 12, today=date(2026, 11, 20))       # الشهر الحالي مقفل ← التغيير من الشهر الجاي
    assert r.num_setting("ins_pct") == 7 and r.num_setting("tax_pct") == 12
    h = r.ins_tax_hist()
    assert A.rates_for_month(h, "2026-11", (7, 12)) == (5.0, 10.0)
    assert A.rates_for_month(h, "2026-12", (7, 12)) == (7.0, 12.0)
    assert A.rates_for_month(h, "2026-01", (7, 12)) == (0.0, 0.0)   # قبل أول تغيير: النسبة وقتها


def test_closed_month_payroll_uses_old_rates():
    r = mk()
    r.set_ins_tax(10, 0, today=date(2026, 10, 5))
    before = {x["emp"]["code"]: x["pay"] for x in A.month_all(r, "2026-10", today=date(2026, 11, 2))}
    r.payroll_set_state("2026-10", "closed", by="t")
    r.set_ins_tax(20, 15, today=date(2026, 11, 2))
    after = {x["emp"]["code"]: x["pay"] for x in A.month_all(r, "2026-10", today=date(2026, 11, 2))}
    assert after == before
    nov = A.month_all(r, "2026-11", today=date(2026, 11, 30))
    assert any(x["pay"].get("tax", 0) > 0 for x in nov)


def test_same_rates_save_writes_no_history():
    r = mk()
    r.set_ins_tax(0, 0)
    assert r.ins_tax_hist() == []


# ------------------------------------------------------------------ الإجازة السنوية بأيام الدوام
def test_annual_leave_counts_working_days():
    r = mk()
    eid = next(e["id"] for e in r.employees() if e["code"] == "1")
    lid = r.add_leave(eid, "annual", "2026-11-12", "2026-11-15", status="approved")   # خميس → أحد: فيها جمعة وسبت
    assert next(l for l in r.leaves(eid) if l["id"] == lid)["days"] == 2
    r.add_holiday("2026-11-17", "عطلة")
    lid2 = r.add_leave(eid, "annual", "2026-11-16", "2026-11-18", status="approved")
    assert next(l for l in r.leaves(eid) if l["id"] == lid2)["days"] == 2
    assert r.annual_balance(eid, 2026)[1] == 4


def test_calendar_mode_and_other_kinds_unchanged():
    r = mk()
    eid = next(e["id"] for e in r.employees() if e["code"] == "1")
    sick = r.add_leave(eid, "sick", "2026-11-12", "2026-11-15")
    assert next(l for l in r.leaves(eid) if l["id"] == sick)["days"] == 4
    r.set_setting("leave_count", "calendar")
    lid = r.add_leave(eid, "annual", "2026-11-12", "2026-11-15")
    assert next(l for l in r.leaves(eid) if l["id"] == lid)["days"] == 4


def test_unknown_employee_falls_back_to_calendar():
    r = mk()
    assert r.leave_work_days(99999, date(2026, 11, 12), date(2026, 11, 15)) == 4
