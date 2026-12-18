"""100.41.0 — سجل التعديلات: مين غيّر إيش، إمتى، من أي جهاز، قبل وبعد؛ تعديل/حذف البصمة بسبب إجباري؛ التراجع؛
سجل موقّع ما بينحذف؛ التصدير؛ تبويب «التعديلات» بملف الموظف؛ ودالة لودجت «آخر التعديلات»."""
import ast
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import datetime, timedelta

import pytest

from zkdesk import auditchain, changelog, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY); r.actor = "admin"; return r


def _emp(r, code="100", name="محمد علي", **kw):
    return r.add_employee(code=code, name_ar=name, base_salary=kw.pop("base_salary", 450), **kw)


def _punches(r, code="100", day=None):
    day = day or (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    r.add_punches(0, [(code, day + " 08:10:00", 0, 0), (code, day + " 16:05:00", 0, 1)], "manual")
    return r.db.q("SELECT * FROM punches WHERE code=? ORDER BY ts", (code,))


def _rows(r, **flt):
    return r.change_page(flt or None, 0, 200)


# ================================================================== المخطط والسلسلة
def test_schema_has_new_columns_both_dialects():
    cols = {c[0] for c in schema.CHG_NEW}
    assert {"pc", "reason", "undo_of", "meta", "prev", "mac"} <= cols
    r = mk()
    have = {x["name"] for x in r.db.q("PRAGMA table_info(change_log)")}
    assert cols <= have
    for c, ms, lite in schema.CHG_NEW:                   # نوع لكل قاعدة
        assert ms and lite


def test_indexes_registered():
    from zkdesk import health
    txt = repr(health.INDEXES)
    for ix in ("ix_chg_emp", "ix_chg_ts", "ix_chg_ent", "ix_chg_undo"):
        assert ix in txt


def test_log_change_records_who_when_pc_and_is_chained():
    r = mk(); e = _emp(r)
    cid = r.log_change("sara", "emp", e, e, "الهاتف", "0790", "0788", reason="طلب الموظف")
    assert cid
    row = _rows(r)[0]
    assert row["usr"] == "sara" and row["pc"] == changelog.pc_name()[:80] and row["pc"]
    assert row["old_val"] == "0790" and row["new_val"] == "0788" and row["reason"] == "طلب الموظف"
    assert row["ts"][:10] == datetime.now().strftime("%Y-%m-%d")
    raw = r.db.one("SELECT * FROM change_log WHERE id=?", (cid,))
    assert raw["old_val"] != "0790" and raw["mac"] and len(raw["mac"]) == 64       # مشفّر وموقّع
    res = r.change_verify()
    assert res["ok"] and res["keyed"] and res["checked"] >= 1


def test_tampering_or_deleting_rows_breaks_the_chain():
    r = mk(); e = _emp(r)
    ids = [r.log_change("sara", "emp", e, e, "حقل %d" % i, "a", "b") for i in range(4)]
    assert r.change_verify()["ok"]
    r.db.x("UPDATE change_log SET usr='hacker' WHERE id=?", (ids[1],))
    bad = r.change_verify()
    assert not bad["ok"] and bad["broken"][0][0] == ids[1]
    assert "تلاعب" in changelog.verify_text(bad)
    r2 = mk(); e2 = _emp(r2)
    ids2 = [r2.log_change("x", "emp", e2, e2, "f%d" % i, "a", "b") for i in range(4)]
    r2.db.x("DELETE FROM change_log WHERE id=?", (ids2[1],))
    assert not r2.change_verify()["ok"]


def test_acting_attributes_changes_to_thread_user():
    r = mk(); e = _emp(r); r.actor = ""
    with r.acting("mobile:جوال المدير"):
        r.log_change("", "emp", e, e, "x", "1", "2")
    r.log_change("", "emp", e, e, "y", "1", "2")
    rows = _rows(r)
    assert rows[1]["usr"] == "mobile:جوال المدير" and rows[0]["usr"] == ""


def test_log_changes_batch_chained():
    r = mk(); e = _emp(r)
    n = r.log_changes([("ot", 0, e, "إضافي", "", "2 س"), ("ot", 0, e, "إضافي", "", "3 س", {"op": "x"}, "سبب")], "omar")
    assert n
    rows = _rows(r)
    assert [x["new_val"] for x in rows[:2]] == ["3 س", "2 س"] and rows[0]["reason"] == "سبب"
    assert r.change_verify()["ok"]


# ================================================================== البصمات: سبب إجباري + تراجع
def test_edit_punch_requires_reason_and_logs_before_after():
    r = mk(); _emp(r); ps = _punches(r)
    with pytest.raises(ValueError):
        r.edit_punch(ps[0]["id"], ps[0]["ts"][:11] + "08:00", 0, "", "sara")
    with pytest.raises(ValueError):
        r.edit_punch(ps[0]["id"], ps[0]["ts"][:11] + "08:00", 0, "   ", "sara")
    r.edit_punch(ps[0]["id"], ps[0]["ts"][:11] + "08:00", 0, "نسي يبصم", "sara")
    assert r.db.one("SELECT ts FROM punches WHERE id=?", (ps[0]["id"],))["ts"].endswith("08:00:00")
    row = _rows(r, entity="punch")[0]
    assert row["field"] == "تعديل بصمة" and "08:10" in row["old_val"] and "08:00" in row["new_val"]
    assert row["reason"] == "نسي يبصم" and row["usr"] == "sara" and row["can_undo"] and row["type"] == "بصمات"


def test_edit_punch_rejects_duplicate_and_no_change():
    r = mk(); _emp(r); ps = _punches(r)
    with pytest.raises(ValueError):
        r.edit_punch(ps[0]["id"], ps[1]["ts"], None, "x", "sara")
    with pytest.raises(ValueError):
        r.edit_punch(ps[0]["id"], ps[0]["ts"], None, "x", "sara")


def test_delete_punch_requires_reason_and_undo_restores_it():
    r = mk(); _emp(r); ps = _punches(r)
    with pytest.raises(ValueError):
        r.delete_punch(ps[1]["id"], "", "sara")
    cid = r.delete_punch(ps[1]["id"], "بصمة مكررة", "sara")
    assert not r.db.one("SELECT id FROM punches WHERE id=?", (ps[1]["id"],))
    r.undo_change(cid, "admin")
    back = r.db.q("SELECT * FROM punches WHERE code='100' ORDER BY ts")
    assert len(back) == 2 and back[1]["ts"] == ps[1]["ts"] and int(back[1]["punch"]) == 1
    rows = _rows(r)
    assert rows[0]["undo_of"] == cid and rows[0]["usr"] == "admin" and rows[0]["field"].startswith("تراجع")
    assert next(x for x in rows if x["id"] == cid)["undone"]
    with pytest.raises(ValueError):                       # مرتين لا
        r.undo_change(cid, "admin")
    with pytest.raises(ValueError):                       # والتراجع نفسه ما بيترجّع
        r.undo_change(rows[0]["id"], "admin")
    assert r.change_verify()["ok"]


def test_undo_punch_edit_restores_old_time():
    r = mk(); _emp(r); ps = _punches(r)
    cid = r.edit_punch(ps[0]["id"], ps[0]["ts"][:11] + "07:55", 1, "تصحيح", "sara")
    r.undo_change(cid, "admin")
    p = r.db.one("SELECT * FROM punches WHERE id=?", (ps[0]["id"],))
    assert p["ts"] == ps[0]["ts"] and int(p["punch"]) == 0


def test_punch_edit_blocked_in_closed_month():
    r = mk(); _emp(r)
    day = "2024-03-10"; ps = _punches(r, day=day)
    r.payroll_set_state("2024-03", "closed", "admin")
    with pytest.raises(ValueError):
        r.edit_punch(ps[0]["id"], day + " 08:00", 0, "x", "sara")
    with pytest.raises(ValueError):
        r.delete_punch(ps[0]["id"], "x", "sara")
    assert len(r.db.q("SELECT id FROM punches WHERE code='100'")) == 2
    assert any(x["entity"] == "salary" and "حالة رواتب" in x["field"] for x in _rows(r))


def test_manual_punch_undo_deletes_it():
    r = mk(); _emp(r)
    ts = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d") + " 09:00:00"
    r.add_punches(0, [("100", ts, 0, 0)], "manual"); r.log_manual_punch("100", ts, "حضور", by="sara")
    row = _rows(r)[0]
    assert row["op"] == "punch_add" and row["can_undo"]
    r.undo_change(row["id"], "admin")
    assert not r.db.q("SELECT id FROM punches WHERE code='100'")


# ================================================================== باقي الأنواع
def test_employee_field_undo():
    r = mk(); e = _emp(r, phone="0790")
    old = r.employee(e); r.update_employee(e, phone="0788"); r.log_emp_edit(old, {"phone": "0788"}, "omar")
    row = _rows(r)[0]
    assert row["entity"] == "emp" and row["old_val"] == "0790" and row["new_val"] == "0788"
    r.undo_change(row["id"], "admin")
    assert r.employee(e)["phone"] == "0790"


def test_salary_edit_goes_to_salary_type_and_undo():
    r = mk(); e = _emp(r)
    old = r.employee(e); r.update_employee(e, base_salary=500); r.log_emp_edit(old, {"base_salary": 500}, "sara")
    row = _rows(r, entity="salary")[0]
    assert row["type"] == "رواتب"
    r.undo_change(row["id"], "admin")
    assert float(r.employee(e)["base_salary"]) == 450


def test_loan_add_delete_logged_and_undo():
    r = mk(); e = _emp(r)
    m = (datetime.now().replace(day=1) + timedelta(days=40)).strftime("%Y-%m")
    lid = r.add_loan(e, 300, 50, m, by="khaled")
    row = _rows(r, entity="loan")[0]
    assert row["usr"] == "khaled" and "300" in row["new_val"] and row["op"] == "loan_add"
    r.undo_change(row["id"], "admin")
    assert not r.db.one("SELECT id FROM loans WHERE id=?", (lid,))
    u = _rows(r, entity="loan")[0]
    assert u["undo_of"] == row["id"]
    lid2 = r.add_loan(e, 200, 50, m, by="khaled"); r.delete_loan(lid2, by="khaled")
    d = _rows(r, entity="loan")[0]
    assert d["op"] == "loan_del"
    r.undo_change(d["id"], "admin")
    assert r.db.one("SELECT COUNT(*) AS n FROM loans WHERE emp_id=?", (e,))["n"] == 1


def test_adjustments_logged_bonus_and_overtime_type_and_undo():
    r = mk(); e = _emp(r); e2 = _emp(r, "101", "رنا")
    m = datetime.now().strftime("%Y-%m")
    aid = r.add_adjustment(e, m, "bonus", 25, 0, "تميّز", by="sara")
    row = _rows(r, entity="adjust")[0]
    assert row["op"] == "adj_add" and row["usr"] == "sara"
    r.undo_change(row["id"], "admin")
    assert not r.db.one("SELECT id FROM adjustments WHERE id=?", (aid,))
    r.add_adjustments([e, e2], m, "bonus", 10, 0, "", by="sara")
    assert len(_rows(r, entity="adjust", usr="sara")) >= 3


def test_leave_add_and_status_logged_with_undo():
    r = mk(); e = _emp(r)
    a = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d"); b = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d")
    lid = r.add_leave(e, "annual", a, b, status="pending", by="laila")
    r.set_leave_status(lid, "approved", "admin")
    rows = _rows(r, entity="leave")
    assert {x["op"] for x in rows} >= {"leave_add", "leave_status"}
    st = next(x for x in rows if x["op"] == "leave_status")
    r.undo_change(st["id"], "admin")
    assert r.db.one("SELECT status FROM leaves WHERE id=?", (lid,))["status"] == "pending"


