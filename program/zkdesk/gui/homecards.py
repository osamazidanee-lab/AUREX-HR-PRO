"""100.28.0 — بطاقات الشاشة الرئيسية الجديدة (التصميم المعتمد رقم 1 / شكل D):
شريط «تنبيهات ذكية» + أربع بطاقات: توقّع الغد، مناسبات اليوم، مباشر من البوابات، مهامي اليوم.
البيانات من zkdesk.homefeed (خيط خلفي)، والبطاقات هنا عرض فقط — كل نص عبر T() للغتين."""
import re

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..i18n import T
from . import fonts, theme

LEVEL_DOT = {"red": "#EF4444", "amber": "#F59E0B", "violet": "#7C3AED"}
URGENCY = {"urgent": ("عاجل", "#FEE2E2", "#B91C1C"), "today": ("اليوم", "#FEF3C7", "#B45309"), "week": ("الأسبوع", "#E0F2FE", "#0369A1")}


def _clear(layout):
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:                       # إخفاء وفصل فوري (deleteLater وحده يُبقي العنصر ظاهراً حتى دورة الأحداث التالية)
            w.hide(); w.setParent(None); w.deleteLater()
        elif it.layout() is not None:
            _clear(it.layout())


class AlertStrip(QFrame):
    """شريط ذهبي فاتح تحت أيقونات الحالة: كل تنبيه زر يفتح القسم المعني. يختفي إن لم يوجد ما ينبّه عليه."""
    open_section = Signal(str)

    def __init__(self):
        super().__init__(); self.setObjectName("alertstrip"); self.setFixedHeight(48)
        h = QHBoxLayout(self); h.setContentsMargins(14, 6, 10, 6); h.setSpacing(8)
        head = QLabel("✦ " + T("تنبيهات ذكية")); head.setObjectName("alerthead"); h.addWidget(head)
        self.box = QHBoxLayout(); self.box.setSpacing(6); h.addLayout(self.box); h.addStretch()
        self.hide()

    def set_alerts(self, alerts, can=lambda k: True):
        _clear(self.box)
        shown = 0
        for level, text, n, target in alerts:
            if not can(target):
                continue
            b = QPushButton(T(text) % n); b.setCursor(Qt.PointingHandCursor); b.setToolTip(T("فتح القسم"))
            b.clicked.connect(lambda _=False, k=target: self.open_section.emit(k))
            b.setStyleSheet("QPushButton{border-right:4px solid %s}" % LEVEL_DOT.get(level, "#F59E0B"))
            self.box.addWidget(b); shown += 1
            if shown >= 4:
                break
        self.setVisible(shown > 0)


class HomeCard(QFrame):
    """بطاقة بيضاء بعنوان وشارة ذهبية صغيرة (اختيارية) وجسم يُعاد ملؤه."""
    def __init__(self, title, icon, tag=""):
        super().__init__(); self.setObjectName("homecard"); self.setMinimumHeight(190)
        v = QVBoxLayout(self); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(6)
        h = QHBoxLayout(); h.setSpacing(8)
        ic = QLabel(); ic.setPixmap(theme.badge(icon, "#0B1430", "#1B2A5E", 30).pixmap(30, 30)); h.addWidget(ic)
        t = QLabel(T(title)); t.setObjectName("cardtitle"); h.addWidget(t); h.addStretch()
        self.tag = QLabel(T(tag)); self.tag.setObjectName("cardtag"); self.tag.setVisible(bool(tag)); h.addWidget(self.tag)
        v.addLayout(h)
        self.body = QVBoxLayout(); self.body.setSpacing(4); v.addLayout(self.body); v.addStretch()

    def empty(self, text):
        _clear(self.body)
        e = QLabel(T(text)); e.setObjectName("cardempty"); e.setWordWrap(True); e.setAlignment(Qt.AlignCenter); self.body.addWidget(e)

    def row(self, right, left="", left_style=""):
        h = QHBoxLayout(); h.setSpacing(6)
        a = QLabel(right); a.setObjectName("cardrow"); a.setTextFormat(Qt.RichText); h.addWidget(a, 1)
        if left:
            b = QLabel(left); b.setObjectName("cardrow"); b.setTextFormat(Qt.RichText)
            if left_style:
                b.setStyleSheet(left_style)
            h.addWidget(b)
        self.body.addLayout(h)


