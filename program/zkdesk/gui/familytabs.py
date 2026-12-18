"""100.53.0 — صفحات متقاربة صارت صفحة وحدة بتبويبات فوقها (مثلاً «السجلات»: سجل التدقيق | سجل التعديلات).
القائمة بتعرض أول صفحة بالعائلة بس، والتبويبات بتنقّل بين صفحاتها وانت بنفس المكان من القائمة."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QPushButton

from ..i18n import T

QSS = ("QFrame#famtabs{background:transparent}"
       "QPushButton#famtab{border:1.5px solid #D9DEEA;border-radius:16px;padding:7px 18px;font-weight:800;font-size:14px;"
       "background:#FFFFFF;color:#1E293B}"
       "QPushButton#famtab:hover{border-color:#C99A2E}"
       "QPushButton#famtab:checked{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #1D2D6B,stop:1 #0E1838);"
       "color:#F3D98B;border-color:#0E1838}")


def attach(win, page, key, members):
    """يضيف شريط التبويبات للصفحة مرة وحدة، ويحدّث التبويب المختار كل ما تنفتح."""
    from .app import SECTIONS
    bar = getattr(page, "_famtabs", None)
    if bar is None:
        bar = QFrame(); bar.setObjectName("famtabs"); bar.setProperty("royal_fixed", True); bar.setStyleSheet(QSS)
        h = QHBoxLayout(bar); h.setContentsMargins(2, 0, 2, 2); h.setSpacing(8)
        grp = QButtonGroup(bar); grp.setExclusive(True); bar.btns = {}
        for k in members:
            if k not in SECTIONS or (k != key and hasattr(win, "can_sec") and not win.can_sec(k)):
                continue
            b = QPushButton(T(SECTIONS[k][0])); b.setObjectName("famtab"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.setProperty("sec_key", k); b.setMinimumHeight(36)
            b.clicked.connect(lambda _=False, kk=k: kk != getattr(win, "cur", "") and win.open(kk))
            grp.addButton(b); h.addWidget(b); bar.btns[k] = b
        h.addStretch()
        lay = page.layout()
        head = getattr(page, "_head", None)
        idx = 0
        if lay is not None and head is not None and not head.isHidden():
            idx = lay.indexOf(head) + 1
        if lay is not None:
            lay.insertWidget(idx, bar)
        page._famtabs = bar
        if len(bar.btns) < 2:                                   # صلاحية صفحة وحدة بس: بلا تبويبات
            bar.hide()
    for k, b in bar.btns.items():
        b.setChecked(k == key)
    return bar
