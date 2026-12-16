"""100.41.0 — نسبة التعديلات للفاعل الحقيقي: جوال المدير (اسم الحساب المربوط + «جوال · الجهاز · العنوان»)،
جوال الموظف («موظف: رقمه»)، تيليجرام («تيليجرام: @اللي ضغط»)، والمهام الآلية («النظام» + اسم المهمة) —
وكله والمستخدم «desk» فاتح البرنامج على الكمبيوتر، والخوادم شغّالة بخيوط تانية."""
import json
import os
import sys
import threading
import time
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from zkdesk import automation, changelog, hrx, mobile, otreq, phonebox, schema, tgreq, zkdevice
from zkdesk.repo import SYSTEM_ACTOR, Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))
DESK = "desk"
PW = "Str0ng!Passw0rd#x"


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY); r.add_shift("ص")
    r.set_setting("mobile_enabled", "1"); r.set_setting("mgr_pair_account", "0"); r.set_setting("pair_vcode", "0")
    r.actor = DESK                                       # مستخدم سطح المكتب الفاتح البرنامج
    return r


def on_thread(fn, *a, **kw):
    """يشغّل fn على خيط تاني (زي خيوط الخادم) ويرجع نتيجتها أو يرمي خطأها."""
    out = {}

    def run():
        try:
            out["v"] = fn(*a, **kw)
        except BaseException as ex:                      # noqa: BLE001
            out["e"] = ex
    t = threading.Thread(target=run); t.start(); t.join(30)
    if "e" in out:
        raise out["e"]
    return out.get("v")


def rows(r, **flt):
    return r.change_page(flt or None, 0, 200)


def last_id(r):
    return int((r.db.one("SELECT MAX(id) AS m FROM change_log") or {}).get("m") or 0)


def audits(r):
    return r.db.q("SELECT usr, what FROM audit ORDER BY id")


def _emp(r, code="7", name="سارة"):
    return r.add_employee(code=code, name_ar=name, hourly_rate=10, salary_type="hourly")


# ---------------------------------------------------------------- جوال المدير
def _mgr_paired(r, user, ip="192.168.1.5"):
    st = mobile.State(r)
    code = st.new_code()
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps({"code": code, "vcode": st.vcode, "name": "جوال سارة", "dev": "abc",
                                                                        "cert": mobile.CERT_APP_SHA256}).encode(), {}, ip)[2])
    with st.lock:
        st.pending[out["pair_id"]]["user"] = user
    assert st.decide(out["pair_id"], True)
    res = json.loads(mobile.handle(st, "POST", "/api/v1/pair/status", json.dumps(out).encode(), {}, ip)[2])
    return st, res["device_id"], res["secret"]


def _call(st, did, secret, method, path, body=b"", ip="192.168.1.5", emp=False):
    ts = int(time.time()); nonce = os.urandom(8).hex()
    h = {("X-EmpDevice" if emp else "X-Device"): did, "X-Ts": str(ts), "X-Nonce": nonce, "X-Sig": mobile.sign(secret, method, path, ts, nonce, body)}
    return mobile.handle(st, method, path, body, h, ip)


def test_manager_phone_approval_recorded_as_linked_account_and_phone():
    r = mk(); eid = _emp(r)
    r.add_user("hala", "Hala", PW, "custom", "leaves,leaves.approve")
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    r.add_leave(eid, "annual", tomorrow, tomorrow, "سفر", by="seed")
    lid = r.leaves(eid)[0]["id"]
    st, did, sec = _mgr_paired(r, "hala"); mark = last_id(r)
    out = on_thread(_call, st, did, sec, "POST", "/api/v1/inbox/leaves/%d" % lid, json.dumps({"action": "approve"}).encode(), "10.0.0.44")
    assert out[0] == 200 and r.leaves(eid)[0]["status"] == "approved"
    row = rows(r, entity="leave")[0]
    assert row["field"] == "حالة الإجازة" and row["usr"] == "hala"
    assert row["pc"] == "جوال · جوال سارة · 10.0.0.44"
    assert audits(r)[-1]["usr"] == "hala"                              # سطر التدقيق كمان (كان «mobile»)
    assert {x["usr"] for x in rows(r) if x["id"] > mark} == {"hala"}


def test_manager_phone_without_account_and_manual_punch():
    r = mk(); eid = _emp(r)
    st, did, sec = _mgr_paired(r, None)
    devs = st.devices(); devs[did]["perms"] = [k for k, _ in mobile.MGR_PERMS]; st._save(devs)
    now = datetime.now() - timedelta(minutes=5)
    body = json.dumps({"emp_id": eid, "day": now.date().isoformat(), "time": now.strftime("%H:%M"), "kind": "in"}).encode()
    assert on_thread(_call, st, did, sec, "POST", "/api/v1/punch", body, "10.0.0.7")[0] == 200
    row = rows(r, entity="punch")[0]
    assert row["usr"] == "جوال: جوال سارة" and row["pc"] == "جوال · جوال سارة · 10.0.0.7"


