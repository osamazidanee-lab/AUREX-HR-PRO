"""صفحات الميزات الإضافية: نهاية الخدمة، الإنذارات، العُهد، تقييم الأداء، الرسوم البيانية."""
import os
from datetime import date, timedelta
from PySide6.QtCore import QDate, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPageSize, QPainter, QPdfWriter, QTextDocument
from PySide6.QtWidgets import (QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QScrollArea, QSpinBox, QTextBrowser, QVBoxLayout, QWidget)
from .. import attendance as A, hrx
from . import pages
from .pages import Page, action_tile, ar, ask, card, dialog_header, fill, make_table, month_choices, rtl_form, say


def _date(d=None):
    w = QDateEdit(d or QDate.currentDate()); w.setCalendarPopup(True); w.setDisplayFormat("yyyy-MM-dd"); return w


def _emp_combo(repo):
    c = QComboBox()
    for e in repo.employees():
        c.addItem("%s — %s" % (e["code"], e["name"]), e["id"])
    c.setEditable(True); c.setInsertPolicy(QComboBox.NoInsert)
    c.completer().setFilterMode(Qt.MatchContains); c.completer().setCompletionMode(c.completer().CompletionMode.PopupCompletion)
    return c


def _picked(combo):
    """الموظف المختار فعلاً (None لو النص المكتوب لا يطابق أحداً)."""
    i = combo.findText(combo.currentText())
    return combo.itemData(i) if i >= 0 else None


# ------------------------------------------------------------------ نهاية الخدمة
class EndOfServicePage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "مكافأة نهاية الخدمة", "حساب تقديري حسب قانون العمل الفلسطيني رقم 7 لسنة 2000 (المادتان 42 و45) — راجع المحاسب أو المحامي قبل الصرف")
        f = rtl_form(QFormLayout()); self.emp = _emp_combo(repo); self.hire = _date(); self.end = _date()
        self.wage = QDoubleSpinBox(); self.wage.setRange(0, 10000000); self.wage.setDecimals(2)
        self.reason = QComboBox()
        for k, t in hrx.END_REASONS:
            self.reason.addItem(t, k)
        for lbl, w in (("الموظف", self.emp), ("تاريخ التعيين", self.hire), ("تاريخ انتهاء الخدمة", self.end), ("آخر أجر شهري (بدون الإضافي)", self.wage), ("سبب الانتهاء", self.reason)):
            f.addRow(lbl, w)
        self.v.addLayout(f)
        row = QHBoxLayout(); self.c = [card("—", t, "#2563EB") for t in ("سنوات الخدمة", "نسبة الاستحقاق", "المبلغ المستحق")]
        for c in self.c:
            row.addWidget(c)
        self.v.addLayout(row); self.note = QLabel(""); self.note.setWordWrap(True); self.v.addWidget(self.note); self.v.addStretch()
        self.emp.currentIndexChanged.connect(self.load_emp)
        for sig in (self.hire.dateChanged, self.end.dateChanged, self.wage.valueChanged, self.reason.currentIndexChanged):
            sig.connect(self.calc)
        self.load_emp()

    def refresh(self):
        """الصفحة تُبنى مرة واحدة، فنعيد قراءة الموظفين عند كل فتح (قد يكونوا أُضيفوا بعدها)."""
        keep = self.emp.currentData(); self.emp.blockSignals(True); self.emp.clear()
        for e in self.repo.employees():
            self.emp.addItem("%s — %s" % (e["code"], e["name"]), e["id"])
        self.emp.setCurrentIndex(max(self.emp.findData(keep), 0)); self.emp.blockSignals(False); self.load_emp()

    def load_emp(self, *_):
        e = next((e for e in self.repo.employees() if e["id"] == self.emp.currentData()), None)
        if e:
            d = QDate.fromString(e.get("hire_date") or "", "yyyy-MM-dd")
            self.hire.setDate(d if d.isValid() else QDate.currentDate())
            self.wage.setValue(float(e.get("base_salary") or 0) if e.get("salary_type") != "hourly" else 0)
        self.calc()

    def calc(self, *_):
        try:
            y, ratio, total = hrx.end_of_service(self.hire.date().toPython(), self.end.date().toPython(), self.wage.value(), self.reason.currentData())
        except ValueError as ex:
            self.note.setText("⚠️ %s" % ex)
            for c in self.c:
                c.big.setText("—")
            return
        for c, t in zip(self.c, ("%.2f" % y, "%d%%" % round(ratio * 100), "%.2f" % total)):
            c.big.setText(t)
        self.note.setText("لا تُستحق المكافأة قبل إتمام سنة." if y < 1 else ("أدخل آخر أجر شهري." if not self.wage.value() else ""))


