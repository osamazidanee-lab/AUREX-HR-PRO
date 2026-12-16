"""100.38.0 — اعتماد الإضافي (طلب من الجوال وتيليجرام، قرار المدير، أثره على الراتب) ودرجة الانضباط الشهرية."""
import json, os, sys
from datetime import date, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pytest
from zkdesk import appctl, attendance as A, backup, discipline, mobile, otreq, schema, tgreq
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db
from test_mobile import emp_call, emp_pair_call

KEY = bytes(range(32))
TODAY = date(2026, 12, 20)
M = "2026-11"
START = date(2026, 11, 1)          # 100.39.1: التفعيل بيسري من أول شهر مفتوح، فالاختبارات بتفعّله من أول شهر 11


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    sid = r.add_shift("S", "08:00", "16:00", weekend="4,5")
    a = r.add_employee(code="1", name_ar="أحمد", shift_id=sid, salary_type="monthly", base_salary=3000)
    h = r.add_employee(code="2", name_ar="سامي", shift_id=sid, salary_type="hourly", hourly_rate=10)
    return r, a, h


def punch(r, code, day, a="08:00", b="16:00"):
    r.add_punches(0, [(code, "%s %s:00" % (day, a), 0, 0), (code, "%s %s:00" % (day, b), 0, 0)])


def row(r, eid, month=M):
    return A.month_all(r, month, eid, today=TODAY)[0]


# ------------------------------------------------------------------ الحساب
def test_off_by_default_keeps_old_overtime():
    r, a, _ = mk()
    punch(r, "1", "2026-11-02", b="19:00")                       # 3 ساعات إضافي
    x = row(r, a)
    assert not otreq.enabled(r)
    assert x["s"]["ot"] == 3 and "ot_wait" not in x["s"] and x["pay"]["ot_pay"] > 0


def test_on_counts_only_approved_hours():
    r, a, _ = mk()
    punch(r, "1", "2026-11-02", b="19:00"); punch(r, "1", "2026-11-03", b="18:00")
    before = row(r, a)["pay"]["ot_pay"]
    otreq.set_enabled(r, True, "admin", today=START)
    x = row(r, a)
    assert x["s"]["ot"] == 0 and x["s"]["ot_wait"] == 5 and x["s"]["ot_raw"] == 5 and x["pay"]["ot_pay"] == 0
    otreq.approve_worked(r, a, "2026-11-02", 2, "admin")          # اعتمد ساعتين من 3
    x = row(r, a)
    d2 = next(z for z in x["rows"] if z["date"] == "2026-11-02")
    assert d2["ot"] == 2 and d2["ot_raw"] == 3 and d2["ot_wait"] == 1
    assert x["s"]["ot"] == 2 and x["s"]["ot_wait"] == 3
    assert 0 < x["pay"]["ot_pay"] < before
    otreq.approve_worked(r, a, "2026-11-03", 9, "admin")          # أكثر من البصمة: بينحسب قد البصمة بس
    assert row(r, a)["s"]["ot"] == 4


def test_hourly_unapproved_not_paid_as_normal_hours():
    r, _, h = mk()
    punch(r, "2", "2026-11-02", b="19:00")                       # 8 ساعات + 3 إضافي (بعد استراحة الوردية)
    off = row(r, h)
    otreq.set_enabled(r, True, today=START)
    on = row(r, h)
    assert on["s"]["hours"] == off["s"]["hours"]                # ساعات العمل نفسها بالتقارير
    assert on["pay"]["gross"] == off["pay"]["gross"]            # الإضافي ما كان بالأساسي أصلاً ولا رجع له
    assert on["pay"]["ot_pay"] == 0 and off["pay"]["ot_pay"] > 0


def test_employee_request_then_manager_decides():
    r, a, _ = mk(); otreq.set_enabled(r, True, today=START)
    e = r.employee(a)
    rid = otreq.add(r, e, "2026-12-18", 2.5, "تسليم طلبية", today=TODAY)
    with pytest.raises(ValueError):
        otreq.add(r, e, "2026-12-18", 1, today=TODAY)              # طلب معلّق واحد لليوم
    for bad in ((0,), (-1,), ("nan",), ("inf",), (17,), ("x",)):
        with pytest.raises(ValueError):
            otreq.add(r, e, "2026-12-17", *bad, today=TODAY)
    with pytest.raises(ValueError):
        otreq.add(r, e, "2026-09-01", 1, today=TODAY)              # أقدم من 45 يوم
    assert otreq.pending_count(r) == 1
    got = otreq.decide(r, rid, True, "admin", hours=2)
    assert got["status"] == "approved" and got["hours"] == 2
    assert otreq.decide(r, rid, False, "admin") is None          # ما بينعتمد مرتين
    assert otreq.approved_map(r, "2026-12-01", "2026-12-31") == {a: {"2026-12-18": 2}}


