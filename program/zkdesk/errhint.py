# -*- coding: utf-8 -*-
"""100.56.0: كل رسالة خطأ تقول السبب وماذا يفعل المستخدم.

hint(text) يقرأ نص الخطأ (عربي أو إنجليزي من النظام) ويرجع جملة «ماذا تفعل» مناسبة، أو "" إذا كان
النص يشرح الحل أصلاً أو لا يوجد حل عام معروف."""
import re

_HAS_ACTION = re.compile(r"(تأكد|تأكّد|اضغط|اختر|أدخل|اكتب|أعد المحاولة|حاول|راجع|شغّل|فعّل|أضف|انقل|اطلب|يجب|لازم|افتح)")

RULES = (
    (r"timed? ?out|timeout|انتهت المهلة|لا يرد|لم يرد|unreachable|no route|10060|10065",
     "تأكد أن الجهاز يعمل ومتصل بنفس الشبكة وأن عنوان IP صحيح، ثم أعد المحاولة."),
    (r"refused|10061|actively refused|رفض الاتصال",
     "الجهاز موجود لكنه رفض الاتصال: تأكد من رقم المنفذ (Port) وأن الخدمة تعمل عليه، ثم أعد المحاولة."),
    (r"login failed|18456|authentication|password|كلمة المرور غير صحيحة|كلمة المرور الحالية غير صحيحة",
     "تأكد من اسم المستخدم وكلمة المرور ثم أعد المحاولة."),
    (r"permission denied|access is denied|errno 13|winerror 5\b|الوصول مرفوض",
     "شغّل البرنامج بصلاحيات المسؤول، أو اختر مجلداً آخر لديك صلاحية الكتابة فيه."),
    (r"no space|disk full|errno 28|112\)|المساحة ممتلئة",
     "حرّر مساحة على القرص أو اختر قرصاً آخر، ثم أعد المحاولة."),
    (r"database is locked|deadlock|\b1205\b|\blocked\b",
     "قاعدة البيانات مشغولة بعملية أخرى: انتظر قليلاً ثم أعد المحاولة."),
    (r"name or service not known|getaddrinfo|nodename|\b11001\b|\bdns\b",
     "تأكد من الاتصال بالإنترنت ومن كتابة العنوان بشكل صحيح."),
    (r"ssl|certificate|شهادة",
     "تأكد من تاريخ ووقت الجهاز، ثم أعد المحاولة. إذا استمرت المشكلة جدّد الشهادة من صفحتها."),
    (r"no such file|file not found|path not found|errno 2\b|winerror 3\b|(الملف|المسار|المجلد)( \S+)? غير موجود",
     "تأكد أن الملف أو المسار موجود ولم يُنقل أو يُحذف."),
)


def hint(text, en=False):
    t = str(text or "")
    if not t or _HAS_ACTION.search(t) or re.search(r"\b(check|make sure|try again|choose|enter|press)\b", t, re.I):
        return ""
    low = t.lower()
    for pat, act in RULES:
        if re.search(pat, low):
            return act
    return ""
