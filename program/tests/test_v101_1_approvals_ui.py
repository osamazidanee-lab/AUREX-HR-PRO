"""101.1.0 — واجهة «بموافقة المدير»: التعديلات بتروح طلب (والقيمة القديمة بتضل)، بطاقة المدير بالزاوية (موافقة/رفض/لاحقاً)،
بطاقات صاحب الطلب، التذكير، وصفحة «طلبات الموافقة»، وكل النصوص الجديدة مترجمة."""
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import datetime, timedelta

import pytest
from PySide6.QtWidgets import QApplication, QDialog

app = QApplication.instance() or QApplication([])

from zkdesk import approvals, i18n, schema  # noqa: E402
from zkdesk.gui import aprui, pages  # noqa: E402
from zkdesk.repo import Repo  # noqa: E402
from zkdesk.sqlsrv import Db  # noqa: E402

ADMIN = {"id": 1, "username": "admin", "role": "admin", "perms": "*", "full_name": "أسامة"}
SUP = {"id": 2, "username": "ahmad", "role": "custom", "perms": "employees,employees.edit,punch.manual,punch.edit",
       "perms_x": "apr.punch.edit,apr.punch.add,apr.punch.delete,apr.emp.edit,apr.emp.active", "full_name": "أحمد"}


class _Win:
    def __init__(self, user):
        from zkdesk import perms
        self.user, self.granted, self.apr = user, perms.parse(user), None


def mk(user=SUP):
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); r.actor = "admin"
    r.add_employee(code="100", name_ar="محمد علي", base_salary=450, phone="0599")
    day = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    r.add_punches(1, [("100", day + " 08:24:00", 0, 0)], "sync")
    r.apr_win = _Win(user)
    return r


@pytest.fixture(autouse=True)
def _sync(monkeypatch):
    monkeypatch.setattr(pages, "SYNC", True)
    monkeypatch.setattr(aprui, "ask_reason", lambda *a, **k: "سبب الاختبار")
    monkeypatch.setattr(aprui, "ask_reject_reason", lambda *a, **k: "مرفوض للاختبار")


def test_needs_follows_session():
    r = mk()
    assert aprui.needs(r, "punch.edit") and not aprui.needs(mk(ADMIN), "punch.edit")
    r.apr_win = None
    assert not aprui.needs(r, "punch.edit")


def test_manual_punch_becomes_request():
    r = mk()
    d = pages.ManualPunchDialog(r); d.save()
    assert d.result() == QDialog.Accepted
    assert r.db.one("SELECT COUNT(*) n FROM punches")["n"] == 1             # ما انضافت لسا
    req = approvals.pending(r, ADMIN)[0]
    assert req["op"] == "punch.add" and req["reason"] == "سبب الاختبار" and req["payload"]["code"] == "100"
    approvals.approve(r, ADMIN, req["id"])
    assert r.db.one("SELECT COUNT(*) n FROM punches")["n"] == 2


def test_punch_edit_and_delete_become_requests(monkeypatch):
    from zkdesk.gui import changespage
    r = mk(); p = r.db.one("SELECT * FROM punches")

    class FakeDlg:
        def __init__(self, owner, punch, name, mode="edit", apr=False):
            self.mode = mode; assert apr
        def exec(self):
            return QDialog.Accepted
        def values(self):
            return {"ts": str(p["ts"])[:11] + "08:00:00", "punch": 0, "reason": "نسي"} if self.mode == "edit" else {"reason": "مكررة"}
    monkeypatch.setattr(changespage, "PunchEditDialog", FakeDlg)
    assert changespage.edit_punch(None, r, p["id"], "محمد علي", "edit") is False
    assert changespage.edit_punch(None, r, p["id"], "محمد علي", "delete") is False
    assert r.db.one("SELECT ts FROM punches")["ts"].endswith("08:24:00")
    ops = [x["op"] for x in approvals.pending(r, ADMIN)]
    assert ops == ["punch.edit", "punch.delete"]
    approvals.approve(r, ADMIN, approvals.pending(r, ADMIN)[0]["id"])
    assert r.db.one("SELECT ts FROM punches")["ts"].endswith("08:00:00")


def test_employee_edit_keeps_old_value_until_approved():
    r = mk(); e = r.employee(1)
    d = pages.EmployeeDialog(r, e); d.phone.setText("0598"); d.save()
    assert r.employee(1)["phone"] == "0599"
    req = approvals.pending(r, ADMIN)[0]
    assert req["op"] == "emp.edit" and req["payload"]["fields"] == {"phone": "0598"} and req["old_txt"] == "0599"
    approvals.approve(r, ADMIN, req["id"])
    assert r.employee(1)["phone"] == "0598"


def test_direct_user_saves_directly():
    r = mk(dict(SUP, perms_x=""))
    d = pages.EmployeeDialog(r, r.employee(1)); d.phone.setText("0598"); d.save()
    assert r.employee(1)["phone"] == "0598" and approvals.pending(r, ADMIN) == []


