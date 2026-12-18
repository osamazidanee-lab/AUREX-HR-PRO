"""100.39.0 — المداومون حسب الأقسام، اختصار الأسماء المركبة، زر الرجوع، مركز الإعدادات الجديد، وتخصيص الواجهة لكل مستخدم."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import datetime

import pytest

from zkdesk import homecustom, uiprefs


class FakeRepo:
    def __init__(self):
        self.d = {}

    def setting(self, k, default=""):
        return self.d.get(k, default)

    def set_setting(self, k, v):
        self.d[k] = v


ADMIN = {"id": 1, "role": "admin", "perms": "*"}
USER = {"id": 7, "role": "user", "perms": "reports"}


def _items():
    t = datetime(2026, 12, 16, 8, 0)
    mk = lambda n, d, st, **k: dict({"name": n, "dept": d, "state": st, "first": t if st in ("in", "left") else None, "last": None,
                                     "late": False, "forgot": False, "month_over": False, "over_hours": 0, "today_sec": 3600, "open_from": None, "closed_sec": 0,
                                     "day_done": False, "month_warn": False, "id": n, "code": n, "dept_id": d}, **k)
    return [mk("خالد إبراهيم عوض الله", "المبيعات", "in"), mk("منى القدرة", "المبيعات", "in", late=True), mk("هبة ناصر", "المبيعات", "none"),
            mk("عمر الحلبي", "المحاسبة", "in"), mk("ليلى الأسطل", "المحاسبة", "left"), mk("دانة شعث", "الإنتاج", "leave"),
            mk("سامي شعث", "الإنتاج", "in", month_over=True, over_hours=3.5)]


# ---------------------------------------------------------------- منطق بلا واجهة
def test_uiprefs_defaults_and_normalize_reject_garbage():
    d = uiprefs.default()
    assert d["duty_view"] == "dept" and set(d["cards"]) == {c[0] for c in uiprefs.CARDS}
    p = uiprefs.normalize({"duty_view": "x", "font_scale": 999, "cards": {"docs": {"vis": 0, "size": "HUGE"}, "ghost": {}},
                           "custom": [{"id": "x_1", "source": "in"}] * 20, "order": {"bottom": ["quick", 5]}, "density": "?"})
    assert p["duty_view"] == "dept" and p["font_scale"] == 140 and p["density"] == "normal"
    assert p["cards"]["docs"] == {"vis": False, "size": "M"} and "ghost" not in p["cards"]
    assert len(p["custom"]) == uiprefs.MAX_CUSTOM and p["order"]["bottom"] == ["quick", "5"]
    assert uiprefs.normalize("garbage") == uiprefs.default()


def test_uiprefs_per_user_storage_default_layout_and_reset():
    r = FakeRepo(); p = uiprefs.default(); p["cards"]["quick"]["vis"] = False
    uiprefs.save(r, ADMIN, p); uiprefs.save(r, ADMIN, p, as_default=True)
    assert uiprefs.load(r, ADMIN)["cards"]["quick"]["vis"] is False
    assert uiprefs.load(r, USER)["cards"]["quick"]["vis"] is False            # بلا تخطيط خاص → تخطيط المدير الافتراضي
    uiprefs.set_perm(r, 7, "full"); mine = uiprefs.default(); mine["density"] = "compact"; uiprefs.save(r, USER, mine)
    assert uiprefs.load(r, USER)["density"] == "compact" and uiprefs.load(r, USER)["cards"]["quick"]["vis"] is True
    uiprefs.set_perm(r, 7, "none")
    assert uiprefs.load(r, USER)["density"] == "normal"                       # الممنوع يرى تخطيط المدير حتى لو له تخطيط قديم
    uiprefs.set_perm(r, 7, "full"); uiprefs.reset(r, USER)
    assert uiprefs.load(r, USER)["cards"]["quick"]["vis"] is False
    uiprefs.copy_to(r, ADMIN, 7)
    assert uiprefs.load(r, USER) == uiprefs.load(r, ADMIN)


def test_uiprefs_permission_levels():
    r = FakeRepo()
    assert uiprefs.can(r, ADMIN, "library") and uiprefs.level(r, ADMIN) == "full"
    assert not uiprefs.can_any(r, USER)                                       # الافتراضي: ممنوع
    uiprefs.set_perm(r, 7, "size")
    assert uiprefs.can(r, USER, "fonts") and not uiprefs.can(r, USER, "cards")
    uiprefs.set_perm(r, 7, "custom", ["cards", "bogus"])
    assert uiprefs.can(r, USER, "cards") and not uiprefs.can(r, USER, "library") and uiprefs.perm(r, 7)["allow"] == ["cards"]
    uiprefs.set_perm(r, 7, "full", locked=True)
    assert not uiprefs.can_any(r, USER)                                       # القفل يوقف كل شيء
    r.d["ui_perm_7"] = "{broken"
    assert uiprefs.perm(r, 7)["level"] == "none"


def test_uiprefs_order_custom_and_layouts():
    p = uiprefs.default()
    assert uiprefs.row_order(p, "bottom") == ["docs", "overtime", "coverage", "quick"]
    uiprefs.move(p, "bottom", "quick", -3); assert uiprefs.row_order(p, "bottom")[0] == "quick"
    uiprefs.swap(p, "bottom", "quick", "coverage"); assert uiprefs.row_order(p, "bottom")[0] == "coverage"
    ids = [uiprefs.add_custom(p, {"source": "in"})["id"] for _ in range(uiprefs.MAX_CUSTOM)]
    assert len(set(ids)) == uiprefs.MAX_CUSTOM and uiprefs.add_custom(p, {"source": "in"}) is None
    assert ids[0] in uiprefs.row_order(p, "bottom")
    uiprefs.remove_custom(p, ids[0]); assert ids[0] not in uiprefs.row_order(p, "bottom") and len(p["custom"]) == uiprefs.MAX_CUSTOM - 1
    uiprefs.save_layout(p, "عرض"); p["density"] = "comfort"
    q = uiprefs.use_layout(p, "عرض"); assert q["density"] == "normal" and "عرض" in q["layouts"]
    assert "عرض" not in uiprefs.drop_layout(q, "عرض")["layouts"]


def test_homecustom_compute_sources_without_queries():
    it = _items(); feed = {"week": [("2026-12-15", 4), ("2026-12-16", 6)], "pending": [{"title": "الإجازات", "value": 2}, {"title": "x", "value": 0}],
                           "docs": [{"kind": "عقد", "name": "أحمد", "days": 5}], "devices": {"devices": [{"name": "A", "online": True}, {"name": "B", "online": False}]}}
    c = homecustom.compute({"source": "in"}, it, feed); assert c["value"] == 4 and c["total"] == 7
    c = homecustom.compute({"source": "in", "group": "dept"}, it, feed); assert dict(c["rows"]) == {"المبيعات": 2, "المحاسبة": 1, "الإنتاج": 1}
    assert homecustom.compute({"source": "in", "dept": "المبيعات"}, it, feed)["value"] == 2
    assert homecustom.compute({"source": "late"}, it, feed)["rows"] == [("منى القدرة", 1)]
    assert homecustom.compute({"source": "over_hours"}, it, feed)["value"] == 3.5
    assert homecustom.compute({"source": "pending"}, it, feed)["value"] == 2
    assert homecustom.compute({"source": "week"}, it, feed)["value"] == 6
    d = homecustom.compute({"source": "devices"}, it, feed); assert (d["value"], d["total"]) == (1, 2)
    assert homecustom.compute({"source": "none", "threshold": 1}, it, feed)["alert"] is True
    assert homecustom.compute({"source": "docs"}, [], {})["value"] == 0
    s = homecustom.clean({"source": "DROP", "viz": "?", "color": "red", "refresh": 99, "threshold": "x"})
    assert (s["source"], s["viz"], s["color"], s["refresh"], s["threshold"]) == ("in", "number", homecustom.COLORS[0], 1, 0)
    for spec in homecustom.LIBRARY:
        assert homecustom.clean(spec)["source"] == spec["source"] and homecustom.clean(spec)["viz"] == spec["viz"]


def test_looks_keep_custom_cards_and_never_hide_duty():
    p = uiprefs.default(); uiprefs.add_custom(p, {"source": "late"})
    for key, _n, _d, _s in homecustom.LOOKS:
        q = uiprefs.normalize(homecustom.apply_look(p, key))
        assert len(q["custom"]) == 1 and q["cards"]["duty"]["vis"] is True
    assert homecustom.apply_look(p, "simple")["cards"]["docs"]["vis"] is False


# ---------------------------------------------------------------- الواجهة
pytest.importorskip("PySide6")
from test_v100350 import _close, _win      # noqa: E402


def test_short_name_compound_family_names():
    from zkdesk.gui.deptduty import short_name
    assert short_name("خالد إبراهيم محمود عوض الله") == "خالد عوض الله"
    assert short_name("رنا سعيد أبو شمالة") == "رنا أبو شمالة"
    assert short_name("عبد الرحمن محمد الشريف") == "عبد الرحمن الشريف"
    assert short_name("محمد علي صلاح الدين") == "محمد صلاح الدين"
    assert short_name("منى القدرة") == "منى القدرة" and short_name("أحمد") == "أحمد" and short_name("") == ""


def test_dept_groups_sorted_with_absent_split():
    from zkdesk.gui.deptduty import group
    it = _items(); g = group(it, None)
    assert g[0]["name"] == "المبيعات" and {x["name"] for x in g} == {"المبيعات", "المحاسبة", "الإنتاج"}      # الأكبر أولاً
    sales = g[0]
    assert sales["total"] == 3 and sales["now"] == 2 and len(sales["cards"]) == 2 and [a["name"] for a in sales["absent"]] == ["هبة ناصر"]
    assert len({x["color"] for x in g}) == 3


def test_back_button_hidden_on_home_and_history_works():
    from zkdesk.gui import backnav
    qa, r, w = _win()
    try:
        assert not w._hist and w.cur == "home"
        w.open("employees"); w.open("payroll")
        assert [k for k in w._hist] == ["home", "employees"]
        assert not w.stack.widget(w.index["home"]).findChildren(backnav.BackButton)   # الرئيسية بلا زر رجوع أبداً
        assert w.pages["employees"].findChildren(backnav.BackButton) and w.pages["payroll"].findChildren(backnav.BackButton)
        w.go_back(); assert w.cur == "employees"
        w.go_forward(); assert w.cur == "payroll"
        w.go_back(); w.go_back(); assert w.cur == "home" and not w._hist
        w.go_back(); assert w.cur == "home"
    finally:
        _close(w)


def test_settings_center_sections_overview_and_safe_import():
    from zkdesk.gui import setcenter
    qa, r, w = _win()
    try:
        b = setcenter.SettingsBody(w, r)
        assert b.keys[0] == "overview" and {"customize", "region", "company", "print", "prefs"} <= set(b.keys)
        assert b.nav.count() == len(setcenter.SECTIONS) == b.stack.count()
        assert not any(row.new.isVisibleTo(row) for row in b.rows)          # 100.53.0: بلا شارات «جديد» (شكل رسمي)
        qa.processEvents(); assert "SQLite" in b.k_db.val.text() and b.k_ver.val.text()
        # مفاتيح «الأكثر استخداماً» مربوطة بالإعداد الأصلي نفسه (مصدر واحد) وتُظهر شريط الحفظ
        from zkdesk.gui.empui import Switch
        most = b.pages[0].findChild(setcenter.QFrame, "mostbox"); sw = most.findChildren(Switch)[0]
        before = b.prefs.idle_sw.isChecked(); sw.setChecked(not before)
        assert b.prefs.idle_sw.isChecked() is (not before) and b.pending() == 1
        b._undo(); assert sw.isChecked() is before and b.pending() == 0
        # الاستيراد يطبّق المفاتيح المسموحة فقط — لا كلمات سر ولا ترخيص
        n = b.apply_import({"idle_min": "20", "admin_password": "x", "license_key": "y", "ui_prefs_1": "{}", "alert_sound": 1, "bad": {"a": 1}})
        assert n == 3 and r.setting("idle_min") == "20" and r.setting("admin_password", "") == "" and r.setting("license_key", "") == ""
        r.set_setting("mobile_secret", "s3cret")
        assert "mobile_secret" not in b._export_data() and "idle_min" in b._export_data()
        b.deleteLater()
    finally:
        _close(w)


def test_home_applies_user_layout_and_custom_cards():
    from zkdesk.gui import homecards
    qa, r, w = _win()
    try:
        w.resize(1920, 1080); w.show(); qa.processEvents(); hb = w.homebody
        p = uiprefs.default(); p["cards"]["docs"]["vis"] = False; p["cards"]["duty"]["vis"] = False; p["duty_view"] = "all"
        uiprefs.move(p, "bottom", "quick", -3); c = uiprefs.add_custom(p, {"source": "in", "viz": "hbars", "group": "dept"})
        w.apply_ui_prefs(uiprefs.normalize(p)); qa.processEvents()
        assert not hb.docs.isVisible() and hb.duty.isVisible() and hb.duty.view == "all"          # «المداومون» لا يُخفى
        assert hb.bot.itemAt(0).widget() is hb.quick and isinstance(hb.cards[c["id"]], homecards.CustomCard)
        hb.fit(1000); hb.fill_all({"week": [], "pending": [], "docs": []}, _items(), [])
        assert hb.cards[c["id"]].view.data["value"] == 4
        w.apply_ui_prefs(uiprefs.default()); qa.processEvents(); hb.fit(1000)
        # 100.50.1: التصميم المعتمد يخفي الصف السفلي القديم (الوثائق…) — الترتيب الافتراضي يرجع مع ذلك
        assert not hb.docs.isVisible() and c["id"] not in hb.cards and hb.bot.itemAt(0).widget() is hb.docs
    finally:
        _close(w)


def test_customizer_panel_live_edit_cancel_and_save():
    from zkdesk.gui import customizer
    qa, r, w = _win()
    try:
        w.resize(1920, 1080); w.show(); qa.processEvents(); hb = w.homebody
        p = customizer.open_panel(w); assert customizer.open_panel(w) is p
        p._picked("coverage"); assert hb.selected == "coverage"
        p._card_set("coverage", "vis", False); qa.processEvents(); assert "coverage" in hb.hidden and not hb.coverage.isVisible()
        p.cancel(); qa.processEvents(); assert "coverage" not in hb.hidden and w._customizer is None and hb._edit_cb is None
        p = customizer.open_panel(w); p._swapped("bottom", "docs", "quick"); p._add(dict(homecustom.LIBRARY[0])); p.save(True); qa.processEvents()
        saved = uiprefs.load(r, w.user)
        assert uiprefs.row_order(saved, "bottom")[0] == "quick" and len(saved["custom"]) == 1 and r.setting("ui_prefs_default")
        # مستخدم ممنوع: لا تُفتح اللوحة
        w.user = {"id": 9, "username": "u", "full_name": "u", "role": "user", "perms": "reports"}
        shown = []
        import zkdesk.gui.pages as pg
        old, pg.say = pg.say, lambda *a, **k: shown.append(a)
        try:
            w.open_customizer(); assert shown and w._customizer is None
        finally:
            pg.say = old
    finally:
        _close(w)


def test_new_strings_have_english():
    from zkdesk import i18n
    import re
    words = [t for _k, _i, t, s, _n in __import__("zkdesk.gui.setcenter", fromlist=["SECTIONS"]).SECTIONS for t in (t, s)]
    words += [t for _k, t, _r, _s in uiprefs.CARDS] + [t for _k, t, _d in uiprefs.LEVELS] + [t for _k, t in uiprefs.ALLOW]
    words += [t for _k, t, _i in homecustom.SOURCES] + [t for _k, t in homecustom.VIZ] + [s["title"] for s in homecustom.LIBRARY] + [n for _k, n, _d, _s in homecustom.LOOKS]
    for t in words:
        assert not re.search(r"[؀-ۿ]", i18n.T(t, "en")), t


def test_week_attendance_single_query_matches_per_day_counts():
    from datetime import date, timedelta
    from test_v100350 import _repo
    from zkdesk import homefeed
    r = _repo(); today = date(2026, 12, 16); calls = []
    for k, (day, codes) in enumerate(((0, "1 2 3"), (1, "1 1 2"), (3, "4"), (6, "1 2"), (7, "9"))):
        for n, c in enumerate(codes.split()):
            r.db.x("INSERT INTO punches(device_id, code, ts, source) VALUES(?,?,?,?)", (1, c, "%s 08:%02d:00" % ((today - timedelta(days=day)).isoformat(), n), "t"))
    one = r.db.one
    r.db.one = lambda *a, **k: (calls.append(a[0]), one(*a, **k))[1]
    wk = homefeed.week_attendance(r, today)
    assert len(calls) == 1 and [n for _d, n in wk] == [2, 0, 0, 1, 0, 2, 3] and wk[-1][0] == "2026-12-16" and wk[0][0] == "2026-12-10"
