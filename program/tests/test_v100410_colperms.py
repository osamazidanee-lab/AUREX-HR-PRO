"""100.41.0 — صلاحيات على مستوى العمود/الحقل (مخفي / مقنّع •••• / عرض / تعديل).
1) الافتراضي لأي مستخدم قديم = نفس السلوك القديم (ما في شي بيتغيّر عند الترقية).
2) التخزين بعمود users.field_perms (فروقات عن الافتراضي بس) والجلسة بتقراها.
3) الحقل المخفي ما بيتسرّب: صفحة الموظفين، نافذة الموظف، تصدير Excel، كشف الرواتب PDF، ملف الموظف، ردود الجوال JSON، تقارير تيليجرام.
4) المقنّع بيطلع ••••، و«عرض» = ودجت للقراءة، والحفظ ما بيكتب إلا الحقول «تعديل».
5) جدول «الأعمدة والحقول» بنافذة المستخدم: أدوار جاهزة، نسخ من مستخدم، حفظ، ووضعين فاتح/غامق."""
import json, os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date, datetime, timedelta

import pytest

from zkdesk import fieldperms as FP, mobile, perms, schema, summary, tgreport
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))
PW = "Str0ng-Passw0rd!x"
PHONE, NID, IBAN = "0599123456", "401234567", "PS92PALS000000000400123456702"


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    r.add_department("المحاسبة"); r.add_shift("صباحية")
    r.add_employee(code="1", name_ar="أحمد", salary_type="monthly", base_salary=3777, allowances=222, hourly_rate=14, dept_id=1,
                   phone=PHONE, national_id=NID, bank_iban=IBAN, address="رام الله", birth_date="1990-05-21")
    r.add_employee(code="2", name_ar="سارة", salary_type="monthly", base_salary=2500, dept_id=1, phone="0597000000")
    d = date.today(); ps = []
    for dd in range(1, 6):
        day = (d - timedelta(days=dd)).isoformat()
        ps += [("1", day + " 08:00:00", 0, 0), ("1", day + " 16:00:00", 0, 0)]
    r.add_punches(0, ps, "manual")
    r.add_loan(1, 600, 100, d.strftime("%Y-%m"), "")
    return r


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


# ------------------------------------------------------------------ 1) الافتراضي = السلوك القديم
def test_defaults_follow_legacy_permissions():
    lv = lambda role: FP.levels({"role": role, "perms": perms.role_perms(role)})
    assert lv("admin") is None and FP.levels({"role": "custom", "perms": "*"}) is None
    acc, sup, hr, view = lv("accountant"), lv("supervisor"), lv("hr"), lv("viewer")
    assert acc["base_salary"] == FP.EDIT and acc["net_pay"] == FP.VIEW and acc["bank"] == FP.EDIT
    assert hr["base_salary"] == FP.EDIT and hr["phone"] == FP.EDIT
    for f in ("base_salary", "allowances", "bank", "net_pay", "loans", "ot_pay"):     # بلا صلاحية الرواتب = مخفي (كان «—» والصفحات مخفية)
        assert sup[f] == FP.HIDDEN and view[f] == FP.HIDDEN
    # بلا «الهوية والتواصل» = مقنّع (كان ••••••)
    nosens = FP.levels({"role": "custom", "perms": "employees", "perms_x": "-employees.sensitive"})
    assert all(nosens[f] == FP.MASK for f in ("phone", "national_id", "email", "address"))
    assert nosens["birth_date"] == FP.EDIT                                                 # ما كان عليه قيد
    # المحسوب (الصافي والسلف) ما إلو «تعديل» أبداً
    assert FP._cap("net_pay", FP.EDIT) == FP.VIEW and not FP.can_edit(None, "net_pay")


