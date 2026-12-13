"""100.28.0 — التصميم المعتمد رقم 1 (شكل D): بيانات بطاقات الرئيسية، الرأس والشريط العائم، الدخول الدائري، تأكيد الإغلاق، والترجمة."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import date, timedelta

import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication

from zkdesk import homefeed, i18n, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

TODAY = date(2026, 12, 13)                      # أحد


def _repo():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    d1 = r.add_department("المبيعات"); s = r.add_shift("صباحية")
    for i in range(1, 6):
        r.add_employee(code=str(i), name_ar="موظف %d" % i, dept_id=d1, shift_id=s, hire_date="2025-01-01")
    return r


def _punch(r, codes, day):
    r.add_punches(1, [(c, "%s 08:0%s:00" % (day.isoformat(), c), 0, 0) for c in codes])


def test_forecast_uses_same_weekday_history():
    r = _repo(); tomorrow = TODAY + timedelta(days=1)
    for k in range(1, 9):                       # نفس يوم الغد بآخر 8 أسابيع: الموظف 5 غاب دائماً، الموظف 4 غاب نصف المرات
        d = tomorrow - timedelta(days=7 * k)
        _punch(r, ["1", "2", "3"] + (["4"] if k % 2 else []), d)
    f = homefeed.forecast_tomorrow(r, TODAY)
    assert f["workday"] and f["samples"] == 8
    assert f["expected"] == 2 and f["by_dept"] == [("المبيعات", 2)]


def test_forecast_weekend_and_no_history():
    r = _repo()
    assert homefeed.forecast_tomorrow(r, TODAY)["samples"] == 0          # لا سجل إطلاقاً
    tomorrow = TODAY + timedelta(days=1)
    for k in range(1, 9):
        _punch(r, ["1", "2", "3", "4", "5"], tomorrow - timedelta(days=7 * k - 1))   # دوام كامل بباقي الأيام، ولا أحد بيوم الغد
    f = homefeed.forecast_tomorrow(r, TODAY)
    assert f["samples"] == 0 and f["workday"] is False                   # لا بصمات بهذا اليوم من الأسبوع = عطلة أسبوعية


def test_week_and_ratio_and_live():
    r = _repo()
    _punch(r, ["1", "2"], TODAY); _punch(r, ["1"], TODAY - timedelta(days=1))
    wk = homefeed.week_attendance(r, TODAY)
    assert len(wk) == 7 and wk[-1] == (TODAY.isoformat(), 2) and wk[-2][1] == 1
    assert homefeed.today_ratio(r, TODAY) == (2, 5)
    live = homefeed.live_feed(r, 5, TODAY)
    assert live and live[0]["time"] == "08:02" and live[0]["label"]


def test_alerts_tasks_and_collect_never_crash():
    r = _repo()
    r.save_device(None, "بوابة", "192.168.1.201")                        # لم تُسحب أبداً → تنبيه + مهمة
    al = homefeed.smart_alerts(r, TODAY)
    assert any(t == "devices" for *_x, t in al)
    assert any(t == "devices" for *_x, t, _u in homefeed.my_tasks(r, TODAY))
    data = homefeed.collect(r, TODAY)
    assert set(data) >= {"alerts", "forecast", "occasions", "live", "tasks", "week", "ratio"}


def test_new_strings_translated():
    for s in ("تنبيهات ذكية", "توقّع الغد", "مناسبات اليوم", "مباشر من البوابات", "مهامي اليوم", "حضور الأسبوع", "نسبة الحضور اليوم",
              "إغلاق البرنامج؟", "تسجيل خروج فقط", "قفل الشاشة", "تسجيل الخروج", "مساء الخير 🌙"):
        assert i18n.T(s, lang="en") != s, s


def test_login_circle_and_exit_dialog():
    QApplication.instance() or QApplication([])
    from zkdesk.gui import app as gui, loginfx
    r = _repo()
    ld = gui.LoginDialog(r.db, False)
    assert isinstance(ld.brand, loginfx.CircleBackdrop)
    assert ld.width() == ld.height() and ld.width() >= 520                      # 100.29.0: النافذة نفسها دائرة (مربعة الحجم بلا إطار)

    class W:                                        # يكفي للنص الصادق عمّا يبقى شغّالاً
        automation_off, net_role = True, "main"
    ok, text = gui.ExitDialog._what_continues(W)
    assert ok and "AUREX" in text
    W.automation_off = False
    ok, _ = gui.ExitDialog._what_continues(W); assert not ok
