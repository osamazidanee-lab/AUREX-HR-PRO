"""100.41.0 — صفحة «سجل التعديلات»: مين غيّر إيش لأي موظف، إمتى، ومن أي جهاز، وشو كان قبل وشو صار بعد.

• فلترة بالمستخدم والموظف والنوع والفترة وبحث نصي؛ التحميل بالخلفية بصفحات 200 سطر (تصفّح بالمفتاح) فـ100 ألف سطر بتضل سريعة.
• لوحة «تفاصيل التعديل» للسطر المختار + «تراجع» (لمن عنده صلاحية audit.undo) + «كل تعديلات الموظف».
• السجل إضافة فقط: ولا زر حذف أو تعديل بأي مكان، وفحص سلامة سلسلة التوقيع من نفس الصفحة.
• تصدير ما بيظهر بالفلترة لـ PDF وExcel (نفس أدوات التصدير الموحّدة).
• EmpChangesWidget: نفس الجدول لموظف واحد (تبويب «التعديلات» بملف الموظف).
• PunchEditDialog: تعديل/حذف بصمة بسبب إجباري (فهرس الحضور ← سجل البصمات).
"""
from datetime import date, timedelta

from PySide6.QtCore import QDate, QDateTime, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QCompleter, QDateEdit, QDateTimeEdit, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QStyledItemDelegate,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .. import changelog
from ..i18n import T
from . import theme
from .pages import Page, ar, ask, dialog_header, icon_btn, make_table, rtl_form, run_bg, say

HEAD = ["الوقت", "المستخدم", "الجهاز", "الموظف", "النوع", "ما الذي تغيّر", "قبل", "بعد", "السبب"]
C_TYPE, C_OLD, C_NEW = 4, 6, 7
PERIODS = (("7", "آخر 7 أيام"), ("today", "اليوم"), ("30", "آخر 30 يوماً"), ("month", "هذا الشهر"), ("90", "آخر 3 أشهر"), ("all", "كل السجل"),
           ("custom", "فترة مخصّصة"))
EXPORT_MAX = 20000


def _dark():
    return bool(getattr(theme, "DARK", False))


def _cols():
    """ألوان «قبل» (أحمر مشطوب) و«بعد» (أخضر) — أفتح بالوضع الليلي."""
    return ("#F87171", "#4ADE80") if _dark() else ("#B91C1C", "#15803D")


class TypeDelegate(QStyledItemDelegate):
    """شارة النوع (بصمة/راتب/سلفة...) بلون كل نوع — نفس شارات التصميم المعتمد."""
    def paint(self, p, opt, idx):
        ent = idx.data(Qt.UserRole)
        txt = idx.data(Qt.DisplayRole) or ""
        if not ent:
            return super().paint(p, opt, idx)
        from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem
        o = QStyleOptionViewItem(opt); self.initStyleOption(o, idx); o.text = ""          # الخلفية (والتحديد) نفس باقي الخلايا
        w_ = opt.widget; (w_.style() if w_ else QApplication.style()).drawControl(QStyle.CE_ItemViewItem, o, p, w_)
        fg, bg = changelog.TYPE_COL.get(ent, ("#475569", "#F1F5F9"))
        if _dark():
            c = QColor(fg); bg_c = QColor(c.red(), c.green(), c.blue(), 60); fg_c = c.lighter(170)
        else:
            bg_c, fg_c = QColor(bg), QColor(fg)
        p.save(); p.setRenderHint(QPainter.Antialiasing)
        f = QFont(opt.font); f.setBold(True); p.setFont(f)
        w = min(opt.rect.width() - 8, p.fontMetrics().horizontalAdvance(txt) + 22); h = min(opt.rect.height() - 8, 24)
        r = QRectF(opt.rect.center().x() - w / 2, opt.rect.center().y() - h / 2, w, h)
        p.setPen(Qt.NoPen); p.setBrush(bg_c); p.drawRoundedRect(r, h / 2, h / 2)
        p.setPen(fg_c); p.drawText(r, Qt.AlignCenter, p.fontMetrics().elidedText(txt, Qt.ElideRight, int(w - 8)))
        p.restore()


