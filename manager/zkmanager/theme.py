"""مظهر زجاجي (Glassmorphism) + أيقونات مرسومة بالكود (بلا ملفات خارجية)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

QSS = """
QMainWindow, QDialog { background: #ffffff; }
QWidget { color: #0F2A43; font-size: 13px; }
QStackedWidget, QStackedWidget > QWidget { background: transparent; }
QLabel { background: transparent; }
QGroupBox { background: rgba(255,255,255,0.75); border: 1px solid rgba(100, 116, 139,0.28); border-radius: 14px; margin-top: 16px; padding: 14px 10px 10px 10px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top right; right: 16px; padding: 0 8px; color: #0E7C74; }
QListWidget, QTableWidget, QPlainTextEdit, QTextEdit, QTextBrowser { background: rgba(255,255,255,0.88); border: 1px solid rgba(100, 116, 139,0.30); border-radius: 12px; gridline-color: rgba(100, 116, 139,0.18); selection-background-color: rgba(14, 124, 116,0.28); selection-color: #1B3D5C; alternate-background-color: rgba(14, 124, 116,0.05); }
QHeaderView::section { background: rgba(14, 124, 116,0.12); color: #1B3D5C; border: none; padding: 6px; font-weight: 700; }
QTableCornerButton::section { background: rgba(14, 124, 116,0.12); border: none; }
QLineEdit, QSpinBox, QComboBox, QDateEdit, QTimeEdit, QDoubleSpinBox { background: rgba(255,255,255,0.95); border: 1px solid rgba(100, 116, 139,0.40); border-radius: 10px; padding: 6px 10px; selection-background-color: #0E7C74; selection-color: white; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus, QTimeEdit:focus, QDoubleSpinBox:focus { border: 1px solid #0E7C74; background: #ffffff; }
QComboBox QAbstractItemView { background: #ffffff; color: #0F2A43; selection-background-color: #F4F6F8; selection-color: #1B3D5C; border: 1px solid #CDEBE7; border-radius: 8px; }
QPushButton { background: rgba(255,255,255,0.98); border: 1px solid rgba(14, 124, 116,0.45); border-radius: 11px; padding: 7px 16px; font-weight: 600; color: #1B3D5C; }
QPushButton:hover { background: #F4F6F8; border-color: #0E7C74; }
QPushButton:pressed { background: #CDEBE7; }
QPushButton:disabled { color: rgba(30,41,59,0.38); border-color: rgba(100, 116, 139,0.2); background: rgba(241,245,249,0.8); }
QPushButton:default { background: #0E7C74; color: white; border: 1px solid #0E7C74; }
QCheckBox, QRadioButton { spacing: 8px; background: transparent; }
QListWidget#side { background: rgba(255,255,255,0.8); border: 1px solid rgba(100, 116, 139,0.3); border-radius: 18px; padding: 8px; outline: none; }
QListWidget#side::item { padding: 11px 10px; margin: 3px 2px; border-radius: 12px; }
QListWidget#side::item:hover { background: rgba(14, 124, 116,0.10); }
QListWidget#side::item:selected { background: rgba(14, 124, 116,0.30); border: 1px solid rgba(14, 124, 116,0.5); color: #1B3D5C; }
QScrollBar:vertical { background: transparent; width: 10px; } QScrollBar::handle:vertical { background: rgba(14, 124, 116,0.35); border-radius: 5px; min-height: 24px; }
QScrollBar:horizontal { background: transparent; height: 10px; } QScrollBar::handle:horizontal { background: rgba(14, 124, 116,0.35); border-radius: 5px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QMessageBox, QMessageBox QLabel { background: #ffffff; color: #0F2A43; }
QFrame#card { background: rgba(255,255,255,0.92); border: 1px solid rgba(14, 124, 116,0.30); border-radius: 18px; }
QFrame#card QLabel#big { font-size: 34px; font-weight: 700; color: #0E7C74; }
QFrame#card QLabel#cap { font-size: 13px; color: #55636F; }
QLabel#title { font-size: 22px; font-weight: 700; color: #1B3D5C; }
QLabel#hint { color: #55636F; }
QLabel#clock { font-size: 20px; font-weight: 700; color: #0E7C74; }
QLabel#date { font-size: 11px; color: #55636F; }
QTabWidget::pane { border: 1px solid rgba(100, 116, 139,0.3); border-radius: 12px; background: rgba(255,255,255,0.7); top: -1px; }
QTabBar::tab { background: rgba(255,255,255,0.8); border: 1px solid rgba(100, 116, 139,0.28); padding: 7px 16px; margin: 2px; border-radius: 10px; }
QTabBar::tab:selected { background: #F4F6F8; color: #1B3D5C; font-weight: 700; }
QScrollArea { background: transparent; border: 1px solid rgba(100, 116, 139,0.25); border-radius: 12px; }
QScrollArea > QWidget > QWidget { background: transparent; }
QPushButton#dock { padding: 0; border-radius: 13px; min-width: 40px; max-width: 40px; min-height: 40px; max-height: 40px; background: transparent; border: 1px solid transparent; }
QPushButton#dock:hover { background: rgba(14, 124, 116,0.12); border-color: rgba(14, 124, 116,0.4); }
QPushButton#back { padding: 8px 18px; font-size: 14px; }
QPushButton#bk { padding: 6px 12px; }
QToolTip { background: #ffffff; color: #1B3D5C; border: 1px solid #0E7C74; padding: 5px; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { width: 0; border: none; }
QProgressBar { border: 1px solid rgba(14, 124, 116,0.4); border-radius: 8px; text-align: center; background: white; }
QProgressBar::chunk { background: #0E7C74; border-radius: 7px; }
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


def _list(p, s):
    for y in (.26, .5, .74):
        p.drawLine(QPointF(.34 * s, y * s), QPointF(.86 * s, y * s)); p.drawEllipse(QRectF(.14 * s, (y - .04) * s, .08 * s, .08 * s))


def _home(p, s):
    path = QPainterPath(); path.moveTo(.12 * s, .48 * s); path.lineTo(.5 * s, .14 * s); path.lineTo(.88 * s, .48 * s); p.drawPath(path)
    p.drawRect(QRectF(.24 * s, .46 * s, .52 * s, .4 * s)); p.drawRect(QRectF(.42 * s, .62 * s, .16 * s, .24 * s))


def _mail(p, s):
    p.drawRoundedRect(QRectF(.12 * s, .24 * s, .76 * s, .52 * s), s * .04, s * .04)
    path = QPainterPath(); path.moveTo(.14 * s, .28 * s); path.lineTo(.5 * s, .56 * s); path.lineTo(.86 * s, .28 * s); p.drawPath(path)


ICONS = {"dash": _dash, "new": _plus, "customers": _people, "db": _db, "telegram": _tg, "settings": _gear, "key": _key, "shield": _shield, "list": _list, "home": _home, "mail": _mail}


def icon(name, color="#ffffff"):
    return QIcon(_pix(ICONS[name], 64, color))


def badge(name, c1, c2, size=44):
    """أيقونة زجاجية ملوّنة: مربع بتدرّج لوني + لمعة + رمز أبيض."""
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    r = QRectF(1.5, 1.5, size - 3, size - 3); path = QPainterPath(); path.addRoundedRect(r, size * .3, size * .3)
    g = QLinearGradient(r.topLeft(), r.bottomRight()); g.setColorAt(0, QColor(c1)); g.setColorAt(1, QColor(c2)); p.fillPath(path, g)
    sh = QLinearGradient(r.topLeft(), r.bottomLeft()); sh.setColorAt(0, QColor(255, 255, 255, 110)); sh.setColorAt(.55, QColor(255, 255, 255, 0)); p.fillPath(path, sh)
    p.setPen(QPen(QColor(255, 255, 255, 150), 1.2)); p.drawPath(path)
    glyph = _pix(ICONS[name], 64, "#ffffff").scaled(int(size * .56), int(size * .56), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    p.drawPixmap(int((size - glyph.width()) / 2), int((size - glyph.height()) / 2), glyph); p.end()
    return QIcon(pm)


def apply(app):
    app.setStyleSheet(QSS)
