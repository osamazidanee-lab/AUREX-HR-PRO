"""100.39.0 — زر «رجوع» المعتمد: كبسولة بإطار ذهبي ودائرة ذهبية بسهم، تظهر فقط داخل الصفحات (بجانب اسم الصفحة
بشريط عنوانها) ومخفية تماماً بالشاشة الرئيسية. السهم الصغير ▾ يعرض آخر الصفحات المفتوحة.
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
        return QSize(QFontMetrics(f).horizontalAdvance(T("رجوع")) + 86, 46)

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
        rtl = self.layoutDirection() == Qt.RightToLeft; r = QRectF(self.rect()).adjusted(4, 4, -4, -4); rad = r.height() / 2
        glow = QColor(243, 217, 139, 70 if self._hov else 38); p.setPen(QPen(glow, 4)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), rad + 1.5, rad + 1.5)
        g = QLinearGradient(r.topLeft(), r.bottomRight()); g.setColorAt(0, QColor(255, 255, 255, 64 if self._hov else 46)); g.setColorAt(1, QColor(255, 255, 255, 16))
        path = QPainterPath(); path.addRoundedRect(r, rad, rad); p.fillPath(path, QColor(14, 24, 56, 120)); p.fillPath(path, g)
        p.setPen(QPen(QColor(243, 217, 139, 235), 1.5)); p.drawPath(path)
        d = r.height() - 8; cx = r.right() - 4 - d / 2 if rtl else r.left() + 4 + d / 2; c = QPointF(cx, r.center().y())
        cg = QLinearGradient(QPointF(cx - d / 2, c.y() - d / 2), QPointF(cx + d / 2, c.y() + d / 2)); cg.setColorAt(0, QColor("#FDE68A")); cg.setColorAt(.6, QColor("#D4A843")); cg.setColorAt(1, QColor("#B8892E"))
        p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 60)); p.drawEllipse(QPointF(c.x(), c.y() + 1.5), d / 2, d / 2); p.setBrush(cg); p.drawEllipse(c, d / 2, d / 2)
        s = 1 if rtl else -1                                        # السهم باتجاه «الرجوع»: يمين بالعربي، يسار بالإنجليزي
        pen = QPen(QColor("#0E1838"), 2.4); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin); p.setPen(pen)
        p.drawLine(QPointF(c.x() - 7 * s, c.y()), QPointF(c.x() + 7 * s, c.y()))
        p.drawLine(QPointF(c.x() + 7 * s, c.y()), QPointF(c.x() + 1.5 * s, c.y() - 5.5)); p.drawLine(QPointF(c.x() + 7 * s, c.y()), QPointF(c.x() + 1.5 * s, c.y() + 5.5))
        f = QFont(fonts.family()); f.setPixelSize(15); f.setBold(True); p.setFont(f); p.setPen(QColor("#FFFFFF"))
        tr = QRectF(r.left() + 26, r.top(), r.width() - 26 - d - 12, r.height()) if rtl else QRectF(r.left() + d + 12, r.top(), r.width() - 26 - d - 12, r.height())
        p.drawText(tr, Qt.AlignCenter, T("رجوع"))
        mz = self._menu_zone(); f.setPixelSize(10); p.setFont(f); p.setPen(QColor("#F3D98B")); p.drawText(mz.adjusted(4 if rtl else -4, 0, 4 if rtl else -4, 0), Qt.AlignCenter, "▾")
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
        h.addWidget(b); h.addStretch(); b.setProperty("on_light", True)
        cap = QFrame(row); cap.setObjectName("backrow"); cap.setStyleSheet("QFrame#backrow{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #1D2D6B,stop:1 #0E1838);border-radius:23px}")
        cap.lower(); row._cap = cap; row.resizeEvent = lambda e, c=cap, bb=b: c.setGeometry(bb.geometry())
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
