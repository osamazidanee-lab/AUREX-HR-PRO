"""نوافذ PySide6: تشغيل ← كود قاعدة البيانات ← SQL Server ← تفعيل ← دخول ← النافذة الرئيسية."""
import os, sys
import time as _time
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QIcon, QDesktopServices, QFont, QPainter, QPen, QPixmap, QColor
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLayout, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QInputDialog, QSizePolicy, QSplashScreen, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)
from zkapp import license as lic, licformat as lf, security
from .. import auditchain, backup, crypto, dbpass, dbsettings, netdiag, netsys, schema, sqlsrv, vault
from .. import i18n
from ..i18n import T, Ts
from ..licensing import Licensing
from ..repo import Repo
from .. import perms, fieldperms
from . import cloud_ui, guard_pages, netdiag_page, secsrv_page, shield_pages, smart_pages, units_page
from . import paypages, campage, modset
from . import appctl_page, changespage, otpages, bgmode, homecards, livepage, attsearch, bcast, brandfx, emppage, fonts, netpage, shiftspage, tamperpage, extra_pages as xp, hr_pages as hr, hrplus, settingsplus, more, pages, pdf, sys_pages, syscenter, theme, updateprompt
from .. import automation
from .bg import AnimatedBackground, DockItem, StatusDock, NavPopup
from .pages import EmployeeDialog, fit_window, rtl_form  # noqa: F401 — EmployeeDialog يُستورد من app في أدوات أخرى

VERSION = "101.1.0"
BRAND = "IT-OSAMA ZIDAN"                      # يظهر بجانب رقم النسخة (100.10.1)
from ..verinfo import display as _vdisp  # noqa: E402  5.0: الإصدار التجاري
VERSION_TAG = "v%s · %s" % (_vdisp(VERSION), BRAND)

CONN_FILE = os.path.join(os.environ.get("ZK_DESK_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4"), "conn.json")
DBKEY_FILE = os.path.join(os.path.dirname(CONN_FILE), "dbkey.json")
DEFAULT_SERVER = r".\SQLEXPRESS"


def ar(bb):
    """أزرار عربية بدل Cancel/OK/Save."""
    for std, text in ((QDialogButtonBox.Ok, "موافق"), (QDialogButtonBox.Cancel, "إلغاء"), (QDialogButtonBox.Save, "حفظ")):
        b = bb.button(std)
        if b:
            b.setText(text)
    return bb


def msg(parent, title, text, error=False):
    (QMessageBox.warning if error else QMessageBox.information)(parent, title, text)


# ------------------------------------------------------------------ شاشة بدء التشغيل

from PySide6.QtCore import QObject as _QObject


class _MouseNav(_QObject):
    """100.39.1: زر رجوع/تقدّم الماوس من أي مكان بالنافذة الرئيسية، حتى فوق الجداول والقوائم."""
    def __init__(self, win):
        super().__init__(win); self.win = win

    def eventFilter(self, obj, ev):
        try:
            if ev.type() == QEvent.MouseButtonPress and ev.button() in (Qt.BackButton, Qt.ForwardButton) \
                    and hasattr(obj, "window") and obj.window() is self.win:
                (self.win.go_back if ev.button() == Qt.BackButton else self.win.go_forward)()
                return True
        except RuntimeError:
            pass
        return False

class SplashScreen(QSplashScreen):
    """100.29.0 — شاشة البدء بنفس دائرة C (كحلي بخط ذهبي رفيع وشبكة ذهبية)، والشعار والحالة بالوسط والإصدار أسفلها."""

    def __init__(self):
        pm = self._paint(460, "جارٍ تهيئة البرنامج…")
        super().__init__(pm)
        self.setWindowFlag(Qt.FramelessWindowHint, True); self.setAttribute(Qt.WA_TranslucentBackground, True)

    def show_status(self, text):
        self.setPixmap(self._paint(460, text))
        self.repaint()
        QApplication.processEvents()

    @staticmethod
    def _paint(size, status_text):
        """100.31.0: نفس الدائرة الملكية (ليلي/نهاري) بحجم أصغر لشاشة تشغيل السيرفر وتحميل قاعدة البيانات."""
        from . import royal
        dk = royal.is_dark(); dpr = 2.0; pm = QPixmap(int(size * dpr), int(size * dpr)); pm.fill(Qt.transparent); pm.setDevicePixelRatio(dpr)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        royal.paint(p, QRectF(0, 0, size, size), 1.7, VERSION_TAG, dk)
        c = QPointF(size / 2, size * .34); royal.paint_logo_ring(p, c, size * .3, 1.7, dk)
        logo = _oz_pixmap(); ls = size * .16; box = QRectF(c.x() - ls / 2, c.y() - ls / 2, ls, ls)
        p.setPen(QPen(QColor("#E9C46A" if dk else "#C99A3D"), 2)); p.setBrush(QColor("#FFFFFF")); p.drawRoundedRect(box.adjusted(-4, -4, 4, 4), ls * .27, ls * .27)
        p.drawPixmap(box, logo, QRectF(logo.rect()))
        f = QFont(fonts.family()); f.setPixelSize(int(size * .062)); f.setBold(True); f.setLetterSpacing(QFont.AbsoluteSpacing, size * .016); p.setFont(f)
        p.setPen(QColor("#F3D98B" if dk else "#13234A")); p.drawText(QRectF(0, size * .52, size, size * .08), Qt.AlignCenter, "AUREX")
        f2 = QFont(fonts.family()); f2.setPixelSize(int(size * .022)); f2.setBold(True); f2.setLetterSpacing(QFont.AbsoluteSpacing, size * .01); p.setFont(f2)
        p.setPen(QColor("#C9A227" if dk else "#A8781F")); p.drawText(QRectF(0, size * .6, size, size * .04), Qt.AlignCenter, "◆  HR PRO  ◆")
        f3 = QFont(fonts.family()); f3.setPixelSize(int(size * .03)); f3.setBold(True); p.setFont(f3); p.setPen(QColor("#C9D1E8" if dk else "#3A4670"))
        p.drawText(QRectF(0, size * .68, size, size * .05), Qt.AlignCenter, T(status_text))
        p.end()
        return pm


def auth_card(dlg, title, sub):
    """بطاقة بيضاء برأس شعار A لشاشات الدخول وقاعدة البيانات."""
    dlg.setObjectName("authwin"); dlg.setFixedWidth(440)                # تصميم 10.10.0: بطاقة مدمجة بوسط الشاشة
    outer = QVBoxLayout(dlg); outer.setContentsMargins(18, 18, 18, 18)
    card = QFrame(); card.setObjectName("authcard"); outer.addWidget(card)
    v = QVBoxLayout(card); v.setContentsMargins(28, 18, 28, 22); v.setSpacing(8)
    top = QHBoxLayout(); top.addStretch(); top.addWidget(brandfx.Rings(_oz_pixmap(), 124)); top.addStretch(); v.addLayout(top)
    for text, name in (("AUREX HR PRO", "authsub"), (title, "authtitle"), (sub, "authsub")):
        if text:
            l = QLabel(text); l.setObjectName(name); l.setAlignment(Qt.AlignCenter); l.setWordWrap(True); v.addWidget(l)
    tag = QLabel(VERSION_TAG); tag.setAlignment(Qt.AlignCenter); tag.setLayoutDirection(Qt.LeftToRight)
    tag.setStyleSheet("color:#7C3AED;font-size:11px;font-weight:800;letter-spacing:.5px;background:#F5F3FF;border-radius:9px;padding:2px 10px")
    v.addWidget(tag, 0, Qt.AlignCenter)
    return v


def auth_field(v, label, w, ic):
    l = QLabel(T(label)); l.setObjectName("authfield"); v.addWidget(l)
    inside = v.parentWidget() is not None and v.parentWidget().objectName() == "loginform"
    w.setMinimumHeight(34 if inside else 42)
    if inside:                                         # 100.31.3: أيقونات ذهبية خطية داخل الدائرة الملكية (بدل الأيقونات الملونة)
        from . import design2, royal
        icn = {"emp": "users", "customers": "users", "lock": "lock"}.get(ic, "users")
        w.addAction(QIcon(design2.pix(icn, 18, "#E9C46A" if royal.is_dark() else "#A8781F", 2.0)), QLineEdit.LeadingPosition)
    else:
        w.addAction(theme.lux(ic, 24), QLineEdit.LeadingPosition)
    v.addWidget(w)


def auth_buttons(v, ok_text, on_ok, on_cancel):
    bb = ar(QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel))
    ok = bb.button(QDialogButtonBox.Ok); ok.setText(ok_text); ok.setObjectName("primary"); ok.setMinimumWidth(180)
    bb.accepted.connect(on_ok); bb.rejected.connect(on_cancel); v.addSpacing(4); v.addWidget(bb)


class _LazyPages(dict):
    """صفحات تُبنى عند أول طلب: «in» و len والتكرار تشمل كل الأقسام المسجّلة، و items() الصفحات المبنية فقط."""
    def __init__(self, build):
        super().__init__(); self._build, self._make = build, {}

    def register(self, key, make):
        self._make[key] = make

    def __missing__(self, key):
        if key not in self._make:
            raise KeyError(key)
        w = self._build(key, self._make[key]); dict.__setitem__(self, key, w); return w

    def __contains__(self, key):
        return key in self._make

    def __len__(self):
        return len(self._make)

    def __iter__(self):
        return iter(list(self._make))

    def keys(self):
        return list(self._make)

    def get(self, key, default=None):
        return self[key] if key in self._make else default

    def built(self, key):
        return dict.__contains__(self, key)

    def drop(self, key):
        """100.37.0: ينسى صفحة مبنية فتنبنى من جديد عند فتحها (بالألوان الجديدة بعد تغيير المظهر)."""
        return dict.pop(self, key, None)


class UnlockDialog(QDialog):
    """فتح قاعدة البيانات بكلمة السر. أول مرة: تحديد كلمة السر (وخادم SQL Server)."""
    MAX_FAILS = 5

    def __init__(self, first, db_path=None):
        super().__init__()
        self.first, self.fails = first, 0
        self.setWindowTitle("AUREX HR PRO - " + (T("إنشاء قاعدة البيانات") if first else T("فتح قاعدة البيانات")))
        v = auth_card(self, T("إنشاء قاعدة البيانات") if first else T("فتح قاعدة البيانات"),
                      "هذا أول تشغيل: اختر كلمة سر لقاعدة البيانات. تُحفظ على هذا الجهاز فيفتح البرنامج بعدها تلقائياً، وتُطلب فقط عند تغيير إعدادات القاعدة. لا يمكن استرجاعها إن نُسيت." if first
                      else "أدخل كلمة سر قاعدة البيانات لفتح البرنامج.")
        self.pw, self.pw2, self.server = QLineEdit(), QLineEdit(), QLineEdit(DEFAULT_SERVER)
        for w in (self.pw, self.pw2):
            w.setEchoMode(QLineEdit.Password)
        auth_field(v, "كلمة سر قاعدة البيانات", self.pw, "lock")
        if first:
            auth_field(v, "تأكيد كلمة المرور", self.pw2, "lock")
        self.remember_pw = QCheckBox("فتح تلقائي على هذا الجهاز (لا تُطلب كلمة المرور عند كل تشغيل)")
        if vault.supported():
            # افتراضياً مفعّلة: أغلب الأجهزة التي يُنزَّل عليها البرنامج جهاز شخصي واحد لموظف واحد، فتذكّر كلمة
            # السر هو الخيار الأنسب لمعظم المستخدمين. تبقى اختيارية ويقدر أي مستخدم يلغي تفعيلها متى شاء.
            self.remember_pw.setChecked(True)
            v.addWidget(self.remember_pw)
            hint = QLabel("أي شخص يدخل حساب ويندوز الحالي سيفتح البرنامج تلقائياً بلا كلمة سر."); hint.setWordWrap(True); hint.setObjectName("authwarn")
            v.addWidget(hint)
            if not first:
                saved = vault.recall("dbpass")
                if saved:
                    self.pw.setText(saved)
        self.err = QLabel(""); self.err.setObjectName("autherr"); self.err.setWordWrap(True); v.addWidget(self.err)
        auth_buttons(v, "فتح" if not first else "إنشاء", self.accept, self.reject)
        if not first:
            # 100.17.0: نسيان كلمة سر قاعدة البيانات ← كود استرجاع من المالك (تيليجرام/بريد)
            fb = QPushButton(T("نسيت كلمة سر قاعدة البيانات؟")); fb.setFlat(True); fb.setCursor(Qt.PointingHandCursor)
            fb.setStyleSheet("QPushButton{color:#6D28D9;font-weight:800;border:none;background:transparent;padding:6px}QPushButton:hover{color:#4C1D95;text-decoration:underline}")
            fb.clicked.connect(lambda: self.done(3)); v.addWidget(fb, 0, Qt.AlignCenter)
        if first:
            # جهاز فرعي جديد: لا ينشئ قاعدة، بل يتصل بقاعدة الجهاز الرئيسي برمز الربط (10.12.0)
            jb = QPushButton(T("ربط بسيرفر الشبكة (جهاز فرعي)")); jb.setMinimumHeight(40); jb.clicked.connect(lambda: self.done(2)); v.addWidget(jb)
        self.pw.setFocus()


ACT_QSS = """
QDialog#loginwin QFrame#midbox { background: rgba(255,255,255,0.05); border: 1px solid rgba(212,175,55,0.45); border-radius: 15px; }
QDialog#loginwin QLabel#midcap { color: #8F9BBF; font-size: 11px; }
QDialog#loginwin QLabel#midval { color: #F3D98B; font-size: 16px; font-weight: 900; }
QDialog#loginwin QPushButton#midcopy { background: rgba(212,175,55,0.18); color: #F3D98B; border: none; border-radius: 10px; padding: 5px 12px; font-weight: 800; }
QDialog#loginwin QPushButton#midcopy:hover { background: rgba(212,175,55,0.32); }
QDialog#loginwin QPushButton#actbtn { background: rgba(255,255,255,0.06); color: #E6EAF7; border: 1px solid rgba(255,255,255,0.16); border-radius: 12px; min-height: 34px; font-size: 12px; font-weight: 800; }
QDialog#loginwin QPushButton#actbtn:hover { border-color: #F3D98B; color: #F3D98B; }
QDialog#loginwin QPlainTextEdit#actcode { background: rgba(0,0,0,0.30); color: #FFFFFF; border: 1px solid #D4AF37; border-radius: 15px; padding: 6px 10px; font-size: 12px; }
"""


class ActivateDialog(QDialog):
    """كود تفعيل واحد: يُلصق من الحافظة (أو الرسالة كاملة) ويعمل مرة واحدة."""
    def __init__(self, lc, reason=""):
        super().__init__()
        self.lc = lc
        self.setWindowTitle(T("تفعيل البرنامج"))
        # 100.29.0 — التصميم المعتمد رقم 2: نفس دائرة C لشاشة الدخول (أول شاشة يراها الزبون بعد التنزيل)
        from . import loginfx
        self.setStyleSheet(loginfx.QSS + ACT_QSS)
        v = loginfx.login_shell(self, T("تفعيل البرنامج"), reason, _oz_pixmap(), "", VERSION_TAG, lux=True)   # 100.31.0: أفخم بأحجار وحلقة لآلئ
        box = QFrame(); box.setObjectName("midbox"); h = QHBoxLayout(box); h.setContentsMargins(14, 6, 8, 6); h.setSpacing(10)
        cap = QLabel(T("رقم الجهاز")); cap.setObjectName("midcap")
        self.mid = QLabel("\u202a%s\u202c" % lic.machine_id()); self.mid.setObjectName("midval"); self.mid.setTextInteractionFlags(Qt.TextSelectableByMouse); self.mid.setLayoutDirection(Qt.LeftToRight)
        cp = QPushButton(T("نسخ")); cp.setObjectName("midcopy"); cp.setCursor(Qt.PointingHandCursor); cp.clicked.connect(lambda: QApplication.clipboard().setText(lic.machine_id()))
        h.addWidget(cap); h.addWidget(self.mid, 1); h.addWidget(cp); v.addWidget(box); v.addSpacing(4)
        r2 = QHBoxLayout(); r2.setSpacing(6)
        for text, fn in (("تيليجرام", self.tg), ("البريد", self.mail), ("بدون إنترنت (QR)", self.qr)):
            b = QPushButton(T(text)); b.setObjectName("actbtn"); b.setCursor(Qt.PointingHandCursor); b.setToolTip(T("طلب كود التفعيل من المالك")); b.clicked.connect(fn); r2.addWidget(b)
        v.addLayout(r2); v.addSpacing(4)
        self.code = QPlainTextEdit(); self.code.setObjectName("actcode"); self.code.setFixedHeight(70); self.code.setPlaceholderText(T("الصق كود التفعيل أو الرسالة كاملة هنا")); v.addWidget(self.code)
        v.addSpacing(6)
        ok = QPushButton(T("تفعيل")); ok.setObjectName("loginbtn"); ok.setCursor(Qt.PointingHandCursor); ok.setDefault(True); ok.clicked.connect(self.go); v.addWidget(ok)
        pb = QPushButton(T("لصق من الحافظة")); pb.setObjectName("logincancel"); pb.setCursor(Qt.PointingHandCursor); pb.clicked.connect(self.paste); v.addWidget(pb, 0, Qt.AlignHCenter)
        v.addStretch(1)
        self.brand.setToolTip(T("1) اطلب الكود من المالك عبر تيليجرام أو البريد.   2) انسخ الرسالة التي تصلك.   3) اضغط «لصق من الحافظة» ثم «تفعيل»."))

    def paste(self):
        self.code.setPlainText(QApplication.clipboard().text())

    def qr(self):
        from . import cloud_ui
        cloud_ui.OfflineQrDialog(self).exec()

    def mail(self):
        to = lic.owner_email()
        if not to:
            return msg(self, "البريد", "لم يُضبط بريد المالك في هذه النسخة.", True)
        QDesktopServices.openUrl(QUrl(lf.mailto(to, "طلب تفعيل AUREX HR PRO", lf.build_request("", "", "", lic.machine_id()))))

    def tg(self):
        bot = lic.telegram_bot()
        if not bot:
            return msg(self, "تيليجرام", "لم يُضبط بوت تيليجرام في هذه النسخة.", True)
        QDesktopServices.openUrl(QUrl("https://t.me/%s?start=%s" % (bot, lic.machine_id().replace("-", ""))))

    def go(self):
        if not self.code.toPlainText().strip():
            self.paste()
        ok, m = self.lc.activate(self.code.toPlainText())
        if ok:
            self.accept()
        else:
            from .. import protect
            protect.record_incident("محاولة تفعيل بكود غير صالح: %s" % m[:120])
            msg(self, "التفعيل", m, True)


class BackupPwDialog(QDialog):
    """أول تسجيل دخول: اختيار كلمة سر النسخ الاحتياطي (تُستعمل لكل نسخة)."""
    def __init__(self):
        super().__init__()
        self.setWindowTitle(T("كلمة سر النسخ الاحتياطي")); fit_window(self, 460, 240, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("اختر <b>كلمة سر للنسخ الاحتياطي</b>. كل نسخة احتياطية تُشفَّر بها، وتُطلب عند الاسترجاع. احفظها في مكان آمن."))
        f = rtl_form(QFormLayout()); self.a, self.b = QLineEdit(), QLineEdit()
        for w in (self.a, self.b):
            w.setEchoMode(QLineEdit.Password)
        f.addRow("كلمة المرور", self.a); f.addRow("تأكيد", self.b); v.addLayout(f)
        bb = ar(QDialogButtonBox(QDialogButtonBox.Ok)); bb.accepted.connect(self.go); v.addWidget(bb)

    def go(self):
        if len(self.a.text()) < backup.MIN_PW or self.a.text() != self.b.text():     # 100.30.1 (R3): 8 أحرف للجديدة
            return msg(self, "خطأ", T("كلمتا السر غير متطابقتين أو أقل من %d أحرف") % backup.MIN_PW, True)
        self.accept()

    def reject(self):                       # لا يمكن تجاوزها
        pass


