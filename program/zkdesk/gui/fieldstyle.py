# -*- coding: utf-8 -*-
"""100.54.0: تصميم موحّد للقوائم المنسدلة وحقول التاريخ والأرقام بكل البرنامج (التصميم الأبيض البسيط).

حقل أبيض بحواف مدوّرة وإطار رمادي خفيف يصير أزرق عند المرور والتركيز، وسهم رفيع بدل مربع السهم الرمادي،
وقائمة منسدلة بحواف مدوّرة يتميّز فيها العنصر المختار. الأسهم تُرسم وقت التشغيل (PNG) فلا تعتمد على ملفات خارجية،
والسهم على اليسار بالعربي وعلى اليمين بالإنجليزي."""
import os

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QComboBox, QStyledItemDelegate

_DIR = []

LIGHT = {"bg": "#FFFFFF", "bd": "#CBD5E1", "hover": "#2563EB", "text": "#0F172A", "arrow": "#475569",
         "pop": "#FFFFFF", "popbd": "#E2E8F0", "sel": "#EFF6FF", "selfg": "#1D4ED8", "dis": "#F1F5F9", "disfg": "#94A3B8"}
DARK = {"bg": "#0F1A33", "bd": "#3B4A6B", "hover": "#60A5FA", "text": "#F1F5FF", "arrow": "#CBD5E1",
        "pop": "#14203D", "popbd": "#2C3A5C", "sel": "#1E3A8A", "selfg": "#FFFFFF", "dis": "#1A2440", "disfg": "#64748B"}


def _chevron(path, color, up=False):
    pm = QPixmap(28, 28); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(color), 3.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if up:
        p.drawLine(QPointF(7, 17.5), QPointF(14, 10.5)); p.drawLine(QPointF(14, 10.5), QPointF(21, 17.5))
    else:
        p.drawLine(QPointF(7, 10.5), QPointF(14, 17.5)); p.drawLine(QPointF(14, 17.5), QPointF(21, 10.5))
    p.end(); pm.save(path, "PNG")


def arrows(base_dir):
    """يرسم أسهم الوضعين مرة وحدة بنفس مجلد علامة الصح المؤقت."""
    if not _DIR:
        for name, c in (("light", LIGHT["arrow"]), ("dark", DARK["arrow"]), ("hover", LIGHT["hover"]), ("hoverd", DARK["hover"])):
            _chevron(os.path.join(base_dir, "chev_%s.png" % name), c)
            _chevron(os.path.join(base_dir, "chevup_%s.png" % name), c, up=True)
        _DIR.append(base_dir.replace("\\", "/"))
    return _DIR[0]


def qss(base_dir, dark=False, rtl=True):
    d = arrows(base_dir)
    c = DARK if dark else LIGHT
    mode = "dark" if dark else "light"
    hv = "hoverd" if dark else "hover"
    side = "right"          # Qt يعكس مواضع QSS تلقائياً بالعربي، فـ right هنا = يسار الحقل بالعربي ويمينه بالإنجليزي
    combo = "QComboBox, QDateEdit, QTimeEdit, QDateTimeEdit"
    spin = "QSpinBox, QDoubleSpinBox"
    allf = combo + ", " + spin
    sel = lambda s, sub: ", ".join(x.strip() + sub for x in s.split(","))
    return "\n".join((
        "%s { background: %s; color: %s; border: 1px solid %s; border-radius: 10px; padding: 5px 8px; min-height: 20px; }"
        % (allf, c["bg"], c["text"], c["bd"]),
        "%s { padding-%s: 4px; }" % (combo, side),
        "%s { padding-%s: 4px; }" % (spin, side),
        "%s { border-color: %s; }" % (sel(allf, ":hover"), c["hover"]),
        "%s { border: 2px solid %s; padding: 4px 7px; }" % (sel(allf, ":focus"), c["hover"]),
        "%s { padding-%s: 3px; }" % (sel(combo, ":focus"), side),
        "%s { padding-%s: 3px; }" % (sel(spin, ":focus"), side),
        "%s { background: %s; color: %s; border-color: %s; }" % (sel(allf, ":disabled"), c["dis"], c["disfg"], c["bd"]),
        "%s { subcontrol-origin: padding; subcontrol-position: center %s; width: 22px; border: none; background: transparent; }"
        % (sel(combo, "::drop-down"), side),
        '%s { image: url("%s/chev_%s.png"); width: 13px; height: 13px; }' % (sel(combo, "::down-arrow"), d, mode),
        '%s { image: url("%s/chev_%s.png"); }' % (sel(combo, "::down-arrow:hover"), d, hv),
        "%s { subcontrol-origin: border; width: 18px; border: none; background: transparent; }"
        % (sel(spin, "::up-button") + ", " + sel(spin, "::down-button")),
        "%s { subcontrol-position: top %s; margin-top: 3px; }" % (sel(spin, "::up-button"), side),
        "%s { subcontrol-position: bottom %s; margin-bottom: 3px; }" % (sel(spin, "::down-button"), side),
        '%s { image: url("%s/chevup_%s.png"); width: 11px; height: 11px; }' % (sel(spin, "::up-arrow"), d, mode),
        '%s { image: url("%s/chev_%s.png"); width: 11px; height: 11px; }' % (sel(spin, "::down-arrow"), d, mode),
        '%s { image: url("%s/chevup_%s.png"); }' % (sel(spin, "::up-arrow:hover"), d, hv),
        '%s { image: url("%s/chev_%s.png"); }' % (sel(spin, "::down-arrow:hover"), d, hv),
        "QComboBoxPrivateContainer { background: %s; border: 1px solid %s; border-radius: 0; padding: 0; }" % (c["pop"], c["popbd"]),
        "QComboBox QAbstractItemView { background: %s; color: %s; border: none; padding: 5px; outline: 0; "
        "selection-background-color: %s; selection-color: %s; }" % (c["pop"], c["text"], c["sel"], c["selfg"]),
        "QComboBox QAbstractItemView::item { min-height: 30px; padding: 4px 12px; border-radius: 8px; }",
        "QComboBox QAbstractItemView::item:hover { background: %s; color: %s; }" % (c["sel"], c["selfg"]),
        "QComboBox QAbstractItemView::item:selected { background: %s; color: %s; font-weight: 700; }" % (c["sel"], c["selfg"]),
        "QCalendarWidget QAbstractItemView { selection-background-color: %s; selection-color: #FFFFFF; }" % c["hover"],
        "",
    ))


