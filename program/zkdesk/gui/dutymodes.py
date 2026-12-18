"""100.41.0 — طرق عرض إضافية للوحة «المداومون الآن» (اختيارية من الإعدادات ← الشاشة الرئيسية).

الشكل الحالي (100.40.0) يبقى كما هو والافتراضي. هنا:
• ScrollBoard «صفحة وحدة بتتمرّر»: نفس بطاقات 100.40.0 (الدائرة العدّادة)، كل الأقسام تحت بعض، تمرير بعجلة الماوس، طي القسم بكبسة.
• TilesBoard «مربعات الأقسام»: مربع لكل قسم (متصل / نقص / لا أحد الآن، العدد، شريط، دوائر الأسماء) — كبسة تفتح أسماءه.
• TableBoard «قائمة مختصرة»: جدول الاسم، القسم، دخل، خرج، الساعات لحد هلق، الحالة.
• FacesBoard «صور ودوائر»: سطر لكل قسم ودائرة لكل موظف (المداوم مضيء والغايب باهت).
• DeptStrip: شريط الأقسام فوق الأسماء بنقطة حية (أخضر فيه حدا / رمادي ما فيه) — كبسة بتفلتر.

كلها مرسومة يدوياً (QPainter) وترسم الظاهر على الشاشة فقط، فتبقى سريعة مع 1500 موظف وأكثر. البيانات من الذاكرة (liveboard)."""
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import liveboard as L
from ..i18n import T
from . import fonts
from .deptduty import AMBER, AVATARS, GREY, DeptBoard, initials, status

ON_COLOR, OFF_COLOR = "#22C55E", "#64748B"
SIZE = {"S": 0.86, "M": 1.0, "L": 1.22}


def _f(px, bold=True):
    f = QFont(fonts.family()); f.setPixelSize(max(8, int(round(px)))); f.setBold(bold); return f


# ---------------------------------------------------------------- ترتيب وفلترة (بلا واجهة: تُختبر وحدها)
def _first_key(i):
    f = i.get("first")
    return f.timestamp() if f is not None else 9e18


def sort_people(lst, how):
    if how == "in":
        lst.sort(key=_first_key)
    elif how == "name":
        lst.sort(key=lambda i: str(i.get("name") or ""))
    elif how == "status":
        order = {"in": 0, "left": 1, "none": 2, "leave": 3, "off": 4}
        lst.sort(key=lambda i: (order.get(i.get("state"), 5), -L.live_seconds(i)))
    elif how == "late":
        lst.sort(key=lambda i: (-int(i.get("late") or 0), _first_key(i)))
    return lst


def arrange_groups(groups, opts, new=False):
    """يطبّق خيارات الإعدادات على أقسام deptduty.group(). بالخيارات الافتراضية لا يغيّر شيئاً (نفس الترتيب والمحتوى)."""
    o = opts or {}
    out = list(groups)
    pick = [str(x) for x in (o.get("depts") or [])]
    if pick:
        out = [g for g in out if str(g["name"]) in pick]
    for g in out:
        if o.get("left") == "hide":
            g["cards"] = [i for i in g["cards"] if i.get("state") != "left"]
        if new and not o.get("leave"):
            g["absent"] = [i for i in g["absent"] if i.get("state") not in ("leave", "off")]
        if o.get("sort", "hours") != "hours":
            sort_people(g["cards"], o["sort"]); sort_people(g["absent"], o["sort"])
    if o.get("empty") == "hide":
        out = [g for g in out if g["now"] > 0]
    how = o.get("order", "total")
    if how == "now":
        out.sort(key=lambda g: (-g["now"], str(g["name"])))
    elif how == "name":
        out.sort(key=lambda g: str(g["name"]))
    elif how == "low":
        out.sort(key=lambda g: (g["now"] / max(1, g["total"]), str(g["name"])))
    return out


def dept_state(g, members=None):
    """(النص، اللون) لحالة القسم: لا أحد الآن / نقص / متصل."""
    if g["now"] <= 0:
        return T("لا أحد الآن"), OFF_COLOR
    away = sum(1 for i in (members or []) if i.get("state") in ("leave", "off"))
    expected = max(1, g["total"] - away)
    return (T("متصل"), ON_COLOR) if g["now"] >= max(1, round(expected * 0.7)) else (T("نقص"), AMBER)


def strip_counts(items, opts=None):
    """[(القسم، المداومون، المجموع)] لشريط الأقسام بنفس ترتيب اللوحة."""
    from .deptduty import group
    gs = arrange_groups(group(list(items or [])), dict(opts or {}, left="dim", sort="hours", empty="grey"))
    return [(g["name"], g["now"], g["total"]) for g in gs]


def under_text(i, how):
    if how == "in":
        f = i.get("first")
        return (T("دخل %s") % f.strftime("%H:%M")) if f is not None else status(i)[0]
    if how == "dept":
        return str(i.get("dept") or "")
    if how == "code":
        return "#%s" % (i.get("code") or "")
    if how == "none":
        return ""
    txt = status(i)[0]
    f = i.get("first")
    return txt + ((" · " + f.strftime("%H:%M")) if f is not None and i.get("state") == "in" else "")


# 100.53.0: اللوحة صارت رمادي فضي فاتح (100.50.1) والطرق الجديدة كانت بترسم أبيض فوقه فما بتنقرا.
# _col بيرجّع لون النسخة الكحلية كما هو، وبالفاتح لون مقابل مقروء (نفس ألوان SILVER بلوحة الأقسام).
_LIGHT = {"#FFFFFF": "#0D1834", "#E6ECFA": "#0D1834", "#AEB6D3": "#5B6B82", "#C9D0EA": "#5B6B82", "#9FB0D4": "#5B6B82",
          "#8E9AB8": "#8391A6", "#64748B": "#94A3B8", "#5FF0A0": "#15803D", "#86EFAC": "#15803D", "#FDBA74": "#C2410C",
          "#0C1A3C": "#F4F6F9", "#0F2050": "#F4F6F9", "#FF9AA5": "#BE123C", "#7DFFB5": "#15803D", "#FFD27A": "#B45309",
          "#FFE08A": "#9A7414", "#FFE9A8": "#8A6410"}


