"""100.37.3 — تنبيه الوثائق (الفحص الطبي + تيليجرام تلقائي) وسجل التعديلات بالقيمة القبلية والجديدة."""
import os, sys, json
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import automation, backup, homefeed, hrx, phonebox, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


class Tg:
    def __init__(s): s.sent = []
    def __call__(s, req):
        s.sent.append(json.loads(req.data.decode("utf-8")))
        return json.dumps({"ok": True}).encode()


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    s = r.add_shift("صباحي", "08:00", "16:00"); r.add_department("الإدارة"); r.add_department("المبيعات")
    r.add_employee(code="1", name_ar="أحمد", shift_id=s, dept_id=1, salary_type="monthly", base_salary=3000, bank_iban="PS00AAAA1111")
    r.add_employee(code="2", name_ar="سامي", shift_id=s, dept_id=1, salary_type="monthly", base_salary=2500)
    return r


def emp(r, code):
    return next(e for e in r.employees() if e["code"] == code)


def tg_ready(r):
    r.set_secret("tg_token", "1:abc"); r.set_setting("tg_chat", "5"); r.set_setting("tg_doc_alert", "1")


# ------------------------------------------------------------------ الفحص الطبي
def test_medical_date_saved_and_in_alerts():
    r = mk(); e = emp(r, "1"); today = date(2026, 12, 15)
    r.update_employee(e["id"], medical_exp="2026-12-25", permit_exp="2027-01-05")
    assert r.employee(e["id"])["medical_exp"] == "2026-12-25"
    rows = hrx.doc_rows(r, today, 30)
    kinds = {x["kind"] for x in rows}
    assert "الفحص الطبي" in kinds and "تصريح العمل" in kinds
    assert rows[0]["left"] == 10                                   # الأقرب أولاً
    gone, soon, _ = hrx.alerts(r, today, 60)
    assert gone == 0 and soon == 2


def test_home_docs_panel_counts_medical_and_permit():
    r = mk(); e = emp(r, "1"); today = date(2026, 12, 15)
    r.update_employee(e["id"], medical_exp="2026-12-20", permit_exp="2026-12-30")
    kinds = [x["kind"] for x in homefeed.docs_panel(r, today)]
    assert "الفحص الطبي" in kinds and "تصريح العمل" in kinds


def test_old_expired_docs_drop_off():
    r = mk(); e = emp(r, "1")
    r.update_employee(e["id"], medical_exp="2026-01-01")
    assert hrx.doc_rows(r, date(2026, 12, 15), 30) == []          # منتهية من زمان: ما بتضل تتكرر


def test_schema_upgrade_adds_medical_to_old_db():
    db = Db.sqlite(); schema.create(db)
    cols = {c["name"] for c in db.q("PRAGMA table_info(employees)")}
    assert "medical_exp" in cols
    assert {c["name"] for c in db.q("PRAGMA table_info(change_log)")} >= {"old_val", "new_val", "usr", "field"}


# ------------------------------------------------------------------ تيليجرام
def test_doc_alert_off_by_default():
    r = mk(); r.set_secret("tg_token", "1:abc"); r.set_setting("tg_chat", "5")
    r.update_employee(emp(r, "1")["id"], medical_exp="2026-12-20")
    tg = Tg()
    assert automation.doc_alerts(r, datetime(2026, 12, 15, 9, 0), tg) == [] and tg.sent == []