def test_schema_column_and_roundtrip():
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")
    cols = {c["name"] for c in r.db.q("PRAGMA table_info(users)")}
    assert "field_perms" in cols and any(c[0] == "field_perms" for c in schema.USER_NEW)
    uid = r.add_user("acct", "محاسب", PW, "accountant", perms.role_perms("accountant"))
    u = dict(r.db.one("SELECT * FROM users WHERE id=?", (uid,)))
    assert u["field_perms"] == "" and FP.levels(u) == FP.defaults(perms.parse(u))           # مستخدم قديم = بلا فرق
    chosen = dict(FP.defaults(perms.parse(u)), phone=FP.HIDDEN, national_id=FP.MASK)
    enc = FP.encode(chosen, perms.parse(u))
    assert json.loads(enc) == {"phone": 0, "national_id": 1}                                 # الفروقات بس
    r.update_user(uid, "محاسب", "accountant", u["perms"], True, {"field_perms": enc}, orig=u)
    row = next(x for x in r.users() if x["username"] == "acct")
    lv = FP.levels(row)
    assert lv["phone"] == FP.HIDDEN and lv["national_id"] == FP.MASK and lv["base_salary"] == FP.EDIT
    assert perms.change_summary(u, dict(u, field_perms=enc)) == "صلاحيات الحقول"


def test_helpers_table_scrub_editable():
    lv = dict(FP.defaults({"*"}), phone=FP.HIDDEN, base_salary=FP.MASK, net_pay=FP.HIDDEN)
    h, rows = FP.table(lv, ["الاسم", "الهاتف", "الراتب", "الصافي"], [["أحمد", PHONE, "3777", "4000"], ["سارة", "", "0", "1"]])
    assert h == ["الاسم", "الراتب"] and rows == [["أحمد", FP.MASKED], ["سارة", "0"]]
    s = FP.scrub({"items": [{"name": "x", "phone": PHONE, "net": 9.5, "contract": 3777, "bank_accounts": [{"iban": IBAN}]}]}, lv)
    assert s == {"items": [{"name": "x", "contract": FP.MASKED, "bank_accounts": [{"iban": IBAN}]}]}
    assert IBAN not in json.dumps(FP.scrub({"bank_accounts": [{"iban": IBAN}]}, dict(lv, bank=FP.HIDDEN)))
    ed = FP.editable(dict(lv, national_id=FP.VIEW), {"phone": "1", "national_id": "2", "name_ar": "n", "salary_type": "hourly", "base_salary": 5})
    assert ed == {"name_ar": "n"}                                                            # مخفي/عرض/مقنّع ما بينكتب (ونوع الراتب مع الأساسي)


# ------------------------------------------------------------------ 3) الصفحة والتصدير
def test_hidden_field_never_on_employees_page_or_exports(monkeypatch, tmp_path):
    _app()
    from zkdesk import export
    from zkdesk.gui import emppage, pages
    pages.SYNC = True
    r = mk(); r.fields = dict(FP.defaults({"*"}), phone=FP.HIDDEN, base_salary=FP.HIDDEN, national_id=FP.MASK, bank=FP.HIDDEN)
    p = emppage.EmployeesPage(r, None)
    p._set_status("all") if hasattr(p, "_set_status") else None
    for _ in range(20):
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()
        if p.t.rowCount():
            break
    assert p.t.rowCount() == 2 and p.t.isColumnHidden(7) and p.t.isColumnHidden(p.COL_SALARY)
    cells = " ".join(p.t.item(i, j).text() for i in range(p.t.rowCount()) for j in range(p.t.columnCount()) if p.t.item(i, j))
    assert PHONE not in cells and "3777" not in cells
    p.q.setText("0599"); p._apply_filter(); assert p.t.rowCount() == 0                    # ما بندوّر بحقل مخفي
    p.q.setText(""); p._apply_filter()
    # تصدير الجدول
    out = str(tmp_path / "t.xlsx")
    monkeypatch.setattr(pages.QFileDialog, "getSaveFileName", lambda *a, **k: (out, "Excel (*.xlsx)"))
    monkeypatch.setattr(pages, "say", lambda *a, **k: None); monkeypatch.setattr(emppage, "say", lambda *a, **k: None, raising=False)
    p.on_export()
    hs, rows = export.from_xlsx(out); blob = json.dumps([hs, rows], ensure_ascii=False)
    assert "الهاتف" not in hs and PHONE not in blob and "3777" not in blob
    # التصدير الكامل
    out2 = str(tmp_path / "full.xlsx")
    monkeypatch.setattr(pages.QFileDialog, "getSaveFileName", lambda *a, **k: (out2, "Excel (*.xlsx)"))
    p.on_export_full()
    hs, rows = export.from_xlsx(out2); blob = json.dumps([hs, rows], ensure_ascii=False)
    assert PHONE not in blob and IBAN not in blob and "3777" not in blob and NID not in blob and FP.MASKED in blob
    assert "رقم الهوية" in hs and "الهاتف" not in hs and "آيبان" not in hs
    # الحارس المركزي لأي جدول مطبوع/مصدَّر
    h, rr = pages.field_guard(p, ["الاسم", "الهاتف", "رقم الهوية"], [["أحمد", PHONE, NID]])
    assert h == ["الاسم", "رقم الهوية"] and rr == [["أحمد", FP.MASKED]]


