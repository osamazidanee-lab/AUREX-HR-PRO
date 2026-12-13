"""لوحة الدوام المباشرة (100.16.0) — الواجهة.

البطاقات تُرسم يدوياً (QPainter) داخل عنصر واحد وتُرسم فقط البطاقات الظاهرة، فتبقى اللوحة سريعة حتى مع مئات الموظفين،
والعدّاد يمشي كل ثانية من الذاكرة بلا إعادة قراءة القاعدة (القاعدة تُقرأ بالخلفية كل دقيقة)."""
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import liveboard as L
from ..i18n import T
from . import fonts, pages, theme
from .pages import Page, run_bg

GREEN, GOLD, AMBER, ORANGE, RED, BLUE, GREY, NAVY = "#10B981", "#C9973A", "#F59E0B", "#EA580C", "#E11D48", "#3B82F6", "#94A3B8", "#0B1430"
AVATARS = ("#2563EB", "#7C3AED", "#0D9488", "#DB2777", "#EA580C", "#0891B2")
CARD_H, GAP, MIN_W, HEAD_H = 232, 12, 226, 40
SMALL = 0.88          # 100.17.1: بطاقات أصغر — خمس بطاقات بالصف على شاشة لابتوب عادية
# 100.27.0: ثلاثة أحجام للبطاقات. «صغيرة» بطاقة مختصرة: الاسم كبيراً ووقت الدخول والعدّاد واضحين — عدد أكبر بالشاشة.
SIZES = {"compact": (100, 208, 1.0), "normal": (CARD_H * SMALL, MIN_W, SMALL), "large": (CARD_H * 1.12, MIN_W * 1.3, 1.12)}
ORDER = ("compact", "normal", "large")


def _dark():
    return bool(getattr(theme, "DARK", False))


def accent(i):
    """لون البطاقة حسب أهم حالة فيها."""
    if i["month_over"]:
        return RED
    if i["forgot"]:
        return ORANGE
    if i["state"] == "in":
        return AMBER if i["day_done"] else (ORANGE if i["month_warn"] else GREEN)
    return {"left": GREY, "none": RED, "leave": BLUE}.get(i["state"], GREY)


def badges(i, cur="₪"):
    """[(النص، لون الخلفية، لون النص)] — الأهم أولاً، اثنتان كحد أقصى."""
    out = []
    if i["month_over"]:
        out.append((T("تجاوز ساعات الشهر"), RED, "#FFFFFF"))
    if i["forgot"]:
        out.append((T("ما بصم خروج؟"), ORANGE, "#FFFFFF"))
    if i["day_done"] and i["state"] == "in":
        out.append((T("أكمل ساعات اليوم"), AMBER, "#FFFFFF"))
    if i["month_warn"]:
        out.append((T("اقترب من حد الشهر"), "#FFEDD5", "#C2410C"))
    if i["state"] == "left":
        out.append((T("غادر") + " " + (i["last"].strftime("%H:%M") if i["last"] else ""), "#E2E8F0", "#475569"))
    elif i["state"] == "none":
        out.append((T("لم يبصم"), "#FFE4E6", "#BE123C"))
    elif i["state"] == "leave":
        out.append((T("إجازة"), "#DBEAFE", "#1D4ED8"))
    elif i["state"] == "off":
        out.append((T("عطلة / راحة"), "#E2E8F0", "#475569"))
    elif i["state"] == "in":
        out.append(((T("تأخر") + " %d " % i["late"] + T("د")) if i["late"] else T("على الوقت"), "#FEF3C7" if i["late"] else "#D1FAE5", "#B45309" if i["late"] else "#047857"))
    if i["under"]:
        out.append((T("ناقص") + " %g " % i["under"] + T("س"), "#F1F5F9", "#334155"))
    return out[:2]


