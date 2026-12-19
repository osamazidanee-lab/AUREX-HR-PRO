"""الموارد البشرية والإدارة: الإجازات، السلف، المكافآت/الخصومات/الإضافي، المستخدمون والصلاحيات، سجل التدقيق، قواعد الرواتب."""
from datetime import date, datetime
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QCheckBox, QHeaderView, QPushButton, QComboBox, QCompleter, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QFrame, QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QScrollArea, QSpinBox, QVBoxLayout, QWidget)
from .. import attendance as A, fieldperms as FP, hrx, perms
from . import theme
from .pages import (Page, ar, ask, dialog_header, export_table, fill, fit_window, guard_rows, icon_btn, make_table, month_choices, page_levels, run_bg,
                    rtl_form, say, table_fields)
from ..i18n import T

KIND_AR = {"annual": "سنوية", "sick": "مرضية", "emergency": "طارئة", "unpaid": "بدون راتب", "other": "أخرى"}
STATUS_AR = {"pending": "بانتظار الاعتماد", "approved": "معتمدة", "rejected": "مرفوضة"}
STATUS_COL = {"pending": "#ca8a04", "approved": "#16a34a", "rejected": "#dc2626"}


SEARCH_ROLE = Qt.UserRole + 100  # نص بحث مركَّب (الاسم + الرقم + الهاتف) مخفي عن العرض، يُستخدم فقط لمطابقة الإكمال التلقائي


class PickCombo(QComboBox):
    """100.51.1: قائمة قابلة للكتابة؛ currentData() ترجع العنصر المطابق للنص المكتوب فعلاً — لا الاختيار السابق.
    كانت كتابة «5» أو اسم ثم الحفظ بدون اختيار من القائمة تحفظ الإجازة/السلفة/الخصم على الموظف الأول."""
    def currentData(self, role=Qt.UserRole):
        if role != Qt.UserRole or not self.isEditable():
            return super().currentData(role)
        t = self.currentText().strip()
        if not t:
            return None
        i = self.findText(t, Qt.MatchFixedString)
        if i >= 0:
            return self.itemData(i)
        low = t.lower()
        exact = [k for k in range(self.count()) if self.itemData(k) is not None and self.itemText(k).split(" · ")[0].strip().lower() == low]
        if len(exact) == 1:
            return self.itemData(exact[0])
        hits = [k for k in range(self.count()) if self.itemData(k) is not None
                and low in ("%s %s" % (self.itemText(k), self.itemData(k, SEARCH_ROLE) or "")).lower()]
        return self.itemData(hits[0]) if len(hits) == 1 else None


def emp_combo(repo, allow_all=False, active_only=True):
    """قائمة اختيار موظف قابلة للبحث بالاسم أو الرقم أو رقم الهاتف أثناء الكتابة — طلب المستخدم: نفس
    البحث الموجود بفهرس الموظفين يكون متاحاً بكل الأقسام (الإجازات، السلف، المكافآت والخصومات، ...)."""
    c = PickCombo(); c.setEditable(True); c.setInsertPolicy(QComboBox.NoInsert)
    if allow_all:
        c.addItem("كل الموظفين", None)
    ph = FP.can_view(FP.of(repo), "phone")                 # 100.41.0: ما بندوّر بهاتف مش ظاهر للمستخدم
    for e in repo.employees(active_only=active_only):
        c.addItem("%s · %s" % (e["code"], e["name"]), e["id"])
        c.setItemData(c.count() - 1, " ".join((e["code"], e["name"], e.get("name_en", ""), e.get("phone", "") if ph else "")), SEARCH_ROLE)
    cpl = QCompleter(c.model(), c)
    cpl.setCompletionRole(SEARCH_ROLE); cpl.setFilterMode(Qt.MatchContains); cpl.setCaseSensitivity(Qt.CaseInsensitive)
    c.setCompleter(cpl)
    return c


def date_edit(d=None):
    w = QDateEdit(d or QDate.currentDate()); w.setCalendarPopup(True); w.setDisplayFormat("yyyy-MM-dd"); return w


# ------------------------------------------------------------------ الإجازات
class LeaveDialog(QDialog):
    def __init__(self, repo, can_approve):
        super().__init__(); self.repo = repo; self.setWindowTitle(T("إجازة جديدة")); fit_window(self, 420, 360, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(dialog_header(T("إجازة جديدة"), "leave", "#14b8a6", "#22c55e"))
        body = QWidget(); bv = QVBoxLayout(body); bv.setContentsMargins(16, 14, 16, 14); v.addWidget(body, 1)
        f = rtl_form(QFormLayout()); bv.addLayout(f)
        self.emp = emp_combo(repo); self.kind = QComboBox(); [self.kind.addItem(v, k) for k, v in KIND_AR.items()]
        self.a, self.b = date_edit(), date_edit(); self.note = QLineEdit(); self.ok = QCheckBox("اعتماد مباشر"); self.ok.setChecked(can_approve); self.ok.setEnabled(can_approve)
        self.info = QLabel(""); self.info.setObjectName("hint")
        for l, w in (("الموظف", self.emp), ("النوع", self.kind), ("من", self.a), ("إلى", self.b), ("ملاحظة", self.note), ("", self.ok), ("", self.info)):
            f.addRow(l, w)
        for w in (self.emp, self.kind):
            w.currentIndexChanged.connect(self.upd)
        self.upd()
        from . import hrplus
        hrplus.add_multi_button(self, self.emp, bv)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.save); bb.rejected.connect(self.reject); bv.addWidget(bb)

    def upd(self):
        if self.emp.currentData() and self.kind.currentData() == "annual":
            ent, used, left = self.repo.annual_balance(self.emp.currentData(), date.today().year); self.info.setText("رصيد السنوية لهذا العام: %g من %g (المستخدم %g)" % (left, ent, used))
        else:
            self.info.setText("")

    def save(self):
        if self.emp.currentData() is None:
            return say(self, "لا يوجد موظفون", True)
        bad = []
        for eid in (self.multi or [self.emp.currentData()]):
            try:
                self.repo.add_leave(eid, self.kind.currentData(), self.a.date().toString("yyyy-MM-dd"), self.b.date().toString("yyyy-MM-dd"), self.note.text().strip(),
                                    "approved" if self.ok.isChecked() else "pending")
            except ValueError as e:
                bad.append(str(e))
        if bad and not self.multi:
            return say(self, bad[0], True)
        if bad:
            say(self, T("تعذّر %d من %d: %s") % (len(bad), len(self.multi), bad[0]), True)
        self.accept()


