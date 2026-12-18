# -*- coding: utf-8 -*-
"""100.22.0 — «اسأل AUREX»: مساعد ذكي يفهم الأسئلة بالعربي العادي عن الدوام والموظفين والرواتب.

يعمل بطريقتين:
  • محلي (افتراضي، بلا إنترنت ولا تكلفة): يفهم الأسئلة الشائعة ويجيب من بيانات البرنامج مباشرة — الأكثر تأخيراً،
    الغائبون اليوم، الموجودون الآن، توقّع الإضافي، خطر الاستقالة، نسبة الالتزام، الطلبات المعلّقة، صافي الرواتب.
  • ذكاء اصطناعي (اختياري): لو أضفت مفتاح Claude من الإعدادات يجيب على أي سؤال — يُرسل له ملخص أرقام فقط
    (بلا أرقام هويات ولا هواتف)، وحسب صلاحيات المستخدم (الرواتب لا تُرسل إلا لمن يملك صلاحيتها).
المساعد يقرأ فقط — لا يعدّل أي بيانات."""
import json
import re
import urllib.request
from datetime import date

from . import analytics, fieldperms as FP

MODEL = "claude-sonnet-5-5"
API = "https://api.anthropic.com/v1/messages"
EXAMPLES = ["من أكثر 3 موظفين تأخراً هذا الشهر؟", "من الغائب اليوم؟", "كم ستبلغ تكلفة الإضافي في نهاية الشهر؟", "من المعرّض لخطر الاستقالة؟",
            "ما نسبة الالتزام؟", "كم طلب بانتظاري؟", "كم موجود الآن؟", "ما صافي الرواتب هذا الشهر؟"]


def _norm(q):
    q = re.sub("[\u064B-\u0652\u0640]", "", str(q or ""))
    return q.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي").strip()


def _n(q, default=5):
    m = re.search(r"\d+", q)
    words = {"ثلاث": 3, "ثلاثه": 3, "خمس": 5, "خمسه": 5, "عشر": 10, "عشره": 10, "اثنين": 2, "واحد": 1}
    if m:
        return max(1, min(20, int(m.group())))
    for w, v in words.items():
        if w in q:
            return v
    return default


def _money(v, cur):
    return "%s %s" % ("{:,.0f}".format(v), cur)


def _levels(repo, lv):
    """درجات الحقول: المُمرّرة، أو درجات جلسة المستودع (repo.fields)."""
    return lv if lv is not None else FP.of(repo)


