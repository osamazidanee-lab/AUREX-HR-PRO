"""خلفية بيضاء بألوان ناعمة متحركة (تتبدّل مع كل قسم) + بلاطات أيقونات زجاجية + ساعة + بطاقة إحصاء."""
import math
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget
from . import theme

# لوحات ألوان لكل قسم: [الأساس، 4 كرات لونية]
PALETTES = {
    "home": ["#0F2A43", "#0E7C74", "#0E7C74", "#06b6d4", "#f59e0b"],
    "new": ["#08201f", "#10b981", "#06b6d4", "#0E7C74", "#facc15"],
    "customers": ["#0F2A43", "#0E7C74", "#0E7C74", "#06b6d4", "#22d3ee"],
    "tg": ["#071a2e", "#0ea5e9", "#0E7C74", "#10b981", "#CDEBE7"],
    "settings": ["#0F2A43", "#55636F", "#0E7C74", "#38bdf8", "#CDEBE7"],
    "guide": ["#0F2A43", "#0E7C74", "#0E7C74", "#0ea5e9", "#0E7C74"],
}


def _lerp(a, b, t):
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t), int(a.blue() + (b.blue() - a.blue()) * t))


class AnimatedBackground(QWidget):
    """خلفية: تدرّج داكن + 4 كرات ضوئية تتحرك ببطء، وتنتقل بسلاسة بين لوحات الألوان."""
    FPS = 30

    def __init__(self, parent=None, theme_name="home"):
        super().__init__(parent)
        self.t = 0.0
        self.cur = [QColor(c) for c in PALETTES[theme_name]]
        self.tgt = list(self.cur)
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(int(1000 / self.FPS))
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

    def set_theme(self, name):
        self.tgt = [QColor(c) for c in PALETTES.get(name, PALETTES["home"])]

    def tick(self):
        if not self.isVisible():
            return
        self.t += 0.012
        self.cur = [_lerp(a, b, 0.07) for a, b in zip(self.cur, self.tgt)]
        self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height(); m = max(w, h)
        g = QLinearGradient(0, 0, w, h); g.setColorAt(0, QColor("#ffffff")); g.setColorAt(1, _lerp(QColor("#ffffff"), self.cur[1], 0.05)); p.fillRect(self.rect(), g)
        spec = ((.22, .25, .30, .22, 0.9, 0.7, 0.0, .55), (.78, .30, .26, .28, 0.6, 1.1, 1.6, .50), (.30, .80, .28, .20, 1.2, 0.8, 3.1, .48), (.82, .82, .24, .24, 0.8, 0.5, 4.4, .42))
        for i, (cx, cy, ax, ay, sx, sy, ph, rad) in enumerate(spec):
            x = (cx + ax * math.cos(self.t * sx + ph)) * w; y = (cy + ay * math.sin(self.t * sy + ph * 1.3)) * h
            col = self.cur[1 + i]; r = rad * m
            rg = QRadialGradient(QPointF(x, y), r); c1, c0 = QColor(col), QColor(col); c1.setAlpha(58); c0.setAlpha(0)
            rg.setColorAt(0, c1); rg.setColorAt(.55, QColor(col.red(), col.green(), col.blue(), 22)); rg.setColorAt(1, c0)
            p.setPen(Qt.NoPen); p.setBrush(QBrush(rg)); p.drawEllipse(QPointF(x, y), r, r)
        # لمعة خفيفة (نجوم صغيرة)
        p.setPen(Qt.NoPen)
        for i in range(26):
            sx = (math.sin(i * 12.9898) * 43758.5453) % 1; sy = (math.sin(i * 78.233) * 12345.678) % 1
            a = int(40 + 60 * (0.5 + 0.5 * math.sin(self.t * 2 + i)))
            p.setBrush(QColor(self.cur[1].red(), self.cur[1].green(), self.cur[1].blue(), a // 3)); p.drawEllipse(QPointF(abs(sx) * w, abs(sy) * h), 1.4, 1.4)
        p.end()


class GlassTile(QAbstractButton):
    """بلاطة زجاجية: شارة أيقونة بتدرّج لوني + عنوان + وصف. تتوهّج عند المرور."""
    def __init__(self, key, title, icon, c1, c2, sub="", parent=None):
        super().__init__(parent)
        self.key, self.title, self.icon_name, self.c1, self.c2, self.sub = key, title, icon, QColor(c1), QColor(c2), sub
        self.setMinimumSize(96, 124); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self.setFixedHeight(136); self.setCursor(Qt.PointingHandCursor); self.setToolTip(sub or title)
        self.hover = 0.0; self.target = 0.0
        self.timer = QTimer(self); self.timer.timeout.connect(self._anim)

    def enterEvent(self, e):
        self.target = 1.0; self.timer.start(16); super().enterEvent(e)

    def leaveEvent(self, e):
        self.target = 0.0; self.timer.start(16); super().leaveEvent(e)

    def _anim(self):
        self.hover += (self.target - self.hover) * 0.25
        if abs(self.target - self.hover) < 0.01:
            self.hover = self.target; self.timer.stop()
        self.update()

    def sizeHint(self):
        return QSize(150, 134)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        hv = self.hover; down = self.isDown()
        r = QRectF(self.rect()).adjusted(4, 4 - hv * 3, -4, -4 - hv * 3 + (2 if down else 0))
        path = QPainterPath(); path.addRoundedRect(r, 22, 22)
        bg = QLinearGradient(r.topLeft(), r.bottomRight()); bg.setColorAt(0, QColor(255, 255, 255, int(215 + 30 * hv))); bg.setColorAt(1, QColor(232, 241, 242, int(170 + 60 * hv)))
        p.fillPath(path, bg)
        # توهّج لوني خفيف عند المرور
        if hv > 0:
            glow = QRadialGradient(r.center().x(), r.top() + 40, r.width() * .8); gc = QColor(self.c1); gc.setAlpha(int(70 * hv)); glow.setColorAt(0, gc); glow.setColorAt(1, QColor(0, 0, 0, 0)); p.fillPath(path, glow)
        pen = QPen(QColor(14, 124, 116, int(60 + 120 * hv))); pen.setWidthF(1.2); p.setPen(pen); p.drawPath(path)
        # شارة الأيقونة
        sz = 62; badge = QRectF(r.center().x() - sz / 2, r.top() + 16, sz, sz)
        bp = QPainterPath(); bp.addRoundedRect(badge, 18, 18)
        bgrad = QLinearGradient(badge.topLeft(), badge.bottomRight()); bgrad.setColorAt(0, self.c1); bgrad.setColorAt(1, self.c2); p.fillPath(bp, bgrad)
        shine = QLinearGradient(badge.topLeft(), badge.bottomLeft()); shine.setColorAt(0, QColor(255, 255, 255, 90)); shine.setColorAt(.5, QColor(255, 255, 255, 0)); p.fillPath(bp, shine)
        pm = theme.icon(self.icon_name).pixmap(64, 64); p.drawPixmap(QRectF(badge.x() + 13, badge.y() + 13, sz - 26, sz - 26), pm, QRectF(pm.rect()))
        # العنوان
        p.setPen(QColor("#1B3D5C")); f = QFont(self.font()); f.setPointSize(10); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(r.x() + 6, badge.bottom() + 8, r.width() - 12, 24), Qt.AlignCenter, self.title)
        if self.sub:
            f.setPointSize(8); f.setBold(False); p.setFont(f); p.setPen(QColor(71, 85, 105, 230))
            p.drawText(QRectF(r.x() + 4, badge.bottom() + 30, r.width() - 8, 24), Qt.AlignHCenter | Qt.AlignTop, p.fontMetrics().elidedText(self.sub, Qt.ElideRight, int(r.width() - 10)))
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
