"""101.1.0: «بموافقة المدير» على مستوى الحقل + حفظ/تحميل كل الأوضاع + حدود غير مدير النظام."""
from zkdesk import fieldperms as FP, perms


def test_field_approval_keys_encode_and_check():
    g = {"employees", "employees.edit", perms.field_apr_key("base_salary"), perms.apr_key("emp.edit"), "apr.field.nonsense", "apr.zzz"}
    pstr, xstr = perms.encode(g)
    x = set(xstr.split(","))
    assert "apr.field.base_salary" in x and "apr.emp.edit" in x
    assert "apr.field.nonsense" not in x and "apr.zzz" not in x
    back = perms.parse({"role": "custom", "perms": pstr, "perms_x": xstr})
    assert perms.needs_field_approval(back, "base_salary") and not perms.needs_field_approval(back, "phone")
    assert perms.needs_approval(back, "emp.edit") and perms.op_mode(back, "emp.edit") == "approval"
    assert not perms.needs_field_approval({"*", "apr.field.base_salary"}, "base_salary")
    assert not perms.needs_field_approval(set(), "base_salary") and not perms.needs_field_approval(None, "base_salary")
    assert perms.is_apr_key("apr.field.phone") and not perms.is_apr_key("apr.field.x") and perms.is_apr_key("apr.punch.add")


def test_template_keeps_approval_keys():
    class R:
        def __init__(self): self.d = {}
        def setting(self, k, dflt=""): return self.d.get(k, dflt)
        def set_setting(self, k, v): self.d[k] = v
    r = R()
    perms.save_template(r, "t1", {"employees", "apr.emp.edit", "apr.field.phone", "-act.employees.delete"})
    assert set(perms.templates(r)["t1"]) == {"employees", "apr.emp.edit", "apr.field.phone", "-act.employees.delete"}


def test_limited_manager_cannot_remove_own_approval():
    actor = {"role": "custom", "perms": "users,employees,employees.edit,punch.manual",
             "perms_x": "apr.emp.edit,apr.field.phone", "field_perms": ""}
    # نفس صلاحياته مع الموافقة: مسموح
    ok = perms.parse({"role": "custom", "perms": "employees,employees.edit", "perms_x": "apr.emp.edit,apr.field.phone"})
    assert perms.limits_error(actor, ok, {}) == ""
    # بلا موافقة على تعديل الموظف: مرفوض
    bad = perms.parse({"role": "custom", "perms": "employees,employees.edit", "perms_x": "apr.field.phone"})
    assert perms.limits_error(actor, bad, {})
    assert perms.manage_error(actor, None, bad, {})
    # حقل الهاتف «تعديل» بلا موافقة: مرفوض
    bad2 = perms.parse({"role": "custom", "perms": "employees,employees.edit", "perms_x": "apr.emp.edit"})
    assert perms.limits_error(actor, bad2, {})
    # ممنوع من تعديل الموظف أصلاً: مسموح (أضيق)
    narrow = perms.parse({"role": "custom", "perms": "employees", "perms_x": ""})
    assert perms.limits_error(actor, narrow, {"field_perms": '{"phone": 2}'}) == ""
    # مدير النظام بلا حدود
    assert perms.limits_error({"role": "admin", "perms": "*"}, bad, {}) == ""


# ------------------------------------------------------------------ الواجهة: صفحة الصلاحيات الكاملة
PW = "Kq7-Wzt-9182x"


def _setup():
    import os, tempfile
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk import schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    from zkdesk.gui import app as _gapp, hr_pages, pages  # noqa: F401  (يسجّل الأقسام وقوائمها)
    pages.SYNC = True
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.add_department("A"); r.add_department("B")
    r.add_user("admin", "a", PW, "admin", "*")
    return r, hr_pages


def _row(r, name):
    x = r.db.one("SELECT * FROM users WHERE username=?", (name,))
    return dict(x) if x else None


