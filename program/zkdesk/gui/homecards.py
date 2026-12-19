"""100.29.0 — جسم الشاشة الرئيسية مطابقاً للتصميم المعتمد (الصورة رقم 1):
• «المناوبون الآن»: بطاقات الموظفين بعدّاد حي لساعات اليوم (يمشي كل ثانية) وإجمالي الشهر وشريط تقدّم وحالة ملوّنة.
• «نسبة الحضور اليوم» بحلقة ذهبية ومفتاح الحالات، و«حضور الأسبوع» بخط منحنٍ مع متوسط.
• صف سفلي: بانتظار قرارك، إجراءات سريعة (أيقونات)، الأمان والشبكة، أجهزة البصمة مع عدّاد «السحب التالي» وزر «سحب الآن».
البيانات من liveboard.snapshot و homefeed.collect (خيط خلفي)؛ هنا عرض فقط، وكل نص عبر T() للغتين، وألوان الوضع الليلي."""

import time
from datetime import datetime, timedelta

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QFontMetrics, QPalette, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from .. import fieldperms as FP
from .. import i18n
from ..i18n import T
from . import design2, fonts, theme

GOLD, GOLD_L, NAVY = "#D4AF37", "#F3D98B", "#0B1430"


def _dark():
    return bool(getattr(theme, "DARK", False))


def _f(px, bold=True):
    f = QFont(fonts.family()); f.setPixelSize(int(px)); f.setBold(bold); return f


def _ink():
    return "#E6EAF7" if _dark() else NAVY


def _muted():
    return "#8F9BBF" if _dark() else "#7A84A3"


class ElideLabel(QLabel):
    """100.31.3 — نص سطر واحد: يطلب مساحته الكاملة، وإذا ضاق المكان يُرسم مختصراً بـ«…» (والكامل بالتلميح)
    بدل أن يُقصّ من منتصف الكلمة. لا يغيّر text() ولا يصغّر حجمه المطلوب، فيعود كاملاً حين تتسع البطاقة."""

    def minimumSizeHint(self):
        m = super().minimumSizeHint(); m.setWidth(min(m.width(), 24)); return m

    def _elided(self):
        t = self.text()
        if not t or self.wordWrap() or "<" in t or "\n" in t:
            return None
        room = self.contentsRect().width() - 2 * self.indent() if self.indent() > 0 else self.contentsRect().width()
        e = self.fontMetrics().elidedText(t, Qt.ElideRight, max(0, room))
        return e if e != t else None

    def paintEvent(self, ev):
        e = self._elided()
        if e is None:
            return super().paintEvent(ev)
        p = QPainter(self)
        if getattr(self, "shrink", False):        # عنوان البطاقة: يصغر الخط شوي قبل ما ينقص بـ«…»
            f = QFont(self.font()); room = self.contentsRect().width()
            px = f.pixelSize() if f.pixelSize() > 0 else int(f.pointSizeF() * 4 / 3)
            for n in range(px - 1, 10, -1):
                f.setPixelSize(n)
                if QFontMetrics(f).horizontalAdvance(self.text()) <= room:
                    p.setFont(f); e = self.text(); break
        self.style().drawItemText(p, self.contentsRect(), int(self.alignment()), self.palette(), self.isEnabled(), e, QPalette.WindowText)
        p.end()

    def resizeEvent(self, ev):
        super().resizeEvent(ev); self._tip()

    def setText(self, t):
        super().setText(t); self._tip()

    def _tip(self):
        self.setToolTip(self.text() if self._elided() is not None else "")


class ElideButton(QPushButton):
    """زر بنص يُختصر بـ«…» حين يضيق، مع بقاء حجمه المطلوب محسوباً على النص الكامل."""

    def __init__(self, text=""):
        super().__init__(text); self._full = text

    def setText(self, t):
        self._full = t; super().setText(t); self._fit()

    def text_full(self):
        return self._full

    def sizeHint(self):
        s = super().sizeHint(); w = self.fontMetrics().horizontalAdvance(self._full) + 28
        s.setWidth(max(s.width(), w)); return s

    def minimumSizeHint(self):
        m = super().minimumSizeHint(); m.setWidth(min(m.width(), 40)); return m

    def resizeEvent(self, ev):
        super().resizeEvent(ev); self._fit()

    def _fit(self):
        room = self.width() - 20
        if room < 12 or not self._full:
            return
        e = self.fontMetrics().elidedText(self._full, Qt.ElideRight, room)
        if e != QPushButton.text(self):
            QPushButton.setText(self, e)
        self.setToolTip(self._full if e != self._full else "")


def _clear(layout):
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:                       # إخفاء وفصل فوري (deleteLater وحده يُبقي العنصر ظاهراً حتى دورة الأحداث التالية)
            w.hide(); w.setParent(None); w.deleteLater()
        elif it.layout() is not None:
            _clear(it.layout())


def fmt_hms(sec):
    sec = int(max(0, sec)); return "%02d:%02d:%02d" % (sec // 3600, sec % 3600 // 60, sec % 60)


def fmt_hm(hours):
    m = int(round(max(0.0, float(hours or 0)) * 60)); return "%d:%02d" % (m // 60, m % 60)


class Card(QFrame):
    """بطاقة بيضاء: أيقونة ذهبية + عنوان + سطر وصف صغير بالطرف الآخر، وجسم."""
    def __init__(self, title, icon, sub=""):
        super().__init__(); self.setObjectName("homecard")
        v = QVBoxLayout(self); v.setContentsMargins(18, 12, 18, 12); v.setSpacing(8)
        h = QHBoxLayout(); h.setSpacing(8)
        self.ic = QLabel(); self.ic.setPixmap(design2.pix(icon, 22, "#B8901F", 2.0)); h.addWidget(self.ic)
        self.title = ElideLabel(i18n.Ts(title)); self.title.setObjectName("cardtitle"); self.title.shrink = True; h.addWidget(self.title)
        self.sub = ElideLabel(T(sub) if sub else ""); self.sub.setObjectName("cardmuted"); h.addWidget(self.sub); h.addStretch()
        self.head = h; v.addLayout(h)
        self.body = QVBoxLayout(); self.body.setSpacing(6); v.addLayout(self.body, 1)

    def resizeEvent(self, e):
        """100.31.3: سطر الوصف الصغير بجانب العنوان يختفي إذا لم يتّسع، فلا يُقصّ العنوان (خصوصاً بالإنجليزي والشاشات الأصغر)."""
        super().resizeEvent(e); self._fit_sub()

    def _fit_sub(self):
        if self.sub.text():
            sh = self.sub.sizeHint().width() + self.head.spacing()
            base = self.head.sizeHint().width() - (sh if self.sub.isVisibleTo(self) else 0)
            m = self.layout().contentsMargins()
            self.sub.setVisible(base + sh <= self.width() - m.left() - m.right())


# ---------------------------------------------------------------- المناوبون الآن
class DutyGrid(QWidget):
    """شبكة بطاقات مرسومة (سريعة حتى مع مئات الموظفين): تُرسم الظاهرة فقط، والعدّاد يمشي كل ثانية بلا استعلام."""
    clicked = Signal(object)

    def __init__(self):
        super().__init__(); self.items = []; self.setMouseTracking(True); self._hover = -1; self._rects = []
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding); self.setMinimumHeight(170)
        self.tick = QTimer(self); self.tick.setInterval(1000); self.tick.timeout.connect(self.update)

    def showEvent(self, e):
        self.tick.start(); super().showEvent(e)

    def hideEvent(self, e):
        self.tick.stop(); super().hideEvent(e)

    def set_items(self, items):
        self.items = list(items); self.update()

    def _layout(self):
        w, h = self.width(), self.height(); cols = max(2, min(6, w // 236)); rows = max(1, h // 166)
        gap = 10; cw = (w - gap * (cols - 1)) / cols; ch = (h - gap * (rows - 1)) / rows
        rtl = self.layoutDirection() == Qt.RightToLeft; out = []
        for k in range(min(len(self.items), cols * rows)):
            r, c = divmod(k, cols); x = w - (c + 1) * cw - c * gap if rtl else c * (cw + gap)
            out.append(QRectF(x, r * (ch + gap), cw, ch))
        return out

    def mouseMoveEvent(self, e):
        i = next((k for k, r in enumerate(self._rects) if r.contains(e.position())), -1)
        if i != self._hover:
            self._hover = i; self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor); self.update()

    def leaveEvent(self, e):
        self._hover = -1; self.update(); super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        i = next((k for k, r in enumerate(self._rects) if r.contains(e.position())), -1)
        if i >= 0:
            self.clicked.emit(self.items[i])

    @staticmethod
    def tag(i):
        if i.get("month_over"):
            return T("تجاوز الساعات الشهرية"), "#DC2626", "#FFFFFF"
        if i.get("day_done"):
            return T("أكمل ساعات اليوم"), "#16A34A", "#FFFFFF"
        st = i.get("state")
        if st == "in":
            return T("على رأس العمل"), "#E8ECF7", "#1B2A5E"
        if st == "left":
            return T("غادر"), "#E0F2FE", "#0369A1"
        if st == "leave":
            return T("إجازة"), "#EDE9FE", "#6D28D9"
        if st == "none":
            return T("لم يبصم"), "#FEE2E2", "#B91C1C"
        return T("عطلة / راحة"), "#F1F5F9", "#64748B"

    def paintEvent(self, _):
        from .. import liveboard as L
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); dark = _dark(); now = datetime.now()
        rtl = self.layoutDirection() == Qt.RightToLeft; self._rects = self._layout()
        if not self.items:
            p.setPen(QColor(_muted())); p.setFont(_f(13, False)); p.drawText(QRectF(self.rect()), Qt.AlignCenter, T("لا أحد على رأس العمل الآن")); p.end(); return
        for k, r in enumerate(self._rects):
            i = self.items[k]; over, done = i.get("month_over"), i.get("day_done")
            if over:
                bg, bd, bar = ("#3A1D2A", "#7F1D1D", "#EF4444") if dark else ("#FDECEC", "#F5B5B5", "#EF4444")
            elif done:
                bg, bd, bar = ("#173226", "#14532D", "#22C55E") if dark else ("#ECF8F0", "#A7E3BE", "#22C55E")
            else:
                bg, bd, bar = ("#1A2442", "#2A375E", GOLD) if dark else ("#F7F8FC", "#E3E6EF", GOLD)
            path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 16, 16)
            p.fillPath(path, QColor(bg)); p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(GOLD if k == self._hover else bd), 1.4 if k == self._hover else 1)); p.drawPath(path)
            pad = 14; av = 38; ax = r.right() - pad - av if rtl else r.left() + pad; ay = r.top() + 12
            ar = QRectF(ax, ay, av, av)
            p.setPen(Qt.NoPen); p.setBrush(QColor("#EF4444" if over else GOLD)); p.drawEllipse(ar)
            g = QLinearGradient(ar.topLeft(), ar.bottomRight()); g.setColorAt(0, QColor(NAVY)); g.setColorAt(1, QColor("#1B2A5E"))
            p.setBrush(g); p.drawEllipse(ar.adjusted(2.2, 2.2, -2.2, -2.2))
            ini = "".join(w[:1] for w in str(i.get("name") or "").split()[:2]) or "؟"
            p.setPen(QColor(GOLD_L)); p.setFont(_f(13)); p.drawText(ar, Qt.AlignCenter, ini)
            text, tbg, tfg = self.tag(i); p.setFont(_f(10.5)); tw = p.fontMetrics().horizontalAdvance(text) + 16
            tr = QRectF(r.left() + pad, r.top() + 12, tw, 20) if rtl else QRectF(r.right() - pad - tw, r.top() + 12, tw, 20)
            if tr.width() < r.width() - av - 3 * pad:
                p.setPen(Qt.NoPen); p.setBrush(QColor(tbg)); p.drawRoundedRect(tr, 10, 10); p.setPen(QColor(tfg)); p.drawText(tr, Qt.AlignCenter, text)
            al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter; tx = QRectF(r.left() + pad, 0, r.width() - 2 * pad, 0)
            y = ay + av + 4
            p.setPen(QColor(_ink())); p.setFont(_f(14)); p.drawText(QRectF(tx.x(), y, tx.width(), 20), al, str(i.get("name") or ""))
            p.setPen(QColor(_muted())); p.setFont(_f(11, False)); p.drawText(QRectF(tx.x(), y + 19, tx.width(), 16), al, str(i.get("dept") or ""))
            yb = r.bottom() - 54
            p.setPen(QColor(_ink())); p.setFont(_f(min(22, r.width() * .1))); p.drawText(QRectF(tx.x(), yb - 6, tx.width(), 28), al, fmt_hms(L.live_seconds(i, now)))
            p.setPen(QColor(_muted())); p.setFont(_f(11, False))
            p.drawText(QRectF(tx.x(), yb + 22, tx.width(), 16), al, T("الشهر: %s ساعة") % fmt_hm(i.get("month_hours")))
            br = QRectF(r.left() + pad, r.bottom() - 10, r.width() - 2 * pad, 4)
            p.setPen(Qt.NoPen); p.setBrush(QColor("#2A375E" if dark else "#E3E6EF")); p.drawRoundedRect(br, 2, 2)
            pct = max(0.0, min(1.0, float(i.get("day_pct") or 0) / 100.0)); fw = br.width() * pct
            p.setBrush(QColor(bar)); p.drawRoundedRect(QRectF(br.right() - fw, br.top(), fw, 4) if rtl else QRectF(br.left(), br.top(), fw, 4), 2, 2)
        p.end()


class DutyCard(Card):
    open_board = Signal()

    def __init__(self):
        super().__init__("المناوبون الآن", "timer", "مؤقت حي لساعات اليوم وإجمالي الشهر")
        self.mode = "in"; self.all = []
        self.tabs = {}
        for key, text in (("in", "على رأس العمل"), ("all", "الكل")):
            b = QPushButton(T(text)); b.setObjectName("dutytab"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_mode(k)); self.head.addWidget(b); self.tabs[key] = (b, text)
        self.tabs["in"][0].setChecked(True)
        self.grid = DutyGrid(); self.grid.clicked.connect(lambda _i: self.open_board.emit()); self.body.addWidget(self.grid, 1)

    def set_mode(self, k):
        self.mode = k
        for kk, (b, _t) in self.tabs.items():
            b.setChecked(kk == k)
        self._apply()

    def fill(self, items):
        self.all = list(items or []); self._apply()

    def _apply(self):
        from .. import liveboard as L
        ins = [i for i in self.all if i.get("state") == "in"]
        shown = L.arrange(self.all, "all", sort="state") if self.mode == "all" else sorted(ins, key=lambda i: -L.live_seconds(i))
        for kk, (b, t) in self.tabs.items():
            b.setText("%s  %d" % (T(t), len(ins) if kk == "in" else len(self.all)))
        self.grid.set_items(shown)


# ---------------------------------------------------------------- نسبة الحضور + حضور الأسبوع
class _Ring(QWidget):
    def __init__(self):
        super().__init__(); self.pct, self.total = 0, 0; self.setFixedSize(128, 128)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(10, 10, -10, -10)
        p.setPen(QPen(QColor("#2A375E" if _dark() else "#E8EAF2"), 13)); p.drawEllipse(r)
        p.setPen(QPen(QColor(GOLD), 13, Qt.SolidLine, Qt.RoundCap)); p.drawArc(r, 90 * 16, -int(self.pct * 3.6 * 16))
        p.setPen(QColor(_ink())); p.setFont(_f(26)); p.drawText(QRectF(r.x(), r.y() + 22, r.width(), 40), Qt.AlignCenter, "%d%%" % self.pct)
        p.setPen(QColor(_muted())); p.setFont(_f(11, False)); p.drawText(QRectF(r.x(), r.y() + 60, r.width(), 18), Qt.AlignCenter, T("من %d موظف") % self.total)
        p.end()


class RatioCard(Card):
    LEG = (("present", "حاضر", "#22C55E"), ("late", "متأخر", "#F59E0B"), ("absent", "غائب", "#EF4444"), ("leave", "إجازة/استئذان", "#A78BFA"), ("left", "غادر", "#38BDF8"))

    def __init__(self):
        super().__init__("نسبة الحضور اليوم", "chart")
        h = QHBoxLayout(); h.setSpacing(10); self.body.addLayout(h, 1)
        lv = QVBoxLayout(); lv.setSpacing(4); self.vals = {}
        for k, t, c in self.LEG:
            row = QHBoxLayout(); dot = QLabel(); dot.setFixedSize(10, 10); dot.setStyleSheet("background:%s;border-radius:3px" % c)
            lb = ElideLabel(T(t)); lb.setObjectName("cardrow"); n = QLabel("0"); n.setObjectName("cardnum")
            row.addWidget(dot); row.addWidget(lb, 1); row.addWidget(n); lv.addLayout(row); self.vals[k] = n
        lv.addStretch(); self.ring = _Ring(); h.addLayout(lv, 1); h.addWidget(self.ring, 0, Qt.AlignVCenter)

    def fill(self, items):
        items = list(items or []); sched = [i for i in items if i.get("state") not in ("off", "past")]
        present = sum(1 for i in items if i.get("state") in ("in", "left"))
        vals = {"present": present, "late": sum(1 for i in items if i.get("late")), "absent": sum(1 for i in items if i.get("state") == "none"),
                "leave": sum(1 for i in items if i.get("state") == "leave"), "left": sum(1 for i in items if i.get("state") == "left")}
        for k, lb in self.vals.items():
            lb.setText(str(vals[k]))
        self.ring.pct = int(round(100.0 * present / len(sched))) if sched else 0; self.ring.total = len(items); self.ring.update()


