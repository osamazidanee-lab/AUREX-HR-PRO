"""100.39.1 — وضوح النصوص والأزرار: تباين النص مع خلفيته (WCAG) بالنهاري والليلي، الرمادي الباهت أغمق، النص فوق
الذهبي/الفاتح بيضل غامق بالليلي، الأيقونة ما بتلزق بنص الزر، أسماء أزرار الأيقونات بتساع، وأزرار الصف الواحد بنفس الارتفاع."""
import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
pytest.importorskip("PySide6")
from PySide6.QtCore import QRect, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QFont, QFontInfo, QFontMetrics, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QHBoxLayout, QLabel, QPushButton, QStyle, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

from zkdesk.gui import darkmap, theme  # noqa: E402

TAG = re.compile(r"<[^>]+>")
WORD = re.compile(r"[A-Za-z؀-ۿ]{3}")


# ------------------------------------------------------------------ دوال الألوان
@pytest.fixture(autouse=True)
def _app_font(request):
    """نقيس بخط البرنامج الحقيقي (Cairo). على ويندوز بلا شاشة الخط البديل رفيع، فبيطلع التباين أقل من الحقيقي."""
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import fonts
    qa = QApplication.instance() or QApplication([])
    cs = getattr(request.node, "callspec", None)
    # نوافذ الاختبارات القبلها بتضل مخفية بالذاكرة؛ تبديل الثيم بيعيد رسمها كلها (الفحص الكامل كان يعلّق هون دقايق).
    from PySide6.QtCore import QCoreApplication, QEvent
    for x in qa.topLevelWidgets():
        if type(x).__name__ == "MainWindow" and not x.isVisible():
            for t in (getattr(x, "_acct_timer", None), getattr(x, "_idle_timer", None)):
                if t is not None:
                    t.stop()
            x.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    if cs is not None and cs.params.get("dark"):
        # الوضع الليلي بيبدّل ثيم البرنامج كله؛ مع خط جديد للبرنامج كله بيعيد رسم كل نوافذ الاختبارات القبلها
        # (الفحص الكامل كان يعلّق هون). الوضع الليلي نجح بالخطين، فبيضل على الخط الافتراضي.
        yield
        return
    old = qa.font(); fonts.apply(qa)
    yield
    qa.setFont(old)


def test_fit_and_solid_reach_wcag():
    for c in ("#F59E0B", "#10B981", "#E5484D", "#C99A2E", "#19C6B7", "#94A3B8"):
        assert darkmap.ratio(theme.fit(c), "#FFFFFF") >= 4.5, c
        assert darkmap.ratio(theme.fit(c, "#16213F", 3.0), "#16213F") >= 3.0, c
        bg, fg = theme.solid(c)
        assert darkmap.ratio(bg, fg) >= 4.5, (c, bg, fg)
    assert theme.solid("#F59E0B") == ("#F59E0B", "#0B1430")          # البرتقالي بيضل برتقالي، النص كحلي


def test_legible_darkens_muted_text_only():
    css = "QLabel{color:#8A8FA3;background:#8A8FA3;border:1px solid #94A3B8} QPushButton:disabled{color:#94A3B8}"
    out = theme.legible(css)
    assert "color:#5F6479" in out and "background:#8A8FA3" in out and "solid #94A3B8" in out
    assert "QPushButton:disabled{color:#94A3B8}" in out                 # المعطّل بيضل باهت عن قصد
    assert theme.legible("font-size:12px;color:#7A84A3") == "font-size:12px;color:#5B6585"
    for old, new in theme.MUTED_FIX.items():
        assert darkmap.ratio(new, "#FFFFFF") >= 4.5, (old, new)


def test_dark_mode_keeps_dark_text_on_light_backgrounds():
    gold = "QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430} QPushButton:disabled{background:#E2E8F0;color:#94A3B8}"
    out = darkmap.convert(gold)
    assert "color:#0B1430" in out.split("}")[0]                          # فوق الذهبي: كحلي مش فاتح
    assert darkmap.convert("background:#F59E0B;color:#0B1430").endswith("color:#0B1430")
    # الأسطح البيضاء بتصير غامقة والنص بيفتح زي قبل
    assert darkmap.convert("color:#1E293B; background:#FFFFFF") == "color:%s; background:%s" % (darkmap.INK, darkmap.SURFACE)


