"""100.52.1 — أداء الجهاز صار زر صغير بالشريط العلوي (مش شريط دايم بالرئيسية)، والنافذة بتنفتح بس عند الضغط."""
import os, sys

sys.path.insert(0, os.path.dirname(__file__))


def test_perf_button_popup_and_setting():
    from test_v100350 import _close, _win
    from zkdesk import uiprefs
    qa, r, w = _win()
    try:
        w.resize(1366, 768); w.show(); w.open("home"); qa.processEvents()
        assert w.perf_btn.isVisible()
        assert not w.sysbar_pop.isVisible()                       # مخفية لحد ما ينضغط الزر
        assert w.sysbar.window() is w.sysbar_pop                   # الخانات جوّا النافذة، مش على الرئيسية
        assert not w.sysbar_pop.bar.timer.isActive()              # ما في قياس وهي مسكّرة
        w.perf_btn.click(); qa.processEvents()
        assert w.sysbar_pop.isVisible() and w.sysbar_pop.bar.timer.isActive()
        assert len(w.sysbar.cells()) == 4
        w.sysbar_pop.hide(); qa.processEvents()
        assert not w.sysbar_pop.bar.timer.isActive()
        uiprefs.set_sysbar(r, w.user, False); w.apply_ui_prefs(); qa.processEvents()
        assert not w.perf_btn.isVisible()                         # الإعدادات بتخفي الزر كله
        uiprefs.set_sysbar(r, w.user, True); w.apply_ui_prefs(); qa.processEvents()
        assert w.perf_btn.isVisible()
    finally:
        _close(w)