class _Line(QWidget):
    def __init__(self):
        super().__init__(); self.data = []; self.setMinimumHeight(110)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); W, H = self.width(), self.height()
        if not self.data:
            p.end(); return
        rtl = self.layoutDirection() == Qt.RightToLeft; n = len(self.data); top = max(1, max(v for _d, v in self.data))
        x0, x1, y0, y1 = 18, W - 18, 10, H - 26
        xs = [(x1 - (x1 - x0) * k / max(1, n - 1)) if rtl else (x0 + (x1 - x0) * k / max(1, n - 1)) for k in range(n)]
        pts = [QPointF(xs[k], y1 - (y1 - y0) * v / top) for k, (_d, v) in enumerate(self.data)]
        path = QPainterPath(pts[0])
        for a, b in zip(pts, pts[1:]):
            mx = (a.x() + b.x()) / 2; path.cubicTo(QPointF(mx, a.y()), QPointF(mx, b.y()), b)
        area = QPainterPath(path); area.lineTo(pts[-1].x(), y1); area.lineTo(pts[0].x(), y1); area.closeSubpath()
        g = QLinearGradient(0, y0, 0, y1); g.setColorAt(0, QColor(212, 175, 55, 90)); g.setColorAt(1, QColor(212, 175, 55, 0))
        p.fillPath(area, g); p.setPen(QPen(QColor("#C9A227"), 2.4)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        days = (T("الاثنين"), T("الثلاثاء"), T("الأربعاء"), T("الخميس"), T("الجمعة"), T("السبت"), T("الأحد"))
        p.setFont(_f(9.5, False)); fm = p.fontMetrics(); step = (pts[1].x() - pts[0].x()) if n > 1 else 60
        if n > 1 and max(fm.horizontalAdvance(x) for x in days) + 4 > abs(step):     # 100.31.3: أسماء مختصرة إن ضاقت (Tue بدل Tuesday)
            days = tuple(x[:3] if x.isascii() else x for x in days)
        for k, (pt, (d, v)) in enumerate(zip(pts, self.data)):
            last = k == n - 1
            p.setPen(QPen(QColor("#FFFFFF" if not _dark() else "#16213F"), 2)); p.setBrush(QColor(NAVY if last else "#C9A227")); p.drawEllipse(pt, 5 if last else 4, 5 if last else 4)
            try:
                name = T("اليوم") if last else days[datetime.strptime(d, "%Y-%m-%d").weekday()]
            except ValueError:
                name = ""
            p.setPen(QColor(_muted())); p.drawText(QRectF(pt.x() - 30, y1 + 8, 60, 14), Qt.AlignCenter, name)
        p.end()


class WeekCard(Card):
    def __init__(self):
        super().__init__("حضور الأسبوع", "cal")
        self.line = _Line(); self.body.addWidget(self.line, 1)

    def fill(self, week):
        week = list(week or []); self.line.data = week; self.line.update()
        avg = round(sum(v for _d, v in week) / len(week)) if week else 0
        self.sub.setText(T("متوسط %d موظف") % avg); self._fit_sub()


# ---------------------------------------------------------------- الصف السفلي
class PendingCard(Card):
    open_section = Signal(str)
    TINT = {"leave": "#0F766E", "report": "#7C3AED", "wallet": "#B8901F", "money": "#16A34A", "alert": "#DC2626", "timer": "#DC2626", "shift": "#EA580C"}

    def __init__(self):
        super().__init__("بانتظار قرارك", "bell")

    def fill(self, rows, can=lambda k: True):
        _clear(self.body); shown = 0
        for r in rows:
            if not can(r["target"]) or shown >= 5 or (not r.get("chip") and not r.get("value")):
                continue
            b = QPushButton(); b.setObjectName("pendrow"); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(50)
            b.clicked.connect(lambda _=False, k=r["target"]: self.open_section.emit(k))
            h = QHBoxLayout(b); h.setContentsMargins(6, 4, 6, 4); h.setSpacing(10)
            col = self.TINT.get(r["icon"], "#1B2A5E")
            ic = QLabel(); ic.setPixmap(design2.disc(r["icon"], 36, col, QColor(col).lighter(185) if not _dark() else QColor(255, 255, 255, 22), .5))
            tv = QVBoxLayout(); tv.setSpacing(0)
            title = r["title"]
            if title.startswith("رواتب "):
                title = T("رواتب %s") % T(title[len("رواتب "):])
            t = QLabel(T(title)); t.setObjectName("pendtitle")
            sub = r["sub"]
            if sub.startswith("موعد الصرف "):
                sub = T("موعد الصرف %s") % T(sub[len("موعد الصرف "):])
            s = QLabel(T(sub)); s.setObjectName("cardmuted")
            tv.addWidget(t); tv.addWidget(s)
            v = QLabel((T("%d يوم") % r["value"]) if r.get("chip") else str(r["value"])); v.setObjectName("pendchip" if r.get("chip") else "pendnum"); v.setAlignment(Qt.AlignCenter)
            for w in (ic, t, s, v):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
            h.addWidget(ic); h.addLayout(tv, 1); h.addWidget(v); self.body.addWidget(b); shown += 1
        if not shown:
            e = ElideLabel(T("لا شيء بانتظارك الآن")); e.setObjectName("cardempty"); e.setAlignment(Qt.AlignCenter); self.body.addWidget(e)
        self.body.addStretch()


class QuickCard(Card):
    action = Signal(str)
    ITEMS = (("new_emp", "موظف جديد", "useradd", ("#0B1430", "#1B2A5E"), "#F3D98B"), ("payroll", "مسير الرواتب", "wallet", ("#E6C35C", "#B8901F"), "#FFFFFF"),
             ("pdf", "تقرير اليوم", "report", ("#14B8A6", "#0F766E"), "#FFFFFF"), ("phone", "ربط جوال", "phone", ("#8B5CF6", "#6D28D9"), "#FFFFFF"))

    def __init__(self):
        super().__init__("إجراءات سريعة", "grid")
        g = QGridLayout(); g.setSpacing(10); self.body.addLayout(g, 1); self.btns = {}
        for k, (key, text, ic, grad, fg) in enumerate(self.ITEMS):
            b = QPushButton(); b.setObjectName("quicktile"); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(64)
            v = QVBoxLayout(b); v.setContentsMargins(6, 10, 6, 8); v.setSpacing(6)
            il = QLabel(); il.setPixmap(_grad_tile(ic, 44, grad, fg)); il.setAlignment(Qt.AlignCenter); il._spec = (ic, grad, fg)
            self.icons = getattr(self, "icons", []) + [il]
            tl = QLabel(T(text)); tl.setObjectName("quicktext"); tl.setAlignment(Qt.AlignCenter)
            for w in (il, tl):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
            v.addWidget(il); v.addWidget(tl); b.clicked.connect(lambda _=False, kk=key: self.action.emit(kk))
            g.addWidget(b, k // 2, k % 2); self.btns[key] = b


def _grad_tile(icon, size, grad, fg):
    from PySide6.QtGui import QPixmap
    dpr = 2.0; n = int(size * dpr); pm = QPixmap(n, n); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); g = QLinearGradient(0, 0, n, n); g.setColorAt(0, QColor(grad[0])); g.setColorAt(1, QColor(grad[1]))
    p.setPen(Qt.NoPen); p.setBrush(g); p.drawRoundedRect(QRectF(0, 0, n, n), n * .3, n * .3)
    s = size * .5; ic = design2.pix(icon, s, fg, 2.0); p.drawPixmap(QRectF((n - s * dpr) / 2, (n - s * dpr) / 2, s * dpr, s * dpr), ic, QRectF(ic.rect())); p.end()
    pm.setDevicePixelRatio(dpr); return pm


class SecurityCard(Card):
    open_section = Signal(str)

    def __init__(self):
        super().__init__("الأمان والشبكة", "shield")
        self.banner = QFrame(); self.banner.setObjectName("secok"); bh = QHBoxLayout(self.banner); bh.setContentsMargins(14, 8, 14, 8); bh.setSpacing(12)
        self.bic = QLabel(); bv = QVBoxLayout(); bv.setSpacing(0)
        self.bt = QLabel(); self.bt.setObjectName("sectitle"); self.bs = QLabel(); self.bs.setObjectName("cardmuted"); bv.addWidget(self.bt); bv.addWidget(self.bs)
        bh.addWidget(self.bic); bh.addLayout(bv, 1); self.body.addWidget(self.banner)
        self.rows = {}
        for key, text, target in (("attempts", "محاولات اختراق محظورة اليوم", "shield"), ("banned", "عناوين IP محظورة تلقائياً", "shield"), ("phones", "جوالات مرتبطة من الخارج", "emplink")):
            b = QPushButton(); b.setObjectName("secrow"); b.setCursor(Qt.PointingHandCursor); h = QHBoxLayout(b); h.setContentsMargins(4, 8, 4, 8)
            t = ElideLabel(T(text)); t.setObjectName("cardrow"); n = QLabel("0"); n.setObjectName("secnum")
            for w in (t, n):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
            h.addWidget(t, 1); h.addWidget(n); b.clicked.connect(lambda _=False, k=target: self.open_section.emit(k))
            self.body.addWidget(b); self.rows[key] = n
        self.body.addStretch(); self.set_health([])

    def set_health(self, alerts):
        ok = not alerts
        self.banner.setObjectName("secok" if ok else "secwarn"); self.banner.style().unpolish(self.banner); self.banner.style().polish(self.banner)
        col = "#16A34A" if ok else "#D97706"
        self.bic.setPixmap(design2.pix("shield", 34, col, 1.9))
        self.bt.setText(T("النظام محمي بالكامل") if ok else T("يحتاج انتباهك: %d") % len(alerts))
        self.bt.setStyleSheet("color:%s" % col)
        self.bs.setText(T("قاعدة مشفّرة · كلمات سر مشفّرة · حظر تلقائي") if ok else T(alerts[0])[:60])

    def fill(self, sec):
        for k, lb in self.rows.items():
            v = int((sec or {}).get(k, 0)); lb.setText(str(v))
            lb.setStyleSheet("color:%s" % ("#DC2626" if k == "attempts" and v else _ink()))


class DevicesCard(Card):
    open_section = Signal(str)
    pull_now = Signal()

    def __init__(self):
        super().__init__("أجهزة البصمة", "finger")
        self.list = QVBoxLayout(); self.list.setSpacing(4); self.body.addLayout(self.list); self.body.addStretch()
        self.bar = QFrame(); self.bar.setObjectName("pullbar"); h = QHBoxLayout(self.bar); h.setContentsMargins(14, 8, 10, 8); h.setSpacing(10)
        ic = QLabel(); ic.setPixmap(design2.pix("sync", 20, "#F3D98B", 2.0))
        self.next_lbl = ElideLabel(T("السحب التالي بعد")); self.next_lbl.setObjectName("pulltext")
        self.count = QLabel("--:--"); self.count.setObjectName("pullcount")
        self.btn = ElideButton(T("سحب الآن")); self.btn.setObjectName("pullbtn"); self.btn.setCursor(Qt.PointingHandCursor); self.btn.clicked.connect(self.pull_now.emit)
        h.addWidget(ic); h.addWidget(self.next_lbl); h.addWidget(self.count); h.addStretch(); h.addWidget(self.btn)
        self.body.addWidget(self.bar)
        self.next_at = None; self.tick = QTimer(self); self.tick.setInterval(1000); self.tick.timeout.connect(self._count)

    def showEvent(self, e):
        self.tick.start(); self._count(); super().showEvent(e)

    def hideEvent(self, e):
        self.tick.stop(); super().hideEvent(e)

    def busy(self, on):
        self.btn.setEnabled(not on); self.btn.setText(T("جارٍ السحب…") if on else T("سحب الآن"))

    def _count(self):
        if not self.next_at:
            self.count.setText("—"); return
        left = (self.next_at - datetime.now()).total_seconds()
        self.count.setText(T("الآن") if left <= 0 else ("%02d:%02d" % (left // 60, left % 60) if left < 3600 else "%d:%02d:%02d" % (left // 3600, left % 3600 // 60, left % 60)))

    def fill(self, data):
        data = data or {}; self._last = data; _clear(self.list)
        iv = int(data.get("interval") or 0)
        self.sub.setText((T("سحب تلقائي كل %d دقيقة") % iv) if iv else T("السحب التلقائي متوقف")); self._fit_sub()
        devs = data.get("devices") or []
        for d in devs[:getattr(self, 'max_rows', 3)]:
            b = QPushButton(); b.setObjectName("devrow"); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda: self.open_section.emit("devices"))
            h = QHBoxLayout(b); h.setContentsMargins(4, 4, 4, 4); h.setSpacing(10)
            ic = QLabel(); ic.setPixmap(_grad_tile("finger", 34, ("#0B1430", "#1B2A5E"), "#F3D98B"))
            tv = QVBoxLayout(); tv.setSpacing(0)
            nm = ElideLabel(d["name"]); nm.setObjectName("devname"); ip = ElideLabel(d["ip"]); ip.setObjectName("cardmuted"); ip.setLayoutDirection(Qt.LeftToRight)
            tv.addWidget(nm); tv.addWidget(ip)
            st = ElideLabel("● " + (T("متصل") if d["online"] else T("غير متصل"))); st.setStyleSheet("color:%s;font-size:11px;font-weight:700" % ("#16A34A" if d["online"] else "#DC2626"))
            n = QLabel(str(d["today"]) if d["online"] or d["today"] else "—"); n.setObjectName("devnum")
            for w in (ic, nm, ip, st, n):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
            h.addWidget(ic); h.addLayout(tv, 1); h.addWidget(st); h.addWidget(n); self.list.addWidget(b)
        if not devs:
            e = ElideLabel(T("لا توجد أجهزة بصمة بعد")); e.setObjectName("cardempty"); e.setAlignment(Qt.AlignCenter); self.list.addWidget(e)
        try:
            self.next_at = datetime.strptime(data.get("next") or "", "%Y-%m-%d %H:%M:%S")
        except ValueError:
            self.next_at = None
        self._count()


class HomeBody(QWidget):
    """الجسم كاملاً: صف أوسط (المناوبون الآن + عمود النسبة والأسبوع) وصف سفلي من أربع بطاقات."""
    def __init__(self):
        super().__init__(); v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(14)
        mid = QHBoxLayout(); mid.setSpacing(14)
        self.duty = DutyCard(); mid.addWidget(self.duty, 1)
        col = QVBoxLayout(); col.setSpacing(14); self.ratio = RatioCard(); self.week = WeekCard()
        col.addWidget(self.ratio, 1); col.addWidget(self.week, 1)
        side = QWidget(); side.setLayout(col); side.setMinimumWidth(340); side.setMaximumWidth(440); mid.addWidget(side, 0)
        v.addLayout(mid, 58)
        bot = QHBoxLayout(); bot.setSpacing(14)
        self.devices = DevicesCard(); self.security = SecurityCard(); self.quick = QuickCard(); self.pending = PendingCard()
        for w in (self.devices, self.security, self.quick, self.pending):
            bot.addWidget(w, 1)
        v.addLayout(bot, 42)
        self.setMinimumHeight(620)


# ======================================================================= 100.31.0 — التصميم المعتمد الأخير
# شريط تنبيهات من خمس بطاقات، «المداومون الآن» لوحة كحلية بإطار ذهبي بحجم ثابت (15 موظفاً) تتقلّب تلقائياً،
# «الجوالات المتصلة» برادار صغير مكان «حضور الأسبوع» وتفتح لوحة تفاصيل، وصف سفلي: وثائق، الإضافي، تغطية الأقسام، إجراءات.

class MiniCard(Card):
    """بطاقة تنبيه صغيرة: شريط لون جانبي، أيقونة بدائرة ملوّنة، عنوان ووصف، رقم كبير، وأسطر وأزرار."""
    open_section = Signal(str)

    def __init__(self, title, icon, sub, color, target=""):
        super().__init__(title, icon, ""); self.color, self.target = color, target
        self.ic.setPixmap(design2.disc(icon, 34, color, QColor(color).lighter(180) if not _dark() else QColor(255, 255, 255, 24), .52))
        self.sub.setText(""); self.title.setStyleSheet("font-size:14px"); self.title.setWordWrap(True)
        sv = ElideLabel(T(sub)); sv.setObjectName("cardmuted"); self.layout().insertWidget(1, sv); self.subline = sv
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); self.setMinimumWidth(150)
        # 100.39.1: الرقم الكبير بلون البطاقة بس مقروء (البرتقالي فوق الأبيض كان 2.1:1)
        self.num = QLabel("0"); self.num.setStyleSheet("color:%s;font-size:26px;font-weight:900" % theme.fit(color, "#16213F" if _dark() else "#FFFFFF", 3.0)); self.head.addWidget(self.num)
        self.rows = QVBoxLayout(); self.rows.setSpacing(5); self.body.addLayout(self.rows); self.body.addStretch()
        self.btns = QHBoxLayout(); self.btns.setSpacing(6); self.body.addLayout(self.btns)
        self.setMinimumHeight(120)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen); p.setBrush(QColor(self.color))
        x = self.width() - 5 if self.layoutDirection() == Qt.RightToLeft else 1
        p.drawRoundedRect(QRectF(x, 14, 4, self.height() - 28), 2, 2); p.end()

    def set_rows(self, rows, empty="لا شيء الآن"):
        _clear(self.rows)
        for text, right, tint in rows[:getattr(self, "max_rows", 3)]:
            f = QFrame(); f.setObjectName("minirow"); h = QHBoxLayout(f); h.setContentsMargins(9, 4, 9, 4); h.setSpacing(6)
            a = ElideLabel(text); a.setObjectName("cardrow"); b = QLabel(right); b.setObjectName("cardmuted")
            if tint:
                b.setStyleSheet("color:%s;font-weight:800" % tint)
            h.addWidget(a, 1); h.addWidget(b); self.rows.addWidget(f)
        if not rows and getattr(self, "max_rows", 3):
            e = ElideLabel(T(empty)); e.setObjectName("cardempty"); e.setAlignment(Qt.AlignCenter); self.rows.addWidget(e)

    def add_btn(self, text, target, solid=True):
        b = ElideButton(T(text)); b.setObjectName("cardbtn" if solid else "cardlink"); b.setCursor(Qt.PointingHandCursor)
        if solid:
            bg, fg = theme.solid(self.color)               # 100.39.1: أبيض فوق برتقالي ما بينقرأ — كحلي أو درجة أغمق
            b.setStyleSheet("background:%s;color:%s" % (bg, fg))
        b.clicked.connect(lambda _=False, k=target: self.open_section.emit(k)); self.btns.addWidget(b, 1); return b


class AlertStrip(QWidget):
    """الصف الأول: بصمات ناقصة، طلبات بانتظار موافقتك، غياب بدون إذن، أجهزة البصمة، آخر نسخة احتياطية."""
    open_section = Signal(str)

    def __init__(self, devices):
        super().__init__(); h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(12)
        self.missing = MiniCard("بصمات ناقصة", "finger", "دخول بلا خروج (نسي البصمة؟)", "#E5484D")
        self.missing.add_btn("تصحيح", "attsearch"); self.missing.add_btn("الدوام المباشر", "liveboard", False)
        self.requests = MiniCard("طلبات معلّقة", "bell", "إجازات وسلف وإضافي ومستندات", "#3A6EE8")
        self.requests.add_btn("الإجازات", "leaves"); self.requests.add_btn("السلف", "loans", False)
        self.absent = MiniCard("غياب بدون إذن", "alert", "متوقَّعون اليوم ولم يبصموا", "#F59E0B")
        self.absent.add_btn("عرض", "liveboard"); self.absent.add_btn("المتابعة", "followup", False)
        self.backup = MiniCard("آخر نسخة احتياطية", "db", "تلقائية · مشفّرة", "#16A34A")
        self.backup.add_btn("نسخ الآن", "backup"); self.backup.add_btn("استعادة", "backup", False)
        self.devices = devices
        for w in (self.missing, self.requests, self.absent):
            h.addWidget(w, 1); w.open_section.connect(self.open_section.emit)
        h.addWidget(devices, 1); h.addWidget(self.backup, 1); self.backup.open_section.connect(self.open_section.emit)

    def resizeEvent(self, e):
        """100.31.3: على الشاشات الأضيق (1366 وما شابه) تختفي بطاقة النسخ الاحتياطي (موجودة بقائمة الإدارة) حتى لا تُقصّ
        عناوين باقي البطاقات."""
        w = self.width(); self.backup.setVisible(w >= 1480 and "backup" not in getattr(self, "hidden", ()))
        super().resizeEvent(e)

    def refill(self):
        if getattr(self, "_last", None):
            self.fill(*self._last)
        if getattr(self.devices, "_last", None) is not None:
            self.devices.fill(self.devices._last)

    def fill(self, items, pending, backups, can=lambda k: True):
        self._last = (items, pending, backups, can)
        miss = [i for i in items if i.get("forgot")]
        self.missing.num.setText(str(len(miss)))
        self.missing.set_rows([(str(i.get("name") or ""), (i["first"].strftime("%H:%M") if i.get("first") else ""), "") for i in miss])
        reqs = [r for r in pending if r.get("target") in ("leaves", "loans", "esign", "overtime") and not r.get("chip") and int(r.get("value") or 0) > 0 and can(r["target"])]
        self.requests.num.setText(str(sum(int(r["value"]) for r in reqs)))
        self.requests.set_rows([(T(r["title"]), str(r["value"]), "#3A6EE8") for r in reqs], "لا طلبات بانتظارك")
        ab = [i for i in items if i.get("state") == "none"]
        self.absent.num.setText(str(len(ab)))
        self.absent.set_rows([(str(i.get("name") or ""), str(i.get("dept") or ""), "") for i in ab], "الكل حاضر أو بإذن")
        if backups:
            self.backup.num.setText("✓"); self.backup.num.setStyleSheet("color:#16A34A;font-size:24px;font-weight:900")
            self.backup.set_rows([(T("نجحت") + " · " + b["at"], "%.0f MB" % (b["kb"] / 1024.0) if b["kb"] >= 1024 else "%d KB" % b["kb"], "") for b in backups])
        else:
            self.backup.num.setText("!"); self.backup.num.setStyleSheet("color:#E5484D;font-size:24px;font-weight:900")
            self.backup.set_rows([(T("لا توجد نسخة احتياطية بعد"), "", "#E5484D")], "")


class DutyTip(QWidget):
    """100.31.3 — مربع بيانات الموظف عند مرور الماوس (التصميم 2 المعتمد): وجه ساعة حقيقية عليه قوس الدوام
    من ساعة الدخول حتى نهاية الدوام، والعقرب على الوقت الآن، وبجانبه أسطر بأيقونات واضحة. نافذة عائمة فوق كل شيء
    حتى لا تُقصّ داخل لوحة المداومين، ولا تأخذ التركيز."""
    W, H = 500, 352

    def __init__(self, parent=None):
        super().__init__(parent, Qt.ToolTip | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents); self.setProperty("royal_fixed", True)
        self.item, self.rtl = None, True; self.setFixedSize(self.W, self.H); self.name_fmt = "short"
        self.tick = QTimer(self); self.tick.setInterval(1000); self.tick.timeout.connect(self.update)

    def show_for(self, item, card_global, rtl, now=None):
        """card_global: مستطيل البطاقة بإحداثيات الشاشة — المربع تحتها إن اتّسع، وإلا فوقها، ولا يغطي البطاقة أبداً."""
        self.item, self.rtl = item, rtl
        self.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        from PySide6.QtGui import QGuiApplication
        scr = QGuiApplication.screenAt(card_global.center().toPoint()) or QGuiApplication.primaryScreen()
        g = QRectF(scr.availableGeometry()) if scr else QRectF(0, 0, 1920, 1080)
        x = card_global.center().x() - self.W / 2; y = card_global.bottom() + 8
        if y + self.H > g.bottom():
            y = card_global.top() - self.H - 8
        if y < g.top():                                                     # لا مكان فوق ولا تحت: بجانب البطاقة
            y = max(g.top(), min(g.bottom() - self.H, card_global.center().y() - self.H / 2))
            x = card_global.left() - self.W - 8 if rtl else card_global.right() + 8
            if x < g.left() or x + self.W > g.right():
                x = card_global.right() + 8 if rtl else card_global.left() - self.W - 8
        x = max(g.left() + 4, min(g.right() - self.W - 4, x))
        self.move(int(x), int(y)); self.update()
        if not self.isVisible():
            self.show(); self.tick.start()

    def hideEvent(self, e):
        self.tick.stop(); super().hideEvent(e)

    # -- مساعدات
    def _X(self, x, w):
        """x مقاسة من جهة بداية القراءة (يمين بالعربي) → إحداثي فعلي."""
        return self.W - x - w if self.rtl else x

    @staticmethod
    def _hand(h):
        """ساعة من اليوم (عشرية) → زاوية على وجه الساعة بالدرجات، باتجاه عقارب الساعة من 12."""
        return (h % 12.0) / 12.0 * 360.0

    def paintEvent(self, _):
        from .. import liveboard as L
        i = self.item
        if not i:
            return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        try:
            self._paint(p, i, datetime.now(), L)
        except Exception:
            pass
        p.end()

    def _paint(self, p, i, now, L):
        W, H, rtl, X = self.W, self.H, self.rtl, self._X
        A = Qt.AlignAbsolute | Qt.AlignVCenter
        a_start = A | (Qt.AlignRight if rtl else Qt.AlignLeft); a_end = A | (Qt.AlignLeft if rtl else Qt.AlignRight)
        p.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)    # محاذاة مطلقة، واتجاه النص حسب اللغة («12 دقيقة» صحيحة)
        sec, req, left, end_at = DutyShowGrid._times(i, now, L)
        first, last, state = i.get("first"), i.get("last"), i.get("state")
        over, done = i.get("month_over"), i.get("day_done")
        # الخلفية: كحلي ملكي بإطار ذهبي (ثابت في النهاري والليلي مثل لوحة المداومين)
        box = QRectF(1, 1, W - 2, H - 2); path = QPainterPath(); path.addRoundedRect(box, 20, 20)
        g = QLinearGradient(box.topLeft(), box.bottomRight()); g.setColorAt(0, QColor("#1A2A66")); g.setColorAt(1, QColor("#0B1430"))
        p.fillPath(path, g); p.setPen(QPen(QColor("#E9C46A"), 1.6)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        pad = 18
        # الرأس: الصورة، الاسم، القسم · الرقم، والحالة
        av = QRectF(X(pad, 50), 16, 50, 50)
        ag = QLinearGradient(av.topLeft(), av.bottomRight()); ag.setColorAt(0, QColor("#FFF4D6")); ag.setColorAt(1, QColor("#F3D38B"))
        p.setPen(QPen(QColor("#E9C46A"), 2)); p.setBrush(ag); p.drawEllipse(av)
        p.setPen(QColor(NAVY)); p.setFont(_f(16)); p.drawText(av, Qt.AlignCenter, initials(i.get("name")))
        if state == "left":
            st, sc = T("غادر"), "#F5A524"
        elif over:
            st, sc = T("تجاوز الساعات الشهرية"), "#FF4D5E"
        elif done:
            st, sc = T("أكمل يومه"), "#3DDC84"
        elif state in ("none", "leave", "off"):                             # 100.41.0: الغايب ما يطلع «على رأس العمل»
            st, sc = {"none": (T("لم يبصم"), "#FF4D5E"), "leave": (T("إجازة"), "#8FB0FF"), "off": (T("عطلة / راحة"), "#9FB0D4")}[state]
        else:
            st, sc = T("على رأس العمل"), "#3DDC84"
        p.setFont(_f(12)); sw = p.fontMetrics().horizontalAdvance(st) + 34; pill = QRectF(X(W - pad - sw, sw), 28, sw, 28)
        c = QColor(sc); c.setAlpha(40); p.setPen(Qt.NoPen); p.setBrush(c); p.drawRoundedRect(pill, 14, 14)
        p.setBrush(QColor(sc)); p.drawEllipse(QPointF(pill.right() - 14 if rtl else pill.left() + 14, pill.center().y()), 4, 4)
        p.setPen(QColor(sc)); p.drawText(pill.adjusted(8 if rtl else 24, 0, -24 if rtl else -8, 0), Qt.AlignCenter, st)
        nx = pad + 50 + 12; nw = W - nx - pad - sw - 10
        p.setPen(QColor("#FFFFFF")); p.setFont(_f(19)); fm = p.fontMetrics()
        p.drawText(QRectF(X(nx, nw), 15, nw, 28), a_start, fm.elidedText(fmt_name(i.get("name"), self.name_fmt), Qt.ElideRight, int(nw)))
        p.setPen(QColor("#9FB0D4")); p.setFont(_f(12.5, False))
        p.drawText(QRectF(X(nx, nw), 44, nw, 20), a_start, "%s · %s" % (T(i.get("dept") or ""), i.get("code") or ""))
        # الساعة
        D = 232; cr = QRectF(X(pad - 4, D), 82, D, D); self._clock(p, cr, i, now, sec, req, left, end_at)
        # أسطر الأيقونات
        lx = pad - 4 + D + 14; lw = W - lx - pad; rows = []
        if first is not None:
            rows.append(("enter", "#22C46E", T("دخل الساعة"), first.strftime("%H:%M")))
        if state == "left" and last is not None:
            rows.append(("left", "#F5A524", T("غادر الساعة"), last.strftime("%H:%M")))
        elif end_at is not None:
            rows.append(("flag", "#F0384B", T("ينتهي دوامه"), end_at.strftime("%H:%M")))
        rows.append(("timer", "#FFD36B", T("مدة الدوام"), fmt_hms(sec)))
        lim = float(i.get("limit") or 0)
        rows.append(("cal", "#8FB0FF", T("ساعات الشهر"), "%s/%s" % (fmt_hm(i.get("month_hours")), ("%d" % lim) if lim == int(lim) else fmt_hm(lim))))
        late = int(i.get("late") or 0)
        rows.append(("late", "#FFC75A", T("تأخير اليوم"), (T("%d دقيقة") % late) if late else T("بلا تأخير")))
        rows = rows[:5]; rh, gap = 40, 7; y0 = 82 + (D - (len(rows) * rh + (len(rows) - 1) * gap)) / 2
        for n, (ic, col, lab, val) in enumerate(rows):
            rr = QRectF(X(lx, lw), y0 + n * (rh + gap), lw, rh)
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 16)); p.drawRoundedRect(rr, 11, 11)
            ib = QRectF(rr.right() - 6 - 30 if rtl else rr.left() + 6, rr.top() + 5, 30, 30)
            cc = QColor(col); cc.setAlpha(40); p.setBrush(cc); p.drawRoundedRect(ib, 9, 9)
            p.drawPixmap(ib.adjusted(6, 6, -6, -6).toRect(), design2.pix(ic, 18, col, 2.0))
            tw = rr.width() - 30 - 18
            tr = QRectF(rr.left() + 8 if rtl else ib.right() + 8, rr.top(), tw, rh)
            p.setFont(_f(15)); vw = p.fontMetrics().horizontalAdvance(val)
            p.setPen(QColor("#FFFFFF")); p.drawText(tr, a_end, val)
            p.setFont(_f(12, False)); p.setPen(QColor("#B7C3E3"))
            p.drawText(tr.adjusted(0 if rtl else 0, 0, 0, 0), a_start, p.fontMetrics().elidedText(lab, Qt.ElideRight, int(max(30, tw - vw - 8))))
        # مفتاح الألوان
        p.setFont(_f(11.5, False)); fm = p.fontMetrics()
        keys = [("#22C46E", T("الدخول")), ("#F0384B", T("نهاية الدوام")), ("#FFFFFF", T("العقرب = الآن"))]
        tot = sum(fm.horizontalAdvance(t) + 16 for _, t in keys) + 22 * (len(keys) - 1); x = (W - tot) / 2; y = H - 30
        seq = keys if not rtl else keys
        pos = []
        for col, t in seq:
            w_ = fm.horizontalAdvance(t) + 16; pos.append((col, t, w_))
        cx = W - x if rtl else x
        for col, t, w_ in pos:
            r_ = QRectF(cx - w_ if rtl else cx, y, w_, 20)
            p.setPen(Qt.NoPen); p.setBrush(QColor(col)); p.drawEllipse(QPointF(r_.right() - 5 if rtl else r_.left() + 5, r_.center().y()), 5, 5)
            p.setPen(QColor("#C9D1E8")); p.drawText(r_.adjusted(0, 0, -16, 0) if rtl else r_.adjusted(16, 0, 0, 0), a_start, t)
            cx = cx - w_ - 22 if rtl else cx + w_ + 22

    def _clock(self, p, cr, i, now, sec, req, left, end_at):
        import math
        c = cr.center(); R = cr.width() / 2
        g = QLinearGradient(cr.topLeft(), cr.bottomRight()); g.setColorAt(0, QColor("#E9C46A")); g.setColorAt(.5, QColor("#8A6A1E")); g.setColorAt(1, QColor("#F3D98B"))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(c, R, R)
        p.setBrush(QColor("#0E1A44")); p.drawEllipse(c, R - 4, R - 4)
        for k in range(60):                                               # تدريج الدقائق والساعات
            a = math.radians(k * 6); big = k % 5 == 0
            r1, r2 = R - 9, R - (19 if big else 14)
            p.setPen(QPen(QColor("#E9C46A") if big else QColor(255, 255, 255, 70), 2.2 if big else 1.1, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(c.x() + r1 * math.sin(a), c.y() - r1 * math.cos(a)), QPointF(c.x() + r2 * math.sin(a), c.y() - r2 * math.cos(a)))
        p.setFont(_f(13)); p.setPen(QColor("#DCE3F5"))
        for h in range(1, 13):
            a = math.radians(h * 30); rn = R - 33
            p.drawText(QRectF(c.x() + rn * math.sin(a) - 13, c.y() - rn * math.cos(a) - 10, 26, 20), Qt.AlignCenter, str(h))
        first, last, state = i.get("first"), i.get("last"), i.get("state")
        hr = lambda d: d.hour + d.minute / 60.0 + d.second / 3600.0
        ar = QRectF(c.x() - (R - 9), c.y() - (R - 9), 2 * (R - 9), 2 * (R - 9))
        def arc(h1, h2, pen):
            span = min(359.0, max(0.0, h2 - h1) * 30.0)
            if span > .3:
                p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawArc(ar, int((90 - self._hand(h1)) * 16), -int(span * 16))
        def dot(h, col):
            a = math.radians(self._hand(h)); pt = QPointF(c.x() + (R - 9) * math.sin(a), c.y() - (R - 9) * math.cos(a))
            p.setPen(QPen(QColor("#FFFFFF"), 2.2)); p.setBrush(QColor(col)); p.drawEllipse(pt, 8, 8)
        if first is not None:
            h0 = hr(first); hn = hr(last) if state == "left" and last is not None else h0 + sec / 3600.0
            p.setPen(QPen(QColor(255, 255, 255, 22), 9)); p.setBrush(Qt.NoBrush); p.drawEllipse(ar)
            if req and state != "left":
                he = h0 + sec / 3600.0 + max(0, left) / 3600.0
                dp = QPen(QColor(255, 211, 107, 120), 4, Qt.CustomDashLine, Qt.RoundCap); dp.setDashPattern([.2, 2.4])
                arc(hn, he, dp)
            arc(h0, hn, QPen(QColor("#FFD36B"), 9, Qt.SolidLine, Qt.RoundCap))
            if state == "left" and last is not None:
                dot(hn, "#F5A524")
            elif end_at is not None:
                dot(h0 + sec / 3600.0 + max(0, left) / 3600.0, "#F0384B")
            dot(h0, "#22C46E")
        a = math.radians(self._hand(hr(now))); ln = R - 46                 # العقرب = الآن
        p.setPen(QPen(QColor("#FFFFFF"), 3.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c, QPointF(c.x() + ln * math.sin(a), c.y() - ln * math.cos(a)))
        p.setPen(QPen(QColor("#0B1430"), 2)); p.setBrush(QColor("#FFD36B")); p.drawEllipse(c, 6, 6)
        # الأرقام بالنص تحت المحور
        p.setPen(QColor("#FFFFFF")); p.setFont(_f(22)); p.drawText(QRectF(c.x() - 80, c.y() + 14, 160, 28), Qt.AlignCenter, fmt_hms(sec))
        if req and state == "in":
            lab = (T("باقي") if left > 0 else T("زيادة")) + "  " + fmt_hms(abs(left))
            p.setPen(QColor("#FFD36B" if left > 0 else "#7DFFB5")); p.setFont(_f(12.5))
            p.drawText(QRectF(c.x() - 80, c.y() + 42, 160, 20), Qt.AlignCenter, lab)
        elif state == "left":
            p.setPen(QColor("#FFD27A")); p.setFont(_f(12.5)); p.drawText(QRectF(c.x() - 80, c.y() + 42, 160, 20), Qt.AlignCenter, T("غادر"))


from .deptduty import DeptBoard, fmt_name, initials, short_name  # noqa: E402,F401  (100.39.0: مصدر واحد لاختصار الاسم)


class DutyShowGrid(DutyGrid):
    """شبكة «المداومون الآن» الفاخرة: 5 × 3 بحجم ثابت، تتقلّب الصفحات كل 6 ثوانٍ بقلب البطاقات كموجة،
    والعدّاد يمشي كل ثانية. تُرسم البطاقات الظاهرة فقط (سريعة مع آلاف الموظفين)."""
    COLS, ROWS, PERIOD, FLIP = 5, 3, 6.0, 1.1
    page_changed = Signal(int, int)

    def __init__(self):
        super().__init__(); self.page, self.paused = 0, False; self.t0 = None; self.compact = True
        self.name_fmt, self.hover_pause, self._hpause, self.blink, self.flash = "short", False, False, False, {}   # 100.41.0: من الإعدادات
        self.setMinimumHeight(104)                                   # 100.31.0: يأخذ مقاس الشاشة تلقائياً بلا تمرير
        # 100.37.0: مؤقّت واحد فقط (كان ينعمل مؤقّت جديد مع كل تغيير حجم، وتضل القديمة شغّالة)، والرسم السريع
        # وقت قلب الصفحة بس — باقي الوقت العدّاد بيتحدّث كل ثانية من مؤقّت DutyGrid (كان 25 رسمة بالثانية دايماً).
        self.anim = QTimer(self); self.anim.setInterval(200); self.anim.timeout.connect(self._frame)
        self.light = True                                            # 100.53.0: اللوحة رمادي فضي فاتح — ألوان مقروءة عليها

    def _col(self, c):
        from .dutymodes import light_col
        return light_col(self.light, c)

    def resizeEvent(self, e):
        """عدد الأعمدة والصفوف حسب المساحة المتاحة (بطاقة ≈ 220×108) — شاشة كبيرة = موظفون أكثر بالصفحة."""
        if getattr(self, "compact", False):                         # 100.31.3: بطاقات صغيرة على قد الاسم — عدد أكبر بنفس المكان
            c = max(3, int((self.width() + 8) // 188)); r = max(1, int((self.height() + 8) // 72))
        else:
            c = 5 if self.width() >= 1000 else max(2, int((self.width() + 10) // 200)); r = max(1, min(3, int((self.height() + 10) // 132)))
        if (c, r) != (self.COLS, self.ROWS) and hasattr(self, "page"):
            self.COLS, self.ROWS = c, r; self.page = min(self.page, self.pages() - 1); self.page_changed.emit(self.page, self.pages())
        super().resizeEvent(e)

    def showEvent(self, e):
        import time
        self.t0 = time.monotonic()
        if getattr(self, "anim", None) is not None:
            self.anim.start()
        super().showEvent(e)

    def hideEvent(self, e):
        if getattr(self, "anim", None) is not None:                     # قد يصل الحدث أثناء البناء على ويندوز
            self.anim.stop()
        if getattr(self, "_tipw", None) is not None:
            self._tipw.hide()
        super().hideEvent(e)

    def per(self):
        return self.COLS * self.ROWS

    def pages(self):
        return max(1, -(-len(self.items) // self.per()))

    def set_items(self, items):
        self.items = list(items); self.page = min(self.page, self.pages() - 1); self.update(); self.page_changed.emit(self.page, self.pages())

    def go(self, step):
        import time
        self.page = (self.page + step) % self.pages(); self.t0 = time.monotonic(); self.update(); self.page_changed.emit(self.page, self.pages())

    def progress(self):
        import time
        if self.t0 is None or self.pages() < 2:
            return 0.0
        return min(1.0, (time.monotonic() - self.t0) / self.PERIOD)

    def _frame(self):
        import time
        if self.paused or self.pages() < 2:
            if self.t0 is not None and not self.paused:
                self.t0 = time.monotonic()
            self.anim.setInterval(200)
            return
        el = time.monotonic() - self.t0
        if el >= self.PERIOD + self.FLIP:
            self.page = (self.page + 1) % self.pages(); self.t0 = time.monotonic() - self.FLIP * .5; self.page_changed.emit(self.page, self.pages())
            el = self.FLIP * .5
        flipping = el >= self.PERIOD - self.FLIP - .25
        self.anim.setInterval(40 if flipping else 200)
        if flipping:
            self.update()

    def _layout(self):
        w, h = self.width(), self.height(); gap = 8 if getattr(self, "compact", False) else 10
        cw = (w - gap * (self.COLS - 1)) / self.COLS; ch = (h - gap * (self.ROWS - 1)) / self.ROWS
        if getattr(self, "compact", False):
            ch = min(ch, 64)
        rtl = self.layoutDirection() == Qt.RightToLeft; out = []
        for k in range(self.per()):
            r, c = divmod(k, self.COLS); x = w - (c + 1) * cw - c * gap if rtl else c * (cw + gap)
            out.append(QRectF(x, r * (ch + gap), cw, ch))
        return out

    def mouseReleaseEvent(self, e):
        i = next((k for k, r in enumerate(self._rects) if r.contains(e.position())), -1)
        j = self.page * self.per() + i
        if 0 <= i and j < len(self.items):
            self.clicked.emit(self.items[j])

    def _flip(self, k):
        """زاوية القلب للبطاقة k (0..1 = يختفي القديم ثم يظهر الجديد) وأي صفحة تُعرض."""
        import time
        if self.paused or self.t0 is None or self.pages() < 2:
            return 0.0, self.page
        loc = time.monotonic() - self.t0 - (self.PERIOD - self.FLIP)
        u = (loc - (k % self.COLS) * .07 - (k // self.COLS) * .1) / .55
        if u <= 0:
            return 0.0, self.page
        if u >= 1:
            return 0.0, (self.page + 1) % self.pages()
        return (u * 2, self.page) if u < .5 else ((1 - u) * 2, (self.page + 1) % self.pages())

    def paintEvent(self, _):
        from .. import liveboard as L
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); now = datetime.now()
        rtl = self.layoutDirection() == Qt.RightToLeft; self._rects = self._layout()
        if not self.items:
            p.setPen(self._col("#9FB0D4")); p.setFont(_f(14, False)); p.drawText(QRectF(self.rect()), Qt.AlignCenter, T("لا أحد على رأس العمل الآن")); p.end(); return
        for k, r in enumerate(self._rects):
            f, pg = self._flip(k); idx = pg * self.per() + k
            if idx >= len(self.items):
                continue
            try:
                (self._mini if getattr(self, "compact", False) else self._card)(p, k, r, self.items[idx], f, now, rtl, L)
                if self.blink and f == 0 and self.flash:
                    t = self.flash.get(self.items[idx].get("id"))
                    if t is not None and time.monotonic() - t < 8.0:
                        import math
                        pth = QPainterPath(); pth.addRoundedRect(r.adjusted(-1, -1, 1, 1), 13, 13)
                        p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(255, 224, 138, int(110 + 110 * abs(math.sin(time.monotonic() * 3)))), 2.4)); p.drawPath(pth)
            except Exception:                                            # 100.31.2: بطاقة ببيانات ناقصة لا تُخفي باقي البطاقات
                p.restore() if p.isActive() else None
        p.end()
        self._sync_tip(rtl)

    def _sync_tip(self, rtl):
        """100.31.3: مربع الساعة (DutyTip) يتبع البطاقة تحت الماوس، ويختفي عند الخروج أو تغيّر الصفحة لموظف آخر."""
        j = self.page * self.per() + self._hover if self._hover >= 0 else -1
        tip = getattr(self, "_tipw", None)
        if not (0 <= self._hover < len(self._rects) and 0 <= j < len(self.items)) or not self.isVisible():
            if tip is not None and tip.isVisible():
                tip.hide()
            return
        if tip is None:
            tip = self._tipw = DutyTip(self.window())
        tip.name_fmt = self.name_fmt
        r = self._rects[self._hover]; tl = self.mapToGlobal(r.topLeft().toPoint())
        key = (id(self.items[j]), tl.x(), tl.y(), rtl)
        if key != getattr(self, "_tipkey", None) or not tip.isVisible():
            self._tipkey = key; tip.show_for(self.items[j], QRectF(tl.x(), tl.y(), r.width(), r.height()), rtl)
        else:
            tip.item = self.items[j]

    def enterEvent(self, e):
        if self.hover_pause and not self.paused:                         # 100.41.0: «توقف التقليب لما يكون الماوس فوقها»
            self.paused = self._hpause = True
        super().enterEvent(e)

    def leaveEvent(self, e):
        if self._hpause:
            self._hpause = False; self.paused = False; self.go(0)
        super().leaveEvent(e); self._sync_tip(self.layoutDirection() == Qt.RightToLeft)

    @staticmethod
    def _times(i, now, L):
        sec = max(0, int(L.live_seconds(i, now) or 0)); req = float(i.get("day_req") or 0) * 3600.0
        left = req - sec if req else 0; end_at = now + timedelta(seconds=max(0, left)) if req else None
        return sec, req, left, end_at

    def _mini(self, p, k, r, i, f, now, rtl, L):
        """بطاقة صغيرة: صورة بحلقة، الاسم، وسطر صغير (دخل ← ينتهي) والعدّاد، والباقي بشريط رفيع. التفاصيل عند مرور الماوس."""
        over, done, brk = i.get("month_over"), i.get("day_done"), i.get("state") == "left"
        sec, req, left, end_at = self._times(i, now, L)
        k_ = QColor("#FF4D5E" if over else "#3DDC84" if done else "#F5A524" if brk else "#E9C46A")
        p.save(); sy = max(.02, 1 - f); p.translate(r.center()); p.scale(1, sy); p.translate(-r.center()); p.setOpacity(1 - f * .6)
        path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 12, 12)
        bg = QColor(255, 77, 94, 40) if over else QColor(61, 220, 132, 34) if done else self._col((255, 255, 255, 20))
        p.fillPath(path, bg); p.setPen(QPen(self._col("#FFE08A") if k == self._hover else QColor(k_.red(), k_.green(), k_.blue(), 90), 1.1)); p.drawPath(path)
        av = 34; ax = r.right() - 8 - av if rtl else r.left() + 8; ar = QRectF(ax, r.center().y() - av / 2, av, av)
        pct = max(0.0, min(1.0, sec / req)) if req else 0.0
        p.setBrush(Qt.NoBrush); p.setPen(QPen(self._col((255, 255, 255, 30)), 2.6)); p.drawEllipse(ar.adjusted(1.3, 1.3, -1.3, -1.3))
        p.setPen(QPen(k_, 2.6, Qt.SolidLine, Qt.RoundCap)); p.drawArc(ar.adjusted(1.3, 1.3, -1.3, -1.3), 90 * 16, -int(pct * 360 * 16))
        blink = over and int(now.timestamp() * 2.2) % 2 == 0
        p.setPen(Qt.NoPen); p.setBrush(QColor("#FF4D5E") if blink else QColor("#FFE3E6" if over else "#E6FFF0" if done else "#FFF4D6")); p.drawEllipse(ar.adjusted(4.5, 4.5, -4.5, -4.5))
        p.setPen(QColor("#FFFFFF" if blink else NAVY)); p.setFont(_f(9.5)); p.drawText(ar, Qt.AlignCenter, initials(i.get("name")))
        p.setBrush(QColor("#F5A524" if brk else "#3DDC84")); p.setPen(QPen(self._col("#0F2050"), 1.6)); p.drawEllipse(QPointF(ar.left() + 4, ar.bottom() - 4), 4, 4)
        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
        tx = QRectF(r.left() + 8, r.top() + 6, r.width() - av - 22, 18) if rtl else QRectF(ar.right() + 6, r.top() + 6, r.width() - av - 22, 18)
        p.setPen(self._col("#FFFFFF")); p.setFont(_f(12.5)); p.drawText(tx, al, p.fontMetrics().elidedText(fmt_name(i.get("name"), self.name_fmt), Qt.ElideRight, int(tx.width())))
        first = i.get("first"); line = ""
        if first is not None:
            ar_ = " ← " if rtl else " → "                                  # السهم باتجاه القراءة
            line = first.strftime("%H:%M") + (ar_ + i["last"].strftime("%H:%M") if brk and i.get("last") else (ar_ + end_at.strftime("%H:%M") if end_at else ""))
        p.setFont(_f(9.5, False)); p.setPen(self._col("#9FB0D4")); p.setLayoutDirection(Qt.LeftToRight)
        sub = QRectF(tx.x(), r.top() + 25, tx.width(), 15); p.drawText(sub, (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter, line)
        big = "%02d:%02d" % (sec // 3600, sec % 3600 // 60)
        if req and i.get("state") == "in":
            rem = ("-%d:%02d" % (left // 3600, left % 3600 // 60)) if left > 0 else ("+%d:%02d" % ((-left) // 3600, (-left) % 3600 // 60))
        else:
            rem = ""
        p.setFont(_f(13)); p.setPen(self._col("#FF9AA5" if over else "#7DFFB5" if done else "#FFFFFF"))
        p.drawText(QRectF(tx.x(), r.top() + 40, tx.width(), 18), (Qt.AlignLeft if rtl else Qt.AlignRight) | Qt.AlignVCenter, big)
        if rem:
            p.setFont(_f(9.5)); p.setPen(self._col("#FFE08A" if left > 0 else "#7DFFB5"))
            p.drawText(QRectF(tx.x(), r.top() + 40, tx.width(), 18), (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter, rem)
        p.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        br = QRectF(r.left() + 8, r.bottom() - 5, r.width() - 16, 2.5); p.setPen(Qt.NoPen); p.setBrush(self._col((255, 255, 255, 20))); p.drawRoundedRect(br, 1.2, 1.2)
        fw = br.width() * pct; p.setBrush(k_); p.drawRoundedRect(QRectF(br.right() - fw, br.top(), fw, 2.5) if rtl else QRectF(br.left(), br.top(), fw, 2.5), 1.2, 1.2)
        p.restore()

    def _card(self, p, k, r, i, f, now, rtl, L):
            over, done, brk = i.get("month_over"), i.get("day_done"), i.get("state") == "left"
            sy = max(.02, 1 - f)
            p.save(); p.translate(r.center()); p.scale(1, sy); p.translate(-r.center())
            p.setOpacity(1 - f * .6)
            if over:
                bg0, bg1, bd, k_ = QColor(255, 77, 94, 44), self._col((255, 255, 255, 8)), QColor(255, 77, 94, 130), QColor("#FF4D5E")
            elif done:
                bg0, bg1, bd, k_ = QColor(61, 220, 132, 40), self._col((255, 255, 255, 8)), QColor(61, 220, 132, 130), QColor("#3DDC84")
            elif brk:
                bg0, bg1, bd, k_ = self._col((255, 255, 255, 22)), self._col((255, 255, 255, 8)), QColor(245, 165, 36, 90), QColor("#F5A524")
            else:
                bg0, bg1, bd, k_ = self._col((255, 255, 255, 24)), self._col((255, 255, 255, 8)), QColor(233, 196, 106, 46), QColor("#E9C46A")
            if k == self._hover:
                bd = self._col("#FFE08A")
            g = QLinearGradient(r.topLeft(), r.bottomLeft()); g.setColorAt(0, bg0); g.setColorAt(1, bg1)
            path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 15, 15); p.fillPath(path, g)
            p.setPen(QPen(bd, 1.2)); p.setBrush(Qt.NoBrush); p.drawPath(path)
            p.setPen(Qt.NoPen); p.setBrush(k_); p.drawRoundedRect(QRectF(r.left() + 14, r.top(), r.width() - 28, 2.5), 1.2, 1.2)
            pad = 11; av = 40; ax = r.right() - pad - av if rtl else r.left() + pad; ay = r.top() + 10; ar = QRectF(ax, ay, av, av)
            pct = max(0.0, min(1.0, float(i.get("day_pct") or 0) / 100.0))
            p.setBrush(Qt.NoBrush); p.setPen(QPen(self._col((255, 255, 255, 30)), 3.2)); p.drawEllipse(ar.adjusted(1.6, 1.6, -1.6, -1.6))
            p.setPen(QPen(k_, 3.2, Qt.SolidLine, Qt.RoundCap)); p.drawArc(ar.adjusted(1.6, 1.6, -1.6, -1.6), 90 * 16, -int(pct * 360 * 16))
            blink = over and int(now.timestamp() * 2.2) % 2 == 0
            ig = QLinearGradient(ar.topLeft(), ar.bottomRight())
            ig.setColorAt(0, QColor("#FF4D5E" if blink else {True: "#FFE3E6"}.get(bool(over), "#E6FFF0" if done else "#FFF4D6")))
            ig.setColorAt(1, QColor("#FF4D5E" if blink else ("#FFB0B8" if over else "#9FF0C2" if done else "#F3D38B")))
            p.setPen(Qt.NoPen); p.setBrush(ig); p.drawEllipse(ar.adjusted(5.5, 5.5, -5.5, -5.5))
            ini = initials(i.get("name"))
            p.setPen(QColor("#FFFFFF" if blink else NAVY)); p.setFont(_f(11)); p.drawText(ar, Qt.AlignCenter, ini)
            p.setBrush(QColor("#F5A524" if brk else "#3DDC84")); p.setPen(QPen(self._col("#0F2050"), 2))
            dot = QPointF(ar.left() + 5, ar.bottom() - 5); p.drawEllipse(dot, 5, 5)
            al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
            tx = QRectF(r.left() + pad, 0, r.width() - 2 * pad - av - 8, 0) if rtl else QRectF(r.left() + pad + av + 8, 0, r.width() - 2 * pad - av - 8, 0)
            p.setPen(self._col("#FFFFFF")); p.setFont(_f(13)); nm = p.fontMetrics().elidedText(fmt_name(i.get("name"), self.name_fmt), Qt.ElideRight, int(tx.width()))
            p.drawText(QRectF(tx.x(), ay + 2, tx.width(), 18), al, nm)
            p.setPen(self._col("#9FB0D4")); p.setFont(_f(10, False)); p.drawText(QRectF(tx.x(), ay + 21, tx.width(), 15), al, "%s · %s" % (i.get("dept") or "", i.get("code") or ""))
            tag = T("إضافي") if over else (T("أكمل") if done else (T("غادر") if brk else ""))
            if tag:
                p.setFont(_f(9.5)); tw = p.fontMetrics().horizontalAdvance(tag) + 12; trr = QRectF(r.left() + 8 if rtl else r.right() - 8 - tw, r.top() + 8, tw, 17)
                p.setPen(Qt.NoPen); p.setBrush(k_); p.drawRoundedRect(trr, 7, 7); p.setPen(QColor("#FFFFFF" if over else NAVY)); p.drawText(trr, Qt.AlignCenter, tag)
            sec = max(0, int(L.live_seconds(i, now) or 0)); yb = r.bottom() - 34
            big = "%02d:%02d" % (sec // 3600, sec % 3600 // 60); small = ":%02d" % (sec % 60)
            col = self._col("#FF9AA5" if over else ("#7DFFB5" if done else ("#FFD27A" if brk else "#FFFFFF")))
            p.setFont(_f(21)); fm = p.fontMetrics(); wb = fm.horizontalAdvance(big); p.setFont(_f(12)); ws = p.fontMetrics().horizontalAdvance(small)
            x0 = r.right() - pad - wb - ws if rtl else r.left() + pad
            p.setLayoutDirection(Qt.LeftToRight)                                     # الأرقام دائماً من اليسار لليمين
            p.setPen(col); p.setFont(_f(21)); p.drawText(QRectF(x0, yb - 6, wb + 2, 28), Qt.AlignLeft | Qt.AlignVCenter, big)
            c2 = QColor(col); c2.setAlpha(150); p.setPen(c2); p.setFont(_f(12)); p.drawText(QRectF(x0 + wb, yb - 1, ws + 2, 24), Qt.AlignLeft | Qt.AlignVCenter, small)
            p.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
            # 100.31.3: وقت الدخول، موعد انتهاء الدوام، والوقت الباقي (عدّاد تنازلي) بدل إجمالي الشهر
            req = float(i.get("day_req") or 0) * 3600.0; left = req - sec if req else 0
            first = i.get("first"); last = i.get("last")
            p.setFont(_f(10))
            def chip(text, at_start, fg, bg):
                w_ = p.fontMetrics().horizontalAdvance(text) + 14; y_ = ay + av + 6
                cr = (QRectF(r.right() - pad - w_, y_, w_, 19) if rtl else QRectF(r.left() + pad, y_, w_, 19)) if at_start else \
                     (QRectF(r.left() + pad, y_, w_, 19) if rtl else QRectF(r.right() - pad - w_, y_, w_, 19))
                p.setPen(Qt.NoPen); p.setBrush(bg); p.drawRoundedRect(cr, 8, 8); p.setPen(fg); p.drawText(cr, Qt.AlignCenter, text)
            if first is not None:
                chip("⏵ " + T("دخل %s") % first.strftime("%H:%M"), True, self._col("#E6ECFA"), self._col((255, 255, 255, 26)))
            if i.get("state") == "left" and last is not None:
                chip(T("غادر %s") % last.strftime("%H:%M"), False, self._col("#FFD27A"), QColor(245, 165, 36, 40))
            elif req:
                end_at = now + timedelta(seconds=max(0, left))
                chip("⏹ " + T("ينتهي %s") % end_at.strftime("%H:%M"), False, self._col("#FFE9A8"), QColor(233, 196, 106, 38))
            if req and i.get("state") == "in":
                if left > 0:
                    lt, lc, lab = "%02d:%02d:%02d" % (left // 3600, left % 3600 // 60, left % 60), self._col("#FFE08A"), T("باقي")
                else:
                    ex = -left; lt, lc, lab = "+%02d:%02d" % (ex // 3600, ex % 3600 // 60), self._col("#7DFFB5"), T("زيادة")
                p.setFont(_f(9.5)); lw = p.fontMetrics().horizontalAdvance(lab) + 4
                p.setFont(_f(15)); tw2 = p.fontMetrics().horizontalAdvance(lt)
                bx = r.left() + pad if rtl else r.right() - pad - tw2 - lw
                p.setPen(self._col("#9FB0D4")); p.setFont(_f(9.5))
                if rtl:
                    p.drawText(QRectF(bx + tw2 + 2, yb, lw, 22), Qt.AlignLeft | Qt.AlignVCenter, lab)
                else:
                    p.drawText(QRectF(bx, yb, lw, 22), Qt.AlignLeft | Qt.AlignVCenter, lab)
                p.setLayoutDirection(Qt.LeftToRight); p.setPen(lc); p.setFont(_f(15))
                p.drawText(QRectF(bx if rtl else bx + lw, yb - 2, tw2 + 2, 24), Qt.AlignLeft | Qt.AlignVCenter, lt)
                p.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
            br = QRectF(r.left() + pad, r.bottom() - 9, r.width() - 2 * pad, 3.5)
            p.setPen(Qt.NoPen); p.setBrush(self._col((255, 255, 255, 22))); p.drawRoundedRect(br, 1.7, 1.7)
            mp = max(0.0, min(1.0, sec / req)) if req else 0.0; fw = br.width() * mp
            p.setBrush(k_); p.drawRoundedRect(QRectF(br.right() - fw, br.top(), fw, 3.5) if rtl else QRectF(br.left(), br.top(), fw, 3.5), 1.7, 1.7)
            p.restore()


SHOW_QSS = """
QFrame#dutyshow { border-radius: 24px; border: 1px solid rgba(233,196,106,0.55);
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #152A5C, stop:.6 #0C1A3C, stop:1 #081430); }
QFrame#dutyshow QLabel { background: transparent; }
QFrame#dutyshow QLabel#showtitle { color: #FFE9A8; font-size: 20px; font-weight: 900; }
QFrame#dutyshow QLabel#showsub { color: #9FB0D4; font-size: 11px; }
QFrame#dutyshow QLabel#showlive { color: #5FF0A0; background: rgba(61,220,132,0.12); border: 1px solid rgba(61,220,132,0.35); border-radius: 10px; padding: 2px 10px; font-size: 11px; font-weight: 800; }
QFrame#dutyshow QPushButton#dutytab { background: rgba(255,255,255,0.06); color: #C7D2EA; border: 1px solid rgba(255,255,255,0.08); border-radius: 11px; padding: 6px 12px; font-size: 12px; font-weight: 800; }
QFrame#dutyshow QPushButton#dutytab:checked { color: #1B1404; border: none; background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFE08A, stop:1 #E2A93B); }
QFrame#dutyshow QPushButton#showctl { background: rgba(255,255,255,0.07); color: #FFD36B; border: 1px solid rgba(233,196,106,0.3); border-radius: 10px; min-width: 30px; max-width: 30px; min-height: 28px; max-height: 28px; padding: 0; font-weight: 900; }
QFrame#dutyshow QPushButton#showctl:hover { border-color: #FFE08A; }
QFrame#dutyshow QFrame#viewsw { background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.18); border-radius: 14px; }
QFrame#dutyshow QPushButton#viewtab { background: transparent; color: #C9D0EA; border: none; border-radius: 12px; padding: 4px 14px; font-size: 12px; font-weight: 800; }
QFrame#dutyshow QPushButton#viewtab:checked { color: #16224D; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F1D48A, stop:1 #CF9F3F); }
QFrame#dutyshow QLabel#showpage { color: #C7D2EA; font-size: 12px; font-weight: 800; }
""" + """
/* 100.50.1، الرمادي الفضي المعتمد: لوحة فاتحة، والذهبي للمختار */
QFrame#dutyshow { border-radius: 22px; border: 1px solid #C9D2DF; background: #E6EAF1; }
QFrame#dutyshow QLabel#showtitle { color: #0D1834; font-size: 20px; font-weight: 900; }
QFrame#dutyshow QLabel#showlive { color: #15803D; background: #DCFCE7; border: 1px solid #BBF7D0; }
QFrame#dutyshow QPushButton#dutytab { background: #D6DDE7; color: #334155; border: 1px solid #C9D2DF; border-radius: 10px; padding: 5px 10px; font-size: 12px; }
QFrame#dutyshow QPushButton#dutytab:checked { color: #FFE9A8; border: none; background: #16244A; }
QFrame#dutyshow QPushButton#deptsbtn { background: #F4F6F9; color: #0D1834; border: 1px solid #C9D2DF; border-radius: 10px; padding: 5px 12px; font-size: 12px; font-weight: 800; }
QFrame#dutyshow QPushButton#deptsbtn:hover { border-color: #D9B14F; }
QFrame#dutyshow QFrame#viewsw { background: #D6DDE7; border: 1px solid #C9D2DF; }
QFrame#dutyshow QPushButton#viewtab { color: #334155; }
QFrame#dutyshow QPushButton#viewtab:checked { color: #FFE9A8; background: #16244A; }
QFrame#dutyshow QPushButton#showctl { background: #F4F6F9; color: #8A6A12; border: 1px solid #C9D2DF; }
QFrame#dutyshow QLabel#showpage { color: #3F4C63; font-size: 12px; font-weight: 700; }
"""


class _ShowFoot(QWidget):
    """نقاط الصفحات وشريط ذهبي يتعبّى حتى القلبة التالية (مرسوم)."""
    def __init__(self, grid):
        super().__init__(); self.grid = grid; self.setFixedHeight(14); self.setMinimumWidth(160)
        self._t = theme.vis_timer(self, 80, self.update)                # 100.37.1: الشريط يتعبّى والودجت ظاهر بس

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); n = min(self.grid.pages(), 12); cur = self.grid.page % max(1, n)
        rtl = self.layoutDirection() == Qt.RightToLeft; x = self.width() if rtl else 0; y = self.height() / 2
        for k in range(n):
            w = 22 if k == cur else 7
            r = QRectF(x - w, y - 3.5, w, 7) if rtl else QRectF(x, y - 3.5, w, 7)
            p.setPen(Qt.NoPen); p.setBrush(QColor("#FFD36B") if k == cur else QColor(255, 255, 255, 46)); p.drawRoundedRect(r, 3.5, 3.5)
            x = x - w - 5 if rtl else x + w + 5
        bx0, bx1 = (0, x - 12) if rtl else (x + 12, self.width())
        if bx1 - bx0 > 30:
            p.setBrush(QColor(255, 255, 255, 20)); p.drawRoundedRect(QRectF(bx0, y - 1.5, bx1 - bx0, 3), 1.5, 1.5)
            fw = (bx1 - bx0) * self.grid.progress(); p.setBrush(QColor("#E9C46A"))
            p.drawRoundedRect(QRectF(bx1 - fw, y - 1.5, fw, 3) if rtl else QRectF(bx0, y - 1.5, fw, 3), 1.5, 1.5)
        p.end()


class DutyShow(QFrame):
    """«المداومون الآن» — اللوحة الكحلية بإطار ذهبي (نفس واجهة DutyCard: fill، set_mode، grid، open_board)."""
    open_board = Signal()
    view_changed = Signal(str)
    emp_clicked = Signal(object)                  # 100.41.0: كبسة على موظف (النافذة الرئيسية تفتح بطاقته أو ملفه حسب الإعداد)
    camera_clicked = Signal(object)               # 100.42.0: زر «مباشر» برأس قسم ← {id, name, now, total}

    def __init__(self):
        super().__init__(); self.setObjectName("dutyshow"); self.setProperty("royal_fixed", True); self.setStyleSheet(SHOW_QSS)
        self.mode = "in"; self.all = []; self.view = "dept"
        from .. import uiprefs
        self.opts = uiprefs.normalize_duty({}); self.dept_sel = None; self.boards = {}; self.flash = {}; self._seen = {}
        self.photo_src = None; self.photos = {}; self._photo_at = 0.0
        v = QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 12); v.setSpacing(10)
        h = QHBoxLayout(); h.setSpacing(10)
        ic = QLabel(); ic.setPixmap(_grad_tile("users", 40, ("#FFE08A", "#B8862B"), NAVY)); h.addWidget(ic)
        tv = QVBoxLayout(); tv.setSpacing(0); t = QLabel(T("المداومون الآن")); t.setObjectName("showtitle")
        s = QLabel(T("المداومون الآن · يتقلّبون تلقائياً")); s.setObjectName("showsub"); tv.addWidget(t); tv.addWidget(s); h.addLayout(tv)
        self.show_sub = s
        lv = QLabel("● " + T("مباشر")); lv.setObjectName("showlive"); h.addWidget(lv)
        s.hide()                                                                # 100.50.1: رأس بسطر واحد (التصميم A المعتمد)
        self._head = h; self._stretch_at = h.count()
        # 100.39.0: «كل الموظفين | حسب الأقسام» — الأقسام هي العرض الافتراضي (بسطر العنوان حتى لا يزيد عرض اللوحة على الشاشات الصغيرة)
        self.views = {}
        sw = QFrame(); sw.setObjectName("viewsw"); sl = QHBoxLayout(sw); sl.setContentsMargins(2, 2, 2, 2); sl.setSpacing(0)
        for key, text in (("all", "كل الموظفين"), ("dept", "حسب الأقسام")):
            b = QPushButton(T(text)); b.setObjectName("viewtab"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_view(k, True)); sl.addWidget(b); self.views[key] = b
        h.addStretch()
        # 100.50.1: «كل الأقسام ▾» — قائمة بكل الأقسام بأعدادها، الكبس على قسم بينزل له باللوحة
        self.b_depts = QPushButton(T("كل الأقسام") + " ▾"); self.b_depts.setObjectName("deptsbtn"); self.b_depts.setCursor(Qt.PointingHandCursor)
        self.b_depts.clicked.connect(self._depts_menu); h.addWidget(self.b_depts)
        h.addWidget(sw)
        v.addLayout(h); h = QHBoxLayout(); h.setSpacing(6)                       # 100.31.3: شريط الحالات بسطر خاص
        self.tabs = {}
        for key, text in (("in", "الموجودون الآن"), ("left", "غادروا"), ("late", "تأخروا"), ("none", "لم يبصموا"), ("leave", "إجازة"),
                          ("done", "أكملوا"), ("over", "إضافي"), ("all", "الكل")):
            b = QPushButton(T(text)); b.setObjectName("dutytab"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_mode(k)); h.addWidget(b); self.tabs[key] = (b, text)
        self.tabs["in"][0].setChecked(True)
        for kk in self.tabs:                                                    # 100.50.1: الحالات بنفس سطر العنوان
            b = self.tabs[kk][0]; self._head.insertWidget(self._stretch_at, b); self._stretch_at += 1
            if kk in ("done", "over"):
                b.hide()                                                        # «أكملوا» و«إضافي» بلوحة الدوام المباشر (السطر الواحد ما بيتّسع)
        from .dutymodes import DeptStrip                                       # 100.41.0: شريط الأقسام (من الإعدادات، مطفي افتراضياً)
        self.strip = DeptStrip(); self.strip.light = True; self.strip.picked.connect(self._pick_dept); self.strip.hide(); v.addWidget(self.strip)
        self.grid = DutyShowGrid(); self.grid.clicked.connect(self._click); v.addWidget(self.grid, 1)
        self.board = DeptBoard(); self.board.clicked.connect(self._click); v.addWidget(self.board, 1)
        self.board.scroll = True; self.board.light = True                       # 100.50.1: كل الأقسام جنب بعض + تمرير، رمادي فضي
        self.cams = {}; self.board.cam_clicked.connect(self.camera_clicked)      # 100.42.0
        self.grid.flash = self.board.flash = self.flash
        self._v = v
        # 100.41.0 فحص الواجهة: سطر الملاحظة تحت اللوحة بحاوية لحاله — بيختفي لما المكان ما بيكفّي (كان ينكتب فوق بطاقات
        # الموظفين مع شريط الأقسام أو بوضع تعديل الشاشة)، والنص الطويل بيتختصر بـ«…» بدل ما يطلع برّا الحافة.
        self.footw = QWidget(); self.footw.setObjectName("showfootw"); f = QHBoxLayout(self.footw); f.setContentsMargins(0, 0, 0, 0); f.setSpacing(10)
        self.pg = ElideLabel(""); self.pg.setObjectName("showpage"); self.pg.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); f.addWidget(self.pg, 1)
        self.foot = _ShowFoot(self.grid); f.addWidget(self.foot, 1)
        self.b_size = QPushButton("▦"); self.b_size.setObjectName("showctl"); self.b_size.setCursor(Qt.PointingHandCursor); self.b_size.setToolTip(T("بطاقات صغيرة / كبيرة"))
        self.b_size.clicked.connect(self._toggle_size); f.addWidget(self.b_size)
        self.b_next, self.b_pause, self.b_prev = (QPushButton(x) for x in ("›", "❚❚", "‹"))
        for b, tip in ((self.b_prev, "السابق"), (self.b_pause, "إيقاف مؤقت"), (self.b_next, "التالي")):   # 100.31.3: «السابق» أولاً فيأتي على اليسار بالإنجليزي وعلى اليمين بالعربي
            b.setObjectName("showctl"); b.setCursor(Qt.PointingHandCursor); b.setToolTip(T(tip)); f.addWidget(b)
        self.b_next.clicked.connect(lambda: self.grid.go(1)); self.b_prev.clicked.connect(lambda: self.grid.go(-1)); self.b_pause.clicked.connect(self._pause)
        v.addWidget(self.footw); self._tight = None
        self.grid.page_changed.connect(self._pg); self.setMinimumHeight(220)
        self.board.summary.connect(lambda t: self.pg.setText(t + " · " + T("كل الأقسام ظاهرة: اضغط اسم القسم في الأعلى للانتقال إليه")) if (self.view == "dept" and self._dmode() == "classic") else None)
        self.set_view("dept")

    # ---------------------------------------------------------- 100.41.0: طرق العرض والخيارات
    def _dmode(self):
        return self.opts.get("mode", "classic")

    def mode_board(self, key=None):
        """لوحة طريقة العرض (تُبنى عند أول استعمال). classic = لوحة الأقسام الأصلية نفسها."""
        key = key or self._dmode()
        if key == "classic":
            return self.board
        b = self.boards.get(key)
        if b is None:
            from . import dutymodes
            b = self.boards[key] = dutymodes.MODES[key](); b.hide(); b.flash = self.flash; b.photos = self.photos; b.light = self.board.light
            b.clicked.connect(self._click); b.summary.connect(lambda t, k=key: self._summary(k, t))
            b.cams = self.cams; b.cam_clicked.connect(self.camera_clicked)
            self._v.insertWidget(self._v.indexOf(self.board) + 1, b, 1); self._opts_to(b)
        return b

    def _summary(self, key, text):
        if self.view == "dept" and self._dmode() == key:
            hint = getattr(self.boards.get(key), "hint", "")
            self.pg.setText(text + ((" · " + T(hint)) if hint else ""))

    def _opts_to(self, b):
        from functools import partial
        from .dutymodes import arrange_groups
        b.opts = self.opts; new = b is not self.board
        dflt = all(self.opts.get(k) == v for k, v in (("depts", []), ("left", "dim"), ("sort", "hours"), ("empty", "grey"), ("order", "total")))
        b.arrange = None if (dflt and not new) else partial(arrange_groups, opts=self.opts, new=new)

    def _depts_menu(self):
        """100.50.1: كل الأقسام بأعدادها — بعرض الأقسام بينزل للقسم، وبعرض «كل الموظفين» بيفلتر عليه."""
        from PySide6.QtWidgets import QMenu
        from .deptduty import group
        m = QMenu(self); m.setLayoutDirection(self.layoutDirection())
        gs = group(self.all); a = m.addAction(T("كل الأقسام") + "  (%d)" % len(gs)); a.triggered.connect(lambda: self._jump(None))
        m.addSeparator()
        for g in gs:
            a = m.addAction("●  %s   ·   %d / %d" % (g["name"], g["now"], g["total"])); a.triggered.connect(lambda _=False, n=g["name"]: self._jump(n))
        m.popup(self.b_depts.mapToGlobal(self.b_depts.rect().bottomLeft()))

    def _jump(self, name):
        if self.view == "dept" and self._dmode() == "classic":
            self.dept_sel = None
            if name is None:
                self.board._off = 0; self.board.update()
            else:
                self.board.scroll_to(name)
            self._apply()
        else:
            self.dept_sel = name; self._apply()

    def set_opts(self, opts):
        """يطبّق خيارات «المداومون الآن» فوراً (من الإعدادات أو من تخطيط المستخدم)."""
        from .. import uiprefs
        self.opts = uiprefs.normalize_duty(opts)
        for b in [self.board] + list(self.boards.values()):
            self._opts_to(b)
        g = self.grid; g.name_fmt = self.opts["name"]; g.hover_pause = self.opts["hover_pause"]; g.blink = self.opts["blink"]
        if not self.opts["strip"] and self.dept_sel is not None:
            self.dept_sel = None
        self.strip.setVisible(bool(self.opts["strip"]))
        from .. import uiprefs as U
        names = dict((k, t) for k, t, _d in U.DUTY_MODES)
        if self._dmode() != "classic":
            self.show_sub.setText(T("المداومون الآن") + " · " + T("طريقة العرض: %s") % T(names[self._dmode()]))
        self._want_photos()
        self.set_view(self.view)

    def set_photo_source(self, fn):
        """fn() ← {id: صورة Base64}، تُقرأ بخيط خلفي لما يختار المستخدم «صورة الموظف»."""
        self.photo_src = fn; self._want_photos()

    def _want_photos(self):
        if self.opts.get("avatar") != "photo" or self.photo_src is None or time.monotonic() - self._photo_at < 600:
            return
        self._photo_at = time.monotonic(); src = self.photo_src

        def work():
            import base64
            from PySide6.QtGui import QImage
            out = {}
            for k, b64 in (src() or {}).items():
                if not b64:
                    continue
                img = QImage()
                if img.loadFromData(base64.b64decode(b64)):
                    out[k] = img.scaled(72, 72, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            return out

        def done(res, err):
            if err or not res:
                return
            from PySide6.QtGui import QPixmap
            self.photos.clear(); self.photos.update({k: QPixmap.fromImage(v) for k, v in res.items()})
            for b in self.boards.values():
                b.update()
        from .pages import run_bg
        run_bg(self, work, done)

    def set_cameras(self, info):
        """100.42.0: {رقم القسم: {"n", "on"}} — فاضي = ما في أزرار كاميرا (المستخدم مش مسموح له أو ما في كاميرات)."""
        self.cams = dict(info or {})
        for b in [self.board] + list(self.boards.values()):
            b.cams = self.cams; b.update()

    def _click(self, item):
        if self.opts.get("click") == "board":
            self.open_board.emit()
        else:
            self.emp_clicked.emit(item)

    def _pick_dept(self, name):
        self.dept_sel = name; self._apply()

    def set_view(self, view, user=False):
        """all = الشبكة المتقلّبة القديمة، dept = أعمدة الأقسام (أو طريقة العرض المختارة من الإعدادات)."""
        self.view = view if view in ("all", "dept") else "dept"; dept = self.view == "dept"
        for k, b in self.views.items():
            b.setChecked(k == self.view)
        cur = self.mode_board() if dept else None
        self.grid.setVisible(not dept)
        for b in [self.board] + list(self.boards.values()):
            b.setVisible(b is cur)
        for w in (self.foot, self.b_size, self.b_next, self.b_pause, self.b_prev):
            w.setVisible(not dept)
        self._fit_foot()
        self._apply()
        if user:
            self.view_changed.emit(self.view)

    def resizeEvent(self, e):
        super().resizeEvent(e); self._fit_head(); self._fit_foot()

    def showEvent(self, e):
        super().showEvent(e); self._fit_head()

    def _fit_head(self):
        """100.50.1: رأس السطر الواحد على الشاشات الأضيق — «إجازة» و«الكل» ثم «غادروا» بيختفوا (موجودين بالأيقونات وبلوحة الدوام)."""
        if getattr(self, "_in_fit", False):
            return
        ww = self.window().width() if self.window() is not None else self.width()
        drop = set()
        if ww < 1700:
            drop |= {"leave", "all"}
        if ww < 1440:
            drop |= {"left", "none"}
        key = (frozenset(drop), self.mode)
        if key == getattr(self, "_head_key", None):
            return
        self._head_key = key; self._in_fit = True
        try:
            for kk, (b, _t) in self.tabs.items():
                if kk not in ("done", "over"):
                    b.setVisible(kk not in drop or kk == self.mode)
            lv = self.findChild(QLabel, "showlive")
            if lv is not None:
                lv.setVisible(ww >= 1440)
        finally:
            self._in_fit = False

    def _fit_foot(self):
        """بعرض الأقسام: لو مجموع الأجزاء (مع سطر الملاحظة) أطول من اللوحة، الملاحظة بتختفي والمسافات بتصغر شوي."""
        v = self._v; dept = self.view == "dept"
        v.setSpacing(10); v.setContentsMargins(18, 14, 18, 12); self.footw.setVisible(True); v.invalidate()
        tight = dept and v.minimumSize().height() > self.height()
        if tight:
            v.setSpacing(6); v.setContentsMargins(18, 10, 18, 8); self.footw.setVisible(False)
        self._tight = tight

    def _toggle_size(self):
        g = self.grid; g.compact = not g.compact; g.page = 0; g.resizeEvent(None) if False else g.resize(g.size() + __import__("PySide6.QtCore", fromlist=["QSize"]).QSize(0, 1)); g.resize(g.size() - __import__("PySide6.QtCore", fromlist=["QSize"]).QSize(0, 1)); g.update()

    def _pause(self):
        self.grid.paused = not self.grid.paused; self.b_pause.setText("▶" if self.grid.paused else "❚❚")
        if not self.grid.paused:
            self.grid.go(0)

    def _pg(self, page, pages):
        if self.view == "dept":
            return
        n = len(self.grid.items); per = self.grid.per()
        self.pg.setText(T("صفحة %d من %d · %d–%d من %d") % (page + 1, pages, page * per + 1 if n else 0, min(n, (page + 1) * per), n))

    def set_mode(self, k):
        self.mode = k
        for kk, (b, _t) in self.tabs.items():
            b.setChecked(kk == k)
        self._apply()

    def fill(self, items):
        self.all = list(items or [])
        from .dutymodes import new_flashes
        self._seen, fresh = new_flashes(self._seen, self.all)
        t = time.monotonic()
        for k in fresh:
            self.flash[k] = t
        for k in [k for k, v in self.flash.items() if t - v > 30]:
            self.flash.pop(k, None)
        self._apply()

    def _apply(self):
        from .. import liveboard as L
        if self.opts.get("strip"):
            from .dutymodes import strip_counts
            self.strip.set_rows(strip_counts(self.all, self.opts), self.dept_sel)
        base = self.all if self.dept_sel is None else [i for i in self.all if (i.get("dept") or T("بلا قسم")) == self.dept_sel]
        ins = [i for i in base if i.get("state") == "in"]
        pick = {"in": ins, "done": [i for i in base if i.get("day_done")], "over": [i for i in base if i.get("month_over")],
                "left": [i for i in base if i.get("state") == "left"], "late": [i for i in base if i.get("late")],
                "none": [i for i in base if i.get("state") == "none"], "leave": [i for i in base if i.get("state") == "leave"]}
        if self.mode == "all":
            shown = L.arrange(base, "all", sort="state")
        else:
            shown = sorted(pick[self.mode], key=lambda i: -L.live_seconds(i))
        cnt = dict((k, len(v)) for k, v in pick.items()); cnt["all"] = len(base)
        for kk, (b, t) in self.tabs.items():
            b.setText("%s  %d" % (T(t), cnt[kk]))
        if self.view == "dept":
            # «الموجودون الآن» بعرض الأقسام يُبقي من غادر باهتاً بجانب زملائه (وقت خروجه الفعلي ظاهر)
            self.mode_board().set_items(base, (ins + pick["left"]) if self.mode == "in" else shown)
        else:
            if self.opts.get("left") == "hide":
                shown = [i for i in shown if i.get("state") != "left"]
            self.grid.page = 0; self.grid.set_items(shown)


# ---------------------------------------------------------------- الجوالات المتصلة (مكان «حضور الأسبوع»)
class _Radar(QWidget):
    """رادار صغير فاتح: الشعار بالوسط، حلقتان (داخل الشركة / من الخارج)، شعاع ذهبي يلف، نقاط بيانات ماشية،
    ودوائر حمراء تنبض لمحاولات الاختراق المحظورة."""
    def __init__(self, logo=None):
        super().__init__(); self.logo = logo; self.data = {"list": [], "attempts": 0}; self.setMinimumHeight(170)
        import time
        self.t0 = time.monotonic(); self.anim = QTimer(self); self.anim.setInterval(50); self.anim.timeout.connect(self.update)

    def showEvent(self, e):
        if getattr(self, "anim", None) is not None:
            self.anim.start()
        super().showEvent(e)

    def hideEvent(self, e):
        if getattr(self, "anim", None) is not None:
            self.anim.stop()
        super().hideEvent(e)

    def paintEvent(self, _):
        import math
        import time
        t = time.monotonic() - self.t0; dark = _dark()
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); W, H = self.width(), self.height(); c = QPointF(W / 2, H / 2)
        rx, ry = min(W * .46, H * .62), H * .46
        gold = QColor(201, 154, 61)
        for k, f in enumerate((.26, .52, .78, 1.0)):
            col = QColor(gold); col.setAlpha(110 if k in (1, 2) else 45); pen = QPen(col, 1)
            if k == 2:
                pen.setStyle(Qt.DashLine)
            p.setPen(pen); p.setBrush(QColor(255, 244, 214, 120) if k == 0 and not dark else Qt.NoBrush); p.drawEllipse(c, rx * f, ry * f)
        a0 = (t * 90) % 360; sw = QPainterPath(c); sw.arcTo(QRectF(c.x() - rx, c.y() - ry, rx * 2, ry * 2), -a0, 38); sw.closeSubpath()
        g = QColor(233, 196, 106, 60); p.setPen(Qt.NoPen); p.setBrush(g); p.drawPath(sw)
        lst = [x for x in self.data.get("list", []) if x.get("active")][:16]
        ins = [x for x in lst if x["inside"]]; outs = [x for x in lst if not x["inside"]]
        pts = []
        for grp, f in ((ins, .52), (outs, .78)):
            n = max(1, len(grp))
            for k, x in enumerate(grp):
                a = 2 * math.pi * k / n + (.4 if f > .6 else 0)
                pts.append((QPointF(c.x() + math.cos(a) * rx * f, c.y() + math.sin(a) * ry * f), x))
        for q, x in pts:
            col = QColor("#3A6EE8" if x["kind"] == "mgr" else ("#22C46E" if x["inside"] else "#E0A12F"))
            lc = QColor(col); lc.setAlpha(80); p.setPen(QPen(lc, 1)); p.drawLine(c, q)
            u = (t * .6 + hash(x["id"]) % 100 / 100.0) % 1.0
            p.setPen(Qt.NoPen); p.setBrush(col); p.drawEllipse(QPointF(c.x() + (q.x() - c.x()) * u, c.y() + (q.y() - c.y()) * u), 2.4, 2.4)
        for q, x in pts:
            col = QColor("#3A6EE8" if x["kind"] == "mgr" else ("#22C46E" if x["inside"] else "#E0A12F"))
            r = QRectF(q.x() - 10, q.y() - 10, 20, 20); p.setPen(QPen(QColor("#FFFFFF"), 2)); p.setBrush(col); p.drawRoundedRect(r, 6, 6)
            ic = design2.pix("phone", 11, "#FFFFFF", 2.4); p.drawPixmap(QRectF(q.x() - 5.5, q.y() - 5.5, 11, 11), ic, QRectF(ic.rect()))
        for k in range(min(3, int(self.data.get("attempts") or 0))):
            a = 3.9 + k * 1.05; q = QPointF(c.x() + math.cos(a) * rx * .97, c.y() + math.sin(a) * ry * .97)
            ph = (t * .5 + k * .33) % 1.0
            p.setPen(Qt.NoPen); p.setBrush(QColor(240, 56, 75, int(150 * (1 - ph)))); p.drawEllipse(q, 7 + 8 * ph, 7 + 8 * ph)
            p.setBrush(QColor("#F0384B")); p.drawEllipse(q, 7, 7); p.setPen(QPen(QColor("#FFFFFF"), 1.6))
            p.drawLine(QPointF(q.x() - 2.6, q.y() - 2.6), QPointF(q.x() + 2.6, q.y() + 2.6)); p.drawLine(QPointF(q.x() + 2.6, q.y() - 2.6), QPointF(q.x() - 2.6, q.y() + 2.6))
        s = 36; core = QRectF(c.x() - s / 2, c.y() - s / 2, s, s)
        p.setPen(QPen(QColor(233, 196, 106, 60), 6)); p.setBrush(QColor("#FFFFFF")); p.drawRoundedRect(core, 11, 11)
        p.setPen(QPen(QColor("#E9C46A"), 2)); p.drawRoundedRect(core, 11, 11)
        if self.logo is not None and not self.logo.isNull():
            p.drawPixmap(core.adjusted(6, 6, -6, -6), self.logo, QRectF(self.logo.rect()))
        if not lst:
            p.setPen(QColor(_muted())); p.setFont(_f(11, False)); p.drawText(QRectF(0, H - 18, W, 16), Qt.AlignCenter, T("لا جوالات مرتبطة بعد"))
        p.end()

class PhonesCard(Card):
    """«الجوالات المتصلة»: رادار + ثلاثة أرقام (داخل الشركة، من الخارج، محظورة). الضغط يفتح لوحة التفاصيل."""
    open_section = Signal(str)

    def __init__(self, logo=None):
        super().__init__("الجوالات المتصلة", "phone"); self.data = {"list": []}
        self.badge = QLabel("0"); self.badge.setStyleSheet("background:#FFF4D6;color:#A8781F;border-radius:8px;padding:1px 9px;font-weight:900")
        self.head.addWidget(self.badge)
        self.radar = _Radar(logo); self.radar.setCursor(Qt.PointingHandCursor); self.body.addWidget(self.radar, 1)
        g = QHBoxLayout(); g.setSpacing(6); self.nums = {}
        for key, text, fg, bg, bgd in (("inside", "داخل الشركة", "#17924F", "#F3FBF6", "#173226"), ("outside", "من الخارج", "#B8862B", "#FFF8E8", "#3A2F14"),
                                       ("attempts", "محظورة", "#D92C40", "#FFF3F4", "#3A1D2A")):
            f = QFrame(); f.setStyleSheet("QFrame{background:%s;border-radius:11px}QLabel{background:transparent}" % (bgd if _dark() else bg))
            fv = QVBoxLayout(f); fv.setContentsMargins(4, 4, 4, 4); fv.setSpacing(0)
            n = QLabel("0"); n.setAlignment(Qt.AlignCenter); n.setStyleSheet("color:%s;font-size:17px;font-weight:900" % fg)
            l = QLabel(T(text)); l.setAlignment(Qt.AlignCenter); l.setStyleSheet("color:%s;font-size:10px;font-weight:800" % ("#C9D1E8" if _dark() else "#5A6688"))
            fv.addWidget(n); fv.addWidget(l); g.addWidget(f, 1); self.nums[key] = n
        self.body.addLayout(g); self.setCursor(Qt.PointingHandCursor)

    def fill(self, data):
        self.data = data or {"list": []}; self.radar.data = self.data; self.radar.update()
        for k, n in self.nums.items():
            n.setText(str(int(self.data.get(k) or 0)))
        self.badge.setText(T("%d الآن") % (int(self.data.get("inside") or 0) + int(self.data.get("outside") or 0)))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            PhonesPopup(self, self.data, self.open_section.emit).popup()
        super().mouseReleaseEvent(e)


class PhonesPopup(QFrame):
    """لوحة صغيرة تطفو بجانب بطاقة الجوالات (بلا فتح صفحة): فلاتر، قائمة الجوالات (المكان، آخر نشاط، الصلاحيات، الحالة)،
    وأزرار ربط جوال موظف/مدير وجدار الحماية."""
    def __init__(self, anchor, data, open_section):
        from PySide6.QtWidgets import QScrollArea
        super().__init__(anchor.window(), Qt.Popup | Qt.FramelessWindowHint); self.anchor, self.data, self.open_section = anchor, data or {}, open_section
        dk = _dark(); self.setObjectName("phonepop"); self.setProperty("royal_fixed", True); self.setAttribute(Qt.WA_DeleteOnClose, True)
        bg, ink, mut, row, bd = (("#16213F", "#F1F5FF", "#9FB0D4", "#1C2A4E", "#33425F") if dk else ("#FFFFFF", "#13234A", "#7A84A3", "#FAF9F5", "#EADCBC"))
        self.setStyleSheet("QFrame#phonepop{background:%s;border:1px solid %s;border-radius:22px}QLabel{background:transparent;color:%s}"
                           "QLabel#pm{color:%s;font-size:11px}QFrame#prow{background:%s;border-radius:12px}"
                           "QPushButton#pbtn{border:none;border-radius:11px;padding:8px 14px;font-weight:900}" % (bg, bd, ink, mut, row))
        self.setFixedWidth(760); v = QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 16); v.setSpacing(10)
        h = QHBoxLayout(); ic = QLabel(); ic.setPixmap(_grad_tile("phone", 40, ("#FFE08A", "#C99A3D"), NAVY)); h.addWidget(ic)
        tv = QVBoxLayout(); tv.setSpacing(0); t = QLabel(T("الجوالات المتصلة")); t.setStyleSheet("font-size:18px;font-weight:900")
        lst = list(self.data.get("list") or []); act = [x for x in lst if x.get("active")]
        s = QLabel(T("%d جوال مرتبط · كل جهاز له جدار حماية خاص") % len(act)); s.setObjectName("pm"); tv.addWidget(t); tv.addWidget(s); h.addLayout(tv); h.addStretch()
        x = QPushButton("✕"); x.setObjectName("pbtn"); x.setStyleSheet("background:%s;color:%s" % (row, ink)); x.clicked.connect(self.close); h.addWidget(x); v.addLayout(h)
        chips = QHBoxLayout(); chips.setSpacing(6)
        for text, n, col in ((T("الكل"), len(act), NAVY), (T("داخل"), int(self.data.get("inside") or 0), "#17924F"), (T("خارج"), int(self.data.get("outside") or 0), "#B8862B"),
                             (T("مدراء"), int(self.data.get("mgr") or 0), "#3A6EE8"), (T("محظور اليوم"), int(self.data.get("attempts") or 0), "#D92C40")):
            c = QLabel("%s  %d" % (text, n)); c.setStyleSheet("background:%s;color:%s;border-radius:10px;padding:4px 11px;font-weight:800;font-size:12px" % (row, col)); chips.addWidget(c)
        chips.addStretch(); v.addLayout(chips)
        box = QWidget(); bv = QVBoxLayout(box); bv.setContentsMargins(0, 0, 0, 0); bv.setSpacing(6)
        for d in lst[:40]:
            f = QFrame(); f.setObjectName("prow"); rh = QHBoxLayout(f); rh.setContentsMargins(10, 6, 10, 6); rh.setSpacing(10)
            av = QLabel("".join(w[:1] for w in str(d.get("name") or "؟").split()[:2])); av.setFixedSize(32, 32); av.setAlignment(Qt.AlignCenter)
            av.setStyleSheet("background:%s;color:%s;border-radius:10px;font-weight:900;font-size:11px" % ("#E7ECFF" if d["kind"] == "mgr" else "#FFF3D4", NAVY))
            nv = QVBoxLayout(); nv.setSpacing(0); nm = QLabel(str(d.get("name") or "")); nm.setStyleSheet("font-weight:900;font-size:13px")
            kd = QLabel(T("مدير") if d["kind"] == "mgr" else T("موظف")); kd.setObjectName("pm"); nv.addWidget(nm); nv.addWidget(kd)
            dev = QLabel(str(d.get("dev") or "—")[:22]); dev.setObjectName("pm"); dev.setFixedWidth(140)
            loc = QLabel(T("داخل · الشبكة") if d["inside"] else T("خارج · مشفّر")); loc.setFixedWidth(108); loc.setAlignment(Qt.AlignCenter)
            loc.setStyleSheet("border-radius:8px;padding:2px 6px;font-size:11px;font-weight:900;background:%s;color:%s" % (("#E3F8EC", "#17924F") if d["inside"] else ("#FFF1D0", "#A8781F")))
            ago = d.get("ago"); seen = QLabel(T("الآن") if ago is not None and ago < 2 else (T("قبل %d د") % ago if ago is not None and ago < 60 else (T("قبل %d س") % (ago // 60) if ago is not None and ago < 1440 else "—")))
            seen.setObjectName("pm"); seen.setFixedWidth(70)
            st = QLabel("● " + (T("مسموح") if d.get("active") else T("موقوف"))); st.setFixedWidth(70)
            st.setStyleSheet("color:%s;font-weight:800;font-size:11px" % ("#22C46E" if d.get("active") else "#9AA3BD"))
            rh.addWidget(av); rh.addLayout(nv, 1); rh.addWidget(dev); rh.addWidget(loc); rh.addWidget(seen); rh.addWidget(st); bv.addWidget(f)
        if not lst:
            e = QLabel(T("لا جوالات مرتبطة بعد: اربط جوال موظف أو مدير من الأزرار بالأسفل.")); e.setObjectName("pm"); e.setAlignment(Qt.AlignCenter); bv.addWidget(e)
        bv.addStretch()
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(box); sc.setStyleSheet("QScrollArea{background:transparent}")
        box.setStyleSheet("background:transparent"); sc.setFixedHeight(min(360, 52 * max(1, min(len(lst), 7)) + 10)); v.addWidget(sc)
        fb = QHBoxLayout(); fb.setSpacing(8)
        for text, key, sty in (("＋ ربط جوال موظف", "emplink", "background:#13234A;color:#FFE08A"), ("＋ ربط جوال مدير", "mgrlink", "background:#FFF4D6;color:#A8781F"),
                               ("جدار الحماية والسجل", "shield", "background:#FFE5E8;color:#D92C40")):
            b = QPushButton(T(text)); b.setObjectName("pbtn"); b.setStyleSheet(sty); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: (self.close(), self.open_section(k))); fb.addWidget(b)
        fb.addStretch(); v.addLayout(fb)

    def popup(self):
        from PySide6.QtWidgets import QApplication
        self.adjustSize(); a = self.anchor; g = a.mapToGlobal(a.rect().topLeft())
        rtl = a.layoutDirection() == Qt.RightToLeft
        x = g.x() - self.width() - 12 if rtl or g.x() > self.width() else g.x() + a.width() + 12
        y = g.y() + a.height() // 2 - self.height() // 2
        scr = QApplication.screenAt(g) or QApplication.primaryScreen()
        if scr is not None:
            ag = scr.availableGeometry(); x = max(ag.left() + 8, min(x, ag.right() - self.width() - 8)); y = max(ag.top() + 8, min(y, ag.bottom() - self.height() - 8))
        self.move(x, y); self.show()


# ---------------------------------------------------------------- الصف السفلي الجديد
class DocsCard(Card):
    open_section = Signal(str)

    def __init__(self):
        super().__init__("وثائق وعقود تنتهي قريباً", "report", "خلال 30 يوماً"); self.list = QVBoxLayout(); self.list.setSpacing(5); self.body.addLayout(self.list); self.body.addStretch()

    def fill(self, docs):
        _clear(self.list)
        for d in (docs or [])[:3]:
            f = QFrame(); f.setObjectName("minirow"); h = QHBoxLayout(f); h.setContentsMargins(9, 5, 9, 5)
            a = ElideLabel("%s · %s" % (T(d["kind"]), d["name"])); a.setObjectName("cardrow")
            col = "#D92C40" if d["days"] <= 7 else ("#C8740D" if d["days"] <= 14 else "#3A6EE8")
            b = QLabel(T("بعد %d يوم") % d["days"] if d["days"] else T("اليوم")); b.setStyleSheet("color:%s;font-weight:900;font-size:11px" % col)
            h.addWidget(a, 1); h.addWidget(b); self.list.addWidget(f)
        if not docs:
            e = ElideLabel(T("لا وثائق تنتهي قريباً")); e.setObjectName("cardempty"); e.setAlignment(Qt.AlignCenter); self.list.addWidget(e)


class OvertimeCard(Card):
    def __init__(self):
        super().__init__("تكلفة الإضافي هذا الشهر", "timer")
        self.big = QLabel("0"); self.big.setObjectName("cardbig"); self.big.setStyleSheet("font-size:30px"); self.body.addWidget(self.big)
        self.sub2 = ElideLabel(""); self.sub2.setObjectName("cardmuted"); self.body.addWidget(self.sub2); self.body.addStretch()

    def fill(self, items):
        over = [i for i in items if i.get("month_over")]
        cost = sum(float(i.get("over_cost") or 0) for i in over); hrs = sum(float(i.get("over_hours") or 0) for i in over)
        self.big.setText(FP.agg(getattr(self, "lv", None), "ot_pay", "{:,.0f}".format(cost), "—"));   # 100.41.0: = «أجر الإضافي» self.big.setStyleSheet("font-size:30px;color:%s" % ("#D92C40" if over else _ink()))
        self.sub2.setText(T("%s ساعة · %d موظف تجاوز الشهر") % (fmt_hm(hrs), len(over)))


class CoverageCard(Card):
    open_section = Signal(str)

    def __init__(self):
        super().__init__("تغطية الأقسام الآن", "building"); self.list = QVBoxLayout(); self.list.setSpacing(6); self.body.addLayout(self.list); self.body.addStretch()
        self.warn = QLabel(""); self.warn.setStyleSheet("color:#D92C40;font-size:11px;font-weight:800"); self.body.addWidget(self.warn)

    def fill(self, items):
        _clear(self.list); deps = {}
        for i in items:
            if i.get("state") in ("off", "leave", "past"):
                continue
            d = deps.setdefault(i.get("dept") or T("بلا قسم"), [0, 0]); d[1] += 1
            if i.get("state") in ("in", "left"):
                d[0] += 1
        rows = sorted(deps.items(), key=lambda kv: kv[1][0] / max(1, kv[1][1]))[:4]; worst = None
        for name, (a, n) in rows:
            pct = a / max(1, n); col = "#22C46E" if pct >= .85 else ("#F5A524" if pct >= .6 else "#F0384B")
            if pct < .6 and worst is None:
                worst = (name, n - a)
            h = QHBoxLayout(); h.setSpacing(8); l = ElideLabel(name); l.setObjectName("cardrow"); l.setFixedWidth(86)
            bar = QFrame(); bar.setFixedHeight(7); bar.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 %s,stop:%.3f %s,stop:%.3f %s,stop:1 %s);border-radius:3px"
                                                                     % (col, pct, col, min(1, pct + .001), "#2A375E" if _dark() else "#EEF0F6", "#2A375E" if _dark() else "#EEF0F6"))
            n_ = QLabel("%d/%d" % (a, n)); n_.setObjectName("cardmuted")
            h.addWidget(l); h.addWidget(bar, 1); h.addWidget(n_); self.list.addLayout(h)
        if not rows:
            e = ElideLabel(T("لا دوام مجدول الآن")); e.setObjectName("cardempty"); e.setAlignment(Qt.AlignCenter); self.list.addWidget(e)
        self.warn.setText((T("نقص في %s: %d مطلوبين") % worst) if worst else "")


# ======================================================================= 100.39.0 — بطاقات المستخدم («صانع البطاقات»)
class VizView(QWidget):
    """يرسم بيانات بطاقة مضافة بأحد عشرة أشكال (رقم، حلقة، شريط، قائمة، أعمدة، أشرطة أفقية، كبسولات، خط، عدّاد، جدول)."""
    def __init__(self):
        super().__init__(); self.viz, self.color, self.data = "number", "#C99A2E", {"value": 0, "total": 0, "rows": [], "alert": False}
        self.setMinimumHeight(60); self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)

    def set(self, viz, color, data):
        self.viz, self.color, self.data = viz, color, data; self.update()

    @staticmethod
    def _num(v):
        return "{:,.1f}".format(v) if isinstance(v, float) and v != int(v) else "{:,}".format(int(v))

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setLayoutDirection(Qt.LayoutDirectionAuto)
        rtl = self.layoutDirection() == Qt.RightToLeft
        d, r = self.data, QRectF(self.rect()).adjusted(2, 2, -2, -2)
        col = QColor("#E5484D") if d.get("alert") else QColor(self.color); ink = QColor(_ink()); mute = QColor("#8A8FA3")
        soft = QColor(255, 255, 255, 26) if _dark() else QColor("#EEF1F6")
        val, tot, rows = d.get("value", 0), d.get("total", 0), list(d.get("rows") or [])
        frac = min(1.0, float(val) / tot) if tot else 0.0
        f = QFont(self.font()); lead, trail = (Qt.AlignRight, Qt.AlignLeft) if rtl else (Qt.AlignLeft, Qt.AlignRight)

        def text(rect, t, size, color, flags, bold=True):
            f.setPixelSize(int(size)); f.setBold(bold); p.setFont(f); p.setPen(color)
            p.drawText(rect, int(flags), p.fontMetrics().elidedText(str(t), Qt.ElideRight, int(rect.width())))

        v = self.viz
        if v in ("list", "table", "pills", "hbars", "cols", "spark") and not rows:
            text(r, T("لا شيء الآن"), 13, mute, Qt.AlignCenter); p.end(); return
        if v == "number":
            text(r.adjusted(0, 0, 0, -18), self._num(val), min(46, r.height() * .62), col, Qt.AlignCenter)
            if tot:
                text(QRectF(r.left(), r.bottom() - 20, r.width(), 18), T("من %d") % tot, 12, mute, Qt.AlignCenter, False)
        elif v in ("ring", "gauge"):
            side = min(r.width(), r.height() * (1.7 if v == "gauge" else 1)) - 10; pw = max(6.0, side * .11)
            if v == "ring":
                box = QRectF(r.center().x() - side / 2, r.center().y() - side / 2, side, side); start, span = 90 * 16, -360 * 16
            else:
                box = QRectF(r.center().x() - side / 2, r.bottom() - side / 2 - 6, side, side); start, span = 180 * 16, -180 * 16
            box = box.adjusted(pw / 2, pw / 2, -pw / 2, -pw / 2)
            p.setPen(QPen(soft, pw, Qt.SolidLine, Qt.RoundCap)); p.drawArc(box, start, span)
            p.setPen(QPen(col, pw, Qt.SolidLine, Qt.RoundCap)); p.drawArc(box, start, int(span * frac))
            tr = box if v == "ring" else QRectF(box.left(), box.top() + box.height() * .18, box.width(), box.height() * .34)
            text(tr, "%d%%" % round(frac * 100) if tot else self._num(val), max(12, side * .2), ink, Qt.AlignCenter)
        elif v == "bar":
            text(QRectF(r.left(), r.top(), r.width(), r.height() - 26), self._num(val) + (" / %d" % tot if tot else ""), min(34, r.height() * .45), col, Qt.AlignCenter)
            b = QRectF(r.left() + 4, r.bottom() - 18, r.width() - 8, 10); p.setPen(Qt.NoPen); p.setBrush(soft); p.drawRoundedRect(b, 5, 5)
            w = b.width() * frac; p.setBrush(col); p.drawRoundedRect(QRectF(b.right() - w if rtl else b.left(), b.top(), w, 10), 5, 5)
        elif v in ("list", "table"):
            rh = 24.0; n = max(1, int(r.height() // rh))
            for k, (name, num) in enumerate(rows[:n]):
                rr = QRectF(r.left(), r.top() + k * rh, r.width(), rh - 3)
                if v == "table" and k % 2 == 0:
                    p.setPen(Qt.NoPen); p.setBrush(soft); p.drawRoundedRect(rr, 6, 6)
                dot = QRectF(rr.right() - 12 if rtl else rr.left() + 6, rr.center().y() - 3, 6, 6); p.setPen(Qt.NoPen); p.setBrush(col); p.drawEllipse(dot)
                show_num = v == "table" or num != 1
                nr = QRectF(rr.left() + 6 if rtl else rr.right() - 60, rr.top(), 54, rr.height())
                tr = rr.adjusted(64 if (rtl and show_num) else 8, 0, -18, 0) if rtl else rr.adjusted(18, 0, -64 if show_num else -8, 0)
                text(tr, name, 12.5, ink, lead | Qt.AlignVCenter)
                if show_num:
                    text(nr, self._num(num), 12.5, col, trail | Qt.AlignVCenter)
            if len(rows) > n:
                text(QRectF(r.left(), r.bottom() - 14, r.width(), 14), "+%d" % (len(rows) - n), 10.5, mute, Qt.AlignCenter)
        elif v == "pills":
            f.setPixelSize(12); f.setBold(True); p.setFont(f); fm = p.fontMetrics(); x, y, hh = 0.0, r.top(), 24.0
            for name, _n in rows:
                w = min(r.width(), fm.horizontalAdvance(name) + 20)
                if x + w > r.width():
                    x, y = 0.0, y + hh + 5
                if y + hh > r.bottom():
                    break
                pr = QRectF(r.right() - x - w if rtl else r.left() + x, y, w, hh)
                bg = QColor(col); bg.setAlpha(34); p.setPen(Qt.NoPen); p.setBrush(bg); p.drawRoundedRect(pr, 12, 12)
                p.setPen(col); p.drawText(pr, Qt.AlignCenter, fm.elidedText(name, Qt.ElideRight, int(w - 12))); x += w + 6
        elif v == "hbars":
            rh = 24.0; n = max(1, int(r.height() // rh)); mx = max([float(x[1]) for x in rows] or [1]) or 1; lw = min(110.0, r.width() * .4)
            for k, (name, num) in enumerate(rows[:n]):
                y = r.top() + k * rh
                text(QRectF(r.right() - lw if rtl else r.left(), y, lw, rh - 3), name, 12, ink, lead | Qt.AlignVCenter)
                bw = (r.width() - lw - 40) * float(num) / mx
                b = QRectF(r.right() - lw - 6 - bw if rtl else r.left() + lw + 6, y + 5, max(3.0, bw), rh - 13); p.setPen(Qt.NoPen); p.setBrush(col); p.drawRoundedRect(b, 5, 5)
                text(QRectF(b.left() - 36 if rtl else b.right() + 4, y, 32, rh - 3), self._num(num), 11.5, mute, lead | Qt.AlignVCenter)
        else:                                                   # cols / spark
            pts = rows[-12:]; mx = max([float(x[1]) for x in pts] or [1]) or 1; n = len(pts); base = r.bottom() - 16; top = r.top() + 16
            step = r.width() / max(1, n); xs = [(r.right() - (k + .5) * step) if rtl else (r.left() + (k + .5) * step) for k in range(n)]
            ys = [base - (base - top) * float(x[1]) / mx for x in pts]
            if v == "cols":
                bw = min(34.0, step * .56); p.setPen(Qt.NoPen)
                for k in range(n):
                    c2 = QColor(col); c2.setAlpha(255 if k == n - 1 else 130); p.setBrush(c2)
                    p.drawRoundedRect(QRectF(xs[k] - bw / 2, ys[k], bw, max(2.0, base - ys[k])), 4, 4)
            else:
                path = QPainterPath(QPointF(xs[0], ys[0]))
                for k in range(1, n):
                    path.lineTo(xs[k], ys[k])
                p.setBrush(Qt.NoBrush); p.setPen(QPen(col, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.drawPath(path)
                p.setPen(Qt.NoPen); p.setBrush(col); p.drawEllipse(QPointF(xs[-1], ys[-1]), 4.5, 4.5)
            for k in range(n):
                text(QRectF(xs[k] - step / 2, base + 1, step, 14), pts[k][0], 9.5, mute, Qt.AlignCenter, False)
                text(QRectF(xs[k] - step / 2, ys[k] - 15, step, 13), self._num(pts[k][1]), 10, ink, Qt.AlignCenter)
        p.end()


class CustomCard(Card):
    """بطاقة أضافها المستخدم: تُحسب من نفس تغذية الرئيسية (بلا استعلام إضافي) وتتحدّث حسب فترتها."""
    def __init__(self, spec):
        from .. import homecustom
        self.spec = homecustom.clean(spec); self._at = 0.0
        super().__init__(self.spec["title"], homecustom.icon(self.spec["source"]))
        self.view = VizView(); self.body.addWidget(self.view, 1); self.setMinimumHeight(120)

    def feed(self, items, feed, force=False):
        import time
        from .. import homecustom
        if not force and self.spec["refresh"] > 1 and time.time() - self._at < self.spec["refresh"] * 60 - 5:   # «كل دقيقة» = مع كل تغذية
            return
        self._at = time.time()
        self.view.set(self.spec["viz"], self.spec["color"], homecustom.compute(self.spec, items, feed))


class SelFrame(QWidget):
    """إطار التحديد الذهبي فوق البطاقة المختارة أثناء «تخصيص الواجهة» (لا يلتقط الفأرة)."""
    def __init__(self, parent):
        super().__init__(parent); self.setAttribute(Qt.WA_TransparentForMouseEvents); self.hide()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setBrush(QColor(243, 217, 139, 30))
        p.setPen(QPen(QColor("#C99A2E"), 3, Qt.DashLine)); p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 20, 20); p.end()


class _AttWeekView(QWidget):
    """100.50.1: حلقة نسبة الحضور اليوم + أعمدة صغيرة لكل يوم من الأسبوع (اليوم بالذهبي)."""
    def __init__(self):
        super().__init__(); self.pct, self.total, self.present, self.week = 0, 0, 0, []; self.setMinimumHeight(70)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); W, H = self.width(), self.height(); rtl = self.layoutDirection() == Qt.RightToLeft
        d = min(H - 6.0, 78.0); rx = W - d - 4 if rtl else 4.0; r = QRectF(rx + 6, (H - d) / 2 + 6, d - 12, d - 12)
        p.setPen(QPen(QColor("#2A375E" if _dark() else "#DCE2EB"), 8)); p.drawEllipse(r)
        p.setPen(QPen(QColor(GOLD), 8, Qt.SolidLine, Qt.RoundCap)); p.drawArc(r, 90 * 16, -int(self.pct * 3.6 * 16))
        p.setPen(QColor(_ink())); p.setFont(_f(15)); p.drawText(QRectF(r.x(), r.y() + r.height() / 2 - 14, r.width(), 20), Qt.AlignCenter, "%d%%" % self.pct)
        p.setPen(QColor(_muted())); p.setFont(_f(8.5, False)); p.drawText(QRectF(r.x(), r.y() + r.height() / 2 + 4, r.width(), 14), Qt.AlignCenter, "%d / %d" % (self.present, self.total))
        wk = list(self.week)[-5:]
        if wk:
            x0 = 4.0 if rtl else d + 14; x1 = (W - d - 14) if rtl else W - 4.0; n = len(wk); gap = 6.0
            bw = max(8.0, (x1 - x0 - gap * (n - 1)) / n); top = max(1, max(v for _d, v in wk)); base = H - 16
            days = (T("اثنين"), T("ثلاثاء"), T("أربعاء"), T("خميس"), T("جمعة"), T("سبت"), T("أحد"))
            for k, (dd, v) in enumerate(wk):
                kk = (n - 1 - k) if rtl else k; x = x0 + kk * (bw + gap); bh = max(4.0, (base - 6) * v / top)
                last = k == n - 1; path = QPainterPath(); path.addRoundedRect(QRectF(x, base - bh, bw, bh), 4, 4)
                p.fillPath(path, QColor(GOLD) if last else QColor("#C9D2DF" if not _dark() else "#334155"))
                try:
                    name = T("اليوم") if last else days[datetime.strptime(dd, "%Y-%m-%d").weekday()]
                except ValueError:
                    name = ""
                f9 = _f(9, last); p.setFont(f9)
                if not last and p.fontMetrics().horizontalAdvance(name) > bw + gap - 2:
                    # 100.52.0: الأعمدة ضيقة — الحرف الأول من اسم اليوم بدل ما تتداخل الأسماء
                    name = name[:1] if name else name
                if last and p.fontMetrics().horizontalAdvance(name) > bw + gap + 10:
                    name = ""
                p.setPen(QColor(_ink() if last else _muted())); p.drawText(QRectF(x - gap / 2, base + 2, bw + gap, 14), Qt.AlignCenter, name)
        p.end()


class AttWeekMini(Card):
    """100.50.1: «نسبة الحضور اليوم والأسبوع» بالصف السفلي (بدل العمود الجانبي)."""
    open_section = Signal(str)

    def __init__(self):
        super().__init__("نسبة الحضور", "chart"); self.title.setStyleSheet("font-size:14px")
        self.view = _AttWeekView(); self.body.addWidget(self.view, 1); self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); self.setMinimumWidth(220)

    def fill(self, items, week):
        items = list(items or []); sched = [i for i in items if i.get("state") not in ("off", "past")]
        present = sum(1 for i in items if i.get("state") in ("in", "left"))
        v = self.view; v.pct = int(round(100.0 * present / len(sched))) if sched else 0; v.present = present; v.total = len(sched); v.week = list(week or []); v.update()


class HolidayMini(MiniCard):
    """100.50.1: «العطل القادمة» — أقرب العطل الرسمية وكم يوم باقي لكل وحدة."""
    def __init__(self):
        super().__init__("العطل القادمة", "cal", "العطل الرسمية القادمة", "#B8901F")
        self.add_btn("التقويم", "rules", False)

    def fill(self, repo):
        from datetime import date as _date
        try:
            rows = [h for h in (repo.holidays() if repo is not None else []) if str(h.get("day") or "")[:10] >= _date.today().isoformat()]
        except Exception:
            rows = []
        out = []
        for h in rows[:6]:
            try:
                n = (datetime.strptime(str(h["day"])[:10], "%Y-%m-%d").date() - _date.today()).days
            except ValueError:
                continue
            out.append(((h.get("name") or T("عطلة")) + "  ·  " + str(h["day"])[5:10], T("اليوم") if n == 0 else (T("بعد %d يوم") % n), "#B8901F"))
        self.num.setText(str(len(rows)))
        self.set_rows(out, "لا عطل قادمة مسجّلة")


class _RailBtn(QPushButton):
    """100.54.0 — زر الشريط الجانبي: أيقونة بيضاء كبيرة فوق مربع ملوّن (لكل زر لونه) والاسم ظاهر دائماً تحتها،
    والزر المفتوح ذهبي، مع شارة حمراء بعدد (أو نقطة حمراء)."""
    H = 64

    def __init__(self, title, icon, color):
        super().__init__(); self.title, self.icon_name, self.color = T(title), icon, color; self.badge = 0; self.dot = False; self.on = False
        self.compact = False                                       # للتوافق: الأسماء ما عادت تنخفي، الشريط بيتمرّر بدلها
        self.setCursor(Qt.PointingHandCursor); self.setFixedSize(96, self.H); self.setToolTip(self.title); self.setObjectName("railbtn")

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(2, 1, -2, -1)
        hov = self.underMouse()
        if self.on or hov:
            path = QPainterPath(); path.addRoundedRect(r, 14, 14)
            p.fillPath(path, QColor("#FDF6E3" if self.on else "#F1F5FB"))
            if self.on:
                p.setPen(QPen(QColor("#E8C86A"), 1)); p.drawPath(path)
        ic = QRectF(r.center().x() - 19, r.y() + 4, 38, 34); ip = QPainterPath(); ip.addRoundedRect(ic, 11, 11)
        g = QLinearGradient(ic.topLeft(), ic.bottomRight())
        if self.on:
            g.setColorAt(0, QColor("#F3D98A")); g.setColorAt(1, QColor("#D9B14F"))
        else:
            c = QColor(self.color); g.setColorAt(0, c.lighter(125)); g.setColorAt(1, c)
        p.fillPath(ip, g)
        pm = design2.pix(self.icon_name, 22, "#3A2A05" if self.on else "#FFFFFF", 2.1)
        p.drawPixmap(QRectF(ic.center().x() - 11, ic.center().y() - 11, 22, 22), pm, QRectF(0, 0, pm.width(), pm.height()))
        f = _f(11.5); f.setBold(True); p.setFont(f); p.setPen(QColor("#8A6A12" if self.on else "#1E293B"))
        p.drawText(QRectF(r.x() - 1, ic.bottom() + 2, r.width() + 2, r.bottom() - ic.bottom() - 2),
                   Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.title)
        if self.badge or self.dot:
            d = 18.0 if self.badge else 10.0; c = QPointF(ic.right() - 1 if self.layoutDirection() == Qt.LeftToRight else ic.left() + 1, ic.top() + 2)
            p.setPen(QPen(QColor("#FFFFFF"), 2)); p.setBrush(QColor("#E5484D")); p.drawEllipse(c, d / 2, d / 2)
            if self.badge:
                p.setPen(QColor("#FFFFFF")); p.setFont(_f(10)); p.drawText(QRectF(c.x() - d / 2, c.y() - d / 2, d, d), Qt.AlignCenter, str(min(99, self.badge)))
        p.end()


class QuickRail(QFrame):
    """100.50.1 — الشريط الجانبي المعتمد: الخيارات الأساسية أيقونة تحت أيقونة على جنب البرنامج.
    100.54.0: أيقونات أكبر وملوّنة والاسم دائماً ظاهر؛ لو الشاشة قصيرة الشريط بيتمرّر بدل ما يخبّي الأسماء."""
    activated = Signal(dict)
    ITEMS = (("report:daily", "طلب تقرير", "report", "#1E40AF"), ("page:employees", "الموظفين", "users", "#2563EB"),
             ("act:new_emp", "موظف جديد", "useradd", "#16A34A"), ("page:liveboard", "الدوام المباشر", "live", "#059669"), ("-", "", "", ""),
             ("page:leaves", "الإجازات", "leave", "#0D9488"), ("act:loan_req", "السلف", "bank", "#CA8A04"), ("page:payroll", "الرواتب", "wallet", "#7C3AED"),
             ("page:attsearch", "تصحيح بصمة", "edit", "#EA580C"), ("-", "", "", ""), ("act:pull", "سحب البصمات", "sync", "#0F172A"),
             ("page:cameras", "الكاميرات", "camera", "#475569"), ("page:reports", "التقارير", "chart", "#DB2777"), ("act:customize", "تخصيص", "settings", "#64748B"))

    def __init__(self, allowed=lambda action: True):
        super().__init__(); self.setObjectName("quickrail"); self.btns = {}
        self.setStyleSheet("QFrame#quickrail{background:#FFFFFF;border:1px solid #DCE3EE;border-radius:22px}"
                           "QFrame#railsep{background:#E2E8F0;border:none}"
                           "QScrollArea#railscroll, QWidget#railbody{background:transparent;border:none}"
                           "QScrollArea#railscroll QScrollBar:vertical{width:4px;background:transparent}"
                           "QScrollArea#railscroll QScrollBar::handle:vertical{background:#CBD5E1;border-radius:2px;min-height:20px}")
        outer = QVBoxLayout(self); outer.setContentsMargins(4, 10, 4, 10); outer.setSpacing(0)
        sc = self.scroll = QScrollArea(); sc.setObjectName("railscroll"); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.setProperty("no_scrollfx", True)
        body = QWidget(); body.setObjectName("railbody"); v = QVBoxLayout(body); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(3)
        for action, title, icon, color in self.ITEMS:
            if action == "-":
                sp = QFrame(); sp.setObjectName("railsep"); sp.setFixedHeight(1); v.addWidget(sp); continue
            if not allowed(action):
                continue
            b = _RailBtn(title, icon, color); b.clicked.connect(lambda _=False, a=action: self.activated.emit({"action": a})); v.addWidget(b, 0, Qt.AlignHCenter)
            self.btns[action] = b
        v.addStretch(); sc.setWidget(body); outer.addWidget(sc)
        self.setFixedWidth(112); self.setMinimumHeight(0)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Ignored)            # ما بيطوّل النافذة: بيتأقلم مع ارتفاع الشاشة

    def fit(self, height):
        """100.54.0: ما في تصغير ولا إخفاء — كل الأزرار ظاهرة بأسمائها، وشريط تمرير رفيع لما ما تكفي الشاشة."""
        for b in self.btns.values():
            b.setVisible(True)

    def set_counts(self, leaves=0, loans=0, dev_off=False):
        for k, n in (("page:leaves", leaves), ("act:loan_req", loans)):
            if k in self.btns:
                self.btns[k].badge = int(n or 0); self.btns[k].update()
        if "act:pull" in self.btns:
            b = self.btns["act:pull"]; b.dot = bool(dev_off); b.setToolTip(b.title + ((" — " + T("في جهاز بصمة غير متصل")) if dev_off else "")); b.update()


class HomeBody2(QWidget):
    """100.31.0 — جسم الرئيسية المعتمد: شريط التنبيهات، المداومون الآن + (نسبة الحضور، حضور الأسبوع)، ثم الصف السفلي.
    100.39.0: الترتيب والمقاسات والإظهار والبطاقات المضافة من تخطيط المستخدم (uiprefs) — يُطبَّق بـ apply_prefs."""
    open_section = Signal(str)
    ROW_MAX = {"strip": 5, "side": 3, "bottom": 6}            # حتى تبقى الرئيسية بلا تمرير

    def __init__(self, logo=None):
        super().__init__(); v = self.v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(14)
        from .homeboard import ShortcutBar                     # 100.41.0: أيقونات الاختصار (مخفية حتى يضيف المستخدم أيقونة)
        self.shortcuts = ShortcutBar(); v.addWidget(self.shortcuts); self.win = None
        self.devices = DevicesCard(); self.strip = AlertStrip(self.devices)
        mid = self.mid = QHBoxLayout(); mid.setSpacing(14)
        self.duty = DutyShow(); mid.addWidget(self.duty, 1)
        col = self.col = QVBoxLayout(); col.setSpacing(14); self.ratio = RatioCard(); self.week = WeekCard(); self.phones = PhonesCard(logo)
        col.addWidget(self.ratio, 0); col.addWidget(self.week, 1)                # 100.31.2: مطابق للصورة المعتمدة (حضور الأسبوع)
        side = self.side = QWidget(); side.setLayout(col); side.setMinimumWidth(320); side.setMaximumWidth(400); mid.addWidget(side, 0)
        v.addLayout(mid, 1)
        # 100.50.1 — التصميم المعتمد: «المداومون الآن» بعرض الشاشة، وتحته صف واحد: نسبة الحضور والأسبوع، الطلبات، الغياب،
        # البصمات الناقصة، العطل القادمة (أجهزة البصمة صارت نقطة على «سحب البصمات» بالشريط الجانبي).
        self.attweek = AttWeekMini(); self.holidays = HolidayMini(); self.holidays.open_section.connect(self.open_section.emit)
        self.strip.layout().insertWidget(0, self.attweek, 1); self.strip.layout().addWidget(self.holidays, 1)
        v.addWidget(self.strip)
        bot = self.bot = QHBoxLayout(); bot.setSpacing(14)
        self.docs = DocsCard(); self.overtime = OvertimeCard(); self.coverage = CoverageCard(); self.quick = QuickCard()
        self.secline = QLabel(""); self.secline.setObjectName("cardmuted"); self.secline.setWordWrap(True); self.quick.body.addWidget(self.secline)
        for w in (self.docs, self.overtime, self.coverage, self.quick):
            bot.addWidget(w, 1)
        v.addLayout(bot)
        # بطاقات قديمة تبقى بلا عرض (تُغذّى للتوافق؛ محتواها صار بالبطاقات الجديدة)
        self.pending, self.security = PendingCard(), SecurityCard()
        for c in (self.strip, self.docs):
            c.open_section.connect(self.open_section.emit)
        self.bottom = [self.docs, self.overtime, self.coverage, self.quick]
        self.cards = {"missing": self.strip.missing, "requests": self.strip.requests, "absent": self.strip.absent, "devices": self.devices,
                      "backup": self.strip.backup, "duty": self.duty, "ratio": self.ratio, "week": self.week,
                      "docs": self.docs, "overtime": self.overtime, "coverage": self.coverage, "quick": self.quick}
        self.custom, self.hidden, self._prefs, self._data, self._avail = {}, set(), None, None, 0
        self._edit_cb = self._swap_cb = self._press = None; self.selected = ""; self.sel = SelFrame(self)
        self.setMinimumHeight(0)

    # ---------------------------------------------------------- تخطيط المستخدم
    def row_max(self, row):
        """أقصى عدد بطاقات ظاهرة بالصف على هذه الشاشة (العمود الجانبي يتّسع لثالثة على الشاشات العالية فقط)."""
        return 2 if row == "side" and self._avail < 1000 else self.ROW_MAX[row]

    def row_of(self, key):
        from .. import uiprefs
        if key in self.custom:
            return self.custom[key].spec.get("row", "bottom")
        return dict((k, r) for k, _t, r, _s in uiprefs.CARDS).get(key, "")

    def apply_prefs(self, p, win=None):
        """يطبّق تخطيطاً: الإظهار، الترتيب، المقاسات (نِسَب العرض)، طريقة عرض المداومين، والبطاقات المضافة."""
        from .. import uiprefs
        self._prefs = p; specs = {c["id"]: c for c in p.get("custom", [])}
        from .. import homecustom
        def same(w, spec):
            if spec.get("wkey"):                                # 100.41.0: أداة من «معرض الأدوات»
                return getattr(w, "spec", {}).get("wkey") == spec["wkey"] and w.spec.get("title") == spec.get("title") and w.spec.get("color") == spec.get("color")
            return isinstance(w, CustomCard) and w.spec == homecustom.clean(spec)
        for cid in [k for k in self.custom if k not in specs or not same(self.custom[k], specs[k])]:
            w = self.custom.pop(cid); self.cards.pop(cid, None); w.setParent(None); w.deleteLater()
        for cid, spec in specs.items():
            if cid not in self.custom:
                if spec.get("wkey"):
                    from .homeboard import GalleryCard
                    w = GalleryCard(spec, self.win); w.approve.connect(lambda rid: getattr(self.win, "approve_ot", lambda r: None)(rid))
                else:
                    w = CustomCard(spec)
                self.custom[cid] = self.cards[cid] = w
                if self._edit_cb:
                    self._watch(w)
                if self._data:
                    w.feed(self._data[1], self._data[0], True)
        vis = {k: bool(c.get("vis", True)) for k, c in p["cards"].items()}; vis.update({cid: bool(c.get("vis", True)) for cid, c in specs.items()}); vis["duty"] = True
        # 100.41.0: «المداومون الآن» يتكبّر/يتصغّر (عرض العمود الجانبي) وينتقل للطرف الآخر — بلا لمس داخله
        side_w = {"XL": (320, 400), "L": (400, 470), "M": (470, 560), "S": (560, 660)}.get(p["cards"].get("duty", {}).get("size", "XL"), (320, 400))
        self.side.setMinimumWidth(side_w[0]); self.side.setMaximumWidth(side_w[1])
        first = self.duty if p.get("duty_side", "end") == "end" else self.side
        if self.mid.itemAt(0) is not None and self.mid.itemAt(0).widget() is not first:
            self.mid.removeWidget(self.duty); self.mid.removeWidget(self.side)
            self.mid.addWidget(first, 1 if first is self.duty else 0); other = self.side if first is self.duty else self.duty
            self.mid.addWidget(other, 1 if other is self.duty else 0)
        size = {k: c.get("size", "M") for k, c in p["cards"].items()}; size.update({cid: c.get("size", "M") for cid, c in specs.items()})
        self.hidden = {k for k, on in vis.items() if not on}
        for row, lay in (("strip", self.strip.layout()), ("side", self.col), ("bottom", self.bot)):
            order = uiprefs.row_order(p, row); shown = 0
            for k in order:
                w = self.cards.get(k)
                if w is None:
                    continue
                lay.removeWidget(w); lay.addWidget(w, uiprefs.STRETCH.get(size.get(k, "M"), 3))
                if k not in self.hidden and not (k == "backup" and (self.width() or self.window().width()) < 1480):   # النسخ الاحتياطي يختفي بالشاشات الأضيق
                    shown += 1
                    if shown > self.row_max(row):
                        self.hidden.add(k)
        self.strip.hidden = self.hidden
        self.bottom = [self.cards[k] for k in uiprefs.row_order(p, "bottom") if k in self.cards]
        gap = {"compact": 8, "normal": 14, "comfort": 20}.get(p.get("density"), 14)
        for lay in (self.v, self.mid, self.col, self.bot):
            lay.setSpacing(gap)
        self.strip.layout().setSpacing(max(8, gap - 2))
        per = float(p.get("duty_period", 6))
        self.duty.board.period = per
        # 100.39.1: الإعداد كان يوصل للوحة الأقسام بس — «كل الموظفين» تضل كل 6 ثواني حتى مع «بدون تقليب»
        g = getattr(self.duty, "grid", None)
        if g is not None:
            g.PERIOD = per if per > 0 else 1e9
        sb = getattr(self.duty, "show_sub", None)
        if sb is not None:
            sb.setText(T("المداومون الآن") + (" · " + T("بدون تقليب") if per <= 0 else ""))
        if self.duty.view != p.get("duty_view", "dept"):
            self.duty.view = p.get("duty_view", "dept")
        self.duty.set_opts(p.get("duty"))                                  # 100.41.0: طريقة العرض وخياراتها (ويطبّق العرض)
        self.fit(self._avail or self.height()); QTimer.singleShot(0, self._place_sel)

    def side_order(self):
        from .. import uiprefs
        return uiprefs.row_order(self._prefs, "side") if self._prefs is not None else ["ratio", "week"]

    def _enforce(self):
        for k in ("missing", "requests", "absent", "devices"):
            self.cards[k].setVisible(True)
        for k in self.hidden:
            w = self.cards.get(k)
            if w is not None:
                w.setVisible(False)
        for k, w in self.custom.items():
            row = self.row_of(k)
            on = k not in self.hidden and (self._avail >= 730 if row == "bottom" else (self._avail >= 430 if row == "strip" else self._avail >= 420))
            w.setVisible(on)
            if on and not w._at and self._data:               # ظهرت لأول مرة (كانت مخفية): تُحسب الآن من آخر تغذية
                w.feed(self._data[1], self._data[0], True)
        # 100.41.0: العمود الجانبي يعرض أول بطاقة/بطاقتين ظاهرتين بترتيب المستخدم (بطاقة واحدة على الشاشات القصيرة)
        side_order = [k for k in self.side_order() if k not in self.hidden and k in self.cards]
        room = 0 if self._avail < 420 else (1 if self._avail < 620 else self.row_max("side"))
        if any(self.row_of(k) == "side" for k in self.custom) or bool(self._prefs and self._prefs.get("order", {}).get("side")):
            for n, k in enumerate(side_order):
                self.cards[k].setVisible(n < room)
        side_keys = [k for k in self.cards if self.row_of(k) == "side"]
        if all(k in self.hidden for k in side_keys):
            self.side.setVisible(False)
        if all(k in self.hidden for k in ("missing", "requests", "absent", "devices", "backup")):
            self.strip.setVisible(False)

    # ---------------------------------------------------------- وضع التعديل المباشر (من لوحة «تخصيص الواجهة»)
    def edit_mode(self, on_select=None, on_swap=None):
        """on_select(key) عند الضغط على بطاقة، on_swap(row, a, b) عند سحب بطاقة وإفلاتها على أخرى بنفس الصف. None = إيقاف."""
        was = self._edit_cb is not None; self._edit_cb, self._swap_cb = on_select, on_swap
        if on_select and not was:
            for w in self.cards.values():
                self._watch(w)
        if not on_select:
            for w in self.cards.values():
                w.removeEventFilter(self)
                for c in w.findChildren(QWidget):
                    c.removeEventFilter(self)
            self.select("")

    def _watch(self, w):
        w.installEventFilter(self)
        for c in w.findChildren(QWidget):
            c.installEventFilter(self)

    def _key_at(self, gpos):
        for k, w in self.cards.items():
            if w.isVisible() and QRect(w.mapToGlobal(QPoint(0, 0)), w.size()).contains(gpos):
                return k
        return ""

    def eventFilter(self, obj, e):
        if self._edit_cb is None:
            return False
        t = e.type()
        if t == QEvent.MouseButtonPress:
            k = self._key_at(e.globalPosition().toPoint()); self._press = k
            if k:
                self._edit_cb(k)
            return True
        if t == QEvent.MouseButtonRelease:
            k = self._key_at(e.globalPosition().toPoint()); a, self._press = self._press, None
            if a and k and k != a and self.row_of(a) == self.row_of(k) and self._swap_cb:
                self._swap_cb(self.row_of(a), a, k)
            return True
        return t in (QEvent.MouseButtonDblClick, QEvent.MouseMove) and bool(self._press or t == QEvent.MouseButtonDblClick)

    def select(self, key):
        self.selected = key if key in self.cards else ""; self._place_sel()

    def _place_sel(self):
        w = self.cards.get(self.selected)
        if w is None or not w.isVisible():
            return self.sel.hide()
        self.sel.setGeometry(QRect(w.mapTo(self, QPoint(0, 0)), w.size()).adjusted(-4, -4, 4, 4)); self.sel.show(); self.sel.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e); self._place_sel()

    def fit(self, avail):
        """100.31.0 — الرئيسية على مقاس الشاشة دائماً بلا تمرير: الشاشات القصيرة تُخفي ما يمكن الوصول له من مكان آخر
        (الصف السفلي ثم نسبة الحضور) وتصغّر أسطر بطاقات التنبيه، والمداومون الآن يأخذون الباقي بعدد صفوف مناسب."""
        sc = self.shortcuts                                    # 100.41.0: صف الأيقونات (إن وُجد) ياخذ من مساحة «المداومون الآن» فقط
        bar = (sc.height() + self.v.spacing()) if sc.isVisibleTo(self) else 0
        squeeze = bool(bar) and 430 <= int(avail) and int(avail) - bar < 430   # شاشة قصيرة: بطاقات التنبيه بلا أسطر (يبقى الرقم والأزرار)
        avail = int(avail) - bar if not squeeze else 430
        self._avail = avail
        rows = 0 if squeeze else (3 if avail >= 900 else (2 if avail >= 760 else 1))
        for c in (self.strip.missing, self.strip.requests, self.strip.absent, self.strip.backup):
            c.max_rows = rows; c.subline.setVisible(avail >= 760); c.setMinimumHeight(120 if avail >= 760 else (96 if rows else 80))
        self.devices.max_rows = rows; self.devices.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); self.devices.setMinimumWidth(150)
        if getattr(self, "_last_fit", None) != rows:
            self._last_fit = rows; self.strip.refill()
        for w in self.bottom:                                          # 100.31.2: يظهر على 1920×1080 بارتفاع محدود (كان يُقصّ أو يختفي)
            w.setVisible(avail >= 730); w.setMaximumHeight(16777215 if avail >= 1000 else 205)
        self.week.setVisible(avail >= 620)
        self.side.setVisible(avail >= 420)
        self.secline.setVisible(avail >= 1000)
        self.ratio.setVisible(avail >= 420)
        self.strip.setVisible(avail >= 430)
        big = avail >= 1000
        for b in self.quick.btns.values():
            b.setMinimumHeight(88 if big else 58); b.layout().setContentsMargins(6, 10 if big else 4, 6, 8 if big else 4); b.layout().setSpacing(6 if big else 2)
        for il in getattr(self.quick, "icons", []):
            il.setPixmap(_grad_tile(il._spec[0], 44 if big else 28, il._spec[1], il._spec[2]))
        self._enforce(); self._v5(avail)

    V5_ORDER = ("attweek", "requests", "absent", "missing", "holidays")

    def _v5(self, avail):
        """100.50.1: يثبّت التصميم المعتمد فوق أي تخطيط قديم: بلا عمود جانبي وبلا الصف السفلي القديم، والصف التحتاني
        خمس بطاقات بسطر واحد تحت «المداومون الآن»."""
        self.side.setVisible(False)
        customs = {id(w): cid for cid, w in self.custom.items()}
        for w in list(self.bottom) + [self.devices, self.strip.backup]:
            # بطاقات المستخدم المخصّصة تبقى ظاهرة بالصف التحتاني (إلا إذا أخفاها هو)
            keep = id(w) in customs and customs[id(w)] not in self.hidden
            w.setVisible(keep)
        lay = self.strip.layout(); ws = {"attweek": self.attweek, "requests": self.strip.requests, "absent": self.strip.absent,
                                         "missing": self.strip.missing, "holidays": self.holidays}
        for k in self.V5_ORDER:
            lay.removeWidget(ws[k]); lay.addWidget(ws[k], 1)
            ws[k].setVisible(k not in self.hidden or k in ("attweek", "holidays"))
        for c in (self.strip.missing, self.strip.requests, self.strip.absent, self.holidays):
            c.max_rows = 1 if avail < 1000 else 2; c.subline.setVisible(False); c.setMinimumHeight(118); c.setMaximumHeight(150 if avail < 1000 else 170)
        self.attweek.setMinimumHeight(118); self.attweek.setMaximumHeight(150 if avail < 1000 else 170)
        self.strip.setVisible(avail >= 430)

    def fill_all(self, feed, items, pending, can=lambda k: True, health=()):
        items = list(items or []); self._data = (feed, items)
        for w in self.custom.values():
            if w.isVisible():                                # البطاقة المخفية لا تُحسب أبداً
                w.feed(items, feed)
        from .. import homeboards
        self.shortcuts.set_counts(homeboards.badge_counts(feed, items))
        self.duty.fill(items); self.ratio.fill(items); self.week.fill(feed.get("week")); self.pending.fill(pending, can)
        self.attweek.fill(items, feed.get("week")); self.holidays.fill(getattr(self.win, "repo", None))
        self.security.fill(feed.get("security")); self.security.set_health(list(health or []))
        self.devices.fill(feed.get("devices")); self.strip.fill(items, pending, feed.get("backup") or [], can)
        self.phones.fill(feed.get("phones")); self.docs.fill(feed.get("docs")); self.overtime.lv = FP.of(getattr(self.win, "repo", None)); self.overtime.fill(items); self.coverage.fill(items)
        ok = not health
        self.secline.setText((T("النظام محمي · قاعدة مشفّرة · حظر تلقائي")) if ok else (T(list(health)[0])[:70]))
        self.secline.setStyleSheet("color:%s;font-size:11px;font-weight:800" % ("#16A34A" if ok else "#D97706"))
