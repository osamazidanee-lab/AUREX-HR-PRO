"""100.39.0 — تخصيص الواجهة لكل مستخدم (بلا واجهة: يُختبر وحده).

كل مستخدم له تخطيطه (ترتيب ومقاسات وإظهار بطاقات الرئيسية، طريقة عرض المداومين، حجم الخط، البطاقات المضافة…)
محفوظ بإعدادات القاعدة نفسها، فعلى نسخة السيرفر (SQL Server) يتبع المستخدم على أي جهاز يدخل منه.
المدير يحدّد من «المستخدمون» من يُسمح له بالتخصيص وبأي مستوى. الشريط الرئيسي والقوائم ثابتة للجميع وليست ضمن الخيارات."""
import copy
import json

# بطاقات الرئيسية الثابتة: (المفتاح، العنوان، الصف، المقاس الافتراضي)
CARDS = (("missing", "بصمات ناقصة", "strip", "S"), ("requests", "طلبات بانتظار موافقتك", "strip", "S"), ("absent", "غياب بدون إذن", "strip", "S"),
         ("devices", "أجهزة البصمة", "strip", "S"), ("backup", "آخر نسخة احتياطية", "strip", "S"),
         ("duty", "المداومون الآن", "mid", "XL"), ("ratio", "نسبة الحضور اليوم", "side", "M"), ("week", "حضور الأسبوع", "side", "M"),
         ("docs", "وثائق وعقود تنتهي قريباً", "bottom", "M"), ("overtime", "تكلفة الإضافي هذا الشهر", "bottom", "M"),
         ("coverage", "تغطية الأقسام الآن", "bottom", "M"), ("quick", "إجراءات سريعة", "bottom", "M"))
SIZES = ("S", "M", "L", "XL")
STRETCH = {"S": 2, "M": 3, "L": 5, "XL": 8}
LEVELS = (("none", "ممنوع", "يرى تخطيط المدير فقط"), ("size", "الأحجام فقط", "خط وأيقونات"),
          ("custom", "مخصّص", "تختار بالتفصيل"), ("full", "كامل", "كل الخيارات"))
# ما يمكن السماح به بالتفصيل عند المستوى «مخصّص»
ALLOW = (("cards", "البطاقات: ترتيب وإظهار وإخفاء"), ("sizes", "مقاسات البطاقات"), ("library", "إضافة بطاقات من المكتبة"),
         ("fonts", "الخطوط والأحجام"), ("colors", "الألوان والمظهر"), ("dock", "شريط الحالة"), ("layouts", "حفظ أكثر من تخطيط"))
MAX_CUSTOM = 8                 # حد البطاقات المضافة على الرئيسية (حتى تبقى الشاشة سريعة وبلا تمرير)

DEFAULTS = {"v": 2, "duty_view": "dept", "duty_period": 6, "font_scale": 100, "density": "normal", "duty_side": "end",
            "cards": {}, "order": {}, "dock": {}, "custom": [], "layouts": {}, "duty": {}}

# 100.41.0 — «المداومون الآن»: طريقة العرض وخياراتها. الافتراضي = شكل 100.40.0 نفسه بالضبط (classic) وكل خيار
# افتراضي هنا لا يغيّر فيه شيئاً؛ الأشكال الجديدة اختيارية من الإعدادات ← الشاشة الرئيسية.
DUTY_MODES = (("classic", "الشكل الحالي 100.40.0", "صفحات تتقلّب تلقائياً وأعمدة الأقسام ببطاقات الدائرة العدّادة"),
              ("scroll", "صفحة واحدة قابلة للتمرير", "البطاقات نفسها، كل الأقسام تحت بعضها، مع التمرير بالمؤشر"),
              ("tiles", "مربعات الأقسام", "كل قسم مربع: متصل أم لا وعدد الموجودين، والضغط يعرض الأسماء"),
              ("table", "قائمة مختصرة", "جدول: الاسم، القسم، دخل، خرج، الساعات، الحالة"),
              ("faces", "صور ودوائر", "دائرة صغيرة لكل موظف: المداوم مضيء والغايب باهت"))
