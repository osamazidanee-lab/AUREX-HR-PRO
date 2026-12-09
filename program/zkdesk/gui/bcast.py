"""التعاميم والإشعارات: رسالة لجوالات الموظفين، وطلبات تصحيح البصمة وتبديل الوردية، وحدود الموقع."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QSpinBox, QTabWidget, QVBoxLayout, QWidget
from .. import phonebox
from ..i18n import T
from . import pages
from .pages import Page, fill, icon_btn, make_table, say


class BroadcastPage(Page):
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "التعاميم والإشعارات", "اكتب رسالة وأرسلها لجوالات الموظفين المربوطة بالبرنامج، وتابع من قرأها")
        self.win = win
        tabs = QTabWidget(); self.v.addWidget(tabs, 1)
        # ---------------- إرسال تعميم
        w = QWidget(); v = QVBoxLayout(w)
        self.text = QPlainTextEdit(); self.text.setPlaceholderText("نص التعميم (حتى 500 حرف)"); self.text.setFixedHeight(110)
        v.addWidget(QLabel("<b>نص الرسالة</b>")); v.addWidget(self.text)
        row = QHBoxLayout()
        self.scope = QComboBox(); self.scope.addItems([T("كل الموظفين"), T("قسم محدد"), T("موظف واحد")]); self.scope.currentIndexChanged.connect(self._scope)
        self.target = QComboBox(); self.target.setMinimumWidth(220); self.target.hide()
        self.sound = QCheckBox(T("مع صوت وإشعار")); self.sound.setChecked(True)
        row.addWidget(QLabel(T("إلى:"))); row.addWidget(self.scope); row.addWidget(self.target); row.addWidget(self.sound); row.addStretch(); v.addLayout(row)
        send = QHBoxLayout()
        send.addWidget(icon_btn("📡 إرسال داخل الشبكة (واي فاي المكتب)", lambda: self.send("lan"), "device", "", "", perm="automation", primary=True), 1)
        send.addWidget(icon_btn("🌐 إرسال خارج الشبكة (الإنترنت)", lambda: self.send("ext"), "device", "", "", perm="automation"), 1)
        v.addLayout(send)
        hint = QLabel(T("داخل الشبكة: يصل للجوالات المتصلة بواي فاي الشركة. خارج الشبكة: للجوالات المتصلة عبر الإنترنت. يستلمها الجوال خلال دقائق، ويظهر للموظف إشعار وصوت.")); hint.setObjectName("hint"); hint.setWordWrap(True); v.addWidget(hint)
        self.t = make_table(["التعميم", "الوقت", "المسار", "وصل/قرأ", "لم يقرأ"]); v.addWidget(self.t, 1)
        tabs.addTab(w, T("📣 التعاميم"))
        # ---------------- طلبات التصحيح والتبديل
        w2 = QWidget(); v2 = QVBoxLayout(w2)
        v2.addWidget(QLabel("<b>%s</b>" % T("طلبات تصحيح البصمة")))
        self.tf = make_table(["الموظف", "اليوم", "الوقت", "النوع", "السبب"]); v2.addWidget(self.tf, 1)
        r2 = QHBoxLayout(); r2.addWidget(icon_btn("اعتماد", lambda: self.decide_fix(True), "check", "", "", perm="automation")); r2.addWidget(icon_btn("رفض", lambda: self.decide_fix(False), "ban", "", "", perm="automation")); r2.addStretch(); v2.addLayout(r2)
        v2.addWidget(QLabel("<b>%s</b>" % T("طلبات تبديل الوردية")))
        self.ts = make_table(["الموظف", "مع", "اليوم", "ملاحظة"]); v2.addWidget(self.ts, 1)
        r3 = QHBoxLayout(); r3.addWidget(icon_btn("اعتماد", lambda: self.decide_swap(True), "check", "", "", perm="automation")); r3.addWidget(icon_btn("رفض", lambda: self.decide_swap(False), "ban", "", "", perm="automation")); r3.addStretch(); v2.addLayout(r3)
        note = QLabel(T("اعتماد التبديل يُسجَّل ويصل الموظف إشعاره، وتعديل جدول الدوام نفسه يبقى يدوياً من صفحة الجداول.")); note.setObjectName("hint"); note.setWordWrap(True); v2.addWidget(note)
        tabs.addTab(w2, T("🔁 طلبات الموظفين"))
        # ---------------- حدود الموقع
        w3 = QWidget(); f = QFormLayout(w3)
        self.mode = QComboBox(); self.mode.addItems([T("معطّل"), T("تحذير فقط (يُسجَّل بسجل التدقيق)"), T("منع التسجيل خارج النطاق")])
        self.mode.setCurrentIndex({"off": 0, "warn": 1, "block": 2}.get(repo.setting("geo_mode", "off"), 0))
        self.lat = QLineEdit(repo.setting("geo_lat", "")); self.lon = QLineEdit(repo.setting("geo_lon", "")); self.rad = QSpinBox(); self.rad.setRange(30, 5000); self.rad.setSuffix(" م")
        try:
            self.rad.setValue(int(float(repo.setting("geo_radius", "150") or 150)))
        except ValueError:
            self.rad.setValue(150)
        for e in (self.lat, self.lon):
            e.setLayoutDirection(Qt.LeftToRight)
        self.lat.setPlaceholderText("خط العرض مثال 31.5017"); self.lon.setPlaceholderText("خط الطول مثال 34.4668")
        f.addRow(T("وضع الموقع"), self.mode); f.addRow(T("خط العرض"), self.lat); f.addRow(T("خط الطول"), self.lon); f.addRow(T("نصف القطر"), self.rad)
        f.addRow(icon_btn("حفظ حدود الموقع", self.save_geo, "save", "", "", perm="automation", primary=True))
        g = QLabel(T("خذ الإحداثيات من خرائط جوجل: اضغط مطولاً على موقع الشركة ثم انسخ الرقمين. الموظف يحتاج تفعيل الموقع بجواله عند التسجيل.")); g.setObjectName("hint"); g.setWordWrap(True); f.addRow(g)
        tabs.addTab(w3, T("📍 حدود الموقع"))
        self.refresh()

    def _scope(self):
        i = self.scope.currentIndex(); self.target.clear(); self.target.setVisible(i > 0)
        if i == 1:
            for d in self.repo.departments():
                self.target.addItem(d.get("name_ar") or d.get("name") or str(d["id"]), str(d["id"]))
        elif i == 2:
            for e in self.repo.employees():
                self.target.addItem("%s — %s" % (e["code"], e["name"]), str(e["id"]))

    def send(self, via):
        i = self.scope.currentIndex()
        if i > 0 and self.target.currentData() is None:
            say(self, "اختر القسم أو الموظف", True); return
        try:
            phonebox.send_broadcast(self.repo, self.text.toPlainText(), via, ("all", "dept", "emp")[i], self.target.currentData() or "", self.sound.isChecked(), getattr(self, "username", ""))
        except ValueError as e:
            say(self, str(e), True); return
        self.text.clear(); self.refresh(); say(self, "أُرسل التعميم. يصل الجوالات خلال دقائق.")

    def save_geo(self):
        try:
            if self.mode.currentIndex():
                float(self.lat.text()); float(self.lon.text())
        except ValueError:
            say(self, "اكتب الإحداثيات كأرقام", True); return
        self.repo.set_setting("geo_mode", ("off", "warn", "block")[self.mode.currentIndex()]); self.repo.set_setting("geo_lat", self.lat.text().strip())
        self.repo.set_setting("geo_lon", self.lon.text().strip()); self.repo.set_setting("geo_radius", str(self.rad.value())); say(self, "حُفظت حدود الموقع")

    def refresh(self):
        emps = [e for e in self.repo.employees() if e.get("active")]
        via = {"lan": "داخل الشبكة", "ext": "خارج الشبكة", "both": "الكل"}
        fill(self.t, [(b["text"][:70], b["created"], via.get(b["via"], ""), "%d/%d" % (b["read"], b["total"]), "، ".join(b["unread"][:4]) + ("…" if len(b["unread"]) > 4 else "")) for b in phonebox.broadcast_report(self.repo, emps)])
        self.pf = phonebox.fixes(self.repo, "pending"); self.ps = phonebox.swaps(self.repo, "pending")
        fill(self.tf, [(x["name"], x["day"], x["t"], "دخول" if x["kind"] == "in" else "خروج", x["reason"]) for x in self.pf])
        fill(self.ts, [(x["name"], x["with"], x["day"], x["note"]) for x in self.ps])

    def _sel(self, table, items):
        r = table.currentRow()
        return items[r] if 0 <= r < len(items) else None

    def decide_fix(self, ok):
        x = self._sel(self.tf, self.pf)
        if not x:
            say(self, "اختر طلباً", True); return
        try:
            phonebox.decide_fix(self.repo, x["id"], ok, getattr(self, "username", "")); self.refresh()
        except ValueError as e:
            say(self, str(e), True)

    def decide_swap(self, ok):
        x = self._sel(self.ts, self.ps)
        if not x:
            say(self, "اختر طلباً", True); return
        try:
            phonebox.decide_swap(self.repo, x["id"], ok, getattr(self, "username", "")); self.refresh()
        except ValueError as e:
            say(self, str(e), True)
