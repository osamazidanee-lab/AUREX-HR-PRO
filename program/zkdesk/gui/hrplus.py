"""إضافات الإصدار 10.1: صورة بدل PDF (عرض/حفظ)، تقرير الموظف الكامل بمدى تواريخ، عقود العمل، أدوات الدوام."""
import html as _html
from datetime import date, timedelta
from PySide6.QtCore import QDate, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QTextDocument
from PySide6.QtWidgets import (QAbstractItemView, QDialogButtonBox, QComboBox, QDateEdit, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMenu, QPlainTextEdit, QPushButton, QScrollArea, QDoubleSpinBox, QVBoxLayout, QWidget)
from .. import attendance as A, attreport, hrx
from ..i18n import T
from . import pages, pdf, theme

IMG_W = 1200


# ------------------------------------------------------------------ صورة بدل PDF
def render_image(html, width=IMG_W, scale=2.0):
    doc = QTextDocument(); doc.setHtml(html); doc.setTextWidth(width)
    h = min(int(doc.size().height()) + 24, 12000)
    img = QImage(int((width + 24) * scale), int(h * scale), QImage.Format_RGB32); img.fill(QColor("white"))
    p = QPainter(img); p.scale(scale, scale); p.translate(12, 12); doc.drawContents(p); p.end()
    return img


class ImageView(QDialog):
    """معاينة الصورة قبل الحفظ."""
    def __init__(self, parent, title, img, name):
        super().__init__(parent); self.img, self.name = img, name
        self.setWindowTitle(T("صورة — ") + T(title)); pages.fit_window(self, 900, 700, margin=40, min_w=0, min_h=0)
        v = QVBoxLayout(self); sc = QScrollArea(); sc.setWidgetResizable(True); lab = QLabel(); lab.setAlignment(Qt.AlignCenter)
        pm = QPixmap.fromImage(img).scaledToWidth(1100, Qt.SmoothTransformation); lab.setPixmap(pm); sc.setWidget(lab); v.addWidget(sc, 1)
        r = QHBoxLayout(); r.addWidget(pages.btn("حفظ الصورة", self.save)); r.addStretch(); r.addWidget(pages.btn("إغلاق", self.accept)); v.addLayout(r)

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, T("حفظ الصورة"), self.name + ".png", "PNG (*.png);;JPEG (*.jpg)")
        if path and self.img.save(path):
            pages.say(self, "تم الحفظ:\n" + path)


def image_out(parent, title, headers, rows, name, mode):
    """mode: 'view' عرض، 'save' حفظ مباشر."""
    img = render_image(pages._table_html(title, headers, rows))
    if mode == "view":
        ImageView(parent, title, img, name).exec(); return True
    path, _ = QFileDialog.getSaveFileName(parent, T("حفظ صورة"), name + ".png", "PNG (*.png);;JPEG (*.jpg)")
    if not path:
        return None
    if not img.save(path):
        return pages.say(parent, "تعذّر حفظ الصورة", True)
    pages.say(parent, "تم الحفظ:\n" + path); return True


def _find_layout(lay, w):
    for i in range(lay.count()):
        it = lay.itemAt(i)
        if it.widget() is w:
            return lay, i
        if it.layout():
            r = _find_layout(it.layout(), w)
            if r:
                return r
    return None


def add_image_buttons(root):
    """بجانب كل زر PDF يظهر زر «صورة» (عرض/حفظ). يعيد استخدام معالج PDF نفسه بوضع صورة."""
    for b in root.findChildren(QPushButton):
        if b.text() not in ("PDF", T("PDF")) or b.property("img_done") or not root.layout():
            continue
        spot = _find_layout(root.layout(), b)
        if not spot:
            continue
        lay, idx = spot; b.setProperty("img_done", True)
        ib = QPushButton(T("صورة")); ib.setIcon(theme.lux("download", 20)); ib.setIconSize(QSize(20, 20)); ib.setCursor(Qt.PointingHandCursor); ib.setObjectName(b.objectName())
        m = QMenu(ib)
        for label, mode in (("عرض الصورة", "view"), ("حفظ كصورة PNG", "save")):
            m.addAction(T(label), lambda md=mode, bb=b: _trigger(bb, md))
        ib.setMenu(m)
        if hasattr(lay, "insertWidget"):
            lay.insertWidget(idx + 1, ib)
        else:
            lay.addWidget(ib)


def add_select_tools(root):
    """أيقونة «تحديد» (الكل/إلغاء/عكس) قبل زر الطباعة في كل صفحة فيها جدول."""
    from PySide6.QtWidgets import QTableWidget
    tabs = [x for x in root.findChildren(QTableWidget)]
    if not tabs or not root.layout():
        return
    pr = next((b for b in root.findChildren(QPushButton) if b.text() in ("طباعة", T("طباعة")) and not b.property("sel_done")), None)
    spot = _find_layout(root.layout(), pr) if pr else None
    if not spot:
        return
    t = tabs[0]; pr.setProperty("sel_done", True); lay, idx = spot
    sb = QPushButton(T("تحديد")); sb.setIcon(theme.lux("check", 20)); sb.setIconSize(QSize(20, 20)); sb.setCursor(Qt.PointingHandCursor)
    m = QMenu(sb); m.addAction(T("تحديد الكل"), t.selectAll); m.addAction(T("إلغاء التحديد"), t.clearSelection)
    m.addAction(T("عكس التحديد"), lambda: _invert(t))
    sb.setMenu(m); sb.setToolTip(T("حدّد واحداً أو أكثر ثم اطبع أو صدّر المحدد فقط"))
    if hasattr(lay, "insertWidget"):
        lay.insertWidget(idx, sb)
    else:
        lay.addWidget(sb)


