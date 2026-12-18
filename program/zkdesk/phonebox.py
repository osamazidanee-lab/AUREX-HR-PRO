"""تعاميم الموظفين وطلبات التصحيح والتبديل وحدود الموقع — تُخزَّن كقوائم JSON بجدول الإعدادات (لا تغيير بمخطط القاعدة)."""
import functools, json, math
from datetime import datetime, timedelta
from .repo import SHARED_LOCK

CAP = 200


def _load(repo, key):
    try:
        v = json.loads(repo.setting(key, "[]") or "[]")
        return v if isinstance(v, list) else []
    except ValueError:
        return []


def _save(repo, key, items):
    repo.set_setting(key, json.dumps(items[-CAP:], ensure_ascii=False))
    try:                                                   # 100.36.0: تعميم/طلب جديد ← يصل للجوالات فوراً
        from . import livesig
        livesig.bump()
    except Exception:
        pass


def _locked(fn):
    """100.37.1: قراءة-تعديل-كتابة القائمة كلها تحت قفل واحد (خيوط سيرفر الجوال + شاشة البرنامج)."""
    @functools.wraps(fn)
    def run(*a, **kw):
        with SHARED_LOCK:
            return fn(*a, **kw)
    return run


def _next_id(items):
    return max([int(x.get("id", 0)) for x in items] + [0]) + 1


def now_s():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ------------------------------------------------------------ التعاميم
@_locked
def send_broadcast(repo, text, via="both", scope="all", target="", sound=True, by=""):
    """via: lan = لمن يتصل من داخل الشبكة، ext = من الإنترنت، both = الكل. scope: all | dept | emp (target = معرّف القسم أو الموظف)."""
    text = str(text or "").strip()
    if not text:
        raise ValueError("اكتب نص التعميم")
    if via not in ("lan", "ext", "both") or scope not in ("all", "dept", "emp"):
        raise ValueError("خيار غير صالح")
    items = _load(repo, "bc_list")
    b = {"id": _next_id(items), "text": text[:500], "via": via, "scope": scope, "target": str(target or ""), "sound": bool(sound), "created": now_s(), "by": by}
    items.append(b); _save(repo, "bc_list", items)
    repo.audit(by or "system", "تعميم للموظفين (%s): %s" % ({"lan": "داخل الشبكة", "ext": "خارج الشبكة", "both": "الكل"}[via], text[:60]))
    return b


def broadcasts_for(repo, emp, internal):
    """تعاميم هذا الموظف الظاهرة له حسب مسار اتصاله (internal: من الشبكة المحلية)، مع حالة قراءته."""
    reads = _reads(repo)
    out = []
    for b in reversed(_load(repo, "bc_list")):
        if b["via"] == "lan" and not internal or b["via"] == "ext" and internal:
            continue
        if b["scope"] == "dept" and str(emp.get("dept_id") or "") != b["target"]:
            continue
        if b["scope"] == "emp" and str(emp["id"]) != b["target"]:
            continue
        out.append({"id": b["id"], "t": b["text"], "d": b["created"][:10], "sound": b["sound"], "read": emp["id"] in reads.get(str(b["id"]), [])})
    return out[:30]


def _reads(repo):
    try:
        v = json.loads(repo.setting("bc_reads", "{}") or "{}")
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def _sent_to(b, emp):
    """هل أُرسل هذا التعميم لهذا الموظف؟ (للكل، أو لقسمه، أو له هو). emp=None ← التعاميم العامة فقط."""
    sc = b.get("scope", "all")
    if sc == "all":
        return True
    if not emp:
        return False
    if sc == "dept":
        return str(emp.get("dept_id") or "") == str(b.get("target", ""))
    return sc == "emp" and str(emp.get("id")) == str(b.get("target", ""))


@_locked
def ack(repo, emp_id, bid, emp=None):
    """الموظف قرأ التعميم. 100.30.1 (F20): فقط تعميم أُرسل له فعلاً (للكل أو لقسمه أو له) — قبل هذا كان جوال أي موظف
    يستطيع تعليم أي تعميم (حتى المرسل لقسم آخر أو لموظف آخر) كمقروء فتفسد إحصاءات القراءة. نفس الرسالة للحالتين."""
    k = str(int(bid))
    b = next((x for x in _load(repo, "bc_list") if isinstance(x, dict) and str(x.get("id")) == k), None)
    if emp is None:
        try:
            emp = repo.employee(emp_id)
        except Exception:
            emp = None
    if not b or not _sent_to(b, emp):
        raise ValueError("التعميم غير موجود")
    r = _reads(repo)
    if emp_id not in r.setdefault(k, []):
        r[k].append(emp_id)
    keep = sorted(r, key=int)[-CAP:]
    repo.set_setting("bc_reads", json.dumps({x: r[x] for x in keep}))


