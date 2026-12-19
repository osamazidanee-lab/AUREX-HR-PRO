"""شجرة الترابط «المجرّة» + الوضع الحالي — تصميم 10.11.0 (LinkTree.dc.html و LiveStatus.dc.html).
المجرّة: AUREX بالمركز، حلقتان من الأجزاء، خطوط ملوّنة حسب نوع الربط عليها نقاط مضيئة تتحرك باتجاه البيانات،
وكل جزء قابل للضغط فتظهر لوحة جانبية: ما هو؟ كيف يرتبط؟ كيف تتحكم به؟ مع حالته الحيّة."""
import math
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget
from . import fonts, theme

LINK = {"lan": ("#10B981", "شبكة محلية"), "net": ("#7C3AED", "إنترنت"), "app": ("#2563EB", "داخل البرنامج"), "ctl": ("#F59E0B", "تحكم وصلاحيات")}

# (المفتاح، الاسم، الأيقونة، لون1، لون2، الحلقة 0=داخلية صغيرة 1=وسطى 2=خارجية، الزاوية بالدرجات، الأب، نوع الخط، ما هو، كيف يرتبط، كيف تتحكم)
NODES = [
    ("sync", "السحب التلقائي", "refresh", "#38BDF8", "#0284C7", 1, -90, None, "app", "يسحب البصمات من الأجهزة كل عدة دقائق بلا تدخل.",
     "يعمل بخيط بالخلفية داخل البرنامج ويحدّث الحضور والتنبيهات.", "من «إعدادات الأجهزة»: الفترة وتفعيل السحب."),
    ("devices", "أجهزة البصمة", "finger", "#22D3EE", "#0891B2", 2, -90, "sync", "lan", "تسجّل حضور الموظفين بالإصبع أو الوجه أو البطاقة أو كلمة المرور.",
     "متصلة بالبرنامج عبر الشبكة المحلية: سحب البصمات منها، وإرسال الموظفين إليها.", "من «أجهزة البصمة»: إضافة، فحص، سحب، إرسال، تفعيل بصمة."),
    ("mobsrv", "خادم الجوال", "device", "#34D399", "#059669", 1, -30, None, "app", "خادم صغير داخل البرنامج يستقبل بصمات وطلبات تطبيق الموظفين.",
     "يعمل على منفذ بالشبكة المحلية، والجوالات المرتبطة تتصل به.", "من «ربط الجوال»: التفعيل، المنفذ، ربط الأجهزة."),
    ("mobapp", "تطبيق الجوال", "phone", "#4ADE80", "#16A34A", 2, -30, "mobsrv", "lan", "تطبيق AUREX للموظفين: بصمة بالموقع، طلبات، قسائم.",
     "يتصل بخادم الجوال بالشبكة المحلية بمفتاح خاص لكل جهاز.", "من «تحكم تطبيق الموظفين»: الصلاحيات والخدمات."),
    ("tgrep", "تقارير تيليجرام", "telegram", "#A78BFA", "#7C3AED", 1, 30, None, "app", "تقارير يومية وتنبيهات فورية للإدارة.",
     "تُبنى داخل البرنامج وتُرسل عبر البوت.", "من «إعدادات الأجهزة»: المواعيد والمستلمون."),
    ("tgbot", "بوت تيليجرام", "telegram", "#38BDF8", "#2563EB", 2, 30, "tgrep", "net", "بوت الشركة على تيليجرام.",
     "يتصل بخوادم تيليجرام عبر الإنترنت بالتوكن.", "من «إعدادات الأجهزة»: التوكن والأوامر."),
    ("perms", "الصلاحيات", "shield", "#FBBF24", "#D97706", 1, 90, None, "app", "صلاحيات كل مستخدم على الصفحات والأزرار والأقسام.",
     "تُطبَّق على كل صفحة وزر عند الدخول.", "من «المستخدمون والصلاحيات»."),
    ("users", "المستخدمون", "customers", "#FCD34D", "#EAB308", 2, 90, "perms", "ctl", "حسابات من يدخل البرنامج.",
     "كل مستخدم مرتبط بدور وصلاحيات ونطاق أقسام.", "إضافة/إيقاف المستخدمين وكلمات المرور."),
    ("backup", "النسخ الاحتياطي", "save", "#2DD4BF", "#0D9488", 1, 150, None, "app", "نسخ مشفّرة من قاعدة البيانات تلقائياً.",
     "يقرأ القاعدة ويحفظ ملفاً مشفّراً بكلمة سر النسخ.", "من «النسخ الاحتياطي»: الجدولة والاستعادة."),
    ("bfile", "ملف النسخة", "lock", "#5EEAD4", "#14B8A6", 2, 150, "backup", "lan", "ملف النسخة على هذا الجهاز أو مجلد مشترك.",
     "يُحفظ بالمجلد الذي تختاره.", "اختيار المجلد وعدد النسخ المحفوظة."),
    ("update", "التحديث التلقائي", "upload", "#C084FC", "#9333EA", 1, 210, None, "app", "يفحص وجود نسخة أحدث من البرنامج.",
     "يقرأ latest.json من مستودع البرنامج.", "من «التحديث»: فحص وتنزيل."),
    ("github", "GitHub", "cycle", "#C4B5FD", "#8B5CF6", 2, 210, "update", "net", "مستودع البرنامج الرسمي.",
     "عبر الإنترنت (HTTPS) بتوقيع SHA-256 للملف.", "لا يحتاج ضبطاً."),
    ("crypto", "التشفير", "lock", "#93C5FD", "#3B82F6", 0, 240, None, "app", "تشفير الحقول الحساسة (الرواتب، البنوك، الهوية).",
     "مفتاح القاعدة يفك التشفير داخل البرنامج فقط.", "تلقائي: كلمة سر القاعدة."),
    ("license", "الترخيص", "key", "#FDBA74", "#F59E0B", 0, 0, None, "ctl", "ترخيص هذا الجهاز وحدوده.",
     "يُتحقق منه عند كل تشغيل.", "من «الترخيص»."),
    ("audit", "سجل التدقيق", "list", "#7DD3FC", "#0EA5E9", 0, 120, None, "app", "سجل كل عملية: من فعل ماذا ومتى.",
     "كل صفحة تكتب فيه عند الحفظ والحذف والتصدير.", "من «سجل التدقيق»: بحث وتصدير."),
]


