"""10.11.0: كل الشاشات المصمَّمة تُفتح وتُرسم ببيانات حقيقية، والقسائم والكشوف بالتصميم الجديد."""
import json, os, sys
from datetime import date, timedelta
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import attendance as A, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

L = type("L", (), {"limits": lambda self: (0, 0), "info": {"exp": "2027-12-31"}})()


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _repo():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.add_shift("الصباحية"); r.add_shift("الليلية", start_t="22:00", end_t="06:00")
    d = r.add_department("المبيعات") if hasattr(r, "add_department") else None
    today = date.today(); p = []
    for i in range(1, 5):
        r.add_employee(code=str(i), name_ar="موظف %d" % i, dept_id=d, base_salary=2000, salary_type="monthly",
                       contract_end=(today + timedelta(days=9 * i)).isoformat(), allow_json=json.dumps({"cola": 300, "_cola_abs": 1}), allowances=300)
        p += [(str(i), "%s 08:0%d:00" % (today, i), 1, 0), (str(i), "%s 16:00:00" % today, 1, 1)]
    r.add_punches(1, p)
    did = r.save_device(None, name="البوابة", ip="10.0.0.5", punch_mode="door")
    r.audit("جهاز: البوابة", "فتح باب — الموظف رقم 1 الساعة %s 09:15:00" % today)
    return r


def test_all_designed_pages_render():
    app = _app()
    from zkdesk.gui import attsearch, extra_pages as xp, hr_pages, pages, shiftspage, sys_pages
    pages.SYNC = True; r = _repo(); pages.set_active_repo(r)
    pgs = [attsearch.AttendanceSearchPage(r, L), pages.ReportsPage(r, L), xp.SchedulePage(r, L), xp.ChartsPage(r, L), hr_pages.FollowUpPage(r, L),
           shiftspage.ShiftsPage(r, L), sys_pages.DoorGatesPage(r, L), sys_pages.AutoPage(r, L), sys_pages.ConnectionStatusPage(r, L, None, "10.11.0")]
    for pg in pgs:
        pg.resize(1300, 850); pg.show(); pg.refresh(); app.processEvents(); assert not pg.grab().isNull()
    sp = pgs[-1]; sp._tab(1); app.processEvents(); sp.galaxy.picked.emit("devices"); assert sp.info.title.text() == "أجهزة البصمة"
    assert pgs[6].h_o.big.text() == "1"                         # فتحة باب اليوم من سجل التدقيق
    assert pgs[2].t.rowCount() == 4 and isinstance(pgs[2].t.item(0, 1).data(0x0100), dict)
    assert pgs[3].series["att"]                                   # التحليلات
    for pg in pgs:
        pg.close()


def test_designed_documents():
    _app()
    from zkdesk.gui import hrplus, more, pages, pdf
    r = _repo(); pages.set_active_repo(r); e = r.employees()[0]
    x = A.month_all(r, date.today().strftime("%Y-%m"), emp_id=e["id"])[0]
    h = pages.slip_html(date.today().strftime("%Y-%m"), x)
    assert "صافي الراتب المستحق" in h and "بدل غلاء معيشة" in h and "لا غير" in h
    assert "كشف الدوام" in hrplus.sheet_html(r, e, date.today().replace(day=1), date.today())
    assert "تقرير الحضور اليومي" in hrplus.daily_sheet_html(r)
    assert pdf.words(2038.91) == "فقط ألفان وثمانية وثلاثون شيكل و91 أغورة لا غير"


def test_cola_absence_deduction():
    emp = {"salary_type": "monthly", "base_salary": 2600, "allowances": 260, "allow_json": json.dumps({"cola": 260, "_cola_abs": 1})}
    s = {"work_days": 26, "absent": 2, "unpaid_days": 0, "errand_min": 0, "hours": 0, "ot": 0}
    p = A.payroll(emp, None, s)
    assert p["cola"] == 260 and p["deduct"] == round(2600 / 26 * 2 + 260 * 2 / 26, 2)


def test_update_prompt_design():
    _app()
    from zkdesk.gui import updateprompt
    d = updateprompt.UpdatePrompt(None, None, {"version": "10.11.0", "notes": "إصدار 10.11.0: أ، ب، ج"}, "10.10.0")
    assert d.now.text() and d.later.text()
