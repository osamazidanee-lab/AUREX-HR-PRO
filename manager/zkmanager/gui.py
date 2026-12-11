"""مدير التراخيص - برنامج سطح مكتب أصلي (PySide6). بلا ويب ولا خادم محلي.
المفتاح الخاص يبقى في ملف مشفّر بكلمة سرك؛ سجل العملاء مشفّر أيضاً. بوت تيليجرام يعمل داخل البرنامج ويبقى بأيقونة قرب الساعة."""
import csv, io, os, sys, time
from datetime import date, datetime
from PySide6.QtCore import QEvent, QObject, QSize, QTimer, Qt, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (QInputDialog, QAbstractItemView, QApplication, QHeaderView, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QTextBrowser,
                               QPushButton, QSpinBox, QStackedWidget, QSystemTrayIcon, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QMenu)
from zkapp import licformat as lf
from . import guide, mailer, mail_bot, store, telegram_bot, theme, updater
from .widgets import Clock, Tile, stat_card
from .telegram_bot import add_months

APP_NAME = "AUREX HR PRO"
APP_TITLE = "AUREX HR PRO - مدير التراخيص"
VERSION = "6.1.0"
IDLE_LOCK = 15 * 60
STL = {"active": "ساري", "soon": "قريب الانتهاء", "expired": "منتهي", "archived": "مؤرشف"}
STCOL = {"active": "#0a7a4a", "soon": "#c47a00", "expired": "#c0293f", "archived": "#777777"}


def ar(bb):
    for std, text in ((QDialogButtonBox.Ok, "موافق"), (QDialogButtonBox.Cancel, "إلغاء"), (QDialogButtonBox.Save, "حفظ"), (QDialogButtonBox.Close, "إغلاق")):
        b = bb.button(std)
        if b:
            b.setText(text)
    return bb


def say(parent, text, error=False, title=APP_TITLE):
    (QMessageBox.warning if error else QMessageBox.information)(parent, title, text)


def ask(parent, text):
    return QMessageBox.question(parent, "تأكيد", text) == QMessageBox.Yes


def copy(text):
    QGuiApplication.clipboard().setText(text)


def code_box(text):
    w = QPlainTextEdit(text); w.setReadOnly(True); w.setFont(QFont("Consolas", 9)); w.setMaximumHeight(110)
    w.setLayoutDirection(Qt.LeftToRight); return w


# ------------------------------------------------------------------ دخول / إعداد
class PasswordDialog(QDialog):
    def __init__(self, first=False, locked=False):
        super().__init__()
        self.first, self.seed = first, None
        self.setWindowTitle(APP_NAME + (" - الإعداد الأول" if first else " - دخول"))
        self.resize(440, 260)
        f = QFormLayout(self); f.setContentsMargins(24, 20, 24, 20); f.setSpacing(10)
        mark = QLabel(); mark.setPixmap(theme.logo(72, "#17141F")); mark.setAlignment(Qt.AlignCenter); f.addRow(mark)
        name = QLabel(APP_NAME); name.setObjectName("title"); name.setAlignment(Qt.AlignCenter); name.setLayoutDirection(Qt.LeftToRight); f.addRow(name)
        msg = ("اختر كلمة سر المالك (10 أحرف فأكثر). تُنشأ بها مفتاحك الخاص ولا تُسترجع إن ضاعت." if first else
               ("انتهت جلسة الخمول. أدخل كلمة السر لمتابعة العمل." if locked else "أدخل كلمة سر المالك."))
        l = QLabel(msg); l.setWordWrap(True); f.addRow(l)
        self.p, self.p2 = QLineEdit(), QLineEdit()
        for w in (self.p, self.p2):
            w.setEchoMode(QLineEdit.Password)
        f.addRow("كلمة السر", self.p)
        if first:
            f.addRow("تأكيد كلمة السر", self.p2)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)); bb.accepted.connect(self.go); bb.rejected.connect(self.reject); f.addRow(bb)
        if first:
            kb = QPushButton("🔑 استيراد مفتاح المالك (ملف .zkowner) — لتطابق مفتاح البرنامج"); kb.clicked.connect(self.import_owner); f.addRow(kb)
            self.kl = QLabel(""); self.kl.setStyleSheet("color:#15803d"); f.addRow(self.kl)
            rb = QPushButton("♻️ استرجاع من ملف نسخة (.zkvault) — نقل من جهاز آخر"); rb.clicked.connect(self.restore_file); f.addRow(rb)
            last = store.list_backups()
            if last:
                lb = QLabel("وُجدت نسخ سابقة في %s (آخرها %s). الأفضل استرجاعها بدل إنشاء مفتاح جديد." % (store.backup_dir(), last[0][1])); lb.setWordWrap(True); lb.setStyleSheet("color:#b45309"); f.addRow(lb)
        self.fails, self.block = 0, 0.0

    def import_owner(self):
        p, _ = QFileDialog.getOpenFileName(self, "اختر ملف مفتاح المالك", "", "ZK owner key (*.zkowner)")
        if not p:
            return
        ph, ok = QInputDialog.getText(self, "عبارة المفتاح", "اكتب عبارة المفتاح (XXXXX-XXXXX-XXXXX-XXXXX):", QLineEdit.Normal)
        if not ok:
            return
        try:
            self.seed = store.read_owner_file(p, ph)
        except store.BadPassword:
            return say(self, "العبارة غير صحيحة", True)
        except ValueError as e:
            return say(self, str(e), True)
        self.kl.setText("✔ تم تحميل مفتاح المالك — سيُستعمل عند الإنشاء. أكمل كلمة السر ثم موافق.")

    def restore_file(self):
        p, _ = QFileDialog.getOpenFileName(self, "اختر ملف النسخة", store.backup_dir(), "ZK vault (*.zkvault *.zkmbackup)")
        if not p:
            return
        pw = self.p.text()
        if not pw:
            return say(self, "اكتب كلمة سر تلك النسخة (كلمة سر المالك القديمة) في خانة كلمة السر ثم أعد الضغط.", True)
        try:
            store_v.import_backup(open(p, "rb").read(), pw)
        except store.BadPassword:
            return say(self, "كلمة السر غير صحيحة لهذه النسخة", True)
        except Exception:
            return say(self, "ملف النسخة غير صالح", True)
        self.restored = True; self.accept()

    def go(self):
        pw = self.p.text()
        try:
            if self.first:
                if pw != self.p2.text():
                    return say(self, "كلمتا السر غير متطابقتين", True)
                try:
                    store_v.create(pw, seed=self.seed)
                except store.BackupsExist:
                    if not ask(self, "⚠️ وُجدت نسخ احتياطية سابقة لمفتاحك.\nإنشاء مفتاح جديد يبطل كل أكواد العملاء الحالية وكل البرامج المثبّتة عندهم.\n\nالأفضل الإلغاء واستعمال «استرجاع من ملف نسخة». هل تريد فعلاً إنشاء مفتاح جديد؟") or \
                       not ask(self, "تأكيد أخير: سيتوقف تفعيل كل عملائك الحاليين. متابعة؟"):
                        return
                    store_v.create(pw, force=True, seed=self.seed)
            else:
                if time.time() < self.block:
                    return say(self, "محاولات كثيرة. انتظر %d ثانية." % (self.block - time.time()), True)
                store_v.unlock(pw)
        except store.BadPassword:
            self.fails += 1
            if self.fails >= 5:
                self.fails, self.block = 0, time.time() + 60
            return say(self, "كلمة السر غير صحيحة", True)
        except ValueError as e:
            return say(self, str(e), True)
        self.accept()


