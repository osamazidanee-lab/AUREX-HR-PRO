"""الإعدادات العامة (10.2): تصميم التقارير الفخم القابل للتخصيص + اتصل بنا."""
from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QTextBrowser, QVBoxLayout)
from ..i18n import T
from . import pages, pdf, theme

CONTACT_PHONE, CONTACT_MAIL, CONTACT_WA = "+972599044322", "osama.zidan@outlook.com", "972599044322"
FONTS = ("Cairo", "Segoe UI", "Tahoma", "Traditional Arabic", "Arial", "Times New Roman")


def swatch(th, w=132, h=92):
    """مصغّر لشكل القالب: رأس بلون القالب + خط ذهبي + جدول مخطط."""
    pm = QPixmap(w, h); pm.fill(QColor("white")); p = QPainter(pm)
    p.fillRect(0, 0, w, 20, QColor(th["band_bg"])); p.fillRect(0, 20, w, 3, QColor(th["rule"])); p.fillRect(w - 38, 7, 30, 6, QColor(th["band_fg"]))
    p.fillRect(8, 30, w - 16, 12, QColor(th["head_bg"]))
    for i in range(4):
        p.fillRect(8, 44 + i * 11, w - 16, 10, QColor(th["zebra"] if i % 2 else "#FFFFFF")); p.fillRect(8, 53 + i * 11, w - 16, 1, QColor(th["line"]))
    p.fillRect(0, h - 5, w, 3, QColor(th["rule"])); p.end(); return pm


def _sample():
    """بيانات معاينة ثابتة (موظفان بقسمين) بنفس شكل نتيجة الحساب الحقيقي."""
    def emp(i, name, code, dept, job):
        return {"id": i, "name": name, "code": code, "device_uid": code, "dept_id": dept, "job_title": job, "hire_date": "2023-03-01",
                "salary_type": "monthly", "pay_method": "bank", "bank_name": "بنك فلسطين", "bank_account": "0045871203"}
    def pay(gross, net, ded=0.0, ot=0.0, bonus=0.0, loan=0.0):
        return {"gross": gross, "deduct": ded, "cola": 0.0, "allow": 150.0, "ot_pay": ot, "ot_rate": 1.5, "ot_manual": 0.0, "ot_manual_hours": 0, "bonus": bonus,
                "other_deduct": 0.0, "loan": loan, "ins": 0.0, "tax": 0.0, "net": net}
    def st(pr, ab, lm, ld, ot):
        return {"present": pr, "absent": ab, "late_min": lm, "late_days": ld, "leave_days": 1, "unpaid_days": 0, "ot": ot, "work_days": 26,
                "hours": pr * 8.0, "incomplete": 0}
    rows = lambda pr, ab: [{"kind": "present", "first": "08:00"}] * pr + [{"kind": "absent", "first": ""}] * ab
    return [{"emp": emp(1, "أحمد خالد يوسف", "1001", None, "محاسب"), "s": st(24, 1, 35, 3, 6), "pay": pay(3200.0, 3325.0, 120.0, 245.0, 200.0, 350.0), "rows": rows(24, 1)},
            {"emp": emp(2, "سارة محمود علي", "1002", None, "موارد بشرية"), "s": st(25, 0, 0, 0, 2), "pay": pay(2900.0, 3120.0, 0.0, 70.0), "rows": rows(25, 0)}]


DESIGN_QSS = """
QToolButton#thcard { background: #FFFFFF; border: 2px solid #E2E8F0; border-radius: 16px; padding: 8px 6px 6px 6px; font-weight: 800; color: #0F172A; }
QToolButton#thcard:hover { border-color: #C9973A; background: #FFFBF2; }
QToolButton#thcard:checked { border: 3px solid #C9973A; background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFF8E6, stop:1 #FFFFFF); color: #7C4A10; }
QFrame#paperdesk { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #E8ECF3, stop:1 #DDE3EC); border-radius: 14px; border: none; }
QTextBrowser#paper { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 4px; padding: 10px; }
"""

PREVIEWS = (("slip", "قسيمة الراتب الشهرية"), ("payroll", "كشف الرواتب الشهري"), ("attendance", "تقرير الحضور الشهري"), ("table", "تقرير عام (جدول)"))


