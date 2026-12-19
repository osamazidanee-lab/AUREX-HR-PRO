# -*- coding: utf-8 -*-
"""100.33.0 — صفحات الرواتب الجديدة (التصاميم ١٨–٢٠ و٢٤):
• كشف حساب الموظفين: المدين (سلف، عُهد، خصومات) والدائن (أقساط مسدّدة، دفعات، مستحقات) والرصيد «له/عليه»، مع Excel تصدير واستيراد.
• الزيادات والترقيات: لموظف أو قسم أو للكل، بنسبة أو مبلغ أو راتب جديد، من تاريخ، مع معاينة الأثر قبل الاعتماد وسجل لكل موظف.
• إقفال رواتب الشهر: مراجعة ← اعتماد ← دفع ← إقفال، فحص قبل الاعتماد، وبعد الإقفال الكشف بيضل زي ما انقفل.
• تكلفة الرواتب: كل شهر بالسنة وكل قسم ونسبة الإضافي."""
from datetime import date

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import (QComboBox, QDateEdit, QHeaderView, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import attendance as A, export, fieldperms as FP
from ..i18n import T, get_lang
from . import theme
from .pages import (Page, emp_names, export_table, fill, hero_stat, make_table, month_choices, page_levels, run_bg, rtl_form, say,
                    table_fields)


def _money(v):
    return "{:,.2f}".format(float(v or 0))


def _bal_text(b):
    return (T("له %s") % _money(b)) if b > 0.004 else ((T("عليه %s") % _money(-b)) if b < -0.004 else T("مسدّد"))


def _bal_item(b):
    it = QTableWidgetItem(_bal_text(b)); it.setTextAlignment(Qt.AlignCenter)
    f = it.font(); f.setBold(True); it.setFont(f)
    if b > 0.004:
        it.setForeground(QColor("#166534")); it.setBackground(QColor("#DCFCE7"))
    elif b < -0.004:
        it.setForeground(QColor("#B91C1C")); it.setBackground(QColor("#FEE2E2"))
    else:
        it.setForeground(QColor("#64748B"))
    return it


def _card(title=""):
    f = QFrame(); f.setObjectName("card"); v = QVBoxLayout(f); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(8)
    if title:
        t = QLabel(T(title)); t.setStyleSheet("font-size:15px;font-weight:900"); v.addWidget(t)
    return f, v


# ====================================================================== كشف حساب الموظفين
class LedgerPage(Page):
    HEAD = ["الرقم", "الموظف", "القسم", "إجمالي المدين", "إجمالي الدائن", "الرصيد"]
    SHEAD = ["التاريخ", "البيان", "المرجع", "مدين", "دائن", "الرصيد"]
    # 100.41.0: أرصدة الموظفين (سلف، عُهد، دفعات) بتتبع حقل «السلف والأقساط»
    FIELD_HEADERS = {h: "loans" for h in ("إجمالي المدين", "إجمالي الدائن", "الرصيد", "مدين", "دائن")}

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "كشف حساب الموظفين", "المدين = سلف، عُهد، خصومات · الدائن = أقساط مسدّدة، دفعات، مستحقات · الرصيد: له أو عليه")
        self.c_d = hero_stat(self, "إجمالي المدين"); self.c_c = hero_stat(self, "إجمالي الدائن"); self.c_b = hero_stat(self, "صافي الرصيد"); self.c_o = hero_stat(self, "عليهم رصيد")
        top = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText(T("رقم أو اسم…")); self.q.setClearButtonEnabled(True); self.q.textChanged.connect(self._filter); top.addWidget(self.q, 1)
        self.only = QComboBox(); [self.only.addItem(T(t), k) for t, k in (("كل الموظفين", "all"), ("من لديهم حركات", "mov"), ("عليهم رصيد", "owe"), ("لهم رصيد", "due"))]
        self.only.currentIndexChanged.connect(self._filter); top.addWidget(self.only)
        for text, fn, perm in (("استيراد Excel", self.on_import, "payroll"), ("إضافة حركة يدوية", self.on_add, "payroll"), ("تصدير", self.on_export, "export")):
            b = QPushButton(T(text) if text != "تصدير" else T("تصدير")); b.setProperty("perm", perm); b.clicked.connect(fn); top.addWidget(b)
        self.v.addLayout(top)
        body = QHBoxLayout(); body.setSpacing(12)
        lc_, lv = _card("أرصدة الموظفين")
        self.t = make_table([T(h) for h in self.HEAD]); self.t.itemSelectionChanged.connect(self._show); lv.addWidget(self.t, 1)
        body.addWidget(lc_, 5)
        rc, rv = _card()
        self.st_title = QLabel(T("اختر موظفاً لعرض كشف حسابه")); self.st_title.setStyleSheet("font-size:15px;font-weight:900"); rv.addWidget(self.st_title)
        self.st_bal = QLabel(""); rv.addWidget(self.st_bal)
        self.st = make_table([T(h) for h in self.SHEAD]); rv.addWidget(self.st, 1)
        _hh = self.st.horizontalHeader()                       # 100.53.0: «البيان» ياخد المساحة والباقي على قد محتواه (كان العنوان مقصوص)
        for _c in range(len(self.SHEAD)):
            _hh.setSectionResizeMode(_c, QHeaderView.Stretch if _c == 1 else QHeaderView.ResizeToContents)
        sb = QHBoxLayout()
        b1 = QPushButton(T("إضافة حركة للموظف")); b1.setProperty("perm", "payroll"); b1.clicked.connect(lambda: self.on_add(self._cur_emp()))
        b2 = QPushButton(T("حذف الحركة")); b2.setProperty("perm", "payroll"); b2.clicked.connect(self.on_del_move)
        b3 = QPushButton(T("طباعة")); b3.setProperty("perm", "export"); b3.clicked.connect(self.print_statement)
        b4 = QPushButton("Excel"); b4.setProperty("perm", "export"); b4.clicked.connect(self.xlsx_statement)
        for b in (b1, b2, b3, b4):
            sb.addWidget(b)
        sb.addStretch(); rv.addLayout(sb)
        body.addWidget(rc, 4); self.v.addLayout(body, 1)
        self.rows, self.emps, self._stmt = [], [], []
        self.refresh()

    # ---- البيانات
    def refresh(self):
        def work():
            emps = self.repo.employees(active_only=False); bal = self.repo.ledger_balances()
            deps = {d["id"]: d["name_ar"] for d in self.repo.departments()}
            return emps, bal, deps

        def done(res, err):
            if err:
                return say(self, "تعذّر تحميل الأرصدة: %s" % err, True)
            emps, bal, deps = res
            cur = (self._cur_emp() or {}).get("id")
            self.emps = emps
            self.rows = [(e, deps.get(e.get("dept_id"), ""), bal.get(e["id"], (0.0, 0.0))) for e in emps]
            self._fill()
            if cur is not None:                                   # يرجع يفتح كشف نفس الموظف بعد الإضافة/الحذف
                for i, (e, _, _) in enumerate(self.rows):
                    if e["id"] == cur:
                        self.t.selectRow(i); self._show(); break
        run_bg(self, work, done)

    def _fill(self):
        data = [(e["code"], e["name"], dn, _money(d), _money(c), "") for e, dn, (d, c) in self.rows]
        fill(self.t, data)
        for i, (e, dn, (d, c)) in enumerate(self.rows):
            self.t.setItem(i, 5, _bal_item(round(c - d, 2)))
            for j, col in ((3, "#B91C1C"), (4, "#047857")):
                self.t.item(i, j).setForeground(QColor(col))
        table_fields(self, self.t, {3: "loans", 4: "loans", 5: "loans"}); lv = page_levels(self)
        td = sum(d for _, _, (d, c) in self.rows); tc = sum(c for _, _, (d, c) in self.rows)
        self.c_d.big.setText(FP.agg(lv, "loans", _money(td), "—")); self.c_c.big.setText(FP.agg(lv, "loans", _money(tc), "—"))
        self.c_b.big.setText(FP.agg(lv, "loans", _bal_text(round(tc - td, 2)), "—"))
        self.c_o.big.setText(str(sum(1 for _, _, (d, c) in self.rows if c - d < -0.004)))
        self._filter()

    def _filter(self, *_):
        q = self.q.text().strip().lower(); mode = self.only.currentData()
        for i, (e, dn, (d, c)) in enumerate(self.rows):
            b = c - d
            ok = (not q or q in ("%s %s" % (e["code"], e["name"])).lower()) and (
                mode == "all" or (mode == "mov" and (d or c)) or (mode == "owe" and b < -0.004) or (mode == "due" and b > 0.004))
            self.t.setRowHidden(i, not ok)

    def _cur_emp(self):
        r = self.t.currentRow()
        return self.rows[r][0] if 0 <= r < len(self.rows) else None

    def _show(self):
        e = self._cur_emp()
        if not e:
            return
        self._stmt = self.repo.ledger(e["id"])
        data = [(r["day"], r["memo"], r["ref"], _money(r["debit"]) if r["debit"] else "—", _money(r["credit"]) if r["credit"] else "—", "") for r in self._stmt]
        fill(self.st, data)
        for i, r in enumerate(self._stmt):
            self.st.setItem(i, 5, _bal_item(r["bal"]))
            self.st.item(i, 3).setForeground(QColor("#B91C1C")); self.st.item(i, 4).setForeground(QColor("#047857"))
            self.st.item(i, 1).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        table_fields(self, self.st, {3: "loans", 4: "loans", 5: "loans"})
        bal = self._stmt[-1]["bal"] if self._stmt else 0.0
        self.st_title.setText(T("كشف حساب «%s»، رقم %s") % (e["name"], e["code"]))
        self.st_bal.setText(FP.agg(page_levels(self), "loans", _bal_text(bal) + " ₪", "")); self.st_bal.setStyleSheet("font-size:16px;font-weight:900;color:%s" % ("#166534" if bal > 0 else "#B91C1C" if bal < 0 else "#64748B"))

    # ---- الحركات
    def on_add(self, emp=None):
        if not self.need("payroll") or not self.need_act("add"):
            return
        d = MoveDialog(self, self.emps, emp)
        if d.exec() == QDialog.Accepted:
            try:
                self.repo.ledger_add(*d.values(), by=self.username)
            except ValueError as ex:
                return say(self, str(ex), True)
            self.log("حركة كشف حساب: %s" % d.memo.text()); self.refresh()

    def on_del_move(self):
        r = self.st.currentRow()
        if not (0 <= r < len(self._stmt)) or not self.need("payroll") or not self.need_act("delete"):
            return
        mv = self._stmt[r]
        if not mv.get("id"):
            return say(self, "هذه الحركة من السلف: تُعدَّل من صفحة «السلف والقروض».", True)
        from .pages import ask
        if ask(self, T("حذف الحركة «%s» بمبلغ %s؟") % (mv["memo"], FP.agg(page_levels(self), "loans", _money(mv["debit"] or mv["credit"]), FP.MASKED))):
            self.repo.ledger_delete(mv["id"]); self.log("حذف حركة كشف حساب #%s" % mv["id"]); self.refresh()

    # ---- Excel
    def on_export(self):
        rows = [(e["code"], e["name"], dn, round(d, 2), round(c, 2), _bal_text(round(c - d, 2))) for i, (e, dn, (d, c)) in enumerate(self.rows) if not self.t.isRowHidden(i)]
        export_table(self, "كشف حساب الموظفين", [T(h) for h in self.HEAD], rows, "ledger_%s" % date.today().isoformat())

    def on_import(self):
        """استيراد حركات من Excel: الرقم · التاريخ · البيان · مدين · دائن · المرجع (أي ترتيب، حسب عناوين الأعمدة)."""
        if not self.need("payroll") or not self.need_act("add"):
            return
        path, _ = QFileDialog.getOpenFileName(self, T("استيراد Excel"), "", "Excel (*.xlsx)")
        if not path:
            return
        try:
            heads, rows = export.from_xlsx(path)
        except Exception as e:
            return say(self, "تعذّر فتح الملف: %s" % e, True)
        res = import_moves(self.repo, heads, rows, self.username)
        msg = T("أُضيفت %d حركة.") % res["added"]
        if res["failed"]:
            msg += "\n" + T("لم تُضف %d:") % len(res["failed"]) + "\n" + "\n".join("• %s" % f for f in res["failed"][:12])
        say(self, msg, bool(res["failed"])); self.log("استيراد حركات كشف حساب (%d)" % res["added"]); self.refresh()

    def _stmt_rows(self):
        return [(r["day"], r["memo"], r["ref"], round(r["debit"], 2), round(r["credit"], 2), _bal_text(r["bal"])) for r in self._stmt]

    def print_statement(self):
        e = self._cur_emp()
        if not e or not self.need("export"):
            return say(self, "اختر موظفاً أولاً") if not e else None
        export_table(self, "كشف حساب %s (%s)" % (e["name"], e["code"]), [T(h) for h in self.SHEAD], self._stmt_rows(), "statement_%s" % e["code"])

    def xlsx_statement(self):
        e = self._cur_emp()
        if not e:
            return say(self, "اختر موظفاً أولاً")
        from .pages import export_xlsx
        export_xlsx(self, "كشف حساب %s (%s)" % (e["name"], e["code"]), [T(h) for h in self.SHEAD], self._stmt_rows(), "statement_%s" % e["code"])


