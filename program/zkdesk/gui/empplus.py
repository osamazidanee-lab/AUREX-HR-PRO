# -*- coding: utf-8 -*-
"""توسعة نافذة الموظف (10.3): أقسام موسّعة بأيقونات لكل تبويب — أساسية، دوام وعمل، وظيفية، راتب، بنوك متعددة، بصمة.
كل حقل يُسجَّل بمفتاح باسم عموده في جدول الموظفين (schema.EMP_NEW8) ويُجمع بـ collect()."""
import json
from datetime import date, datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractSpinBox, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from . import theme

ALLOW_ROWS = (("home", "بدل سكن"), ("car", "بدل مواصلات"), ("food", "بدل طعام"), ("phone", "بدل اتصالات"), ("risk", "بدل خطر / مخاطرة"), ("other", "بدلات أخرى"))
DEDUCT_ROWS = (("health", "تأمين صحي"), ("social", "تأمين اجتماعي"), ("tax", "ضريبة دخل"))
FP_COLORS = ("#2563EB", "#10B981", "#F59E0B", "#EF4444", "#7C3AED", "#EC4899", "#0EA5E9", "#64748B")
FINGERS = ("إبهام", "سبابة", "وسطى", "بنصر", "خنصر")
CURRENCIES = (("₪ شيكل", "ILS"), ("$ دولار", "USD"), ("د.أ دينار", "JOD"), ("€ يورو", "EUR"))
DATE_KEYS = (("confirm_date", "تاريخ التثبيت"), ("next_review", "موعد التقييم القادم"), ("permit_exp", "انتهاء تصريح العمل"), ("salary_from", "تاريخ سريان الراتب"))


def _T(s):
    from . import pages as P
    return P.T(s)


class Reg:
    """سجل حقول: ينشئ الودجت ويحفظها بمفتاح العمود لتجميعها عند الحفظ."""
    def __init__(self, e):
        self.e, self.w, self.kind = e or {}, {}, {}

    def val(self, k, d=""):
        v = self.e.get(k)
        return d if v is None else v

    def line(self, k, ph=""):
        w = QLineEdit(str(self.val(k))); w.setPlaceholderText(ph); self.w[k] = w; self.kind[k] = "s"; return w

    def date(self, k):
        w = self.line(k, "YYYY-MM-DD"); w.setLayoutDirection(Qt.LeftToRight); return w

    def int(self, k, d=0, lo=0, hi=99999, suffix=""):
        w = QSpinBox(); w.setRange(lo, hi); w.setValue(int(float(self.val(k, d) or 0)))
        if suffix:
            w.setSuffix(" " + _T(suffix))
        self.w[k] = w; self.kind[k] = "i"; return w

    def float(self, k, d=0.0, lo=0.0, hi=10 ** 7, suffix="", dec=2):
        w = QDoubleSpinBox(); w.setRange(lo, hi); w.setDecimals(dec); w.setValue(float(self.val(k, d) or 0))
        if suffix:
            w.setSuffix(" " + suffix)
        self.w[k] = w; self.kind[k] = "f"; return w

    def check(self, k, label, d=0):
        w = QCheckBox(_T(label)); w.setChecked(bool(int(float(self.val(k, d) or 0)))); self.w[k] = w; self.kind[k] = "b"; return w

    def combo(self, k, items, d=""):
        w = QComboBox(); [w.addItem(_T(a), b) for a, b in items]
        w.setCurrentIndex(max(w.findData(str(self.val(k, d))), 0)); self.w[k] = w; self.kind[k] = "c"; return w

    def text(self, k, h=70):
        w = QPlainTextEdit(str(self.val(k))); w.setFixedHeight(h); self.w[k] = w; self.kind[k] = "t"; return w

    def collect(self):
        out = {}
        for k, w in self.w.items():
            t = self.kind[k]
            out[k] = (w.text().strip() if t == "s" else w.value() if t in "if" else (1 if w.isChecked() else 0) if t == "b"
                      else (w.currentData() or "") if t == "c" else w.toPlainText().strip())
        return out


