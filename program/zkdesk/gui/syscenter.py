# -*- coding: utf-8 -*-
"""100.12.0 — مركز الإعدادات (زر ⚙ بالشريط العلوي)، فحص النظام وإصلاحه (🩺)، ولوحة SQL Server الواضحة
مع قفل إدارتها بكود المالك فقط (صادر من مدير التراخيص، مربوط برقم الجهاز، صالح 48 ساعة)."""
import json
import os

from PySide6.QtCore import QDate, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QLineEdit, QDateEdit, QDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton,
                               QScrollArea, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView)

from .. import health
from ..i18n import T
from . import theme
from .pages import Page, ask, dialog_header, fit_window, icon_btn, rtl_form, run_bg, say

STATUS_UI = {health.OK: ("✔ سليم", "#047857", "#DCFCE7"), health.WARN: ("⚠ تنبيه", "#B45309", "#FEF3C7"),
             health.BAD: ("✖ مشكلة", "#BE123C", "#FFE4E6"), health.INFO: ("ℹ معلومة", "#334155", "#F1F5F9")}


def _card(title="", sub=""):
    f = QFrame(); f.setObjectName("card"); v = QVBoxLayout(f); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(8)
    if title:
        t = QLabel(T(title)); t.setStyleSheet("font-size:15px;font-weight:900"); v.addWidget(t)
    if sub:
        s = QLabel(T(sub)); s.setObjectName("hint"); s.setWordWrap(True); v.addWidget(s)
    return f, v


def _chip(text, fg, bg):
    lb = QLabel(T(text)); lb.setAlignment(Qt.AlignCenter)
    lb.setStyleSheet("background:%s;color:%s;border-radius:9px;padding:3px 10px;font-weight:800" % (bg, fg))
    return lb


# ============================================================ المظهر
class _Swatch(QPushButton):
    """بطاقة لوحة ألوان: شريط ألوانها بالأعلى واسمها تحته، تُختار بالضغط."""
    def __init__(self, key, name, pal):
        super().__init__(); self.key = key; self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setFixedSize(156, 96)
        self.setObjectName("swatch"); self.setStyleSheet("QPushButton#swatch{border:none;background:transparent}"); self.set_pal(name, pal)

    def set_pal(self, name, pal):
        self.name, self.pal = T(name), pal; self.setToolTip(self.name); self.update()

    def paintEvent(self, e):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QPainter, QPainterPath, QPen
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3); on = self.isChecked()
        path = QPainterPath(); path.addRoundedRect(r, 16, 16)
        p.fillPath(path, QColor(theme.c("#FFFFFF")))
        p.save(); p.setClipPath(path)
        top = QRectF(r.x(), r.y(), r.width(), r.height() * 0.56); cols = (self.pal[3], self.pal[1], self.pal[2], self.pal[0])
        w = top.width() / 4.0
        for i, c in enumerate(reversed(cols)):
            p.fillRect(QRectF(top.x() + i * w, top.y(), w + 1, top.height()), QColor(c))
        p.restore()
        p.setPen(QPen(QColor(self.pal[2] if on else theme.c("#E2E8F0")), 3 if on else 1.4)); p.drawPath(path)
        f = p.font(); f.setBold(True); f.setPointSizeF(10.5); p.setFont(f); p.setPen(QColor(theme.ink("#0F172A")))
        p.drawText(QRectF(r.x(), r.y() + r.height() * 0.56, r.width(), r.height() * 0.44), Qt.AlignCenter, ("✔ " if on else "") + self.name)
        p.end()


class AppearancePanel(QWidget):
    def __init__(self, win, repo):
        super().__init__(); self.win, self.repo = win, repo
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(12)
        # الوضع
        c, cv = _card("وضع العرض", "يدوي: أنت تختار نهاري أو ليلي. تلقائي: يتبدّل البرنامج وحده حسب الوقت أو حسب إعداد ويندوز.")
        self.modes = QButtonGroup(self); row = QHBoxLayout()
        for key, text in (("light", "☀️ نهاري (يدوي)"), ("dark", "🌙 ليلي (يدوي)"), ("time", "🕒 تلقائي حسب الوقت"), ("system", "🖥 حسب ويندوز")):
            rb = QRadioButton(T(text)); rb.setProperty("k", key); self.modes.addButton(rb); row.addWidget(rb)
        row.addStretch(); cv.addLayout(row)
        tr = QHBoxLayout(); self.nf, self.nt = QSpinBox(), QSpinBox()
        for sp in (self.nf, self.nt):
            sp.setRange(0, 23); sp.setSuffix(":00")
        tr.addWidget(QLabel(T("الليلي من الساعة"))); tr.addWidget(self.nf); tr.addWidget(QLabel(T("إلى الساعة"))); tr.addWidget(self.nt); tr.addStretch(); cv.addLayout(tr)
        v.addWidget(c)
        # اللوحات
        c, cv = _card("ألوان البرنامج", "اختر تصميماً جاهزاً، أو «ألوانك» وعدّل اللون الأساسي والمميِّز والخلفية كما تحب. يتغيّر البرنامج فوراً.")
        grid = QGridLayout(); grid.setSpacing(10); self.sw = QButtonGroup(self); self.sw.setExclusive(True); self.cards = {}
        items = list(theme.PALETTES.items()) + [("custom", ("ألوانك", self._custom_pal()))]
        for i, (k, (name, pal)) in enumerate(items):
            b = _Swatch(k, name, pal); self.sw.addButton(b); self.cards[k] = b; grid.addWidget(b, i // 4, i % 4)
        cv.addLayout(grid)
        cr = QHBoxLayout(); self.pick = {}
        for k, lbl in (("ui_primary", "اللون الأساسي"), ("ui_accent", "اللون المميِّز"), ("ui_bg", "لون الخلفية")):
            b = QPushButton(T(lbl)); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _=False, kk=k: self._choose(kk)); self.pick[k] = b; cr.addWidget(b)
        cr.addStretch(); cv.addLayout(cr)
        self.rep = QCheckBox(T("القسائم والتقارير تطبع بنفس ألوان البرنامج")); cv.addWidget(self.rep)
        v.addWidget(c)
        br = QHBoxLayout()
        br.addWidget(icon_btn("تطبيق وحفظ", self.save, "save", "", "", primary=True))
        br.addWidget(icon_btn("رجوع للتصميم الافتراضي (ملكي ذهبي)", self.reset, "refresh", "", ""))
        br.addStretch(); v.addLayout(br); v.addStretch()
        self.load()
        self.sw.buttonClicked.connect(lambda *_: self.preview()); self.modes.buttonClicked.connect(lambda *_: self.preview())

    def _get(self, k, d=""):
        return self.repo.setting(k, d)

    def _custom_pal(self):
        return theme.custom_palette(self._get("ui_primary", "#1E3A8A") or "#1E3A8A", self._get("ui_accent", "#B45309") or "#B45309", self._get("ui_bg", "") or None)

    def _paint_picks(self):
        for k, b in self.pick.items():
            col = self._cust.get(k) or ""
            b.setStyleSheet("QPushButton{border:2px solid #CBD5E1;border-radius:10px;padding:6px 14px;font-weight:800;%s}" % (
                "background:%s;color:%s" % (col, "#FFFFFF" if QColor(col).lightness() < 140 else "#0F172A") if col else ""))

    def load(self):
        self._cust = {k: self._get(k, d) for k, d in (("ui_primary", "#1E3A8A"), ("ui_accent", "#B45309"), ("ui_bg", ""))}
        mode = self._get("theme_mode", "manual") or "manual"
        key = "dark" if mode == "manual" and self._get("dark_mode", "0") == "1" else ("light" if mode == "manual" else mode)
        for b in self.modes.buttons():
            b.setChecked(b.property("k") == key)
        self.nf.setValue(int(self._get("night_from", "18") or 18)); self.nt.setValue(int(self._get("night_to", "6") or 6))
        pk = self._get("ui_palette", "royal") or "royal"
        (self.cards.get(pk) or self.cards["royal"]).setChecked(True)
        self.rep.setChecked(self._get("report_theme", "aurex") in ("aurex", "app"))
        self._paint_picks()

    def _choose(self, k):
        cur = QColor(self._cust.get(k) or "#FFFFFF")
        c = QColorDialog.getColor(cur, self, T("اختر اللون"))
        if not c.isValid():
            return
        self._cust[k] = c.name().upper(); self._paint_picks()
        self.cards["custom"].set_pal("ألوانك", theme.custom_palette(self._cust["ui_primary"], self._cust["ui_accent"], self._cust["ui_bg"] or None))
        self.cards["custom"].setChecked(True); self.preview()

    def _sel(self):
        mode = next((b.property("k") for b in self.modes.buttons() if b.isChecked()), "light")
        pal = next((b.key for b in self.sw.buttons() if b.isChecked()), "royal")
        return mode, pal

    def _settings(self):
        mode, pal = self._sel()
        s = {"theme_mode": "manual" if mode in ("light", "dark") else mode, "ui_palette": pal, "night_from": str(self.nf.value()), "night_to": str(self.nt.value())}
        if mode in ("light", "dark"):
            s["dark_mode"] = "1" if mode == "dark" else "0"
        s.update({k: v for k, v in self._cust.items()})
        return s

    def preview(self):
        s = self._settings()
        get = lambda k, d="": s.get(k, self._get(k, d))
        theme.set_palette(*theme.palette_from_settings(get))
        if self.win:
            self.win.apply_appearance(theme.want_dark(get))

    def save(self):
        for k, val in self._settings().items():
            self.repo.set_setting(k, val)
        cur = self.repo.setting("report_theme", "aurex")
        if self.rep.isChecked():
            self.repo.set_setting("report_theme", "aurex")
        elif cur == "aurex":
            self.repo.set_setting("report_theme", "classic")
        self.preview()
        try:
            self.repo.audit(getattr(self.win, "user", {}).get("username", ""), "تغيير مظهر البرنامج: %s" % self._settings()["ui_palette"])
        except Exception:
            pass
        say(self, "تم حفظ المظهر وتطبيقه على كل البرنامج.", False, "المظهر")

    def reset(self):
        self._cust = {"ui_primary": "#1E3A8A", "ui_accent": "#B45309", "ui_bg": ""}
        self.cards["royal"].setChecked(True)
        for b in self.modes.buttons():
            b.setChecked(b.property("k") == "light")
        self._paint_picks(); self.preview()


