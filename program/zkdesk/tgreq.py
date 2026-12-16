"""طلبات الموظفين عبر تيليجرام: إجازة، سلفة، مشوار، إضافي (100.38.0).

الموظف يربط محادثته بالبوت مرة واحدة برقمه ورمزه الشخصي (نفس رمز تطبيق الجوال)، ثم يرسل /leave أو /loan أو /errand
فيُنشأ طلب معلّق بنفس جداول طلبات الجوال (تظهر للمدير بالبرنامج كما هي)، وتصل المدير رسالة بزرّي «موافقة/رفض».

كل الدوال تأخذ opener اختيارياً للاختبار بلا إنترنت. لا يُنفَّذ شيء إلا من محادثة مربوطة بموظف نشط، والمدير الوحيد
المخوَّل بالقرار هو المحادثة المسجّلة بإعدادات تيليجرام."""
import json
import re
import time
import urllib.request
from datetime import date, timedelta

from . import appctl, errands, hrx

STATE_TTL = 30 * 60            # مهلة إكمال الطلب بالدقائق
MAX_FAILS, LOCK_SEC = 5, 15 * 60
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

EMP_HELP = ("🤖 <b>طلباتي</b>\n/leave — طلب إجازة\n/loan — طلب سلفة\n/errand — طلب مشوار\n/overtime — طلب إضافي\n/status — حالة طلباتي\n/cancel — إلغاء الطلب الجاري\n"
            "للربط أول مرة: <code>/link رقم_الموظف الرمز_الشخصي</code>")
LEAVE_AR = {"annual": "سنوية", "sick": "مرضية", "emergency": "طارئة", "unpaid": "بدون راتب", "other": "أخرى"}
ERR_AR = {"work": "مشوار عمل", "private": "مشوار خاص"}


def _unscoped(repo):
    """البوت يخدم كل الموظفين: لا يتأثر بنطاق أقسام مستخدم سطح المكتب (انظر mobile.unscoped)."""
    from .mobile import unscoped
    return unscoped(repo)


def _svc_off(repo, eid, svc):
    """نفس مفاتيح الخدمات لكل موظف المطبّقة على تطبيق الجوال (mobile.need). يرجع رسالة الرفض أو ""."""
    if appctl.can(repo, eid, svc):
        return ""
    return "خدمة «%s» غير مفعّلة لحسابك — راجع الإدارة" % appctl.SVC_AR.get(svc, svc)


def norm(s):
    return str(s or "").translate(_AR_DIGITS).strip()


# ------------------------------------------------------------------ تخزين الربط والحالة
def enabled(repo):
    return repo.setting("tg_emp_requests", "0") == "1"