class LoginDialog(QDialog):
    MAX_FAILS = 5

    def __init__(self, repo_db, first, lock_user=None):
        super().__init__()
        self.db, self.first, self.user, self.fails = repo_db, first, None, 0
        self.setWindowTitle(T("إنشاء حساب المدير") if first else (T("البرنامج مقفل - أدخل كلمة المرور") if lock_user else T("تسجيل الدخول")))
        # 100.14.0: واجهة دخول جديدة — بطاقة مقسومة بلوحة ملكية (الشعار، ساعة حيّة، تحية حسب الوقت، اسم الشركة)
        from . import loginfx
        try:
            r_ = repo_db.one("SELECT v FROM meta WHERE k=?", ("cfg_company_name",)); company = (r_["v"] if r_ else "") or ""
        except Exception:
            company = ""
        self.setStyleSheet(loginfx.QSS)
        # 100.29.0 — شكل C المعتمد: دائرة فقط؛ الدخول العادي بلا عنوان (الشعار والحقول فقط)، والعنوان يظهر للقفل وإنشاء المدير
        v = loginfx.login_shell(self, T("إنشاء حساب المدير") if first else (T("البرنامج مقفل") if lock_user else ""),
                                T("أنشئ حساب المدير الأول لإدارة البرنامج") if first else (T("أدخل كلمة المرور للمتابعة") if lock_user else ""),
                                _oz_pixmap(), company, VERSION_TAG)
        self.fn, self.u, self.p, self.p2 = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        for w in (self.p, self.p2):
            w.setEchoMode(QLineEdit.Password)
        if first:
            auth_field(v, "الاسم الكامل", self.fn, "customers")
        auth_field(v, "اسم المستخدم", self.u, "emp"); auth_field(v, "كلمة المرور", self.p, "lock")
        if lock_user:
            self.u.setText(lock_user); self.u.setReadOnly(True)
        if first:
            auth_field(v, "تأكيد كلمة المرور", self.p2, "lock")
        for w in (self.p, self.p2):
            loginfx.eye_button(w)
        self.caps = QLabel(T("⇪ زر الأحرف الكبيرة (Caps Lock) مفعّل")); self.caps.setObjectName("capswarn"); self.caps.hide(); v.addWidget(self.caps)
        self._capst = QTimer(self); self._capst.timeout.connect(lambda: self.caps.setVisible(loginfx.caps_on())); self._capst.start(400)
        self.remember = QCheckBox(T("تذكّر اسم المستخدم وكلمة المرور على هذا الجهاز"))
        if vault.supported() and not first:
            # 100.30.1 (R2): غير مفعّلة افتراضياً — أي شخص يجلس على حساب ويندوز مفتوح كان يدخل البرنامج بلا كلمة سر.
            # من فعّلها سابقاً (بيانات محفوظة على هذا الجهاز) تبقى مفعّلة له كما هي.
            su, sp = vault.recall("login_user"), vault.recall("login_pass")
            self.remember.setChecked(bool(su))
            v.addWidget(self.remember)
            self.remember.setToolTip(T("أي شخص يدخل حساب ويندوز الحالي سيدخل بهذا الحساب تلقائياً."))   # 100.29.0: تلميح بدل سطر داخل الدائرة
            if su and (not lock_user or lock_user == su):
                if not lock_user:
                    self.u.setText(su)
                if sp and not lock_user:   # شاشة القفل لا تعبّئ كلمة السر أبداً
                    self.p.setText(sp)
        v.addSpacing(8)
        ok = QPushButton(T("إنشاء الحساب") if first else T("دخول") + ("  ←" if i18n.get_lang() != "en" else "  →")); ok.setObjectName("loginbtn"); ok.setCursor(Qt.PointingHandCursor); ok.setDefault(True)
        ok.clicked.connect(self.go); v.addWidget(ok)
        self.close_dot.setToolTip(T("إغلاق البرنامج"))               # 100.29.0: زر ✕ أعلى الدائرة بدل زر «خروج»
        if not first:                                    # 100.16.2: استرجاع كلمة السر بكود من المدير (أو كود المالك لمدير النظام)
            fg = QPushButton(T("نسيت كلمة المرور؟")); fg.setObjectName("logincancel"); fg.setCursor(Qt.PointingHandCursor); fg.clicked.connect(self.forgot)
            v.addWidget(fg, 0, Qt.AlignHCenter)
        v.addStretch(1)
        self.brand.setToolTip(T("اتصال آمن · كلمات المرور مشفّرة · يُقفل الحساب بعد 5 محاولات خاطئة"))
        (self.u if not self.u.text() else self.p).setFocus()

    def forgot(self):
        from . import pwreset_ui
        d = pwreset_ui.ForgotDialog(self, self.db, self.u.text().strip())
        if d.exec() == QDialog.Accepted and d.done_user:
            if not self.u.isReadOnly():
                self.u.setText(d.done_user)
            self.p.clear(); self.p.setFocus()
            try:
                vault.forget("login_pass") if hasattr(vault, "forget") else None      # كلمة السر المحفوظة صارت قديمة
            except Exception:
                pass

    def go(self):
        from datetime import datetime
        u, p = self.u.text().strip().lower(), self.p.text()
        if self.first:
            if p != self.p2.text():
                return msg(self, "خطأ", "كلمتا السر غير متطابقتين", True)
            bad = security.strong_enough(p, u)
            if bad or not u:
                return msg(self, "خطأ", bad or "اسم المستخدم مطلوب", True)
            self.db.insert("users", {"username": u, "full_name": self.fn.text().strip(), "pass_hash": security.hash_pw(p), "role": "admin", "perms": "*",
                                     "created": datetime.now().strftime("%Y-%m-%d %H:%M")})
        r = self.db.one("SELECT * FROM users WHERE username=? AND active=1", (u,))
        r = dict(r) if r else r
        mins = perms.lock_minutes(r.get("locked_until")) if r else 0
        if mins:
            return msg(self, "الحساب مقفل", "الحساب مقفل مؤقتاً بسبب محاولات دخول خاطئة. حاول بعد %d دقيقة." % mins, True)
        if not security.check_user_pw(r, p):                  # 100.29.2: نفس الزمن لاسم موجود أو غير موجود
            self.fails += 1
            if r:                                              # قفل الحساب يبقى بعد إغلاق النافذة: 5 محاولات خاطئة = 15 دقيقة
                from datetime import timedelta
                fc = int(r.get("fail_count") or 0) + 1
                lock = (datetime.now() + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M") if fc >= self.MAX_FAILS else ""
                if lock:
                    from .. import protect
                    protect.record_incident("قفل حساب «%s» بعد %d محاولات دخول خاطئة" % (u, fc))
                try:
                    self.db.x("UPDATE users SET fail_count=?, locked_until=? WHERE id=?", (0 if lock else fc, lock, r["id"]))
                except Exception:
                    pass
            try:
                auditchain.write(self.db, u, "محاولة دخول فاشلة")
            except Exception:
                pass
            if self.fails >= self.MAX_FAILS:
                msg(self, "تم القفل", "محاولات كثيرة خاطئة. أُغلق البرنامج.", True); return self.reject()
            return msg(self, "خطأ", "بيانات الدخول غير صحيحة (المحاولة %d من %d)" % (self.fails, self.MAX_FAILS), True)
        if not perms.hours_ok(r.get("login_hours")):
            try:
                auditchain.write(self.db, u, "محاولة دخول خارج ساعات المسموح")
            except Exception:
                pass
            return msg(self, "خارج ساعات الدخول", "حسابك مسموح له بالدخول فقط بين %s." % str(r.get("login_hours")).replace("-", " و "), True)
        self._new_pass = None
        if not self._forced_change(r, u):              # 100.32.0: «يغيّر كلمة السر أول ما يدخل»
            return
        p = self._new_pass or p                         # 100.32.1: «تذكرني» يحفظ كلمة السر الجديدة مش القديمة
        self.user = r
        try:
            self.db.x("UPDATE users SET fail_count=0, locked_until='' WHERE id=?", (r["id"],))
        except Exception:
            pass
        try:
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            self.db.x("UPDATE users SET last_login=? WHERE id=?", (now, r["id"])); auditchain.write(self.db, u, "تسجيل دخول", now + ":00")
        except Exception:
            pass
        if vault.supported() and not self.first:
            if self.remember.isChecked():
                vault.remember("login_user", u); vault.remember("login_pass", p)
            else:
                vault.forget("login_user"); vault.forget("login_pass")
        self.accept()


def _force_key(u):
    return "cfg_pwforce_" + str(u or "").strip().lower()


def _forced_change(self, r, u):
    """إذا المدير فعّل «يغيّر كلمة السر أول ما يدخل»: نافذة كلمة سر جديدة قبل الدخول. يرجع True للمتابعة."""
    try:
        row = self.db.one("SELECT v FROM meta WHERE k=?", (_force_key(u),))
    except Exception:
        row = None
    if not row or str(row["v"]) != "1":
        return True
    from PySide6.QtWidgets import QLineEdit as _LE
    from zkapp import security
    d = QDialog(self); d.setWindowTitle(T("كلمة سر جديدة")); d.setMinimumWidth(420); v = QVBoxLayout(d)
    t = QLabel(T("طلب المدير اختيار كلمة مرور جديدة قبل الدخول.")); t.setWordWrap(True); t.setStyleSheet("font-weight:900;font-size:14px"); v.addWidget(t)
    p1, p2 = _LE(), _LE()
    for w_, ph in ((p1, "كلمة المرور الجديدة"), (p2, "تأكيد كلمة المرور")):
        w_.setEchoMode(_LE.Password); w_.setPlaceholderText(T(ph)); v.addWidget(w_)
    err = QLabel(""); err.setStyleSheet("color:#DC2626;font-weight:800"); err.setWordWrap(True); v.addWidget(err)
    ok = QPushButton(T("حفظ والدخول")); ok.setObjectName("primary"); v.addWidget(ok)

    def go():
        a, b = p1.text(), p2.text()
        bad = security.strong_enough(a, u) if a else T("اكتب كلمة المرور")
        if not bad and a != b:
            bad = T("كلمة المرور والتأكيد غير متطابقين")
        if bad:
            return err.setText(T(bad))
        self.db.x("UPDATE users SET pass_hash=? WHERE id=?", (security.hash_pw(a), r["id"]))
        self.db.x("UPDATE meta SET v='' WHERE k=?", (_force_key(u),)); self._new_pass = a; d.accept()
    ok.clicked.connect(go)
    return d.exec() == QDialog.Accepted


LoginDialog._forced_change = _forced_change


class ExitDialog(QDialog):
    """100.28.0 — تأكيد إغلاق البرنامج (التصميم المعتمد): أيقونة إيقاف، وماذا يبقى شغّالاً بعد الإغلاق، وثلاثة خيارات."""

    def __init__(self, win):
        super().__init__(win); self.choice = "cancel"
        self.setObjectName("exitdlg"); self.setWindowTitle(T("إغلاق البرنامج")); self.setFixedWidth(500)
        self.setStyleSheet("QDialog#exitdlg{background:#FFFFFF} QLabel{background:transparent;color:#14213D}"
                           "QLabel#exitic{background:#FEF2F2;border-radius:34px;color:#DC2626;font-size:30px;font-weight:900}"
                           "QLabel#exittitle{font-size:21px;font-weight:900} QLabel#exitsub{color:#6B7593;font-size:13px}"
                           "QLabel#exitinfo{border-radius:14px;padding:10px 12px;font-size:12px;line-height:150%}"
                           "QPushButton{border-radius:12px;min-height:40px;font-size:13px;font-weight:800;padding:0 14px}"
                           "QPushButton#exitclose{background:#DC2626;color:#FFFFFF;border:none} QPushButton#exitclose:hover{background:#B91C1C}"
                           "QPushButton#exitlogout{background:#FFF7ED;color:#C2410C;border:1px solid #FED7AA}"
                           "QPushButton#exitcancel{background:#F4F5F9;color:#3B4766;border:1px solid #E6E9F2}")
        v = QVBoxLayout(self); v.setContentsMargins(26, 24, 26, 20); v.setSpacing(10)
        ic = QLabel("⏻"); ic.setObjectName("exitic"); ic.setFixedSize(68, 68); ic.setAlignment(Qt.AlignCenter); v.addWidget(ic, 0, Qt.AlignHCenter)
        t = QLabel(T("إغلاق البرنامج؟")); t.setObjectName("exittitle"); t.setAlignment(Qt.AlignCenter); v.addWidget(t)
        s = QLabel(T("سيتم إغلاق AUREX HR PRO على هذا الجهاز")); s.setObjectName("exitsub"); s.setAlignment(Qt.AlignCenter); v.addWidget(s)
        ok, text = self._what_continues(win)
        info = QLabel(text); info.setObjectName("exitinfo"); info.setWordWrap(True)
        info.setStyleSheet("background:%s;border:1px solid %s;color:%s" % (("#F0FDF4", "#BBF7D0", "#166534") if ok else ("#FFFBEB", "#FDE68A", "#92400E")))
        v.addWidget(info)
        h = QHBoxLayout(); h.setSpacing(8)
        for name, label, val in (("exitclose", "⏻  " + T("إغلاق"), "close"), ("exitlogout", T("تسجيل خروج فقط"), "logout"), ("exitcancel", T("إلغاء"), "cancel")):
            b = QPushButton(label); b.setObjectName(name); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _=False, c=val: self._pick(c)); h.addWidget(b, 1)
            if val == "cancel":
                b.setDefault(True)
        v.addLayout(h)

    @staticmethod
    def _what_continues(win):
        """نص صادق حسب وضع الجهاز: ما الذي يبقى يعمل بعد إغلاق الواجهة."""
        if getattr(win, "automation_off", False):
            return True, T("خدمة AUREX تعمل في الخلفية على هذا الجهاز، والسحب التلقائي من أجهزة البصمة وتيليجرام مستمرة.")
        if getattr(win, "net_role", "single") == "branch":
            return True, T("هذا جهاز فرعي: الخادم الرئيسي وقاعدة البيانات يبقيان يعملان كالمعتاد.")
        return False, T("بعد الإغلاق يتوقف السحب التلقائي من أجهزة البصمة على هذا الجهاز حتى تفتح البرنامج مرة أخرى (يُحفظ كل شيء).")

    def _pick(self, c):
        self.choice = c; self.accept()

    def ask(self):
        self.exec(); return self.choice


def homeboards_home(boards):
    """أيقونات «الرئيسية» من لوحات المستخدم."""
    from .. import homeboards
    return (homeboards.board(boards, "home") or {}).get("shortcuts", [])


def _oz_pixmap(which="LOGO_PNG_B64"):
    import base64
    from PySide6.QtGui import QPixmap
    from . import oz_brand
    pm = QPixmap(); pm.loadFromData(base64.b64decode(getattr(oz_brand, which))); return pm


def brand_label(width=150):
    """شعار AUREX HR PRO (PNG شفاف) بحجم الواجهة."""
    pm = _oz_pixmap()
    l = QLabel(); l.setPixmap(pm.scaledToWidth(int(width * 1.5), Qt.SmoothTransformation)); l.setAlignment(Qt.AlignCenter)
    l.setStyleSheet("background:transparent;padding:4px"); return l


