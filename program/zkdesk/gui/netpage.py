"""صفحة «الشبكة والسيرفر» (10.12.0) ونوافذها: تحويل الجهاز إلى سيرفر رئيسي (تثبيت SQL Server 2025 Express ونقل
البيانات)، إصدار رمز ربط لجهاز فرعي، ربط جهاز فرعي، وقائمة الأجهزة المتصلة الآن."""
import threading, time
from PySide6.QtCore import QTimer, Qt, Signal, QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QProgressBar, QPushButton,
                               QVBoxLayout)
from .. import netsys
from ..i18n import T
from . import uikit
from .pages import Page, ask, fill, hero_stat, make_table, run_bg, say

ROLE_ICON = {"single": "device", "main": "db", "branch": "customers"}
ROLE_COL = {"single": ("#64748B", "#F1F5F9"), "main": ("#1D4ED8", "#DBEAFE"), "branch": ("#047857", "#D1FAE5")}


def _paths():
    from .app import CONN_FILE, DBKEY_FILE
    return CONN_FILE, DBKEY_FILE


def ask_db_password(parent, why):
    """كل عملية حساسة بالشبكة تطلب كلمة سر قاعدة البيانات (كبقية إعدادات القاعدة) وترجع مفتاح البيانات أو None."""
    from PySide6.QtWidgets import QInputDialog
    from .. import crypto, dbpass
    _, key_file = _paths()
    pw, ok = QInputDialog.getText(parent, T("كلمة سر قاعدة البيانات"), T(why), QLineEdit.Password)
    if not ok:
        return None
    try:
        return dbpass.unlock(key_file, pw)
    except (crypto.BadKey, ValueError, OSError, KeyError):
        say(parent, "كلمة سر قاعدة البيانات غير صحيحة.", True); return None


class _Bridge(QObject):
    msg = Signal(str, int)
    done = Signal(object, object)