class LeavesPage(Page):
    HEAD = ["الموظف", "النوع", "من", "إلى", "الأيام", "الحالة", "ملاحظة"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الإجازات", "طلبات الإجازة واعتمادها: المعتمدة لا تُحسب غياباً، وبدون الراتب تُخصم للشهري")
        top = QHBoxLayout(); self.e = emp_combo(repo, True); self.e.currentIndexChanged.connect(self.refresh); top.addWidget(QLabel("الموظف")); top.addWidget(self.e, 1)
        self.bal = QLabel(""); self.bal.setObjectName("hint"); top.addWidget(self.bal); self.v.addLayout(top)
        self.t = make_table(self.HEAD); self.t.setProperty("empty_text", "لا توجد إجازات في هذه الفترة."); self.v.addWidget(self.t, 1)
        r = QHBoxLayout()
        for text, fn, ic, c1, c2, pm in (
                ("إجازة جديدة", self.add, "new", "#2563EB", "#2563EB", "leaves"),
                ("اعتماد", self.approve, "check", "#16a34a", "#22c55e", "leaves.approve"),
                ("رفض", self.reject, "ban", "#dc2626", "#ef4444", "leaves.approve"),
                ("حذف", self.rm, "trash", "#ef4444", "#dc2626", "leaves.approve")):
            r.addWidget(icon_btn(text, fn, ic, c1, c2, perm=pm))
        r.addWidget(icon_btn("تصدير Excel", self.export, "download", "#10b981", "#0ea5e9", perm="leaves")); r.addStretch(); self.v.addLayout(r); self.rows = []; self.refresh()

    def export(self):
        names = self.repo.employee_names(False)
        rows = [(names.get(l["emp_id"], "؟"), KIND_AR.get(l["kind"], l["kind"]), l["start_d"], l["end_d"], l["days"], STATUS_AR.get(l["status"], l["status"]), l["note"]) for l in self.rows]
        export_table(self, "الإجازات", self.HEAD, rows, "leaves")

    def refresh(self):
        eid = self.e.currentData(); names = self.repo.employee_names(False)
        self.rows = self.repo.leaves(eid)
        fill(self.t, [(names.get(l["emp_id"], "؟"), KIND_AR.get(l["kind"], l["kind"]), l["start_d"], l["end_d"], l["days"], STATUS_AR.get(l["status"], l["status"]), l["note"]) for l in self.rows],
             [STATUS_COL.get(l["status"]) for l in self.rows])
        if eid:
            ent, used, left = self.repo.annual_balance(eid, date.today().year); self.bal.setText("رصيد السنوية %d: %g متبقٍ من %g" % (date.today().year, left, ent))
        else:
            self.bal.setText("")

    def cur(self):
        i = self.t.currentRow(); return self.rows[i] if 0 <= i < len(self.rows) else None

    def add(self):
        if self.need("leaves") and LeaveDialog(self.repo, self.can("leaves.approve")).exec() == QDialog.Accepted:
            self.log("تسجيل إجازة"); self.refresh()

    def _set(self, st):
        l = self.cur()
        if l and self.need("leaves.approve"):
            try:
                self.repo.set_leave_status(l["id"], st, self.username)
            except ValueError as ex:
                return say(self, str(ex), True)
            self.log("%s إجازة #%d" % (STATUS_AR[st], l["id"])); self.refresh()

    def approve(self):
        self._set("approved")

    def reject(self):
        self._set("rejected")

    def rm(self):
        l = self.cur()
        if l and self.need("leaves.approve") and ask(self, T("حذف إجازة «%s» من %s إلى %s؟") % (self.repo.employee_names(False).get(l["emp_id"], "؟"), l["start_d"], l["end_d"])):
            try:
                self.repo.delete_leave(l["id"], self.username)
            except ValueError as ex:
                return say(self, str(ex), True)
            self.log("حذف إجازة #%d" % l["id"]); self.refresh()


# ------------------------------------------------------------------ السلف
class LoanDialog(QDialog):
    def __init__(self, repo, emp_id=None, limit=0.0):
        super().__init__(); self.repo, self.limit = repo, limit; self.setWindowTitle(T("سلفة / قرض")); fit_window(self, 400, 320, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(dialog_header(T("سلفة / قرض"), "wallet", "#f59e0b", "#ef4444"))
        body = QWidget(); bv = QVBoxLayout(body); bv.setContentsMargins(16, 14, 16, 14); v.addWidget(body, 1)
        f = rtl_form(QFormLayout()); bv.addLayout(f)
        self.emp = emp_combo(repo)
        if emp_id is not None:
            # فتح من بطاقة الموظف مباشرة (زر "➕ سلفة جديدة") — الموظف محدَّد مسبقاً وثابت
            i = self.emp.findData(emp_id)
            if i >= 0:
                self.emp.setCurrentIndex(i)
            self.emp.setEnabled(False)
        self.amount, self.inst = QDoubleSpinBox(), QDoubleSpinBox()
        for w in (self.amount, self.inst):
            w.setMaximum(10 ** 7); w.setDecimals(2)
        self.m = QComboBox(); t0 = date.today().replace(day=1); ms = []
        for k in range(-2, 4):
            y, mo = t0.year + (t0.month - 1 + k) // 12, (t0.month - 1 + k) % 12 + 1; ms.append("%04d-%02d" % (y, mo))
        self.m.addItems(ms); self.m.setCurrentIndex(2)
        self.note = QLineEdit(); self.calc = QLabel(""); self.calc.setObjectName("hint")
        for l, w in (("الموظف", self.emp), ("المبلغ", self.amount), ("القسط الشهري", self.inst), ("أول شهر للخصم", self.m), ("ملاحظة", self.note), ("", self.calc)):
            f.addRow(l, w)
        for w in (self.amount, self.inst):
            w.valueChanged.connect(self.upd)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.save); bb.rejected.connect(self.reject); bv.addWidget(bb)

    def upd(self):
        if self.inst.value() > 0:
            n = -(-self.amount.value() // self.inst.value()); self.calc.setText("تُسدَّد خلال %d شهر" % n)

    def save(self):
        if self.emp.currentData() is None:
            return say(self, "لا يوجد موظفون", True)
        if self.limit and self.amount.value() > self.limit:
            from .. import finrules
            return say(self, finrules.limit_msg(self.repo, self.limit), True)
        try:                                              # 100.41.0: أقصى قسط كنسبة من الراتب («النظام المالي»)
            from .. import finrules
            msg = finrules.loan_check(self.repo, self.repo.employee(self.emp.currentData()), self.inst.value())
        except Exception:
            msg = ""
        if msg and not FP.can_view(FP.of(self.repo), "base_salary"):      # 100.41.0: الرسالة فيها الحد المحسوب من الراتب
            msg = T("القسط الشهري أكبر من الحد المسموح من راتب الموظف.")
        if msg:
            return say(self, msg, True)
        try:
            self.repo.add_loan(self.emp.currentData(), self.amount.value(), self.inst.value(), self.m.currentText(), self.note.text().strip())
        except ValueError as e:
            return say(self, str(e), True)
        self.accept()


class LoansPage(Page):
    HEAD = ["الموظف", "المبلغ", "القسط", "أول شهر", "المسدّد", "المتبقي", "الحالة", "ملاحظة"]
    # 100.41.0: مبالغ السلف بتتبع حقل «السلف والأقساط» (العمود المخفي بيختفي، والمقنّع ••••، وبالتصدير كمان)
    FIELD_HEADERS = {"المبلغ": "loans", "القسط": "loans", "المسدّد": "loans", "المتبقي": "loans"}
    MONEY_COLS = {1: "loans", 2: "loans", 4: "loans", 5: "loans"}

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "السلف والقروض", "تُخصم الأقساط تلقائياً من كشف الرواتب كل شهر حتى السداد")
        self.t = make_table(self.HEAD); self.t.setProperty("empty_text", "لا توجد سلف مسجّلة."); self.v.addWidget(self.t, 1); r = QHBoxLayout()
        for text, fn, ic, c1, c2 in (
                ("سلفة جديدة", self.add, "new", "#2563EB", "#2563EB"),
                ("إيقاف / استئناف", self.toggle, "power", "#55636F", "#1B3D5C"),
                ("حذف", self.rm, "trash", "#ef4444", "#dc2626")):
            r.addWidget(icon_btn(text, fn, ic, c1, c2, perm="loans"))
        r.addWidget(icon_btn("طلبات الجوال", self.requests, "phone", "", "", perm="loans"))
        r.addWidget(icon_btn("تصدير Excel", self.export, "download", "#10b981", "#0ea5e9", perm="loans")); r.addStretch(); self.v.addLayout(r); self.rows = []; self._disp = []; self.refresh()

    def requests(self):
        if self.need("loans"):
            from . import more
            more.loan_requests_dialog(self, self.repo, getattr(self, "username", ""), self.refresh, lambda: self.need_act("approve")).exec()

    def export(self):
        export_table(self, "السلف والقروض", self.HEAD, self._disp, "loans")

    def refresh(self):
        names = self.repo.employee_names(False); self.rows = self.repo.loans(); now = date.today().strftime("%Y-%m"); out = []
        for l in self.rows:
            paid = self.repo.loan_paid(l, now)              # 100.37.1: الموقوفة ما بتنحسب مسدّدة بعد الإيقاف
            left = max(0.0, l["amount"] - paid)
            out.append((names.get(l["emp_id"], "؟"), "%.2f" % l["amount"], "%.2f" % l["installment"], l["start_month"], "%.2f" % paid, "%.2f" % left, "موقوفة" if l["stopped"] else ("مسدّدة" if left <= 0 else "جارية"), l["note"]))
        fill(self.t, out); self._disp = out; table_fields(self, self.t, self.MONEY_COLS)

    def cur(self):
        i = self.t.currentRow(); return self.rows[i] if 0 <= i < len(self.rows) else None

    def _loans_ok(self):
        if FP.can_view(page_levels(self), "loans"):
            return True
        say(self, T("حقل «%s» غير ظاهر لك، فلا يمكنك تسجيل مبالغه. اطلب من مدير النظام صلاحية «عرض» لهذا الحقل.") % T(FP.LABEL["loans"]), True)
        return False

    def add(self):
        if self.need("loans") and self._loans_ok() and LoanDialog(self.repo, limit=self.max_amount).exec() == QDialog.Accepted:
            self.log("إضافة سلفة"); self.refresh()

    def toggle(self):
        l = self.cur()
        if l and self.need("loans"):
            try:
                self.repo.stop_loan(l["id"], not l["stopped"])
            except ValueError as ex:
                return say(self, str(ex), True)
            self.log("إيقاف/استئناف سلفة #%d" % l["id"]); self.refresh()

    def rm(self):
        l = self.cur()
        if l and self.need("loans") and ask(self, T("حذف سلفة الموظف «%s» نهائياً؟") % self.repo.employee_names(False).get(l["emp_id"], "؟")):
            try:
                self.repo.delete_loan(l["id"])
            except ValueError as ex:
                return say(self, str(ex), True)
            self.log("حذف سلفة #%d" % l["id"]); self.refresh()


# ------------------------------------------------------------------ مكافآت / خصومات / إضافي
KIND_ADJ = {"bonus": "مكافأة", "deduction": "خصم", "overtime": "ساعات إضافية (بسعر مستقل)"}


class AdjustDialog(QDialog):
    def __init__(self, repo, month, limit=0.0):
        super().__init__(); self.repo, self.limit = repo, limit; self.setWindowTitle(T("مكافأة / خصم / ساعات إضافية")); fit_window(self, 440, 380, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(dialog_header(T("مكافأة / خصم / ساعات إضافية"), "gift", "#2563EB", "#f97316"))
        body = QWidget(); bv = QVBoxLayout(body); bv.setContentsMargins(16, 14, 16, 14); v.addWidget(body, 1)
        f = rtl_form(QFormLayout()); bv.addLayout(f)
        self.emp = emp_combo(repo); self.m = QComboBox(); self.m.addItems(month_choices()); self.m.setCurrentIndex(max(0, self.m.findText(month)))
        self.kind = QComboBox(); [self.kind.addItem(v, k) for k, v in KIND_ADJ.items()]
        self.amount, self.hours, self.rate = QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox()
        for w in (self.amount, self.hours, self.rate):
            w.setMaximum(10 ** 7); w.setDecimals(2)
        self.note = QLineEdit(); self.sum = QLabel(""); self.sum.setObjectName("hint")
        for l, w in (("الموظف", self.emp), ("الشهر", self.m), ("النوع", self.kind), ("المبلغ", self.amount), ("عدد الساعات الإضافية", self.hours), ("سعر الساعة الإضافية", self.rate), ("ملاحظة", self.note), ("", self.sum)):
            f.addRow(l, w)
        self.kind.currentIndexChanged.connect(self.upd); self.emp.currentIndexChanged.connect(self.default_rate)
        self.hours.valueChanged.connect(self.upd); self.rate.valueChanged.connect(self.upd); self.default_rate(); self.upd()
        self.multi = []; self.mb = QPushButton(T("تطبيق على عدة موظفين / الكل")); self.mb.clicked.connect(self.pick_many); bv.addWidget(self.mb)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(self.save); bb.rejected.connect(self.reject); bv.addWidget(bb)

    def pick_many(self):
        from . import hrplus
        ids = hrplus.pick_employees(self, self.repo, self.multi or [self.emp.currentData()])
        if ids is None:
            return
        self.multi = ids; self.emp.setEnabled(not ids)
        self.mb.setText(T("تطبيق على %d موظف (اضغط للتغيير)") % len(ids) if ids else T("تطبيق على عدة موظفين / الكل"))

    def default_rate(self):
        e = self.repo.employee(self.emp.currentData()) if self.emp.currentData() else None
        if e and not FP.can_view(FP.of(self.repo), "ot_pay"):          # 100.41.0: سعر الإضافي من ملف الموظف مش ظاهر
            self.rate.setValue(0); return
        if e:
            self.rate.setValue(float(e.get("ot_rate") or 0) or float(e.get("hourly_rate") or 0) * 1.5)

    def upd(self):
        ot = self.kind.currentData() == "overtime"
        self.amount.setEnabled(not ot); self.hours.setEnabled(ot); self.rate.setEnabled(ot)
        self.sum.setText(("المبلغ = %.2f" % (self.hours.value() * self.rate.value())) if ot else "")

    def save(self):
        if self.emp.currentData() is None:
            return say(self, "لا يوجد موظفون", True)
        ot = self.kind.currentData() == "overtime"
        fld = ADJ_FIELD.get(self.kind.currentData())
        if fld and not FP.can_view(FP.of(self.repo), fld):              # 100.41.0
            return say(self, T("حقل «%s» غير ظاهر لك، فلا يمكنك تسجيل مبالغه. اطلب من مدير النظام صلاحية «عرض» لهذا الحقل.") % T(FP.LABEL[fld]), True)
        amt = self.hours.value() * self.rate.value() if ot else self.amount.value()
        if amt <= 0:
            return say(self, "المبلغ يجب أن يكون أكبر من صفر", True)
        if self.limit and amt > self.limit:
            from .. import finrules
            return say(self, finrules.limit_msg(self.repo, self.limit), True)
        try:
            ids = self.multi or [self.emp.currentData()]
            if len(ids) == 1:
                self.repo.add_adjustment(ids[0], self.m.currentText(), self.kind.currentData(), amt, self.hours.value() if ot else 0, self.note.text().strip())
            else:                                           # 100.39.1: دفعة واحدة لعدة موظفين (كانت طلبين لكل موظف)
                self.repo.add_adjustments(ids, self.m.currentText(), self.kind.currentData(), amt, self.hours.value() if ot else 0, self.note.text().strip())
        except ValueError as e:
            return say(self, str(e), True)
        self.accept()


ADJ_FIELD = {"bonus": "bonuses", "deduction": "deductions", "overtime": "ot_pay"}       # 100.41.0: كل نوع بند ← حقله


class AdjustPage(Page):
    HEAD = ["الموظف", "الشهر", "النوع", "الساعات", "سعر الساعة", "المبلغ", "ملاحظة"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "المكافآت والخصومات والإضافي", "ساعات إضافية يدوية بسعر مستقل عن الراتب، ومكافآت وخصومات تدخل كشف الشهر تلقائياً")
        top = QHBoxLayout(); self.m = QComboBox(); self.m.addItems(month_choices()); self.m.currentIndexChanged.connect(self.refresh); top.addWidget(QLabel("الشهر")); top.addWidget(self.m); top.addStretch(); self.v.addLayout(top)
        self.t = make_table(self.HEAD); self.v.addWidget(self.t, 1); r = QHBoxLayout()
        for text, fn, ic, c1, c2 in (("إضافة", self.add, "new", "#2563EB", "#2563EB"), ("حذف", self.rm, "trash", "#ef4444", "#dc2626")):
            r.addWidget(icon_btn(text, fn, ic, c1, c2, perm="adjust"))
        r.addWidget(icon_btn("تصدير Excel", self.export, "download", "#10b981", "#0ea5e9", perm="adjust")); r.addStretch(); self.v.addLayout(r); self.rows = []; self._disp = []; self.refresh()

    def export(self):
        export_table(self, "المكافآت والخصومات والإضافي %s" % self.m.currentText(), self.HEAD, self._disp, "adjust_%s" % self.m.currentText())

    def refresh(self):
        names = self.repo.employee_names(False); self.rows = self.repo.adjustments(self.m.currentText())
        lv = page_levels(self)
        # 100.41.0: مبلغ/سعر كل بند حسب درجة حقل نوعه (مكافأة/خصم/إضافي): مخفي = فاضي، مقنّع = ••••
        self._disp = [guard_rows(lv, [(names.get(a["emp_id"], "؟"), a["month"], KIND_ADJ[a["kind"]], a["hours"] or "", ("%.2f" % (a["amount"] / a["hours"])) if a["hours"] else "",
                                       "%.2f" % a["amount"], a["note"])], {4: ADJ_FIELD.get(a["kind"], "bonuses"), 5: ADJ_FIELD.get(a["kind"], "bonuses")})[0] for a in self.rows]
        fill(self.t, self._disp, ["#16a34a" if a["kind"] != "deduction" else "#dc2626" for a in self.rows])
        allhid = all(FP.level(lv, f) == FP.HIDDEN for f in ADJ_FIELD.values())
        for j in (4, 5):
            self.t.setColumnHidden(j, allhid)

    def add(self):
        if self.need("adjust") and AdjustDialog(self.repo, self.m.currentText(), limit=self.max_amount).exec() == QDialog.Accepted:
            self.log("إضافة بند رواتب"); self.refresh()

    def rm(self):
        i = self.t.currentRow()
        if 0 <= i < len(self.rows) and self.need("adjust") and ask(self, T("حذف بند «%s» للموظف «%s» من شهر %s؟") % (KIND_ADJ.get(self.rows[i]["kind"], ""), self.repo.employee_names(False).get(self.rows[i]["emp_id"], "؟"), self.rows[i]["month"])):
            try:
                self.repo.delete_adjustment(self.rows[i]["id"])
            except ValueError as ex:
                return say(self, str(ex), True)
            self.log("حذف بند رواتب"); self.refresh()


# ------------------------------------------------------------------ المستخدمون والصلاحيات
SENSITIVE = {"employees.salary": ("يشوف الرواتب والأجور", "بالجداول وبطاقة الموظف"),
             "employees.sensitive": ("الهوية والهاتف والعنوان", "غيرها تظهر ••••"),
             "employees.hours": ("يعدّل وقت دوام موظف", "دوام خاص لموظف"),
             "punch.manual": ("بصمة يدوية", "إضافة وتصحيح البصمات")}

ROLE_LOOK = {"admin": ("#0B1430", "كل شي بدون استثناء"), "hr": ("#2563EB", "موظفين، إجازات، إنذارات، تقارير"),
             "accountant": ("#16A34A", "رواتب، سلف، مكافآت، تقارير"), "supervisor": ("#7C3AED", "الدوام والبصمات والأجهزة"),
             "viewer": ("#94A3B8", "عرض دون تعديل"), "data_entry": ("#C99A2E", "إضافة وتعديل بدون حذف ولا رواتب"),
             "custom": ("#64748B", "تختار الخانات يدوياً")}


class RoleCards(QWidget):
    """100.33.0: الأدوار الجاهزة كبطاقات ملوّنة (اسم + شو بيقدر) — الضغط بيختار الدور بالقائمة المخفية."""
    def __init__(self, combo):
        super().__init__(); self.combo = combo
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6); self.btns = []
        c = self.COLORS[bool(theme.DARK)]                   # 100.41.0: ألوان الوضع الحالي (بالليلي كان نص فاتح فوق بطاقة بيضاء)
        self.colors = c
        for i in range(combo.count()):
            key = combo.itemData(i); col, sub = ROLE_LOOK.get(str(key), ("#C99A2E", "قالب محفوظ"))
            b = QPushButton(); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(52); b.setProperty("royal_fixed", True)
            lay = QHBoxLayout(b); lay.setContentsMargins(12, 6, 12, 6); lay.setSpacing(10)
            dot = QLabel(); dot.setFixedSize(16, 16); dot.setProperty("royal_fixed", True); dot.setStyleSheet("background:%s;border-radius:5px" % col)
            import html as _h
            tx = QLabel("<b style='font-size:14px;color:%s'>%s</b><br><span style='color:%s;font-size:11.5px'>%s</span>" % (
                c["title"], _h.escape(combo.itemText(i)), c["sub"], _h.escape(T(sub))))
            tx.setProperty("royal_fixed", True); tx.setStyleSheet("background:transparent;color:%s" % c["title"])
            tx.setAttribute(Qt.WA_TransparentForMouseEvents); dot.setAttribute(Qt.WA_TransparentForMouseEvents)
            lay.addWidget(tx, 1); lay.addWidget(dot)
            b.setStyleSheet("QPushButton{background:%s;border:1.5px solid %s;border-radius:14px;text-align:right}"
                            "QPushButton:hover{border-color:#C99A2E}QPushButton:checked{background:%s;border:2px solid #C99A2E}" % (c["bg"], c["border"], c["checked"]))
            b.clicked.connect(lambda _=False, i=i: (combo.setCurrentIndex(i), self._sync(i))); v.addWidget(b); self.btns.append(b)
        combo.currentIndexChanged.connect(self._sync); self._sync(combo.currentIndex())

    # ألوان البطاقات لكل وضع — النص فوق الخلفية (والمختارة) تباينه ≥ 4.5:1 (انظر الاختبار)
    COLORS = {False: {"bg": "#FFFFFF", "checked": "#FFFBEB", "border": "#E2E8F0", "title": "#0F172A", "sub": "#475569"},
              True: {"bg": "#16213F", "checked": "#2A2614", "border": "#2F3B63", "title": "#F1F5F9", "sub": "#C3CBDD"}}

    def _sync(self, i):
        for k, b in enumerate(self.btns):
            b.setChecked(k == i)


class UserDialog(QDialog):
    """100.32.0 — مستخدم جديد/تعديل: يسار الحساب (كلمة سر بعين 👁 وتأكيد وقوة وتوليد) والدور الجاهز، ويمين تبويبات:
    «الصلاحيات حسب القسم» جدول لكل أقسام البرنامج (يظهر/إضافة/تعديل/حذف/اعتماد/طباعة وتصدير)، «صلاحيات عامة وحساسة»،
    و«القيود» (نطاق الأقسام، حد المبالغ، ساعات الدخول). تحت ملخّص بكلام واضح لما يقدر عليه المستخدم وما يُمنع منه."""
    def __init__(self, repo, user=None, actor=None):
        super().__init__(); self.repo, self.user, self.actor = repo, user, actor
        self.orig = dict(user) if user else None             # 100.39.1: نسخة الصف وقت الفتح (كشف تعديل من جهاز تاني)
        # 100.39.1: غير مدير النظام ما بيغيّر صلاحياته ولا دوره ولا قيوده بنفسه (الاسم وكلمة السر بس)
        self.self_locked = bool(user and actor and not perms.is_admin_user(actor)
                                and (str(actor.get("id", "")) == str(user.get("id", "")) or actor.get("username") == user.get("username")))
        self.change_note = ""
        self.setWindowTitle(T("مستخدم") if user else T("مستخدم جديد")); fit_window(self, 1280, 820, margin=24, min_w=0, min_h=0)
        from PySide6.QtWidgets import QGridLayout, QScrollArea, QTabWidget, QWidget, QLineEdit as _LE
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(dialog_header(T("تعديل مستخدم") + " — " + (user.get("full_name") or user.get("username")) if user else T("مستخدم جديد"),
                                  "shield", "#2563EB", "#2563EB", T("المدير يتحكّم بكل زر بكل قسم")))
        u = user or {}
        body = QWidget(); hb = QHBoxLayout(body); hb.setContentsMargins(14, 12, 14, 8); hb.setSpacing(14); v.addWidget(body, 1)
        # ---------------- يسار: الحساب والدور
        lw = QWidget(); lv = QVBoxLayout(lw); lv.setContentsMargins(0, 0, 6, 0); lv.setSpacing(8)
        ls = QScrollArea(); ls.setWidgetResizable(True); ls.setWidget(lw); ls.setFixedWidth(372); ls.setFrameShape(QScrollArea.NoFrame)
        hb.addWidget(ls)
        sec = lambda t: (lambda l: (l.setStyleSheet("font-size:14px;font-weight:900;color:#8A6A1E"), lv.addWidget(l)))(QLabel(T(t)))
        sec("١ · الحساب")
        f = rtl_form(QFormLayout()); lv.addLayout(f)
        self.u, self.fn = _LE(u.get("username", "")), _LE(u.get("full_name", ""))
        self.u.setEnabled(user is None); self.u.setLayoutDirection(Qt.LeftToRight)
        self.pw, self.pw2 = _LE(), _LE()
        for w_, ph in ((self.pw, "12 حرفاً فأكثر مع أحرف وأرقام" if not user else "اتركها فارغة للإبقاء على القديمة"), (self.pw2, "اكتبها مرة ثانية")):
            w_.setEchoMode(_LE.Password); w_.setPlaceholderText(T(ph)); w_.setLayoutDirection(Qt.LeftToRight)
            eye = w_.addAction(self._eye_icon(False), _LE.TrailingPosition); eye.setToolTip(T("إظهار / إخفاء"))
            eye.triggered.connect(lambda _=False, e=w_, a=eye: self._toggle_eye(e, a))
        self.strength = QLabel(); self.strength.setStyleSheet("font-size:12px;font-weight:800")
        self.match = QLabel(); self.match.setStyleSheet("font-size:12px;font-weight:800")
        self.pw.textChanged.connect(self._pw_check); self.pw2.textChanged.connect(self._pw_check)
        f.addRow(T("اسم المستخدم"), self.u); f.addRow(T("الاسم الكامل"), self.fn)
        if user:
            old = QLabel(T("محفوظة ومشفّرة: لا تُعرض حفاظاً على الأمان")); old.setObjectName("hint"); f.addRow(T("كلمة المرور الحالية"), old)
        f.addRow(T("كلمة سر جديدة") if user else T("كلمة المرور"), self.pw); f.addRow("", self.strength); f.addRow(T("تأكيد كلمة المرور"), self.pw2); f.addRow("", self.match)
        gr = QHBoxLayout(); bgen = QPushButton(T("توليد كلمة سر")); bgen.clicked.connect(self._gen_pw); bcp = QPushButton(T("نسخ"))
        bcp.clicked.connect(self._copy_pw)
        gr.addWidget(bgen); gr.addWidget(bcp); lv.addLayout(gr)
        self.active = QCheckBox(T("حساب نشط")); self.active.setChecked(bool(u.get("active", 1))); lv.addWidget(self.active)
        self.force = QCheckBox(T("يغيّر كلمة المرور أول ما يدخل")); lv.addWidget(self.force)
        try:
            self.force.setChecked(bool(user) and repo.setting("pwforce_" + str(u.get("username", "")).lower(), "") == "1")
        except Exception:
            pass
        sec("٢ · ابدأ من دور جاهز")
        self.role = QComboBox(); [self.role.addItem(T(t), k) for k, (t, _) in perms.ROLES.items()]
        self.tpls = perms.templates(repo)
        for n in sorted(self.tpls):
            self.role.addItem(T("قالب") + ": " + n, "tpl:" + n)
        lv.addWidget(self.role); self.role.hide()              # 100.33.0: الدور ببطاقات ملوّنة بدل القائمة (القائمة مخفية ومصدر القيمة)
        self.role_cards = RoleCards(self.role); lv.addWidget(self.role_cards)
        hint = QLabel("ℹ " + T("يملأ الدور الجدول تلقائياً، ثم يمكنك تعديل أي خانة يدوياً، وحفظ اختيارك كدور جديد باسم تحدده."))
        hint.setWordWrap(True); hint.setProperty("royal_fixed", True)
        hint.setStyleSheet("background:#EFF6FF;color:#1E3A8A;border-radius:12px;padding:9px 11px;font-weight:700;font-size:12px"); lv.addWidget(hint)
        tr = QHBoxLayout(); b1 = QPushButton(T("حفظ كدور جديد")); b1.clicked.connect(self.save_tpl); b2 = QPushButton(T("حذف القالب"))
        b2.clicked.connect(self.del_tpl); tr.addWidget(b1); tr.addWidget(b2); lv.addLayout(tr)
        sec("٣ · قيود إضافية")
        qt = QWidget(); lv.addWidget(qt); lv.addStretch()
        # ---------------- يمين: التبويبات
        rv = QVBoxLayout(); rv.setSpacing(8); hb.addLayout(rv, 1)
        tabs = QTabWidget(); rv.addWidget(tabs, 1)
        self.cb, self.acb = {}, {}
        # (أ) الصلاحيات حسب القسم
        mt = QWidget(); mv = QVBoxLayout(mt); mv.setContentsMargins(6, 8, 6, 6)
        top = QHBoxLayout(); top.setSpacing(14)
        for txt, st in (("مسموح", True), ("غير مسموح", False)):
            sc_ = QCheckBox(T(txt)); sc_.setChecked(st); sc_.setAttribute(Qt.WA_TransparentForMouseEvents); sc_.setFocusPolicy(Qt.NoFocus)
            sc_.setStyleSheet("font-weight:800;color:#475569"); top.addWidget(sc_)
        na0 = QLabel("—  " + T("هذه العملية غير متاحة في القسم")); na0.setStyleSheet("font-weight:800;color:#94A3B8"); top.addWidget(na0)
        top.addStretch()
        self.find = _LE(); self.find.setPlaceholderText(T("ابحث عن قسم")); self.find.setMinimumWidth(150); self.find.setMaximumWidth(220); self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(self._filter_rows); top.addWidget(self.find); mv.addLayout(top)
        # 100.41.0: الملاحظة بسطر لحالها (كانت بنفس سطر المفاتيح وتعرّض النافذة لـ 1424px > شاشة 1366)
        na1 = QLabel("•  " + T("«يظهر» غير مفعّل = لا يظهر القسم في القائمة إطلاقاً")); na1.setStyleSheet("font-weight:700;color:#94A3B8"); na1.setWordWrap(True); mv.addWidget(na1)
        self._rows = []                                       # [(نص البحث، [ودجتات السطر])] + عناوين المجموعات
        gw = QWidget(); grid = QGridLayout(gw); grid.setHorizontalSpacing(6); grid.setVerticalSpacing(2)
        gsc = QScrollArea(); gsc.setWidgetResizable(True); gsc.setWidget(gw); gsc.setFrameShape(QScrollArea.NoFrame); mv.addWidget(gsc, 1)
        heads = [T("الصفحة / القسم"), T("يظهر")] + [T(t) for _, t in perms.ACTIONS]
        for c, h in enumerate(heads):
            l = QLabel(h); l.setStyleSheet("font-weight:900;color:#1E3A8A;padding:6px 2px"); l.setAlignment(Qt.AlignCenter if c else (Qt.AlignVCenter | Qt.AlignLeading))
            grid.addWidget(l, 0, c)
        row = 1; sec_items = dict(next((it for g, it in perms.GROUPS if g == perms.SECTION_GROUP), []))
        groups = perms.MENU_GROUPS or [("الأقسام", tuple(k[4:] for k in sec_items))]
        for gname, keys in groups:
            keys = [k for k in keys if perms.sec(k) in sec_items]
            if not keys:
                continue
            gh = QWidget(); gh.setProperty("royal_fixed", True); gh.setStyleSheet("background:#0E1A44;border-radius:8px")
            ghl = QHBoxLayout(gh); ghl.setContentsMargins(10, 4, 10, 4); gl_ = QLabel(T(gname)); gl_.setStyleSheet("color:#FFFFFF;font-weight:900;background:transparent")
            ghl.addWidget(gl_); ghl.addStretch()
            for txt, val in (("الكل", True), ("لا شيء", False)):
                b = QPushButton(T(txt)); b.setStyleSheet("QPushButton{color:#F3D98B;background:transparent;border:1px solid rgba(233,196,106,.5);border-radius:7px;padding:2px 10px;font-weight:800}")
                b.clicked.connect(lambda _=False, ks=tuple(keys), on=val: self._group_set(ks, on)); ghl.addWidget(b)
            grid.addWidget(gh, row, 0, 1, len(heads)); row += 1; grp_rows = []
            for k in keys:
                name = QLabel(T(sec_items[perms.sec(k)][5:] if sec_items[perms.sec(k)].startswith("قسم: ") else sec_items[perms.sec(k)]))
                name.setStyleSheet("font-weight:800;padding:3px 2px"); grid.addWidget(name, row, 0); ws_ = [name]
                c = QCheckBox(); self.cb[perms.sec(k)] = c; grid.addWidget(c, row, 1, Qt.AlignCenter); c.toggled.connect(self._summary); ws_.append(c)
                for j, (a, _) in enumerate(perms.ACTIONS):
                    if a == "approve" and k not in perms.APPROVE_SECTIONS:
                        na = QLabel("—"); na.setStyleSheet("color:#CBD5E1"); grid.addWidget(na, row, 2 + j, Qt.AlignCenter); ws_.append(na); continue
                    ac = QCheckBox(); ac.setChecked(True); self.acb[(k, a)] = ac; grid.addWidget(ac, row, 2 + j, Qt.AlignCenter); ac.toggled.connect(self._summary)
                    c.toggled.connect(ac.setEnabled); ws_.append(ac)
                grp_rows.append((name.text() + " " + k, ws_)); row += 1
            self._rows.append((gh, grp_rows))
        grid.setColumnStretch(0, 1)
        tabs.addTab(mt, T("الصلاحيات حسب القسم"))
        # (ب) الصلاحيات العامة والحساسة (المجموعات القديمة)
        gt = QWidget(); gtl = QVBoxLayout(gt); gsc2 = QScrollArea(); gsc2.setWidgetResizable(True); gin = QWidget(); gil = QVBoxLayout(gin)
        gsc2.setWidget(gin); gsc2.setFrameShape(QScrollArea.NoFrame); gtl.addWidget(gsc2)
        note = QLabel(T("هذه الصلاحيات الأساسية لكل مجموعة، والبيانات الحساسة (الرواتب، الهوية والهاتف). القسم المسموح به في الجدول يعمل حتى لو كانت صلاحيته العامة غير مفعّلة."))
        note.setWordWrap(True); note.setObjectName("hint"); gil.addWidget(note)
        for gname, items in perms.GROUPS:
            if gname == perms.SECTION_GROUP:
                continue
            g = QGroupBox(T(gname)); gg = QVBoxLayout(g)
            for k, t in items:
                if k in SENSITIVE:
                    continue                                  # 100.33.0: الحسّاسة بمفاتيح تحت الجدول
                c = QCheckBox(T(t)); self.cb[k] = c; gg.addWidget(c); c.toggled.connect(self._summary)
            gil.addWidget(g)
        gil.addStretch(); tabs.addTab(gt, T("صلاحيات عامة وحسّاسة"))
        # (ج) 100.41.0: الأعمدة والحقول — درجة كل حقل حسّاس (مخفي/مقنّع/عرض/تعديل)
        from .fieldperms_ui import FieldGrid
        try:
            all_users = repo.users()
        except Exception:
            all_users = []
        own = FP.parse_json(u.get("field_perms") or "")
        g0 = perms.parse(user) if user else set()
        self.fgrid = FieldGrid(FP.levels(user) if user else None, FP.defaults(g0) if user else None, own, all_users,
                               owner=(u.get("full_name") or u.get("username") or ""))
        self.fgrid.changed.connect(self._summary)
        tabs.addTab(self.fgrid, theme.lux("lock", 20), T("الأعمدة والحقول").replace("&", "&&")); self.tabs = tabs   # «&» بالإنجليزي كانت تنقلب لخط تحت حرف
        # (ج) القيود — 100.33.0: بالعمود اليسار تحت الدور (مثل التصميم)
        f2 = QVBoxLayout(qt); f2.setContentsMargins(0, 0, 0, 0); f2.setSpacing(6)
        lbl = lambda t: (lambda l: (l.setStyleSheet("font-weight:800;color:#475569"), l)[1])(QLabel(T(t)))
        self.dept_all = QCheckBox(T("كل الأقسام")); self.dept_list = QListWidget(); self.dept_list.setMaximumHeight(170)
        scope = perms.scope(u) or set()
        for d in repo.departments():
            it = QListWidgetItem(d["name_ar"]); it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if d["id"] in scope else Qt.Unchecked); it.setData(Qt.UserRole, d["id"]); self.dept_list.addItem(it)
        self.dept_all.toggled.connect(lambda on: self.dept_list.setEnabled(not on)); self.dept_all.setChecked(not scope)
        f2.addWidget(lbl("الأقسام التي يطّلع على موظفيها")); f2.addWidget(self.dept_all); f2.addWidget(self.dept_list)
        self.max_amt = QDoubleSpinBox(); self.max_amt.setRange(0, 10 ** 8); self.max_amt.setDecimals(2); self.max_amt.setSpecialValueText(T("بلا حد")); self.max_amt.setValue(float(u.get("max_amount") or 0))
        f2.addWidget(lbl("أقصى مبلغ لسلفة أو مكافأة")); f2.addWidget(self.max_amt)
        self.hrs_on = QCheckBox(T("تقييد ساعات الدخول")); self.t1, self.t2 = QSpinBox(), QSpinBox()
        for tm in (self.t1, self.t2):
            tm.setRange(0, 23); tm.setSuffix(" " + T("ساعة")); tm.setMinimumWidth(96)
        spec = str(u.get("login_hours") or "")
        try:
            a1, a2 = [int(x.split(":")[0]) for x in spec.split("-", 1)] if "-" in spec else (8, 18)
        except ValueError:
            a1, a2 = 8, 18
        self.t1.setValue(a1); self.t2.setValue(a2); self.hrs_on.setChecked(bool(spec))
        hr = QHBoxLayout(); hr.addWidget(QLabel(T("من"))); hr.addWidget(self.t1); hr.addWidget(QLabel(T("إلى"))); hr.addWidget(self.t2); hr.addStretch()
        f2.addWidget(self.hrs_on); f2.addLayout(hr)
        # 100.33.0: «بيانات حساسة» — مفاتيح كبيرة تحت الجدول
        from .empui import Toggle
        sl = QLabel(T("٤ · بيانات حسّاسة (منفصلة عن الأقسام)")); sl.setStyleSheet("font-size:14px;font-weight:900;color:#8A6A1E"); rv.addWidget(sl)
        from PySide6.QtWidgets import QGridLayout as _GL
        sens = _GL(); sens.setHorizontalSpacing(8); sens.setVerticalSpacing(6)     # 100.41.0: صفين (بصف واحد كان النص ينقص لما النافذة تصغر لـ 1366)
        for n_, (k, (t, sub)) in enumerate(SENSITIVE.items()):
            tg = Toggle(T(t), "#C99A2E"); tg.setToolTip(T(sub)); tg.setMinimumHeight(40); self.cb[k] = tg; tg.toggled.connect(self._summary); sens.addWidget(tg, n_ // 2, n_ % 2)
        rv.addLayout(sens)
        # ملخّص + أزرار
        self.sum = QLabel(); self.sum.setWordWrap(True); self.sum.setProperty("royal_fixed", True)
        self.sum.setStyleSheet("background:#F0FDF4;color:#166534;border:1px solid #BBF7D0;border-radius:12px;padding:10px 12px;font-weight:700")
        rv.addWidget(self.sum)
        have = perms.parse(user) if user else set()
        key = (user or {}).get("role", "viewer")
        self.role.setCurrentIndex(max(0, self.role.findData(key)))
        self.role.currentIndexChanged.connect(self.apply_role)
        if user:
            self.set_checks(have)
        else:
            self.apply_role()
        foot = QHBoxLayout(); foot.setContentsMargins(14, 6, 14, 12)
        sv = QPushButton(T("حفظ المستخدم")); sv.setObjectName("savebtn"); sv.clicked.connect(self.save); sv.setDefault(True)
        cn = QPushButton(T("إلغاء")); cn.setObjectName("cancelbtn"); cn.clicked.connect(self.reject)
        foot.addWidget(sv); foot.addWidget(cn); foot.addStretch(); v.addLayout(foot)
        self._pw_check(); self._summary()
        if self.self_locked:
            for w_ in [self.role_cards, tabs, qt, self.active, b1, b2] + [self.cb[k] for k in SENSITIVE if k in self.cb]:
                w_.setEnabled(False)
            note = QLabel(T("هذا حسابك: يمكنك تغيير اسمك وكلمة سرك فقط. يغيّر مدير النظام الصلاحيات والقيود."))
            note.setWordWrap(True); note.setStyleSheet("color:#B45309;font-weight:800"); rv.addWidget(note)

    def _filter_rows(self, text):
        q = (text or "").strip().casefold()
        for gh, rows in self._rows:
            any_ = False
            for key, ws_ in rows:
                show = not q or q in key.casefold()
                any_ |= show
                for w_ in ws_:
                    w_.setVisible(show)
            gh.setVisible(any_)

    # ---------- كلمة السر
    @staticmethod
    def _eye_icon(shown):
        from PySide6.QtGui import QIcon
        from .design2 import pix
        return QIcon(pix("eye", 20, "#94A3B8" if shown else "#1E3A8A"))

    def _toggle_eye(self, e, a):
        from PySide6.QtWidgets import QLineEdit as _LE
        shown = e.echoMode() == _LE.Password
        e.setEchoMode(_LE.Normal if shown else _LE.Password); a.setIcon(self._eye_icon(shown))

    def _copy_pw(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.pw.text())

    def _gen_pw(self):
        import secrets, string
        al = string.ascii_letters + string.digits
        while True:
            p = "-".join("".join(secrets.choice(al) for _ in range(4)) for _ in range(3)) + secrets.choice("!@#$%")
            if any(c.isdigit() for c in p) and any(c.isupper() for c in p) and any(c.islower() for c in p):
                break
        from PySide6.QtWidgets import QLineEdit as _LE
        self.pw.setText(p); self.pw2.setText(p); self.pw.setEchoMode(_LE.Normal)

    def _pw_check(self, *_):
        p, q = self.pw.text(), self.pw2.text()
        if not p:
            self.strength.setText(""); self.match.setText(""); return
        sc = sum((len(p) >= 12, any(c.isdigit() for c in p), any(c.isalpha() for c in p), any(not c.isalnum() for c in p), len(p) >= 16))
        lab, col = ((T("ضعيفة"), "#DC2626") if sc <= 2 else (T("متوسطة"), "#D97706") if sc == 3 else (T("قوية"), "#16A34A"))
        self.strength.setText("%s  %s  ·  %d %s" % ("▮" * sc + "▯" * (5 - sc), lab, len(p), T("حرف"))); self.strength.setStyleSheet("font-size:12px;font-weight:900;color:%s" % col)
        if q:
            ok = p == q
            self.match.setText(T("متطابقة") if ok else T("غير متطابقة")); self.match.setStyleSheet("font-size:12px;font-weight:900;color:%s" % ("#16A34A" if ok else "#DC2626"))
        else:
            self.match.setText("")

    # ---------- الصلاحيات
    def _quiet(self, on):
        """100.37.0: أثناء تعبئة مئات المربعات نوقف إشاراتها — كان كل مربع يعيد حساب الملخص كامل (آلاف العمليات)."""
        for c in list(self.cb.values()) + list(self.acb.values()):
            c.blockSignals(on)

    def _group_set(self, keys, on):
        self._quiet(True)
        try:
            for k in keys:
                c = self.cb.get(perms.sec(k))
                if c is not None and c.isEnabled():
                    c.setChecked(on)
                for a, _ in perms.ACTIONS:
                    ac = self.acb.get((k, a))
                    if ac is not None:
                        ac.setChecked(on)
                        if c is not None:
                            ac.setEnabled(c.isChecked() and c.isEnabled())
        finally:
            self._quiet(False)
        self._summary()

    def set_checks(self, have):
        eff = perms.effective(have); allp = "*" in have
        self._quiet(True)
        try:
            for k, c in self.cb.items():
                c.setChecked(allp or k in eff); c.setEnabled(not allp)
            for (sk, a), ac in self.acb.items():
                ac.setChecked(allp or perms.act_ok(have, sk, a)); ac.setEnabled(not allp and self.cb.get(perms.sec(sk)) is not None and self.cb[perms.sec(sk)].isChecked())
        finally:
            self._quiet(False)
        self._summary()

    def apply_role(self):
        r = self.role.currentData()
        if r == "custom":
            for c in list(self.cb.values()) + list(self.acb.values()):
                c.setEnabled(True)
            return
        if str(r).startswith("tpl:"):
            self.set_checks(set(self.tpls.get(str(r)[4:], [])))
        else:
            self.set_checks({"*"} if perms.ROLES[r][1] == ["*"] else set(perms.ROLES[r][1]))
        if r != "admin":
            for c in self.cb.values():
                c.setEnabled(True)
            for (sk, a), ac in self.acb.items():
                ac.setEnabled(self.cb[perms.sec(sk)].isChecked())

    def checked(self):
        out = {k for k, c in self.cb.items() if c.isChecked()}
        out |= {"-" + perms.act_key(sk, a) for (sk, a), ac in self.acb.items() if not ac.isChecked() and self.cb[perms.sec(sk)].isChecked()}
        return out

    def _summary(self, *_):
        if not hasattr(self, "sum"):
            return
        fg = getattr(self, "fgrid", None)
        if self.role.currentData() == "admin":
            if fg is not None:
                fg.set_base(FP.defaults({"*"})); fg.setEnabled(False)
            self.sum.setText("✓ " + T("مدير النظام: يطّلع على كل الأقسام ويملك كل الصلاحيات.")); return
        ch = self.checked(); g = set(ch)
        if fg is not None:
            fg.setEnabled(not self.self_locked); fg.set_base(FP.defaults(g))
        vis = [k[4:] for k in ch if k.startswith("sec.")]
        tot = len([k for k in self.cb if k.startswith("sec.")])
        can_ = []
        for a, t in perms.ACTIONS:
            n = sum(1 for s in vis if (s, a) in self.acb and perms.act_ok(g, s, a))
            if n:
                can_.append("%s (%d)" % (T(t), n))
        deny = []
        for a, t in perms.ACTIONS:
            if vis and all(not perms.act_ok(g, s, a) for s in vis if (s, a) in self.acb) and any((s, a) in self.acb for s in vis):
                deny.append(T(t))
        if not perms.can(g, "employees.salary"):
            deny.append(T("الرواتب والأجور"))
        if not perms.can(g, "employees.sensitive"):
            deny.append(T("الهوية والهاتف"))
        if fg is not None:                                    # 100.41.0: الحقول المخفية من جدول «الأعمدة والحقول»
            deny += [T(FP.LABEL[k]) for k, v in fg.levels().items() if v == FP.HIDDEN and T(FP.LABEL[k]) not in deny]
        txt = "✓ <b>%s</b> %s" % (T("يطّلع على %d قسم من %d.") % (len(vis), tot), (T("يستطيع:") + " " + T("، ").join(can_) + ".") if can_ else "")
        if deny:
            txt += "  <b style='color:#B91C1C'>%s</b> %s." % (T("ممنوع:"), T("، ").join(deny))
        self.sum.setText(txt)

    def save_tpl(self):
        name, ok = QInputDialog.getText(self, T("قالب دور"), T("اسم القالب (مثال: مشرف الفرع الشمالي):"))
        if ok:
            try:
                perms.save_template(self.repo, name, self.checked())
            except ValueError as e:
                return say(self, str(e), True)
            say(self, "تم حفظ القالب «%s». يظهر بقائمة الأدوار عند فتح النافذة من جديد." % name.strip(), False)

    def del_tpl(self):
        r = str(self.role.currentData())
        if not r.startswith("tpl:"):
            return say(self, "اختر قالباً من قائمة الدور أولاً.", True)
        perms.delete_template(self.repo, r[4:]); say(self, "تم حذف القالب. أعد فتح النافذة لتحديث القائمة.", False)

    def save(self):
        if self.pw.text() and self.pw2.text() != self.pw.text():
            return say(self, "كلمة المرور والتأكيد غير متطابقين.", True)
        role = self.role.currentData(); allp = role in perms.ROLES and perms.ROLES[role][1] == ["*"]
        checked = {"*"} if allp else self.checked()
        pstr, xstr = perms.encode(checked)
        if role != "admin" and not allp:
            base = set(perms.ROLES.get(role, ("", []))[1])
            same = {k for k in checked if not k.startswith("-act.")} == perms.effective(base) and \
                {k for k in checked if k.startswith("-act.")} == perms.denied_acts(self._expand(base))
            role = "custom" if (str(role).startswith("tpl:") or not same) else role
        scope = "" if self.dept_all.isChecked() else ",".join(str(self.dept_list.item(i).data(Qt.UserRole)) for i in range(self.dept_list.count()) if self.dept_list.item(i).checkState() == Qt.Checked)
        if not self.dept_all.isChecked() and not scope:
            return say(self, "اختر قسماً واحداً على الأقل أو فعّل «كل الأقسام».", True)
        hours = "%02d:00-%02d:59" % (self.t1.value(), self.t2.value()) if self.hrs_on.isChecked() else ""
        fperm = "" if (allp or role == "admin") else FP.encode(self.fgrid.levels(), checked)
        extra = {"perms_x": xstr, "dept_scope": scope, "max_amount": self.max_amt.value(), "login_hours": hours, "field_perms": fperm}
        active = self.active.isChecked()
        if self.self_locked:                                 # 100.39.1: حسابه هو — الصلاحيات والقيود والحالة تبقى كما هي
            o = self.orig
            role, pstr, active = o.get("role"), o.get("perms") or "", bool(o.get("active", 1))
            extra = {k: o.get(k) if o.get(k) is not None else ("" if k != "max_amount" else 0) for k in ("perms_x", "dept_scope", "max_amount", "login_hours", "field_perms")}
            xstr = extra["perms_x"]
        else:
            # 100.29.2: من يدير المستخدمين دون أن يكون مدير نظام لا يرقّي نفسه أو غيره فوق صلاحياته
            # 100.39.1: ولا فوق قيوده (المنع التفصيلي، الأقسام، حد المبالغ، ساعات الدخول)
            from .. import finrules                          # 100.41.0: حدّه الفعلي (الشخصي، وإلا «حد الاعتماد» العام)
            bad = perms.manage_error(finrules.effective_actor(self.repo, self.actor), self.user, perms.parse({"role": role, "perms": pstr, "perms_x": xstr}), extra)
            if bad:
                return say(self, bad, True)
        try:
            if self.user:
                self.repo.update_user(self.user["id"], self.fn.text(), role, pstr, active, extra, orig=self.orig)
                after = dict(self.orig, full_name=self.fn.text().strip(), role=role, perms=pstr, active=1 if active else 0, **extra)
                self.change_note = "، ".join(x for x in (perms.change_summary(self.orig, after), "كلمة المرور" if self.pw.text() else "") if x)
                if self.pw.text():
                    self.repo.set_password(self.user["id"], self.pw.text())
            else:
                self.repo.add_user(self.u.text(), self.fn.text(), self.pw.text(), role, pstr, extra)
            uname = (self.user or {}).get("username") or self.u.text().strip().lower()
            self.repo.set_setting("pwforce_" + uname, "1" if self.force.isChecked() else "")
        except ValueError as e:
            return say(self, str(e), True)
        self.accept()

    def _expand(self, base):
        """«-act.*.x» بالدور → منع لكل قسم ظاهر بالجدول (للمقارنة مع اختيار المستخدم)."""
        out = set()
        for k in base:
            if str(k).startswith("-act.*."):
                a = k.split(".")[-1]
                out |= {"-" + perms.act_key(s, a) for (s, aa) in self.acb if aa == a and self.cb[perms.sec(s)].isChecked()}
            elif str(k).startswith("-act."):
                out.add(k)
        return out


class UsersPage(Page):
    HEAD = ["المستخدم", "الاسم", "الدور", "الصلاحيات", "الحالة", "آخر دخول"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "المستخدمون والصلاحيات", "حدّد لكل مستخدم ما يستطيع فعله وما لا يستطيع، الأزرار والصفحات تُقفل تلقائياً")
        self.t = make_table(self.HEAD); self.t.doubleClicked.connect(self.edit); self.v.addWidget(self.t, 1); r = QHBoxLayout()
        for text, fn, ic, c1, c2 in (
                ("مستخدم جديد", self.add, "new", "#2563EB", "#2563EB"),
                ("تعديل / صلاحيات", self.edit, "edit", "#f59e0b", "#ca8a04"),
                ("حذف", self.rm, "trash", "#ef4444", "#dc2626")):
            r.addWidget(icon_btn(text, fn, ic, c1, c2, perm="users"))
        r.addWidget(icon_btn("تصدير Excel", self.export, "download", "#10b981", "#0ea5e9", perm="users"))
        r.addWidget(icon_btn("حقول تقارير تيليجرام", self.tg_fields, "telegram", "#C99A2E", "#8A6A1E", perm="users"))     # 100.41.0
        # 100.17.4: الاسترجاع عبر مالك البرنامج فقط (كود جديد من برنامج التفعيل) — أزرار كود الـ 6 أرقام مخفية
        self.reset_btn = icon_btn("طلبات استرجاع كلمة المرور", self.reset_requests, "lock", "#7C3AED", "#6D28D9", perm="users"); self.reset_btn.hide()
        self.code_btn = icon_btn("كود استرجاع للمحدد", self.reset_code, "lock", "#0ea5e9", "#0284c7", perm="users"); self.code_btn.hide()
        r.addStretch(); self.v.addLayout(r); self.rows = []; self._disp = []; self.refresh()

    def _by(self):
        w = self.window(); return (getattr(w, "user", None) or {}).get("username", "admin")

    def tg_fields(self):
        """100.41.0: شو بيطلع من الحقول الحسّاسة برسائل بوت تيليجرام (البوت بيبعت لمجموعة، مش لمستخدم)."""
        if not self.need("users") or not perms.is_admin_user(self._actor() or {"role": "admin"}):
            return say(self, "يضبط حقول تقارير تيليجرام مدير النظام فقط.", True) if self.can("users") else None
        from .fieldperms_ui import ChannelDialog
        if ChannelDialog(self, self.repo).exec():
            self.log("تعديل حقول تقارير تيليجرام")

    def reset_requests(self):
        """100.16.2: طلبات «نسيت كلمة السر؟» الواردة من شاشات الدخول على كل الأجهزة."""
        if not self.need("users"):
            return
        from . import pwreset_ui
        pwreset_ui.RequestsDialog(self, self.repo, self._by()).exec(); self.refresh()

    def reset_code(self):
        """كود استرجاع للمستخدم المحدد مباشرة (بلا طلب منه)."""
        if not self.need("users"):
            return
        u = self.cur()
        if not u:
            return
        from .. import pwreset
        from . import pwreset_ui
        try:
            code = pwreset.issue(self.repo.db, u["username"], self._by())
        except ValueError as e:
            say(self, str(e), False); return
        pwreset_ui.show_code(self, u["username"], code)

    def export(self):
        export_table(self, "المستخدمون والصلاحيات", self.HEAD, self._disp, "users")

    def refresh(self):
        self.rows = self.repo.users(); out = []
        for u in self.rows:
            g = perms.parse(u); out.append((u["username"], u["full_name"], perms.ROLES.get(u["role"], ("", 0))[0] or u["role"], "كل الصلاحيات" if "*" in g else "%d صلاحية" % len(g), "نشط" if u["active"] else "موقوف", u["last_login"]))
        self._disp = out; fill(self.t, out, [None if u["active"] else "#2563EB" for u in self.rows])
        try:
            from .. import pwreset
            n = len(pwreset.pending(self.repo.db)); self.reset_btn.setText(T("طلبات استرجاع كلمة المرور") + (" (%d)" % n if n else ""))
        except Exception:
            pass

    def cur(self):
        i = self.t.currentRow(); return self.rows[i] if 0 <= i < len(self.rows) else None

    def add(self):
        if self.need("users") and self.need_act("add"):
            d = UserDialog(self.repo, actor=self._actor())
            if d.exec() == QDialog.Accepted:
                self.log("إنشاء مستخدم %s" % d.u.text().strip().lower()); self.refresh()

    def edit(self, *_):
        # 100.39.1: النقر المزدوج على السطر بيوصل هون كمان — المنع التفصيلي («تعديل» بهالقسم) لازم ينفحص هون مش بالزر بس
        u = self.cur()
        if not u or not self.need("users") or not self.need_act("edit"):
            return
        d = UserDialog(self.repo, u, actor=self._actor())
        if d.exec() == QDialog.Accepted:
            self.log("تعديل المستخدم %s%s" % (u["username"], (" — " + d.change_note) if d.change_note else "")); self.refresh()
            w = self.window()
            me = getattr(w, "user", None) or {}
            if hasattr(w, "acct_recheck") and str(me.get("id", "")) == str(u.get("id")):     # حسابي أنا: كلمة السر الجديدة ما بتقفل
                w.acct_recheck(own=True)

    def _actor(self):
        w = self.window(); return getattr(w, "user", None)

    def rm(self):
        u = self.cur()
        if not u or not self.need("users") or not self.need_act("delete"):
            return
        bad = perms.manage_error(self._actor(), u)                       # 100.29.2
        if bad:
            return say(self, bad, True)
        if u["username"] == self.username:
            return say(self, "لا يمكنك حذف حسابك الحالي.", True)
        if ask(self, "حذف المستخدم «%s»؟" % u["username"]):
            try:
                self.repo.delete_user(u["id"])
            except ValueError as e:
                return say(self, str(e), True)
            self.log("حذف المستخدم %s" % u["username"]); self.refresh()


# ------------------------------------------------------------------ سجل التدقيق
def audit_chain_text(res):
    """نص نتيجة فحص سلسلة سجل التدقيق (100.30.1)."""
    if not res.get("keyed"):
        return T("لا يوجد مفتاح للتحقق على هذا الجهاز")
    if res.get("broken"):
        ids = "، ".join(str(i) for i, _ in res["broken"][:5])
        return T("السجل عُدّل خارج البرنامج: %d سطر مكسور (أرقام: %s)") % (len(res["broken"]), ids)
    t = T("السجل سليم: %d سطر موقّع") % res.get("checked", 0)
    if res.get("unsigned"):
        t += T(" %d سطر غير موقّع (أجهزة بنسخة أقدم أو إدخال مباشر بالقاعدة)") % res["unsigned"]
    if res.get("legacy"):
        t += T(" %d سطر قديم قبل التوقيع") % res["legacy"]
    return t


class AuditPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "سجل التدقيق", "من فعل ماذا ومتى: آخر 300 عملية")
        self.t = make_table(["الوقت", "المستخدم", "العملية"]); self.v.addWidget(self.t, 1); r = QHBoxLayout()
        r.addWidget(icon_btn("تحديث", self.refresh, "refresh", "#0ea5e9", "#2563EB"))
        r.addWidget(icon_btn("تصدير", self.export, "download", "#10b981", "#0ea5e9", perm="export"))
        # 100.30.1: تصفّح بالصفحات (300 سطر) بدل تحميل السجل، وفحص سلسلة التوقيع المفتاحية
        self.offset = 0
        r.addWidget(icon_btn("→ الأحدث", lambda: self._page(-1), "refresh", "#64748b", "#475569"))
        r.addWidget(icon_btn("الأقدم ←", lambda: self._page(1), "refresh", "#64748b", "#475569"))
        r.addWidget(icon_btn("فحص سلامة السجل", self.verify_chain, "check", "#7c3aed", "#6d28d9"))
        r.addWidget(icon_btn("سجل التعديلات بالقيم", self.show_changes, "edit", "#0f766e", "#0d9488"))       # 100.37.3
        self.chain = QLabel(""); self.chain.setWordWrap(True); self.chain.setTextFormat(Qt.PlainText); r.addWidget(self.chain, 1)
        r.addStretch(); self.v.addLayout(r); self.refresh()

    PAGE = 300

    def _page(self, d):
        self.offset = max(0, self.offset + d * self.PAGE); self.refresh()

    def refresh(self):
        self.rows = self.repo.audit_page(self.offset, self.PAGE) if self.offset else self.repo.audit_list(self.PAGE)
        if not self.rows and self.offset:
            self.offset = max(0, self.offset - self.PAGE); self.rows = self.repo.audit_page(self.offset, self.PAGE)
        fill(self.t, [(a["ts"], a["usr"], a["what"]) for a in self.rows])

    def show_changes(self):
        w = self.window()                              # 100.41.0: صار صفحة كاملة «سجل التعديلات» (فلترة، تفاصيل، تراجع، تصدير)
        if hasattr(w, "open") and hasattr(w, "index") and "changes" in w.index:
            return w.open("changes")
        ChangeLogDialog(self.repo, self.can("employees.salary"), self.can("employees.sensitive"), self.can("export")).exec()

    def verify_chain(self):
        res = self.repo.audit_verify(50000)
        self.chain.setText(audit_chain_text(res))

    def export(self):
        export_table(self, "سجل التدقيق", ["الوقت", "المستخدم", "العملية"], [(a["ts"], a["usr"], a["what"]) for a in self.rows], "audit")


