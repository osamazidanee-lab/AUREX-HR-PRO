"""100.16.1: واجهات تطبيق المدير 1.4.0 — اللوحة المباشرة، التنبيهات، صندوق الطلبات الموحّد، التعاميم، حدود الساعات، وصلاحيات الجوال."""
import json
from datetime import date, datetime, timedelta

import pytest

from zkdesk import hrx, liveboard as L, mobile, phonebox, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

NOW = datetime(2026, 12, 10, 14, 30, 0)


def _repo():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.add_department("المحاسبة"); r.add_shift("صباحية")
    for i, n in enumerate(["أحمد", "سارة", "منى"], 1):
        r.add_employee(code=str(i), name_ar=n, salary_type="monthly", base_salary=3000, hourly_rate=14, dept_id=1)
    d = NOW.date(); ps = []
    for dd in range(1, 10):
        day = (d - timedelta(days=dd)).isoformat()
        ps += [("1", day + " 08:00:00", 0, 0), ("1", day + " 19:30:00", 0, 0), ("2", day + " 08:00:00", 0, 0), ("2", day + " 16:00:00", 0, 0)]
    ps += [("1", d.isoformat() + " 05:00:00", 0, 0), ("2", d.isoformat() + " 08:20:00", 0, 0), ("2", d.isoformat() + " 12:00:00", 0, 0)]
    r.add_punches(0, ps, "manual")
    return r


def _call(st, dev, method, path, body=None):
    import secrets, time
    raw = json.dumps(body).encode() if body is not None else b""
    ts = str(int(time.time())); nonce = secrets.token_hex(8)
    h = {"X-Device": dev["device_id"], "X-Ts": ts, "X-Nonce": nonce, "X-Sig": mobile.sign(dev["secret"], method, path, int(ts), nonce, raw)}
    code, ctype, out = mobile.handle(st, method, path, raw, h, "127.0.0.1")
    return json.loads(out)


def _paired(r):
    r.set_setting("mgr_pair_account", "0")                       # 100.24.0: الطبقة الثالثة مختبرة في test_v10024_shield
    st = mobile.State(r); code = st.new_code(); p = st.pair(code, "جوال المدير", "t", mobile.CERT_APP_SHA256, "127.0.0.1", st.vcode); st.decide(p["pair_id"], True)
    return st, st.poll(p["pair_id"], p["poll"])


def test_live_and_alerts_payload():
    r = _repo(); L.set_limit(r, 1, 100)
    d = mobile.live_data(r, now=NOW)
    a = next(i for i in d["items"] if i["name"] == "أحمد")
    assert d["totals"]["in"] == 1 and a["state"] == "in" and a["first"] == "05:00" and a["open_from"].endswith("05:00:00") and a["month_over"] and a["over_cost"] > 0
    assert d["items"][0]["name"] == "أحمد" and json.dumps(d)                                   # المداوم أولاً، وكله قابل للإرسال
    assert next(i for i in mobile.live_data(r, money=False, now=NOW)["items"] if i["name"] == "أحمد")["over_cost"] == 0
    al = mobile.alerts_data(r, NOW); keys = {x["key"] for x in al}
    assert "over:1:2026-12" in keys and "done:1:2026-12-10" in keys and all(x["name"] and x["text"] for x in al)


def test_inbox_unified_and_decide():
    r = _repo(); e2, e3 = r.employee(2), r.employee(3)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    r.add_leave(2, "annual", tomorrow, tomorrow, "سفر"); hrx.add_loan_request(r, 3, 500, 5, "طارئ")
    phonebox.add_fix(r, e2, date.today().isoformat(), "08:00", "in", "نسيت"); phonebox.add_swap(r, e3, "سارة", tomorrow, ""); phonebox.add_ask(r, e2, "doc", "شهادة راتب", "للبنك")
    box = mobile.inbox_data(r)
    assert box["count"] == 5 and box["loans"][0]["amount"] == 500 and box["asks"][0]["kind_label"] == "طلب مستند" and box["fixes"][0]["emp"] == "سارة"
    assert mobile.inbox_data(r, money=False)["loans"][0]["amount"] is None
    for kind in ("leaves", "loans", "fixes", "swaps", "asks"):
        rid = box[kind][0]["id"]
        assert mobile.inbox_decide(r, kind, rid, kind != "swaps", "mobile:t") is True
        assert mobile.inbox_decide(r, kind, rid, True, "mobile:t") is False                     # مرة واحدة
    assert mobile.inbox_data(r)["count"] == 0
    with pytest.raises(mobile.ApiError):
        mobile.inbox_decide(r, "nope", 1, True, "x")


