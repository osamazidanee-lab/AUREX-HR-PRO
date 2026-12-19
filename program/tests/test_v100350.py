"""100.35.0 — القائمة الملكية (تبويبات، بحث، المفضلة، الشارات) ومركز الإعدادات الجديد (مفاتيح، عدّادات، تغييرات مش محفوظة، بحث)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import json
import pytest
pytest.importorskip("PySide6")


def _repo():
    from zkdesk import schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


class FakeLic:
    info = {"features": ["hr"], "name": "x", "exp": None}
    def limits(self): return (0, 0)
    def has(self, f): return True


def _win():
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import pages, theme
    from zkdesk.gui import app as gui
    pages.SYNC = True
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    r = _repo(); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*"); r.set_setting("notif_tmr", "0")
    r.add_employee(code="1", name_ar="أحمد")
    w = gui.MainWindow(r, FakeLic(), {"id": 1, "username": "admin", "full_name": "مدير", "role": "admin", "perms": "*"})
    return qa, r, w


def _close(w):
    """نخبّي النافذة ونحذف القوائم ومراكز الإعدادات اللي عملها الاختبار حتى ما تتراكم للاختبارات اللي بعده."""
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    w._backup_done = True
    try:
        w._idle_timer.stop(); w.notify.stop()
    except Exception:
        pass
    t = getattr(w, "_acct_timer", None)          # 100.39.1: متابعة الحساب كل 30 ثانية — ما تضل شغّالة بنافذة مسكّرة
    if t is not None:
        t.stop()
    w.hide()
    for x in QApplication.topLevelWidgets():
        if x is not w and type(x).__name__ in ("RoyalNav", "SettingsCenter", "SettingsBody", "SettingsHubPage"):
            x.hide(); x.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def test_royal_nav_tabs_search_badges_and_favorites():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
    from zkdesk.gui import navroyal
    qa, r, w = _win()
    try:
        gi = next(i for i, (_n, items) in enumerate(w.nav_items) if any(k == "payroll" for k, *_ in items))
        nav = navroyal.RoyalNav(w, gi); nav.show_group(gi); qa.processEvents()
        items = w.nav_items[gi][1]
        assert [t.key for t in nav.tiles].count("payroll") == 1 and len(nav.tiles) == len(items)   # 100.39.0 (شكل 2): كل الصفحات أيقونات، بلا تكرار
        assert {t.key: t.badge.text() for t in nav.tiles}.get("ledger") == "جديد"
        nav._filter("الزيادات"); vis = [t.key for t in nav.tiles if not t.isHidden()]
        assert vis == ["raises"]
        opened = []; w.open = lambda k: opened.append(k)
        nav._enter(); assert opened == ["raises"] and r.setting("seen_raises_admin") == "1"
        # Alt+رقم بيبدّل المجموعة
        nav2 = navroyal.RoyalNav(w, 0); nav2.show_group(0)
        nav2.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_2, Qt.AltModifier)); assert nav2.gi == 1 and nav2.tabs[1].isChecked()
        nav2.close()
        # المفضلة = الأكثر فتحاً
        for _ in range(3):
            navroyal.count_use(w, "devices")
        navroyal.count_use(w, "leaves")
        fav = navroyal.favorites(w, items)
        assert fav[:2] == ["devices", "leaves"] and len(fav) == 4
        navroyal.flush_use(w)
        assert json.loads(r.setting("nav_use_admin"))["devices"] == 3 and navroyal.favorites(w, items)[0] == "devices"
    finally:
        _close(w)


def test_royal_nav_badge_is_not_a_stray_window():
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import navroyal
    qa, r, w = _win()
    try:
        before = {id(x) for x in QApplication.topLevelWidgets()}
        nav = navroyal.RoyalNav(w, 1); nav.show_group(1); qa.processEvents()
        new = [x for x in QApplication.topLevelWidgets() if id(x) not in before and x is not nav and x.isVisible()]
        assert not new                                                # كانت الشارة تطلع نافذة لحالها وتسكّر القائمة
        nav.close()
    finally:
        _close(w)


def test_settings_center_switches_counts_dirty_undo_save():
    from zkdesk.gui import setcenter, syscenter
    qa, r, w = _win()
    try:
        d = syscenter.SettingsCenter(w, r, "prefs"); b = d.body
        assert d.nav.count() == len(syscenter.SettingsCenter.SECTIONS) == len(setcenter.SECTIONS)
        assert b.keys[d.nav.currentRow()] == "prefs"
        p = b.prefs; row = b.rows[b.keys.index("prefs")]
        on0 = int(row.cnt.text().split("/")[0])
        h12 = p.h12.isChecked(); p.h12.setChecked(not h12)
        assert b.bar.isVisibleTo(b) and "1" in b.bar_lbl.text()
        assert int(row.cnt.text().split("/")[0]) == on0 + (1 if not h12 else -1)
        b._undo(); assert p.h12.isChecked() == h12 and not b.bar.isVisibleTo(b)
        p.h12.setChecked(True); b.alerts.n_sound.setChecked(False); b.alerts.w["alert_db_pct"].setValue(70)
        assert "3" in b.bar_lbl.text()
        b._save()
        assert r.setting("clock_12h") == "1" and r.setting("notif_sound") == "0" and r.setting("alert_db_pct") in ("70", 70)
        assert not b.bar.isVisibleTo(b)
        # القفل التلقائي: إطفاء المفتاح = 0 دقيقة
        p.idle_sw.setChecked(False); assert p.idle.value() == 0 and not p.idle.isEnabled()
        p.idle_sw.setChecked(True); assert p.idle.value() == 15
        b._undo(); d.body.bar.hide(); d.close()
    finally:
        _close(w)


def test_settings_search_and_card_state():
    from zkdesk.gui import setcenter, syscenter
    qa, r, w = _win()
    try:
        d = syscenter.SettingsCenter(w, r, "appearance"); b = d.body
        b.q.setText("ساعات الهدوء")
        assert b.keys[d.nav.currentRow()] == "alerts"
        cards = [c for c in b.alerts.findChildren(setcenter.SetCard) if not c.isHidden()]
        assert "ساعات الهدوء" in [c.title_ for c in cards] and "يضيء الجرس" not in [c.title_ for c in cards]
        assert d.nav.item(b.keys.index("prefs")).isHidden()
        b.q.setText(""); assert not d.nav.item(b.keys.index("prefs")).isHidden()
        card = next(c for c in b.alerts.findChildren(setcenter.SetCard) if c.sw is b.alerts.n_quiet)
        b.alerts.n_quiet.setChecked(True); assert card.state.text() == "مفعّل"
        b.alerts.n_quiet.setChecked(False); assert card.state.text() == "معطّل"
        b._undo(); d.close()
        hub = syscenter.SettingsHubPage(r, None, w); assert hub.body.nav.count() == len(setcenter.SECTIONS) and hub._head.isHidden()
    finally:
        _close(w)


def test_time_edits_show_hours_first_and_hidden_window_never_locks():
    import time
    from zkdesk.gui import syscenter
    qa, r, w = _win()
    try:
        r.set_setting("notif_tmr_at", "14:00")
        d = syscenter.SettingsCenter(w, r, "alerts")
        assert d.body.alerts.n_at.text() == "14:00"                   # كانت تطلع 00:14
        ap = syscenter.AlertsPanel(r); assert ap.n_at.text() == "14:00"
        d.close()
        w.hide(); w.idle_min = 1; w._idle_at = time.time() - 3600; w._locked = False
        w._idle_check(); assert not w._locked                         # نافذة مسكّرة ما بتطلب كلمة سر
    finally:
        _close(w)


def test_settings_saves_only_changes_and_asks_before_leaving(monkeypatch):
    from zkdesk.gui import bgmode, pages, setcenter, syscenter
    qa, r, w = _win()
    try:
        calls = []
        monkeypatch.setattr(bgmode, "set_wanted", lambda *a, **k: calls.append("bg"))
        monkeypatch.setattr(w, "disable_background", lambda: calls.append("off"), raising=False)
        monkeypatch.setattr(w, "enable_background", lambda: calls.append("on"), raising=False)
        d = syscenter.SettingsCenter(w, r, "alerts"); b = d.body
        r.set_setting("confirm_exit", "0")                            # تغيّر من مكان ثاني بعد ما انفتح المركز
        b.alerts.n_glow.setChecked(not b.alerts.n_glow.isChecked()); b._save()
        assert calls == [] and r.setting("confirm_exit") == "0"       # ما رجّعنا قيمة قديمة ولا لمسنا وضع الخلفية
        b.prefs.h12.setChecked(not b.prefs.h12.isChecked())
        asked = []
        monkeypatch.setattr(pages, "ask", lambda *a, **k: asked.append(1) or False)
        went = []; b._go_cb = lambda k: went.append(k)
        b._go("company"); assert asked and went == [] and b.pending()  # «لا» = منضل بالإعدادات
        monkeypatch.setattr(pages, "ask", lambda *a, **k: True)
        b._go("company"); assert went == ["company"] and not b.pending()
        # 100.53.0: صلاحيات: مستخدم ما بيقدر على «تطبيق الموظفين» → القسم ما بيظهر بإعدادات الأجهزة
        from zkdesk.gui import modset
        monkeypatch.setattr(w, "can_sec", lambda k: k != "appctl")
        b2 = modset.ModuleSettingsBody(w, r, "devices")
        assert b2.keys == ["auto"]
        monkeypatch.setattr(w, "can_sec", lambda k: True)
        assert modset.ModuleSettingsBody(w, r, "devices").keys == ["auto", "appctl"]
        d.close()
    finally:
        _close(w)


def test_royal_nav_hero_is_searchable_and_data_cached():
    from zkdesk.gui import navroyal
    qa, r, w = _win()
    try:
        gi = next(i for i, (_n, items) in enumerate(w.nav_items) if any(k == "payroll" for k, *_ in items))
        nav = navroyal.RoyalNav(w, gi); nav.show_group(gi); qa.processEvents()
        pay = next(t for t in nav.tiles if t.key == "payroll")
        nav.q.setText("كشف الرواتب"); assert not pay.isHidden()
        opened = []; w.open = lambda k: opened.append(k); nav._enter(); assert opened == ["payroll"]
        nav2 = navroyal.RoyalNav(w, gi); nav2.show_group(gi)
        nav2.q.setText("الزيادات"); assert next(t for t in nav2.tiles if t.key == "payroll").isHidden()
        # كل صفحة بالشريط لها قسم بالقائمة (لا صفحة ضايعة)
        for g2, (_n, its) in enumerate(w.nav_items):
            assert sum(len(x) for _s, x in navroyal.sections(its)) == len(its)
        n = []
        assert navroyal._cached(w, "x", lambda: n.append(1) or 5) == 5 and navroyal._cached(w, "x", lambda: n.append(1) or 6) == 5 and n == [1]
        nav2.close()
    finally:
        _close(w)
