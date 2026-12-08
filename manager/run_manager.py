import sys


def selftest(path):
    """يتأكد أن الملف التنفيذي يحمّل كل مكوّناته ويرسم الشعار، دون لمس بيانات المالك."""
    from PySide6.QtWidgets import QApplication
    from zkmanager import gui, theme
    app = QApplication([sys.argv[0]]); theme.apply(app)
    assert not theme.logo(64).isNull() and gui.APP_NAME
    with open(path, "w", encoding="utf-8") as f:
        f.write("SELFTEST_OK")
    return 0


if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
    sys.exit(selftest(sys.argv[2]))
from zkmanager.gui import main
sys.exit(main())
