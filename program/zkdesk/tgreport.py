"""تقارير تيليجرام الآلية (يومي/أسبوعي) + إرسال + جدولة. البوت بوت العميل نفسه (توكن يضعه في البرنامج)."""
import json, urllib.request
from datetime import date, datetime
from . import fieldperms, summary

DAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


class SendError(Exception):
    pass


def esc(s):
    """100.51.1: نص داخل رسالة HTML لتيليجرام — «&» أو «<» باسم موظف/جهاز («R&D») كان يخلّي تيليجرام يرفض التنبيه كله بصمت."""
    return str(s if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def split_html(text, lim=3900):
    """100.51.1: تيليجرام بيقبل 4096 حرف. القص القديم text[:4000] كان يقطع جدول <pre> بالنص فيضيع «</pre>»
    وتيليجرام يرفض الرسالة كلها (Can't parse entities) — فتقرير شركة فوق ~100 موظف ما كان يوصل أبداً.
    هلّق بنقسم على حدود الأسطر لعدة رسائل، وبنسكّر <pre> بآخر كل جزء ونرجع نفتحه بالجزء اللي بعده."""
    if len(text) <= lim:
        return [text]
    out, cur, inpre = [], "", False
    for line in text.split("\n"):
        while len(line) > lim - 20:                       # سطر أطول من رسالة (نادر): يُقص بلا وسوم
            line = line[:lim - 20]
        cand = cur + ("\n" if cur else "") + line
        if len(cand) + (6 if inpre else 0) > lim and cur:
            out.append(cur + ("</pre>" if inpre else ""))
            cur = ("<pre>" if inpre else "") + line
        else:
            cur = cand
        if "<pre>" in line or "</pre>" in line:
            inpre = line.rfind("<pre>") > line.rfind("</pre>")
    if cur:
        out.append(cur)
    return out


def send(token, chat_id, text, opener=None):
    """يرسل رسالة HTML (طويلة = عدة رسائل). opener(req) للاختبار. يرمي SendError برسالة واضحة."""
    for part in split_html(text):
        _send_one(token, chat_id, part, opener)
    return True


def _send_one(token, chat_id, text, opener=None):
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % token,
                                 json.dumps({"chat_id": chat_id, "text": text[:4000], "parse_mode": "HTML", "disable_web_page_preview": True}).encode("utf-8"),
                                 {"Content-Type": "application/json"})
    try:
        r = json.loads((opener or (lambda q: urllib.request.urlopen(q, timeout=20).read()))(req).decode("utf-8"))
    except Exception as e:
        raise SendError("تعذّر الاتصال بتيليجرام (تحقق من الإنترنت): %s" % str(e)[:80])
    if not r.get("ok"):
        d = r.get("description", "خطأ")
        raise SendError("تيليجرام: %s%s" % (d, " — تأكد من التوكن" if "nauthorized" in d else " — تأكد من رقم المحادثة وأنك أرسلت /start للبوت" if "chat not found" in d else ""))
    return True


def send_doc(token, chat_id, path, caption="", opener=None, filename=None):
    """100.41.0: يرسل ملف (PDF) بـ sendDocument — multipart بدون مكتبات إضافية."""
    import os
    import uuid
    with open(path, "rb") as f:
        blob = f.read()
    b = "----aurex%s" % uuid.uuid4().hex
    name = (filename or os.path.basename(path)).replace('"', "")
    parts = []
    for k, v in (("chat_id", str(chat_id)), ("caption", caption[:1000]), ("parse_mode", "HTML")):
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (b, k, v)).encode("utf-8"))
    parts.append(("--%s\r\nContent-Disposition: form-data; name=\"document\"; filename=\"%s\"\r\nContent-Type: application/pdf\r\n\r\n" % (b, name)).encode("utf-8"))
    body = b"".join(parts) + blob + ("\r\n--%s--\r\n" % b).encode("utf-8")
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendDocument" % token, body, {"Content-Type": "multipart/form-data; boundary=%s" % b})
    try:
        r = json.loads((opener or (lambda q: urllib.request.urlopen(q, timeout=60).read()))(req).decode("utf-8"))
    except Exception as e:
        raise SendError("تعذّر الاتصال بتيليجرام (تحقق من الإنترنت): %s" % str(e)[:80])
    if not r.get("ok"):
        raise SendError("تيليجرام: %s" % r.get("description", "خطأ"))
    return True