class ChangeLogDialog(QDialog):
    """100.37.3: مين عدّل إيش وإمتى، وشو كانت القيمة قبل وبعد — بيانات الموظف والإجازات والبصمات اليدوية.
    الرواتب والبيانات الحساسة (الهوية، البنك، الهاتف) بتظهر بس لمن عنده صلاحيتها، وإلا بتظهر نجوم."""
    KINDS = (("", "الكل"), ("emp", "بيانات الموظف"), ("leave", "الإجازات"), ("punch", "البصمات اليدوية"))

    def __init__(self, repo, can_salary=True, can_sens=True, can_export=True):
        super().__init__(); self.repo, self.can_salary, self.can_sens = repo, can_salary, can_sens
        self.setWindowTitle(T("سجل التعديلات بالقيم")); self.resize(1100, 640); v = QVBoxLayout(self)
        top = QHBoxLayout(); self.kind = QComboBox(); [self.kind.addItem(T(n), k) for k, n in self.KINDS]
        self.q = QLineEdit(); self.q.setPlaceholderText(T("بحث باسم الموظف أو المستخدم أو البيان"))
        top.addWidget(QLabel(T("النوع"))); top.addWidget(self.kind); top.addWidget(self.q, 1)
        if can_export:
            top.addWidget(icon_btn("تصدير", self.export, "download", "#10b981", "#0ea5e9"))
        v.addLayout(top)
        self.t = make_table(["الوقت", "المستخدم", "الموظف", "البيان", "القيمة القبلية", "القيمة الجديدة"]); v.addWidget(self.t, 1)
        hh = self.t.horizontalHeader()
        for c in range(4):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        for c in (4, 5):
            hh.setSectionResizeMode(c, QHeaderView.Stretch)            # القيم كاملة بدون «...»
        self.kind.currentIndexChanged.connect(self.load); self.q.textChanged.connect(self.filter)
        self.load()

    def _show(self, field, val):
        if not val:
            return ""
        money = {self.repo.CHG_LABELS.get(k, k) for k in self.repo.CHG_MONEY}
        sens = {self.repo.CHG_LABELS.get(k, k) for k in self.repo.CHG_SENS}
        if (field in money and not self.can_salary) or (field in sens and not self.can_sens):
            return "••••"
        return val

    def load(self):
        from .. import changelog
        rows = self.repo.change_log(n=2000, entity=self.kind.currentData() or None)
        mask = changelog.masker(self.repo, self.can_salary, self.can_sens)      # 100.41.0: + درجات الحقول (نفس صفحة السجل)
        self.all = [(r["ts"], r["usr"], ("%s · %s" % (r.get("emp_code") or "", r.get("emp_name") or "")) if r.get("emp_name") else "",
                     r["field"], mask(r, self._show(r["field"], r["old_val"])), mask(r, self._show(r["field"], r["new_val"]))) for r in rows]
        self.filter()

    def filter(self):
        q = self.q.text().strip()
        self.rows = [r for r in self.all if not q or any(q in str(x) for x in r[:4])]
        fill(self.t, self.rows)
        for i in range(self.t.rowCount()):
            for c in (4, 5):
                it = self.t.item(i, c)
                if it is not None and it.text():
                    it.setToolTip(it.text())

    def export(self):
        export_table(self, "سجل التعديلات", ["الوقت", "المستخدم", "الموظف", "البيان", "القيمة القبلية", "القيمة الجديدة"], self.rows, "changes")