def section(title, icon):
    """صندوق قسم بأيقونة ملوّنة وعنوان — يحتوي نموذجاً (form) تُضاف إليه الحقول."""
    f = QFrame(); f.setObjectName("card")
    v = QVBoxLayout(f); v.setContentsMargins(12, 10, 12, 12); v.setSpacing(8)
    h = QHBoxLayout(); ic = QLabel(); ic.setPixmap(theme.lux(icon, 24).pixmap(24, 24)); ic.setFixedSize(24, 24); h.addWidget(ic)
    t = QLabel(_T(title)); t.setStyleSheet("font-weight:800;font-size:14px"); h.addWidget(t); h.addStretch(); v.addLayout(h)
    from . import pages as P
    form = P.rtl_form(QFormLayout()); v.addLayout(form)
    f.form, f.box = form, v
    return f


def put(tab, boxes):
    """يضيف الأقسام لصفحة تبويب: نموذج (QFormLayout) أو عمودي (قبل الـstretch الأخير)."""
    lay = tab.layout()
    for b in boxes:
        if isinstance(lay, QFormLayout):
            lay.addRow(b)
        else:
            lay.insertWidget(max(lay.count() - 1, 0), b)


def _row(*ws):
    h = QHBoxLayout(); h.setContentsMargins(0, 0, 0, 0)
    for w in ws:
        h.addWidget(w)
    box = QWidget(); box.setLayout(h); return box


def _hint(text):
    l = QLabel(_T(text)); l.setWordWrap(True); l.setStyleSheet("color:#64748B;font-size:11px"); return l


# ---------------------------------------------------------------- الأساسية
def basic(dlg, e):
    R = dlg.rx
    s1 = section("الأسماء والتواصل", "customers")
    for lbl, w in (("اسم الشهرة", R.line("nickname")), ("اسم الأم", R.line("mother_name")), ("هاتف إضافي", R.line("phone2")), ("واتساب", R.line("whatsapp", "فارغ = نفس الهاتف")),
                   ("", R.check("notify_wa", "استلام إشعارات واتساب", 1)), ("", R.check("notify_mail", "استلام كشف الراتب بالبريد", 1))):
        s1.form.addRow(_T(lbl), w)
    s2 = section("ملخص تلقائي", "chart")
    dlg.lbl_service, dlg.lbl_age = QLabel(), QLabel()
    s2.form.addRow(_T("مدة الخدمة"), dlg.lbl_service); s2.form.addRow(_T("العمر"), dlg.lbl_age)
    return [s1, s2]