def fix_key_mismatch(parent):
    """يعرض استيراد مفتاح المالك إن لم يطابق مفتاح المدير مفتاح البرامج المبنية. يرجع True إن صار مطابقاً."""
    from .expected_key import EXPECTED_PUB
    if store_v.matches_program():
        return True
    mine, want = store_v.key_id(), lf.key_id(lf.b32d(EXPECTED_PUB))
    if not ask(parent, "⚠️ مفتاح هذا المدير (%s) لا يطابق مفتاح البرنامج (%s).\n\nلهذا يظهر في البرنامج «التوقيع لا يطابق مفتاح هذا البرنامج» مهما أصدرت من أكواد.\n\nاضغط «نعم» لاستيراد مفتاح المالك الآن (ملف owner_key.zkowner + العبارة). أكواد العملاء السابقة ستبطل وتُصدر لهم أكواد جديدة." % (mine, want)):
        return False
    p, _ = QFileDialog.getOpenFileName(parent, "اختر ملف مفتاح المالك", "", "ZK owner key (*.zkowner)")
    if not p:
        return False
    ph, ok = QInputDialog.getText(parent, "عبارة المفتاح", "اكتب عبارة المفتاح (XXXXX-XXXXX-XXXXX-XXXXX):", QLineEdit.Normal)
    if not ok:
        return False
    try:
        store_v.replace_key(store.read_owner_file(p, ph))
    except store.BadPassword:
        say(parent, "العبارة غير صحيحة", True); return False
    except ValueError as e:
        say(parent, str(e), True); return False
    if store_v.matches_program():
        say(parent, "✔ تمت المطابقة. بصمة المدير الآن %s — نفس بصمة البرنامج. أصدر أكواداً جديدة وجرّب." % store_v.key_id()); return True
    say(parent, "الملف صحيح لكنه لا يطابق مفتاح هذه النسخة من البرامج (%s)." % store_v.key_id(), True); return False


store_v = None      # Vault المشترك
BOT = None
MAILBOT = None


# ------------------------------------------------------------------ نموذج الإصدار
class LicenseForm(QWidget):
    """إصدار ترخيص جديد أو تجديد/تعديل (cust != None)."""
    def __init__(self, on_issued):
        super().__init__()
        self.on_issued, self.cid = on_issued, None
        v = QVBoxLayout(self)
        g = QGroupBox("لصق طلب العميل (من البريد أو تيليجرام)"); gv = QVBoxLayout(g)
        self.paste = QPlainTextEdit(); self.paste.setMaximumHeight(90); gv.addWidget(self.paste)
        b = QPushButton("قراءة الطلب وتعبئة النموذج"); b.clicked.connect(self.read_request); gv.addWidget(b); v.addWidget(g)
        f = QFormLayout()
        self.customer, self.mid, self.phone, self.email, self.notes = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.mid.setPlaceholderText("XXXX-XXXX-XXXX"); self.mid.setLayoutDirection(Qt.LeftToRight)
        for lbl, w in (("اسم العميل", self.customer), ("رقم الجهاز", self.mid), ("الهاتف", self.phone), ("البريد", self.email), ("ملاحظات", self.notes)):
            f.addRow(lbl, w)
        self.mode = QComboBox(); self.mode.addItem("عدد أشهر", "months"); self.mode.addItem("تاريخ محدد", "date"); self.mode.addItem("بلا انتهاء", "never")
        self.months = QSpinBox(); self.months.setRange(1, 120); self.months.setValue(12)
        self.date = QDateEdit(); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd"); self.date.setDate(add_months(date.today(), 12))
        row = QHBoxLayout(); [row.addWidget(w) for w in (self.mode, self.months, self.date)]; f.addRow("مدة الترخيص", row)
        self.max_emp, self.max_dev = QSpinBox(), QSpinBox()
        self.max_emp.setRange(0, 65535); self.max_dev.setRange(0, 255)
        self.max_emp.setSpecialValueText("غير محدود"); self.max_dev.setSpecialValueText("غير محدود")
        f.addRow("حد الموظفين", self.max_emp); f.addRow("حد الأجهزة", self.max_dev)
        v.addLayout(f)
        g2 = QGroupBox("الميزات"); gl = QGridLayout(g2)
        self.preset = QComboBox(); [self.preset.addItem(n, k) for k, (n, _) in lf.PRESETS.items()]; self.preset.setCurrentIndex(list(lf.PRESETS).index("full"))
        self.preset.currentIndexChanged.connect(self.apply_preset); gl.addWidget(QLabel("باقة جاهزة:"), 0, 0); gl.addWidget(self.preset, 0, 1)
        self.feats = {}
        for i, (k, name) in enumerate(lf.FEATURES):
            cb = QCheckBox(name); self.feats[k] = cb; gl.addWidget(cb, 1 + i // 2, i % 2)
        v.addWidget(g2)
        self.issue_btn = QPushButton("إصدار الترخيص"); self.issue_btn.setObjectName("primary"); self.issue_btn.clicked.connect(self.issue); v.addWidget(self.issue_btn)
        self.mode.currentIndexChanged.connect(self.sync_mode); self.apply_preset(); self.sync_mode()

    def sync_mode(self):
        m = self.mode.currentData(); self.months.setVisible(m == "months"); self.date.setVisible(m == "date")

    def apply_preset(self):
        sel = lf.PRESETS[self.preset.currentData()][1]
        for k, cb in self.feats.items():
            cb.setChecked(k in sel)

    def read_request(self):
        try:
            d = lf.parse_request(self.paste.toPlainText())
        except lf.LicError as e:
            return say(self, str(e), True)
        self.customer.setText(d["customer"]); self.mid.setText(d["mid"]); self.phone.setText(d["phone"]); self.email.setText(d["email"])

    def load(self, c=None, prefill=None):
        """يفرّغ النموذج أو يعبّئه من عميل موجود (تجديد)."""
        self.cid = c["id"] if c else None
        d = c or prefill or {}
        self.customer.setText(d.get("customer", "")); self.mid.setText(d.get("mid", "")); self.phone.setText(d.get("phone", ""))
        self.email.setText(d.get("email", "")); self.notes.setText(d.get("notes", ""))
        self.max_emp.setValue(0 if not c or c["max_emp"] >= 65535 else c["max_emp"]); self.max_dev.setValue(0 if not c or c["max_dev"] >= 255 else c["max_dev"])
        if c:
            for k, cb in self.feats.items():
                cb.setChecked(k in c["features"])
            self.mode.setCurrentIndex(2 if not c.get("exp") else 1)
            if c.get("exp"):
                self.date.setDate(date.fromisoformat(c["exp"]))
        else:
            self.mode.setCurrentIndex(0); self.apply_preset()
        self.issue_btn.setText("تجديد / تعديل الترخيص" if c else "إصدار الترخيص")
        self.mid.setReadOnly(bool(c))

    def expiry(self):
        m = self.mode.currentData()
        if m == "never":
            return None
        d = add_months(date.today(), self.months.value()) if m == "months" else self.date.date().toPython()
        if d <= date.today():
            raise lf.LicError("تاريخ الانتهاء يجب أن يكون في المستقبل")
        return d

    def issue(self):
        try:
            c = store_v.issue(self.cid, self.customer.text(), self.mid.text(), self.expiry(), [k for k, cb in self.feats.items() if cb.isChecked()],
                              self.max_emp.value() or 65535, self.max_dev.value() or 255, self.phone.text(), self.notes.text(), email=self.email.text())
        except lf.LicError as e:
            return say(self, str(e), True)
        self.on_issued(c)


class CodesDialog(QDialog):
    def __init__(self, c, parent=None):
        super().__init__(parent)
        self.c = c
        self.setWindowTitle("أكواد: %s" % c["customer"]); self.resize(640, 560)
        v = QVBoxLayout(self)
        exp = c["exp"] or "بلا انتهاء"
        v.addWidget(QLabel("<b>%s</b> — الجهاز <span dir=ltr>%s</span> — الانتهاء: %s — الموظفون: %s — الأجهزة: %s" % (
            c["customer"], c["mid"], exp, c["max_emp"] if c["max_emp"] < 65535 else "غير محدود", c["max_dev"] if c["max_dev"] < 255 else "غير محدود")))
        for title, key in (("كود التفعيل (يعمل مرة واحدة على هذا الجهاز)", "activation"),):
            h = QHBoxLayout(); h.addWidget(QLabel("<b>%s</b>" % title)); h.addStretch()
            b = QPushButton("نسخ"); b.clicked.connect(lambda _=False, k=key: copy(c[k])); h.addWidget(b); v.addLayout(h); v.addWidget(code_box(c[key]))
        row = QHBoxLayout()
        b1 = QPushButton("نسخ رسالة كاملة"); b1.clicked.connect(lambda: copy(self.body())); row.addWidget(b1)
        b2 = QPushButton("فتح بريدي" + (" وإرسال إلى %s" % c["email"] if c.get("email") else "")); b2.clicked.connect(self.mailto); row.addWidget(b2)
        b3 = QPushButton("إرسال مباشر (SMTP)"); b3.clicked.connect(self.send); row.addWidget(b3)
        v.addLayout(row)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Close)); bb.rejected.connect(self.reject); bb.accepted.connect(self.accept); v.addWidget(bb)
        bb.button(QDialogButtonBox.Close).clicked.connect(self.accept)

    def body(self):
        c = self.c
        return lf.codes_email_body(c["customer"], c["mid"], c["exp"], c["activation"], lf.key_id(store_v.public_text()))

    def subj(self):
        return "أكواد تفعيل AUREX HR PRO - " + self.c["customer"]

    def mailto(self):
        QDesktopServices.openUrl(QUrl(lf.mailto(self.c.get("email", ""), self.subj(), self.body())))

    def send(self):
        to = self.c.get("email", "")
        if not to:
            return say(self, "لا يوجد بريد لهذا العميل. أضفه من «تعديل».", True)
        try:
            mailer.send(store_v.settings().get("smtp", {}), to, self.subj(), self.body())
            store_v._log("أُرسلت الأكواد بالبريد إلى %s (%s)" % (to, self.c["customer"])); store_v._save_reg()
            say(self, "تم إرسال الأكواد إلى %s" % to)
        except mailer.MailError as e:
            say(self, str(e), True)


