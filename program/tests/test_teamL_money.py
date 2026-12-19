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