def broadcast_report(repo, emps):
    """للمدير: لكل تعميم كم موظفاً قرأه. emps = قائمة الموظفين النشطين."""
    reads = _reads(repo); out = []
    for b in reversed(_load(repo, "bc_list")[-30:]):
        who = [e for e in emps if (b["scope"] == "all" or (b["scope"] == "dept" and str(e.get("dept_id") or "") == b["target"]) or (b["scope"] == "emp" and str(e["id"]) == b["target"]))]
        done = [e for e in who if e["id"] in reads.get(str(b["id"]), [])]
        out.append({**b, "total": len(who), "read": len(done), "unread": [e["name"] for e in who if e not in done]})
    return out


# ------------------------------------------------------------ طلبات تصحيح بصمة
@_locked
def add_fix(repo, emp, day, t, kind, reason):
    try:
        d = datetime.strptime(str(day), "%Y-%m-%d"); datetime.strptime(str(t), "%H:%M")
    except (ValueError, TypeError):
        raise ValueError("تحقق من اليوم والوقت")
    day, t = d.strftime("%Y-%m-%d"), datetime.strptime(str(t), "%H:%M").strftime("%H:%M")   # 100.51.1: «8:5» ← «08:05» (كان يُحفظ كما هو فيصير آخر بصمة باليوم)
    if d.date() > datetime.now().date() or d.date() < (datetime.now() - timedelta(days=14)).date():
        raise ValueError("التصحيح لآخر 14 يوماً فقط")
    if kind not in ("in", "out"):
        raise ValueError("نوع غير صالح")
    items = _load(repo, "fix_list")
    if sum(1 for x in items if x["emp_id"] == emp["id"] and x["status"] == "pending") >= 3:
        raise ValueError("لديك 3 طلبات تصحيح معلّقة")
    items.append({"id": _next_id(items), "emp_id": emp["id"], "name": emp["name"], "day": day, "t": t, "kind": kind, "reason": str(reason or "")[:200], "status": "pending", "created": now_s(), "by": ""})
    _save(repo, "fix_list", items)


def fixes(repo, status=None, emp_id=None):
    return [x for x in _load(repo, "fix_list") if (status is None or x["status"] == status) and (emp_id is None or x["emp_id"] == emp_id)]


@_locked
def decide_fix(repo, fid, approve, by=""):
    items = _load(repo, "fix_list"); x = next((i for i in items if i["id"] == fid and i["status"] == "pending"), None)
    if not x:
        raise ValueError("الطلب غير موجود أو بُتّ فيه")
    if approve:
        e = repo.employee(x["emp_id"])
        if not e:
            raise ValueError("الموظف صاحب الطلب غير موجود (ربما حُذف أو خارج أقسامك) — لا يمكن اعتماده")
        repo.add_punches(0, [(e["code"], "%s %s:00" % (x["day"], x["t"]), 0, 0)], "mobile-fix")
        repo.log_manual_punch(e["code"], "%s %s:00" % (x["day"], x["t"]), "", "تصحيح بصمة (طلب الموظف)", by)
    x["status"] = "approved" if approve else "rejected"; x["by"] = by
    _save(repo, "fix_list", items)
    repo.audit(by or "system", "%s طلب تصحيح بصمة: %s %s %s" % ("اعتماد" if approve else "رفض", x["name"], x["day"], x["t"]))


# ------------------------------------------------------------ تبديل وردية
@_locked
def add_swap(repo, emp, with_name, day, note):
    try:
        day = datetime.strptime(str(day), "%Y-%m-%d").strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        raise ValueError("تحقق من التاريخ")
    if not str(with_name or "").strip():
        raise ValueError("اكتب اسم الزميل")
    items = _load(repo, "swap_list")
    if sum(1 for x in items if x["emp_id"] == emp["id"] and x["status"] == "pending") >= 3:
        raise ValueError("لديك 3 طلبات تبديل معلّقة")
    items.append({"id": _next_id(items), "emp_id": emp["id"], "name": emp["name"], "with": str(with_name)[:60], "day": day, "note": str(note or "")[:200], "status": "pending", "created": now_s(), "by": ""})
    _save(repo, "swap_list", items)


