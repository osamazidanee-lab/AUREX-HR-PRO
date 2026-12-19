"""101.1.0: طلبات «بموافقة المدير» من جوال المدير (الأندرويد والآيفون): القائمة، الموافقة بتطبّق التغيير فعلاً،
الرفض بسبب، «لاحقاً»، ومين ما بيقدر يقرّر بياخد 403 وما بتوصله إشعارات الطلب."""
import json
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from zkdesk import approvals, events, iphone, mobile  # noqa: E402
from tests.test_v100410_attr import PW, _call, _mgr_paired, mk, on_thread  # noqa: E402

SUP = {"username": "ahmad", "role": "custom", "perms": "employees,punch.manual,punch.edit", "perms_x": "apr.punch.edit", "full_name": "أحمد المشرف"}


def _seed(r):
    r.add_employee(code="100", name_ar="محمد علي", base_salary=450)
    day = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    r.add_punches(1, [("100", day + " 08:24:00", 0, 0)], "sync")
    p = r.db.one("SELECT * FROM punches")
    eid = r.db.one("SELECT id FROM employees WHERE code='100'")["id"]
    rid = approvals.submit(r, SUP, "punch.edit", eid, "تعديل بصمة محمد علي", "08:24", "08:00", "لم يُسجّل الموظف بصمة الدخول",
                           {"id": p["id"], "ts": p["ts"][:11] + "08:00:00"})
    return rid


def _code(fn, *a):
    try:
        return on_thread(fn, *a)[0]
    except mobile.ApiError as ex:
        return ex.status


def _get(st, pid, sec, path):
    code, _, body = on_thread(_call, st, pid, sec, "GET", path)
    assert code == 200
    return json.loads(body)


def _post(st, pid, sec, path, obj):
    code, _, body = on_thread(_call, st, pid, sec, "POST", path, json.dumps(obj).encode())
    assert code == 200
    return json.loads(body)


def _admin(r):
    r.add_user("boss", "المدير", PW, "admin", "*")
    return _mgr_paired(r, "boss")


def test_list_has_request_details():
    r = mk(); rid = _seed(r)
    st, pid, sec = _admin(r)
    out = _get(st, pid, sec, "/api/v1/approvals")
    assert out["count"] == 1 and out["undo"] is False and out["snoozed"] == []
    x = out["items"][0]
    assert x["id"] == rid and x["who"] == "أحمد المشرف" and x["title"] == "تعديل بصمة محمد علي"
    assert x["old"] == "08:24" and x["new"] == "08:00" and x["reason"] == "لم يُسجّل الموظف بصمة الدخول"
    assert x["op_label"] == "تعديل وقت بصمة" and x["created"] and x["wait_min"] == 0


def test_approve_applies_the_change_and_is_audited():
    r = mk(); rid = _seed(r)
    st, pid, sec = _admin(r)
    assert r.db.one("SELECT ts FROM punches")["ts"].endswith("08:24:00")
    out = _post(st, pid, sec, "/api/v1/approvals/%d" % rid, {"action": "approve"})
    assert out["ok"] and out["status"] == "approved" and out["undo"] is False
    assert r.db.one("SELECT ts FROM punches")["ts"].endswith("08:00:00")
    req = approvals.get(r, rid)
    assert req["status"] == "approved" and req["decided_by"] == "boss"
    whats = [a["what"] for a in r.db.q("SELECT what FROM audit ORDER BY id")]
    assert any("موافقة على طلب الموافقة #%d" % rid in w for w in whats)
    assert _get(st, pid, sec, "/api/v1/approvals")["count"] == 0
    again = _post(st, pid, sec, "/api/v1/approvals/%d" % rid, {"action": "reject"})     # ضغطة متأخرة من إشعار قديم
    assert again["already"] and again["status"] == "approved"


def test_reject_with_reason_changes_nothing():
    r = mk(); rid = _seed(r)
    st, pid, sec = _admin(r)
    out = _post(st, pid, sec, "/api/v1/approvals/%d" % rid, {"action": "reject", "reason": "وقت الدخول مسجّل في الكاميرا"})
    assert out["status"] == "rejected"
    assert r.db.one("SELECT ts FROM punches")["ts"].endswith("08:24:00")
    assert approvals.get(r, rid)["reject_reason"] == "وقت الدخول مسجّل في الكاميرا"


