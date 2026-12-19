"""100.29.0 — التصميم المعتمد الثاني (طلب المستخدم):
• شاشة الدخول وشاشة التحميل وشاشة البدء: نافذة دائرية فقط (شكل C) — كحلي بخط ذهبي رفيع وشبكة نقاط وخطوط
  ذهبية متحركة بداخلها، والشعار يطفو مع قوس ذهبي يدور، والإصدار صغير أسفل الدائرة.
• الرأس: الساعة بكبسولة كحلية بالوسط، أزرار أكبر بأيقونات خطية واضحة، البحث أيقونة تُنزل شريط الكتابة مع النتائج،
  وبطاقة المستخدم بإطار ذهبي.
الحركة تعمل فقط والنافذة ظاهرة وتتوقف عند الإخفاء — لا عبء على الجهاز بعد الدخول."""
import math
import random
import time
from datetime import datetime

from PySide6.QtCore import QByteArray, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

from . import fonts

NAVY, NAVY2, GOLD, GOLD_L, GOLD_D = "#0B1430", "#1B2A5E", "#D4AF37", "#F3D98B", "#B8901F"

ICONS = {
    "trash": '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/>',
 'chart': '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 6-7"/>',
 'sync': '<path d="M21 12a9 9 0 01-15.5 6.3L3 16"/><path d="M3 12a9 9 0 0115.5-6.3L21 8"/><path d="M21 3v5h-5M3 21v-5h5"/>',
 'phone': '<rect x="6" y="2" width="12" height="20" rx="3"/><path d="M11 18h2"/>',
 'money': '<rect x="2" y="6" width="20" height="12" rx="2.5"/><circle cx="12" cy="12" r="3"/><path d="M6 9.5v.01M18 14.5v.01"/>',
 'grid': '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
 'bars': '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
 'home': '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
 'users': '<circle cx="9" cy="8" r="4"/><path d="M2 21c0-4 3-6 7-6s7 2 7 6"/><circle cx="17" cy="7" r="3"/><path d="M18 14c2.5.4 4 2 4 5"/>',
 'finger': '<path d="M12 11v3a8 8 0 01-2 5"/><path d="M8 7a5 5 0 018 4v2a12 12 0 01-1 5"/><path d="M5 10a7 7 0 0114-1"/><path d="M7 14a14 14 0 01-1 5"/><path d="M19 13a16 16 0 01-1 5"/>',
 'wallet': '<rect x="2" y="6" width="20" height="14" rx="3"/><path d="M2 10h20"/><path d="M16 15h2"/><path d="M6 6l9-4 2 4"/>',
 'net': '<circle cx="12" cy="5" r="2.5"/><circle cx="5" cy="19" r="2.5"/><circle cx="19" cy="19" r="2.5"/><path d="M12 7.5v4M12 11.5L6.5 17M12 11.5l5.5 5.5"/>',
 'shield': '<path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z"/><path d="M9 12l2 2 4-4"/>',
 'settings': '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.8-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.8 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1a1.7 1.7 0 001.5-1.1 1.7 1.7 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.8.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.8V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z"/>',
 'search': '<circle cx="11" cy="11" r="7"/><path d="M21 21l-5-5"/>',
 'bell': '<path d="M6 8a6 6 0 0112 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10 21a2 2 0 004 0"/>',
 'pulse': '<path d="M3 12h4l2-6 4 12 2-6h6"/>',
 'globe': '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3c2.8 3 2.8 15 0 18M12 3c-2.8 3-2.8 15 0 18"/>',
 'lock': '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 018 0v4"/>',
 'power': '<path d="M12 3v9"/><path d="M6.4 6.6a8 8 0 1011.2 0"/>',
 'moon': '<path d="M21 13A9 9 0 1111 3a7 7 0 0010 10z"/>',
 'db': '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
 'timer': '<circle cx="12" cy="13" r="8"/><path d="M12 9v4h3M10 2h4"/>',
 'present': '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6"/><path d="M15 18l2 2 4-4"/>',
 'left': '<path d="M15 4h4v16h-4"/><path d="M10 8l-4 4 4 4"/><path d="M6 12h10"/>',
 'late': '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l3 2"/><path d="M5 3L2 6M19 3l3 3"/>',
 'noshow': '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/><path d="M3 3l18 18"/>',
 'leave': '<path d="M2 16l20-6-3-3-7 3-5-4-2 1 3 5-4 2z"/><path d="M3 21h18"/>',
 'brief': '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 012-2h4a2 2 0 012 2v2"/><path d="M3 13h18"/>',
 'live': '<circle cx="12" cy="12" r="2.5"/><path d="M7.8 7.8a6 6 0 000 8.4M16.2 7.8a6 6 0 010 8.4M4.9 4.9a10 10 0 000 14.2M19.1 4.9a10 10 0 010 14.2"/>',
 'trophy': '<path d="M8 4h8v5a4 4 0 01-8 0z"/><path d="M8 6H5a3 3 0 003 4M16 6h3a3 3 0 01-3 4"/><path d="M12 13v4M8 21h8M9 17h6"/>',
 'report': '<path d="M14 3H6a2 2 0 00-2 2v14a2 2 0 002 2h12a2 2 0 002-2V9z"/><path d="M14 3v6h6"/><path d="M8 13h8M8 17h5"/>',
 'crown': '<path d="M3 8l4.5 4L12 5l4.5 7L21 8l-2 11H5z"/><path d="M5 19h14"/>',
 'server': '<rect x="3" y="3" width="18" height="7" rx="2"/><rect x="3" y="14" width="18" height="7" rx="2"/><path d="M7 6.5h.01M7 17.5h.01M11 6.5h6M11 17.5h6"/>',
 'clockin': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/><path d="M17 3l2 2"/>',
 'cal': '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
 'building': '<path d="M4 21V5a1 1 0 011-1h9a1 1 0 011 1v16"/><path d="M15 9h4a1 1 0 011 1v11"/><path d="M8 8h3M8 12h3M8 16h3M2 21h20"/>',
 'useradd': '<circle cx="9" cy="8" r="4"/><path d="M2 21c0-4 3-6 7-6s7 2 7 6"/><path d="M19 8v6M16 11h6"/>',
 'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
 'x': '<path d="M6 6l12 12M18 6L6 18"/>',
 'minus': '<path d="M6 12h12"/>',
 'check': '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
 'alert': '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/>',
 'eye': '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
 'enter': '<path d="M15 3h4v18h-4"/><path d="M10 17l5-5-5-5"/><path d="M15 12H3"/>',
 'flag': '<path d="M5 21V4h12l-2.5 4L17 12H5"/>',
 # 100.41.0: أيقونات أيقونات الاختصار ومعرض الأدوات (نفس الأسلوب الخطي)
 # 100.52.0: شريط أداء الجهاز
 'cpu': '<rect x="7" y="7" width="10" height="10" rx="1.5"/><path d="M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4"/>',
 'ram': '<rect x="2" y="7" width="20" height="10" rx="1.5"/><path d="M6 10v4M10 10v4M14 10v4M18 10v4M5 17v3M19 17v3"/>',
 'speed': '<path d="M4 18a9 9 0 1116 0"/><path d="M12 14l4-5"/><path d="M12 14h.01"/>',
 'updown': '<path d="M8 20V5L4 9M16 4v15l4-4"/>',
 'plus': '<path d="M12 5v14M5 12h14"/>',
 'star': '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
 'folder': '<path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>',
 'edit': '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
 'note': '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
 'cake': '<path d="M4 21h16v-8a2 2 0 00-2-2H6a2 2 0 00-2 2z"/><path d="M4 16c2 1.5 4 1.5 5.3 0 1.4 1.5 4 1.5 5.4 0 1.3 1.5 3.3 1.5 5.3 0"/><path d="M12 11V7"/><path d="M12 3.5c.9.9.9 2 0 2.5-.9-.5-.9-1.6 0-2.5z"/>',
 'door': '<path d="M5 21V4a1 1 0 011-1h12a1 1 0 011 1v17"/><path d="M3 21h18"/><path d="M15 12h.01"/>',
 'gift': '<rect x="3" y="8" width="18" height="5" rx="1"/><path d="M5 13v8h14v-8M12 8v13"/><path d="M12 8c-1.5-3-5-3.5-5-1.5S9.5 8 12 8c2.5 0 5-.5 5-1.5S13.5 5 12 8z"/>',
 'card': '<rect x="2" y="5" width="20" height="14" rx="2.5"/><path d="M2 10h20M6 15h4"/>',
 'receipt': '<path d="M5 3h14v18l-3-2-2 2-2-2-2 2-2-2-3 2z"/><path d="M9 8h6M9 12h6"/>',
 'scroll': '<path d="M7 3h11a2 2 0 012 2v2h-4"/><path d="M16 7v12a2 2 0 01-2 2H6a2 2 0 01-2-2v-2h10"/><path d="M7 3a2 2 0 00-2 2v12"/><path d="M9 8h4M9 12h4"/>',
 'bank': '<path d="M3 10l9-6 9 6"/><path d="M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 21h18"/>',
 'grip': '<path d="M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01"/>',
 # 100.42.0: كاميرات الأقسام
 'camera': '<path d="M16 10l5-3v10l-5-3z"/><rect x="2.5" y="6" width="13.5" height="12" rx="2.5"/>',
 'expand': '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
 'shot': '<circle cx="12" cy="13" r="3.5"/><path d="M4 8h3l2-3h6l2 3h3v11H4z"/>',
}