# ============================================================ التنبيهات
class AlertsPanel(QWidget):
    def __init__(self, repo):
        super().__init__(); self.repo = repo
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        c, cv = _card("التنبيهات التلقائية", "البرنامج يفحص نفسه كل نصف ساعة بالخلفية، وأي مشكلة تظهر فوراً على زر 🩺 فحص النظام بالأعلى.")
        f = rtl_form(QFormLayout()); self.w = {}
        th = health.thresholds(lambda k, d="": repo.setting(k, d))
        for k, lbl, lo, hi, suf in (("alert_latency_ms", "نبّهني إذا بطؤ الاتصال بالقاعدة أكثر من", 50, 5000, " ms"),
                                    ("alert_db_pct", "نبّهني إذا امتلأت قاعدة البيانات أكثر من", 30, 99, " %"),
                                    ("alert_backup_days", "نبّهني إذا مرّ على آخر نسخة احتياطية", 1, 60, " يوم"),
                                    ("alert_audit_rows", "نبّهني إذا تجاوز سجل التدقيق", 10000, 50000000, " سجل")):
            sp = QSpinBox(); sp.setRange(lo, hi); sp.setValue(th[k]); sp.setSuffix(T(suf));
            if k == "alert_audit_rows":
                sp.setSingleStep(50000)
            self.w[k] = sp; f.addRow(T(lbl), sp)
        self.dev = QCheckBox(T("نبّهني إذا توقف جهاز بصمة عن الرد")); self.dev.setChecked(bool(th["alert_devices"])); f.addRow(self.dev)
        self.start = QCheckBox(T("افحص النظام عند فتح البرنامج")); self.start.setChecked(bool(th["alert_on_start"])); f.addRow(self.start)
        self.tg = QCheckBox(T("أرسل التنبيهات لتيليجرام المدير (من إعدادات «تقارير آلية»)")); self.tg.setChecked((repo.setting("alert_telegram", "1") or "1") == "1"); f.addRow(self.tg)
        cv.addLayout(f)
        cv.addWidget(icon_btn("حفظ التنبيهات", self.save, "save", "", "", primary=True), 0, Qt.AlignRight)
        v.addWidget(c); v.addStretch()

    def save(self):
        for k, sp in self.w.items():
            self.repo.set_setting(k, sp.value())
        self.repo.set_setting("alert_devices", "1" if self.dev.isChecked() else "0")
        self.repo.set_setting("alert_on_start", "1" if self.start.isChecked() else "0")
        self.repo.set_setting("alert_telegram", "1" if self.tg.isChecked() else "0")
        say(self, "تم حفظ إعدادات التنبيهات.", False, "التنبيهات")