def light_col(light, c):
    if isinstance(c, tuple):
        if not light:
            return QColor(*c)
        a = c[3]
        return QColor("#C9D2DF") if a >= 26 else QColor("#F4F6F9" if a >= 10 else "#EEF1F6")
    return QColor(_LIGHT.get(c, c) if light else c)


# ---------------------------------------------------------------- شريط الأقسام
class DeptStrip(QWidget):
    """كبسولة لكل قسم: نقطة حية (أخضر فيه مداومين / رمادي ما فيه) و«المبيعات 12/14». كبسة = فلترة، كبسة ثانية = الكل."""
    picked = Signal(object)

    def __init__(self):
        super().__init__(); self.rows = []; self.sel = None; self.off = 0.0; self._hits = []; self.setMouseTracking(True)
        self.setFixedHeight(30); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self._hover = None; self.light = False

    def _col(self, c):
        return light_col(self.light, c)

    def set_rows(self, rows, sel=None):
        self.rows = list(rows); self.sel = sel; self.update()

    def _chips(self):
        f = _f(12); fm = QFontMetricsF(f); tot_n = sum(r[1] for r in self.rows); tot = sum(r[2] for r in self.rows)
        out = [(None, T("كل الأقسام") + "  %d/%d" % (tot_n, tot), tot_n > 0)]
        out += [(n, "%s  %d/%d" % (n, now, t), now > 0) for n, now, t in self.rows]
        return [(k, s, on, fm.horizontalAdvance(s) + 34) for k, s, on in out]

    def wheelEvent(self, e):
        d = e.angleDelta().y() or e.angleDelta().x()
        self.off = max(0.0, self.off - d / 2.0); self.update()

    def mouseMoveEvent(self, e):
        h = next((k for r, k in self._hits if r.contains(e.position())), "__none__")
        if h != self._hover:
            self._hover = h; self.setCursor(Qt.PointingHandCursor if h != "__none__" else Qt.ArrowCursor); self.update()

    def leaveEvent(self, e):
        self._hover = None; self.update(); super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        for r, k in self._hits:
            if r.contains(e.position()):
                self.sel = None if (k is None or k == self.sel) else k; self.picked.emit(self.sel); self.update(); return

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); rtl = self.layoutDirection() == Qt.RightToLeft
        chips = self._chips(); W = self.width(); full = sum(c[3] for c in chips) + 6 * (len(chips) - 1)
        self.off = max(0.0, min(self.off, max(0.0, full - W))); x = -self.off; self._hits = []; p.setFont(_f(12))
        for k, s, on, w in chips:
            r = QRectF(W - x - w if rtl else x, 2, w, 26); x += w + 6
            if r.right() < 0 or r.left() > W:
                continue
            sel = k == self.sel or (k is None and self.sel is None)
            path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 13, 13)
            if sel:
                p.fillPath(path, QColor("#E9C46A")); ink = QColor("#16224D")
            else:
                p.fillPath(path, self._col((255, 255, 255, 22 if self._hover == k else 12))); ink = self._col("#E6ECFA" if on or k is None else "#8E9AB8")
                p.setPen(QPen(self._col((255, 255, 255, 40)), 1)); p.setBrush(Qt.NoBrush); p.drawPath(path)
            dot = QPointF(r.right() - 13 if rtl else r.left() + 13, r.center().y())
            if k is not None:
                if on:
                    g = QColor(ON_COLOR); g.setAlpha(70); p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(dot, 6, 6)
                p.setPen(Qt.NoPen); p.setBrush(QColor(ON_COLOR if on else OFF_COLOR)); p.drawEllipse(dot, 3.6, 3.6)
            p.setPen(ink); tr = r.adjusted(8, 0, -22, 0) if rtl else r.adjusted(22, 0, -8, 0)
            if k is None:
                tr = r.adjusted(10, 0, -10, 0)
            p.drawText(tr, Qt.AlignCenter, s); self._hits.append((r, k))
        p.end()