def _load(repo, key):
    try:
        d = json.loads(repo.setting(key, "{}") or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _save(repo, key, d):
    repo.set_setting(key, json.dumps(d, ensure_ascii=False))


def linked_emp(repo, chat):
    eid = _load(repo, "tg_links").get(str(chat))
    e = repo.employee(eid) if eid else None
    return e if e and e.get("active") else None


def _state(repo, chat):
    s = _load(repo, "tg_state").get(str(chat))
    if s and time.time() - s.get("t", 0) > STATE_TTL:
        return None
    return s


def _set_state(repo, chat, s):
    d = {k: v for k, v in _load(repo, "tg_state").items() if time.time() - v.get("t", 0) <= STATE_TTL}
    if s is None:
        d.pop(str(chat), None)
    else:
        s["t"] = time.time(); d[str(chat)] = s
    _save(repo, "tg_state", d)


# ------------------------------------------------------------------ الإرسال
def _api(token, method, payload, opener=None):
    req = urllib.request.Request("https://api.telegram.org/bot%s/%s" % (token, method), json.dumps(payload).encode("utf-8"), {"Content-Type": "application/json"})
    try:
        return json.loads((opener or (lambda q: urllib.request.urlopen(q, timeout=20).read()))(req).decode("utf-8"))
    except Exception:
        return {"ok": False}


def say(token, chat, text, opener=None, buttons=None):
    p = {"chat_id": chat, "text": text[:4000], "parse_mode": "HTML", "disable_web_page_preview": True}
    if buttons:
        p["reply_markup"] = {"inline_keyboard": buttons}
    return _api(token, "sendMessage", p, opener)


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ------------------------------------------------------------------ إشعار المدير والقرار
def notify_manager(repo, token, chat, kind, rid, text, opener=None):
    say(token, chat, text, opener, [[{"text": "✅ موافقة", "callback_data": "ap:%s:%d" % (kind, rid)}, {"text": "❌ رفض", "callback_data": "rj:%s:%d" % (kind, rid)}]])


def _emp_chat(repo, eid):
    for ch, e in _load(repo, "tg_links").items():
        if e == eid:
            return ch
    return None


def decide(repo, kind, rid, approve, by="تيليجرام"):
    """يطبّق قرار المدير. يرجع (نجح؟، emp_id، وصف). kind: L إجازة، N سلفة، E مشوار، O إضافي."""
    ok_s, bad_s = ("approved", "rejected")
    if kind == "L":
        r = next((x for x in repo.leaves() if x["id"] == rid), None)
        if not r or r["status"] != "pending":
            return False, None, "الطلب غير موجود أو بُتّ فيه"
        try:
            repo.set_leave_status(rid, ok_s if approve else bad_s, by)
        except ValueError as ex:
            return False, r["emp_id"], str(ex)
        return True, r["emp_id"], "إجازة %s من %s إلى %s" % (LEAVE_AR.get(r["kind"], ""), r["start_d"], r["end_d"])
    if kind == "N":
        r = next((x for x in hrx.loan_requests(repo) if x["id"] == rid), None)
        if not r:
            return False, None, "الطلب غير موجود أو بُتّ فيه"
        hrx.decide_loan_request(repo, rid, approve, by)
        return True, r["emp_id"], "سلفة %.2f على %d شهر" % (r["amount"], r["months"])
    if kind == "O":
        from . import otreq
        try:
            r = otreq.decide(repo, rid, approve, by)
        except ValueError as ex:
            return False, None, str(ex)
        if not r:
            return False, None, "الطلب غير موجود أو بُتّ فيه"
        return True, r["emp_id"], "إضافي %s ساعة ليوم %s" % (r["hours"], r["day"])
    if kind == "E":
        r = repo.db.one("SELECT * FROM errands WHERE id=?", (rid,))
        if not r or not errands.decide(repo, rid, approve, by):
            return False, None, "الطلب غير موجود أو بُتّ فيه"
        return True, r["emp_id"], "%s إلى %s" % (ERR_AR.get(r["kind"], "مشوار"), r["place"])
    return False, None, "طلب غير معروف"


def _presser(cb):
    f = cb.get("from") or {}
    return str(f.get("id", "")), ("@" + f["username"]) if f.get("username") else (f.get("first_name") or str(f.get("id", "")))


def _may_decide(token, chat, uid, opener=None):
    """100.39.1: مين بيقدر يضغط «موافقة/رفض»؟ محادثة خاصة مع البوت = صاحبها. مجموعة = مشرفين المجموعة بس
    (قبل كان أي عضو بمجموعة المدير يقدر يعتمد إجازة أو سلفة أو إضافي)."""
    if not chat.startswith("-"):
        return True
    if not uid:
        return False
    r = _api(token, "getChatMember", {"chat_id": chat, "user_id": int(uid) if uid.lstrip("-").isdigit() else uid}, opener)
    return bool(r.get("ok")) and (r.get("result") or {}).get("status") in ("creator", "administrator")


TG_PC = "تيليجرام"                       # 100.41.0: خانة «الجهاز» بسجل التعديلات للي جاي من البوت


def tg_actor(who):
    """100.41.0: «تيليجرام: @username» — مشرف تيليجرام اللي ضغط الزر."""
    return "تيليجرام: %s" % str(who or "؟")[:40]


def on_callback(repo, conf, cb, opener=None):
    """ضغط زرّ. أزرار القرار من المدير فقط؛ أزرار الاختيار (lk/ek) من الموظف المربوط. يرجع 1 إن نُفِّذ شيء.
    100.41.0: كل اللي بيصير هون بينسب للي ضغط الزر (مش لمستخدم سطح المكتب)."""
    repo = _unscoped(repo)
    with repo.acting(tg_actor(_presser(cb)[1]), TG_PC):
        return _on_callback(repo, conf, cb, opener)


def _on_callback(repo, conf, cb, opener=None):
    chat = str((cb.get("message") or {}).get("chat", {}).get("id", ""))
    data = str(cb.get("data", ""))
    token = conf["token"]
    _api(token, "answerCallbackQuery", {"callback_query_id": cb.get("id")}, opener)
    if data[:3] in ("ap:", "rj:"):
        if chat != str(conf["chat"]).strip():
            return 0
        try:
            _, kind, rid = data.split(":"); rid = int(rid)
        except ValueError:
            return 0
        uid, who = _presser(cb)
        if not _may_decide(token, chat, uid, opener):
            say(token, chat, "⛔ %s: الموافقة والرفض لمشرفين المجموعة بس." % _esc(who), opener)
            return 0
        ok, eid, desc = decide(repo, kind, rid, data.startswith("ap:"), tg_actor(who))
        say(token, chat, ("%s — %s" % ("✅ تمت الموافقة" if data.startswith("ap:") else "❌ تم الرفض", _esc(desc))) if ok else "⚠️ " + _esc(desc), opener)
        if ok:
            repo.audit(tg_actor(who), "%s طلب (%s) %s" % ("موافقة على" if data.startswith("ap:") else "رفض", kind, desc))
            ec = _emp_chat(repo, eid)
            if ec:
                say(token, ec, ("✅ تمت الموافقة على طلبك: " if data.startswith("ap:") else "❌ تم رفض طلبك: ") + _esc(desc), opener)
        return 1
    e = linked_emp(repo, chat)
    st = _state(repo, chat)
    if not e or not st:
        return 0
    if data.startswith("lk:") and st.get("step") == "leave_kind" and data[3:] in LEAVE_AR:
        _set_state(repo, chat, {"step": "leave_days", "kind": data[3:]}); say(token, chat, "كم عدد أيام الإجازة؟ (اكتب رقماً)", opener); return 1
    if data.startswith("ek:") and st.get("step") == "errand_kind" and data[3:] in ERR_AR:
        _set_state(repo, chat, {"step": "errand_place", "kind": data[3:]}); say(token, chat, "إلى أين المشوار؟ (اكتب الجهة)", opener); return 1
    return 0


# ------------------------------------------------------------------ رسائل الموظفين
def _fails(repo, chat):
    return _load(repo, "tg_link_fails").get(str(chat), {"n": 0, "until": 0})


def _bump_fail(repo, chat):
    t = time.time(); d = _load(repo, "tg_link_fails")
    # 100.37.1: العدّاد لنافذة LOCK_SEC من آخر خطأ، وتنظيف المحادثات القديمة (كان يبقى ويكبر الإعداد للأبد)
    d = {k: v for k, v in d.items() if isinstance(v, dict) and ((v.get("until") or 0) > t or (v.get("t") or 0) > t - LOCK_SEC)}
    f = dict(d.get(str(chat)) or {"n": 0, "until": 0}); f["n"] = int(f.get("n") or 0) + 1; f["t"] = t
    if f["n"] >= MAX_FAILS:
        f = {"n": 0, "until": t + LOCK_SEC, "t": t}
    d[str(chat)] = f; _save(repo, "tg_link_fails", d)


def _clear_fail(repo, chat):
    """100.37.1: ربط صحيح = يبدأ عدّاد هذه المحادثة من الصفر."""
    d = _load(repo, "tg_link_fails")
    if d.pop(str(chat), None) is not None:
        _save(repo, "tg_link_fails", d)


def _parse_day(txt, today=None):
    today = today or date.today(); t = norm(txt)
    if t in ("اليوم", "اليوم."):
        return today
    if t in ("غدا", "غداً", "بكرة", "بكرا", "غدًا"):
        return today + timedelta(days=1)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t) or re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", t)
    try:
        if m:
            g = [int(x) for x in m.groups()]
            return date(*(g if g[0] > 31 else (g[2], g[1], g[0])))
        m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})", t)
        if m:
            return date(today.year, int(m.group(2)), int(m.group(1)))
    except ValueError:
        pass
    raise ValueError("اكتب التاريخ مثل 2026-12-20 أو «اليوم» أو «غداً»")


