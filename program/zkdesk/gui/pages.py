"""صفحات البرنامج الزجاجية: لوحة التحكم، الموظفون، الأقسام، الورديات، الأجهزة، الحضور والتقارير، الرواتب."""
import base64, os
from datetime import date, datetime, timedelta
from PySide6.QtCore import QDate, QEvent, QObject, QPoint, QRect, QRectF, QSize, QThread, QTime, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QFont, QFontMetrics, QIcon, QPageLayout, QPainter, QPen, QPixmap, QTextDocument
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QCompleter, QStyledItemDelegate, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QFrame, QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QTableWidget, QTableWidgetItem, QTimeEdit, QVBoxLayout, QWidget)
from .. import attendance as A, export, fieldperms, hrx, perms, repo as repo_mod, zkdevice
from ..i18n import T, get_lang
from . import pdf, theme

SYNC = False            # الاختبارات تضبطه True لتنفيذ العمليات الطويلة بدون خيوط
IMAGE_MODE = [None]          # يضبطه زر «صورة» ثم يستهلكه export_pdf (انظر hrplus.add_image_buttons)
STATUS_COL = {"man_full": "#16a34a", "man_exit": "#ca8a04", "man_only": "#dc2626", "leave": "#0d9488", "unpaid": "#d97706", "present": "#16a34a", "late": "#ca8a04", "absent": "#dc2626", "off": "#55636F", "incomplete": "#d97706", "offwork": "#2563EB", "pending": "#55636F"}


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


QUIET = [False]         # 100.32.0: exportbar.capture يكتم رسائل «تم الحفظ» أثناء أخذ ملف مؤقت للمعاينة/الطباعة


def say(parent, text, error=False, title="AUREX HR PRO"):
    if QUIET[0]:
        return
    if SYNC:                                  # اختبارات: بلا نوافذ حاجبة
        LAST_MSG.append((title, text, error)); return
    # نبني الصندوق يدوياً بدل تمرير StandardButtons الافتراضية: على وندوز بلغة نظام إنجليزية كانت كلمة
    # "OK" تظهر كما هي رغم أن كل البرنامج عربي بالكامل (وحتى نوافذ أخرى بالبرنامج نفسه تستعمل "موافق")
    # — تناقض لغوي واضح بالتصميم. هذا يفرض زر "موافق" دائماً بغض النظر عن لغة نظام التشغيل.
    body = T(text)
    if error:                                 # 100.56.0: رسالة الخطأ تقول ماذا تفعل أيضاً
        from ..errhint import hint
        act = hint(text)
        if act:
            body += "\n\n" + T(act)
    box = QMessageBox(QMessageBox.Critical if error else QMessageBox.Information, T(title), body, parent=parent)
    box.addButton(T("موافق"), QMessageBox.AcceptRole)
    box.exec()


ASK_VERBS = ("حذف", "اعتماد", "إقفال", "مسح", "إلغاء ربط", "إلغاء", "استرجاع", "إيقاف")


def ask(parent, text):
    # نفس السبب أعلاه: QMessageBox.question() الافتراضية تُظهر "Yes"/"No" بالإنجليزي على نظام إنجليزي
    # بدل "نعم"/"لا" — فنبني الصندوق يدوياً بزرّين عربيين صريحين ليبقى شكل كل نوافذ التأكيد متّسقاً.
    # 100.56.0: زر بفعل واضح بدل «نعم/لا»: «حذف» و«تراجع» لما يبدأ السؤال بفعل معروف، وتنبيه أن الحذف نهائي.
    msg = T(text); verb = next((v for v in ASK_VERBS if text.startswith(v)), "")
    if not verb:                                                   # نص مترجم مسبقاً (الوضع الإنجليزي): نتعرّف على الفعل من ترجمته
        verb = next((v for v in ASK_VERBS if T(v) != v and text.lower().startswith(T(v).lower())), "")
    if verb == "حذف" and T("لا يمكن التراجع عن الحذف.") not in msg:
        msg += "\n\n" + T("لا يمكن التراجع عن الحذف.")
    box = QMessageBox(QMessageBox.Warning if verb == "حذف" else QMessageBox.Question, T("تأكيد"), msg, parent=parent)
    yes_btn = box.addButton(T(verb) if verb else T("نعم"), QMessageBox.DestructiveRole if verb == "حذف" else QMessageBox.YesRole)
    box.addButton(T("تراجع") if verb else T("لا"), QMessageBox.NoRole)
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


class CheckHeader(QHeaderView):
    """عمود الترقيم + مربع صح دائم بكل صف: الضغط على المربع يحدّد/يلغي الصف دون مسح بقية المحدد."""
    def __init__(self, table):
        super().__init__(Qt.Vertical, table); self.t = table; self.setSectionsClickable(True)

    def paintSection(self, painter, rect, i):
        painter.save()
        on = self.t.selectionModel().isRowSelected(i, self.t.rootIndex()) if self.t.selectionModel() else False
        box = QRect(rect.left() + 6, rect.center().y() - 8, 16, 16)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor("#B8892B" if on else "#94A3B8")); painter.setBrush(QColor("#B8892B") if on else Qt.transparent)
        painter.drawRoundedRect(box, 4, 4)
        if on:
            painter.setPen(QPen(QColor("#ffffff"), 2)); painter.drawPolyline([QPoint(box.left() + 3, box.center().y()), QPoint(box.left() + 7, box.bottom() - 3), QPoint(box.right() - 3, box.top() + 4)])
        painter.setPen(QColor("#64748B")); painter.drawText(QRect(box.right() + 4, rect.top(), rect.width() - 26, rect.height()), Qt.AlignCenter, str(i + 1))
        painter.restore()

    def mousePressEvent(self, e):
        i = self.logicalIndexAt(e.position().toPoint().y())
        if i >= 0 and self.t.selectionModel():
            from PySide6.QtCore import QItemSelectionModel as S
            self.t.selectionModel().select(self.t.model().index(i, 0), S.Toggle | S.Rows); self.viewport().update(); self.t.viewport().update()
            e.accept()
        else:
            super().mousePressEvent(e)


def make_table(headers, stretch=True):
    t = QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels([T(h) for h in headers])
    t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setAlternatingRowColors(True); t.setShowGrid(False)
    t.setSelectionMode(QAbstractItemView.ExtendedSelection)          # تحديد واحد أو أكثر (Ctrl/Shift أو أيقونة «تحديد»)
    vh = CheckHeader(t); t.setVerticalHeader(vh); vh.setVisible(True); vh.setFixedWidth(58); vh.setObjectName("rownum")   # ترتيب 1، 2، 3 ... بكل الجداول
    h = t.horizontalHeader(); h.setSectionResizeMode(QHeaderView.Stretch if stretch else QHeaderView.ResizeToContents); vh.setDefaultSectionSize(34); t.itemSelectionChanged.connect(vh.viewport().update)
    return t


def two_line(text):
    """100.53.0: عنوان عمود من كلمتين أو أكثر على سطرين (بالجداول الضيقة كان ينقص: «م الحضو»، «ائق التأ»)."""
    w = str(text).split(" ")
    if len(w) < 2:
        return str(text)
    best = min(range(1, len(w)), key=lambda k: abs(len(" ".join(w[:k])) - len(" ".join(w[k:]))))
    return " ".join(w[:best]) + "\n" + " ".join(w[best:])


def debounce(edit, fn, ms=300, instant=None):
    """يؤخّر تنفيذ fn حتى يتوقف المستخدم عن الكتابة ms مللي ثانية — يمنع إعادة بناء جدول كبير مع كل حرف (سبب تعليق البحث).
    instant: دالة اختيارية؛ إن أعادت True (جدول صغير) يُنفَّذ البحث فوراً بلا تأخير."""
    t = QTimer(edit); t.setSingleShot(True); t.setInterval(ms); t.timeout.connect(fn)

    def on_change(*_):
        if instant and instant():
            t.stop(); fn()
        else:
            t.start()
    edit.textChanged.connect(on_change); return t


def hide_rows(t, rule):
    """يخفي/يُظهر صفوف جدول كبير دفعة واحدة بلا إعادة رسم لكل صف (setRowHidden المتكرر كان يعلّق مع آلاف الصفوف)."""
    t.setUpdatesEnabled(False)
    try:
        for i in range(t.rowCount()):
            h = bool(rule(i))
            if t.isRowHidden(i) != h:
                t.setRowHidden(i, h)
    finally:
        t.setUpdatesEnabled(True)


class NumItem(QTableWidgetItem):
    """خلية تُرتَّب عددياً عند الضغط على عنوان العمود (2 قبل 10) وتبقى النصوص كما هي."""
    def __lt__(self, other):
        a, b = self.text().strip(), other.text().strip()
        try:
            return float(a.replace(",", "")) < float(b.replace(",", ""))
        except ValueError:
            return a < b


def empty_state(t, empty, text=None, action=None):
    """101.0.0: جدول فاضي بيعرض رسالة بنصه بدل مساحة بيضا. نص خاص بـ t.setProperty("empty_text", ...)
    وزر اختياري بـ t._empty_action = (النص، الدالة)."""
    ov = getattr(t, "_empty_ov", None)
    if not empty:
        if ov is not None:
            ov.hide()
        return
    if ov is None:
        ov = QWidget(t.viewport()); ov.setObjectName("emptyState"); ov.setAttribute(Qt.WA_TranslucentBackground)
        lay = QVBoxLayout(ov); lay.setAlignment(Qt.AlignCenter); lay.setSpacing(8)
        ov.lbl = QLabel(); ov.lbl.setAlignment(Qt.AlignCenter); ov.lbl.setWordWrap(True)
        ov.lbl.setStyleSheet("color:#64748B;font-size:14px;font-weight:700;background:transparent")
        lay.addWidget(ov.lbl, 0, Qt.AlignCenter)
        ov.btn = None
        act = action or getattr(t, "_empty_action", None)
        if act:
            ov.btn = QPushButton(T(act[0])); ov.btn.setCursor(Qt.PointingHandCursor); ov.btn.clicked.connect(lambda _=False, f=act[1]: f())
            lay.addWidget(ov.btn, 0, Qt.AlignCenter)
        t._empty_ov = ov

        class _Fit(QObject):
            def eventFilter(self, o, e):
                if e.type() == QEvent.Resize:
                    ov.setGeometry(0, 0, o.width(), o.height())
                return False
        ov._fit = _Fit(ov); t.viewport().installEventFilter(ov._fit)
    ov.lbl.setText(T(text or t.property("empty_text") or "لا توجد بيانات لعرضها"))
    ov.setGeometry(0, 0, t.viewport().width(), t.viewport().height()); ov.show(); ov.raise_()


def fill(t, rows, colors=None):
    try:
        empty_state(t, not rows)
    except Exception:
        pass
    t._fill_gen = getattr(t, "_fill_gen", 0) + 1            # 100.39.1: أي تعبئة جديدة بتلغي تكملة fill_progressive القديمة
    h = t.horizontalHeader()
    auto = [j for j in range(t.columnCount()) if h.sectionResizeMode(j) == QHeaderView.ResizeToContents]
    for j in auto:
        h.setSectionResizeMode(j, QHeaderView.Interactive)
    t.setUpdatesEnabled(False)
    srt = t.isSortingEnabled()
    if srt:                                                 # 100.39.1: الترتيب بعد التعبئة مش مع كل خلية (كان يخربط الأسطر)
        t.setSortingEnabled(False)
    t.setRowCount(len(rows))
    _put_rows(t, rows, colors, 0, len(rows), srt)
    if srt:
        t.setSortingEnabled(True)
    for j in auto:
        h.setSectionResizeMode(j, QHeaderView.ResizeToContents)
    t.setUpdatesEnabled(True)


def _put_rows(t, rows, colors, a, b, srt=None):
    # 100.39.1: خلية Qt عادية بدل صنف بايثون لكل خلية، واللغة واللون مرة لكل سطر — جدول 1500 موظف صار ينعبّى أسرع
    # (كل حرف ببحث الموظفين كان ~150ms). الترتيب العددي (NumItem) بس لو الجدول فيه ترتيب مفعّل. ملاحظة: ما منستعمل
    # clone() — نسخة C++ صافية ما بتبلّغ بايثون لما تنحذف، فبيضل غلاف قديم على عنوانها ويطلع لعنصر تاني (خطأ غريب).
    srt = t.isSortingEnabled() if srt is None else srt
    mk = NumItem if srt else QTableWidgetItem
    center = Qt.AlignCenter
    lang = get_lang()
    for i in range(a, b):
        r = rows[i]
        fg = QBrush(QColor(theme.ink(colors[i]))) if colors and colors[i] else None
        for j, c in enumerate(r):
            it = mk("" if c is None else (T(str(c), lang) if isinstance(c, str) else str(c))); it.setTextAlignment(center)
            if fg is not None:
                it.setForeground(fg)
            t.setItem(i, j, it)


def fill_progressive(t, rows, colors=None, row_cb=None, first=400, step=1500):
    """100.39.1: جدول فيه آلاف الأسطر (اعتماد الإضافي ~15 ألف يوم): أول {first} سطر فوراً وعدد الأسطر الكامل
    محجوز (شريط التمرير والتحديد صحيحين)، والباقي بدفعات صغيرة بين الأحداث — الشاشة ما بتعلق.
    row_cb(i) بتنادى لكل سطر بعد ما ينعبّى (تلوين خلية مثلاً). تعبئة جديدة بتلغي تكملة القديمة."""
    n = len(rows)
    if SYNC or n <= first or t.isSortingEnabled():
        fill(t, rows, colors)
        if row_cb:
            for i in range(n):
                row_cb(i)
        return
    fill(t, rows[:first], colors[:first] if colors else None)
    t.setRowCount(n)
    if row_cb:
        for i in range(first):
            row_cb(i)
    gen = t._fill_gen

    def more(a):
        try:
            if getattr(t, "_fill_gen", None) != gen or t.rowCount() != n:
                return
            b = min(n, a + step)
            t.setUpdatesEnabled(False)
            try:
                _put_rows(t, rows, colors, a, b)
                if row_cb:
                    for i in range(a, b):
                        row_cb(i)
            finally:
                t.setUpdatesEnabled(True)
            if b < n:
                QTimer.singleShot(0, lambda: more(b))
        except RuntimeError:                  # الجدول انحذف (الصفحة انسكّرت)
            pass
    QTimer.singleShot(0, lambda: more(first))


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
    w = QFrame(); w.setObjectName("pagehead"); h = QHBoxLayout(w); h.setContentsMargins(20, 14, 20, 14); h.setSpacing(14)
    icon_lbl = QLabel(); icon_lbl.setFixedSize(0, 0); icon_lbl.hide(); h.addWidget(icon_lbl)
    tl = QVBoxLayout(); tl.setContentsMargins(0, 0, 0, 0); tl.setSpacing(0)
    # 100.39.1: محاذاة صريحة حسب لغة الواجهة — عنوان بيبدأ بإنجليزي («SQL Server — …») كان ينزاح لليسار بالعربي
    side = Qt.AlignAbsolute | Qt.AlignVCenter | (Qt.AlignRight if QApplication.isRightToLeft() else Qt.AlignLeft)
    t = QLabel(T(title)); t.setObjectName("pagetitle"); t.setAlignment(side); tl.addWidget(t)
    if hint:
        hn = QLabel(T(hint)); hn.setObjectName("pagehint"); hn.setWordWrap(True); hn.setAlignment(side); tl.addWidget(hn)
    h.addLayout(tl, 1); w._icon_lbl = icon_lbl
    w.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)   # 100.39.1: اللافتة ما بتتمطّط لتحت لما الصفحة فاضية (إعدادات القاعدة المقفلة)
    try:                                              # 100.11.0: حركة أشكال فوق لافتة كل قسم
        from .bg import BannerFX
        w._fx = BannerFX(w)
    except Exception:
        pass
    return w


def hero_stat(page, cap, value="0"):
    """رقم + عنوان داخل شريط الصفحة الملوّن (تصميم 10.10.0). يرجع الإطار وعليه .big لتحديث الرقم."""
    f = QFrame(); f.setObjectName("herostat"); v = QVBoxLayout(f); v.setContentsMargins(14, 6, 14, 6); v.setSpacing(0)
    b = QLabel(str(value)); b.setStyleSheet("font-size:20px;font-weight:900"); v.addWidget(b)
    c = QLabel(T(cap)); c.setStyleSheet("font-size:11px;font-weight:700"); v.addWidget(c)
    f.big = b; page._head.layout().addWidget(f)
    return f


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


def _no_emoji(t):
    """100.39.1: الزر إله أيقونة البرنامج — الإيموجي بأول النص («🔳 …»، «✂ …») بيصير أيقونتين لازقتين ببعض، فبنشيله."""
    import unicodedata
    i = 0
    while i < len(t) and (unicodedata.category(t[i]) == "So" or t[i] in " \ufe0f\u200d"):
        i += 1
    return t[i:] if i and t[i:].strip() else t


def icon_btn(text, fn, ic, c1, c2, tip="", perm=None, primary=False, size=20):
    """زر بشارة أيقونة زجاجية بدل الإيموجي النصي بأول العنوان (طلب المستخدم المباشر: نظام أيقونات
    موحّد لكل الأزرار — طباعة/تصدير/استيراد/تعديل/حذف/تفعيل...)."""
    b = QPushButton(_no_emoji(T(text))); b.clicked.connect(lambda *_: fn()); b.setProperty("perm", perm); b.setProperty("role", _role(text))
    # 100.39.1: الأيقونة كانت لازقة بأول النص — هامش 3px على جنبيها
    b.setCursor(Qt.PointingHandCursor); b.setIcon(theme.lux_pad(ic, size, 3)); b.setIconSize(QSize(size + 6, size))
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
        p.setPen(Qt.NoPen); p.setBrush(QColor(theme.c("#FFFFFF"))); p.drawRoundedRect(r, 14, 14)
        p.setPen(edge); p.setBrush(fill); p.drawRoundedRect(r, 14, 14)
        p.drawPixmap(QRectF(r.center().x() - 17, r.top() + 6, 34, 34).toRect(), theme.lux(self.ic, 34).pixmap(68, 68))
        f = QFont(self.font()); f.setBold(True); f.setPointSizeF(8.5); p.setFont(f)
        p.setPen(QColor("#FFFFFF" if self.primary else theme.ink("#1E293B")))
        box = QRectF(r.x() + 3, r.top() + 43, r.width() - 6, r.height() - 44)
        for pt in (8.5, 8.0, 7.5, 7.0, 6.5):              # 100.32.1: النص الطويل على سطرين يصغر شوي بدل ما ينقص من تحت
            f.setPointSizeF(pt); p.setFont(f)
            if p.boundingRect(box, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.text()).height() <= box.height() + 1:
                break
        p.drawText(box, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.text())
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
        p.setPen(QPen(QColor("#2563EB" if on else theme.c("#C7D7FE", "line")), 3 if on else 1)); p.setBrush(QColor(theme.c("#EFF6FF" if on else "#FFFFFF"))); p.drawRoundedRect(r, 16, 16)
        p.setPen(Qt.NoPen); p.setBrush(QColor(self.color)); p.drawRoundedRect(QRectF(r.right() - 12, r.top() + 12, 6, r.height() - 24), 3, 3)
        p.drawPixmap(QRectF(r.right() - 70, r.top() + 12, 46, 46).toRect(), theme.lux(self.ic, 46).pixmap(92, 92))
        f = QFont(self.font()); f.setBold(True); f.setPointSizeF(12); p.setFont(f); p.setPen(QColor(theme.ink("#1E3A8A")))
        p.drawText(QRectF(r.x() + 12, r.top() + 12, r.width() - 92, 46), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter | Qt.TextWordWrap, self.title)
        f.setBold(False); f.setPointSizeF(9); p.setFont(f); p.setPen(QColor(theme.ink("#475569")))
        for i, line in enumerate(self.lines):
            p.drawText(QRectF(r.x() + 12, r.top() + 62 + 20 * i, r.width() - 36, 20), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter, line)
        p.end()


class _Worker(QThread):
    done = Signal(object, object)

    def __init__(self, fn, cb):
        super().__init__(); self.fn, self.cb = fn, cb
        self.done.connect(self._deliver, Qt.QueuedConnection)

    def run(self):
        try:
            self.done.emit(self.fn(), None)
        except Exception as e:
            self.done.emit(None, e)

    @Slot(object, object)
    def _deliver(self, result, error):
        try:
            QApplication_restore(); self.cb(result, error)
        finally:
            lst = getattr(self, "_live", None)             # يُحرَّر الخيط فقط بعد تسليم نتيجته (كان يُحذف عند انتهاء التشغيل فتضيع النتيجة المنتظرة)
            if lst is not None and self in lst:
                lst.remove(self)


def emp_count(repo, active_only=True):
    """100.37.1: عدد الموظفين باستعلام أعمدة قليلة (employee_names: بلا صور وبلا فك تشفير) بدل len(repo.employees())
    اللي كان يحمّل ويفك تشفير كل الموظفين بس ليعدّهم. نفس نطاق الأقسام ونفس شرط النشطين."""
    f = getattr(repo, "employee_names", None)
    if callable(f):
        try:
            return len(f(active_only))
        except Exception:
            pass
    return len(repo.employees(active_only))


def emp_names(repo, active_only=False):
    """100.37.1: {id: الاسم} رخيص (employee_names) مع رجوع للطريقة القديمة."""
    f = getattr(repo, "employee_names", None)
    if callable(f):
        try:
            return f(active_only)
        except Exception:
            pass
    return {e["id"]: e["name"] for e in repo.employees(active_only=active_only)}


def run_bg(owner, fn, cb):
    """ينفّذ fn في خيط ثم يستدعي cb(result, error) في الواجهة."""
    if SYNC:
        try:
            r, e = fn(), None
        except Exception as ex:
            r, e = None, ex
        return cb(r, e)
    live = owner.__dict__.setdefault("_ws", [])
    w = _Worker(fn, cb); w._live = live; live.append(w)
    QApplication_busy(); w.start()


