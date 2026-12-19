# -*- coding: utf-8 -*-
"""100.41.0 — قسمين جداد بمركز الإعدادات (التصميمين ١ و٢):
  «النظام المالي»: كل القواعد المالية بصفحة وحدة — بتحرّر نفس القيم اللي البرنامج بيستعملها (finrules).
  «التقارير»: لكل تقرير رئيسي الأعمدة (ظاهر/ترتيب/عرض)، سطر المجموع، مين بيشوفه، والإرسال التلقائي PDF (replayout).
الصفحتين «محرّرين» بنفس نظام شريط الحفظ بالمركز: snapshot / saved / restore / read / save."""
import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSizePolicy, QSpinBox, QTableWidget,
                               QVBoxLayout, QWidget)

from ..i18n import T
from .empui import Switch


def _sc():
    from . import setcenter
    return setcenter


def _dark():
    from . import theme
    return bool(getattr(theme, "DARK", False))


def _fg():
    return "#F1F5F9" if _dark() else "#141B3A"


class FinRow(QWidget):
    """سطر إعداد داخل صندوق: أيقونة خطية ذهبية، العنوان والشرح، والأداة. قابل للبحث (matches)."""
    def __init__(self, icon, title, sub, ctl, tags="", below=False):
        super().__init__(); from . import design2
        self.title_, self.sub_, self.tags_ = T(title), T(sub), (tags or "").casefold()
        h = QHBoxLayout(self); h.setContentsMargins(0, 7, 0, 7); h.setSpacing(12); dk = _dark()
        ic = QLabel(); ic.setFixedSize(38, 38); ic.setAlignment(Qt.AlignCenter); ic.setPixmap(design2.pix(icon, 20, "#B8892E", 1.9))
        ic.setStyleSheet("border-radius:12px;background:%s" % ("rgba(243,217,139,30)" if dk else "#F6F1E3")); h.addWidget(ic)
        tv = QVBoxLayout(); tv.setSpacing(0)
        t = QLabel(self.title_); t.setStyleSheet("font-size:14.5px;font-weight:800;background:transparent;color:%s" % _fg()); tv.addWidget(t)
        if sub:
            sl = QLabel(self.sub_); sl.setWordWrap(True); sl.setStyleSheet("font-size:12px;font-weight:600;color:%s;background:transparent" % _sc()._muted()); tv.addWidget(sl)
            sl.setMinimumWidth(0); sl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        t.setMinimumWidth(0); t.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        h.addLayout(tv, 1)
        if ctl is not None and below:                 # أداة عريضة: تحت النص بدل ما تعصر الشرح
            tv.addSpacing(4); tv.addWidget(ctl, 0, Qt.AlignLeading)
        elif ctl is not None:
            h.addWidget(ctl)

    def matches(self, q):
        return not q or q in self.title_.casefold() or q in self.sub_.casefold() or q in self.tags_


def _box(page, v_or_grid, title, sub, icon, rows, pos=None):
    """صندوق أبيض بعنوان وأيقونة وسطور مفصولة بخط — ويتسجّل للبحث (يختفي لو ما ضل فيه سطر)."""
    from . import design2
    sc = _sc(); dk = _dark()
    box = sc._card("finbox"); bv = QVBoxLayout(box); bv.setContentsMargins(20, 14, 20, 12); bv.setSpacing(0)
    hd = QWidget(); hh = QHBoxLayout(hd); hh.setContentsMargins(0, 0, 0, 6); hh.setSpacing(8)
    ic = QLabel(); ic.setPixmap(design2.pix(icon, 20, "#B8892E", 1.9)); hh.addWidget(ic)
    tl = QLabel(T(title)); tl.setStyleSheet("font-size:17px;font-weight:900;color:%s" % _fg()); hh.addWidget(tl)
    if sub:
        sl = QLabel(T(sub)); sl.setStyleSheet("font-size:12px;font-weight:600;color:%s" % sc._muted()); hh.addWidget(sl)
    hh.addStretch(); bv.addWidget(hd)
    for n, r in enumerate(rows):
        if isinstance(r, FinRow):                      # البحث بعنوان الصندوق بيلاقي سطوره
            r.tags_ += " " + T(title).casefold() + " " + title
        if n:
            ln = QFrame(); ln.setFixedHeight(1); ln.setStyleSheet("background:%s" % ("#1F2937" if dk else "#F3EFE5")); bv.addWidget(ln)
        bv.addWidget(r)
    bv.addStretch()
    if pos is None:
        v_or_grid.addWidget(box)
    else:
        v_or_grid.addWidget(box, *pos)
    if not hasattr(page, "_secs"):
        page._secs = []
    page._secs.append((hd, box, rows))
    return box


