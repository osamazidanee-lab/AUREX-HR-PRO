"""المهام الآلية: سحب البصمات من كل الأجهزة كل N دقيقة + تنبيه عند انقطاع جهاز (يُرسل لتيليجرام إن كان مضبوطاً)."""
import time, json, threading
from datetime import datetime
from . import tgreport, zkdevice

_alerted = {}          # اسم الجهاز -> وقت آخر تنبيه
ALERT_EVERY = 6 * 3600
DEFAULT_MIN = 30       # 100.26.0: السحب التلقائي كل نصف ساعة افتراضياً
DEFAULT_ON = True      # الاختبارات تطفئه (conftest) حتى لا تحاول نوافذ الاختبار الاتصال بأجهزة وهمية بالخلفية


def auto_on(repo):
    """مفتاح السحب التلقائي (100.26.0): مفعّل افتراضياً؛ إيقافه يوقف السحب الآلي لكل الأجهزة (يبقى «سحب الآن» يدوياً)."""
    return repo.setting("auto_pull_on", "1" if DEFAULT_ON else "0") != "0"


def set_auto(repo, on, minutes=None):
    repo.set_setting("auto_pull_on", "1" if on else "0")
    if minutes is not None:
        repo.set_setting("sync_min", max(1, min(1440, int(minutes))))


def interval(repo):
    """الفترة العامة بالدقائق (0 = السحب التلقائي متوقف)."""
    if not auto_on(repo):
        return 0
    v = int(repo.num_setting("sync_min", 0))
    return v if v > 0 else DEFAULT_MIN


PULL_WORKERS = 4       # 100.39.1: كم جهاز بينسحب بنفس الوقت (كان واحد ورا التاني: 3 أجهزة معلّقة = 90 ثانية قبل الجهاز السليم)
BACKOFF_AFTER = 3      # بعد كم فشل متتالي بيتأجّل الجهاز بالسحب التلقائي
_fails = {}            # معرّف الجهاز -> [عدد الفشل المتتالي، ما بنجرّب قبل (time.time())]
_fails_lock = threading.Lock()


def _backoff_min(n):
    """دقائق التأجيل بعد n فشل متتالي: 5، 10، 20، 40، ثم ساعة كحد أقصى."""
    return min(60, 5 * 2 ** max(0, n - BACKOFF_AFTER))


def _pull_one(repo, d, limit, factory):
    try:
        r = zkdevice.collect(repo, d, limit, factory)
        if r.get("door"):
            return (d["name"], True, "فتح أبواب: %d حركة" % r.get("count", 0))
        from .punchkinds import summary_ar
        det = summary_ar(r.get("kinds") or {})
        return (d["name"], True, "جديد %d بصمة" % r["new"] + (" (%s)" % det if det else ""))
    except Exception as e:
        return (d["name"], False, str(e)[:120])


