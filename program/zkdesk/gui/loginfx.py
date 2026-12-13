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
    def __init__(self, company="", version=""):
        super().__init__(version); self.company = company


def eye_button(edit):
    """زر 👁 داخل حقل كلمة السر لإظهارها/إخفائها."""
    b = QToolButton(edit); b.setText("👁"); b.setCursor(Qt.PointingHandCursor); b.setCheckable(True); b.setObjectName("eyebtn")
    b.setToolTip("إظهار كلمة السر"); b.setFixedSize(30, 26)
    b.toggled.connect(lambda on: edit.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
    def place():
        b.move(6, (edit.height() - b.height()) // 2)                   # يسار الحقل (الواجهة من اليمين لليسار)
    old = edit.resizeEvent
    def rz(e):
        old(e); place()
    edit.resizeEvent = rz; edit.setTextMargins(36, 0, 0, 0); place()
    return b


def login_shell(dlg, title, sub, logo, company="", version=""):
    """يرجع QVBoxLayout للنموذج داخل الدائرة. النافذة نفسها دائرية بلا إطار وتُسحب بالماوس؛ زر ✕ صغير أعلاها."""
    dlg.setObjectName("loginwin"); size = design2.circle_size(700); design2.make_round(dlg, size)
    outer = QVBoxLayout(dlg); outer.setContentsMargins(0, 0, 0, 0)
    dlg.brand = CircleBackdrop(company, version); outer.addWidget(dlg.brand)
    lay = QVBoxLayout(dlg.brand); lay.setContentsMargins(0, int(size * .055), 0, int(size * .12)); lay.setSpacing(0)
    dlg.close_dot = design2.CloseDot(); dlg.close_dot.clicked.connect(dlg.reject); lay.addWidget(dlg.close_dot, 0, Qt.AlignHCenter)
    mid = QHBoxLayout(); mid.addStretch()
    form = QWidget(); form.setObjectName("loginform"); form.setFixedWidth(int(min(360, size * .52))); mid.addWidget(form); mid.addStretch()
    lay.addLayout(mid, 1)
    v = QVBoxLayout(form); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(4)
    v.addStretch(1)
    dlg.logo_spin = design2.LogoSpinner(logo, int(size * .17)); v.addWidget(dlg.logo_spin, 0, Qt.AlignHCenter)
    brand = QLabel("AUREX"); brand.setObjectName("loginbrand"); brand.setAlignment(Qt.AlignCenter); v.addWidget(brand)
    tag = QLabel("H R   P R O"); tag.setObjectName("logintag"); tag.setAlignment(Qt.AlignCenter); v.addWidget(tag)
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
QDialog#loginwin QLabel#loginbrand { font-size: 30px; font-weight: 900; color: #F6DC8F; letter-spacing: 6px; }
QDialog#loginwin QLabel#logintag { font-size: 10px; font-weight: 800; color: #D4AF37; }
QDialog#loginwin QLabel#logintitle { font-size: 17px; font-weight: 900; color: #FFFFFF; }
QDialog#loginwin QLabel#loginsub { font-size: 11px; color: #AAB4D4; }
QDialog#loginwin QFrame#logingold { border-radius: 2px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F6DC8F, stop:1 #D4AF37); }
QDialog#loginwin QLabel#authfield { color: #C9D1E8; font-weight: 800; font-size: 12px; margin-top: 3px; }
QDialog#loginwin QLineEdit { background: rgba(0,0,0,0.30); color: #FFFFFF; border: 1px solid rgba(255,255,255,0.16); border-radius: 19px; padding: 4px 14px; font-size: 13px; min-height: 28px; }
QDialog#loginwin QLineEdit:focus { border: 1px solid #F3D98B; background: rgba(212,175,55,0.10); }
QDialog#loginwin QLineEdit:read-only { color: #F3D98B; }
QDialog#loginwin QToolButton#eyebtn { border: none; background: transparent; font-size: 16px; color: #AAB4D4; }
QDialog#loginwin QToolButton#eyebtn:checked { color: #F3D98B; }
QDialog#loginwin QLabel#capswarn { background: #FEF3C7; color: #92400E; border: 1px solid #FCD34D; border-radius: 8px; padding: 3px 8px; font-size: 11px; font-weight: 700; }
QDialog#loginwin QLabel#authwarn { color: #7F8BB0; font-size: 10px; }
QDialog#loginwin QCheckBox { color: #C9D1E8; font-weight: 700; }
QDialog#loginwin QPushButton#loginbtn { color: #0B1430; font-size: 15px; font-weight: 900; border: none; border-radius: 20px; min-height: 40px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FFF4C9, stop:.45 #E6C35C, stop:1 #B8901F); }
QDialog#loginwin QPushButton#loginbtn:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FFF8DC, stop:1 #D4AF37); }
QDialog#loginwin QPushButton#loginbtn:pressed { background: #D4AF37; }
QDialog#loginwin QPushButton#logincancel { color: #AAB4D4; background: transparent; border: none; font-weight: 700; min-height: 22px; }
QDialog#loginwin QPushButton#logincancel:hover { color: #F3D98B; }
QDialog#loginwin QLabel#loginfoot { color: #7F8BB0; font-size: 10px; }
"""