class LiveGrid(QWidget):
    """شبكة البطاقات المرسومة. items: مخرجات liveboard.arrange؛ group=True يضيف رأس لكل قسم."""
    clicked = Signal(dict)

    def __init__(self, big=False, size=None):
        super().__init__(); self.items, self.rects, self.heads, self.group, self.big = [], [], [], False, big
        self.size = size if size in SIZES else ("large" if big else "normal")
        self.fk = 1.0                                            # تكبير خط البطاقة المختصرة (من إعداد حجم الخط)
        self.blink = False; self.cur = "₪"; self.setMouseTracking(True)
        self._t = QTimer(self); self._t.timeout.connect(self._tick); self._t.start(1000)     # 100.20.0: مرة بالثانية (العدّاد بالثواني) بدل مرتين

    def _tick(self):
        self.blink = not self.blink
        if self.isVisible():
            self.update()

    def set_size(self, size):
        if size in SIZES and size != self.size:
            self.size = size; self.relayout(); self.update()

    def set_items(self, items, group=False):
        self.items, self.group = list(items), group; self.relayout(); self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e); self.relayout()

    def relayout(self):
        ch, mw, _k = SIZES[self.size]
        if self.size == "compact":
            ch *= max(1.0, min(1.3, self.fk)); mw *= max(1.0, min(1.3, self.fk))
        W = max(mw + 2 * GAP, self.width())
        cols = max(1, int((W - GAP) // (mw + GAP))); cw = (W - GAP * (cols + 1)) / cols
        self.rects, self.heads = [], []
        self._hstat = {}                                         # إحصاء كل قسم يُحسب مرة هنا لا مع كل رسم (أسرع مع آلاف الموظفين)
        if self.group:
            for i in self.items:
                a = self._hstat.setdefault(i["dept"], [0, 0, 0.0]); a[1] += 1
                if i["state"] == "in":
                    a[0] += 1
        y = GAP; col = 0; last = object()
        for it in self.items:
            if self.group and it["dept"] != last:
                if col:
                    y += ch + GAP; col = 0
                last = it["dept"]; self.heads.append((QRectF(GAP, y, W - 2 * GAP, HEAD_H), last)); y += HEAD_H + 8
            x = W - GAP - cw - col * (cw + GAP)                      # من اليمين لليسار
            self.rects.append(QRectF(x, y, cw, ch)); col += 1
            if col >= cols:
                col = 0; y += ch + GAP
        if col:
            y += ch + GAP
        self.setMinimumHeight(int(y + GAP))

    def _at(self, pos):
        for r, it in zip(self.rects, self.items):
            if r.contains(pos):
                return it
        return None

    def mouseMoveEvent(self, e):
        self.setCursor(Qt.PointingHandCursor if self._at(e.position()) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, e):
        it = self._at(e.position())
        if it and e.button() == Qt.LeftButton:
            self.clicked.emit(it)

    # ------------------------------------------------------------ الرسم
    def paintEvent(self, ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        vis = QRectF(ev.rect()); now = datetime.now(); fam = fonts.family(); dark = _dark()
        if self.group:
            for r, name in self.heads:
                if r.intersects(vis):
                    self._head(p, r, name, fam, dark)
        for r, it in zip(self.rects, self.items):
            if r.intersects(vis):
                self._card(p, r, it, now, fam, dark)
        p.end()

    def _font(self, p, fam, px, bold=True):
        f = QFont(fam); f.setPixelSize(int(px)); f.setBold(bold); p.setFont(f); return f

    def _head(self, p, r, name, fam, dark):
        n_in, n_all, _ = getattr(self, "_hstat", {}).get(name, (0, 0, 0))
        path = QPainterPath(); path.addRoundedRect(r, 12, 12); p.fillPath(path, QColor("#1E293B" if dark else "#0F172A"))
        self._font(p, fam, 15); p.setPen(QColor("#F3DFA6")); p.drawText(r.adjusted(16, 0, -16, 0), Qt.AlignVCenter | Qt.AlignRight, name)
        self._font(p, fam, 12.5, False); p.setPen(QColor("#DBE4F5"))
        p.drawText(r.adjusted(16, 0, -16, 0), Qt.AlignVCenter | Qt.AlignLeft, "%s %d / %d" % (T("مداوم الآن"), n_in, n_all))

    def _mini(self, p, r, i, now, fam, dark):
        """البطاقة المختصرة (100.27.0): صورة صغيرة + الاسم بخط كبير + «دخل 07:42» بلون واضح + العدّاد + شارة الحالة."""
        k = max(1.0, min(1.3, self.fk)); acc = QColor(accent(i)); on = i["state"] == "in"
        bg = QColor("#111827" if dark else "#FFFFFF") if (on or i["month_over"]) else QColor("#0B1220" if dark else "#F8FAFC")
        ink, sub = QColor("#F1F5F9" if dark else NAVY), QColor("#94A3B8" if dark else "#64748B")
        path = QPainterPath(); path.addRoundedRect(r, 14, 14)
        if i["month_over"] or i["forgot"]:
            glow = QColor(acc); glow.setAlpha(90 if (not i["month_over"] or self.blink) else 40); pen = QPen(glow); pen.setWidthF(4); p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawPath(path)
        p.fillPath(path, bg)
        pen = QPen(QColor("#334155" if dark else "#E2E8F0")); pen.setWidthF(1); p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawPath(path)
        p.save(); p.setClipPath(path); p.fillRect(QRectF(r.right() - 5, r.y(), 5, r.height()), acc); p.restore()
        pad = 12; R = r.right() - pad - 4; Lx = r.left() + pad
        ar = 17 * k; c = QPointF(R - ar, r.top() + 12 + ar)
        av = QColor(AVATARS[i["id"] % len(AVATARS)])
        if not on:
            av.setAlpha(170)
        p.setPen(Qt.NoPen); p.setBrush(av); p.drawEllipse(c, ar, ar)
        parts = [w for w in i["name"].split() if w]
        ini = (parts[0][:1] + ("‌" + parts[1][:1] if len(parts) > 1 else "")) if parts else "؟"
        self._font(p, fam, 12 * k); p.setPen(QColor("#FFFFFF")); p.drawText(QRectF(c.x() - ar, c.y() - ar, 2 * ar, 2 * ar), Qt.AlignCenter, ini)
        p.setPen(QPen(bg, 2)); p.setBrush(acc); p.drawEllipse(QPointF(c.x() - ar + 4, c.y() + ar - 4), 5, 5)
        nx2 = c.x() - ar - 8; w = nx2 - Lx
        for px in (15.5 * k, 14.5 * k, 13.5 * k, 12.5):          # الاسم كاملاً: نصغّر الخط قليلاً قبل أي قصّ
            f = self._font(p, fam, px)
            if QFontMetricsF(f).horizontalAdvance(i["name"]) <= w:
                break
        p.setPen(ink)
        p.drawText(QRectF(Lx, r.top() + 8, w, 24 * k), Qt.AlignRight | Qt.AlignVCenter, QFontMetricsF(f).elidedText(i["name"], Qt.ElideRight, max(30, w)))
        f = self._font(p, fam, 11 * k, False); p.setPen(sub)
        p.drawText(QRectF(Lx, r.top() + 8 + 24 * k, w, 17 * k), Qt.AlignRight | Qt.AlignVCenter, QFontMetricsF(f).elidedText(i["dept"], Qt.ElideLeft, max(30, w)))
        # سطر الدخول: «دخل 07:42» بخط عريض ملوّن — أهم معلومة بعد الاسم
        y2 = r.top() + 12 + 2 * ar + 6
        if i["first"]:
            t_in = i["first"].strftime("%H:%M")
            self._font(p, fam, 12 * k, False); p.setPen(sub); lab = T("دخل")
            lw = QFontMetricsF(p.font()).horizontalAdvance(lab + " ")
            p.drawText(QRectF(R - lw, y2, lw, 26 * k), Qt.AlignRight | Qt.AlignVCenter, lab)
            self._font(p, fam, 19 * k); p.setPen(QColor(GREEN if (on and not i["late"]) else (AMBER if i["late"] else sub)))
            p.setLayoutDirection(Qt.LeftToRight); p.drawText(QRectF(R - lw - 90 * k, y2, 90 * k, 26 * k), Qt.AlignRight | Qt.AlignVCenter, t_in); p.setLayoutDirection(Qt.LayoutDirectionAuto)
        else:
            bl = badges(i, self.cur)
            if bl:
                text, bgc, fg = bl[0]; f = self._font(p, fam, 11 * k); bw = QFontMetricsF(f).horizontalAdvance(text) + 16
                br = QRectF(R - bw, y2 + 3, bw, 20 * k); bp = QPainterPath(); bp.addRoundedRect(br, 10, 10); p.fillPath(bp, QColor(bgc)); p.setPen(QColor(fg)); p.drawText(br, Qt.AlignCenter, text)
        # العدّاد يساراً
        sec = L.live_seconds(i, now) if on else i["today_sec"]
        clock = L.fmt_hms(sec, on) if i["state"] in ("in", "left") else "--:--"
        self._font(p, fam, 17 * k); p.setPen(ink if on else sub)
        p.setLayoutDirection(Qt.LeftToRight); p.drawText(QRectF(Lx, y2, (R - Lx) * 0.5, 26 * k), Qt.AlignLeft | Qt.AlignVCenter, clock); p.setLayoutDirection(Qt.LayoutDirectionAuto)
        # شريط تقدّم اليوم بأسفل البطاقة
        pct = min(1.0, sec / (i["day_req"] * 3600.0)) if i["day_req"] else 0.0
        bar = QRectF(Lx, r.bottom() - 11, R - Lx, 5); bp = QPainterPath(); bp.addRoundedRect(bar, 2.5, 2.5); p.fillPath(bp, QColor("#1F2937" if dark else "#E2E8F0"))
        if pct > 0:
            fr = QRectF(bar.right() - bar.width() * pct, bar.y(), bar.width() * pct, 5); fp = QPainterPath(); fp.addRoundedRect(fr, 2.5, 2.5); p.fillPath(fp, acc if on else QColor(GREY))

    def _card(self, p, r, i, now, fam, dark):
        if self.size == "compact":
            return self._mini(p, r, i, now, fam, dark)
        k = SIZES[self.size][2]
        acc = QColor(accent(i)); on = i["state"] == "in"
        bg = QColor("#111827" if dark else "#FFFFFF")
        if not on and not i["month_over"]:
            bg = QColor("#0B1220" if dark else "#F8FAFC")
        ink, sub = QColor("#F1F5F9" if dark else NAVY), QColor("#94A3B8" if dark else "#64748B")
        path = QPainterPath(); path.addRoundedRect(r, 16, 16)
        if i["month_over"] or (i["day_done"] and on) or i["forgot"]:                      # هالة ملوّنة للبطاقات المنبِّهة
            glow = QColor(acc); glow.setAlpha(90 if (not i["month_over"] or self.blink) else 40)
            pen = QPen(glow); pen.setWidthF(5); p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawPath(path)
        p.fillPath(path, bg)
        if i["month_over"]:
            tint = QColor(RED); tint.setAlpha(22 if not dark else 40); p.fillPath(path, tint)
        elif i["day_done"] and on:
            tint = QColor(AMBER); tint.setAlpha(20 if not dark else 34); p.fillPath(path, tint)
        pen = QPen(QColor("#334155" if dark else "#E2E8F0")); pen.setWidthF(1); p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawPath(path)
        p.save(); p.setClipPath(path); p.fillRect(QRectF(r.x(), r.y(), r.width(), 5), acc); p.restore()
        pad = 14 * k; R = r.right() - pad; Lx = r.left() + pad
        # ---- الصورة (الأحرف الأولى) + حلقة التنبيه الشهري التي تومض
        ar = 21 * k; c = QPointF(R - ar, r.top() + 14 * k + ar + 4)
        if i["month_over"]:
            for rad, al in ((ar + 9, 70 if self.blink else 20), (ar + 5, 255 if self.blink else 110)):
                ring = QColor(RED); ring.setAlpha(al); pn = QPen(ring); pn.setWidthF(3.2); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawEllipse(c, rad, rad)
        av = QColor(AVATARS[i["id"] % len(AVATARS)])
        if not on:
            av = av.darker(105); av.setAlpha(170)
        p.setPen(Qt.NoPen); p.setBrush(av); p.drawEllipse(c, ar, ar)
        parts = [w for w in i["name"].split() if w]
        ini = (parts[0][:1] + ("‌" + parts[1][:1] if len(parts) > 1 else "")) if parts else "؟"
        self._font(p, fam, 14 * k); p.setPen(QColor("#FFFFFF")); p.drawText(QRectF(c.x() - ar, c.y() - ar, 2 * ar, 2 * ar), Qt.AlignCenter, ini)
        p.setPen(QPen(bg, 2.4)); p.setBrush(acc); p.drawEllipse(QPointF(c.x() - ar + 5, c.y() + ar - 5), 6, 6)
        # ---- الشارات (يسار)
        by = r.top() + 16 * k; bw_max = 0
        for text, bgc, fg in badges(i, self.cur):
            f = self._font(p, fam, 10.5 * k); w = QFontMetricsF(f).horizontalAdvance(text) + 18
            br = QRectF(Lx, by, w, 20 * k); bp = QPainterPath(); bp.addRoundedRect(br, 10, 10); p.fillPath(bp, QColor(bgc))
            p.setPen(QColor(fg)); p.drawText(br, Qt.AlignCenter, text); by += 23 * k; bw_max = max(bw_max, w)
        # ---- الاسم والقسم
        nx2 = c.x() - ar - 10; nx1 = Lx + bw_max + 8
        f = self._font(p, fam, 15 * k); name = QFontMetricsF(f).elidedText(i["name"], Qt.ElideLeft, max(40, nx2 - nx1))
        p.setPen(ink); p.drawText(QRectF(nx1, r.top() + 14 * k, nx2 - nx1, 24 * k), Qt.AlignRight | Qt.AlignVCenter, name)
        f = self._font(p, fam, 11.5 * k, False); line = i["dept"] + ((" · " + T("دخل") + " " + i["first"].strftime("%H:%M")) if i["first"] else "")
        p.setPen(sub); p.drawText(QRectF(nx1, r.top() + 14 * k + 24 * k, nx2 - nx1, 20 * k), Qt.AlignRight | Qt.AlignVCenter, QFontMetricsF(f).elidedText(line, Qt.ElideLeft, max(40, nx2 - nx1)))
        # ---- حلقة اليوم + العدّاد
        my = r.top() + 74 * k; rr = 27 * k; rc = QPointF(R - rr, my + rr)
        base = QPen(QColor("#1F2937" if dark else "#E2E8F0")); base.setWidthF(6); p.setPen(base); p.setBrush(Qt.NoBrush); p.drawEllipse(rc, rr - 3, rr - 3)
        sec = L.live_seconds(i, now) if on else i["today_sec"]
        pct = min(1.0, sec / (i["day_req"] * 3600.0)) if i["day_req"] else 0.0
        if pct > 0:
            pn = QPen(acc if on else QColor(GREY)); pn.setWidthF(6); pn.setCapStyle(Qt.RoundCap); p.setPen(pn)
            p.drawArc(QRectF(rc.x() - rr + 3, rc.y() - rr + 3, 2 * rr - 6, 2 * rr - 6), 90 * 16, int(-360 * 16 * pct))
        self._font(p, fam, 10.5 * k); p.setPen(sub); p.drawText(QRectF(rc.x() - rr, rc.y() - rr, 2 * rr, 2 * rr), Qt.AlignCenter, "%d%%" % int(100 * pct) if i["day_req"] else T("اليوم"))
        tx2 = rc.x() - rr - 12
        if i["state"] in ("in", "left"):
            clock = L.fmt_hms(sec, on)
        else:
            clock = "--:--"
        self._font(p, fam, 30 * k); p.setPen(ink if on else sub)
        p.setLayoutDirection(Qt.LeftToRight); p.drawText(QRectF(Lx, my - 4, tx2 - Lx, 38 * k), Qt.AlignRight | Qt.AlignVCenter, clock); p.setLayoutDirection(Qt.LayoutDirectionAuto)
        if on and i["day_done"]:
            note, col = T("تجاوز دوام اليوم بـ") + " " + L.fmt_hms(max(0, sec - i["day_req"] * 3600), False), QColor("#B45309")
        elif on:
            note, col = T("من %g ساعات") % i["day_req"], sub
        elif i["state"] == "left":
            note, col = T("انتهى دوام اليوم"), sub
        elif i["state"] == "none":
            note, col = T("لا توجد بصمة اليوم"), sub
        elif i["state"] == "leave":
            note, col = T("في إجازة معتمدة"), sub
        else:
            note, col = T("يوم عطلة أو راحة"), sub
        self._font(p, fam, 11.5 * k, on and i["day_done"]); p.setPen(col); p.drawText(QRectF(Lx, my + 34 * k, tx2 - Lx, 18 * k), Qt.AlignRight | Qt.AlignVCenter, note)
        # ---- ساعات الفترة
        sy = r.top() + 140 * k
        pn = QPen(QColor("#1F2937" if dark else "#E2E8F0")); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawLine(QPointF(Lx, sy - 6), QPointF(R, sy - 6))
        self._font(p, fam, 11.5 * k, False); p.setPen(sub); p.drawText(QRectF(Lx, sy, R - Lx, 18 * k), Qt.AlignRight | Qt.AlignVCenter, T("ساعات الفترة"))
        hv = i["hours"] + (max(0.0, sec - i["today_sec"]) / 3600.0 if on else 0.0)
        self._font(p, fam, 13 * k); p.setPen(QColor(RED if i["month_over"] else ("#93C5FD" if dark else "#1E3A8A")))
        p.drawText(QRectF(Lx, sy, R - Lx, 18 * k), Qt.AlignLeft | Qt.AlignVCenter, "\u200e%.1f / %g %s" % (hv, i["limit"], T("س")))
        bar = QRectF(Lx, sy + 21 * k, R - Lx, 7); bp = QPainterPath(); bp.addRoundedRect(bar, 3.5, 3.5); p.fillPath(bp, QColor("#1F2937" if dark else "#E2E8F0"))
        frac = min(1.0, i["month_hours"] / i["limit"]) if i["limit"] else 0.0
        if frac > 0:
            fr = QRectF(bar.right() - bar.width() * frac, bar.y(), bar.width() * frac, 7); fp = QPainterPath(); fp.addRoundedRect(fr, 3.5, 3.5)
            p.fillPath(fp, QColor(RED if i["month_over"] else (ORANGE if i["month_warn"] else "#1E3A8A")))
        ey = sy + 31 * k
        if i["month_over"]:
            extra = T("زيادة") + " %g " % i["over_hours"] + T("س") + ((" · " + T("تكلفتها") + " %s %s" % ("{:,.0f}".format(i["over_cost"]), self.cur)) if i["over_cost"] else "")
            self._font(p, fam, 11.5 * k); p.setPen(QColor(RED)); p.drawText(QRectF(Lx, ey, R - Lx, 17 * k), Qt.AlignRight | Qt.AlignVCenter, extra); ey += 17 * k
        # ---- أيام الدوام
        self._font(p, fam, 11.5 * k, False); p.setPen(sub); p.drawText(QRectF(Lx, ey, R - Lx, 18 * k), Qt.AlignRight | Qt.AlignVCenter, T("أيام الدوام"))
        self._font(p, fam, 12.5 * k); p.setPen(ink); p.drawText(QRectF(Lx, ey, R - Lx, 18 * k), Qt.AlignLeft | Qt.AlignVCenter, "\u200e%d / %d" % (i["days"], i["work_days"]))
        dots = i["dots"][-31:]
        if dots:
            dy = ey + 22 * k; n = len(dots); gap = 3.0; dw = min(16.0, (R - Lx - gap * (n - 1)) / n)
            for j, d in enumerate(dots):
                x = R - dw - j * (dw + gap); dp = QPainterPath(); dp.addRoundedRect(QRectF(x, dy, dw, 6), 3, 3)
                p.fillPath(dp, QColor(GREEN if d else "#FDA4AF"))


class _Kpi(QFrame):
    def __init__(self, title, color, hot=False):
        super().__init__(); self.setObjectName("livekpi"); self._hot = hot
        h = QHBoxLayout(self); h.setContentsMargins(12, 6, 12, 6); self.setMinimumWidth(0)
        t = QLabel(T(title)); t.setObjectName("livekpit"); t.setMinimumWidth(0); t.setWordWrap(True); self.v = QLabel("—"); self.v.setStyleSheet("font-size:22px;font-weight:900;color:%s;background:transparent" % color)
        h.addWidget(t); h.addStretch(); h.addWidget(self.v); self.mark(False)

    def mark(self, on):
        d = _dark()
        self.setStyleSheet("QFrame#livekpi{background:%s;border:%s;border-radius:14px}QLabel#livekpit{font-size:12px;font-weight:700;color:%s;background:transparent}" % (
            ("#3F1D2B" if d else "#FFF1F2") if (on and self._hot) else ("#111827" if d else "#FFFFFF"),
            "2px solid #E11D48" if (on and self._hot) else ("1px solid #334155" if d else "1px solid #E5D7AE"), "#CBD5E1" if d else "#475569"))


class _HeadKpi(QFrame):
    """100.17.1: رقم صغير داخل شريط اللوحة الملوّن (رقم ملوّن + عنوان تحته). hot: يتحوّل لأحمر عند وجود تجاوز."""
    def __init__(self, title, color, hot=False):
        super().__init__(); self.setObjectName("headkpi"); self._hot, self._col = hot, color
        v = QVBoxLayout(self); v.setContentsMargins(10, 3, 10, 4); v.setSpacing(0)
        self.v = QLabel("—"); self.v.setAlignment(Qt.AlignCenter); v.addWidget(self.v)
        t = QLabel(T(title)); t.setAlignment(Qt.AlignCenter); t.setStyleSheet("font-size:10.5px;font-weight:700;color:rgba(255,255,255,.82);background:transparent")
        t.setWordWrap(True); t.setMinimumWidth(60); self.setMaximumWidth(130); v.addWidget(t)      # 100.27.0: العنوان الطويل يلتف سطرين بدل توسيع الصفحة
        self.mark(False)

    def mark(self, on):
        hot = on and self._hot
        self.setStyleSheet("QFrame#headkpi{background:%s;border:%s;border-radius:12px}" % (
            "rgba(225,29,72,.92)" if hot else "rgba(255,255,255,.10)", "1px solid rgba(255,255,255,.55)" if hot else "1px solid rgba(255,255,255,.18)"))
        self.v.setStyleSheet("font-size:19px;font-weight:900;color:%s;background:transparent" % ("#FFFFFF" if hot else self._col))


class DetailDialog(QDialog):
    """تفاصيل موظف: بصمات اليوم، ساعاته يوماً بيوم، وحدّه الشهري الخاص."""
    def __init__(self, parent, repo, item, can_edit=True):
        super().__init__(parent); self.repo, self.item = repo, item
        self.setWindowTitle(T("تفاصيل الدوام") + " — " + item["name"]); self.setMinimumSize(620, 560); self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self)
        t = QLabel("<b style='font-size:17px'>%s</b> · %s · %s" % (item["name"], item["dept"], T(L.STATE_AR.get(item["state"], "")))); v.addWidget(t)
        info = QLabel("%s: <b>%s</b> &nbsp;·&nbsp; %s: <b>%.1f / %g %s</b> &nbsp;·&nbsp; %s: <b>%d / %d</b>" % (
            T("دوام اليوم"), L.fmt_hms(L.live_seconds(item), False), T("ساعات الفترة"), item["hours"], item["limit"], T("س"), T("أيام الدوام"), item["days"], item["work_days"]))
        v.addWidget(info)
        if item["month_over"]:
            w = QLabel("🔴 " + T("تجاوز ساعات الشهر") + " — " + T("زيادة") + " %g %s" % (item["over_hours"], T("س")) + (" · %s %s" % ("{:,.2f}".format(item["over_cost"]), T("تكلفة تقديرية")) if item["over_cost"] else ""))
            w.setStyleSheet("color:#BE123C;font-weight:800"); v.addWidget(w)
        from .. import attendance as A
        from datetime import date
        today = date.today()
        res = A.month_all(repo, today.strftime("%Y-%m"), item["id"], today=today)
        rows = [r for r in (res[0]["rows"] if res else []) if r["date"] <= today.isoformat()]
        tb = QTableWidget(len(rows), 6); tb.setHorizontalHeaderLabels([T(x) for x in ("التاريخ", "اليوم", "دخول", "خروج", "الساعات", "الحالة")])
        for n, r in enumerate(reversed(rows)):
            for j, val in enumerate((r["date"], T(r["day"]), r["first"], r["last"] if r["last"] != r["first"] else "", ("%g" % r["hours"]) if r["hours"] else "", T(r["status"]))):
                tb.setItem(n, j, QTableWidgetItem(str(val)))
        tb.horizontalHeader().setStretchLastSection(True); tb.verticalHeader().hide(); tb.setEditTriggers(QTableWidget.NoEditTriggers); v.addWidget(tb, 1)
        f = QFormLayout(); self.lim = QDoubleSpinBox(); self.lim.setRange(0, 744); self.lim.setDecimals(1); self.lim.setSuffix(" " + T("س"))
        self.lim.setSpecialValueText(T("تلقائي من الوردية")); self.lim.setValue(L.limits(repo).get(item["id"], 0.0)); self.lim.setEnabled(can_edit)
        f.addRow(T("حد ساعات الشهر الخاص بهذا الموظف"), self.lim); v.addLayout(f)
        hb = QHBoxLayout(); hb.addStretch()
        if can_edit:
            ok = QPushButton(T("حفظ الحد")); ok.setObjectName("primary"); ok.clicked.connect(self.save); hb.addWidget(ok)
        cl = QPushButton(T("إغلاق")); cl.clicked.connect(self.reject); hb.addWidget(cl); v.addLayout(hb)

    def save(self):
        L.set_limit(self.repo, self.item["id"], self.lim.value()); self.accept()


class WallWindow(QDialog):
    """وضع شاشة العرض: اللوحة على كامل الشاشة بلا قوائم (لتلفزيون المكتب). Esc للخروج."""
    def __init__(self, page):
        super().__init__(None); self.page = page; self.setWindowTitle("AUREX HR PRO — " + T("لوحة الدوام المباشرة")); self.setLayoutDirection(Qt.RightToLeft)
        self.setStyleSheet("QDialog{background:%s}" % ("#0B1220" if _dark() else "#EEF2FB"))
        v = QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 14)
        top = QHBoxLayout(); self.title = QLabel(); self.title.setStyleSheet("font-size:24px;font-weight:900;color:%s" % ("#F3DFA6" if _dark() else NAVY)); top.addWidget(self.title)
        top.addStretch(); self.clock = QLabel(); self.clock.setStyleSheet("font-size:24px;font-weight:900;color:%s" % ("#FFFFFF" if _dark() else "#1E3A8A")); top.addWidget(self.clock)
        from . import uiscale as U
        self.repo = page.repo
        for txt, d_ in (("➖ " + T("أصغر"), -1), ("➕ " + T("أكبر"), 1)):            # 100.27.0: حجم البطاقات من شاشة العرض نفسها
            b_ = QPushButton(txt); b_.setMinimumHeight(34); b_.clicked.connect(lambda _=False, dd=d_: self.resize_cards(dd)); top.addWidget(b_)
        x = QPushButton(T("خروج (Esc)")); x.clicked.connect(self.reject); top.addWidget(x); v.addLayout(top)
        self.grid = LiveGrid(big=True, size=page.repo.setting(U.WALL_KEY, "compact") or "compact"); self.grid.fk = U.font_pct(page.repo) / 100.0; sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(self.grid)
        sc.setStyleSheet("QScrollArea{background:transparent}"); self.grid.setStyleSheet("background:transparent"); v.addWidget(sc, 1)
        self._t = QTimer(self); self._t.timeout.connect(self.sync); self._t.start(1000); self.sync(True)

    def resize_cards(self, d):
        from . import uiscale as U
        i = max(0, min(len(ORDER) - 1, ORDER.index(self.grid.size) + d)); self.grid.set_size(ORDER[i]); self.repo.set_setting(U.WALL_KEY, ORDER[i])

    def sync(self, force=False):
        self.clock.setText(datetime.now().strftime("%H:%M:%S"))
        if force or self.grid.items is not self.page._shown:
            self.grid.cur = self.page.grid.cur; self.grid.items = self.page._shown; self.grid.group = self.page.grid.group; self.grid.relayout(); self.grid.update()
            t = L.totals(self.page.items)
            self.title.setText("%s  ·  %s %d  ·  %s %d" % (T("لوحة الدوام المباشرة"), T("داخل الدوام الآن"), t["in"], T("لم يبصموا"), t["none"]))


class LivePage(Page):
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "لوحة الدوام المباشرة", "كل الموظفين، المداوم وغير المداوم: عدّاد يمشي لساعات اليوم، وساعات وأيام الدوام من بداية الفترة")
        self.win, self.items, self._shown, self._busy, self.mode = win, [], [], False, "all"
        # 100.17.1: الأرقام داخل شريط اللوحة الملوّن نفسه (بدل صف بطاقات كبير) والشريط أنحف — مساحة أكبر للبطاقات
        hl = self._head.layout(); hl.setContentsMargins(16, 8, 16, 8); hl.setSpacing(8)
        for lb in self._head.findChildren(QLabel):
            if lb.objectName() == "pagehint":
                lb.hide()
        self.k = {}
        for key, title, col, hot in (("in", "داخل الدوام الآن", "#34D399", False), ("left", "غادروا اليوم", "#93C5FD", False), ("none", "لم يبصموا", "#FDA4AF", False),
                                     ("leave", "في إجازة", "#BFDBFE", False), ("day_done", "أكملوا ساعات اليوم", "#FCD34D", False),
                                     ("month_over", "تجاوزوا ساعات الشهر", "#FFFFFF", True), ("over_cost", "تكلفة الزيادة", "#DDD6FE", False)):
            w = _HeadKpi(title, col, hot); self.k[key] = w; hl.addWidget(w)
        tr = QHBoxLayout(); tr.setSpacing(6)                      # 100.17.1: كل أدوات اللوحة بصف واحد
        self.seg = {}
        for key, text in (("all", "الكل"), ("in", "مداوم"), ("out", "غير مداوم")):
            b = QPushButton(T(text)); b.setObjectName("seg"); b.setCheckable(True); b.setChecked(key == "all"); b.setMinimumHeight(32); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, kk=key: self._seg(kk)); tr.addWidget(b); self.seg[key] = (b, text)
        self.dept = QComboBox(); self.dept.addItem(T("كل الأقسام"), None)
        for d in repo.departments():
            self.dept.addItem(d["name_ar"], d["id"])
        self.sort = QComboBox()
        for kk, t in L.SORTS:
            self.sort.addItem(T(t), kk)
        self.sort.setToolTip(T("ترتيب العرض"))
        self.period = QComboBox()
        for kk, t in L.PERIODS:
            self.period.addItem(T(t), kk)
        self.period.setToolTip(T("الفترة"))
        self.bydept = QCheckBox(T("حسب القسم")); self.bydept.setToolTip(T("تجميع حسب القسم"))
        self.q = QLineEdit(); self.q.setPlaceholderText(T("ابحث بالاسم أو الرقم…")); self.q.setClearButtonEnabled(True); self.q.setMaximumWidth(170); self.q.setMinimumWidth(110)
        for w in (self.dept, self.sort):
            w.currentIndexChanged.connect(lambda *_: self.apply())
        self.period.currentIndexChanged.connect(lambda *_: self.reload())
        self.bydept.toggled.connect(lambda *_: self.apply()); self.q.textChanged.connect(lambda *_: self.apply())
        for w in (self.dept, self.sort, self.period):
            w.setMinimumHeight(32); w.setMinimumWidth(0); w.setMaximumWidth(150); w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); w.setMinimumContentsLength(5); tr.addWidget(w)
        tr.addWidget(self.bydept)
        self.csize = QComboBox(); self.csize.setToolTip(T("حجم البطاقات")); self.csize.setMinimumHeight(32)        # 100.27.0
        from . import uiscale as _U
        for kk, t in (("compact", "صغيرة"), ("normal", "متوسطة"), ("large", "كبيرة")):
            self.csize.addItem(T(t), kk)
        self.csize.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); self.csize.setMinimumContentsLength(5); self.csize.setMaximumWidth(110)
        self.csize.setCurrentIndex(max(0, self.csize.findData(repo.setting(_U.LIVE_KEY, "normal") or "normal")))
        self.csize.currentIndexChanged.connect(lambda *_: (self.grid.set_size(self.csize.currentData()), self.repo.set_setting(_U.LIVE_KEY, self.csize.currentData())))
        tr.addWidget(self.csize)
        # 100.27.0: البحث وأزرار العرض والتصدير بسطر ثانٍ حتى لا تصير الصفحة أعرض من شاشة اللابتوب (كانت تحتاج 1400px)
        tr2 = QHBoxLayout(); tr2.setSpacing(6); tr.addStretch()
        self.q.setMaximumWidth(260); tr2.addWidget(self.q, 1); tr2.addStretch(2)
        wb = QPushButton(T("🖥 عرض")); wb.setToolTip(T("اللوحة على كامل الشاشة بلا قوائم")); wb.clicked.connect(self.wall); tr2.addWidget(wb)
        for text, kind in (("PDF", "pdf"), ("Excel", "xlsx")):
            b = QPushButton(text); b.clicked.connect(lambda _=False, kk=kind: self.export(kk)); tr2.addWidget(b)
        self.v.addLayout(tr); self.v.addLayout(tr2)
        self._legend = "<span style='color:#F59E0B'>●</span> %s &nbsp; <span style='color:#EA580C'>●</span> %s &nbsp; <span style='color:#E11D48'>●</span> %s &nbsp; <span style='color:#10B981'>●</span> %s" % (
            T("أكمل ساعات اليوم"), T("اقترب من حد الشهر أو نسي بصمة الخروج"), T("يومض: تجاوز ساعات الشهر"), T("ضمن الحد"))
        from . import uiscale as U
        self.grid = LiveGrid(size=repo.setting(U.LIVE_KEY, "normal") or "normal"); self.grid.fk = U.font_pct(repo) / 100.0; self.grid.clicked.connect(self.detail)
        self.sc = QScrollArea(); self.sc.setWidgetResizable(True); self.sc.setFrameShape(QFrame.NoFrame); self.sc.setWidget(self.grid); self.sc.setMinimumHeight(300); self.sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sc.setStyleSheet("QScrollArea{background:transparent}"); self.grid.setStyleSheet("background:transparent")
        self.v.addWidget(self.sc, 1)
        self.status = QLabel(""); self.status.setObjectName("hint"); self.status.setWordWrap(True); self.status.setMinimumWidth(0); self.v.addWidget(self.status)
        self._sec = QTimer(self); self._sec.timeout.connect(self._second); self._sec.start(1000)
        self._min = QTimer(self); self._min.timeout.connect(self.reload); self._min.start(60000)

    def refresh(self):
        self.reload()

    def _seg(self, key):
        self.mode = key
        for kk, (b, _) in self.seg.items():
            b.setChecked(kk == key)
        self.apply()

    def reload(self):
        if self._busy:
            return
        self._busy = True; period = self.period.currentData() or "month"; repo = self.repo

        def done(res, err):
            self._busy = False
            if err:
                self.status.setText(T("تعذّر تحديث اللوحة") + ": " + str(err)[:160]); return
            self.items = res or []; self.grid.cur = repo.setting("currency_symbol", "") or "₪"
            self.status.setText(self._legend + " &nbsp;&nbsp;|&nbsp;&nbsp; " + T("آخر تحديث") + ": " + datetime.now().strftime("%H:%M:%S") + " · " + T("العدّاد كل ثانية، والبصمات كل دقيقة"))
            self.apply()
            if self.win is not None and getattr(self.win, "net_role", "") != "branch":      # الفروع لا ترسل: السيرفر/الجهاز الرئيسي فقط
                try:
                    run_bg(self, lambda: L.notify(repo, self.items), lambda r, e: None)
                except Exception:
                    pass
        run_bg(self, lambda: L.snapshot(repo, period=period), done)

    def apply(self):
        show = {"all": "all", "in": "in", "out": "out"}[self.mode]
        items = L.arrange(self.items, "all" if show == "all" else ("in" if show == "in" else "x"), self.dept.currentData(), self.q.text(), self.sort.currentData() or "state")
        if show == "out":
            items = [i for i in L.arrange(self.items, "all", self.dept.currentData(), self.q.text(), self.sort.currentData() or "state") if i["state"] != "in"]
        if self.bydept.isChecked():
            items.sort(key=lambda i: i["dept"])
        self._shown = items; self.grid.set_items(items, self.bydept.isChecked())
        n_in = sum(1 for i in self.items if i["state"] == "in")
        for kk, n in (("all", len(self.items)), ("in", n_in), ("out", len(self.items) - n_in)):
            b, text = self.seg[kk]; b.setText("%s · %d" % (T(text), n))
        self._second()

    def _second(self):
        if not self.isVisible() and not pages.SYNC:
            return
        t = L.totals(self.items)
        for kk in ("in", "left", "none", "leave", "day_done", "month_over"):
            self.k[kk].v.setText(str(t[kk]))
        self.k["month_over"].mark(t["month_over"] > 0)
        self.k["over_cost"].v.setText("%s %s" % ("{:,.0f}".format(t["over_cost"]), self.grid.cur) if t["over_cost"] else "0")

    def detail(self, item):
        d = DetailDialog(self, self.repo, item, self.can("payroll.rules") or self.can("employees.edit"))
        if d.exec() == QDialog.Accepted:
            self.log("تعديل حد ساعات الشهر للموظف %s" % item["name"]); self.reload()

    def wall(self):
        self._wall = WallWindow(self); self._wall.showFullScreen()

    def export(self, kind):
        if not self.need("export"):
            return
        heads, rows = L.table(self._shown, currency=self.grid.cur)
        title = T("لوحة الدوام المباشرة") + " — " + datetime.now().strftime("%Y-%m-%d %H:%M")
        if kind == "xlsx":
            pages.export_xlsx(self, title, [T(h) for h in heads], rows, "live_board")
        else:
            from PySide6.QtWidgets import QFileDialog
            from . import pdf
            path, _ = QFileDialog.getSaveFileName(self, T("حفظ PDF"), "live_board.pdf", "PDF (*.pdf)")
            if path:
                pdf.write(path, pdf.page(title, pdf.table([T(h) for h in heads], rows)), landscape=True)
        self.log("تصدير لوحة الدوام المباشرة (%s)" % kind)
