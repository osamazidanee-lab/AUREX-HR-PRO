"""صفحة الموظفين — تصميم 10.8.0.

طلب المستخدم: "تصميم جديد ورائق لواجهة الموظفين، كل شيء واضح ومفصل، وأي حد أحذفه من هان ينحذف من كل
شيء في البرنامج". التصميم: لافتة علوية بإحصائيات قابلة للضغط، بطاقة أدوات (بحث كبير + قسم + حالة +
أزرار مجمّعة)، جدول أنظف بصفوف أعلى، ولوحة تفاصيل جانبية تعرض كل ما يخص الموظف المحدَّد (العمل،
التواصل، البصمة، الراتب) أو ملخص المحدَّدين عند تحديد أكثر من موظف. الحذف صار نهائياً من كل البرنامج
(repo.delete_employee) مع نافذة تأكيد تعرض بالضبط ما سيُحذف، وخيار حذفهم من أجهزة البصمة أيضاً.
"""
import base64
from datetime import date

from PySide6.QtCore import QEvent, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QStyledItemDelegate, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QListWidget, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)
from PySide6.QtCore import QTimer

from .. import export, fieldperms, zkdevice
from ..i18n import T
from . import theme
from . import pages as P
from .pages import EMP_XLSX_FIELDS, EmployeeCardDialog, EmployeeDialog, Page, avatar_icon, dialog_header, export_table, export_xlsx, fill, make_table, run_bg, say

BLUE, GREEN, RED, VIOLET, AMBER, CYAN = "#2563EB", "#16A34A", "#DC2626", "#7C3AED", "#D97706", "#0891B2"


def _rgba(color, a):
    c = QColor(color)
    return "rgba(%d,%d,%d,%d)" % (c.red(), c.green(), c.blue(), a)


