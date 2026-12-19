"""صفحات النظام: النسخ الاحتياطي والإعدادات، دليل الاستخدام، الساعة، وحوارات النسخ/الاسترجاع."""
import json, os
from datetime import datetime
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QGridLayout, QStackedWidget, QCheckBox, QFileDialog, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QTextBrowser, QSizePolicy, QTableWidgetItem, QVBoxLayout, QWidget)
from .. import backup, dbpass, selfupdate
from . import guide
from . import pages
from . import fonts, theme
from .pages import Page, btn, hero_stat, fill, icon_btn, make_table, rtl_form, run_bg, say
from ..i18n import T

AR_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
AR_MON = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def ask_password(parent, title, label):
    pw, ok = QInputDialog.getText(parent, title, label, QLineEdit.Password)
    return pw if ok else None


def do_backup(parent, repo, tables=None, label="all", user=""):
    pw = repo.backup_pw()
    if not pw:
        pw = ask_password(parent, "نسخة احتياطية", "كلمة سر النسخة الاحتياطية:")
        if not pw:
            return None
    name = backup.default_name(label)
    path = os.path.join(backup.backup_dir(), name)
    if not pages.SYNC:
        path, _ = QFileDialog.getSaveFileName(parent, "حفظ النسخة الاحتياطية", path, "نسخة احتياطية (*.zkbak)")
        if not path:
            return None
    backup.write_file(path, backup.make(repo, pw, tables, admin=_is_admin(repo, user)))     # تُبنى أولاً ثم كتابة ذرّية · 100.42.0: الكاميرات لمدير النظام بس
    try:
        repo.audit(user, "نسخة احتياطية: %s" % label)
    except Exception:
        pass
    say(parent, "تم حفظ النسخة الاحتياطية المشفّرة:\n%s" % path, False, "نسخ احتياطي")
    return path


def _is_admin(repo, username):
    """100.29.2: هل المستخدم الحالي مدير نظام؟ (من القاعدة نفسها، لا من الواجهة)"""
    from .. import perms
    try:
        r = repo.db.one("SELECT role, perms FROM users WHERE username=? AND active=1", (str(username or "").strip().lower(),))
        return bool(r) and "*" in perms.parse(dict(r))
    except Exception:
        return False


def do_restore(parent, repo, tables=None, label="الكل", user="", path=None, pw=None):
    """يرجع عدد الصفوف المستعادة أو None. الاسترجاع يستبدل بيانات الجداول المختارة."""
    if path is None:
        path, _ = QFileDialog.getOpenFileName(parent, "اختر ملف النسخة الاحتياطية", backup.backup_dir(), "نسخة احتياطية (*.zkbak)")
        if not path:
            return None
    pw = pw if pw is not None else ask_password(parent, "استرجاع", "كلمة سر هذه النسخة الاحتياطية:")
    if not pw:
        return None
    try:
        n = backup.restore(repo, open(path, "rb").read(), pw, tables, admin=_is_admin(repo, user))
    except backup.BackupError as e:
        say(parent, str(e), True, "استرجاع"); return None
    try:
        repo.audit(user, "استرجاع نسخة احتياطية (%s): %d سجل" % (label, n))
    except Exception:
        pass
    say(parent, "تم استرجاع %d سجل (%s)." % (n, label), False, "استرجاع")
    return n


class BackupMenu(QPushButton):
    """زر «💾 نسخة» في الشريط العلوي: نسخ/استرجاع للقسم الحالي أو لكل البرنامج."""
    def __init__(self, win):
        super().__init__("  نسخة"); self.win = win; self.setObjectName("bk")
        self.setToolTip("نسخ احتياطي واسترجاع (مشفّر بكلمة سر)")
        self.clicked.connect(self.popup)

    def popup(self, anchor=None):
        w = self.win; anchor = anchor or self
        if not w.can("backup"):
            return say(w, "ليس لديك صلاحية النسخ الاحتياطي.", True, "صلاحيات")
        m = QMenu(self); key = w.cur
        sec = backup.SECTIONS.get(key)
        if sec:
            title = w.section_title(key)
            m.addAction("نسخ احتياطي لقسم «%s»" % title, lambda: do_backup(w, w.repo, sec, key, w.user["username"]))
            m.addAction("استرجاع قسم «%s»" % title, lambda: self.restore(sec, title))
            m.addSeparator()
        m.addAction("نسخة احتياطية كاملة لكل البرنامج", lambda: do_backup(w, w.repo, None, "all", w.user["username"]))
        m.addAction("استرجاع نسخة كاملة", lambda: self.restore(None, "الكل"))
        m.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))

    def restore(self, tables, label):
        w = self.win
        n = do_restore(w, w.repo, tables, label, w.user["username"])
        if n is not None:
            w.after_restore(tables)


class BackupPage(Page):
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "النسخ الاحتياطي", "نسخ مشفّر بكلمة سر، استرجاع، ومجلد النسخ")
        self.win = win
        r = QHBoxLayout()
        for text, fn, ic, c1, c2 in (
                ("نسخة احتياطية كاملة الآن", self.full, "save", "#2563EB", "#2563EB"),
                ("استرجاع من ملف", self.restore, "refresh", "#0ea5e9", "#2563EB"),
                ("تغيير كلمة سر النسخ", self.change_bk, "key", "#f59e0b", "#2563EB"),
                ("تغيير كلمة سر قاعدة البيانات", self.change_db, "lock", "#55636F", "#1B3D5C")):
            r.addWidget(icon_btn(text, fn, ic, c1, c2, perm="backup"))
        r.addStretch(); self.v.addLayout(r)
        # 100.53.0: «نسخة عند الإغلاق» و«القفل التلقائي» مكانهم الوحيد «الإعدادات ‹ التشغيل والقفل» (كانوا مكررين هون)
        fc = QFrame(); fc.setObjectName("card"); gc = rtl_form(QFormLayout(fc))
        self.dirlbl = QLabel(); self.dirlbl.setObjectName("hint"); self.dirlbl.setWordWrap(True)
        rr = QHBoxLayout()
        chb = icon_btn("تغيير مجلد النسخ…", self.change_dir, "edit", "#f59e0b", "#ca8a04", perm="backup")
        defb = icon_btn("الافتراضي", self.default_dir, "refresh", "#55636F", "#1B3D5C", perm="backup")
        rr.addWidget(chb); rr.addWidget(defb); rr.addStretch()
        gc.addRow("مجلد النسخ الاحتياطي الحالي", self.dirlbl); gc.addRow(rr)
        self.cloudhint = QLabel("اربط هذا المجلد بمجلد Google Drive أو OneDrive المتزامن على جهازك لرفع النسخ المشفّرة للسحابة تلقائياً، دون أي حساب إضافي في البرنامج."); self.cloudhint.setObjectName("hint"); self.cloudhint.setWordWrap(True)
        gc.addRow(self.cloudhint); self.v.addWidget(fc)
        self.v.addWidget(QLabel("النسخ المحفوظة في مجلد النسخ (انقر مرتين للاسترجاع):"))
        self.lst = QListWidget(); self.lst.itemDoubleClicked.connect(self.pick); self.v.addWidget(self.lst, 1)
        self.where = QLabel(); self.where.setObjectName("hint"); self.v.addWidget(self.where)

    def change_dir(self):
        if not self.need("backup"):
            return
        d = QFileDialog.getExistingDirectory(self, "اختر مجلد النسخ الاحتياطي (يُفضَّل مجلد Google Drive/OneDrive المتزامن)", backup.backup_dir())
        if not d:
            return
        ok, err = backup.set_backup_dir(d)
        if not ok:
            return say(self, "تعذّر الكتابة في هذا المجلد:\n%s" % err, True, "مجلد النسخ")
        self.log("تغيير مجلد النسخ الاحتياطي إلى: %s" % d); self.refresh()
        extra = " هذا المجلد يبدو متزامناً مع خدمة سحابية، فستُرفع النسخ تلقائياً." if backup.is_cloud_synced(d) else " لاحظ: هذا المجلد لا يبدو مجلد سحابة متزامناً؛ تأكد أنه كذلك إن كنت تريد نسخاً سحابية."
        say(self, "تم تغيير مجلد النسخ.\n" + d + extra, False, "مجلد النسخ")

    def default_dir(self):
        if not self.need("backup"):
            return
        ok, err = backup.set_backup_dir(backup.default_backup_dir())
        if ok:
            self.log("إرجاع مجلد النسخ الاحتياطي للافتراضي"); self.refresh()

    def refresh(self):
        self.lst.clear(); self.paths = []
        for name, ts, kb, fp in backup.list_backups():
            self.lst.addItem("%s     %s     %d KB" % (name, ts, kb)); self.paths.append(fp)
        self.where.setText(T("المجلد: ") + backup.backup_dir())
        d = backup.backup_dir()
        self.dirlbl.setText(d + ("   (مجلد سحابة متزامن)" if backup.is_cloud_synced(d) else ""))

    def full(self):
        if self.need("backup"):
            do_backup(self, self.repo, None, "all", self.username); self.refresh()

    def restore(self, path=None):
        if not self.need("backup"):
            return
        n = do_restore(self, self.repo, None, "الكل", self.username, path if isinstance(path, str) else None)
        if n is not None and self.win:
            self.win.after_restore(None)

    def pick(self, item):
        self.restore(self.paths[self.lst.row(item)])

    def change_bk(self):
        if not self.need("backup"):
            return
        cur = ask_password(self, "كلمة سر النسخ", "كلمة المرور الحالية:")
        if cur is None:
            return
        if cur != self.repo.backup_pw():
            return say(self, "كلمة المرور الحالية غير صحيحة.", True, "نسخ")
        from .. import backup as _bk
        new = ask_password(self, "كلمة سر النسخ", "كلمة المرور الجديدة (%d أحرف على الأقل). النسخ القديمة تبقى بكلمتها القديمة:" % _bk.MIN_PW)
        if not new:
            return
        if _bk.pw_error(new):                                  # 100.30.1 (R3): كانت ترجع بصمت عند كلمة قصيرة
            return say(self, _bk.pw_error(new), True, "نسخ")
        self.repo.set_backup_pw(new); self.log("تغيير كلمة سر النسخ الاحتياطي"); say(self, "تم التغيير.", False, "نسخ")

    def change_db(self):
        if not self.need("backup"):
            return
        from .app import DBKEY_FILE
        old = ask_password(self, "قاعدة البيانات", "كلمة سر قاعدة البيانات الحالية:")
        if not old:
            return
        new = ask_password(self, "قاعدة البيانات", "كلمة المرور الجديدة (%d أحرف على الأقل):" % dbpass.MIN_LEN)
        if not new:
            return
        try:
            dbpass.change(DBKEY_FILE, old, new)
        except Exception as e:
            return say(self, "تعذّر التغيير: %s" % (str(e) if isinstance(e, ValueError) else "كلمة المرور الحالية غير صحيحة"), True, "قاعدة البيانات")
        self.log("تغيير كلمة سر قاعدة البيانات"); say(self, "تم تغيير كلمة سر قاعدة البيانات. ستُطلب الجديدة عند الفتح القادم.", False, "قاعدة البيانات")


class GuidePage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "دليل الاستخدام", "شرح كل أقسام البرنامج خطوة بخطوة")
        h = QHBoxLayout(); self.lst = QListWidget(); self.lst.setObjectName("side"); self.lst.setFixedWidth(270)
        self.lst.setWordWrap(True); self.lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)          # 100.53.0: العناوين الطويلة بسطرين بدل شريط أفقي
        self.tb = QTextBrowser(); self.tb.setOpenExternalLinks(True)
        self.tb.document().setDefaultStyleSheet("h2{color:#13244F;margin-top:14px;margin-bottom:6px} li{margin-bottom:7px} p{margin-bottom:8px}")
        self.tb.document().setDocumentMargin(18)
        self.topics = guide.topics()                                     # 100.53.0: الدليل بلغة الواجهة
        for t, _ in self.topics:
            self.lst.addItem(t)
        self.lst.currentRowChanged.connect(self.show_topic); h.addWidget(self.lst); h.addWidget(self.tb, 1)
        top = QHBoxLayout(); top.addStretch(1)                              # 101.0.0: إعادة الجولة التعريفية
        top.addWidget(icon_btn("جولة تعريفية", self.replay_tour, "check", "#2563EB", "#1E3A8A", "إعادة عرض الجولة التعريفية"))
        self.v.addLayout(top); self.v.addLayout(h, 1)
        self.lst.setCurrentRow(0)

    def replay_tour(self):
        from . import tour
        tour.TourDialog(self.window(), None, "").exec()

    def show_topic(self, i):
        if 0 <= i < len(self.topics):
            from ..i18n import get_lang
            d = "ltr" if get_lang() == "en" else "rtl"
            self.tb.setHtml("<body dir='%s' style='font-size:11pt;line-height:150%%'>%s</body>" % (d, self.topics[i][1]))