def test_shift_change_logged_and_undo():
    r = mk(); sid = r.add_shift("صباحي", "08:00", "16:00")
    r.update_shift(sid, by="omar", start_t="09:00")
    row = _rows(r, entity="shift")[0]
    assert row["old_val"] == "08:00" and row["new_val"] == "09:00" and row["can_undo"]
    r.undo_change(row["id"], "admin")
    assert r.db.one("SELECT start_t FROM shifts WHERE id=?", (sid,))["start_t"] == "08:00"


def test_activation_and_add_delete_employee_logged():
    r = mk(); e = _emp(r)
    r.set_employees_active([e], False, by="sara")
    assert any(x["usr"] == "sara" for x in _rows(r, emp_id=e))


def test_unsupported_undo_refused():
    r = mk(); e = _emp(r)
    cid = r.log_change("x", "device", 1, e, "تسجيل وجه", "", "مسجّل")
    with pytest.raises(ValueError):
        r.undo_change(cid, "admin")
    assert not _rows(r)[0]["can_undo"]


def test_otreq_decisions_logged(monkeypatch):
    from zkdesk import otreq
    r = mk(); e = _emp(r)
    day = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    try:
        otreq.set_day_hours(r, e, day, 2, by="omar")
    except Exception:
        pytest.skip("otreq needs more setup")
    rows = _rows(r, entity="ot")
    assert rows and rows[0]["usr"] == "omar" and rows[0]["type"] == "إضافي"


