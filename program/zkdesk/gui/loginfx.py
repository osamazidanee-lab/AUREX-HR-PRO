"""واجهة الدخول (100.29.0: نافذة دائرية فقط بشكل C مع شبكة متحركة — كانت 100.28.0 — التصميم المعتمد «الدائرة الذهبية»): خلفية كحلية داكنة، ودائرة ذهبية كبيرة بوسط النافذة
فيها الشعار ونموذج الدخول كاملاً (إظهار كلمة السر، تنبيه Caps Lock، زر دخول ذهبي). نفس الشكل لشاشة القفل.
الرسم خطوط وتدرّجات فقط بلا صور خلفية، فتفتح فوراً."""
import sys
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QToolButton, QVBoxLayout, QWidget

from . import design2

DAYS = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")
MONTHS = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر")


def greeting(h=None):
    h = datetime.now().hour if h is None else h
    if 5 <= h < 12:
        return "صباح الخير ☀"
    if 12 <= h < 17:
        return "نهارك سعيد"
    if 17 <= h < 22:
        return "مساء الخير 🌙"
    return "ليلة هادئة ✦"


def caps_on():
    """حالة Caps Lock (ويندوز فقط؛ غير ذلك False)."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetKeyState(0x14) & 1)
    except Exception:
        return False


class CircleBackdrop(design2.CirclePanel):
    """100.29.0 — شكل C المعتمد: النافذة دائرة فقط (بلا إطار)، كحلية بخط ذهبي رفيع وشبكة ذهبية متحركة بداخلها،
    والإصدار صغير بأسفل الدائرة. الحركة تتوقف تلقائياً عند إخفاء النافذة."""
    def __init__(self, company="", version="", lux=False):
        super().__init__(version, lux=lux); self.company = company


def eye_button(edit):
    """زر العين داخل حقل كلمة السر لإظهارها/إخفائها — 100.41.0: أيقونة خطية (design2) بدل 👁، وبآخر الحقل حسب اللغة
    (بالإنجليزي كانت فوق أيقونة القفل ببداية الحقل)."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from ..i18n import T
    b = QToolButton(edit); b.setCursor(Qt.PointingHandCursor); b.setCheckable(True); b.setObjectName("eyebtn")
    b.setToolTip(T("إظهار كلمة السر")); b.setFixedSize(30, 26); b.setIconSize(QSize(18, 18))
    day = edit.window() is not None and not royal_dark()

    def paint(on):
        b.setIcon(QIcon(design2.pix("eye", 18, ("#A8781F" if day else "#F3D98B") if on else ("#8A94B0" if day else "#AAB4D4"), 2.0)))
    b.toggled.connect(lambda on: (edit.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password), paint(on))); paint(False)
    rtl = QApplication.layoutDirection() == Qt.RightToLeft

    def place():
        x = 6 if rtl else edit.width() - b.width() - 6               # آخر الحقل: يسار بالعربي، يمين بالإنجليزي
        b.move(x, (edit.height() - b.height()) // 2)
    old = edit.resizeEvent

    def rz(e):
        old(e); place()
    edit.resizeEvent = rz
    m = edit.textMargins()
    if rtl:
        edit.setTextMargins(36, m.top(), m.right(), m.bottom())
    else:
        edit.setTextMargins(m.left(), m.top(), 36, m.bottom())
    place()
    return b


def royal_dark():
    from . import royal
    try:
        return bool(royal.is_dark())
    except Exception:
        return True


def login_shell(dlg, title, sub, logo, company="", version="", lux=False):
    """يرجع QVBoxLayout للنموذج داخل الدائرة. النافذة نفسها دائرية بلا إطار وتُسحب بالماوس؛ زر ✕ صغير أعلاها."""
    from . import royal
    dlg.setObjectName("loginwin"); size = design2.circle_size(740 if lux else 700); design2.make_round(dlg, size)
    if not royal.is_dark():                                              # 100.31.0: الوضع النهاري (عاجي وذهب)
        dlg.setStyleSheet(dlg.styleSheet() + QSS_DAY)
    outer = QVBoxLayout(dlg); outer.setContentsMargins(0, 0, 0, 0)
    dlg.brand = CircleBackdrop(company, version, lux); outer.addWidget(dlg.brand)
    lay = QVBoxLayout(dlg.brand); lay.setContentsMargins(0, int(size * .055), 0, int(size * .12)); lay.setSpacing(0)
    crow, dlg.close_dot = design2.round_controls(dlg, dlg.reject); lay.addWidget(crow, 0, Qt.AlignHCenter)   # 100.41.0: — و✕
    mid = QHBoxLayout(); mid.addStretch()
    form = QWidget(); form.setObjectName("loginform"); form.setFixedWidth(int(min(360, size * .52))); mid.addWidget(form); mid.addStretch()
    lay.addLayout(mid, 1)
    v = QVBoxLayout(form); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(4)
    v.addStretch(1)
    dlg.logo_spin = design2.LogoSpinner(logo, int(size * .2)); v.addWidget(dlg.logo_spin, 0, Qt.AlignHCenter)
    brand = QLabel("AUREX"); brand.setObjectName("loginbrand"); brand.setAlignment(Qt.AlignCenter); v.addWidget(brand)
    tag = QLabel("◆   H R   P R O   ◆"); tag.setObjectName("logintag"); tag.setAlignment(Qt.AlignCenter); v.addWidget(tag)
    v.addSpacing(6)
    if title:
        t = QLabel(title); t.setObjectName("logintitle"); t.setAlignment(Qt.AlignCenter); v.addWidget(t)
    if sub:
        s = QLabel(sub); s.setObjectName("loginsub"); s.setWordWrap(True); s.setAlignment(Qt.AlignCenter); v.addWidget(s)
    v.addSpacing(4)
    QTimer.singleShot(0, lambda: design2.center_on_screen(dlg))
    return v


QSS = """
QDialog#loginwin { background: transparent; }
QDialog#loginwin QWidget#loginform { background: transparent; }
QDialog#loginwin QLabel { color: #E6EAF7; background: transparent; }
QDialog#loginwin QLabel#loginbrand { font-size: 32px; font-weight: 900; color: #F6DC8F; letter-spacing: 9px; }
QDialog#loginwin QLabel#logintag { font-size: 10px; font-weight: 800; color: #D4AF37; }
QDialog#loginwin QLabel#logintitle { font-size: 17px; font-weight: 900; color: #FFFFFF; }
QDialog#loginwin QLabel#loginsub { font-size: 11px; color: #AAB4D4; }
QDialog#loginwin QFrame#logingold { border-radius: 2px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F6DC8F, stop:1 #D4AF37); }
QDialog#loginwin QLabel#authfield { color: #C9D1E8; font-weight: 800; font-size: 12px; margin-top: 3px; }
QDialog#loginwin QLineEdit { background: rgba(5,14,36,0.72); color: #FFFFFF; border: 1px solid rgba(233,196,106,0.40); border-radius: 14px; padding: 4px 14px; font-size: 13px; min-height: 28px; }
QDialog#loginwin QLineEdit:focus { border: 1px solid #F3D98B; background: rgba(212,175,55,0.10); }
QDialog#loginwin QLineEdit:read-only { color: #F3D98B; }
QDialog#loginwin QToolButton#eyebtn { border: none; background: transparent; font-size: 16px; color: #AAB4D4; }
QDialog#loginwin QToolButton#eyebtn:checked { color: #F3D98B; }
QDialog#loginwin QLabel#capswarn { background: #FEF3C7; color: #92400E; border: 1px solid #FCD34D; border-radius: 8px; padding: 3px 8px; font-size: 11px; font-weight: 700; }
QDialog#loginwin QLabel#authwarn { color: #7F8BB0; font-size: 10px; }
QDialog#loginwin QCheckBox { color: #C9D1E8; font-weight: 700; }
QDialog#loginwin QPushButton#loginbtn { color: #0B1430; font-size: 15px; font-weight: 900; border: none; border-radius: 14px; min-height: 42px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFF0B8, stop:.45 #F2C75C, stop:1 #D49A2E); }
QDialog#loginwin QPushButton#loginbtn:default, QDialog#loginwin QPushButton#loginbtn:focus { color: #0B1430; }
QDialog#loginwin QPushButton#loginbtn:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FFF8DC, stop:1 #D4AF37); }
QDialog#loginwin QPushButton#loginbtn:pressed { background: #D4AF37; }
QDialog#loginwin QPushButton#logincancel { color: #AAB4D4; background: transparent; border: none; font-weight: 700; min-height: 22px; }
QDialog#loginwin QPushButton#logincancel:hover { color: #F3D98B; }
QDialog#loginwin QLabel#loginfoot { color: #7F8BB0; font-size: 10px; }
"""


# 100.31.0 — الوضع النهاري للدائرة الملكية: وجه عاجي، كتابة كحلية، حقول بيضاء بحد ذهبي، وزر كحلي بكتابة ذهبية.
QSS_DAY = """
QDialog#loginwin QLabel { color: #24345E; }
QDialog#loginwin QLabel#loginbrand { color: #13234A; }
QDialog#loginwin QLabel#logintag { color: #A8781F; }
QDialog#loginwin QLabel#logintitle { color: #13234A; }
QDialog#loginwin QLabel#loginsub { color: #6A7598; }
QDialog#loginwin QLabel#authfield { color: #3A4670; }
QDialog#loginwin QLineEdit { background: #FFFFFF; color: #13234A; border: 1px solid #E6D9B8; }
QDialog#loginwin QLineEdit:focus { border: 1px solid #C99A3D; background: #FFFDF6; }
QDialog#loginwin QLineEdit:read-only { color: #A8781F; }
QDialog#loginwin QToolButton#eyebtn { color: #8A94B0; }
QDialog#loginwin QToolButton#eyebtn:checked { color: #A8781F; }
QDialog#loginwin QLabel#authwarn { color: #8A7A5A; }
QDialog#loginwin QCheckBox { color: #3A4670; }
QDialog#loginwin QPushButton#loginbtn { color: #FFE08A; border: 1px solid #C99A3D;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #24407F, stop:1 #13234A); }
QDialog#loginwin QPushButton#loginbtn:default, QDialog#loginwin QPushButton#loginbtn:focus { color: #FFE08A; }
QDialog#loginwin QPushButton#loginbtn:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2C4C94, stop:1 #1B2F63); }
QDialog#loginwin QPushButton#loginbtn:pressed { background: #13234A; }
QDialog#loginwin QPushButton#logincancel { color: #3A4670; }
QDialog#loginwin QPushButton#logincancel:hover { color: #A8781F; }
QDialog#loginwin QLabel#loginfoot { color: #8A94B0; }
QDialog#loginwin QFrame#midbox { background: #FFFFFF; border: 1px solid #E6D9B8; }
QDialog#loginwin QLabel#midcap { color: #8A94B0; }
QDialog#loginwin QLabel#midval { color: #A8781F; }
QDialog#loginwin QPushButton#midcopy { background: #13234A; color: #FFE08A; }
QDialog#loginwin QPushButton#actbtn { background: #FFFFFF; color: #24345E; border: 1px solid #E6D9B8; }
QDialog#loginwin QPushButton#actbtn:hover { border-color: #C99A3D; color: #A8781F; }
QDialog#loginwin QPlainTextEdit#actcode { background: #FFFFFF; color: #13234A; border: 1px solid #C99A3D; }
"""
