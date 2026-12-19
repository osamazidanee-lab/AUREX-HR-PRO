"""101.1.0 — «بموافقة المدير»: العملية بتنحفظ طلب، القيمة القديمة بتضل لحد القرار، الموافقة بتطبّقها فعلاً،
الرفض ما بيغيّر شي، صاحب الطلب ما بيعتمد طلبه، والتأجيل بيخبي الطلب عن هالمدير بس لوقت محدد."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta

import pytest

from zkdesk import approvals, perms, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))
ADMIN = {"username": "admin", "role": "admin", "perms": "*", "full_name": "أسامة"}
SUP = {"username": "ahmad", "role": "custom", "perms": "employees,punch.manual", "perms_x": "apr.punch.edit,apr.punch.add", "full_name": "أحمد"}
RANA = {"username": "rana", "role": "custom", "perms": "employees,users,punch.manual", "perms_x": "", "full_name": "رنا"}


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY); r.actor = "admin"; return r


def _seed(r):
    r.add_employee(code="100", name_ar="محمد علي", base_salary=450)
    day = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    r.add_punches(1, [("100", day + " 08:24:00", 0, 0)], "sync")
    return r.db.one("SELECT * FROM punches")


def test_modes_from_perms():
    g = perms.parse(SUP)
    assert perms.op_mode(g, "punch.edit") == "approval" and perms.op_mode(g, "punch.delete") == "direct"
    assert perms.op_mode(g, "emp.edit") == "denied" and perms.op_mode(perms.parse(ADMIN), "punch.edit") == "direct"
    assert "apr.punch.add" in perms.encode(g)[1]


def test_edit_waits_then_applies_on_approve():
    r = mk(); p = _seed(r)
    with pytest.raises(ValueError):
        approvals.submit(r, SUP, "punch.edit", 1, "تعديل بصمة", "08:24", "08:00", "", {"id": p["id"], "ts": p["ts"][:11] + "08:00"})
    rid = approvals.submit(r, SUP, "punch.edit", 1, "تعديل بصمة محمد علي", "08:24", "08:00", "نسي يبصم", {"id": p["id"], "ts": p["ts"][:11] + "08:00"})
    assert r.db.one("SELECT ts FROM punches")["ts"].endswith("08:24:00")
    assert [x["id"] for x in approvals.pending(r, ADMIN)] == [rid] and approvals.pending(r, SUP) == []
    with pytest.raises(ValueError):
        approvals.approve(r, SUP, rid)                          # ما بيعتمد طلبه
    approvals.approve(r, ADMIN, rid)
    assert r.db.one("SELECT ts FROM punches")["ts"].endswith("08:00:00")
    req = approvals.get(r, rid)
    assert req["status"] == "approved" and req["decided_by"] == "admin"
    assert [x["id"] for x in approvals.mine(r, "ahmad", only_unseen=True)] == [rid]
    approvals.mark_seen(r, rid, "ahmad")
    assert approvals.mine(r, "ahmad", only_unseen=True) == []
    with pytest.raises(ValueError):
        approvals.approve(r, ADMIN, rid)


def test_reject_changes_nothing_and_keeps_reason():
    r = mk(); p = _seed(r)
    rid = approvals.submit(r, SUP, "punch.delete", 1, "حذف بصمة", "08:24", "", "مكررة", {"id": p["id"]})
    approvals.reject(r, ADMIN, rid, "البصمة صحيحة")
    assert r.db.one("SELECT COUNT(*) n FROM punches")["n"] == 1
    req = approvals.get(r, rid)
    assert req["status"] == "rejected" and req["reject_reason"] == "البصمة صحيحة"


def test_manual_add_and_employee_edit():
    r = mk(); _seed(r)
    day = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    a = approvals.submit(r, SUP, "punch.add", 1, "بصمة يدوية", "", day + " 17:00", "نسي يبصم خروج", {"code": "100", "ts": day + " 17:00:00", "punch": 1})
    e = approvals.submit(r, SUP, "emp.edit", 1, "تعديل الهاتف", "", "0599", "رقم جديد", {"id": 1, "fields": {"name_en": "Mohammad"}, "labels": {"name_en": "الاسم بالإنجليزي"}, "old": {"name_en": ""}})
    approvals.approve(r, ADMIN, a); approvals.approve(r, ADMIN, e)
    assert r.db.one("SELECT COUNT(*) n FROM punches")["n"] == 2
    assert r.db.one("SELECT name_en FROM employees WHERE id=1")["name_en"] == "Mohammad"


def test_failed_apply_keeps_request_pending():
    r = mk(); _seed(r)
    rid = approvals.submit(r, SUP, "punch.edit", 1, "تعديل", "", "", "سبب", {"id": 999, "ts": "2026-01-01 08:00"})
    with pytest.raises(ValueError):
        approvals.approve(r, ADMIN, rid)
    assert approvals.get(r, rid)["status"] == "pending"


def test_named_approver_and_snooze():
    r = mk(); p = _seed(r)
    rid = approvals.submit(r, SUP, "punch.edit", 1, "تعديل", "", "", "سبب", {"id": p["id"], "ts": p["ts"][:11] + "08:01"})
    assert approvals.pending(r, RANA) == []
    approvals.set_approvers(r, "ahmad", ["rana", "admin"])
    assert approvals.approvers(r, "ahmad") == ["rana", "admin"]
    assert [x["id"] for x in approvals.pending(r, RANA)] == [rid]
    now = datetime.now()
    approvals.snooze(r, "rana", rid, 10)
    assert approvals.pending(r, RANA, include_snoozed=False, now=now) == []
    assert len(approvals.pending(r, RANA, include_snoozed=False, now=now + timedelta(minutes=11))) == 1
    assert len(approvals.pending(r, ADMIN, include_snoozed=False)) == 1        # التأجيل لرنا بس


def test_cancel_by_requester():
    r = mk(); p = _seed(r)
    rid = approvals.submit(r, SUP, "punch.delete", 1, "حذف", "", "", "سبب", {"id": p["id"]})
    approvals.cancel(r, rid, "ahmad")
    assert approvals.get(r, rid)["status"] == "cancelled" and approvals.pending(r, ADMIN) == []


def test_double_approve_applies_once():
    r = mk(); _seed(r)
    day = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    rid = approvals.submit(r, SUP, "punch.add", 1, "بصمة", "", "", "سبب", {"code": "100", "ts": day + " 17:00:00", "punch": 1})
    r.db.x("UPDATE approval_requests SET status='approving' WHERE id=?", (rid,))      # مدير تاني حجزه
    with pytest.raises(ValueError):
        approvals.approve(r, ADMIN, rid)
    assert r.db.one("SELECT COUNT(*) n FROM punches")["n"] == 1


def test_approver_needs_scope_and_permission():
    r = mk(); p = _seed(r)
    d5 = r.add_department("المبيعات"); d7 = r.add_department("المحاسبة")
    r.db.x("UPDATE employees SET dept_id=?", (d5,))
    rid = approvals.submit(r, SUP, "punch.edit", 1, "تعديل", "", "", "سبب", {"id": p["id"], "ts": p["ts"][:11] + "08:01"})
    approvals.set_approvers(r, "ahmad", ["rana"])
    assert approvals.pending(r, dict(RANA, perms="employees,users")) == []     # بدون صلاحية البصمات
    rana2 = dict(RANA, dept_scope=str(d7))
    assert approvals.pending(r, rana2) == []                                  # الموظف مش بقسمها
    rana3 = dict(rana2, dept_scope="%d,%d" % (d5, d7))
    assert [x["id"] for x in approvals.pending(r, rana3)] == [rid]


def test_request_values_are_encrypted_at_rest(tmp_path):
    """5.1: قيم الطلب (القديمة والجديدة والحمولة) لا تُحفظ نصاً مكشوفاً بقاعدة البيانات."""
    from zkdesk import approvals, schema
    from zkdesk.repo import Repo
    from zkdesk.sqlsrv import Db
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    rid = approvals.submit(r, {"username": "rana", "full_name": "رنا"}, "emp.edit", 0, "تعديل", "1000", "987654321",
                           "سبب", {"fields": {"iban": "JO99SECRET"}})
    raw = dict(db.q("SELECT * FROM approval_requests WHERE id=?", (rid,))[0])
    blob = " ".join(str(v) for v in raw.values())
    assert "987654321" not in blob and "JO99SECRET" not in blob and "1000" not in raw["old_txt"]
    got = approvals.get(r, rid)
    assert got["new_txt"] == "987654321" and got["old_txt"] == "1000" and got["payload"]["fields"]["iban"] == "JO99SECRET"