# ============================================================ مركز الإعدادات (زر ⚙)
class SettingsCenter(QDialog):
    """زر الإعدادات لكل النظام: مكان واحد فيه كل الإعدادات، كل قسم يفتح صفحته أو لوحته."""
    SECTIONS = (("appearance", "🎨  المظهر والألوان"), ("prefs", "🧩  تفضيلات البرنامج"), ("company", "🏢  الشركة والتقارير"), ("alerts", "🔔  التنبيهات"),
                ("sql", "🗄  قاعدة البيانات SQL Server"), ("health", "🩺  الفحص والصيانة"), ("security", "🛡  المستخدمون والأمان"),
                ("devices", "🔌  الأجهزة والربط"), ("about", "ℹ️  عن البرنامج"))

    def __init__(self, win, repo, start="appearance"):
        super().__init__(win); self.win, self.repo = win, repo; self.setObjectName("settingscenter")
        self.setWindowTitle(T("الإعدادات")); fit_window(self, 1060, 720, margin=40, min_w=0, min_h=0)
        v = QVBoxLayout(self); v.setContentsMargins(14, 14, 14, 14)
        v.addWidget(dialog_header("مركز الإعدادات", "settings", "", "", "كل إعدادات AUREX HR PRO بمكان واحد"))
        h = QHBoxLayout(); v.addLayout(h, 1)
        self.nav = QListWidget(); self.nav.setFixedWidth(250); self.nav.setObjectName("setnav")
        self.nav.setStyleSheet("QListWidget#setnav{outline:0;border:1px solid #E2E8F0;border-radius:16px;padding:6px;font-size:14px;font-weight:800;background:#FFFFFF}"
                               "QListWidget#setnav::item{padding:11px 10px;border-radius:11px}"
                               "QListWidget#setnav::item:selected{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0F172A,stop:.6 #1E3A8A,stop:1 #B45309);color:#FFFFFF}")
        self.stack = QStackedWidget(); self.keys = []
        for k, t in self.SECTIONS:
            self.nav.addItem(QListWidgetItem(T(t))); self.keys.append(k)
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(self._build(k)); self.stack.addWidget(sc)
        h.addWidget(self.nav); h.addWidget(self.stack, 1)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(self.keys.index(start) if start in self.keys else 0)

    def _go(self, key):
        self.accept()
        if self.win:
            QTimer.singleShot(0, lambda: self.win.open(key))

    def _links(self, title, sub, links):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0)
        c, cv = _card(title, sub)
        g = QGridLayout(); g.setSpacing(10)
        from .app import SECTIONS
        for i, key in enumerate(links):
            if key not in SECTIONS:
                continue
            t, ic, _c1, _c2, _perm, s = SECTIONS[key]
            b = QPushButton("  %s\n  %s" % (T(t), T(s))); b.setIcon(theme.lux(ic, 30)); b.setIconSize(QSize(30, 30)); b.setMinimumHeight(62)
            b.setCursor(Qt.PointingHandCursor); b.setStyleSheet("text-align:right;font-weight:800;padding:8px 12px;border-radius:14px")
            if self.win and hasattr(self.win, "pages") and key not in self.win.pages:
                b.setEnabled(False); b.setToolTip(T("لا تملك صلاحية لهذا القسم"))
            b.clicked.connect(lambda _=False, k=key: self._go(k)); g.addWidget(b, i // 2, i % 2)
        cv.addLayout(g); v.addWidget(c); v.addStretch()
        return w

    def _build(self, k):
        if k == "prefs":
            return PrefsPanel(self.win, self.repo)
        if k == "appearance":
            return AppearancePanel(self.win, self.repo)
        if k == "alerts":
            return AlertsPanel(self.repo)
        if k == "company":
            return self._links("الشركة والتقارير", "اسم الشركة والشعار والعنوان تظهر على كل القسائم والتقارير. «تصميم التقارير» يحدد شكل الطباعة.",
                               ("company", "reportdesign", "rules", "contactus"))
        if k == "sql":
            return self._links("قاعدة البيانات", "معلومات SQL Server الكاملة، وإدارته (بكود المالك فقط)، وكلمة سر القاعدة والنسخ الاحتياطي.",
                               ("sqlserver", "dbsettings", "backup", "network"))
        if k == "health":
            return self._links("الفحص والصيانة", "فحص الشبكة والأجهزة وسرعة البرنامج وقاعدة البيانات، وإصلاح المشاكل بكبسة واحدة.",
                               ("health", "status", "update"))
        if k == "security":
            return self._links("المستخدمون والأمان", "الصلاحيات، سجل كل العمليات، والترخيص.", ("users", "audit", "license", "tamper"))
        if k == "devices":
            return self._links("الأجهزة والربط", "أجهزة البصمة، البوابات، تطبيق الجوال، والتقارير الآلية على تيليجرام.", ("devices", "doors", "mobile", "appctl", "auto", "bcast"))
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0)
        from .app import VERSION
        c, cv = _card("AUREX HR PRO", "الإصدار %s" % VERSION)
        try:
            from zkapp import license as lic
            mid = lic.machine_id()
        except Exception:
            mid = "—"
        for t in ("رقم هذا الجهاز: %s" % mid, "قاعدة البيانات: %s" % ("SQL Server" if self.repo.db.kind == "mssql" else "SQLite (مدمجة)"),
                  "تطوير: Osama Zidan IT & Communication Technology"):
            lb = QLabel(T(t)); lb.setTextInteractionFlags(Qt.TextSelectableByMouse); cv.addWidget(lb)
        v.addWidget(c); v.addWidget(self._links("المساعدة", "", ("guide", "help", "contactus"))); v.addStretch()
        return w