def test_request_refused_when_off_and_on_closed_month():
    r, a, _ = mk(); e = r.employee(a)
    with pytest.raises(ValueError) as ex:
        otreq.add(r, e, "2026-12-18", 1, today=TODAY)
    assert "تلقائياً" in str(ex.value)
    otreq.set_enabled(r, True, today=START)
    r.db.insert("payroll_close", {"month": "2026-11", "status": "closed", "log": "[]", "snap": ""})
    with pytest.raises(ValueError):
        otreq.add(r, e, "2026-11-28", 1, today=TODAY)
    with pytest.raises(ValueError):
        otreq.approve_worked(r, a, "2026-11-28", 1, "admin")


def test_board_lists_worked_and_requested_days():
    r, a, h = mk(); otreq.set_enabled(r, True, today=START)
    punch(r, "1", "2026-11-02", b="19:00"); punch(r, "2", "2026-11-03", b="17:00")
    otreq.add(r, r.employee(h), "2026-11-03", 1, today=date(2026, 11, 10))
    otreq.approve_worked(r, a, "2026-11-04", 2, "admin")          # اعتماد مسبق ليوم ما فيه إضافي
    b = otreq.board(r, M, A.month_all(r, M, today=TODAY))
    st = {(x["name"], x["day"]): x["status"] for x in b}
    assert st == {("سامي", "2026-11-03"): "pending", ("أحمد", "2026-11-02"): "none", ("أحمد", "2026-11-04"): "approved"}
    assert b[0]["status"] == "pending"                           # بيستنى قرارك أول


def test_backup_and_employee_delete_cover_requests():
    r, a, _ = mk(); otreq.set_enabled(r, True, today=START)
    otreq.approve_worked(r, a, "2026-11-02", 2, "admin")
    blob = backup.make(r, "secret12")
    r.delete_employee(a); assert otreq.requests(r) == []
    backup.restore(r, blob, "secret12")
    assert [x["hours"] for x in otreq.requests(r)] == [2]


# ------------------------------------------------------------------ الجوال
def test_phone_request_route_service_and_inbox():
    r, a, _ = mk(); r.set_employee_pin(a, "4321"); otreq.set_enabled(r, True, today=START)
    r.set_setting("mobile_enabled", "1"); r.set_setting("mgr_pair_account", "0"); r.set_setting("pair_vcode", "0")
    st = mobile.State(r)
    s, out = emp_pair_call(st, "1", "4321"); assert s == 200
    did, sec = out["emp_device_id"], out["secret"]
    day = date.today().isoformat()
    s, _, raw = emp_call(st, did, sec, "POST", "/api/v1/checkin/ot", json.dumps({"day": day, "hours": 2, "note": "جرد"}).encode())
    assert s == 200 and otreq.requests(r, "pending")[0]["emp_id"] == a
    with pytest.raises(mobile.ApiError) as e:
        emp_call(st, did, sec, "POST", "/api/v1/checkin/ot", json.dumps({"day": day, "hours": 1}).encode())
    assert e.value.status == 400
    box = mobile.inbox_data(r)
    assert box["ots"][0]["hours"] == 2 and box["count"] == 0     # خارج العدد: تطبيقات المدير القديمة
    assert mobile.inbox_decide(r, "ots", box["ots"][0]["id"], True, "مدير")
    assert any("الإضافي" in x["t"] for x in mobile.emp_inbox(r, a)["items"])
    s, _, raw = emp_call(st, did, sec, "POST", "/api/v1/checkin/ot", b'{"list":1}')
    assert json.loads(raw)["items"][0]["status"] == "approved"
    appctl.set_employee(r, a, "employee", remove=["ot"])
    with pytest.raises(mobile.ApiError) as e:
        emp_call(st, did, sec, "POST", "/api/v1/checkin/ot", json.dumps({"day": day, "hours": 1}).encode())
    assert e.value.status == 403


def test_saved_role_settings_still_allow_new_service():
    r, a, _ = mk()
    r.set_setting("app_roles", json.dumps({"employee": ["leave", "loan"]}))    # محفوظة قبل 100.38.0
    assert appctl.can(r, a, "ot") and not appctl.can(r, a, "payslip")
    appctl.set_roles(r, {"employee": ["leave"]})                              # حفظ جديد بيحترم قرار المدير
    assert not appctl.can(r, a, "ot")


def test_web_page_has_overtime_screen():
    assert "screenOt" in mobile.CHECKIN_PAGE and "/checkin/ot" in mobile.CHECKIN_PAGE