# ------------------------------------------------------------------ قياس التباين من الرسم الفعلي
def _lum(c):
    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def _ratio(a, b):
    x, y = sorted((_lum(a), _lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def _contrast(img, box):
    """الخلفية = اللون الأكثر تكراراً بالصندوق؛ النص = أقوى 10% من البكسلات المختلفة عنها."""
    hist = {}
    for y in range(box.top(), box.bottom() + 1):
        for x in range(box.left(), box.right() + 1):
            p = img.pixel(x, y) & 0xFFFFFF
            hist[p] = hist.get(p, 0) + 1
    rgb = lambda p: ((p >> 16) & 255, (p >> 8) & 255, p & 255)
    bg = rgb(max(hist, key=hist.get))
    ink = sorted(((_ratio(rgb(p), bg), n) for p, n in hist.items() if _ratio(rgb(p), bg) > 1.25), reverse=True)
    if not ink:
        return 1.0
    need = max(4, sum(n for _, n in ink) // 10); acc = 0
    for r, n in ink:
        acc += n
        if acc >= need:
            return r
    return ink[-1][0]


def _low_contrast(top):
    # علامة «في المزيد تحت» بتختفي لحالها بعد 4 ثواني، فما نقيس النص اللي تحتها وهي ظاهرة.
    for m in top.findChildren(QLabel, "morehint"):
        m.hide()
    img = top.grab().toImage().convertToFormat(QImage.Format_RGB32); dpr = img.devicePixelRatio() or 1.0
    bad = []
    for x in top.findChildren(QWidget):
        if not x.isVisibleTo(top) or x.width() < 6 or x.height() < 6 or type(x).__name__ == "ActionTile":
            continue
        if isinstance(x, QLabel):
            t = x.text()
            if not WORD.search(TAG.sub("", t or "")):
                continue
            rect = x.contentsRect()
            if not (x.textFormat() == Qt.RichText or TAG.search(t)):
                fl = int(QStyle.visualAlignment(x.layoutDirection(), x.alignment())) | (int(Qt.TextWordWrap) if x.wordWrap() else 0)
                rect = QFontMetrics(x.font()).boundingRect(rect, fl, t).adjusted(-2, -1, 2, 1).intersected(rect)
        elif isinstance(x, QPushButton) and x.isEnabled() and WORD.search(x.text() or ""):
            rect = x.rect().adjusted(3, 3, -3, -3)
        else:
            continue
        vis = rect.intersected(x.visibleRegion().boundingRect())
        if vis.width() * vis.height() < 0.6 * rect.width() * rect.height() or vis.width() < 6 or vis.height() < 6:
            continue
        tl = x.mapTo(top, vis.topLeft())
        box = QRect(int(tl.x() * dpr), int(tl.y() * dpr), int(vis.width() * dpr), int(vis.height() * dpr)).intersected(img.rect())
        f = x.font(); need = 3.0 if QFontInfo(f).pixelSize() >= 18 else 4.5
        r = _contrast(img, box)
        if r < need:
            bad.append((type(x).__name__, x.objectName(), TAG.sub("", x.text())[:40], round(r, 2)))
    return bad


@pytest.mark.parametrize("dark", [False, True])
def test_main_pages_text_contrast(dark):
    from test_v100350 import _close, _win
    qa, r, w = _win()
    try:
        w.resize(1366, 768); w.show(); qa.processEvents()
        if dark:
            w.apply_appearance(True)
        bad = {}
        for key in ("home", "payclose", "contactus", "bcast", "followup", "reviews", "settings"):
            if key not in w.index:
                continue
            w.open(key)
            for _ in range(3):
                qa.processEvents()
            b = _low_contrast(w)
            if b:
                bad[key] = b
        assert not bad, bad
    finally:
        if dark:
            w.apply_appearance(False)
        _close(w)


def test_settings_center_and_menus_contrast():
    from test_v100350 import _close, _win
    from zkdesk.gui import setcenter
    qa, r, w = _win()
    try:
        w.resize(1366, 768); w.show(); qa.processEvents()
        b = setcenter.SettingsBody(w, r); b.setWindowFlags(Qt.Window); b.resize(1300, 680); b.show(); qa.processEvents()
        bad = _low_contrast(b); b.hide(); b.deleteLater()
        w._drop_group(0); qa.processEvents()
        pop = w._popup
        bad += _low_contrast(pop); pop.hide()
        assert not bad, bad
    finally:
        _close(w)


# ------------------------------------------------------------------ أزرار وأيقونات
def test_icon_buttons_have_gap_and_no_duplicate_emoji():
    from zkdesk.gui import pages
    b = pages.icon_btn("🔳 إنشاء الرمز والكود", lambda: None, "key", "", "")
    assert not b.text().startswith("🔳") and b.text().strip()
    assert b.iconSize().width() == b.iconSize().height() + 6                # هامش 3px على جنبي الأيقونة
    assert pages.icon_btn("→ الأحدث", lambda: None, "refresh", "", "").text().startswith("→")   # الأسهم إلها معنى
    assert pages._no_emoji("⚡") == "⚡"


def test_action_tile_labels_fit():
    from zkdesk.gui import pages
    long = ("تصدير وطباعة", "ترتيب أرقام البصمة", "إرسال الموظفين للجهاز", "سحب المستخدمين", "تسليم عهدة جديدة")
    for text in long:
        t = pages.ActionTile(text, "print"); t.resize(t.size())
        img = QImage(t.size(), QImage.Format_ARGB32); img.fill(0)
        p = QPainter(img); f = QFont(t.font()); f.setBold(True)
        r = QRectF(t.rect()).adjusted(2, 2, -2, -2); box = QRectF(r.x() + 3, r.top() + 43, r.width() - 6, r.height() - 44)
        ok = False
        for pt in (8.5, 8.0, 7.5, 7.0, 6.5):
            f.setPointSizeF(pt); p.setFont(f)
            if p.boundingRect(box, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, t.text()).height() <= box.height() + 1:
                ok = True
                break
        p.end()
        assert ok, text


def test_buttons_in_same_row_share_height():
    from test_v100350 import _close, _win
    qa, r, w = _win()
    try:
        w.resize(1366, 768); w.show(); qa.processEvents()
        bad = []
        for key in ("overtime", "audit", "contracts", "attsearch", "loans", "backup"):
            if key not in w.index:
                continue
            w.open(key); qa.processEvents()
            page = w.stack.currentWidget()
            for lay in page.findChildren(QHBoxLayout):
                bs = [lay.itemAt(i).widget() for i in range(lay.count())]
                bs = [b for b in bs if isinstance(b, QPushButton) and type(b).__name__ == "QPushButton" and b.isVisibleTo(page) and b.text().strip()]
                if len(bs) >= 2:
                    hs = [b.height() for b in bs]
                    if max(hs) - min(hs) > 6:
                        bad.append((key, [(b.text()[:18], b.height()) for b in bs]))
        assert not bad, bad
    finally:
        _close(w)


def test_page_head_alignment_and_no_stretch():
    from zkdesk.gui import pages
    from PySide6.QtWidgets import QSizePolicy
    prev = QApplication.layoutDirection(); QApplication.setLayoutDirection(Qt.RightToLeft)
    try:
        h = pages.head("SQL Server — قاعدة البيانات", "الحالة")
        t = h.findChild(QLabel, "pagetitle")
        assert t.alignment() & Qt.AlignAbsolute and t.alignment() & Qt.AlignRight   # عنوان بيبدأ بإنجليزي ما بينزاح لليسار
        assert h.sizePolicy().verticalPolicy() == QSizePolicy.Maximum              # اللافتة ما بتتمطّط
    finally:
        QApplication.setLayoutDirection(prev)


def test_contact_footer_shows_ampersand():
    src = open(os.path.join(os.path.dirname(__file__), "..", "zkdesk", "gui", "settingsplus.py"), encoding="utf-8").read()
    assert 'QLabel("Osama Zidan IT &amp; Communication' not in src