_PIX = {}


def pix(name, size, color, sw=1.8, dpr=2.0):
    """أيقونة خطية (SVG) ملوّنة بحجم منطقي size — مخزّنة مؤقتاً."""
    key = (name, int(size), color, sw, dpr)
    pm = _PIX.get(key)
    if pm is None:
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="none" stroke="%s" stroke-width="%s" '
               'stroke-linecap="round" stroke-linejoin="round">%s</g></svg>') % (color, sw, ICONS.get(name, ICONS["x"]))
        n = max(1, int(size * dpr)); pm = QPixmap(n, n); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(p, QRectF(0, 0, n, n)); p.end()
        pm.setDevicePixelRatio(dpr); _PIX[key] = pm
    return pm


# 100.56.0: الرموز التعبيرية القديمة ← أيقونات البرنامج الخطية (نفس المعنى، شكل رسمي)
EMO_ICON = {"🔒": "lock", "🔓": "lock", "🔑": "lock", "❓": "alert", "💾": "db", "🖥": "server", "🖥️": "server", "✨": "star",
            "🕐": "timer", "⏱": "timer", "⏱️": "timer", "⌛": "timer", "🏠": "home", "🔤": "edit", "🩺": "pulse", "💱": "money",
            "🐢": "speed", "📦": "db", "📜": "scroll", "🔊": "bell", "🔔": "bell", "🌙": "moon", "🔁": "sync", "🔄": "sync",
            "🤫": "bell", "✋": "finger", "👆": "finger", "✈️": "phone", "📱": "phone", "📶": "net", "🧱": "shield", "🛡": "shield",
            "🛡️": "shield", "🌐": "globe", "🔳": "grid", "✅": "check", "🗣": "users", "1️⃣": "check", "⛔": "x", "👤": "users",
            "⭐": "star", "🏢": "building", "📊": "chart", "📈": "chart", "👥": "users", "💰": "wallet", "💵": "money", "📣": "bell",
            "✍️": "edit", "🚶": "door", "☕": "timer", "🏖": "leave", "📅": "cal", "🛠": "settings", "✉️": "note", "📴": "phone",
            "🏷": "flag", "🗄": "db", "👨\u200d💻": "cpu", "☀️": "sun", "☀": "sun", "⚠️": "alert", "⚠": "alert", "📄": "report",
            "🖨️": "report", "🖼️": "shot", "🔧": "settings", "☁️": "server"}


