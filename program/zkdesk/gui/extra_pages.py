"""صفحات الميزات الإضافية: نهاية الخدمة، الإنذارات، العُهد، تقييم الأداء، الرسوم البيانية."""
import os
from datetime import date, timedelta
from PySide6.QtCore import QDate, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QTextDocument
from PySide6.QtWidgets import (QStyledItemDelegate, QAbstractItemView, QHeaderView, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QSpinBox, QTextBrowser, QVBoxLayout, QWidget)
from .. import attendance as A, fieldperms as FP, hrx
from . import pages
from .pages import Page, action_tile, ar, ask, card, dialog_header, fill, make_table, month_choices, rtl_form, say
from . import pdf, theme
from ..i18n import T, get_lang


def _date(d=None):
    w = QDateEdit(d or QDate.currentDate()); w.setCalendarPopup(True); w.setDisplayFormat("yyyy-MM-dd"); return w


def _emp_combo(repo):
    # 100.51.1: PickCombo — الموظف المكتوب هو اللي بينحسب/بيتطبع/بيتعتمد (كانت كتابة «سارة» تعتمد مخالصة أحمد وتوقفه)
    from .hr_pages import PickCombo
    c = PickCombo()
    for e in repo.emp_brief():                   # 100.39.1: قائمة خفيفة (بلا فك تشفير 123 عمود)
        c.addItem("%s · %s" % (e["code"], e["name"]), e["id"])
    c.setEditable(True); c.setInsertPolicy(QComboBox.NoInsert)
    c.completer().setFilterMode(Qt.MatchContains); c.completer().setCompletionMode(c.completer().CompletionMode.PopupCompletion)
    return c


def _picked(combo):
    """الموظف المختار فعلاً (None لو النص المكتوب لا يطابق أحداً)."""
    i = combo.findText(combo.currentText())
    return combo.itemData(i) if i >= 0 else None


