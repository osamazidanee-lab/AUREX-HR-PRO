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
        v = QVBoxLayout(self); v.setSpacing(8)
        t = QLabel("🔑 " + T("نسيت كلمة السر؟")); t.setStyleSheet("font-size:18px;font-weight:900"); v.addWidget(t)
        h = QLabel(T("① اكتب اسم المستخدم واضغط «إرسال الطلب للمدير» — يصله الطلب على أي جهاز (الرئيسي أو الفرعي).\n② المدير يعطيك كوداً من 6 أرقام (من صفحة «المستخدمون»).\n③ اكتب الكود وكلمة السر الجديدة هنا."))
        h.setWordWrap(True); h.setObjectName("hint"); v.addWidget(h)
        h2 = QLabel(T("مالك البرنامج ونسيت اسم المستخدم وكلمة السر؟ اكتب اسم مستخدم جديداً وكلمة سر جديدة وتأكيدها، ثم اضغط «أنا مدير النظام ولا يوجد مدير آخر» واطلب كود المالك عبر تيليجرام — يُنشأ لك حساب مدير جديد وتبقى كل البيانات كما هي."))
        h2.setWordWrap(True); h2.setStyleSheet("color:#6D28D9;font-weight:700;font-size:11.5px"); v.addWidget(h2)
        self.u = QLineEdit(username); self.u.setPlaceholderText(T("اسم المستخدم")); v.addWidget(self.u)
        b1 = QPushButton(T("إرسال الطلب للمدير")); b1.setObjectName("primary"); b1.clicked.connect(self.ask); v.addWidget(b1)
        self.code = QLineEdit(); self.code.setPlaceholderText(T("كود الاسترجاع (6 أرقام)")); self.code.setMaxLength(8); self.code.setAlignment(Qt.AlignCenter)
        self.code.setStyleSheet("font-size:20px;font-weight:800;letter-spacing:4px"); v.addWidget(self.code)
        self.p1, self.p2 = QLineEdit(), QLineEdit()
        for w, ph in ((self.p1, "كلمة السر الجديدة"), (self.p2, "تأكيد كلمة السر الجديدة")):
            w.setEchoMode(QLineEdit.Password); w.setPlaceholderText(T(ph)); v.addWidget(w)
        self.msg = QLabel(""); self.msg.setWordWrap(True); self.msg.setStyleSheet("font-weight:700"); v.addWidget(self.msg)
        r = QHBoxLayout()
        own = QPushButton("👑 " + T("أنا مدير النظام ولا يوجد مدير آخر")); own.setToolTip(T("استرجاع حساب المدير بكود المالك لهذا الجهاز (تيليجرام أو البريد) — حتى لو نسيت اسم المستخدم")); own.clicked.connect(self.owner); r.addWidget(own)
        r.addStretch()
        ok = QPushButton(T("تغيير كلمة السر")); ok.setObjectName("primary"); ok.clicked.connect(self.change); r.addWidget(ok)
        no = QPushButton(T("إغلاق")); no.clicked.connect(self.reject); r.addWidget(no); v.addLayout(r)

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

    def owner(self):
        """100.17.1: المالك نسي اسم المستخدم وكلمة السر: كود المالك لهذا الجهاز ([ZK-SQL] من «مدير التراخيص»، يُطلب
        بتيليجرام أو البريد) ← اسم جديد = حساب مدير جديد، اسم مدير موجود = كلمة سر جديدة، بلا اسم = حساب المدير الموجود.
        كل بيانات الجهاز تبقى كما هي."""
        pw = self._new_pw()
        if pw is None:
            return self._say("اكتب اسم مستخدم جديداً وكلمة سر جديدة وتأكيدها أولاً، ثم اضغط هذا الزر")
        name = self._name()
        if name:
            try:
                from zkapp import security
                bad = security.strong_enough(pw, name)
            except Exception:
                bad = ""
            if bad:
                return self._say(bad)
        from . import syscenter
        if syscenter.OwnerCodeDialog(self, None, "إنشاء حساب مدير جديد أو استرجاع حساب المدير").exec() != QDialog.Accepted:
            return
        if not name:
            ad = pwreset.admins(self.db)
            if not ad:
                return self._say("اكتب اسم مستخدم جديداً لإنشاء حساب مدير")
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
            return self._say(str(e))
        self.done_user = name; self.u.setText(name)
        head = T("تم إنشاء حساب مدير نظام جديد ✓") if how == "new" else T("تم تغيير كلمة السر ✓")
        QMessageBox.information(self, T("استرجاع كلمة السر"), head + "\n\n" + T("اسم المستخدم:") + "  " + name + "\n" +
                                T("كل بيانات الجهاز كما هي. سجّل دخولك بهذا الاسم وكلمة السر الجديدة، واحفظهما في مكان آمن."))
        self.accept()


def show_code(parent, username, code):
    QMessageBox.information(parent, T("كود استرجاع كلمة السر"), "%s: %s\n\n%s\n\n        %s  %s\n\n%s" % (
        T("المستخدم"), username, T("أعطِ المستخدم هذا الكود ليكتبه في «نسيت كلمة السر؟» بشاشة الدخول:"), code[:3], code[3:],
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
