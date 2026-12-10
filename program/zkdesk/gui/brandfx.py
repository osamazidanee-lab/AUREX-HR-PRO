"""مؤثرات الهوية (تصميم 10.10.0): حلقات متحركة أعلى بطاقة الدخول، وبطاقة التحميل المدمجة بعد الدخول.
ألوان البرنامج: أزرق #2563EB وبنفسجي #7C3AED على زجاج فاتح."""
import math
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QConicalGradient, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget
from . import fonts

BLUE, VIOLET, INK = "#2563EB", "#7C3AED", "#0B1B3F"


class Rings(QWidget):
    """حلقات دوّارة حول شعار البرنامج، مع نقاط مدارية. خفيفة: إطار كل 40ms فقط والرسم بـ QPainter."""
    def __init__(self, logo=None, size=120, parent=None):
        super().__init__(parent); self.setFixedSize(size, size); self.t = 0.0
        self.logo = logo if isinstance(logo, QPixmap) else None
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick); self.timer.start(40)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def _tick(self):
        self.t = (self.t + 0.04) % (math.pi * 200); self.update()

    def paintEvent(self, ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        w = self.width(); c = w / 2.0
        for i, (r, span, speed, col) in enumerate(((c - 4, 250, 1.0, BLUE), (c - 14, 200, -1.4, VIOLET), (c - 24, 150, 1.9, "#60A5FA"))):
            g = QConicalGradient(c, c, math.degrees(self.t * speed))
            g.setColorAt(0, QColor(col)); q = QColor(col); q.setAlpha(0); g.setColorAt(0.75, q); g.setColorAt(1, QColor(col))
            p.setPen(QPen(g, 3 - i * 0.6, Qt.SolidLine, Qt.RoundCap)); p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(c - r, c - r, 2 * r, 2 * r), int(math.degrees(self.t * speed) * 16), span * 16)
        for k in range(3):                                   # نقاط تدور
            a = self.t * (1.2 + k * 0.5) + k * 2.1; r = c - 4 - k * 10
            col = QColor((BLUE, VIOLET, "#60A5FA")[k]); p.setPen(Qt.NoPen); p.setBrush(col)
            p.drawEllipse(QRectF(c + r * math.cos(a) - 3, c + r * math.sin(a) - 3, 6, 6))
        inner = c - 32
        p.setBrush(QColor(255, 255, 255, 235)); p.setPen(QPen(QColor("#DCE6FA"), 1)); p.drawEllipse(QRectF(c - inner, c - inner, 2 * inner, 2 * inner))
        if self.logo and not self.logo.isNull():
            lg = self.logo.scaled(int(inner * 1.45), int(inner * 1.45), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawPixmap(int(c - lg.width() / 2), int(c - lg.height() / 2), lg)
        p.end()


class PercentRing(QWidget):
    """حلقة نسبة مئوية بتدرّج أزرق→بنفسجي ورقم بالمنتصف، مع شعاع دوّار خفيف للحركة."""
    def __init__(self, size=132, parent=None):
        super().__init__(parent); self.setFixedSize(size, size); self.value = 0; self.spin = 0.0
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick); self.timer.start(40)

    def _tick(self):
        self.spin = (self.spin + 6) % 360; self.update()

    def set_value(self, v):
        self.value = max(0, min(100, int(v))); self.update()

    def paintEvent(self, ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w = self.width(); m = 10; rect = QRectF(m, m, w - 2 * m, w - 2 * m)
        p.setPen(QPen(QColor("#E5ECFB"), 10, Qt.SolidLine, Qt.RoundCap)); p.drawArc(rect, 0, 360 * 16)
        g = QConicalGradient(w / 2, w / 2, 90); g.setColorAt(0, QColor(VIOLET)); g.setColorAt(1, QColor(BLUE))
        p.setPen(QPen(g, 10, Qt.SolidLine, Qt.RoundCap)); p.drawArc(rect, 90 * 16, -int(self.value * 3.6 * 16))
        p.setPen(QPen(QColor(124, 58, 237, 90), 2, Qt.SolidLine, Qt.RoundCap)); r2 = rect.adjusted(-6, -6, 6, 6)
        p.drawArc(r2, int(-self.spin * 16), 60 * 16)
        p.setPen(QColor(INK)); f = QFont(fonts.family(), 22); f.setBold(True); p.setFont(f)
        p.drawText(rect, Qt.AlignCenter, "%d%%" % self.value)
        p.end()


class LoadingCard(QDialog):
    """بطاقة تحميل البيانات بعد تسجيل الدخول: صغيرة بوسط الشاشة — حلقة نسبة، شريط تقدّم، و5 بطاقات صغيرة
    (الموظفون، البصمات، الحضور اليوم، الأجهزة، التنبيهات) تمتلئ تباعاً. steps: [(عنوان، دالة ترجع رقماً)]."""
    def __init__(self, steps, logo=None, parent=None):
        super().__init__(parent); self.steps = steps
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog); self.setAttribute(Qt.WA_TranslucentBackground); self.setFixedWidth(460)
        outer = QVBoxLayout(self); outer.setContentsMargins(14, 14, 14, 14)
        card = QFrame(); card.setObjectName("loadcard"); outer.addWidget(card)
        card.setStyleSheet("QFrame#loadcard{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFFFFF,stop:1 #EEF2FF);border:1px solid #C7D7FE;border-radius:26px}"
                           "QFrame#mini{background:#FFFFFF;border:1px solid #E0E7FF;border-radius:14px}"
                           "QFrame#mini[done=\"1\"]{border:1px solid #93C5FD;background:#F5F8FF}"
                           "QLabel{background:transparent;color:%s}"
                           "QProgressBar{background:#E5ECFB;border:none;border-radius:4px;max-height:8px}"
                           "QProgressBar::chunk{border-radius:4px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 %s,stop:1 %s)}" % (INK, BLUE, VIOLET))
        v = QVBoxLayout(card); v.setContentsMargins(24, 20, 24, 20); v.setSpacing(10)
        top = QHBoxLayout(); top.addStretch(); self.ring = PercentRing(); top.addWidget(self.ring); top.addStretch(); v.addLayout(top)
        t = QLabel("AUREX HR PRO"); t.setAlignment(Qt.AlignCenter); t.setStyleSheet("font-size:17px;font-weight:900;color:#1E3A8A"); v.addWidget(t)
        self.status = QLabel("جارِ تحميل بياناتك..."); self.status.setAlignment(Qt.AlignCenter); self.status.setStyleSheet("font-size:12px;font-weight:700;color:#475569")
        v.addWidget(self.status)
        self.bar = QProgressBar(); self.bar.setTextVisible(False); self.bar.setRange(0, 100); v.addWidget(self.bar)
        grid = QGridLayout(); grid.setSpacing(8); self.minis = []
        for i, (title, _) in enumerate(steps):
            f = QFrame(); f.setObjectName("mini"); fv = QVBoxLayout(f); fv.setContentsMargins(8, 6, 8, 6); fv.setSpacing(0)
            n = QLabel("…"); n.setAlignment(Qt.AlignCenter); n.setStyleSheet("font-size:16px;font-weight:900;color:%s" % (BLUE if i % 2 == 0 else VIOLET))
            c = QLabel(title); c.setAlignment(Qt.AlignCenter); c.setStyleSheet("font-size:10px;font-weight:700;color:#64748B")
            fv.addWidget(n); fv.addWidget(c); grid.addWidget(f, i // 3, i % 3); self.minis.append((f, n))
        v.addLayout(grid)

    def run(self):
        """ينفّذ الخطوات واحدة تلو الأخرى مع تحديث الواجهة، ثم يُغلق. لا يرمي استثناءً: الرقم يصير «—» عند الفشل."""
        self.show(); scr = QApplication.primaryScreen()
        if scr:
            g = scr.availableGeometry(); self.adjustSize(); self.move(g.center() - self.rect().center())
        QApplication.processEvents()
        out, n = {}, max(1, len(self.steps))
        for i, (title, fn) in enumerate(self.steps):
            self.status.setText("جارِ تحميل: %s" % title); QApplication.processEvents()
            try:
                val = fn(); txt = str(val)
            except Exception:
                val, txt = None, "—"
            out[title] = val
            f, lab = self.minis[i]; lab.setText(txt); f.setProperty("done", "1"); f.style().unpolish(f); f.style().polish(f)
            pct = int((i + 1) * 100 / n); self.ring.set_value(pct); self.bar.setValue(pct); QApplication.processEvents()
        self.status.setText("جاهز ✓"); QApplication.processEvents()
        return out
