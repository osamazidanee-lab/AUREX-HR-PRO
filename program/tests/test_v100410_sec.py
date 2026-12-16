"""100.41.0 — مراجعة أمنية للكود الجديد: التراجع (الصلاحيات، النطاق، القيم الأحدث، السطور المتلاعب فيها)، سلسلة سجل
التعديلات (حذف الذيل)، إخفاء القيم حسب صلاحيات الحقول، التقارير المجدولة على تيليجرام، تعديل البصمة خارج النطاق،
أدوات وأيقونات الرئيسية، إعدادات المداومين «لكل المستخدمين»، وبطاقة الموظف."""
import json
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import datetime, timedelta

import pytest

from zkdesk import auditchain, changelog, fieldperms, perms, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY); r.actor = "admin"; return r


def _emp(r, code="100", name="محمد علي", **kw):
    return r.add_employee(code=code, name_ar=name, base_salary=kw.pop("base_salary", 450), **kw)


def _punches(r, code="100"):
    day = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    r.add_punches(0, [(code, day + " 08:10:00", 0, 0), (code, day + " 16:05:00", 0, 1)], "manual")
    return r.db.q("SELECT * FROM punches WHERE code=? ORDER BY ts", (code,))


def _rows(r, **flt):
    return r.change_page(flt or None, 0, 200)


def _user(perms_list, field_perms="", dept_scope=""):
    return {"role": "custom", "perms": ",".join(perms_list), "perms_x": "", "field_perms": field_perms, "dept_scope": dept_scope}


# ================================================================== التراجع
def test_undo_refuses_to_overwrite_newer_employee_value():
    r = mk(); e = _emp(r, phone="0790")
    old = r.employee(e); r.update_employee(e, phone="0788"); r.log_emp_edit(old, {"phone": "0788"}, "omar")
    first = _rows(r)[0]["id"]
    old = r.employee(e); r.update_employee(e, phone="0777"); r.log_emp_edit(old, {"phone": "0777"}, "sara")
    with pytest.raises(ValueError):
        r.undo_change(first, "admin")
    assert r.employee(e)["phone"] == "0777"                 # التعديل الأحدث ما انكتب فوقه
    assert not r.db.q("SELECT id FROM change_log WHERE undo_of=?", (first,))


def test_undo_numeric_value_still_matches_after_reload():
    r = mk(); e = _emp(r)
    old = r.employee(e); r.update_employee(e, base_salary="500.00"); r.log_emp_edit(old, {"base_salary": "500.00"}, "sara")
    r.undo_change(_rows(r, entity="salary")[0]["id"], "admin")
    assert float(r.employee(e)["base_salary"]) == 450


def test_undo_shift_refuses_when_changed_again():
    r = mk(); sid = r.add_shift("صباحي", "08:00", "16:00")
    r.update_shift(sid, by="omar", start_t="09:00")
    first = _rows(r, entity="shift")[0]["id"]
    r.update_shift(sid, by="sara", start_t="10:00")
    with pytest.raises(ValueError):
        r.undo_change(first, "admin")
    assert r.db.one("SELECT start_t FROM shifts WHERE id=?", (sid,))["start_t"] == "10:00"


def test_undo_punch_edit_refuses_when_punch_edited_again():
    r = mk(); _emp(r); ps = _punches(r); p = ps[0]
    cid = r.edit_punch(p["id"], p["ts"][:11] + "08:00", 0, "نسي يبصم", "sara")
    r.edit_punch(p["id"], p["ts"][:11] + "07:55", 0, "تصحيح بطلب الموظف", "omar")
    with pytest.raises(ValueError):
        r.undo_change(cid, "admin")
    assert r.db.one("SELECT ts FROM punches WHERE id=?", (p["id"],))["ts"][11:16] == "07:55"


def test_undo_loan_stop_refuses_when_state_changed_again():
    r = mk(); e = _emp(r)
    lid = r.add_loan(e, 300, 50, datetime.now().strftime("%Y-%m"), by="k")
    r.stop_loan(lid, True, by="k"); stop = _rows(r, entity="loan")[0]["id"]
    r.stop_loan(lid, False, by="k")
    with pytest.raises(ValueError):
        r.undo_change(stop, "admin")


