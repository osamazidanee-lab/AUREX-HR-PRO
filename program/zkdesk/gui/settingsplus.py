"""الإعدادات العامة (10.2): تصميم التقارير الفخم القابل للتخصيص + اتصل بنا."""
from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
                               QPushButton, QSpinBox, QTextBrowser, QVBoxLayout, QWidget)
from ..i18n import T
from . import pages, pdf, theme

CONTACT_PHONE, CONTACT_MAIL, CONTACT_WA = "0566000010", "osama.zidan@outlook.com", "970566000010"
FONTS = ("Segoe UI", "Tahoma", "Traditional Arabic", "Arial", "Times New Roman")


def swatch(th, w=132, h=92):
    """مصغّر لشكل القالب: رأس بلون القالب + خط ذهبي + جدول مخطط."""
    pm = QPixmap(w, h); pm.fill(QColor("white")); p = QPainter(pm)
    p.fillRect(0, 0, w, 20, QColor(th["band_bg"])); p.fillRect(0, 20, w, 3, QColor(th["rule"])); p.fillRect(w - 38, 7, 30, 6, QColor(th["band_fg"]))
    p.fillRect(8, 30, w - 16, 12, QColor(th["head_bg"]))
    for i in range(4):
        p.fillRect(8, 44 + i * 11, w - 16, 10, QColor(th["zebra"] if i % 2 else "#FFFFFF")); p.fillRect(8, 53 + i * 11, w - 16, 1, QColor(th["line"]))
    p.fillRect(0, h - 5, w, 3, QColor(th["rule"])); p.end(); return pm


class ReportDesignPage(pages.Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "تصميم التقارير", "اختر مظهراً فخماً لكل التقارير والقسائم والعقود، أو صمّم مظهرك الخاص — المعاينة مباشرة")
        body = QHBoxLayout(); self.v.addLayout(body, 1)
        left = QVBoxLayout(); body.addLayout(left, 0)
        self.lst = QListWidget(); self.lst.setViewMode(QListView.IconMode); self.lst.setIconSize(QSize(132, 92)); self.lst.setMovement(QListView.Static); self.lst.setSpacing(8)
        self.lst.setResizeMode(QListView.Adjust); self.lst.setMinimumWidth(330); self.lst.setMaximumWidth(380)
        for k, th in pdf.THEMES.items():
            it = QListWidgetItem(QIcon(swatch(th)), T(th["name"])); it.setData(Qt.UserRole, k); self.lst.addItem(it)
        cust = QListWidgetItem(QIcon(swatch(pdf.THEMES["royal"])), T("مخصّص — ألوانك أنت")); cust.setData(Qt.UserRole, "custom"); self.lst.addItem(cust)
        self.lst.currentItemChanged.connect(self._pick); left.addWidget(self.lst, 1)
        f = pages.rtl_form(QFormLayout())
        self.font = QComboBox(); self.font.addItems(FONTS); self.size = QSpinBox(); self.size.setRange(8, 14); self.footer = QLineEdit(); self.footer.setPlaceholderText(T("نص أسفل كل صفحة (فارغ = الافتراضي)"))
        self.logo = QCheckBox(T("إظهار شعار الشركة في رأس التقارير"))
        self.c1, self.c2 = QPushButton(T("اللون الأساسي")), QPushButton(T("لون التمييز (ذهبي...)"))
        self.c1.clicked.connect(lambda: self._color("report_primary", "#0B1F3A")); self.c2.clicked.connect(lambda: self._color("report_accent", "#B8892B"))
        for lbl, w in (("الخط", self.font), ("حجم الخط", self.size), ("تذييل الصفحة", self.footer), ("", self.logo), ("ألوان مخصّصة", self.c1), ("", self.c2)):
            f.addRow(T(lbl), w)
        left.addLayout(f)
        self.font.currentTextChanged.connect(self._save); self.size.valueChanged.connect(self._save); self.footer.editingFinished.connect(self._save); self.logo.toggled.connect(self._save)
        self.prev = QTextBrowser(); self.prev.setMinimumWidth(480); body.addWidget(self.prev, 1)
        self._loading = True; self.refresh(); self._loading = False; self._render()

    def refresh(self):
        self._loading = True
        cur = self.repo.setting("report_theme", "royal") or "royal"
        for i in range(self.lst.count()):
            if self.lst.item(i).data(Qt.UserRole) == cur:
                self.lst.setCurrentRow(i)
        self.font.setCurrentText(self.repo.setting("report_font", "Segoe UI") or "Segoe UI")
        try:
            self.size.setValue(int(self.repo.setting("report_size", "10") or 10))
        except ValueError:
            self.size.setValue(10)
        self.footer.setText(self.repo.setting("report_footer", "")); self.logo.setChecked(self.repo.setting("report_logo", "1") != "0")
        self._custom_ui(); self._loading = False

    def _custom_ui(self):
        on = (self.repo.setting("report_theme", "royal") == "custom")
        for b, k, d in ((self.c1, "report_primary", "#0B1F3A"), (self.c2, "report_accent", "#B8892B")):
            b.setEnabled(on); c = self.repo.setting(k, d) or d
            b.setStyleSheet("border-right:14px solid %s" % c)
        if on:
            self.lst.item(self.lst.count() - 1).setIcon(QIcon(swatch(dict(pdf.THEMES["royal"], **self._custom_th()))))

    def _custom_th(self):
        pdf.use_theme(self.repo); keep = {k: pdf.TH[k] for k in ("band_bg", "band_fg", "rule", "head_bg", "head_fg", "zebra", "line")}
        return keep

    def _pick(self, it, _old=None):
        if self._loading or not it or not self.need("backup"):
            return
        self.repo.set_setting("report_theme", it.data(Qt.UserRole)); self._custom_ui(); self._render()

    def _color(self, key, default):
        c = QColorDialog.getColor(QColor(self.repo.setting(key, default) or default), self, T("اختر اللون"))
        if c.isValid() and self.need("backup"):
            self.repo.set_setting(key, c.name().upper()); self._custom_ui(); self._render()

    def _save(self, *_):
        if self._loading or not self.need("backup"):
            return
        self.repo.set_setting("report_font", self.font.currentText()); self.repo.set_setting("report_size", self.size.value())
        self.repo.set_setting("report_footer", self.footer.text().strip()); self.repo.set_setting("report_logo", "1" if self.logo.isChecked() else "0"); self._render()

    def _render(self):
        rows = [(i, n, d, h, o) for i, (n, d, h, o) in enumerate((("أحمد خالد", "07:52", "16:05", "8.2"), ("سارة محمود", "08:10", "16:00", "7.8"), ("محمد علي", "08:02", "17:30", "9.5"), ("ليلى حسن", "—", "—", "0")), 1)]
        html = pdf.page("تقرير الحضور — معاينة", pdf.table(["م", "الموظف", "دخول", "خروج", "الساعات"], rows) + pdf.info([("الشهر", "2026-12"), ("عدد الموظفين", "4")]))
        self.prev.setHtml(html)


