import os, sys
os.environ.setdefault("ZK_DATA_DIR", os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4"))
from zkdesk.gui.app import main
sys.exit(main())
