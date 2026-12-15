"""100.37.0: سرعة وأداء — تغيير الألوان، أسماء «المداومون الآن»، حفظ الحقول المتغيّرة فقط، تجميع إيقاظ الجوالات."""
import os, sys, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QStackedWidget, QVBoxLayout, QWidget

APP = QApplication.instance() or QApplication([])


def test_short_name_first_and_family():
    from zkdesk.gui.homecards import short_name as s
    assert s("محمد عبد الرحمن أحمد الخطيب") == "محمد الخطيب"
    assert s("يوسف محمد صالح أبو سنينة") == "يوسف أبو سنينة"
    assert s("عبد الله إبراهيم ناصر الشريف") == "عبد الله الشريف"
    assert s("نور الهدى محمد الرجبي") == "نور الهدى الرجبي"
    assert s("حازم الحطاب") == "حازم الحطاب" and s("") == "" and s(None) == ""


def test_duty_grid_keeps_one_timer_on_resize():
    from PySide6.QtCore import QTimer
    from zkdesk.gui import homecards as H
    g = H.DutyShowGrid(); g.show()
    for w in (900, 950, 1000, 1100, 1200):
        g.resize(w, 160); APP.processEvents()
    assert len(g.findChildren(QTimer)) == 2                              # مؤقّت العدّاد (ثانية) + مؤقّت القلب — بلا تراكم


def test_changed_only_skips_unchanged_photos_and_numbers():
    from zkdesk.gui.pages import _changed_only
    old = {"name_ar": "سارة", "photo_b64": "AAAA", "hourly_rate": 10.0, "notes": None, "active": 1}
    new = {"name_ar": "سارة", "photo_b64": "AAAA", "hourly_rate": 10, "notes": "", "active": 1, "religion": "x"}
    assert _changed_only(old, new) == {"religion": "x"}
    assert _changed_only(old, dict(new, hourly_rate=12.5)) == {"religion": "x", "hourly_rate": 12.5}


def test_salary_edit_not_recorded_without_salary_change():
    from test_mobile import mk
    repo = mk(); eid = repo.add_employee(code="91", name_ar="خالد", hourly_rate=10, salary_type="hourly")
    assert repo.record_salary_edit(eid, {"name_ar": "خالد علي"}) is None


def test_phone_wakeups_are_coalesced():
    from zkdesk import livesig as L
    time.sleep(2 * L.WINDOW + .3)                                        # ما في إيقاظ معلّق من اختبار قبله
    v = L.version(); L.touched(table="employees"); a = L.version()
    for _ in range(20):
        L.touched(table="punches")
    assert a == v + 1 and L.version() == a                                # الأولى فوراً، والباقي بإيقاظ واحد بآخرها
    time.sleep(L.WINDOW + .3)
    assert L.version() == a + 1


def test_theme_switch_restyles_visible_only_and_hidden_on_show():
    from zkdesk.gui import theme
    theme.apply(APP, False)
    win = QWidget(); st = QStackedWidget(win); QVBoxLayout(win).addWidget(st)
    pages = []
    for _ in range(3):
        pg = QFrame(); v = QVBoxLayout(pg); lb = QLabel("x"); lb.setStyleSheet("background:#FFFFFF;color:#1E293B"); v.addWidget(lb)
        st.addWidget(pg); pages.append(lb)
    win.show(); APP.processEvents()
    theme.apply(APP, True); APP.processEvents()
    assert pages[0].styleSheet() != "background:#FFFFFF;color:#1E293B"    # الظاهر تلوّن
    assert pages[2].styleSheet() == "background:#FFFFFF;color:#1E293B"    # المخفي لسا ما انلمس
    st.setCurrentIndex(2); APP.processEvents()
    assert pages[2].styleSheet() != "background:#FFFFFF;color:#1E293B"    # وتلوّن أول ما ظهر
    theme.apply(APP, False); APP.processEvents()
    assert pages[2].styleSheet() == "background:#FFFFFF;color:#1E293B"
    win.close()