def on_message(repo, conf, m, opener=None, today=None):
    """رسالة نصية من محادثة غير محادثة المدير. يرجع 1 إن ردّ البوت.
    100.41.0: طلبات الموظف المربوط بتنسب لـ «موظف: رقمه» (جهازها «تيليجرام»)."""
    repo = _unscoped(repo)
    e = linked_emp(repo, str((m.get("chat") or {}).get("id", "")))
    with repo.acting("موظف: %s" % e["code"] if e else TG_PC, TG_PC):
        return _on_message(repo, conf, m, opener, today)


def _on_message(repo, conf, m, opener=None, today=None):
    chat = str((m.get("chat") or {}).get("id", ""))
    text = norm(m.get("text"))
    token = conf["token"]
    if not chat or not text or (m.get("chat") or {}).get("type") != "private":
        return 0
    parts = text.split()
    cmd = parts[0].split("@")[0].lower() if parts else ""
    reply = lambda t, b=None: (say(token, chat, t, opener, b), 1)[1]
    if cmd == "/link":
        f = _fails(repo, chat)
        if f.get("until", 0) > time.time():
            return reply("🔒 محاولات كثيرة خاطئة. حاول بعد قليل.")
        if len(parts) != 3:
            return reply("اكتب: <code>/link رقم_الموظف الرمز_الشخصي</code>")
        from . import mobile                                   # 100.29.2: قفل لكل موظف مشترك مع ربط الجوال (لا لكل محادثة فقط)
        eid, locked = mobile.check_pin_guarded(repo, parts[1], parts[2])
        if locked:
            _bump_fail(repo, chat); return reply("🔒 محاولات خاطئة كثيرة على رقم هذا الموظف. حاول بعد ساعة.")
        if eid is None:
            _bump_fail(repo, chat); return reply("❌ رقم الموظف أو الرمز غير صحيح.")
        d = {k: v for k, v in _load(repo, "tg_links").items() if v != eid}
        d[chat] = eid; _save(repo, "tg_links", d); _clear_fail(repo, chat)
        e = repo.employee(eid); repo.audit("تيليجرام", "ربط محادثة بالموظف %s" % e["name"])
        return reply("✅ تم الربط يا %s.\n%s" % (_esc(e["name"]), EMP_HELP))
    if cmd in ("/start", "/help"):
        return reply(EMP_HELP)
    e = linked_emp(repo, chat)
    if not e:
        return reply("هذه المحادثة غير مربوطة بموظف.\nأرسل: <code>/link رقم_الموظف الرمز_الشخصي</code>")
    st = _state(repo, chat)
    if cmd == "/cancel":
        _set_state(repo, chat, None); return reply("أُلغي الطلب الجاري.")
    svc = {"/leave": "leave", "/loan": "loan", "/errand": "errand", "/overtime": "ot"}.get(cmd)
    if svc and _svc_off(repo, e["id"], svc):
        _set_state(repo, chat, None); return reply("⛔ " + _esc(_svc_off(repo, e["id"], svc)))
    if cmd == "/leave":
        _set_state(repo, chat, {"step": "leave_kind"})
        return reply("نوع الإجازة؟", [[{"text": v, "callback_data": "lk:" + k}] for k, v in LEAVE_AR.items()])
    if cmd == "/loan":
        _set_state(repo, chat, {"step": "loan_amount"}); return reply("كم مبلغ السلفة؟ (اكتب رقماً)")
    if cmd == "/errand":
        _set_state(repo, chat, {"step": "errand_kind"})
        return reply("نوع المشوار؟", [[{"text": v, "callback_data": "ek:" + k}] for k, v in ERR_AR.items()])
    if cmd == "/overtime":
        from . import otreq
        if not otreq.enabled(repo):
            _set_state(repo, chat, None); return reply("ℹ️ " + otreq.OFF_MSG)
        _set_state(repo, chat, {"step": "ot_day"}); return reply("لأي يوم الإضافي؟ (مثل 2026-12-20 أو «اليوم»)")
    if cmd == "/status":
        return reply(status_text(repo, e))
    if cmd.startswith("/"):
        return reply(EMP_HELP)
    if not st:
        return reply(EMP_HELP)
    return _step(repo, conf, e, chat, st, text, opener, today)


