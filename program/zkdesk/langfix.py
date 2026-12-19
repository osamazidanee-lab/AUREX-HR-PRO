# -*- coding: utf-8 -*-
"""100.52.0 — توحيد لغة واجهة البرنامج (بلا واجهة: يُختبر وحده).

نصوص الواجهة صارت بلا رموز تعبيرية وبلا الشَّرطة الطويلة «—»، وبفصحى بسيطة موحّدة. نفس القاعدة بتنطبّق على مفاتيح
قاموس الترجمة الإنجليزية عند التحميل (i18n)، فكل نص عربي تغيّر بيلاقي ترجمته الإنجليزية القديمة نفسها.

- clean(s): يشيل الرموز التعبيرية (ويبقي ✓ ✗ والأسهم والنقاط)، ويبدّل « — » بنقطتين بعد عنوان قصير أو بفاصلة.
- MAP: نصوص مصحّحة يدوياً (عامية ← فصحى، أخطاء نحوية، مصطلحات موحّدة) بعد clean.
- fix(s) = MAP.get(clean(s), clean(s))."""
import re

_EMO = re.compile("[\U0001F000-\U0001FAFF\u2600-\u26FF\u2700-\u27BF\u2B00-\u2BFF\u23E9-\u23FA\u231A\u231B\uFE0F\u200D\u20E3]")
KEEP = frozenset("✓✗←→↑↓·•★☆")
_DASH = re.compile(r"\s+—\s+")
_AR = re.compile("[\u0600-\u06FF]")
_BREAK = re.compile(r"[.!؟?\n:،,]\s*")


def _strip_emoji(s):
    """يشيل الرمز ومسافة وحدة بعده (أو قبله إذا كان بآخر النص) حتى ما تتضاعف المسافات."""
    out = []; i = 0; n = len(s)
    while i < n:
        ch = s[i]
        if _EMO.match(ch) and ch not in KEEP:
            if ch == "\u2714":                      # ✔ ← ✓
                out.append("✓"); i += 1; continue
            j = i + 1
            while j < n and _EMO.match(s[j]) and s[j] not in KEEP:
                j += 1
            if j < n and s[j] == " " and (not out or out[-1] in " \n(«"):
                while j < n and s[j] == " ":
                    j += 1                           # «✅ تم» ← «تم»
            elif j < n and s[j] == " " and j + 1 < n and s[j + 1] == " ":
                j += 1
            elif (j >= n or s[j] in "\n)»") and out and out[-1] == " ":
                out.pop()                            # «تم ✅» ← «تم»
            elif j < n and s[j] == " " and out and out[-1] == " ":
                j += 1
            i = j; continue
        out.append(ch); i += 1
    return "".join(out)


def _dash(s, en=False):
    """« — » ← «: » بعد عنوان قصير (لحد 4 كلمات، بلا أرقام أو خانات %)، وإلا «، » (أو «, » بالإنجليزي)."""
    def rep(m):
        head = s[:m.start()]
        seg = _BREAK.split(head)[-1].strip()
        tail = s[m.end():]
        if not seg:
            return " "
        if not tail.strip():
            return ": "
        short = len(seg.split()) <= 4 and not re.search(r"[%\d]", seg) and ":" not in head.split("\n")[-1]   # سطر فيه «:» من قبل: فاصلة
        if short and ":" not in tail.split("\n")[0] and not head.rstrip().endswith(":"):
            return ": "
        return ", " if en else "، "
    return _DASH.sub(rep, s)


_EDGE = re.compile(r"^(\s*)[✓✗] +|(?<=\S) +[✓✗](\s*)$")
_DOTS = re.compile(r" ?\.\.\.(?=\s*$|\s*[)»\n])")


def _edges(t):
    """100.56.0: «✓ حفظ» ← «حفظ»، و«تم الحفظ ✓» ← «تم الحفظ» (الإشارة وحدها بخانة جدول تبقى)."""
    return _EDGE.sub(lambda m: (m.group(1) or "") + (m.group(2) or ""), t)


def clean(s, en=False):
    if not s or not isinstance(s, str):
        return s
    if not en and not _AR.search(s):
        return s
    t = _strip_emoji(s)
    if "—" in t:
        t = _dash(t, en)
    if not en:
        t = _edges(t)
        if "..." in t:
            t = _DOTS.sub("…", t)
    return t


MAP = {}
try:                                                # النصوص المصحّحة يدوياً (ملف منفصل لأنه طويل)
    from .langfix_map import MAP as _M
    MAP.update(_M)
except ImportError:
    pass


# تصحيحات بمستوى العبارة (نحو ومصطلحات) تنطبق على كل نص بعد MAP
PHRASES = (("لا يوجد بيانات", "لا توجد بيانات"), ("لا يوجد نتائج", "لا توجد نتائج"), ("لا يوجد أجهزة", "لا توجد أجهزة"),
           ("الجدول الذكي", "توزيع الورديات تلقائياً"), ("لم أجد بصمته", "بصمة المثبّت غير موجودة"),
           ("مرحباً أنا AUREX. اسألني عن", "اسأل عن"),
           # 100.56.0: مصطلحات موحّدة بكل البرنامج
           ("جاري ", "جارٍ "), ("جارِ ", "جارٍ "), ("كلمة السر", "كلمة المرور"), ("كلمات السر", "كلمات المرور"),
           ("لا تملك صلاحية", "ليس لديك صلاحية"), ("العاملون الآن", "المداومون الآن"))
_FAIL = re.compile(r"^فشل(?=[ :]|$)")


def fix(s):
    c = clean(s)
    c = MAP.get(c, c)
    for a, b in PHRASES:
        if a in c:
            c = c.replace(a, b)
    c = _FAIL.sub("تعذّر", c)                      # «فشل الاتصال» ← «تعذّر الاتصال»
    return MAP.get(c, c)


def extend(strings):
    """يضيف لقاموس الترجمة مفتاحاً بالصيغة الجديدة لكل نص قديم (نفس الترجمة، والإنجليزي بلا رموز تعبيرية)."""
    add = {}
    for k, v in list(strings.items()):
        if not isinstance(k, str) or not isinstance(v, str):
            continue
        nk = fix(k)
        if nk != k and nk not in strings:
            add.setdefault(nk, clean(v, en=True))
    strings.update(add)
    for k, v in list(strings.items()):              # الإنجليزي نفسه بلا رموز تعبيرية
        if isinstance(v, str) and _EMO.search(v):
            nv = clean(v, en=True)
            if nv.strip():
                strings[k] = nv
    return strings