# ------------------------------------------------------------------ نهاية الخدمة
class EndOfServicePage(Page):
    """المخالصة ونهاية الخدمة (تصميم 10.10.0): مكافأة نهاية الخدمة حسب قانون العمل الفلسطيني + المستحقات والاستقطاعات
    + قائمة إخلاء الطرف + طباعة نموذج المخالصة + اعتمادها (إيقاف الموظف، حذفه من أجهزة البصمة، فكّ ربط هاتفه)."""
    CHECKS = ("تسليم العهدة والأدوات", "تسليم بطاقة الدخول", "تسوية السلف والذمم", "تسليم ملفات العمل", "إغلاق الحسابات والصلاحيات")

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "المخالصة ونهاية الخدمة", "حساب تقديري حسب قانون العمل الفلسطيني رقم 7 لسنة 2000 (المادتان 42 و45)، راجع المحاسب أو المحامي قبل الصرف")
        self.h_years = pages.hero_stat(self, "سنوات الخدمة", "—"); self.h_eos = pages.hero_stat(self, "مكافأة نهاية الخدمة", "—")
        self.h_net = pages.hero_stat(self, "صافي المخالصة", "—")
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
        host = QWidget(); grid = QHBoxLayout(host); grid.setSpacing(14); scroll.setWidget(host); self.v.addWidget(scroll, 1)
        col1, col2 = QVBoxLayout(), QVBoxLayout(); grid.addLayout(col1, 1); grid.addLayout(col2, 1)

        def box(title):
            fr = QFrame(); fr.setObjectName("glassbar"); vv = QVBoxLayout(fr); vv.setContentsMargins(14, 12, 14, 12)
            t = QLabel(title); t.setStyleSheet("font-size:14px;font-weight:900;color:#1E3A8A"); vv.addWidget(t)
            f = rtl_form(QFormLayout()); vv.addLayout(f); return fr, f, vv

        def money():
            w = QDoubleSpinBox(); w.setRange(0, 10000000); w.setDecimals(2); w.valueChanged.connect(self.calc); return w
        b1, f1, _ = box("① الموظف وسبب الانتهاء")
        self.emp = _emp_combo(repo); self.hire = _date(); self.end = _date(); self.wage = money()
        self.reason = QComboBox()
        for k, t in hrx.END_REASONS:
            self.reason.addItem(t, k)
        self.notice = QSpinBox(); self.notice.setRange(0, 365); self.notice.setSuffix(" يوم")
        for lbl, w in (("الموظف", self.emp), ("تاريخ التعيين", self.hire), ("آخر يوم عمل", self.end), ("آخر أجر شهري (بدون الإضافي)", self.wage),
                       ("سبب الانتهاء", self.reason), ("فترة الإشعار", self.notice)):
            f1.addRow(lbl, w)
        col1.addWidget(b1)
        b2, f2, _ = box("② المستحقات")
        self.salary_days = QSpinBox(); self.salary_days.setRange(0, 62); self.salary_days.setSuffix(" يوم")
        self.leave_days = QDoubleSpinBox(); self.leave_days.setRange(0, 365); self.leave_days.setSuffix(" يوم")
        self.other_due = money()
        for w in (self.salary_days, self.leave_days):
            w.valueChanged.connect(self.calc)
        for lbl, w in (("أيام راتب غير مدفوعة", self.salary_days), ("رصيد إجازات غير مستعمل", self.leave_days), ("مستحقات أخرى", self.other_due)):
            f2.addRow(lbl, w)
        col1.addWidget(b2)
        b3, f3, _ = box("③ الاستقطاعات")
        self.loans = money(); self.custody = money(); self.other_ded = money()
        for lbl, w in (("سلف متبقية", self.loans), ("عهدة غير مسلّمة", self.custody), ("استقطاعات أخرى", self.other_ded)):
            f3.addRow(lbl, w)
        col1.addWidget(b3); col1.addStretch()
        b4, _, v4 = box("④ إخلاء الطرف")
        self.checks = []
        for t in self.CHECKS:
            c = QCheckBox(t); c.toggled.connect(self.calc); v4.addWidget(c); self.checks.append(c)
        col2.addWidget(b4)
        b5, _, v5 = box("⑤ ملخص المخالصة")
        self.summary = QLabel(); self.summary.setWordWrap(True); self.summary.setTextFormat(Qt.RichText); v5.addWidget(self.summary)
        self.note = QLabel(""); self.note.setWordWrap(True); self.note.setStyleSheet("color:#B45309;font-weight:700"); v5.addWidget(self.note)
        row = QHBoxLayout()
        row.addWidget(action_tile("طباعة المخالصة", self.on_print, "print", perm="export"))
        row.addWidget(action_tile("اعتماد المخالصة", self.on_approve, "shield", perm="employees.edit", primary=True)); row.addStretch()
        v5.addLayout(row); col2.addWidget(b5); col2.addStretch()
        # بطاقات قديمة (توافق مع الاختبارات والنسخ السابقة): سنوات، نسبة، مبلغ
        self.c = [card("—", t, "#2563EB") for t in ("سنوات الخدمة", "نسبة الاستحقاق", "المبلغ المستحق")]
        for c in self.c:
            c.hide()
        self.emp.currentIndexChanged.connect(self.load_emp); self.emp.lineEdit().editingFinished.connect(self.load_emp)
        for sig in (self.hire.dateChanged, self.reason.currentIndexChanged):
            sig.connect(self.calc)
        self.end.dateChanged.connect(self._end_changed)          # 100.39.1: باقي السلفة بيتبع شهر آخر يوم عمل
        self.res = {}; self._real = {}
        # 100.41.0: آخر أجر = «الراتب الأساسي»، والسلف المتبقية = «السلف»: مش «عرض» ← القيمة بتنحسب بس ما بتنعرض
        self._fw = {self.wage: ("base_salary", f1), self.loans: ("loans", f3)}
        self._apply_fields()
        self.load_emp()

    def _apply_fields(self):
        lv = pages.page_levels(self)
        for w, (fld, form) in self._fw.items():
            lvl = FP.level(lv, fld); locked = lvl < FP.VIEW
            w.setReadOnly(locked); w.setButtonSymbols(QDoubleSpinBox.NoButtons if locked else QDoubleSpinBox.UpDownArrows)
            w.setSpecialValueText(FP.MASKED if lvl == FP.MASK else (" " if locked else ""))
            try:
                form.setRowVisible(w, lvl != FP.HIDDEN)
            except AttributeError:                                # PySide6 قديم
                w.setVisible(lvl != FP.HIDDEN)
                lb = form.labelForField(w)
                if lb is not None:
                    lb.setVisible(lvl != FP.HIDDEN)

    def _put(self, w, value):
        """قيمة محسوبة من ملف الموظف: لو حقلها مش «عرض» بتنحفظ داخلياً والخانة بتضل •••• (أو مخفية)."""
        if w.isReadOnly():
            self._real[w] = float(value or 0); w.setValue(0)
        else:
            self._real.pop(w, None); w.setValue(float(value or 0))

    def _v(self, w):
        return self._real.get(w, w.value()) if w.isReadOnly() else w.value()

    def refresh(self):
        """الصفحة تُبنى مرة واحدة، فنعيد قراءة الموظفين عند كل فتح (قد يكونوا أُضيفوا بعدها)."""
        keep = self.emp.currentData(); self.emp.blockSignals(True); self.emp.clear()
        for e in self.repo.emp_brief():          # 100.39.1
            self.emp.addItem("%s · %s" % (e["code"], e["name"]), e["id"])
        self.emp.setCurrentIndex(max(self.emp.findData(keep), 0)); self.emp.blockSignals(False); self.load_emp()

    def _cur_emp(self):
        e = self.repo.employee(self.emp.currentData()) if self.emp.currentData() is not None else None   # 100.30.1: سجل واحد لا كل الموظفين
        return e if e and e.get("active") else None

    def load_emp(self, *_):
        e = self._cur_emp()
        new_id = e["id"] if e else None
        if new_id != getattr(self, "_loaded_id", None):
            # 100.51.1: موظف جديد = مخالصة جديدة — المبالغ اليدوية ومربعات إخلاء الطرف كانت تنتقل من الموظف السابق
            for w in (self.salary_days, self.leave_days, self.other_due, self.custody, self.other_ded):
                w.blockSignals(True); w.setValue(0); w.blockSignals(False)
            for c in self.checks:
                c.setChecked(False)
            self._loaded_id = new_id
        if e:
            d = QDate.fromString(e.get("hire_date") or "", "yyyy-MM-dd")
            self.hire.setDate(d if d.isValid() else QDate.currentDate())
            self._put(self.wage, float(e.get("base_salary") or 0) if e.get("salary_type") != "hourly" else 0)
            try:
                self._put(self.loans, self.repo.loan_remaining(e["id"], self.end.date().toString("yyyy-MM")))
            except Exception:
                self._put(self.loans, 0)
        self.calc()

    def _end_changed(self, *_):
        e = self._cur_emp()
        if e:
            try:
                self._put(self.loans, self.repo.loan_remaining(e["id"], self.end.date().toString("yyyy-MM")))
            except Exception:
                self._put(self.loans, 0)
        self.calc()

    def calc(self, *_):
        try:
            y, ratio, total = hrx.end_of_service(self.hire.date().toPython(), self.end.date().toPython(), self._v(self.wage), self.reason.currentData())
        except ValueError as ex:
            self.note.setText("%s" % ex); self.res = {}
            for c in self.c:
                c.big.setText("—")
            for h in (self.h_years, self.h_eos, self.h_net):
                h.big.setText("—")
            self.summary.setText("")
            return
        wage = self._v(self.wage); daily = wage / 30.0
        sal = round(daily * self.salary_days.value(), 2); leave = round(daily * self.leave_days.value(), 2)
        due = round(total + sal + leave + self.other_due.value(), 2)
        ded = round(self._v(self.loans) + self.custody.value() + self.other_ded.value(), 2)
        net = round(due - ded, 2)
        self.res = {"years": y, "ratio": ratio, "eos": total, "salary": sal, "leave": leave, "other_due": self.other_due.value(), "due": due,
                    "loans": self._v(self.loans), "custody": self.custody.value(), "other_ded": self.other_ded.value(), "ded": ded, "net": net}
        # 100.41.0: كل مبلغ محسوب من الأجر بيتبع حقل «الراتب الأساسي»، والاستقطاعات «السلف»، والصافي الثلاثة مع «الصافي»
        lv = pages.page_levels(self); W, L, N = ("base_salary",), ("loans",), ("base_salary", "loans", "net_pay")
        sh = lambda f, txt, hid="—": FP.agg(lv, f, txt, hid)
        for c, t in zip(self.c, ("%.2f" % y, "%d%%" % round(ratio * 100), sh(W, "%.2f" % total))):
            c.big.setText(t)
        self.h_years.big.setText("%.2f" % y); self.h_eos.big.setText(sh(W, "%.2f" % total)); self.h_net.big.setText(sh(N, "%.2f" % net))
        items = ((T("مكافأة نهاية الخدمة (%d%%)") % round(ratio * 100), "%.2f" % total, "#166534", W), (T("راتب الأيام غير المدفوعة"), "%.2f" % sal, "#166534", W),
                 (T("بدل رصيد الإجازات"), "%.2f" % leave, "#166534", W), (T("مستحقات أخرى"), "%.2f" % self.other_due.value(), "#166534", ()),
                 (T("إجمالي الاستقطاعات"), "− %.2f" % ded, "#B91C1C", L))
        rows = "".join("<tr><td style='padding:3px 8px'>%s</td><td style='padding:3px 8px;color:%s;font-weight:800' align='left'>%s</td></tr>" % (k, c, sh(f, v))
                       for k, v, c, f in items if FP.worst(lv, f) > FP.HIDDEN)
        self.summary.setText("<table width='100%%'>%s<tr><td style='padding:6px 8px;font-size:15px;font-weight:900'>%s</td>"
                             "<td align='left' style='padding:6px 8px;font-size:17px;font-weight:900;color:#1E3A8A'>%s</td></tr></table>" % (rows, T("الصافي المستحق"), sh(N, "%.2f" % net)))
        left = [c.text() for c in self.checks if not c.isChecked()]
        msg = T("لا تُستحق المكافأة قبل إتمام سنة. ") if y < 1 else (T("أدخل آخر أجر شهري. ") if not wage else "")
        if left:
            msg += T("بنود إخلاء طرف لم تُستكمل: %s") % (", " if get_lang() == "en" else "، ").join(left)
        self.note.setText(msg)

    def settlement_html(self):
        from . import pdf
        e = self._cur_emp() or {"name": "", "code": "", "job_title": ""}; r = self.res
        body = pdf.info([("الموظف", e["name"]), ("الرقم الوظيفي", e["code"]), ("المسمى", e.get("job_title", "")), ("سبب الانتهاء", self.reason.currentText()),
                         ("تاريخ التعيين", self.hire.date().toString("yyyy-MM-dd")), ("آخر يوم عمل", self.end.date().toString("yyyy-MM-dd")),
                         ("سنوات الخدمة", "%.2f" % r.get("years", 0)), ("فترة الإشعار", "%d يوم" % self.notice.value())], 4)
        items = [("مكافأة نهاية الخدمة", "%.2f" % r.get("eos", 0), ""), ("راتب أيام غير مدفوعة (%d)" % self.salary_days.value(), "%.2f" % r.get("salary", 0), ""),
                 ("بدل رصيد إجازات (%g يوم)" % self.leave_days.value(), "%.2f" % r.get("leave", 0), ""), ("مستحقات أخرى", "%.2f" % r.get("other_due", 0), ""),
                 ("سلف متبقية", "", "%.2f" % r.get("loans", 0)), ("عهدة غير مسلّمة", "", "%.2f" % r.get("custody", 0)), ("استقطاعات أخرى", "", "%.2f" % r.get("other_ded", 0)),
                 ("الإجمالي", "%.2f" % r.get("due", 0), "%.2f" % r.get("ded", 0))]
        body += pdf.table(["البند", "استحقاق", "استقطاع"], items, True) + pdf.highlight("صافي المخالصة", "%.2f" % r.get("net", 0))
        body += pdf.table(["بند إخلاء الطرف", "الحالة"], [(c.text(), "تم" if c.isChecked() else "—") for c in self.checks])
        body += ("<p style='margin-top:10px'>أُقرّ أنا الموقّع أدناه باستلامي كامل مستحقاتي المذكورة أعلاه، وأنه لم يعد لي أي حق أو مطالبة تجاه الشركة "
                 "عن فترة عملي لديها.</p>")
        body += pdf.signatures(["المحاسب", "المدير العام", "توقيع الموظف"])
        return pdf.page("نموذج مخالصة نهائية وإخلاء طرف", body, "")

    def on_print(self):
        if not self.res:
            return say(self, "تأكد من التواريخ أولاً", True)
        if not pages.doc_ok(self, ("base_salary", "loans", "net_pay")):     # 100.41.0: نموذج المخالصة مستند كامل
            return
        e = self._cur_emp()
        if not e:                                                # 100.51.1: كان يطبع نموذج فاضي بلا موظف
            return say(self, "اختر الموظف أولاً", True)
        if e["id"] != getattr(self, "_loaded_id", None):
            self.load_emp(); return say(self, "تغيّر الموظف: راجع أرقام المخالصة قبل الطباعة.", True)
        path, _ = QFileDialog.getSaveFileName(self, "نموذج المخالصة", "settlement_%s.pdf" % e["code"], "PDF (*.pdf)")
        if path:
            from . import pdf
            pdf.write(path, self.settlement_html()); self.log("طباعة مخالصة %s" % e["code"]); say(self, "تم الحفظ:\n" + path)

    def on_approve(self):
        e = self._cur_emp()
        if not e or not self.res:
            return say(self, "اختر الموظف وتأكد من التواريخ أولاً", True)
        if e["id"] != getattr(self, "_loaded_id", None):        # 100.51.1: الأرقام المعروضة لموظف تاني
            self.load_emp(); return say(self, "تغيّر الموظف: راجع أرقام المخالصة قبل الاعتماد.", True)
        if not self.need("employees.edit"):
            return
        try:                                                    # شهر المخالصة مقفل: اعتمادها يُخرج الموظف من كشف ذلك الشهر
            self.repo.guard_open_month(self.end.date().toString("yyyy-MM"), "اعتماد مخالصة آخر يوم عمل فيها")
        except ValueError as ex:
            return say(self, str(ex), True)
        left = [c.text() for c in self.checks if not c.isChecked()]
        warn = ("\nبنود إخلاء طرف لم تُستكمل: %s" % "، ".join(left)) if left else ""
        net_t = FP.agg(pages.page_levels(self), ("base_salary", "loans", "net_pay"), "%.2f" % self.res["net"], FP.MASKED)
        if not ask(self, "اعتماد مخالصة «%s» بصافي %s؟\nسيتم: إيقاف الموظف، حذفه من أجهزة البصمة، وفكّ ربط هاتفه بتطبيق الموظفين.%s" % (e["name"], net_t, warn)):
            return
        self.repo.add_settlement({"emp_id": e["id"], "code": e["code"], "name": e["name"], "date": self.end.date().toString("yyyy-MM-dd"),
                                  "reason": self.reason.currentData(), **{k: round(float(v), 2) for k, v in self.res.items()}})
        self.repo.update_employee(e["id"], active=0)
        self.repo.log_emp_edit(dict(e, active=e.get("active", 1)), {"active": 0}, self.username)
        phones = self.repo.unlink_mobile(e["id"])
        self.repo.audit(self.username, "اعتماد مخالصة %s بصافي %.2f" % (e["code"], self.res["net"]))
        devs = self.repo.devices()

        def work():
            from .. import zkdevice
            out = []
            for d in devs:
                try:
                    r = zkdevice.delete_users(d, [e]); out.append((d["name"], r.get("deleted", 0), ""))
                except Exception as ex:
                    out.append((d["name"], 0, str(ex)))
            return out

        def done(res, err):
            lines = ["اعتُمدت المخالصة وأُوقف الموظف.", "فُكّ ربط %d جهاز هاتف." % phones]
            for name, n, ex in (res or []):
                lines.append(("حُذف من «%s»" % name) if not ex else "تعذّر الحذف من «%s»: %s" % (name, ex))
            if err:
                lines.append("%s" % err)
            say(self, "\n".join(lines))
            w = self.window()
            if hasattr(w, "data_changed"):
                w.data_changed()
        pages.run_bg(self, work, done)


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
        p.setPen(QColor(theme.c("#C7D7FE", "line"))); p.setBrush(QColor(theme.c("#ffffff"))); p.drawRoundedRect(r, 12, 12)
        f = QFont(self.font()); f.setBold(True); p.setFont(f); p.setPen(QColor(theme.ink("#1E293B")))
        p.drawText(QRectF(r.x(), r.y() + 6, r.width(), 22), Qt.AlignCenter, T(self.title))
        if not self.data:
            p.drawText(r, Qt.AlignCenter, T("لا توجد بيانات")); return p.end()
        top = max(v for _, v in self.data) or 1
        w = (r.width() - 20) / len(self.data); base = r.bottom() - 34; h = base - r.y() - 52
        f.setBold(False); f.setPointSizeF(7.5); p.setFont(f)
        for i, (label, v) in enumerate(self.data):
            x = r.x() + 10 + i * w; bh = h * v / top
            p.setPen(Qt.NoPen); p.setBrush(self.color); p.drawRoundedRect(QRectF(x + w * .18, base - bh, w * .64, bh), 4, 4)
            p.setPen(QColor(theme.ink("#1E293B")))
            p.drawText(QRectF(x, base - bh - 16, w, 14), Qt.AlignCenter, "%g" % v)
            p.drawText(QRectF(x, base + 3, w, 28), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, label)
        p.end()


