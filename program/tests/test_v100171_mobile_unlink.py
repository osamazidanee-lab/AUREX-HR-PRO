"""100.17.1: «إلغاء الربط» لجوال المدير وجوال الحضور يبقى ملغى حتى لو كان الجوال يتصل في نفس اللحظة."""
import time
import pytest

from zkdesk import mobile, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db


def _state():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    st = mobile.State(r)
    devs = {"aa11": {"name": "جوال المدير", "dev": "SM-A55", "created": "", "last_seen": "", "ip": "", "active": True}}
    st._save(devs); r.set_secret("mdev_aa11", "sek")
    edevs = {"bb22": {"emp_id": 1, "name": "سارة", "dev": "", "created": "", "last_seen": "", "ip": "", "active": True}}
    st._save_emp(edevs); r.set_secret("medev_bb22", "sek2")
    return r, st


def _hdr(st, did, secret, emp=False):
    ts = int(st.now()); nonce = "n%012d" % int(time.time() * 1e6)
    return {("X-EmpDevice" if emp else "X-Device"): did, "X-Ts": str(ts), "X-Nonce": nonce, "X-Sig": mobile.sign(secret, "GET", "/x", ts, nonce, b"")}


@pytest.mark.parametrize("emp", [False, True])
def test_revoke_during_request_stays_revoked(emp):
    r, st = _state(); did, sec = ("bb22", "sek2") if emp else ("aa11", "sek")
    load = st.emp_devices if emp else st.devices
    real_sign = mobile.sign; calls = []

    def sign_then_revoke(*a, **k):                     # المدير يضغط «إلغاء الربط» أثناء معالجة طلب الجوال
        out = real_sign(*a, **k)
        if not calls:
            (st.revoke_emp if emp else st.revoke)(did)
        calls.append(1); return out
    h = _hdr(st, did, sec, emp)
    mobile.sign = sign_then_revoke
    try:
        with pytest.raises(mobile.ApiError) as ex:
            (st.verify_emp if emp else st.verify)("GET", "/x", h, b"", "10.0.0.5")
    finally:
        mobile.sign = real_sign
    assert ex.value.status == 410
    assert load()[did]["active"] is False                                       # لم يرجع مربوطاً
    with pytest.raises(mobile.ApiError) as ex2:                                 # الطلبات التالية: «أُلغي الربط» بوضوح
        (st.verify_emp if emp else st.verify)("GET", "/x", _hdr(st, did, sec, emp), b"", "10.0.0.5")
    assert ex2.value.status == 410 and "إلغاء ربط" in ex2.value.msg
    assert not st.fails.get("10.0.0.5") and not st.blocked.get("10.0.0.5")        # لا يُحسب الإلغاء محاولة فاشلة ولا يُحظر الجوال


def test_normal_request_updates_last_seen_only_for_that_device():
    r, st = _state()
    did, d = st.verify("GET", "/x", _hdr(st, "aa11", "sek"), b"", "10.0.0.7")
    assert did == "aa11" and st.devices()["aa11"]["ip"] == "10.0.0.7" and st.devices()["aa11"]["last_seen"]
    assert st.revoke("aa11") and not st.devices()["aa11"]["active"] and r.secret("mdev_aa11") == ""
    assert st.revoke("nope") is False