def avatar_pixmap(e, color, size):
    """صورة الموظف الشخصية بدائرة إن وُجدت، وإلا دائرة بلون جهاز بصمته وأول حرف من اسمه."""
    pm = QPixmap(size * 2, size * 2); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    r = QRectF(3, 3, size * 2 - 6, size * 2 - 6)
    photo = QPixmap()
    try:
        if e.get("photo_b64"):
            photo.loadFromData(base64.b64decode(e["photo_b64"]))
    except Exception:
        photo = QPixmap()
    if not photo.isNull():
        path = QPainterPath(); path.addEllipse(r); p.setClipPath(path)
        p.drawPixmap(r.toRect(), photo.scaled(r.size().toSize(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
        p.setClipping(False)
    else:
        p.setPen(Qt.NoPen); p.setBrush(QColor(color)); p.drawEllipse(r)
        f = QFont(); f.setBold(True); f.setPixelSize(int(size * .9)); p.setFont(f); p.setPen(QColor("#FFFFFF"))
        p.drawText(r, Qt.AlignCenter, (e.get("name") or "؟").strip()[:1])
    p.setPen(QPen(QColor("#FFFFFF"), 5)); p.setBrush(Qt.NoBrush); p.drawEllipse(r)
    p.end(); pm.setDevicePixelRatio(2)
    return pm


def pill(text, color, solid=False):
    lbl = QLabel(T(text)); lbl.setAlignment(Qt.AlignCenter); lbl.setFixedHeight(24)
    if solid:
        lbl.setStyleSheet("QLabel{background:%s;color:#FFFFFF;border:none;border-radius:12px;padding:0 12px;font-size:12px;font-weight:800}" % color)
    else:
        lbl.setStyleSheet("QLabel{background:%s;color:%s;border:1px solid %s;border-radius:12px;padding:0 12px;font-size:12px;font-weight:800}" % (_rgba(color, 30), color, _rgba(color, 130)))
    return lbl


BTN_QSS = {
    "primary": "QPushButton{background:#2563EB;color:#fff;border:none;border-radius:11px;padding:0 16px;font-weight:800}QPushButton:hover{background:#1D4ED8}"
               "QPushButton:disabled{background:#CBD5E1;color:#F1F5F9}",
    "danger": "QPushButton{background:#FFF1F2;color:#BE123C;border:1px solid #FDA4AF;border-radius:11px;padding:0 14px;font-weight:800}"
              "QPushButton:hover{background:#E11D48;color:#fff;border-color:#E11D48}QPushButton:disabled{background:#F1F5F9;color:#94A3B8;border-color:#E2E8F0}",
    "normal": "QPushButton{background:#FFFFFF;color:#334155;border:1px solid #D5DEF5;border-radius:11px;padding:0 12px;font-weight:700}"
              "QPushButton:hover{background:#EEF4FF;border-color:#93C5FD;color:#1D4ED8}QPushButton:disabled{background:#F1F5F9;color:#94A3B8;border-color:#E2E8F0}",
    "file": "QPushButton{background:#F0FDF4;color:#047857;border:1px solid #A7F3D0;border-radius:11px;padding:0 12px;font-weight:700}"
            "QPushButton:hover{background:#059669;color:#fff;border-color:#059669}QPushButton:disabled{background:#F1F5F9;color:#94A3B8;border-color:#E2E8F0}",
    "hero": "QPushButton{background:rgba(255,255,255,22);color:#FFFFFF;border:1px solid rgba(233,196,106,120);border-radius:11px;padding:0 12px;font-weight:800}"
            "QPushButton:hover{background:rgba(233,196,106,70)}QPushButton:disabled{color:rgba(255,255,255,90);border-color:rgba(255,255,255,40)}"
            "QPushButton::menu-indicator{width:0}",
    "herogold": "QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:11px;padding:0 14px;font-weight:900}"
                "QPushButton:hover{background:#F3D98B}QPushButton:disabled{background:rgba(255,255,255,40);color:rgba(255,255,255,120)}",
}


def tool_btn(text, fn, ic, perm=None, kind="normal", tip="", h=38):
    b = QPushButton(T(text)); b.setIcon(theme.lux(ic, 22)); b.setIconSize(QSize(20, 20)); b.setCursor(Qt.PointingHandCursor); b.setFixedHeight(h)
    b.setProperty("perm", perm); b.clicked.connect(lambda *_: fn()); b.setStyleSheet(BTN_QSS[kind]); b.setToolTip(T(tip or text))
    return b


def vline():
    f = QFrame(); f.setFixedWidth(1); f.setFixedHeight(26); f.setStyleSheet("background:#E2E8F0;border:none"); return f


class _HeroBtns(QWidget):
    """100.39.1: أزرار اللافتة — على شاشة 1366 ما كانت تساع: زر «استيراد» ينقصّ برّا الشاشة وتطلع مسطرة أفقية للصفحة
    وأسماء العدّادات تنقصّ («بصموا…»). لما المكان ما بيكفي الأزرار بتصير أيقونات بس (والاسم بالتلميح)."""
    def __init__(self):
        super().__init__(); self.setStyleSheet("background:transparent")
        self.h = QHBoxLayout(self); self.h.setContentsMargins(0, 0, 0, 0); self.h.setSpacing(10); self.h.addStretch(1); self._compact = 0

    def _btns(self):
        return [b for b in self.findChildren(QPushButton) if b.parentWidget() is self and not b.isHidden()]

    def _full_w(self, b):
        if b.text() and b.property("full_text") is not None and b.text() != b.property("full_text"):
            b.setProperty("full_text", b.text())          # النص تغيّر بعد البناء (ترجمة/«تصدير وطباعة»)
        t = b.property("full_text")
        t = b.text() if t is None else t
        if b.icon().isNull() or not t.strip():
            return b.sizeHint().width()
        if b.text():
            return b.sizeHint().width()
        return b.sizeHint().width() + b.fontMetrics().horizontalAdvance(t) + 12

    def _compact_w(self, b):
        if b.icon().isNull() or not (b.property("full_text") or b.text()).strip():
            return b.sizeHint().width()
        if not b.text():
            return max(46, b.sizeHint().width())
        return max(46, b.sizeHint().width() - b.fontMetrics().horizontalAdvance(b.text()) - 4)

    def _sum(self, fn):
        bs = self._btns()
        return sum(fn(b) for b in bs) + self.h.spacing() * max(0, len(bs) - 1)

    def sizeHint(self):
        return QSize(self._sum(self._full_w), 40)

    def minimumSizeHint(self):
        return QSize(self._sum(self._compact_w), 40)

    def _apply(self, n):
        """أول n أزرار من الآخر (الأقل أهمية) بيصيروا أيقونات؛ «إضافة موظف» آخر واحد بيصغر."""
        bs = [b for b in self._btns() if not b.icon().isNull() and ((b.property("full_text") if b.property("full_text") is not None else b.text()).strip())]
        order = bs[1:][::-1] + bs[:1]
        for k, b in enumerate(order):
            if b.property("full_text") is None:
                b.setProperty("full_text", b.text())
            full = b.property("full_text"); on = k < n
            b.setText("" if on else full); b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            if on:
                b.setMinimumWidth(0); b.setMaximumWidth(16777215); b.setFixedWidth(max(46, b.sizeHint().width()))
                if not b.toolTip():
                    b.setToolTip(full.strip(" ▾"))
            else:
                b.setMinimumWidth(0); b.setMaximumWidth(16777215)
        self._compact = n

    def _fit(self):
        bs = [b for b in self._btns() if not b.icon().isNull() and ((b.property("full_text") if b.property("full_text") is not None else b.text()).strip())]
        order = bs[1:][::-1] + bs[:1]
        need = self._sum(self._full_w); n = 0
        while need > self.width() and n < len(order):
            need -= self._full_w(order[n]) - self._compact_w(order[n]); n += 1
        if n != self._compact:
            self._apply(n)

    def event(self, e):
        if e.type() == QEvent.LayoutRequest:               # زر انضاف/اختفى أو تغيّر نصّه (الترجمة) → حجم جديد وقياس من جديد
            self.updateGeometry(); QTimer.singleShot(0, self._fit)
        return super().event(e)

    def resizeEvent(self, e):
        super().resizeEvent(e); self._fit()


class StatTile(QFrame):
    """رقم + عنوان + أيقونة فوق اللافتة الداكنة؛ الضغط عليه يطبّق فلتر الحالة المرتبط (إن وُجد)."""
    def __init__(self, cap, ic, color, on_click=None):
        super().__init__(); self.setObjectName("empstat"); self.on_click = on_click
        # 100.33.0: مثل التصميم — رقم كبير ملوّن وتحته العنوان، مفصولين بخط رفيع (بدون صناديق)
        self.setStyleSheet("QFrame#empstat{background:transparent;border:none;border-right:1px solid rgba(255,255,255,40);border-radius:0}"
                           "QFrame#empstat:hover{background:rgba(255,255,255,20);border-radius:12px}")
        v = QVBoxLayout(self); v.setContentsMargins(14, 4, 14, 4); v.setSpacing(0)
        self.big = QLabel("0"); self.big.setAlignment(Qt.AlignCenter)
        self.big.setStyleSheet("color:%s;font-size:24px;font-weight:900;background:transparent;border:none" % color); v.addWidget(self.big)
        from .homecards import ElideLabel
        c = ElideLabel(T(cap)); c.setAlignment(Qt.AlignCenter)
        f = QFont(c.font()); f.setPixelSize(12); f.setBold(True)           # 100.39.1: العنوان كامل دايماً («بصموا اليوم» كان يطلع «بصموا…»)
        self.setMinimumWidth(max(78, QFontMetrics(f).horizontalAdvance(T(cap)) + 32))
        c.setStyleSheet("color:rgba(255,255,255,200);font-size:11.5px;font-weight:700;background:transparent;border:none"); v.addWidget(c)
        if on_click:
            self.setCursor(Qt.PointingHandCursor); self.setToolTip(T("اضغط للتصفية"))

    def mousePressEvent(self, e):
        if self.on_click:
            self.on_click()


class EmpDetail(QFrame):
    """لوحة التفاصيل الجانبية: موظف واحد بكل بياناته، أو ملخص عند تحديد أكثر من موظف."""
    def __init__(self, page):
        super().__init__(); self.page = page; self.setObjectName("empdetail"); self.setFixedWidth(350)
        self.setStyleSheet("QFrame#empdetail{background:#FFFFFF;border:1px solid #DBE4F5;border-radius:18px}")
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setStyleSheet("QScrollArea{background:transparent;border:none}")
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.host = QWidget(); self.host.setObjectName("empdetailhost"); self.host.setStyleSheet("QWidget#empdetailhost{background:transparent}")
        self.v = QVBoxLayout(self.host); self.v.setContentsMargins(16, 16, 16, 16); self.v.setSpacing(10)
        sc.setWidget(self.host); outer.addWidget(sc)

    def _clear(self):
        def wipe(lay):
            while lay.count():
                it = lay.takeAt(0)
                w = it.widget()
                if w:
                    w.hide(); w.setParent(None); w.deleteLater()
                elif it.layout():
                    wipe(it.layout())
        wipe(self.v)

    def _btn_row(self, *btns):
        h = QHBoxLayout(); h.setSpacing(6)
        for b in btns:
            h.addWidget(b, 1)
        self.v.addLayout(h)

    def show_none(self):
        self._clear(); self.v.addStretch()
        il = QLabel(); il.setAlignment(Qt.AlignCenter); il.setPixmap(theme.lux("emp", 64).pixmap(64, 64)); self.v.addWidget(il)
        t = QLabel(T("اختر موظفاً من القائمة")); t.setAlignment(Qt.AlignCenter); t.setStyleSheet("color:#1E293B;font-size:15px;font-weight:800"); self.v.addWidget(t)
        s = QLabel(T("تظهر هنا كل تفاصيله: العمل، التواصل، البصمة والراتب.\nحدّد أكثر من موظف (Ctrl / Shift) لحذفهم معاً."))
        s.setAlignment(Qt.AlignCenter); s.setWordWrap(True); s.setStyleSheet("color:#64748B;font-size:12px"); self.v.addWidget(s)
        self.v.addStretch()

    def show_many(self, emps):
        self._clear(); pg = self.page
        top = QLabel(T("تم تحديد %d موظفين") % len(emps)); top.setStyleSheet("color:#1E293B;font-size:17px;font-weight:900"); self.v.addWidget(top)
        sub = QLabel(T("الإجراءات أدناه تُطبَّق على كل المحدَّدين")); sub.setStyleSheet("color:#64748B;font-size:12px"); self.v.addWidget(sub)
        box = QFrame(); box.setObjectName("manybox"); box.setStyleSheet("QFrame#manybox{background:#F8FAFF;border:1px solid #E2E8F0;border-radius:12px}")
        bv = QVBoxLayout(box); bv.setContentsMargins(10, 8, 10, 8); bv.setSpacing(4)
        for e in emps[:14]:
            r = QHBoxLayout(); r.setSpacing(8)
            av = QLabel(); av.setPixmap(avatar_pixmap(e, pg._color_of(e), 16)); r.addWidget(av)
            n = QLabel("%s" % e["name"]); n.setStyleSheet("color:#1E293B;font-weight:700"); r.addWidget(n, 1)
            c = QLabel(T("رقم %s") % e["code"]); c.setStyleSheet("color:#64748B"); r.addWidget(c)
            bv.addLayout(r)
        if len(emps) > 14:
            more = QLabel(T("و %d آخرين…") % (len(emps) - 14)); more.setStyleSheet("color:#64748B;font-weight:700"); bv.addWidget(more)
        self.v.addWidget(box)
        self.v.addWidget(tool_btn("حذف المحدَّدين نهائياً (%d)" % len(emps), pg.on_del, "trash", "employees.delete", "danger", h=42))
        self.v.addWidget(tool_btn("تعطيل / تفعيل المحدَّدين", pg.on_toggle, "power", "employees.edit", "normal", h=38))
        self.v.addWidget(tool_btn("إلغاء التحديد", pg.t.clearSelection, "ban", None, "normal", h=38))
        self.v.addStretch(); pg.apply_perms()

    def _section(self, title, ic, rows):
        rows = [(k, v) for k, v in rows if v not in (None, "")]
        if not rows:
            return
        hd = QHBoxLayout(); hd.setSpacing(8)
        il = QLabel(); il.setPixmap(theme.lux(ic, 22).pixmap(22, 22)); hd.addWidget(il)
        t = QLabel(T(title)); t.setStyleSheet("color:#1E3A8A;font-size:13px;font-weight:900"); hd.addWidget(t, 1)
        self.v.addSpacing(4); self.v.addLayout(hd)
        box = QFrame(); box.setObjectName("secbox"); box.setStyleSheet("QFrame#secbox{background:#F8FAFF;border:1px solid #E8EEF8;border-radius:12px}")
        g = QGridLayout(box); g.setContentsMargins(12, 8, 12, 8); g.setHorizontalSpacing(10); g.setVerticalSpacing(6)
        for i, (k, val) in enumerate(rows):
            kl = QLabel(T(k)); kl.setStyleSheet("color:#64748B;font-size:12px"); g.addWidget(kl, i, 0, Qt.AlignRight | Qt.AlignTop)
            vl = QLabel(T(str(val)) if isinstance(val, str) else str(val)); vl.setWordWrap(True); vl.setTextInteractionFlags(Qt.TextSelectableByMouse); vl.setAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
            vl.setStyleSheet("color:#0F172A;font-size:12px;font-weight:800"); g.addWidget(vl, i, 1)
        g.setColumnStretch(1, 1)
        self.v.addWidget(box)

    def show_one(self, e, info):
        self._clear(); pg = self.page; color = pg._color_of(e)
        hero = QFrame(); hero.setObjectName("dethero")
        hero.setStyleSheet("QFrame#dethero{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 %s,stop:1 %s);border-radius:16px}" % (_rgba(color, 40), _rgba("#7C3AED", 26)))
        hv = QVBoxLayout(hero); hv.setContentsMargins(12, 14, 12, 12); hv.setSpacing(6)
        av = QLabel(); av.setAlignment(Qt.AlignCenter); av.setPixmap(avatar_pixmap(e, color if e["active"] else "#94A3B8", 42)); hv.addWidget(av)
        nm = QLabel(e["name"]); nm.setAlignment(Qt.AlignCenter); nm.setWordWrap(True); nm.setStyleSheet("color:#0F172A;font-size:18px;font-weight:900;background:transparent"); hv.addWidget(nm)
        role = " · ".join(x for x in (e.get("job_title") or "", pg._dn.get(e.get("dept_id"), "")) if x)
        if role:
            rl = QLabel(role); rl.setAlignment(Qt.AlignCenter); rl.setStyleSheet("color:#475569;font-size:12px;font-weight:700;background:transparent"); hv.addWidget(rl)
        pr = QHBoxLayout(); pr.setSpacing(6); pr.addStretch()
        pr.addWidget(pill("رقم %s" % e["code"], BLUE))
        pr.addWidget(pill("نشط" if e["active"] else "معطّل", GREEN if e["active"] else RED, solid=True))
        if info.get("device"):
            pr.addWidget(pill(info["device"], color))
        pr.addStretch(); hv.addLayout(pr)
        self.v.addWidget(hero)
        self._btn_row(tool_btn("تعديل", pg.on_edit, "edit", "employees.edit", "primary"), tool_btn("البطاقة", pg.on_card, "print", None, "normal"),
                      tool_btn("حذف", pg.on_del, "trash", "employees.delete", "danger"))
        lv = fieldperms.for_page(pg)                       # 100.41.0: كل حقل حسب درجته (مخفي ما بينكتب سطره أصلاً)
        fv = lambda f, x: fieldperms.show(lv, f, x)
        stype = e.get("salary_type")
        sal = ("%.2f / ساعة" % (e.get("hourly_rate") or 0)) if stype == "hourly" else ("%.2f / شهر" % (e.get("base_salary") or 0))
        self._section("العمل", "dept", [("القسم", pg._dn.get(e.get("dept_id"), "")), ("المسمى الوظيفي", e.get("job_title")), ("الوردية", pg._sn.get(e.get("shift_id"), "")),
                                         ("تاريخ التعيين", e.get("hire_date")), ("مكان العمل", e.get("work_location")), ("المدير المباشر", e.get("manager_name"))])
        contact = (("الاسم بالإنجليزي", e.get("name_en"), None), ("الهاتف", e.get("phone"), "phone"), ("واتساب", e.get("whatsapp"), "phone"),
                   ("البريد الإلكتروني", e.get("email"), "email"), ("رقم الهوية", e.get("national_id"), "national_id"), ("العنوان", e.get("address"), "address"))
        self._section("التواصل والهوية", "phone", [(k, fv(f, x) if f else x) for k, x, f in contact if not f or fieldperms.visible(lv, f)])
        self._section("البصمة والحضور", "finger", [("رقم البصمة", str(e.get("device_uid") or "") or "—"), ("طريقة التحقق", info.get("method") or "—"),
                                                    ("الجهاز الرئيسي", info.get("device") or "بلا بصمة"), ("رقم البطاقة", e.get("card_no")),
                                                    ("آخر بصمة", info.get("last") or "لا توجد بصمات"), ("على جهاز", info.get("last_dev")),
                                                    ("بصمات آخر 30 يوماً", str(info.get("n30", 0)))])
        money = [x for x in (("نوع الراتب", "بالساعة" if stype == "hourly" else "شهري", "base_salary"), ("الأجر", fv("base_salary", sal), "base_salary"),
                             ("البدلات", fv("allowances", ("%.2f" % e["allowances"]) if e.get("allowances") else ""), "allowances")) if fieldperms.visible(lv, x[2])]
        if money:
            self._section("الراتب", "money", [x[:2] for x in money])
        if e.get("notes"):
            self._section("ملاحظات", "list", [("", e["notes"])])
        self.v.addStretch(); pg.apply_perms()


class DeleteEmployeesDialog(QDialog):
    """تأكيد الحذف النهائي: من سيُحذف، ماذا سيُحذف معهم من كل البرنامج، وخيار حذفهم من أجهزة البصمة."""
    def __init__(self, parent, emps, footprint, n_devices):
        super().__init__(parent); self.setWindowTitle(T("حذف نهائي")); self.setMinimumWidth(520); self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 14); v.setSpacing(10)
        v.addWidget(dialog_header("حذف نهائي من كل البرنامج", "trash", "#FB7185", "#E11D48",
                                  "%d موظف" % len(emps) if len(emps) > 1 else emps[0]["name"]))
        body = QVBoxLayout(); body.setContentsMargins(18, 0, 18, 0); body.setSpacing(10); v.addLayout(body)
        lbl = QLabel(T("سيُحذف هؤلاء الموظفون نهائياً:") if len(emps) > 1 else T("سيُحذف هذا الموظف نهائياً:")); lbl.setStyleSheet("font-weight:800;color:#1E293B"); body.addWidget(lbl)
        lst = QListWidget(); lst.setMaximumHeight(min(150, 30 + 26 * len(emps))); lst.setStyleSheet("QListWidget{border:1px solid #E2E8F0;border-radius:10px;background:#F8FAFF}")
        for e in emps:
            lst.addItem("%s   (رقم %s)" % (e["name"], e["code"]))
        body.addWidget(lst)
        what = "، ".join("%d %s" % (n, T(lab)) for lab, n in footprint) if footprint else T("لا توجد سجلات مرتبطة")
        box = QLabel("<b>%s</b><br>%s<br><br>%s" % (T("سيُحذف معهم من كل البرنامج:"), what,
                     T("ويختفون من: الحضور والتقارير، الرواتب، الإجازات والسلف، الموارد البشرية، طلبات الجوال، ربط الجوال وتيليجرام، التعاميم والمجموعات. "
                       "ولن يُعاد سحبهم من أجهزة البصمة تلقائياً.")))
        box.setWordWrap(True); box.setTextFormat(Qt.RichText)
        box.setStyleSheet("background:#FFF1F2;border:1px solid #FECDD3;border-radius:12px;padding:10px;color:#881337")
        body.addWidget(box)
        self.devices = QCheckBox(T("احذفهم أيضاً من أجهزة البصمة (%d جهاز) مع بصماتهم المسجّلة عليها") % n_devices)
        self.devices.setChecked(n_devices > 0); self.devices.setVisible(n_devices > 0); body.addWidget(self.devices)
        hint = QLabel(T("لإرجاع موظف محذوف لاحقاً: أضفه يدوياً بنفس رقمه ثم أرسله للجهاز.")); hint.setStyleSheet("color:#64748B;font-size:11px"); body.addWidget(hint)
        self.sure = QCheckBox(T("أفهم أن الحذف نهائي ولا يمكن التراجع عنه")); self.sure.setStyleSheet("font-weight:800;color:#BE123C"); body.addWidget(self.sure)
        row = QHBoxLayout(); row.addStretch()
        cancel = QPushButton(T("إلغاء")); cancel.setFixedHeight(38); cancel.setStyleSheet(BTN_QSS["normal"]); cancel.clicked.connect(self.reject)
        self.go = QPushButton(T("حذف نهائي")); self.go.setIcon(theme.lux("trash", 20)); self.go.setFixedHeight(38); self.go.setEnabled(False)
        self.go.setStyleSheet("QPushButton{background:#E11D48;color:#fff;border:none;border-radius:11px;padding:0 18px;font-weight:900}"
                              "QPushButton:hover{background:#BE123C}QPushButton:disabled{background:#FECDD3;color:#FFF1F2}")
        self.go.clicked.connect(self.accept); self.sure.toggled.connect(self.go.setEnabled)
        row.addWidget(cancel); row.addWidget(self.go); body.addLayout(row)


def fp_on_devices(repo):
    """100.33.0: {رقم الموظف: أكبر عدد أصابع على أي جهاز} من آخر سحب/قراءة لكل جهاز (devmeth_<id>)؛ «_known» إذا في قراءة."""
    import json
    out = {}
    for d in repo.devices():
        try:
            c = json.loads(repo.setting("devmeth_%s" % d["id"], "") or "{}")
        except (ValueError, TypeError):
            continue
        for code, u in (c.get("users") or {}).items():
            out["_known"] = True
            out[str(code)] = max(out.get(str(code), 0), int((u or {}).get("fingers") or 0))
    return out


class NameCell(QStyledItemDelegate):
    """100.39.0: خلية الاسم — الصورة، الاسم الكامل بخط عريض، وتحته القسم والمسمّى. العمود يأخذ عرضه براحته فلا يُقصّ الاسم."""
    SUB = Qt.UserRole + 7

    def paint(self, p, opt, idx):
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem
        o = QStyleOptionViewItem(opt); self.initStyleOption(o, idx); name, icon = o.text, idx.data(Qt.DecorationRole)
        o.text = ""; o.icon = QIcon(); (opt.widget.style() if opt.widget else QApplication.style()).drawControl(QStyle.CE_ItemViewItem, o, p, opt.widget)
        r = opt.rect; rtl = opt.direction == Qt.RightToLeft; av = 34
        ir = QRect(r.right() - 8 - av if rtl else r.left() + 8, r.top() + (r.height() - av) // 2, av, av)
        if isinstance(icon, QIcon) and not icon.isNull():
            icon.paint(p, ir)
        tr = r.adjusted(8, 0, -(av + 18), 0) if rtl else r.adjusted(av + 18, 0, -8, 0)
        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignAbsolute
        sub = idx.data(self.SUB) or ""; p.save()
        f = QFont(opt.font); f.setBold(True); f.setPixelSize(15); p.setFont(f)
        fg = idx.data(Qt.ForegroundRole); p.setPen(fg.color() if fg is not None else QColor(theme.ink("#141B3A")))
        fm = p.fontMetrics(); h1 = r.height() if not sub else int(r.height() * .58)
        p.drawText(QRect(tr.left(), r.top() + (0 if not sub else 1), tr.width(), h1), al | Qt.AlignVCenter, fm.elidedText(name, Qt.ElideRight, tr.width()))
        if sub:
            f2 = QFont(opt.font); f2.setPixelSize(11); p.setFont(f2); p.setPen(QColor(theme.ink("#8A8FA3")))
            p.drawText(QRect(tr.left(), r.top() + h1 - 3, tr.width(), r.height() - h1), al | Qt.AlignVCenter, p.fontMetrics().elidedText(sub, Qt.ElideRight, tr.width()))
        p.restore()


class FaintActions(QStyledItemDelegate):
    """🪪 ✎ 🗑 باهتة بعمود «إجراءات» بآخر كل سطر (وبتوضح وبتنضغط لما يمرّ الماوس — RowActions). 100.39.0: كانت جنب الاسم وتاكل من عرضه."""
    COLS = (("#EFF6FF", "#BFDBFE", "#1D4ED8", "card"), ("#FFFBEB", "#FDE68A", "#B45309", "edit"), ("#FEF2F2", "#FECACA", "#DC2626", "trash"),
            ("#FFF6DB", "#E9C46A", "#8A6A12", "report"))         # 100.39.1: تصدير ملف الموظف الكامل

    def __init__(self, page):
        super().__init__(page.t); self.page = page

    def _keys(self):
        pg = self.page; ks = [0]
        if pg.can("export"):
            ks.append(3)
        if pg.can("employees.edit") and pg.can_act("edit"):
            ks.append(1)
        if pg.can("employees.delete") and pg.can_act("delete"):
            ks.append(2)
        return ks

    def paint(self, p, opt, idx):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QPen
        super().paint(p, opt, idx)
        cols = [self.COLS[k] for k in self._keys()]; rtl = opt.direction == Qt.RightToLeft; r = opt.rect
        p.save(); p.setRenderHint(p.RenderHint.Antialiasing); p.setOpacity(.45)
        x = r.left() + (r.width() - (len(cols) * 32 - 6)) / 2; y = r.top() + (r.height() - 26) // 2
        for k, (bg, bd, fg, ch) in enumerate(cols[::-1] if rtl else cols):            # نفس ترتيب أزرار الماوس
            box = QRectF(x + k * 32, y, 26, 26)
            p.setPen(QPen(QColor(bd), 1)); p.setBrush(QColor(bg)); p.drawRoundedRect(box, 7, 7)
            from .design2 import pix as _pix; p.drawPixmap(box.adjusted(5, 5, -5, -5).toRect(), _pix(ch, 16, fg))
        p.restore()


class RowActions(QFrame):
    """أيقونات السطر اللي تحت الماوس بعمود «إجراءات» — 🪪 بطاقة · ✎ تعديل · 🗑 حذف."""
    QSS = ("QFrame#rowact{background:transparent;border:none}"
           "QPushButton{border-radius:8px;font-size:14px;font-weight:900;padding:0}"
           "QPushButton#ra_card{background:#EFF6FF;border:1px solid #BFDBFE;color:#1D4ED8}"
           "QPushButton#ra_edit{background:#FFFBEB;border:1px solid #FDE68A;color:#B45309}"
           "QPushButton#ra_del{background:#FEF2F2;border:1px solid #FECACA;color:#DC2626}"
           "QPushButton#ra_exp{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D77A,stop:1 #C99A2E);border:1px solid #B8901F;color:#1A1405}"
           "QPushButton:hover{border-width:2px}QPushButton:disabled{background:#F1F5F9;border-color:#E2E8F0;color:#CBD5E1}")

    def __init__(self, page):
        t = page.t; super().__init__(t.viewport()); self.page, self.t, self.row = page, t, -1
        self.setObjectName("rowact"); self.setProperty("royal_fixed", True); self.setStyleSheet(self.QSS)
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4); self.btns = {}
        for key, ic, tip, fn in (("card", "card", "بطاقة الموظف", page.on_card), ("exp", "report", "تصدير ملف الموظف الكامل: PDF · طباعة · صورة", page.on_export_file),
                                 ("edit", "edit", "تعديل", page.on_edit), ("del", "trash", "حذف", page.on_del)):
            b = QPushButton(); b.setIcon(__import__("PySide6.QtGui", fromlist=["QIcon"]).QIcon(__import__("zkdesk.gui.design2", fromlist=["pix"]).pix(ic, 16, {"card": "#1D4ED8", "report": "#8A6A12", "edit": "#B45309", "trash": "#DC2626"}[ic]))); b.setObjectName("ra_" + key); b.setFixedSize(28, 28); b.setCursor(Qt.PointingHandCursor); b.setToolTip(T(tip))
            b.clicked.connect(lambda _=False, f=fn: self._go(f)); h.addWidget(b); self.btns[key] = b
        self.adjustSize(); self.hide()
        t.setMouseTracking(True); t.viewport().setMouseTracking(True); t.viewport().installEventFilter(self)
        t.verticalScrollBar().valueChanged.connect(lambda *_: self.place(self.row))

    def eventFilter(self, o, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.MouseMove:
            self.place(self.t.rowAt(e.position().toPoint().y()))
        elif e.type() == QEvent.Leave:
            from PySide6.QtGui import QCursor
            if not self.geometry().contains(self.t.viewport().mapFromGlobal(QCursor.pos())):
                self.place(-1)
        return False

    def place(self, row):
        self.row = row
        if row < 0 or row >= self.t.rowCount() or self.t.isRowHidden(row):
            return self.hide()
        r = self.t.visualRect(self.t.model().index(row, self.page.COL_ACT))
        if not r.isValid() or r.height() <= 0:
            return self.hide()
        pg = self.page
        self.btns["edit"].setEnabled(bool(pg.can("employees.edit")) and pg.can_act("edit"))
        self.btns["del"].setEnabled(bool(pg.can("employees.delete")) and pg.can_act("delete"))
        self.btns["exp"].setVisible(bool(pg.can("export")))
        self.btns["edit"].setVisible(self.btns["edit"].isEnabled()); self.btns["del"].setVisible(self.btns["del"].isEnabled()); self.adjustSize()
        self.move(r.left() + (r.width() - self.width()) // 2, r.top() + (r.height() - self.height()) // 2); self.show(); self.raise_()

    def _go(self, fn):
        row = self.row
        if 0 <= row < self.t.rowCount():
            if row not in {i.row() for i in self.t.selectionModel().selectedRows()}:
                self.t.selectRow(row)
            self.t.setCurrentCell(row, 1)
        fn()


class EmployeesPage(Page):
    INIT_LOADS = True          # 100.39.1: البنّاء بيبلّش التحميل بالخلفية — أول فتح ما بيعيده (انظر MainWindow.open)
    # رقم البصمة ظاهر دائماً (طلب سابق: "رقم الموظف واسمه ورقم البصمة يكون موجود بأي مكان").
    # الاسم الإنجليزي انتقل للوحة التفاصيل لتخفيف الجدول.
    HEAD = ["الرقم", "الاسم", "رقم البصمة", "التحقق", "القسم", "المسمى", "الوردية", "الهاتف", "الراتب", "الحالة"]
    COL_SALARY = 8
    COL_ACT = 10                  # عمود «إجراءات» (ليس ضمن التصدير)
    WIDTHS = ((0, 70), (2, 104), (3, 150), (4, 150), (5, 130), (6, 110), (7, 128), (8, 112), (9, 92), (10, 148))

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الموظفون", "إضافة وتعديل وحذف الموظفين: الهاتف والهوية والأجور مشفّرة")
        self._head.hide(); self.v.setSpacing(12)
        self._status = "active"
        self._pal, self._pdev, self._pmeth, self._devs, self._devf = {}, {}, {}, [], None
        self.rows, self._all, self._dn, self._dc, self._sn, self._today = [], [], {}, {}, {}, 0
        self.v.addWidget(self._build_hero())
        self.v.addWidget(self._build_tools())
        body = QHBoxLayout(); body.setSpacing(12)
        tcard = QFrame(); tcard.setObjectName("emptable")
        tcard.setStyleSheet("QFrame#emptable{background:#FFFFFF;border:1px solid #DBE4F5;border-radius:18px}")
        tv = QVBoxLayout(tcard); tv.setContentsMargins(8, 8, 8, 8)
        self.t = make_table(self.HEAD + ["إجراءات"]); self.t.doubleClicked.connect(self.on_card)
        self.t.setProperty("empty_text", "لا يوجد موظفون مطابقون. أضف موظفاً جديداً أو اسحب الموظفين من جهاز البصمة.")
        self.t.horizontalHeaderItem(1).setText(T("الاسم الكامل")); self.t.horizontalHeaderItem(self.COL_ACT).setText(T("إجراءات"))
        self.t.horizontalHeaderItem(1).setTextAlignment(Qt.AlignLeading | Qt.AlignVCenter)
        self.t.setStyleSheet("QTableWidget{border:none;background:transparent;alternate-background-color:#F8FAFF;selection-background-color:#DBEAFE;selection-color:#0F172A}"
                             "QTableWidget::item{border-bottom:1px solid #EEF2F7;padding:2px 4px}")
        self.t.verticalHeader().setDefaultSectionSize(48); self.t.setIconSize(QSize(30, 30)); self.t.setMinimumHeight(360); self.t.setWordWrap(False)
        self.t.itemSelectionChanged.connect(self._on_select)
        tv.addWidget(self.t, 1)
        body.addWidget(tcard, 1)
        self.detail = EmpDetail(self); body.addWidget(self.detail)
        self.detail.hide()                         # 100.32.0: الجدول ياخد الشاشة؛ التفاصيل من «بطاقة الموظف» جنب الاسم
        self.v.addLayout(body, 1)
        self.rowact = RowActions(self)
        self.t.setItemDelegateForColumn(1, NameCell(self.t)); self.t.setItemDelegateForColumn(self.COL_ACT, FaintActions(self))
        self.t.horizontalHeader().setStretchLastSection(False); self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        QShortcut(QKeySequence.Delete, self.t, activated=self.on_del)
        self.detail.show_none()
        self.refresh()

    # ------------------------------------------------------------------ البناء
    def _build_hero(self):
        hero = QFrame(); hero.setObjectName("emphero")
        hero.setStyleSheet("QFrame#emphero{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0F172A,stop:.55 #1E3A8A,stop:1 #B45309);border-radius:22px}")
        from .bg import BannerFX
        hero._fx = BannerFX(hero)                     # 100.11.0: حركة أشكال على لافتة الموظفين
        h = QHBoxLayout(hero); h.setContentsMargins(16, 8, 16, 8); h.setSpacing(10)
        il = QLabel(); il.setPixmap(theme.lux("emp", 42).pixmap(42, 42)); il.setStyleSheet("background:transparent"); h.addWidget(il)
        tv = QVBoxLayout(); tv.setSpacing(2)
        t = QLabel(T("الموظفون")); t.setStyleSheet("color:#FFFFFF;font-size:21px;font-weight:900;background:transparent"); tv.addWidget(t)
        from .homecards import ElideLabel
        # 100.39.1: جملة قصيرة بتساع على 1366 (الطويلة كانت تطلع «كل بيانات فر…»)، والكاملة بالتلميح
        s = ElideLabel(T("البيانات الحساسة مشفّرة")); s.setStyleSheet("color:rgba(255,255,255,210);font-size:12px;font-weight:600;background:transparent")
        s.setToolTip(T("كل بيانات فريقك بمكان واحد، الهاتف والهوية والأجور مشفّرة"))
        sf = QFont(s.font()); sf.setPixelSize(12); sf.setBold(True); s.setMinimumWidth(QFontMetrics(sf).horizontalAdvance(s.text()) + 8)
        tv.addWidget(s); h.addLayout(tv, 1)
        self.stat = [StatTile("الكل", "emp", "#FFFFFF", lambda: self._set_status("all")),
                     StatTile("نشط", "check", "#4ADE80", lambda: self._set_status("active")),
                     StatTile("معطّل", "ban", "#FB7185", lambda: self._set_status("inactive")),
                     StatTile("الأقسام", "dept", "#C4B5FD"),
                     StatTile("بصموا اليوم", "finger", "#F3D98B")]
        for c in self.stat:
            h.addWidget(c)
        h.addSpacing(8)
        hero_btns = _HeroBtns(); h.addWidget(hero_btns); h = hero_btns.h
        # 100.32.0: أزرار الصفحة فوق بالشريط (والتعديل/الحذف/البطاقة جنب كل اسم بالجدول)
        hb = lambda text, fn, ic, perm, kind="hero", tip="": tool_btn(text, fn, ic, perm, kind, tip, 40)
        self.add_btn = hb("إضافة موظف", self.on_add, "new", "employees.add", "herogold"); h.addWidget(self.add_btn)
        h.addWidget(hb("تعطيل / تفعيل", self.on_toggle, "power", "employees.edit"))
        h.addWidget(hb("تصدير", self.on_export, "download", "export", "hero", "تصدير الجدول كما يظهر"))
        h.addWidget(hb("استيراد", self.on_import_xlsx, "upload", "employees.add", "hero", "استيراد موظفين من Excel"))   # 100.33.0: ظاهر مثل التصميم
        more = QPushButton("⋯"); more.setFixedSize(40, 40); more.setStyleSheet(BTN_QSS["hero"]); more.setCursor(Qt.PointingHandCursor); more.setToolTip(T("المزيد"))
        from PySide6.QtWidgets import QMenu
        m = QMenu(more)
        m.addAction(theme.lux("download", 18), T("تصدير كامل Excel (للاستيراد)"), self.on_export_full)
        m.addAction(theme.lux("upload", 18), T("استيراد Excel"), self.on_import_xlsx)
        m.addAction(theme.lux("print", 18), T("تصدير ملفات الموظفين المحددين (PDF / طباعة / صورة)"), self.on_export_file)
        more.setMenu(m); h.addWidget(more)
        return hero

    def _build_tools(self):
        """100.32.0: سطر واحد صغير — بحث صغير، القسم، الحالة، أجهزة البصمة، والعدد."""
        card = QFrame(); card.setObjectName("emptools")
        card.setStyleSheet("QFrame#emptools{background:#FFFFFF;border:1px solid #DBE4F5;border-radius:14px}")
        v = QVBoxLayout(card); v.setContentsMargins(10, 6, 10, 6); v.setSpacing(0)
        r1 = QHBoxLayout(); r1.setSpacing(6)
        self.q = QLineEdit(); self.q.setPlaceholderText(T("بحث…"))
        self.q.setToolTip(T("ابحث بالاسم، رقم الموظف، رقم البصمة، الهاتف أو المسمى"))
        self.q.setClearButtonEnabled(True); self.q.setFixedHeight(34); self.q.setFixedWidth(230)
        self.q.setStyleSheet("QLineEdit{background:#F8FAFC;border:1px solid #D5DEF5;border-radius:10px;padding:0 10px;font-size:13px}QLineEdit:focus{border:2px solid #C99A2E;background:#FFFFFF}")
        self._search_timer = QTimer(self); self._search_timer.setSingleShot(True); self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self._apply_filter); self.q.textChanged.connect(lambda: self._search_timer.start())
        r1.addWidget(self.q)
        self.dept = QComboBox(); self.dept.setFixedHeight(34); self.dept.setMinimumWidth(150); self.dept.currentIndexChanged.connect(self._apply_filter); r1.addWidget(self.dept)
        self._seg = {}
        for key, text in (("active", "النشطون"), ("inactive", "المعطَّلون"), ("all", "الكل")):
            b = QPushButton(T(text)); b.setObjectName("seg"); b.setCheckable(True); b.setFixedHeight(34); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._set_status(k)); self._seg[key] = b; r1.addWidget(b)
        self._seg[self._status].setChecked(True)
        r1.addWidget(vline())
        # شريط أجهزة البصمة بألوانها: ضغطة على جهاز = عرض موظفيه فقط، وضغطة ثانية تلغي
        # 100.32.1: شريط الأجهزة داخل منطقة تمرير أفقية — كثرة الأجهزة أو طول أسمائها ما بتعرّض الصفحة على الشاشات الصغيرة
        from PySide6.QtWidgets import QScrollArea
        leg_host = QWidget(); leg_host.setStyleSheet("background:transparent")
        self.legend = QHBoxLayout(leg_host); self.legend.setSpacing(5); self.legend.setContentsMargins(0, 0, 0, 0)
        leg_sc = QScrollArea(); leg_sc.setWidgetResizable(True); leg_sc.setFrameShape(QFrame.NoFrame); leg_sc.setWidget(leg_host)
        leg_sc.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); leg_sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        leg_sc.setStyleSheet("QScrollArea{background:transparent;border:none}"); leg_sc.setMinimumWidth(120); leg_sc.setFixedHeight(44)
        r1.addWidget(leg_sc, 1)
        from .homecards import ElideLabel
        self.count = ElideLabel(""); self.count.setStyleSheet("color:#475569;font-weight:800;font-size:12px"); r1.addWidget(self.count)
        v.addLayout(r1)
        # أزرار التعديل/الحذف/البطاقة الأصلية (مخفية) — تبقى للصلاحيات والاختصارات؛ الواجهة صارت أيقونات جنب الاسم
        self.edit_btn = tool_btn("تعديل", self.on_edit, "edit", "employees.edit")
        self.del_btn = tool_btn("حذف", self.on_del, "trash", "employees.delete", "danger", "حذف المحدَّد نهائياً من كل البرنامج (زر Delete)")
        self.card_btn = tool_btn("بطاقة الموظف", self.on_card, "print", None)
        for b_ in (self.edit_btn, self.del_btn, self.card_btn):
            b_.setParent(card); b_.hide()
        return card

    # ------------------------------------------------------------------ التحميل والفلترة
    def _fill_depts(self):
        cur = self.dept.currentData(); self.dept.blockSignals(True); self.dept.clear(); self.dept.addItem(T("كل الأقسام"), None)
        for d in self.repo.departments():
            self.dept.addItem(d["name_ar"], d["id"])
        self.dept.setCurrentIndex(max(self.dept.findData(cur), 0)); self.dept.blockSignals(False)

    def refresh(self):
        """تحميل كامل من القاعدة (بخيط خلفي) — فقط عند فتح الصفحة أو بعد تعديل فعلي، لا مع كل حرف بالبحث."""
        if getattr(self, "_loading", False):
            self._pending_refresh = True; return
        self._loading, self._pending_refresh = True, False
        self.count.setText(T("جارٍ تحميل الموظفين…"))
        today = date.today().isoformat()

        def work():
            r = self.repo
            return (r.employees(active_only=False), r.departments(), r.shifts(), r.device_palette(), r.primary_devices(), r.primary_methods(),
                    sorted((d["id"], d["name"]) for d in r.devices()),            # 100.18.0: مستخدم الفرع يرى أجهزة فرعه فقط
                    {x["code"] for x in r.db.q("SELECT DISTINCT code FROM punches WHERE ts>=?", (today + " 00:00:00",))}, fp_on_devices(r))

        def done(res, err):
            self._loading = False
            if err:
                self.count.setText(T("تعذّر تحميل الموظفين: %s") % err); return
            self._all, depts, shifts, self._pal, self._pdev, self._pmeth, self._devs, today_codes, self._fpd = res
            self._hays = {}
            self._dn = {d["id"]: d["name_ar"] for d in depts}; self._dc = {d["id"]: d["color"] for d in depts}; self._sn = {s["id"]: s["name"] for s in shifts}
            self._today = sum(1 for e in self._all if e["code"] in today_codes)
            self._fill_depts(); self._build_legend(); self._apply_filter()
            if getattr(self, "_pending_refresh", False):
                self._pending_refresh = False; self.refresh()
        run_bg(self, work, done)

    def _verify_text(self, e):
        """100.33.0: إذا انقرأ/انسحب من جهاز — كم بصمة إلو عليه؛ غير هيك طريقة آخر بصمة."""
        fp = getattr(self, "_fpd", {}) or {}
        if fp.get("_known"):
            n = fp.get(str(e["code"]))
            if n is not None:
                return ("%d %s" % (n, T("بصمات · على الجهاز"))) if n else (T("بلا بصمة"))
        return self._pmeth.get(e["code"], "—")

    def _set_status(self, k):
        self._status = k
        for key, b in self._seg.items():
            b.setChecked(key == k)
        self._apply_filter()

    def _color_of(self, e):
        return self.repo.fp_color_of(e, self._pdev, self._pal)

    def _dev_of(self, e):
        d = self._pdev.get(e["code"]); return -1 if d is None else d

    def _hay(self, e):
        """100.39.1: نص البحث لكل موظف بينحسب مرة وحدة (كان ينبني من جديد مع كل حرف). المفتاح هو السطر نفسه —
        أي تحميل أو تعديل بيجيب سطر جديد فبينحسب من جديد تلقائياً."""
        c = self.__dict__.setdefault("_hays", {})
        k = id(e); h = c.get(k)
        if h is None or h[0] is not e:
            ph = e["phone"] if fieldperms.can_view(fieldperms.for_page(self), "phone") else ""     # 100.41.0: ما بندوّر بحقل مش ظاهر
            h = c[k] = (e, " ".join(str(x or "") for x in (e["code"], e["name_ar"], e["name_en"], ph, e["job_title"], e.get("device_uid"))).lower())
        return h[1]

    def _apply_filter(self):
        q = self.q.text().strip().lower(); did = self.dept.currentData(); st = self._status
        hay = self._hay
        self.rows = [e for e in self._all
                     if (st == "all" or (st == "active") == bool(e["active"])) and (not did or e["dept_id"] == did)
                     and (not q or q in hay(e))
                     and (self._devf is None or self._dev_of(e) == self._devf)]
        lv = fieldperms.for_page(self)                     # 100.41.0: عمود الهاتف/الراتب حسب درجة الحقل (المخفي بيختفي العمود كله)
        show_ph, show_sal = fieldperms.visible(lv, "phone"), fieldperms.visible(lv, "base_salary")
        self.t.setColumnHidden(7, not show_ph); self.t.setColumnHidden(self.COL_SALARY, not show_sal)
        data = [(e["code"], e["name"], str(e.get("device_uid") or "") or "—", self._verify_text(e), self._dn.get(e["dept_id"], ""), e["job_title"],
                 self._sn.get(e["shift_id"], ""), fieldperms.show(lv, "phone", e["phone"]) if show_ph else "",
                 ("—" if not show_sal else fieldperms.show(lv, "base_salary", (T("%s بالساعة") % "{:,.2f}".format(e["hourly_rate"] or 0)) if e["salary_type"] == "hourly" else (T("%s شهرياً") % "{:,.2f}".format(e["base_salary"] or 0)), "—")),
                 "● نشط" if e["active"] else "● معطّل", "") for e in self.rows]
        self.t.blockSignals(True)
        fill(self.t, data, [None] * len(self.rows))
        # 100.39.1: الألوان والخط العريض بينحسبوا مرة لكل لون (مش لكل خلية) — نفس الشكل بالضبط بنص الوقت
        t = self.t; bold = QFont(); bold.setBold(True)          # نفس item.font() القديمة (خط البرنامج الافتراضي)
        _ink, _bg = {}, {}

        def ink(c):
            b = _ink.get(c)
            if b is None:
                b = _ink[c] = QColor(theme.ink(c))
            return b

        def tint(c):
            b = _bg.get(c)
            if b is None:
                b = QColor(c); b.setAlpha(20); _bg[c] = b
            return b
        for i, e in enumerate(self.rows):
            fc = self._color_of(e)
            name = t.item(i, 1); name.setIcon(avatar_icon(e["name"], fc if e["active"] else "#9AA7B4"))
            name.setData(NameCell.SUB, " · ".join(x for x in (self._dn.get(e["dept_id"], ""), e["job_title"] or "") if x))
            if not e["active"]:
                name.setForeground(ink("#94A3B8"))
            code = t.item(i, 0); code.setForeground(ink(BLUE)); code.setFont(bold)
            for j in (2, 3):                                   # خليتا البصمة والتحقق بلون جهاز البصمة
                it = t.item(i, j); it.setForeground(ink(fc)); it.setFont(bold); it.setBackground(tint(fc))
            if e["dept_id"] in self._dc:
                t.item(i, 4).setForeground(ink(self._dc[e["dept_id"]]))
            stc = t.item(i, 9); stc.setForeground(ink(GREEN if e["active"] else RED)); stc.setFont(bold)
        self.t.blockSignals(False); self._fit_name(True)
        on = sum(1 for e in self._all if e["active"])
        for c, n in zip(self.stat, (len(self._all), on, len(self._all) - on, len(self._dn), self._today)):
            c.big.setText(str(n))
        self.count.setText(T("يُعرض %d من %d موظف") % (len(self.rows), len(self._all)))
        self._on_select()

    def _fit_name(self, measure=False):
        """عمود الاسم يأخذ كل العرض الباقي، ولا يقل أبداً عن أطول اسم (فلا يظهر «…»)؛ باقي الأعمدة بمقاسات ثابتة مريحة."""
        if measure:
            f = QFont(self.t.font()); f.setBold(True); f.setPixelSize(15)
            fm = QFontMetrics(f); self._name_w = max([fm.horizontalAdvance(e["name"]) for e in self.rows] or [0]) + 74
        hf = QFont(self.t.horizontalHeader().font()); hf.setBold(True); hfm = QFontMetrics(hf)
        cols, mins = [], []
        for j, w in self.WIDTHS:                       # 100.39.1: العمود ما بيصغر عن عنوانه («Fingerprint no» كان ينقصّ بالإنجليزي)
            it = self.t.horizontalHeaderItem(j)
            m = hfm.horizontalAdvance(it.text()) + 28 if it is not None else 60
            cols.append([j, max(w, m, 150 if j == self.COL_SALARY else 0)]); mins.append(w if j == self.WIDTHS[-1][0] else max(m, 64, 150 if j == self.COL_SALARY else 0))   # أزرار الإجراءات ما بتصغر   # «2,750.00 شهرياً» كاملة
        need = max(200, getattr(self, "_name_w", 0))
        over = sum(c[1] for c in cols) + need + 2 - self.t.viewport().width()
        if over > 0:                                   # شاشة ضيقة (1366): نصغّر الأعمدة الواسعة لحد عنوانها بدل شريط تمرير أفقي وعمود مقصوص
            for _ in range(4):
                room = [(i, c[1] - mins[i]) for i, c in enumerate(cols) if c[1] > mins[i]]
                tot = sum(r for _, r in room)
                if over <= 0 or not tot:
                    break
                cut = min(over, tot)
                for i, r in room:
                    d = min(r, int(round(cut * r / tot)) + 1); cols[i][1] -= d; over -= d
        for j, w in cols:
            self.t.setColumnWidth(j, w)
        left = self.t.viewport().width() - sum(c[1] for c in cols) - 2
        self.t.setColumnWidth(1, max(need, left))

    def resizeEvent(self, e):
        super().resizeEvent(e); self._fit_name()

    def _build_legend(self):
        while self.legend.count():
            w = self.legend.takeAt(0).widget()
            if w:
                w.hide(); w.setParent(None); w.deleteLater()
        lab = QLabel(T("حسب جهاز البصمة:")); lab.setStyleSheet("font-weight:800;color:#64748B"); self.legend.addWidget(lab)
        counts = {}
        for e in self._all:
            counts[self._dev_of(e)] = counts.get(self._dev_of(e), 0) + 1
        self._leg_btns = {}
        for did, name in self._devs + [(-1, "بلا بصمة")]:
            if did != -1 and did not in counts and len(self._devs) > 6:
                continue
            c = self._pal.get(did, "#94A3B8"); qc = QColor(c)
            b = QPushButton("●  %s   %d" % (T(name if len(name) <= 18 else name[:17] + "…"), counts.get(did, 0))); b.setToolTip(T(name))
            b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setChecked(self._devf == did); b.setFixedHeight(30)
            b.setStyleSheet("QPushButton{background:rgba(%d,%d,%d,22);color:%s;border:1px solid rgba(%d,%d,%d,110);border-radius:15px;padding:0 14px;font-weight:800}"
                            "QPushButton:hover{background:rgba(%d,%d,%d,45)}QPushButton:checked{background:%s;color:#fff;border-color:%s}"
                            % (qc.red(), qc.green(), qc.blue(), c, qc.red(), qc.green(), qc.blue(), qc.red(), qc.green(), qc.blue(), c, c))
            b.clicked.connect(lambda _=False, d=did: self._set_devf(d)); self._leg_btns[did] = b; self.legend.addWidget(b)
        self.legend.addStretch()

    def _set_devf(self, d):
        self._devf = None if self._devf == d else d
        for k, b in self._leg_btns.items():
            b.setChecked(self._devf == k)
        self._apply_filter()

    # ------------------------------------------------------------------ التحديد ولوحة التفاصيل
    def selected(self):
        idx = sorted({i.row() for i in self.t.selectionModel().selectedRows()}) if self.t.selectionModel() else []
        return [self.rows[i] for i in idx if 0 <= i < len(self.rows)]

    def cur(self):
        sel = self.selected()
        if sel:
            return sel[0]
        i = self.t.currentRow(); return self.rows[i] if 0 <= i < len(self.rows) else None

    def _on_select(self):
        sel = self.selected()
        self.del_btn.setText(T("حذف (%d)") % len(sel) if len(sel) > 1 else T("حذف"))
        if not self.detail.isVisible():
            return
        if not sel:
            return self.detail.show_none()
        if len(sel) > 1:
            return self.detail.show_many(sel)
        e = sel[0]; info = {"method": self._pmeth.get(e["code"]), "device": dict(self._devs).get(self._pdev.get(e["code"]))}
        try:
            last = self.repo.employee_last_punches(e["code"], 1)
            if last:
                lp = last[0]; info["last"] = str(lp["ts"])[:16]
                info["last_dev"] = lp.get("device_name") or ("جوال" if str(lp.get("source") or "").startswith("mobile") else "")
            since = (date.today().toordinal() - 30)
            info["n30"] = self.repo.db.one("SELECT COUNT(*) AS n FROM punches WHERE code=? AND ts>=?", (e["code"], date.fromordinal(since).isoformat()))["n"]
        except Exception:
            pass
        self.detail.show_one(e, info)

    # ------------------------------------------------------------------ الإجراءات
    def on_card(self, *_):
        e = self.cur()
        if e:
            EmployeeCardDialog(self.repo, e, bool(self.can("employees.salary")), bool(self.can("devices.ops")), rows=self.rows, idx=self.rows.index(e),
                               can=self.can, user=self.username).exec()

    def on_export_file(self, *_):
        """100.39.1: تصدير ملف الموظف الكامل — للمحدد (واحد أو أكثر) أو للسطر الحالي."""
        if not self.need("export"):
            return
        sel = self.selected() or ([self.cur()] if self.cur() else [])
        if not sel:
            return say(self, "اختر موظفاً أو أكثر من الجدول أولاً")
        from .empexport import open_export
        open_export(self, self.repo, sel, self.can, self.username)

    def on_add(self):
        if not self.need("employees.add") or not self.need_act("add"):
            return
        mx = self.lc.limits()[0]
        if mx and P.emp_count(self.repo, False) >= mx:          # 100.37.1: عدّ رخيص
            return say(self, "بلغت حد الموظفين في ترخيصك (%d)" % mx, True)
        if EmployeeDialog(self.repo, None, self.can("employees.salary"), self.can("employees.sensitive"), self.can("employees.hours"), self.can("devices.ops")).exec() == QDialog.Accepted:
            self.log("إضافة موظف"); self.refresh()

    def on_edit(self, *_):
        e = self.cur()
        if e and self.need("employees.edit") and EmployeeDialog(self.repo, e, self.can("employees.salary"), self.can("employees.sensitive"), self.can("employees.hours"), self.can("devices.ops")).exec() == QDialog.Accepted:
            self.log("تعديل الموظف %s" % e["code"]); self.refresh_one(e["id"])

    def refresh_one(self, eid):
        """100.37.0: بعد تعديل موظف واحد: نقرأ سطره هو بس من السيرفر ونبدّله بالقائمة (كان يعيد تحميل وفك تشفير كل
        الموظفين والأجهزة وبصمات اليوم بعد كل حفظ). لو صار شي غير متوقع نرجع للتحميل الكامل."""
        def work():
            return self.repo.employee(eid)

        def done(row, err):
            if err or row is None:
                return self.refresh()
            for k, x in enumerate(self._all):
                if x["id"] == eid:
                    self._all[k] = row; break
            else:
                return self.refresh()
            self._apply_filter()
        run_bg(self, work, done)

    def on_toggle(self):
        sel = self.selected() or ([self.cur()] if self.cur() else [])
        if not sel or not self.need("employees.edit"):
            return
        flag = not all(e["active"] for e in sel)                # لو فيهم معطَّل واحد على الأقل: تفعيل الكل، وإلا تعطيل الكل
        from . import aprui
        if aprui.needs(self.repo, "emp.active"):                # 101.1.0: «بموافقة المدير» — طلب، والحالة بتضل زي ما هي
            names = "، ".join(str(e.get("name") or e.get("name_ar") or e.get("code")) for e in sel[:5]) + ("…" if len(sel) > 5 else "")
            act = "إعادة تفعيل" if flag else "إيقاف"
            aprui.submit(self, self.repo, "emp.active", sel[0]["id"] if len(sel) == 1 else 0, "%s: %s" % ("إيقاف موظف أو إعادة تفعيله", names),
                         "موقوف" if flag else "نشط", "%s %d" % (act, len(sel)) if len(sel) > 1 else ("نشط" if flag else "موقوف"),
                         {"ids": [e["id"] for e in sel], "flag": bool(flag)})
            return
        self.repo.set_employees_active([e["id"] for e in sel], flag)     # 100.39.1: طلب واحد بدل طلب لكل موظف
        self.log("%s %d موظف: %s" % ("تفعيل" if flag else "تعطيل", len(sel), "، ".join(e["code"] for e in sel[:20]))); self.refresh()

    def on_del(self):
        sel = self.selected() or ([self.cur()] if self.cur() else [])
        if not sel or not self.need("employees.delete"):
            return
        devs = self.repo.devices() if self.can("devices.ops") else []
        dlg = DeleteEmployeesDialog(self, sel, self.repo.employee_footprint([e["id"] for e in sel]), len(devs))
        if P.SYNC or dlg.exec() == QDialog.Accepted:
            self.delete_employees(sel, devs if dlg.devices.isChecked() else [])

    def delete_employees(self, emps, devices=()):
        """الحذف الفعلي (بخيط خلفي): من كل البرنامج أولاً، ثم من أجهزة البصمة المختارة إن طُلب."""
        ids = [e["id"] for e in emps]

        def work():
            gone = [g for g in (self.repo.delete_employee(i) for i in ids) if g]
            dev_res = []
            for d in devices:
                try:
                    r = zkdevice.delete_users(d, gone)
                    dev_res.append((d["name"], r["deleted"], r["failed"], None))
                except Exception as ex:
                    dev_res.append((d["name"], 0, [], str(ex)[:80]))
            return gone, dev_res

        def done(res, err):
            if err:
                self.refresh(); return say(self, "تعذّر إكمال الحذف: %s" % err, True)
            gone, dev_res = res
            self.log("حذف نهائي من كل البرنامج لـ %d موظف: %s" % (len(gone), "، ".join("%s (%s)" % (g["name"], g["code"]) for g in gone[:30])))
            self.t.clearSelection(); self.refresh()
            msg = [T("تم حذف %d موظف نهائياً من كل البرنامج.") % len(gone)]
            ok = [n for n, k, f, e in dev_res if not e and not f]
            bad = ["%s: %s" % (n, e or "، ".join(c for c, _ in f[:5])) for n, k, f, e in dev_res if e or f]
            if ok:
                msg.append(T("حُذفوا أيضاً من أجهزة البصمة: %s") % "، ".join(ok))
            if bad:
                msg.append(T("تعذّر الحذف من بعض الأجهزة (لن يُسحبوا منها مجدداً على كل حال):") + "\n" + "\n".join(bad))
            say(self, "\n\n".join(msg), bool(bad))
        run_bg(self, work, done)

    def on_export(self):
        export_table(self, "قائمة الموظفين", self.HEAD, [[self.t.item(i, j).text() for j in range(len(self.HEAD))] for i in range(self.t.rowCount())], "employees")

    def on_export_full(self):
        """تصدير Excel لكامل بيانات كل الموظفين (نشطين ومعطَّلين) بصيغة تصلح للاستيراد لاحقاً."""
        if not self.need("export") or not self.need("employees.sensitive"):
            return
        dn = {d["id"]: d["name_ar"] for d in self.repo.departments()}; sn = {s["id"]: s["name"] for s in self.repo.shifts()}
        rows = []
        lv = fieldperms.for_page(self)                     # 100.41.0: الحقل المخفي ما بينطلع عموده، والمقنّع ••••
        cols = [(k, h) for k, h in EMP_XLSX_FIELDS if fieldperms.col_level(lv, k) >= fieldperms.MASK]
        for e in self.repo.employees(active_only=False):
            vals = dict(e, dept=dn.get(e.get("dept_id"), ""), shift=sn.get(e.get("shift_id"), ""), active=1 if e.get("active") else 0)
            rows.append([fieldperms.show_col(lv, k, vals.get(k, "")) for k, _ in cols])
        export_xlsx(self, "كل الموظفين", [h for _, h in cols], rows, "employees_full")

    def on_import_xlsx(self):
        """استيراد Excel (نفس صيغة التصدير الكامل): يحدّث الموظف إن كان رقمه موجوداً، أو يضيفه جديداً."""
        if not self.need("employees.edit") or not self.need_act("edit") or getattr(self, "_importing", False):
            return
        path, _ = QFileDialog.getOpenFileName(self, T("استيراد Excel"), "", "Excel (*.xlsx)")
        if not path:
            return
        self._importing = True
        repo, by, lv = self.repo, self.username, fieldperms.for_page(self)
        # 100.51.1: الاستيراد يضيف موظفين جدد — نفس شروط زر «إضافة موظف»: الصلاحية وحد الترخيص
        can_add = bool(self.can("employees.add")) and bool(self.can_act("add")); lc_ = getattr(self, "lc", None)
        max_emp = int((lc_.limits() or (0,))[0] or 0) if lc_ is not None and hasattr(lc_, "limits") else 0

        def work():
            # 100.41.0 (الأداء): قراءة الملف والحفظ بالخلفية وبالدفعات — كان صف صف على خيط الواجهة: 1000 موظف = آلاف
            # الرحلات للقاعدة (وسطرين لسجل التعديلات لكل حقل) والشاشة مجمّدة دقائق على سيرفر بعيد.
            try:
                headers, rows = export.from_xlsx(path)
            except Exception as e:
                return "تعذّر فتح الملف: %s" % e
            hmap = {h.strip(): k for k, h in EMP_XLSX_FIELDS}
            cols = [hmap.get(h) for h in headers]
            if "code" not in cols:
                return "لم يُعثر على عمود «رقم الموظف» بالملف، تأكد أن الملف بنفس صيغة «تصدير كامل Excel»."
            dept_ids = {d["name_ar"]: d["id"] for d in repo.departments()}
            shift_ids = {s["name"]: s["id"] for s in repo.shifts()}
            neg = []
            parsed = {}                                     # الرقم ← التعديلات (صف مكرر بنفس الرقم: الأحدث فوق الأقدم، متل قبل)
            for r in rows:
                d = {cols[i]: r[i] for i in range(min(len(cols), len(r))) if cols[i]}
                code = str(d.pop("code", "")).strip()
                if not code:
                    continue
                dept_name = d.pop("dept", ""); shift_name = d.pop("shift", "")
                if dept_name:
                    d["dept_id"] = dept_ids.get(str(dept_name).strip())
                if shift_name:
                    d["shift_id"] = shift_ids.get(str(shift_name).strip())
                for num_k in ("base_salary", "hourly_rate"):
                    if d.get(num_k) not in (None, ""):
                        try:
                            d[num_k] = float(d[num_k])
                        except (TypeError, ValueError):
                            d.pop(num_k, None)
                        else:
                            if d[num_k] < 0:                # 100.51.1: راتب/أجر سالب ما بينكتب
                                d.pop(num_k, None); neg.append(T("%s: قيمة سالبة بعمود الراتب تم تجاهلها") % code)
                if "active" in d:
                    d["active"] = 1 if str(d["active"]).strip() in ("1", "1.0", "نشط", "true", "True") else 0
                d = {k: v for k, v in d.items() if v is not None and v != fieldperms.MASKED}
                d = fieldperms.editable(lv, d)              # 100.41.0: الحقل اللي ما بيعدّله ما بينكتب من الملف
                parsed.setdefault(code, {}).update(d)
            have = {e["code"]: e for e in repo.employees(active_only=False)}
            upd = [(have[c], d) for c, d in parsed.items() if c in have]
            sal_bad = {}
            for emp, d in upd:                              # تعديل الراتب من الملف يُسجَّل بسجل الزيادات (الأشهر المقفلة لا تتغيّر)
                if any(k in d and round(float(d[k] or 0), 2) != round(float(emp.get(k) or 0), 2) for k in ("base_salary", "hourly_rate")):
                    try:
                        repo.record_salary_edit(emp["id"], d, by)
                    except ValueError as ex:
                        sal_bad[emp["id"]] = str(ex)
            upd = [(emp, d) for emp, d in upd if emp["id"] not in sal_bad]
            bad = dict(repo.update_employees([(e["id"], d) for e, d in upd]))
            bad.update(sal_bad)
            ok = [(e, d) for e, d in upd if e["id"] not in bad]
            repo.log_emp_edits(ok, by, "استيراد Excel")
            new = [(c, d) for c, d in parsed.items() if c not in have]
            skipped = []
            if new and not can_add:
                skipped = [T("%s: ليس لديك صلاحية إضافة موظفين") % c for c, _d in new]; new = []
            elif new and max_emp:
                room = max(0, max_emp - len(have))          # نفس عدّ زر الإضافة (كل الموظفين)
                skipped = ["%s: بلغت حد الموظفين في ترخيصك (%d)" % (c, max_emp) for c, _d in new[room:]]; new = new[:room]
            added, fails = repo.add_employees([dict(d, code=c) for c, d in new], by)
            failed = ["%s: %s" % (e.get("code"), bad[e["id"]]) for e, _d in upd if e["id"] in bad]
            failed += ["%s: %s" % (c, err) for c, err in fails] + skipped + neg
            return len(added), len(ok), failed

        def done(res, err):
            self._importing = False
            if err is not None or isinstance(res, str):
                return say(self, res if isinstance(res, str) else "تعذّر الاستيراد: %s" % err, True)
            added, updated, failed = res
            self.log("استيراد Excel للموظفين (إضافة %d، تحديث %d، فشل %d)" % (added, updated, len(failed)))
            self.refresh()
            msg = "تم: إضافة %d موظف، تحديث %d موظف." % (added, updated)
            if failed:
                msg += "\n\nتعذّر استيراد %d صف:\n%s" % (len(failed), "\n".join(failed[:10]))
            say(self, msg, bool(failed))
        run_bg(self, work, done)
