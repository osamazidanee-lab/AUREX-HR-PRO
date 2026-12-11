"""إنهاء عملية الاختبارات بنتيجة pytest نفسها (ويندوز): بعد نجاح كل الاختبارات قد يتعطل Qt عند فصل مكتباته
أثناء خروج العملية فيرجع رمز خروج خاطئ رغم أن كل الاختبارات نجحت — TerminateProcess يتخطى تلك المرحلة."""
import faulthandler
import gc
import os
import sys

import pytest

faulthandler.enable()
_STATUS = [0]


def pytest_sessionfinish(session, exitstatus):
    _STATUS[0] = int(exitstatus)
    if os.name == "nt":
        gc.disable()


@pytest.hookimpl(tryfirst=True)
def pytest_unconfigure(config):
    if os.name == "nt":
        try:
            sys.stdout.flush(); sys.stderr.flush()
        except Exception:
            pass
        faulthandler.disable()
        import ctypes
        k = ctypes.windll.kernel32
        k.TerminateProcess(k.GetCurrentProcess(), _STATUS[0])
