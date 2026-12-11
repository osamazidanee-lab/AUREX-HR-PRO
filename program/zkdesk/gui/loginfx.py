"""واجهة الدخول الجديدة (100.14.0): بطاقة مقسومة — لوحة العلامة الملكية (كحلي متدرّج للذهبي، الشعار بحلقاته،
ساعة حيّة، تحية حسب الوقت، اسم الشركة) + نموذج الدخول (إظهار كلمة السر، تنبيه Caps Lock، زر دخول ذهبي)."""
import math
import sys
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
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


class BrandPanel(QWidget):
    """اللوحة الملكية: تدرّج كحلي→ذهبي، أقواس ذهبية متحركة ببطء، الشعار داخل حلقات، الساعة والتاريخ والتحية."""
    def __init__(self, logo, company="", version=""):
        super().__init__(); self.logo, self.company, self.version, self.t = logo, company, version, 0.0
        self.setMinimumSize(380, 520)
        self._tm = QTimer(self); self._tm.timeout.connect(self._tick); self._tm.start(50)

    def _tick(self):
        self.t += 0.05; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect())
        clip = QPainterPath(); clip.addRoundedRect(r, 22, 22); p.setClipPath(clip)
        g = QLinearGradient(r.topRight(), r.bottomLeft())
        g.setColorAt(0, QColor("#0B1430")); g.setColorAt(.55, QColor("#1E3A8A")); g.setColorAt(1, QColor("#7C4A10")); p.fillPath(clip, g)
        glow = QRadialGradient(QPointF(r.width() * .5, r.height() * .34), r.width() * .7)
        glow.setColorAt(0, QColor(232, 199, 122, 70)); glow.setColorAt(1, QColor(232, 199, 122, 0)); p.fillRect(r, glow)
        cx, cy = r.width() / 2, r.height() * .33
        for i, rad in enumerate((92, 118, 146)):                     # أقواس ذهبية تدور ببطء حول الشعار
            pen = QPen(QColor(232, 199, 122, 170 - i * 45)); pen.setWidthF(2.2 - i * .5); pen.setCapStyle(Qt.RoundCap); p.setPen(pen)
            a = (self.t * (18 - i * 5) * (1 if i % 2 == 0 else -1)) % 360
            p.drawArc(QRectF(cx - rad, cy - rad, rad * 2, rad * 2), int(a * 16), int((200 - i * 40) * 16))
        for k in range(14):                                          # نجوم ذهبية صغيرة تتلألأ
            x = (k * 97.3) % r.width(); y = (k * 61.7) % r.height()
            al = int(60 + 60 * math.sin(self.t * 1.4 + k))
            p.setPen(Qt.NoPen); p.setBrush(QColor(243, 223, 166, max(0, al))); p.drawEllipse(QPointF(x, y), 1.6, 1.6)
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 245)); p.drawEllipse(QPointF(cx, cy), 72, 72)
        ring = QPen(QColor("#E8C77A")); ring.setWidthF(3); p.setPen(ring); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(cx, cy), 72, 72)
        if self.logo and not self.logo.isNull():
            lg = self.logo.scaled(104, 104, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawPixmap(int(cx - lg.width() / 2), int(cy - lg.height() / 2), lg)
        fam = fonts.family(); now = datetime.now()
        def txt(y, s, px, col, bold=True, h=40):
            f = QFont(fam); f.setPixelSize(px); f.setBold(bold); p.setFont(f); p.setPen(QColor(col))
            p.drawText(QRectF(16, y, r.width() - 32, h), Qt.AlignHCenter | Qt.AlignVCenter | Qt.TextWordWrap, s)
        txt(cy + 92, "AUREX HR PRO", 30, "#FFFFFF")
        txt(cy + 128, "نظام الحضور والرواتب", 14, "#E8C77A")
        ln = QPen(QColor(232, 199, 122, 150)); ln.setWidthF(1.4); p.setPen(ln); p.drawLine(QPointF(cx - 60, cy + 176), QPointF(cx + 60, cy + 176))
        txt(cy + 186, now.strftime("%H:%M"), 46, "#FFFFFF", h=58)
        txt(cy + 244, "%s %d %s %d" % (DAYS[now.weekday()], now.day, MONTHS[now.month - 1], now.year), 14, "#DBE4F5", False)
        txt(cy + 272, greeting(now.hour), 17, "#F3DFA6")
        if self.company:
            txt(r.height() - 66, self.company, 14, "#FFFFFF")
        txt(r.height() - 40, self.version, 11, "#C7D2FE", False, 24)
        p.end()


def eye_button(edit):
    """زر 👁 داخل حقل كلمة السر لإظهارها/إخفائها."""
    b = QToolButton(edit); b.setText("👁"); b.setCursor(Qt.PointingHandCursor); b.setCheckable(True); b.setObjectName("eyebtn")
    b.setToolTip("إظهار كلمة السر"); b.setFixedSize(34, 30)
    b.toggled.connect(lambda on: edit.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
    def place():
        b.move(6, (edit.height() - b.height()) // 2)                   # يسار الحقل (الواجهة من اليمين لليسار)
    old = edit.resizeEvent
    def rz(e):
        old(e); place()
    edit.resizeEvent = rz; edit.setTextMargins(36, 0, 0, 0); place()
    return b


def login_shell(dlg, title, sub, logo, company="", version=""):
    """يرجع QVBoxLayout للنموذج داخل البطاقة المقسومة."""
    dlg.setObjectName("loginwin"); dlg.setMinimumSize(900, 580)
    outer = QHBoxLayout(dlg); outer.setContentsMargins(18, 18, 18, 18); outer.setSpacing(0)
    card = QFrame(); card.setObjectName("logincard2"); outer.addWidget(card)
    h = QHBoxLayout(card); h.setContentsMargins(10, 10, 10, 10); h.setSpacing(0)
    dlg.brand = BrandPanel(logo, company, version); h.addWidget(dlg.brand, 5)   # يمين (RTL)
    form = QWidget(); form.setObjectName("loginform"); h.addWidget(form, 6)
    v = QVBoxLayout(form); v.setContentsMargins(44, 30, 44, 26); v.setSpacing(8)
    v.addStretch(1)
    t = QLabel(title); t.setObjectName("logintitle"); v.addWidget(t)
    if sub:
        s = QLabel(sub); s.setObjectName("loginsub"); s.setWordWrap(True); v.addWidget(s)
    bar = QFrame(); bar.setFixedSize(64, 4); bar.setObjectName("logingold"); v.addWidget(bar); v.addSpacing(10)
    return v


QSS = """
QDialog#loginwin { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #E9EEF8, stop:1 #F6F0E2); }
QDialog#loginwin QFrame#logincard2 { background: #FFFFFF; border: 1px solid #E5D7AE; border-radius: 28px; }
QDialog#loginwin QWidget#loginform { background: transparent; }
QDialog#loginwin QLabel { color: #0F172A; background: transparent; }
QDialog#loginwin QLabel#logintitle { font-size: 26px; font-weight: 900; color: #0B1430; }
QDialog#loginwin QLabel#loginsub { font-size: 13px; color: #64748B; }
QDialog#loginwin QFrame#logingold { border-radius: 2px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F3DFA6, stop:1 #C9973A); }
QDialog#loginwin QLabel#authfield { color: #1E293B; font-weight: 800; font-size: 13px; margin-top: 6px; }
QDialog#loginwin QLineEdit { background: #F8FAFC; color: #0F172A; border: 2px solid #E2E8F0; border-radius: 14px; padding: 8px 12px; font-size: 15px; min-height: 30px; }
QDialog#loginwin QLineEdit:focus { background: #FFFFFF; border-color: #C9973A; }
QDialog#loginwin QToolButton#eyebtn { border: none; background: transparent; font-size: 16px; color: #475569; }
QDialog#loginwin QToolButton#eyebtn:checked { color: #B45309; }
QDialog#loginwin QLabel#capswarn { background: #FEF3C7; color: #92400E; border: 1px solid #FCD34D; border-radius: 10px; padding: 6px 10px; font-size: 12px; font-weight: 700; }
QDialog#loginwin QLabel#authwarn { color: #94A3B8; font-size: 11px; }
QDialog#loginwin QCheckBox { color: #334155; font-weight: 700; }
QDialog#loginwin QPushButton#loginbtn { color: #0B1430; font-size: 16px; font-weight: 900; border: none; border-radius: 14px; min-height: 48px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F3DFA6, stop:1 #C9973A); }
QDialog#loginwin QPushButton#loginbtn:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F8E9BE, stop:1 #D6A548); }
QDialog#loginwin QPushButton#loginbtn:pressed { background: #C9973A; }
QDialog#loginwin QPushButton#logincancel { color: #475569; background: transparent; border: none; font-weight: 700; min-height: 34px; }
QDialog#loginwin QPushButton#logincancel:hover { color: #0F172A; }
QDialog#loginwin QLabel#loginfoot { color: #94A3B8; font-size: 11px; }
"""
