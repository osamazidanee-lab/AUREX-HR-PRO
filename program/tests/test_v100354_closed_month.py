"""100.35.4: الشهر المقفل ما بيتغيّر — بصمات يدوية، إجازات، عطل، جدول دوام، حذف بنود وسلف، وتعديل الراتب من ملف الموظف
بيحافظ على رواتب الأشهر القديمة؛ وصفحتا الرواتب والتلاعب ما بيطلعوا أعرض من الشاشة."""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest  # noqa: E402

from zkdesk import attendance as A, schema  # noqa: E402
from zkdesk.repo import Repo  # noqa: E402
from zkdesk.sqlsrv import Db  # noqa: E402

KEY = bytes(range(32))


def _repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


def _emp(r, base=1000):
    sid = r.add_shift("S", "08:00", "16:00", weekend="4,5")
    return r.add_employee(code="1", name_ar="A", shift_id=sid, base_salary=base, salary_type="monthly")


def test_closed_month_refuses_hand_punches_but_keeps_device_ones():
    r = _repo(); _emp(r); r.payroll_set_state("2026-11", "closed")
    for src in ("manual", "manager-mobile", "mobile-fix"):
        with pytest.raises(ValueError):
            r.add_punches(0, [("1", "2026-11-10 08:00:00", 0, 0)], src)
    assert r.add_punches(5, [("1", "2026-11-10 08:00:00", 0, 0)]) == 1     # سحب الجهاز: بصمة حقيقية بتنحفظ
    assert r.add_punches(0, [("1", "2026-12-10 08:00:00", 0, 0)], "manual") == 1


def test_closed_month_refuses_leave_changes():
    r = _repo(); e = _emp(r)
    pend = r.add_leave(e, "annual", "2026-11-10", "2026-11-11")              # معلّقة: ما بتأثر على الرواتب
    appr = r.add_leave(e, "annual", "2026-11-20", "2026-11-20", status="approved")
    r.payroll_set_state("2026-11", "closed")
    with pytest.raises(ValueError):
        r.add_leave(e, "annual", "2026-11-25", "2026-12-02", status="approved")
    with pytest.raises(ValueError):
        r.set_leave_status(pend, "approved")
    with pytest.raises(ValueError):
        r.delete_leave(appr)
    r.set_leave_status(pend, "rejected")                                     # رفض المعلّقة ما بيغيّر شي
    r.add_leave(e, "annual", "2026-11-25", "2026-11-26")                     # طلب معلّق جديد عادي
    r.add_leave(e, "annual", "2026-12-05", "2026-12-06", status="approved")


def test_closed_month_refuses_holidays_and_roster():
    r = _repo(); e = _emp(r)
    r.add_holiday("2026-11-15", "x"); hid = r.holidays()[0]["id"]; r.payroll_set_state("2026-11", "closed")
    with pytest.raises(ValueError):
        r.add_holiday("2026-11-16", "y")
    with pytest.raises(ValueError):
        r.delete_holiday(hid)
    with pytest.raises(ValueError):
        r.save_roster([(e, "2026-11-30", 0)], "2026-11-30", "2026-12-06", [e])
    with pytest.raises(ValueError):
        r.clear_roster("2026-11-30", "2026-12-06")
    r.save_roster([(e, "2026-12-07", 0)], "2026-12-07", "2026-12-13", [e]); r.clear_roster("2026-12-07", "2026-12-13")
    r.add_holiday("2026-12-25", "z")


def test_closed_month_refuses_deleting_money_items():
    r = _repo(); e = _emp(r)
    aid = r.add_adjustment(e, "2026-11", "bonus", 50); lid = r.add_loan(e, 300, 100, "2026-10")
    later = r.add_loan(e, 300, 100, "2026-12")
    r.payroll_set_state("2026-11", "closed")
    with pytest.raises(ValueError):
        r.delete_adjustment(aid)
    with pytest.raises(ValueError):
        r.delete_loan(lid)
    r.delete_loan(later)                                                     # ما انخصم منها بشهر مقفل
    assert [x["id"] for x in r.loans()] == [lid]


def test_salary_edit_from_employee_file_keeps_old_months():
    r = _repo(); e = _emp(r)
    m0 = date.today().replace(day=1)
    prev = (m0.replace(year=m0.year - 1, month=12) if m0.month == 1 else m0.replace(month=m0.month - 1))
    pa, pb = A.month_range(prev.strftime("%Y-%m")); ca, cb = A.month_range(m0.strftime("%Y-%m"))
    r.record_salary_edit(e, {"base_salary": 1800}); r.update_employee(e, base_salary=1800)
    emp = r.employee(e)
    assert r.salary_at(emp, pa, pb) == pytest.approx(1000.0)                # الشهر الماضي بضل بالراتب القديم
    assert r.salary_at(emp, ca, cb) == pytest.approx(1800.0)                # الشهر الحالي كامل بالجديد
    assert r.record_salary_edit(e, {"base_salary": 1800}) is None            # بدون تغيير: ما بنسجّل شي
    assert r.record_salary_edit(e, {"base_salary": 5, "salary_type": "hourly"}) is None
    r.payroll_set_state(m0.strftime("%Y-%m"), "closed")
    with pytest.raises(ValueError):
        r.record_salary_edit(e, {"base_salary": 2000})


def test_close_state_survives_two_devices_writing_at_once(monkeypatch):
    r = _repo(); r.payroll_set_state("2026-11", "reviewed")
    real_one = r.db.one
    monkeypatch.setattr(r.db, "one", lambda sql, p=(): None if sql.startswith("SELECT month FROM payroll_close") else real_one(sql, p))
    r.payroll_set_state("2026-11", "approved")                               # الصف موجود والفحص فاته: ما بيفشل
    monkeypatch.undo()
    assert r.payroll_state("2026-11")["status"] == "approved"


def test_payroll_and_tamper_pages_fit_small_screens(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import pages, tamperpage
    r = _repo(); _emp(r)
    for cls in (pages.PayrollPage, tamperpage.TamperPage):
        p = cls(r, None)
        try:
            assert p.minimumSizeHint().width() <= 1000, (cls.__name__, p.minimumSizeHint().width())
        finally:
            p.deleteLater()


def test_new_texts_are_translated():
    from zkdesk import i18n
    for ar in ("إضافة بصمة يدوية", "تعديل جدول الدوام", "تسجيل إجازة معتمدة", "اعتماد أو رفض إجازة", "حذف إجازة معتمدة", "إضافة عطلة", "حذف عطلة",
               "إيقاف أو استئناف سلفة", "حذف سلفة انخصم منها", "حذف مكافأة أو خصم", "تعديل الراتب", "تعديل من ملف الموظف"):
        assert i18n.T(ar, "en") != ar, ar