# ------------------------------------------------------------------ سجلات (إنذارات / عُهد / تقييم)
class RecordDialog(QDialog):
    def __init__(self, repo, cfg):
        super().__init__(); self.cfg = cfg; self.setWindowTitle(cfg["add"]); f = rtl_form(QFormLayout(self))
        f.addRow(dialog_header(cfg["add"], cfg["icon"], "#2563EB", "#DBEAFE"))
        self.emp = _emp_combo(repo); self.day = _date(); f.addRow("الموظف", self.emp); f.addRow("التاريخ", self.day)
        self.title = QComboBox(); self.title.setEditable(True); self.title.addItems(cfg["titles"]); f.addRow(cfg["heads"][0], self.title)
        self.scores = []
        for name in cfg.get("scores", ()):
            s = QSpinBox(); s.setRange(1, 5); s.setValue(3); self.scores.append((name, s)); f.addRow("%s (1-5)" % name, s)
        self.detail = QLineEdit(); f.addRow("ملاحظات", self.detail)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

    def vals(self):
        state = self.cfg.get("state", "")
        if self.scores:
            state = "%.1f / 5" % (sum(s.value() for _, s in self.scores) / float(len(self.scores)))
        return dict(day=self.day.date().toString("yyyy-MM-dd"), title=self.title.currentText(), detail=self.detail.text(), state=state)


CONFIGS = {
    "warnings": dict(page="الإنذارات والمخالفات", hint="سجل الإنذارات لكل موظف", add="إنذار جديد", icon="ban",
                     titles=["تنبيه شفوي", "إنذار أول", "إنذار ثانٍ", "إنذار نهائي", "مخالفة دوام"], heads=("النوع", "الحالة")),
    "custody": dict(page="العُهد", hint="ما استلمه الموظف من أجهزة ومفاتيح، وما أُعيد منها", add="تسليم عهدة", icon="key",
                    titles=["لابتوب", "هاتف", "مفاتيح", "بطاقة دخول", "سيارة"], heads=("العهدة", "الحالة"), state="مع الموظف"),
    "reviews": dict(page="تقييم الأداء", hint="تقييم دوري: الالتزام والأداء والتعاون", add="تقييم جديد", icon="check",
                    titles=["تقييم شهري", "تقييم ربع سنوي", "تقييم سنوي", "نهاية فترة التجربة"], heads=("الفترة", "النتيجة"), scores=("الالتزام", "الأداء", "التعاون")),
}


class RecordsPage(Page):
    def __init__(self, repo, lc, kind):
        cfg = CONFIGS[kind]; super().__init__(repo, lc, cfg["page"], cfg["hint"]); self.kind, self.cfg = kind, cfg
        row = QHBoxLayout()
        row.addWidget(action_tile(cfg["add"], self.on_add, "new", perm="employees.edit", primary=True))
        if kind == "custody":
            row.addWidget(action_tile("تم الإرجاع", self.on_return, "check", perm="employees.edit"))
        row.addWidget(action_tile("حذف", self.on_del, "trash", perm="employees.edit"))
        row.addWidget(action_tile("تصدير", self.on_export, "download", perm="export"))
        row.addStretch(); self.v.addLayout(row)
        self.head = ["التاريخ", "الرقم", "الموظف", cfg["heads"][0], cfg["heads"][1], "ملاحظات"]
        self.t = make_table(self.head); self.v.addWidget(self.t, 1); self.rows, self.data = [], []; self.refresh()

    def refresh(self):
        emps = {e["id"]: e for e in self.repo.employees(False)}
        self.rows = [r for r in hrx.records(self.repo, self.kind) if r["emp_id"] in emps]
        self.data = [(r["day"], emps[r["emp_id"]]["code"], emps[r["emp_id"]]["name"], r["title"], r["state"], r["detail"]) for r in self.rows]
        fill(self.t, self.data)

    def cur(self):
        i = self.t.currentRow(); return self.rows[i] if 0 <= i < len(self.rows) else None

    def on_add(self):
        if not self.need("employees.edit"):
            return
        d = RecordDialog(self.repo, self.cfg)
        if d.exec() != QDialog.Accepted:
            return
        eid = _picked(d.emp)
        if eid is None:
            return say(self, "اختر الموظف من القائمة.", True)
        try:
            hrx.add_record(self.repo, self.kind, eid, **d.vals())
        except ValueError as ex:
            return say(self, str(ex), True)
        self.log("%s" % self.cfg["add"]); self.refresh()

    def on_return(self):
        r = self.cur()
        if r and self.need("employees.edit"):
            hrx.set_state(self.repo, self.kind, r["id"], "أُعيدت %s" % date.today().isoformat()); self.log("إرجاع عهدة"); self.refresh()

    def on_del(self):
        r = self.cur()
        if r and self.need("employees.edit") and ask(self, "حذف السجل المحدد؟"):
            hrx.delete_record(self.repo, self.kind, r["id"]); self.log("حذف من «%s»" % self.cfg["page"]); self.refresh()

    def on_export(self):
        pages.export_table(self, self.cfg["page"], self.head, self.data, self.kind)