def conf(repo):
    return {"token": repo.secret("tg_token"), "chat": repo.setting("tg_chat", ""), "daily": repo.setting("tg_daily", "0") == "1", "daily_time": repo.setting("tg_daily_time", "20:00"),
            "weekly": repo.setting("tg_weekly", "0") == "1", "weekly_time": repo.setting("tg_weekly_time", "20:00"), "weekly_day": int(repo.num_setting("tg_weekly_day", 3)),
            "company": repo.setting("company", ""),
            "monthly": repo.setting("tg_monthly", "0") == "1", "monthly_time": repo.setting("tg_monthly_time", "09:00"), "monthly_day": int(repo.num_setting("tg_monthly_day", 1)),
            "commands": repo.setting("tg_commands", "1") == "1"}


def due(repo, now=None):
    """أنواع التقارير المستحقة الآن ولم تُرسَل اليوم: ['daily', 'weekly']."""
    c = conf(repo); now = now or datetime.now()
    if not (c["token"] and c["chat"]):
        return []
    out, hm, today = [], now.strftime("%H:%M"), now.date().isoformat()
    if c["daily"] and hm >= c["daily_time"] and repo.setting("tg_last_daily", "") != today:
        out.append("daily")
    if c["weekly"] and now.weekday() == c["weekly_day"] and hm >= c["weekly_time"] and repo.setting("tg_last_weekly", "") != today:
        out.append("weekly")
    if c["monthly"] and now.day == c["monthly_day"] and hm >= c["monthly_time"] and repo.setting("tg_last_monthly", "") != today:
        out.append("monthly")
    return out


def build(repo, kind, day=None):
    """نص التقرير. monthly يرجع قائمة رسالتين (موظفين + رواتب)، والباقي نصاً واحداً.
    100.41.0: حقول الرواتب بتتصفّى حسب «صلاحيات الحقول لتقارير تيليجرام» (fieldperms.channel)."""
    c = conf(repo); co = c["company"]
    if kind == "now":
        return summary.now_report(repo, day, co)
    if kind == "absent":
        return summary.now_report(repo, day, co, True)
    if kind in ("monthly", "month", "payroll"):
        m = summary._prev_month(day or date.today()) if kind == "monthly" else (day or date.today()).strftime("%Y-%m")
        if kind == "payroll":
            return summary.monthly_payroll_report(repo, m, co, fieldperms.channel(repo))
        if kind == "month":
            return summary.monthly_employees_report(repo, m, co)
        return [summary.monthly_employees_report(repo, m, co), summary.monthly_payroll_report(repo, m, co, fieldperms.channel(repo))]
    return (daily if kind == "daily" else weekly)(repo, day, co)


def daily(repo, day, company):
    return summary.daily_report(repo, day, company)


def weekly(repo, day, company):
    return summary.weekly_report(repo, day, company)


def send_report(repo, kind, opener=None, day=None, mark=True):
    c = conf(repo)
    if not (c["token"] and c["chat"]):
        raise SendError("أدخل توكن البوت ورقم المحادثة أولاً")
    txt = build(repo, kind, day)
    for t in (txt if isinstance(txt, list) else [txt]):
        send(c["token"], c["chat"], t, opener)
    if mark:
        repo.set_setting("tg_last_" + kind, (day or date.today()).isoformat())
    return True


def run_due(repo, now=None, opener=None):
    """ينفّذ المستحق؛ يرجع [(النوع، نجح؟، رسالة)] ويسجل الفشل في التدقيق."""
    res = []
    for kind in due(repo, now):
        try:
            send_report(repo, kind, opener, (now or datetime.now()).date()); res.append((kind, True, "تم الإرسال"))
            repo.audit("auto", "تقرير تيليجرام %s أُرسل" % ({"daily": "يومي", "weekly": "أسبوعي", "monthly": "شهري"}.get(kind, kind)))
        except SendError as e:
            res.append((kind, False, str(e)))
            repo.set_setting("tg_last_error", "%s %s: %s" % (datetime.now().strftime("%Y-%m-%d %H:%M"), kind, e))
    return res