class AutoPage(Page):
    """التقارير الآلية على تيليجرام (جداول يومي/أسبوعي) + السحب التلقائي من الأجهزة."""
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "التقارير الآلية والسحب التلقائي", "تقرير حضور بجدول على تيليجرام + سحب البصمات تلقائياً + تنبيه انقطاع الجهاز")
        from PySide6.QtWidgets import QComboBox, QTimeEdit
        from PySide6.QtCore import QTime
        from . import uikit
        self.uk = uikit
        self._head.setStyleSheet("QFrame#pagehead{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0F172A,stop:.55 #1E3A8A,stop:1 #B45309);border:none;border-radius:20px}"
                                 "QPushButton#herobtn2{background:#fff;color:#1E3A8A;border:none;border-radius:12px;padding:0 16px;font-weight:900}")
        self.h_next, self.h_devs, self.h_every = hero_stat(self, "للسحب التالي", "—"), hero_stat(self, "جهاز مربوط", "0"), hero_stat(self, "السحب كل", "—")
        sv = QPushButton(T("حفظ كل الإعدادات")); sv.setObjectName("herobtn2"); sv.setMinimumHeight(38); sv.setProperty("perm", "automation"); sv.clicked.connect(self.save); self._head.layout().addWidget(sv)
        tabs = uikit.panel(margins=(8, 8, 8, 8)); th, self._tabs = uikit.seg_row([(i, t) for i, t in enumerate(("السحب من الأجهزة", "حالات البصمة", "التقارير المجدولة", "التنبيهات الفورية", "البوت والأوامر", "سجل الإرسال"))], 0, self._tab, self)
        tabs.body.addLayout(th); self.v.addWidget(tabs)
        for b_ in self._tabs.values():
            b_.setMinimumHeight(44)
        self.stack = QStackedWidget(); self.v.addWidget(self.stack, 1)
        # ---- 1) السحب من الأجهزة
        p1 = QWidget(); h1 = QHBoxLayout(p1); h1.setContentsMargins(0, 0, 0, 0); h1.setSpacing(14)
        dv = uikit.panel("السحب لكل جهاز"); dv.title.setStyleSheet("font-size:15px;font-weight:900;color:#075985")
        self.dev_t = make_table(["الجهاز", "النوع", "يُسحب كل", "آخر سحب", "التالي", "آخر نتيجة", ""]); self.dev_t.verticalHeader().setDefaultSectionSize(46); self.dev_t.setShowGrid(False)
        from PySide6.QtWidgets import QHeaderView as _HV                 # 100.53.0: عناوين الأعمدة كانت مقصوصة («خر نتيجة»)
        _hh = self.dev_t.horizontalHeader(); _hh.setMinimumSectionSize(60)
        for _c in range(6):
            _hh.setSectionResizeMode(_c, _HV.ResizeToContents)
        _hh.setStretchLastSection(True)
        dv.body.addWidget(self.dev_t, 1); h1.addWidget(dv, 3)
        rules = uikit.panel("قواعد السحب"); rules.title.setStyleSheet("font-size:15px;font-weight:900;color:#075985")
        g2 = rtl_form(QFormLayout())
        # 100.26.0: مفتاح تفعيل/إيقاف صريح + الفترة (افتراضياً 30 دقيقة)
        self.auto_on = QCheckBox("تفعيل السحب التلقائي من أجهزة البصمة")
        self.auto_on.setStyleSheet("QCheckBox{background:#ECFDF5;border:1px solid #A7F3D0;border-radius:12px;padding:10px;font-weight:900;color:#065F46}")
        self.sync = QSpinBox(); self.sync.setRange(1, 1440); self.sync.setSuffix(" دقيقة"); self.sync.setMinimumHeight(38); self.sync.setValue(30)
        self.auto_on.toggled.connect(self.sync.setEnabled)
        g2.addRow(self.auto_on); g2.addRow("سحب البصمات تلقائياً كل", self.sync); rules.body.addLayout(g2)
        what = QLabel("يُسحب مع كل بصمة نوعها: حضور، انصراف، خروج استراحة، رجوع من الاستراحة، خروج بإذن، رجوع من الإذن. "
                      "اضبط أرقام أزرار الجهاز من تبويب «حالات البصمة»."); what.setWordWrap(True); what.setObjectName("hint"); rules.body.addWidget(what)
        r3 = QHBoxLayout()
        r3.addWidget(icon_btn("سحب الآن من كل الأجهزة", self.sync_now, "refresh", "#0ea5e9", "#2563EB", perm="automation"))
        r3.addWidget(icon_btn("حفظ", self.save, "save", "#2563EB", "#2563EB", perm="automation", primary=True)); rules.body.addLayout(r3)
        self.status = QLabel(""); self.status.setWordWrap(True); self.status.setStyleSheet("background:#F0F9FF;border-radius:10px;padding:8px;color:#075985"); rules.body.addWidget(self.status)
        hint = QLabel("كل جهاز يمكن أن يُسحب بفترة خاصة من عمود «يُسحب كل» (مثلاً جهاز المدخل كل 5 دقائق والمخزن كل ساعة). "
                      "«عام» = يتبع الفترة أعلاه."); hint.setWordWrap(True); hint.setObjectName("hint"); rules.body.addWidget(hint)
        # ضبط ساعة الأجهزة يومياً (100.10.1)
        ck = QLabel("ضبط ساعة الأجهزة"); ck.setStyleSheet("font-size:14px;font-weight:900;color:#075985;margin-top:8px"); rules.body.addWidget(ck)
        rc = QHBoxLayout(); self.ts_on = QCheckBox("ضبط ساعة كل الأجهزة يومياً الساعة"); self.ts_at = QTimeEdit(QTime(6, 0)); self.ts_at.setLayoutDirection(Qt.LeftToRight); self.ts_at.setDisplayFormat("HH:mm")
        rc.addWidget(self.ts_on); rc.addWidget(self.ts_at); rc.addStretch(); rules.body.addLayout(rc)
        rc2 = QHBoxLayout(); rc2.addWidget(icon_btn("ضبط الساعة الآن", self.clocks_now, "late", "#0ea5e9", "#2563EB", perm="automation")); rc2.addStretch(); rules.body.addLayout(rc2)
        self.ts_status = QLabel(""); self.ts_status.setWordWrap(True); self.ts_status.setObjectName("hint"); rules.body.addWidget(self.ts_status)
        self.late = QCheckBox("تنبيه فوري عند تأخر موظف عن دوامه")
        self.forgot = QCheckBox("تنبيه عند نسيان البصمة (دخول بلا خروج) بعد نهاية الدوام بساعة")
        self.docs = QCheckBox("تنبيه قبل انتهاء الوثائق (الهوية، الجواز، تصريح العمل، الفحص الطبي، العقد، فترة التجربة)")   # 100.37.3
        rules.body.addStretch(); h1.addWidget(rules, 2); self.stack.addWidget(p1)
        self.stack.addWidget(self._build_states())
        # ---- 2) التقارير المجدولة
        p2 = uikit.panel("التقارير المجدولة على تيليجرام"); g = rtl_form(QFormLayout())
        self.token, self.chat = QLineEdit(), QLineEdit(); self.token.setEchoMode(QLineEdit.Password); self.token.setLayoutDirection(Qt.LeftToRight); self.chat.setLayoutDirection(Qt.LeftToRight)
        self.token.setPlaceholderText("123456:ABC... (من @BotFather)"); self.chat.setPlaceholderText("رقم المحادثة أو المجموعة (مثل 123456789)")
        self.daily, self.weekly = QCheckBox("تقرير يومي"), QCheckBox("تقرير أسبوعي")
        self.dt, self.wt = QTimeEdit(QTime(20, 0)), QTimeEdit(QTime(20, 0))
        for te in (self.dt, self.wt):
            te.setLayoutDirection(Qt.LeftToRight); te.setDisplayFormat("HH:mm")
        self.wd = QComboBox(); [self.wd.addItem(n, i) for i, n in enumerate(tgreport_days())]
        r1 = QHBoxLayout(); r1.addWidget(self.daily); r1.addWidget(QLabel("الساعة")); r1.addWidget(self.dt); r1.addStretch(); g.addRow(r1)
        r2 = QHBoxLayout(); r2.addWidget(self.weekly); r2.addWidget(QLabel("يوم")); r2.addWidget(self.wd); r2.addWidget(QLabel("الساعة")); r2.addWidget(self.wt); r2.addStretch(); g.addRow(r2)
        self.monthly = QCheckBox("تقرير شهري (موظفين + رواتب)"); self.mt = QTimeEdit(QTime(9, 0)); self.mt.setLayoutDirection(Qt.LeftToRight); self.mt.setDisplayFormat("HH:mm")
        self.md = QSpinBox(); self.md.setRange(1, 28); self.cmds = QCheckBox("تفعيل أوامر البوت (/now /absent /month /payroll)")
        r4 = QHBoxLayout(); r4.addWidget(self.monthly); r4.addWidget(QLabel("يوم")); r4.addWidget(self.md); r4.addWidget(QLabel("الساعة")); r4.addWidget(self.mt); r4.addStretch(); g.addRow(r4)
        p2.body.addLayout(g)
        row = QHBoxLayout()
        for text, fn, ic, c1, c2, primary in (
            ("حفظ", self.save, "save", "#2563EB", "#2563EB", True),
            ("تجربة يومي", lambda: self.test("daily"), "telegram", "#0ea5e9", "#2563EB", False),
            ("تجربة أسبوعي", lambda: self.test("weekly"), "telegram", "#0ea5e9", "#2563EB", False),
            ("الوضع الآن", lambda: self.test("now"), "check", "#22c55e", "#16a34a", False),
            ("تجربة شهري", lambda: self.test("monthly"), "telegram", "#0ea5e9", "#2563EB", False),
        ):
            row.addWidget(icon_btn(text, fn, ic, c1, c2, perm="automation", primary=primary))
        row.addStretch(); p2.body.addLayout(row); p2.body.addStretch(); self.stack.addWidget(p2)
        # ---- 3) التنبيهات الفورية
        p3 = uikit.panel("التنبيهات الفورية"); g3 = rtl_form(QFormLayout())
        self.noshow = QSpinBox(); self.noshow.setRange(0, 8); self.noshow.setSpecialValueText("معطّل"); self.noshow.setSuffix(" ساعة")
        self.doc_days = QSpinBox(); self.doc_days.setRange(7, 180); self.doc_days.setValue(30); self.doc_days.setSuffix(" يوم")
        for w_ in (self.late, self.forgot, self.docs):
            w_.setStyleSheet("QCheckBox{background:#fff;border:1px solid #E6ECFA;border-radius:12px;padding:10px;font-weight:700}"); g3.addRow(w_)
        g3.addRow("تنبيه إن لم يحضر بعد مرور", self.noshow)
        g3.addRow("أول تنبيه للوثيقة قبل انتهائها بـ", self.doc_days)
        dh = QLabel("تصل رسالة الوثائق مرة عند بدء المدة، ومرة قبل أسبوع، ومرة يوم الانتهاء (بعد الساعة 8 صباحاً).")
        dh.setWordWrap(True); dh.setObjectName("hint"); g3.addRow(dh); p3.body.addLayout(g3)
        b3 = QHBoxLayout(); b3.addWidget(icon_btn("حفظ", self.save, "save", "#2563EB", "#2563EB", perm="automation", primary=True)); b3.addStretch(); p3.body.addLayout(b3); p3.body.addStretch()
        self.stack.addWidget(p3)
        # ---- 4) البوت والأوامر
        p4 = uikit.panel("البوت والأوامر"); g4 = rtl_form(QFormLayout())
        g4.addRow("توكن البوت", self.token); g4.addRow("رقم المحادثة (Chat ID)", self.chat); g4.addRow(self.cmds)
        self.emp_req = QCheckBox("السماح للموظفين بطلب إجازة / سلفة / مشوار عبر البوت (يربط الموظف محادثته برقمه ورمزه الشخصي)"); g4.addRow(self.emp_req)
        p4.body.addLayout(g4)
        h = QLabel("<b>كيف تجهّز تيليجرام؟</b> 1) أنشئ بوتاً من @BotFather وانسخ التوكن.  2) أرسل /start للبوت من حسابك (أو أضفه لمجموعة).  3) رقم المحادثة: أرسل رسالة لـ @userinfobot فيعطيك رقمك.  "
                   "<br>ملاحظة: التقارير تُرسل والبرنامج مفتوح (يمكن تصغيره) والكمبيوتر متصل بالإنترنت."); h.setWordWrap(True); h.setObjectName("hint"); p4.body.addWidget(h)
        b4 = QHBoxLayout(); b4.addWidget(icon_btn("حفظ", self.save, "save", "#2563EB", "#2563EB", perm="automation", primary=True)); b4.addStretch(); p4.body.addLayout(b4); p4.body.addStretch()
        self.stack.addWidget(p4)
        # ---- 5) سجل الإرسال
        p5 = uikit.panel("سجل الإرسال والسحب")
        self.err = QLabel(""); self.err.setObjectName("hint"); self.err.setWordWrap(True); p5.body.addWidget(self.err)
        self.log_t = make_table(["الوقت", "المستخدم", "العملية"]); p5.body.addWidget(self.log_t, 1); self.stack.addWidget(p5)
        self.win = None

    def refresh(self):
        from .. import tgreport
        c = tgreport.conf(self.repo)
        self.token.setText(c["token"]); self.chat.setText(c["chat"]); self.daily.setChecked(c["daily"]); self.weekly.setChecked(c["weekly"])
        self.wd.setCurrentIndex(max(0, self.wd.findData(c["weekly_day"])))
        from PySide6.QtCore import QTime
        self.dt.setTime(QTime.fromString(c["daily_time"], "HH:mm")); self.wt.setTime(QTime.fromString(c["weekly_time"], "HH:mm"))
        self.monthly.setChecked(c["monthly"]); self.md.setValue(c["monthly_day"]); self.mt.setTime(QTime.fromString(c["monthly_time"], "HH:mm")); self.cmds.setChecked(c["commands"]); self.emp_req.setChecked(self.repo.setting("tg_emp_requests", "0") == "1")
        self.late.setChecked(self.repo.setting("tg_late_alert", "0") == "1"); self.noshow.setValue(int(self.repo.num_setting("tg_noshow_h", 0))); self.forgot.setChecked(self.repo.setting("tg_forgot_alert", "0") == "1")
        self.docs.setChecked(self.repo.setting("tg_doc_alert", "0") == "1"); self.doc_days.setValue(int(float(self.repo.num_setting("tg_doc_days", 30) or 30)))
        from .. import automation as _au
        self.auto_on.setChecked(_au.auto_on(self.repo)); self.sync.setEnabled(self.auto_on.isChecked())
        self.sync.setValue(int(self.repo.num_setting("sync_min", 0)) or _au.DEFAULT_MIN)
        self._fill_states()
        self.ts_on.setChecked(self.repo.setting("time_sync_on", "0") == "1"); self.ts_at.setTime(QTime.fromString(self.repo.setting("time_sync_at", "06:00") or "06:00", "HH:mm"))
        self.ts_status.setText(T(self.repo.setting("time_sync_status", "") or "يمنع انحراف ساعة جهاز البصمة الذي يسبب تأخيراً وهمياً أو حضوراً مبكراً خاطئاً."))
        e = self.repo.setting("tg_last_error", ""); self.err.setText(("آخر خطأ: " + e) if e else "")
        self.status.setText(T(self.repo.setting("sync_status", "لم يُنفّذ بعد")))
        self._fill_devices()

    def _tab(self, k):
        self.stack.setCurrentIndex(k)

    # ---------------------------------------------------------------- 100.26.0: حالات البصمة (ربط أزرار الجهاز)
    def _build_states(self):
        from .. import punchkinds as PK
        uk = self.uk
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(14)
        pm = uk.panel("ربط أزرار الجهاز بنوع الحركة"); pm.title.setStyleSheet("font-size:15px;font-weight:900;color:#075985")
        self.st_t = make_table(["الحركة", "رقمها على الجهاز", "عدد اليوم"]); self.st_t.verticalHeader().setDefaultSectionSize(46); self.st_t.setShowGrid(False)
        self.st_t.setRowCount(len(PK.STATES)); self.st_spin = {}
        for i, (val, name, code) in enumerate(PK.STATES):
            it = QTableWidgetItem("●  " + T(name)); it.setForeground(QColor(PK.KIND_COL.get(code, "#334155"))); self.st_t.setItem(i, 0, it)
            sp = QSpinBox(); sp.setRange(0, 255); sp.setProperty("perm", "automation"); sp.setToolTip("الرقم الذي يرسله الجهاز لهذه الحركة")
            self.st_t.setCellWidget(i, 1, sp); self.st_spin[val] = sp
            n_ = QTableWidgetItem("0"); n_.setTextAlignment(Qt.AlignCenter); f_ = n_.font(); f_.setBold(True); n_.setFont(f_)
            self.st_t.setItem(i, 2, n_)
        pm.body.addWidget(self.st_t, 1)
        rb = QHBoxLayout()
        rb.addWidget(icon_btn("حفظ", self.save, "save", "#2563EB", "#2563EB", perm="automation", primary=True))
        rb.addWidget(icon_btn("استعادة الافتراضي (ZKTeco)", self._reset_states, "refresh", "#64748b", "#334155", perm="automation"))
        rb.addStretch(); pm.body.addLayout(rb); h.addWidget(pm, 3)
        hp = uk.panel("كيف أضبط الجهاز؟"); hp.title.setStyleSheet("font-size:15px;font-weight:900;color:#075985")
        t = QLabel("1) من قائمة الجهاز: <b>إعدادات الحضور ← خيارات حالة الحضور</b> (أو «مفاتيح الاختصار»).<br>"
                   "2) اربط كل زر (F1..F6 أو زر على الشاشة) بحالة واكتب اسمه بالعربي: حضور، انصراف، استراحة، رجوع، إذن، رجوع إذن.<br>"
                   "3) الموظف يضغط الزر ثم يبصم، فتصل الحركة بنوعها مع السحب التلقائي.<br><br>"
                   "الأرقام الافتراضية تطابق أجهزة ZKTeco (0 حضور، 1 انصراف، 2 خروج استراحة، 3 رجوع، 4 خروج بإذن، 5 رجوع من الإذن). "
                   "إن كان جهازك يرقّم أزراره بشكل آخر غيّر الرقم هنا. أجهزة Hikvision تُقرأ حالتها تلقائياً.<br><br>"
                   "إن نسي الموظف الضغط على الزر: أول بصمة في اليوم حضور وآخر بصمة انصراف، وما بينهما يُصنَّف بالترتيب.")
        t.setWordWrap(True); t.setObjectName("hint"); t.setTextFormat(Qt.RichText); hp.body.addWidget(t); hp.body.addStretch(); h.addWidget(hp, 2)
        return w

    def _fill_states(self):
        from .. import punchkinds as PK
        m = PK.load_map(self.repo)
        for val, sp in self.st_spin.items():
            sp.setValue(m[val])
        try:
            today = __import__("datetime").date.today().isoformat()
            rows = self.repo.db.q("SELECT punch FROM punches WHERE ts>=? AND ts<?", (today, today + " 99"))
            kinds = PK.count_kinds(r["punch"] for r in rows)
        except Exception:
            kinds = {}
        for i, (_, _, code) in enumerate(PK.STATES):
            self.st_t.item(i, 2).setText(str(kinds.get(code, 0)))

    def _reset_states(self):
        from .. import punchkinds as PK
        for val, sp in self.st_spin.items():
            sp.setValue(PK.DEFAULT_MAP[val])

    def _save_states(self):
        from .. import punchkinds as PK
        try:
            PK.save_map(self.repo, {v: sp.value() for v, sp in self.st_spin.items()}); return True
        except ValueError as e:
            say(self, str(e), True, "حالات البصمة"); return False

    def _fill_devices(self):
        from .. import automation
        devs = self.repo.devices(); mins = automation.interval(self.repo)
        st = self.repo.setting("sync_status", "")
        rows, nxts = [], []
        for d in devs:
            bad = next((st.split(m, 1)[1] for m in ("لم يرد:", "⚠️", " ! ") if m in st), "")
            res = ("لا يرد" if bad and d["name"] in bad else ("تم" if st else "—"))
            nx = automation.next_pull(self.repo, d); nxts.append(nx)
            rows.append((d["name"], "فتح أبواب" if (d.get("punch_mode") or "") == "door" else "حضور", "", (d.get("last_sync") or "—")[:16], nx, res, ""))
        fill(self.dev_t, rows)
        for i, d in enumerate(devs):
            sp = QSpinBox(); sp.setRange(0, 1440); sp.setSpecialValueText("عام"); sp.setSuffix(" د"); sp.setValue(int(d.get("sync_min") or 0))
            sp.setProperty("perm", "automation"); sp.setToolTip("فترة سحب خاصة بهذا الجهاز، «عام» يتبع الفترة العامة")
            sp.valueChanged.connect(lambda v, x=d["id"]: self.repo.set_device_interval(x, v)); self.dev_t.setCellWidget(i, 2, sp)
            b_ = QPushButton(T("سحب الآن")); b_.setProperty("perm", "automation"); b_.clicked.connect(lambda _=False, x=d: self._pull_one(x)); self.dev_t.setCellWidget(i, 6, b_)
        own = sum(1 for d in devs if int(d.get("sync_min") or 0) > 0)
        soon = sorted(x for x in nxts if ":" in x)
        self.h_devs.big.setText(str(len(devs))); self.h_every.big.setText((T("%d د") % mins if mins else T("معطّل")) + (T(" +%d خاص") % own if own else ""))
        self.h_next.big.setText(soon[0] if soon else ("الآن" if "الآن" in nxts else "—"))
        try:
            logs = [r for r in self.repo.audit_list(400) if any(k in str(r.get("what", "")) for k in ("سحب", "تقرير", "تيليجرام", "التقارير الآلية", "ساعة"))][:80]
        except Exception:
            logs = []
        fill(self.log_t, [(str(r.get("ts", ""))[:16], r.get("usr", ""), r.get("what", "")) for r in logs])

    def clocks_now(self):
        from .. import automation
        if not self.need("automation"):
            return

        def done(res, err):
            self.refresh()
            say(self, ("%s" % err) if err else "\n".join("%s %s: %s" % ("✓" if o else "✗", n, m) for n, o, m in res) or "لا توجد أجهزة", bool(err), "ضبط الساعة")
        self.log("ضبط ساعة الأجهزة يدوياً")
        pages.run_bg(self, lambda: automation.sync_clocks(self.repo), done)

    def _pull_one(self, d):
        from .. import zkdevice
        if not self.need("automation"):
            return

        def done(res, err):
            self.refresh(); say(self, ("%s" % err) if err else "%s: سُحبت %s بصمة جديدة" % (d["name"], (res or {}).get("new", (res or {}).get("count", 0))), bool(err), "السحب")
        pages.run_bg(self, lambda: zkdevice.collect(self.repo, d, self.lc.limits()[0]), done)

    def save(self):
        if not self.need("automation"):
            return False
        r = self.repo
        r.set_secret("tg_token", self.token.text().strip()); r.set_setting("tg_chat", self.chat.text().strip())
        r.set_setting("tg_daily", "1" if self.daily.isChecked() else "0"); r.set_setting("tg_weekly", "1" if self.weekly.isChecked() else "0")
        r.set_setting("tg_daily_time", self.dt.time().toString("HH:mm")); r.set_setting("tg_weekly_time", self.wt.time().toString("HH:mm")); r.set_setting("tg_weekly_day", self.wd.currentData())
        r.set_setting("tg_monthly", "1" if self.monthly.isChecked() else "0"); r.set_setting("tg_monthly_day", self.md.value()); r.set_setting("tg_monthly_time", self.mt.time().toString("HH:mm")); r.set_setting("tg_commands", "1" if self.cmds.isChecked() else "0"); r.set_setting("tg_emp_requests", "1" if self.emp_req.isChecked() else "0")
        r.set_setting("tg_late_alert", "1" if self.late.isChecked() else "0"); r.set_setting("tg_noshow_h", self.noshow.value()); r.set_setting("tg_forgot_alert", "1" if self.forgot.isChecked() else "0")
        r.set_setting("tg_doc_alert", "1" if self.docs.isChecked() else "0"); r.set_setting("tg_doc_days", self.doc_days.value())
        from .. import automation as _au
        _au.set_auto(r, self.auto_on.isChecked(), self.sync.value())
        if not self._save_states():
            return False
        r.set_setting("time_sync_on", "1" if self.ts_on.isChecked() else "0"); r.set_setting("time_sync_at", self.ts_at.time().toString("HH:mm")); self.log("تعديل إعدادات التقارير الآلية والسحب"); say(self, "تم الحفظ.", False, "إعدادات"); return True

    def test(self, kind):
        from .. import tgreport
        if not self.save():
            return
        def done(_r, e):                          # 100.51.1: بالخلفية — بلا إنترنت كانت النافذة تعلق 20 ثانية وأكتر
            if e is None:
                say(self, "أُرسل التقرير. تحقق من تيليجرام.", False, "تيليجرام")
            else:
                say(self, str(e) if isinstance(e, tgreport.SendError) else "تعذّر الإرسال: %s" % str(e)[:120], True, "تيليجرام")
        run_bg(self, lambda: tgreport.send_report(self.repo, kind, mark=False), done)

    def sync_now(self):
        from .. import automation
        if not self.need("automation"):
            return

        def done(res, err):
            self.refresh()
            say(self, ("%s" % err) if err else "\n".join("%s %s: %s" % ("✓" if o else "✗", n, m) for n, o, m in res) or "لا توجد أجهزة", bool(err), "السحب")
        pages.run_bg(self, lambda: automation.sync_all(self.repo, self.lc.limits()[0]), done)


