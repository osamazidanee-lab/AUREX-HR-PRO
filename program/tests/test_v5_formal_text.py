# -*- coding: utf-8 -*-
"""نصوص الواجهة بفصحى بسيطة: عبارات عامية متبقية استُبدلت، وكل نص جديد يحتفظ بترجمته الإنجليزية."""
import ast
import glob
import os
import re

from zkdesk import i18n

ROOT = os.path.join(os.path.dirname(__file__), "..", "zkdesk")
_TK = re.compile("[\u064B-\u0652]")

# عبارات عامية لا يجوز أن تظهر في نص واجهة (بعد حذف التشكيل)
DIALECT = ("لازم تكتب رابط", "لحتى نجيب", "بإيدك", "الكاميرات مطفية", "ما عطت", "ما بلش", "انحفظت", "فاضية لتضل",
           "عم نجيب", "ولا شي", "ما يظهروا", "يظهروا باهتين", "لما يكون الماوس", "انحفظ لكل", "انبعتت", "اشتغله بدون",
           "طلع بكير", "لما تسكر", "أطفيها", "لحد ما تشوفه", "نص ساعة", "جهاز ما رد", "يتطبق", "الجداد",
           "أو شيل", "تتكلم مع", "يقلع الجهاز يشتغل", "تقدر", "وسيشتغل", "المضوي", "خلصت", "انخصمت", "انضافت", "إيمتى",
           "انطبقت", "إلهم", "لازم يكون", "صممناها", "والغايب", "ما وصل", "ما انقرأ", "ما قدرت", "انلغى", "شغال", "الشهر الجاي", "قبل ما تدخل", "قبل ما ينحسب", "إلا بساعات")
# repo.py: «شغّالة» قيمة محفوظة في سجل التغييرات (تاريخ)، لا نص واجهة
SKIP = ("repo.py", "i18n_en.py", "i18n.py", "langfix.py", "langfix_map.py", "assistant.py", "tgreq.py")


def _ui_strings():
    for f in glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True):
        if f.endswith(SKIP):
            continue
        tree = ast.parse(open(f, encoding="utf-8").read())
        docs = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                yield os.path.relpath(f, ROOT), n.lineno, _TK.sub("", n.value)


def test_no_leftover_dialect_phrases():
    bad = [(f, ln, s[:80]) for f, ln, s in _ui_strings() for d in DIALECT if d in s]
    assert not bad, bad


def test_replaced_texts_keep_english(monkeypatch):
    monkeypatch.setattr(i18n, "get_lang", lambda: "en")
    for ar, en in (("كاميرا ONVIF: اضغط «فحص الاتصال» أولاً لجلب رابط البث من الكاميرا", "ONVIF"),
                   ("لم يبدأ البث خلال 6 ثوانٍ", "stream"), ("حُفظ لكل المستخدمين", "Saved"),
                   ("أُرسلت %d صفحة إلى الطابعة «%s».", "printer"), ("صباحاً", "morning"), ("مساءً", "evening"),
                   ("معطّل", "Disabled"), ("لا يظهرون", "Hidden")):
        assert en in i18n.T(ar), ar