class ContactUsPage(pages.Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "اتصل بنا", "الدعم الفني والتواصل مع مطوّر البرنامج")
        card = QFrame(); card.setObjectName("card"); cv = QVBoxLayout(card); cv.setContentsMargins(26, 22, 26, 22); cv.setSpacing(14)
        title = QLabel("<span style='font-size:18pt;font-weight:700'>Osama Zidan IT &amp; Communication Technology</span>"); title.setTextFormat(Qt.RichText); cv.addWidget(title)
        cv.addWidget(QLabel(T("للدعم الفني والتطوير وطلب الميزات الجديدة — يسعدنا تواصلك.")))
        for ic, text, val, actions in (("device", T("الهاتف / واتساب"), CONTACT_PHONE, (("اتصال", "tel:" + CONTACT_PHONE), ("واتساب", "https://wa.me/" + CONTACT_WA))),
                                       ("telegram", T("البريد الإلكتروني"), CONTACT_MAIL, (("إرسال بريد", "mailto:" + CONTACT_MAIL),))):
            r = QHBoxLayout(); lab = QLabel(); lab.setPixmap(theme.lux(ic, 34).pixmap(34, 34)); r.addWidget(lab)
            col = QVBoxLayout(); col.setSpacing(0); col.addWidget(QLabel("<span style='color:#64748B'>%s</span>" % text)); v = QLabel("<span style='font-size:15pt;font-weight:700'>%s</span>" % val)
            v.setTextFormat(Qt.RichText); v.setLayoutDirection(Qt.LeftToRight); v.setTextInteractionFlags(Qt.TextSelectableByMouse); col.addWidget(v); r.addLayout(col, 1)
            r.addWidget(pages.btn("نسخ", lambda v_=val: QApplication.clipboard().setText(v_)))
            for t_, url in actions:
                r.addWidget(pages.btn(t_, lambda u=url: QDesktopServices.openUrl(QUrl(u))))
            cv.addLayout(r)
        self.v.addWidget(card); self.v.addStretch()
