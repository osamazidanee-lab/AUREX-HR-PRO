"""100.41.0 — الأداء: ميزات 100.41.0 على قاعدة كبيرة وشبكة بطيئة.
- كتابات سجل التعديلات بالعمليات الجماعية بدفعات: عدد الرحلات للقاعدة ثابت مهما كبر عدد الموظفين (اعتماد الإضافي،
  المكافآت، الجدول الذكي، استيراد Excel، بدل الغلاء، حفظ ملف الموظف).
- الاستيراد والتصدير الكبير والتراجع بالخلفية.
الحدود الزمنية واسعة عمداً (جهاز Windows بطيء) — الهدف كشف الرجوع لـ N+1 أو تجميد الواجهة، مش قياس دقيق."""
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import date, timedelta

import pytest

from zkdesk import otreq, roster, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY); r.actor = "admin"; return r


def _count(r):
    """عدّاد رحلات القاعدة (كل أمر SQL = رحلة على SQL Server)، داخل وبرّا المعاملات. كل دفعة لسجل التعديلات فيها كمان
    ~4 رحلات ثابتة (آخر سطر بالسلسلة + المرساة الموقّعة) — المهم إن العدد ما بيكبر مع عدد الصفوف."""
    n = [0]
    db = r.db
    for name in ("_q", "_x", "_many", "_insert"):
        f = getattr(db, name)
        setattr(db, name, (lambda f: lambda *a, **k: n.__setitem__(0, n[0] + 1) or f(*a, **k))(f))
    for name in ("raw_x", "raw_many"):
        f = getattr(r, name)
        setattr(r, name, (lambda f: lambda *a, **k: n.__setitem__(0, n[0] + 1) or f(*a, **k))(f))
    return n


def _people(r, n, start=1):
    rows = [{"code": str(i), "name_ar": "موظف %d" % i, "base_salary": 500 + i} for i in range(start, start + n)]
    out, failed = r.add_employees(rows)
    assert not failed
    return [out[x["code"]] for x in rows]


def _chg(r):
    return r.db.one("SELECT COUNT(*) AS n FROM change_log")["n"]


# ================================================================== اعتماد الإضافي الجماعي
def _ot_items(r, n):
    ids = _people(r, n)
    otreq.set_enabled(r, True, today=date(2026, 11, 1))
    half = n // 2
    r.db.many("INSERT INTO ot_requests(emp_id, day, hours, note, status, src, created) VALUES(?,?,?,?,?,?,?)",
              [(e, "2026-11-03", 1.5, "", "pending", "mobile", "2026-11-03 18:00") for e in ids[:half]])
    rid = {x["emp_id"]: x["id"] for x in r.db.q("SELECT id, emp_id FROM ot_requests")}
    items = [{"status": "pending", "rid": rid[e], "emp_id": e, "day": "2026-11-03", "asked": 1.5, "worked": 2, "name": "م", "code": str(e)}
             for e in ids[:half]]
    items += [{"status": "none", "emp_id": e, "day": "2026-11-04", "worked": 2, "name": "م", "code": str(e)} for e in ids[half:]]
    return items


def _ot_trips(n):
    r = mk(); items = _ot_items(r, n); before = _chg(r)
    c = _count(r); t = time.perf_counter()
    done, errs = otreq.bulk(r, items, True, "admin")
    dt = time.perf_counter() - t
    assert done == n and not errs
    assert r.db.one("SELECT COUNT(*) AS n FROM ot_requests WHERE status='approved'")["n"] == n
    assert _chg(r) - before == n                                            # سطر لكل يوم، بكتابة وحدة
    return c[0], dt


def test_bulk_ot_approve_constant_round_trips():
    small, _ = _ot_trips(20)
    big, dt = _ot_trips(300)
    assert big == small and big <= 16, (small, big)                       # كانت 306 رحلة لـ 300 يوم
    assert dt < 5


def test_bulk_ot_skips_already_decided_and_duplicates():
    r = mk(); items = _ot_items(r, 6)
    first = items[0]["rid"]
    r.db.x("UPDATE ot_requests SET status='rejected' WHERE id=?", (first,))   # انحسم من جهاز تاني
    done, errs = otreq.bulk(r, items + [dict(items[1])], True, "admin")
    assert done == 5 and not errs
    assert r.db.one("SELECT status FROM ot_requests WHERE id=?", (first,))["status"] == "rejected"
    r.payroll_set_state("2026-11", "closed", "admin")
    done, errs = otreq.bulk(r, items, True, "admin")
    assert done == 0 and len(errs) == len(items)


