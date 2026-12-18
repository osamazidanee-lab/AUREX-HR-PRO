"""100.41.0 — مراجعة تداخل الميزات الخمس (سجل التعديلات، صلاحيات الحقول، النظام المالي، عرض المداومين، لوحات الرئيسية).
كل اختبار هون بيغطي خلل حقيقي لقيناه لما اجتمعت الميزات بنفس الإصدار."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from types import SimpleNamespace

import pytest

from test_v100350 import _close, _repo, _win


def _lv(**over):
    """درجات حقول: كل شي «تعديل» إلا اللي بنحدده."""
    from zkdesk import fieldperms as FP
    d = {k: FP._cap(k, FP.EDIT) for k in FP.KEYS}
    d.update(over)
    return d


# ---------------------------------------------------------------- بطاقة الموظف من «المداومون الآن»
def test_duty_info_honours_field_levels():
    from zkdesk import dutyinfo, fieldperms as FP
    from datetime import date
    r = _repo()
    eid = r.add_employee(code="5", name_ar="سامي", phone="0791234567")
    r.add_loan(eid, 600, 100, date.today().strftime("%Y-%m"))
    can = lambda k: True                                                          # noqa: E731
    # بلا قيد (مدير): نفس السلوك القديم
    info = dutyinfo.employee_info(r, eid, {}, can)
    assert info["phone"] == "079 ••• 4567" and info["loan_left"] == 600
    # عنده صلاحية القسم لكن الحقول مخفية: ولا رقم ولا سلفة
    r.fields = _lv(phone=FP.HIDDEN, loans=FP.HIDDEN)
    info = dutyinfo.employee_info(r, eid, {}, can)
    assert info["phone"] is None and info["loan_left"] is None
    # مقنّعة: بتطلع •••• (مش الرقم)
    r.fields = _lv(phone=FP.MASK, loans=FP.MASK)
    info = dutyinfo.employee_info(r, eid, {}, can)
    assert info["phone"] == FP.MASKED and info["loan_left"] == FP.MASKED


def test_duty_dialog_renders_masked_loan(monkeypatch):
    from PySide6.QtWidgets import QApplication, QLabel
    from zkdesk import fieldperms as FP
    from zkdesk.gui import dutydetail, pages
    qa = QApplication.instance() or QApplication([])
    pages.SYNC = True
    r = _repo(); eid = r.add_employee(code="5", name_ar="سامي")
    d = dutydetail.EmpDutyDialog(None, r, {"id": eid, "name": "سامي", "code": "5"})
    d._loaded({"name": "سامي", "loan_left": FP.MASKED, "leave_left": None, "pending": None, "phone": FP.MASKED, "item": {}}, None)
    texts = [x.text() for x in d.findChildren(QLabel)]
    assert any(FP.MASKED in t for t in texts)
    d.deleteLater(); qa.processEvents()


# ---------------------------------------------------------------- معرض أدوات الرئيسية
def test_gallery_money_widgets_honour_field_levels():
    from zkdesk import homewidgets, fieldperms as FP
    r = _repo(); r.add_employee(code="1", name_ar="أحمد", base_salary=900)
    keys = lambda lv: {m["key"] for m in homewidgets.available(lambda s: True, lv)}     # noqa: E731
    assert {"payroll_cost", "open_loans"} <= keys(None)
    hid = _lv(net_pay=FP.HIDDEN, loans=FP.HIDDEN)
    assert not ({"payroll_cost", "payroll_by_dept", "open_loans", "loan_requests"} & keys(hid))
    assert homewidgets.load(r, "payroll_cost", lv=hid) == {"hidden": True}
    msk = _lv(net_pay=FP.MASK, loans=FP.MASK)
    assert homewidgets.load(r, "payroll_cost", lv=msk)["value"] == FP.MASKED
    assert homewidgets.load(r, "open_loans", lv=msk)["value"] == FP.MASKED
    bars = homewidgets.load(r, "payroll_by_dept", lv=msk)
    assert bars.get("masked") and all(v == 1 for _n, v in bars["bars"])
    # أعياد الميلاد = حقل «تاريخ الميلاد»
    from datetime import date
    r.db.x("UPDATE employees SET birth_date=?", ("1990-%s-05" % date.today().strftime("%m"),))
    assert homewidgets.load(r, "birthdays", lv=_lv(birth_date=FP.MASK))["rows"][0][1] == FP.MASKED
    assert homewidgets.load(r, "birthdays", lv=_lv(birth_date=FP.HIDDEN)) == {"hidden": True}
    # بلا lv صريح: من الجلسة
    r.fields = hid
    assert homewidgets.load(r, "payroll_cost") == {"hidden": True}


def test_gallery_card_on_published_board_checks_section_permission(monkeypatch):
    """لوحة منشورة لدور (المشرف ما إله «الرواتب»): أداة تكلفة الرواتب ما بتتحمّل أصلاً."""
    from PySide6.QtWidgets import QApplication, QWidget
    from zkdesk import homewidgets
    from zkdesk.gui import homeboard
    qa = QApplication.instance() or QApplication([])
    r = _repo()
    called = []
    monkeypatch.setattr(homewidgets, "load", lambda *a, **k: called.append(a) or {"value": "1"})
    host = QWidget(); host.repo = r; host.can_sec = lambda s: s != "payroll"
    c = homeboard.GalleryCard({"id": "w1", "wkey": "payroll_cost"}, host); c.show(); c.refresh(True); qa.processEvents()
    assert not called and c.big.text() == "—"
    c.hide(); c.deleteLater(); host.deleteLater(); qa.processEvents()


# ---------------------------------------------------------------- سجل التعديلات × صلاحيات الحقول
def test_change_log_masker_honours_field_levels():
    from zkdesk import changelog, fieldperms as FP
    r = _repo(); eid = r.add_employee(code="1", name_ar="أحمد", base_salary=900, phone="0790000000")
    old = r._employee_any(eid)
    r.update_employee(eid, base_salary=1000, phone="0791111111")
    r.log_emp_edit(old, {"base_salary": 1000, "phone": "0791111111"}, "admin")
    rows = {x["field"]: x for x in r.change_page()}
    sal, ph = rows["الراتب الأساسي"], rows["الهاتف"]
    m = changelog.masker(r, True, True)
    assert m(sal, sal["new_val"]) == "1000" and m(ph, ph["new_val"]) == "0791111111"
    r.fields = _lv(base_salary=FP.HIDDEN, phone=FP.MASK)
    m = changelog.masker(r, True, True)
    assert m(sal, sal["new_val"]) == "••••" and m(ph, ph["new_val"]) == "••••"
    # السلف والمكافآت كمان (نوع السطر)
    assert changelog.field_of(r, {"entity": "loan", "field": "سلفة جديدة"}) == "loans"
    assert changelog.field_of(r, {"entity": "adjust", "field": "إضافة خصم"}) == "deductions"
    assert changelog.field_of(r, {"entity": "salary", "field": "حالة رواتب شهر 2026-01"}) is None


def test_undo_does_not_bypass_field_levels():
    from zkdesk import fieldperms as FP
    r = _repo(); eid = r.add_employee(code="1", name_ar="أحمد", base_salary=900)
    old = r._employee_any(eid)
    r.update_employee(eid, base_salary=1000); r.log_emp_edit(old, {"base_salary": 1000}, "admin")
    cid = next(x["id"] for x in r.change_page() if x["field"] == "الراتب الأساسي")
    r.fields = _lv(base_salary=FP.VIEW)                      # بيشوف الراتب بس ما بيعدّله
    with pytest.raises(ValueError):
        r.undo_change(cid, "u")
    assert float(r._employee_any(eid)["base_salary"]) == 1000
    assert not any(x["undo_of"] == cid for x in r.change_page())
    r.fields = None
    r.undo_change(cid, "admin")
    assert float(r._employee_any(eid)["base_salary"]) == 900


def test_undo_refused_in_closed_month_leaves_no_trace():
    r = _repo(); eid = r.add_employee(code="1", name_ar="أحمد")
    r.db.insert("punches", {"device_id": 0, "code": "1", "ts": "2025-03-04 08:00:00", "status": 0, "punch": 0, "source": "manual"})
    pid = r.db.one("SELECT id FROM punches")["id"]
    r.edit_punch(pid, "2025-03-04 08:30", None, "خطأ", "admin")
    cid = r.change_page()[0]["id"]
    r.payroll_set_state("2025-03", "closed", "admin")
    n = r.change_count()
    with pytest.raises(ValueError):
        r.undo_change(cid, "admin")
    assert r.change_count() == n and str(r.db.one("SELECT ts FROM punches WHERE id=?", (pid,))["ts"]).startswith("2025-03-04 08:30")


# ---------------------------------------------------------------- النظام المالي بسجل التعديلات
def test_finance_settings_written_to_change_log():
    from zkdesk import finrules
    r = _repo(); r.actor = "admin"
    s = finrules.snapshot(r)
    done = finrules.save(r, dict(s, net_round=1.0, late_on=True, late_mult=1.5, late_free=30), s, "admin")
    assert {"net_round", "late_rule"} <= set(done)
    rows = {x["field"]: x for x in r.change_page({"entity": "salary"})}
    assert rows["النظام المالي · تقريب صافي الراتب"]["old_val"] == "بلا تقريب" and rows["النظام المالي · تقريب صافي الراتب"]["new_val"] == "1"
    assert rows["النظام المالي · خصم التأخير"]["new_val"].startswith("×1.5") and rows["النظام المالي · خصم التأخير"]["usr"] == "admin"
    assert not rows["النظام المالي · خصم التأخير"]["can_undo"]          # قاعدة بسجل شهري — ما بترجع من السجل


# ---------------------------------------------------------------- لوحات منشورة + إعداد المداومين لكل المستخدمين بالتدقيق
def test_unpublish_board_is_audited():
    from zkdesk import homeboards
    from zkdesk.gui.app import MainWindow
    r = _repo()
    board = {"id": "b1", "name": "المالية", "widgets": [], "shortcuts": []}
    assert homeboards.set_role_board(r, "supervisor", board)
    user = {"id": 2, "username": "boss", "role": "admin", "perms": "*"}
    rb = homeboards.role_boards(r, "supervisor")[0]
    fake = SimpleNamespace(repo=r, user=user, boards={"boards": [rb], "active": rb["id"]}, refresh_boards=lambda rebuild=False: None)
    MainWindow.unpublish_board(fake, rb["id"])
    assert not homeboards.role_boards(r, "supervisor")
    assert any("إلغاء نشر" in a["what"] for a in r.audit_list(10))


def test_duty_for_all_is_admin_only_and_audited():
    from zkdesk import uiprefs
    r = _repo()
    admin = {"id": 1, "username": "boss", "role": "admin", "perms": "*"}
    uiprefs.save_duty(r, admin, {"mode": "tiles"}, for_all=True)
    assert any("المداومون الآن" in a["what"] for a in r.audit_list(10))
    with pytest.raises(PermissionError):
        uiprefs.save_duty(r, {"id": 3, "username": "x", "role": "hr", "perms": "employees"}, {"mode": "faces"}, for_all=True)
    assert uiprefs.load(r, {"id": 9, "role": "viewer", "perms": "employees"})["duty"]["mode"] == "tiles"


# ---------------------------------------------------------------- مركز الإعدادات: البحث
def test_settings_search_finds_duty_page_and_field_permissions():
    from zkdesk.gui import setcenter
    qa, r, w = _win()
    try:
        b = setcenter.SettingsBody(w, r)
        # 100.53.0: صلاحيات الحقول مكانها «النظام ‹ المستخدمون والصلاحيات» بس؛ الإعدادات العامة بتلاقي أقسامها بالاسم والشرح
        home, sec = b.keys.index("home"), b.keys.index("company")
        b._search("المداومون")
        assert not b.nav.item(home).isHidden()
        b._search("الشعار")
        assert not b.nav.item(sec).isHidden()
        assert not b.findChildren(setcenter.LinkTile)                     # ولا بطاقة بتطلّع برّا الإعدادات
        b._search("")
        assert not b.nav.item(home).isHidden() and not b.nav.item(sec).isHidden()
        b.deleteLater()
    finally:
        _close(w)


# ---------------------------------------------------------------- الترجمة
def test_no_conflicting_english_across_10041_blocks():
    from zkdesk import i18n_en as M
    seen, bad = {}, []
    for name in ("_P410_CHROME", "_P10041_FIN", "_P10041_DUTY", "_P41_COLPERMS", "_P41_AUDIT", "_P10041_HOME", "_P10041_XREV"):
        for line in getattr(M, name).strip("\n").splitlines():
            a, _, e = line.partition("|")
            if a and e:
                if a in seen and seen[a] != e:
                    bad.append((a, seen[a], e))
                seen.setdefault(a, e)
    assert not bad, bad
