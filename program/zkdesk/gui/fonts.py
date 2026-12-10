"""خط البرنامج الموحّد (10.9.0): Cairo بأوزانه الأربعة، مضمّن داخل البرنامج نفسه.

يُحمَّل مرة واحدة عند بدء التشغيل ويصبح خط كل الشاشات والتقارير، فيظهر البرنامج بنفس الشكل على أي جهاز
حتى لو لم يكن الخط مثبتاً على وندوز. إن تعذّر التحميل لأي سبب يبقى خط النظام (Segoe UI) كما كان.
"""
import os
import sys

FAMILY = "Cairo"
FALLBACK = "Segoe UI"
_loaded = []


def fonts_dir():
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "zkdesk", "assets", "fonts")


def load():
    """يسجّل ملفات الخط في Qt. يرجع اسم العائلة المستعملة (Cairo، أو خط النظام إن فشل)."""
    if _loaded:
        return _loaded[0]
    from PySide6.QtGui import QFontDatabase
    family = FALLBACK
    d = fonts_dir()
    try:
        for name in sorted(os.listdir(d)):
            if name.lower().endswith(".ttf") and QFontDatabase.addApplicationFont(os.path.join(d, name)) >= 0:
                family = FAMILY
    except OSError:
        pass
    _loaded.append(family)
    return family


def family():
    return _loaded[0] if _loaded else FALLBACK


def apply(app, size=10):
    """خط التطبيق كله."""
    from PySide6.QtGui import QFont
    f = QFont(load(), size)
    f.setHintingPreference(QFont.PreferNoHinting)
    app.setFont(f)
    return f
