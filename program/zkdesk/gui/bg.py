"""الخلفية الثابتة «ملكي ذهبي»، حركة لافتات الأقسام، شريط الحالات، والقائمة المنسدلة للأقسام."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QSizePolicy, QWidget
from . import theme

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
    """100.14.0 — عنصر بشريط الحالات بنمط «Dock» الماك: أيقونة زجاجية فخمة (تدرّج + لمعة + حلقة ذهبية + ظل) تكبر
    وترتفع عند المرور، والرقم كاملاً واضحاً بجانبها مع اسم الحالة، ونقطة مضيئة تحتها إن كان فيها موظفون."""
    def __init__(self, key, title, hint, icon, color, parent=None, action=False):
        super().__init__(parent)
        self.key, self.title, self.hint, self.icon_name, self.color, self.action = key, title, hint, icon, QColor(color), action
        self.value = "—"; self.hover = 0.0; self.target = 0.0; self._cache = {}
        self.setCursor(Qt.PointingHandCursor); self.setFixedHeight(82); self.setMinimumWidth(90 if action else 150)
        self.setSizePolicy(QSizePolicy.Expanding if not action else QSizePolicy.Fixed, QSizePolicy.Fixed); self.setToolTip("%s — %s" % (title, hint) if hint else title)
        self.timer = QTimer(self); self.timer.timeout.connect(self._anim)

    def set_value(self, v):
        self.value = str(v); self.setAccessibleName("%s %s" % (self.title, self.value)); self.update()

    def enterEvent(self, e):
        self.target = 1.0; self.timer.start(16); super().enterEvent(e)

    def leaveEvent(self, e):
        self.target = 0.0; self.timer.start(16); super().leaveEvent(e)

    def _anim(self):
        self.hover += (self.target - self.hover) * 0.28
        if abs(self.target - self.hover) < 0.01:
            self.hover = self.target; self.timer.stop()
        self.update()

    def _glyph(self, size):
        if size not in self._cache:
            self._cache[size] = theme._pix(theme.ICONS[self.icon_name], 128, "#ffffff").scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return self._cache[size]

    def paintEvent(self, e):
        from PySide6.QtGui import QRadialGradient
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        hv = self.hover; rtl = self.layoutDirection() == Qt.RightToLeft
        R = QRectF(self.rect())
        if hv > 0.01:                                         # خلفية خفيفة عند المرور
            bgp = QPainterPath(); bgp.addRoundedRect(R.adjusted(2, 4, -2, -4), 18, 18); f0 = QColor(self.color); f0.setAlpha(int(22 * hv)); p.fillPath(bgp, f0)
        s = min(46, self.height() - 22) + 10 * hv             # تكبير «الماك» عند المرور (أصغر قليلاً بالشاشات القصيرة)
        cy = R.center().y() - 3 - 4 * hv
        ix = (R.right() - 12 - s) if rtl else (R.left() + 12)
        if self.action:
            ix = R.center().x() - s / 2; cy = R.center().y() - 10 - 4 * hv
        box = QRectF(ix, cy - s / 2, s, s)
        # ظل ناعم تحت الأيقونة
        sh = QRadialGradient(box.center().x(), box.bottom() + 4, s * 0.62); c0 = QColor(self.color.darker(160)); c0.setAlpha(int(70 + 50 * hv)); c1 = QColor(c0); c1.setAlpha(0)
        sh.setColorAt(0, c0); sh.setColorAt(1, c1); p.setPen(Qt.NoPen); p.setBrush(sh); p.drawEllipse(QRectF(box.x() - 4, box.bottom() - 8, s + 8, 18))
        # جسم الأيقونة: تدرّج من فاتح لغامق + حلقة ذهبية رفيعة
        path = QPainterPath(); path.addRoundedRect(box, s * 0.28, s * 0.28)
        g = QLinearGradient(box.topLeft(), box.bottomRight()); g.setColorAt(0, self.color.lighter(135)); g.setColorAt(0.55, self.color); g.setColorAt(1, self.color.darker(150))
        p.fillPath(path, g)
        gold = QColor("#E8C77A"); gold.setAlpha(int(150 + 90 * hv)); pen = QPen(gold); pen.setWidthF(1.4); p.setPen(pen); p.drawPath(path)
        # لمعة زجاجية بالنصف العلوي
        gl = QPainterPath(); gl.addRoundedRect(QRectF(box.x() + 3, box.y() + 3, s - 6, s * 0.45), s * 0.22, s * 0.22)
        sg = QLinearGradient(box.topLeft(), QPointF(box.x(), box.y() + s * 0.5)); w1 = QColor(255, 255, 255, 120); w2 = QColor(255, 255, 255, 0); sg.setColorAt(0, w1); sg.setColorAt(1, w2)
        p.setPen(Qt.NoPen); p.fillPath(gl, sg)
        gpx = self._glyph(int(s * 0.52)); p.drawPixmap(int(box.center().x() - gpx.width() / 2), int(box.center().y() - gpx.height() / 2), gpx)
        f = QFont(self.font())
        if self.action:
            f.setPixelSize(11); f.setBold(True); p.setFont(f); p.setPen(QColor(theme.ink("#0F172A")))
            p.drawText(QRectF(R.x(), box.bottom() + 3, R.width(), 16), Qt.AlignHCenter | Qt.AlignTop, self.title); p.end(); return
        # نقطة «تعمل» تحت الأيقونة إن كان في موظفين بهذه الحالة
        try:
            n = int(self.value)
        except ValueError:
            n = 0
        if n:
            p.setBrush(QColor(self.color)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(box.center().x(), R.bottom() - 5), 2.6, 2.6)
        # الرقم كاملاً + اسم الحالة
        tx = QRectF(R.left() + 10, R.top() + 10, box.left() - R.left() - 20, R.height() - 20) if rtl else QRectF(box.right() + 10, R.top() + 10, R.right() - box.right() - 20, R.height() - 20)
        al = (Qt.AlignRight if rtl else Qt.AlignLeft)
        compact = R.height() < 74                                  # شاشة قصيرة: رقم أصغر شوي وبلا السطر الثالث
        tx.adjust(0, -4 if compact else 0, 0, 0)
        nh = 30 if compact else 36
        f.setPixelSize(26 if compact else 30); f.setBold(True); p.setFont(f); p.setPen(QColor(theme.ink(self.color.darker(115).name())))
        p.drawText(QRectF(tx.x(), tx.y(), tx.width(), nh), al | Qt.AlignVCenter, self.value)
        from PySide6.QtGui import QFontMetricsF
        for px in (13, 12, 11, 10):
            f.setPixelSize(px)
            if QFontMetricsF(f).horizontalAdvance(self.title) <= tx.width():
                break
        p.setFont(f); p.setPen(QColor(theme.ink("#0F172A")))
        p.drawText(QRectF(tx.x(), tx.y() + nh, tx.width(), 18), al | Qt.AlignVCenter, self.title)
        if compact:
            p.end(); return
        f.setPixelSize(10); f.setBold(False); p.setFont(f); p.setPen(QColor(theme.ink("#64748B")))
        p.drawText(QRectF(tx.x(), tx.y() + 53, tx.width(), 14), al | Qt.AlignVCenter, self.hint)
        p.end()


class StatusDock(QFrame):
    """شريط الحالات العلوي بنمط «Dock» الماك (زجاجي عائم بحواف دائرية وحدّ ذهبي رفيع)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QHBoxLayout
        self.setObjectName("statusdock"); self.setFixedHeight(94)
        self.lay = QHBoxLayout(self); self.lay.setContentsMargins(14, 7, 14, 7); self.lay.setSpacing(4)

    def add(self, w):
        self.lay.addWidget(w)

    def separator(self):
        from PySide6.QtWidgets import QFrame as _F
        s = _F(); s.setFixedWidth(1); s.setStyleSheet("background: rgba(180,83,9,0.35); margin: 14px 6px;"); self.lay.addWidget(s)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1); path = QPainterPath(); path.addRoundedRect(r, 26, 26)
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        if theme.DARK:
            g.setColorAt(0, QColor(30, 41, 70, 235)); g.setColorAt(1, QColor(18, 26, 48, 235))
        else:
            g.setColorAt(0, QColor(255, 255, 255, 235)); g.setColorAt(1, QColor(244, 246, 255, 225))
        p.fillPath(path, g)
        pen = QPen(QColor(232, 199, 122, 170)); pen.setWidthF(1.3); p.setPen(pen); p.drawPath(path)
        hl = QPen(QColor(255, 255, 255, 200 if not theme.DARK else 40)); hl.setWidthF(1); p.setPen(hl)
        p.drawLine(QPointF(r.left() + 26, r.top() + 1.5), QPointF(r.right() - 26, r.top() + 1.5))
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
        hd = QHBoxLayout(); ic = QLabel(); ic.setPixmap(theme.badge(icon, color, color, 34).pixmap(34, 34)); hd.addWidget(ic)
        tv = QVBoxLayout(); tv.setSpacing(0); a = QLabel(title); a.setObjectName("navpoptitle"); tv.addWidget(a)
        b = QLabel(theme_tr("%d أقسام") % len(items)); b.setObjectName("navpopsub"); tv.addWidget(b); hd.addLayout(tv); hd.addStretch()
        hd.setContentsMargins(6, 2, 6, 6); v.addLayout(hd)
        sep = QFrame(); sep.setFixedHeight(1); sep.setStyleSheet("background:#F1ECDD"); v.addWidget(sep)
        # 100.28.0 — التصميم المعتمد: قائمة صغيرة مختصرة، الأقسام تحت بعضها بأيقونات ناعمة خفيفة (بدل شبكة أيقونات كبيرة)
        from PySide6.QtWidgets import QPushButton
        self.tiles = []
        for key, t, ic_name, c1, c2 in items:
            row = QPushButton(); row.setObjectName("navlistbtn"); row.setCursor(Qt.PointingHandCursor); row.setMinimumHeight(42); row.setToolTip(t)
            rl = QHBoxLayout(row); rl.setContentsMargins(8, 4, 10, 4); rl.setSpacing(10)       # الأيقونة دائماً ببداية السطر (يمين بالعربي)
            il = QLabel(); il.setPixmap(theme.soft(ic_name, 30).pixmap(30, 30)); il.setAttribute(Qt.WA_TransparentForMouseEvents)
            tl = QLabel(t); tl.setObjectName("navlisttext"); tl.setAttribute(Qt.WA_TransparentForMouseEvents)
            rl.addWidget(il); rl.addWidget(tl, 1); row.setMinimumWidth(tl.sizeHint().width() + 70)
            row.key = key; row.clicked.connect(lambda _=False, k=key: (self.close(), on_open(k))); v.addWidget(row); self.tiles.append(row)
        card.setMinimumWidth(300)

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
