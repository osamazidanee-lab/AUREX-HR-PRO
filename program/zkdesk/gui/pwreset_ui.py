"""100.16.2: واجهات استرجاع كلمة السر — نافذة «نسيت كلمة السر؟» بشاشة الدخول، ونافذة طلبات الاسترجاع للمدير."""
import socket

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout)

from .. import pwreset
from ..i18n import T


def _pc():
    try:
        return socket.gethostname()
    except Exception:
        return ""


class ForgotDialog(QDialog):
    """من شاشة الدخول: ① أرسل طلباً للمدير ② اكتب الكود الذي يعطيك إياه ③ اختر كلمة سر جديدة."""
    def __init__(self, parent, db, username=""):
        super().__init__(parent); self.db = db; self.done_user = None
        self.setWindowTitle(T("استرجاع كلمة السر")); self.setMinimumWidth(470); self.setLayoutDirection(Qt.RightToLeft)
        from PySide6.QtWidgets import QTabWidget, QWidget
        outer = QVBoxLayout(self); outer.setSpacing(8)
        t = QLabel("🔑 " + T("نسيت كلمة السر؟")); t.setStyleSheet("font-size:18px;font-weight:900"); outer.addWidget(t)
        self.tabs = QTabWidget(); outer.addWidget(self.tabs)                 # 100.17.3: تبويبان — النافذة تتسع لشاشات 768
        pu = QWidget(); v = QVBoxLayout(pu); v.setSpacing(8); v.setContentsMargins(10, 10, 10, 10)
        self.tabs.addTab(pu, T("موظف — كود من المدير"))
        h = QLabel(T("① اكتب اسم المستخدم واضغط «إرسال الطلب للمدير» — يصله الطلب على أي جهاز (الرئيسي أو الفرعي).\n② المدير يعطيك كوداً من 8 أرقام (من صفحة «المستخدمون»).\n③ اكتب الكود وكلمة السر الجديدة هنا."))
        h.setWordWrap(True); h.setObjectName("hint"); v.addWidget(h)
        self.u = QLineEdit(username); self.u.setPlaceholderText(T("اسم المستخدم")); v.addWidget(self.u)
        b1 = QPushButton(T("إرسال الطلب للمدير")); b1.setObjectName("primary"); b1.clicked.connect(self.ask); v.addWidget(b1)
        self.code = QLineEdit(); self.code.setPlaceholderText(T("كود الاسترجاع (8 أرقام)")); self.code.setMaxLength(10); self.code.setAlignment(Qt.AlignCenter)
        self.code.setStyleSheet("font-size:20px;font-weight:800;letter-spacing:4px"); v.addWidget(self.code)
        self.p1, self.p2 = QLineEdit(), QLineEdit()
        for w, ph in ((self.p1, "كلمة السر الجديدة"), (self.p2, "تأكيد كلمة السر الجديدة")):
            w.setEchoMode(QLineEdit.Password); w.setPlaceholderText(T(ph)); v.addWidget(w)
        self.msg = QLabel(""); self.msg.setWordWrap(True); self.msg.setStyleSheet("font-weight:700"); v.addWidget(self.msg)
        r = QHBoxLayout()
        r.addStretch()
        ok = QPushButton(T("تغيير كلمة السر")); ok.setObjectName("primary"); ok.clicked.connect(self.change); r.addWidget(ok)
        no = QPushButton(T("إغلاق")); no.clicked.connect(self.reject); r.addWidget(no); v.addLayout(r)
        # 100.17.2: المدير / مالك البرنامج — الكود يصله مباشرة من «برنامج التفعيل» عبر تيليجرام أو البريد
        from PySide6.QtWidgets import QFrame, QPlainTextEdit
        box = QFrame(); box.setObjectName("ownbox"); box.setStyleSheet("QFrame#ownbox{background:#F5F3FF;border:1.5px solid #C4B5FD;border-radius:14px}QLabel{background:transparent}")
        bv = QVBoxLayout(box); bv.setContentsMargins(14, 10, 14, 12); bv.setSpacing(6)
        ot = QLabel("👑 " + T("الاسترجاع عبر مالك البرنامج فقط — كود جديد عبر تيليجرام أو البريد")); ot.setStyleSheet("font-weight:900;color:#4C1D95;font-size:13px"); ot.setWordWrap(True); bv.addWidget(ot)
        def step(n, text):
            l = QLabel("%s  %s" % (n, T(text))); l.setStyleSheet("font-weight:800;color:#5B21B6;font-size:12px"); l.setWordWrap(True); bv.addWidget(l)
        step("①", "اطلب كوداً جديداً من «برنامج التفعيل» — بدون أي شيء قبله:")
        rr = QHBoxLayout()
        btg = QPushButton("✈  " + T("أرسل لي الكود عبر تيليجرام")); btg.setStyleSheet("QPushButton{background:#E0F2FE;color:#0369A1;border:1px solid #7DD3FC;border-radius:10px;font-weight:800;padding:8px 10px}")
        btg.clicked.connect(self.req_tg); rr.addWidget(btg)
        bml = QPushButton("✉  " + T("أرسل لي الكود بالبريد")); bml.setStyleSheet("QPushButton{background:#FEE2E2;color:#B91C1C;border:1px solid #FCA5A5;border-radius:10px;font-weight:800;padding:8px 10px}")
        bml.clicked.connect(self.req_mail); rr.addWidget(bml); bv.addLayout(rr)
        step("②", "الصق رسالة الكود التي وصلتك:")
        self.ocode = QPlainTextEdit(); self.ocode.setPlaceholderText(T("الصق هنا رسالة الكود [ZK-SQL] التي وصلتك")); self.ocode.setFixedHeight(54); bv.addWidget(self.ocode)
        step("③", "اختر اسم مستخدم جديداً وكلمة سر جديدة:")
        self.ou, self.op1, self.op2 = QLineEdit(), QLineEdit(), QLineEdit()
        self.ou.setPlaceholderText(T("اسم المستخدم الجديد (أحرف إنجليزية وأرقام)")); self.ou.setLayoutDirection(Qt.LeftToRight)
        for w_, ph in ((self.op1, "كلمة السر الجديدة"), (self.op2, "تأكيد كلمة السر الجديدة")):
            w_.setEchoMode(QLineEdit.Password); w_.setPlaceholderText(T(ph))
        for w_ in (self.ou, self.op1, self.op2):
            w_.setMinimumHeight(34); bv.addWidget(w_)
        self.omsg = QLabel(""); self.omsg.setWordWrap(True); self.omsg.setStyleSheet("font-weight:700"); bv.addWidget(self.omsg)
        oc = QPushButton(T("تأكيد الكود وإنشاء الحساب الجديد")); oc.setObjectName("primary"); oc.setMinimumHeight(40); oc.clicked.connect(self.owner_confirm); bv.addWidget(oc)
        po = QWidget(); vo = QVBoxLayout(po); vo.setContentsMargins(6, 8, 6, 6); vo.addWidget(box); vo.addStretch()
        self.tabs.addTab(po, "👑 " + T("المدير / المالك — تيليجرام أو بريد"))
        # 100.17.4 (طلب المالك): لا «إرسال الطلب للمدير» ولا كود 6 أرقام — الاسترجاع فقط عبر مالك البرنامج بكود جديد
        # من «برنامج التفعيل» (تيليجرام أو البريد) للتأكد من عدم اختراق البرنامج. حقول المسار القديم تبقى مخفية للتوافق.
        self.tabs.removeTab(0); self.tabs.tabBar().hide(); pu.setParent(self); pu.hide()
        self.setMinimumWidth(500)

    def _say(self, text, ok=False):
        self.msg.setStyleSheet("font-weight:700;color:%s" % ("#047857" if ok else "#B91C1C")); self.msg.setText(T(text))

    def _name(self):
        return self.u.text().strip().lower()

    def ask(self):
        if not self._name():
            return self._say("اكتب اسم المستخدم أولاً")
        try:
            pwreset.request(self.db, self._name(), _pc())
        except Exception as e:
            return self._say("تعذّر إرسال الطلب: %s" % str(e)[:120])
        self._say("أُرسل الطلب. اطلب الكود من مدير النظام ثم اكتبه هنا مع كلمة السر الجديدة.", True)

    def _new_pw(self):
        if self.p1.text() != self.p2.text():
            self._say("كلمتا السر غير متطابقتين"); return None
        if not self.p1.text():
            self._say("اكتب كلمة السر الجديدة"); return None
        return self.p1.text()

    def change(self):
        if not self._name():
            return self._say("اكتب اسم المستخدم أولاً")
        pw = self._new_pw()
        if pw is None:
            return
        try:
            pwreset.redeem(self.db, self._name(), self.code.text(), pw)
        except ValueError as e:
            return self._say(str(e))
        self.done_user = self._name()
        QMessageBox.information(self, T("استرجاع كلمة السر"), T("تم تغيير كلمة السر. سجّل دخولك بالكلمة الجديدة.")); self.accept()

    def _osay(self, text, ok=False):
        self.omsg.setStyleSheet("font-weight:700;color:%s" % ("#047857" if ok else "#B91C1C")); self.omsg.setText(T(text))

    def _owner_fields(self):
        """100.17.3: اسم المستخدم وكلمة السر الجديدة من مربع المالك نفسه (تُكتب بعد وصول الكود)."""
        name, p1, p2 = self.ou.text().strip().lower(), self.op1.text(), self.op2.text()
        if not name:
            self._osay("اكتب اسم المستخدم الجديد (الخطوة ③)"); return None
        if not p1 or p1 != p2:
            self._osay("كلمتا السر غير متطابقتين" if p1 else "اكتب كلمة السر الجديدة وتأكيدها (الخطوة ③)"); return None
        try:
            from zkapp import security
            bad = security.strong_enough(p1, name)
        except Exception:
            bad = ""
        if bad:
            self._osay(bad); return None
        return name, p1

    def _mid(self):
        from zkapp import license as lic
        return lic.machine_id()

    def req_tg(self):
        """يفتح محادثة بوت «برنامج التفعيل» بطلب كود المالك لهذا الجهاز — بلا أي شرط قبله. محادثة المالك = الكود فوراً."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from zkapp import license as lic
        bot = lic.telegram_bot()
        if not bot:
            return self._osay("لم يُضبط بوت تيليجرام في هذه النسخة — استعمل البريد.")
        QDesktopServices.openUrl(QUrl("https://t.me/%s?start=sql%s" % (bot, self._mid().replace("-", ""))))
        self._osay("فُتح تيليجرام — اضغط «Start/ابدأ» في محادثة البوت. يصلك الكود هناك؛ الصقه في ② ثم أكمل ③.", True)

    def req_mail(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from zkapp import license as lic, licformat as lf
        to = lic.owner_email()
        if not to:
            return self._osay("لم يُضبط بريد المالك في هذه النسخة — استعمل تيليجرام.")
        body = "طلب كود المالك - استرجاع حساب مدير النظام - SQL Server\n[ZK-SQL-REQ]\nرقم الجهاز: %s\nالجهاز: %s" % (self._mid(), _pc())
        QDesktopServices.openUrl(QUrl(lf.mailto(to, "طلب كود المالك SQL Server - استرجاع حساب مدير النظام - AUREX HR PRO", body)))
        self._osay("فُتح برنامج البريد — أرسل الرسالة كما هي، ويصلك الرد بالكود على بريدك؛ الصقه في ② ثم أكمل ③.", True)

    def owner_confirm(self):
        """يتحقق من كود [ZK-SQL] لهذا الجهاز ثم ينشئ حساب المدير الجديد (أو يغيّر كلمة سر مدير بنفس الاسم)."""
        from zkapp import license as lic
        text = self.ocode.toPlainText().strip()
        if not text:
            return self._osay("الصق رسالة الكود التي وصلتك أولاً (الخطوة ②)")
        f = self._owner_fields()
        if f is None:
            return
        ok, m, _until = lic.verify_sqlcode(text)
        if not ok:
            try:
                from .. import protect
                protect.record_incident("كود مالك خاطئ عند استرجاع حساب المدير")
            except Exception:
                pass
            return self._osay(m)
        if pwreset.owner_code_used(self.db, text):                 # 100.29.2: كود المالك للاسترجاع مرة واحدة فقط
            return self._osay("هذا الكود استُعمل من قبل على هذا الجهاز — اطلب كوداً جديداً من المالك لاسترجاع الحساب")
        self._owner_apply(f[1], f[0])
        if self.done_user:
            pwreset.mark_owner_code(self.db, text)

    def owner(self):
        """مسار نافذة كود المالك (OwnerCodeDialog) بحقول الأعلى — يبقى للتوافق."""
        pw = self._new_pw()
        if pw is None:
            return
        from . import syscenter
        d = syscenter.OwnerCodeDialog(self, None, "إنشاء حساب مدير جديد أو استرجاع حساب المدير")
        if d.exec() != QDialog.Accepted:
            return
        text = getattr(d, "verified", "") or d.code.toPlainText().strip()
        if text and pwreset.owner_code_used(self.db, text):        # 100.29.2: كود المالك للاسترجاع مرة واحدة فقط
            return self._osay("هذا الكود استُعمل من قبل على هذا الجهاز — اطلب كوداً جديداً من المالك لاسترجاع الحساب")
        self._owner_apply(pw)
        if self.done_user and text:
            pwreset.mark_owner_code(self.db, text)

    def _owner_apply(self, pw, name=None):
        """100.17.1: اسم جديد = حساب مدير جديد، اسم مدير موجود = كلمة سر جديدة، بلا اسم = حساب المدير الموجود."""
        name = self._name() if name is None else name
        if not name:
            ad = pwreset.admins(self.db)
            if not ad:
                return self._osay("اكتب اسم مستخدم جديداً لإنشاء حساب مدير")
            if len(ad) == 1:
                name = ad[0][0]
            else:
                from PySide6.QtWidgets import QInputDialog
                items = ["%s — %s" % (a, f) if f else a for a, f in ad]
                it, ok = QInputDialog.getItem(self, T("حساب مدير النظام"), T("اختر حساب المدير الذي تريد تغيير كلمة سره:"), items, 0, False)
                if not ok:
                    return
                name = ad[items.index(it)][0]
        try:
            how, name = pwreset.owner_account(self.db, name, pw)
        except ValueError as e:
            return self._osay(str(e))
        self.done_user = name; self.u.setText(name)
        head = T("تم إنشاء حساب مدير نظام جديد ✓") if how == "new" else T("تم تغيير كلمة السر ✓")
        QMessageBox.information(self, T("استرجاع كلمة السر"), head + "\n\n" + T("اسم المستخدم:") + "  " + name + "\n" +
                                T("كل بيانات الجهاز كما هي. سجّل دخولك بهذا الاسم وكلمة السر الجديدة، واحفظهما في مكان آمن."))
        self.accept()


def show_code(parent, username, code):
    QMessageBox.information(parent, T("كود استرجاع كلمة السر"), "%s: %s\n\n%s\n\n        %s  %s\n\n%s" % (
        T("المستخدم"), username, T("أعطِ المستخدم هذا الكود ليكتبه في «نسيت كلمة السر؟» بشاشة الدخول:"), code[:len(code) // 2], code[len(code) // 2:],
        T("صالح 15 دقيقة ولمرة واحدة. لا تعطه إلا لصاحب الحساب نفسه بعد التأكد من هويته.")))


class RequestsDialog(QDialog):
    """للمدير: طلبات استرجاع كلمة السر الواردة من شاشات الدخول (من أي جهاز على نفس القاعدة)."""
    def __init__(self, parent, repo, by):
        super().__init__(parent); self.repo, self.by = repo, by
        self.setWindowTitle(T("طلبات استرجاع كلمة السر")); self.setMinimumSize(520, 360); self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self)
        h = QLabel(T("اختر الطلب واضغط «إصدار كود» ثم أعطِ الكود لصاحب الحساب (هاتفياً أو وجهاً لوجه). تأكد من هويته أولاً.")); h.setWordWrap(True); h.setObjectName("hint"); v.addWidget(h)
        self.lst = QListWidget(); v.addWidget(self.lst, 1)
        r = QHBoxLayout()
        a = QPushButton(T("إصدار كود")); a.setObjectName("primary"); a.clicked.connect(self.issue); r.addWidget(a)
        b = QPushButton(T("رفض الطلب")); b.clicked.connect(self.deny); r.addWidget(b); r.addStretch()
        c = QPushButton(T("إغلاق")); c.clicked.connect(self.accept); r.addWidget(c); v.addLayout(r)
        self.fill()

    def fill(self):
        self.lst.clear()
        for p in pwreset.pending(self.repo.db):
            it = QListWidgetItem("%s — %s · %s · %s" % (p["username"], p["full_name"] or "", p["asked"][:16], p["pc"] or "—")); it.setData(Qt.UserRole, p["username"]); self.lst.addItem(it)
        if self.lst.count() == 0:
            self.lst.addItem(T("لا توجد طلبات استرجاع الآن"))
        self.lst.setCurrentRow(0)

    def _cur(self):
        it = self.lst.currentItem()
        return it.data(Qt.UserRole) if it else None

    def issue(self):
        u = self._cur()
        if not u:
            return
        try:
            code = pwreset.issue(self.repo.db, u, self.by)
        except ValueError as e:
            QMessageBox.warning(self, T("خطأ"), T(str(e))); return
        show_code(self, u, code); self.fill()

    def deny(self):
        u = self._cur()
        if u:
            pwreset.cancel(self.repo.db, u, self.by); self.fill()