class LicensePage(pages.Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الترخيص", "معلومات ترخيص هذا الجهاز")
        i = lc.info or {}
        from ..i18n import get_lang
        feats = (", " if get_lang() == "en" else "، ").join(T(dict(lf.FEATURES).get(k, k)) for k in i.get("features", [])) or "—"
        mx = lc.limits()
        f = QFrame(); f.setObjectName("card"); v = QVBoxLayout(f)
        rows = [("رقم الجهاز", "<b>%s</b>" % lic.machine_id()), ("المرخّص له", "<b>%s</b>" % i.get("name", "")),
                ("الانتهاء", i.get("exp") or T("دائم")), ("الميزات", feats),
                ("حد الموظفين / الأجهزة", "%s / %s" % (mx[0] or T("بلا حد"), mx[1] or T("بلا حد"))),
                ("رقم الكود (تسلسلي)", "<b>%s</b>" % i.get("serial", "")),
                ("بصمة مفتاح البرنامج", "<b>%s</b>" % (lf.pub_key_id(lic._pub()) if lic._pub() else "—"))]
        w = QLabel("<table cellpadding='6'>%s</table>" % "".join("<tr><td>%s</td><td>%s</td></tr>" % (T(a), b) for a, b in rows))   # 100.53.0: مترجمة
        w.setTextFormat(Qt.RichText); w.setWordWrap(True); v.addWidget(w); self.v.addWidget(f); self.v.addStretch()


# مفتاح القسم: (العنوان، الأيقونة، لونا الشارة، الصلاحية، الوصف)
SECTIONS = {
    "reportdesign": ("تصميم التقارير", "print", "#B8892B", "#0B1F3A", "backup", "قوالب فخمة وتخصيص كامل"),
    "contactus": ("اتصل بنا", "telegram", "#2563EB", "#22c55e", "guide", "الدعم الفني والتواصل"),
    "company": ("بيانات الشركة", "settings", "#2563EB", "#FF7A8C", "backup", "الاسم والشعار والعنوان واتصل بنا"),
    "liveboard": ("لوحة الدوام المباشرة", "shift", "#059669", "#C9973A", "reports", "عدّاد حي لكل موظف وتنبيه تجاوز الساعات"),
    "employees": ("الموظفون", "emp", "#2563EB", "#DBEAFE", "employees", "الملفات والرواتب"),
    "departments": ("الأقسام", "dept", "#2563EB", "#2563EB", "departments", "هيكل الشركة"),
    "shifts": ("الورديات والتناوب", "shift", "#0ea5e9", "#2563EB", "shifts", "ثابت أو تناوب"),
    "leaves": ("الإجازات", "leave", "#14b8a6", "#22c55e", "leaves", "طلبات وأرصدة"),
    "loans": ("السلف والقروض", "wallet", "#f59e0b", "#ef4444", "loans", "أقساط تلقائية"),
    "adjust": ("مكافآت وإضافي", "gift", "#2563EB", "#f97316", "adjust", "إضافي بسعر مستقل"),
    "eos": ("المخالصة ونهاية الخدمة", "wallet", "#2563EB", "#DBEAFE", "employees.salary", "مخالصة وإخلاء طرف"),
    "warnings": ("الإنذارات", "ban", "#2563EB", "#DBEAFE", "employees.edit", "الإنذارات والمخالفات"),
    "custody": ("العُهد", "key", "#2563EB", "#DBEAFE", "employees.edit", "تسليم وإرجاع"),
    "reviews": ("تقييم الأداء", "check", "#2563EB", "#DBEAFE", "employees.edit", "تقييم دوري"),
    "contracts": ("عقد العمل", "emp", "#2563EB", "#DBEAFE", "employees.edit", "عقود جاهزة بالشركة والموظف"),
    "charts": ("الرسوم البيانية", "chart", "#2563EB", "#DBEAFE", "reports", "الحضور والتأخير"),
    "files": ("ملفات الموظفين", "db", "#2563EB", "#DBEAFE", "employees.edit", "المرفقات"),
    "letters": ("الخطابات", "print", "#2563EB", "#DBEAFE", "employees.salary", "تعريف راتب وخبرة"),
    "schedule": ("جدول الدوام", "cal", "#2563EB", "#DBEAFE", "shifts", "أسبوع كامل"),
    "devices": ("أجهزة البصمة", "device", "#06b6d4", "#2563EB", "devices", "سحب وإرسال"),
    "doors": ("الأبواب والتحكم بالدخول", "lock", "#55636F", "#1B3D5C", "devices", "فتح الأبواب عن بُعد وحالتها وسجل الدخول"),
    "cameras": ("الكاميرات", "camera", "#C9973A", "#0B1F3A", "cameras.manage", "كاميرات الأقسام: بث مباشر بلا تسجيل (مدير النظام)"),
    "reports": ("الحضور والتقارير", "chart", "#0ea5e9", "#2563EB", "reports", "تأخير وغياب"),
    "attsearch": ("فهرس الحضور", "finger", "#2563EB", "#2563EB", "reports", "بحث باسم الموظف ومتى حضر وانصرف"),
    "followup": ("متابعة الموظفين", "leave", "#dc2626", "#f59e0b", "reports", "غياب/تأخير متكرر وانتهاء وثائق قريب"),
    "payroll": ("كشف الرواتب", "money", "#10b981", "#22d3ee", "payroll", "قسائم وتصدير"),
    "rules": ("إعدادات الرواتب", "settings", "#55636F", "#2563EB", "payroll.rules", "العملة، الضريبة والضمان، الإضافي، السلف والاعتماد"),
    "attset": ("إعدادات الحضور", "settings", "#0F766E", "#2563EB", "leaves", "رصيد الإجازة السنوية وطريقة احتسابها"),
    "devset": ("إعدادات الأجهزة", "settings", "#0ea5e9", "#22c55e", "automation", "السحب التلقائي، ضبط الساعة، تيليجرام، تطبيق الموظفين"),
    "ledger": ("كشف حساب الموظفين", "list", "#0F766E", "#C9A227", "payroll", "مدين ودائن والرصيد له أو عليه، مع Excel"),
    "raises": ("الزيادات والترقيات", "chart", "#059669", "#C9A227", "employees.salary", "زيادة بنسبة أو مبلغ من تاريخ معيّن"),
    "payclose": ("إقفال رواتب الشهر", "check", "#B8892B", "#0B1F3A", "payroll", "مراجعة ← اعتماد ← دفع ← إقفال"),
    "paycost": ("تكلفة الرواتب", "chart", "#1D4ED8", "#C9A227", "payroll", "كل شهر وكل قسم ونسبة الإضافي"),
    "users": ("المستخدمون", "shield", "#2563EB", "#2563EB", "users", "الصلاحيات"),
    "audit": ("سجل التدقيق", "list", "#0ea5e9", "#2563EB", "audit", "من فعل ماذا"),
    "changes": ("سجل التعديلات", "edit", "#B45309", "#0B1F3A", "audit", "من غيّر ماذا ومتى ومن أي جهاز: قبل وبعد"),
    "license": ("الترخيص", "key", "#f59e0b", "#2563EB", "license", "معلومات الجهاز"),
    "bcast": ("التعاميم والإشعارات", "telegram", "#7C5CFF", "#19D3C5", "automation", "رسائل للموظفين وطلبات التصحيح والتبديل"),
    "appctl": ("تحكم تطبيق الموظفين", "phone", "#7B6CB8", "#B3A6D6", "automation", "الصلاحيات، الاستراحة، الإذن، العدّاد والتذكيرات"),
    "auto": ("السحب التلقائي وتيليجرام", "telegram", "#0ea5e9", "#22c55e", "automation", "السحب، ضبط الساعة، التقارير والتنبيهات"),
    "dbsettings": ("إعدادات قاعدة البيانات", "db", "#7C3AED", "#2563EB", "dbsettings", "الفتح، كلمة المرور، النسخ والاسترجاع"),
    "backup": ("النسخ الاحتياطي", "db", "#10b981", "#0ea5e9", "backup", "حفظ واسترجاع مشفّر"),
    "guide": ("دليل الاستخدام", "list", "#2563EB", "#06b6d4", "guide", "شرح كل شيء"),
    "update": ("التحديث", "db", "#22c55e", "#0ea5e9", "backup", "تحديث البرنامج تلقائياً"),
    "help": ("مركز المساعدة", "list", "#f97316", "#2563EB", "guide", "فيديوهات قصيرة لكل خطوة"),
    "status": ("شجرة الترابط", "chart", "#0ea5e9", "#10b981", "license", "حالة اتصال كل شيء ببعضه"),
    "tamper": ("كشف التلاعب", "shield", "#B91C1C", "#7C2D12", "reports", "بصمة عن زميل وتنقّل مستحيل وبصمات غير منطقية"),
    "approvals": ("طلبات الموافقة", "check", "#E11D48", "#F97316", "reports", "تعديلات المستخدمين التي تنتظر قرار المدير، وآخر القرارات"),
    "overtime": ("اعتماد الإضافي", "shift", "#0F766E", "#15803D", "adjust", "طلبات الإضافي واعتماده قبل احتسابه في الراتب"),
    "discipline": ("الانضباط الشهري", "chart", "#1D4ED8", "#7C3AED", "reports", "درجة انضباط من 100 لكل موظف وترتيب وموظف الشهر"),
    "network": ("الشبكة والسيرفر", "db", "#1D4ED8", "#059669", "dbsettings", "جهاز رئيسي وأجهزة فرعية على SQL Server"),
    "settings": ("الإعدادات", "settings", "#0F172A", "#B45309", "backup", "إعدادات البرنامج العامة: الشركة، المظهر، اللغة، الإشعارات، الطباعة"),
    "appearance": ("المظهر والألوان", "settings", "#7C3AED", "#B45309", "backup", "يدوي/تلقائي، 7 تصاميم أو ألوانك"),
    "sqlserver": ("SQL Server", "db", "#0F172A", "#B45309", "dbsettings", "حالة قاعدة البيانات وحجمها: الإدارة بكود المالك"),
    "netdiag": ("فحص الشبكة وقاعدة SQL", "chart", "#1D4ED8", "#0EA5E9", "license", "الاتصال بين الأجهزة، سرعة الشبكة، وفحص وإصلاح SQL Server"),
    "secsrv": ("حماية السيرفر وتشغيله", "shield", "#0F172A", "#059669", "dbsettings", "يعمل دون تسجيل دخول، صيانة SQL تلقائية، وحماية المنافذ"),
    "ports": ("مراقبة البورتات والحماية", "shield", "#B91C1C", "#0F172A", "dbsettings", "كل البورتات المفتوحة وخطورتها وإغلاقها بضغطة"),
    "shield": ("جدار الحماية", "shield", "#0B1530", "#C9A24A", "automation", "الفتح والإغلاق والحظر بعد 3 محاولات والسجل وجدار كل جهاز"),
    "emplink": ("ربط جوال الموظف", "phone", "#1F7A55", "#C9A24A", "automation", "تطبيق الحضور: رمز QR + كود تحقق من 8 أحرف"),
    "mgrlink": ("ربط جوال المدير", "shield", "#0B1530", "#E3C77F", "automation", "تطبيق المدير من خارج النظام، 4 طبقات حماية"),
    "iphone": ("تطبيق الآيفون", "phone", "#0B1530", "#2563EB", "automation", "تطبيق المدير على الآيفون من Safari: دخول بالوجه أو البصمة وإشعارات"),
    "predict": ("التحليلات التنبؤية", "chart", "#B45309", "#0F172A", "reports", "توقّع الإضافي وتكلفته، أوقات التأخير، وخطر الاستقالة"),
    "roster": ("توزيع الورديات تلقائياً", "list", "#7C3AED", "#B45309", "shifts", "توزيع تلقائي للورديات بالعدل مع احترام الإجازات والراحة"),
    "ask": ("اسأل AUREX", "chart", "#0B1530", "#C9A227", "reports", "يجيب عن أسئلة الدوام والموظفين بالعربي"),
    "esign": ("التوقيع الإلكتروني", "list", "#0F766E", "#C9A227", "employees.edit", "عقود وإنذارات يوقّعها الموظف من الجوال"),
    "units": ("الفروع المستقلة", "customers", "#0EA5E9", "#1D4ED8", "users", "مكان عمل ثاني بموظفيه وأجهزته ومستخدميه ورواتبه"),
    "support": ("الدعم الفني", "chart", "#6D28D9", "#C9A227", "license", "راسل مزوّد البرنامج من داخل البرنامج"),
    "health": ("فحص النظام والصيانة", "check", "#047857", "#0EA5E9", "license", "الشبكة والأجهزة والسرعة وإصلاح المشاكل"),
}
def _approvals_page(repo, lc, win):
    from .aprui import ApprovalsPage                                   # 101.1.0
    return ApprovalsPage(repo, lc, win)


def _iphone_page(repo, lc, win):
    from .iphone_page import IPhonePage                                # 100.54.0
    return IPhonePage(repo, lc, win)


# 100.53.0: كل شي بمكانه وبلا تكرار — كل قسم فيه صفحاته وآخرها «إعدادات القسم»، و«الإعدادات» للبرنامج العام بس.
GROUPS = [("الموظفون", ("liveboard", "employees", "departments", "files", "contracts", "letters", "warnings", "custody", "reviews")),
          ("الحضور", ("reports", "shifts", "schedule", "roster", "leaves", "overtime", "approvals", "discipline", "followup", "tamper", "charts", "attset")),
          ("الرواتب", ("payroll", "payclose", "ledger", "raises", "loans", "adjust", "eos", "paycost", "rules")),
          ("الأجهزة", ("devices", "doors", "cameras", "emplink", "bcast", "devset")),
          ("النظام", ("users", "audit", "backup", "network", "shield", "units", "license", "update", "health", "guide")),
          ("الإعدادات", ("settings",))]
# صفحات متقاربة صارت صفحة وحدة بتبويبات فوق (القائمة بتعرض أولها باسم العائلة)
FAMILIES = {"contracts": ("contracts", "esign"), "reports": ("reports", "attsearch"), "charts": ("charts", "predict", "ask"),
            "emplink": ("emplink", "mgrlink", "iphone"), "audit": ("audit", "changes"), "backup": ("backup", "dbsettings", "sqlserver"),
            "network": ("network", "netdiag", "status"), "shield": ("shield", "ports", "secsrv"), "guide": ("guide", "help", "support", "contactus")}
FAMILY_TITLES = {"contracts": "العقود والتوقيع الإلكتروني", "reports": "الحضور والتقارير", "charts": "الرسوم والتحليلات", "emplink": "ربط الجوال",
                 "audit": "السجلات", "backup": "النسخ وقاعدة البيانات", "network": "الشبكة والسيرفر", "shield": "الحماية والبورتات",
                 "guide": "المساعدة والدعم"}
FAMILY_OF = {m: lead for lead, ms in FAMILIES.items() for m in ms}
# صفحات صارت قسماً داخل صفحة إعدادات: فتحها بيفتح مكانها الوحيد
REDIRECT = {"appearance": ("settings", "appearance"), "company": ("settings", "company"), "reportdesign": ("settings", "print"),
            "auto": ("devset", "auto"), "appctl": ("devset", "appctl")}


def _menu_keys(keys):
    """مفاتيح المجموعة مع صفحات عائلاتها والصفحات اللي صارت جوّا إعداداتها (لجدول الصلاحيات)."""
    out = []
    for k in keys:
        out.extend(FAMILIES.get(k, (k,)))
        out.extend(r for r, (host, _s) in REDIRECT.items() if host == k)
    return tuple(dict.fromkeys(out))


# 100.52.0: «الإعدادات» تبويب مباشر يفتح مركز الإعدادات (صفحة واحدة بكل البرنامج) بدل قائمة منسدلة؛
# باقي صفحاتها (المظهر، الشركة، تصميم التقارير…) أقسام وروابط داخل المركز نفسه.
DIRECT_GROUPS = {"الإعدادات": "settings"}


NAV_ICONS = ("users", "clockin", "wallet", "net", "shield", "settings")      # 100.29.0: أيقونة كل مجموعة بالشريط العائم (بنفس ترتيب GROUPS)


def _plain(name):
    """اسم المجموعة بلا الرمز التعبيري بأوله (الأيقونة صارت رسمة ذهبية بجانبه)."""
    import re
    return re.sub(r"^[^\w]+\s*", "", name)


# 100.16.0: صلاحية ظهور لكل قسم. 100.42.0: «الكاميرات» لمدير النظام بس — ما إلها مربع ظهور يتعطى لحدا (can_sec بيفحصها)
ADMIN_ONLY_SECTIONS = ("cameras",)
# 101.1.0: «طلبات الموافقة» لمدير النظام ولمن هو معتمد لمستخدم آخر (approvals.is_approver) — بلا مربع صلاحية خاص فيها
APPROVER_SECTIONS = ("approvals",)
perms.register_sections({k: (v[0], v[4]) for k, v in SECTIONS.items() if k not in ADMIN_ONLY_SECTIONS + APPROVER_SECTIONS})
perms.MENU_GROUPS = [(g, tuple(k for k in _menu_keys(keys) if k in SECTIONS and k not in APPROVER_SECTIONS)) for g, keys in GROUPS]   # 100.32.0: جدول الصلاحيات بترتيب القائمة


class _NavTab(QToolButton):
    """تبويب مجموعة: حدّه الأدنى صغير كي لا تفرض الأسماء الطويلة (الإنجليزية) عرضاً أكبر من الشاشة."""
    def __init__(self):
        super().__init__(); self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def minimumSizeHint(self):
        return QSize(60, super().minimumSizeHint().height())


class FlowLayout(QLayout):
    """تخطيط يصفّ عناصره أفقياً ويلتف تلقائياً لسطر جديد كل ما نفد العرض المتاح — بدل صفّ واحد ثابت يفيض
    عن الشاشة أو صفّين ثابتين بعدد محدّد سلفاً. بهيك شريط الأيقونات يظبط حاله لحاله مع أي مقاس شاشة أو نافذة
    (صغيرة أو كبيرة، لابتوب أو شاشة خارجية)، فما في أيقونة توقطع أو تضيع عند الحافة أبداً. يدعم اتجاه RTL."""
    def __init__(self, parent=None, margin=0, hspacing=10, vspacing=8):
        super().__init__(parent)
        self._items = []; self._h, self._v = hspacing, vspacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations(Qt.Orientation(0))

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _layout(self, rect, test_only):
        m = self.contentsMargins()
        left, right = rect.x() + m.left(), rect.right() - m.right()
        rtl = (self.parentWidget().layoutDirection() == Qt.RightToLeft) if self.parentWidget() else False
        x = right if rtl else left
        y = rect.y() + m.top(); line_h = 0
        for it in self._items:
            sh = it.sizeHint()
            if rtl:
                if x - sh.width() < left and line_h > 0:
                    x = right; y += line_h + self._v; line_h = 0
                if not test_only:
                    it.setGeometry(QRect(QPoint(x - sh.width(), y), sh))
                x -= sh.width() + self._h
            else:
                if x + sh.width() > right and line_h > 0:
                    x = left; y += line_h + self._v; line_h = 0
                if not test_only:
                    it.setGeometry(QRect(QPoint(x, y), sh))
                x += sh.width() + self._h
            line_h = max(line_h, sh.height())
        return y + line_h - rect.y() + m.bottom()


class _CenterClock(_QObject):
    """100.50.1: يحط كبسولة الساعة بنص الشريط العلوي بالضبط؛ لو المكان بالنص مش فاضي بتنزاح لأقرب مكان فاضي."""
    def __init__(self, bar, clock, slot, lay):
        super().__init__(bar); self.bar, self.clock, self.slot, self.lay = bar, clock, slot, lay
        self._pending = False; bar.installEventFilter(self); QTimer.singleShot(0, self.place)

    def eventFilter(self, obj, e):
        if e.type() in (QEvent.Resize, QEvent.Show) and not self._pending:
            self._pending = True; QTimer.singleShot(0, self.place)
        return False

    def place(self):
        self._pending = False
        try:
            c, b, slot = self.clock, self.bar, self.slot
            sz = c.sizeHint()
            if c.size() != sz:
                c.resize(sz)
            if slot.size() != sz:
                slot.setFixedSize(sz)
            sg = slot.geometry(); top = slot.mapTo(b, slot.rect().topLeft())
            lo, hi = 0, b.width()
            for k in range(self.lay.count()):
                it = self.lay.itemAt(k); w = it.widget()
                if w is slot or (w is None and it.layout() is None):
                    continue
                g = it.geometry()
                if g.width() <= 0:
                    continue
                gx = (w.mapTo(b, w.rect().topLeft()).x() if w is not None else g.x() + (top.x() - sg.x()))
                if gx + g.width() <= top.x():
                    lo = max(lo, gx + g.width() + 10)
                elif gx >= top.x() + sg.width():
                    hi = min(hi, gx - 10)
            x = (b.width() - sz.width()) // 2
            x = max(lo, min(x, hi - sz.width())) if hi - lo >= sz.width() else top.x()
            pos = QPoint(int(x), int(top.y() + (sg.height() - sz.height()) / 2))
            if c.pos() != pos:
                c.move(pos)
            if not c.isVisible():
                c.raise_(); c.show()
        except RuntimeError:
            pass


class MainWindow(QMainWindow):
    """شاشة رئيسية بأيقونات زجاجية فوق خلفية متحركة؛ كل قسم يفتح بخلفيته اللونية."""
    data_changed_sig = Signal()
    ui_call = Signal(object)                           # 100.37.1: تنفيذ دالة على خيط الواجهة من أي خيط خلفي

    def __init__(self, repo, lc, user):
        super().__init__()
        self.data_changed_sig.connect(self.data_changed)
        self.ui_call.connect(self._run_ui_call)
        self.repo, self.lc, self.user = repo, lc, user
        self.user_name = (user or {}).get("full_name") or (user or {}).get("username", "")
        pages.set_active_repo(repo)  # يسمح لتصدير PDF (تقارير/قسائم رواتب) بقراءة شعار/اسم الشركة من "بيانات الشركة"
        self.granted = perms.parse(user); self.max_amount = self._limit(user) if hasattr(user, "get") else 0.0; repo.scope = perms.scope(user)
        try:
            from .. import replayout
            replayout.set_user(user if hasattr(user, "get") else None)      # 100.41.0: مين بيشوف كل تقرير
        except Exception:
            pass
        repo.fields = fieldperms.levels(user) if hasattr(user, "get") else None      # 100.41.0: درجات الحقول الحسّاسة لهالجلسة
        repo.actor = (user or {}).get("username", "") if hasattr(user, "get") else ""   # 100.37.3: لسجل التعديلات
        self.setWindowTitle("AUREX HR PRO %s · %s - %s" % (_vdisp(VERSION), BRAND, user.get("full_name") or user["username"]))
        QApplication.instance().setLayoutDirection(Qt.LeftToRight if i18n.get_lang() == "en" else Qt.RightToLeft)
        # cap_max=False: المقاس الأولي فقط بيتحسب حسب الشاشة، وبعدها التحكم الكامل بالتكبير/التصغير يدوي
        # بالكامل (زر التكبير + سحب الحواف) بلا أي سقف لاحق يفرضه البرنامج — قبل هيك كان setMaximumSize يقفل
        # التكبير عند مقاس خاطئ (خصوصاً بجلسات AnyDesk اللي بترجع مقاس شاشة أصغر من الحقيقي)، فيصير البرنامج
        # "ثابت" ما بيتكبر ولا بياخد مساحة الشاشة الحقيقية مهما حاول المستخدم.
        # تصميم جديد (حسب طلب المستخدم المباشر): واجهة أصغر بكثير افتراضياً — الشاشة الرئيسية فاضية تقريباً،
        # وكل القوائم والإحصائيات (اللي كانت تاخد مساحة ضخمة دائماً) صارت "درج جانبي" مخفي افتراضياً، ما يظهر
        # إلا بالضغط على زر ☰ الجانبي. هذا يحل المشكلتين الأساسيتين اللي اشتكى منهم المستخدم بالفحص المباشر:
        # (أ) حجم الواجهة أكبر من اللازم دائماً، (ب) الأيقونات تطلع برا حدود الشريط وتختفي تحت الشاشة.
        fit_window(self, 1180, 720, cap_max=False)
        from .bg import BannerFX
        BannerFX.ENABLED = repo.setting("bg_anim", "1") != "0"           # 100.20.0: «وضع الأداء الفائق» يطفئ كل الحركات
        self.bg = AnimatedBackground(); self.bg.allow = BannerFX.ENABLED; self.setCentralWidget(self.bg)
        root = QVBoxLayout(self.bg); root.setContentsMargins(18, 14, 18, 14); root.setSpacing(10)
        # شريط علوي رفيع: زر القائمة الجانبية + الرئيسية + العنوان + الساعة والمستخدم فقط — بلا أي شبكة
        # أيقونات ضخمة هنا بعد اليوم (انتقلت بالكامل للدرج الجانبي self.drawer تحت).
        self.bar = QFrame(); self.bar.setObjectName("navheader"); bv = QVBoxLayout(self.bar); bv.setContentsMargins(12, 6, 12, 6); bv.setSpacing(2)
        bl = QHBoxLayout(); bl.setContentsMargins(0, 0, 0, 0)
        self.menu_btn = QPushButton("☰"); self.menu_btn.setObjectName("menubtn"); self.menu_btn.setFixedSize(42, 42)
        self.menu_btn.setToolTip(T("إظهار/إخفاء شريط الأقسام العلوي")); self.menu_btn.clicked.connect(self._toggle_drawer)
        bl.addWidget(self.menu_btn)
        from . import design2
        self.back = QPushButton(T("  الرئيسية")); self.back.setObjectName("back"); self.back.setIcon(design2.nav_icon("home")); self.back.setIconSize(QSize(30, 30))
        self.back.setFixedHeight(42); self.back.setMinimumWidth(42); self.back.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed); self.back.clicked.connect(lambda: self.open("home"))
        # 100.11.1 — مطابق للتصميم المتفق عليه: الشريط العلوي بطاقة واحدة بسطرين: (1) الشعار والعنوان والبحث
        # والساعة والمستخدم، (2) «الرئيسية» ثم أسماء المجموعات، وكل اسم يُنزل قائمة أيقونات (NavPopup).
        self.crumb = QLabel(""); self.crumb.setObjectName("title"); bl.addWidget(brand_label(36))
        # 100.28.0 — التصميم المعتمد رقم 1 (شكل D): تحية حسب الوقت باسم المستخدم + اسم القسم المفتوح تحتها
        from . import loginfx
        gbox = QVBoxLayout(); gbox.setSpacing(0); gbox.setContentsMargins(6, 0, 6, 0)
        first = (user.get("full_name") or user["username"]).split()[0]
        self._greet_full = ("%s, %s" if i18n.get_lang() == "en" else "%s، %s") % (T(loginfx.greeting()).rstrip(" ☀🌙✦"), first)
        self._greet_short = first
        self.greet = QLabel(self._greet_full); self.greet.setObjectName("greet")
        gbox.addWidget(self.greet); gbox.addWidget(self.crumb); self.crumb.setObjectName("greetsub")
        for lb in (self.greet, self.crumb):                       # 100.29.0: النوافذ الضيقة لا تُجبر النافذة على الاتساع
            lb.setMinimumWidth(60); lb.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
            # 5.1: النص اللاتيني (AUREX HR PRO) يبقى تحت بداية التحية العربية بدل أن ينزاح إلى الطرف الآخر
            lb.setAlignment(Qt.AlignAbsolute | (Qt.AlignLeft if i18n.get_lang() == "en" else Qt.AlignRight) | Qt.AlignVCenter)
        bl.addLayout(gbox); bl.addStretch()
        # 100.29.0 — التصميم المعتمد الثاني: الساعة بكبسولة بالوسط، وكل الأزرار أيقونات أكبر وأوضح داخل مجموعة واحدة،
        # والبحث أيقونة تُنزل شريط الكتابة مع النتائج، وبطاقة المستخدم بالزاوية. الأزرار تُبنى هنا وتُرتّب بعد الشريط.
        from . import design2
        self.menu_btn.hide()                                           # شريط الأقسام ظاهر دائماً بالتصميم الجديد
        self.net_role = netsys.role(CONN_FILE)
        self.netb = design2.HdrButton("net", "#64748B", T("الشبكة والسيرفر")); self.netb.setObjectName("netbtn")
        self.netb.clicked.connect(lambda: self.open("network")); self._paint_net(None)
        self.bkb = sys_pages.BackupMenu(self); self.bkb.hide()                       # قائمة النسخ تبقى كما هي، تُفتح من زر الأيقونة
        self.bk_btn = design2.HdrButton("db", "#0F766E", T("نسخ احتياطي واسترجاع")); self.bk_btn.clicked.connect(lambda: self.bkb.popup(self.bk_btn))
        self.back.setToolTip(T("العودة للشاشة الرئيسية"))
        self.clock = design2.ClockCapsule(sys_pages.AR_DAYS, sys_pages.AR_MON, T); self.clock.setToolTip(T("الوقت والتاريخ الآن"))
        self.clock.h12 = repo.setting("clock_12h", "0") == "1"; self.clock.tick()
        langb = design2.HdrButton("globe", "#1B2A5E", T("تغيير اللغة / Switch language"), label="EN" if i18n.get_lang() == "ar" else "AR")
        langb.clicked.connect(self._toggle_lang); self.lang_btn = langb
        bv.addLayout(bl)
        root.addWidget(self.bar)
        self.brandstrip = QFrame(); self.brandstrip.setObjectName("brandstrip"); self.brandstrip.setFixedHeight(6); self.brandstrip.hide()   # لم يعد بالتصميم المتفق عليه
        # شريط التنقّل صار بالأعلى (طلب المستخدم المباشر: بدل الدرج الجانبي، القائمة تطلع بشريط أفقي فوق)
        # بدل درج جانبي عمودي يختفي/يظهر — شريط عريض بعرض الشاشة كامل، ثابت الظهور دائماً، يلتف لأكثر من
        # سطر تلقائياً (FlowLayout) لما ما يعود يكفي عرض الشاشة، تماماً متل تصميم "القائمة بالأعلى" المرجعي.
        # شريط قوائم كلاسيكي (طلب المستخدم المباشر بعد مراجعة البرنامج القديم بالصور): شريط رفيع فوق فيه
        # زر نصّي واحد لكل مجموعة أقسام (زي "الدوام والمغادرة | ملف الرواتب | التقارير" بالبرنامج القديم)،
        # وكل زر يفتح قائمة منسدلة (QMenu) فيها أيقونة + اسم كل قسم بالمجموعة — بدل شبكة أيقونات كبيرة
        # تاخد مساحة رأسية دائماً. هذا يوفّر مساحة الشاشة ومصمَّم ليكون خفيف (لا صور/تحريك إضافي).
        self.navrow = QFrame(); self.navrow.setObjectName("navrow")
        nbox = QVBoxLayout(self.navrow); nbox.setContentsMargins(8, 4, 8, 2); nbox.setSpacing(4)
        tabs = QHBoxLayout(); tabs.setSpacing(6); nbox.addLayout(tabs)
        self.back.setObjectName("homepill"); tabs.addWidget(self.back)
        self.nav_tabs, self.nav_group_of, self.nav_items = [], {}, []
        self.navrow.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        dockrow = QHBoxLayout(); dockrow.setContentsMargins(0, 0, 0, 0); dockrow.addStretch(); dockrow.addWidget(self.navrow); dockrow.addStretch()
        root.addLayout(dockrow)                                         # 100.28.0: شريط الأقسام عائم بالمنتصف تحت الرأس
        self.stack = QStackedWidget(); root.addWidget(self.stack, 1)
        root.addWidget(self._footer())                                 # 100.21.0: شريط سفلي فيه تسجيل الخروج
        self._install_link_hook()
        self.sections, self.index, self.pages = {}, {}, _LazyPages(self._build_page)
        self.stack.addWidget(self._home_page()); self.index["home"] = 0
        factory = {"liveboard": lambda: livepage.LivePage(repo, lc, self), "employees": lambda: emppage.EmployeesPage(repo, lc), "departments": lambda: pages.departments_page(repo, lc), "shifts": lambda: shiftspage.ShiftsPage(repo, lc),
                   "leaves": lambda: hr.LeavesPage(repo, lc), "loans": lambda: hr.LoansPage(repo, lc), "adjust": lambda: hr.AdjustPage(repo, lc), "devices": lambda: pages.DevicesPage(repo, lc),
                   "doors": lambda: __import__("zkdesk.gui.doors_page", fromlist=["x"]).DoorsPage(repo, lc), "cameras": lambda: campage.CamerasPage(repo, lc, self), "reports": lambda: pages.ReportsPage(repo, lc), "attsearch": lambda: attsearch.AttendanceSearchPage(repo, lc),
                   "followup": lambda: hr.FollowUpPage(repo, lc), "payroll": lambda: pages.PayrollPage(repo, lc),
                   "ledger": lambda: paypages.LedgerPage(repo, lc), "raises": lambda: paypages.RaisesPage(repo, lc),
                   "payclose": lambda: paypages.CloseMonthPage(repo, lc), "paycost": lambda: paypages.PayCostPage(repo, lc),
                   "rules": lambda: modset.ModuleSettingsPage(repo, lc, self, "payroll"), "users": lambda: hr.UsersPage(repo, lc),
                   "attset": lambda: modset.ModuleSettingsPage(repo, lc, self, "attendance"),
                   "devset": lambda: modset.ModuleSettingsPage(repo, lc, self, "devices"),
                   "audit": lambda: hr.AuditPage(repo, lc), "changes": lambda: changespage.ChangesPage(repo, lc), "license": lambda: LicensePage(repo, lc), "backup": lambda: sys_pages.BackupPage(repo, lc, self), "dbsettings": lambda: sys_pages.DbSettingsPage(repo, lc, self),
                   "guide": lambda: sys_pages.GuidePage(repo, lc), "auto": lambda: sys_pages.AutoPage(repo, lc), "appctl": lambda: appctl_page.AppControlPage(repo, lc, self), "bcast": lambda: bcast.BroadcastPage(repo, lc, self),
                   "update": lambda: sys_pages.UpdatePage(repo, lc, self, VERSION), "help": lambda: sys_pages.HelpPage(repo, lc),
                   "eos": lambda: xp.EndOfServicePage(repo, lc), "files": lambda: xp.FilesPage(repo, lc), "letters": lambda: xp.LettersPage(repo, lc), "schedule": lambda: xp.SchedulePage(repo, lc), "charts": lambda: xp.ChartsPage(repo, lc),
                   "warnings": lambda: xp.RecordsPage(repo, lc, "warnings"), "custody": lambda: xp.RecordsPage(repo, lc, "custody"), "reviews": lambda: xp.RecordsPage(repo, lc, "reviews"), "contracts": lambda: hrplus.ContractsPage(repo, lc),
                   "status": lambda: sys_pages.ConnectionStatusPage(repo, lc, self, VERSION), "company": lambda: sys_pages.CompanyInfoPage(repo, lc), "reportdesign": lambda: settingsplus.ReportDesignPage(repo, lc),
                   "contactus": lambda: settingsplus.ContactUsPage(repo, lc), "network": lambda: netpage.NetworkPage(repo, lc, self, VERSION),
                   "sqlserver": lambda: syscenter.SqlServerPage(repo, lc, self), "health": lambda: syscenter.HealthPage(repo, lc, self),
                   "netdiag": lambda: netdiag_page.NetDiagPage(repo, lc, self, CONN_FILE), "units": lambda: units_page.UnitsPage(repo, lc, self),
                   "secsrv": lambda: secsrv_page.SecSrvPage(repo, lc, self, CONN_FILE),
                   "ports": lambda: guard_pages.PortsPage(repo, lc, self, CONN_FILE),
                   "shield": lambda: shield_pages.ShieldPage(repo, lc, self), "emplink": lambda: shield_pages.EmpLinkPage(repo, lc, self), "mgrlink": lambda: shield_pages.MgrLinkPage(repo, lc, self),
                   "iphone": lambda: _iphone_page(repo, lc, self),
                   "settings": lambda: syscenter.SettingsHubPage(repo, lc, self), "appearance": lambda: syscenter.AppearancePage(repo, lc, self),
                   "predict": lambda: smart_pages.PredictPage(repo, lc), "roster": lambda: smart_pages.RosterPage(repo, lc), "esign": lambda: smart_pages.ESignPage(repo, lc), "support": lambda: cloud_ui.SupportPage(repo, lc),
                   "ask": lambda: smart_pages.AskPage(repo, lc, perms.can(self.granted, "payroll")),
                   "tamper": lambda: tamperpage.TamperPage(repo, lc),
                   "overtime": lambda: otpages.OvertimePage(repo, lc), "approvals": lambda: _approvals_page(repo, lc, self), "discipline": lambda: otpages.DisciplinePage(repo, lc)}
        # نبني الأقسام حسب GROUPS (لا SECTIONS.items() الخام): كل مجموعة = زر نصّي بالشريط + قائمة منسدلة
        # تحته فيها أيقونة وعنوان كل قسم — بالضبط متل شريط القوائم بالبرنامج القديم المرجعي.
        self.nav_menu_btns = []; self.factory = factory
        for gname, keys in GROUPS:
            visible = []
            for key in keys:
                title, ic, c1, c2, perm, sub = SECTIONS[key]
                # 100.10.2: الصفحة تُبنى عند أول فتح لها فقط (كانت تُبنى كل الـ 40 عند الدخول) — مكانها محجوز بعنصر فارغ.
                self.pages.register(key, factory[key]); self.index[key] = self.stack.addWidget(QWidget())
                if self.can_sec(key):
                    visible.append((key, FAMILY_TITLES.get(key, title), ic, c1, c2))
            if not visible:
                continue
            gi = len(self.nav_tabs)
            direct = DIRECT_GROUPS.get(gname) if any(k == DIRECT_GROUPS.get(gname) for k, *_x in visible) else None
            tab = _NavTab(); tab.setObjectName("navtab"); tab.setText(_plain(Ts(gname)).replace("&", "&&") + ("" if direct else "  ▾")); tab.setCheckable(True); tab.setCursor(Qt.PointingHandCursor)
            tab.setProperty("direct_key", direct or "")
            tab.setIcon(design2.nav_icon(NAV_ICONS[min(len(NAV_ICONS) - 1, len(self.nav_tabs))])); tab.setIconSize(QSize(30, 30)); tab.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)   # 100.28.0: «&&» حتى لا يظهر «&» خطاً سفلياً (اختصار) بالإنجليزي
            tab.clicked.connect(lambda _=False, i=gi: self._drop_group(i)); tabs.addWidget(tab)
            holder = QWidget(); nv = FlowLayout(holder, hspacing=4, vspacing=4); nbox.addWidget(holder); holder.hide()   # صف الأيقونات القديم: مخفي دائماً
            self.nav_tabs.append((tab, holder)); self.nav_items.append((Ts(gname), visible))
            for key, title, ic, c1, c2 in visible:
                self.nav_group_of[key] = gi
                btn = QToolButton(); btn.setObjectName("navmenubtn"); btn.setText(T(title))
                btn.setIcon(theme.lux(ic, 36)); btn.setIconSize(QSize(36, 36))
                btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); btn.setFixedSize(104, 66); btn.setToolTip(T(title)); btn.setCursor(Qt.PointingHandCursor)
                btn.clicked.connect(lambda _=False, k=key: self.open(k)); btn.setProperty("sec_key", key)
                nv.addWidget(btn); self.nav_menu_btns.append(btn)
        for key in SECTIONS:                                          # 100.53.0: صفحات العائلات والصفحات المدمجة: مسجّلة بلا زر بالقائمة
            if key not in self.index and key in factory:
                self.pages.register(key, factory[key]); self.index[key] = self.stack.addWidget(QWidget())
        for key in SECTIONS:
            lead = FAMILY_OF.get(key) or REDIRECT.get(key, (None,))[0]
            if key not in self.nav_group_of and lead in self.nav_group_of:
                self.nav_group_of[key] = self.nav_group_of[lead]
        self._show_group(-1)
        from PySide6.QtGui import QKeySequence as _KS, QShortcut as _SC
        for i in range(min(9, len(self.nav_tabs))):                  # 100.35.0: Alt+رقم بيفتح قائمة المجموعة
            _SC(_KS("Alt+%d" % (i + 1)), self, activated=lambda i=i: self._drop_group(i))
        # بحث عام بالشريط العلوي (طلب المستخدم المباشر): اكتب اسم/رقم موظف من أي صفحة وبالـ Enter
        # يوديك مباشرة لصفحة الموظفين مع تصفية النتيجة فوراً — بلا حاجة تدخل الصفحة وتكتب ثانية.
        # البحث العام (100.29.0): أيقونة 🔍 تُنزل شريط الكتابة مع نتائج فورية (موظفون وشاشات)؛ Enter بلا اختيار =
        # نفس البحث العام القديم (يفتح الموظفين مع التصفية، أو الأقسام لو طابق اسم قسم).
        self.search_pop = design2.SearchPopup(self, T); self.gsearch = self.search_pop.edit
        self.search_pop.submit.connect(self._global_search)
        self.search_pop.open_section.connect(lambda k: self.open(k) if self.can_sec(k) else None)
        self.search_pop.open_employee.connect(self._search_open_emp)
        self.gsearch_btn = design2.HdrButton("search", "#0B1430", T("بحث") + "  (Ctrl+K)", solid=("#0B1430", "#1B2A5E"))
        self.gsearch_btn.clicked.connect(self._open_search)
        self.dark_on = theme.DARK
        self.theme_btn = design2.HdrButton("sun" if self.dark_on else "moon", "#D97706" if self.dark_on else "#7C3AED", T("تبديل الوضع الليلي/النهاري"))
        self.theme_btn.clicked.connect(self._toggle_theme)
        # 100.12.0: زر فحص النظام (يتلوّن ويعرض عدد التنبيهات) وزر الإعدادات لكل النظام
        self.health_btn = design2.HdrButton("pulse", "#16A34A"); self.health_btn.setObjectName("healthbtn")
        self.health_btn.clicked.connect(lambda: self.open("health") if "health" in self.pages else None)
        self.gear_btn = design2.HdrButton("settings", "#1B2A5E", T("الإعدادات: كل إعدادات البرنامج بمكان واحد")); self.gear_btn.setObjectName("gearbtn")
        # 100.52.1: أداء الجهاز (الذاكرة، المعالج، سرعة البرنامج، الشبكة) زر صغير بالأعلى بيفتح نافذة خفيفة، مش شريط دايم
        from . import sysbar as _sysbar
        self.perf_btn = design2.HdrButton("speed", "#0F766E", T("أداء الجهاز: الذاكرة والمعالج وسرعة البرنامج والشبكة")); self.perf_btn.setObjectName("perfbtn")
        self.sysbar_pop = _sysbar.SysPopup(self); self.sysbar = self.sysbar_pop.bar
        self.perf_btn.clicked.connect(lambda: self.sysbar_pop.show_under(self.perf_btn))
        from .. import uiprefs as _up
        self.perf_btn.setVisible(_up.sysbar_on(self.repo, self.user))
        self.gear_btn.clicked.connect(self.open_settings)
        # 100.33.0: جرس الإشعارات — بيضوي وعليه العدد لحد ما تشوفها، وصوت، وتذكير «بكرة مين إجازة»
        self.bell_btn = design2.HdrButton("bell", "#B8901F", T("الإشعارات")); self.bell_btn.setObjectName("bellbtn")
        lk, pw, card = self._account_buttons(bl)
        # 100.50.1: الساعة بنص البرنامج بالضبط — مكانها بالسطر محجوز، والكبسولة نفسها بتتحرك لنص الشريط (وبتنزاح لو ما في مكان)
        self.clock_slot = QWidget(); self.clock_slot.setFixedSize(self.clock.sizeHint()); bl.addWidget(self.clock_slot); bl.addStretch()
        self.clock.setParent(self.bar); self._clock_center = _CenterClock(self.bar, self.clock, self.clock_slot, bl)
        grp = QFrame(); grp.setObjectName("hdrgroup"); gl = QHBoxLayout(grp); gl.setContentsMargins(5, 5, 5, 5); gl.setSpacing(5)
        for b in (self.gsearch_btn, self.bell_btn, self.health_btn, self.perf_btn, self.netb, self.bk_btn, self.theme_btn, self.lang_btn, self.gear_btn, lk, pw):
            gl.addWidget(b)
        from . import notify
        self.bell_glow = notify.GlowBell(self.bell_btn)
        self.notify = notify.Center(self, self.repo, self.user.get("username", ""))
        self.notify.changed.connect(self._bell_update); self.bell_btn.clicked.connect(self._bell_click)
        from . import aprui                              # 101.1.0: «بموافقة المدير» — بطاقة الزاوية تحت الجرس وبطاقات صاحب الطلب
        self.apr = aprui.Center(self); repo.apr_win = self
        self.apr.changed.connect(lambda _n: self._bell_update(self.notify.count()))
        self._bell_update(self.notify.count())
        bl.addWidget(grp); bl.addSpacing(4); bl.addWidget(card)
        self.set_health_alerts([])
        self.ui_lag_ms, self._lag_hist, self._lag_t = 0.0, [], None
        self._lag_timer = QTimer(self); self._lag_timer.timeout.connect(self._lag_tick); self._lag_timer.start(500)
        self._look_timer = QTimer(self); self._look_timer.timeout.connect(self._appearance_tick); self._look_timer.start(60000)
        self._health_busy = False
        self._health_timer = QTimer(self); self._health_timer.timeout.connect(self._health_tick); self._health_timer.start(30 * 60000)
        from .. import svcmode                                         # 100.20.0: وضع الخدمة (بدون تسجيل دخول ويندوز)
        self.service_mode = svcmode.is_service()
        self.automation_off = (not self.service_mode) and self.net_role != "branch" and svcmode.service_running()
        self.mobile = None; self.iphone = None
        self.apply_mobile()
        self._auto_busy = False
        self._auto_timer = QTimer(self); self._auto_timer.timeout.connect(self._auto_tick); self._auto_timer.start(60000)
        self._locked, self._closing_restore = False, False
        self.reset_idle(); theme.on_activity(self._touch)      # 100.39.1: عبر مُرشّح الألوان الوحيد (مش مُرشّح ثالث على البرنامج كله)
        self._idle_timer = QTimer(self); self._idle_timer.timeout.connect(self._idle_check); self._idle_timer.start(15000)
        self._bk_timer = QTimer(self); self._bk_timer.timeout.connect(self._sched_backup); self._bk_timer.start(600000)   # فحص كل 10 دقائق للنسخ المجدول
        self._pwr_seen = set()
        self._pwr_timer = QTimer(self); self._pwr_timer.timeout.connect(self._pwreset_tick); self._pwr_timer.start(60000); QTimer.singleShot(4000, self._pwreset_tick)
        self._alerts = self._disc = None
        if self.net_role == "main" and self.repo.db.kind == "mssql" and not self.automation_off:
            from .. import netdisc, netsec, netwatch
            self._alerts = netwatch.Alerts(self.repo)                    # 100.19.0: تنبيهات الشبكة على تيليجرام
            if getattr(self.repo, "master_key", None):                   # 100.19.0: يرد على الأجهزة الفرعية لو تغيّر عنوانه
                self._disc = netdisc.Responder(self.repo.master_key, netsys.read_conf(CONN_FILE).get("database", ""),
                                               sql_port=lambda: netsec.sql_port(CONN_FILE))
                self._disc.start()
        if not self.automation_off and self.net_role != "branch":         # 100.20.0: صيانة تلقائية أثناء العمل كل 30 دقيقة
            self._heal_timer = QTimer(self); self._heal_timer.timeout.connect(self._heal_tick); self._heal_timer.start(30 * 60000)
            self._hour_timer = QTimer(self); self._hour_timer.timeout.connect(self._hour_tick); self._hour_timer.start(60 * 60000)   # 100.21.0
            QTimer.singleShot(3 * 60000, self._hour_tick)
            QTimer.singleShot(5 * 60000, self._heal_tick)
            self._nl_timer = QTimer(self); self._nl_timer.timeout.connect(self._netlink_tick); self._nl_timer.start(5 * 60000)   # 100.25.0
            QTimer.singleShot(90000, self._netlink_tick)
        self._net_timer = QTimer(self); self._net_timer.timeout.connect(self._net_beat); self._net_timer.start(60000); QTimer.singleShot(1500, self._net_beat)
        try:                                            # 100.32.0: تعديلات الأجهزة الثانية تظهر هون خلال ثوانٍ
            from . import livesync
            self._livesync = livesync.LiveSync(self)
        except Exception:
            self._livesync = None
        self._lock = cloud_ui.LockOverlay(self); self._cloud_locked = False         # 100.23.0: التحكم السحابي من المالك
        self._acct_init()                                                           # 100.39.1: الجلسة بتتابع تعديلات حسابها
        self._cloud_timer = QTimer(self); self._cloud_timer.timeout.connect(self._cloud_tick); self._cloud_timer.start(30 * 60000)
        QTimer.singleShot(20000, lambda: self._cloud_tick(force=True))
        try:
            from .. import cloudclient
            if not bgmode.started_in_background():
                cloudclient.mark_opened(lc)
        except Exception:
            pass
        self._hist, self._fwd, self._customizer, self.ui_prefs = [], [], None, None      # 100.39.0: سجل التنقل لزر «رجوع» + لوحة التخصيص
        self.cur = "home"; self.open("home")
        self.apply_cloud_state()
        sp = self.repo.setting("start_page", "home") or "home"          # 100.14.0: الصفحة عند التشغيل
        if sp == "last":
            sp = self.repo.setting("last_page", "home") or "home"
        self._remember_last = (self.repo.setting("start_page", "home") == "last")
        if sp != "home" and sp in self.pages:
            QTimer.singleShot(0, lambda: self.open(sp))

    def _build_page(self, key, make):
        """يبني صفحة عند أول طلب لها ويضعها مكان العنصر المحجوز بنفس الترتيب."""
        title, ic, c1, c2, perm, sub = SECTIONS[key]
        # 100.39.1: منطقة التمرير بتنحط بمكانها بالنافذة أولاً، والصفحة بتدخلها وهي لسا فاضية (pages.Page بتاخدها من
        # _HOST أول ما تنخلق) — قبل كانت الصفحة تنبني لحالها وبعدين تنقل مرتين (للتمرير ثم للمكدّس) وQt يعيد حساب
        # الستايل لكل عنصر فيها مع كل نقلة (~30ms لكل صفحة فوق وقت بنائها، وأكثر للصفحات الكبيرة).
        i = self.index[key]; ph = self.stack.widget(i)
        sc = self._shell(); self.stack.insertWidget(i, sc)
        if ph is not None:
            self.stack.removeWidget(ph); ph.deleteLater()
        pages._HOST[0] = sc
        try:
            with theme.bulk():                              # 100.39.1: بناء الصفحة بلا عبور كل حدث داخلي لبايثون
                w = make()
        except Exception:
            self.stack.removeWidget(sc); sc.deleteLater(); self.stack.insertWidget(i, QWidget())
            raise
        finally:
            pages._HOST[0] = None
        if sc.widget() is not w:                            # مش pages.Page (أو صفحة داخلية أخذت المكان): الطريقة القديمة
            if sc.widget() is None:
                sc.setWidget(w)
            else:
                old, sc = sc, self._scrollable(w)
                self.stack.insertWidget(i, sc); self.stack.removeWidget(old); old.deleteLater()
        w.setAutoFillBackground(False)
        if getattr(w, "FILL", False):                       # 100.52.0: صفحة بتمريرها الداخلي (مركز الإعدادات): بلا شريط تمرير ثاني برّا
            sc.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.setProperty("no_scrollfx", True)
        theme.restyle_tree(w)
        self._wire(key, w)
        return w

    def _wire(self, key, w):
        """صلاحيات الصفحة واسم المستخدم وشارة أيقونتها (لصفحة بالمكدّس أو صفحة مدمجة جوّا الإعدادات)."""
        title, ic, c1, c2, perm, sub = SECTIONS[key]
        # 100.32.0: فوق صلاحية القسم، المدير يقدر يمنع عملية بعينها داخله (إضافة/تعديل/حذف/اعتماد/طباعة وتصدير)
        w.can = (lambda k, _s=key: k == "guide" or (perms.page_can(self.granted, _s, k) and perms.act_ok(self.granted, _s, perms.action_of(k))))
        # 100.35.3: منع «اعتماد» على القسم الأب (مثلاً الرواتب) بيسري كمان على صفحاته الفرعية (إقفال الشهر، كشف الحساب)
        _par = str(perm or "").split(".")[0]
        w.can_act = (lambda a, _s=key, _p=_par: perms.act_ok(self.granted, _s, a)
                     and (a != "approve" or not _p or _p == _s or perms.act_ok(self.granted, _p, a))); w.section_key = key
        w.username = self.user["username"]; w.max_amount = self.max_amount; w.apply_perms()
        # شارة أيقونة برأس كل صفحة (مطابق لمخطط GenericList.dc.html المعتمد)
        if hasattr(w, "set_icon"):
            w.set_icon(ic, c1, c2)

    def embed_page(self, key):
        """100.53.0: يبني صفحة البرنامج كقسم داخل صفحة إعدادات (مكانها الوحيد) بنفس صلاحياتها، بلا رأسها الملوّن."""
        make = getattr(self, "factory", {}).get(key)
        if make is None or not self.can_sec(key):
            return None
        old = pages._HOST[0]; pages._HOST[0] = None
        try:
            with theme.bulk():
                w = make()
        finally:
            pages._HOST[0] = old
        w.setAutoFillBackground(False); theme.restyle_tree(w); self._wire(key, w)
        head = getattr(w, "_head", None)
        if head is not None:
            head.hide()
        return w

    @staticmethod
    def _shell():
        """100.39.1: منطقة تمرير فاضية بنفس إعدادات _scrollable (الصفحة بتنحط فيها أول ما تنخلق)."""
        sc = QScrollArea(); sc.setObjectName("pagescroll"); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame)
        sc.viewport().setAutoFillBackground(False)
        return sc

    @staticmethod
    def _scrollable(page):
        """كل صفحة داخل منطقة تمرير: النافذة لا تكبر عن شاشة اللابتوب مهما طال محتوى الصفحة."""
        sc = QScrollArea(); sc.setObjectName("pagescroll"); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(page)
        sc.viewport().setAutoFillBackground(False); page.setAutoFillBackground(False)
        return sc

    def _show_group(self, gi):
        """يضيء تبويب مجموعة القسم المفتوح (‎-1 = الرئيسية). صف الأيقونات القديم مخفي دائماً — الأقسام
        تنزل بقائمة منسدلة عند الضغط على اسم المجموعة (التصميم المتفق عليه)."""
        for i, (tab, holder) in enumerate(self.nav_tabs):
            tab.setChecked(i == gi); holder.setVisible(False)

    def _drop_group(self, gi):
        """الضغط على اسم مجموعة: تنزل تحته لوحة أيقونات أقسامها؛ التبويب يبقى مضاءً لمجموعة القسم المفتوح."""
        cur = self.nav_group_of.get(self.cur, -1)
        self._show_group(cur)
        direct = self.nav_tabs[gi][0].property("direct_key")
        if direct:                                                 # 100.52.0: «الإعدادات» يفتح المركز مباشرة
            return self.open_settings()
        name, items = self.nav_items[gi]
        if not items:
            return
        # 100.39.0: القائمة المعتمدة «شكل 2» (navroyal.RoyalNav). القائمة البسيطة تحتها شبكة أمان فقط إن تعذّر بناؤها.
        from . import navroyal
        pop = None
        try:
            pop = self._popup = navroyal.RoyalNav(self, gi)
            pop.show_under(self.nav_tabs[gi][0], self.nav_tabs[gi][0].parentWidget())
            return
        except Exception:
            import logging
            logging.getLogger(__name__).exception("royal nav failed; falling back to the simple menu")
            if pop is not None:
                try:
                    pop.hide(); pop.deleteLater()
                except RuntimeError:
                    pass
        color = items[0][4]
        self._popup = NavPopup(self, _plain(name), items[0][2], color, [(k, T(t), ic, c1, c2) for k, t, ic, c1, c2 in items], self.open)
        self._popup.show_under(self.nav_tabs[gi][0])

    def _global_search(self):
        """بحث عام: يفتح صفحة الموظفين مع النص بمربع بحثها (بالاسم/الرقم/الهاتف) لو طابق موظفاً واحداً
        على الأقل — وإلا، ولو طابق اسم قسم، يفتح صفحة الأقسام مباشرة (كان البحث العام قبلاً يفتح
        الموظفين دائماً بغض النظر عن محتوى البحث حتى لو ما كان فيه أي موظف مطابق، رغم أن طلب المستخدم
        الأصلي كان بحثاً موحّداً بكل أقسام البرنامج لا الموظفين فقط)."""
        q = self.gsearch.text().strip()
        if not q or getattr(self, "_gs_busy", False):
            return
        ql = q.lower()
        self._gs_busy = True; self.gsearch.setEnabled(False)

        def work():                                      # الاستعلام على خيط خلفي: مع قاعدة SQL Server أو آلاف الموظفين كان يجمّد النافذة
            emp = any(ql in (e.get("name") or "").lower() or q in str(e.get("code") or "") or q in (e.get("phone") or "")
                      for e in self.repo.employees(active_only=False))
            dept = False
            if not emp:
                dept = any(ql in (d.get("name_ar") or "").lower() or ql in (d.get("name_en") or "").lower() for d in self.repo.departments())
            return emp, dept

        def done(res, err):
            self._gs_busy = False; self.gsearch.setEnabled(True)
            emp_hit, dept_hit = res if (res and not err) else (True, False)
            if not emp_hit and dept_hit and "departments" in self.pages:
                return self.open("departments")
            if "employees" not in self.pages:
                return
            self.open("employees"); ep = self.pages["employees"]; ep.q.setText(q); ep.q.setFocus()
        pages.run_bg(self, work, done)

    # ---------------------------------------------------------- 100.12.0: المظهر، الإعدادات، فحص النظام
    # ---------------------------------------------------------- 100.39.0: تخصيص الواجهة لكل مستخدم
    def apply_ui_prefs(self, prefs=None):
        """يطبّق تخطيط المستخدم (أو تخطيطاً مؤقتاً أثناء التعديل) على الشاشة الرئيسية وشريط الحالة."""
        from .. import uiprefs
        p = prefs if prefs is not None else uiprefs.load(self.repo, self.user)
        self.ui_prefs = p
        hb = getattr(self, "homebody", None)
        if hb is not None:
            hb.apply_prefs(p, self)
        for key, tile in getattr(self, "status_tiles", {}).items():
            tile.setVisible(bool(p.get("dock", {}).get(key, True)))
        pb = getattr(self, "perf_btn", None)
        if pb is not None:
            pb.setVisible(uiprefs.sysbar_on(self.repo, self.user))
        self._fit_home()
        return p

    def _duty_view_saved(self, view):
        """زر «كل الموظفين | حسب الأقسام» على الرئيسية يُحفظ لنفس المستخدم (إن سُمح له بالتخصيص)."""
        from .. import uiprefs
        p = getattr(self, "ui_prefs", None)
        if p is None or p.get("duty_view") == view or not uiprefs.can(self.repo, self.user, "cards"):
            return
        p["duty_view"] = view; uiprefs.save(self.repo, self.user, p)

    def open_customizer(self):
        from .. import uiprefs
        from . import customizer
        if not uiprefs.can_any(self.repo, self.user):
            return pages.say(self, "لم يسمح لك المدير بتخصيص الواجهة، يمكنك طلب ذلك منه.", True, "تخصيص الواجهة")
        if self.cur != "home":
            self.open("home")
        customizer.open_panel(self)

    def open_ui_perms(self):
        from .. import uiprefs
        from . import customizer
        if not uiprefs.is_admin(self.user):
            return pages.say(self, "هذه الصلاحيات يحدّدها المدير فقط.", True, "صلاحيات")
        customizer.UiPermDialog(self).exec()

    def open_in(self, host, section):
        """يفتح صفحة إعدادات على قسم معيّن («الإعدادات» العامة أو إعدادات قسم)."""
        self._open(host)
        w = self.pages.get(host)
        body = getattr(w, "body", None)
        if body is not None and section in getattr(body, "keys", ()):
            body.nav.setCurrentRow(body.keys.index(section))

    def settings_go(self, key):
        """انتقال من مركز الإعدادات: قسم عادي، أو تخصيص الواجهة، أو صلاحيات التخصيص."""
        if key == "__customize__":
            return self.open_customizer()
        if key == "__uiperms__":
            return self.open_ui_perms()
        self.open(key)

    def open_settings(self, start="overview"):
        """100.52.0: كل الإعدادات بمكان واحد — صفحة «الإعدادات» داخل البرنامج (زر ⚙ وتبويب الإعدادات وقائمة الحساب).
        النافذة المنفصلة تبقى فقط لمستخدم ما إلو صلاحية الصفحة."""
        if "settings" in self.index and self.can_sec("settings"):
            self.open("settings")
            try:
                body = self.page("settings").body
                if start in body.keys and body.keys[body.stack.currentIndex()] != start:
                    body.nav.setCurrentRow(body.keys.index(start))
            except (KeyError, AttributeError, RuntimeError):
                pass
            return
        syscenter.SettingsCenter(self, self.repo, start).exec()

    def _drop_hidden_pages(self):
        """100.37.0: قبل تغيير الألوان: الصفحات المبنية والمخفية بتنشال (بتنبنى من جديد أول ما تنفتح، وبياناتها من
        القاعدة أصلاً). هيك تغيير الألوان بيلمس الشاشة الظاهرة بس، بدل آلاف العناصر بكل الصفحات اللي انفتحت من أول
        التشغيل (كان هذا سبب تعليقة ~30 ثانية). صفحة فيها تحميل شغّال بالخلفية ما بتنشال."""
        for key in [k for k in self.index if k not in ("home", self.cur) and self.pages.built(k)]:
            w = dict.get(self.pages, key)
            try:
                if any(getattr(x, "_ws", None) for x in [w] + w.findChildren(QWidget)):
                    continue
            except RuntimeError:
                pass
            i = self.index[key]; sc = self.stack.widget(i)
            self.pages.drop(key)
            self.stack.insertWidget(i, QWidget())
            if sc is not None:
                self.stack.removeWidget(sc); sc.deleteLater()

    def apply_appearance(self, dark):
        """يطبّق لوحة الألوان الحالية (theme.set_palette) والوضع الليلي/النهاري فوراً على كل البرنامج."""
        if bool(dark) != bool(getattr(self, "dark_on", False)) or theme.DARK != bool(dark):
            try:
                self._drop_hidden_pages()
            except Exception:
                pass
        self.dark_on = bool(dark)
        theme.apply(QApplication.instance(), self.dark_on)
        self.theme_btn.set_look("sun" if self.dark_on else "moon", "#D97706" if self.dark_on else "#7C3AED")
        self.avatar_btn.update()
        self.bg._ck = None; self.bg.update()
        self.set_health_alerts(getattr(self, "_health_alerts", []))
        self.open(self.cur)

    def _appearance_tick(self):
        """الوضع التلقائي (حسب الوقت أو ويندوز): يتبدّل وحده بلا تدخل."""
        get = lambda k, d="": self.repo.setting(k, d)
        if (get("theme_mode", "manual") or "manual") == "manual":
            return
        want = theme.want_dark(get)
        if want != self.dark_on:
            self.apply_appearance(want)

    def _lag_tick(self):
        """مقياس تعليق الواجهة: كم تأخّر المؤقت عن موعده (أقصى قيمة بآخر دقيقة)."""
        import time as _t
        now = _t.perf_counter()
        if self._lag_t is not None:
            self._lag_hist.append(max(0.0, (now - self._lag_t - 0.5) * 1000.0)); self._lag_hist = self._lag_hist[-120:]
            self.ui_lag_ms = max(self._lag_hist) if self._lag_hist else 0.0
        self._lag_t = now

    def set_health_alerts(self, alerts):
        self._health_alerts = list(alerts or [])
        n = len(self._health_alerts)
        self.health_btn.setText("✚" if not n else "%d" % n)                      # الرقم يظهر شارة حمراء على الأيقونة
        self.health_btn.set_look("alert" if n else "pulse", "#DC2626" if n else "#16A34A")
        if getattr(self, "homebody", None) is not None:
            self.homebody.security.set_health(self._health_alerts)
        self.health_btn.setToolTip(T("فحص النظام: الشبكة والأجهزة والسرعة وقاعدة البيانات") + ("\n" + "\n".join("• " + T(a) for a in self._health_alerts) if n else ""))

    def _health_tick(self):
        """فحص خفيف بالخلفية كل نصف ساعة: أي مشكلة تظهر على زر 🩺 فوراً.
        100.15.2: فحص إلغاء الترخيص يعمل دائماً — حتى والنافذة مخفية/مقفلة (وضع السيرفر بالخلفية بالضبط)؛
        باقي الفحص (التنبيهات وتيليجرام) فقط والنافذة ظاهرة أو السيرفر بالخلفية."""
        if self._health_busy:
            return
        full = (self.isVisible() and not self._locked) or getattr(self, "_bg_mode", False) or getattr(self, "service_mode", False)
        from .. import health
        self._health_busy = True

        def done(res, err):
            self._health_busy = False
            if full:
                self.set_health_alerts(["تعذّر فحص النظام"] if err else (res or []))

        def lic_check():
            out = []
            try:                                                   # 100.13.0: إلغاء التراخيص عن بعد
                if hasattr(self.lc, "check_revoked") and self.lc.check_revoked():
                    out.append("أُلغي ترخيص هذا الجهاز من المالك")
            except Exception:
                pass
            return out

        def work():
            if not full:
                return lic_check()
            alerts = health.quick_alerts(self.repo)
            try:                                                   # 100.13.0: محاولات الاختراق المسجلة → تيليجرام فوراً
                from .. import protect
                inc = protect.take_incidents()
                if inc:                                            # 100.21.0: لجوال المدير أيضاً
                    from .. import events
                    for x in inc[:10]:
                        events.push(self.repo, "security", "تنبيه حماية", x.split(" | ", 1)[-1])
                if inc and not health.security_alert(self.repo, inc):
                    for x in inc:
                        protect.record_incident(x.split(" | ", 1)[-1])   # لم يُرسل (لا تيليجرام/لا إنترنت) — يبقى للمرة الجاية
                if inc:
                    alerts = ["محاولات تلاعب مسجلة: %d" % len(inc)] + alerts
            except Exception:
                pass
            alerts = lic_check() + alerts
            try:
                if getattr(self, "net_role", "single") != "branch":
                    health.telegram_alert(self.repo, alerts)
            except Exception:
                pass
            return alerts
        pages.run_bg(self, work, done)

    def _toggle_theme(self):
        """تبديل الوضع الليلي/النهاري فوراً بلا إعادة تشغيل، وحفظ الاختيار بإعدادات البرنامج ليبقى
        نفس الوضع بالمرة الجاية (طلب المستخدم: وضع ليلي ووضع آخر)."""
        self.repo.set_setting("dark_mode", "0" if self.dark_on else "1")
        self.repo.set_setting("theme_mode", "manual")              # الضغط اليدوي يلغي الوضع التلقائي
        self.apply_appearance(not self.dark_on)

    def _toggle_drawer(self):
        """زر ☰: يظهر/يخفي شريط التنقّل العلوي (navrow) — بدل الدرج الجانبي القديم. الشريط العلوي ظاهر
        افتراضياً دائماً (هو الآن القائمة الرئيسية الوحيدة للتنقّل بين الأقسام)، والزر يسمح بإخفائه مؤقتاً
        لتوفير مساحة رأسية إضافية عند الحاجة."""
        # isVisible() بتتبع كل سلسلة الأب (بترجع False لو النافذة الرئيسية نفسها مش معروضة بعد مثلاً)، فمو
        # مقياس موثوق لحالة هالودجت نفسه هون. isHidden() تعكس فقط هل هالودجت بالذات انخفى صراحة من قبل —
        # وهي الصحيحة للتبديل (toggle) الموثوق بغض النظر عن حالة عرض النافذة الأب.
        self.navrow.setVisible(self.navrow.isHidden())

    def apply_mobile(self):
        """يشغّل/يوقف خادم ربط الجوال حسب الإعدادات؛ يرجع نص الخطأ إن فشل. الجهاز الفرعي لا يشغّله أبداً (الرئيسي فقط)."""
        from .. import mobile
        if getattr(self, "net_role", "single") == "branch":
            return "خادم الجوال يعمل على الجهاز الرئيسي فقط"
        if getattr(self, "automation_off", False):
            return "خادم الجوال يعمل من خدمة السيرفر بالخلفية"
        try:
            on, port = self.repo.setting("mobile_enabled", "0") == "1", int(self.repo.num_setting("mobile_port", 8787))
            if self.mobile and (not on or self.mobile.port != port):
                self.mobile.stop(); self.mobile = None
            if on and not self.mobile:
                self.mobile = mobile.Server(self.repo, port); self.mobile.start()
            return ""
        except Exception as e:
            self.mobile = None
            return "تعذّر تشغيل خادم الجوال (قد يكون المنفذ مستخدماً): %s" % str(e)[:80]
        finally:
            self.apply_iphone()

    def apply_iphone(self):
        """100.54.0: خادم تطبيق المدير على الآيفون (Safari) — على الجهاز الرئيسي فقط ← نص الخطأ إن فشل."""
        from .. import iphone
        if getattr(self, "net_role", "single") == "branch" or getattr(self, "automation_off", False):
            self.stop_iphone(); return ""
        try:
            on = iphone.setting(self.repo, "iphone_enabled") == "1" and bool(iphone.domain(self.repo))
            port = int(float(iphone.setting(self.repo, "iphone_port") or 8790))
            cur = getattr(self, "iphone", None)
            if cur and (not on or cur.port != port):
                self.stop_iphone(); cur = None
            if on and not cur:
                self.iphone = iphone.Server(self.repo, port); self.iphone.start()
            return ""
        except Exception as e:
            self.iphone = None
            return "تعذّر تشغيل خادم الآيفون (قد يكون المنفذ %s مستخدماً): %s" % (iphone.setting(self.repo, "iphone_port"), str(e)[:80])

    def stop_iphone(self):
        cur = getattr(self, "iphone", None); self.iphone = None
        if cur:
            try:
                cur.stop()
            except Exception:
                pass

    def can(self, key):
        return key == "guide" or perms.can(self.granted, key)

    # ---- 100.39.1: الجلسة المفتوحة بتتابع حسابها. قبل كانت الصلاحيات تنقرأ مرة وحدة وقت الدخول: حساب موقوف أو محذوف
    # أو مسحوبة صلاحياته من جهاز تاني كان يضل شغّال بصلاحياته القديمة لحد ما يسكّر البرنامج.
    ACCT_COLS = "id,role,perms,perms_x,dept_scope,max_amount,login_hours,field_perms,active,pass_hash"
    ACCT_KEYS = ("role", "perms", "perms_x", "dept_scope", "max_amount", "login_hours", "field_perms")
    ACCT_EVERY_MS = 30000

    def _acct_init(self):
        self._acct_base, self._acct_busy, self._acct_at = None, False, _time.time()
        try:
            if hasattr(self.user, "get") and self.user.get("id") is not None:
                self._acct_base = self._acct_read()           # صف مش موجود (نافذة اختبار) = بلا متابعة
        except Exception:
            self._acct_base = None
        self._acct_timer = QTimer(self); self._acct_timer.timeout.connect(lambda: self.acct_recheck()); self._acct_timer.start(self.ACCT_EVERY_MS)

    def _acct_read(self):
        r = self.repo.db.one("SELECT %s FROM users WHERE id=?" % self.ACCT_COLS, (self.user.get("id"),))
        return dict(r) if r else None

    @staticmethod
    def _acct_val(row, k):
        v = (row or {}).get(k)
        if k == "max_amount":
            try:
                return round(float(v or 0), 4)
            except (TypeError, ValueError):
                return 0.0
        return "" if v is None else str(v)

    def acct_recheck(self, own=False, gate=False):
        """استعلام واحد لصف الحساب. own=True بعد ما عدّل المستخدم حسابه بنفسه (كلمة سر جديدة ما بتقفل).
        gate=True من need() قبل إجراء حسّاس (مرة كل 5 ثواني على الأكثر). على SQL Server الفحص الدوري بخيط خلفي
        فالقاعدة المنقطعة ما بتجمّد الشاشة؛ وأي خطأ = نتخطّى بصمت للمرة الجاية."""
        if self._acct_base is None or self._acct_busy or getattr(self, "_locked", False) or getattr(self, "_closing_restore", False):
            return
        if gate and _time.time() - self._acct_at < 5:
            return
        self._acct_at = _time.time()
        db = self.repo.db
        if getattr(db, "link_down", False):
            return
        if db.kind != "mssql" or own or gate:
            try:
                row = self._acct_read()
            except Exception:
                return
            return self._acct_apply(row, own)
        import threading
        self._acct_busy = True

        def work():
            try:
                row = self._acct_read()
            except Exception:
                self._acct_busy = False; return
            self._acct_busy = False
            self.ui_call.emit(lambda: self._acct_apply(row, False))
        threading.Thread(target=work, daemon=True).start()

    def _acct_apply(self, row, own=False):
        base = self._acct_base
        if base is None or getattr(self, "_locked", False):
            return
        if row is None or not int(row.get("active") or 0):
            return self._acct_lock("أوقف مدير النظام حسابك أو حذفه، فأُقفل البرنامج. راجع مدير النظام.",
                                   "قفل الجلسة: الحساب موقوف أو محذوف")
        if not own and self._acct_val(row, "pass_hash") != self._acct_val(base, "pass_hash"):
            return self._acct_lock("تغيّرت كلمة سر حسابك من جهاز آخر، سجّل الدخول بكلمة المرور الجديدة للمتابعة.", "قفل الجلسة: كلمة المرور تغيّرت")
        changed = any(self._acct_val(row, k) != self._acct_val(base, k) for k in self.ACCT_KEYS)
        self._acct_base = row
        if changed:
            self.apply_account(row)

    def _lock_dialog(self):
        return LoginDialog(self.repo.db, False, lock_user=self.user["username"]).exec() == QDialog.Accepted

    def _acct_lock(self, text, why):
        """نفس شاشة القفل عند عدم النشاط، مع رسالة واضحة. لو انفتح من جديد (المدير رجّع الحساب) منكمل بالصلاحيات الجديدة."""
        import time
        try:
            self.repo.audit(self.user.get("username", ""), why)
        except Exception:
            pass
        if getattr(self, "_bg_mode", False):                   # السيرفر بالخلفية: القفل = إخفاء، والفتح بكلمة السر
            self._in_tray, self._bg_locked, self._hidden_at = True, True, time.time(); self.hide(); return
        self._locked = True; self.hide()
        pages.say(None, text, True, "الحساب")
        if pages.SYNC:                                          # اختبارات: بلا نافذة حاجبة — النافذة بتضل مقفولة
            return
        if self._lock_dialog():
            self._idle_at = time.time(); self._locked = False
            try:
                row = self._acct_read()
            except Exception:
                row = None
            if row:
                changed = any(self._acct_val(row, k) != self._acct_val(self._acct_base, k) for k in self.ACCT_KEYS)
                self._acct_base = row
                if changed:
                    self.apply_account(row)
            self.show()
        else:
            self._closing_restore = True; self._locked = False; self.close()

    def apply_account(self, row):
        """صلاحيات جديدة للحساب: نفس اللي بيصير وقت الدخول، على الصفحات المفتوحة والقوائم."""
        try:
            for k in self.ACCT_KEYS + ("active",):
                self.user[k] = row.get(k)
        except Exception:
            pass
        self.granted = perms.parse(row); self.max_amount = self._limit(row); self.repo.scope = perms.scope(row)
        self.repo.fields = fieldperms.levels(row)
        for _k, w in list(dict.items(self.pages)):
            try:
                w.max_amount = self.max_amount
                if hasattr(w, "apply_perms"):
                    w.apply_perms()
            except Exception:
                pass
        for b in getattr(self, "nav_menu_btns", []):
            k = b.property("sec_key")
            if k:
                b.setVisible(bool(self.can_sec(k)))
        if hasattr(self, "nav_items"):
            self.nav_items[:] = [(n, [x for x in its if self.can_sec(x[0])]) for n, its in self.nav_items]
        if getattr(self, "cur", "home") != "home" and not self.can_sec(self.cur):
            self.open("home")
        else:
            w = self.pages.get(self.cur) if getattr(self, "cur", "home") != "home" else None
            if w is not None and hasattr(w, "refresh"):
                try:
                    w.refresh()
                except Exception:
                    pass
        try:
            self.repo.audit(self.user.get("username", ""), "تحديث صلاحيات الجلسة بعد تعديل الحساب")
        except Exception:
            pass
        if getattr(self, "foot_msg", None) is not None:
            self.foot_msg.setText("ℹ " + T("حدّث مدير النظام صلاحياتك (تظهر الأقسام الجديدة في القائمة بعد تسجيل دخول جديد)"))

    def _limit(self, user):
        """100.41.0: حد المبلغ بدون اعتماد — الحد الشخصي للمستخدم، وإلا «حد الاعتماد» العام من النظام المالي."""
        try:
            from .. import finrules
            return finrules.user_limit(self.repo, user)
        except Exception:
            return float((user or {}).get("max_amount") or 0)

    def can_sec(self, key):
        """100.16.0: هل يظهر هذا القسم للمستخدم (صلاحية تفصيلية لكل قسم)؟"""
        if key == "netdiag" and getattr(self, "net_role", "single") == "single":
            return False
        if key in ADMIN_ONLY_SECTIONS:                  # 100.42.0: إدارة الكاميرات لمدير النظام بس
            return "*" in self.granted
        if key in APPROVER_SECTIONS:                    # 101.1.0: مدير النظام أو معتمد لمستخدم آخر
            if "*" in self.granted or perms.is_admin_user(self.user if hasattr(self.user, "get") else None):
                return True
            try:
                from .. import approvals
                return approvals.is_approver(self.repo, (self.user or {}).get("username", ""))
            except Exception:
                return False
        if key in ("secsrv", "ports") and getattr(self, "net_role", "single") != "main":
            return False                                # 100.20.0: حماية السيرفر على السيرفر الرئيسي فقط                                # 100.18.0: فحص الشبكة يظهر فقط بعد تحويل النسخة إلى شبكة
        try:                                            # 100.23.0: الميزات الذكية حسب الباقة (من المالك عن بُعد)
            from .. import cloudclient
            if not cloudclient.allowed(self.lc, key):
                return False
        except Exception:
            pass
        if not perms.can_section(self.granted, key):
            return False
        try:                                            # 100.41.0: «مين بيشوف هالتقرير» من إعدادات التقارير
            from .. import replayout
            return replayout.section_ok(self.repo, key, getattr(self, "user", None))
        except Exception:
            return True

    def section_title(self, key):
        return T(SECTIONS[key][0]) if key in SECTIONS else key

    def after_restore(self, tables):
        """بعد الاسترجاع: حدّث كل الصفحات؛ ولو تغيّر المستخدمون يلزم دخول جديد."""
        if tables is None or "users" in tables:
            pages.say(self, "تم استرجاع المستخدمين. سيُغلق البرنامج، افتحه من جديد وادخل بحسابك.", False, "استرجاع")
            self._closing_restore = True
            return self.close()
        for k, w in self.pages.items():
            if hasattr(w, "refresh"):
                try:
                    w.refresh()
                except Exception:
                    pass
        self.dash.refresh()

    # ---- قفل عند عدم النشاط
    def _sched_backup(self):
        """نسخة تلقائية مجدولة (إعدادات القاعدة ← «نسخة تلقائية كل N ساعة»)، في خيط خلفي حتى لا تجمّد الواجهة."""
        import threading, time
        if getattr(self, "net_role", "single") == "branch" or getattr(self, "automation_off", False):   # النسخ المجدول على الرئيسي فقط
            return
        try:
            h = float(self.repo.num_setting("backup_every_h", 0))
            if h <= 0 or getattr(self, "_sched_running", False):
                return
            last = float(self.repo.num_setting("last_sched_backup", 0))
            if time.time() - last < h * 3600:
                return
            keep = int(self.repo.num_setting("backup_keep", 10)); self._sched_running = True

            def run():
                try:
                    with automation.job(self.repo, "backup"):        # 100.41.0: باسم «النظام» مش المستخدم الفاتح
                        backup.auto_backup(self.repo, keep=keep)
                        self.repo.set_setting("last_sched_backup", str(time.time())); self.repo.audit("النظام", "نسخة احتياطية مجدولة")
                except Exception:
                    pass
                finally:
                    self._sched_running = False
            threading.Thread(target=run, daemon=True).start()
        except Exception:
            pass

    def reset_idle(self):
        self._idle_at = __import__("time").time()
        self.idle_min = int(self.repo.num_setting("idle_min", 15))

    def _touch(self):
        self._idle_at = _time.time()

    def eventFilter(self, o, e):
        if e.type() in (QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.MouseMove):
            self._idle_at = _time.time()
        return False

    def _auto_tick(self):
        """كل دقيقة: سحب تلقائي إن حان وقته + تقارير تيليجرام المستحقة (في خيط خلفي)."""
        # 100.26.0: قفل الشاشة لا يوقف السحب — كان يتوقف طوال فترة القفل فتتأخر البصمات حتى يفتح أحد البرنامج
        if self._auto_busy or getattr(self, "net_role", "single") == "branch" or getattr(self, "automation_off", False):
            return
        import threading
        self._auto_busy = True

        def work():
            try:
                out = automation.tick(self.repo, self.lc.limits()[0])
                if (out or {}).get("sync"):
                    self.data_changed_sig.emit()           # سحب تلقائي تمّ: حدّث كل البرنامج
            except Exception:
                pass
            finally:
                self._auto_busy = False
        threading.Thread(target=work, daemon=True).start()

    def data_changed(self):
        """بعد سحب موظفين/بصمات من الجهاز (يدوياً أو تلقائياً): تحديث لوحة التحكم والتنبيهات والصفحة المفتوحة. باقي الصفحات
        تُعيد تحميل بياناتها تلقائياً عند فتحها (open → refresh)."""
        try:
            self._refresh_alerts(force=True)
            w = self.pages.get(self.cur)
            if self.cur not in ("home", "devices") and hasattr(w, "refresh"):
                w.refresh()
        except Exception:
            pass

    # ---------------------------------------------------------------- 100.15.0: السيرفر يعمل بالخلفية دائماً
    def enable_background(self, start_hidden=False):
        """أيقونة بجانب الساعة + الإغلاق يخفي النافذة بدل إنهاء البرنامج + التشغيل مع ويندوز + منع السكون."""
        from PySide6.QtWidgets import QSystemTrayIcon
        if getattr(self, "_bg_mode", False) or not QSystemTrayIcon.isSystemTrayAvailable():
            return False
        self._bg_mode, self._in_tray, self._bg_locked, self._hidden_at = True, False, False, 0.0
        QApplication.instance().setQuitOnLastWindowClosed(False)
        self.tray = bgmode.Tray(self, self.windowIcon() if not self.windowIcon().isNull() else QApplication.windowIcon())
        bgmode.set_autostart(self.repo.setting("svc_mode", "0") != "1"); bgmode.keep_awake(True)   # وضع الخدمة يغني عن التشغيل مع الدخول
        if start_hidden:
            import time
            self._in_tray, self._bg_locked, self._hidden_at = True, True, time.time()
            self.tray.tray.showMessage("AUREX HR PRO", "السيرفر بدأ بالخلفية مع تشغيل ويندوز. للفتح اضغط الأيقونة (يطلب كلمة المرور).",
                                       self.tray.tray.Information, 5000)
        try:
            self.repo.audit(self.user["username"], "تشغيل السيرفر بالخلفية" + (" (مع تشغيل ويندوز)" if start_hidden else ""))
        except Exception:
            pass
        return True

    def disable_background(self):
        if not getattr(self, "_bg_mode", False):
            bgmode.set_autostart(False); return
        self._bg_mode = False; bgmode.set_autostart(False); bgmode.keep_awake(False)
        try:
            self.tray.remove()
        except Exception:
            pass
        QApplication.instance().setQuitOnLastWindowClosed(True)

    def show_from_tray(self):
        import time
        if self.isVisible() and not self.isMinimized():
            self.raise_(); self.activateWindow(); return
        if getattr(self, "_unlocking", False):
            return
        need = getattr(self, "_bg_locked", False) or (self.idle_min and time.time() - getattr(self, "_hidden_at", 0) > self.idle_min * 60)
        if need:
            self._unlocking = True
            ld = LoginDialog(self.repo.db, False, lock_user=self.user["username"])
            ok = ld.exec() == QDialog.Accepted
            self._unlocking = False
            if not ok:
                return
            self._bg_locked = False
        self._in_tray, self._idle_at, self._locked = False, time.time(), False
        if not getattr(self, "_shown_once", False):
            self._shown_once = True; center_main(self)
        else:
            self.showNormal()
        self.raise_(); self.activateWindow()

    # ---------------------------------------------------------------- 100.21.0: الشريط السفلي وتسجيل الخروج
    def _footer(self):
        """100.28.0: سطر سفلي خفيف للمعلومات والرسائل فقط — أزرار القفل والخروج والإغلاق انتقلت لأعلى الشاشة بجانب صورة المستخدم."""
        f = QFrame(); f.setObjectName("footbar2"); f.setFixedHeight(24)
        h = QHBoxLayout(f); h.setContentsMargins(10, 0, 10, 0); h.setSpacing(8)
        role = T("مدير النظام") if (self.user.get("role") == "admin" or self.user.get("perms") == "*") else T("مستخدم")
        h.addWidget(QLabel("%s  ·  %s" % (self.user.get("full_name") or self.user.get("username", ""), role)))
        self.foot_msg = QLabel(""); self.foot_msg.setStyleSheet("color:#B91C1C;font-weight:800"); h.addWidget(self.foot_msg); h.addStretch()
        # 100.41.0: لوحات المستخدم + «لوحة جديدة» + زر «تعديل الشاشة» بمنتصف الشريط السفلي (على الرئيسية فقط)
        from .. import homeboards
        try:
            self.boards = homeboards.load(self.repo, self.user)
        except Exception:
            self.boards = homeboards.default()
        self.boards["active"] = "home"
        from .homeedit import BoardTabs
        self.board_tabs = BoardTabs(self); h.addWidget(self.board_tabs); h.addStretch()
        ver = QLabel("AUREX HR PRO %s · %s" % (_vdisp(VERSION), BRAND)); ver.setLayoutDirection(Qt.LeftToRight); h.addWidget(ver)
        return f

    def _bell_update(self, n):
        from . import notify
        a = int(getattr(getattr(self, "apr", None), "count", 0) or 0)       # 101.1.0: طلبات الموافقة بانتظار قرارك
        n = int(n or 0) + a
        self.bell_btn.setText(str(n) if n else ""); self.bell_btn.update()
        self.bell_glow.color = "#F97316" if a else "#E9C46A"
        self.bell_glow.set_on(bool(a) or (bool(n) and notify.cfg(self.repo, "notif_glow") == "1"))

    def _bell_click(self):
        """101.1.0: لو في طلبات موافقة مخفية، الجرس بيرجّع بطاقتها؛ غير هيك لوحة الإشعارات."""
        apr = getattr(self, "apr", None)
        if apr is not None and apr.queue and apr.host.mgr_wrap.isHidden() and apr.reveal():
            return
        self.notify.open_panel()

    def _account_buttons(self, bl):
        """أزرار الحساب أعلى الشاشة (100.29.0): قفل · إغلاق البرنامج · بطاقة المستخدم (قائمة: الإعدادات، قفل، تسجيل خروج، إغلاق).
        ترجع (قفل، إغلاق، البطاقة) ليرتّبها الرأس."""
        from PySide6.QtGui import QKeySequence, QShortcut
        from PySide6.QtWidgets import QMenu
        from . import design2
        lk = design2.HdrButton("lock", "#B8901F", T("قفل الشاشة: يرجع بكلمة سرك") + "  (Ctrl+L)"); lk.clicked.connect(self.lock_now)
        pw = design2.HdrButton("power", "#DC2626", T("إغلاق البرنامج")); pw.setObjectName("hdrpower"); pw.clicked.connect(self._exit_program)
        name = self.user.get("full_name") or self.user.get("username", "")
        role = {"admin": "مدير النظام", "hr": "موارد بشرية", "accountant": "محاسب", "viewer": "مشاهد"}.get(self.user.get("role"), "مستخدم")
        if self.user.get("perms") == "*":
            role = "مدير النظام"
        av = design2.UserCard(name, T(role), lambda: bool(getattr(self, "dark_on", theme.DARK)))
        m = QMenu(av); m.setLayoutDirection(QApplication.instance().layoutDirection())
        head = m.addAction("%s" % name); head.setEnabled(False)
        m.addSeparator()
        m.addAction(T("الإعدادات"), self.open_settings)
        m.addSeparator()
        m.addAction(T("قفل الشاشة") + "\tCtrl+L", self.lock_now)
        m.addAction(T("تسجيل الخروج") + "\tCtrl+Q", self.logout)
        m.addSeparator()
        m.addAction("⏻  " + T("إغلاق البرنامج"), self._exit_program)
        av.setMenu(m)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.lock_now)
        QShortcut(QKeySequence("Ctrl+Q"), self, activated=self.logout)
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self._open_search)
        # 100.39.0: رجوع/تقدّم — Alt+الأسهم (بالاتجاهين حتى يطابق اتجاه اللغة)، Backspace خارج حقول الكتابة
        back_key, fwd_key = ("Alt+Right", "Alt+Left") if QApplication.instance().layoutDirection() == Qt.RightToLeft else ("Alt+Left", "Alt+Right")
        QShortcut(QKeySequence(back_key), self, activated=self.go_back); QShortcut(QKeySequence(fwd_key), self, activated=self.go_forward)
        QShortcut(QKeySequence(Qt.Key_Back), self, activated=self.go_back); QShortcut(QKeySequence(Qt.Key_Forward), self, activated=self.go_forward)
        QShortcut(QKeySequence(Qt.Key_Backspace), self, activated=self._back_key)
        # 100.39.1: زر الرجوع بالماوس فوق جدول ما كان يشتغل (الجدول بياكل الضغطة قبل ما توصل للنافذة)
        self._mouse_nav = _MouseNav(self); QApplication.instance().installEventFilter(self._mouse_nav)
        self.foot_lock, self.foot_exit, self.foot_logout, self.avatar_btn = lk, pw, av, av
        return lk, pw, av

    def _open_search(self):
        """أيقونة البحث: تنزل لوحة الكتابة فوراً، وقائمة الموظفين تُحمّل بالخلفية (مرة كل دقيقتين)."""
        import time
        secs = []
        for k, (title, ic, c1, c2, perm, sub) in SECTIONS.items():
            if k in self.index and self.can_sec(k):
                secs.append((k, T(title), NAV_ICONS[self.nav_group_of[k]] if k in self.nav_group_of else "report"))
        self.search_pop.set_data(sections=secs)
        self.search_pop.show_under(self.gsearch_btn)
        if time.time() - getattr(self, "_srch_at", 0) > 120 and not getattr(self, "_srch_busy", False):
            self._srch_busy = True

            def work():
                deps = {d["id"]: d.get("name_ar") or d.get("name_en") or "" for d in self.repo.departments()}
                return [{"name": e.get("name") or "", "code": e.get("code"), "phone": e.get("phone"), "dept": deps.get(e.get("dept_id"), "")}
                        for e in self.repo.employees(active_only=False)]

            def done(res, err):
                self._srch_busy = False
                if not err and res is not None:
                    self._srch_at = time.time(); self.search_pop.set_data(emps=res)
            pages.run_bg(self, work, done)

    def _search_open_emp(self, name):
        if "employees" in self.pages and self.can_sec("employees"):
            self.open("employees"); ep = self.pages["employees"]; ep.q.setText(name); ep.q.setFocus()

    def _install_link_hook(self):
        """100.21.1: انقطاع السيرفر أثناء فتح أي شاشة لا يُظهر أخطاء برمجية ولا يعلّق: رسالة هادئة بالشريط السفلي
        وزر الشبكة أحمر، والبرنامج يعيد الاتصال وحده بالخلفية."""
        import sys as _sys
        prev = _sys.excepthook

        def hook(t, v, tb):
            if isinstance(v, sqlsrv.PoolBusy):                          # 100.39.1: كل الاتصالات مشغولة — رسالة واضحة بلا تجمّد
                try:
                    self.foot_msg.setText(T(sqlsrv.BUSY_MSG))
                except Exception:
                    pass
                return
            if isinstance(v, ConnectionError) or (v and sqlsrv.link_error(v)):
                try:
                    self._link_lost()
                except Exception:
                    pass
                return
            prev(t, v, tb)
        _sys.excepthook = hook

    def _link_lost(self):
        self._paint_net(False)
        if getattr(self, "foot_msg", None) is not None:
            self.foot_msg.setText(T("الاتصال بالسيرفر منقطع: يعيد المحاولة تلقائياً، والبيانات المحفوظة سليمة"))
            QTimer.singleShot(20000, lambda: self.foot_msg.setText("") if not self.repo.db.__dict__.get("_down_until") else None)

    def lock_now(self):
        """قفل فوري: تختفي الشاشة وترجع بكلمة سر نفس المستخدم."""
        import time
        if self._locked:
            return
        if getattr(self, "_bg_mode", False):
            self._in_tray, self._bg_locked, self._hidden_at = True, True, time.time(); self.hide(); return
        self._locked = True; self.hide()
        ld = LoginDialog(self.repo.db, False, lock_user=self.user["username"])
        if ld.exec() == QDialog.Accepted:
            self._idle_at = time.time(); self._locked = False; self.show()
        else:
            self._closing_restore = True; self._locked = False; self.close()

    def logout(self, confirm=True):
        """تسجيل الخروج: يرجع لشاشة اسم المستخدم وكلمة السر (أي مستخدم يدخل بصلاحياته). على السيرفر بالخلفية بلا وضع
        الخدمة: تُقفل الواجهة وتبقى الأعمال الآلية شغّالة."""
        if confirm and QMessageBox.question(self, T("تسجيل الخروج"), T("تسجيل الخروج من حسابك؟")) != QMessageBox.Yes:
            return
        try:
            self.repo.audit(self.user.get("username", ""), "تسجيل الخروج")
        except Exception:
            pass
        if getattr(self, "_bg_mode", False) and not getattr(self, "automation_off", False) and self.net_role == "main":
            import time
            self._in_tray, self._bg_locked, self._hidden_at = True, True, time.time(); self.hide(); return
        self.restart_app()

    def _exit_program(self):
        if getattr(self, "_bg_mode", False):
            return self.quit_for_real()
        self.close()

    def quit_for_real(self):
        if QMessageBox.question(None, T("إيقاف السيرفر"), T("سيتوقف السيرفر: سحب البصمات التلقائي وتيليجرام وخادم الجوال.\n"
                                                         "الأجهزة الفرعية تبقى تعمل على قاعدة البيانات. هل تريد الخروج نهائياً؟")) != QMessageBox.Yes:
            return
        self._exit_ok = True; self._in_tray = False
        self.close()

    def _idle_check(self):
        import time
        if getattr(self, "_in_tray", False) or not self.isVisible():     # نافذة مسكّرة/مخفية ما في شي نقفله
            return
        if not self.idle_min or self._locked or time.time() - self._idle_at < self.idle_min * 60:
            return
        if getattr(self, "_bg_mode", False):                      # السيرفر: القفل = إخفاء للأيقونة، والفتح بكلمة السر
            self._in_tray, self._bg_locked, self._hidden_at = True, True, time.time(); self.hide(); return
        self._locked = True
        self.hide()
        ld = LoginDialog(self.repo.db, False, lock_user=self.user["username"])
        if ld.exec() == QDialog.Accepted:
            self._idle_at = time.time(); self._locked = False; self.show()
        else:
            self._closing_restore = True; self._locked = False; self.close()

    def closeEvent(self, e):
        if (getattr(self, "_bg_mode", False) and not getattr(self, "_exit_ok", False) and not getattr(self, "_closing_restore", False)
                and not getattr(self, "_backup_done", False)):
            import time                                             # 100.15.0: ✕ على السيرفر = إخفاء، البرنامج يبقى شغّالاً
            e.ignore(); self.hide(); self._in_tray, self._hidden_at = True, time.time(); self.tray.note_hidden(); return
        if (not getattr(self, "_backup_done", False) and not getattr(self, "_exit_ok", False) and not getattr(self, "_closing_restore", False) and self.isVisible()
                and self.repo.setting("confirm_exit", "1") != "0" and not os.environ.get("AUREX_NO_CONFIRM")):
            choice = ExitDialog(self).ask()
            if choice == "logout":
                e.ignore(); QTimer.singleShot(0, lambda: self.logout(confirm=False)); return
            if choice != "close":
                e.ignore(); return
            self._exit_ok = True
        try:
            self.close_cameras()                        # 100.42.0: ولا بث بيضل بعد الإغلاق
        except Exception:
            pass
        try:
            if self.mobile:
                self.mobile.stop(); self.mobile = None
            self.stop_iphone()
        except Exception:
            pass
        need_backup = (not getattr(self, "_closing_restore", False) and not getattr(self, "_backup_done", False)
                       and getattr(self, "net_role", "single") != "branch" and self.repo.setting("auto_backup", "1") == "1")
        if need_backup:
            # النسخ الاحتياطي عند الإغلاق كان يصير بشكل متزامن (synchronous) على نفس خيط الواجهة، فيوقف
            # حلقة أحداث Qt بالكامل لحد ما ينتهي — ولقاعدة بيانات فيها مئات الموظفين وسجلات حضور كتيرة، هاد
            # ممكن ياخذ عدة ثواني، فويندوز يعتبر البرنامج "متوقف عن الاستجابة" (النافذة البيضاء/الرسالة
            # المعروفة) رغم إنه فعلياً شغال وعم يخلّص. تشغيله بخيط QThread منفصل بيخلي حلقة الأحداث تستمر
            # تستقبل وتعالج رسائل ويندوز طول فترة النسخ، فما تظهر هاي الرسالة إطلاقاً.
            e.ignore()
            self._start_closing_backup()
            return
        if getattr(self, "_bg_mode", False):
            bgmode.keep_awake(False)
            try:
                self.tray.remove()
            except Exception:
                pass
            QTimer.singleShot(0, QApplication.instance().quit)
        super().closeEvent(e)

    def _start_closing_backup(self):
        if getattr(self, "_backup_thread", None) and self._backup_thread.isRunning():
            return
        self.setEnabled(False)

        class _BackupThread(QThread):
            failed = Signal(str)

            def __init__(self, repo):
                super().__init__()
                self.repo = repo

            def run(self):
                try:
                    backup.auto_backup(self.repo, keep=int(self.repo.num_setting("backup_keep", 10)))
                except Exception as ex:
                    self.failed.emit(str(ex))

        errors = []

        def finished():
            self.setEnabled(True)
            if errors and QMessageBox.question(self, "النسخ الاحتياطي", "تعذّر النسخ الاحتياطي:\n%s\n\nهل تريد الإغلاق بدون نسخة؟" % errors[0][:300]) != QMessageBox.Yes:
                self.apply_mobile()
                return
            self._backup_done = True
            self.close()

        self._backup_thread = _BackupThread(self.repo)
        self._backup_thread.failed.connect(errors.append)
        self._backup_thread.finished.connect(finished)
        self._backup_thread.start()

    def page(self, key):
        return self.pages[key]

    # حالات الحضور بالشاشة الرئيسية (100.11.0 — تصميم «ملكي ذهبي»): رقم لكل حالة، والضغط يفتح القائمة.
    STATUS = (("in", "الموجودون الآن", "داخل الدوام حالياً", "present", "#16A34A"),
              ("left", "غادروا", "بصموا خروج اليوم", "checkout", "#4F46E5"),
              ("late", "تأخروا", "بعد بداية الوردية", "late", "#D97706"),
              ("absent", "لم يبصموا", "بدون أي بصمة اليوم", "pending", "#E11D48"),
              ("leave", "في إجازة", "إجازات معتمدة", "leaveday", "#0284C7"),
              ("errand", "في مهمة عمل", "خارج المكتب الآن", "cycle", "#0D9488"))

    def _home_page(self):
        """الشاشة الرئيسية بتصميم «ملكي ذهبي» (100.11.0، اختيار المستخدم): لافتة متدرّجة متحركة، ثم صف
        أيقونات حالة بالأرقام (الموجودون الآن، غادروا، تأخروا، لم يبصموا، إجازة، مهمة عمل) — الضغط على أي
        حالة يفتح أسماء الموظفين فيها بالضبط — ثم كل الأقسام بمجموعاتها في شبكة من ثلاثة أعمدة."""
        inner = QWidget(); v = QVBoxLayout(inner); v.setSpacing(8); v.setContentsMargins(0, 0, 6, 0)
        # لوحة الإحصائيات القديمة تبقى (مخفية) لأن «تقرير اليوم PDF» واختبارات البرنامج تعتمد عليها.
        self.dash = pages.DashboardPage(self.repo, self.lc, compact=True, mini=True); self.dash.hide(); v.addWidget(self.dash)
        self.status_tiles = {}
        if self.can("reports"):
            # 100.14.0: شريط الحالات بنمط «Dock» الماك بالأعلى — أيقونات زجاجية فخمة والرقم كاملاً بجانب كل حالة،
            # وبنهايته (بعد فاصل) الزرّان السريعان كأيقونتين.
            DockItem.LIGHT = True                                     # 100.50.1: شريط الأرقام بالرمادي الفضي، بالنص وأنحف
            self.dock = StatusDock()
            for key, title, hint, ic, col in self.STATUS:
                tile = DockItem(key, i18n.Ts(title), T(hint), ic, col); tile.clicked.connect(lambda _=False, k=key: self._status_dialog(k))
                self.dock.add(tile); self.status_tiles[key] = tile
            self.dock.separator()
            for key, text, ic, col, fn in ((("live", "الدوام المباشر", "shift", "#059669", lambda: self.open("liveboard")),) if self.can_sec("liveboard") else ()) + (
                                           ("best", "الأكثر التزاماً", "check", "#B45309", lambda: more.committed_dialog(self, self.repo).exec()),
                                           ("pdf", "تقرير اليوم", "print", "#1E3A8A", self._daily_pdf)):
                a = DockItem(key, T(text), "", ic, col, action=True); a.clicked.connect(lambda _=False, f=fn: f()); self.dock.add(a)
            self.dock.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            drow = QHBoxLayout(); drow.setContentsMargins(0, 0, 0, 0); drow.addStretch(1); drow.addWidget(self.dock, 0); drow.addStretch(1); v.addLayout(drow)
        # 100.28.0 — التصميم المعتمد رقم 1 (شكل D): شريط «تنبيهات ذكية» ثم أربع بطاقات (توقّع الغد، مناسبات اليوم،
        # مباشر من البوابات، مهامي اليوم). شبكة الأقسام القديمة أُزيلت من الرئيسية لأن كل الأقسام صارت بالشريط العائم بالأعلى.
        # 100.29.0 — مطابق للتصميم المعتمد (الصورة رقم 1): المناوبون الآن بعدّاد حي، نسبة الحضور، حضور الأسبوع، ثم بانتظار
        # قرارك، إجراءات سريعة، الأمان والشبكة، أجهزة البصمة (عدّاد السحب التالي + سحب الآن).
        # 100.31.0 — التصميم المعتمد الأخير: شريط تنبيهات، «المداومون الآن» لوحة كحلية تتقلّب تلقائياً، الجوالات المتصلة برادار.
        self.homebody = hb = homecards.HomeBody2(_oz_pixmap()); hb.win = self; v.addWidget(hb, 1)
        hb.shortcuts.set_items(homeboards_home(self.boards)); hb.shortcuts.activated.connect(self.run_shortcut)
        QTimer.singleShot(0, self.apply_ui_prefs); QTimer.singleShot(0, self._bind_shortcut_keys)
        hb.duty.view_changed.connect(self._duty_view_saved)
        hb.duty.open_board.connect(lambda: self._home_open("liveboard"))
        hb.duty.emp_clicked.connect(self._duty_emp)                          # 100.41.0: كبسة على أي موظف = بطاقته الكاملة
        hb.duty.camera_clicked.connect(self.open_cameras)                    # 100.42.0: زر «مباشر» برأس القسم
        hb.duty.set_photo_source(lambda: {e["id"]: e.get("photo_b64") for e in self.repo.employees()} if self.can("employees") else {})
        hb.open_section.connect(self._home_open)
        for c in (hb.pending, hb.security, hb.devices):
            c.open_section.connect(self._home_open)
        hb.devices.pull_now.connect(self._pull_now); hb.quick.action.connect(self._quick_action)
        self._feed_busy = False
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(inner); sc.setStyleSheet("QScrollArea{background:transparent;border:none}"); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.setProperty("no_scrollfx", True)                # 100.31.0: على مقاس الشاشة بلا تمرير
        sc.viewport().setAutoFillBackground(False); inner.setAutoFillBackground(False); inner.setStyleSheet("QWidget#__x{}")
        self.home_scroll = sc; self.home_inner = inner
        # 100.41.0: لوحات أخرى (المالية، الدوام…) بنفس مكان الرئيسية، ومعرض الأدوات يظهر بجانبها أثناء التعديل
        page = QWidget(); box = self.home_page_box = QHBoxLayout(page); box.setContentsMargins(0, 0, 0, 0); box.setSpacing(12)
        # 100.50.1: الشريط الجانبي للخيارات الأساسية (أيقونة تحت أيقونة) — كل زر بيمرّ على نفس فحص الصلاحيات تبع الاختصارات
        self.home_rail = homecards.QuickRail(self._rail_allowed); self.home_rail.activated.connect(self.run_shortcut)
        box.addWidget(self.home_rail, 0)
        self.home_stack = QStackedWidget(); self.home_stack.addWidget(sc); box.addWidget(self.home_stack, 1)
        self._board_views, self._home_editor = {}, None
        return page

    def _fit_greet(self):
        """5.0.2: إذا لم تتسع التحية كاملة (خطوط ويندوز أعرض) يظهر الاسم وحده والتحية كاملة بالتلميح."""
        g = getattr(self, "greet", None)
        if g is None:
            return
        try:
            g.setText(self._greet_full)
            lay = g.parentWidget().layout() if g.parentWidget() else None
            if lay is not None:
                lay.activate()
            if g.fontMetrics().horizontalAdvance(self._greet_full) > g.contentsRect().width():
                g.setText(self._greet_short); g.setToolTip(self._greet_full)
            else:
                g.setToolTip("")
        except RuntimeError:
            pass

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "_lock", None) is not None and self._lock.isVisible():
            self._lock.setGeometry(self.rect())
        ck = getattr(self, "clock", None)                         # 100.29.0: بالنوافذ الضيقة يختفي التاريخ من كبسولة الساعة
        if ck is not None and hasattr(ck, "compact"):
            ck.compact(self.width() < 1480)
        av = getattr(self, "avatar_btn", None)                    # 101.x: بالنوافذ الضيقة البطاقة صورة فقط كي تظهر التحية كاملة
        if av is not None and hasattr(av, "compact"):
            av.compact(self.width() < 1300)
            cc = getattr(self, "_clock_center", None)
            if cc is not None:
                cc.place()
        self._fit_home()
        if getattr(self, "greet", None) is not None:
            QTimer.singleShot(0, self._fit_greet)
        if getattr(self, "_home_editor", None) is not None:
            self._home_editor.place()

    def _fit_home(self):
        """100.31.0: الرئيسية تأخذ مقاس الشاشة تلقائياً — لا تمرير لأعلى أو لأسفل."""
        hb, sc = getattr(self, "homebody", None), getattr(self, "home_scroll", None)
        if hb is None or sc is None:
            return
        dock = getattr(self, "dock", None)
        used = (dock.sizeHint().height() + 8) if dock is not None and dock.isVisible() else 0
        hb.fit(sc.viewport().height() - used)

    def _status_data(self):
        """قوائم حالات اليوم: من ملخص اليوم (نفس مصدر لوحة المدير على الجوال) + المشاوير المفتوحة الآن."""
        from datetime import datetime
        from .. import dashdata, errands
        s = dashdata.today_summary(self.repo)
        now = datetime.now()

        def since(hm):
            try:
                h, m = map(int, hm[:5].split(":")); mins = now.hour * 60 + now.minute - (h * 60 + m)
                return T("داخل منذ %d:%02d") % (mins // 60, mins % 60) if mins >= 0 else ""
            except (ValueError, AttributeError):
                return ""
        row = lambda x, note: (x["name"], x["code"], x["dept"], x["first"] or "—", note)
        data = {"in": [row(x, since(x["first"])) for x in s["present"] if not x["last"]],
                "left": [row(x, T("خرج %s") % x["last"]) for x in s["present"] if x["last"]],
                "late": [row(x, T("متأخر %d د") % x["late"]) for x in s["late"]],
                "absent": [row(x, T("غائب")) for x in s["absent"]] + [row(x, T("لم يبصم بعد")) for x in s["waiting"]],
                "leave": [row(x, T("إجازة")) for x in s["leave"]]}
        try:
            data["errand"] = [(e["emp"], "", e.get("place") or "", e.get("out") or "—", "%s %s" % (e.get("kind_label") or "", e.get("expected") or "")) for e in errands.board(self.repo)["out"]]
        except Exception:
            data["errand"] = []
        return data

    def _refresh_status(self, wait=False):
        """100.27.0: حساب حالات اليوم في خيط خلفي — مع آلاف الموظفين كان يجمّد الواجهة لحظة فتح الرئيسية.
        wait=True (عند فتح قائمة حالة) يحسب مباشرة لأن القائمة تحتاج النتيجة فوراً."""
        if not getattr(self, "status_tiles", None):
            return

        def show(res, err):
            self._status_busy = False
            if err or res is None:
                return
            self._status_cache = res
            for k, tile in self.status_tiles.items():
                tile.set_value(len(res.get(k, [])))
        if wait:
            try:
                return show(self._status_data(), None)
            except Exception as e:
                return show(None, e)
        if getattr(self, "_status_busy", False):
            return
        self._status_busy = True
        pages.run_bg(self, self._status_data, show)

    def _status_dialog(self, key):
        """قائمة الموظفين بالحالة المضغوطة — بنفس تصميم اللافتة الملكية.
        100.37.1: الحساب بخيط خلفي ثم تُفتح القائمة (كان wait=True يجمّد الواجهة لحظة الضغط مع آلاف الموظفين أو سيرفر بطيء)."""
        if getattr(self, "_sd_busy", False):
            return
        self._sd_busy = True

        def done(res, err):
            self._sd_busy = False
            if not err and res is not None:
                self._status_cache = res
                for k, tile in getattr(self, "status_tiles", {}).items():
                    tile.set_value(len(res.get(k, [])))
            self._status_dialog_show(key)                  # لو فشل الحساب: آخر نتيجة محفوظة (نفس السلوك القديم)
        pages.run_bg(self, self._status_data, done)

    def _status_dialog_show(self, key):
        from PySide6.QtWidgets import QAbstractItemView, QTableWidget, QTableWidgetItem, QHeaderView
        meta = next(x for x in self.STATUS if x[0] == key); rows = getattr(self, "_status_cache", {}).get(key, [])
        d = QDialog(self); d.setObjectName("statusdlg"); d.setWindowTitle(T(meta[1])); d.resize(720, 520)
        v = QVBoxLayout(d); v.setContentsMargins(14, 14, 14, 14); v.setSpacing(10)
        hd = QFrame(); hd.setObjectName("statushead"); hd.setStyleSheet("QFrame#statushead{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0F172A,stop:.6 #1E3A8A,stop:1 %s);border-radius:16px}" % meta[4])
        hh = QHBoxLayout(hd); hh.setContentsMargins(16, 10, 16, 10)
        ic = QLabel(); ic.setPixmap(theme.badge(meta[3], meta[4], meta[4], 40).pixmap(40, 40)); hh.addWidget(ic)
        tl = QVBoxLayout(); a = QLabel("%s  %d" % (T(meta[1]), len(rows))); a.setStyleSheet("font-size:19px;font-weight:900"); tl.addWidget(a)
        b = QLabel(T(meta[2]) + " · " + __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M")); b.setStyleSheet("font-size:12px;color:rgba(255,255,255,.85)"); tl.addWidget(b)
        hh.addLayout(tl, 1); v.addWidget(hd)
        tb = QTableWidget(len(rows), 5); tb.setHorizontalHeaderLabels([T("الموظف"), T("الرقم"), T("القسم"), T("الوقت"), T("ملاحظة")])
        tb.setEditTriggers(QAbstractItemView.NoEditTriggers); tb.setSelectionBehavior(QAbstractItemView.SelectRows); tb.verticalHeader().hide(); tb.setAlternatingRowColors(True)
        tb.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); tb.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        for i, r in enumerate(rows):
            for j, val in enumerate(r):
                it = QTableWidgetItem(str(val)); it.setTextAlignment(Qt.AlignCenter if j else (Qt.AlignVCenter | Qt.AlignRight))
                if j == 4:
                    it.setForeground(QColor(meta[4]))
                tb.setItem(i, j, it)
        tb.resizeColumnToContents(0); tb.setColumnWidth(0, max(170, tb.columnWidth(0) + 24))
        if not rows:
            tb.setRowCount(1); it = QTableWidgetItem(T("لا يوجد أحد بهذه الحالة الآن")); it.setTextAlignment(Qt.AlignCenter); tb.setItem(0, 0, it); tb.setSpan(0, 0, 1, 5)
        v.addWidget(tb, 1)
        bl = QHBoxLayout()
        target = {"in": "attsearch", "left": "attsearch", "late": "followup", "absent": "followup", "leave": "leaves", "errand": "appctl"}[key]
        if self.can_sec(target):
            go = QPushButton(T("فتح %s") % T(SECTIONS[target][0])); go.setObjectName("primary"); go.clicked.connect(lambda: (d.accept(), self.open(target))); bl.addWidget(go)
        bl.addStretch(); cl = QPushButton(T("إغلاق")); cl.clicked.connect(d.reject); bl.addWidget(cl); v.addLayout(bl)
        d.exec()

    def _refresh_alerts(self, force=False):
        """100.29.0: يحدّث جسم الرئيسية في خيط خلفي — homefeed.collect (الأسبوع، بانتظار قرارك، الأمان، الأجهزة) ثم
        liveboard.snapshot (المناوبون الآن ونسبة الحضور). الرجوع للرئيسية خلال دقيقة لا يعيد الاستعلامات (أسرع على الشبكة)."""
        import time
        if not hasattr(self, "homebody") or self._feed_busy:
            return
        if not force and time.time() - getattr(self, "_feed_at", 0) < 60:
            return
        from .. import homefeed, liveboard
        self._feed_busy = True; self._feed_at = time.time(); hb = self.homebody

        def done(res, err):
            self._feed_busy = False
            if err or not res:
                return
            feed, items, cams = res
            can = lambda k: k in SECTIONS and self.can_sec(k)
            over = sum(1 for i in items if i.get("month_over"))
            pend = list(feed["pending"])
            if over:
                pend.insert(3, {"icon": "timer", "title": "تجاوزوا الساعات الشهرية", "sub": "مستحق لهم إضافي", "value": over, "target": "liveboard"})
            hb.fill_all(feed, items, pend, can, getattr(self, "_health_alerts", []))
            hb.duty.set_cameras(cams)
            rail = getattr(self, "home_rail", None)                       # 100.50.1: شارات الشريط الجانبي
            if rail is not None:
                cnt = {r.get("target"): int(r.get("value") or 0) for r in pend if r.get("target") in ("leaves", "loans") and not r.get("chip")}
                devs = (feed.get("devices") or {}).get("devices") or []
                rail.set_counts(cnt.get("leaves", 0), cnt.get("loans", 0), any(not d.get("online") for d in devs))
            self._feed_boards()
        user = self.user if hasattr(self.user, "get") else {}

        def work():
            from .. import cameras
            out = (homefeed.collect(self.repo), liveboard.snapshot(self.repo, period="month") if self.can("reports") else [])
            try:                                                # 100.42.0: أزرار الكاميرات — بس لمين مسموح له (فحص منفذ خفيف)
                cam = cameras.dept_summary(self.repo, user) if cameras.can_view(user) else {}
            except Exception:
                cam = {}
            return out + (cam,)
        pages.run_bg(self, work, done)

    def _pull_now(self):
        """زر «سحب الآن» بالرئيسية: نفس السحب اليدوي من كل الأجهزة (بالخلفية)، ثم تحديث كل البرنامج."""
        from .. import automation
        if not self.can_sec("devices"):
            return pages.say(self, "ليس لديك صلاحية أجهزة البصمة.", True, "صلاحيات")
        hb = self.homebody; hb.devices.busy(True)

        def done(res, err):
            hb.devices.busy(False)
            if err:
                return pages.say(self, "%s" % err, True, "السحب")
            bad = [n for n, ok, _m in (res or []) if not ok]
            self.foot_msg.setText((T("تعذّر السحب من: %s") % "، ".join(bad)) if bad else "")
            self.data_changed()
        pages.run_bg(self, lambda: automation.sync_all(self.repo, self.lc.limits()[0]), done)

    def _rail_allowed(self, action):
        """100.50.1: زر الشريط الجانبي بيظهر بس لمين عنده صلاحيته (نفس قواعد run_shortcut)."""
        kind, _, k = str(action).partition(":")
        if kind == "page":
            return k in SECTIONS and self.can_sec(k)
        if kind == "report":
            return self.can("reports")
        need = self.SC_OPS_PERM.get(k)
        return not need or all(self.can(x) if "." in x else self.can_sec(x) for x in need)

    def _quick_action(self, key):
        if key == "new_emp":
            if self.can_sec("employees"):
                self.open("employees"); QTimer.singleShot(0, self.pages["employees"].on_add)
        elif key == "payroll":
            self._home_open("payroll")
        elif key == "pdf":
            self._daily_pdf()
        elif key == "phone":
            self._home_open("emplink")

    def _home_open(self, key):
        """فتح ما تشير إليه بطاقات الرئيسية (مع احترام الصلاحيات)."""
        if key == "loans" and self.can_sec("loans"):
            return self._loan_requests()
        if key == "holidays" and self.can_sec("shifts"):              # 100.50.1: «التقويم» ببطاقة العطل القادمة
            from .pages import HolidaysDialog
            HolidaysDialog(self.repo).exec(); return self._refresh_alerts(force=True)
        if key in SECTIONS and self.can_sec(key):
            self.open(key)

    def open_cameras(self, dept):
        """100.42.0: نافذة البث المباشر لكاميرات القسم (الصلاحية بتنفحص كمان بطبقة البيانات)."""
        from .. import cameras
        from . import camlive
        if not cameras.can_view(self.user if hasattr(self.user, "get") else None):
            return
        return camlive.open_dept(self, self.repo, self.user, dept)

    def close_cameras(self):
        """يسكّر كل نوافذ البث (قفل الشاشة، تسجيل الخروج، إغلاق البرنامج) — ما بيضل ولا بث."""
        from . import camlive
        for w in list(camlive.OPEN):
            w.close()

    def hideEvent(self, e):
        if not e.spontaneous():                         # 100.42.0: قفل/إخفاء من البرنامج (مش تصغير) = سكّر الكاميرات
            self.close_cameras()
        super().hideEvent(e)

    def _duty_emp(self, item):
        """100.41.0: كبسة على موظف بلوحة «المداومون الآن»: بطاقته الكاملة (أو ملفه مباشرة حسب الإعداد)."""
        opts = (getattr(self, "ui_prefs", None) or {}).get("duty") or {}
        if opts.get("click") == "file":
            return self.duty_action("file", item)
        from . import dutydetail
        d = dutydetail.open_for(self, self.repo, item, self.can)
        self._duty_dlg = d; d.exec()

    def duty_action(self, key, item):
        """أزرار بطاقة الموظف: ملفه، بصماته اليوم، تقرير الشهر، تعديل — كل وحدة بصلاحيتها."""
        code = str(item.get("code") or "")
        if key == "file" and self.can_sec("employees"):
            self.open("employees"); ep = self.pages.get("employees")
            if ep is not None and hasattr(ep, "q"):
                ep.q.setText(code)
        elif key in ("punches", "month") and self.can_sec("attsearch"):
            self.open("attsearch"); pg = self.pages.get("attsearch")
            if pg is not None and hasattr(pg, "search"):
                from datetime import date
                from PySide6.QtCore import QDate
                t = date.today(); a = t if key == "punches" else t.replace(day=1)
                pg.d1.setDate(QDate(a.year, a.month, a.day)); pg.d2.setDate(QDate(t.year, t.month, t.day)); pg.search.setText(code)
        elif key == "edit" and self.can("employees.edit"):
            e = self.repo.employee(item.get("id"))
            if e is not None and pages.EmployeeDialog(self.repo, e, self.can("employees.salary"), self.can("employees.sensitive"),
                                                      self.can("employees.hours"), self.can("devices.ops")).exec() == QDialog.Accepted:
                self.repo.audit(self.user["username"], "تعديل الموظف %s" % e.get("code"))

    # ---------------------------------------------------------- 100.41.0: لوحات الرئيسية، أيقونات الاختصار، وضع التعديل
    def board_view(self, bid):
        """اللوحة الحرّة (تُبنى أول مرة تُفتح)."""
        from .. import homeboards
        from .homeboard import BoardView
        v = self._board_views.get(bid)
        b = homeboards.board(self.boards, bid)
        if v is None and b is not None:
            v = BoardView(self, b); v.shortcut.connect(self.run_shortcut)
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(v); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            sc.setStyleSheet("QScrollArea{background:transparent;border:none}"); sc.viewport().setAutoFillBackground(False); sc.setProperty("no_scrollfx", True)
            self.home_stack.addWidget(sc); self._board_views[bid] = v; v._scroll = sc
        return v

    def switch_board(self, bid):
        from .. import homeboards
        if getattr(self, "_home_editor", None) is not None:
            return self.board_tabs.rebuild()
        if self.cur != "home":
            self.open("home")
        if homeboards.board(self.boards, bid) is None:
            bid = "home"
        self.boards["active"] = bid
        if bid == "home":
            self.home_stack.setCurrentIndex(0); QTimer.singleShot(0, self._fit_home)
        else:
            v = self.board_view(bid); self.home_stack.setCurrentWidget(v._scroll); self._feed_boards()
        self.board_tabs.rebuild()

    def refresh_boards(self, rebuild=False):
        """بعد حفظ/إلغاء التعديل: أيقونات الرئيسية واللوحات واختصارات الكيبورد من آخر نسخة محفوظة."""
        from .. import homeboards
        self.homebody.shortcuts.set_items(homeboards_home(self.boards), False); self._fit_home()
        for bid in list(self._board_views):
            v = self._board_views[bid]; b = homeboards.board(self.boards, bid)
            if b is None or rebuild:
                self.home_stack.removeWidget(v._scroll); v._scroll.setParent(None); v._scroll.deleteLater(); self._board_views.pop(bid)
            else:
                v.rebuild(b); v.set_editing(False)
        self._bind_shortcut_keys(); self.switch_board(self.boards.get("active", "home"))

    def _feed_boards(self):
        from .. import homeboards
        data = getattr(self.homebody, "_data", None)
        if not data:
            return
        bid = self.boards.get("active", "home")
        if bid != "home" and bid in self._board_views:
            self._board_views[bid].feed(data[1], data[0], homeboards.badge_counts(data[0], data[1]))

    def open_home_editor(self):
        from .. import homeboards, uiprefs
        from . import homeedit
        if not uiprefs.can_any(self.repo, self.user):
            return pages.say(self, "لم يسمح لك المدير بتخصيص الواجهة، يمكنك طلب ذلك منه.", True, "تخصيص الواجهة")
        b = homeboards.active(self.boards)
        if b.get("locked") and not uiprefs.is_admin(self.user):
            return pages.say(self, "هذه اللوحة جهّزها المدير لدورك، للعرض فقط.", True, "تعديل الشاشة")
        if getattr(self, "_customizer", None) is not None:
            self._customizer.cancel()
        if self.cur != "home":
            self.open("home")
        if self._home_editor is None:
            self._home_editor = homeedit.HomeEditor(self)
        return self._home_editor

    def new_board(self, preset, name):
        from .. import homeboards
        nm, ok = QInputDialog.getText(self, T("لوحة جديدة"), T("اسم اللوحة:"), text=name)
        if not ok or not nm.strip():
            return
        b = homeboards.add_board(self.boards, nm.strip(), preset)
        if b is None:
            return pages.say(self, T("الحد %d لوحات، احذف لوحة أولاً.") % homeboards.MAX_BOARDS, True, "لوحة جديدة")
        self.boards["active"] = b["id"]; homeboards.save(self.repo, self.user, self.boards)
        self.boards = homeboards.load(self.repo, self.user); self.switch_board(b["id"])
        if preset == "blank":
            self.open_home_editor()

    def rename_board(self, bid):
        from .. import homeboards
        b = homeboards.board(self.boards, bid)
        nm, ok = QInputDialog.getText(self, T("تغيير الاسم"), T("اسم اللوحة:"), text=T(b["name"]) if b else "")
        if ok and nm.strip():
            homeboards.rename_board(self.boards, bid, nm); homeboards.save(self.repo, self.user, self.boards); self.board_tabs.rebuild()

    def delete_board(self, bid):
        from .. import homeboards
        if not pages.ask(self, T("حذف هذه اللوحة؟ (لا تتأثر الرئيسية)")):
            return
        homeboards.remove_board(self.boards, bid); homeboards.save(self.repo, self.user, self.boards); self.refresh_boards(rebuild=True)

    def publish_board(self, bid):
        """المدير: نسخة مقفلة من اللوحة لكل مستخدمي دور معيّن."""
        from .. import homeboards, uiprefs
        from .homeedit import role_choices
        if not uiprefs.is_admin(self.user):
            return pages.say(self, "نشر اللوحات المقفلة لمدير النظام فقط.", True, "صلاحيات")
        roles = role_choices(); names = [T(t) for _k, t in roles]
        nm, ok = QInputDialog.getItem(self, T("نشر لوحة مقفلة"), T("الدور الذي تظهر له اللوحة (للعرض فقط):"), names, 0, False)
        if ok and nm in names and homeboards.set_role_board(self.repo, roles[names.index(nm)][0], homeboards.board(self.boards, bid)):
            self.repo.audit(self.user.get("username", ""), "نشر لوحة رئيسية مقفلة للدور %s: %s" % (roles[names.index(nm)][0], (homeboards.board(self.boards, bid) or {}).get("name", "")))
            pages.say(self, T("تم النشر: تظهر لكل مستخدمي الدور مقفلة."), False, "نشر لوحة مقفلة")

    def unpublish_board(self, bid):
        from .. import homeboards, uiprefs
        if not uiprefs.is_admin(self.user):
            return pages.say(self, "نشر اللوحات المقفلة لمدير النظام فقط.", True, "صلاحيات")
        b = homeboards.board(self.boards, bid)
        if b and b.get("locked"):
            homeboards.drop_role_board(self.repo, b.get("role"), b["name"])
            self.repo.audit(self.user.get("username", ""), "إلغاء نشر لوحة رئيسية مقفلة للدور %s: %s" % (b.get("role"), b["name"]))   # 100.41.0: زي النشر
            self.boards = homeboards.load(self.repo, self.user); self.refresh_boards(rebuild=True)

    SC_ICON = {"emp": "users", "money": "money", "leave": "leave", "wallet": "wallet", "chart": "chart", "shift": "timer", "finger": "finger",
               "device": "finger", "db": "db", "list": "report", "check": "check", "settings": "settings", "shield": "shield", "phone": "phone",
               "cal": "cal", "lock": "lock", "dept": "building", "print": "report", "key": "lock", "gift": "gift", "telegram": "bell"}
    SC_OPS_PERM = {"pull": ("devices", "devices.ops"), "new_emp": ("employees", "employees.add"), "loan_req": ("loans",)}
    SC_OPS_ICON = {"act:pull": "clockin", "act:new_emp": "useradd", "act:loan_req": "bank", "act:search": "search", "act:lock": "lock", "act:customize": "settings"}

    def shortcut_actions(self):
        """ما تقدر تفعله أيقونة الاختصار لهذا المستخدم: [(المفتاح، الاسم، الأيقونة)] — صفحات وتقارير وعمليات مسموحة فقط."""
        from .. import homeboards
        out = []
        for k, t, need in homeboards.OPS:
            ops = self.SC_OPS_PERM.get(k.partition(":")[2], (need,) if need else ())
            if all(self.can(x) if "." in x else self.can_sec(x) for x in ops):
                out.append((k, T("عملية: %s") % T(t), self.SC_OPS_ICON.get(k, "star")))
        if self.can("reports"):
            out += [(k, T("تقرير: %s") % T(t), "report") for k, t, _ic in homeboards.REPORTS if k != "report:daily" or self.can("export")]
        for key, sec in SECTIONS.items():
            if key in self.index and self.can_sec(key):
                out.append(("page:" + key, T("صفحة: %s") % T(sec[0]), self.SC_ICON.get(sec[1], "star")))
        return out

    def run_shortcut(self, spec):
        """تنفيذ أيقونة اختصار (من الشاشة أو من اختصار الكيبورد) — مع فحص الصلاحية."""
        a = str((spec or {}).get("action") or ""); kind, _, k = a.partition(":")
        if kind == "page":
            if k in SECTIONS and self.can_sec(k):
                return self._home_open(k)
            return pages.say(self, "ليس لديك صلاحية لهذا القسم.", True, "صلاحيات")
        if kind == "report":
            if k == "daily":
                return self._daily_pdf()
            if not self.can("reports"):
                return pages.say(self, "ليس لديك صلاحية التقارير.", True, "صلاحيات")
            if k == "committed":
                return more.committed_dialog(self, self.repo).exec()
            if k.startswith("status_"):
                return self._status_dialog(k[7:])
        if kind == "act":
            # مراجعة أمنية 100.41.0: نفس صلاحيات الزر الأصلي — الأيقونة ممكن تيجي من لوحة دور جهّزها المدير أو اختصار كيبورد
            need = self.SC_OPS_PERM.get(k)
            if need and not all(self.can(x) if "." in x else self.can_sec(x) for x in need):
                return pages.say(self, "ليس لديك صلاحية لهذا الإجراء.", True, "صلاحيات")
            if k == "pull":
                return self._pull_now()
            if k == "new_emp":
                return self._quick_action("new_emp")
            if k == "loan_req":
                return self._home_open("loans")
            if k == "search" and getattr(self, "gsearch", None) is not None:
                return self.gsearch.setFocus()
            if k == "lock":
                return self.lock_now()
            if k == "customize":
                return self.open_home_editor()

    def _bind_shortcut_keys(self):
        """اختصارات الكيبورد لأيقونات كل اللوحات (Ctrl+رقم / Ctrl+Shift+رقم)."""
        from PySide6.QtGui import QKeySequence, QShortcut
        for sc in getattr(self, "_sc_keys", []):
            sc.setEnabled(False); sc.setParent(None); sc.deleteLater()
        self._sc_keys = []; seen = set()
        for b in self.boards.get("boards", []):
            for c in b.get("shortcuts", []):
                if c.get("key") and c["key"] not in seen:
                    seen.add(c["key"]); q = QShortcut(QKeySequence(c["key"]), self); q.activated.connect(lambda s=dict(c): self.run_shortcut(s)); self._sc_keys.append(q)

    def can_approve(self, section):
        return self.can_sec(section) and perms.act_ok(self.granted, section, "approve")

    def approve_ot(self, rid):
        """زر «اعتماد» السريع على أداة الإضافي."""
        from .. import homewidgets
        if not self.can_approve("overtime"):
            return pages.say(self, "ليس لديك صلاحية اعتماد الإضافي.", True, "صلاحيات")

        def done(res, err):
            if err:
                return pages.say(self, "%s" % err, True, "اعتماد الإضافي")
            for c in list(self.homebody.custom.values()) + [c for v in self._board_views.values() for c in v.cards.values()]:
                if getattr(c, "spec", {}).get("wkey") == "ot_pending":
                    c.refresh(True)
        pages.run_bg(self, lambda: homewidgets.approve_ot(self.repo, rid, self.user.get("username", "")), done)

    def _loan_requests(self):
        def changed():
            self._refresh_alerts(); self.pages["loans"].refresh()
        more.loan_requests_dialog(self, self.repo, self.user["username"], changed, lambda: perms.act_ok(self.granted, "loans", "approve"), self.max_amount).exec()

    def _daily_pdf(self):
        if not self.can("export"):
            return pages.say(self, "ليس لديك صلاحية التصدير.", True, "صلاحيات")
        # 100.37.1: ما عاد نحدّث اللوحة المخفية هون — التقرير يُبنى من hrplus.daily_sheet_html مباشرة ولا يقرأ منها شي
        path, _ = QFileDialog.getSaveFileName(self, "تقرير اليوم", "daily_%s.pdf" % __import__("datetime").date.today().isoformat(), "PDF (*.pdf)")
        if path:
            try:
                pdf.write(path, hrplus.daily_sheet_html(self.repo), True)
            except OSError as ex:
                return pages.say(self, "تعذّر الحفظ: %s" % ex, True)
            self.repo.audit(self.user["username"], "تقرير اليوم PDF"); pages.say(self, "تم الحفظ:\n" + path)

    def open(self, key):
        """100.51.0: كل فتح صفحة بيتقاس — الأبطأ من perf.PAGE_MS بيتسجّل بمسجّل العمليات البطيئة."""
        import time as _t
        t0 = _t.perf_counter()
        try:
            return self._open(key)
        finally:
            try:
                from .. import perf
                perf.record("page", str(key), (_t.perf_counter() - t0) * 1000.0, gui=True, where="فتح صفحة: %s" % key)
            except Exception:
                pass

    def _open(self, key):
        if key != "home" and getattr(self, "_cloud_locked", False):
            return self.apply_cloud_state()
        host = REDIRECT.get(key)
        if host and host[0] in self.index and self.can_sec(host[0]) and self.can_sec(key):
            return self.open_in(host[0], host[1])                # 100.53.0: الصفحة صارت قسماً داخل صفحة إعدادات
        if key != "home" and not self.can_sec(key):
            return pages.say(self, "ليس لديك صلاحية لهذا القسم.", True, "صلاحيات")
        prev = getattr(self, "cur", "home")
        if key != "home" and getattr(self, "_home_editor", None) is not None:       # 100.41.0: الخروج من الرئيسية يلغي التعديل غير المحفوظ
            self._home_editor.cancel()
        if getattr(self, "board_tabs", None) is not None:
            self.board_tabs.setVisible(key == "home")
        if prev != key and not getattr(self, "_going_back", False):      # 100.39.0: سجل التنقّل لزر «رجوع»
            self._hist.append(prev); del self._hist[:-12]; self._fwd = []
        self.cur = key; self.bg.set_theme(key)
        if key != "home":
            from . import navroyal
            navroyal.count_use(self, key)                     # 100.35.0: «المفضلة» بالقائمة = الأكثر فتحاً
        if key == "home":
            QTimer.singleShot(0, self._fit_home)
        if key not in ("home",) and getattr(self, "_remember_last", False):
            try:
                self.repo.set_setting("last_page", key)
            except Exception:
                pass
        if hasattr(self, "nav_group_of"):
            self._show_group(self.nav_group_of.get(key, -1))
        fresh = key != "home" and not self.pages.built(key)
        if key != "home":
            self.pages[key]                                 # يبنيها إن لم تُبنَ بعد
        self.stack.setCurrentIndex(self.index[key])
        w = self.pages.get(key) or self.stack.currentWidget()
        if key != "home" and isinstance(w, pages.Page):
            try:
                from . import backnav, familytabs
                backnav.attach(self, w, T(SECTIONS[key][0]))
                if key in FAMILY_OF:
                    familytabs.attach(self, w, key, FAMILIES[FAMILY_OF[key]])
            except Exception:
                import logging
                logging.getLogger(__name__).exception("back button attach failed")
        if key == "home":
            # ما عاد تُخفى أبداً: تبقى ظاهرة بزاويتها دايماً، وتُعطَّل فقط لأنه أصلاً عالرئيسية.
            self.back.setEnabled(False); self.crumb.setText("AUREX HR PRO"); self._refresh_alerts()   # 100.28.0: اللوحة المخفية تُحدَّث عند الحاجة فقط (تقرير اليوم PDF)
            QTimer.singleShot(0, self._refresh_status)
        else:
            self.back.setEnabled(True); self.crumb.setText("  " + T(SECTIONS[key][0]))
        if hasattr(w, "refresh") and key != "home":
            # 100.39.1: صفحة انبنت هلق وبنّاؤها أصلاً بلّش التحميل الكامل بالخلفية (INIT_LOADS) — ما نعيده مرة ثانية
            # (تكلفة الرواتب كانت تحسب 12 شهر × كل الموظفين مرتين بأول فتح). النتيجة بتنعرض بعد ما الصلاحيات انضبطت.
            if fresh and getattr(w, "INIT_LOADS", False) and not pages.SYNC and getattr(w, "_ws", None):
                return
            w.refresh()

    def go_back(self):
        """الصفحة السابقة (أو الرئيسية إن لم يبقَ سجل). صفحة لم تعد متاحة تُتخطّى."""
        h = self._hist
        while h:
            key = h.pop()
            if key == self.cur or key not in self.index or (key != "home" and not self.can_sec(key)):
                continue
            self._fwd.append(self.cur)
            self._going_back = True
            try:
                self.open(key)
            finally:
                self._going_back = False
            return
        if self.cur != "home":
            self._going_back = True
            try:
                self.open("home")
            finally:
                self._going_back = False

    def _back_key(self):
        from PySide6.QtWidgets import QAbstractSpinBox, QComboBox, QLineEdit, QPlainTextEdit, QTextEdit
        fw = QApplication.focusWidget()
        if isinstance(fw, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)) or (isinstance(fw, QComboBox) and fw.isEditable()):
            return
        self.go_back()

    def go_forward(self):
        f = self._fwd
        if f:
            key = f.pop(); keep = list(f); self.open(key); self._fwd = keep

    def go_to(self, key):
        if key in self.index and key != self.cur:
            self.open(key)

    def mousePressEvent(self, e):                     # احتياط لو فلتر التطبيق مش مركّب (اختبارات)
        if e.button() == Qt.BackButton:
            return self.go_back()
        if e.button() == Qt.ForwardButton:
            return self.go_forward()
        super().mousePressEvent(e)

    def _paint_net(self, ok, ms=None):
        """زر الشبكة بالشريط العلوي = مؤشر اتصال مباشر (100.19.0): أخضر سريع، أصفر بطيء، أحمر منقطع، رمادي محلي + زمن الرد."""
        name = {"single": "محلي", "main": "سيرفر رئيسي", "branch": "فرعي"}.get(self.net_role, "")
        if self.net_role == "single":
            col, lvl = "#64748B", "ok"
        else:
            from .. import netwatch
            lvl = "ok" if ok is None else netwatch.level(ms if ms is not None else 0.0, ok)
            col = {"ok": "#059669", "slow": "#D97706", "down": "#DC2626"}[lvl]
        txt = "  ● " + T(name)
        if self.net_role != "single" and ok is False:
            txt += "  ·  " + T("منقطع")
        elif self.net_role != "single" and ms is not None:
            txt += "  ·  %s ms" % (("%.0f" % ms) if ms >= 10 else ("%.1f" % ms))
        self.netb.set_look(fg=col); self.netb.setAccessibleName(txt.strip())    # 100.29.0: أيقونة ملوّنة بالحالة (النص بالتلميح)
        tips = {"ok": "الاتصال بالسيرفر ممتاز", "slow": "الشبكة بطيئة الآن: افتح «فحص الشبكة وقاعدة SQL»", "down": "الاتصال بالسيرفر منقطع: يعيد الاتصال تلقائياً"}
        self.netb.setToolTip(txt.strip() + "\n" + (T("الشبكة والسيرفر: ") + T(tips.get(lvl, "")) if self.net_role != "single" else T("الشبكة والسيرفر: دور هذا الجهاز وحالة الاتصال")))

    def _run_ui_call(self, fn):
        """100.37.1: QTimer.singleShot من خيط threading عادي (بلا حلقة أحداث Qt) ما كان يشتغل أبداً — فطلب استرجاع
        كلمة السر ولون مؤشر الشبكة وعرض تحديث الفروع ما كانوا يظهروا. الخيوط الخلفية تبعت الدالة بإشارة ui_call
        (اتصال Queued تلقائياً) فتنفَّذ هون على خيط الواجهة."""
        try:
            fn()
        except Exception:
            pass

    def _pwreset_tick(self):
        """100.16.2: ينبّه مدير المستخدمين (على أي جهاز) عند وصول طلب استرجاع كلمة سر من شاشة دخول — مرة لكل طلب."""
        if not self.can("users") or getattr(self, "_pwr_busy", False):
            return
        import threading                                      # 100.21.1: قراءة الطلبات بالخلفية (لا تعليق لو السيرفر بطيء)
        self._pwr_busy = True

        def work():
            try:
                from .. import pwreset
                rows = pwreset.pending(self.repo.db)
            except Exception:
                rows = None
            self._pwr_busy = False
            if rows:
                self.ui_call.emit(lambda: self._pwreset_show(rows))      # 100.37.1: بدل singleShot من خيط عادي
        threading.Thread(target=work, daemon=True).start()

    def _pwreset_show(self, rows):
        new = [p for p in rows if (p["username"], p["asked"]) not in self._pwr_seen]
        if not new:
            return
        for p in new:
            self._pwr_seen.add((p["username"], p["asked"]))
        text = T("طلب استرجاع كلمة المرور") + ": " + "، ".join(p["username"] for p in new)
        tray = getattr(getattr(self, "tray", None), "tray", None)
        if tray is not None and not self.isVisible():
            tray.showMessage("AUREX HR PRO", text); return
        box = QMessageBox(QMessageBox.Information, T("طلب استرجاع كلمة المرور"), text + "\n\n" + T("افتح «المستخدمون والصلاحيات» ← «طلبات استرجاع كلمة المرور» لإصدار الكود."), QMessageBox.Ok, self)
        box.setModal(False); box.show(); self._pwr_box = box

    def _net_beat(self):
        """نبضة كل دقيقة: جدول الأجهزة المتصلة + مؤشر الاتصال المباشر + سجل جودة الشبكة (كل 5 دقائق) +
        اكتشاف السيرفر لو تغيّر عنوانه (فرعي) + تنبيهات تيليجرام والصيانة الليلية (رئيسي)."""
        import threading
        if self.repo.db.kind != "mssql":
            if self.net_role != "branch" and not self.automation_off:
                threading.Thread(target=self._maint_tick, daemon=True).start()
            return
        if getattr(self, "_beat_busy", False):
            return
        self._beat_busy = True
        from .. import netwatch

        def work():
            ok, sql = False, None
            try:
                ok = netsys.heartbeat(self.repo.db, self.net_role, self.user.get("username", ""), VERSION, site=netsys.site_name(CONN_FILE))
                if not ok and self.net_role == "branch":
                    self._net_fails = getattr(self, "_net_fails", 0) + 1
                    if self._net_fails >= 2 and getattr(self.repo, "master_key", None):
                        from .. import netdisc
                        new = netdisc.rediscover(CONN_FILE, self.repo.master_key)       # 100.19.0: السيرفر غيّر عنوانه
                        if new and self.repo.db.retarget(new):
                            self.repo.audit("network", "السيرفر غيّر عنوانه: الاتصال التلقائي بالعنوان الجديد %s" % new)
                            ok = netsys.heartbeat(self.repo.db, self.net_role, self.user.get("username", ""), VERSION, site=netsys.site_name(CONN_FILE))
                if ok:
                    self._net_fails = 0
                    host, port = netdiag.server_target(CONN_FILE) if self.net_role == "branch" else (None, None)
                    tcp, sql = netwatch.measure(self.repo.db, host, port)
                    self._beat_n = getattr(self, "_beat_n", 0) + 1
                    if self._beat_n == 1:
                        netwatch.ensure(self.repo.db)
                    if self._beat_n % netwatch.SAMPLE_MIN == 1:
                        netwatch.record(self.repo.db, netsys.hostname(), tcp, sql)
                if self.net_role == "main" and getattr(self, "_alerts", None):
                    self._alerts.beat(ok)
                    if ok:
                        self._alerts.check(self.repo.db)
                if ok and self.net_role == "main" and not self.automation_off:
                    self._maint_tick()
            except Exception:
                pass
            finally:
                self._beat_busy = False
            self.ui_call.emit(lambda: self._paint_net(ok, sql))      # 100.37.1
            upd = None
            try:
                if not ok:
                    return
                if self.net_role == "branch":
                    upd = netsys.branch_needs_update(self.repo.db, VERSION)      # 100.10.1: تحديث الفروع من الرئيسي
                elif self.net_role == "main" and not self.automation_off and self.repo.setting("net_autopub", "1") == "1":
                    from datetime import date as _d
                    today = _d.today().isoformat()
                    if self.repo.setting("net_pub_try", "") != today:
                        self.repo.set_setting("net_pub_try", today)
                        v = netsys.auto_publish(self.repo.db, VERSION, forced=self.repo.setting("net_forced", "0") == "1")
                        if v:
                            self.repo.audit("network", "نشر التحديث %s للأجهزة الفرعية تلقائياً" % v)
            except Exception:
                upd = None
            if upd:
                self.ui_call.emit(lambda: self._net_update_prompt(upd))      # 100.37.1
        threading.Thread(target=work, daemon=True).start()

    def _auto_backup_fn(self):
        from .. import backup
        if not backup.auto_backup(self.repo, int(self.repo.num_setting("backup_keep", 10))):
            raise RuntimeError("لا توجد كلمة سر للنسخ الاحتياطي")

    def apply_cloud_state(self):
        """100.23.0: يقفل الشاشات (فقط) عند تجميد النسخة أو انتهاء السماح بلا إنترنت."""
        try:
            from .. import cloudclient
            st, text = cloudclient.state(self.lc)
        except Exception:
            return
        lock = st in ("frozen", "locked_offline")
        if lock:
            self._cloud_locked = True; self._lock.show_state(st, text)
        elif self._cloud_locked or self._lock.isVisible():
            self._cloud_locked = False; self._lock.hide()
        if st == "grace" and hasattr(self, "foot_msg"):
            try:
                self.foot_msg.setText(text)
            except Exception:
                pass

    def _cloud_tick(self, force=False):
        import threading
        import time as _t
        from .. import cloudclient
        due = force or (_t.time() - int(self.lc._get("ctl_try_at", "0") or 0)) >= cloudclient.check_hours(self.lc) * 3600
        if not due:
            return self.apply_cloud_state()
        self.lc._put("ctl_try_at", int(_t.time()))
        role = getattr(self, "net_role", "single")

        def work():
            cloudclient.fetch(self.lc)
            if role != "branch":
                cloudclient.heartbeat(self.lc, self.repo, VERSION)
        th = threading.Thread(target=work, daemon=True); th.start()
        QTimer.singleShot(15000, self.apply_cloud_state)

    def _hour_tick(self):
        """100.21.0: كل ساعة على السيرفر: فحص البورتات (تنبيه لو انفتح بورت جديد) + تجديد فتح بورت الجوال على الراوتر."""
        import threading

        def work():
            from .. import events, extaccess, netsec, portmon
            try:
                if self.net_role == "main" and netsys.is_windows() and (self.repo.setting("ports_watch", "1") or "1") == "1":
                    mp = int(self.repo.num_setting("mobile_port", 8787)) if self.repo.setting("mobile_enabled", "0") == "1" else None
                    items = portmon.analyze(portmon.raw_scan(), netsec.sql_port(CONN_FILE), mp)

                    def note(title, text):
                        events.push(self.repo, "security", title, text)
                        if getattr(self, "_alerts", None):
                            from datetime import datetime as _dt
                            self._alerts._send("port:" + text[:40], "<b>%s</b>\n%s" % (title, text), _dt.now())
                    portmon.watch(self.repo, items, note)
            except Exception:
                pass
            try:
                extaccess.renew(self.repo)                  # تجديد UPnP والاسم الثابت — تغيّر الـ IP يتابعه netlink كل 5 دقائق
            except Exception:
                pass
            try:
                from .. import iphone
                iphone.router_renew(self.repo)              # 100.54.0: بورت الآيفون (443) على الراوتر
            except Exception:
                pass

        def run():
            with automation.job(self.repo, "ports"):                # 100.41.0
                work()
        threading.Thread(target=run, daemon=True).start()

    def _netlink_tick(self):
        """100.25.0: كل 5 دقائق — تحديث العنوان الخارجي إذا تغيّر IP الإنترنت، وإصلاح قواعد المايكروتك المحذوفة."""
        import threading
        if getattr(self, "_nl_busy", False):
            return
        self._nl_busy = True

        def work():
            try:
                from .. import events, netlink
                def note(title, text):
                    if (self.repo.setting("nl_notify", "1") or "1") == "1":
                        events.push(self.repo, "server", title, text)
                with automation.job(self.repo, "netlink"):            # 100.41.0
                    netlink.watch(self.repo, shield=self.mobile.state.shield if self.mobile else None, notify=note)
            except Exception:
                pass
            finally:
                self._nl_busy = False
        threading.Thread(target=work, daemon=True).start()

    def _heal_tick(self):
        """100.20.0: صيانة SQL تلقائية أثناء العمل (بالخلفية): يصلح فوراً ما لا يزعج المستخدمين، ويؤجّل الباقي لليل."""
        import threading
        if getattr(self, "_heal_busy", False) or (self.repo.setting("auto_heal", "1") or "1") != "1":
            return
        self._heal_busy = True

        def work():
            try:
                from .. import netwatch
                with automation.job(self.repo, "heal"):               # 100.41.0
                    done, alert = netwatch.auto_heal(self.repo)
                    if done:
                        self.repo.audit("system", "صيانة تلقائية: " + " · ".join("%s (%s)" % (t, r) for t, r in done))
                if alert and getattr(self, "_alerts", None):
                    from datetime import datetime as _dt
                    self._alerts._send("heal", alert, _dt.now())
            except Exception:
                pass
            finally:
                self._heal_busy = False
        threading.Thread(target=work, daemon=True).start()

    def _maint_tick(self):
        """100.19.0: الصيانة الليلية التلقائية (السيرفر الرئيسي أو النسخة المنفردة) + تقرير تيليجرام."""
        from .. import netwatch
        if getattr(self, "_maint_busy", False):
            return
        try:
            if not netwatch.maint_due(self.repo.setting):
                return
            self._maint_busy = True
            with automation.job(self.repo, "maint"):                  # 100.41.0
                lines, text = netwatch.nightly(self.repo, backup_fn=self._auto_backup_fn)
                self.repo.audit("system", "الصيانة الليلية: " + " · ".join(lines))
            from .. import events
            events.push(self.repo, "server", "الصيانة الليلية تمت", " · ".join(lines))
            if (self.repo.setting("maint_tg", "1") or "1") == "1":
                from .. import tgreport
                c = tgreport.conf(self.repo)
                if c.get("token") and c.get("chat"):
                    tgreport.send(c["token"], c["chat"], text)
        except Exception:
            pass
        finally:
            self._maint_busy = False

    def _net_update_prompt(self, info):
        """جهاز فرعي: نسخة أحدث منشورة على الرئيسي — نعرضها مرة لكل نسخة في الجلسة (والإلزامي في كل مرة)."""
        if getattr(self, "_locked", False) or getattr(self, "_net_upd_open", False):
            return
        if not info.get("forced") and getattr(self, "_net_upd_seen", "") == info["version"]:
            return
        self._net_upd_seen = info["version"]; self._net_upd_open = True
        try:
            updateprompt.NetUpdatePrompt(self, self.repo, info, VERSION).exec()
        finally:
            self._net_upd_open = False

    def restart_app(self):
        """إعادة تشغيل البرنامج (بعد تحويل الجهاز لسيرفر أو ربطه بسيرفر)."""
        self._closing_restore = True
        try:
            if self.mobile:
                self.mobile.stop(); self.mobile = None
            self.stop_iphone()
        except Exception:
            pass
        try:
            self.repo.db.close()
        except Exception:
            pass
        try:
            relaunch(lambda a: not a.startswith("--netsetup"))
        except Exception:
            pass
        os._exit(0)

    def _toggle_lang(self):
        from PySide6.QtWidgets import QMessageBox
        i18n.set_lang("en" if i18n.get_lang() == "ar" else "ar")
        QMessageBox.information(self, "Language / اللغة", "سيُعاد فتح البرنامج الآن لتطبيق اللغة.\nThe app will reopen now to apply the language.")
        self._closing_restore = True
        # لازم نوقف خادم الجوال ونقفل اتصال القاعدة صراحةً *قبل* ما نشغّل النسخة الجديدة من البرنامج، وإلا
        # ممكن النسخة الجديدة تحاول تفتح نفس ملف القاعدة وهو لسا مقفول من العملية القديمة (سباق تزامن) —
        # وهذا كان سبب "مشكلة بزر تحويل اللغة" يصير أحياناً بس مو دايماً (حسب توقيت الإقفال).
        try:
            if self.mobile:
                self.mobile.stop(); self.mobile = None
            self.stop_iphone()
        except Exception:
            pass
        try:
            self.repo.db.close()
        except Exception:
            pass
        try:
            # عطل خطير اكتُشف بالتجربة الفعلية على جهاز حقيقي: نسخة exe المجمَّعة onefile (PyInstaller) تضبط
            # متغيّر بيئة داخلي _MEIPASS2 يشير لمجلد الاستخراج المؤقّت الخاص بهذه العملية بالذات. subprocess.Popen
            # بدون env نظيف كان يورّث هذا المتغيّر للعملية الجديدة، فبدل ما تستخرج نسخة جديدة مستقلة لحالها،
            # كانت تحاول تعيد استخدام نفس مجلد العملية القديمة اللي عم تنهي نفسها بنفس اللحظة (os._exit تحت) —
            # سباق توقيت (race) كان يفشل أحياناً (مو دايماً، تماماً زي ما لاحظ المستخدم) بخطأ غريب زي
            # "No module named '_sqlite3'" لأنه ملف .pyd صار لحظياً غير قابل للقراءة/مؤشّر على مجلد انحذف.
            # الحل الموثّق من PyInstaller نفسه لإعادة تشغيل نفس البرنامج: شطب _MEIPASS2 من البيئة قبل Popen
            # حتى تستخرج العملية الجديدة نسخة مستقلة بمجلد مؤقّت خاص فيها، بلا أي اعتماد على العملية القديمة.
            # 100.15.2: PyInstaller 6 لم يعد يستعمل _MEIPASS2؛ الطريقة الموثّقة الآن PYINSTALLER_RESET_ENVIRONMENT=1 (راجع relaunch).
            relaunch()
        except Exception:
            pass
        os._exit(0)  # إنهاء فوري ومضمون للعملية الحالية (بعد التنظيف فوق) بدل الاعتماد على حلقة أحداث Qt


