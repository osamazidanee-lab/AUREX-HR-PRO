"""100.39.0 — «صانع البطاقات»: مصادر البيانات وأنواع العرض لبطاقات المستخدم على الرئيسية (بلا واجهة: يُختبر وحده).

كل المصادر تُحسب من لقطة الدوام وتغذية الرئيسية التي تُجلب أصلاً مرة واحدة — فالبطاقة المضافة لا تزيد أي استعلام
على القاعدة ولا تبطّئ الشبكة."""

SOURCES = (("in", "المداومون الآن", "present"), ("left", "غادروا اليوم", "enter"), ("none", "لم يحضروا", "noshow"),
           ("leave", "في إجازة", "leave"), ("late", "متأخرون اليوم", "late"), ("forgot", "بصمات ناقصة", "finger"),
           ("over", "تجاوزوا ساعات الشهر", "timer"), ("over_hours", "ساعات الإضافي بالشهر", "timer"),
           ("pending", "طلبات بانتظار القرار", "bell"), ("docs", "وثائق تنتهي قريباً", "report"),
           ("week", "حضور آخر 7 أيام", "chart"), ("devices", "أجهزة البصمة", "finger"))
VIZ = (("number", "رقم كبير"), ("ring", "حلقة نسبة"), ("bar", "شريط تقدّم"), ("list", "قائمة أسماء"), ("cols", "أعمدة"),
       ("hbars", "أشرطة أفقية"), ("pills", "كبسولات"), ("spark", "خط اتجاه"), ("gauge", "عدّاد نصف دائري"), ("table", "جدول صغير"))
GROUPS = (("", "بدون تجميع"), ("dept", "حسب القسم"))
REFRESH = ((1, "كل دقيقة"), (5, "كل 5 دقائق"), (15, "كل 15 دقيقة"))
COLORS = ("#C99A2E", "#10B981", "#3B82F6", "#E5484D", "#8B5CF6", "#F59E0B", "#0EA5E9", "#141B3A")
SRC_KEYS = tuple(s[0] for s in SOURCES)
VIZ_KEYS = tuple(v[0] for v in VIZ)

_PRED = {"in": lambda i: i.get("state") == "in", "left": lambda i: i.get("state") == "left", "none": lambda i: i.get("state") == "none",
         "leave": lambda i: i.get("state") == "leave", "late": lambda i: bool(i.get("late")), "forgot": lambda i: bool(i.get("forgot")),
         "over": lambda i: bool(i.get("month_over"))}


def clean(spec):
    """يضبط مواصفات بطاقة (من الحفظ أو الاستيراد) على قيم معروفة فقط."""
    s = dict(spec or {})
    s["source"] = s.get("source") if s.get("source") in SRC_KEYS else "in"
    s["viz"] = s.get("viz") if s.get("viz") in VIZ_KEYS else "number"
    s["group"] = "dept" if s.get("group") == "dept" else ""
    s["dept"] = str(s.get("dept") or "")
    s["color"] = s.get("color") if s.get("color") in COLORS else COLORS[0]
    s["title"] = str(s.get("title") or dict((k, t) for k, t, _i in SOURCES)[s["source"]])[:40]
    try:
        s["threshold"] = max(0, int(s.get("threshold") or 0)); s["refresh"] = int(s.get("refresh") or 1)
    except (TypeError, ValueError):
        s["threshold"], s["refresh"] = 0, 1
    if s["refresh"] not in (1, 5, 15):
        s["refresh"] = 1
    return s


def icon(source):
    return dict((k, i) for k, _t, i in SOURCES).get(source, "grid")