def sync_all(repo, limit=0, factory=None, opener=None, now=None, only=None, auto=False):
    """يسحب بصمات كل الأجهزة النشطة (أو الأجهزة only فقط). يرجع [(الجهاز، نجح؟، رسالة)] ويحفظ الحالة، ويرسل تنبيهاً عند الفشل.
    100.39.1: الأجهزة بتنسحب بالتوازي (لحد PULL_WORKERS)، وجهاز ما بيرد بينكشف بفحص سريع، والسحب التلقائي (auto)
    بيأجّل الجهاز اللي فشل كذا مرة ورا بعض بدل ما يحاول فيه كل دورة (السحب اليدوي دايماً بيجرّب)."""
    devs = [d for d in repo.devices() if d.get("active", 1) and (d.get("brand") or "").lower() != "dahua" and (only is None or d["id"] in only)]
    slot, todo, tnow = {}, [], time.time()
    for i, d in enumerate(devs):
        with _fails_lock:
            n, until = _fails.get(d["id"], (0, 0))
        if auto and n >= BACKOFF_AFTER and tnow < until:
            from .i18n import T
            slot[i] = (d["name"], False, T("متوقف مؤقتاً بعد %d محاولات فاشلة متتالية، والمحاولة التالية الساعة %s")
                       % (n, datetime.fromtimestamp(until).strftime("%H:%M")))
        else:
            todo.append(i)
    if len(todo) <= 1:
        for i in todo:
            slot[i] = _pull_one(repo, devs[i], limit, factory)
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(PULL_WORKERS, len(todo)), thread_name_prefix="devpull") as ex:
            pull = repo.carry(_pull_one) if hasattr(repo, "carry") else _pull_one       # 100.41.0: نفس الفاعل بخيوط السحب
            futs = {i: ex.submit(pull, repo, devs[i], limit, factory) for i in todo}
            for i, f in futs.items():
                slot[i] = f.result()
    for i in todo:
        did, ok = devs[i]["id"], slot[i][1]
        with _fails_lock:
            if ok:
                _fails.pop(did, None)
            else:
                n = _fails.get(did, (0, 0))[0] + 1
                _fails[did] = (n, time.time() + _backoff_min(n) * 60 if n >= BACKOFF_AFTER else 0)
    res = [slot[i] for i in range(len(devs))]
    stamp = (now or datetime.now()).strftime("%Y-%m-%d %H:%M")
    ok = sum(1 for _, o, _ in res if o)
    repo.set_setting("sync_status", "%s، %d/%d جهاز بنجاح" % (stamp, ok, len(res)) + ("" if ok == len(res) else "، لم يرد: " + "، ".join(n for n, o, _ in res if not o)))
    bad = [(n, m) for n, o, m in res if not o]
    c = tgreport.conf(repo)
    if bad and c["token"] and c["chat"]:
        t = time.time()
        for n, m in bad:
            if t - _alerted.get(n, 0) > ALERT_EVERY:
                _alerted[n] = t
                try:
                    tgreport.send(c["token"], c["chat"], "<b>تعذّر الاتصال بجهاز البصمة</b>: %s\n%s" % (tgreport.esc(n), tgreport.esc(m)), opener)
                except tgreport.SendError:
                    pass
    for n, o, _ in res:
        if o:
            _alerted.pop(n, None)
    return res


def sync_due(repo, now=None):
    mins = interval(repo)
    if mins <= 0:
        return False
    last = repo.setting("sync_last", "")
    now = now or datetime.now()
    try:
        return (now - datetime.strptime(last, "%Y-%m-%d %H:%M:%S")).total_seconds() >= mins * 60
    except ValueError:
        return True


def _last_map(repo):
    try:
        return json.loads(repo.setting("sync_last_dev", "{}")) or {}
    except ValueError:
        return {}


def device_interval(repo, d):
    """فترة سحب الجهاز بالدقائق: فترته الخاصة إن وُجدت، وإلا الفترة العامة (0 = لا سحب تلقائي)."""
    if not auto_on(repo):
        return 0
    own = int(d.get("sync_min") or 0)
    return own if own > 0 else interval(repo)


def due_devices(repo, now=None):
    """الأجهزة التي حان سحبها الآن — كل جهاز حسب فترته (100.10.1)."""
    now = now or datetime.now(); last = _last_map(repo); out = []
    for d in repo.devices():
        if not d.get("active", 1):
            continue
        iv = device_interval(repo, d)
        if iv <= 0:
            continue
        try:
            if (now - datetime.strptime(last.get(str(d["id"]), ""), "%Y-%m-%d %H:%M:%S")).total_seconds() < iv * 60:
                continue
        except ValueError:
            pass
        out.append(d["id"])
    return out


def next_pull(repo, d, now=None):
    """موعد السحب القادم لجهاز «HH:MM» أو «—»."""
    from datetime import timedelta
    iv = device_interval(repo, d); lt = _last_map(repo).get(str(d["id"]), "")
    if iv <= 0:
        return "—"
    try:
        return (datetime.strptime(lt, "%Y-%m-%d %H:%M:%S") + timedelta(minutes=iv)).strftime("%H:%M")
    except ValueError:
        return "الآن"