# ------------------------------------------------------------------ التشغيل
_INSTANCE = {"server": None, "win": None}       # 100.15.2: حارس النسخة الواحدة + النافذة التي تُظهَر عند تشغيل ثانٍ
_OWNER_GATE = {"ok": None}                        # 100.15.2: نتيجة سؤال كود المالك بهذا التشغيل (None = لم يُسأل)


def relaunch(keep=lambda a: True):
    """إعادة تشغيل البرنامج نفسه بعملية مستقلة. 100.15.2: PyInstaller 6 يعتمد PYINSTALLER_RESET_ENVIRONMENT=1
    (وليس _MEIPASS2) كي تستخرج العملية الجديدة مجلدها المؤقت الخاص بدل مجلد العملية المنتهية؛ والنسخة المجمّعة
    sys.argv[0] فيها هو مسار exe نفسه فلا يُمرَّر مرتين."""
    import subprocess
    args = [a for a in sys.argv[1:] if keep(a)]
    cmd = [sys.executable] + args if getattr(sys, "frozen", False) else [sys.executable] + sys.argv[:1] + args
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"); env.pop("_MEIPASS2", None)
    release_single_instance()                      # النسخة الجديدة تأخذ الحارس فوراً ولا تظن أن هذه ما زالت تعمل
    return subprocess.Popen(cmd, close_fds=True, env=env)


