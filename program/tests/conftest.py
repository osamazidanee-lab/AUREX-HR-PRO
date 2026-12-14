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
def _stop_idle_lock_of_old_windows():
    """100.32.1: نوافذ البرنامج اللي بتنعمل بالاختبارات بتضل عايشة لآخر الجلسة، ومؤقّت القفل بعد 15 دقيقة خمول
    كان يشتغل بنص اختبار تاني (بعد ما تطول الجلسة) ويفتح نافذة دخول على نافذة قديمة فيتعطّل Qt. بعد كل اختبار
    نوقف مؤقّت القفل للنوافذ المتبقية (البرنامج نفسه ما تغيّر)."""
    yield
    try:
        from PySide6.QtWidgets import QApplication
    except Exception:
        return
    app = QApplication.instance()
    if app is None:
        return
    for w in app.topLevelWidgets():
        t = getattr(w, "_idle_timer", None)
        if t is not None:
            try:
                t.stop()
            except RuntimeError:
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