def swaps(repo, status=None, emp_id=None):
    return [x for x in _load(repo, "swap_list") if (status is None or x["status"] == status) and (emp_id is None or x["emp_id"] == emp_id)]


@_locked
def decide_swap(repo, sid, approve, by=""):
    items = _load(repo, "swap_list"); x = next((i for i in items if i["id"] == sid and i["status"] == "pending"), None)
    if not x:
        raise ValueError("الطلب غير موجود أو بُتّ فيه")
    x["status"] = "approved" if approve else "rejected"; x["by"] = by
    _save(repo, "swap_list", items)
    repo.audit(by or "system", "%s تبديل وردية: %s مع %s يوم %s" % ("اعتماد" if approve else "رفض", x["name"], x["with"], x["day"]))
    repo.log_change(by, "shift", sid, x["emp_id"], "تبديل وردية مع %s يوم %s" % (x["with"], x["day"]), "معلّق", "معتمد" if approve else "مرفوض")


# ------------------------------------------------------------ طلب للإدارة
ASK_KINDS = {"general": "طلب عام", "doc": "طلب مستند", "shift": "تعديل دوام", "complaint": "شكوى / ملاحظة", "other": "أخرى"}


@_locked
def add_ask(repo, emp, kind, subject, body):
    kind = kind if kind in ASK_KINDS else "general"
    subject = str(subject or "").strip()
    if not subject:
        raise ValueError("اكتب موضوع الطلب")
    items = _load(repo, "ask_list")
    if sum(1 for x in items if x["emp_id"] == emp["id"] and x["status"] == "pending") >= 5:
        raise ValueError("لديك 5 طلبات معلّقة للإدارة")
    items.append({"id": _next_id(items), "emp_id": emp["id"], "name": emp["name"], "kind": kind, "subject": subject[:80], "body": str(body or "")[:500],
                  "status": "pending", "created": now_s(), "by": "", "reply": ""})
    _save(repo, "ask_list", items)


def asks(repo, status=None, emp_id=None):
    return [x for x in _load(repo, "ask_list") if (status is None or x["status"] == status) and (emp_id is None or x["emp_id"] == emp_id)]


@_locked
def decide_ask(repo, aid, approve, by="", reply=""):
    items = _load(repo, "ask_list"); x = next((i for i in items if i["id"] == aid and i["status"] == "pending"), None)
    if not x:
        raise ValueError("الطلب غير موجود أو بُتّ فيه")
    x["status"] = "approved" if approve else "rejected"; x["by"] = by; x["reply"] = str(reply or "")[:200]
    _save(repo, "ask_list", items)
    repo.audit(by or "system", "%s طلب للإدارة: %s — %s" % ("قبول" if approve else "رفض", x["name"], x["subject"]))


# ------------------------------------------------------------ حدود الموقع
def distance_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def geo_check(repo, g, area=None):
    """يرجع (مسموح، رسالة). الوضع: off | warn (يسجّل تحذيراً فقط) | block (يمنع). g = [lat, lon] أو None."""
    mode = repo.setting("geo_mode", "off")
    if area and mode == "off":
        mode = "block"                                   # 100.18.0: نطاق خاص بفرع مستقل = مفعّل دائماً
    if mode == "off":
        return True, ""
    try:
        clat, clon, rad = area if area else (float(repo.setting("geo_lat", "")), float(repo.setting("geo_lon", "")), float(repo.setting("geo_radius", "150") or 150))
    except ValueError:
        return True, ""
    try:
        if not isinstance(g, (list, tuple)) or len(g) < 2:
            raise ValueError
        lat, lon = float(g[0]), float(g[1])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError
    except (TypeError, ValueError, IndexError):
        return (mode != "block"), "لم يصل موقع الجوال"
    d = distance_m(clat, clon, lat, lon)
    if d <= rad:
        return True, ""
    return (mode != "block"), "خارج نطاق الشركة (%d م)" % d
