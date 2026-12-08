"""صفحات البرنامج الزجاجية: لوحة التحكم، الموظفون، الأقسام، الورديات، الأجهزة، الحضور والتقارير، الرواتب."""
import base64, os
from datetime import date, datetime, timedelta
from PySide6.QtCore import QDate, QRect, QRectF, QSize, QThread, QTime, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, QPixmap, QTextDocument
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QTimeEdit, QVBoxLayout, QWidget)
from .. import attendance as A, export, hrx, zkdevice
from ..i18n import T
from . import theme

SYNC = False            # الاختبارات تضبطه True لتنفيذ العمليات الطويلة بدون خيوط
STATUS_COL = {"leave": "#0d9488", "unpaid": "#d97706", "present": "#16a34a", "late": "#ca8a04", "absent": "#dc2626", "off": "#55636F", "incomplete": "#d97706", "offwork": "#2563EB", "pending": "#55636F"}


LAST_MSG = []

_ACTIVE_REPO = None  # يُضبط مرّة من MainWindow عند تسجيل الدخول؛ يسمح لدوال التصدير المستقلة (_table_html/save_slip)
                      # بقراءة بيانات الشركة (اسم/شعار) من صفحة "بيانات الشركة" بلا تمرير repo بكل استدعاء تصدير بالبرنامج


def set_active_repo(repo):
    global _ACTIVE_REPO
    _ACTIVE_REPO = repo


def _company_brand_html():
    """شعار الشركة + اسمها (من صفحة "بيانات الشركة") كسطر HTML جاهز لرأس أي تقرير/قسيمة PDF. فارغ لو ما
    حُفظ شيء بعد — كانت هذه البيانات تُحفظ بصفحتها فقط بلا أي استعمال فعلي بالتقارير أو القسائم، رغم أن
    نص الصفحة نفسه يقول صراحة إنها "تظهر لاحقاً في رأس التقارير وقسائم الرواتب"."""
    if _ACTIVE_REPO is None:
        return "", ""
    name = _ACTIVE_REPO.setting("company_name", "") or ""
    try:
        from .sys_pages import company_logo_path
        from PySide6.QtCore import QUrl
        p = company_logo_path()
        img = "<img src='%s' height='48'>" % QUrl.fromLocalFile(p).toString() if p else ""
    except Exception:
        img = ""
    return img, name


def fit_window(widget, want_w, want_h, margin=48, min_w=1000, min_h=620, cap_max=True):
    """يحسب مقاس النافذة ومكانها حسب شاشة المستخدم الفعلية (بدقتها الحقيقية) بدل مقاس ثابت قد يكبر الشاشة
    أو يخرج خارجها أو يظهر صغيراً جداً على شاشة كبيرة. min_w/min_h=0 يعطّل التكبير التلقائي (مناسب للحوارات الصغيرة).
    cap_max=False يترك للمستخدم التحكم الكامل يدوياً بالتكبير/التصغير بعد الفتح الأول (بلا أي سقف لاحق) — مهم
    خصوصاً بجلسات ريموت ديسكتوب (AnyDesk) حيث قد يرجّع availableGeometry() مقاس شاشة أصغر من الحقيقي، وبالتالي
    setMaximumSize كان يقفل زر التكبير والسحب اليدوي عند ذاك المقاس الخاطئ بشكل دائم."""
    from PySide6.QtWidgets import QApplication
    scr = widget.screen() or QApplication.primaryScreen()
    avail = scr.availableGeometry() if scr else QRect(0, 0, want_w, want_h)
    w = min(want_w, max(avail.width() - margin, 1))
    h = min(want_h, max(avail.height() - margin, 1))
    if cap_max:
        # سقف صارب لمقاس النافذة بحجم الشاشة الفعلي: هذا الاستدعاء بيصير مرّة وحدة بأول فتح البرنامج، قبل ما تنضاف
        # صفحات تقيلة (جداول عريضة بالتقارير/الرواتب) للـ QStackedWidget - من دون هاد السقف، محتوى هاي الصفحات لاحقاً
        # كان ممكن يكبّر النافذة نفسها لفوق مقاس الشاشة حتى لو كانت نقطة البداية صح. setMaximumSize يمنع هيك نهائياً.
        # (مناسب للحوارات الصغيرة فقط؛ النافذة الرئيسية تستخدم cap_max=False).
        widget.setMaximumSize(avail.width(), avail.height())
    widget.resize(w, h)
    x = avail.x() + (avail.width() - w) // 2
    y = avail.y() + (avail.height() - h) // 2
    widget.move(x, y)
    if avail.width() < min_w or avail.height() < min_h:
        widget.showMaximized()


def rtl_form(f):
    """يصحّح محاذاة عناوين QFormLayout لليمين. Qt يجعلها لليسار افتراضياً حتى مع اتجاه RTL (هذا سبب ظهور بعض
    عناوين الحقول العربية مائلة لجهة خطأ في نوافذ مثل تسجيل الدخول). استخدمها فور إنشاء أي QFormLayout."""
    f.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
    return f


def say(parent, text, error=False, title="AUREX HR PRO"):
    if SYNC:                                  # اختبارات: بلا نوافذ حاجبة
        LAST_MSG.append((title, text, error)); return
    # نبني الصندوق يدوياً بدل تمرير StandardButtons الافتراضية: على وندوز بلغة نظام إنجليزية كانت كلمة
    # "OK" تظهر كما هي رغم أن كل البرنامج عربي بالكامل (وحتى نوافذ أخرى بالبرنامج نفسه تستعمل "موافق")
    # — تناقض لغوي واضح بالتصميم. هذا يفرض زر "موافق" دائماً بغض النظر عن لغة نظام التشغيل.
    box = QMessageBox(QMessageBox.Critical if error else QMessageBox.Information, T(title), T(text), parent=parent)
    box.addButton("موافق", QMessageBox.AcceptRole)
    box.exec()


def ask(parent, text):
    # نفس السبب أعلاه: QMessageBox.question() الافتراضية تُظهر "Yes"/"No" بالإنجليزي على نظام إنجليزي
    # بدل "نعم"/"لا" — فنبني الصندوق يدوياً بزرّين عربيين صريحين ليبقى شكل كل نوافذ التأكيد متّسقاً.
    box = QMessageBox(QMessageBox.Question, T("تأكيد"), T(text), parent=parent)
    yes_btn = box.addButton("نعم", QMessageBox.YesRole)
    box.addButton("لا", QMessageBox.NoRole)
    box.setDefaultButton(yes_btn)
    box.exec()
    return box.clickedButton() is yes_btn


def ar(bb):
    # ملاحظة: الاسم تاريخي (Arabic) بس هلق بيترجم فعلياً - كانت هاي الأزرار (موافق/إلغاء/حفظ/إغلاق) عربي
    # ثابت بكل حوارات البرنامج حتى بوضع الإنجليزي، وهاد سبب رئيسي لعدم اكتمال الترجمة.
    for std, text in ((QDialogButtonBox.Ok, "موافق"), (QDialogButtonBox.Cancel, "إلغاء"), (QDialogButtonBox.Save, "حفظ"), (QDialogButtonBox.Close, "إغلاق")):
        b = bb.button(std)
        if b:
            b.setText(T(text))
    return bb


def make_table(headers, stretch=True):
    t = QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setAlternatingRowColors(True); t.verticalHeader().setVisible(False); t.setShowGrid(False)
    h = t.horizontalHeader(); h.setSectionResizeMode(QHeaderView.Stretch if stretch else QHeaderView.ResizeToContents); t.verticalHeader().setDefaultSectionSize(34)
    return t


def fill(t, rows, colors=None):
    t.setRowCount(len(rows))
    for i, r in enumerate(rows):
        for j, c in enumerate(r):
            it = QTableWidgetItem("" if c is None else str(c)); it.setTextAlignment(Qt.AlignCenter)
            if colors and colors[i]:
                it.setForeground(QColor(colors[i]))
            t.setItem(i, j, it)


def card(big="0", cap="", accent="#2563EB", ic=None, c1=None, c2=None, mini=False):
    """بطاقة إحصائية. لو انعطت ic (اسم أيقونة) + c1/c2 (تدرّج لوني)، تُرسم شارة أيقونة ملوّنة فوق الرقم
    (مطابقة لتصميم Main-Final.dc.html) — objectName مختلف (statcard) حتى ما يتأثر أي مكان ثاني بالبرنامج
    بيستخدم البطاقة البسيطة (card) القديمة. mini=True: نسخة أصغر بكثير (شارة وخط أصغر وحشو أقل) —
    تُستخدم بالشاشة الرئيسية المصغّرة/القابلة للإخفاء (طلب المستخدم المباشر: الإحصائيات ماخذة مساحة أكبر
    من اللازم)."""
    f = QFrame(); f.setObjectName("statcardmini" if (ic and mini) else "statcard" if ic else "card"); v = QVBoxLayout(f)
    if mini:
        v.setContentsMargins(6, 6, 6, 6)
    if ic:
        v.setSpacing(2 if mini else 2)
        # 34px بدل 22px بوضع mini: على 22px كانت تفاصيل الشارة الزجاجية (الوهج/التلميع/الرمز) تتلاشى
        # لدرجة تبين كنقطة لون مسطّحة فقط ولا تُقرأ كتصميم جديد (ملاحظة المستخدم بعد التحديث 5.5.0).
        sz = 34 if mini else 40
        il = QLabel(); il.setAlignment(Qt.AlignCenter); il.setPixmap(theme.badge(ic, c1 or accent, c2 or accent, sz).pixmap(sz, sz)); v.addWidget(il)
    b = QLabel(str(big)); b.setObjectName("big"); b.setAlignment(Qt.AlignCenter); b.setStyleSheet("color:%s" % accent)
    c = QLabel(cap); c.setObjectName("cap"); c.setAlignment(Qt.AlignCenter); c.setWordWrap(True)
    v.addWidget(b); v.addWidget(c); f.big = b
    return f


def chip(cap, color, ic):
    """شريحة إحصائية ملوّنة صغيرة لشريط الترحيب."""
    f = QFrame(); f.setObjectName("chip"); c = QColor(color)
    rgb = "%d,%d,%d" % (c.red(), c.green(), c.blue())
    f.setStyleSheet("QFrame#chip{background:rgba(%s,22);border:1px solid rgba(%s,90);border-radius:14px}" % (rgb, rgb))
    h = QHBoxLayout(f); h.setContentsMargins(7, 5, 7, 5); h.setSpacing(5)
    il = QLabel(); il.setPixmap(theme.lux(ic, 28, (color, color)).pixmap(28, 28)); h.addWidget(il)
    v = QVBoxLayout(); v.setSpacing(0); v.setContentsMargins(0, 0, 0, 0)
    b = QLabel("0"); b.setStyleSheet("color:%s;font-size:19px;font-weight:800" % color); v.addWidget(b)
    t = QLabel(T(cap)); t.setWordWrap(True); t.setStyleSheet("color:#475569;font-size:10px;font-weight:700"); v.addWidget(t)
    h.addLayout(v, 1); f.big = b
    return f


def head(title, hint=""):
    """رأس الصفحة: عنوان ووصف، مع مكان شارة أيقونة فارغ (مخفي افتراضياً) تملأه set_icon() لاحقاً — هيك
    كل صفحات البرنامج (~24 صفحة) تاخد شارة أيقونة بالرأس بتغيير واحد هون بدل تعديل كل صنف صفحة لحاله
    (مطابق لرأس الصفحة بمخطط GenericList.dc.html المعتمد: شارة + عنوان + وصف)."""
    w = QFrame(); w.setObjectName("pagehead"); h = QHBoxLayout(w); h.setContentsMargins(16, 10, 16, 10); h.setSpacing(12)
    icon_lbl = QLabel(); icon_lbl.setFixedSize(0, 0); icon_lbl.hide(); h.addWidget(icon_lbl)
    tl = QVBoxLayout(); tl.setContentsMargins(0, 0, 0, 0); tl.setSpacing(0)
    t = QLabel(T(title)); t.setObjectName("pagetitle"); tl.addWidget(t)
    if hint:
        hn = QLabel(T(hint)); hn.setObjectName("pagehint"); hn.setWordWrap(True); tl.addWidget(hn)
    h.addLayout(tl, 1); w._icon_lbl = icon_lbl
    return w


def _role(text):
    """لون الزر حسب وظيفته: حذف أحمر، طباعة/تصدير/استيراد أخضر."""
    if "حذف" in text:
        return "danger"
    if any(k in text for k in ("طباعة", "PDF", "Excel", "تصدير", "استيراد")):
        return "file"
    return ""


def btn(text, fn, tip="", perm=None):
    b = QPushButton(T(text)); b.clicked.connect(lambda *_: fn()); b.setProperty("perm", perm); b.setProperty("role", _role(text))
    b.setCursor(Qt.PointingHandCursor)
    if tip:
        b.setToolTip(tip)
    return b


def dialog_header(title, ic, c1, c2, sub=""):
    """رأس لنوافذ الإضافة/التعديل (مطابق لمخطط Dialog.dc.html المعتمد): شارة أيقونة + عنوان + وصف
    فرعي اختياري، فوق خلفية داكنة ثابتة (لا تتبع وضع البرنامج الليلي/النهاري — نفس منطق شاشة الدخول)."""
    f = QFrame(); f.setObjectName("dialoghead"); h = QHBoxLayout(f); h.setContentsMargins(16, 12, 16, 12); h.setSpacing(10)
    sz = 36; badge = QLabel(); badge.setPixmap(theme.badge(ic, c1, c2, sz).pixmap(sz, sz)); h.addWidget(badge)
    tl = QVBoxLayout(); tl.setContentsMargins(0, 0, 0, 0); tl.setSpacing(0)
    t = QLabel(T(title)); t.setObjectName("dialogheadtitle"); tl.addWidget(t)
    if sub:
        s = QLabel(T(sub)); s.setObjectName("dialogheadsub"); tl.addWidget(s)
    h.addLayout(tl, 1); return f


def icon_btn(text, fn, ic, c1, c2, tip="", perm=None, primary=False, size=20):
    """زر بشارة أيقونة زجاجية بدل الإيموجي النصي بأول العنوان (طلب المستخدم المباشر: نظام أيقونات
    موحّد لكل الأزرار — طباعة/تصدير/استيراد/تعديل/حذف/تفعيل...)."""
    b = QPushButton(T(text)); b.clicked.connect(lambda *_: fn()); b.setProperty("perm", perm); b.setProperty("role", _role(text))
    b.setCursor(Qt.PointingHandCursor); b.setIcon(theme.lux(ic, size)); b.setIconSize(QSize(size, size))
    if primary:
        b.setObjectName("primary")
    if tip:
        b.setToolTip(tip)
    return b


class ActionTile(QPushButton):
    """زر كبير: أيقونة ملوّنة فوق النص. يبقى QPushButton فتنطبق عليه الصلاحيات."""
    def __init__(self, text, ic, primary=False, danger=False):
        super().__init__(T(text)); self.ic, self.primary, self.danger = ic, primary, danger
        self.setFixedSize(112, 72); self.setCursor(Qt.PointingHandCursor); self.setToolTip(T(text)); self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2); over = self.underMouse() and self.isEnabled()
        accent = QColor("#E11D48" if self.danger else "#2563EB" if self.primary else theme.ICON_COLORS.get(self.ic, theme.BLUE)[1])
        if not self.isEnabled():
            accent = QColor("#94A3B8")
        fill = QColor(accent); fill.setAlpha(255 if self.primary else 55 if self.isDown() else 38 if over else 16)
        edge = QColor(accent); edge.setAlpha(255 if over else 110)
        p.setPen(Qt.NoPen); p.setBrush(QColor("#FFFFFF")); p.drawRoundedRect(r, 14, 14)
        p.setPen(edge); p.setBrush(fill); p.drawRoundedRect(r, 14, 14)
        p.drawPixmap(QRectF(r.center().x() - 17, r.top() + 6, 34, 34).toRect(), theme.lux(self.ic, 34).pixmap(68, 68))
        f = QFont(self.font()); f.setBold(True); f.setPointSizeF(8.5); p.setFont(f)
        p.setPen(QColor("#FFFFFF" if self.primary else "#1E293B"))
        p.drawText(QRectF(r.x() + 3, r.top() + 43, r.width() - 6, r.height() - 44), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.text())
        p.end()


def action_tile(text, fn, ic, tip="", perm=None, primary=False):
    b = ActionTile(text, ic, primary, "حذف" in text); b.clicked.connect(lambda *_: fn()); b.setProperty("perm", perm)
    if tip:
        b.setToolTip(tip)
    return b


class RecordCard(QPushButton):
    """بطاقة قسم/وردية: أيقونة + اسم + تفاصيل، بشريط لون جانبي."""
    def __init__(self, ic, title, lines, color=""):
        super().__init__(); self.ic, self.title, self.lines, self.color = ic, title, lines, color or "#C9A557"
        self.setCheckable(True); self.setAutoExclusive(True); self.setMinimumWidth(230); self.setFixedHeight(76 + 20 * len(lines))
        self.setCursor(Qt.PointingHandCursor); self.setAccessibleName(title); self.double = lambda: None

    def mouseDoubleClickEvent(self, e):
        self.double()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3); on = self.isChecked()
        p.setPen(QPen(QColor("#2563EB" if on else "#C7D7FE"), 3 if on else 1)); p.setBrush(QColor("#EFF6FF" if on else "#FFFFFF")); p.drawRoundedRect(r, 16, 16)
        p.setPen(Qt.NoPen); p.setBrush(QColor(self.color)); p.drawRoundedRect(QRectF(r.right() - 12, r.top() + 12, 6, r.height() - 24), 3, 3)
        p.drawPixmap(QRectF(r.right() - 70, r.top() + 12, 46, 46).toRect(), theme.lux(self.ic, 46).pixmap(92, 92))
        f = QFont(self.font()); f.setBold(True); f.setPointSizeF(12); p.setFont(f); p.setPen(QColor("#1E3A8A"))
        p.drawText(QRectF(r.x() + 12, r.top() + 12, r.width() - 92, 46), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter | Qt.TextWordWrap, self.title)
        f.setBold(False); f.setPointSizeF(9); p.setFont(f); p.setPen(QColor("#475569"))
        for i, line in enumerate(self.lines):
            p.drawText(QRectF(r.x() + 12, r.top() + 62 + 20 * i, r.width() - 36, 20), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter, line)
        p.end()


class _Worker(QThread):
    done = Signal(object, object)

    def __init__(self, fn):
        super().__init__(); self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn(), None)
        except Exception as e:
            self.done.emit(None, e)


def run_bg(owner, fn, cb):
    """ينفّذ fn في خيط ثم يستدعي cb(result, error) في الواجهة."""
    if SYNC:
        try:
            r, e = fn(), None
        except Exception as ex:
            r, e = None, ex
        return cb(r, e)
    w = _Worker(fn); owner.__dict__.setdefault("_ws", []).append(w)

    def fin(r, e):
        owner._ws.remove(w); QApplication_restore(); cb(r, e)
    w.done.connect(fin); QApplication_busy(); w.start()


def QApplication_busy():
    from PySide6.QtWidgets import QApplication
    QApplication.setOverrideCursor(Qt.BusyCursor)


def QApplication_restore():
    from PySide6.QtWidgets import QApplication
    QApplication.restoreOverrideCursor()


# ------------------------------------------------------------------ تصدير
def _table_html(title, headers, rows):
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;")
    img, cname = _company_brand_html()
    # لون رؤوس التقارير المطبوعة صار بنفسجي-كهربائي (#2563EB) بدل الكحلي القديم (#1B3D5C) ليطابق هوية
    # AUREX HR PRO الحقيقية حتى بالمستندات المطبوعة/PDF، مش بس شاشة البرنامج.
    head = "<table width='100%%' style='margin-bottom:4px'><tr><td>%s</td><td align='right'><h2 style='color:#2563EB;margin:0'>%s</h2></td></tr></table>" % (img, esc(cname)) if (img or cname) else ""
    html = "<html dir='rtl'><body style='font-family:Segoe UI;font-size:9pt'>%s<h2 style='color:#2563EB'>%s</h2><p>%s &mdash; Osama Zidan IT &amp; Communication Technology</p>" % (head, esc(title), datetime.now().strftime("%Y-%m-%d %H:%M"))
    html += "<table border='1' cellspacing='0' cellpadding='4' width='100%'><tr style='background:#2563EB;color:white'>" + "".join("<th>%s</th>" % esc(h) for h in headers) + "</tr>"
    for r in rows:
        html += "<tr>" + "".join("<td align='center'>%s</td>" % esc(c) for c in r) + "</tr>"
    return html + "</table></body></html>"


