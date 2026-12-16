"""100.29.0 — بيانات الشاشة الرئيسية بالتصميم المعتمد (مطابق للصورة): حضور الأسبوع، بانتظار قرارك، الأمان والشبكة،
أجهزة البصمة مع موعد السحب التالي. (المناوبون الآن ونسبة الحضور من liveboard.snapshot مباشرة.)
كل الدوال قراءة فقط وخفيفة، وتُستدعى من خيط خلفي؛ أي خطأ في مصدر واحد لا يُسقط البقية."""
from datetime import date, datetime, timedelta



def _safe(fn, default):
    try:
        return fn()
    except Exception:
        return default


def offline_devices(repo, hours=2, now=None):
    """أجهزة بصمة فعّالة لم تُسحب منذ أكثر من ساعتين (أو لم تُسحب أبداً)."""
    now = now or datetime.now()
    out = []
    for d in _safe(repo.devices, []):
        if not int(d.get("active", 1) or 0):
            continue
        ls = str(d.get("last_sync") or "")
        try:
            stale = (now - datetime.strptime(ls[:16], "%Y-%m-%d %H:%M")) > timedelta(hours=hours)
        except ValueError:
            stale = True
        if stale:
            out.append(d.get("name") or d.get("ip") or "")
    return out


def smart_alerts(repo, today=None):
    """تنبيهات تحتاج قراراً قبل أن تصير مشكلة: [(level, text_ar, fmt_arg, target_key)] — level: red/amber/violet."""
    from . import hrx
    today = today or date.today()
    out = []
    gone, soon, _pending = _safe(lambda: hrx.alerts(repo, today), (0, 0, 0))
    if gone:
        out.append(("red", "وثائق منتهية: %d", gone, "followup"))
    offline = offline_devices(repo)
    if offline:
        out.append(("amber", "أجهزة بصمة لم تُسحب منذ ساعتين: %d", len(offline), "devices"))
    if soon:
        out.append(("violet", "وثائق تنتهي خلال 60 يوماً: %d", soon, "followup"))
    try:
        lim = (today + timedelta(days=30)).isoformat(); t = today.isoformat()
        n = sum(1 for c in repo.contracts() if (c.get("status") or "active") == "active" and t <= str(c.get("end_d") or "")[:10] <= lim)
        if n:
            out.append(("violet", "عقود عمل تنتهي خلال 30 يوماً: %d", n, "contracts"))
    except Exception:
        pass
    return out


def week_attendance(repo, today=None):
    """حضور آخر 7 أيام: [(YYYY-MM-DD، عدد الموظفين الذين بصموا)] من الأقدم للأحدث."""
    today = today or date.today(); start = today - timedelta(days=6)
    days = [start + timedelta(days=k) for k in range(8)]
    # 100.39.0: استعلام واحد بدل سبعة (رحلة واحدة للسيرفر على الشبكة) — عدّ مميّز لكل يوم ضمن مسح واحد لنطاق الأسبوع.
    cols = ", ".join("COUNT(DISTINCT CASE WHEN ts>=? AND ts<? THEN code END) AS d%d" % k for k in range(7))
    args = [x for k in range(7) for x in (days[k].isoformat(), days[k + 1].isoformat())] + [days[0].isoformat(), days[7].isoformat()]
    r = repo.db.one("SELECT %s FROM punches WHERE ts>=? AND ts<?" % cols, tuple(args)) or {}
    return [(days[k].isoformat(), int(r["d%d" % k] or 0)) for k in range(7)]


MONTHS = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر")


def payday(repo, today=None):
    """أقرب موعد صرف رواتب (يوم الصرف الأكثر شيوعاً بين الموظفين، 28 افتراضياً): (التاريخ، الأيام المتبقية)."""
    import calendar
    today = today or date.today()
    days = [int(r["pay_day"] or 28) for r in repo.db.q("SELECT pay_day FROM employees WHERE active=1")] or [28]
    pd_ = max(set(days), key=days.count)
    y, m = today.year, today.month
    for _ in range(2):
        d = date(y, m, min(pd_, calendar.monthrange(y, m)[1]))
        if d >= today:
            return d, (d - today).days
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return today, 0


