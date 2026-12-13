"""100.29.0 — جسم الشاشة الرئيسية مطابقاً للتصميم المعتمد (الصورة رقم 1):
• «المناوبون الآن»: بطاقات الموظفين بعدّاد حي لساعات اليوم (يمشي كل ثانية) وإجمالي الشهر وشريط تقدّم وحالة ملوّنة.
• «نسبة الحضور اليوم» بحلقة ذهبية ومفتاح الحالات، و«حضور الأسبوع» بخط منحنٍ مع متوسط.
• صف سفلي: بانتظار قرارك، إجراءات سريعة (أيقونات)، الأمان والشبكة، أجهزة البصمة مع عدّاد «السحب التالي» وزر «سحب الآن».
البيانات من liveboard.snapshot و homefeed.collect (خيط خلفي)؛ هنا عرض فقط، وكل نص عبر T() للغتين، وألوان الوضع الليلي."""

from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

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
        self.title = QLabel(T(title)); self.title.setObjectName("cardtitle"); h.addWidget(self.title)
        self.sub = QLabel(T(sub) if sub else ""); self.sub.setObjectName("cardmuted"); h.addWidget(self.sub); h.addStretch()
        self.head = h; v.addLayout(h)
        self.body = QVBoxLayout(); self.body.setSpacing(6); v.addLayout(self.body, 1)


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
        super().__init__(); self.pct, self.total = 0, 0; self.setFixedSize(150, 150)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(10, 10, -10, -10)
        p.setPen(QPen(QColor("#2A375E" if _dark() else "#E8EAF2"), 13)); p.drawEllipse(r)
        p.setPen(QPen(QColor(GOLD), 13, Qt.SolidLine, Qt.RoundCap)); p.drawArc(r, 90 * 16, -int(self.pct * 3.6 * 16))
        p.setPen(QColor(_ink())); p.setFont(_f(32)); p.drawText(QRectF(r.x(), r.y() + 26, r.width(), 44), Qt.AlignCenter, "%d%%" % self.pct)
        p.setPen(QColor(_muted())); p.setFont(_f(11, False)); p.drawText(QRectF(r.x(), r.y() + 70, r.width(), 18), Qt.AlignCenter, T("من %d موظف") % self.total)
        p.end()


class RatioCard(Card):
    LEG = (("present", "حاضر", "#22C55E"), ("late", "متأخر", "#F59E0B"), ("absent", "غائب", "#EF4444"), ("leave", "إجازة/استئذان", "#A78BFA"), ("left", "غادر", "#38BDF8"))

    def __init__(self):
        super().__init__("نسبة الحضور اليوم", "chart")
        h = QHBoxLayout(); h.setSpacing(10); self.body.addLayout(h, 1)
        lv = QVBoxLayout(); lv.setSpacing(4); self.vals = {}
        for k, t, c in self.LEG:
            row = QHBoxLayout(); dot = QLabel(); dot.setFixedSize(10, 10); dot.setStyleSheet("background:%s;border-radius:3px" % c)
            lb = QLabel(T(t)); lb.setObjectName("cardrow"); n = QLabel("0"); n.setObjectName("cardnum")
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
        p.setFont(_f(9.5, False))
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
        self.sub.setText(T("متوسط %d موظف") % avg)


# ---------------------------------------------------------------- الصف السفلي
class PendingCard(Card):
    open_section = Signal(str)
    TINT = {"leave": "#0F766E", "report": "#7C3AED", "wallet": "#B8901F", "money": "#16A34A", "alert": "#DC2626", "timer": "#DC2626"}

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
            e = QLabel(T("لا شيء بانتظارك الآن ✓")); e.setObjectName("cardempty"); e.setAlignment(Qt.AlignCenter); self.body.addWidget(e)
        self.body.addStretch()


