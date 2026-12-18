"""100.39.0 — زر «رجوع»: يظهر فقط داخل الصفحات (بجانب اسم الصفحة بشريط عنوانها) ومخفي تماماً بالشاشة الرئيسية.
100.54.0: التصميم المعتمد «كبسولة بيضاء»: على الصفحات الفاتحة زر أبيض بإطار رمادي خفيف وسهم كحلي بدائرة زرقاء فاتحة،
وعلى شريط العنوان الكحلي نفس الشكل شفافاً بإطار أبيض. السهم الصغير ▾ يعرض آخر الصفحات المفتوحة.
اختصارات: Alt+← / Alt+→ ، زر الرجوع بالماوس ، Backspace (خارج حقول الكتابة)."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QLabel, QLayout, QMenu, QWidget

from ..i18n import T
from . import fonts

MAX_HIST = 12
BANNERS = ("pagehead", "emphero")



def _keys():
    """100.39.1: (اختصار الرجوع، اختصار التقدّم) حسب اتجاه الواجهة — بالعربي الرجوع Alt+→ (زي ما بيتسجّل بـ app)."""
    from PySide6.QtWidgets import QApplication
    rtl = QApplication.instance() is not None and QApplication.instance().layoutDirection() == Qt.RightToLeft
    return ("Alt+→", "Alt+←") if rtl else ("Alt+←", "Alt+→")

class BackButton(QAbstractButton):
    menu_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent); self.setCursor(Qt.PointingHandCursor); self.setObjectName("backcap"); self.setProperty("royal_fixed", True)
        self.setToolTip(T("رجوع للصفحة السابقة") + " (%s)" % _keys()[0]); self._hov = False; self.setFocusPolicy(Qt.NoFocus)

    def sizeHint(self):
        f = QFont(fonts.family()); f.setPixelSize(15); f.setBold(True)
        from PySide6.QtGui import QFontMetrics
        return QSize(QFontMetrics(f).horizontalAdvance(T("رجوع")) + 86, 42)

    minimumSizeHint = sizeHint

    def enterEvent(self, e):
        self._hov = True; self.update(); super().enterEvent(e)

    def leaveEvent(self, e):
        self._hov = False; self.update(); super().leaveEvent(e)

    def _menu_zone(self):
        rtl = self.layoutDirection() == Qt.RightToLeft
        return QRectF(0, 0, 26, self.height()) if rtl else QRectF(self.width() - 26, 0, 26, self.height())

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()) and self._menu_zone().contains(e.position()):
            self.setDown(False); self.menu_requested.emit(); return
        super().mouseReleaseEvent(e)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setLayoutDirection(Qt.LayoutDirectionAuto)
        rtl = self.layoutDirection() == Qt.RightToLeft; light = bool(self.property("on_light"))
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3); rad = r.height() / 2
        path = QPainterPath(); path.addRoundedRect(r, rad, rad)
        if light:
            p.fillPath(path, QColor("#F1F5FF" if self._hov else "#FFFFFF"))
            p.setPen(QPen(QColor("#2563EB" if self._hov else "#CBD5E1"), 1.3)); p.drawPath(path)
            circ, arrow, text, divc, chev = QColor("#DBE6FF" if self._hov else "#EEF2FF"), QColor("#1E3A8A"), QColor("#0F172A"), QColor("#E2E8F0"), QColor("#475569")
        else:
            p.fillPath(path, QColor(255, 255, 255, 46 if self._hov else 30))
            p.setPen(QPen(QColor(255, 255, 255, 140 if self._hov else 90), 1.3)); p.drawPath(path)
            circ, arrow, text, divc, chev = QColor(255, 255, 255, 60), QColor("#FFFFFF"), QColor("#FFFFFF"), QColor(255, 255, 255, 70), QColor(255, 255, 255, 210)
        d = r.height() - 10; cx = r.right() - 5 - d / 2 if rtl else r.left() + 5 + d / 2; c = QPointF(cx, r.center().y())
        p.setPen(Qt.NoPen); p.setBrush(circ); p.drawEllipse(c, d / 2, d / 2)
        s = 1 if rtl else -1                                        # السهم باتجاه «الرجوع»: يمين بالعربي، يسار بالإنجليزي
        pen = QPen(arrow, 2.3); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin); p.setPen(pen)
        p.drawLine(QPointF(c.x() - 6 * s, c.y()), QPointF(c.x() + 6 * s, c.y()))
        p.drawLine(QPointF(c.x() + 6 * s, c.y()), QPointF(c.x() + 1.5 * s, c.y() - 4.5)); p.drawLine(QPointF(c.x() + 6 * s, c.y()), QPointF(c.x() + 1.5 * s, c.y() + 4.5))
        f = QFont(fonts.family()); f.setPixelSize(15); f.setBold(True); p.setFont(f); p.setPen(text)
        tr = QRectF(r.left() + 26, r.top(), r.width() - 26 - d - 12, r.height()) if rtl else QRectF(r.left() + d + 12, r.top(), r.width() - 26 - d - 12, r.height())
        p.drawText(tr, Qt.AlignCenter, T("رجوع"))
        mz = self._menu_zone(); dx = mz.right() if rtl else mz.left()
        p.setPen(QPen(divc, 1)); p.drawLine(QPointF(dx, r.top() + 9), QPointF(dx, r.bottom() - 9))
        cc = QPointF(mz.center().x() + (2 if rtl else -2), r.center().y() + 1)       # سهم صغير ﹀ لقائمة آخر الصفحات
        pen = QPen(chev, 1.8); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin); p.setPen(pen)
        p.drawLine(QPointF(cc.x() - 4, cc.y() - 2), QPointF(cc.x(), cc.y() + 2)); p.drawLine(QPointF(cc.x(), cc.y() + 2), QPointF(cc.x() + 4, cc.y() - 2))
        p.end()


def _banner(page):
    """شريط عنوان الصفحة (اللافتة الملوّنة) وتخطيطه الأفقي — أو (None, None)."""
    head = getattr(page, "_head", None)
    if head is not None and not head.isHidden() and isinstance(head.layout(), QHBoxLayout):
        return head, head.layout()
    lay = page.layout()
    for i in range(min(3, lay.count() if lay is not None else 0)):
        w = lay.itemAt(i).widget()
        if isinstance(w, QFrame) and w is not head and not w.isHidden() and isinstance(w.layout(), QHBoxLayout) and w.layout().count() >= 2:
            return w, w.layout()
    return None, None


def attach(win, page, title=""):
    """يضيف الزر لصفحة مرة واحدة: بجانب اسم الصفحة بلافتتها، وإن لم تكن لها لافتة فبسطر رفيع أعلاها."""
    if getattr(page, "_backbtn", None) is not None:
        return page._backbtn
    b = BackButton(); b.clicked.connect(win.go_back); b.menu_requested.connect(lambda: history_menu(win, b))
    frame, lay = _banner(page)
    if lay is not None:
        idx = 0                                                     # بعد الأيقونة والعنوان مباشرة
        for i in range(lay.count()):
            it = lay.itemAt(i)
            if isinstance(it, QLayout) or it.layout() is not None:
                idx = i + 1; break
            idx = i + 1
            if i >= 1:
                break
        sep = QFrame(); sep.setFixedSize(1, 30); sep.setStyleSheet("background:rgba(255,255,255,70)"); sep.setProperty("royal_fixed", True)
        lay.insertWidget(idx, sep, 0, Qt.AlignVCenter); lay.insertWidget(idx + 1, b, 0, Qt.AlignVCenter)
        if frame.objectName() == "pagehead" and title:               # مسار صغير تحت/بجانب العنوان: «الرئيسية › الصفحة»
            for lb in frame.findChildren(QLabel):
                if lb.objectName() == "pagetitle":
                    lb.setToolTip(T("الرئيسية") + " › " + title); break
    else:
        row = QWidget(); row.setProperty("royal_fixed", True); h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(b); h.addStretch(); b.setProperty("on_light", True)      # 100.54.0: بلا المربع الكحلي حوله
        page.layout().insertWidget(0, row)
    page._backbtn = b
    return b


def history_menu(win, anchor):
    from .app import SECTIONS
    m = QMenu(anchor); m.setLayoutDirection(anchor.layoutDirection())
    seen = []
    for key in reversed(getattr(win, "_hist", [])):
        if key not in seen and key != win.cur:
            seen.append(key)
    if "home" not in seen:
        seen.append("home")
    head = m.addAction(T("رجوع إلى…")); head.setEnabled(False)
    for key in seen[:6]:
        title = T("الرئيسية") if key == "home" else T(SECTIONS.get(key, (key,))[0])
        m.addAction(title, lambda k=key: win.go_to(k))
    m.addSeparator(); tip = m.addAction("%s / %s  ·  Backspace  ·  %s" % (_keys() + (T("زر الرجوع بالماوس"),))); tip.setEnabled(False)
    m.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))