def instance_name():
    """اسم حارس النسخة الواحدة: خاص بكل مستخدم ويندوز (الأنابيب المسمّاة مشتركة بين جلسات الجهاز)."""
    import getpass, hashlib
    try:
        u = getpass.getuser()
    except Exception:
        u = os.environ.get("USERNAME") or os.environ.get("USER") or "user"
    return "AUREX_HR_PRO-%s" % hashlib.sha256(u.lower().encode("utf-8")).hexdigest()[:16]


def _show_existing():
    win = _INSTANCE.get("win")
    if win is not None:
        QTimer.singleShot(0, win.show_from_tray)
        return
    for w in QApplication.topLevelWidgets():                 # ما زال عند حوار الدخول/التفعيل
        if w.isVisible():
            w.raise_(); w.activateWindow()


def single_instance(name=None):
    """True إن كانت هذه أول نسخة لهذا المستخدم (وتصبح هي الحارس)، وFalse إن كانت هناك نسخة تعمل — تُطلب منها
    الظهور (show_from_tray) وعلى هذه أن تخرج. يتعافى من اسم عالق لنسخة انهارت (QLocalServer.removeServer)."""
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    name = name or instance_name()
    sock = QLocalSocket()
    sock.connectToServer(name)
    if sock.waitForConnected(700):
        sock.write(b"show\n"); sock.flush(); sock.waitForBytesWritten(700); sock.disconnectFromServer()
        return False
    srv = QLocalServer()
    srv.setSocketOptions(QLocalServer.UserAccessOption)
    if not srv.listen(name):
        QLocalServer.removeServer(name)                   # اسم عالق من نسخة سابقة انتهت فجأة
        if not srv.listen(name):
            return True                                   # تعذّر الحارس: لا نمنع التشغيل

    def on_conn():
        while srv.hasPendingConnections():
            c = srv.nextPendingConnection()
            c.readyRead.connect(c.readAll); c.disconnected.connect(c.deleteLater)
        _show_existing()
    srv.newConnection.connect(on_conn)
    _INSTANCE["server"] = srv
    return True