HELP = ("🤖 <b>أوامر البوت</b>\n/now — الموجودون والغائبون الآن\n/absent — أسماء الغائبين اليوم\n/today — جدول اليوم\n/week — التقرير الأسبوعي\n"
        "/emp 12 — بطاقة الموظف رقم 12 (حضور وسلف وصافي)\n/month — تقرير الموظفين لهذا الشهر\n/payroll — كشف الرواتب لهذا الشهر\n/help — هذه القائمة")
HELP += "\n/requests — طلبات الموظفين بانتظار القرار (إن كانت مفعّلة)"
COMMANDS = {"/now": "now", "/absent": "absent", "/today": "daily", "/week": "weekly", "/month": "month", "/payroll": "payroll"}


def poll_commands(repo, opener=None):
    """يقرأ رسائل البوت الجديدة ويردّ على الأوامر — فقط من المحادثة المسجلة. يرجع عدد الأوامر المنفذة."""
    c = conf(repo)
    if not (c["token"] and c["chat"] and c["commands"]):
        return 0
    off = int(repo.num_setting("tg_offset", 0))
    url = "https://api.telegram.org/bot%s/getUpdates?timeout=0&offset=%d" % (c["token"], off)
    try:
        r = json.loads((opener or (lambda q: urllib.request.urlopen(q, timeout=15).read()))(urllib.request.Request(url)).decode("utf-8"))
    except Exception:
        return 0
    n = 0
    for u in r.get("result", []) if r.get("ok") else []:
        repo.set_setting("tg_offset", u["update_id"] + 1)
        from . import tgreq
        if tgreq.enabled(repo):                              # طلبات الموظفين (إجازة/سلفة/مشوار) — مفعّلة من الإعدادات فقط
            try:
                if u.get("callback_query"):
                    n += tgreq.on_callback(repo, c, u["callback_query"], opener); continue
                m0 = u.get("message") or {}
                if m0 and str((m0.get("chat") or {}).get("id", "")) != str(c["chat"]).strip():
                    n += tgreq.on_message(repo, c, m0, opener); continue
            except Exception:
                continue
        m = u.get("message") or {}
        if str((m.get("chat") or {}).get("id", "")) != str(c["chat"]).strip():
            continue
        parts = (m.get("text") or "").strip().split()
        cmd = parts[0].split("@")[0].lower() if parts else ""
        # 100.51.1: بمجموعة المدير، أوامر البيانات (رواتب/بطاقة موظف/طلبات...) لمشرفي المجموعة بس — متل أزرار الاعتماد.
        # قبل كان أي عضو بالمجموعة يكتب /payroll ويطلع كشف الرواتب كامل
        if (cmd in COMMANDS or cmd in ("/emp", "/requests")) and str(c["chat"]).strip().startswith("-"):
            uid = str((m.get("from") or {}).get("id", ""))
            try:
                ok = tgreq._may_decide(c["token"], str(c["chat"]).strip(), uid, opener)
            except Exception:
                ok = False
            if not ok:
                try:
                    send(c["token"], c["chat"], "⛔ هذا الأمر لمشرفي المجموعة فقط.", opener); n += 1
                except SendError:
                    pass
                continue
        try:
            if cmd == "/emp":
                txt = summary.employee_card_text(repo, parts[1] if len(parts) > 1 else "", None, c["company"], fieldperms.channel(repo)) if len(parts) > 1 else "اكتب رقم الموظف: /emp 12"
                send(c["token"], c["chat"], txt, opener); n += 1
            elif cmd in COMMANDS:
                txt = build(repo, COMMANDS[cmd]); send(c["token"], c["chat"], txt, opener); n += 1
            elif cmd == "/requests" and tgreq.enabled(repo):
                send(c["token"], c["chat"], tgreq.pending_text(repo), opener); n += 1
            elif cmd in ("/help", "/start"):
                send(c["token"], c["chat"], HELP, opener); n += 1
        except SendError:
            pass
    return n