class Galaxy(QWidget):
    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent); self.t = 0.0; self.sel = "devices"; self.state = {}; self._hit = []
        self.setMinimumSize(620, 560); self.setMouseTracking(True)
        self.timer = theme.vis_timer(self, 45, self._tick)              # 100.37.1: الحركة والودجت ظاهر بس

    def _tick(self):
        self.t = (self.t + 0.012) % 1000; self.update()

    def set_state(self, state):
        self.state = state or {}; self.update()

    def _pos(self):
        w, h = self.width(), self.height(); cx, cy = w / 2.0, h / 2.0; R = min(w, h) / 2 - 58
        rad = {0: R * 0.40, 1: R * 0.64, 2: R * 0.98}; out = {}
        for n in NODES:
            a = math.radians(n[6]); r = rad[n[5]]
            out[n[0]] = QPointF(cx + r * math.cos(a), cy + r * math.sin(a))
        return QPointF(cx, cy), rad, out

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        bg = QLinearGradient(0, 0, w, h); bg.setColorAt(0, QColor("#F4F8FF")); bg.setColorAt(1, QColor("#F3EEFF"))
        path = QPainterPath(); path.addRoundedRect(QRectF(0, 0, w, h), 22, 22); p.fillPath(path, QBrush(bg))
        c, rad, pos = self._pos()
        for k in (0, 1, 2):                                       # مدارات منقّطة
            pen = QPen(QColor(124, 58, 237, 40), 1, Qt.DashLine); p.setPen(pen); p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, rad[k] + (6 if k == 2 else 0), rad[k] + (6 if k == 2 else 0))
        for n in NODES:                                           # خطوط + نقاط متحركة
            a = c if n[7] is None else pos[n[7]]; b = pos[n[0]]; col = QColor(LINK[n[8]][0])
            pen = QPen(col, 1.6, Qt.DashLine); pen.setDashPattern([3, 3]); p.setPen(pen); p.drawLine(a, b)
            for j in range(2):
                f = (self.t * 3 + j * 0.5 + hash(n[0]) % 7 / 7.0) % 1.0
                q = QPointF(a.x() + (b.x() - a.x()) * f, a.y() + (b.y() - a.y()) * f)
                p.setPen(Qt.NoPen); p.setBrush(col); p.drawEllipse(q, 3.6, 3.6)
        cr = min(w, h) * 0.115                                    # الشمس بالمركز
        pulse = 1 + 0.04 * math.sin(self.t * 12)
        g = QRadialGradient(c, cr * 1.7 * pulse); g.setColorAt(0, QColor(99, 102, 241, 90)); g.setColorAt(1, QColor(99, 102, 241, 0))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(c, cr * 1.7 * pulse, cr * 1.7 * pulse)
        cg = QLinearGradient(c.x() - cr, c.y() - cr, c.x() + cr, c.y() + cr); cg.setColorAt(0, QColor("#2563EB")); cg.setColorAt(1, QColor("#7C3AED"))
        p.setBrush(cg); p.setPen(QPen(QColor(255, 255, 255, 160), 3)); p.drawEllipse(c, cr, cr)
        p.setPen(QColor("#FFFFFF")); f = QFont(fonts.family(), int(cr * 0.26)); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(c.x() - cr, c.y() - cr * 0.45, cr * 2, cr * 0.5), Qt.AlignCenter, "AUREX")
        f2 = QFont(fonts.family(), max(7, int(cr * 0.09))); f2.setBold(True); p.setFont(f2)
        p.drawText(QRectF(c.x() - cr, c.y() + cr * 0.08, cr * 2, cr * 0.22), Qt.AlignCenter, "HR PRO")
        p.setPen(QColor(255, 255, 255, 200)); p.setFont(QFont(fonts.family(), max(7, int(cr * 0.08))))
        p.drawText(QRectF(c.x() - cr, c.y() + cr * 0.3, cr * 2, cr * 0.22), Qt.AlignCenter, "المستودع + القاعدة")
        self._hit = []
        for n in NODES:                                           # العقد
            q = pos[n[0]]; r = {0: 20, 1: 30, 2: 28}[n[5]]
            if n[0] == self.sel:
                hl = QRadialGradient(q, r * 1.9); hl.setColorAt(0, QColor(37, 99, 235, 90)); hl.setColorAt(1, QColor(37, 99, 235, 0))
                p.setPen(Qt.NoPen); p.setBrush(hl); p.drawEllipse(q, r * 1.9, r * 1.9)
                p.setPen(QPen(QColor("#2563EB"), 3)); p.setBrush(QColor("#FFFFFF")); p.drawEllipse(q, r + 5, r + 5)
            ng = QLinearGradient(q.x() - r, q.y() - r, q.x() + r, q.y() + r); ng.setColorAt(0, QColor(n[3])); ng.setColorAt(1, QColor(n[4]))
            p.setPen(QPen(QColor(255, 255, 255, 200), 2)); p.setBrush(ng); p.drawEllipse(q, r, r)
            pm = glyph(n[2], int(r * 1.05)); p.drawPixmap(int(q.x() - pm.width() / 2), int(q.y() - pm.height() / 2), pm)
            st = self.state.get(n[0])
            if st is not None:
                p.setPen(QPen(QColor("#FFFFFF"), 2)); p.setBrush(QColor("#10B981" if st else "#EF4444"))
                p.drawEllipse(QPointF(q.x() + r * 0.72, q.y() - r * 0.72), 5.5, 5.5)
            p.setPen(QColor("#1E293B")); fl = QFont(fonts.family(), 8 if n[5] else 7); fl.setBold(True); p.setFont(fl)
            p.drawText(QRectF(q.x() - 70, q.y() + r + 3, 140, 18), Qt.AlignCenter, n[1])
            self._hit.append((QRectF(q.x() - r, q.y() - r, 2 * r, 2 * r + 20), n[0]))
        p.end()

    def mousePressEvent(self, e):
        pos = e.position()
        for rect, key in self._hit:
            if rect.contains(pos):
                self.sel = key; self.update(); self.picked.emit(key); return

    def mouseMoveEvent(self, e):
        pos = e.position()
        self.setCursor(Qt.PointingHandCursor if any(r.contains(pos) for r, _ in self._hit) else Qt.ArrowCursor)