def import_moves(repo, heads, rows, by=""):
    """يقرأ صفوف Excel لحركات كشف الحساب. العناوين المقبولة: الرقم/رقم الموظف، التاريخ، البيان، مدين، دائن، المرجع."""
    alias = {"code": ("الرقم", "رقم الموظف", "code", "Code", "No"), "day": ("التاريخ", "date", "Date"), "memo": ("البيان", "الوصف", "memo", "Description"),
             "debit": ("مدين", "debit", "Debit"), "credit": ("دائن", "credit", "Credit"), "ref": ("المرجع", "ref", "Ref")}
    from .. import i18n
    idx = {}
    for k, names in alias.items():                    # 100.35.3: كمان عناوين النسخة الإنجليزية (اللي البرنامج نفسه بيصدّرها)
        names = {str(n).strip().lower() for n in names} | {str(i18n.T(n, "en")).strip().lower().rstrip(".") for n in names}
        for i, h in enumerate(heads):
            if str(h or "").strip().lower().rstrip(".") in names:
                idx[k] = i; break
    out = {"added": 0, "failed": []}
    if "code" not in idx or ("debit" not in idx and "credit" not in idx):
        out["failed"].append(T("يجب أن يحتوي الملف على عمود «الرقم» وعمود «مدين» أو «دائن»")); return out
    by_code = {str(e["code"]).strip(): e for e in repo.employees(active_only=False)}

    def num(v):
        try:
            return float(str(v or 0).replace(",", "").strip() or 0)
        except ValueError:
            return -1.0
    for n, r in enumerate(rows, 2):
        g = lambda k: (r[idx[k]] if k in idx and idx[k] < len(r) else "")
        code = str(g("code") or "").strip()
        if code.endswith(".0"):
            code = code[:-2]
        if not code:
            continue
        e = by_code.get(code)
        if not e:
            out["failed"].append(T("سطر %d: الرقم %s غير موجود") % (n, code)); continue
        dv, cv = num(g("debit")), num(g("credit"))
        if dv < 0 or cv < 0 or (not dv and not cv):
            out["failed"].append(T("سطر %d: المبلغ غير صحيح") % n); continue
        day = g("day")
        day = day.date().isoformat() if hasattr(day, "date") else (str(day)[:10] if day else date.today().isoformat())
        try:
            date.fromisoformat(day)
        except ValueError:
            out["failed"].append(T("سطر %d: يجب أن يكون التاريخ بصيغة yyyy-mm-dd") % n); continue
        try:
            repo.ledger_add(e["id"], day, str(g("memo") or T("حركة مستوردة")), str(g("ref") or ""), dv, cv, by); out["added"] += 1
        except ValueError as ex:
            out["failed"].append(T("سطر %d: %s") % (n, ex))
    return out