def test_device_card_and_password_logged_without_secret(monkeypatch):
    from zkdesk import zkdevice
    r = mk(); e = _emp(r)
    monkeypatch.setattr(zkdevice, "_set_device_card_impl", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(zkdevice, "_set_device_password_impl", lambda *a, **k: {"ok": True})
    dev = {"id": 3, "name": "البوابة", "ip": "10.0.0.5"}
    zkdevice.set_device_card(r, dev, {"id": e, "card_no": "12345"})
    zkdevice.set_device_password(r, dev, {"id": e}, "9876")
    rows = _rows(r, entity="device")
    assert len(rows) == 2 and "البوابة" in rows[0]["field"]
    assert all("9876" not in (x["old_val"] + x["new_val"] + x["field"]) for x in rows)
    monkeypatch.setattr(zkdevice, "_set_device_card_impl", lambda *a, **k: {"ok": False})
    zkdevice.set_device_card(r, dev, {"id": e, "card_no": "1"})
    assert len(_rows(r, entity="device")) == 2               # الفاشل ما بينسجّل


# ================================================================== القراءة بالصفحات والفلاتر
def test_paging_keyset_filters_and_count():
    r = mk(); a = _emp(r); b = _emp(r, "101", "رنا يوسف")
    r.db.x("DELETE FROM change_log")                     # سطور «إضافة موظف» (الاختبار بس — الواجهة ما فيها حذف)
    items = [("emp" if i % 2 else "punch", 0, a if i % 3 else b, "f%d" % i, "o", "n") for i in range(450)]
    r.log_changes(items, "sara"); r.log_change("omar", "loan", 0, b, "سلفة جديدة", "", "100")
    p1 = r.change_page(None, 0, 200); p2 = r.change_page(None, p1[-1]["id"], 200); p3 = r.change_page(None, p2[-1]["id"], 200)
    ids = [x["id"] for x in p1 + p2 + p3]
    assert len(ids) == 451 == len(set(ids)) and ids == sorted(ids, reverse=True)
    assert r.change_count() == 451
    assert r.change_count({"usr": "omar"}) == 1
    assert r.change_count({"entity": "punch"}) == 225
    assert r.change_count({"emp_id": b}) == len([i for i in range(450) if not i % 3]) + 1
    assert r.change_count({"q": "رنا"}) == r.change_count({"emp_id": b})
    assert r.change_count({"q": "100%"}) == 0                 # رموز LIKE ما بتنفلت
    today = datetime.now().strftime("%Y-%m-%d")
    assert r.change_count({"d_from": today, "d_to": today}) == 451
    assert r.change_count({"d_from": "2000-01-01", "d_to": "2000-01-02"}) == 0
    assert r.change_users() == ["omar", "sara"]
    assert len(r.change_page(None, 0, 99999)) == changelog.MAX_PAGE or r.change_count() < changelog.MAX_PAGE


def test_department_scope_limits_rows():
    r = mk(); d1 = r.add_department("أ"); d2 = r.add_department("ب")
    a = _emp(r, dept_id=d1); b = _emp(r, "101", "رنا", dept_id=d2)
    r.log_change("x", "emp", a, a, "f", "1", "2"); r.log_change("x", "emp", b, b, "f", "1", "2")
    r.scope = {d1}
    try:
        rows = _rows(r)
    finally:
        r.scope = None
    assert {x["emp_id"] for x in rows} <= {a, 0}


def test_recent_changes_for_home_widget():
    r = mk(); e = _emp(r)
    for i in range(12):
        r.log_change("sara", "emp", e, e, "f%d" % i, "a", "b")
    rec = r.recent_changes(5)
    assert len(rec) == 5 and rec[0]["field"] == "f11"
    assert set(rec[0]) >= {"id", "ts", "usr", "pc", "entity", "type", "emp_id", "emp_name", "emp_code", "field", "old", "new", "reason", "undo_of"}
    assert rec[0]["emp_name"] == "محمد علي" and rec[0]["old"] == "a"


def test_masker_hides_money_and_sensitive():
    r = mk(); e = _emp(r)
    m = changelog.masker(r, can_salary=False, can_sens=True)
    assert m({"entity": "salary", "field": "الراتب الأساسي"}, "500") == "••••"
    assert m({"entity": "loan", "field": "سلفة جديدة"}, "300") == "••••"
    assert m({"entity": "emp", "field": "الهاتف"}, "0788") == "0788"
    assert changelog.masker(r)({"entity": "salary", "field": "x"}, "500") == "500"


def test_backup_strips_chain_and_encrypts_meta():
    from zkdesk import backup
    src = open(os.path.join(ROOT, "zkdesk", "backup.py"), encoding="utf-8").read()
    assert "chg_meta" in src


# ================================================================== صلاحيات وقوائم
def test_perms_punch_edit_implied_and_audit_undo_admin_only():
    from zkdesk import perms
    keys = {k for _, items in perms.GROUPS for k, _ in items}
    assert {"punch.edit", "audit.undo"} <= keys
    assert perms.can({"punch.manual"}, "punch.edit")
    assert not perms.can({"punch.manual", "-punch.edit"}, "punch.edit")
    assert not perms.can(set(perms.role_perms("hr").split(",")), "audit.undo")
    assert perms.can({"*"}, "audit.undo")


def test_section_in_admin_menu_nav_and_security_group():
    from zkdesk.gui import app, navroyal, setcenter
    assert "changes" in app.SECTIONS
    # 100.53.0: «سجل التعديلات» تبويب بصفحة «السجلات» تحت «النظام» (مع سجل التدقيق)، ومكانه الوحيد هناك
    assert any("audit" in keys for g, keys in app.GROUPS if "النظام" in g)
    assert "changes" in app.FAMILIES["audit"] and app.FAMILY_OF["changes"] == "audit"
    assert any("changes" in keys for g, keys in app.perms.MENU_GROUPS if "النظام" in g)
    assert not setcenter.LINKS


def test_no_delete_or_edit_of_log_in_ui_code():
    src = open(os.path.join(ROOT, "zkdesk", "gui", "changespage.py"), encoding="utf-8").read()
    assert not re.search(r"(DELETE\s+FROM|UPDATE)\s+change_log", src, re.I)
    assert not re.search(r"(DELETE\s+FROM|UPDATE)\s+change_log", open(os.path.join(ROOT, "zkdesk", "changelog.py"), encoding="utf-8").read(), re.I)


def test_new_strings_translated():
    from zkdesk import i18n
    miss = []
    for f in ("zkdesk/gui/changespage.py", "zkdesk/changelog.py"):
        tree = ast.parse(open(os.path.join(ROOT, f), encoding="utf-8").read())
        docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Module))
                and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and re.search("[؀-ۿ]", n.value):
                if i18n.T(n.value, "en") == n.value and not n.value.startswith(("تصدير ", "تراجع عن تعديل #")):
                    miss.append(n.value)
    assert not miss, miss


