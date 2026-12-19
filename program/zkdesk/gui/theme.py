"""مظهر زجاجي (Glassmorphism) + أيقونات مرسومة بالكود (بلا ملفات خارجية)."""
import os, re, tempfile
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from . import darkmap

QSS = """
/* ===== هوية AUREX HR PRO الصحيحة، "Aurora" (بنفسجي-كهربائي ← مرجاني) =====
   هاد النسخة بتلغي كل تجربة سابقة (الباستيل القديم، وتجربة "الفينيق البرونزي" اللي بُنيت بالغلط على
   شعار قديم باقي بالكود). الألوان هون مُستخرجة حرفياً (بمعالجة صور) من الشعار الحقيقي اللي بعته
   المستخدم نفسه: حرف A بتدرّج من بنفسجي كهربائي (#2563EB) عالطرف الأول لمرجاني-وردي (#2563EB) عالطرف
   التاني، ودائرة "HR" فوشيا-بنفسجية (#2563EB)، فوق خلفية سوداء-كحلية داكنة جداً (#1E293B) أو نسخة
   بخلفية بيضاء-لافندر فاتحة جداً (#F5F8FF). هاي عيّنة مطبّقة الآن على كل شاشات البرنامج، مش الرئيسية
   بس، حسب طلب المستخدم "نبني البرنامج 100% على هاي الهوية". */
QMainWindow, QDialog { background: #F5F8FF; }
QWidget { color: #1E293B; font-size: 13px; }
QStackedWidget, QStackedWidget > QWidget { background: transparent; }
QLabel { background: transparent; }
QGroupBox { background: rgba(255,255,255,0.80); border: 1px solid rgba(37, 99, 235,0.25); border-radius: 14px; margin-top: 16px; padding: 14px 10px 10px 10px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top right; right: 16px; padding: 0 8px; color: #2563EB; }
QListWidget, QTableWidget, QPlainTextEdit, QTextEdit, QTextBrowser { background: rgba(255,255,255,0.92); border: 1px solid rgba(37, 99, 235,0.22); border-radius: 12px; gridline-color: rgba(37, 99, 235,0.13); selection-background-color: rgba(37, 99, 235,0.22); selection-color: #1E293B; alternate-background-color: rgba(37, 99, 235,0.05); }
QHeaderView::section { background: rgba(37, 99, 235,0.14); color: #2563EB; border: none; padding: 6px; font-weight: 700; }
QTableCornerButton::section { background: rgba(37, 99, 235,0.14); border: none; }
QLineEdit, QSpinBox, QComboBox, QDateEdit, QTimeEdit, QDoubleSpinBox { background: rgba(255,255,255,0.97); border: 1px solid rgba(37, 99, 235,0.35); border-radius: 10px; padding: 6px 10px; selection-background-color: #2563EB; selection-color: white; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus, QTimeEdit:focus, QDoubleSpinBox:focus { border: 1px solid #2563EB; background: #ffffff; }
QComboBox QAbstractItemView { background: #ffffff; color: #1E293B; selection-background-color: #F5F8FF; selection-color: #2563EB; border: 1px solid #DBEAFE; border-radius: 8px; }
QPushButton { background: rgba(255,255,255,0.98); border: 1px solid rgba(37, 99, 235,0.38); border-radius: 11px; padding: 7px 16px; font-weight: 600; color: #1E293B; }
QPushButton:hover { background: #F5F8FF; border-color: #2563EB; }
QPushButton:pressed { background: #DBEAFE; }
QPushButton:disabled { color: rgba(30, 41, 59,0.35); border-color: rgba(37, 99, 235,0.18); background: rgba(244, 246, 248,0.8); }
QPushButton:default { background: #2563EB; color: #ffffff; border: 1px solid #2563EB; }
/* أزرار أيقونة صغيرة بحجم ثابت (ببطاقة الجهاز، سحب اسم الجهاز، EN/AR): padding الافتراضي أعلاه
   (7px 16px) يعني 32px حشو أفقي وحده، أكبر من عرض هذه الأزرار (30-40px) بالكامل، فما يضل أي مساحة لرسم
   الرمز/النص، ويظهر الزر فارغاً تماماً بلا أي أيقونة ظاهرة. حشو أصغر بكثير يحل المشكلة. */
QPushButton#iconbtn { padding: 2px; }
QCheckBox, QRadioButton { spacing: 8px; background: transparent; }
QListWidget#side { background: rgba(255,255,255,0.85); border: 1px solid rgba(37, 99, 235,0.25); border-radius: 18px; padding: 8px; outline: none; }
QListWidget#side::item { padding: 11px 10px; margin: 3px 2px; border-radius: 12px; }
QListWidget#side::item:hover { background: rgba(37, 99, 235,0.1); }
QListWidget#side::item:selected { background: #2563EB; border: 1px solid #2563EB; color: #ffffff; }
QScrollBar:vertical { background: transparent; width: 10px; } QScrollBar::handle:vertical { background: rgba(37, 99, 235,0.32); border-radius: 5px; min-height: 24px; }
QScrollBar:horizontal { background: transparent; height: 10px; } QScrollBar::handle:horizontal { background: rgba(37, 99, 235,0.32); border-radius: 5px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QMessageBox, QMessageBox QLabel { background: #ffffff; color: #1E293B; }
QFrame#card { background: rgba(255,255,255,0.82); border: 1px solid rgba(37, 99, 235,0.16); border-radius: 18px; }
QFrame#card QLabel#big { font-size: 34px; font-weight: 700; color: #2563EB; }
QFrame#card QLabel#cap { font-size: 13px; color: #64748B; }
/* بطاقات إحصائية بشارة أيقونة فوق الرقم: سطح أبيض نظيف بحدّ بنفسجي رفيع مأخوذ من ألوان الشعار. */
QFrame#statcard { background: rgba(255,255,255,0.9); border: 1px solid rgba(37, 99, 235,0.18); border-radius: 20px; }
QFrame#statcard QLabel#big { font-size: 30px; font-weight: 700; color: #1E293B; }
QFrame#statcard QLabel#cap { font-size: 12px; color: #2563EB; }
/* نسخة مصغّرة من statcard (صف الإحصائيات بالشاشة الرئيسية بعد طلب المستخدم تصغيرها وجعلها قابلة
   للإخفاء): شارة ورقم وتسمية أصغر بكثير وحشو أقل. */
QFrame#statcardmini { background: rgba(255,255,255,0.9); border: 1px solid rgba(37, 99, 235,0.18); border-radius: 14px; }
QFrame#statcardmini QLabel#big { font-size: 17px; font-weight: 700; color: #1E293B; }
QFrame#statcardmini QLabel#cap { font-size: 9.5px; color: #2563EB; }
/* الشريط العلوي: أسود-كحلي داكن جداً ثابت دائماً (نفس خلفية الشعار الرسمية بالضبط #1E293B)، هوية بصرية
   واحدة "رأس داكن + محتوى فاتح" بدل التصاميم السابقة اللي ما كانت تعكس خلفية الشعار الحقيقية إطلاقاً. */
QFrame#navheader { background: #1E293B; border: 1px solid rgba(0,0,0,0.4); border-radius: 22px; }
QFrame#navheader QLabel#title { color: #F5F8FF; }
QFrame#navheader QLabel#hint { color: #DBEAFE; }
QFrame#navheader QLabel#clock { color: #2563EB; }
QFrame#navheader QLabel#date { color: #DBEAFE; }
/* شريط رفيع زخرفي بتدرّج الشعار بالضبط: بنفسجي كهربائي ← مرجاني ← وردي. */
QFrame#brandstrip { background: #2563EB; border: none; border-radius: 3px; }
/* فاصل رفيع + تسمية صغيرة بين كل مجموعة أقسام وأخرى. */
/* تذييل بأسفل الصفحة الرئيسية، بنفسجي كهربائي يتلاشى للأسود-الكحلي ليغلق "إطار" الهوية حول الصفحة. */
/* شريط التنقّل العلوي (navrow): خلفية بيضاء-لافندر فاتحة شبه شفافة، متناسقة مع خلفية الصفحة. */
QFrame#navrow { background: rgba(255,255,255,0.6); border: none; border-bottom: 1px solid rgba(37, 99, 235,0.2); }
/* شريط القوائم الكلاسيكي: زر نصّي لكل مجموعة + قائمة منسدلة أيقونة/عنوان تحته، بألوان هوية Aurora
   الصحيحة بدل الرمادي الافتراضي لـ Qt أو أي تجربة سابقة. */
QToolButton#navmenubtn { background: transparent; border: none; border-radius: 9px; padding: 6px 12px; font-size: 13px; font-weight: 600; color: #1E293B; }
QToolButton#navmenubtn:hover { background: rgba(37, 99, 235,0.12); }
QToolButton#navmenubtn::menu-indicator { image: none; }
QMenu { background: rgba(255,255,255,0.98); border: 1px solid rgba(37, 99, 235,0.25); border-radius: 12px; padding: 6px; }
QMenu::item { padding: 7px 14px; border-radius: 8px; color: #1E293B; font-size: 13px; }
QMenu::item:selected { background: #F5F8FF; color: #2563EB; }
QMenu::separator { height: 1px; background: rgba(37, 99, 235,0.2); margin: 4px 8px; }
/* مربع البحث العام بالشريط العلوي. */
QLineEdit#gsearch { background: rgba(255,255,255,0.9); border: 1px solid rgba(37, 99, 235,0.28); border-radius: 9px; padding: 5px 10px; font-size: 12px; color: #1E293B; }
QLineEdit#gsearch:focus { border: 1px solid #2563EB; background: #ffffff; }
QPushButton#menubtn { font-size: 18px; font-weight: 700; padding: 4px; border-radius: 10px; }
QPushButton#primary { background: #2563EB; color: #ffffff; border: 1px solid #2563EB; padding: 9px 22px; font-size: 14px; }
QPushButton#primary:hover { background: #2563EB; }
/* بانر ترحيبي أعلى الصفحة الرئيسية: زجاجي شفاف بتدرّج الشعار بالضبط فوق الخلفية الفاتحة. */
QFrame#hero { background: rgba(37, 99, 235,0.16); border-radius: 16px; border: 1px solid rgba(255,255,255,0.75); }
/* رأس نوافذ الإضافة/التعديل: داكن ثابت دائماً (مطابق لمخطط Dialog.dc.html المعتمد)، بنفس منطق شاشة
   الدخول: لا يتبع وضع البرنامج الليلي/النهاري. */
QFrame#dialoghead { background: #1E293B; border-top-left-radius: 14px; border-top-right-radius: 14px; }
QFrame#dialoghead QLabel#dialogheadtitle { color: #F5F8FF; font-size: 14px; font-weight: 800; }
QFrame#dialoghead QLabel#dialogheadsub { color: #DBEAFE; font-size: 10.5px; }
/* واجهة تسجيل الدخول: دائماً داكنة (مطابقة لمخطط التصميم المعتمد Login.dc.html) بغض النظر عن وضع
   البرنامج العام ليلي/نهاري: شاشة الدخول هوية ثابتة لا تتبع تبديل الوضع. */
QWidget#loginwin { background: #1E293B; }
QLabel#logintitle { color: #F5F8FF; font-size: 15px; font-weight: 800; margin-top: 2px; margin-bottom: 4px; }
QLabel#title { font-size: 22px; font-weight: 700; color: #1E293B; }
QLabel#hint { color: #556274; }
QLabel#clock { font-size: 20px; font-weight: 700; color: #2563EB; }
QLabel#date { font-size: 11px; color: #64748B; }
QTabWidget::pane { border: 1px solid rgba(37, 99, 235,0.25); border-radius: 12px; background: rgba(255,255,255,0.78); top: -1px; }
QTabBar::tab { background: rgba(255,255,255,0.85); border: 1px solid rgba(37, 99, 235,0.22); padding: 7px 16px; margin: 2px; border-radius: 10px; }
QTabBar::tab:selected { background: #F5F8FF; color: #2563EB; font-weight: 700; }
QScrollArea { background: transparent; border: 1px solid rgba(37, 99, 235,0.2); border-radius: 12px; }
QScrollArea > QWidget > QWidget { background: transparent; }
/* حبّة زجاجية بنفسجية بدل أي لون سابق. */
/* زر إظهار/إخفاء صف الإحصائيات المصغّرة بالشاشة الرئيسية، حبّة صغيرة خفيفة بدل زر عادي بحجم كامل. */
QPushButton#back { padding: 8px 18px; font-size: 14px; }
QPushButton#bk { padding: 6px 12px; }
QToolTip { background: #1E293B; color: #F5F8FF; border: 1px solid #2563EB; padding: 5px; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { width: 0; border: none; }
QProgressBar { border: 1px solid rgba(37, 99, 235,0.35); border-radius: 8px; text-align: center; background: white; }
QProgressBar::chunk { background: #2563EB; border-radius: 7px; }

QFrame#navrow { background: #1E293B; border: 1px solid #C9A557; border-radius: 14px; }
QFrame#navrow QToolButton#navmenubtn { color: #F3E7C6; font-size: 11px; font-weight: 700; padding: 4px 2px; border: 1px solid transparent; border-radius: 10px; }
QFrame#navrow QToolButton#navmenubtn:hover { background: #1B3D5C; border-color: #C9A557; color: #ffffff; }
"""

