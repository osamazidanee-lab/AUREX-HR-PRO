"""100.41.0 — «المداومون الآن»: طرق عرض من الإعدادات (الشكل الحالي 100.40.0 يبقى الافتراضي كما هو)، شريط الأقسام،
الاسم الأول + العائلة بكل مكان، بطاقة الموظف الكاملة، وخيارات تتطبّق فوراً — وسريعة مع 1500 موظف."""
import os
import re
import sys
import time
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

NAMES = ("محمد محمود سليم العلي", "عبد الرحمن يوسف حسن أبو زيد", "سارة إبراهيم فؤاد عوض الله", "خالد نبيل عيسى الخطيب", "ليلى حسن محمود النجار")


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _items(n=40, depts=("المبيعات", "الإنتاج", "المستودع", "تقنية المعلومات")):
    now = datetime.now(); out = []
    for k in range(n):
        d = depts[k % len(depts)]
        st = "in" if (k % 5 not in (3, 4) and d != "تقنية المعلومات") else ("left" if k % 5 == 3 and d != "تقنية المعلومات" else ("leave" if k % 7 == 0 else "none"))
        first = now - timedelta(minutes=30 + k) if st in ("in", "left") else None
        out.append({"id": k + 1, "code": str(k + 1), "name": NAMES[k % len(NAMES)], "dept": d, "dept_id": depts.index(d) + 1, "state": st,
                    "first": first, "last": (now - timedelta(minutes=5)) if st == "left" else first, "open_from": first if st == "in" else None,
                    "closed_sec": 600.0 if st == "left" else 0.0, "today_sec": 600.0 if st == "left" else 0.0, "late": 7 if k % 4 == 0 and first else 0,
                    "day_req": 8, "day_pct": 10, "day_done": False, "month_hours": 50, "limit": 160, "month_over": False, "days": 5, "work_days": 6})
    return out


# ---------------------------------------------------------------- الإعدادات (بلا واجهة)
def test_duty_defaults_keep_current_design():
    from zkdesk import uiprefs
    d = uiprefs.normalize_duty(None)
    assert d["mode"] == "classic" and d["strip"] is False and d["name"] == "short" and d["click"] == "details"
    assert d["left"] == "dim" and d["sort"] == "hours" and d["order"] == "total" and d["empty"] == "grey" and d["depts"] == []
    assert uiprefs.default()["duty"] == d
    bad = uiprefs.normalize_duty({"mode": "zzz", "strip": 1, "depts": ["أ", "", None], "size": "XXL"})
    assert bad["mode"] == "classic" and bad["strip"] is True and bad["depts"] == ["أ", "None"] and bad["size"] == "M"
    p = uiprefs.normalize({"duty": {"mode": "tiles"}})
    assert p["duty"]["mode"] == "tiles"


def test_save_duty_me_and_all_users():
    from test_v100350 import _repo
    from zkdesk import uiprefs
    r = _repo(); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*"); r.add_user("u2", "س", "Str0ng-Passw0rd!x", "viewer", "")
    admin = {"id": 1, "role": "admin", "perms": "*"}
    uid2 = [u["id"] for u in r.db.q("SELECT id FROM users WHERE username='u2'")][0]
    uiprefs.set_perm(r, uid2, "full")
    u2 = {"id": uid2, "role": "viewer", "perms": ""}
    uiprefs.save(r, u2, uiprefs.default())                                    # u2 عنده تخطيط خاص فيه
    uiprefs.save_duty(r, admin, {"mode": "table"}, for_all=False, period=10)
    assert uiprefs.load(r, admin)["duty"]["mode"] == "table" and uiprefs.load(r, admin)["duty_period"] == 10
    assert uiprefs.load(r, u2)["duty"]["mode"] == "classic"
    uiprefs.save_duty(r, admin, {"mode": "faces"}, for_all=True)
    assert uiprefs.load(r, u2)["duty"]["mode"] == "faces"                     # حتى اللي عنده تخطيط خاص
    assert uiprefs.normalize(uiprefs._json(r, "ui_prefs_default", {}))["duty"]["mode"] == "faces"


# ---------------------------------------------------------------- الأسماء
def test_name_formats_keep_compounds():
    from zkdesk.gui.deptduty import fmt_name, first_name, initials
    assert fmt_name("محمد محمود سليم العلي") == "محمد العلي"
    assert fmt_name("عبد الرحمن يوسف حسن أبو زيد") == "عبد الرحمن أبو زيد"
    assert fmt_name("سارة إبراهيم فؤاد عوض الله") == "سارة عوض الله"
    assert fmt_name("محمد محمود سليم العلي", "full") == "محمد محمود سليم العلي"
    assert fmt_name("عبد الرحمن يوسف حسن", "first") == first_name("عبد الرحمن يوسف حسن") == "عبد الرحمن"
    assert initials("محمد محمود سليم العلي") == "م ا"


