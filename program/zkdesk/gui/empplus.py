# -*- coding: utf-8 -*-
"""نافذة الموظف (10.3.1): كل تبويب = صفحة بعمودين من البطاقات (انظر empui.py). كل حقل إضافي يُسجَّل بمفتاح باسم عموده
في جدول الموظفين (schema.EMP_NEW8) ويُجمع بـ collect()."""
import json
from datetime import date, datetime

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QAbstractSpinBox, QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QSpinBox, QVBoxLayout, QWidget)

from . import theme
from .empui import FormGrid, Seg, Switch, Toggle, section

ALLOW_ROWS = (("home", "بدل سكن"), ("car", "بدل مواصلات"), ("food", "بدل طعام"), ("phone", "بدل اتصالات"), ("risk", "بدل مخاطرة"), ("other", "بدلات أخرى"))
ALLOW_TINT = {"cola": "#16A34A", "home": "#2563EB", "car": "#7C3AED", "food": "#64748B", "phone": "#0891B2", "risk": "#D97706", "other": "#475569"}
DEDUCT_ROWS = (("health", "تأمين صحي"), ("social", "تأمين اجتماعي"), ("tax", "ضريبة دخل"))
DEDUCT_TINT = {"health": "#16A34A", "social": "#0891B2", "tax": "#64748B"}
FP_COLORS = ("#2563EB", "#10B981", "#F59E0B", "#EF4444", "#7C3AED", "#EC4899", "#0EA5E9", "#64748B")
FINGERS = ("إبهام", "سبابة", "وسطى", "بنصر", "خنصر")
CURRENCIES = (("₪ شيكل", "ILS"), ("$ دولار", "USD"), ("د.أ دينار", "JOD"), ("€ يورو", "EUR"))
DATE_KEYS = (("confirm_date", "تاريخ التثبيت"), ("next_review", "موعد التقييم القادم"), ("permit_exp", "انتهاء تصريح العمل"), ("medical_exp", "انتهاء الفحص الطبي"), ("salary_from", "تاريخ سريان الراتب"))
SPLIT_COLORS = ("#0284C7", "#059669", "#D97706", "#7C3AED", "#DB2777", "#64748B")


def _T(s):
    from . import pages as P
    return P.T(s)


def _fin_defaults(repo):
    """100.41.0: افتراضات الموظف الجديد (دورة ويوم الصرف، معاملات الإضافي، طرق الدفع) من «النظام المالي»."""
    out = {"otw": 1.5, "oth": 2.0, "cycle": "monthly", "day": 28, "methods": ["bank", "cash", "cheque"]}
    if repo is None:
        return out
    try:
        from .. import finrules
        out["otw"] = float(repo.num_setting("ot_weekday_default", 1.5) or 1.5); out["oth"] = float(repo.num_setting("ot_holiday_default", 2.0) or 2.0)
        out["cycle"] = repo.setting("pay_cycle_default", "monthly") or "monthly"
        out["day"] = int(repo.num_setting("pay_day_default", 0)) or 28
        out["methods"] = finrules.pay_methods(repo)
    except Exception:
        pass
    return out


def _pay_methods(fd, cur):
    """طرق الدفع المسموحة فقط (+ طريقة الموظف الحالية لو انشالت، حتى ما تضيع)."""
    from .. import finrules
    keep = list(fd["methods"]) + ([cur] if cur and cur not in fd["methods"] else [])
    return tuple((t, k) for k, t in finrules.PAY_METHODS if k in keep)


class Reg:
    """سجل حقول: ينشئ الودجت ويحفظها بمفتاح العمود لتجميعها عند الحفظ."""
    def __init__(self, e):
        self.e, self.w, self.kind = e or {}, {}, {}

    def val(self, k, d=""):
        v = self.e.get(k)
        return d if v is None else v

    def line(self, k, ph=""):
        w = QLineEdit(str(self.val(k))); w.setPlaceholderText(ph); self.w[k] = w; self.kind[k] = "s"; return w

    def hhmm(self, k):
        from PySide6.QtCore import QRegularExpression
        from PySide6.QtGui import QRegularExpressionValidator
        w = self.line(k, "HH:MM"); w.setLayoutDirection(Qt.LeftToRight); w.setMaximumWidth(90); w.setAlignment(Qt.AlignCenter)
        w.setValidator(QRegularExpressionValidator(QRegularExpression(r"^(|[0-2]?\d?(:[0-5]?\d?)?)$"))); return w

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

    def check(self, k, label, d=0, tint="#2563EB"):
        w = Toggle(_T(label), tint); w.setChecked(bool(int(float(self.val(k, d) or 0)))); self.w[k] = w; self.kind[k] = "b"; return w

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


def ro(text=""):
    """مربع قراءة فقط بشكل الحقل (للقيم المحسوبة)."""
    l = QLabel(text); l.setMinimumHeight(34)
    l.setStyleSheet("border:1px solid #DDE3F7;border-radius:11px;padding:0 10px;font-weight:800;background:#F8FAFF;color:#475569"); return l


def wide(w):
    w.setProperty("wide", True); return w


def _hint(text):
    l = QLabel(_T(text)); l.setWordWrap(True); l.setObjectName("chint"); return l