def _pix(draw, size=64, color="#ffffff"):
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), size / 14, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin); p.setPen(pen); p.setBrush(Qt.NoBrush)
    draw(p, size); p.end()
    return pm


def _dash(p, s):
    for i, (x, y) in enumerate(((.18, .18), (.55, .18), (.18, .55), (.55, .55))):
        p.drawRoundedRect(QRectF(x * s, y * s, .27 * s, .27 * s), s * .06, s * .06)


def _plus(p, s):
    p.drawEllipse(QRectF(.12 * s, .12 * s, .76 * s, .76 * s)); p.drawLine(QPointF(.5 * s, .3 * s), QPointF(.5 * s, .7 * s)); p.drawLine(QPointF(.3 * s, .5 * s), QPointF(.7 * s, .5 * s))


def _people(p, s):
    p.drawEllipse(QRectF(.34 * s, .14 * s, .32 * s, .32 * s))
    path = QPainterPath(); path.moveTo(.15 * s, .86 * s); path.cubicTo(.15 * s, .56 * s, .85 * s, .56 * s, .85 * s, .86 * s); p.drawPath(path)


def _db(p, s):
    p.drawEllipse(QRectF(.18 * s, .12 * s, .64 * s, .22 * s)); p.drawLine(QPointF(.18 * s, .23 * s), QPointF(.18 * s, .75 * s)); p.drawLine(QPointF(.82 * s, .23 * s), QPointF(.82 * s, .75 * s))
    path = QPainterPath(); path.moveTo(.18 * s, .5 * s); path.arcTo(QRectF(.18 * s, .39 * s, .64 * s, .22 * s), 180, 180); p.drawPath(path)
    path = QPainterPath(); path.moveTo(.18 * s, .75 * s); path.arcTo(QRectF(.18 * s, .64 * s, .64 * s, .22 * s), 180, 180); p.drawPath(path)


def _tg(p, s):
    path = QPainterPath(); path.moveTo(.88 * s, .16 * s); path.lineTo(.12 * s, .46 * s); path.lineTo(.38 * s, .56 * s); path.lineTo(.46 * s, .84 * s); path.lineTo(.6 * s, .64 * s); path.lineTo(.78 * s, .78 * s); path.closeSubpath(); p.drawPath(path)


def _gear(p, s):
    p.drawEllipse(QRectF(.34 * s, .34 * s, .32 * s, .32 * s)); p.drawEllipse(QRectF(.2 * s, .2 * s, .6 * s, .6 * s))
    for a in range(8):
        import math
        x, y = math.cos(a * math.pi / 4), math.sin(a * math.pi / 4)
        p.drawLine(QPointF((.5 + .30 * x) * s, (.5 + .30 * y) * s), QPointF((.5 + .42 * x) * s, (.5 + .42 * y) * s))


def _key(p, s):
    p.drawEllipse(QRectF(.12 * s, .3 * s, .3 * s, .3 * s)); p.drawLine(QPointF(.42 * s, .45 * s), QPointF(.88 * s, .45 * s)); p.drawLine(QPointF(.72 * s, .45 * s), QPointF(.72 * s, .62 * s)); p.drawLine(QPointF(.84 * s, .45 * s), QPointF(.84 * s, .58 * s))


def _shield(p, s):
    path = QPainterPath(); path.moveTo(.5 * s, .1 * s); path.lineTo(.84 * s, .24 * s); path.lineTo(.8 * s, .55 * s); path.cubicTo(.76 * s, .75 * s, .6 * s, .86 * s, .5 * s, .92 * s)
    path.cubicTo(.4 * s, .86 * s, .24 * s, .75 * s, .2 * s, .55 * s); path.lineTo(.16 * s, .24 * s); path.closeSubpath(); p.drawPath(path)
    p.drawLine(QPointF(.36 * s, .5 * s), QPointF(.47 * s, .62 * s)); p.drawLine(QPointF(.47 * s, .62 * s), QPointF(.68 * s, .38 * s))


ICONS = {"dash": _dash, "new": _plus, "customers": _people, "db": _db, "telegram": _tg, "settings": _gear, "key": _key, "shield": _shield}


def _emp(p, s):
    p.drawEllipse(QRectF(.2 * s, .16 * s, .26 * s, .26 * s)); p.drawEllipse(QRectF(.56 * s, .22 * s, .22 * s, .22 * s))
    path = QPainterPath(); path.moveTo(.08 * s, .84 * s); path.cubicTo(.08 * s, .52 * s, .6 * s, .52 * s, .6 * s, .84 * s); p.drawPath(path)
    path = QPainterPath(); path.moveTo(.64 * s, .6 * s); path.cubicTo(.8 * s, .56 * s, .92 * s, .66 * s, .92 * s, .82 * s); p.drawPath(path)


def _building(p, s):
    p.drawRoundedRect(QRectF(.22 * s, .12 * s, .56 * s, .76 * s), s * .05, s * .05)
    for x in (.34, .56):
        for y in (.24, .42, .6):
            p.drawRect(QRectF(x * s, y * s, .1 * s, .08 * s))


def _clock(p, s):
    p.drawEllipse(QRectF(.12 * s, .12 * s, .76 * s, .76 * s)); p.drawLine(QPointF(.5 * s, .5 * s), QPointF(.5 * s, .28 * s)); p.drawLine(QPointF(.5 * s, .5 * s), QPointF(.66 * s, .6 * s))


def _finger(p, s):
    for i, r in enumerate((.12, .22, .32, .42)):
        path = QPainterPath(); path.moveTo((.5 - r) * s, .78 * s); path.arcTo(QRectF((.5 - r) * s, (.5 - r * 1.3) * s, 2 * r * s, 2 * r * 1.3 * s), 180, -180 if i % 2 == 0 else -180); p.drawPath(path)
    p.drawLine(QPointF(.5 * s, .5 * s), QPointF(.5 * s, .85 * s))


def _chart(p, s):
    p.drawLine(QPointF(.14 * s, .86 * s), QPointF(.86 * s, .86 * s))
    for x, h in ((.22, .3), (.42, .5), (.62, .7)):
        p.drawRect(QRectF(x * s, (.86 - h) * s, .14 * s, h * s))


def _money(p, s):
    p.drawEllipse(QRectF(.12 * s, .12 * s, .76 * s, .76 * s)); p.drawLine(QPointF(.5 * s, .26 * s), QPointF(.5 * s, .74 * s))
    path = QPainterPath(); path.moveTo(.62 * s, .38 * s); path.cubicTo(.56 * s, .3 * s, .38 * s, .32 * s, .4 * s, .44 * s); path.cubicTo(.42 * s, .54 * s, .62 * s, .5 * s, .6 * s, .62 * s); path.cubicTo(.58 * s, .7 * s, .4 * s, .7 * s, .36 * s, .6 * s); p.drawPath(path)


def _cal(p, s):
    p.drawRoundedRect(QRectF(.14 * s, .2 * s, .72 * s, .66 * s), s * .06, s * .06); p.drawLine(QPointF(.14 * s, .38 * s), QPointF(.86 * s, .38 * s))
    p.drawLine(QPointF(.34 * s, .12 * s), QPointF(.34 * s, .26 * s)); p.drawLine(QPointF(.66 * s, .12 * s), QPointF(.66 * s, .26 * s))


def _device(p, s):
    p.drawRoundedRect(QRectF(.26 * s, .1 * s, .48 * s, .8 * s), s * .07, s * .07); p.drawRect(QRectF(.34 * s, .18 * s, .32 * s, .22 * s)); p.drawEllipse(QRectF(.4 * s, .52 * s, .2 * s, .2 * s))


def _gift(p, s):
    p.drawRoundedRect(QRectF(.16 * s, .4 * s, .68 * s, .46 * s), s * .05, s * .05); p.drawRect(QRectF(.12 * s, .28 * s, .76 * s, .14 * s))
    p.drawLine(QPointF(.5 * s, .28 * s), QPointF(.5 * s, .86 * s))
    path = QPainterPath(); path.moveTo(.5 * s, .28 * s); path.cubicTo(.3 * s, .06 * s, .16 * s, .26 * s, .5 * s, .28 * s); p.drawPath(path)
    path = QPainterPath(); path.moveTo(.5 * s, .28 * s); path.cubicTo(.7 * s, .06 * s, .84 * s, .26 * s, .5 * s, .28 * s); p.drawPath(path)


