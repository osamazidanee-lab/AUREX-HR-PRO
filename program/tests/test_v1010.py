"""10.10.0: بدل غلاء المعيشة بالقسيمة، المخالصة (اعتماد = إيقاف + فكّ الهاتف)، الخط الموحّد، وشاشة الأجهزة الجديدة."""
import json, os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import attendance as A, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db


def _repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def test_cola_split_from_allowances():
    emp = {"salary_type": "monthly", "base_salary": 1500, "allowances": 700, "allow_json": json.dumps({"cola": 500, "home": 200})}
    s = {"work_days": 26, "absent": 0, "unpaid_days": 0, "errand_min": 0, "hours": 0, "ot": 0}
    p = A.payroll(emp, None, s)
    assert p["cola"] == 500 and p["allow"] == 700 and p["net"] == 2200
    # مدى جزئي: البدلات مقسومة → الغلاء بالتناسب
    assert A.cola_part({**emp, "allowances": 350}, 350) == 250
    assert A.cola_part({"allow_json": ""}, 100) == 0


def test_slip_shows_cola_line():
    from zkdesk.gui import pages
    x = {"s": {"ot": 0}, "pay": {"gross": 1500, "deduct": 0, "cola": 500, "allow": 700, "ot_rate": 0, "ot_pay": 0, "ot_manual_hours": 0,
                                 "ot_manual": 0, "bonus": 0, "other_deduct": 0, "loan": 0, "ins": 0, "tax": 0}}
    rows = dict(pages._slip_rows(x))
    assert rows["بدل غلاء معيشة"] == 500 and rows["البدلات"] == 200


def test_unlink_mobile_and_loan_remaining():
    r = _repo(); eid = r.add_employee(code="5", name_ar="سامي")
    r.set_setting("mobile_emp_devices", json.dumps({"d1": {"emp_id": eid}, "d2": {"emp_id": 999}}))
    assert r.unlink_mobile(eid) == 1
    assert list(json.loads(r.setting("mobile_emp_devices", "{}"))) == ["d2"]
    r.add_loan(eid, 1000, 100, "2026-01")
    assert r.loan_remaining(eid, "2026-04") == 700
    assert r.loan_remaining(eid, "2027-12") == 0


def test_settlement_page_approve(monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import extra_pages as xp, pages
    pages.SYNC = True
    r = _repo(); eid = r.add_employee(code="9", name_ar="ليلى", base_salary=3000, salary_type="monthly", hire_date="2020-01-01")
    r.set_setting("mobile_emp_devices", json.dumps({"p": {"emp_id": eid}}))
    pg = xp.EndOfServicePage(r, None)
    pg.refresh(); pg.salary_days.setValue(10)
    assert pg.res["salary"] == 1000 and pg.res["net"] >= 1000
    assert "مخالصة" in pg.settlement_html()
    monkeypatch.setattr(xp, "ask", lambda *a: True); monkeypatch.setattr(xp, "say", lambda *a, **k: None)
    pg.on_approve()
    assert r.employee(eid)["active"] == 0 and r.settlements()[0]["code"] == "9"
    assert json.loads(r.setting("mobile_emp_devices", "{}")) == {}
    app.processEvents()


def test_fonts_bundled():
    from zkdesk.gui import fonts
    d = fonts.fonts_dir()
    assert os.path.exists(os.path.join(d, "Cairo-Regular.ttf")) and os.path.exists(os.path.join(d, "Cairo-Bold.ttf"))


def test_devices_page_has_enroll_bar():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import pages
    pages.SYNC = True
    r = _repo(); r.add_employee(code="3", name_ar="خالد")
    pg = pages.DevicesPage(r, type("L", (), {"limits": lambda self: (0, 0)})())
    assert "3 — خالد" in pg._emp_map
    pg.emp_search.setText("خالد"); assert pg._search_emp()["code"] == "3"
    app.processEvents()


def test_annual_slip_html():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import pages
    r = _repo(); eid = r.add_employee(code="1", name_ar="رامي", base_salary=1500, salary_type="monthly")
    h = pages.annual_slip_html(r, "2025", r.employee(eid))
    assert "قسيمة راتب سنوية" in h and "2025-12" in h and "المجموع" in h
    assert "لا توجد بيانات دوام" in h          # 100.12.0: شهر بلا بصمات لا يُحسب غياباً كاملاً