class ForecastCard(HomeCard):
    open_section = Signal(str)

    def __init__(self):
        super().__init__("توقّع الغد", "chart", "تحليل تنبؤي")

    def fill(self, f):
        _clear(self.body)
        if not f:
            return self.empty("لا تتوفر بيانات كافية بعد")
        if not f["workday"]:
            return self.empty("غداً عطلة حسب سجل الدوام — لا غياب متوقع")
        if not f["samples"]:
            return self.empty("يحتاج التوقّع سجل بصمات لأسبوعين على الأقل")
        top = QHBoxLayout()
        big = QLabel(str(f["expected"])); big.setObjectName("cardbig"); top.addWidget(big)
        cap = QLabel(T("غياب متوقع غداً") + "\n" + (T("+ %d بإجازة معتمدة") % f["leaves"] if f["leaves"] else "")); cap.setObjectName("cardmuted"); top.addWidget(cap); top.addStretch()
        self.body.addLayout(top)
        for name, n in f["by_dept"][:3]:
            self.row(T(name), "<b>%d</b>" % n)
        note = QLabel(T("تقديري من آخر %d أسابيع لنفس اليوم") % f["samples"]); note.setObjectName("cardmuted"); self.body.addWidget(note)
        b = QPushButton(T("فتح التحليلات التنبؤية")); b.setObjectName("cardbtn"); b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: self.open_section.emit("predict")); self.body.addWidget(b)


class OccasionsCard(HomeCard):
    open_section = Signal(str)

    def __init__(self):
        super().__init__("مناسبات اليوم", "gift", "جديد")

    def fill(self, rows):
        _clear(self.body)
        if not rows:
            return self.empty("لا مناسبات اليوم ولا هذا الأسبوع")
        icons = {"عيد ميلاد": "🎂", "أول يوم عمل": "👋"}
        for n, name, what in rows[:4]:
            em = next((v for k, v in icons.items() if what.startswith(k)), "🏆")
            when = T("اليوم") if n == 0 else (T("غداً") if n == 1 else T("بعد %d أيام") % n)
            m = re.search(r"\((\d+)", what)
            label = (T("ذكرى تعيين (%d سنة)") % int(m.group(1))) if (m and what.startswith("ذكرى")) else T(what)
            self.row("%s  <b>%s</b> · %s" % (em, name, label), when, "color:#8A6D1F;font-weight:800")
        b = QPushButton(T("كل المناسبات")); b.setObjectName("cardlink"); b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: self.open_section.emit("occasions")); self.body.addWidget(b, 0, Qt.AlignLeft)


class LiveCard(HomeCard):
    open_section = Signal(str)

    def __init__(self):
        super().__init__("مباشر من البوابات", "finger", "مباشر")
        self.tag.setStyleSheet("background:#DCFCE7;color:#15803D")

    def fill(self, rows):
        _clear(self.body)
        if not rows:
            return self.empty("لا حركات بصمة اليوم بعد")
        for r in rows[:5]:
            self.row("<b>%s</b>  %s  <span style='color:#7A84A3'>%s</span>" % (r["time"], r["name"], r["device"]),
                     T(r["label"]), "color:%s;font-weight:800" % r["color"])
        b = QPushButton(T("سجل البصمات")); b.setObjectName("cardlink"); b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: self.open_section.emit("attsearch")); self.body.addWidget(b, 0, Qt.AlignLeft)


class TasksCard(HomeCard):
    open_section = Signal(str)

    def __init__(self):
        super().__init__("مهامي اليوم", "check")

    def fill(self, rows, can=lambda k: True):
        _clear(self.body)
        rows = [r for r in rows if can(r[2])]
        if not rows:
            return self.empty("✓ لا مهام معلّقة — كل شيء منجز")
        for text, n, target, urg in rows[:4]:
            lab, bg, fg = URGENCY.get(urg, URGENCY["week"])
            b = QPushButton("%s  (%d)" % (T(text), n)); b.setObjectName("cardlink"); b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet("QPushButton#cardlink{color:#26314F;border-color:#E6E9F2;text-align:right;padding:5px 10px}")
            b.clicked.connect(lambda _=False, k=target: self.open_section.emit(k))
            h = QHBoxLayout(); h.addWidget(b, 1)
            u = QLabel(T(lab)); u.setStyleSheet("background:%s;color:%s;border-radius:9px;padding:1px 8px;font-size:10px;font-weight:800" % (bg, fg)); h.addWidget(u)
            self.body.addLayout(h)


