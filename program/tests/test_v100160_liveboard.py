"""100.16.0: لوحة الدوام المباشرة + صلاحيات ظهور الأقسام + ساعات الدوام لتطبيق الجوال."""
import os
from datetime import datetime, timedelta

from zkdesk import liveboard as L, perms, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

NOW = datetime(2026, 12, 10, 14, 30, 0)                 # خميس


def _repo():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.add_department("المحاسبة"); r.add_shift("صباحية")
    for i, n in enumerate(["أحمد", "سارة", "منى"], 1):
        r.add_employee(code=str(i), name_ar=n, salary_type="monthly", base_salary=3000, hourly_rate=14, dept_id=1)
    d = NOW.date(); ps = []
    for dd in range(1, 10):
        day = (d - timedelta(days=dd)).isoformat()
        ps += [("1", day + " 08:00:00", 0, 0), ("1", day + " 19:30:00", 0, 0), ("2", day + " 08:00:00", 0, 0), ("2", day + " 16:00:00", 0, 0)]
    ps += [("1", d.isoformat() + " 05:00:00", 0, 0), ("2", d.isoformat() + " 08:20:00", 0, 0), ("2", d.isoformat() + " 08:20:10", 0, 0), ("2", d.isoformat() + " 12:00:00", 0, 0)]
    r.add_punches(0, ps, "manual")
    return r


def test_snapshot_states_and_counter():
    r = _repo(); items = {i["name"]: i for i in L.snapshot(r, NOW)}
    a, s, m = items["أحمد"], items["سارة"], items["منى"]
    assert a["state"] == "in" and a["today_sec"] == 9.5 * 3600 and a["day_done"] and a["day_over_sec"] == 1.5 * 3600
    assert s["state"] == "left" and s["today_sec"] == 3 * 3600 + 40 * 60 and s["late"] == 20 and not s["day_done"]      # البصمة المكررة خلال ثوانٍ تُهمل
    assert m["state"] == "none" and m["today_sec"] == 0 and m["under"] > 0
    assert L.live_seconds(a, NOW + timedelta(seconds=90)) == a["today_sec"] + 90 and L.live_seconds(s, NOW + timedelta(hours=1)) == s["today_sec"]
    assert a["hours"] > s["hours"] > 0 and a["days"] >= s["days"] and a["work_days"] >= 8 and all(d in (0, 1) for d in a["dots"])
    t = L.totals(list(items.values()), NOW)
    assert (t["in"], t["left"], t["none"], t["day_done"]) == (1, 1, 1, 1)
    assert L.fmt_hms(34200) == "09:30:00" and L.fmt_hms(34200, False) == "09:30"


def test_month_limit_alerts_and_cost():
    r = _repo(); L.set_limit(r, 1, 100); L.set_limit(r, 2, 80)
    items = {i["name"]: i for i in L.snapshot(r, NOW)}
    a, s = items["أحمد"], items["سارة"]
    assert a["month_over"] and a["over_hours"] > 0 and a["over_cost"] > 0 and a["custom_limit"] and not a["month_warn"]
    assert s["month_warn"] and not s["month_over"]                                   # ≥ 90% من الحد = برتقالي
    L.set_limit(r, 1, 0); assert 1 not in L.limits(r) and not {i["name"]: i for i in L.snapshot(r, NOW)}["أحمد"]["month_over"]
    r.set_setting("live_forgot_hours", "9"); assert {i["name"]: i for i in L.snapshot(r, NOW)}["أحمد"]["forgot"]


def test_arrange_filters_and_table():
    r = _repo(); items = L.snapshot(r, NOW)
    assert [i["name"] for i in L.arrange(items, "in")] == ["أحمد"] and len(L.arrange(items, "all")) == 3
    assert L.arrange(items, sort="long", now=NOW)[0]["name"] == "أحمد" and [i["name"] for i in L.arrange(items, query="سار")] == ["سارة"]
    assert L.arrange(items, dept=99) == [] and L.arrange(items, sort="alert")[0]["name"] == "أحمد"
    heads, rows = L.table(items, NOW); assert len(rows) == 3 and len(heads) == len(rows[0])
    assert L.period_range("prev", NOW.date())[0] == "2026-11" and L.period_range("week", NOW.date())[1].weekday() == 5
    assert len(L.snapshot(r, NOW, "week")) == 3 and all(i["state"] == "past" for i in L.snapshot(r, NOW, "prev"))


def test_telegram_events_once(monkeypatch):
    r = _repo(); L.set_limit(r, 1, 100); items = L.snapshot(r, NOW)
    ev, seen = L.new_events(r, items, NOW); assert any("تجاوز ساعات الشهر" in e for e in ev) and any("أكمل ساعات اليوم" in e for e in ev)
    sent = []
    from zkdesk import tgreport
    monkeypatch.setattr(tgreport, "conf", lambda repo: {"token": "t", "chat": "c"}); monkeypatch.setattr(tgreport, "send", lambda tk, ch, text, opener=None: sent.append(text))
    assert L.notify(r, items, NOW) == len(ev) and len(sent) == 1
    assert L.notify(r, items, NOW) == 0 and len(sent) == 1                             # لا تكرار لنفس الحدث
    r.set_setting("live_telegram", "0"); r.set_setting("live_notified", "{}"); assert L.notify(r, items, NOW) == 0


def test_mobile_payload_has_hours(monkeypatch):
    from zkdesk import mobile
    r = _repo(); monkeypatch.setattr(L, "datetime", type("D", (datetime,), {"now": classmethod(lambda c, tz=None: NOW)}))
    h = mobile.emp_hours(r, r.employee(1))
    assert h["state"] == "in" and h["today_sec"] == 34200 and h["month_hours"] > 0 and h["month_required"] > 0 and h["days"] >= 1 and h["open_from"].endswith("05:00:00")
    assert mobile.emp_hours(r, {"id": 999}) == {}