def release_single_instance():
    srv = _INSTANCE.get("server")
    if srv is not None:
        try:
            srv.close()
        except Exception:
            pass
        _INSTANCE["server"] = None


def owner_gate():
    """100.15.2: كود المالك قبل جعل هذا الجهاز سيرفر SQL — يُسأل مرة واحدة بكل تشغيل."""
    if _OWNER_GATE["ok"] is None:
        from .syscenter import require_owner_code
        _OWNER_GATE["ok"] = bool(require_owner_code(None, None))
    return _OWNER_GATE["ok"]


def _open_db(key, progress=None):
    """100.19.0: فتح القاعدة؛ لو السيرفر غيّر عنوانه (IP) يكتشفه الجهاز الفرعي تلقائياً على الشبكة ويحفظه ثم يتصل.
    100.20.0: على السيرفر الرئيسي — لو SQL لم يقم بعد إطفاء مفاجئ: يشغّل الخدمة وينتظرها ويصلح القاعدة ثم يفتح."""
    try:
        return sqlsrv.open_db(CONN_FILE, key)
    except Exception:
        role = netsys.role(CONN_FILE)
        if role == "main":
            from .. import sqlrecover
            prog = progress or _boot_progress
            ok, log = sqlrecover.boot_recover(CONN_FILE, prog)
            _boot_progress(None)
            if log:
                try:
                    from .. import protect
                    protect.record_incident("صيانة SQL عند التشغيل: " + " · ".join(log))
                except Exception:
                    pass
            if ok:
                return sqlsrv.open_db(CONN_FILE, key)
            raise
        from .. import netdisc
        try:
            new = netdisc.rediscover(CONN_FILE, key)
        except Exception:
            new = None
        if not new:
            raise
        return sqlsrv.open_db(CONN_FILE, key)


