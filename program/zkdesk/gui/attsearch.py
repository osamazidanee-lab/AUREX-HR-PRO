"""فهرس الحضور والبحث: بحث، نطاق (موظف/مجموعة/الكل)، نوع التقرير، وأزرار طباعة وPDF وExcel موحّدة لما يظهر على الشاشة."""
from datetime import date, timedelta
from PySide6.QtCore import QDate, QTimer, Qt
from PySide6.QtWidgets import QButtonGroup, QDateEdit, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSpinBox, QVBoxLayout, QWidget
from .. import attreport, hrx
from ..i18n import T
from . import theme
from .pages import STATUS_COL, Loading, Page, chip, export_pdf, export_xlsx, fill, icon_btn, make_table, print_table, run_bg, say

SCOPES = (("one", "موظف واحد", "emp"), ("group", "مجموعة", "list"), ("all", "كل الموظفين", "dept"))
KINDS = (("summary", "ملخص", "chart"), ("detail", "يوم بيوم", "cal"), ("matrix", "مصفوفة الساعات", "shift"), ("log", "سجل البصمات", "finger"))


class AttendanceSearchPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "فهرس الحضور والبحث", "ابحث، حدّد من تريد، اختر نوع التقرير — ثم اطبع أو صدّر ما تراه")
        self._head.hide(); self.v.setSpacing(6)
        self.emps, self.checked, self.one = [], set(), None
        self.scope, self.kind, self.data = "all", "summary", None
        self._loading = self._pending = False
        self._timer = QTimer(self); self._timer.setSingleShot(True); self._timer.setInterval(250); self._timer.timeout.connect(self.reload)

        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText(T("🔍 اكتب اسم الموظف أو رقمه ...")); self.search.setClearButtonEnabled(True)
        self._stimer = None; self.search.textChanged.connect(lambda t: self._searched_later(t)); top.addWidget(self.search, 1)
        today = date.today()
        self.d1, self.d2 = QDateEdit(QDate(today.year, today.month, 1)), QDateEdit(QDate(today.year, today.month, today.day))
        for label, d in (("من", self.d1), ("إلى", self.d2)):
            d.setCalendarPopup(True); d.setDisplayFormat("yyyy-MM-dd"); d.setLayoutDirection(Qt.LeftToRight); d.dateChanged.connect(lambda *_: self._timer.start())
            top.addWidget(QLabel(T(label))); top.addWidget(d)
        for label, key in (("اليوم", "day"), ("الأسبوع", "week"), ("الشهر", "month")):
            b = QPushButton(T(label)); b.setObjectName("seg"); b.clicked.connect(lambda _=False, k=key: self.period(k)); top.addWidget(b)
        self.v.addLayout(top)

        bar = QHBoxLayout()
        self.scope_btns = self._segment(bar, SCOPES, self.scope, self.set_scope); bar.addStretch()
        for text, fn, ic in (("طباعة", self.print_, "print"), ("PDF", self.pdf, "download"), ("Excel", self.xlsx, "list")):
            bar.addWidget(icon_btn(text, fn, ic, "", "", perm="export", primary=True))
        self.v.addLayout(bar)
        kinds = QHBoxLayout(); self.kind_btns = self._segment(kinds, KINDS, self.kind, self.set_kind); kinds.addStretch()
        self.info = QLabel(""); self.info.setObjectName("hint"); kinds.addWidget(self.info); self.v.addLayout(kinds)

        cards = QHBoxLayout(); cards.setSpacing(6)
        self.c = [chip(t, col, ic) for t, col, ic in (("أيام حضور", "#16a34a", "present"), ("أيام غياب", "#dc2626", "pending"), ("أيام تأخير", "#ca8a04", "late"),
                                                      ("ساعات العمل", "#2563EB", "active"), ("ساعات إضافية", "#7c3aed", "checkout"))]
        [cards.addWidget(c) for c in self.c]; self.v.addLayout(cards)

        body = QHBoxLayout()
        side = QFrame(); side.setObjectName("card"); side.setFixedWidth(215); sv = QVBoxLayout(side); sv.setContentsMargins(6, 6, 6, 6)
        self.side_title = QLabel(""); sv.addWidget(self.side_title)
        marks = QWidget(); mh = QHBoxLayout(marks); mh.setContentsMargins(0, 0, 0, 0)
        for label, on in (("تحديد الكل", True), ("مسح", False)):
            b = QPushButton(T(label)); b.setObjectName("seg"); b.clicked.connect(lambda _=False, v=on: self.mark_shown(v)); mh.addWidget(b)
        nb = QPushButton(T("أول N")); nb.setObjectName("seg"); nb.setToolTip(T("تحديد أول عدد من الموظفين الظاهرين")); self.nspin = QSpinBox(); self.nspin.setRange(1, 9999); self.nspin.setValue(5); self.nspin.setFixedWidth(54)
        nb.clicked.connect(self.mark_first_n); mh.addWidget(self.nspin); mh.addWidget(nb)
        inv = QPushButton(T("عكس")); inv.setObjectName("seg"); inv.clicked.connect(self.invert_marks); mh.addWidget(inv)
        self.marks = marks; sv.addWidget(marks)
        self.list = QListWidget(); self.list.itemChanged.connect(self._item_changed); self.list.currentItemChanged.connect(self._current_changed); sv.addWidget(self.list, 1)
        body.addWidget(side)
        self.t = make_table(attreport.SUMMARY); self.t.setMinimumHeight(180); body.addWidget(self.t, 1); self.t.cellDoubleClicked.connect(self._open_emp)
        self.legend = QLabel(""); self.legend.setObjectName("hint"); self.legend.setTextFormat(Qt.RichText)
        self.v.addLayout(body, 1); self.v.addWidget(self.legend)
        self.loading = Loading(self)

    def _segment(self, layout, items, current, fn):
        group = QButtonGroup(self); out = {}
        for key, label, ic in items:
            b = QPushButton(T(label)); b.setObjectName("seg"); b.setCheckable(True); b.setChecked(key == current); b.setIcon(theme.lux(ic, 20)); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: fn(k)); group.addButton(b); layout.addWidget(b); out[key] = b
        return out

    # ------------------------------------------------ التحديد
    def refresh(self):
        self.emps = self.repo.employees()
        ids = {e["id"] for e in self.emps}; self.checked &= ids
        if self.one not in ids:
            self.one = None
        self._fill_list(); self.reload()

    def _fill_list(self):
        found = hrx.match_employees(self.emps, self.search.text())
        if self.scope == "one" and self.one not in [e["id"] for e in found]:
            self.one = found[0]["id"] if found else None
        elif self.scope == "one" and self.search.text().strip() and found:
            self.one = found[0]["id"]
        self.list.blockSignals(True); self.list.clear()
        for e in found:
            it = QListWidgetItem("%s — %s" % (e["code"], e["name"])); it.setData(Qt.UserRole, e["id"])
            if self.scope == "group":
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if e["id"] in self.checked else Qt.Unchecked)
            self.list.addItem(it)
            if self.scope == "one" and e["id"] == self.one:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        self.list.setEnabled(self.scope != "all"); self.marks.setVisible(self.scope == "group")
        self._title()

    def _title(self):
        text = {"one": "اختر موظفاً", "group": "ضع علامة على من تريد (%d)" % len(self.checked), "all": "كل الموظفين (%d)" % len(self.emps)}[self.scope]
        self.side_title.setText("<b>%s</b>" % T(text))

    def _searched_later(self, text):
        """يؤجّل تحديث القائمة حتى يتوقف المستخدم عن الكتابة (مع آلاف الموظفين كان كل حرف يعيد بناء القائمة)."""
        if len(self.emps) <= 300:                 # قائمة صغيرة: فوري بلا تأخير
            return self._searched(text)
        if self._stimer is None:
            self._stimer = QTimer(self); self._stimer.setSingleShot(True); self._stimer.setInterval(250)
            self._stimer.timeout.connect(lambda: self._searched(self.search.text()))
        self._stimer.start()

    def _searched(self, text):
        if text.strip() and self.scope == "all":          # البحث يعني أن المطلوب موظف بعينه
            self.scope = "one"; self.scope_btns["one"].setChecked(True)
        self._fill_list(); self._timer.start()

    def set_scope(self, scope):
        self.scope = scope; self.scope_btns[scope].setChecked(True)
        if scope == "all":
            self.search.blockSignals(True); self.search.clear(); self.search.blockSignals(False)
        self._fill_list(); self.reload()

    def set_kind(self, kind):
        self.kind = kind; self.kind_btns[kind].setChecked(True); self.reload()

    def mark_first_n(self):
        self.checked.clear()
        for i in range(min(self.nspin.value(), self.list.count())):
            self.checked.add(self.list.item(i).data(Qt.UserRole))
        self._fill_list(); self.reload()

    def invert_marks(self):
        for i in range(self.list.count()):
            eid = self.list.item(i).data(Qt.UserRole)
            (self.checked.discard if eid in self.checked else self.checked.add)(eid)
        self._fill_list(); self.reload()

    def mark_shown(self, on):
        for i in range(self.list.count()):
            eid = self.list.item(i).data(Qt.UserRole)
            (self.checked.add if on else self.checked.discard)(eid)
        if not on:
            self.checked.clear()
        self._fill_list(); self.reload()

    def _item_changed(self, it):
        if self.scope == "group":
            (self.checked.add if it.checkState() == Qt.Checked else self.checked.discard)(it.data(Qt.UserRole)); self._title(); self._timer.start()

    def _current_changed(self, it, _old=None):
        if self.scope == "one" and it:
            self.one = it.data(Qt.UserRole); self._timer.start()

    def period(self, key):
        today = date.today()
        a = today if key == "day" else hrx.week_start(today) if key == "week" else today.replace(day=1)
        for w, d in ((self.d1, a), (self.d2, today)):
            w.blockSignals(True); w.setDate(QDate(d.year, d.month, d.day)); w.blockSignals(False)
        self.reload()

    def ids(self):
        if self.scope == "all":
            return None
        return sorted(self.checked) if self.scope == "group" else ([self.one] if self.one else [])

    def range(self):
        a, b = self.d1.date().toPython(), self.d2.date().toPython()
        return (b, a) if b < a else (a, b)

    # ------------------------------------------------ التحميل
    def reload(self):
        if self._loading:
            self._pending = True; return
        a, b = self.range()
        if (b - a).days > 366:
            self.info.setText(T("المدى الأقصى سنة واحدة")); return
        self._loading, self._pending, self.data = True, False, None
        kind, ids = self.kind, self.ids()
        self.loading.start("جارٍ تحميل بيانات الحضور ...")

        def done(res, err):
            self._loading = False
            if self._pending:
                return self.reload()
            self.loading.stop()
            if err:
                return say(self, "تعذّر تحميل الفهرس: %s" % err, True)
            self._show(kind, res)
        run_bg(self, lambda: attreport.build(self.repo, kind, ids, a, b), done)

    def _show(self, kind, res):
        self.data = res
        for c, k in zip(self.c, ("present", "absent", "late_days", "hours", "ot")):
            c.big.setText("%g" % round(res["totals"][k], 1))
        self.t.setRowCount(0); self.t.setColumnCount(len(res["headers"])); self.t.setHorizontalHeaderLabels([T(h) for h in res["headers"]])
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents if len(res["headers"]) > 11 else QHeaderView.Stretch)
        if kind == "log" and res.get("colors") and res.get("legend"):
            cl = res["colors"]                                   # لون لكل جهاز بصمة
        else:
            colors = attreport.KIND_COL if kind == "log" else {**STATUS_COL, **attreport.MAN_COL}
            cl = [colors.get(k) for k in res["kinds"]] if res["kinds"] else None
        fill(self.t, res["rows"], cl)
        if kind == "log" and res.get("legend"):
            self.legend.setText(" &nbsp; ".join("<span style='color:%s'>■</span> %s" % (c, n) for n, c in res["legend"]))
        elif kind == "detail":
            self.legend.setText(" &nbsp; ".join("<span style='color:%s'>■</span> %s" % (c, T(n)) for c, n in (("#16a34a", "أخضر: بصمة يدوية كاملة"), ("#ca8a04", "أصفر: خروج يدوي"), ("#dc2626", "أحمر: بصمة يدوية وحيدة"))))
        else:
            self.legend.setText("")
        note = "%d موظف — %d سطر" % (res["count"], len(res["rows"]))
        if res["truncated"]:
            note += " — عُرض آخر %d بصمة فقط، قصّر المدى" % attreport.LOG_LIMIT
        self.info.setText(T(note))

    def _open_emp(self, row, _col=0):
        if not self.data or not (0 <= row < len(self.data["rows"])):
            return
        cells = {str(c) for c in self.data["rows"][row]}
        emp = next((e for e in self.emps if str(e["code"]) in cells or e["name"] in cells), None)
        if emp:
            from . import hrplus
            a, b = self.range(); hrplus.EmployeeReportDialog(self, self.repo, emp, a, b, self.lc, self.can).exec()

    # ------------------------------------------------ الإخراج (نفس ما على الشاشة)
    def _output(self):
        if self._loading or self._timer.isActive():
            say(self, "انتظر حتى يكتمل تحميل البيانات."); return None
        if not self.data or not self.data["rows"]:
            say(self, "لا توجد بيانات. اختر موظفاً أو مجموعة ومدى التاريخ.", True); return None
        a, b = self.range()
        title = "%s — من %s إلى %s" % (dict((k, t) for k, t, _ in KINDS)[self.kind], a.isoformat(), b.isoformat())
        if self.data["count"] == 1:
            e = next((e for e in self.emps if e["id"] == (self.ids() or [None])[0]), None)
            if e:
                title = "%s (%s) — %s" % (e["name"], e["code"], title)
        return title, self.data["headers"], self.data["rows"]

    def print_(self):
        out = self._output()
        if out:
            print_table(self, *out)

    def pdf(self):
        out = self._output()
        if out and export_pdf(self, *out, "attendance_%s" % self.kind):
            self.log("تصدير PDF من فهرس الحضور")

    def xlsx(self):
        out = self._output()
        if out and export_xlsx(self, *out, "attendance_%s" % self.kind):
            self.log("تصدير Excel من فهرس الحضور")
