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
    def __init__(self, combo, compact=False):
        super().__init__(); self.combo = combo
        v = (QHBoxLayout if compact else QVBoxLayout)(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6); self.btns = []
        c = self.COLORS[bool(theme.DARK)]                   # 100.41.0: ألوان الوضع الحالي (بالليلي كان نص فاتح فوق بطاقة بيضاء)
        self.colors = c
        for i in range(combo.count()):
            key = combo.itemData(i); col, sub = ROLE_LOOK.get(str(key), ("#C99A2E", "قالب محفوظ"))
            b = QPushButton(); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(40 if compact else 52); b.setProperty("royal_fixed", True)
            if compact:                                       # 101.1.0: أزرار صغيرة بسطر واحد (الوصف بالتلميح) برأس صفحة الصلاحيات
                import html as _h
                tx = QLabel("<b style='font-size:13px;color:%s'>%s</b>" % (c["title"], _h.escape(combo.itemText(i))))
                tx.setProperty("royal_fixed", True); tx.setStyleSheet("background:transparent"); tx.setAttribute(Qt.WA_TransparentForMouseEvents)
                lay = QHBoxLayout(b); lay.setContentsMargins(14, 4, 14, 4); lay.addWidget(tx); b.setToolTip(T(sub))
                b.setMinimumWidth(tx.sizeHint().width() + 30)
                b.setStyleSheet("QPushButton{background:%s;border:1.5px solid %s;border-radius:18px}"
                                "QPushButton:hover{border-color:#7C5CFF}QPushButton:checked{background:%s;border:2px solid #5B3CC4}" % (c["bg"], c["border"], c["checked"]))
                b.clicked.connect(lambda _=False, i=i: (combo.setCurrentIndex(i), self._sync(i))); v.addWidget(b); self.btns.append(b)
                continue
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
        if compact:
            v.addStretch()
        combo.currentIndexChanged.connect(self._sync); self._sync(combo.currentIndex())

    # ألوان البطاقات لكل وضع — النص فوق الخلفية (والمختارة) تباينه ≥ 4.5:1 (انظر الاختبار)
    COLORS = {False: {"bg": "#FFFFFF", "checked": "#F1ECFF", "border": "#E2E8F0", "title": "#0F172A", "sub": "#475569"},
              True: {"bg": "#16213F", "checked": "#2B2552", "border": "#2F3B63", "title": "#F1F5F9", "sub": "#C3CBDD"}}

    def _sync(self, i):
        for k, b in enumerate(self.btns):
            b.setChecked(k == i)