class ValueDelegate(QStyledItemDelegate):
    """«قبل» أحمر مشطوب و«بعد» أخضر — رسم يدوي لأن ستايل الوضع الليلي بيفرض لون نص واحد لكل الخلايا."""
    def __init__(self, parent, old):
        super().__init__(parent); self.old = old

    def paint(self, p, opt, idx):
        txt = idx.data(Qt.DisplayRole) or ""
        if not txt or txt == "—":
            return super().paint(p, opt, idx)
        from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem
        o = QStyleOptionViewItem(opt); self.initStyleOption(o, idx); o.text = ""
        w_ = opt.widget; (w_.style() if w_ else QApplication.style()).drawControl(QStyle.CE_ItemViewItem, o, p, w_)
        red, green = _cols()
        p.save(); f = QFont(opt.font)
        if self.old:
            f.setStrikeOut(True)
        else:
            f.setBold(True)
        p.setFont(f); p.setPen(QColor(red if self.old else green))
        r = opt.rect.adjusted(6, 0, -6, 0)
        p.drawText(r, Qt.AlignCenter, p.fontMetrics().elidedText(txt, Qt.ElideRight, r.width()))
        p.restore()


def _lead():
    """محاذاة «بداية السطر» ثابتة حسب لغة الواجهة — بدونها النص الإنجليزي/الأرقام بالواجهة العربية بيروح لليسار."""
    return Qt.AlignAbsolute | (Qt.AlignRight if QApplication.layoutDirection() == Qt.RightToLeft else Qt.AlignLeft)


def _emp_text(r):
    if r.get("emp_name"):
        return "%s (%s)" % (r["emp_name"], r.get("emp_code") or "")
    return ("#%d" % r["emp_id"]) if int(r.get("emp_id") or 0) else "—"


def row_cells(r, mask):
    ts = str(r["ts"])
    return ("%s/%s %s" % (ts[8:10], ts[5:7], ts[11:16]) if len(ts) >= 16 else ts, r["usr"], r["pc"], _emp_text(r), T(changelog.TYPE_SHORT.get(r["entity"], r["type"])), T(r["field"] or ""),
            mask(r, r["old_val"]) or "—", mask(r, r["new_val"]) or "—", r["reason"])


import re as _re
_DT = _re.compile(r"\b(\d{4})-(\d{2})-(\d{2}) (\d{2}:\d{2})")


def _put(t, rows, mask, start):
    """يضيف صفوف للجدول (بدون إعادة تعبئة اللي قبل) — التحميل التدريجي."""
    red, green = _cols()
    t.setUpdatesEnabled(False)
    t.setRowCount(start + len(rows))
    strike = QFont(t.font()); strike.setStrikeOut(True)
    bold = QFont(t.font()); bold.setBold(True)
    for i, r in enumerate(rows):
        full = row_cells(r, mask); cells = list(full)
        for j in (C_OLD, C_NEW):                     # «2026-12-13 08:50» ← «13/12 08:50» بالجدول (الكامل بالتلميح والتفاصيل)
            cells[j] = _DT.sub(lambda m: "%s/%s %s" % (m.group(3), m.group(2), m.group(4)), str(cells[j]))
        for j, c in enumerate(cells):
            it = QTableWidgetItem(str(c)); it.setTextAlignment(Qt.AlignCenter)
            if j == C_TYPE:
                it.setData(Qt.UserRole, r["entity"])
            elif j == C_OLD and c != "—":
                it.setForeground(QBrush(QColor(red))); it.setFont(strike)
            elif j == C_NEW and c != "—":
                it.setForeground(QBrush(QColor(green))); it.setFont(bold)
            if j in (C_OLD, C_NEW, 3, 5, 8) and c:              # 3: اسم الموظف المختصر بالجدول — الكامل بالتلميح
                it.setToolTip(str(full[j]))
            if r.get("undone") or r.get("undo_of"):
                if j == 0:
                    it.setToolTip(T("تم التراجع عن هذا التعديل") if r.get("undone") else T("هذا السطر تراجع عن تعديل سابق"))
            t.setItem(start + i, j, it)
    t.setUpdatesEnabled(True)


def _table(compact=False):
    t = make_table(HEAD if not compact else [h for h in HEAD if h not in ("الموظف",)])
    t.setSelectionMode(QAbstractItemView.SingleSelection); t.setWordWrap(False); t.setTextElideMode(Qt.ElideRight)
    t.verticalHeader().setDefaultSectionSize(40); t.verticalHeader().setVisible(False)
    h = t.horizontalHeader(); h.setMinimumSectionSize(54)
    return t