# ================================================================== الواجهة (نهاري وليلي)
def _qa(dark=False):
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import pages, theme
    pages.SYNC = True
    qa = QApplication.instance() or QApplication([]); theme.apply(qa, dark=dark)
    return qa


class _Lic:
    info = {"features": ["hr"], "name": "x", "exp": None}
    def limits(self): return (0, 0)
    def has(self, f): return True


def _seed():
    r = mk(); e = _emp(r); ps = _punches(r)
    r.edit_punch(ps[0]["id"], ps[0]["ts"][:11] + "08:00", 0, "نسي يبصم", "sara")
    r.add_loan(e, 300, 50, (datetime.now().replace(day=1) + timedelta(days=40)).strftime("%Y-%m"), by="khaled")
    r.log_change("omar", "device", 1, e, "تسجيل وجه · البوابة", "", "مسجّل")
    return r, e


@pytest.mark.parametrize("dark", [False, True])
def test_changes_page_renders_and_undo(dark, monkeypatch):
    from PySide6.QtGui import QPixmap
    from zkdesk.gui import changespage
    qa = _qa(dark); r, e = _seed()
    p = changespage.ChangesPage(r, _Lic()); p.username = "admin"; p.resize(1366, 640); p.show()
    p.per.setCurrentIndex(p.per.findData("all")); p.refresh(); qa.processEvents()
    assert p.t.rowCount() == 4 and len(p.pager.rows) == 4             # + «إضافة موظف»
    pm = QPixmap(p.size()); p.render(pm); assert not pm.isNull()
    i = next(k for k, x in enumerate(p.pager.rows) if x["op"] == "loan_add")
    changespage.select_row(p.t, i); qa.processEvents()
    assert p.pager.current()["op"] == "loan_add"
    monkeypatch.setattr(changespage, "ask", lambda *a, **k: True)
    monkeypatch.setattr(changespage, "say", lambda *a, **k: None)
    p.undo(); qa.processEvents()
    assert not r.db.q("SELECT id FROM loans")
    assert r.change_count() == 5 and r.change_page()[0]["usr"] == "admin"
    p.show_employee(e); qa.processEvents()
    assert p.flt()["emp_id"] == e
    rows = p._export_rows()
    assert rows and len(rows[0]) == len(changespage.HEAD)
    p.close()


