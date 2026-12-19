"""100.39.1 — الواجهة الإنجليزية: ما يضل نص عربي ظاهر بصفحات الجوال والجدار والذكاء والتقارير والنظام (إلا أسماء الموظفين)."""
import os, re, sys

sys.path.insert(0, os.path.dirname(__file__))
from test_v100313_fit_lang import _t_literals
from zkdesk import i18n

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AR = re.compile(r"[؀-ۿ]")
FILES = ("permspage", "shield_pages", "smart_pages", "units_page", "cloud_ui", "extra_pages", "analytics", "sys_pages", "hr_pages", "pages", "netpage",
         "appctl_page", "syscenter", "settingsplus", "tamperpage")
PAGES = ("emplink", "mgrlink", "shield", "predict", "ask", "roster", "esign", "reports", "support", "auto", "units", "schedule", "followup", "status",
         "rules", "eos", "tamper", "charts", "network", "netdiag", "secsrv", "ports", "audit", "backup", "license", "appearance", "reportdesign", "health",
         "appctl")


def test_t_literals_have_english():
    """كل نص T() بالملفات اللي ترجمناها إله ترجمة إنجليزية كاملة."""
    missing = []
    for rel in FILES:
        for s in _t_literals(os.path.join(HERE, "zkdesk", "gui", rel + ".py")):
            if AR.search(s) and AR.search(i18n.T(s, "en")):
                missing.append((rel, s[:60]))
    assert not missing, missing[:15]


def test_dynamic_texts_translate():
    """نصوص بأرقام متغيّرة وأيام/أشهر وأسطر متعددة."""
    T = lambda s: i18n.T(s, "en")
    assert T("%d يوم حضور") % 3 == "3 attendance days"
    assert T("الأسبوع  %s → %s") % ("12-12", "18-12-2026") == "Week  12-12 → 18-12-2026"
    assert i18n.tr("غياب 11 أيام") == "Absent 11 days"
    for s in ("مرتبط بموافقتك\nمفتاح خاص بكل جوال", "الإثنين", "سبت", "ك2"):
        assert not AR.search(T(s)), s
    from zkdesk.gui import analytics
    old = i18n._LANG[:]
    try:
        i18n._LANG[:] = [i18n._PATH, "en", 1e18]
        assert analytics.month(0) == "Jan" and analytics.month(11) == "Dec"
    finally:
        i18n._LANG[:] = old


def _visible_arabic(top, names):
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QSpinBox, QTableWidget, QWidget
    tag = re.compile(r"<[^>]+>")
    out = []
    for x in [top] + top.findChildren(QWidget):
        if not x.isVisibleTo(top):
            continue
        t = []
        if isinstance(x, (QLabel, QAbstractButton)):
            t.append(x.text())
        elif isinstance(x, QTableWidget):
            t += [x.horizontalHeaderItem(j).text() for j in range(x.columnCount()) if x.horizontalHeaderItem(j)]
        elif isinstance(x, QComboBox):
            t += [x.itemText(i) for i in range(x.count())]
        elif isinstance(x, QSpinBox):
            t.append(x.suffix())
        for s in t:
            p = tag.sub(" ", s or "")
            if AR.search(p) and not names.search(p) and p.strip() != "م":
                out.append(p[:80])
    return out


def test_pages_have_no_arabic_in_english():
    from PySide6.QtWidgets import QApplication, QStackedWidget
    from test_v100350 import _win, _close
    old = i18n._LANG[:]
    i18n._LANG[:] = [i18n._PATH, "en", 1e18]
    app = QApplication.instance() or QApplication([])
    flt = i18n.install_auto(app)
    qa, r, w = _win()
    names = re.compile("أحمد|مدير")
    bad = {}
    try:
        w.resize(1366, 768); w.show()
        for k in PAGES:
            w.open(k)
            for _ in range(3):
                qa.processEvents()
            page = w.stack.currentWidget()
            found = _visible_arabic(page, names)
            body = page.widget() if hasattr(page, "widget") and page.widget() else page
            if hasattr(body, "go") and isinstance(getattr(body, "stack", None), QStackedWidget):     # تبويبات الجدار وربط الجوالات
                for i in range(1, body.stack.count()):
                    body.go(i)
                    for _ in range(3):
                        qa.processEvents()
                    found += _visible_arabic(page, names)
                body.go(0)
            if found:
                bad[k] = sorted(set(found))[:5]
    finally:
        if flt is not None:
            flt.timer.stop(); app.removeEventFilter(flt); app._auto_tr = None
        _close(w)
        i18n._LANG[:] = old
    assert not bad, bad