class MoveDialog(QDialog):
    """حركة يدوية: الموظف، التاريخ، البيان، مدين أو دائن، المرجع."""
    def __init__(self, parent, emps, emp=None):
        super().__init__(parent); self.setWindowTitle(T("حركة يدوية")); self.setMinimumWidth(440)
        f = rtl_form(QFormLayout(self))
        from .hr_pages import PickCombo
        self.emp = PickCombo(); self.emp.setEditable(True)                 # 100.51.1: النص المكتوب هو المعتمد
        for e in emps:
            self.emp.addItem("%s · %s" % (e["code"], e["name"]), e["id"])
        if emp:
            self.emp.setCurrentIndex(max(0, self.emp.findData(emp["id"])))
        from PySide6.QtCore import QDate
        self.day = QDateEdit(QDate.currentDate()); self.day.setCalendarPopup(True); self.day.setDisplayFormat("yyyy-MM-dd")
        self.memo = QLineEdit(); self.memo.setPlaceholderText(T("مثال: عهدة لابتوب، دفعة نقدية، تسوية"))
        self.kind = QComboBox(); self.kind.addItem(T("مدين: على الموظف (سلفة، عهدة، خصم)"), "d"); self.kind.addItem(T("دائن: للموظف (دفعة، مستحق، إرجاع)"), "c")
        self.amt = QDoubleSpinBox(); self.amt.setRange(0, 10 ** 8); self.amt.setDecimals(2)
        self.ref = QLineEdit()
        for lab, w in (("الموظف", self.emp), ("التاريخ", self.day), ("البيان", self.memo), ("النوع", self.kind), ("المبلغ", self.amt), ("المرجع", self.ref)):
            f.addRow(T(lab), w)
        from PySide6.QtWidgets import QDialogButtonBox
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel); bb.accepted.connect(self._ok); bb.rejected.connect(self.reject); f.addRow(bb)

    def _ok(self):
        if self.emp.currentData() is None or self.amt.value() <= 0 or not self.memo.text().strip():
            return say(self, "اختار الموظف واكتب البيان والمبلغ.", True)
        self.accept()

    def values(self):
        a = self.amt.value(); d = self.kind.currentData() == "d"
        return (self.emp.currentData(), self.day.date().toString("yyyy-MM-dd"), self.memo.text().strip(), self.ref.text().strip(), a if d else 0.0, 0.0 if d else a)


