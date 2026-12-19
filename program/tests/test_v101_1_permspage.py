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