# ------------------------------------------------------------------ الصفحات
class HomePage(QWidget):
    """الشاشة الرئيسية: ترحيب، بطاقات الحالة، بلاطات الأقسام، المتابعة والنشاط."""
    TILES = [("new", "ترخيص جديد", "new", "#5B2EE5", "#B07CFF", "إصدار كود تفعيل"), ("customers", "العملاء", "customers", "#7A3FF2", "#B07CFF", "التراخيص والتجديد"),
             ("tg", "تيليجرام", "telegram", "#3D6BE5", "#7AA8FF", "طلبات وموافقة"), ("mail", "طلبات البريد", "mail", "#FF5C8A", "#FF9E7A", "استقبال تلقائي"),
             ("sql", "كود SQL Server", "db", "#0F766E", "#2DD4BF", "إدارة السيرفر 48 ساعة"), ("revoke", "إلغاء التراخيص", "shield", "#BE123C", "#FB7185", "إيقاف عن بعد"),
             ("settings", "الإعدادات والنسخ", "settings", "#3A344A", "#6B6480", "ملف .zkvault"),
             ("guide", "دليل الاستخدام", "list", "#E0447A", "#FF9E7A", "شرح خطوة بخطوة")]

    def __init__(self, win):
        super().__init__()
        self.win = win
        v = QVBoxLayout(self); v.setSpacing(12)
        self.sub = QLabel(); self.sub.setObjectName("hint"); v.addWidget(self.sub)
        row = QHBoxLayout(); self.cards = [stat_card(0, c, col) for c, col in (("إجمالي التراخيص", "#5B2EE5"), ("سارية", "#15803d"), ("قريبة الانتهاء", "#b45309"), ("منتهية", "#be123c"), ("طلبات معلّقة", "#E0447A"))]
        [row.addWidget(c) for c in self.cards]; v.addLayout(row)
        gl = QGridLayout(); gl.setSpacing(12)
        for i, (key, title, ic, c1, c2, sub) in enumerate(self.TILES):
            tile = Tile(key, title, ic, c1, c2, sub); tile.clicked.connect(lambda _=False, k=key: self.win.open(k)); gl.addWidget(tile, i // 4, i % 4)
        v.addLayout(gl)
        lr = QHBoxLayout()
        l1, l2 = QVBoxLayout(), QVBoxLayout(); self.soon, self.log = QListWidget(), QListWidget()
        l1.addWidget(QLabel("<b>⏳ تحتاج متابعة (تنتهي خلال 30 يوماً أو منتهية)</b>")); l1.addWidget(self.soon); l2.addWidget(QLabel("<b>🕘 آخر النشاطات</b>")); l2.addWidget(self.log)
        lr.addLayout(l1, 1); lr.addLayout(l2, 1); v.addLayout(lr, 1)

    def refresh(self):
        cs = store_v.customers(); st = [store_v.status(c) for c in cs]
        n = lambda k: sum(1 for s in st if s == k)
        pend = (len(BOT.pending) + len(getattr(BOT, "sql_pending", {})) if BOT else 0) + (len(MAILBOT.pending) if MAILBOT else 0)
        vals = (len(cs), n("active") + n("soon"), n("soon"), n("expired"), pend)
        for c, x in zip(self.cards, vals):
            c.big.setText(str(x))
        self.sub.setText("بصمة المفتاح: %s   •   كل كود تفعيل يعمل مرة واحدة على جهاز واحد" % lf.key_id(store_v.public_text()))
        self.log.clear(); [self.log.addItem("%s — %s" % (e["ts"], e["what"])) for e in reversed(store_v.reg["log"][-12:])]
        self.soon.clear()
        for c, s in zip(cs, st):
            if s in ("soon", "expired"):
                self.soon.addItem("%s — %s (%s)" % (c["customer"], STL[s], c["exp"]))


class GuidePage(QWidget):
    def __init__(self):
        super().__init__()
        h = QHBoxLayout(self); self.lst = QListWidget(); self.lst.setObjectName("side"); self.lst.setMaximumWidth(250); self.tb = QTextBrowser()
        for t, _ in guide.TOPICS:
            self.lst.addItem(t)
        self.lst.currentRowChanged.connect(self.show_topic); h.addWidget(self.lst); h.addWidget(self.tb, 1); self.lst.setCurrentRow(0)

    def show_topic(self, i):
        if 0 <= i < len(guide.TOPICS):
            self.tb.setHtml("<body dir='rtl' style='font-size:11pt'>%s</body>" % guide.TOPICS[i][1])


class Customers(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        v = QVBoxLayout(self)
        top = QHBoxLayout(); self.q = QLineEdit(); self.q.setPlaceholderText("بحث بالاسم / الجهاز / الهاتف ..."); self.q.textChanged.connect(self.refresh); top.addWidget(self.q)
        self.arch = QCheckBox("إظهار المؤرشف"); self.arch.toggled.connect(self.refresh); top.addWidget(self.arch); v.addLayout(top)
        self.t = QTableWidget(0, 6); self.t.setHorizontalHeaderLabels(["العميل", "رقم الجهاز", "البريد", "الانتهاء", "الحالة", "آخر تعديل"])
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers); self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.t.doubleClicked.connect(self.codes); v.addWidget(self.t)
        row = QHBoxLayout()
        for text, fn in (("عرض الأكواد", self.codes), ("تجديد / تعديل", self.renew), ("تعديل البيانات", self.info), ("أرشفة / إلغاء الأرشفة", self.archive), ("حذف السجل", self.delete), ("تصدير CSV", self.export)):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b)
        v.addLayout(row); self.rows = []

    def refresh(self):
        q = self.q.text().strip().lower()
        self.rows = [c for c in store_v.customers() if (self.arch.isChecked() or not c.get("archived")) and
                     (not q or q in (c["customer"] + c["mid"] + c.get("phone", "") + c.get("email", "")).lower())]
        self.t.setRowCount(len(self.rows))
        for i, c in enumerate(self.rows):
            s = store_v.status(c)
            vals = [c["customer"], c["mid"], c.get("email", ""), c["exp"] or "بلا انتهاء", STL[s], (c["history"][-1]["ts"] if c["history"] else "")]
            for j, x in enumerate(vals):
                it = QTableWidgetItem(x)
                if j == 4:
                    it.setForeground(QColor(STCOL[s]))
                self.t.setItem(i, j, it)

    def cur(self):
        r = self.t.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def codes(self):
        c = self.cur()
        if c:
            CodesDialog(c, self).exec()

    def renew(self):
        c = self.cur()
        if c:
            self.win.open_form(c)

    def info(self):
        c = self.cur()
        if not c:
            return
        d = QDialog(self); d.setWindowTitle("بيانات العميل"); f = QFormLayout(d)
        ph, em, nt = QLineEdit(c.get("phone", "")), QLineEdit(c.get("email", "")), QLineEdit(c.get("notes", ""))
        f.addRow("الهاتف", ph); f.addRow("البريد", em); f.addRow("ملاحظات", nt)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
        if d.exec() == QDialog.Accepted:
            store_v.update_info(c["id"], ph.text(), nt.text(), em.text()); self.refresh()

    def archive(self):
        c = self.cur()
        if c:
            store_v.set_archived(c["id"], not c.get("archived")); self.refresh()

    def delete(self):
        c = self.cur()
        if c and ask(self, "حذف سجل «%s» نهائياً؟ لن يُلغى الترخيص الصادر (الأكواد تبقى صالحة)." % c["customer"]):
            store_v.delete(c["id"]); self.refresh()

    def export(self):
        p, _ = QFileDialog.getSaveFileName(self, "تصدير", "customers_%s.csv" % datetime.now().strftime("%Y%m%d"), "CSV (*.csv)")
        if not p:
            return
        with open(p, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh); w.writerow(["العميل", "رقم الجهاز", "البريد", "الهاتف", "الانتهاء", "الموظفون", "الأجهزة", "الحالة"])
            for c in store_v.customers():
                w.writerow([c["customer"], c["mid"], c.get("email", ""), c["phone"], c["exp"] or "بلا انتهاء", c["max_emp"] if c["max_emp"] < 65535 else "غير محدود",
                            c["max_dev"] if c["max_dev"] < 255 else "غير محدود", STL[store_v.status(c)]])
        say(self, "تم التصدير")


