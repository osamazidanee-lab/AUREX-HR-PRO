"""كشف التلاعب بالبصمة (100.10.1). ثلاثة أنماط مشبوهة من سجل البصمات نفسه:
  buddy     — «بصمة عن زميل»: موظفان مختلفان يبصمان على نفس الجهاز بفارق ثوانٍ قليلة (افتراضياً ≤ 15 ثانية).
              مرة واحدة قد تكون طابوراً عادياً؛ تكرار نفس الزوج عدة أيام هو المؤشر القوي.
  teleport  — «تنقّل مستحيل»: نفس الموظف يبصم على جهازين مختلفين بفارق دقائق قليلة (افتراضياً ≤ 3).
  excessive — «بصمات غير منطقية»: عدد بصمات الموظف في يوم واحد أكثر من الحد (افتراضياً 6).
كل ذلك مؤشرات للمراجعة وليس حكماً: النتيجة قائمة حالات مع درجة (عالية/متوسطة)."""
import json
from collections import defaultdict
from datetime import datetime

from .i18n import T as _T

KINDS = {"buddy": "بصمة عن زميل", "teleport": "تنقّل مستحيل بين جهازين", "excessive": "بصمات كثيرة غير منطقية"}
MIN_RATIO, HIGH_RATIO = 0.25, 0.5          # نسبة أيام التزامن إلى أيام الحضور المشترك
DEFAULTS = {"buddy_sec": 15, "teleport_min": 3, "max_per_day": 6, "pair_repeat": 3}