def test_employee_dialog_levels_and_save():
    _app()
    from zkdesk.gui import pages
    r = mk(); e = r.employee(1)
    r.fields = dict(FP.defaults({"*"}), phone=FP.HIDDEN, national_id=FP.MASK, address=FP.VIEW, base_salary=FP.VIEW, bank=FP.HIDDEN)
    d = pages.EmployeeDialog(r, e)
    assert d.phone.isHidden() and d.phone.text() == ""
    assert d.nid.text() == FP.MASKED and d.nid.isReadOnly()
    assert d.addr.text() == "رام الله" and d.addr.isReadOnly()
    assert not d.base.isEnabled() and d.bank_iban.text() == "" and d.bank_iban.isHidden() and not d.can_salary
    d.base.setValue(9999); d.name_ar.setText("أحمد ع"); d.save()
    e2 = r.employee(1)
    assert e2["name_ar"] == "أحمد ع" and e2["phone"] == PHONE and e2["national_id"] == NID and e2["base_salary"] == 3777 and e2["bank_iban"] == IBAN
    # المستودع نفسه كمان: التعديلات اللي مش «تعديل» بتنشال
    assert r.editable({"phone": "1", "job_title": "x"}) == {"job_title": "x"}
    # بلا قيود (مدير) — نفس السلوك القديم
    r.fields = None; d = pages.EmployeeDialog(r, r.employee(1))
    assert d.phone.text() == PHONE and not d.nid.isReadOnly() and d.base.isEnabled()
    # الاستدعاء القديم بلا صلاحية الهوية = مقنّع كما كان
    d = pages.EmployeeDialog(r, r.employee(1), True, False)
    assert d.phone.text() == FP.MASKED and d.phone.isReadOnly()


def test_payroll_sheet_and_slips_hide_fields(monkeypatch):
    _app()
    from zkdesk import attendance as A
    from zkdesk.gui import pages
    r = mk(); m = date.today().strftime("%Y-%m")
    items = A.month_all(r, m)
    full = pages.payroll_html(m, items)
    net1 = "{:,.2f}".format(next(x for x in items if x["emp"]["code"] == "1")["pay"]["net"])
    assert "الصافي" in full and net1 in full
    lv = dict(FP.defaults({"*"}), net_pay=FP.HIDDEN, loans=FP.MASK)
    html = pages.payroll_html(m, items, None, lv)
    assert ">الصافي<" not in html and net1 not in html and "إجمالي الصافي" not in html and FP.MASKED in html
    # المستند الكامل (القسيمة) ما بيطلع لو فيه بند مش ظاهر
    p = pages.PayrollPage.__new__(pages.PayrollPage); msgs = []
    p.repo = r; p.can = lambda k: True
    monkeypatch.setattr(pages, "say", lambda *a, **k: msgs.append(a[1]))
    r.fields = lv
    assert p._doc_ok() is False and msgs
    r.fields = None
    assert p._doc_ok() is True


