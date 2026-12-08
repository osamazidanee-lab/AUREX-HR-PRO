"""مظهر AUREX HR PRO الحديث + أيقونات مرسومة بالكود (بلا ملفات خارجية)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

QSS = """
QMainWindow, QDialog, QWidget#root { background: #F7F5FB; }
QWidget { color: #17141F; font-size: 13px; }
QStackedWidget, QStackedWidget > QWidget { background: transparent; }
QLabel { background: transparent; }
QFrame#sidebar { background: #17141F; border: none; }
QFrame#sidebar QLabel { color: #F6F1FF; }
QFrame#sidebar QLabel#brand { font-size: 17px; font-weight: 700; }
QFrame#sidebar QLabel#brandsub { color: #A79FBA; font-size: 12px; }
QFrame#sidebar QLabel#hint { color: #A79FBA; font-size: 11px; }
QPushButton#nav { background: transparent; border: none; border-radius: 10px; color: #D9D3E8; text-align: right; padding: 11px 14px; font-weight: 600; }
QPushButton#nav:hover { background: #262132; color: #ffffff; }
QPushButton#nav:checked { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #5B2EE5, stop:1 #8A55F0); color: #ffffff; }
QGroupBox { background: #ffffff; border: 1px solid #E7E2F1; border-radius: 14px; margin-top: 18px; padding: 14px 10px 10px 10px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top right; right: 16px; padding: 0 8px; color: #5B2EE5; }
QListWidget, QTableWidget, QPlainTextEdit, QTextEdit, QTextBrowser { background: #ffffff; border: 1px solid #E7E2F1; border-radius: 12px; gridline-color: #F0ECF7; selection-background-color: #E9E1FF; selection-color: #17141F; alternate-background-color: #FAF8FE; }
QHeaderView::section { background: #F6F1FF; color: #4A4458; border: none; border-bottom: 1px solid #E7E2F1; padding: 9px; font-weight: 700; }
QTableCornerButton::section { background: #F6F1FF; border: none; }
QLineEdit, QSpinBox, QComboBox, QDateEdit { background: #ffffff; border: 1px solid #D9D3E8; border-radius: 10px; padding: 7px 10px; selection-background-color: #5B2EE5; selection-color: white; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus { border: 1px solid #5B2EE5; }
QComboBox QAbstractItemView { background: #ffffff; color: #17141F; selection-background-color: #E9E1FF; selection-color: #17141F; border: 1px solid #D9D3E8; }
QPushButton { background: #ffffff; border: 1px solid #D9D3E8; border-radius: 10px; padding: 8px 16px; font-weight: 600; color: #2B2440; }
QPushButton:hover { background: #F6F1FF; border-color: #5B2EE5; }
QPushButton:pressed { background: #E9E1FF; }
QPushButton:disabled { color: #A79FBA; background: #F3F1F7; }
QPushButton:default, QPushButton#primary { background: #5B2EE5; color: #ffffff; border: 1px solid #5B2EE5; }
QPushButton#primary:hover { background: #4B22CC; }
QCheckBox, QRadioButton { spacing: 8px; background: transparent; }
QListWidget#side { padding: 8px; outline: none; }
QListWidget#side::item { padding: 11px 10px; margin: 2px; border-radius: 10px; }
QListWidget#side::item:selected { background: #E9E1FF; color: #17141F; }
QScrollBar:vertical { background: transparent; width: 10px; } QScrollBar::handle:vertical { background: #C9BFE3; border-radius: 5px; min-height: 24px; }
QScrollBar:horizontal { background: transparent; height: 10px; } QScrollBar::handle:horizontal { background: #C9BFE3; border-radius: 5px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QMessageBox, QMessageBox QLabel { background: #ffffff; color: #17141F; }
QFrame#card { background: #ffffff; border: 1px solid #E7E2F1; border-radius: 16px; }
QFrame#card QLabel#big { font-size: 32px; font-weight: 700; }
QFrame#card QLabel#cap { font-size: 13px; color: #6B6480; }
QLabel#title { font-size: 22px; font-weight: 700; color: #17141F; }
QLabel#hint { color: #6B6480; }
QLabel#clock { font-size: 18px; font-weight: 700; color: #5B2EE5; }
QLabel#date { font-size: 11px; color: #6B6480; }
QToolTip { background: #17141F; color: #ffffff; border: none; padding: 5px; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { width: 0; border: none; }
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
    """أيقونة ملوّنة مسطّحة: مربع بتدرّج لوني + رمز أبيض."""
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    r = QRectF(0, 0, size, size); path = QPainterPath(); path.addRoundedRect(r, size * .28, size * .28)
    g = QLinearGradient(r.topLeft(), r.bottomRight()); g.setColorAt(0, QColor(c1)); g.setColorAt(1, QColor(c2)); p.fillPath(path, g)
    glyph = _pix(ICONS[name], 64, "#ffffff").scaled(int(size * .56), int(size * .56), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    p.drawPixmap(int((size - glyph.width()) / 2), int((size - glyph.height()) / 2), glyph); p.end()
    return QIcon(pm)


def logo(size=64, bar="#F6F1FF"):
    """شعار AUREX (حرف A من خطّين متقاطعين) مرسوم بالكود."""
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.scale(size / 100, size / 100)
    for start, end, c1, c2 in (((14, 90), (60, 10), "#5B2EE5", "#B07CFF"), ((86, 90), (40, 10), "#FF5C8A", "#FF9E7A")):
        g = QLinearGradient(QPointF(*start), QPointF(*end)); g.setColorAt(0, QColor(c1)); g.setColorAt(1, QColor(c2))
        p.setPen(QPen(QBrush(g), 7, Qt.SolidLine, Qt.FlatCap)); p.drawLine(QPointF(*start), QPointF(*end))
    p.setPen(QPen(QColor(bar), 4, Qt.SolidLine, Qt.FlatCap)); p.drawLine(QPointF(29, 64), QPointF(71, 64)); p.end()
    return pm


def apply(app):
    app.setStyleSheet(QSS)