# ------------------------------------------------------------------ متابعة الموظفين
class FollowUpPage(Page):
    """متابعة الموظفين — تصميم 10.11.0: شريط أحمر/برتقالي بأرقام، عتبات قابلة للتعديل، وثلاثة أعمدة بطاقات:
    غياب/تأخير متكرر (درجة الأهمية + عرض الحضور / إنذار / واتساب)، وثائق تقترب من الانتهاء (عدّاد أيام)، والعقود وفترات التجربة."""
    LATE_H = ["الرقم", "الموظف", "أيام الغياب", "أيام التأخير", "دقائق التأخير"]
    EXP_H = ["الرقم", "الموظف", "النوع", "تاريخ الانتهاء", "الأيام المتبقية"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "متابعة الموظفين", "كل ما يحتاج انتباهك هذا الشهر: غياب وتأخير متكرر، وثائق تقترب من الانتهاء، عقود وفترات تجربة")
        from . import uikit
        self.uk = uikit
        self._head.setStyleSheet("QFrame#pagehead{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0F172A,stop:.55 #1E3A8A,stop:1 #B91C1C);border:none;border-radius:22px}")
        from .pages import hero_stat
        self.h1, self.h2, self.h3 = hero_stat(self, "حضور يحتاج متابعة"), hero_stat(self, "وثائق قريبة الانتهاء"), hero_stat(self, "عقود وتجربة")
        bar = uikit.panel(); top = QHBoxLayout(); top.setSpacing(8)
        lab = QLabel("نبّهني إذا تجاوز الموظف:"); lab.setStyleSheet("font-weight:800"); top.addWidget(lab)
        self.absth = QSpinBox(); self.absth.setRange(1, 31); self.absth.setValue(int(self.repo.num_setting("follow_absent_th", 2)))
        self.lateth = QSpinBox(); self.lateth.setRange(1, 31); self.lateth.setValue(int(self.repo.num_setting("follow_late_th", 3)))
        self.docth = QSpinBox(); self.docth.setRange(7, 365); self.docth.setValue(int(self.repo.num_setting("follow_doc_days", 60)))
        for w, t in ((self.absth, "أيام غياب"), (self.lateth, "مرات تأخير"), (self.docth, "يوماً قبل انتهاء الوثيقة")):
            w.setMinimumHeight(36); w.setMinimumWidth(70); w.setAlignment(Qt.AlignCenter); w.setStyleSheet("font-weight:900;font-size:14px")
            w.valueChanged.connect(lambda *_: (setattr(self, "_dirty", True), self._t.start())); top.addWidget(w); l_ = QLabel(t); l_.setStyleSheet("font-weight:700;color:#334155"); top.addWidget(l_)
        top.addStretch()
        top.addWidget(icon_btn("تصدير الكل", self.export_all, "download", "", "", perm="export"))
        bar.body.addLayout(top); self.v.addWidget(bar)
        from PySide6.QtCore import QTimer
        self._t = QTimer(self); self._t.setSingleShot(True); self._t.setInterval(400); self._t.timeout.connect(self.refresh)
        cols = QHBoxLayout(); cols.setSpacing(14)
        self.p1 = uikit.panel("غياب أو تأخير متكرر"); self.p1.title.setStyleSheet("font-size:15px;font-weight:900;color:#BE123C")
        self.p2 = uikit.panel("وثائق تقترب من الانتهاء"); self.p2.title.setStyleSheet("font-size:15px;font-weight:900;color:#B45309")
        self.p3 = uikit.panel("العقود وفترات التجربة"); self.p3.title.setStyleSheet("font-size:15px;font-weight:900;color:#1D4ED8")
        self.l1, self.l2, self.l3 = QVBoxLayout(), QVBoxLayout(), QVBoxLayout()
        for p_, l_ in ((self.p1, self.l1), (self.p2, self.l2), (self.p3, self.l3)):
            l_.setSpacing(10); p_.body.addLayout(l_); p_.body.addStretch(); cols.addWidget(p_, 1)
        host = QWidget(); host.setLayout(cols); sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(host); self.v.addWidget(sc, 1)
        # جداول التوافق (الاختبارات والتصدير) — غير ظاهرة
        self.t1 = make_table(self.LATE_H); self.t2 = make_table(self.EXP_H); self.t1.hide(); self.t2.hide()
        self._late_rows, self._exp_rows, self._con_rows = [], [], []

    def _clear(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()

    def refresh(self):
        # 100.51.1: العتبات إعداد مشترك لكل المستخدمين — ما بتنحفظ إلا إذا غيّرها مستخدم عنده صلاحية الإدارة،
        # وغير هيك بتضل محلية لهالشاشة بس (كان كل فتح/تحديث للصفحة يكتب فوق إعداد الكل)
        if getattr(self, "_dirty", False) and (self.can("users") or self.can("automation")):
            self.repo.set_setting("follow_absent_th", self.absth.value()); self.repo.set_setting("follow_late_th", self.lateth.value())
            self.repo.set_setting("follow_doc_days", self.docth.value())
        self._dirty = False
        month = date.today().strftime("%Y-%m"); absth, lateth, docd = self.absth.value(), self.lateth.value(), self.docth.value()
        today = date.today()

        def days_left(v):
            try:
                return (datetime.strptime(str(v).strip()[:10], "%Y-%m-%d").date() - today).days
            except ValueError:
                return None

        def work():
            out = A.month_all(self.repo, month)
            late_rows, exp_rows, con = [], [], []
            for x in out:
                e, s = x["emp"], x["s"]
                if s["absent"] >= absth or s["late_days"] >= lateth:
                    late_rows.append((e["code"], e["name"], s["absent"], s["late_days"], s["late_min"], e))
                for lbl, k in (("الإقامة", "iqama_exp"), ("جواز السفر", "passport_exp"), ("تصريح العمل", "permit_exp"), ("الفحص الطبي", "medical_exp")):
                    left = days_left(e.get(k) or "")
                    if left is not None and 0 <= left <= docd:
                        exp_rows.append((e["code"], e["name"], lbl, str(e.get(k))[:10], left, e))
                for lbl, k, start in (("انتهاء العقد", "contract_end", e.get("hire_date")), ("نهاية فترة التجربة", "probation_end", e.get("hire_date"))):
                    left = days_left(e.get(k) or "")
                    if left is not None and 0 <= left <= max(docd, 60):
                        total = None
                        try:
                            total = (datetime.strptime(str(e.get(k))[:10], "%Y-%m-%d").date() - datetime.strptime(str(start)[:10], "%Y-%m-%d").date()).days
                        except (ValueError, TypeError):
                            pass
                        con.append((e["code"], e["name"], lbl, str(e.get(k))[:10], left, e, total))
                        if k == "contract_end":
                            exp_rows.append((e["code"], e["name"], "العقد", str(e.get(k))[:10], left, e))
            late_rows.sort(key=lambda r: (-r[2], -r[3])); exp_rows.sort(key=lambda r: r[4]); con.sort(key=lambda r: r[4])
            return late_rows, exp_rows, con

        def done(res, err):
            if err:
                return say(self, "تعذّر التحديث: %s" % str(err)[:200], True)
            late, exp, con = res
            self._late_rows = [r[:5] for r in late]; self._exp_rows = [r[:5] for r in exp]; self._con_rows = [r[:5] for r in con]
            fill(self.t1, self._late_rows); fill(self.t2, self._exp_rows)
            self.h1.big.setText(str(len(late))); self.h2.big.setText(str(len([r for r in exp if r[2] != "العقد"]))); self.h3.big.setText(str(len(con)))
            self._render(late, [r for r in exp if r[2] != "العقد"], con)
        run_bg(self, work, done)

    def _btn(self, text, fg, bd, fn):
        b = QPushButton(text); b.setStyleSheet("QPushButton{background:#fff;color:%s;border:1px solid %s;border-radius:10px;padding:4px 12px;font-weight:800}" % (fg, bd))
        b.clicked.connect(fn); return b

    def _empty(self, lay, text):
        l_ = QLabel(text); l_.setStyleSheet("color:#64748B;padding:10px"); l_.setWordWrap(True); lay.addWidget(l_)

    CARD_MAX = 60          # 100.10.2: أعلى 60 حالة لكل عمود (البطاقات ثقيلة بالمئات) — الباقي في «تصدير الكل»

    def _more(self, lay, n):
        if n > 0:
            l_ = QLabel("+ %d حالة أخرى، اضغط «تصدير الكل» لعرضها كاملة" % n); l_.setAlignment(Qt.AlignCenter)
            l_.setStyleSheet("color:#64748B;font-weight:800;padding:6px"); lay.addWidget(l_)

    def _render(self, late, exp, con):
        from . import theme
        from .. import i18n
        sig = (late, exp, con, bool(getattr(theme, "DARK", False)), i18n.get_lang())
        if sig == getattr(self, "_render_sig", None):          # 100.39.0: نفس البيانات → لا إعادة بناء للبطاقات عند كل فتح للصفحة
            return
        self._render_sig = sig
        for lay in (self.l1, self.l2, self.l3):
            self._clear(lay)
        M = self.CARD_MAX
        more = (len(late) - M, len(exp) - M, len(con) - M)
        late, exp, con = late[:M], exp[:M], con[:M]
        for code, name, ab, ld, lm, e in late:
            urgent = ab >= self.absth.value() + 1 or ld >= self.lateth.value() + 2
            col = "#E11D48" if urgent else "#F59E0B"
            f = QFrame(); f.setObjectName("fucard"); f.setStyleSheet("QFrame#fucard{background:#fff;border:1px solid #F1F5F9;border-right:4px solid %s;border-radius:14px}QLabel{background:transparent}" % col)
            v = QVBoxLayout(f); v.setContentsMargins(12, 10, 12, 10); h = QHBoxLayout()
            n_ = QLabel(name); n_.setStyleSheet("font-weight:900;font-size:14px;color:#0B1B3F"); h.addWidget(n_); h.addStretch()
            bd = QLabel(T("عاجل" if urgent else "متوسطة")); bd.setStyleSheet("background:%s;color:%s;border-radius:9px;padding:2px 10px;font-weight:800;font-size:11px" % (("#FFE4E6", "#BE123C") if urgent else ("#FEF3C7", "#B45309"))); h.addWidget(bd)
            v.addLayout(h)
            parts = (["غياب %d %s" % (ab, "يوم" if ab == 1 else "أيام")] if ab else []) + (["تأخير %d مرات (%d د)" % (ld, lm)] if ld else [])
            d_ = QLabel(" · ".join(T(x) for x in parts)); d_.setStyleSheet("color:#475569;font-size:12px"); v.addWidget(d_)
            r = QHBoxLayout(); r.addStretch()
            r.addWidget(self._btn("عرض الحضور", "#1E293B", "#CBD5E1", lambda _=False, x=e: self._show(x)))
            r.addWidget(self._btn("إنذار", "#B45309", "#FCD34D", lambda _=False, x=e, t=" · ".join(parts): self._warn(x, t)))
            r.addWidget(self._btn("واتساب", "#047857", "#6EE7B7", lambda _=False, x=e, t=" · ".join(parts): self._wa(x, t)))
            v.addLayout(r); self.l1.addWidget(f)
        self._more(self.l1, more[0])
        if not late:
            self._empty(self.l1, "لا يوجد غياب أو تأخير متكرر هذا الشهر")
        for code, name, kind, day, left, e in exp:
            f = QFrame(); f.setObjectName("fucard"); f.setStyleSheet("QFrame#fucard{background:#fff;border:1px solid #F1F5F9;border-radius:14px}QLabel{background:transparent}")
            h = QHBoxLayout(f); h.setContentsMargins(10, 8, 10, 8)
            fg, bg = ("#BE123C", "#FFE4E6") if left <= 14 else (("#B45309", "#FEF3C7") if left <= 30 else ("#1D4ED8", "#DBEAFE"))
            box = QLabel("<div style='font-size:20px;font-weight:900'>%d</div><div style='font-size:10px'>يوم</div>" % left); box.setAlignment(Qt.AlignCenter)
            box.setFixedSize(56, 56); box.setStyleSheet("background:%s;color:%s;border-radius:14px" % (bg, fg)); h.addWidget(box)
            col = QVBoxLayout(); col.setSpacing(0); a_ = QLabel(name); a_.setStyleSheet("font-weight:900;font-size:14px;color:#0B1B3F"); col.addWidget(a_)
            b_ = QLabel("%s · ينتهي %s" % (kind, day)); b_.setStyleSheet("color:#475569;font-size:12px"); col.addWidget(b_); h.addLayout(col, 1)
            h.addWidget(self._btn("تجديد", "#1E293B", "#CBD5E1", lambda _=False, x=e: self._edit(x))); self.l2.addWidget(f)
        self._more(self.l2, more[1])
        if not exp:
            self._empty(self.l2, "لا توجد وثائق تقترب من الانتهاء")
        for code, name, kind, day, left, e, total in con:
            f = QFrame(); f.setObjectName("fucard"); f.setStyleSheet("QFrame#fucard{background:#fff;border:1px solid #F1F5F9;border-radius:14px}QLabel{background:transparent}"
                                                                   "QProgressBar{background:#E5E7EB;border:none;border-radius:3px;max-height:6px}QProgressBar::chunk{background:#3B82F6;border-radius:3px}")
            v = QVBoxLayout(f); v.setContentsMargins(12, 10, 12, 10); h = QHBoxLayout()
            n_ = QLabel(name); n_.setStyleSheet("font-weight:900;font-size:14px;color:#0B1B3F"); h.addWidget(n_); h.addStretch()
            w_ = QLabel("بعد %d يوم" % left); w_.setStyleSheet("color:#1D4ED8;font-weight:900"); h.addWidget(w_); v.addLayout(h)
            s_ = QLabel("%s · %s" % (kind, day)); s_.setStyleSheet("color:#475569;font-size:12px"); v.addWidget(s_)
            from PySide6.QtWidgets import QProgressBar
            pb = QProgressBar(); pb.setTextVisible(False); pb.setRange(0, 100); pb.setValue(int(100 * (1 - left / float(total))) if total and total > 0 else 90); v.addWidget(pb)
            r = QHBoxLayout(); r.addStretch()
            r.addWidget(self._btn("تثبيت / تجديد", "#047857", "#6EE7B7", lambda _=False, x=e: self._edit(x)))
            r.addWidget(self._btn("تقييم أداء", "#1E293B", "#CBD5E1", lambda _=False: self._go("reviews")))
            r.addWidget(self._btn("مخالصة", "#BE123C", "#FDA4AF", lambda _=False: self._go("eos")))
            v.addLayout(r); self.l3.addWidget(f)
        self._more(self.l3, more[2])
        if not con:
            self._empty(self.l3, "لا توجد عقود أو فترات تجربة تنتهي قريباً")

    def _show(self, e):
        from . import hrplus
        hrplus.open_employee_report(self, self.repo, e["id"], lc=self.lc, can=self.can)

    def _edit(self, e):
        from .pages import EmployeeDialog
        if not self.need("employees.edit"):
            return
        if EmployeeDialog(self.repo, self.repo.employee(e["id"]), self.can("employees.salary"), self.can("employees.sensitive"), self.can("employees.hours"), self.can("devices.ops")).exec():
            self.refresh()

    def _warn(self, e, why):
        if not self.need("employees.edit"):
            return
        if ask(self, "تسجيل إنذار للموظف «%s» بسبب: %s؟" % (e["name"], why)):
            hrx.add_record(self.repo, "warnings", e["id"], title="إنذار: غياب/تأخير متكرر", detail=why, state="مسجّل")
            self.log("إنذار للموظف %s" % e["code"]); say(self, "سُجّل الإنذار في «الإنذارات والمخالفات».")

    def _wa(self, e, why):
        number = hrx.wa_number(e.get("phone"), self.repo.setting("wa_country_code", "970"))
        if not number:
            return say(self, "لا يوجد رقم هاتف صالح لهذا الموظف.", True)
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from urllib.parse import quote
        QDesktopServices.openUrl(QUrl("https://wa.me/%s?text=%s" % (number, quote("مرحباً %s، نود التنبيه بخصوص: %s هذا الشهر." % (e["name"], why)))))

    def _go(self, key):
        w = self.window()
        if hasattr(w, "open"):
            w.open(key)

    def export_all(self):
        rows = [r + ("غياب/تأخير",) for r in [(c, n, "أيام غياب %s · تأخير %s" % (a, l), "", m) for c, n, a, l, m in self._late_rows]]
        rows += [(c, n, k, d, l, "وثيقة") for c, n, k, d, l in self._exp_rows] + [(c, n, k, d, l, "عقد/تجربة") for c, n, k, d, l in self._con_rows]
        export_table(self, "متابعة الموظفين", ["الرقم", "الموظف", "البند", "التاريخ", "أيام/دقائق", "القسم"], rows, "followup")


# ------------------------------------------------------------------ قواعد الرواتب
class RulesPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "قواعد الرواتب والإجازات", "تُطبَّق على كل كشوف الرواتب")
        f = rtl_form(QFormLayout()); self.days, self.ins, self.tax = QSpinBox(), QDoubleSpinBox(), QDoubleSpinBox()
        self.days.setRange(0, 90); self.ins.setRange(0, 50); self.tax.setRange(0, 60); self.ins.setDecimals(2); self.tax.setDecimals(2)
        f.addRow("رصيد الإجازة السنوية (يوم/سنة)", self.days); f.addRow("التأمين الاجتماعي على الموظف (%)", self.ins); f.addRow("ضريبة الدخل (%)، نسبة مبسّطة ثابتة", self.tax)
        self.workdays = QCheckBox("الإجازة السنوية تنحسب بأيام الدوام (بدون العطلة الأسبوعية والعطل الرسمية)"); f.addRow("", self.workdays)
        self.v.addLayout(f); self.v.addWidget(icon_btn("حفظ", self.save, "save", "#2563EB", "#2563EB", perm="payroll.rules", primary=True))
        self.v.addWidget(QLabel("التأمين = النسبة × (الأساسي بعد خصم الغياب + البدلات). الضريبة = النسبة × (الدخل بعد التأمين شاملاً الإضافي والمكافآت). للشرائح الضريبية المعقّدة راجع محاسبك. تغيير النسب يسري من الشهر الحالي، والأشهر السابقة تبقى بنسبها."))
        self.v.addStretch(); self.refresh()

    def refresh(self):
        self.days.setValue(int(self.repo.num_setting("annual_days", 21))); self.ins.setValue(self.repo.num_setting("ins_pct", 0)); self.tax.setValue(self.repo.num_setting("tax_pct", 0))
        self.workdays.setChecked(self.repo.setting("leave_count", "work") != "calendar")

    def save(self):
        if self.need("payroll.rules"):
            self.repo.set_setting("annual_days", self.days.value()); self.repo.set_ins_tax(self.ins.value(), self.tax.value())
            self.repo.set_setting("leave_count", "work" if self.workdays.isChecked() else "calendar")
            self.log("تعديل قواعد الرواتب"); say(self, "تم الحفظ")