def select_row(t, i):
    """تحديد سطر حتى لو الجدول لسا ما انرسم (selectRow بيعتمد على عرض العناوين ويفشل قبل الرسم)."""
    from PySide6.QtCore import QItemSelectionModel
    idx = t.model().index(i, 0)
    t.selectionModel().setCurrentIndex(idx, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)


class _Pager:
    """تحميل صفحات (200 سطر) بالخلفية، والصفحة التالية لما ينزل المستخدم لآخر الجدول."""
    def __init__(self, owner, t, info=None):
        self.owner, self.t, self.info = owner, t, info
        self.rows, self.flt, self.more, self.busy, self.gen, self.total = [], {}, False, False, 0, None
        self.mask = lambda r, v: v
        t.verticalScrollBar().valueChanged.connect(self._scrolled)

    def reset(self, flt, mask):
        self.gen += 1; self.flt, self.mask, self.rows, self.more, self.busy, self.total = dict(flt), mask, [], False, False, None
        self.t.setRowCount(0); self._next()
        gen, repo = self.gen, self.owner.repo
        if self.info is not None:
            self.info.setText(T("جارٍ العدّ…"))

            def counted(n, err):
                if gen == self.gen and not err:
                    self.total = n; self._info()
            run_bg(self.owner, lambda: repo.change_count(flt), counted)

    def _info(self):
        if self.info is None:
            return
        n = self.total
        self.info.setText(T("%s سجل، معروض %d") % ("{:,}".format(n) if n is not None else "…", len(self.rows)))

    def _scrolled(self, v):
        sb = self.t.verticalScrollBar()
        if self.more and not self.busy and v >= sb.maximum() - 4:
            self._next()

    def _next(self):
        self.busy = True; gen, repo = self.gen, self.owner.repo
        before = self.rows[-1]["id"] if self.rows else 0
        flt = self.flt

        def done(rows, err):
            if gen != self.gen:
                return
            self.busy = False
            if err:
                return say(self.owner, T("تعذّر تحميل سجل التعديلات: %s") % str(err)[:200], True)
            start = len(self.rows); self.rows += rows; self.more = len(rows) >= changelog.PAGE
            _put(self.t, rows, self.mask, start); self._info()
            if start == 0 and rows:
                select_row(self.t, 0)
            if self.more and self.t.verticalScrollBar().maximum() == 0:      # الشاشة لسا مش مليانة
                QTimer.singleShot(0, self._next)
        run_bg(self.owner, lambda: repo.change_page(flt, before, changelog.PAGE), done)

    def current(self):
        sel = self.t.selectionModel().selectedRows() if self.t.selectionModel() else []
        i = sel[0].row() if sel else self.t.currentRow()
        return self.rows[i] if 0 <= i < len(self.rows) else None