def test_snooze_moves_request_to_later_for_this_manager_only():
    r = mk(); rid = _seed(r)
    st, pid, sec = _admin(r)
    out = _post(st, pid, sec, "/api/v1/approvals/%d" % rid, {"action": "snooze", "when": "10m"})
    assert out["ok"] and out["snoozed_until"] > datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lst = _get(st, pid, sec, "/api/v1/approvals")
    assert lst["count"] == 0 and [x["id"] for x in lst["snoozed"]] == [rid] and lst["snoozed"][0]["snoozed_until"]
    assert approvals.get(r, rid)["status"] == "pending"
    for w in ("1h", "shift", "tomorrow"):
        assert _post(st, pid, sec, "/api/v1/approvals/%d" % rid, {"action": "snooze", "when": w})["ok"]
    assert _code(_call, st, pid, sec, "POST", "/api/v1/approvals/%d" % rid, json.dumps({"action": "snooze", "when": "never"}).encode()) == 400
    assert _code(_call, st, pid, sec, "POST", "/api/v1/approvals/%d" % rid, json.dumps({"action": "boom"}).encode()) == 400
    assert _code(_call, st, pid, sec, "POST", "/api/v1/approvals/99999", json.dumps({"action": "approve"}).encode()) == 404


def test_user_who_cannot_decide_gets_403_and_sees_nothing():
    r = mk(); rid = _seed(r)
    r.add_user("rana", "رنا", PW, "custom", "reports,dbsettings,leaves,leaves.approve")
    st, pid, sec = _mgr_paired(r, "rana")
    assert _get(st, pid, sec, "/api/v1/approvals")["items"] == []
    assert _code(_call, st, pid, sec, "POST", "/api/v1/approvals/%d" % rid, json.dumps({"action": "approve"}).encode()) == 403
    assert _code(_call, st, pid, sec, "POST", "/api/v1/approvals/%d" % rid, json.dumps({"action": "snooze", "when": "1h"}).encode()) == 403
    assert approvals.get(r, rid)["status"] == "pending" and r.db.one("SELECT ts FROM punches")["ts"].endswith("08:24:00")
    # حدث «طلب موافقة جديد» ما بيوصل لجوالها حتى مع صلاحية «server»
    ev = _get(st, pid, sec, "/api/v1/events?since=0")["events"]
    assert not [e for e in ev if e["kind"] == "approvals"]


def test_requester_cannot_decide_own_request_from_phone():
    r = mk(); rid = _seed(r)
    r.add_user("ahmad", "أحمد المشرف", PW, "custom", "employees,punch.manual,punch.edit")
    st, pid, sec = _mgr_paired(r, "ahmad")
    assert _code(_call, st, pid, sec, "POST", "/api/v1/approvals/%d" % rid, json.dumps({"action": "approve"}).encode()) == 403


def test_named_approver_can_decide_and_gets_event():
    r = mk(); r.add_user("rana", "رنا", PW, "custom", "reports,punch.manual")
    approvals.set_approvers(r, "ahmad", ["rana"])
    rid = _seed(r)
    st, pid, sec = _mgr_paired(r, "rana")
    ev = [e for e in _get(st, pid, sec, "/api/v1/events?since=0")["events"] if e["kind"] == "approvals"]
    assert len(ev) == 1 and ev[0]["ref"] == rid and ev[0]["title"] == "طلب موافقة جديد"
    assert _post(st, pid, sec, "/api/v1/approvals/%d" % rid, {"action": "approve"})["status"] == "approved"
    assert not [e for e in _get(st, pid, sec, "/api/v1/events?since=0")["events"] if e["kind"] == "approvals"]   # تم البت: ما بيرجع