# ------------------------------------------------------------------ تيليجرام
def _tg(r, eid):
    r.set_setting("tg_links", json.dumps({"55": eid}))
    sent = []
    say = lambda tok, chat, text, opener=None, buttons=None: sent.append((chat, text, buttons))
    msg = lambda t: tgreq.on_message(r, {"token": "T", "chat": "900"}, {"chat": {"id": 55, "type": "private"}, "text": t}, today=TODAY)
    return sent, say, msg


def test_telegram_overtime_flow(monkeypatch):
    r, a, _ = mk()
    sent, say, msg = _tg(r, a); monkeypatch.setattr(tgreq, "say", say)
    msg("/overtime"); assert "تلقائياً" in sent[-1][1]
    otreq.set_enabled(r, True, today=START)
    msg("/overtime"); msg("اليوم"); msg("٢")
    assert "أُرسل" in sent[-1][1]
    mgr = [x for x in sent if x[0] == "900"][-1]
    assert mgr[2][0][0]["callback_data"].startswith("ap:O:")
    rid = otreq.requests(r, "pending")[0]["id"]
    monkeypatch.setattr(tgreq, "_api", lambda *a, **k: {})
    tgreq.on_callback(r, {"token": "T", "chat": "900"}, {"id": "q", "data": "ap:O:%d" % rid, "message": {"chat": {"id": 900}}})
    assert otreq.get(r, rid)["status"] == "approved"
    assert any("تمت الموافقة" in t for c, t, _ in sent if c == "55")
    assert "إضافي" in tgreq.status_text(r, r.employee(a))


# ------------------------------------------------------------------ الانضباط
def test_score_formula_and_today_ignored():
    rows = [{"date": "2026-11-0%d" % (i + 1), "kind": "present", "late": 0, "early": 0, "hours": 8} for i in range(8)]
    rows += [{"date": "2026-11-09", "kind": "absent"}, {"date": "2026-11-10", "kind": "late", "late": 120, "early": 30, "hours": 6},
             {"date": "2026-11-11", "kind": "off"}, {"date": "2026-11-12", "kind": "leave"}, {"date": "2026-11-13", "kind": "incomplete"}]
    s = discipline.score_rows(rows, date(2026, 11, 13))             # بصمة اليوم الناقصة لسا مش محسوبة
    assert s["days"] == 10 and s["present"] == 9 and s["absent"] == 1
    # حضور 50×9/10=45، وقت 30×(1-1/9)=26.67-2=24.67، انصراف 20×(1-1/9)=17.78
    assert s["score"] == 87 and s["att"] == 45 and discipline.grade(s["score"]) == "جيد جداً"
    s = discipline.score_rows(rows, date(2026, 11, 14))
    assert s["days"] == 11 and s["incomplete"] == 1
    assert discipline.score_rows([{"kind": "off"}])["score"] is None


def test_ranking_and_employee_of_month():
    r, a, h = mk()
    c = r.add_employee(code="3", name_ar="ليلى", shift_id=r.shifts()[0]["id"], salary_type="monthly", base_salary=1000)
    d = date(2026, 11, 1)
    while d.month == 11:
        if d.weekday() not in (4, 5):
            punch(r, "1", d.isoformat(), a="08:20")                   # أحمد بيتأخر كل يوم
            punch(r, "2", d.isoformat())                              # سامي ملتزم
            if d.day == 2:
                punch(r, "3", d.isoformat())                          # ليلى يوم واحد بس
        d += timedelta(days=1)
    rk = discipline.ranking(A.month_all(r, M, today=TODAY), TODAY)
    assert [i["name"] for i in rk][:1] == ["سامي"] and rk[0]["score"] == 100 and rk[0]["rank"] == 1
    best = discipline.employee_of_month(rk)
    assert best["name"] == "سامي"
    laila = next(i for i in rk if i["name"] == "ليلى")
    assert rk[-1]["name"] == "ليلى" and laila["absent"] > 15 and laila["grade"] == "ضعيف"
    late = next(i for i in rk if i["name"] == "أحمد")
    assert late["rank"] == 2 and late["late_days"] == late["days"] and 70 <= late["score"] < 100
    assert discipline.summary(rk)["count"] == 3


def test_phone_month_has_score():
    r, a, _ = mk(); punch(r, "1", "2026-11-02")
    out = mobile.emp_month(r, a, M)
    assert out["score"] is not None and out["grade"] and out["ot_wait"] == 0


