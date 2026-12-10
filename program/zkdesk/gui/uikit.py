"""مكوّنات مشتركة لتصاميم 10.11.0: لوحات زجاجية، شارات حالة، أشرطة نسبة داخل الجداول، وصورة أولى حرف بدائرة ملوّنة."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QStyledItemDelegate, QVBoxLayout
from . import fonts

PANEL_QSS = ("QFrame#panel{background:#FFFFFF;border:1px solid #E6ECFA;border-radius:20px}"
             "QFrame#panel QLabel{background:transparent}")
AVATAR = ("#10B981", "#2563EB", "#7C3AED", "#F59E0B", "#0891B2", "#22C55E", "#E11D48", "#6366F1")


def panel(title="", sub="", margins=(16, 14, 16, 14)):
    """إطار أبيض بحواف دائرية (كل بطاقات التصميم). يرجع الإطار وعليه .body (QVBoxLayout) و.head (QHBoxLayout)."""
    f = QFrame(); f.setObjectName("panel"); f.setStyleSheet(PANEL_QSS)
    v = QVBoxLayout(f); v.setContentsMargins(*margins); v.setSpacing(8); f.body = v
    f.head = QHBoxLayout(); f.head.setSpacing(8)
    if title:
        t = QLabel(title); t.setStyleSheet("font-size:15px;font-weight:900;color:#0B1B3F"); f.head.addWidget(t); f.title = t
    f.head.addStretch()
    if sub:
        s = QLabel(sub); s.setStyleSheet("font-size:11px;color:#64748B"); f.head.addWidget(s); f.sub = s
    if title or sub:
        v.addLayout(f.head)
    return f


def avatar(text, i=0, size=30):
    """دائرة ملوّنة بأول حرف من الاسم (قائمة الموظفين بالتصاميم)."""
    pm = QPixmap(size * 2, size * 2); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen); p.setBrush(QColor(AVATAR[i % len(AVATAR)]))
    p.drawEllipse(QRectF(0, 0, size * 2, size * 2)); p.setPen(QColor("#FFFFFF")); f = QFont(fonts.family(), int(size * 0.8)); f.setBold(True); p.setFont(f)
    p.drawText(QRectF(0, 0, size * 2, size * 2), Qt.AlignCenter, (str(text).strip() or "؟")[0]); p.end()
    return QIcon(pm)


class BarDelegate(QStyledItemDelegate):
    """يرسم القيمة (0-100) كشريط نسبة ملوّن + الرقم، داخل خانة الجدول (عمود «الالتزام»)."""
    def paint(self, p, opt, idx):
        try:
            v = float(str(idx.data() or "0").rstrip("%"))
        except ValueError:
            return super().paint(p, opt, idx)
        p.save(); p.setRenderHint(QPainter.Antialiasing); r = opt.rect.adjusted(8, 0, -8, 0)
        col = QColor("#10B981" if v >= 90 else "#F59E0B" if v >= 75 else "#EF4444")
        txt_w = 44; bar = QRectF(r.left(), r.center().y() - 3.5, r.width() - txt_w, 7)
        p.setPen(Qt.NoPen); p.setBrush(QColor("#E5E7EB")); p.drawRoundedRect(bar, 3.5, 3.5)
        p.setBrush(col); p.drawRoundedRect(QRectF(bar.right() - bar.width() * v / 100, bar.top(), bar.width() * v / 100, 7), 3.5, 3.5)
        p.setPen(QColor("#0B1B3F")); f = QFont(opt.font); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(r.right() - txt_w + 4, r.top(), txt_w - 4, r.height()), Qt.AlignVCenter | Qt.AlignRight | Qt.AlignAbsolute, "%d%%" % round(v))
        p.restore()


def seg_row(items, current, fn, parent=None):
    """صف أزرار مقطعية (شكل «نوع التقرير» بالتصميم). items: [(مفتاح، نص)]. يرجع (التخطيط، {مفتاح: زر})."""
    from PySide6.QtWidgets import QButtonGroup, QPushButton
    h = QHBoxLayout(); h.setSpacing(6); g = QButtonGroup(parent); out = {}
    for k, t in items:
        b = QPushButton(t); b.setObjectName("seg"); b.setCheckable(True); b.setChecked(k == current); b.setMinimumHeight(36); b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False, key=k: fn(key)); g.addButton(b); h.addWidget(b); out[k] = b
    h._group = g
    return h, out