# ====================================================================== الزيادات والترقيات
class RaisesPage(Page):
    # 100.41.0: كل مبالغ الصفحة هي «الراتب الأساسي والأجر» — عناوين سجل الزيادات العامة بتتبعه بالتصدير
    FIELD_HEADERS = {"من": "base_salary", "إلى": "base_salary", "التغيير": "base_salary", "الزيادة": "base_salary", "آخر زيادة": "base_salary"}

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الزيادات والترقيات", "تُحفظ كل زيادة في سجل الموظف، ويحتسبها الكشف تلقائياً من تاريخ سريانها")
        self.c_n = hero_stat(self, "تشملهم"); self.c_m = hero_stat(self, "زيادة التكلفة بالشهر"); self.c_y = hero_stat(self, "بالسنة")
        body = QHBoxLayout(); body.setSpacing(12)
        lc_, lv = _card("١ · من تشمل الزيادة؟")
        self.scope = QComboBox(); [self.scope.addItem(T(t), k) for t, k in (("موظف واحد", "emp"), ("قسم", "dept"), ("كل الموظفين", "all"))]
        from .hr_pages import PickCombo
        self.who = PickCombo(); self.who.setEditable(True); lv.addWidget(self.scope); lv.addWidget(self.who)
        t2 = QLabel(T("٢ · كم الزيادة؟")); t2.setStyleSheet("font-size:15px;font-weight:900"); lv.addWidget(t2)
        self.mode = QComboBox(); [self.mode.addItem(T(t), k) for t, k in (("نسبة %", "pct"), ("مبلغ ثابت ₪", "amt"), ("راتب جديد", "new"))]
        self.val = QDoubleSpinBox(); self.val.setRange(0, 10 ** 7); self.val.setDecimals(2); self.val.setValue(5)
        self.rnd = QComboBox(); [self.rnd.addItem(T(t), k) for t, k in (("بدون تقريب", 0), ("لأقرب 1", 1), ("لأقرب 5", 5), ("لأقرب 10", 10))]
        f = rtl_form(QFormLayout()); f.addRow(T("الطريقة"), self.mode); f.addRow(T("القيمة"), self.val); f.addRow(T("تقريب"), self.rnd); lv.addLayout(f)
        hh = QLabel(T("الموظف بالساعة: النسبة على أجر الساعة، والمبلغ الشهري يُقسم على 160 ساعة.")); hh.setObjectName("hint"); hh.setWordWrap(True); lv.addWidget(hh)
        t3 = QLabel(T("٣ · اعتباراً من متى؟")); t3.setStyleSheet("font-size:15px;font-weight:900"); lv.addWidget(t3)
        from PySide6.QtCore import QDate
        self.day = QDateEdit(QDate.currentDate()); self.day.setCalendarPopup(True); self.day.setDisplayFormat("yyyy-MM-dd")
        self.reason = QComboBox(); self.reason.setEditable(True); self.reason.addItems([T(x) for x in ("زيادة سنوية", "ترقية", "تعديل راتب", "غلاء معيشة")])
        f2 = rtl_form(QFormLayout()); f2.addRow(T("تاريخ السريان"), self.day); f2.addRow(T("السبب"), self.reason); lv.addLayout(f2)
        lv.addStretch()
        self.ok = QPushButton(T("اعتماد الزيادة")); self.ok.setMinimumHeight(46); self.ok.setProperty("perm", "employees.salary"); self.ok.clicked.connect(self.apply)
        self.ok.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:13px;font-weight:900;font-size:15px}")
        lv.addWidget(self.ok); lc_.setFixedWidth(400); body.addWidget(lc_)
        rv = QVBoxLayout(); rv.setSpacing(12)
        pc, pv = _card("معاينة قبل الاعتماد")
        self.pt = make_table([T(h) for h in ("الرقم", "الموظف", "النوع", "الراتب الحالي", "الزيادة", "الراتب الجديد", "آخر زيادة")]); pv.addWidget(self.pt, 1)
        rv.addWidget(pc, 3)
        hc, hv = _card("سجل الزيادات")
        self.ht = make_table([T(h) for h in ("التاريخ", "الموظف", "من", "إلى", "التغيير", "السبب", "الحالة")]); hv.addWidget(self.ht, 1)
        hb = QHBoxLayout(); xb = QPushButton(T("تصدير")); xb.setProperty("perm", "export"); xb.clicked.connect(self.export_hist); hb.addWidget(xb); hb.addStretch(); hv.addLayout(hb)
        rv.addWidget(hc, 2); body.addLayout(rv, 1); self.v.addLayout(body, 1)
        for w in (self.scope, self.who, self.mode, self.rnd):
            w.currentIndexChanged.connect(self._preview)
        self.val.valueChanged.connect(self._preview); self.scope.currentIndexChanged.connect(self._fill_who)
        self.refresh()                                   # 100.37.1: كان _fill_who() قبله يحمّل كل الموظفين مرة زيادة

    def refresh(self):
        # 100.37.1: الموظفون وسجل الزيادات يُقرآن مرة لكل تحديث — المعاينة مع كل تغيير بالقيمة صارت من الذاكرة
        self.emps = self.repo.employees(); self._sal = self.repo.salary_changes(); self._fill_who(keep=True); self._hist()

    def _changes(self):
        sal = getattr(self, "_sal", None)
        return sal if sal is not None else self.repo.salary_changes()

    def _fill_who(self, *_, keep=False):
        cur = self.who.currentData() if keep else None
        self.who.blockSignals(True); self.who.clear(); sc = self.scope.currentData()
        if sc == "emp":
            for e in getattr(self, "emps", None) or self.repo.employees():
                self.who.addItem("%s · %s" % (e["code"], e["name"]), e["id"])
        elif sc == "dept":
            for d in self.repo.departments():
                self.who.addItem(d["name_ar"], d["id"])
        else:
            self.who.addItem(T("كل الموظفين النشطين"), 0)
        if cur is not None:
            self.who.setCurrentIndex(max(0, self.who.findData(cur)))
        self.who.setEnabled(sc != "all"); self.who.blockSignals(False); self._preview()

    def targets(self):
        sc, wid = self.scope.currentData(), self.who.currentData()
        es = getattr(self, "emps", None) or self.repo.employees()
        if sc == "emp":
            return [e for e in es if e["id"] == wid]
        if sc == "dept":
            return [e for e in es if e.get("dept_id") == wid]
        return list(es)

    def new_value(self, e):
        hourly = e.get("salary_type") == "hourly"; old = float(e.get("hourly_rate" if hourly else "base_salary") or 0)
        m, v = self.mode.currentData(), self.val.value()
        if m == "pct":
            new = old * (1 + v / 100.0)
        elif m == "amt":
            new = old + (v / 160.0 if hourly else v)          # للموظف بالساعة: المبلغ الشهري ÷ 160 ساعة
        else:
            new = v
        r = self.rnd.currentData() or 0
        if r and not hourly:
            new = round(new / r) * r
        return round(old, 2), round(max(0.0, new), 2)

    def _preview(self, *_):
        if not hasattr(self, "pt"):
            return
        rows, inc = [], 0.0
        last = {}
        for c in self._changes():
            last[c["emp_id"]] = c
        for e in self.targets():
            old, new = self.new_value(e); hourly = e.get("salary_type") == "hourly"
            lc = last.get(e["id"])
            rows.append((e["code"], e["name"], T("بالساعة") if hourly else T("شهري"), _money(old) + (T(" /س") if hourly else ""),
                         ("+ " if new >= old else "− ") + _money(abs(new - old)), _money(new) + (T(" /س") if hourly else ""),
                         ("%s · %s" % (lc["day"], _money(lc["new_val"]))) if lc else "—"))
            inc += (new - old) * (160 if hourly else 1)          # تقدير شهري: الموظف بالساعة ≈ 160 ساعة
        fill(self.pt, rows)
        for i in range(self.pt.rowCount()):
            self.pt.item(i, 4).setForeground(QColor("#047857")); f = self.pt.item(i, 5).font(); f.setBold(True); self.pt.item(i, 5).setFont(f)
            self.pt.item(i, 5).setForeground(QColor("#8A6A1E"))
        table_fields(self, self.pt, {3: "base_salary", 4: "base_salary", 5: "base_salary", 6: "base_salary"})     # 100.41.0
        lv = page_levels(self)
        self.c_n.big.setText(str(len(rows)))
        self.c_m.big.setText(FP.agg(lv, "base_salary", ("+ " if inc >= 0 else "") + _money(inc), "—"))
        self.c_y.big.setText(FP.agg(lv, "base_salary", ("+ " if inc >= 0 else "") + _money(inc * 12), "—"))

    def apply(self):
        if not self.need("employees.salary"):
            return
        if not FP.can_edit(page_levels(self), "base_salary"):          # 100.41.0: الزيادة تعديل على حقل الراتب
            return say(self, T("لا يمكنك تعديل حقل «%s»، اطلب من مدير النظام صلاحية «تعديل» لهذا الحقل.") % T(FP.LABEL["base_salary"]), True)
        ts = self.targets()
        if not ts:
            return say(self, "لا يوجد موظفون ضمن هذا الاختيار.", True)
        if self.mode.currentData() == "new" and len(ts) > 1:
            return say(self, "«راتب جديد» لموظف واحد فقط. للقسم أو للجميع استخدم نسبة أو مبلغاً.", True)
        from .pages import ask
        day = self.day.date().toString("yyyy-MM-dd")
        try:                                             # 100.35.3: زيادة بتاريخ داخل شهر مقفل بتغيّر رواتبه — ممنوعة
            self.repo.guard_open_month(day[:7], "تسجيل زيادة تاريخها")
        except ValueError as ex:
            return say(self, str(ex), True)
        if not ask(self, T("اعتماد الزيادة لـ %d موظف من %s؟") % (len(ts), day)):
            return
        n = 0
        for e in ts:
            old, new = self.new_value(e)
            if abs(new - old) < 0.005:
                continue
            try:
                self.repo.salary_change(e["id"], day, new, "raise", self.reason.currentText(), self.username); n += 1
            except ValueError as ex:
                say(self, str(ex), True); break
        self.log("زيادة رواتب: %d موظف من %s (%s)" % (n, day, self.reason.currentText()))
        say(self, T("تم: %d زيادة. %s") % (n, T("طُبّقت على ملف الموظف.") if day <= date.today().isoformat() else T("ستُطبَّق يوم %s.") % day))
        w = self.window()
        if hasattr(w, "data_changed"):
            w.data_changed()
        self.refresh()

    def _hist(self):
        names = emp_names(self.repo, False)                    # 100.37.1: الأسماء بس (بلا فك تشفير كل الموظفين)
        self._h = [(c["day"], names.get(c["emp_id"], "#%s" % c["emp_id"]), _money(c["old_val"]), _money(c["new_val"]),
                    ("+ " if c["new_val"] >= c["old_val"] else "− ") + _money(abs(c["new_val"] - c["old_val"])), T(c["reason"]) if c["reason"] else "",
                    T("منطبقة") if c["applied"] else T("بانتظار يومها")) for c in reversed(self._changes())]
        fill(self.ht, self._h); table_fields(self, self.ht, {2: "base_salary", 3: "base_salary", 4: "base_salary"})     # 100.41.0

    def export_hist(self):
        export_table(self, "سجل الزيادات", [T(h) for h in ("التاريخ", "الموظف", "من", "إلى", "التغيير", "السبب", "الحالة")], getattr(self, "_h", []), "raises")