class ReportDesignPage(pages.Page):
    """100.14.0: تصميم التقارير — المعاينة تعرض التقارير الفعلية المعتمدة (القسيمة بـQR، كشف الرواتب، الحضور الشهري)،
    تعديل اللون لأي قالب، والإضافات (رمز التحقق، المقارنة، الرصيد، التواقيع، الملاحظة، العملة) قابلة للتشغيل والتعديل."""
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "تصميم التقارير", "أحدث تصاميم القسائم والتقارير المعتمدة — اختر القالب، غيّر اللون أو الخط، وأضف أو شيل أي جزء، والمعاينة مباشرة")
        from PySide6.QtWidgets import QButtonGroup, QScrollArea, QToolButton, QWidget
        from .syscenter import _card
        self.setStyleSheet(DESIGN_QSS)
        # ① القوالب: بطاقات أفقية كبيرة، المختارة بإطار ذهبي
        tc, tv = _card("القالب", "التصميم المعتمد يتبع ألوان البرنامج تلقائياً. اختر غيره أو عدّل أي لون.")
        row = QHBoxLayout(); row.setSpacing(10); tv.addLayout(row)
        self.tgroup = QButtonGroup(self); self.tgroup.setExclusive(True); self.tbtns = {}
        items = [(k, pdf.app_theme() if k == "aurex" else th, "المعتمد ★" if k == "aurex" else th["name"].split(" — ")[0]) for k, th in pdf.THEMES.items()]
        items.append(("custom", pdf.THEMES["royal"], "ألوانك أنت"))
        for k, th, name in items:
            b = QToolButton(); b.setObjectName("thcard"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setIcon(QIcon(swatch(th, 116, 78))); b.setIconSize(QSize(116, 78)); b.setText(T(name))
            b.setMinimumWidth(132); b.setToolTip(T(th.get("name", name)))
            b.clicked.connect(lambda _=False, kk=k: self._pick_key(kk)); self.tgroup.addButton(b); self.tbtns[k] = b; row.addWidget(b)
        row.addStretch(); self.v.addWidget(tc)
        body = QHBoxLayout(); body.setSpacing(12); self.v.addLayout(body, 1)
        # ② الإعدادات (يمين)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setFixedWidth(410)
        sc.setStyleSheet("QScrollArea{background:transparent}"); lw = QWidget(); lw.setStyleSheet("background:transparent")
        left = QVBoxLayout(lw); left.setContentsMargins(0, 0, 4, 0); left.setSpacing(10); sc.setWidget(lw); body.addWidget(sc, 0)
        c2, v2 = _card("الألوان والخط")
        cr = QHBoxLayout(); self.c1, self.c2 = QPushButton(T("اللون الأساسي")), QPushButton(T("لون التمييز"))
        for b_ in (self.c1, self.c2):
            b_.setObjectName("colorbtn"); b_.setCursor(Qt.PointingHandCursor); cr.addWidget(b_)
        self.c1.clicked.connect(lambda: self._color("report_primary", "#0B1F3A")); self.c2.clicked.connect(lambda: self._color("report_accent", "#B8892B"))
        v2.addLayout(cr)
        f = pages.rtl_form(QFormLayout()); v2.addLayout(f)
        self.font = QComboBox(); self.font.addItems(FONTS); self.size = QSpinBox(); self.size.setRange(8, 14); self.size.setSuffix(" pt")
        self.logo = QCheckBox(T("شعار الشركة في رأس التقارير"))
        f.addRow(T("الخط"), self.font); f.addRow(T("حجم الخط"), self.size); f.addRow("", self.logo)
        left.addWidget(c2)
        c3, v3 = _card("محتوى القسيمة")
        self.qr, self.cmp, self.box = QCheckBox(T("رمز التحقق + QR")), QCheckBox(T("المقارنة بصافي الشهر الماضي")), QCheckBox(T("رصيد الإجازات والمتبقي من السلف"))
        for w in (self.qr, self.cmp, self.box):
            v3.addWidget(w)
        f3 = pages.rtl_form(QFormLayout()); v3.addLayout(f3)
        self.sigs, self.sigs2, self.note, self.footer = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.sigs.setPlaceholderText(pdf.DEFAULT_SIGS); self.sigs2.setPlaceholderText(pdf.DEFAULT_SIGS_PAYROLL); self.note.setPlaceholderText(pdf.DEFAULT_SLIP_NOTE)
        self.footer.setPlaceholderText(T("فارغ = الافتراضي"))
        for lbl, w in (("تواقيع القسيمة", self.sigs), ("تواقيع كشف الرواتب", self.sigs2), ("ملاحظة القسيمة", self.note), ("تذييل كل صفحة", self.footer)):
            f3.addRow(T(lbl), w)
        hint = QLabel(T("افصل بين التواقيع بالفاصلة «،»")); hint.setObjectName("hint"); v3.addWidget(hint)
        left.addWidget(c3)
        c4, v4 = _card("العملة")
        self.cur, self.curn, self.curs = QLineEdit(), QLineEdit(), QLineEdit()
        self.cur.setPlaceholderText("₪"); self.curn.setPlaceholderText("شيكل"); self.curs.setPlaceholderText("أغورة"); self.cur.setMaximumWidth(70)
        f4 = pages.rtl_form(QFormLayout()); v4.addLayout(f4)
        f4.addRow(T("الرمز"), self.cur); f4.addRow(T("الاسم"), self.curn); f4.addRow(T("الجزء"), self.curs)
        left.addWidget(c4)
        rb = pages.btn("↺  رجوع للتصميم المعتمد", self._reset); left.addWidget(rb); left.addStretch()
        # ③ المعاينة (يسار): ورقة بيضاء على خلفية رمادية
        pc, pv = _card()
        top = QHBoxLayout(); lb = QLabel(T("المعاينة")); lb.setStyleSheet("font-size:15px;font-weight:900"); top.addWidget(lb)
        self.which = QComboBox(); self.which.setMinimumWidth(220)
        for k, t in PREVIEWS:
            self.which.addItem(T(t), k)
        self.which.currentIndexChanged.connect(lambda *_: self._render()); top.addWidget(self.which); top.addStretch()
        top.addWidget(pages.btn("حفظ المعاينة PDF", self._export)); pv.addLayout(top)
        desk = QFrame(); desk.setObjectName("paperdesk"); dv = QHBoxLayout(desk); dv.setContentsMargins(18, 14, 18, 14)
        self.prev = QTextBrowser(); self.prev.setObjectName("paper"); self.prev.setMinimumWidth(460); self.prev.setMaximumWidth(820)
        dv.addStretch(); dv.addWidget(self.prev, 10); dv.addStretch(); pv.addWidget(desk, 1)
        body.addWidget(pc, 1)
        self.font.currentTextChanged.connect(self._save); self.size.valueChanged.connect(self._save)
        for w in (self.logo, self.qr, self.cmp, self.box):
            w.toggled.connect(self._save)
        for w in (self.sigs, self.sigs2, self.note, self.footer, self.cur, self.curn, self.curs):
            w.editingFinished.connect(self._save)
        self._loading = True; self.refresh(); self._loading = False; self._render()

    def refresh(self):
        self._loading = True; g = self.repo.setting
        cur = g("report_theme", "aurex") or "aurex"
        b = self.tbtns.get(cur) or self.tbtns["aurex"]; b.setChecked(True)
        self.font.setCurrentText(g("report_font", "Cairo") or "Cairo")
        try:
            self.size.setValue(int(g("report_size", "10") or 10))
        except ValueError:
            self.size.setValue(10)
        self.logo.setChecked(g("report_logo", "1") != "0"); self.qr.setChecked(g("report_qr", "1") != "0")
        self.cmp.setChecked(g("report_compare", "1") != "0"); self.box.setChecked(g("report_infobox", "1") != "0")
        for w, k in ((self.sigs, "report_sigs"), (self.sigs2, "report_sigs_payroll"), (self.note, "report_slip_note"), (self.footer, "report_footer"),
                     (self.cur, "currency_symbol"), (self.curn, "currency_name"), (self.curs, "currency_sub")):
            w.setText(g(k, ""))
        self._custom_ui(); self._loading = False

    def _custom_ui(self):
        pdf.use_theme(self.repo)
        for b, k in ((self.c1, "ink"), (self.c2, "rule")):
            c = QColor(pdf.TH[k])                          # 100.39.1: لون النص حسب التباين الفعلي (الذهبي كان أبيض فوقه 2.6:1)
            fg = "#FFFFFF" if theme.darkmap.ratio("#FFFFFF", c.name()) >= theme.darkmap.ratio("#0F172A", c.name()) else "#0F172A"
            b.setStyleSheet("QPushButton#colorbtn{background:%s;color:%s;border:2px solid #E8C77A;border-radius:12px;min-height:38px;font-weight:900}" % (c.name(), fg))
        if self.repo.setting("report_theme", "aurex") == "custom":
            self.tbtns["custom"].setIcon(QIcon(swatch(dict(pdf.TH), 116, 78)))

    def _pick_key(self, key):
        if self._loading or not self.need("backup"):
            return self.refresh()
        self.repo.set_setting("report_theme", key); self._custom_ui(); self._render()

    def _color(self, key, default):
        pdf.use_theme(self.repo)
        start = pdf.TH["ink"] if key == "report_primary" else pdf.TH["rule"]
        c = QColorDialog.getColor(QColor(start), self, T("اختر اللون"))
        if not c.isValid() or not self.need("backup"):
            return
        if self.repo.setting("report_theme", "aurex") != "custom":        # تعديل لون قالب جاهز = نسخة مخصّصة منه
            self.repo.set_setting("report_primary", pdf.TH["ink"]); self.repo.set_setting("report_accent", pdf.TH["rule"])
            self.repo.set_setting("report_theme", "custom")
        self.repo.set_setting(key, c.name().upper()); self.refresh(); self._render()

    def _save(self, *_):
        if self._loading or not self.need("backup"):
            return
        st = self.repo.set_setting
        st("report_font", self.font.currentText()); st("report_size", self.size.value()); st("report_logo", "1" if self.logo.isChecked() else "0")
        st("report_qr", "1" if self.qr.isChecked() else "0"); st("report_compare", "1" if self.cmp.isChecked() else "0"); st("report_infobox", "1" if self.box.isChecked() else "0")
        for w, k in ((self.sigs, "report_sigs"), (self.sigs2, "report_sigs_payroll"), (self.note, "report_slip_note"), (self.footer, "report_footer"),
                     (self.cur, "currency_symbol"), (self.curn, "currency_name"), (self.curs, "currency_sub")):
            st(k, w.text().strip().replace(",", "،") if k.startswith("report_sigs") else w.text().strip())
        self._render()

    def _reset(self):
        if not self.need("backup"):
            return
        for k, v in (("report_theme", "aurex"), ("report_font", "Cairo"), ("report_size", "10"), ("report_logo", "1"), ("report_qr", "1"), ("report_compare", "1"),
                     ("report_infobox", "1"), ("report_sigs", ""), ("report_sigs_payroll", ""), ("report_slip_note", ""), ("report_footer", "")):
            self.repo.set_setting(k, v)
        self.refresh(); self._render()

    def html(self):
        pdf.use_theme(self.repo)
        k = self.which.currentData() or "slip"
        xs, month = _sample(), "2026-11"
        from .. import fieldperms as FP
        lv = pages.page_levels(self)                        # 100.41.0: المعاينة بتتبع درجات حقول المستخدم زي التقارير الحقيقية
        if k == "slip":
            miss = FP.missing(lv, FP.MONEY)
            if miss:                                         # القسيمة مستند كامل — نفس رسالة كشف الرواتب
                return pdf.page(T("قسيمة الراتب الشهرية"), "<p style='font-size:12pt;font-weight:700'>%s</p>" % pdf.esc(
                    T(pages.DOC_BLOCKED) % T("، ").join(miss)), "")
            return pages.slip_html(month, xs[0], "", {"leave": (14, 3, 11), "loan_left": 1050.0, "prev_net": 3180.0, "code": "AX-7K2M-Q9TD"})
        if k == "payroll":
            return pages.payroll_html(month, xs, None, lv)
        if k == "attendance":
            return pages.attendance_month_html(month, xs)
        rows = [(i, n, d, h, o) for i, (n, d, h, o) in enumerate((("أحمد خالد", "07:52", "16:05", "8.2"), ("سارة محمود", "08:10", "16:00", "7.8"), ("محمد علي", "08:02", "17:30", "9.5")), 1)]
        return pdf.page("تقرير الحضور اليومي — معاينة", pdf.table(["م", "الموظف", "دخول", "خروج", "الساعات"], rows) + pdf.info([("التاريخ", "2026-12-11"), ("عدد الموظفين", "3")]))

    def _render(self):
        try:
            self.prev.setHtml(self.html())
        except Exception as e:
            self.prev.setPlainText(T("تعذّرت المعاينة: ") + str(e))

    def _export(self):
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getSaveFileName(self, T("حفظ المعاينة"), "معاينة التقرير.pdf", "PDF (*.pdf)")
        if path:
            pdf.write(path, self.html(), landscape=(self.which.currentData() in ("payroll", "attendance")))


class ContactUsPage(pages.Page):
    """اتصل بنا: ترويسة مركزية، بطاقتا هاتف وواتساب كبيرتان، وشريط بريد بلون التطبيق الأزرق."""
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "اتصل بنا", "الدعم الفني والتواصل مع مطوّر البرنامج")
        wrap = QFrame(); wrap.setObjectName("contactwrap"); wrap.setMaximumWidth(760)
        wrap.setStyleSheet("QFrame#contactwrap{background:#F5F9FF;border:1px solid #BFDBFE;border-radius:16px}")
        w = QVBoxLayout(wrap); w.setContentsMargins(28, 24, 28, 22); w.setSpacing(14)
        ic = QLabel(); ic.setPixmap(theme.lux("telegram", 40).pixmap(40, 40)); ic.setAlignment(Qt.AlignCenter); ic.setFixedSize(66, 66)
        ic.setStyleSheet("background:#2563EB;border-radius:33px"); w.addWidget(ic, 0, Qt.AlignHCenter)
        t = QLabel(T("نسعد بتواصلك")); t.setAlignment(Qt.AlignCenter); t.setStyleSheet("font-size:20pt;font-weight:800;color:#1E3A8A;background:transparent")
        st = QLabel(T("للدعم الفني وطلب الميزات الجديدة — يسعدنا تواصلك.")); st.setAlignment(Qt.AlignCenter); st.setStyleSheet("color:#475569;background:transparent")
        ln = QFrame(); ln.setFixedSize(70, 3); ln.setStyleSheet("background:#2563EB;border-radius:1px")
        w.addWidget(t); w.addWidget(st); w.addWidget(ln, 0, Qt.AlignHCenter)
        row = QHBoxLayout(); row.setSpacing(14)
        for ico, label, val, acts in (("device", T("اتصال مباشر"), CONTACT_PHONE, (("اتصال", "tel:" + CONTACT_PHONE), ("نسخ", None))),
                                      ("telegram", T("واتساب — رد سريع"), "+972 599 044 322", (("محادثة", "https://wa.me/" + CONTACT_WA),))):
            c = QFrame(); c.setStyleSheet("QFrame{background:#ffffff;border:1px solid #BFDBFE;border-radius:12px} QLabel{border:none;background:transparent}")
            cv = QVBoxLayout(c); cv.setContentsMargins(16, 16, 16, 14); cv.setSpacing(6)
            l = QLabel(); l.setPixmap(theme.lux(ico, 32).pixmap(32, 32)); l.setAlignment(Qt.AlignCenter); cv.addWidget(l)
            # 100.39.1: اللون بنمط الودجت مش جوّا النص — هيك بيتحوّل بالليلي (كان كحلي فوق كحلي)
            v = QLabel("<span style='font-size:15pt;font-weight:800'>%s</span>" % val); v.setTextFormat(Qt.RichText); v.setAlignment(Qt.AlignCenter); v.setStyleSheet("color:#1E3A8A")
            v.setLayoutDirection(Qt.LeftToRight); v.setTextInteractionFlags(Qt.TextSelectableByMouse); cv.addWidget(v)
            cap = QLabel(label); cap.setAlignment(Qt.AlignCenter); cap.setStyleSheet("color:#64748B"); cv.addWidget(cap)
            br = QHBoxLayout()
            for t_, url in acts:
                b = pages.btn(t_, (lambda u=url: QDesktopServices.openUrl(QUrl(u))) if url else (lambda v_=val: QApplication.clipboard().setText(v_))); br.addWidget(b)
            cv.addLayout(br); row.addWidget(c, 1)
        w.addLayout(row)
        mail = QFrame(); mail.setStyleSheet("QFrame{background:#2563EB;border-radius:12px} QLabel{background:transparent;color:#ffffff}")
        mh = QHBoxLayout(mail); mh.setContentsMargins(16, 12, 16, 12)
        ml = QLabel(); ml.setPixmap(theme.lux("telegram", 26).pixmap(26, 26)); mh.addWidget(ml)
        mv = QLabel("<span style='font-size:13pt;font-weight:700'>%s</span>" % CONTACT_MAIL); mv.setTextFormat(Qt.RichText); mv.setLayoutDirection(Qt.LeftToRight)
        mv.setTextInteractionFlags(Qt.TextSelectableByMouse); mh.addWidget(mv, 1)
        for t_, fn in (("نسخ", lambda: QApplication.clipboard().setText(CONTACT_MAIL)), ("إرسال", lambda: QDesktopServices.openUrl(QUrl("mailto:" + CONTACT_MAIL)))):
            mh.addWidget(pages.btn(t_, fn))
        w.addWidget(mail)
        # 100.39.1: كانت «&amp;» بتطلع حرفياً (النص عادي مش HTML). 100.51.0: التعليق كان بالع باقي السطر فالتذييل ما كان ينضاف
        foot = QLabel("Osama Zidan IT & Communication Technology"); foot.setAlignment(Qt.AlignCenter); foot.setStyleSheet("color:#94A3B8;background:transparent"); w.addWidget(foot)
        self.v.addWidget(wrap, 0, Qt.AlignHCenter); self.v.addStretch()
