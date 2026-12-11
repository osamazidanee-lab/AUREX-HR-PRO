import os, sys
os.environ.setdefault("ZK_DATA_DIR", os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4"))
from zkdesk.gui.app import main
code = main()
# 100.15.1: إنهاء مباشر بعد إغلاق البرنامج بأمان (النسخ الاحتياطي والقاعدة أُغلقت داخل main) — يمنع تعطّل Qt
# عند تنظيف الذاكرة أثناء خروج بايثون على بعض أنظمة ويندوز.
try:
    sys.stdout and sys.stdout.flush(); sys.stderr and sys.stderr.flush()
except Exception:
    pass
os._exit(int(code or 0))