# ------------------------------------------------------------------ الرسوم البيانية
class BarChart(QWidget):
    def __init__(self, title, color):
        super().__init__(); self.title, self.color, self.data = title, QColor(color), []; self.setMinimumHeight(220)

    def set_data(self, data):
        self.data = data; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QColor("#C7D7FE")); p.setBrush(QColor("#ffffff")); p.drawRoundedRect(r, 12, 12)
        f = QFont(self.font()); f.setBold(True); p.setFont(f); p.setPen(QColor("#1E293B"))
        p.drawText(QRectF(r.x(), r.y() + 6, r.width(), 22), Qt.AlignCenter, self.title)
        if not self.data:
            p.drawText(r, Qt.AlignCenter, "لا توجد بيانات"); return p.end()
        top = max(v for _, v in self.data) or 1
        w = (r.width() - 20) / len(self.data); base = r.bottom() - 34; h = base - r.y() - 52
        f.setBold(False); f.setPointSizeF(7.5); p.setFont(f)
        for i, (label, v) in enumerate(self.data):
            x = r.x() + 10 + i * w; bh = h * v / top
            p.setPen(Qt.NoPen); p.setBrush(self.color); p.drawRoundedRect(QRectF(x + w * .18, base - bh, w * .64, bh), 4, 4)
            p.setPen(QColor("#1E293B"))
            p.drawText(QRectF(x, base - bh - 16, w, 14), Qt.AlignCenter, "%g" % v)
            p.drawText(QRectF(x, base + 3, w, 28), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, label)
        p.end()


class ChartsPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الرسوم البيانية", "نظرة شهرية على الحضور والتأخير")
        top = QHBoxLayout(); self.m = QComboBox(); self.m.addItems(month_choices()); self.m.currentIndexChanged.connect(self.refresh)
        top.addWidget(QLabel("الشهر")); top.addWidget(self.m); top.addStretch(); self.v.addLayout(top)
        self.daily = BarChart("عدد الحاضرين في كل يوم", "#2563EB"); self.dept = BarChart("أيام التأخير حسب القسم", "#F59E0B")
        self.top = BarChart("أكثر 10 موظفين تأخيراً (دقائق)", "#B42318")
        host = QWidget(); hv = QVBoxLayout(host)
        for c in (self.daily, self.dept, self.top):
            hv.addWidget(c)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(host); self.v.addWidget(sc, 1)

    def refresh(self):
        """يُحسب عند فتح الصفحة فقط (حساب شهر كامل ثقيل) وبخيط خلفية."""
        if not self.m.count() or getattr(self, "_loading", False):
            return
        self._loading = True; self.m.setEnabled(False); month = self.m.currentText()

        def work():
            y, mo = int(month[:4]), int(month[5:7])
            end = date(y + (mo == 12), mo % 12 + 1, 1)
            days = {}
            for p in self.repo.punches(month + "-01 00:00:00", end.isoformat() + " 00:00:00"):
                days.setdefault(p["ts"][8:10], set()).add(p["code"])
            res = A.month_all(self.repo, month, None)
            names = {d["id"]: d["name_ar"] for d in self.repo.departments()}
            by_dept = {}
            for x in res:
                n = names.get(x["emp"].get("dept_id"), "بلا قسم"); by_dept[n] = by_dept.get(n, 0) + x["s"]["late_days"]
            late = sorted(((x["emp"]["name"], x["s"]["late_min"]) for x in res if x["s"]["late_min"]), key=lambda t: -t[1])[:10]
            return [(k, len(v)) for k, v in sorted(days.items())], sorted(by_dept.items(), key=lambda t: -t[1])[:12], late

        def done(res, err):
            self._loading = False; self.m.setEnabled(True)
            if err:
                return say(self, "تعذّر حساب الرسوم: %s" % err, True)
            for chart, data in zip((self.daily, self.dept, self.top), res):
                chart.set_data(data)
        pages.run_bg(self, work, done)