def emo_set(label, emoji, size=22, color="#16244F"):
    """يحط أيقونة خطية مكان الرمز التعبيري إذا له مقابل، وإلا يكتب النص كما هو."""
    name = EMO_ICON.get(emoji) or (emoji if emoji in ICONS else None)
    if name:
        label.setText(""); label.setPixmap(pix(name, size, color))
    else:
        label.setText(emoji)
    return label


def disc(name, size, color, bg, icon_frac=.52, sw=1.8):
    """أيقونة داخل دائرة ملوّنة (للشريط العائم وشريط الحالات)."""
    dpr = 2.0; n = int(size * dpr); pm = QPixmap(n, n); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen); p.setBrush(QColor(bg)); p.drawEllipse(QRectF(0, 0, n, n))
    s = size * icon_frac; ic = pix(name, s, color, sw)
    p.drawPixmap(QRectF((n - s * dpr) / 2, (n - s * dpr) / 2, s * dpr, s * dpr), ic, QRectF(0, 0, ic.width(), ic.height())); p.end()
    pm.setDevicePixelRatio(dpr); return pm


def _font(px, bold=True):
    f = QFont(fonts.family()); f.setPixelSize(int(px)); f.setBold(bold); return f


# ------------------------------------------------------------------ الشبكة المتحركة داخل الدائرة
class NetField:
    """نقاط ذهبية تتحرك ببطء وتتصل بخطوط رفيعة، وعلى كل خط ومضة ضوء تمشي (كأنها بيانات بين الأجهزة)."""
    def __init__(self, n=46, seed=7):
        rnd = random.Random(seed); self.nodes = []
        while len(self.nodes) < n:
            x, y = rnd.uniform(-1, 1), rnd.uniform(-1, 1)
            if x * x + y * y < .88:
                self.nodes.append((x, y, rnd.uniform(0, 6.283), rnd.uniform(.02, .058), rnd.uniform(.4, 1.2)))
        self.edges = []
        for i in range(n):
            for j in range(i + 1, n):
                a, b = self.nodes[i], self.nodes[j]
                if math.hypot(a[0] - b[0], a[1] - b[1]) < .4:
                    self.edges.append((i, j, rnd.random()))

    def paint(self, p, c, r, t, veil=None):
        pts = [QPointF(c.x() + (x + math.cos(a + t * sp) * am) * r, c.y() + (y + math.sin(a * 1.3 + t * sp) * am) * r) for x, y, a, am, sp in self.nodes]
        lim = .43 * r
        for i, j, o in self.edges:
            a, b = pts[i], pts[j]; d = math.hypot(a.x() - b.x(), a.y() - b.y())
            if d > lim:
                continue
            al = (1 - d / lim) * .55
            p.setPen(QPen(QColor(212, 175, 55, int(255 * al)), 1)); p.drawLine(a, b)
            k = (t * .35 + o) % 1.0
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 240, 190, int(min(255, 330 * al))))
            p.drawEllipse(QPointF(a.x() + (b.x() - a.x()) * k, a.y() + (b.y() - a.y()) * k), 2.1, 2.1)
        p.setPen(Qt.NoPen)
        for q in pts:
            p.setBrush(QColor(212, 175, 55, 46)); p.drawEllipse(q, 5.5, 5.5)
            p.setBrush(QColor(243, 217, 139, 230)); p.drawEllipse(q, 2.1, 2.1)
        g = QRadialGradient(QPointF(c.x(), c.y() - r * .04), r * .8)       # تخفيف الشبكة خلف الشعار والحقول لتبقى الكتابة واضحة
        g.setColorAt(0, QColor(13, 24, 56, 236)); g.setColorAt(.42 if veil is None else veil, QColor(13, 24, 56, 205)); g.setColorAt(1, QColor(13, 24, 56, 0))
        p.setBrush(g); p.drawEllipse(c, r, r)


def paint_circle(p, rect, net=None, t=0.0, version="", dark=None, lux=False):
    """100.31.0 — الدائرة الملكية المعتمدة (إطار ذهبي فاخر + نقوش غيوشيه) بالوضعين الليلي والنهاري؛ net لم يعد يُرسم
    (يبقى الوسيط للتوافق). lux=True لشاشة التفعيل."""
    from . import royal
    return royal.paint(p, rect, t, version, dark, lux)