class ChartsPage(Page):
    """لوحة التحليلات — تصميم 10.11.0: مؤشرات السنة، منحنى شهري (حضور/تأخير/إضافي)، الأقسام، خريطة الشهر، ومؤشر الالتزام."""
    METRICS = (("نسبة الحضور", "att", "%"), ("التأخير", "late", " س"), ("العمل الإضافي", "ot", " س"))

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "لوحة التحليلات", "مرّر الماوس على أي نقطة لترى قيمتها")
        from . import analytics as an
        self.an = an
        top = QHBoxLayout(); top.setSpacing(8)
        self.m = QComboBox(); self.m.addItems(month_choices()); self.m.currentIndexChanged.connect(self.refresh)
        top.addWidget(QLabel("الشهر")); top.addWidget(self.m); top.addStretch()
        self._seg = []
        for i, (t, k, u) in enumerate(self.METRICS):
            b = QPushButton(t); b.setObjectName("seg"); b.setCheckable(True); b.setChecked(i == 0); b.setMinimumHeight(36)
            b.clicked.connect(lambda _=False, j=i: self._metric(j)); top.addWidget(b); self._seg.append(b)
        top.addWidget(action_tile("تصدير PDF", self.on_pdf, "print", perm="export"))
        self.v.addLayout(top)
        host = QWidget(); hv = QVBoxLayout(host); hv.setContentsMargins(0, 0, 0, 0); hv.setSpacing(14)
        krow = QHBoxLayout(); krow.setSpacing(12)
        self.k_att, self.k_late, self.k_ot, self.k_abs = (an.Kpi("نسبة الحضور", an.VIOLET), an.Kpi("ساعات التأخير", an.VIOLET),
                                                          an.Kpi("العمل الإضافي", an.VIOLET), an.Kpi("أيام الغياب", an.VIOLET))
        for k in (self.k_att, self.k_late, self.k_ot, self.k_abs):
            krow.addWidget(k)
        hv.addLayout(krow)
        self.c_line = an.card("نسبة الحضور شهرياً"); self.area = an.AreaChart(); self.c_line.body.addWidget(self.area); hv.addWidget(self.c_line)
        brow = QHBoxLayout(); brow.setSpacing(12)
        self.c_heat = an.card("خريطة حضور الشهر", "كل مربع يوم. كلما كان أغمق كان الحضور أعلى."); self.heat = an.Heatmap(); self.c_heat.body.addWidget(self.heat)
        self.c_dept = an.card("الحضور حسب القسم", "■ الشهر الماضي  ■ هذا الشهر"); self.deptb = an.DeptBars(); self.c_dept.body.addWidget(self.deptb); self.c_dept.body.addStretch()
        self.c_g = an.card("مؤشر الالتزام العام"); self.gauge = an.Gauge(); self.c_g.body.addWidget(self.gauge)
        self.g_txt = QLabel(); self.g_txt.setAlignment(Qt.AlignCenter); self.g_txt.setWordWrap(True); self.g_txt.setStyleSheet("font-size:11.5px;color:#475569"); self.c_g.body.addWidget(self.g_txt)
        self.c_g.body.addStretch()
        brow.addWidget(self.c_heat, 5); brow.addWidget(self.c_dept, 4); brow.addWidget(self.c_g, 3); hv.addLayout(brow)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(host); self.v.addWidget(sc, 1)
        # توافق: رسم الأيام القديم (بيانات daily تستعملها الاختبارات وتصدير PDF)
        self.daily = BarChart("عدد الحاضرين في كل يوم", "#2563EB"); self.daily.hide()
        self.series = {}

    def _metric(self, j):
        for i, b in enumerate(self._seg):
            b.setChecked(i == j)
        t, k, u = self.METRICS[j]
        if self.series:
            self.area.set(self.series["labels"], self.series[k], u)
        self.c_line.findChild(QLabel).setText(T("%s شهرياً") % T(t))

    def refresh(self):
        """يُحسب عند فتح الصفحة فقط (حساب سنة كاملة ثقيل) وبخيط خلفية."""
        if not self.m.count() or getattr(self, "_loading", False):
            return
        self._loading = True; self.m.setEnabled(False); month = self.m.currentText()
        repo = self.repo

        def stats(res):
            # الأيام التي مضت وكان فيها دوام فقط (بلا عطل ولا أيام قادمة) — حتى لا تنخفض النسبة بالشهر الجاري
            sched = sum(1 for x in res for r in x["rows"] if r["kind"] in ("present", "late", "absent", "incomplete"))
            pres = sum(1 for x in res for r in x["rows"] if r["kind"] in ("present", "late", "incomplete"))
            return {"att": 100.0 * pres / sched if sched else 0.0, "late": sum(x["s"]["late_min"] for x in res) / 60.0, "ot": sum(x["s"]["ot"] for x in res),
                    "abs": sum(x["s"]["absent"] for x in res), "late_days": sum(x["s"]["late_days"] for x in res), "present": pres}

        def work():
            y, mo = int(month[:4]), int(month[5:7])
            per, ctx = [], {}                         # 100.29.2: ctx = الورديات/الإجازات/الموظفون تُقرأ مرة لكل السنة
            # 100.37.2: كانت تحتفظ بصفوف كل الموظفين لكل يوم لكل أشهر السنة مع بعض (~170MB مع 500 موظف بديسمبر) —
            # هلق كل شهر يتلخّص ويُرمى، ويبقى بس الشهر الحالي والسابق (المطلوبين للخريطة والأقسام). نفس النتيجة.
            prev_res = cur = None
            for k in range(1, mo + 1):
                res = A.month_all(repo, "%04d-%02d" % (y, k), None, ctx=ctx); per.append(stats(res))
                prev_res, cur = cur, res
            if mo == 1:
                prev_res = A.month_all(repo, "%04d-12" % (y - 1), None, ctx=ctx)
            names = {d["id"]: d["name_ar"] for d in repo.departments()}

            def by_dept(res):
                out = {}
                for x in res or []:
                    n = names.get(x["emp"].get("dept_id"), "بلا قسم"); a = out.setdefault(n, [0, 0])
                    for r in x["rows"]:
                        if r["kind"] in ("present", "late", "absent", "incomplete"):
                            a[1] += 1; a[0] += r["kind"] != "absent"
                return {k: 100.0 * v[0] / v[1] if v[1] else 0 for k, v in out.items()}
            dn, dp = by_dept(cur), by_dept(prev_res)
            depts = sorted(((k, v, dp.get(k, 0)) for k, v in dn.items()), key=lambda t: -t[1])
            ndays = len(cur[0]["rows"]) if cur else 0; heat = []; daily = []
            for i in range(ndays):
                sched = [x["rows"][i] for x in cur if x["rows"][i]["kind"] not in ("off", "future")]
                here = sum(1 for r in sched if r["kind"] in ("present", "late", "offwork", "incomplete"))
                heat.append(100.0 * here / len(sched) if sched else None); daily.append((str(i + 1), here))
            first = date(y, mo, 1).weekday()          # الاثنين=0 … نحوّلها لبداية الأسبوع السبت
            return per, depts, heat, (first + 2) % 7, daily

        def done(res, err):
            self._loading = False; self.m.setEnabled(True)
            if err:
                return say(self, "تعذّر حساب التحليلات: %s" % err, True)
            per, depts, heat, first, daily = res
            an = self.an; labels = [an.month(i) for i in range(len(per))]
            self.series = {"labels": labels, "att": [x["att"] for x in per], "late": [x["late"] for x in per], "ot": [x["ot"] for x in per]}
            cur, prv = per[-1], (per[-2] if len(per) > 1 else per[-1])
            self.k_att.set("%.1f%%" % cur["att"], T("%s %.1f عن الشهر الماضي") % ("▲" if cur["att"] >= prv["att"] else "▼", abs(cur["att"] - prv["att"])), cur["att"] >= prv["att"], self.series["att"])
            self.k_late.set("%.1f" % cur["late"], T("%s %.1f س") % ("▼" if cur["late"] <= prv["late"] else "▲", abs(cur["late"] - prv["late"])), cur["late"] <= prv["late"], self.series["late"])
            self.k_ot.set(T("%g س") % round(cur["ot"]), T("%s %.0f س عن الشهر الماضي") % ("▲" if cur["ot"] >= prv["ot"] else "▼", abs(cur["ot"] - prv["ot"])), cur["ot"] <= prv["ot"], self.series["ot"])
            self.k_abs.set(str(cur["abs"]), T("%s %d أيام") % ("▼" if cur["abs"] <= prv["abs"] else "▲", abs(cur["abs"] - prv["abs"])), cur["abs"] <= prv["abs"], [x["abs"] for x in per])
            j = next((i for i, b in enumerate(self._seg) if b.isChecked()), 0); self._metric(j)
            avg = sum(self.series["att"]) / len(per)
            best = max(range(len(per)), key=lambda i: per[i]["att"])
            self.c_line.sub.setText(T("المتوسط %.1f%% · أفضل شهر: %s") % (avg, an.month(best)))
            self.deptb.set(depts); self.heat.set(first, heat); self.daily.set_data(daily)
            self.c_heat.findChild(QLabel).setText(T("خريطة حضور %s") % T(pages._month_title(self.m.currentText())))
            late_pen = 100.0 * cur["late_days"] / cur["present"] if cur["present"] else 0
            score = 0.7 * cur["att"] + 0.3 * max(0, 100 - late_pen)
            ps = 0.7 * prv["att"] + 0.3 * max(0, 100 - (100.0 * prv["late_days"] / prv["present"] if prv["present"] else 0))
            self.gauge.set(score)
            self.g_txt.setText(T("%s، %s من الشهر الماضي بـ %d نقاط\nيُحسب من الحضور والتأخير والغياب معاً") % (T(an.grade(score)), T("أعلى" if score >= ps else "أقل"), abs(round(score - ps))))
        pages.run_bg(self, work, done)

    def on_pdf(self):
        if not self.series or not self.need("export"):
            return
        heads = ["الشهر", "نسبة الحضور", "ساعات التأخير", "العمل الإضافي"]
        rows = [(m, "%.1f%%" % a, "%.1f" % l, "%.0f" % o) for m, a, l, o in zip(self.series["labels"], self.series["att"], self.series["late"], self.series["ot"])]
        pages.export_table(self, "لوحة التحليلات %s" % self.m.currentText()[:4], heads, rows, "analytics")


