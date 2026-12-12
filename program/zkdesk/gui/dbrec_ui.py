"""100.17.0: نافذة «نسيت كلمة سر قاعدة البيانات؟» — الاسترجاع بكود من مالك البرنامج عبر تيليجرام أو البريد."""
import socket

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QVBoxLayout)

from .. import dbrec
from ..i18n import T

_QSS = ("QDialog{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFFFFF,stop:1 #EEF2FF)}QLabel{background:transparent}"
        "QFrame#recstep{background:#FFFFFF;border:1px solid #E0E7FF;border-radius:16px}"
        "QLabel#recnum{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #2563EB,stop:1 #7C3AED);color:#fff;border-radius:13px;"
        "font-weight:900;font-size:13px;min-width:26px;max-width:26px;min-height:26px;max-height:26px}"
        "QLabel#rectitle{font-size:14px;font-weight:900;color:#0B1B3F}QLabel#rechint{color:#64748B;font-size:11.5px}"
        "QPushButton#tg{background:#E0F2FE;color:#0369A1;border:1px solid #7DD3FC;border-radius:12px;font-weight:800;padding:9px 14px}"
        "QPushButton#ml{background:#FEE2E2;color:#B91C1C;border:1px solid #FCA5A5;border-radius:12px;font-weight:800;padding:9px 14px}"
        "QFrame#recwarn{background:#FFF7ED;border:1px solid #FED7AA;border-radius:12px}")


def _pc():
    try:
        return socket.gethostname()
    except Exception:
        return ""


def _step(v, n, title, hint=""):
    box = QFrame(); box.setObjectName("recstep"); bv = QVBoxLayout(box); bv.setContentsMargins(14, 12, 14, 12); bv.setSpacing(7)
    h = QHBoxLayout(); num = QLabel(str(n)); num.setObjectName("recnum"); num.setAlignment(Qt.AlignCenter); h.addWidget(num)
    t = QLabel(T(title)); t.setObjectName("rectitle"); h.addWidget(t, 1); bv.addLayout(h)
    if hint:
        l = QLabel(T(hint)); l.setObjectName("rechint"); l.setWordWrap(True); bv.addWidget(l)
    v.addWidget(box)
    return bv


