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


@pytest.fixture(autouse=True)
def _quiet_leftover_windows():
    """النوافذ اللي بيعملها كل اختبار: بعد ما يخلص نوقف مؤقّتاتها (القفل والإشعارات) ونحذفها فعلياً. كانت تتراكم بالآلاف
    عبر الاختبارات، وكل تغيير ثيم بيمرّ عليها كلها — على PySide6 الأحدث بويندوز كان هذا يوقّع العملية."""
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        before = {id(x) for x in app.topLevelWidgets()} if app is not None else set()
    except Exception:
        app, before = None, set()
    yield
    try:
        from PySide6.QtCore import QCoreApplication, QEvent
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None:
            return
        for w in app.topLevelWidgets():
            t = getattr(w, "_idle_timer", None)
            if t is not None:
                t.stop()
            n = getattr(w, "notify", None)
            if n is not None and hasattr(n, "stop"):
                n.stop()
            if id(w) not in before and w.parent() is None:
                w.hide(); w.deleteLater()               # deleteLater بدون close: ما في نسخة احتياطية ولا أسئلة
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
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