def _years(d):
    try:
        a = datetime.strptime(d.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None
    t = date.today(); m = (t.year - a.year) * 12 + t.month - a.month - (1 if t.day < a.day else 0)
    return max(m, 0)


def refresh_summary(dlg):
    m = _years(dlg.hire.text())
    dlg.lbl_service.setText("—" if m is None else "%d %s %d %s" % (m // 12, _T("سنة"), m % 12, _T("شهر")))
    b = _years(dlg.birth_date.text())
    dlg.lbl_age.setText("—" if b is None else "%d %s" % (b // 12, _T("سنة")))


# ---------------------------------------------------------------- الدوام والعمل
def work(dlg, e):
    R = dlg.rx
    s1 = section("الدوام والسماحيات", "shift")
    for lbl, w in (("ساعات العمل يومياً", R.float("daily_hours", 8, 0, 24, dec=1)), ("مدة الاستراحة (دقيقة)", R.int("break_min", 0, 0, 480)),
                   ("سماح التأخير (دقيقة)", R.int("late_grace", 10, 0, 240)), ("سماح الخروج المبكر (دقيقة)", R.int("early_grace", 5, 0, 240)),
                   ("حد الغياب بلا عذر بالشهر (أيام)", R.int("absent_limit", 3, 0, 31)),
                   ("ورديات بديلة", R.line("alt_shifts", "مثال: مسائية، رمضان")),
                   ("", R.check("late_deduct", "خصم التأخير من الراتب", 1)), ("", R.check("count_break", "احتساب الاستراحة من الدوام", 0)),
                   ("", R.check("need_in", "بصمة الدخول إلزامية", 1)), ("", R.check("need_out", "بصمة الخروج إلزامية", 1))):
        s1.form.addRow(_T(lbl), w)
    s2 = section("التسجيل من الجوال", "device")
    s2.form.addRow("", R.check("mobile_ok", "السماح بالتسجيل من الجوال", 1)); s2.form.addRow("", R.check("need_gps", "يُطلب تحديد الموقع (GPS)", 0))
    s3 = section("الإجازات والرصيد", "customers")
    for lbl, w in (("إجازة سنوية (يوم)", R.float("leave_annual", 21, 0, 365, dec=1)), ("إجازة مرضية (يوم)", R.float("leave_sick", 14, 0, 365, dec=1)),
                   ("إجازة طارئة (يوم)", R.float("leave_emerg", 3, 0, 365, dec=1)), ("رصيد مرحَّل (يوم)", R.float("leave_carry", 0, 0, 365, dec=1)),
                   ("", R.check("carry_over", "ترحيل الرصيد للسنة القادمة", 1))):
        s3.form.addRow(_T(lbl), w)
    s3.box.addWidget(_hint("هذه القيم تُحفظ مع ملف الموظف لتكون مرجعاً للإدارة عند الاحتساب والمراجعة."))
    return [s1, s2, s3]


# ---------------------------------------------------------------- وظيفية إضافية
def job(dlg, e):
    R = dlg.rx
    s1 = section("الوظيفة والمسؤول", "chart")
    for lbl, w in (("الدرجة / المستوى", R.line("grade")), ("المدير المباشر", R.line("manager_name")), ("مركز التكلفة", R.line("cost_center"))):
        s1.form.addRow(_T(lbl), w)
    s2 = section("تواريخ مهمة", "shift")
    for lbl, w in (("تاريخ التثبيت", R.date("confirm_date")), ("موعد التقييم القادم", R.date("next_review"))):
        s2.form.addRow(_T(lbl), w)
    s3 = section("تصريح العمل والرخص", "key")
    for lbl, w in (("رقم تصريح العمل", R.line("permit_no")), ("انتهاء التصريح", R.date("permit_exp")), ("رخصة القيادة / رخص أخرى", R.line("license_info"))):
        s3.form.addRow(_T(lbl), w)
    s4 = section("المهارات واللغات والعهد", "emp")
    for lbl, w in (("المهارات", R.line("skills", "افصل بفاصلة: محاسبة، Excel")), ("اللغات", R.line("languages", "العربية، English")), ("العهد والتجهيزات", R.line("custody_note", "لابتوب، هاتف، بطاقة دخول"))):
        s4.form.addRow(_T(lbl), w)
    s5 = section("سجل الوظيفة (سطر لكل حدث)", "db")
    s5.box.addWidget(R.text("career_log", 90)); s5.box.addWidget(_hint("مثال: 2025 — ترقية إلى محاسب أول"))
    return [s1, s2, s3, s4, s5]


# ---------------------------------------------------------------- الراتب
def _toggle_row(dlg, keys, store, suffix, dec_max):
    """صفوف (تفعيل + قيمة) للبدلات/الاستقطاعات."""
    rows = {}
    for key, label in keys:
        cb = QCheckBox(_T(label)); sp = QDoubleSpinBox(); sp.setRange(0, dec_max); sp.setDecimals(2)
        if suffix:
            sp.setSuffix(" " + suffix)
        v = store.get(key)
        cb.setChecked(v is not None); sp.setValue(float(v or 0)); sp.setEnabled(cb.isChecked())
        cb.toggled.connect(sp.setEnabled); rows[key] = (cb, sp)
    return rows


def _json(s):
    try:
        v = json.loads(s or "{}"); return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def salary(dlg, e):
    R = dlg.rx
    s1 = section("الدفع", "money")
    for lbl, w in (("دورة الدفع", R.combo("pay_cycle", (("شهري", "monthly"), ("نصف شهري", "semi"), ("أسبوعي", "weekly")), "monthly")),
                   ("يوم الصرف من الشهر", R.int("pay_day", 28, 1, 31)),
                   ("طريقة الدفع", R.combo("pay_method", (("تحويل بنكي", "bank"), ("نقداً", "cash"), ("شيك", "cheque")), "bank")),
                   ("تاريخ سريان الراتب", R.date("salary_from")), ("أيام العمل بالشهر", R.int("month_days", 26, 1, 31))):
        s1.form.addRow(_T(lbl), w)
    al = _json(e.get("allow_json"))
    if not al and float(e.get("allowances") or 0) > 0:
        al = {"other": float(e.get("allowances"))}
    dlg._allow_rows = _toggle_row(dlg, ALLOW_ROWS, al, "", 10 ** 7)
    s2 = section("البدلات الثابتة (فعّل ما تحتاجه فقط)", "wallet")
    for k, label in ALLOW_ROWS:
        cb, sp = dlg._allow_rows[k]; s2.form.addRow(cb, sp)
    dlg.allow.setReadOnly(True); dlg.allow.setButtonSymbols(QAbstractSpinBox.NoButtons)     # يُحسب تلقائياً من الصفوف أعلاه
    dlg.lbl_allow = QLabel(); dlg.lbl_allow.setStyleSheet("font-weight:800")
    s2.form.addRow(_T("إجمالي البدلات (يدخل بكشف الراتب)"), dlg.lbl_allow)
    de = _json(e.get("deduct_json"))
    dlg._deduct_rows = _toggle_row(dlg, DEDUCT_ROWS, de, "%", 100)
    s3 = section("الاستقطاعات (تُحسب بالملخص التقديري)", "shield")
    for k, label in DEDUCT_ROWS:
        cb, sp = dlg._deduct_rows[k]; s3.form.addRow(cb, sp)
    s4 = section("العمل الإضافي", "shift")
    for lbl, w in (("معامل أيام العمل العادية ×", R.float("ot_weekday", 1.5, 1, 10)), ("معامل العطل والجمعة ×", R.float("ot_holiday", 2, 1, 10)),
                   ("سقف الإضافي بالشهر (ساعة، 0 = بلا سقف)", R.int("ot_cap", 0, 0, 500)), ("حد أدنى للاحتساب (دقيقة)", R.int("ot_min", 0, 0, 240))):
        s4.form.addRow(_T(lbl), w)
    s5 = section("مكافآت وعمولات", "chart")
    for lbl, w in (("مكافأة سنوية", R.line("annual_bonus", "مثال: راتب كامل")), ("عمولة مبيعات %", R.float("commission_pct", 0, 0, 100)),
                   ("مكافأة حضور كامل (شهرياً)", R.float("attend_bonus", 0))):
        s5.form.addRow(_T(lbl), w)
    s6 = section("ملخص الراتب الشهري المتوقع", "money")
    dlg.lbl_net = QLabel(); dlg.lbl_net.setWordWrap(True); dlg.lbl_net.setStyleSheet("font-size:14px;font-weight:700")
    s6.box.addWidget(dlg.lbl_net)
    for cb, sp in list(dlg._allow_rows.values()) + list(dlg._deduct_rows.values()):
        sp.valueChanged.connect(lambda *_: refresh_salary(dlg)); cb.toggled.connect(lambda *_: refresh_salary(dlg))
    for w in (dlg.base, dlg.rate):
        w.valueChanged.connect(lambda *_: refresh_salary(dlg))
    dlg.stype.currentIndexChanged.connect(lambda *_: refresh_salary(dlg))
    for k in ("daily_hours", "month_days"):
        if k in R.w:
            R.w[k].valueChanged.connect(lambda *_: refresh_salary(dlg))
    return [s1, s2, s3, s4, s5, s6]


def refresh_salary(dlg):
    al = sum(sp.value() for cb, sp in dlg._allow_rows.values() if cb.isChecked())
    dlg.allow.setValue(al); dlg.lbl_allow.setText("%.2f" % al)
    if dlg.stype.currentData() == "hourly":
        hrs = dlg.rx.w["daily_hours"].value() if "daily_hours" in dlg.rx.w else 8
        days = dlg.rx.w["month_days"].value() if "month_days" in dlg.rx.w else 26
        base = dlg.rate.value() * hrs * days; note = " (%s)" % _T("تقدير: أجر الساعة × ساعات اليوم × أيام الشهر")
    else:
        base, note = dlg.base.value(), ""
    pct = sum(sp.value() for cb, sp in dlg._deduct_rows.values() if cb.isChecked())
    ded = (base + al) * pct / 100.0
    dlg.lbl_net.setText("%s: %.2f%s\n%s: %.2f\n%s: %.2f (%.1f%%)\n%s: %.2f" % (_T("الأساسي"), base, note, _T("البدلات"), al, _T("الاستقطاعات"), ded, pct, _T("الصافي التقديري"), base + al - ded))


# ---------------------------------------------------------------- البنوك المتعددة
class AccountBox(QFrame):
    """حساب بنكي إضافي بنفس حقول الحساب الرئيسي."""
    KEYS = (("name", "اسم البنك"), ("holder", "اسم صاحب الحساب"), ("account", "رقم الحساب"), ("iban", "IBAN"), ("branch", "الفرع / العنوان"), ("swift", "SWIFT"))

    def __init__(self, data, on_remove, on_change):
        super().__init__(); self.setObjectName("card")
        from . import pages as P
        v = QVBoxLayout(self); v.setContentsMargins(10, 8, 10, 10)
        h = QHBoxLayout(); ic = QLabel(); ic.setPixmap(theme.lux("wallet", 22).pixmap(22, 22)); h.addWidget(ic)
        h.addWidget(QLabel("<b>%s</b>" % _T("حساب بنكي إضافي"))); h.addStretch()
        rm = QPushButton(_T("🗑 حذف")); rm.clicked.connect(lambda: on_remove(self)); h.addWidget(rm); v.addLayout(h)
        f = P.rtl_form(QFormLayout()); v.addLayout(f); self.w = {}
        for k, lbl in self.KEYS:
            w = QLineEdit(str(data.get(k, ""))); self.w[k] = w; f.addRow(_T(lbl), w)
        self.cur = QComboBox(); [self.cur.addItem(a, b) for a, b in CURRENCIES]; self.cur.setCurrentIndex(max(self.cur.findData(data.get("cur", "ILS")), 0)); f.addRow(_T("العملة"), self.cur)
        self.pct = QDoubleSpinBox(); self.pct.setRange(0, 100); self.pct.setSuffix(" %"); self.pct.setValue(float(data.get("pct", 0) or 0)); self.pct.valueChanged.connect(on_change); f.addRow(_T("نسبة من صافي الراتب"), self.pct)

    def get(self):
        d = {k: w.text().strip() for k, w in self.w.items()}; d["cur"] = self.cur.currentData(); d["pct"] = self.pct.value(); return d


def bank(dlg, e):
    R = dlg.rx
    try:
        accts = json.loads(e.get("bank_accounts") or "[]")
        accts = accts if isinstance(accts, list) else []
    except ValueError:
        accts = []
    first = accts[0] if accts else {}
    s1 = section("الحساب الرئيسي (إضافة لما فوق)", "wallet")
    holder = QLineEdit(first.get("holder", "")); swift = QLineEdit(first.get("swift", ""))
    cur = QComboBox(); [cur.addItem(a, b) for a, b in CURRENCIES]; cur.setCurrentIndex(max(cur.findData(first.get("cur", "ILS")), 0))
    pct = QDoubleSpinBox(); pct.setRange(0, 100); pct.setSuffix(" %"); pct.setValue(float(first.get("pct", 100) or 0))
    dlg._b1 = (holder, swift, cur, pct)
    for lbl, w in (("اسم صاحب الحساب", holder), ("SWIFT", swift), ("العملة", cur), ("نسبة من صافي الراتب", pct)):
        s1.form.addRow(_T(lbl), w)
    s2 = section("حسابات بنكية أخرى", "wallet")
    dlg._acc_boxes = []; dlg._acc_lay = QVBoxLayout(); s2.box.addLayout(dlg._acc_lay)

    def changed(*_):
        refresh_split(dlg)

    def remove(b):
        dlg._acc_boxes.remove(b); dlg._acc_lay.removeWidget(b); b.deleteLater(); refresh_split(dlg)

    def add(data=None):
        b = AccountBox(data or {}, remove, changed); dlg._acc_boxes.append(b); dlg._acc_lay.addWidget(b); refresh_split(dlg)
    dlg._add_acc = add
    for a in accts[1:]:
        add(a)
    ab = QPushButton(_T("➕ إضافة حساب بنكي")); ab.clicked.connect(lambda: add({"pct": 0})); s2.box.addWidget(ab)
    s3 = section("محفظة إلكترونية", "device")
    prov = R.combo("wallet_provider", (("— بلا —", ""), ("جوال باي", "jawwal"), ("بال باي", "palpay"), ("محفظة أخرى", "other")), "")
    for lbl, w in (("المزوّد", prov), ("رقم المحفظة", R.line("wallet_no"))):
        s3.form.addRow(_T(lbl), w)
    dlg._wpct = QDoubleSpinBox(); dlg._wpct.setRange(0, 100); dlg._wpct.setSuffix(" %"); dlg._wpct.setValue(float(first.get("wallet_pct", 0) or 0))
    s3.form.addRow(_T("نسبة من صافي الراتب"), dlg._wpct)
    s4 = section("توزيع صافي الراتب", "chart")
    dlg.lbl_split = QLabel(); dlg.lbl_split.setWordWrap(True); dlg.lbl_split.setStyleSheet("font-weight:700"); s4.box.addWidget(dlg.lbl_split)
    for w in (pct, dlg._wpct):
        w.valueChanged.connect(changed)
    refresh_split(dlg)
    return [s1, s2, s3, s4]


def _split_total(dlg):
    return dlg._b1[3].value() + sum(b.pct.value() for b in dlg._acc_boxes) + dlg._wpct.value()


def refresh_split(dlg):
    if not hasattr(dlg, "lbl_split"):
        return
    tot = _split_total(dlg); ok = abs(tot - 100) < 0.01
    dlg.lbl_split.setText("%s: %.1f%%  %s" % (_T("مجموع النسب"), tot, "✓" if ok else "— " + _T("يجب أن يساوي 100% عند وجود أكثر من حساب")))
    dlg.lbl_split.setStyleSheet("font-weight:700;color:%s" % ("#16A34A" if ok else "#DC2626"))


def bank_data(dlg):
    """(قائمة الحسابات JSON، محفظة) — الحساب الرئيسي أول عنصر ويعكس حقول البنك الأصلية."""
    holder, swift, cur, pct = dlg._b1
    main = {"name": dlg.bank_name.text().strip(), "holder": holder.text().strip(), "account": dlg.bank_acc.text().strip(), "iban": dlg.bank_iban.text().strip(),
            "branch": dlg.bank_addr.text().strip(), "swift": swift.text().strip(), "cur": cur.currentData(), "pct": pct.value(), "wallet_pct": dlg._wpct.value()}
    return json.dumps([main] + [b.get() for b in dlg._acc_boxes], ensure_ascii=False)


# ---------------------------------------------------------------- البصمة وطرق التحقق
def fingerprint(dlg, e):
    R = dlg.rx; repo = dlg.repo
    s1 = section("طرق التحقق المستعملة فعلياً", "finger")
    s1.box.addWidget(_hint("تُحسب من بصمات الموظف المسجَّلة: كل بصمة تحمل طريقة تحققها (إصبع، كف، بطاقة، وجه، كلمة سر)."))
    if e.get("code") is not None and e.get("id"):
        st = repo.employee_method_stats(e["code"])
        if st:
            top = next(iter(st))
            lab = QLabel("<b>%s: %s</b><br>%s" % (_T("الأكثر استعمالاً"), _T(top), " · ".join("%s %d" % (_T(k), v) for k, v in st.items())))
        else:
            lab = QLabel(_T("لا توجد بصمات مسجَّلة لهذا الموظف بعد."))
        lab.setWordWrap(True); s1.box.addWidget(lab)
    s2 = section("الأصابع المسجَّلة على الجهاز (للتوثيق)", "finger")
    have = set(str(e.get("fp_fingers") or "").split(",")); dlg._fing = []
    for hand, base in (("اليد اليمنى", 0), ("اليد اليسرى", 5)):
        row = QHBoxLayout(); row.addWidget(QLabel("<b>%s</b>" % _T(hand)))
        for i, nm in enumerate(FINGERS):
            b = QPushButton(_T(nm)); b.setCheckable(True); b.setChecked(str(base + i) in have)
            b.setStyleSheet("QPushButton{border:1.5px solid #CBD5E1;border-radius:10px;padding:4px 8px}QPushButton:checked{background:#7C3AED;color:#fff;border-color:#7C3AED}")
            dlg._fing.append(b); row.addWidget(b)
        w = QWidget(); w.setLayout(row); s2.box.addWidget(w)
    s2.box.addWidget(_hint("البصمات نفسها تُسجَّل على الجهاز مباشرة؛ هذه علامات للمتابعة فقط."))
    s3 = section("نوع المستخدم على الجهاز", "key")
    s3.form.addRow(_T("الصلاحية"), R.combo("device_priv", (("مستخدم عادي", "0"), ("مدير الجهاز", "14")), "0"))
    s4 = section("لون الموظف في الجداول", "chart")
    s4.form.addRow("", R.check("fp_auto", "تلوين تلقائي حسب جهاز البصمة الرئيسي", 1))
    dlg._fpcol = str(e.get("fp_color") or FP_COLORS[0]); row = QHBoxLayout(); dlg._sw = []
    for c in FP_COLORS:
        b = QPushButton(); b.setFixedSize(26, 26); b.setCheckable(True); b.setChecked(c == dlg._fpcol)
        b.setStyleSheet("QPushButton{background:%s;border-radius:13px;border:2px solid #fff}QPushButton:checked{border:3px solid #1E293B}" % c)
        b.clicked.connect(lambda _=False, c=c: _pick_color(dlg, c)); dlg._sw.append((c, b)); row.addWidget(b)
    row.addStretch(); w = QWidget(); w.setLayout(row); s4.form.addRow(_T("اللون اليدوي"), w)
    boxes = [s1, s2, s3, s4]
    if e.get("id"):
        pal = repo.device_palette(); s5 = section("الأجهزة المسجَّل عليها", "device"); rows = repo.employee_devices(e["code"])
        if not rows:
            s5.box.addWidget(QLabel(_T("لا توجد بصمات على أي جهاز بعد.")))
        for r in rows:
            c = pal.get(r["device_id"], "#94A3B8")
            l = QLabel("<span style='color:%s;font-size:16px'>●</span> <b>%s</b> — %d %s — %s %s" % (c, r["device_name"] or _T("غير معروف"), r["c"], _T("بصمة"), _T("آخر بصمة"), str(r["last_ts"])[:16]))
            s5.box.addWidget(l)
        s6 = section("آخر التسجيلات وطريقة التحقق", "shift")
        last = repo.employee_last_punches(e["code"], 8)
        if not last:
            s6.box.addWidget(QLabel(_T("لا توجد تسجيلات.")))
        for r in last:
            c = pal.get(r["device_id"], "#94A3B8")
            s6.box.addWidget(QLabel("<span style='color:%s'>●</span> %s — <b>%s</b> — %s" % (c, str(r["ts"])[:19], _T(repo.method_label(r.get("method"), r.get("source"))), r["device_name"] or "")))
        boxes += [s5, s6]
    return boxes


def _pick_color(dlg, c):
    dlg._fpcol = c
    for cc, b in dlg._sw:
        b.setChecked(cc == c)
    dlg.rx.w["fp_auto"].setChecked(False)


# ---------------------------------------------------------------- جمع + تحقق
def validate(dlg):
    """رسالة خطأ أو None."""
    for k, lbl in DATE_KEYS:
        t = dlg.rx.w[k].text().strip() if k in dlg.rx.w else ""
        if t:
            try:
                datetime.strptime(t, "%Y-%m-%d")
            except ValueError:
                return "%s يجب أن يكون بصيغة YYYY-MM-DD" % lbl
    if dlg.can_salary and (dlg._acc_boxes or dlg._wpct.value() > 0) and abs(_split_total(dlg) - 100) >= 0.01:
        return "مجموع نسب توزيع الراتب على الحسابات يجب أن يساوي 100%"
    return None


SALARY_KEYS = ("pay_cycle", "pay_day", "pay_method", "salary_from", "month_days", "allow_json", "deduct_json", "ot_weekday", "ot_holiday", "ot_cap", "ot_min",
               "commission_pct", "attend_bonus", "annual_bonus", "bank_accounts", "wallet_provider", "wallet_no", "bank_split")


def collect(dlg):
    d = dlg.rx.collect()
    d["device_priv"] = int(d.get("device_priv") or 0)
    d["fp_fingers"] = ",".join(str(i) for i, b in enumerate(dlg._fing) if b.isChecked())
    d["fp_color"] = dlg._fpcol
    d["allow_json"] = json.dumps({k: sp.value() for k, (cb, sp) in dlg._allow_rows.items() if cb.isChecked()}, ensure_ascii=False)
    d["deduct_json"] = json.dumps({k: sp.value() for k, (cb, sp) in dlg._deduct_rows.items() if cb.isChecked()}, ensure_ascii=False)
    d["bank_accounts"] = bank_data(dlg); d["bank_split"] = "pct"
    if not dlg.can_salary:
        for k in SALARY_KEYS:
            d.pop(k, None)
    return d