def glyph(name, size):
    """رمز أبيض فقط (بلا لوح) من مكتبة أيقونات البرنامج."""
    fn = theme.ICONS.get(name) or theme.ICONS["settings"]
    return theme._pix(fn, 128, "#ffffff").scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class InfoPanel(QFrame):
    """اللوحة الجانبية للمجرّة: اسم الجزء، حالته، ما هو، كيف يرتبط، كيف تتحكم به، ودليل الخطوط."""
    def __init__(self):
        super().__init__(); self.setObjectName("galaxyinfo"); self.setFixedWidth(360)
        self.setStyleSheet("QFrame#galaxyinfo{background:#FFFFFF;border:1px solid #E0E7FF;border-radius:22px}QFrame#galaxyinfo QLabel{background:transparent}")
        v = QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 18); v.setSpacing(6)
        k = QLabel("شجرة الترابط · اضغط أي جزء"); k.setStyleSheet("color:#2563EB;font-size:11px;font-weight:700"); v.addWidget(k)
        self.title = QLabel(); self.title.setStyleSheet("font-size:22px;font-weight:900;color:#0B1B3F"); v.addWidget(self.title)
        self.badge = QLabel(); self.badge.setStyleSheet("font-size:11px;font-weight:800"); v.addWidget(self.badge)
        line = QFrame(); line.setFixedHeight(1); line.setStyleSheet("background:#E2E8F0"); v.addWidget(line)
        self.parts = []
        for cap, col in (("ما هو؟", "#B45309"), ("كيف يرتبط؟", "#047857"), ("كيف تتحكم به؟", "#6D28D9")):
            c = QLabel(cap); c.setStyleSheet("color:%s;font-weight:800;font-size:12px;margin-top:8px" % col); v.addWidget(c)
            t = QLabel(); t.setWordWrap(True); t.setStyleSheet("font-size:12.5px;color:#334155"); v.addWidget(t); self.parts.append(t)
        v.addStretch()
        lg = QLabel("دليل الخطوط"); lg.setStyleSheet("font-weight:800;font-size:11px;color:#334155"); v.addWidget(lg)
        lt = QLabel("  ".join("<span style='color:%s'>━</span> %s" % c for c in LINK.values())); lt.setStyleSheet("font-size:11px;color:#475569"); v.addWidget(lt)
        n = QLabel("النقاط المضيئة المتحركة تبيّن اتجاه انتقال البيانات."); n.setStyleSheet("font-size:10px;color:#64748B"); v.addWidget(n)

    def show_node(self, key, status_text="", ok=None):
        n = next(x for x in NODES if x[0] == key)
        self.title.setText(n[1])
        col = "#047857" if ok else ("#B91C1C" if ok is False else "#64748B")
        self.badge.setText("● %s" % status_text if status_text else ""); self.badge.setStyleSheet("font-size:11px;font-weight:800;color:%s" % col)
        for lab, txt in zip(self.parts, n[9:12]):
            lab.setText(txt)