# ================================================================== المكافآت والجدول الذكي
def _bonus_trips(n):
    r = mk(); ids = _people(r, n); before = _chg(r); c = _count(r)
    r.add_adjustments(ids, "2026-12", "bonus", 10, 0, "مكافأة", by="admin")
    assert _chg(r) - before == n
    return c[0]


def test_bulk_bonuses_constant_round_trips():
    assert _bonus_trips(300) == _bonus_trips(20) <= 10


def _roster_trips(n):
    r = mk(); sid = r.add_shift("صباحية"); ids = _people(r, n)
    r.update_employees([(e, {"shift_id": sid}) for e in ids])
    plan = roster.generate(r, date.today() + timedelta(days=7), None, 1)
    c = _count(r)
    cells = roster.apply(r, plan)
    assert cells >= n
    return c[0]


def test_smart_roster_apply_constant_round_trips():
    assert _roster_trips(300) == _roster_trips(20) <= 10


# ================================================================== استيراد Excel (طبقة المستودع)
def test_add_employees_same_rules_as_add_employee():
    r = mk()
    r.add_employee(code="5", name_ar="قديم")                              # رقم البصمة 1، ورقم الموظف 5 محجوز للجهاز
    r.add_employee(code="7", name_ar="محذوف"); r.delete_employee(r.db.one("SELECT id FROM employees WHERE code='7'")["id"])
    assert "7" in r.deleted_codes()
    rows = [{"code": " 10 ", "name_ar": "أ"}, {"code": "10", "name_ar": "مكرر"}, {"code": "5", "name_ar": "مستخدم"},
            {"code": "", "name_ar": "بلا رقم"}, {"code": "7", "name_ar": "رجع"}, {"code": "x1", "name_ar": "ب", "device_uid": 40}]
    out, failed = r.add_employees(rows, "sara")
    assert set(out) == {"10", "7", "x1"}
    assert sorted(c for c, _e in failed) == ["", "10", "5"]
    uids = {e["code"]: e["device_uid"] for e in r.employees(active_only=False)}
    assert uids["x1"] == 40 and len(set(uids.values())) == len(uids)
    # نفس التسلسل اللي كان بيطلع من add_employee صف صف
    ref = mk(); ref.add_employee(code="5", name_ar="قديم"); ref.add_employee(code="7", name_ar="محذوف")
    ref.delete_employee(ref.db.one("SELECT id FROM employees WHERE code='7'")["id"])
    ref.add_employee(code="x1", name_ar="ب", device_uid=40)
    for code in ("10", "7"):
        ref.add_employee(code=code, name_ar="ب")
    assert {k: v for k, v in uids.items() if k != "x1"} == {e["code"]: e["device_uid"] for e in ref.employees(active_only=False) if e["code"] != "x1"}
    assert "7" not in r.deleted_codes()                                     # رجع يُسحب من الجهاز
    rows = [x for x in r.change_page({"entity": "emp"}, 0, 50) if x["field"] == "إضافة موظف"]
    assert len(rows) >= 3 and {x["usr"] for x in rows if x["emp_id"] in out.values()} == {"sara"}


def test_update_employees_batch_and_bad_row_fallback():
    r = mk(); ids = _people(r, 30)
    c = _count(r)
    bad = r.update_employees([(e, {"job_title": "محاسب", "base_salary": 900}) for e in ids] + [(ids[0], {"name_ar": "جديد"})])
    assert not bad and c[0] <= 3
    assert {e["job_title"] for e in r.employees()} == {"محاسب"} and r.employee(ids[0])["name_ar"] == "جديد"
    r.db.x("CREATE TRIGGER no_x BEFORE UPDATE ON employees WHEN NEW.job_title='ممنوع' BEGIN SELECT RAISE(ABORT, 'لا'); END")
    bad = r.update_employees([(ids[1], {"job_title": "ممنوع"}), (ids[2], {"job_title": "مدير"})])
    assert [e for e, _x in bad] == [ids[1]] and r.employee(ids[2])["job_title"] == "مدير"


def _import_trips(n):
    r = mk(); old = _people(r, n)
    emps = {e["id"]: e for e in r.employees(active_only=False)}
    before = _chg(r); c = _count(r)
    pairs = [(emps[e], {"job_title": "فني", "base_salary": 99999}) for e in old]
    assert not r.update_employees([(e["id"], d) for e, d in pairs])
    nf = r.log_emp_edits(pairs, "admin", "استيراد Excel")
    added, failed = r.add_employees([{"code": "N%d" % i, "name_ar": "جديد %d" % i} for i in range(n)], "admin")
    assert nf == 2 * n and len(added) == n and not failed
    assert _chg(r) - before == 3 * n
    return c[0]


