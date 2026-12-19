"""101.1.0: دليل الاستخدام ومركز المساعدة والجولة التعريفية تطابق القوائم الحالية."""
import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _titles():
    from zkdesk.gui import app as A
    from zkdesk.gui import setcenter
    out = {}
    for g, keys in A.GROUPS:
        names = set()
        for k in keys:
            names.add(A.FAMILY_TITLES.get(k) or A.SECTIONS[k][0])
            for m in A.FAMILIES.get(k, ()):
                names.add(A.SECTIONS[m][0])
        out[g] = names
    out["الإعدادات"] = {t for _k, _i, t, _s, _x in setcenter.SECTIONS}
    return out


def _paths(text):
    for m in re.finditer(r"«([^«»]+)»", text):
        if " ‹ " in m.group(1):
            yield [x.strip() for x in m.group(1).split("‹")]


def _check(text, where):
    titles = _titles()
    bad = []
    for p in _paths(text):
        if p[0] in titles and p[1] not in titles[p[0]]:
            bad.append((where, " ‹ ".join(p)))
    return bad


def test_guide_and_help_menu_paths_exist():
    from zkdesk import helpcenter
    from zkdesk.gui import guide, tour
    bad = []
    for t, h in guide.TOPICS:
        bad += _check(h, t)
    for k, (_s, steps) in helpcenter.VISUAL.items():
        bad += _check(" ".join(steps), k)
    for t in helpcenter.TOPICS:
        bad += _check(t[4], t[0])
    for _i, t, s in tour.STEPS:
        bad += _check(s, t)
    assert not bad, bad


def test_help_steps_name_real_buttons():
    from zkdesk import helpcenter
    allv = " ".join(" ".join(v[1]) for v in helpcenter.VISUAL.values())
    assert "حفظ وتطبيق" not in allv and "من الإعدادات العامة" not in allv and "زر «تحديد»" not in allv
    assert "المساعدة والدعم" in " ".join(helpcenter.VISUAL["contactus"][1])
    assert "إضافة موظف" in helpcenter.VISUAL["employees"][1][0]
    assert "تحديد الظاهر" in helpcenter.VISUAL["select"][1][0]
    from zkdesk.gui import app as A
    for k, (sec, _st) in helpcenter.VISUAL.items():
        assert sec in A.SECTIONS or sec in A.REDIRECT, (k, sec)


def test_guide_covers_recent_features_in_both_languages():
    from zkdesk.gui import guide
    assert len(guide.TOPICS) == len(guide.TOPICS_EN)
    ar = " ".join(h for _t, h in guide.TOPICS)
    en = " ".join(h for _t, h in guide.TOPICS_EN)
    for w in ("الأبواب والتحكم بالدخول", "فحص الاتصال", "بموافقة المدير", "كل 6 ساعات", "ظاهرة أو مخفية", "ممنوع"):
        assert w in ar, w
    for w in ("Doors and access control", "Check connection", "Manager approval", "every 6 hours", "visible or hidden", "Forbidden"):
        assert w in en, w
    assert "قاعدة البيانات، الشبكة" not in ar and "بوابات الدخول" not in ar
    assert not re.search("[\u0600-\u06FF]", en)


def test_tour_text_matches_menus_and_is_translated():
    from zkdesk.gui import tour
    from zkdesk.gui.design2 import pix
    from zkdesk.i18n import T
    txt = " ".join(s for _i, _t, s in tour.STEPS)
    assert "الإعدادات" in tour.STEPS[1][2] and "آخر بند في كل قسم هو إعداداته" not in txt
    assert "Ctrl+K" in tour.STEPS[2][2]
    for ic, t, s in tour.STEPS:
        assert not re.search("[\u0600-\u06FF]", T(t, "en") + T(s, "en")), t
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    for ic, _t, _s in tour.STEPS:
        assert not pix({"menu": "grid", "back": "left"}.get(ic, ic), 28, "#D9B14F", 2.0).isNull(), ic


def test_help_center_is_translated_and_has_new_topics():
    from zkdesk import helpcenter
    from zkdesk.i18n import T
    keys = [t[0] for t in helpcenter.TOPICS]
    assert "doors" in keys and helpcenter.VISUAL["doors"][0] == "doors"
    assert any("فحص الاتصال" in x for x in helpcenter.VISUAL["iphone"][1])
    texts = [x for t in helpcenter.TOPICS for x in (t[1], t[2])] + [x for v in helpcenter.VISUAL.values() for x in v[1]]
    left = [x for x in texts if re.search("[\u0600-\u06FF]", T(x, "en"))]
    assert not left, left[:3]