def tgreport_days():
    from .. import tgreport
    return tgreport.DAYS_AR

# الشجرة التفصيلية: كيف كل وحدة بالبرنامج مربوطة بالباقي فعلياً بالكود (ثابتة، مش حالة حية) — كل عقدة:
# (الاسم، الوصف، [أبناء]). تُبنى مرّة وحدة بـ _build_tree. الخانة الرئيسية "القاعدة" لأن كل شيء يمرّ فيها.
# كل عقدة: (الاسم، الوصف، أيقونة (الاسم، لون1، لون2) أو None، الأبناء) — الأيقونة توضّح طبيعة كل جزء
# بنظرة سريعة بدل قراءة كل سطر نص بالشجرة.
CONNECTION_TREE = ("قاعدة البيانات (SQLite محلي أو SQL Server)", "كل البيانات تُخزَّن هنا؛ كل جزء تحتها يقرأ منها ويكتب فيها عبر طبقة Repo", ("db", "#10b981", "#0ea5e9"), [
    ("المستودع Repo (طبقة الوصول للبيانات)", "كل صفحة بالبرنامج تتكلم مع القاعدة من خلاله، لا مباشرة", ("list", "#2563EB", "#06b6d4"), [
        ("الموظفون، الأقسام، الورديات، الأنماط", "الجداول الأساسية؛ منها تُبنى كل الحسابات", ("emp", "#2563EB", "#DBEAFE"), []),
        ("الحضور (Punches)", "تُسحب من الأجهزة أو تُدخل يدوياً، وتُحسب منها كل التقارير والرواتب", ("finger", "#06b6d4", "#2563EB"), []),
        ("الإجازات، السلف، المكافآت والخصومات", "تدخل حساب كشف الرواتب الشهري تلقائياً", ("gift", "#2563EB", "#f97316"), []),
        ("كشف الرواتب", "يُحسب من الحضور + الإجازات + السلف + المكافآت + قواعد الرواتب معاً، لحظة الطلب", ("money", "#10b981", "#22d3ee"), []),
        ("المستخدمون والصلاحيات", "تتحكم بأي صفحة وأي زر يظهر فعّال لكل مستخدم يدخل البرنامج", ("shield", "#2563EB", "#2563EB"), []),
        ("سجل التدقيق", "كل عملية حساسة (دخول، حذف، تعديل راتب…) تُسجَّل هنا تلقائياً", ("list", "#0ea5e9", "#2563EB"), []),
        ("الإعدادات (settings/secrets)", "كل مفاتيح وكلمات سر تيليجرام والجوال والنسخ الاحتياطي تُحفظ هنا مشفّرة", ("lock", "#55636F", "#2563EB"), []),
    ]),
    ("أجهزة البصمة (ZKTeco عبر pyzk)", "تتصل بالشبكة المحلية مباشرة من البرنامج؛ السحب/الإرسال يحدّث جدولي الموظفين والحضور بالقاعدة", ("finger", "#06b6d4", "#2563EB"), []),
    ("السحب التلقائي والتنبيهات (automation.tick)", "مؤقّت داخل البرنامج يعمل كل دقيقة طالما مفتوح؛ يسحب من الأجهزة ويرسل تنبيهات تيليجرام تلقائياً", ("cycle", "#0ea5e9", "#22c55e"), []),
    ("ربط الجوال (mobile.Server)", "خادم صغير يعمل بخيط منفصل داخل نفس البرنامج؛ تطبيق الجوال يتصل به بالشبكة المحلية (أو عبر Tailscale/فتح منفذ)، وهو بدوره يقرأ ويكتب بنفس القاعدة عبر Repo", ("device", "#2563EB", "#22c55e"), []),
    ("تقارير تيليجرام (tgreport)", "يقرأ من القاعدة فقط، ويرسل عبر الإنترنت لبوت تيليجرام المضبوط بالإعدادات", ("telegram", "#0ea5e9", "#2563EB"), []),
    ("الترخيص (licensing.Licensing)", "يتحقق عند كل فتح للبرنامج؛ يتحكم بحدود عدد الموظفين والأجهزة المسموحة، ولا يلمس بيانات القاعدة", ("key", "#f59e0b", "#2563EB"), []),
    ("التحديث التلقائي (selfupdate)", "الجزء الوحيد الذي يتصل بالإنترنت خارج الشبكة المحلية؛ يقرأ ملف الإصدار من مستودع التحديث على GitHub (إن ضُبط) ويُنزّل المثبّت الجديد فقط عند الموافقة", ("cycle", "#22c55e", "#0ea5e9"), []),
    ("النسخ الاحتياطي (backup)", "ينسخ أو يستعيد ملف القاعدة نفسه مباشرة (مشفّراً بكلمة سر)؛ لا علاقة له بالأجهزة أو الإنترنت", ("db", "#10b981", "#0ea5e9"), []),
])


