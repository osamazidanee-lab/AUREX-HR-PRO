import os, sys
os.environ.setdefault("ZK_DATA_DIR", os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4"))


def _elevate():
    """100.25.0: البرنامج يعمل كمسؤول (Administrator) من أول تشغيل — لازم لجدار ويندوز وفتح البورتات.
    إذا لم يكن مسؤولاً يعيد تشغيل نفسه بطلب UAC؛ إن رفض المستخدم يكمل كما هو (ويظهر ذلك في «الفحص الشامل»).
    لا ينطبق على خدمة السيرفر (--service) ولا مع --no-elevate."""
    if os.name != "nt" or "--service" in sys.argv or "--no-elevate" in sys.argv or os.environ.get("AUREX_NO_ELEVATE"):
        return
    try:
        import ctypes
        if ctypes.windll.shell32.IsUserAnAdmin():
            return
        exe = sys.executable
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        params = " ".join('"%s"' % a.replace('"', '') for a in args + ["--no-elevate"])
        os.environ.pop("_MEIPASS2", None)
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
        if rc > 32:                                   # نجح: النسخة المرفوعة تعمل الآن — أغلق هذه
            os._exit(0)
    except Exception:
        pass


_elevate()
from zkdesk.gui.app import main  # noqa: E402


def _hard_exit(code):
    """100.15.1: إنهاء العملية فوراً بعد إغلاق البرنامج بأمان (النسخ الاحتياطي والقاعدة انتهت داخل main).
    على ويندوز: TerminateProcess يتخطى مرحلة فصل مكتبات Qt عند الخروج، والتي قد تتعطل (access violation)
    فتُظهر رسالة «توقف البرنامج عن العمل» للمستخدم رغم أن كل شيء حُفظ."""
    try:
        sys.stdout and sys.stdout.flush(); sys.stderr and sys.stderr.flush()
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            k.TerminateProcess(k.GetCurrentProcess(), int(code) & 0xFFFFFFFF)
        except Exception:
            pass
    os._exit(int(code))


_hard_exit(int(main() or 0))
