"""100.39.0 — «المداومون حسب الأقسام»: لوحة مرسومة واحدة تُستعمل بالرئيسية (صغيرة، على الكحلي) وبلوحة الدوام المباشرة (كبيرة).

كل قسم بعمود بلونه: رأس فيه اسم القسم وعدد المداومين من مجموع موظفيه ونسبة التغطية، وتحته بطاقات موظفيه. كل بطاقة:
الاسم الأول + اسم العائلة، الدائرة العدّادة (الوقت يمشي داخلها ونقطة مضيئة على رأس القوس)، الحالة، ومستطيل «الدخول»
بوقت البصمة الفعلي ومستطيل «الخروج» الذي يبقى فارغاً حتى يبصم الموظف خروجاً.

الرسم يدوي (QPainter) وللظاهر فقط؛ العدّاد يتحدّث مرة بالثانية من الذاكرة بلا أي قراءة من القاعدة، فتبقى اللوحة سريعة
مهما كبر عدد الموظفين. لو زاد موظفو قسم عن خانات عموده يتقلّب عموده وحده، ولو زادت الأقسام عن عرض الشاشة تتقلّب الأقسام."""
import math
import time
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QConicalGradient, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import liveboard as L
from ..i18n import T
from . import fonts, theme

PALETTE = ("#22C55E", "#3B82F6", "#14B8A6", "#F59E0B", "#8B5CF6", "#EC4899", "#06B6D4", "#EF4444", "#84CC16", "#F97316")
AVATARS = ("#2563EB", "#EA580C", "#DB2777", "#0891B2", "#7C3AED", "#16A34A", "#DC2626", "#0D9488")
GREEN, AMBER, GREY, RED, GOLD = "#10B981", "#F59E0B", "#94A3B8", "#EF4444", "#E9C46A"
PERIOD = 6.0                       # ثواني بين تقليب الصفحات
# 100.50.1: ألوان «الرمادي الفضي» المعتمدة للرئيسية (لوحة فاتحة بدل الكحلي)
SILVER = {"panel": "#E6EAF1", "col": "#DCE2EB", "card": "#F4F6F9", "soft": "#D6DDE7", "line": "#C9D2DF",
          "ink": "#0D1834", "sub": "#5B6B82"}
_PRE = ("عبد", "أبو", "ابو", "أم", "ام", "بن", "ابن", "آل", "ال")
_TAIL = ("الدين", "الله", "الرحمن", "الرحيم", "الهدى", "الزهراء", "الإسلام", "الاسلام")


def short_name(n):
    """الاسم الأول + اسم العائلة فقط. المركّب يبقى مع بعضه من الطرفين: «عبد الرحمن»، «عماد الدين»، «أبو زيد»، «عوض الله»، «آل ثاني»."""
    w = str(n or "").split()
    if len(w) <= 2:
        return " ".join(w)
    first = w[:2] if (w[0] in _PRE or w[1] in _TAIL) else w[:1]
    last = w[-2:] if (w[-2] in _PRE or w[-1] in _TAIL) else w[-1:]
    if len(first) + len(last) >= len(w):
        return " ".join(w)
    return " ".join(first + last)


def first_name(n):
    """الاسم الأول وحده (المركّب مع بعضه: «عبد الرحمن»)."""
    w = str(n or "").split()
    if len(w) >= 2 and (w[0] in _PRE or w[1] in _TAIL):
        return " ".join(w[:2])
    return w[0] if w else ""


def fmt_name(n, how="short"):
    """100.41.0: شكل الاسم بلوحة المداومين — short = الأول + العائلة (الافتراضي)، full = الكامل، first = الأول."""
    if how == "full":
        return " ".join(str(n or "").split())
    if how == "first":
        return first_name(n)
    return short_name(n)


def _io(ar):
    """تسمية شارة الدخول/الخروج — بالإنجليزي قصيرة (In/Out) حتى تتّسع بجانب الوقت."""
    from .. import i18n
    return ar if i18n.get_lang() != "en" else ("In" if ar == "دخول" else "Out")


def initials(n):
    s = short_name(n).split()
    if not s:
        return "؟"
    a = s[0][:1]; b = s[-1][:1] if len(s) > 1 else ""
    return (a + " " + b).strip()


def status(i):
    """(النص، اللون) لحالة الموظف الآن — الأهم أولاً."""
    st = i.get("state")
    if i.get("month_over"):
        return T("تجاوز ساعات الشهر"), RED
    if st == "in":
        if i.get("forgot"):
            return T("لم يبصم خروجاً؟"), "#EA580C"
        if i.get("day_done"):
            return T("أكمل ساعات اليوم"), "#D4A017"
        if i.get("late"):
            return T("متأخر") + " %d " % int(i["late"]) + T("د"), AMBER
        return T("على الوقت"), GREEN
    if st == "left":
        return T("غادر"), GREY
    if st == "leave":
        return T("إجازة"), "#3B82F6"
    if st == "off":
        return T("عطلة / راحة"), GREY
    return T("لم يبصم"), RED


def group(items, shown=None):
    """[{name, id, color, total, now, cards, absent}] بترتيب ثابت (الأكثر موظفين أولاً ثم الاسم).
    items = كل الموظفين (للمجموع والتغطية)، shown = المعروضون بعد الفلترة (None = الكل)."""
    by, order = {}, []
    for i in items:
        k = i.get("dept") or T("بلا قسم")
        if k not in by:
            by[k] = {"name": k, "id": i.get("dept_id"), "total": 0, "now": 0, "cards": [], "absent": []}; order.append(k)
        g = by[k]; g["total"] += 1; g["now"] += 1 if i.get("state") == "in" else 0
    src = items if shown is None else shown
    for i in src:
        g = by.get(i.get("dept") or T("بلا قسم"))
        if g is None:
            continue
        (g["cards"] if i.get("state") in ("in", "left") else g["absent"]).append(i)
    out = sorted(by.values(), key=lambda g: (-g["total"], str(g["name"])))
    for n, g in enumerate(out):
        g["color"] = PALETTE[n % len(PALETTE)]
        g["cards"].sort(key=lambda i: (0 if i.get("state") == "in" else 1, -L.live_seconds(i)))
    if shown is not None:
        out = [g for g in out if g["cards"] or g["absent"]] or out
    return out