def test_remind_schedule():
    t0 = 1000.0
    assert not aprui.remind_due(t0, t0, t0 + 300)
    assert aprui.remind_due(t0, t0, t0 + 601)
    assert not aprui.remind_due(t0, t0 + 601, t0 + 1200)
    assert aprui.remind_due(t0, t0 + 601, t0 + 601 + 3600)
    labels = [x for x, _ in aprui.snooze_choices()]
    assert len(labels) == 4


def _center(r, user):
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import QMainWindow
    from zkdesk import perms

    class W(QMainWindow):
        ui_call = Signal(object)
        def __init__(self):
            super().__init__(); self.repo, self.user, self.granted = r, user, perms.parse(user); self.opened = []
        def open(self, k):
            self.opened.append(k)
        def data_changed(self):
            pass
    w = W(); w.resize(1200, 800); w.show(); w.apr = aprui.Center(w); r.apr_win = w
    return w


def test_manager_card_approve_reject_later():
    r = mk(ADMIN)
    p = r.db.one("SELECT * FROM punches")
    ids = [approvals.submit(r, SUP, "punch.edit", 1, "تعديل وقت بصمة: محمد علي", "08:24", "08:0%d" % i, "سبب", {"id": p["id"], "ts": str(p["ts"])[:11] + "08:0%d:00" % i}) for i in range(3)]
    w = _center(r, ADMIN); c = w.apr
    c.poll()
    assert c.count == 3 and not c.host.mgr_wrap.isHidden() and c.host.card.req["id"] == ids[0]
    assert c.host.edges.n == 2
    c.host.card.ok_b.click()
    assert approvals.get(r, ids[0])["status"] == "approved" and c.host.card.req["id"] == ids[1]
    c.host.card.no_b.click()
    assert approvals.get(r, ids[1])["status"] == "rejected" and approvals.get(r, ids[1])["reject_reason"] == "مرفوض للاختبار"
    c.do_later(ids[2], datetime.now() + timedelta(minutes=10))
    assert c.host.mgr_wrap.isHidden() and c.count == 1
    c.poll()
    assert c.queue == [] and c.count == 1                          # مؤجّل: الجرس بيضل يعدّه
    c.host.card.show_all.emit(); assert w.opened == ["approvals"]


def test_failed_approve_keeps_request(monkeypatch):
    r = mk(ADMIN)
    rid = approvals.submit(r, SUP, "punch.edit", 1, "تعديل", "", "", "سبب", {"id": 999, "ts": "2026-01-01 08:00:00"})
    w = _center(r, ADMIN); w.apr.poll()
    pages.LAST_MSG.clear()
    assert w.apr.do_approve(rid) is False
    assert approvals.get(r, rid)["status"] == "pending" and w.apr.queue and pages.LAST_MSG


def test_requester_cards():
    r = mk(ADMIN)
    a = approvals.submit(r, SUP, "punch.add", 1, "إضافة بصمة يدوية: محمد علي", "", "17:00", "سبب", {"code": "100", "ts": "2026-01-01 17:00:00"})
    w = _center(r, SUP); c = w.apr
    c.poll()
    assert c.host.mgr_wrap.isHidden() and c.mine[a].kind == "wait"
    approvals.reject(r, ADMIN, a, "لا")
    c.poll()
    assert c.mine[a].kind == "no"
    c.mine[a].finish()
    assert a not in c.mine and approvals.mine(r, "ahmad", only_unseen=True) == []


def test_approvals_page_multi_approve():
    r = mk(ADMIN)
    p = r.db.one("SELECT * FROM punches")
    approvals.submit(r, SUP, "emp.edit", 1, "تعديل بيانات موظف: محمد علي", "0599", "0598", "سبب", {"id": 1, "fields": {"phone": "0598"}})
    approvals.submit(r, SUP, "punch.delete", 1, "حذف بصمة: محمد علي", "08:24", "", "سبب", {"id": p["id"]})
    w = _center(r, ADMIN)
    pg = aprui.ApprovalsPage(r, None, w)
    assert pg.t.rowCount() == 2
    for i in range(2):
        pg.t.item(i, 0).setCheckState(pg.t.item(i, 0).checkState().__class__.Checked)
    pg.approve_selected()
    assert pg.t.rowCount() == 0 and pg.h.rowCount() == 2
    assert r.employee(1)["phone"] == "0598" and r.db.one("SELECT COUNT(*) n FROM punches")["n"] == 0


def test_new_texts_have_english():
    from test_v100313_fit_lang import _t_literals
    AR = re.compile(r"[؀-ۿ]")
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    miss = [s for f in ("aprui", "changespage") for s in _t_literals(os.path.join(here, "zkdesk", "gui", f + ".py"))
            if AR.search(s) and AR.search(i18n.T(s, "en"))]
    assert not miss, miss[:10]
    from zkdesk import perms
    for _k, lab, _b in perms.APPROVAL_OPS:
        assert not AR.search(i18n.T(lab, "en")), lab