def _reload_emps(combo, repo):
    keep = combo.currentData(); combo.blockSignals(True); combo.clear()
    for e in repo.emp_brief():                   # 100.39.1
        combo.addItem("%s · %s" % (e["code"], e["name"]), e["id"])
    combo.setCurrentIndex(max(combo.findData(keep), 0)); combo.blockSignals(False)


# ------------------------------------------------------------------ ملفات الموظفين
class FilesPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "ملفات الموظفين", "عقود وهويات وشهادات: تُحفظ مشفّرة داخل قاعدة البيانات (حتى 5 ميجابايت للملف)")
        row = QHBoxLayout()
        row.addWidget(action_tile("إضافة ملف", self.on_add, "upload", perm="employees.edit", primary=True))
        row.addWidget(action_tile("حفظ نسخة", self.on_save, "download", perm="export"))
        row.addWidget(action_tile("حذف", self.on_del, "trash", perm="employees.edit")); row.addStretch(); self.v.addLayout(row)
        self.emp = _emp_combo(repo); self.emp.currentIndexChanged.connect(self.show_files); self.emp.lineEdit().editingFinished.connect(self.show_files); self.v.addWidget(self.emp)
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
    NEEDS = {"salary": ("base_salary",)}                          # 100.41.0: الحقول اللي الخطاب ما بيطلع بلاها

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الخطابات", "تعريف راتب، شهادة خبرة، إفادة عمل: معاينة ثم PDF أو طباعة")
        row = QHBoxLayout()
        row.addWidget(action_tile("حفظ PDF", self.pdf, "download", perm="export", primary=True))
        row.addWidget(action_tile("طباعة", self.print_, "print", perm="export")); row.addStretch(); self.v.addLayout(row)
        f = rtl_form(QFormLayout()); self.emp = _emp_combo(repo); self.kind = QComboBox()
        for k, t in hrx.LETTERS:
            self.kind.addItem(t, k)
        self.to = QLineEdit(); self.to.setPlaceholderText("مثال: بنك فلسطين (اتركه فارغاً: إلى من يهمه الأمر)")
        f.addRow("الموظف", self.emp); f.addRow("نوع الخطاب", self.kind); f.addRow("الجهة", self.to); self.v.addLayout(f)
        self.view = QTextBrowser(); self.view.setObjectName("paper"); self.v.addWidget(self.view, 1); self.html = ""
        # 100.37.1: الكتابة بخانة «الجهة» تعيد بناء الخطاب بعد توقّف قصير (مرة وحدة) بدل كل حرف
        self._deb = QTimer(self); self._deb.setSingleShot(True); self._deb.setInterval(250); self._deb.timeout.connect(self.build)
        self.emp.currentIndexChanged.connect(self.build); self.kind.currentIndexChanged.connect(self.build); self.to.textChanged.connect(self._deb.start)
        self.emp.lineEdit().editingFinished.connect(self.build)
        self.build()

    def refresh(self):
        _reload_emps(self.emp, self.repo); self.build()

    def build(self, *_):
        self.html = ""
        # 100.37.1: سطر الموظف المختار بس (كان يحمّل ويفك تشفير كل الموظفين مع كل حرف يُكتب)
        eid = self.emp.currentData(); e = None
        if eid is not None:
            e = self.repo.employee(eid) if hasattr(self.repo, "employee") else next((x for x in self.repo.employees() if x["id"] == eid), None)
            if e is not None and not e.get("active", 1):
                e = None                                         # مثل القديم: الموظفون النشطون فقط
        if not e:
            return self.view.setPlainText("اختر موظفاً")
        # 100.41.0: تعريف الراتب بيحتاج «الراتب الأساسي» ظاهر (وإلا ما بيطلع — نفس رسالة كشف الرواتب)، والهوية بتنشال لو مش «عرض»
        need = self.NEEDS.get(self.kind.currentData(), ())
        if not pages.doc_ok(self, need, quiet=True):
            return self.view.setPlainText(T(pages.DOC_BLOCKED) % T("، ").join(FP.missing(pages.page_levels(self), need)))
        e = dict(e)
        if not FP.can_view(pages.page_levels(self), "national_id"):
            e["national_id"] = ""
        try:
            self.html = hrx.letter_html(self.kind.currentData(), e, self.repo.setting("company_name", ""), self.to.text().strip())
        except ValueError as ex:
            return self.view.setPlainText(str(ex))
        from . import pdf
        self.html = pdf.letter(self.html)
        self.view.setHtml(self.html)

    def _doc(self):
        d = QTextDocument(); d.setHtml(self.html); return d

    def _flush(self):
        """100.37.1: لو في كتابة بخانة الجهة لسا ما انبنت — نبني الخطاب فوراً قبل الحفظ/الطباعة."""
        self._deb.stop(); self.build()          # 100.51.1: دايماً — الموظف المكتوب ممكن يكون تغيّر بلا اختيار من القائمة

    def pdf(self):
        self._flush()
        if not pages.doc_ok(self, self.NEEDS.get(self.kind.currentData(), ())):
            return
        if not self.html or not self.need("export"):
            return
        path, _ = QFileDialog.getSaveFileName(self, "حفظ الخطاب", "letter.pdf", "PDF (*.pdf)")
        if path:
            from . import pdf
            pdf.write(path, self.html)
            self.log("خطاب PDF"); say(self, "تم الحفظ:\n%s" % path)

    def print_(self):
        self._flush()
        if not pages.doc_ok(self, self.NEEDS.get(self.kind.currentData(), ())):
            return
        if not self.html or not self.need("export"):
            return
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        pr = QPrinter(QPrinter.HighResolution); pages.pick_printer(pr); dlg = QPrintDialog(pr, self)
        if dlg.exec() == QPrintDialog.Accepted:
            pdf.print_doc(self._doc(), pr); self.log("طباعة خطاب")


