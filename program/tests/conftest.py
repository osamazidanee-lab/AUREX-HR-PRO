"""إنهاء عملية الاختبارات بنتيجة pytest نفسها (ويندوز): بعد نجاح كل الاختبارات قد يتعطل مفسّر Python أثناء
تنظيف كائنات Qt عند الإغلاق فيرجع رمز خروج 1 رغم أن كل الاختبارات نجحت — هذا لا علاقة له بالبرنامج نفسه."""
import faulthandler
import os
import sys

faulthandler.enable()
_STATUS = [0]


def pytest_sessionfinish(session, exitstatus):
    _STATUS[0] = int(exitstatus)


def pytest_unconfigure(config):
    if os.name == "nt":
        sys.stdout.flush(); sys.stderr.flush()
        os._exit(_STATUS[0])