def test_excel_import_repo_paths_constant_round_trips():
    small, big = _import_trips(20), _import_trips(1000)
    assert big <= small + 12 and big <= 30, (small, big)                  # كانت ~7000 رحلة لـ 1000 موظف


# ================================================================== ملف الموظف وبدل الغلاء والإعدادات
def test_log_emp_edit_single_change_log_write():
    r = mk(); d1 = r.add_department("المحاسبة"); d2 = r.add_department("المبيعات"); e = _people(r, 1)[0]
    old = r.employee(e)
    c = _count(r)
    n = r.log_emp_edit(old, {"name_ar": "س", "job_title": "ج", "phone": "0599", "dept_id": d2, "base_salary": 999}, "sara")
    assert n == 5 and c[0] <= 10                                            # كانت رحلتين لكل حقل + قراءة الأقسام لكل حقل
    rows = r.change_page({"emp_id": e}, 0, 20)
    assert {x["usr"] for x in rows if x["op"] != "emp_add"} >= {"sara"}
    assert any(x["new_val"] == "المبيعات" for x in rows)
    assert d1


def test_log_emp_edits_batch_one_write_and_one_audit():
    r = mk(); ids = _people(r, 50); emps = {e["id"]: e for e in r.employees()}
    c = _count(r)
    n = r.log_emp_edits([(emps[e], {"allowances": 25}) for e in ids] + [(emps[ids[0]], {})], "admin", "بدل غلاء معيشة")
    assert n == 50 and c[0] <= 10                                            # قراءة + إدخال دفعة + تدقيق


def test_set_settings_batch():
    r = mk(); r.set_setting("late_round", "5")
    c = _count(r)
    r.set_settings({"late_round": "15", "late_mode": "minute", "fin_x": 3})
    assert c[0] <= 3
    assert (r.setting("late_round"), r.setting("late_mode"), r.setting("fin_x")) == ("15", "minute", "3")
    fresh = Repo(r.db, KEY)
    assert fresh.setting("late_round") == "15"
    r.set_settings({})


# ================================================================== الواجهة: بالخلفية وبلا تجميد
def _qa():
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import pages
    pages.SYNC = True
    return QApplication.instance() or QApplication([])


class _Lic:
    info = {"features": ["hr"], "name": "x", "exp": None}
    def limits(self): return (0, 0)
    def has(self, f): return True


def test_excel_import_page_runs_in_background_and_batches(tmp_path, monkeypatch):
    qa = _qa()
    from zkdesk import export
    from zkdesk.gui import emppage, pages
    r = mk(); r.add_department("المحاسبة"); _people(r, 200)
    p = emppage.EmployeesPage(r, None); p.username = "admin"
    full = str(tmp_path / "full.xlsx")
    monkeypatch.setattr(pages.QFileDialog, "getSaveFileName", lambda *a, **k: (full, "Excel (*.xlsx)"))
    monkeypatch.setattr(pages, "say", lambda *a, **k: None)
    p.on_export_full(); qa.processEvents()
    hs, rows = export.from_xlsx(full)
    ic, iname = hs.index("رقم الموظف"), hs.index(next(h for h in hs if "الاسم" in h))
    rows = [list(x) for x in rows]
    for x in rows:
        x[iname] = str(x[iname]) + " م"
    rows += [[("N%d" % i) if j == ic else (("جديد %d" % i) if j == iname else "") for j in range(len(hs))] for i in range(800)]
    src = str(tmp_path / "in.xlsx"); export.to_xlsx(src, hs, rows)
    msgs = []
    monkeypatch.setattr(emppage.QFileDialog, "getOpenFileName", lambda *a, **k: (src, "Excel (*.xlsx)"))
    monkeypatch.setattr(emppage, "say", lambda *a, **k: msgs.append(a[1]), raising=False)
    bg = []
    real = emppage.run_bg
    monkeypatch.setattr(emppage, "run_bg", lambda o, fn, cb: (bg.append(fn), real(o, fn, cb))[1])
    c = _count(r); before = _chg(r)
    p.on_import_xlsx(); qa.processEvents()
    assert bg, "الاستيراد لازم يكون بالخلفية"
    assert msgs and "إضافة 800" in msgs[-1] and "تحديث 200" in msgs[-1], msgs
    assert len(r.employees(active_only=False)) == 1000
    assert all(e["name_ar"].endswith(" م") for e in r.employees(active_only=False) if not e["code"].startswith("N"))
    assert _chg(r) - before >= 1000
    assert c[0] < 120, c[0]                                                 # كانت ~7000 رحلة
    assert not p._importing