def on_show(w):
    """القائمة الافتراضية للـ QComboBox ما بتطبّق شكل العنصر (الحشو والحواف)، فنستبدلها بـ QStyledItemDelegate
    مرة وحدة — إلا إذا كانت الصفحة حاطة مفوّضاً خاصاً فيها (صنف بايثون)."""
    if not isinstance(w, QComboBox) or w.property("_aurex_fs"):
        return
    w.setProperty("_aurex_fs", True)
    dl = w.itemDelegate()
    if dl is not None and type(dl).__module__.startswith("PySide6") and not isinstance(dl, QStyledItemDelegate):
        w.setItemDelegate(QStyledItemDelegate(w))


_SEARCH_WORDS = ("بحث", "ابحث", "search", "Search", "Find", "find")


def search_icon(w):
    """101.0.0: كل مربع بحث بالبرنامج بياخد أيقونة عدسة بأوله، حتى لو الصفحة ما حطتها."""
    from PySide6.QtWidgets import QLineEdit
    if not isinstance(w, QLineEdit) or w.property("_aurex_si") or w.isReadOnly():
        return
    ph = (w.placeholderText() or "").strip()
    if not ph or not any(ph.startswith(x) or (" " + x) in ph[:14] for x in _SEARCH_WORDS):
        return
    w.setProperty("_aurex_si", True)
    if any(a.objectName() == "aurexSearch" for a in w.actions()) or w.actions():
        return
    try:
        from .design2 import pix, _qicon
        a = w.addAction(_qicon(pix("search", 18, "#64748B", 2.0)), QLineEdit.LeadingPosition)
        a.setObjectName("aurexSearch")
    except Exception:
        pass


HELP = {   # 101.0.0: شرح سطر واحد للحقول اللي بتلخبط، بيطلع لما تمرّ على اسم الحقل (والمؤشر بيصير علامة استفهام)
    "سماح التأخير (دقيقة)": "عدد الدقائق المسموح بها بعد بداية الدوام قبل احتساب التأخير. مثال: 10 تعني أن الدخول حتى 8:10 لا يُحتسب تأخيراً.",
    "سماح الخروج المبكر (دقيقة)": "عدد الدقائق المسموح بها قبل نهاية الدوام قبل احتساب خروج مبكر.",
    "سعر ساعة الإضافي (0 = الأجر × معامل الوردية)": "اتركه 0 ليُحسب الإضافي من أجر الساعة مضروباً بمعامل الوردية، أو اكتب سعراً ثابتاً للساعة.",
    "سعر ساعة الإضافي": "معامل يُضرب به أجر الساعة لحساب العمل الإضافي في الأيام العادية والعطل.",
    "حد الاعتماد": "أعلى مبلغ يستطيع هذا المستخدم اعتماده. الطلبات الأعلى تحتاج اعتماد مستخدم صلاحيته أعلى.",
    "بصمة يوم الراحة": "البصمة الوحيدة في يوم راحة الموظف لا تُحتسب يوم عمل. أضف بصمة الخروج الناقصة إذا كان الموظف قد عمل فعلاً.",
    "فترة السحب": "كل كم دقيقة يسحب البرنامج البصمات من الأجهزة تلقائياً.",
    "الاستراحة (دقيقة)": "دقائق الاستراحة التي تُخصم من ساعات العمل اليومية.",
}


def field_help(w):
    from PySide6.QtWidgets import QLabel
    from PySide6.QtCore import Qt
    if not isinstance(w, QLabel) or w.property("_aurex_help"):
        return
    txt = (w.text() or "").strip().rstrip(":").strip()
    h = HELP.get(txt)
    if not h:
        return
    w.setProperty("_aurex_help", True)
    try:
        from ..i18n import T
        h = T(h)
    except Exception:
        pass
    w.setToolTip(h); w.setCursor(Qt.WhatsThisCursor)
    b = w.buddy()
    if b is not None and not b.toolTip():
        b.setToolTip(h)
