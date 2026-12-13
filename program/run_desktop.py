import os, sys
os.environ.setdefault("ZK_DATA_DIR", os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4"))
from zkdesk.gui.app import main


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