# ---------------------------------------------------------------- الأساس: لوحة مرسومة تتمرّر
class _Board(DeptBoard):
    """أساس الطرق الجديدة: تمرير عمودي بالعجلة وشريط تمرير رفيع، ورسم الظاهر فقط. يرث من لوحة الأقسام
    (نفس الخطوط والألوان وبطاقة 100.40.0 ونفس إشارة clicked/summary)."""
    hint = ""

    def __init__(self):
        super().__init__(False); self.off = 0.0; self.content = 0.0; self.items_all = []; self._heads = []
        self.collapsed = set(); self._drag = None; self.photos = {}; self._tipw = None; self._tipkey = None; self.tab_in = True
        self.setMinimumHeight(120)

    # -- بيانات
    def set_items(self, items, shown=None):
        from .deptduty import group
        self.items_all = list(items or [])
        self.tab_in = shown is None or all(i.get("state") in ("in", "left") for i in shown)
        gs = group(self.items_all, shown)
        if self.arrange is not None:
            gs = self.arrange(gs)
        by = {}
        for i in self.items_all:
            by.setdefault(i.get("dept") or T("بلا قسم"), []).append(i)
        for g in gs:
            g["members"] = by.get(g["name"], [])
        self.groups = gs; self._relayout(); self.update()
        n = sum(g["now"] for g in self.groups)
        self.summary.emit(T("%d أقسام · %d مداومين الآن") % (len(self.groups), n))

    def _col(self, c):
        return light_col(self.light, c)

    def _k(self):
        return SIZE.get(self.opts.get("size", "M"), 1.0)

    def _relayout(self):
        self.content = 0.0

    def resizeEvent(self, e):
        self._relayout(); super().resizeEvent(e)

    def _clamp(self):
        self.off = max(0.0, min(self.off, max(0.0, self.content - self.height())))

    # -- تفاعل
    def wheelEvent(self, e):
        self.off -= e.angleDelta().y() * 0.75; self._clamp(); self._hover = None; self.update()

    def _bar(self):
        H = self.height()
        if self.content <= H + 1:
            return None, None
        # 100.53.0: الشريط كان 5px وشبه شفاف (ما بيبان على الخلفية الفاتحة) — صار 10px بمسار ظاهر ومقبض ذهبي
        rtl = self.layoutDirection() == Qt.RightToLeft; bw = 10; x = 1 if rtl else self.width() - bw - 1
        track = QRectF(x, 2, bw, H - 4); hh = max(40.0, track.height() * H / self.content)
        y = track.y() + (track.height() - hh) * (self.off / max(1.0, self.content - H))
        return track, QRectF(x, y, bw, hh)

    def mousePressEvent(self, e):
        track, knob = self._bar()
        if track is not None and track.adjusted(-4, 0, 4, 0).contains(e.position()):
            self._drag = (e.position().y(), self.off) if knob.contains(e.position()) else None
            if self._drag is None:                                     # كبسة على المسار = قفزة لمكانها
                self.off = (e.position().y() - track.y()) / track.height() * self.content - self.height() / 2; self._clamp(); self.update()
                self._drag = (e.position().y(), self.off)
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            y0, o0 = self._drag; H = self.height()
            self.off = o0 + (e.position().y() - y0) * self.content / max(1.0, H); self._clamp(); self.update(); return
        if self._cam_hover(e.position()):                              # 100.42.0
            return
        it = self._at(e.position()); head = self._head_at(e.position())
        if it is not self._hover or head is not None:
            self._hover = it; self.update()
        self.setCursor(Qt.PointingHandCursor if (it is not None or head is not None) else Qt.ArrowCursor)

    def _head_at(self, pos):
        return next((k for r, k in self._heads if r.contains(pos)), None)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None; return
        if e.button() != Qt.LeftButton:
            return
        g = self._cam_at(e.position())                                  # 100.42.0: زر الكاميرا قبل أي شي
        if g is not None:
            self.cam_clicked.emit({"id": g.get("id"), "name": g.get("name"), "now": g.get("now", 0), "total": g.get("total", 0)}); return
        it = self._at(e.position())
        if it is not None:
            self.clicked.emit(it); return
        k = self._head_at(e.position())
        if k is not None:
            self.toggle(k)

    def toggle(self, key):
        if not self.opts.get("collapse", True):
            return
        self.collapsed.symmetric_difference_update({key}); self._relayout(); self._clamp(); self.update()

    def leaveEvent(self, e):
        super().leaveEvent(e); self._sync_tip()

    def hideEvent(self, e):
        if self._tipw is not None:
            self._tipw.hide()
        super().hideEvent(e)

    # -- رسم مشترك
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        p.setLayoutDirection(Qt.LayoutDirectionAuto)
        rtl = self.layoutDirection() == Qt.RightToLeft; now = datetime.now(); self._hits, self._heads, self._camhits = [], [], []
        if not self.groups:
            p.setPen(self._col("#9FB0D4")); p.setFont(_f(14, False))
            p.drawText(QRectF(self.rect()), Qt.AlignCenter, T("لا أحد على رأس العمل الآن")); p.end(); self._sync_tip(); return
        self._clamp()
        try:
            self._paint(p, now, rtl)
        except Exception:                                                  # بيانات ناقصة لموظف لا تُخفي اللوحة
            pass
        track, knob = self._bar()
        if track is not None:
            p.setPen(Qt.NoPen); p.setBrush(QColor(148, 163, 184, 70)); p.drawRoundedRect(track, 5, 5)
            g = QLinearGradient(knob.topLeft(), knob.topRight()); g.setColorAt(0, QColor("#F0CF73" if self._drag else "#D9B14F")); g.setColorAt(1, QColor("#B8901F"))
            p.setPen(QPen(QColor("#9A7414"), 1)); p.setBrush(g); p.drawRoundedRect(knob.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        p.end(); self._sync_tip()

    def _paint(self, p, now, rtl):
        pass

    def _hit(self, r, item):
        """r بإحداثيات المحتوى ← يُسجَّل بإحداثيات الودجت (بعد التمرير)."""
        self._hits.append((r.translated(0, -self.off), item))

    def _avatar(self, p, r, i, on=True, ring=None):
        """دائرة الموظف: صورته (إذا مختارة وموجودة) أو الحرفان، بلون ثابت له."""
        pm = self.photos.get(i.get("id")) if self.opts.get("avatar") == "photo" else None
        p.save()
        if not on:
            p.setOpacity(.38)
        if pm is not None and not pm.isNull():
            pth = QPainterPath(); pth.addEllipse(r); p.setClipPath(pth); p.drawPixmap(r.toRect(), pm); p.setClipping(False)
        else:
            c = QColor(AVATARS[int(i.get("id") or 0) % len(AVATARS)]) if on else QColor("#334155")
            p.setPen(Qt.NoPen); p.setBrush(c); p.drawEllipse(r)
            p.setPen(QColor("#FFFFFF")); p.setFont(_f(max(8.0, r.height() * .36))); p.drawText(r, Qt.AlignCenter, initials(i.get("name")))
        if ring is not None:
            p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(ring), 1.6)); p.drawEllipse(r.adjusted(-1, -1, 1, 1))
        p.restore()

    def _ok_left(self, i):
        return i.get("state") != "left" or self.opts.get("left", "dim") == "normal"

    # -- مربع الساعة عند المرور (نفس DutyTip)
    def _sync_tip(self):
        it = self._hover if (self.underMouse() and self.isVisible()) else None
        if it is None:
            if self._tipw is not None and self._tipw.isVisible():
                self._tipw.hide()
            return
        r = next((r for r, x in self._hits if x is it), None)
        if r is None:
            return
        from .homecards import DutyTip
        if self._tipw is None:
            self._tipw = DutyTip(self.window())
        self._tipw.name_fmt = self.opts.get("name", "short")
        tl = self.mapToGlobal(r.topLeft().toPoint()); rtl = self.layoutDirection() == Qt.RightToLeft
        key = (id(it), tl.x(), tl.y())
        if key != self._tipkey or not self._tipw.isVisible():
            self._tipkey = key; self._tipw.show_for(it, QRectF(tl.x(), tl.y(), r.width(), r.height()), rtl)
        else:
            self._tipw.item = it


