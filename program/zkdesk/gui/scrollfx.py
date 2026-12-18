"""100.32.0 — شريط التمرير الذهبي بكل البرنامج + زر «↑ للأعلى» وعلامة «↓ في المزيد تحت» للصفحات والنوافذ الطويلة.

الشريط نفسه ستايل عام (SCROLL_QSS) يُضاف لستايل البرنامج بالوضعين. الزر والعلامة يُركَّبان تلقائياً على كل
QScrollArea (صفحات ونوافذ بمحتوى طويل) عبر مُرشّح أحداث على مستوى التطبيق — ولا يُركَّبان على الجداول والقوائم.
"""
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import QLabel, QPushButton, QScrollArea

from ..i18n import T

SCROLL_QSS = """
QScrollBar:vertical { background: rgba(148,163,184,.18); width: 12px; margin: 2px 1px; border: none; border-radius: 6px; }
QScrollBar::handle:vertical { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #D9B14F, stop:1 #B8901F);
    border: 1px solid #9A7414; border-radius: 5px; min-height: 48px; margin: 1px; }
QScrollBar::handle:vertical:hover, QScrollBar::handle:vertical:pressed { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #F0CF73, stop:1 #9A7414); margin: 0; border-radius: 6px; }
QScrollBar:horizontal { background: rgba(148,163,184,.18); height: 12px; margin: 1px 2px; border: none; border-radius: 6px; }
QScrollBar::handle:horizontal { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #D9B14F, stop:1 #B8901F);
    border: 1px solid #9A7414; border-radius: 5px; min-width: 48px; margin: 1px; }
QScrollBar::handle:horizontal:hover, QScrollBar::handle:horizontal:pressed { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #F0CF73, stop:1 #9A7414); margin: 0; border-radius: 6px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: none; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QPushButton#totop { background: #0B1430; color: #F3D98B; border: 1px solid #B8901F; border-radius: 13px; padding: 6px 14px; font-weight: 900; }
QPushButton#totop:hover { background: #1A2A66; }
QLabel#morehint { background: #FFF8E6; color: #8A6A1E; border: 1px solid #E9C46A; border-radius: 12px; padding: 3px 12px; font-weight: 900; font-size: 12px; }
"""

MIN_EXTRA = 120          # لازم يكون المحتوى أطول من المكان بهالمقدار على الأقل حتى تظهر العلامة/الزر


class _Fx(QObject):
    def __init__(self, area):
        super().__init__(area); self.area = area
        self.top = QPushButton("↑  " + T("للأعلى"), area); self.top.setObjectName("totop"); self.top.setCursor(Qt.PointingHandCursor)
        self.top.setProperty("royal_fixed", True); self.top.hide(); self.top.clicked.connect(lambda: area.verticalScrollBar().setValue(0))
        self.more = QLabel("↓  " + T("في المزيد تحت"), area); self.more.setObjectName("morehint"); self.more.setProperty("royal_fixed", True)
        self.more.setAttribute(Qt.WA_TransparentForMouseEvents); self.more.hide()
        # 100.39.1: العلامة كانت تضل فوق آخر سطر ظاهر (تغطي عنوان عمود أو اسم بطاقة) — بتبيّن 4 ثواني وبتختفي،
        # وبترجع بس لما يتغيّر طول المحتوى
        self._more_done = False; self._mx = -1
        self._more_t = QTimer(self); self._more_t.setSingleShot(True); self._more_t.setInterval(4000); self._more_t.timeout.connect(self._more_off)
        sb = area.verticalScrollBar(); sb.valueChanged.connect(self.sync); sb.rangeChanged.connect(lambda *_: self.sync())
        area.installEventFilter(self); QTimer.singleShot(0, self.sync)
        # 100.52.0: تمرير ناعم بعجلة الماوس (خطوة أكبر ومتحركة) — لوحة اللمس بتضل على طبيعتها
        self._anim = QPropertyAnimation(sb, b"value", self); self._anim.setDuration(220); self._anim.setEasingCurve(QEasingCurve.OutCubic)
        area.viewport().installEventFilter(self)

    def eventFilter(self, o, e):
        t = e.type()
        if t == QEvent.Wheel and o is not self.area:
            return self._wheel(e)
        if t in (QEvent.Resize, QEvent.Show, QEvent.LayoutDirectionChange):
            self.sync()
        return False

    def _wheel(self, e):
        try:
            if e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier) or not e.pixelDelta().isNull():
                return False
            dy = e.angleDelta().y()
            sb = self.area.verticalScrollBar()
            if not dy or sb.maximum() <= 0:
                return False
            step = max(80, int(self.area.viewport().height() * 0.22))
            base = self._anim.endValue() if self._anim.state() == QPropertyAnimation.Running else sb.value()
            target = max(sb.minimum(), min(sb.maximum(), int(base - dy / 120.0 * step)))
            if target == sb.value():
                return False
            self._anim.stop(); self._anim.setStartValue(sb.value()); self._anim.setEndValue(target); self._anim.start()
            e.accept(); return True
        except RuntimeError:
            return False

    def sync(self, *_):
        a = self.area
        try:
            sb = a.verticalScrollBar(); mx, v = sb.maximum(), sb.value()
        except RuntimeError:
            return
        long_ = mx > MIN_EXTRA and a.isVisible()
        rtl = a.layoutDirection() == Qt.RightToLeft
        self.top.adjustSize(); self.more.adjustSize()
        vw = a.viewport().geometry()
        x = vw.left() + 14 if rtl else vw.right() - self.top.width() - 14
        self.top.move(x, vw.bottom() - self.top.height() - 12)
        self.more.move(vw.center().x() - self.more.width() // 2, vw.bottom() - self.more.height() - 8)
        if mx != self._mx:
            self._mx = mx; self._more_done = False
        if v >= 30:
            self._more_done = True                           # المستخدم عرف إنه في تمرير
        show_more = long_ and v < 30 and not self._more_done
        if show_more and not self.more.isVisible():
            self._more_t.start()
        self.top.setVisible(long_ and v > 150); self.more.setVisible(show_more)
        if self.top.isVisible():
            self.top.raise_()
        if self.more.isVisible():
            self.more.raise_()


    def _more_off(self):
        self._more_done = True
        try:
            self.more.hide()
        except RuntimeError:
            pass


class Installer(QObject):
    """يركّب _Fx على كل QScrollArea تظهر (مرة واحدة لكل واحدة)."""
    def eventFilter(self, o, e):
        if (e.type() == QEvent.Show and isinstance(o, QScrollArea) and not o.property("_scrollfx") and not o.property("no_scrollfx")
                and o.verticalScrollBarPolicy() != Qt.ScrollBarAlwaysOff):
            o.setProperty("_scrollfx", True)
            try:
                _Fx(o)
            except RuntimeError:
                pass
        return False


_INST = []


def _on_show(o):
    if isinstance(o, QScrollArea) and not o.property("_scrollfx") and not o.property("no_scrollfx") \
            and o.verticalScrollBarPolicy() != Qt.ScrollBarAlwaysOff:
        o.setProperty("_scrollfx", True)
        try:
            _Fx(o)
        except RuntimeError:
            pass


def install(app):
    # 100.39.1: بلا مُرشّح خاص على البرنامج كله — مُرشّح الألوان (theme) بينادينا مع حدث Show (مُرشّح واحد بدل 3)
    if not _INST:
        from . import theme
        _INST.append(_on_show)
        if _on_show not in theme._ON_SHOW:
            theme._ON_SHOW.append(_on_show)