class DbCodePage(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self); v.addWidget(QLabel("<h3>كود قاعدة البيانات لرقم جهاز</h3><p>لإصدار كود قاعدة بيانات لجهاز أُصدر له ترخيص سابقاً (مثلاً ضاع الكود).</p>"))
        r = QHBoxLayout(); self.mid = QLineEdit(); self.mid.setPlaceholderText("XXXX-XXXX-XXXX"); self.mid.setLayoutDirection(Qt.LeftToRight); r.addWidget(self.mid)
        b = QPushButton("إصدار"); b.clicked.connect(self.go); r.addWidget(b); v.addLayout(r)
        self.out = code_box(""); v.addWidget(self.out)
        c = QPushButton("نسخ"); c.clicked.connect(lambda: copy(self.out.toPlainText())); v.addWidget(c); v.addStretch()

    def go(self):
        try:
            self.out.setPlainText(store_v.dbcode_for(self.mid.text()))
        except lf.LicError as e:
            say(self, str(e), True)


class TelegramPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        v = QVBoxLayout(self)
        self.status = QLabel(); v.addWidget(self.status)
        g = QGroupBox("الإعداد"); f = QFormLayout(g)
        self.token = QLineEdit(); self.token.setEchoMode(QLineEdit.Password); self.token.setLayoutDirection(Qt.LeftToRight)
        self.mode = QComboBox(); self.mode.addItem("أنت فقط توافق بضغطة في تيليجرام (التفعيل فقط)", "ask")
        self.months = QSpinBox(); self.months.setRange(0, 120); self.months.setSpecialValueText("دائم")
        self.preset = QComboBox(); [self.preset.addItem(n, k) for k, (n, _) in lf.PRESETS.items()]
        self.enabled = QCheckBox("تشغيل البوت")
        for lbl, w in (("توكن البوت (من @BotFather)", self.token), ("وضع الرد", self.mode), ("المدة الافتراضية (أشهر)", self.months), ("الباقة", self.preset), ("", self.enabled)):
            f.addRow(lbl, w)
        b = QPushButton("حفظ وتشغيل"); b.clicked.connect(self.save); f.addRow(b); v.addWidget(g)
        g2 = QGroupBox("ربط حسابك كمالك"); h = QHBoxLayout(g2); self.bind = QLabel(); self.bind.setTextInteractionFlags(Qt.TextSelectableByMouse); h.addWidget(self.bind, 1)
        b2 = QPushButton("ربط حسابي كمالك"); b2.clicked.connect(self.new_bind); h.addWidget(b2); v.addWidget(g2)
        g3 = QGroupBox("طلبات معلقة"); gv = QVBoxLayout(g3)
        self.t = QTableWidget(0, 4); self.t.setHorizontalHeaderLabels(["المنشأة", "تيليجرام", "الجهاز", "الوقت"]); self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.horizontalHeader().setStretchLastSection(True); gv.addWidget(self.t)
        r = QHBoxLayout()
        for text, fn in (("موافقة", self.approve), ("رفض", self.reject)):
            bb = QPushButton(text); bb.clicked.connect(fn); r.addWidget(bb)
        gv.addLayout(r); v.addWidget(g3)
        self.loaded = False

    def refresh(self):
        c = store_v.tg()
        if not self.loaded:
            self.mode.setCurrentIndex(0); self.months.setValue(int(c.get("months", 12)))
            i = self.preset.findData(c.get("preset", "full")); self.preset.setCurrentIndex(max(i, 0)); self.enabled.setChecked(bool(c.get("enabled")))
            self.token.setPlaceholderText("محفوظ - اتركه فارغاً للإبقاء" if c.get("token") else "123456:ABC..."); self.loaded = True
        on = BOT.on
        self.status.setText("<b style='color:%s'>● %s</b> %s %s" % ("#1a8a3a" if on else "#a33", "البوت يعمل" if on else "البوت متوقف", ("@" + c["bot"]) if c.get("bot") else "", BOT.err or ""))
        self.bind.setText("✅ مربوط (المحادثة %s)" % c["owner"] if c.get("owner") else ("أرسل للبوت من حسابك الأمر:  <b dir=ltr>/owner %s</b>" % c["bind"] if c.get("bind") else "غير مربوط"))
        pend = list(BOT.pending.values()); self.t.setRowCount(len(pend)); self.pend = pend
        for i, p in enumerate(pend):
            for j, x in enumerate((p["name"], "@" + p["user"] if p["user"] else "-", p["mid"], p["ts"])):
                self.t.setItem(i, j, QTableWidgetItem(x))

    def save(self):
        tok = self.token.text().strip() or store_v.tg().get("token", "")
        bot = store_v.tg().get("bot", "")
        if tok:
            try:
                bot = BOT.verify(tok)
            except telegram_bot.TgError as e:
                return say(self, "التوكن غير صالح أو لا يوجد اتصال: %s" % e, True)
        store_v.save_tg(token=tok, bot=bot, enabled=self.enabled.isChecked() and bool(tok), mode=self.mode.currentData(), months=self.months.value(), preset=self.preset.currentData())
        BOT.stop()
        if store_v.tg().get("enabled"):
            time.sleep(0.1); BOT.start()
        self.token.clear(); self.win.refresh_all()

    def new_bind(self):
        import secrets
        store_v.save_tg(bind=secrets.token_hex(4), owner=0); self.refresh()

    def sel(self):
        r = self.t.currentRow()
        return self.pend[r] if 0 <= r < len(self.pend) else None

    def approve(self):
        p = self.sel()
        if p:
            try:
                BOT.approve(p["mid"]); say(self, "تم الإصدار وإرسال الأكواد للعميل")
            except lf.LicError as e:
                say(self, str(e), True)
            self.win.refresh_all()

    def reject(self):
        p = self.sel()
        if p:
            BOT.reject(p["mid"]); self.refresh()


