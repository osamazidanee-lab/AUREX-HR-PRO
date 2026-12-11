"""السيرفر يعمل بالخلفية دائماً (100.15.0).

على الجهاز الرئيسي (السيرفر) — وهو الوحيد الذي يقوم بالأعمال الآلية (سحب البصمات، تيليجرام، خادم الجوال، النسخ
المجدول) — البرنامج لازم يبقى شغّالاً حتى لو أُغلقت نافذته:
  • إغلاق النافذة (✕) يخفيها إلى أيقونة بجانب الساعة بدل إنهاء البرنامج؛ «خروج نهائي» من قائمة الأيقونة فقط.
  • يبدأ تلقائياً مع تشغيل ويندوز (HKCU\\...\\Run) بالخلفية ومقفلاً: فتحه من الأيقونة يطلب كلمة السر.
  • يمنع الجهاز من الدخول في وضع السكون ما دام السيرفر شغّالاً (الشاشة تنطفئ عادي).
  • خدمة SQL Server نفسها مضبوطة «تلقائي» منذ التثبيت، فالأجهزة الفرعية تعمل حتى قبل تسجيل الدخول لويندوز.
"""
import os
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "AUREX HR PRO Server"
BG_ARG = "--background"


def is_windows():
    return sys.platform == "win32"


def exe_command():
    """أمر التشغيل التلقائي: الملف التنفيذي المثبّت بالخلفية (أو run_desktop.py أثناء التطوير)."""
    if getattr(sys, "frozen", False):
        return '"%s" %s' % (sys.executable, BG_ARG)
    main = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else "run_desktop.py"
    return '"%s" "%s" %s' % (sys.executable, main, BG_ARG)


def autostart_enabled():
    if not is_windows():
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            v, _ = winreg.QueryValueEx(k, RUN_NAME)
        return BG_ARG in str(v)
    except OSError:
        return False


def set_autostart(on):
    """تفعيل/إيقاف التشغيل مع ويندوز. يرجع True إن نجح (أو لم يكن ويندوز ولا شيء يُفعل)."""
    if not is_windows():
        return True
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            if on:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, exe_command())
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except OSError:
                    pass
        return True
    except OSError:
        return False


def keep_awake(on):
    """منع السكون أثناء عمل السيرفر (SetThreadExecutionState). الشاشة تنطفئ عادي."""
    if not is_windows():
        return False
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))
        return True
    except Exception:
        return False


def machine_key(base):
    """100.15.2: إعدادات الخلفية خاصة بكل جهاز — جدول meta مشترك بين كل أجهزة الشبكة، فالمفتاح يحمل رقم الجهاز.
    (قبلها: تفعيلها على الرئيسي كان يحوّل كل جهاز فرعي لسيرفر خلفية، وإلغاؤها من فرعي يوقفها على الرئيسي.)"""
    try:
        from zkapp import license as lic
        mid = lic.machine_id()
    except Exception:
        mid = ""
    if not mid:
        import socket
        mid = socket.gethostname() or "local"
    return "%s@%s" % (base, mid)


def local_role():
    """دور هذا الجهاز من ملف الاتصال المحلي (نفس مسار CONN_FILE في app.py)."""
    try:
        from .. import netsys
        base = os.environ.get("ZK_DESK_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4")
        return netsys.role(os.path.join(base, "conn.json"))
    except Exception:
        return "single"


def wanted_value(get, role):
    """get(key, default) يقرأ إعدادات البرنامج. مفتاح هذا الجهاز أولاً؛ المفتاح المشترك القديم يُحترم (ترحيل) فقط
    على الرئيسي/المنفرد — الجهاز الفرعي لا يتفعّل أبداً من المفتاح المشترك."""
    v = get(machine_key("run_bg"), "") or ""
    if v in ("0", "1"):
        return v == "1"
    if role in ("main", "single"):
        old = get("run_bg", "") or ""
        if old in ("0", "1"):
            return old == "1"
    return role == "main"


def wanted(repo, role):
    """هل يعمل هذا الجهاز بالخلفية؟ الجهاز الرئيسي: نعم افتراضياً (يمكن إيقافه). غيره: فقط إن فعّله المستخدم على هذا الجهاز."""
    return wanted_value(repo.setting, role)


def is_set(repo):
    """هل حُفظ اختيار الخلفية لهذا الجهاز بالذات؟"""
    return (repo.setting(machine_key("run_bg"), "") or "") in ("0", "1")


def set_wanted(repo, on, username=None):
    """يحفظ اختيار الخلفية (والمستخدم الذي يعمل باسمه) لهذا الجهاز فقط."""
    repo.set_setting(machine_key("run_bg"), "1" if on else "0")
    if on and username:
        repo.set_setting(machine_key("bg_user"), username)


def started_in_background(argv=None):
    return BG_ARG in (argv if argv is not None else sys.argv)


def background_user(db, repo_setting):
    """المستخدم الذي يعمل باسمه السيرفر بالخلفية (آخر مدير فعّل الوضع على هذا الجهاز، وإلا أول مدير فعّال).
    100.15.2: المستخدمون المعطَّلون لا يُستعملون أبداً؛ وإن لم يوجد مدير فعّال يرجع None (تظهر شاشة الدخول)."""
    name = repo_setting(machine_key("bg_user"), "") or repo_setting("bg_user", "") or ""
    row = None
    if name:
        row = db.one("SELECT * FROM users WHERE username=? AND active=1", (name,))
    if not row:
        row = db.one("SELECT * FROM users WHERE role='admin' AND active=1 ORDER BY id")
    return row


class Tray:
    """أيقونة السيرفر بجانب الساعة: فتح البرنامج (بكلمة السر)، الحالة، والخروج النهائي."""
    def __init__(self, win, icon):
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon
        from PySide6.QtGui import QAction
        self.win, self.shown_tip = win, False
        self.tray = QSystemTrayIcon(icon, win)
        self.tray.setToolTip("AUREX HR PRO — السيرفر يعمل بالخلفية")
        m = QMenu()
        a_open = QAction("🔓  فتح AUREX HR PRO", m); a_open.triggered.connect(win.show_from_tray); m.addAction(a_open)
        self.a_state = QAction("● السيرفر شغّال", m); self.a_state.setEnabled(False); m.addAction(self.a_state)
        m.addSeparator()
        a_quit = QAction("⏻  خروج نهائي (إيقاف السيرفر)", m); a_quit.triggered.connect(win.quit_for_real); m.addAction(a_quit)
        self.menu = m; self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda reason: win.show_from_tray() if reason in (QSystemTrayIcon.DoubleClick, QSystemTrayIcon.Trigger) else None)
        self.tray.show()

    def note_hidden(self):
        if not self.shown_tip:
            self.shown_tip = True
            self.tray.showMessage("AUREX HR PRO", "البرنامج ما زال يعمل بالخلفية كسيرفر (سحب البصمات، تيليجرام، الأجهزة الفرعية).\n"
                                  "للفتح: اضغط الأيقونة بجانب الساعة. للإيقاف: «خروج نهائي».", self.tray.Information, 6000)

    def remove(self):
        try:
            self.tray.hide()
        except Exception:
            pass
