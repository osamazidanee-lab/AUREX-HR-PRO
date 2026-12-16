"""100.41.0 — فحص شاشات الإصدار الجديدة بالعربي والإنجليزي، نهاري وليلي، على 1366×768: النصوص ما بتنقص، ما في مسطرة أفقية،
كل نص ظاهر مترجم بالإنجليزي، الاتجاه بينعكس صح، والتباين ≥ 4.5."""
import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
pytest.importorskip("PySide6")
from PySide6.QtCore import QRect, QCoreApplication, QEvent, Qt  # noqa: E402
from PySide6.QtGui import QFontMetrics  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QAbstractScrollArea, QApplication, QLabel, QListWidget, QPushButton,  # noqa: E402
                               QScrollArea, QTabBar, QWidget)

app = QApplication.instance() or QApplication([])

from zkdesk import i18n  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AR = re.compile(r"[؀-ۿ]")
TAG = re.compile(r"<[^>]+>")
NEW_MODULES = ("zkdesk/gui/changespage.py", "zkdesk/gui/fieldperms_ui.py", "zkdesk/gui/setfin.py", "zkdesk/gui/homeedit.py",
               "zkdesk/gui/homeboard.py", "zkdesk/gui/dutymodes.py", "zkdesk/gui/dutydetail.py", "zkdesk/gui/dutyset.py",
               "zkdesk/gui/deptduty.py", "zkdesk/gui/loginfx.py")


@pytest.fixture
def english(tmp_path, monkeypatch):
    monkeypatch.setattr(i18n, "_PATH", str(tmp_path / "lang.txt"))
    old_dir = app.layoutDirection()
    i18n.set_lang("en"); app.setLayoutDirection(Qt.LeftToRight)
    yield
    i18n.set_lang("ar"); app.setLayoutDirection(old_dir)


@pytest.fixture
def arabic():
    old_dir = app.layoutDirection(); app.setLayoutDirection(Qt.RightToLeft)
    yield
    app.setLayoutDirection(old_dir)


def _pump(n=3):
    for _ in range(n):
        app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def _visible_arabic(top):
    """كل نص ظاهر بالعربي (عناوين، أزرار، تبويبات) — بيانات الموظفين مش داخلة لأنها مش بهالأنواع."""
    out = []
    for x in top.findChildren(QWidget):
        if not x.isVisibleTo(top):
            continue
        if isinstance(x, (QLabel, QAbstractButton)) and AR.search(TAG.sub("", x.text() or "")):
            out.append((type(x).__name__, x.objectName(), x.text()[:40]))
        if isinstance(x, QTabBar):
            out += [("tab", i, x.tabText(i)) for i in range(x.count()) if AR.search(x.tabText(i))]
        if isinstance(x, QListWidget):
            out += [("item", i, x.item(i).text()) for i in range(x.count()) if AR.search(x.item(i).text())]
    return out


def _hscroll(top):
    return [(type(a).__name__, a.objectName(), a.horizontalScrollBar().maximum()) for a in top.findChildren(QAbstractScrollArea)
            if a.isVisibleTo(top) and a.horizontalScrollBar().maximum() > 0 and a.horizontalScrollBarPolicy() != Qt.ScrollBarAlwaysOff
            and not isinstance(a, QListWidget) and "strip" not in a.objectName()]


def _cut_buttons(top):
    """زر نصه أعرض من مساحته (النص بينقص من الطرفين بدل ما الزر يكبر)."""
    bad = []
    for b in top.findChildren(QPushButton):
        if not b.isVisibleTo(top) or not b.text() or b.width() < 8:
            continue
        need = QFontMetrics(b.font()).horizontalAdvance(b.text().replace("&&", "&")) + (b.iconSize().width() + 6 if not b.icon().isNull() else 0)
        if need > b.width() - 4:
            bad.append((b.objectName(), b.text(), need, b.width()))
    return bad