def test_section_permissions():
    from zkdesk.gui import app as gui
    assert "sec.liveboard" in perms.ALL and perms.SECTION_BASE["liveboard"] == "reports"
    full = perms.parse({"perms": "reports,employees"})
    assert perms.can_section(full, "liveboard") and perms.can_section(full, "employees")
    only = perms.parse({"perms": "", "perms_x": "sec.liveboard"})                                              # قسم واحد فقط بلا الصلاحية الأم
    assert perms.can_section(only, "liveboard") and not perms.can_section(only, "reports") and perms.page_can(only, "liveboard", "reports")
    assert not perms.page_can(only, "reports", "reports") and perms.can_section(set(), "guide")
    assert set(gui.SECTIONS) - set(perms.FREE_SECTIONS) - set(gui.ADMIN_ONLY_SECTIONS) - set(gui.APPROVER_SECTIONS) <= set(perms.SECTION_BASE)   # 101.1.0: طلبات الموافقة للمدير والمعتمدين. 100.42.0: الكاميرات لمدير النظام بس (ما بتنعطى)


def test_live_page_gui(qapp=None):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import livepage, pages
    pages.SYNC = True
    r = _repo(); L.set_limit(r, 1, 100)
    p = livepage.LivePage(r, None); p.resize(1300, 800); p.show(); p.reload()
    assert p.bydept.isChecked() and p.board.groups and p.board.groups[0]["name"] == "المحاسبة"   # 100.39.0: الافتراضي أعمدة الأقسام
    p.bydept.setChecked(False)
    assert len(p.items) == 3 and len(p.grid.rects) == 3 and p.k["month_over"].v.text() == "1"
    p._seg("in"); assert len(p._shown) == len([i for i in p.items if i["state"] == "in"])
    p._seg("out"); assert all(i["state"] != "in" for i in p._shown)
    p._seg("all"); p.bydept.setChecked(True); assert p.board.isVisible() and len(p.board.groups[0]["cards"]) + len(p.board.groups[0]["absent"]) == 3
    p.q.setText("منى"); assert [i["name"] for i in p._shown] == ["منى"]
    p.q.setText(""); p.grab()                                                          # الرسم لا يرمي خطأ
    assert livepage.accent(next(i for i in p.items if i["month_over"])) == livepage.RED
    d = livepage.DetailDialog(p, r, p.items[0]); d.lim.setValue(150); d.save(); assert L.limits(r)[p.items[0]["id"]] == 150
    w = livepage.WallWindow(p); w.resize(1200, 700); w.show(); w.grab(); assert len(w.grid.items) == len(p._shown); w.close(); p.close()


def test_english_composite_translation(monkeypatch):
    """100.16.0: الإنجليزي — أرقام متغيّرة، نصوص مركّبة، HTML، تواريخ، ورموز محيطة."""
    from zkdesk import i18n
    monkeypatch.setattr(i18n, "get_lang", lambda: "en"); i18n._cache.clear()
    assert i18n.tr("يُعرض 24 من 24 موظف") == "Showing 24 of 24 employees"
    assert i18n.tr("السبت 12 ديسمبر 2026") == "Saturday 12 December 2026"
    assert i18n.tr("⚠ فحص النظام · 2") == "⚠ System check · 2" and i18n.T("✚ فحص النظام") == "✚ System check"
    assert i18n.T("%d تنبيه، اضغط «إصلاح كل المشاكل»") % 3 == "3 alerts, click «Fix all problems»"
    assert i18n.tr("الموجودون الآن — داخل الدوام حالياً") == "Present now — On duty right now"
    assert i18n.tr("نهاري (يدوي)") == "Day (manual)" and i18n.tr("خريطة حضور كانون الأول 2026") == "Attendance map December 2026"
    assert "Manager dashboard on the phone</b>" in i18n.tr("📊 <b>لوحة المدير على الجوال</b> — حضور اليوم، المتأخرون، الغياب، الأقسام وحالة الأجهزة لحظياً.")
    assert i18n.tr("أحمد محمود") == "أحمد محمود" and i18n.tr("AUREX 100") == "AUREX 100"          # البيانات لا تُمس
    assert i18n.T("لوحة الدوام المباشرة") == "Live attendance board" and i18n.T("من %g ساعات") % 8 == "of 8 hours"
    monkeypatch.setattr(i18n, "get_lang", lambda: "ar"); assert i18n.T("لوحة الدوام المباشرة") == "لوحة الدوام المباشرة"


def test_english_sweep_translates_late_text(monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget
    from zkdesk import i18n
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(i18n, "get_lang", lambda: "en"); i18n._cache.clear()
    flt = i18n.install_auto(app); flt.timer.stop()
    try:
        w = QWidget(); v = QVBoxLayout(w); lb = QLabel("x"); v.addWidget(lb)
        t = QTableWidget(1, 2); t.setEditTriggers(QTableWidget.NoEditTriggers); t.setItem(0, 0, QTableWidgetItem("حاضر")); t.setItem(0, 1, QTableWidgetItem("أحمد محمود")); v.addWidget(t)
        w.show(); lb.setText("يُعرض 3 من 9 موظف"); w.title = "الموجودون الآن"          # نص تغيّر بعد الظهور + عنصر مرسوم
        flt.sweep()
        assert lb.text() == "Showing 3 of 9 employees" and t.item(0, 0).text() == "Present" and t.item(0, 1).text() == "أحمد محمود" and w.title == "Present now"
        w.close()
    finally:
        app.removeEventFilter(flt); flt.timer.stop(); app._auto_tr = None