class DbRecoverDialog(QDialog):
    """① إرسال الطلب للمالك (تيليجرام/بريد)  ② لصق كود [ZK-REC]  ③ كلمة سر جديدة. عند النجاح: self.key, self.new_pw."""

    def __init__(self, key_file, parent=None, pub=None, mid=None):
        super().__init__(parent); self.key_file, self.key, self.new_pw = key_file, None, ""
        if pub is None or mid is None:
            try:
                p, m = dbrec._ctx()
            except Exception:
                p, m = None, "—"
            pub, mid = pub or p, mid or m
        self.pub, self.mid = pub, mid
        self.setWindowTitle(T("استرجاع كلمة سر قاعدة البيانات")); self.setFixedWidth(560); self.setLayoutDirection(Qt.RightToLeft); self.setStyleSheet(_QSS)
        v = QVBoxLayout(self); v.setContentsMargins(24, 18, 24, 18); v.setSpacing(10)
        from . import theme
        ic = QLabel(); ic.setPixmap(theme.lux("key", 62, ("#F59E0B", "#7C3AED")).pixmap(62, 62)); ic.setAlignment(Qt.AlignCenter); v.addWidget(ic)
        t = QLabel(T("نسيت كلمة سر قاعدة البيانات؟")); t.setAlignment(Qt.AlignCenter); t.setStyleSheet("font-size:20px;font-weight:900;color:#0B1B3F"); v.addWidget(t)
        s = QLabel(T("يصلك من مالك البرنامج «كود استرجاع» لهذا الجهاز فقط، فتختار كلمة سر جديدة وتعود كل بياناتك كما هي."))
        s.setWordWrap(True); s.setAlignment(Qt.AlignCenter); s.setStyleSheet("color:#475569"); v.addWidget(s)
        self.ready = dbrec.available(key_file, mid if mid != "—" else None)
        if not self.ready:
            w = QFrame(); w.setObjectName("recwarn"); wv = QVBoxLayout(w); wv.setContentsMargins(14, 10, 14, 10)
            l = QLabel(T("⚠️ لا توجد نسخة استرجاع على هذا الجهاز (تُنشأ تلقائياً عند أول فتح للقاعدة بعد تحديث 100.17.0).\n"
                         "البدائل: افتح البرنامج على جهاز فرعي مرتبط بنفس السيرفر، أو استرجع نسخة احتياطية بكلمة سرها."))
            l.setWordWrap(True); l.setStyleSheet("color:#9A3412;font-weight:700"); wv.addWidget(l); v.addWidget(w)
        b1 = _step(v, 1, "أرسل طلب الاسترجاع للمالك", "رقم هذا الجهاز: %s" % mid)
        r = QHBoxLayout()
        self.btg = QPushButton("✈  " + T("إرسال عبر تيليجرام")); self.btg.setObjectName("tg"); self.btg.clicked.connect(self.send_tg); r.addWidget(self.btg)
        self.bml = QPushButton("✉  " + T("إرسال بالبريد")); self.bml.setObjectName("ml"); self.bml.clicked.connect(self.send_mail); r.addWidget(self.bml)
        self.bcp = QPushButton(T("نسخ الطلب")); self.bcp.clicked.connect(self.copy_req); r.addWidget(self.bcp); b1.addLayout(r)
        b2 = _step(v, 2, "الصق كود الاسترجاع الذي وصلك", "يصلك على نفس المحادثة في تيليجرام أو على بريدك. صالح 48 ساعة ولمرة واحدة.")
        self.code = QPlainTextEdit(); self.code.setPlaceholderText(T("الصق رسالة كود الاسترجاع [ZK-REC] كاملة هنا")); self.code.setFixedHeight(78); b2.addWidget(self.code)
        pb = QPushButton(T("لصق من الحافظة")); pb.clicked.connect(lambda: self.code.setPlainText(QApplication.clipboard().text())); b2.addWidget(pb, 0, Qt.AlignLeft)
        b3 = _step(v, 3, "اختر كلمة سر جديدة لقاعدة البيانات")
        self.p1, self.p2 = QLineEdit(), QLineEdit()
        for w_, ph in ((self.p1, "كلمة السر الجديدة"), (self.p2, "تأكيد كلمة السر الجديدة")):
            w_.setEchoMode(QLineEdit.Password); w_.setPlaceholderText(T(ph)); w_.setMinimumHeight(38); b3.addWidget(w_)
        self.remember = QCheckBox(T("فتح تلقائي على هذا الجهاز")); b3.addWidget(self.remember)
        self.msg = QLabel(""); self.msg.setWordWrap(True); self.msg.setStyleSheet("font-weight:800"); v.addWidget(self.msg)
        rr = QHBoxLayout()
        self.ok = QPushButton(T("استرجاع وفتح البرنامج")); self.ok.setObjectName("primary"); self.ok.setMinimumHeight(44); self.ok.clicked.connect(self.go); rr.addWidget(self.ok, 2)
        c = QPushButton(T("إلغاء")); c.setMinimumHeight(44); c.clicked.connect(self.reject); rr.addWidget(c, 1); v.addLayout(rr)
        for w_ in (self.btg, self.bml, self.bcp, self.code, pb, self.p1, self.p2, self.ok):
            w_.setEnabled(self.ready)

    def _say(self, text, ok=False):
        self.msg.setStyleSheet("font-weight:800;color:%s" % ("#047857" if ok else "#B91C1C")); self.msg.setText(T(text))

    def _token(self):
        try:
            return dbrec.request_token(self.key_file, self.mid)
        except Exception as e:
            self._say(str(e)); return None

    def send_tg(self):
        from zkapp import license as lic
        tok = self._token()
        if not tok:
            return
        bot = lic.telegram_bot()
        if not bot:
            return self._say("لم يُضبط بوت تيليجرام في هذه النسخة — استعمل البريد أو «نسخ الطلب».")
        QDesktopServices.openUrl(QUrl("https://t.me/%s?start=%s" % (bot, tok)))
        self._say("فُتح تيليجرام — اضغط «Start/ابدأ» في محادثة البوت ليصل الطلب للمالك.", True)

    def send_mail(self):
        from zkapp import license as lic, licformat as lf
        tok = self._token()
        if not tok:
            return
        to = lic.owner_email()
        if not to:
            return self._say("لم يُضبط بريد المالك في هذه النسخة — استعمل تيليجرام أو «نسخ الطلب».")
        QDesktopServices.openUrl(QUrl(lf.mailto(to, "طلب استرجاع كلمة سر قاعدة البيانات - AUREX HR PRO", dbrec.request_mail(tok, self.mid, _pc()))))
        self._say("فُتح برنامج البريد — أرسل الرسالة كما هي.", True)

    def copy_req(self):
        tok = self._token()
        if tok:
            QApplication.clipboard().setText(dbrec.request_mail(tok, self.mid, _pc())); self._say("نُسخ الطلب — أرسله للمالك بأي طريقة.", True)

    def go(self):
        if self.p1.text() != self.p2.text():
            return self._say("كلمتا السر غير متطابقتين")
        text = self.code.toPlainText().strip() or QApplication.clipboard().text()
        try:
            self.key = dbrec.recover(self.key_file, text, self.p1.text(), self.pub, self.mid)
        except ValueError as e:
            try:
                from .. import protect
                protect.record_incident("كود استرجاع قاعدة بيانات خاطئ")
            except Exception:
                pass
            return self._say(str(e))
        self.new_pw = self.p1.text()
        self.accept()
