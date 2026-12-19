"""Team L: payroll money scenarios with hand-computed values, and closed-month protection."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import date

import pytest

from test_v100350 import _repo


def _month(r, late=False):
    """November 2026, Fri/Sat weekend: 22 work days; monthly + hourly employee, 2 absent days, 1 h OT on first day."""
    r.add_shift("S", "08:00", "16:00", 10)
    eid = r.add_employee(code="1", name_ar="A", salary_type="monthly", base_salary=3000, allowances=300)
    hid = r.add_employee(code="2", name_ar="B", salary_type="hourly", hourly_rate=20)
    dev = r.save_device(None, "d", "10.0.0.1")
    wd = [date(2026, 11, d) for d in range(1, 31) if date(2026, 11, d).weekday() not in (4, 5)]
    rows = []
    for i, day in enumerate(wd):
        if i in (3, 4):
            continue
        out = "17:00" if i == 0 else "16:00"
        first = "08:30" if (late and i in (1, 2)) else "08:00"
        for c in ("1", "2"):
            rows += [(c, "%s %s:00" % (day, first), 0, 0), (c, "%s %s:00" % (day, out), 0, 0)]
    r.add_punches(dev, rows)
    return eid, hid


def test_payroll_hand_computed_monthly_and_hourly():
    from zkdesk import attendance as A
    r = _repo(); eid, hid = _month(r)
    r.set_ins_tax(7, 5, today=date(2026, 1, 1))
    r.add_adjustment(eid, "2026-11", "bonus", 200)
    r.add_adjustment(eid, "2026-11", "deduction", 50)
    r.add_adjustment(eid, "2026-11", "overtime", 100, 2)
    r.add_loan(eid, 1000, 250, "2026-10")
    res = {x["emp"]["id"]: x["pay"] for x in A.month_all(r, "2026-11", today=date(2026, 12, 5))}
    p = res[eid]
    # daily 3000/22; 2 absent days; OT 1h at daily/8*1.5
    assert p["deduct"] == 272.73 and p["ot_pay"] == 25.57
    assert p["ins"] == 211.91                      # 7% of 3000-272.73+300
    assert p["tax"] == 157.05                      # 5% of (3027.27+25.57+100+200-211.91)
    assert p["loan"] == 250 and p["net"] == 2683.88
    h = res[hid]
    assert h["gross"] == 3200 and h["ot_pay"] == 30 and h["ins"] == 224 and h["tax"] == 150.3 and h["net"] == 2855.7


def test_loan_schedule_pauses_and_year_cross():
    from zkdesk.repo import Repo
    ln = {"amount": 1000.0, "installment": 300.0, "start_month": "2026-11", "stopped": 0, "pauses": []}
    assert [Repo.loan_due(ln, m) for m in ("2026-11", "2026-12", "2027-01", "2027-02", "2027-03")] == [300, 300, 300, 100, 0]
    ln = dict(ln, start_month="2026-01", pauses=[["2026-02", "2026-04"]])
    assert [Repo.loan_due(ln, "2026-%02d" % m) for m in range(1, 8)] == [300, 0, 0, 300, 300, 100, 0]
    assert Repo.loan_paid(ln, "2026-07") == 1000


def test_close_page_totals_include_late_deduction():
    """Close-month summary: earnings - deductions must equal the net when late deduction is on."""
    from zkdesk import attendance as A, finrules
    from zkdesk.gui.paypages import month_checks
    r = _repo(); eid, _ = _month(r, late=True)
    finrules._hist_set(r, "late_rule_hist", {"on": 1, "mult": 1.0, "free": 0}, today=date(2026, 11, 1))
    res = A.month_all(r, "2026-11", today=date(2026, 12, 5))
    assert any(x["pay"]["late_ded"] > 0 for x in res)
    _, tot = month_checks(r, "2026-11", res)
    assert tot["earn"] - tot["ded"] == pytest.approx(tot["net"], abs=0.011)


def _nov_salary(r):
    eid = r.add_employee(code="9", name_ar="S", salary_type="monthly", base_salary=1000)
    e = r._employee_any(eid)
    # salary edited from the employee file during November 2026 (1000 -> 1500), then November closed
    r.db.insert("salary_changes", {"emp_id": eid, "day": "2026-11-01", "old_val": r.f.enc("sal_old", 1000.0), "new_val": r.f.enc("sal_new", 1500.0),
                                   "kind": "edit", "reason": "", "applied": 1, "created": "2026-11-05 10:00", "by_user": "admin"})
    r.update_employee(eid, base_salary=1500)
    r.log_emp_edit(e, {"base_salary": 1500}, "admin")
    r.payroll_set_state("2026-11", "closed", "admin")
    return eid


def _nov_base(r, eid):
    a, b = date(2026, 11, 1), date(2026, 11, 30)
    return r.salary_at(r._employee_any(eid), a, b)


def test_undo_salary_edit_keeps_closed_month():
    from zkdesk import changelog
    r = _repo(); eid = _nov_salary(r)
    assert _nov_base(r, eid) == 1500
    cid = next(c["id"] for c in r.change_log(eid) if (c.get("field") or "") and "1500" in str(c.get("new_val")))
    changelog.undo(r, cid, "admin")
    assert float(r._employee_any(eid)["base_salary"]) == 1000
    assert _nov_base(r, eid) == 1500                # closed month keeps the salary it was paid with


def test_undo_salary_edit_refused_when_current_month_closed():
    from zkdesk import changelog
    r = _repo(); eid = _nov_salary(r)
    cur = date.today().strftime("%Y-%m")
    r.payroll_set_state(cur, "closed", "admin")
    cid = next(c["id"] for c in r.change_log(eid) if "1500" in str(c.get("new_val")))
    with pytest.raises(ValueError):
        changelog.undo(r, cid, "admin")
    assert float(r._employee_any(eid)["base_salary"]) == 1500


def test_excel_import_salary_change_keeps_closed_month(tmp_path, monkeypatch):
    """Changing the salary by Excel import is recorded in salary history, so a closed month keeps its salary."""
    from PySide6.QtWidgets import QApplication
    from zkdesk import export
    from zkdesk.gui import emppage, pages
    qa = QApplication.instance() or QApplication([])
    r = _repo()
    eid = r.add_employee(code="5", name_ar="X", salary_type="monthly", base_salary=1000)
    r.payroll_set_state("2026-11", "closed", "admin")
    p = emppage.EmployeesPage(r, None); p.username = "admin"
    full = str(tmp_path / "full.xlsx")
    monkeypatch.setattr(pages.QFileDialog, "getSaveFileName", lambda *a, **k: (full, "Excel (*.xlsx)"))
    monkeypatch.setattr(pages, "say", lambda *a, **k: None)
    p.on_export_full(); qa.processEvents()
    hs, rows = export.from_xlsx(full)
    ib = next(i for i, h in enumerate(hs) if "الراتب الأساسي" in str(h))
    rows = [list(x) for x in rows]; rows[0][ib] = 1800
    src = str(tmp_path / "in.xlsx"); export.to_xlsx(src, hs, rows)
    monkeypatch.setattr(emppage.QFileDialog, "getOpenFileName", lambda *a, **k: (src, "Excel (*.xlsx)"))
    monkeypatch.setattr(emppage, "say", lambda *a, **k: None, raising=False)
    monkeypatch.setattr(emppage, "run_bg", lambda o, fn, cb: cb(fn(), None))
    p.on_import_xlsx(); qa.processEvents()
    assert float(r._employee_any(eid)["base_salary"]) == 1800
    assert r.salary_at(r._employee_any(eid), date(2026, 11, 1), date(2026, 11, 30)) == 1000


def test_settlement_refused_in_closed_month(monkeypatch):
    """Approving a settlement whose last working day is in a closed month would drop the employee from that month's payroll."""
    from PySide6.QtCore import QDate
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import extra_pages as xp
    app = QApplication.instance() or QApplication([])
    r = _repo()
    eid = r.add_employee(code="9", name_ar="Z", salary_type="monthly", base_salary=3000, hire_date="2020-01-01")
    r.payroll_set_state("2026-11", "closed", "admin")
    pg = xp.EndOfServicePage(r, None); pg.refresh()
    pg.end.setDate(QDate(2026, 11, 20))
    said = []
    monkeypatch.setattr(xp, "ask", lambda *a: True); monkeypatch.setattr(xp, "say", lambda *a, **k: said.append(a[1]))
    pg.on_approve()
    assert r.employee(eid)["active"] and not r.settlements()
    assert said and "2026-11" in said[-1]
    app.processEvents()