def compute(spec, items, feed):
    """يرجع {"value": رقم, "total": المقام, "rows": [(نص, رقم)], "alert": تجاوز الحد؟} — بلا أي استعلام."""
    s = clean(spec); items = list(items or []); feed = feed or {}; src = s["source"]
    if s["dept"]:
        items = [i for i in items if str(i.get("dept") or "") == s["dept"]]
    total = sum(1 for i in items if i.get("state") not in ("off", "past")) or len(items)
    rows = []
    if src in _PRED:
        hit = [i for i in items if _PRED[src](i)]; value = len(hit)
        if s["group"] == "dept":
            d = {}
            for i in hit:
                d[str(i.get("dept") or "")] = d.get(str(i.get("dept") or ""), 0) + 1
            rows = sorted(d.items(), key=lambda r: -r[1])
        else:
            rows = [(str(i.get("name") or ""), 1) for i in hit]
    elif src == "over_hours":
        hit = [i for i in items if float(i.get("over_hours") or 0) > 0]
        value = round(sum(float(i.get("over_hours") or 0) for i in hit), 1); total = 0
        rows = sorted(((str(i.get("name") or ""), round(float(i.get("over_hours") or 0), 1)) for i in hit), key=lambda r: -r[1])
    elif src == "pending":
        rows = [(str(r.get("title") or ""), int(r.get("value") or 0)) for r in feed.get("pending") or [] if not r.get("chip") and int(r.get("value") or 0) > 0]
        value = sum(r[1] for r in rows); total = 0
    elif src == "docs":
        docs = feed.get("docs") or []; value = len(docs); total = 0
        rows = [("%s · %s" % (d.get("kind", ""), d.get("name", "")), int(d.get("days") or 0)) for d in docs]
    elif src == "week":
        wk = feed.get("week") or []; rows = [(str(d)[5:], int(n)) for d, n in wk]
        value = rows[-1][1] if rows else 0; total = max([r[1] for r in rows] or [0])
    else:                                                    # devices
        dv = feed.get("devices") or {}; lst = dv.get("items") or dv.get("devices") or [] if isinstance(dv, dict) else dv
        rows = [(str(d.get("name") or d.get("ip") or ""), 1 if d.get("ok", d.get("online", True)) else 0) for d in lst if isinstance(d, dict)]
        value = sum(r[1] for r in rows); total = len(rows)
    return {"value": value, "total": total, "rows": rows, "alert": bool(s["threshold"]) and value >= s["threshold"]}


# بطاقات المكتبة الجاهزة (تُضاف بضغطة)
LIBRARY = (
    {"title": "المتأخرون اليوم", "source": "late", "viz": "list", "color": "#F59E0B"},
    {"title": "الحضور حسب القسم", "source": "in", "viz": "hbars", "group": "dept", "color": "#10B981"},
    {"title": "نسبة الحضور", "source": "in", "viz": "gauge", "color": "#3B82F6"},
    {"title": "حضور الأسبوع", "source": "week", "viz": "cols", "color": "#C99A2E"},
    {"title": "اتجاه الحضور", "source": "week", "viz": "spark", "color": "#8B5CF6"},
    {"title": "في إجازة اليوم", "source": "leave", "viz": "pills", "color": "#0EA5E9"},
    {"title": "لم يحضروا", "source": "none", "viz": "number", "color": "#E5484D", "threshold": 1},
    {"title": "الإضافي بالشهر", "source": "over_hours", "viz": "table", "color": "#141B3A"},
    {"title": "طلبات بانتظارك", "source": "pending", "viz": "table", "color": "#3B82F6"},
    {"title": "غادروا اليوم", "source": "left", "viz": "ring", "color": "#8A8FA3"},
)
# مظاهر جاهزة للرئيسية: (المفتاح، الاسم، الوصف، تعديل على التخطيط الافتراضي)
LOOKS = (("default", "الافتراضي", "كل البطاقات بالتصميم الأصلي", {}),
         ("duty", "تركيز على الدوام", "المداومون أكبر، بلا صف سفلي", {"hide": ("docs", "overtime", "coverage", "quick")}),
         ("manager", "لوحة المدير", "تنبيهات + أرقام مالية وتغطية", {"hide": ("quick",), "size": {"overtime": "L", "coverage": "L"}}),
         ("simple", "مبسّط", "المداومون والنسبة فقط", {"hide": ("missing", "requests", "absent", "devices", "backup", "week", "docs", "overtime", "coverage", "quick")}),
         ("wall", "شاشة عرض", "للشاشة المعلّقة: المداومون فقط بكامل المساحة", {"hide": ("missing", "requests", "absent", "devices", "backup", "ratio", "week", "docs", "overtime", "coverage", "quick")}))


def apply_look(prefs, key):
    """يطبّق مظهراً جاهزاً على تخطيط (يحافظ على البطاقات المضافة)."""
    from . import uiprefs
    spec = dict((k, s) for k, _n, _d, s in LOOKS).get(key)
    if spec is None:
        return prefs
    base = uiprefs.default()
    for k in spec.get("hide", ()):
        base["cards"][k]["vis"] = False
    for k, sz in spec.get("size", {}).items():
        base["cards"][k]["size"] = sz
    for k in ("custom", "layouts", "dock", "duty_view", "duty_period", "duty", "density", "font_scale"):
        base[k] = prefs.get(k, base[k])
    return base