def test_manager_phone_loan_overtime_swap_and_fix_decisions():
    r = mk(); r.set_setting("ot_approval", "1"); eid = _emp(r); e = r.employee(eid)
    r.add_user("boss", "Boss", PW, "admin", "*")
    st, did, sec = _mgr_paired(r, "boss")
    hrx.add_loan_request(r, eid, 300, 3, "x"); nid = hrx.loan_requests(r)[0]["id"]
    oid = otreq.add(r, e, date.today(), 2)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    phonebox.add_swap(r, e, "أحمد", tomorrow, ""); sid = phonebox.swaps(r, "pending")[0]["id"]
    phonebox.add_fix(r, e, date.today().isoformat(), "08:00", "in", "نسيت"); fid = phonebox.fixes(r, "pending")[0]["id"]
    mark = last_id(r)
    for kind, i in (("loans", nid), ("ots", oid), ("swaps", sid), ("fixes", fid)):
        code = on_thread(_call, st, did, sec, "POST", "/api/v1/inbox/%s/%d" % (kind, i), json.dumps({"action": "approve"}).encode())[0]
        assert code == 200, kind
    got = [x for x in rows(r) if x["id"] > mark]
    assert {x["entity"] for x in got} >= {"loan", "ot", "shift", "punch"}
    assert {x["usr"] for x in got} == {"boss"} and {x["pc"] for x in got} == {"جوال · جوال سارة · 192.168.1.5"}


# ---------------------------------------------------------------- جوال الموظف
def _emp_device(r, st, eid, did="ee11", secret="sek-emp"):
    devs = st.emp_devices()
    devs[did] = {"emp_id": eid, "name": "Redmi 12", "dev": "", "created": "", "last_seen": "", "ip": "", "active": True}
    st._save_emp(devs); r.set_secret("medev_" + did, secret)
    return did, secret


def test_employee_self_service_recorded_as_employee_code():
    r = mk(); eid = _emp(r, "315")
    st = mobile.State(r); did, sec = _emp_device(r, st, eid)
    a = (date.today() + timedelta(days=3)).isoformat()
    body = json.dumps({"kind": "annual", "start": a, "end": a, "note": "x"}).encode()
    assert on_thread(_call, st, did, sec, "POST", "/api/v1/checkin/leave", body, "192.168.1.9", True)[0] == 200
    row = rows(r, entity="leave")[0]
    assert row["field"] == "إضافة إجازة" and row["usr"] == "موظف: 315" and row["pc"] == "جوال · Redmi 12 · 192.168.1.9"
    assert audits(r)[-1]["usr"] == "موظف: 315"


def test_request_without_auth_never_falls_back_to_desktop_user():
    r = mk(); st = mobile.State(r)
    with pytest.raises(mobile.ApiError):
        on_thread(mobile.handle, st, "POST", "/api/v1/checkin/leave", b"{}", {}, "10.0.0.9")
    with st.repo.acting("جوال", "جوال · 10.0.0.9"):          # نفس ما بيعمله handle قبل التحقق
        assert st.repo._who("") == "جوال"


# ---------------------------------------------------------------- تيليجرام
def test_telegram_button_recorded_as_presser():
    r = mk(); eid = _emp(r)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    r.add_leave(eid, "annual", tomorrow, tomorrow, "", by="seed"); lid = r.leaves(eid)[0]["id"]
    cb = {"id": "1", "from": {"id": 5, "username": "omar_hr"}, "message": {"chat": {"id": 5}}, "data": "ap:L:%d" % lid}
    assert on_thread(tgreq.on_callback, r, {"token": "T", "chat": "5"}, cb, lambda q: b'{"ok":true}') == 1
    row = rows(r, entity="leave")[0]
    assert row["usr"] == "تيليجرام: @omar_hr" and row["pc"] == "تيليجرام"
    assert audits(r)[-1]["usr"] == "تيليجرام: @omar_hr"


def test_telegram_employee_request_recorded_as_employee():
    r = mk(); eid = _emp(r, "42"); r.set_setting("tg_emp_requests", "1")
    r.set_setting("tg_links", json.dumps({"55": eid}))
    tgreq._set_state(r, "55", {"step": "leave_start", "kind": "annual", "days": 1})
    m = {"chat": {"id": 55, "type": "private"}, "text": "غداً"}
    assert on_thread(tgreq.on_message, r, {"token": "T", "chat": "900"}, m, lambda q: b'{"ok":true}') == 1
    row = rows(r, entity="leave")[0]
    assert row["field"] == "إضافة إجازة" and row["usr"] == "موظف: 42" and row["pc"] == "تيليجرام"