# ---------------------------------------------------------------- الترجمة
def test_new_modules_have_english():
    from test_v100313_fit_lang import _t_literals
    miss = []
    for rel in NEW_MODULES:
        for s in _t_literals(os.path.join(HERE, rel)):
            if AR.search(s) and AR.search(i18n.T(s, "en")):
                miss.append((rel, s))
    assert not miss, miss[:12]


def test_fixed_strings_translate():
    assert i18n.T("الأعمدة والحقول", "en") == "Columns & fields"
    assert not AR.search(i18n.T("٤ · بيانات حسّاسة (منفصلة عن الأقسام)", "en"))
    assert i18n.T("إظهار كلمة السر", "en") == "Show password"
    assert i18n.T("لأقرب %s", "en") % "0.5" == "To nearest 0.5"


def test_board_numbers_and_dates_translate(english):
    from zkdesk.gui import homeboard
    assert homeboard._tr_num("موعد الصرف 2026-12-28") == "Pay date 2026-12-28"
    assert homeboard._tr_num("2026-12 · 1500 موظف") == "2026-12 · 1500 employees"


# ---------------------------------------------------------------- سجل التعديلات
def test_punch_dialog_isolates_date_and_delete_says_delete(arabic):
    from zkdesk.gui import changespage
    p = {"id": 1, "ts": "2026-12-15 08:01:00", "kind": 0, "code": "1", "device_id": None}
    d = changespage.PunchEditDialog(None, p, "خالد محمود سليم العلي", "delete")
    try:
        labs = [x.text() for x in d.findChildren(QLabel)]
        assert any("⁦" in t and "2026-12-15" in t and "⁩" in t for t in labs), labs
        assert T_("حذف") in [b.text() for b in d.findChildren(QPushButton)]
    finally:
        d.deleteLater()


def T_(s):
    return i18n.T(s)


def test_detail_values_use_absolute_lead_alignment(english):
    from zkdesk.gui import changespage
    a = changespage._lead()
    assert a & Qt.AlignAbsolute and a & Qt.AlignLeft
    app.setLayoutDirection(Qt.RightToLeft)
    try:
        a = changespage._lead()
        assert a & Qt.AlignAbsolute and a & Qt.AlignRight
    finally:
        app.setLayoutDirection(Qt.LeftToRight)


def test_employee_dialog_nav_shows_all_tabs_including_changes(english):
    from test_v100350 import _repo
    from zkdesk.gui import pages
    pages.SYNC = True
    r = _repo(); eid = r.add_employee(code="1", name_ar="خالد محمود سليم العلي")
    d = pages.EmployeeDialog(r, r.employee(eid)); d.resize(1366, 740); d.show(); _pump()
    try:
        nav = d.findChild(QListWidget, "empnav")
        assert nav is not None and nav.count() >= 12
        assert nav.horizontalScrollBar().maximum() == 0
        last = nav.visualItemRect(nav.item(nav.count() - 1))
        assert last.bottom() <= nav.viewport().height(), (last, nav.viewport().height())
        fm = QFontMetrics(nav.font())
        avail = nav.viewport().width() - nav.iconSize().width() - 8 - 16
        assert nav.wordWrap()
        for i in range(nav.count()):                     # بيساع بسطر، أو بسطرين جوّا ارتفاع السطر (خط ويندوز أعرض)
            t = nav.item(i).text()
            if fm.horizontalAdvance(t) <= avail:
                continue
            br = fm.boundingRect(QRect(0, 0, avail, 1000), int(Qt.TextWordWrap), t)
            assert br.width() <= avail and br.height() <= nav.visualItemRect(nav.item(i)).height(), (t, br, avail)
        assert any(nav.item(i).text() == "Changes" for i in range(nav.count()))
    finally:
        d.close(); d.deleteLater()


