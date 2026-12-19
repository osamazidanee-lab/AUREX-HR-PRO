"""دخان واجهة Qt بدون شاشة (offscreen): تُنشأ النافذة الرئيسية وصفحاتها وحوار الموظف على بيانات حقيقية."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
pytest.importorskip("PySide6")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
from zkdesk import schema
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo
from zkdesk.gui import app as gui

KEY = bytes(range(32))


class FakeLic:
    info = {"features": ["hr"], "name": "اختبار", "exp": None}
    def limits(self): return (2, 1)
    def has(self, f): return True


def test_main_window_and_pages(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    from datetime import date, datetime
    from types import SimpleNamespace as NS
    from zkdesk.gui import pages, hr_pages, theme
    pages.SYNC = True
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    db = Db.sqlite(); schema.create(db); repo = Repo(db, KEY)
    repo.add_department("المحاسبة"); sid = repo.add_shift("صباحية"); sid2 = repo.add_shift("مسائية", "14:00", "22:00")
    repo.add_employee(code="1", name_ar="أحمد", phone="059", hourly_rate=10)
    pid = repo.save_pattern(None, "3/3/2", [sid, sid, sid, sid2, sid2, sid2, 0, 0])
    today = date.today().isoformat()
    repo.add_punches(0, [("1", today + " 08:00:00", 0, 0), ("1", today + " 16:00:00", 0, 0)], "manual")
    repo.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")
    admin = {"id": 1, "username": "admin", "full_name": "مدير", "role": "admin", "perms": "*"}
    w = gui.MainWindow(repo, FakeLic(), admin)
    assert len(w.pages) == 68 and w.can("payroll")  # + طلبات الموافقة (101.1.0)  # + تطبيق الآيفون (100.54.0)  # + إعدادات الحضور وإعدادات الأجهزة (100.53.0)  # + الكاميرات (100.42.0)  # + سجل التعديلات (100.41.0)  # − ربط الجوال القديم والجوال من خارج الشركة (100.25.0)  # + جدار الحماية وربط جوال الموظف وربط جوال المدير (100.24.0)  # + SQL Server وفحص النظام (100.12.0)  # 24 + تسعة أقسام + تحكم تطبيق الموظفين (10.9.0) + الشبكة والسيرفر (10.12.0) + كشف التلاعب (100.10.1) + فحص الشبكة والفروع المستقلة (100.18.0)
    assert not w.can_sec("netdiag") and not w.can_sec("secsrv") and w.can_sec("units")       # 100.18.0: فحص الشبكة يظهر فقط بعد تحويل النسخة إلى شبكة
    avail = (w.screen() or QApplication.primaryScreen()).availableGeometry()
    assert w.size().width() <= avail.width() and w.size().height() <= avail.height()
    # شريط التنقّل العلوي (navrow) صار فوق بدل الدرج الجانبي، وهو ظاهر دائماً بشكل افتراضي (لا يُخفى تلقائياً).
    # زر ☰ (_toggle_drawer) يسمح بإخفائه/إظهاره يدوياً فقط لتوفير مساحة، والتنقّل بين الأقسام يتم عبر
    # self.open() مباشرة بلا أي علاقة بإخفاء/إظهار الشريط.
    # ملاحظة: النافذة بالاختبار ما بتُعرض فعلياً (بلا .show())، فـ isVisible() ترجع False حتى لو الودجت نفسه
    # ما انخفى أبداً (لأنها تتبع كل السلسلة الأب)؛ isHidden() هي الصح هون لأنها تعكس فقط حالة الودجت نفسه.
    assert not w.navrow.isHidden()
    w._toggle_drawer(); assert w.navrow.isHidden()
    w._toggle_drawer(); assert not w.navrow.isHidden()
    w.open("employees"); assert w.cur == "employees"
    w.open("home")
    emp_page = w.page("employees"); w.open("employees")
    # البحث العام (شريط علوي): كان يفتح الموظفين دائماً بغض النظر عن محتوى البحث حتى لو ما كان فيه أي
    # تطابق — الآن لو ما طابق أي موظف لكن طابق اسم قسم، يفتح الأقسام ويحدّده بدلاً من ذلك.
    w.gsearch.setText("أحمد"); w._global_search(); assert w.cur == "employees" and w.page("employees").q.text() == "أحمد"
    w.open("home"); w.gsearch.setText("المحاسبة"); w._global_search()
    assert w.cur == "departments" and any("المحاسبة" in r[1][0] for r in w.page("departments").rows)
    # زر الرئيسية: ظاهر وفعّال بأي صفحة، وظاهر (لكن معطّل) بالرئيسية نفسها - لا يُخفى أبداً.
    # نستعمل isHidden() لا isVisible(): هذا الاختبار لا يستدعي show() على النافذة، فـ isVisible()
    # يرجع False دائماً بصرف النظر عن أي إخفاء صريح؛ isHidden() يعكس فقط هل استُدعي hide()/setVisible(False).
    assert not w.back.isHidden() and w.back.isEnabled()
    w.open("home"); assert not w.back.isHidden() and not w.back.isEnabled()
    w.open("employees"); assert not w.back.isHidden() and w.back.isEnabled()
    assert emp_page.t.rowCount() == 1 and emp_page.t.item(0, 1).text() == "أحمد"
    d = gui.EmployeeDialog(repo, repo.employees()[0]); assert d.name_ar.text() == "أحمد"
    d.name_ar.setText("أحمد علي"); d.hire.setText("2025-01-01"); d.otr.setValue(35); d.pat.setCurrentIndex(d.pat.findData(pid)); d.save(); emp_page.refresh()
    e0 = repo.employees()[0]
    assert emp_page.t.item(0, 1).text() == "أحمد علي" and e0["hire_date"] == "2025-01-01" and e0["ot_rate"] == 35 and e0["pattern_id"] == pid and e0["pattern_start"]
    for k in w.pages:
        w.open(k); qa.processEvents()
    w.open("home"); w.dash.refresh(); assert w.dash.c[0].big.text() == "1" and w.dash.c[1].big.text() == "1"   # 100.28.0: تُحدَّث عند الطلب فقط
    # الأجهزة بجهاز وهمي
    dev = w.page("devices")
    class U:
        def __init__(s, uid, name): s.user_id, s.name, s.card, s.uid, s.privilege = str(uid), name, 0, uid, 0
    class A_:
        def __init__(s, uid, ts): s.user_id, s.timestamp, s.status, s.punch = str(uid), ts, 0, 0
    class Conn:
        def get_users(s): return [U(1, "Ahmed"), U(2, "سارة")]
        def get_attendance(s): return [A_(2, datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)), A_(2, datetime.now().replace(hour=17, minute=0, second=0, microsecond=0))]
        def get_serialnumber(s): return "SN123"
        def get_time(s): return datetime.now()
        def get_device_name(s): return "F18"
        def get_firmware_version(s): return "1"
        def set_user(s, **k): pass
        def set_time(s, t): pass
        def enable_device(s): pass
        def disconnect(s): pass
    dev.factory = lambda d: NS(connect=lambda: Conn())
    repo.save_device(None, "المدخل", "10.0.0.5"); dev.refresh()  # refresh() يحدّد أول جهاز تلقائياً (dev.selected_id)
    dev.on_test(); dev.on_collect(); dev.on_pull(); dev.on_time()
    assert "SN123" in repo.devices()[0]["serial"] and len(repo.employees()) == 2
    assert "✓ " in dev.log_box.toPlainText() and "✗ " not in dev.log_box.toPlainText(), dev.log_box.toPlainText()
    rp = w.page("reports"); rp.refresh(); assert rp.t.rowCount() == 2
    rp.e.setCurrentIndex(1); assert rp.t.rowCount() >= 28 and rp.t.columnCount() == 10
    # الموارد البشرية
    repo.add_leave(1, "annual", today, today, status="approved", by="admin"); lp = w.page("leaves"); lp.refresh(); assert lp.t.rowCount() == 1
    repo.add_loan(1, 500, 100, date.today().strftime("%Y-%m")); w.page("loans").refresh(); assert w.page("loans").t.rowCount() == 1
    repo.add_adjustment(1, date.today().strftime("%Y-%m"), "overtime", 60, 2, "x"); ap = w.page("adjust"); ap.refresh(); assert ap.t.rowCount() == 1
    pp = w.page("payroll"); pp.refresh(); assert pp.t.rowCount() == 2 and pp.t.columnCount() == 17
    out = str(tmp_path / "r.pdf"); pages.save_pdf(out, "تقرير", pp.HEAD, pp.data); import os; assert os.path.getsize(out) > 500
    # الإصدار 10.1: تقرير الموظف، بحث الرواتب، العقود، الشريط الجانبي
    from zkdesk.gui import hrplus
    emp0 = repo.employees()[0]
    dlg = hrplus.EmployeeReportDialog(None, repo, emp0, date.today().replace(day=1), date.today(), None, None); assert dlg.t.columnCount() >= 10
    pp.q.setText("zzz"); assert all(pp.t.isRowHidden(i) for i in range(pp.t.rowCount())); pp.q.setText("")
    repo.save_contract(None, emp_id=emp0["id"], no="C-1", kind="محدد المدة", start_d="2026-01-01", salary=1000, body="x")
    cp = w.page("contracts"); cp.refresh(); assert cp.t.rowCount() == 1
    ed = pages.EmployeeDialog(repo, None); assert 0 <= ed.fill_bar.value() <= 100 and len(ed.rest) == 7
    img = hrplus.render_image("<html><body>x</body></html>"); assert img.width() > 100
    sl = str(tmp_path / "slip.pdf"); pages.save_slip(sl, date.today().strftime("%Y-%m"), pp.res[0], "شركة"); assert os.path.getsize(sl) > 500
    # بيانات الشركة (اسم/شعار) المحفوظة بصفحة "بيانات الشركة" لازم تنعكس فعلياً برأس أي تقرير/قسيمة PDF
    # (كانت تُحفظ بصفحتها بلا أي استعمال حقيقي بالتصدير رغم أن الصفحة نفسها تَعِد بذلك).
    repo.set_setting("company_name", "شركة الاختبار المحدودة")
    img_html, cname_html = pages._company_brand_html()
    assert cname_html == "شركة الاختبار المحدودة"
    assert "شركة الاختبار المحدودة" in pages._table_html("تقرير", pp.HEAD, pp.data)
    out2 = str(tmp_path / "r2.pdf"); pages.save_pdf(out2, "تقرير", pp.HEAD, pp.data); assert os.path.getsize(out2) > 500
    sl2 = str(tmp_path / "slip2.pdf"); pages.save_slip(sl2, date.today().strftime("%Y-%m"), pp.res[0]); assert os.path.getsize(sl2) > 500
    up = w.page("users"); up.refresh(); assert up.t.rowCount() == 1
    w.page("audit").refresh(); w.page("rules").refresh()
    for dlg in (pages.ShiftDialog(), pages.DeviceDialog(repo), pages.HolidaysDialog(repo), pages.ManualPunchDialog(repo), pages.PatternsDialog(repo), pages.PatternEditor(repo),
                hr_pages.LeaveDialog(repo, True), hr_pages.LoanDialog(repo), hr_pages.AdjustDialog(repo, date.today().strftime("%Y-%m")), hr_pages.UserDialog(repo), hr_pages.UserDialog(repo, repo.users()[0])):
        assert dlg.windowTitle()
    dd = pages.DeviceDialog(repo); dd.ip.setText("10.0.0.9"); dd.factory = lambda d: NS(connect=lambda: Conn()); dd.check(); assert "SN123" in dd.res.text() and "❌" not in dd.res.text(), dd.res.text()
    # مستخدم محدود الصلاحيات
    hr_user = {"id": 2, "username": "hr1", "full_name": "موارد", "role": "custom", "perms": "employees,reports"}
    w2 = gui.MainWindow(repo, FakeLic(), hr_user)
    assert w2.can("employees") and not w2.can("payroll") and not w2.can("employees.edit")
    ep = w2.page("employees"); w2.open("employees")
    adds = [b for b in ep.findChildren(gui.QPushButton) if b.property("perm") == "employees.edit"]
    assert adds and all(not b.isEnabled() for b in adds)
    assert not [b for b in w2.page("devices").findChildren(gui.QPushButton) if b.property("perm") == "devices.ops" and b.isEnabled()]
    assert not w2.can("backup") and w2.can("guide")
    assert ep.t.item(0, ep.COL_SALARY).text() == "—"                                  # الراتب مخفي بلا صلاحية
    # النظام: ساعة، نسخ احتياطي، دليل
    from zkdesk.gui import sys_pages
    from zkdesk import backup
    assert ":" in w.clock.t.text() and w.clock.d.text()
    repo.set_backup_pw("bk-pass")
    bp = w.page("backup"); w.open("backup"); bp.refresh(); bp.username = "admin"
    p1 = sys_pages.do_backup(w, repo, None, "all", "admin"); assert p1 and os.path.getsize(p1) > 100
    p2 = sys_pages.do_backup(w, repo, backup.SECTIONS["employees"], "employees", "admin")
    n0 = len(repo.employees()); repo.db.x("DELETE FROM employees")
    assert sys_pages.do_restore(w, repo, backup.SECTIONS["employees"], "employees", "admin", p2, "bk-pass") >= 1 and len(repo.employees()) == n0
    assert sys_pages.do_restore(w, repo, None, "all", "admin", p1, "wrong") is None
    assert repo.employees()[0]["hourly_rate"] == 10 and repo.employees()[0]["phone"] == "059"
    w.open("guide"); assert w.page("guide").tb.toPlainText().strip()
    # شجرة التربيط: تعرض حالة كل جزء دون حاجة لفحص شبكة فعلي
    sp = w.page("status"); w.open("status")
    # شجرة التربيط الدائرية الجديدة: self.circle.nodes بدل جدول نصي (self.box) — كل عنصر (تسمية، أيقونة، حالة، تفصيل)
    labels = [n[0] for n in sp.circle.nodes]
    assert any("قاعدة البيانات" in l for l in labels) and any("المدخل" in l for l in labels)
    db_node = next(n for n in sp.circle.nodes if "قاعدة البيانات" in n[0]); assert db_node[2] is True
    sp._render({"devices": [("المدخل", True, "متصل")], "db_ok": True, "db_err": ""})
    dev_node = next(n for n in sp.circle.nodes if "المدخل" in n[0]); assert "متصل" in dev_node[3]
    assert len(sp.diagram.children) >= 7  # شجرة التربيط المفصّلة (رسم أيقونات متصلة بخطوط بدل جدول نصي)
    # زر إصلاح ملفات النظام: يصلح الجداول بلا حذف بيانات، ويبلّغ النتيجة
    from zkdesk.gui import sys_pages as _sp
    monkeypatch.setattr(_sp.pages, "ask", lambda *a, **k: True)
    n_before = len(repo.employees())
    sp.repair()
    assert len(repo.employees()) == n_before  # ما انحذفت ولا انضافت بيانات


    # الميزات الجديدة: سجلات وبطاقات ونهاية خدمة ورسوم
    from zkdesk import hrx
    eid = repo.employees()[0]["id"]
    for kind in ("warnings", "custody", "reviews"):
        hrx.add_record(repo, kind, eid, title="x"); pg = w.page(kind); w.open(kind); assert pg.t.rowCount() == 1
    w.open("departments"); dp = w.page("departments"); assert dp.cards and dp.cur() is None
    dp.cards[0].setChecked(True); assert dp.cur() is not None
    w.open("eos"); w.open("charts"); assert w.page("charts").daily.data
    hrx.add_file(repo, eid, "a.txt", b"abc"); w.open("files"); assert w.page("files").t.rowCount() == 1
    repo.fields = None             # 100.41.0: نفس المستودع رجع لجلسة المدير (w2 ضبط درجات حقول مستخدم الموارد البشرية عليه)
    w.open("letters"); assert w.page("letters").html
    w.open("schedule"); assert w.page("schedule").t.rowCount() == len(repo.employees())
    # 100.11.1: صف الأيقونات القديم مخفي دائماً؛ تبويب مجموعة القسم المفتوح هو المضاء، والأقسام تنزل بقائمة منسدلة.
    w.open("payroll"); assert w.nav_tabs[w.nav_group_of["payroll"]][0].isChecked()
    assert not w.nav_tabs[w.nav_group_of["employees"]][0].isChecked()
    assert all(h.isHidden() for _, h in w.nav_tabs)
    w._drop_group(w.nav_group_of["employees"]); pop = w._popup
    keys = [t.key for t in pop.tiles]; assert "liveboard" in keys and "employees" in keys   # 100.39.0: شكل 2 — كل الأقسام بلاطات واضحة
    pop.tiles[keys.index("employees")].click(); assert w.cur == "employees" and w.nav_tabs[w.nav_group_of["employees"]][0].isChecked()
    w.open("home")
    for pg_key in ("employees", "departments", "devices", "charts", "eos", "files", "letters", "schedule"):
        w.open(pg_key); assert not w.page(pg_key).grab().isNull()

    # شاشة لابتوب: الحد الأدنى للنافذة يجب أن يتّسع لها
    need = w.minimumSizeHint()
    assert need.height() <= 700 and need.width() <= 1366, (need.width(), need.height())

    from zkdesk.gui.app import brand_label
    assert brand_label().pixmap() is not None


def test_attendance_search_and_background_delivery(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    import threading, time
    from zkdesk.gui import attsearch, pages, theme
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    # نتيجة العمل الخلفي يجب أن تصل على خيط الواجهة
    pages.SYNC = False
    owner, got = pages.QWidget(), []
    pages.run_bg(owner, lambda: threading.current_thread().name, lambda r, e: got.append((r, e, threading.current_thread() is threading.main_thread())))
    for _ in range(200):
        qa.processEvents(); time.sleep(0.02)
        if got:
            break
    assert got and got[0][1] is None and got[0][2], got
    pages.SYNC = True
    db = Db.sqlite(); schema.create(db); repo = Repo(db, KEY); repo.add_shift("ص")
    repo.add_employee(code="1", name_ar="أحمد"); b = repo.add_employee(code="1015", name_ar="سارة")
    pg = attsearch.AttendanceSearchPage(repo, FakeLic()); pg.refresh()
    assert pg.scope == "all" and pg.data["count"] == 2
    pg.search.setText("1015"); pg._timer.stop(); pg.reload()
    assert pg.scope == "one" and pg.ids() == [b] and pg.data["count"] == 1 and pg.list.count() == 1
    pg.set_scope("group"); assert pg.ids() == [] and pg.data["rows"] == []
    pg.mark_shown(True); assert pg.data["count"] == 1
    pg.set_scope("all"); pg.set_kind("detail"); assert pg.t.rowCount() >= 2 and pg.t.columnCount() == 11


def test_update_prompt_later_and_failed_download(monkeypatch):
    from PySide6.QtWidgets import QApplication
    from zkdesk import selfupdate
    from zkdesk.gui import pages, updateprompt
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(pages, "SYNC", True)
    monkeypatch.setattr(updateprompt.backup, "auto_backup", lambda repo: "x.zkbak")

    def boom(info, progress=None):
        raise selfupdate.UpdateError("لا اتصال")
    monkeypatch.setattr(selfupdate, "download", boom)
    monkeypatch.setattr(selfupdate, "install_and_restart", lambda p: (_ for _ in ()).throw(AssertionError("must not install")))
    d = updateprompt.UpdatePrompt(None, None, {"version": "9.9.9", "notes": "<b>x</b>"}, "6.3.2")
    d.show(); d.start()
    assert not d.busy and d.now.isEnabled() and "لا اتصال" in d.status.text()
    d.later.click()
    assert not d.isVisible()
