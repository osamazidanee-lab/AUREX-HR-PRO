# -*- coding: utf-8 -*-
"""100.52.0 — شريط «أداء الجهاز» بأعلى الشاشة الرئيسية: الذاكرة (RAM)، المعالج (CPU)، سرعة البرنامج، الشبكة.

يتحدّث كل ثانيتين وهو ظاهر فقط (يتوقف تلقائياً بباقي الصفحات أو إذا انخفى). يُظهَر ويُخفى لكل مستخدم من
الإعدادات ← نظرة عامة ← «شريط أداء الجهاز» (ui_prefs["sysbar"])."""
import time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import sysmon
from ..i18n import T

LEVEL_COLOR = {"ok": "#16A34A", "warn": "#D97706", "bad": "#DC2626", "na": "#94A3B8"}
TICK_MS = 250                     # نبضة قياس استجابة الواجهة
REFRESH_MS = 2000


class SysBar(QWidget):
    """أربع خانات بشريط رفيع. كل خانة: أيقونة، الاسم، القيمة، ومؤشر صغير للنسبة."""

    def __init__(self, parent=None, rows=1):
        super().__init__(parent)
        self.rows = rows
        self.setObjectName("sysbar"); self.setFixedHeight(40 * rows + (6 if rows > 1 else 0)); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.s = sysmon.Sampler(); self.data = {"ram": None, "cpu": None, "net": None, "lag": None, "app_mb": None}
        self._lags = []; self._last_tick = None
        self.tick = QTimer(self); self.tick.setInterval(TICK_MS); self.tick.timeout.connect(self._beat)
        self.timer = QTimer(self); self.timer.setInterval(REFRESH_MS); self.timer.timeout.connect(self.refresh)
        self.refresh()

    # ---------------- القياس
    def _beat(self):
        now = time.monotonic()
        if self._last_tick is not None:
            lag = max(0.0, (now - self._last_tick) * 1000.0 - TICK_MS)
            self._lags.append(lag); self._lags = self._lags[-8:]
        self._last_tick = now

    def refresh(self):
        self.s.lag_ms = (sum(self._lags) / len(self._lags)) if self._lags else None
        try:
            self.data = self.s.read()
        except Exception:                                  # قراءة فاشلة ما بتوقف الشريط
            pass
        self._tips(); self.update()

    def showEvent(self, e):
        super().showEvent(e); self._last_tick = None; self.tick.start(); self.timer.start()

    def hideEvent(self, e):
        super().hideEvent(e); self.tick.stop(); self.timer.stop()

    def sizeHint(self):
        return QSize(900 if self.rows == 1 else 540, self.height())

    def minimumSizeHint(self):
        return QSize(300, self.height())

    # ---------------- النصوص
    def cells(self):
        """[(المفتاح، الأيقونة، الاسم، القيمة، النسبة 0..1 أو None، المستوى)]"""
        d = self.data; out = []
        r = d.get("ram")
        out.append(("ram", "ram", T("الذاكرة"), ("%d%%" % round(r[0])) if r else "—", (r[0] / 100.0) if r else None, sysmon.level("ram", r[0] if r else None)))
        c = d.get("cpu")
        out.append(("cpu", "cpu", T("المعالج"), ("%d%%" % round(c)) if c is not None else "—", (c / 100.0) if c is not None else None, sysmon.level("cpu", c)))
        lg = d.get("lag")
        out.append(("app", "speed", T("سرعة البرنامج"), ("%s · \u202a%d ms\u202c" % (T(sysmon.lag_word(lg)), round(lg))) if lg is not None else "—", None, sysmon.level("lag", lg)))
        n = d.get("net")
        out.append(("net", "updown", T("الشبكة"), ("\u202a↓ %s   ↑ %s\u202c" % (sysmon.fmt_rate(n[0]), sysmon.fmt_rate(n[1]))) if n else "—", None, "ok" if n else "na"))
        return out

    def _tips(self):
        d = self.data; r = d.get("ram"); parts = []
        if r:
            parts.append(T("الذاكرة: %.1f من %.1f GB مستخدمة") % (r[1], r[2]))
        if d.get("cpu") is not None:
            parts.append(T("المعالج: %d%% من طاقة الجهاز") % round(d["cpu"]))
        if d.get("lag") is not None:
            parts.append(T("استجابة البرنامج: %d ms") % round(d["lag"]))
        if d.get("app_mb"):
            parts.append(T("ذاكرة البرنامج: %d MB") % round(d["app_mb"]))
        if d.get("net"):
            parts.append(T("الشبكة: تنزيل %s، رفع %s") % (sysmon.fmt_rate(d["net"][0]), sysmon.fmt_rate(d["net"][1])))
        self.setToolTip("\n".join(parts) or T("أداء الجهاز"))

    # ---------------- الرسم
    def paintEvent(self, e):
        from . import design2, theme
        dark = bool(getattr(theme, "DARK", False))
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        R = QRectF(self.rect()).adjusted(1, 1, -1, -1); path = QPainterPath(); path.addRoundedRect(R, 14, 14)
        p.fillPath(path, QColor("#111A2E" if dark else "#F4F6F9")); p.setPen(QPen(QColor("#2B3A55" if dark else "#D6DDE7"), 1)); p.drawPath(path)
        cells = self.cells(); n = len(cells); rtl = self.layoutDirection() == Qt.RightToLeft
        cols = n if self.rows == 1 else (n + 1) // 2
        cw = R.width() / cols; chh = R.height() / self.rows; ink = QColor("#E2E8F0" if dark else "#0D1834"); muted = QColor("#94A3B8" if dark else "#5B6B82")
        fl = QFont(self.font()); fl.setPixelSize(12); fl.setBold(False)
        fv = QFont(self.font()); fv.setPixelSize(14); fv.setBold(True)
        for i, (key, ic, label, val, frac, lvl) in enumerate(cells):
            ci, ri = i % cols, i // cols
            x0 = R.right() - (ci + 1) * cw if rtl else R.left() + ci * cw
            cell = QRectF(x0, R.top() + ri * chh, cw, chh)
            p.setPen(QPen(QColor("#2B3A55" if dark else "#D6DDE7"), 1))
            if ci:
                sep_x = cell.right() if rtl else cell.left()
                p.drawLine(int(sep_x), int(cell.top() + 9), int(sep_x), int(cell.bottom() - 9))
            if ri:
                p.drawLine(int(cell.left() + 12), int(cell.top()), int(cell.right() - 12), int(cell.top()))
            col = QColor(LEVEL_COLOR.get(lvl, "#94A3B8"))
            s = 24.0; bar_w = 46.0 if frac is not None else 0.0
            fmL, fmV = QFontMetricsF(fl), QFontMetricsF(fv)
            lw, vw = fmL.horizontalAdvance(label), fmV.horizontalAdvance(val)
            room = cw - 24 - s - 8 - 10 - (bar_w + 10 if bar_w else 0)
            if lw + vw > room:                             # مكان ضيق: القيمة كاملة والاسم مختصر (والكامل بالتلميح)
                lw = max(0.0, room - vw)
            total = s + 8 + (lw + 8 if lw > 12 else 0) + vw + (10 + bar_w if bar_w else 0)
            # المحتوى متجمّع بنص الخانة: أيقونة ← الاسم ← القيمة ← المؤشر (بعكس الاتجاه بالإنجليزي)
            start = cell.center().x() + total / 2 if rtl else cell.center().x() - total / 2
            sign = -1 if rtl else 1
            def take(width):
                nonlocal start
                x = start - width if rtl else start
                start += sign * width
                return x
            ix = take(s); start += sign * 8
            bg = QColor(col); bg.setAlpha(34)
            pm = design2.disc(ic, s, col.name(), bg, .6, 1.9)
            p.drawPixmap(QRectF(ix, cell.center().y() - s / 2, s, s), pm, QRectF(pm.rect()))
            if lw > 12:
                lx = take(lw); start += sign * 8
                p.setFont(fl); p.setPen(muted); p.drawText(QRectF(lx, cell.top(), lw, cell.height()), Qt.AlignVCenter | Qt.AlignHCenter, fmL.elidedText(label, Qt.ElideRight, lw))
            vx = take(vw)
            p.setFont(fv); p.setPen(ink if lvl in ("ok", "na") else col)
            p.drawText(QRectF(vx, cell.top(), vw + 1, cell.height()), Qt.AlignVCenter | Qt.AlignHCenter, val)
            if bar_w:
                start += sign * 10; bx = take(bar_w)
                track = QRectF(bx, cell.center().y() - 3, bar_w, 6); tp = QPainterPath(); tp.addRoundedRect(track, 3, 3)
                p.fillPath(tp, QColor("#2B3A55" if dark else "#E2E8F0"))
                fw = max(0.0, min(1.0, frac)) * bar_w
                if fw > 0:
                    fr = QRectF(bx + (bar_w - fw if rtl else 0), track.top(), fw, 6); fp = QPainterPath(); fp.addRoundedRect(fr, 3, 3)
                    p.fillPath(fp, col)
        p.end()