def time_sync_due(repo, now=None):
    """ضبط ساعة كل الأجهزة مرة يومياً بعد الوقت المحدد (100.10.1)."""
    now = now or datetime.now()
    if repo.setting("time_sync_on", "0") != "1":
        return False
    at = repo.setting("time_sync_at", "06:00") or "06:00"
    return now.strftime("%H:%M") >= at and repo.setting("time_sync_last", "") != now.date().isoformat()


def sync_clocks(repo, factory=None, opener=None, now=None):
    """يضبط ساعة كل الأجهزة النشطة على ساعة هذا الكمبيوتر. يرجع [(الجهاز، نجح؟، رسالة)] ويرسل تنبيهاً بالفاشلة."""
    now = now or datetime.now(); res = []
    for d in repo.devices():
        # أجهزة Dahua مدعومة لفتح الأبواب فقط (zkdevice يرفضها)، فكانت تظهر «لم يرد» وتنبيه تيليجرام كل يوم
        if not d.get("active", 1) or (d.get("brand") or "").strip().lower() == "dahua":
            continue
        try:
            zkdevice.set_time(d, factory); res.append((d["name"], True, "ضُبطت"))
        except Exception as e:
            res.append((d["name"], False, str(e)[:120]))
    ok = sum(1 for _, o, _ in res if o)
    repo.set_setting("time_sync_last", now.date().isoformat())
    repo.set_setting("time_sync_status", "%s، ضُبطت ساعة %d/%d جهاز" % (now.strftime("%Y-%m-%d %H:%M"), ok, len(res)) +
                     ("" if ok == len(res) else "، لم يرد: " + "، ".join(n for n, o, _ in res if not o)))
    c = tgreport.conf(repo); bad = [n for n, o, _ in res if not o]
    if bad and c["token"] and c["chat"]:
        try:
            tgreport.send(c["token"], c["chat"], "<b>تعذّر ضبط ساعة جهاز البصمة</b>: %s" % "، ".join(b.replace("<", "") for b in bad), opener)
        except tgreport.SendError:
            pass
    return res


def _unscoped(repo):
    from .mobile import unscoped
    return unscoped(repo)


JOBS = {"pull": "السحب التلقائي من الأجهزة", "clocks": "ضبط ساعات الأجهزة", "tg_reports": "تقارير تيليجرام المجدولة",
        "pdf_reports": "تقارير PDF المجدولة", "alerts": "تنبيهات الحضور", "docs": "تنبيهات الوثائق", "tg_poll": "بوت تيليجرام",
        "backup": "النسخ الاحتياطي المجدول", "maint": "الصيانة الليلية", "heal": "الصيانة التلقائية", "netlink": "متابعة العنوان الخارجي",
        "ports": "فحص البورتات"}


def job(repo, key):
    """100.41.0: كل تعديل من مهمة آلية بينكتب باسم «النظام» وخانة الجهاز «النظام · اسم المهمة» — مش باسم مستخدم سطح المكتب
    اللي فاتح البرنامج. الطلبات اللي بتوصل من تيليجرام جوّا المهمة بتاخد اسم اللي بعتها (tgreq)."""
    from .repo import SYSTEM_ACTOR
    return repo.acting(SYSTEM_ACTOR, "%s · %s" % (SYSTEM_ACTOR, JOBS.get(key, key)))


def tick(repo, limit=0, factory=None, opener=None, now=None):
    """يُستدعى كل دقيقة من النافذة الرئيسية (في خيط): يسحب ما حان من الأجهزة (كل جهاز بفترته)، يضبط الساعات يومياً،
    يكشف التلاعب، ويرسل التقارير المستحقة."""
    repo = _unscoped(repo)          # التقارير والتنبيهات وطلبات تيليجرام لكل الموظفين، لا لأقسام مستخدم سطح المكتب
    with job(repo, "pull"):
        return _tick(repo, limit, factory, opener, now)