class ChangesPage(Page):
    """صفحة «سجل التعديلات» (الإدارة ← سجل التعديلات، والإعدادات ← المستخدمون والأمان)."""
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "سجل التعديلات", "كل تعديل على موظف أو بصمة أو راتب: من عدّله، ومتى، ومن أي جهاز، والقيمة قبله وبعده")
        from . import uikit
        self.v.setSpacing(10)
        self._title = "سجل التعديلات"
        # ---- الفلترة
        bar = uikit.panel(margins=(14, 10, 14, 10)); top = QHBoxLayout(); top.setSpacing(8)
        lab = QLabel(T("فلترة:")); lab.setStyleSheet("font-weight:900;color:#0B1B3F"); top.addWidget(lab)
        self.usr, self.emp, self.kind, self.per = QComboBox(), QComboBox(), QComboBox(), QComboBox()
        self.usr.addItem(T("كل المستخدمين"), "")
        self.emp.addItem(T("كل الموظفين"), 0); self.emp.setEditable(True); self.emp.setInsertPolicy(QComboBox.NoInsert)
        cm = self.emp.completer(); cm.setFilterMode(Qt.MatchContains); cm.setCompletionMode(QCompleter.PopupCompletion)
        self.kind.addItem(T("كل الأنواع"), "")
        for k, n, _, _ in changelog.TYPES:
            self.kind.addItem(T(n), k)
        for k, n in PERIODS:
            self.per.addItem(T(n), k)
        for w, mw in ((self.usr, 130), (self.emp, 170), (self.kind, 130), (self.per, 130)):
            w.setMinimumHeight(36); w.setMinimumWidth(mw); w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); top.addWidget(w, 1)
        self.d1, self.d2 = QDateEdit(QDate.currentDate().addDays(-30)), QDateEdit(QDate.currentDate())
        for d in (self.d1, self.d2):
            d.setCalendarPopup(True); d.setDisplayFormat("yyyy-MM-dd"); d.setLayoutDirection(Qt.LeftToRight); d.setMinimumHeight(36); d.hide()
            d.dateChanged.connect(lambda *_: self._t.start()); top.addWidget(d)
        self.q = QLineEdit(); self.q.setPlaceholderText(T("بحث: موظف، مستخدم، جهاز، سبب…")); self.q.setClearButtonEnabled(True); self.q.setMinimumHeight(36)
        top.addWidget(self.q, 2)
        top.addWidget(icon_btn("بحث", self.refresh, "refresh", "", "", primary=True))
        top.addWidget(icon_btn("Excel", self.xlsx, "list", "", "", perm="export"))
        top.addWidget(icon_btn("PDF", self.pdf, "download", "", "", perm="export"))
        bar.body.addLayout(top); self.v.addWidget(bar)
        # ---- الجدول + التفاصيل
        body = QHBoxLayout(); body.setSpacing(12)
        tp = uikit.panel(margins=(8, 8, 8, 8))
        self.t = _table(); tp.body.addWidget(self.t, 1)
        self.t.setItemDelegateForColumn(C_TYPE, TypeDelegate(self.t))
        self.t.setItemDelegateForColumn(C_OLD, ValueDelegate(self.t, True)); self.t.setItemDelegateForColumn(C_NEW, ValueDelegate(self.t, False))
        hh = self.t.horizontalHeader()
        for c, w in ((0, 96), (1, 80), (2, 110), (3, 132), (4, 84), (5, 130), (8, 120)):
            hh.setSectionResizeMode(c, QHeaderView.Interactive); self.t.setColumnWidth(c, w)
        for c in (6, 7):
            hh.setSectionResizeMode(c, QHeaderView.Stretch)
        foot = QHBoxLayout(); self.info = QLabel(""); self.info.setObjectName("hint"); foot.addWidget(self.info); foot.addStretch()
        tp.body.addLayout(foot)
        body.addWidget(tp, 1)
        body.addWidget(self._details())
        self.v.addLayout(body, 1)
        self.pager = _Pager(self, self.t, self.info)
        self.t.itemSelectionChanged.connect(self._show)
        self._t = QTimer(self); self._t.setSingleShot(True); self._t.setInterval(350); self._t.timeout.connect(self.refresh)
        self.q.textChanged.connect(lambda *_: self._t.start()); self.q.returnPressed.connect(self.refresh)
        for cb in (self.usr, self.kind):
            cb.currentIndexChanged.connect(lambda *_: self._t.start())
        self.emp.activated.connect(lambda *_: self._t.start())
        self.emp.lineEdit().editingFinished.connect(self._emp_typed)
        self.per.currentIndexChanged.connect(self._per_changed)
        self._loaded_lists = False

    # ------------------------------------------------ لوحة التفاصيل
    def _details(self):
        from . import uikit
        from PySide6.QtWidgets import QGridLayout
        p = uikit.panel(T("تفاصيل التعديل"), margins=(14, 12, 14, 12)); p.setFixedWidth(300)
        self.dv = {}
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(7); g.setColumnStretch(1, 1)
        for i, (key, cap) in enumerate((("emp", "الموظف"), ("what", "التعديل"), ("type", "النوع"), ("usr", "عدّلها"), ("pc", "من جهاز"),
                                        ("ts", "الوقت"), ("reason", "السبب"))):
            c = QLabel(T(cap)); c.setStyleSheet("font-size:11px;font-weight:700;color:#64748B"); g.addWidget(c, i, 0, Qt.AlignTop)
            v = QLabel("—"); v.setWordWrap(True); v.setStyleSheet("font-size:12px;font-weight:900;color:#0B1B3F"); v.setTextFormat(Qt.RichText)
            v.setAlignment(_lead() | Qt.AlignTop)          # 100.41.0 فحص الواجهة: «sara» و«192.0.2.2» كانوا يروحوا للطرف الثاني بالعربي
            v.setTextInteractionFlags(Qt.TextSelectableByMouse); g.addWidget(v, i, 1); self.dv[key] = v
        p.body.addLayout(g)
        p.body.addStretch()
        r = QHBoxLayout(); r.setSpacing(6)
        self.b_undo = icon_btn("تراجع", self.undo, "refresh", "", "", perm="audit.undo")
        self.b_emp = icon_btn("كل تعديلات الموظف", self.only_emp, "emp", "", "")
        r.addWidget(self.b_undo); r.addWidget(self.b_emp); p.body.addLayout(r)
        self.lock = QLabel(T("السجل محمي بتوقيع: لا يمكن لأحد حذفه أو تعديله، حتى المدير.")); self.lock.setWordWrap(True); self.lock.setObjectName("hint")
        p.body.addWidget(self.lock)
        self.b_chk = icon_btn("فحص سلامة السجل", self.verify, "shield", "", ""); p.body.addWidget(self.b_chk)
        self.b_undo.setEnabled(False); self.b_emp.setEnabled(False)
        return p

    def _show(self):
        r = self.pager.current()
        if not r:
            for v in self.dv.values():
                v.setText("—")
            self.b_undo.setEnabled(False); self.b_emp.setEnabled(False); return
        mask = self.pager.mask
        red, green = _cols()
        old, new = mask(r, r["old_val"]) or "—", mask(r, r["new_val"]) or "—"
        esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.dv["emp"].setText(esc(_emp_text(r)))
        arrow = "&larr;" if QApplication.layoutDirection() == Qt.RightToLeft else "&rarr;"    # السهم من القديم للجديد بالاتجاهين
        self.dv["what"].setText("%s<br><span style='color:%s;text-decoration:line-through'>%s</span> %s <span style='color:%s'>%s</span>"
                                % (esc(T(r["field"] or "")), red, esc(old), arrow, green, esc(new)))
        self.dv["type"].setText(esc(T(r["type"])))
        self.dv["usr"].setText(esc(r["usr"] or "—")); self.dv["pc"].setText(esc(r["pc"] or "—")); self.dv["ts"].setText(esc(r["ts"]))
        rs = esc(r["reason"] or "—")
        if r.get("undone"):
            rs += "<br><span style='color:%s'>%s</span>" % (red, esc(T("تم التراجع عن هذا التعديل")))
        self.dv["reason"].setText(rs)
        self.b_undo.setEnabled(bool(r.get("can_undo") and not r.get("undone") and self.can("audit.undo")))
        self.b_undo.setToolTip(T("إرجاع القيمة السابقة: ويُسجَّل التراجع نفسه") if r.get("can_undo") else T("هذا النوع من التعديلات لا يدعم التراجع"))
        self.b_emp.setEnabled(bool(int(r.get("emp_id") or 0)))
        nm = (r.get("emp_name") or "").split(" ")[0]
        self.b_emp.setText(T("كل تعديلات %s") % nm if nm else T("كل تعديلات الموظف"))

    # ------------------------------------------------ الفلترة
    def _lists(self):
        """القوائم (المستخدمين والموظفين) مرة وحدة بالخلفية."""
        self._loaded_lists = True
        repo = self.repo

        def done(res, err):
            if err or not res:
                return
            users, emps = res
            cur = self.usr.currentData()
            self.usr.blockSignals(True)
            while self.usr.count() > 1:
                self.usr.removeItem(1)
            for u in users:
                self.usr.addItem(u, u)
            self.usr.setCurrentIndex(max(0, self.usr.findData(cur)))
            self.usr.blockSignals(False)
            cur_e = self.emp.currentData()
            self.emp.blockSignals(True)
            while self.emp.count() > 1:
                self.emp.removeItem(1)
            for e in emps:
                self.emp.addItem("%s (%s)" % (e["name"], e["code"]), e["id"])
            self.emp.setCurrentIndex(max(0, self.emp.findData(cur_e)))
            self.emp.blockSignals(False)
        run_bg(self, lambda: (repo.change_users(), repo.emp_brief(False)), done)

    def _emp_typed(self):
        txt = self.emp.lineEdit().text().strip()
        i = self.emp.findText(txt)
        if not txt:
            i = 0
        if i >= 0 and i != self.emp.currentIndex():
            self.emp.setCurrentIndex(i)
        self._t.start()

    def _per_changed(self, *_):
        custom = self.per.currentData() == "custom"
        self.d1.setVisible(custom); self.d2.setVisible(custom); self._t.start()

    def _range(self):
        k, today = self.per.currentData(), date.today()
        if k == "today":
            return today, today
        if k in ("7", "30", "90"):
            return today - timedelta(days=int(k) - 1), today
        if k == "month":
            return today.replace(day=1), today
        if k == "custom":
            a, b = self.d1.date().toPython(), self.d2.date().toPython()
            return (b, a) if b < a else (a, b)
        return None, None

    def flt(self):
        a, b = self._range()
        emp = self.emp.currentData() if self.emp.currentIndex() > 0 else 0
        return {"usr": self.usr.currentData() or "", "emp_id": emp or 0, "entity": self.kind.currentData() or "",
                "d_from": a.isoformat() if a else "", "d_to": b.isoformat() if b else "", "q": self.q.text().strip()}

    def _mask(self):
        return changelog.masker(self.repo, bool(self.can("employees.salary")), bool(self.can("employees.sensitive")))

    def refresh(self):
        self._t.stop()
        if not self._loaded_lists:
            self._lists()
        self.pager.reset(self.flt(), self._mask())

    def show_employee(self, emp_id):
        """«كل تعديلات الموظف»: فلترة على موظف واحد بكل السجل."""
        i = self.emp.findData(int(emp_id))
        if i < 0:
            e = self.repo._employee_any(int(emp_id)) if hasattr(self.repo, "_employee_any") else None
            self.emp.addItem("%s (%s)" % (e["name"], e["code"]) if e else "#%d" % int(emp_id), int(emp_id)); i = self.emp.count() - 1
        for w in (self.emp, self.per):
            w.blockSignals(True)
        self.emp.setCurrentIndex(i); self.per.setCurrentIndex(self.per.findData("all")); self.d1.hide(); self.d2.hide()
        for w in (self.emp, self.per):
            w.blockSignals(False)
        self.refresh()

    def only_emp(self):
        r = self.pager.current()
        if r and int(r.get("emp_id") or 0):
            self.show_employee(r["emp_id"])

    # ------------------------------------------------ تراجع / فحص
    def undo(self):
        r = self.pager.current()
        if not r or not self.need("audit.undo"):
            return
        if not r.get("can_undo") or r.get("undone"):
            return say(self, "هذا التعديل لا يدعم التراجع أو تم التراجع عنه سابقاً.", True)
        if not ask(self, T("إرجاع «%s» للموظف %s إلى قيمته السابقة؟\nيُسجَّل التراجع نفسه في السجل.") % (r["field"], _emp_text(r))):
            return
        if getattr(self, "_undoing", False):
            return
        self._undoing = True; self.b_undo.setEnabled(False)
        repo, by, can = self.repo, self.username, self.can

        def done(_res, err):                             # 100.41.0 (الأداء): التراجع (5-8 رحلات للقاعدة) بالخلفية
            self._undoing = False
            if err is not None:
                self._show()
                return say(self, str(err), True)
            self.log("تراجع عن تعديل #%d: %s" % (r["id"], r["field"]))
            self.refresh()
        run_bg(self, lambda: changelog.undo(repo, r["id"], by, can=can), done)   # بنفس صلاحيات القسم اللي بيرجع له التعديل

    def verify(self):
        repo = self.repo

        def done(res, err):
            if err:
                return say(self, T("تعذّر الفحص: %s") % str(err)[:200], True)
            txt = T(changelog.verify_text(res)) if res["ok"] else T("تحذير: %d سطر فيه تلاعب أو حذف، أول واحد #%s") % (len(res["broken"]), res["broken"][0][0])
            if not res["ok"] and not res["broken"][0][0]:                    # مرساة الذيل (حذف آخر الأسطر)
                txt = T("تحذير:") + " " + T(res["broken"][0][1])
            self.lock.setText(txt)
            say(self, txt, not res["ok"])
        run_bg(self, lambda: repo.change_verify(50000), done)

    # ------------------------------------------------ التصدير (كل اللي بيطابق الفلترة، لحد 20 ألف سطر)
    def _export_rows(self, flt=None, mask=None):
        """100.41.0 (الأداء): بتنادى من خيط خلفي (export_bg) — الفلترة والإخفاء بيتحددوا على الواجهة قبل."""
        from .. import sqlsrv
        flt = self.flt() if flt is None else flt
        mask = self._mask() if mask is None else mask
        out, before = [], 0
        with sqlsrv.slow():
            while len(out) < EXPORT_MAX:
                rows = self.repo.change_page(flt, before, changelog.MAX_PAGE)
                out += [row_cells(r, mask) for r in rows]
                if len(rows) < changelog.MAX_PAGE:
                    break
                before = rows[-1]["id"]
        return out[:EXPORT_MAX]

    def _title_text(self):
        a, b = self._range()
        t = T("سجل التعديلات")
        if a:
            t += " · %s → %s" % (a.isoformat(), b.isoformat())
        if self.emp.currentIndex() > 0:
            t += " — " + self.emp.currentText()
        return t

    def _export(self, kind):
        from .pages import export_bg
        flt, mask = self.flt(), self._mask()
        label = "PDF" if kind == "pdf" else "Excel"
        export_bg(self, kind, self._title_text(), [T(h) for h in HEAD], lambda: self._export_rows(flt, mask), "changes_%s" % date.today().isoformat(),
                  lambda _p, n: self.log("تصدير %s من سجل التعديلات (%d سطر)" % (label, n)))

    def pdf(self):
        self._export("pdf")

    def xlsx(self):
        self._export("xlsx")