def _step(repo, conf, e, chat, st, text, opener, today):
    token, step = conf["token"], st.get("step")
    reply = lambda t: (say(token, chat, t, opener), 1)[1]
    svc = "leave" if str(step).startswith("leave") else "loan" if str(step).startswith("loan") else "errand" if str(step).startswith("errand") else \
        "ot" if str(step).startswith("ot_") else ""
    if svc and _svc_off(repo, e["id"], svc):                  # أُطفئت الخدمة أثناء إكمال الطلب
        _set_state(repo, chat, None); return reply("⛔ " + _esc(_svc_off(repo, e["id"], svc)))
    try:
        if step == "leave_days":
            n = int(text)
            if not 1 <= n <= 90:
                raise ValueError("عدد الأيام من 1 إلى 90")
            _set_state(repo, chat, {"step": "leave_start", "kind": st["kind"], "days": n}); return reply("من أي تاريخ تبدأ؟ (مثل 2026-12-20 أو «غداً»)")
        if step == "leave_start":
            a = _parse_day(text, today); b = a + timedelta(days=int(st["days"]) - 1)
            from . import mobile
            try:
                mobile.do_leave_request(repo, e["id"], {"kind": st["kind"], "start": a.isoformat(), "end": b.isoformat(), "note": "عبر تيليجرام"})
            except mobile.ApiError as ex:
                raise ValueError(getattr(ex, "msg", None) or str(ex))
            lv = max(repo.leaves(e["id"]), key=lambda x: x["id"]); rid = lv["id"]
            _set_state(repo, chat, None)
            # 100.37.2: عدد الأيام المحسوب فعلاً (السنوية بأيام الدوام بدون العطل) — زي ما بينخصم من الرصيد
            notify_manager(repo, token, conf["chat"], "L", rid, "📝 <b>طلب إجازة</b>\n%s\n%s — %s يوم\nمن %s إلى %s" % (_esc(e["name"]), LEAVE_AR[st["kind"]], lv.get("days", st["days"]), a, b), opener)
            return reply("✅ أُرسل طلب الإجازة للمدير بانتظار الرد.")
        if step == "loan_amount":
            amt = float(text)
            if not 0 < amt <= 1000000:
                raise ValueError("مبلغ غير صالح")
            _set_state(repo, chat, {"step": "loan_months", "amount": amt}); return reply("على كم شهر تُسدَّد؟ (1 إلى 36)")
        if step == "loan_months":
            hrx.add_loan_request(repo, e["id"], st["amount"], int(text), "عبر تيليجرام")
            rid = max(r["id"] for r in hrx.loan_requests(repo) if r["emp_id"] == e["id"])
            _set_state(repo, chat, None)
            notify_manager(repo, token, conf["chat"], "N", rid, "💰 <b>طلب سلفة</b>\n%s\nالمبلغ %.2f على %d شهر" % (_esc(e["name"]), st["amount"], int(text)), opener)
            return reply("✅ أُرسل طلب السلفة للمدير بانتظار الرد.")
        if step == "ot_day":
            d = _parse_day(text, today)
            _set_state(repo, chat, {"step": "ot_hours", "day": d.isoformat()}); return reply("كم ساعة إضافي؟ (مثل 2 أو 1.5)")
        if step == "ot_hours":
            from . import otreq
            rid = otreq.add(repo, e, st["day"], text, "عبر تيليجرام", "telegram", today)
            r = otreq.get(repo, rid)
            _set_state(repo, chat, None)
            notify_manager(repo, token, conf["chat"], "O", rid, "⏱ <b>طلب إضافي</b>\n%s\n%s ساعة ليوم %s" % (_esc(e["name"]), r["hours"], r["day"]), opener)
            return reply("✅ أُرسل طلب الإضافي للمدير بانتظار الرد.")
        if step == "errand_place":
            if not text:
                raise ValueError("اكتب الجهة")
            _set_state(repo, chat, {"step": "errand_back", "kind": st["kind"], "place": text[:100]}); return reply("متى تتوقع الرجوع؟ (بصيغة 14:30)")
        if step == "errand_back":
            from . import mobile                     # نفس قيود تطبيق الجوال: الاستراحة، أقصى مدة، الحد الشهري، الموافقة التلقائية
            try:
                rid = mobile.errand_request(repo, e, {"kind": st["kind"], "place": st["place"], "expected": text, "note": "عبر تيليجرام"}, need_in=False)
            except mobile.ApiError as ex:
                raise ValueError(getattr(ex, "msg", None) or str(ex))
            _set_state(repo, chat, None)
            if (repo.db.one("SELECT status FROM errands WHERE id=?", (rid,)) or {}).get("status") != "pending":
                return reply("✅ تمت الموافقة على المشوار تلقائياً (لا يحتاج موافقة).")
            notify_manager(repo, token, conf["chat"], "E", rid, "🚶 <b>طلب مشوار</b>\n%s\n%s إلى %s\nالرجوع المتوقع %s" % (_esc(e["name"]), ERR_AR[st["kind"]], _esc(st["place"]), text), opener)
            return reply("✅ أُرسل طلب المشوار للمدير بانتظار الرد.")
    except (ValueError, TypeError) as ex:
        return reply("⚠️ %s\nأعد المحاولة أو /cancel" % _esc(ex))
    return reply(EMP_HELP)