def _tick(repo, limit, factory, opener, now):
    out = {"sync": None, "reports": []}
    now = now or datetime.now()
    due = due_devices(repo, now)
    if due:
        stamp = now.strftime("%Y-%m-%d %H:%M:%S"); last = _last_map(repo)
        for i in due:
            last[str(i)] = stamp
        repo.set_setting("sync_last_dev", json.dumps(last)); repo.set_setting("sync_last", stamp)
        out["sync"] = sync_all(repo, limit, factory, opener, now, only=set(due), auto=True)
        try:
            from . import anomalies
            out["tamper"] = anomalies.alert_new(repo, now, opener)
        except Exception:
            pass
    if time_sync_due(repo, now):
        with job(repo, "clocks"):
            out["clocks"] = sync_clocks(repo, factory, opener, now)
    with job(repo, "tg_reports"):
        out["reports"] = tgreport.run_due(repo, now, opener)
    try:                                               # 100.41.0: تقارير PDF مجدولة من إعدادات «التقارير»
        from . import replayout
        with job(repo, "pdf_reports"):
            out["pdf_reports"] = replayout.run_due(repo, now, opener)
    except Exception:
        pass
    try:
        with job(repo, "alerts"):
            out["alerts"] = attendance_alerts(repo, now, opener)
    except Exception:
        pass
    try:
        with job(repo, "docs"):
            out["docs"] = doc_alerts(repo, now, opener)
    except Exception:
        pass
    try:
        with job(repo, "tg_poll"):
            tgreport.poll_commands(repo, opener)
    except Exception:
        pass
    return out


def _doc_bucket(left, days):
    """مرحلة التنبيه: منتهية ← خلال أسبوع ← خلال المدة المختارة. كل وثيقة بتوصل رسالة مرة وحدة بكل مرحلة."""
    if left < 0:
        return "x"
    if left <= 7:
        return "7"
    return "n" if left <= days else ""


def doc_alerts(repo, now=None, opener=None):
    """100.37.3: رسالة تيليجرام تلقائية قبل انتهاء الوثائق (الهوية/الإقامة، الجواز، تصريح العمل، الفحص الطبي، العقد،
    نهاية التجربة). بتنبعت بعد الساعة 8 الصبح، وكل وثيقة بتنذكر مرة عند دخولها المدة، ومرة قبل أسبوع، ومرة لما تنتهي —
    فلو البرنامج كان مسكّر يوم الموعد، الرسالة بتوصل أول ما ينفتح بدل ما تضيع."""
    from . import hrx
    repo = _unscoped(repo)
    if repo.setting("tg_doc_alert", "0") != "1":
        return []
    c = tgreport.conf(repo); now = now or datetime.now()
    if not (c["token"] and c["chat"]) or now.hour < 8:
        return []
    days = max(7, min(365, int(float(repo.num_setting("tg_doc_days", 30) or 30))))
    try:
        sent = json.loads(repo.setting("tg_doc_sent", "{}"))
    except ValueError:
        sent = {}
    rows = hrx.doc_rows(repo, now.date(), days, extra=(("probation_end", "نهاية فترة التجربة"),))
    new, keep = [], {}
    for r in rows:
        key = "%s:%s:%s" % (r["emp_id"], r["key"], r["date"]); b = _doc_bucket(r["left"], days)
        if not b:
            continue
        keep[key] = sent.get(key, "")
        if b not in keep[key]:
            new.append((r, key, b))
    if not new:
        if keep != sent:
            repo.set_setting("tg_doc_sent", json.dumps(keep))
        return []
    esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def line(r):
        when = ("انتهت من %d يوم" % -r["left"]) if r["left"] < 0 else ("تنتهي اليوم" if r["left"] == 0 else "باقي %d يوم" % r["left"])
        return "• %s · %s (%s) · %s" % (esc(r["name"]), esc(r["kind"]), r["date"], when)
    gone = [x for x in new if x[0]["left"] < 0]; soon = [x for x in new if x[0]["left"] >= 0]
    parts = []
    if gone:
        parts.append("<b>وثائق منتهية</b>\n" + "\n".join(line(r) for r, _, _ in gone))
    if soon:
        parts.append("<b>وثائق قرّب انتهاؤها</b>\n" + "\n".join(line(r) for r, _, _ in soon))
    text = "\n\n".join(parts)
    if len(text) > 3800:
        text = text[:3800] + "\n…"
    try:
        tgreport.send(c["token"], c["chat"], text, opener)
    except tgreport.SendError as e:
        repo.set_setting("tg_last_error", "%s تنبيه وثائق: %s" % (now.strftime("%Y-%m-%d %H:%M"), e))
        return []
    for r, key, b in new:
        keep[key] = keep.get(key, "") + b
    repo.set_setting("tg_doc_sent", json.dumps(keep))
    return [("docs", len(new))]