def test_undo_respects_field_levels_of_session():
    r = mk(); e = _emp(r)
    old = r.employee(e); r.update_employee(e, base_salary=500); r.log_emp_edit(old, {"base_salary": 500}, "sara")
    row = _rows(r, entity="salary")[0]
    r.fields = fieldperms.levels(_user(["employees", "employees.edit", "payroll", "audit", "audit.undo"]))   # الراتب «عرض» بس
    assert not fieldperms.can_edit(r.fields, "base_salary")
    with pytest.raises(ValueError):
        r.undo_change(row["id"], "acc")
    r.fields = None
    assert float(r.employee(e)["base_salary"]) == 500


def test_undo_respects_department_scope():
    r = mk(); d1 = r.add_department("المبيعات"); d2 = r.add_department("المحاسبة")
    e = _emp(r, phone="0790", dept_id=d1)
    old = r.employee(e); r.update_employee(e, phone="0788"); r.log_emp_edit(old, {"phone": "0788"}, "omar")
    row = _rows(r)[0]
    r.scope = {d2}
    with pytest.raises(ValueError):
        r.undo_change(row["id"], "branch")
    r.scope = None
    assert r.employee(e)["phone"] == "0788"


def test_undo_requires_section_permission_when_given():
    r = mk(); e = _emp(r)
    lid = r.add_loan(e, 300, 50, (datetime.now().replace(day=1) + timedelta(days=40)).strftime("%Y-%m"), by="k")
    row = _rows(r, entity="loan")[0]
    with pytest.raises(ValueError):
        changelog.undo(r, row["id"], "u", can=lambda k: k != "loans")
    assert r.db.one("SELECT id FROM loans WHERE id=?", (lid,))
    changelog.undo(r, row["id"], "u", can=lambda k: True)
    assert not r.db.one("SELECT id FROM loans WHERE id=?", (lid,))


def test_undo_refuses_tampered_or_unsigned_row():
    r = mk(); e = _emp(r, phone="0790")
    old = r.employee(e); r.update_employee(e, phone="0788"); r.log_emp_edit(old, {"phone": "0788"}, "omar")
    row = _rows(r)[0]
    r.db.x("UPDATE change_log SET usr='ghost' WHERE id=?", (row["id"],))       # تلاعب مباشر بالقاعدة
    with pytest.raises(ValueError):
        r.undo_change(row["id"], "admin")
    r.db.x("UPDATE change_log SET mac='', prev='' WHERE id=?", (row["id"],))    # ونزع التوقيع كمان
    with pytest.raises(ValueError):
        r.undo_change(row["id"], "admin")
    assert r.employee(e)["phone"] == "0788"


def test_undo_page_passes_permission_checker():
    import inspect
    from zkdesk.gui import changespage
    src = inspect.getsource(changespage.ChangesPage.undo)
    assert "can=" in src


# ================================================================== السلسلة: حذف الذيل والترتيب
def test_verify_detects_tail_truncation_and_missing_anchor():
    r = mk(); e = _emp(r)
    for i in range(4):
        r.log_change("u", "emp", e, e, "f%d" % i, "a", "b")
    assert r.change_verify()["ok"]
    last = r.db.one("SELECT MAX(id) AS m FROM change_log")["m"]
    r.db.x("DELETE FROM change_log WHERE id=?", (last,))                       # حذف آخر سطر بصمت
    assert not r.change_verify()["ok"]
    r2 = mk(); e2 = _emp(r2)
    r2.log_change("u", "emp", e2, e2, "f", "a", "b")
    r2.db.x("DELETE FROM meta WHERE k=?", (auditchain.CHG_ANCHOR,))           # ومحي المرساة كمان
    assert not r2.change_verify()["ok"]


def test_verify_anchor_follows_batch_writes_and_unlimited_scan():
    r = mk(); e = _emp(r)
    r.log_changes([("emp", e, e, "f%d" % i, "a", "b") for i in range(5)], "sara")
    assert r.change_verify()["ok"] and r.change_verify(None)["ok"]
    r.db.x("DELETE FROM change_log WHERE id=(SELECT MAX(id) FROM change_log)")
    assert not r.change_verify(None)["ok"]


def test_verify_detects_reordering():
    r = mk(); e = _emp(r)
    for i in range(4):
        r.log_change("u", "emp", e, e, "f%d" % i, "a", "b")
    ids = [x["id"] for x in r.db.q("SELECT id FROM change_log ORDER BY id")]
    a, b = (dict(r.db.one("SELECT * FROM change_log WHERE id=?", (i,))) for i in ids[1:3])
    cols = [k for k in a if k != "id"]
    for src, dst in ((a, ids[2]), (b, ids[1])):
        r.db.x("UPDATE change_log SET %s WHERE id=?" % ",".join("%s=?" % c for c in cols), tuple(src[c] for c in cols) + (dst,))
    assert not r.change_verify()["ok"]


