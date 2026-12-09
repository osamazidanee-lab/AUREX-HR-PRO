"""العطل الرسمية الفلسطينية: جدول مدمج (ثابتة + هجرية بحساب جدولي تقريبي ±يوم) + تحديث اختياري من الإنترنت.
التحديث من الإنترنت اختياري (إعداد hol_auto) وأي فشل في الشبكة يرجع بصمت للجدول المدمج."""
import json
import math
import urllib.request
from datetime import date, timedelta

FIXED = ((1, 1, "رأس السنة الميلادية"), (5, 1, "عيد العمال"), (5, 15, "ذكرى النكبة"), (11, 15, "عيد الاستقلال"), (12, 25, "عيد الميلاد المجيد"))
# (شهر هجري، يوم، عدد الأيام، الاسم)
HIJRI = ((1, 1, 1, "رأس السنة الهجرية"), (3, 12, 1, "المولد النبوي الشريف"), (7, 27, 1, "الإسراء والمعراج"),
         (10, 1, 3, "عيد الفطر"), (12, 9, 1, "يوم عرفة"), (12, 10, 4, "عيد الأضحى"))
NAGER = "https://date.nager.at/api/v3/PublicHolidays/%d/PS"


def hijri_to_date(y, m, d):
    """تحويل جدولي (Kuwaiti algorithm) — دقته ±يوم عن الرؤية الفعلية؛ الإدارة تعدّل اليوم يدوياً عند الحاجة."""
    n = d + math.ceil(29.5 * (m - 1)) + (y - 1) * 354 + (3 + 11 * y) // 30 + 1948439
    return date.fromordinal(n - 1721425)


def builtin(year):
    out = {}
    for mo, d, name in FIXED:
        out[date(year, mo, d).isoformat()] = name
    for hy in range(int((year - 622) * 1.0307) - 1, int((year - 622) * 1.0307) + 3):
        for mo, d, n, name in HIJRI:
            for k in range(n):
                g = hijri_to_date(hy, mo, d) + timedelta(days=k)
                if g.year == year:
                    out.setdefault(g.isoformat(), name if n == 1 else "%s (اليوم %d)" % (name, k + 1))
    return dict(sorted(out.items()))


def online(year, timeout=6):
    """من الإنترنت إن توفّر؛ يرجع {} عند أي فشل."""
    try:
        with urllib.request.urlopen(NAGER % year, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        return {h["date"]: h.get("localName") or h.get("name") or "" for h in data if h.get("date")}
    except Exception:
        return {}


def sync(repo, years=None, use_net=True, fetched=None):
    """يضيف العطل الناقصة فقط (لا يلمس ما أدخله المستخدم). يرجع (عدد المضاف، مصدر البيانات).
    fetched: نتائج إنترنت جُلبت مسبقاً بخيط خلفي {سنة: {تاريخ: اسم}} (قاعدة البيانات لا تُلمس إلا من خيط الواجهة)."""
    years = years or (date.today().year, date.today().year + 1)
    have = {h["day"] for h in repo.holidays()}
    added, src = 0, "الجدول المدمج"
    for y in years:
        data = (fetched or {}).get(y) if fetched is not None else (online(y) if use_net else {})
        data = data or {}
        if data:
            src = "الإنترنت"
        merged = {**builtin(y), **data}
        for day, name in merged.items():
            if day not in have:
                try:
                    repo.add_holiday(day, name); have.add(day); added += 1
                except Exception:
                    pass
    return added, src


def auto_start(repo, win=None):
    """عند فتح البرنامج: إن كان التحديث التلقائي مفعّلاً — الجدول المدمج مرة لكل سنة، ومن الإنترنت (خيط خلفي) مرة أسبوعياً."""
    if repo.setting("hol_auto", "1") != "1":
        return
    y = date.today().year; done = set(repo.setting("hol_years", "").split(","))
    if str(y) not in done:
        sync(repo, use_net=False); repo.set_setting("hol_years", ",".join(sorted(done | {str(y)} - {""})))
    last = repo.setting("hol_net", "")
    if last and (date.today() - date.fromisoformat(last)).days < 7:
        return
    import threading
    box = {}

    def work():
        box.update({yy: online(yy) for yy in (y, y + 1)})
    threading.Thread(target=work, daemon=True).start()
    if win is None:
        return
    from PySide6.QtCore import QTimer
    tm = QTimer(win); tm.setInterval(2500); n = [0]

    def poll():
        n[0] += 1
        if len(box) == 2 or n[0] > 12:
            tm.stop()
            if any(box.values()):
                sync(repo, years=(y, y + 1), fetched=box); repo.set_setting("hol_net", date.today().isoformat())
    tm.timeout.connect(poll); tm.start()