def status_text(repo, e):
    lines = []
    for r in repo.leaves(e["id"])[:4]:
        lines.append("إجازة %s %s→%s: %s" % (LEAVE_AR.get(r["kind"], ""), r["start_d"], r["end_d"], {"pending": "⏳ بانتظار الرد", "approved": "✅ معتمدة", "rejected": "❌ مرفوضة"}.get(r["status"], r["status"])))
    for st in ("pending", "approved", "rejected"):
        for r in [x for x in hrx.loan_requests(repo, st) if x["emp_id"] == e["id"]][:2]:
            lines.append("سلفة %.2f: %s" % (r["amount"], {"pending": "⏳ بانتظار الرد", "approved": "✅ معتمدة", "rejected": "❌ مرفوضة"}[st]))
    for r in repo.db.q("SELECT * FROM errands WHERE emp_id=? ORDER BY id DESC", (e["id"],))[:3]:
        lines.append("%s إلى %s: %s" % (ERR_AR.get(r["kind"], "مشوار"), r["place"], {"pending": "⏳ بانتظار الرد", "approved": "✅ معتمد", "rejected": "❌ مرفوض"}.get(r["status"], r["status"])))
    from . import otreq
    for r in [x for x in otreq.requests(repo, None, e["id"]) if x["src"] != "manager"][:3]:
        lines.append("إضافي %s ساعة ليوم %s: %s" % (r["hours"], r["day"], {"pending": "⏳ بانتظار الرد", "approved": "✅ معتمد", "rejected": "❌ مرفوض"}[r["status"]]))
    return "📋 <b>طلباتي</b>\n" + ("\n".join(_esc(x) for x in lines) if lines else "لا توجد طلبات.")