def test_phone_without_linked_account_is_refused():
    r = mk(); rid = _seed(r)
    st, pid, sec = _mgr_paired(r, None)
    assert _code(_call, st, pid, sec, "GET", "/api/v1/approvals") == 403
    assert _code(_call, st, pid, sec, "POST", "/api/v1/approvals/%d" % rid, json.dumps({"action": "approve"}).encode()) == 403


def test_events_kind_not_leaked_by_permission_filter():
    r = mk()
    events.push(r, "approvals", "طلب موافقة جديد", "x", ref=1)
    events.push(r, "server", "SQL متوقف")
    assert [e["kind"] for e in events.since(r, 0, ["server", "security", "devices"])] == ["server"]
    assert events.since(r, 0)[0]["ref"] == 1


# ------------------------------------------------------------------ الآيفون (Safari)
def test_iphone_lists_decides_and_gets_push(monkeypatch):
    from tests.test_v100540_iphone import enroll, mk as imk
    from zkdesk import iphone_web
    r = imk(); st = iphone.State(r)
    s, fid, tok = enroll(r, st)
    rec = list(iphone.devices(r).values())[0]
    acct = mobile.dev_account(r, {"account": "boss"})
    _, state = iphone.push_items(r, rec, acct)                    # أول دورة: بيحفظ الحالة بلا إشعارات
    rec.update(state)
    eid = r.db.one("SELECT id FROM employees")["id"]
    day = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    r.add_punches(1, [(r.employee(eid)["code"], day + " 16:02:00", 1, 1)], "sync")
    p = r.db.one("SELECT * FROM punches")
    rid = approvals.submit(r, SUP, "punch.edit", eid, "تعديل بصمة أحمد", "16:02", "17:30", "نسي يبصم", {"id": p["id"], "ts": day + " 17:30:00"})
    items, state = iphone.push_items(r, rec, acct)
    apr = [x for x in items if x["tag"] == "apr:%d" % rid]
    assert apr and apr[0]["url"] == "/#apr/%d" % rid and "تعديل وقت بصمة" in apr[0]["title"] and "من 16:02 إلى 17:30" in apr[0]["body"]
    rec.update(state)
    assert not [x for x in iphone.push_items(r, rec, acct)[0] if x["tag"].startswith("apr:")]    # مرة وحدة بس
    assert not [x for x in items if x["title"] == "طلب موافقة جديد"]                            # الحدث العام ما بيتكرر
    c, j = s.req("GET", "/api/m/approvals")
    assert c == 200 and j["items"][0]["id"] == rid and j["items"][0]["new"] == "17:30"
    c, j = s.req("POST", "/api/m/approvals/%d" % rid, {"action": "approve"})
    assert c == 200 and j["status"] == "approved"
    assert r.db.one("SELECT ts FROM punches WHERE id=?", (p["id"],))["ts"].endswith("17:30:00")
    assert "approvals" in iphone.ALLOWED and "aprView" in iphone_web.JS and "بعد 10 دقائق" in iphone_web.JS


def test_iphone_snoozed_request_notifies_again_when_due():
    from tests.test_v100540_iphone import enroll, mk as imk
    r = imk(); st = iphone.State(r)
    enroll(r, st)
    rec = list(iphone.devices(r).values())[0]
    acct = mobile.dev_account(r, {"account": "boss"})
    rec.update(iphone.push_items(r, rec, acct)[1])
    rid = approvals.submit(r, SUP, "emp.active", 0, "إيقاف موظف", "نشط", "موقوف", "انتهى العقد", {"ids": [1], "flag": False})
    items, state = iphone.push_items(r, rec, acct); rec.update(state)
    assert [x for x in items if x["tag"] == "apr:%d" % rid]
    approvals.snooze(r, "boss", rid, minutes=10)
    items, state = iphone.push_items(r, rec, acct); rec.update(state)
    assert not [x for x in items if x["tag"].startswith("apr:")]
    approvals.snooze(r, "boss", rid, until=datetime.now() - timedelta(minutes=1))        # انتهى التأجيل
    items, _ = iphone.push_items(r, rec, acct)
    assert [x for x in items if x["tag"] == "apr:%d" % rid]