def local_answer(repo, q, can_money=True, today=None, lv=None):
    """← {"text", "kind", "rows"?} أو None لو السؤال غير مفهوم محلياً.
    100.41.0: lv = درجات حقول المستخدم — تكلفة الإضافي/التأخير بتتبع «أجر الإضافي»، والرواتب «صافي الراتب» (مخفي ما بينذكر، مقنّع ••••)."""
    from . import mobile
    t = _norm(q); today = today or date.today(); cur = repo.setting("currency_symbol", "") or "₪"
    lv = _levels(repo, lv)
    ot_l = FP.level(lv, "ot_pay") if can_money else FP.HIDDEN
    om = lambda v: _money(v, cur) if ot_l >= FP.VIEW else FP.MASKED          # مبلغ إضافي/تأخير (للمقنّع ••••)
    has = lambda *ws: any(_norm(w) in t for w in ws)
    if has("تاخر", "تأخير", "متاخر", "متأخر"):
        if has("اليوم") and not has("شهر"):
            nd = mobile.now_data(repo)
            rows = nd.get("late_list") or []
            if not rows:
                return {"kind": "late_today", "text": "لا يوجد متأخرون اليوم حتى الآن ✓"}
            return {"kind": "late_today", "text": "المتأخرون اليوم (%d):\n" % len(rows) + "\n".join("• %s — بصم %s (تأخير %d د)" % (r["name"], r["first"], r["late"]) for r in rows)}
        a = analytics.build(repo, today=today); n = _n(t)
        rows = a["top_late"][:n]
        if not rows:
            return {"kind": "top_late", "text": "لا يوجد تأخير مسجّل هذا الشهر ✓"}
        lines = ["%d. %s، %d مرة (%.1f س)%s" % (i + 1, r["name"], r["late_n"], r["late_min"] / 60.0, (" · ≈ %s" % om(r["late_cost"])) if ot_l >= FP.MASK and r.get("late_cost") else "")
                 for i, r in enumerate(rows)]
        return {"kind": "top_late", "text": "الأكثر تأخيراً، %s:\n" % a["month"] + "\n".join(lines), "rows": rows}
    if has("غايب", "غائب", "غياب"):
        if has("شهر", "اكثر"):
            a = analytics.build(repo, today=today); rows = a["top_absent"][:_n(t)]
            if not rows:
                return {"kind": "top_absent", "text": "لا يوجد غياب مسجّل هذا الشهر ✓"}
            return {"kind": "top_absent", "text": "الأكثر غياباً، %s:\n" % a["month"] + "\n".join("%d. %s، %d يوم" % (i + 1, r["name"], r["absent"]) for i, r in enumerate(rows))}
        nd = mobile.now_data(repo); rows = nd.get("absent_list") or []
        if not rows:
            return {"kind": "absent_today", "text": "لا يوجد غائبون اليوم ✓"}
        return {"kind": "absent_today", "text": "الغائبون اليوم (%d):\n" % len(rows) + "\n".join("• %s (رقم %s)" % (r["name"], r["code"]) for r in rows)}
    if has("موجود", "حاضر", "داخل الدوام", "بالدوام"):
        nd = mobile.now_data(repo)
        return {"kind": "inside", "text": "موجودون الآن: %d · انصرفوا: %d · متأخرون: %d · غائبون: %d" % (nd["inside"], nd["left"], nd["late"], nd["absent"])}
    if has("اضافي", "إضافي", "اوفر", "overtime"):
        a = analytics.build(repo, today=today); f = a["forecast"]
        txt = "الإضافي حتى الآن: %.1f س" % a["ot_hours"]
        if ot_l >= FP.MASK:
            txt += " (%s)\nالتوقّع لآخر الشهر: %.1f س ≈ %s" % (om(a["ot_cost"]), f["end_hours"], om(f["end_cost"]))
            txt += "\nالأشهر الثلاثة القادمة: " + " · ".join(om(x) for x in f["next"])
        else:
            txt += "\nالتوقّع لآخر الشهر: %.1f س" % f["end_hours"]
        top = a["top_ot"][:3]
        if top:
            txt += "\nالأعلى إضافياً: " + "، ".join("%s (%.0f س)" % (r["name"], r["ot"]) for r in top)
        return {"kind": "ot", "text": txt}
    if has("استقال", "يستقيل", "خطر", "يترك", "مغادره"):
        a = analytics.build(repo, today=today); rows = a["risk"][:_n(t)]
        if not rows:
            return {"kind": "risk", "text": "لا توجد مؤشرات واضحة لخطر الاستقالة هذا الشهر ✓"}
        return {"kind": "risk", "text": "موظفون بخطر استقالة:\n" + "\n".join("• %s — %s %d%%: %s" % (r["name"], r["level"], r["score"], "، ".join(r["why"])) for r in rows)}
    if has("التزام", "انضباط", "نسبه الحضور", "نسبة الحضور"):
        a = analytics.build(repo, today=today)
        prev = (" (الشهر الماضي %.1f%%)" % a["compliance_prev"]) if a["compliance_prev"] is not None else ""
        return {"kind": "compliance", "text": "نسبة الالتزام %s: %.1f%%%s\nأكثر يوم تأخير: %s" % (a["month"], a["compliance"], prev, a["peak_day"] or "—")}
    if has("طلب", "طلبات", "بانتظار", "موافقه"):
        ib = mobile.inbox_data(repo, can_money)
        parts = [("إجازات", "leaves"), ("مشاوير", "errands"), ("سلف", "loans"), ("تصحيح بصمة", "fixes"), ("تبديل وردية", "swaps"), ("طلبات للإدارة", "asks")]
        return {"kind": "inbox", "text": "بانتظار قرارك: %d\n" % ib["count"] + " · ".join("%s %d" % (lbl, len(ib[k])) for lbl, k in parts if ib[k])}
    if has("راتب", "رواتب", "صافي", "كشف"):
        if not can_money:
            return {"kind": "denied", "text": "حسابك لا يملك صلاحية الرواتب."}
        if FP.level(lv, "net_pay") == FP.HIDDEN:
            return {"kind": "denied", "text": "حقل «صافي الراتب» غير ظاهر لحسابك."}
        r = mobile.report_data(repo, today.strftime("%Y-%m"))
        net = _money(r["total_net"], cur) if FP.can_view(lv, "net_pay") else FP.MASKED
        return {"kind": "payroll", "text": "صافي رواتب %s حتى الآن: %s لـ %d موظف" % (r["month"], net, len(r["payroll"]))}
    return None