class EmailPage(QWidget):
    """استقبال طلبات التفعيل تلقائياً بالبريد (IMAP) — نفس فكرة صفحة تيليجرام بالضبط: إعداد + قائمة
    معلّقة + موافقة/رفض بضغطة. يستعمل نفس مستخدم/كلمة سر SMTP المحفوظة في «الإعدادات»."""
    def __init__(self, win):
        super().__init__()
        self.win = win
        v = QVBoxLayout(self)
        self.status = QLabel(); v.addWidget(self.status)
        g = QGroupBox("الإعداد"); f = QFormLayout(g)
        self.host = QLineEdit(); self.host.setLayoutDirection(Qt.LeftToRight); self.host.setPlaceholderText("imap.gmail.com")
        self.port = QSpinBox(); self.port.setRange(1, 65535); self.port.setValue(993)
        self.folder = QLineEdit(); self.folder.setText("INBOX"); self.folder.setLayoutDirection(Qt.LeftToRight)
        self.enabled = QCheckBox("تشغيل الاستقبال التلقائي")
        note = QLabel("يستعمل نفس مستخدم وكلمة مرور البريد المحفوظين في «الإعدادات ← البريد الإلكتروني».")
        note.setWordWrap(True); note.setObjectName("hint")
        for lbl, w in (("خادم IMAP", self.host), ("المنفذ", self.port), ("المجلد", self.folder), ("", note), ("", self.enabled)):
            f.addRow(lbl, w)
        r = QHBoxLayout()
        b1 = QPushButton("حفظ وتشغيل"); b1.clicked.connect(self.save); r.addWidget(b1)
        b2 = QPushButton("اختبار الاتصال"); b2.clicked.connect(self.test); r.addWidget(b2)
        f.addRow(r); v.addWidget(g)
        g3 = QGroupBox("طلبات بريد معلّقة"); gv = QVBoxLayout(g3)
        self.t = QTableWidget(0, 4); self.t.setHorizontalHeaderLabels(["المنشأة", "البريد", "الجهاز", "الوقت"]); self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.horizontalHeader().setStretchLastSection(True); gv.addWidget(self.t)
        rr = QHBoxLayout()
        for text, fn in (("موافقة", self.approve), ("رفض", self.reject)):
            bb = QPushButton(text); bb.clicked.connect(fn); rr.addWidget(bb)
        gv.addLayout(rr); v.addWidget(g3)
        self.loaded = False

    def cur_cfg(self):
        sm = store_v.settings().get("smtp", {})
        return {"host": self.host.text().strip(), "port": self.port.value(), "folder": self.folder.text().strip() or "INBOX",
                "user": sm.get("user", ""), "password": sm.get("password", "")}

    def refresh(self):
        c = store_v.imap()
        if not self.loaded:
            self.host.setText(c.get("host", "")); self.port.setValue(int(c.get("port", 993) or 993))
            self.folder.setText(c.get("folder", "INBOX") or "INBOX"); self.enabled.setChecked(bool(c.get("enabled"))); self.loaded = True
        on = MAILBOT.on
        self.status.setText("<b style='color:%s'>● %s</b> %s" % ("#1a8a3a" if on else "#a33", "الاستقبال يعمل" if on else "الاستقبال متوقف", MAILBOT.err or ""))
        pend = list(MAILBOT.pending.values()); self.t.setRowCount(len(pend)); self.pend = pend
        for i, p in enumerate(pend):
            for j, x in enumerate((p["customer"], p.get("email", "-"), p["mid"], p["ts"])):
                self.t.setItem(i, j, QTableWidgetItem(x))

    def save(self):
        store_v.save_imap(host=self.host.text().strip(), port=self.port.value(), folder=self.folder.text().strip() or "INBOX", enabled=self.enabled.isChecked())
        MAILBOT.stop()
        if store_v.imap().get("enabled"):
            if not MAILBOT.start():
                return say(self, "تعذّر التشغيل: تأكد من حفظ بريد ومستخدم وكلمة مرور SMTP في «الإعدادات» أولاً.", True)
        self.win.refresh_all()

    def test(self):
        try:
            MAILBOT.verify(self.cur_cfg())
            say(self, "✔ الاتصال ناجح")
        except mail_bot.ImapError as e:
            say(self, "تعذّر الاتصال: %s" % e, True)

    def sel(self):
        r = self.t.currentRow()
        return self.pend[r] if 0 <= r < len(self.pend) else None

    def approve(self):
        p = self.sel()
        if p:
            try:
                MAILBOT.approve(p["mid"]); say(self, "تم الإصدار وإرسال الأكواد بالبريد")
            except lf.LicError as e:
                say(self, str(e), True)
            self.win.refresh_all()

    def reject(self):
        p = self.sel()
        if p:
            MAILBOT.reject(p["mid"]); self.refresh()


class SqlCodePage(QWidget):
    """6.1.0: كود إدارة SQL Server — يفتح لوحة إدارة SQL Server داخل برنامج الزبون (100.12.0+) لجهازه فقط ولمدة 48 ساعة."""
    def __init__(self, win):
        super().__init__(); self.win = win
        v = QVBoxLayout(self); v.setSpacing(12)
        g = QGroupBox("إصدار كود إدارة SQL Server يدوياً"); f = QVBoxLayout(g)
        f.addWidget(QLabel("رقم جهاز الزبون يظهر بصفحة «SQL Server» داخل برنامجه. الكود يعمل على هذا الجهاز فقط، وصالح 48 ساعة من اليوم."))
        r = QHBoxLayout(); self.mid = QLineEdit(); self.mid.setPlaceholderText("XXXX-XXXX-XXXX"); self.mid.setLayoutDirection(Qt.LeftToRight); r.addWidget(self.mid, 1)
        b = QPushButton("إصدار الكود"); b.setObjectName("primary"); b.clicked.connect(self.go); r.addWidget(b); f.addLayout(r)
        self.out = code_box(""); f.addWidget(self.out)
        r2 = QHBoxLayout(); c = QPushButton("نسخ الكود"); c.clicked.connect(lambda: copy(self.out.toPlainText())); r2.addWidget(c); r2.addStretch(); f.addLayout(r2)
        v.addWidget(g)
        g2 = QGroupBox("طلبات تيليجرام المعلّقة"); h = QVBoxLayout(g2)
        h.addWidget(QLabel("عندما يضغط الزبون «طلب الكود عبر تيليجرام» من صفحة SQL Server، يصل الطلب هنا وعلى تيليجرامك للموافقة."))
        self.lst = QListWidget(); h.addWidget(self.lst)
        r3 = QHBoxLayout()
        for text, fn in (("✅ إرسال الكود", self.approve), ("❌ رفض", self.reject)):
            bb = QPushButton(text); bb.clicked.connect(fn); r3.addWidget(bb)
        r3.addStretch(); h.addLayout(r3); v.addWidget(g2, 1)

    def refresh(self):
        self.lst.clear(); self.keys = []
        for mid, p in (BOT.sql_pending.items() if BOT else []):
            self.lst.addItem("%s — %s — %s" % (p["ts"], mid, "@" + p["user"] if p.get("user") else p.get("name", ""))); self.keys.append(mid)

    def go(self):
        try:
            self.out.setPlainText(store_v.sqlcode_for(self.mid.text()))
        except lf.LicError as e:
            say(self, str(e), True)

    def _sel(self):
        i = self.lst.currentRow()
        return self.keys[i] if 0 <= i < len(getattr(self, "keys", [])) else None

    def approve(self):
        m = self._sel()
        if m and BOT.approve_sql(m):
            say(self, "أُرسل الكود للزبون على تيليجرام.")
        self.refresh()

    def reject(self):
        m = self._sel()
        if m:
            BOT.reject_sql(m)
        self.refresh()