# ============================================================ فحص النظام وإصلاحه
class HealthPage(Page):
    """فحص اتصال الشبكة والأجهزة، سرعة البرنامج وقاعدة البيانات، وإصلاح كل المشاكل."""
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "فحص النظام والصيانة", "الشبكة، أجهزة البصمة، سرعة البرنامج، وقاعدة البيانات — مع إصلاح تلقائي")
        self.win, self.results, self._busy = win, [], False
        top = QHBoxLayout()
        sc, scv = _card(); sc.setFixedWidth(230)
        self.score = QLabel("—"); self.score.setAlignment(Qt.AlignCenter); self.score.setStyleSheet("font-size:44px;font-weight:900")
        self.score_t = QLabel(T("اضغط «افحص الآن»")); self.score_t.setAlignment(Qt.AlignCenter); self.score_t.setObjectName("hint")
        scv.addWidget(QLabel(T("صحة النظام")), 0, Qt.AlignCenter); scv.addWidget(self.score); scv.addWidget(self.score_t)
        top.addWidget(sc)
        ac, acv = _card("الإجراءات", "الفحص لا يغيّر شيئاً. «إصلاح كل المشاكل» ينشئ الفهارس، يرتّب القاعدة، يحدّث الإحصائيات، ويأخذ نسخة احتياطية عند الحاجة.")
        r = QHBoxLayout()
        self.b_scan = icon_btn("افحص الآن", self.scan, "refresh", "", "", primary=True)
        self.b_fix = icon_btn("إصلاح كل المشاكل", self.fix_all, "check", "", "", perm="dbsettings")
        self.b_arch = icon_btn("أرشفة البصمات القديمة…", self.archive, "download", "", "", perm="dbsettings")
        for b in (self.b_scan, self.b_fix, self.b_arch):
            r.addWidget(b)
        r.addStretch(); acv.addLayout(r)
        self.prog = QProgressBar(); self.prog.setRange(0, 0); self.prog.setFixedHeight(8); self.prog.setTextVisible(False); self.prog.hide(); acv.addWidget(self.prog)
        top.addWidget(ac, 1); self.v.addLayout(top)
        self.t = QTableWidget(0, 3); self.t.setHorizontalHeaderLabels([T("الفحص"), T("الحالة"), T("التفاصيل")])
        self.t.verticalHeader().hide(); self.t.setEditTriggers(QTableWidget.NoEditTriggers); self.t.setSelectionBehavior(QTableWidget.SelectRows)
        hh = self.t.horizontalHeader(); hh.setSectionResizeMode(0, QHeaderView.ResizeToContents); hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch); self.t.setMinimumHeight(420)
        self.v.addWidget(self.t, 1)
        self.log_box = QLabel(""); self.log_box.setObjectName("hint"); self.log_box.setWordWrap(True); self.v.addWidget(self.log_box)

    def refresh(self):
        if not self.results and not self._busy:
            QTimer.singleShot(200, self.scan)

    def _lag(self):
        return getattr(self.win, "ui_lag_ms", None) if self.win else None

    def scan(self):
        if self._busy:
            return
        self._busy = True; self.prog.show(); self.b_scan.setEnabled(False); self.score_t.setText(T("جارٍ الفحص…"))
        lag = self._lag()
        run_bg(self, lambda: health.run(self.repo, ui_lag_ms=lag), self._done)

    def _done(self, res, err):
        self._busy = False; self.prog.hide(); self.b_scan.setEnabled(True)
        if err:
            res = [{"key": "err", "group": "", "title": "الفحص", "status": health.BAD, "detail": str(err)[:200], "fix": ""}]
        self.results = res or []
        self.show_results()
        if self.win and hasattr(self.win, "set_health_alerts"):
            self.win.set_health_alerts([r["title"] for r in health.problems(self.results)])

    def show_results(self):
        res = self.results; self.t.setRowCount(0); grp = None
        for r in res:
            if r["group"] != grp:
                grp = r["group"]; i = self.t.rowCount(); self.t.insertRow(i)
                it = QTableWidgetItem("  " + T(grp)); f = it.font(); f.setBold(True); f.setPointSize(f.pointSize() + 1); it.setFont(f)
                it.setBackground(QColor(theme.c("#EEF2FF"))); self.t.setItem(i, 0, it); self.t.setSpan(i, 0, 1, 3)
            i = self.t.rowCount(); self.t.insertRow(i)
            self.t.setItem(i, 0, QTableWidgetItem(T(r["title"])))
            text, fg, bg = STATUS_UI[r["status"]]
            self.t.setCellWidget(i, 1, _chip(text, fg, bg))
            self.t.setItem(i, 2, QTableWidgetItem(T(r["detail"]) + ("   🔧" if r.get("fix") and r["status"] in (health.WARN, health.BAD) else "")))
        self.t.resizeRowsToContents()
        sc = health.score(res); n = len(health.problems(res))
        col = "#047857" if sc >= 85 else ("#B45309" if sc >= 60 else "#BE123C")
        self.score.setText("%d%%" % sc); self.score.setStyleSheet("font-size:44px;font-weight:900;color:%s" % col)
        self.score_t.setText(T("كل شيء سليم ✔") if not n else T("%d تنبيه — اضغط «إصلاح كل المشاكل»") % n)

    def fix_all(self):
        if not self.need("dbsettings") or self._busy:
            return
        keys = [r["fix"] for r in self.results if r.get("fix") and r["status"] in (health.WARN, health.BAD)] + ["indexes", "stats", "cache"]
        keys = [k for k in keys if k != "archive"]
        self._busy = True; self.prog.show(); self.b_fix.setEnabled(False)

        def bk():
            from .. import backup
            if not backup.auto_backup(self.repo, int(self.repo.num_setting("backup_keep", 10))):
                raise RuntimeError("لا توجد كلمة سر للنسخ الاحتياطي — خذ نسخة من «النسخ الاحتياطي»")

        def done(out, err):
            self._busy = False; self.prog.hide(); self.b_fix.setEnabled(True)
            if err:
                return say(self, "تعذّر الإصلاح: %s" % err, True, "الصيانة")
            self.log("صيانة النظام: %s" % "، ".join(t for t, _ in out))
            self.log_box.setText(T("آخر إصلاح: ") + " · ".join("%s (%s)" % (T(t), T(r)) for t, r in out))
            self.scan()
        run_bg(self, lambda: health.repair(self.repo, keys, bk), done)

    def archive(self):
        if not self.need("dbsettings"):
            return
        d = QDialog(self); d.setWindowTitle(T("أرشفة البصمات القديمة")); v = QVBoxLayout(d)
        v.addWidget(dialog_header("أرشفة البصمات القديمة", "download", "", "", "تخفّف القاعدة وتسرّعها — البصمات تُنقل لجدول أرشيف ولا تُحذف"))
        de = QDateEdit(QDate.currentDate().addYears(-2)); de.setCalendarPopup(True); de.setDisplayFormat("yyyy-MM-dd")
        f = rtl_form(QFormLayout()); f.addRow(T("أرشف البصمات الأقدم من"), de); v.addLayout(f)
        hint = QLabel(T("ننصح بنسخة احتياطية قبل الأرشفة. كشوف الأشهر المؤرشفة تحتاج إرجاع الأرشيف.")); hint.setObjectName("hint"); hint.setWordWrap(True); v.addWidget(hint)
        r = QHBoxLayout(); ok = QPushButton(T("أرشفة")); ok.setObjectName("primary"); no = QPushButton(T("إلغاء")); r.addStretch(); r.addWidget(no); r.addWidget(ok); v.addLayout(r)
        no.clicked.connect(d.reject); ok.clicked.connect(d.accept)
        if d.exec() != QDialog.Accepted:
            return
        day = de.date().toString("yyyy-MM-dd")
        if not ask(self, "أرشفة كل البصمات قبل %s؟" % day):
            return

        def done(n, err):
            if err:
                return say(self, "تعذّرت الأرشفة: %s" % err, True, "الأرشفة")
            self.log("أرشفة %d بصمة أقدم من %s" % (n, day)); say(self, "تمت أرشفة %d بصمة." % n, False, "الأرشفة"); self.scan()
        run_bg(self, lambda: health.archive_punches(self.repo.db, day), done)


# ============================================================ لوحة SQL Server
OWNER_KEY = "sql_owner_code"


def owner_until(repo, today=None):
    """إن كان كود المالك المحفوظ ما زال صالحاً: تاريخ انتهائه، وإلا None."""
    code = repo.setting(OWNER_KEY, "") or ""
    if not code:
        return None
    try:
        from zkapp import license as lic
        ok, _m, until = lic.verify_sqlcode(code, today=today)
    except Exception:
        return None
    return until if ok else None


