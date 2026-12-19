"""5.0.1: بطاقة الموظف، تقارير تيليجرام (جدول)، الجدولة، السحب التلقائي وتنبيه الانقطاع."""
import os, sys, json
from datetime import date, datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import automation, schema, summary, tgreport
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); r.add_shift("ص"); return r


class Tg:
    def __init__(s, ok=True, desc=""): s.sent, s.ok, s.desc = [], ok, desc
    def __call__(s, req):
        s.sent.append(json.loads(req.data.decode("utf-8")))
        return json.dumps({"ok": s.ok, "description": s.desc}).encode()


def seed(repo):
    e = repo.add_employee(code="1", name_ar="أحمد", hourly_rate=10, salary_type="hourly")
    repo.add_punches(1, [("1", "2026-11-02 08:00:00", 0, 0), ("1", "2026-11-02 17:00:00", 0, 0)])
    repo.add_loan(e, 300, 100, "2026-11")
    return e


def test_employee_card():
    repo = mk(); e = seed(repo)
    c = summary.employee_card(repo, e, "2026-11", date(2026, 11, 3))
    assert c["days_worked"] == 1 and c["ot_hours"] == 1 and c["loans_new_count"] == 1 and c["loans_new_amount"] == 300 and c["loan_installment"] == 100


def test_reports_are_tables():
    repo = mk(); seed(repo)
    d = summary.daily_report(repo, date(2026, 11, 2), "شركة"); w = summary.weekly_report(repo, date(2026, 11, 5), "شركة")
    assert "<pre>" in d and "أحمد" in d and "<pre>" in w and len(d) < 4000 and len(w) < 4000


def test_due_and_run(monkeypatch):
    repo = mk(); seed(repo)
    assert tgreport.due(repo, datetime(2026, 11, 2, 21, 0)) == []                  # بلا توكن
    repo.set_secret("tg_token", "1:abc"); repo.set_setting("tg_chat", "5"); repo.set_setting("tg_daily", "1"); repo.set_setting("tg_daily_time", "20:00")
    assert tgreport.due(repo, datetime(2026, 11, 2, 19, 0)) == []
    tg = Tg(); now = datetime(2026, 11, 2, 21, 0)
    assert tgreport.run_due(repo, now, tg) == [("daily", True, "تم الإرسال")] and len(tg.sent) == 1 and tg.sent[0]["chat_id"] == "5"
    assert tgreport.run_due(repo, now, tg) == [] and len(tg.sent) == 1                # لا تكرار في اليوم نفسه
    repo.set_setting("tg_weekly", "1"); repo.set_setting("tg_weekly_day", now.weekday())
    assert tgreport.due(repo, now) == ["weekly"]


def test_send_errors():
    repo = mk(); repo.set_secret("tg_token", "x"); repo.set_setting("tg_chat", "5")
    with pytest.raises(tgreport.SendError, match="التوكن"):
        tgreport.send("x", "5", "hi", Tg(False, "Unauthorized"))
    with pytest.raises(tgreport.SendError, match="/start"):
        tgreport.send("x", "5", "hi", Tg(False, "Bad Request: chat not found"))
    repo.set_setting("tg_daily", "1"); repo.set_setting("tg_daily_time", "00:00")
    r = tgreport.run_due(repo, datetime(2026, 11, 2, 21, 0), Tg(False, "Unauthorized"))
    assert r[0][1] is False and "Unauthorized" in repo.setting("tg_last_error")


def test_auto_sync_and_alert(monkeypatch):
    repo = mk(); seed(repo); repo.save_device(None, "الباب", "10.0.0.9"); repo.set_secret("tg_token", "1:abc"); repo.set_setting("tg_chat", "5")
    automation._alerted.clear()
    def boom(d):
        raise OSError("timeout")
    tg = Tg(); res = automation.sync_all(repo, 0, boom, tg)
    assert res[0][1] is False and len(tg.sent) == 1 and "الباب" in tg.sent[0]["text"] and "لم يرد" in repo.setting("sync_status")
    automation.sync_all(repo, 0, boom, tg); assert len(tg.sent) == 1                  # لا إزعاج: تنبيه واحد كل 6 ساعات


