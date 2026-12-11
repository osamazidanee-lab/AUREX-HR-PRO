"""خلفية متحركة بألوان فاخمة (تتبدّل مع كل قسم) + بلاطات أيقونات زجاجية."""
from PySide6.QtCore import QRectF, QSize, Qt, QTimer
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


def _lerp(a, b, t):
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t), int(a.blue() + (b.blue() - a.blue()) * t))


class AnimatedBackground(QWidget):
    """خلفية «ملكي ذهبي» (100.11.0): أبيض لؤلؤي بلمسة كحلي من فوق وذهبي من تحت، وبقع ضوء تطوف ببطء
    وفقاعات صاعدة. الحركة تعمل بالشاشة الرئيسية فقط (الصفحات الداخلية فيها جداول كبيرة، وإعادة رسمها
    15 مرة بالثانية تثقّل البرنامج)، وتتوقّف تماماً والنافذة مصغّرة أو مخفية."""
    FPS = 15
    BUBBLES = ((.06, 14, 13, 0), (.14, 22, 17, 3), (.22, 10, 11, 6), (.31, 18, 15, 1.5), (.40, 12, 12, 8), (.52, 26, 19, 4), (.61, 9, 10, 2),
               (.69, 16, 14, 7), (.77, 20, 16, .5), (.85, 11, 12, 5), (.92, 24, 18, 9), (.47, 8, 9, 10), (.27, 13, 13, 11), (.73, 10, 11, 12))

    def __init__(self, parent=None, theme_name="home"):
        super().__init__(parent)
        self.t = 0.0; self.moving = False
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.setInterval(int(1000 / self.FPS))
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.set_theme(theme_name)

    def set_theme(self, name):
        """الحركة بالرئيسية فقط؛ باقي الأقسام خلفية ثابتة بنفس الألوان."""
        self.moving = (name == "home")
        if self.moving and not self.timer.isActive():
            self.timer.start()
        elif not self.moving and self.timer.isActive():
            self.timer.stop()
        self.update()

    def tick(self):
        w = self.window()
        if not self.isVisible() or (w and w.isMinimized()):
            return
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QRegion
        old = self._bubble_rects(); self.t += 1.0 / self.FPS
        reg = QRegion()
        for r in old + self._bubble_rects():         # يُعاد رسم مواضع الفقاعات فقط (لا الشاشة كلها) — خفيف جداً
            reg += QRect(int(r.x()) - 3, int(r.y()) - 3, int(r.width()) + 6, int(r.height()) + 6)
        self.update(reg)

    def _bubble_rects(self):
        import math
        W, H = self.width(), self.height(); out = []
        for x, size, dur, delay in self.BUBBLES:
            k = ((self.t + delay) % dur) / dur
            y = H + 30 - k * (H + 80); bx = x * W + 14 * math.sin(k * 6.28)
            out.append(QRectF(bx - size / 2, y - size / 2, size, size))
        return out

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
        import math
        from PySide6.QtGui import QRadialGradient
        self._cache()
        p = QPainter(self); W, H = self.width(), self.height(); t = self.t
        p.drawPixmap(e.rect(), self._base, e.rect())
        if theme.DARK:
            p.end(); return
        (b1, r1), (b2, r2), (b3, r3) = self._blobs
        p.drawPixmap(int(W * .92 - r1), int(H * -.05 - r1), b1)
        p.drawPixmap(int(W * .02 - r2), int(H * 1.02 - r2), b2)
        p.drawPixmap(int(W * .45 - r3), int(H * .45 - r3), b3)
        if self.moving:
            p.setRenderHint(QPainter.Antialiasing)
            for x, size, dur, delay in self.BUBBLES:
                k = ((t + delay) % dur) / dur
                y = H + 30 - k * (H + 80); bx = x * W + 14 * math.sin(k * 6.28)
                a = int(200 * min(1.0, k * 8) * min(1.0, (1 - k) * 3))
                rg = QRadialGradient(bx - size * .15, y - size * .15, size * .6); rg.setColorAt(0, QColor(255, 255, 255, a)); rg.setColorAt(1, QColor(255, 255, 255, a // 6))
                p.setBrush(rg); pen = QPen(QColor(30, 58, 138, a // 3)); pen.setWidthF(1.2); p.setPen(pen)
                p.drawEllipse(QRectF(bx - size / 2, y - size / 2, size, size))
        p.end()


class BannerFX(QWidget):
    """حركة أشكال فوق لافتة كل قسم (100.11.0): دوائر شفافة تدور وتطفو ولمعة ضوء تعبر اللافتة.
    ودجت شفاف لا يستقبل الفأرة، يرسم 20 مرة بالثانية فوق اللافتة وحدها (رخيص)، ويتوقف إذا اللافتة مخفية."""
    def __init__(self, host):
        super().__init__(host)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True); self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.t = 0.0; host.installEventFilter(self); self.setGeometry(host.rect()); self.lower()
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick); self.timer.setInterval(50)

    def showEvent(self, e):                            # تعمل فقط واللافتة ظاهرة فعلاً
        self.timer.start(); super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop(); super().hideEvent(e)

    def eventFilter(self, o, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.Resize:
            self.setGeometry(o.rect())
        return False

    def _tick(self):
        w = self.window()
        if not self.isVisible() or (w and w.isMinimized()):
            return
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


class GlassTile(QAbstractButton):
    """بلاطة زجاجية: شارة أيقونة بتدرّج لوني + عنوان + وصف. تتوهّج عند المرور.
    حجم مصغّر وثابت دائماً (طلب المستخدم المباشر: ما بدو الأيقونات تكبر/تصغر أو "تختفي وترجع" حسب مقاس
    النافذة) — self.scale يبقى 1.0 طول الوقت، وما حدا بينادي set_scale من MainWindow بعد اليوم."""
    BASE_H = 92

    def __init__(self, key, title, icon, c1, c2, sub="", parent=None):
        super().__init__(parent)
        self.key, self.title, self.icon_name, self.c1, self.c2, self.sub = key, title, icon, QColor(c1), QColor(c2), sub
        self.scale = 1.0
        self.setMinimumSize(78, 86); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self.setFixedHeight(self.BASE_H); self.setCursor(Qt.PointingHandCursor); self.setToolTip(sub or title)
        self.hover = 0.0; self.target = 0.0
        self.timer = QTimer(self); self.timer.timeout.connect(self._anim)

    def enterEvent(self, e):
        self.target = 1.0; self.timer.start(16); super().enterEvent(e)

    def leaveEvent(self, e):
        self.target = 0.0; self.timer.start(16); super().leaveEvent(e)

    def _anim(self):
        self.hover += (self.target - self.hover) * 0.25
        if abs(self.target - self.hover) < 0.01:
            self.hover = self.target; self.timer.stop()
        self.update()

    def sizeHint(self):
        # FlowLayout (الحاوي لمجموعات بلاطات الرئيسية) يستخدم sizeHint مباشرة لحساب حجم كل بلاطة. حجم مصغّر
        # وثابت دائماً (self.scale ثابتة على 1.0 — انظر تعليق الصنف أعلاه).
        return QSize(int(104 * self.scale), int(self.BASE_H * self.scale))

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        hv = self.hover; down = self.isDown()
        r = QRectF(self.rect()).adjusted(3, 3 - hv * 2, -3, -3 - hv * 2 + (2 if down else 0))
        path = QPainterPath(); path.addRoundedRect(r, 16, 16)
        # تدرّج البلاطة نفسه أبيض-لافندر فاتح، وحدّ المرور بنفسجي-كهربائي (#2563EB) مطابق لشعار
        # AUREX HR PRO الحقيقي بدل أي لون سابق ما كان له علاقة بالهوية.
        accent = QColor(theme.ICON_COLORS.get(self.icon_name, theme.BLUE)[1])
        if getattr(self, "bare", False):               # 100.11.1: أيقونة بلا إطار (مطابق للتصميم المتفق عليه) — الإطار يظهر بالمرور فقط
            if hv > 0.01:
                fill = QColor(accent); fill.setAlpha(int(26 * hv)); p.fillPath(path, fill)
                edge = QColor(accent); edge.setAlpha(int(120 * hv)); pen = QPen(edge); pen.setWidthF(1.1); p.setPen(pen); p.drawPath(path)
        else:
            fill = QColor(accent); fill.setAlpha(int(14 + 26 * hv)); p.fillPath(path, QColor(theme.c("#FFFFFF"))); p.fillPath(path, fill)
            edge = QColor(accent); edge.setAlpha(int(70 + 185 * hv)); pen = QPen(edge); pen.setWidthF(1.2); p.setPen(pen); p.drawPath(path)
        # شارة الأيقونة: حجم مصغّر وثابت (لا يتبع مقاس النافذة بعد اليوم). كانت هاي البلاطة ترسم شارتها
        # يدوياً بتدرّج لوني صلب (bgrad/shine) بمعزل عن theme.badge()، فظلّت على الشكل القديم حتى بعد
        # إعادة تصميم الشارات الزجاجية — الآن تستخدم theme.badge() نفسها (الوهج + الزجاج + اللمعان)
        # تماماً متل باقي البرنامج، وهذا أهم مكان كانت تظهر فيه (كل بلاطات الشاشة الرئيسية).
        sz = getattr(self, "icon_size", None) or max(30, min(58, 40 * self.scale)); badge = QRectF(r.center().x() - sz / 2, r.top() + 10 * self.scale, sz, sz)
        ck = (int(sz), theme.DARK)
        if getattr(self, "_icon_key", None) != ck:     # 100.11.0: الأيقونة تُرسم مرة واحدة (كانت تُعاد مع كل إطار حركة بالخلفية)
            self._icon_pm, self._icon_key = theme.lux(self.icon_name, int(sz)).pixmap(int(sz) * 2, int(sz) * 2), ck
        bm = self._icon_pm
        p.drawPixmap(QRectF(badge.x(), badge.y(), sz, sz), bm, QRectF(bm.rect()))
        # العنوان فقط (بلا وصف فرعي — ما في مساحة كافية ببلاطة مصغّرة، والوصف أصلاً موجود كـ tooltip).
        p.setPen(QColor(theme.ink("#1E293B"))); f = QFont(self.font()); f.setPointSizeF(max(6.8, 8 * self.scale)); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(r.x() + 3, badge.bottom() + 4, r.width() - 6, 28), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.title)
        p.end()


class StatusTile(QAbstractButton):
    """بلاطة حالة بالشاشة الرئيسية (100.11.0): أيقونة بمربع ملوّن + رقم كبير + اسم الحالة + سطر شرح.
    الضغط عليها يفتح قائمة الموظفين بهذه الحالة بالضبط."""
    def __init__(self, key, title, hint, icon, color, parent=None):
        super().__init__(parent)
        self.key, self.title, self.hint, self.icon_name, self.color = key, title, hint, icon, QColor(color)
        self.value = "—"; self.hover = 0.0; self.target = 0.0
        self.setCursor(Qt.PointingHandCursor); self.setFixedHeight(96); self.setMinimumWidth(130)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self.setToolTip(title)
        self.timer = QTimer(self); self.timer.timeout.connect(self._anim)

    def set_value(self, v):
        self.value = str(v); self.setAccessibleName("%s %s" % (self.title, self.value)); self.update()

    def enterEvent(self, e):
        self.target = 1.0; self.timer.start(16); super().enterEvent(e)

    def leaveEvent(self, e):
        self.target = 0.0; self.timer.start(16); super().leaveEvent(e)

    def _anim(self):
        self.hover += (self.target - self.hover) * 0.25
        if abs(self.target - self.hover) < 0.01:
            self.hover = self.target; self.timer.stop()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        hv = self.hover; rtl = self.layoutDirection() == Qt.RightToLeft
        r = QRectF(self.rect()).adjusted(3, 3 - hv * 2, -3, -3 - hv * 2)
        path = QPainterPath(); path.addRoundedRect(r, 20, 20)
        p.fillPath(path, QColor(theme.c("#FFFFFF")))
        edge = QColor(self.color); edge.setAlpha(int(40 + 180 * hv)); pen = QPen(edge); pen.setWidthF(1.2 + hv); p.setPen(pen); p.drawPath(path)
        s = 42; ix = r.right() - 14 - s if rtl else r.left() + 14
        box = QRectF(ix, r.top() + 12, s, s); bp = QPainterPath(); bp.addRoundedRect(box, 13, 13); p.fillPath(bp, self.color)
        if getattr(self, "_gl", None) is None:
            self._gl = theme._pix(theme.ICONS[self.icon_name], 96, "#ffffff").scaled(26, 26, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        gl = self._gl
        p.drawPixmap(int(box.center().x() - gl.width() / 2), int(box.center().y() - gl.height() / 2), gl)
        f = QFont(self.font()); f.setPixelSize(30); f.setBold(True); p.setFont(f); p.setPen(self.color)
        nr = QRectF(r.left() + 12, r.top() + 10, r.width() - 24 - s - 10, s + 4)
        if rtl:
            nr.moveRight(ix - 10)
        else:
            nr.moveLeft(ix + s + 10)
        p.drawText(nr, (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter, self.value)
        f.setPixelSize(14); p.setFont(f); p.setPen(QColor(theme.ink("#0F172A")))
        p.drawText(QRectF(r.left() + 14, r.top() + 58, r.width() - 28, 20), (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter, self.title)
        f.setPixelSize(11); f.setBold(False); p.setFont(f); p.setPen(QColor(theme.ink("#64748B")))
        p.drawText(QRectF(r.left() + 14, r.top() + 76, r.width() - 28, 16), (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter, self.hint)
        p.end()


class NavPopup(QFrame):
    """قائمة منسدلة لمجموعة أقسام (100.11.1 — التصميم المتفق عليه «منسدل»): الضغط على اسم المجموعة بالشريط
    العلوي يُنزل تحته لوحة فيها أيقونات أقسامها الكبيرة مع أسمائها؛ الضغط على أي أيقونة يفتح القسم وتسكّر
    اللوحة، والضغط برّا أو Esc يسكّرها."""
    def __init__(self, parent, title, icon, color, items, on_open):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True); self.setObjectName("navpopup")
        from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QHBoxLayout
        outer = QVBoxLayout(self); outer.setContentsMargins(10, 10, 10, 14)
        card = QFrame(); card.setObjectName("navpopcard"); outer.addWidget(card)
        try:
            from PySide6.QtWidgets import QGraphicsDropShadowEffect
            sh = QGraphicsDropShadowEffect(card); sh.setBlurRadius(40); sh.setOffset(0, 14); sh.setColor(QColor(15, 23, 42, 70)); card.setGraphicsEffect(sh)
        except Exception:
            pass
        v = QVBoxLayout(card); v.setContentsMargins(18, 14, 18, 12); v.setSpacing(10)
        hd = QHBoxLayout(); ic = QLabel(); ic.setPixmap(theme.badge(icon, color, color, 34).pixmap(34, 34)); hd.addWidget(ic)
        tv = QVBoxLayout(); tv.setSpacing(0); a = QLabel(title); a.setObjectName("navpoptitle"); tv.addWidget(a)
        b = QLabel(theme_tr("%d أقسام") % len(items)); b.setObjectName("navpopsub"); tv.addWidget(b); hd.addLayout(tv); hd.addStretch()
        esc = QLabel(theme_tr("Esc للإغلاق")); esc.setObjectName("navpopsub"); hd.addWidget(esc); v.addLayout(hd)
        cols = 5 if len(items) == 5 else (4 if len(items) > 4 else max(1, len(items)))
        g = QGridLayout(); g.setSpacing(6); self.tiles = []
        for i, (key, t, ic_name, c1, c2) in enumerate(items):
            tile = GlassTile(key, t, ic_name, c1, c2); tile.bare = True; tile.icon_size = 46; tile.setFixedSize(112, 100)
            tile.clicked.connect(lambda _=False, k=key: (self.close(), on_open(k))); g.addWidget(tile, i // cols, i % cols); self.tiles.append(tile)
        v.addLayout(g)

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