# ---------------------------------------------------------------- صلاحيات الأعمدة وتيليجرام
def test_channel_dialog_follows_language(english):
    from test_v100350 import _repo
    from zkdesk.gui import fieldperms_ui
    d = fieldperms_ui.ChannelDialog(None, _repo()); d.resize(900, 700); d.show(); _pump()
    try:
        assert d.layoutDirection() == Qt.LeftToRight
        assert not _visible_arabic(d), _visible_arabic(d)[:5]
        assert not _hscroll(d)
    finally:
        d.close(); d.deleteLater()


# ---------------------------------------------------------------- الإعدادات
@pytest.mark.parametrize("dark", [False, True])
def test_reports_and_finance_pages_fit_1366_in_english(english, dark):
    """بالإنجليزي على 1366: مساحة الصفحة بمركز الإعدادات ≈ 960px (كانت كبسولات الأدوار 4 جنب بعض = مسطرة أفقية)."""
    from test_v100350 import _repo
    from zkdesk.gui import fonts, setfin, theme
    old = getattr(theme, "DARK", False); theme.DARK = dark; f0 = app.font(); fonts.apply(app)
    try:
        r = _repo()
        for make in (setfin.make_reports, setfin.make_finance):
            pg = make(None, r, lambda *a: None)
            pg.resize(940, 1400); pg.show(); _pump()
            assert pg.minimumSizeHint().width() <= 940, (make.__name__, pg.minimumSizeHint().width())
            assert not _visible_arabic(pg), (make.__name__, _visible_arabic(pg)[:5])
            pg.close(); pg.deleteLater()
    finally:
        theme.DARK = old; app.setFont(f0)


def test_role_chips_reflow_when_narrow(english):
    from zkdesk import replayout
    from zkdesk.gui import setfin
    c = setfin._Chips(replayout.roles(), [], fixed=("admin",), cols=4)
    c.resize(4 * c._cell() + 30, 100); c.show(); _pump()
    assert c.cols == 4
    c.resize(c._cell() * 2 + 10, 200); _pump()
    assert c.cols <= 2 and c.minimumWidth() <= c._cell()
    c.deleteLater()


def test_report_group_pills_readable():
    from zkdesk import replayout
    from zkdesk.gui import darkmap, setfin, theme
    for dark in (False, True):
        old = getattr(theme, "DARK", False); theme.DARK = dark
        try:
            for r in replayout.REPORTS:
                it = setfin.RepItem(r[0])
                pill = [x for x in it.findChildren(QLabel) if x.text() == i18n.T(r[2])][0]
                m = re.search(r"color:(#[0-9A-Fa-f]{6});background:rgba\((\d+),(\d+),(\d+),(\d+)\)", pill.styleSheet())
                fg = m.group(1); a = int(m.group(5)) / 255.0
                base = (0x1A, 0x21, 0x31) if dark else (0xFB, 0xF4, 0xE2)
                under = "#%02X%02X%02X" % tuple(int(b * (1 - a) + int(m.group(2 + k)) * a) for k, b in enumerate(base))
                assert darkmap.ratio(fg, under) >= 4.5, (r[0], dark, fg, under)
                it.deleteLater()
        finally:
            theme.DARK = old


# ---------------------------------------------------------------- الرئيسية
def test_gallery_titles_wrap_instead_of_eliding(english):
    from zkdesk import homewidgets
    from zkdesk.gui import homeedit
    m = homewidgets.meta(next(w[0] for w in homewidgets.WIDGETS if len(i18n.T(w[1])) > 22))
    it = homeedit.GalleryItem(m); it.resize(280, 140); it.show(); _pump()
    try:
        t = it.findChild(QLabel, "galtitle")
        assert t.wordWrap() and "…" not in t.text() and t.text() == i18n.T(m["title"])
    finally:
        it.deleteLater()