def _ts(v):
    try:
        return datetime.strptime(str(v)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def conf(repo):
    out = {}
    for k, d in DEFAULTS.items():
        try:
            out[k] = int(repo.num_setting("tamper_" + k, d))
        except (TypeError, ValueError):
            out[k] = d
    return out


def detect(punches, names=None, devices=None, buddy_sec=15, teleport_min=3, max_per_day=6, pair_repeat=3, door_ids=()):
    """punches: [{code, ts, device_id}]. يرجع (الحالات، ملخص الأزواج).
    الحالة: {kind, level, ts, codes, names, device, detail}. level = high أو medium."""
    names, devices = names or {}, devices or {}
    rows = [(str(p["code"]), _ts(p["ts"]), int(p.get("device_id") or 0)) for p in punches]
    rows = [r for r in rows if r[1] is not None and r[2] not in door_ids]
    cases = []
    # 1) بصمة عن زميل
    by_dev = defaultdict(list)
    for code, t, dev in rows:
        by_dev[dev].append((t, code))
    pairs = defaultdict(list)
    if buddy_sec > 0:
        for dev, lst in by_dev.items():
            lst.sort()
            for (t1, c1), (t2, c2) in zip(lst, lst[1:]):
                gap = (t2 - t1).total_seconds()
                if c1 != c2 and 0 <= gap <= buddy_sec:
                    key = tuple(sorted((c1, c2)))
                    pairs[key].append((t2, dev, gap))
    # الأيام التي حضر فيها كل موظف على كل جهاز — لحساب «نسبة التزامن»: زوج يبصم معاً بالصدفة في طابور مزدحم
    # يتزامن في أيام قليلة من أيام حضوره، أما من يبصم عن زميله فيتزامن معه في أغلب الأيام.
    present = defaultdict(set)
    for code, t, dev in rows:
        present[(code, dev)].add(t.date())
    pair_summary, noise = [], 0
    for key, hits in pairs.items():
        days = sorted({h[0].date().isoformat() for h in hits})
        both = set()
        for dev in {h[1] for h in hits}:
            both |= present[(key[0], dev)] & present[(key[1], dev)]
        ratio = len(days) / float(max(1, len(both)))
        # عيّنة صغيرة (تزامن يومين من 4 مثلاً) تحدث بالصدفة بين عشرات الأزواج — لا نعرض إلا ما تكرر pair_repeat أيام (3 افتراضياً)
        if len(days) < pair_repeat or ratio < MIN_RATIO:
            noise += len(hits); continue                      # تزامن عابر (طابور): لا يُعرض
        level = "high" if ratio >= HIGH_RATIO else "medium"
        pair_summary.append({"codes": key, "names": [names.get(c, c) for c in key], "times": len(hits), "days": len(days),
                             "both": len(both), "ratio": round(ratio, 2), "level": level})
        for t, dev, gap in hits:
            cases.append({"kind": "buddy", "level": level, "ts": t.strftime("%Y-%m-%d %H:%M:%S"), "codes": list(key),
                          "names": [names.get(c, c) for c in key], "device": devices.get(dev, str(dev)),
                          "detail": _T("فارق %d ثانية · تزامنا %d من %d يوم حضرا فيه (%d%%)") % (gap, len(days), len(both), ratio * 100)})
    pair_summary.sort(key=lambda x: (x["level"] != "high", -x["ratio"], -x["days"]))
    detect.noise = noise
    # 2) تنقّل مستحيل + 3) بصمات كثيرة
    by_emp = defaultdict(list)
    for code, t, dev in rows:
        by_emp[code].append((t, dev))
    for code, lst in by_emp.items():
        lst.sort()
        if teleport_min > 0:
            for (t1, d1), (t2, d2) in zip(lst, lst[1:]):
                gap = (t2 - t1).total_seconds()
                if d1 != d2 and 0 < gap <= teleport_min * 60:
                    cases.append({"kind": "teleport", "level": "high" if gap <= 60 else "medium", "ts": t2.strftime("%Y-%m-%d %H:%M:%S"), "codes": [code],
                                  "names": [names.get(code, code)], "device": "%s ← %s" % (devices.get(d2, d2), devices.get(d1, d1)),
                                  "detail": "بصم على جهازين مختلفين بفارق %s" % ("%d ثانية" % gap if gap < 60 else "%.1f دقيقة" % (gap / 60))})
        if max_per_day > 0:
            per_day = defaultdict(int)
            for t, _ in lst:
                per_day[t.date().isoformat()] += 1
            for day, n in per_day.items():
                if n > max_per_day:
                    cases.append({"kind": "excessive", "level": "high" if n >= max_per_day * 2 else "medium", "ts": day + " 00:00:00", "codes": [code],
                                  "names": [names.get(code, code)], "device": "", "detail": "%d بصمة في يوم واحد (الحد %d)" % (n, max_per_day)})
    cases.sort(key=lambda c: (c["level"] != "high", c["ts"]), reverse=False)
    return cases, pair_summary


def scan(repo, a, b):
    """يفحص بصمات الفترة [a, b] (تواريخ) من القاعدة بإعدادات البرنامج."""
    from datetime import timedelta
    c = conf(repo)
    ps = repo.punches(a.isoformat() + " 00:00:00", (b + timedelta(days=1)).isoformat() + " 00:00:00")
    names = {str(e["code"]): e["name"] for e in repo.employees(False)}
    devs = repo.devices()
    door = {d["id"] for d in devs if (d.get("punch_mode") or "attendance") == "door"}
    ps = [p for p in ps if (p.get("source") or "sync") not in ("manual",)]       # البصمة اليدوية لا تُفحص
    return detect(ps, names, {d["id"]: d["name"] for d in devs}, c["buddy_sec"], c["teleport_min"], c["max_per_day"], c["pair_repeat"], door)


def alert_new(repo, now=None, opener=None):
    """بعد كل سحب تلقائي: يرسل لتيليجرام الحالات عالية الخطورة الجديدة اليوم (مرة واحدة لكل حالة)."""
    from . import tgreport
    if repo.setting("tamper_alert", "1") != "1":
        return []
    c = tgreport.conf(repo)
    if not (c["token"] and c["chat"]):
        return []
    now = now or datetime.now(); day = now.date()
    # 100.51.1: «بصمة عن زميل» ما بتنعرض إلا إذا تكررت pair_repeat أيام (3) — فحص يوم واحد كان مستحيل يلاقيها،
    # فالتنبيه ما كان يطلع أبداً. بنفحص آخر 30 يوم وبننبّه بس على حالات اليوم.
    from datetime import timedelta
    cases, _ = scan(repo, day - timedelta(days=30), day)
    cases = [x for x in cases if str(x.get("ts", ""))[:10] == day.isoformat()]
    try:
        sent = json.loads(repo.setting("tamper_sent", "{}"))
    except ValueError:
        sent = {}
    if sent.get("day") != day.isoformat():
        sent = {"day": day.isoformat(), "keys": []}
    new = []
    for x in cases:
        if x["level"] != "high":
            continue
        key = "%s|%s|%s" % (x["kind"], ",".join(x["codes"]), x["ts"][:16])
        if key not in sent["keys"]:
            sent["keys"].append(key); new.append(x)
    if new:
        esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;")
        text = "<b>تنبيه: نمط بصمة مشبوه</b>\n" + "\n".join("• %s · %s (%s) %s" % (KINDS[x["kind"]], esc(" و ".join(x["names"])), x["ts"][11:16], esc(x["detail"])) for x in new[:15])
        try:
            tgreport.send(c["token"], c["chat"], text, opener)
        except tgreport.SendError:
            return []
    repo.set_setting("tamper_sent", json.dumps(sent))
    return new