def test_sync_due_interval(monkeypatch):
    monkeypatch.setattr(automation, "DEFAULT_ON", True)
    repo = mk(); now = datetime(2026, 11, 2, 12, 0, 0)
    assert automation.sync_due(repo, now) is True                                    # 100.26.0: مفعّل افتراضياً كل 30 دقيقة
    automation.set_auto(repo, False); assert automation.sync_due(repo, now) is False
    automation.set_auto(repo, True); repo.set_setting("sync_min", 10); assert automation.sync_due(repo, now) is True
    repo.set_setting("sync_last", "2026-11-02 11:55:00"); assert automation.sync_due(repo, now) is False
    repo.set_setting("sync_last", "2026-11-02 11:49:00"); assert automation.sync_due(repo, now) is True


def test_local_fallback_roundtrip(tmp_path):
    from zkdesk import sqlsrv
    cf = str(tmp_path / "conn.json"); sqlsrv.provision_local(cf)
    db = sqlsrv.open_db(cf, b"k" * 32); schema.create(db); r = Repo(db, bytes(range(32))); r.add_shift("ص"); db.raw.commit()
    db2 = sqlsrv.open_db(cf, b"k" * 32); assert db2.one("select count(*) c from shifts")["c"] >= 1


def test_doctor_accepts_local_config(tmp_path):
    from zkdoctor import checks as C
    x = C.Ctx(str(tmp_path / "a"), str(tmp_path / "b")); import os; os.makedirs(x.app_dir)
    from zkdesk import sqlsrv; sqlsrv.provision_local(os.path.join(x.app_dir, "conn.json"))
    open(os.path.join(x.app_dir, "dbkey.json"), "w").write('{"a":1,"b":2}')
    assert [c for c in C.run_all(x) if c.id == "config"][0].status == C.OK