def test_routes_and_device_permissions():
    r = _repo(); r.set_setting("mobile_enabled", "1"); st, dev = _paired(r)
    me = _call(st, dev, "GET", "/api/v1/me")
    assert set(me["perms"]) == {k for k, _ in mobile.MGR_PERMS} and me["depts"][0]["name"] == "المحاسبة"
    assert _call(st, dev, "GET", "/api/v1/live")["totals"]["in"] >= 0 and isinstance(_call(st, dev, "GET", "/api/v1/alerts"), list)
    assert _call(st, dev, "POST", "/api/v1/announce", {"text": "اجتماع الساعة 10"})["ok"] and phonebox._load(r, "bc_list")[-1]["text"] == "اجتماع الساعة 10"
    assert _call(st, dev, "POST", "/api/v1/employees/1/limit", {"hours": 150})["ok"] and L.limits(r)[1] == 150
    c = _call(st, dev, "GET", "/api/v1/employees/1"); assert c["money"] and c["custom_limit"] == 150 and "month_hours" in c["live"]
    tomorrow = (date.today() + timedelta(days=1)).isoformat(); lid = r.add_leave(2, "annual", tomorrow, tomorrow, "")
    assert _call(st, dev, "POST", "/api/v1/inbox/leaves/%d" % lid, {"action": "approve"}) == {"ok": True}
    assert _call(st, dev, "POST", "/api/v1/inbox/leaves/%d" % lid, {"action": "approve"}).get("already")
    # ---- تقييد الجوال: تقارير بلا مبالغ، ولا لوحة ولا تعاميم
    st.set_perms(dev["device_id"], ["employees", "reports"])
    assert _call(st, dev, "GET", "/api/v1/me")["perms"] == ["employees", "reports"]
    for method, path, body in (("GET", "/api/v1/live", None), ("GET", "/api/v1/inbox", None), ("POST", "/api/v1/announce", {"text": "x"}),
                               ("POST", "/api/v1/employees/1/limit", {"hours": 1}), ("GET", "/api/v1/requests", None)):
        with pytest.raises(mobile.ApiError) as ex:
            _call(st, dev, method, path, body)
        assert ex.value.status == 403
    rep = _call(st, dev, "GET", "/api/v1/reports/monthly")
    assert rep["money"] is False and rep["payroll"] == [] and rep["total_net"] == 0 and rep["employees"]
    assert _call(st, dev, "GET", "/api/v1/employees/1")["net"] == 0 and _call(st, dev, "GET", "/api/v1/alerts") == [] and _call(st, dev, "GET", "/api/v1/now")["date"]
    st.set_perms(dev["device_id"], None); assert len(_call(st, dev, "GET", "/api/v1/me")["perms"]) == len(mobile.MGR_PERMS)


def test_device_perms_dialog(monkeypatch):
    """زر «صلاحيات الجوال» بصفحة ربط الجوال: يحفظ ما عُلِّم فقط."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QCheckBox, QDialog
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import sys_pages
    r = _repo(); r.set_setting("mobile_enabled", "1"); st, dev = _paired(r)

    class Srv:
        state = st
    page = type("P", (), {})()
    page.need = lambda k: True; page.srv = lambda: Srv; page.devs = None; page._did = lambda w: dev["device_id"]; page.tick = lambda: None

    def fake_exec(self):
        for c in self.findChildren(QCheckBox)[2:]:
            c.setChecked(False)
        return QDialog.Accepted
    monkeypatch.setattr(QDialog, "exec", fake_exec)
    monkeypatch.setattr(sys_pages.QDialog if hasattr(sys_pages, "QDialog") else QDialog, "__init__", QDialog.__init__, raising=False)
    cls = next(c for c in vars(sys_pages).values() if isinstance(c, type) and hasattr(c, "device_perms"))
    orig = QDialog.__init__
    monkeypatch.setattr(QDialog, "__init__", lambda self, parent=None, *a: orig(self))        # الصفحة الوهمية ليست QWidget
    cls.device_perms(page)
    assert mobile.dev_perms(st.devices()[dev["device_id"]]) == ["live", "employees"]


def test_pin_reset_flow():
    """نسيان كلمة سر تطبيق المدير: طلب من الجوال ← كود من البرنامج (10 دقائق، مرة واحدة، 5 محاولات) ← تأكيد."""
    r = _repo(); r.set_setting("mobile_enabled", "1"); st, dev = _paired(r); did = dev["device_id"]
    with pytest.raises(mobile.ApiError):
        _call(st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": "000000"})                 # لا كود بعد
    assert _call(st, dev, "POST", "/api/v1/pin-reset/request", {}) == {"ok": True}
    assert st.reset_list() == [{"did": did, "name": "جوال المدير"}]
    code = st.reset_code(did); assert len(code) == 6 and code.isdigit() and st.reset_list() == []
    with pytest.raises(mobile.ApiError) as ex:
        _call(st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": "x" + code[1:]})
    assert ex.value.status == 403
    assert _call(st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": code}) == {"ok": True}
    with pytest.raises(mobile.ApiError):
        _call(st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": code})                      # لمرة واحدة
    code = st.reset_code(did)
    for _ in range(5):
        with pytest.raises(mobile.ApiError):
            _call(st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": "999999" if code != "999999" else "111111"})
    with pytest.raises(mobile.ApiError):
        _call(st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": code})                      # أُلغي بعد 5 محاولات
    code = st.reset_code(did); st.resets[did]["exp"] = st.now() - 1
    with pytest.raises(mobile.ApiError):
        _call(st, dev, "POST", "/api/v1/pin-reset/confirm", {"code": code})                      # انتهت صلاحيته
    assert st.reset_code("nope") == ""