def context(repo, can_money=True, today=None, lv=None):
    """ملخص أرقام للمساعد الذكي (بلا بيانات شخصية حساسة). 100.41.0: مبالغ الإضافي بس لو حقلها «عرض»."""
    from . import mobile
    lv = _levels(repo, lv)
    a = analytics.build(repo, today=today)
    nd = mobile.now_data(repo)
    strip = lambda rows, keys: [{k: r.get(k) for k in keys} for r in rows]
    ctx = {"today": (today or date.today()).isoformat(), "now": {k: nd.get(k) for k in ("inside", "left", "late", "absent")},
           "absent_today": [r["name"] for r in nd.get("absent_list") or []], "late_today": strip(nd.get("late_list") or [], ("name", "first", "late")),
           "month": a["month"], "compliance": a["compliance"], "compliance_prev": a["compliance_prev"], "peak_late_day": a["peak_day"],
           "top_late": strip(a["top_late"], ("name", "late_n", "late_min")), "top_absent": strip(a["top_absent"], ("name", "absent")),
           "top_overtime": strip(a["top_ot"], ("name", "ot")), "attrition_risk": strip(a["risk"], ("name", "score", "why")),
           "pending_requests": mobile.inbox_data(repo, can_money)["count"],
           "departments": [d["name_ar"] for d in repo.departments()], "employees": len(repo.employees())}
    if can_money and FP.can_view(lv, "ot_pay"):
        ctx.update(ot_cost=a["ot_cost"], forecast=a["forecast"], currency=repo.setting("currency_symbol", "") or "₪")
    return ctx


def ai_answer(key, question, ctx, opener=None, model=None):
    body = {"model": model or MODEL, "max_tokens": 700,
            "system": ("أنت «AUREX»، مساعد الموارد البشرية في برنامج AUREX HR PRO. أجب بالعربية بإيجاز ووضوح ومن البيانات المرفقة فقط. "
                       "إن لم تكفِ البيانات قل ذلك واقترح أين يجدها المستخدم في البرنامج. لا تخترع أرقاماً. استعمل قوائم مرقّمة للقوائم."),
            "messages": [{"role": "user", "content": "البيانات (JSON):\n%s\n\nالسؤال: %s" % (json.dumps(ctx, ensure_ascii=False)[:14000], question)}]}
    req = urllib.request.Request(API, json.dumps(body).encode("utf-8"), {"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"})
    raw = (opener or (lambda r: urllib.request.urlopen(r, timeout=40).read()))(req)
    d = json.loads(raw)
    return "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text").strip()


def ask(repo, question, can_money=True, key=None, opener=None, today=None, lv=None):
    """الواجهة الموحّدة للبرنامج والجوال ← {"text", "source": local|ai|help}"""
    q = str(question or "").strip()[:500]
    if not q:
        return {"text": "اكتب سؤالك.", "source": "help"}
    open_q = any(w in _norm(q) for w in ("ليش", "السبب", "ليه", "لماذا", "لمادا", "كيف", "اقترح", "نصيحه", "انصح", "حلل", "قارن", "خطه"))
    loc = None if (key and open_q) else local_answer(repo, q, can_money, today, lv)     # أسئلة «ليش/كيف/اقترح» للذكاء الاصطناعي إن وُجد
    if loc:
        return dict(loc, source="local")
    if key:
        try:
            return {"text": ai_answer(key, q, context(repo, can_money, today, lv), opener) or "لم أجد جواباً.", "source": "ai"}
        except Exception as e:
            return {"text": "تعذّر الوصول لخدمة الذكاء الاصطناعي (%s). جرّب أحد الأسئلة الجاهزة." % str(e)[:80], "source": "help"}
    return {"text": "لم أفهم السؤال. جرّب مثلاً:\n" + "\n".join("• " + x for x in EXAMPLES) +
            "\n\n(لأسئلة مفتوحة أكثر: أضف مفتاح الذكاء الاصطناعي من «اسأل AUREX» ← الإعدادات)", "source": "help"}