def _list(p, s):
    for y in (.26, .5, .74):
        p.drawLine(QPointF(.34 * s, y * s), QPointF(.86 * s, y * s)); p.drawEllipse(QRectF(.14 * s, (y - .04) * s, .08 * s, .08 * s))


def _cycle(p, s):
    path = QPainterPath(); path.arcMoveTo(QRectF(.16 * s, .16 * s, .68 * s, .68 * s), 40); path.arcTo(QRectF(.16 * s, .16 * s, .68 * s, .68 * s), 40, 250); p.drawPath(path)
    p.drawLine(QPointF(.74 * s, .12 * s), QPointF(.8 * s, .3 * s)); p.drawLine(QPointF(.8 * s, .3 * s), QPointF(.62 * s, .34 * s))


def _leave(p, s):
    p.drawEllipse(QRectF(.54 * s, .12 * s, .26 * s, .26 * s))
    path = QPainterPath(); path.moveTo(.1 * s, .86 * s); path.cubicTo(.3 * s, .5 * s, .6 * s, .5 * s, .9 * s, .86 * s); p.drawPath(path); p.drawLine(QPointF(.1 * s, .86 * s), QPointF(.9 * s, .86 * s))


def _lock(p, s):
    p.drawRoundedRect(QRectF(.2 * s, .44 * s, .6 * s, .42 * s), s * .06, s * .06)
    path = QPainterPath(); path.moveTo(.32 * s, .44 * s); path.lineTo(.32 * s, .32 * s); path.arcTo(QRectF(.32 * s, .12 * s, .36 * s, .4 * s), 180, -180); path.lineTo(.68 * s, .44 * s); p.drawPath(path)


def _pm(p, s):
    p.drawLine(QPointF(.18 * s, .3 * s), QPointF(.5 * s, .3 * s)); p.drawLine(QPointF(.34 * s, .14 * s), QPointF(.34 * s, .46 * s)); p.drawLine(QPointF(.5 * s, .74 * s), QPointF(.82 * s, .74 * s))


def _home(p, s):
    path = QPainterPath(); path.moveTo(.12 * s, .48 * s); path.lineTo(.5 * s, .14 * s); path.lineTo(.88 * s, .48 * s); p.drawPath(path)
    p.drawRect(QRectF(.24 * s, .46 * s, .52 * s, .4 * s)); p.drawRect(QRectF(.42 * s, .62 * s, .16 * s, .24 * s))


def _wallet(p, s):
    p.drawRoundedRect(QRectF(.12 * s, .26 * s, .76 * s, .56 * s), s * .08, s * .08); p.drawLine(QPointF(.12 * s, .4 * s), QPointF(.88 * s, .4 * s)); p.drawEllipse(QRectF(.66 * s, .5 * s, .12 * s, .12 * s))


ICONS.update({"wallet": _wallet, "gift": _gift, "list": _list, "cycle": _cycle, "leave": _leave, "lock": _lock, "home": _home, "pm": _pm})
ICONS.update({"emp": _emp, "dept": _building, "shift": _clock, "finger": _finger, "chart": _chart, "money": _money, "cal": _cal, "device": _device})


# ===== أيقونات حالة الحضور اليومي (مطابقة لمخطط التصميم المعتمد: ست حالات مميّزة شكلاً ولوناً) =====
def _active(p, s):
    p.drawEllipse(QRectF(.1 * s, .1 * s, .8 * s, .8 * s))
    path = QPainterPath(); path.moveTo(.3 * s, .51 * s); path.lineTo(.44 * s, .65 * s); path.lineTo(.72 * s, .35 * s); p.drawPath(path)


def _present(p, s):
    p.drawEllipse(QRectF(.3 * s, .08 * s, .3 * s, .3 * s))
    path = QPainterPath(); path.moveTo(.1 * s, .9 * s); path.cubicTo(.1 * s, .64 * s, .34 * s, .54 * s, .5 * s, .58 * s); p.drawPath(path)
    p.drawEllipse(QRectF(.54 * s, .54 * s, .38 * s, .38 * s))
    path2 = QPainterPath(); path2.moveTo(.62 * s, .73 * s); path2.lineTo(.7 * s, .81 * s); path2.lineTo(.85 * s, .64 * s); p.drawPath(path2)


def _late(p, s):
    p.drawEllipse(QRectF(.06 * s, .22 * s, .68 * s, .68 * s))
    p.drawLine(QPointF(.4 * s, .56 * s), QPointF(.4 * s, .38 * s)); p.drawLine(QPointF(.4 * s, .56 * s), QPointF(.56 * s, .66 * s))
    p.drawLine(QPointF(.82 * s, .06 * s), QPointF(.76 * s, .28 * s))
    dot = QPainterPath(); dot.addEllipse(QRectF(.74 * s, .32 * s, .09 * s, .09 * s)); p.fillPath(dot, QBrush(p.pen().color()))


def _pending(p, s):
    p.drawLine(QPointF(.26 * s, .1 * s), QPointF(.74 * s, .1 * s)); p.drawLine(QPointF(.26 * s, .9 * s), QPointF(.74 * s, .9 * s))
    path = QPainterPath(); path.moveTo(.28 * s, .1 * s); path.cubicTo(.28 * s, .35 * s, .48 * s, .42 * s, .52 * s, .5 * s); path.cubicTo(.48 * s, .58 * s, .28 * s, .65 * s, .28 * s, .9 * s); p.drawPath(path)
    path2 = QPainterPath(); path2.moveTo(.72 * s, .1 * s); path2.cubicTo(.72 * s, .35 * s, .52 * s, .42 * s, .48 * s, .5 * s); path2.cubicTo(.52 * s, .58 * s, .72 * s, .65 * s, .72 * s, .9 * s); p.drawPath(path2)


def _leaveday(p, s):
    p.drawLine(QPointF(.5 * s, .92 * s), QPointF(.5 * s, .46 * s))
    path = QPainterPath(); path.moveTo(.5 * s, .48 * s); path.cubicTo(.22 * s, .42 * s, .1 * s, .14 * s, .1 * s, .06 * s); path.cubicTo(.4 * s, .1 * s, .48 * s, .3 * s, .5 * s, .48 * s); p.drawPath(path)
    path2 = QPainterPath(); path2.moveTo(.5 * s, .48 * s); path2.cubicTo(.78 * s, .42 * s, .9 * s, .14 * s, .9 * s, .06 * s); path2.cubicTo(.6 * s, .1 * s, .52 * s, .3 * s, .5 * s, .48 * s); p.drawPath(path2)
    p.drawLine(QPointF(.5 * s, .58 * s), QPointF(.26 * s, .74 * s)); p.drawLine(QPointF(.5 * s, .58 * s), QPointF(.74 * s, .74 * s))


def _checkout(p, s):
    p.drawRoundedRect(QRectF(.18 * s, .1 * s, .42 * s, .8 * s), s * .07, s * .07)
    dot = QPainterPath(); dot.addEllipse(QRectF(.33 * s, .47 * s, .07 * s, .07 * s)); p.fillPath(dot, QBrush(p.pen().color()))
    p.drawLine(QPointF(.6 * s, .36 * s), QPointF(.92 * s, .5 * s)); p.drawLine(QPointF(.92 * s, .5 * s), QPointF(.6 * s, .64 * s))


def _phone(p, s):
    p.drawRoundedRect(QRectF(.3 * s, .06 * s, .4 * s, .88 * s), s * .08, s * .08)
    p.drawLine(QPointF(.44 * s, .16 * s), QPointF(.56 * s, .16 * s))
    dot = QPainterPath(); dot.addEllipse(QRectF(.465 * s, .83 * s, .07 * s, .07 * s)); p.fillPath(dot, QBrush(p.pen().color()))


ICONS.update({"active": _active, "present": _present, "late": _late, "pending": _pending, "leaveday": _leaveday, "checkout": _checkout, "phone": _phone})


# ---- نظام أيقونات أزرار شريط الأدوات (طباعة/تصدير/استيراد/تعديل/حذف/تفعيل) — طلب المستخدم المباشر
# "حط لي جوا داخل التصاميم أيقونات مثل الطباعة، مثل PDF... بدي كل شيء يكون نظام أيقونات".
def _edit(p, s):
    body = QPainterPath(); body.moveTo(.62 * s, .16 * s); body.lineTo(.84 * s, .38 * s); body.lineTo(.4 * s, .82 * s); body.lineTo(.16 * s, .86 * s); body.lineTo(.2 * s, .62 * s); body.closeSubpath()
    p.drawPath(body); p.drawLine(QPointF(.55 * s, .23 * s), QPointF(.77 * s, .45 * s))


def _trash(p, s):
    p.drawLine(QPointF(.2 * s, .28 * s), QPointF(.8 * s, .28 * s)); p.drawLine(QPointF(.38 * s, .14 * s), QPointF(.62 * s, .14 * s))
    p.drawLine(QPointF(.26 * s, .28 * s), QPointF(.3 * s, .9 * s)); p.drawLine(QPointF(.74 * s, .28 * s), QPointF(.7 * s, .9 * s)); p.drawLine(QPointF(.3 * s, .9 * s), QPointF(.7 * s, .9 * s))
    p.drawLine(QPointF(.42 * s, .4 * s), QPointF(.44 * s, .78 * s)); p.drawLine(QPointF(.58 * s, .4 * s), QPointF(.56 * s, .78 * s))


def _print(p, s):
    p.drawRoundedRect(QRectF(.16 * s, .34 * s, .68 * s, .36 * s), s * .06, s * .06)
    p.drawRect(QRectF(.3 * s, .1 * s, .4 * s, .26 * s)); p.drawRect(QRectF(.28 * s, .62 * s, .44 * s, .3 * s))


def _power(p, s):
    p.drawLine(QPointF(.5 * s, .14 * s), QPointF(.5 * s, .48 * s))
    arc = QPainterPath(); arc.moveTo(.68 * s, .26 * s); arc.arcTo(QRectF(.16 * s, .22 * s, .68 * s, .68 * s), 55, 250); p.drawPath(arc)


def _upload(p, s):
    p.drawLine(QPointF(.18 * s, .86 * s), QPointF(.82 * s, .86 * s)); p.drawLine(QPointF(.5 * s, .78 * s), QPointF(.5 * s, .22 * s))
    p.drawLine(QPointF(.5 * s, .22 * s), QPointF(.3 * s, .42 * s)); p.drawLine(QPointF(.5 * s, .22 * s), QPointF(.7 * s, .42 * s))


def _download(p, s):
    p.drawLine(QPointF(.18 * s, .86 * s), QPointF(.82 * s, .86 * s)); p.drawLine(QPointF(.5 * s, .14 * s), QPointF(.5 * s, .7 * s))
    p.drawLine(QPointF(.5 * s, .7 * s), QPointF(.3 * s, .5 * s)); p.drawLine(QPointF(.5 * s, .7 * s), QPointF(.7 * s, .5 * s))