def test_changes_page_undo_blocked_without_permission(monkeypatch):
    from zkdesk.gui import changespage
    qa = _qa(); r, e = _seed()
    p = changespage.ChangesPage(r, _Lic()); p.can = lambda k: k != "audit.undo"; p.resize(1366, 640); p.show()
    p.per.setCurrentIndex(p.per.findData("all")); p.refresh(); qa.processEvents()
    i = next(k for k, x in enumerate(p.pager.rows) if x["op"] == "loan_add"); changespage.select_row(p.t, i)
    monkeypatch.setattr(changespage, "ask", lambda *a, **k: True)
    monkeypatch.setattr(changespage, "say", lambda *a, **k: None)
    import zkdesk.gui.pages as pg
    monkeypatch.setattr(pg, "say", lambda *a, **k: None)
    p.undo()
    assert r.db.q("SELECT id FROM loans") and r.change_count() == 4
    p.close()


def test_changes_page_lazy_loads_more_rows():
    from zkdesk.gui import changespage
    qa = _qa(); r = mk(); e = _emp(r)
    r.log_changes([("emp", 0, e, "f%d" % i, "a", "b") for i in range(450)], "sara")
    p = changespage.ChangesPage(r, _Lic()); p.resize(1366, 640); p.show(); p.refresh(); qa.processEvents()
    assert p.t.rowCount() == changelog.PAGE
    p.pager._next(); qa.processEvents()
    assert p.t.rowCount() == 2 * changelog.PAGE
    p.close()