class RevokePage(QWidget):
    """6.1.0: إلغاء التراخيص عن بعد (للبرنامج 100.13.0+). الإلغاء يُطبّق عند الزبون بعد نشر القائمة الموقّعة."""
    def __init__(self, win):
        super().__init__(); self.win = win
        v = QVBoxLayout(self); v.setSpacing(10)
        self.state = QLabel(); self.state.setWordWrap(True); v.addWidget(self.state)
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث بالاسم أو رقم الجهاز ..."); self.q.textChanged.connect(self.refresh); v.addWidget(self.q)
        self.t = QTableWidget(0, 4); self.t.setHorizontalHeaderLabels(["العميل", "رقم الجهاز", "الترخيص", "حالة الإلغاء"])
        self.t.verticalHeader().hide(); self.t.setEditTriggers(QTableWidget.NoEditTriggers); self.t.setSelectionBehavior(QTableWidget.SelectRows)
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); v.addWidget(self.t, 1)
        r = QHBoxLayout()
        for text, fn, prim in (("⛔ إلغاء ترخيص المحدد", lambda: self.toggle(True), False), ("↩ إعادة تفعيله", lambda: self.toggle(False), False),
                               ("🚀 نشر القائمة الآن", self.publish, True), ("💾 حفظ الملف ورفعه يدوياً", self.save_file, False)):
            b = QPushButton(text); b.clicked.connect(fn)
            if prim:
                b.setObjectName("primary")
            r.addWidget(b)
        r.addStretch(); v.addLayout(r)

    def refresh(self):
        q = self.q.text().strip().lower(); rv = set(store_v.revoked())
        self.rows = [c for c in store_v.customers() if not q or q in (c["customer"] + " " + c["mid"]).lower()]
        self.t.setRowCount(len(self.rows))
        for i, c in enumerate(self.rows):
            off = bool(c.get("revoked")) or bool(set(store_v.serials_of(c)) & rv)
            for j, val in enumerate((c["customer"], c["mid"], STL.get(store_v.status(c), ""), "⛔ ملغى" if off else "فعّال")):
                it = QTableWidgetItem(val)
                if j == 3:
                    it.setForeground(QColor("#be123c" if off else "#15803d"))
                self.t.setItem(i, j, it)
        dirty = store_v.reg.get("revoked_dirty")
        self.state.setText(("<b style='color:#b45309'>⚠️ في تغييرات لم تُنشر بعد — اضغط «نشر القائمة الآن» ليتوقف الترخيص عند الزبون.</b>" if dirty else
                            "<span style='color:#15803d'>✔ القائمة المنشورة محدّثة.</span>") +
                           "<br><span style='color:#6B6480'>عدد الأكواد الملغاة: %d · الجهاز الملغى يتوقف عند أول اتصال بالإنترنت ويطلب كوداً جديداً. القائمة موقّعة بمفتاحك فلا يمكن تزويرها.</span>" % len(rv))

    def toggle(self, on):
        i = self.t.currentRow()
        if not (0 <= i < len(self.rows)):
            return say(self, "اختر عميلاً من الجدول أولاً", True)
        c = self.rows[i]
        if on and not ask(self, "إلغاء كل تراخيص «%s»؟ سيتوقف برنامجه عند أول اتصال بالإنترنت بعد النشر." % c["customer"]):
            return
        store_v.revoke(c["id"], on); self.refresh()

    def publish(self):
        try:
            n = store_v.publish_revoked()
        except lf.LicError as e:
            return say(self, str(e), True)
        except Exception as e:
            return say(self, "تعذّر النشر: %s\nتأكد من الإنترنت ومن صلاحية التوكن، أو استعمل «حفظ الملف ورفعه يدوياً»." % str(e)[:200], True)
        self.refresh(); say(self, "تم النشر ✔ — عدد الأكواد الملغاة: %d" % n)

    def save_file(self):
        import json as _json
        p, _ = QFileDialog.getSaveFileName(self, "حفظ قائمة الإلغاء", os.path.join(os.path.expanduser("~"), "Desktop", "revoked.json"), "JSON (*.json)")
        if not p:
            return
        open(p, "w", encoding="utf-8").write(_json.dumps(store_v.revoked_doc(), ensure_ascii=False, indent=1))
        QDesktopServices.openUrl(QUrl("https://github.com/%s/upload/main" % store_v.gh().get("repo", "osamazidanee-lab/AUREX-HR-PRO-Releases")))
        say(self, "حُفظ الملف:\n%s\n\nفتحت لك صفحة الرفع على GitHub: اسحب الملف إليها ثم اضغط «Commit changes»." % p)


