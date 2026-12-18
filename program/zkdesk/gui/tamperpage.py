"""صفحة «كشف التلاعب» (100.10.1): بصمة عن زميل، تنقّل مستحيل بين جهازين، بصمات كثيرة غير منطقية."""
from datetime import date, timedelta
from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QDateEdit, QHBoxLayout, QLabel, QSpinBox, QWidget
from .. import anomalies
from .pages import Page, export_table, fill, hero_stat, icon_btn, make_table, run_bg, say, two_line
from ..i18n import T

LEVEL = {"high": "عالية", "medium": "متوسطة"}


class TamperPage(Page):
    H = ["الخطورة", "النوع", "الوقت", "الموظفون", "الجهاز", "التفاصيل"]
    PH = ["الموظفان", "مرات", "أيام التزامن", "نسبة التزامن", "الخطورة"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "كشف التلاعب بالبصمة", "أنماط مشبوهة من سجل البصمات: بصمة عن زميل، تنقّل مستحيل بين جهازين، وبصمات كثيرة غير منطقية، للمراجعة لا للحكم")
        from . import uikit
        self._head.setStyleSheet("QFrame#pagehead{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0F172A,stop:.55 #1E3A8A,stop:1 #B91C1C);border:none;border-radius:22px}")
        self.h_all, self.h_high, self.h_buddy, self.h_tele = (hero_stat(self, "حالات"), hero_stat(self, "عالية الخطورة"),
                                                              hero_stat(self, "بصمة عن زميل"), hero_stat(self, "تنقّل مستحيل"))
        from .app import FlowLayout                      # 100.35.4: الإعدادات بتلتف لسطر تاني على الشاشات الصغيرة
        bar = uikit.panel(); top_w = QWidget(); top = FlowLayout(top_w, hspacing=8, vspacing=6)
        self.d1, self.d2 = QDateEdit(QDate.currentDate().addDays(-6)), QDateEdit(QDate.currentDate())
        for d in (self.d1, self.d2):
            d.setCalendarPopup(True); d.setDisplayFormat("yyyy-MM-dd"); d.setLayoutDirection(Qt.LeftToRight); d.setMinimumHeight(36)
        top.addWidget(QLabel("من")); top.addWidget(self.d1); top.addWidget(QLabel("إلى")); top.addWidget(self.d2)
        c = anomalies.conf(repo)
        self.bs = self._spin(0, 120, c["buddy_sec"], " ث", "معطّل"); self.tm = self._spin(0, 60, c["teleport_min"], " د", "معطّل")
        self.mx = self._spin(0, 50, c["max_per_day"], " بصمة", "معطّل"); self.rp = self._spin(1, 30, c["pair_repeat"], " يوم", "")
        for lab, w in (("زميل خلال", self.bs), ("جهازين خلال", self.tm), ("أكثر من", self.mx), ("خطورة عالية إذا تكرر الزوج", self.rp)):
            l_ = QLabel(lab); l_.setStyleSheet("font-weight:800;color:#334155"); top.addWidget(l_); top.addWidget(w)
        top.addWidget(icon_btn("فحص", self.refresh, "shield", "#DC2626", "#B91C1C", perm="reports", primary=True))
        top.addWidget(icon_btn("تصدير", self.export, "download", "", "", perm="export"))
        bar.body.addWidget(top_w)
        r2 = QHBoxLayout(); self.alert = QCheckBox("تنبيه فوري على تيليجرام بالحالات عالية الخطورة بعد كل سحب تلقائي")
        self.alert.setChecked(repo.setting("tamper_alert", "1") == "1"); self.alert.toggled.connect(lambda v: self.repo.set_setting("tamper_alert", "1" if v else "0"))
        r2.addWidget(self.alert); r2.addStretch(); bar.body.addLayout(r2); self.v.addWidget(bar)
        cols = QHBoxLayout(); cols.setSpacing(14)
        p1 = uikit.panel("الحالات المكتشفة"); p1.title.setStyleSheet("font-size:15px;font-weight:900;color:#B91C1C")
        self.t = make_table(self.H); self.t.verticalHeader().setDefaultSectionSize(38); p1.body.addWidget(self.t, 1); cols.addWidget(p1, 3)
        p2 = uikit.panel("أزواج متكررة (بصمة عن زميل)"); p2.title.setStyleSheet("font-size:15px;font-weight:900;color:#7C2D12")
        self.pt = make_table(self.PH); p2.body.addWidget(self.pt, 1)
        self.pt.setHorizontalHeaderLabels([two_line(T(h)) for h in self.PH])   # 100.53.0: عناوين على سطرين بدل قصّها
        hint = QLabel("<b>كيف تقرأ النتائج؟</b><br>• <b>بصمة عن زميل</b>: موظفان يبصمان على نفس الجهاز بفارق ثوانٍ. مرة واحدة قد تكون طابوراً؛ "
                      "المهم «نسبة التزامن»: إذا تزامنا في أغلب الأيام التي حضرا فيها معاً فهو مؤشر قوي (التزامن العابر في الطوابير لا يُعرض).<br>• <b>تنقّل مستحيل</b>: نفس الموظف على جهازين بفارق دقائق، "
                      "قد يعني مشاركة الرمز أو البطاقة.<br>• <b>بصمات كثيرة</b>: عبث بالجهاز أو خلل فيه.<br>أجهزة «فتح الأبواب» والبصمات اليدوية لا تُفحص.")
        hint.setWordWrap(True); hint.setObjectName("hint"); p2.body.addWidget(hint); cols.addWidget(p2, 2)
        self.v.addLayout(cols, 1)
        self._t = QTimer(self); self._t.setSingleShot(True); self._t.setInterval(400); self._t.timeout.connect(self.refresh)
        for w in (self.bs, self.tm, self.mx, self.rp):
            w.valueChanged.connect(lambda *_: self._t.start())
        self._cases, self._pairs = [], []

    def _spin(self, lo, hi, val, suf, special):
        s = QSpinBox(); s.setRange(lo, hi); s.setValue(val); s.setSuffix(suf); s.setMinimumHeight(36); s.setAlignment(Qt.AlignCenter)
        if special:
            s.setSpecialValueText(special)
        return s

    def refresh(self):
        r = self.repo
        for k, w in (("buddy_sec", self.bs), ("teleport_min", self.tm), ("max_per_day", self.mx), ("pair_repeat", self.rp)):
            r.set_setting("tamper_" + k, w.value())
        a, b = self.d1.date().toPython(), self.d2.date().toPython()
        if b < a:
            a, b = b, a
        if (b - a).days > 92:
            a = b - timedelta(days=92)

        def done(res, err):
            if err:
                return say(self, "تعذّر الفحص: %s" % str(err)[:200], True)
            self._cases, self._pairs = res
            self.show_results()
        run_bg(self, lambda: anomalies.scan(r, a, b), done)

    def show_results(self):
        cs = self._cases
        rows = [(LEVEL[c["level"]], anomalies.KINDS[c["kind"]], c["ts"][:16] if c["kind"] != "excessive" else c["ts"][:10],
                 " و ".join(c["names"]), c["device"], c["detail"]) for c in cs]
        fill(self.t, rows)
        for i, c in enumerate(cs):
            it = self.t.item(i, 0)
            if it:
                it.setForeground(QColor("#B91C1C" if c["level"] == "high" else "#B45309"))
        fill(self.pt, [(" و ".join(p["names"]), p["times"], "%d من %d" % (p["days"], p["both"]), "%d%%" % (p["ratio"] * 100), LEVEL[p["level"]]) for p in self._pairs])
        self.h_all.big.setText(str(len(cs))); self.h_high.big.setText(str(sum(1 for c in cs if c["level"] == "high")))
        self.h_buddy.big.setText(str(len(self._pairs))); self.h_tele.big.setText(str(sum(1 for c in cs if c["kind"] == "teleport")))

    def export(self):
        rows = [(LEVEL[c["level"]], anomalies.KINDS[c["kind"]], c["ts"], " و ".join(c["names"]), c["device"], c["detail"]) for c in self._cases]
        export_table(self, "كشف التلاعب بالبصمة", self.H, rows, "tamper_%s" % date.today().isoformat())