def _combo(items, cur, w=150):
    c = QComboBox(); c.setMinimumWidth(w)
    for lab, val in items:
        c.addItem(T(lab), val)
    i = c.findData(cur)
    c.setCurrentIndex(i if i >= 0 else 0)
    return c


def _dspin(val, lo, hi, dec=2, suf="", step=0.25, w=110):
    s = QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setSingleStep(step); s.setValue(float(val)); s.setMinimumWidth(w)
    if suf:
        s.setSuffix(suf)
    s.setLayoutDirection(Qt.LeftToRight)
    return s


def _pair(*ws):
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6)
    for x in ws:
        if isinstance(x, str):
            lb = QLabel(T(x)); lb.setStyleSheet("background:transparent;font-weight:800;color:%s" % _sc()._muted()); h.addWidget(lb)
        else:
            h.addWidget(x)
    return w


class _Chips(QWidget):
    """أزرار اختيار متعدد (كبسولات) — لطرق الدفع وللأدوار.
    100.41.0 فحص الواجهة: عدد الأعمدة بيقل لحاله لما المكان يضيق (أسماء الأدوار بالإنجليزي أطول وكانت تعمل مسطرة أفقية)."""
    def __init__(self, items, chosen, fixed=(), cols=3):
        super().__init__(); self.btns = {}; self.cols = self.max_cols = cols
        g = self.g = QGridLayout(self); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(6)
        for n, (k, lab) in enumerate(items):
            b = QPushButton(T(lab)); b.setCheckable(True); b.setChecked(k in chosen or k in fixed); b.setCursor(Qt.PointingHandCursor)
            b.setEnabled(k not in fixed); b.setProperty("royal_fixed", True); b.setObjectName("chip")
            b.toggled.connect(lambda *_: self._paint()); self.btns[k] = b
        self._paint(); self._place(cols); self.setMinimumWidth(self._cell())   # حدّ أدنى صريح = كبسولة وحدة (مش 4 جنب بعض)

    def _place(self, cols):
        self.cols = cols
        for b in self.btns.values():
            self.g.removeWidget(b)
        for c in range(self.max_cols):
            self.g.setColumnStretch(c, 1 if c < cols else 0)
        for n, b in enumerate(self.btns.values()):
            self.g.addWidget(b, n // cols, n % cols)

    def _cell(self):
        return max([b.sizeHint().width() for b in self.btns.values()] or [80])

    def resizeEvent(self, e):
        super().resizeEvent(e)
        fit = max(1, min(self.max_cols, (self.width() + 6) // (self._cell() + 6)))
        if fit != self.cols:
            self._place(fit)

    def _paint(self):
        dk = _dark()
        for b in self.btns.values():
            on = b.isChecked()
            bg, fg, bd = (("rgba(34,197,94,40)", "#86EFAC", "rgba(34,197,94,120)") if dk else ("#DCFCE7", "#15803D", "#BBF7D0")) if on else \
                (("transparent", "#94A3B8", "#334155") if dk else ("#FFFFFF", "#475569", "#E2E8F0"))
            b.setStyleSheet("QPushButton#chip{background:%s;color:%s;border:1.5px solid %s;border-radius:13px;padding:4px 12px;font-weight:800;font-size:12.5px}" % (bg, fg, bd))

    def value(self):
        return [k for k, b in self.btns.items() if b.isChecked()]

    def set_value(self, keys):
        for k, b in self.btns.items():
            if b.isEnabled():
                b.setChecked(k in keys)


# ====================================================================== النظام المالي
def make_finance(win, repo, changed):
    from .. import bankfile, finrules, perms
    sc = _sc()
    w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(12)
    w.repo, w.win = repo, win
    s = finrules.snapshot(repo)
    granted = getattr(win, "granted", None)
    w.can_edit = granted is None or perms.can(granted, "payroll.rules")
    # ---- العملة والتقريب
    w.cur = QLineEdit(s["currency_symbol"]); w.cur.setPlaceholderText("₪"); w.cur.setMaximumWidth(56); w.cur.setAlignment(Qt.AlignCenter)
    w.cur_name = QLineEdit(s["currency_name"]); w.cur_name.setPlaceholderText(T("شيكل")); w.cur_name.setMaximumWidth(90)
    w.cur_sub = QLineEdit(s["currency_sub"]); w.cur_sub.setPlaceholderText(T("أغورة")); w.cur_sub.setMaximumWidth(84)
    w.bank_cur = _combo([(c, c) for c in bankfile.CURRENCIES], s["bank_currency"], 90)
    w.rnd = _combo([("بلا تقريب", 0.0)] + [(T("لأقرب %s") % ("%g" % x if x >= 0.1 else "%.2f" % x), x) for x in finrules.ROUND_STEPS[1:]], s["net_round"], 140)
    w.fy = _combo([(m, i + 1) for i, m in enumerate(finrules.MONTHS_AR)], s["fiscal_start"], 140)
    w.cycle = _combo([(t, k) for k, t in finrules.PAY_CYCLES], s["pay_cycle_default"], 110)
    w.payday = QSpinBox(); w.payday.setRange(0, 31); w.payday.setSpecialValueText(T("يوم 28")); w.payday.setPrefix(T("يوم ")); w.payday.setValue(s["pay_day_default"])
    first = finrules._first_open(repo)
    rows_a = [FinRow("money", "العملة", "الرمز والاسم والكسر للتفقيط", _pair(w.cur, w.cur_name, w.cur_sub), "currency ₪ شيكل دينار", True),
              FinRow("building", "عملة ملف البنك", "عملة التحويلات بملف الرواتب للبنك", w.bank_cur, "bank"),
              FinRow("bars", "التقريب", "للصافي: الفرق سطر بالقسيمة", w.rnd, "rounding"),
              FinRow("cal", "بداية السنة المالية", "تُطبَّق عليها القسيمة السنوية", w.fy, "fiscal"),
              FinRow("sync", "دورة الرواتب", "افتراضي الموظف الجديد", _pair(w.cycle, w.payday), "payroll cycle")]
    # ---- الضريبة والضمان
    w.ins = _dspin(s["ins_pct"], 0, 50, 2, " %", 0.25); w.tax = _dspin(s["tax_pct"], 0, 60, 2, " %", 0.25)
    nh = len(repo.ins_tax_hist())
    lockpill = QLabel(T("مفعّل")); lockpill.setAlignment(Qt.AlignCenter)
    lockpill.setStyleSheet("border-radius:10px;padding:3px 12px;font-weight:900;font-size:12px;background:%s;color:%s" % (("rgba(34,197,94,40)", "#86EFAC") if _dark() else ("#DCFCE7", "#15803D")))
    rows_b = [FinRow("shield", "الضمان الاجتماعي", "حصة الموظف من الأساسي والبدلات", w.ins, "insurance social security"),
              FinRow("report", "ضريبة الدخل", "نسبة من الدخل بعد الضمان", w.tax, "tax"),
              FinRow("lock", "قفل النسب للأشهر المقفلة", T("أي تغيير يسري من %s، والأشهر السابقة تبقى بنسبها") % first + (T(" · %d تغيير محفوظ") % nh if nh else ""), lockpill, "lock closed month")]
    # ---- الإضافي والخصومات
    w.otw = _dspin(s["ot_weekday_default"], 1, 10, 2, "", 0.25, 80); w.oth = _dspin(s["ot_holiday_default"], 1, 10, 2, "", 0.25, 80)
    w.ot_appr = Switch(s["ot_approval"])
    w.late_on = Switch(s["late_on"])
    w.late_mult = _combo([("× 1", 1.0), ("× 1.5", 1.5), ("× 2", 2.0)], s["late_mult"], 80)
    w.late_free = QSpinBox(); w.late_free.setRange(0, 600); w.late_free.setSuffix(T(" د سماح بالشهر")); w.late_free.setValue(s["late_free"]); w.late_free.setMinimumWidth(150)
    rows_c = [FinRow("timer", "سعر ساعة الإضافي", "معامل الأيام العادية / العطل، للورديات والموظفين الجداد", _pair("عادي", w.otw, "عطلة", w.oth), "overtime rate", True),
              FinRow("check", "الإضافي يحتاج إلى اعتماد", "لا يُحتسب في الراتب إلا بعد موافقة المدير", w.ot_appr, "overtime approval"),
              FinRow("late", "خصم التأخير", "للموظف الشهري: دقائق التأخير بعد السماح × أجر الدقيقة × المعامل", _pair(w.late_on, w.late_mult, w.late_free), "late deduction", True)]
    # ---- السلف والدفع والاعتماد
    w.methods = _Chips([(k, t) for k, t in finrules.PAY_METHODS], s["pay_methods"].split(","))
    w.loan_pct = _dspin(s["loan_max_pct"], 0, 100, 0, " %", 5, 90); w.loan_pct.setSpecialValueText(T("بلا حد"))
    w.appr = _dspin(s["approve_limit"], 0, 10 ** 8, 2, "", 50, 120); w.appr.setSpecialValueText(T("بلا حد"))
    w.cc = QPlainTextEdit(s["cost_centers"]); w.cc.hide()
    w.cc_btn = sc._ghost(""); w.cc_btn.clicked.connect(lambda: _edit_cc(w)); _cc_label(w)
    rows_d = [FinRow("wallet", "طرق الدفع", "التي تظهر في ملف الموظف", w.methods, "payment method bank cash cheque wallet", True),
              FinRow("chart", "أقصى قسط للسلفة", "نسبة من راتب الموظف الشهري", w.loan_pct, "loan installment"),
              FinRow("crown", "حدود الاعتماد", "أقصى مبلغ سلفة/مكافأة دون اعتماد المدير (الحد الخاص بالمستخدم له الأولوية)", w.appr, "approval limit amount"),
              FinRow("grid", "مراكز التكلفة", "توزيع الرواتب على الأقسام والفروع، وتظهر الاقتراحات في ملف الموظف", w.cc_btn, "cost center")]
    g = QGridLayout(); g.setSpacing(14)
    _box(w, g, "العملة والتقريب", "تسري على كل الرواتب والتقارير", "money", rows_a, (0, 0))
    _box(w, g, "الضريبة والضمان", "نسب محفوظة لكل شهر", "report", rows_b, (0, 1))
    _box(w, g, "الإضافي والخصومات", "", "timer", rows_c, (1, 0))
    _box(w, g, "السلف والدفع والاعتماد", "", "wallet", rows_d, (1, 1))
    g.setColumnStretch(0, 1); g.setColumnStretch(1, 1); v.addLayout(g)
    if not w.can_edit:
        no = QLabel(T("للعرض فقط: تعديل إعدادات الرواتب يتطلب صلاحية «إعدادات الرواتب».")); no.setStyleSheet("color:#B45309;font-weight:800;background:transparent"); v.addWidget(no)
    v.addStretch()
    ctl = (w.cur, w.cur_name, w.cur_sub, w.bank_cur, w.rnd, w.fy, w.cycle, w.payday, w.ins, w.tax, w.otw, w.oth, w.ot_appr, w.late_on, w.late_mult,
           w.late_free, w.methods, w.loan_pct, w.appr, w.cc_btn)
    if not w.can_edit:
        for c in ctl:
            c.setEnabled(False)
    for x in (w.cur, w.cur_name, w.cur_sub):
        x.textChanged.connect(changed)
    for x in (w.bank_cur, w.rnd, w.fy, w.cycle, w.late_mult):
        x.currentIndexChanged.connect(changed)
    for x in (w.payday, w.late_free):
        x.valueChanged.connect(changed)
    for x in (w.ins, w.tax, w.otw, w.oth, w.loan_pct, w.appr):
        x.valueChanged.connect(changed)
    for x in (w.ot_appr, w.late_on):
        x.toggled.connect(changed)
    for b in w.methods.btns.values():
        b.toggled.connect(changed)
    w.cc.textChanged.connect(changed)
    w.keys = list(s.keys())

    def values():
        return {"currency_symbol": w.cur.text().strip(), "currency_name": w.cur_name.text().strip(), "currency_sub": w.cur_sub.text().strip(),
                "bank_currency": w.bank_cur.currentData(), "net_round": float(w.rnd.currentData()), "fiscal_start": int(w.fy.currentData()),
                "pay_cycle_default": w.cycle.currentData(), "pay_day_default": w.payday.value(), "ins_pct": round(w.ins.value(), 2), "tax_pct": round(w.tax.value(), 2),
                "ot_weekday_default": round(w.otw.value(), 2), "ot_holiday_default": round(w.oth.value(), 2), "ot_approval": w.ot_appr.isChecked(),
                "late_on": w.late_on.isChecked(), "late_mult": float(w.late_mult.currentData()), "late_free": w.late_free.value(),
                "pay_methods": ",".join(k for k, _ in finrules.PAY_METHODS if k in (w.methods.value() or ["bank"])), "loan_max_pct": round(w.loan_pct.value(), 2),
                "approve_limit": round(w.appr.value(), 2), "cost_centers": w.cc.toPlainText().strip()}
    w.values = values
    w.snapshot = lambda: tuple(values()[k] for k in w.keys)

    def restore(t):
        d = dict(zip(w.keys, t))
        w.cur.setText(d["currency_symbol"]); w.cur_name.setText(d["currency_name"]); w.cur_sub.setText(d["currency_sub"])
        for c, k in ((w.bank_cur, "bank_currency"), (w.rnd, "net_round"), (w.fy, "fiscal_start"), (w.cycle, "pay_cycle_default"), (w.late_mult, "late_mult")):
            c.setCurrentIndex(max(0, c.findData(d[k])))
        w.payday.setValue(int(d["pay_day_default"])); w.ins.setValue(d["ins_pct"]); w.tax.setValue(d["tax_pct"]); w.otw.setValue(d["ot_weekday_default"])
        w.oth.setValue(d["ot_holiday_default"]); w.ot_appr.setChecked(bool(d["ot_approval"])); w.late_on.setChecked(bool(d["late_on"]))
        w.late_free.setValue(int(d["late_free"])); w.methods.set_value(str(d["pay_methods"]).split(",")); w.loan_pct.setValue(d["loan_max_pct"])
        w.appr.setValue(d["approve_limit"]); w.cc.setPlainText(d["cost_centers"]); _cc_label(w)
    w.restore = restore
    w.read = lambda: tuple(finrules.snapshot(repo)[k] for k in w.keys)

    def save():
        if not w.can_edit:
            return []
        by = ((getattr(win, "user", None) or {}).get("username") if win is not None else "") or ""
        old = dict(zip(w.keys, w.saved))
        done = finrules.save(repo, values(), old, by)
        if "currency_symbol" in done or "currency_name" in done or "currency_sub" in done:
            try:
                from . import pdf
                pdf.use_theme(repo)
            except Exception:
                pass
        return done
    w.save = save
    w.saved = w.snapshot()
    return w


def _cc_label(w):
    n = len([x for x in w.cc.toPlainText().splitlines() if x.strip()])
    w.cc_btn.setText(T("تعديل (%d)") % n if n else T("إضافة"))


def _edit_cc(w):
    d = QDialog(w); d.setWindowTitle(T("مراكز التكلفة")); v = QVBoxLayout(d)
    v.addWidget(QLabel(T("مركز تكلفة بكل سطر (مثال: الإدارة، المبيعات، فرع رام الله)")))
    ed = QPlainTextEdit(w.cc.toPlainText()); ed.setMinimumSize(360, 220); v.addWidget(ed)
    bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); v.addWidget(bb)
    if d.exec() == QDialog.Accepted:
        w.cc.setPlainText(ed.toPlainText().strip()); _cc_label(w)


# ====================================================================== التقارير
class RepItem(QPushButton):
    """تقرير بالقائمة: اسمه ومجموعته بكبسولة ملوّنة. البحث بيلاقيه باسمه أو بأي عمود فيه."""
    def __init__(self, key):
        from .. import replayout
        r = replayout.BY_KEY[key]
        super().__init__(); self.key = key; self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setObjectName("repitem")
        self.title_, self.sub_ = T(r[1]), T(r[2])
        self.cols_ = " ".join(T(c) + " " + c for c in r[6]).casefold()
        h = QHBoxLayout(self); h.setContentsMargins(14, 8, 14, 8); h.setSpacing(8)
        tv = QVBoxLayout(); tv.setSpacing(0)
        t = QLabel(self.title_); t.setStyleSheet("font-size:14px;font-weight:900;background:transparent;color:%s" % _fg())
        t.setMinimumWidth(0); t.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); t.setToolTip(self.title_)
        s = QLabel(T("%d عمود") % len(r[6])); s.setStyleSheet("font-size:11.5px;font-weight:700;background:transparent;color:%s" % _sc()._muted())
        sub = QHBoxLayout(); sub.setSpacing(6)
        for x in (t, s):
            x.setAttribute(Qt.WA_TransparentForMouseEvents)
        tv.addWidget(t); tv.addLayout(sub); sub.addWidget(s); sub.addStretch()
        h.addLayout(tv, 1)
        col = replayout.GROUP_COL.get(r[2], "#475569"); dk = _dark()
        from . import theme
        pill = QLabel(self.sub_); pill.setAttribute(Qt.WA_TransparentForMouseEvents)
        base = QColor("#1A2131" if dk else "#FBF4E2"); cc = QColor(col); k = 34 / 255.0     # 100.41.0: التباين محسوب فوق الخلفية الفعلية (اللون الشفاف فوق البطاقة)
        under = QColor(*(int(getattr(base, f)() * (1 - k) + getattr(cc, f)() * k) for f in ("red", "green", "blue"))).name()
        pill.setStyleSheet("border-radius:9px;padding:2px 8px;font-weight:900;font-size:11.5px;color:%s;background:%s" % (
            theme.fit(col, under, 5.6), _sc()._tint(col, 34)))
        sub.addWidget(pill)
        self.setMinimumHeight(56)
        self.setStyleSheet("QPushButton#repitem{background:transparent;border:none;border-radius:14px;text-align:right}"
                           "QPushButton#repitem:hover{background:%s}QPushButton#repitem:checked{background:%s;border:1.5px solid #E9C46A}" % (
                               ("rgba(255,255,255,10)", "rgba(243,217,139,26)") if dk else ("#FBFAF6", "#FBF4E2")))

    def matches(self, q):
        return not q or q in self.title_.casefold() or q in self.sub_.casefold() or q in self.cols_


def make_reports(win, repo, changed):
    from .. import replayout, uiprefs
    sc = _sc(); dk = _dark()
    w = QWidget(); root = QHBoxLayout(w); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(14)
    w.repo, w.win = repo, win
    user = getattr(win, "user", None) if win is not None else None
    w.can_edit = win is None or user is None or uiprefs.is_admin(user)
    w.state = {r[0]: replayout.layout(repo, r[0]) for r in replayout.REPORTS}
    w.sched = {k: dict(v) for k, v in replayout.schedules(repo).items()}
    w.cur = replayout.REPORTS[0][0]
    # ---- قائمة التقارير
    lst = sc._card("replist"); lv = QVBoxLayout(lst); lv.setContentsMargins(14, 14, 14, 14); lv.setSpacing(4); lst.setFixedWidth(236)
    from . import design2
    hd = QHBoxLayout(); ic = QLabel(); ic.setPixmap(design2.pix("report", 20, "#B8892E", 1.9)); hd.addWidget(ic)
    tl = QLabel(T("التقارير")); tl.setStyleSheet("font-size:17px;font-weight:900;color:%s" % _fg()); hd.addWidget(tl)
    cnt = QLabel(T("%d تقرير") % len(replayout.REPORTS)); cnt.setStyleSheet("font-size:12px;font-weight:700;color:%s" % sc._muted()); hd.addWidget(cnt); hd.addStretch()
    lv.addLayout(hd)
    w.items = {}
    for r in replayout.REPORTS:
        it = RepItem(r[0]); it.clicked.connect(lambda _=False, k=r[0]: w.pick(k)); lv.addWidget(it); w.items[r[0]] = it
    lv.addStretch(); root.addWidget(lst)
    # ---- يمين: الأعمدة + مين بيشوف + إرسال تلقائي
    right = QVBoxLayout(); right.setSpacing(12); root.addLayout(right, 1)
    colbox = sc._card("repcols"); cv = QVBoxLayout(colbox); cv.setContentsMargins(18, 14, 18, 14); cv.setSpacing(8)
    top = QHBoxLayout(); top.setSpacing(10)
    w.r_title = QLabel(); w.r_title.setStyleSheet("font-size:17px;font-weight:900;color:%s" % _fg()); top.addWidget(w.r_title, 1)
    tlab = QLabel(T("مجموع آخر الجدول")); tlab.setStyleSheet("font-weight:800;color:%s" % sc._muted()); top.addWidget(tlab)
    w.total = Switch(False); top.addWidget(w.total)
    design = sc._ghost("الشكل والترويسة"); design.setMinimumHeight(32); top.addWidget(design)
    cv.addLayout(top)
    w.t = QTableWidget(0, 4); w.t.setHorizontalHeaderLabels([T("العمود"), T("ظاهر"), T("الترتيب"), T("العرض")])
    w.t.verticalHeader().hide(); w.t.setSelectionMode(QAbstractItemView.NoSelection); w.t.setFocusPolicy(Qt.NoFocus); w.t.setShowGrid(False)
    w.t.setEditTriggers(QAbstractItemView.NoEditTriggers); w.t.setAlternatingRowColors(False)
    hh = w.t.horizontalHeader(); hh.setSectionResizeMode(0, QHeaderView.Stretch)
    for c, px in ((1, 80), (2, 92), (3, 128)):
        hh.setSectionResizeMode(c, QHeaderView.Fixed); w.t.setColumnWidth(c, px)
    w.t.verticalHeader().setDefaultSectionSize(42);
    w.t.setStyleSheet("QTableWidget{background:transparent;border:none}QHeaderView::section{background:%s;color:%s;font-weight:900;border:none;padding:6px}" % (
        ("#1F2937", "#F3D98B") if dk else ("#F6F1E3", "#7A5410")))
    cv.addWidget(w.t, 1); right.addWidget(colbox, 1)
    bottom = QVBoxLayout(); bottom.setSpacing(12); right.addLayout(bottom)
    # مين بيشوف
    w.roles = _Chips(replayout.roles(), [], fixed=("admin",), cols=4)
    w.role_rows = [FinRow("users", "من يطّلع على هذا التقرير", "دون اختيار = كل من لديه صلاحية الصفحة. ومدير النظام دائماً.", None, "who sees roles permission")]
    rb = sc._card("repwho"); rv = QVBoxLayout(rb); rv.setContentsMargins(18, 10, 18, 12); rv.addWidget(w.role_rows[0]); rv.addWidget(w.roles)
    bottom.addWidget(rb, 3)
    # إرسال تلقائي
    w.s_on = Switch(False)
    w.s_freq = _combo([("كل يوم", "daily"), ("كل أسبوع", "weekly"), ("كل شهر (الشهر الماضي)", "monthly")], "monthly", 150)
    w.s_time = _combo([("%02d:%02d" % (h, m), "%02d:%02d" % (h, m)) for h in range(24) for m in (0, 30)], "10:00", 96)
    w.s_day = QSpinBox(); w.s_day.setRange(1, 28); w.s_day.setPrefix(T("يوم "))
    w.s_wday = _combo([(d, i) for i, d in enumerate(("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"))], 6, 100)
    note = T("PDF على تيليجرام المدير (من «إعدادات الأجهزة»). البريد الإلكتروني غير متاح: لا يوجد مرسِل بريد في البرنامج.")
    w.send_row = FinRow("timer", "إرسال تلقائي", note, w.s_on, "schedule telegram pdf email auto send")
    sb = sc._card("repsend"); sv = QVBoxLayout(sb); sv.setContentsMargins(18, 10, 18, 12); sv.addWidget(w.send_row)
    w.s_line = _pair(w.s_freq, w.s_wday, w.s_day, w.s_time); sv.addWidget(w.s_line)
    w.s_test = sc._ghost("إرسال الآن للتجربة"); w.s_test.setMinimumHeight(32); sv.addWidget(w.s_test)
    w.s_na = QLabel(T("هذا التقرير لا يدعم الإرسال التلقائي. المدعوم: الحضور الشهري، كشف الرواتب، السلف."))
    w.s_na.setWordWrap(True); w.s_na.setStyleSheet("color:%s;font-weight:700;background:transparent" % sc._muted()); sv.addWidget(w.s_na)
    bottom.addWidget(sb, 2)
    w._secs = []
    w._quiet = False
    if not w.can_edit:
        no = QLabel(T("للعرض فقط: تعديل إعدادات التقارير لمدير النظام.")); no.setStyleSheet("color:#B45309;font-weight:800;background:transparent"); right.addWidget(no)
        for x in (w.total, w.roles, w.s_on, w.s_freq, w.s_time, w.s_day, w.s_wday, w.s_test):
            x.setEnabled(False)

    def go_design():
        if getattr(w, "go", None):
            w.go("reportdesign")
    design.clicked.connect(go_design)

    def render():
        w._quiet = True
        try:
            key = w.cur; r = replayout.BY_KEY[key]; lay = w.state[key]
            for k, it in w.items.items():
                it.setChecked(k == key)
            w.r_title.setText(T(r[1]) + "  ·  " + T("الأعمدة"))
            w.total.setChecked(bool(lay["total"]))
            w.t.setRowCount(len(lay["cols"]))
            for i, (h, show, wd) in enumerate(lay["cols"]):
                lb = QLabel("⠿  " + T(h)); lb.setStyleSheet("font-weight:800;padding:0 8px;background:transparent;color:%s" % _fg()); w.t.setCellWidget(i, 0, lb)
                swc = QWidget(); sh = QHBoxLayout(swc); sh.setContentsMargins(0, 0, 0, 0); sw = Switch(bool(show)); sw.setEnabled(w.can_edit); sh.addWidget(sw, 0, Qt.AlignCenter)
                sw.toggled.connect(lambda on, ii=i: w._set(ii, 1, 1 if on else 0)); w.t.setCellWidget(i, 1, swc)
                mv = QWidget(); mh = QHBoxLayout(mv); mh.setContentsMargins(0, 0, 0, 0); mh.setSpacing(2)
                for txt, d in (("↑", -1), ("↓", 1)):
                    b = QPushButton(txt); b.setFixedSize(34, 30); b.setObjectName("mvbtn"); b.setProperty("royal_fixed", True)
                    b.setStyleSheet("QPushButton#mvbtn{padding:0;font-size:15px;font-weight:900;border-radius:8px;color:%s;background:%s;border:1px solid %s}"
                                    "QPushButton#mvbtn:disabled{color:%s}QPushButton#mvbtn:hover{border-color:#C99A2E}" % (
                                        ("#F3D98B", "#0B1220", "#334155", "#475569") if dk else ("#7A5410", "#FFFFFF", "#E6DCC3", "#CBD5E1"))); b.setCursor(Qt.PointingHandCursor); b.setEnabled(w.can_edit and 0 <= i + d < len(lay["cols"]))
                    b.setToolTip(T("لفوق") if d < 0 else T("لتحت")); b.clicked.connect(lambda _=False, ii=i, dd=d: w._move(ii, dd)); mh.addWidget(b)
                w.t.setCellWidget(i, 2, mv)
                cb = _combo([(t, k) for k, t in replayout.WIDTHS], wd, 110); cb.setEnabled(w.can_edit)
                cb.currentIndexChanged.connect(lambda _i, ii=i, c=cb: w._set(ii, 2, c.currentData())); w.t.setCellWidget(i, 3, cb)
            w.t.setFixedHeight(w.t.horizontalHeader().height() + 42 * len(lay["cols"]) + 6)   # كل الأعمدة ظاهرة بلا تمرير داخلي
            w.roles.set_value(lay["roles"])
            auto = bool(r[8])
            s = w.sched.get(key) or {}
            w.s_on.setChecked(bool(s.get("on"))); w.s_freq.setCurrentIndex(max(0, w.s_freq.findData(s.get("freq", "monthly"))))
            tm = str(s.get("time") or "10:00")
            if w.s_time.findData(tm) < 0:
                w.s_time.addItem(tm, tm)
            w.s_time.setCurrentIndex(w.s_time.findData(tm)); w.s_day.setValue(int(s.get("mday") or 1))
            w.s_wday.setCurrentIndex(max(0, w.s_wday.findData(int(s.get("wday") or 6))))
            for x in (w.send_row, w.s_line, w.s_test):
                x.setVisible(auto)
            w.s_na.setVisible(not auto)
            _freq_vis()
        finally:
            w._quiet = False

    def _freq_vis():
        f = w.s_freq.currentData()
        w.s_wday.setVisible(f == "weekly"); w.s_day.setVisible(f == "monthly")

    def pick(k):
        w.cur = k; render()
    w.pick = pick

    def _set(i, j, val):
        if w._quiet:
            return
        w.state[w.cur]["cols"][i][j] = val; changed()
    w._set = _set

    def _move(i, d):
        cols = w.state[w.cur]["cols"]; k = i + d
        if 0 <= k < len(cols):
            cols[i], cols[k] = cols[k], cols[i]; render(); changed()
    w._move = _move

    def _gen(*_):
        if w._quiet:
            return
        w.state[w.cur]["total"] = w.total.isChecked()
        w.state[w.cur]["roles"] = [x for x in w.roles.value() if x != "admin"]
        if replayout.BY_KEY[w.cur][8]:
            w.sched[w.cur] = {"on": 1 if w.s_on.isChecked() else 0, "freq": w.s_freq.currentData(), "time": w.s_time.currentData(),
                              "wday": int(w.s_wday.currentData()), "mday": w.s_day.value()}
        _freq_vis(); changed()
    w.total.toggled.connect(_gen); w.s_on.toggled.connect(_gen); w.s_freq.currentIndexChanged.connect(_gen)
    w.s_time.currentIndexChanged.connect(_gen); w.s_day.valueChanged.connect(_gen); w.s_wday.currentIndexChanged.connect(_gen)
    for b in w.roles.btns.values():
        b.toggled.connect(_gen)

    def test_send():
        from .pages import say, run_bg
        key = w.cur
        if not w.can_edit:                                   # الزر معطّل لغير المدير — والدالة نفسها كمان ما بتبعت
            return

        def work():
            from . import pdf as P
            return replayout.send_pdf(repo, key, lambda path, title, h, rows, wd: P.write(path, P.page(title, P.table(h, rows, bool(rows) and replayout._is_total(rows[-1]), widths=wd)), len(h) > 7), mark=False)
        run_bg(w, work, lambda r, err: say(w, (T("تعذّر الإرسال: %s") % err) if err else T("تم إرسال «%s» على تيليجرام.") % r, bool(err), "التقارير"))
    w.s_test.clicked.connect(test_send)

    def snap():
        return (json.dumps(w.state, sort_keys=True, ensure_ascii=False), json.dumps(w.sched, sort_keys=True, ensure_ascii=False))
    w.snapshot = snap

    def restore(t):
        w.state = json.loads(t[0]); w.sched = json.loads(t[1]); render()
    w.restore = restore
    w.read = lambda: (json.dumps({r[0]: replayout.layout(repo, r[0]) for r in replayout.REPORTS}, sort_keys=True, ensure_ascii=False),
                      json.dumps({k: dict(v) for k, v in replayout.schedules(repo).items()}, sort_keys=True, ensure_ascii=False))

    def save():
        if not w.can_edit:
            return []
        by = ((user or {}).get("username") if user else "") or ""
        new, old = w.snapshot(), w.saved
        if new[0] != old[0]:
            replayout.save_layouts(repo, w.state, by)
        if new[1] != old[1]:
            replayout.save_schedules(repo, w.sched, by)
        return [1]
    w.save = save
    render()
    w.saved = w.snapshot()
    return w