class SettingsPage(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        g = QGroupBox("المفتاح العام (يُدمج في برنامج العملاء عند البناء)"); h = QVBoxLayout(g)
        self.pub = code_box(""); h.addWidget(self.pub); b = QPushButton("نسخ"); b.clicked.connect(lambda: copy(self.pub.toPlainText())); h.addWidget(b)
        kb = QPushButton("🔑 مطابقة مفتاح البرنامج (استيراد مفتاح المالك)"); kb.clicked.connect(lambda: (fix_key_mismatch(self), self.refresh())); h.addWidget(kb); v.addWidget(g)
        g2 = QGroupBox("البريد الإلكتروني"); f = QFormLayout(g2)
        self.owner_email, self.host, self.user, self.pw, self.from_name = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password); self.port = QSpinBox(); self.port.setRange(1, 65535); self.port.setValue(465)
        self.sec = QComboBox(); self.sec.addItem("SSL (465)", "ssl"); self.sec.addItem("STARTTLS (587)", "starttls"); self.sec.addItem("بلا تشفير", "none")
        for lbl, w in (("بريد المالك (يستقبل الطلبات)", self.owner_email), ("خادم SMTP", self.host), ("المنفذ", self.port), ("التشفير", self.sec), ("المستخدم", self.user),
                       ("كلمة مرور التطبيق (Gmail)", self.pw), ("اسم المرسل", self.from_name)):
            f.addRow(lbl, w)
        r = QHBoxLayout(); b1 = QPushButton("حفظ"); b1.clicked.connect(self.save_mail); b2 = QPushButton("إرسال رسالة اختبار إلى بريدي"); b2.clicked.connect(self.test_mail)
        r.addWidget(b1); r.addWidget(b2); f.addRow(r); v.addWidget(g2)
        g4 = QGroupBox("النشر على GitHub (لنشر قائمة إلغاء التراخيص بكبسة)"); f4 = QFormLayout(g4)
        self.ghtok = QLineEdit(); self.ghtok.setEchoMode(QLineEdit.Password); self.ghtok.setLayoutDirection(Qt.LeftToRight)
        f4.addRow("توكن GitHub (صلاحية Contents على مستودع التحديثات فقط)", self.ghtok)
        rr = QHBoxLayout(); bs = QPushButton("حفظ التوكن"); bs.clicked.connect(self.save_gh); rr.addWidget(bs)
        bh = QPushButton("كيف أعمل توكن؟"); bh.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://github.com/settings/personal-access-tokens/new"))); rr.addWidget(bh); rr.addStretch(); f4.addRow(rr)
        v.addWidget(g4)
        g3 = QGroupBox("كلمة السر والنسخ الاحتياطي"); r2 = QHBoxLayout(g3)
        for text, fn in (("تغيير كلمة السر", self.chpw), ("تنزيل نسخة احتياطية", self.backup), ("استعادة نسخة", self.restore), ("📁 مجلد النسخ التلقائية", self.pick_dir)):
            b = QPushButton(text); b.clicked.connect(fn); r2.addWidget(b)
        v.addWidget(g3); v.addStretch(); self.loaded = False

    def refresh(self):
        self.pub.setPlainText(store_v.public_text() + "\n" + lf.key_id(store_v.public_text()) + "  (بصمة المفتاح)")
        if not self.loaded:
            st = store_v.settings(); sm = st.get("smtp", {})
            self.owner_email.setText(st.get("owner_email", "")); self.host.setText(sm.get("host", "")); self.port.setValue(int(sm.get("port", 465) or 465))
            i = self.sec.findData(sm.get("security", "ssl")); self.sec.setCurrentIndex(max(i, 0)); self.user.setText(sm.get("user", "")); self.from_name.setText(sm.get("from_name", ""))
            self.pw.setPlaceholderText("محفوظة - اتركها فارغة للإبقاء" if sm.get("password") else "")
            self.ghtok.setPlaceholderText("محفوظ — اتركه فارغاً للإبقاء" if store_v.gh().get("token") else "github_pat_..."); self.loaded = True

    def save_gh(self):
        if not self.ghtok.text().strip():
            return say(self, "الصق التوكن أولاً", True)
        store_v.save_gh(self.ghtok.text()); self.ghtok.clear(); self.ghtok.setPlaceholderText("محفوظ"); say(self, "تم حفظ التوكن. صار زر «نشر القائمة الآن» يعمل.")

    def save_mail(self):
        store_v.save_settings(self.owner_email.text(), {"host": self.host.text().strip(), "port": self.port.value(), "security": self.sec.currentData(),
                                                         "user": self.user.text().strip(), "password": self.pw.text(), "from_name": self.from_name.text().strip()[:60]})
        self.pw.clear(); say(self, "تم حفظ إعدادات البريد")

    def test_mail(self):
        st = store_v.settings()
        try:
            mailer.send(st.get("smtp", {}), st.get("owner_email", ""), "اختبار مدير التراخيص", "رسالة اختبار من " + APP_TITLE)
            say(self, "أُرسلت رسالة اختبار إلى %s" % st.get("owner_email", ""))
        except mailer.MailError as e:
            say(self, str(e), True)

    def chpw(self):
        d = QDialog(self); d.setWindowTitle("تغيير كلمة السر"); f = QFormLayout(d)
        o, n = QLineEdit(), QLineEdit()
        for w in (o, n):
            w.setEchoMode(QLineEdit.Password)
        f.addRow("الحالية", o); f.addRow("الجديدة (10 أحرف فأكثر)", n)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
        if d.exec() == QDialog.Accepted:
            try:
                store_v.change_password(o.text(), n.text()); say(self, "تم تغيير كلمة السر")
            except store.BadPassword:
                say(self, "كلمة السر الحالية غير صحيحة", True)
            except ValueError as e:
                say(self, str(e), True)

    def pick_dir(self):
        """يفتح أيضاً شرحاً لربط المجلد بسحابة Google Drive/OneDrive دون أي حساب إضافي في البرنامج."""
        d = QFileDialog.getExistingDirectory(self, "اختر مجلد النسخ التلقائية (فلاش أو مجلد سحابة)", store.backup_dir())
        if d:
            store.set_backup_dir(d); p = store_v.auto_backup()
            extra = "\n☁️ هذا المجلد يبدو متزامناً مع خدمة سحابية، فستُرفع نسخك تلقائياً." if store.is_cloud_synced(d) else "\nلاحظ: هذا المجلد لا يبدو مجلد سحابة متزامناً. لرفع النسخ لسحابتك تلقائياً دون أي حساب إضافي، اختر مجلد Google Drive أو OneDrive المثبّت على جهازك (مثل C:\\Users\\اسمك\\Google Drive)."
            say(self, "المجلد الجديد: %s\n%s%s" % (d, "وتم حفظ نسخة فيه الآن." if p else "تعذّر الحفظ فيه: %s" % getattr(store_v, "backup_error", ""), extra), not p)

    def backup(self):
        p, _ = QFileDialog.getSaveFileName(self, "نسخة احتياطية", os.path.join(store.backup_dir(), "ZKM-manual-%s.zkvault" % datetime.now().strftime("%Y%m%d_%H%M")), "ZK vault (*.zkvault)")
        if p:
            open(p, "wb").write(store_v.export_backup()); say(self, "تم حفظ النسخة. احفظها خارج هذا الجهاز.")

    def restore(self):
        p, _ = QFileDialog.getOpenFileName(self, "استعادة نسخة", store.backup_dir(), "ZK vault (*.zkvault *.zkmbackup)")
        if not p or not ask(self, "سيتم استبدال المفتاح والسجل الحاليين. متابعة؟"):
            return
        d = QDialog(self); f = QFormLayout(d); pw = QLineEdit(); pw.setEchoMode(QLineEdit.Password); f.addRow("كلمة سر تلك النسخة", pw)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
        if d.exec() == QDialog.Accepted:
            try:
                store_v.import_backup(open(p, "rb").read(), pw.text()); self.loaded = False; say(self, "تمت الاستعادة")
            except store.BadPassword:
                say(self, "كلمة سر النسخة غير صحيحة", True)
            except Exception:
                say(self, "ملف النسخة غير صالح", True)


# ------------------------------------------------------------------ النافذة الرئيسية
class ActivityFilter(QObject):
    def __init__(self, win):
        super().__init__(); self.win = win

    def eventFilter(self, o, e):
        if e.type() in (QEvent.MouseButtonPress, QEvent.KeyPress):
            self.win.last = time.time()
        return False


