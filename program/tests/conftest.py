"""إنهاء عملية الاختبارات بنتيجة pytest نفسها (ويندوز): بعد نجاح كل الاختبارات قد يتعطل Qt عند تنظيف الذاكرة
أو فصل مكتباته أثناء خروج العملية فيرجع رمز خروج خاطئ رغم أن كل الاختبارات نجحت. نُنهي العملية فور طباعة
الملخص (TerminateProcess) قبل أي تنظيف — لا علاقة لهذا بالبرنامج نفسه."""
import faulthandler
import gc
import os
import sys

import pytest

faulthandler.enable()


@pytest.fixture(autouse=True)
def _no_background_autopull(monkeypatch):
    """100.26.0 جعل السحب التلقائي مفعّلاً افتراضياً؛ بالاختبارات نطفئه افتراضياً حتى لا تفتح نوافذ الاختبار المتبقية
    اتصالات حقيقية بأجهزة وهمية من خيوط خلفية (تتزاحم مع الاختبار على اتصال SQL Server نفسه). اختبارات السحب تفعّله صراحةً."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from zkdesk import automation
    monkeypatch.setattr(automation, "DEFAULT_ON", False)
    from zkdesk import perf                          # 100.51.0: مسجّل العمليات البطيئة ما بيكتب ملفات من الاختبارات
    monkeypatch.setattr(perf, "_enabled", False)
    monkeypatch.setenv("AUREX_NO_CAMSCAN", "1")       # 100.43.0: ولا بحث حقيقي بالشبكة من صفحة الكاميرات بالاختبارات
    from zkdesk import cameras
    cameras._BAD_AUTH.clear()


@pytest.fixture(autouse=True)
def _quiet_leftover_windows():
    """نوافذ رئيسية بتضل من اختبارات قديمة: نوقف مؤقّت القفل والإشعارات تبعها حتى ما تشتغل بعد ربع ساعة على قاعدة مسكّرة
    (كان يوقّع Qt على PySide6 الأحدث لأنه أبطأ)."""
    yield
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        for w in (app.topLevelWidgets() if app is not None else ()):
            t = getattr(w, "_idle_timer", None)
            if t is not None:
                t.stop()
            n = getattr(w, "notify", None)
            if n is not None and hasattr(n, "stop"):
                n.stop()
    except Exception:
        pass


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_sessionfinish(session, exitstatus):
    res = yield                                   # بعد هذا السطر يكون الملخص النهائي قد طُبع
    if os.name == "nt":
        gc.disable()
        try:
            sys.stdout.flush(); sys.stderr.flush()
        except Exception:
            pass
        faulthandler.disable()
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        k.TerminateProcess(k.GetCurrentProcess(), int(session.exitstatus))
    return res
