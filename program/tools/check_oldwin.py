"""حارس التوافق مع Windows Server 2016 / Windows 10 1607 (100.15.1).

Qt 6.8 وما بعده يستدعي SetThreadDescription من kernel32، و Qt 6.10 وما بعده يحتاج icuuc.dll من النظام —
وكلاهما غير موجود في Windows Server 2016، فيفشل البرنامج عند التشغيل بـ «DLL load failed while importing QtCore».
هذا الفحص يمنع البناء إن تسلّلت نسخة PySide6 لا تعمل على هذه الأنظمة."""
import glob
import os
import sys

import pefile
import PySide6

BAD_DLLS = {"icuuc.dll", "icu.dll", "icuin.dll"}
BAD_FUNCS = {"SetThreadDescription", "GetThreadDescription", "VirtualAlloc2", "MapViewOfFile3", "GetSystemDpiForProcess"}


def scan(root):
    bad = []
    for f in glob.glob(os.path.join(root, "**", "*.dll"), recursive=True) + glob.glob(os.path.join(root, "**", "*.pyd"), recursive=True):
        try:
            pe = pefile.PE(f, fast_load=True)
            pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        except Exception:
            continue
        for e in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
            dll = e.dll.decode(errors="ignore").lower()
            if dll in BAD_DLLS:
                bad.append("%s -> %s" % (os.path.basename(f), dll))
            for i in e.imports:
                n = (i.name or b"").decode(errors="ignore")
                if n in BAD_FUNCS:
                    bad.append("%s -> %s!%s" % (os.path.basename(f), dll, n))
    return bad


if __name__ == "__main__":
    root = os.path.dirname(PySide6.__file__)
    bad = scan(root)
    print("PySide6", PySide6.__version__, "—", "OK (Windows Server 2016 compatible)" if not bad else "INCOMPATIBLE")
    for b in bad:
        print("  ", b)
    sys.exit(1 if bad else 0)
