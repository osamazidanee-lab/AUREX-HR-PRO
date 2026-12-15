"""100.37.1: السلف الموقوفة ثم المستأنفة — نفس الحساب بالرواتب والبطاقة وكشف الحساب وصفحة السلف والتسوية."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zkdesk import schema, summary  # noqa: E402
from zkdesk.repo import Repo  # noqa: E402
from zkdesk.sqlsrv import Db  # noqa: E402

KEY = bytes(range(32))


def _repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


def _emp(r):
    sid = r.add_shift("S", "08:00", "16:00", weekend="4,5")
    return r.add_employee(code="1", name_ar="A", shift_id=sid, base_salary=1000, salary_type="monthly")


def _today(monkeypatch, y, m, d=10):
    class FakeDate(_dt.date):
        @classmethod
        def today(cls):
            return cls(y, m, d)
    monkeypatch.setattr(_dt, "date", FakeDate)


def _loan(r, lid):
    return next(x for x in r.loans() if x["id"] == lid)


def _paused_loan(r, monkeypatch):
    """سلفة 1000 بقسط 100 من 2026-01، أُوقفت في 2026-03 واستؤنفت في 2026-06."""
    e = _emp(r); lid = r.add_loan(e, 1000, 100, "2026-01")
    _today(monkeypatch, 2026, 3); r.stop_loan(lid)
    _today(monkeypatch, 2026, 6); r.stop_loan(lid, False)
    return e, lid


def test_resume_keeps_pause_months_unpaid_and_not_charged(monkeypatch):
    r = _repo(); e, lid = _paused_loan(r, monkeypatch); ln = _loan(r, lid)
    assert ln["pauses"] == [["2026-03", "2026-06"]] and not ln["stopped"]
    dues = {m: r.loan_due(ln, m) for m in ["2026-%02d" % i for i in range(1, 13)]}
    assert dues["2026-01"] == dues["2026-02"] == 100.0
    assert dues["2026-03"] == dues["2026-04"] == dues["2026-05"] == 0.0    # أشهر الإيقاف: لا خصم بأثر رجعي
    assert dues["2026-06"] == 100.0                                       # الاستئناف يكمل من حيث وقف
    paid_total = sum(r.loan_due(ln, "%04d-%02d" % (2026 + (i - 1) // 12, (i - 1) % 12 + 1)) for i in range(1, 25))
    assert paid_total == 1000.0                                           # كامل المبلغ، لا أقل ولا أكثر
    assert r.loan_due(ln, "2027-01") == 100.0 and r.loan_due(ln, "2027-02") == 0.0


def test_remaining_is_the_same_everywhere(monkeypatch):
    r = _repo(); e, lid = _paused_loan(r, monkeypatch); ln = _loan(r, lid)
    # المتبقي قبل شهر 2026-07 = 1000 - (يناير + فبراير + يونيو) = 700
    assert r.loan_remaining(e, "2026-07") == 700.0
    due, paid, left = summary._inst_state(ln, "2026-06")
    assert (due, paid, left) == (100.0, 300.0, 700.0)
    assert r.loan_paid(ln, "2026-06") == 300.0
    credits = [x for x in r.ledger(e, upto="2026-07-31") if x["credit"]]
    assert [x["day"][:7] for x in credits] == ["2026-01", "2026-02", "2026-06", "2026-07"]


def test_stopped_loan_card_shows_what_is_still_owed(monkeypatch):
    r = _repo(); e = _emp(r); lid = r.add_loan(e, 1000, 100, "2026-01")
    _today(monkeypatch, 2026, 4); r.stop_loan(lid); ln = _loan(r, lid)
    assert summary._inst_state(ln, "2026-05") == (0.0, 300.0, 700.0)    # كانت 0 — السلفة الموقوفة لسا عليه 700
    assert r.loan_remaining(e, "2026-09") == 700.0                       # كانت بتنقص كل شهر رغم الإيقاف


def test_unpaused_loan_unchanged():
    r = _repo(); e = _emp(r); lid = r.add_loan(e, 1000, 300, "2026-01"); ln = _loan(r, lid)
    assert ln["pauses"] == []
    assert [r.loan_due(ln, m) for m in ("2025-12", "2026-01", "2026-04", "2026-05")] == [0.0, 300.0, 100.0, 0.0]
    assert r.loan_remaining(e, "2026-03") == 400.0 and summary._inst_state(ln, "2026-02") == (300.0, 600.0, 400.0)


def test_delete_loan_clears_pauses(monkeypatch):
    r = _repo(); e, lid = _paused_loan(r, monkeypatch)
    r.delete_loan(lid)
    assert str(lid) not in r._json_setting("loan_pauses", {})
