"""نوافذ: الأكثر التزاماً، المناسبات، طلبات السلف، رسالة واتساب للمتأخر/الغائب، تقرير اليوم، القسيمة الأسبوعية، لافتة QR."""
from datetime import date
from PySide6.QtCore import QDate, QUrl, Qt
from PySide6.QtGui import QColor, QDesktopServices, QImage, QPainter
from PySide6.QtWidgets import QApplication, QDateEdit, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QVBoxLayout
from .. import attendance as A, hrx
from . import pdf
from .pages import ar, ask, dialog_header, fill, fit_window, icon_btn, make_table, rtl_form, say


def _list_dialog(parent, title, ic, headers, rows, sub=""):
    d = QDialog(parent); d.setWindowTitle(title); fit_window(d, 620, 430, margin=24, min_w=0, min_h=0)
    v = QVBoxLayout(d); v.addWidget(dialog_header(title, ic, "", "", sub))
    d.table = make_table(headers); fill(d.table, rows); v.addWidget(d.table, 1)
    d.buttons = QHBoxLayout(); v.addLayout(d.buttons)
    bb = ar(QDialogButtonBox(QDialogButtonBox.Close)); bb.rejected.connect(d.reject); v.addWidget(bb)
    return d


def _save_path(parent, name):
    return QFileDialog.getSaveFileName(parent, "حفظ PDF", name, "PDF (*.pdf)")[0]


def committed_dialog(parent, repo):
    month = date.today().strftime("%Y-%m")
    rows = hrx.committed(A.month_all(repo, month))
    medals = ("1", "2", "3")
    return _list_dialog(parent, "الأكثر التزاماً", "check", ["الترتيب", "الموظف", "أيام الحضور", "الغياب", "أيام التأخير", "دقائق التأخير"],
                        [(medals[i] if i < 3 else str(i + 1),) + r for i, r in enumerate(rows)], "شهر %s، أقل غياب ثم أقل تأخير" % month)


def occasions_dialog(parent, repo):
    rows = [("اليوم" if n == 0 else "بعد %d يوم" % n, day, name, what) for n, day, name, what in hrx.occasions(repo)]
    return _list_dialog(parent, "مناسبات قريبة", "gift", ["متى", "التاريخ", "الموظف", "المناسبة"], rows, "خلال 14 يوماً")


def loan_requests_dialog(parent, repo, user="", on_change=lambda: None, can_approve=lambda: True, limit=0.0):
    names = {e["id"]: e["name"] for e in repo.employees(False)}     # بحدود أقسام المستخدم
    d = _list_dialog(parent, "طلبات السلف من الجوال", "wallet", ["الموظف", "المبلغ", "الأشهر", "السبب", "تاريخ الطلب"], [], "عند الموافقة تبدأ الأقساط من الشهر القادم")

    def load():
        # 100.51.1: طلبات موظفين برّا أقسام المستخدم كانت تظهر باسم «؟» ويقدر يعتمدها
        d.reqs = [r for r in hrx.loan_requests(repo) if r["emp_id"] in names]
        from .. import fieldperms as FP
        lv = FP.of(repo)                                     # 100.41.0: مبلغ الطلب = حقل «السلف»
        fill(d.table, [(names.get(r["emp_id"], "؟"), FP.agg(lv, "loans", "%.2f" % r["amount"], ""), r["months"], r["note"], r["created"]) for r in d.reqs])
        d.table.setColumnHidden(1, FP.level(lv, "loans") == FP.HIDDEN)

    def decide(ok):
        i = d.table.currentRow()
        if not 0 <= i < len(d.reqs):
            return say(d, "اختر طلباً أولاً")
        r = d.reqs[i]
        if not can_approve():                       # 100.32.1: منع «اعتماد» السلف من نافذة المستخدم يسري هون كمان
            return say(d, "ليس لديك صلاحية اعتماد السلف، اطلبها من مدير النظام.", True)
        if ok and limit and r["amount"] > limit:    # 100.51.1: حد مبلغ الاعتماد للمستخدم (متل نافذة السلفة اليدوية)
            from .. import finrules
            return say(d, finrules.limit_msg(repo, limit), True)
        from .. import fieldperms as FP
        if not ask(d, "%s سلفة %s للموظف %s؟" % ("الموافقة على" if ok else "رفض", FP.agg(FP.of(repo), "loans", "%.2f" % r["amount"], FP.MASKED), names.get(r["emp_id"], "؟"))):
            return
        try:
            hrx.decide_loan_request(repo, r["id"], ok, user)
        except ValueError as ex:
            return say(d, str(ex), True)
        repo.audit(user, "%s طلب سلفة #%d" % ("موافقة على" if ok else "رفض", r["id"])); load(); on_change()

    d.buttons.addWidget(icon_btn("موافقة", lambda: decide(True), "check", "", "", perm="loans"))
    d.buttons.addWidget(icon_btn("رفض", lambda: decide(False), "ban", "", "", perm="loans")); d.buttons.addStretch()
    load(); return d