def attendance_alerts(repo, now=None, opener=None):
    """تنبيهات فورية: (1) موظف وصل متأخراً، (2) لم يبصم بعد مرور N ساعة على بداية دوامه. مرة واحدة لكل موظف في اليوم."""
    from . import attendance as A
    repo = _unscoped(repo)
    c = tgreport.conf(repo); now = now or datetime.now()
    if not (c["token"] and c["chat"]):
        return []
    late_on = repo.setting("tg_late_alert", "0") == "1"; nh = float(repo.num_setting("tg_noshow_h", 0))
    if not late_on and nh <= 0 and repo.setting("tg_forgot_alert", "0") != "1":
        return []
    day = now.date().isoformat()
    try:
        st = json.loads(repo.setting("tg_alerts_sent", "{}"))
    except ValueError:
        st = {}
    if st.get("day") != day:
        st = {"day": day, "ids": []}
    late, miss, forgot = [], [], []
    forgot_on = repo.setting("tg_forgot_alert", "0") == "1"
    for r in A.month_all(repo, now.strftime("%Y-%m"), None, now.date()):
        row = next((x for x in r["rows"] if x["date"] == day), None)
        if not row:
            continue
        e, key, sh = r["emp"], str(r["emp"]["id"]), {**A.DEFAULT_SHIFT, **{k: v for k, v in (r["shift"] or {}).items() if v is not None}}
        start, end, nowm = A._m(sh["start_t"]), A._m(sh["end_t"]), now.hour * 60 + now.minute
        if row["first"] and row["kind"] in ("late", "present", "incomplete"):
            fm = int(row["first"][:2]) * 60 + int(row["first"][3:5])
            if late_on and fm - start > int(sh["grace_min"]) and "late:" + key not in st["ids"]:
                late.append((e["name"], row["first"], fm - start, key))
            if forgot_on and row["kind"] == "incomplete" and nowm >= end + 60 and "forgot:" + key not in st["ids"]:
                forgot.append((e["name"], row["first"], key))
        elif nh > 0 and row["kind"] == "pending" and "miss:" + key not in st["ids"] and nowm >= start + nh * 60:
            miss.append((e["name"], "%02d:%02d" % divmod(start, 60), key))
    out = []
    esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    msgs = []
    if late:
        msgs.append(("late", late, "<b>تأخر عن الدوام</b>\n" + "\n".join("• %s، بصم %s (تأخير %d د)" % (esc(n), f, m) for n, f, m, _ in late)))
    if miss:
        msgs.append(("miss", miss, "<b>لم يحضر بعد %s ساعة من بداية الدوام</b>\n" % ("%g" % nh) + "\n".join("• %s، دوامه %s" % (esc(n), s) for n, s, _ in miss)))
    if forgot:
        msgs.append(("forgot", forgot, "<b>نسي البصمة (دخول بلا خروج)</b>\n" + "\n".join("• %s، دخل %s" % (esc(n), f) for n, f, _ in forgot)))
    for kind, items, text in msgs:
        try:
            tgreport.send(c["token"], c["chat"], text, opener)
            st["ids"] += ["%s:%s" % (kind, it[-1]) for it in items]; out.append((kind, len(items)))
        except tgreport.SendError as e:
            repo.set_setting("tg_last_error", "%s تنبيه: %s" % (now.strftime("%Y-%m-%d %H:%M"), e))
    repo.set_setting("tg_alerts_sent", json.dumps(st))
    return out
