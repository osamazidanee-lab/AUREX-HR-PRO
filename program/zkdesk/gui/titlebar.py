"""100.41.0 — شريط عنوان ويندوز يتبع الوضع الليلي/النهاري.

النافذة الرئيسية والنوافذ الحوارية بإطار ويندوز الأصلي (أزرار ✕ و— و▢ من النظام نفسه). بالوضع الليلي كان
الشريط يضل أبيض فوق البرنامج الغامق؛ هلق بيصير غامق، فالأزرار بتبيّن واضحة وبنفس جو البرنامج.
على غير ويندوز (أو ويندوز قديم ما بيدعمها) ما بيعمل شي."""
import sys

from PySide6.QtCore import QEvent, QObject

_DWMWA_DARK = (20, 19)          # 20 = ويندوز 10 (20H1+) و11، 19 = نسخ ويندوز 10 أقدم


def set_dark(win, dark):
    """يطبّق لون الشريط على نافذة وحدة. يرجع True إذا انطبق."""
    if sys.platform != "win32" or win is None or not win.isWindow():
        return False
    try:
        import ctypes
        hwnd = int(win.winId())
        val = ctypes.c_int(1 if dark else 0)
        for attr in _DWMWA_DARK:
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                return True
    except Exception:
        pass
    return False


class _Follower(QObject):
    """أي نافذة جديدة بتظهر بتاخد لون الشريط الحالي."""
    dark = False

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and getattr(obj, "isWindow", None) and obj.isWindow():
            set_dark(obj, self.dark)
        return False


_F = []


def follow(app, dark):
    """ينادى من theme.apply: يلوّن كل النوافذ الظاهرة، ويركّب فلتر للنوافذ الجاية."""
    if sys.platform != "win32" or app is None:
        return
    if not _F:
        _F.append(_Follower()); app.installEventFilter(_F[0])
    _F[0].dark = bool(dark)
    for w in app.topLevelWidgets():
        if w.isVisible():
            set_dark(w, dark)