class SysPopup(QWidget):
    """100.52.1 (طلب المستخدم): الأداء ما بيظهر على الرئيسية، بس زر صغير بالشريط العلوي. الضغط عليه بيفتح
    نافذة خفيفة تحت الزر فيها نفس الخانات الأربع، وبتتسكّر لما تضغط برّاها. القياس شغّال بس وهي مفتوحة."""

    def __init__(self, parent=None):
        from PySide6.QtWidgets import QLabel, QVBoxLayout, QHBoxLayout
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True); self.setObjectName("syspop")
        v = QVBoxLayout(self); v.setContentsMargins(12, 10, 12, 12); v.setSpacing(8)
        h = QHBoxLayout(); h.setContentsMargins(4, 0, 4, 0)
        self.title = QLabel(T("أداء الجهاز")); self.title.setStyleSheet("font-weight:800;font-size:14px;background:transparent")
        self.note = QLabel(T("يتحدّث كل ثانيتين")); self.note.setObjectName("hint"); self.note.setStyleSheet("background:transparent")
        h.addWidget(self.title); h.addStretch(); h.addWidget(self.note); v.addLayout(h)
        self.bar = SysBar(self, rows=2); self.bar.setFixedWidth(560); v.addWidget(self.bar)
        self.adjustSize()

    def paintEvent(self, e):
        from . import theme
        dark = bool(getattr(theme, "DARK", False))
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        R = QRectF(self.rect()).adjusted(1, 1, -1, -1); path = QPainterPath(); path.addRoundedRect(R, 16, 16)
        p.fillPath(path, QColor("#0F172A" if dark else "#FFFFFF")); p.setPen(QPen(QColor("#2B3A55" if dark else "#D6DDE7"), 1)); p.drawPath(path)
        p.end()

    def show_under(self, btn):
        """تحت الزر، ومحصورة بحدود الشاشة."""
        from PySide6.QtCore import QPoint
        self.setLayoutDirection(btn.layoutDirection()); self.adjustSize()
        g = btn.mapToGlobal(QPoint(btn.width() // 2, btn.height() + 6))
        x = g.x() - self.width() // 2; y = g.y()
        scr = btn.screen().availableGeometry() if btn.screen() else None
        if scr is not None:
            x = max(scr.left() + 6, min(x, scr.right() - self.width() - 6))
        self.move(x, y); self.show(); self.bar.refresh()