# ------------------------------------------------------------------ الواجهة
def test_pages_build_and_fill(qapp=None):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import otpages
    r, a, h = mk(); otreq.set_enabled(r, True, today=START)
    punch(r, "1", "2026-11-02", b="19:00")
    p = otpages.OvertimePage(r, None)
    p._all = otreq.board(r, M, A.month_all(r, M, today=TODAY)); p.show_rows()
    assert p.t.rowCount() == 1 and p.h_none.big.text() == "1"
    from PySide6.QtCore import QItemSelectionModel
    p.t.selectionModel().select(p.t.model().index(0, 0), QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
    p.username = "admin"
    picked = p._picked(); assert [x["day"] for x in picked] == ["2026-11-02"], picked
    p._apply(picked, True)
    assert otreq.approved_map(r, "2026-11-01", "2026-11-30") == {a: {"2026-11-02": 3}}
    q = otpages.DisciplinePage(r, None)
    q._all = discipline.ranking(A.month_all(r, M, today=TODAY), TODAY); q.show_rows()
    assert q.t.rowCount() == 2 and "موظف الشهر" in q.star.text()


def test_home_shows_pending_overtime():
    from zkdesk import homefeed
    r, a, _ = mk()
    assert not any(x["target"] == "overtime" for x in homefeed.pending_panel(r, TODAY))
    otreq.set_enabled(r, True, today=START); otreq.add(r, r.employee(a), "2026-12-18", 2, today=TODAY)
    got = [x for x in homefeed.pending_panel(r, TODAY) if x["target"] == "overtime"]
    assert got and got[0]["value"] == 1


# ------------------------------------------------------------------ 100.39.1
def test_enabling_keeps_closed_and_earlier_months():
    """تفعيل الاعتماد بشهر 12 ما بيصفّر إضافي شهر 11 المقفل (قبل كان يصير صفر وما في طريقة ترجّعه)."""
    r, a, _ = mk()
    punch(r, "1", "2026-11-02", b="19:00")
    before = row(r, a)["pay"]
    r.payroll_set_state("2026-11", "closed", "admin")
    otreq.set_enabled(r, True, "admin", today=date(2026, 12, 5))
    after = row(r, a)
    assert after["pay"]["ot_pay"] == before["ot_pay"] and "ot_wait" not in after["s"]
    assert otreq.board(r, "2026-11") == []
    punch(r, "1", "2026-12-02", b="19:00")                       # الشهر الحالي: محتاج اعتماد
    d = A.month_all(r, "2026-12", a, today=TODAY)[0]
    assert d["s"]["ot"] == 0 and d["s"]["ot_wait"] == 3


def test_enable_while_current_month_closed_starts_next_open():
    r, a, _ = mk()
    r.payroll_set_state("2026-12", "closed", "admin")
    assert otreq.set_enabled(r, True, "admin", today=date(2026, 12, 5)) == "2027-01"
    punch(r, "1", "2026-12-02", b="19:00")
    assert A.month_all(r, "2026-12", a, today=TODAY)[0]["s"]["ot"] == 3


def test_disable_later_keeps_approval_months():
    r, a, _ = mk()
    otreq.set_enabled(r, True, "admin", today=date(2026, 11, 1))
    punch(r, "1", "2026-11-02", b="19:00")
    r.payroll_set_state("2026-11", "closed", "admin")
    otreq.set_enabled(r, False, "admin", today=date(2026, 12, 1))
    assert row(r, a)["s"]["ot"] == 0                             # شهر 11 كان تحت الاعتماد ويضل هيك
    punch(r, "1", "2026-12-02", b="19:00")
    assert A.month_all(r, "2026-12", a, today=TODAY)[0]["s"]["ot"] == 3


def test_legacy_enabled_without_history_uses_audit_month():
    """قواعد فعّلت الميزة بـ 100.38.0 بلا سجل: الشهر من سجل التدقيق."""
    r, a, _ = mk()
    r.set_setting("ot_approval", "1")
    r.db.x("INSERT INTO audit(ts, usr, what) VALUES (?,?,?)", ("2026-12-15 10:00:00", "admin", otreq.AUDIT_ON))
    assert otreq.history(r) == [["2026-12", 1]]
    punch(r, "1", "2026-11-02", b="19:00")
    assert row(r, a)["s"]["ot"] == 3


def test_set_hours_replaces_instead_of_adding():
    r, a, _ = mk()
    otreq.set_enabled(r, True, "admin", today=date(2026, 11, 1))
    punch(r, "1", "2026-11-02", b="20:00")                       # 4 ساعات
    otreq.approve_worked(r, a, "2026-11-02", 1, "admin")
    otreq.set_day_hours(r, a, "2026-11-02", 2, "admin")
    assert row(r, a)["s"]["ot"] == 2
    otreq.set_day_hours(r, a, "2026-11-02", 0.5, "admin")        # تقليل
    assert row(r, a)["s"]["ot"] == 0.5
    rid = otreq.add(r, r.employee(a), "2026-11-02", 3, "", "phone", today=date(2026, 11, 20))
    otreq.decide(r, rid, True, "admin")                          # طلب تاني معتمد لنفس اليوم
    otreq.set_day_hours(r, a, "2026-11-02", 1.5, "admin")
    assert row(r, a)["s"]["ot"] == 1.5