class UserDialog(QDialog):
    """101.1.0 — صفحة صلاحيات المستخدم الكاملة (تُفتح بملء الشاشة): رأس فيه الاسم وطبيعة العمل و«نسخ من مستخدم» و«حفظ التغييرات»،
    بطاقات قوائم البرنامج، وتبويبات: «الصفحات والأزرار» (كل صفحة: ظاهرة/مخفية، البيانات داخلها، والأزرار مباشر/بموافقة المدير/ممنوع)،
    «طبيعة العمل والقيود» (الأقسام، ساعات الدخول، حد المبالغ، من يعتمد طلباته)، «الحساب وكلمة المرور»، «الصلاحيات الأساسية»
    و«الأعمدة والحقول». الحالة: cb (المفاتيح وظهور الأقسام)، acb (المنع التفصيلي)، apr («بموافقة المدير») وfgrid (درجات الحقول)."""
    def __init__(self, repo, user=None, actor=None):
        super().__init__(); self.repo, self.user, self.actor = repo, user, actor
        self.orig = dict(user) if user else None             # 100.39.1: نسخة الصف وقت الفتح (كشف تعديل من جهاز تاني)
        # 100.39.1: غير مدير النظام ما بيغيّر صلاحياته ولا دوره ولا قيوده بنفسه (الاسم وكلمة السر بس)
        self.self_locked = bool(user and actor and not perms.is_admin_user(actor)
                                and (str(actor.get("id", "")) == str(user.get("id", "")) or actor.get("username") == user.get("username")))
        self.change_note = ""; self.switch_to = None; self.apr = set(); self.board = None
        from PySide6.QtWidgets import QApplication, QGridLayout, QMenu, QTabWidget, QLineEdit as _LE
        from . import permspage as PP
        self.setLayoutDirection(QApplication.layoutDirection())
        self.setWindowTitle(T("صلاحيات المستخدم") if user else T("مستخدم جديد")); fit_window(self, 1366, 900, margin=0, min_w=0, min_h=0, cap_max=False)
        self.setObjectName("pp_root"); self.setProperty("royal_fixed", True); self.setStyleSheet(PP.qss(PP.pal()))
        u = user or {}
        try:
            all_users = repo.users()
        except Exception:
            all_users = []
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        # ================= الرأس
        head = QFrame(); head.setObjectName("pp_head"); hv = QVBoxLayout(head); hv.setContentsMargins(18, 12, 18, 10); hv.setSpacing(8)
        r1 = QHBoxLayout(); r1.setSpacing(12); hv.addLayout(r1)
        nm = u.get("full_name") or u.get("username") or T("مستخدم جديد")
        av = QLabel(str(nm).strip()[:1] or "+"); av.setObjectName("pp_avatar"); av.setFixedSize(56, 56); av.setAlignment(Qt.AlignCenter); r1.addWidget(av)
        nv = QVBoxLayout(); nv.setSpacing(2)
        nr = QHBoxLayout(); nr.setSpacing(10); self.name_lab = QLabel(nm); self.name_lab.setObjectName("pp_title"); nr.addWidget(self.name_lab)
        others = [x for x in all_users if user and str(x.get("id")) != str(u.get("id"))]
        if others:
            sb = QPushButton(T("تغيير المستخدم") + " (%d)" % len(others)); sb.setObjectName("pp_link"); sb.setCursor(Qt.PointingHandCursor)
            mn = QMenu(sb)
            for x in others:
                mn.addAction(x.get("full_name") or x.get("username"), lambda x=x: self.switch_user(x))
            sb.setMenu(mn); nr.addWidget(sb)
        nr.addStretch(); nv.addLayout(nr)
        scope0 = perms.scope(u) or set()
        try:
            deps = repo.departments()
        except Exception:
            deps = []
        dn = {d["id"]: d["name_ar"] for d in deps}
        bits = [u.get("username") or "", "، ".join(dn[i] for i in sorted(scope0) if i in dn) if scope0 else T("كل الأقسام")]
        if u.get("last_login"):
            bits.append(T("آخر دخول") + " " + str(u.get("last_login"))[:16])
        info = QLabel(" · ".join(b for b in bits if b)); info.setObjectName("pp_sub"); nv.addWidget(info)
        r1.addLayout(nv, 1)
        self.copy_btn = QPushButton(T("نسخ من مستخدم")); self.copy_btn.setObjectName("pp_ghost"); self.copy_btn.setCursor(Qt.PointingHandCursor)
        self.copy_btn.setToolTip(T("ينسخ الصفحات والأزرار والحقول من مستخدم آخر، دون الحساب والقيود"))
        cands = [x for x in all_users if str(x.get("id")) != str(u.get("id"))]
        if cands:
            cm = QMenu(self.copy_btn)
            for x in cands:
                cm.addAction(x.get("full_name") or x.get("username"), lambda x=x: self.copy_from_user(x))
            self.copy_btn.setMenu(cm)
        else:
            self.copy_btn.setEnabled(False)
        r1.addWidget(self.copy_btn)
        self.save_btn = QPushButton(T("حفظ التغييرات")); self.save_btn.setObjectName("pp_save"); self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.clicked.connect(self.save); self.save_btn.setDefault(True)
        cn = QPushButton(T("إغلاق دون حفظ")); cn.setObjectName("pp_ghost"); cn.setCursor(Qt.PointingHandCursor); cn.clicked.connect(self.reject)
        r1.addWidget(cn); r1.addWidget(self.save_btn)
        r2 = QHBoxLayout(); r2.setSpacing(8); hv.addLayout(r2)
        rl = QLabel(T("طبيعة العمل:")); rl.setObjectName("pp_h3"); r2.addWidget(rl)
        self.role = QComboBox(); [self.role.addItem(T(t), k) for k, (t, _) in perms.ROLES.items()]
        self.tpls = perms.templates(repo)
        for n in sorted(self.tpls):
            self.role.addItem(T("قالب") + ": " + n, "tpl:" + n)
        self.role.setParent(head); self.role.hide()            # القائمة مخفية ومصدر القيمة، والاختيار من البطاقات
        self.role_cards = RoleCards(self.role, compact=True)
        rs = QScrollArea(); rs.setWidget(self.role_cards); rs.setWidgetResizable(True); rs.setFrameShape(QFrame.NoFrame)
        rs.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); rs.setFixedHeight(self.role_cards.sizeHint().height() + 14)
        rs.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget {background:transparent}"); r2.addWidget(rs, 1)
        v.addWidget(head)
        # ================= حالة الصلاحيات (مربعات غير ظاهرة لظهور الأقسام والمنع التفصيلي؛ المفاتيح العامة ظاهرة بتبويبها)
        self.cb, self.acb = {}, {}
        hold = QWidget(self); hold.hide(); self._hold = hold       # مربعات الحالة أبناء عنصر مخفي (مش نوافذ مستقلة)
        sec_items = dict(next((it for g, it in perms.GROUPS if g == perms.SECTION_GROUP), []))
        groups = perms.MENU_GROUPS or [("الأقسام", tuple(k[4:] for k in sec_items))]
        self.page_groups, titles = [], {}
        for gname, keys in groups:
            keys = tuple(k for k in keys if perms.sec(k) in sec_items)
            if not keys:
                continue
            self.page_groups.append((gname, keys))
            for k in keys:
                lab = sec_items[perms.sec(k)]
                titles[k] = T(lab[5:] if lab.startswith("قسم: ") else lab)
                c = QCheckBox(hold); self.cb[perms.sec(k)] = c; c.toggled.connect(self._summary)
                for a, _ in perms.ACTIONS:
                    if a == "approve" and k not in perms.APPROVE_SECTIONS:
                        continue
                    ac = QCheckBox(hold); ac.setChecked(True); self.acb[(k, a)] = ac; ac.toggled.connect(self._summary); c.toggled.connect(ac.setEnabled)
        tabs = QTabWidget(); tabs.setObjectName("pp_tabs"); tabs.setDocumentMode(True); self.tabs = tabs
        # ---- (2) طبيعة العمل والقيود
        lt = QWidget(); lt.setObjectName("pp_tab"); ltv = QVBoxLayout(lt); ltv.setContentsMargins(18, 10, 18, 10); ltv.setSpacing(12)
        lsc = QScrollArea(); lsc.setObjectName("pp_scroll"); lsc.setWidget(lt); lsc.setWidgetResizable(True); lsc.setFrameShape(QFrame.NoFrame)
        cards_row = QHBoxLayout(); cards_row.setSpacing(12); ltv.addLayout(cards_row)

        def lcard(title, sub=""):
            f_ = PP.card(); fv = QVBoxLayout(f_); fv.setContentsMargins(16, 14, 16, 14); fv.setSpacing(8)
            t_ = QLabel(T(title)); t_.setObjectName("pp_h2"); fv.addWidget(t_)
            if sub:
                s_ = QLabel(T(sub)); s_.setObjectName("pp_sub"); s_.setWordWrap(True); fv.addWidget(s_)
            cards_row.addWidget(f_, 1); return fv
        dv = lcard("الأقسام والفروع", "يرى موظفي هذه الأقسام فقط")
        self.dept_all = QCheckBox(T("كل الأقسام")); self.dept_list = QListWidget(); self.dept_list.setMinimumHeight(150)
        for d in deps:
            it = QListWidgetItem(d["name_ar"]); it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if d["id"] in scope0 else Qt.Unchecked)
            it.setData(Qt.UserRole, d["id"]); self.dept_list.addItem(it)
        self.dept_all.toggled.connect(lambda on: self.dept_list.setEnabled(not on)); self.dept_all.setChecked(not scope0)
        dv.addWidget(self.dept_all); dv.addWidget(self.dept_list, 1)
        tv_ = lcard("الأوقات والمبالغ")
        self.hrs_on = QCheckBox(T("تقييد ساعات الدخول")); self.t1, self.t2 = QSpinBox(), QSpinBox()
        for tm in (self.t1, self.t2):
            tm.setRange(0, 23); tm.setSuffix(" " + T("ساعة")); tm.setMinimumWidth(96)
        spec = str(u.get("login_hours") or "")
        try:
            a1, a2 = [int(x.split(":")[0]) for x in spec.split("-", 1)] if "-" in spec else (8, 18)
        except ValueError:
            a1, a2 = 8, 18
        self.t1.setValue(a1); self.t2.setValue(a2); self.hrs_on.setChecked(bool(spec))
        tv_.addWidget(self.hrs_on)
        hr = QHBoxLayout(); hr.addWidget(QLabel(T("من"))); hr.addWidget(self.t1); hr.addWidget(QLabel(T("إلى"))); hr.addWidget(self.t2); hr.addStretch(); tv_.addLayout(hr)
        ml = QLabel(T("أقصى مبلغ لسلفة أو مكافأة")); ml.setObjectName("pp_h3"); tv_.addWidget(ml)
        self.max_amt = QDoubleSpinBox(); self.max_amt.setRange(0, 10 ** 8); self.max_amt.setDecimals(2); self.max_amt.setSpecialValueText(T("بلا حد")); self.max_amt.setValue(float(u.get("max_amount") or 0))
        tv_.addWidget(self.max_amt); tv_.addStretch()
        apv = lcard("من يعتمد طلباته", "طلبات «بموافقة المدير» تصل إلى المعتمد الأساسي والاحتياطي. مدير النظام يعتمد دائماً.")
        from .. import approvals
        cur_apr = approvals.approvers(repo, u.get("username")) if user else []
        names = [x for x in all_users if str(x.get("username")) != str(u.get("username") or "") and x.get("active", 1)]
        self.apr_main, self.apr_backup = QComboBox(), QComboBox()
        for i, cmb in enumerate((self.apr_main, self.apr_backup)):
            cmb.addItem(T("مدير النظام فقط") if i == 0 else T("بلا احتياطي"), "")
            for x in names:
                cmb.addItem(x.get("full_name") or x.get("username"), x.get("username"))
            if len(cur_apr) > i:
                cmb.setCurrentIndex(max(0, cmb.findData(cur_apr[i])))
            lab = QLabel(T("المعتمد الأساسي") if i == 0 else T("المعتمد الاحتياطي")); lab.setObjectName("pp_h3"); apv.addWidget(lab); apv.addWidget(cmb)
        self.apr_admin_only = not (actor is None or perms.is_admin_user(actor))
        if self.apr_admin_only:
            for cmb in (self.apr_main, self.apr_backup):
                cmb.setEnabled(False)
            n_ = QLabel(T("يحدد المعتمدين مدير النظام فقط.")); n_.setObjectName("pp_note"); n_.setWordWrap(True); apv.addWidget(n_)
        apv.addStretch()
        tc = PP.card(); tcv = QVBoxLayout(tc); tcv.setContentsMargins(16, 14, 16, 14); tcv.setSpacing(8)
        t_ = QLabel(T("قوالب طبيعة العمل")); t_.setObjectName("pp_h2"); tcv.addWidget(t_)
        h_ = QLabel(T("تملأ طبيعة العمل الصفحات والأزرار تلقائياً، ثم يمكن تعديل أي خيار، وحفظ الاختيار كقالب جديد باسم تحدده.")); h_.setObjectName("pp_sub"); h_.setWordWrap(True); tcv.addWidget(h_)
        tr = QHBoxLayout(); b1 = QPushButton(T("حفظ كقالب جديد")); b1.setObjectName("pp_ghost"); b1.clicked.connect(self.save_tpl)
        b2 = QPushButton(T("حذف القالب")); b2.setObjectName("pp_ghost"); b2.clicked.connect(self.del_tpl); tr.addWidget(b1); tr.addWidget(b2); tr.addStretch(); tcv.addLayout(tr)
        st_ = QLabel(T("ملخّص الصلاحيات")); st_.setObjectName("pp_h2"); tcv.addWidget(st_)
        self.sum = QLabel(); self.sum.setWordWrap(True); self.sum.setTextFormat(Qt.RichText); self.sum.setObjectName("pp_h3"); tcv.addWidget(self.sum)
        ltv.addWidget(tc); ltv.addStretch()
        # ---- (3) الحساب وكلمة المرور
        at = QWidget(); at.setObjectName("pp_tab"); atv = QHBoxLayout(at); atv.setContentsMargins(18, 10, 18, 10); atv.setSpacing(12)
        acc = PP.card(); acv = QVBoxLayout(acc); acv.setContentsMargins(18, 14, 18, 14); acv.setSpacing(8)
        tt = QLabel(T("بيانات الحساب")); tt.setObjectName("pp_h2"); acv.addWidget(tt)
        f = rtl_form(QFormLayout()); acv.addLayout(f)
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
            old = QLabel(T("محفوظة ومشفّرة: لا تُعرض حفاظاً على الأمان")); old.setObjectName("pp_sub"); f.addRow(T("كلمة المرور الحالية"), old)
        f.addRow(T("كلمة سر جديدة") if user else T("كلمة المرور"), self.pw); f.addRow("", self.strength); f.addRow(T("تأكيد كلمة المرور"), self.pw2); f.addRow("", self.match)
        gr = QHBoxLayout(); bgen = QPushButton(T("توليد كلمة سر")); bgen.setObjectName("pp_ghost"); bgen.clicked.connect(self._gen_pw)
        bcp = QPushButton(T("نسخ")); bcp.setObjectName("pp_ghost"); bcp.clicked.connect(self._copy_pw)
        gr.addWidget(bgen); gr.addWidget(bcp); gr.addStretch(); acv.addLayout(gr); acv.addStretch()
        atv.addWidget(acc, 3)
        stc = PP.card(); stv = QVBoxLayout(stc); stv.setContentsMargins(18, 14, 18, 14); stv.setSpacing(10)
        t2 = QLabel(T("حالة الحساب")); t2.setObjectName("pp_h2"); stv.addWidget(t2)
        self.active = QCheckBox(T("حساب نشط")); self.active.setChecked(bool(u.get("active", 1))); stv.addWidget(self.active)
        self.force = QCheckBox(T("يغيّر كلمة المرور أول ما يدخل")); stv.addWidget(self.force)
        try:
            self.force.setChecked(bool(user) and repo.setting("pwforce_" + str(u.get("username", "")).lower(), "") == "1")
        except Exception:
            pass
        stv.addStretch(); atv.addWidget(stc, 2)
        # ---- (4) الصلاحيات الأساسية (المفاتيح العامة والحسّاسة)
        gt = QWidget(); gt.setObjectName("pp_tab"); gil = QVBoxLayout(gt); gil.setContentsMargins(18, 10, 18, 10); gil.setSpacing(10)
        gsc = QScrollArea(); gsc.setObjectName("pp_scroll"); gsc.setWidget(gt); gsc.setWidgetResizable(True); gsc.setFrameShape(QFrame.NoFrame)
        note = QLabel(T("الصلاحيات الأساسية لكل مجموعة، والبيانات الحساسة. الصفحة المسموح بها في «الصفحات والأزرار» تعمل حتى لو كانت صلاحيتها العامة غير مفعّلة."))
        note.setWordWrap(True); note.setObjectName("pp_sub"); gil.addWidget(note)
        sc_ = PP.card(); scl = QGridLayout(sc_); scl.setContentsMargins(16, 12, 16, 12); scl.setHorizontalSpacing(16)
        h0 = QLabel(T("بيانات حسّاسة")); h0.setObjectName("pp_h2"); scl.addWidget(h0, 0, 0, 1, 2)
        for n_, (k, (t, sub)) in enumerate(SENSITIVE.items()):
            c = QCheckBox(T(t)); c.setToolTip(T(sub)); self.cb[k] = c; c.toggled.connect(self._summary); scl.addWidget(c, 1 + n_ // 2, n_ % 2)
        gil.addWidget(sc_)
        grid = QGridLayout(); grid.setHorizontalSpacing(12); grid.setVerticalSpacing(12); gil.addLayout(grid); n_ = 0
        for gname, items in perms.GROUPS:
            if gname == perms.SECTION_GROUP:
                continue
            g = PP.card(); gg = QVBoxLayout(g); gg.setContentsMargins(16, 12, 16, 12)
            gl_ = QLabel(T(gname)); gl_.setObjectName("pp_h3"); gg.addWidget(gl_)
            for k, t in items:
                if k in SENSITIVE:
                    continue
                c = QCheckBox(T(t)); self.cb[k] = c; gg.addWidget(c); c.toggled.connect(self._summary)
            gg.addStretch(); grid.addWidget(g, n_ // 3, n_ % 3); n_ += 1
        gil.addStretch()
        # ---- (5) 100.41.0: الأعمدة والحقول — درجة كل حقل حسّاس (مخفي/مقنّع/عرض/تعديل)
        from .fieldperms_ui import FieldGrid
        own = FP.parse_json(u.get("field_perms") or "")
        g0 = perms.parse(user) if user else set()
        self.fgrid = FieldGrid(FP.levels(user) if user else None, FP.defaults(g0) if user else None, own, all_users,
                               owner=(u.get("full_name") or u.get("username") or ""))
        self.fgrid.changed.connect(self._summary)
        # ---- (1) الصفحات والأزرار (بعد ما كل الحالة صارت جاهزة)
        self.board = PP.Board(self, self.page_groups, titles) if self.page_groups else None
        if self.board is not None:
            v.addWidget(self.board.cards)
            tabs.addTab(self.board, T("الصفحات والأزرار"))
        tabs.addTab(lsc, T("طبيعة العمل والقيود"))
        tabs.addTab(at, T("الحساب وكلمة المرور"))
        tabs.addTab(gsc, T("الصلاحيات الأساسية"))
        tabs.addTab(self.fgrid, T("الأعمدة والحقول").replace("&", "&&"))      # «&» بالإنجليزي كانت تنقلب لخط تحت حرف
        v.addWidget(tabs, 1)
        # ================= الشريط السفلي
        foot = QFrame(); foot.setObjectName("pp_head"); fh = QHBoxLayout(foot); fh.setContentsMargins(18, 8, 18, 8)
        self.lock_note = QLabel(T("هذا حسابك: يمكنك تغيير اسمك وكلمة سرك فقط. يغيّر مدير النظام الصلاحيات والقيود."))
        self.lock_note.setWordWrap(True); self.lock_note.setStyleSheet("color:#B45309;font-weight:800"); self.lock_note.setVisible(self.self_locked)
        fh.addWidget(self.lock_note, 1)
        v.addWidget(foot); foot.setVisible(self.self_locked)
        # ================= تعبئة الحالة
        have = perms.parse(user) if user else set()
        key = (user or {}).get("role", "viewer")
        self.role.setCurrentIndex(max(0, self.role.findData(key)))
        self.role.currentIndexChanged.connect(self.apply_role)
        if user:
            self.set_checks(have)
        else:
            self.apply_role()
            tabs.setCurrentIndex(tabs.indexOf(at))
        self._pw_check(); self._summary()
        self._rows = [(pr, []) for pr in self.board.page_rows.values()] if self.board is not None else []
        if self.self_locked:
            for w_ in [self.role_cards, self.copy_btn, self.dept_all, self.dept_list, self.hrs_on, self.t1, self.t2, self.max_amt, self.active,
                       b1, b2, gt, self.fgrid, self.apr_main, self.apr_backup]:
                w_.setEnabled(False)
            self._summary()
        self._clean = self._state()

    def exec(self):
        self.setWindowState(self.windowState() | Qt.WindowMaximized)     # صفحة كاملة، مش نافذة صغيرة
        return super().exec()

    # ---------- حالة عامة للوحة
    def is_admin_role(self):
        return self.role.currentData() == "admin"

    def locked(self):
        return self.self_locked

    @property
    def find(self):
        return self.board.find if self.board is not None else None

    def _filter_rows(self, text):
        if self.board is not None:
            self.board.find.setText(text or "")

    def switch_user(self, other):
        if self._dirty() and not ask(self, "توجد تغييرات غير محفوظة على هذا المستخدم. الانتقال دون حفظ؟"):
            return
        self.switch_to = other; self.reject()

    def _state(self):
        return (tuple(sorted(self.checked())), tuple(sorted(self.fgrid.levels().items())), self.role.currentData(), self.fn.text(), self.pw.text(),
                self.active.isChecked(), self.dept_all.isChecked(), self.max_amt.value(), self.hrs_on.isChecked(), self.t1.value(), self.t2.value(),
                self.apr_main.currentData(), self.apr_backup.currentData())

    def _dirty(self):
        return getattr(self, "_clean", None) is not None and self._state() != self._clean

    def copy_from_user(self, other):
        """ينسخ الصفحات والأزرار والحقول («بموافقة المدير» معها) من مستخدم آخر."""
        if self.self_locked:
            return
        role = str(other.get("role") or "custom")
        self.role.blockSignals(True)
        self.role.setCurrentIndex(max(0, self.role.findData(role if role in perms.ROLES else "custom")))
        self.role.blockSignals(False); self.role_cards._sync(self.role.currentIndex())
        g = perms.parse(other)
        if "*" in g:
            self.apply_role(); return
        self.set_checks(g)
        for c in self.cb.values():
            c.setEnabled(True)
        for (sk, a), ac in self.acb.items():
            ac.setEnabled(self.cb[perms.sec(sk)].isChecked())
        lv = FP.levels(other)
        self.fgrid.set_base(FP.defaults(self.checked()))
        if lv is not None:
            self.fgrid.set_all(lv, touch=False); self.fgrid.touched = set(FP.parse_json(other.get("field_perms") or ""))
        self._summary()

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
        self.apr = set() if allp else {k for k in have if perms.is_apr_key(k)}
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
            self._summary(); return
        if str(r).startswith("tpl:"):
            self.set_checks(set(self.tpls.get(str(r)[4:], [])))
        else:
            self.set_checks({"*"} if perms.ROLES[r][1] == ["*"] else set(perms.ROLES[r][1]))
        if r != "admin":
            for c in self.cb.values():
                c.setEnabled(True)
            for (sk, a), ac in self.acb.items():
                ac.setEnabled(self.cb[perms.sec(sk)].isChecked())
        self._summary()

    def checked(self):
        out = {k for k, c in self.cb.items() if c.isChecked()}
        out |= {"-" + perms.act_key(sk, a) for (sk, a), ac in self.acb.items() if not ac.isChecked() and self.cb[perms.sec(sk)].isChecked()}
        # 101.1.0: «بموافقة المدير» بس للعمليات المسموحة والحقول اللي إلها «تعديل»
        lv = self.fgrid.levels() if hasattr(self, "fgrid") else {}
        base = set(out)
        for k in self.apr:
            if k.startswith(perms.FIELD_APR):
                if lv.get(k[len(perms.FIELD_APR):], FP.EDIT) >= FP.EDIT:
                    out.add(k)
            elif perms.can(base, perms.APPROVAL_BASE.get(k[len(perms.APR_PREFIX):], "-")):
                out.add(k)
        return out

    def _summary(self, *_):
        if not hasattr(self, "sum"):
            return
        fg = getattr(self, "fgrid", None)
        if self.role.currentData() == "admin":
            if fg is not None:
                fg.set_base(FP.defaults({"*"})); fg.setEnabled(False)
            self.sum.setText(T("مدير النظام: يطّلع على كل الأقسام ويملك كل الصلاحيات."))
        else:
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
            apr = [T(perms.APPROVAL_LABEL[k[4:]]) for k in sorted(g) if k.startswith(perms.APR_PREFIX) and k[4:] in perms.APPROVAL_LABEL]
            apr += [T(FP.LABEL[k[len(perms.FIELD_APR):]]) for k in sorted(g) if k.startswith(perms.FIELD_APR)]
            txt = "<b>%s</b> %s" % (T("يطّلع على %d صفحة من %d.") % (len(vis), tot), (T("يستطيع:") + " " + T("، ").join(can_) + ".") if can_ else "")
            if apr:
                txt += "  <b style='color:#92560A'>%s</b> %s." % (T("بموافقة المدير:"), T("، ").join(apr))
            if deny:
                txt += "  <b style='color:#B42318'>%s</b> %s." % (T("ممنوع:"), T("، ").join(deny))
            self.sum.setText(txt)
        if getattr(self, "board", None) is not None:
            self.board.refresh()

    def save_tpl(self):
        name, ok = QInputDialog.getText(self, T("قالب طبيعة العمل"), T("اسم القالب (مثال: مشرف الفرع الشمالي):"))
        if ok:
            try:
                perms.save_template(self.repo, name, self.checked())
            except ValueError as e:
                return say(self, str(e), True)
            say(self, "تم حفظ القالب «%s». يظهر في «طبيعة العمل» عند فتح الصفحة من جديد." % name.strip(), False)

    def del_tpl(self):
        r = str(self.role.currentData())
        if not r.startswith("tpl:"):
            return say(self, "اختر قالباً من «طبيعة العمل» أولاً.", True)
        perms.delete_template(self.repo, r[4:]); say(self, "تم حذف القالب. أعد فتح الصفحة لتحديث القائمة.", False)

    def save(self):
        if self.pw.text() and self.pw2.text() != self.pw.text():
            return say(self, "كلمة المرور والتأكيد غير متطابقين.", True)
        role = self.role.currentData(); allp = role in perms.ROLES and perms.ROLES[role][1] == ["*"]
        checked = {"*"} if allp else self.checked()
        pstr, xstr = perms.encode(checked)
        if role != "admin" and not allp:
            base = set(perms.ROLES.get(role, ("", []))[1])
            plain = {k for k in checked if not k.startswith("-act.") and not perms.is_apr_key(k)}   # «بموافقة المدير» فوق الدور ما بتغيّر اسمه
            same = plain == perms.effective(base) and \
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
            # 100.39.1: ولا فوق قيوده. 101.1.0: ولا يشيل «بموافقة المدير» اللي عليه هو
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
            if not self.self_locked and not self.apr_admin_only:          # 101.1.0: سلسلة المعتمدين (مدير النظام فقط يغيّرها)
                from .. import approvals
                want = [x for x in (self.apr_main.currentData(), self.apr_backup.currentData()) if x]
                if want != approvals.approvers(self.repo, uname):
                    approvals.set_approvers(self.repo, uname, want)
                    if self.user:
                        self.change_note = "، ".join(x for x in (self.change_note, "المعتمدون") if x)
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
        while u:
            d = UserDialog(self.repo, u, actor=self._actor())
            if d.exec() == QDialog.Accepted:
                self.log("تعديل المستخدم %s%s" % (u["username"], (" — " + d.change_note) if d.change_note else "")); self.refresh()
                w = self.window()
                me = getattr(w, "user", None) or {}
                if hasattr(w, "acct_recheck") and str(me.get("id", "")) == str(u.get("id")):     # حسابي أنا: كلمة السر الجديدة ما بتقفل
                    w.acct_recheck(own=True)
            nxt = getattr(d, "switch_to", None); d.deleteLater()  # 101.1.0: «تغيير المستخدم» من رأس صفحة الصلاحيات
            u = next((x for x in self.repo.users() if str(x.get("id")) == str(nxt.get("id"))), None) if nxt else None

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