# ---------------------------------------------------------------- المهام الآلية
def test_automation_device_pull_recorded_as_system_with_job(monkeypatch):
    r = mk()
    r.save_device(None, "مدخل", "10.0.0.1"); r.save_device(None, "مخرج", "10.0.0.2")     # جهازين = خيوط السحب المتوازي

    def fake_collect(repo, dev, limit=0, factory=None):
        repo.add_employee(code="9%d" % dev["id"], name_ar="من الجهاز %d" % dev["id"])     # موظف جديد انسحب من الجهاز
        return {"new": 0, "kinds": {}}
    monkeypatch.setattr(zkdevice, "collect", fake_collect)
    monkeypatch.setattr(automation, "DEFAULT_ON", True)
    on_thread(automation.tick, r, now=datetime(2026, 12, 13, 8, 0))
    got = rows(r, entity="emp")
    assert len(got) == 2
    assert {x["usr"] for x in got} == {SYSTEM_ACTOR} and {x["pc"] for x in got} == {"النظام · السحب التلقائي من الأجهزة"}


def test_job_helper_and_desktop_pull_keeps_desktop_user(monkeypatch):
    r = mk(); r.save_device(None, "مدخل", "10.0.0.1"); r.save_device(None, "مخرج", "10.0.0.2")
    monkeypatch.setattr(zkdevice, "collect", lambda repo, dev, limit=0, factory=None: repo.add_employee(code="8%d" % dev["id"], name_ar="x") and {"new": 0, "kinds": {}})
    automation.sync_all(r)                                # «سحب الآن» من الكمبيوتر = المستخدم نفسه
    assert {x["usr"] for x in rows(r, entity="emp")} == {DESK}
    with automation.job(r, "docs"):
        r.log_change("", "emp", 0, 0, "x", "", "y")
    assert rows(r)[0]["usr"] == SYSTEM_ACTOR and rows(r)[0]["pc"] == "النظام · تنبيهات الوثائق"


def test_server_view_on_worker_thread_never_uses_desktop_user():
    r = mk(); sv = mobile.unscoped(r)
    on_thread(sv.log_change, "", "emp", 0, 0, "بلا فاعل", "", "1")
    on_thread(sv.audit, "", "سطر بلا فاعل")
    assert rows(r)[0]["usr"] == SYSTEM_ACTOR and audits(r)[-1]["usr"] == SYSTEM_ACTOR
    sv.log_change("", "emp", 0, 0, "من الواجهة", "", "1")      # خيط الواجهة نفسه: مستخدم البرنامج
    assert rows(r)[0]["usr"] == DESK


# ---------------------------------------------------------------- الخيوط
def test_acting_is_per_thread_under_concurrency():
    r = mk(); eid = _emp(r); mark = last_id(r)
    start = threading.Barrier(3); errs = []

    def worker(who, pc):
        try:
            with r.acting(who, pc):
                start.wait(5)
                for i in range(40):
                    r.log_change("", "emp", eid, eid, "f", str(i), who)
                    if i % 7 == 0:
                        time.sleep(0.001)
                    assert r.acting_now() == (who, pc)
        except Exception as ex:                          # noqa: BLE001
            errs.append(ex)
    ts = [threading.Thread(target=worker, args=("hala", "جوال · A · 10.0.0.1")), threading.Thread(target=worker, args=("تيليجرام: @x", "تيليجرام"))]
    for t in ts:
        t.start()
    start.wait(5)
    r.log_change("", "emp", eid, eid, "desk-edit", "", "1")        # الكمبيوتر بنفس الوقت
    for t in ts:
        t.join(30)
    assert not errs
    got = [x for x in rows(r) if x["id"] > mark]
    assert len(got) == 81
    for x in got:
        if x["field"] == "desk-edit":
            assert x["usr"] == DESK and x["pc"] == changelog.pc_name()[:80]
        else:
            assert x["usr"] == x["new_val"]                              # كل خيط كتب اسمه هو
            assert x["pc"] == {"hala": "جوال · A · 10.0.0.1", "تيليجرام: @x": "تيليجرام"}[x["usr"]]
    assert r.acting_now() == ("", "")
    assert r.change_verify()["ok"]


def test_acting_nests_restores_and_carries_to_new_threads():
    r = mk()
    with r.acting("a", "pc-a"):
        with r.acting("b"):
            assert r.acting_now() == ("b", "pc-a")
        assert r.acting_now() == ("a", "pc-a")
        assert on_thread(r.carry(r.acting_now)) == ("a", "pc-a")
        assert on_thread(r.acting_now) == ("", "")
    assert r.acting_now() == ("", "")
    r.set_acting("leak")                                 # برّا أي بلوك: ما بيعمل شي
    assert r.acting_now() == ("", "")
    with r.acting(""):                                   # فاعل فاضي = النظام (مش مستخدم البرنامج)
        assert r._who("") == SYSTEM_ACTOR


def test_livesync_still_quiet_for_phone_checkins_with_real_actor():
    from zkdesk.gui import livesync
    assert not livesync.row_matters({"usr": "موظف: 315", "what": "تسجيل بصمة عبر صفحة الجوال: سارة"}, "payroll")
    assert not livesync.row_matters({"usr": "جوال", "what": "دخول لوحة المدير على الجوال: x"}, "payroll")
    assert livesync.row_matters({"usr": "موظف: 315", "what": "طلب إجازة من جوال الموظف: سارة"}, "leaves")