def test_employee_file_export_drops_hidden():
    from zkdesk import empexport as X
    r = mk(); r.fields = dict(FP.defaults({"*"}), phone=FP.HIDDEN, national_id=FP.MASK, net_pay=FP.HIDDEN, birth_date=FP.HIDDEN)
    a = date.today() - timedelta(days=10); b = date.today()
    d = X.collect(r, r.employee(1), a, b, lambda k: True)
    pv, sv = d["sections"]["personal"]["kv"], d["sections"]["salary"]["kv"]
    assert "phone" not in pv and pv["national_id"] == FP.MASKED and "m_net" not in sv and "birth_date" not in pv and "age" not in pv
    assert {"phone", "birth_date", "age"} <= d["sections"]["personal"]["_hidden"]
    assert PHONE not in json.dumps(d, ensure_ascii=False, default=str) and NID not in json.dumps(d, ensure_ascii=False, default=str)


# ------------------------------------------------------------------ الجوال (JSON) وتيليجرام
def _call(st, dev, method, path):
    import secrets, time
    ts = str(int(time.time())); nonce = secrets.token_hex(8)
    h = {"X-Device": dev["device_id"], "X-Ts": ts, "X-Nonce": nonce, "X-Sig": mobile.sign(dev["secret"], method, path, int(ts), nonce, b"")}
    return json.loads(mobile.handle(st, method, path, b"", h, "127.0.0.1")[2])


def test_mobile_json_respects_linked_account_fields():
    r = mk(); r.set_setting("mobile_enabled", "1"); r.set_setting("mgr_pair_account", "0"); r.add_user("admin", "a", PW, "admin", "*")
    uid = r.add_user("acct", "محاسب", PW, "accountant", perms.role_perms("accountant"))
    u = dict(r.db.one("SELECT * FROM users WHERE id=?", (uid,)))
    r.update_user(uid, "محاسب", "accountant", u["perms"], True,
                  {"field_perms": json.dumps({"net_pay": 0, "loans": 0, "base_salary": 1})}, orig=u)
    st = mobile.State(r); code = st.new_code(); p = st.pair(code, "جوال", "t", mobile.CERT_APP_SHA256, "127.0.0.1", st.vcode)
    st.decide(p["pair_id"], True, [k for k, _ in mobile.MGR_PERMS]); dev = st.poll(p["pair_id"], p["poll"])
    before = _call(st, dev, "GET", "/api/v1/employees/1")
    assert "net" in before and before["contract"] == 3777                                     # جوال بلا حساب = كما كان
    devs = json.loads(r.setting("mobile_devices", "{}")); devs[dev["device_id"]]["account"] = "acct"
    r.set_setting("mobile_devices", json.dumps(devs))
    st = mobile.State(r)
    card = _call(st, dev, "GET", "/api/v1/employees/1")
    assert "net" not in card and "loan_installment" not in card and "loan_remaining" not in card and card["contract"] == FP.MASKED
    rep = _call(st, dev, "GET", "/api/v1/reports/monthly")
    raw = json.dumps(rep, ensure_ascii=False)
    assert "total_net" not in rep and all("net" not in x and "loan" not in x for x in rep["payroll"]) and "3777" not in raw


def test_telegram_reports_channel_fields():
    r = mk(); m = date.today().strftime("%Y-%m")
    full = summary.monthly_payroll_report(r, m)
    assert "الصافي" in full and "إجمالي الصافي" in full
    assert tgreport.build(r, "payroll") == summary.monthly_payroll_report(r, None)                # الافتراضي: كما كان
    FP.set_channel(r, {"net_pay": FP.HIDDEN, "loans": FP.MASK, "base_salary": FP.HIDDEN})
    lv = FP.channel(r); assert lv["net_pay"] == FP.HIDDEN and lv["phone"] == FP.VIEW
    txt = tgreport.build(r, "payroll")
    assert "الصافي" not in txt and "أساسي" not in txt and "3777" not in txt and "قسط" in txt
    card = summary.employee_card_text(r, "1", m, "", lv)
    assert "الصافي" not in card and FP.MASKED in card
    FP.set_channel(r, {}); assert FP.channel(r) is None