class DoorGatesDiagram(QWidget):
    """مخطط بصري لبوابات الدخول (أجهزة بصمة بوضع «فتح أبواب فقط») — كل بوابة عقدة بأيقونة قفل، خضراء
    ومفتوحة لو كان آخر فتح خلال آخر دقيقة، رمادية ومغلقة غير هيك، مع وقت وتاريخ آخر فتح تحتها. هذا نظام
    عرض فعلي لا جدول حضور: بصمات هذه الأجهزة لا تُحتسب دواماً إطلاقاً (مربوطة بسجل التدقيق فقط)."""
    NODE_W, NODE_H, HGAP, VGAP = 190, 108, 16, 20

    def __init__(self, gates, parent=None):
        super().__init__(parent)
        self.gates = gates  # [(name, last_who, last_ts, is_open)]
        self.setMinimumHeight(140)

    def set_gates(self, gates):
        self.gates = gates; self.update()

    def sizeHint(self):
        return QSize(900, self.minimumHeight())

    def resizeEvent(self, e):
        super().resizeEvent(e); self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w = self.width()
        per_row = max(1, int((w - 20 + self.HGAP) // (self.NODE_W + self.HGAP)))
        x0 = 10; y = 14
        for i, (name, who, ts, is_open) in enumerate(self.gates):
            col = i % per_row
            if col == 0 and i:
                y += self.NODE_H + self.VGAP
            x = x0 + col * (self.NODE_W + self.HGAP)
            rect = QRectF(x, y, self.NODE_W, self.NODE_H)
            ring = QColor("#22c55e") if is_open else QColor("#2563EB")
            path = QPainterPath(); path.addRoundedRect(rect, 16, 16)
            bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
            bg.setColorAt(0, QColor(255, 255, 255, 235)); bg.setColorAt(1, QColor(240, 253, 244, 215) if is_open else QColor(241, 245, 249, 215))
            p.fillPath(path, bg); p.setPen(QPen(ring, 2)); p.drawPath(path)
            sz = 36; c1, c2 = ("#22c55e", "#15803d") if is_open else ("#2563EB", "#55636F")
            pm = theme.badge("lock", c1, c2, sz).pixmap(sz, sz)
            p.drawPixmap(int(rect.center().x() - sz / 2), int(rect.top() + 10), pm)
            f = QFont(p.font()); f.setPointSizeF(9.2); f.setBold(True); p.setFont(f); p.setPen(QColor(theme.ink("#0F2A43")))
            p.drawText(QRectF(rect.x() + 6, rect.top() + 10 + sz + 2, rect.width() - 12, 20), Qt.AlignHCenter | Qt.AlignTop, name)
            f2 = QFont(p.font()); f2.setPointSizeF(8); f2.setBold(True); p.setFont(f2); p.setPen(ring)
            p.drawText(QRectF(rect.x() + 6, rect.top() + 10 + sz + 22, rect.width() - 12, 16), Qt.AlignHCenter | Qt.AlignTop, T("مفتوح الآن") if is_open else T("مغلق"))
            f3 = QFont(p.font()); f3.setPointSizeF(7.4); f3.setBold(False); p.setFont(f3); p.setPen(QColor(theme.ink("#55636F")))
            sub = (T("آخر دخول: %s، %s") % (ts, who)) if ts else T("لا يوجد سجل بعد")
            p.drawText(QRectF(rect.x() + 6, rect.top() + 10 + sz + 40, rect.width() - 12, 30), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, sub)
        total_h = y + self.NODE_H + 14
        if int(total_h) != self.minimumHeight():
            self.setMinimumHeight(int(total_h))
        p.end()


class DoorIcon(QWidget):
    """باب مرسوم: أخضر مفتوح (مع توهّج) أو رمادي مغلق — بطاقات بوابات الدخول 10.11.0."""
    def __init__(self, is_open):
        super().__init__(); self.open = is_open; self.setFixedSize(76, 86)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        if self.open:
            p.setPen(Qt.NoPen); p.setBrush(QColor("#D1FAE5")); p.drawRoundedRect(QRectF(0, 0, 76, 86), 16, 16)
        p.setPen(QPen(QColor("#1E293B"), 3)); p.setBrush(QColor("#FFFFFF")); p.drawRoundedRect(QRectF(8, 6, 60, 74), 8, 8)
        g = QLinearGradient(14, 12, 62, 74)
        g.setColorAt(0, QColor("#6EE7B7" if self.open else "#94A3B8")); g.setColorAt(1, QColor("#10B981" if self.open else "#64748B"))
        p.setPen(Qt.NoPen); p.setBrush(g)
        if self.open:
            path = QPainterPath(); path.moveTo(14, 12); path.lineTo(56, 18); path.lineTo(56, 70); path.lineTo(14, 76); path.closeSubpath(); p.drawPath(path)
        else:
            p.drawRoundedRect(QRectF(14, 12, 48, 62), 4, 4)
        p.setBrush(QColor("#FBBF24")); p.drawEllipse(QRectF(22, 40, 6, 6)); p.end()


class HourBars(QWidget):
    def __init__(self, counts, color="#64748B"):
        super().__init__(); self.counts, self.color = counts, QColor(color); self.setFixedHeight(70)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w, h = self.width(), self.height(); n = len(self.counts); bw = w / n; base = h - 14
        top = max(1, max(self.counts))
        for i, c in enumerate(self.counts):
            bh = (base - 4) * c / top; p.setPen(Qt.NoPen); p.setBrush(self.color if c else QColor("#E2E8F0"))
            p.drawRect(QRectF(i * bw + 1, base - max(bh, 2), bw - 2, max(bh, 2)))
        p.setPen(QColor("#64748B")); p.setFont(QFont(fonts.family(), 7))
        for i in range(0, n, 3):
            p.drawText(QRectF(i * bw - 6, base + 1, 24, 12), Qt.AlignCenter, "%02d" % (7 + i))
        p.end()


class DoorGatesPage(Page):
    """بوابات الدخول — تصميم 10.11.0: شريط كحلي بأرقام اليوم، بطاقة لكل بوابة (باب مفتوح/مغلق، الحالة، فتحات اليوم،
    آخر من فتح، ورسم فتحات كل ساعة)، وسجل الدخول المباشر. مستقلة تماماً عن الحضور والانصراف: تُقرأ من سجل التدقيق
    لأن بصمات أجهزة «فتح أبواب فقط» لا تُحفظ كحضور إطلاقاً."""
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "بوابات الدخول", "من دخل الشركة اليوم ومن أي باب، أجهزة فتح أبواب فقط، لا تدخل في حساب الدوام والرواتب")
        from . import uikit
        self.uk = uikit
        self._head.setStyleSheet("QFrame#pagehead{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0F172A,stop:.55 #1E3A8A,stop:1 #B45309);border:none;border-radius:22px}"
                                 "QPushButton#herobtn2{background:#fff;color:#0B1B3F;border:none;border-radius:12px;padding:0 16px;font-weight:900}")
        self.h_g, self.h_o, self.h_p = hero_stat(self, "بوابات"), hero_stat(self, "مرة فتح اليوم"), hero_stat(self, "شخص مختلف")
        b = QPushButton(T("تحديث الآن")); b.setObjectName("herobtn2"); b.setMinimumHeight(38); b.clicked.connect(self.refresh); self._head.layout().addWidget(b)
        self.hint = QLabel(""); self.hint.setWordWrap(True); self.hint.setObjectName("hint"); self.v.addWidget(self.hint)
        self.cards = QHBoxLayout(); self.cards.setSpacing(14); self.v.addLayout(self.cards)
        self.logp = uikit.panel("سجل الدخول المباشر", "● يتحدّث كل دقيقة"); self.logp.sub.setStyleSheet("color:#047857;font-weight:800;font-size:11px")
        self.logg = QGridLayout(); self.logg.setSpacing(8); self.logp.body.addLayout(self.logg); self.v.addWidget(self.logp); self.v.addStretch()
        self.diagram = DoorGatesDiagram([]); self.diagram.hide()        # توافق
        # 100.37.1: التحديث كل دقيقة بس والصفحة ظاهرة (كان يقرأ الأجهزة و3000 سطر تدقيق ويفك تشفير كل الموظفين على خيط
        # الواجهة كل دقيقة حتى والصفحة مسكّرة)، والقراءة نفسها صارت بخيط خلفي
        self._timer = theme.vis_timer(self, 60000, self.refresh)
        self.refresh()

    def _clear(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()

    def _load(self):
        """100.37.1: القراءة من القاعدة (بخيط خلفي): بوابات الأبواب، سجل التدقيق، وأسماء الموظفين — الأسماء بس لو في بوابات."""
        try:
            door_devs = [d for d in self.repo.devices() if (d.get("punch_mode") or "attendance") == "door"]
        except Exception:
            door_devs = []
        if not door_devs:
            return door_devs, [], {}
        try:
            log = self.repo.audit_list(3000)
        except Exception:
            log = []
        return door_devs, log, {str(e["code"]): e["name"] for e in self.repo.employees(False)}

    def refresh(self):
        if getattr(self, "_busy", False):
            return
        self._busy = True

        def done(res, err):
            self._busy = False
            if err or res is None:
                return
            self._paint(*res)
        run_bg(self, self._load, done)

    def _paint(self, door_devs, log, names):
        import re
        self._clear(self.cards); self._clear(self.logg)
        if not door_devs:
            self.hint.setText(T("لا يوجد أي جهاز مضبوط كـ «فتح أبواب فقط» حالياً. لإضافة بوابة: افتح «أجهزة البصمة» ← أضف/عدّل جهاز ← اختر الغرض «فتح أبواب فقط»."))
            self.diagram.set_gates([]); self.h_g.big.setText("0"); self.h_o.big.setText("0"); self.h_p.big.setText("0"); self.logp.hide(); return
        self.hint.setText(""); self.hint.setVisible(False); self.logp.show()
        today = datetime.now().strftime("%Y-%m-%d"); rx = re.compile(r"رقم\s+(\S+)\s+الساعة\s+(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)")
        events, gates, people, total = [], [], set(), 0
        for d in door_devs:
            key = "جهاز: %s" % (d.get("name") or d.get("ip") or "")
            mine = []
            for row in log:
                if (row.get("usr") or "") != key:
                    continue
                m = rx.search(row.get("what") or "")
                code, ts = (m.group(1), m.group(2)) if m else ("", str(row.get("ts") or ""))
                mine.append((ts[:19], code))
            mine.sort(reverse=True)
            todays = [x for x in mine if x[0].startswith(today)]; total += len(todays)
            hours = [0] * 13
            for ts, code in todays:
                try:
                    hh = int(ts[11:13])
                except ValueError:
                    continue
                if 7 <= hh <= 19:
                    hours[hh - 7] += 1
                people.add(code)
            last_ts, last_code = mine[0] if mine else ("", "")
            is_open = False
            if last_ts:
                try:
                    is_open = (datetime.now() - datetime.strptime(last_ts[:19], "%Y-%m-%d %H:%M:%S")).total_seconds() < 60
                except ValueError:
                    pass
            gates.append((d.get("name") or d.get("ip") or "", names.get(last_code, last_code), last_ts, is_open))
            for ts, code in todays[:8]:
                events.append((ts, names.get(code, "رقم %s" % code), d.get("name") or d.get("ip") or ""))
            card = self.uk.panel(margins=(16, 14, 16, 14)); top = QHBoxLayout()
            top.addWidget(DoorIcon(is_open)); col = QVBoxLayout(); col.setSpacing(0)
            n_ = QLabel(d.get("name") or d.get("ip")); n_.setStyleSheet("font-size:17px;font-weight:900;color:#0B1B3F"); col.addWidget(n_)
            s_ = QLabel("%s · %s" % ("Hikvision" if (d.get("brand") or "") == "hikvision" else "ZKTeco", d.get("ip") or "")); s_.setStyleSheet("color:#475569;font-size:12px"); col.addWidget(s_)
            st, fg, bg = ("مفتوح الآن", "#047857", "#D1FAE5") if is_open else ("مغلق", "#475569", "#F1F5F9")
            b_ = QLabel(st); b_.setStyleSheet("background:%s;color:%s;border-radius:9px;padding:2px 10px;font-weight:800;font-size:11px" % (bg, fg)); b_.setMaximumWidth(110); col.addWidget(b_)
            top.addLayout(col, 1)
            num = QLabel("<div style='font-size:28px;font-weight:900;color:#0B1B3F'>%d</div><div style='font-size:10px;color:#64748B'>اليوم</div>" % len(todays)); top.addWidget(num)
            card.body.addLayout(top)
            lastl = QLabel("آخر من فتح: <b>%s</b> &nbsp;&nbsp; <span style='color:#64748B'>%s</span>" % (names.get(last_code, last_code) or "—", last_ts[11:16] if last_ts.startswith(today) else (last_ts[:16] or "—")))
            lastl.setStyleSheet("background:#F8FAFC;border-radius:10px;padding:8px"); card.body.addWidget(lastl)
            card.body.addWidget(HourBars(hours, "#10B981" if is_open else "#64748B")); self.cards.addWidget(card, 1)
        self.diagram.set_gates(gates)
        events.sort(reverse=True)
        for i, (ts, who, gate) in enumerate(events[:8]):
            f = QFrame(); f.setStyleSheet("QFrame{background:#F8FAFC;border-radius:12px}QLabel{background:transparent}"); h = QHBoxLayout(f); h.setContentsMargins(10, 6, 10, 6)
            av = QLabel(); av.setPixmap(self.uk.avatar(who, i, 14).pixmap(28, 28)); h.addWidget(av)
            a_ = QLabel(who); a_.setStyleSheet("font-weight:800"); h.addWidget(a_); h.addStretch()
            b_ = QLabel("%s   %s" % (gate, ts[11:16])); b_.setStyleSheet("color:#64748B"); h.addWidget(b_)
            self.logg.addWidget(f, i // 2, i % 2)
        if not events:
            l_ = QLabel("لا توجد فتحات أبواب مسجّلة اليوم بعد."); l_.setStyleSheet("color:#64748B"); self.logg.addWidget(l_, 0, 0)
        self.h_g.big.setText(str(len(door_devs))); self.h_o.big.setText(str(total))
        self.h_p.big.setText(str(len(people)))


class StatusList(QWidget):
    """سطر لكل جزء: أيقونة، اسم، تفصيل، وحالة ملوّنة (أخضر يعمل، أحمر خلل، رمادي لم يُفحص)."""
    def __init__(self, parent=None):
        super().__init__(parent); self.nodes = []; self.v = QVBoxLayout(self); self.v.setContentsMargins(0, 0, 0, 0); self.v.setSpacing(4)

    def set_nodes(self, nodes):
        self.nodes = list(nodes)
        while self.v.count():
            w = self.v.takeAt(0).widget()
            if w:
                w.hide(); w.deleteLater()
        for label, icon, ok, detail in self.nodes:
            color, bg, state = ("#047857", "#ECFDF5", "يعمل") if ok else ("#BE123C", "#FFF1F2", "خلل") if ok is False else ("#475569", "#F1F5F9", "—")
            f = QFrame(); f.setObjectName("stline"); f.setStyleSheet("QFrame#stline{background:%s;border-radius:10px}" % bg)
            h = QHBoxLayout(f); h.setContentsMargins(8, 3, 8, 3)
            pm = QLabel(); pm.setPixmap(theme.lux(icon, 24).pixmap(24, 24)); h.addWidget(pm)
            name = QLabel("<b>%s</b>" % T(label)); h.addWidget(name)
            info = QLabel(str(detail)); info.setObjectName("hint"); info.setToolTip(str(detail)); info.setMinimumWidth(10); h.addWidget(info, 1)
            st = QLabel("● " + T(state)); st.setStyleSheet("color:%s;font-weight:800" % color); h.addWidget(st)
            self.v.addWidget(f)
        self.v.addStretch()


class ConnectionList(QWidget):
    """أجزاء البرنامج كأزرار بأيقونات في عمودين؛ الضغط يعرض شرح الجزء أسفلها."""
    def __init__(self, tree, parent=None):
        super().__init__(parent)
        name, desc, icon, self.children = tree
        nodes = [(name, desc, icon)]
        for n, d, ic, kids in self.children:
            nodes.append((n, d, ic)); nodes += [(a, b, c) for a, b, c, _ in kids]
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); grid = QGridLayout(); grid.setSpacing(4); v.addLayout(grid)
        self.about = QLabel(T(desc)); self.about.setObjectName("empnet"); self.about.setWordWrap(True); self.about.setStyleSheet("font-size:12px")
        for k, (n, d, ic) in enumerate(nodes):
            short = n.split(" (")[0]
            b = QPushButton(short); b.setObjectName("seg"); b.setIcon(theme.lux(ic[0], 22)); b.setIconSize(QSize(22, 22)); b.setToolTip("%s\n%s" % (n, d)); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, t="%s: %s" % (short, d): self.about.setText(t))
            grid.addWidget(b, k // 2, k % 2)
        v.addWidget(self.about); v.addStretch()


class ConnectionStatusPage(Page):
    """شجرة التربيط: قسمان. فوق فحص دفعة واحدة يوضّح حالة كل جزء مربوط بالبرنامج الآن (القاعدة، الترخيص،
    أجهزة البصمة، ربط الجوال، تيليجرام) بنقطة خضراء/حمراء. تحته شجرة ثابتة مفصّلة توضّح كيف كل وحدة بالكود
    مربوطة بالباقي فعلياً، لمين بده يفهم آلية عمل البرنامج من الداخل، لا بس حالتها اللحظية."""
    def __init__(self, repo, lc, win, version):
        super().__init__(repo, lc, "شجرة التربيط", "حالة اتصال كل جزء من البرنامج ببعضه، وكيف يعمل من الداخل بالتفصيل")
        self.win, self.version = win, version; self._head.hide()
        from . import galaxy
        # تصميم 10.11.0: تبويبان — «الوضع الحالي» (بطاقات حالة متحركة) و«شجرة الترابط» (المجرّة + لوحة جانبية)
        seg = QHBoxLayout(); seg.setSpacing(6); self._tabs = []
        from PySide6.QtWidgets import QStackedWidget
        self.stack = QStackedWidget()
        for i, t in enumerate(("الوضع الحالي", "شجرة الترابط")):
            b = QPushButton(T(t)); b.setObjectName("seg"); b.setCheckable(True); b.setMinimumHeight(38); b.setChecked(i == 0)
            b.clicked.connect(lambda _=False, k=i: self._tab(k)); seg.addWidget(b); self._tabs.append(b)
        seg.addStretch(); self.v.addLayout(seg)
        self.live = galaxy.LiveStatus(self.check_now, self.repair)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(self.live); self.stack.addWidget(sc)
        gw = QWidget(); gh = QHBoxLayout(gw); gh.setContentsMargins(0, 0, 0, 0); gh.setSpacing(16)
        self.galaxy = galaxy.Galaxy(); self.info = galaxy.InfoPanel(); gh.addWidget(self.info); gh.addWidget(self.galaxy, 1)
        self.galaxy.picked.connect(self._pick); self.stack.addWidget(gw)
        self.v.addWidget(self.stack, 1)
        # بيانات التوافق (اختبارات ونسخ سابقة): قائمة الحالة النصية والشجرة المفصّلة — غير ظاهرة
        self.circle = StatusList(); self.diagram = ConnectionList(CONNECTION_TREE)
        self._live = None; self._ok = {}
        self._render()

    def _tab(self, k):
        self.stack.setCurrentIndex(k)
        for i, b in enumerate(self._tabs):
            b.setChecked(i == k)

    def _pick(self, key):
        ok, txt = self._ok.get(key, (None, ""))
        self.info.show_node(key, txt, ok)

    def repair(self):
        """إصلاح آمن: يعيد إنشاء أي جدول أو عمود ناقص بالقاعدة (بلا حذف أي بيانات)، يفحص سلامة ملف
        SQLite نفسه، ويتأكد من وجود مجلدات البرنامج (تذكّر كلمات السر، إلخ). لا يلمس بيانات موجودة إطلاقاً."""
        if not pages.ask(self, "سيُعاد التحقق من كل جداول قاعدة البيانات وملفات البرنامج، ويُصلَح أي نقص تلقائياً، دون حذف أي بيانات موجودة. متابعة؟"):
            return
        from .. import schema, vault
        msgs = []
        try:
            schema.create(self.repo.db, force=True)
            msgs.append(T("تم التحقق من كل جداول القاعدة وإصلاح أي نقص فيها"))
        except Exception as e:
            msgs.append((T("تعذّر فحص/إصلاح الجداول: %s") % e))
        if self.repo.db.kind != "mssql":
            try:
                r = self.repo.db.one("PRAGMA integrity_check")
                ok = bool(r) and list(r.values())[0] == "ok"
                msgs.append(("✓ " if ok else "! ") + (T("ملف قاعدة البيانات سليم") if ok else T("فيه مشكلة بملف القاعدة - يُنصح بعمل نسخة احتياطية فوراً والتواصل مع الدعم")))
            except Exception as e:
                msgs.append((T("تعذّر فحص سلامة ملف القاعدة: %s") % e))
        try:
            os.makedirs(vault._dir(), exist_ok=True)
            msgs.append(T("مجلدات البرنامج موجودة وسليمة"))
        except Exception as e:
            msgs.append((T("تعذّر التأكد من مجلدات البرنامج: %s") % e))
        self.log("إصلاح ملفات النظام")
        say(self, "\n".join(msgs), any(m.startswith("✗") for m in msgs), "إصلاح ملفات النظام")
        self.refresh()

    def refresh(self):
        self._render()

    def check_now(self):
        from .. import zkdevice
        devs = self.repo.devices()

        def work():
            live = []
            for d in devs:
                steps = zkdevice.test(d)
                ok = steps[-1][1] if steps else False
                live.append((d["name"], ok, steps[-1][2] if steps else ""))
            try:
                self.repo.db.one("SELECT 1")
                db_ok, db_err = True, ""
            except Exception as e:
                db_ok, db_err = False, str(e)
            return {"devices": live, "db_ok": db_ok, "db_err": db_err}, None

        def done(res, err):
            self._render(res if not err else None)
            if err:
                say(self, "تعذّر إتمام الفحص: %s" % err, True)
        run_bg(self, lambda: work()[0], done)

    def _row(self, rows, label, icon, ok, detail):
        rows.append((label, icon, ok, detail))

    def _render(self, live=None):
        r, rows = self.repo, []
        kind = "SQL Server" if r.db.kind == "mssql" else "SQLite (%s)" % T("محلي")
        if live and "db_ok" in live:
            self._row(rows, "قاعدة البيانات", "db", live["db_ok"], kind + (" — " + T("متصلة") if live["db_ok"] else " · %s" % live["db_err"]))
        else:
            self._row(rows, "قاعدة البيانات", "db", True, kind + " — " + T("متصلة (البرنامج مفتوح ويعمل عليها الآن)"))
        i = self.lc.info or {}
        pn = self.lc.plan_text()[0] if hasattr(self.lc, "plan_text") else ""
        self._row(rows, "الترخيص", "key", bool(i), ((T("نشط: %s، حتى %s") % (T(pn), i.get("exp") or T("دائم"))) if pn else (T("نشط: حتى %s") % (i.get("exp") or T("دائم"))))
                  if i else T("غير مفعّل"))
        devs = r.devices()
        if not devs:
            self._row(rows, "أجهزة البصمة", "device", None, T("لا يوجد جهاز مضاف بعد"))
        elif live and "devices" in live:
            for name, ok, m in live["devices"]:
                self._row(rows, T("جهاز: %s") % name, "device", ok, m)
        else:
            for d in devs:
                self._row(rows, T("جهاز: %s") % d["name"], "device", None, "%s:%s · %s: %s" % (d["ip"], d["port"], T("آخر سحب"), d["last_sync"] or T("لم يُسحب بعد")))
        on = r.setting("mobile_enabled", "0") == "1"
        if on:
            from .. import mobile
            running = bool(self.win and getattr(self.win, "mobile", None))
            try:
                ndev = sum(1 for d in json.loads(r.setting("mobile_devices", "{}")).values() if d.get("active"))
            except ValueError:
                ndev = 0
            addr = mobile.lan_ip() if running else ""
            self._row(rows, "ربط الجوال", "phone", running, (T("يعمل على %s، %d جهاز مرتبط") % (addr, ndev)) if running else T("مفعّل في الإعدادات لكن الخادم متوقف"))
        else:
            self._row(rows, "ربط الجوال", "phone", None, T("غير مفعّل"))
        from .. import tgreport
        c = tgreport.conf(r)
        if c["token"]:
            e = r.setting("tg_last_error", "")
            self._row(rows, "تقارير تيليجرام", "telegram", not e, e or T("مضبوط، لا يوجد خطأ مسجّل"))
        else:
            self._row(rows, "تقارير تيليجرام", "telegram", None, T("غير مضبوط"))
        self._row(rows, "نسخة البرنامج", "settings", True, self.version)
        self.circle.set_nodes(rows)
        self._cards(rows, live)

    def _cards(self, rows, live):
        """بطاقات «الوضع الحالي» وحالة عقد المجرّة من نفس الفحص."""
        from datetime import datetime
        r = self.repo; devs = r.devices(); i = self.lc.info or {}
        if live and "devices" in live:
            on = sum(1 for _, ok, _m in live["devices"] if ok); dev_state = True if on == len(devs) and devs else ("warn" if on else False)
            dev_detail = " · ".join("%s %s" % (n, "✓" if ok else "✕") for n, ok, _m in live["devices"])
            dev_txt = "%d من %d متصلة" % (on, len(devs)); frac = on / max(1, len(devs))
        else:
            on = None; dev_state = None if not devs else "info"; frac = 1.0 if devs else 0
            dev_txt = "%d جهاز، اضغط «فحص الاتصال»" % len(devs) if devs else "لا يوجد جهاز"
            dev_detail = " · ".join("%s (%s)" % (d["name"], d["ip"]) for d in devs[:3]) or "أضف جهازاً من «أجهزة البصمة»"
        db_ok = True if not live else live.get("db_ok", True)
        kind = "SQL Server" if r.db.kind == "mssql" else "SQLite"
        n_emp = pages.emp_count(r)                       # 100.37.1: عدّ رخيص بدل تحميل كل الموظفين
        mob = next((x for x in rows if x[0] == "ربط الجوال"), None); tg = next((x for x in rows if x[0] == "تقارير تيليجرام"), None)
        from .. import automation as _au
        sync_min = _au.interval(r); auto_on = sync_min > 0
        last_bk = (r.setting("last_sched_backup", "") or "")[:16] or "—"
        cards = [("قاعدة البيانات", "db", db_ok, "متصلة" if db_ok else "خلل", "%s · %d موظف" % (kind, n_emp), 1.0 if db_ok else 0.1),
                 ("الترخيص", "key", bool(i), "فعّال" if i else "غير مفعّل", ("صالح حتى %s" % (i.get("exp") or "دائم")) if i else "فعّل البرنامج من «الترخيص»", 1.0 if i else 0.1),
                 ("أجهزة البصمة", "finger", dev_state, dev_txt, dev_detail, frac),
                 ("خادم الجوال", "phone", mob[2] if mob else None, "يعمل" if mob and mob[2] else ("متوقف" if mob and mob[2] is False else "غير مفعّل"), mob[3] if mob else "", 1.0 if mob and mob[2] else 0.15),
                 ("بوت تيليجرام", "telegram", tg[2] if tg else None, "متصل" if tg and tg[2] else ("خطأ" if tg and tg[2] is False else "غير مضبوط"), tg[3] if tg else "", 1.0 if tg and tg[2] else 0.15),
                 ("السحب التلقائي", "refresh", True if auto_on else None, (T("كل %d دقائق") % sync_min) if auto_on else "متوقف", r.setting("sync_status", "") or "آخر سحب: %s" % (max((d.get("last_sync") or "" for d in devs), default="") or "—"), 0.6 if auto_on else 0.1),
                 ("النسخ الاحتياطي", "save", True if last_bk != "—" else "warn", "آخر نسخة %s" % last_bk if last_bk != "—" else "لا توجد نسخة بعد", "نسخ مشفّرة بكلمة سر النسخ", 1.0 if last_bk != "—" else 0.3),
                 ("التحديث", "upload", "info", "الإصدار %s" % self.version, "اضغط للتحقق من شاشة «التحديث»", 1.0)]
        good = sum(1 for c in cards if c[2] is True)
        sub = T("%d من %d أجزاء تعمل بشكل سليم · آخر فحص %s") % (good, len(cards), datetime.now().strftime("%H:%M")) if live else T("%d من %d أجزاء تعمل · اضغط «فحص الاتصال الآن» لفحص حيّ") % (good, len(cards))
        events = []
        try:
            for a in r.audit_list(8):
                events.append((not any(w in str(a.get("what", "")) for w in ("تعذّر", "فشل")), str(a.get("what", "")), str(a.get("ts", ""))[11:16]))
        except Exception:
            pass
        self.live.set_cards(cards, sub, events)
        self._ok = {"devices": (cards[2][2] is True if cards[2][2] in (True, False) else None, cards[2][3]), "license": (cards[1][2], cards[1][3]),
                    "mobsrv": (cards[3][2], cards[3][3]), "mobapp": (cards[3][2], cards[3][3]), "tgbot": (cards[4][2], cards[4][3]), "tgrep": (cards[4][2], cards[4][3]),
                    "sync": (cards[5][2], cards[5][3]), "backup": (cards[6][2] is True, cards[6][3]), "update": (True, cards[7][3]), "crypto": (True, "مفعّل"),
                    "audit": (True, "يسجّل"), "perms": (True, "مطبّقة"), "users": (True, "%d مستخدم" % len(r.db.q("SELECT id FROM users"))), "bfile": (cards[6][2] is True, cards[6][3]),
                    "github": (None, "عند فحص التحديث")}
        self.galaxy.set_state({k: v[0] for k, v in self._ok.items() if v[0] in (True, False)})
        self._pick(self.galaxy.sel)


class UpdatePage(Page):
    """فحص تحديث جديد لـ AUREX HR PRO من مستودع عام مخصّص للتحديثات فقط، وتنزيله والتحقق من بصمته وتثبيته بصمت."""
    def __init__(self, repo, lc, win, version):
        super().__init__(repo, lc, "التحديث", "فحص نسخة جديدة من AUREX HR PRO وتثبيتها")
        self.win, self.version, self.info = win, version, None
        f = QFrame(); f.setObjectName("card"); v = QVBoxLayout(f)
        v.addWidget(QLabel("النسخة الحالية: <b>%s</b> · <span style='color:#7C3AED'><b>IT-OSAMA ZIDAN</b></span>" % __import__("zkdesk.verinfo", fromlist=["with_build"]).with_build(version)))
        self.status = QLabel("اضغط «فحص التحديثات» للتأكد من وجود نسخة أحدث."); self.status.setWordWrap(True); self.status.setObjectName("hint")
        self.notes = QLabel(""); self.notes.setWordWrap(True); self.notes.setTextFormat(Qt.PlainText)     # 100.30.1: ملاحظات غير موقّعة = نص صريح
        self.bar = pages.QProgressBar() if hasattr(pages, "QProgressBar") else None
        v.addWidget(self.status); v.addWidget(self.notes)
        row = QHBoxLayout()
        self.chk = icon_btn("فحص التحديثات", self.do_check, "refresh", "#0ea5e9", "#2563EB")
        self.go = icon_btn("تنزيل وتثبيت الآن", self.do_update, "download", "#2563EB", "#2563EB", primary=True); self.go.hide()
        row.addWidget(self.chk); row.addWidget(self.go); row.addStretch(); v.addLayout(row)
        self.v.addWidget(f); self.v.addStretch()

    def do_check(self):
        self.status.setText("جارٍ الفحص…"); self.go.hide(); self.notes.setText("")

        def done(info, err):
            if not selfupdate.UPDATE_REPO:
                self.status.setText("التحديث التلقائي غير مُفعَّل في هذه النسخة بعد."); return
            if err:
                self.status.setText("تعذّر الفحص: %s" % str(err)[:200]); return
            if info is None:
                if selfupdate.LAST_ERROR:
                    self.status.setText("تعذّر الوصول إلى خادم التحديث (%s). تحقّق من الإنترنت أو جدار الحماية وحاول مجدداً." % selfupdate.LAST_ERROR[:160])
                else:
                    self.status.setText("أنت على أحدث نسخة (%s)." % __import__("zkdesk.verinfo", fromlist=["display"]).display(self.version))
                return
            self.info = info
            self.status.setText("يوجد تحديث جديد: النسخة %s" % __import__("zkdesk.verinfo", fromlist=["display"]).display(info.get("version", ""))); self.notes.setText(info.get("notes", "")); self.go.show()
        pages.run_bg(self, lambda: selfupdate.check(self.version), done)

    def do_update(self):
        if not self.info:
            return
        if not pages.ask(self, "خذ نسخة احتياطية أولاً. سيُنزَّل التحديث ويُثبَّت (وافق على طلب صلاحية ويندوز) ثم يُعاد فتح البرنامج. متابعة؟"):
            return
        self.status.setText("جارٍ التنزيل…"); self.go.setEnabled(False)

        def done(path, err):
            if err:
                say(self, str(err), True, "التحديث"); self.go.setEnabled(True); return
            self.status.setText("اكتمل التنزيل. يُغلق البرنامج الآن ويُثبَّت التحديث…")
            try:
                selfupdate.install_and_restart(path)
            except selfupdate.UpdateError as e:              # 100.29.2: الملف تغيّر بعد التحقق
                say(self, str(e), True, "التحديث"); self.go.setEnabled(True)
        pages.run_bg(self, lambda: selfupdate.download(self.info), done)


class HelpPage(Page):
    """مركز المساعدة (مصوَّر): لكل موضوع لقطة حيّة من الصفحة الفعلية + خطوات مرقّمة تتنقّل بينها، وحفظ اللقطة كصورة."""
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "مركز المساعدة", "شروحات مصوّرة خفيفة خطوة بخطوة")
        from .. import helpcenter
        self.hc = helpcenter; self.step = 0
        h = QHBoxLayout(); self.lst = QListWidget(); self.lst.setObjectName("side"); self.lst.setMaximumWidth(260)
        for _, title, desc, *_r in helpcenter.TOPICS:
            it = QListWidgetItem(T(title)); it.setToolTip(T(desc)); self.lst.addItem(it)
        right = QVBoxLayout()
        self.title_l = QLabel(""); self.title_l.setObjectName("title")
        self.shot = QLabel(""); self.shot.setAlignment(Qt.AlignCenter); self.shot.setMinimumHeight(260); self.shot.setObjectName("card")
        self.steps = QTextBrowser(); self.steps.setMaximumHeight(170)
        nav = QHBoxLayout()
        self.prev = QPushButton(T("◀ السابق")); self.next = QPushButton(T("التالي ▶")); self.save = QPushButton(T("حفظ اللقطة كصورة"))
        self.prev.clicked.connect(lambda: self.go(-1)); self.next.clicked.connect(lambda: self.go(1)); self.save.clicked.connect(self.save_shot)
        self.pos = QLabel(""); nav.addWidget(self.prev); nav.addWidget(self.pos); nav.addWidget(self.next); nav.addStretch(); nav.addWidget(self.save)
        right.addWidget(self.title_l); right.addWidget(self.shot, 1); right.addLayout(nav); right.addWidget(self.steps)
        h.addWidget(self.lst); h.addLayout(right, 1); self.v.addLayout(h, 1)
        self.lst.currentRowChanged.connect(self.show_topic); self.lst.setCurrentRow(0)
        self._pm = None

    def _capture(self, section):
        win = self.window(); pg = getattr(win, "pages", {}).get(section) if win is not self else None
        if pg is None:
            return None
        return pg.grab()

    def show_topic(self, i):
        if not (0 <= i < len(self.hc.TOPICS)):
            return
        self.cur = self.hc.TOPICS[i]; self.step = 0
        self.title_l.setText(T(self.cur[1])); vis = self.hc.VISUAL.get(self.cur[0])
        self._pm = self._capture(vis[0]) if vis else None
        if self._pm is not None and not self._pm.isNull():
            self.shot.setPixmap(self._pm.scaledToWidth(min(760, max(380, self.shot.width() - 20)), Qt.SmoothTransformation))
        else:
            self.shot.setPixmap(QPixmap()); self.shot.setText(T("افتح القسم المعني ليظهر هنا بلقطته الحيّة."))
        self.render_steps()

    def render_steps(self):
        vis = self.hc.VISUAL.get(self.cur[0]); lines = vis[1] if vis else [self.cur[4]]
        out = []
        for n, t in enumerate(lines):
            on = n == self.step
            out.append("<p style='margin:3px;%s'><span style='background:%s;color:#fff;border-radius:9px;padding:1px 7px'>%d</span> &nbsp;%s</p>" % ("font-weight:700;" if on else "color:#64748B;", "#B8892B" if on else "#94A3B8", n + 1, T(t)))
        from ..i18n import get_lang                                        # 101.1.0: اتجاه النص حسب لغة الواجهة
        self.steps.setHtml("<body dir='%s' style='font-size:11pt'><p><i>%s</i></p>%s</body>" % ("ltr" if get_lang() == "en" else "rtl", T(self.cur[2]), "".join(out)))
        self.pos.setText("%d / %d" % (self.step + 1, len(lines))); self.prev.setEnabled(self.step > 0); self.next.setEnabled(self.step < len(lines) - 1)

    def go(self, d):
        vis = self.hc.VISUAL.get(self.cur[0]); n = len(vis[1]) if vis else 1
        self.step = max(0, min(n - 1, self.step + d)); self.render_steps()

    def save_shot(self):
        if self._pm is None or self._pm.isNull():
            return
        from PySide6.QtWidgets import QFileDialog
        p, _ = QFileDialog.getSaveFileName(self, T("حفظ اللقطة كصورة"), "help_%s.png" % self.cur[0], "PNG (*.png)")
        if p:
            self._pm.save(p, "PNG")


# ------------------------------------------------------------------ بيانات الشركة واتصل بنا
def company_logo_path():
    """مسار شعار الشركة المرفوع من المستخدم (إن وُجد) — يُستخدم لاحقاً كرأس للتقارير/قسائم الرواتب."""
    from ..mobile import data_dir
    for ext in ("png", "jpg", "jpeg"):
        p = os.path.join(data_dir(), "company_logo." + ext)
        if os.path.exists(p):
            return p
    return ""


class CompanyInfoPage(Page):
    """بيانات الشركة (الاسم/الشعار/العنوان/الهاتف/تفاصيل إضافية) + نص "اتصل بنا" — تُقرأ لاحقاً من أي
    مكان بالبرنامج (رأس التقارير وقسائم الرواتب وصفحات الموظفين) عبر repo.setting(). طلب المستخدم المباشر:
    "نضيف فوق في الملفات بيانات الشركة كاملة... وفي نفس الملفات نكتب اتصل بنا"."""
    FIELDS = (("company_name", "اسم الشركة"), ("company_address", "العنوان"), ("company_phone", "رقم الهاتف"),
              ("company_email", "البريد الإلكتروني"), ("company_tax_no", "الرقم الضريبي / السجل التجاري"))

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "بيانات الشركة", "تظهر لاحقاً في رأس التقارير وقسائم الرواتب، اتصل بنا تظهر للموظفين")
        gb1 = QGroupBox(T("بيانات الشركة")); v1 = QVBoxLayout(gb1)
        row = QHBoxLayout(); self.logo_prev = QLabel(); self.logo_prev.setFixedSize(84, 84); self.logo_prev.setAlignment(Qt.AlignCenter)
        self.logo_prev.setStyleSheet("border:1px solid #cbd5e1;border-radius:8px;background:#f8fafc")
        row.addWidget(self.logo_prev)
        # 100.39.1: أيقونات البرنامج الموحّدة بدل الإيموجي
        col = QVBoxLayout(); col.addWidget(icon_btn("رفع شعار الشركة", self.pick_logo, "upload", "", "", perm="backup")); col.addWidget(icon_btn("إزالة الشعار", self.rm_logo, "trash", "", "", perm="backup"))
        row.addLayout(col); row.addStretch(); v1.addLayout(row)
        f1 = rtl_form(QFormLayout()); self.fields = {}
        for k, lbl in self.FIELDS:
            w = QLineEdit(); self.fields[k] = w; f1.addRow(lbl, w)
        self.details = QPlainTextEdit(); self.details.setPlaceholderText("أي تفاصيل إضافية عن الشركة (نشاطها، فروعها،…)")
        f1.addRow("تفاصيل إضافية", self.details)
        v1.addLayout(f1)
        self.v.addWidget(gb1)

        gb2 = QGroupBox(T("اتصل بنا")); v2 = QVBoxLayout(gb2)
        self.contact = QPlainTextEdit(); self.contact.setPlaceholderText("نص يظهر للموظفين كوسيلة تواصل مع الشركة (هاتف/واتساب/بريد/ساعات العمل)")
        v2.addWidget(self.contact); self.v.addWidget(gb2)

        self.v.addWidget(btn("حفظ", self.save, perm="backup")); self.v.addStretch(); self.refresh()

    def pick_logo(self):
        if not self.need("backup"):
            return
        path, _ = QFileDialog.getOpenFileName(self, T("اختر شعار الشركة"), "", "Images (*.png *.jpg *.jpeg)")
        if not path:
            return
        from ..mobile import data_dir
        ext = path.rsplit(".", 1)[-1].lower()
        if ext not in ("png", "jpg", "jpeg"):
            return say(self, "صيغة الصورة غير مدعومة (png/jpg فقط)", True)
        self.rm_logo(ask_confirm=False)
        dest = os.path.join(data_dir(), "company_logo." + ext)
        with open(path, "rb") as src, open(dest, "wb") as out:
            out.write(src.read())
        self.log("رفع شعار الشركة"); self.refresh()

    def rm_logo(self, ask_confirm=True):
        p = company_logo_path()
        if not p:
            return
        if ask_confirm and not self.need("backup"):
            return
        try:
            os.remove(p)
        except OSError:
            pass
        self.refresh()

    def refresh(self):
        for k, _ in self.FIELDS:
            self.fields[k].setText(self.repo.setting(k, ""))
        self.details.setPlainText(self.repo.setting("company_details", ""))
        self.contact.setPlainText(self.repo.setting("contact_us", ""))
        p = company_logo_path()
        if p:
            self.logo_prev.setPixmap(QPixmap(p).scaled(80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.logo_prev.clear(); self.logo_prev.setText(T("بلا شعار"))

    def save(self):
        if not self.need("backup"):
            return
        for k, _ in self.FIELDS:
            self.repo.set_setting(k, self.fields[k].text().strip())
        self.repo.set_setting("company_details", self.details.toPlainText().strip())
        self.repo.set_setting("contact_us", self.contact.toPlainText().strip())
        self.log("تعديل بيانات الشركة"); say(self, "تم الحفظ")


class DbSettingsPage(Page):
    """إعدادات قاعدة البيانات: معلومات، الفتح التلقائي، كلمة السر، النسخ الاحتياطي وجدولته، الاسترجاع.
    تُقفل بكلمة سر القاعدة (التي وُضعت أول مرة)؛ تغيير الكلمة والاسترجاع يطلبانها من جديد، وكل شيء يُسجَّل بسجل التدقيق."""
    UNLOCK_MIN = 5

    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "إعدادات قاعدة البيانات", "لا يتغيّر شيء هنا إلا بكلمة سر القاعدة")
        from .. import dbsettings
        self.win, self.ds, self._until = win, dbsettings, 0
        self.gate = QFrame(); self.gate.setObjectName("card"); gv = QVBoxLayout(self.gate); gv.setContentsMargins(24, 20, 24, 20); gv.setSpacing(10)
        t = QLabel(T("أدخل كلمة سر قاعدة البيانات لفتح الإعدادات")); t.setStyleSheet("font-size:16px;font-weight:800"); gv.addWidget(t)
        self.gpw = QLineEdit(); self.gpw.setEchoMode(QLineEdit.Password); self.gpw.setPlaceholderText(T("كلمة سر قاعدة البيانات")); self.gpw.returnPressed.connect(self.unlock); gv.addWidget(self.gpw)
        gb = icon_btn("فتح الإعدادات", self.unlock, "lock", "#2563EB", "#2563EB", primary=True); gv.addWidget(gb); self.v.addWidget(self.gate)
        self.gate.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)            # 100.39.1: بطاقة القفل بحجمها مش ممطوطة
        self.box = QWidget(); bv = QVBoxLayout(self.box); bv.setContentsMargins(0, 0, 0, 0); bv.setSpacing(10); self.v.addWidget(self.box, 1)
        self.v.addStretch(0)                                       # 100.39.1: وهي مقفلة، الفراغ بيروح لتحت مش بين اللافتة والبطاقة
        # معلومات
        self.card_info = QFrame(); self.card_info.setObjectName("card"); fi = rtl_form(QFormLayout(self.card_info))
        self.l_kind, self.l_where, self.l_size, self.l_rows = QLabel(), QLabel(), QLabel(), QLabel()
        for w in (self.l_kind, self.l_where, self.l_size, self.l_rows):
            w.setStyleSheet("font-weight:700"); w.setTextInteractionFlags(Qt.TextSelectableByMouse)
        fi.addRow(T("نوع القاعدة"), self.l_kind); fi.addRow(T("الموضع"), self.l_where); fi.addRow(T("الحجم"), self.l_size); fi.addRow(T("المحتوى"), self.l_rows); bv.addWidget(self.card_info)
        # الفتح
        c2 = QFrame(); c2.setObjectName("card"); f2 = rtl_form(QFormLayout(c2))
        self.ask = QCheckBox(T("اطلب كلمة سر القاعدة عند كل تشغيل (بدل الفتح التلقائي)")); f2.addRow(self.ask)
        r2 = QHBoxLayout(); r2.addWidget(icon_btn("حفظ خيار الفتح", self.save_open, "save", "#2563EB", "#2563EB", primary=True)); r2.addWidget(icon_btn("تغيير كلمة سر القاعدة", self.change_pw, "key", "#f59e0b", "#2563EB")); r2.addStretch(); f2.addRow(r2); bv.addWidget(c2)
        # النسخ
        c3 = QFrame(); c3.setObjectName("card"); f3 = rtl_form(QFormLayout(c3))
        self.dirlbl = QLabel(); self.dirlbl.setWordWrap(True); self.dirlbl.setObjectName("hint"); f3.addRow(T("مجلد النسخ"), self.dirlbl)
        self.bk_close = QCheckBox(T("نسخة تلقائية كاملة عند إغلاق البرنامج")); f3.addRow(self.bk_close)
        self.bk_every = QSpinBox(); self.bk_every.setRange(0, 168); self.bk_every.setSpecialValueText(T("معطّل")); self.bk_every.setSuffix(" " + T("ساعة")); f3.addRow(T("نسخة تلقائية كل"), self.bk_every)
        self.bk_keep = QSpinBox(); self.bk_keep.setRange(3, 60); self.bk_keep.setSuffix(" " + T("نسخة")); f3.addRow(T("عدد النسخ المحفوظة"), self.bk_keep)
        r3 = QHBoxLayout()
        for text, fn, ic, c1, cc in (("حفظ إعدادات النسخ", self.save_bk, "save", "#2563EB", "#2563EB"), ("نسخة الآن", self.bk_now, "save", "#10b981", "#0ea5e9"),
                                     ("تغيير المجلد", self.bk_dir, "edit", "#f59e0b", "#ca8a04"), ("استرجاع من ملف", self.bk_restore, "refresh", "#0ea5e9", "#2563EB")):
            r3.addWidget(icon_btn(text, fn, ic, c1, cc, primary=(ic == "save" and c1 == "#2563EB")))
        r3.addStretch(); f3.addRow(r3); bv.addWidget(c3)
        self.lst = QListWidget(); self.lst.setMaximumHeight(150); self.lst.itemDoubleClicked.connect(self.bk_pick); bv.addWidget(QLabel(T("آخر النسخ (انقر مرتين للاسترجاع):"))); bv.addWidget(self.lst)
        self.paths = []; self.box.hide()

    # ---- القفل
    def _open(self):
        import time
        return self.box.isVisible() and time.time() < self._until

    def unlock(self):
        import time
        from .app import DBKEY_FILE
        if not self.ds.verify(DBKEY_FILE, self.gpw.text()):
            self.log("محاولة فاشلة لفتح إعدادات قاعدة البيانات"); return say(self, "كلمة سر قاعدة البيانات غير صحيحة.", True, "إعدادات القاعدة")
        self.gpw.clear(); self._until = time.time() + self.UNLOCK_MIN * 60; self.gate.hide(); self.box.show(); self.log("فتح إعدادات قاعدة البيانات"); self.refresh()

    def hideEvent(self, e):
        self._until = 0; self.box.hide(); self.gate.show(); super().hideEvent(e)

    def _guard(self, reconfirm=False):
        """يتأكد أن الجلسة مفتوحة (وتنتهي بعد دقائق)؛ reconfirm يطلب الكلمة من جديد للإجراءات الحسّاسة."""
        import time
        from .app import DBKEY_FILE
        if not self.need("dbsettings"):
            return False
        if time.time() >= self._until:
            self.box.hide(); self.gate.show(); say(self, "انتهت جلسة الإعدادات، أدخل كلمة المرور من جديد.", True, "إعدادات القاعدة"); return False
        if reconfirm:
            pw = ask_password(self, "تأكيد", "أدخل كلمة سر قاعدة البيانات لتأكيد هذا الإجراء:")
            if pw is None or not self.ds.verify(DBKEY_FILE, pw):
                if pw is not None:
                    say(self, "كلمة سر القاعدة غير صحيحة.", True, "إعدادات القاعدة")
                return False
            self._pw = pw
        self._until = time.time() + self.UNLOCK_MIN * 60
        return True

    # ---- العرض
    def refresh(self):
        from .app import CONN_FILE
        if not self._open():
            return
        i = self.ds.info(self.repo, CONN_FILE)
        self.l_kind.setText(i["kind"]); self.l_where.setText(i["where"] or "—"); self.l_size.setText("%.1f MB" % i["size_mb"])
        self.l_rows.setText("%d %s  ·  %d %s" % (i["employees"], T("موظف"), i["punches"], T("بصمة")))
        self.ask.setChecked(self.ds.ask_always()); self.bk_close.setChecked(self.repo.setting("auto_backup", "1") == "1")
        self.bk_every.setValue(int(self.repo.num_setting("backup_every_h", 0))); self.bk_keep.setValue(int(self.repo.num_setting("backup_keep", 10)))
        d = backup.backup_dir(); self.dirlbl.setText(d + (("   " + T("(متزامن مع السحابة)")) if backup.is_cloud_synced(d) else ""))
        self.lst.clear(); self.paths = []
        for name, ts, kb, fp in backup.list_backups()[:15]:
            self.lst.addItem("%s     %s     %d KB" % (name, ts, kb)); self.paths.append(fp)

    # ---- الإجراءات
    def save_open(self):
        if not self._guard(True):
            return
        on = self.ask.isChecked()
        ok = self.ds.set_ask_always(on, self._pw)
        self.log("إعدادات القاعدة: %s" % ("طلب كلمة المرور عند كل تشغيل" if on else "فتح تلقائي"))
        say(self, "سيُطلب إدخال كلمة المرور عند كل تشغيل." if on else ("تم تفعيل الفتح التلقائي." if ok else "تعذّر تفعيل الفتح التلقائي على هذا الجهاز (يعمل على ويندوز فقط)."), not (on or ok), "إعدادات القاعدة")

    def change_pw(self):
        from .app import DBKEY_FILE
        if not self._guard(True):
            return
        new = ask_password(self, "قاعدة البيانات", "كلمة المرور الجديدة (%d أحرف على الأقل):" % dbpass.MIN_LEN)
        if not new:
            return
        again = ask_password(self, "قاعدة البيانات", "أعد كتابة كلمة المرور الجديدة:")
        if again != new:
            return say(self, "الكلمتان غير متطابقتين.", True, "قاعدة البيانات")
        try:
            self.ds.change_password(DBKEY_FILE, self._pw, new)
        except Exception as e:
            return say(self, "تعذّر التغيير: %s" % (str(e) if isinstance(e, ValueError) else "خطأ"), True, "قاعدة البيانات")
        self.log("تغيير كلمة سر قاعدة البيانات"); say(self, "تم تغيير كلمة سر القاعدة وتحديث الفتح التلقائي.", False, "قاعدة البيانات")

    def save_bk(self):
        if not self._guard(True):
            return
        self.repo.set_setting("auto_backup", "1" if self.bk_close.isChecked() else "0"); self.repo.set_setting("backup_every_h", self.bk_every.value()); self.repo.set_setting("backup_keep", self.bk_keep.value())
        self.log("إعدادات القاعدة: النسخ التلقائي (عند الإغلاق=%s، كل %d ساعة، الاحتفاظ بـ %d)" % (self.bk_close.isChecked(), self.bk_every.value(), self.bk_keep.value()))
        say(self, "تم حفظ إعدادات النسخ.", False, "إعدادات القاعدة")

    def bk_now(self):
        if self._guard():
            do_backup(self, self.repo, None, "all", self.username); self.refresh()

    def bk_dir(self):
        if not self._guard(True):
            return
        d = QFileDialog.getExistingDirectory(self, "اختر مجلد النسخ الاحتياطي", backup.backup_dir())
        if not d:
            return
        ok, err = backup.set_backup_dir(d)
        if not ok:
            return say(self, "تعذّر الكتابة في هذا المجلد:\n%s" % err, True, "مجلد النسخ")
        self.log("إعدادات القاعدة: تغيير مجلد النسخ إلى %s" % d); self.refresh()

    def bk_restore(self, path=None):
        if not self._guard(True):
            return
        n = do_restore(self, self.repo, None, "الكل", self.username, path if isinstance(path, str) else None)
        if n is not None and self.win:
            self.win.after_restore(None)

    def bk_pick(self, item):
        self.bk_restore(self.paths[self.lst.row(item)])