def test_doc_alert_sends_once_per_stage():
    r = mk(); tg_ready(r); e = emp(r, "1")
    r.update_employee(e["id"], medical_exp="2027-01-10", passport_exp="2026-12-10")
    tg = Tg()
    assert automation.doc_alerts(r, datetime(2026, 12, 15, 7, 0), tg) == []          # قبل الساعة 8
    assert automation.doc_alerts(r, datetime(2026, 12, 15, 9, 0), tg) == [("docs", 2)]
    txt = tg.sent[0]["text"]
    assert "أحمد" in txt and "الفحص الطبي" in txt and "باقي 26 يوم" in txt and "انتهت من 5 يوم" in txt
    assert automation.doc_alerts(r, datetime(2026, 12, 15, 15, 0), tg) == [] and len(tg.sent) == 1   # لا تكرار
    assert automation.doc_alerts(r, datetime(2027, 1, 4, 9, 0), tg) == [("docs", 1)]                 # قبل أسبوع
    assert "باقي 6 يوم" in tg.sent[1]["text"]
    assert automation.doc_alerts(r, datetime(2027, 1, 11, 9, 0), tg) == [("docs", 1)]                # انتهت
    assert automation.doc_alerts(r, datetime(2027, 1, 12, 9, 0), tg) == []


def test_doc_alert_catches_up_after_closed_days():
    r = mk(); tg_ready(r); e = emp(r, "1")
    r.update_employee(e["id"], contract_end="2026-12-20")
    tg = Tg()
    assert automation.doc_alerts(r, datetime(2026, 12, 18, 10, 0), tg) == [("docs", 1)]   # أول ما انفتح البرنامج
    assert "العقد" in tg.sent[0]["text"]


def test_doc_alert_includes_probation_and_inactive_skipped():
    r = mk(); tg_ready(r)
    r.update_employee(emp(r, "1")["id"], probation_end="2026-12-20")
    r.update_employee(emp(r, "2")["id"], medical_exp="2026-12-20", active=0)
    tg = Tg()
    assert automation.doc_alerts(r, datetime(2026, 12, 15, 9, 0), tg) == [("docs", 1)]
    assert "نهاية فترة التجربة" in tg.sent[0]["text"] and "سامي" not in tg.sent[0]["text"]


def test_renewed_doc_alerts_again_later():
    r = mk(); tg_ready(r); e = emp(r, "1")
    r.update_employee(e["id"], medical_exp="2026-12-20")
    tg = Tg(); automation.doc_alerts(r, datetime(2026, 12, 15, 9, 0), tg)
    r.update_employee(e["id"], medical_exp="2027-12-20")                                 # تجدّد
    assert automation.doc_alerts(r, datetime(2026, 12, 16, 9, 0), tg) == []
    assert automation.doc_alerts(r, datetime(2027, 12, 1, 9, 0), tg) == [("docs", 1)]
    assert len(json.loads(r.setting("tg_doc_sent"))) == 1                               # القديم انمسح من الذاكرة


def test_tick_runs_doc_alerts():
    r = mk(); tg_ready(r); r.update_employee(emp(r, "1")["id"], medical_exp="2026-12-20")
    automation.set_auto(r, False)
    tg = Tg(); out = automation.tick(r, opener=tg, now=datetime(2026, 12, 15, 9, 0))
    assert out.get("docs") == [("docs", 1)]


# ------------------------------------------------------------------ سجل التعديلات
def test_employee_edit_logs_old_and_new():
    r = mk(); e = r.employee(emp(r, "1")["id"]); r.actor = "admin"
    ch = {"name_ar": "أحمد علي", "dept_id": 2, "bank_iban": "PS00BBBB2222", "medical_exp": "2027-03-01"}
    r.update_employee(e["id"], **ch)
    assert r.log_emp_edit(e, ch) == 4
    log = {x["field"]: x for x in r.change_log(emp_id=e["id"])}
    assert log["الاسم"]["old_val"] == "أحمد" and log["الاسم"]["new_val"] == "أحمد علي"
    assert log["القسم"]["old_val"] == "الإدارة" and log["القسم"]["new_val"] == "المبيعات"
    assert log["الآيبان"]["old_val"] == "PS00AAAA1111" and log["الآيبان"]["new_val"] == "PS00BBBB2222"
    assert log["انتهاء الفحص الطبي"]["old_val"] == "" and log["الاسم"]["usr"] == "admin"
    audit = r.audit_list(5)[0]["what"]
    assert "تعديل بيانات الموظف أحمد" in audit and "PS00" not in audit              # القيم مش بسجل التدقيق العادي


