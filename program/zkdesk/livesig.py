"""100.36.0: إشارة «تغيّرت البيانات» للجوالات (انتظار طويل بدل السؤال المتكرر).

كل كتابة على القاعدة من هذا البرنامج (بصمة، طلب، موافقة، تعميم…) ترفع رقم النسخة وتوقظ الجوالات المنتظرة فوراً،
فتطلب بياناتها من جديد. كتابات «آخر ظهور» والإعدادات وسجل التدقيق لا تُحسب (وإلا أيقظ كل طلب كل الجوالات).
الكتابات من نسخ الفروع على أجهزة أخرى لا تمرّ من هنا: الانتظار ينتهي على أي حال بعد مهلته فيعيد الجوال التحقق.
"""
import re
import threading
import time

_cv = threading.Condition()
_ver = [int(time.time() * 1000)]          # يبدأ من الوقت: بعد إعادة تشغيل البرنامج يرى كل جوال نسخة جديدة
QUIET = {"meta", "audit", "devices"}
_TBL = re.compile(r"^\s*(?:SET\s+NOCOUNT\s+ON;\s*)?(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM|DELETE|MERGE\s+INTO|MERGE)\s+\[?(\w+)", re.I)


def version():
    return _ver[0]


def bump():
    with _cv:
        _ver[0] += 1
        _cv.notify_all()


def touched(sql=None, table=None):
    """تُستدعى بعد كل كتابة ناجحة على القاعدة."""
    if table is None and sql:
        m = _TBL.match(sql)
        table = m.group(1) if m else ""
    if (table or "").lower() in QUIET:
        return
    _coalesced_bump()


WINDOW = 0.6
_last = [0.0]
_trail = [None]


def _coalesced_bump():
    """100.37.0: أول كتابة توقظ الجوالات فوراً؛ أي كتابات بعدها خلال 0.6 ثانية (حفظ موظف، سحب بصمات، اعتماد جماعي)
    بتنجمع بإيقاظ واحد بآخرها — بدل ما كل الجوالات تطلب بياناتها من السيرفر مع كل سطر بينكتب."""
    now = time.monotonic()
    with _cv:
        if now - _last[0] >= WINDOW and _trail[0] is None:
            _last[0] = now
            _ver[0] += 1
            _cv.notify_all()
            return
        if _trail[0] is not None:
            return
        t = _trail[0] = threading.Timer(max(0.05, WINDOW - (now - _last[0])), _flush)
        t.daemon = True
    t.start()


def _flush():
    with _cv:
        _trail[0] = None
        _last[0] = time.monotonic()
        _ver[0] += 1
        _cv.notify_all()


def wait(since, timeout=20.0):
    """ينتظر حتى تتغيّر النسخة عن since أو تنتهي المهلة. يرجع النسخة الحالية."""
    end = time.time() + max(0.0, min(float(timeout), 25.0))
    with _cv:
        while _ver[0] == since:
            left = end - time.time()
            if left <= 0:
                break
            _cv.wait(left)
        return _ver[0]
