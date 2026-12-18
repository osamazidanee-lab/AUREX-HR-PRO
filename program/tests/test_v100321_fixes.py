"""100.32.1 — صيانة 100.32.0: أيام راحة الوقت الخاص القديم، رسالة صفحة الأجهزة، الكارت ما يمسح كلمة مرور الجهاز،
«تذكرني» بعد تغيير كلمة السر، منع اعتماد السلف، تصنيف نص الأزرار، والترجمة."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
pytest.importorskip("PySide6")
from datetime import date


def _repo():
    from zkdesk import schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def _app():
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import theme
    a = QApplication.instance() or QApplication([]); theme.apply(a); return a


def test_legacy_custom_hours_keep_shift_rest_days(tmp_path, monkeypatch):
    """موظف بوقت خاص قديم (work_start/work_end) وأيام راحة فاضية: فتح وحفظ بدون تعديل ما بيغيّر السبت لدوام."""
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk.gui import pages
    from zkdesk import attendance as A
    pages.SYNC = True
    r = _repo(); sid = r.add_shift("صباحي", "08:00", "16:00", weekend="4,5")
    eid = r.add_employee(code="1", name_ar="أحمد", shift_id=sid)
    r.update_employee(eid, work_start="09:00", work_end="17:00", rest_days="")
    shifts = {s["id"]: s for s in r.shifts()}
    before = A.resolver(r.employee(eid), shifts, {}, None)
    sat, fri, sun = date(2026, 12, 12), date(2026, 12, 11), date(2026, 12, 13)
    assert before(sat) is not None and before(sat)["weekend"] == "4,5"              # السبت عطلة الوردية
    d = pages.EmployeeDialog(r, r.employee(eid), True, True, True, False); d.save(); assert d.result() == 1
    after = A.resolver(r.employee(eid), {s["id"]: s for s in r.shifts()}, {}, None)
    assert after(sat) is None and after(fri) is None                                  # الجمعة والسبت راحة
    assert after(sun)["start_t"] == "09:00" and after(sun)["end_t"] == "17:00"


def test_devices_page_no_popup_without_devices(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk.gui import pages
    pages.SYNC = True
    seen = []
    monkeypatch.setattr(pages, "say", lambda *a, **k: seen.append(a))
    p = pages.DevicesPage(_repo(), type("L", (), {"limits": lambda self: (0, 0)})()); p.refresh(); p.refresh()
    assert seen == []


class _U:
    def __init__(self, uid, user_id, privilege=0, password="", group_id="", card=0):
        self.uid, self.user_id, self.privilege, self.password, self.group_id, self.card = uid, user_id, privilege, password, group_id, card


class _Dev:
    def __init__(self, users):
        self.users = {u.uid: u for u in users}

    def get_users(self):
        return list(self.users.values())

    def set_user(self, uid, name, privilege, password, group_id, user_id, card):
        self.users[uid] = _U(uid, user_id, privilege, password, group_id, card)


def test_card_and_push_keep_device_password_and_admin(monkeypatch):
    from zkdesk import zkdevice
    r = _repo(); eid = r.add_employee(code="7", name_ar="سعد"); e2 = r.add_employee(code="9", name_ar="ريم")
    u1, u2 = int(r.employee(eid)["device_uid"]), int(r.employee(e2)["device_uid"])
    dev = _Dev([_U(u1, "7", privilege=14, password="1234", group_id="1"), _U(u2, "999")])
    monkeypatch.setattr(zkdevice, "_conn", lambda d, factory=None: dev)
    monkeypatch.setattr(zkdevice, "_bye", lambda c: None)
    r.update_employee(eid, card_no="5566")
    res = zkdevice.set_device_card(r, {}, r.employee(eid))
    assert res["sent"] == 1
    u = dev.users[u1]; assert (u.card, u.privilege, u.password, u.group_id) == (5566, 14, "1234", "1")
    zkdevice.push_users(r, {})
    assert dev.users[u1].privilege == 14 and dev.users[u1].password == "1234"
    assert dev.users[u2].privilege == 0 and dev.users[u2].password == ""          # رقم لمستخدم ثاني: ما بناخد بياناته


def test_face_enroll_unknown_when_device_has_no_count(monkeypatch):
    from zkdesk import zkdevice
    import time

    class C:
        def _ZK__send_command(self, *a):
            return {"status": True}

        def read_sizes(self):
            raise RuntimeError("no")

        def cancel_capture(self):
            pass
    monkeypatch.setattr(time, "time", (lambda t=[0.0]: t.__setitem__(0, t[0] + 10) or t[0]))
    assert zkdevice._enroll_face(C(), 1, "1", sleep=lambda s: None) is None


def test_action_of_text_whole_words():
    from zkdesk import perms
    assert perms.action_of_text("إصلاح وتسريع (بدون حذف بيانات)") is None
    assert perms.action_of_text("تجديد العقد") is None and perms.action_of_text("Renew") is None
    assert perms.action_of_text("Address") is None and perms.action_of_text("Important") is None
    assert perms.action_of_text("حذف المحدد") == "delete" and perms.action_of_text("موظف جديد") == "add"
    assert perms.action_of_text("Add employee") == "add" and perms.action_of_text("Export to Excel") == "export"


def test_loan_dialog_respects_approve_block(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk.gui import more
    called = []
    monkeypatch.setattr(more.hrx, "decide_loan_request", lambda *a, **k: called.append(a))
    msgs = []
    monkeypatch.setattr(more, "say", lambda *a, **k: msgs.append(a))
    monkeypatch.setattr(more, "ask", lambda *a, **k: True)
    r = _repo()
    d = more.loan_requests_dialog(None, r, "u", can_approve=lambda: False)
    d.reqs = [{"id": 1, "emp_id": 1, "amount": 50.0}]; d.table.setRowCount(1); d.table.setCurrentCell(0, 0)
    from PySide6.QtWidgets import QPushButton
    next(b for b in d.findChildren(QPushButton) if "موافقة" in b.text() or "Approve" in b.text()).click()
    assert called == [] and msgs


def test_remember_me_stores_new_password_after_forced_change():
    import inspect
    from zkdesk.gui import app
    src = inspect.getsource(app.LoginDialog)
    assert "p = self._new_pass or p" in src and "self._new_pass = a" in inspect.getsource(app._forced_change)


def test_new_strings_translated():
    from zkdesk.i18n import T
    for s in ("لا يوجد محتوى للحفظ", "هذا الجهاز لا يدعم هذه الطريقة.", "رقم الكارت أرقام فقط.",
              "اضغط على أيقونة الطريقة جنب الموظف بالجدول", "ليس لديك صلاحية اعتماد السلف، اطلبها من مدير النظام."):
        assert T(s, "en") != s