class SqlServerPage(Page):
    """كل شيء عن SQL Server بشكل واضح: الحالة، الخادم، النسخة، الحجم وحدّه، الاتصالات، الأجهزة المتصلة.
    الإدارة (عدد الاتصالات، المهلات، الصيانة، تغيير الخادم) مقفلة بكود المالك فقط."""
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "SQL Server — قاعدة البيانات", "الحالة والمعلومات الكاملة · الإدارة بكود المالك فقط")
        self.win = win
        top = QHBoxLayout()
        st, stv = _card(); st.setFixedWidth(280)
        self.state = QLabel("…"); self.state.setAlignment(Qt.AlignCenter); self.state.setStyleSheet("font-size:20px;font-weight:900")
        self.state_s = QLabel(""); self.state_s.setAlignment(Qt.AlignCenter); self.state_s.setObjectName("hint"); self.state_s.setWordWrap(True)
        stv.addWidget(self.state); stv.addWidget(self.state_s)
        self.bar = QProgressBar(); self.bar.setRange(0, 1000); self.bar.setTextVisible(True); self.bar.setFixedHeight(22); stv.addWidget(self.bar)
        self.bar_t = QLabel(""); self.bar_t.setAlignment(Qt.AlignCenter); self.bar_t.setObjectName("hint"); self.bar_t.setWordWrap(True); stv.addWidget(self.bar_t)
        top.addWidget(st)
        ic, icv = _card("معلومات الخادم")
        g = QGridLayout(); g.setHorizontalSpacing(18); g.setVerticalSpacing(7); self.lbl = {}
        items = (("engine", "المحرّك"), ("edition", "النسخة"), ("version", "رقم الإصدار"), ("server", "اسم الخادم"), ("database", "قاعدة البيانات"),
                 ("where", "عنوان الاتصال"), ("latency", "زمن الاستجابة"), ("connections", "الجلسات المفتوحة"), ("pool", "مجمع الاتصالات"), ("rows", "البيانات"))
        for i, (k, t) in enumerate(items):
            r_, c_ = i % 5, (i // 5) * 2
            cap = QLabel(T(t)); cap.setObjectName("hint")
            lb = QLabel("—"); lb.setStyleSheet("font-weight:800"); lb.setTextInteractionFlags(Qt.TextSelectableByMouse); self.lbl[k] = lb
            g.addWidget(cap, r_, c_); g.addWidget(lb, r_, c_ + 1)
        g.setColumnStretch(1, 1); g.setColumnStretch(3, 1)
        icv.addLayout(g); top.addWidget(ic, 1)
        self.v.addLayout(top)
        cc, ccv = _card("أجهزة البرنامج المتصلة بهذا السيرفر")
        self.clients = QTableWidget(0, 5); self.clients.setHorizontalHeaderLabels([T("الجهاز"), T("الدور"), T("المستخدم"), T("الإصدار"), T("الحالة")])
        self.clients.verticalHeader().hide(); self.clients.setEditTriggers(QTableWidget.NoEditTriggers); self.clients.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.clients.setMinimumHeight(150); ccv.addWidget(self.clients); self.v.addWidget(cc)
        # ---- المالك
        oc, ocv = _card("🔐 إدارة SQL Server — خاصة بالمالك", "لا يمكن تغيير إعدادات SQL Server إلا بكود يصدره المالك من «مدير التراخيص» لهذا الجهاز بالذات، وصالح 48 ساعة.")
        try:
            from zkapp import license as lic
            self.mid = lic.machine_id()
        except Exception:
            self.mid = "—"
        mr = QHBoxLayout(); ml = QLabel(T("رقم هذا الجهاز:") + "  <b dir='ltr'>%s</b>" % self.mid); ml.setTextInteractionFlags(Qt.TextSelectableByMouse); mr.addWidget(ml)
        cp = QPushButton(T("نسخ")); cp.clicked.connect(lambda: QApplication.clipboard().setText(self.mid)); mr.addWidget(cp); mr.addStretch(); ocv.addLayout(mr)
        self.gate = QWidget(); gv = QVBoxLayout(self.gate); gv.setContentsMargins(0, 0, 0, 0)
        rr = QHBoxLayout()
        rr.addWidget(icon_btn("طلب الكود عبر تيليجرام", self.req_tg, "telegram", "", ""))
        rr.addWidget(icon_btn("طلب الكود بالبريد", self.req_mail, "telegram", "", ""))
        rr.addStretch(); gv.addLayout(rr)
        self.code = QPlainTextEdit(); self.code.setPlaceholderText(T("الصق كود المالك [ZK-SQL] أو الرسالة كاملة هنا")); self.code.setFixedHeight(80); gv.addWidget(self.code)
        gv.addWidget(icon_btn("فتح الإدارة بكود المالك", self.unlock, "key", "", "", primary=True), 0, Qt.AlignRight)
        ocv.addWidget(self.gate)
        self.admin = QWidget(); av = QVBoxLayout(self.admin); av.setContentsMargins(0, 0, 0, 0)
        self.until = QLabel(""); self.until.setStyleSheet("color:#047857;font-weight:800"); av.addWidget(self.until)
        af = rtl_form(QFormLayout()); self.pool, self.qto = QSpinBox(), QSpinBox()
        self.pool.setRange(2, 40); self.pool.setSuffix(T(" اتصال")); self.qto.setRange(5, 300); self.qto.setSuffix(T(" ثانية"))
        af.addRow(T("عدد الاتصالات المتوازية (أكثر = أسرع مع شاشات كثيرة)"), self.pool); af.addRow(T("مهلة الاستعلام قبل الإلغاء (يمنع التعليق)"), self.qto)
        av.addLayout(af)
        ar_ = QHBoxLayout()
        for text, fn, ic_ in (("حفظ (يُطبّق عند التشغيل التالي)", self.save_admin, "save"), ("اختبار الاتصال", self.test, "refresh"),
                              ("صيانة القاعدة الآن", self.maint, "check"), ("تغيير الخادم / الشبكة", lambda: self.win and self.win.open("network"), "db"),
                              ("قفل الإدارة", self.lock_admin, "lock")):
            ar_.addWidget(icon_btn(text, fn, ic_, "", "", primary=(ic_ == "save")))
        ar_.addStretch(); av.addLayout(ar_)
        ocv.addWidget(self.admin); self.admin.hide()
        self.v.addWidget(oc); self.v.addStretch()

    # ---- العرض
    def refresh(self):
        def work():
            info = health.server_info(self.repo.db)
            info["latency"] = health.latency_ms(self.repo.db, 3)
            info["rows"] = health.table_sizes(self.repo.db)
            from .. import netsys
            info["clients"] = netsys.clients(self.repo.db)
            return info
        run_bg(self, work, self._show)
        self._gate()

    def _conf(self):
        from .app import CONN_FILE
        try:
            return json.load(open(CONN_FILE, encoding="utf-8")), CONN_FILE
        except (OSError, ValueError, ImportError):
            return {}, None

    def _show(self, info, err):
        if err or not info:
            self.state.setText(T("✖ غير متصل")); self.state.setStyleSheet("font-size:20px;font-weight:900;color:#BE123C")
            self.state_s.setText(str(err)[:200] if err else ""); return
        sql = self.repo.db.kind == "mssql"
        self.state.setText(T("✔ متصل بـ SQL Server") if sql else T("✔ قاعدة مدمجة (SQLite)"))
        self.state.setStyleSheet("font-size:20px;font-weight:900;color:#047857")
        self.state_s.setText(T("الاتصال مشفّر ومجمّع (عدة اتصالات متوازية)") if sql else T("للشبكة والأجهزة الفرعية ثبّت SQL Server من «الشبكة والسيرفر»"))
        cfg, _ = self._conf()
        size, lim = info["size_mb"], info["limit_mb"]
        if lim:
            pct = size / lim; self.bar.setValue(int(pct * 1000)); self.bar.setFormat("%.0f%%" % (pct * 100))
            self.bar_t.setText(T("%s MB من %s MB — حد نسخة Express") % ("{:,.0f}".format(size), "{:,.0f}".format(lim)))
            col = "#16A34A" if pct < .65 else ("#D97706" if pct < .85 else "#DC2626")
        else:
            self.bar.setValue(0); self.bar.setFormat("%.1f MB" % size); self.bar_t.setText(T("بلا حد للحجم")); col = "#16A34A"
        self.bar.setStyleSheet("QProgressBar{border:1px solid #CBD5E1;border-radius:9px;text-align:center;font-weight:800}QProgressBar::chunk{background:%s;border-radius:8px}" % col)
        r = info["rows"]
        vals = {"engine": info["engine"], "edition": info["edition"] or "—", "version": info["version"] or "—", "server": info["server"] or "—",
                "database": info["database"] or (cfg.get("file") or "—"), "where": cfg.get("server") or cfg.get("file") or "—",
                "latency": "%.1f ms" % info["latency"], "connections": str(info["connections"] or "—"),
                "pool": ("%d اتصال · مهلة %s ث" % (info["pool"], cfg.get("timeout") or 20)) if info["pool"] else "—",
                "rows": "{:,} موظف · {:,} بصمة · {:,} سجل".format(max(0, r["employees"]), max(0, r["punches"]), max(0, r["audit"]))}
        for k, v in vals.items():
            self.lbl[k].setText(T(v))
        cl = info.get("clients") or []
        self.clients.setRowCount(len(cl))
        for i, c in enumerate(cl):
            for j, v in enumerate((c.get("host"), {"main": "رئيسي", "branch": "فرعي"}.get(c.get("role"), c.get("role") or ""), c.get("usr"), c.get("version"),
                                   "🟢 متصل الآن" if c.get("online") else "⚪ آخر ظهور %s" % str(c.get("last_seen") or "")[:16])):
                self.clients.setItem(i, j, QTableWidgetItem(T(str(v or ""))))

    # ---- كود المالك
    def _gate(self):
        until = owner_until(self.repo)
        self.gate.setVisible(until is None); self.admin.setVisible(until is not None)
        if until:
            cfg, _ = self._conf()
            self.until.setText(T("✔ الإدارة مفتوحة بكود المالك حتى نهاية %s") % until.isoformat())
            self.pool.setValue(int(cfg.get("pool") or 6)); self.qto.setValue(int(cfg.get("timeout") or 20))

    def req_tg(self):
        from zkapp import license as lic
        bot = lic.telegram_bot()
        if not bot:
            return say(self, "لم يُضبط بوت تيليجرام في هذه النسخة — استعمل البريد.", True, "تيليجرام")
        QDesktopServices.openUrl(QUrl("https://t.me/%s?start=sql%s" % (bot, self.mid.replace("-", ""))))

    def req_mail(self):
        from zkapp import license as lic, licformat as lf
        to = lic.owner_email()
        if not to:
            return say(self, "لم يُضبط بريد المالك في هذه النسخة.", True, "البريد")
        QDesktopServices.openUrl(QUrl(lf.mailto(to, "طلب كود إدارة SQL Server - AUREX HR PRO",
                                                "طلب كود إدارة SQL Server\nرقم الجهاز: %s\nالشركة: %s" % (self.mid, self.repo.setting("company_name", "")))))

    def unlock(self):
        from zkapp import license as lic
        text = self.code.toPlainText().strip() or QApplication.clipboard().text()
        ok, m, until = lic.verify_sqlcode(text)
        if not ok:
            self.log("محاولة فاشلة لفتح إدارة SQL Server"); return say(self, m, True, "كود المالك")
        self.repo.set_setting(OWNER_KEY, text); self.code.clear()
        self.log("فتح إدارة SQL Server بكود المالك (حتى %s)" % until); self._gate()

    def lock_admin(self):
        self.repo.set_setting(OWNER_KEY, ""); self.log("قفل إدارة SQL Server"); self._gate()

    def _owner(self):
        if owner_until(self.repo) is None:
            self._gate(); say(self, "انتهت صلاحية كود المالك — اطلب كوداً جديداً.", True, "SQL Server"); return False
        return True

    def save_admin(self):
        if not self._owner():
            return
        cfg, path = self._conf()
        if not path:
            return say(self, "تعذّر قراءة ملف الاتصال.", True, "SQL Server")
        cfg["pool"], cfg["timeout"] = self.pool.value(), self.qto.value()
        from .. import netsys
        netsys.write_conf(path, cfg)
        self.log("إدارة SQL Server: مجمع %d اتصال، مهلة %d ث" % (self.pool.value(), self.qto.value()))
        say(self, "تم الحفظ. يُطبّق عند تشغيل البرنامج التالي.", False, "SQL Server")

    def test(self):
        def done(ms, err):
            say(self, ("الاتصال سليم — %.1f ms" % ms) if not err else "فشل الاتصال: %s" % err, bool(err), "اختبار الاتصال")
        run_bg(self, lambda: health.latency_ms(self.repo.db, 5), done)

    def maint(self):
        if not self._owner():
            return

        def done(out, err):
            if err:
                return say(self, "تعذّرت الصيانة: %s" % err, True, "الصيانة")
            self.log("صيانة SQL Server بكود المالك"); say(self, "\n".join("✔ %s: %s" % (a, b) for a, b in out), False, "الصيانة"); self.refresh()
        run_bg(self, lambda: health.repair(self.repo, ["indexes", "defrag", "stats"]), done)


# ============================================================ 100.14.0: صفحات داخل «الإعدادات العامة»
# ============================================================ 100.14.0: تفضيلات البرنامج
UI_SCALES = ((90, "صغير 90%"), (100, "عادي 100%"), (110, "كبير 110%"), (125, "كبير جداً 125%"))
START_PAGES = (("home", "الرئيسية"), ("last", "آخر صفحة كانت مفتوحة"), ("reports", "الحضور والتقارير"), ("employees", "الموظفون"), ("payroll", "كشف الرواتب"), ("attsearch", "فهرس الحضور"))


def ui_scale_file():
    from zkapp.config import DATA_DIR
    return os.path.join(DATA_DIR, "ui_scale.txt")


def read_ui_scale():
    """حجم الواجهة يُقرأ من ملف (قبل فتح القاعدة) لأنه يجب ضبطه قبل إنشاء التطبيق."""
    try:
        with open(ui_scale_file(), encoding="utf-8") as f:
            v = int(f.read().strip())
        return v if 80 <= v <= 150 else 100
    except Exception:
        return 100


def write_ui_scale(v):
    try:
        os.makedirs(os.path.dirname(ui_scale_file()), exist_ok=True)
        with open(ui_scale_file(), "w", encoding="utf-8") as f:
            f.write(str(int(v)))
        return True
    except Exception:
        return False


class PrefsPanel(QWidget):
    """حجم الواجهة والخطوط، صفحة البداية، القفل التلقائي، الحركة بالخلفية، تأكيد الإغلاق، والعملة."""
    def __init__(self, win, repo):
        super().__init__(); self.win, self.repo = win, repo
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        c, cv = _card("تفضيلات البرنامج", "حجم الخطوط والواجهة، الصفحة التي تفتح أولاً، القفل التلقائي، والعملة.")
        f = QFormLayout(); f.setLabelAlignment(Qt.AlignRight); cv.addLayout(f)
        self.scale = QComboBox()
        for val, t in UI_SCALES:
            self.scale.addItem(T(t), val)
        self.scale.setCurrentIndex(max(0, [x for x, _ in UI_SCALES].index(read_ui_scale()) if read_ui_scale() in [x for x, _ in UI_SCALES] else 1))
        self.start = QComboBox()
        for k, t in START_PAGES:
            self.start.addItem(T(t), k)
        i = self.start.findData(repo.setting("start_page", "home") or "home"); self.start.setCurrentIndex(max(0, i))
        self.idle = QSpinBox(); self.idle.setRange(0, 240); self.idle.setSuffix(T(" دقيقة")); self.idle.setSpecialValueText(T("بدون قفل"))
        self.idle.setValue(int(repo.num_setting("idle_min", 15)))
        self.anim = QCheckBox(T("حركات الواجهة (أطفئها لوضع الأداء الفائق)")); self.anim.setChecked(repo.setting("bg_anim", "1") != "0")
        self.confirm = QCheckBox(T("اسأل قبل إغلاق البرنامج")); self.confirm.setChecked(repo.setting("confirm_exit", "1") != "0")
        self.cur = QLineEdit(repo.setting("currency_symbol", "") or ""); self.cur.setPlaceholderText("₪"); self.cur.setMaximumWidth(80)
        self.h12 = QCheckBox(T("الساعة بنظام 12 ساعة (ص / م)")); self.h12.setChecked(repo.setting("clock_12h", "0") == "1")
        self.bk = QCheckBox(T("نسخة احتياطية تلقائية عند إغلاق البرنامج")); self.bk.setChecked(repo.setting("auto_backup", "1") == "1")
        self.hs = QCheckBox(T("فحص النظام تلقائياً بعد فتح البرنامج")); self.hs.setChecked(repo.setting("alert_on_start", "1") == "1")
        from . import bgmode
        role = getattr(win, "net_role", "single") if win else "single"
        self.bgm = QCheckBox(T("يعمل بالخلفية دائماً ويبدأ مع تشغيل ويندوز (مهم للسيرفر)")); self.bgm.setChecked(bgmode.wanted(repo, role))
        self.bgm.setToolTip(T("إغلاق النافذة يخفيها لأيقونة بجانب الساعة، والسحب التلقائي وتيليجرام والجوال تبقى تعمل، والجهاز لا ينام."))
        for lbl, w in (("حجم الواجهة والخطوط", self.scale), ("الصفحة عند التشغيل", self.start), ("قفل تلقائي بعد عدم الاستعمال", self.idle),
                       ("", self.bgm), ("", self.anim), ("", self.confirm), ("", self.h12), ("", self.bk), ("", self.hs), ("رمز العملة", self.cur)):
            f.addRow(T(lbl), w)
        note = QLabel(T("حجم الواجهة يتطبّق بعد إعادة تشغيل البرنامج. باقي الإعدادات فوراً.")); note.setObjectName("hint"); note.setWordWrap(True); cv.addWidget(note)
        b = QPushButton(T("حفظ التفضيلات")); b.setObjectName("primary"); b.clicked.connect(self.save); cv.addWidget(b, 0, Qt.AlignLeft)
        v.addWidget(c); v.addStretch()

    def save(self):
        old = read_ui_scale(); new = self.scale.currentData()
        write_ui_scale(new)
        st = self.repo.set_setting
        st("start_page", self.start.currentData()); st("idle_min", self.idle.value()); st("bg_anim", "1" if self.anim.isChecked() else "0")
        st("confirm_exit", "1" if self.confirm.isChecked() else "0"); st("currency_symbol", self.cur.text().strip())
        st("clock_12h", "1" if self.h12.isChecked() else "0"); st("auto_backup", "1" if self.bk.isChecked() else "0")
        st("alert_on_start", "1" if self.hs.isChecked() else "0")
        st("run_bg", "1" if self.bgm.isChecked() else "0")
        if self.win is not None:
            try:
                if self.bgm.isChecked():
                    st("bg_user", self.win.user["username"]); self.win.enable_background()
                else:
                    self.win.disable_background()
            except Exception:
                pass
        if self.win:
            self.win.idle_min = self.idle.value(); self.win._remember_last = (self.start.currentData() == "last")
            ck = getattr(self.win, "clock", None)
            if ck is not None:
                ck.h12 = self.h12.isChecked(); ck.tick()
            bg = getattr(self.win, "bg", None)
            if bg is not None:
                bg.allow = self.anim.isChecked(); bg.set_theme("home" if getattr(self.win, "cur", "home") == "home" else "page")
        say(self, "تم حفظ التفضيلات." + (" أعد تشغيل البرنامج ليتغيّر حجم الواجهة." if new != old else ""), False, "التفضيلات")


class HomeSizePanel(QWidget):
    """100.27.0: حجم أيقونات الرئيسية وخطّها + حجم بطاقات لوحة الدوام المباشر. تلقائي حسب الشاشة أو يدوي، ويتطبّق فوراً.
    لكل منزلقة حد أدنى وأعلى، ورسالة تقول متى يصير الحجم أكبر من مساحة الشاشة."""
    def __init__(self, win, repo):
        super().__init__(); self.win, self.repo = win, repo
        from PySide6.QtWidgets import QSlider
        from . import uiscale as U
        self.U = U
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        c, cv = _card("حجم الأيقونات والخط", "كبّر أو صغّر أيقونات الشاشة الرئيسية وأسماءها. «تلقائي» يختار الحجم حسب شاشتك (لابتوب أو شاشة كبيرة).")
        self.auto = QCheckBox(T("تلقائي حسب حجم الشاشة")); self.auto.setChecked(U.is_auto(repo)); cv.addWidget(self.auto)
        f = QFormLayout(); f.setLabelAlignment(Qt.AlignRight); cv.addLayout(f)
        self.icon, self.font = QSlider(Qt.Horizontal), QSlider(Qt.Horizontal)
        self.icon.setRange(U.ICON_MIN, U.ICON_MAX); self.font.setRange(U.FONT_MIN, U.FONT_MAX)
        for sl in (self.icon, self.font):
            sl.setSingleStep(5); sl.setPageStep(10); sl.setTickInterval(10); sl.setTickPosition(QSlider.TicksBelow); sl.setMinimumWidth(260)
            sl.setInvertedAppearance(False)
        self.icon.setValue(U.icon_pct(repo)); self.font.setValue(U.font_pct(repo))
        self.icon_v, self.font_v = QLabel(), QLabel()
        for lbl, sl, val in (("حجم الأيقونة", self.icon, self.icon_v), ("حجم خط الأسماء", self.font, self.font_v)):
            r = QHBoxLayout(); r.addWidget(sl, 1); val.setMinimumWidth(48); val.setStyleSheet("font-weight:900"); r.addWidget(val); f.addRow(T(lbl), r)
        self.msg = QLabel(""); self.msg.setWordWrap(True); cv.addWidget(self.msg)
        self.live, self.wall = QComboBox(), QComboBox()
        for k, t in U.LIVE_SIZES:
            self.live.addItem(T(t), k); self.wall.addItem(T(t), k)
        self.live.setCurrentIndex(max(0, self.live.findData(repo.setting(U.LIVE_KEY, "normal") or "normal")))
        self.wall.setCurrentIndex(max(0, self.wall.findData(repo.setting(U.WALL_KEY, "compact") or "compact")))
        f2 = QFormLayout(); f2.setLabelAlignment(Qt.AlignRight); cv.addLayout(f2)
        f2.addRow(T("بطاقات لوحة الدوام المباشر"), self.live); f2.addRow(T("بطاقات «🖥 عرض» على كامل الشاشة"), self.wall)
        br = QHBoxLayout()
        rs = QPushButton(T("استعادة الحجم التلقائي")); rs.clicked.connect(self.reset); br.addWidget(rs); br.addStretch(); cv.addLayout(br)
        v.addWidget(c)
        self.auto.toggled.connect(self._changed); self.icon.valueChanged.connect(self._changed); self.font.valueChanged.connect(self._changed)
        self.live.currentIndexChanged.connect(self._live); self.wall.currentIndexChanged.connect(self._live)
        self._show()

    def _avail(self):
        sc = getattr(self.win, "home_scroll", None) if self.win is not None else None
        w = sc.viewport().width() if sc is not None and sc.viewport().width() > 300 else 0
        if not w:
            try:
                w = QApplication.primaryScreen().availableGeometry().width() - 60
            except Exception:
                w = 1300
        return w

    def _show(self):
        a = self.auto.isChecked()
        for sl in (self.icon, self.font):
            sl.setEnabled(not a)
        if a:
            self.icon.blockSignals(True); self.font.blockSignals(True)
            self.icon.setValue(round(100 * self.U.screen_factor())); self.font.setValue(round(100 * self.U.screen_factor()))
            self.icon.blockSignals(False); self.font.blockSignals(False)
        self.icon_v.setText("%d%%" % self.icon.value()); self.font_v.setText("%d%%" % self.font.value())
        ok, m = self.U.fits(self._avail(), self.icon.value(), self.font.value())
        at_max = self.icon.value() >= self.U.ICON_MAX or self.font.value() >= self.U.FONT_MAX
        if ok and at_max:
            m = "وصلت أقصى حجم مسموح — أكبر من هذا ما بزبط العرض."
        self.msg.setText(T(m))
        self.msg.setStyleSheet("color:%s;font-weight:800" % ("#B91C1C" if not ok else ("#B45309" if at_max else "#047857")))
        return ok

    def _changed(self, *_):
        ok = self._show()
        if not ok:                                   # لا نحفظ حجماً لا يناسب: نرجع لأكبر حجم مناسب
            best = self.U.max_icon_fit(self._avail(), self.font.value())
            self.icon.blockSignals(True); self.icon.setValue(best); self.icon.blockSignals(False); self._show()
            self.msg.setText(T("هذا أكبر حجم يناسب شاشتك — بعد هذا الحد ما بزبط العرض.")); self.msg.setStyleSheet("color:#B91C1C;font-weight:800")
        self.U.save(self.repo, self.icon.value(), self.font.value(), auto=self.auto.isChecked())
        if self.win is not None and hasattr(self.win, "apply_home_scale"):
            self.win.apply_home_scale()

    def _live(self, *_):
        self.repo.set_setting(self.U.LIVE_KEY, self.live.currentData()); self.repo.set_setting(self.U.WALL_KEY, self.wall.currentData())
        lp = (getattr(self.win, "pages", {}) or {}).get("liveboard") if self.win is not None else None
        if lp is not None and hasattr(lp, "grid"):
            lp.grid.set_size(self.live.currentData())

    def reset(self):
        self.auto.setChecked(True); self._changed()


class AppearancePage(Page):
    """المظهر والألوان + التنبيهات كصفحة ظاهرة بقائمة «الإعدادات العامة» (كانت فقط داخل زر ⚙)."""
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "المظهر والألوان", "يدوي أو تلقائي، 7 تصاميم جاهزة أو ألوانك الخاصة — يتطبّق فوراً")
        self.win = win
        self.v.addWidget(PrefsPanel(win, repo)); self.v.addWidget(HomeSizePanel(win, repo)); self.v.addWidget(AppearancePanel(win, repo)); self.v.addWidget(AlertsPanel(repo)); self.v.addStretch()