# ------------------------------------------------------------------ جدول الدوام الأسبوعي
SHIFT_TONES = (("#DBEAFE", "#1D4ED8", "#93C5FD"), ("#EDE9FE", "#6D28D9", "#C4B5FD"), ("#1E293B", "#FFFFFF", "#1E293B"),
               ("#CCFBF1", "#0F766E", "#5EEAD4"), ("#FEF3C7", "#B45309", "#FCD34D"), ("#FCE7F3", "#BE185D", "#F9A8D4"))
REST_T, LEAVE_T, HOL_T = ("#F8FAFC", "#64748B", "#CBD5E1"), ("#CCFBF1", "#0F766E", "#5EEAD4"), ("#EEF2FF", "#3730A3", "#A5B4FC")


class ScheduleCell(QStyledItemDelegate):
    """يرسم خانة الجدول كبطاقة ملوّنة: اسم الوردية ووقتها، أو راحة/إجازة/عطلة — تصميم 10.11.0."""
    def paint(self, p, opt, idx):
        d = idx.data(Qt.UserRole)
        if not isinstance(d, dict):
            return super().paint(p, opt, idx)
        from . import uikit, theme as _th
        p.save(); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(opt.rect).adjusted(4, 4, -4, -4)
        f = QFont(opt.font)
        if d.get("emp"):
            av = uikit.avatar(d["title"], d.get("i", 0), 17).pixmap(34, 34)
            p.drawPixmap(int(r.right() - 36), int(r.center().y() - 17), av)
            p.setPen(QColor("#E2E8F0" if _th.DARK else "#0B1B3F")); f.setBold(True); f.setPointSizeF(9.5); p.setFont(f)
            p.drawText(QRectF(r.left(), r.top() + 6, r.width() - 44, 22), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter, d["title"])
            p.setPen(QColor("#94A3B8" if _th.DARK else "#64748B")); f.setBold(False); f.setPointSizeF(8); p.setFont(f)
            p.drawText(QRectF(r.left(), r.top() + 28, r.width() - 44, 18), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter, T(d.get("sub", "")))
            p.restore(); return
        bg, fg, bd = d["tone"]
        if _th.DARK and d["tone"] is REST_T:            # 100.10.2: خلية «راحة» كانت بيضاء ساطعة بالوضع الليلي
            bg, fg, bd = "#1E293B", "#94A3B8", "#475569"
        pen = QPen(QColor(bd), 1, Qt.DashLine if d.get("dash") else Qt.SolidLine)
        if d.get("today"):
            pen = QPen(QColor("#2563EB"), 2.5)
        p.setPen(pen); p.setBrush(QColor(bg)); p.drawRoundedRect(r, 10, 10)
        f.setBold(True); f.setPointSizeF(9); p.setFont(f); p.setPen(QColor(fg))
        p.drawText(QRectF(r.left() + 8, r.top() + 6, r.width() - 16, 20), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter, T(d["title"]))
        f.setBold(False); f.setPointSizeF(8); p.setFont(f); c = QColor(fg); c.setAlpha(190); p.setPen(c)
        p.drawText(QRectF(r.left() + 8, r.top() + 26, r.width() - 16, 18), Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter, T(d.get("sub", "")))
        p.restore()