def whatsapp_attendance(parent, repo, kind, name, time_=""):
    """ينسخ الرسالة ويفتح محادثة الموظف؛ المستخدم يلصق ويرسل بنفسه."""
    e = next((e for e in repo.employees() if e["name"] == name), None)
    number = hrx.wa_number(e.get("phone"), repo.setting("wa_country_code", "970")) if e else ""
    if not number:
        return say(parent, "لا يوجد رقم هاتف صالح لهذا الموظف.", True)
    QApplication.clipboard().setText(hrx.attendance_message(kind, name, time_, repo.setting("company_name", "")))
    say(parent, "نُسخت الرسالة. ستُفتح المحادثة مع %s: الصق (Ctrl+V) ثم أرسل." % name)
    QDesktopServices.openUrl(QUrl("https://wa.me/" + number))


# ------------------------------------------------------------------ تقرير اليوم
def daily_html(rows):
    """rows: صفوف لوحة اليوم {present, late, absent, onleave}: [(الاسم، القيمة)]."""
    body = pdf.info([("حضروا", len(rows["present"])), ("متأخرون", len(rows["late"])), ("لم يبصموا", len(rows["absent"])), ("في إجازة", len(rows["onleave"]))], 4)
    for key, title, col in (("late", "المتأخرون", "وقت الحضور"), ("absent", "لم يبصموا", "الوقت"), ("onleave", "في إجازة", "نوع الإجازة"), ("present", "الحاضرون", "وقت الحضور")):
        if rows[key]:
            body += "<h3 style='color:#1E40AF'>%s</h3>" % title + pdf.table(["م", "الموظف", col], [(i, n, v) for i, (n, v) in enumerate(rows[key], 1)])
    return pdf.page("تقرير الدوام اليومي", body, date.today().isoformat())


# ------------------------------------------------------------------ القسيمة الأسبوعية
def week_html(w, company_name=""):
    """قسيمة أسبوعية — تصميم 10.11.0 (A5): سطر الموظف، جدول الأيام مع المجموع، البنود، والصافي."""
    from .pages import _dept_name
    e, s, p = w["emp"], w["s"], w["pay"]
    kind = "أجر الساعة %.2f" % float(e.get("hourly_rate") or 0) if e["salary_type"] == "hourly" else "شهري"
    body = pdf.strip("<b>%s</b> · رقم %s" % (pdf.esc(e["name"]), pdf.esc(e["code"])), pdf.esc(" · ".join(v for v in (_dept_name(e), kind) if v)))
    rows = []
    for r in w["rows"]:
        if not r["first"]:
            rows.append((r["day"], r["date"][5:], "", r["status"] or "—", "", ""))
            continue
        late = r["late"] > 0
        rows.append((r["day"], r["date"][5:], ("<b style='color:#B45309'>%s</b>" % r["first"]) if late else r["first"],
                     r["last"] if r["last"] != r["first"] else "—", "%g" % r["hours"], ("<b style='color:#6D28D9'>%g</b>" % r["ot"]) if r.get("ot") else "—"))
    rows.append(("المجموع", "", "", "%d أيام" % s["present"], "%g" % s["hours"], "%g" % s["ot"]))
    body += _raw_table(["اليوم", "التاريخ", "دخول", "خروج", "ساعات", "إضافي"], rows)
    items = [(k, "%.2f" % v) for k, v in (("الأساسي / ساعات عادية", p["gross"]), ("خصم الغياب", -p["deduct"]), ("بدل غلاء المعيشة", p.get("cola", 0)),
                                         ("بدلات أخرى", p["allow"] - p.get("cola", 0)), ("عمل إضافي (%g س)" % s["ot"], p["ot_pay"])) if v]
    body += "<br>" + pdf.ledger("بنود الأسبوع", items, "صافي الأسبوع", "%.2f" % p["net"], "blue", "غلاء")
    body += pdf.net_box("صافي الأسبوع", "{:,.2f}".format(p["net"]), pdf.words(p["net"]))
    note = "لا تشمل القسيمة الأسبوعية السلف والتأمين والضريبة والمكافآت والخصومات اليدوية؛ تُحتسب في الكشف الشهري."
    if w["end"] >= date.today().isoformat():
        note += " تنبيه: هذا الأسبوع لم ينتهِ بعد."
    body += "<span style='color:#64748B;font-size:7.5pt'>%s</span>" % note + pdf.sig_lines(["توقيع الموظف", "المحاسب"])
    return pdf.page("قسيمة أسبوعية", body, "%s → %s" % (w["start"], w["end"]), company_name, "قسيمة سرية خاصة بالموظف")