class _Ring(QWidget):
    def __init__(self):
        super().__init__(); self.done, self.total = 0, 0; self.setMinimumSize(150, 150)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        d = min(self.width(), self.height()) - 16; r = QRectF((self.width() - d) / 2, (self.height() - d) / 2, d, d)
        pen = QPen(QColor(theme.c("#EEF0F6")), 14); pen.setCapStyle(Qt.RoundCap); p.setPen(pen); p.drawArc(r, 0, 360 * 16)
        pct = self.done / self.total if self.total else 0
        pen.setColor(QColor("#D4AF37")); p.setPen(pen); p.drawArc(r, 90 * 16, -int(360 * 16 * pct))
        f = QFont(fonts.family()); f.setPixelSize(int(d * .22)); f.setBold(True); p.setFont(f); p.setPen(QColor(theme.ink("#0B1430")))
        p.drawText(r.adjusted(0, -d * .08, 0, -d * .08), Qt.AlignCenter, "%d%%" % round(pct * 100))
        f.setPixelSize(max(10, int(d * .08))); f.setBold(False); p.setFont(f); p.setPen(QColor(theme.ink("#7A84A3")))
        p.drawText(r.adjusted(0, d * .22, 0, d * .22), Qt.AlignCenter, T("%d من %d") % (self.done, self.total))
        p.end()


class RingCard(HomeCard):
    """نسبة الحضور اليوم: من بصم اليوم من إجمالي الموظفين النشطين."""
    def __init__(self):
        super().__init__("نسبة الحضور اليوم", "chart"); self.ring = _Ring(); self.body.addWidget(self.ring, 1)

    def fill(self, ratio):
        self.ring.done, self.ring.total = ratio or (0, 0); self.ring.update()


class _Bars(QWidget):
    DAYS = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")

    def __init__(self):
        super().__init__(); self.rows = []; self.setMinimumHeight(140)

    def paintEvent(self, _):
        from datetime import date
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        if not self.rows:
            return p.end()
        n = len(self.rows); mx = max(1, max(v for _, v in self.rows)); W, H = self.width(), self.height()
        slot = W / n; bw = min(34.0, slot * .5); base = H - 24
        f = QFont(fonts.family()); f.setPixelSize(11)
        rtl = self.layoutDirection() == Qt.RightToLeft
        for i, (day, v) in enumerate(self.rows):
            k = (n - 1 - i) if rtl else i
            x = k * slot + (slot - bw) / 2; h = (base - 22) * v / mx
            last = i == n - 1
            p.setPen(Qt.NoPen); p.setBrush(QColor("#D4AF37" if last else theme.c("#DDE2EE"))); p.drawRoundedRect(QRectF(x, base - h, bw, max(h, 2)), 8, 8)
            p.setFont(f); p.setPen(QColor(theme.ink("#0B1430"))); f.setBold(True); p.setFont(f)
            p.drawText(QRectF(x - 10, base - h - 18, bw + 20, 16), Qt.AlignCenter, str(v))
            f.setBold(False); p.setFont(f); p.setPen(QColor(theme.ink("#7A84A3")))
            try:
                lab = T("اليوم") if last else T(self.DAYS[date.fromisoformat(day).weekday()])
            except ValueError:
                lab = day[5:]
            p.drawText(QRectF(k * slot, base + 4, slot, 18), Qt.AlignCenter, lab)
        p.end()


class WeekCard(HomeCard):
    """حضور آخر 7 أيام (عدد من بصموا كل يوم) — اليوم بالذهبي."""
    def __init__(self):
        super().__init__("حضور الأسبوع", "cal"); self.bars = _Bars(); self.body.addWidget(self.bars, 1)

    def fill(self, rows):
        self.bars.rows = rows or []; self.bars.update()


class FeatureRow(QWidget):
    """صف البطاقات الأربع أسفل الرئيسية."""
    open_section = Signal(str)

    def __init__(self):
        super().__init__()
        g = QVBoxLayout(self); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(12)
        top = QHBoxLayout(); top.setSpacing(12); g.addLayout(top, 1)
        self.ring, self.week = RingCard(), WeekCard(); top.addWidget(self.ring, 1); top.addWidget(self.week, 3)
        h = QHBoxLayout(); h.setSpacing(12); g.addLayout(h, 1)
        self.forecast, self.occasions, self.live, self.tasks = ForecastCard(), OccasionsCard(), LiveCard(), TasksCard()
        for c in (self.forecast, self.occasions, self.live, self.tasks):
            c.open_section.connect(self.open_section.emit); h.addWidget(c, 1)

    def fill(self, data, can=lambda k: True):
        self.ring.fill(data.get("ratio")); self.week.fill(data.get("week") or [])
        self.forecast.fill(data.get("forecast")); self.occasions.fill(data.get("occasions") or [])
        self.live.fill(data.get("live") or []); self.tasks.fill(data.get("tasks") or [], can)