# ====================================================================== إقفال رواتب الشهر
class CloseSteps(QWidget):
    """الخطوات الأربعة: دوائر وخط بينها — المنجز أخضر والحالي ذهبي."""
    STEPS = (("reviewed", "مراجعة البيانات"), ("approved", "الاعتماد"), ("paid", "الدفع"), ("closed", "الإقفال"))

    def __init__(self):
        super().__init__(); self.status = "open"; self.setMinimumHeight(96)

    def set_status(self, st):
        self.status = st; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        order = ["open"] + [k for k, _ in self.STEPS]; done = order.index(self.status) if self.status in order else 0
        n = len(self.STEPS); w = self.width(); rtl = self.layoutDirection() == Qt.RightToLeft
        xs = [w * (k + .5) / n for k in range(n)]
        if rtl:
            xs = xs[::-1]
        y = 30
        for k in range(n - 1):
            p.setPen(Qt.NoPen); p.setBrush(QColor("#16A34A" if k + 1 < done else theme.c("#E3E8F2", "line")))
            a, b = sorted((xs[k], xs[k + 1])); p.drawRect(QRectF(a, y - 2, b - a, 4))
        f = p.font(); f.setBold(True)
        for k, (key, lab) in enumerate(self.STEPS):
            st = "done" if k + 1 <= done else ("cur" if k + 1 == done + 1 else "todo")
            c = QRectF(xs[k] - 22, y - 22, 44, 44)
            if st == "done":
                p.setBrush(QColor("#16A34A")); p.setPen(Qt.NoPen)
            elif st == "cur":
                g = QLinearGradient(c.topLeft(), c.bottomRight()); g.setColorAt(0, QColor("#F3D98B")); g.setColorAt(1, QColor("#C99A2E")); p.setBrush(g); p.setPen(Qt.NoPen)
            else:
                p.setBrush(QColor(theme.c("#FFFFFF"))); p.setPen(QColor(theme.c("#E3E8F2", "line")))
            p.drawEllipse(c)
            p.setPen(QColor("#FFFFFF") if st == "done" else QColor("#0B1430" if st == "cur" else theme.ink("#0B1430"))); f.setPointSize(13); p.setFont(f)
            p.drawText(c, Qt.AlignCenter, "✓" if st == "done" else str(k + 1))
            # 100.39.1: أسماء الخطوات كانت كحلي فوق كحلي بالليلي
            f.setPointSize(10); p.setFont(f); p.setPen(QColor(theme.ink("#0B1B3F")) if st != "todo" else QColor(theme.ink("#64748B")))
            p.drawText(QRectF(xs[k] - 80, y + 26, 160, 24), Qt.AlignCenter, T(lab))