def save_pdf(path, title, headers, rows):
    doc = QTextDocument(); doc.setHtml(_table_html(title, headers, rows))
    w = QPdfWriter(path); w.setPageSize(QPageSize(QPageSize.A4)); w.setPageOrientation(QPageLayout.Landscape if len(headers) > 7 else QPageLayout.Portrait)
    doc.print_(w)


def print_table(parent, title, headers, rows):
    """طباعة مباشرة لطابعة حقيقية (بدل حفظ PDF) — زر "🖨 طباعة" المنفصل الذي طلبه المستخدم."""
    if hasattr(parent, "can") and not parent.can("export"):
        return say(parent, "ليس لديك صلاحية الطباعة.", True, "صلاحيات")
    if not rows:
        return say(parent, "لا يوجد بيانات للطباعة.", True)
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    doc = QTextDocument(); doc.setHtml(_table_html(title, headers, rows))
    pr = QPrinter(QPrinter.HighResolution); pr.setPageOrientation(QPageLayout.Landscape if len(headers) > 7 else QPageLayout.Portrait)
    dlg = QPrintDialog(pr, parent)
    if dlg.exec() == QPrintDialog.Accepted:
        doc.print_(pr)


def export_pdf(parent, title, headers, rows, name="report"):
    """زر "📄 PDF" منفصل: يحفظ مباشرة بصيغة PDF بلا اختيار صيغة إضافي."""
    if hasattr(parent, "can") and not parent.can("export"):
        return say(parent, "ليس لديك صلاحية التصدير.", True, "صلاحيات")
    if not rows:
        return say(parent, "لا يوجد بيانات للتصدير.", True)
    path, _ = QFileDialog.getSaveFileName(parent, "تصدير PDF", name, "PDF (*.pdf)")
    if not path:
        return None
    try:
        path = path if path.lower().endswith(".pdf") else path + ".pdf"; save_pdf(path, title, headers, rows)
    except Exception as e:
        return say(parent, "تعذّر التصدير: %s" % e, True)
    say(parent, "تم الحفظ:\n%s" % path); return path


def export_xlsx(parent, title, headers, rows, name="report"):
    """زر "📊 Excel" منفصل: يحفظ مباشرة بصيغة Excel بلا اختيار صيغة إضافي."""
    if hasattr(parent, "can") and not parent.can("export"):
        return say(parent, "ليس لديك صلاحية التصدير.", True, "صلاحيات")
    if not rows:
        return say(parent, "لا يوجد بيانات للتصدير.", True)
    path, _ = QFileDialog.getSaveFileName(parent, "تصدير Excel", name, "Excel (*.xlsx)")
    if not path:
        return None
    try:
        path = path if path.lower().endswith(".xlsx") else path + ".xlsx"; export.to_xlsx(path, headers, rows, title)
    except Exception as e:
        return say(parent, "تعذّر التصدير: %s" % e, True)
    say(parent, "تم الحفظ:\n%s" % path); return path


def export_table(parent, title, headers, rows, name="report"):
    """زر تصدير موحّد (صيغة واحدة تُختار من مربع الحفظ) — ما زال مستعملاً بأماكن لا تحتاج أزرار منفصلة."""
    if hasattr(parent, "can") and not parent.can("export"):
        say(parent, "ليس لديك صلاحية التصدير.", True, "صلاحيات"); return None
    path, flt = QFileDialog.getSaveFileName(parent, "تصدير", name, "Excel (*.xlsx);;PDF (*.pdf);;CSV (*.csv)")
    if not path:
        return None
    try:
        low = path.lower()
        if low.endswith(".pdf") or "PDF" in flt and "." not in os.path.basename(path):
            path = path if low.endswith(".pdf") else path + ".pdf"; save_pdf(path, title, headers, rows)
        elif low.endswith(".csv"):
            export.to_csv(path, headers, rows)
        else:
            path = path if low.endswith(".xlsx") else path + ".xlsx"; export.to_xlsx(path, headers, rows, title)
    except Exception as e:
        say(parent, "تعذّر التصدير: %s" % e, True); return None
    say(parent, "تم الحفظ:\n%s" % path); return path


# ------------------------------------------------------------------ الصفحة الأم
class Page(QWidget):
    """صفحة قسم: تعرف صلاحيات المستخدم (can) وتسجّل في سجل التدقيق (log)."""
    def __init__(self, repo, lc, title, hint=""):
        super().__init__()
        self.repo, self.lc = repo, lc
        self.can = lambda key: True; self.username = ""; self.setObjectName("page")
        self.v = QVBoxLayout(self); self.v.setSpacing(10); self._head = head(title, hint); self.v.addWidget(self._head)

    def set_icon(self, ic, c1, c2, size=46):
        """يملأ شارة الأيقونة برأس الصفحة (تُستدعى من MainWindow عند إنشاء كل صفحة، بألوان/أيقونة
        SECTIONS[key] — انظر head() أعلاه)."""
        lbl = self._head._icon_lbl
        lbl.setPixmap(theme.lux(ic, size).pixmap(size, size)); lbl.setFixedSize(size, size); lbl.show()

    def need(self, key):
        if self.can(key):
            return True
        say(self, "ليس لديك صلاحية لهذا الإجراء.", True, "صلاحيات")
        return False

    def log(self, what):
        try:
            self.repo.audit(self.username, what)
        except Exception:
            pass

    def apply_perms(self):
        for b in self.findChildren(QPushButton):
            k = b.property("perm")
            if k:
                b.setEnabled(bool(self.can(k)))
                if not self.can(k):
                    b.setToolTip("لا تملك صلاحية: " + k)

    def refresh(self):
        pass