DUTY_CHOICES = {"mode": tuple(k for k, _t, _d in DUTY_MODES), "empty": ("grey", "hide"), "order": ("total", "now", "name", "low"),
                "name": ("short", "full", "first"), "under": ("status", "in", "dept", "code", "none"), "avatar": ("initials", "photo"),
                "size": ("M", "S", "L"), "sort": ("hours", "in", "name", "status", "late"), "left": ("dim", "normal", "hide"),
                "click": ("details", "board", "file")}
DUTY_BOOLS = {"strip": False, "collapse": True, "hover_pause": False, "blink": False, "late_color": True, "leave": False}
DUTY_DEFAULTS = dict([(k, v[0]) for k, v in DUTY_CHOICES.items()] + list(DUTY_BOOLS.items()) + [("depts", [])])


def normalize_duty(d):
    """خيارات «المداومون الآن» مكتملة وصحيحة دائماً (قيمة غريبة ترجع للافتراضي)."""
    out = dict(DUTY_DEFAULTS); out["depts"] = []
    if not isinstance(d, dict):
        return out
    for k, ok in DUTY_CHOICES.items():
        if d.get(k) in ok:
            out[k] = d[k]
    for k in DUTY_BOOLS:
        if k in d:
            out[k] = bool(d[k])
    if isinstance(d.get("depts"), list):
        out["depts"] = [str(x)[:120] for x in d["depts"] if str(x).strip()][:200]
    return out


def default():
    d = copy.deepcopy(DEFAULTS)
    d["duty"] = normalize_duty({})
    d["cards"] = {k: {"vis": True, "size": s} for k, _t, _r, s in CARDS}
    return d


def _uid(user):
    try:
        return int((user or {}).get("id") or 0)
    except (TypeError, ValueError, AttributeError):
        return 0


def is_admin(user):
    try:
        return (user or {}).get("role") == "admin" or (user or {}).get("perms") == "*"
    except AttributeError:
        return False


def _json(repo, key, fallback):
    try:
        v = json.loads(repo.setting(key, "") or "null")
        return v if isinstance(v, type(fallback)) else fallback
    except (ValueError, TypeError):
        return fallback


def normalize(p):
    """يكمّل الناقص ويرمي غير المعروف — إعداد قديم أو تالف لا يكسر الواجهة أبداً."""
    out = default()
    if not isinstance(p, dict):
        return out
    if p.get("duty_view") in ("dept", "all"):
        out["duty_view"] = p["duty_view"]
    try:
        out["duty_period"] = min(60, max(0, int(p.get("duty_period", 6))))
        out["font_scale"] = min(140, max(90, int(p.get("font_scale", 100))))
    except (TypeError, ValueError):
        pass
    if p.get("duty_side") in ("start", "end"):             # 100.41.0: «المداومون الآن» بأي طرف من الصف
        out["duty_side"] = p["duty_side"]
    if p.get("density") in ("comfort", "normal", "compact"):
        out["density"] = p["density"]
    out["duty"] = normalize_duty(p.get("duty"))
    for k, c in (p.get("cards") or {}).items():
        if k in out["cards"] and isinstance(c, dict):
            out["cards"][k]["vis"] = bool(c.get("vis", True))
            if c.get("size") in SIZES:
                out["cards"][k]["size"] = c["size"]
    try:
        old_v = int(p.get("v") or 1) < 2
    except (TypeError, ValueError):
        old_v = True
    if old_v:                       # 100.41.0: تخطيط محفوظ قبل 100.41.0 — مقاس «المداومون الآن» ما كان إله أثر، فبيضل بعرضه القديم
        out["cards"]["duty"]["size"] = "XL"
    if isinstance(p.get("order"), dict):
        out["order"] = {r: [str(x) for x in v] for r, v in p["order"].items() if isinstance(v, list)}
    if isinstance(p.get("dock"), dict):
        out["dock"] = {str(k): bool(v) for k, v in p["dock"].items()}
    cs = []
    for c in (p.get("custom") or [])[:MAX_CUSTOM]:
        if isinstance(c, dict) and c.get("id") and (c.get("source") or c.get("wkey")):
            c = dict(c); c["size"] = c.get("size") if c.get("size") in SIZES else "M"; c["vis"] = bool(c.get("vis", True)); cs.append(c)
    out["custom"] = cs
    if isinstance(p.get("layouts"), dict):
        out["layouts"] = {str(k)[:40]: v for k, v in list(p["layouts"].items())[:8] if isinstance(v, dict)}
    return out