_BOOT = {}


def _boot_progress(text):
    """شاشة صغيرة «صيانة SQL Server…» أثناء إصلاح القاعدة عند التشغيل (لا شيء في وضع الخدمة)."""
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen" or QApplication.instance() is None:
        return
    sp = _BOOT.get("s")
    if text is None:
        if sp:
            sp.hide()
        return
    if sp is None:
        sp = _BOOT["s"] = SplashScreen()
    sp.show(); sp.show_status(text); QApplication.processEvents()


def run_service(app):
    """100.20.0: وضع الخدمة — يعمل مخفياً بعد إقلاع السيرفر بدون تسجيل دخول ويندوز: يفتح القاعدة بالكلمة المحفوظة
    (مع صيانة SQL لو لزم)، بلا أي نوافذ، ويقوم بكل الأعمال الآلية. يعيد المحاولة كل 30 ثانية حتى يقوم SQL."""
    import time as _t
    from .. import protect, svcmode
    mark = svcmode.hold_marker()
    if mark is None:
        return 0                                                  # نسخة خدمة أخرى شغّالة
    app._svc_mark = mark
    ok_guard, why = protect.startup_guard()
    if not ok_guard:
        protect.record_incident("منع تشغيل الخدمة: %s" % why); return 1
    key = dbsettings.silent_unlock(DBKEY_FILE)
    if key is None:
        protect.record_incident("وضع الخدمة: كلمة سر القاعدة غير محفوظة بحساب ويندوز هذا، افتح البرنامج مرة وفعّل «تذكّر كلمة المرور»")
        return 2
    db = None
    while db is None:
        try:
            db = _open_db(key, lambda t: None)
        except Exception:
            _t.sleep(30)
    schema.create(db)
    lc = Licensing(db)
    if not lc.status()[0]:
        return 3
    get = theme.db_getter(db)
    u = bgmode.background_user(db, get)
    if not u:
        return 4
    repo = Repo(db, key); repo.master_key = key
    win = MainWindow(repo, lc, dict(u))
    app.setQuitOnLastWindowClosed(False)
    bgmode.keep_awake(True)
    app._svc_win = win
    try:
        repo.audit("system", "بدأ البرنامج كخدمة على السيرفر (بدون تسجيل دخول ويندوز)")
    except Exception:
        pass
    return app.exec()


