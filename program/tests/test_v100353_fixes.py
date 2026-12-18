"""100.35.3: صيانة 100.35.2 — الزيادات حسب تاريخها، الشهر المقفل، السلف الموقوفة، الصلاحيات، الاستيراد بالإنجليزي."""
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest  # noqa: E402

from zkdesk import attendance as A, perms, schema  # noqa: E402
from zkdesk.repo import Repo  # noqa: E402
from zkdesk.sqlsrv import Db  # noqa: E402

KEY = bytes(range(32))


def _repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


def _nov_punches(r, code="1", month=11, year=2026):
    d, ps = date(year, month, 1), []
    while d.month == month:
        if d.weekday() not in (4, 5):
            ps += [(code, d.isoformat() + " 08:00:00", 0, 0), (code, d.isoformat() + " 16:00:00", 0, 0)]
        d += timedelta(days=1)
    r.add_punches(0, ps)


def _emp(r, base=1000):
    sid = r.add_shift("S", "08:00", "16:00", weekend="4,5")
    return r.add_employee(code="1", name_ar="A", shift_id=sid, base_salary=base, salary_type="monthly")


def test_raise_does_not_change_earlier_month():
    r = _repo(); e = _emp(r); _nov_punches(r)
    before = A.month_all(r, "2026-11", e)[0]["pay"]["net"]
    r.salary_change(e, "2026-12-10", 2000)
    assert r.employee(e)["base_salary"] == 2000                  # تاريخها مضى → انطبقت على الملف
    assert A.month_all(r, "2026-11", e)[0]["pay"]["net"] == before


def test_mid_month_raise_is_prorated():
    r = _repo(); e = _emp(r)
    r.salary_change(e, "2026-11-16", 2000)
    a, b = A.month_range("2026-11")
    assert r.salary_at(r.employee(e), a, b) == pytest.approx(1500.0)   # 15 يوم بـ1000 و15 بـ2000


def test_closed_month_refuses_new_money():
    r = _repo(); e = _emp(r)
    r.payroll_set_state("2026-11", "closed")
    for call in (lambda: r.add_adjustment(e, "2026-11", "bonus", 50),
                 lambda: r.add_loan(e, 300, 100, "2026-11"),
                 lambda: r.salary_change(e, "2026-11-20", 1500)):
        with pytest.raises(ValueError):
            call()
    assert r.employee(e)["base_salary"] == 1000
    r.add_adjustment(e, "2026-12", "bonus", 50)                  # الشهر المفتوح عادي


def test_scoped_user_does_not_lose_scheduled_raise():
    r = _repo(); d1 = r.add_department("A"); d2 = r.add_department("B")
    e = r.add_employee(code="9", name_ar="X", salary_type="monthly", base_salary=1000, dept_id=d2)
    r.salary_change(e, "2099-01-01", 1500)
    r.scope = {d1}
    assert r.apply_due_changes(today="2099-01-01") == 1
    r.scope = None
    assert r.employee(e)["base_salary"] == 1500 and all(c["applied"] for c in r.salary_changes())


def test_stopped_loan_keeps_only_instalments_before_stop():
    r = _repo(); e = _emp(r)
    lid = r.add_loan(e, 1200, 100, "2026-01")
    r.stop_loan(lid)
    ln = next(x for x in r.loans() if x["id"] == lid)
    stop = ln["stopped_month"]; assert stop == date.today().strftime("%Y-%m")
    assert r.loan_due(ln, stop) == 0.0
    if stop > "2026-01":
        assert r.loan_due(ln, "2026-01") == 100.0                 # قبل الإيقاف انخصم
    credits = [x for x in r.ledger(e) if x["credit"]]
    assert all(x["day"][:7] < stop for x in credits)
    legacy = dict(ln, stopped_month="")                         # سلفة موقوفة من نسخة قديمة: زي الرواتب، ولا قسط
    assert r.loan_due(legacy, "2026-01") == 0.0


def test_close_month_approve_follows_payroll():
    assert "payclose" in perms.APPROVE_SECTIONS
    src = open(os.path.join(os.path.dirname(__file__), "..", "zkdesk", "gui", "app.py"), encoding="utf-8").read()
    assert "_p == _s or perms.act_ok(self.granted, _p, a)" in src
    pp = open(os.path.join(os.path.dirname(__file__), "..", "zkdesk", "gui", "paypages.py"), encoding="utf-8").read()
    assert 'nxt[0] in ("approved", "paid", "closed") and not self.need_act("approve")' in pp
    assert 'if not self.need("payroll") or not self.need_act("approve"):' in pp


def test_ledger_import_accepts_english_headers():
    from zkdesk.gui import paypages
    r = _repo(); e = _emp(r)
    out = paypages.import_moves(r, ["No.", "Date", "Description", "Debit", "Credit", "Reference"],
                                [["1", "2026-11-05", "x", 10, "", "R1"]])
    assert out["added"] == 1, out


def test_new_texts_translated():
    from zkdesk.i18n import T
    for s in ("سلفة", "قسط سلفة من راتب %s", "تسجيل زيادة تاريخها",
              "رواتب شهر %s مقفلة، فلا يمكن %s فيه. افتح الشهر من «إقفال رواتب الشهر» أولاً."):
        assert T(s, "en") != s