def test_tip_and_all_view_use_short_name(monkeypatch):
    """DutyTip و«كل الموظفين» كانوا يكتبوا الاسم الرباعي — هلق الأول + العائلة."""
    _app()
    from PySide6.QtGui import QPainter
    from zkdesk.gui import homecards
    seen = []
    orig = QPainter.drawText

    def spy(self, *a):
        seen.extend(x for x in a if isinstance(x, str)); return orig(self, *a)
    monkeypatch.setattr(QPainter, "drawText", spy)
    it = _items(1)[0]
    t = homecards.DutyTip(); t.item = it; t.grab()
    g = homecards.DutyShowGrid(); g.compact = False; g.resize(1000, 300); g.set_items([it]); g.grab()
    assert "محمد العلي" in seen and "محمد محمود سليم العلي" not in seen
    it2 = dict(it, state="none", first=None, last=None, open_from=None)       # الغايب ما يطلع «على رأس العمل»
    seen.clear(); t.item = it2; t.grab()
    assert "لم يبصم" in seen and "على رأس العمل" not in seen


# ---------------------------------------------------------------- الترتيب والفلترة
def test_arrange_defaults_is_identity_and_options_work():
    from zkdesk.gui.deptduty import group
    from zkdesk.gui.dutymodes import arrange_groups, dept_state, strip_counts
    from zkdesk import uiprefs
    items = _items(40); d = uiprefs.normalize_duty({})
    base = group(items)
    same = arrange_groups(group(items), d)
    assert [g["name"] for g in same] == [g["name"] for g in base]
    assert [[i["id"] for i in g["cards"]] for g in same] == [[i["id"] for i in g["cards"]] for g in base]
    hid = arrange_groups(group(items), dict(d, empty="hide"))
    assert "تقنية المعلومات" not in [g["name"] for g in hid]
    only = arrange_groups(group(items), dict(d, depts=["الإنتاج"]))
    assert [g["name"] for g in only] == ["الإنتاج"]
    nol = arrange_groups(group(items), dict(d, left="hide"))
    assert all(i["state"] != "left" for g in nol for i in g["cards"])
    byname = arrange_groups(group(items), dict(d, order="name"))
    assert [g["name"] for g in byname] == sorted(g["name"] for g in byname)
    st = {g["name"]: dept_state(g, [i for i in items if i["dept"] == g["name"]])[0] for g in group(items)}
    assert st["تقنية المعلومات"] == "لا أحد الآن" and st["المبيعات"] in ("متصل", "نقص")
    rows = dict((n, (a, b)) for n, a, b in strip_counts(items))
    assert rows["تقنية المعلومات"][0] == 0 and rows["المبيعات"][1] == 10


# ---------------------------------------------------------------- اللوحة على الرئيسية
def test_classic_is_default_and_modes_switch_live():
    _app()
    from zkdesk.gui.homecards import DutyShow
    from zkdesk.gui import dutymodes
    d = DutyShow(); d.resize(1000, 520); d.show(); d.fill(_items(60))
    assert d.mode_board() is d.board and d.board.isVisible() and not d.boards and not d.strip.isVisible()
    assert d.board.arrange is None                                              # الشكل الحالي بلا أي تعديل
    for m, cls in (("scroll", dutymodes.ScrollBoard), ("tiles", dutymodes.TilesBoard), ("table", dutymodes.TableBoard), ("faces", dutymodes.FacesBoard)):
        d.set_opts({"mode": m, "strip": True})
        b = d.mode_board(); assert isinstance(b, cls) and b.isVisible() and not d.board.isVisible() and d.strip.isVisible()
        assert b.groups and b.grab().width() > 0
    d.set_opts({})
    assert d.board.isVisible() and all(not b.isVisible() for b in d.boards.values()) and not d.strip.isVisible()
    d.hide()