class EmpChangesWidget(QWidget):
    """تبويب «التعديلات» بملف الموظف: تاريخ تعديلات هالموظف (الأحدث أولاً)، بيتحمّل أول ما يفتح التبويب."""
    def __init__(self, repo, emp_id, can_salary=True, can_sens=True):
        super().__init__(); self.repo, self.emp_id = repo, int(emp_id)
        self._mask = changelog.masker(repo, can_salary, can_sens)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        h = QLabel(T("كل تعديل على بيانات هذا الموظف وبصماته ورواتبه وإجازاته وسلفه: من نفّذه ومتى ومن أي جهاز."))
        h.setWordWrap(True); h.setObjectName("chint"); v.addWidget(h)
        self.t = _table(); self.t.setItemDelegateForColumn(C_TYPE, TypeDelegate(self.t)); self.t.setColumnHidden(3, True)
        self.t.setItemDelegateForColumn(C_OLD, ValueDelegate(self.t, True)); self.t.setItemDelegateForColumn(C_NEW, ValueDelegate(self.t, False))
        self.t.setMinimumHeight(360)
        hh = self.t.horizontalHeader()
        for c, w in ((0, 96), (1, 84), (2, 110), (4, 84)):
            hh.setSectionResizeMode(c, QHeaderView.Interactive); self.t.setColumnWidth(c, w)
        v.addWidget(self.t, 1)
        self.info = QLabel(""); self.info.setObjectName("chint"); v.addWidget(self.info)
        self.pager = _Pager(self, self.t, self.info)
        self._done = False

    def showEvent(self, e):
        super().showEvent(e)
        if not self._done:
            self._done = True; self.load()

    def load(self):
        self.pager.reset({"emp_id": self.emp_id}, self._mask)


