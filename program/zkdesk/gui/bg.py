"""خلفية متحركة بألوان فاخمة (تتبدّل مع كل قسم) + بلاطات أيقونات زجاجية."""
import math
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget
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
    """خلفية: تدرّج داكن + 4 كرات ضوئية تتحرك ببطء، وتنتقل بسلاسة بين لوحات الألوان.
    FPS 20 بدل 30 (أخف على المعالج بشكل ملحوظ، والفرق البصري غير محسوس عملياً لحركة بطيئة كهاي)، وتوقّف
    الرسم تماماً لما تكون النافذة مصغّرة (Minimize) أو غير ظاهرة — قبل هيك كان الرسم يستمر حتى لو الشاشة
    مصغّرة، وهذا كان يستهلك معالج بلا داعي طول فترة فتح البرنامج (أحد أسباب "البرنامج ثقيل")."""
    FPS = 20

    def __init__(self, parent=None, theme_name="home"):
        super().__init__(parent)
        self.t = 0.0
        self.cur = [QColor(c) for c in PALETTES[theme_name]]
        self.tgt = list(self.cur)
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.setInterval(int(1000 / self.FPS))
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

    def set_theme(self, name):
        self.tgt = [QColor(c) for c in PALETTES.get(name, PALETTES["home"])]

    def tick(self):
        w = self.window()
        if not self.isVisible() or (w and w.isMinimized()):
            return
        self.t += 0.012
        self.cur = [_lerp(a, b, 0.07) for a, b in zip(self.cur, self.tgt)]
        self.update()

    def paintEvent(self, e):
        p = QPainter(self); g = QLinearGradient(0, 0, self.width(), self.height()); g.setColorAt(0, QColor(theme.c("#F5F8FF"))); g.setColorAt(1, QColor(theme.c("#F7F3FF"))); p.fillRect(self.rect(), g); p.end()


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
        fill = QColor(accent); fill.setAlpha(int(14 + 26 * hv)); p.fillPath(path, QColor(theme.c("#FFFFFF"))); p.fillPath(path, fill)
        edge = QColor(accent); edge.setAlpha(int(70 + 185 * hv)); pen = QPen(edge); pen.setWidthF(1.2); p.setPen(pen); p.drawPath(path)
        # شارة الأيقونة: حجم مصغّر وثابت (لا يتبع مقاس النافذة بعد اليوم). كانت هاي البلاطة ترسم شارتها
        # يدوياً بتدرّج لوني صلب (bgrad/shine) بمعزل عن theme.badge()، فظلّت على الشكل القديم حتى بعد
        # إعادة تصميم الشارات الزجاجية — الآن تستخدم theme.badge() نفسها (الوهج + الزجاج + اللمعان)
        # تماماً متل باقي البرنامج، وهذا أهم مكان كانت تظهر فيه (كل بلاطات الشاشة الرئيسية).
        sz = max(30, min(58, 40 * self.scale)); badge = QRectF(r.center().x() - sz / 2, r.top() + 10 * self.scale, sz, sz)
        bm = theme.lux(self.icon_name, int(sz)).pixmap(int(sz) * 2, int(sz) * 2)
        p.drawPixmap(QRectF(badge.x(), badge.y(), sz, sz), bm, QRectF(bm.rect()))
        # العنوان فقط (بلا وصف فرعي — ما في مساحة كافية ببلاطة مصغّرة، والوصف أصلاً موجود كـ tooltip).
        p.setPen(QColor(theme.ink("#1E293B"))); f = QFont(self.font()); f.setPointSizeF(max(6.8, 8 * self.scale)); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(r.x() + 3, badge.bottom() + 4, r.width() - 6, 28), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.title)
        p.end()