def test_strip_filters_and_click_opens_details():
    _app()
    from zkdesk.gui.homecards import DutyShow
    d = DutyShow(); d.resize(1000, 520); d.show(); d.set_opts({"mode": "table", "strip": True}); d.fill(_items(40))
    d._pick_dept("الإنتاج")
    assert {i["dept"] for g in d.mode_board().groups for i in g["cards"] + g["absent"]} == {"الإنتاج"}
    got = []; d.emp_clicked.connect(got.append); d.open_board.connect(lambda: got.append("board"))
    it = d.mode_board().groups[0]["cards"][0]; d.mode_board().clicked.emit(it)
    assert got == [it]
    d.set_opts({"mode": "table", "click": "board"}); d.mode_board().clicked.emit(it)
    assert got[-1] == "board"
    d.hide()


def test_scroll_board_scrolls_and_collapses():
    _app()
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from zkdesk.gui.homecards import DutyShow
    d = DutyShow(); d.resize(1000, 520); d.show(); d.set_opts({"mode": "scroll"}); d.fill(_items(200))
    b = d.mode_board(); b.resize(960, 360); b._relayout(); b.grab()
    assert b.content > b.height()
    ev = QWheelEvent(QPointF(50, 50), QPointF(50, 50), QPoint(0, 0), QPoint(0, -240), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    b.wheelEvent(ev); assert b.off > 0
    h0 = b.content; b.toggle(b.groups[0]["name"]); assert b.content < h0
    d.set_opts({"mode": "scroll", "collapse": False}); h1 = b.content; b.toggle(b.groups[1]["name"]); assert b.content == h1
    d.hide()


def test_tiles_open_department():
    _app()
    from zkdesk.gui.homecards import DutyShow
    d = DutyShow(); d.resize(1000, 520); d.show(); d.set_opts({"mode": "tiles"}); d.fill(_items(60))
    b = d.mode_board(); b.resize(960, 400); b._relayout(); n0 = len(b._lay)
    b.toggle(b.groups[0]["name"]); assert len(b._lay) == n0 + 1 and b.open == b.groups[0]["name"]
    b.grab(); assert any(isinstance(x, dict) for _r, x in b._hits)
    d.hide()


def test_hover_pause_freezes_classic_flip():
    _app()
    from zkdesk.gui.deptduty import DeptBoard
    b = DeptBoard(); b.period = 0.01; b.opts = {"hover_pause": True}
    b._t0 = time.monotonic() - 1.0; s = b._step()
    b._freeze = s; time.sleep(.05); assert b._step() == s


def test_blink_on_new_punch():
    from zkdesk.gui.dutymodes import new_flashes
    a = _items(5); m, fresh = new_flashes({}, a); assert fresh == []
    b = [dict(x) for x in a]; b[0]["last"] = datetime.now()
    _m2, fresh = new_flashes(m, b); assert fresh == [b[0]["id"]]


def test_fast_with_1500_employees():
    """1500 موظف: التعبئة والرسم لكل طريقة عرض أقل بكتير من ثانية (الظاهر فقط يُرسم)."""
    _app()
    from zkdesk.gui.homecards import DutyShow
    depts = tuple("قسم %d" % k for k in range(25))
    items = _items(1500, depts)
    d = DutyShow(); d.resize(1000, 520); d.show()
    for m in ("classic", "scroll", "tiles", "table", "faces"):
        d.set_opts({"mode": m, "strip": True})
        t = time.perf_counter(); d.fill(items); d.mode_board().grab(); dt = time.perf_counter() - t
        assert dt < 1.5, (m, dt)
    d.hide()


# ---------------------------------------------------------------- بطاقة الموظف
def _seed():
    from test_v100350 import _repo
    r = _repo(); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")
    did = r.add_department("المبيعات", manager="سارة الخطيب")
    eid = r.add_employee(code="1042", name_ar="خالد محمود سليم العلي", dept_id=did, phone="0791234521", hire_date="2021-03-14", job_title="مندوب مبيعات")
    r.save_device(None, "بوابة المدخل", "10.0.0.5"); dev = r.db.q("SELECT id FROM devices")[0]["id"]
    now = datetime.now()
    # بصمة اليوم: قبل ساعتين، أو أقرب لنص الليل إذا الاختبار شغّال بين 12 و2 بالليل (كانت تطلع بصمة مبارح)
    back = min(timedelta(hours=2), now - now.replace(hour=0, minute=0, second=0, microsecond=0))
    r.add_punches(dev, [("1042", (now - back).strftime("%Y-%m-%d %H:%M:%S"), 0, 0)])
    return r, eid


def test_employee_info_full_and_perm_gated():
    from zkdesk import dutyinfo
    r, eid = _seed()
    info = dutyinfo.employee_info(r, eid)
    assert info["name"] == "خالد محمود سليم العلي" and info["code"] == "1042" and info["dept"] == "المبيعات" and info["job"] == "مندوب مبيعات"
    assert info["first"]["dev"] == "بوابة المدخل" and len(info["punches"]) == 1 and info["state"] == "in"
    assert info["phone"] == "079 ••• 4521" and info["hire"] == "2021-03-14" and info["manager"] == "سارة الخطيب"
    assert info["leave_left"] is not None and info["pending"] == [] and info["loan_left"] == 0
    assert info["month"]["present"] >= 1 and info["methods"]
    low = dutyinfo.employee_info(r, eid, can=lambda k: k == "reports")
    assert low["phone"] is None and low["loan_left"] is None and low["leave_left"] is None and low["hire"] is None and low["month"] is not None
    assert dutyinfo.mask_phone("0791234521") == "079 ••• 4521"


def test_detail_dialog_renders_light_and_dark():
    _app()
    from zkdesk.gui import dutydetail, pages, theme
    pages.SYNC = True
    r, eid = _seed()
    from zkdesk import liveboard as L
    it = next(i for i in L.snapshot(r) if i["id"] == eid)
    for dark in (False, True):
        old = getattr(theme, "DARK", False); theme.DARK = dark
        try:
            d = dutydetail.EmpDutyDialog(None, r, it, lambda k: k != "employees.edit")
            assert d.info and d.info["name"] == "خالد محمود سليم العلي"
            assert not d.btns["edit"].isEnabled() and d.btns["file"].isEnabled()
            img = d.grab(); assert img.width() <= 1366 and img.height() <= 768
            got = []; d.action.connect(got.append); d.btns["month"].click(); assert got == ["month"]
        finally:
            theme.DARK = old


# ---------------------------------------------------------------- الإعدادات
def test_settings_page_applies_live_and_saves():
    _app()
    from test_v100350 import _close, _win
    from zkdesk import uiprefs
    from zkdesk.gui import dutyset, setcenter
    qa, r, w = _win()
    try:
        assert "home" in [k[0] for k in setcenter.SECTIONS]
        sb = setcenter.SettingsBody(w, r); pg = sb._ensure(sb.keys.index("home"))
        assert isinstance(pg, dutyset.DutySettings)
        pg.cards["tiles"].picked.emit("tiles")
        assert uiprefs.load(r, w.user)["duty"]["mode"] == "tiles"
        assert w.homebody.duty.opts["mode"] == "tiles" and w.homebody.duty.mode_board().__class__.__name__ == "TilesBoard"
        pg._ui["strip"].setChecked(True); assert w.homebody.duty.opts["strip"] is True
        pg._set("name", "full"); assert w.homebody.duty.grid.name_fmt == "full"
        pg._set_period(10); assert uiprefs.load(r, w.user)["duty_period"] == 10
        pg.reset(); assert uiprefs.load(r, w.user)["duty"] == uiprefs.normalize_duty({})
        assert w.homebody.duty.mode_board() is w.homebody.duty.board
    finally:
        _close(w)


def test_settings_page_dark_and_fits():
    _app()
    from test_v100350 import _close, _win
    from zkdesk.gui import dutyset, theme
    qa, r, w = _win()
    old = getattr(theme, "DARK", False)
    try:
        for dark in (False, True):
            theme.DARK = dark
            pg = dutyset.DutySettings(w, r); pg.resize(1000, 900); pg.show(); qa.processEvents()
            assert pg.minimumSizeHint().width() <= 1030
            assert pg.grab().width() > 0; pg.hide()
    finally:
        theme.DARK = old; _close(w)


def test_new_strings_translated():
    from test_v100313_fit_lang import _t_literals
    from zkdesk import i18n, uiprefs
    from zkdesk.gui import dutyset
    ar = re.compile(r"[؀-ۿ]")
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    miss = []
    for rel in ("zkdesk/gui/dutymodes.py", "zkdesk/gui/dutydetail.py", "zkdesk/gui/dutyset.py", "zkdesk/gui/deptduty.py"):
        for s in _t_literals(os.path.join(here, rel)):
            if ar.search(s) and ar.search(i18n.T(s, "en")):
                miss.append(s)
    dyn = [t for _k, t, d in uiprefs.DUTY_MODES] + [d for _k, _t, d in uiprefs.DUTY_MODES] + [t for v in dutyset.OPTS.values() for _x, t in v]
    dyn += [t for _x, t in dutyset.PERIODS] + ["الشاشة الرئيسية", "المداومون الآن وطريقة عرضهم"]
    miss += [s for s in dyn if ar.search(i18n.T(s, "en"))]
    assert not miss, miss[:10]