class MainWindow(QMainWindow):
    """شريط جانبي ثابت للأقسام + رأس صفحة + محتوى."""
    NAV = [("home", "الرئيسية", "home"), ("new", "ترخيص جديد", "new"), ("customers", "العملاء والتراخيص", "customers"), ("tg", "تيليجرام", "telegram"),
           ("mail", "طلبات البريد", "mail"), ("sql", "كود SQL Server", "db"), ("revoke", "إلغاء التراخيص", "shield"),
           ("settings", "الإعدادات والنسخ", "settings"), ("guide", "دليل الاستخدام", "list")]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("%s %s - مدير التراخيص" % (APP_NAME, VERSION)); self.resize(1240, 820)
        self.last, self.quitting = time.time(), False
        page = QWidget(); page.setObjectName("root"); self.setCentralWidget(page)
        outer = QHBoxLayout(page); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        side = QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(230); sv = QVBoxLayout(side); sv.setContentsMargins(14, 20, 14, 14); sv.setSpacing(4)
        mark = QLabel(); mark.setPixmap(theme.logo(60)); mark.setAlignment(Qt.AlignCenter); sv.addWidget(mark)
        for text, name in ((APP_NAME, "brand"), ("مدير التراخيص", "brandsub")):
            l = QLabel(text); l.setObjectName(name); l.setAlignment(Qt.AlignCenter); sv.addWidget(l)
        sv.addSpacing(18)
        self.navbtns = {}
        for k, title, ic in self.NAV:
            b = QPushButton("  " + title); b.setObjectName("nav"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.setIcon(theme.icon(ic, "#B07CFF")); b.setIconSize(QSize(18, 18)); b.clicked.connect(lambda _=False, kk=k: self.open(kk))
            sv.addWidget(b); self.navbtns[k] = b
        sv.addStretch()
        self.botlbl = QLabel(); self.botlbl.setObjectName("hint"); self.botlbl.setWordWrap(True); self.botlbl.setAlignment(Qt.AlignCenter); sv.addWidget(self.botlbl)
        outer.addWidget(side)
        root = QVBoxLayout(); root.setContentsMargins(22, 14, 22, 10); root.setSpacing(12); outer.addLayout(root, 1)
        bl = QHBoxLayout(); self.crumb = QLabel(); self.crumb.setObjectName("title"); bl.addWidget(self.crumb); bl.addStretch()
        self.updbtn = QPushButton("⟳  تحديث"); self.updbtn.setObjectName("primary"); self.updbtn.setCursor(Qt.PointingHandCursor)
        self.updbtn.setToolTip("فحص وتنزيل آخر إصدار من مدير التراخيص (موقّع بمفتاحك)"); self.updbtn.clicked.connect(self.check_update); bl.addWidget(self.updbtn)
        self.clock = Clock(); bl.addWidget(self.clock); root.addLayout(bl)
        self.stack = QStackedWidget(); root.addWidget(self.stack, 1)
        self.home = HomePage(self)
        self.form, self.cust, self.tg, self.mail, self.set, self.gd = LicenseForm(self.issued), Customers(self), TelegramPage(self), EmailPage(self), SettingsPage(), GuidePage()
        self.sql, self.rev = SqlCodePage(self), RevokePage(self)
        self.pages = {"home": self.home, "new": self.form, "customers": self.cust, "tg": self.tg, "mail": self.mail, "sql": self.sql, "revoke": self.rev, "settings": self.set, "guide": self.gd}
        self.titles = {k: t for k, t, _ in self.NAV}
        self.index = {}
        for k, w in self.pages.items():
            self.index[k] = self.stack.addWidget(w)
        self.keybar = QLabel(); self.keybar.setAlignment(Qt.AlignCenter); self.keybar.setTextInteractionFlags(Qt.TextSelectableByMouse); self.keybar.setObjectName("hint")
        self.statusBar().addPermanentWidget(self.keybar); self.statusBar().setStyleSheet("background: #ffffff; color: #6B6480; border-top: 1px solid #E7E2F1;")
        self.cur = "home"; self.open("home")
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.windowIcon() if not self.windowIcon().isNull() else QApplication.windowIcon(), self)
            m = QMenu(); a1 = QAction("فتح المدير", self); a1.triggered.connect(self.bring); a2 = QAction("إيقاف نهائي", self); a2.triggered.connect(self.quit_all)
            m.addAction(a1); m.addAction(a2); self.tray.setContextMenu(m); self.tray.setToolTip(APP_TITLE); self.tray.activated.connect(lambda r: self.bring() if r == QSystemTrayIcon.Trigger else None)
            self.tray.show()
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(5000)
        self.flt = ActivityFilter(self); QApplication.instance().installEventFilter(self.flt)

    def check_update(self, silent=False):
        """6.1.0: زر «تحديث» — يقبل فقط تحديثاً موقّعاً بمفتاح التحديثات، ويتحقق من بصمة الملف قبل تشغيله."""
        from PySide6.QtWidgets import QProgressDialog
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            m = updater.check(VERSION)
        except updater.UpdateError as e:
            QApplication.restoreOverrideCursor()
            return None if silent else say(self, str(e), True)
        QApplication.restoreOverrideCursor()
        if not m:
            if not silent:
                say(self, "عندك آخر إصدار (%s) ✔" % VERSION)
            return None
        if self.updbtn:
            self.updbtn.setText("⟳  تحديث متوفر %s" % m["version"])
        if not ask(self, "يتوفر إصدار جديد من مدير التراخيص: %s\n\n%s\n\nمفتاحك وعملاؤك يبقون كما هم. تنزيل وتثبيت الآن؟" % (m["version"], (m.get("notes") or "")[:600])):
            return m
        dlg = QProgressDialog("جارٍ تنزيل التحديث ...", "إلغاء", 0, 100, self); dlg.setWindowTitle("تحديث مدير التراخيص"); dlg.setMinimumDuration(0); dlg.show()

        def prog(done, total):
            dlg.setValue(int(100 * done / max(1, total))); QApplication.processEvents()
        try:
            path = updater.download(m, prog)
        except updater.UpdateError as e:
            dlg.close(); return say(self, str(e), True)
        dlg.close()
        say(self, "تم التنزيل والتحقق من التوقيع ✔ — سيُغلق المدير الآن ويكمل التثبيت ثم افتحه من جديد.")
        BOT.stop(); MAILBOT.stop(); store_v.lock(); updater.install(path)

    def open(self, key):
        self.cur = key; self.stack.setCurrentIndex(self.index[key]); self.crumb.setText(self.titles[key])
        for k, btn in self.navbtns.items():
            btn.setChecked(k == key)
        self.refresh_all()

    def refresh_all(self):
        if not store_v.unlocked:
            return
        age = store.backup_age_days()
        warn = "" if (age is not None and age <= 7) else "   —   ⚠️ لا توجد نسخة خارج الجهاز منذ أكثر من 7 أيام: انسخ مجلد النسخ إلى فلاش/سحابة"
        if getattr(store_v, "backup_error", ""):
            warn = "   —   ⚠️ تعذّر حفظ النسخة التلقائية: " + store_v.backup_error[:60]
        self.keybar.setText("🔑 بصمة مفتاحك: %s   —   يجب أن تظهر نفس البصمة في برنامج العميل%s" % (lf.key_id(store_v.public_text()), warn))
        on = bool(BOT and BOT.on); mon = bool(MAILBOT and MAILBOT.on)
        self.botlbl.setText("● تيليجرام %s\n● البريد %s" % ("يعمل" if on else "متوقف", "يعمل" if mon else "متوقف"))
        self.botlbl.setStyleSheet("color:%s" % ("#4ade80" if (on or mon) else "#A79FBA"))
        w = self.stack.currentWidget()
        if hasattr(w, "refresh"):
            w.refresh()

    def open_form(self, c=None, prefill=None):
        self.form.load(c, prefill); self.open("new")

    def issued(self, c):
        CodesDialog(c, self).exec(); self.form.load(None); self.open("customers")

    def tick(self):
        if not store_v.unlocked:
            return
        if self.isVisible() and time.time() - self.last > IDLE_LOCK:
            self.lock_ui()
        elif self.stack.currentWidget() in (self.tg, self.mail, self.sql):
            self.stack.currentWidget().refresh()

    def lock_ui(self):
        self.hide()
        running = BOT.on or MAILBOT.on
        if not running:
            store_v.lock()
        d = PasswordDialog(locked=True)
        while True:
            if d.exec() == QDialog.Accepted:
                break
            if not running:
                return self.quit_all()
            return            # يبقى بالخلفية بالأيقونة والواجهة مقفلة
        self.last = time.time(); self.show(); self.refresh_all()

    def bring(self):
        if not store_v.unlocked or time.time() - self.last > IDLE_LOCK:
            d = PasswordDialog(locked=True)
            if d.exec() != QDialog.Accepted:
                return
        self.last = time.time(); self.show(); self.raise_(); self.activateWindow(); self.refresh_all()

    def closeEvent(self, e):
        if self.quitting or not ((BOT.on or MAILBOT.on) and self.tray):
            BOT.stop(); MAILBOT.stop(); store_v.lock(); e.accept(); QApplication.quit(); return
        e.ignore(); self.hide()
        self.tray.showMessage(APP_TITLE, "يعمل الاستقبال التلقائي بالخلفية. للإيقاف: أيقونة الساعة ← إيقاف نهائي.", QSystemTrayIcon.Information, 4000)

    def quit_all(self):
        self.quitting = True; BOT.stop(); MAILBOT.stop(); store_v.lock(); QApplication.quit()


def main():
    global store_v, BOT, MAILBOT
    store_v = store.Vault(); BOT = telegram_bot.Bot(store_v); MAILBOT = mail_bot.MailBot(store_v)
    app = QApplication(sys.argv); app.setQuitOnLastWindowClosed(False)
    app.setLayoutDirection(Qt.RightToLeft); app.setFont(QFont("Segoe UI", 10)); theme.apply(app)
    ico = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "manager.ico")
    if getattr(sys, "frozen", False):
        ico = os.path.join(sys._MEIPASS, "assets", "manager.ico")
    if os.path.exists(ico):
        app.setWindowIcon(QIcon(ico))
    app.setApplicationName(APP_NAME)
    first = not store.initialized()
    d = PasswordDialog(first=first)
    if d.exec() != QDialog.Accepted:
        return 1
    if first and getattr(d, "restored", False):
        say(None, "تم استرجاع مفتاحك وعملائك من النسخة. كل شيء كما كان.")
    elif first:
        say(None, "تم إنشاء مفتاحك الخاص. تُحفظ نسخة .zkvault تلقائياً بعد كل تغيير في:\n%s\nانسخها أيضاً إلى فلاش أو سحابة." % store.backup_dir())
    store_v.write_build_config()
    if not first or not getattr(d, "seed", None):
        fix_key_mismatch(None)
    if store_v.tg().get("enabled") and store_v.tg().get("token"):
        BOT.start()
    if store_v.imap().get("enabled"):
        MAILBOT.start()
    w = MainWindow(); w.show()
    QTimer.singleShot(4000, lambda: w.check_update(silent=True))     # فحص صامت للتحديث عند الفتح: الزر يتلوّن إن وُجد إصدار أحدث
    return app.exec()