# ------------------------------------------------------------------ لوحة التحكم
class DashboardPage(Page):
    """بطاقات اليوم (وضع compact يُدمج في الشاشة الرئيسية بلا جداول)."""
    def __init__(self, repo, lc, compact=False, mini=False):
        super().__init__(repo, lc, "لوحة التحكم", "نظرة سريعة على حضور اليوم والأجهزة")
        self.compact = compact
        if compact:
            self.v.itemAt(0).widget().hide()
        # أيقونات مميّزة الشكل لكل حالة حضور (مطابقة لمخطط التصميم المعتمد Main.dc.html): نشطون/حضروا/متأخرون/
        # لم يبصموا بعد/إجازة اليوم/غادروا الدوام — بدل "الأجهزة" اللي صار إلها لوحة مستقلة (_devices_status_panel).
        stats = (("الموظفون النشطون", "#2563EB", "active", "#2563EB", "#2563EB"), ("حضروا اليوم", "#16a34a", "present", "#10b981", "#16a34a"),
                 ("متأخرون اليوم", "#ca8a04", "late", "#f59e0b", "#ca8a04"), ("لم يبصموا بعد", "#dc2626", "pending", "#55636F", "#1B3D5C"),
                 ("في إجازة اليوم", "#0891b2", "leaveday", "#14b8a6", "#0d9488"), ("غادروا الدوام", "#7c3aed", "checkout", "#2563EB", "#2563EB"))
        self.c = [chip(t, a, ic) if compact else card(0, t, a) for t, a, ic, c1, c2 in stats]
        if compact:
            self.v.setContentsMargins(0, 0, 0, 0)
        # ملاحظة: هذه اللوحة (compact=True) تُستخدم الآن مباشرة بالصفحة الرئيسية العريضة فقط (مو بدرج جانبي
        # ضيّق)، فصف أفقي واحد مطابق للتصميم المعتمد (Main-Final.dc.html / المرجع الأخير) هو الصحيح هنا.
        g = QHBoxLayout(); g.setSpacing(6 if mini else 8); [g.addWidget(c) for c in self.c]; self.v.addLayout(g)
        # بطاقات "حضروا اليوم/متأخرون/لم يبصموا بعد/في إجازة اليوم" قابلة للضغط: تفتح قائمة بالموظفين
        # المعنيين بالاسم والوقت (طلب المستخدم). "الموظفون النشطون" و"الأجهزة" تبقيان بلا ضغط (أرقام إجمالية
        # بلا تفصيل زمني له معنى هون).
        self.drill_kind = {1: "present", 2: "late", 3: "absent", 4: "onleave"}
        for i, kind in self.drill_kind.items():
            c = self.c[i]; c.setCursor(Qt.PointingHandCursor); c.setToolTip("اضغط لعرض التفاصيل")
            c.mousePressEvent = (lambda ev, k=kind: self._drill(k))
        if not compact:
            row = QHBoxLayout()
            left = QVBoxLayout(); left.addWidget(QLabel("<b>آخر البصمات</b>")); self.t = make_table(["الموظف", "الوقت", "الجهاز"]); left.addWidget(self.t)
            right = QVBoxLayout(); right.addWidget(QLabel("<b>حالة الأجهزة</b>")); self.d = make_table(["الجهاز", "العنوان", "آخر سحب"], False); self.d.horizontalHeader().setStretchLastSection(True); right.addWidget(self.d)
            row.addLayout(left, 3); row.addLayout(right, 2); self.v.addLayout(row, 1)
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh); self.timer.start(30000)

    def refresh(self):
        r = self.repo; emps = r.employees(); today = date.today()
        shifts = {s["id"]: s for s in r.shifts()}; dflt = next((s for s in shifts.values() if s["active"]), None); pats = {p["id"]: p for p in r.patterns()}
        first = {}; last = {}
        for p in r.punches(today.isoformat() + " 00:00:00", (today + timedelta(days=1)).isoformat() + " 00:00:00"):
            first.setdefault(p["code"], p["ts"]); last[p["code"]] = p["ts"]
        lm = r.leave_map(); late = absent = onleave = 0
        # صفوف التفصيل لبطاقات "حضروا/متأخرون/لم يبصموا/إجازة" (تُفتح بالضغط على البطاقة).
        self.rows = {"present": [], "late": [], "absent": [], "onleave": []}
        for e in emps:
            sh = A.resolver(e, shifts, pats, dflt)(today)
            name = e["name"]
            if e["code"] in first:
                t0 = datetime.strptime(first[e["code"]][:19], A.FMT)
                t_disp = t0.strftime("%H:%M")
                self.rows["present"].append((name, t_disp))
                if A.day_row(today, sh, [t0, t0 + timedelta(minutes=5)])["late"]:
                    late += 1; self.rows["late"].append((name, t_disp))
            elif e["id"] in lm and today.isoformat() in lm[e["id"]]:
                onleave += 1
                kind = lm[e["id"]][today.isoformat()][0]
                self.rows["onleave"].append((name, r.LEAVE_KINDS.get(kind, (kind, True))[0]))
            elif sh is not None and not A.is_weekend(today, sh):
                absent += 1; self.rows["absent"].append((name, "—"))
        present = len(self.rows["present"])
        # "غادروا الدوام": كل موظف حاضر عنده أكثر من بصمة اليوم (بصمة دخول وأخرى خروج بوقت مختلف).
        left_today = sum(1 for code, t0 in first.items() if last.get(code) != t0)
        for c, v in zip(self.c, (len(emps), present, late, absent, onleave, left_today)):
            c.big.setText(str(v))
        if self.compact:
            return
        devs = r.devices()
        names = {e["code"]: e["name"] for e in emps}; dn = {d["id"]: d["name"] for d in devs}
        fill(self.t, [(names.get(p["code"], p["code"]), p["ts"], dn.get(p["device_id"], "يدوي")) for p in r.recent_punches(12)])
        fill(self.d, [(d["name"], "%s:%s" % (d["ip"], d["port"]), d["last_sync"] or "لم يُسحب بعد") for d in devs])

    def _drill(self, kind):
        """نافذة التفصيل عند الضغط على إحدى بطاقات (حضروا/متأخرون/لم يبصموا/إجازة اليوم): اسم الموظف ووقته."""
        titles = {"present": "حضروا اليوم", "late": "متأخرون اليوم", "absent": "لم يبصموا بعد اليوم", "onleave": "في إجازة اليوم"}
        col2 = {"present": "وقت الحضور", "late": "وقت الحضور", "absent": "الحالة", "onleave": "نوع الإجازة"}
        rows = getattr(self, "rows", {}).get(kind, [])
        d = QDialog(self); d.setWindowTitle(titles[kind]); fit_window(d, 420, 480, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(d); v.addWidget(dialog_header(titles[kind], "customers", "#2563EB", "#DBEAFE", "%d" % len(rows)))
        t = make_table(["الموظف", col2[kind]]); fill(t, rows); v.addWidget(t)
        btns = QHBoxLayout(); exp = icon_btn("تصدير", lambda: export_table(d, titles[kind], ["الموظف", col2[kind]], rows, kind), "download", "#10b981", "#0ea5e9")
        close = QPushButton("إغلاق"); close.clicked.connect(d.accept)
        btns.addWidget(exp); btns.addStretch(); btns.addWidget(close); v.addLayout(btns)
        d.exec()


# ------------------------------------------------------------------ الموظفون
class EmployeeDialog(QDialog):
    METHODS = (("finger", "بصمة إصبع"), ("palm", "بصمة كف"), ("password", "كلمة مرور"), ("card", "بطاقة"), ("face", "وجه"))

    def __init__(self, repo, emp=None, can_salary=True):
        super().__init__()
        self.repo, self.emp, self.can_salary = repo, emp, can_salary
        self.setWindowTitle(T("بيانات الموظف") if emp else T("موظف جديد")); fit_window(self, 560, 520, margin=24, min_w=0, min_h=0)
        e = emp or {}
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(dialog_header(T("بيانات الموظف") if emp else T("موظف جديد"), "emp", "#2563EB", "#DBEAFE",
                                   T("الملفات والرواتب")))
        body = QWidget(); bv = QVBoxLayout(body); bv.setContentsMargins(16, 14, 16, 14); v.addWidget(body, 1)
        tabs = QTabWidget(); bv.addWidget(tabs)
        g = lambda k: str(e.get(k, "") if e.get(k) is not None else "")
        self.code, self.name_ar, self.name_en, self.job, self.hire = QLineEdit(g("code")), QLineEdit(g("name_ar")), QLineEdit(g("name_en")), QLineEdit(g("job_title")), QLineEdit(g("hire_date"))
        self.hire.setPlaceholderText("YYYY-MM-DD")
        # رقم الموظف قابل للتعديل حتى لموظف موجود (طلب المستخدم) — لم يعد مقفولاً بعد أول حفظ. التحقق من
        # عدم التكرار يتم بـ repo.update_employee_code() عند الحفظ (انظر save() أدناه).
        if emp is not None:
            self.code.setToolTip("رقم الموظف هو نفسه كود البصمة بجهاز الحضور — تأكد أن الرقم الجديد مطابق لما سُجِّل بالجهاز قبل حفظ التعديل.")
        self.dept, self.shift = QComboBox(), QComboBox()
        self.pat = QComboBox(); self.pat.addItem("— بلا تناوب (وردية ثابتة) —", None); [self.pat.addItem(x["name"], x["id"]) for x in repo.patterns()]
        self.pat_start = QDateEdit(QDate.fromString(g("pattern_start") or QDate.currentDate().toString("yyyy-MM-dd"), "yyyy-MM-dd")); self.pat_start.setCalendarPopup(True); self.pat_start.setDisplayFormat("yyyy-MM-dd")
        self.dept.addItem("— بلا قسم —", None); [self.dept.addItem(d["name_ar"], d["id"]) for d in repo.departments()]
        self.shift.addItem("— الوردية الافتراضية —", None); [self.shift.addItem(s["name"], s["id"]) for s in repo.shifts()]
        for cb, key in ((self.dept, "dept_id"), (self.shift, "shift_id"), (self.pat, "pattern_id")):
            cb.setCurrentIndex(max(cb.findData(e.get(key)), 0))
        self.active = QCheckBox("موظف نشط"); self.active.setChecked(bool(e.get("active", 1)))
        t1 = QWidget(); f = rtl_form(QFormLayout(t1))
        for lbl, w in (("رقم الموظف", self.code), ("الاسم بالعربي", self.name_ar), ("الاسم بالإنجليزي", self.name_en), ("المسمى الوظيفي", self.job), ("القسم", self.dept),
                       ("الوردية الثابتة", self.shift), ("نظام التناوب", self.pat), ("بداية دورة التناوب (أول يوم من الدورة)", self.pat_start), ("تاريخ التعيين", self.hire), ("", self.active)):
            f.addRow(lbl, w)
        tabs.addTab(t1, "الأساسية")
        self.phone, self.nid, self.email, self.notes = QLineEdit(g("phone")), QLineEdit(g("national_id")), QLineEdit(g("email")), QPlainTextEdit(g("notes"))
        t2 = QWidget(); f = rtl_form(QFormLayout(t2))
        for lbl, w in (("الهاتف (مشفّر)", self.phone), ("رقم الهوية (مشفّر)", self.nid), ("البريد (مشفّر)", self.email), ("ملاحظات", self.notes)):
            f.addRow(lbl, w)
        tabs.addTab(t2, "الشخصية")

        # بيانات شخصية/عائلية/تعليمية موسّعة — "مربع باين بكل شيء محدّد" حسب طلب المستخدم: كل مجموعة
        # بصندوق (QGroupBox) له عنوان وحدود ظاهرة، تماماً متل تبويبات "البيانات الاساسية" بالبرنامج المرجعي.
        self.marital = QComboBox(); [self.marital.addItem(x, x) for x in ("أعزب", "متزوج", "مطلّق", "أرمل")]
        self.marital.setCurrentIndex(max(self.marital.findData(g("marital_status") or "أعزب"), 0))
        self.kids, self.deps, self.wives = QSpinBox(), QSpinBox(), QSpinBox()
        for sp, k in ((self.kids, "kids_count"), (self.deps, "dependents_count"), (self.wives, "wives_count")):
            sp.setMaximum(50); sp.setValue(int(e.get(k) or 0))
        self.edu, self.major, self.religion = QLineEdit(g("education")), QLineEdit(g("major")), QLineEdit(g("religion"))
        self.nationality, self.birth_place, self.passport = QLineEdit(g("nationality")), QLineEdit(g("birth_place")), QLineEdit(g("passport_no"))
        t2b = QWidget(); v2b = QVBoxLayout(t2b)
        gb1 = QGroupBox(T("الحالة الاجتماعية والعائلة")); f1 = rtl_form(QFormLayout(gb1))
        for lbl, w in (("الحالة الاجتماعية", self.marital), ("عدد الأبناء", self.kids), ("عدد المعالين", self.deps), ("عدد الزوجات", self.wives)):
            f1.addRow(lbl, w)
        gb2 = QGroupBox(T("التعليم والهوية")); f2 = rtl_form(QFormLayout(gb2))
        for lbl, w in (("المؤهل العلمي", self.edu), ("التخصص", self.major), ("الديانة", self.religion), ("الجنسية", self.nationality), ("مكان الميلاد", self.birth_place), ("رقم جواز السفر", self.passport)):
            f2.addRow(lbl, w)
        v2b.addWidget(gb1); v2b.addWidget(gb2); v2b.addStretch()
        tabs.addTab(t2b, "الحالة الاجتماعية والتعليم")

        self.gov, self.region, self.addr = QLineEdit(g("governorate")), QLineEdit(g("region")), QLineEdit(g("address"))
        self.em_name, self.em_rel, self.em_phone = QLineEdit(g("emergency_name")), QLineEdit(g("emergency_relation")), QLineEdit(g("emergency_phone"))
        t2c = QWidget(); v2c = QVBoxLayout(t2c)
        gb3 = QGroupBox(T("العنوان")); f3 = rtl_form(QFormLayout(gb3))
        for lbl, w in (("المحافظة", self.gov), ("المنطقة", self.region), ("العنوان التفصيلي", self.addr)):
            f3.addRow(lbl, w)
        gb4 = QGroupBox(T("جهة اتصال الطوارئ")); f4 = rtl_form(QFormLayout(gb4))
        for lbl, w in (("الاسم", self.em_name), ("صلة القرابة", self.em_rel), ("رقم الهاتف", self.em_phone)):
            f4.addRow(lbl, w)
        v2c.addWidget(gb3); v2c.addWidget(gb4); v2c.addStretch()
        tabs.addTab(t2c, "العنوان وجهة الطوارئ")

        self.jcat, self.lastprom = QLineEdit(g("job_category")), QLineEdit(g("last_promotion"))
        self.apptype = QComboBox(); [self.apptype.addItem(x, x) for x in ("دائم", "مؤقت", "تحت التجربة")]
        self.apptype.setCurrentIndex(max(self.apptype.findData(g("appoint_type") or "دائم"), 0))
        self.prevjob, self.prevemp = QLineEdit(g("prev_job")), QLineEdit(g("prev_employer"))
        t2d = QWidget(); v2d = QVBoxLayout(t2d)
        gb5 = QGroupBox(T("بيانات وظيفية إضافية")); f5 = rtl_form(QFormLayout(gb5))
        for lbl, w in (("التصنيف الوظيفي", self.jcat), ("نوع التعيين", self.apptype), ("تاريخ آخر ترقية", self.lastprom), ("المهنة السابقة", self.prevjob), ("جهة العمل السابقة", self.prevemp)):
            f5.addRow(lbl, w)
        v2d.addWidget(gb5)
        self.iqama_exp, self.passport_exp, self.contract_end = QLineEdit(g("iqama_exp")), QLineEdit(g("passport_exp")), QLineEdit(g("contract_end"))
        for w in (self.iqama_exp, self.passport_exp, self.contract_end):
            w.setPlaceholderText("YYYY-MM-DD")
        gb6 = QGroupBox(T("تواريخ انتهاء (لتنبيهات صفحة متابعة الموظفين)")); f6 = rtl_form(QFormLayout(gb6))
        for lbl, w in (("انتهاء الإقامة", self.iqama_exp), ("انتهاء جواز السفر", self.passport_exp), ("نهاية العقد", self.contract_end)):
            f6.addRow(lbl, w)
        v2d.addWidget(gb6); v2d.addStretch()
        tabs.addTab(t2d, "وظيفية إضافية")
        self.stype = QComboBox(); self.stype.addItem("بالساعة", "hourly"); self.stype.addItem("شهري ثابت", "monthly"); self.stype.setCurrentIndex(0 if e.get("salary_type", "hourly") == "hourly" else 1)
        self.rate, self.base, self.allow, self.otr = QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox()
        for w, k in ((self.rate, "hourly_rate"), (self.base, "base_salary"), (self.allow, "allowances"), (self.otr, "ot_rate")):
            w.setMaximum(10 ** 7); w.setDecimals(2); w.setValue(float(e.get(k) or 0))
        t3 = QWidget(); f = rtl_form(QFormLayout(t3))
        for lbl, w in (("نوع الراتب", self.stype), ("أجر الساعة", self.rate), ("الراتب الأساسي الشهري", self.base), ("بدلات ثابتة شهرية", self.allow), ("سعر ساعة الإضافي (0 = الأجر × معامل الوردية)", self.otr)):
            f.addRow(lbl, w)
        f.addRow(QLabel("الأجور مشفّرة داخل قاعدة البيانات."))
        if can_salary:
            tabs.addTab(t3, "الراتب")

        # بيانات البنك (مشفّرة كالهاتف/الهوية) — طلب المستخدم المباشر: "بدنا نضيف موضوع البنك، بيانات
        # البنك وعنوان البنك". تظهر مع تبويب الراتب (نفس صلاحية الحساسية المالية).
        self.bank_name, self.bank_acc, self.bank_iban, self.bank_addr = QLineEdit(g("bank_name")), QLineEdit(g("bank_account")), QLineEdit(g("bank_iban")), QLineEdit(g("bank_address"))
        t3b = QWidget(); f3b = rtl_form(QFormLayout(t3b))
        for lbl, w in (("اسم البنك", self.bank_name), ("رقم الحساب", self.bank_acc), ("رقم الآيبان (IBAN)", self.bank_iban), ("عنوان البنك / الفرع", self.bank_addr)):
            f3b.addRow(lbl, w)
        f3b.addRow(QLabel("بيانات البنك مشفّرة داخل قاعدة البيانات."))
        if can_salary:
            tabs.addTab(t3b, "البنك")

        # صورة شخصية + صورة الهوية (Base64 بقاعدة البيانات) — طلب المستخدم المباشر: "نضيف صورة شخصية لكل
        # موظف إذا وجدت، وسحب صورة الهوية كمان يكون خيار صورة".
        self._photo_b64, self._id_b64 = g("photo_b64"), g("id_photo_b64")
        t_ph = QWidget(); v_ph = QHBoxLayout(t_ph)

        def photo_block(title, get_b64, set_b64):
            box = QGroupBox(T(title)); bv = QVBoxLayout(box)
            prev = QLabel(); prev.setFixedSize(140, 140); prev.setAlignment(Qt.AlignCenter)
            prev.setStyleSheet("border:1px solid #cbd5e1;border-radius:8px;background:#f8fafc")

            def refresh_prev():
                data = get_b64()
                if data:
                    pm = QPixmap(); pm.loadFromData(base64.b64decode(data))
                    prev.setPixmap(pm.scaled(136, 136, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                else:
                    prev.clear(); prev.setText(T("لا توجد صورة"))
            refresh_prev()

            def pick():
                path, _ = QFileDialog.getOpenFileName(self, T("اختر صورة"), "", "Images (*.png *.jpg *.jpeg)")
                if not path:
                    return
                pm = QPixmap(path)
                if pm.isNull():
                    return say(self, "تعذّر فتح هذه الصورة", True)
                from PySide6.QtCore import QByteArray, QBuffer
                pm = pm.scaled(800, 800, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                ba = QByteArray(); buf = QBuffer(ba); buf.open(QBuffer.WriteOnly); pm.save(buf, "JPEG", 85)
                set_b64(base64.b64encode(bytes(ba)).decode("ascii")); refresh_prev()

            def clear():
                set_b64(""); refresh_prev()
            bv.addWidget(prev, 0, Qt.AlignCenter)
            r = QHBoxLayout(); r.addWidget(btn("📷 رفع صورة", pick)); r.addWidget(btn("🗑 حذف", clear)); bv.addLayout(r)
            return box
        v_ph.addWidget(photo_block("الصورة الشخصية", lambda: self._photo_b64, lambda v: setattr(self, "_photo_b64", v)))
        v_ph.addWidget(photo_block("صورة الهوية", lambda: self._id_b64, lambda v: setattr(self, "_id_b64", v)))
        tabs.addTab(t_ph, "الصور")
        self.card, self.uid = QLineEdit(g("card_no")), QSpinBox(); self.uid.setMaximum(65535); self.uid.setValue(int(e.get("device_uid") or 0))
        have = set((e.get("auth_methods") or "finger,palm,password,card,face").split(","))
        self.meth = {k: QCheckBox(t) for k, t in self.METHODS}; [self.meth[k].setChecked(k in have) for k in self.meth]
        t4 = QWidget(); f = rtl_form(QFormLayout(t4)); f.addRow("رقم البطاقة", self.card); f.addRow("رقم المستخدم على الجهاز (UID)", self.uid)
        for k in self.meth:
            f.addRow("", self.meth[k])
        f.addRow(QLabel("البصمات نفسها (إصبع/كف/وجه) تُسجَّل على الجهاز مباشرة، والبرنامج يرسل الرقم والاسم والبطاقة."))
        tabs.addTab(t4, "البصمة")

        # تسجيل الدخول عبر الجوال: رمز شخصي (PIN) يستعمله الموظف لربط جواله بصفحة /checkin — يُحفظ فوراً
        # (لا ينتظر زر الحفظ العام) لأنه إجراء مستقل بحساسية أمنية (قاعدة الأمان: فصل التفويض عن حفظ البيانات).
        if emp is not None:
            t5 = QWidget(); v5 = QVBoxLayout(t5)
            gb7 = QGroupBox(T("تسجيل الدخول عبر الجوال"))
            f7 = rtl_form(QFormLayout(gb7))
            has_pin = bool(e.get("pin_hash"))
            f7.addRow(QLabel(T("الحالة: ") + (T("رمز شخصي مُفعَّل ✓") if has_pin else T("لا يوجد رمز شخصي بعد"))))
            self.pin_new = QLineEdit(); self.pin_new.setPlaceholderText("4 إلى 8 أرقام"); self.pin_new.setMaxLength(8)
            f7.addRow(T("رمز شخصي جديد"), self.pin_new)
            row = QHBoxLayout()
            btn_set = QPushButton(T("تعيين / تحديث الرمز")); btn_set.clicked.connect(self._set_pin)
            btn_clear = QPushButton(T("إلغاء الرمز")); btn_clear.clicked.connect(self._clear_pin)
            row.addWidget(btn_set); row.addWidget(btn_clear)
            f7.addRow(row)
            f7.addRow(QLabel(T("يفتح الموظف صفحة تسجيل الحضور من جواله بإدخال رقمه الوظيفي وهذا الرمز، ثم يفتح القفل ببصمة جهازه (الوجه/الإصبع).")))
            v5.addWidget(gb7); v5.addStretch()
            tabs.addTab(t5, "جوال الحضور")
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.save); bb.rejected.connect(self.reject); bv.addWidget(bb)

    def save(self):
        hd = self.hire.text().strip()
        if hd:
            try:
                datetime.strptime(hd, "%Y-%m-%d")
            except ValueError:
                return say(self, "تاريخ التعيين يجب أن يكون بصيغة YYYY-MM-DD", True)
        exp_fields = (("الإقامة", self.iqama_exp), ("جواز السفر", self.passport_exp), ("العقد", self.contract_end))
        for lbl, w in exp_fields:
            t = w.text().strip()
            if t:
                try:
                    datetime.strptime(t, "%Y-%m-%d")
                except ValueError:
                    return say(self, "تاريخ انتهاء %s يجب أن يكون بصيغة YYYY-MM-DD" % lbl, True)
        d = dict(name_ar=self.name_ar.text().strip(), name_en=self.name_en.text().strip(), job_title=self.job.text().strip(), phone=self.phone.text().strip(),
                 national_id=self.nid.text().strip(), email=self.email.text().strip(), notes=self.notes.toPlainText(), hire_date=hd,
                 dept_id=self.dept.currentData(), shift_id=self.shift.currentData(), salary_type=self.stype.currentData(), hourly_rate=self.rate.value(),
                 base_salary=self.base.value(), allowances=self.allow.value(), ot_rate=self.otr.value(), pattern_id=self.pat.currentData(),
                 pattern_start=self.pat_start.date().toString("yyyy-MM-dd") if self.pat.currentData() else "", card_no=self.card.text().strip(), device_uid=self.uid.value(),
                 auth_methods=",".join(k for k, c in self.meth.items() if c.isChecked()), active=1 if self.active.isChecked() else 0,
                 marital_status=self.marital.currentData(), kids_count=self.kids.value(), dependents_count=self.deps.value(), wives_count=self.wives.value(),
                 education=self.edu.text().strip(), major=self.major.text().strip(), religion=self.religion.text().strip(), nationality=self.nationality.text().strip(),
                 birth_place=self.birth_place.text().strip(), passport_no=self.passport.text().strip(), governorate=self.gov.text().strip(), region=self.region.text().strip(),
                 address=self.addr.text().strip(), emergency_name=self.em_name.text().strip(), emergency_relation=self.em_rel.text().strip(), emergency_phone=self.em_phone.text().strip(),
                 job_category=self.jcat.text().strip(), last_promotion=self.lastprom.text().strip(), prev_job=self.prevjob.text().strip(), prev_employer=self.prevemp.text().strip(),
                 appoint_type=self.apptype.currentData(), iqama_exp=self.iqama_exp.text().strip(), passport_exp=self.passport_exp.text().strip(),
                 contract_end=self.contract_end.text().strip(), bank_name=self.bank_name.text().strip(), bank_account=self.bank_acc.text().strip(),
                 bank_iban=self.bank_iban.text().strip(), bank_address=self.bank_addr.text().strip(), photo_b64=self._photo_b64, id_photo_b64=self._id_b64)
        if not self.can_salary:                      # بلا صلاحية الأجور: لا نغيّرها
            for k in ("hourly_rate", "base_salary", "allowances", "ot_rate", "salary_type", "bank_name", "bank_account", "bank_iban", "bank_address"):
                d.pop(k, None)
        try:
            if self.emp:
                new_code = self.code.text().strip()
                if new_code and new_code != self.emp["code"]:
                    self.repo.update_employee_code(self.emp["id"], new_code)
                self.repo.update_employee(self.emp["id"], **d)
            else:
                self.repo.add_employee(code=self.code.text(), **d)
        except ValueError as ex:
            return say(self, str(ex), True)
        self.accept()

    def _set_pin(self):
        pin = self.pin_new.text().strip()
        try:
            self.repo.set_employee_pin(self.emp["id"], pin)
        except ValueError as ex:
            return say(self, str(ex), True)
        self.pin_new.clear()
        say(self, "تم تعيين الرمز الشخصي. أبلغ الموظف به ليدخله عند ربط جواله لأول مرة.")

    def _clear_pin(self):
        if not ask(self, "سيتعطّل تسجيل الدخول عبر الجوال لهذا الموظف حتى تُعيَّن له رمز جديد. متابعة؟"):
            return
        self.repo.clear_employee_pin(self.emp["id"])
        say(self, "تم إلغاء الرمز الشخصي.")


class EmployeeCardDialog(QDialog):
    """بطاقة موظف: أيام الدوام، الراتب الأساسي، ساعات بعد الدوام، السلف — لأي شهر.
    سهما التنقل (◀ ▶) بالأعلى يتحركان على نفس قائمة الموظفين المعروضة بفهرس الموظفين (rows) بلا حاجة
    لإغلاق البطاقة والعودة للفهرس ثم فتح موظف آخر — طلب المستخدم المباشر."""
    def __init__(self, repo, emp, can_salary=True, can_devices=False, rows=None, idx=0):
        super().__init__()
        from datetime import date as _d
        from .. import summary
        self.repo, self.emp, self.can_salary, self.can_devices, self.summary = repo, emp, can_salary, can_devices, summary
        self.rows = rows if rows else [emp]; self.idx = idx if 0 <= idx < len(self.rows) else 0
        # عرض 760 كان أصغر من الحد الأدنى الفعلي لصف الأزرار العلوي (سهما التنقل + الشهر + التفاصيل اليومية
        # + سحب من الجهاز + سلفة جديدة مجتمعين) — فكانت Qt تُكبّر النافذة تلقائياً بعد هذا الاستدعاء بلا
        # إعادة توسيط، فيخرج جزء من الصف (غالباً سهم "◀" نفسه الذي أُضيف لهذه الميزة بالذات) خارج حدود
        # الشاشة فعلياً ولا يظهر للمستخدم إطلاقاً. 1040 يكفي الصف كاملاً فلا تُكبّر Qt النافذة بعدها.
        fit_window(self, 1040, 620, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.prev_btn = btn("◀", lambda: self._nav(-1)); self.next_btn = btn("▶", lambda: self._nav(1))
        top.addWidget(self.prev_btn)
        self.avatar = QLabel(); self.avatar.setFixedSize(44, 44); self.avatar.setAlignment(Qt.AlignCenter); top.addWidget(self.avatar)
        self.title_lbl = QLabel(); self.title_lbl.setObjectName("title"); top.addWidget(self.title_lbl, 1)
        top.addWidget(self.next_btn)
        self.m = QComboBox(); n = _d.today(); y, mo = n.year, n.month
        for i in range(18):
            self.m.addItem("%04d-%02d" % (y, mo)); mo -= 1
            if mo == 0:
                y, mo = y - 1, 12
        self.m.currentIndexChanged.connect(self.load); top.addWidget(QLabel("الشهر")); top.addWidget(self.m)
        top.addWidget(btn("📋 تفاصيل الدوام اليومية", self.daily))
        # أيقونة سحب بصمات هذا الموظف تحديداً من الجهاز مباشرة من صفحته الشخصية (طلب المستخدم) — بلا حاجة
        # للذهاب لصفحة الأجهزة. تظهر فقط لمن يملك صلاحية "devices.ops" وعند وجود جهاز واحد على الأقل مسجَّل.
        if can_devices and repo.devices():
            top.addWidget(btn("🔄 سحب من جهاز البصمة", self.pull_device))
        # اختصار إضافة سلفة لهذا الموظف مباشرة من بطاقته (بدل الذهاب لصفحة السلف والقروض) — طلب المستخدم
        if can_salary:
            top.addWidget(btn("➕ سلفة جديدة", self.add_loan))
        v.addLayout(top)
        self.grid = QGridLayout(); self.grid.setSpacing(12); v.addLayout(self.grid, 1)
        self.net = QLabel(); self.net.setObjectName("title"); self.net.setAlignment(Qt.AlignCenter); v.addWidget(self.net)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Close)); bb.rejected.connect(self.reject); bb.button(QDialogButtonBox.Close).clicked.connect(self.accept); v.addWidget(bb)
        self._update_header(); self.load()

    def _update_header(self):
        e = self.emp; fp = e.get("device_uid") or 0
        self.setWindowTitle(T("بطاقة الموظف — %s") % e["name"])
        self.title_lbl.setText("📇 %s  <span style='color:#55636F'>#%s%s</span>" % (e["name"], e["code"], ("  •  بصمة #%d" % fp) if fp else ""))
        photo = e.get("photo_b64") or ""
        if photo:
            pm = QPixmap(); pm.loadFromData(base64.b64decode(photo))
            self.avatar.setPixmap(pm.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.avatar.clear()
        self.prev_btn.setEnabled(self.idx > 0); self.next_btn.setEnabled(self.idx < len(self.rows) - 1)
        self.prev_btn.setToolTip(T("الموظف السابق") if self.idx > 0 else T("هذا أول موظف بالقائمة"))
        self.next_btn.setToolTip(T("الموظف التالي") if self.idx < len(self.rows) - 1 else T("هذا آخر موظف بالقائمة"))

    def _nav(self, step):
        new_idx = self.idx + step
        if not (0 <= new_idx < len(self.rows)):
            return
        self.idx = new_idx; self.emp = self.rows[self.idx]
        self._update_header(); self.load()

    def add_loan(self):
        from .hr_pages import LoanDialog
        if LoanDialog(self.repo, emp_id=self.emp["id"]).exec() == QDialog.Accepted:
            self.load()

    def pull_device(self):
        """سحب بصمات هذا الموظف تحديداً من جهاز البصمة مباشرة (نفس عملية "سحب الحضور" بصفحة الأجهزة،
        لكن مختصرة من صفحته الشخصية بلا حاجة للتنقّل) — طلب المستخدم المباشر."""
        devs = self.repo.devices()
        if not devs:
            return
        if len(devs) == 1:
            dev = devs[0]
        else:
            names = [d["name"] for d in devs]
            name, ok = QInputDialog.getItem(self, T("اختر جهازاً"), T("الجهاز"), names, 0, False)
            if not ok:
                return
            dev = next((d for d in devs if d["name"] == name), devs[0])
        self.setEnabled(False)

        def work():
            return zkdevice.collect(self.repo, dev, 0, None)

        def done(res, err):
            self.setEnabled(True)
            if err:
                return say(self, "تعذّر السحب من الجهاز: %s" % err, True)
            if res.get("door"):
                say(self, "هذا الجهاز مخصَّص لفتح الأبواب فقط (بلا احتساب حضور).", True)
            else:
                say(self, "تم سحب %(new)d بصمة جديدة من %(total)d من جهاز «%(dn)s»" % dict(res, dn=dev["name"]))
            self.load()
        run_bg(self, work, done)

    def daily(self):
        """تفاصيل الدوام يوماً بيوم لهذا الموظف بالشهر المختار (دخول/خروج/ساعات/تأخير/خروج مبكر)، مع سجل
        البصمات الخام مصنَّفاً تلقائياً (دخول/خروج/خروج بإذن ورجوع) — طلب المستخدم المباشر: "يجينا صفحته،
        دواماته طول الشهر، والدخول والخروج والساعات والتأخير والخروج مبكر، خروج بإذن ورجوع"."""
        import calendar
        y, mo = (int(x) for x in self.m.currentText().split("-"))
        a = date(y, mo, 1); b = date(y, mo, calendar.monthrange(y, mo)[1])
        e = self.repo.employee(self.emp["id"])
        shifts = {s["id"]: s for s in self.repo.shifts()}; dflt = next((s for s in shifts.values() if s["active"]), None)
        pats = {p["id"]: p for p in self.repo.patterns()}; fn = A.resolver(e, shifts, pats, dflt)
        punches = [p["ts"] for p in self.repo.punches(a.isoformat() + " 00:00:00", (b + timedelta(days=1)).isoformat() + " 00:00:00") if p["code"] == e["code"]]
        hol = {h["day"]: h["name"] for h in self.repo.holidays()}; lm = self.repo.leave_map().get(self.emp["id"])
        rows, s = A.range_rows(fn, punches, a, b, hol, None, lm)
        d = QDialog(self); d.setWindowTitle(T("تفاصيل الدوام اليومية — %s (%s)") % (e["name"], self.m.currentText())); fit_window(d, 860, 600, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(d)
        v.addWidget(QLabel(T("أيام حضور %d  •  غياب %d  •  تأخير %d يوم  •  الساعات %.2f  •  الإضافي %.2f") % (s["present"], s["absent"], s["late_days"], s["hours"], s["ot"])))
        det_h = ["التاريخ", "اليوم", "الوردية", "دخول", "خروج", "الساعات", "تأخير (د)", "خروج مبكر (د)", "إضافي (س)", "الحالة"]
        tb = make_table(det_h); v.addWidget(tb, 1)
        data = [(r["date"], r["day"], r["shift"], r["first"], r["last"], r["hours"] or "", r["late"] or "", r["early"] or "", r["ot"] or "", r["status"]) for r in rows]
        fill(tb, data, [STATUS_COL.get(r["kind"]) for r in rows])
        v.addWidget(QLabel(T("<b>سجل البصمات</b> (دخول / خروج / خروج بإذن ورجوع)")))
        log = self.repo.punch_log(a.isoformat() + " 00:00:00", (b + timedelta(days=1)).isoformat() + " 00:00:00", self.emp["id"], limit=500)
        kind_ar = {"in": "دخول", "out": "خروج", "midout": "خروج بإذن", "midin": "عودة من إذن", "mid": "حركة إضافية"}
        kind_col = {"in": "#16a34a", "out": "#2563EB", "midout": "#ca8a04", "midin": "#0d9488", "mid": "#ca8a04"}
        logt = make_table(["الوقت", "الحالة"], False); v.addWidget(logt, 1)
        ldata = [(r["ts"], T(kind_ar.get(r["kind"], ""))) for r in log]
        fill(logt, ldata, [kind_col.get(r["kind"]) for r in log])
        bb2 = ar(QDialogButtonBox(QDialogButtonBox.Close)); bb2.rejected.connect(d.reject); bb2.accepted.connect(d.accept); v.addWidget(bb2)
        d.exec()

    @staticmethod
    def tile(ic, c1, c2, title, big, lines):
        from . import theme
        f = QFrame(); f.setObjectName("card"); h = QHBoxLayout(f)
        pm = QLabel(); pm.setPixmap(theme.badge(ic, c1, c2, 64).pixmap(64, 64)); h.addWidget(pm, 0, Qt.AlignTop)
        c = QVBoxLayout(); a = QLabel(title); a.setObjectName("cap"); b = QLabel(big); b.setObjectName("big"); b.setStyleSheet("font-size:26px;color:%s" % c1)
        c.addWidget(a); c.addWidget(b)
        for ln in lines:
            l = QLabel(ln); l.setObjectName("hint"); c.addWidget(l)
        h.addLayout(c, 1); f.big = b; return f

    def load(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        c = self.summary.employee_card(self.repo, self.emp["id"], self.m.currentText())
        if not c:
            return
        hide = lambda x, fmt="%.2f": (fmt % x) if self.can_salary else "—"
        T = self.tile
        cards = [T("cal", "#2563EB", "#DBEAFE", "أيام الدوام", "%d يوم" % c["days_worked"], ["من %d يوم عمل في الشهر" % c["work_days"], "غياب: %d   •   تأخر: %d يوم   •   إجازة: %d" % (c["absent"], c["late_days"], c["leave_days"]), "ساعات العمل: %.2f" % c["hours"]]),
                 T("money", "#10b981", "#22d3ee", "الراتب الأساسي", hide(c["base_due"]), ["الأجر المتفق: %s %s" % (hide(c["contract"]), "للساعة" if c["type"] == "hourly" else "شهرياً"), "بدلات: %s" % hide(c["allow"])]),
                 T("shift", "#f59e0b", "#ef4444", "ساعات بعد الدوام", "%.2f س" % c["ot_hours"], ["من البصمات: %.2f س   •   يدوي: %.2f س" % (c["ot_hours_auto"], c["ot_hours_manual"]), "أجر الإضافي: %s" % hide(c["ot_pay"])]),
                 T("wallet", "#2563EB", "#f97316", "السلف", hide(c["loans_new_amount"]), ["سلف بدأت هذا الشهر: %d" % c["loans_new_count"], "قسط الشهر: %s   •   المتبقي: %s" % (hide(c["loan_installment"]), hide(c["loan_remaining"]))])]
        for i, w in enumerate(cards):
            self.grid.addWidget(w, i // 2, i % 2)
        self.net.setText("صافي الراتب لهذا الشهر:  %s" % hide(c["net"]))


# تصدير/استيراد شامل لكل الموظفين (وليس فقط أعمدة الجدول المعروضة) — طلب المستخدم: "تصدير إكسل يكون
# زر لكامل الموظفين أو استيراد إكسل". القسم والوردية يُصدَّران/يُستوردان بالاسم (وليس المعرّف الداخلي)
# ليبقى الملف قابلاً للقراءة والتعديل يدوياً من قِبَل المستخدم.
EMP_XLSX_FIELDS = [
    ("code", "رقم الموظف"), ("name_ar", "الاسم"), ("name_en", "الاسم EN"), ("dept", "القسم"), ("job_title", "المسمى الوظيفي"),
    ("shift", "الوردية"), ("hire_date", "تاريخ التعيين (yyyy-mm-dd)"), ("salary_type", "نوع الراتب (monthly/hourly)"),
    ("phone", "الهاتف"), ("national_id", "رقم الهوية"), ("email", "البريد الإلكتروني"),
    ("base_salary", "الراتب الأساسي الشهري"), ("hourly_rate", "أجر الساعة"),
    ("bank_name", "اسم البنك"), ("bank_account", "رقم الحساب"), ("bank_iban", "آيبان"), ("bank_address", "عنوان البنك"),
    ("address", "العنوان"), ("notes", "ملاحظات"), ("active", "نشط (1/0)"),
]


_AVATARS = {}


def avatar_icon(name, color=None):
    """دائرة بلون القسم وأول حرف من الاسم."""
    key = ((name or "؟").strip()[:1], color or "#2563EB")
    if key not in _AVATARS:
        pm = QPixmap(56, 56); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#BFDBFE"), 3)); p.setBrush(QColor(key[1])); p.drawEllipse(3, 3, 50, 50)
        f = QFont(); f.setBold(True); f.setPixelSize(28); p.setFont(f); p.setPen(QColor("#ffffff")); p.drawText(pm.rect(), Qt.AlignCenter, key[0]); p.end()
        _AVATARS[key] = QIcon(pm)
    return _AVATARS[key]


class EmployeesPage(Page):
    # رقم البصمة (device_uid) صار عمود ظاهر هون — طلب المستخدم المباشر: "بدي رقم الموظف واسمه ورقم
    # البصمة... يكون موجود بأي مكان" — كان مخزَّناً فقط (يُعدَّل من نافذة تعديل الموظف) بلا أي مكان يعرضه.
    HEAD = ["الرقم", "الاسم", "الاسم EN", "رقم البصمة", "القسم", "المسمى", "الوردية", "الهاتف", "الراتب", "الحالة"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الموظفون", "إضافة وتعديل وتعطيل الموظفين — الهاتف والهوية والأجور مشفّرة")
        top = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("🔎  بحث بالاسم / الرقم / الهاتف ...")
        # فهرس الموظفين كان يُعيد تحميل كل الموظفين من القاعدة (مع فك تشفير كل حقل حسّاس لكل موظف) من
        # القاعدة عند كل حرف يُكتب بالبحث أو كل تغيير بفلتر القسم/إظهار المعطَّلين — مع مئات الموظفين هذا
        # يُجمِّد البرنامج لثوانٍ طويلة بكل كتابة (شكوى المستخدم المباشرة: "فهرس الموظفين بده دقيقة لما
        # يشتغل أو بعلق البرنامج"). الحل: تحميل كامل القائمة من القاعدة مرة واحدة فقط (بخيط خلفية) عند
        # فتح الصفحة أو بعد أي تعديل فعلي (إضافة/تعديل/حذف/استيراد)، وفلترة البحث/القسم/الحالة بعدها تتم
        # بالكامل بالذاكرة (بلا أي استعلام قاعدة بيانات جديد) + تأخير قصير (debounce) لحقل البحث.
        self._search_timer = QTimer(self); self._search_timer.setSingleShot(True); self._search_timer.setInterval(220)
        self._search_timer.timeout.connect(self._apply_filter)
        self.q.textChanged.connect(lambda: self._search_timer.start())
        self.dept = QComboBox(); self.dept.currentIndexChanged.connect(self._apply_filter)
        self.inactive = QCheckBox("إظهار غير النشطين"); self.inactive.toggled.connect(self._apply_filter)
        top.addWidget(self.q, 1); top.addWidget(self.dept); top.addWidget(self.inactive)
        stats = QHBoxLayout(); self.stat = [card(0, t, "#2563EB") for t in ("إجمالي الموظفين", "النشطون", "المعطَّلون", "الأقسام")]
        for c in self.stat:
            c.big.setStyleSheet("font-size:19px"); c.layout().setContentsMargins(6, 3, 6, 3); c.layout().setSpacing(0); stats.addWidget(c)
        self.v.addLayout(stats)
        self.t = make_table(self.HEAD); self.t.doubleClicked.connect(self.on_card)
        # نظام أيقونات موحّد بدل الإيموجي النصي (طلب المستخدم المباشر) — كل زر شارة زجاجية بلون مميز
        # بدل نص فقط، مطابق لمخطط GenericList.dc.html المعتمد. "إضافة" زر أساسي (primary) بتدرّج الهوية.
        row = QHBoxLayout()
        for text, fn, ic, c1, c2, pm, primary in (
                ("بطاقة الموظف", self.on_card, "print", "#0ea5e9", "#2563EB", None, False),
                ("إضافة", self.on_add, "new", "#2563EB", "#2563EB", "employees.edit", True),
                ("تعديل", self.on_edit, "edit", "#f59e0b", "#ca8a04", "employees.edit", False),
                ("تعطيل / تفعيل", self.on_toggle, "power", "#55636F", "#1B3D5C", "employees.edit", False),
                ("حذف", self.on_del, "trash", "#ef4444", "#dc2626", "employees.edit", False),
                ("تصدير", self.on_export, "download", "#10b981", "#0ea5e9", "export", False),
                ("تصدير كامل Excel", self.on_export_full, "download", "#10b981", "#22c55e", "export", False),
                ("استيراد Excel", self.on_import_xlsx, "upload", "#2563EB", "#f97316", "employees.edit", False)):
            row.addWidget(action_tile(text, fn, ic, perm=pm, primary=primary))
        self.count = QLabel(""); row.addStretch(); row.addWidget(self.count); self.v.addLayout(row); self.v.addLayout(top); self.v.addWidget(self.t, 1)
        self.t.verticalHeader().setDefaultSectionSize(40); self.t.setIconSize(QSize(30, 30)); self.t.setMinimumHeight(380)
        self.rows, self._all, self._dn, self._dc, self._sn = [], [], {}, {}, {}; self.refresh()

    def _fill_depts(self):
        cur = self.dept.currentData(); self.dept.blockSignals(True); self.dept.clear(); self.dept.addItem("كل الأقسام", None)
        [self.dept.addItem(d["name_ar"], d["id"]) for d in self.repo.departments()]; self.dept.setCurrentIndex(max(self.dept.findData(cur), 0)); self.dept.blockSignals(False)

    def refresh(self):
        """تحميل كامل (ثقيل) من القاعدة — يُستدعى فقط عند فتح الصفحة أو بعد تعديل فعلي بالبيانات، وليس
        عند كل كتابة بالبحث أو تغيير فلتر (انظر self._apply_filter)."""
        if getattr(self, "_loading", False):
            self._pending_refresh = True; return
        self._loading, self._pending_refresh = True, False
        for w in (self.q, self.dept, self.inactive):
            w.setEnabled(False)
        self.count.setText("⏳ جارٍ تحميل قائمة الموظفين... انتظر قليلاً")

        def work():
            return self.repo.employees(active_only=False), self.repo.departments(), self.repo.shifts()

        def done(res, err):
            self._loading = False
            for w in (self.q, self.dept, self.inactive):
                w.setEnabled(True)
            if err:
                self.count.setText("تعذّر تحميل الموظفين: %s" % err); return
            self._all, depts, shifts = res
            self._dn = {d["id"]: d["name_ar"] for d in depts}; self._dc = {d["id"]: d["color"] for d in depts}; self._sn = {s["id"]: s["name"] for s in shifts}
            self._fill_depts(); self._apply_filter()
            if getattr(self, "_pending_refresh", False):
                self._pending_refresh = False; self.refresh()
        run_bg(self, work, done)

    def _apply_filter(self):
        """فلترة البحث/القسم/إظهار المعطَّلين بالكامل من الذاكرة (self._all المحمَّلة مسبقاً) — سريعة
        وبلا أي استعلام قاعدة بيانات، حتى مع آلاف الموظفين وكتابة سريعة بالبحث."""
        q = self.q.text().strip().lower(); did = self.dept.currentData(); show_inactive = self.inactive.isChecked()
        self.rows = [e for e in self._all
                     if (show_inactive or e["active"]) and (not did or e["dept_id"] == did)
                     and (not q or q in (e["code"] + e["name_ar"] + e["name_en"] + e["phone"] + e["job_title"]).lower())]
        data = [(e["code"], e["name_ar"], e["name_en"], str(e.get("device_uid") or "") or "—", self._dn.get(e["dept_id"], ""), e["job_title"], self._sn.get(e["shift_id"], ""), e["phone"],
                 ("—" if not self.can("employees.salary") else (("%.2f/س" % e["hourly_rate"]) if e["salary_type"] == "hourly" else ("%.2f/ش" % e["base_salary"]))), "نشط" if e["active"] else "معطّل") for e in self.rows]
        # تلوين كل صف بلون قسم الموظف (طلب المستخدم: "نظام الأقسام ملونين") — غير النشط يبقى رمادياً بصرف
        # النظر عن لون قسمه حتى يبقى التعطيل واضحاً بصرياً.
        fill(self.t, data, ["#2563EB" if not e["active"] else self._dc.get(e["dept_id"]) for e in self.rows])
        for i, e in enumerate(self.rows):
            self.t.item(i, 1).setIcon(avatar_icon(e["name"], self._dc.get(e["dept_id"]) if e["active"] else "#9AA7B4"))
        on = sum(1 for e in self._all if e["active"])
        for c, v in zip(self.stat, (len(self._all), on, len(self._all) - on, len(self._dn))):
            c.big.setText(str(v))
        self.count.setText("%d موظف" % len(self.rows))

    def cur(self):
        i = self.t.currentRow(); return self.rows[i] if 0 <= i < len(self.rows) else None

    def on_card(self, *_):
        e = self.cur()
        if e:
            i = self.t.currentRow()
            EmployeeCardDialog(self.repo, e, bool(self.can("employees.salary")), bool(self.can("devices.ops")), rows=self.rows, idx=i).exec()

    def on_add(self):
        if not self.need("employees.edit"):
            return
        mx = self.lc.limits()[0]
        if mx and len(self.repo.employees(False)) >= mx:
            return say(self, "بلغت حد الموظفين في ترخيصك (%d)" % mx, True)
        if EmployeeDialog(self.repo, None, self.can("employees.salary")).exec() == QDialog.Accepted:
            self.log("إضافة موظف"); self.refresh()

    def on_edit(self, *_):
        e = self.cur()
        if e and self.need("employees.edit") and EmployeeDialog(self.repo, e, self.can("employees.salary")).exec() == QDialog.Accepted:
            self.log("تعديل الموظف %s" % e["code"]); self.refresh()

    def on_toggle(self):
        e = self.cur()
        if e and self.need("employees.edit"):
            self.repo.set_employee_active(e["id"], not e["active"]); self.log("%s الموظف %s" % ("تفعيل" if not e["active"] else "تعطيل", e["code"])); self.refresh()

    def on_del(self):
        e = self.cur()
        if e and self.need("employees.edit") and ask(self, "حذف الموظف «%s» نهائياً؟ (بصماته القديمة تبقى في السجل). يمكنك تعطيله بدل الحذف." % e["name"]):
            self.repo.delete_employee(e["id"]); self.log("حذف الموظف %s" % e["code"]); self.refresh()

    def on_export(self):
        export_table(self, "قائمة الموظفين", self.HEAD, [[self.t.item(i, j).text() for j in range(self.t.columnCount())] for i in range(self.t.rowCount())], "employees")

    def on_export_full(self):
        """تصدير Excel لكامل بيانات كل الموظفين (نشطين ومعطَّلين) — أعمدة كاملة (بنك، هوية، ...) تصلح
        للاستيراد لاحقاً بنفس الصيغة، وليس فقط الأعمدة الظاهرة بالجدول — طلب المستخدم المباشر."""
        if not self.need("export"):
            return
        dn = {d["id"]: d["name_ar"] for d in self.repo.departments()}; sn = {s["id"]: s["name"] for s in self.repo.shifts()}
        heads = [h for _, h in EMP_XLSX_FIELDS]
        rows = []
        for e in self.repo.employees(active_only=False):
            vals = dict(e, dept=dn.get(e.get("dept_id"), ""), shift=sn.get(e.get("shift_id"), ""), active=1 if e.get("active") else 0)
            rows.append([vals.get(k, "") for k, _ in EMP_XLSX_FIELDS])
        export_xlsx(self, "كل الموظفين", heads, rows, "employees_full")

    def on_import_xlsx(self):
        """استيراد Excel لكامل الموظفين (نفس صيغة التصدير الكامل أعلاه): يُحدِّث الموظف إن كان رقمه
        (code) موجوداً مسبقاً، أو يضيفه جديداً إن لم يكن — طلب المستخدم المباشر "استيراد إكسل"."""
        if not self.need("employees.edit"):
            return
        path, _ = QFileDialog.getOpenFileName(self, "استيراد Excel", "", "Excel (*.xlsx)")
        if not path:
            return
        try:
            headers, rows = export.from_xlsx(path)
        except Exception as e:
            return say(self, "تعذّر فتح الملف: %s" % e, True)
        hmap = {h.strip(): k for k, h in EMP_XLSX_FIELDS}
        cols = [hmap.get(h) for h in headers]          # فهرس عمود → اسم الحقل (أو None لعمود غير معروف)
        if "code" not in cols:
            return say(self, "لم يُعثر على عمود «رقم الموظف» بالملف — تأكد أن الملف بنفس صيغة «تصدير كامل Excel».", True)
        dept_ids = {d["name_ar"]: d["id"] for d in self.repo.departments()}
        shift_ids = {s["name"]: s["id"] for s in self.repo.shifts()}
        added, updated, failed = 0, 0, []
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
            if "active" in d:
                d["active"] = 1 if str(d["active"]).strip() in ("1", "1.0", "نشط", "true", "True") else 0
            d = {k: v for k, v in d.items() if v is not None}
            existing = next((e for e in self.repo.employees(active_only=False) if e["code"] == code), None)
            try:
                if existing:
                    self.repo.update_employee(existing["id"], **d); updated += 1
                else:
                    self.repo.add_employee(code=code, **d); added += 1
            except Exception as e:
                failed.append("%s: %s" % (code, e))
        self.log("استيراد Excel للموظفين (إضافة %d، تحديث %d، فشل %d)" % (added, updated, len(failed)))
        self.refresh()
        msg = "تم: إضافة %d موظف، تحديث %d موظف." % (added, updated)
        if failed:
            msg += "\n\nتعذّر استيراد %d صف:\n%s" % (len(failed), "\n".join(failed[:10]))
        say(self, msg, bool(failed))


# ------------------------------------------------------------------ الأقسام والورديات
class SimpleDialog(QDialog):
    def __init__(self, title, fields, values=None):
        super().__init__(); self.setWindowTitle(T(title)); fit_window(self, 380, 160, margin=24, min_w=0, min_h=0); f = rtl_form(QFormLayout(self)); self.w = {}
        f.addRow(dialog_header(T(title) if values else T("%s جديد" % T(title)), "dept", "#2563EB", "#DBEAFE"))
        for k, lbl in fields:
            self.w[k] = QLineEdit((values or {}).get(k, "") or "")
            if k == "color":
                # حقل اللون (مثل لون القسم): مربع نص بصيغة Hex + زر منتقي ألوان بصري بدل كتابة الكود يدوياً.
                row = QWidget(); hl = QHBoxLayout(row); hl.setContentsMargins(0, 0, 0, 0)
                pick = QPushButton("🎨"); pick.setFixedWidth(34)
                pick.clicked.connect(lambda _, w=self.w[k]: self._pick_color(w))
                hl.addWidget(self.w[k], 1); hl.addWidget(pick); f.addRow(lbl, row)
            else:
                f.addRow(lbl, self.w[k])
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

    def _pick_color(self, w):
        from PySide6.QtWidgets import QColorDialog
        c = QColorDialog.getColor(QColor(w.text().strip() or "#2563EB"), self, T("اختر لوناً"))
        if c.isValid():
            w.setText(c.name())

    def vals(self):
        return {k: w.text().strip() for k, w in self.w.items()}


class GenericPage(Page):
    """جدول + إضافة/تعديل/حذف بسيط."""
    def __init__(self, repo, lc, title, hint, headers, loader, add=None, edit=None, delete=None, extra=(), perm=None, card_icon="dept"):
        super().__init__(repo, lc, title, hint)
        self.loader, self._add, self._edit, self._del, self.perm = loader, add, edit, delete, perm
        self._title, self._headers = title, headers
        row = QHBoxLayout()
        for text, fn, ic, ok, primary in (("إضافة", self.on_add, "new", add, True), ("تعديل", self.on_edit, "edit", edit, False), ("حذف", self.on_del, "trash", delete, False)):
            if ok:
                row.addWidget(action_tile(text, fn, ic, perm=perm, primary=primary))
        for text, fn, ic in extra:
            row.addWidget(action_tile(text, fn, ic, perm=perm))
        row.addWidget(action_tile("تصدير Excel", self.on_export, "download", perm=perm)); row.addStretch(); self.v.addLayout(row)
        self.card_icon = card_icon
        host = QWidget(); self.grid = QGridLayout(host); self.grid.setSpacing(12); self.grid.setAlignment(Qt.AlignTop)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(host); self.v.addWidget(sc, 1)
        self.rows, self.cards = [], []; self.refresh()

    def on_export(self):
        export_table(self, self._title, self._headers, [r[1] for r in self.rows], self._title)

    def refresh(self):
        self.rows = self.loader()
        for c in self.cards:
            self.grid.removeWidget(c); c.setParent(None); c.deleteLater()
        self.cards = []
        for i, (_, data, raw) in enumerate(self.rows):
            lines = ["%s: %s" % (h, v) for h, v in zip(self._headers[1:], data[1:]) if str(v) != ""]
            c = RecordCard(self.card_icon, str(data[0]), lines, raw.get("color") if isinstance(raw, dict) else "")
            c.double = lambda k=i: (self.cards[k].setChecked(True), self.on_edit())
            self.grid.addWidget(c, i // 4, i % 4); self.cards.append(c)

    def cur(self):
        return next((r for r, c in zip(self.rows, self.cards) if c.isChecked()), None)

    def on_add(self):
        if self.perm and not self.need(self.perm):
            return
        if self._add and self._add():
            self.log("إضافة في «%s»" % self.perm); self.refresh()

    def on_edit(self, *_):
        c = self.cur()
        if c and self._edit and (not self.perm or self.need(self.perm)) and self._edit(c[2]):
            self.log("تعديل في «%s»" % self.perm); self.refresh()

    def on_del(self):
        c = self.cur()
        if c and self._del and (not self.perm or self.need(self.perm)) and ask(self, "حذف السجل المحدد؟"):
            self.log("حذف من «%s»" % self.perm)
            try:
                self._del(c[0])
            except Exception as e:
                return say(self, str(e), True)
            self.refresh()


def departments_page(repo, lc):
    def edit(d=None):
        dlg = SimpleDialog("قسم", (("name_ar", "اسم القسم"), ("name_en", "الاسم الإنجليزي"), ("manager", "المدير"), ("color", "اللون المميّز للقسم")), d)
        if dlg.exec() != QDialog.Accepted:
            return False
        v = dlg.vals()
        try:
            repo.update_department(d["id"], **v) if d else repo.add_department(**v)
        except Exception as e:
            say(None, "تعذّر الحفظ: %s" % e, True); return False
        return True

    def load():
        n = {r["dept_id"]: r["n"] for r in repo.db.q("SELECT dept_id, COUNT(*) AS n FROM employees WHERE active=1 GROUP BY dept_id")}
        return [(d["id"], (d["name_ar"], d["name_en"], d["manager"], n.get(d["id"], 0)), d) for d in repo.departments()]
    # اسم القسم يظهر ملوّناً بلونه المميّز (نفس اللون المستخدم بقوائم الموظفين والتقارير) — انظر
    # GenericPage.refresh() حيث تُقرأ قيمة "color" من السجل الخام تلقائياً إن وُجدت.
    return GenericPage(repo, lc, "الأقسام", "هيكل الشركة — لكل قسم لون مميّز يظهر بقوائم الموظفين والتقارير",
                       ["القسم", "الاسم الإنجليزي", "المدير", "الموظفون"],
                       load,
                       lambda: edit(None), edit, repo.delete_department, perm="departments")


class ShiftDialog(QDialog):
    def __init__(self, shift=None):
        super().__init__(); self.setWindowTitle(T("وردية")); fit_window(self, 420, 420, margin=24, min_w=0, min_h=0); s = shift or {}; f = rtl_form(QFormLayout(self))
        f.addRow(dialog_header(T("وردية جديدة") if not shift else T("تعديل الوردية"), "shift", "#2563EB", "#DBEAFE"))
        self.name = QLineEdit(s.get("name", ""))
        self.start, self.end = QTimeEdit(QTime.fromString(s.get("start_t", "08:00"), "HH:mm")), QTimeEdit(QTime.fromString(s.get("end_t", "16:00"), "HH:mm"))
        for t in (self.start, self.end):
            t.setDisplayFormat("HH:mm")
        self.grace, self.brk = QSpinBox(), QSpinBox(); self.grace.setMaximum(240); self.brk.setMaximum(480); self.grace.setValue(int(s.get("grace_min", 10))); self.brk.setValue(int(s.get("break_min", 0)))
        self.ot = QDoubleSpinBox(); self.ot.setRange(1, 5); self.ot.setSingleStep(0.25); self.ot.setValue(float(s.get("ot_mult", 1.5)))
        for lbl, w in (("اسم الوردية", self.name), ("بداية الدوام", self.start), ("نهاية الدوام", self.end), ("سماح التأخير (دقيقة)", self.grace), ("مدة الاستراحة المخصومة (دقيقة)", self.brk), ("معامل الإضافي", self.ot)):
            f.addRow(lbl, w)
        have = set(str(s.get("weekend", "4,5")).split(",")); self.days = []
        for i, n in enumerate(A.DAYS_AR):
            c = QCheckBox(n); c.setChecked(str(i) in have); self.days.append(c); f.addRow("عطلة أسبوعية" if i == 0 else "", c)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

    def vals(self):
        return dict(name=self.name.text().strip(), start_t=self.start.time().toString("HH:mm"), end_t=self.end.time().toString("HH:mm"), grace_min=self.grace.value(),
                    break_min=self.brk.value(), ot_mult=self.ot.value(), weekend=",".join(str(i) for i, c in enumerate(self.days) if c.isChecked()))


class HolidaysDialog(QDialog):
    def __init__(self, repo):
        super().__init__(); self.repo = repo; self.setWindowTitle(T("العطل الرسمية")); fit_window(self, 460, 420, margin=24, min_w=0, min_h=0); v = QVBoxLayout(self)
        v.addWidget(dialog_header(T("العطل الرسمية"), "cal", "#2563EB", "#2563EB"))
        self.t = make_table(["التاريخ", "المناسبة"]); v.addWidget(self.t)
        r = QHBoxLayout(); self.d = QDateEdit(QDate.currentDate()); self.d.setCalendarPopup(True); self.d.setDisplayFormat("yyyy-MM-dd"); self.n = QLineEdit(); self.n.setPlaceholderText("المناسبة")
        r.addWidget(self.d); r.addWidget(self.n, 1); r.addWidget(btn("إضافة", self.add)); r.addWidget(btn("حذف", self.rm)); v.addLayout(r)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Close)); bb.rejected.connect(self.reject); bb.accepted.connect(self.accept); v.addWidget(bb); self.load()

    def load(self):
        self.rows = self.repo.holidays(); fill(self.t, [(h["day"], h["name"]) for h in self.rows])

    def add(self):
        try:
            self.repo.add_holiday(self.d.date().toString("yyyy-MM-dd"), self.n.text().strip())
        except Exception:
            return say(self, "هذا التاريخ مسجّل مسبقاً", True)
        self.n.clear(); self.load()

    def rm(self):
        i = self.t.currentRow()
        if 0 <= i < len(self.rows):
            self.repo.delete_holiday(self.rows[i]["id"]); self.load()


def shifts_page(repo, lc):
    def edit(s=None):
        dlg = ShiftDialog(s)
        if dlg.exec() != QDialog.Accepted:
            return False
        v = dlg.vals()
        try:
            if s:
                repo.update_shift(s["id"], **v)
            else:
                repo.add_shift(**v)
        except Exception as e:
            say(None, "تعذّر الحفظ: %s" % e, True); return False
        return True
    wk = lambda w: "، ".join(A.DAYS_AR[int(i)] for i in str(w).split(",") if i != "")
    return GenericPage(repo, lc, "الورديات والعطل", "ساعات الدوام وسماح التأخير والإضافي والعطلة الأسبوعية", ["الوردية", "من", "إلى", "سماح (د)", "استراحة (د)", "الإضافي ×", "العطلة"],
                       lambda: [(s["id"], (s["name"], s["start_t"], s["end_t"], s["grace_min"], s["break_min"], s["ot_mult"], wk(s["weekend"])), s) for s in repo.shifts()],
                       lambda: edit(None), edit, repo.delete_shift,
                       extra=(("أنظمة التناوب", lambda: PatternsDialog(repo).exec(), "cycle"), ("العطل الرسمية", lambda: HolidaysDialog(repo).exec(), "cal")), perm="shifts", card_icon="shift")


# ------------------------------------------------------------------ الأجهزة
BRANDS = (("ZKTeco (بروتوكول مباشر — بصمة/وجه/بطاقة)", "zkteco"),
          ("Hikvision (عبر ISAPI — بصمة/وجه/بطاقة)", "hikvision"))


class DeviceDialog(QDialog):
    def __init__(self, repo, dev=None):
        super().__init__(); self.repo, self.dev = repo, dev; self.setWindowTitle(T("جهاز بصمة")); fit_window(self, 460, 420, margin=24, min_w=0, min_h=0); d = dev or {}; f = rtl_form(QFormLayout(self))
        f.addRow(dialog_header(T("جهاز بصمة جديد") if not dev else T("تعديل بيانات الجهاز"), "device", "#0ea5e9", "#2563EB"))
        self.name, self.ip = QLineEdit(d.get("name", "")), QLineEdit(d.get("ip", "")); self.ip.setPlaceholderText("192.168.1.201"); self.ip.setLayoutDirection(Qt.LeftToRight)
        self.name.setPlaceholderText("يُسحب تلقائياً من إعدادات الجهاز نفسه، أو اكتبه يدوياً")
        self.name_pull = QPushButton("🔄"); self.name_pull.setToolTip(T("سحب اسم الجهاز تلقائياً من الجهاز نفسه")); self.name_pull.setFixedWidth(34); self.name_pull.setObjectName("iconbtn")
        self.name_pull.clicked.connect(self.pull_name)
        name_row = QHBoxLayout(); name_row.setContentsMargins(0, 0, 0, 0); name_row.addWidget(self.name, 1); name_row.addWidget(self.name_pull)
        self.brand = QComboBox()
        for label, val in BRANDS:
            self.brand.addItem(label, val)
        self.brand.setCurrentIndex(1 if (d.get("brand") or "zkteco") == "hikvision" else 0)
        self.port = QSpinBox(); self.port.setRange(1, 65535); self.port.setValue(int(d.get("port") or 4370))
        self.pw = QSpinBox(); self.pw.setMaximum(999999); self.pw.setValue(int(d.get("password") or 0))
        self.http_user = QLineEdit(d.get("http_user", "")); self.http_user.setLayoutDirection(Qt.LeftToRight)
        self.http_pass = QLineEdit(d.get("http_pass", "")); self.http_pass.setEchoMode(QLineEdit.Password); self.http_pass.setLayoutDirection(Qt.LeftToRight)

        self.purpose = QComboBox()
        self.purpose.addItem(T("👆 حضور وانصراف (بصماته تُحتسب في كشف الرواتب)"), "attendance")
        self.purpose.addItem(T("🔐 فتح أبواب فقط (بصماته لا تُحتسب حضوراً، تُسجَّل بسجل التدقيق فقط)"), "door")
        self.purpose.setCurrentIndex(1 if (d.get("punch_mode") or "attendance") == "door" else 0)
        self.purpose_hint = QLabel(""); self.purpose_hint.setWordWrap(True); self.purpose_hint.setStyleSheet("color:#55636F; font-size:11px")
        self.purpose.currentIndexChanged.connect(self._sync_purpose_hint)
        self._sync_purpose_hint()

        # لغة سحب اسم المستخدم من الجهاز — خيار صريح طلبه المستخدم بدل الاعتماد فقط على الكشف التلقائي
        # لنوع الأحرف بالاسم (يفيد لو جهاز معيّن دائماً عربي أو دائماً إنجليزي الأسماء).
        self.name_lang = QComboBox()
        self.name_lang.addItem(T("تلقائي (حسب أحرف الاسم)"), "auto"); self.name_lang.addItem(T("عربي دائماً"), "ar"); self.name_lang.addItem(T("إنجليزي دائماً"), "en")
        self.name_lang.setCurrentIndex(max(self.name_lang.findData(d.get("name_lang") or "auto"), 0))

        f.addRow("اسم الجهاز", name_row)
        f.addRow("عنوان IP", self.ip)
        f.addRow("نوع الجهاز", self.brand)
        f.addRow("لغة سحب أسماء الموظفين من الجهاز", self.name_lang)
        f.addRow("الغرض من هذا الجهاز", self.purpose)
        f.addRow("", self.purpose_hint)
        f.addRow("المنفذ", self.port)
        self.pw_lab = QLabel("كلمة سر الاتصال (0 = بلا)"); f.addRow(self.pw_lab, self.pw)
        self.user_lab = QLabel("اسم المستخدم (ISAPI)"); f.addRow(self.user_lab, self.http_user)
        self.pass_lab = QLabel("كلمة المرور (ISAPI)"); f.addRow(self.pass_lab, self.http_pass)

        self.brand.currentIndexChanged.connect(self._sync_brand)
        self._first_sync = True
        self._sync_brand()

        self.tbtn = icon_btn("فحص الاتصال بالجهاز الآن", self.check, "device", "#0ea5e9", "#2563EB"); f.addRow(self.tbtn)
        self.res = QLabel(""); self.res.setWordWrap(True); f.addRow(self.res)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.save); bb.rejected.connect(self.reject); f.addRow(bb)
        self.factory = None

    def _cur_brand(self):
        return self.brand.currentData()

    def _sync_purpose_hint(self):
        is_door = self.purpose.currentData() == "door"
        self.purpose_hint.setText(
            T("هذا الجهاز مخصَّص لفتح الأبواب فقط: بصماته لن تدخل حساب الحضور أو الرواتب أبداً، وستظهر فقط في «سجل التدقيق».")
            if is_door else
            T("هذا الجهاز لتسجيل دخول وخروج الموظفين: بصماته تُحتسب في الحضور وكشف الرواتب كالمعتاد."))

    def _sync_brand(self):
        """يبدّل الحقول الظاهرة حسب نوع الجهاز، ويقترح المنفذ الشائع لكل نوع (دون الكتابة فوق قيمة أدخلها المستخدم يدوياً)."""
        is_hik = self._cur_brand() == "hikvision"
        if self._first_sync:
            self._first_sync = False
        elif int(self.port.value()) in (4370, 80, 443):
            self.port.setValue(80 if is_hik else 4370)
        self.pw_lab.setVisible(not is_hik); self.pw.setVisible(not is_hik)
        for w in (self.user_lab, self.http_user, self.pass_lab, self.http_pass):
            w.setVisible(is_hik)

    def pull_name(self):
        """يسحب اسم الجهاز كما هو مضبوط عليه نفسه (بدل كتابته يدوياً) ويعبّئ حقل الاسم به."""
        from .. import zkdevice, hikdevice
        ip = self.ip.text().strip()
        if not ip:
            return say(self, "اكتب عنوان IP أولاً", True)
        d = {"ip": ip, "port": self.port.value(), "password": self.pw.value(),
             "http_user": self.http_user.text().strip(), "http_pass": self.http_pass.text()}
        mod = hikdevice if self._cur_brand() == "hikvision" else zkdevice
        self.name_pull.setEnabled(False)

        def done(nm, err):
            self.name_pull.setEnabled(True)
            if err or not nm:
                return say(self, "تعذّر سحب اسم الجهاز تلقائياً، اكتبه يدوياً", True)
            self.name.setText(nm)
        run_bg(self, lambda: mod.device_name(d, self.factory), done)

    def check(self):
        """يفحص الجهاز بالقيم المكتوبة قبل الحفظ (الشبكة، الاتصال، المعلومات، الساعة)."""
        from .. import zkdevice
        d = {"ip": self.ip.text().strip(), "port": self.port.value(), "password": self.pw.value(),
             "brand": self._cur_brand(), "http_user": self.http_user.text().strip(), "http_pass": self.http_pass.text()}
        if not d["ip"]:
            return say(self, "اكتب عنوان IP أولاً", True)
        self.res.setText("⏳ جارٍ الفحص ..."); self.tbtn.setEnabled(False)

        def done(steps, err):
            self.tbtn.setEnabled(True)
            if err:
                return self.res.setText("❌ %s" % err)
            self.res.setText("<br>".join("%s <b>%s</b>: %s" % ("✅" if ok else "❌", n, m) for n, ok, m in steps))
        run_bg(self, lambda: zkdevice.test(d, self.factory), done)

    def save(self):
        try:
            self.repo.save_device(self.dev["id"] if self.dev else None, self.name.text(), self.ip.text(), self.port.value(), self.pw.value(),
                                   brand=self._cur_brand(), http_user=self.http_user.text().strip(), http_pass=self.http_pass.text(),
                                   punch_mode=self.purpose.currentData(), name_lang=self.name_lang.currentData())
        except ValueError as e:
            return say(self, str(e), True)
        self.accept()


class DeviceCard(QFrame):
    """بطاقة جهاز بصمة واحدة: أيقونة ملوّنة حسب نوع الجهاز + الاسم + تفاصيله + حالة الاتصال (نقطة ملوّنة)
    + أزرار إجراء سريعة (فحص/تعديل/حذف) — بديل عن صفّ الجدول القديم، مطابق لتصميم «إدارة متقدمة»."""
    def __init__(self, dev, on_select, on_test, on_edit, on_del):
        super().__init__(); self.dev = dev; self.setObjectName("devcard")
        self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self); h.setContentsMargins(14, 10, 14, 10); h.setSpacing(12)
        from . import theme
        is_hik = (dev.get("brand") or "zkteco") == "hikvision"
        is_door = (dev.get("punch_mode") or "attendance") == "door"
        icon_lbl = QLabel(); icon_lbl.setFixedSize(52, 52)
        if is_door:
            c1, c2 = "#55636F", "#1B3D5C"
            icon_lbl.setPixmap(theme.lux("lock", 52).pixmap(52, 52))
            icon_lbl.setToolTip(T("جهاز فتح أبواب — بصماته لا تُحتسب حضوراً"))
        else:
            c1, c2 = ("#0ea5e9", "#0369a1") if is_hik else ("#2563EB", "#2563EB")
            icon_lbl.setPixmap(theme.lux("device", 52).pixmap(52, 52))
        h.addWidget(icon_lbl)
        meta = QVBoxLayout(); meta.setSpacing(2)
        nm = QLabel(dev["name"] or T("(بلا اسم)")); nm.setObjectName("devname"); nm.setStyleSheet("font-weight:800; font-size:13px")
        bits = ["Hikvision" if is_hik else "ZKTeco", "IP: %s" % dev["ip"]]
        bits.append("🔐 فتح أبواب" if is_door else "👆 حضور وانصراف")
        if dev.get("serial"):
            bits.append("سيريال: %s" % dev["serial"])
        bits.append("آخر مزامنة: %s" % (dev["last_sync"] or T("لم تتم بعد")))
        sub = QLabel("   •   ".join(bits)); sub.setStyleSheet("color:#55636F; font-size:11px"); sub.setWordWrap(True)
        meta.addWidget(nm); meta.addWidget(sub)
        h.addLayout(meta, 1)
        self.pill = QLabel(""); self.pill.setAlignment(Qt.AlignCenter); self.pill.setFixedWidth(62)
        h.addWidget(self.pill)
        for txt, fn, tip in ((T("فحص"), on_test, T("اختبار الاتصال")), (T("تعديل"), on_edit, T("تعديل")), (T("حذف"), on_del, T("حذف"))):
            b = QPushButton(txt); b.setMinimumSize(64, 34); b.setToolTip(tip); b.setProperty("role", "danger" if fn is on_del else "")
            b.setProperty("perm", "devices.ops")
            b.clicked.connect(lambda _=False, fn=fn, d=dev: fn(d))
            h.addWidget(b)
        self._on_select = on_select
        self.set_status(None)
        self.set_selected(False)

    def mousePressEvent(self, e):
        self._on_select(self.dev); super().mousePressEvent(e)

    def set_status(self, ok):
        if ok is None:
            self.pill.setText("⏳"); self.pill.setStyleSheet("color:#55636F; font-size:11px")
        elif ok:
            self.pill.setText(T("متصل")); self.pill.setStyleSheet("background:rgba(34,197,139,.15); color:#0b7a55; border-radius:9px; font-weight:700; font-size:11px; padding:4px 2px")
        else:
            self.pill.setText(T("منقطع")); self.pill.setStyleSheet("background:rgba(226,75,107,.15); color:#2563EB; border-radius:9px; font-weight:700; font-size:11px; padding:4px 2px")

    def set_selected(self, flag):
        self.setStyleSheet("QFrame#devcard{border:%s; border-radius:14px; background:%s}"
                            % (("2px solid #2563EB", "rgba(37, 99, 235,.07)") if flag else ("1px solid #F4F6F8", "#ffffff")))


class DevicesPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "أجهزة البصمة", "أجهزة ZKTeco أو Hikvision على الشبكة: اختبار الاتصال، سحب الحضور والمستخدمين، إرسال الموظفين، ضبط الوقت")
        stat_row = QHBoxLayout(); stat_row.setSpacing(10)
        self.c_total = card(0, "إجمالي الأجهزة", "#2563EB"); self.c_on = card(0, "متصلة الآن", "#16a34a")
        self.c_off = card(0, "منقطعة", "#dc2626"); self.c_fp = card(0, "بصمات مسجَّلة", "#2563EB")
        for c in (self.c_total, self.c_on, self.c_off, self.c_fp):
            stat_row.addWidget(c)
        self.v.addLayout(stat_row)
        tiles = QHBoxLayout(); tiles.setSpacing(6)
        for text, fn, ic in (("إضافة جهاز", self.on_add, "new"), ("سحب الحضور", self.on_collect, "download"), ("سحب المستخدمين", self.on_pull, "customers"),
                             ("إصلاح الأسماء", self.on_fix_names, "refresh"), ("إرسال الموظفين", self.on_push, "upload"), ("تفعيل بصمة", self.on_enroll, "finger"),
                             ("ضبط الوقت", self.on_time, "shift"), ("تصدير Excel", self.on_export, "print")):
            tiles.addWidget(action_tile(text, fn, ic, perm="devices.ops", primary=ic == "new"))
        tiles.addStretch(); self.v.addLayout(tiles)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
        self.list_host = QWidget(); self.list_v = QVBoxLayout(self.list_host); self.list_v.setSpacing(8); self.list_v.addStretch()
        scroll.setWidget(self.list_host); self.v.addWidget(scroll, 1)
        self.log_box = QPlainTextEdit(); self.log_box.setReadOnly(True); self.log_box.setMaximumHeight(120); self.v.addWidget(self.log_box)
        self.rows, self.cards, self.selected_id, self.factory = [], [], None, None
        self.refresh()

    def on_export(self):
        heads = ["الاسم", "العنوان", "المنفذ", "النوع", "الغرض", "آخر سحب"]
        rows = [(d.get("name", ""), d.get("ip", ""), d.get("port", ""), d.get("brand", "") or "ZKTeco",
                 "🔐 فتح أبواب" if (d.get("punch_mode") or "attendance") == "door" else "👆 حضور وانصراف", d.get("last_sync") or "لم يُسحب بعد") for d in self.rows]
        export_table(self, "أجهزة البصمة", heads, rows, "devices")

    def refresh(self):
        self.rows = self.repo.devices()
        if self.selected_id not in {d["id"] for d in self.rows}:
            self.selected_id = self.rows[0]["id"] if self.rows else None
        while self.list_v.count() > 1:
            w = self.list_v.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.cards = []
        for d in self.rows:
            c = DeviceCard(d, self._select, self._quick_test, self._quick_edit, self._quick_del)
            c.set_selected(d["id"] == self.selected_id)
            self.list_v.insertWidget(self.list_v.count() - 1, c)
            self.cards.append(c)
        total = len(self.rows)
        self.c_total.big.setText(str(total)); self.c_fp.big.setText(str(len(self.repo.employees())))
        self.c_on.big.setText("—"); self.c_off.big.setText("—")
        self.apply_perms()  # بطاقات الأجهزة تُعاد بناؤها بكل refresh()، فلازم نعيد تطبيق الصلاحيات على أزرارها الجديدة
        self._probe_all()

    def _probe_all(self):
        """يفحص حالة الاتصال الحيّة لكل الأجهزة بخيط واحد بالخلفية (فحص منفذ سريع فقط، بلا تسجيل دخول كامل)."""
        import socket
        devs = list(self.rows)
        timeout = 0.05 if SYNC else 1.2  # الاختبارات (SYNC=True) تشغّل هذا بلا خيط فتبقى سريعة بمهلة قصيرة جداً

        def probe():
            out = {}
            for d in devs:
                try:
                    socket.create_connection((d["ip"], int(d["port"])), timeout=timeout).close(); out[d["id"]] = True
                except Exception:
                    out[d["id"]] = False
            return out

        def done(res, err):
            if err or not res:
                return
            on = sum(1 for v in res.values() if v)
            self.c_on.big.setText(str(on)); self.c_off.big.setText(str(len(res) - on))
            for c in self.cards:
                if c.dev["id"] in res:
                    c.set_status(res[c.dev["id"]])
        run_bg(self, probe, done)

    def _select(self, dev):
        self.selected_id = dev["id"]
        for c in self.cards:
            c.set_selected(c.dev["id"] == dev["id"])

    def _quick_test(self, dev):
        self._select(dev); self.on_test()

    def _quick_edit(self, dev):
        if not self.need("devices.ops"):
            return
        if DeviceDialog(self.repo, dev).exec() == QDialog.Accepted:
            self.refresh()

    def _quick_del(self, dev):
        if not self.need("devices.ops"):
            return
        if ask(self, "حذف الجهاز «%s»؟ (بصماته المسحوبة تبقى)" % dev["name"]):
            self.repo.delete_device(dev["id"]); self.refresh()

    def cur(self):
        d = next((d for d in self.rows if d["id"] == self.selected_id), None)
        if not d:
            say(self, "اختر جهازاً من القائمة أولاً"); return None
        return d

    def on_add(self):
        mx = self.lc.limits()[1]
        if mx and len(self.rows) >= mx:
            return say(self, "بلغت حد الأجهزة في ترخيصك (%d)" % mx, True)
        if DeviceDialog(self.repo).exec() == QDialog.Accepted:
            self.refresh()

    def on_edit(self):
        d = self.cur()
        if d and DeviceDialog(self.repo, d).exec() == QDialog.Accepted:
            self.refresh()

    def on_del(self):
        d = self.cur()
        if d and ask(self, "حذف الجهاز «%s»؟ (بصماته المسحوبة تبقى)" % d["name"]):
            self.repo.delete_device(d["id"]); self.refresh()

    def _go(self, title, fn, show):
        d = self.cur()
        if not d or not self.need("devices.ops"):
            return
        self.log_box.appendPlainText("⏳ %s ..." % title); self.log("جهاز: " + title)

        def done(res, err):
            self.log_box.appendPlainText(("❌ فشل: %s" % err) if err else "✅ " + show(res)); self.refresh()
        run_bg(self, lambda: fn(d), done)

    def on_test(self):
        # zkdevice.test/collect/pull_users/push_users/set_time كلها تفحص brand الجهاز داخلياً وتُحوِّل
        # العملية لسائق Hikvision عند الحاجة (انظر zkdevice._is_hikvision) — ما في داعي لاختيار السائق هون.
        def show(steps):
            return "نتيجة الفحص:\n" + "\n".join("   %s %s: %s" % ("✔" if ok else "✘", n, m) for n, ok, m in steps)
        self._go("اختبار الاتصال", lambda d: zkdevice.test(d, self.factory), show)

    def on_collect(self):
        def show(r):
            if r.get("door"):
                return "تم: %(count)d بصمة فتح باب (هذا الجهاز مخصَّص لفتح الأبواب — ما احتُسبت حضوراً، سُجِّلت بسجل التدقيق) خلال %(seconds)s ث" % r
            return "تم: %(new)d بصمة جديدة من %(total)d (مستخدمو الجهاز %(users)d، جدد %(new_users)d) خلال %(seconds)s ث" % r + ("، تجاوز حد الترخيص: %d" % r["skipped"] if r["skipped"] else "")
        self._go("سحب الحضور", lambda d: zkdevice.collect(self.repo, d, self.lc.limits()[0], self.factory), show)

    def on_pull(self):
        self._go("سحب المستخدمين", lambda d: zkdevice.pull_users(self.repo, d, False, self.lc.limits()[0], self.factory),
                 lambda r: "تم: %(total)d مستخدم (جدد %(new)d، محدّثون %(updated)d)" % r)

    def on_fix_names(self):
        """إصلاح أسماء ظهرت علامات استفهام (????) أو حروف مشوّهة بدل العربي — سجلات قديمة اتسحبت قبل
        إصلاح ترميز الأسماء (cp1256)، فبقيت محفوظة مشوّهة بقاعدة البيانات ولا يصلحها السحب العادي
        (ما بيستبدل اسم موجود أصلاً). هاد الزر يعيد سحب كل الأسماء من الجهاز نفسه ويستبدل أي اسم محفوظ
        بالاسم الصحيح الحالي على الجهاز، ويفرض كتابته بالعربي مباشرة."""
        if self.cur() and ask(self, "سيُستبدل اسم كل موظف عنده اسم محفوظ حالياً باسمه الصحيح من الجهاز نفسه (يفيد لإصلاح الأسماء اللي ظهرت علامات استفهام أو مشوّهة). متابعة؟"):
            self._go("إصلاح الأسماء من الجهاز", lambda d: zkdevice.pull_users(self.repo, d, True, self.lc.limits()[0], self.factory, name_lang="ar"),
                     lambda r: "تم: %(total)d مستخدم — أُعيد كتابة اسم %(updated)d موظف من الجهاز" % r)

    def on_push(self):
        if self.cur() and ask(self, "إرسال الموظفين النشطين (الرقم والاسم والبطاقة) إلى الجهاز؟"):
            def show(r):
                msg = "أُرسل %d موظف%s" % (r["sent"], ("، وتخطّى %d بلا رقم جهاز صالح" % len(r["skipped"])) if r["skipped"] else "")
                if r.get("truncated"):
                    msg += "\n⚠️ الاسم طويل وانقصّ على الجهاز (حد %d حرفاً) لهؤلاء:\n   " % zkdevice.NAME_MAX + "\n   ".join(r["truncated"])
                return msg
            self._go("إرسال الموظفين", lambda d: zkdevice.push_users(self.repo, d, self.factory), show)

    def on_time(self):
        self._go("ضبط وقت الجهاز", lambda d: zkdevice.set_time(d, self.factory), lambda r: "تم ضبط وقت الجهاز على وقت هذا الكمبيوتر")

    def on_enroll(self):
        """تفعيل بصمة موظف مباشرة من البرنامج (صلاحية موسعة طلبها المستخدم): يختار الجهاز والموظف هنا،
        فيدخل الجهاز بوضع تسجيل إصبع جديد فوراً — ساعتها يُطلب من الموظف الوقوف عند الجهاز ووضع إصبعه."""
        d = self.cur()
        if not d or not self.need("devices.ops"):
            return
        dlg = EnrollDialog(self.repo)
        if dlg.exec() != QDialog.Accepted:
            return
        e = dlg.chosen()
        if not e:
            return say(self, "اختر موظفاً أولاً", True)
        uid = int(e.get("device_uid") or 0) or (int(e["code"]) if str(e["code"]).isdigit() else 0)
        if not (0 < uid <= 65535):
            return say(self, "رقم الموظف غير صالح لجهاز البصمة (لازم يكون رقماً صحيحاً بين 1 و65535) — اضبط «رقم الجهاز» بملف الموظف أولاً.", True)
        self.log_box.appendPlainText("👆 الجهاز «%s» الآن بوضع تسجيل بصمة جديدة — قل للموظف «%s» يقف عند الجهاز ويضع إصبعه الآن (عادة 3 مرات حسب تعليمات الجهاز) ..." % (d["name"], e["name"]))
        self.log("جهاز: تفعيل بصمة الموظف %s" % e["code"])

        def done(res, err):
            if err or not (res or {}).get("ok"):
                self.log_box.appendPlainText("❌ تعذّر تسجيل البصمة: %s" % (err or (res or {}).get("msg") or "لم تُرصد بصمة خلال المهلة — جرّب مرة أخرى"))
            else:
                self.log_box.appendPlainText("✅ تم تسجيل بصمة الموظف «%s» بنجاح — جاهز يبصم دخول/خروج من الآن" % e["name"])
            self.refresh()
        run_bg(self, lambda: zkdevice.enroll_user(d, uid, self.factory), done)


class EnrollDialog(QDialog):
    """اختيار الموظف قبل تفعيل تسجيل بصمته (DevicesPage.on_enroll)."""
    def __init__(self, repo):
        super().__init__(); self.repo = repo; self.setWindowTitle(T("تفعيل بصمة لموظف")); f = rtl_form(QFormLayout(self))
        f.addRow(dialog_header(T("تفعيل بصمة لموظف"), "finger", "#2563EB", "#DBEAFE"))
        self.emp = QComboBox(); [self.emp.addItem("%s — %s" % (e["code"], e["name"]), e["id"]) for e in repo.employees()]
        f.addRow(T("الموظف"), self.emp)
        note = QLabel(T("بعد الضغط «موافق» يدخل جهاز البصمة بوضع تسجيل إصبع جديد لهذا الموظف مباشرة — اطلب منه الوقوف عند الجهاز فوراً ووضع إصبعه (عادة 3 مرات) حسب تعليمات الجهاز."))
        note.setWordWrap(True); f.addRow(note)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

    def chosen(self):
        eid = self.emp.currentData()
        return self.repo.employee(eid) if eid else None


# ------------------------------------------------------------------ الحضور والتقارير
def month_choices(n=18):
    d, out = date.today().replace(day=1), []
    for _ in range(n):
        out.append(d.strftime("%Y-%m")); d = (d - timedelta(days=1)).replace(day=1)
    return out


class ManualPunchDialog(QDialog):
    def __init__(self, repo):
        super().__init__(); self.repo = repo; self.setWindowTitle(T("إضافة بصمة يدوية")); f = rtl_form(QFormLayout(self))
        f.addRow(dialog_header(T("إضافة بصمة يدوية"), "finger", "#0ea5e9", "#2563EB"))
        self.emp = QComboBox(); [self.emp.addItem("%s — %s" % (e["code"], e["name"]), e["code"]) for e in repo.employees()]
        self.d = QDateEdit(QDate.currentDate()); self.d.setCalendarPopup(True); self.d.setDisplayFormat("yyyy-MM-dd")
        self.t = QTimeEdit(QTime.currentTime()); self.t.setDisplayFormat("HH:mm")
        for l, w in (("الموظف", self.emp), ("التاريخ", self.d), ("الوقت", self.t)):
            f.addRow(l, w)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.save); bb.rejected.connect(self.reject); f.addRow(bb)

    def save(self):
        if self.emp.currentData() is None:
            return say(self, "لا يوجد موظفون", True)
        ts = self.d.date().toString("yyyy-MM-dd") + " " + self.t.time().toString("HH:mm") + ":00"
        self.repo.add_punches(0, [(self.emp.currentData(), ts, 0, 0)], "manual"); self.accept()


class ReportsPage(Page):
    SUM_H = ["الرقم", "الموظف", "أيام الحضور", "الغياب", "أيام التأخير", "دقائق التأخير", "الساعات", "الإضافي", "إجازات", "بصمات ناقصة"]
    DET_H = ["التاريخ", "اليوم", "الوردية", "دخول", "خروج", "الساعات", "تأخير (د)", "خروج مبكر (د)", "إضافي (س)", "الحالة"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الحضور والتقارير", "اختر الشهر وموظفاً (أو الكل) — تأخير، غياب، ساعات، إضافي، وتصدير Excel / PDF")
        top = QHBoxLayout(); self.m, self.e = QComboBox(), QComboBox(); self.m.addItems(month_choices()); self.m.currentIndexChanged.connect(self.refresh); self.e.currentIndexChanged.connect(self.refresh)
        top.addWidget(QLabel("الشهر")); top.addWidget(self.m); top.addWidget(QLabel("الموظف")); top.addWidget(self.e, 1); top.addWidget(btn("➕ بصمة يدوية", self.manual, perm="punch.manual"))
        top.addWidget(btn("🖨 طباعة", self.print_, perm="export")); top.addWidget(btn("📄 PDF", self.pdf, perm="export")); top.addWidget(btn("📊 Excel", self.xlsx, perm="export")); self.v.addLayout(top)
        g = QHBoxLayout(); self.c = [card(0, t, a) for t, a in (("أيام حضور", "#16a34a"), ("أيام غياب", "#dc2626"), ("أيام تأخير", "#ca8a04"), ("ساعات العمل", "#2563EB"), ("ساعات إضافية", "#2563EB"))]
        [g.addWidget(c) for c in self.c]; self.v.addLayout(g)
        self.t = make_table(self.SUM_H); self.v.addWidget(self.t, 1); self.cur_rows = ([], []); self._fill_emps(); self.refresh()

    def _fill_emps(self):
        cur = self.e.currentData(); self.e.blockSignals(True); self.e.clear(); self.e.addItem("كل الموظفين (ملخص)", None)
        [self.e.addItem("%s — %s" % (x["code"], x["name"]), x["id"]) for x in self.repo.employees()]; self.e.setCurrentIndex(max(self.e.findData(cur), 0)); self.e.blockSignals(False)

    def manual(self):
        if self.need("punch.manual") and ManualPunchDialog(self.repo).exec() == QDialog.Accepted:
            self.refresh()

    def refresh(self):
        """A.month_all على "كل الموظفين (ملخص)" يحسب حضور الشهر لكل موظف — عملية ثقيلة مع عدد موظفين
        كبير كانت تُنفَّذ مباشرة على خيط الواجهة فتُجمِّدها لثوانٍ (نفس مشكلة فهرس الحضور وكشف الرواتب
        المُصلَحة سابقاً). الحل: خيط خلفية + مؤشر تحميل، بدل تجميد النافذة — طلب المستخدم: فحص الأداء
        بكل البرنامج وإضافة شاشة انتظار أينما وُجد بطء."""
        if not self.m.count():
            return
        if getattr(self, "_loading", False):
            self._pending_refresh = True; return
        self._loading, self._pending_refresh = True, False
        self._fill_emps(); month, eid = self.m.currentText(), self.e.currentData()
        for w in (self.m, self.e):
            w.setEnabled(False)
        for c in self.c:
            c.big.setText("⏳")

        def done(res, err):
            self._loading = False
            for w in (self.m, self.e):
                w.setEnabled(True)
            if err:
                for c in self.c:
                    c.big.setText("0")
                return say(self, "تعذّر تحميل التقرير: %s" % err, True)
            tot = {k: sum(r["s"][k] for r in res) for k in ("present", "absent", "late_days", "hours", "ot")}
            for c, k in zip(self.c, ("present", "absent", "late_days", "hours", "ot")):
                c.big.setText("%g" % round(tot[k], 1))
            if eid and res:
                rows = res[0]["rows"]; self.t.setColumnCount(len(self.DET_H)); self.t.setHorizontalHeaderLabels(self.DET_H)
                data = [(r["date"], r["day"], r["shift"], r["first"], r["last"], r["hours"] or "", r["late"] or "", r["early"] or "", r["ot"] or "", r["status"]) for r in rows]
                fill(self.t, data, [STATUS_COL.get(r["kind"]) for r in rows]); self.cur_rows = (self.DET_H, data)
            else:
                self.t.setColumnCount(len(self.SUM_H)); self.t.setHorizontalHeaderLabels(self.SUM_H)
                data = [(x["emp"]["code"], x["emp"]["name"], x["s"]["present"], x["s"]["absent"], x["s"]["late_days"], x["s"]["late_min"], x["s"]["hours"], x["s"]["ot"], x["s"]["leave_days"] + x["s"]["unpaid_days"], x["s"]["incomplete"]) for x in res]
                fill(self.t, data); self.cur_rows = (self.SUM_H, data)
            if getattr(self, "_pending_refresh", False):
                self._pending_refresh = False; self.refresh()
        run_bg(self, lambda: A.month_all(self.repo, month, eid), done)

    def _report_title(self):
        return "تقرير الحضور %s" % self.m.currentText()

    def print_(self):
        h, d = self.cur_rows; print_table(self, self._report_title(), h, d)

    def pdf(self):
        h, d = self.cur_rows; export_pdf(self, self._report_title(), h, d, "attendance_%s" % self.m.currentText())

    def xlsx(self):
        h, d = self.cur_rows; export_xlsx(self, self._report_title(), h, d, "attendance_%s" % self.m.currentText())


class EmployeePickerDialog(QDialog):
    """اختيار "كل الموظفين" أو عدد محدَّد منهم (خانات اختيار) لتقرير حضور واحد يجمعهم معاً — طلب
    المستخدم المباشر: "خيار موجود خانة موظفين كلهم أو عدد محدد من الموظفين"، مع بحث بالاسم/الرقم/الهاتف."""
    def __init__(self, repo, selected_ids=None):
        super().__init__(); self.setWindowTitle(T("اختيار الموظفين للتقرير")); fit_window(self, 420, 540, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(self)
        v.addWidget(dialog_header(T("اختيار الموظفين للتقرير"), "customers", "#2563EB", "#DBEAFE"))
        self.q = QLineEdit(); self.q.setPlaceholderText(T("🔍 بحث بالاسم أو الرقم أو الهاتف ...")); v.addWidget(self.q)
        top = QHBoxLayout(); self.all_cb = QCheckBox(T("تحديد الكل")); top.addWidget(self.all_cb); top.addStretch(); v.addLayout(top)
        self.list = QListWidget(); v.addWidget(self.list, 1)
        self._emps = repo.employees()
        self._checked = set(selected_ids) if selected_ids is not None else {e["id"] for e in self._emps}
        self.list.itemChanged.connect(self._item_changed)
        self.all_cb.blockSignals(True); self.all_cb.setChecked(len(self._checked) >= len(self._emps)); self.all_cb.blockSignals(False)
        self.all_cb.stateChanged.connect(self._toggle_all)
        self._fill()
        self.q.textChanged.connect(self._fill)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)

    def _fill(self):
        q = self.q.text().strip().lower()
        self.list.blockSignals(True); self.list.clear()
        for e in self._emps:
            if q and q not in (e.get("name") or "").lower() and q not in str(e.get("code") or "") and q not in (e.get("phone") or ""):
                continue
            it = QListWidgetItem("%s — %s" % (e["code"], e["name"])); it.setData(Qt.UserRole, e["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if e["id"] in self._checked else Qt.Unchecked)
            self.list.addItem(it)
        self.list.blockSignals(False)

    def _item_changed(self, it):
        eid = it.data(Qt.UserRole)
        (self._checked.add if it.checkState() == Qt.Checked else self._checked.discard)(eid)
        self.all_cb.blockSignals(True); self.all_cb.setChecked(len(self._checked) >= len(self._emps)); self.all_cb.blockSignals(False)

    def _toggle_all(self, state):
        checked = state == Qt.Checked
        self._checked = {e["id"] for e in self._emps} if checked else set()
        self._fill()

    def result_ids(self):
        """None تعني كل الموظفين (مطابقة للسلوك الافتراضي السابق)."""
        return None if len(self._checked) >= len(self._emps) else sorted(self._checked)


class AttendanceSearchPage(Page):
    """فهرس بحثي للموظفين + سجل بصمات: بحث حيّ بالاسم أو الرقم يطلع تفاصيل الحضور/الانصراف يوم بيوم لأي
    مدى تاريخ تحدده (مش بس شهر)، وتحته سجل بصمات خام (كل الموظفين أو المختار فقط) بترتيب الأحدث أولاً مع
    تصنيف تلقائي دخول/خروج/حركة إضافية — يلبّي طلب المستخدم المباشر: "فهرس للموظفين، أبحث وقتيش أجا ووقتيش راح"."""
    DET_H = ["التاريخ", "اليوم", "الوردية", "دخول", "خروج", "الساعات", "تأخير (د)", "خروج مبكر (د)", "إضافي (س)", "الحالة"]
    LOG_H = ["الوقت", "الموظف", "القسم", "الجهاز", "الحالة"]
    KIND_AR = {"in": "دخول", "out": "خروج", "midout": "خروج بإذن", "midin": "عودة من إذن", "mid": "حركة إضافية"}
    KIND_COL = {"in": "#16a34a", "out": "#2563EB", "midout": "#ca8a04", "midin": "#0d9488", "mid": "#ca8a04"}

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "فهرس الحضور والبحث", "ابحث باسم الموظف أو رقمه لمعرفة وقت حضوره وانصرافه بأي مدى تاريخ، وتحته سجل بصمات كل الموظفين")
        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText(T("🔍 اكتب اسم الموظف أو رقمه ..."))
        # خلل كان يمنع الكتابة في حقل البحث: refresh() كانت تُعطِّل self.search نفسه أثناء التحميل بالخلفية،
        # فإذا كتب المستخدم بسرعة (كل حرف يُشغّل تحميلاً) يصطدم بحقل معطَّل لحظياً وتُفقد بعض الأحرف المكتوبة.
        # الحل: مؤقّت تأخير قصير (debounce) يجمع الكتابة السريعة بدل تشغيل تحميل عند كل حرف، وحقل البحث نفسه
        # لم يعد ضمن الحقول التي تُعطَّل أثناء التحميل (انظر refresh أدناه).
        self._search_timer = QTimer(self); self._search_timer.setSingleShot(True); self._search_timer.setInterval(220)
        self._search_timer.timeout.connect(self._fill_matches)
        self.search.textChanged.connect(lambda: self._search_timer.start())
        self.emp = QComboBox(); self.emp.setMinimumWidth(220); self.emp.currentIndexChanged.connect(self.refresh)
        today = date.today()
        self.d1 = QDateEdit(QDate(today.year, today.month, 1)); self.d2 = QDateEdit(QDate(today.year, today.month, today.day))
        for d in (self.d1, self.d2):
            d.setCalendarPopup(True); d.setDisplayFormat("yyyy-MM-dd"); d.dateChanged.connect(self.refresh)
        top.addWidget(self.search, 1); top.addWidget(self.emp, 1)
        top.addWidget(QLabel(T("من"))); top.addWidget(self.d1); top.addWidget(QLabel(T("إلى"))); top.addWidget(self.d2)
        top.addWidget(btn("🖨 طباعة", self.print_, perm="export")); top.addWidget(btn("📄 PDF", self.pdf, perm="export")); top.addWidget(btn("📊 Excel", self.xlsx, perm="export")); self.v.addLayout(top)
        g = QHBoxLayout(); self.c = [card(0, t, a) for t, a in (("أيام حضور", "#16a34a"), ("أيام غياب", "#dc2626"), ("أيام تأخير", "#ca8a04"), ("ساعات العمل", "#2563EB"), ("ساعات إضافية", "#2563EB"))]
        [g.addWidget(c) for c in self.c]; self.v.addLayout(g)
        # تقرير مُجمَّع لعدة موظفين معاً (الكل أو عدد محدَّد بخانات اختيار) بنفس مدى التاريخ أعلاه — طلب
        # المستخدم المباشر: "خيار موجود خانة موظفين كلهم أو عدد محدد من الموظفين من تاريخ كذا لتاريخ كذا".
        rep = QHBoxLayout(); self.report_ids = None
        rep.addWidget(QLabel("<b>تقرير مُجمَّع لعدة موظفين:</b>"))
        self.pick_btn = btn("👥 اختيار الموظفين", self.pick_employees); top.insertWidget(2, self.pick_btn)
        self.pick_lbl = QLabel(""); self.pick_lbl.setObjectName("hint"); rep.addWidget(self.pick_lbl); rep.addStretch()
        rep.addWidget(btn("🖨 طباعة", self.combined_print, perm="export"))
        rep.addWidget(btn("📄 PDF", self.combined_pdf, perm="export"))
        rep.addWidget(btn("📊 Excel", self.combined_xlsx, perm="export"))
        self.v.addLayout(rep)
        # تقرير مصفوفة: التاريخ أعلى وتحته عدد ساعات دوام كل موظف بذلك اليوم — نفس شكل الصورة المرجعية
        # التي أرسلها المستخدم بالضبط (تاريخ/اسم موظف/ساعات الدوام بكل عمود تاريخ).
        mx = QHBoxLayout(); mx.addWidget(QLabel(T("<b>تقرير مصفوفة (التاريخ أعلى × ساعات كل يوم):</b>"))); mx.addStretch()
        mx.addWidget(btn("🖨 طباعة", self.matrix_print, perm="export"))
        mx.addWidget(btn("📄 PDF", self.matrix_pdf, perm="export"))
        mx.addWidget(btn("📊 Excel", self.matrix_xlsx, perm="export"))
        self.v.addLayout(mx); self._update_pick_label()
        tabs = QTabWidget()
        self.t = make_table(self.DET_H); tabs.addTab(self.t, T("تفاصيل الحضور يوماً بيوم"))
        self.log = make_table(self.LOG_H, False); self.log.horizontalHeader().setStretchLastSection(True); tabs.addTab(self.log, T("سجل البصمات"))
        self.v.addWidget(tabs, 1)
        self.cur_rows = (self.DET_H, []); self._fill_matches()

    def _fill_matches(self):
        """يعيد بناء قائمة الموظفين المطابقين لنص البحث (بالاسم أو الرقم)، أول دخول بلا فلترة = كل الموظفين
        (لعرض سجل البصمات العام قبل اختيار أحد بعينه)."""
        q = self.search.text().strip()
        cur = self.emp.currentData(); self.emp.blockSignals(True); self.emp.clear()
        self.emp.addItem(T("كل الموظفين (سجل عام)"), None)
        ql = q.lower()
        for e in self.repo.employees():
            if not q or ql in (e.get("name") or "").lower() or q in str(e.get("code") or "") or q in (e.get("phone") or ""):
                self.emp.addItem("%s — %s" % (e["code"], e["name"]), e["id"])
        self.emp.setCurrentIndex(max(self.emp.findData(cur), 0)); self.emp.blockSignals(False)
        self.refresh()

    def refresh(self):
        """سحب سجل البصمات وحساب الحضور (خصوصاً "كل الموظفين (سجل عام)" بوجود مئات الموظفين/آلاف
        البصمات) عملية ثقيلة كانت تُنفَّذ مباشرة على خيط الواجهة في كل فتح للصفحة أو تغيير تاريخ/موظف،
        فتُجمِّد النافذة لثوانٍ ("فهرس الحضور ثقيل، بطول لما يفتح" — شكوى المستخدم المباشرة). نفس حل
        PayrollPage.refresh: تنفيذها بخيط خلفية + منع تكرار الطلب أثناء التحميل."""
        if getattr(self, "_loading", False):
            self._pending_refresh = True  # طلب تحميل جديد وصل أثناء تحميل سابق لا يزال جارياً — يُنفَّذ فور انتهائه بدل تجاهله
            return
        self._loading, self._pending_refresh = True, False
        # ملاحظة: self.search لا يُعطَّل هنا عمداً (كان هذا سبب خلل "ما بيقبل الكتابة" — حقل البحث يبقى
        # قابلاً للكتابة دائماً حتى أثناء تحميل النتائج بالخلفية).
        for w in (self.emp, self.d1, self.d2):
            w.setEnabled(False)
        for c in self.c:
            c.big.setText("⏳")
        eid = self.emp.currentData()
        a, b = self.d1.date().toPython(), self.d2.date().toPython()
        if b < a:
            a, b = b, a
        start, end_excl = a.isoformat() + " 00:00:00", (b + timedelta(days=1)).isoformat() + " 00:00:00"

        def work():
            res = {"det": None, "sum": None}
            if eid:
                e = self.repo.employee(eid)
                shifts = {s["id"]: s for s in self.repo.shifts()}; dflt = next((s for s in shifts.values() if s["active"]), None)
                pats = {p["id"]: p for p in self.repo.patterns()}; fn = A.resolver(e, shifts, pats, dflt)
                punches = [p["ts"] for p in self.repo.punches(start, end_excl) if p["code"] == e["code"]]
                hol = {h["day"]: h["name"] for h in self.repo.holidays()}; lm = self.repo.leave_map().get(eid)
                rows, s = A.range_rows(fn, punches, a, b, hol, None, lm)
                res["det"] = (rows, s)
            res["log"] = self.repo.punch_log(start, end_excl, eid, limit=300)
            return res

        def done(res, err):
            self._loading = False
            for w in (self.emp, self.d1, self.d2):
                w.setEnabled(True)
            if err:
                for c in self.c:
                    c.big.setText("0")
                return say(self, "تعذّر تحميل الفهرس: %s" % err, True)
            if res["det"]:
                rows, s = res["det"]
                for c, k in zip(self.c, ("present", "absent", "late_days", "hours", "ot")):
                    c.big.setText("%g" % round(s[k], 1))
                self.t.setColumnCount(len(self.DET_H)); self.t.setHorizontalHeaderLabels(self.DET_H)
                data = [(r["date"], r["day"], r["shift"], r["first"], r["last"], r["hours"] or "", r["late"] or "", r["early"] or "", r["ot"] or "", r["status"]) for r in rows]
                fill(self.t, data, [STATUS_COL.get(r["kind"]) for r in rows]); self.cur_rows = (self.DET_H, data)
            else:
                for c in self.c:
                    c.big.setText("0")
                self.t.setRowCount(0); self.cur_rows = (self.DET_H, [])
            log = res["log"]
            data = [(r["ts"], r["name"], r["dept"], r["device"], T(self.KIND_AR.get(r["kind"], ""))) for r in log]
            fill(self.log, data, [self.KIND_COL.get(r["kind"]) for r in log])
            if getattr(self, "_pending_refresh", False):
                self._pending_refresh = False; self.refresh()  # وصل تغيير (كتابة/تاريخ) أثناء التحميل — نعيد التحميل فوراً بالقيم الحالية
        run_bg(self, work, done)

    def print_(self):
        h, d = self.cur_rows
        if not d:
            return say(self, "اختر موظفاً أولاً للطباعة.", True)
        print_table(self, "فهرس الحضور %s" % self.emp.currentText(), h, d)

    def pdf(self):
        h, d = self.cur_rows
        if not d:
            return say(self, "اختر موظفاً أولاً لتصدير تفاصيله.", True)
        export_pdf(self, "فهرس الحضور %s" % self.emp.currentText(), h, d, "attendance_search")

    def xlsx(self):
        h, d = self.cur_rows
        if not d:
            return say(self, "اختر موظفاً أولاً لتصدير تفاصيله.", True)
        export_xlsx(self, "فهرس الحضور %s" % self.emp.currentText(), h, d, "attendance_search")

    # -------- تقرير مُجمَّع لعدة موظفين (الكل أو تحديد) --------
    COMBINED_H = ["الموظف"] + DET_H

    def pick_employees(self):
        dlg = EmployeePickerDialog(self.repo, self.report_ids)
        if dlg.exec() == QDialog.Accepted:
            self.report_ids = dlg.result_ids(); self._update_pick_label()

    def _update_pick_label(self):
        self.pick_lbl.setText(T("كل الموظفين") if self.report_ids is None else (T("%d موظف محدَّد") % len(self.report_ids)))

    def _report_range(self):
        a, b = self.d1.date().toPython(), self.d2.date().toPython()
        return (b, a) if b < a else (a, b)

    def _combined_rows(self, a, b):
        start, end_excl = a.isoformat() + " 00:00:00", (b + timedelta(days=1)).isoformat() + " 00:00:00"
        emps = [self.repo.employee(i) for i in self.report_ids] if self.report_ids else self.repo.employees()
        emps = [e for e in emps if e]
        shifts = {s["id"]: s for s in self.repo.shifts()}; dflt = next((s for s in shifts.values() if s["active"]), None)
        pats = {p["id"]: p for p in self.repo.patterns()}
        hol = {h["day"]: h["name"] for h in self.repo.holidays()}; lmap = self.repo.leave_map()
        by_code = {}
        for p in self.repo.punches(start, end_excl):
            by_code.setdefault(p["code"], []).append(p["ts"])
        rows = []
        for e in emps:
            fn = A.resolver(e, shifts, pats, dflt)
            rrows, _ = A.range_rows(fn, by_code.get(e["code"], []), a, b, hol, None, lmap.get(e["id"]))
            rows.extend((e["name"], r["date"], r["day"], r["shift"], r["first"], r["last"], r["hours"] or "", r["late"] or "", r["early"] or "", r["ot"] or "", r["status"]) for r in rrows)
        return rows

    def _run_combined(self, cb):
        """تُنفَّذ بخيط خلفية (نفس حل تجميد فهرس الحضور بـ refresh) مع تنبيه "جارٍ التجهيز... انتظر
        قليلاً" بدل تجميد الواجهة لثوانٍ عند اختيار كل الموظفين أو عدد كبير منهم — طلب المستخدم المباشر."""
        a, b = self._report_range(); title = "تقرير الحضور %s ← %s" % (a.isoformat(), b.isoformat())
        self.pick_btn.setEnabled(False); self.pick_lbl.setText(T("⏳ جارٍ تجهيز التقرير... انتظر قليلاً"))

        def work():
            return self._combined_rows(a, b)

        def done(rows, err):
            self.pick_btn.setEnabled(True); self._update_pick_label()
            if err:
                return say(self, "تعذّر تجهيز التقرير: %s" % err, True)
            if not rows:
                return say(self, "لا توجد بيانات بهذا المدى للموظفين المختارين.", True)
            cb(self.COMBINED_H, rows, title)
        run_bg(self, work, done)

    def combined_print(self):
        self._run_combined(lambda h, d, title: print_table(self, title, h, d))

    def combined_pdf(self):
        self._run_combined(lambda h, d, title: export_pdf(self, title, h, d, "attendance_combined"))

    def combined_xlsx(self):
        self._run_combined(lambda h, d, title: export_xlsx(self, title, h, d, "attendance_combined"))

    # -------- تقرير مصفوفة: التاريخ أعلى (عمود لكل يوم)، الموظف بجانب الاسم، وعدد ساعات الدوام بكل يوم
    # بنفس خلية التاريخ — طلب المستخدم المباشر مع صورة مرجعية بنفس الشكل بالضبط (تاريخ اليوم بالأعلى،
    # اسم الموظف، وعدد ساعات الدوام تحت كل تاريخ).
    def _matrix_report(self, a, b):
        start, end_excl = a.isoformat() + " 00:00:00", (b + timedelta(days=1)).isoformat() + " 00:00:00"
        emps = [self.repo.employee(i) for i in self.report_ids] if self.report_ids else self.repo.employees()
        emps = [e for e in emps if e]
        shifts = {s["id"]: s for s in self.repo.shifts()}; dflt = next((s for s in shifts.values() if s["active"]), None)
        pats = {p["id"]: p for p in self.repo.patterns()}
        hol = {h["day"]: h["name"] for h in self.repo.holidays()}; lmap = self.repo.leave_map()
        by_code = {}
        for p in self.repo.punches(start, end_excl):
            by_code.setdefault(p["code"], []).append(p["ts"])
        days = []; d = a
        while d <= b:
            days.append(d); d += timedelta(days=1)
        headers = ["اسم الموظف"] + [dd.strftime("%d/%m/%Y") for dd in days]
        rows = []
        for e in emps:
            fn = A.resolver(e, shifts, pats, dflt)
            rrows, _ = A.range_rows(fn, by_code.get(e["code"], []), a, b, hol, None, lmap.get(e["id"]))
            hmap = {r["date"]: (r["hours"] or 0) for r in rrows}
            rows.append([e["name"]] + [("%g" % hmap[dd.isoformat()]) if hmap.get(dd.isoformat()) else "0" for dd in days])
        return headers, rows

    def _run_matrix(self, cb):
        a, b = self._report_range(); title = "ساعات الدوام اليومية %s ← %s" % (a.isoformat(), b.isoformat())
        self.pick_btn.setEnabled(False); self.pick_lbl.setText(T("⏳ جارٍ تجهيز تقرير المصفوفة... انتظر قليلاً"))

        def work():
            return self._matrix_report(a, b)

        def done(res, err):
            self.pick_btn.setEnabled(True); self._update_pick_label()
            if err:
                return say(self, "تعذّر تجهيز التقرير: %s" % err, True)
            headers, rows = res
            if not rows:
                return say(self, "لا توجد بيانات بهذا المدى للموظفين المختارين.", True)
            cb(headers, rows, title)
        run_bg(self, work, done)

    def matrix_print(self):
        self._run_matrix(lambda h, d, title: print_table(self, title, h, d))

    def matrix_pdf(self):
        self._run_matrix(lambda h, d, title: export_pdf(self, title, h, d, "attendance_matrix"))

    def matrix_xlsx(self):
        self._run_matrix(lambda h, d, title: export_xlsx(self, title, h, d, "attendance_matrix"))


class PayrollPage(Page):
    HEAD = ["الرقم", "الموظف", "النوع", "الساعات", "إضافي آلي (س)", "غياب+بدون راتب", "الأساسي", "خصم الغياب", "أجر الإضافي", "إضافي يدوي", "بدلات", "مكافآت", "خصومات", "قسط السلفة", "تأمين", "ضريبة", "الصافي"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "كشف الرواتب", "بالساعة: الساعات × الأجر | شهري: الأساسي − خصم الغياب — يضاف الإضافي (بسعره الخاص إن وُجد) والبدلات والمكافآت، ويُخصم الخصومات والسلفة والتأمين والضريبة")
        top = QHBoxLayout(); self.m = QComboBox(); self.m.addItems(month_choices()); self.m.currentIndexChanged.connect(self.refresh)
        top.addWidget(QLabel("الشهر")); top.addWidget(self.m); top.addStretch(); self.total = QLabel(""); top.addWidget(self.total)
        top.addWidget(btn("📋 تفاصيل الراتب الشهري", self.details)); top.addWidget(btn("🧾 قسيمة الراتب", self.slip, perm="export")); top.addWidget(btn("📊 مقارنة شهرية", self.compare)); top.addWidget(btn("💬 واتساب", self.whatsapp, perm="export"))
        top.addWidget(btn("🖨 طباعة", self.print_, perm="export")); top.addWidget(btn("📄 PDF", self.pdf, perm="export")); top.addWidget(btn("📊 Excel", self.xlsx, perm="export")); self.v.addLayout(top)
        self.t = make_table(self.HEAD, False); self.t.horizontalHeader().setStretchLastSection(False); self.t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); self.v.addWidget(self.t, 1); self.data = []; self.res = []; self.refresh()

    def refresh(self):
        """حساب رواتب كل الموظفين (شهر كامل × كل الموظفين) عملية ثقيلة حسابياً — كانت تُنفَّذ مباشرة على
        خيط الواجهة في كل مرة تُفتح هذه الصفحة أو يتغيّر الشهر، فتُجمِّد النافذة (علامة "لا يستجيب" +
        شاشة سوداء) مع عدد موظفين كبير، تماماً كمشكلة التعليق عند الإغلاق اللي صُلحت سابقاً. الحل نفسه:
        تنفيذها بخيط خلفية ومنع تكرار الطلب أثناء التحميل."""
        if getattr(self, "_loading", False):
            return
        self._loading = True
        self.m.setEnabled(False); self.total.setText(T("⏳ جارٍ حساب الرواتب ..."))
        month = self.m.currentText()

        def done(res, err):
            self._loading = False; self.m.setEnabled(True)
            if err:
                self.total.setText(""); return say(self, "تعذّر حساب الرواتب: %s" % err, True)
            self.res = res
            self.data = [(x["emp"]["code"], x["emp"]["name"], "بالساعة" if x["emp"]["salary_type"] == "hourly" else "شهري", x["s"]["hours"], x["s"]["ot"], x["s"]["absent"] + x["s"]["unpaid_days"],
                          x["pay"]["gross"], x["pay"]["deduct"], x["pay"]["ot_pay"], x["pay"]["ot_manual"], x["pay"]["allow"], x["pay"]["bonus"], x["pay"]["other_deduct"],
                          x["pay"]["loan"], x["pay"]["ins"], x["pay"]["tax"], x["pay"]["net"]) for x in self.res]
            fill(self.t, self.data); self.total.setText("<b>إجمالي الصافي: %.2f</b>" % sum(r[-1] for r in self.data))
        run_bg(self, lambda: A.month_all(self.repo, month), done)

    def _rows_with_total(self):
        return self.data + [("", "الإجمالي") + ("",) * 14 + (round(sum(r[-1] for r in self.data), 2),)] if self.data else []

    def print_(self):
        print_table(self, "كشف الرواتب %s" % self.m.currentText(), self.HEAD, self._rows_with_total())

    def pdf(self):
        if export_pdf(self, "كشف الرواتب %s" % self.m.currentText(), self.HEAD, self._rows_with_total(), "payroll_%s" % self.m.currentText()):
            self.log("تصدير كشف رواتب %s" % self.m.currentText())

    def xlsx(self):
        if export_xlsx(self, "كشف الرواتب %s" % self.m.currentText(), self.HEAD, self._rows_with_total(), "payroll_%s" % self.m.currentText()):
            self.log("تصدير كشف رواتب %s" % self.m.currentText())

    def details(self):
        """تفاصيل الراتب الشهري لموظف واحد: جدول حركات مرقّم (استحقاق/استقطاع) + إجمالي، بنفس شكل
        "تفاصيل الراتب الشهري" بالبرنامج القديم المرجعي (كود حركة لكل بند + عمودي استحقاق/استقطاع)."""
        i = self.t.currentRow()
        if not (0 <= i < len(self.res)):
            return say(self, "اختر موظفاً من الجدول أولاً")
        x = self.res[i]
        d = QDialog(self); d.setWindowTitle(T("تفاصيل الراتب الشهري")); fit_window(d, 560, 460, margin=24, min_w=0, min_h=0); v = QVBoxLayout(d)
        e, s = x["emp"], x["s"]
        v.addWidget(dialog_header(T("تفاصيل الراتب الشهري"), "money", "#2563EB", "#2563EB", "%s (%s) — %s" % (e["name"], e["code"], self.m.currentText())))
        tb = make_table(["الرقم", "وصف الحركة", "استحقاق", "استقطاع"], False); tb.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); v.addWidget(tb, 1)
        rows, tot_cr, tot_db = _slip_rows(x), 0.0, 0.0
        data = []
        for n, (label, amount) in enumerate(rows, 101):
            cr, db = (amount, 0.0) if amount >= 0 else (0.0, -amount); tot_cr += cr; tot_db += db
            if cr or db:
                data.append((str(n), label, ("%.2f" % cr) if cr else "", ("%.2f" % db) if db else ""))
        fill(tb, data)
        tot = QLabel("<b>إجمالي الاستحقاق: %.2f &nbsp;&nbsp; إجمالي الاستقطاع: %.2f &nbsp;&nbsp; الصافي: %.2f</b>" % (tot_cr, tot_db, tot_cr - tot_db))
        v.addWidget(tot)
        v.addWidget(QLabel("أيام الحضور %d | الغياب %d | إجازات %d | التأخير %d دقيقة | الساعات %g | الإضافي %g" % (
            s["present"], s["absent"], s["leave_days"] + s["unpaid_days"], s["late_min"], s["hours"], s["ot"])))
        bb = ar(QDialogButtonBox(QDialogButtonBox.Close)); bb.rejected.connect(d.reject); bb.accepted.connect(d.accept); v.addWidget(bb)
        d.exec()

    def slip(self):
        i = self.t.currentRow()
        if not (0 <= i < len(self.res)):
            return say(self, "اختر موظفاً من الجدول أولاً")
        if not self.need("export"):
            return
        x = self.res[i]; path, _ = QFileDialog.getSaveFileName(self, "قسيمة الراتب", "payslip_%s_%s.pdf" % (x["emp"]["code"], self.m.currentText()), "PDF (*.pdf)")
        if path:
            save_slip(path, self.m.currentText(), x, self.lc.info.get("name", "") if getattr(self.lc, "info", None) else ""); self.log("قسيمة راتب %s" % x["emp"]["code"]); say(self, "تم الحفظ:\n" + path)

    def whatsapp(self):
        """ينسخ القسيمة ويفتح محادثة الموظف؛ المستخدم يلصق ويرسل بنفسه (الراتب لا يوضع في الرابط)."""
        i = self.t.currentRow()
        if not (0 <= i < len(self.res)):
            return say(self, "اختر موظفاً من الجدول أولاً")
        if not self.need("export"):
            return
        x = self.res[i]; e = x["emp"]
        number = hrx.wa_number(e.get("phone"), self.repo.setting("wa_country_code", "970"))
        if not number:
            return say(self, "لا يوجد رقم هاتف صالح لهذا الموظف.", True)
        lines = ["قسيمة راتب %s" % self.m.currentText(), "%s (%s)" % (e["name"], e["code"])]
        lines += ["%s: %.2f" % (label, amount) for label, amount in _slip_rows(x) if amount]
        lines.append("الصافي: %.2f" % x["pay"]["net"])
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText("\n".join(lines))
        say(self, "نُسخت القسيمة. ستُفتح المحادثة مع %s: الصق (Ctrl+V) ثم أرسل." % e["name"])
        QDesktopServices.openUrl(QUrl("https://wa.me/" + number)); self.log("قسيمة واتساب %s" % e["code"])

    def compare(self):
        """مقارنة صافي راتب موظف واحد عبر آخر 6 أشهر — بار بسيط بعرض نسبي بدل مكتبة رسم بيانية خارجية
        (طلب المستخدم: مقارنة الراتب شهر عن شهر)."""
        i = self.t.currentRow()
        if not (0 <= i < len(self.res)):
            return say(self, "اختر موظفاً من الجدول أولاً")
        emp = self.res[i]["emp"]
        months = month_choices(6)[::-1]
        vals = []
        for mo in months:
            out = A.month_all(self.repo, mo, emp_id=emp["id"])
            vals.append(out[0]["pay"]["net"] if out else 0.0)
        d = QDialog(self); d.setWindowTitle(T("مقارنة راتب %s — آخر 6 أشهر" % emp["name"])); fit_window(d, 480, 360, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(d)
        v.addWidget(dialog_header(T("مقارنة الراتب"), "chart", "#2563EB", "#2563EB", "%s — آخر 6 أشهر" % emp["name"]))
        mx = max(vals) or 1
        for mo, val in zip(months, vals):
            row = QHBoxLayout(); row.addWidget(QLabel(mo))
            bar = QFrame(); bar.setObjectName("card"); bar.setFixedHeight(18)
            bar.setMinimumWidth(max(4, int(360 * (val / mx)))); bar.setMaximumWidth(max(4, int(360 * (val / mx))))
            row.addWidget(bar); row.addWidget(QLabel("%.2f" % val)); row.addStretch(); v.addLayout(row)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Close)); bb.rejected.connect(d.reject); bb.accepted.connect(d.accept); v.addWidget(bb)
        d.exec()


def _slip_rows(x):
    """بنود الراتب التفصيلية (البند، القيمة) لموظف واحد بشهر — موجبة = استحقاق، سالبة = استقطاع.
    مستخدمة في قسيمة PDF (save_slip) وفي جدول "تفاصيل الراتب الشهري" على الشاشة (PayrollPage.details) معاً."""
    s, p = x["s"], x["pay"]
    return [("الأساسي / أجر الساعات", p["gross"]), ("خصم الغياب والإجازة بدون راتب", -p["deduct"]), ("البدلات", p["allow"]), ("أجر الإضافي الآلي (%g س × %g)" % (s["ot"], p["ot_rate"]), p["ot_pay"]),
            ("إضافي يدوي (%g س)" % p["ot_manual_hours"], p["ot_manual"]), ("المكافآت", p["bonus"]), ("الخصومات", -p["other_deduct"]), ("قسط السلفة", -p["loan"]), ("التأمين", -p["ins"]), ("الضريبة", -p["tax"])]


def save_slip(path, month, x, company=""):
    e, s, p = x["emp"], x["s"], x["pay"]
    rows = _slip_rows(x)
    img, cname = _company_brand_html()
    company = cname or company  # اسم الشركة من "بيانات الشركة" أولى من اسم الترخيص لو انحفظ
    head = "<table width='100%%'><tr><td>%s</td></tr></table>" % img if img else ""
    # نفس لون هوية AUREX HR PRO البنفسجي-الكهربائي (#2563EB) بدل الكحلي القديم (#1B3D5C) بقسيمة الراتب،
    # وخلفية خانة الصافي صارت لافندر فاتح (#F4F6F8) بدل الأزرق الباهت القديم (#F4F6F8) ليطابق الهوية.
    html = "<html dir='rtl'><body style='font-family:Segoe UI;font-size:10pt'>%s<h2 style='color:#2563EB'>قسيمة راتب — %s</h2><p>%s</p>" % (head, month, company)
    html += "<p><b>الموظف:</b> %s (%s) &nbsp; <b>المسمى:</b> %s</p><p>أيام الحضور %d | الغياب %d | إجازات %d | التأخير %d دقيقة | الساعات %g | الإضافي %g</p>" % (
        e["name"], e["code"], e["job_title"], s["present"], s["absent"], s["leave_days"] + s["unpaid_days"], s["late_min"], s["hours"], s["ot"])
    html += "<table border='1' cellspacing='0' cellpadding='6' width='100%'><tr style='background:#2563EB;color:white'><th>البند</th><th>المبلغ</th></tr>"
    for k, v in rows:
        if v:
            html += "<tr><td>%s</td><td align='center'>%.2f</td></tr>" % (k, v)
    html += "<tr style='background:#F4F6F8'><td><b>الصافي</b></td><td align='center'><b>%.2f</b></td></tr></table><p style='color:#666'>Osama Zidan — IT &amp; Communication Technology</p></body></html>" % p["net"]
    doc = QTextDocument(); doc.setHtml(html); w = QPdfWriter(path); w.setPageSize(QPageSize(QPageSize.A4)); doc.print_(w)


class PatternsDialog(QDialog):
    """أنظمة التناوب: دورة أيام، كل يوم = وردية أو راحة. مثال: 3 صباحي + 3 مسائي + يومان راحة."""
    def __init__(self, repo):
        super().__init__(); self.repo = repo; self.setWindowTitle(T("أنظمة التناوب")); fit_window(self, 620, 560, margin=24, min_w=0, min_h=0); v = QVBoxLayout(self)
        v.addWidget(dialog_header(T("أنظمة التناوب"), "cycle", "#2563EB", "#2563EB"))
        v.addWidget(QLabel("اصنع نظاماً يتكرر تلقائياً. ثم اختره للموظف في بطاقته مع تاريخ أول يوم من الدورة (يمكن تحريك البداية بين الموظفين ليتبادلوا)."))
        self.t = make_table(["النظام", "الدورة (أيام)", "الشكل"]); v.addWidget(self.t)
        r = QHBoxLayout()
        for text, fn in (("➕ نظام جديد", self.add), ("✏️ تعديل", self.edit), ("🗑 حذف", self.rm)):
            r.addWidget(btn(text, fn))
        r.addStretch(); v.addLayout(r)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Close)); bb.rejected.connect(self.reject); v.addWidget(bb); self.load()

    def load(self):
        sn = {s["id"]: s["name"] for s in self.repo.shifts()}; self.rows = self.repo.patterns()
        fill(self.t, [(p["name"], len(p["cyc"]), " ".join(("راحة" if c == 0 else sn.get(c, "؟")) for c in p["cyc"])) for p in self.rows])

    def cur(self):
        i = self.t.currentRow(); return self.rows[i] if 0 <= i < len(self.rows) else None

    def add(self):
        d = PatternEditor(self.repo)
        if d.exec() == QDialog.Accepted:
            self.load()

    def edit(self):
        p = self.cur()
        if p and PatternEditor(self.repo, p).exec() == QDialog.Accepted:
            self.load()

    def rm(self):
        p = self.cur()
        if p and ask(self, "حذف النظام؟ الموظفون عليه سيعودون لورديتهم الثابتة."):
            self.repo.delete_pattern(p["id"]); self.load()