class CirclePanel(QWidget):
    """لوحة الدائرة لنوافذ الدخول والقفل والتحميل: تتحرك فقط وهي ظاهرة، وتُسحب النافذة بالماوس من أي مكان فيها."""
    def __init__(self, version="", animate=True, parent=None, lux=False):
        from . import royal
        super().__init__(parent); self.version = version; self.net = None; self.t0 = time.monotonic(); self._drag = None
        self.lux, self.dark = lux, royal.is_dark()
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.anim = QTimer(self); self.anim.setInterval(40); self.anim.timeout.connect(self.update); self.animate = animate

    def showEvent(self, e):
        if self.animate:
            self.anim.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self.anim.stop(); super().hideEvent(e)

    def t(self):
        return time.monotonic() - self.t0

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        paint_circle(p, QRectF(self.rect()), None, self.t(), self.version, self.dark, self.lux); p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.window().move(e.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag = None; super().mouseReleaseEvent(e)


class LogoSpinner(QWidget):
    """الشعار يطفو بهدوء، وحوله قوس ذهبي يدور وتوهّج خفيف."""
    def __init__(self, logo, size=128, parent=None):
        super().__init__(parent); self.logo = logo; self.setFixedSize(size, size); self.t0 = time.monotonic()
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.anim = QTimer(self); self.anim.setInterval(40); self.anim.timeout.connect(self.update)

    def showEvent(self, e):
        self.anim.start(); super().showEvent(e)

    def hideEvent(self, e):
        self.anim.stop(); super().hideEvent(e)

    def paintEvent(self, _):
        from . import royal
        t = time.monotonic() - self.t0; p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        s = self.width(); c = QPointF(s / 2, s / 2); dark = royal.is_dark()
        g = QRadialGradient(c, s * .5); g.setColorAt(0, QColor(255, 211, 107, 70 if dark else 95)); g.setColorAt(1, QColor(255, 211, 107, 0))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(c, s * .5, s * .5)
        royal.paint_logo_ring(p, c, s, t, dark)
        if self.logo is not None and not self.logo.isNull():
            ls = s * .56; box = QRectF(c.x() - ls / 2, c.y() - ls / 2, ls, ls)
            p.setPen(QPen(QColor("#E9C46A" if dark else "#C99A3D"), 2)); p.setBrush(QColor("#FFFFFF")); p.drawRoundedRect(box.adjusted(-3, -3, 3, 3), ls * .27, ls * .27)
            p.drawPixmap(box.adjusted(ls * .06, ls * .06, -ls * .06, -ls * .06), self.logo, QRectF(self.logo.rect()))
        p.end()


class CloseDot(QPushButton):
    """زر ✕ صغير دائري بأعلى الدائرة. 100.41.0: kind="minus" = زر تصغير (—) بنفس الشكل."""
    def __init__(self, parent=None, kind="x"):
        super().__init__(parent); self.kind = kind; self.setFixedSize(34, 34); self.setCursor(Qt.PointingHandCursor)
        from ..i18n import T
        self.setToolTip(T("تصغير") if kind == "minus" else T("إغلاق"))

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen)
        from . import royal
        dk = royal.is_dark()
        p.setBrush(QColor(255, 255, 255, 50 if self.underMouse() else 22) if dk else QColor("#FFFFFF")); p.setPen(QPen(QColor(233, 196, 106, 110) if dk else QColor("#E6D9B8"), 1))
        p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        ic = pix(self.kind, 15, "#E9C46A" if dk else "#A8781F", 2.4); p.drawPixmap(QRectF(9.5, 9.5, 15, 15), ic, QRectF(ic.rect())); p.end()


def circle_size(pref=700, margin=30):
    scr = QApplication.primaryScreen()
    if scr is None:
        return pref
    g = scr.availableGeometry(); return int(max(520, min(pref, g.height() - margin, g.width() - margin)))