# ------------------------------------------------------------------ تعديل/حذف بصمة بسبب إجباري
REASONS = ("نسي يبصم", "بصمة مكررة", "خطأ بجهاز البصمة", "بصم عن زميل", "تصحيح بطلب الموظف", "مهمة عمل خارج الشركة")


class PunchEditDialog(QDialog):
    """mode = "edit" (وقت ونوع جديد) أو "delete". السبب إجباري — زر الحفظ ما بيشتغل بدونه."""
    def __init__(self, parent, punch, name, mode="edit", apr=False):
        super().__init__(parent); self.mode, self.punch = mode, punch
        title = T("تعديل بصمة") if mode == "edit" else T("حذف بصمة")
        self.setWindowTitle(title); f = rtl_form(QFormLayout(self))
        # \u2066…\u2069: التاريخ معزول باتجاه يسار→يمين (كان يطلع «15-12-2026» مقلوب جنب الاسم العربي)
        f.addRow(dialog_header(title, "finger", "#0ea5e9", "#2563EB", "%s · \u2066%s\u2069" % (name, str(punch["ts"])[:16])))
        from .. import punchkinds as PK
        if mode == "edit":
            self.when = QDateTimeEdit(QDateTime.fromString(str(punch["ts"])[:19], "yyyy-MM-dd HH:mm:ss")); self.when.setCalendarPopup(True)
            self.when.setDisplayFormat("yyyy-MM-dd  HH:mm"); self.when.setLayoutDirection(Qt.LeftToRight)
            self.kind = QComboBox(); [self.kind.addItem(T(n), v) for v, n, _ in PK.STATES]
            self.kind.setCurrentIndex(max(0, self.kind.findData(int(punch.get("punch") or 0))))
            f.addRow(T("الوقت الجديد"), self.when); f.addRow(T("نوع البصمة"), self.kind)
        self.reason = QComboBox(); self.reason.setEditable(True); self.reason.addItem(""); [self.reason.addItem(T(x)) for x in REASONS]
        self.reason.lineEdit().setPlaceholderText(T("اكتب السبب (إجباري)")); self.reason.setMinimumWidth(320)
        f.addRow(T("السبب"), self.reason)
        note = QLabel(T("هذا التعديل يحتاج موافقة المدير، ولن يُحفظ قبل موافقته.") if apr else T("يُسجَّل التعديل في سجل التعديلات باسمك واسم جهازك، ويمكنك التراجع عنه من هناك.")); note.setWordWrap(True); note.setObjectName("pehint"); note.setStyleSheet("color:%s" % ("#A7B1C2" if getattr(theme, "DARK", False) else "#475569")); f.addRow(note)
        self.bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); self.bb.accepted.connect(self._ok); self.bb.rejected.connect(self.reject); f.addRow(self.bb)
        if apr:                                              # 101.1.0: «بموافقة المدير»
            self.bb.button(QDialogButtonBox.Save).setText(T("إرسال للموافقة"))
        elif mode != "edit":                                 # نافذة الحذف: الزر بيقول «حذف» مش «حفظ»
            self.bb.button(QDialogButtonBox.Save).setText(T("حذف"))
        self.reason.currentTextChanged.connect(self._check); self._check()

    def _check(self, *_):
        self.bb.button(QDialogButtonBox.Save).setEnabled(bool(self.text().strip()))

    def text(self):
        return self.reason.currentText()

    def _ok(self):
        if not self.text().strip():
            return say(self, "اكتب سبب التعديل: إجباري", True)
        self.accept()

    def values(self):
        if self.mode != "edit":
            return {"reason": self.text().strip()}
        return {"ts": self.when.dateTime().toString("yyyy-MM-dd HH:mm") + ":00", "punch": self.kind.currentData(), "reason": self.text().strip()}