ICONS.update({"edit": _edit, "trash": _trash, "print": _print, "power": _power, "upload": _upload, "download": _download})


# ---- أيقونات إضافية: اعتماد/رفض الإجازات، تحديث القوائم، حفظ الإعدادات (نفس نظام الأيقونات أعلاه،
# توسيع للصفحات خارج الموظفين: الإجازات والسلف والمستخدمون وسجل التدقيق وقواعد الرواتب)
def _check(p, s):
    p.drawLine(QPointF(.18 * s, .52 * s), QPointF(.4 * s, .76 * s)); p.drawLine(QPointF(.4 * s, .76 * s), QPointF(.84 * s, .26 * s))


def _ban(p, s):
    p.drawEllipse(QRectF(.16 * s, .16 * s, .68 * s, .68 * s)); p.drawLine(QPointF(.28 * s, .72 * s), QPointF(.72 * s, .28 * s))


def _refresh(p, s):
    arc1 = QPainterPath(); arc1.moveTo(.8 * s, .5 * s); arc1.arcTo(QRectF(.18 * s, .18 * s, .64 * s, .64 * s), 10, 260); p.drawPath(arc1)
    p.drawLine(QPointF(.8 * s, .5 * s), QPointF(.64 * s, .42 * s)); p.drawLine(QPointF(.8 * s, .5 * s), QPointF(.74 * s, .68 * s))


def _save(p, s):
    p.drawRoundedRect(QRectF(.16 * s, .16 * s, .68 * s, .68 * s), s * .08, s * .08)
    p.drawRect(QRectF(.32 * s, .16 * s, .36 * s, .24 * s)); p.drawRoundedRect(QRectF(.28 * s, .54 * s, .44 * s, .3 * s), s * .03, s * .03)


ICONS.update({"check": _check, "ban": _ban, "refresh": _refresh, "save": _save})


def _camera(p, s):
    """100.42.0: كاميرا (نفس رسمة design2.ICONS['camera'] بخط theme)."""
    u = s / 24.0
    p.drawRoundedRect(QRectF(2.5 * u, 6 * u, 13.5 * u, 12 * u), 2.5 * u, 2.5 * u)
    path = QPainterPath(); path.moveTo(16 * u, 10 * u); path.lineTo(21 * u, 7 * u); path.lineTo(21 * u, 17 * u); path.lineTo(16 * u, 14 * u); path.closeSubpath(); p.drawPath(path)


ICONS.update({"camera": _camera})


def icon(name, color="#ffffff"):
    return QIcon(_pix(ICONS[name], 64, color))


def badge(name, c1=None, c2=None, size=44):
    """شارة أيقونة ملوّنة حسب الوظيفة (c1/c2 القديمان لم يعودا مستعملين)."""
    return lux(name, size)


# لون لكل وظيفة: (فاتح، غامق)
BLUE, GREEN, AMBER, VIOLET, ROSE, CYAN, ORANGE = (("#60A5FA", "#2563EB"), ("#34D399", "#059669"), ("#FBBF24", "#D97706"), ("#A78BFA", "#7C3AED"),
                                                ("#FB7185", "#E11D48"), ("#22D3EE", "#0891B2"), ("#FB923C", "#EA580C"))
ICON_COLORS = {"emp": BLUE, "dept": VIOLET, "db": CYAN, "print": BLUE, "ban": ROSE, "key": AMBER, "check": GREEN, "shift": ORANGE, "cal": CYAN,
               "leave": GREEN, "chart": VIOLET, "finger": ROSE, "money": GREEN, "settings": VIOLET, "wallet": AMBER, "gift": ROSE,
               "device": CYAN, "lock": ORANGE, "telegram": BLUE, "shield": BLUE, "list": ORANGE, "edit": AMBER, "trash": ROSE,
               "upload": GREEN, "download": GREEN, "refresh": CYAN, "save": BLUE, "power": ORANGE, "new": GREEN, "customers": BLUE, "camera": AMBER}


