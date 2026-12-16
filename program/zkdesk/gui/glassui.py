"""عناصر واجهة زجاجية فخمة مشتركة: لافتة متدرّجة، بطاقات إحصاء، وأقسام زجاجية بأيقونات."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QVBoxLayout
from . import theme
from ..i18n import T


def shadow(w, blur=28, dy=8, alpha=46, color=(40, 60, 140)):
    """100.20.0: ظل حقيقي للأزرار فقط. الظل على اللافتات والبطاقات التي فيها جداول/حركة كان يُعاد حسابه (تمويه) مع كل
    إعادة رسم — أكبر سبب لثقل الواجهة. البطاقات تأخذ حدّاً ناعماً من الثيم بدلاً منه."""
    from PySide6.QtWidgets import QAbstractButton
    if not isinstance(w, QAbstractButton):
        return
    e = QGraphicsDropShadowEffect(w); e.setBlurRadius(blur); e.setOffset(0, dy); e.setColor(QColor(color[0], color[1], color[2], alpha)); w.setGraphicsEffect(e)


def icon_label(name, size=40):
    l = QLabel(); l.setPixmap(theme.lux(name, size).pixmap(size, size)); l.setFixedSize(size + 6, size + 6); l.setAlignment(Qt.AlignCenter); l.setStyleSheet("background:transparent;"); return l


def banner(title, subtitle, icon, c1="#2F5BFF", c2="#19C6B7"):
    """لافتة رأس الصفحة: تدرّج لوني، أيقونة زجاجية كبيرة، عنوان ووصف."""
    f = QFrame(); f.setObjectName("gbanner")
    # 100.11.0: كل لافتات الأقسام بتدرّج «ملكي ذهبي» الموحّد (c1/c2 تبقى للتوافق فقط) + حركة أشكال.
    f.setStyleSheet("QFrame#gbanner{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0F172A,stop:.55 #1E3A8A,stop:1 #B45309);border-radius:22px;}"
                    "QFrame#gbanner QLabel{background:transparent;color:#FFFFFF;}")
    try:
        from .bg import BannerFX
        f._fx = BannerFX(f)
    except Exception:
        pass
    h = QHBoxLayout(f); h.setContentsMargins(22, 16, 22, 16); h.setSpacing(16)
    ib = QFrame(); ib.setFixedSize(64, 64); ib.setStyleSheet("background:rgba(255,255,255,0.22);border:1px solid rgba(255,255,255,0.55);border-radius:20px;")
    il = QHBoxLayout(ib); il.setContentsMargins(0, 0, 0, 0); il.addWidget(icon_label(icon, 38))
    h.addWidget(ib)
    col = QVBoxLayout(); col.setSpacing(2)
    t = QLabel(T(title)); t.setStyleSheet("background:transparent;color:#FFFFFF;font-size:23px;font-weight:900;")
    s = QLabel(T(subtitle)); s.setStyleSheet("background:transparent;color:rgba(255,255,255,0.86);font-size:13px;font-weight:600;"); s.setWordWrap(True)
    col.addWidget(t); col.addWidget(s); h.addLayout(col, 1)
    shadow(f, 34, 10, 70, (30, 70, 200))
    return f


class Stat(QFrame):
    """بطاقة رقم زجاجية: أيقونة ملوّنة + رقم كبير + وصف. set(value) لتحديث الرقم."""
    def __init__(self, icon, caption, accent="#2563EB"):
        super().__init__(); self.setObjectName("gstat")
        self.setStyleSheet("QFrame#gstat{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(255,255,255,0.98),stop:1 rgba(238,244,255,0.88));"
                           "border:1px solid rgba(255,255,255,0.95);border-radius:20px;}QFrame#gstat QLabel{background:transparent;}")
        h = QHBoxLayout(self); h.setContentsMargins(16, 12, 16, 12); h.setSpacing(12)
        ib = QFrame(); ib.setFixedSize(54, 54); ib.setStyleSheet("background:%s1F;border:1px solid %s33;border-radius:18px;" % (accent, accent))
        il = QHBoxLayout(ib); il.setContentsMargins(0, 0, 0, 0); il.addWidget(icon_label(icon, 32)); h.addWidget(ib)
        col = QVBoxLayout(); col.setSpacing(0)
        # 100.39.1: الرقم بلون البطاقة بس مقروء فوق الأبيض (الأصفر/الأخضر الفاتح كانوا ~2:1)
        self.num = QLabel("0"); self.num.setStyleSheet("font-size:28px;font-weight:900;color:%s;" % theme.fit(accent, "#F4F8FF", 3.0))
        cap = QLabel(T(caption)); cap.setStyleSheet("font-size:12.5px;font-weight:700;color:#64748B;")
        col.addWidget(self.num); col.addWidget(cap); h.addLayout(col, 1)
        shadow(self, 22, 6, 34)

    def set(self, v):
        self.num.setText(str(v))


def section(title, icon=None, hint=""):
    """بطاقة زجاجية بعنوان وأيقونة: يرجع (الإطار، التخطيط الداخلي)."""
    f = QFrame(); f.setObjectName("gsec")
    f.setStyleSheet("QFrame#gsec{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 rgba(255,255,255,0.97),stop:1 rgba(244,248,255,0.9));"
                    "border:1px solid rgba(255,255,255,0.95);border-radius:22px;}QFrame#gsec QLabel#gtitle{background:transparent;font-size:16px;font-weight:900;color:#14223F;}")
    v = QVBoxLayout(f); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(8)
    top = QHBoxLayout(); top.setSpacing(10)
    if icon:
        top.addWidget(icon_label(icon, 30))
    tt = QLabel(T(title)); tt.setObjectName("gtitle"); top.addWidget(tt)
    if hint:
        hh = QLabel(T(hint)); hh.setObjectName("hint"); hh.setStyleSheet("background:transparent;color:#64748B;font-size:12px;"); top.addWidget(hh)
    top.addStretch(); v.addLayout(top)
    shadow(f, 26, 8, 36)
    return f, v


def table_style(t):
    """مظهر جدول زجاجي: رأس خفيف وصفوف عالية وتحديد أزرق ناعم."""
    t.verticalHeader().setDefaultSectionSize(40)
    t.setStyleSheet("QTableWidget{background:transparent;border:none;gridline-color:transparent;alternate-background-color:rgba(37,99,235,0.04);}"
                    "QTableWidget::item{padding:4px;border-bottom:1px solid rgba(37,99,235,0.07);}"
                    "QTableWidget::item:selected{background:rgba(37,99,235,0.14);color:#14223F;border-radius:8px;}"
                    "QHeaderView::section{background:transparent;border:none;border-bottom:2px solid rgba(37,99,235,0.18);color:#64748B;font-weight:800;padding:6px;}")