def _reload_emps(combo, repo):
    keep = combo.currentData(); combo.blockSignals(True); combo.clear()
    for e in repo.employees():
        combo.addItem("%s — %s" % (e["code"], e["name"]), e["id"])
    combo.setCurrentIndex(max(combo.findData(keep), 0)); combo.blockSignals(False)


# ------------------------------------------------------------------ ملفات الموظفين
class FilesPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "ملفات الموظفين", "عقود وهويات وشهادات — تُحفظ مشفّرة داخل قاعدة البيانات (حتى 5 ميجابايت للملف)")
        row = QHBoxLayout()
        row.addWidget(action_tile("إضافة ملف", self.on_add, "upload", perm="employees.edit", primary=True))
        row.addWidget(action_tile("حفظ نسخة", self.on_save, "download", perm="export"))
        row.addWidget(action_tile("حذف", self.on_del, "trash", perm="employees.edit")); row.addStretch(); self.v.addLayout(row)
        self.emp = _emp_combo(repo); self.emp.currentIndexChanged.connect(self.show_files); self.v.addWidget(self.emp)
        self.t = make_table(["الملف", "الحجم (ك.ب)", "تاريخ الإضافة"]); self.v.addWidget(self.t, 1); self.rows = []; self.show_files()

    def refresh(self):
        _reload_emps(self.emp, self.repo); self.show_files()

    def show_files(self, *_):
        eid = self.emp.currentData(); self.rows = hrx.files(self.repo, eid) if eid else []
        fill(self.t, [(r["name"], max(1, r["size"] // 1024), r["created"]) for r in self.rows])

    def cur(self):
        i = self.t.currentRow(); return self.rows[i] if 0 <= i < len(self.rows) else None

    def on_add(self):
        eid = _picked(self.emp)
        if eid is None or not self.need("employees.edit"):
            return
        path, _ = QFileDialog.getOpenFileName(self, "اختر ملفاً")
        if not path:
            return
        try:
            if os.path.getsize(path) > hrx.MAX_FILE:
                raise ValueError("الحد الأقصى للملف 5 ميجابايت")
            with open(path, "rb") as f:
                hrx.add_file(self.repo, eid, os.path.basename(path), f.read())
        except (OSError, ValueError) as ex:
            return say(self, str(ex), True)
        self.log("إضافة ملف لموظف"); self.show_files()

    def on_save(self):
        r = self.cur()
        if not r or not self.need("export"):
            return
        path, _ = QFileDialog.getSaveFileName(self, "حفظ نسخة", os.path.basename(r["name"]))
        if not path:
            return
        try:
            with open(path, "wb") as f:
                f.write(hrx.file_content(self.repo, r["id"]))
        except OSError as ex:
            return say(self, str(ex), True)
        self.log("حفظ نسخة من ملف موظف"); say(self, "تم الحفظ:\n%s" % path)

    def on_del(self):
        r = self.cur()
        if r and self.need("employees.edit") and ask(self, "حذف الملف «%s»؟" % r["name"]):
            hrx.delete_file(self.repo, r["id"]); self.log("حذف ملف موظف"); self.show_files()


# ------------------------------------------------------------------ الخطابات
class LettersPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الخطابات", "تعريف راتب، شهادة خبرة، إفادة عمل — معاينة ثم PDF أو طباعة")
        row = QHBoxLayout()
        row.addWidget(action_tile("حفظ PDF", self.pdf, "download", perm="export", primary=True))
        row.addWidget(action_tile("طباعة", self.print_, "print", perm="export")); row.addStretch(); self.v.addLayout(row)
        f = rtl_form(QFormLayout()); self.emp = _emp_combo(repo); self.kind = QComboBox()
        for k, t in hrx.LETTERS:
            self.kind.addItem(t, k)
        self.to = QLineEdit(); self.to.setPlaceholderText("مثال: بنك فلسطين (اتركه فارغاً: إلى من يهمه الأمر)")
        f.addRow("الموظف", self.emp); f.addRow("نوع الخطاب", self.kind); f.addRow("الجهة", self.to); self.v.addLayout(f)
        self.view = QTextBrowser(); self.v.addWidget(self.view, 1); self.html = ""
        self.emp.currentIndexChanged.connect(self.build); self.kind.currentIndexChanged.connect(self.build); self.to.textChanged.connect(self.build)
        self.build()

    def refresh(self):
        _reload_emps(self.emp, self.repo); self.build()

    def build(self, *_):
        self.html = ""
        e = next((e for e in self.repo.employees() if e["id"] == self.emp.currentData()), None)
        if not e:
            return self.view.setPlainText("اختر موظفاً")
        try:
            self.html = hrx.letter_html(self.kind.currentData(), e, self.repo.setting("company_name", ""), self.to.text().strip())
        except ValueError as ex:
            return self.view.setPlainText(str(ex))
        from . import pdf
        self.html = pdf.ltr(self.html).replace("<h2 align='center'>%s</h2>" % __import__("html").escape(self.repo.setting("company_name", "") or ""), pdf.header(pdf.company()), 1)
        self.view.setHtml(self.html)

    def _doc(self):
        d = QTextDocument(); d.setHtml(self.html); return d

    def pdf(self):
        if not self.html or not self.need("export"):
            return
        path, _ = QFileDialog.getSaveFileName(self, "حفظ الخطاب", "letter.pdf", "PDF (*.pdf)")
        if path:
            w = QPdfWriter(path); w.setPageSize(QPageSize(QPageSize.A4)); self._doc().print_(w)
            self.log("خطاب PDF"); say(self, "تم الحفظ:\n%s" % path)

    def print_(self):
        if not self.html or not self.need("export"):
            return
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        pr = QPrinter(QPrinter.HighResolution); dlg = QPrintDialog(pr, self)
        if dlg.exec() == QPrintDialog.Accepted:
            self._doc().print_(pr); self.log("طباعة خطاب")


# ------------------------------------------------------------------ جدول الدوام الأسبوعي
class SchedulePage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "جدول الدوام الأسبوعي", "وردية كل موظف في كل يوم، مع العطل والإجازات المعتمدة")
        top = QHBoxLayout(); self.day = _date(); self.day.dateChanged.connect(self.refresh)
        top.addWidget(QLabel("أسبوع تاريخ")); top.addWidget(self.day); top.addStretch()
        top.addWidget(pages.btn("🖨 طباعة", lambda: pages.print_table(self, "جدول الدوام", self.head, self.data), perm="export"))
        top.addWidget(pages.btn("📊 Excel", lambda: pages.export_xlsx(self, "جدول الدوام", self.head, self.data, "schedule"), perm="export"))
        self.v.addLayout(top); self.head, self.data = [], []
        self.t = make_table(["الموظف"] + [""] * 7); self.v.addWidget(self.t, 1)

    def refresh(self, *_):
        d = self.day.date().toPython()
        start = d - timedelta(days=(d.weekday() + 2) % 7)          # الأسبوع يبدأ السبت
        days = [start + timedelta(days=i) for i in range(7)]
        shifts = {s["id"]: s for s in self.repo.shifts()}; dflt = next((s for s in shifts.values() if s["active"]), None)
        pats = {p["id"]: p for p in self.repo.patterns()}; hol = {h["day"]: h["name"] for h in self.repo.holidays()}; lm = self.repo.leave_map()
        self.head = ["الموظف"] + ["%s %s" % (A.DAYS_AR[x.weekday()], x.strftime("%m-%d")) for x in days]
        self.data, colors = [], []
        for e in self.repo.employees():
            shift_of = A.resolver(e, shifts, pats, dflt); row = [e["name"]]
            for x in days:
                iso, sh = x.isoformat(), shift_of(x)
                if iso in hol:
                    row.append("عطلة رسمية")
                elif iso in lm.get(e["id"], {}):
                    row.append("إجازة")
                elif sh is None or A.is_weekend(x, sh):
                    row.append("راحة")
                else:
                    row.append(sh["name"])
            self.data.append(row); colors.append(None)
        self.t.setHorizontalHeaderLabels(self.head); fill(self.t, self.data, colors)
        tint = {"راحة": "#E5E9EE", "إجازة": "#D1FAE5", "عطلة رسمية": "#FEF3C7"}
        for i, row in enumerate(self.data):
            for j, v in enumerate(row[1:], 1):
                if v in tint:
                    self.t.item(i, j).setBackground(QColor(tint[v]))