class Loading(QFrame):
    """شاشة صغيرة «جارٍ تحميل البيانات» وسط الصفحة."""
    def __init__(self, page):
        super().__init__(page); self.setObjectName("loading"); v = QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 18); v.setSpacing(10)
        self.text = QLabel(); self.text.setAlignment(Qt.AlignCenter); v.addWidget(self.text)
        bar = QProgressBar(); bar.setRange(0, 0); bar.setTextVisible(False); bar.setFixedHeight(10); v.addWidget(bar)
        wait = QLabel(T("يرجى الانتظار")); wait.setAlignment(Qt.AlignCenter); wait.setObjectName("hint"); v.addWidget(wait)
        self.setFixedSize(300, 120); self.hide()

    def start(self, text):
        if SYNC:
            return
        self.text.setText("<b>%s</b>" % T(text))
        host = self.parentWidget()
        self.move(max(0, (host.width() - self.width()) // 2), max(0, min(host.height(), 520) // 2 - self.height() // 2))
        self.show(); self.raise_()

    def stop(self):
        self.hide()


def QApplication_busy():
    from PySide6.QtWidgets import QApplication
    QApplication.setOverrideCursor(Qt.BusyCursor)


def QApplication_restore():
    from PySide6.QtWidgets import QApplication
    QApplication.restoreOverrideCursor()


# ------------------------------------------------------------------ تصدير
def _table_html(title, headers, rows, widths=None):
    from . import pdf
    total = bool(rows) and bool({"الإجمالي", "Total"} & {str(c) for c in rows[-1][:3]})   # 100.51.1: + الإنجليزي
    return pdf.page(title, pdf.table(headers, rows, total, widths=widths))


def _i18n_export(title, headers, rows):
    from ..i18n import export_tr
    return export_tr(title, headers, rows)


def save_pdf(path, title, headers, rows, widths=None):
    from . import pdf
    pdf.write(path, _table_html(title, headers, rows, widths), len(headers) > 7)


def report_layout(parent, title, headers, rows, name=""):
    """100.41.0: شكل التقرير من إعدادات «التقارير» (الأعمدة وترتيبها وعرضها وسطر المجموع) + مين مسموح يشوفه.
    يرجع (الأعمدة، الصفوف، العروض) أو None لو المستخدم ممنوع (وبيبيّن رسالة)."""
    try:
        from .. import replayout
        key = replayout.key_for(name, title)
        if key is None or _ACTIVE_REPO is None:
            return headers, rows, None
        if not replayout.allowed(_ACTIVE_REPO, key):
            say(parent, "هذا التقرير غير مسموح لدورك، راجع مدير النظام (الإعدادات ← التقارير).", True, "صلاحيات"); return None
        return replayout.apply(_ACTIVE_REPO, key, headers, rows)
    except Exception:
        import logging
        logging.getLogger(__name__).exception("report layout")
        return headers, rows, None


def selected_only(parent, rows):
    """لو حدّد المستخدم صفين أو أكثر من جدول الصفحة، تُطبع/تُصدَّر المحدد فقط."""
    t = getattr(parent, "t", None)
    if not isinstance(t, QTableWidget) or getattr(parent, "_own_sel", False):
        return rows
    sel = sorted({i.row() for i in t.selectedIndexes()})
    if len(sel) >= 2 and len(rows) == t.rowCount() and len(sel) < len(rows):
        return [rows[i] for i in sel]
    return rows


def field_guard(parent, headers, rows):
    """100.41.0: حارس واحد لكل طباعة/تصدير جدول — الأعمدة الحسّاسة المخفية عن هالمستخدم بتنشال، والمقنّعة بتصير ••••
    (حسب عنوان العمود؛ انظر fieldperms.HEADER)."""
    from .. import fieldperms
    lv = fieldperms.for_page(parent) if parent is not None else None
    if lv is None and getattr(parent, "repo", None) is None:
        lv = fieldperms.of(globals().get("_ACTIVE_REPO"))
    if lv is None:
        return headers, rows
    return fieldperms.table(lv, list(headers), rows, getattr(parent, "FIELD_HEADERS", None))


def page_levels(page):
    """100.41.0: درجات حقول هالصفحة/النافذة (None = بلا قيد)."""
    from .. import fieldperms
    lv = fieldperms.for_page(page) if page is not None else None
    if lv is None and getattr(page, "repo", None) is None:
        lv = fieldperms.of(globals().get("_ACTIVE_REPO"))
    return lv


DOC_BLOCKED = "يحتوي هذا المستند على حقول غير ظاهرة لك (%s)، فلا يمكن إصداره. اطلب من مدير النظام صلاحية «عرض» لهذه الحقول."


def doc_ok(page, fields, quiet=False):
    """100.41.0: مستند كامل (قسيمة، مخالصة، تعريف راتب...) ما بيطلع لو فيه حقل مش «عرض» لهالمستخدم — نفس رسالة كشف الرواتب."""
    from .. import fieldperms
    miss = fieldperms.missing(page_levels(page), tuple(fields))
    if miss:
        if not quiet:
            say(page, T(DOC_BLOCKED) % T("، ").join(miss), True)
        return False
    return True


def table_fields(page, table, colfields):
    """100.41.0: {عمود: حقل أو (حقول)} — عمود الحقل المخفي بيختفي، والمقنّع خلاياه ••••. بيرجع {عمود: الدرجة}."""
    from .. import fieldperms
    lv = page_levels(page); out = {}
    for j, f in colfields.items():
        lvl = fieldperms.worst(lv, f); out[j] = lvl
        table.setColumnHidden(j, lvl == fieldperms.HIDDEN)
        if lvl == fieldperms.MASK:
            for r in range(table.rowCount()):
                it = table.item(r, j)
                if it is not None and str(it.text()).strip() not in ("", "0", "0.0", "0.00", "—", "-"):
                    it.setText(fieldperms.MASKED)
    return out


def guard_rows(lv, rows, colfields, hide=True):
    """نفس table_fields على صفوف بيانات (للتصدير وللجداول اللي بتنبنى من الصفوف): المخفي "" والمقنّع ••••."""
    from .. import fieldperms
    if lv is None:
        return [tuple(r) for r in rows]
    lvls = {j: fieldperms.worst(lv, f) for j, f in colfields.items()}
    out = []
    for r in rows:
        r = list(r)
        for j, l in lvls.items():
            if j < len(r) and l < fieldperms.VIEW:
                v = str(r[j]).strip()
                r[j] = "" if l == fieldperms.HIDDEN else (fieldperms.MASKED if v not in ("", "0", "0.0", "0.00", "—", "-") else r[j])
        out.append(tuple(r))
    return out


def pick_printer(pr):
    """100.32.0: الطابعة الحقيقية مختارة مسبقاً (مش «Microsoft Print to PDF»)."""
    try:
        from . import exportbar
        exportbar.pick_printer(pr)
    except Exception:
        pass


def print_table(parent, title, headers, rows):
    """طباعة مباشرة لطابعة حقيقية (بدل حفظ PDF) — زر "🖨 طباعة" المنفصل الذي طلبه المستخدم."""
    if hasattr(parent, "can") and not parent.can("export"):
        return say(parent, "ليس لديك صلاحية الطباعة.", True, "صلاحيات")
    if not rows:
        return say(parent, "لا توجد بيانات للطباعة.", True)
    rows = selected_only(parent, rows)
    headers, rows = field_guard(parent, headers, rows)
    lay = report_layout(parent, title, headers, rows)
    if lay is None:
        return None
    headers, rows, wd = lay
    title, headers, rows = _i18n_export(title, headers, rows)
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    doc = QTextDocument(); doc.setHtml(_table_html(title, headers, rows, wd))
    pr = QPrinter(QPrinter.HighResolution); pick_printer(pr); pr.setPageOrientation(QPageLayout.Landscape if len(headers) > 7 else QPageLayout.Portrait)
    dlg = QPrintDialog(pr, parent)
    if dlg.exec() == QPrintDialog.Accepted:
        pdf.print_doc(doc, pr)


def export_pdf(parent, title, headers, rows, name="report"):
    """زر "📄 PDF" منفصل: يحفظ مباشرة بصيغة PDF بلا اختيار صيغة إضافي."""
    if hasattr(parent, "can") and not parent.can("export"):
        return say(parent, "ليس لديك صلاحية التصدير.", True, "صلاحيات")
    if not rows:
        return say(parent, "لا توجد بيانات للتصدير.", True)
    rows = selected_only(parent, rows)
    headers, rows = field_guard(parent, headers, rows)
    lay = report_layout(parent, title, headers, rows, name)
    if lay is None:
        IMAGE_MODE[0] = None; return None
    headers, rows, wd = lay
    title, headers, rows = _i18n_export(title, headers, rows)
    if IMAGE_MODE[0]:
        mode, IMAGE_MODE[0] = IMAGE_MODE[0], None
        from . import hrplus
        return hrplus.image_out(parent, title, headers, rows, name, mode)
    path, _ = QFileDialog.getSaveFileName(parent, "تصدير PDF", name, "PDF (*.pdf)")
    if not path:
        return None
    try:
        path = path if path.lower().endswith(".pdf") else path + ".pdf"; save_pdf(path, title, headers, rows, wd)
    except Exception as e:
        return say(parent, "تعذّر التصدير: %s" % e, True)
    say(parent, "تم الحفظ:\n%s" % path); return path


def _xlsx(path, headers, rows, title, widths=None):
    from . import pdf
    export.to_xlsx(path, headers, rows, title, pdf.company(), widths)


def export_xlsx(parent, title, headers, rows, name="report"):
    """زر "📊 Excel" منفصل: يحفظ مباشرة بصيغة Excel بلا اختيار صيغة إضافي."""
    if hasattr(parent, "can") and not parent.can("export"):
        return say(parent, "ليس لديك صلاحية التصدير.", True, "صلاحيات")
    if not rows:
        return say(parent, "لا توجد بيانات للتصدير.", True)
    rows = selected_only(parent, rows)
    headers, rows = field_guard(parent, headers, rows)
    lay = report_layout(parent, title, headers, rows, name)
    if lay is None:
        return None
    headers, rows, wd = lay
    title, headers, rows = _i18n_export(title, headers, rows)
    path, _ = QFileDialog.getSaveFileName(parent, "تصدير Excel", name, "Excel (*.xlsx)")
    if not path:
        return None
    try:
        path = path if path.lower().endswith(".xlsx") else path + ".xlsx"; _xlsx(path, headers, rows, title, wd)
    except Exception as e:
        return say(parent, "تعذّر التصدير: %s" % e, True)
    say(parent, "تم الحفظ:\n%s" % path); return path


def export_bg(parent, kind, title, headers, fetch, name="report", done=None):
    """100.41.0 (الأداء): نفس export_pdf/export_xlsx لتقرير كبير (سجل التعديلات 20 ألف سطر): الصفوف بتنقرأ بالخلفية
    (fetch)، ومربع الحفظ على الواجهة، وكتابة الملف نفسه بالخلفية — كانت 8 ثواني (Excel) و40 ثانية (PDF) تجمّد الشاشة.
    done(path, عدد الصفوف) بعد الحفظ."""
    if hasattr(parent, "can") and not parent.can("export"):
        return say(parent, "ليس لديك صلاحية التصدير.", True, "صلاحيات")
    if getattr(parent, "_exporting", False):
        return None
    parent._exporting = True
    QApplication_busy()

    def got(rows, err):
        QApplication_restore()
        if err is not None:
            parent._exporting = False
            return say(parent, "تعذّر التصدير: %s" % err, True)
        if not rows:
            parent._exporting = False
            return say(parent, "لا توجد بيانات للتصدير.", True)
        if kind == "pdf" and IMAGE_MODE[0]:
            parent._exporting = False
            return export_pdf(parent, title, headers, rows, name)
        h, rws = field_guard(parent, headers, rows)
        lay = report_layout(parent, title, h, rws, name)
        if lay is None:
            parent._exporting = False; IMAGE_MODE[0] = None
            return None
        h, rws, wd = lay
        title_, h, rws = _i18n_export(title, h, rws)
        ext = ".pdf" if kind == "pdf" else ".xlsx"
        path, _ = QFileDialog.getSaveFileName(parent, "تصدير PDF" if kind == "pdf" else "تصدير Excel", name, "PDF (*.pdf)" if kind == "pdf" else "Excel (*.xlsx)")
        if not path:
            parent._exporting = False
            return None
        path = path if path.lower().endswith(ext) else path + ext
        if kind == "pdf":
            from . import pdf
            pdf._refresh()                                   # ألوان الوضع الحالي تُقرأ على الواجهة قبل الخيط
            work = lambda: save_pdf(path, title_, h, rws, wd)
        else:
            from . import pdf
            comp = pdf.company()
            work = lambda: export.to_xlsx(path, h, rws, title_, comp, wd)

        def written(_r, err2):
            parent._exporting = False
            if err2 is not None:
                return say(parent, "تعذّر التصدير: %s" % err2, True)
            say(parent, "تم الحفظ:\n%s" % path)
            if done is not None:
                done(path, len(rws))
        run_bg(parent, work, written)
    run_bg(parent, fetch, got)


def export_table(parent, title, headers, rows, name="report"):
    """زر تصدير موحّد (صيغة واحدة تُختار من مربع الحفظ) — ما زال مستعملاً بأماكن لا تحتاج أزرار منفصلة."""
    if hasattr(parent, "can") and not parent.can("export"):
        say(parent, "ليس لديك صلاحية التصدير.", True, "صلاحيات"); return None
    headers, rows = field_guard(parent, headers, rows)
    lay = report_layout(parent, title, headers, rows, name)
    if lay is None:
        return None
    headers, rows, wd = lay
    title, headers, rows = _i18n_export(title, headers, rows)
    path, flt = QFileDialog.getSaveFileName(parent, "تصدير", name, "Excel (*.xlsx);;PDF (*.pdf);;CSV (*.csv)")
    if not path:
        return None
    try:
        low = path.lower()
        if low.endswith(".pdf") or "PDF" in flt and "." not in os.path.basename(path):
            path = path if low.endswith(".pdf") else path + ".pdf"; save_pdf(path, title, headers, rows, wd)
        elif low.endswith(".csv"):
            export.to_csv(path, headers, rows)
        else:
            path = path if low.endswith(".xlsx") else path + ".xlsx"; _xlsx(path, headers, rows, title, wd)
    except Exception as e:
        say(parent, "تعذّر التصدير: %s" % e, True); return None
    say(parent, "تم الحفظ:\n%s" % path); return path


# ------------------------------------------------------------------ الصفحة الأم
_HOST = [None]          # 100.39.1: منطقة تمرير جاهزة بالنافذة — أول Page بتنخلق بتدخلها فوراً (انظر MainWindow._build_page)


class Page(QWidget):
    """صفحة قسم: تعرف صلاحيات المستخدم (can) وتسجّل في سجل التدقيق (log)."""
    def __init__(self, repo, lc, title, hint=""):
        super().__init__()
        host = _HOST[0]
        if host is not None:                  # الصفحة بتدخل مكانها وهي فاضية: عناصرها بتتلوّن مرة وحدة بس
            _HOST[0] = None
            host.setWidget(self)
        self.repo, self.lc = repo, lc
        self.can = lambda key: True; self.username = ""; self.max_amount = 0.0; self.setObjectName("page")
        self.v = QVBoxLayout(self); self.v.setSpacing(10); self._head = head(title, hint); self.v.addWidget(self._head)
        QTimer.singleShot(0, self._img_buttons)

    def _img_buttons(self):
        try:
            from . import exportbar, hrplus
            hrplus.add_select_tools(self); exportbar.unify(self, getattr(self, "_title", "") or "")      # 100.32.0: زر واحد «تصدير وطباعة»
        except RuntimeError:                  # الصفحة أُغلقت قبل التنفيذ
            pass

    def set_icon(self, ic, c1, c2, size=46):
        """يملأ شارة الأيقونة برأس الصفحة (تُستدعى من MainWindow عند إنشاء كل صفحة، بألوان/أيقونة
        SECTIONS[key] — انظر head() أعلاه)."""
        lbl = self._head._icon_lbl
        lbl.setPixmap(theme.lux(ic, size).pixmap(size, size)); lbl.setFixedSize(size, size); lbl.show()

    def need(self, key):
        w = self.window()                     # 100.39.1: قبل الإجراء: هل الحساب لسا نشط وبنفس صلاحياته؟ (استعلام واحد، مرة كل 5 ثواني)
        chk = getattr(w, "acct_recheck", None)
        if chk is not None:
            try:
                chk(gate=True)
            except Exception:
                pass
            if getattr(w, "_locked", False):
                return False
        if self.can(key):
            return True
        say(self, "ليس لديك صلاحية لهذا الإجراء.", True, "صلاحيات")
        return False

    def log(self, what):
        try:
            self.repo.audit(self.username, what)
        except Exception:
            pass

    def can_act(self, action):
        return True

    def need_act(self, action):
        """100.32.0: منع عملية بعينها بهذا القسم (من نافذة المستخدم) — رسالة واضحة بدل ما يصير شي."""
        if self.can_act(action):
            return True
        say(self, T("ليس لديك صلاحية %s في هذا القسم، اطلبها من مدير النظام.") % T(dict(perms.ACTIONS).get(action, action)), True, "صلاحيات")
        try:
            self.repo.audit(self.username, "محاولة %s مرفوضة (صلاحيات)، %s" % (dict(perms.ACTIONS).get(action, action), getattr(self, "section_key", "")))
        except Exception:
            pass
        return False

    def apply_perms(self):
        for b in self.findChildren(QPushButton):
            k = b.property("perm")
            act = perms.action_of_text(b.text()) if (k or b.property("exportbar")) else None
            ok = (not k or bool(self.can(k))) and (act is None or self.can_act(act))
            if k or act:
                b.setEnabled(ok)
                if not ok:
                    b.setToolTip(T("ليس لديك صلاحية لهذا، اطلبها من مدير النظام"))

    def refresh(self):
        pass


# ------------------------------------------------------------------ لوحة التحكم
class DashboardPage(Page):
    """بطاقات اليوم (وضع compact يُدمج في الشاشة الرئيسية بلا جداول)."""
    def __init__(self, repo, lc, compact=False, mini=False):
        super().__init__(repo, lc, "لوحة التحكم", "نظرة سريعة على حضور اليوم والأجهزة")
        self.compact = compact; self.rows = {}
        if compact:
            self.v.itemAt(0).widget().hide()
        # أيقونات مميّزة الشكل لكل حالة حضور (مطابقة لمخطط التصميم المعتمد Main.dc.html): نشطون/حضروا/متأخرون/
        # لم يبصموا بعد/إجازة اليوم/غادروا الدوام — بدل "الأجهزة" اللي صار إلها لوحة مستقلة (_devices_status_panel).
        stats = (("الموظفون النشطون", "#2563EB", "active", "#2563EB", "#2563EB"), ("حضروا اليوم", "#16a34a", "present", "#10b981", "#16a34a"),
                 ("متأخرون اليوم", "#ca8a04", "late", "#f59e0b", "#ca8a04"), ("لم يبصموا بعد", "#dc2626", "pending", "#55636F", "#1B3D5C"),
                 ("في إجازة اليوم", "#0891b2", "leaveday", "#14b8a6", "#0d9488"), ("غادروا الدوام", "#7c3aed", "checkout", "#2563EB", "#2563EB"),
                 ("سجّلوا عبر الجوال", "#0ea5e9", "phone", "#0ea5e9", "#0284c7"))
        self.c = [chip(t, a, ic) if compact else card(0, t, a) for t, a, ic, c1, c2 in stats]
        if compact:
            self.v.setContentsMargins(0, 0, 0, 0)
        # ملاحظة: هذه اللوحة (compact=True) تُستخدم الآن مباشرة بالصفحة الرئيسية العريضة فقط (مو بدرج جانبي
        # ضيّق)، فصف أفقي واحد مطابق للتصميم المعتمد (Main-Final.dc.html / المرجع الأخير) هو الصحيح هنا.
        g = QHBoxLayout(); g.setSpacing(6 if mini else 8); [g.addWidget(c) for c in self.c]; self.v.addLayout(g)
        # بطاقات "حضروا اليوم/متأخرون/لم يبصموا بعد/في إجازة اليوم" قابلة للضغط: تفتح قائمة بالموظفين
        # المعنيين بالاسم والوقت (طلب المستخدم). "الموظفون النشطون" و"الأجهزة" تبقيان بلا ضغط (أرقام إجمالية
        # بلا تفصيل زمني له معنى هون).
        self.drill_kind = {1: "present", 2: "late", 3: "absent", 4: "onleave", 5: "left", 6: "mobile"}
        for i, kind in self.drill_kind.items():
            c = self.c[i]; c.setCursor(Qt.PointingHandCursor); c.setToolTip("اضغط لعرض التفاصيل")
            c.mousePressEvent = (lambda ev, k=kind: self._drill(k))
        if not compact:
            row = QHBoxLayout()
            left = QVBoxLayout(); left.addWidget(QLabel("<b>آخر البصمات</b>")); self.t = make_table(["الموظف", "الوقت", "الجهاز"]); left.addWidget(self.t)
            right = QVBoxLayout(); right.addWidget(QLabel("<b>حالة الأجهزة</b>")); self.d = make_table(["الجهاز", "العنوان", "آخر سحب"], False); self.d.horizontalHeader().setStretchLastSection(True); right.addWidget(self.d)
            row.addLayout(left, 3); row.addLayout(right, 2); self.v.addLayout(row, 1)
        # 100.37.1: كل 30 ثانية بس واللوحة ظاهرة — نسخة الرئيسية مخفية دائماً وكانت تفك تشفير كل الموظفين كل 30 ثانية بلا فايدة
        self.timer = theme.vis_timer(self, 30000, self.refresh)

    def refresh(self):
        """الحساب الثقيل (فك تشفير كل الموظفين وحساب دوام اليوم) بخيط خلفي — كان يعمل على خيط الواجهة كل 30
        ثانية فيجمّد البرنامج لحظياً مع عدد موظفين كبير (10.10.0)."""
        if getattr(self, "_busy", False):
            return
        self._busy = True

        def done(res, err):
            self._busy = False
            if err or not res:
                return
            self.rows, counts, recent, devs_rows = res
            for c, v in zip(self.c, counts):
                c.big.setText(str(v))
            if not self.compact:
                fill(self.t, recent); fill(self.d, devs_rows)
        run_bg(self, self._compute, done)

    def _compute(self):
        r = self.repo; emps = r.employees(); today = date.today()
        shifts = {s["id"]: s for s in r.shifts()}; dflt = next((s for s in shifts.values() if s["active"]), None); pats = {p["id"]: p for p in r.patterns()}
        first = {}; last = {}; mob = {}
        for p in r.punches(today.isoformat() + " 00:00:00", (today + timedelta(days=1)).isoformat() + " 00:00:00"):
            first.setdefault(p["code"], p["ts"]); last[p["code"]] = p["ts"]
            if str(p.get("source") or "").startswith("mobile"):
                mob.setdefault(p["code"], []).append(str(p["ts"])[11:16])
        lm = r.leave_map(); late = absent = onleave = 0
        # صفوف التفصيل لبطاقات "حضروا/متأخرون/لم يبصموا/إجازة" (تُفتح بالضغط على البطاقة).
        rows = {"present": [], "late": [], "absent": [], "onleave": []}
        for e in emps:
            sh = A.resolver(e, shifts, pats, dflt)(today)
            name = e["name"]
            if e["code"] in first:
                t0 = datetime.strptime(first[e["code"]][:19], A.FMT)
                t_disp = t0.strftime("%H:%M")
                rows["present"].append((name, t_disp))
                if A.day_row(today, sh, [t0, t0 + timedelta(minutes=5)])["late"]:
                    late += 1; rows["late"].append((name, t_disp))
            elif e["id"] in lm and today.isoformat() in lm[e["id"]]:
                onleave += 1
                kind = lm[e["id"]][today.isoformat()][0]
                rows["onleave"].append((name, r.LEAVE_KINDS.get(kind, (kind, True))[0]))
            elif sh is not None and not A.is_weekend(today, sh):
                absent += 1; rows["absent"].append((name, "—"))
        present = len(rows["present"])
        rows["left"] = [(e["name"], "دخل %s، خرج %s" % (first[e["code"]][11:16], last[e["code"]][11:16])) for e in emps if e["code"] in first and last[e["code"]] != first[e["code"]]]
        # "غادروا الدوام": كل موظف حاضر عنده أكثر من بصمة اليوم (بصمة دخول وأخرى خروج بوقت مختلف).
        left_today = len(rows["left"])
        # من سجّل بصمته من جوال الموظف اليوم (أيقونة 📱): الاسم وأوقات ضغطاته
        rows["mobile"] = [(e["name"], "  ".join(mob[e["code"]])) for e in emps if e["code"] in mob]
        counts = (len(emps), present, late, absent, onleave, left_today, len(rows["mobile"]))
        if self.compact:
            return rows, counts, [], []
        devs = r.devices()
        names = {e["code"]: e["name"] for e in emps}; dn = {d["id"]: d["name"] for d in devs}
        recent = [(names.get(p["code"], p["code"]), p["ts"], repo_mod.mobile_label(p.get("source")) or dn.get(p["device_id"], "يدوي")) for p in r.recent_punches(12)]
        return rows, counts, recent, [(d["name"], "%s:%s" % (d["ip"], d["port"]), d["last_sync"] or "لم يُسحب بعد") for d in devs]

    def _drill(self, kind):
        """نافذة التفصيل عند الضغط على إحدى بطاقات (حضروا/متأخرون/لم يبصموا/إجازة اليوم): اسم الموظف ووقته."""
        titles = {"present": "حضروا اليوم", "late": "متأخرون اليوم", "absent": "لم يبصموا بعد اليوم", "onleave": "في إجازة اليوم", "left": "غادروا الدوام", "mobile": "سجّلوا عبر الجوال اليوم"}
        col2 = {"present": "وقت الحضور", "late": "وقت الحضور", "absent": "الحالة", "onleave": "نوع الإجازة", "left": "الدخول والخروج", "mobile": "أوقات التسجيل"}
        rows = getattr(self, "rows", {}).get(kind, [])
        d = QDialog(self); d.setWindowTitle(titles[kind]); fit_window(d, 420, 480, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(d); v.addWidget(dialog_header(titles[kind], "customers", "#2563EB", "#DBEAFE", "%d" % len(rows)))
        t = make_table(["الموظف", col2[kind]]); fill(t, rows); v.addWidget(t)
        btns = QHBoxLayout(); exp = icon_btn("تصدير", lambda: export_table(d, titles[kind], ["الموظف", col2[kind]], rows, kind), "download", "#10b981", "#0ea5e9")
        close = QPushButton("إغلاق"); close.clicked.connect(d.accept)
        btns.addWidget(exp)
        if kind in ("late", "absent"):
            def send():
                from . import more
                i = t.currentRow()
                if not 0 <= i < len(rows):
                    return say(d, "اختر موظفاً من القائمة أولاً")
                more.whatsapp_attendance(d, self.repo, kind, rows[i][0], rows[i][1])
            btns.addWidget(icon_btn("رسالة واتساب", send, "telegram", "", "", perm="export"))
        btns.addStretch(); btns.addWidget(close); v.addLayout(btns)
        d.exec()


# ------------------------------------------------------------------ الموظفون
def empplus_validate(dlg):
    from . import empplus; return empplus.validate(dlg)


def empplus_collect(dlg):
    from . import empplus; return empplus.collect(dlg)


def _same_val(a, b):
    blank = lambda x: x is None or x == ""
    if blank(a) and blank(b):
        return True
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    if num(a) or num(b):
        try:
            return abs(float(a or 0) - float(b or 0)) < 1e-9
        except (TypeError, ValueError):
            pass
    return str("" if a is None else a) == str("" if b is None else b)


def _changed_only(old, new):
    """100.37.0: الحقول اللي قيمتها تغيّرت فعلاً عن ملف الموظف (الحقل الجديد اللي مش بالملف بينبعت دايماً)."""
    return {k: v for k, v in new.items() if k not in old or not _same_val(old.get(k), v)}


class _NavFitter(QObject):
    def eventFilter(self, o, e):
        if e.type() == QEvent.Resize:
            _fit_empnav_rows(o)
        return False


def _fit_empnav(nav):
    """100.41.0 فحص الواجهة: شريط تبويبات ملف الموظف — كل التبويبات ظاهرة على شاشة 768 (كان آخر تبويبين ومنهم «التعديلات»
    تحت الحافة وما في مسطرة)، والعرض على قد أطول اسم بالإنجليزي (كان «Address and emergency cont» ومسطرة أفقية)."""
    nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); nav.setTextElideMode(Qt.ElideRight)
    f = QFont(nav.font()); f.setBold(True); fm = QFontMetrics(f)
    longest = max([fm.horizontalAdvance(nav.item(i).text()) for i in range(nav.count())] or [0])
    nav.setFixedWidth(max(220, min(340, longest + 28 + 16 + 8 + 16 + 12)))
    nav.setWordWrap(True)                                 # 100.42.0: خط ويندوز أعرض — الاسم الطويل بينزل لسطر تاني بدل ما ينقص
    for i in range(nav.count()):
        nav.item(i).setToolTip(nav.item(i).text())
    nav._fitter = _NavFitter(nav); nav.installEventFilter(nav._fitter); _fit_empnav_rows(nav)


def _fit_empnav_rows(nav):
    n = nav.count()
    if not n or nav.height() < 50:
        return
    per = (nav.height() - 20) // n - 2                    # الحشوة 8+8 والإطار، ومسافة 1px حول كل سطر
    h = max(24, min(42, per - 4)); m = 2 if h >= 38 else max(0, min(2, (per - h) // 2))
    key = (h, m)
    if getattr(nav, "_fit_key", None) == key:
        return
    nav._fit_key = key
    nav.setIconSize(QSize(28, 28) if h >= 38 else QSize(max(16, h - 12), max(16, h - 12)))
    nav.setStyleSheet("QListWidget#empnav::item{height:%dpx;margin:%dpx 0}" % (h, m))


class EmployeeDialog(QDialog):
    METHODS = (("finger", "بصمة إصبع"), ("palm", "بصمة كف"), ("password", "كلمة مرور"), ("card", "بطاقة"), ("face", "وجه"))

    @staticmethod
    def _next_code(repo):
        """رقم الموظف الجديد = الرقم التالي بالترتيب (يبدأ من 1)."""
        return repo.next_code()

    @theme.bulk_init                      # 100.39.1: نافذة فيها ~600 عنصر — كانت تاخد أكثر من ثانية تنفتح
    def __init__(self, repo, emp=None, can_salary=True, can_sens=True, can_hours=True, can_enroll=True):
        super().__init__()
        from . import empplus, empui
        self.repo, self.emp, self.can_salary, self.can_sens, self.can_hours, self.can_enroll = repo, emp, can_salary, can_sens, can_hours, can_enroll
        # 100.41.0: درجة كل حقل حسّاس (مخفي/مقنّع/عرض/تعديل) — من الجلسة، أو من صلاحيات الاستدعاء القديمة (نفس السلوك القديم)
        from .. import fieldperms as FP
        lv0 = getattr(repo, "fields", None)
        self.flv = lv0 if isinstance(lv0, dict) else (None if (can_salary and can_sens) else FP.defaults(
            lambda k: {"employees.salary": bool(can_salary), "employees.sensitive": bool(can_sens)}.get(k, False)))
        sal_tab = all(FP.can_view(self.flv, f) for f in ("base_salary", "allowances", "deductions", "ot_pay", "bonuses"))
        bank_tab = FP.can_view(self.flv, "bank")
        self.can_salary = can_salary = FP.can_edit(self.flv, "base_salary")
        self.can_sens = can_sens = all(FP.can_edit(self.flv, f) for f in ("phone", "email", "national_id", "address"))
        self.setObjectName("empdlg"); self.setStyleSheet(empui.QSS)
        theme._restyle(self)                 # 100.39.1: تحويل ألوان ستايل النافذة هلق وهي فاضية (بعد البناء كان يعيد تلوين 1200 عنصر)
        self.setWindowTitle(T("بيانات الموظف") if emp else T("موظف جديد")); fit_window(self, 1240, 780, margin=24, min_w=0, min_h=0)
        e = emp or {}
        self.rx = empplus.Reg(e)
        g = lambda k: str(e.get(k, "") if e.get(k) is not None else "")
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        self._depts = repo.departments()                    # 100.37.0: مرة وحدة (كانت مرتين من السيرفر)
        dept_name = next((d["name_ar"] for d in self._depts if d["id"] == e.get("dept_id")), "") if emp else ""
        sub = "  ·  ".join(x for x in (("%s %s" % (T("رقم"), g("code"))) if emp else "", dept_name) if x)
        v.addWidget(empui.header((T("تعديل موظف") + " — " + g("name_ar")) if emp else T("موظف جديد"), sub))
        body = QWidget(); bv = QVBoxLayout(body); bv.setContentsMargins(16, 14, 16, 6); v.addWidget(body, 1)
        self.code, self.name_ar, self.name_en, self.job, self.hire = QLineEdit(g("code") or (self._next_code(repo) if emp is None else "")), QLineEdit(g("name_ar")), QLineEdit(g("name_en")), QLineEdit(g("job_title")), QLineEdit(g("hire_date"))
        self.hire.setPlaceholderText("YYYY-MM-DD")
        # رقم الموظف قابل للتعديل حتى لموظف موجود (طلب المستخدم) — التحقق من عدم التكرار بـ repo.update_employee_code() عند الحفظ.
        if emp is not None:
            self.code.setToolTip("رقم الموظف هو نفسه كود البصمة بجهاز الحضور، تأكد أن الرقم الجديد مطابق لما سُجِّل بالجهاز قبل حفظ التعديل.")
        self.dept, self.shift = QComboBox(), QComboBox()
        self.pat = QComboBox(); self.pat.addItem("بلا تناوب (وردية ثابتة)", None); [self.pat.addItem(x["name"], x["id"]) for x in repo.patterns()]
        self.pat_start = QDateEdit(QDate.fromString(g("pattern_start") or QDate.currentDate().toString("yyyy-MM-dd"), "yyyy-MM-dd")); self.pat_start.setCalendarPopup(True); self.pat_start.setDisplayFormat("yyyy-MM-dd")
        self.dept.addItem("بلا قسم", None); [self.dept.addItem(d["name_ar"], d["id"]) for d in self._depts]
        shs = self._shifts = repo.shifts(); d0 = next((x for x in shs if x.get("active", 1)), None)
        # 100.32.0: «الوردية الافتراضية» صار يُظهر أي وردية فعلاً (أول وردية مفعّلة — نفس ما يحسب عليه الحضور)
        self.shift.addItem(("%s: %s · %s %s %s %s" % (T("الافتراضية"), d0["name"], T("من"), d0["start_t"], T("إلى"), d0["end_t"])) if d0 else T("الوردية الافتراضية · من 08:00 إلى 16:00"), None)
        [self.shift.addItem("%s  ·  %s %s %s %s" % (s["name"], T("من"), s["start_t"], T("لـ"), s["end_t"]), s["id"]) for s in shs]
        for cb, key in ((self.dept, "dept_id"), (self.shift, "shift_id"), (self.pat, "pattern_id")):
            cb.setCurrentIndex(max(cb.findData(e.get(key)), 0))
        if emp is None and d0 is not None:                 # موظف جديد: أول وردية مفعّلة مختارة صراحةً
            self.shift.setCurrentIndex(max(self.shift.findData(d0["id"]), 0))
        self.active = empui.Toggle(T("موظف نشط"), "#16A34A"); self.active.setChecked(bool(e.get("active", 1)))
        self.phone, self.nid, self.email, self.notes = QLineEdit(g("phone")), QLineEdit(g("national_id")), QLineEdit(g("email")), QPlainTextEdit(g("notes"))
        self.gender = QComboBox(); [self.gender.addItem(x, x) for x in ("", "ذكر", "أنثى")]; self.gender.setCurrentIndex(max(self.gender.findData(g("gender")), 0))
        self.blood = QComboBox(); [self.blood.addItem(x, x) for x in ("", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")]; self.blood.setCurrentIndex(max(self.blood.findData(g("blood_type")), 0))
        self.marital = QComboBox(); [self.marital.addItem(x, x) for x in ("أعزب", "متزوج", "مطلّق", "أرمل")]
        self.marital.setCurrentIndex(max(self.marital.findData(g("marital_status") or "أعزب"), 0))
        self.kids, self.deps, self.wives = QSpinBox(), QSpinBox(), QSpinBox()
        for sp, k in ((self.kids, "kids_count"), (self.deps, "dependents_count"), (self.wives, "wives_count")):
            sp.setMaximum(50); sp.setValue(int(e.get(k) or 0))
        self.edu, self.major, self.religion = QLineEdit(g("education")), QLineEdit(g("major")), QLineEdit(g("religion"))
        self.nationality, self.birth_place, self.passport = QLineEdit(g("nationality")), QLineEdit(g("birth_place")), QLineEdit(g("passport_no"))
        self.birth_date = QLineEdit(g("birth_date")); self.birth_date.setPlaceholderText("1990-05-21")
        self.gov, self.region, self.addr = QLineEdit(g("governorate")), QLineEdit(g("region")), QLineEdit(g("address"))
        self.em_name, self.em_rel, self.em_phone = QLineEdit(g("emergency_name")), QLineEdit(g("emergency_relation")), QLineEdit(g("emergency_phone"))
        self.jcat, self.lastprom = QLineEdit(g("job_category")), QLineEdit(g("last_promotion"))
        self.apptype = QComboBox(); [self.apptype.addItem(x, x) for x in ("دائم", "مؤقت", "تحت التجربة")]
        self.apptype.setCurrentIndex(max(self.apptype.findData(g("appoint_type") or "دائم"), 0))
        self.prevjob, self.prevemp = QLineEdit(g("prev_job")), QLineEdit(g("prev_employer"))
        self.iqama_exp, self.passport_exp, self.contract_end = QLineEdit(g("iqama_exp")), QLineEdit(g("passport_exp")), QLineEdit(g("contract_end"))
        for w in (self.iqama_exp, self.passport_exp, self.contract_end):
            w.setPlaceholderText("YYYY-MM-DD")
        self.stype = QComboBox(); self.stype.addItem("بالساعة", "hourly"); self.stype.addItem("شهري ثابت", "monthly"); self.stype.setCurrentIndex(0 if e.get("salary_type", "hourly") == "hourly" else 1)
        self.rate, self.base, self.allow, self.otr = QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox()
        for w, k in ((self.rate, "hourly_rate"), (self.base, "base_salary"), (self.allow, "allowances"), (self.otr, "ot_rate")):
            w.setMaximum(10 ** 7); w.setDecimals(2); w.setValue(float(e.get(k) or 0))
        self.bank_name, self.bank_acc, self.bank_iban, self.bank_addr = QLineEdit(g("bank_name")), QLineEdit(g("bank_account")), QLineEdit(g("bank_iban")), QLineEdit(g("bank_address"))
        self.work_nature = QComboBox(); [self.work_nature.addItem(x, x) for x in ("", "دوام كامل", "دوام جزئي", "ورديات", "ميداني", "عن بُعد")]
        self.work_nature.setCurrentIndex(max(self.work_nature.findData(g("work_nature")), 0))
        self.work_loc, self.probation_end, self.ins_no = QLineEdit(g("work_location")), QLineEdit(g("probation_end")), QLineEdit(g("insurance_no"))
        self.probation_end.setPlaceholderText("YYYY-MM-DD")
        have_r = set(g("rest_days").split(",")); self.rest = []
        for i, nm in enumerate(A.DAYS_AR):
            c = QPushButton(T(nm)); c.setCheckable(True); c.setChecked(str(i) in have_r); c.setProperty("day", "1"); c.setCursor(Qt.PointingHandCursor); self.rest.append(c)
        self.card, self.uid = QLineEdit(g("card_no")), QSpinBox(); self.uid.setMaximum(65535); self.uid.setValue(int(e.get("device_uid") or (repo.next_device_uid() if emp is None else 0)))
        have = set((e.get("auth_methods") or "finger,palm,password,card,face").split(","))
        self.meth = {k: empui.Toggle(T(t)) for k, t in self.METHODS}; [self.meth[k].setChecked(k in have) for k in self.meth]

        pages_ = []                                  # (عنوان التبويب، الصفحة، يحتاج صلاحية الأجور)
        # 100.39.1: البناء صار من فوق لتحت — كل تبويب بينحط بمكانه بالنافذة قبل ما تنعبّى عناصره. قبل كان ينبني لحاله
        # وبعدين ينقل للنافذة، فـQt يعيد حساب الستايل لكل عنصر مع كل نقلة (ثلاث مرات أبطأ؛ النافذة كانت تاخد ~1.8 ثانية).
        nav, stack = self._sidebar_begin(bv)

        def newpage(label, salary=False):
            pg = empui.Page(); pages_.append((label, pg, salary))
            show_ = {"الراتب": sal_tab, "البنك": bank_tab}.get(label, True)
            if salary and not show_:                 # 100.32.0: صفحات الأجور المخفية تبقى حيّة مخفية (الحفظ بيقرأها)
                pg.setParent(self); pg.hide()
            else:
                self._sidebar_add(nav, stack, label, pg)
            return pg
        empplus.tab_basic(self, e, newpage("الأساسية")); empplus.tab_personal(self, e, newpage("الشخصية")); empplus.tab_social(self, e, newpage("الاجتماعية والتعليم"))
        empplus.tab_address(self, e, newpage("العنوان وجهة الطوارئ")); empplus.tab_work(self, e, newpage("الدوام والعمل")); empplus.tab_job(self, e, newpage("وظيفية إضافية"))
        empplus.tab_salary(self, e, newpage("الراتب", True)); empplus.tab_bank(self, e, newpage("البنك", True))
        self._photo_page(newpage("الصور"), g)
        empplus.tab_finger(self, e, newpage("البصمة"))
        empplus.refresh_summary(self); empplus.refresh_salary(self)
        if emp is not None:
            self._mobile_page(newpage("جوال الحضور"), e)
            self._changes_page(newpage("التعديلات"), e)
        self._sens = {}
        self._apply_field_levels(pages_)
        in_tabs = set(stack.findChildren(QComboBox))       # 100.39.1: نفس الشكل القديم بالضبط — التبويبات كانت لسا برّا النافذة هون
        for cb_ in [c for c in self.findChildren(QComboBox) if c not in in_tabs]:   # قوائم طويلة النص لا تفرض عرضاً أدنى كبيراً على الصفحة
            cb_.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); cb_.setMinimumContentsLength(6)
        # 100.32.0: صفحات الأجور المخفية (بلا صلاحية الرواتب) تبقى حيّة مخفية — كانت تُحذف فيتعطّل «حفظ» (انظر newpage)
        self._sidebar_end(nav, stack)
        foot = QHBoxLayout(); foot.setContentsMargins(16, 4, 16, 14)
        sv = QPushButton("✓  " + T("حفظ")); sv.setObjectName("savebtn"); sv.setCursor(Qt.PointingHandCursor); sv.clicked.connect(self.save); sv.setDefault(True)
        cn = QPushButton(T("إلغاء")); cn.setObjectName("cancelbtn"); cn.setCursor(Qt.PointingHandCursor); cn.clicked.connect(self.reject)
        foot.addWidget(sv); foot.addWidget(cn); foot.addStretch(); v.addLayout(foot)
        try:                                       # 101.1.0: القيم عند الفتح، لنعرف الحقول اللي غيّرها المستخدم فعلاً
            self._d0 = self._collect() if emp else None
        except Exception:
            self._d0 = None

    def _field_widgets(self):
        """عمود → ودجت التعديل (الحقول الحسّاسة بس)."""
        w = {"phone": self.phone, "national_id": self.nid, "email": self.email, "address": self.addr, "emergency_phone": self.em_phone,
             "passport_no": self.passport, "birth_date": self.birth_date, "base_salary": self.base, "hourly_rate": self.rate, "allowances": self.allow,
             "ot_rate": self.otr, "salary_type": self.stype, "bank_name": self.bank_name, "bank_account": self.bank_acc, "bank_iban": self.bank_iban,
             "bank_address": self.bank_addr}
        from .. import fieldperms as FP
        for c in FP.EDIT_COLS:
            if c not in w and c in self.rx.w:
                w[c] = self.rx.w[c]
        return w

    def _apply_field_levels(self, pages_):
        """100.41.0: كل ودجت حسّاس حسب درجته — مخفي: بيختفي مع عنوانه · مقنّع: •••• للقراءة · عرض: للقراءة · تعديل: عادي.
        صفحتا الراتب والبنك: بتظهر بس لما كل حقولها «عرض» أو أكثر، وبتتقفل لما في حقل منها أقل من «تعديل»."""
        from .. import fieldperms as FP
        lv = self.flv
        if lv is None:
            return
        tip = T("ليس لديك صلاحية تعديل هذا الحقل")
        for col, w in self._field_widgets().items():
            f = FP.EDIT_COLS.get(col)
            lvl = FP.level(lv, f)
            if lvl >= FP.EDIT or w is None:
                continue
            self._sens[col] = w
            holder = w.parentWidget()
            if lvl == FP.HIDDEN:
                if isinstance(w, QLineEdit):
                    w.setText("")
                if holder is not None and holder.findChild(QLabel, "flabel") is not None and holder.layout() is not None and holder.layout().count() == 2:
                    holder.hide()
                w.hide()
            elif lvl == FP.MASK and isinstance(w, QLineEdit):
                w.setText(FP.MASKED if w.text() else ""); w.setReadOnly(True); w.setToolTip(T("ليس لديك صلاحية رؤية هذا الحقل"))
            elif isinstance(w, QLineEdit):
                w.setReadOnly(True); w.setToolTip(tip)
            else:
                w.setEnabled(False); w.setToolTip(tip)
        for label, pg, salary in pages_:
            if label == "الراتب" and not all(FP.can_edit(lv, f) for f in ("base_salary", "allowances", "deductions", "ot_pay", "bonuses")):
                for f in ("allowances", "deductions"):
                    if not FP.can_edit(lv, f):
                        for cb, sp in list(getattr(self, "_allow_rows" if f == "allowances" else "_deduct_rows", {}).values()):
                            cb.setEnabled(False); sp.setEnabled(False)
                if not FP.can_edit(lv, "allowances") and hasattr(self, "_cola_card"):
                    self._cola_card.setEnabled(False)
            elif label == "البنك" and not FP.can_edit(lv, "bank"):
                pg.setEnabled(False); pg.setToolTip(tip)
            elif label == "الصور" and FP.level(lv, "id_photo") < FP.EDIT:
                blk = getattr(self, "_id_block", None)
                if blk is not None:
                    blk.setVisible(FP.can_view(lv, "id_photo")); blk.setEnabled(False)

    def _photo_page(self, pg, g):
        """صورة شخصية + صورة الهوية (Base64 بقاعدة البيانات) — طلب المستخدم: صورة لكل موظف وصورة للهوية."""
        from . import empui
        self._photo_b64, self._id_b64 = g("photo_b64"), g("id_photo_b64")

        def photo_block(title, get_b64, set_b64):
            box = empui.section(title, "emp")
            prev = QLabel(); prev.setFixedSize(160, 160); prev.setAlignment(Qt.AlignCenter)
            prev.setStyleSheet("border:1px solid #cbd5e1;border-radius:14px;background:#f8fafc")

            def refresh_prev():
                data = get_b64()
                if data:
                    pm = QPixmap(); pm.loadFromData(base64.b64decode(data))
                    prev.setPixmap(pm.scaled(156, 156, Qt.KeepAspectRatio, Qt.SmoothTransformation))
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
            box.box.addWidget(prev, 0, Qt.AlignCenter)
            r = QHBoxLayout(); b1 = QPushButton(T("رفع صورة")); b1.setProperty("solid", "1"); b1.clicked.connect(pick)
            b2 = QPushButton(T("حذف")); b2.setProperty("ghost", "1"); b2.clicked.connect(clear)
            for b in (b1, b2):
                b.setCursor(Qt.PointingHandCursor); r.addWidget(b)
            box.box.addLayout(r)
            return box
        pg.add(photo_block("الصورة الشخصية", lambda: self._photo_b64, lambda v: setattr(self, "_photo_b64", v)), 0)
        self._id_block = photo_block("صورة الهوية", lambda: self._id_b64, lambda v: setattr(self, "_id_b64", v)); pg.add(self._id_block, 1)

    def _mobile_page(self, pg, e):
        """تسجيل الدخول عبر الجوال: رمز شخصي (PIN) لربط جوال الموظف بصفحة /checkin — يُحفظ فوراً (إجراء أمني مستقل عن زر الحفظ العام)."""
        from . import empui
        s = empui.section("تسجيل الدخول عبر الجوال", "device")
        has_pin = bool(e.get("pin_hash"))
        st = QLabel(T("الحالة: ") + (T("رمز شخصي مُفعَّل") if has_pin else T("لا يوجد رمز شخصي بعد"))); st.setStyleSheet("font-weight:800"); s.box.addWidget(st)
        self.pin_new = QLineEdit(); self.pin_new.setPlaceholderText("4 إلى 8 أرقام"); self.pin_new.setMaxLength(8)
        s.form.addRow(T("رمز شخصي جديد"), self.pin_new)
        row = QHBoxLayout()
        btn_set = QPushButton(T("تعيين / تحديث الرمز")); btn_set.setProperty("solid", "1"); btn_set.clicked.connect(self._set_pin)
        btn_clear = QPushButton(T("إلغاء الرمز")); btn_clear.setProperty("ghost", "1"); btn_clear.clicked.connect(self._clear_pin)
        row.addWidget(btn_set); row.addWidget(btn_clear); s.box.addLayout(row)
        h = QLabel(T("يفتح الموظف صفحة تسجيل الحضور من جواله بإدخال رقمه الوظيفي وهذا الرمز، ثم يفتح القفل ببصمة جهازه (الوجه/الإصبع).")); h.setWordWrap(True); h.setObjectName("chint"); s.box.addWidget(h)
        pg.add(s, 0)

    def _changes_page(self, pg, e):
        """100.41.0: تبويب «التعديلات» — تاريخ كل تعديل على هالموظف (بيتحمّل بس لما ينفتح التبويب)."""
        from . import changespage, empui
        s = empui.section("سجل تعديلات الموظف", "edit")
        self.changes = changespage.EmpChangesWidget(self.repo, e["id"], self.can_salary, self.can_sens)
        s.box.addWidget(self.changes); pg.add_full(s)

    ICONS = {"الأساسية": "emp", "الدوام والعمل": "shift", "الشخصية": "key", "الاجتماعية والتعليم": "customers", "العنوان وجهة الطوارئ": "dept", "وظيفية إضافية": "chart",
             "الراتب": "money", "البنك": "wallet", "الصور": "db", "البصمة": "finger", "جوال الحضور": "device", "التعديلات": "edit"}

    def _sidebar(self, bv, pages_):
        """شريط جانبي بأيقونات + مؤشر اكتمال الملف."""
        nav, stack = self._sidebar_begin(bv)
        for label, pg in pages_:
            self._sidebar_add(nav, stack, label, pg)
        self._sidebar_end(nav, stack)

    def _sidebar_begin(self, bv):
        """100.39.1: الشريط والمكدّس بينحطوا بالنافذة أولاً، والتبويبات بتنضاف وهي فاضية (انظر __init__)."""
        from PySide6.QtWidgets import QListWidget, QProgressBar, QStackedWidget
        box = QWidget(); h = QHBoxLayout(box); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(14)
        bv.insertWidget(0, box, 1)
        nav = QListWidget(); nav.setFixedWidth(220); nav.setIconSize(QSize(28, 28)); nav.setSpacing(1); nav.setObjectName("empnav"); nav.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        stack = QStackedWidget()
        side = QVBoxLayout(); h.addWidget(stack, 1); h.addLayout(side); side.addWidget(nav, 1)
        self.fill_lbl = QLabel(); self.fill_lbl.setAlignment(Qt.AlignCenter); side.addWidget(self.fill_lbl)
        self.fill_bar = QProgressBar(); self.fill_bar.setRange(0, 100); self.fill_bar.setTextVisible(False); self.fill_bar.setFixedHeight(10); side.addWidget(self.fill_bar)
        return nav, stack

    def _sidebar_add(self, nav, stack, label, pg):
        from PySide6.QtWidgets import QListWidgetItem, QScrollArea
        nav.addItem(QListWidgetItem(theme.lux(self.ICONS.get(label, "emp"), 30), T(label)))
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QScrollArea.NoFrame); stack.addWidget(sc); sc.setWidget(pg)

    def _sidebar_end(self, nav, stack):
        nav.currentRowChanged.connect(stack.setCurrentIndex); nav.setCurrentRow(0)
        _fit_empnav(nav)
        t = QTimer(self); t.setInterval(700); t.timeout.connect(self._fill_calc); t.start(); self._fill_calc()

    def _fill_calc(self):
        keys = (self.code.text(), self.name_ar.text(), self.job.text(), self.hire.text(), self.phone.text(), self.nid.text(), self.birth_date.text(), self.addr.text(),
                self.em_phone.text(), self.dept.currentData(), self.edu.text(), self.bank_name.text() if hasattr(self, "bank_name") else "1")
        from . import empplus; empplus.refresh_summary(self)
        v = int(100 * sum(1 for k in keys if k) / len(keys)); self.fill_bar.setValue(v); self.fill_lbl.setText("%s: %d٪" % (T("اكتمال الملف"), v))

    def _collect(self):
        """قيم النافذة كما هي (101.1.0: مفصولة حتى نعرف بالضبط شو غيّر المستخدم قبل طلب الموافقة)."""
        d = dict(name_ar=self.name_ar.text().strip(), name_en=self.name_en.text().strip(), job_title=self.job.text().strip(), phone=self.phone.text().strip(),
                 national_id=self.nid.text().strip(), email=self.email.text().strip(), notes=self.notes.toPlainText(), hire_date=self.hire.text().strip(),
                 dept_id=self.dept.currentData(), shift_id=self.shift.currentData(), salary_type=self.stype.currentData(), hourly_rate=self.rate.value(),
                 base_salary=self.base.value(), allowances=self.allow.value(), ot_rate=self.otr.value(), pattern_id=self.pat.currentData(),
                 pattern_start=self.pat_start.date().toString("yyyy-MM-dd") if self.pat.currentData() else "", card_no=self.card.text().strip(), device_uid=self.uid.value(),
                 auth_methods=",".join(k for k, c in self.meth.items() if c.isChecked()), active=1 if self.active.isChecked() else 0,
                 marital_status=self.marital.currentData(), kids_count=self.kids.value(), dependents_count=self.deps.value(), wives_count=self.wives.value(),
                 education=self.edu.text().strip(), major=self.major.text().strip(), religion=self.religion.text().strip(), nationality=self.nationality.text().strip(),
                 birth_date=self.birth_date.text().strip(), birth_place=self.birth_place.text().strip(), passport_no=self.passport.text().strip(), governorate=self.gov.text().strip(), region=self.region.text().strip(),
                 address=self.addr.text().strip(), emergency_name=self.em_name.text().strip(), emergency_relation=self.em_rel.text().strip(), emergency_phone=self.em_phone.text().strip(),
                 job_category=self.jcat.text().strip(), last_promotion=self.lastprom.text().strip(), prev_job=self.prevjob.text().strip(), prev_employer=self.prevemp.text().strip(),
                 appoint_type=self.apptype.currentData(), iqama_exp=self.iqama_exp.text().strip(), passport_exp=self.passport_exp.text().strip(),
                 contract_end=self.contract_end.text().strip(), bank_name=self.bank_name.text().strip(), bank_account=self.bank_acc.text().strip(),
                 bank_iban=self.bank_iban.text().strip(), bank_address=self.bank_addr.text().strip(), photo_b64=self._photo_b64, id_photo_b64=self._id_b64,
                 rest_days=",".join(str(i) for i, c in enumerate(self.rest) if c.isChecked()), gender=self.gender.currentData(), blood_type=self.blood.currentData(),
                 work_location=self.work_loc.text().strip(), probation_end=self.probation_end.text().strip(), insurance_no=self.ins_no.text().strip(),
                 work_nature=self.work_nature.currentData())
        d.update(empplus_collect(self))
        return d

    def save(self):
        if not (self.name_ar.text().strip() or (self.name_en.text().strip() if hasattr(self, "name_en") else "")):
            return say(self, "اكتب اسم الموظف", True)          # 100.51.1: كان يُحفظ موظف بلا اسم
        hd = self.hire.text().strip()
        if hd:
            try:
                datetime.strptime(hd, "%Y-%m-%d")
            except ValueError:
                return say(self, "تاريخ التعيين يجب أن يكون بصيغة YYYY-MM-DD", True)
        exp_fields = (("الإقامة", self.iqama_exp), ("جواز السفر", self.passport_exp), ("العقد", self.contract_end), ("فترة التجربة", self.probation_end))
        for lbl, w in exp_fields:
            t = w.text().strip()
            if t:
                try:
                    datetime.strptime(t, "%Y-%m-%d")
                except ValueError:
                    return say(self, "تاريخ انتهاء %s يجب أن يكون بصيغة YYYY-MM-DD" % lbl, True)
        err = empplus_validate(self)
        if err:
            return say(self, err, True)
        d = self._collect()
        if self.flv is not None:                     # 100.41.0: اللي مش «تعديل» ما بينكتب ولا بينمحى (مخفي/مقنّع/عرض)
            from .. import fieldperms as FP
            d = FP.editable(self.flv, d)
        if not self.can_hours:
            for k_ in ("work_start", "work_end", "day_hours", "rest_days"):
                d.pop(k_, None)
        elif bool(d.get("work_start")) != bool(d.get("work_end")) or (d.get("work_start") and not A.custom_hours(d)):
            return say(self, "وقت الدوام الخاص: أدخل البداية والنهاية معاً بصيغة HH:MM (مثال 08:30) أو اتركهما فارغين.", True)
        try:
            if self.emp:
                d = self._route_approval(d)                # 101.1.0: الحقول «بموافقة المدير» بتروح طلب، والباقي بينحفظ عادي
                if d is None:
                    return
                new_code = d.pop("code", None) or self.code.text().strip()
                if new_code and new_code != self.emp["code"]:
                    self.repo.update_employee_code(self.emp["id"], new_code)
                    self.repo.log_emp_edit(self.emp, {"code": new_code}, getattr(self, "username", "") or "")
                d = _changed_only(self.emp, d)           # 100.37.0: يُرسل للسيرفر اللي تغيّر بس (كانت الصور تنبعت مع كل حفظ)
                if self.can_salary and d:                # 100.35.4: الأشهر القديمة بتضل برواتبها وقتها
                    self.repo.record_salary_edit(self.emp["id"], d, getattr(self, "username", "") or "", old=self.emp)
                if d:
                    self.repo.update_employee(self.emp["id"], **d)
                    self.repo.log_emp_edit(self.emp, d, getattr(self, "username", "") or "")     # 100.37.3: القيمة القبلية والجديدة
            else:
                self.repo.add_employee(code=self.code.text(), **d)
        except ValueError as ex:
            return say(self, str(ex), True)
        self.accept()

    def _route_approval(self, d):
        """101.1.0: لو تعديل بيانات الموظف (أو أحد الحقول المعدّلة، أو إيقافه) «بموافقة المدير»: طلب بالقيم القديمة والجديدة
        والقيمة القديمة بتضل. يرجع باقي التعديلات اللي بتنحفظ مباشرة، أو None لو المستخدم لغى (النافذة بتضل مفتوحة)."""
        from . import aprui
        chg = _changed_only(self.emp, d)
        d0 = getattr(self, "_d0", None)
        if d0 is not None:                         # بس اللي غيّره المستخدم بالنافذة (مش فروقات القيم الافتراضية)
            chg = {k: v for k, v in chg.items() if k not in d0 or not _same_val(d0.get(k), v)}
        nc = self.code.text().strip()
        if nc and nc != str(self.emp.get("code") or ""):
            chg["code"] = nc
        if not chg:
            return d
        all_edit = aprui.needs(self.repo, "emp.edit")
        cols = [k for k in chg if k != "active" and (all_edit or aprui.needs(self.repo, "", [k]))]
        if "active" in chg and (all_edit or aprui.needs(self.repo, "emp.active")):
            cols.append("active")
        if not cols:
            return d
        rp, memo, name = self.repo, {}, self.emp.get("name_ar") or self.emp.get("code") or ""
        labels = {k: getattr(rp, "CHG_LABELS", {}).get(k, k) for k in cols}

        def shown(k, v):
            if k in getattr(rp, "CHG_PHOTO", ()):
                return "(صورة)" if v else ""
            if k == "active":
                return "نشط" if int(v or 0) else "موقوف"
            try:
                return str(rp._chg_name(k, v, memo) if hasattr(rp, "_chg_name") else v)
            except Exception:
                return str(v if v is not None else "")
        olds = {k: self.emp.get(k) for k in cols}
        if len(cols) == 1:
            k = cols[0]; old_txt, new_txt = shown(k, olds[k]), shown(k, chg[k]); what = " (%s)" % labels[k]
        else:
            old_txt = "، ".join("%s: %s" % (labels[k], shown(k, olds[k]) or "-") for k in cols)
            new_txt = "، ".join("%s: %s" % (labels[k], shown(k, chg[k]) or "-") for k in cols); what = ""
        if cols == ["active"] and not all_edit:
            rid = aprui.submit(self, rp, "emp.active", self.emp["id"], "%s: %s" % ("إيقاف موظف أو إعادة تفعيله", name), old_txt, new_txt,
                               {"ids": [self.emp["id"]], "flag": bool(int(chg["active"] or 0))})
        else:
            rid = aprui.submit(self, rp, "emp.edit", self.emp["id"], "%s: %s%s" % ("تعديل بيانات موظف", name, what), old_txt, new_txt,
                               {"id": self.emp["id"], "fields": {k: chg[k] for k in cols}, "labels": labels,
                                "old": {k: (v if k not in getattr(rp, "CHG_PHOTO", ()) else "") for k, v in olds.items()}})
        if not rid:
            return None
        rest = {k: v for k, v in d.items() if k not in cols}
        if "code" in cols:
            rest["code"] = str(self.emp.get("code") or "")
        return rest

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
    def __init__(self, repo, emp, can_salary=True, can_devices=False, rows=None, idx=0, can=None, user=""):
        super().__init__()
        self._can, self._user = can, user or ""
        from datetime import date as _d
        from .. import summary
        self.repo, self.emp, self.can_salary, self.can_devices, self.summary = repo, emp, can_salary, can_devices, summary
        self.rows = rows if rows else [emp]; self.idx = idx if 0 <= idx < len(self.rows) else 0
        # عرض 760 كان أصغر من الحد الأدنى الفعلي لصف الأزرار العلوي (سهما التنقل + الشهر + التفاصيل اليومية
        # + سحب من الجهاز + سلفة جديدة مجتمعين) — فكانت Qt تُكبّر النافذة تلقائياً بعد هذا الاستدعاء بلا
        # إعادة توسيط، فيخرج جزء من الصف (غالباً سهم "◀" نفسه الذي أُضيف لهذه الميزة بالذات) خارج حدود
        # الشاشة فعلياً ولا يظهر للمستخدم إطلاقاً. 1040 يكفي الصف كاملاً فلا تُكبّر Qt النافذة بعدها.
        fit_window(self, 700, 500, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(self); v.setSpacing(8)
        head_ = QFrame(); head_.setObjectName("emphead"); top = QHBoxLayout(head_); top.setContentsMargins(12, 8, 12, 8)
        self.prev_btn = btn("▶", lambda: self._nav(-1)); self.next_btn = btn("◀", lambda: self._nav(1))
        top.addWidget(self.prev_btn)
        self.avatar = QLabel(); self.avatar.setFixedSize(58, 58); self.avatar.setAlignment(Qt.AlignCenter); top.addWidget(self.avatar)
        names = QVBoxLayout(); names.setSpacing(0)
        self.title_lbl = QLabel(); self.title_lbl.setObjectName("empname"); names.addWidget(self.title_lbl)
        self.sub_lbl = QLabel(); self.sub_lbl.setObjectName("hint"); names.addWidget(self.sub_lbl); top.addLayout(names, 1)
        self.m = QComboBox(); n = _d.today(); y, mo = n.year, n.month
        for i in range(18):
            self.m.addItem("%04d-%02d" % (y, mo)); mo -= 1
            if mo == 0:
                y, mo = y - 1, 12
        self.m.currentIndexChanged.connect(self.load); top.addWidget(self.m); top.addWidget(self.next_btn)
        v.addWidget(head_)
        acts = QHBoxLayout()
        acts.addWidget(icon_btn("الدوام اليومي", self.daily, "cal", "", ""))
        if can_devices and repo.devices():
            acts.addWidget(icon_btn("سحب من الجهاز", self.pull_device, "finger", "", ""))
        if can_salary:
            acts.addWidget(icon_btn("سلفة جديدة", self.add_loan, "wallet", "", ""))
        acts.addStretch()
        if can is not None and can("export"):                    # 100.39.1: الزر الذهبي — تصدير ملف الموظف الكامل
            xb = QPushButton(T("تصدير الملف")); xb.setCursor(Qt.PointingHandCursor); xb.setProperty("royal_fixed", True)
            xb.setToolTip(T("ملف الموظف الكامل: PDF · طباعة · صورة، مع التحكم بكل قسم وحقل"))
            xb.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D77A,stop:1 #C99A2E);color:#1A1405;border:none;"
                             "border-radius:12px;padding:7px 16px;font-weight:800;font-size:14px}QPushButton:hover{border:2px solid #B8901F}")
            xb.clicked.connect(self.export_file); acts.addWidget(xb)
        v.addLayout(acts)
        self.grid = QGridLayout(); self.grid.setSpacing(8); v.addLayout(self.grid, 1)
        self.net = QLabel(); self.net.setObjectName("empnet"); self.net.setAlignment(Qt.AlignCenter); v.addWidget(self.net)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Close)); bb.rejected.connect(self.reject); bb.button(QDialogButtonBox.Close).clicked.connect(self.accept); v.addWidget(bb)
        self._update_header(); self.load()

    def _update_header(self):
        e = self.emp; fp = e.get("device_uid") or 0
        self.setWindowTitle(T("بطاقة الموظف: %s") % e["name"])
        self.title_lbl.setText(e["name"])
        dept = next((d["name_ar"] for d in self.repo.departments() if d["id"] == e.get("dept_id")), "")
        self.sub_lbl.setText("  •  ".join(x for x in ("#%s" % e["code"], e.get("job_title") or "", dept, e.get("phone") or "", "بصمة %d" % fp if fp else "") if x))
        photo = e.get("photo_b64") or ""
        pm = QPixmap()
        if photo:
            pm.loadFromData(base64.b64decode(photo))
        if pm.isNull():
            self.avatar.setPixmap(avatar_icon(e["name"]).pixmap(56, 56))
        else:
            self.avatar.setPixmap(pm.scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.prev_btn.setEnabled(self.idx > 0); self.next_btn.setEnabled(self.idx < len(self.rows) - 1)
        self.prev_btn.setToolTip(T("الموظف السابق") if self.idx > 0 else T("هذا أول موظف بالقائمة"))
        self.next_btn.setToolTip(T("الموظف التالي") if self.idx < len(self.rows) - 1 else T("هذا آخر موظف بالقائمة"))

    def export_file(self):
        from .empexport import open_export
        open_export(self, self.repo, [self.emp], self._can, self._user)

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
        c = A.range_ctx(self.repo, a, b, e)             # 100.37.1: نفس مدخلات الرواتب (الجدول الذكي، +12 ساعة لليلة آخر يوم)
        punches = [p["ts"] for p in self.repo.punches(c["p_from"], c["p_to"]) if p["code"] == e["code"]]
        rows, s = A.ctx_rows(c, e, punches, a, b)
        d = QDialog(self); d.setWindowTitle(T("تفاصيل الدوام اليومية: %s (%s)") % (e["name"], self.m.currentText())); fit_window(d, 860, 600, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(d)
        v.addWidget(QLabel(T("أيام حضور %d  •  غياب %d  •  تأخير %d يوم  •  الساعات %.2f  •  الإضافي %.2f") % (s["present"], s["absent"], s["late_days"], s["hours"], s["ot"])))
        det_h = ["التاريخ", "اليوم", "الوردية", "دخول", "خروج", "الساعات", "تأخير (د)", "خروج مبكر (د)", "إضافي (س)", "الحالة"]
        tb = make_table(det_h); v.addWidget(tb, 1)
        data = [(r["date"], r["day"], r["shift"], r["first"], r["last"], r["hours"] or "", r["late"] or "", r["early"] or "", r["ot"] or "", r["status"]) for r in rows]
        fill(tb, data, [STATUS_COL.get(r["kind"]) for r in rows])
        v.addWidget(QLabel(T("<b>سجل البصمات</b> (دخول / خروج / خروج بإذن ورجوع)")))
        log = self.repo.punch_log(a.isoformat() + " 00:00:00", (b + timedelta(days=1)).isoformat() + " 00:00:00", self.emp["id"], limit=500)
        from .. import punchkinds as _PK; kind_ar = _PK.KIND_AR
        kind_col = _PK.KIND_COL
        logt = make_table(["الوقت", "الحالة"], False); v.addWidget(logt, 1)
        ldata = [(r["ts"], T(kind_ar.get(r["kind"], ""))) for r in log]
        fill(logt, ldata, [kind_col.get(r["kind"]) for r in log])
        bb2 = ar(QDialogButtonBox(QDialogButtonBox.Close)); bb2.rejected.connect(d.reject); bb2.accepted.connect(d.accept); v.addWidget(bb2)
        d.exec()

    @staticmethod
    def tile(ic, color, title, big, note):
        f = QFrame(); f.setObjectName("card"); h = QHBoxLayout(f); h.setContentsMargins(8, 8, 8, 8); h.setSpacing(8)
        pm = QLabel(); pm.setPixmap(theme.lux(ic, 34, (color, color)).pixmap(34, 34)); h.addWidget(pm, 0, Qt.AlignTop)
        c = QVBoxLayout(); c.setSpacing(0)
        for text, style in ((title, "color:#64748B;font-size:11px;font-weight:700"), (big, "color:%s;font-size:20px;font-weight:800" % color), (note, "color:#64748B;font-size:10px")):
            lbl = QLabel(text); lbl.setStyleSheet(style); lbl.setWordWrap(True); c.addWidget(lbl)
        h.addLayout(c, 1); return f

    def load(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.hide(); w.deleteLater()
        c = self.summary.employee_card(self.repo, self.emp["id"], self.m.currentText())
        if not c:
            return
        # 100.41.0: كل مبلغ حسب درجة حقله (مخفي/مقنّع ••••) — بلا صلاحية الأجور القديمة كمان «—»
        from .. import fieldperms as FP
        lv0 = getattr(self.repo, "fields", None)
        lv = lv0 if isinstance(lv0, dict) else (None if self.can_salary else FP.defaults(lambda k: False))

        def hide(x, f="base_salary"):
            lvl = FP.level(lv, f)
            return ("%.2f" % x) if lvl >= FP.VIEW else FP.MASKED if lvl == FP.MASK else "—"
        cards = [("cal", "#2563EB", "أيام الدوام", "%d / %d" % (c["days_worked"], c["work_days"]), "إجازة: %d يوم" % c["leave_days"]),
                 ("late", "#DC2626", "الغياب والتأخير", "%d غياب" % c["absent"], "تأخر %d يوم" % c["late_days"]),
                 ("shift", "#0891B2", "ساعات العمل", "%.2f" % c["hours"], "إضافي %.2f س (يدوي %.2f)" % (c["ot_hours"], c["ot_hours_manual"])),
                 ("money", "#059669", "الراتب الأساسي", hide(c["base_due"]), "%s %s، بدلات %s" % (hide(c["contract"]), "للساعة" if c["type"] == "hourly" else "شهرياً", hide(c["allow"], "allowances"))),
                 ("gift", "#7C3AED", "أجر الإضافي", hide(c["ot_pay"], "ot_pay"), "من البصمات %.2f س" % c["ot_hours_auto"]),
                 ("wallet", "#D97706", "السلف", hide(c["loan_remaining"], "loans"), "قسط الشهر %s، جديدة: %d" % (hide(c["loan_installment"], "loans"), c["loans_new_count"]))]
        for i, args in enumerate(cards):
            self.grid.addWidget(self.tile(*args), i // 3, i % 3)
        self.net.setText("صافي راتب الشهر:  %s" % hide(c["net"], "net_pay"))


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


# صفحة الموظفين نفسها انتقلت إلى emppage.py (تصميم 10.8.0)


# ------------------------------------------------------------------ الأقسام والورديات
SWATCHES = ("#2563EB", "#0EA5E9", "#14B8A6", "#16A34A", "#84CC16", "#EAB308", "#F97316", "#EF4444",
            "#EC4899", "#A855F7", "#6366F1", "#0B1430", "#C99A2E", "#9A6A3C", "#78716C", "#64748B")


def _custom_color(parent, w):
    """منتقي اللون الخاص: نافذة Qt غير أصلية وبلا ستايل البرنامج حتى تظهر شبكة الألوان كاملة بالوضعين."""
    from PySide6.QtWidgets import QColorDialog
    d = QColorDialog(QColor(w.text().strip() or "#2563EB"), parent); d.setOption(QColorDialog.DontUseNativeDialog, True)
    d.setStyleSheet("QWidget{background:#FFFFFF;color:#0B1B3F} QPushButton{background:#F1F4FA;border:1px solid #D6DDEB;border-radius:8px;padding:5px 12px}")
    d.setWindowTitle(T("اختر لوناً"))
    if d.exec() == QDialog.Accepted and d.currentColor().isValid():
        w.setText(d.currentColor().name().upper())


class ColorSwatches(QWidget):
    """دوائر ألوان جاهزة (اختيار بضغطة) + «＋» لون خاص؛ القيمة تُكتب بحقل النص المرتبط (Hex)."""
    def __init__(self, line):
        super().__init__(); self.line = line; self.btns = []
        from PySide6.QtWidgets import QGridLayout
        g = QGridLayout(self); g.setContentsMargins(0, 4, 0, 4); g.setSpacing(8)
        for i, c in enumerate(SWATCHES + ("+",)):
            b = QPushButton("＋" if c == "+" else ""); b.setFixedSize(34, 34); b.setCursor(Qt.PointingHandCursor); b.setProperty("royal_fixed", True)
            b.setToolTip(T("لون خاص") if c == "+" else c)
            b.clicked.connect(lambda _=False, cc=c: self.pick(cc)); g.addWidget(b, i // 9, i % 9); self.btns.append((c, b))
        self.prev = QLabel(); self.prev.setProperty("royal_fixed", True); g.addWidget(self.prev, 2, 0, 1, 9)
        line.textChanged.connect(self.paint); self.paint()

    def pick(self, c):
        if c == "+":
            _custom_color(self, self.line)
        else:
            self.line.setText(c)

    def paint(self, *_):
        cur = (self.line.text().strip() or "").upper()
        for c, b in self.btns:
            if c == "+":
                b.setStyleSheet("QPushButton{border:2px dashed #94A3B8;border-radius:17px;background:transparent;color:#64748B;font-size:16px;font-weight:900}")
                continue
            on = c.upper() == cur
            b.setText("✓" if on else "")
            b.setStyleSheet("QPushButton{background:%s;border-radius:17px;border:%s;color:#fff;font-size:15px;font-weight:900}QPushButton:hover{border:3px solid #E9C46A}"
                            % (c, "3px solid #0B1B3F" if on else "2px solid rgba(255,255,255,.6)"))
        if cur:
            self.prev.setText("●  " + T("اللون المختار") + "  " + cur)
            self.prev.setStyleSheet("color:%s;font-weight:900;font-size:13px" % cur)
        else:
            self.prev.setText(T("بلا لون (يُختار تلقائياً)")); self.prev.setStyleSheet("color:#64748B;font-weight:700;font-size:12px")


class SimpleDialog(QDialog):
    def __init__(self, title, fields, values=None):
        super().__init__(); self.setWindowTitle(T(title)); fit_window(self, 560 if any(k == "color" for k, _ in fields) else 380, 160, margin=24, min_w=0, min_h=0); f = rtl_form(QFormLayout(self)); self.w = {}
        f.addRow(dialog_header(T(title) if values else T("%s جديد" % T(title)), "dept", "#2563EB", "#DBEAFE"))
        for k, lbl in fields:
            self.w[k] = QLineEdit((values or {}).get(k, "") or "")
            if k == "color":
                # 100.32.0: دوائر ألوان تُختار بضغطة (منتقي Qt لم يكن يُظهر الألوان مع تصميم البرنامج) + «＋» للون خاص.
                self.w[k].hide(); sw = ColorSwatches(self.w[k]); f.addRow(lbl, sw)
            else:
                f.addRow(lbl, self.w[k])
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

    def _pick_color(self, w):
        _custom_color(self, w)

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
            lines = ["%s: %s" % (T(h), v) for h, v in zip(self._headers[1:], data[1:]) if str(v) != ""]
            c = RecordCard(self.card_icon, str(data[0]), lines, raw.get("color") if isinstance(raw, dict) else "")
            c.double = lambda k=i: (self.cards[k].setChecked(True), self.on_edit())
            self.grid.addWidget(c, i // 4, i % 4); self.cards.append(c)

    def cur(self):
        return next((r for r, c in zip(self.rows, self.cards) if c.isChecked()), None)

    def on_add(self):
        if (self.perm and not self.need(self.perm)) or not self.need_act("add"):
            return
        if self._add and self._add():
            self.log("إضافة في «%s»" % self.perm); self.refresh()

    def on_edit(self, *_):
        c = self.cur()
        if c and self._edit and (not self.perm or self.need(self.perm)) and self.need_act("edit") and self._edit(c[2]):
            self.log("تعديل في «%s»" % self.perm); self.refresh()

    def on_del(self):
        c = self.cur()
        if c and self._del and (not self.perm or self.need(self.perm)) and self.need_act("delete") and ask(self, "حذف السجل المحدد؟"):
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
    return GenericPage(repo, lc, "الأقسام", "هيكل الشركة: لكل قسم لون مميّز يظهر بقوائم الموظفين والتقارير",
                       ["القسم", "الاسم الإنجليزي", "المدير", "الموظفون"],
                       load,
                       lambda: edit(None), edit, repo.delete_department, perm="departments")



class TimePick(QWidget):
    """100.32.0: وقت 24 ساعة بخانتين منفصلتين (الساعة : الدقيقة) — نفس واجهة QTimeEdit (time/setTime/timeChanged)."""
    timeChanged = Signal(object)

    def __init__(self, hhmm="08:00"):
        super().__init__(); h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6); self.setLayoutDirection(Qt.LeftToRight)
        self.h, self.m = QComboBox(), QComboBox()
        for i in range(24):
            self.h.addItem("%02d" % i, i)
        for i in range(60):
            self.m.addItem("%02d" % i, i)
        for cb, tip in ((self.h, T("الساعة")), (self.m, T("الدقيقة"))):
            cb.setToolTip(tip); cb.setMaxVisibleItems(12); cb.currentIndexChanged.connect(lambda *_: self.timeChanged.emit(self.time()))
        c = QLabel(":"); c.setStyleSheet("font-size:18px;font-weight:900;background:transparent")
        # 100.33.0: الوقت بخانة واحدة شكلها «الصبح 08:00» — الساعة يسار والدقيقة يمين مثل أي ساعة، والفترة قبلها
        self.hint = QLabel(); self.hint.setObjectName("tphint"); self.hint.setMinimumWidth(44)
        self.box = QFrame(); self.box.setObjectName("tpbox"); self.box.setLayoutDirection(Qt.LeftToRight); bh = QHBoxLayout(self.box); bh.setContentsMargins(10, 2, 4, 2); bh.setSpacing(2)
        bh.addWidget(self.hint); bh.addWidget(self.h); bh.addWidget(c); bh.addWidget(self.m)
        self.box.setStyleSheet("QFrame#tpbox{border:1.5px solid #CBD5E1;border-radius:12px;background:palette(base)}"
                               "QFrame#tpbox:hover{border-color:#C99A2E}"
                               "QLabel#tphint{color:#64748B;font-size:12px;font-weight:700;background:transparent}"
                               "QComboBox{border:none;background:transparent;font-size:15px;font-weight:900;padding:2px 4px;min-width:40px}"
                               "QComboBox::drop-down{width:0;border:none}QComboBox::down-arrow{image:none;width:0}")
        for cb in (self.h, self.m):
            cb.setMinimumWidth(46)
        h.addWidget(self.box); h.addStretch()
        self.timeChanged.connect(self._hint); self.setTime(QTime.fromString(hhmm or "08:00", "HH:mm"))

    def changeEvent(self, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.LayoutDirectionChange and self.layoutDirection() != Qt.LeftToRight:
            self.setLayoutDirection(Qt.LeftToRight)              # الساعة يسار والدقيقة يمين دائماً (08:30)
        super().changeEvent(e)

    def _hint(self, t):
        hh = t.hour(); part = T("صباحاً") if 5 <= hh < 12 else T("ظهراً") if 12 <= hh < 15 else T("عصراً") if 15 <= hh < 18 else T("مساءً") if 18 <= hh < 24 else T("ليلاً")
        self.hint.setText(part)

    def time(self):
        return QTime(int(self.h.currentData() or 0), int(self.m.currentData() or 0))

    def setTime(self, t):
        if not t.isValid():
            t = QTime(8, 0)
        self.h.setCurrentIndex(t.hour()); self.m.setCurrentIndex(t.minute()); self._hint(t)


def _ot_default():
    """100.41.0: معامل الإضافي للوردية الجديدة من «النظام المالي» (افتراضي 1.5)."""
    r = _ACTIVE_REPO
    try:
        return float(r.num_setting("ot_weekday_default", 1.5) or 1.5) if r is not None else 1.5
    except Exception:
        return 1.5


class ShiftDialog(QDialog):
    def __init__(self, shift=None):
        super().__init__(); self.setWindowTitle(T("وردية")); fit_window(self, 420, 420, margin=24, min_w=0, min_h=0); s = shift or {}; f = rtl_form(QFormLayout(self))
        f.addRow(dialog_header(T("وردية جديدة") if not shift else T("تعديل الوردية"), "shift", "#2563EB", "#DBEAFE"))
        self.name = QLineEdit(s.get("name", ""))
        # 100.32.0: الساعة والدقيقة كل وحدة بخانة (QTimeEdit كان يسمح بكتابة 00:08 بدل 08:00 دون انتباه)
        self.start, self.end = TimePick(s.get("start_t", "08:00")), TimePick(s.get("end_t", "16:00"))
        self.info = QLabel(); self.info.setObjectName("hint")
        pre = QWidget(); ph = QHBoxLayout(pre); ph.setContentsMargins(0, 0, 0, 0)
        from . import hrplus
        for nm, a, b in hrplus.SHIFT_PRESETS:
            bt = QPushButton(T(nm)); bt.setObjectName("seg")
            bt.clicked.connect(lambda _=False, n=nm, a=a, b=b: (self.name.setText(n), self.start.setTime(QTime.fromString(a, "HH:mm")), self.end.setTime(QTime.fromString(b, "HH:mm"))))
            ph.addWidget(bt)
        ph.addStretch()
        def upd(*_):
            self.info.setText(T("المدة: ") + T(hrplus.shift_info(self.start.time().toString("HH:mm"), self.end.time().toString("HH:mm"))))
        self.start.timeChanged.connect(upd); self.end.timeChanged.connect(upd)
        self.grace, self.brk = QSpinBox(), QSpinBox(); self.grace.setMaximum(240); self.brk.setMaximum(480); self.grace.setValue(int(s.get("grace_min", 10))); self.brk.setValue(int(s.get("break_min", 0)))
        self.ot = QDoubleSpinBox(); self.ot.setRange(0, 5); self.ot.setSingleStep(0.25); self.ot.setDecimals(2); self.ot.setValue(float(s.get("ot_mult", 1.5) if s.get("ot_mult") is not None else _ot_default()))
        self.ot.setSpecialValueText(T("0، يدوي"))                 # 100.32.0: صفر = الإضافي لا يُحسب تلقائياً (يُدخل يدوياً بالرواتب)
        self.ot_hint = QLabel(T("0 = لا يُحتسب الإضافي تلقائياً من البصمات (يُدخل يدوياً في الرواتب) · 1.5 = ساعة الإضافي بساعة ونصف من الأجر"))
        self.ot_hint.setObjectName("hint"); self.ot_hint.setWordWrap(True)
        f.addRow(T("نماذج جاهزة"), pre)
        for lbl, w in (("اسم الوردية", self.name), ("بداية الدوام", self.start), ("نهاية الدوام", self.end), ("", self.info), ("سماح التأخير (دقيقة)", self.grace), ("مدة الاستراحة المخصومة (دقيقة)", self.brk), ("معامل الإضافي", self.ot), ("", self.ot_hint)):
            f.addRow(lbl, w)
        upd()
        have = set(str(s.get("weekend", "4,5")).split(",")); self.days = []
        for i, n in enumerate(A.DAYS_AR):
            c = QCheckBox(n); c.setChecked(str(i) in have); self.days.append(c); f.addRow("عطلة أسبوعية" if i == 0 else "", c)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

    def accept(self):
        """100.32.0: تنبيه إذا الوردية أقصر من ساعة (غالباً الوقت مكتوب بالمقلوب مثل 00:08 بدل 08:00)."""
        a, b = A._m(self.start.time().toString("HH:mm")), A._m(self.end.time().toString("HH:mm"))
        mins = (b - a) % 1440 or 1440
        if mins < 60 and not SYNC and not ask(self, T("مدة الوردية %d دقيقة فقط، هل الوقت صحيح؟ (مثلاً 08:00 وليس 00:08)") % mins):
            return
        super().accept()

    def vals(self):
        return dict(name=self.name.text().strip(), start_t=self.start.time().toString("HH:mm"), end_t=self.end.time().toString("HH:mm"), grace_min=self.grace.value(),
                    break_min=self.brk.value(), ot_mult=self.ot.value(), weekend=",".join(str(i) for i, c in enumerate(self.days) if c.isChecked()))


class HolidaysDialog(QDialog):
    def __init__(self, repo):
        super().__init__(); self.repo = repo; self.setWindowTitle(T("العطل الرسمية")); fit_window(self, 460, 420, margin=24, min_w=0, min_h=0); v = QVBoxLayout(self)
        v.addWidget(dialog_header(T("العطل الرسمية"), "cal", "#2563EB", "#2563EB"))
        self.t = make_table(["التاريخ", "المناسبة"]); v.addWidget(self.t)
        ar_ = QHBoxLayout(); self.auto = QCheckBox(T("تحديث العطل الفلسطينية تلقائياً من الإنترنت عند توفّره"))
        self.auto.setChecked(repo.setting("hol_auto", "1") == "1"); self.auto.toggled.connect(lambda on: repo.set_setting("hol_auto", "1" if on else "0"))
        ar_.addWidget(self.auto, 1); ar_.addWidget(btn("تحديث الآن", self.sync)); v.addLayout(ar_)
        r = QHBoxLayout(); self.d = QDateEdit(QDate.currentDate()); self.d.setCalendarPopup(True); self.d.setDisplayFormat("yyyy-MM-dd"); self.n = QLineEdit(); self.n.setPlaceholderText("المناسبة")
        r.addWidget(self.d); r.addWidget(self.n, 1); r.addWidget(btn("إضافة", self.add)); r.addWidget(btn("حذف", self.rm)); v.addLayout(r)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Close)); bb.rejected.connect(self.reject); bb.accepted.connect(self.accept); v.addWidget(bb); self.load()

    def load(self):
        self.rows = self.repo.holidays(); fill(self.t, [(h["day"], h["name"]) for h in self.rows])

    def sync(self):
        from .. import holidays_ps
        n, src = holidays_ps.sync(self.repo, use_net=True); self.load()
        say(self, "أُضيفت %d عطلة (المصدر: %s). لم يُمسّ ما أدخلته يدوياً." % (n, src))

    def add(self):
        try:
            self.repo.add_holiday(self.d.date().toString("yyyy-MM-dd"), self.n.text().strip())
        except ValueError as ex:
            return say(self, str(ex), True)
        except Exception:
            return say(self, "هذا التاريخ مسجّل مسبقاً", True)
        self.n.clear(); self.load()

    def rm(self):
        i = self.t.currentRow()
        if 0 <= i < len(self.rows):
            try:
                self.repo.delete_holiday(self.rows[i]["id"])
            except ValueError as ex:
                return say(self, str(ex), True)
            self.load()


# ------------------------------------------------------------------ الأجهزة
BRANDS = (("ZKTeco (بروتوكول مباشر: بصمة/وجه/بطاقة)", "zkteco"),
          ("Hikvision (عبر ISAPI: بصمة/وجه/بطاقة)", "hikvision"),
          ("Dahua (لفتح الأبواب: وجه/بصمة/بطاقة)", "dahua"))


class DeviceDialog(QDialog):
    def __init__(self, repo, dev=None):
        super().__init__(); self.repo, self.dev = repo, dev; self.setWindowTitle(T("جهاز بصمة")); fit_window(self, 460, 420, margin=24, min_w=0, min_h=0); d = dev or {}; f = rtl_form(QFormLayout(self))
        f.addRow(dialog_header(T("جهاز بصمة جديد") if not dev else T("تعديل بيانات الجهاز"), "device", "#0ea5e9", "#2563EB"))
        self.name, self.ip = QLineEdit(d.get("name", "")), QLineEdit(d.get("ip", "")); self.ip.setPlaceholderText("192.168.1.201"); self.ip.setLayoutDirection(Qt.LeftToRight)
        self.name.setPlaceholderText("يُسحب تلقائياً من إعدادات الجهاز نفسه، أو اكتبه يدوياً")
        self.name_pull = QPushButton(T("سحب")); self.name_pull.setToolTip(T("سحب اسم الجهاز تلقائياً من الجهاز نفسه")); self.name_pull.setFixedWidth(34); self.name_pull.setObjectName("iconbtn")
        self.name_pull.clicked.connect(self.pull_name)
        name_row = QHBoxLayout(); name_row.setContentsMargins(0, 0, 0, 0); name_row.addWidget(self.name, 1); name_row.addWidget(self.name_pull)
        self.brand = QComboBox()
        for label, val in BRANDS:
            self.brand.addItem(label, val)
        self.brand.setCurrentIndex({"hikvision": 1, "dahua": 2}.get((d.get("brand") or "zkteco"), 0))
        self.port = QSpinBox(); self.port.setRange(1, 65535); self.port.setValue(int(d.get("port") or 4370))
        self.pw = QSpinBox(); self.pw.setMaximum(999999); self.pw.setValue(int(d.get("password") or 0))
        self.http_user = QLineEdit(d.get("http_user", "")); self.http_user.setLayoutDirection(Qt.LeftToRight)
        self.http_pass = QLineEdit(d.get("http_pass", "")); self.http_pass.setEchoMode(QLineEdit.Password); self.http_pass.setLayoutDirection(Qt.LeftToRight)

        self.purpose = QComboBox()
        self.purpose.addItem(T("حضور وانصراف (بصماته تُحتسب في كشف الرواتب)"), "attendance")
        self.purpose.addItem(T("فتح أبواب فقط (بصماته لا تُحتسب حضوراً، تُسجَّل بسجل التدقيق فقط)"), "door")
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
        is_hik = self._cur_brand() in ("hikvision", "dahua")
        if self._first_sync:
            self._first_sync = False
        elif int(self.port.value()) in (4370, 80, 443):
            self.port.setValue(80 if is_hik else 4370)
        self.pw_lab.setVisible(not is_hik); self.pw.setVisible(not is_hik)
        for w in (self.user_lab, self.http_user, self.pass_lab, self.http_pass):
            w.setVisible(is_hik)
        dahua = self._cur_brand() == "dahua"
        if dahua:
            self.purpose.setCurrentIndex(1)
        self.purpose.setEnabled(not dahua)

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
        self.res.setText("جارٍ الفحص…"); self.tbtn.setEnabled(False)

        def done(steps, err):
            self.tbtn.setEnabled(True)
            if err:
                return self.res.setText("%s" % err)
            self.res.setText("<br>".join("%s <b>%s</b>: %s" % ("✓" if ok else "✗", n, m) for n, ok, m in steps))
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
    def __init__(self, dev, on_select, on_test, on_edit, on_del, caps=None, info=None):
        # 100.33.0: بطاقة عمودية مثل التصميم — الاسم والحالة فوق، الموديل والمستخدمين وآخر سحب، شو بيدعم، وأزرار صغيرة
        super().__init__(); self.dev = dev; self.setObjectName("devcard"); info = info or {}
        self.setCursor(Qt.PointingHandCursor); self.setMinimumWidth(250)
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(6)
        from . import theme
        from .homecards import ElideLabel
        is_hik = (dev.get("brand") or "zkteco") == "hikvision"
        is_door = (dev.get("punch_mode") or "attendance") == "door"
        top = QHBoxLayout(); top.setSpacing(10)
        icon_lbl = QLabel(); icon_lbl.setFixedSize(46, 46)
        icon_lbl.setPixmap(theme.lux("lock" if is_door else "device", 46).pixmap(46, 46))
        if is_door:
            icon_lbl.setToolTip(T("جهاز فتح أبواب: بصماته لا تُحتسب حضوراً"))
        meta = QVBoxLayout(); meta.setSpacing(0)
        nm = ElideLabel(dev["name"] or T("(بلا اسم)")); nm.setObjectName("devname"); nm.setStyleSheet("font-weight:900;font-size:15px")
        self.pill = QLabel(""); self.pill.setStyleSheet("font-size:12px;font-weight:800")
        meta.addWidget(nm); meta.addWidget(self.pill)
        top.addWidget(icon_lbl); top.addLayout(meta, 1); v.addLayout(top)
        users = info.get("users"); cap = info.get("users_cap")
        rows = ((T("الموديل"), ("Hikvision" if is_hik else "ZKTeco") + ((" · " + str(dev.get("serial"))) if dev.get("serial") else "")),
                (T("المستخدمون"), ("%s%s" % (users, (" / %s" % cap) if cap else "")) if users is not None else T("غير معروف (اسحب أو اقرأ)")),
                (T("الغرض"), T("فتح أبواب") if is_door else T("حضور وانصراف")),
                (T("آخر سحب"), dev.get("last_sync") or T("لم يتم بعد")))
        for k_, v_ in rows:
            r_ = QHBoxLayout(); a_ = QLabel(k_); a_.setStyleSheet("color:#64748B;font-size:12px;font-weight:800")
            b_ = ElideLabel(str(v_)); b_.setStyleSheet("font-size:12.5px;font-weight:900"); b_.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            r_.addWidget(a_); r_.addWidget(b_, 1); v.addLayout(r_)
        if caps:                                    # 100.32.0: شو الجهاز بيدعم — أخضر مدعوم، رمادي لا
            ch = QHBoxLayout(); ch.setSpacing(4)
            for k, lab in (("finger", "إصبع"), ("face", "وجه"), ("pw", "رمز"), ("card", "كارت")):
                on = caps.get(k); x = QLabel(T(lab)); x.setAlignment(Qt.AlignCenter)
                x.setStyleSheet("border-radius:9px;padding:3px 4px;font-size:11px;font-weight:800;%s" % (
                    "background:#F0FDF4;color:#166534;border:1px solid #BBF7D0" if on else "background:#F8FAFC;color:#94A3B8;border:1px solid #E2E8F0"))
                ch.addWidget(x, 1)
            v.addLayout(ch)
        bt = QHBoxLayout(); bt.setSpacing(5)
        for txt, fn, tip in ((T("فحص"), on_test, T("اختبار الاتصال")), (T("تعديل"), on_edit, T("تعديل")), (T("حذف"), on_del, T("حذف"))):
            b = QPushButton(txt); b.setMinimumHeight(32); b.setToolTip(tip); b.setProperty("role", "danger" if fn is on_del else "")
            b.setProperty("perm", "devices.ops")
            b.clicked.connect(lambda _=False, fn=fn, d=dev: fn(d))
            bt.addWidget(b, 1)
        v.addLayout(bt)
        self._ip = dev.get("ip") or ""
        self._on_select = on_select
        self.set_status(None)
        self.set_selected(False)

    def mousePressEvent(self, e):
        self._on_select(self.dev); super().mousePressEvent(e)

    def set_status(self, ok):
        ip = getattr(self, "_ip", "")
        if ok is None:
            self.pill.setText(ip); self.pill.setStyleSheet("color:#64748B;font-size:12px;font-weight:800")
        elif ok:
            self.pill.setText("● " + T("متصل") + " · " + ip); self.pill.setStyleSheet("color:#16A34A;font-size:12px;font-weight:900")
        else:
            self.pill.setText("● " + T("منقطع") + " · " + ip); self.pill.setStyleSheet("color:#DC2626;font-size:12px;font-weight:900")

    def set_selected(self, flag):
        self.setStyleSheet("QFrame#devcard{border:%s; border-radius:18px; background:%s}"
                            % (("2px solid #C99A2E", "#FFFDF5") if flag else ("1px solid #E3E8F2", "#ffffff")))


def pull_summary(r):
    """ملخص سحب المستخدمين مع كل ما لم يُسحب وسببه (حد الترخيص، أخطاء، أسماء تالفة على الجهاز)."""
    s = "تم: %d مستخدم (جدد %d، محدّثون %d)" % (r["total"], r["new"], r["updated"])
    if r["total"] == 0:
        s += "\nالجهاز لم يُرجع أي مستخدم. تأكد من كلمة سر الاتصال، أو استخدم «سحب الحضور» فينشئ الموظفين من أرقام البصمات."
    if r.get("skipped"):
        s += "\n%d مستخدم لم يُضافوا لأنك بلغت حد الموظفين في الترخيص." % r["skipped"]
    if r.get("failed"):
        s += "\nتعذّر %d: %s" % (len(r["failed"]), "، ".join("%s (%s)" % f for f in r["failed"][:5]))
    if r.get("bad_names"):
        s += "\nاسم تالف على الجهاز نفسه (علامات استفهام) للأرقام: %s، صحّح الاسم من الموظفين ثم «إرسال الموظفين» للجهاز." % "، ".join(r["bad_names"][:10])
    return s


class DevicesPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "أجهزة البصمة", "أجهزة ZKTeco أو Hikvision على الشبكة: اختبار الاتصال، سحب الحضور والمستخدمين، إرسال الموظفين، ضبط الوقت")
        # تصميم 10.10.0: الأرقام داخل الشريط الملوّن أعلى الصفحة بدل صف بطاقات منفصل
        self.c_total = hero_stat(self, "إجمالي الأجهزة"); self.c_on = hero_stat(self, "متصلة الآن")
        self.c_off = hero_stat(self, "منقطعة"); self.c_fp = hero_stat(self, "بصمات مسجَّلة")
        tiles = QHBoxLayout(); tiles.setSpacing(6)
        for text, fn, ic in (("إضافة جهاز", self.on_add, "new"), ("سحب الحضور", self.on_collect, "download"), ("سحب المستخدمين", self.on_pull, "customers"),
                             ("إصلاح الأسماء", self.on_fix_names, "refresh"), ("إرسال الموظفين", self.on_push, "upload"), ("ترتيب أرقام البصمة", self.on_renumber, "refresh"), ("تفعيل بصمة", self.on_enroll, "finger"),
                             ("ضبط الوقت", self.on_time, "shift"), ("تصدير Excel", self.on_export, "print")):
            tiles.addWidget(action_tile(text, fn, ic, perm="devices.ops", primary=ic == "new"))
        tiles.addStretch(); self.v.addLayout(tiles)
        # 100.32.0: بطاقات الأجهزة بشبكة، وتحتها «موظفو الجهاز وطرق دخولهم» — أيقونة لكل طريقة (إصبع/وجه/رمز/كارت)،
        # الأخضر مسجّل والرمادي مش مسجّل؛ ضغطة على الأيقونة = تسجيلها مباشرة. التقرير على الجنب.
        from PySide6.QtWidgets import QGridLayout
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame); scroll.setMaximumHeight(300); scroll.setMinimumHeight(250)
        self.list_host = QWidget(); self.list_v = QGridLayout(self.list_host); self.list_v.setSpacing(8); self.list_v.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(self.list_host); self.v.addWidget(scroll)
        body = QHBoxLayout(); body.setSpacing(12)
        mcard = QFrame(); mcard.setObjectName("glassbar"); mv = QVBoxLayout(mcard); mv.setContentsMargins(12, 10, 12, 10); mv.setSpacing(6)
        mh = QHBoxLayout(); mh.setSpacing(8)
        from .homecards import ElideLabel as _EL
        self.meth_title = _EL(T("موظفو الجهاز وطرق دخولهم")); self.meth_title.setStyleSheet("font-size:15px;font-weight:900"); mh.addWidget(self.meth_title)
        self.emp_search = QLineEdit(); self.emp_search.setPlaceholderText(T("بحث…")); self.emp_search.setFixedWidth(220); self.emp_search.setClearButtonEnabled(True)
        self.emp_search.textChanged.connect(lambda *_: self._meth_filter()); mh.addWidget(self.emp_search)
        rd = QPushButton(theme.lux("refresh", 16), T("قراءة من الجهاز")); rd.setProperty("perm", "devices.ops"); rd.clicked.connect(self.on_read_methods); mh.addWidget(rd)
        mh.addStretch(1)
        mv.addLayout(mh)
        # 100.39.1: الشرح بسطر لحاله تحت (كان ينقصّ بـ «…» على شاشة 1366 وتضيع «الرقم = عدد الأصابع»)
        leg = QLabel(T("مسجّل · غير مسجّل: اضغط على الأيقونة لتسجيلها · الرقم = عدد الأصابع")); leg.setObjectName("hint"); leg.setWordWrap(True); mv.addWidget(leg)
        palm = QLabel(T("بصمة الكف: تُسجَّل من لوحة الجهاز نفسه، لأن بروتوكول الجهاز لا يسمح للبرنامج بفتح تسجيل الكف.")); palm.setObjectName("hint"); palm.setWordWrap(True); mv.addWidget(palm)
        self.meth_note = QLabel(""); self.meth_note.setObjectName("hint"); self.meth_note.setWordWrap(True); mv.addWidget(self.meth_note)
        self.mt = make_table(["الرقم", "الاسم", "القسم", T("إصبع"), T("وجه"), T("رمز"), T("كارت"), T("البصمة على الجهاز")])
        self.mt.setSelectionBehavior(QTableWidget.SelectRows); self.mt.verticalHeader().setDefaultSectionSize(40)
        self.mt.cellClicked.connect(self._meth_click); mv.addWidget(self.mt, 1)
        body.addWidget(mcard, 1)
        # تقرير جانبي يظهر بجانب الشاشة بدل الصندوق السفلي
        side = QFrame(); side.setObjectName("sidereport"); side.setFixedWidth(300); sv = QVBoxLayout(side); sv.setContentsMargins(12, 12, 12, 12); sv.setSpacing(6)
        st = QLabel(T("تقرير العمليات")); st.setStyleSheet("font-size:14px;font-weight:900"); sv.addWidget(st)
        self.log_box = QPlainTextEdit(); self.log_box.setReadOnly(True); sv.addWidget(self.log_box, 1)
        clr = QPushButton(T("مسح التقرير")); clr.clicked.connect(self.log_box.clear); sv.addWidget(clr)
        body.addWidget(side); self.v.addLayout(body, 1)
        self._picked = None
        self.rows, self.cards, self.selected_id, self.factory = [], [], None, None
        self._emp_map = {}
        self.refresh()

    def on_export(self):
        heads = ["الاسم", "العنوان", "المنفذ", "النوع", "الغرض", "آخر سحب"]
        rows = [(d.get("name", ""), d.get("ip", ""), d.get("port", ""), d.get("brand", "") or "ZKTeco",
                 "فتح أبواب" if (d.get("punch_mode") or "attendance") == "door" else "حضور وانصراف", d.get("last_sync") or "لم يُسحب بعد") for d in self.rows]
        export_table(self, "أجهزة البصمة", heads, rows, "devices")

    def refresh(self):
        self.rows = self.repo.devices()
        if self.selected_id not in {d["id"] for d in self.rows}:
            self.selected_id = self.rows[0]["id"] if self.rows else None
        while self.list_v.count():
            w = self.list_v.takeAt(0).widget()
            if w:
                w.hide(); w.deleteLater()
        self.cards = []
        for i, d in enumerate(self.rows):
            mc = self._meth_cache(d["id"]); capx = mc.get("caps") or {}
            c = DeviceCard(d, self._select, self._quick_test, self._quick_edit, self._quick_del, self._caps(d),
                           {"users": len(mc["users"]) if mc.get("users") is not None else None, "users_cap": capx.get("users_cap")})
            c.set_selected(d["id"] == self.selected_id)
            cols = max(1, min(4, (max(self.width(), 900) - 40) // 290))   # 100.33.0: لحد 4 بطاقات بالسطر حسب عرض الشاشة
            self.list_v.addWidget(c, i // cols, i % cols)
            self.cards.append(c)
        if not self.rows:                                  # حالة فارغة: بدل مساحة بيضا بلا شرح
            e = QLabel("<div style='font-size:17px;font-weight:800;color:#334155'>%s</div><div style='font-size:13px;color:#64748B;margin-top:6px'>%s</div>" % (T("لا توجد أجهزة بصمة بعد"), T("اضغط «إضافة جهاز» وأدخل اسم الجهاز وعنوان IP الخاص به.")))
            e.setAlignment(Qt.AlignCenter); e.setWordWrap(True); e.setMinimumHeight(200)
            self.list_v.addWidget(e, 0, 0)
        total = len(self.rows)
        emps = self._emps = self.repo.employees()          # 100.39.1: مرة وحدة لكل تحديث (جدول طرق الدخول بيستعملها كمان)
        self.c_total.big.setText(str(total)); self.c_fp.big.setText(str(len(emps)))
        self._emp_map = {"%s · %s" % (e["code"], e["name"]): e for e in emps}
        comp = QCompleter(sorted(self._emp_map)); comp.setCaseSensitivity(Qt.CaseInsensitive); comp.setFilterMode(Qt.MatchContains)
        self.emp_search.setCompleter(comp)
        self.c_on.big.setText("—"); self.c_off.big.setText("—")
        self._fill_methods()
        self.apply_perms()  # بطاقات الأجهزة تُعاد بناؤها بكل refresh()، فلازم نعيد تطبيق الصلاحيات على أزرارها الجديدة
        self._probe_all()

    def _probe_all(self):
        """يفحص حالة الاتصال الحيّة لكل الأجهزة بخيط واحد بالخلفية (فحص منفذ سريع فقط، بلا تسجيل دخول كامل)."""
        import socket
        devs = list(self.rows)
        timeout = 0.05 if SYNC else 1.2  # الاختبارات (SYNC=True) تشغّل هذا بلا خيط فتبقى سريعة بمهلة قصيرة جداً

        def one(d):
            try:
                socket.create_connection((d["ip"], int(d["port"])), timeout=timeout).close(); return True
            except Exception:
                return False

        def probe():
            # 100.39.1: كل الأجهزة بنفس الوقت — 20 جهاز طافي كانوا ياخدوا 24 ثانية واحد ورا التاني، هلق ~1.2 ثانية
            if len(devs) <= 1:
                return {d["id"]: one(d) for d in devs}
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=min(24, len(devs)), thread_name_prefix="devprobe") as ex:
                return dict(zip([d["id"] for d in devs], ex.map(one, devs)))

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
        self._fill_methods()

    # ---------------- 100.32.0: طرق الدخول لكل موظف على الجهاز
    def _meth_cache(self, did):
        import json
        try:
            return json.loads(self.repo.setting("devmeth_%s" % did, "") or "{}")
        except ValueError:
            return {}

    def _meth_save(self, did, data):
        import json
        self.repo.set_setting("devmeth_%s" % did, json.dumps(data, ensure_ascii=False))

    def _caps(self, d):
        """قدرات الجهاز: من آخر «قراءة من الجهاز» (سعة الوجوه) أو من اسم الموديل."""
        c = self._meth_cache(d["id"]).get("caps") or {}
        name = " ".join(str(d.get(k) or "") for k in ("name", "model", "serial")).lower()
        face = bool(c.get("faces_cap")) or any(w in name for w in ("face", "speed", "mb", "iface", "uface", "وجه"))
        return {"finger": True, "face": face, "pw": True, "card": True, "known": bool(c)}

    def _fill_methods(self):
        if not hasattr(self, "mt"):
            return
        d = next((x for x in self.rows if x["id"] == self.selected_id), None)    # 100.32.1: بدون رسالة «اختر جهازاً» عند فتح/تحديث الصفحة
        self.mt.setRowCount(0)
        if not d:
            self.meth_title.setText(T("موظفو الجهاز وطرق دخولهم")); return
        self.meth_title.setText(T("موظفو «%s» وطرق دخولهم") % d["name"])
        cache = self._meth_cache(d["id"]); users = cache.get("users") or {}; faces = set(cache.get("faces") or [])
        self.meth_note.setText((T("آخر قراءة من الجهاز: %s") % cache.get("t")) if cache.get("t") else T("اضغط «قراءة من الجهاز» لعرض المسجّل فعلاً على الجهاز. قبل ذلك تظهر البطاقة ورقم البصمة من ملف الموظف فقط."))
        caps = self._caps(d); deps = {x["id"]: x["name_ar"] for x in self.repo.departments()}
        self._meth_rows = []
        emps = getattr(self, "_emps", None)
        if emps is None:
            emps = self._emps = self.repo.employees()
        # 100.39.1: عدد الأسطر مرة وحدة والجدول ما بينرسم لحد ما يخلص (insertRow لكل موظف كان يعيد الحساب 1500 مرة)
        self.mt.setUpdatesEnabled(False); self.mt.setRowCount(len(emps))
        for r, e in enumerate(emps):
            u = users.get(str(e["code"])) or {}
            st = {"finger": int(u.get("fingers") or 0), "face": str(e["code"]) in faces, "pw": bool(u.get("pw")),
                  "card": bool(u.get("card")) or bool(str(e.get("card_no") or "").strip())}
            self._meth_rows.append(e)
            for c, v in enumerate((e["code"], e["name"], deps.get(e.get("dept_id"), ""))):
                self.mt.setItem(r, c, QTableWidgetItem(str(v)))
            for j, k in enumerate(("finger", "face", "pw", "card")):
                on = bool(st[k]); sup = caps.get(k, True)
                txt = (("%d" % st[k]) if k == "finger" and on else ("✓" if on else ("—" if not sup else "＋")))
                it = QTableWidgetItem(txt); it.setTextAlignment(Qt.AlignCenter)
                it.setBackground(QColor("#DCFCE7" if on else "#F1F5F9" if sup else "#FAFAFA")); it.setForeground(QColor("#166534" if on else "#94A3B8"))
                it.setToolTip(T("مسجّل: اضغط لإعادة التسجيل") if on else T("الجهاز لا يدعمها") if not sup else T("غير مسجّل: اضغط لتسجيله"))
                self.mt.setItem(r, 3 + j, it)
            tt = str(cache.get("t") or ""); newset = set(cache.get("new") or [])
            from datetime import date as _d
            hm = tt[-5:] if tt[:10] == _d.today().isoformat() else tt[5:]     # اليوم: الساعة بس · غير هيك: الشهر-اليوم والساعة
            if not users:
                s_it = QTableWidgetItem("—"); s_it.setForeground(QColor("#94A3B8"))
            elif str(e["code"]) not in users:                # ممكن يكون مسجّل على جهاز ثاني — رمادي مش أحمر
                s_it = QTableWidgetItem("— " + T("غير موجود على الجهاز")); s_it.setForeground(QColor("#94A3B8"))
            elif not any(st.values()):
                s_it = QTableWidgetItem(T("ليس له بصمة على الجهاز")); s_it.setForeground(QColor("#B91C1C")); s_it.setBackground(QColor("#FEF2F2"))
            elif str(e["code"]) in newset:
                s_it = QTableWidgetItem(T("جديدة: سُحبت %s") % hm); s_it.setForeground(QColor("#1D4ED8")); s_it.setBackground(QColor("#EFF6FF"))
            else:
                s_it = QTableWidgetItem("✓ " + (T("على الجهاز · سُحبت %s") if cache.get("pulled") else T("على الجهاز · قُرئت %s")) % hm)
                s_it.setForeground(QColor("#166534")); s_it.setBackground(QColor("#F0FDF4"))
            self.mt.setItem(r, 7, s_it)
        self.mt.setUpdatesEnabled(True)
        self._meth_filter()

    def _meth_filter(self):
        if not hasattr(self, "mt"):
            return
        t = self.emp_search.text().strip().lower()
        if not t and not any(self.mt.isRowHidden(r) for r in range(self.mt.rowCount())):
            return                                          # 100.39.1: ما في بحث ولا سطر مخفي — ولا إشي نعمله
        hide_rows(self.mt, lambda r: bool(t) and t not in " ".join(self.mt.item(r, c).text() for c in range(3) if self.mt.item(r, c)).lower())

    def on_read_methods(self):
        d = self.cur()
        if not d or not self.need("devices.ops"):
            return
        self.log_box.appendPlainText("«%s»: قراءة طرق الدخول المسجّلة من الجهاز…" % d["name"])

        def done(res, err):
            r = res or {}
            if err or not r.get("ok"):
                return self.log_box.appendPlainText("تعذّرت القراءة: %s" % (err or r.get("msg")))
            info = self._store_methods(d["id"], r)
            self.log_box.appendPlainText("تمت القراءة: %d مستخدم على الجهاز\n   %s" % (len(r["users"]), info)); self.refresh()
        run_bg(self, lambda: zkdevice.read_methods(d, self.factory), done)

    def _meth_click(self, row, col):
        if col < 3 or col > 6 or row >= len(getattr(self, "_meth_rows", [])):
            return
        if not self.need("devices.ops"):
            return
        e = self._meth_rows[row]; d = self.cur(); self._picked = e
        kind = ("finger", "face", "pw", "card")[col - 3]
        caps = self._caps(d)
        if caps.get("known") and not caps.get(kind, True):   # 100.32.1: قبل «قراءة من الجهاز» ما منعرف قدراته، فما بنمنع
            return say(self, "هذا الجهاز لا يدعم هذه الطريقة.", True)
        if kind == "finger":
            from PySide6.QtWidgets import QInputDialog
            names = ["إبهام اليمين", "سبابة اليمين", "وسطى اليمين", "بنصر اليمين", "خنصر اليمين", "إبهام الشمال", "سبابة الشمال", "وسطى الشمال", "بنصر الشمال", "خنصر الشمال"]
            # 100.39.1: الأصابع المسجّلة عليها ✓، والاختيار الافتراضي أول إصبع فاضي — قبل كان دايماً «سبابة اليمين» حتى لو
            # مسجّلة، فالجهاز يرفض التسجيل فوقها
            fids = set(((self._meth_cache(d["id"]).get("users") or {}).get(str(e["code"])) or {}).get("fids") or [])
            items = [("✓ " if i in fids else "") + T(x) + ((" — " + T("مسجّل")) if i in fids else "") for i, x in enumerate(names)]
            first = next((i for i in (1, 0, 6, 5, 2, 7, 3, 8, 4, 9) if i not in fids), 1)
            pick, ok = QInputDialog.getItem(self, T("بصمة إصبع"), T("أي إصبع لـ «%s»؟") % e["name"], items, first, False)
            if ok:
                i = items.index(pick)
                if i in fids and not ask(self, "هذا الإصبع مسجّل مسبقاً. هل تريد حذف بصمته القديمة وتسجيلها من جديد؟"):
                    return
                self._enroll_with(i, replace=i in fids)
        elif kind == "face":
            had = str(e["code"]) in set(self._meth_cache(d["id"]).get("faces") or [])
            self._enroll_with(zkdevice.FACE_ID, replace=had)
        elif kind == "pw":
            self.on_set_password()
        else:
            self._set_card(e, d)

    def _set_card(self, e, d, read=None):
        from PySide6.QtWidgets import QInputDialog
        hik = (d.get("brand") or "zkteco").strip().lower() == "hikvision"
        if hik and read is None:                     # 100.39.1: Hikvision: الجهاز نفسه بيقرأ الكارت لما الموظف يقرّبه
            if ask(self, "قرّب بطاقة «%s» من قارئ الجهاز بعد الضغط على «نعم» (خلال 30 ثانية).\nأو اضغط «لا» لكتابة الرقم يدوياً." % e["name"]):
                self.log_box.appendPlainText("«%s»: الجهاز بانتظار البطاقة: قرّبها من القارئ الآن…" % d["name"])

                def got(r, err):
                    r = r or {}
                    if err or not r.get("ok"):
                        self.log_box.appendPlainText("%s، اكتب الرقم يدوياً." % (err or r.get("msg")))
                    else:
                        self.log_box.appendPlainText("انقرأ الكارت: %s" % r["card"])
                    self._set_card(e, d, r.get("card") or "")
                return run_bg(self, lambda: zkdevice.capture_card(d, 30, self.factory), got)
        hint = T("رقم كارت «%s»:") % e["name"] if hik else T("رقم كارت «%s» (اكتب الرقم المطبوع على الكارت، أو امسحه بقارئ كروت USB):") % e["name"]
        num, ok = QInputDialog.getText(self, T("رقم الكارت"), hint, text=str(read or e.get("card_no") or ""))
        if not ok:
            return
        num = num.strip()
        if num and not num.isdigit():
            return say(self, "رقم الكارت أرقام فقط.", True)
        if num and not hik and int(num) > zkdevice.CARD_MAX:
            return say(self, "رقم البطاقة أطول مما يقبله الجهاز.", True)
        self.repo.update_employee(e["id"], card_no=num); self.log("جهاز: كارت الموظف %s" % e["code"])
        self.repo.log_emp_edit(e, {"card_no": num}, self.username)
        self.log_box.appendPlainText("«%s»: إرسال الكارت للجهاز…" % e["name"])

        def done(res, err):
            r = res or {}
            if not err and r.get("ok", bool(r.get("sent"))):
                self.log_box.appendPlainText("تم تسجيل البطاقة للموظف «%s»، ويمكنه تقريبها من الجهاز للدخول والخروج من الآن" % e["name"])
            else:
                self.log_box.appendPlainText("حُفظت البطاقة في ملف الموظف لكنها لم تصل إلى الجهاز: %s" % (err or r.get("msg") or ""))
            self.refresh()
        run_bg(self, lambda: zkdevice.set_device_card(self.repo, d, dict(e, card_no=num), self.factory), done)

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
        if not self.need("devices.ops"):                 # 100.51.1: الصلاحية داخل الإجراء نفسه (مش بس زر معطّل)
            return
        mx = self.lc.limits()[1]
        if mx and len(self.rows) >= mx:
            return say(self, "بلغت حد الأجهزة في ترخيصك (%d)" % mx, True)
        if DeviceDialog(self.repo).exec() == QDialog.Accepted:
            self.refresh()

    def on_edit(self):
        d = self.cur()
        if d and self.need("devices.ops") and DeviceDialog(self.repo, d).exec() == QDialog.Accepted:
            self.refresh()

    def on_del(self):
        d = self.cur()
        if d and self.need("devices.ops") and ask(self, "حذف الجهاز «%s»؟ (بصماته المسحوبة تبقى)" % d["name"]):
            self.repo.delete_device(d["id"]); self.refresh()

    def _go(self, title, fn, show):
        d = self.cur()
        if not d or not self.need("devices.ops"):
            return
        self.log_box.appendPlainText("%s ..." % title); self.log("جهاز: " + title)

        def done(res, err):
            self.log_box.appendPlainText(("✗ " + T("تعذّر: %s") % err) if err else "✓ " + show(res)); self.refresh()   # علامة نجاح/فشل واضحة بسجل العمليات
            if not err and title != "اختبار الاتصال":
                w = self.window()                              # حدّث بقية البرنامج (موظفون، لوحة التحكم، تنبيهات) بعد أي سحب/إرسال
                if hasattr(w, "data_changed"):
                    w.data_changed()
        run_bg(self, lambda: fn(d), done)

    def on_test(self):
        # zkdevice.test/collect/pull_users/push_users/set_time كلها تفحص brand الجهاز داخلياً وتُحوِّل
        # العملية لسائق Hikvision عند الحاجة (انظر zkdevice._is_hikvision) — ما في داعي لاختيار السائق هون.
        def show(steps):
            return "نتيجة الفحص:\n" + "\n".join("   %s %s: %s" % ("✓" if ok else "✗", n, m) for n, ok, m in steps)
        self._go("اختبار الاتصال", lambda d: zkdevice.test(d, self.factory), show)

    def on_collect(self):
        def show(r):
            if r.get("door"):
                return "تم: %(count)d بصمة فتح باب (هذا الجهاز مخصَّص لفتح الأبواب، ما احتُسبت حضوراً، سُجِّلت بسجل التدقيق) خلال %(seconds)s ث" % r
            return "تم: %(new)d بصمة جديدة من %(total)d (مستخدمو الجهاز %(users)d، جدد %(new_users)d) خلال %(seconds)s ث" % r + (("\nتعذّر %d مستخدم" % len(r["failed"])) if r.get("failed") else "") + (("\n%d اسم تالف على الجهاز" % len(r["bad_names"])) if r.get("bad_names") else "") + ("، تجاوز حد الترخيص: %d" % r["skipped"] if r["skipped"] else "")
        did = (self.cur() or {}).get("id")

        def work(d):                                    # 100.33.0: السحب اليدوي بيحدّث كمان «البصمة على الجهاز» لكل موظف
            r = zkdevice.collect(self.repo, d, self.lc.limits()[0], self.factory)
            if not r.get("door") and (d.get("brand") or "zkteco") != "hikvision":
                try:
                    r["methods"] = zkdevice.read_methods(d, self.factory)
                except Exception as ex:
                    r["methods"] = {"ok": False, "msg": str(ex)}
            return r

        def show2(r):
            msg = show(r); m = r.get("methods") or {}
            if m.get("ok") and did is not None:
                msg += "\n" + self._store_methods(did, m, pulled=True)
            return msg
        self._go("سحب الحضور", work, show2)

    def on_pull(self):
        # 100.33.0: مع سحب المستخدمين منقرا بصماتهم كمان، فكل موظف إلو بصمة بيبيّن «موجودة على الجهاز · انسحبت الساعة …»
        did = (self.cur() or {}).get("id")

        def work(d):
            r = zkdevice.pull_users(self.repo, d, False, self.lc.limits()[0], self.factory)
            try:
                r["methods"] = zkdevice.read_methods(d, self.factory)
            except Exception as ex:                     # القراءة إضافية — فشلها ما بيفشّل السحب
                r["methods"] = {"ok": False, "msg": str(ex)}
            return r

        def show(r):
            msg = pull_summary(r); m = r.get("methods") or {}
            if m.get("ok") and did is not None:
                msg += "\n" + self._store_methods(did, m, pulled=True)
            return msg
        self._go("سحب المستخدمين", work, show)

    def _store_methods(self, did, m, pulled=False):
        """يحفظ طرق الدخول المقروءة من الجهاز ويعلّم الجديد منها (اللي ما كان بآخر قراءة) — يرجع ملخّص للتقرير."""
        from datetime import datetime as _dt
        old = self._meth_cache(did); prev = old.get("users") or {}
        users = m.get("users") or {}
        new = sorted(k for k, u in users.items() if int((u or {}).get("fingers") or 0) and not int((prev.get(k) or {}).get("fingers") or 0))
        self._meth_save(did, {"t": _dt.now().strftime("%Y-%m-%d %H:%M"), "users": users, "caps": m.get("caps") or old.get("caps") or {},
                              "faces": old.get("faces") or [], "new": new if prev else [], "pulled": bool(pulled)})
        n_f = sum(1 for u in users.values() if int((u or {}).get("fingers") or 0)); n_p = sum(1 for u in users.values() if (u or {}).get("pw"))
        n_c = sum(1 for u in users.values() if (u or {}).get("card")); none = sum(1 for u in users.values() if not any((u or {}).values()))
        s = T("البصمات: %d موظف لهم بصمة إصبع · %d رمز · %d بطاقة") % (n_f, n_p, n_c)
        if prev and new:
            s += " · " + T("حُفظت %d بصمات جديدة") % len(new)
        if none:
            s += " · " + T("%d موظف ليس لهم أي طريقة تسجيل") % none
        return s

    def on_fix_names(self):
        """إصلاح أسماء ظهرت علامات استفهام (????) أو حروف مشوّهة بدل العربي — سجلات قديمة اتسحبت قبل
        إصلاح ترميز الأسماء (cp1256)، فبقيت محفوظة مشوّهة بقاعدة البيانات ولا يصلحها السحب العادي
        (ما بيستبدل اسم موجود أصلاً). هاد الزر يعيد سحب كل الأسماء من الجهاز نفسه ويستبدل أي اسم محفوظ
        بالاسم الصحيح الحالي على الجهاز، ويفرض كتابته بالعربي مباشرة."""
        if self.cur() and ask(self, "سيُستبدل اسم كل موظف له اسم محفوظ حالياً باسمه الصحيح من الجهاز نفسه (مفيد لإصلاح الأسماء التي ظهرت علامات استفهام أو مشوّهة). متابعة؟"):
            self._go("إصلاح الأسماء من الجهاز", lambda d: zkdevice.pull_users(self.repo, d, True, self.lc.limits()[0], self.factory, name_lang="ar"),
                     lambda r: "تم: %(total)d مستخدم، أُعيد كتابة اسم %(updated)d موظف من الجهاز" % r)

    def on_renumber(self):
        if not ask(self, "سيُعاد ترقيم «رقم البصمة» لكل الموظفين بالترتيب 1، 2، 3... بلا فراغات.\n"
                         "بعدها أرسل الموظفين للجهاز، ولتجنّب تكرار المستخدمين احذف المستخدمين القدامى من الجهاز أولاً.\nمتابعة؟"):
            return
        n = self.repo.renumber_device_uids()
        self.repo.audit(self.username, "إعادة ترقيم أرقام البصمة تسلسلياً (%d موظف)" % n)
        say(self, "تم: تغيّر رقم البصمة لـ %d موظف. الآن اضغط «إرسال الموظفين»." % n)
        self.window().data_changed()

    def on_push(self):
        """إرسال الموظفين للجهاز: الكل أو المحدَّدين فقط (قائمة مع بحث وتحديد الكل)."""
        if not self.cur():
            return
        dlg = PushUsersDialog(self.repo)
        if dlg.exec() != QDialog.Accepted:
            return
        codes = dlg.codes()
        if not codes:
            return say(self, "لم تحدّد أي موظف.", True)

        def show(r):
            msg = "أُرسل %d موظف%s" % (r["sent"], ("، وتخطّى %d بلا رقم جهاز صالح (%s)" % (len(r["skipped"]), "، ".join(map(str, r["skipped"][:8])))) if r["skipped"] else "")
            if r.get("truncated"):
                msg += "\nالاسم طويل وانقصّ على الجهاز (حد %d حرفاً) لهؤلاء:\n   " % zkdevice.NAME_MAX + "\n   ".join(r["truncated"])
            return msg
        self._go("إرسال الموظفين", lambda d: zkdevice.push_users(self.repo, d, self.factory, codes), show)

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
            return say(self, "رقم الموظف غير صالح لجهاز البصمة (يجب أن يكون رقماً صحيحاً بين 1 و65535)، اضبط «رقم الجهاز» بملف الموظف أولاً.", True)
        self.log_box.appendPlainText("الجهاز «%s» الآن بوضع تسجيل بصمة جديدة، قل للموظف «%s» يقف عند الجهاز ويضع إصبعه الآن (عادة 3 مرات حسب تعليمات الجهاز)…" % (d["name"], e["name"]))
        self.log("جهاز: تفعيل بصمة الموظف %s" % e["code"])

        def done(res, err):
            if err or not (res or {}).get("ok"):
                self.log_box.appendPlainText("تعذّر تسجيل البصمة: %s" % (err or (res or {}).get("msg") or "لم تُرصد بصمة خلال المهلة، جرّب مرة أخرى"))
            else:
                self.log_box.appendPlainText("تم تسجيل بصمة الموظف «%s» بنجاح، جاهز يبصم دخول/خروج من الآن" % e["name"])
                self.repo.log_change(self.username, "device", d.get("id") or 0, e["id"], "تسجيل بصمة · %s" % d["name"], "", "مسجّل")
            self.refresh()
        run_bg(self, lambda: zkdevice.enroll_user(d, uid, self.factory), done)


    def _search_emp(self):
        t = self.emp_search.text().strip()
        if not t:
            return None
        if t in self._emp_map:
            return self._emp_map[t]
        hits = [e for k, e in self._emp_map.items() if t in k]
        return hits[0] if len(hits) == 1 else None

    def _enroll_target(self):
        d = self.cur()
        if not d or not self.need("devices.ops"):
            return None, None
        e = self._picked or self._search_emp()
        self._picked = None
        if not e:
            say(self, "اضغط على أيقونة الطريقة جنب الموظف بالجدول", True); return None, None
        return d, e

    def _enroll_with(self, finger, replace=False, target=None):
        d, e = target or self._enroll_target()
        if not d:
            return
        if getattr(self, "_enrolling", False):       # 100.39.1: ضغطتين ورا بعض كانوا يفتحوا تسجيلين على نفس الجهاز
            return say(self, "توجد عملية تسجيل جارية الآن: انتظر انتهاءها.", True)
        face = finger == zkdevice.FACE_ID
        what = "الوجه" if face else "الإصبع"
        self._enrolling = True
        self.log_box.appendPlainText(("«%s»: فُتحت على الجهاز شاشة تسجيل الوجه للموظف «%s». ليقف الموظف أمام الكاميرا ويتبع التعليمات على الشاشة (المهلة دقيقة)…"
                                      if face else "«%s»: الجهاز في وضع تسجيل الإصبع للموظف «%s». ليضع الموظف الإصبع نفسه 3 مرات حسب تعليمات الجهاز (المهلة دقيقة)…")
                                     % (d["name"], e["name"]))
        self.log("جهاز: تفعيل بصمة %s للموظف %s" % (what, e["code"]))

        def done(res, err):
            self._enrolling = False
            r = res or {}
            if not err and r.get("exists"):
                if ask(self, T("هذا الإصبع مسجّل مسبقاً للموظف «%s» على الجهاز. هل تريد حذف بصمته القديمة وتسجيلها من جديد؟") % e["name"]):
                    return self._enroll_with(finger, True, (d, e))
                return self.log_box.appendPlainText(T("تم الإلغاء: بقيت البصمة القديمة كما هي."))
            if not err and r.get("unknown"):
                self.log_box.appendPlainText("%s" % r.get("msg"))
            elif err or not r.get("ok"):
                self.log_box.appendPlainText("تعذّر التسجيل: %s" % (err or r.get("msg") or "لم يُرصد شيء خلال المهلة"))
                return
            else:
                self.log_box.appendPlainText("تم تسجيل بصمة %s للموظف «%s»، وهو جاهز لبصمة الدخول والخروج من الآن" % (what, e["name"]))
            c = self._meth_cache(d["id"])
            if face:
                c["faces"] = sorted(set(c.get("faces") or []) | {str(e["code"])})
            else:
                u = (c.setdefault("users", {})).setdefault(str(e["code"]), {})
                fids = sorted(set(u.get("fids") or []) | {finger}); u["fids"] = fids
                u["fingers"] = max(len(fids), int(u.get("fingers") or 0) + (0 if replace else 1))
            self._meth_save(d["id"], c); self._fill_methods()
        run_bg(self, lambda: zkdevice.enroll_employee(self.repo, d, e, finger, self.factory, replace=replace), done)

    def on_enroll_finger(self):
        self._enroll_with(0)

    def on_enroll_face(self):
        self._enroll_with(zkdevice.FACE_ID)

    def on_set_password(self):
        d, e = self._enroll_target()
        if not d:
            return
        from PySide6.QtWidgets import QInputDialog
        pw, ok = QInputDialog.getText(self, T("كلمة مرور الجهاز"), T("كلمة مرور (أرقام، حتى 8 خانات) للموظف «%s» على الجهاز:") % e["name"], QLineEdit.Password)
        if not ok or not pw.strip():
            return
        pw = pw.strip()
        if not (pw.isdigit() and len(pw) <= 8):
            return say(self, "كلمة مرور الجهاز أرقام فقط وبحد أقصى 8 خانات.", True)
        # 100.39.1: الكلمة مخفية وهي بتنكتب، فمنطلب كتابتها مرة ثانية — غلطة بحرف كانت تقفل الموظف برّا
        pw2, ok = QInputDialog.getText(self, T("كلمة مرور الجهاز"), T("اكتب كلمة المرور مرة ثانية للتأكيد:"), QLineEdit.Password)
        if not ok:
            return
        if pw2.strip() != pw:
            return say(self, "الكلمتان غير متطابقتين: لم يُرسل شيء إلى الجهاز.", True)
        self.log("جهاز: ضبط كلمة مرور للموظف %s" % e["code"])

        def done(res, err):
            r = res or {}
            ok = not err and r.get("ok")
            if ok:
                self.log_box.appendPlainText("ضُبطت كلمة مرور الجهاز للموظف «%s».\n   على الجهاز: يكتب رقمه «%s» ويضغط OK، فيطلب منه الجهاز كلمة المرور." % (e["name"], e["code"]))
                c = self._meth_cache(d["id"]); u = (c.setdefault("users", {})).setdefault(str(e["code"]), {}); u["pw"] = True
                self._meth_save(d["id"], c); self._fill_methods()
            else:
                self.log_box.appendPlainText("تعذّر ضبط كلمة المرور: %s" % (err or r.get("msg")))
        run_bg(self, lambda: zkdevice.set_device_password(self.repo, d, e, pw, self.factory), done)


class PushUsersDialog(QDialog):
    """اختيار الموظفين المراد إرسالهم للجهاز: الكل (الافتراضي) أو تحديد بعضهم، مع بحث."""
    def __init__(self, repo):
        super().__init__(); self.setWindowTitle(T("إرسال الموظفين إلى الجهاز")); fit_window(self, 460, 560, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(dialog_header(T("إرسال الموظفين إلى الجهاز"), "upload", "#2563EB", "#DBEAFE"))
        body = QWidget(); b = QVBoxLayout(body); b.setContentsMargins(14, 12, 14, 12); v.addWidget(body, 1)
        self.q = QLineEdit(); self.q.setPlaceholderText(T("بحث بالاسم أو الرقم")); self.q.textChanged.connect(self._filter); b.addWidget(self.q)
        self.all = QCheckBox(T("تحديد الكل")); self.all.setChecked(True); self.all.toggled.connect(self._toggle_all); b.addWidget(self.all)
        self.lst = QListWidget(); b.addWidget(self.lst, 1)
        for e in repo.emp_brief():               # 100.39.1
            it = QListWidgetItem("%s · %s" % (e["code"], e["name"])); it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked); it.setData(Qt.UserRole, e["code"]); self.lst.addItem(it)
        self.cnt = QLabel(""); b.addWidget(self.cnt); self.lst.itemChanged.connect(lambda *_: self._count()); self._count()
        bb = ar(QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); b.addWidget(bb)

    def _toggle_all(self, on):
        self.lst.blockSignals(True)
        for i in range(self.lst.count()):
            if not self.lst.item(i).isHidden():
                self.lst.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.lst.blockSignals(False); self._count()

    def _filter(self, t):
        t = t.strip().lower()
        self.lst.setUpdatesEnabled(False)
        for i in range(self.lst.count()):
            self.lst.item(i).setHidden(bool(t) and t not in self.lst.item(i).text().lower())
        self.lst.setUpdatesEnabled(True)

    def _count(self):
        n = sum(1 for i in range(self.lst.count()) if self.lst.item(i).checkState() == Qt.Checked)
        self.cnt.setText("%d / %d %s" % (n, self.lst.count(), T("موظف محدَّد")))

    def codes(self):
        return [self.lst.item(i).data(Qt.UserRole) for i in range(self.lst.count()) if self.lst.item(i).checkState() == Qt.Checked]


class EnrollDialog(QDialog):
    """اختيار الموظف قبل تفعيل تسجيل بصمته (DevicesPage.on_enroll)."""
    def __init__(self, repo):
        super().__init__(); self.repo = repo; self.setWindowTitle(T("تفعيل بصمة لموظف")); f = rtl_form(QFormLayout(self))
        f.addRow(dialog_header(T("تفعيل بصمة لموظف"), "finger", "#2563EB", "#DBEAFE"))
        self.emp = QComboBox(); [self.emp.addItem("%s · %s" % (e["code"], e["name"]), e["id"]) for e in repo.emp_brief()]
        f.addRow(T("الموظف"), self.emp)
        note = QLabel(T("بعد الضغط «موافق» يدخل جهاز البصمة بوضع تسجيل إصبع جديد لهذا الموظف مباشرة، اطلب منه الوقوف عند الجهاز فوراً ووضع إصبعه (عادة 3 مرات) حسب تعليمات الجهاز."))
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
        self.emp = QComboBox(); [self.emp.addItem("%s · %s" % (e["code"], e["name"]), e["code"]) for e in repo.emp_brief()]
        self.d = QDateEdit(QDate.currentDate()); self.d.setCalendarPopup(True); self.d.setDisplayFormat("yyyy-MM-dd")
        self.t = QTimeEdit(QTime.currentTime()); self.t.setLayoutDirection(Qt.LeftToRight); self.t.setDisplayFormat("HH:mm")
        from .. import punchkinds as _PK
        self.kind = QComboBox(); [self.kind.addItem(T(n), v) for n, v in _PK.CHOICES]
        for l, w in (("الموظف", self.emp), ("التاريخ", self.d), ("الوقت", self.t), ("نوع البصمة", self.kind)):
            f.addRow(l, w)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.save); bb.rejected.connect(self.reject); f.addRow(bb)

    def save(self):
        if self.emp.currentData() is None:
            return say(self, "لا يوجد موظفون", True)
        ts = self.d.date().toString("yyyy-MM-dd") + " " + self.t.time().toString("HH:mm") + ":00"
        from . import aprui
        if aprui.needs(self.repo, "punch.add"):          # 101.1.0: «بموافقة المدير» — طلب بدل الحفظ المباشر
            nm = self.emp.currentText().split(" · ", 1)[-1]
            eid = next((e["id"] for e in self.repo.emp_brief() if str(e["code"]) == str(self.emp.currentData())), 0)
            rid = aprui.submit(self, self.repo, "punch.add", eid, "إضافة بصمة يدوية: %s" % nm, "", "%s  %s" % (ts[:16], self.kind.currentText()),
                               {"code": self.emp.currentData(), "ts": ts, "punch": self.kind.currentData(), "kind_text": self.kind.currentText()})
            if rid:
                self.accept()
            return
        try:
            self.repo.add_punches(0, [(self.emp.currentData(), ts, 0, self.kind.currentData())], "manual")
        except ValueError as ex:
            return say(self, str(ex), True)
        self.repo.log_manual_punch(self.emp.currentData(), ts, self.kind.currentText(), "بصمة يدوية")    # 100.37.3
        self.accept()


class DailyBars(QWidget):
    """أعمدة الحضور يوماً بيوم (أزرق، وبرتقالي لأيام التأخير الكثير) — صفحة الحضور والتقارير 10.11.0."""
    def __init__(self):
        super().__init__(); self.data = []; self.setMinimumHeight(150)

    def set(self, data):
        self.data = data; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w, h = self.width(), self.height()
        if not self.data:
            return
        top = max(1, max(v for _, v, _ in self.data)); n = len(self.data); bw = w / n; base = h - 18
        f = QFont(self.font()); f.setPointSizeF(6.5); p.setFont(f)
        for i, (day, v, warn) in enumerate(self.data):
            x = w - (i + 1) * bw; bh = (base - 4) * v / top
            from PySide6.QtGui import QLinearGradient
            g = QLinearGradient(0, base - bh, 0, base); g.setColorAt(0, QColor("#FBBF24" if warn else "#60A5FA")); g.setColorAt(1, QColor("#F59E0B" if warn else "#2563EB"))
            p.setPen(Qt.NoPen); p.setBrush(g if v else QColor("#E2E8F0")); p.drawRoundedRect(QRectF(x + bw * 0.12, base - max(bh, 2), bw * 0.76, max(bh, 2)), 3, 3)
            if n <= 16 or day % 5 == 0 or day == 1:
                p.setPen(QColor("#64748B")); p.drawText(QRectF(x, base + 2, bw, 14), Qt.AlignCenter, str(day))
        p.end()


class ReportsPage(Page):
    _own_sel = True
    SUM_H = ["الرقم", "الموظف", "أيام الحضور", "الغياب", "أيام التأخير", "دقائق التأخير", "الساعات", "الإضافي", "إجازات", "بصمات ناقصة"]
    DET_H = ["التاريخ", "اليوم", "الوردية", "دخول", "خروج", "الساعات", "تأخير (د)", "خروج مبكر (د)", "إضافي (س)", "الحالة"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الحضور والتقارير", "اختر الشهر وموظفاً (أو الكل)، تأخير، غياب، ساعات، إضافي، وتصدير Excel / PDF")
        top = QHBoxLayout(); self.m, self.e = QComboBox(), QComboBox(); self.m.addItems(month_choices()); self.m.currentIndexChanged.connect(self.refresh); self.e.currentIndexChanged.connect(self.refresh)
        top.addWidget(QLabel("الشهر")); top.addWidget(self.m)
        from . import hrplus
        self.rng = hrplus.RangeBar(self.m); self.rng.changed.connect(self.refresh); top.addWidget(self.rng)
        self.e.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); self.e.setMinimumContentsLength(7)   # 100.53.0: ما يدفش أزرار الصف برّا الشاشة
        top.addWidget(QLabel("الموظف")); top.addWidget(self.e, 1)
        self.q = QLineEdit(); self.q.setPlaceholderText(T("بحث بالاسم أو الرقم")); self.q.setClearButtonEnabled(True); self.q.setMinimumWidth(125); self.q.setMaximumWidth(210); debounce(self.q, self._filter, 250, lambda: len(self.cur_rows[1]) <= 300); top.addWidget(self.q)
        top.addWidget(btn("إضافة بصمة يدوية", self.manual, perm="punch.manual"))
        top.addWidget(btn("طباعة", self.print_, perm="export")); top.addWidget(btn("PDF", self.pdf, perm="export")); top.addWidget(btn("Excel", self.xlsx, perm="export"))
        from . import uikit
        self._uk = uikit
        filt = uikit.panel(); filt.body.addLayout(top); self.v.addWidget(filt)
        # بطاقات المؤشرات (تصميم 10.11.0): رقم كبير ملوّن وسطر توضيحي
        g = QHBoxLayout(); g.setSpacing(12); self.c = []
        for t, col in (("نسبة الحضور", "#047857"), ("أيام الغياب", "#BE123C"), ("التأخير", "#B45309"), ("ساعات العمل", "#1D4ED8"), ("العمل الإضافي", "#6D28D9")):
            f = uikit.panel(margins=(16, 10, 16, 10)); a = QLabel(T(t)); a.setStyleSheet("font-size:11.5px;color:#475569;font-weight:700"); f.body.addWidget(a)
            b = QLabel("0"); b.setStyleSheet("font-size:26px;font-weight:900;color:%s" % col); f.body.addWidget(b)
            c = QLabel(""); c.setStyleSheet("font-size:11px;color:#64748B"); f.body.addWidget(c); f.big, f.sub = b, c; g.addWidget(f); self.c.append(f)
        self.v.addLayout(g)
        body = QHBoxLayout(); body.setSpacing(12)
        tp = uikit.panel(margins=(8, 8, 8, 8))
        self.t = make_table(self.SUM_H); self.t.setSelectionMode(QAbstractItemView.ExtendedSelection); self.t.cellDoubleClicked.connect(self._open_emp); tp.body.addWidget(self.t, 1)
        self.t.setShowGrid(False); self.t.verticalHeader().setDefaultSectionSize(36)
        hint = QLabel(T("انقر مرتين على موظف لعرض حضوره بمدى تواريخ تختاره، حدّد عدة صفوف (Ctrl/Shift) لطباعة/تصدير المحدد فقط.")); hint.setObjectName("hint"); tp.body.addWidget(hint)
        body.addWidget(tp, 1)
        side = QVBoxLayout(); side.setSpacing(12)
        self.p_daily = uikit.panel("الحضور يوماً بيوم"); self.daily = DailyBars(); self.p_daily.body.addWidget(self.daily)
        lg = QLabel("<span style='color:#2563EB'>■</span> حاضرون &nbsp; <span style='color:#F59E0B'>■</span> يوم فيه تأخير كثير"); lg.setStyleSheet("font-size:11px;color:#475569"); self.p_daily.body.addWidget(lg)
        self.p_late = uikit.panel("الأكثر تأخيراً هذا الشهر"); self.p_late.title.setStyleSheet("font-size:15px;font-weight:900;color:#B45309")
        self.late_box = QVBoxLayout(); self.late_box.setSpacing(6); self.p_late.body.addLayout(self.late_box); self.p_late.body.addStretch()
        side.addWidget(self.p_daily); side.addWidget(self.p_late, 1)
        sw = QWidget(); sw.setLayout(side); sw.setFixedWidth(340); body.addWidget(sw)
        self.v.addLayout(body, 1)
        self._bar = uikit.BarDelegate(self.t); self._plain = QStyledItemDelegate(self.t)
        self.cur_rows = ([], []); self._fill_emps()

    def _summary_mode(self):
        return self.t.columnCount() in (len(self.SUM_H), len(self.SUM_H) + 1) and self.t.horizontalHeaderItem(0) is not None and self.t.horizontalHeaderItem(0).text() == T("الرقم")

    def _filter(self, *_):
        if not self._summary_mode():
            return
        q = self.q.text().strip().lower()
        rows = self.cur_rows[1]
        hide_rows(self.t, lambda i: bool(q) and i < len(rows) and q not in ("%s %s" % (rows[i][0], rows[i][1])).lower())

    def _open_emp(self, row, _col=0):
        if not self._summary_mode() or not (0 <= row < len(self.cur_rows[1])):
            return
        code = str(self.cur_rows[1][row][0]); emp = next((e for e in self.repo.employees() if str(e["code"]) == code), None)
        if emp:
            a, b = A.month_range(self.m.currentText()); from . import hrplus
            hrplus.EmployeeReportDialog(self, self.repo, emp, a, b, self.lc, self.can).exec(); self.refresh()

    def _out_rows(self):
        h, d = self.cur_rows
        if self._summary_mode():
            sel = sorted({i.row() for i in self.t.selectedIndexes()})
            d = [d[i] for i in sel] if sel else [d[i] for i in range(len(d)) if not self.t.isRowHidden(i)]
        return h, d

    def _fill_emps(self):
        cur = self.e.currentData(); self.e.blockSignals(True); self.e.clear(); self.e.addItem(T("كل الموظفين"), None)
        [self.e.addItem("%s · %s" % (x["code"], x["name"]), x["id"]) for x in self.repo.emp_brief()]; self.e.setCurrentIndex(max(self.e.findData(cur), 0)); self.e.blockSignals(False)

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
            c.big.setText("…")

        def done(res, err):
            self._loading = False
            for w in (self.m, self.e):
                w.setEnabled(True)
            if err:
                for c in self.c:
                    c.big.setText("0")
                return say(self, "تعذّر تحميل التقرير: %s" % err, True)
            self._res = res
            tot = {k: sum(r["s"][k] for r in res) for k in ("present", "absent", "late_days", "hours", "ot", "late_min")}
            sched = sum(1 for x in res for r in x["rows"] if r["kind"] in ("present", "late", "absent", "incomplete"))
            here = sum(1 for x in res for r in x["rows"] if r["kind"] in ("present", "late", "incomplete"))
            pdays = max(1, tot["present"]); n_abs = sum(1 for x in res if x["s"]["absent"])
            vals = (("%.1f%%" % (100.0 * here / sched if sched else 0), T("%d يوم حضور") % tot["present"]), ("%d" % tot["absent"], T("موزعة على %d موظفاً") % n_abs),
                    (T("%d مرة") % tot["late_days"], T("بمجموع %.1f ساعة") % (tot["late_min"] / 60.0)), ("{:,.0f}".format(tot["hours"]), T("متوسط %.1f س يومياً") % (tot["hours"] / pdays)),
                    (T("%g س") % round(tot["ot"]), T("%d موظف") % sum(1 for x in res if x["s"]["ot"])))
            for c, (big, sub) in zip(self.c, vals):
                c.big.setText(big); c.sub.setText(sub)
            ndays = len(res[0]["rows"]) if res else 0; daily = []
            for i in range(ndays):
                rr = [x["rows"][i] for x in res if i < len(x["rows"])]
                pres = sum(1 for r in rr if r["kind"] in ("present", "late", "incomplete", "offwork")); late = sum(1 for r in rr if r["late"])
                daily.append((i + 1, pres, late >= max(2, len(rr) * 0.25)))
            self.daily.set(daily)
            while self.late_box.count():
                w = self.late_box.takeAt(0).widget()
                if w:
                    w.hide(); w.deleteLater()
            for x in sorted((x for x in res if x["s"]["late_min"]), key=lambda x: -x["s"]["late_min"])[:5]:
                f = QFrame(); f.setStyleSheet("QFrame{background:#FFFBEB;border-radius:10px}QLabel{background:transparent}"); h = QHBoxLayout(f); h.setContentsMargins(10, 6, 10, 6)
                a = QLabel(x["emp"]["name"]); a.setStyleSheet("font-weight:800;color:#0B1B3F"); h.addWidget(a); h.addStretch()
                b = QLabel("%d مرات · %d د" % (x["s"]["late_days"], x["s"]["late_min"])); b.setStyleSheet("font-weight:800;color:#B45309"); h.addWidget(b)
                self.late_box.addWidget(f)
            if eid and res:
                from .. import attreport
                det = attreport.build(self.repo, "detail", [eid], *(rg or A.month_range(month)))
                for c in range(self.t.columnCount() + 1):
                    self.t.setItemDelegateForColumn(c, self._plain)
                self.t.setColumnCount(len(det["headers"])); self.t.setHorizontalHeaderLabels([T(x) for x in det["headers"]])
                fill(self.t, det["rows"], [STATUS_COL.get(k) for k in det["kinds"]]); self.cur_rows = (det["headers"], det["rows"])
            else:
                self.t.setColumnCount(len(self.SUM_H)); self.t.setHorizontalHeaderLabels([two_line(T(h)) for h in self.SUM_H])
                data = [(x["emp"]["code"], x["emp"]["name"], x["s"]["present"], x["s"]["absent"], x["s"]["late_days"], x["s"]["late_min"], x["s"]["hours"], x["s"]["ot"], x["s"]["leave_days"] + x["s"]["unpaid_days"], x["s"]["incomplete"]) for x in res]
                fill(self.t, data); self.cur_rows = (self.SUM_H, data); self._filter()
                # عمود «الالتزام» كشريط (للعرض فقط؛ الطباعة والتصدير بنفس الأعمدة السابقة)
                n = len(self.SUM_H); self.t.setColumnCount(n + 1); self.t.setHorizontalHeaderItem(n, QTableWidgetItem(T("الالتزام")))
                for i, x in enumerate(res):
                    pr, ab, ld = x["s"]["present"], x["s"]["absent"], x["s"]["late_days"]
                    v = max(0, round((100.0 * pr / (pr + ab) if pr + ab else 100.0) - (25.0 * ld / pr if pr else 0)))
                    self.t.setItem(i, n, QTableWidgetItem(str(v)))
                self.t.setItemDelegateForColumn(n, self._bar)
                hh = self.t.horizontalHeader(); hh.setSectionResizeMode(n, QHeaderView.Fixed); self.t.setColumnWidth(n, 150)
                hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
            if getattr(self, "_pending_refresh", False):
                self._pending_refresh = False; self.refresh()
        rg = self.rng.get()
        run_bg(self, lambda: A.month_all(self.repo, month, eid, d_from=rg[0] if rg else None, d_to=rg[1] if rg else None), done)

    def _report_title(self):
        return "تقرير الحضور %s%s" % (self.m.currentText(), self.rng.label())

    def _sum_items(self):
        """نتائج الموظفين الظاهرين/المحددين بوضع الملخص (للتقرير الشهري المصوّر)."""
        res = getattr(self, "_res", None) or []
        if not self._summary_mode() or not res:
            return None
        sel = sorted({i.row() for i in self.t.selectedIndexes()})
        idx = sel if len(sel) >= 2 else [i for i in range(len(res)) if not self.t.isRowHidden(i)]
        return [res[i] for i in idx if i < len(res)]

    def print_(self):
        items = self._sum_items()
        if items:
            if not self.need("export"):
                return
            from PySide6.QtPrintSupport import QPrintDialog, QPrinter
            doc = QTextDocument(); doc.setHtml(attendance_month_html(self.m.currentText(), items, self._report_title()))
            pr = QPrinter(QPrinter.HighResolution); pick_printer(pr); pr.setPageOrientation(QPageLayout.Landscape)
            if QPrintDialog(pr, self).exec() == QPrintDialog.Accepted:
                pdf.print_doc(doc, pr)
            return
        h, d = self._out_rows(); print_table(self, self._report_title(), h, d)

    def pdf(self):
        items = self._sum_items()
        if items:
            if not self.need("export"):
                return
            path, _ = QFileDialog.getSaveFileName(self, "تقرير الحضور", "attendance_%s.pdf" % self.m.currentText(), "PDF (*.pdf)")
            if path:
                from . import pdf
                pdf.write(path, attendance_month_html(self.m.currentText(), items, self._report_title()), True)
                self.log("تصدير تقرير الحضور %s" % self.m.currentText()); say(self, "تم الحفظ:\n" + path)
            return
        h, d = self._out_rows(); export_pdf(self, self._report_title(), h, d, "attendance_%s" % self.m.currentText())

    def xlsx(self):
        h, d = self._out_rows(); export_xlsx(self, self._report_title(), h, d, "attendance_%s" % self.m.currentText())


class BankFileDialog(QDialog):
    def __init__(self, parent, repo, res, month):
        from .. import bankfile
        super().__init__(parent); self.repo, self.res, self.month, self.bf = repo, res, month, bankfile
        self.setWindowTitle(T("ملف تحويل الرواتب للبنك")); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(560)
        v = QVBoxLayout(self); v.addWidget(dialog_header("ملف تحويل الرواتب للبنك", "money", "#059669", "#047857", "شهر %s، جاهز للرفع على نظام البنك" % month))
        f = rtl_form(QFormLayout())
        self.fmt = QComboBox(); self.fmt.addItem("Excel (.xlsx)", "xlsx"); self.fmt.addItem("CSV (UTF-8)", "csv")
        self.cur = QComboBox(); self.cur.addItems(bankfile.CURRENCIES); self.cur.setCurrentText(repo.setting("bank_currency", "ILS") or "ILS")
        self.acc = QLineEdit(repo.setting("bank_from_account", "")); self.acc.setPlaceholderText("رقم حساب الشركة المحوِّل"); self.acc.setLayoutDirection(Qt.LeftToRight)
        self.vd = QDateEdit(QDate.currentDate()); self.vd.setCalendarPopup(True); self.vd.setDisplayFormat("yyyy-MM-dd")
        self.ref = QLineEdit(repo.setting("bank_ref", "") or "راتب شهر {month}"); self.ref.setToolTip("يمكن استخدام {month} و {name} و {code}")
        self.only = QCheckBox("الموظفون الذين طريقة صرفهم «تحويل بنكي» فقط"); self.only.setChecked(True)
        for lab, w in (("صيغة الملف", self.fmt), ("العملة", self.cur), ("الحساب المحوِّل", self.acc), ("تاريخ القيمة", self.vd), ("البيان", self.ref)):
            f.addRow(lab, w)
        f.addRow(self.only); v.addLayout(f)
        self.info = QLabel(""); self.info.setWordWrap(True); self.info.setObjectName("hint"); v.addWidget(self.info)
        self.only.toggled.connect(self._preview); self.cur.currentTextChanged.connect(self._preview); self._preview()
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.button(QDialogButtonBox.Save).setText(T("حفظ ملف البنك")); bb.button(QDialogButtonBox.Save).setObjectName("primary")
        bb.accepted.connect(self.save); bb.rejected.connect(self.reject); v.addWidget(bb)

    def _rows(self):
        return self.bf.rows_from_payroll(self.res, self.month, self.cur.currentText(), self.only.isChecked(), self.ref.text() or "راتب شهر {month}")

    def _preview(self, *_):
        rows, skipped = self._rows()
        t = "<b>%d موظف</b>، الإجمالي <b>%s %s</b>" % (len(rows), "{:,.2f}".format(self.bf.total(rows)), self.cur.currentText())
        if skipped:
            t += "<br>مستبعد (%d): " % len(skipped) + "، ".join("%s (%s)" % (n, why) for n, why in skipped[:12]) + (" …" if len(skipped) > 12 else "")
        self.info.setText(t)

    def save(self):
        rows, _ = self._rows()
        if not rows:
            return say(self, "لا يوجد موظفون بحسابات بنكية وصافي موجب.", True)
        kind = self.fmt.currentData()
        path, _x = QFileDialog.getSaveFileName(self, T("حفظ ملف البنك"), "bank_salaries_%s.%s" % (self.month, kind), "*.%s" % kind)
        if not path:
            return
        r = self.repo
        r.set_setting("bank_currency", self.cur.currentText()); r.set_setting("bank_from_account", self.acc.text().strip()); r.set_setting("bank_ref", self.ref.text())
        try:
            if kind == "csv":
                self.bf.write_csv(path, rows)
            else:
                self.bf.write_xlsx(path, rows, self.month, r.setting("company", "") or r.setting("company_name", ""), self.acc.text().strip(), self.vd.date().toPython())
        except Exception as e:
            return say(self, "تعذّر الحفظ: %s" % e, True)
        try:
            r.audit("payroll", "إنشاء ملف تحويل البنك لشهر %s (%d موظف، %.2f)" % (self.month, len(rows), self.bf.total(rows)))
        except Exception:
            pass
        say(self, "حُفظ ملف البنك: %d موظف بإجمالي %.2f" % (len(rows), self.bf.total(rows)), False, "ملف البنك"); self.accept()


class GroupHeader(QHeaderView):
    """100.33.0: رأس جدول بطابقين — فوق اسم المجموعة بلونها (الحضور/المستحقات/الخصومات/الصافي) وتحت اسم العمود."""
    def __init__(self, table, groups):
        super().__init__(Qt.Horizontal, table); self.groups = groups
        self.setSectionsClickable(True); self.setHighlightSections(False); self.setDefaultAlignment(Qt.AlignCenter)
        self.setMinimumHeight(68)

    def sizeHint(self):
        s = super().sizeHint(); s.setHeight(max(68, s.height() + 30)); return s

    def _grp(self, idx):
        return next((x for x in self.groups if x[1] <= idx < x[2]), None)

    def paintSection(self, p, rect, idx):
        from PySide6.QtCore import QRect
        g = self._grp(idx); net = bool(g and g[1] == 16)
        top = QRect(rect.left(), rect.top(), rect.width(), 30); low = QRect(rect.left(), rect.top() + 30, rect.width(), rect.height() - 30)
        p.save()
        p.fillRect(top, QColor(g[3]) if g and g[3] else QColor("#F1F4FA"))
        p.fillRect(low, QColor("#8A6A1E") if net else QColor("#F1F4FA"))
        p.setPen(QColor("#E3E8F2")); p.drawLine(low.topLeft(), low.topRight())
        f = p.font(); f.setBold(True); p.setPen(QColor("#FFFFFF") if net else QColor("#1E3A8A"))
        txt = self.model().headerData(idx, Qt.Horizontal) if self.model() else ""
        # كلمة وحدة أعرض من العمود («Allowances»): يصغر الخط لحد 9 بدل ما تنقص الكلمة من طرفيها
        from PySide6.QtGui import QFontMetrics
        words = str(txt or "").split() or [""]
        if f.pointSizeF() <= 0:
            f.setPointSizeF(max(8.0, f.pixelSize() * .75))
        while f.pointSizeF() > 7 and max(QFontMetrics(f).horizontalAdvance(w) for w in words) > low.width() - 8:
            f.setPointSizeF(f.pointSizeF() - .5)
        p.setFont(f)
        p.drawText(low.adjusted(4, 0, -4, 0), Qt.AlignCenter | Qt.TextWordWrap, str(txt or ""))
        p.restore()

    def paintEvent(self, e):
        super().paintEvent(e)
        from PySide6.QtCore import QRect
        p = QPainter(self.viewport()); f = p.font(); f.setBold(True); p.setFont(f); p.setPen(QColor("#FFFFFF"))
        for name, a, b, col in self.groups:
            if not col or not name:
                continue
            xs = [self.sectionViewportPosition(k) for k in range(a, b) if not self.isSectionHidden(k)]
            if not xs:
                continue
            x0 = min(xs); x1 = max(self.sectionViewportPosition(k) + self.sectionSize(k) for k in range(a, b) if not self.isSectionHidden(k))
            span = QRect(x0, 0, x1 - x0, 30)
            p.fillRect(span.adjusted(0, 0, 0, 0), QColor(col)); p.drawText(span, Qt.AlignCenter, T(name))
        p.end()


class PayrollPage(Page):
    _own_sel = True
    # 100.33.0: الأعمدة مرتّبة مجموعات (التصميم ٩): الموظف · الحضور · المستحقات · الخصومات · الصافي
    SHOW = {"غياب+بدون راتب": "أيام بلا أجر", "إضافي آلي (س)": "ساعات الإضافي", "أجر الإضافي": "أجر الإضافي", "قسط السلفة": "السلفة"}   # عنوان العرض فقط؛ HEAD ثابت للتخطيطات المحفوظة
    HEAD = ["الرقم", "الموظف", "النوع", "الساعات", "غياب+بدون راتب", "إضافي آلي (س)", "الأساسي", "أجر الإضافي", "إضافي يدوي", "بدلات", "مكافآت",
            "خصم الغياب", "خصومات", "قسط السلفة", "تأمين", "ضريبة", "الصافي"]
    GROUPS = (("", 0, 3, None), ("الحضور", 3, 6, "#1E3A8A"), ("المستحقات", 6, 11, "#047857"), ("الخصومات", 11, 16, "#B91C1C"), ("الصافي", 16, 17, "#8A6A1E"))
    _eb_split = True

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "كشف الرواتب", "بالساعة: الساعات × الأجر | شهري: الأساسي − خصم الغياب، يضاف الإضافي (بسعره الخاص إن وُجد) والبدلات والمكافآت، ويُخصم الخصومات والسلفة والتأمين والضريبة")
        self.c_n = hero_stat(self, "موظفين"); self.c_gross = hero_stat(self, "المستحقات"); self.c_ded = hero_stat(self, "الخصومات"); self.c_net = hero_stat(self, "إجمالي الصافي")
        from .app import FlowLayout                      # 100.35.4: الأزرار بتلتف لسطر تاني بدل ما الصفحة تطلع أعرض من الشاشة
        top_w = QWidget(); top = FlowLayout(top_w, hspacing=8, vspacing=6)
        self.m = QComboBox(); self.m.addItems(month_choices()); self.m.currentIndexChanged.connect(self.refresh)
        top.addWidget(QLabel(T("الشهر"))); top.addWidget(self.m)
        from . import hrplus
        self.rng = hrplus.RangeBar(self.m); self.rng.changed.connect(self.refresh); top.addWidget(self.rng)
        for text, fn, ic in (("طباعة", self.print_, "print"), ("PDF", self.pdf, "download"), ("Excel", self.xlsx, "list")):
            top.addWidget(icon_btn(text, fn, ic, "", "", perm="export", primary=True))
        self.v.addWidget(top_w)
        self.total = QLabel(""); self.total.setWordWrap(True); self.v.addWidget(self.total)
        flt = QHBoxLayout(); self.q = QLineEdit(); self.q.setPlaceholderText(T("ابحث بالاسم أو رقم الموظف…")); self.q.setClearButtonEnabled(True); debounce(self.q, self._filter, 250, lambda: len(getattr(self, "data", [])) <= 300); flt.addWidget(self.q, 1)
        self.dep = QComboBox(); self.dep.addItem(T("كل الأقسام (مجموعة)"), None); [self.dep.addItem(d["name_ar"], d["id"]) for d in repo.departments()]; self.dep.currentIndexChanged.connect(self._filter); flt.addWidget(self.dep)
        for text, fn in (("تحديد الظاهر", lambda: self._mark(True)), ("إلغاء التحديد", lambda: self._mark(False))):
            b_ = QPushButton(T(text)); b_.setObjectName("seg"); b_.clicked.connect(lambda _=False, f=fn: f()); flt.addWidget(b_)
        self.sel_lbl = QLabel(""); self.sel_lbl.setObjectName("hint"); flt.addWidget(self.sel_lbl); self.v.addLayout(flt)
        acts_w = QWidget(); acts = FlowLayout(acts_w, hspacing=8, vspacing=6)
        for text, fn, ic, perm in (("تفاصيل الراتب", self.details, "money", None), ("قسيمة شهرية", self.slip, "wallet", "export"), ("قسيمة أسبوعية", self.weekly, "cal", "export"),
                                   ("قسيمة سنوية", self.annual, "chart", "export"), ("مقارنة شهرية", self.compare, "chart", None), ("واتساب", self.whatsapp, "telegram", "export")):
            acts.addWidget(icon_btn(text, fn, ic, "", "", perm=perm))
        acts.addWidget(icon_btn("كل القسائم (PDF واحد)", self.slips_all, "print", "", "", perm="export"))
        acts.addWidget(icon_btn("تحقق من قسيمة", self.verify, "check", "", ""))
        acts.addWidget(icon_btn("تقرير الموظف الكامل", self.emp_report, "emp", "", ""))
        acts.addWidget(icon_btn("ملف تحويل البنك", self.bank_file, "money", "#059669", "#047857", perm="payroll_approve"))
        self.v.addWidget(acts_w)
        self.t = make_table(self.HEAD, False); self.t.horizontalHeader().setStretchLastSection(False); self.t.setMinimumHeight(260)
        self.t.setHorizontalHeader(GroupHeader(self.t, self.GROUPS)); self.t.setHorizontalHeaderLabels([T(self.SHOW.get(h, h)) for h in self.HEAD])
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.t.verticalHeader().setDefaultSectionSize(40)
        self.v.addWidget(self.t, 1)
        self.foot = QLabel(); self.foot.setProperty("royal_fixed", True); self.foot.setWordWrap(True)
        self.foot.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0B1430,stop:1 #1A2A66);color:#FFFFFF;border-radius:12px;padding:10px 16px;font-weight:900;font-size:14px")
        self.v.addWidget(self.foot)
        self.t.setSelectionMode(QAbstractItemView.ExtendedSelection); self.t.cellClicked.connect(self._clicked); self.t.itemSelectionChanged.connect(self._sel_count)
        hint_ = QLabel(T("انقر اسم الموظف لفتح تقريره الكامل (حضور، غياب، راتب، خصومات): حدّد عدة صفوف بـ Ctrl/Shift أو ابحث/اختر قسماً ثم اطبع المحدد.")); hint_.setWordWrap(True)
        self.v.addWidget(hint_)
        self.data = []; self.res = []; self.loading = Loading(self)        # 100.11.1: لافتة القسم ظاهرة (التصميم المتفق عليه: لافتة بكل قسم)

    def _fit_name(self):
        """عمود اسم الموظف بعرض أطول كلمة بالأسماء، عشان «Mohammed» ما تنقص لـ«Moham…»؛ باقي الأعمدة بتتوزع."""
        from PySide6.QtGui import QFontMetrics
        hh = self.t.horizontalHeader(); col = 1; fm = QFontMetrics(self.t.font())
        words = [w for r in range(self.t.rowCount()) for w in ((self.t.item(r, col).text() if self.t.item(r, col) else "").split())]
        need = max([fm.horizontalAdvance(w) for w in words] + [60]) + 26
        if need > hh.sectionSize(col):
            hh.setSectionResizeMode(col, QHeaderView.Fixed); hh.resizeSection(col, min(need, 220))

    def refresh(self):
        """حساب رواتب كل الموظفين (شهر كامل × كل الموظفين) عملية ثقيلة حسابياً — كانت تُنفَّذ مباشرة على
        خيط الواجهة في كل مرة تُفتح هذه الصفحة أو يتغيّر الشهر، فتُجمِّد النافذة (علامة "لا يستجيب" +
        شاشة سوداء) مع عدد موظفين كبير، تماماً كمشكلة التعليق عند الإغلاق اللي صُلحت سابقاً. الحل نفسه:
        تنفيذها بخيط خلفية ومنع تكرار الطلب أثناء التحميل."""
        if getattr(self, "_loading", False):
            return
        self._loading = True
        self.m.setEnabled(False); self.total.setText(T("جارٍ حساب الرواتب…")); self.loading.start("جارٍ تحميل بيانات الرواتب…")
        month = self.m.currentText()

        def done(res, err):
            self._loading = False; self.m.setEnabled(True); self.loading.stop()
            if err:
                self.total.setText(""); return say(self, "تعذّر حساب الرواتب: %s" % err, True)
            self.res = res
            self.data = [(x["emp"]["code"], x["emp"]["name"], "بالساعة" if x["emp"]["salary_type"] == "hourly" else "شهري", x["s"]["hours"], x["s"]["absent"] + x["s"]["unpaid_days"], x["s"]["ot"],
                          x["pay"]["gross"], x["pay"]["ot_pay"], x["pay"]["ot_manual"], x["pay"]["allow"], x["pay"]["bonus"],
                          x["pay"]["deduct"], round(x["pay"]["other_deduct"] + x["pay"].get("late_ded", 0), 2), x["pay"]["loan"], x["pay"]["ins"], x["pay"]["tax"], x["pay"]["net"]) for x in self.res]
            money = lambda v: "{:,.2f}".format(float(v or 0)) if isinstance(v, (int, float)) else v
            hrs = lambda v: ("{:,.2f}".format(float(v)).rstrip("0").rstrip(".") or "0") if isinstance(v, (int, float)) else v
            view = [r[:3] + tuple(hrs(v) for v in r[3:6]) + tuple(money(v) for v in r[6:]) for r in self.data]
            fill(self.t, view); self._paint_cols(); self._apply_fields(); self._fit_name()
            lock = ""
            try:
                st = self.repo.payroll_state(month)["status"] if hasattr(self.repo, "payroll_state") else "open"
                lock = {"closed": T("الشهر مقفل") + " · ", "paid": T("مدفوع") + " · ", "approved": T("معتمد") + " · "}.get(st, "")
            except Exception:
                pass
            tot = ("{:,.2f}".format(sum(r[-1] for r in self.data))) if self._sum_ok(16, 17) else fieldperms.MASKED
            self.total.setText("<b>%s%s %s</b>" % (lock, T("إجمالي الصافي:"), tot)); self._filter()
        rg = self.rng.get()
        run_bg(self, lambda: A.month_all(self.repo, month, d_from=rg[0] if rg else None, d_to=rg[1] if rg else None), done)

    def bank_file(self):
        """ملف تحويل الرواتب للبنك (100.10.1): Excel أو CSV بأعمدة البنوك القياسية من نتائج الكشف الحالي."""
        if not self.need("payroll_approve") or not self._doc_ok(("bank", "net_pay")):
            return
        if not self.res:
            return say(self, "احسب كشف الرواتب أولاً.", True)
        BankFileDialog(self, self.repo, self.res, self.m.currentText()).exec()

    def _filter(self, *_):
        q, dep = self.q.text().strip().lower(), self.dep.currentData()
        def rule(i):
            r = self.data[i]; e = self.res[i]["emp"] if i < len(self.res) else {}
            return (q and q not in ("%s %s" % (r[0], r[1])).lower()) or (dep and e.get("dept_id") != dep)
        hide_rows(self.t, lambda i: i < len(self.data) and rule(i))
        self._sel_count()

    def _mark(self, on):
        self.t.clearSelection()
        if on:
            for i in range(self.t.rowCount()):
                if not self.t.isRowHidden(i):
                    self.t.selectRow(i)

    def _sel_count(self):
        n = len({i.row() for i in self.t.selectedIndexes()}); self.sel_lbl.setText(T("محدد: %d") % n if n else "")
        self._totals()

    def _paint_cols(self):
        """ألوان المجموعات: المستحقات أخضر، الخصومات أحمر، والصافي ذهبي عريض."""
        f = QFont(); f.setBold(True)
        for r in range(self.t.rowCount()):
            for c in range(self.t.columnCount()):
                it = self.t.item(r, c)
                if it is None:
                    continue
                if 7 <= c <= 10 and str(it.text()).strip() not in ("", "0", "0.0", "0.00", "-0.00"):
                    it.setForeground(QColor("#047857"))
                elif 11 <= c <= 15 and str(it.text()).strip() not in ("", "0", "0.0", "0.00", "-0.00"):
                    it.setForeground(QColor("#B91C1C"))
                elif c == 16:
                    it.setForeground(QColor("#8A6A1E")); it.setBackground(QColor("#FFFBEB")); it.setFont(f)
                elif c == 1:
                    it.setFont(f)

    def _apply_fields(self):
        """100.41.0: عمود الحقل المخفي بيختفي، والمقنّع خلاياه ••••؛ والمجاميع اللي فيها حقل مش ظاهر بتطلع ••••."""
        lv = fieldperms.for_page(self)
        self._fcols = {}
        for j, h in enumerate(self.HEAD):
            f = fieldperms.header_field(h)
            lvl = fieldperms.level(lv, f) if f else fieldperms.EDIT
            self._fcols[j] = lvl
            self.t.setColumnHidden(j, lvl == fieldperms.HIDDEN)
            if lvl == fieldperms.MASK:
                for r in range(self.t.rowCount()):
                    it = self.t.item(r, j)
                    if it is not None and str(it.text()).strip() not in ("", "0", "0.0", "0.00", "-0.00"):
                        it.setText(fieldperms.MASKED)
        self._totals()

    def _sum_ok(self, a, b):
        return all(self._fcols.get(j, fieldperms.EDIT) >= fieldperms.VIEW for j in range(a, b)) if getattr(self, "_fcols", None) else True

    def _totals(self):
        """الأرقام فوق والسطر الكحلي تحت — للظاهر (أو المحدد)."""
        if not hasattr(self, "foot"):
            return
        sel = sorted({i.row() for i in self.t.selectedIndexes()})
        idx = sel if len(sel) >= 2 else [i for i in range(len(self.data)) if not self.t.isRowHidden(i)]
        rows = [self.data[i] for i in idx if i < len(self.data)]
        sm = lambda a, b: sum(float(r[k] or 0) for r in rows for k in range(a, b))
        fmt = lambda a, b: "{:,.2f}".format(sm(a, b)) if self._sum_ok(a, b) else fieldperms.MASKED     # 100.41.0
        earn, ded, net = fmt(6, 11), fmt(11, 16), fmt(16, 17)
        self.c_n.big.setText(str(len(rows))); self.c_gross.big.setText(earn); self.c_ded.big.setText(ded)
        self.c_net.big.setText(net)
        self.foot.setText("%s %d · %s %s · %s %s · %s %s · %s %s" % (
            T("المجموع لـ"), len(rows), T("الساعات"), "{:,.1f}".format(sm(3, 4)), T("المستحقات"), earn,
            T("الخصومات"), ded, T("الصافي"), net))

    def _clicked(self, row, col):
        from PySide6.QtWidgets import QApplication
        if col == 1 and not QApplication.keyboardModifiers() and 0 <= row < len(self.res):
            self.emp_report(row)

    def emp_report(self, row=None):
        i = row if isinstance(row, int) else self.t.currentRow()
        if not (0 <= i < len(self.res)):
            return say(self, "اختر موظفاً من الجدول أولاً")
        from . import hrplus
        a, b = A.month_range(self.m.currentText())
        hrplus.EmployeeReportDialog(self, self.repo, self.res[i]["emp"], a, b, self.lc, self.can).exec(); self.refresh()

    def _rows_with_total(self):
        sel = sorted({i.row() for i in self.t.selectedIndexes()})
        # 100.51.1: نفس قاعدة _totals/_items — صف واحد مضغوط ما بيحصر التصدير فيه (كان Excel يطلع موظف واحد بس)
        rows = [self.data[i] for i in sel if i < len(self.data)] if len(sel) >= 2 else [self.data[i] for i in range(len(self.data)) if not self.t.isRowHidden(i)]
        return rows + [("", "الإجمالي") + ("",) * 14 + (round(sum(r[-1] for r in rows), 2),)] if rows else []

    def _items(self):
        """نتائج الموظفين المحددين (أو الظاهرين بعد البحث/القسم) لكشف الرواتب والقسائم الجماعية."""
        sel = sorted({i.row() for i in self.t.selectedIndexes()})
        idx = sel if len(sel) >= 2 else [i for i in range(len(self.res)) if not self.t.isRowHidden(i)]
        return [self.res[i] for i in idx if i < len(self.res)]

    def print_(self):
        if not self.need("export"):
            return
        items = self._items()
        if not items:
            return say(self, "لا توجد بيانات للطباعة.", True)
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        doc = QTextDocument(); doc.setHtml(payroll_html(self.m.currentText(), items, None, fieldperms.for_page(self)))
        pr = QPrinter(QPrinter.HighResolution); pick_printer(pr); pr.setPageOrientation(QPageLayout.Landscape)
        if QPrintDialog(pr, self).exec() == QPrintDialog.Accepted:
            pdf.print_doc(doc, pr); self.log("طباعة كشف رواتب %s" % self.m.currentText())

    def pdf(self):
        if not self.need("export"):
            return
        items = self._items()
        if not items:
            return say(self, "لا توجد بيانات للتصدير.", True)
        path, _ = QFileDialog.getSaveFileName(self, "كشف الرواتب", "payroll_%s.pdf" % self.m.currentText(), "PDF (*.pdf)")
        if path:
            save_payroll(path, self.m.currentText(), items, fieldperms.for_page(self)); self.log("تصدير كشف رواتب %s" % self.m.currentText()); say(self, "تم الحفظ:\n" + path)

    def slips_all(self):
        """100.12.0: قسائم كل الموظفين الظاهرين/المحددين بملف PDF واحد (قسيمة لكل صفحة) — طباعة جماعية بكبسة."""
        if not self.need("export") or not self._doc_ok():
            return
        items = self._items()
        if not items:
            return say(self, "احسب كشف الرواتب أولاً.", True)
        month = self.m.currentText()
        path, _ = QFileDialog.getSaveFileName(self, "كل القسائم", "payslips_%s.pdf" % month, "PDF (*.pdf)")
        if not path:
            return
        company = self._company()
        from . import pdf
        html = slips_bulk_html(month, items, company, self.repo)
        pdf.write(path, html)
        self.log("قسائم جماعية %s (%d موظف)" % (month, len(items))); say(self, "تم حفظ %d قسيمة بملف واحد:\n%s" % (len(items), path))

    def verify(self):
        """التحقق من قسيمة مطبوعة برمز التحقق المكتوب عليها."""
        from PySide6.QtWidgets import QInputDialog
        code, ok = QInputDialog.getText(self, T("تحقق من قسيمة"), T("رمز التحقق المطبوع على القسيمة (مثل AX-1A2B-3C4D):"))
        if not ok or not code.strip():
            return
        r = verify_slip(self.repo, code)
        if not r:
            return say(self, "هذا الرمز غير مسجّل: القسيمة غير صادرة من هذا البرنامج أو معدّلة.", True, "تحقق من قسيمة")
        say(self, "قسيمة أصلية\nالموظف رقم: %s\nالشهر: %s\nالصافي: %s\nتاريخ الإصدار: %s" % (r[0], r[1], "{:,.2f}".format(float(r[2])), r[3]), False, "تحقق من قسيمة")

    def xlsx(self):
        if export_xlsx(self, "كشف الرواتب %s" % self.m.currentText(), self.HEAD, self._rows_with_total(), "payroll_%s" % self.m.currentText()):
            self.log("تصدير كشف رواتب %s" % self.m.currentText())

    def _doc_ok(self, fields=None):
        """100.41.0: القسيمة/التفاصيل مستند كامل — لو فيه بند مخفي أو مقنّع عن هالمستخدم ما بينطلع أصلاً."""
        return doc_ok(self, fieldperms.MONEY if fields is None else fields)

    def details(self):
        """تفاصيل الراتب الشهري لموظف واحد: جدول حركات مرقّم (استحقاق/استقطاع) + إجمالي، بنفس شكل
        "تفاصيل الراتب الشهري" بالبرنامج القديم المرجعي (كود حركة لكل بند + عمودي استحقاق/استقطاع)."""
        i = self.t.currentRow()
        if not (0 <= i < len(self.res)):
            return say(self, "اختر موظفاً من الجدول أولاً")
        if not self._doc_ok():
            return
        x = self.res[i]
        d = QDialog(self); d.setWindowTitle(T("تفاصيل الراتب الشهري")); fit_window(d, 560, 460, margin=24, min_w=0, min_h=0); v = QVBoxLayout(d)
        e, s = x["emp"], x["s"]
        v.addWidget(dialog_header(T("تفاصيل الراتب الشهري"), "money", "#2563EB", "#2563EB", "%s (%s) · %s" % (e["name"], e["code"], self.m.currentText())))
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

    def _company(self):
        """اسم الشركة للقسائم: اسم العميل في الترخيص (المفتاح «customer» — كان يُقرأ «name» الغائب فيظهر فارغاً)،
        وإلا اسم الشركة من الإعدادات."""
        info = getattr(self.lc, "info", None) or {}
        name = str(info.get("customer") or "").strip()
        if not name:
            try:
                name = self.repo.setting("company_name", "") or ""
            except Exception:
                name = ""
        return name

    def slip(self):
        i = self.t.currentRow()
        if not (0 <= i < len(self.res)):
            return say(self, "اختر موظفاً من الجدول أولاً")
        if not self.need("export") or not self._doc_ok():
            return
        x = self.res[i]; path, _ = QFileDialog.getSaveFileName(self, "قسيمة الراتب", "payslip_%s_%s.pdf" % (x["emp"]["code"], self.m.currentText()), "PDF (*.pdf)")
        if path:
            save_slip(path, self.m.currentText(), x, self._company()); self.log("قسيمة راتب %s" % x["emp"]["code"]); say(self, "تم الحفظ:\n" + path)

    def weekly(self):
        i = self.t.currentRow()
        if not (0 <= i < len(self.res)):
            return say(self, "اختر موظفاً من الجدول أولاً")
        if not self.need("export") or not self._doc_ok():
            return
        from . import more
        company = self._company()
        more.week_dialog(self, self.repo, self.res[i]["emp"], company, self.log).exec()

    def annual(self):
        """قسيمة سنوية (10.10.0): مجموع رواتب الموظف المختار لكل شهور السنة حتى الشهر الحالي، شهراً بشهر."""
        i = self.t.currentRow()
        if not (0 <= i < len(self.res)):
            return say(self, "اختر موظفاً من الجدول أولاً")
        if not self.need("export") or not self._doc_ok():
            return
        e = self.res[i]["emp"]; year = self.m.currentText()[:4]
        try:                                             # 100.41.0: سنة مالية تبدأ بشهر غير كانون الثاني
            from .. import finrules
            year = str(finrules.fiscal_year(self.repo, date(int(year), int(self.m.currentText()[5:7]), 1))[0].year)
        except Exception:
            pass
        path, _ = QFileDialog.getSaveFileName(self, "قسيمة سنوية", "payslip_%s_%s.pdf" % (e["code"], year), "PDF (*.pdf)")
        if not path:
            return
        company = self._company()

        def work():
            from . import pdf
            pdf.write(path, annual_slip_html(self.repo, year, e, company)); return path
        run_bg(self, work, lambda r, err: say(self, ("تعذّر الحفظ: %s" % err) if err else "تم الحفظ:\n" + path, bool(err)))
        self.log("قسيمة سنوية %s %s" % (e["code"], year))

    def whatsapp(self):
        """ينسخ القسيمة ويفتح محادثة الموظف؛ المستخدم يلصق ويرسل بنفسه (الراتب لا يوضع في الرابط)."""
        i = self.t.currentRow()
        if not (0 <= i < len(self.res)):
            return say(self, "اختر موظفاً من الجدول أولاً")
        if not self.need("export") or not self._doc_ok(fieldperms.MONEY + ("phone",)):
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
        if not self._doc_ok(("net_pay",)):
            return
        emp = self.res[i]["emp"]
        months = month_choices(6)[::-1]
        self.loading.start("جارٍ حساب آخر 6 أشهر…")

        def work():
            ctx = {}
            out = [A.month_all(self.repo, mo, emp_id=emp["id"], ctx=ctx) for mo in months]
            return [x[0]["pay"]["net"] if x else 0.0 for x in out]

        def done(vals, err):
            self.loading.stop()
            if err:
                return say(self, "تعذّر حساب المقارنة: %s" % err, True)
            self._show_compare(emp, months, vals)
        run_bg(self, work, done)

    def _show_compare(self, emp, months, vals):
        d = QDialog(self); d.setWindowTitle(T("مقارنة راتب %s، آخر 6 أشهر" % emp["name"])); fit_window(d, 480, 360, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(d)
        v.addWidget(dialog_header(T("مقارنة الراتب"), "chart", "#2563EB", "#2563EB", "%s، آخر 6 أشهر" % emp["name"]))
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
    return [("الأساسي / أجر الساعات", p["gross"]), ("خصم الغياب والإجازة بدون راتب", -p["deduct"]), ("بدل غلاء معيشة", p.get("cola", 0)), ("البدلات", p["allow"] - p.get("cola", 0)), ("أجر الإضافي الآلي (%g س × %g)" % (s["ot"], p["ot_rate"]), p["ot_pay"]),
            ("إضافي يدوي (%g س)" % p["ot_manual_hours"], p["ot_manual"]), ("المكافآت", p["bonus"]), ("الخصومات", -p["other_deduct"]), ("قسط السلفة", -p["loan"]), ("التأمين", -p["ins"]), ("الضريبة", -p["tax"])] + \
        ([("خصم التأخير (%d د)" % s.get("late_min", 0), -p["late_ded"])] if p.get("late_ded") else []) + \
        ([("تقريب الصافي", p["round_diff"])] if p.get("round_diff") else [])        # 100.41.0: النظام المالي


_DEPT_MEMO = [None, 0.0, None]                     # (repo, وقت القراءة، الأقسام)


def _departments_memo(repo):
    """100.29.2: قائمة الأقسام لثوانٍ — كشف الرواتب/القسائم/التقارير تسأل عن قسم كل موظف بسطر مستقل، فكانت تقرأ جدول
    الأقسام من القاعدة لكل موظف (500 موظف = 500 رحلة للسيرفر في كل تصدير)."""
    import time
    m = _DEPT_MEMO
    if m[0] is not repo or time.monotonic() - m[1] > 5.0:
        m[2] = repo.departments(); m[0] = repo; m[1] = time.monotonic()
    return m[2]


def _dept_name(e):
    try:
        return next((d["name_ar"] for d in _departments_memo(_ACTIVE_REPO) if d["id"] == e.get("dept_id")), "") if _ACTIVE_REPO else ""
    except Exception:
        return ""


def _month_title(month):
    names = ("كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول", "تشرين الأول", "تشرين الثاني", "كانون الأول")
    try:
        y, m = month.split("-")[:2]; return "%s %s" % (names[int(m) - 1], y)
    except (ValueError, IndexError):
        return month


def _next_month(month):
    y, m = map(int, month.split("-")[:2]); return "%04d-%02d" % (y + (m == 12), 1 if m == 12 else m + 1)


def _prev_month(month):
    y, m = map(int, month.split("-")[:2]); return "%04d-%02d" % (y - (m == 1), 12 if m == 1 else m - 1)


def slip_code(repo, emp_code, month, net):
    """100.12.0: رمز تحقق للقسيمة (HMAC بسر خاص بهذه المنشأة) — يُطبع على القسيمة مع QR، ويُسجَّل ليُتحقق منه لاحقاً
    من «كشف الرواتب ← تحقق من قسيمة»، فلا يمكن تزوير مبلغ قسيمة مطبوعة."""
    import hashlib, hmac, json, secrets
    if repo is None:
        return ""
    key = repo.setting("slip_secret", "")
    if not key:
        key = secrets.token_hex(16); repo.set_setting("slip_secret", key)
    msg = "%s|%s|%.2f" % (emp_code, month, float(net))
    h = hmac.new(key.encode(), msg.encode("utf-8"), hashlib.sha256).hexdigest().upper()
    code = "AX-%s-%s" % (h[:4], h[4:8])
    batch = getattr(_SLIP_BATCH, "b", None)
    if batch is not None and batch["repo"] is repo:          # طباعة جماعية: السجل بالذاكرة ويُحفظ مرة واحدة بالنهاية
        reg = batch["reg"]
    else:
        try:
            reg = json.loads(repo.setting("slip_codes", "{}") or "{}")
        except ValueError:
            reg = {}
    if code not in reg:
        reg[code] = [str(emp_code), month, round(float(net), 2), date.today().isoformat()]
        if len(reg) > 6000:
            reg = dict(list(reg.items())[-5000:])
        if batch is not None and batch["repo"] is repo:
            batch["reg"] = reg; batch["dirty"] = True
        else:
            repo.set_setting("slip_codes", json.dumps(reg, ensure_ascii=False))
    return code


import threading as _threading
_SLIP_BATCH = _threading.local()


class _slip_batch:
    """100.29.2: طباعة قسائم كل الموظفين كانت تقرأ وتعيد كتابة سجل رموز التحقق كاملاً (حتى 6000 رمز ≈ 400KB) مع كل قسيمة —
    500 قسيمة = 500 كتابة كبيرة للقاعدة/السيرفر. داخل هذه الكتلة يُقرأ السجل مرة ويُحفظ مرة (نفس المحتوى النهائي)."""
    def __init__(self, repo):
        self.repo = repo

    def __enter__(self):
        import json
        if self.repo is None or getattr(_SLIP_BATCH, "b", None) is not None:
            self.mine = False; return self
        try:
            reg = json.loads(self.repo.setting("slip_codes", "{}") or "{}")
        except ValueError:
            reg = {}
        _SLIP_BATCH.b = {"repo": self.repo, "reg": reg, "dirty": False}; self.mine = True
        return self

    def __exit__(self, *exc):
        import json
        if not self.mine:
            return False
        b = _SLIP_BATCH.b; _SLIP_BATCH.b = None
        if b["dirty"]:
            self.repo.set_setting("slip_codes", json.dumps(b["reg"], ensure_ascii=False))
        return False


def verify_slip(repo, code):
    """يرجع [رقم الموظف، الشهر، الصافي، تاريخ الإصدار] أو None."""
    import json
    try:
        reg = json.loads(repo.setting("slip_codes", "{}") or "{}")
    except ValueError:
        return None
    return reg.get((code or "").strip().upper())


_UNSET = object()


def slip_extra(repo, month, x, prev_net=_UNSET, pre=None):
    """بيانات إضافية للقسيمة: رصيد الإجازات، المتبقي من السلف بعد هذا الشهر، صافي الشهر الماضي، ورمز التحقق.
    pre (100.29.2، للطباعة الجماعية): {"loans": repo.loans(), "used": repo.annual_used_map(السنة)} مقروءة مرة واحدة
    لكل القسائم بدل استعلامين لكل موظف — نفس النتيجة."""
    out = {}
    if repo is None:
        return out
    e = x["emp"]
    try:
        if pre is not None and "used" in pre:
            ent = repo.num_setting("annual_days", 21); used = pre["used"].get(e["id"], 0)
            ent, used, left = ent, used, ent - used
        else:
            ent, used, left = repo.annual_balance(e["id"], int(month[:4]))
        out["leave"] = (ent, used, left)
    except Exception:
        pass
    try:
        out["loan_left"] = repo.loan_remaining(e["id"], _next_month(month), loans=(pre or {}).get("loans"))
    except Exception:
        pass
    if prev_net is _UNSET:
        try:
            r = A.month_all(repo, _prev_month(month), e["id"])
            prev_net = r[0]["pay"]["net"] if r and any(z.get("first") for z in r[0].get("rows", [])) else None
        except Exception:
            prev_net = None
    out["prev_net"] = prev_net
    out["code"] = slip_code(repo, e["code"], month, x["pay"]["net"])
    return out


def _qr_file(text):
    """صورة QR مؤقتة للقسيمة (QTextDocument يقرأ الصور من ملفات)."""
    import tempfile
    try:
        from .more import qr_image
        import hashlib                               # 100.30.0: بصمة ثابتة بين الجلسات (hash() يتغيّر كل تشغيل فلا يُستفاد من الملفات)
        path = os.path.join(tempfile.gettempdir(), "aurex_qr_%s.png" % hashlib.sha1(str(text).encode("utf-8")).hexdigest()[:20])
        if not os.path.exists(path):
            qr_image(text, 220).save(path)
        return path
    except Exception:
        return ""


def slip_html(month, x, company="", extra=None):
    """قسيمة الراتب الشهرية — تصميم 100.12.0 (صفحة واحدة): رأس الشركة بالشعار، بيانات الموظف بشبكة، بطاقات الدوام،
    المستحقات والاستقطاعات جنباً إلى جنب، الصافي مع التفقيط ومقارنة بالشهر الماضي، رصيد الإجازات والسلف،
    رمز تحقق + QR، ثم التوقيعات."""
    from . import pdf
    pdf._refresh()                                   # 100.14.0: أحدث إعدادات «تصميم التقارير» قبل البناء
    e, s, p = x["emp"], x["s"], x["pay"]
    ex = extra if extra is not None else slip_extra(_ACTIVE_REPO, month, x)
    body = pdf.grid([("اسم الموظف", e["name"]), ("رقم الموظف / البصمة", "%s / %s" % (e["code"], e.get("device_uid") or e["code"])),
                     ("القسم / المسمى", " / ".join(v for v in (_dept_name(e), e.get("job_title") or "") if v)),
                     ("تاريخ التعيين", e.get("hire_date") or ""), ("نوع الراتب", "شهري · %d يوم" % s.get("work_days", 0) if e.get("salary_type") == "monthly" else "بالساعة"),
                     ("طريقة الصرف", {"bank": "تحويل بنكي", "cash": "نقداً", "cheque": "شيك", "wallet": "محفظة إلكترونية"}.get(e.get("pay_method") or "bank", "تحويل بنكي"))])
    body += pdf.tiles([("%d/%d" % (s["present"], s.get("work_days", 0)), "أيام الدوام", "blue"), (s["absent"], "غياب", "red"),
                       ("%d د" % s["late_min"], "تأخير (%d مرات)" % s.get("late_days", 0), "amber"), (s["leave_days"], "إجازة", "green"),
                       ("%g س" % s["ot"], "عمل إضافي", "violet")])
    due = [(k, "%.2f" % v) for k, v in _slip_rows(x) if v > 0]
    ded = [(k, "%.2f" % -v) for k, v in _slip_rows(x) if v < 0] or [("لا يوجد", "0.00")]
    tdue = sum(v for _, v in _slip_rows(x) if v > 0); tded = -sum(v for _, v in _slip_rows(x) if v < 0)
    body += pdf.side_by_side(pdf.ledger("المستحقات", due, "إجمالي المستحقات", "%.2f" % tdue, "green", "غلاء"),
                             pdf.ledger("الاستقطاعات", ded, "إجمالي الاستقطاعات", "%.2f" % tded, "red"))
    pn, note = ex.get("prev_net"), ""
    if pn is not None and pdf.TH.get("compare", True):
        diff = p["net"] - pn
        arrow = "▲" if diff > 0.005 else ("▼" if diff < -0.005 else "■")
        col = "#047857" if diff > 0.005 else ("#BE123C" if diff < -0.005 else "#475569")
        note = "<span style='color:%s'><b>%s %s</b> عن الشهر الماضي (%s)</span>" % (col, arrow, "{:,.2f}".format(abs(diff)), "{:,.2f}".format(pn))
    body += pdf.net_box("صافي الراتب المستحق", "{:,.2f}".format(p["net"]), pdf.words(p["net"], pdf.TH.get("cur_name", "شيكل"), pdf.TH.get("cur_sub", "أغورة")), cur=pdf.TH.get("currency", "₪"), note=note)
    info = []
    if ex.get("leave") and pdf.TH.get("infobox", True):
        ent, used, left = ex["leave"]; info.append("رصيد الإجازات السنوية: <b>%g</b> يوم (المستحق %g · المستعمل %g)" % (left, ent, used))
    if ex.get("loan_left") and pdf.TH.get("infobox", True):
        info.append("المتبقي من السلف بعد هذا الشهر: <b>%s</b>" % "{:,.2f}".format(ex["loan_left"]))
    bank = " · ".join(v for v in (("البنك: %s" % pdf.esc(e["bank_name"])) if e.get("bank_name") else "", ("الحساب: •••• %s" % pdf.esc(str(e["bank_account"])[-4:])) if e.get("bank_account") else "") if v)
    if bank:
        info.append(bank)
    code = (ex.get("code") or "") if pdf.TH.get("qr", True) else ""
    qr = _qr_file("AUREX-SLIP|%s|%s|%s|%.2f" % (code, e["code"], month, p["net"])) if code else ""
    if info or code:
        left = ("<td width='22%%' align='center' valign='middle'>%s<br><span style='font-size:7.5pt;color:#475569'>رمز التحقق</span><br>"
                "<b dir='ltr' style='font-size:9pt'>%s</b></td>" % (("<img src='%s' width='72' height='72'>" % QUrl.fromLocalFile(qr).toString()) if qr else "", code)) if code else ""
        body += ("<table width='100%%' border='1' cellspacing='0' cellpadding='6' style='border-color:%s;border-style:solid'><tr>%s"
                 "<td align='right' valign='middle' style='font-size:8.5pt'>%s</td></tr></table>" % (pdf.TH["line"], left, "<br>".join(info) or "&nbsp;"))
    body += pdf.sig_lines(pdf.TH.get("sigs") or ["توقيع الموظف", "المحاسب", "الختم والاعتماد"])
    return pdf.page("قسيمة راتب شهرية", body, _month_title(month), company, pdf.TH.get("slip_note", "هذه القسيمة سرية وخاصة بالموظف"))


def slips_bulk_html(month, xs, company="", repo=None):
    """كل القسائم بملف PDF واحد (قسيمة بكل صفحة) — صافي الشهر الماضي يُحسب مرة واحدة لكل الموظفين."""
    import re
    repo = repo or _ACTIVE_REPO
    prev = {}
    try:
        for r in A.month_all(repo, _prev_month(month)):
            if any(z.get("first") for z in r.get("rows", [])):
                prev[r["emp"]["id"]] = r["pay"]["net"]
    except Exception:
        pass
    parts, head = [], ""
    pre = {}
    if repo is not None:                              # 100.29.2: السلف ورصيد الإجازات تُقرأ مرة لكل القسائم
        try:
            pre["loans"] = repo.loans()
        except Exception:
            pass
        try:
            pre["used"] = repo.annual_used_map(int(month[:4]))
        except Exception:
            pass
    with _slip_batch(repo):
        for i, x in enumerate(xs):
            h = slip_html(month, x, company, slip_extra(repo, month, x, prev.get(x["emp"]["id"]), pre) if repo else {})
            m = re.search(r"<body[^>]*>(.*)</body>", h, re.S)
            if not head:
                head = h[:h.index(">", h.index("<body")) + 1]
            parts.append(("<div style='page-break-before:always'></div>" if i else "") + (m.group(1) if m else h))
    return head + "".join(parts) + "</body></html>"


def _bars(rows, color, unit="", width=270):
    """رسم أعمدة أفقية داخل HTML (يعمل بالطباعة وPDF بلا صور): [(الاسم، القيمة، نص)] — عرض العمود بالبكسل
    (QTextDocument يتجاهل نسب العرض داخل الخلايا)."""
    from . import pdf
    top = max([v for _, v, _ in rows] or [1]) or 1
    out = "<table cellspacing='0' cellpadding='3'>"
    for name, v, txt in rows:
        w = max(18, int(round(width * float(v) / top)))
        out += ("<tr><td width='110' align='right' style='font-size:8pt'><b>%s</b></td><td><table cellspacing='0' cellpadding='2'><tr>"
                "<td width='%d' bgcolor='%s' align='center' style='font-size:7pt;color:#FFFFFF'>%s</td></tr></table></td></tr>"
                % (pdf.esc(name), w, color, pdf.esc(txt or ("%g%s" % (v, unit)))))
    return out + "</table>"


def attendance_month_html(month, items, title=None):
    """تقرير الحضور الشهري لكل الموظفين (100.12.0): بطاقات + رسمان (أكثر 5 تأخيراً، نسبة الحضور لكل قسم) + الجدول."""
    from . import pdf
    from .more import _raw_table
    tot = {k: sum(x["s"][k] for x in items) for k in ("present", "absent", "late_days", "late_min", "hours", "ot")}
    sched = sum(1 for x in items for r in x["rows"] if r["kind"] in ("present", "late", "absent", "incomplete"))
    here = sum(1 for x in items for r in x["rows"] if r["kind"] in ("present", "late", "incomplete"))
    body = pdf.tiles([(len(items), "موظف", "blue"), ("%d%%" % round(100.0 * here / sched) if sched else "—", "نسبة الحضور", "green"),
                      (tot["absent"], "أيام غياب", "red"), ("%d مرة" % tot["late_days"], "تأخير · %.1f ساعة" % (tot["late_min"] / 60.0), "amber"),
                      ("%g س" % round(tot["ot"], 1), "عمل إضافي", "violet"), ("{:,.0f}".format(tot["hours"]), "ساعات العمل", "teal")])
    late = sorted((x for x in items if x["s"]["late_min"]), key=lambda x: -x["s"]["late_min"])[:5]
    deps = {}
    for x in items:
        d = deps.setdefault(_dept_name(x["emp"]) or "بلا قسم", [0, 0])
        d[0] += sum(1 for r in x["rows"] if r["kind"] in ("present", "late", "incomplete"))
        d[1] += sum(1 for r in x["rows"] if r["kind"] in ("present", "late", "absent", "incomplete"))
    dep_rows = [(n, round(100.0 * a / b) if b else 0, "%d%%" % (round(100.0 * a / b) if b else 0)) for n, (a, b) in sorted(deps.items())]
    late_html = _bars([(x["emp"]["name"], x["s"]["late_min"], "%d د · %d مرات" % (x["s"]["late_min"], x["s"]["late_days"])) for x in late], "#D97706") if late else "<p style='color:#047857'>لا يوجد تأخير هذا الشهر ✓</p>"
    box = "<table width='100%%' border='1' cellspacing='0' cellpadding='7' style='border-color:%s;border-style:solid'><tr><td valign='top' width='50%%'><b style='color:%s'>نسبة الحضور حسب القسم</b><br>%s</td><td valign='top' width='50%%'><b style='color:#B45309'>الأكثر تأخيراً</b><br>%s</td></tr></table><br>"
    body += "<br>" + box % (pdf.TH["line"], pdf.TH["band_fg"], _bars(dep_rows, "#047857"), late_html)
    rows = []
    for i, x in enumerate(items, 1):
        s_ = x["s"]; pr, ab = s_["present"], s_["absent"]
        rows.append((str(i), "<b>%s</b>" % pdf.esc(x["emp"]["name"]), _dept_name(x["emp"]), pr, ab and "<b style='color:#BE123C'>%d</b>" % ab or "0",
                     s_["late_days"], s_["late_min"] and "<b style='color:#B45309'>%d</b>" % s_["late_min"] or "0", "%g" % s_["hours"], "%g" % s_["ot"],
                     s_["leave_days"] + s_["unpaid_days"], s_["incomplete"], "%d%%" % (round(100.0 * pr / (pr + ab)) if pr + ab else 100)))
    body += _raw_table(["الرقم", "الموظف", "القسم", "أيام الحضور", "الغياب", "أيام التأخير", "دقائق التأخير", "الساعات", "الإضافي", "إجازات", "بصمات ناقصة", "الالتزام"],
                       [tuple(str(c) for c in r) for r in rows])
    return pdf.page(title or "تقرير الحضور الشهري", body, _month_title(month), "", "الأوقات من أجهزة البصمة والجوال")


def payroll_html(month, items, title=None, lv=None):
    """كشف الرواتب الشهري (100.12.0): الأعمدة اللي كلها أصفار تختفي، خط أصغر بلا تكسير الأرقام، ومجموع لكل قسم.
    100.41.0: lv = درجات الحقول — العمود المخفي بينشال كله (ومجموعه)، والمقنّع بيطلع •••• بلا مجموع."""
    from .. import fieldperms as FP
    from . import pdf
    pdf._refresh()
    from .more import _raw_table
    cols = [("الموظف", lambda x: "<b>%s</b>" % pdf.esc(x["emp"]["name"]), False), ("الرقم", lambda x: x["emp"]["code"], False),
            ("النوع", lambda x: "بالساعة" if x["emp"]["salary_type"] == "hourly" else "شهري", False),
            ("الساعات", lambda x: x["s"]["hours"], True), ("إضافي (س)", lambda x: x["s"]["ot"], True), ("غياب", lambda x: x["s"]["absent"] + x["s"]["unpaid_days"], True),
            ("الأساسي", lambda x: x["pay"]["gross"], True), ("خصم الغياب", lambda x: x["pay"]["deduct"], True), ("أجر الإضافي", lambda x: x["pay"]["ot_pay"], True),
            ("إضافي يدوي", lambda x: x["pay"]["ot_manual"], True), ("بدلات", lambda x: x["pay"]["allow"], True), ("مكافآت", lambda x: x["pay"]["bonus"], True),
            ("خصومات", lambda x: round(x["pay"]["other_deduct"] + x["pay"].get("late_ded", 0), 2), True), ("قسط سلفة", lambda x: x["pay"]["loan"], True), ("تأمين", lambda x: x["pay"]["ins"], True),
            ("ضريبة", lambda x: x["pay"]["tax"], True), ("الصافي", lambda x: x["pay"]["net"], True)]
    try:                                                 # 100.41.0: الأعمدة وترتيبها من إعدادات «التقارير»
        from .. import replayout
        if _ACTIVE_REPO is not None:
            cols = [cols[i] for i in replayout.apply_cols(_ACTIVE_REPO, "payroll", [c[0] for c in cols])]
            if cols[0][0] != "الموظف" and any(c[0] == "الموظف" for c in cols):     # عمود الاسم أول دائماً (عناوين الأقسام والمجاميع فيه)
                cols = [c for c in cols if c[0] == "الموظف"] + [c for c in cols if c[0] != "الموظف"]
    except Exception:
        pass
    keep = [c for c in cols if not c[2] or c[0] in ("الأساسي", "الصافي") or any(abs(float(c[1](x) or 0)) > 0.004 for x in items)]
    fof = lambda c: {"قسط سلفة": "loans", "إضافي (س)": None, "غياب": None, "الساعات": None}.get(c[0], FP.header_field(c[0]))
    keep = [c for c in keep if not fof(c) or FP.visible(lv, fof(c))]
    masked = {c[0] for c in keep if fof(c) and FP.level(lv, fof(c)) == FP.MASK}
    if masked:                                            # المقنّع: نص ثابت •••• (مش رقم) فما بيدخل بالمجاميع
        keep = [(c[0], (lambda x, _f=c[1]: FP.MASKED if _f(x) not in (0, 0.0, None, "") else "0"), False) if c[0] in masked else c for c in keep]
    num = lambda v: "{:,.2f}".format(v) if isinstance(v, float) else str(v)
    groups = {}
    for x in items:
        groups.setdefault(_dept_name(x["emp"]) or "بلا قسم", []).append(x)
    rows, grand = [], [0.0] * len(keep)
    for dn in sorted(groups):
        rows.append(("<b style='color:%s'>%s</b>" % (pdf.TH["band_fg"], pdf.esc(dn)),) + ("",) * (len(keep) - 1))
        sub = [0.0] * len(keep)
        for x in groups[dn]:
            vals = [c[1](x) for c in keep]
            for j, c in enumerate(keep):
                if c[2]:
                    sub[j] += float(vals[j] or 0); grand[j] += float(vals[j] or 0)
            rows.append(tuple(("<b>%s</b>" % num(float(v))) if c[0] == "الصافي" else (num(float(v)) if c[2] and isinstance(v, (int, float)) and c[0] not in ("الساعات", "إضافي (س)", "غياب") else str(v))
                              for c, v in zip(keep, vals)))
        rows.append(("<b>مجموع %s (%d)</b>" % (pdf.esc(dn), len(groups[dn])),) + tuple(("<b>%s</b>" % num(sub[j])) if keep[j][2] else "" for j in range(1, len(keep))))
    show_total = True
    try:
        from .. import replayout
        show_total = _ACTIVE_REPO is None or replayout.layout(_ACTIVE_REPO, "payroll")["total"]
    except Exception:
        pass
    if show_total:
        rows.append(("المجموع",) + tuple(num(grand[j]) if keep[j][2] else "" for j in range(1, len(keep))))
    tiles = [(len(items), "موظف", "blue"), ("{:,.0f}".format(sum(x["pay"]["gross"] for x in items)), "إجمالي الأساسي", "teal", ("base_salary",)),
             ("{:,.0f}".format(sum(x["pay"]["deduct"] + x["pay"]["other_deduct"] + x["pay"]["loan"] + x["pay"]["ins"] + x["pay"]["tax"] for x in items)), "إجمالي الاستقطاعات", "red", ("deductions", "loans")),
             ("{:,.0f}".format(sum(x["pay"]["net"] for x in items)), "إجمالي الصافي", "green", ("net_pay",))]
    tiles = [t[:3] if len(t) < 4 or all(FP.can_view(lv, f) for f in t[3]) else (FP.MASKED,) + t[1:3] for t in tiles
             if len(t) < 4 or all(FP.visible(lv, f) for f in t[3])]
    body = pdf.tiles(tiles)
    body += _raw_table([c[0] for c in keep], rows).replace("font-size:8.5pt", "font-size:7.5pt")
    body += pdf.sig_lines(pdf.TH.get("sigs_payroll") or ["المحاسب", "المدير المالي", "المدير العام"])
    return pdf.page(title or "كشف الرواتب الشهري", body, _month_title(month), "", "كشف سري: للإدارة فقط")


def annual_slip_html(repo, year, emp, company=""):
    """قسيمة راتب سنوية: سطر لكل شهر (من يناير حتى الشهر الحالي) + المجاميع."""
    from . import pdf
    today = date.today()
    try:                                                 # 100.41.0: السنة المالية من «النظام المالي» (افتراضي كانون الثاني)
        from .. import finrules
        m0 = finrules.fiscal_start(repo)
    except Exception:
        m0 = 1
    months = ["%04d-%02d" % (int(year) + (m0 - 1 + k) // 12, (m0 - 1 + k) % 12 + 1) for k in range(12)]
    months = [m for m in months if m <= today.strftime("%Y-%m")]
    rows, tot, empty = [], [0.0] * 6, 0
    hired = str(emp.get("hire_date") or "")[:7]
    for month in months:
        if hired and month < hired:                      # قبل التعيين: لا يُعرض أصلاً
            continue
        res = A.month_all(repo, month, emp["id"])
        if not res:
            continue
        if not any(z.get("first") for z in res[0].get("rows", [])) and not res[0]["s"].get("leave_days"):
            # 100.12.0: شهر بلا أي بصمة ولا إجازة = لا بيانات (كان يُحسب غياباً كاملاً ويخصم الراتب كله من المجموع)
            rows.append((month, "—", "—", "—", "—", "—", "<span style='color:#94A3B8'>لا توجد بيانات دوام</span>")); empty += 1
            continue
        p = res[0]["pay"]
        vals = (p["gross"], p["allow"], p["ot_pay"] + p["ot_manual"] + p["bonus"], p["deduct"] + p["other_deduct"] + p["loan"] + p["ins"] + p["tax"], p.get("cola", 0), p["net"])
        tot = [a + b for a, b in zip(tot, vals)]
        rows.append((month,) + tuple("%.2f" % v for v in vals))
    rows.append(("الإجمالي",) + tuple("%.2f" % v for v in tot))
    counted = len(rows) - 1 - empty
    body = pdf.strip("<b>%s</b> · رقم %s" % (pdf.esc(emp["name"]), pdf.esc(emp["code"])), pdf.esc(" · ".join(v for v in (_dept_name(emp), emp.get("job_title") or "") if v)))
    body += pdf.tiles([("{:,.0f}".format(tot[0]), "الأساسي", "blue"), ("{:,.0f}".format(tot[1]), "البدلات", "green"), ("{:,.0f}".format(tot[2]), "إضافي ومكافآت", "violet"),
                       ("{:,.0f}".format(tot[3]), "الاستقطاعات", "red"), (counted, "شهر محسوب", "grey")]) + "<br>"
    from .more import _raw_table
    body += _raw_table(["الشهر", "الأساسي", "البدلات", "إضافي ومكافآت", "الاستقطاعات", "منها غلاء معيشة", "الصافي"],
                       [r if i < len(rows) - 1 else ("المجموع",) + r[1:] for i, r in enumerate(rows)])
    if empty:
        body += "<p style='color:#64748B;font-size:7.5pt'>الأشهر المكتوب عندها «لا توجد بيانات دوام» لم تُحتسب بالمجموع (لا بصمات ولا إجازات مسجلة لها).</p>"
    body += "<br>" + pdf.net_box("صافي رواتب السنة", "{:,.2f}".format(tot[5]), pdf.words(tot[5])) + pdf.sig_lines(["توقيع الموظف", "المحاسب", "الختم والاعتماد"])
    sub = ("سنة %s" % year) if m0 == 1 or not months else ("السنة المالية %s ← %s" % (months[0], months[-1]))
    return pdf.page("قسيمة راتب سنوية", body, sub, company, "هذه القسيمة سرية وخاصة بالموظف")


def save_slip(path, month, x, company=""):
    from . import pdf
    pdf.write(path, slip_html(month, x, company))


def save_payroll(path, month, items, lv=None):
    from . import pdf
    pdf.write(path, payroll_html(month, items, None, lv), True)


class PatternsDialog(QDialog):
    """أنظمة التناوب: دورة أيام، كل يوم = وردية أو راحة. مثال: 3 صباحي + 3 مسائي + يومان راحة."""
    def __init__(self, repo):
        super().__init__(); self.repo = repo; self.setWindowTitle(T("أنظمة التناوب")); fit_window(self, 620, 560, margin=24, min_w=0, min_h=0); v = QVBoxLayout(self)
        v.addWidget(dialog_header(T("أنظمة التناوب"), "cycle", "#2563EB", "#2563EB"))
        v.addWidget(QLabel("اصنع نظاماً يتكرر تلقائياً. ثم اختره للموظف في بطاقته مع تاريخ أول يوم من الدورة (يمكن تحريك البداية بين الموظفين ليتبادلوا)."))
        self.t = make_table(["النظام", "الدورة (أيام)", "الشكل"]); v.addWidget(self.t)
        r = QHBoxLayout()
        for text, fn in (("نظام جديد", self.add), ("تعديل", self.edit), ("حذف", self.rm)):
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
        for text, fn in (("إضافة يوم", self.add_day), ("حذف آخر يوم", self.del_day), ("⟳ تبديل اليوم المحدد", self.cycle_day)):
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