def test_change_values_are_encrypted_in_db():
    r = mk(); e = r.employee(emp(r, "1")["id"])
    r.log_emp_edit(e, {"base_salary": 3500})
    raw = r.db.one("SELECT old_val, new_val FROM change_log")
    assert "3000" not in raw["old_val"] and "3500" not in raw["new_val"]
    x = r.change_log()[0]
    assert (x["old_val"], x["new_val"]) == ("3000", "3500")


def test_unchanged_and_photo_values():
    r = mk(); e = r.employee(emp(r, "1")["id"])
    assert r.log_emp_edit(e, {"name_ar": "أحمد"}) == 0                                  # نفس القيمة
    r.log_emp_edit(e, {"photo_b64": "data:image/png;base64,AAAA"})
    x = r.change_log()[0]
    assert x["field"] == "الصورة الشخصية" and x["new_val"] == "(صورة)" and "AAAA" not in x["new_val"]


def test_leave_add_status_delete_logged():
    r = mk(); e = emp(r, "1"); r.actor = "hr"
    lid = r.add_leave(e["id"], "sick", "2026-12-01", "2026-12-02")
    r.set_leave_status(lid, "approved", "manager")
    r.delete_leave(lid, "manager")
    log = r.change_log(entity="leave")
    assert [x["field"] for x in log] == ["حذف إجازة", "حالة الإجازة", "إضافة إجازة"]
    assert "معلّقة" in log[1]["old_val"] and "معتمدة" in log[1]["new_val"] and log[1]["usr"] == "manager"
    assert "مرضية من 2026-12-01 إلى 2026-12-02" in log[0]["old_val"] and log[0]["new_val"] == ""
    assert log[2]["usr"] == "hr"


def test_manual_punch_and_fix_logged():
    r = mk(); e = emp(r, "1")
    r.add_punches(0, [("1", "2026-12-10 08:05:00", 0, 0)], "manual")
    r.log_manual_punch("1", "2026-12-10 08:05:00", "دخول", "بصمة يدوية", "admin")
    x = r.change_log(entity="punch")[0]
    assert x["emp_id"] == e["id"] and x["new_val"] == "2026-12-10 08:05 دخول" and x["usr"] == "admin"


def test_phone_fix_approval_logged():
    r = mk(); e = emp(r, "1")
    items = [{"id": 1, "emp_id": e["id"], "name": "أحمد", "day": "2026-12-10", "t": "16:02", "status": "pending"}]
    r.set_setting("fix_list", json.dumps(items))
    phonebox.decide_fix(r, 1, True, "admin")
    x = r.change_log(entity="punch")[0]
    assert x["field"].startswith("تصحيح بصمة") and "2026-12-10 16:02" in x["new_val"]


def test_backup_round_trip_keeps_change_log():
    a = mk(); e = a.employee(emp(a, "1")["id"]); a.log_emp_edit(e, {"base_salary": 4000}, "admin")
    data = backup.dump(a)
    assert "change_log" in data["tables"]
    b = Repo(Db.sqlite(), KEY); schema.create(b.db)
    backup.restore(b, backup.make(a, "pw"), "pw")
    x = b.change_log()[0]
    assert (x["old_val"], x["new_val"], x["usr"]) == ("3000", "4000", "admin")


def test_old_backup_without_change_log_still_restores():
    a = mk(); data = backup.dump(a); data["tables"].pop("change_log", None)
    b = Repo(Db.sqlite(), KEY); schema.create(b.db)
    assert backup.restore(b, backup.seal(data, "pw"), "pw") >= 1


def test_log_failure_never_blocks_the_edit(monkeypatch):
    r = mk(); e = emp(r, "1")
    monkeypatch.setattr(r.db, "insert", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    r.log_change("x", "emp", 1, e["id"], "الاسم", "a", "b")                               # ما بيرمي خطأ