def test_changes_export_in_background(tmp_path, monkeypatch):
    qa = _qa()
    from zkdesk import export
    from zkdesk.gui import changespage, pages
    r = mk(); e = _people(r, 1)[0]
    r.log_changes([("emp", 0, e, "f%d" % i, "a", "b") for i in range(3000)], "sara")
    p = changespage.ChangesPage(r, _Lic()); p.username = "admin"; p.resize(1366, 640); p.show()
    p.per.setCurrentIndex(p.per.findData("all")); p.refresh(); qa.processEvents()
    out = str(tmp_path / "chg.xlsx")
    monkeypatch.setattr(pages.QFileDialog, "getSaveFileName", lambda *a, **k: (out, "Excel (*.xlsx)"))
    monkeypatch.setattr(pages, "report_layout", lambda _p, _t, h, rows, _n: (h, rows, None))
    said = []
    monkeypatch.setattr(pages, "say", lambda *a, **k: said.append(a[1]))
    bg = []
    real = pages.run_bg
    monkeypatch.setattr(pages, "run_bg", lambda o, fn, cb: (bg.append(fn), real(o, fn, cb))[1])
    p.xlsx(); qa.processEvents()
    assert len(bg) == 2                                                     # قراءة الصفوف + كتابة الملف
    hs, rows = export.from_xlsx(out)
    assert len(rows) >= 3000 and said and said[-1].startswith("تم الحفظ")
    assert not p._exporting
    p.close()


def test_changes_undo_runs_in_background(monkeypatch):
    qa = _qa()
    from zkdesk.gui import changespage
    r = mk(); e = _people(r, 1)[0]
    r.add_loan(e, 300, 50, (date.today().replace(day=1) + timedelta(days=40)).strftime("%Y-%m"), by="khaled")
    p = changespage.ChangesPage(r, _Lic()); p.username = "admin"; p.resize(1366, 640); p.show()
    p.per.setCurrentIndex(p.per.findData("all")); p.refresh(); qa.processEvents()
    i = next(k for k, x in enumerate(p.pager.rows) if x["op"] == "loan_add"); changespage.select_row(p.t, i)
    monkeypatch.setattr(changespage, "ask", lambda *a, **k: True)
    monkeypatch.setattr(changespage, "say", lambda *a, **k: None)
    bg = []
    real = changespage.run_bg
    monkeypatch.setattr(changespage, "run_bg", lambda o, fn, cb: (bg.append(fn), real(o, fn, cb))[1])
    p.undo(); qa.processEvents()
    assert bg and not r.db.q("SELECT id FROM loans") and not p._undoing
    p.close()


def test_settings_nav_row_restyle_only_on_change(monkeypatch):
    _qa()
    from zkdesk.gui import setcenter
    row = setcenter.NavRow("settings", "المالية", "شرح")
    n = [0]
    real = row._paint_body
    monkeypatch.setattr(row, "_paint_body", lambda: (n.__setitem__(0, n[0] + 1), real())[1])
    row.set_sel(False); row.set_sel(False)
    assert n[0] == 0                                                        # كل تنقّل كان يعيد رسم كل الأسطر
    row.set_sel(True); row.set_sel(True)
    assert n[0] == 1 and row._sel
    row.set_sel(False)
    assert n[0] == 2 and not row._sel


def test_new_strings_translated():
    from zkdesk import i18n
    for s in ("تعذّر الاستيراد: %s", "رقم الموظف مكرر بالملف", "رقم الموظف مستخدم مسبقاً", "رقم الموظف مطلوب"):
        assert i18n.T(s, "en") != s, s


def test_batch_change_log_anchor_without_mac_scan():
    import json
    from zkdesk import auditchain, changelog
    r = mk(); e = _people(r, 1)[0]
    seen = []
    real = r.db._q
    r.db._q = lambda sql, p=(): (seen.append(sql), real(sql, p))[1]
    r.log_changes([("emp", 0, e, "f%d" % i, "a", "b") for i in range(50)], "sara")
    assert not [s for s in seen if "WHERE mac=?" in s]                     # بحث بعمود بلا فهرس على سجل بيكبر للأبد
    last = r.db.one("SELECT id, mac FROM change_log ORDER BY id DESC LIMIT 1")
    a = json.loads(r.db.one("SELECT v FROM meta WHERE k=?", (auditchain.CHG_ANCHOR,))["v"])
    assert (a["id"], a["mac"]) == (last["id"], last["mac"])
    assert changelog.verify(r)["ok"]
