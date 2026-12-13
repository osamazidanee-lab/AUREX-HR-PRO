"""واجهة الدخول (100.28.0 — التصميم المعتمد «الدائرة الذهبية»): خلفية كحلية داكنة، ودائرة ذهبية كبيرة بوسط النافذة
فيها الشعار ونموذج الدخول كاملاً (إظهار كلمة السر، تنبيه Caps Lock، زر دخول ذهبي). نفس الشكل لشاشة القفل.
الرسم خطوط وتدرّجات فقط بلا صور خلفية، فتفتح فوراً."""
import math
import sys
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QToolButton, QVBoxLayout, QWidget

from . import fonts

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


class CircleBackdrop(QWidget):
    """الخلفية: تدرّج كحلي داكن، نقاط ذهبية حول دائرة كبيرة بإطار ذهبي مزدوج، والساعة واسم الشركة والإصدار."""
    def __init__(self, company="", version=""):
        super().__init__(); self.company, self.version = company, version
        self.setAttribute(Qt.WA_StyledBackground, False)
        self._tm = QTimer(self); self._tm.timeout.connect(self.update); self._tm.start(30000)   # الساعة فقط — بلا حركة مستمرة

    def circle(self):
        r = QRectF(self.rect()); d = min(r.width(), r.height()) - 120
        return QRectF(r.center().x() - d / 2, r.center().y() - d / 2, d, d)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect())
        bg = QRadialGradient(r.center(), max(r.width(), r.height()) * .75)
        bg.setColorAt(0, QColor("#16224E")); bg.setColorAt(.55, QColor("#0A1130")); bg.setColorAt(1, QColor("#04070F")); p.fillRect(r, bg)
        c = self.circle(); cx, cy, rad = c.center().x(), c.center().y(), c.width() / 2
        glow = QRadialGradient(c.center(), rad * 1.25)
        glow.setColorAt(.75, QColor(212, 175, 55, 46)); glow.setColorAt(1, QColor(212, 175, 55, 0)); p.fillRect(r, glow)
        for k in range(40):                                           # نقاط ذهبية حول الدائرة (أكبر كل 45°)
            a = math.radians(k * 9); big = k % 5 == 0
            p.setPen(Qt.NoPen); p.setBrush(QColor(212, 175, 55, 230 if big else 115))
            p.drawEllipse(QPointF(cx + (rad + 22) * math.cos(a), cy + (rad + 22) * math.sin(a)), 3 if big else 1.4, 3 if big else 1.4)
        fill = QRadialGradient(QPointF(cx, cy - rad * .3), rad * 1.2)
        fill.setColorAt(0, QColor("#1D2C63")); fill.setColorAt(1, QColor("#0D1638"))
        p.setBrush(fill); p.setPen(QPen(QColor(143, 111, 30, 110), 9)); p.drawEllipse(c)
        ring = QLinearGradient(c.topLeft(), c.bottomRight())
        ring.setColorAt(0, QColor("#FFF4C9")); ring.setColorAt(.5, QColor("#D4AF37")); ring.setColorAt(1, QColor("#8F6F1E"))
        p.setBrush(Qt.NoBrush); p.setPen(QPen(QBrush(ring), 2.4)); p.drawEllipse(c)
        dash = QPen(QColor(212, 175, 55, 70), 1, Qt.DashLine); p.setPen(dash); p.drawEllipse(c.adjusted(26, 26, -26, -26))
        fam = fonts.family(); now = datetime.now()
        def txt(rect, s, px, col, bold=True, align=Qt.AlignCenter):
            f = QFont(fam); f.setPixelSize(px); f.setBold(bold); p.setFont(f); p.setPen(QColor(col)); p.drawText(rect, align, s)
        txt(QRectF(r.width() - 190, 14, 172, 30), now.strftime("%H:%M"), 22, "#FFFFFF", align=Qt.AlignRight | Qt.AlignVCenter)
        txt(QRectF(r.width() - 260, 42, 242, 20), "%s %d %s %d" % (DAYS[now.weekday()], now.day, MONTHS[now.month - 1], now.year), 11, "#AAB4D4", False, Qt.AlignRight | Qt.AlignVCenter)
        foot = " · ".join(x for x in (self.company, self.version) if x)
        txt(QRectF(0, r.height() - 26, r.width(), 20), foot, 11, "#7F8BB0", False)
        p.end()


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
    """يرجع QVBoxLayout للنموذج داخل الدائرة الذهبية بوسط النافذة."""
    dlg.setObjectName("loginwin"); dlg.setMinimumSize(780, 800)
    outer = QVBoxLayout(dlg); outer.setContentsMargins(0, 0, 0, 0)
    dlg.brand = CircleBackdrop(company, version); outer.addWidget(dlg.brand)
    mid = QHBoxLayout(dlg.brand); mid.setContentsMargins(0, 70, 0, 70); mid.addStretch()
    form = QWidget(); form.setObjectName("loginform"); form.setFixedWidth(380); mid.addWidget(form); mid.addStretch()
    v = QVBoxLayout(form); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(4)
    v.addStretch(1)
    if logo is not None and not logo.isNull():
        lg = QLabel(); lg.setPixmap(logo.scaled(84, 84, Qt.KeepAspectRatio, Qt.SmoothTransformation)); lg.setAlignment(Qt.AlignCenter); v.addWidget(lg)
    brand = QLabel("AUREX"); brand.setObjectName("loginbrand"); brand.setAlignment(Qt.AlignCenter); v.addWidget(brand)
    tag = QLabel("H R   P R O"); tag.setObjectName("logintag"); tag.setAlignment(Qt.AlignCenter); v.addWidget(tag)
    v.addSpacing(6)
    t = QLabel(title); t.setObjectName("logintitle"); t.setAlignment(Qt.AlignCenter); v.addWidget(t)
    if sub:
        s = QLabel(sub); s.setObjectName("loginsub"); s.setWordWrap(True); s.setAlignment(Qt.AlignCenter); v.addWidget(s)
    bar = QFrame(); bar.setFixedSize(48, 3); bar.setObjectName("logingold"); v.addWidget(bar, 0, Qt.AlignHCenter); v.addSpacing(4)
    return v


QSS = """
QDialog#loginwin { background: #0A1130; }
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