# ---------------------------------------------------------------- (b) صفحة وحدة بتتمرّر
class ScrollBoard(_Board):
    hint = "مرّر بالمؤشر للأعلى والأسفل · الضغط على اسم القسم يطويه"

    def _dims(self):
        k = self._k(); return 220 * k, 96 * k

    def _relayout(self):
        W = max(200.0, float(self.width())); cw0, ch = self._dims(); gap, pad = 8, 8
        ncol = max(1, int((W - 10 - 2 * pad + gap) // (cw0 + gap))); y = 0.0; self._lay = []
        for g in self.groups:
            n = len(g["cards"]) + (1 if (g["total"] - g["now"] > 0) else 0)
            closed = g["name"] in self.collapsed
            rows = 0 if closed else max(1, -(-n // ncol)) if n else 0
            h = 34 + (rows * (ch + gap) + pad if rows else 2)
            self._lay.append((g, y, h, ncol, rows)); y += h + 10
        self.content = max(0.0, y - 10)

    def _paint(self, p, now, rtl):
        W, H = self.width() - 10, self.height(); x0 = 10 if rtl else 0
        cw0, ch = self._dims(); gap, pad = 8, 8
        for g, y, h, ncol, rows in self._lay:
            if y - self.off > H or y + h - self.off < 0:
                continue
            r = QRectF(x0, y - self.off, W, h); col = QColor(g["color"])
            path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 12, 12)
            p.fillPath(path, self._col((255, 255, 255, 9))); p.setBrush(Qt.NoBrush); p.setPen(QPen(self._col((255, 255, 255, 26)), 1)); p.drawPath(path)
            p.save(); p.setClipPath(path); p.fillRect(QRectF(r.x(), r.y(), r.width(), 3), col); p.restore()
            self._head(p, QRectF(r.x(), r.y(), r.width(), 34), g, col, rtl)
            self._heads.append((QRectF(r.x(), r.y(), r.width(), 32), g["name"]))
            if not rows:
                continue
            area = QRectF(r.x() + pad, r.y() + 34, r.width() - 2 * pad, rows * (ch + gap))
            cw = (area.width() - gap * (ncol - 1)) / ncol
            first = max(0, int((self.off - (y + 34)) // (ch + gap))); last = min(rows, int((self.off + H - (y + 34)) // (ch + gap)) + 1)
            cards = g["cards"]
            for rr in range(first, last):
                for cc in range(ncol):
                    k = rr * ncol + cc; xx = area.right() - (cc + 1) * cw - cc * gap if rtl else area.x() + cc * (cw + gap)
                    cr = QRectF(xx, area.y() + rr * (ch + gap), cw, ch)
                    if k < len(cards):
                        it = cards[k]; self._card(p, cr, it, now, col, rtl, not self.light); self._hits.append((cr, it))
                        if self._flashing(it):
                            self._flash_ring(p, cr, 10)
                    elif k == len(cards) and g["total"] - g["now"] > 0:
                        pth = QPainterPath(); pth.addRoundedRect(cr.adjusted(.5, .5, -.5, -.5), 10, 10)
                        p.setPen(QPen(self._col((255, 255, 255, 34)), 1, Qt.DashLine)); p.setBrush(Qt.NoBrush); p.drawPath(pth)
                        p.setPen(self._col((255, 255, 255, 120))); self._font(p, 12.5); p.drawText(cr, Qt.AlignCenter, T("غير موجودين الآن: %d") % (g["total"] - g["now"]))

    def _head(self, p, r, g, col, rtl):
        """رأس القسم بنفس شكل 100.40.0 (نقطة، الاسم، «N مداومين»، «من N»، الشريط، النسبة) + سهم الطي."""
        pct = g["now"] / max(1, g["total"]); y = r.y() + 8; x0 = 10
        if self.opts.get("collapse", True):
            p.setPen(self._col("#C9D0EA")); self._font(p, 12); ar = "◂" if (g["name"] in self.collapsed and rtl) else ("▸" if g["name"] in self.collapsed else "▾")
            p.drawText(QRectF(self._sx(r, x0, 12, rtl), y, 12, 20), Qt.AlignCenter, ar); x0 += 18
        p.setPen(Qt.NoPen); p.setBrush(col); p.drawEllipse(QRectF(self._sx(r, x0, 9, rtl), y + 5, 9, 9)); x0 += 16
        f = self._font(p, 15); fm = QFontMetricsF(f); chip = T("%d مداومين") % g["now"]; of = T("من %d") % g["total"]; pc = "%d%%" % round(pct * 100)
        f2 = QFont(f); f2.setPixelSize(12); fm2 = QFontMetricsF(f2); cwid = fm2.horizontalAdvance(chip) + 16; ow = fm2.horizontalAdvance(of) + 4; pw = fm2.horizontalAdvance(pc) + 6
        ci = self.cam_of(g); camw = self.cam_width(ci) + 8 if ci else 0          # 100.42.0
        name = fm.elidedText(str(g["name"]), Qt.ElideRight, max(40, r.width() - x0 - cwid - ow - pw - 90 - camw)); nw = fm.horizontalAdvance(name) + 2
        p.setPen(self._col("#FFFFFF")); p.drawText(QRectF(self._sx(r, x0, nw, rtl), y, nw, 20), Qt.AlignCenter, name); x0 += nw + 8
        cr = QRectF(self._sx(r, x0, cwid, rtl), y + 1, cwid, 18); cp = QPainterPath(); cp.addRoundedRect(cr, 6, 6); p.fillPath(cp, col)
        p.setFont(f2); p.setPen(QColor("#0B1736")); p.drawText(cr, Qt.AlignCenter, chip); x0 += cwid + 6
        p.setPen(self._col("#AEB6D3")); p.drawText(QRectF(self._sx(r, x0, ow, rtl), y, ow, 20), Qt.AlignCenter, of); x0 += ow + 8
        p.setPen(self._col("#C9D0EA")); p.drawText(QRectF(self._sx(r, r.width() - pw - 8, pw, rtl), y, pw, 20), Qt.AlignCenter, pc)
        if ci:
            cw_ = camw - 8; self.cam_pill(p, QRectF(self._sx(r, x0, cw_, rtl), y - 1, cw_, 22), g, ci, rtl); x0 += camw
        bw = max(0.0, r.width() - x0 - pw - 16); bar = QRectF(self._sx(r, x0, bw, rtl), y + 8, bw, 5)
        if bar.width() > 12:
            bp = QPainterPath(); bp.addRoundedRect(bar, 2.5, 2.5); p.fillPath(bp, self._col((255, 255, 255, 26))); fw = bar.width() * min(1.0, pct)
            if fw > 0:
                fp = QPainterPath(); fp.addRoundedRect(QRectF(bar.right() - fw, bar.y(), fw, 5) if rtl else QRectF(bar.x(), bar.y(), fw, 5), 2.5, 2.5); p.fillPath(fp, col)


# ---------------------------------------------------------------- (c) مربعات الأقسام
class TilesBoard(_Board):
    hint = "الضغط على مربع القسم يعرض أسماءه"

    def __init__(self):
        super().__init__(); self.open = None

    def toggle(self, key):
        self.open = None if self.open == key else key; self._relayout(); self._clamp(); self.update()

    def _people(self, g):
        ppl = [i for i in g["cards"] if self._ok_left(i) or i.get("state") == "in"] + [i for i in g["cards"] if i.get("state") == "left" and not self._ok_left(i)]
        return ppl + list(g["absent"])

    def _relayout(self):
        k = self._k(); W = max(200.0, float(self.width() - 10)); gap = 10; tw0, th = 230 * k, 126 * k
        ncol = max(1, int((W + gap) // (tw0 + gap))); tw = (W - gap * (ncol - 1)) / ncol
        self._lay = []; y = 0.0; row = []
        pw0, ph = 196 * k, 48 * k

        def flush(row, y):
            for n, g in enumerate(row):
                self._lay.append(("tile", g, n, y, tw, th))
            y += th + gap
            og = next((g for g in row if g["name"] == self.open), None)
            if og is not None:
                ppl = self._people(og); pc = max(1, int((W - 24 + 8) // (pw0 + 8))); rows = max(1, -(-len(ppl) // pc))
                h = 40 + rows * (ph + 8) + 6
                self._lay.append(("panel", og, pc, y, W, h)); y += h + gap
            return y
        for g in self.groups:
            row.append(g)
            if len(row) == ncol:
                y = flush(row, y); row = []
        if row:
            y = flush(row, y)
        self._ncol = ncol; self.content = max(0.0, y - gap)

    def _paint(self, p, now, rtl):
        H = self.height(); W = self.width() - 10; x0 = 10 if rtl else 0; gap = 10; k = self._k()
        for kind, g, n, y, w, h in self._lay:
            if y - self.off > H or y + h - self.off < 0:
                continue
            if kind == "tile":
                x = x0 + W - (n + 1) * w - n * gap if rtl else x0 + n * (w + gap)
                r = QRectF(x, y - self.off, w, h); self._tile(p, r, g, rtl, k); self._heads.append((r, g["name"]))
            else:
                self._panel(p, QRectF(x0, y - self.off, w, h), g, n, now, rtl, k)

    def _tile(self, p, r, g, rtl, k):
        st, sc = dept_state(g, g.get("members")); col = QColor(g["color"]); op = g["name"] == self.open
        empty = g["now"] <= 0
        p.save()
        if empty:
            p.setOpacity(.62)
        path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 14, 14)
        p.fillPath(path, self._col((255, 255, 255, 16 if op else 11)))
        p.setPen(QPen(QColor("#E9C46A") if op else self._col((255, 255, 255, 30)), 1.6 if op else 1)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        pad = 14 * k; al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter; ae = (Qt.AlignLeft if rtl else Qt.AlignRight) | Qt.AlignVCenter
        inner = r.adjusted(pad, 10 * k, -pad, -10 * k)
        dot = QPointF(inner.right() - 6 if rtl else inner.left() + 6, inner.y() + 12 * k)
        p.setPen(Qt.NoPen); p.setBrush(QColor(sc)); p.drawEllipse(dot, 5.5 * k, 5.5 * k)
        p.setFont(_f(11.5 * k)); stw = p.fontMetrics().horizontalAdvance("● " + st) + 4
        p.setPen(QColor(sc)); p.drawText(QRectF(inner.x(), inner.y(), inner.width(), 24 * k), ae, "● " + st)
        f = _f(16 * k); p.setFont(f); nr = QRectF(inner.x() + (stw if rtl else 18 * k), inner.y(), inner.width() - stw - 18 * k, 24 * k)
        if rtl:
            nr = QRectF(inner.x() + stw, inner.y(), inner.width() - stw - 18 * k, 24 * k)
        p.setPen(self._col("#FFFFFF")); p.drawText(nr, al, QFontMetricsF(f).elidedText(str(g["name"]), Qt.ElideRight, nr.width()))
        y = inner.y() + 28 * k
        p.setFont(_f(30 * k)); big = str(g["now"]); bw = p.fontMetrics().horizontalAdvance(big) + 6
        p.setPen(self._col("#FFFFFF")); br = QRectF(inner.right() - bw if rtl else inner.x(), y, bw, 38 * k); p.drawText(br, Qt.AlignCenter, big)
        p.setFont(_f(13 * k, False)); p.setPen(self._col("#AEB6D3"))
        ofr = QRectF(inner.x(), y + 8 * k, inner.width() - bw - 8, 30 * k)
        if rtl:
            p.drawText(ofr, (Qt.AlignRight | Qt.AlignVCenter), T("من %d") % g["total"])
        else:
            p.drawText(ofr.translated(bw + 8, 0), (Qt.AlignLeft | Qt.AlignVCenter), T("من %d") % g["total"])
        ci = self.cam_of(g)
        if ci:                                                          # 100.42.0: زر الكاميرا بآخر سطر العدد
            cw_ = self.cam_width(ci); self.cam_pill(p, QRectF(inner.x() if rtl else inner.right() - cw_, y + 9 * k, cw_, 24), g, ci, rtl)
        y += 42 * k
        bar = QRectF(inner.x(), y, inner.width(), 5 * k); bp = QPainterPath(); bp.addRoundedRect(bar, 2.5, 2.5); p.fillPath(bp, self._col((255, 255, 255, 24)))
        fw = bar.width() * min(1.0, g["now"] / max(1, g["total"]))
        if fw > 0:
            fp = QPainterPath(); fp.addRoundedRect(QRectF(bar.right() - fw, bar.y(), fw, bar.height()) if rtl else QRectF(bar.x(), bar.y(), fw, bar.height()), 2.5, 2.5)
            p.fillPath(fp, QColor(ON_COLOR) if g["now"] else col)
        y += 12 * k; d = 22 * k; step = d * .78
        ins = [i for i in g["cards"] if i.get("state") == "in"]; room = max(1, int((inner.width() - d) // step))
        show = ins[:room - 1] if len(ins) > room else ins
        for n, i in enumerate(show):
            ar = QRectF(inner.right() - d - n * step if rtl else inner.x() + n * step, y, d, d)
            self._avatar(p, ar, i, True, ring=self._col("#0C1A3C"))
        if len(ins) > len(show):
            n = len(show); ar = QRectF(inner.right() - d - n * step if rtl else inner.x() + n * step, y, d, d)
            p.setPen(Qt.NoPen); p.setBrush(QColor("#334155")); p.drawEllipse(ar); p.setPen(QColor("#E2E8F0")); p.setFont(_f(9 * k))
            p.drawText(ar, Qt.AlignCenter, "+%d" % (len(ins) - len(show)))
        p.restore()

    def _panel(self, p, r, g, pc, now, rtl, k):
        path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 14, 14)
        p.fillPath(path, self._col((255, 255, 255, 8))); p.setPen(QPen(QColor("#E9C46A"), 1.4)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter; ae = (Qt.AlignLeft if rtl else Qt.AlignRight) | Qt.AlignVCenter
        hr = QRectF(r.x() + 14, r.y() + 6, r.width() - 28, 28)
        p.setPen(self._col("#FFFFFF")); p.setFont(_f(15)); p.drawText(hr, al, str(g["name"]))
        p.setPen(self._col("#5FF0A0")); p.setFont(_f(12)); p.drawText(hr, ae, ("● " + T("%d مداوم الآن من %d") % (g["now"], g["total"])) + "  ▴")
        self._heads.append((QRectF(r.x(), r.y(), r.width(), 34), g["name"]))
        ppl = self._people(g); ph = 48 * k; gap = 8; cw = (r.width() - 24 - gap * (pc - 1)) / pc; H = self.height()
        for n, i in enumerate(ppl):
            rr, cc = divmod(n, pc); x = r.right() - 12 - (cc + 1) * cw - cc * gap if rtl else r.x() + 12 + cc * (cw + gap)
            cr = QRectF(x, r.y() + 40 + rr * (ph + gap), cw, ph)
            if cr.bottom() < 0 or cr.top() > H:
                continue
            self._person(p, cr, i, rtl, k); self._hits.append((cr, i))
            if self._flashing(i):
                self._flash_ring(p, cr, 10)

    def _person(self, p, r, i, rtl, k):
        on = i.get("state") == "in"; dim = not on and not (i.get("state") == "left" and self._ok_left(i))
        hov = i is self._hover; txt, sc = self._status(i)
        p.save()
        if dim:
            p.setOpacity(.6)
        path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 10, 10); p.fillPath(path, self._col((255, 255, 255, 14)))
        p.setPen(QPen(QColor("#FFE08A") if hov else self._col((255, 255, 255, 30)), 1)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        d = r.height() - 14; ar = QRectF(r.right() - 8 - d if rtl else r.x() + 8, r.y() + 7, d, d); self._avatar(p, ar, i, on or not dim)
        p.setPen(QPen(self._col("#0C1A3C"), 1.4)); p.setBrush(QColor(sc)); p.drawEllipse(QPointF(ar.left() + 4 if rtl else ar.right() - 4, ar.bottom() - 4), 4, 4)
        tx = QRectF(r.x() + 8, r.y() + 4, r.width() - d - 22, r.height() / 2 - 2) if rtl else QRectF(ar.right() + 8, r.y() + 4, r.width() - d - 22, r.height() / 2 - 2)
        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
        f = _f(13 * k); p.setFont(f); p.setPen(self._col("#FFFFFF"))
        p.drawText(tx, al, QFontMetricsF(f).elidedText(self._name(i.get("name")), Qt.ElideRight, tx.width()))
        sub = under_text(i, self.opts.get("under", "status"))
        if sub:
            p.setFont(_f(10.5 * k, False)); p.setPen(QColor(sc) if self.opts.get("under", "status") == "status" else self._col("#9FB0D4"))
            p.drawText(tx.translated(0, tx.height()), al, p.fontMetrics().elidedText(sub, Qt.ElideRight, int(tx.width())))
        p.restore()


# ---------------------------------------------------------------- (d) قائمة مختصرة
class TableBoard(_Board):
    hint = "مرّر بالمؤشر · الضغط على الاسم يعرض بياناته"
    COLS = (("name", "الاسم", .30), ("dept", "القسم", .20), ("in", "دخل", .11), ("out", "خرج", .11), ("hours", "الساعات حتى الآن", .13), ("status", "الحالة", .15))

    def _rows(self):
        out = []
        for g in self.groups:
            for i in g["cards"] + g["absent"]:
                out.append((g, i))
        return out

    def _relayout(self):
        self._rh = 30 * self._k(); self._list = self._rows(); self.content = 30 + len(self._list) * self._rh

    def _x(self, W, rtl):
        """حدود الأعمدة [(المفتاح، العنوان، المستطيل الأفقي)]."""
        x = 0.0; out = []; x0 = 10 if rtl else 0
        for key, title, w in self.COLS:
            ww = W * w; out.append((key, title, (x0 + W - x - ww) if rtl else x0 + x, ww)); x += ww
        return out

    def _paint(self, p, now, rtl):
        W = self.width() - 10; H = self.height(); cols = self._x(W, rtl); rh = self._rh; k = self._k()
        top = 30.0; first = max(0, int((self.off) // rh)); last = min(len(self._list), int((self.off + H - top) // rh) + 1)
        for n in range(first, last):
            g, i = self._list[n]; y = top + n * rh - self.off
            row = QRectF(10 if rtl else 0, y, W, rh - 2)
            hov = i is self._hover
            if hov or n % 2 == 0:
                p.setPen(Qt.NoPen); p.setBrush(QColor(255, 224, 138, 30) if hov else self._col((255, 255, 255, 8))); p.drawRoundedRect(row, 8, 8)
            self._row(p, row, cols, g, i, now, rtl, k); self._hits.append((row, i))
            if self._flashing(i):
                self._flash_ring(p, row, 8)
        hdr = QRectF(10 if rtl else 0, 0, W, 26)                      # رأس الجدول ثابت فوق
        p.setPen(Qt.NoPen); p.setBrush(QColor("#13244F")); p.drawRoundedRect(hdr, 8, 8)
        p.setFont(_f(11.5)); p.setPen(QColor("#F3D98B"))
        for key, title, x, w in cols:
            p.drawText(QRectF(x + 8, 0, w - 16, 26), ((Qt.AlignRight if rtl else Qt.AlignLeft) if key in ("name", "dept") else Qt.AlignHCenter) | Qt.AlignVCenter, T(title))

    def _row(self, p, row, cols, g, i, now, rtl, k):
        on = i.get("state") == "in"; dim = not on and not (i.get("state") == "left" and self._ok_left(i)); txt, sc = self._status(i)
        p.save()
        if dim:
            p.setOpacity(.62)
        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
        for key, _t, x, w in cols:
            cr = QRectF(x + 8, row.y(), w - 16, row.height())
            if key == "name":
                d = row.height() - 8; ar = QRectF(cr.right() - d if rtl else cr.x(), row.y() + 4, d, d); self._avatar(p, ar, i, not dim)
                tr = cr.adjusted(0, 0, -d - 8, 0) if rtl else cr.adjusted(d + 8, 0, 0, 0); f = _f(12.5 * k); p.setFont(f); p.setPen(self._col("#FFFFFF"))
                p.drawText(tr, al, QFontMetricsF(f).elidedText(self._name(i.get("name")), Qt.ElideRight, tr.width()))
            elif key == "dept":
                dot = QPointF(cr.right() - 4 if rtl else cr.x() + 4, row.center().y()); p.setPen(Qt.NoPen); p.setBrush(QColor(g["color"])); p.drawEllipse(dot, 4, 4)
                tr = cr.adjusted(0, 0, -12, 0) if rtl else cr.adjusted(12, 0, 0, 0)
                ci = self.cam_of(g)
                if ci:                                                  # 100.42.0: زر كاميرا صغير بآخر خانة القسم
                    cw_ = self.cam_width(ci, True); pr = QRectF(cr.x() if rtl else cr.right() - cw_, row.center().y() - 10, cw_, 20)
                    self.cam_pill(p, pr, g, ci, rtl, small=True); tr = tr.adjusted(cw_ + 6, 0, 0, 0) if rtl else tr.adjusted(0, 0, -cw_ - 6, 0)
                p.setFont(_f(11.5 * k, False)); p.setPen(self._col("#C9D0EA"))
                p.drawText(tr, al, p.fontMetrics().elidedText(str(g["name"]), Qt.ElideRight, int(tr.width())))
            elif key in ("in", "out", "hours"):
                f, l_ = i.get("first"), i.get("last")
                if key == "in":
                    v = f.strftime("%H:%M") if f is not None else "—"; c = self._col("#86EFAC" if f is not None else "#64748B")
                elif key == "out":
                    v = l_.strftime("%H:%M") if (i.get("state") == "left" and l_ is not None) else "—"; c = self._col("#FDBA74" if v != "—" else "#64748B")
                else:
                    sec = L.live_seconds(i, now) if on else float(i.get("today_sec") or 0)
                    v = ("%d:%02d" % (sec // 3600, sec % 3600 // 60)) if (on or sec) else "—"; c = self._col("#FFFFFF" if on else "#AEB6D3")
                p.setFont(_f(12.5 * k)); p.setPen(QColor(c)); p.setLayoutDirection(Qt.LeftToRight); p.drawText(cr, Qt.AlignCenter, v); p.setLayoutDirection(Qt.LayoutDirectionAuto)
            else:
                p.setFont(_f(11.5 * k)); fm = p.fontMetrics(); tw = min(cr.width(), fm.horizontalAdvance(txt) + 18)
                pill = QRectF(cr.center().x() - tw / 2, row.center().y() - 10, tw, 20); c = QColor(sc); c.setAlpha(40)
                p.setPen(Qt.NoPen); p.setBrush(c); p.drawRoundedRect(pill, 10, 10); p.setPen(QColor(sc))
                p.drawText(pill, Qt.AlignCenter, fm.elidedText(txt, Qt.ElideRight, int(tw - 8)))
        p.restore()


# ---------------------------------------------------------------- (e) صور ودوائر
class FacesBoard(_Board):
    hint = "المضيء موجود الآن والباهت غير موجود · مرّر المؤشر على أي دائرة"

    def _members(self, g):
        if self.tab_in:                                                 # «الموجودون الآن»: كل القسم، والغايب باهت
            keep = [i for i in g.get("members", []) if self.opts.get("leave") or i.get("state") not in ("leave", "off")]
            if self.opts.get("left") == "hide":
                keep = [i for i in keep if i.get("state") != "left"]
            order = {"in": 0, "left": 1}
            keep = sorted(keep, key=lambda i: (order.get(i.get("state"), 2), -L.live_seconds(i)))
            return sort_people(keep, self.opts.get("sort")) if self.opts.get("sort", "hours") != "hours" else keep
        return list(g["cards"]) + list(g["absent"])

    def _relayout(self):
        k = self._k(); self._d = 26 * k; W = max(200.0, float(self.width() - 10)); lw = 180; gap = 6
        per = max(1, int((W - lw - 16 + gap) // (self._d + gap))); y = 0.0; self._lay = []
        for g in self.groups:
            ms = self._members(g); lines = max(1, -(-len(ms) // per)); h = max(46.0, lines * (self._d + gap) + 16)
            self._lay.append((g, ms, y, h, per)); y += h + 8
        self.content = max(0.0, y - 8)

    def _paint(self, p, now, rtl):
        W = self.width() - 10; H = self.height(); x0 = 10 if rtl else 0; d = self._d; gap = 6; lw = 180
        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
        for g, ms, y, h, per in self._lay:
            if y - self.off > H or y + h - self.off < 0:
                continue
            r = QRectF(x0, y - self.off, W, h); col = QColor(g["color"])
            path = QPainterPath(); path.addRoundedRect(r.adjusted(.5, .5, -.5, -.5), 12, 12); p.fillPath(path, self._col((255, 255, 255, 9)))
            p.save(); p.setClipPath(path); p.fillRect(QRectF(r.right() - 3 if rtl else r.x(), r.y(), 3, r.height()), col); p.restore()
            lab = QRectF(r.right() - lw if rtl else r.x() + 10, r.y() + 8, lw - 14, 22)
            on = g["now"] > 0; dot = QPointF(lab.right() - 6 if rtl else lab.x() + 6, lab.center().y())
            p.setPen(Qt.NoPen); p.setBrush(QColor(ON_COLOR if on else OFF_COLOR)); p.drawEllipse(dot, 4.5, 4.5)
            f = _f(14); p.setFont(f); p.setPen(self._col("#FFFFFF")); tl = lab.adjusted(0, 0, -16, 0) if rtl else lab.adjusted(16, 0, 0, 0)
            p.drawText(tl, al, QFontMetricsF(f).elidedText(str(g["name"]), Qt.ElideRight, tl.width()))
            p.setFont(_f(12)); p.setPen(self._col("#AEB6D3")); p.setLayoutDirection(Qt.LeftToRight)
            p.drawText(tl.translated(0, 20), al, "%d / %d" % (g["now"], g["total"])); p.setLayoutDirection(Qt.LayoutDirectionAuto)
            ci = self.cam_of(g)
            if ci:                                                      # 100.42.0: زر الكاميرا تحت اسم القسم
                cw_ = self.cam_width(ci); self.cam_pill(p, QRectF(tl.x() if rtl else tl.right() - cw_, tl.y() + 20, cw_, 22), g, ci, rtl)
            area = QRectF(r.x() + 8 if rtl else r.x() + lw, r.y() + 8, W - lw - 8, h - 16)
            for n, i in enumerate(ms):
                ln, c = divmod(n, per); cy = area.y() + ln * (d + gap)
                if cy - 0 > H or cy + d < 0:
                    continue
                cx = area.right() - (c + 1) * d - c * gap if rtl else area.x() + c * (d + gap)
                cr = QRectF(cx, cy, d, d); st = i.get("state")
                bright = st == "in" or (st == "left" and self._ok_left(i))
                self._avatar(p, cr, i, bright, ring=("#FFE08A" if i is self._hover else (self._status(i)[1] if st == "in" else None)))
                if st == "left" and bright:
                    p.setPen(Qt.NoPen); p.setBrush(QColor(GREY)); p.drawEllipse(QPointF(cr.left() + 3 if rtl else cr.right() - 3, cr.bottom() - 3), 3, 3)
                self._hits.append((cr, i))
                if self._flashing(i):
                    self._flash_ring(p, cr, d / 2)


MODES = {"scroll": ScrollBoard, "tiles": TilesBoard, "table": TableBoard, "faces": FacesBoard}


def new_flashes(prev, items, now_t=None):
    """{id: (first, last)} السابق + القائمة الجديدة ← (الخريطة الجديدة، [معرّفات بصمت هلق])."""
    cur = {i.get("id"): (i.get("first"), i.get("last")) for i in items}
    if not prev:
        return cur, []
    return cur, [k for k, v in cur.items() if v[1] is not None and prev.get(k, (None, None))[1] != v[1]]
