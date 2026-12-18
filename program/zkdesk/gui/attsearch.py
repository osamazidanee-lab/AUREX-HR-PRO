"""فهرس الحضور والبحث: بحث، نطاق (موظف/مجموعة/الكل)، نوع التقرير، وأزرار طباعة وPDF وExcel موحّدة لما يظهر على الشاشة."""
from datetime import date
from PySide6.QtCore import QDate, QSize, QTimer, Qt
from PySide6.QtWidgets import QButtonGroup, QDateEdit, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSpinBox, QWidget
from .. import attreport, hrx
from ..i18n import T, th
from . import theme
from .pages import STATUS_COL, Loading, Page, export_pdf, export_xlsx, fill, icon_btn, make_table, print_table, run_bg, say, two_line

SCOPES = (("one", "موظف واحد", "emp"), ("group", "مجموعة", "list"), ("all", "كل الموظفين", "dept"))
KINDS = (("summary", "ملخص", "chart"), ("detail", "يوم بيوم", "cal"), ("matrix", "مصفوفة الساعات", "shift"), ("log", "سجل البصمات", "finger"))


class AttendanceSearchPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "فهرس الحضور", "ابحث عن أي موظف، اعرف متى حضر وانصرف، حدّد من تريد واطبع التقرير الذي تختاره")
        self.v.setSpacing(12)
        from . import uikit
        self.uikit = uikit
        self.emps, self.checked, self.one = [], set(), None
        self.scope, self.kind, self.data = "all", "summary", None
        self._loading = self._pending = False
        self._timer = QTimer(self); self._timer.setSingleShot(True); self._timer.setInterval(250); self._timer.timeout.connect(self.reload)

        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText(T("اكتب اسم الموظف أو رقمه ...")); self.search.setClearButtonEnabled(True)
        self._stimer = None; self.search.textChanged.connect(lambda t: self._searched_later(t)); top.addWidget(self.search, 1)
        today = date.today()
        self.d1, self.d2 = QDateEdit(QDate(today.year, today.month, 1)), QDateEdit(QDate(today.year, today.month, today.day))
        for label, d in (("من", self.d1), ("إلى", self.d2)):
            d.setCalendarPopup(True); d.setDisplayFormat("yyyy-MM-dd"); d.setLayoutDirection(Qt.LeftToRight); d.dateChanged.connect(lambda *_: self._timer.start())
            top.addWidget(QLabel(T(label))); top.addWidget(d)
        for label, key in (("اليوم", "day"), ("الأسبوع", "week"), ("الشهر", "month")):
            b = QPushButton(T(label)); b.setObjectName("seg"); b.clicked.connect(lambda _=False, k=key: self.period(k)); top.addWidget(b)
        filt = uikit.panel(); filt.body.addLayout(top); self.v.addWidget(filt)
        self.search.setMinimumHeight(44); self.search.setStyleSheet("QLineEdit{border:2px solid #3B82F6;border-radius:14px;padding:0 12px;font-size:13px}")

        bar = QHBoxLayout()
        self.scope_btns = self._segment(bar, SCOPES, self.scope, self.set_scope); bar.addStretch()
        for text, fn, ic in (("طباعة", self.print_, "print"), ("PDF", self.pdf, "download"), ("Excel", self.xlsx, "list")):
            bar.addWidget(icon_btn(text, fn, ic, "", "", perm="export", primary=True))
        filt.body.addLayout(bar)
        kinds = QHBoxLayout(); kl = QLabel(T("نوع التقرير:")); kl.setStyleSheet("font-weight:800;color:#334155"); kinds.addWidget(kl)
        self.kind_btns = self._segment(kinds, KINDS, self.kind, self.set_kind); kinds.addStretch()
        # 100.41.0: تعديل/حذف بصمة من «سجل البصمات» — بسبب إجباري، وبينسجّل بسجل التعديلات
        self.b_pedit = icon_btn("تعديل البصمة", lambda: self._punch("edit"), "edit", "", "", perm="punch.edit")
        self.b_pdel = icon_btn("حذف البصمة", lambda: self._punch("delete"), "trash", "", "", perm="punch.edit")
        for b in (self.b_pedit, self.b_pdel):
            b.hide(); kinds.addWidget(b)
        self.info = QLabel(""); self.info.setObjectName("hint"); kinds.addWidget(self.info); filt.body.addLayout(kinds)

        # الأرقام داخل الشريط العلوي (تصميم 10.11.0)
        from .pages import hero_stat
        self.c = [hero_stat(self, t) for t in ("أيام حضور", "أيام غياب", "أيام تأخير", "ساعات العمل", "ساعات إضافية")]

        body = QHBoxLayout()
        side = uikit.panel(); side.setFixedWidth(270); sv = side.body
        self.side_title = QLabel(""); sv.addWidget(self.side_title)
        marks = QWidget(); mh = QHBoxLayout(marks); mh.setContentsMargins(0, 0, 0, 0)
        for label, on in (("تحديد الكل", True), ("مسح", False)):
            b = QPushButton(T(label)); b.setObjectName("seg"); b.clicked.connect(lambda _=False, v=on: self.mark_shown(v)); mh.addWidget(b)
        nb = QPushButton(T("أول N")); nb.setObjectName("seg"); nb.setToolTip(T("تحديد أول عدد من الموظفين الظاهرين")); self.nspin = QSpinBox(); self.nspin.setRange(1, 9999); self.nspin.setValue(5); self.nspin.setFixedWidth(54)
        nb.clicked.connect(self.mark_first_n); mh.addWidget(self.nspin); mh.addWidget(nb)
        inv = QPushButton(T("عكس")); inv.setObjectName("seg"); inv.clicked.connect(self.invert_marks); mh.addWidget(inv)
        self.marks = marks; sv.addWidget(marks)
        self.list = QListWidget(); self.list.setIconSize(QSize(30, 30)); self.list.setSpacing(3)
        self.list.setStyleSheet("QListWidget{border:none;background:transparent;font-size:13px;font-weight:700}QListWidget::item{padding:6px;border-radius:12px}"
                                "QListWidget::item:selected{background:#EEF4FF;color:#0B1B3F}"); self.list.itemChanged.connect(self._item_changed); self.list.currentItemChanged.connect(self._current_changed); sv.addWidget(self.list, 1)
        body.addWidget(side)
        tp = uikit.panel(margins=(8, 8, 8, 8))
        self.t = make_table(attreport.SUMMARY); self.t.setMinimumHeight(180); tp.body.addWidget(self.t, 1); self.t.cellDoubleClicked.connect(self._open_emp)
        self.t.setShowGrid(False); self.t.verticalHeader().setDefaultSectionSize(36)
        self.t.setContextMenuPolicy(Qt.CustomContextMenu); self.t.customContextMenuRequested.connect(self._menu)
        self.legend = QLabel(""); self.legend.setObjectName("hint"); self.legend.setTextFormat(Qt.RichText); tp.body.addWidget(self.legend)
        body.addWidget(tp, 1); body.setSpacing(12)
        self.v.addLayout(body, 1)
        self._bar = uikit.BarDelegate(self.t)
        from PySide6.QtWidgets import QStyledItemDelegate
        self._plain = QStyledItemDelegate(self.t)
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
            it = QListWidgetItem(self.uikit.avatar(e["name"], int(e["id"] or 0)), "%s   %s" % (e["name"], e["code"])); it.setData(Qt.UserRole, e["id"])
            if self.scope == "group":
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if e["id"] in self.checked else Qt.Unchecked)
            self.list.addItem(it)
            if self.scope == "one" and e["id"] == self.one:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        self.list.setEnabled(True); self.marks.setVisible(self.scope == "group")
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
        self.kind = kind; self.kind_btns[kind].setChecked(True)
        for b in (self.b_pedit, self.b_pdel):
            b.setVisible(kind == "log")
        self.reload()

    # ------------------------------------------------ 100.41.0: تعديل/حذف بصمة (سبب إجباري)
    def _punch_row(self):
        if self.kind != "log" or not self.data or not self.data.get("ids"):
            return None
        it = self.t.item(self.t.currentRow(), 0) if self.t.currentRow() >= 0 else None
        return it.data(Qt.UserRole) if it is not None and it.data(Qt.UserRole) else None

    def _punch(self, mode):
        if not self.need("punch.edit"):
            return
        if not self.need_act("delete" if mode == "delete" else "edit"):    # المنع التفصيلي (مثلاً «مدخل بيانات» ممنوع من الحذف)
            return
        cur = self._punch_row()
        if not cur:
            return say(self, "اختر بصمة من «سجل البصمات» أولاً.", True)
        from . import changespage
        if changespage.edit_punch(self, self.repo, cur[0], cur[1], mode, self.username):
            self.reload()

    def _menu(self, pos):
        if not self._punch_row():
            return
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        a1 = m.addAction(theme.lux("edit", 18), T("تعديل البصمة")); a2 = m.addAction(theme.lux("trash", 18), T("حذف البصمة"))
        a1.setEnabled(bool(self.can("punch.edit") and self.can_act("edit")))
        a2.setEnabled(bool(self.can("punch.edit") and self.can_act("delete")))
        got = m.exec(self.t.viewport().mapToGlobal(pos))
        if got is a1:
            self._punch("edit")
        elif got is a2:
            self._punch("delete")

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
        self.t.setRowCount(0); self.t.setColumnCount(len(res["headers"])); self.t.setHorizontalHeaderLabels([th(h) for h in res["headers"]])
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); self.t.horizontalHeader().setStretchLastSection(True)   # العناوين كاملة دائماً
        if kind == "log" and res.get("colors") and res.get("legend"):
            cl = res["colors"]                                   # لون لكل جهاز بصمة
        else:
            colors = attreport.KIND_COL if kind == "log" else {**STATUS_COL, **attreport.MAN_COL}
            cl = [colors.get(k) for k in res["kinds"]] if res["kinds"] else None
        rows = res["rows"]
        if kind == "summary" and rows:
            # عمود «الالتزام» (تصميم 10.11.0): نسبة الحضور من أيام الدوام ناقص أثر التأخير، كشريط ملوّن
            heads = list(res["headers"]) + ["الالتزام"]; self.t.setColumnCount(len(heads)); self.t.setHorizontalHeaderLabels([two_line(th(h)) for h in heads])
            out = []
            for r in rows:
                pres, absn, latd = float(r[2] or 0), float(r[3] or 0), float(r[4] or 0)
                base = 100.0 * pres / (pres + absn) if pres + absn else 100.0
                out.append(tuple(r) + ("%d" % max(0, round(base - (100.0 * latd / pres * 0.25 if pres else 0))),))
            rows = out; self.t.setItemDelegateForColumn(len(heads) - 1, self._bar)
            self.t.horizontalHeader().setSectionResizeMode(len(heads) - 1, QHeaderView.Fixed); self.t.setColumnWidth(len(heads) - 1, 190)
        else:
            for c in range(self.t.columnCount()):
                self.t.setItemDelegateForColumn(c, self._plain)
        fill(self.t, rows, cl)
        if kind == "log" and res.get("ids"):                 # رقم البصمة بالخلية (حتى لو انرتّب الجدول)
            for i, pid in enumerate(res["ids"][:self.t.rowCount()]):
                it = self.t.item(i, 0)
                if it is not None:
                    it.setData(Qt.UserRole, (pid, str(rows[i][1])))
        if "الموظف" in [self.t.horizontalHeaderItem(c).text() for c in range(self.t.columnCount())]:
            self.t.horizontalHeader().setSectionResizeMode([self.t.horizontalHeaderItem(c).text() for c in range(self.t.columnCount())].index("الموظف"), QHeaderView.ResizeToContents)
        if kind == "log" and res.get("legend"):
            self.legend.setText(" &nbsp; ".join("<span style='color:%s'>■</span> %s" % (c, n) for n, c in res["legend"]))
        elif kind == "detail":
            self.legend.setText(" &nbsp; ".join("<span style='color:%s'>■</span> %s" % (c, T(n)) for c, n in (("#16a34a", "أخضر: بصمة يدوية كاملة"), ("#ca8a04", "أصفر: خروج يدوي"), ("#dc2626", "أحمر: بصمة يدوية وحيدة"))))
        else:
            self.legend.setText("")
        note = "%d موظف، %d سطر" % (res["count"], len(res["rows"]))
        if res["truncated"]:
            note += " عُرض آخر %d بصمة فقط، قصّر المدى" % attreport.LOG_LIMIT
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
        title = "%s، من %s إلى %s" % (dict((k, t) for k, t, _ in KINDS)[self.kind], a.isoformat(), b.isoformat())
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