class PatternEditor(QDialog):
    def __init__(self, repo, pat=None):
        super().__init__(); self.repo, self.pat = repo, pat; self.setWindowTitle(T("نظام تناوب")); fit_window(self, 480, 560, margin=24, min_w=0, min_h=0); v = QVBoxLayout(self)
        v.addWidget(dialog_header(T("نظام تناوب جديد") if not pat else T("تعديل نظام التناوب"), "cycle", "#2563EB", "#2563EB"))
        shifts = repo.shifts()
        if not shifts:
            say(self, "أضف وردية واحدة على الأقل أولاً (مثلاً صباحية ومسائية).", True)
        self.name = QLineEdit(pat["name"] if pat else ""); self.name.setPlaceholderText("مثال: 3 مسائي / 3 صباحي / يومان راحة"); v.addWidget(self.name)
        g = QHBoxLayout(); self.a, self.b = QComboBox(), QComboBox()
        for cb in (self.a, self.b):
            [cb.addItem(s["name"], s["id"]) for s in shifts]
        if len(shifts) > 1:
            self.b.setCurrentIndex(1)
        self.na, self.nb, self.nr = QSpinBox(), QSpinBox(), QSpinBox()
        for sp, val in ((self.na, 3), (self.nb, 3), (self.nr, 2)):
            sp.setRange(0, 14); sp.setValue(val)
        for w in (QLabel("أيام"), self.na, self.a, QLabel("ثم"), self.nb, self.b, QLabel("ثم راحة"), self.nr, btn("توليد", self.gen)):
            g.addWidget(w)
        v.addLayout(g)
        self.t = make_table(["اليوم", "الوردية"], False); self.t.horizontalHeader().setStretchLastSection(True); v.addWidget(self.t, 1); self.cyc = list(pat["cyc"]) if pat else []
        r = QHBoxLayout()
        for text, fn in (("➕ يوم", self.add_day), ("➖ آخر يوم", self.del_day), ("⟳ تبديل اليوم المحدد", self.cycle_day)):
            r.addWidget(btn(text, fn))
        r.addStretch(); v.addLayout(r)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.save); bb.rejected.connect(self.reject); v.addWidget(bb); self.draw()

    def gen(self):
        self.cyc = [self.a.currentData() or 0] * self.na.value() + [self.b.currentData() or 0] * self.nb.value() + [0] * self.nr.value(); self.draw()

    def draw(self):
        sn = {s["id"]: s["name"] for s in self.repo.shifts()}
        fill(self.t, [(str(i + 1), "راحة" if c == 0 else sn.get(c, "؟")) for i, c in enumerate(self.cyc)], ["#55636F" if c == 0 else None for c in self.cyc])

    def add_day(self):
        self.cyc.append(self.a.currentData() or 0); self.draw()

    def del_day(self):
        if self.cyc:
            self.cyc.pop(); self.draw()

    def cycle_day(self):
        i = self.t.currentRow()
        if 0 <= i < len(self.cyc):
            opts = [0] + [s["id"] for s in self.repo.shifts()]; self.cyc[i] = opts[(opts.index(self.cyc[i]) + 1) % len(opts)] if self.cyc[i] in opts else 0; self.draw(); self.t.setCurrentCell(i, 0)

    def save(self):
        try:
            self.repo.save_pattern(self.pat["id"] if self.pat else None, self.name.text(), self.cyc)
        except ValueError as e:
            return say(self, str(e), True)
        self.accept()