def test_board_round_trip_all_modes(monkeypatch):
    r, hr = _setup()
    from zkdesk import approvals
    from zkdesk.gui import permspage as PP
    msgs = []
    monkeypatch.setattr(hr, "say", lambda *a, **k: msgs.append(a[1] if len(a) > 1 else ""))
    r.add_user("sup", "مشرف", PW, "supervisor", perms.role_perms("supervisor"))
    r.add_user("boss2", "معتمد", PW, "hr", perms.role_perms("hr"))
    d = hr.UserDialog(r, _row(r, "sup"), actor=_row(r, "admin"))
    m = d; B = d.board
    assert [g for g, _ in B.groups][:3] == ["الموظفون", "الحضور", "الرواتب"]
    emp = {x["id"]: x for x in PP.actions_for("employees")}
    rep = {x["id"]: x for x in PP.actions_for("reports")}
    # الصفحة: ظاهرة/مخفية
    B._set_visible("departments", True); B._set_visible("charts", False)
    # العمليات: مباشر / بموافقة المدير / ممنوع
    PP.set_row_mode(m, "employees", emp["edit"], "approval")
    PP.set_row_mode(m, "employees", emp["emp.active"], "approval")
    PP.set_row_mode(m, "employees", emp["delete"], "denied")
    PP.set_row_mode(m, "employees", emp["add"], "direct")
    PP.set_row_mode(m, "reports", rep["add"], "approval")
    PP.set_row_mode(m, "reports", rep["export"], "denied")
    assert PP.row_mode(m, "employees", emp["edit"]) == "approval" and PP.row_mode(m, "employees", emp["delete"]) == "denied"
    # الحقول: إخفاء / مقنّع / مشاهدة مع تعديل مباشر وبموافقة وممنوع
    PP.set_field(m, "bank", vis="hide"); PP.set_field(m, "email", vis="mask")
    PP.set_field(m, "phone", vis="show", edit="approval"); PP.set_field(m, "address", vis="show", edit="denied")
    PP.set_field(m, "national_id", vis="show", edit="direct")
    assert PP.field_state(m, "phone") == ("show", "approval") and PP.field_state(m, "net_pay")[1] is None
    # المعتمدون
    d.apr_main.setCurrentIndex(d.apr_main.findData("boss2"))
    d.save(); assert not msgs, msgs
    u = _row(r, "sup"); g = perms.parse(u); lv = FP.levels(u)
    assert perms.can_section(g, "departments") and not perms.can_section(g, "charts")
    assert perms.op_mode(g, "emp.edit") == "approval" and perms.op_mode(g, "emp.active") == "approval"
    assert perms.op_mode(g, "punch.add") == "approval" and perms.op_mode(g, "punch.edit") == "direct"
    assert not perms.act_ok(g, "employees", "delete") and perms.act_ok(g, "employees", "add") and perms.can(g, "employees.add")
    assert not perms.act_ok(g, "reports", "export")
    assert lv["bank"] == FP.HIDDEN and lv["email"] == FP.MASK and lv["phone"] == FP.EDIT and lv["address"] == FP.VIEW and lv["national_id"] == FP.EDIT
    assert perms.needs_field_approval(g, "phone") and not perms.needs_field_approval(g, "national_id")
    assert approvals.approvers(r, "sup") == ["boss2"]
    assert u["role"] == "custom"
    # إعادة الفتح بتقرأ نفس الأوضاع
    d2 = hr.UserDialog(r, u, actor=_row(r, "admin"))
    assert PP.row_mode(d2, "employees", emp["edit"]) == "approval" and PP.row_mode(d2, "employees", emp["delete"]) == "denied"
    assert PP.row_mode(d2, "reports", rep["add"]) == "approval" and PP.row_mode(d2, "reports", rep["export"]) == "denied"
    assert PP.field_state(d2, "phone") == ("show", "approval") and PP.field_state(d2, "bank")[0] == "hide" and PP.field_state(d2, "email")[0] == "mask"
    assert PP.field_state(d2, "address") == ("show", "denied") and not PP.sec_on(d2, "charts")
    assert d2.apr_main.currentData() == "boss2"
    # إرجاعها مباشر بيشيل مفتاح الموافقة
    PP.set_row_mode(d2, "employees", emp["edit"], "direct"); PP.set_field(d2, "phone", vis="hide"); d2.save()
    g2 = perms.parse(_row(r, "sup"))
    assert perms.op_mode(g2, "emp.edit") == "direct" and "apr.field.phone" not in g2


def test_board_ui_disables_unsupported_approval_and_search():
    r, hr = _setup()
    from zkdesk.gui import permspage as PP
    r.add_user("hruser", "x", PW, "hr", perms.role_perms("hr"))
    d = hr.UserDialog(r, _row(r, "hruser"), actor=None)
    d.board.pick_menu("الرواتب"); d.board.pick_page("payroll")
    w = d.board.main.widget()
    chs = [c for c in w.findChildren(PP.Choice) if "approval" in c.btns and "denied" in c.btns and c.btns["denied"].toolTip() != ""
           or ("approval" in c.btns and not c.btns["approval"].isEnabled())]
    assert chs and all(c.btns["approval"].toolTip() == "هذه العملية تُنفّذ مباشرة أو تُمنع فقط" for c in chs if not c.btns["approval"].isEnabled())
    assert d.board.filter("الراتب") and not d.board.filter("zzz-لا-يوجد")
    d.board.filter("")
    assert d.board.menu_cards["الرواتب"].isChecked()


def test_limited_manager_saves_are_checked_and_approvers_locked(monkeypatch):
    r, hr = _setup()
    from zkdesk import approvals
    from zkdesk.gui import permspage as PP
    msgs = []
    monkeypatch.setattr(hr, "say", lambda *a, **k: msgs.append(a[1] if len(a) > 1 else ""))
    pstr, xstr = perms.encode(perms.effective({"users", "employees", "employees.edit"}) | {"apr.emp.edit"})
    r.add_user("mgr", "m", PW, "custom", pstr, {"perms_x": xstr})
    r.add_user("clerk", "c", PW, "custom", pstr, {"perms_x": xstr})
    me = _row(r, "mgr")
    d = hr.UserDialog(r, _row(r, "clerk"), actor=me)
    assert not d.apr_main.isEnabled() and d.apr_admin_only
    emp = {x["id"]: x for x in PP.actions_for("employees")}
    PP.set_row_mode(d, "employees", emp["edit"], "direct")        # يشيل الموافقة اللي عليه هو
    d.save()
    assert msgs and "apr.emp.edit" in perms.parse(_row(r, "clerk"))
    msgs.clear()
    d2 = hr.UserDialog(r, _row(r, "clerk"), actor=me)
    PP.set_row_mode(d2, "employees", emp["delete"], "denied"); d2.save()
    assert not msgs and not perms.act_ok(perms.parse(_row(r, "clerk")), "employees", "delete")
    assert approvals.approvers(r, "clerk") == []