def test_restore_of_change_log_does_not_raise_false_tail_alarm():
    from zkdesk import backup
    r = mk(); e = _emp(r)
    for i in range(3):
        r.log_change("u", "emp", e, e, "f%d" % i, "a", "b")
    blob = backup.seal(backup.dump(r, ["change_log"]), "pw12345678Aa")
    backup.restore(r, blob, "pw12345678Aa", ["change_log"])
    assert r.change_verify()["ok"]
    r.log_change("u", "emp", e, e, "after", "a", "b")
    assert r.change_verify()["ok"]


# ================================================================== قراءة السجل حسب صلاحيات الحقول
def test_masker_hides_fields_hidden_by_field_levels():
    r = mk(); e = _emp(r, bank_name="البنك العربي", phone="0790")
    old = r.employee(e); r.update_employee(e, bank_name="بنك فلسطين", phone="0788")
    r.log_emp_edit(old, {"bank_name": "بنك فلسطين", "phone": "0788"}, "omar")
    rows = {x["field"]: x for x in _rows(r)}
    # عنده الرواتب والبيانات الحسّاسة، بس الحساب البنكي مخفي عنه والهاتف مقنّع
    r.fields = fieldperms.levels(_user(["employees", "employees.salary", "employees.sensitive", "audit"],
                                       json.dumps({"bank": fieldperms.HIDDEN, "phone": fieldperms.MASK})))
    m = changelog.masker(r, True, True)
    bank = rows[r.CHG_LABELS["bank_name"]]; ph = rows[r.CHG_LABELS["phone"]]
    assert m(bank, bank["new_val"]) == fieldperms.MASKED and m(ph, ph["old_val"]) == fieldperms.MASKED
    r.fields = None
    assert changelog.masker(r, True, True)(bank, bank["new_val"]) == "بنك فلسطين"


def test_masker_hides_loans_when_loans_field_hidden():
    r = mk(); e = _emp(r)
    r.add_loan(e, 300, 50, (datetime.now().replace(day=1) + timedelta(days=40)).strftime("%Y-%m"), by="k")
    row = _rows(r, entity="loan")[0]
    r.fields = {k: fieldperms.EDIT for k in fieldperms.KEYS}; r.fields["loans"] = fieldperms.HIDDEN
    assert changelog.masker(r, True, True)(row, row["new_val"]) == fieldperms.MASKED


# ================================================================== التقارير المجدولة على تيليجرام
def _tg(r):
    r.set_secret("tg_token", "123:abc"); r.set_setting("tg_chat", "-100")


def test_scheduled_payroll_pdf_respects_telegram_field_levels():
    from zkdesk import replayout
    r = mk(); _emp(r); _tg(r)
    fieldperms.set_channel(r, {"net_pay": fieldperms.HIDDEN, "base_salary": fieldperms.MASK, "bank": fieldperms.HIDDEN})
    got = {}

    def render(path, title, h, rows, w):
        got.update(h=list(h), rows=[list(x) for x in rows], w=w)
        open(path, "wb").write(b"%PDF-1.4")
    sent = []
    opener = lambda req: (sent.append(req), json.dumps({"ok": True}).encode())[1]
    replayout.send_pdf(r, "payroll", render, opener, mark=False)
    assert "الصافي" not in got["h"]
    i = got["h"].index("الأساسي")
    assert all(row[i] in (fieldperms.MASKED, "", 0, "0") for row in got["rows"] if row[1] != "الإجمالي")
    assert got["w"] is None or len(got["w"]) == len(got["h"])
    assert sent


def test_scheduled_pdf_caption_escapes_company_name():
    from zkdesk import replayout
    r = mk(); _emp(r); _tg(r); r.set_setting("company", "<b>x</b>&co")
    sent = []
    opener = lambda req: (sent.append(req), json.dumps({"ok": True}).encode())[1]
    replayout.send_pdf(r, "loans", lambda path, *a: open(path, "wb").write(b"%PDF"), opener, mark=False)
    body = sent[0].data.decode("utf-8", "replace")
    assert "<b>x</b>&co" not in body and "&lt;b&gt;x&lt;/b&gt;&amp;co" in body


