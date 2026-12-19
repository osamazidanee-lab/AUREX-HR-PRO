"""100.39.1: تصدير ملف الموظف الكامل — الأقسام والحقول، الصلاحيات، الخصوصية، القوالب، الرسم (PDF/صورة) والنافذة بالوضعين."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
pytest.importorskip("PySide6")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date, datetime
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])
KEY = bytes(range(32))
A, B = date(2026, 11, 17), date(2026, 12, 16)


def _repo():
    from zkdesk import schema
    from zkdesk.repo import Repo
    from zkdesk.sqlsrv import Db
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    dep = r.add_department("المالية"); r.add_shift("صباحية")
    eid = r.add_employee(code="1024", name_ar="أحمد محمود زيدان", salary_type="monthly", base_salary=3200, allowances=450, hourly_rate=10, dept_id=dep,
                         phone="0599123456", national_id="401234821", hire_date="2019-09-01", birth_date="1991-04-12", bank_name="بنك فلسطين", bank_account="12347712")
    for d in range(1, 16):
        db.x("INSERT INTO punches(device_id,code,ts) VALUES(0,?,?)", ("1024", "2026-12-%02d 07:55:00" % d))
        db.x("INSERT INTO punches(device_id,code,ts) VALUES(0,?,?)", ("1024", "2026-12-%02d 16:05:00" % d))
    return r, r.employee(eid)


ALL = lambda k: True


def test_collect_all_sections():
    from zkdesk import empexport as X
    r, e = _repo()
    d = X.collect(r, e, A, B, ALL, B)
    assert set(d["sections"]) >= {s[0] for s in X.SECTIONS} - {"sigs"}
    assert d["sections"]["personal"]["kv"]["national_id"] == "401234821"
    assert d["sections"]["salary"]["kv"]["base"].startswith("3,200")
    assert d["sections"]["att_log"]["rows"], "سجل الدوام فاضي"


def test_permissions_hide_salary_and_sensitive():
    from zkdesk import empexport as X
    r, e = _repo()
    can = lambda k: k not in ("employees.salary", "employees.sensitive")
    d = X.collect(r, e, A, B, can, B)
    assert "salary" not in d["sections"]
    assert all(f[0] != "national_id" for f in X.field_list("personal", can))
    cfg = X.default_cfg(); assert not X.visible(cfg, "salary", can)


def test_presets_and_user_templates_roundtrip():
    from zkdesk import empexport as X
    r, _ = _repo()
    b = X.preset("bank"); assert b["on"]["salary"] and not b["on"]["att_log"]
    cfg = X.default_cfg(); cfg["order"] = ["sigs"] + [k for k in cfg["order"] if k != "sigs"]; cfg["hide_money"] = 1
    X.save_cfg(r, "osama", cfg); back = X.load_cfg(r, "osama")
    assert back["order"][0] == "sigs" and back["hide_money"] == 1
    assert X.load_cfg(r, "other")["order"][0] != "sigs"            # لكل مستخدم إعداداته
    X.save_template(r, "osama", "للسفارة", cfg); assert "للسفارة" in X.user_templates(r, "osama")
    X.delete_template(r, "osama", "للسفارة"); assert not X.user_templates(r, "osama")
    assert X.merge({"on": {"unknown": 1}, "fields": {"personal": {"zzz": 1}}})["on"]["personal"]


def test_render_pdf_image_and_privacy(tmp_path):
    from zkdesk import empexport as X
    from zkdesk.gui import empdoc
    r, e = _repo()
    cfg = X.default_cfg(); cfg["mask_ids"] = 1; cfg["hide_money"] = 1
    data = X.collect(r, e, A, B, ALL, B)
    html, _ = empdoc.body_html(data, cfg, ALL, datetime(2026, 12, 16, 12, 0), "admin", "ar")
    assert "401234821" not in html and "4821" in html                # إخفاء جزئي للهوية
    assert "3,200" not in html                                       # إخفاء المبالغ
    b = empdoc.build(data, cfg, ALL, datetime(2026, 12, 16, 12, 0), "admin")
    assert b.n >= 2
    p = str(tmp_path / "f.pdf"); empdoc.write_pdf(p, [b])
    assert open(p, "rb").read(5) == b"%PDF-" and os.path.getsize(p) > 5000
    img = empdoc.stacked_image(b, 0.5); assert not img.isNull() and img.height() > img.width()
    for lang, color, orient in (("en", 0, "landscape"), ("ar", 1, "portrait")):
        c2 = dict(cfg, lang=lang, color=color, orient=orient, paper="A5")
        assert empdoc.build(data, c2, ALL).n >= 1


def test_hidden_section_not_in_output():
    from zkdesk import empexport as X
    from zkdesk.gui import empdoc
    r, e = _repo()
    cfg = X.default_cfg(); cfg["on"]["personal"] = False
    html, _ = empdoc.body_html(X.collect(r, e, A, B, ALL, B), cfg, ALL, datetime.now(), "", "ar")
    assert "البيانات الشخصية" not in html and "البيانات الوظيفية" in html


@pytest.mark.parametrize("dark", [False, True])
def test_dialog_day_night(dark):
    from zkdesk.gui import empexport as G, theme
    r, e = _repo()
    old = theme.DARK; theme.DARK = dark
    try:
        d = G.EmpExportDialog(None, r, [e, e], ALL, "admin"); d.resize(1366, 740); d.show(); APP.processEvents()
        assert d.tok["dark"] is dark and d._built.n >= 1
        d.rows["personal"].sw.setChecked(False); d.apply_template("employee"); d.drag_to(d.rows["sigs"], 0); d.drag_done()
        d.set_opt("fmt", "image"); d.render(); assert d.cfg["order"][0] == "sigs"
        theme.DARK = not dark; d._check_mode(); assert d.tok["dark"] is (not dark)
        d.reject()
    finally:
        theme.DARK = old


def test_card_button_and_row_icon(monkeypatch):
    from PySide6.QtWidgets import QPushButton
    from zkdesk.gui import empexport as G
    from zkdesk.gui.pages import EmployeeCardDialog
    r, e = _repo()
    seen = []
    monkeypatch.setattr(G, "open_export", lambda parent, repo, emps, can, user="": seen.append((len(emps), user)))
    d = EmployeeCardDialog(r, e, True, False, can=ALL, user="osama")
    btn = [b for b in d.findChildren(QPushButton) if "تصدير الملف" in b.text()]
    assert btn, "الزر الذهبي مش موجود ببطاقة الموظف"
    btn[0].click(); assert seen == [(1, "osama")]
    d2 = EmployeeCardDialog(r, e, True, False)                          # بدون صلاحيات ممرّرة: ما في زر
    assert not [b for b in d2.findChildren(QPushButton) if "تصدير الملف" in b.text()]
    from zkdesk.gui.emppage import FaintActions
    assert any(c[3] == "report" for c in FaintActions.COLS)