# ------------------------------------------------------------------ الوضع الحالي
class Heartbeat(QWidget):
    def __init__(self):
        super().__init__(); self.setFixedSize(220, 50); self.t = 0
        self.tm = theme.vis_timer(self, 50, self._tick)                 # 100.37.1: الحركة والودجت ظاهر بس

    def _tick(self):
        self.t = (self.t + 4) % self.width(); self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); h = self.height(); m = h / 2
        path = QPainterPath(QPointF(0, m))
        for x, y in ((60, m), (75, m - 18), (90, m), (100, m - 2), (110, m + 16), (122, m - 24), (134, m), (220, m)):
            path.lineTo(x, y)
        p.setPen(QPen(QColor("#34D399"), 2.2)); p.drawPath(path)
        g = QRadialGradient(QPointF(self.t, m), 10); g.setColorAt(0, QColor(16, 185, 129, 200)); g.setColorAt(1, QColor(16, 185, 129, 0))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(QPointF(self.t, m), 10, 10); p.end()


class PulseIcon(QWidget):
    """أيقونة بمربع متدرّج يتنفّس (توهّج متحرك) — لبطاقات الوضع الحالي."""
    def __init__(self, icon, c1, c2, size=52):
        super().__init__(); self.setFixedSize(size + 12, size + 12); self.icon, self.c1, self.c2, self.s, self.t = icon, c1, c2, size, 0.0
        self.tm = theme.vis_timer(self, 60, self._tick)                 # 100.37.1: الحركة والودجت ظاهر بس

    def _tick(self):
        self.t += 0.08; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); o = 6; s = self.s
        a = int(50 + 40 * math.sin(self.t)); glow = QColor(self.c2); glow.setAlpha(max(0, a))
        p.setPen(Qt.NoPen); p.setBrush(glow); p.drawRoundedRect(QRectF(o - 4, o - 2, s + 8, s + 8), 18, 18)
        g = QLinearGradient(o, o, o + s, o + s); g.setColorAt(0, QColor(self.c1)); g.setColorAt(1, QColor(self.c2))
        p.setBrush(g); p.drawRoundedRect(QRectF(o, o, s, s), 16, 16)
        pm = glyph(self.icon, int(s * 0.55))
        p.drawPixmap(int(o + (s - pm.width()) / 2), int(o + (s - pm.height()) / 2), pm); p.end()


TONE = {True: ("#047857", "#10B981", "#34D399", "#059669"), False: ("#B91C1C", "#EF4444", "#F87171", "#DC2626"),
        "warn": ("#B45309", "#F59E0B", "#FBBF24", "#D97706"), None: ("#64748B", "#94A3B8", "#CBD5E1", "#64748B"), "info": ("#1D4ED8", "#3B82F6", "#60A5FA", "#2563EB")}