class DeptBoard(QWidget):
    """big=False: نسخة الرئيسية (دائماً على الكحلي). big=True: لوحة الدوام المباشرة (تتبع النهاري/الليلي)."""
    clicked = Signal(object)
    summary = Signal(str)
    cam_clicked = Signal(object)          # 100.42.0: زر «مباشر» برأس القسم ← {id, name, now, total}

    def __init__(self, big=False):
        super().__init__(); self.big = big; self.groups = []; self.per_page = 15; self.period = PERIOD
        self.setMouseTracking(True); self._hits = []; self._hover = None; self._t0 = time.monotonic(); self.paused = False
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding); self.setMinimumHeight(300 if big else 120)
        self._tick = theme.vis_timer(self, 1000, self.update, on_show=self._shown)
        # 100.41.0: خيارات من الإعدادات — الافتراضي لا يغيّر شيئاً بشكل 100.40.0
        self.opts = {}; self.arrange = None; self.flash = {}; self._freeze = None
        self.cams = {}; self._camhits = []; self._camhover = None        # 100.42.0: {رقم القسم: {"n": عدد، "on": متصلة؟}}
        # 100.50.1: scroll = كل الأقسام جنب بعض بصفوف تنزل بعجلة الماوس (بلا تقليب)، light = ألوان الرمادي الفضي
        self.scroll = False; self.light = False; self._off = 0.0; self._content_h = 0.0; self._rows_y = {}; self._chiphits = []
        self._sdrag = None                                              # 100.53.0: سحب شريط التمرير بالماوس
        self.all_items = []

    # ------------------------------------------------------------ 100.42.0: زر الكاميرا برأس القسم
    def cam_of(self, g):
        """معلومات كاميرات القسم (لو المستخدم مسموح له وفي كاميرات مفعّلة)، وإلا None."""
        if not self.cams or not g:
            return None
        try:
            return self.cams.get(int(g.get("id") or 0))
        except (TypeError, ValueError):
            return None

    def cam_width(self, info, small=False):
        if small:
            return 30.0 + (17 if info.get("n", 0) > 1 else 0)
        f = QFont(fonts.family()); f.setPixelSize(12); f.setBold(True)
        return 46.0 + QFontMetricsF(f).horizontalAdvance(T("مباشر")) + (22 if info.get("n", 0) > 1 else 0)

    def cam_pill(self, p, r, g, info, rtl, small=False):
        """كبسولة ذهبية «▶ مباشر ●» (أخضر = متصلة، رمادي = مقطوعة) والعدد لو أكثر من كاميرا. تُسجَّل للكبس."""
        from . import design2
        hov = self._camhover is not None and self._camhover.get("id") == g.get("id")
        p.save(); p.setOpacity(1.0)
        pth = QPainterPath(); pth.addRoundedRect(r, r.height() / 2, r.height() / 2)
        p.fillPath(pth, QColor(30, 41, 80, 245) if hov else QColor(11, 23, 54, 235))
        p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor("#FFE08A" if hov else "#E9C46A"), 1.3)); p.drawPath(pth)
        h = r.height(); ic = min(15.0, h - 6); x = 9.0
        pm = design2.pix("camera", ic, "#E9C46A")
        p.drawPixmap(QRectF(self._sx(r, x, ic, rtl), r.y() + (h - ic) / 2, ic, ic), pm, QRectF(0, 0, pm.width(), pm.height())); x += ic + 5
        if not small:
            f = self._font(p, 12); tw = QFontMetricsF(f).horizontalAdvance(T("مباشر")) + 2
            p.setPen(QColor("#FFE8A3")); p.drawText(QRectF(self._sx(r, x, tw, rtl), r.y(), tw, h), Qt.AlignCenter, T("مباشر")); x += tw + 5
        dot = 7.0; p.setPen(Qt.NoPen); p.setBrush(QColor("#22C55E" if info.get("on") else "#94A3B8"))
        p.drawEllipse(QRectF(self._sx(r, x, dot, rtl), r.y() + (h - dot) / 2, dot, dot)); x += dot + 5
        if info.get("n", 0) > 1:
            d = min(16.0, h - 4); cr = QRectF(self._sx(r, x, d, rtl), r.y() + (h - d) / 2, d, d)
            p.setBrush(QColor(233, 196, 106, 60)); p.setPen(QPen(QColor("#E9C46A"), 1)); p.drawEllipse(cr)
            p.setPen(QColor("#FFE8A3")); self._font(p, 10); p.drawText(cr, Qt.AlignCenter, str(info["n"]))
        p.restore()
        self._camhits.append((QRectF(r), g))

    def _cam_at(self, pos):
        for r, g in self._camhits:
            if r.contains(pos):
                return g
        return None

    def cam_tip(self, g):
        info = self.cam_of(g) or {}
        return (T("بث مباشر من كاميرات القسم، %d كاميرا") % info.get("n", 0)) + " · " + (T("متصلة") if info.get("on") else T("غير متصلة")) + " · " + T("بلا تسجيل ولا حفظ")

    def _name(self, n):
        return fmt_name(n, self.opts.get("name", "short"))

    def _status(self, i):
        txt, c = status(i)
        if c == AMBER and i.get("state") == "in" and not self.opts.get("late_color", True):
            c = GREEN
        return txt, c

    def _flashing(self, i):
        """وميض لما حدا يبصم هلق (إذا الخيار مفعّل): 8 ثواني بعد البصمة."""
        if not self.opts.get("blink") or not self.flash:
            return False
        t = self.flash.get(i.get("id"))
        return t is not None and time.monotonic() - t < 8.0

    def _flash_ring(self, p, r, rad=10):
        a = int(110 + 110 * abs(math.sin(time.monotonic() * 3.0)))
        pth = QPainterPath(); pth.addRoundedRect(r.adjusted(-1, -1, 1, 1), rad + 1, rad + 1)
        p.save(); p.setOpacity(1); p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(255, 224, 138, a), 2.4)); p.drawPath(pth); p.restore()

    def enterEvent(self, e):
        if self.opts.get("hover_pause") and self.period > 0 and not self.paused:
            self._freeze = self._step()
        super().enterEvent(e)

    # ------------------------------------------------------------ بيانات
    def _shown(self):
        self._t0 = time.monotonic()

    def set_items(self, items, shown=None):
        self.all_items = list(items or [])
        self.groups = group(list(items or []), shown)
        if self.arrange is not None:
            self.groups = self.arrange(self.groups)
        self.update()
        n = sum(g["now"] for g in self.groups)
        self.summary.emit(T("%d أقسام · %d مداومين الآن") % (len(self.groups), n))

    def _step(self):
        if self._freeze is not None:
            return self._freeze
        return 0 if (self.paused or self.period <= 0) else int((time.monotonic() - self._t0) // self.period)

    # ------------------------------------------------------------ قياسات
    def _metrics(self):
        if self.big:
            return {"colw": 430, "head": 66, "card": 222, "gap": 10, "foot": 62}
        return {"colw": 350, "head": 30, "card": 96, "gap": 8, "foot": 0}

    def _font(self, p, px, bold=True):
        f = QFont(fonts.family()); f.setPixelSize(max(8, int(round(px)))); f.setBold(bold); p.setFont(f); return f

    @staticmethod
    def _sx(r, off, w, rtl):
        """x لعنصر عرضه w يبعد off عن «بداية» المستطيل (اليمين بالعربي، اليسار بالإنجليزي)."""
        return r.right() - off - w if rtl else r.left() + off

    # ------------------------------------------------------------ تفاعل
    def _at(self, pos):
        for r, it in self._hits:
            if r.contains(pos):
                return it
        return None

    def _sbar(self):
        """شريط التمرير بوضع «كل الأقسام»: (المسار، المقبض) أو (None, None)."""
        W, H = self.width(), self.height(); total = self._content_h
        if not self.scroll or total <= H + 1:
            return None, None
        rtl = self.layoutDirection() == Qt.RightToLeft; bw = 10
        tr = QRectF(1 if rtl else W - bw - 1, 2, bw, H - 4)
        th = max(40.0, tr.height() * H / total); ty = tr.y() + (tr.height() - th) * (self._off / max(1.0, total - H))
        return tr, QRectF(tr.x(), ty, bw, th)

    def mousePressEvent(self, e):
        tr, kn = self._sbar()
        if tr is not None and e.button() == Qt.LeftButton and tr.adjusted(-4, 0, 4, 0).contains(e.position()):
            if not kn.contains(e.position()):                           # كبسة على المسار = قفزة لمكانها
                self._off = max(0.0, min(self.max_off(), (e.position().y() - tr.y()) / tr.height() * self._content_h - self.height() / 2)); self.update()
            self._sdrag = (e.position().y(), self._off); e.accept(); return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._sdrag is not None:
            y0, o0 = self._sdrag
            self._off = max(0.0, min(self.max_off(), o0 + (e.position().y() - y0) * self._content_h / max(1.0, self.height()))); self.update(); return
        if self._cam_hover(e.position()):
            return
        it = self._at(e.position())
        chip = self._chip_at(e.position()) if self._chiphits else None
        if it is not self._hover:
            self._hover = it; self.update()
        self.setCursor(Qt.PointingHandCursor if (it is not None or chip is not None) else Qt.ArrowCursor)

    def _cam_hover(self, pos):
        """True لو الماوس فوق زر كاميرا (بيظهر شرح صغير)."""
        g = self._cam_at(pos) if self._camhits else None
        if g is not self._camhover:
            self._camhover = g; self.update()
            from PySide6.QtWidgets import QToolTip
            if g is not None:
                QToolTip.showText(self.mapToGlobal(pos.toPoint()), self.cam_tip(g), self)
            else:
                QToolTip.hideText()
        if g is not None:
            self.setCursor(Qt.PointingHandCursor)
            return True
        return False

    def leaveEvent(self, e):
        if self._freeze is not None:                                    # يكمل التقليب من نفس الصفحة
            self._t0 = time.monotonic() - self._freeze * self.period; self._freeze = None
        self._hover = None; self.update(); super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._sdrag is not None:
            self._sdrag = None; self.update(); return
        hit = self._chip_at(e.position()) if (e.button() == Qt.LeftButton and self._chiphits) else None
        if hit is not None:
            self._chip_menu(hit[0], hit[1], self.mapToGlobal(e.position().toPoint())); return
        g = self._cam_at(e.position()) if e.button() == Qt.LeftButton else None
        if g is not None:
            self.cam_clicked.emit({"id": g.get("id"), "name": g.get("name"), "now": g.get("now", 0), "total": g.get("total", 0)}); return
        it = self._at(e.position())
        if it is not None and e.button() == Qt.LeftButton:
            self.clicked.emit(it)

    def wheelEvent(self, e):
        if self.scroll:                                                 # 100.50.1: تمرير حقيقي بين صفوف الأقسام
            self.scroll_by(-e.angleDelta().y() / 120.0 * 90.0); e.accept(); return
        self._t0 -= self.period if e.angleDelta().y() < 0 else -self.period; self.update()

    def max_off(self):
        return max(0.0, self._content_h - self.height())

    def scroll_by(self, dy):
        old = self._off; self._off = max(0.0, min(self.max_off(), self._off + dy))
        if self._off != old:
            self._hover = None; self.update()

    def scroll_to(self, name):
        """يقفز لصف القسم (من قائمة «كل الأقسام» بالأعلى)."""
        y = self._rows_y.get(name)
        if y is not None:
            self._off = max(0.0, min(self.max_off(), y)); self.update()

    def _chip_at(self, pos):
        for r, g, kind in self._chiphits:
            if r.contains(pos):
                return g, kind
        return None

    def chip_people(self, g, kind):
        """أسماء «غير مداومين / غادروا / تأخروا» لقسم."""
        name = g.get("name"); src = [i for i in self.all_items if (i.get("dept") or T("بلا قسم")) == name]
        if kind == "none":
            return [i for i in src if i.get("state") not in ("in", "left")]
        if kind == "left":
            return [i for i in src if i.get("state") == "left"]
        return [i for i in src if i.get("state") == "in" and i.get("late")]

    def _chip_menu(self, g, kind, gpos):
        from PySide6.QtWidgets import QMenu
        ppl = self.chip_people(g, kind)
        title = {"none": T("غير مداومين"), "left": T("غادروا"), "late": T("تأخروا")}[kind]
        m = QMenu(self); m.setLayoutDirection(self.layoutDirection())
        hd = m.addAction("%s · %s (%d)" % (title, g.get("name"), len(ppl))); hd.setEnabled(False)
        if not ppl:
            a = m.addAction(T("لا أحد")); a.setEnabled(False)
        for i in ppl[:40]:
            txt, _c = self._status(i)
            extra = (" · " + i["last"].strftime("%H:%M")) if kind == "left" and i.get("last") is not None else ""
            a = m.addAction("%s   ·   %s%s" % (self._name(i.get("name")), txt, extra)); a.triggered.connect(lambda _=False, it=i: self.clicked.emit(it))
        m.popup(gpos)

    # ------------------------------------------------------------ الرسم
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        p.setLayoutDirection(Qt.LayoutDirectionAuto)          # المحاذاة هنا مطلقة (يمين/يسار محسوبان يدوياً) والنص يأخذ اتجاهه من محتواه
        rtl = self.layoutDirection() == Qt.RightToLeft; now = datetime.now(); self._hits = []; self._camhits = []
        dark = True if not self.big else bool(getattr(theme, "DARK", False))
        if not self.groups:
            p.setPen(QColor("#9FB0D4" if dark else "#64748B")); self._font(p, 14, False)
            p.drawText(QRectF(self.rect()), Qt.AlignCenter, T("لا أحد على رأس العمل الآن")); p.end(); return
        if self.scroll and not self.big:
            self._paint_scroll(p, now, rtl); p.end(); return
        m = self._metrics(); W, H = self.width(), self.height(); gap = 12 if not self.big else 14
        ncol = max(1, min(len(self.groups), int((W + gap) // (m["colw"] + gap)) or 1))
        pages = -(-len(self.groups) // ncol); step = self._step(); pg = step % pages if pages > 1 else 0
        vis = self.groups[pg * ncol:(pg + 1) * ncol]
        cw = (W - gap * (ncol - 1)) / ncol
        for c, g in enumerate(vis):
            x = W - (c + 1) * cw - c * gap if rtl else c * (cw + gap)
            self._column(p, QRectF(x, 0, cw, H), g, m, now, rtl, dark, step)
        p.end()

    # ------------------------------------------------------------ 100.50.1: كل الأقسام جنب بعض + تمرير بالماوس
    SC = {"colw": 300, "head": 34, "chips": 30, "card": 108, "gap": 8, "pad": 8, "vgap": 12}

    def scroll_layout(self, W):
        """[(y, h, [groups])] — صفوف أقسام، كل صف بارتفاع أطول قسم فيه (كل المداومين ظاهرين بلا تقليب)."""
        m = self.SC; gap = 12
        ncol = max(1, min(len(self.groups), int((W + gap) // (m["colw"] + gap)) or 1))
        rows, y = [], 0.0
        for k in range(0, len(self.groups), ncol):
            chunk = self.groups[k:k + ncol]; hmax = 0.0
            for g in chunk:
                ins = [i for i in g["cards"] if i.get("state") == "in"]
                nr = max(1, -(-len(ins) // 2))
                h = m["head"] + m["chips"] + m["pad"] + nr * (m["card"] + m["gap"]) + m["pad"]
                hmax = max(hmax, h)
            rows.append((y, hmax, chunk)); y += hmax + m["vgap"]
        return ncol, rows, max(0.0, y - m["vgap"])

    def _paint_scroll(self, p, now, rtl):
        W, H = self.width(), self.height(); gap = 12; self._chiphits = []
        ncol, rows, total = self.scroll_layout(W); self._content_h = total
        self._off = max(0.0, min(self.max_off(), self._off)); off = self._off
        cw = (W - 14 - gap * (ncol - 1)) / ncol                        # 14 = مكان شريط التمرير
        self._rows_y = {}
        p.save(); p.setClipRect(QRectF(0, 0, W, H))
        for y, h, chunk in rows:
            for g in chunk:
                self._rows_y[g["name"]] = y
            top = y - off
            if top > H or top + h < 0:
                continue
            for c, g in enumerate(chunk):
                x = W - (c + 1) * cw - c * gap if rtl else c * (cw + gap)
                self._scol(p, QRectF(x, top, cw, h), g, now, rtl)
        p.restore()
        if total > H + 1:                                              # مؤشّر تمرير رفيع + تلاشي وتلميح بالأسفل
            tr, kn = self._sbar()                                       # 100.53.0: أعرض وبينسحب بالماوس
            bp = QPainterPath(); bp.addRoundedRect(tr, 5, 5); p.fillPath(bp, QColor(148, 163, 184, 90))
            hp = QPainterPath(); hp.addRoundedRect(kn.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
            kg = QLinearGradient(kn.topLeft(), kn.topRight()); kg.setColorAt(0, QColor("#F0CF73" if self._sdrag else "#D9B14F")); kg.setColorAt(1, QColor("#B8901F"))
            p.fillPath(hp, kg); p.setPen(QPen(QColor("#9A7414"), 1)); p.setBrush(Qt.NoBrush); p.drawPath(hp)
            if off < total - H - 2:
                fr = QRectF(0, H - 46, W - 14, 46); fg = QLinearGradient(fr.topLeft(), fr.bottomLeft())
                base = QColor(SILVER["panel"] if self.light else "#0B1736"); t0 = QColor(base); t0.setAlpha(0); fg.setColorAt(0, t0); fg.setColorAt(1, base); p.fillRect(fr, fg)
                f = self._font(p, 12.5); txt = T("انزل بعجلة الماوس لباقي الأقسام"); tw = QFontMetricsF(f).horizontalAdvance(txt) + 28
                pr = QRectF((W - tw) / 2, H - 32, tw, 26); pp = QPainterPath(); pp.addRoundedRect(pr, 13, 13); p.fillPath(pp, QColor("#E9C46A"))
                p.setPen(QColor("#3A2A05")); p.drawText(pr, Qt.AlignCenter, txt)
        self.summary.emit(T("%d أقسام · %d مداومين الآن") % (len(self.groups), sum(g["now"] for g in self.groups)))

    def _scol(self, p, r, g, now, rtl):
        m = self.SC; L_ = self.light; col = QColor(g["color"]); total = max(1, g["total"]); pct = g["now"] / total
        ink = QColor(SILVER["ink"] if L_ else "#FFFFFF"); sub = QColor(SILVER["sub"] if L_ else "#AEB6D3")
        path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 12, 12)
        if L_:
            p.fillPath(path, QColor(SILVER["col"])); p.setPen(QPen(QColor(SILVER["line"]), 1))
        else:
            p.fillPath(path, QColor(255, 255, 255, 9)); p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.setBrush(Qt.NoBrush); p.drawPath(path)
        y = r.y() + 8; x0 = 10.0
        p.setPen(Qt.NoPen); p.setBrush(col); p.drawEllipse(QRectF(self._sx(r, x0, 9, rtl), y + 6, 9, 9)); x0 += 16
        f = self._font(p, 14.5); fm = QFontMetricsF(f); chip = T("%d مداومين") % g["now"]; of = T("من %d") % g["total"]; pc = "%d%%" % round(pct * 100)
        f2 = QFont(f); f2.setPixelSize(11.5 if False else 12); fm2 = QFontMetricsF(f2)
        cwid = fm2.horizontalAdvance(chip) + 14; ow = fm2.horizontalAdvance(of) + 4; pw = fm2.horizontalAdvance(pc) + 6
        ci = self.cam_of(g); camw = (self.cam_width(ci, True) + 6) if ci else 0
        room = r.width() - x0 - cwid - ow - pw - 24 - camw
        name = fm.elidedText(str(g["name"]), Qt.ElideRight, max(40, room)); nw = fm.horizontalAdvance(name) + 2
        p.setPen(ink); p.drawText(QRectF(self._sx(r, x0, nw, rtl), y, nw, 21), Qt.AlignCenter, name); x0 += nw + 6
        cr = QRectF(self._sx(r, x0, cwid, rtl), y + 1, cwid, 19); cp = QPainterPath(); cp.addRoundedRect(cr, 6, 6); p.fillPath(cp, col)
        p.setFont(f2); p.setPen(QColor("#FFFFFF" if L_ else "#0B1736")); p.drawText(cr, Qt.AlignCenter, chip); x0 += cwid + 5
        p.setPen(sub); p.drawText(QRectF(self._sx(r, x0, ow, rtl), y, ow, 21), Qt.AlignCenter, of); x0 += ow + 4
        if ci:
            self.cam_pill(p, QRectF(self._sx(r, x0, camw - 6, rtl), y, camw - 6, 21), g, ci, rtl, True)
        p.setPen(ink); p.drawText(QRectF(self._sx(r, r.width() - pw - 8, pw, rtl), y, pw, 21), Qt.AlignCenter, pc)
        bar = QRectF(r.x() + 10, r.y() + m["head"] - 4, r.width() - 20, 4)
        bp = QPainterPath(); bp.addRoundedRect(bar, 2, 2); p.fillPath(bp, QColor(SILVER["line"]) if L_ else QColor(255, 255, 255, 26))
        fw = bar.width() * min(1.0, pct)
        if fw > 0:
            fp = QPainterPath(); fp.addRoundedRect(QRectF(bar.right() - fw, bar.y(), fw, 4) if rtl else QRectF(bar.x(), bar.y(), fw, 4), 2, 2); p.fillPath(fp, col)
        # ---- أيقونات: غير مداومين · غادروا · تأخروا (كبسة = الأسماء)
        cy = r.y() + m["head"] + 4; x0 = 10.0; self._font(p, 11.5)
        for kind, label, c in (("none", T("غير مداومين"), "#DC2626"), ("left", T("غادروا"), "#2563EB"), ("late", T("تأخروا"), "#EA580C")):
            n = len(self.chip_people(g, kind)); t = "%s  %d" % (label, n); tw = QFontMetricsF(p.font()).horizontalAdvance(t) + 18
            if x0 + tw > r.width() - 8:
                break
            pr = QRectF(self._sx(r, x0, tw, rtl), cy, tw, 22); pp = QPainterPath(); pp.addRoundedRect(pr, 11, 11)
            k = QColor(c); bg = QColor(k); bg.setAlpha(26 if n else 10); bd = QColor(k); bd.setAlpha(110 if n else 40)
            p.fillPath(pp, bg); p.setPen(QPen(bd, 1)); p.setBrush(Qt.NoBrush); p.drawPath(pp)
            fg = QColor(k) if n else QColor(SILVER["sub"] if L_ else "#8C96B4"); p.setPen(fg); p.drawText(pr, Qt.AlignCenter, t)
            self._chiphits.append((QRectF(pr.x(), pr.y() + 0, pr.width(), pr.height()), g, kind)); x0 += tw + 6
        # ---- بطاقات المداومين (عمودان) — كلهم، بلا تقليب
        area = QRectF(r.x() + m["pad"], cy + m["chips"], r.width() - 2 * m["pad"], 0)
        cwd = (area.width() - m["gap"]) / 2; ins = [i for i in g["cards"] if i.get("state") == "in"]
        for k, it in enumerate(ins):
            rr, cc = divmod(k, 2); x = area.right() - (cc + 1) * cwd - cc * m["gap"] if rtl else area.x() + cc * (cwd + m["gap"])
            cr = QRectF(x, area.y() + rr * (m["card"] + m["gap"]), cwd, m["card"])
            if cr.bottom() < 0 or cr.top() > self.height():
                continue
            self._card(p, cr, it, now, col, rtl, not L_); self._hits.append((cr, it))
            if self._flashing(it):
                self._flash_ring(p, cr, 10)
        if not ins:
            er = QRectF(area.x(), area.y(), area.width(), m["card"] - 30); ep = QPainterPath(); ep.addRoundedRect(er, 10, 10)
            p.setPen(QPen(QColor(SILVER["line"]) if L_ else QColor(255, 255, 255, 40), 1, Qt.DashLine)); p.setBrush(Qt.NoBrush); p.drawPath(ep)
            p.setPen(sub); self._font(p, 12); p.drawText(er, Qt.AlignCenter, T("لا أحد مداوم الآن"))

    def _column(self, p, r, g, m, now, rtl, dark, step):
        col = QColor(g["color"]); total = max(1, g["total"]); pct = g["now"] / total
        if self.big:
            hr = QRectF(r.x(), r.y(), r.width(), m["head"] - 14)
            gr = QLinearGradient(hr.topLeft(), hr.topRight()); gr.setColorAt(0, col); c2 = QColor(col); c2.setAlpha(205); gr.setColorAt(1, c2)
            path = QPainterPath(); path.addRoundedRect(hr, 14, 14); p.fillPath(path, gr)
            p.setPen(QColor("#FFFFFF")); self._font(p, 17); al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
            tr = QRectF(hr.x() + (66 if rtl else 14), hr.y() + 3, hr.width() - 80, 26)
            p.drawText(tr, al, str(g["name"]))
            self._font(p, 12); p.setPen(QColor(255, 255, 255, 235))
            p.drawText(tr.translated(0, 24), al, T("%d مداومين الآن من %d") % (g["now"], g["total"]))
            bw = 46; bx = self._sx(hr, hr.width() - bw - 12, bw, rtl); br = QRectF(bx, hr.y() + 6, bw, hr.height() - 12)
            ci = self.cam_of(g)
            if ci:                                                      # 100.42.0: زر الكاميرا جنب عدد «الآن»
                cw_ = self.cam_width(ci); self.cam_pill(p, QRectF(self._sx(hr, hr.width() - bw - 20 - cw_, cw_, rtl), hr.y() + (hr.height() - 24) / 2, cw_, 24), g, ci, rtl)
            bp = QPainterPath(); bp.addRoundedRect(br, 11, 11); p.fillPath(bp, QColor(255, 255, 255, 56))
            p.setPen(QColor("#FFFFFF")); self._font(p, 20); p.drawText(QRectF(br.x(), br.y() - 2, bw, 26), Qt.AlignCenter, str(g["now"]))
            self._font(p, 10); p.drawText(QRectF(br.x(), br.bottom() - 16, bw, 14), Qt.AlignCenter, T("الآن"))
            bar = QRectF(r.x() + 4, hr.bottom() + 5, r.width() - 8, 5)
            top = hr.bottom() + 14
        else:
            path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 12, 12)
            p.fillPath(path, QColor(255, 255, 255, 9)); p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(255, 255, 255, 26), 1)); p.drawPath(path)
            p.save(); p.setClipPath(path); p.fillRect(QRectF(r.x(), r.y(), r.width(), 3), col); p.restore()
            y = r.y() + 7; x0 = 10
            p.setPen(Qt.NoPen); p.setBrush(col); dx = self._sx(r, x0, 9, rtl); p.drawEllipse(QRectF(dx, y + 5, 9, 9)); x0 += 16
            f = self._font(p, 15); fm = QFontMetricsF(f); chip = T("%d مداومين") % g["now"]; of = T("من %d") % g["total"]; pc = "%d%%" % round(pct * 100)
            f2 = QFont(f); f2.setPixelSize(12); fm2 = QFontMetricsF(f2); cwid = fm2.horizontalAdvance(chip) + 16; ow = fm2.horizontalAdvance(of) + 4; pw = fm2.horizontalAdvance(pc) + 6
            ci = self.cam_of(g); camw = self.cam_width(ci) + 8 if ci else 0     # 100.42.0
            room = r.width() - x0 - cwid - ow - pw - 70 - camw
            name = fm.elidedText(str(g["name"]), Qt.ElideRight, max(40, room)); nw = fm.horizontalAdvance(name) + 2
            p.setPen(QColor("#FFFFFF")); p.drawText(QRectF(self._sx(r, x0, nw, rtl), y, nw, 20), Qt.AlignCenter, name); x0 += nw + 8
            cr = QRectF(self._sx(r, x0, cwid, rtl), y + 1, cwid, 18); cp = QPainterPath(); cp.addRoundedRect(cr, 6, 6); p.fillPath(cp, col)
            p.setFont(f2); p.setPen(QColor("#0B1736")); p.drawText(cr, Qt.AlignCenter, chip); x0 += cwid + 6
            p.setPen(QColor("#AEB6D3")); p.drawText(QRectF(self._sx(r, x0, ow, rtl), y, ow, 20), Qt.AlignCenter, of); x0 += ow + 8
            p.setPen(QColor("#C9D0EA")); p.drawText(QRectF(self._sx(r, r.width() - pw - 8, pw, rtl), y, pw, 20), Qt.AlignCenter, pc)
            if ci:
                cw_ = camw - 8; self.cam_pill(p, QRectF(self._sx(r, x0, cw_, rtl), y - 1, cw_, 22), g, ci, rtl); x0 += camw
            bwid = max(0.0, r.width() - x0 - pw - 16); bar = QRectF(self._sx(r, x0, bwid, rtl), y + 8, bwid, 5)
            top = r.y() + m["head"] + 4
        if bar.width() > 12:
            bp = QPainterPath(); bp.addRoundedRect(bar, 2.5, 2.5); p.fillPath(bp, QColor(255, 255, 255, 26) if dark and not self.big else QColor("#334155" if dark else "#E6E2D8"))
            fw = bar.width() * min(1.0, pct)
            if fw > 0:
                fp = QPainterPath(); fp.addRoundedRect(QRectF(bar.right() - fw, bar.y(), fw, bar.height()) if rtl else QRectF(bar.x(), bar.y(), fw, bar.height()), 2.5, 2.5); p.fillPath(fp, col)
        # ---- البطاقات (عمودان داخل القسم)
        pad = 0 if self.big else 8; gap = m["gap"]; foot = m["foot"] if (self.big and g["absent"]) else 0
        area = QRectF(r.x() + pad, top, r.width() - 2 * pad, r.bottom() - top - (pad if not self.big else 0) - foot)
        rows = max(1, int((area.height() + gap) // (m["card"] + gap))); per = rows * 2
        ch = min((area.height() - gap * (rows - 1)) / rows, m["card"] * 1.16); cwd = (area.width() - gap) / 2
        cards = g["cards"]; pages = max(1, -(-len(cards) // per)); pg = step % pages
        vis = cards[pg * per:(pg + 1) * per]
        for k in range(per):
            rr, cc = divmod(k, 2); x = area.right() - (cc + 1) * cwd - cc * gap if rtl else area.x() + cc * (cwd + gap)
            cr = QRectF(x, area.y() + rr * (ch + gap), cwd, ch)
            if k < len(vis):
                self._card(p, cr, vis[k], now, col, rtl, dark); self._hits.append((cr, vis[k]))
                if self._flashing(vis[k]):
                    self._flash_ring(p, cr, 14 if self.big else 10)
            elif k == len(vis) and not self.big and g["total"] - g["now"] > 0 and pages == 1:
                pth = QPainterPath(); pth.addRoundedRect(cr.adjusted(.5, .5, -.5, -.5), 10, 10); pen = QPen(QColor(255, 255, 255, 34), 1, Qt.DashLine); p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawPath(pth)
                p.setPen(QColor(255, 255, 255, 120)); self._font(p, 12.5); p.drawText(cr, Qt.AlignCenter, T("غير موجودين الآن: %d") % (g["total"] - g["now"]))
        if pages > 1:                                                   # نقاط صفحات القسم
            n = min(pages, 8); w = n * 10; x = r.center().x() - w / 2; y = area.bottom() + (2 if self.big else 1)
            for k in range(n):
                p.setPen(Qt.NoPen); p.setBrush(col if k == pg % n else QColor(148, 163, 184, 110)); p.drawEllipse(QRectF(x + k * 10, y, 5, 5))
        if foot:
            self._absent(p, QRectF(r.x(), r.bottom() - foot + 8, r.width(), foot - 8), g, rtl, dark)

    def _absent(self, p, r, g, rtl, dark):
        path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 12, 12); p.fillPath(path, QColor("#111827" if dark else "#FFFFFF"))
        p.setPen(QPen(QColor("#475569" if dark else "#D8D2C2"), 1.2, Qt.DashLine)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter; ar = (Qt.AlignLeft if rtl else Qt.AlignRight) | Qt.AlignVCenter
        self._font(p, 12); p.setPen(QColor("#94A3B8" if dark else "#8A8FA3")); ab = g["absent"]
        p.drawText(QRectF(r.x() + 12, r.y() + 3, r.width() - 24, 18), al, T("لم يحضروا (%d)") % len(ab))
        y = r.y() + 22; show = ab[:1] if len(ab) > 1 else ab[:1]
        for i in show:
            txt, c = self._status(i)
            self._font(p, 13); p.setPen(QColor("#E2E8F0" if dark else "#141B3A")); nm = self._name(i.get("name")) + (" +%d" % (len(ab) - 1) if len(ab) > 1 else "")
            p.drawText(QRectF(r.x() + 12, y, r.width() - 24, 20), al, nm)
            self._font(p, 11.5); p.setPen(QColor(c)); p.drawText(QRectF(r.x() + 12, y, r.width() - 24, 20), ar, txt)

    # ------------------------------------------------------------ الدائرة العدّادة
    def _ring(self, p, c, R, w, i, now, col, dark, sub_px, big_px, full_sub):
        on = i.get("state") == "in"; sec = L.live_seconds(i, now) if on else float(i.get("today_sec") or 0)
        req = float(i.get("day_req") or 0) * 3600.0; pct = max(0.0, min(1.0, sec / req)) if req else 0.0
        over = bool(i.get("month_over")); done = bool(i.get("day_done"))
        k = QColor(RED if over else (GREY if not on else col))
        if not on and done:
            pct = 1.0
        light = (self.big and not dark) or (self.light and not dark)
        p.setPen(Qt.NoPen); p.setBrush(QColor("#F8FAFC") if light else QColor(255, 255, 255, 10)); p.drawEllipse(c, R + w * .9, R + w * .9)
        tick = QColor("#CBD5E1") if light else QColor(255, 255, 255, 70)
        for j in range(12):
            a = math.radians(j * 30); o = R + w * .85; n = o - (w * .55 if j % 3 == 0 else w * .34)
            p.setPen(QPen(tick, 1.5 if j % 3 == 0 else 1)); p.drawLine(QPointF(c.x() + o * math.sin(a), c.y() - o * math.cos(a)), QPointF(c.x() + n * math.sin(a), c.y() - n * math.cos(a)))
        box = QRectF(c.x() - R, c.y() - R, 2 * R, 2 * R)
        p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor("#EEF0F5") if light else QColor(255, 255, 255, 30), w)); p.drawEllipse(box)
        if pct > 0:
            if on and not over:
                cg = QConicalGradient(c, 90); cg.setColorAt(0, QColor("#F3D98B")); cg.setColorAt(max(.02, 1 - pct * .5), k); cg.setColorAt(max(.01, 1 - pct), k); cg.setColorAt(1, QColor("#F3D98B"))
                pen = QPen(cg, w)
            else:
                pen = QPen(k, w)
            pen.setCapStyle(Qt.RoundCap); p.setPen(pen); p.drawArc(box, 90 * 16, -int(pct * 360 * 16))
            if on:
                a = math.radians(pct * 360); h = QPointF(c.x() + R * math.sin(a), c.y() - R * math.cos(a))
                glow = QColor(k); glow.setAlpha(80); p.setPen(Qt.NoPen); p.setBrush(glow); p.drawEllipse(h, w * .95, w * .95)
                p.setBrush(QColor("#FFFFFF")); p.setPen(QPen(k, max(1.2, w * .28))); p.drawEllipse(h, w * .58, w * .58)
        blink = over and int(now.timestamp() * 2) % 2 == 0
        ink = QColor("#FF6B7A" if blink else ("#0F172A" if light else "#FFFFFF"))
        if i.get("state") in ("in", "left"):
            big = L.fmt_hms(sec, on)
        else:
            big = "--:--"
        self._font(p, big_px); p.setPen(ink); p.setLayoutDirection(Qt.LeftToRight)
        p.drawText(QRectF(c.x() - R, c.y() - big_px * .95, 2 * R, big_px * 1.3), Qt.AlignCenter, big); p.setLayoutDirection(Qt.LayoutDirectionAuto)
        if not on and done:
            sub = T("اكتمل الدوام") if full_sub else T("اكتمل")
        elif req:
            sub = ("%d%% " % int(pct * 100) + T("من %g س") % (req / 3600.0)) if full_sub else "%d%%" % int(pct * 100)
        else:
            sub = ""
        self._font(p, sub_px); p.setPen(k if (on or done) else QColor(GREY)); p.drawText(QRectF(c.x() - R, c.y() + big_px * .32, 2 * R, sub_px * 1.5), Qt.AlignCenter, sub)

    def _badge(self, p, r, label, value, kind, rtl, dark, stacked):
        """kind: in (أخضر) · out (برتقالي) · wait (منقّط رمادي)."""
        light = (self.big and not dark) or (self.light and not dark)
        if kind == "in":
            bg, bd, fg = (QColor("#ECFDF5"), QColor("#86EFAC"), QColor("#047857")) if light else (QColor(16, 185, 129, 42), QColor(74, 222, 128, 150), QColor("#86EFAC"))
        elif kind == "out":
            bg, bd, fg = (QColor("#FFF7ED"), QColor("#FDBA74"), QColor("#C2410C")) if light else (QColor(249, 115, 22, 42), QColor(253, 186, 116, 160), QColor("#FDBA74"))
        else:
            bg, bd, fg = (QColor("#F8FAFC"), QColor("#CBD5E1"), QColor("#94A3B8")) if light else (QColor(0, 0, 0, 0), QColor(255, 255, 255, 70), QColor(255, 255, 255, 120))
        path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 7, 7); p.fillPath(path, bg)
        p.setPen(QPen(bd, 1.2, Qt.DashLine if kind == "wait" else Qt.SolidLine)); p.setBrush(Qt.NoBrush); p.drawPath(path); p.setPen(fg)
        if stacked:                                                     # الكبير: العنوان فوق والوقت تحت
            self._font(p, 10.5); p.drawText(QRectF(r.x(), r.y() + 2, r.width(), 14), Qt.AlignCenter, label)
            self._font(p, 14 if kind != "wait" else 12); p.setLayoutDirection(Qt.LeftToRight); p.drawText(QRectF(r.x(), r.y() + 15, r.width(), 19), Qt.AlignCenter, value); p.setLayoutDirection(Qt.LayoutDirectionAuto)
        else:
            f1 = QFont(fonts.family()); f1.setPixelSize(10); f1.setBold(True); f2 = QFont(f1); f2.setPixelSize(12)
            if QFontMetricsF(f1).horizontalAdvance(label) + QFontMetricsF(f2).horizontalAdvance(value) + 16 > r.width():
                self._font(p, 12); p.setLayoutDirection(Qt.LeftToRight); p.drawText(r, Qt.AlignCenter, value)   # 100.50.1: ضيّق ← الوقت بس
                p.setLayoutDirection(Qt.LayoutDirectionAuto); return
            self._font(p, 10); p.drawText(r.adjusted(6, 0, -6, 0), (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter, label)
            self._font(p, 12); p.setLayoutDirection(Qt.LeftToRight); p.drawText(r.adjusted(6, 0, -6, 0), (Qt.AlignLeft if rtl else Qt.AlignRight) | Qt.AlignVCenter, value); p.setLayoutDirection(Qt.LayoutDirectionAuto)

    def _times(self, i):
        first, last = i.get("first"), i.get("last")
        tin = first.strftime("%H:%M") if first is not None else "—"
        if i.get("state") == "left" and last is not None:
            return tin, last.strftime("%H:%M"), "out"
        return tin, (T("لم يخرج") if self.big else "—"), "wait"

    def _card(self, p, r, i, now, col, rtl, dark):
        txt, sc = self._status(i); left = i.get("state") != "in"; hov = i is self._hover
        tin, tout, okind = self._times(i); al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
        path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 14 if self.big else 10, 14 if self.big else 10)
        p.save()
        if self.big:
            bg = QColor(("#0B1220" if left else "#111827") if dark else ("#F8FAFC" if left else "#FFFFFF"))
            p.fillPath(path, bg); p.setPen(QPen(QColor(GOLD) if hov else QColor("#334155" if dark else "#E9E6DE"), 1.2 if hov else 1)); p.setBrush(Qt.NoBrush); p.drawPath(path)
            p.save(); p.setClipPath(path); p.fillRect(QRectF(r.x(), r.y(), r.width(), 4), col); p.restore()
            pad = 10; av = 32; ax = self._sx(r, pad, av, rtl); ar = QRectF(ax, r.y() + 12, av, av)
            ac = QColor(AVATARS[int(i.get("id") or 0) % len(AVATARS)]) if not left else QColor(GREY)
            p.setPen(Qt.NoPen); p.setBrush(ac); p.drawEllipse(ar); p.setPen(QColor("#FFFFFF")); self._font(p, 11); p.drawText(ar, Qt.AlignCenter, initials(i.get("name")))
            p.setBrush(QColor(sc)); p.setPen(QPen(bg, 2)); p.drawEllipse(QPointF(ar.left() + 4 if rtl else ar.right() - 4, ar.bottom() - 4), 5, 5)
            tw = r.width() - 2 * pad - av - 8; tx = r.x() + pad if rtl else ar.right() + 8
            f = self._font(p, 14.5); p.setPen(QColor(("#94A3B8" if left else "#F1F5F9") if dark else ("#64748B" if left else "#141B3A")))
            p.drawText(QRectF(tx, r.y() + 9, tw, 22), al, QFontMetricsF(f).elidedText(self._name(i.get("name")), Qt.ElideRight, tw))
            self._font(p, 11.5); p.setPen(QColor(sc)); p.drawText(QRectF(tx, r.y() + 29, tw, 17), al, "● " + txt)
            bh = 36; by = r.bottom() - bh - 8
            R = max(26.0, min((by - (r.y() + 50)) / 2 - 9, r.width() * .30)); c = QPointF(r.center().x(), r.y() + 50 + (by - r.y() - 50) / 2)
            self._ring(p, c, R, max(5.0, R * .17), i, now, col, dark, max(9, R * .21), max(12, R * .36), True)
            bw = (r.width() - 2 * 9 - 6) / 2
            b1 = QRectF(self._sx(r, 9, bw, rtl), by, bw, bh); b2 = QRectF(self._sx(r, 9 + bw + 6, bw, rtl), by, bw, bh)
            self._badge(p, b1, T("الدخول"), tin, "in" if i.get("first") is not None else "wait", rtl, dark, True)
            self._badge(p, b2, T("الخروج"), tout, okind, rtl, dark, True)
        else:
            if left and self.opts.get("left", "dim") == "dim":
                p.setOpacity(.74)
            lt = self.light and not dark                                # 100.50.1: بطاقة فاتحة (الرمادي الفضي)
            if lt:
                p.fillPath(path, QColor(SILVER["card"])); p.setPen(QPen(QColor("#D9B14F") if hov else QColor(SILVER["line"]), 1.3 if hov else 1))
            else:
                p.fillPath(path, QColor(255, 255, 255, 14)); p.setPen(QPen(QColor("#FFE08A") if hov else QColor(255, 255, 255, 46), 1))
            p.setBrush(Qt.NoBrush); p.drawPath(path)
            f = self._font(p, 13.5); p.setPen(QColor(SILVER["ink"] if lt else "#FFFFFF")); nr = QRectF(r.x() + 8, r.y() + 4, r.width() - 16, 20)
            p.drawText(nr, Qt.AlignCenter, QFontMetricsF(f).elidedText(self._name(i.get("name")), Qt.ElideRight, nr.width()))
            body = QRectF(r.x() + 6, r.y() + 25, r.width() - 12, r.height() - 30)
            R = max(20.0, min(body.height() / 2 - 5, 30.0)); c = QPointF(self._sx(body, 4, 2 * R + 8, rtl) + R + 4, body.center().y())
            self._ring(p, c, R, max(4.0, R * .2), i, now, col, not lt, max(8, R * .27), max(9.5, R * .36), False)
            sw = body.width() - (2 * R + 18); sx = body.x() if rtl else body.right() - sw
            bh = min(19.0, (body.height() - 18) / 2 - 2); y = body.center().y() - (16 + 2 * bh + 5) / 2
            self._font(p, 10.5); p.setPen(QColor(sc if (sc != GREEN or lt) else "#4ADE80")); p.drawText(QRectF(sx, y, sw, 15), Qt.AlignCenter, "● " + txt)
            self._badge(p, QRectF(sx, y + 17, sw, bh), _io("دخول"), tin, "in" if i.get("first") is not None else "wait", rtl, not lt, False)
            self._badge(p, QRectF(sx, y + 20 + bh, sw, bh), _io("خروج"), tout, okind, rtl, not lt, False)
        p.restore()