def pending_text(repo, lv=None):
    """للمدير: الطلبات المعلقة كلها. 100.41.0: مبلغ السلفة حسب «صلاحيات الحقول لتقارير تيليجرام» (مخفي ما بينذكر، مقنّع ••••)."""
    from . import fieldperms
    lv = fieldperms.channel(repo) if lv is None else lv
    names = {e["id"]: e["name"] for e in repo.employees_unscoped(False)}
    out = []
    for r in repo.leaves():
        if r["status"] == "pending":
            out.append("📝 %s — إجازة %s %s→%s" % (names.get(r["emp_id"], "؟"), LEAVE_AR.get(r["kind"], ""), r["start_d"], r["end_d"]))
    for r in hrx.loan_requests(repo):
        amt = fieldperms.agg(lv, "loans", "%.2f " % r["amount"], "")
        out.append("💰 %s — سلفة %sعلى %d شهر" % (names.get(r["emp_id"], "؟"), amt, r["months"]))
    for r in repo.db.q("SELECT * FROM errands WHERE status='pending' AND day=?", (date.today().isoformat(),)):
        out.append("🚶 %s — %s إلى %s" % (names.get(r["emp_id"], "؟"), ERR_AR.get(r["kind"], "مشوار"), r["place"]))
    from . import otreq
    for r in otreq.requests(repo, "pending"):
        out.append("⏱ %s — إضافي %s ساعة ليوم %s" % (names.get(r["emp_id"], "؟"), r["hours"], r["day"]))
    return "📋 <b>طلبات بانتظار القرار</b>\n" + ("\n".join(_esc(x) for x in out) if out else "لا يوجد.")