class CloseMonthPage(Page):
    INIT_LOADS = True          # 100.39.1: البنّاء بيبلّش التحميل بالخلفية — أول فتح ما بيعيده (انظر MainWindow.open)
    NEXT = {"open": ("reviewed", "انتهت المراجعة"), "reviewed": ("approved", "اعتماد الكشف"), "approved": ("paid", "تم الدفع"), "paid": ("closed", "إقفال الشهر")}

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "إقفال رواتب الشهر", "مراجعة ← اعتماد ← دفع ← إقفال. بعد الإقفال يُعلَّم الشهر «مقفل» وتُحفظ نسخة من أرقامه، والتراجع يحتاج صلاحية")
        top = QHBoxLayout(); top.addWidget(QLabel(T("الشهر"))); self.m = QComboBox(); self.m.addItems(month_choices()); self.m.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.m); top.addStretch(); self.v.addLayout(top)
        sc, sv = _card(); self.steps = CloseSteps(); sv.addWidget(self.steps); self.state_lbl = QLabel(); self.state_lbl.setAlignment(Qt.AlignCenter); sv.addWidget(self.state_lbl)
        self.v.addWidget(sc)
        body = QHBoxLayout(); body.setSpacing(12)
        cc, self.cv = _card("فحص قبل الاعتماد"); body.addWidget(cc, 3)
        mc, mv = _card("الملخص")
        self.k_earn, self.k_ded, self.k_net = QLabel(), QLabel(), QLabel()
        for k, col in ((self.k_earn, "#0B1B3F"), (self.k_ded, "#B91C1C"), (self.k_net, "#8A6A1E")):
            k.setStyleSheet("font-size:20px;font-weight:900;color:%s;background:#F8FAFC;border-radius:12px;padding:10px" % col); mv.addWidget(k)
        self.log_lbl = QLabel(); self.log_lbl.setWordWrap(True); self.log_lbl.setObjectName("hint"); mv.addWidget(self.log_lbl); mv.addStretch()
        self.go = QPushButton(); self.go.setMinimumHeight(48); self.go.setProperty("perm", "payroll"); self.go.clicked.connect(self.advance)
        self.go.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:13px;font-weight:900;font-size:15px}"
                              "QPushButton:disabled{background:#E2E8F0;color:#94A3B8}")
        self.back = QPushButton("↶  " + T("رجوع خطوة / فتح الشهر")); self.back.setProperty("perm", "payroll"); self.back.clicked.connect(self.reopen)
        mv.addWidget(self.go); mv.addWidget(self.back); body.addWidget(mc, 2)
        self.v.addLayout(body, 1); self.res = []; self.refresh()

    def refresh(self):
        month = self.m.currentText(); self.state = self.repo.payroll_state(month)
        self.steps.set_status(self.state["status"])
        lab = {"open": "الشهر مفتوح", "reviewed": "تمت المراجعة: بانتظار الاعتماد", "approved": "معتمد: بانتظار الدفع", "paid": "مدفوع: جاهز للإقفال", "closed": "الشهر مقفل"}
        self.state_lbl.setText(T(lab.get(self.state["status"], "")))
        nxt = self.NEXT.get(self.state["status"]); self.go.setEnabled(bool(nxt)); self.go.setText(T(nxt[1]) if nxt else T("مقفل"))
        self.back.setEnabled(self.state["status"] != "open")
        self.log_lbl.setText("\n".join("• %s · %s (%s)" % (x["t"], T(lab.get(x["status"], x["status"])), x["by"]) for x in self.state["log"][-6:]))
        self.res, self._checks, self._tot = [], [], {}
        if self.state["status"] == "closed" and self.state["snap"]:
            self._show_checks(self.state["snap"].get("checks", []), self.state["snap"].get("tot", {})); self.apply_perms(); return
        self.go.setEnabled(False); self.go.setText(T("جارٍ الفحص…"))
        want = month

        def work():
            res = A.month_all(self.repo, want)
            checks, tot = month_checks(self.repo, want, res)
            return res, checks, tot

        def done(r, err):
            if want != self.m.currentText():
                return                                         # الشهر تغيّر قبل ما يخلص الحساب
            if err:
                self.go.setText(T(nxt[1]) if nxt else T("مقفل")); return say(self, "تعذّر حساب الرواتب: %s" % err, True)
            self.res, checks, tot = r; self._show_checks(checks, tot)
            self.go.setEnabled(bool(nxt)); self.go.setText(T(nxt[1]) if nxt else T("مقفل")); self.apply_perms()
        run_bg(self, work, done)

    def _show_checks(self, checks, tot):
        while self.cv.count() > 1:
            it = self.cv.takeAt(1)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()
        lv = page_levels(self)
        for ok, text, note in checks:
            note = _check_note(lv, text, note)                      # 100.41.0: مبالغ الفحص حسب درجة حقلها
            import html as _h                             # 100.53.0: علامة ملوّنة بدل الإيموجي
            mark = "<span style='color:#15803D'>&#10003;</span>" if ok else "<span style='color:#B45309'>!</span>"
            row = QLabel("%s&nbsp;&nbsp;%s%s" % (mark, _h.escape(T(text)), ("&nbsp;&nbsp;·&nbsp;&nbsp;" + _h.escape(T(note))) if note else ""))
            row.setTextFormat(Qt.RichText)
            row.setWordWrap(True)                         # 100.39.1: بلا royal_fixed — كان سطر أبيض بنص فاتح بالليلي
            row.setStyleSheet("padding:10px 12px;border-radius:12px;font-weight:800;font-size:13.5px;color:#0B1430;border:1px solid %s;background:%s" %
                              (("#EEF1F7", "#FFFFFF") if ok else ("#FDE68A", "#FFFBEB")))
            self.cv.addWidget(row)
        self.cv.addStretch()
        # 100.41.0: المجاميع اللي فيها حقل مش ظاهر بتطلع •••• (أو «—» لو مخفي) — نفس بطاقات كشف الرواتب
        self.k_earn.setText(T("المستحقات: %s") % FP.agg(lv, EARN_FIELDS, _money(tot.get("earn")), "—"))
        self.k_ded.setText(T("الخصومات: %s") % FP.agg(lv, DED_FIELDS, _money(tot.get("ded")), "—"))
        self.k_net.setText(T("الصافي المطلوب دفعه: %s ₪") % FP.agg(lv, ("net_pay",), _money(tot.get("net")), "—"))
        self._checks, self._tot = checks, tot

    def advance(self):
        if not self.need("payroll"):
            return
        nxt = self.NEXT.get(self.state["status"])
        if not nxt or not self.res:
            return
        if nxt[0] in ("approved", "paid", "closed") and not self.need_act("approve"):
            return                                       # 100.35.3: الدفع والإقفال كمان بدهم صلاحية الاعتماد
        from .pages import ask
        if nxt[0] == "approved" and any(not ok for ok, _, _ in getattr(self, "_checks", [])):
            if not ask(self, T("توجد ملاحظات في الفحص. هل تريد اعتماد الكشف رغم ذلك؟")):
                return
        snap = None
        if nxt[0] == "closed":
            if not ask(self, T("إقفال الكشف الآن؟ بعد الإقفال يبقى الكشف كما هو حتى لو تغيّرت البصمات أو الرواتب.")):
                return
            snap = {"checks": getattr(self, "_checks", []), "tot": getattr(self, "_tot", {}),
                    "rows": [{"code": x["emp"]["code"], "name": x["emp"]["name"], "net": x["pay"]["net"]} for x in self.res]}
            try:
                from .. import backup
                if hasattr(backup, "auto_backup"):
                    backup.auto_backup(self.repo)
            except Exception:
                pass
        self.repo.payroll_set_state(self.m.currentText(), nxt[0], self.username, snap=snap)
        self.log("رواتب %s: %s" % (self.m.currentText(), nxt[0])); self.refresh()

    def reopen(self):
        if not self.need("payroll") or not self.need_act("approve"):
            return
        from .pages import ask
        order = ["open", "reviewed", "approved", "paid", "closed"]; cur = self.state["status"]
        prev = order[max(0, order.index(cur) - 1)] if cur in order else "open"
        if ask(self, T("إعادة الشهر إلى «%s»؟") % T({"open": "مفتوح", "reviewed": "مراجعة", "approved": "معتمد", "paid": "مدفوع"}.get(prev, prev))):
            self.repo.payroll_set_state(self.m.currentText(), prev, self.username, note="رجوع"); self.log("رواتب %s: رجوع لـ %s" % (self.m.currentText(), prev)); self.refresh()