def lux(name, size=44, colors=None):
    """أيقونة ملوّنة حسب وظيفتها: لوح بتدرّج لوني ورمز أبيض."""
    c1, c2 = colors or ICON_COLORS.get(name, BLUE)
    s = size * 2
    pm = QPixmap(s, s); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    r = QRectF(2, 2, s - 4, s - 4)
    g = QLinearGradient(r.topLeft(), r.bottomRight()); g.setColorAt(0, QColor(c1)); g.setColorAt(1, QColor(c2))
    p.setPen(Qt.NoPen); p.setBrush(QBrush(g)); p.drawRoundedRect(r, s * .30, s * .30)
    glyph = _pix(ICONS[name], 128, "#ffffff").scaled(int(s * .64), int(s * .64), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    p.drawPixmap((s - glyph.width()) // 2, (s - glyph.height()) // 2, glyph)
    p.end()
    return QIcon(pm)


def lux_pad(name, size=20, pad=3):
    """100.39.1: نفس lux بس بهامش شفاف يمين ويسار — Qt بيلزق الأيقونة بالنص (4px بس)، فالهامش بيبعدها شوي
    بدون ما نغيّر نص الزر. حجم الأيقونة لازم يكون QSize(size + 2*pad, size)."""
    src = lux(name, size).pixmap(size * 2, size * 2)
    pm = QPixmap((size + 2 * pad) * 2, size * 2); pm.fill(Qt.transparent)
    p = QPainter(pm); p.drawPixmap(pad * 2, 0, src); p.end()
    return QIcon(pm)


def soft(name, size=30, color=None):
    """100.28.0 — أيقونة «ناعمة» خفيفة للقوائم المنسدلة: دائرة بلون هادئ شفاف ورمز بخط رفيع بنفس اللون."""
    col = QColor(color or ICON_COLORS.get(name, BLUE)[1]); s = size * 2
    pm = QPixmap(s, s); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    bg = QColor(col); bg.setAlpha(34); p.setPen(Qt.NoPen); p.setBrush(bg); p.drawEllipse(QRectF(1, 1, s - 2, s - 2))
    glyph = _pix(ICONS.get(name, ICONS["list"]), 128, col.name()).scaled(int(s * .56), int(s * .56), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    p.drawPixmap((s - glyph.width()) // 2, (s - glyph.height()) // 2, glyph); p.end()
    return QIcon(pm)


PAGE_QSS = """
QScrollArea#pagescroll { background: transparent; border: none; }
QWidget#page QDateEdit { min-width: 118px; }
QFrame#navrow { background: #FFFFFF; border: 1px solid #DBE4F5; border-radius: 16px; }
QFrame#navrow QToolButton#navtab { color: #475569; background: #F1F5F9; border: 1px solid #E2E8F0; border-radius: 10px; padding: 6px 14px; font-size: 13px; font-weight: 800; }
QFrame#navrow QToolButton#navtab:hover { background: #E0EAFF; color: #1D4ED8; }
QFrame#navrow QToolButton#navtab:checked { color: #ffffff; background: #2563EB; border-color: #2563EB; }
QFrame#navrow QToolButton#navmenubtn { color: #1E293B; font-size: 11px; font-weight: 700; padding: 4px 2px; border: 1px solid transparent; border-radius: 12px; }
QFrame#navrow QToolButton#navmenubtn:hover { background: #EFF6FF; border-color: #93C5FD; color: #1D4ED8; }
QPushButton#seg { background: #FFFFFF; color: #475569; border: 1px solid #DBE4F5; border-radius: 10px; padding: 6px 12px; font-weight: 800; }
QPushButton#seg:checked { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2563EB, stop:1 #6D28D9); color: #FFFFFF; border: 1px solid #2563EB; }
QFrame#loading { background: #FFFFFF; border: 2px solid #93C5FD; border-radius: 16px; }
QFrame#emphead { background: #F0F6FF; border: 1px solid #DBE4F5; border-radius: 14px; }
QLabel#empname { color: #1E293B; font-size: 19px; font-weight: 800; }
QLabel#empnet { background: #ECFDF5; color: #065F46; border-radius: 12px; padding: 9px; font-size: 17px; font-weight: 800; }
QFrame#pagehead { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1E3A8A, stop:.55 #2563EB, stop:1 #7C3AED); border: none; border-radius: 20px; }
QFrame#pagehead QLabel#pagetitle { color: #FFFFFF; font-size: 22px; font-weight: 900; background: transparent; }
QFrame#pagehead QLabel#pagehint { color: rgba(255,255,255,0.88); font-size: 12px; font-weight: 600; background: transparent; }
QFrame#herostat { background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.32); border-radius: 14px; }
QFrame#herostat QLabel { background: transparent; color: #FFFFFF; }
QFrame#glassbar { background: rgba(255,255,255,0.72); border: 1px solid #DCE6FA; border-radius: 16px; }
QFrame#sidereport { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #F5F8FF, stop:1 #EEF2FF); border: 1px solid #DCE6FA; border-radius: 18px; }
QFrame#sidereport QPlainTextEdit { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 6px; }
QWidget#page QPushButton { background: #EFF6FF; color: #1D4ED8; border: 1px solid #93C5FD; border-radius: 10px; padding: 8px 16px; font-weight: 700; }
QWidget#page QPushButton:hover { background: #DBEAFE; }
QWidget#page QPushButton#primary { background: #2563EB; color: #ffffff; border-color: #2563EB; }
QWidget#page QPushButton#primary:hover { background: #1D4ED8; }
QWidget#page QPushButton[role="file"] { background: #047857; color: #ffffff; border-color: #047857; }
QWidget#page QPushButton[role="file"]:hover { background: #065F46; }
QWidget#page QPushButton[role="danger"] { background: #E11D48; color: #ffffff; border-color: #E11D48; }
QWidget#page QPushButton[role="danger"]:hover { background: #BE123C; }
QWidget#page QPushButton:disabled { background: #E2E8F0; color: #94A3B8; border-color: #E2E8F0; }
QWidget#page QPushButton#iconbtn { padding: 2px; }
QWidget#page QHeaderView::section { background: #DBEAFE; color: #1E3A8A; border: none; padding: 9px; font-weight: 800; }
QWidget#page QHeaderView#rownum::section, QHeaderView#rownum::section { background: transparent; color: #94A3B8; border: none; padding: 0; font-weight: 600; }
QWidget#page QTabBar::tab { padding: 8px 20px; font-weight: 700; }
QWidget#page QTabBar::tab:selected { background: #2563EB; color: #ffffff; border-color: #2563EB; }
QCheckBox::indicator, QListWidget::indicator, QTableWidget::indicator { width: 20px; height: 20px; border: 2px solid #64748B; border-radius: 5px; background: #ffffff; }
QCheckBox::indicator:checked, QListWidget::indicator:checked, QTableWidget::indicator:checked { background: #2563EB; border-color: #2563EB; image: url(@TICK@); }
QCheckBox::indicator:disabled { background: #C5CED6; border-color: #8A97A3; }
"""


def _tick_png():
    """علامة صح بيضاء تُرسم وقت التشغيل وتُحفظ بملف مؤقت ليقرأها QSS."""
    path = os.path.join(tempfile.mkdtemp(prefix="aurex_ui_"), "tick.png")
    pm = QPixmap(40, 40); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#ffffff"), 6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawLine(QPointF(8, 21), QPointF(17, 30)); p.drawLine(QPointF(17, 30), QPointF(32, 11)); p.end()
    pm.save(path, "PNG")
    dash = QPixmap(40, 40); dash.fill(Qt.transparent)                  # 100.33.0: علامة «جزئي» للمربع نصف المحدد
    p = QPainter(dash); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#B45309"), 6, Qt.SolidLine, Qt.RoundCap)); p.drawLine(QPointF(11, 20), QPointF(29, 20)); p.end()
    dash.save(os.path.join(os.path.dirname(path), "dash.png"), "PNG")
    return path.replace("\\", "/")


def check_qss(dark=False):
    """100.33.0: مربعات الصح بكل البرنامج — أكبر، أخضر واضح وعلامة ✓ بيضاء، ونصف محدد برتقالي.
    تُضاف آخر الستايل (بعد تحويل الألوان) لتبقى خضراء بالنهاري والليلي."""
    tick = _TICK[0] if _TICK else ""
    dash = tick.rsplit("/", 1)[0] + "/dash.png" if tick else ""
    off_bg, off_bd, hov = ("#0F1A33", "#5B6B8C", "#22C55E") if dark else ("#FFFFFF", "#94A3B8", "#16A34A")
    sel = "QCheckBox::indicator, QListWidget::indicator, QTableWidget::indicator, QTreeWidget::indicator, QGroupBox::indicator"
    on = sel.replace("::indicator", "::indicator:checked")
    return ("%s { width: 22px; height: 22px; border: 2px solid %s; border-radius: 7px; background: %s; }\n" % (sel, off_bd, off_bg)
            + "%s { border-color: %s; }\n" % (sel.replace("::indicator", "::indicator:hover"), hov)
            + '%s { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #22C55E, stop:1 #15803D); border-color: #15803D; image: url("%s"); }\n' % (on, tick)
            + '%s { background: #FEF3C7; border-color: #F59E0B; image: url("%s"); }\n' % (sel.replace("::indicator", "::indicator:indeterminate"), dash)
            + "QCheckBox::indicator:disabled, QTableWidget::indicator:disabled { background: %s; border: 2px dashed %s; }\n" % ("#1A2440" if dark else "#F1F5F9", "#3B4A6B" if dark else "#CBD5E1")
            + "QCheckBox::indicator:checked:disabled { background: #86EFAC; border: 2px solid #86EFAC; }\n"
            + "QCheckBox { spacing: 9px; }\n")


LIGHT_QSS = """
QFrame#navheader { background: #FFFFFF; border: 1px solid #DBE4F5; border-radius: 20px; }
QFrame#navheader QLabel#title { color: #1E293B; }
QFrame#navheader QLabel#hint { color: #475569; }
QFrame#navheader QLabel#clock { color: #2563EB; }
QFrame#navheader QLabel#date { color: #64748B; }
QFrame#brandstrip { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C3AED, stop:.35 #2563EB, stop:.65 #06B6D4, stop:.85 #10B981, stop:1 #F59E0B); }
QFrame#hero { background: #FFFFFF; border: 1px solid #DBE4F5; border-radius: 18px; }
QFrame#card { background: #FFFFFF; border: 1px solid #DBE4F5; border-radius: 18px; }
QFrame#dialoghead { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #E0EAFF, stop:1 #EDE9FE); }
QFrame#dialoghead QLabel#dialogheadtitle { color: #1E293B; }
QFrame#dialoghead QLabel#dialogheadsub { color: #475569; }
"""

# شاشات الدخول وقاعدة البيانات: فاتحة دائماً
AUTH_QSS = """
QDialog#authwin { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #EEF4FF, stop:1 #F3EEFF); }
QDialog#authwin QFrame#authcard { background: #FFFFFF; border: 1px solid #DBE4F5; border-radius: 18px; }
QDialog#authwin QLabel { color: #1E293B; }
QDialog#authwin QLabel#authtitle { font-size: 18px; font-weight: 800; }
QDialog#authwin QLabel#authsub { color: #64748B; font-size: 12px; }
QDialog#authwin QLabel#authfield { color: #334155; font-weight: 700; }
QDialog#authwin QLabel#authwarn { background: #FEF3C7; color: #92400E; border: 1px solid #FCD34D; border-radius: 10px; padding: 8px 10px; font-size: 11px; }
QDialog#authwin QLabel#autherr { color: #E11D48; font-weight: 700; }
QDialog#authwin QLineEdit { background: #F8FAFF; color: #1E293B; border: 2px solid #C7D7FE; border-radius: 11px; padding: 6px 10px; font-size: 14px; }
QDialog#authwin QLineEdit:focus { background: #FFFFFF; border-color: #2563EB; }
QDialog#authwin QCheckBox { color: #334155; }
QDialog#authwin QPushButton { background: #FFFFFF; color: #475569; border: 1px solid #CBD5E1; border-radius: 11px; padding: 9px 22px; font-weight: 700; }
QDialog#authwin QPushButton#primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C3AED, stop:1 #2563EB); color: #ffffff; border: none; font-size: 14px; }
"""

_TICK = []
DARK = False

# 100.11.0 — هوية «ملكي ذهبي» (اختيار المستخدم من تصاميم الواجهات): كحلي ملكي بدل الأزرق الكهربائي،
# وذهبي برونزي بدل البنفسجي في كل البرنامج — في الأنماط العامة وفي الأنماط المضمّنة بكل صفحة معاً.
ROYAL = (("#2563EB", "#1B2A5E"), ("#2563eb", "#1B2A5E"), ("#1D4ED8", "#0B1430"), ("#1d4ed8", "#0B1430"), ("#7C3AED", "#B8901F"), ("#7c3aed", "#B8901F"),
         ("#6D28D9", "#8A6D1F"), ("#93C5FD", "#C7D2FE"), ("#BFD3FE", "#C7D2FE"), ("#EFF6FF", "#F5F7FF"), ("#DBEAFE", "#E0E7FF"),
         ("rgba(37, 99, 235,", "rgba(27, 42, 94,"), ("rgba(37,99,235,", "rgba(27,42,94,"))


# 100.39.1: الرمادي الباهت للنصوص الثانوية كان تباينه 2.5–3.7 فوق الأبيض (ما بينقرأ منيح) — بنغمّقه شوي
# بنفس درجته (≥ 4.5:1 فوق الأبيض والبيج) بكل خصائص «color:» بس، مش الخلفيات والحدود ولا حالة «معطّل».
MUTED_FIX = {"#8a8fa3": "#5F6479", "#8a93ad": "#5D6683", "#9aa3bd": "#646E8C", "#7a84a3": "#5B6585",
             "#9aa0b5": "#636A84", "#94a3b8": "#5A6A80", "#a0aec0": "#5A6A80", "#9ca3af": "#6B7280",
             "#64748b": "#5A6A80"}
_MUTED_RE = re.compile(r"(?<![\w-])(color\s*:\s*)(#[0-9a-fA-F]{6})\b")
_RULE_RE = re.compile(r"([^{}]*)\{([^{}]*)\}")


def legible(css):
    """100.39.1: يغمّق ألوان النص الرمادية الباهتة (MUTED_FIX) — القواعد «:disabled» بتضل باهتة عن قصد."""
    if "color" not in css:
        return css

    def body(b):
        return _MUTED_RE.sub(lambda m: m.group(1) + MUTED_FIX.get(m.group(2).lower(), m.group(2)), b)
    if "{" not in css:
        return body(css)
    return _RULE_RE.sub(lambda m: m.group(0) if ":disabled" in m.group(1) else m.group(1) + "{" + body(m.group(2)) + "}", css)


def royal(qss):
    """يحوّل ألوان الهوية القديمة (أزرق/بنفسجي) إلى الكحلي الملكي والذهبي."""
    for a, b in ROYAL:
        qss = qss.replace(a, b)
    return legible(qss)


ROYAL_QSS = """
QMainWindow, QDialog { background: #EEF0F6; }
QFrame#navheader { background: rgba(255,255,255,0.82); border: 1px solid #E5E7F0; border-radius: 20px; }
QFrame#brandstrip { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0B1430, stop:.45 #1B2A5E, stop:.8 #B8901F, stop:1 #D4AF37); border-radius: 3px; }
QFrame#pagehead { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0B1430, stop:.55 #1B2A5E, stop:1 #8F6D14); border: none; border-radius: 22px; }
QFrame#navrow QToolButton#navtab:checked { color: #ffffff; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0B1430, stop:.6 #1B2A5E, stop:1 #B8901F); border-color: #1B2A5E; }
QPushButton#seg:checked { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1B2A5E, stop:1 #B8901F); color: #FFFFFF; border: 1px solid #1B2A5E; }
QDialog#statusdlg QFrame#statushead { border-radius: 16px; }
QFrame#navheader QFrame#navrow { background: transparent; border: none; border-top: 1px solid #E5E7F0; border-radius: 0; }
QFrame#navrow QToolButton#navtab { color: #1E293B; background: rgba(255,255,255,0.9); border: 1px solid #E2E8F0; border-radius: 12px; padding: 7px 16px; font-size: 13px; font-weight: 800; }
QFrame#navrow QToolButton#navtab:hover { background: #FFFFFF; border-color: #C7D2FE; color: #1B2A5E; }
QFrame#navrow QToolButton#navtab:checked { color: #FFFFFF; border-color: #1B2A5E; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0B1430, stop:.6 #1B2A5E, stop:1 #B8901F); }
QPushButton#homepill { color: #1E293B; background: rgba(255,255,255,0.9); border: 1px solid #E2E8F0; border-radius: 12px; padding: 7px 16px; font-size: 13px; font-weight: 800; }
QPushButton#homepill:hover { border-color: #C7D2FE; color: #1B2A5E; }
QPushButton#homepill:disabled { color: #FFFFFF; border-color: #1B2A5E; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0B1430, stop:.6 #1B2A5E, stop:1 #B8901F); }
QFrame#navpopcard { background: #FFFFFF; border: 1px solid #E5E7F0; border-radius: 22px; }
QLabel#navpoptitle { font-size: 16px; font-weight: 900; color: #0B1430; background: transparent; }
QLabel#navpopsub { font-size: 12px; font-weight: 700; color: #64748B; background: transparent; }
QDialog#statusdlg QFrame#statushead QLabel { background: transparent; color: #FFFFFF; }
/* 100.14.0، الشريط العلوي (الاسم، محلي، نسخة، البحث، الساعة، المستخدم) بلون التصميم المتفق عليه: كحلي ملكي متدرّج للذهبي */
QFrame#navheader { background: qlineargradient(x1:1, y1:0, x2:0, y2:1, stop:0 #0B1430, stop:.55 #1B2A5E, stop:1 #8A6D1F); border: 1px solid rgba(230,195,92,0.55); border-radius: 22px; }
QFrame#navheader QLabel#title { color: #FFFFFF; font-weight: 900; }
QFrame#navheader QLabel#hint { color: #E6C35C; font-weight: 700; }
QFrame#navheader QLabel#clock { color: #FFFFFF; }
QFrame#navheader QLabel#date { color: #E6C35C; }
QFrame#navheader QPushButton#netbtn, QFrame#navheader QPushButton#iconbtn, QFrame#navheader QToolButton, QFrame#navheader QPushButton#menubtn {
    background: rgba(255,255,255,0.12); color: #FFFFFF; border: 1px solid rgba(230,195,92,0.55); border-radius: 11px; }
QFrame#navheader QPushButton#netbtn:hover, QFrame#navheader QPushButton#iconbtn:hover, QFrame#navheader QToolButton:hover { background: rgba(255,255,255,0.22); }
QFrame#navheader QLineEdit { background: rgba(255,255,255,0.95); color: #0B1430; border: 1px solid rgba(230,195,92,0.7); border-radius: 11px; }
QFrame#navheader QFrame#navrow { border-top: 1px solid rgba(230,195,92,0.35); }
QFrame#navrow QToolButton#navtab { color: #FFFFFF; background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.18); }
QFrame#navrow QToolButton#navtab:hover { background: rgba(255,255,255,0.20); border-color: #E6C35C; color: #FFFFFF; }
QFrame#navrow QToolButton#navtab:checked { color: #0B1430; border-color: #E6C35C; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F6DC8F, stop:1 #D4AF37); }
QPushButton#homepill { color: #FFFFFF; background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.18); }
QPushButton#homepill:hover { border-color: #E6C35C; color: #FFFFFF; }
QPushButton#homepill:disabled { color: #0B1430; border-color: #E6C35C; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F6DC8F, stop:1 #D4AF37); }
QPushButton#gearbtn { color: #0B1430; border: 1px solid #E6C35C; border-radius: 11px; padding: 4px 14px; font-weight: 900;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F6DC8F, stop:1 #D4AF37); }
QPushButton#gearbtn:hover { background: #F6DC8F; }
/* ===== 100.28.0، التصميم المعتمد رقم 1 (شكل D): رأس فاتح خفيف + شريط أقسام كحلي عائم في المنتصف ===== */
QFrame#navheader { background: transparent; border: none; border-radius: 0; }
QFrame#navheader QLabel#title { color: #0B1430; font-weight: 900; }
QFrame#navheader QLabel#hint { color: #8A6D1F; font-weight: 700; }
QFrame#navheader QLabel#greet { color: #0B1430; font-size: 19px; font-weight: 900; }
QFrame#navheader QLabel#greetsub { color: #343C55; font-size: 11px; }
QFrame#navheader QLabel#clock { color: #0B1430; }
QFrame#navheader QLabel#date { color: #8A6D1F; }
QFrame#navheader QPushButton#netbtn, QFrame#navheader QPushButton#iconbtn, QFrame#navheader QToolButton, QFrame#navheader QPushButton#menubtn {
    background: #FFFFFF; color: #1B2A5E; border: 1px solid #E3E6EF; border-radius: 13px; }
QFrame#navheader QPushButton#netbtn:hover, QFrame#navheader QPushButton#iconbtn:hover, QFrame#navheader QToolButton:hover { background: #FBF6E8; border-color: #E6C35C; }
QFrame#navheader QLineEdit { background: #FFFFFF; color: #0B1430; border: 1px solid #E6DCC0; border-radius: 13px; padding: 6px 12px; }
QFrame#navheader QLineEdit:focus { border-color: #D4AF37; }
QFrame#navheader QPushButton#hdrpower { background: #FFF5F5; color: #DC2626; border: 1px solid #FECACA; border-radius: 13px; font-size: 16px; font-weight: 900; }
QFrame#navheader QPushButton#hdrpower:hover { background: #FEE2E2; }
QFrame#navheader QToolButton#avatar { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0B1430, stop:1 #1B2A5E); color: #F3D98B;
    border: 2px solid #D4AF37; border-radius: 13px; font-size: 15px; font-weight: 900; }
QFrame#navheader QToolButton#avatar::menu-indicator { image: none; }
QPushButton#gearbtn { color: #1B2A5E; border: 1px solid #E3E6EF; background: #FFFFFF; }
QPushButton#gearbtn:hover { background: #FBF6E8; border-color: #E6C35C; }
QFrame#navrow { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0A1230, stop:1 #16234F); border: 1px solid rgba(212,175,55,0.40); border-radius: 22px; }
QFrame#navheader QFrame#navrow, QFrame#navrow { border-top: 1px solid rgba(212,175,55,0.40); }
QFrame#navrow QToolButton#navtab { color: #C3CBE6; background: transparent; border: 1px solid transparent; border-radius: 16px; padding: 9px 16px; font-size: 13px; font-weight: 800; }
QFrame#navrow QToolButton#navtab:hover { background: rgba(255,255,255,0.10); color: #FFFFFF; border-color: rgba(243,217,139,0.45); }
QFrame#navrow QToolButton#navtab:checked { color: #0B1430; border-color: #F6DC8F; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F6DC8F, stop:1 #D4AF37); }
QPushButton#homepill { color: #C3CBE6; background: transparent; border: 1px solid transparent; border-radius: 16px; padding: 9px 16px; font-size: 13px; font-weight: 800; }
QPushButton#homepill:hover { color: #FFFFFF; border-color: rgba(243,217,139,0.45); background: rgba(255,255,255,0.10); }
QPushButton#homepill:disabled { color: #0B1430; border-color: #F6DC8F; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F6DC8F, stop:1 #D4AF37); }
QFrame#navpopcard { background: #FFFFFF; border: 1px solid #E8E2CF; border-radius: 18px; }
QPushButton#navlistbtn { background: transparent; border: none; border-radius: 11px; }
QPushButton#navlistbtn:hover { background: #F6F2E6; }
QLabel#navlisttext { background: transparent; font-size: 13px; font-weight: 700; color: #26314F; }
/* بطاقات الرئيسية الجديدة (تنبيهات ذكية، توقّع الغد، مناسبات اليوم، مباشر من البوابات، مهامي اليوم) */
QFrame#alertstrip { background: qlineargradient(x1:1, y1:0, x2:0, y2:0, stop:0 #FFF8E6, stop:1 #FFFDF7); border: 1px solid #ECD9A2; border-radius: 16px; }
QFrame#alertstrip QLabel#alerthead { color: #8A6D1F; font-size: 13px; font-weight: 900; }
QFrame#alertstrip QPushButton { background: #FFFFFF; color: #3B4766; border: 1px solid #F0E6C9; border-radius: 11px; padding: 5px 12px; font-size: 12px; font-weight: 700; }
QFrame#alertstrip QPushButton:hover { border-color: #D4AF37; color: #0B1430; }
QFrame#homecard { background: #FFFFFF; border: 1px solid #E3E6EF; border-radius: 20px; }
QFrame#homecard QLabel#cardtitle { color: #0B1430; font-size: 15px; font-weight: 900; }
QFrame#homecard QLabel#cardtag { color: #0B1430; font-size: 10px; font-weight: 900; border-radius: 9px; padding: 1px 8px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F3D98B, stop:1 #D4AF37); }
QFrame#homecard QLabel#cardbig { color: #0B1430; font-size: 38px; font-weight: 900; }
QFrame#homecard QLabel#cardmuted { color: #414A66; font-size: 11px; }
QFrame#homecard QLabel#cardrow { color: #26314F; font-size: 12px; }
QFrame#homecard QLabel#cardempty { color: #464F6C; font-size: 12px; }
QFrame#homecard QPushButton#cardbtn { background: #0B1430; color: #F3D98B; border: none; border-radius: 11px; padding: 6px 12px; font-size: 12px; font-weight: 800; }
QFrame#homecard QPushButton#cardbtn:hover { background: #1B2A5E; }
QFrame#homecard QPushButton#cardlink { background: #FFFFFF; color: #8A6D1F; border: 1px solid #ECD9A2; border-radius: 10px; padding: 3px 10px; font-size: 11px; font-weight: 800; }
QFrame#footbar2 { background: transparent; border: none; }
QFrame#footbar2 QLabel { color: #3E4762; font-size: 11px; background: transparent; }
/* ===== 100.29.0، التصميم المعتمد الثاني: مجموعة أزرار الرأس، تبويبات بأيقونات ذهبية، قوائم منسدلة أكبر ===== */
QFrame#navheader QFrame#hdrgroup { background: #FFFFFF; border: 1px solid #E6E9F2; border-radius: 18px; }
QFrame#navrow QToolButton#navtab { padding: 5px 14px 5px 8px; font-size: 14px; }
QPushButton#homepill { padding: 5px 16px 5px 8px; font-size: 14px; }
QPushButton#navlistbtn { border-radius: 14px; }
QLabel#navlisttext { font-size: 15px; font-weight: 800; color: #14213D; }
QFrame#navpopcard { border-radius: 22px; }
QLabel#navpoptitle { font-size: 17px; font-weight: 900; }
/* جسم الرئيسية (مطابق للتصميم المعتمد) */
QFrame#homecard { border-radius: 22px; }
QFrame#homecard QLabel#cardtitle { font-size: 17px; }
QFrame#homecard QLabel#cardnum { color: #0B1430; font-size: 13px; font-weight: 900; }
QFrame#homecard QFrame#minirow { background: #F8F7F3; border: none; border-radius: 9px; }
QFrame#homecard QLabel#cardrow { font-size: 13px; }
QPushButton#dutytab { background: #F1F3F9; color: #3B4766; border: none; border-radius: 12px; padding: 6px 14px; font-size: 12px; font-weight: 800; }
QPushButton#dutytab:checked { background: #0B1430; color: #F3D98B; }
QPushButton#pendrow, QPushButton#secrow, QPushButton#devrow { background: transparent; border: none; border-bottom: 1px solid #EEF0F6; border-radius: 0; text-align: right; }
QPushButton#pendrow:hover, QPushButton#secrow:hover, QPushButton#devrow:hover { background: #FBF6E8; border-radius: 12px; }
QLabel#pendtitle { color: #0B1430; font-size: 14px; font-weight: 800; }
QLabel#pendnum { background: #0B1430; color: #FFFFFF; border-radius: 10px; min-width: 30px; min-height: 30px; font-size: 13px; font-weight: 900; }
QLabel#pendchip { background: #0B1430; color: #F3D98B; border-radius: 10px; padding: 4px 10px; font-size: 13px; font-weight: 900; }
QPushButton#quicktile { background: #F7F8FC; border: 1px solid #E3E6EF; border-radius: 18px; }
QPushButton#quicktile:hover { border-color: #D4AF37; background: #FFFDF5; }
QLabel#quicktext { color: #0B1430; font-size: 13px; font-weight: 800; background: transparent; }
QFrame#secok { background: #EEF9F2; border: 1px solid #BBE5CB; border-radius: 16px; }
QFrame#secwarn { background: #FFF7E6; border: 1px solid #F3D28B; border-radius: 16px; }
QLabel#sectitle { font-size: 15px; font-weight: 900; }
QLabel#secnum, QLabel#devnum { color: #0B1430; font-size: 14px; font-weight: 900; }
QLabel#devname { color: #0B1430; font-size: 13px; font-weight: 800; }
QFrame#pullbar { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0B1430, stop:1 #1B2A5E); border-radius: 16px; }
QFrame#pullbar QLabel#pulltext { color: #C9D1E8; font-size: 12px; background: transparent; }
QFrame#pullbar QLabel#pullcount { color: #F3D98B; font-size: 18px; font-weight: 900; background: transparent; }
QPushButton#pullbtn { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F6DC8F, stop:1 #D4AF37); color: #0B1430; border: none; border-radius: 11px; padding: 6px 14px; font-size: 12px; font-weight: 900; }
QPushButton#pullbtn:disabled { background: #8A93AD; color: #FFFFFF; }
"""


# 100.12.0 — مركز الإعدادات: لوحات ألوان جاهزة (يدوي/تلقائي) + ألوان مخصّصة يختارها الزبون.
# كل لوحة: (داكن، أساسي، مميِّز، خلفية1، خلفية2، بقعة1، بقعة2، بقعة3) — وتُطبَّق على كل البرنامج والتقارير.
PALETTES = {
    "royal": ("ملكي ذهبي", ("#0B1430", "#1B2A5E", "#B8901F", "#EEF0F6", "#FFFBEB", "#C9D1E8", "#F3E6BD", "#F1F3F9")),
    "sky": ("سماوي هادئ", ("#0C4A6E", "#0369A1", "#14B8A6", "#F0F9FF", "#ECFEFF", "#BAE6FD", "#99F6E4", "#E0F2FE")),
    "mint": ("نعناعي", ("#064E3B", "#047857", "#0D9488", "#F0FDF4", "#F0FDFA", "#BBF7D0", "#A5F3FC", "#ECFDF5")),
    "lav": ("لافندر", ("#2E1065", "#5B21B6", "#A855F7", "#F5F3FF", "#FDF4FF", "#DDD6FE", "#FBCFE8", "#F3E8FF")),
    "peach": ("خوخي", ("#431407", "#9A3412", "#D97706", "#FFF7ED", "#FFFBEB", "#FED7AA", "#FDE68A", "#FFEDD5")),
    "slate": ("رمادي أنيق", ("#0B1430", "#334155", "#0EA5E9", "#F8FAFC", "#F1F5F9", "#E2E8F0", "#DBEAFE", "#F1F5F9")),
    "rose": ("وردي", ("#4C0519", "#9F1239", "#E879F9", "#FFF1F2", "#FDF4FF", "#FECDD3", "#F5D0FE", "#FFE4E6")),
}
PAL_KEY = "royal"
PAL = PALETTES["royal"][1]
_BASE_ROYAL, _BASE_ROYAL_QSS = ROYAL, ROYAL_QSS


def mix(color, other="#FFFFFF", t=0.5):
    """يمزج لونين (t=0 الأول، t=1 الثاني) — لاشتقاق الخلفيات الفاتحة من ألوان الزبون."""
    a, b = color.lstrip("#"), other.lstrip("#")
    ca = [int(a[i:i + 2], 16) for i in (0, 2, 4)]; cb = [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02X%02X%02X" % tuple(int(round(x + (y - x) * t)) for x, y in zip(ca, cb))


def custom_palette(primary, accent, bg=None):
    """لوحة كاملة من لونين (+ خلفية اختيارية) يختارها الزبون من مركز الإعدادات."""
    bg = bg or mix(primary, "#FFFFFF", 0.95)
    return (mix(primary, "#000000", 0.45), primary, accent, bg, mix(accent, "#FFFFFF", 0.93),
            mix(primary, "#FFFFFF", 0.72), mix(accent, "#FFFFFF", 0.62), mix(primary, "#FFFFFF", 0.9))


def set_palette(key="royal", custom=None):
    """يبدّل لوحة الألوان لكل البرنامج (تحتاج apply بعدها). key من PALETTES أو "custom" مع (أساسي، مميِّز، خلفية)."""
    global ROYAL, ROYAL_QSS, PAL, PAL_KEY
    if key == "custom" and custom:
        try:
            pal = custom_palette(*custom)
        except (ValueError, TypeError, IndexError):
            key, pal = "royal", PALETTES["royal"][1]
    else:
        key = key if key in PALETTES else "royal"; pal = PALETTES[key][1]
    PAL_KEY, PAL = key, pal
    if key == "royal":
        ROYAL, ROYAL_QSS = _BASE_ROYAL, _BASE_ROYAL_QSS
        return pal
    c0, c1, c2, b0, b1, l1, l2, l3 = pal
    extra = (("#0B1430", c0), ("#1B2A5E", c1), ("#B8901F", c2), ("#8A6D1F", mix(c2, "#000000", 0.25)),
             ("#C7D2FE", l1), ("#E0E7FF", l3), ("#F5F7FF", b0))
    ex = dict(extra)
    ROYAL = tuple((a, ex.get(b, b)) for a, b in _BASE_ROYAL) + extra
    ROYAL_QSS = royal(_BASE_ROYAL_QSS).replace("#FEF3C7", l3).replace("#FFFBEB", b1).replace("#D4AF37", c2).replace("#EEF0F6", b0)
    return pal


def palette_from_settings(get):
    """get(key, default) يقرأ الإعدادات. يرجع (اسم اللوحة، ألوان مخصصة أو None)."""
    key = get("ui_palette", "royal") or "royal"
    cust = None
    if key == "custom":
        cust = (get("ui_primary", "#1B2A5E") or "#1B2A5E", get("ui_accent", "#B8901F") or "#B8901F", get("ui_bg", "") or None)
    return key, cust


def want_dark(get, now=None):
    """الوضع: يدوي (dark_mode) / تلقائي حسب الوقت (ليلي من ساعة لساعة) / حسب ويندوز."""
    mode = get("theme_mode", "manual") or "manual"
    if mode == "time":
        from datetime import datetime
        h = (now or datetime.now()).hour
        try:
            a, b = int(get("night_from", "18") or 18), int(get("night_to", "6") or 6)
        except ValueError:
            a, b = 18, 6
        return (h >= a or h < b) if a > b else (a <= h < b)
    if mode == "system":
        try:
            from PySide6.QtGui import QGuiApplication
            return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        except Exception:
            return False
    return (get("dark_mode", "0") or "0") == "1"


def db_getter(db):
    """قراءة إعدادات المظهر مباشرة من جدول meta (قبل إنشاء Repo عند الإقلاع)."""
    def get(k, d=""):
        try:
            r = db.one("SELECT v FROM meta WHERE k=?", ("cfg_" + k,))
        except Exception:
            r = None
        return r["v"] if r else d
    return get

# عناصر لا يغطيها تصميم النهاري (يرسمها النظام بألوانه الافتراضية)
DARK_EXTRA = """
QToolTip { background: #222F4A; color: #F1F5FF; border: 1px solid #60A5FA; padding: 5px; }
QMenu { background: #18233A; color: #F1F5FF; border: 1px solid #33425F; }
QMenu::item:selected { background: #2563EB; color: #ffffff; }
QTabWidget::pane { background: #18233A; border: 1px solid #33425F; border-radius: 10px; }
QTabBar::tab { background: #222F4A; color: #D5DEF0; border: 1px solid #33425F; padding: 7px 16px; }
QTabBar::tab:selected { background: #2563EB; color: #ffffff; }
QScrollBar:vertical { background: #131D33; width: 12px; }
QScrollBar:horizontal { background: #131D33; height: 12px; }
QScrollBar::handle { background: #4A5A7D; border-radius: 5px; min-height: 28px; min-width: 28px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QCalendarWidget QWidget { background: #18233A; color: #F1F5FF; }
QCalendarWidget QAbstractItemView:enabled { selection-background-color: #2563EB; selection-color: #ffffff; }
QProgressBar { background: #131D33; color: #F1F5FF; border: 1px solid #33425F; border-radius: 6px; text-align: center; }
QProgressBar::chunk { background: #3B82F6; border-radius: 5px; }
QListWidget::item, QTableWidget::item { color: #F1F5FF; }
QListWidget::item:selected, QTableWidget::item:selected { background: #2F4B8F; color: #ffffff; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit { color: #F1F5FF; }
QTextBrowser#paper { background: #ffffff; color: #1E293B; }
/* 100.28.0: العناصر الذهبية تبقى بنص كحلي داكن بالليلي (وإلا يصير النص فاتحاً فوق الذهبي ولا يُقرأ) */
QFrame#navrow QToolButton#navtab:checked, QPushButton#homepill:disabled { color: #0B1430; border-color: #F6DC8F;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F6DC8F, stop:1 #D4AF37); }
QFrame#homecard QLabel#cardtag { color: #0B1430; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F3D98B, stop:1 #D4AF37); }
QFrame#navheader QToolButton#avatar { color: #F3D98B; }
/* 100.29.0: عناصر الرئيسية الكحلية/الذهبية تبقى بألوانها بالليلي */
QLabel#pendnum { background: #F3D98B; color: #0B1430; }
QLabel#pendchip { background: #F3D98B; color: #0B1430; }
QPushButton#dutytab:checked { background: #F3D98B; color: #0B1430; }
QFrame#pullbar { background: #0A1230; border: 1px solid rgba(212,175,55,0.4); }
QPushButton#pullbtn { color: #0B1430; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F6DC8F, stop:1 #D4AF37); }
QFrame#homecard QLabel#cardnum, QLabel#secnum, QLabel#devnum, QLabel#devname, QLabel#pendtitle, QLabel#quicktext { color: #E6EAF7; }
"""


def c(color, role="bg"):
    """لون للرسم اليدوي: كما هو في النهاري، ومحوَّل حسب دوره في الليلي."""
    return darkmap.shade(color, role) if DARK else color


def ink(color):
    return c(color, "text")


def fit(color, bg="#FFFFFF", need=4.5):
    """100.39.1: لون نص مقروء فوق bg بنفس درجة color (بيغمق/بيفتح لحد تباين need)."""
    return darkmap.fit(color, bg, need)


def solid(color, need=4.5):
    """100.39.1: (خلفية، نص) لزر ملوّن: أبيض فوق اللون لو مقروء، أو كحلي فوقه لو اللون فاتح (برتقالي/أصفر)،
    وإلا نفس الدرجة أغمق شوي تحت نص أبيض."""
    if darkmap.ratio("#FFFFFF", color) >= need:
        return color, "#FFFFFF"
    if darkmap.ratio("#0B1430", color) >= 7:
        return color, "#0B1430"
    return darkmap.fit(color, "#FFFFFF", need), "#FFFFFF"


_CONV = {}
_BUSY = [False]


def _convert(orig, dark):
    """100.37.0: نتيجة التحويل محفوظة لكل نمط — نفس النمط يتكرر بآلاف العناصر، فبيتحسب مرة وحدة بس."""
    k = (orig, dark)
    v = _CONV.get(k)
    if v is None:
        if len(_CONV) > 20000:
            _CONV.clear()
        v = _CONV[k] = darkmap.convert(orig) if dark else royal(orig)
    return v


def _restyle(w):
    """الأنماط المضمّنة (setStyleSheet) تُحوَّل أيضاً، ويُحفظ الأصل ليعود عند الرجوع للنهاري."""
    if _BUSY[0]:
        return                                         # 100.37.0: تغيير النمط هون بيبعث StyleChange — ما نعيد الشغل عليه
    cur = w.styleSheet()
    if not cur:
        return
    orig = w.property("_orig")
    if orig is None or cur != w.property("_applied"):
        orig = cur
    top = w.window()
    if (top and (top.objectName() == "loginwin" or top.property("royal_fixed"))) or w.property("royal_fixed"):
        new = orig                                     # 100.31.0: الدائرة الملكية ولوحة المداومين مصمّمة للوضعين — بلا تحويل ألوان
    else:
        new = _convert(orig, DARK and not (top and top.objectName() == "authwin"))
    if orig != w.property("_orig"):
        w.setProperty("_orig", orig)
    if new != w.property("_applied"):
        w.setProperty("_applied", new)
    if new != cur:
        _BUSY[0] = True
        try:
            w.setStyleSheet(new)
        finally:
            _BUSY[0] = False


# 100.39.1: كان في 3 مُرشّحات أحداث بايثون على مستوى البرنامج (الألوان، شريط التمرير، خمول المستخدم) — كل حدث بكل
# عنصر كان يعبر لبايثون 3 مرات (نافذة «تعديل موظف» لحالها ~80 ألف حدث ≈ ثانية تعليق). هلق مُرشّح واحد بيوزّع.
_STYLE_EV = frozenset((QEvent.Polish, QEvent.StyleChange, QEvent.Show))
_ACT_EV = frozenset((QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.MouseMove))
_SHOW = QEvent.Show
_ON_SHOW = []            # scrollfx: يركّب زر «للأعلى» على QScrollArea أول ما تظهر
_ACTIVITY = []           # نوافذ رئيسية بدها تعرف إن المستخدم نشط (قفل الخمول) — مراجع ضعيفة


def on_activity(fn):
    """يسجّل دالة تنادى مع كل ضغطة/حركة (بدل ما كل نافذة تركّب مُرشّحها على البرنامج كله)."""
    import weakref
    try:
        ref = weakref.WeakMethod(fn)
    except TypeError:
        ref = (lambda f=fn: f)
    _ACTIVITY.append(ref)


class _Restyler(QObject):
    def eventFilter(self, obj, e):
        t = e.type()
        if t in _STYLE_EV:
            if isinstance(obj, QWidget):
                _restyle(obj)
                if t is _SHOW and _ON_SHOW:
                    for f in _ON_SHOW:
                        f(obj)
        elif t in _ACT_EV and _ACTIVITY:
            dead = False
            for ref in _ACTIVITY:
                f = ref()
                if f is None:
                    dead = True
                    continue
                try:
                    f()
                except RuntimeError:              # نافذة انحذفت من Qt
                    dead = True
            if dead:
                _ACTIVITY[:] = [r for r in _ACTIVITY if r() is not None]
        return False


_FILTER = []
_BULK = [0]


class bulk:
    """100.39.1: بناء شاشة كبيرة (صفحة، نافذة تعديل موظف) بيولّد عشرات آلاف الأحداث الداخلية (إضافة عنصر، تغيير أب...)
    وكل حدث كان يعبر لبايثون عبر المُرشّح. خلال البناء بنشيل المُرشّح، وبعده بنلوّن الشجرة كلها مرة وحدة (restyle_tree).
    العناصر لسا مش ظاهرة وقت البناء، فحدث Show (زر «للأعلى»، الألوان) بيوصل عادي بعد ما يرجع المُرشّح."""
    def __enter__(self):
        if _BULK[0] == 0 and _FILTER:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(_FILTER[0])
        _BULK[0] += 1
        return self

    def __exit__(self, *exc):
        _BULK[0] -= 1
        if _BULK[0] == 0 and _FILTER:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            if app is not None:
                app.installEventFilter(_FILTER[0])
        return False


def restyle_tree(root):
    """يطبّق تحويل الأنماط المضمّنة على عنصر وكل أولاده (بعد بناء تحت bulk)."""
    if root is None or not _FILTER or _BULK[0]:
        return
    try:
        for w in [root] + root.findChildren(QWidget):
            if w.styleSheet():
                _restyle(w)
    except RuntimeError:
        pass


def bulk_init(f):
    """مزخرف لـ __init__ نوافذ كبيرة: البناء تحت bulk ثم تلوين الشجرة مرة وحدة."""
    import functools

    @functools.wraps(f)
    def g(self, *a, **k):
        with bulk():
            f(self, *a, **k)
        restyle_tree(self)
    return g


def _palette(app, dark):
    if not dark:
        return app.style().standardPalette()
    pal = QPalette()
    for role, col in ((QPalette.Window, darkmap.BG), (QPalette.WindowText, darkmap.INK), (QPalette.Base, darkmap.SURFACE),
                      (QPalette.AlternateBase, "#1D2942"), (QPalette.Text, darkmap.INK), (QPalette.Button, darkmap.RAISED),
                      (QPalette.ButtonText, darkmap.INK), (QPalette.Highlight, "#2563EB"), (QPalette.HighlightedText, "#FFFFFF"),
                      (QPalette.PlaceholderText, "#8FA0C2"), (QPalette.ToolTipBase, darkmap.RAISED), (QPalette.ToolTipText, darkmap.INK),
                      (QPalette.Link, "#8FB8FF")):
        pal.setColor(role, QColor(col))
    return pal


def apply(app, dark=False):
    global DARK
    DARK = bool(dark)
    if not _TICK:
        _TICK.append(_tick_png())
    if not _FILTER:
        _FILTER.append(_Restyler()); app.installEventFilter(_FILTER[0])
    base = royal(QSS + PAGE_QSS.replace("@TICK@", '"%s"' % _TICK[0]) + LIGHT_QSS) + ROYAL_QSS
    from . import scrollfx                      # 100.32.0: شريط تمرير ذهبي + «↑ للأعلى» بكل الصفحات الطويلة
    scrollfx.install(app)
    from . import fieldstyle                    # 100.54.0: القوائم وحقول التاريخ والأرقام بالتصميم الأبيض
    try:
        from ..i18n import get_lang
        rtl = get_lang() != "en"
    except Exception:
        rtl = True
    if fieldstyle.on_show not in _ON_SHOW:
        _ON_SHOW.append(fieldstyle.on_show)
    if fieldstyle.search_icon not in _ON_SHOW:
        _ON_SHOW.append(fieldstyle.search_icon)          # 101.0.0: أيقونة بحث لكل مربع بحث
    if fieldstyle.field_help not in _ON_SHOW:
        _ON_SHOW.append(fieldstyle.field_help)           # 101.0.0: شرح الحقول الصعبة
    qss = ((darkmap.convert(base) + DARK_EXTRA if DARK else base) + AUTH_QSS + scrollfx.SCROLL_QSS + check_qss(DARK)
           + fieldstyle.qss(os.path.dirname(_TICK[0]), DARK, rtl))
    from . import titlebar                      # 100.41.0: شريط عنوان ويندوز غامق بالليلي
    titlebar.follow(app, DARK)
    if qss == app.styleSheet() and app.property("_aurex_dark") == DARK:
        return                                  # 100.35.2: نفس الثيم مطبّق — ما في داعي نعيد تلوين كل الشاشات
    app.setProperty("_aurex_dark", DARK)
    # 100.37.0: تغيير الألوان كان يعلّق البرنامج ~30 ثانية: كل عنصر بكل الشاشات المفتوحة من أول التشغيل (حتى المخفية)
    # كان ينعاد تلوينه، وكل إعادة تلوين بتطلق إعادة ثانية لكل العناصر اللي تحته. هلق: الشاشة الظاهرة بس، مرة وحدة،
    # والشاشات المخفية بتتلوّن لحالها أول ما تظهر (حدث Show بفلتر _Restyler).
    tops = [w for w in app.topLevelWidgets() if w.isVisible()]
    for t in tops:
        t.setUpdatesEnabled(False)
    try:
        _BUSY[0] = True
        try:
            app.setPalette(_palette(app, DARK))
            app.setStyleSheet(qss)
        finally:
            _BUSY[0] = False
        for w in app.allWidgets():
            if w.isVisible():
                _restyle(w)
    finally:
        for t in tops:
            t.setUpdatesEnabled(True); t.update()



# 100.37.1: مؤقّت يشتغل بس والودجت ظاهر — كانت مؤقّتات صفحات وحركات مخفية تصحى كل ثانية/دقيقة وتستعلم من القاعدة
# على خيط الواجهة حتى والصفحة مسكّرة. يبدأ مع حدث Show ويوقف مع Hide (تبديل الصفحات بالـ QStackedWidget يبعث الاثنين).
class _VisGate(QObject):
    def __init__(self, owner, timer, on_show):
        super().__init__(owner); self.t, self.on_show = timer, on_show
        owner.installEventFilter(self)

    def eventFilter(self, o, e):
        et = e.type()
        if et == QEvent.Show:
            if not self.t.isActive():
                self.t.start()
            if self.on_show is not None:
                self.on_show()
        elif et == QEvent.Hide:
            self.t.stop()
        return False


def vis_timer(owner, ms, fn, on_show=None):
    """100.37.1: QTimer يتبع ظهور owner: يدق كل ms وهو ظاهر، ويوقف وهو مخفي. on_show (اختياري) يُنادى عند كل ظهور."""
    from PySide6.QtCore import QTimer
    t = QTimer(owner); t.setInterval(int(ms)); t.timeout.connect(fn)
    t._gate = _VisGate(owner, t, on_show)
    if owner.isVisible():
        t.start()
    return t
