"""100.39.1 — فحص شامل: صلاحيات جوال المدير وتيليجرام، والحسابات والقاعدة."""
import json, os, sys
from datetime import date

sys.path.insert(0, os.path.dirname(__file__))
from test_mobile import mk, call
from zkdesk import mobile, otreq, hrx, tgreq


def _paired(repo, user):
    st = mobile.State(repo)
    code = st.new_code()
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps({"code": code, "vcode": st.vcode, "name": "p", "dev": "abc", "cert": mobile.CERT_APP_SHA256}).encode(), {}, "192.168.1.5")[2])
    with st.lock:
        st.pending[out["pair_id"]]["user"] = user
    assert st.decide(out["pair_id"], True)
    r = json.loads(mobile.handle(st, "POST", "/api/v1/pair/status", json.dumps(out).encode(), {}, "192.168.1.5")[2])
    return st, r["device_id"], r["secret"]


def st_of(st, did, sec, *a):
    try:
        return call(st, did, sec, *a)[0]
    except mobile.ApiError as ex:
        return ex.status


def _setup():
    repo = mk(); repo.set_setting("ot_approval", "1")
    eid = repo.add_employee(code="7", name_ar="سارة", hourly_rate=10, salary_type="hourly")
    uid = repo.add_user("leaveboss", "Leave Boss", "Str0ng!Passw0rd#x", "custom", "leaves,leaves.approve",
                        {"perms_x": "-act.overtime.approve,-act.loans.approve"})
    return repo, eid, uid


def test_phone_cannot_approve_what_account_cannot():
    repo, eid, uid = _setup()
    st, did, sec = _paired(repo, "leaveboss")
    rid = otreq.add(repo, repo.employee(eid), date.today(), 8)
    hrx.add_loan_request(repo, eid, 500, 2, "x"); lid = hrx.loan_requests(repo)[0]["id"]
    b = json.dumps({"action": "approve"}).encode()
    for kind, i in (("ots", rid), ("loans", lid)):
        assert st_of(st, did, sec, "POST", "/api/v1/inbox/%s/%d" % (kind, i), b) == 403
    assert otreq.get(repo, rid)["status"] == "pending" and hrx.loan_requests(repo, "approved") == []
    box = json.loads(call(st, did, sec, "GET", "/api/v1/inbox")[2])
    assert box["ots"] == [] and box["loans"] == []


def test_phone_stops_when_account_disabled_or_deleted():
    repo, eid, uid = _setup()
    st, did, sec = _paired(repo, "leaveboss")
    assert st_of(st, did, sec, "GET", "/api/v1/inbox") == 200
    repo.db.x("UPDATE users SET active=0 WHERE id=?", (uid,))
    assert st_of(st, did, sec, "GET", "/api/v1/inbox") == 403
    repo.db.x("UPDATE users SET active=1, perms='reports' WHERE id=?", (uid,))
    assert st_of(st, did, sec, "GET", "/api/v1/inbox") == 403        # ما عاد عنده اعتماد إجازات
    repo.db.x("DELETE FROM users WHERE id=?", (uid,))
    assert st_of(st, did, sec, "GET", "/api/v1/inbox") == 403


def test_telegram_group_member_cannot_approve():
    repo, eid, _ = _setup()
    rid = otreq.add(repo, repo.employee(eid), date.today(), 4)
    conf = {"token": "T", "chat": "-100555"}

    def op_status(status):
        return lambda q: (b'{"ok":true,"result":{"status":"%s"}}' % status.encode()) if "getChatMember" in q.full_url else b'{"ok":true}'
    cb = {"id": "1", "from": {"id": 999, "username": "member"}, "message": {"chat": {"id": -100555}}, "data": "ap:O:%d" % rid}
    assert tgreq.on_callback(repo, conf, cb, op_status("member")) == 0
    assert otreq.get(repo, rid)["status"] == "pending"
    assert tgreq.on_callback(repo, conf, cb, op_status("administrator")) == 1
    r = otreq.get(repo, rid)
    assert r["status"] == "approved" and "member" in r["decided_by"]


def test_telegram_private_chat_still_works():
    repo, eid, _ = _setup()
    rid = otreq.add(repo, repo.employee(eid), date.today(), 4)
    cb = {"id": "1", "from": {"id": 5}, "message": {"chat": {"id": 5}}, "data": "rj:O:%d" % rid}
    assert tgreq.on_callback(repo, {"token": "T", "chat": "5"}, cb, lambda q: b'{"ok":true}') == 1
    assert otreq.get(repo, rid)["status"] == "rejected"
