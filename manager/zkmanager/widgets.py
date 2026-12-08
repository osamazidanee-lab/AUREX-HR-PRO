"""عناصر الواجهة: بطاقة قسم + ساعة + بطاقة إحصاء."""
from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget
from . import theme


class Tile(QAbstractButton):
    """بطاقة قسم: شارة أيقونة + عنوان + وصف."""
    def __init__(self, key, title, icon, c1, c2, sub="", parent=None):
        super().__init__(parent)
        self.key, self.title, self.sub = key, title, sub
        self.badge = theme.badge(icon, c1, c2, 96).pixmap(96, 96)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self.setFixedHeight(120); self.setMinimumWidth(100)
        self.setCursor(Qt.PointingHandCursor); self.setToolTip(sub or title); self.setAttribute(Qt.WA_Hover, True)

    def sizeHint(self):
        return QSize(150, 120)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        hot = self.underMouse() or self.hasFocus()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1); path = QPainterPath(); path.addRoundedRect(r, 16, 16)
        p.fillPath(path, QColor("#F6F1FF" if hot else "#ffffff"))
        p.setPen(QPen(QColor("#5B2EE5" if hot else "#E7E2F1"), 1.2)); p.drawPath(path)
        p.drawPixmap(QRectF(r.center().x() - 22, r.top() + 14, 44, 44), self.badge, QRectF(self.badge.rect()))
        f = QFont(self.font()); f.setPointSize(10); f.setBold(True); p.setFont(f); p.setPen(QColor("#17141F"))
        p.drawText(QRectF(r.x() + 4, r.top() + 66, r.width() - 8, 22), Qt.AlignCenter, self.title)
        f.setPointSize(8); f.setBold(False); p.setFont(f); p.setPen(QColor("#6B6480"))
        p.drawText(QRectF(r.x() + 4, r.top() + 90, r.width() - 8, 20), Qt.AlignCenter, p.fontMetrics().elidedText(self.sub, Qt.ElideRight, int(r.width() - 10)))
        p.end()


AR_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
AR_MON = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


class Clock(QWidget):
    def __init__(self):
        super().__init__()
        from PySide6.QtWidgets import QLabel, QVBoxLayout
        v = QVBoxLayout(self); v.setContentsMargins(8, 0, 8, 0); v.setSpacing(0)
        self.t = QLabel(); self.t.setObjectName("clock"); self.t.setAlignment(Qt.AlignCenter)
        self.d = QLabel(); self.d.setObjectName("date"); self.d.setAlignment(Qt.AlignCenter)
        v.addWidget(self.t); v.addWidget(self.d); self.tick()
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(1000)

    def tick(self):
        from datetime import datetime
        n = datetime.now(); self.t.setText(n.strftime("%H:%M:%S")); self.d.setText("%s %d %s %d" % (AR_DAYS[n.weekday()], n.day, AR_MON[n.month - 1], n.year))


def stat_card(big, cap, color):
    from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout
    f = QFrame(); f.setObjectName("card"); v = QVBoxLayout(f)
    b = QLabel(str(big)); b.setObjectName("big"); b.setAlignment(Qt.AlignCenter); b.setStyleSheet("color:%s" % color)
    c = QLabel(cap); c.setObjectName("cap"); c.setAlignment(Qt.AlignCenter); v.addWidget(b); v.addWidget(c); f.big = b
    return f