def test_single_key_only(monkeypatch):
    """مفتاح واحد فقط: كود مفتاح آخر (قديم) يُرفض مع رسالة واضحة، ولا توجد قائمة مفاتيح قديمة."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization as S
    from zkapp import licformat as lf, license as lic, license_pub
    from datetime import date, timedelta
    new, old = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    monkeypatch.setattr(license_pub, "PUBLIC_KEY", lf.b32(new.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)))
    assert not hasattr(license_pub, "PUBLIC_KEYS")
    mk = lambda k: lf.make_activation(k, "AAAA-BBBB-CCCC", date.today() + timedelta(days=30), ["hr"], 10, 1, "عميل")
    assert lic.parse(mk(new), "AAAA-BBBB-CCCC")[0]
    ok, msg, _ = lic.parse(mk(old), "AAAA-BBBB-CCCC"); assert not ok and "يطابق" in msg


def test_stale_license_from_old_key_is_removed(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization as S
    from zkapp import licformat as lf, license as lic, license_pub
    from zkdesk.licensing import Licensing
    from datetime import date, timedelta
    old, new = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    b32 = lambda k: lf.b32(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw))
    monkeypatch.setattr(license_pub, "PUBLIC_KEY", b32(old)); monkeypatch.setenv("ZK_CONSUMED_DIR", str(tmp_path / "c"))
    repo = mk(); L = Licensing(repo.db, str(tmp_path / "license.dat"))
    code = lf.make_activation(old, lic.machine_id(), date.today() + timedelta(days=30), ["hr"], 10, 1, "ع")
    assert L.activate(code)[0] and os.path.exists(L.path)
    monkeypatch.setattr(license_pub, "PUBLIC_KEY", b32(new))                 # نسخة جديدة بمفتاح جديد
    ok, msg = L.status(); assert not ok and "أُزيل" in msg and not os.path.exists(L.path)


def test_now_monthly_and_commands():
    repo = mk(); seed(repo)
    repo.add_employee(code="2", name_ar="سامي", hourly_rate=10, salary_type="hourly")
    n = summary.now_report(repo, date(2026, 11, 2), "ش")
    assert "الوضع الآن" in n and "موجودون" in n
    assert "الغائبون" in summary.now_report(repo, date(2026, 11, 2), "ش", True)
    assert "<pre>" in summary.monthly_employees_report(repo, "2026-11") and "كشف الرواتب" in summary.monthly_payroll_report(repo, "2026-11")
    repo.set_secret("tg_token", "1:abc"); repo.set_setting("tg_chat", "5")
    assert len(tgreport.build(repo, "monthly", date(2026, 12, 1))) == 2
    repo.set_setting("tg_monthly", "1"); repo.set_setting("tg_monthly_day", 1); repo.set_setting("tg_monthly_time", "09:00")
    assert tgreport.due(repo, datetime(2026, 12, 1, 10, 0)) == ["monthly"]
    tg = Tg(); assert tgreport.run_due(repo, datetime(2026, 12, 1, 10, 0), tg)[0][1] and len(tg.sent) == 2
    assert tgreport.due(repo, datetime(2026, 12, 1, 11, 0)) == []

    sent = []
    def op(req):
        if "getUpdates" in req.full_url:
            return json.dumps({"ok": True, "result": [
                {"update_id": 7, "message": {"chat": {"id": 5}, "text": "/now"}},
                {"update_id": 8, "message": {"chat": {"id": 99}, "text": "/payroll"}}]}).encode()
        sent.append(json.loads(req.data.decode("utf-8"))); return b'{"ok": true}'
    assert tgreport.poll_commands(repo, op) == 1 and len(sent) == 1 and repo.num_setting("tg_offset", 0) == 9


def test_attendance_alerts():
    repo = mk(); repo.add_employee(code="1", name_ar="أحمد", hourly_rate=10, salary_type="hourly"); repo.add_employee(code="2", name_ar="سامي", hourly_rate=10, salary_type="hourly")
    repo.set_secret("tg_token", "1:abc"); repo.set_setting("tg_chat", "5")
    repo.add_punches(1, [("1", "2026-11-02 08:45:00", 0, 0)])           # الاثنين، وردية 08:00
    tg = Tg(); now = datetime(2026, 11, 2, 9, 30)
    assert automation.attendance_alerts(repo, now, tg) == []             # معطّل
    repo.set_setting("tg_late_alert", "1"); repo.set_setting("tg_noshow_h", 1)
    r = automation.attendance_alerts(repo, now, tg)
    assert ("late", 1) in r and ("miss", 1) in r and len(tg.sent) == 2
    assert "أحمد" in tg.sent[0]["text"] and "سامي" in tg.sent[1]["text"]
    assert automation.attendance_alerts(repo, now, tg) == [] and len(tg.sent) == 2   # لا تكرار


def test_forgot_punch_alert():
    repo = mk(); repo.add_employee(code="1", name_ar="أحمد", hourly_rate=10, salary_type="hourly")
    repo.set_secret("tg_token", "1:abc"); repo.set_setting("tg_chat", "5"); repo.set_setting("tg_forgot_alert", "1")
    repo.add_punches(1, [("1", "2026-11-02 08:00:00", 0, 0)])
    tg = Tg()
    assert automation.attendance_alerts(repo, datetime(2026, 11, 2, 15, 0), tg) == []      # الدوام لم ينته بعد
    assert automation.attendance_alerts(repo, datetime(2026, 11, 2, 17, 30), tg) == [("forgot", 1)] and "نسي" in tg.sent[0]["text"]
    assert automation.attendance_alerts(repo, datetime(2026, 11, 2, 18, 0), tg) == []


def test_emp_command():
    repo = mk(); seed(repo); repo.set_secret("tg_token", "1:abc"); repo.set_setting("tg_chat", "5")
    assert "أحمد" in summary.employee_card_text(repo, "1", "2026-11") and "لا يوجد" in summary.employee_card_text(repo, "99")
    sent = []
    def op(req):
        if "getUpdates" in req.full_url:
            return json.dumps({"ok": True, "result": [{"update_id": 1, "message": {"chat": {"id": 5}, "text": "/emp 1"}}, {"update_id": 2, "message": {"chat": {"id": 5}, "text": "/emp"}}]}).encode()
        sent.append(json.loads(req.data.decode("utf-8"))["text"]); return b'{"ok": true}'
    assert tgreport.poll_commands(repo, op) == 2 and "أحمد" in sent[0] and "رقم الموظف" in sent[1]
