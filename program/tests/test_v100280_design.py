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


def test_week_attendance():
    r = _repo()
    _punch(r, ["1", "2"], TODAY); _punch(r, ["1"], TODAY - timedelta(days=1))
    wk = homefeed.week_attendance(r, TODAY)
    assert len(wk) == 7 and wk[-1] == (TODAY.isoformat(), 2) and wk[-2][1] == 1


def test_panels_and_collect_never_crash():
    """100.29.0: بانتظار قرارك، الأمان والشبكة، أجهزة البصمة (مع موعد السحب التالي)."""
    r = _repo()
    r.save_device(None, "بوابة", "192.168.1.201")                        # لم تُسحب أبداً → غير متصل + تنبيه ذكي
    assert any(t == "devices" for *_x, t in homefeed.smart_alerts(r, TODAY))
    dv = homefeed.devices_panel(r)
    assert dv["devices"][0]["online"] is False and dv["devices"][0]["ip"] == "192.168.1.201" and "next" in dv
    pend = homefeed.pending_panel(r, TODAY)
    pay = next(x for x in pend if x["target"] == "payroll")
    assert pay["chip"] and pay["value"] == 15                             # يوم الصرف الافتراضي 28 ← 15 يوماً من 13 ديسمبر
    sec = homefeed.security_panel(r); assert set(sec) == {"attempts", "banned", "phones"}
    data = homefeed.collect(r, TODAY)
    assert set(data) == {"week", "pending", "security", "devices", "phones", "backup", "docs"}      # 100.31.0


def test_new_strings_translated():
    for s in ("بانتظار قرارك", "إجراءات سريعة", "الأمان والشبكة", "أجهزة البصمة", "المناوبون الآن", "حضور الأسبوع", "نسبة الحضور اليوم",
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
