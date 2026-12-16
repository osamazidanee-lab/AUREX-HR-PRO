# -*- coding: utf-8 -*-
"""مكوّنات تصميم نافذة الموظف (10.3.1): بطاقات بعمودين، حقول بعنوان فوقها، أزرار تبديل (Toggle)، أزرار اختيار (Seg)،
ترويسة متدرّجة وشريط جانبي — مطابقة لمخطط التصميم المعتمد."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from . import theme

QSS = """
QDialog#empdlg { background: #F4F6FF; }
QFrame#emphdr { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3B5BE8, stop:1 #2F6BF0); border: none; }
QFrame#emphdr QLabel { background: transparent; color: #FFFFFF; }
QLabel#hdrtitle { font-size: 19px; font-weight: 800; }
QLabel#hdrsub { font-size: 12px; color: #DCE6FF; }
QLabel#hdrbadge { background: rgba(255,255,255,0.18); border: 1px solid rgba(255,255,255,0.35); border-radius: 11px; padding: 4px 12px; font-size: 12px; font-weight: 700; }
QDialog#empdlg QFrame#card { background: #FFFFFF; border: 1px solid #DDE3F7; border-radius: 16px; }
QDialog#empdlg QFrame#card QLabel { background: transparent; }
QDialog#empdlg QLabel#flabel { color: #64748B; font-size: 11px; font-weight: 700; }
QDialog#empdlg QLabel#ctitle { font-size: 15px; font-weight: 800; color: #1E293B; }
QDialog#empdlg QLabel#chint { color: #475569; font-size: 11px; }
QDialog#empdlg QLineEdit, QDialog#empdlg QComboBox, QDialog#empdlg QSpinBox, QDialog#empdlg QDoubleSpinBox, QDialog#empdlg QDateEdit {
    background: #FFFFFF; border: 1px solid #C9D5F5; border-radius: 11px; padding: 0 10px; min-height: 34px; font-weight: 700; color: #1E293B; }
