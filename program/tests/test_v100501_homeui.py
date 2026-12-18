"""100.50.1 — تصميم الواجهة الرئيسية الجديد (الرمادي الفضي): «المداومون الآن» كل الأقسام جنب بعض بصفوف تنزل بعجلة
الماوس وكل المداومين ظاهرين بلا تقليب، أيقونات «غير مداومين/غادروا/تأخروا» لكل قسم، رأس بسطر واحد، صف سفلي واحد،
شريط جانبي للخيارات الأساسية بصلاحياته، والساعة بالنص."""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_v100410_duty import _app, _items  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

DEPTS = tuple("قسم %d" % k for k in range(1, 14))


def _board(w=1700, h=600, n=120):
    _app()
    from zkdesk.gui.deptduty import DeptBoard
    b = DeptBoard(); b.scroll = True; b.light = True; b.resize(w, h); b.set_items(_items(n, DEPTS)); return b


def _paint(w):
    from PySide6.QtGui import QImage
    img = QImage(w.size(), QImage.Format_ARGB32); img.fill(0); w.render(img); return img


def test_all_departments_and_all_on_duty_without_rotation():
    b = _board(); _paint(b)
    ncol, rows, total = b.scroll_layout(b.width())
    assert ncol >= 4 and sum(len(c) for _y, _h, c in rows) == len(b.groups) == 13
    assert set(b._rows_y) == set(g["name"] for g in b.groups)                 # كل قسم إله مكان (ولو تحت)
    ins = sum(1 for g in b.groups for i in g["cards"] if i.get("state") == "in")
    hits_before = len(b._hits)
    for _ in range(40):                                                        # بلا تقليب: نفس الشي مع الوقت
        b._t0 -= 6.0
    _paint(b); assert len(b._hits) == hits_before
    b.resize(b.width(), int(total) + 50); _paint(b)
    assert len(b._hits) == ins                                                  # كل المداومين ظاهرين بشاشة طويلة كفاية


def test_wheel_scrolls_and_jump_to_department():
    b = _board(h=400); _paint(b)
    assert b.max_off() > 0
    b.scroll_by(10 ** 6); assert b._off == b.max_off()
    b.scroll_by(-10 ** 6); assert b._off == 0
    last = b.groups[-1]["name"]; b.scroll_to(last)
    assert b._off == min(b.max_off(), b._rows_y[last]) and b._off > 0


def test_chips_count_not_on_duty_left_and_late():
    b = _board(); _paint(b)
    assert b._chiphits and {k for _r, _g, k in b._chiphits} == {"none", "left", "late"}
    g = b.groups[0]; src = [i for i in b.all_items if i["dept"] == g["name"]]
    assert len(b.chip_people(g, "left")) == sum(1 for i in src if i["state"] == "left")
    assert len(b.chip_people(g, "late")) == sum(1 for i in src if i["state"] == "in" and i["late"])
    assert len(b.chip_people(g, "none")) == sum(1 for i in src if i["state"] not in ("in", "left"))


def test_names_first_and_family_only():
    from zkdesk.gui.deptduty import short_name
    b = _board(); assert b._name("خالد نبيل عيسى الخطيب") == short_name("خالد نبيل عيسى الخطيب") == "خالد الخطيب"


def test_duty_header_is_one_line_with_departments_menu():
    _app()
    from zkdesk.gui.homecards import DutyShow
    d = DutyShow(); d.resize(1700, 600); d.fill(_items(60, DEPTS))
    assert d.board.scroll and d.board.light and d.show_sub.isHidden()
    head = d._head
    assert all(head.indexOf(b) >= 0 for b, _t in d.tabs.values())             # الحالات بنفس سطر العنوان
    assert head.indexOf(d.b_depts) >= 0
    d._jump(d.board.groups[-1]["name"]); assert d.dept_sel is None


def test_rail_respects_permissions_and_badges():
    _app()
    from zkdesk.gui.homecards import QuickRail
    r = QuickRail(lambda a: a in ("page:employees", "act:pull", "page:leaves"))
    assert set(r.btns) == {"page:employees", "act:pull", "page:leaves"}
    r.set_counts(leaves=3, loans=9, dev_off=True)
    assert r.btns["page:leaves"].badge == 3 and r.btns["act:pull"].dot
    got = []; r.activated.connect(got.append); r.btns["page:employees"].click()
    assert got == [{"action": "page:employees"}]
    full = QuickRail(); assert len(full.btns) == 12
    full.resize(112, 500); full.fit(500)                                     # 100.54.0: شاشة قصيرة: الأسماء بتضل والشريط بيتمرّر
    assert not any(b.compact for b in full.btns.values()) and all(b.isVisibleTo(full) for b in full.btns.values())
    full.show(); QApplication.processEvents()
    assert full.scroll.verticalScrollBar().maximum() > 0
    full.resize(112, 1000); QApplication.processEvents(); assert full.scroll.verticalScrollBar().maximum() == 0


def test_home_body_single_bottom_row():
    _app()
    from zkdesk.gui.homecards import HomeBody2
    hb = HomeBody2(); hb.resize(1700, 880); hb.fit(880)
    assert not hb.side.isVisibleTo(hb) and not hb.devices.isVisibleTo(hb)
    lay = hb.strip.layout(); order = [lay.itemAt(k).widget() for k in range(lay.count())]
    want = [hb.attweek, hb.strip.requests, hb.strip.absent, hb.strip.missing, hb.holidays]
    assert [w for w in order if w in want] == want
    assert hb.v.indexOf(hb.strip) > hb.v.indexOf(hb.duty) if hb.v.indexOf(hb.duty) >= 0 else True


def test_attweek_and_holidays_cards():
    _app()
    from datetime import date, timedelta
    from zkdesk.gui.homecards import AttWeekMini, HolidayMini
    a = AttWeekMini(); a.fill(_items(20), [("2026-12-13", 10), ("2026-12-14", 12)])
    assert 0 <= a.view.pct <= 100 and len(a.view.week) == 2

    class R:
        def holidays(self):
            return [{"day": (date.today() - timedelta(days=3)).isoformat(), "name": "قديمة"},
                    {"day": (date.today() + timedelta(days=8)).isoformat(), "name": "عيد"}]
    h = HolidayMini(); h.fill(R())
    assert h.num.text() == "1"


def test_version_and_notes():
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    from zkdesk.gui import app
    notes = open(os.path.join(root, "RELEASE_NOTES.txt"), encoding="utf-8").read()
    if app.VERSION == "100.50.1":                       # 100.51.0: الملاحظات للإصدار الحالي بس (الفحص صار بـ test_v100510_perf)
        assert notes.startswith("إصدار 100.50.1") and "المداومون الآن" in notes
    assert '#define AppVer "%s"' % app.VERSION in open(os.path.join(root, "installer_desktop.iss"), encoding="utf-8").read()