def _years(d):
    try:
        a = datetime.strptime(d.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None
    t = date.today(); m = (t.year - a.year) * 12 + t.month - a.month - (1 if t.day < a.day else 0)
    return max(m, 0)


def _shifts(dlg):
    """100.37.0: الورديات تُقرأ مرة وحدة لكل شاشة موظف (كانت تُطلب من السيرفر مع كل ضغطة على يوم أو وردية)."""
    v = getattr(dlg, "_shifts", None)
    if v is None:
        v = dlg._shifts = dlg.repo.shifts()
    return v


def refresh_summary(dlg):
    m = _years(dlg.hire.text())
    dlg.lbl_service.setText("—" if m is None else "%d %s %d %s" % (m // 12, _T("سنة"), m % 12, _T("شهر")))
    b = _years(dlg.birth_date.text())
    dlg.lbl_age.setText("—" if b is None else "%d %s" % (b // 12, _T("سنة")))


# ---------------------------------------------------------------- الأساسية
def tab_basic(dlg, e, pg):
    R = dlg.rx
    s1 = section("الهوية والأرقام", "emp")
    for lbl, w in (("رقم الموظف", dlg.code), ("رقم البصمة على الجهاز (UID)", dlg.uid), ("رقم البطاقة / الشارة", dlg.card)):
        s1.form.addRow(_T(lbl), w)
    s2 = section("الأسماء", "customers")
    dlg.lbl_age = ro()
    for lbl, w in (("الاسم بالعربي", dlg.name_ar), ("الاسم بالإنجليزي", dlg.name_en), ("اسم الشهرة", R.line("nickname")), ("اسم الأم", R.line("mother_name")),
                   ("تاريخ الميلاد", dlg.birth_date), ("العمر", dlg.lbl_age)):
        s2.form.addRow(_T(lbl), w)
    s3 = section("بيانات شخصية", "key")
    s3.form.addRow(_T("الجنس"), wide(Seg(dlg.gender)))
    for lbl, w in (("الجنسية", dlg.nationality), ("رقم الهوية (مشفّر)", dlg.nid), ("فصيلة الدم", dlg.blood)):
        s3.form.addRow(_T(lbl), w)
    s3.form.addRow(_T("الحالة الاجتماعية"), wide(Seg(dlg.marital, "blue")))
    s4 = section("التواصل", "device")
    for lbl, w in (("الهاتف (مشفّر)", dlg.phone), ("واتساب", R.line("whatsapp", "فارغ = نفس الهاتف")), ("هاتف إضافي", R.line("phone2")), ("البريد (مشفّر)", dlg.email)):
        s4.form.addRow(_T(lbl), w)
    s4.form.addRow("", R.check("notify_wa", "استلام إشعارات واتساب", 1, "#16A34A")); s4.form.addRow("", R.check("notify_mail", "استلام كشف الراتب بالبريد", 1))
    s5 = section("التعيين والقسم", "dept")
    dlg.lbl_service = ro()
    for lbl, w in (("القسم", dlg.dept), ("المسمى الوظيفي", dlg.job),          # 100.32.0: الوردية والتناوب انتقلوا لصفحة «الدوام وأيام الراحة»
                   ("تاريخ التعيين", dlg.hire), ("مدة الخدمة", dlg.lbl_service)):
        s5.form.addRow(_T(lbl), w)
    s6 = section("الحالة والملاحظات", "check")
    dlg.active.tint = "#16A34A"; s6.form.addRow("", dlg.active)
    s6.form.addRow(_T("ملاحظات"), wide(dlg.notes)); dlg.notes.setFixedHeight(64)
    pg.add(s1, 0); pg.add(s2, 0); pg.add(s3, 0); pg.add(s4, 1); pg.add(s5, 1); pg.add(s6, 1)


def tab_personal(dlg, e, pg):
    s1 = section("الميلاد والجواز", "key")
    for lbl, w in (("مكان الميلاد", dlg.birth_place), ("الديانة", dlg.religion), ("رقم جواز السفر", dlg.passport)):
        s1.form.addRow(_T(lbl), w)
    s2 = section("العمل السابق", "shift")
    for lbl, w in (("المهنة السابقة", dlg.prevjob), ("جهة العمل السابقة", dlg.prevemp)):
        s2.form.addRow(_T(lbl), w)
    pg.add(s1, 0); pg.add(s2, 1)


def tab_social(dlg, e, pg):
    s1 = section("الحالة العائلية", "customers")
    for lbl, w in (("عدد الأبناء", dlg.kids), ("عدد المعالين", dlg.deps), ("عدد الزوجات", dlg.wives)):
        s1.form.addRow(_T(lbl), w)
    s2 = section("التعليم", "chart")
    for lbl, w in (("المؤهل العلمي", dlg.edu), ("التخصص", dlg.major)):
        s2.form.addRow(_T(lbl), w)
    pg.add(s1, 0); pg.add(s2, 1)


def tab_address(dlg, e, pg):
    s1 = section("العنوان", "dept")
    for lbl, w in (("المحافظة", dlg.gov), ("المنطقة", dlg.region)):
        s1.form.addRow(_T(lbl), w)
    s1.form.addRow(_T("العنوان التفصيلي"), wide(dlg.addr))
    s2 = section("جهة اتصال الطوارئ", "device")
    for lbl, w in (("الاسم", dlg.em_name), ("صلة القرابة", dlg.em_rel), ("رقم الهاتف", dlg.em_phone)):
        s2.form.addRow(_T(lbl), w)
    pg.add(s1, 0); pg.add(s2, 1)


# ---------------------------------------------------------------- الدوام والعمل
DAY_ORDER = (5, 6, 0, 1, 2, 3, 4)          # السبت أولاً (رقم اليوم = weekday: 0 الاثنين … 6 الأحد)
BULB_QSS = ("QPushButton{border-radius:12px;padding:6px 10px;font-weight:900;font-size:13px;border:1.5px solid #E2E8F0;background:#F8FAFC;color:#94A3B8}"
            "QPushButton:checked{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #FFF3C4,stop:1 #FFF8E6);border:1.5px solid #E9C46A;color:#8A6A1E}")


def tab_work(dlg, e, pg):
    """100.32.0: «نظام الدوام» — دوام خاص لهذا الموظف (كل يوم بيضوّي أو بيطفي ولكل يوم وقته) أو حسب الورديات."""
    from .. import attendance as A
    from .pages import TimePick
    R = dlg.rx
    s1 = section("نظام الدوام وأيام الراحة", "shift")
    pg.add_full(s1)                      # 100.39.1: البطاقة بمكانها بالنافذة قبل ما تتعبّى (أسرع بكثير من نقلها بعدين)
    s1.form.addRow(_T("طبيعة العمل"), wide(Seg(dlg.work_nature, "blue")))
    s1.form.addRow(_T("مكان العمل"), dlg.work_loc)
    mode = QWidget(); mh = QHBoxLayout(mode); mh.setContentsMargins(0, 0, 0, 0); mh.setSpacing(6)
    dlg._m_custom = QPushButton("🗓  " + _T("دوام خاص لهذا الموظف") + "\n" + _T("أوقات وأيام بتحددها أنت"))
    dlg._m_shift = QPushButton("🔄  " + _T("حسب الورديات") + "\n" + _T("وردية ثابتة أو تناوب"))
    for b_ in (dlg._m_custom, dlg._m_shift):          # 100.33.0: بطاقتين كبار — المختارة كحلي بخط ذهبي
        b_.setCheckable(True); b_.setAutoExclusive(True); b_.setMinimumHeight(64); b_.setCursor(Qt.PointingHandCursor); mh.addWidget(b_, 1)
        b_.setStyleSheet("QPushButton{border-radius:16px;border:1.5px solid #E2E8F0;background:#F1F4FA;color:#64748B;font-weight:900;font-size:14px;padding:6px}"
                         "QPushButton:checked{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0B1430,stop:1 #1A2A66);color:#F3D98B;border:1.5px solid #C99A2E}"
                         "QPushButton:hover:!checked{border-color:#C99A2E}")
    s1.form.addRow(wide(mode))
    # --- لوحة الدوام الخاص: سطر لكل يوم
    cust = QWidget(); cv = QVBoxLayout(cust); cv.setContentsMargins(0, 0, 0, 0); cv.setSpacing(5)
    quick = QHBoxLayout(); quick.setSpacing(5); ql = QLabel(_T("سريع:")); ql.setStyleSheet("font-weight:800;color:#64748B"); quick.addWidget(ql)
    plan = A.day_plan(e)
    ws, we = str(e.get("work_start") or ""), str(e.get("work_end") or "")
    dlg._legacy_hours = (ws, we)
    if not plan and ws and we and not e.get("pattern_id"):   # من النسخة القديمة: وقت خاص واحد لكل أيام الدوام
        # 100.32.1: أيام الراحة من ملف الموظف، وإذا فاضية فمن عطلة ورديته (مثل ما كان البرنامج يحسبها) — مش الجمعة بس
        rd = str(e.get("rest_days") or "").strip()
        if not rd:
            sh0 = next((x for x in _shifts(dlg) if x["id"] == e.get("shift_id")), None) or next((x for x in _shifts(dlg) if x.get("active", 1)), None)
            rd = str((sh0 or {}).get("weekend") or "4,5")
        off = set(x.strip() for x in rd.split(","))
        plan = {d: (ws, we) for d in range(7) if str(d) not in off}
    dlg._days = {}; dlg._rows = {}
    for d in DAY_ORDER:
        # 100.33.0: سطر لكل يوم مثل التصميم: 💡 اليوم [مفتاح] من [الصبح 08:00] لـ [العصر 16:00] ▬▬ شريط الساعات ▬▬ [8 ساعات]
        fr_ = QFrame(); fr_.setObjectName("dayrow"); row = QHBoxLayout(fr_); row.setContentsMargins(10, 5, 10, 5); row.setSpacing(8)
        hm = plan.get(d) or ("08:00", "16:00")
        sw = Switch(d in plan if plan else d not in (4,), _T("يوم دوام أو راحة"))
        ic = QLabel(); ic.setFixedWidth(30); ic.setAlignment(Qt.AlignCenter)
        nm = QLabel(_T(A.DAYS_AR[d])); nm.setFixedWidth(78); nm.setStyleSheet("font-weight:900;font-size:14px;background:transparent")
        a, b = TimePick(hm[0]), TimePick(hm[1])
        fl, tl = QLabel(_T("من")), QLabel(_T("لـ"))
        bar = HoursBar(); hrs = QLabel(); hrs.setMinimumWidth(86); hrs.setAlignment(Qt.AlignCenter)
        rest = QLabel(_T("يوم راحة")); rest.setStyleSheet("color:#94A3B8;font-weight:800;font-size:14px;background:transparent")
        for w_ in (ic, nm, sw, fl, a, tl, b, rest):
            row.addWidget(w_)
        row.addWidget(bar, 1); row.addWidget(hrs)
        cv.addWidget(fr_); dlg._days[d] = (sw, a, b, hrs); dlg._rows[d] = (fr_, ic, fl, tl, bar, rest)
        for sig in (sw.toggled, a.timeChanged, b.timeChanged):
            sig.connect(lambda *_: _work_refresh(dlg))
    same = QPushButton(_T("نفس الوقت كل يوم")); same.setCursor(Qt.PointingHandCursor); same.setObjectName("seg"); same.clicked.connect(lambda: _work_quick(dlg, None)); quick.addWidget(same)
    for text, hours in (("8 ساعات", 8), ("10 ساعات", 10), ("12 ساعة", 12)):
        qb = QPushButton(_T(text)); qb.setCursor(Qt.PointingHandCursor); qb.clicked.connect(lambda _=False, h=hours: _work_quick(dlg, h)); quick.addWidget(qb)
    quick.addStretch()
    cv.insertLayout(0, quick)
    dlg._custom_box = wide(cust); s1.form.addRow(dlg._custom_box)
    # --- لوحة الورديات: الوردية/التناوب + أيام الراحة (بتضوّي = دوام، مطفية = راحة)
    shw = QWidget(); sv = rtl_form_layout(shw)
    sv.addRow(_T("الوردية"), dlg.shift); sv.addRow(_T("نظام التناوب"), dlg.pat); sv.addRow(_T("بداية دورة التناوب"), dlg.pat_start)
    days = QWidget(); dh = QHBoxLayout(days); dh.setContentsMargins(0, 0, 0, 0); dh.setSpacing(6)
    for d in DAY_ORDER:
        c = dlg.rest[d]; c.setStyleSheet(BULB_QSS); dh.addWidget(c, 1); c.toggled.connect(lambda *_: _work_refresh(dlg))
    sv.addRow(_T("أيام الدوام (المضوّي = دوام · المطفي = راحة)"), days)
    dlg._shift_box = wide(shw); s1.form.addRow(dlg._shift_box)
    # rest buttons قديماً «مضغوط = راحة» → هون «مضوّي = دوام»: نعكس الحالة بالعرض ونرجعها عند الحفظ
    for d in range(7):
        dlg.rest[d].setChecked(not dlg.rest[d].isChecked())
    if not str(e.get("rest_days") or "").strip():
        sh = next((x for x in _shifts(dlg) if x["id"] == e.get("shift_id")), None) or next((x for x in _shifts(dlg) if x.get("active", 1)), None)
        off = set(str((sh or {}).get("weekend") or "4,5").split(","))
        for d in range(7):
            dlg.rest[d].setChecked(str(d) not in off)
    dlg.work_sum = QLabel(); dlg.work_sum.setWordWrap(True)
    dlg.work_sum.setStyleSheet("background:#F0FDF4;color:#166534;border:1px solid #BBF7D0;border-radius:12px;padding:8px 10px;font-weight:800")
    s1.form.addRow(wide(dlg.work_sum))
    dlg._m_custom.toggled.connect(lambda *_: _work_refresh(dlg)); dlg._m_shift.toggled.connect(lambda *_: _work_refresh(dlg))
    dlg.shift.currentIndexChanged.connect(lambda *_: _work_refresh(dlg)); dlg.pat.currentIndexChanged.connect(lambda *_: _work_refresh(dlg))
    (dlg._m_custom if plan else dlg._m_shift).setChecked(True)
    if not getattr(dlg, "can_hours", True):
        for w_ in (dlg._m_custom, dlg._m_shift, cust):
            w_.setEnabled(False)
        dlg._m_custom.setToolTip(_T("ليس لديك صلاحية تعديل وقت الدوام"))
    _work_refresh(dlg)
    s2 = section("التأخير والاستراحة والسماحيات", "shift"); pg.add(s2, 0)
    for lbl, w in (("سماح التأخير (دقيقة)", R.int("late_grace", 10, 0, 240)), ("سماح الخروج المبكر (دقيقة)", R.int("early_grace", 5, 0, 240)),
                   ("مدة الاستراحة (دقيقة)", R.int("break_min", 0, 0, 480)), ("حد الغياب بلا عذر بالشهر (أيام)", R.int("absent_limit", 3, 0, 31))):
        s2.form.addRow(_T(lbl), w)
    s2.form.addRow("", R.check("late_deduct", "خصم التأخير من الراتب", 1, "#DC2626")); s2.form.addRow("", R.check("count_break", "احتساب الاستراحة من الدوام", 0))
    s2.form.addRow("", R.check("need_in", "بصمة الدخول إلزامية", 1)); s2.form.addRow("", R.check("need_out", "بصمة الخروج إلزامية", 1))
    s3 = section("أجهزة وأماكن التسجيل", "finger"); pg.add(s3, 1)
    s3.form.addRow("", R.check("mobile_ok", "السماح بالتسجيل من الجوال", 1, "#16A34A")); s3.form.addRow("", R.check("need_gps", "يُطلب تحديد الموقع (GPS)", 0, "#16A34A"))
    s4 = section("الإجازات والرصيد", "customers"); pg.add(s4, 1)
    for lbl, w in (("إجازة سنوية (يوم)", R.float("leave_annual", 21, 0, 365, dec=1)), ("إجازة مرضية (يوم)", R.float("leave_sick", 14, 0, 365, dec=1)),
                   ("إجازة طارئة (يوم)", R.float("leave_emerg", 3, 0, 365, dec=1)), ("رصيد مرحَّل (يوم)", R.float("leave_carry", 0, 0, 365, dec=1))):
        s4.form.addRow(_T(lbl), w)
    s4.form.addRow("", R.check("carry_over", "ترحيل الرصيد للسنة القادمة", 1, "#16A34A"))
    s4.box.addWidget(_hint("هذه القيم تُحفظ مع ملف الموظف لتكون مرجعاً للإدارة عند الاحتساب والمراجعة."))
    s5 = section("الورديات البديلة", "shift"); pg.add(s5, 0)
    s5.form.addRow(_T("أسماء الورديات"), wide(R.line("alt_shifts", "مثال: مسائية، رمضان")))


class HoursBar(QWidget):
    """100.33.0: شريط اليوم (24 ساعة) والجزء الملوّن هو وقت الدوام — بيبيّن طول الدوام بنظرة."""
    def __init__(self):
        super().__init__(); self.setMinimumWidth(120); self.setFixedHeight(22); self.start, self.mins = None, 0

    def set_span(self, start, mins):
        self.start, self.mins = start, mins; self.update()

    def paintEvent(self, ev):
        from PySide6.QtGui import QLinearGradient
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(2, 7, self.width() - 4, 8); p.setPen(Qt.NoPen); p.setBrush(QColor(theme.c("#EEF1F7", "line"))); p.drawRoundedRect(r, 4, 4)
        if self.start is None or not self.mins:
            return
        w = r.width(); rtl = self.layoutDirection() == Qt.RightToLeft
        segs = []
        s0, e0 = self.start, self.start + self.mins
        segs.append((s0, min(e0, 1440)))
        if e0 > 1440:                                   # وردية ليلية بتعدّي نص الليل
            segs.append((0, e0 - 1440))
        for a, b in segs:
            x0, x1 = r.left() + w * a / 1440, r.left() + w * b / 1440
            if rtl:
                x0, x1 = r.right() - (x1 - r.left()), r.right() - (x0 - r.left())
            seg = QRectF(x0, r.top() - 1, max(6, x1 - x0), r.height() + 2)
            g = QLinearGradient(seg.topLeft(), seg.topRight()); g.setColorAt(0, QColor("#1A2A66")); g.setColorAt(1, QColor("#C99A2E"))
            p.setBrush(g); p.drawRoundedRect(seg, 5, 5)


def rtl_form_layout(w):
    from PySide6.QtWidgets import QFormLayout
    f = QFormLayout(w); f.setContentsMargins(0, 0, 0, 0); f.setLabelAlignment(Qt.AlignLeading | Qt.AlignVCenter); return f


def _mins(a, b):
    from .. import attendance as A
    return (A._m(b) - A._m(a)) % 1440 or 1440


def _hm(mins):
    return ("%d %s" % (mins // 60, _T("ساعات"))) if mins % 60 == 0 else "%d:%02d %s" % (mins // 60, mins % 60, _T("ساعة"))


def _work_quick(dlg, hours):
    on = [d for d in DAY_ORDER if dlg._days[d][0].isChecked()] or list(DAY_ORDER)
    first = dlg._days[on[0]]
    from PySide6.QtCore import QTime
    for d in DAY_ORDER:
        bulb, a, b, _ = dlg._days[d]
        if not bulb.isChecked():
            continue
        if hours is None:
            a.setTime(first[1].time()); b.setTime(first[2].time())
        else:
            st = a.time(); b.setTime(QTime(st.hour(), st.minute()).addSecs(int(hours * 3600)))
    _work_refresh(dlg)


def work_plan(dlg):
    """{يوم: (من، إلى)} للأيام المضوّية بالدوام الخاص."""
    return {d: (a.time().toString("HH:mm"), b.time().toString("HH:mm")) for d, (bulb, a, b, _) in dlg._days.items() if bulb.isChecked()}


def _work_refresh(dlg):
    if not hasattr(dlg, "work_sum") or not hasattr(dlg, "_days"):
        return
    from .. import attendance as A
    custom = dlg._m_custom.isChecked()
    dlg._custom_box.setVisible(custom); dlg._shift_box.setVisible(not custom)
    names = A.DAYS_AR
    if custom:
        tot = 0
        for d, (bulb, a, b, hrs) in dlg._days.items():
            on = bulb.isChecked(); fr_, ic, fl, tl, bar, rest = dlg._rows[d]
            for w_ in (a, b, fl, tl):
                w_.setVisible(on)
            rest.setVisible(not on); ic.setText("💡" if on else "💤")
            fr_.setStyleSheet("QFrame#dayrow{border-radius:14px;border:1.5px solid %s;background:%s}QFrame#dayrow QLabel{background:transparent}"
                              % (("#E9C46A", "qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #FFFBEB,stop:1 #FFFFFF)") if on else ("#E2E8F0", "#F8FAFC")))
            if on:
                m = _mins(a.time().toString("HH:mm"), b.time().toString("HH:mm")); tot += m
                bar.set_span(A._m(a.time().toString("HH:mm")), m)
                hrs.setText(_hm(m)); hrs.setStyleSheet("background:#ECFDF5;color:#166534;border-radius:9px;padding:3px 8px;font-weight:900")
            else:
                bar.set_span(None, 0)
                hrs.setText("—"); hrs.setStyleSheet("color:#CBD5E1;font-weight:800")
        on = [d for d in DAY_ORDER if dlg._days[d][0].isChecked()]
        off = [_T(names[d]) for d in DAY_ORDER if d not in on]
        dlg.work_sum.setText("⏱  %s %s · %d %s%s" % (_hm(tot), _T("بالأسبوع"), len(on), _T("أيام دوام"),
                                                     (" · " + _T("راحة:") + " " + "، ".join(off)) if off else ""))
    else:
        for d in range(7):
            c = dlg.rest[d]; c.setText(("💡 " if c.isChecked() else "💤 ") + _T(names[d]))
        sid = dlg.shift.currentData()
        sh = next((x for x in _shifts(dlg) if x["id"] == sid), None) or next((x for x in _shifts(dlg) if x.get("active", 1)), None)
        on = [d for d in DAY_ORDER if dlg.rest[d].isChecked()]
        if dlg.pat.currentData():
            dlg.work_sum.setText("🔄  " + _T("على نظام تناوب «%s» — الأيام والأوقات حسب دورة التناوب.") % dlg.pat.currentText())
        elif sh:
            m = _mins(sh["start_t"], sh["end_t"])
            dlg.work_sum.setText("📋  %s «%s»: %s %s %s %s  ·  %s  ·  %d %s  ·  %s %s" % (
                _T("على وردية"), sh["name"], _T("من"), sh["start_t"], _T("لـ"), sh["end_t"], _hm(m), len(on), _T("أيام دوام"), _hm(m * len(on)), _T("بالأسبوع")))
        else:
            dlg.work_sum.setText(_T("ما في ورديات معرّفة — الدوام الافتراضي 08:00–16:00."))


# ---------------------------------------------------------------- وظيفية إضافية
def tab_job(dlg, e, pg):
    R = dlg.rx
    s1 = section("الوظيفة", "chart")
    cc = R.line("cost_center")
    try:                                                   # 100.41.0: مراكز التكلفة المعرّفة بـ«النظام المالي» كاقتراحات
        from PySide6.QtWidgets import QCompleter
        from .. import finrules
        lst = finrules.cost_centers(dlg.repo) if getattr(dlg, "repo", None) is not None else []
        if lst:
            comp = QCompleter(lst, cc); comp.setCaseSensitivity(Qt.CaseInsensitive); comp.setFilterMode(Qt.MatchContains); cc.setCompleter(comp)
            cc.setPlaceholderText(" · ".join(lst[:3]))
    except Exception:
        pass
    for lbl, w in (("الدرجة / المستوى", R.line("grade")), ("المدير المباشر", R.line("manager_name")), ("مركز التكلفة", cc), ("التصنيف الوظيفي", dlg.jcat)):
        s1.form.addRow(_T(lbl), w)
    s1.form.addRow(_T("نوع التعيين"), wide(Seg(dlg.apptype, "blue")))
    s2 = section("التواريخ المهمة", "cal")
    for lbl, w in (("تاريخ التثبيت", R.date("confirm_date")), ("نهاية فترة التجربة", dlg.probation_end), ("موعد التقييم القادم", R.date("next_review")),
                   ("نهاية العقد", dlg.contract_end), ("تاريخ آخر ترقية", dlg.lastprom)):
        s2.form.addRow(_T(lbl), w)
    s3 = section("الهوية والتصاريح", "key")
    for lbl, w in (("رقم تصريح العمل", R.line("permit_no")), ("انتهاء التصريح", R.date("permit_exp")), ("انتهاء الفحص الطبي", R.date("medical_exp")), ("انتهاء الإقامة", dlg.iqama_exp), ("انتهاء جواز السفر", dlg.passport_exp),
                   ("رخصة القيادة / رخص أخرى", R.line("license_info")), ("رقم التأمين / الضمان", dlg.ins_no)):
        s3.form.addRow(_T(lbl), w)
    s4 = section("المهارات واللغات", "emp")
    s4.form.addRow(_T("المهارات"), wide(R.line("skills", "افصل بفاصلة: محاسبة، Excel"))); s4.form.addRow(_T("اللغات"), wide(R.line("languages", "العربية، English")))
    s5 = section("سجل الوظيفة (سطر لكل حدث)", "db")
    s5.box.addWidget(R.text("career_log", 96)); s5.box.addWidget(_hint("مثال: 2025 — ترقية إلى محاسب أول"))
    s6 = section("العهد والتجهيزات", "wallet")
    s6.form.addRow(_T("العهد"), wide(R.line("custody_note", "لابتوب، هاتف، بطاقة دخول")))
    pg.add(s1, 0); pg.add(s2, 0); pg.add(s3, 0); pg.add(s4, 1); pg.add(s5, 1); pg.add(s6, 1)


# ---------------------------------------------------------------- الراتب
def _toggle_row(dlg, keys, store, suffix, dec_max, tints):
    rows = {}
    for key, label in keys:
        cb = Toggle(_T(label), tints.get(key, "#2563EB"), flat=True); sp = QDoubleSpinBox(); sp.setRange(0, dec_max); sp.setDecimals(2)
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


class SumCard(QFrame):
    """بطاقة خضراء: ملخص الراتب الشهري المتوقع."""
    def __init__(self):
        super().__init__(); self.setObjectName("sumcard")
        self.setStyleSheet("QFrame#sumcard{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #065F46,stop:1 #059669);border:none;border-radius:16px}"
                           "QFrame#sumcard QLabel{background:transparent;color:#FFFFFF;font-weight:700}")
        v = QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(6)
        t = QLabel(_T("ملخص الراتب الشهري المتوقع")); t.setStyleSheet("font-size:15px;font-weight:800"); v.addWidget(t)
        self.vals = {}
        for k, lbl in (("base", "الأساسي"), ("cola", "بدل غلاء المعيشة"), ("allow", "البدلات الأخرى"), ("ded", "الاستقطاعات")):
            h = QHBoxLayout(); a = QLabel(_T(lbl)); b = QLabel(); b.setLayoutDirection(Qt.LeftToRight); b.setAlignment(Qt.AlignLeft | Qt.AlignVCenter); h.addWidget(a); h.addStretch(); h.addWidget(b); v.addLayout(h); self.vals[k] = b
        h = QHBoxLayout(); a = QLabel(_T("الصافي التقديري")); a.setStyleSheet("font-size:16px;font-weight:800"); b = QLabel(); b.setLayoutDirection(Qt.LeftToRight); b.setStyleSheet("font-size:24px;font-weight:800")
        h.addWidget(a); h.addStretch(); h.addWidget(b); v.addLayout(h); self.vals["net"] = b
        self.note = QLabel(); self.note.setWordWrap(True); self.note.setStyleSheet("font-size:11px;color:#D1FAE5;font-weight:600"); v.addWidget(self.note)


def tab_salary(dlg, e, pg):
    R = dlg.rx
    s0 = section("نوع الراتب والأساسي", "money")
    s0.form.addRow(_T("نوع الراتب"), wide(Seg(dlg.stype, "blue")))
    for lbl, w in (("أجر الساعة", dlg.rate), ("الراتب الأساسي الشهري", dlg.base), ("أيام العمل بالشهر", R.int("month_days", 26, 1, 31)),
                   ("سعر ساعة الإضافي (0 = الأجر × معامل الوردية)", dlg.otr)):
        s0.form.addRow(_T(lbl), w)
    al = _json(e.get("allow_json"))
    if not al and float(e.get("allowances") or 0) > 0:
        al = {"other": float(e.get("allowances"))}
    dlg._allow_rows = _toggle_row(dlg, ALLOW_ROWS, al, "", 10 ** 7, ALLOW_TINT)
    # ---- بدل غلاء المعيشة (تصميم 10.11.0): بطاقة مستقلة بإطار ذهبي، يظهر سطراً مستقلاً بالقسيمة والكشوف
    sc = section("بدل غلاء المعيشة", "chart", "يظهر سطراً مستقلاً في القسيمة والكشوف بجانب الراتب الأساسي")
    sc.setObjectName("colacard"); sc.setStyleSheet("QFrame#colacard{background:#FFFDF5;border:2px solid #FBBF24;border-radius:18px}")
    cola_on = Toggle(_T("مفعّل"), "#F59E0B"); cola_amt = QDoubleSpinBox(); cola_amt.setRange(0, 10 ** 7); cola_amt.setDecimals(2); cola_amt.setMinimumHeight(38)
    cola_on.setChecked("cola" in al); cola_amt.setValue(float(al.get("cola") or 0)); cola_amt.setEnabled(cola_on.isChecked()); cola_on.toggled.connect(cola_amt.setEnabled)
    cola_amt.setStyleSheet("QDoubleSpinBox{background:#FFFBEB;border:1px solid #FCD34D;border-radius:10px;font-weight:900;font-size:14px}")
    dlg._allow_rows["cola"] = (cola_on, cola_amt)
    dlg._cola_abs = QCheckBox(_T("يُخصم منه بنسبة أيام الغياب")); dlg._cola_abs.setChecked(bool(al.get("_cola_abs")))
    sc.form.addRow(cola_on, cola_amt); sc.form.addRow(_T("المبلغ الشهري (₪)"), wide(QLabel(_T("يدخل ضمن البدلات ويظهر منفصلاً بالقسيمة"))))
    sc.form.addRow(dlg._cola_abs)
    ap = QFrame(); ap.setObjectName("colaap"); ap.setStyleSheet("QFrame#colaap{background:#FFFBEB;border:1px dashed #FCD34D;border-radius:12px}")
    ah = QHBoxLayout(ap); ah.setContentsMargins(10, 6, 10, 6); al_ = QLabel(_T("تطبيق نفس البدل على آخرين:")); al_.setStyleSheet("color:#B45309;font-weight:800"); ah.addWidget(al_); ah.addStretch()
    for txt, scope in (("كل الموظفين", "all"), ("نفس القسم", "dept")):
        b = QPushButton(_T(txt)); b.clicked.connect(lambda _=False, k=scope: _apply_cola(dlg, k)); ah.addWidget(b)
    sc.box.addWidget(ap)
    s2 = section("البدلات الثابتة", "wallet", "فعّل ما تحتاجه فقط")
    for k, label in ALLOW_ROWS:
        cb, sp = dlg._allow_rows[k]; s2.form.addRow(cb, sp)
    dlg._cola_card = sc
    dlg.allow.setReadOnly(True); dlg.allow.setButtonSymbols(QAbstractSpinBox.NoButtons); dlg.allow.hide()
    dlg.lbl_allow = ro(); s2.form.addRow(_T("إجمالي البدلات (يدخل بكشف الراتب)"), wide(dlg.lbl_allow))
    de = _json(e.get("deduct_json"))
    dlg._deduct_rows = _toggle_row(dlg, DEDUCT_ROWS, de, "%", 100, DEDUCT_TINT)
    s3 = section("الاستقطاعات", "shield", "تُحسب بالملخص التقديري")
    for k, label in DEDUCT_ROWS:
        cb, sp = dlg._deduct_rows[k]; s3.form.addRow(cb, sp)
    s4 = section("العمل الإضافي", "shift")
    fd = _fin_defaults(getattr(dlg, "repo", None))      # 100.41.0: افتراضات الموظف الجديد من «النظام المالي»
    for lbl, w in (("معامل أيام العمل العادية ×", R.float("ot_weekday", fd["otw"], 1, 10)), ("معامل العطل والجمعة ×", R.float("ot_holiday", fd["oth"], 1, 10)),
                   ("سقف الإضافي بالشهر (ساعة، 0 = بلا سقف)", R.int("ot_cap", 0, 0, 500)), ("حد أدنى للاحتساب (دقيقة)", R.int("ot_min", 0, 0, 240))):
        s4.form.addRow(_T(lbl), w)
    s5 = section("المكافآت والعمولات", "chart")
    for lbl, w in (("مكافأة سنوية", R.line("annual_bonus", "مثال: راتب كامل")), ("عمولة مبيعات %", R.float("commission_pct", 0, 0, 100)),
                   ("مكافأة حضور كامل (شهرياً)", R.float("attend_bonus", 0))):
        s5.form.addRow(_T(lbl), w)
    s1 = section("الدفع", "money")
    for lbl, w in (("طريقة الدفع", R.combo("pay_method", _pay_methods(fd, R.val("pay_method", "")), fd["methods"][0])),
                   ("دورة الدفع", R.combo("pay_cycle", (("شهري", "monthly"), ("نصف شهري", "semi"), ("أسبوعي", "weekly")), fd["cycle"])),
                   ("يوم الصرف من الشهر", R.int("pay_day", fd["day"], 1, 31)), ("تاريخ سريان الراتب", R.date("salary_from"))):
        s1.form.addRow(_T(lbl), w)
    dlg.sum = SumCard()
    for cb, sp in list(dlg._allow_rows.values()) + list(dlg._deduct_rows.values()):
        sp.valueChanged.connect(lambda *_: refresh_salary(dlg)); cb.toggled.connect(lambda *_: refresh_salary(dlg))
    for w in (dlg.base, dlg.rate):
        w.valueChanged.connect(lambda *_: refresh_salary(dlg))
    dlg.stype.currentIndexChanged.connect(lambda *_: refresh_salary(dlg))
    for k in ("daily_hours", "month_days"):
        if k in R.w:
            R.w[k].valueChanged.connect(lambda *_: refresh_salary(dlg))
    pg.add(s0, 0); pg.add(sc, 0); pg.add(s2, 0); pg.add(s3, 0); pg.add(s4, 1); pg.add(s5, 1); pg.add(s1, 1); pg.add(dlg.sum, 1)


def _apply_cola(dlg, scope):
    """ينسخ مبلغ بدل الغلاء الحالي لكل الموظفين أو لموظفي نفس القسم (يُحدَّث allow_json والبدلات لكل منهم)."""
    from .pages import ask, say
    cb, sp = dlg._allow_rows["cola"]
    amt = sp.value() if cb.isChecked() else 0.0
    repo = dlg.repo; dept = dlg.dept.currentData() if hasattr(dlg, "dept") else None
    emps = [e for e in repo.employees() if scope == "all" or e.get("dept_id") == dept]
    if not emps:
        return say(dlg, "لا يوجد موظفون في هذا النطاق.", True)
    if not ask(dlg, "تطبيق بدل غلاء معيشة %.2f على %d موظف؟" % (amt, len(emps))):
        return
    pairs = []
    for e in emps:
        aj = _json(e.get("allow_json"))
        if amt > 0:
            aj["cola"] = amt
        else:
            aj.pop("cola", None)
        if dlg._cola_abs.isChecked() and amt > 0:
            aj["_cola_abs"] = 1
        total = sum(float(v or 0) for k, v in aj.items() if not str(k).startswith("_"))
        pairs.append((e, {"allow_json": json.dumps(aj, ensure_ascii=False), "allowances": total}))
    # 100.41.0 (الأداء): تحديث وسجل تعديلات بالدفعة — كان 4 رحلات للقاعدة لكل موظف على خيط الواجهة
    bad = {eid for eid, _err in repo.update_employees([(e["id"], ch) for e, ch in pairs])}
    repo.log_emp_edits([(e, ch) for e, ch in pairs if e["id"] not in bad], getattr(dlg, "username", "") or "", "بدل غلاء معيشة")
    say(dlg, "تم تطبيق البدل على %d موظف." % len(emps))


def refresh_salary(dlg):
    al = sum(sp.value() for cb, sp in dlg._allow_rows.values() if cb.isChecked())
    dlg.allow.setValue(al); dlg.lbl_allow.setText("%.2f" % al)
    if dlg.stype.currentData() == "hourly":
        hrs = dlg.rx.w["daily_hours"].value() if "daily_hours" in dlg.rx.w else 8
        days = dlg.rx.w["month_days"].value() if "month_days" in dlg.rx.w else 26
        base = dlg.rate.value() * hrs * days; note = _T("تقدير: أجر الساعة × ساعات اليوم × أيام الشهر")
    else:
        base, note = dlg.base.value(), ""
    pct = sum(sp.value() for cb, sp in dlg._deduct_rows.values() if cb.isChecked())
    ded = (base + al) * pct / 100.0
    v = dlg.sum.vals
    cola = dlg._allow_rows["cola"][1].value() if "cola" in dlg._allow_rows and dlg._allow_rows["cola"][0].isChecked() else 0.0
    v["cola"].setText("+ %.2f" % cola); v["base"].setText("%.2f" % base); v["allow"].setText("+ %.2f" % (al - cola)); v["ded"].setText("− %.2f  (%.1f%%)" % (ded, pct)); v["net"].setText("%.2f" % (base + al - ded))
    dlg.sum.note.setText(note)


# ---------------------------------------------------------------- البنوك المتعددة
class SplitBar(QWidget):
    """شريط توزيع صافي الراتب على الحسابات."""
    def __init__(self):
        super().__init__(); self.parts = []; self.setFixedHeight(22)

    def set(self, parts):
        self.parts = parts; self.update()

    def paintEvent(self, ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect())
        p.setPen(Qt.NoPen); p.setBrush(QColor(theme.c("#E2E8F0", "bg"))); p.drawRoundedRect(r, 11, 11)
        tot = sum(x[0] for x in self.parts) or 1; x = r.right()
        for pct, col in self.parts:
            w = r.width() * pct / max(tot, 100.0)
            p.setBrush(QColor(col)); p.drawRoundedRect(QRectF(x - w, r.top(), w, r.height()), 11, 11); x -= w


class AccountBox(QFrame):
    """حساب بنكي إضافي بنفس حقول الحساب الرئيسي."""
    KEYS = (("name", "اسم البنك"), ("holder", "اسم صاحب الحساب"), ("account", "رقم الحساب"), ("iban", "IBAN"), ("branch", "الفرع / العنوان"), ("swift", "SWIFT"))

    def __init__(self, data, on_remove, on_change):
        super().__init__(); self.setObjectName("card")
        v = QVBoxLayout(self); v.setContentsMargins(16, 12, 16, 14); v.setSpacing(10)
        h = QHBoxLayout(); ic = QLabel(); ic.setPixmap(theme.lux("wallet", 28).pixmap(28, 28)); h.addWidget(ic)
        t = QLabel(_T("حساب بنكي إضافي")); t.setObjectName("ctitle"); h.addWidget(t); h.addStretch()
        rm = QPushButton(_T("🗑 حذف")); rm.setProperty("ghost", "1"); rm.setCursor(Qt.PointingHandCursor); rm.clicked.connect(lambda: on_remove(self)); h.addWidget(rm); v.addLayout(h)
        f = FormGrid(); v.addLayout(f); self.w = {}
        for k, lbl in self.KEYS:
            w = QLineEdit(str(data.get(k, ""))); self.w[k] = w; f.addRow(_T(lbl), w)
        self.cur = QComboBox(); [self.cur.addItem(a, b) for a, b in CURRENCIES]; self.cur.setCurrentIndex(max(self.cur.findData(data.get("cur", "ILS")), 0)); f.addRow(_T("العملة"), self.cur)
        self.pct = QDoubleSpinBox(); self.pct.setRange(0, 100); self.pct.setSuffix(" %"); self.pct.setValue(float(data.get("pct", 0) or 0)); self.pct.valueChanged.connect(on_change)
        f.addRow(_T("نسبة من صافي الراتب"), self.pct)

    def get(self):
        d = {k: w.text().strip() for k, w in self.w.items()}; d["cur"] = self.cur.currentData(); d["pct"] = self.pct.value(); return d


def tab_bank(dlg, e, pg):
    R = dlg.rx
    try:
        accts = json.loads(e.get("bank_accounts") or "[]")
        accts = accts if isinstance(accts, list) else []
    except ValueError:
        accts = []
    first = accts[0] if accts else {}
    s1 = section("الحساب الرئيسي", "wallet", "تحويل الراتب")
    s1.setStyleSheet("QDialog#empdlg QFrame#card{border:1.5px solid #0EA5E9}")
    holder = QLineEdit(first.get("holder", "")); swift = QLineEdit(first.get("swift", ""))
    cur = QComboBox(); [cur.addItem(a, b) for a, b in CURRENCIES]; cur.setCurrentIndex(max(cur.findData(first.get("cur", "ILS")), 0))
    pct = QDoubleSpinBox(); pct.setRange(0, 100); pct.setSuffix(" %"); pct.setValue(float(first.get("pct", 100) or 0))
    dlg._b1 = (holder, swift, cur, pct)
    for lbl, w in (("اسم البنك", dlg.bank_name), ("اسم صاحب الحساب", holder), ("رقم الحساب", dlg.bank_acc), ("العملة", cur), ("رقم الآيبان (IBAN)", dlg.bank_iban),
                   ("الفرع / عنوان البنك", dlg.bank_addr), ("SWIFT", swift), ("نسبة من صافي الراتب", pct)):
        s1.form.addRow(_T(lbl), w)
    s2 = section("حسابات بنكية أخرى", "wallet")
    dlg._acc_boxes = []; dlg._acc_lay = QVBoxLayout(); dlg._acc_lay.setSpacing(10); s2.box.addLayout(dlg._acc_lay)

    def changed(*_):
        refresh_split(dlg)

    def remove(b):
        dlg._acc_boxes.remove(b); dlg._acc_lay.removeWidget(b); b.deleteLater(); refresh_split(dlg)

    def add(data=None):
        b = AccountBox(data or {}, remove, changed); dlg._acc_boxes.append(b); dlg._acc_lay.addWidget(b); refresh_split(dlg)
    dlg._add_acc = add
    for a in accts[1:]:
        add(a)
    ab = QPushButton("＋ " + _T("إضافة حساب بنكي")); ab.setProperty("ghost", "1"); ab.setCursor(Qt.PointingHandCursor); ab.clicked.connect(lambda: add({"pct": 0})); s2.box.addWidget(ab)
    s3 = section("محفظة إلكترونية", "device")
    prov = R.combo("wallet_provider", (("— بلا —", ""), ("جوال باي", "jawwal"), ("بال باي", "palpay"), ("محفظة أخرى", "other")), "")
    for lbl, w in (("المزوّد", prov), ("رقم المحفظة", R.line("wallet_no"))):
        s3.form.addRow(_T(lbl), w)
    dlg._wpct = QDoubleSpinBox(); dlg._wpct.setRange(0, 100); dlg._wpct.setSuffix(" %"); dlg._wpct.setValue(float(first.get("wallet_pct", 0) or 0))
    s3.form.addRow(_T("نسبة من صافي الراتب"), dlg._wpct)
    s4 = section("توزيع صافي الراتب", "chart")
    dlg.split_bar = SplitBar(); s4.box.addWidget(dlg.split_bar)
    dlg.lbl_split = QLabel(); dlg.lbl_split.setWordWrap(True); dlg.lbl_split.setStyleSheet("font-weight:700"); s4.box.addWidget(dlg.lbl_split)
    for w in (pct, dlg._wpct):
        w.valueChanged.connect(changed)
    refresh_split(dlg)
    pg.add(s1, 0); pg.add(s2, 0); pg.add(s4, 1); pg.add(s3, 1)


def _split_total(dlg):
    return dlg._b1[3].value() + sum(b.pct.value() for b in dlg._acc_boxes) + dlg._wpct.value()


def refresh_split(dlg):
    if not hasattr(dlg, "lbl_split"):
        return
    tot = _split_total(dlg); ok = abs(tot - 100) < 0.01
    dlg.lbl_split.setText("%s: %.1f%%  %s" % (_T("مجموع النسب"), tot, "✓" if ok else "— " + _T("يجب أن يساوي 100% عند وجود أكثر من حساب")))
    dlg.lbl_split.setStyleSheet("font-weight:700;color:%s" % ("#16A34A" if ok else "#DC2626"))
    vals = [dlg._b1[3].value()] + [b.pct.value() for b in dlg._acc_boxes] + [dlg._wpct.value()]
    dlg.split_bar.set([(v, SPLIT_COLORS[i % len(SPLIT_COLORS)]) for i, v in enumerate(vals) if v > 0])


def bank_data(dlg):
    """(قائمة الحسابات JSON، محفظة) — الحساب الرئيسي أول عنصر ويعكس حقول البنك الأصلية."""
    holder, swift, cur, pct = dlg._b1
    main = {"name": dlg.bank_name.text().strip(), "holder": holder.text().strip(), "account": dlg.bank_acc.text().strip(), "iban": dlg.bank_iban.text().strip(),
            "branch": dlg.bank_addr.text().strip(), "swift": swift.text().strip(), "cur": cur.currentData(), "pct": pct.value(), "wallet_pct": dlg._wpct.value()}
    return json.dumps([main] + [b.get() for b in dlg._acc_boxes], ensure_ascii=False)


# ---------------------------------------------------------------- البصمة وطرق التحقق
METH_TINT = {"finger": "#7C3AED", "palm": "#7C3AED", "card": "#2563EB", "face": "#64748B", "password": "#D97706"}


def _busy(dlg, on):
    for b in (dlg._en_btn, dlg._face_btn, dlg._pw_btn, dlg._pw_clr):
        b.setEnabled(not on)


def _password_now(dlg, e, clear):
    """يعيّن كلمة مرور الموظف على جهاز البصمة (أرقام فقط)، أو يزيلها."""
    from .. import zkdevice
    from . import pages as P
    dev, emp = dlg._en_dev.currentData(), dlg.repo.employee(e["id"])
    pw = "" if clear else dlg._pw.text().strip()
    if not dev or not emp:
        return
    if not clear and not pw:
        dlg._en_lbl.setText("⚠️ " + _T("اكتب كلمة المرور (أرقام) أولاً.")); return
    _busy(dlg, True); dlg._en_lbl.setText("⏳ " + _T("جارٍ الإرسال إلى الجهاز..."))

    def done(res, err):
        _busy(dlg, False)
        if err or not (res or {}).get("ok"):
            dlg._en_lbl.setText("❌ " + str(err or (res or {}).get("msg") or _T("فشل"))); return
        dlg._pw.clear()
        dlg._en_lbl.setText("✅ " + (_T("أُزيلت كلمة المرور من الجهاز.") if clear else
                                     _T("تم تعيين كلمة المرور على الجهاز. الموظف بيكتب رقمه على الجهاز وبيضغط OK، والجهاز بيطلب منه كلمة المرور.")))
        try:
            dlg.repo.audit("برنامج", "%s كلمة مرور الجهاز للموظف %s على %s" % ("إزالة" if clear else "تعيين", emp["code"], dev["name"]))
        except Exception:
            pass
    P.run_bg(dlg, lambda: zkdevice.set_device_password(dlg.repo, dev, emp, pw), done)


def _enroll_now(dlg, e, face=False, replace=False):
    """يضع الجهاز بوضع تسجيل الإصبع المختار؛ الموظف يضع إصبعه على الجهاز (عادة 3 مرات) ثم تُعلَّم البصمة بالملف."""
    from .. import zkdevice
    from . import pages as P
    dev, fing = dlg._en_dev.currentData(), (zkdevice.FACE_ID if face else dlg._en_fing.currentData())
    emp = dlg.repo.employee(e["id"])
    if not dev or not emp:
        return
    _busy(dlg, True)
    dlg._en_lbl.setText("⏳ " + (_T("الجهاز الآن بوضع تسجيل الوجه. اطلب من الموظف النظر إلى الجهاز حسب توجيهه...") if face else
                                  _T("الجهاز الآن بوضع التسجيل. اطلب من الموظف وضع إصبعه على الجهاز عدة مرات حسب توجيه الجهاز...")))

    def done(res, err):
        _busy(dlg, False)
        r = res or {}
        if not err and r.get("exists"):               # 100.39.1: الإصبع مسجّل أصلاً — منسأل قبل ما نمسح القديم
            if P.ask(dlg, _T("هاد الإصبع مسجّل أصلاً للموظف على الجهاز. بدك تمسح بصمته القديمة وتسجّلها من جديد؟")):
                return _enroll_now(dlg, e, face, True)
            dlg._en_lbl.setText("ℹ️ " + _T("انلغى — البصمة القديمة بقيت زي ما هي.")); return
        if not err and r.get("unknown"):
            dlg._en_lbl.setText("⚠️ " + str(r.get("msg"))); return
        if err or not r.get("ok"):
            dlg._en_lbl.setText("❌ " + str(err or r.get("msg") or _T("فشل التسجيل")))
            return
        dlg._en_lbl.setText("✅ " + _T("تم تسجيل البصمة على الجهاز، وهي جاهزة للدخول والخروج."))
        if not face and dlg._fing and 0 <= fing < len(dlg._fing):
            dlg._fing[fing].setChecked(True)
        try:
            dlg.repo.audit("برنامج", ("تسجيل بصمة وجه للموظف %s على الجهاز %s" % (emp["code"], dev["name"])) if face else ("تسجيل بصمة (إصبع %d) للموظف %s على الجهاز %s" % (fing, emp["code"], dev["name"])))
        except Exception:
            pass
    P.run_bg(dlg, lambda: zkdevice.enroll_employee(dlg.repo, dev, emp, fing, replace=replace), done)


def tab_finger(dlg, e, pg):
    R = dlg.rx; repo = dlg.repo
    s1 = section("طرق التحقق المسموحة", "lock")
    for k, cb in dlg.meth.items():
        cb.tint = METH_TINT.get(k, "#2563EB"); s1.form.addRow("", cb)
    s1.box.addWidget(_hint("تُحسب أيضاً من بصمات الموظف المسجَّلة: كل بصمة تحمل طريقة تحققها (إصبع، كف، بطاقة، وجه، كلمة سر)."))
    if e.get("code") is not None and e.get("id"):
        st = repo.employee_method_stats(e["code"])
        if st:
            top = next(iter(st))
            lab = QLabel("<b>%s: %s</b><br>%s" % (_T("الأكثر استعمالاً"), _T(top), " · ".join("%s %d" % (_T(k), v) for k, v in st.items())))
        else:
            lab = QLabel(_T("لا توجد بصمات مسجَّلة لهذا الموظف بعد."))
        lab.setWordWrap(True); s1.box.addWidget(lab)
    s2 = section("الأصابع المسجَّلة على الجهاز", "finger", "للتوثيق")
    have = set(str(e.get("fp_fingers") or "").split(",")); dlg._fing = []
    for hand, base in (("اليد اليمنى", 0), ("اليد اليسرى", 5)):
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        for i, nm in enumerate(FINGERS):
            b = QPushButton(_T(nm)); b.setCheckable(True); b.setChecked(str(base + i) in have); b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet("QPushButton{border:1.5px solid #CBD5E1;border-radius:11px;padding:8px 6px;font-weight:700;background:#fff;color:#475569}"
                            "QPushButton:checked{background:#7C3AED;color:#fff;border-color:#7C3AED}")
            dlg._fing.append(b); row.addWidget(b, 1)
        w = QWidget(); w.setLayout(row); s2.form.addRow(_T(hand), wide(w))
    s2.box.addWidget(_hint("العلامات للمتابعة. ولتسجيل بصمة فعلية من البرنامج استعمل القسم التالي."))
    s_en = section("تسجيل بصمة جديدة من البرنامج", "finger")
    devs = [d for d in repo.devices() if (d.get("brand") or "zkteco").lower() != "hikvision"]
    dlg._en_dev = QComboBox(); [dlg._en_dev.addItem(d["name"], d) for d in devs]
    dlg._en_fing = QComboBox()
    for hand, base in (("اليمنى", 0), ("اليسرى", 5)):
        for i, nm in enumerate(FINGERS):
            dlg._en_fing.addItem("%s — %s" % (_T(nm), _T(hand)), base + i)
    from PySide6.QtWidgets import QSpinBox as _SB
    sp = _SB(); sp.setRange(0, 65535); sp.setValue(dlg.uid.value()); sp.setToolTip(_T("رقم المستخدم على جهاز البصمة (0 = نفس رقم الموظف)"))
    sp.valueChanged.connect(dlg.uid.setValue); dlg.uid.valueChanged.connect(sp.setValue)
    s_en.form.addRow(_T("رقم البصمة على الجهاز"), sp)
    dlg._en_btn = QPushButton("👆 " + _T("تسجيل البصمة الآن")); dlg._en_btn.setCursor(Qt.PointingHandCursor)
    dlg._face_btn = QPushButton("🙂 " + _T("تسجيل بصمة الوجه")); dlg._face_btn.setCursor(Qt.PointingHandCursor)
    dlg._pw = QLineEdit(); dlg._pw.setEchoMode(QLineEdit.Password); dlg._pw.setMaxLength(8); dlg._pw.setPlaceholderText(_T("أرقام فقط، حتى 8 خانات")); dlg._pw.setLayoutDirection(Qt.LeftToRight)
    from PySide6.QtCore import QRegularExpression as _RE
    from PySide6.QtGui import QRegularExpressionValidator as _RV
    dlg._pw.setValidator(_RV(_RE(r"^\d{0,8}$")))
    dlg._pw_btn = QPushButton("🔑 " + _T("تعيين كلمة المرور على الجهاز")); dlg._pw_clr = QPushButton(_T("إزالة كلمة المرور"))
    for _b in (dlg._pw_btn, dlg._pw_clr):
        _b.setCursor(Qt.PointingHandCursor)
    dlg._en_lbl = QLabel(""); dlg._en_lbl.setWordWrap(True)
    s_en.form.addRow(_T("الجهاز"), dlg._en_dev); s_en.form.addRow(_T("الإصبع"), dlg._en_fing); s_en.form.addRow("", dlg._en_btn); s_en.form.addRow("", dlg._face_btn)
    s_en.form.addRow(_T("كلمة مرور الجهاز"), dlg._pw); s_en.form.addRow("", dlg._pw_btn); s_en.form.addRow("", dlg._pw_clr); s_en.box.addWidget(dlg._en_lbl)
    _acts = (dlg._en_btn, dlg._face_btn, dlg._pw_btn, dlg._pw_clr)
    if not e.get("id"):
        [b.setEnabled(False) for b in _acts]; dlg._en_lbl.setText(_T("احفظ الموظف أولاً ثم سجّل بصمته."))
    elif not devs:
        [b.setEnabled(False) for b in _acts]; dlg._en_lbl.setText(_T("لا يوجد جهاز بصمة مضاف."))
    elif not getattr(dlg, "can_enroll", True):
        [b.setEnabled(False) for b in _acts]; dlg._en_lbl.setText(_T("ليس لديك صلاحية عمليات الأجهزة."))
    else:
        dlg._en_btn.clicked.connect(lambda: _enroll_now(dlg, e))
        dlg._face_btn.clicked.connect(lambda: _enroll_now(dlg, e, face=True))
        dlg._pw_btn.clicked.connect(lambda: _password_now(dlg, e, False))
        dlg._pw_clr.clicked.connect(lambda: _password_now(dlg, e, True))
    s3 = section("الصلاحية على الجهاز", "shield")
    s3.form.addRow(_T("نوع المستخدم"), wide(R.combo("device_priv", (("مستخدم عادي", "0"), ("مدير الجهاز", "14")), "0")))
    s4 = section("اللون والتمييز", "chart")
    dlg._fpcol = str(e.get("fp_color") or FP_COLORS[0]); row = QHBoxLayout(); dlg._sw = []
    for c in FP_COLORS:
        b = QPushButton(); b.setFixedSize(30, 30); b.setCheckable(True); b.setChecked(c == dlg._fpcol); b.setCursor(Qt.PointingHandCursor)
        b.setStyleSheet("QPushButton{background:%s;border-radius:15px;border:2px solid #fff}QPushButton:checked{border:3px solid #1E293B}" % c)
        b.clicked.connect(lambda _=False, c=c: _pick_color(dlg, c)); dlg._sw.append((c, b)); row.addWidget(b)
    row.addStretch(); w = QWidget(); w.setLayout(row); s4.form.addRow(_T("لون الموظف بالجداول (حسب الجهاز أو يدوي)"), wide(w))
    s4.form.addRow("", wide(R.check("fp_auto", "لوّن تلقائياً حسب جهاز البصمة الرئيسي", 1)))
    left, right = [s1, s3, s4], [s_en, s2]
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
        right += [s5]; left += [s6]
    for c in right:
        pg.add(c, 0)
    for c in left:
        pg.add(c, 1)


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
    if hasattr(dlg, "_days"):                        # 100.32.0: نظام الدوام
        from .. import attendance as A
        if dlg._m_custom.isChecked():
            plan = work_plan(dlg)
            d["day_hours"] = A.plan_str(plan); d["work_start"] = d["work_end"] = ""
            d["rest_days"] = ",".join(str(x) for x in range(7) if x not in plan)
        else:
            d["day_hours"] = ""; d["work_start"] = d["work_end"] = ""
            if dlg.pat.currentData() and any(getattr(dlg, "_legacy_hours", ("", ""))):
                d["work_start"], d["work_end"] = dlg._legacy_hours     # 100.32.1: موظف تناوب بوقت خاص قديم: ما ينمسح وقته
            off = ",".join(str(x) for x in range(7) if not dlg.rest[x].isChecked())
            sid = dlg.shift.currentData()
            sh = next((x for x in _shifts(dlg) if x["id"] == sid), None) or next((x for x in _shifts(dlg) if x.get("active", 1)), None)
            same = set(off.split(",")) - {""} == set(str((sh or {}).get("weekend") or "4,5").split(",")) - {""}
            d["rest_days"] = "" if same else off            # نفس عطلة الوردية = يتبع الوردية لو تغيّرت لاحقاً
    d["device_priv"] = int(d.get("device_priv") or 0)
    d["fp_fingers"] = ",".join(str(i) for i, b in enumerate(dlg._fing) if b.isChecked())
    d["fp_color"] = dlg._fpcol
    if dlg.can_salary:
        aj = {k: sp.value() for k, (cb, sp) in dlg._allow_rows.items() if cb.isChecked()}
        if "cola" in aj and getattr(dlg, "_cola_abs", None) is not None and dlg._cola_abs.isChecked():
            aj["_cola_abs"] = 1
        d["allow_json"] = json.dumps(aj, ensure_ascii=False)
        d["deduct_json"] = json.dumps({k: sp.value() for k, (cb, sp) in dlg._deduct_rows.items() if cb.isChecked()}, ensure_ascii=False)
        d["bank_accounts"] = bank_data(dlg); d["bank_split"] = "pct"
    else:
        for k in SALARY_KEYS:
            d.pop(k, None)
    return d