class StatusCard(QFrame):
    def __init__(self, title, icon, state, status, detail, frac=1.0):
        super().__init__(); fg, dot, c1, c2 = TONE.get(state, TONE[None])
        self.setObjectName("stcard"); warn = state in ("warn", False)
        self.setStyleSheet("QFrame#stcard{background:#FFFFFF;border:1px solid %s;border-radius:20px}QFrame#stcard QLabel{background:transparent}"
                           "QProgressBar{background:#E5E7EB;border:none;border-radius:3px;max-height:6px}QProgressBar::chunk{background:%s;border-radius:3px}"
                           % ("#FCD34D" if warn else "#EEF2F7", dot))
        v = QVBoxLayout(self); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(8)
        top = QHBoxLayout(); top.addWidget(PulseIcon(icon, c1, c2)); col = QVBoxLayout(); col.setSpacing(0)
        t = QLabel(title); t.setStyleSheet("font-size:16px;font-weight:900;color:#0B1B3F"); col.addWidget(t)
        s = QLabel("<span style='color:%s'>●</span> %s" % (dot, status)); s.setStyleSheet("font-size:12px;font-weight:800;color:%s" % fg); col.addWidget(s)
        top.addLayout(col, 1); v.addLayout(top)
        d = QLabel(detail); d.setWordWrap(True); d.setStyleSheet("font-size:11.5px;color:#475569"); v.addWidget(d)
        bar = QProgressBar(); bar.setRange(0, 100); bar.setValue(int(max(0, min(1, frac)) * 100)); bar.setTextVisible(False); v.addWidget(bar)


class LiveStatus(QWidget):
    """رأس «الوضع الحالي» مع نبض + شبكة بطاقات الحالة + آخر الأحداث."""
    def __init__(self, on_check, on_repair):
        super().__init__(); v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(14)
        head = QFrame(); head.setObjectName("sthead"); head.setStyleSheet("QFrame#sthead{background:#FFFFFF;border:1px solid #EEF2F7;border-radius:22px}QFrame#sthead QLabel{background:transparent}")
        h = QHBoxLayout(head); h.setContentsMargins(18, 14, 18, 14)
        h.addWidget(PulseIcon("active", "#34D399", "#059669", 56))
        tc = QVBoxLayout(); tt = QLabel("الوضع الحالي"); tt.setStyleSheet("font-size:24px;font-weight:900;color:#0B1B3F"); tc.addWidget(tt)
        self.sub = QLabel(); self.sub.setStyleSheet("font-size:12px;color:#475569"); tc.addWidget(self.sub); h.addLayout(tc); h.addStretch()
        h.addWidget(Heartbeat()); h.addStretch()
        from PySide6.QtWidgets import QPushButton
        b1 = QPushButton("فحص الاتصال الآن"); b1.setObjectName("primary"); b1.clicked.connect(on_check)
        b2 = QPushButton("إصلاح ملفات النظام"); b2.clicked.connect(on_repair)
        for b in (b1, b2):
            b.setMinimumHeight(42); b.setMinimumWidth(150); h.addWidget(b)
        v.addWidget(head)
        self.grid = QGridLayout(); self.grid.setSpacing(14); v.addLayout(self.grid)
        self.events = QFrame(); self.events.setObjectName("stev"); self.events.setStyleSheet("QFrame#stev{background:#FFFFFF;border:1px solid #EEF2F7;border-radius:20px}QFrame#stev QLabel{background:transparent}")
        self.ev = QGridLayout(self.events); self.ev.setContentsMargins(18, 14, 18, 14); v.addWidget(self.events); v.addStretch()

    def set_cards(self, cards, sub, events):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.hide(); w.deleteLater()
        for i, c in enumerate(cards):
            self.grid.addWidget(StatusCard(*c), i // 4, i % 4)
        self.sub.setText(sub)
        while self.ev.count():
            w = self.ev.takeAt(0).widget()
            if w:
                w.hide(); w.deleteLater()
        t = QLabel("آخر الأحداث"); t.setStyleSheet("font-size:15px;font-weight:900;color:#0B1B3F"); self.ev.addWidget(t, 0, 0, 1, 4)
        for i, (ok, text, when) in enumerate(events[:8]):
            a = QLabel("<span style='color:%s'>●</span>&nbsp; %s" % ("#10B981" if ok else "#EF4444", text)); a.setStyleSheet("font-size:12px;color:#1E293B")
            b = QLabel(when); b.setStyleSheet("font-size:11px;color:#64748B")
            r, c = 1 + i // 2, (i % 2) * 2
            self.ev.addWidget(a, r, c); self.ev.addWidget(b, r, c + 1)