# ------------------------------------------------------------------ من يدير المستخدمين ما بيعطي أوسع منه
def test_manager_cannot_grant_wider_fields():
    r = mk()
    pstr, xstr = perms.encode({"employees", "employees.sensitive", "employees.edit", "users"})
    r.add_user("mgr", "م", "Bx7-Passw0rd1", "custom", pstr, {"perms_x": xstr, "field_perms": json.dumps({"phone": 1})})
    me = dict(r.db.one("SELECT * FROM users WHERE username='mgr'"))
    g = perms.parse({"perms": pstr, "perms_x": xstr})
    bad = perms.manage_error(me, None, g, {"field_perms": ""})
    assert bad and "حقول" in bad
    assert perms.manage_error(me, None, g, {"field_perms": json.dumps({"phone": 1})}) == ""


# ------------------------------------------------------------------ 5) الواجهة
@pytest.mark.parametrize("dark", [False, True])
def test_user_dialog_fields_tab(dark, monkeypatch):
    qa = _app()
    from zkdesk.gui import hr_pages, theme
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")
    uid = r.add_user("sara", "سارة", PW, "hr", perms.role_perms("hr"))
    r.add_user("khaled", "خالد", PW, "accountant", perms.role_perms("accountant"))
    monkeypatch.setattr(hr_pages, "say", lambda *a, **k: None)
    theme.apply(qa, dark)
    try:
        u = dict(r.db.one("SELECT * FROM users WHERE id=?", (uid,)))
        d = hr_pages.UserDialog(r, u, actor=None)
        g = d.fgrid
        assert d.tabs.tabText(d.tabs.count() - 1) == "الأعمدة والحقول"
        assert g.levels() == FP.levels(u)                                                       # بلا إعداد = الافتراضي
        assert not g.groups["net_pay"].button(FP.EDIT).isEnabled()                              # المحسوب بلا «تعديل»
        g.apply_preset("dept_manager"); assert g.levels()["base_salary"] == FP.HIDDEN and g.levels()["phone"] == FP.VIEW
        g.reset(); g.groups["phone"].button(FP.MASK).click(); assert g.levels()["phone"] == FP.MASK
        d.cb["employees.salary"].setChecked(False)                                              # اللي ما انلمس بيلحق الصلاحيات العامة
        assert g.levels()["base_salary"] == FP.HIDDEN and g.levels()["phone"] == FP.MASK
        d.cb["employees.salary"].setChecked(True)
        i = next(j for j in range(g.copy_from.count()) if g.copy_from.itemText(j) == "خالد"); g.copy_from.setCurrentIndex(i); g.copy_user()
        assert g.levels()["bank"] == FP.EDIT and g.levels()["net_pay"] == FP.VIEW
        g.groups["bank"].button(FP.HIDDEN).click()
        d.resize(1366, 740); d.tabs.setCurrentWidget(g); d.show(); qa.processEvents()
        img = d.grab().toImage(); assert img.width() > 0
        assert g.width() <= 1366
        d.save()
        row = dict(r.db.one("SELECT * FROM users WHERE id=?", (uid,)))
        assert FP.levels(row)["bank"] == FP.HIDDEN and json.loads(row["field_perms"])["bank"] == 0
        d.close()
        from zkdesk.gui.fieldperms_ui import ChannelDialog
        c = ChannelDialog(None, r); c.grid.groups["net_pay"].button(FP.HIDDEN).click(); c.save()
        assert FP.channel(r)["net_pay"] == FP.HIDDEN and not c.grid.groups["phone"].button(FP.EDIT).isEnabled()
    finally:
        theme.apply(qa, False)
