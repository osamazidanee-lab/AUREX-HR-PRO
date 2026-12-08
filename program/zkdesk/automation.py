"""المهام الآلية: سحب البصمات من كل الأجهزة كل N دقيقة + تنبيه عند انقطاع جهاز (يُرسل لتيليجرام إن كان مضبوطاً)."""
import time, json
from datetime import datetime
from . import tgreport, zkdevice

_alerted = {}          # اسم الجهاز -> وقت آخر تنبيه
ALERT_EVERY = 6 * 3600


def sync_all(repo, limit=0, factory=None, opener=None, now=None):
    """يسحب بصمات كل الأجهزة النشطة. يرجع [(الجهاز، نجح؟، رسالة)] ويحفظ الحالة، ويرسل تنبيهاً عند الفشل."""
    res = []
    for d in repo.devices():
        if not d.get("active", 1):
            continue
        try:
            r = zkdevice.collect(repo, d, limit, factory)
            res.append((d["name"], True, "جديد %d بصمة" % r["new"]))
        except Exception as e:
            res.append((d["name"], False, str(e)[:120]))
    stamp = (now or datetime.now()).strftime("%Y-%m-%d %H:%M")
    ok = sum(1 for _, o, _ in res if o)
    repo.set_setting("sync_status", "%s — %d/%d جهاز بنجاح" % (stamp, ok, len(res)) + ("" if ok == len(res) else " ⚠️ " + "، ".join(n for n, o, _ in res if not o)))
    bad = [(n, m) for n, o, m in res if not o]
    c = tgreport.conf(repo)
    if bad and c["token"] and c["chat"]:
        t = time.time()
        for n, m in bad:
            if t - _alerted.get(n, 0) > ALERT_EVERY:
                _alerted[n] = t
                try:
                    tgreport.send(c["token"], c["chat"], "⚠️ <b>تعذّر الاتصال بجهاز البصمة</b>: %s\n%s" % (n.replace("<", ""), m.replace("<", "")), opener)
                except tgreport.SendError:
                    pass
    for n, o, _ in res:
        if o:
            _alerted.pop(n, None)
    return res


def sync_due(repo, now=None):
    mins = int(repo.num_setting("sync_min", 0))
    if mins <= 0:
        return False
    last = repo.setting("sync_last", "")
    now = now or datetime.now()
    try:
        return (now - datetime.strptime(last, "%Y-%m-%d %H:%M:%S")).total_seconds() >= mins * 60
    except ValueError:
        return True


def tick(repo, limit=0, factory=None, opener=None, now=None):
    """يُستدعى كل دقيقة من النافذة الرئيسية (في خيط): يسحب إن حان الوقت ويرسل التقارير المستحقة."""
    out = {"sync": None, "reports": []}
    now = now or datetime.now()
    if sync_due(repo, now):
        repo.set_setting("sync_last", now.strftime("%Y-%m-%d %H:%M:%S"))
        out["sync"] = sync_all(repo, limit, factory, opener, now)
    out["reports"] = tgreport.run_due(repo, now, opener)
    try:
        out["alerts"] = attendance_alerts(repo, now, opener)
    except Exception:
        pass
    try:
        tgreport.poll_commands(repo, opener)
    except Exception:
        pass
    return out


def attendance_alerts(repo, now=None, opener=None):
    """تنبيهات فورية: (1) موظف وصل متأخراً، (2) لم يبصم بعد مرور N ساعة على بداية دوامه. مرة واحدة لكل موظف في اليوم."""
    from . import attendance as A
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
        msgs.append(("late", late, "⏰ <b>تأخر عن الدوام</b>\n" + "\n".join("• %s — بصم %s (تأخير %d د)" % (esc(n), f, m) for n, f, m, _ in late)))
    if miss:
        msgs.append(("miss", miss, "❌ <b>لم يحضر بعد %s ساعة من بداية الدوام</b>\n" % ("%g" % nh) + "\n".join("• %s — دوامه %s" % (esc(n), s) for n, s, _ in miss)))
    if forgot:
        msgs.append(("forgot", forgot, "🕓 <b>نسي البصمة (دخول بلا خروج)</b>\n" + "\n".join("• %s — دخل %s" % (esc(n), f) for n, f, _ in forgot)))
    for kind, items, text in msgs:
        try:
            tgreport.send(c["token"], c["chat"], text, opener)
            st["ids"] += ["%s:%s" % (kind, it[-1]) for it in items]; out.append((kind, len(items)))
        except tgreport.SendError as e:
            repo.set_setting("tg_last_error", "%s تنبيه: %s" % (now.strftime("%Y-%m-%d %H:%M"), e))
    repo.set_setting("tg_alerts_sent", json.dumps(st))
    return out
