"""لوحة التحليلات — تصميم 10.11.0 (ChartsB): بطاقات مؤشرات بخطوط صغيرة، منحنى شهري بمساحة متدرّجة،
الحضور حسب القسم (هذا الشهر مقابل الماضي)، خريطة حضور الشهر يوماً بيوم، ومؤشر الالتزام العام."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget
from . import fonts
from ..i18n import T, get_lang

BLUE, VIOLET, INK, GREY = "#2563EB", "#7C3AED", "#0B1B3F", "#64748B"
MONTHS = ("ك2", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول", "ت1", "ت2", "ك1")
DAYS = ("سبت", "أحد", "اثنين", "ثلاثاء", "أربعاء", "خميس", "جمعة")
MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def month(i):
    """اسم الشهر المختصر حسب لغة الواجهة (ك2… بالعربي، Jan… بالإنجليزي)."""
    return (MONTHS_EN if get_lang() == "en" else MONTHS)[i % 12]


def _font(size, bold=False):
    f = QFont(fonts.family(), size); f.setBold(bold); return f


def card(title="", sub=""):
    f = QFrame(); f.setObjectName("acard")
    f.setStyleSheet("QFrame#acard{background:#FFFFFF;border:1px solid #E8EEFB;border-radius:20px}QFrame#acard QLabel{background:transparent}")
    v = QVBoxLayout(f); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(6)
    if title:
        h = QHBoxLayout(); t = QLabel(T(title)); t.setStyleSheet("font-size:16px;font-weight:900;color:%s" % INK); h.addWidget(t); h.addStretch()
        f.sub = QLabel(T(sub)); f.sub.setStyleSheet("font-size:11px;color:%s" % GREY); h.addWidget(f.sub); v.addLayout(h)
    f.body = v
    return f


class Spark(QWidget):
    def __init__(self, color=VIOLET):
        super().__init__(); self.vals, self.color = [], QColor(color); self.setFixedSize(110, 44)

    def set(self, vals):
        self.vals = list(vals); self.update()

    def paintEvent(self, e):
        if len(self.vals) < 2:
            return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w, h = self.width(), self.height()
        lo, hi = min(self.vals), max(self.vals); rng = (hi - lo) or 1
        pts = [QPointF(4 + i * (w - 8) / (len(self.vals) - 1), h - 6 - (v - lo) / rng * (h - 12)) for i, v in enumerate(self.vals)]
        path = QPainterPath(pts[0])
        for q in pts[1:]:
            path.lineTo(q)
        p.setPen(QPen(self.color, 2)); p.drawPath(path); p.end()


class Kpi(QFrame):
    def __init__(self, title, color):
        super().__init__(); self.setObjectName("acard")
        self.setStyleSheet("QFrame#acard{background:#FFFFFF;border:1px solid #E8EEFB;border-radius:20px}QFrame#acard QLabel{background:transparent}")
        h = QHBoxLayout(self); h.setContentsMargins(18, 12, 18, 12); v = QVBoxLayout(); v.setSpacing(0)
        t = QLabel(T(title)); t.setStyleSheet("font-size:11.5px;color:#475569;font-weight:700"); v.addWidget(t)
        self.big = QLabel("—"); self.big.setStyleSheet("font-size:26px;font-weight:900;color:%s" % INK); v.addWidget(self.big)
        self.delta = QLabel(""); self.delta.setStyleSheet("font-size:11px;font-weight:800"); v.addWidget(self.delta)
        h.addLayout(v); h.addStretch(); self.spark = Spark(color); h.addWidget(self.spark)

    def set(self, big, delta, good, series):
        self.big.setText(big); self.spark.set(series)
        self.delta.setText(delta); self.delta.setStyleSheet("font-size:11px;font-weight:800;color:%s" % ("#047857" if good else "#B45309"))


class AreaChart(QWidget):
    """منحنى بمساحة متدرّجة ونقاط، مع إبراز آخر قيمة، وقيمة عند مرور الماوس."""
    def __init__(self):
        super().__init__(); self.labels, self.vals, self.unit, self.hover = [], [], "%", -1
        self.setMinimumHeight(260); self.setMouseTracking(True)

    def set(self, labels, vals, unit="%"):
        self.labels, self.vals, self.unit = list(labels), list(vals), unit; self.update()

    def _geom(self):
        w, h = self.width(), self.height(); L, R, T, B = 60, 24, 30, 36
        lo = min(self.vals) if self.vals else 0; hi = max(self.vals) if self.vals else 1
        pad = (hi - lo) * 0.25 or 1; lo, hi = max(0, lo - pad), hi + pad
        n = max(1, len(self.vals) - 1)
        # من اليمين لليسار (الشهر الأول يميناً) كما بالتصميم
        pts = [QPointF(w - R - i * (w - L - R) / n, T + (1 - (v - lo) / (hi - lo)) * (h - T - B)) for i, v in enumerate(self.vals)]
        return w, h, L, R, T, B, lo, hi, pts

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        if not self.vals:
            p.setPen(QColor(GREY)); p.setFont(_font(10)); p.drawText(self.rect(), Qt.AlignCenter, T("لا توجد بيانات بعد")); return
        w, h, L, R, TOP, B, lo, hi, pts = self._geom()
        p.setFont(_font(8))
        for k in range(4):
            y = TOP + k * (h - TOP - B) / 3; val = hi - k * (hi - lo) / 3
            p.setPen(QPen(QColor("#EEF2F7"), 1)); p.drawLine(QPointF(L, y), QPointF(w - R, y))
            p.setPen(QColor(GREY)); p.drawText(QRectF(4, y - 8, L - 10, 16), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter, "%.0f%s" % (val, self.unit))
        area = QPainterPath(QPointF(pts[0].x(), h - B))
        for q in pts:
            area.lineTo(q)
        area.lineTo(pts[-1].x(), h - B); area.closeSubpath()
        g = QLinearGradient(0, TOP, 0, h - B); g.setColorAt(0, QColor(37, 99, 235, 110)); g.setColorAt(1, QColor(37, 99, 235, 8))
        p.fillPath(area, g)
        line = QPainterPath(pts[0])
        for q in pts[1:]:
            line.lineTo(q)
        p.setPen(QPen(QColor(BLUE), 2.6)); p.setBrush(Qt.NoBrush); p.drawPath(line)
        for i, q in enumerate(pts):
            p.setPen(QPen(QColor(BLUE), 2.4)); p.setBrush(QColor("#FFFFFF")); p.drawEllipse(q, 6 if i == self.hover else 5, 6 if i == self.hover else 5)
            p.setPen(QColor(GREY)); p.setFont(_font(8)); p.drawText(QRectF(q.x() - 30, h - B + 8, 60, 16), Qt.AlignCenter, self.labels[i])
        k = self.hover if 0 <= self.hover < len(pts) else len(pts) - 1
        p.setPen(QColor(INK)); p.setFont(_font(10, True))
        p.drawText(QRectF(pts[k].x() - 50, pts[k].y() - 28, 100, 18), Qt.AlignCenter, "%g%s" % (round(self.vals[k], 1), self.unit))
        p.end()

    def mouseMoveEvent(self, e):
        if not self.vals:
            return
        pts = self._geom()[-1]; x = e.position().x()
        k = min(range(len(pts)), key=lambda i: abs(pts[i].x() - x))
        if k != self.hover:
            self.hover = k; self.update()

    def leaveEvent(self, e):
        self.hover = -1; self.update()


class DeptBars(QWidget):
    """لكل قسم: شريط رمادي (الشهر الماضي) فوق شريط متدرّج (هذا الشهر) ونسبة."""
    def __init__(self):
        super().__init__(); self.rows = []; self.setMinimumHeight(230)

    def set(self, rows):
        self.rows = rows[:6]; self.setMinimumHeight(40 + 44 * len(self.rows)); self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w = self.width()
        if not self.rows:
            p.setPen(QColor(GREY)); p.setFont(_font(10)); p.drawText(self.rect(), Qt.AlignCenter, T("لا توجد أقسام")); return
        y = 6; full = w - 70
        for name, now, prev in self.rows:
            p.setPen(QColor(INK)); p.setFont(_font(9, True)); p.drawText(QRectF(0, y, w, 16), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter, T(name))
            p.setPen(QColor(BLUE)); p.drawText(QRectF(0, y, 60, 16), Qt.AlignLeft | Qt.AlignAbsolute | Qt.AlignVCenter, "%d%%" % round(now))
            p.setPen(Qt.NoPen); p.setBrush(QColor("#94A3B8")); p.drawRoundedRect(QRectF(w - full * prev / 100, y + 19, full * prev / 100, 5), 2.5, 2.5)
            g = QLinearGradient(w, 0, w - full, 0); g.setColorAt(0, QColor(VIOLET)); g.setColorAt(1, QColor(BLUE))
            p.setBrush(g); p.drawRoundedRect(QRectF(w - full * now / 100, y + 27, full * now / 100, 7), 3.5, 3.5)
            y += 44
        p.end()


class Heatmap(QWidget):
    """مربع لكل يوم من الشهر (سبت→جمعة يميناً لليسار)، أغمق = حضور أعلى."""
    SHADES = ("#DBEAFE", "#BFDBFE", "#93C5FD", "#3B82F6", "#2563EB", "#1E3A8A")

    def __init__(self):
        super().__init__(); self.cells = []; self.setMinimumHeight(250)

    def set(self, first_weekday, vals):
        self.first, self.cells = first_weekday, list(vals); self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w = self.width()
        cw = (w - 12) / 7; ch = 34; p.setFont(_font(8))
        for i, d in enumerate(DAYS):
            p.setPen(QColor(GREY)); p.drawText(QRectF(w - (i + 1) * cw, 0, cw, 16), Qt.AlignCenter, T(d))
        col = self.first if self.cells else 0
        for k in range(7 * 6):
            c, r = k % 7, k // 7; x = w - (c + 1) * cw + 3; y = 22 + r * (ch + 5)
            day = k - col + 1
            if r > 0 and day > len(self.cells):
                break
            if 1 <= day <= len(self.cells):
                v = self.cells[day - 1]
                if v is None:
                    p.setPen(Qt.NoPen); p.setBrush(QColor("#F1F5F9"))
                    p.drawRoundedRect(QRectF(x, y, cw - 6, ch), 7, 7); p.setPen(QColor("#94A3B8"))
                else:
                    shade = QColor(self.SHADES[min(5, int(v / 100 * 5.99))]); p.setPen(Qt.NoPen); p.setBrush(shade)
                    p.drawRoundedRect(QRectF(x, y, cw - 6, ch), 7, 7); p.setPen(QColor("#FFFFFF" if v >= 60 else "#1E3A8A"))
                p.setFont(_font(8, True)); p.drawText(QRectF(x, y, cw - 6, ch), Qt.AlignCenter, str(day))
            else:
                p.setPen(Qt.NoPen); p.setBrush(QColor("#F8FAFC")); p.drawRoundedRect(QRectF(x, y, cw - 6, ch), 7, 7)
        p.end()


class Gauge(QWidget):
    def __init__(self):
        super().__init__(); self.v = 0; self.setMinimumHeight(170)

    def set(self, v):
        self.v = max(0, min(100, v)); self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w, h = self.width(), self.height()
        r = min(w * 0.36, h * 0.62); c = QPointF(w / 2, h * 0.86); rect = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
        p.setPen(QPen(QColor("#E2E8F0"), 26, Qt.SolidLine, Qt.FlatCap)); p.drawArc(rect, 0, 180 * 16)
        g = QLinearGradient(c.x() - r, 0, c.x() + r, 0); g.setColorAt(0, QColor(BLUE)); g.setColorAt(1, QColor(VIOLET))
        p.setPen(QPen(g, 26, Qt.SolidLine, Qt.FlatCap)); p.drawArc(rect, 180 * 16, -int(180 * 16 * self.v / 100))
        p.setPen(QColor(INK)); p.setFont(_font(28, True)); p.drawText(QRectF(c.x() - r * 0.15, c.y() - r * 0.62, r * 0.9, r * 0.6), Qt.AlignLeft | Qt.AlignAbsolute | Qt.AlignBottom, str(int(round(self.v))))
        p.setPen(QColor(GREY)); p.setFont(_font(11)); p.drawText(QRectF(c.x() - r * 0.85, c.y() - r * 0.5, r * 0.66, r * 0.45), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignBottom, "100 /")
        p.end()


def grade(v):
    return "ممتاز" if v >= 85 else "جيد جداً" if v >= 75 else "جيد" if v >= 60 else "يحتاج متابعة"