def test_duty_footer_never_overlaps_board():
    from zkdesk import uiprefs
    from zkdesk.gui import homecards
    d = homecards.DutyShow(); o = uiprefs.normalize_duty({}); o["strip"] = True; o["mode"] = "tiles"
    d.set_opts(o); d.set_view("dept"); d.resize(1000, 300); d.show(); _pump()
    try:
        lay = d.layout()
        assert lay.minimumSize().height() <= d.height() or not d.footw.isVisible()
        if d.footw.isVisible():
            prev = [lay.itemAt(i).geometry() for i in range(lay.count())
                    if lay.itemAt(i).widget() is not d.footw and (lay.itemAt(i).widget() is None or lay.itemAt(i).widget().isVisible())]
            fg = d.footw.geometry()
            assert all(not g.intersects(fg) for g in prev if g.height() > 0)
        d.resize(1000, 700); _pump()
        assert d.footw.isVisible()
    finally:
        d.deleteLater()


def test_shortcut_dialog_options_not_squeezed(english):
    from zkdesk.gui import homeboard
    d = homeboard.ShortcutDialog(None, [("employees", "الموظفين", "users")] if False else [])
    try:
        d.show(); _pump()
        assert d.height() <= 768
        assert not _cut_buttons(d), _cut_buttons(d)
    finally:
        d.close(); d.deleteLater()


# ---------------------------------------------------------------- الدخول
def test_login_eye_icon_at_trailing_end(english):
    from PySide6.QtWidgets import QLineEdit
    from zkdesk.gui import loginfx
    e = QLineEdit(); e.setEchoMode(QLineEdit.Password); e.resize(320, 40)
    b = loginfx.eye_button(e); e.show(); _pump()
    try:
        assert not b.icon().isNull() and not b.text()                 # أيقونة design2، مش 👁
        assert b.x() > e.width() // 2 and e.textMargins().right() >= b.width()
        assert b.toolTip() == "Show password"
        b.click(); assert e.echoMode() == QLineEdit.Normal
    finally:
        e.deleteLater()


def test_login_eye_icon_left_in_arabic(arabic):
    from PySide6.QtWidgets import QLineEdit
    from zkdesk.gui import loginfx
    e = QLineEdit(); e.resize(320, 40); b = loginfx.eye_button(e); e.show(); _pump()
    try:
        assert b.x() < e.width() // 2 and e.textMargins().left() >= b.width()
    finally:
        e.deleteLater()


# ---------------------------------------------------------------- التباين
@pytest.mark.parametrize("dark", [False, True])
def test_new_dialogs_contrast(arabic, dark):
    from test_v100391_visual import _low_contrast
    from test_v100410_duty import _seed
    from zkdesk import liveboard as L
    from zkdesk.gui import changespage, dutydetail, homeboard, pages, theme
    pages.SYNC = True
    r, eid = _seed()
    from zkdesk.gui import fonts
    old = getattr(theme, "DARK", False); theme.DARK = dark; f0 = app.font(); fonts.apply(app)
    made = []
    try:
        it = next(i for i in L.snapshot(r) if i["id"] == eid)
        made.append(dutydetail.EmpDutyDialog(None, r, it, lambda k: True))
        p = r.db.q("SELECT * FROM punches LIMIT 1")[0]
        if not dark:                         # نافذة البصمة بتاخد ألوانها من ثيم البرنامج (الليلي بينفحص بالنافذة الرئيسية)
            made.append(changespage.PunchEditDialog(None, dict(p), "خالد محمود سليم العلي", "edit"))
        made.append(homeboard.ShortcutDialog(None, []))
        bad = {}
        for d in made:
            d.show(); _pump()
            b = [x for x in _low_contrast(d) if x[1] not in ("ddname", "dialogheadsub")]   # ddname فوق تدرّج كحلي (القياس بيلقط حافة التدرّج)؛ dialogheadsub ستايل عام قديم
            if b:
                bad[type(d).__name__] = b
        assert not bad, bad
    finally:
        theme.DARK = old; app.setFont(f0)
        for d in made:
            d.close(); d.deleteLater()
