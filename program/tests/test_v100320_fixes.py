"""100.32.0 — إصلاحات: حفظ الموظف بلا صلاحية الرواتب، ألوان القسم، معامل إضافي صفر، وقت الوردية، تسجيل الوجه."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
pytest.importorskip("PySide6")


def _repo():
    from zkdesk import schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def _app():
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import theme
    a = QApplication.instance() or QApplication([]); theme.apply(a); return a


@pytest.mark.parametrize("sal,sens,hours", [(False, False, False), (False, True, True), (True, False, True), (True, True, False)])
def test_employee_save_without_salary_permission(tmp_path, monkeypatch, sal, sens, hours):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk.gui import pages
    pages.SYNC = True
    r = _repo(); eid = r.add_employee(code="1", name_ar="أحمد", phone="0599", hourly_rate=12.5, base_salary=900)
    d = pages.EmployeeDialog(r, r.employee(eid), sal, sens, hours, False); d.name_ar.setText("أحمد معدّل"); d.save()
    e = r.employee(eid)
    assert d.result() == 1 and e["name_ar"] == "أحمد معدّل"
    assert float(e["hourly_rate"]) == 12.5 and float(e["base_salary"]) == 900          # الأجور لم تُمس
    assert e["phone"] == "0599"                                                      # الحقول الحساسة لم تُمح


def test_new_employee_without_salary_and_first_shift(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk.gui import pages
    pages.SYNC = True
    r = _repo(); sid = r.add_shift("صباحي", "08:00", "16:00")
    d = pages.EmployeeDialog(r, None, False, False, False, False)
    assert d.shift.currentData() == sid and "صباحي" in d.shift.itemText(0)
    d.name_ar.setText("جديد"); d.save(); assert d.result() == 1
    assert next(x for x in r.employees() if x["name_ar"] == "جديد")["shift_id"] == sid


def test_color_swatches_and_shift_dialog(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk.gui import pages
    pages.SYNC = True
    dlg = pages.SimpleDialog("قسم", (("name_ar", "اسم القسم"), ("color", "اللون")), {"name_ar": "المبيعات", "color": ""})
    sw = dlg.findChild(pages.ColorSwatches); sw.pick("#16A34A")
    assert dlg.vals()["color"] == "#16A34A"
    s = pages.ShiftDialog({"name": "ص", "start_t": "08:30", "end_t": "16:15", "ot_mult": 0, "grace_min": 10, "break_min": 0, "weekend": "4,5"})
    v = s.vals(); assert v["start_t"] == "08:30" and v["end_t"] == "16:15" and v["ot_mult"] == 0
    s.ot.setValue(0); assert s.ot.value() == 0                                           # الصفر مسموح (يدوي)
    s.start.setTime(pages.QTime(0, 8)); assert s.vals()["start_t"] == "00:08"


def test_zero_ot_mult_pays_no_auto_overtime():
    from zkdesk import attendance as A
    s = {"present": 20, "absent": 0, "late_days": 0, "hours": 170, "ot": 10, "work_days": 22}
    p = A.payroll({"salary_type": "hourly", "hourly_rate": 10}, {"ot_mult": 0}, s)
    assert p["ot_rate"] == 0


class _FakeFace:
    def __init__(self, grow=True):
        self.faces, self.grow, self.calls = 3, grow, []
    def get_users(self): return []
    def set_user(self, **kw): self.calls.append("set")
    def read_sizes(self):
        if self.grow and "start" in self.calls:
            self.faces = 4
    def cancel_capture(self): self.calls.append("cancel")
    def verify_user(self): self.calls.append("verify")
    def reg_event(self, x): self.calls.append("reg")
    def _ZK__send_command(self, cmd, data=b""):
        self.calls.append("start"); return {"status": True}


@pytest.mark.parametrize("grow", [True, False])
def test_face_enroll_returns_device_to_verify(monkeypatch, grow):
    from zkdesk import zkdevice
    r = _repo(); eid = r.add_employee(code="8", name_ar="سعد"); emp = r.employee(eid)
    monkeypatch.setattr(zkdevice, "_conn", lambda dev, factory=None: factory)
    monkeypatch.setattr(zkdevice, "_bye", lambda c: None)
    import time
    monkeypatch.setattr(time, "sleep", lambda s: None)
    fk = _FakeFace(grow)
    t = [0.0]
    monkeypatch.setattr(time, "time", lambda: t.__setitem__(0, t[0] + 5) or t[0])
    res = zkdevice.enroll_employee(r, {}, emp, zkdevice.FACE_ID, fk)
    assert res["ok"] is grow
    assert "verify" in fk.calls and fk.calls[-3:] == ["cancel", "verify", "reg"]      # رجع لوضع البصم بكل الحالات


def test_export_bar_unifies_and_previews(tmp_path, monkeypatch):
    """زر واحد «تصدير وطباعة» يحل محل أزرار PDF/Excel/طباعة، والمعاينة تولّد PDF مؤقت بلا نافذة حفظ."""
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); app = _app()
    from PySide6.QtWidgets import QPushButton, QVBoxLayout, QHBoxLayout, QWidget
    from zkdesk.gui import pages, exportbar
    pages.SYNC = True
    root = QWidget(); v = QVBoxLayout(root); row = QHBoxLayout(); v.addLayout(row)
    hd, rows = ["الرقم", "الاسم"], [["1", "أحمد"], ["2", "سارة"]]
    row.addWidget(pages.btn("🖨 طباعة", lambda: pages.print_table(root, "تقرير", hd, rows)))
    row.addWidget(pages.btn("📄 PDF", lambda: pages.export_pdf(root, "تقرير", hd, rows)))
    row.addWidget(pages.btn("📊 Excel", lambda: pages.export_xlsx(root, "تقرير", hd, rows)))
    assert exportbar.unify(root, "تقرير") == 1
    bars = [b for b in root.findChildren(QPushButton) if b.property("exportbar")]
    assert len(bars) == 1 and all(b.isHidden() for b in root.findChildren(QPushButton) if b.property("eb_done"))
    pages.LAST_MSG.clear(); bars[0]._eb.run("view")
    pdf = [m[1] for m in pages.LAST_MSG if m[0] == "preview"][0]
    assert exportbar._is_pdf(pdf) and len(exportbar.pdf_pages(pdf, 600)) >= 1
    assert not [m for m in pages.LAST_MSG if "تم الحفظ" in str(m[1])]                 # بلا رسالة «تم الحفظ» للملف المؤقت
    assert exportbar.unify(root) == 0                                                    # لا يتكرر


def test_export_bar_from_print_only_source(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from PySide6.QtWidgets import QWidget, QHBoxLayout
    from zkdesk.gui import pages, exportbar
    pages.SYNC = True
    root = QWidget(); row = QHBoxLayout(root)
    hd, rows = ["الرقم"], [["1"]]
    row.addWidget(pages.btn("🖨 طباعة", lambda: pages.print_table(root, "جدول", hd, rows)))
    row.addWidget(pages.btn("📊 Excel", lambda: pages.export_xlsx(root, "جدول", hd, rows)))
    pdf = exportbar.capture_print(root.findChildren(pages.QPushButton)[0])
    assert pdf and exportbar._is_pdf(pdf)


def test_action_permissions_roundtrip(tmp_path, monkeypatch):
    """المدير يمنع «حذف» بقسم الموظفين: يُحفظ، ويمنع زر الحذف وطلب need("employees.delete")، والباقي مسموح."""
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk import perms
    from zkdesk.gui import app as gui, hr_pages, pages      # noqa: F401  (يسجّل الأقسام ومجموعات القائمة)
    pages.SYNC = True
    r = _repo()
    g = {"employees", "employees.edit", "-act.employees.delete"}
    assert perms.act_ok(g, "employees", "edit") and not perms.act_ok(g, "employees", "delete") and perms.act_ok(g, "leaves", "delete")
    assert not perms.act_ok({"-act.*.delete"}, "leaves", "delete") and perms.act_ok({"*", "-act.*.delete"}, "leaves", "delete")
    assert perms.action_of("employees.delete") == "delete" and perms.action_of("export") == "export" and perms.action_of("employees") is None
    assert perms.action_of_text("🗑 حذف المحدد") == "delete" and perms.action_of_text("إضافة موظف") == "add"
    d = hr_pages.UserDialog(r, None); d.u.setText("ahmad"); d.fn.setText("أحمد")
    d.pw.setText("Kq7-Wzt-9182x"); d.pw2.setText("Kq7-Wzt-9182x")
    d.role.setCurrentIndex(d.role.findData("custom")); d.cb["employees"].setChecked(True); d.cb["employees.edit"].setChecked(True)
    d.cb[perms.sec("employees")].setChecked(True); d.acb[("employees", "delete")].setChecked(False); d.acb[("employees", "add")].setChecked(True)
    d.force.setChecked(True); d.save()
    u = dict(r.db.one("SELECT * FROM users WHERE username='ahmad'")); have = perms.parse(u)
    assert "-act.employees.delete" in have and perms.act_ok(have, "employees", "add") and r.setting("pwforce_ahmad") == "1"
    d2 = hr_pages.UserDialog(r, u); assert not d2.acb[("employees", "delete")].isChecked() and d2.acb[("employees", "add")].isChecked()
    d3 = hr_pages.UserDialog(r, None); d3.pw.setText("Kq7-Wzt-9182x"); d3.pw2.setText("different-123"); d3.u.setText("x2"); d3.save()
    assert not r.db.one("SELECT id FROM users WHERE username='x2'")                       # التأكيد لازم يطابق


def test_page_blocks_denied_action(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk import perms
    from zkdesk.gui import pages
    pages.SYNC = True
    g = {"employees", "employees.edit", "-act.employees.delete"}
    p = pages.Page(_repo(), None, "الموظفون")
    p.can = lambda k: perms.page_can(g, "employees", k) and perms.act_ok(g, "employees", perms.action_of(k))
    p.can_act = lambda a: perms.act_ok(g, "employees", a)
    b_del = pages.btn("حذف", lambda: None, perm="employees.edit"); b_ed = pages.btn("تعديل", lambda: None, perm="employees.edit")
    p.v.addWidget(b_del); p.v.addWidget(b_ed); p.apply_perms()
    assert not b_del.isEnabled() and b_ed.isEnabled() and not p.can("employees.delete") and p.can("employees.edit")
    pages.LAST_MSG.clear(); assert not p.need_act("delete") and pages.LAST_MSG


def test_day_plan_resolver():
    from datetime import date
    from zkdesk import attendance as A
    e = {"day_hours": "5=08:00-16:00;0=08:00-18:00;3=8:00-13:00", "late_grace": 5}
    p = A.day_plan(e); assert p[0] == ("08:00", "18:00") and p[3] == ("08:00", "13:00") and 4 not in p
    assert A.plan_str(p) == "0=08:00-18:00;3=08:00-13:00;5=08:00-16:00"
    fn = A.resolver(e, {}, {}, None)
    mon, fri, thu = date(2026, 12, 14), date(2026, 12, 18), date(2026, 12, 17)
    assert fn(mon)["end_t"] == "18:00" and fn(mon)["grace_min"] == 5 and fn(thu)["end_t"] == "13:00"
    assert fn(fri) is None                                                                  # اليوم المطفي = راحة
    assert A.resolver({"day_hours": "bad"}, {}, {}, None)(mon) is not None                  # نص غلط = حسب الوردية
    over = A.resolver(e, {7: {"id": 7, "start_t": "14:00", "end_t": "22:00"}}, {}, None, {fri.isoformat(): 7})
    assert over(fri)["start_t"] == "14:00"                                                  # الجدول الذكي يغلب


def test_employee_dialog_custom_schedule_saves(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk.gui import pages
    pages.SYNC = True
    r = _repo(); r.add_shift("صباحي", "08:00", "16:00"); eid = r.add_employee(code="5", name_ar="رنا")
    d = pages.EmployeeDialog(r, r.employee(eid)); d._m_custom.setChecked(True)
    d._days[4][0].setChecked(False); d._days[0][2].setTime(pages.QTime(18, 0)); d.save()
    e = r.employee(eid)
    assert "0=08:00-18:00" in e["day_hours"] and "4=" not in e["day_hours"] and e["rest_days"] == "4"
    d = pages.EmployeeDialog(r, e); assert d._m_custom.isChecked() and not d._days[4][0].isChecked()
    d._m_shift.setChecked(True); d.save(); e = r.employee(eid)
    assert e["day_hours"] == "" and e["rest_days"] == "4"                                  # أيام راحتها تبقى كما اختارتها


def test_read_methods_and_devices_table(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from types import SimpleNamespace as NS
    from zkdesk import zkdevice
    from zkdesk.gui import pages
    pages.SYNC = True

    class Fk:
        faces, faces_cap = 2, 1000
        def get_users(self): return [NS(uid=1, user_id="1", password="1234", card=0), NS(uid=2, user_id="2", password="", card=556677)]
        def get_templates(self): return [NS(uid=1, fid=0), NS(uid=1, fid=1)]
        def read_sizes(self): pass
    monkeypatch.setattr(zkdevice, "_conn", lambda dev, factory=None: factory)
    monkeypatch.setattr(zkdevice, "_bye", lambda c: None)
    r = zkdevice.read_methods({"brand": "zkteco"}, Fk())
    assert r["ok"] and r["users"]["1"] == {"fingers": 2, "fids": [0, 1], "pw": True, "card": False} and r["users"]["2"]["card"] and r["caps"]["faces_cap"] == 1000
    rp = _repo(); rp.add_employee(code="1", name_ar="أحمد"); rp.add_employee(code="2", name_ar="سارة")
    rp.save_device(None, "بوابة", "192.0.2.1", 4370)
    pg = pages.DevicesPage(rp, None); pg.factory = Fk()
    monkeypatch.setattr(zkdevice, "read_methods", lambda d, f=None: r)
    pg.on_read_methods()
    assert pg.mt.rowCount() == 2 and pg.mt.item(0, 3).text() == "👆 2" and pg.mt.item(1, 6).text() == "✓"


def test_livesync_refreshes_on_other_users_change(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from PySide6.QtWidgets import QWidget
    from zkdesk.gui import livesync

    class W(QWidget):
        user = {"username": "me"}; cur = "employees"
    w = W(); hits = []
    pg = type("P", (), {"refresh": lambda self: hits.append(1)})(); w.pages = {"employees": pg}
    ls = livesync.LiveSync(w); ls.timer.stop()
    ls._on_rows(("init", 10)); assert ls.last == 10
    ls._on_rows(("rows", [{"id": 11, "usr": "me", "what": "x"}])); assert ls.last == 11 and not hits        # تعديلي أنا: لا شيء
    ls._on_rows(("rows", [{"id": 12, "usr": "ahmad", "what": "تعديل الموظف 5"}]))
    assert ls.last == 12 and hits == [1] and "ahmad" in ls.toast.text()
