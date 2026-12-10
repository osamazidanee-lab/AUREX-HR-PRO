"""10.8.0: حذف الموظف من صفحة الموظفين يحذفه من كل البرنامج، ولا يرجع مع سحب جهاز البصمة."""
import json, os, sys
from datetime import date, datetime
from types import SimpleNamespace as NS
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import hrx, phonebox, schema, zkdevice
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db


def _repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def _full_employee(r, code, name):
    """موظف له أثر بكل مكان بالبرنامج."""
    eid = r.add_employee(code=code, name_ar=name)
    today = date.today().isoformat()
    r.add_punches(1, [(code, today + " 08:00:00", 1, 0), (code, today + " 16:00:00", 1, 1)])
    r.add_leave(eid, "annual", today, today)
    r.add_loan(eid, 500, 100, today[:7])
    r.add_adjustment(eid, today[:7], "bonus", 50)
    r.save_contract(None, emp_id=eid, no="C-%s" % code)
    hrx.add_record(r, "custody", eid, title="لابتوب")
    hrx.add_loan_request(r, eid, 300, 3)
    emp = r.employee(eid)
    phonebox.add_fix(r, emp, today, "08:00", "in", "نسيت")
    phonebox.add_ask(r, emp, "general", "شهادة راتب", "")
    phonebox.send_broadcast(r, "لك وحدك", scope="emp", target=str(eid))
    devs = json.loads(r.setting("mobile_emp_devices", "{}")); devs["d" + code] = {"emp_id": eid, "name": name, "active": True}
    r.set_setting("mobile_emp_devices", json.dumps(devs)); r.set_secret("medev_d" + code, "s3cret")
    links = json.loads(r.setting("tg_links", "{}")); links["55" + code] = eid; r.set_setting("tg_links", json.dumps(links))
    r.set_setting("emp_groups", json.dumps({"فريق": [eid]}))
    return eid


def test_delete_removes_everything_and_keeps_others():
    r = _repo()
    a = _full_employee(r, "1", "أحمد"); b = _full_employee(r, "2", "سارة")
    r.set_setting("emp_groups", json.dumps({"فريق": [a, b]}))
    fp = dict(r.employee_footprint([a]))
    assert fp["بصمة"] == 2 and fp["إجازة"] == 1 and fp["سلفة"] == 1 and fp["عقد"] == 1 and fp["طلب تصحيح بصمة"] == 1 and fp["ربط تيليجرام"] == 1
    gone = r.delete_employee(a)
    assert gone["code"] == "1" and r.employee(a) is None
    for t in ("leaves", "loans", "adjustments", "contracts", "hr_custody", "hr_loan_requests"):
        assert r.db.one("SELECT COUNT(*) AS n FROM %s WHERE emp_id=?" % t, (a,))["n"] == 0, t
        assert r.db.one("SELECT COUNT(*) AS n FROM %s WHERE emp_id=?" % t, (b,))["n"] == 1, t    # الموظف الآخر سليم
    assert r.db.one("SELECT COUNT(*) AS n FROM punches WHERE code='1'")["n"] == 0
    assert r.db.one("SELECT COUNT(*) AS n FROM punches WHERE code='2'")["n"] == 2
    assert not phonebox.fixes(r, emp_id=a) and phonebox.fixes(r, emp_id=b)
    assert not phonebox.asks(r, emp_id=a) and phonebox.asks(r, emp_id=b)
    assert list(json.loads(r.setting("mobile_emp_devices"))) == ["d2"] and r.secret("medev_d1") == "" and r.secret("medev_d2") == "s3cret"
    assert list(json.loads(r.setting("tg_links")).values()) == [b]
    assert json.loads(r.setting("emp_groups")) == {"فريق": [b]}
    assert not [x for x in json.loads(r.setting("bc_list")) if x["target"] == str(a)]
    assert r.employee_footprint([a]) == []