def load(repo, user):
    """تخطيط المستخدم؛ من لا يُسمح له بالتخصيص (أو ليس له تخطيط) يرى تخطيط المدير الافتراضي."""
    uid = _uid(user)
    own = _json(repo, "ui_prefs_%d" % uid, {}) if uid else {}
    if own and level(repo, user) != "none":
        return normalize(own)
    base = _json(repo, "ui_prefs_default", {})
    return normalize(base or own)


def save(repo, user, prefs, as_default=False):
    p = normalize(prefs)
    repo.set_setting("ui_prefs_default" if as_default else "ui_prefs_%d" % _uid(user), json.dumps(p, ensure_ascii=False, separators=(",", ":")))
    return p


def save_duty(repo, user, duty, for_all=False, period=None):
    """يحفظ خيارات «المداومون الآن» (ومدة التقليب) لي أنا، أو (للمدير) لكل المستخدمين: التخطيط الافتراضي وكل تخطيط محفوظ لمستخدم."""
    d = normalize_duty(duty)
    for_all = bool(for_all)

    def put(p):
        p["duty"] = d
        if period is not None:
            p["duty_period"] = period
        return p
    if not for_all:
        save(repo, user, put(load(repo, user)))
        return d
    if not is_admin(user):                                  # «لكل المستخدمين» للمدير بس (مش بس بالواجهة)
        raise PermissionError("للمدير فقط")
    base = normalize(_json(repo, "ui_prefs_default", {}) or {})
    was, was_p = base.get("duty"), base.get("duty_period")
    save(repo, user, put(base), as_default=True)
    if was != d or (period is not None and was_p != period):  # 100.41.0: تغيير لكل المستخدمين بينكتب بسجل التدقيق
        ch = sorted(k for k in d if (was or {}).get(k) != d[k]) + (["duty_period"] if period is not None and was_p != period else [])
        try:
            repo.audit((user or {}).get("username", "") or "system", "تعديل عرض «المداومون الآن» لكل المستخدمين: %s" % "، ".join(ch[:10]))
        except Exception:
            pass
    try:
        ids = [int(r["id"]) for r in repo.db.q("SELECT id FROM users")]
    except Exception:
        ids = [_uid(user)]
    for uid in ids:
        own = _json(repo, "ui_prefs_%d" % uid, {})
        if own:
            own = put(normalize(own))
            repo.set_setting("ui_prefs_%d" % uid, json.dumps(own, ensure_ascii=False, separators=(",", ":")))
    return d


def reset(repo, user):
    repo.set_setting("ui_prefs_%d" % _uid(user), "")


def copy_to(repo, src_user, dst_user_id):
    """نسخ تخطيط مستخدم إلى آخر (المدير: «نسخ تخطيطي له»)."""
    repo.set_setting("ui_prefs_%d" % int(dst_user_id), json.dumps(load(repo, src_user), ensure_ascii=False, separators=(",", ":")))


# ---------------------------------------------------------------- الصلاحيات
def perm(repo, user_id):
    d = _json(repo, "ui_perm_%d" % int(user_id or 0), {})
    lv = d.get("level") if d.get("level") in [x[0] for x in LEVELS] else "none"
    allow = [a for a in (d.get("allow") or []) if a in [x[0] for x in ALLOW]]
    return {"level": lv, "allow": allow, "locked": bool(d.get("locked"))}