def month_checks(repo, month, res):
    """فحص قبل الاعتماد: [(سليم؟، النص، ملاحظة)] + المجاميع."""
    out = []
    emps = [e for e in repo.employees() if e.get("active", 1)]
    out.append((len(res) >= len(emps), "لكل الموظفين راتب محسوب", T("%d من %d") % (len(res), len(emps))))
    a, b = A.month_range(month)
    miss = 0
    for x in res:
        for r in x.get("rows", []) or []:
            if r.get("kind") == "incomplete":
                miss += 1
    out.append((miss == 0, "لا توجد بصمات ناقصة (دخول دون خروج)", str(miss)))
    loans = sum(float(x["pay"].get("loan") or 0) for x in res)
    out.append((True, "خُصمت أقساط السلف", _money(loans)))
    try:
        prev_m = (date.fromisoformat(month + "-01").replace(day=1) - __import__("datetime").timedelta(days=1)).strftime("%Y-%m")
        prev = {x["emp"]["id"]: x["pay"]["net"] for x in A.month_all(repo, prev_m)}
    except Exception:
        prev = {}
    jumps = [(x["emp"]["name"], x["pay"]["net"], prev.get(x["emp"]["id"])) for x in res if prev.get(x["emp"]["id"])]
    big = [(n, now, old) for n, now, old in jumps if old and abs(now - old) / max(1.0, abs(old)) > .30]
    for n, now, old in big[:4]:
        out.append((False, T("راتب «%s» تغيّر %d%% عن الشهر الماضي") % (n, round((now - old) * 100 / max(1.0, abs(old)))), ("%s → %s" if get_lang() == "en" else "%s ← %s") % (_money(old), _money(now))))
    if not big:
        out.append((True, "لا توجد رواتب تغيّرت كثيراً عن الشهر الماضي", ""))
    pend = [lv for lv in repo.leaves() if lv.get("status") == "pending" and lv.get("start_d", "") <= b.isoformat() and lv.get("end_d", "") >= a.isoformat()]
    out.append((not pend, "إجازات غير معتمدة بعد في الشهر", str(len(pend)) if pend else "0"))
    try:
        has_pw = bool(repo.backup_pw()) if hasattr(repo, "backup_pw") else True
    except Exception:
        has_pw = True
    out.append((has_pw, "نسخة احتياطية قبل الإقفال", "تلقائي" if has_pw else "لا توجد كلمة سر للنسخ، اضبطها من النسخ الاحتياطي"))
    earn = sum(float(x["pay"].get(k) or 0) for x in res for k in ("gross", "ot_pay", "ot_manual", "allow", "bonus"))
    ded = sum(float(x["pay"].get(k) or 0) for x in res for k in ("deduct", "late_ded", "other_deduct", "loan", "ins", "tax"))
    return out, {"earn": round(earn, 2), "ded": round(ded, 2), "net": round(sum(float(x["pay"]["net"]) for x in res), 2)}


EARN_FIELDS = ("base_salary", "ot_pay", "allowances", "bonuses")
DED_FIELDS = ("deductions", "loans")


def _check_note(lv, text, note):
    """100.41.0: ملاحظة سطر الفحص: «أقساط السلف» = السلف، «راتب X تغيّر» = الصافي."""
    f = "loans" if text == "خُصمت أقساط السلف" else ("net_pay" if str(text).startswith(("راتب «", T("راتب «%s» تغيّر %d%% عن الشهر الماضي").split("%s")[0])) else None)
    return FP.agg(lv, f, note, "") if f and note else note