# ------------------------------------------------------------------ تثبيت SQL Server + تحويل لجهاز رئيسي
class InstallDialog(QDialog):
    """تحويل هذا الجهاز إلى السيرفر الرئيسي، خطوة بخطوة مع شريط تقدّم:
    1) تنزيل الملفات الرسمية من مايكروسوفت  2) تثبيت صامت (موافقة ويندوز مرة واحدة)  3) إنشاء القاعدة ونقل البيانات."""
    STEPS = ("تنزيل الملفات من مايكروسوفت", "تثبيت SQL Server Express", "إنشاء القاعدة ونقل البيانات", "جاهز للشبكة")

    def __init__(self, parent, repo=None, master_key=None, migrate=True):
        super().__init__(parent); self.repo, self.key, self.migrate_after = repo, master_key, migrate
        self.setWindowTitle(T("تحويل الجهاز إلى سيرفر رئيسي")); self.setFixedWidth(560); self.result_db = None
        self.setStyleSheet("QDialog{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFFFFF,stop:1 #EEF2FF)}QLabel{background:transparent}"
                           "QProgressBar{background:#E5ECFB;border:none;border-radius:6px;max-height:12px}"
                           "QProgressBar::chunk{border-radius:6px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #2563EB,stop:1 #7C3AED)}")
        v = QVBoxLayout(self); v.setContentsMargins(26, 22, 26, 20); v.setSpacing(10)
        from . import theme
        ic = QLabel(); ic.setPixmap(theme.lux("db", 70, ("#3B82F6", "#7C3AED")).pixmap(70, 70)); ic.setAlignment(Qt.AlignCenter); v.addWidget(ic)
        t = QLabel(T("تحويل هذا الجهاز إلى السيرفر الرئيسي")); t.setAlignment(Qt.AlignCenter); t.setStyleSheet("font-size:20px;font-weight:900;color:#0B1B3F"); v.addWidget(t)
        s = QLabel(T("يُنزَّل SQL Server Express المجاني (2025، أو 2022 على Windows Server 2016) من موقع مايكروسوفت الرسمي ويُثبَّت تلقائياً، ثم تُنقل بياناتك كاملة. بياناتك الحالية تبقى نسخة أمان كما هي."))
        s.setWordWrap(True); s.setAlignment(Qt.AlignCenter); s.setStyleSheet("color:#475569"); v.addWidget(s)
        self.step_lbl = []
        box = QFrame(); box.setObjectName("stp"); box.setStyleSheet("QFrame#stp{background:#fff;border:1px solid #E0E7FF;border-radius:16px}")
        bv = QVBoxLayout(box); bv.setContentsMargins(16, 12, 16, 12)
        for i, st in enumerate(self.STEPS):
            l = QLabel("○  %d. %s" % (i + 1, T(st))); l.setStyleSheet("font-size:13px;color:#94A3B8;font-weight:700"); bv.addWidget(l); self.step_lbl.append(l)
        v.addWidget(box)
        self.status = QLabel(""); self.status.setWordWrap(True); self.status.setStyleSheet("color:#1E3A8A;font-weight:700"); v.addWidget(self.status)
        self.bar = QProgressBar(); self.bar.setRange(0, 100); self.bar.setTextVisible(False); v.addWidget(self.bar)
        row = QHBoxLayout()
        self.go = QPushButton(T("ابدأ التحويل")); self.go.setObjectName("primary"); self.go.setMinimumHeight(44); self.go.clicked.connect(self.start)
        self.cancel = QPushButton(T("إغلاق")); self.cancel.setMinimumHeight(44); self.cancel.clicked.connect(self.reject)
        row.addWidget(self.go, 2); row.addWidget(self.cancel, 1); v.addLayout(row)
        self.br = _Bridge(); self.br.msg.connect(self._msg); self.br.done.connect(self._finished)
        self.timer = QTimer(self); self.timer.timeout.connect(self._poll); self.status_file = None; self.busy = False

    def _step(self, i, state):
        for k, l in enumerate(self.step_lbl):
            if k < i or (k == i and state == "ok"):
                l.setText("✅  %d. %s" % (k + 1, T(self.STEPS[k]))); l.setStyleSheet("font-size:13px;color:#047857;font-weight:800")
            elif k == i:
                l.setText("⏳  %d. %s" % (k + 1, T(self.STEPS[k]))); l.setStyleSheet("font-size:13px;color:#1D4ED8;font-weight:900")

    def _msg(self, text, pct):
        self.status.setText(text)
        if pct >= 0:
            self.bar.setValue(pct)

    def reject(self):
        if not self.busy:
            super().reject()

    def start(self):
        self.busy = True; self.go.setEnabled(False); self.cancel.setEnabled(False)
        if netsys.sql_installed():
            self._step(2, "run"); return self._provision()
        self._step(0, "run")

        def work():
            try:
                def prog(what, d, t):
                    self.br.msg.emit("%s — %.1f / %.1f ميغا" % (what, d / 1048576.0, t / 1048576.0 if t else 0), int(10 * d / t) if t else -1)
                need_odbc = not netsys.odbc_ok().startswith("ODBC Driver 1")
                self.br.done.emit(("prepared", netsys.prepare_install(True, need_odbc, prog)), None)
            except Exception as e:
                self.br.done.emit(None, "تعذّر تنزيل الملفات من مايكروسوفت: %s" % e)
        threading.Thread(target=work, daemon=True).start()

    def _finished(self, res, err):
        if err:
            self.busy = False; self.cancel.setEnabled(True); self.go.setEnabled(True); self.go.setText(T("إعادة المحاولة"))
            self.status.setStyleSheet("color:#B91C1C;font-weight:800"); self.status.setText(err); return
        kind, data = res
        if kind == "prepared":
            ps1, self.status_file, _sa = data
            self._step(1, "run"); self._msg(T("وافق على نافذة ويندوز (صلاحية المدير) ليبدأ التثبيت…"), 10)
            try:
                if not netsys.run_elevated(ps1):
                    return self._finished(None, "لم تتم الموافقة على صلاحية المدير — التثبيت يحتاجها مرة واحدة.")
            except OSError as e:
                return self._finished(None, str(e))
            self.timer.start(1500)
        elif kind == "migrated":
            self.result_db = data
            self._step(3, "ok"); self.bar.setValue(100); self.busy = False
            self.status.setText(T("تم ✓ هذا الجهاز الآن هو السيرفر الرئيسي. أعد تشغيل البرنامج، ثم أنشئ «رمز ربط» لكل جهاز فرعي."))
            self.go.hide(); self.cancel.setEnabled(True); self.cancel.setText(T("تم"))

    def _poll(self):
        pct, text, finished, err = netsys.read_status(self.status_file)
        self._msg(T(text), 10 + int(pct * 0.7))
        if finished:
            self.timer.stop()
            if err:
                return self._finished(None, "فشل التثبيت: %s" % err)
            self._step(2, "run"); self._provision()

    def _provision(self):
        conn_file, _ = _paths()
        if not self.migrate_after or self.repo is None:
            self._step(3, "ok"); self.busy = False; self.cancel.setEnabled(True); self.cancel.setText(T("متابعة"))
            self.status.setText(T("تم تثبيت SQL Server ✓ — أكمل إنشاء قاعدة البيانات.")); self.go.hide(); self.accept_ok = True; return
        src, key = self.repo.db, self.key

        def work():
            try:
                dst, counts = netsys.promote_to_main(conn_file, key, src, progress=lambda t, p: self.br.msg.emit(t, 80 + p // 5))
                self.br.done.emit(("migrated", (dst, counts)), None)
            except Exception as e:
                self.br.done.emit(None, "تعذّر إنشاء القاعدة أو نقل البيانات: %s" % str(e)[:300])
        threading.Thread(target=work, daemon=True).start()


# ------------------------------------------------------------------ رمز الربط (من الرئيسي)
class PairDialog(QDialog):
    def __init__(self, parent, master_key):
        super().__init__(parent); self.key = master_key; self.setWindowTitle(T("ربط جهاز فرعي")); self.setFixedWidth(560)
        v = QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 18); v.setSpacing(10)
        t = QLabel(T("رمز ربط جهاز فرعي")); t.setStyleSheet("font-size:19px;font-weight:900;color:#0B1B3F"); v.addWidget(t)
        h = QLabel(T("1) اختر رقماً سرياً للربط.  2) انسخ الرمز أو احفظه كملف وانقله للجهاز الفرعي.  3) في الجهاز الفرعي اختر «ربط بسيرفر الشبكة» وأدخل الرمز والرقم السري."))
        h.setWordWrap(True); h.setStyleSheet("color:#475569"); v.addWidget(h)
        r = QHBoxLayout(); r.addWidget(QLabel(T("الرقم السري للربط")))
        self.pin = QLineEdit(); self.pin.setEchoMode(QLineEdit.Password); self.pin.setPlaceholderText(T("8 خانات على الأقل")); r.addWidget(self.pin, 1)
        b = QPushButton(T("إنشاء الرمز")); b.setObjectName("primary"); b.clicked.connect(self.make); r.addWidget(b); v.addLayout(r)
        conn_file, _ = _paths()
        rp = QHBoxLayout(); rp.addWidget(QLabel(T("عنوان خارجي / VPN (لفرع في مدينة أخرى)")))
        self.pub = QLineEdit(netsys.read_conf(conn_file).get("public", "")); self.pub.setLayoutDirection(Qt.LeftToRight)
        self.pub.setPlaceholderText("myco.ddns.net,1433  أو  100.64.10.5"); self.pub.setToolTip(T("اختياري: عنوان يصل له الفرع البعيد عبر الإنترنت أو VPN. افصل بين أكثر من عنوان بفاصلة منقوطة ;"))
        rp.addWidget(self.pub, 1); v.addLayout(rp)
        self.addr = QLabel(""); self.addr.setWordWrap(True); self.addr.setStyleSheet("color:#1D4ED8;font-weight:700"); v.addWidget(self.addr)
        self.code = QPlainTextEdit(); self.code.setReadOnly(True); self.code.setMinimumHeight(120); v.addWidget(self.code)
        r2 = QHBoxLayout()
        self.cp = QPushButton(T("نسخ الرمز")); self.cp.clicked.connect(lambda: (QGuiApplication.clipboard().setText(self.code.toPlainText()), say(self, "نُسخ الرمز.")))
        self.sv = QPushButton(T("حفظ كملف .aurexnet")); self.sv.clicked.connect(self.save)
        for x in (self.cp, self.sv):
            x.setEnabled(False); r2.addWidget(x)
        r2.addStretch(); c = QPushButton(T("إغلاق")); c.clicked.connect(self.accept); r2.addWidget(c); v.addLayout(r2)
        w = QLabel(T("⚠️ الرمز يحمل مفتاح بياناتك: لا تشاركه إلا مع أجهزة شركتك، واحتفظ بالرقم السري منفصلاً عنه."))
        w.setWordWrap(True); w.setStyleSheet("color:#B45309;font-size:11.5px"); v.addWidget(w)

    def make(self):
        conn_file, _ = _paths()
        try:
            pub = [netsys.normalize_server(x) for x in self.pub.text().replace("،", ";").split(";") if x.strip()]
            cfg = netsys.read_conf(conn_file); cfg["public"] = "; ".join(pub); netsys.write_conf(conn_file, cfg)
            code = netsys.make_join_code(conn_file, self.key, self.pin.text().strip(), public=pub or None)
        except ValueError as e:
            return say(self, str(e), True)
        self.code.setPlainText(code); self.cp.setEnabled(True); self.sv.setEnabled(True)
        self.addr.setText(T("عناوين السيرفر داخل الرمز: ") + "  ·  ".join(netsys.server_addresses(netsys.conf_port(_paths()[0])) + pub))

    def save(self):
        p, _ = QFileDialog.getSaveFileName(self, T("حفظ رمز الربط"), "AUREX-%s.aurexnet" % netsys.hostname(), "AUREX (*.aurexnet)")
        if p:
            open(p, "w", encoding="utf-8").write(self.code.toPlainText()); say(self, "تم الحفظ:\n" + p)


# ------------------------------------------------------------------ ربط جهاز فرعي (عند أول تشغيل أو من صفحة الشبكة)
class JoinDialog(QDialog):
    """إدخال رمز الربط + الرقم السري + كلمة سر محلية لهذا الجهاز. عند النجاح: self.db, self.key جاهزان."""
    def __init__(self, parent=None):
        super().__init__(parent); self.db = self.key = None; self.setWindowTitle(T("ربط بسيرفر الشبكة")); self.setFixedWidth(540)
        self.setStyleSheet("QDialog{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFFFFF,stop:1 #ECFDF5)}QLabel{background:transparent}")
        v = QVBoxLayout(self); v.setContentsMargins(24, 20, 24, 18); v.setSpacing(8)
        from . import theme
        ic = QLabel(); ic.setPixmap(theme.lux("customers", 62, ("#34D399", "#059669")).pixmap(62, 62)); ic.setAlignment(Qt.AlignCenter); v.addWidget(ic)
        t = QLabel(T("ربط هذا الجهاز كجهاز فرعي")); t.setAlignment(Qt.AlignCenter); t.setStyleSheet("font-size:19px;font-weight:900;color:#064E3B"); v.addWidget(t)
        h = QLabel(T("الصق «رمز الربط» الذي أنشأته من الجهاز الرئيسي (صفحة الشبكة والسيرفر)، أو افتح ملف .aurexnet."))
        h.setWordWrap(True); h.setAlignment(Qt.AlignCenter); h.setStyleSheet("color:#475569"); v.addWidget(h)
        self.code = QPlainTextEdit(); self.code.setPlaceholderText("AUREXNET2:… / AUREXNET1:…"); self.code.setMaximumHeight(90); v.addWidget(self.code)
        fb = QPushButton(T("فتح ملف .aurexnet")); fb.clicked.connect(self.open_file); v.addWidget(fb)
        g = QGridLayout(); g.setSpacing(6)
        self.pin, self.pw, self.pw2, self.server = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        # 100.17.6 (طلب المالك): لا «كلمة سر هذا الجهاز» — يولّد البرنامج كلمة قوية ويحفظها مشفّرة بحساب ويندوز (DPAPI)
        # فيفتح الجهاز الفرعي مباشرة على شاشة اسم المستخدم وكلمة السر. على غير ويندوز تبقى الحقول كالسابق.
        from .. import vault as _vault
        import secrets as _secrets
        self.auto_pw = _vault.supported()
        self.local_pw = (_secrets.token_urlsafe(24) + "aA1!") if self.auto_pw else ""
        for w in (self.pin, self.pw, self.pw2):
            w.setEchoMode(QLineEdit.Password)
        self.server.setPlaceholderText(T("اختياري — مثال 192.168.1.10,1433")); self.server.setLayoutDirection(Qt.LeftToRight)
        for i, (lbl, w) in enumerate((("الرقم السري للربط", self.pin), ("كلمة سر هذا الجهاز", self.pw), ("تأكيد كلمة السر", self.pw2), ("عنوان السيرفر (يدوي)", self.server))):
            lb = QLabel(T(lbl)); g.addWidget(lb, i, 0); g.addWidget(w, i, 1)
            if w in (self.pw, self.pw2) and self.auto_pw:
                lb.hide(); w.hide()
        v.addLayout(g)
        if self.auto_pw:
            n = QLabel(T("بعد الربط يفتح البرنامج مباشرة على شاشة «اسم المستخدم وكلمة السر» — كل موظف يدخل بحسابه الذي أنشأه المدير وحسب صلاحياته."))
            n.setWordWrap(True); n.setStyleSheet("color:#047857;font-weight:700;font-size:11.5px"); v.addWidget(n)
        self.err = QLabel(""); self.err.setWordWrap(True); self.err.setStyleSheet("color:#B91C1C;font-weight:700"); v.addWidget(self.err)
        self.test_btn = QPushButton("🔌 " + T("فحص الاتصال بالسيرفر")); self.test_btn.setMinimumHeight(38)
        self.test_btn.setToolTip(T("يتأكد أن السيرفر يرد على الشبكة قبل الربط")); self.test_btn.clicked.connect(self.test_conn); v.addWidget(self.test_btn)
        r = QHBoxLayout(); self.ok = QPushButton(T("ربط الآن")); self.ok.setObjectName("primary"); self.ok.setMinimumHeight(42); self.ok.clicked.connect(self.go)
        c = QPushButton(T("إلغاء")); c.setMinimumHeight(42); c.clicked.connect(self.reject); r.addWidget(self.ok, 2); r.addWidget(c, 1); v.addLayout(r)

    def open_file(self):
        p, _ = QFileDialog.getOpenFileName(self, T("رمز الربط"), "", "AUREX (*.aurexnet);;*.*")
        if p:
            self.code.setPlainText(open(p, encoding="utf-8").read().strip())

    def _servers(self):
        svs = [netsys.normalize_server(self.server.text())]
        if self.code.toPlainText().strip() and self.pin.text().strip():
            try:
                svs += list(netsys.read_join_code(self.code.toPlainText(), self.pin.text()).get("servers") or [])
            except ValueError:
                pass
        return [x for x in svs if x]

    def test_conn(self):
        """100.17.7: زر «فحص الاتصال» — يفحص عنوان السيرفر (اليدوي و/أو من رمز الربط) قبل الربط، بخيط خلفي."""
        svs = self._servers()
        if not svs:
            return self._show(T("اكتب عنوان السيرفر، أو الصق رمز الربط مع الرقم السري، ثم اضغط «فحص الاتصال»."), "#B91C1C")
        self._show(T("جارِ فحص الاتصال…"), "#1D4ED8"); self.test_btn.setEnabled(False)
        self._tb = _Bridge(); self._tb.done.connect(self._tested)
        threading.Thread(target=lambda: self._tb.done.emit(netsys.check_servers(svs), None), daemon=True).start()

    def _tested(self, res, _e):
        self.test_btn.setEnabled(True)
        lines = [("✅ " if ok else "❌ ") + sv + "  —  " + T("متصل" if ok else "لا يرد") for sv, ok in res]
        if any(ok for _, ok in res):
            self._show(T("السيرفر متاح — يمكنك الربط الآن.") + "\n" + "\n".join(lines), "#047857")
        else:
            self._show(T("السيرفر لا يرد. تأكد أن جهاز السيرفر يعمل وعلى نفس الشبكة، وأن الجدار الناري يسمح بالمنفذ 1433، وأن العنوان صحيح.") + "\n" + "\n".join(lines), "#B91C1C")

    def _show(self, text, col):
        self.err.setStyleSheet("color:%s;font-weight:700" % col); self.err.setText(text)

    def go(self):
        self.err.setStyleSheet("color:#B91C1C;font-weight:700")
        conn_file, key_file = _paths()
        if not self.auto_pw:
            if self.pw.text() != self.pw2.text():
                return self.err.setText(T("كلمتا السر غير متطابقتين"))
            self.local_pw = self.pw.text()
        try:
            data = netsys.read_join_code(self.code.toPlainText(), self.pin.text())
        except ValueError as e:
            return self.err.setText(str(e))
        self.err.setText(T("جارِ الاتصال بالسيرفر…")); self.ok.setEnabled(False)
        # 100.17.5: الاتصال بخيط خلفي — النافذة لا «تتجمّد» (لا يستجيب)، وتظهر العناوين أثناء تجربتها
        pw, manual = self.local_pw, netsys.normalize_server(self.server.text()) or None
        if manual:
            self.server.setText(manual)
        self._br = _Bridge(); self._br.msg.connect(lambda t, _p: self.err.setText(t)); self._br.done.connect(self._joined); self._data = data

        def work():
            try:
                res = netsys.join_network(conn_file, key_file, data, pw, manual,
                                          progress=lambda sv: self._br.msg.emit(T("جارِ تجربة العنوان") + " " + sv + " …", -1),
                                          probe=lambda h, p: netsys.test_tcp(h, p, 3))
                self._br.done.emit(res, None)
            except (ValueError, ConnectionError) as e:
                self._br.done.emit(None, str(e))
            except Exception as e:
                self._br.done.emit(None, T("تعذّر الربط: ") + str(e)[:300])
        threading.Thread(target=work, daemon=True).start()

    def remember_local(self):
        """يحفظ كلمة سر الجهاز المولَّدة بحساب ويندوز؛ إن تعذّر الحفظ تُعرض مرة واحدة ليحتفظ بها المستخدم."""
        from .. import vault as _vault
        if not self.local_pw:
            return
        ok = _vault.remember("dbpass", self.local_pw) if _vault.supported() else False
        if self.auto_pw and not ok:
            say(self, T("تعذّر حفظ كلمة سر الجهاز تلقائياً. احتفظ بها — يطلبها البرنامج عند الفتح:") + "\n\n" + self.local_pw, True, "كلمة سر الجهاز")

    def _joined(self, res, err):
        if err:
            self.ok.setEnabled(True); self.err.setText(err); return
        data = self._data
        self.db, self.key, sv = res
        self.remember_local()
        say(self, "تم الربط بالسيرفر %s ✓\nالجهاز الرئيسي: %s\n\nسجّل الدخول الآن باسم المستخدم وكلمة السر." % (sv, data.get("main", "")))
        self.accept()


# ------------------------------------------------------------------ صفحة الشبكة والسيرفر
class NetworkPage(Page):
    def __init__(self, repo, lc, win=None, version=""):
        super().__init__(repo, lc, "الشبكة والسيرفر", "جهاز رئيسي عليه SQL Server وأجهزة فرعية على نفس الشبكة — كل جهاز حسب صلاحيات مستخدمه")
        self.win, self.version = win, version
        self._head.setStyleSheet("QFrame#pagehead{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0F172A,stop:.55 #1E3A8A,stop:1 #B45309);border:none;border-radius:22px}")
        self.h_role, self.h_on, self.h_srv = hero_stat(self, "دور هذا الجهاز", "—"), hero_stat(self, "أجهزة متصلة الآن", "0"), hero_stat(self, "قاعدة البيانات", "—")
        cards = QHBoxLayout(); cards.setSpacing(12); self.role_cards = {}
        for key, (title, desc) in (("single", ("جهاز منفرد", "قاعدة محلية على هذا الجهاز فقط — الوضع الافتراضي")),
                                   ("main", ("الجهاز الرئيسي", "عليه SQL Server والقاعدة، ويقوم بالسحب التلقائي وتيليجرام وخادم الجوال والنسخ")),
                                   ("branch", ("جهاز فرعي", "يتصل بالرئيسي عبر الشبكة؛ كل الشاشات حسب صلاحية المستخدم، بلا أعمال آلية مكررة"))):
            p = uikit.panel(margins=(16, 14, 16, 14)); h = QHBoxLayout()
            from . import theme
            ic = QLabel(); ic.setPixmap(theme.lux(ROLE_ICON[key], 46).pixmap(46, 46)); h.addWidget(ic)
            c = QVBoxLayout(); a = QLabel(T(title)); a.setStyleSheet("font-size:16px;font-weight:900;color:#0B1B3F"); c.addWidget(a)
            b = QLabel(T(desc)); b.setWordWrap(True); b.setStyleSheet("font-size:11.5px;color:#475569"); c.addWidget(b); h.addLayout(c, 1)
            badge = QLabel(""); h.addWidget(badge); p.body.addLayout(h); p.badge = badge
            cards.addWidget(p, 1); self.role_cards[key] = p
        self.v.addLayout(cards)
        body = QHBoxLayout(); body.setSpacing(12)
        self.act = uikit.panel("ماذا تريد أن تفعل؟"); self.act_box = QVBoxLayout(); self.act_box.setSpacing(8); self.act.body.addLayout(self.act_box); self.act.body.addStretch()
        self.act.setFixedWidth(400); body.addWidget(self.act)
        lst = uikit.panel("الأجهزة المتصلة بالسيرفر", "تُحدَّث كل دقيقة")
        self.t = make_table(["الجهاز", "الموقع/الفرع", "الدور", "المستخدم", "الإصدار", "العنوان", "آخر اتصال", "الحالة"]); self.t.setShowGrid(False); self.t.verticalHeader().setDefaultSectionSize(38)
        lst.body.addWidget(self.t, 1)
        self.note = QLabel(""); self.note.setWordWrap(True); self.note.setStyleSheet("color:#475569;font-size:11.5px"); lst.body.addWidget(self.note)
        body.addWidget(lst, 1); self.v.addLayout(body, 1)
        # 100.37.1: قائمة الأجهزة المتصلة كل دقيقة والصفحة ظاهرة بس، والاستعلام على SQL Server بخيط خلفي
        from . import theme
        self._timer = theme.vis_timer(self, 60000, self.refresh_clients)

    def _diag(self):
        if self.win and hasattr(self.win, "open"):
            self.win.open("netdiag")

    def _btn(self, text, fn, primary=False, tip=""):
        b = QPushButton(T(text)); b.setMinimumHeight(44); b.setToolTip(T(tip)); b.setProperty("perm", "dbsettings")
        if primary:
            b.setObjectName("primary")
        b.clicked.connect(fn); self.act_box.addWidget(b); return b

    def _info(self, text, col="#334155"):
        l = QLabel(T(text)); l.setWordWrap(True); l.setStyleSheet("color:%s;font-size:12px;background:#F8FAFC;border-radius:10px;padding:8px" % col); self.act_box.addWidget(l)

    def refresh(self):
        conn_file, _ = _paths()
        r = netsys.role(conn_file); cfg = netsys.read_conf(conn_file)
        self.h_role.big.setText(T({"single": "منفرد", "main": "رئيسي", "branch": "فرعي"}[r]))
        self.h_srv.big.setText("SQL Server" if self.repo.db.kind == "mssql" else T("محلية"))
        for k, p in self.role_cards.items():
            on = k == r; fg, bg = ROLE_COL[k]
            p.setStyleSheet(uikit.PANEL_QSS + ("QFrame#panel{border:2px solid %s;background:%s}" % (fg, bg) if on else ""))
            p.badge.setText(T("هذا الجهاز ✓") if on else ""); p.badge.setStyleSheet("color:%s;font-weight:900" % fg)
        while self.act_box.count():
            w = self.act_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        if r == "single":
            self._info("هذا الجهاز يعمل بقاعدة محلية. لتشغيل البرنامج على أكثر من جهاز: اجعل جهازاً واحداً «رئيسياً» (يبقى شغّالاً طوال الدوام)، ثم اربط الباقي كأجهزة فرعية.")
            self._btn("تحويل هذا الجهاز إلى سيرفر رئيسي", self.promote, True, "تنزيل وتثبيت SQL Server Express المناسب لنظامك ونقل كل البيانات")
            self._btn("ربط هذا الجهاز بسيرفر موجود (فرعي)", self.join)
        elif r == "main":
            self._info("السيرفر: %s · قاعدة %s\nعناوين الربط: %s" % (cfg.get("server", ""), cfg.get("database", ""), "  ·  ".join(netsys.server_addresses(netsys.conf_port(_paths()[0])))), "#1D4ED8")
            self._btn("إنشاء رمز ربط لجهاز فرعي", self.pair, True)
            self._btn("🔌 فحص الاتصال وسرعة الشبكة وقاعدة SQL", self._diag, tip="الاتصال بين الأجهزة، سرعة الشبكة، وفحص وإصلاح SQL Server")
            self._btn("نشر التحديث للأجهزة الفرعية", self.publish, tip="يضع مثبّت نسختك الحالية في القاعدة فتتحدث كل الأجهزة الفرعية منه بدون إنترنت")
            self._upd_line()
            self._btn("اسم هذا الموقع / الفرع", self.site)
            self._btn("فروع في مدن أخرى (إنترنت / VPN)", self.remote_help)
            self._btn("فحص منفذ الشبكة 1433", self.check_port)
            self._btn("تثبيت/إصلاح SQL Server وتعريف ODBC", self.repair_sql)
            self._dash_line()
        else:
            self._info("مرتبط بالسيرفر: %s\nالجهاز الرئيسي: %s\nالأعمال الآلية (السحب التلقائي، تيليجرام، خادم الجوال، النسخ المجدول) يقوم بها الرئيسي فقط." % (cfg.get("server", ""), cfg.get("main", "")), "#047857")
            self._btn("فحص الاتصال بالسيرفر", self.check_conn, True)
            self._btn("🔌 فحص الاتصال وسرعة الشبكة وقاعدة SQL", self._diag)
            info = netsys.branch_needs_update(self.repo.db, self.version) if self.repo.db.kind == "mssql" else None
            if info:
                self._btn("⬆ تحديث من الجهاز الرئيسي إلى %s" % info["version"], lambda: self.update_from_main(info), True)
            self._btn("اسم هذا الموقع / الفرع", self.site)
            self._btn("تغيير عنوان السيرفر", self.change_server)
            self._btn("تثبيت تعريف ODBC 18 (أسرع وأكثر أماناً)", self.install_odbc)
        self.apply_perms(); self.refresh_clients()

    def refresh_clients(self):
        if self.repo.db.kind != "mssql":
            fill(self.t, []); self.h_on.big.setText("—")
            self.note.setText(T("تظهر هنا الأجهزة المتصلة عند تشغيل البرنامج على SQL Server.")); return
        if getattr(self, "_cl_busy", False):
            return
        self._cl_busy = True; db = self.repo.db

        def done(rows, err):
            self._cl_busy = False
            if not err and rows is not None:
                self._show_clients(rows)
        run_bg(self, lambda: netsys.clients(db), done)

    def _show_clients(self, rows):
        data = [(r["host"], r.get("site") or "—", T({"main": "رئيسي", "branch": "فرعي"}.get(r["role"], r["role"])), r["usr"], r["version"], r["ip"], str(r["last_seen"])[11:16] or "—",
                 T("● متصل") if r["online"] else T("○ غير متصل")) for r in rows]
        fill(self.t, data, ["#047857" if r["online"] else "#94A3B8" for r in rows])
        self.h_on.big.setText(str(sum(1 for r in rows if r["online"])))
        old = sorted({r["version"] for r in rows if r["online"] and r["version"] and r["version"] != self.version})
        self.note.setText(T("⚠️ أجهزة تعمل بإصدار مختلف (%s) — حدّثها حتى تعمل كل الأجهزة بنفس النسخة.") % "، ".join(old) if old else T("كل الأجهزة المتصلة على نفس الإصدار ✓"))

    def _upd_line(self):
        from PySide6.QtWidgets import QCheckBox
        info = netsys.update_info(self.repo.db) if self.repo.db.kind == "mssql" else None
        self._info(("التحديث المنشور للفروع: %s (%.0f ميغا) — %s" % (info["version"], float(info["size"] or 0) / 1048576, str(info["published"])[:16]))
                   if info else "لم يُنشر تحديث للفروع بعد.", "#6D28D9")
        a = QCheckBox(T("نشر تلقائي عند تحديث هذا الجهاز")); a.setChecked(self.repo.setting("net_autopub", "1") == "1")
        a.toggled.connect(lambda x: self.repo.set_setting("net_autopub", "1" if x else "0")); self.act_box.addWidget(a)
        f = QCheckBox(T("التحديث إلزامي على الأجهزة الفرعية")); f.setChecked(self.repo.setting("net_forced", "0") == "1"); f.toggled.connect(self._forced)
        self.act_box.addWidget(f)

    def _forced(self, on):
        self.repo.set_setting("net_forced", "1" if on else "0")
        try:
            netsys.set_forced(self.repo.db, on)
        except Exception:
            pass

    def _dash_line(self):
        from .. import mobile
        on = self.repo.setting("mobile_enabled", "0") == "1"
        url = "https://%s:%d/dash" % (mobile.lan_ip(), int(self.repo.num_setting("mobile_port", 8787)))
        self._info(("📱 لوحة المدير على الجوال: %s\nافتحها من جوال على نفس الشبكة وادخل بحساب البرنامج (صلاحية التقارير)." % url) if on else
                   "📱 لوحة المدير على الجوال: فعّل «تطبيق الجوال» من صفحة الجوال أولاً، ثم افتح https://IP:8787/dash", "#0F766E")

    def site(self):
        from PySide6.QtWidgets import QInputDialog
        conn_file, _ = _paths()
        t, ok = QInputDialog.getText(self, T("اسم الموقع"), T("اسم هذا الموقع أو الفرع (يظهر في قائمة الأجهزة المتصلة):"), text=netsys.site_name(conn_file))
        if ok:
            netsys.set_site(conn_file, t)
            if self.repo.db.kind == "mssql":
                netsys.heartbeat(self.repo.db, netsys.role(conn_file), "", self.version, site=t.strip())
            self.refresh()

    def remote_help(self):
        say(self, T("ربط فرع في مدينة أخرى بالجهاز الرئيسي — طريقتان:\n\n"
                    "1) الأفضل والأكثر أماناً: شبكة VPN بين المقرين (مثل Tailscale أو ZeroTier أو VPN الراوتر). بعدها يحصل الجهاز الرئيسي على عنوان VPN "
                    "(مثل 100.x.x.x) — اكتبه في «عنوان خارجي / VPN» عند إنشاء رمز الربط.\n\n"
                    "2) عبر الإنترنت مباشرة: عنوان ثابت أو اسم DDNS للراوتر في المقر الرئيسي، مع تحويل المنفذ 1433 إلى الجهاز الرئيسي. "
                    "الاتصال مشفّر (TLS) وبحساب SQL خاص بالبرنامج، لكن يُفضّل VPN دائماً.\n\n"
                    "الفرع يجرّب عناوين الشبكة المحلية أولاً ثم العناوين الخارجية تلقائياً. تأكد أن سرعة الإنترنت مناسبة — كل الشاشات تعمل على القاعدة المركزية."),
            False, "فروع بعيدة")

    def publish(self):
        """نشر المثبّت للفروع: من صفحة التحديثات (نسخة هذا الجهاز) أو من ملف مثبّت على الجهاز."""
        if not self.need("dbsettings"):
            return
        from .. import selfupdate
        import hashlib, re as _re
        if ask(self, T("جلب مثبّت نسختك الحالية (%s) من الإنترنت ونشره للأجهزة الفرعية؟\n(لا — لاختيار ملف مثبّت من جهازك)") % self.version):
            def work():
                v = netsys.auto_publish(self.repo.db, "0.0.0", forced=self.repo.setting("net_forced", "0") == "1")
                if not v:
                    latest = selfupdate.check("0")
                    if latest and selfupdate.is_newer(latest["version"], self.version):
                        raise ValueError("النسخة على الإنترنت (%s) أحدث من هذا الجهاز — حدّث الجهاز الرئيسي أولاً ثم انشر." % latest["version"])
                    raise ValueError(selfupdate.LAST_ERROR or "تعذّر جلب المثبّت من الإنترنت")
                return v
        else:
            p, _ = QFileDialog.getOpenFileName(self, T("اختر مثبّت البرنامج"), "", "AUREX Setup (*.exe)")
            if not p:
                return
            m = _re.search(r"(\d+\.\d+\.\d+)", p.rsplit("/", 1)[-1].rsplit("\\", 1)[-1])
            if not m:
                return say(self, "اسم الملف يجب أن يحتوي رقم النسخة مثل AUREX_HR_PRO_Setup_100.10.1.exe", True)

            def work():
                # 100.29.2: المثبّت من ملف يُنشر فقط إن كانت بصمته في latest.json موقّع (بجانب الملف أو من الإنترنت)،
                # لأن الأجهزة الفرعية ترفض أي مثبّت غير موقّع بمفتاح التحديثات.
                import json as _json, os as _os
                sha = hashlib.sha256(open(p, "rb").read()).hexdigest()
                docs = []
                side = _os.path.join(_os.path.dirname(p), "latest.json")
                try:
                    docs.append(_json.load(open(side, encoding="utf-8")))
                except (OSError, ValueError):
                    pass
                sig = netsys.find_signed(sha, docs)
                if sig is None:
                    sig = netsys.find_signed(sha, [selfupdate.check_raw("0") or {}])
                if sig is None:
                    raise ValueError("هذا المثبّت غير موقّع بمفتاح البرنامج (لم أجد بصمته في ملف التحديث latest.json الموقّع). "
                                     "انشره من الإنترنت، أو ضع ملف latest.json الرسمي بجانبه في نفس المجلد.")
                netsys.publish_update(self.repo.db, p, sig["version"], sha, "", self.repo.setting("net_forced", "0") == "1",
                                      sig["slot"], sig.get("url", ""), sig.get("sig", ""))
                return sig["version"]

        def done(v, err):
            if err:
                return say(self, "تعذّر النشر: %s" % str(err)[:300], True)
            self.log("نشر التحديث %s للأجهزة الفرعية" % v)
            say(self, "✅ نُشرت النسخة %s — ستظهر رسالة التحديث على الأجهزة الفرعية خلال دقيقة." % v, False, "التحديث"); self.refresh()
        from .pages import run_bg
        run_bg(self, work, done)

    def update_from_main(self, info):
        from .updateprompt import NetUpdatePrompt
        NetUpdatePrompt(self, self.repo, info, self.version).exec()

    # ---- الأفعال
    def promote(self):
        if not self.need("dbsettings"):
            return
        if not netsys.is_windows():
            return say(self, "تثبيت SQL Server متاح على ويندوز فقط.", True)
        from .syscenter import require_owner_code                 # 100.15.0: التحويل لسيرفر بكود المالك فقط (تيليجرام/بريد)
        if not require_owner_code(self, self.repo):
            self.log("إلغاء التحويل إلى سيرفر — بلا كود المالك"); return
        if not ask(self, "سيُنزَّل SQL Server Express (مجاني من مايكروسوفت: 2025، أو 2022 على Windows Server 2016؛ يحتاج إنترنت ونحو 300 ميغا) ويُثبَّت على هذا الجهاز، ثم تُنقل كل بياناتك إليه.\n"
                         "اجعل هذا الجهاز هو الذي يبقى شغّالاً طوال الدوام. متابعة؟"):
            return
        key = ask_db_password(self, "أدخل كلمة سر قاعدة البيانات لتأكيد التحويل:")
        if key is None:
            return
        d = InstallDialog(self, self.repo, key); d.exec()
        if d.result_db is not None:
            self.log("تحويل الجهاز إلى سيرفر رئيسي (SQL Server)")
            from . import bgmode                                      # 100.15.0: السيرفر يعمل بالخلفية دائماً ومع تشغيل ويندوز
            try:
                u = self.win.user["username"] if self.win is not None and getattr(self.win, "user", None) else None
                bgmode.set_wanted(self.repo, True, u)                  # 100.15.2: إعداد خاص بهذا الجهاز
            except Exception:
                pass
            bgmode.set_autostart(True)
            say(self, "اكتمل التحويل. سيُعاد تشغيل البرنامج الآن على SQL Server.")
            if self.win and hasattr(self.win, "restart_app"):
                self.win.restart_app()

    def pair(self):
        if not self.need("dbsettings"):
            return
        key = ask_db_password(self, "أدخل كلمة سر قاعدة البيانات لإنشاء رمز ربط:")
        if key is not None:
            self.log("إنشاء رمز ربط جهاز فرعي"); PairDialog(self, key).exec()

    def join(self):
        if not self.need("dbsettings"):
            return
        if not ask(self, "ربط هذا الجهاز بسيرفر يعني أنه سيعمل على بيانات الجهاز الرئيسي بدل قاعدته المحلية الحالية (تبقى محفوظة كما هي). متابعة؟"):
            return
        conn_file, key_file = _paths()
        import os

        def _read(p):        # 100.10.2: جهاز منفرد قد لا يملك ملف إعدادات اتصال بعد — كان الزر ينهار هنا
            try:
                return open(p, encoding="utf-8").read() if os.path.exists(p) else ""
            except OSError:
                return ""
        backup = (_read(conn_file), _read(key_file))
        d = JoinDialog(self)
        if d.exec() == QDialog.Accepted and d.db is not None:
            cfg = netsys.read_conf(conn_file)
            if backup[0]:
                cfg["previous_local"] = backup[0]
            netsys.write_conf(conn_file, cfg)
            if backup[1]:
                open(key_file + ".local.bak", "w", encoding="utf-8").write(backup[1])
            say(self, "تم. سيُعاد تشغيل البرنامج على السيرفر.")
            if self.win and hasattr(self.win, "restart_app"):
                self.win.restart_app()

    def check_port(self):
        ok = any(netsys.test_tcp(a.split(",")[0]) for a in netsys.server_addresses(netsys.conf_port(_paths()[0])) if "," in a)
        say(self, "المنفذ 1433 مفتوح ويستقبل الاتصال ✓" if ok else "المنفذ 1433 لا يستقبل الاتصال — استعمل «تثبيت/إصلاح SQL Server» أو تحقق من الجدار الناري.", not ok)

    def check_conn(self):
        conn_file, _ = _paths(); sv = netsys.read_conf(conn_file).get("server", "")
        t0 = time.time()
        try:
            self.repo.db.one("SELECT 1 AS ok"); say(self, "الاتصال بالسيرفر %s سليم ✓ (%d ms)" % (sv, (time.time() - t0) * 1000))
        except Exception as e:
            say(self, "تعذّر الاتصال بالسيرفر %s:\n%s" % (sv, str(e)[:200]), True)

    def change_server(self):
        from PySide6.QtWidgets import QInputDialog
        conn_file, _ = _paths(); cfg = netsys.read_conf(conn_file)
        sv, ok = QInputDialog.getItem(self, T("عنوان السيرفر"), T("اختر أو اكتب عنوان السيرفر (IP,1433 أو اسم الجهاز):"), cfg.get("servers") or [cfg.get("server", "")], 0, True)
        if ok and sv.strip():
            sv = netsys.normalize_server(sv); cfg["server"] = sv; netsys.write_conf(conn_file, cfg); self.log("تغيير عنوان السيرفر إلى %s" % sv.strip())
            say(self, "حُفظ العنوان. أعد تشغيل البرنامج ليتصل به."); self.refresh()

    def _elevated_only(self, with_sql):
        if not netsys.is_windows():
            return say(self, "متاح على ويندوز فقط.", True)
        try:
            ps1, status, _ = netsys.prepare_install(with_sql=with_sql, with_odbc=True)
            if netsys.run_elevated(ps1):
                say(self, "بدأ التثبيت في الخلفية (نافذة ويندوز). عند الانتهاء أعد تشغيل البرنامج.")
        except Exception as e:
            say(self, "تعذّر التنزيل: %s" % e, True)

    def repair_sql(self):
        if self.need("dbsettings") and ask(self, "إعادة تشغيل تثبيت/إصلاح SQL Server وضبط المنفذ والجدار الناري؟"):
            self._elevated_only(not netsys.sql_installed())

    def install_odbc(self):
        if self.need("dbsettings"):
            self._elevated_only(False)