class SettingsHubPage(Page):
    """مركز الإعدادات كصفحة: كل أقسام الإعدادات ببطاقات (نفس محتوى زر ⚙ بالشريط العلوي)."""
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "مركز الإعدادات", "كل إعدادات AUREX HR PRO بمكان واحد")
        self.win = win
        hub = SettingsCenter.__new__(SettingsCenter)            # نعيد استعمال بناء البطاقات بلا فتح نافذة
        hub.win, hub.repo = win, repo
        hub.accept = lambda: None
        hub._go = lambda key: win.open(key) if win else None
        hub._links = lambda title, sub, links: SettingsCenter._links(hub, title, sub, links)
        for k, t in SettingsCenter.SECTIONS:
            if k in ("appearance", "prefs"):
                continue
            self.v.addWidget(SettingsCenter._build(hub, k))
        self.v.addStretch()


# ============================================================ 100.15.0: كود المالك قبل تحويل الجهاز إلى سيرفر SQL
class OwnerCodeDialog(QDialog):
    """تحويل نسخة البرنامج إلى سيرفر SQL Server لا يتم إلا بكود يصدره المالك لهذا الجهاز بالذات
    (يُطلب عبر تيليجرام أو البريد، صالح 48 ساعة). نفس كود [ZK-SQL] الذي يصدره «مدير التراخيص»."""
    def __init__(self, parent=None, repo=None, purpose="تحويل هذا الجهاز إلى سيرفر SQL Server"):
        super().__init__(parent); self.repo, self.until = repo, None
        self.setWindowTitle(T("كود المالك — SQL Server")); self.setMinimumWidth(520); self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self); v.setSpacing(8)
        t = QLabel(T("🔐 هذه العملية تحتاج كود المالك")); t.setStyleSheet("font-size:18px;font-weight:900"); v.addWidget(t)
        s = QLabel(T("%s لا يتم إلا بكود يصدره مالك البرنامج لهذا الجهاز بالذات. اطلبه عبر تيليجرام أو البريد، ثم الصقه هنا. الكود صالح 48 ساعة.") % T(purpose))
        s.setWordWrap(True); s.setObjectName("hint"); v.addWidget(s)
        try:
            from zkapp import license as lic
            self.mid = lic.machine_id()
        except Exception:
            self.mid = "—"
        mr = QHBoxLayout(); ml = QLabel(T("رقم هذا الجهاز:") + "  <b dir='ltr'>%s</b>" % self.mid); ml.setTextInteractionFlags(Qt.TextSelectableByMouse)
        mr.addWidget(ml); cp = QPushButton(T("نسخ")); cp.clicked.connect(lambda: QApplication.clipboard().setText(self.mid)); mr.addWidget(cp); mr.addStretch(); v.addLayout(mr)
        rr = QHBoxLayout()
        b1 = QPushButton(T("✈  طلب الكود عبر تيليجرام")); b1.clicked.connect(self.req_tg); rr.addWidget(b1)
        b2 = QPushButton(T("✉  طلب الكود بالبريد")); b2.clicked.connect(self.req_mail); rr.addWidget(b2); rr.addStretch(); v.addLayout(rr)
        self.code = QPlainTextEdit(); self.code.setPlaceholderText(T("الصق كود المالك [ZK-SQL] أو الرسالة كاملة هنا")); self.code.setFixedHeight(84); v.addWidget(self.code)
        self.msg = QLabel(""); self.msg.setStyleSheet("color:#B91C1C;font-weight:700"); self.msg.setWordWrap(True); v.addWidget(self.msg)
        br = QHBoxLayout(); br.addStretch()
        ok = QPushButton(T("تأكيد الكود والمتابعة")); ok.setObjectName("primary"); ok.clicked.connect(self.check); br.addWidget(ok)
        no = QPushButton(T("إلغاء")); no.clicked.connect(self.reject); br.addWidget(no); v.addLayout(br)

    def _company(self):
        try:
            return self.repo.setting("company_name", "") if self.repo else ""
        except Exception:
            return ""

    def req_tg(self):
        from zkapp import license as lic
        bot = lic.telegram_bot()
        if not bot:
            self.msg.setText(T("لم يُضبط بوت تيليجرام في هذه النسخة — استعمل البريد.")); return
        QDesktopServices.openUrl(QUrl("https://t.me/%s?start=sql%s" % (bot, self.mid.replace("-", ""))))

    def req_mail(self):
        from zkapp import license as lic, licformat as lf
        to = lic.owner_email()
        if not to:
            self.msg.setText(T("لم يُضبط بريد المالك في هذه النسخة.")); return
        QDesktopServices.openUrl(QUrl(lf.mailto(to, "طلب كود تحويل إلى سيرفر SQL Server - AUREX HR PRO",
                                                "طلب كود تحويل الجهاز إلى سيرفر SQL Server\nرقم الجهاز: %s\nالشركة: %s" % (self.mid, self._company()))))

    def check(self):
        from zkapp import license as lic
        text = self.code.toPlainText().strip() or QApplication.clipboard().text()
        ok, m, until = lic.verify_sqlcode(text)
        if not ok:
            self.msg.setText(T(m))
            try:
                from .. import protect
                protect.record_incident("كود مالك SQL خاطئ عند محاولة التحويل إلى سيرفر")
            except Exception:
                pass
            return
        self.until = until
        if self.repo is not None:
            try:
                self.repo.set_setting(OWNER_KEY, text)
            except Exception:
                pass
        self.accept()


def require_owner_code(parent=None, repo=None, purpose="تحويل هذا الجهاز إلى سيرفر SQL Server"):
    """True إن وُجد كود مالك صالح محفوظ، أو أدخله المستخدم الآن. غير ذلك False (العملية تُلغى)."""
    if repo is not None and owner_until(repo) is not None:
        return True
    return OwnerCodeDialog(parent, repo, purpose).exec() == QDialog.Accepted