# ====================================================================== تكلفة الرواتب
class Bars(QWidget):
    """أعمدة بسيطة: [(اسم، قيمة)] — آخر عمود ذهبي."""
    def __init__(self, h=260):
        super().__init__(); self.data = []; self.setMinimumHeight(h)

    def set_data(self, data):
        self.data = data; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        if not self.data:
            p.setPen(QColor("#94A3B8")); p.drawText(self.rect(), Qt.AlignCenter, T("لا توجد بيانات")); return
        mx = max(v for _, v in self.data) or 1; n = len(self.data); w = self.width(); h = self.height() - 40
        bw = w / n * .62; rtl = self.layoutDirection() == Qt.RightToLeft
        f = p.font(); f.setPointSize(8); f.setBold(True); p.setFont(f)
        for k, (lab, v) in enumerate(self.data):
            pos = (n - 1 - k) if rtl else k
            x = w * (pos + .5) / n - bw / 2; bh = max(2, h * .86 * v / mx); r = QRectF(x, 20 + h - bh, bw, bh)
            g = QLinearGradient(r.topLeft(), r.bottomLeft())
            last = k == n - 1
            g.setColorAt(0, QColor("#F3D98B" if last else "#3B5BDB")); g.setColorAt(1, QColor("#C99A2E" if last else "#1A2A66"))
            p.setPen(Qt.NoPen); p.setBrush(g); p.drawRoundedRect(r, 6, 6)
            p.setPen(QColor("#0B1B3F")); p.drawText(QRectF(x - 20, r.top() - 18, bw + 40, 16), Qt.AlignCenter, "%.1fk" % (v / 1000.0))
            p.setPen(QColor("#64748B")); p.drawText(QRectF(x - 20, 20 + h + 4, bw + 40, 16), Qt.AlignCenter, str(lab))


class PayCostPage(Page):
    INIT_LOADS = True          # 100.39.1: البنّاء بيبلّش التحميل بالخلفية — أول فتح ما بيعيده (انظر MainWindow.open)
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "تكلفة الرواتب", "أين تذهب التكاليف: كل شهر، كل قسم، والإضافي")
        self.k_year = hero_stat(self, "إجمالي 12 شهر"); self.k_last = hero_stat(self, "آخر شهر مكتمل"); self.k_ch = hero_stat(self, "عن الشهر السابق"); self.k_ot = hero_stat(self, "نسبة الإضافي")
        body = QHBoxLayout(); body.setSpacing(12)
        c1, v1 = _card("الرواتب كل شهر"); self.bars = Bars(300); v1.addWidget(self.bars, 1); body.addWidget(c1, 3)
        c2, self.v2 = _card("حسب القسم (آخر شهر مكتمل)"); body.addWidget(c2, 2)
        self.v.addLayout(body, 1)
        self.tip = QLabel(); self.tip.setWordWrap(True)                  # 100.39.1: لون نص صريح + بيتحوّل بالليلي (كان نص فاتح فوق بيج)
        self.tip.setStyleSheet("background:#FFFBEB;border:1px solid #FDE68A;border-radius:12px;padding:10px;font-weight:800;color:#78350F")
        self.v.addWidget(self.tip)
        self.refresh()

    def refresh(self):
        months = list(reversed(month_choices(12)))

        def work():
            ctx, out = {}, []
            for m in months:
                res = A.month_all(self.repo, m, ctx=ctx)
                net = sum(float(x["pay"]["net"]) for x in res)
                ot = sum(float(x["pay"].get("ot_pay") or 0) + float(x["pay"].get("ot_manual") or 0) for x in res)
                gross = sum(float(x["pay"].get(k) or 0) for x in res for k in ("gross", "ot_pay", "ot_manual", "allow", "bonus"))
                deps = {}
                for x in res:
                    deps[x["emp"].get("dept_id")] = deps.get(x["emp"].get("dept_id"), 0) + float(x["pay"]["net"])
                out.append((m, net, ot, gross, deps))
            return out, {d["id"]: d["name_ar"] for d in self.repo.departments()}

        def done(res, err):
            if err:
                return say(self, "تعذّر الحساب: %s" % err, True)
            rows, dn = res; self.rows = rows
            lv = page_levels(self); net_l = FP.worst(lv, "net_pay")        # 100.41.0: تكلفة الرواتب = مجاميع الصافي
            if net_l < FP.VIEW:
                rows = [(m, 0.0, 0.0, 0.0, {}) for m, *_ in rows]
            self.bars.set_data([] if net_l < FP.VIEW else [(m[5:], net) for m, net, *_ in rows])
            tot = sum(r[1] for r in rows)
            done_ = rows[:-1] if len(rows) > 1 else rows                 # الشهر الحالي لسا ما خلص — المقارنة على آخر شهر مكتمل
            last = done_[-1] if done_ else ("", 0, 0, 0, {}); prev = done_[-2] if len(done_) > 1 else None
            self.k_year.big.setText(FP.agg(lv, "net_pay", _money(tot), "—")); self.k_last.big.setText(FP.agg(lv, "net_pay", _money(last[1]), "—"))
            ch = ((last[1] - prev[1]) * 100 / prev[1]) if prev and prev[1] else 0
            self.k_ch.big.setText(FP.agg(lv, "net_pay", ("▲ " if ch >= 0 else "▼ ") + "%.1f%%" % abs(ch), "—"))
            ot_pct = (last[2] * 100 / last[3]) if last[3] else 0; self.k_ot.big.setText(FP.agg(lv, ("net_pay", "ot_pay"), "%.0f%%" % ot_pct, "—"))
            while self.v2.count() > 1:
                it = self.v2.takeAt(1)
                if it.widget():
                    it.widget().hide(); it.widget().deleteLater()
            deps = sorted(last[4].items(), key=lambda kv: -kv[1]); mx = max([v for _, v in deps] or [1]) or 1
            for did, v in deps:
                w = QWidget(); h = QVBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(2)
                t = QLabel("%s   ·   %s ₪" % (dn.get(did, T("بدون قسم")), _money(v))); t.setStyleSheet("font-weight:900")
                bar = QFrame(); bar.setFixedHeight(12); bar.setMaximumWidth(max(8, int(360 * v / mx))); bar.setProperty("royal_fixed", True)
                bar.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #1A2A66,stop:1 #C99A2E);border-radius:6px")
                h.addWidget(t); h.addWidget(bar, 0, Qt.AlignLeading); self.v2.addWidget(w)
            if net_l < FP.VIEW:
                hid = QLabel(T("هذه الأرقام غير ظاهرة لك حسب صلاحيات الحقول (%s).") % T(FP.LABEL["net_pay"])); hid.setWordWrap(True); hid.setObjectName("hint")
                self.v2.addWidget(hid)
            self.v2.addStretch()
            self.tip.setVisible(FP.worst(lv, ("net_pay", "ot_pay")) >= FP.VIEW)
            self.tip.setText((T("الإضافي هذا الشهر %.0f%% من الرواتب. إذا استمر مرتفعاً فكّر في موظف إضافي أو في إعادة توزيع الورديات.") % ot_pct if ot_pct >= 15 else
                                      T("نسبة الإضافي طبيعية هذا الشهر (%.0f%%).") % ot_pct))
        run_bg(self, work, done)
