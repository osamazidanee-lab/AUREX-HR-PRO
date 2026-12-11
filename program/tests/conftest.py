"""إنهاء عملية الاختبارات بنتيجة pytest نفسها (ويندوز): بعد نجاح كل الاختبارات قد يتعطل Qt أثناء تنظيف الكائنات
عند الإغلاق فيرجع رمز خروج خاطئ رغم أن كل الاختبارات نجحت — هذا لا علاقة له بالبرنامج نفسه."""
import faulthandler
import gc
import os

faulthandler.enable()
_STATUS = [0]


def pytest_sessionfinish(session, exitstatus):
    _STATUS[0] = int(exitstatus)
    if os.name == "nt":
        gc.disable()                      # لا تنظيف لكائنات Qt بعد انتهاء الاختبارات


def pytest_unconfigure(config):
    if os.name == "nt":
        os._exit(_STATUS[0])