# ================================================================== تعديل/حذف البصمة خارج نطاق الأقسام
def test_punch_edit_delete_outside_scope_refused():
    r = mk(); d1 = r.add_department("المبيعات"); d2 = r.add_department("المحاسبة")
    _emp(r, dept_id=d1); ps = _punches(r)
    r.scope = {d2}
    with pytest.raises(ValueError):
        r.edit_punch(ps[0]["id"], ps[0]["ts"][:11] + "08:00", 0, "نسي يبصم", "branch")
    with pytest.raises(ValueError):
        r.delete_punch(ps[1]["id"], "بصمة مكررة", "branch")
    r.scope = {d1}
    r.edit_punch(ps[0]["id"], ps[0]["ts"][:11] + "08:00", 0, "نسي يبصم", "branch")


def test_punch_delete_respects_denied_delete_action(monkeypatch):
    from zkdesk.gui import attsearch, changespage
    calls = []
    monkeypatch.setattr(changespage, "edit_punch", lambda *a, **k: calls.append(a) or True)
    fake = types.SimpleNamespace(need=lambda k: True, need_act=lambda a: a != "delete", _punch_row=lambda: (1, "x"),
                                 repo=None, username="u", reload=lambda: None)
    attsearch.AttendanceSearchPage._punch(fake, "delete")
    assert not calls
    attsearch.AttendanceSearchPage._punch(fake, "edit")
    assert calls


# ================================================================== الرئيسية: أدوات وأيقونات ولوحات الأدوار
def test_widget_permission_helper():
    from zkdesk import homewidgets
    assert homewidgets.permitted("clock", lambda s: False)
    assert not homewidgets.permitted("payroll_cost", lambda s: s != "payroll")
    assert homewidgets.permitted("payroll_cost", lambda s: True)
    assert not homewidgets.permitted("nope", lambda s: True)


def test_gallery_card_does_not_load_widget_without_permission(monkeypatch):
    from PySide6.QtWidgets import QApplication
    from zkdesk import homewidgets
    from zkdesk.gui import homeboard, pages
    pages.SYNC = True
    QApplication.instance() or QApplication([])
    loaded = []
    monkeypatch.setattr(homewidgets, "load", lambda repo, key, *a, **k: loaded.append(key) or {"value": "999"})
    host = types.SimpleNamespace(repo=object(), can_sec=lambda s: s != "payroll", can_approve=lambda s: False, homebody=None)
    c = homeboard.GalleryCard({"id": "w1", "wkey": "payroll_cost"}, host); c.resize(300, 200); c.show()
    c.refresh(True)
    assert not loaded and "999" not in c.big.text()
    c2 = homeboard.GalleryCard({"id": "w2", "wkey": "headcount"}, host); c2.resize(300, 200); c2.show()
    c2.refresh(True)
    assert loaded == ["headcount"]


def _win(**kw):
    from zkdesk.gui import app
    said = []
    ns = types.SimpleNamespace(said=said, calls=[], user={"role": "custom", "username": "u"}, granted=set(kw.get("granted", ())))
    ns.can = lambda k: perms.can(ns.granted, k)
    ns.SC_OPS_PERM = app.MainWindow.SC_OPS_PERM
    ns.can_sec = lambda k: kw.get("sec", lambda s: True)(k)
    for name in ("_pull_now", "_quick_action", "_home_open", "_daily_pdf", "_status_dialog", "lock_now", "open_home_editor"):
        setattr(ns, name, (lambda n: lambda *a: ns.calls.append(n))(name))
    return app, ns


def test_shortcut_pull_needs_device_operations(monkeypatch):
    from zkdesk.gui import pages
    app, w = _win(granted={"devices"})
    monkeypatch.setattr(pages, "say", lambda *a, **k: w.said.append(a))
    app.MainWindow.run_shortcut(w, {"action": "act:pull"})
    assert "_pull_now" not in w.calls and w.said
    app, w = _win(granted={"devices", "devices.ops"})
    app.MainWindow.run_shortcut(w, {"action": "act:pull"})
    assert "_pull_now" in w.calls


def test_shortcut_new_employee_needs_add_permission(monkeypatch):
    from zkdesk.gui import pages
    app, w = _win(granted={"employees"})
    monkeypatch.setattr(pages, "say", lambda *a, **k: w.said.append(a))
    app.MainWindow.run_shortcut(w, {"action": "act:new_emp"})
    assert "_quick_action" not in w.calls
    app, w = _win(granted={"employees", "employees.edit"})
    app.MainWindow.run_shortcut(w, {"action": "act:new_emp"})
    assert "_quick_action" in w.calls


def test_shortcut_loan_requests_need_loans_section(monkeypatch):
    from zkdesk.gui import pages
    app, w = _win(granted=set(), sec=lambda s: s != "loans")
    monkeypatch.setattr(pages, "say", lambda *a, **k: w.said.append(a))
    app.MainWindow.run_shortcut(w, {"action": "act:loan_req"})
    assert "_home_open" not in w.calls