def test_deleted_employee_does_not_come_back_from_device():
    r = _repo()
    eid = _full_employee(r, "7", "خالد"); r.add_employee(code="8", name_ar="ليلى")
    r.delete_employee(eid)
    assert r.deleted_codes() == {"7"}
    users = [NS(user_id="7", name="Khaled", card=0, uid=7, privilege=0), NS(user_id="8", name="Layla", card=0, uid=8, privilege=0)]
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    assert zkdevice.upsert_users(r, users) == (0, 1, 0)
    assert zkdevice.ensure_from_punches(r, [("7", now, 1, 0)]) == (0, 0)
    zkdevice.store_punches(r, {"id": 1, "punch_mode": "attendance"}, [("7", now, 1, 0), ("8", now, 1, 0)])
    assert [e["code"] for e in r.employees(False)] == ["8"]
    assert r.db.one("SELECT COUNT(*) AS n FROM punches WHERE code='7'")["n"] == 0
    # إضافته يدوياً من جديد بنفس الرقم ترفع الحجب
    r.add_employee(code="7", name_ar="خالد"); assert r.deleted_codes() == set()


def test_delete_from_zk_device_uses_device_uid_lookup():
    deleted = []

    class Conn:
        def get_users(self): return [NS(user_id="5", uid=12), NS(user_id="6", uid=13)]
        def delete_user(self, uid=0, user_id=""): deleted.append(uid)
        def enable_device(self): pass
        def disconnect(self): pass
    res = zkdevice.delete_users({"ip": "x", "brand": "zkteco"}, [{"code": "5", "device_uid": 99}, {"code": "404"}], factory=lambda d: NS(connect=lambda: Conn()))
    assert deleted == [12] and res == {"deleted": 1, "failed": []}       # الرقم الداخلي من الجهاز نفسه، لا من ملف الموظف


def test_delete_from_hikvision_device():
    calls = []
    c = NS(put=lambda path, body=None, **kw: calls.append((path, body)))
    res = zkdevice.delete_users({"ip": "x", "brand": "hikvision"}, [{"code": "5"}, {"code": "6"}], factory=lambda d: c)
    assert res["deleted"] == 2 and calls[0][0].startswith("/ISAPI/AccessControl/UserInfo/Delete")
    assert calls[0][1]["UserInfoDelCond"]["EmployeeNoList"] == [{"employeeNo": "5"}, {"employeeNo": "6"}]


def test_employees_page_multi_delete(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import pytest
    pytest.importorskip("PySide6")
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    from PySide6.QtCore import QItemSelectionModel as S
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import emppage, pages, theme
    pages.SYNC = True
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    r = _repo()
    for i, n in enumerate(("أحمد", "سارة", "محمد"), 1):
        _full_employee(r, str(i), n)

    class L:
        def limits(self): return (0, 0)
    p = emppage.EmployeesPage(r, L())
    assert p.t.rowCount() == 3 and p.t.item(0, 1).text() == "أحمد"
    p.t.setCurrentCell(0, 1); assert len(p.selected()) == 1 and p.detail.findChildren(emppage.QLabel)
    for i in (0, 2):
        p.t.selectionModel().select(p.t.model().index(i, 0), S.ClearAndSelect if i == 0 else S.Select | S.Rows)
        p.t.selectionModel().select(p.t.model().index(i, 0), S.Select | S.Rows)
    assert [e["name"] for e in p.selected()] == ["أحمد", "محمد"] and "2" in p.del_btn.text()
    p.on_del()                                             # SYNC: بلا نافذة تأكيد
    assert [e["name"] for e in r.employees(False)] == ["سارة"] and p.t.rowCount() == 1
    assert r.deleted_codes() == {"1", "3"} and r.db.one("SELECT COUNT(*) AS n FROM punches")["n"] == 2
    p._set_status("inactive"); assert p.t.rowCount() == 0
    p._set_status("all"); p.q.setText("سارة"); p._apply_filter(); assert p.t.rowCount() == 1