class SchedulePage(Page):
    """جدول الدوام الأسبوعي — تصميم 10.11.0: بطاقة ملوّنة لكل يوم (لون لكل وردية)، اليوم الحالي مُبرز، تنقّل بين الأسابيع، وعدد المجدولين لكل يوم."""
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "جدول الدوام الأسبوعي", "وردية كل موظف في كل يوم، مع الراحة والإجازات والعطل الرسمية")
        from . import uikit
        self.day = _date(); self.day.dateChanged.connect(self.refresh)
        prev = QPushButton("› السابق"); nxt = QPushButton("التالي ‹")
        self.week_lbl = QLabel(); self.week_lbl.setObjectName("herowk"); self.week_lbl.setAlignment(Qt.AlignCenter); self.week_lbl.setMinimumWidth(200)
        for b_, dlt in ((prev, -7), (nxt, 7)):
            b_.setObjectName("herobtn"); b_.setMinimumHeight(38); b_.clicked.connect(lambda _=False, k=dlt: self.day.setDate(self.day.date().addDays(k)))
        for w_ in (prev, self.week_lbl, nxt):
            self._head.layout().addWidget(w_)
        self._head.setStyleSheet("QPushButton#herobtn{background:rgba(255,255,255,.16);color:#fff;border:1px solid rgba(255,255,255,.4);border-radius:12px;padding:0 14px;font-weight:800}"
                                 "QLabel#herowk{background:#fff;color:#0B1B3F;border-radius:14px;padding:6px 14px;font-weight:900;font-size:14px}")
        filt = uikit.panel(); top = QHBoxLayout(); top.setSpacing(8)
        self.legend = QHBoxLayout(); self.legend.setSpacing(6); top.addLayout(self.legend); top.addStretch()
        top.addWidget(QLabel("أسبوع تاريخ")); top.addWidget(self.day)
        top.addWidget(pages.btn("طباعة", lambda: pages.print_table(self, "جدول الدوام", self.head, self.data), perm="export"))
        top.addWidget(pages.btn("Excel", lambda: pages.export_xlsx(self, "جدول الدوام", self.head, self.data, "schedule"), perm="export"))
        filt.body.addLayout(top); self.v.addWidget(filt); self.head, self.data = [], []
        tp = uikit.panel(margins=(10, 10, 10, 10))
        self.t = make_table(["الموظف"] + [""] * 7); tp.body.addWidget(self.t, 1); self.v.addWidget(tp, 1)
        self.t.setShowGrid(False); self.t.verticalHeader().setDefaultSectionSize(62); self.t.verticalHeader().hide()
        self.t.setItemDelegate(ScheduleCell(self.t)); self.t.setSelectionMode(QAbstractItemView.NoSelection)
        self.t.setStyleSheet("QTableWidget{background:transparent;border:none;alternate-background-color:transparent}QTableWidget::item{background:transparent}")
        self.t.setAlternatingRowColors(False)
        self.foot = QLabel(); self.foot.setStyleSheet("font-weight:800;color:#1D4ED8;font-size:12px"); tp.body.addWidget(self.foot)

    def refresh(self, *_):
        d = self.day.date().toPython()
        start = d - timedelta(days=(d.weekday() + 2) % 7)          # الأسبوع يبدأ السبت
        days = [start + timedelta(days=i) for i in range(7)]
        self.week_lbl.setText(T("الأسبوع  %s → %s") % (days[0].strftime("%d-%m"), days[-1].strftime("%d-%m-%Y")))
        shifts = {s["id"]: s for s in self.repo.shifts()}; dflt = next((s for s in shifts.values() if s["active"]), None)
        tone = {sid: SHIFT_TONES[i % len(SHIFT_TONES)] for i, sid in enumerate(sorted(shifts))}
        pats = {p["id"]: p for p in self.repo.patterns()}; hol = {h["day"]: h["name"] for h in self.repo.holidays()}; lm = self.repo.leave_map()
        depts = {x["id"]: x["name_ar"] for x in self.repo.departments()}
        self.head = ["الموظف"] + ["%s %s" % (A.DAYS_AR[x.weekday()], x.strftime("%m-%d")) for x in days]
        self.data, cells = [], []
        count = [0] * 7; today = date.today()
        for k, e in enumerate(self.repo.employees()):
            shift_of = A.resolver(e, shifts, pats, dflt); row = [e["name"]]
            own = shifts.get(e.get("shift_id")) or dflt or {}
            crow = [{"emp": True, "title": e["name"], "i": k, "sub": " · ".join(x for x in (depts.get(e.get("dept_id"), ""), "تناوب" if e.get("pattern_id") else own.get("name", "")) if x)}]
            for j, x in enumerate(days):
                iso, sh = x.isoformat(), shift_of(x)
                if iso in hol:
                    row.append("عطلة رسمية"); c = {"title": "عطلة رسمية", "sub": hol[iso], "tone": HOL_T}
                elif iso in lm.get(e["id"], {}):
                    lv = lm[e["id"]][iso]; row.append("إجازة"); c = {"title": "إجازة", "sub": str(lv[0]) if isinstance(lv, (tuple, list)) else "معتمدة", "tone": LEAVE_T}
                elif sh is None or A.is_weekend(x, sh):
                    row.append("راحة"); c = {"title": "عطلة أسبوعية" if sh is not None else "راحة", "sub": A.DAYS_AR[x.weekday()] if sh is not None else "تناوب", "tone": REST_T, "dash": True}
                else:
                    nm = sh.get("name") or "دوام خاص"            # 100.39.1: دوام خاص لكل يوم أو بلا ورديات معرّفة كان يوقّع الصفحة
                    row.append(nm); count[j] += 1
                    c = {"title": nm, "sub": "\u200e%s – %s\u200e" % (sh.get("start_t", ""), sh.get("end_t", "")), "tone": tone.get(sh.get("id"), SHIFT_TONES[0])}
                c["today"] = x == today; crow.append(c)
            self.data.append(row); cells.append(crow)
        self.t.setHorizontalHeaderLabels([T("الموظف")] + ["%s\n%s" % (T(A.DAYS_AR[x.weekday()]), x.strftime("%d-%m")) for x in days])
        fill(self.t, self.data, [None] * len(self.data))
        for i, crow in enumerate(cells):
            for j, c in enumerate(crow):
                it = self.t.item(i, j)
                if it:
                    it.setData(Qt.UserRole, c); it.setText("")
        hh = self.t.horizontalHeader(); hh.setMinimumHeight(50)
        for j in range(1, 8):
            hh.setSectionResizeMode(j, QHeaderView.Stretch)
        hh.setSectionResizeMode(0, QHeaderView.Fixed); self.t.setColumnWidth(0, 230)
        self.foot.setText(T("المجدولون للعمل:   ") + "   |   ".join(T("%s %d موظف") % (T(A.DAYS_AR[x.weekday()]), n) for x, n in zip(days, count)))
        while self.legend.count():
            w_ = self.legend.takeAt(0).widget()
            if w_:
                w_.deleteLater()
        for sid, sh in sorted(shifts.items()):
            bg, fg, bd = tone[sid]; l_ = QLabel(sh["name"]); l_.setStyleSheet("background:%s;color:%s;border:1px solid %s;border-radius:11px;padding:3px 12px;font-weight:800" % (bg, fg, bd)); self.legend.addWidget(l_)
        for t_, (bg, fg, bd) in (("راحة", REST_T), ("إجازة", LEAVE_T), ("عطلة رسمية", HOL_T)):
            l_ = QLabel(T(t_)); l_.setStyleSheet("background:%s;color:%s;border:1px dashed %s;border-radius:11px;padding:3px 12px;font-weight:800" % (bg, fg, bd)); self.legend.addWidget(l_)
