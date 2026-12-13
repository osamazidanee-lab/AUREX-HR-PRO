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
    today = today or date.today(); start = today - timedelta(days=6); out = []
    for k in range(7):
        d = start + timedelta(days=k)
        r = repo.db.one("SELECT COUNT(DISTINCT code) AS n FROM punches WHERE ts>=? AND ts<?", (d.isoformat(), (d + timedelta(days=1)).isoformat()))
        out.append((d.isoformat(), int(r["n"]) if r else 0))
    return out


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


def collect(repo, today=None):
    """كل بيانات البطاقات دفعة وحدة (لخيط خلفي واحد)؛ فشل مصدر لا يُسقط البقية."""
    return {"week": _safe(lambda: week_attendance(repo, today), []), "pending": _safe(lambda: pending_panel(repo, today), []),
            "security": _safe(lambda: security_panel(repo), {"attempts": 0, "banned": 0, "phones": 0}),
            "devices": _safe(lambda: devices_panel(repo), {"devices": [], "interval": 0, "next": ""})}