def start_db(app):
    """يفتح قاعدة البيانات بكلمة السر؛ أول مرة ينشئها. يرجع (db, master_key) أو None."""
    first = not (os.path.exists(CONN_FILE) and dbpass.exists(DBKEY_FILE))
    if not first:
        # الفتح التلقائي: الكلمة المحفوظة (DPAPI) تفتح القاعدة بلا أي نافذة؛ تظهر النافذة فقط إن لم تُحفظ أو تغيّرت.
        key = dbsettings.silent_unlock(DBKEY_FILE)
        if key is not None:
            try:
                return _open_db(key), key
            except Exception:
                pass
    fails = 0
    while True:
        dlg = UnlockDialog(first)
        rc = dlg.exec()
        if rc == 2:
            jd = netpage.JoinDialog()
            if jd.exec() == QDialog.Accepted and jd.db is not None:
                return jd.db, jd.key                 # 100.17.6: كلمة سر الجهاز حُفظت داخل JoinDialog (remember_local)
            continue
        if rc == 3:
            from . import dbrec_ui
            rd = dbrec_ui.DbRecoverDialog(DBKEY_FILE)
            if rd.exec() == QDialog.Accepted and rd.key:
                (vault.remember("dbpass", rd.new_pw) if (rd.remember.isChecked() and vault.supported()) else vault.forget("dbpass"))
                return sqlsrv.open_db(CONN_FILE, rd.key), rd.key
            continue
        if rc != QDialog.Accepted:
            return None
        pw = dlg.pw.text()
        if first:
            bad = dbpass.check_strength(pw)
            if bad or pw != dlg.pw2.text():
                msg(None, "كلمة المرور", bad or "كلمتا السر غير متطابقتين", True); continue
            try:
                key = os.urandom(32)
                want = dlg.server.text().strip() or DEFAULT_SERVER
                sv, err = sqlsrv.detect_server(want)
                if sv and not owner_gate():
                    # 100.15.2: وجود SQL Server على الجهاز لا يكفي — بلا كود المالك يعمل كجهاز منفرد (قاعدة محلية)
                    msg(None, "AUREX HR PRO", "لم يُدخل كود المالك: سيعمل البرنامج كجهاز منفرد (قاعدة محلية).\n"
                        "يمكنك التحويل لسيرفر لاحقاً من «الشبكة» بعد الحصول على الكود.", False)
                    sv = None
                if sv:
                    sqlsrv.provision(sv, "ZKAttendancePro4", key, CONN_FILE)
                else:
                    # لا سؤال: قاعدة محلية مدمجة تعمل فوراً (النوع والموضع يظهران بإعدادات قاعدة البيانات)
                    sqlsrv.provision_local(CONN_FILE)
                db = sqlsrv.open_db(CONN_FILE, key)
                dbpass.create(DBKEY_FILE, pw, key)
            except Exception as ex:
                msg(None, "SQL Server", "تعذّر الاتصال/التجهيز:\n%s\n\nتأكد أن SQL Server يعمل وأن لديك صلاحية مدير على هذا الجهاز عند أول تشغيل." % str(ex)[:400], True); continue
            (vault.remember("dbpass", pw) if dlg.remember_pw.isChecked() else vault.forget("dbpass"))
            return db, key
        try:
            key = dbpass.unlock(DBKEY_FILE, pw)
            (vault.remember("dbpass", pw) if dlg.remember_pw.isChecked() else vault.forget("dbpass"))
            return _open_db(key), key
        except crypto.BadKey:
            fails += 1
            if fails >= UnlockDialog.MAX_FAILS:
                msg(None, "تم القفل", "محاولات كثيرة خاطئة. أُغلق البرنامج.", True); return None
            msg(None, "كلمة المرور", "كلمة سر قاعدة البيانات غير صحيحة (المحاولة %d من %d)" % (fails, UnlockDialog.MAX_FAILS), True)
        except Exception as ex:
            msg(None, "SQL Server", "تعذّر فتح القاعدة:\n%s" % str(ex)[:400], True)


def _loading_steps(repo):
    """خطوات بطاقة التحميل بعد الدخول: كل خطوة تقرأ رقماً سريعاً من القاعدة (بفهرس) فتُسخِّن الاتصال وتُطمئن المستخدم."""
    from datetime import date, timedelta
    d0 = date.today(); a, b = d0.isoformat() + " 00:00:00", (d0 + timedelta(days=1)).isoformat() + " 00:00:00"
    soon = (d0 + timedelta(days=30)).isoformat()

    def cnt(sql, args=()):
        r = repo.db.one(sql, args); return int(list(dict(r).values())[0] or 0) if r else 0

    def alerts():
        n = 0
        for e in repo.employees():
            for k in ("contract_end", "iqama_exp", "passport_exp", "permit_exp", "medical_exp"):
                v = str(e.get(k) or "")
                if len(v) == 10 and v <= soon:
                    n += 1
        return n
    def db_ok():
        repo.db.one("SELECT 1 AS n"); return T("SQL Server • متصل") if repo.db.kind == "mssql" else T("متصلة")
    return [("قاعدة البيانات", db_ok), ("الموظفون", lambda: pages.emp_count(repo)), ("بصمات اليوم", lambda: cnt("SELECT COUNT(*) AS n FROM punches WHERE ts>=? AND ts<?", (a, b))),
            ("الحضور اليوم", lambda: cnt("SELECT COUNT(DISTINCT code) AS n FROM punches WHERE ts>=? AND ts<?", (a, b))),
            ("الأجهزة", lambda: len(repo.devices())), ("التنبيهات", alerts)]


def center_main(win, frac_w=0.94, frac_h=0.96):
    """100.14.0 (طلب المستخدم): النافذة الرئيسية كبيرة بوسط الشاشة — مش مكبّرة على كل الشاشة.
    تأخذ ~94% من عرض الشاشة و~96% من ارتفاعها (بعد شريط المهام وشريط عنوان النافذة)، وتبقى قابلة للتكبير والسحب."""
    scr = win.screen() or QApplication.primaryScreen()
    if not scr:
        return win.showMaximized()
    a = scr.availableGeometry()
    if a.width() < 1100 or a.height() < 640:                     # شاشات صغيرة جداً: التكبير الكامل أفضل
        return win.showMaximized()
    title = 32                                                    # ارتفاع شريط عنوان ويندوز تقريباً
    w, h = int(a.width() * frac_w), int(a.height() * frac_h) - title
    win.setMinimumSize(min(win.minimumWidth(), w), min(win.minimumHeight(), h))
    win.resize(w, h)
    win.move(a.x() + (a.width() - w) // 2, a.y() + (a.height() - h - title) // 2)
    win.showNormal()


def main():
    if os.environ.get("AUREX_SELFTEST") == "1":                   # 100.13.0: فحص البناء المحمي بلا واجهة (CI)
        from .. import protect
        ok, why = protect.startup_guard()
        print("selftest:", ok, why)
        return 0 if ok else 3
    # يسمح لويندوز بإعطاء الدقة والمقاسات الحقيقية للشاشة بدل تكبيرها/تصغيرها هو بنفسه (DPI virtualization)،
    # وهو السبب المعتاد وراء ظهور النافذة بمقاس أو خط غير صحيحين على شاشات اللابتوب ذات التكبير (125%/150%).
    try:
        from PySide6.QtCore import Qt as _Qt
        QApplication.setHighDpiScaleFactorRoundingPolicy(_Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:
        pass
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    sc = syscenter.read_ui_scale()                                # 100.14.0: حجم الواجهة والخطوط من التفضيلات
    if sc != 100 and "QT_SCALE_FACTOR" not in os.environ:
        os.environ["QT_SCALE_FACTOR"] = "%.2f" % (sc / 100.0)
    from .. import svcmode
    if svcmode.is_service():                                     # 100.20.0: بلا شاشة (قبل تسجيل دخول ويندوز)
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication(sys.argv)
    app.setApplicationName("AUREX HR PRO"); app.setWindowIcon(QIcon(_oz_pixmap("ICON_PNG_B64")))
    app.setStyle("Fusion"); app.setLayoutDirection(Qt.RightToLeft); fonts.apply(app); theme.apply(app); i18n.install_auto(app)
    # شاشة بدء التشغيل الدائرية: تظهر فوراً وتُحدَّث بنص الحالة أثناء كل خطوة غير تفاعلية، وتُخفى فقط
    # قبل أي حوار يحتاج إدخال المستخدم مباشرة (كلمة سر القاعدة/التفعيل/الدخول) كي لا تحجبه.
    # من المثبّت: --netsetup main (تثبيت SQL Server قبل إنشاء القاعدة) أو --netsetup branch (ربط بسيرفر مباشرة)
    if svcmode.is_service():
        app.setStyle("Fusion"); fonts.apply(app); theme.apply(app)
        return run_service(app)
    if not single_instance():                                     # 100.15.2: نسخة واجهة واحدة لكل مستخدم — تُظهر الموجودة وتخرج
        return 0                                                  # (وضع الخدمة له حارسه الخاص svcmode ويعمل بجانب الواجهة)
    ns = next((a.split("=", 1)[-1] for a in sys.argv if a.startswith("--netsetup")), "")
    if ns.endswith("main") and netsys.is_windows() and not os.path.exists(CONN_FILE):
        # 100.15.0: نسخة السيرفر بكود المالك فقط — 100.15.2: حتى لو كان SQL Server مثبّتاً مسبقاً
        if owner_gate():
            if not netsys.sql_installed():
                netpage.InstallDialog(None, migrate=False).exec()
            bgmode.set_autostart(True)
        else:
            QMessageBox.information(None, "AUREX HR PRO", "لم يُدخل كود المالك: سيعمل البرنامج كجهاز منفرد (قاعدة محلية).\n"
                                    "يمكنك التحويل لسيرفر لاحقاً من «الشبكة» بعد الحصول على الكود.")
    if ns.endswith("branch") and not os.path.exists(CONN_FILE):
        jd = netpage.JoinDialog()
        jd.exec()                                    # 100.17.6: كلمة سر الجهاز تُحفظ داخل JoinDialog
    splash = SplashScreen(); splash.show(); QApplication.processEvents()
    splash.show_status("جارٍ الاتصال بقاعدة البيانات…")
    splash.hide()
    from .. import protect                                         # 100.13.0: سلامة الملفات ومنع أدوات التصحيح
    ok_guard, why = protect.startup_guard()
    if not ok_guard:
        protect.record_incident("منع تشغيل البرنامج: %s" % why)
        splash.hide()
        QMessageBox.critical(None, "AUREX HR PRO", "لا يمكن تشغيل البرنامج: %s.\nأعد تثبيت البرنامج من المثبّت الأصلي." % why)
        return 1
    import time as _time_mod
    _t0, _asked = _time_mod.perf_counter(), False               # 100.51.0: زمن فتح البرنامج (بلا وقت كتابة المستخدم)
    got = start_db(app)
    if not got:
        return 1
    db, key = got
    auditchain.attach(db, key)                                  # 100.30.1: سجل التدقيق موقّع (شاشة الدخول تكتب قبل Repo)
    splash.show(); splash.show_status("جارٍ تحضير قاعدة البيانات…")
    schema.create(db)
    get = theme.db_getter(db)                                   # 100.12.0: لوحة الألوان + الوضع (يدوي/تلقائي)
    theme.set_palette(*theme.palette_from_settings(get))
    theme.apply(app, theme.want_dark(get))
    splash.show_status("جارٍ التحقق من الترخيص…")
    lc = Licensing(db)
    ok, m = lc.status()
    splash.hide()
    while not ok:
        _asked = True
        if ActivateDialog(lc, "" if m == "البرنامج غير مفعّل" else m).exec() != QDialog.Accepted:
            return 1
        ok, m = lc.status()
    first = not db.one("SELECT id FROM users")
    _pre = _time_mod.perf_counter() - _t0
    # 100.15.0: تشغيل تلقائي مع ويندوز (--background) على السيرفر: يبدأ مخفياً ومقفلاً بلا شاشة دخول
    bg_user = None
    if bgmode.started_in_background() and not first and bgmode.wanted(Repo(db, key), netsys.role(CONN_FILE)):
        bg_user = bgmode.background_user(db, get)
    if bg_user is not None:
        user = dict(bg_user)
    else:
        ld = LoginDialog(db, first)
        if ld.exec() != QDialog.Accepted:
            return 1
        user = ld.user
    _t1 = _time_mod.perf_counter()
    if bg_user is None:
        splash.show(); splash.show_status("جارٍ تجهيز الواجهة…")
    repo = Repo(db, key); repo.master_key = key
    try:                                            # 100.30.1 (F15): كلمة سر المايكروتك من القاعدة المشتركة ← تخزين محلي محمي
        if netsys.role(CONN_FILE) != "branch":
            from .. import shield as _sh
            _sh.mt_migrate(repo)
    except Exception:
        pass
    if not repo.backup_pw() and bg_user is None:     # أول تسجيل دخول: كلمة سر النسخ الاحتياطي
        splash.hide(); _asked = True
        bd = BackupPwDialog()
        bd.exec()
        repo.set_backup_pw(bd.a.text())
        splash.show(); splash.show_status("جارٍ تجهيز الواجهة…")
    splash.hide()
    if bg_user is not None:
        win = MainWindow(repo, lc, user); _INSTANCE["win"] = win
        if not win.enable_background(start_hidden=True):              # لا توجد منطقة أيقونات: افتح عادي بعد الدخول
            ld = LoginDialog(db, False, lock_user=user["username"])
            if ld.exec() != QDialog.Accepted:
                return 1
            center_main(win)
        return app.exec()
    from . import design2                                           # 100.29.0: شاشة التحميل بنفس دائرة C
    loader = design2.CircleLoader(_loading_steps(repo), _oz_pixmap(), ((user.get("full_name") or user.get("username") or "").split() or [""])[0], VERSION_TAG, T)
    loader.run()
    loader.status.setText(T("جارٍ تجهيز الواجهة…")); QApplication.processEvents()
    win = MainWindow(repo, lc, user); _INSTANCE["win"] = win
    loader.finish(); loader.close()
    # فتح النافذة مكبّرة دائماً بدل الاعتماد على حجم افتراضي قد يكون صغيراً على بعض الشاشات (طلب المستخدم:
    # التأكد من توافق البرنامج مع مختلف مقاييس الشاشات/الدقة) — يتوافق تلقائياً مع أي حجم/دقة شاشة.
    splash.finish(win)
    center_main(win); win._shown_once = True
    if not _asked and not first:
        try:
            from .. import perf
            perf.note_startup(repo, _pre + _time_mod.perf_counter() - _t1)
        except Exception:
            pass
    if bgmode.wanted(repo, win.net_role):                          # السيرفر: يبقى شغّالاً بالخلفية دائماً
        if not bgmode.is_set(repo):                                # 100.15.2: الإعداد خاص بهذا الجهاز
            bgmode.set_wanted(repo, True, user["username"])
        win.enable_background()
    elif bgmode.autostart_enabled():
        bgmode.set_autostart(False)
    if repo.setting("alert_on_start", "1") == "1":
        QTimer.singleShot(8000, win._health_tick)       # 100.12.0: فحص النظام بعد الفتح بثوانٍ (بالخلفية)
    if ns.endswith("page") or (ns.endswith(("main", "branch")) and win.can("dbsettings")):
        win.open("network")                       # أيقونة «إعداد الشبكة» أو أول تشغيل من المثبّت
    try:
        from .. import holidays_ps
        holidays_ps.auto_start(repo, win)
    except Exception:
        pass
    updateprompt.check_on_start(win, repo, VERSION)   # 101.1.0: لكل المستخدمين، ومرة كل 6 ساعات (البرنامج المفتوح لأيام)
    try:                                              # 101.0.0: جولة تعريفية مرة وحدة لكل مستخدم
        from . import tour
        QTimer.singleShot(1800, lambda: tour.maybe_show(win, repo, user.get("username", "")))
    except Exception:
        pass
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