class QuickCard(Card):
    action = Signal(str)
    ITEMS = (("new_emp", "موظف جديد", "useradd", ("#0B1430", "#1B2A5E"), "#F3D98B"), ("payroll", "مسير الرواتب", "wallet", ("#E6C35C", "#B8901F"), "#FFFFFF"),
             ("pdf", "تقرير اليوم", "report", ("#14B8A6", "#0F766E"), "#FFFFFF"), ("phone", "ربط جوال", "phone", ("#8B5CF6", "#6D28D9"), "#FFFFFF"))

    def __init__(self):
        super().__init__("إجراءات سريعة", "grid")
        g = QGridLayout(); g.setSpacing(10); self.body.addLayout(g, 1); self.btns = {}
        for k, (key, text, ic, grad, fg) in enumerate(self.ITEMS):
            b = QPushButton(); b.setObjectName("quicktile"); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(88)
            v = QVBoxLayout(b); v.setContentsMargins(6, 10, 6, 8); v.setSpacing(6)
            il = QLabel(); il.setPixmap(_grad_tile(ic, 44, grad, fg)); il.setAlignment(Qt.AlignCenter)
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
            t = QLabel(T(text)); t.setObjectName("cardrow"); n = QLabel("0"); n.setObjectName("secnum")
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
        self.next_lbl = QLabel(T("السحب التالي بعد")); self.next_lbl.setObjectName("pulltext")
        self.count = QLabel("--:--"); self.count.setObjectName("pullcount")
        self.btn = QPushButton(T("سحب الآن")); self.btn.setObjectName("pullbtn"); self.btn.setCursor(Qt.PointingHandCursor); self.btn.clicked.connect(self.pull_now.emit)
        h.addWidget(ic); h.addWidget(self.next_lbl); h.addWidget(self.count); h.addStretch(); h.addWidget(self.btn)
        self.body.addWidget(self.bar)
        self.next_at = None; self.tick = QTimer(self); self.tick.setInterval(1000); self.tick.timeout.connect(self._count)

    def showEvent(self, e):
        self.tick.start(); self._count(); super().showEvent(e)

    def hideEvent(self, e):
        self.tick.stop(); super().hideEvent(e)

    def busy(self, on):
        self.btn.setEnabled(not on); self.btn.setText(T("جارِ السحب…") if on else T("سحب الآن"))

    def _count(self):
        if not self.next_at:
            self.count.setText("—"); return
        left = (self.next_at - datetime.now()).total_seconds()
        self.count.setText(T("الآن") if left <= 0 else ("%02d:%02d" % (left // 60, left % 60) if left < 3600 else "%d:%02d:%02d" % (left // 3600, left % 3600 // 60, left % 60)))

    def fill(self, data):
        data = data or {}; _clear(self.list)
        iv = int(data.get("interval") or 0)
        self.sub.setText((T("سحب تلقائي كل %d دقيقة") % iv) if iv else T("السحب التلقائي متوقف"))
        devs = data.get("devices") or []
        for d in devs[:5]:
            b = QPushButton(); b.setObjectName("devrow"); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda: self.open_section.emit("devices"))
            h = QHBoxLayout(b); h.setContentsMargins(4, 4, 4, 4); h.setSpacing(10)
            ic = QLabel(); ic.setPixmap(_grad_tile("finger", 34, ("#0B1430", "#1B2A5E"), "#F3D98B"))
            tv = QVBoxLayout(); tv.setSpacing(0)
            nm = QLabel(d["name"]); nm.setObjectName("devname"); ip = QLabel(d["ip"]); ip.setObjectName("cardmuted"); ip.setLayoutDirection(Qt.LeftToRight)
            tv.addWidget(nm); tv.addWidget(ip)
            st = QLabel("● " + (T("متصل") if d["online"] else T("غير متصل"))); st.setStyleSheet("color:%s;font-size:11px;font-weight:700" % ("#16A34A" if d["online"] else "#DC2626"))
            n = QLabel(str(d["today"]) if d["online"] or d["today"] else "—"); n.setObjectName("devnum")
            for w in (ic, nm, ip, st, n):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
            h.addWidget(ic); h.addLayout(tv, 1); h.addWidget(st); h.addWidget(n); self.list.addWidget(b)
        if not devs:
            e = QLabel(T("لا توجد أجهزة بصمة بعد")); e.setObjectName("cardempty"); e.setAlignment(Qt.AlignCenter); self.list.addWidget(e)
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