def test_publish_and_unpublish_role_board_admin_only(monkeypatch):
    from zkdesk import homeboards
    from zkdesk.gui import pages
    app, w = _win()
    r = mk(); w.repo = r
    homeboards.set_role_board(r, "hr", {"id": "b1", "name": "لوحة", "kind": "grid", "widgets": [], "shortcuts": []})
    w.boards = {"boards": homeboards.role_boards(r, "hr")}
    w.refresh_boards = lambda **k: None
    monkeypatch.setattr(pages, "say", lambda *a, **k: w.said.append(a))
    app.MainWindow.unpublish_board(w, w.boards["boards"][0]["id"])
    assert homeboards.role_boards(r, "hr")                  # غير المدير ما بيلغي النشر
    app.MainWindow.publish_board(w, "b1")
    assert w.said


def test_save_duty_for_all_users_admin_only():
    from zkdesk import uiprefs
    r = mk()
    uid = r.add_user("u1", "u", "pw-123456Aa", "custom", "employees")
    me = {"id": uid, "role": "custom", "perms": "employees"}
    with pytest.raises(PermissionError):                     # «لكل المستخدمين» لمدير النظام بس — ولا شي بينحفظ
        uiprefs.save_duty(r, me, {"mode": "tiles"}, for_all=True)
    assert (json.loads(r.setting("ui_prefs_default", "") or "{}").get("duty") or {}).get("mode") != "tiles"
    uiprefs.save_duty(r, me, {"mode": "tiles"})
    assert uiprefs.load(r, me)["duty"]["mode"] == "tiles"   # لحاله بيقدر


# ================================================================== بطاقة الموظف (المداومون الآن)
def test_duty_card_respects_field_levels():
    from zkdesk import dutyinfo
    r = mk(); e = _emp(r, phone="0791234567")
    r.fields = {k: fieldperms.EDIT for k in fieldperms.KEYS}; r.fields["phone"] = fieldperms.HIDDEN; r.fields["loans"] = fieldperms.HIDDEN
    info = dutyinfo.employee_info(r, e, {}, can=lambda k: True)
    assert info["phone"] is None and info["loan_left"] is None
    r.fields["phone"] = fieldperms.MASK
    assert dutyinfo.employee_info(r, e, {}, can=lambda k: True)["phone"] == fieldperms.MASKED
    r.fields = None
    assert "4567" in dutyinfo.employee_info(r, e, {}, can=lambda k: True)["phone"]


# ================================================================== الأسرار
def test_device_password_never_written_to_change_log(monkeypatch):
    from zkdesk import zkdevice
    r = mk(); e = _emp(r)
    monkeypatch.setattr(zkdevice, "_set_device_password_impl", lambda *a, **k: {"ok": True, "uid": 1, "cleared": False})
    zkdevice.set_device_password(r, {"id": 1, "name": "البوابة"}, {"id": e}, "86421357")
    raw = json.dumps([dict(x) for x in r.db.q("SELECT * FROM change_log")] + [dict(x) for x in r.db.q("SELECT * FROM audit")], default=str)
    dec = json.dumps(_rows(r), default=str)
    assert "86421357" not in raw and "86421357" not in dec


def test_new_strings_translated():
    import ast, re
    from zkdesk import i18n
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    miss = []
    for f in ("zkdesk/changelog.py",):
        tree = ast.parse(open(os.path.join(root, f), encoding="utf-8").read())
        docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Module))
                and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and re.search("[؀-ۿ]", n.value):
                if i18n.T(n.value, "en") == n.value and not n.value.startswith(("تصدير ", "تراجع عن تعديل #")):
                    miss.append(n.value)
    for s in ("ليس لديك صلاحية لهذه الأداة.",):
        if i18n.T(s, "en") == s:
            miss.append(s)
    assert not miss, miss


def test_undo_cannot_move_employee_to_department_outside_scope():
    r = mk(); d1 = r.add_department("المبيعات"); d2 = r.add_department("المحاسبة")
    e = _emp(r, dept_id=d2)
    old = r.employee(e); r.update_employee(e, dept_id=d1); r.log_emp_edit(old, {"dept_id": d1}, "admin")
    row = _rows(r)[0]
    r.scope = {d1}
    with pytest.raises(ValueError):
        r.undo_change(row["id"], "branch")
    r.scope = None
    assert r.employee(e)["dept_id"] == d1