def pending_panel(repo, today=None):
    """«بانتظار قرارك»: [{icon, title, sub, value, target, chip}] — chip=True يعني قيمة نصية (مثل «17 يوم»)."""
    from . import esign, hrx
    today = today or date.today(); out = []
    _g, _s, pending = _safe(lambda: hrx.alerts(repo, today), (0, 0, 0))
    out.append({"icon": "leave", "title": "طلبات إجازة", "sub": "بانتظار الموافقة", "value": pending, "target": "leaves"})
    docs = sum(1 for d in _safe(lambda: esign._all(repo), []) if d.get("status") == "pending")
    out.append({"icon": "report", "title": "مستندات للتوقيع", "sub": "عقود وتعهدات", "value": docs, "target": "esign"})
    d, left = _safe(lambda: payday(repo, today), (today, 0))
    out.append({"icon": "wallet", "title": "رواتب %s" % MONTHS[d.month - 1], "sub": "موعد الصرف %d %s" % (d.day, MONTHS[d.month - 1]),
                "value": left, "target": "payroll", "chip": True})
    loans = len(_safe(lambda: hrx.loan_requests(repo), []))
    if loans:
        out.append({"icon": "money", "title": "طلبات سلف", "sub": "من تطبيق الجوال", "value": loans, "target": "loans"})
    from . import otreq                                     # 100.38.0: طلبات الإضافي بتستنى قرارك
    ots = _safe(lambda: otreq.pending_count(repo) if otreq.enabled(repo) else 0, 0)
    if ots:
        out.append({"icon": "shift", "title": "طلبات إضافي", "sub": "بانتظار الاعتماد", "value": ots, "target": "overtime"})
    for level, text, n, target in _safe(lambda: smart_alerts(repo, today), []):
        if target != "devices":
            out.append({"icon": "alert", "title": text.split(":")[0], "sub": "تنبيه ذكي", "value": n, "target": target})
    return out


def security_panel(repo):
    """«الأمان والشبكة»: محاولات الاختراق المحظورة اليوم، العناوين المحظورة، والجوالات المرتبطة."""
    from . import shield
    st = _safe(lambda: shield.Shield(repo).stats(), {"attempts": 0, "bans_today": 0, "banned": 0})
    phones = 0
    for k in ("mobile_emp_devices", "mobile_devices"):
        phones += len(_safe(lambda k=k: repo._json_setting(k, {}), {}) or {})
    return {"attempts": int(st.get("attempts", 0)), "banned": int(st.get("banned", 0)), "phones": phones}


def devices_panel(repo, now=None):
    """«أجهزة البصمة»: الاسم، العنوان، متصل (سُحب خلال ساعتين)، بصمات اليوم، وموعد السحب التالي."""
    from . import automation
    now = now or datetime.now(); day = now.date(); nxt = (day + timedelta(days=1)).isoformat()
    counts = {}
    for r in _safe(lambda: repo.db.q("SELECT device_id, COUNT(*) AS n FROM punches WHERE ts>=? AND ts<? GROUP BY device_id", (day.isoformat(), nxt)), []):
        counts[r["device_id"]] = int(r["n"] or 0)
    last = _safe(lambda: automation._last_map(repo), {}); out, nexts = [], []
    for d in _safe(repo.devices, []):
        if not int(d.get("active", 1) or 0):
            continue
        ls = str(d.get("last_sync") or "")
        try:
            online = (now - datetime.strptime(ls[:16], "%Y-%m-%d %H:%M")) <= timedelta(hours=2)
        except ValueError:
            online = False
        out.append({"name": d.get("name") or "", "ip": d.get("ip") or "", "online": online, "today": counts.get(d["id"], 0)})
        iv = _safe(lambda d=d: automation.device_interval(repo, d), 0)
        if iv > 0:
            try:
                nexts.append(datetime.strptime(last.get(str(d["id"]), ""), "%Y-%m-%d %H:%M:%S") + timedelta(minutes=iv))
            except ValueError:
                nexts.append(now)
    return {"devices": out, "interval": _safe(lambda: automation.interval(repo), 0),
            "next": min(nexts).strftime("%Y-%m-%d %H:%M:%S") if nexts else ""}