def _emp_id(repo, p):
    try:
        r = repo.db.one("SELECT id FROM employees WHERE code=?", (str(p.get("code") or ""),))
        return int(r["id"]) if r else 0
    except Exception:
        return 0


def edit_punch(owner, repo, pid, name, mode="edit", by=""):
    """يفتح نافذة السبب وينفّذ. يرجع True لو تمّ."""
    p = repo.db.one("SELECT * FROM punches WHERE id=?", (int(pid),))
    if not p:
        say(owner, "البصمة غير موجودة (ربما حُذفت من جهاز آخر).", True); return False
    from . import aprui
    op = "punch.edit" if mode == "edit" else "punch.delete"
    apr = aprui.needs(repo, op)                           # 101.1.0: بموافقة المدير — طلب، والبصمة بتضل زي ما هي
    d = PunchEditDialog(owner, p, name, mode, apr)
    if d.exec() != QDialog.Accepted:
        return False
    v = d.values()
    if apr:
        old = str(p["ts"])[:16]
        if mode == "edit":
            rid = aprui.submit(owner, repo, op, _emp_id(repo, p), "تعديل وقت بصمة: %s" % name, old, v["ts"][:16], {"id": p["id"], "ts": v["ts"], "punch": v["punch"]}, v["reason"])
        else:
            rid = aprui.submit(owner, repo, op, _emp_id(repo, p), "حذف بصمة: %s" % name, old, "", {"id": p["id"]}, v["reason"])
        return False                                     # ما تغيّر شي لسا: الطلب بانتظار المدير
    try:
        if mode == "edit":
            repo.edit_punch(p["id"], v["ts"], v["punch"], v["reason"], by)
        else:
            repo.delete_punch(p["id"], v["reason"], by)
    except ValueError as ex:
        say(owner, str(ex), True); return False
    try:
        repo.audit(by or getattr(repo, "actor", ""), "%s بصمة %s (%s)، السبب: %s" % ("تعديل" if mode == "edit" else "حذف", name, str(p["ts"])[:16], v["reason"]))
    except Exception:
        pass
    return True
