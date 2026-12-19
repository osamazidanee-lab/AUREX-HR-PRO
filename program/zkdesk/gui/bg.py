"""الخلفية الثابتة «ملكي ذهبي»، حركة لافتات الأقسام، شريط الحالات، والقائمة المنسدلة للأقسام."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QSizePolicy, QWidget
from . import theme
from .. import i18n as _i18n

# لوحات ألوان لكل قسم: [الأساس، 4 كرات لونية]
PALETTES = {
    # الرئيسية: كرات ضوئية بألوان شعار AUREX HR PRO الحقيقية (بنفسجي كهربائي ← مرجاني-وردي)، مستخرجة
    # حرفياً من صورة الشعار اللي بعتها المستخدم، بدل أي تجربة لونية سابقة.
    "home": ["#F4F6F8", "#2563EB", "#2563EB", "#2563EB", "#2563EB"],
    "employees": ["#0F2A43", "#2563EB", "#DBEAFE", "#06b6d4", "#22d3ee"],
    "departments": ["#0F2A43", "#2563EB", "#2563EB", "#0ea5e9", "#2563EB"],
    "shifts": ["#0F2A43", "#0ea5e9", "#2563EB", "#22d3ee", "#38bdf8"],
    "leaves": ["#08202b", "#14b8a6", "#22c55e", "#38bdf8", "#facc15"],
    "loans": ["#0F2A43", "#f59e0b", "#ef4444", "#f97316", "#fb7185"],
    "adjust": ["#0F2A43", "#2563EB", "#f97316", "#f59e0b", "#fde047"],
    "devices": ["#071a2e", "#06b6d4", "#2563EB", "#10b981", "#DBEAFE"],
    "reports": ["#0F2A43", "#0ea5e9", "#2563EB", "#22d3ee", "#2563EB"],
    "payroll": ["#08241f", "#10b981", "#22d3ee", "#facc15", "#34d399"],
    "settings": ["#0F2A43", "#55636F", "#2563EB", "#38bdf8", "#DBEAFE"],
    "users": ["#0F2A43", "#2563EB", "#2563EB", "#f43f5e", "#38bdf8"],
    "audit": ["#0F2A43", "#55636F", "#0ea5e9", "#2563EB", "#f59e0b"],
    "license": ["#0F2A43", "#f59e0b", "#2563EB", "#f97316", "#22d3ee"],
}


class AnimatedBackground(QWidget):
    """خلفية «ملكي ذهبي» ثابتة: تدرّج لؤلؤي وبقع ضوء ناعمة تُرسم مرة واحدة لكل مقاس نافذة ثم تُنسخ فقط.
    100.28.0: أُلغيت الفقاعات المتحركة نهائياً (تصميم D الهادئ) — لا مؤقّت ولا إعادة رسم مستمرة، فالبرنامج أخف
    على الأجهزة الضعيفة وجلسات الريموت. الاسم بقي كما هو لأن باقي البرنامج يستعمله."""

    def __init__(self, parent=None, theme_name="home"):
        super().__init__(parent)
        self.allow = True                                # إعداد «حركات الواجهة» (يتحكم بحركة لافتات الأقسام فقط)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

    def set_theme(self, name):
        """لا حركة بالخلفية؛ يكفي إعادة رسم واحدة (لتغيّر الألوان/الوضع الليلي)."""
        self.update()

    def _cache(self):
        """الخلفية الثابتة وبقع الضوء تُرسم مرة واحدة لكل مقاس نافذة، وكل إطار يكتفي بنسخها (أخف بكثير)."""
        from PySide6.QtGui import QPixmap, QRadialGradient
        key = (self.width(), self.height(), theme.DARK, theme.PAL)
        if getattr(self, "_ck", None) == key:
            return
        W, H = max(1, self.width()), max(1, self.height())
        base = QPixmap(W, H); p = QPainter(base)
        g = QLinearGradient(0, 0, W, H); g.setColorAt(0, QColor(theme.c(theme.PAL[3]))); g.setColorAt(1, QColor(theme.c(theme.PAL[4]))); p.fillRect(0, 0, W, H, g); p.end()
        blobs = []
        for col, a, rr in ((theme.PAL[5], 210, .42), (theme.PAL[6], 190, .40), (theme.PAL[7], 160, .22)):
            r = int(max(W, H) * rr); pm = QPixmap(2 * r, 2 * r); pm.fill(Qt.transparent); q = QPainter(pm); q.setRenderHint(QPainter.Antialiasing)
            rg = QRadialGradient(r, r, r); c0 = QColor(col); c0.setAlpha(a); c1 = QColor(col); c1.setAlpha(0); rg.setColorAt(0, c0); rg.setColorAt(1, c1)
            q.setPen(Qt.NoPen); q.setBrush(rg); q.drawEllipse(0, 0, 2 * r, 2 * r); q.end(); blobs.append((pm, r))
        self._base, self._blobs, self._ck = base, blobs, key

    def paintEvent(self, e):
        self._cache()
        p = QPainter(self); W, H = self.width(), self.height()
        p.drawPixmap(e.rect(), self._base, e.rect())
        if theme.DARK:
            p.end(); return
        (b1, r1), (b2, r2), (b3, r3) = self._blobs
        p.drawPixmap(int(W * .92 - r1), int(H * -.05 - r1), b1)
        p.drawPixmap(int(W * .02 - r2), int(H * 1.02 - r2), b2)
        p.drawPixmap(int(W * .45 - r3), int(H * .45 - r3), b3)
        p.end()


class BannerFX(QWidget):
    """حركة أشكال فوق لافتة كل قسم (100.11.0): دوائر شفافة تدور وتطفو ولمعة ضوء تعبر اللافتة.
    ودجت شفاف لا يستقبل الفأرة، يرسم 20 مرة بالثانية فوق اللافتة وحدها (رخيص)، ويتوقف إذا اللافتة مخفية."""
    ENABLED = True                                     # يتبع إعداد «حركة الخلفية» (وضع الأداء الفائق = مطفأ)
    RUN_TICKS = 100                                    # 100.20.0: 5 ثوانٍ عند فتح الصفحة أو مرور الفأرة ثم تثبت (كانت دائمة)

    def __init__(self, host):
        super().__init__(host)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True); self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.t = 0.0; self._left = 0; host.installEventFilter(self); self.setGeometry(host.rect()); self.lower()
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick); self.timer.setInterval(50)

    def _play(self):
        if BannerFX.ENABLED:
            self._left = self.RUN_TICKS
            if not self.timer.isActive():
                self.timer.start()

    def showEvent(self, e):                            # تعمل فقط واللافتة ظاهرة فعلاً
        self._play(); super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop(); super().hideEvent(e)

    def eventFilter(self, o, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.Resize:
            self.setGeometry(o.rect())
        elif e.type() == QEvent.Enter:
            self._play()
        return False

    def _tick(self):
        w = self.window()
        if not self.isVisible() or (w and w.isMinimized()):
            return
        self._left -= 1
        if self._left <= 0:
            self.timer.stop()
        self.t += .05; self.update()

    def paintEvent(self, e):
        import math
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height(); t = self.t
        clip = QPainterPath(); clip.addRoundedRect(QRectF(self.rect()), 22, 22); p.setClipPath(clip)
        pen = QPen(QColor(255, 255, 255, 46)); pen.setWidthF(2); p.setPen(pen); p.setBrush(Qt.NoBrush)
        cx = W * .40 + 22 * math.sin(t / 1.4); cy = -H * .55 + 10 * math.cos(t / 1.4); r = H * 1.15
        p.save(); p.translate(cx, cy); p.rotate((t * 20) % 360); p.drawEllipse(QRectF(-r, -r, 2 * r, 2 * r * .96)); p.restore()
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 20))
        p.drawEllipse(QRectF(W * .52 + 18 * math.sin(t / 1.1), H * .55 + 6 * math.cos(t / 1.1), H * .9, H * .9))
        k = (t % 5.0) / 5.0
        if k < .6:
            x = W * (1.1 - k / .6 * 1.4)
            sg = QLinearGradient(x - 70, 0, x + 70, 0); sg.setColorAt(0, QColor(255, 255, 255, 0)); sg.setColorAt(.5, QColor(255, 255, 255, 52)); sg.setColorAt(1, QColor(255, 255, 255, 0))
            path = QPainterPath(); path.moveTo(x - 40, 0); path.lineTo(x + 70, 0); path.lineTo(x + 40, H); path.lineTo(x - 70, H); path.closeSubpath()
            p.fillPath(path, sg)
        p.end()


class DockItem(QAbstractButton):
    """100.29.0 — عنصر بشريط الحالات الكحلي الكبير (نفس شكل الشريط العائم لكن أكبر): أيقونة خطية داخل دائرة ملوّنة،
    اسم الحالة والرقم كبيراً بجانبها. «الموجودون الآن» مضاء بالذهبي دائماً، وعناصر الإجراء (الدوام المباشر، الأكثر
    التزاماً، تقرير اليوم) بسطر وصف صغير وسهم."""
    ICON = {"in": "present", "left": "left", "late": "late", "absent": "noshow", "leave": "leave", "errand": "brief",
            "live": "live", "best": "trophy", "pdf": "report"}
    SUB = {"live": "الآن من البوابات", "best": "أفضل الموظفين", "pdf": "PDF • طباعة"}
    TINT = {"in": "#22C55E", "left": "#38BDF8", "late": "#F59E0B", "absent": "#EF4444", "leave": "#2DD4BF", "errand": "#A78BFA",
            "live": "#22C55E", "best": "#E6C35C", "pdf": "#60A5FA"}

    LIGHT = False                     # 100.50.1: الرمادي الفضي (أنحف، الاسم والرقم بسطر واحد)

    def __init__(self, key, title, hint, icon, color, parent=None, action=False):
        super().__init__(parent)
        self.key, self.title, self.hint, self.icon_name, self.color, self.action = key, title, hint, icon, QColor(color), action
        self.value = "—"; self.hover = 0.0; self.target = 0.0
        self.setCursor(Qt.PointingHandCursor); self.setFixedHeight(52 if self.LIGHT else 72); self.setMinimumWidth((104 if action else 92) if self.LIGHT else (98 if action else 104))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self.setToolTip("%s · %s" % (title, hint) if hint else title)
        self.timer = QTimer(self); self.timer.timeout.connect(self._anim)

    def set_value(self, v):
        self.value = str(v); self.setAccessibleName("%s %s" % (self.title, self.value)); self.updateGeometry(); self.update()

    def enterEvent(self, e):
        self.target = 1.0; self.timer.start(16); super().enterEvent(e)

    def leaveEvent(self, e):
        self.target = 0.0; self.timer.start(16); super().leaveEvent(e)

    def _anim(self):
        self.hover += (self.target - self.hover) * 0.28
        if abs(self.target - self.hover) < 0.01:
            self.hover = self.target; self.timer.stop()
        self.update()

    def sizeHint(self):
        from PySide6.QtCore import QSize
        if not self.LIGHT:
            return super().sizeHint()
        from PySide6.QtGui import QFontMetricsF
        f = QFont(self.font()); f.setBold(True); f.setPixelSize(14)
        if self.action:
            f.setPixelSize(13); w = QFontMetricsF(f).horizontalAdvance(self.title) + 60
        else:                                                   # 100.52.0: الاسم تحت الرقم لما يضيق المكان
            f.setPixelSize(12); fv = QFont(f); fv.setPixelSize(19)
            w = max(QFontMetricsF(f).horizontalAdvance(self.title), QFontMetricsF(fv).horizontalAdvance(self.value)) + 62
        return QSize(int(max(self.minimumWidth(), min(230, w))), 52)

    def _light_fonts(self):
        """أصغر خط يُرسم به الاسم (وسطر الوصف لعناصر الإجراء) بالمكان الضيق."""
        px = getattr(self, "_fit_px", 11)
        f = QFont(self.font()); f.setBold(True); f.setPixelSize(px)
        sub = QFont(self.font()); sub.setPixelSize(px)
        return f, sub

    def _light_geom(self, R, rtl):
        """(حجم الأيقونة، موضعها، مستطيل النص). بالنوافذ الضيقة (1152) تختفي الأيقونة إذا كانت ستقصّ الاسم،
        مثل الشريط الكحلي، كي يظهر الاسم كاملاً بدل «الموجودو…»."""
        from PySide6.QtGui import QFontMetricsF
        s = 30.0; ix = R.right() - 10 - s if rtl else R.left() + 10
        tx = QRectF(R.left() + 10, R.top(), ix - R.left() - 18, R.height()) if rtl else QRectF(ix + s + 8, R.top(), R.right() - ix - s - 18, R.height())
        f, fs = self._light_fonts()
        need = QFontMetricsF(f).horizontalAdvance(self.title)
        if self.action:
            sub = self.SUB.get(self.key); sub = _i18n.Ts(sub) if sub else theme_tr(self.hint)
            need = max(need, QFontMetricsF(fs).horizontalAdvance(sub))
        if need > tx.width():
            s = 0.0; ix = R.right() - 4 if rtl else R.left() + 4
            tx = QRectF(R.left() + 10, R.top(), R.width() - 20, R.height())
        # 5.0.2: خطوط ويندوز أعرض؛ إذا لم يتسع الاسم حتى بلا أيقونة يصغر الخط قليلاً بدل أن ينقصّ
        self._fit_px = 11
        for px in (11, 10, 9, 8, 7, 6):
            self._fit_px = px
            f, fs = self._light_fonts()
            need = QFontMetricsF(f).horizontalAdvance(self.title)
            if self.action:
                need = max(need, QFontMetricsF(fs).horizontalAdvance(sub))
            if need <= tx.width():
                break
        return s, ix, tx

    def _paint_light(self, p):
        from . import design2
        from PySide6.QtGui import QFontMetricsF
        hv = self.hover; rtl = self.layoutDirection() == Qt.RightToLeft; on = self.key == "in"
        R = QRectF(self.rect()).adjusted(1, 1, -1, -1); path = QPainterPath(); path.addRoundedRect(R, 16, 16)
        if on:
            g = QLinearGradient(R.topLeft(), R.bottomRight()); g.setColorAt(0, QColor("#F3D98A")); g.setColorAt(1, QColor("#D9B14F")); p.fillPath(path, g)
        else:
            p.fillPath(path, QColor("#FFFFFF") if hv > .3 else QColor("#F4F6F9")); p.setPen(QPen(QColor("#D9B14F") if hv > .3 else QColor("#D6DDE7"), 1)); p.drawPath(path)
        tint = self.TINT.get(self.key, self.color.name()); ink = "#3A2A05" if on else tint
        s, ix, tx = self._light_geom(R, rtl)
        if s:
            bgc = QColor("#FFFFFF" if on else tint); bgc.setAlpha(120 if on else 36)
            pm = design2.disc(self.ICON.get(self.key, "report"), s, ink, bgc, .55, 1.9)
            p.drawPixmap(QRectF(ix, R.center().y() - s / 2, s, s), pm, QRectF(pm.rect()))
        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
        f = QFont(self.font()); f.setBold(True)
        if self.action:
            for px in (14, 13, 12, 11, 10, 9, 8, 7, 6):
                f.setPixelSize(px)
                if QFontMetricsF(f).horizontalAdvance(self.title) <= tx.width():
                    break
            p.setFont(f); p.setPen(QColor("#0D1834")); p.drawText(QRectF(tx.x(), tx.y() + 6, tx.width(), 22), al, QFontMetricsF(f).elidedText(self.title, Qt.ElideRight, tx.width()))
            f.setPixelSize(min(11, self._fit_px)); f.setBold(False); p.setFont(f); p.setPen(QColor("#5B6B82"))
            sub = self.SUB.get(self.key); sub = _i18n.Ts(sub) if sub else theme_tr(self.hint)
            p.drawText(QRectF(tx.x(), tx.y() + 26, tx.width(), 18), al, QFontMetricsF(f).elidedText(sub, Qt.ElideRight, tx.width()))
            if self.key == "live":
                d = QPointF(R.left() + 10, R.top() + 10) if rtl else QPointF(R.right() - 10, R.top() + 10)
                p.setPen(Qt.NoPen); p.setBrush(QColor(34, 197, 94, 70)); p.drawEllipse(d, 6, 6); p.setBrush(QColor("#22C55E")); p.drawEllipse(d, 3.5, 3.5)
            return
        fv = QFont(f); fv.setPixelSize(22); vw = QFontMetricsF(fv).horizontalAdvance(self.value) + 6
        f12 = QFont(f); f12.setPixelSize(12)
        if QFontMetricsF(f12).horizontalAdvance(self.title) > tx.width() - vw - 6:
            # 100.52.0: مكان ضيق (لابتوب 1366 أو أصغر): الرقم فوق والاسم كاملاً تحته بدل ما ينقصّ «تأ…»
            fv.setPixelSize(19); p.setFont(fv)
            vc = QColor("#16244A" if on else "#0D1834")
            if not on and self.key in ("late", "absent") and self.value not in ("0", "—"):
                vc = QColor("#EA580C" if self.key == "late" else "#DC2626")
            p.setPen(vc); p.drawText(QRectF(tx.x(), tx.y() + 3, tx.width(), 26), al, self.value)
            for px in (12, 11.5, 11, 10.5, 10, 9.5, 9, 8, 7, 6):
                f.setPixelSize(int(px)) if px == int(px) else f.setPointSizeF(px * 0.75)
                if QFontMetricsF(f).horizontalAdvance(self.title) <= tx.width():
                    break
            p.setFont(f); p.setPen(QColor("#3A2A05" if on else "#475569"))
            p.drawText(QRectF(tx.x(), tx.y() + 27, tx.width(), 20), al, QFontMetricsF(f).elidedText(self.title, Qt.ElideRight, tx.width()))
            return
        for px in (15, 14, 13, 12, 11):
            f.setPixelSize(px)
            if QFontMetricsF(f).horizontalAdvance(self.title) <= tx.width() - vw - 6:
                break
        tw = min(tx.width() - vw - 6, QFontMetricsF(f).horizontalAdvance(self.title) + 2)
        p.setFont(f); p.setPen(QColor("#3A2A05" if on else "#334155"))
        trc = QRectF(tx.right() - tw, tx.y(), tw, tx.height()) if rtl else QRectF(tx.x(), tx.y(), tw, tx.height())
        p.drawText(trc, al, QFontMetricsF(f).elidedText(self.title, Qt.ElideRight, tw))
        vc = QColor("#16244A" if on else "#0D1834")
        if not on and self.key in ("late", "absent") and self.value not in ("0", "—"):
            vc = QColor("#EA580C" if self.key == "late" else "#DC2626")
        p.setFont(fv); p.setPen(vc)
        vr = QRectF(trc.x() - vw - 4, tx.y(), vw, tx.height()) if rtl else QRectF(trc.right() + 4, tx.y(), vw, tx.height())
        p.drawText(vr, Qt.AlignCenter, self.value)

    def paintEvent(self, e):
        from . import design2
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.LIGHT:
            self._paint_light(p); p.end(); return
        hv = self.hover; rtl = self.layoutDirection() == Qt.RightToLeft; on = self.key == "in"
        R = QRectF(self.rect()).adjusted(1, 1, -1, -1); path = QPainterPath(); path.addRoundedRect(R, 18, 18)
        if on:
            g = QLinearGradient(R.topLeft(), R.bottomRight()); g.setColorAt(0, QColor("#F6DC8F")); g.setColorAt(1, QColor("#D4AF37")); p.fillPath(path, g)
        else:
            p.fillPath(path, QColor(255, 255, 255, int(10 + 18 * hv)))
            if hv > .01:
                p.setPen(QPen(QColor(243, 217, 139, int(110 * hv)), 1)); p.drawPath(path)
        tint = self.TINT.get(self.key, self.color.name()); ink = "#0B1430" if on else tint
        narrow = R.width() < 150                                   # النوافذ الضيقة: بلا أيقونة كي يظهر الاسم كاملاً
        s = 0 if narrow else min(44, R.height() - 24); ix = R.right() - 2 - s if rtl else R.left() + 2
        if not narrow:
            ix = R.right() - 12 - s if rtl else R.left() + 12
            bgc = QColor("#0B1430" if on else tint); bgc.setAlpha(30 if on else 40)
            pm = design2.disc(self.ICON.get(self.key, "report"), s, ink, bgc, .52, 1.9)
            p.drawPixmap(QRectF(ix, R.center().y() - s / 2, s, s), pm, QRectF(pm.rect()))
        tx = QRectF(R.left() + 10, R.top() + 6, ix - R.left() - 20, R.height() - 12) if rtl else QRectF(ix + s + 10, R.top() + 6, R.right() - ix - s - 20, R.height() - 12)
        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
        f = QFont(self.font()); f.setBold(True)
        from PySide6.QtGui import QFontMetricsF
        for px in (14, 13, 12, 11, 10):
            f.setPixelSize(px)
            if QFontMetricsF(f).horizontalAdvance(self.title) <= tx.width():
                break
        p.setFont(f)
        if self.action:
            p.setPen(QColor("#FFFFFF")); p.drawText(QRectF(tx.x(), tx.y() + 6, tx.width(), 22), al, self.title)
            f.setPixelSize(11); f.setBold(False); p.setFont(f); p.setPen(QColor("#8F9BBF"))
            p.drawText(QRectF(tx.x(), tx.y() + 28, tx.width(), 18), al, theme_tr(self.SUB.get(self.key, self.hint)))
            if self.key == "live":
                d = QPointF(R.left() + 12, R.top() + 12) if rtl else QPointF(R.right() - 12, R.top() + 12)
                p.setPen(Qt.NoPen); p.setBrush(QColor(34, 197, 94, 70)); p.drawEllipse(d, 7, 7); p.setBrush(QColor("#22C55E")); p.drawEllipse(d, 4, 4)
            p.end(); return
        p.setPen(QColor("#0B1430" if on else "#C3CBE6")); p.drawText(QRectF(tx.x(), tx.y() + 2, tx.width(), 20), al, self.title)
        f.setPixelSize(27); f.setBold(True); p.setFont(f); p.setPen(QColor("#0B1430" if on else "#FFFFFF"))
        p.drawText(QRectF(tx.x(), tx.y() + 22, tx.width(), 34), al, self.value)
        p.end()


class StatusDock(QFrame):
    """100.29.0 — شريط الحالات تحت الشريط العائم: نفس شكله (كحلي بحدّ ذهبي رفيع) لكن أكبر وبعرض الشاشة."""
    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QHBoxLayout
        self.setObjectName("statusdock"); self.setFixedHeight(66 if DockItem.LIGHT else 92)
        self.lay = QHBoxLayout(self); m = 7 if DockItem.LIGHT else 10; self.lay.setContentsMargins(m, m, m, m); self.lay.setSpacing(4 if DockItem.LIGHT else 8)

    def add(self, w):
        self.lay.addWidget(w)

    def separator(self):
        from PySide6.QtWidgets import QFrame as _F
        s = _F(); s.setFixedWidth(1); s.setStyleSheet("background: %s; margin: 10px 2px;" % ("#C9D2DF" if DockItem.LIGHT else "rgba(255,255,255,0.12)")); self.lay.addWidget(s)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1); path = QPainterPath(); path.addRoundedRect(r, 26 if not DockItem.LIGHT else 22, 26 if not DockItem.LIGHT else 22)
        if DockItem.LIGHT:                                              # 100.50.1: الرمادي الفضي
            p.fillPath(path, QColor("#E6EAF1")); p.setPen(QPen(QColor("#C9D2DF"), 1.2)); p.drawPath(path); p.end(); return
        g = QLinearGradient(r.topLeft(), r.topRight()); g.setColorAt(0, QColor("#0A1230")); g.setColorAt(1, QColor("#16234F"))
        p.fillPath(path, g)
        p.setPen(QPen(QColor(212, 175, 55, 105), 1.2)); p.drawPath(path)
        p.setPen(QPen(QColor(255, 255, 255, 22), 1)); p.drawLine(QPointF(r.left() + 26, r.top() + 1.5), QPointF(r.right() - 26, r.top() + 1.5))
        p.end()


class NavPopup(QFrame):
    """قائمة منسدلة لمجموعة أقسام (100.11.1 — التصميم المتفق عليه «منسدل»): الضغط على اسم المجموعة بالشريط
    العلوي يُنزل تحته لوحة فيها أيقونات أقسامها الكبيرة مع أسمائها؛ الضغط على أي أيقونة يفتح القسم وتسكّر
    اللوحة، والضغط برّا أو Esc يسكّرها."""
    def __init__(self, parent, title, icon, color, items, on_open):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True); self.setObjectName("navpopup")
        from PySide6.QtWidgets import QLabel, QVBoxLayout, QHBoxLayout
        outer = QVBoxLayout(self); outer.setContentsMargins(10, 10, 10, 14)
        card = QFrame(); card.setObjectName("navpopcard"); outer.addWidget(card)
        try:
            from PySide6.QtWidgets import QGraphicsDropShadowEffect
            sh = QGraphicsDropShadowEffect(card); sh.setBlurRadius(40); sh.setOffset(0, 14); sh.setColor(QColor(15, 23, 42, 70)); card.setGraphicsEffect(sh)
        except Exception:
            pass
        v = QVBoxLayout(card); v.setContentsMargins(10, 10, 10, 10); v.setSpacing(2)
        hd = QHBoxLayout(); ic = QLabel(); ic.setPixmap(theme.badge(icon, color, color, 44).pixmap(44, 44)); hd.addWidget(ic)
        tv = QVBoxLayout(); tv.setSpacing(0); a = QLabel(title); a.setObjectName("navpoptitle"); tv.addWidget(a)
        b = QLabel(theme_tr("%d أقسام") % len(items)); b.setObjectName("navpopsub"); tv.addWidget(b); hd.addLayout(tv); hd.addStretch()
        hd.setContentsMargins(6, 2, 6, 6); v.addLayout(hd)
        sep = QFrame(); sep.setFixedHeight(1); sep.setStyleSheet("background:#F1ECDD"); v.addWidget(sep)
        # 100.28.0 — التصميم المعتمد: قائمة صغيرة مختصرة، الأقسام تحت بعضها بأيقونات ناعمة خفيفة (بدل شبكة أيقونات كبيرة)
        from PySide6.QtWidgets import QPushButton
        self.tiles = []
        rh, isz = (54, 42) if len(items) <= 8 else (46, 36)              # 100.29.0: المجموعات الطويلة تبقى ضمن الشاشة
        for key, t, ic_name, c1, c2 in items:
            row = QPushButton(); row.setObjectName("navlistbtn"); row.setCursor(Qt.PointingHandCursor); row.setMinimumHeight(rh); row.setToolTip(t)
            rl = QHBoxLayout(row); rl.setContentsMargins(8, 5, 12, 5); rl.setSpacing(14)       # 100.29.0: أيقونات أكبر وأوضح مع الاسم
            il = QLabel(); il.setPixmap(theme.soft(ic_name, isz).pixmap(isz, isz)); il.setAttribute(Qt.WA_TransparentForMouseEvents)
            tl = QLabel(t); tl.setObjectName("navlisttext"); tl.setAttribute(Qt.WA_TransparentForMouseEvents)
            rl.addWidget(il); rl.addWidget(tl, 1); row.setMinimumWidth(tl.sizeHint().width() + 70)
            row.key = key; row.clicked.connect(lambda _=False, k=key: (self.close(), on_open(k))); v.addWidget(row); self.tiles.append(row)
        card.setMinimumWidth(380)

    def show_under(self, anchor):
        """تظهر تحت زر المجموعة، محاذاة طرفه (يمين بالعربي) وضمن حدود الشاشة."""
        from PySide6.QtCore import QPoint
        self.adjustSize(); rtl = anchor.layoutDirection() == Qt.RightToLeft
        gp = anchor.mapToGlobal(QPoint(anchor.width() if rtl else 0, anchor.height() - 4))
        x = gp.x() - self.width() + 10 if rtl else gp.x() - 10
        scr = anchor.screen().availableGeometry() if anchor.screen() else None
        if scr is not None:
            x = max(scr.left() + 4, min(x, scr.right() - self.width() - 4))
        self.move(x, gp.y()); self.show()


def theme_tr(s):
    try:
        from ..i18n import T
        return T(s)
    except Exception:
        return s