def set_perm(repo, user_id, lvl, allow=(), locked=False):
    repo.set_setting("ui_perm_%d" % int(user_id), json.dumps({"level": lvl, "allow": list(allow), "locked": bool(locked)}))


def level(repo, user):
    return "full" if is_admin(user) else perm(repo, _uid(user))["level"]


def can(repo, user, what):
    """what من ALLOW. المدير: الكل. «الأحجام فقط»: fonts فقط."""
    if is_admin(user):
        return True
    p = perm(repo, _uid(user))
    if p["locked"] or p["level"] == "none":
        return False
    if p["level"] == "full":
        return True
    if p["level"] == "size":
        return what == "fonts"
    return what in p["allow"]


def can_any(repo, user):
    return any(can(repo, user, a) for a, _t in ALLOW)


# ---------------------------------------------------------------- عمليات على التخطيط
def row_order(prefs, row, extra=()):
    """مفاتيح بطاقات الصف بترتيب المستخدم (الجديدة بآخره)."""
    base = [k for k, _t, r, _s in CARDS if r == row] + [c["id"] for c in prefs.get("custom", []) if c.get("row", "bottom") == row] + list(extra)
    saved = [k for k in prefs.get("order", {}).get(row, []) if k in base]
    return saved + [k for k in base if k not in saved]


def move(prefs, row, key, step):
    o = row_order(prefs, row)
    if key in o:
        i = o.index(key); j = max(0, min(len(o) - 1, i + step)); o.insert(j, o.pop(i)); prefs.setdefault("order", {})[row] = o
    return prefs


def swap(prefs, row, a, b):
    o = row_order(prefs, row)
    if a in o and b in o:
        i, j = o.index(a), o.index(b); o[i], o[j] = o[j], o[i]; prefs.setdefault("order", {})[row] = o
    return prefs


def add_custom(prefs, spec):
    cs = prefs.setdefault("custom", [])
    if len(cs) >= MAX_CUSTOM:
        return None
    n = 1 + max([int(str(c["id"]).split("_")[-1]) for c in cs if str(c["id"]).split("_")[-1].isdigit()] or [0])
    c = dict(spec); c["id"] = "x_%d" % n; c.setdefault("size", "M"); c.setdefault("vis", True); c.setdefault("row", "bottom"); cs.append(c)
    return c


def save_layout(prefs, name):
    """يحفظ التخطيط الحالي باسم (حتى 8) — بلا التخطيطات المحفوظة نفسها."""
    name = str(name or "").strip()[:40]
    if not name:
        return prefs
    snap = {k: copy.deepcopy(v) for k, v in prefs.items() if k != "layouts"}
    lay = dict(prefs.get("layouts") or {})
    if name not in lay and len(lay) >= 8:
        return prefs
    lay[name] = snap; prefs["layouts"] = lay
    return prefs


def use_layout(prefs, name):
    lay = prefs.get("layouts") or {}
    if name not in lay:
        return prefs
    out = normalize(lay[name]); out["layouts"] = lay
    return out


def drop_layout(prefs, name):
    prefs["layouts"] = {k: v for k, v in (prefs.get("layouts") or {}).items() if k != name}
    return prefs


def remove_custom(prefs, cid):
    prefs["custom"] = [c for c in prefs.get("custom", []) if c["id"] != cid]
    for r, o in list(prefs.get("order", {}).items()):
        prefs["order"][r] = [k for k in o if k != cid]
    return prefs


# 100.52.0 — شريط «أداء الجهاز» بأعلى الرئيسية: مفتاح لكل مستخدم (مستقل عن مستوى التخصيص)، ظاهر افتراضياً.
def sysbar_on(repo, user):
    try:
        return (repo.setting("sysbar_%d" % _uid(user), "1") or "1") != "0"
    except Exception:
        return True


def set_sysbar(repo, user, on):
    repo.set_setting("sysbar_%d" % _uid(user), "1" if on else "0")