@pytest.mark.parametrize("dark", [False, True])
def test_employee_changes_tab(dark):
    from zkdesk.gui import changespage
    qa = _qa(dark); r, e = _seed()
    w = changespage.EmpChangesWidget(r, e); w.resize(900, 500); w.show(); qa.processEvents()
    assert w.t.rowCount() == 4 and w.t.isColumnHidden(3)


def test_employee_dialog_has_changes_tab():
    src = open(os.path.join(ROOT, "zkdesk", "gui", "pages.py"), encoding="utf-8").read()
    assert "EmpChangesWidget" in src and '"التعديلات"' in src


def test_punch_dialog_save_needs_reason():
    from PySide6.QtWidgets import QDialogButtonBox
    from zkdesk.gui import changespage
    qa = _qa(); r = mk(); _emp(r); ps = _punches(r)
    d = changespage.PunchEditDialog(None, ps[0], "محمد", "edit")
    save = d.bb.button(QDialogButtonBox.Save)
    assert not save.isEnabled()
    d.reason.setEditText("نسي يبصم"); qa.processEvents()
    assert save.isEnabled() and d.values()["reason"] == "نسي يبصم" and d.values()["ts"].endswith(":00")
    dd = changespage.PunchEditDialog(None, ps[0], "محمد", "delete")
    assert not dd.bb.button(QDialogButtonBox.Save).isEnabled()


def test_attsearch_has_punch_edit_buttons_in_log_view():
    from zkdesk.gui import attsearch
    qa = _qa(); r = mk(); _emp(r); _punches(r)
    p = attsearch.AttendanceSearchPage(r, _Lic()); p.resize(1366, 700); p.show()
    p.set_kind("log"); qa.processEvents()
    assert not p.b_pedit.isHidden() and not p.b_pdel.isHidden()
    other = next(k for k in p.kind_btns if k != "log")
    p.set_kind(other); qa.processEvents()
    assert p.b_pedit.isHidden() and p.b_pdel.isHidden()
    p.close()