def phones_panel(repo, now=None):
    """100.31.0 — «الجوالات المتصلة»: كل جوال مرتبط (مدير/موظف) — داخل الشركة أم من الخارج، آخر نشاط، والصلاحيات؛
    ومحاولات الاختراق المحظورة اليوم. قراءة فقط من الإعدادات (لا اتصال بالجوالات)."""
    import json
    from . import mobile, shield
    now = now or datetime.now(); nets = _safe(lambda: mobile.lan_nets(repo), ())
    out = []
    for key, kind in (("mobile_devices", "mgr"), ("mobile_emp_devices", "emp")):
        try:
            devs = json.loads(repo.setting(key, "{}") or "{}")
        except ValueError:
            devs = {}
        for did, d in (devs or {}).items():
            if not isinstance(d, dict):
                continue
            ip = str(d.get("ip") or ""); seen = str(d.get("last_seen") or "")
            inside = bool(_safe(lambda: mobile.is_lan(ip, nets), False)) if ip else True
            try:
                ago = int((now - datetime.strptime(seen[:16], "%Y-%m-%d %H:%M")).total_seconds() // 60)
            except ValueError:
                ago = None
            out.append({"id": did, "kind": kind, "name": d.get("name") or "", "dev": d.get("dev") or "", "ip": ip, "inside": inside,
                        "active": bool(d.get("active", True)), "ago": ago, "perms": list(d.get("perms") or []) if kind == "mgr" else []})
    out.sort(key=lambda x: (not x["active"], x["ago"] if x["ago"] is not None else 10 ** 9))
    st = _safe(lambda: shield.Shield(repo).stats(), {"attempts": 0, "banned": 0})
    act = [x for x in out if x["active"]]
    return {"list": out, "inside": sum(1 for x in act if x["inside"]), "outside": sum(1 for x in act if not x["inside"]),
            "mgr": sum(1 for x in act if x["kind"] == "mgr"), "attempts": int(st.get("attempts", 0)), "banned": int(st.get("banned", 0))}


def backup_panel():
    """100.31.0 — آخر نسختين احتياطيتين (الاسم، الوقت، الحجم بالكيلوبايت)."""
    from . import backup
    return [{"name": n, "at": t, "kb": kb} for n, t, kb, _fp in _safe(backup.list_backups, [])[:2]]


def docs_panel(repo, today=None, days=30):
    """100.31.0 — وثائق وعقود تنتهي خلال 30 يوماً: [(الموظف، نوع الوثيقة، الأيام المتبقية)] الأقرب أولاً."""
    today = today or date.today(); lim = (today + timedelta(days=days)).isoformat(); t = today.isoformat(); out = []
    from .hrx import DOC_KINDS
    kinds = DOC_KINDS                                       # 100.37.3: + تصريح العمل والفحص الطبي
    for r in _safe(lambda: repo.db.q("SELECT name_ar, %s FROM employees WHERE active=1" % ", ".join(k for k, _ in kinds)), []):
        for k, label in kinds:
            v = str(r.get(k) or "")
            if len(v) == 10 and t <= v <= lim:
                out.append({"name": r.get("name_ar") or "", "kind": label, "days": (date.fromisoformat(v) - today).days})
    out.sort(key=lambda x: x["days"])
    return out[:6]


def collect(repo, today=None):
    """كل بيانات البطاقات دفعة وحدة (لخيط خلفي واحد)؛ فشل مصدر لا يُسقط البقية."""
    return {"week": _safe(lambda: week_attendance(repo, today), []), "pending": _safe(lambda: pending_panel(repo, today), []),
            "security": _safe(lambda: security_panel(repo), {"attempts": 0, "banned": 0, "phones": 0}),
            "devices": _safe(lambda: devices_panel(repo), {"devices": [], "interval": 0, "next": ""}),
            "phones": _safe(lambda: phones_panel(repo), {"list": [], "inside": 0, "outside": 0, "mgr": 0, "attempts": 0, "banned": 0}),
            "backup": _safe(backup_panel, []), "docs": _safe(lambda: docs_panel(repo, today), [])}

