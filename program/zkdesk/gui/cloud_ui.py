# -*- coding: utf-8 -*-
"""100.23.0 — واجهة التحكم السحابي داخل البرنامج: «الدعم الفني»، شاشة القفل عند التجميد، والتفعيل بدون إنترنت (QR)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTextBrowser, QVBoxLayout, QWidget)

from .. import cloudclient
from ..i18n import T, get_lang
from .pages import Page, icon_btn, run_bg
from .syscenter import _card


def _ver():
    from .app import VERSION
    return VERSION


class SupportPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الدعم الفني", "أرسل مشكلتك لمزوّد البرنامج مباشرة — تصله مع نسخة البرنامج ونظام التشغيل، ويصلك الرد هنا")
        h = QHBoxLayout(); self.v.addLayout(h, 1)
        fc, fv = _card("طلب دعم جديد", "لا تُرسل أسماء موظفين أو رواتب — فقط وصف المشكلة")
        self.subject = QLineEdit(); self.subject.setPlaceholderText(T("عنوان المشكلة — مثلاً: جهاز البصمة لا يسحب")); fv.addWidget(self.subject)
        self.text = QPlainTextEdit(); self.text.setPlaceholderText(T("اشرح ماذا حدث ومتى…")); self.text.setMinimumHeight(170); fv.addWidget(self.text)
        from PySide6.QtWidgets import QCheckBox
        self.with_log = QCheckBox(T("إرفاق آخر سطور سجل الأخطاء")); self.with_log.setChecked(True); fv.addWidget(self.with_log)
        fv.addWidget(icon_btn("إرسال للدعم", self.send, "upload", "", "")); self.st = QLabel(""); self.st.setWordWrap(True); fv.addWidget(self.st); fv.addStretch()
        h.addWidget(fc, 2)
        rc, rv = _card("المحادثة مع الدعم", "تتحدّث تلقائياً كل بضع ساعات — أو اضغط «تحديث»")
        self.log = QTextBrowser(); self.log.setLayoutDirection(Qt.RightToLeft); rv.addWidget(self.log, 1)
        rv.addWidget(icon_btn("تحديث", self.refresh_remote, "refresh", "", ""))
        h.addWidget(rc, 3)
        self.render()

    def render(self):
        import html
        items = [(m["t"], "me", m["subject"] + "\n" + m["text"]) for m in cloudclient.mine(self.lc)]
        items += [(r["t"], "them", r["text"]) for r in cloudclient.replies(self.lc)]
        items.sort(key=lambda x: x[0])
        out = []
        for t, who, text in items[-40:]:
            body = html.escape(text).replace("\n", "<br>")
            if who == "me":
                out.append('<table width="100%%" cellspacing="4"><tr><td align="right"><table cellpadding="9"><tr><td bgcolor="#E0E7FF">%s<br><span style="color:#64748B;font-size:11px">%s · %s</span></td></tr></table></td></tr></table>' % (body, T("أنت"), t))
            else:
                out.append('<table width="100%%" cellspacing="4"><tr><td align="left"><table cellpadding="9"><tr><td bgcolor="#DCFCE7">%s<br><span style="color:#64748B;font-size:11px">%s · %s</span></td></tr></table></td></tr></table>' % (body, T("الدعم الفني"), t))
        self.log.setHtml('<div dir="%s">%s</div>' % ("ltr" if get_lang() == "en" else "rtl", "".join(out) or "<p style='color:#64748B'>%s</p>" % T("لا توجد رسائل بعد.")))

    def send(self):
        s, t = self.subject.text(), self.text.toPlainText()
        err = cloudclient.error_tail() if self.with_log.isChecked() else ""
        self.st.setText(T("…جاري الإرسال"))

        def done(ok, e):
            if e or not ok:
                self.st.setText(T("✖ تعذّر الإرسال: %s") % (e or T("لا يوجد اتصال بالإنترنت"))); return
            self.subject.clear(); self.text.clear(); self.st.setText(T("✔ وصل طلبك للدعم — سيصلك الرد هنا")); self.render()
        run_bg(self, lambda: cloudclient.send_ticket(self.lc, s, t, _ver(), err), done)

    def refresh_remote(self):
        run_bg(self, lambda: cloudclient.fetch(self.lc), lambda ok, e: self.render())


class LockOverlay(QWidget):
    """يغطي النافذة عند تجميد النسخة أو انتهاء فترة السماح — البصمات والخدمات تستمر بالخلفية."""
    def __init__(self, win):
        super().__init__(win); self.win = win
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("LockOverlay{background:rgba(5,10,24,232)}")
        v = QVBoxLayout(self); v.addStretch()
        box = QWidget(); box.setObjectName("lockbox"); box.setMaximumWidth(620)
        box.setStyleSheet("#lockbox{background:#0F1E45;border:1px solid #C9A227;border-radius:22px} QLabel{color:#F4EAD2}")
        bv = QVBoxLayout(box); bv.setContentsMargins(30, 26, 30, 26); bv.setSpacing(12)
        self.icon = QLabel("❄"); self.icon.setAlignment(Qt.AlignCenter); self.icon.setStyleSheet("font-size:44px;color:#E3C77F"); bv.addWidget(self.icon)
        self.title = QLabel(""); self.title.setAlignment(Qt.AlignCenter); self.title.setStyleSheet("font-size:21px;font-weight:800;color:#FFFFFF"); bv.addWidget(self.title)
        self.msg = QLabel(""); self.msg.setWordWrap(True); self.msg.setAlignment(Qt.AlignCenter); self.msg.setStyleSheet("font-size:14px;color:#D9DEEA"); bv.addWidget(self.msg)
        ok = QLabel(T("✔ سحب البصمات وتطبيق الجوال والخدمة على السيرفر تعمل كالمعتاد — لا يُحذف أي شيء."))
        ok.setWordWrap(True); ok.setAlignment(Qt.AlignCenter); ok.setStyleSheet("color:#86EFAC;font-size:12.5px"); bv.addWidget(ok)
        r = QHBoxLayout()
        for t, fn, prim in (("إعادة التحقق", self.recheck, True), ("إدخال كود تفعيل", self.activate, False), ("طلب دعم", self.support, False)):
            b = QPushButton(T(t)); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(fn)
            b.setStyleSheet("QPushButton{padding:9px 16px;border-radius:11px;font-weight:800;%s}" % (
                "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #E3C77F,stop:1 #9A6B12);color:#1E1B0B;border:none" if prim else "background:transparent;color:#F4EAD2;border:1px solid #C9A227"))
            r.addWidget(b)
        bv.addLayout(r)
        self.st = QLabel(""); self.st.setAlignment(Qt.AlignCenter); self.st.setStyleSheet("color:#E3C77F"); bv.addWidget(self.st)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(box, 1); h.addStretch(); v.addLayout(h); v.addStretch()
        self.hide()

    def show_state(self, st, text):
        self.icon.setText({"frozen": "❄", "locked_offline": "⌁"}.get(st, "⏻"))
        self.title.setText(T({"frozen": "النسخة موقوفة مؤقتاً", "locked_offline": "يلزم التحقق من الترخيص"}.get(st, "الترخيص موقوف")))
        self.msg.setText(T(text)); self.setGeometry(self.win.rect()); self.raise_(); self.show(); self.setFocus()

    def recheck(self):
        self.st.setText(T("…جاري التحقق"))
        run_bg(self, lambda: cloudclient.fetch(self.win.lc), lambda ok, e: (self.st.setText("" if ok else T("✖ لا يوجد اتصال بالإنترنت")), self.win.apply_cloud_state()))

    def activate(self):
        from .app import ActivateDialog
        if ActivateDialog(self.win.lc).exec() == QDialog.Accepted:
            self.win.lc._put("ctl_ok_at", __import__("time").time().__int__())
            self.win.apply_cloud_state()

    def support(self):
        d = QDialog(self); d.setWindowTitle(T("طلب دعم")); d.resize(520, 360); v = QVBoxLayout(d)
        s = QLineEdit(); s.setPlaceholderText(T("عنوان المشكلة")); v.addWidget(s); t = QPlainTextEdit(); v.addWidget(t, 1)
        st = QLabel(""); v.addWidget(st)
        b = QPushButton(T("إرسال")); v.addWidget(b)

        def go():
            try:
                ok = cloudclient.send_ticket(self.win.lc, s.text(), t.toPlainText(), _ver(), cloudclient.error_tail())
            except Exception as e:
                return st.setText(str(e))
            st.setText(T("✔ تم الإرسال") if ok else T("✖ لا يوجد اتصال بالإنترنت"))
        b.clicked.connect(go); d.exec()


class OfflineQrDialog(QDialog):
    """التفعيل بدون إنترنت: رمز QR فيه طلب التفعيل — يصوّره المالك بجواله ويرد بكود."""
    def __init__(self, parent=None):
        super().__init__(parent)
        from zkapp import license as lic, licformat as lf
        from .more import qr_image
        self.setWindowTitle(T("التفعيل بدون إنترنت")); v = QVBoxLayout(self)
        txt = lf.build_request("", "", "", lic.machine_id())
        img = QLabel(); img.setPixmap(QPixmap.fromImage(qr_image(txt, 300))); img.setAlignment(Qt.AlignCenter); v.addWidget(img)
        v.addWidget(QLabel(T("1) صوّر الرمز بجوالك وأرسله لمزوّد البرنامج (واتساب أو تيليجرام).\n2) يصلك كود تفعيل — الصقه في نافذة التفعيل واضغط «تفعيل».")))
        m = QLabel("رقم الجهاز: <b>%s</b>" % lic.machine_id()); m.setTextInteractionFlags(Qt.TextSelectableByMouse); m.setAlignment(Qt.AlignCenter); v.addWidget(m)
        b = QPushButton(T("تم")); b.clicked.connect(self.accept); v.addWidget(b)