def _invert(t):
    cur = {i.row() for i in t.selectedIndexes()}; t.clearSelection()
    t.setSelectionMode(QAbstractItemView.MultiSelection)
    for i in range(t.rowCount()):
        if i not in cur and not t.isRowHidden(i):
            t.selectRow(i)
    t.setSelectionMode(QAbstractItemView.ExtendedSelection)


def _trigger(pdf_btn, mode):
    pages.IMAGE_MODE[0] = mode
    try:
        pdf_btn.click()
    finally:
        if pages.IMAGE_MODE[0]:
            pages.IMAGE_MODE[0] = None
            pages.say(pdf_btn, "هذا التقرير لا يدعم الصورة بعد — استعمل PDF.")


# ------------------------------------------------------------------ الدوام
SHIFT_PRESETS = (("صباحي", "08:00", "16:00"), ("مسائي", "16:00", "00:00"), ("ليلي", "22:00", "06:00"), ("نصف دوام", "08:00", "12:00"))


def shift_info(start, end):
    a, b = A._m(start), A._m(end)
    mins = (b - a) % 1440 or 1440
    return "%d ساعة و%d دقيقة%s" % (mins // 60, mins % 60, " — وردية ليلية (تعبر منتصف الليل)" if b <= a else "")


# ------------------------------------------------------------------ تقرير الموظف الكامل
class EmployeeReportDialog(QDialog):
    """حضور موظف بمدى تواريخ يختاره المستخدم + راتب الشهر + تعديل من نفس الصفحة."""
    def __init__(self, parent, repo, emp, a=None, b=None, lc=None, can=None):
        super().__init__(parent); self.repo, self.emp, self.lc = repo, emp, lc
        self.can = can or (lambda k: True)
        self.setWindowTitle(T("تقرير الموظف")); pages.fit_window(self, 1000, 700, margin=30, min_w=0, min_h=0)
        today = date.today(); a = a or today.replace(day=1); b = b or today
        v = QVBoxLayout(self); v.setSpacing(8)
        self.head = pages.dialog_header(T("تقرير الموظف"), "emp", "#2563EB", "#DBEAFE", "%s (%s)" % (emp["name"], emp["code"])); v.addWidget(self.head)
        top = QHBoxLayout(); self.d1, self.d2 = QDateEdit(QDate(a.year, a.month, a.day)), QDateEdit(QDate(b.year, b.month, b.day))
        for lab, d in (("من", self.d1), ("إلى", self.d2)):
            d.setCalendarPopup(True); d.setDisplayFormat("yyyy-MM-dd"); d.setLayoutDirection(Qt.LeftToRight); d.dateChanged.connect(lambda *_: self._t.start())
            top.addWidget(QLabel(T(lab))); top.addWidget(d)
        for lab, key in (("اليوم", "day"), ("الأسبوع", "week"), ("الشهر", "month"), ("الشهر الماضي", "prev")):
            x = QPushButton(T(lab)); x.setObjectName("seg"); x.clicked.connect(lambda _=False, k=key: self.period(k)); top.addWidget(x)
        top.addStretch(); v.addLayout(top)
        self._t = QTimer(self); self._t.setSingleShot(True); self._t.setInterval(200); self._t.timeout.connect(self.load)
        self.cards = QLabel(); self.cards.setObjectName("hint"); v.addWidget(self.cards)
        self.t = pages.make_table(attreport.DETAIL); self.t.setMinimumHeight(240); v.addWidget(self.t, 1)
        self.pay = QLabel(); self.pay.setWordWrap(True); v.addWidget(self.pay)
        r = QHBoxLayout()
        for text, fn, ic, perm in (("طباعة", self.print_, "print", "export"), ("PDF", self.pdf, "download", "export"), ("Excel", self.xlsx, "list", "export")):
            r.addWidget(pages.icon_btn(text, fn, ic, "", "", perm=perm, primary=True))
        r.addWidget(pages.icon_btn("تعديل بيانات الموظف", self.edit, "emp", "", "", perm="employees.edit"))
        r.addWidget(pages.icon_btn("بصمة يدوية", self.manual, "finger", "", "", perm="punch.manual"))
        r.addStretch(); r.addWidget(pages.btn("إغلاق", self.accept)); v.addLayout(r)
        for x in self.findChildren(QPushButton):
            k = x.property("perm")
            if k and not self.can(k):
                x.setEnabled(False)
        self.data = None; self.load(); from . import exportbar; exportbar.unify(self)

    def period(self, key):
        t = date.today()
        if key == "day":
            a = b = t
        elif key == "week":
            a, b = hrx.week_start(t), t
        elif key == "month":
            a, b = t.replace(day=1), t
        else:
            b = t.replace(day=1) - timedelta(days=1); a = b.replace(day=1)
        for w, d in ((self.d1, a), (self.d2, b)):
            w.blockSignals(True); w.setDate(QDate(d.year, d.month, d.day)); w.blockSignals(False)
        self.load()

    def range(self):
        a, b = self.d1.date().toPython(), self.d2.date().toPython()
        return (b, a) if b < a else (a, b)

    def load(self):
        a, b = self.range()
        if (b - a).days > 366:
            self.cards.setText(T("المدى الأقصى سنة")); return
        res = attreport.build(self.repo, "detail", [self.emp["id"]], a, b); self.data = res
        tot = res["totals"]
        self.cards.setText(T("حضور %g — غياب %g — تأخير %g يوم — ساعات %g — إضافي %g") % (tot["present"], tot["absent"], tot["late_days"], round(tot["hours"], 1), round(tot["ot"], 1)))
        self.t.setColumnCount(len(res["headers"])); self.t.setHorizontalHeaderLabels([T(h) for h in res["headers"]])
        col = {**pages.STATUS_COL, **attreport.MAN_COL}
        pages.fill(self.t, res["rows"], [col.get(k) for k in res["kinds"]])
        if a.year == b.year and a.month == b.month and self.can("payroll"):
            try:
                x = A.month_all(self.repo, "%04d-%02d" % (a.year, a.month), emp_id=self.emp["id"])[0]; p = x["pay"]
                from .. import fieldperms as FP                   # 100.41.0: كل بند حسب درجة حقله (المخفي ما بينكتب)
                lv = FP.for_page(self) if hasattr(self, "repo") else None
                parts = [(T("الأساسي"), p["gross"], ("base_salary",)), (T("خصم الغياب"), p["deduct"], ("deductions",)),
                         (T("إضافي"), p["ot_pay"] + p["ot_manual"], ("ot_pay",)), (T("خصومات أخرى"), p["other_deduct"] + p["loan"] + p["ins"] + p["tax"], ("deductions", "loans"))]
                txt = [("%s %s" % (t, ("%.2f" % v) if all(FP.can_view(lv, f) for f in fs) else FP.MASKED)) for t, v, fs in parts if all(FP.visible(lv, f) for f in fs)]
                if FP.visible(lv, "net_pay"):
                    txt.append("<b>%s %s</b>" % (T("الصافي"), FP.show(lv, "net_pay", "%.2f" % p["net"])))
                self.pay.setText("<b>%s %04d-%02d:</b> %s" % (T("راتب"), a.year, a.month, " — ".join(txt)))
            except Exception:
                self.pay.setText("")
        else:
            self.pay.setText(T("اختر مدى ضمن شهر واحد لعرض الراتب."))

    def _out(self):
        if not self.data or not self.data["rows"]:
            pages.say(self, "لا توجد بيانات.", True); return None
        a, b = self.range()
        return "%s (%s) — حضور من %s إلى %s" % (self.emp["name"], self.emp["code"], a, b), self.data["headers"], self.data["rows"]

    def print_(self):
        if not self._out():
            return
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        doc = QTextDocument(); doc.setHtml(sheet_html(self.repo, self.emp, *self.range())); pr = QPrinter(QPrinter.HighResolution); pages.pick_printer(pr)
        if QPrintDialog(pr, self).exec() == QPrintDialog.Accepted:
            pdf.print_doc(doc, pr)

    def pdf(self):
        if not self._out():
            return
        path, _ = QFileDialog.getSaveFileName(self, T("كشف الدوام"), "attendance_%s.pdf" % self.emp["code"], "PDF (*.pdf)")
        if path:
            from . import pdf
            pdf.write(path, sheet_html(self.repo, self.emp, *self.range())); pages.say(self, "تم الحفظ:\n" + path)

    def xlsx(self):
        o = self._out(); o and pages.export_xlsx(self, *o, "employee_%s" % self.emp["code"])

    def edit(self):
        e = self.repo.employee(self.emp["id"]) if hasattr(self.repo, "employee") else self.emp
        if pages.EmployeeDialog(self.repo, e, self.can("employees.salary"), self.can("employees.sensitive"), self.can("employees.hours"), self.can("devices.ops")).exec() == QDialog.Accepted:
            self.emp = _active_emp(self.repo, self.emp["id"]) or self.emp; self.load()

    def manual(self):
        if pages.ManualPunchDialog(self.repo).exec() == QDialog.Accepted:
            self.load()


KIND_PILL = {"present": "present", "late": "late", "absent": "absent", "leave": "leave", "unpaid": "leave", "off": "off", "offwork": "ot",
             "incomplete": "late", "pending": "off", "future": "off"}


def sheet_html(repo, emp, a, b):
    """كشف الدوام — تصميم 10.11.0: سطر الموظف والوردية، بطاقات (حضور، غياب، تأخير، إجازات، إضافي، ساعات)، جدول الأيام بشارات الحالة."""
    from . import pdf
    shifts = {x["id"]: x for x in repo.shifts()}; dflt = next((x for x in shifts.values() if x["active"]), None)
    devs = {d["id"]: d["name"] for d in repo.devices()}
    c = A.range_ctx(repo, a, b, emp)                  # 100.37.1: نفس مدخلات الرواتب (الجدول الذكي، المشاوير)
    ps = repo.punches(c["p_from"], c["p_to"])
    mine = [p for p in ps if p["code"] == emp["code"]]
    src = {}
    for p in mine:
        src.setdefault(str(p["ts"])[:10], "يدوي" if p.get("source") == "manual" else ("جوال" if p.get("source") == "mobile" else devs.get(p.get("device_id"), "")))
    rows, st = A.ctx_rows(c, emp, [p["ts"] for p in mine], a, b)
    sh = shifts.get(emp.get("shift_id")) or dflt or {}
    shift_txt = "%s \u200e%s – %s\u200e" % (sh.get("name", ""), sh.get("start_t", ""), sh.get("end_t", "")) if sh else ""
    try:
        dept = next((d["name_ar"] for d in repo.departments() if d["id"] == emp.get("dept_id")), "")
    except Exception:
        dept = ""
    body = pdf.strip("<b>%s</b> · رقم %s · بصمة %s" % (pdf.esc(emp["name"]), pdf.esc(emp["code"]), pdf.esc(emp.get("device_uid") or emp["code"])),
                     pdf.esc(" · ".join(x for x in (dept, shift_txt) if x)))
    body += pdf.tiles([("%d/%d" % (st["present"], st["work_days"]), "أيام الحضور", "green"), (st["absent"], "غياب", "red"),
                       ("%d د" % st["late_min"], "تأخير · %d مرات" % st["late_days"], "amber"), (st["leave_days"] + st["unpaid_days"], "إجازات", "teal"),
                       ("%g س" % st["ot"], "عمل إضافي", "violet"), ("%g" % st["hours"], "ساعات العمل", "blue")]) + "<br>"
    out = []
    for r in rows:
        k = r["kind"]; status = r["status"] or "—"
        if k in ("present", "late") and r["ot"]:
            kp, status = "ot", status + " + إضافي"
        else:
            kp = KIND_PILL.get(k, "off")
        if k == "off" and "رسمية" in status:
            kp = "holiday"
        if k == "future":                                   # 100.12.0: أيام لم تأتِ بعد (بدل «—» بين أيام الشهر)
            out.append(("<span style='color:#94A3B8'>%s</span>" % r["day"], "<span style='color:#94A3B8'>%s</span>" % r["date"][5:], "", "", "", "", "", "",
                        "<span style='color:#94A3B8;font-size:7.5pt'>لم يأتِ بعد</span>"))
            continue
        first = ("<b style='color:#B45309'>%s</b>" % r["first"]) if r["late"] else r["first"]
        out.append((r["day"], r["date"][5:], first, r["last"] if r["last"] != r["first"] else "", "%.2f" % r["hours"] if r["hours"] else "",
                    ("<b style='color:#B45309'>%d د</b>" % r["late"]) if r["late"] else "", ("<b style='color:#6D28D9'>%g س</b>" % r["ot"]) if r["ot"] else "",
                    src.get(r["date"], "") if r["first"] else "", pdf.pill(status, kp)))
    from .more import _raw_table
    body += _raw_table(["اليوم", "التاريخ", "دخول", "خروج", "ساعات", "تأخير", "إضافي", "الجهاز", "الحالة"], out)
    body += "<br>" + pdf.sig_lines(["توقيع الموظف", "الموارد البشرية"])
    title = "كشف الدوام الشهري" if a.day == 1 and (b + timedelta(days=1)).day == 1 else "كشف الدوام"
    from .pages import _month_title
    sub = _month_title(a.strftime("%Y-%m")) if title == "كشف الدوام الشهري" else "%s → %s" % (a.isoformat(), b.isoformat())
    return pdf.page(title, body, sub, "", "الأوقات من أجهزة البصمة والجوال")


def daily_sheet_html(repo, day=None):
    """تقرير الحضور اليومي لكل الموظفين — تصميم 10.11.0: بطاقات (النشطون، حضروا، متأخرون، غياب، إجازة، بالجوال، النسبة)،
    جدول الموظفين بشارات الحالة، وملخص حسب القسم."""
    from . import pdf
    from .more import _raw_table
    from .pages import _month_title
    day = day or date.today()
    devs = {d["id"]: d["name"] for d in repo.devices()}; depts = {d["id"]: d["name_ar"] for d in repo.departments()}
    c = A.range_ctx(repo, day, day)                   # 100.37.1: نفس مدخلات الرواتب (الجدول الذكي، المشاوير)
    ps = repo.punches(c["p_from"], c["p_to"])
    by = {}
    for p in ps:
        by.setdefault(p["code"], []).append(p)
    rows, cnt, dep = [], dict(present=0, late=0, absent=0, leave=0, mobile=0), {}
    emps = repo.employees()
    for i, e in enumerate(emps, 1):
        mine = by.get(e["code"], [])
        r = A.ctx_rows(c, e, [p["ts"] for p in mine], day, day)[0][0]
        k = r["kind"]; src = ""
        if mine:
            p0 = sorted(mine, key=lambda x: str(x["ts"]))[0]
            src = "جوال" if p0.get("source") == "mobile" else ("يدوي" if p0.get("source") == "manual" else devs.get(p0.get("device_id"), ""))
            cnt["mobile"] += src == "جوال"
        status = r["status"] or "—"; kp = KIND_PILL.get(k, "off")
        if k in ("present", "late") and r["ot"]:
            kp, status = "ot", status + " + إضافي"
        if k in ("present", "late") and r["first"] and r["last"] == r["first"]:
            kp, status = "holiday", "لم يخرج بعد"
        cnt["present"] += k in ("present", "late", "incomplete", "offwork"); cnt["late"] += k == "late"
        cnt["absent"] += k == "absent"; cnt["leave"] += k in ("leave", "unpaid")
        dn = depts.get(e.get("dept_id"), "بلا قسم"); a_ = dep.setdefault(dn, [0, 0]); a_[1] += k not in ("off", "future")
        a_[0] += k in ("present", "late", "incomplete", "offwork")
        first = ("<b style='color:#B45309'>%s</b>" % r["first"]) if r["late"] else (r["first"] or "—")
        rows.append((str(i), "<b>%s</b>" % pdf.esc(e["name"]), dn, r.get("shift", ""), first, (r["last"] if r["last"] != r["first"] else "—") if r["first"] else "—",
                     "%.2f" % r["hours"] if r["hours"] else "", ("<b style='color:#B45309'>%d د</b>" % r["late"]) if r["late"] else "",
                     ("<b style='color:#6D28D9'>%g س</b>" % r["ot"]) if r["ot"] else "", src, pdf.pill(status, kp)))
    sched = cnt["present"] + cnt["absent"]
    body = pdf.tiles([(len(emps), "الموظفون النشطون", "blue"), (cnt["present"], "حضروا", "green"), (cnt["late"], "متأخرون", "amber"), (cnt["absent"], "غياب", "red"),
                      (cnt["leave"], "في إجازة", "teal"), (cnt["mobile"], "سجّلوا بالجوال", "blue"), ("%d%%" % round(100.0 * cnt["present"] / sched) if sched else "—", "نسبة الحضور", "violet")]) + "<br>"
    body += _raw_table(["الرقم", "الاسم", "القسم", "الوردية", "دخول", "خروج", "ساعات", "تأخير", "إضافي", "الجهاز", "الحالة"], rows)
    if dep:
        body += "<p style='font-size:8.5pt'><b style='color:#1E3A8A'>حسب القسم:</b> &nbsp; %s</p>" % " &nbsp;·&nbsp; ".join("%s %d/%d" % (pdf.esc(k), v[0], v[1]) for k, v in dep.items())
    sub = "%s %d %s" % (A.DAYS_AR[day.weekday()], day.day, _month_title(day.strftime("%Y-%m")))
    return pdf.page("تقرير الحضور اليومي", body, sub, "", "الأوقات من أجهزة البصمة والجوال")


def _active_emp(repo, emp_id):
    """100.37.1: سطر موظف نشط واحد (repo.employee) بدل تحميل وفك تشفير كل الموظفين للبحث عن واحد — نفس النتيجة القديمة."""
    if hasattr(repo, "employee"):
        e = repo.employee(emp_id)
        return e if e is not None and e.get("active", 1) else None
    return next((e for e in repo.employees() if e["id"] == emp_id), None)


def open_employee_report(parent, repo, emp_id, a=None, b=None, lc=None, can=None):
    emp = _active_emp(repo, emp_id)
    if emp:
        EmployeeReportDialog(parent, repo, emp, a, b, lc, can).exec()


# ------------------------------------------------------------------ عقود العمل
KINDS = ("غير محدد المدة", "محدد المدة", "تحت التجربة", "دوام جزئي", "عقد مؤقت / موسمي")


def contract_text(repo, emp, kind, start, end, salary):
    c = pages_company(repo)
    sh = next((s for s in repo.shifts() if s["id"] == emp.get("shift_id")), None) or next((s for s in repo.shifts() if s["active"]), None)
    hours = ("من %s إلى %s" % (sh["start_t"], sh["end_t"])) if sh else "حسب جدول الدوام المعتمد لدى صاحب العمل"
    rest = ", ".join(A.DAYS_AR[int(i)] for i in str(emp.get("rest_days") or (sh or {}).get("weekend", "4,5")).split(",") if i.strip().isdigit()) or "حسب الجدول"
    dur = ("لمدة تبدأ من %s وتنتهي في %s" % (start, end)) if end else ("تبدأ من %s ولمدة غير محددة" % start)
    probation = "\nتخضع الأشهر الأولى من العقد (بما لا يتجاوز ثلاثة أشهر) لفترة تجربة يحق خلالها لأي طرف إنهاء العقد وفق القانون." if kind == "تحت التجربة" else ""
    return ("عقد عمل (%s)\n\nأُبرم هذا العقد بين كل من:\n\n"
            "الطرف الأول (صاحب العمل): %s%s%s\n\n"
            "الطرف الثاني (الموظف): %s — رقم الهوية: %s — العنوان: %s — الهاتف: %s\n\n"
            "وقد اتفق الطرفان وهما بكامل أهليتهما على ما يلي:\n\n"
            "المادة 1 — المسمى الوظيفي: يعمل الطرف الثاني لدى الطرف الأول بوظيفة (%s) في (%s)، ويلتزم بأداء المهام المنوطة به بأمانة وإتقان.\n\n"
            "المادة 2 — مدة العقد: %s.%s\n\n"
            "المادة 3 — ساعات العمل والراحة: ساعات الدوام %s، وأيام الراحة الأسبوعية: %s، والعطل الرسمية وفق الرزنامة المعتمدة في فلسطين.\n\n"
            "المادة 4 — الأجر: يتقاضى الطرف الثاني أجراً شهرياً قدره (%s) يُدفع في نهاية كل شهر، ويخضع للاستقطاعات القانونية (تأمين/ضريبة) إن وجدت، وتُحتسب ساعات العمل الإضافي وفق سياسة الشركة والقانون.\n\n"
            "المادة 5 — الإجازات: يستحق الطرف الثاني الإجازات السنوية والمرضية والطارئة وفق أحكام قانون العمل الفلسطيني النافذ.\n\n"
            "المادة 6 — السرية: يلتزم الطرف الثاني بالحفاظ على سرية معلومات الطرف الأول وعملائه خلال العقد وبعد انتهائه.\n\n"
            "المادة 7 — إنهاء العقد: يجوز إنهاء العقد وفق أحكام القانون، مع الإشعار المسبق وتسوية المستحقات المالية.\n\n"
            "المادة 8 — القانون الواجب التطبيق: يخضع هذا العقد لقانون العمل الفلسطيني، وفي غير ما ورد فيه يُرجع إلى القانون.\n\n"
            "حُرِّر هذا العقد من نسختين بيد كل طرف نسخة منه.\n"
            % (kind, c["name"] or "............", ("  — العنوان: " + c["address"]) if c["address"] else "", ("  — الهاتف: " + c["phone"]) if c["phone"] else "",
               emp["name"], emp.get("national_id") or "............", emp.get("address") or "............", emp.get("phone") or "............",
               emp.get("job_title") or "............", emp.get("work_location") or c["name"] or "مقر الشركة", dur, probation, hours, rest, ("%.2f" % salary) if salary else "............"))


def pages_company(repo):
    return {k: repo.setting("company_" + k, "") or "" for k in ("name", "address", "phone", "email", "tax_no")}


def contract_html(c, text):
    from . import pdf
    body = "".join("<p style='font-size:11pt;line-height:150%%'>%s</p>" % _html.escape(p).replace("\n", "<br>") for p in text.split("\n\n"))
    sig = pdf.signatures(["الطرف الأول", "الطرف الثاني"]) if hasattr(pdf, "signatures") else ""
    return pdf.page("عقد عمل — %s" % c.get("name", ""), body + sig)


class ContractDialog(QDialog):
    def __init__(self, repo, rec=None, emp_id=None):
        super().__init__(); self.repo, self.rec = repo, rec or {}; self.setWindowTitle(T("عقد عمل")); pages.fit_window(self, 760, 720, margin=30, min_w=0, min_h=0)
        v = QVBoxLayout(self); v.addWidget(pages.dialog_header(T("عقد عمل"), "emp", "#2563EB", "#DBEAFE", T("يبدأ باسم الشركة وبياناتها ويُملأ من ملف الموظف")))
        f = pages.rtl_form(QFormLayout()); v.addLayout(f)
        self.emps = repo.employees(); self.emp = QComboBox(); [self.emp.addItem("%s — %s" % (e["code"], e["name"]), e["id"]) for e in self.emps]
        self.emp.setCurrentIndex(max(self.emp.findData(self.rec.get("emp_id", emp_id)), 0))
        self.no = QLineEdit(self.rec.get("no") or "C-%s-%03d" % (date.today().year, len(repo.contracts()) + 1))
        self.kind = QComboBox(); self.kind.addItems(KINDS); self.kind.setCurrentIndex(max(self.kind.findText(self.rec.get("kind", "")), 0))
        self.d1, self.d2 = QLineEdit(self.rec.get("start_d") or date.today().isoformat()), QLineEdit(self.rec.get("end_d", ""))
        for w in (self.d1, self.d2):
            w.setPlaceholderText("YYYY-MM-DD")
        from .. import fieldperms as FP
        lv = FP.of(repo); self.sal_view, self.sal_edit = FP.can_view(lv, "base_salary"), FP.can_edit(lv, "base_salary")   # 100.51.1: الراتب حسب صلاحية الحقل
        self.sal = QDoubleSpinBox(); self.sal.setMaximum(10 ** 7); self.sal.setDecimals(2); self.sal.setValue(float(self.rec.get("salary") or 0) if self.sal_view else 0)
        self.sal.setEnabled(self.sal_edit)
        if not self.sal_view:
            self.sal.setSpecialValueText("••••")
        self.status = QComboBox(); [self.status.addItem(t, k) for k, t in (("active", "ساري"), ("ended", "منتهٍ"), ("draft", "مسودة"))]
        self.status.setCurrentIndex(max(self.status.findData(self.rec.get("status", "active")), 0))
        for lab, w in (("الموظف", self.emp), ("رقم العقد", self.no), ("نوع العقد", self.kind), ("تاريخ البداية", self.d1), ("تاريخ النهاية (فارغ = غير محدد)", self.d2), ("الأجر الشهري", self.sal), ("الحالة", self.status)):
            f.addRow(T(lab), w)
        self.body = QPlainTextEdit(self.rec.get("body", "")); v.addWidget(self.body, 1)
        r = QHBoxLayout(); r.addWidget(pages.btn("توليد نص العقد من بيانات الموظف", self.gen)); r.addStretch()
        r.addWidget(pages.btn("حفظ", self.save)); r.addWidget(pages.btn("إلغاء", self.reject)); v.addLayout(r)
        if not self.rec.get("body"):
            self.emp.currentIndexChanged.connect(self._fill_salary); self._fill_salary(); self.gen()

    def _emp(self):
        return next((e for e in self.emps if e["id"] == self.emp.currentData()), None)

    def _fill_salary(self):
        e = self._emp()
        if e and not self.rec.get("salary") and self.sal_view:
            self.sal.setValue(float(e.get("base_salary") or 0))

    def gen(self):
        e = self._emp()
        if e:
            self.body.setPlainText(contract_text(self.repo, e, self.kind.currentText(), self.d1.text().strip(), self.d2.text().strip(), self.sal.value() if self.sal_view else 0))

    def save(self):
        for w in (self.d1, self.d2):
            t = w.text().strip()
            if t:
                try:
                    date.fromisoformat(t)
                except ValueError:
                    return pages.say(self, "التاريخ يجب أن يكون بصيغة YYYY-MM-DD", True)
        if not self.emp.currentData():
            return pages.say(self, "اختر موظفاً", True)
        if self.d2.text().strip() and self.d2.text().strip() < self.d1.text().strip():
            return pages.say(self, "تاريخ نهاية العقد قبل تاريخ بدايته", True)        # 100.51.1
        if self.sal_edit:
            sal = self.sal.value()
        else:                                                                        # بدون صلاحية تعديل الراتب: المحفوظ أو راتب الملف كما هو
            sal = float(self.rec.get("salary") or ((self._emp() or {}).get("base_salary") or 0))
        self.repo.save_contract(self.rec.get("id"), emp_id=self.emp.currentData(), no=self.no.text().strip(), kind=self.kind.currentText(), start_d=self.d1.text().strip(),
                                end_d=self.d2.text().strip(), salary=sal, body=self.body.toPlainText(), status=self.status.currentData())
        self.accept()


class ContractsPage(pages.Page):
    HEAD = ["رقم العقد", "الموظف", "النوع", "البداية", "النهاية", "الحالة"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "عقد العمل", "عقود الموظفين: تبدأ باسم الشركة وبياناتها وتُملأ من ملف الموظف — طباعة وPDF وصورة")
        r = QHBoxLayout(); self.q = QLineEdit(); self.q.setPlaceholderText(T("🔍 ابحث باسم الموظف أو رقمه أو رقم العقد ...")); pages.debounce(self.q, self.refresh, 300); r.addWidget(self.q, 1)
        for text, fn, ic, perm in (("عقد جديد", self.add, "new", "employees.edit"), ("تعديل", self.edit, "emp", "employees.edit"), ("حذف", self.rm, "ban", "employees.edit"),
                                   ("طباعة", self.print_, "print", "export"), ("PDF", self.pdf, "download", "export")):
            r.addWidget(pages.icon_btn(text, fn, ic, "", "", perm=perm))
        self.v.addLayout(r)
        self.t = pages.make_table(self.HEAD); self.t.doubleClicked.connect(lambda *_: self.edit()); self.v.addWidget(self.t, 1); self.rows = []
        from . import exportbar as _eb; QTimer.singleShot(0, lambda: _eb.unify(self))

    def refresh(self):
        q = self.q.text().strip().lower()
        self.rows = [c for c in self.repo.contracts() if not q or q in ("%s %s %s" % (c["name"], c["ecode"], c["no"])).lower()]
        st = {"active": "ساري", "ended": "منتهٍ", "draft": "مسودة"}
        pages.fill(self.t, [(c["no"], "%s — %s" % (c["ecode"], c["name"]), c["kind"], c["start_d"], c["end_d"] or "غير محدد", st.get(c["status"], "")) for c in self.rows])

    def cur(self):
        i = self.t.currentRow()
        if 0 <= i < len(self.rows):
            return self.rows[i]
        pages.say(self, "اختر عقداً من الجدول أولاً"); return None

    def add(self):
        if self.need("employees.edit") and self.need_act("add") and ContractDialog(self.repo).exec() == QDialog.Accepted:
            self.log("عقد عمل جديد"); self.refresh()

    def edit(self):
        c = self.cur()                                       # 100.39.1: النقر المزدوج بيوصل هون — المنع التفصيلي ينفحص بالدالة
        if c and self.need("employees.edit") and self.need_act("edit") and ContractDialog(self.repo, c).exec() == QDialog.Accepted:
            self.refresh()

    def rm(self):
        c = self.cur()
        if c and self.need("employees.edit") and self.need_act("delete"):
            self.repo.delete_contract(c["id"]); self.log("حذف عقد %s" % c["no"]); self.refresh()

    def _html(self):
        c = self.cur()
        return (c, contract_html(pages_company(self.repo), c["body"])) if c else (None, None)

    def print_(self):
        c, h = self._html()
        if c and self.need("export"):
            from PySide6.QtPrintSupport import QPrintDialog, QPrinter
            doc = QTextDocument(); doc.setHtml(h); pr = QPrinter(QPrinter.HighResolution); pages.pick_printer(pr)
            if QPrintDialog(pr, self).exec() == QPrintDialog.Accepted:
                pdf.print_doc(doc, pr)

    def pdf(self):
        c, h = self._html()
        if c and self.need("export"):
            if pages.IMAGE_MODE[0]:
                mode, pages.IMAGE_MODE[0] = pages.IMAGE_MODE[0], None
                img = render_image(h, 900)
                if mode == "view":
                    return ImageView(self, "عقد عمل", img, "contract_%s" % c["no"]).exec()
                path, _ = QFileDialog.getSaveFileName(self, T("حفظ صورة"), "contract_%s.png" % c["no"], "PNG (*.png)")
                return bool(path) and img.save(path)
            path, _ = QFileDialog.getSaveFileName(self, T("حفظ PDF"), "contract_%s.pdf" % c["no"], "PDF (*.pdf)")
            if path:
                from . import pdf
                pdf.write(path if path.lower().endswith(".pdf") else path + ".pdf", h, False); pages.say(self, "تم الحفظ:\n" + path)


class EmployeePickerDialog(QDialog):
    """اختيار موظف أو عدة موظفين أو الكل (بحث + تحديد الكل/إلغاء/عكس) — يُستعمل في أي إجراء جماعي."""
    def __init__(self, parent, repo, chosen=()):
        super().__init__(parent); self.setWindowTitle(T("اختيار الموظفين")); self.resize(420, 540)
        from PySide6.QtWidgets import QListWidget, QListWidgetItem, QLineEdit
        v = QVBoxLayout(self)
        self.repo = repo
        self.q = QLineEdit(); self.q.setPlaceholderText(T("🔍 بحث بالاسم أو الرقم")); v.addWidget(self.q)
        grow = QHBoxLayout(); self.grp = QComboBox(); self.grp.addItem(T("— مجموعاتي المحفوظة —"), None)
        for nm in self._groups():
            self.grp.addItem(nm, nm)
        self.grp.activated.connect(self._load_group); grow.addWidget(self.grp, 1)
        sv = QPushButton(T("حفظ كمجموعة")); sv.clicked.connect(self._save_group); grow.addWidget(sv)
        dl = QPushButton(T("حذف المجموعة")); dl.clicked.connect(self._del_group); grow.addWidget(dl); v.addLayout(grow)
        row = QHBoxLayout()
        for text, fn in (("تحديد الكل", lambda: self._all(True)), ("إلغاء التحديد", lambda: self._all(False)), ("عكس التحديد", self._inv)):
            b = QPushButton(T(text)); b.clicked.connect(fn); row.addWidget(b)
        v.addLayout(row)
        self.lst = QListWidget(); v.addWidget(self.lst, 1)
        for e in repo.emp_brief():               # 100.39.1
            it = QListWidgetItem("%s — %s" % (e.get("code", ""), e.get("name", ""))); it.setData(Qt.UserRole, e["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if e["id"] in set(chosen) else Qt.Unchecked); self.lst.addItem(it)
        self.cnt = QLabel(""); v.addWidget(self.cnt)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)
        self.q.textChanged.connect(self._filter); self.lst.itemChanged.connect(self._count); self._count()

    def _groups(self):
        import json
        try:
            return json.loads(self.repo.setting("emp_groups", "{}") or "{}")
        except Exception:
            return {}

    def _store(self, g):
        import json
        self.repo.set_setting("emp_groups", json.dumps(g, ensure_ascii=False))

    def _load_group(self, i):
        nm = self.grp.itemData(i)
        if nm is None:
            return
        ids = set(self._groups().get(nm, []))
        for k in range(self.lst.count()):
            it = self.lst.item(k); it.setCheckState(Qt.Checked if it.data(Qt.UserRole) in ids else Qt.Unchecked)

    def _save_group(self):
        from PySide6.QtWidgets import QInputDialog
        nm, ok = QInputDialog.getText(self, T("حفظ كمجموعة"), T("اسم المجموعة"))
        nm = nm.strip()
        if not (ok and nm and self.ids()):
            return
        g = self._groups(); g[nm] = self.ids(); self._store(g)
        if self.grp.findData(nm) < 0:
            self.grp.addItem(nm, nm)
        self.grp.setCurrentIndex(self.grp.findData(nm))

    def _del_group(self):
        nm = self.grp.currentData()
        if nm is None:
            return
        g = self._groups(); g.pop(nm, None); self._store(g)
        self.grp.removeItem(self.grp.currentIndex()); self.grp.setCurrentIndex(0)

    def _vis(self):
        return [self.lst.item(i) for i in range(self.lst.count()) if not self.lst.item(i).isHidden()]

    def _all(self, on):
        self.lst.blockSignals(True)
        for it in self._vis():
            it.setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.lst.blockSignals(False); self._count()

    def _inv(self):
        self.lst.blockSignals(True)
        for it in self._vis():
            it.setCheckState(Qt.Unchecked if it.checkState() == Qt.Checked else Qt.Checked)
        self.lst.blockSignals(False); self._count()

    def _filter(self, t):
        t = t.strip().lower()
        self.lst.setUpdatesEnabled(False)
        for i in range(self.lst.count()):
            it = self.lst.item(i); it.setHidden(bool(t) and t not in it.text().lower())
        self.lst.setUpdatesEnabled(True)

    def _count(self, *_):
        self.cnt.setText(T("المحدد: %d") % len(self.ids()))

    def ids(self):
        return [self.lst.item(i).data(Qt.UserRole) for i in range(self.lst.count()) if self.lst.item(i).checkState() == Qt.Checked]


def pick_employees(parent, repo, chosen=()):
    d = EmployeePickerDialog(parent, repo, chosen)
    return d.ids() if d.exec() == QDialog.Accepted else None


def add_multi_button(dialog, emp_combo, layout, button_before=None):
    """يضيف زر «تطبيق على عدة موظفين / الكل» لأي نافذة فيها قائمة موظف؛ النتيجة بـ dialog.multi."""
    dialog.multi = []
    b = QPushButton(T("👥 تطبيق على عدة موظفين / الكل"))

    def pick():
        ids = pick_employees(dialog, dialog.repo, dialog.multi or [emp_combo.currentData()])
        if ids is None:
            return
        dialog.multi = ids; emp_combo.setEnabled(not ids)
        b.setText(T("👥 تطبيق على %d موظف (اضغط للتغيير)") % len(ids) if ids else T("👥 تطبيق على عدة موظفين / الكل"))
    b.clicked.connect(pick); layout.addWidget(b)
    return b


class RangeBar(QWidget):
    """«مدى بالتواريخ» بجانب الشهر: من يوم كذا إلى يوم كذا ضمن الشهر المختار. get() -> (a, b) أو None."""
    from PySide6.QtCore import Signal as _Sig
    changed = _Sig()

    def __init__(self, month_combo):
        super().__init__(); self.mc = month_combo
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0)
        from PySide6.QtWidgets import QCheckBox
        self.on = QCheckBox(T("مدى بالتواريخ")); self.a, self.b = QDateEdit(), QDateEdit()
        for w in (self.a, self.b):
            w.setCalendarPopup(True); w.setDisplayFormat("yyyy-MM-dd"); w.setEnabled(False)
        h.addWidget(self.on); h.addWidget(QLabel(T("من"))); h.addWidget(self.a); h.addWidget(QLabel(T("إلى"))); h.addWidget(self.b)
        self.on.toggled.connect(self._toggle); self.a.dateChanged.connect(lambda *_: self.changed.emit()); self.b.dateChanged.connect(lambda *_: self.changed.emit())
        month_combo.currentIndexChanged.connect(self._bounds); self._bounds()

    def _bounds(self, *_):
        try:
            a, b = A.month_range(self.mc.currentText())
        except Exception:
            return
        for w, d in ((self.a, a), (self.b, b)):
            w.blockSignals(True); w.setMinimumDate(QDate(a.year, a.month, a.day)); w.setMaximumDate(QDate(b.year, b.month, b.day)); w.setDate(QDate(d.year, d.month, d.day)); w.blockSignals(False)

    def _toggle(self, on):
        self.a.setEnabled(on); self.b.setEnabled(on); self.changed.emit()

    def get(self):
        if not self.on.isChecked():
            return None
        a, b = self.a.date().toPython(), self.b.date().toPython()
        return (a, b) if a <= b else (b, a)

    def label(self):
        r = self.get()
        return " (%s → %s)" % r if r else ""
