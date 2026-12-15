"""مؤثرات الهوية (تصميم 10.10.0): حلقات متحركة أعلى بطاقات المصادقة (بطاقة التحميل صارت design2.CircleLoader منذ 100.29.0).
ألوان البرنامج: أزرق #2563EB وبنفسجي #7C3AED على زجاج فاتح."""
import math
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget
from . import theme

BLUE, VIOLET, INK = "#2563EB", "#7C3AED", "#0B1B3F"


class Rings(QWidget):
    """حلقات دوّارة حول شعار البرنامج، مع نقاط مدارية. خفيفة: إطار كل 40ms فقط والرسم بـ QPainter."""
    def __init__(self, logo=None, size=120, parent=None):
        super().__init__(parent); self.setFixedSize(size, size); self.t = 0.0
        self.logo = logo if isinstance(logo, QPixmap) else None
        self.timer = theme.vis_timer(self, 40, self._tick)              # 100.37.1: الحركة والحلقات ظاهرة بس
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