def _raw_table(headers, rows):
    """جدول تصميم 10.11.0 تقبل خلاياه HTML جاهزاً (تلوين التأخير والإضافي والشارات). آخر صف = مجموع إن بدأ بـ «المجموع»."""
    th = pdf.TH
    out = "<table width='100%%' border='1' cellspacing='0' cellpadding='4' style='border-color:%s;border-style:solid'><tr>" % th["line"]
    out += "".join("<th bgcolor='%s' style='color:%s;font-size:8.5pt'>%s</th>" % (th["head_bg"], th["head_fg"], pdf.esc(h)) for h in reversed(headers)) + "</tr>"
    for i, r in enumerate(rows):
        tot = str(r[0]) == "المجموع"
        bg = th["total"] if tot else (th["zebra"] if i % 2 else "#FFFFFF")
        out += "<tr>" + "".join("<td bgcolor='%s' align='center' style='font-size:8.5pt'>%s</td>" % (bg, ("<b>%s</b>" % c) if tot or j == 0 else c)
                                 for j, c in reversed(list(enumerate(r)))) + "</tr>"
    return out + "</table>"


def week_dialog(parent, repo, emp, company_name="", log=lambda t: None):
    d = QDialog(parent); d.setWindowTitle("قسيمة أسبوعية"); fit_window(d, 440, 260, margin=24, min_w=0, min_h=0)
    v = QVBoxLayout(d); v.addWidget(dialog_header("قسيمة راتب أسبوعية", "cal", "", "", "%s (%s)" % (emp["name"], emp["code"])))
    f = rtl_form(QFormLayout()); v.addLayout(f)
    day = QDateEdit(QDate.currentDate().addDays(-7)); day.setCalendarPopup(True); day.setDisplayFormat("yyyy-MM-dd")
    f.addRow("أي يوم من الأسبوع (يبدأ السبت)", day)
    bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.button(QDialogButtonBox.Save).setText("حفظ PDF"); v.addWidget(bb)

    def save():
        q = day.date()
        w = hrx.week_pay(repo, emp, hrx.week_start(date(q.year(), q.month(), q.day())))
        path = _save_path(d, "weekly_%s_%s.pdf" % (emp["code"], w["start"]))
        if path:
            try:
                pdf.write(path, week_html(w, company_name))
            except OSError as ex:
                return say(d, "تعذّر الحفظ: %s" % ex, True)
            log("قسيمة أسبوعية %s %s" % (emp["code"], w["start"])); say(d, "تم الحفظ:\n" + path); d.accept()

    bb.accepted.connect(save); bb.rejected.connect(d.reject)
    return d


# ------------------------------------------------------------------ QR صفحة الحضور
def qr_image(text, size=360):
    import qrcode
    qr = qrcode.QRCode(border=2); qr.add_data(text); qr.make(fit=True)
    mat = qr.get_matrix(); n = len(mat); scale = max(1, size // n)
    img = QImage(n * scale, n * scale, QImage.Format_RGB32); img.fill(QColor("white"))
    p = QPainter(img); p.setPen(Qt.NoPen); p.setBrush(QColor("black"))
    for y, row in enumerate(mat):
        for x, dark in enumerate(row):
            if dark:
                p.drawRect(x * scale, y * scale, scale, scale)
    p.end()
    return img


def qr_poster_html(url, image_path):
    body = ("<p align='center' style='font-size:15pt'><b>امسح الرمز بكاميرا جوالك</b></p><p align='center'><img src='%s' width='300' height='300'></p>"
            "<p align='center' dir='ltr' style='font-size:12pt'>%s</p>" % (QUrl.fromLocalFile(image_path).toString(), pdf.esc(url)))
    body += pdf.table(["الخطوة", "المطلوب"], [(1, "اتصل بشبكة Wi-Fi الخاصة بالشركة"), (2, "امسح الرمز وافتح الصفحة"),
                                              (3, "إذا ظهر تحذير «الاتصال غير خاص» تأكد أن العنوان مطابق للمكتوب هنا ثم تابع"),
                                              (4, "أول مرة فقط: أدخل رقمك الوظيفي ورمزك الشخصي")])
    return pdf.page("تسجيل الحضور من الجوال", body)