QDialog#empdlg QPlainTextEdit { background: #FFFFFF; border: 1px solid #C9D5F5; border-radius: 11px; padding: 6px 10px; font-weight: 600; }
QDialog#empdlg QLineEdit:focus, QDialog#empdlg QComboBox:focus, QDialog#empdlg QSpinBox:focus, QDialog#empdlg QDoubleSpinBox:focus, QDialog#empdlg QPlainTextEdit:focus { border: 1.5px solid #2563EB; }
QDialog#empdlg QSpinBox::up-button, QDialog#empdlg QSpinBox::down-button, QDialog#empdlg QDoubleSpinBox::up-button, QDialog#empdlg QDoubleSpinBox::down-button { width: 0; border: none; }
QDialog#empdlg QComboBox::drop-down { border: none; width: 24px; }
QListWidget#empnav { background: #E9EEFF; border: 1px solid #DDE3F7; border-radius: 18px; padding: 8px; outline: 0; }
QListWidget#empnav::item { height: 42px; border-radius: 13px; padding: 0 8px; margin: 2px 0; color: #334155; font-weight: 700; }
QListWidget#empnav::item:hover { background: #F3F6FF; }
QListWidget#empnav::item:selected { background: #FFFFFF; border: 1.5px solid #2563EB; color: #1D4ED8; }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QPushButton#savebtn { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2563EB, stop:1 #1D4ED8); color: #FFFFFF; border: none; border-radius: 12px; padding: 0 22px; min-height: 38px; font-weight: 800; font-size: 14px; }
QPushButton#cancelbtn { background: #FFFFFF; color: #334155; border: 1px solid #C9D5F5; border-radius: 12px; padding: 0 22px; min-height: 38px; font-weight: 700; font-size: 14px; }
QPushButton[seg="1"], QPushButton[seg="blue"] { background: #FFFFFF; border: 1px solid #C9D5F5; border-radius: 10px; padding: 0 14px; min-height: 32px; font-weight: 700; color: #475569; }
QPushButton[seg="1"]:checked { background: #FCE7F3; border: 1.5px solid #DB2777; color: #BE185D; }
QPushButton[seg="blue"]:checked { background: #DBEAFE; border: 1.5px solid #2563EB; color: #1D4ED8; }
QPushButton[day="1"] { background: #FFFFFF; border: 1px solid #C9D5F5; border-radius: 10px; min-height: 32px; padding: 0 4px; font-weight: 700; color: #475569; }
QPushButton[day="1"]:checked { background: #FEF3C7; border: 1.5px solid #D97706; color: #92400E; }
QPushButton[ghost="1"] { background: #FFFFFF; border: 1px dashed #A9B7DE; border-radius: 11px; min-height: 34px; color: #64748B; font-weight: 700; }
QPushButton[solid="1"] { background: #2563EB; color: #FFFFFF; border: none; border-radius: 11px; min-height: 34px; padding: 0 14px; font-weight: 700; }
QProgressBar { background: #DCE4FA; border: none; border-radius: 5px; }
QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C3AED, stop:1 #2563EB); border-radius: 5px; }
"""


def _T(s):
    from . import pages as P
    return P.T(s)


class Toggle(QCheckBox):
    """مفتاح تبديل: نص بالجهة اليمنى والمفتاح بالجهة اليسرى؛ يبقى QCheckBox فيعمل isChecked/toggled كالمعتاد."""
    def __init__(self, text="", tint="#2563EB", flat=False):
        super().__init__(text); self.tint, self.flat = tint, flat
        self.setCursor(Qt.PointingHandCursor); self.setMinimumHeight(38)

    def sizeHint(self):
        return QSize(150, 38)

    def minimumSizeHint(self):
        return QSize(110, 38)

    def paintEvent(self, ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        on, tint = self.isChecked(), QColor(theme.c(self.tint, "bg"))
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if not self.isEnabled():
            p.setOpacity(.45)                         # 100.33.0: المطفي بيبان مطفي
        if not self.flat:
            fill = QColor(tint); fill.setAlpha(28 if on else 0)
            p.setPen(QPen(tint if on else QColor(theme.c("#D5DEF5", "line")), 1.2)); p.setBrush(fill if on else QColor(theme.c("#F8FAFF", "bg")))
            p.drawRoundedRect(r, 11, 11)
        sw = QRectF(r.left() + 10, r.center().y() - 9, 34, 18)
        p.setPen(Qt.NoPen); p.setBrush(tint if on else QColor(theme.c("#CBD5E1", "bg"))); p.drawRoundedRect(sw, 9, 9)
        kx = sw.right() - 16 if on else sw.left() + 2
        p.setBrush(QColor("#FFFFFF")); p.drawEllipse(QRectF(kx, sw.top() + 2, 14, 14))
        f = self.font(); f.setBold(True); p.setFont(f)
        p.setPen(QColor(theme.c(tint.darker(125).name(), "text")) if on else QColor(theme.c("#94A3B8", "text")))
        p.drawText(QRectF(r.left() + 52, r.top(), r.width() - 62, r.height()), Qt.AlignRight | Qt.AlignVCenter, self.text())


class Switch(QCheckBox):
    """100.33.0: مفتاح تشغيل/إطفاء صغير (أخضر ومعه ✓ لما يكون شغّال) — QCheckBox عادي من جوّا."""
    def __init__(self, checked=False, tip=""):
        super().__init__(); self.setChecked(bool(checked)); self.setCursor(Qt.PointingHandCursor); self.setFixedSize(54, 30)
        if tip:
            self.setToolTip(tip)
        self.toggled.connect(lambda *_: self.update())

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def sizeHint(self):
        return QSize(54, 30)

    def paintEvent(self, ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        on, en = self.isChecked(), self.isEnabled(); r = QRectF(1, 2, 52, 26)
        p.setPen(Qt.NoPen)
        if on:
            from PySide6.QtGui import QLinearGradient
            g = QLinearGradient(r.topLeft(), r.topRight()); g.setColorAt(0, QColor("#15803D")); g.setColorAt(1, QColor("#22C55E")); p.setBrush(g)
        else:
            p.setBrush(QColor(theme.c("#E2E8F0", "line")))
        if not en:
            p.setOpacity(.45)
        p.drawRoundedRect(r, 13, 13)
        knob = QRectF(r.left() + 3 if on else r.right() - 23, r.top() + 3, 20, 20)
        p.setBrush(QColor("#FFFFFF")); p.drawEllipse(knob)
        if on:
            p.setPen(QPen(QColor("#16A34A"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            c = knob.center(); p.drawPolyline([c + QPointF(-4.5, .5), c + QPointF(-1.2, 3.8), c + QPointF(4.8, -3.6)])


class ToggleVal(QFrame):
    """صف: مفتاح تبديل + قيمة رقمية (بدلات/استقطاعات)."""
    def __init__(self, cb, sp, tint="#2563EB"):
        super().__init__(); self.cb, self.sp, self.tint = cb, sp, tint
        cb.flat = True; cb.tint = tint
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 8, 0); h.setSpacing(4)
        sp.setFixedWidth(74); sp.setStyleSheet("QAbstractSpinBox{border:none;background:transparent;font-weight:800;min-height:30px;color:%s}" % tint)
        h.addWidget(sp); h.addWidget(cb, 1); cb.toggled.connect(lambda *_: self.update()); self.setMinimumHeight(40)

    def paintEvent(self, ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        on, tint = self.cb.isChecked(), QColor(theme.c(self.tint, "bg")); r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        fill = QColor(tint); fill.setAlpha(28 if on else 0)
        p.setPen(QPen(tint if on else QColor(theme.c("#D5DEF5", "line")), 1.2)); p.setBrush(fill if on else QColor(theme.c("#F8FAFF", "bg"))); p.drawRoundedRect(r, 11, 11)


class Seg(QWidget):
    """أزرار اختيار أفقية تحلّ محل QComboBox (يبقى الـcombo مصدر القيمة)."""
    def __init__(self, combo, kind="1"):
        super().__init__(); self.combo = combo; combo.hide()
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6); self.grp = QButtonGroup(self); self.grp.setExclusive(True)
        for i in range(combo.count()):
            t = combo.itemText(i)
            if not t:
                continue
            b = QPushButton(_T(t)); b.setCheckable(True); b.setProperty("seg", kind); b.setCursor(Qt.PointingHandCursor)
            b.setChecked(i == combo.currentIndex()); b.clicked.connect(lambda _=False, i=i: combo.setCurrentIndex(i)); self.grp.addButton(b); h.addWidget(b, 1)
        combo.currentIndexChanged.connect(self._sync)

    def _sync(self, i):
        bs = self.grp.buttons()
        for b in bs:
            b.setChecked(False)
        for b in bs:
            if b.text() == _T(self.combo.itemText(i)):
                b.setChecked(True)


def field(label, w):
    f = QWidget(); v = QVBoxLayout(f); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(3)
    l = QLabel(_T(label)); l.setObjectName("flabel"); v.addWidget(l); v.addWidget(w); return f


class FormGrid(QGridLayout):
    """بديل QFormLayout: عمودان، عنوان كل حقل فوقه. نفس واجهة addRow القديمة فلا تتغيّر الشيفرة المستدعية."""
    def __init__(self, cols=2):
        super().__init__(); self.cols, self.i = cols, 0
        self.setHorizontalSpacing(10); self.setVerticalSpacing(8); self.setContentsMargins(0, 0, 0, 0)
        for c in range(cols):
            self.setColumnStretch(c, 1)

    def _cell(self, w, span=1):
        if span >= self.cols and self.i % self.cols:
            self.i += self.cols - self.i % self.cols
        r, c = divmod(self.i, self.cols)
        (self.addLayout if hasattr(w, "addWidget") and not isinstance(w, QWidget) else self.addWidget)(w, r, c, 1, span); self.i += span

    def addRow(self, a, b=None):
        if b is None:
            return self._cell(a, self.cols)
        if isinstance(a, QCheckBox):
            return self._cell(ToggleVal(a, b))
        wide = isinstance(b, QPlainTextEdit) or bool(b.property("wide"))
        self._cell(field(a, b) if a else b, self.cols if wide else 1)


def section(title, icon, hint=""):
    """بطاقة قسم: عنوان بأيقونة على اليمين وجسم FormGrid."""
    f = QFrame(); f.setObjectName("card")
    v = QVBoxLayout(f); v.setContentsMargins(16, 12, 16, 14); v.setSpacing(10)
    h = QHBoxLayout(); h.setSpacing(8)
    ic = QLabel(); ic.setPixmap(theme.lux(icon, 28).pixmap(28, 28)); ic.setFixedSize(28, 28); h.addWidget(ic)
    t = QLabel(_T(title)); t.setObjectName("ctitle"); h.addWidget(t)
    if hint:
        hl = QLabel(_T(hint)); hl.setObjectName("chint"); h.addWidget(hl)
    h.addStretch(); v.addLayout(h)
    form = FormGrid(); v.addLayout(form)
    f.form, f.box = form, v
    return f


class Page(QWidget):
    """صفحة تبويب بعمودين من البطاقات (col 0 = اليمين، 1 = اليسار)."""
    def __init__(self):
        super().__init__(); v = QVBoxLayout(self); v.setContentsMargins(4, 4, 8, 8); v.setSpacing(12)
        self.top = QVBoxLayout(); self.top.setSpacing(12); v.addLayout(self.top)        # 100.32.0: بطاقة بعرض الصفحة كاملة
        h = QHBoxLayout(); h.setSpacing(14); v.addLayout(h, 1)
        self.cols = (QVBoxLayout(), QVBoxLayout()); self.n = 0
        for c in self.cols:
            c.setSpacing(12); c.addStretch(); h.addLayout(c, 1)

    def add_full(self, card):
        self.top.addWidget(card); return card

    def add(self, card, col=None):
        c = self.cols[(self.n if col is None else col) % 2]; c.insertWidget(c.count() - 1, card); self.n += 1; return card

def header(title, sub, ic="emp"):
    f = QFrame(); f.setObjectName("emphdr"); h = QHBoxLayout(f); h.setContentsMargins(20, 12, 20, 12); h.setSpacing(12)
    badge = QLabel(); badge.setPixmap(theme.lux(ic, 38).pixmap(38, 38)); h.addWidget(badge)
    tl = QVBoxLayout(); tl.setSpacing(0)
    t = QLabel(_T(title)); t.setObjectName("hdrtitle"); tl.addWidget(t)
    s = QLabel(sub); s.setObjectName("hdrsub"); tl.addWidget(s); h.addLayout(tl); h.addStretch()
    b = QLabel("🔒 " + _T("البيانات الحساسة مشفّرة داخل قاعدة البيانات")); b.setObjectName("hdrbadge"); h.addWidget(b)
    f.title_lbl, f.sub_lbl = t, s
    return f