def center_on_screen(w):
    scr = QApplication.primaryScreen()
    if scr is not None:
        g = scr.availableGeometry(); w.move(g.center() - QPoint(w.width() // 2, w.height() // 2))


def round_controls(dlg, close_slot):
    """100.41.0: زرّين بأعلى الدائرة — تصغير (—) وإغلاق (✕) — بدل ✕ لحاله. يرجع (الصف، زر الإغلاق)."""
    row = QWidget(); row.setAttribute(Qt.WA_TranslucentBackground, True); h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(10)
    mn = CloseDot(kind="minus"); mn.clicked.connect(dlg.showMinimized); cl = CloseDot(); cl.clicked.connect(close_slot)
    h.addStretch(); h.addWidget(mn); h.addWidget(cl); h.addStretch(); dlg.min_dot = mn
    return row, cl


def make_round(dlg, size):
    """نافذة دائرية فقط: بلا إطار ولا مربع حولها."""
    dlg.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog | Qt.WindowMinimizeButtonHint)
    dlg.setAttribute(Qt.WA_TranslucentBackground, True); dlg.setFixedSize(size, size)


# ------------------------------------------------------------------ شاشة التحميل بعد الدخول
class _Ring(QWidget):
    def __init__(self, size=112, parent=None):
        super().__init__(parent); self.v = 0; self.setFixedSize(size, size)

    def set_value(self, v):
        self.v = max(0, min(100, int(v))); self.update()

    def paintEvent(self, _):
        from . import royal
        dk = royal.is_dark()
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        p.setPen(QPen(QColor(255, 255, 255, 30) if dk else QColor(168, 120, 31, 40), 7)); p.drawEllipse(r)
        g = QConicalGradient(r.center(), 90); g.setColorAt(0, QColor("#F6DC8F")); g.setColorAt(1, QColor(GOLD_D))
        p.setPen(QPen(g, 7, Qt.SolidLine, Qt.RoundCap)); p.drawArc(r, 90 * 16, -int(self.v * 3.6 * 16))
        p.setPen(QColor(GOLD_L if dk else "#13234A")); p.setFont(_font(self.width() * .22)); p.drawText(r, Qt.AlignCenter, "%d%%" % self.v); p.end()


class _Mark(QWidget):
    """علامة حالة الخطوة: فارغة، جارية (قوس ذهبي)، منتهية (✓ خضراء)."""
    def __init__(self, parent=None):
        super().__init__(parent); self.state = ""; self.setFixedSize(20, 20)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(2, 2, 16, 16)
        if self.state == "ok":
            p.setPen(Qt.NoPen); p.setBrush(QColor("#22C55E")); p.drawEllipse(r)
            ic = pix("check", 12, "#FFFFFF", 2.6); p.drawPixmap(QRectF(4, 4, 12, 12), ic, QRectF(ic.rect()))
        elif self.state == "go":
            p.setPen(QPen(QColor(GOLD), 2, Qt.SolidLine, Qt.RoundCap)); p.drawArc(r, int(-(time.monotonic() * 360) % 360 * 16), 270 * 16)
        else:
            p.setPen(QPen(QColor(255, 255, 255, 50), 2)); p.drawEllipse(r)
        p.end()


class CircleLoader(QDialog):
    """شاشة التحميل بعد الدخول بنفس دائرة C: الشعار، «أهلاً، الاسم»، حلقة النسبة، وخطوات التشغيل الحقيقية
    (كل خطوة تقرأ رقماً من القاعدة وتظهر نتيجتها). steps: [(عنوان، دالة)]. واجهة متوافقة مع LoadingCard القديمة."""
    def __init__(self, steps, logo=None, name="", version="", tr=lambda s: s, parent=None):
        super().__init__(parent); self.steps, self.tr = list(steps), tr
        from . import royal
        dk = self._dk = royal.is_dark()
        make_round(self, circle_size(540))                              # 100.31.0: أصغر قليلاً من دائرة الدخول
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.panel = CirclePanel(version); lay.addWidget(self.panel)
        v = QVBoxLayout(self.panel); v.setContentsMargins(0, int(self.height() * .1), 0, int(self.height() * .12)); v.setSpacing(4)
        self.spin = LogoSpinner(logo, int(self.height() * .19)); v.addWidget(self.spin, 0, Qt.AlignHCenter)
        a = QLabel("AUREX"); a.setAlignment(Qt.AlignCenter); a.setStyleSheet("color:%s;font-size:30px;font-weight:900;letter-spacing:7px;background:transparent" % (GOLD_L if dk else "#13234A")); v.addWidget(a)
        b = QLabel("H R   P R O"); b.setAlignment(Qt.AlignCenter); b.setStyleSheet("color:%s;font-size:10px;font-weight:800;background:transparent" % ("#C9A227" if dk else "#A8781F")); v.addWidget(b)
        hi = QLabel((tr("أهلاً، %s") % name) if name else tr("جارٍ تحميل بياناتك…")); hi.setAlignment(Qt.AlignCenter)
        hi.setStyleSheet("color:%s;font-size:15px;font-weight:700;background:transparent;margin-top:6px" % ("#E6EAF7" if dk else "#13234A")); v.addWidget(hi)
        self.ring = _Ring(int(self.height() * .17)); v.addWidget(self.ring, 0, Qt.AlignHCenter)
        box = QWidget(); box.setFixedWidth(int(self.width() * .5)); box.setStyleSheet("background:transparent")
        bv = QVBoxLayout(box); bv.setContentsMargins(0, 6, 0, 0); bv.setSpacing(3); self.rows = []
        for title, _ in self.steps + [(tr("تجهيز الواجهة"), None)]:
            rw = QWidget(); rw.setStyleSheet("background:transparent"); h = QHBoxLayout(rw); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(8)
            mk = _Mark(); tl = QLabel(tr(title)); vl = QLabel(""); vl.setStyleSheet("color:%s;font-size:12px;font-weight:800;background:transparent" % ("#F3D98B" if dk else "#A8781F"))
            tl.setStyleSheet("color:%s;font-size:12px;font-weight:600;background:transparent" % ("#8F9BBF" if dk else "#6A7598"))
            h.addWidget(mk); h.addWidget(tl, 1); h.addWidget(vl); bv.addWidget(rw); self.rows.append((mk, tl, vl))
        v.addWidget(box, 0, Qt.AlignHCenter)
        self.status = QLabel(""); self.status.setAlignment(Qt.AlignCenter); self.status.setStyleSheet("color:%s;font-size:11px;background:transparent" % ("#8F9BBF" if dk else "#6A7598")); v.addWidget(self.status)
        v.addStretch(1)
        self.bar = self.ring                                           # توافق: بعض الكود القديم يستعمل bar.setValue
        self.bar.setValue = self.ring.set_value

    def _set(self, i, state, value=""):
        mk, tl, vl = self.rows[i]; mk.state = state; mk.update(); vl.setText(value)
        col = ({"ok": "#C9D1E8", "go": GOLD_L} if self._dk else {"ok": "#24345E", "go": "#A8781F"}).get(state, "#8F9BBF" if self._dk else "#6A7598")
        tl.setStyleSheet("color:%s;font-size:12px;font-weight:%s;background:transparent" % (col, "800" if state == "go" else "600"))

    def run(self):
        center_on_screen(self); self.show(); QApplication.processEvents()
        out, n = {}, max(1, len(self.steps) + 1)
        for i, (title, fn) in enumerate(self.steps):
            self._set(i, "go", self.tr("جارٍ…")); QApplication.processEvents()
            try:
                val = fn(); txt = str(val)
            except Exception:
                val, txt = None, "—"
            out[title] = val; self._set(i, "ok", txt)
            self.ring.set_value(int((i + 1) * 100 / n)); QApplication.processEvents()
        self._set(len(self.steps), "go", self.tr("جارٍ…")); QApplication.processEvents()
        return out

    def finish(self):
        self._set(len(self.steps), "ok", ""); self.ring.set_value(100); QApplication.processEvents()


# ------------------------------------------------------------------ عناصر الرأس
class ClockCapsule(QFrame):
    """الساعة بوسط الرأس داخل كبسولة كحلية: أيقونة بحلقة ذهبية، الوقت بأرقام ذهبية كبيرة، والتاريخ بجانبها.
    نفس واجهة sys_pages.Clock (t، d، h12، tick)."""
    def __init__(self, days, months, tr=lambda s: s, parent=None):
        super().__init__(parent); self.days, self.months, self.tr, self.h12 = days, months, tr, False
        self.setObjectName("clockcap"); self.setFixedHeight(64)
        self.setStyleSheet("QFrame#clockcap{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0B1430,stop:1 #1B2A5E);border:1px solid rgba(212,175,55,0.55);border-radius:22px}"
                           "QFrame#clockcap QLabel{background:transparent}")
        h = QHBoxLayout(self); h.setContentsMargins(16, 6, 18, 6); h.setSpacing(12)
        ic = QLabel(); ic.setFixedSize(40, 40); ic.setPixmap(pix("timer", 21, GOLD_L, 2)); ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet("border:2px solid #D4AF37;border-radius:20px")
        self.t = QLabel(); self.t.setObjectName("clockbig"); self.t.setStyleSheet("color:#F3D98B;font-size:30px;font-weight:900")
        sep = QFrame(); sep.setFixedWidth(1); sep.setStyleSheet("background:rgba(255,255,255,0.16)")
        dv = QVBoxLayout(); dv.setSpacing(0)
        self.d = QLabel(); self.d.setStyleSheet("color:#FFFFFF;font-size:13px;font-weight:800")
        self.d2 = QLabel(); self.d2.setStyleSheet("color:#C9D1E8;font-size:11px")
        dv.addStretch(); dv.addWidget(self.d); dv.addWidget(self.d2); dv.addStretch()
        h.addWidget(ic); h.addWidget(self.t); h.addWidget(sep); h.addLayout(dv)
        self.tick(); self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(1000)

    def compact(self, on):
        """بالنوافذ الضيقة: يختفي التاريخ ويبقى الوقت."""
        self.d.setVisible(not on); self.d2.setVisible(not on)

    def tick(self):
        n = datetime.now()
        if self.h12:
            main, sec = "%d:%s" % ((n.hour % 12) or 12, n.strftime("%M")), ":%s %s" % (n.strftime("%S"), "ص" if n.hour < 12 else "م")
        else:
            main, sec = n.strftime("%H:%M"), n.strftime(":%S")
        self.t.setText('%s<span style="font-size:18px;color:#E6C35C">%s</span>' % (main, sec))
        self.d.setText(self.tr("%s %d %s" % (self.days[n.weekday()], n.day, self.months[n.month - 1])))
        self.d2.setText(str(n.year))


class HdrButton(QPushButton):
    """زر رأس كبير: مربع ناعم بلون خفيف وأيقونة خطية واضحة، وشارة حمراء بالعدد إن وُجد رقم بالنص."""
    def __init__(self, icon, fg, tip="", label="", solid=None, size=44, parent=None):
        super().__init__(parent); self.icon_name, self.fg, self.label, self.solid = icon, fg, label, solid
        self.setFixedSize(size, size); self.setCursor(Qt.PointingHandCursor); self.setToolTip(tip); self.setObjectName("hdrbtn")

    def set_look(self, icon=None, fg=None):
        if icon:
            self.icon_name = icon
        if fg:
            self.fg = fg
        self.update()

    def sizeHint(self):
        return QSize(self.width(), self.height())

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        hv = self.underMouse() or self.isDown()
        if self.solid:
            g = QLinearGradient(r.topLeft(), r.bottomRight()); g.setColorAt(0, QColor(self.solid[0])); g.setColorAt(1, QColor(self.solid[1]))
            p.setBrush(g); p.setPen(QPen(QColor(GOLD), 1.6) if hv else Qt.NoPen)
        else:
            dk = QApplication.palette().window().color().lightness() < 110 and QColor(self.fg).lightness() < 90
            bg = QColor("#C9D1E8" if dk else self.fg); bg.setAlpha(52 if hv else 30); p.setBrush(bg)
            p.setPen(QPen(bg, 1.2) if hv else Qt.NoPen)
        p.drawRoundedRect(r, 14, 14)
        fg = GOLD_L if self.solid else self.fg
        if not self.solid and QApplication.palette().window().color().lightness() < 110 and QColor(fg).lightness() < 90:
            fg = "#C9D1E8"                                         # الوضع الليلي: الأيقونات الكحلية تصير فاتحة لتبقى واضحة
        if self.label:
            if not self.solid and QApplication.palette().window().color().lightness() >= 110:
                from .darkmap import fit
                tint = QColor(fg); w_ = (52 if hv else 30) / 255.0          # 100.39.1: النص فوق خلفيته الملوّنة الشفافة لازم ≥ 4.5:1
                bgc = "#%02X%02X%02X" % tuple(int(round(255 + (x - 255) * w_)) for x in (tint.red(), tint.green(), tint.blue()))
                fg = fit(QColor(fg).name(), bgc, 4.6)
            p.setPen(QColor(fg)); p.setFont(_font(15)); p.drawText(r, Qt.AlignCenter, self.label)
        else:
            s = self.width() * .5; ic = pix(self.icon_name, s, fg, 2.0)
            p.drawPixmap(QRectF((self.width() - s) / 2, (self.height() - s) / 2, s, s), ic, QRectF(ic.rect()))
        num = "".join(ch for ch in self.text() if ch.isdigit())
        if num:
            p.setFont(_font(10)); w = max(18, p.fontMetrics().horizontalAdvance(num) + 10)
            br = QRectF(1, 1, w, 18) if self.layoutDirection() == Qt.RightToLeft else QRectF(self.width() - w - 1, 1, w, 18)
            p.setPen(QPen(QColor("#FFFFFF"), 1.6)); p.setBrush(QColor("#DC2626")); p.drawRoundedRect(br, 9, 9)   # 100.39.1: أحمر أغمق شوي — الرقم الأبيض أوضح
            p.setPen(QColor("#FFFFFF")); p.drawText(br, Qt.AlignCenter, num)
        p.end()


class UserCard(QToolButton):
    """بطاقة المستخدم بالزاوية: صورة دائرية بإطار ذهبي ونقطة خضراء (متصل)، الاسم بخط واضح، وتحته شارة ذهبية بالدور مع تاج."""
    def __init__(self, name, role, dark=lambda: False, parent=None):
        super().__init__(parent); self.name, self.role, self.dark = name, role, dark
        self.setObjectName("usercard"); self.setCursor(Qt.PointingHandCursor); self.setPopupMode(QToolButton.InstantPopup)
        self.setText("".join(w[:1] for w in name.split()[:2]) or "؟"); self.setToolTip(name); self.setProperty("no_tr", True)
        f1, f2 = _font(14), _font(11)
        from PySide6.QtGui import QFontMetrics
        w = max(QFontMetrics(f1).horizontalAdvance(name), QFontMetrics(f2).horizontalAdvance(role) + 26)
        self.full_w = min(260, int(w) + 98); self.compact_on = False
        self.setFixedSize(self.full_w, 58)

    def compact(self, on):
        """بالنوافذ الضيقة (أقل من 1300): الصورة فقط، والاسم بالتلميح وبالتحية وبالشريط السفلي، كي لا تنقصّ التحية."""
        on = bool(on)
        if on != self.compact_on:
            self.compact_on = on; self.setFixedSize(62 if on else self.full_w, 58); self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        rtl = self.layoutDirection() == Qt.RightToLeft; dark = self.dark()
        bd = QLinearGradient(r.topLeft(), r.bottomRight()); bd.setColorAt(0, QColor("#F6DC8F")); bd.setColorAt(1, QColor(GOLD_D))
        p.setBrush(QColor("#16213F" if dark else "#FFFFFF")); p.setPen(QPen(bd, 2.2 if self.underMouse() else 1.5)); p.drawRoundedRect(r, 20, 20)
        av = 44; ax = r.right() - 8 - av if rtl else r.left() + 8; ay = r.center().y() - av / 2
        if getattr(self, "compact_on", False):
            ax = r.center().x() - av / 2
        ar = QRectF(ax, ay, av, av)
        cg = QConicalGradient(ar.center(), 0); cg.setColorAt(0, QColor("#F6DC8F")); cg.setColorAt(.5, QColor(GOLD_D)); cg.setColorAt(1, QColor("#F6DC8F"))
        p.setPen(Qt.NoPen); p.setBrush(cg); p.drawEllipse(ar)
        ig = QLinearGradient(ar.topLeft(), ar.bottomRight()); ig.setColorAt(0, QColor(NAVY)); ig.setColorAt(1, QColor(NAVY2))
        p.setBrush(ig); p.drawEllipse(ar.adjusted(2.5, 2.5, -2.5, -2.5))
        p.setPen(QColor(GOLD_L)); p.setFont(_font(15)); p.drawText(ar, Qt.AlignCenter, self.text())
        dot = QPointF(ar.left() + 6, ar.bottom() - 6) if rtl else QPointF(ar.right() - 6, ar.bottom() - 6)
        p.setPen(QPen(QColor("#16213F" if dark else "#FFFFFF"), 2.5)); p.setBrush(QColor("#22C55E")); p.drawEllipse(dot, 6, 6)
        if getattr(self, "compact_on", False):
            p.end(); return
        tx0 = r.left() + 26 if rtl else ax + av + 10; tw = (ax - 10) - tx0 if rtl else r.right() - 26 - tx0
        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
        p.setPen(QColor("#FFFFFF" if dark else NAVY)); p.setFont(_font(14)); p.drawText(QRectF(tx0, r.top() + 7, tw, 22), al, self.name)
        p.setFont(_font(11)); fm = p.fontMetrics(); cw = fm.horizontalAdvance(self.role) + 30
        chip = QRectF(tx0 + tw - cw, r.top() + 31, cw, 19) if rtl else QRectF(tx0, r.top() + 31, cw, 19)
        p.setPen(Qt.NoPen); p.setBrush(QColor(212, 175, 55, 60 if dark else 40)); p.drawRoundedRect(chip, 9.5, 9.5)
        cr = pix("crown", 12, GOLD_D if not dark else GOLD_L, 2.0)
        cx = chip.right() - 18 if rtl else chip.left() + 6
        p.drawPixmap(QRectF(cx, chip.top() + 3.5, 12, 12), cr, QRectF(cr.rect()))
        p.setPen(QColor("#8A6D1F" if not dark else GOLD_L))
        p.drawText(chip.adjusted(8, 0, -22, 0) if rtl else chip.adjusted(22, 0, -8, 0), Qt.AlignCenter, self.role)
        p.setPen(QColor(GOLD_D)); p.setFont(_font(11)); p.drawText(QRectF(r.left() + 8, r.top(), 14, r.height()) if rtl else QRectF(r.right() - 22, r.top(), 14, r.height()), Qt.AlignCenter, "▾")
        p.end()


# ------------------------------------------------------------------ البحث: أيقونة تُنزل شريط الكتابة مع النتائج
class SearchPopup(QFrame):
    """لوحة بحث تنزل تحت أيقونة البحث: حقل كتابة كبير، ونتائج فورية (موظفون وشاشات) أثناء الكتابة.
    Enter بلا اختيار = البحث العام القديم (submit)."""
    submit = Signal()
    open_employee = Signal(str)
    open_section = Signal(str)

    def __init__(self, parent, tr=lambda s: s):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.tr = tr; self.setAttribute(Qt.WA_TranslucentBackground, True); self.setObjectName("srchpop")
        self.emps, self.sections = [], []
        outer = QVBoxLayout(self); outer.setContentsMargins(10, 10, 10, 14)
        card = QFrame(); card.setObjectName("srchcard"); outer.addWidget(card)
        card.setStyleSheet("QFrame#srchcard{background:#FFFFFF;border:1px solid #E8E2CF;border-radius:22px}"
                           "QLineEdit#gsearch{background:#FFFFFF;color:#0B1430;border:2px solid #D4AF37;border-radius:16px;padding:8px 14px;font-size:15px;font-weight:700}"
                           "QListWidget{background:transparent;border:none;outline:0}"
                           "QListWidget::item{border-radius:14px;padding:0px;margin:1px 0}"
                           "QListWidget::item:selected,QListWidget::item:hover{background:#FBF5E4}"
                           "QLabel{background:transparent}")
        try:
            from PySide6.QtWidgets import QGraphicsDropShadowEffect
            sh = QGraphicsDropShadowEffect(card); sh.setBlurRadius(40); sh.setOffset(0, 14); sh.setColor(QColor(15, 23, 42, 70)); card.setGraphicsEffect(sh)
        except Exception:
            pass
        v = QVBoxLayout(card); v.setContentsMargins(12, 12, 12, 10); v.setSpacing(8)
        self.edit = QLineEdit(); self.edit.setObjectName("gsearch"); self.edit.setMinimumHeight(48)
        self.edit.setPlaceholderText(tr("ابحث عن موظف بالاسم أو الرقم، أو عن شاشة…"))
        self.edit.addAction(_qicon(pix("search", 20, GOLD_D, 2.0)), QLineEdit.LeadingPosition)
        v.addWidget(self.edit)
        self.head = QLabel(""); self.head.setStyleSheet("color:#B8901F;font-size:11px;font-weight:800;padding:0 6px"); v.addWidget(self.head)
        self.list = QListWidget(); self.list.setMinimumHeight(60); v.addWidget(self.list)
        foot = QLabel(tr("↵ فتح  •  ↑↓ تنقّل  •  Esc إغلاق")); foot.setStyleSheet("color:#8A93AD;font-size:11px;padding:2px 6px"); v.addWidget(foot)
        self.setFixedWidth(520)
        self.edit.textChanged.connect(self._filter); self.edit.returnPressed.connect(self._enter)
        self.list.itemActivated.connect(self._activate); self.list.itemClicked.connect(self._activate)
        self.edit.installEventFilter(self)

    def eventFilter(self, o, e):
        from PySide6.QtCore import QEvent
        if o is self.edit and e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Down, Qt.Key_Up) and self.list.count():
            r = self.list.currentRow() + (1 if e.key() == Qt.Key_Down else -1)
            self.list.setCurrentRow(max(0, min(self.list.count() - 1, r))); return True
        return super().eventFilter(o, e)

    def set_data(self, emps=None, sections=None):
        if emps is not None:
            self.emps = emps
        if sections is not None:
            self.sections = sections
        self._filter(self.edit.text())

    def _row(self, title, sub, avatar=None, icon=None):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(8, 6, 8, 6); h.setSpacing(10)
        a = QLabel(); a.setFixedSize(40, 40); a.setAlignment(Qt.AlignCenter)
        if icon:
            a.setPixmap(disc(icon, 40, GOLD_D, QColor("#F6F2E6"), .5))
        else:
            a.setText(avatar); a.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0B1430,stop:1 #1B2A5E);color:#F3D98B;"
                                               "border:2px solid #D4AF37;border-radius:20px;font-weight:900;font-size:13px")
        tv = QVBoxLayout(); tv.setSpacing(0)
        t = QLabel(title); t.setStyleSheet("color:#0B1430;font-size:14px;font-weight:800"); s = QLabel(sub); s.setStyleSheet("color:#8A93AD;font-size:11px")
        tv.addWidget(t); tv.addWidget(s); h.addWidget(a); h.addLayout(tv, 1); return w

    def _filter(self, q):
        q = (q or "").strip(); ql = q.lower(); self.list.clear(); n = 0
        if q:
            hits = [e for e in self.emps if ql in (e.get("name") or "").lower() or q in str(e.get("code") or "") or q in str(e.get("phone") or "")][:5]
            secs = [s for s in self.sections if ql in s[1].lower()][:3]
        else:
            hits, secs = [], []
        for e in hits:
            nm = e.get("name") or ""; it = QListWidgetItem(); it.setData(Qt.UserRole, ("emp", nm))
            sub = " • ".join(x for x in (str(e.get("dept") or e.get("dept_name") or ""), "#" + str(e.get("code") or "")) if x and x != "#")
            w = self._row(nm, sub, "".join(x[:1] for x in nm.split()[:2]) or "؟"); it.setSizeHint(QSize(0, 54))
            self.list.addItem(it); self.list.setItemWidget(it, w); n += 1
        for key, title, ic in secs:
            it = QListWidgetItem(); it.setData(Qt.UserRole, ("sec", key)); w = self._row(title, self.tr("شاشة بالبرنامج"), icon=ic or "report")
            it.setSizeHint(QSize(0, 54)); self.list.addItem(it); self.list.setItemWidget(it, w); n += 1
        if q and not n:
            self.head.setText(self.tr("لا نتائج: اضغط Enter للبحث في كل الموظفين"))
        else:
            self.head.setText((self.tr("النتائج (%d)") % n) if n else self.tr("اكتب اسم موظف أو رقمه أو اسم شاشة"))
        self.list.setFixedHeight(min(5, max(1, n)) * 56 if n else 4)
        if n:
            self.list.setCurrentRow(0)
        self.adjustSize()

    def _enter(self):
        it = self.list.currentItem()
        if it is not None and self.edit.text().strip():
            return self._activate(it)
        self.close(); self.submit.emit()

    def _activate(self, it):
        kind, val = it.data(Qt.UserRole); self.close()
        (self.open_employee if kind == "emp" else self.open_section).emit(val)

    def show_under(self, anchor):
        self._filter(self.edit.text()); self.adjustSize(); rtl = anchor.layoutDirection() == Qt.RightToLeft
        gp = anchor.mapToGlobal(QPoint(anchor.width() if rtl else 0, anchor.height() + 2))
        x = gp.x() - self.width() + 10 if rtl else gp.x() - 10
        scr = anchor.screen().availableGeometry() if anchor.screen() else None
        if scr is not None:
            x = max(scr.left() + 4, min(x, scr.right() - self.width() - 4))
        self.move(x, gp.y()); self.show(); self.edit.setFocus(); self.edit.selectAll()


def _qicon(pm):
    from PySide6.QtGui import QIcon
    return QIcon(pm)


def nav_icon(name, checked=False, size=32):
    """أيقونة تبويب الشريط العائم: دائرة شفافة فيها أيقونة ذهبية (وكحلية عند التحديد)."""
    from PySide6.QtGui import QIcon
    ic = QIcon(disc(name, size, GOLD_L, QColor(255, 255, 255, 22), .56, 1.9))
    ic.addPixmap(disc(name, size, NAVY, QColor(11, 20, 48, 34), .56, 1.9), QIcon.Normal, QIcon.On)
    ic.addPixmap(disc(name, size, NAVY, QColor(11, 20, 48, 34), .56, 1.9), QIcon.Disabled, QIcon.Off)
    return ic
