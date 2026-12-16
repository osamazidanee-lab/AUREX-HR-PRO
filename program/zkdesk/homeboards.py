"""100.41.0 — لوحات الشاشة الرئيسية وأيقونات الاختصار (بلا واجهة: يُختبر وحده).

لكل مستخدم أكثر من لوحة: «الرئيسية» (نفس الشاشة المعتمدة بالضبط + أيقوناته) ولوحات حرّة يبنيها من معرض الأدوات
(مثل «المالية» و«الدوام» و«لوحة جديدة»). كل لوحة حرّة شبكة من 12 عموداً: لكل أداة مكان (x, y) ومقاس (w, h) بالخانات.
المدير يجهّز لوحة مقفلة لدور كامل (المحاسب، الموارد البشرية…) فتظهر لكل مستخدمي الدور ولا يعدّلونها.
كل شيء محفوظ بإعدادات القاعدة نفسها (جدول meta) فيتبع المستخدم على أي جهاز على SQL Server كما على SQLite."""
import copy
import json
import re

COLS = 12                      # أعمدة شبكة اللوحة الحرّة
ROWS = 8                       # صفوف الشاشة الواحدة (اللوحة تتمدّد للأسفل بالتمرير إذا زادت)
MAX_BOARDS = 8
MAX_WIDGETS = 16
MAX_SHORTCUTS = 24

# أيقونات الاختصار: الشكل والمقاس واللون والرقم الصغير واختصار الكيبورد
SHAPES = (("round", "مربع مدوّر"), ("circle", "دائرة"), ("wide", "بطاقة عريضة"))
SC_SIZES = (("S", "صغير"), ("M", "وسط"), ("L", "كبير"))
SC_PX = {"S": 40, "M": 52, "L": 64}
COLORS = ("#C99A2E", "#10B981", "#3B82F6", "#E5484D", "#8B5CF6", "#F59E0B", "#0EA5E9", "#141B3A")
BADGES = (("", "بدون"), ("leaves", "طلبات إجازة بانتظار"), ("loans", "طلبات سلف"), ("overtime", "طلبات إضافي"),
          ("esign", "مستندات للتوقيع"), ("missing", "بصمات ناقصة"), ("absent", "غياب بدون إذن"), ("late", "متأخرون اليوم"))
KEYS = ("",) + tuple("Ctrl+%d" % n for n in range(1, 10)) + tuple("Ctrl+Shift+%d" % n for n in range(1, 10))
# أيقونات قائمة الاختيار (من الأيقونات الخطية نفسها بالبرنامج — لا إيموجي)
ICON_CHOICES = ("clockin", "useradd", "money", "leave", "chart", "timer", "scroll", "search", "finger", "users", "bank", "report",
                "cake", "bars", "cal", "bell", "settings", "check", "building", "door", "card", "receipt", "wallet", "db",
                "shield", "phone", "star", "folder", "note", "gift", "lock", "live")

# ما تفعله الأيقونة: «page:<قسم>» يفتح صفحة، «report:<x>» يشغّل تقريراً، «act:<x>» عملية مباشرة
REPORTS = (("report:daily", "تقرير اليوم PDF", "print"), ("report:committed", "الأكثر التزاماً", "trophy"),
           ("report:status_in", "قائمة الموجودين الآن", "present"), ("report:status_absent", "قائمة الغائبين اليوم", "noshow"),
           ("report:status_late", "قائمة المتأخرين اليوم", "late"))
OPS = (("act:pull", "سحب البصمات الآن", "devices"), ("act:new_emp", "موظف جديد", "employees"), ("act:loan_req", "طلبات السلف", "loans"),
       ("act:search", "بحث سريع", ""), ("act:lock", "قفل الشاشة", ""), ("act:customize", "تعديل الشاشة", ""))

# لوحات جاهزة تُنشأ منها «لوحة جديدة»
PRESETS = (
    ("blank", "لوحة فارغة", "تبنيها من معرض الأدوات", [], []),
    ("finance", "المالية", "الرواتب والسلف والإضافي والاعتمادات",
     [("payroll_cost", 0, 0, 3, 2), ("open_loans", 3, 0, 3, 2), ("ot_pending", 6, 0, 3, 2), ("payday", 9, 0, 3, 2),
      ("payroll_by_dept", 0, 2, 7, 4), ("loan_requests", 7, 2, 5, 4)],
     [("page:payroll", "كشف الرواتب", "money", "#C99A2E"), ("page:payclose", "إقفال الشهر", "lock", "#141B3A"),
      ("page:loans", "سلفة جديدة", "bank", "#3B82F6"), ("page:paycost", "تكلفة الأقسام", "chart", "#0EA5E9"),
      ("page:adjust", "خصم / مكافأة", "gift", "#E5484D")]),
    ("duty", "الدوام", "المداومون والمتأخرون والأجهزة",
     [("lib:2", 0, 0, 3, 3), ("lib:0", 3, 0, 4, 3), ("lib:1", 7, 0, 5, 3), ("devices", 0, 3, 4, 3), ("lib:3", 4, 3, 5, 3), ("punches_today", 9, 3, 3, 3)],
     [("act:pull", "سحب البصمات", "clockin", "#10B981"), ("page:liveboard", "الدوام المباشر", "live", "#0EA5E9"),
      ("page:attsearch", "بحث بصمة", "search", "#E5484D"), ("page:overtime", "اعتماد الإضافي", "timer", "#F59E0B")]),
    ("hr", "الموظفين", "العقود والميلاد والتعيينات الجديدة",
     [("headcount", 0, 0, 3, 2), ("new_hires", 3, 0, 3, 2), ("contracts_ending", 6, 0, 6, 3), ("birthdays", 0, 2, 6, 3), ("by_dept", 0, 5, 6, 3),
      ("docs_ending", 6, 3, 6, 3)],
     [("act:new_emp", "موظف جديد", "useradd", "#3B82F6"), ("page:contracts", "العقود", "scroll", "#8B5CF6"), ("page:leaves", "الإجازات", "leave", "#10B981")]),
)


def _uid(user):
    try:
        return int((user or {}).get("id") or 0)
    except (TypeError, ValueError, AttributeError):
        return 0


def _role(user):
    r = str((user or {}).get("role") or "")
    return re.sub(r"[^a-z0-9_]", "", r.lower())[:30]


def _txt(v, n=40):
    return str(v or "").replace("\n", " ").strip()[:n]


# ---------------------------------------------------------------- أيقونات الاختصار
def clean_shortcut(s):
    """يضبط أيقونة (من الحفظ أو الاستيراد) على قيم معروفة فقط — إعداد تالف لا يكسر الشاشة أبداً."""
    s = dict(s or {})
    out = {"id": _txt(s.get("id"), 20) or "s0", "name": _txt(s.get("name"), 30) or "اختصار",
           "icon": s.get("icon") if s.get("icon") in ICON_CHOICES else "star",
           "color": s.get("color") if s.get("color") in COLORS else COLORS[1],
           "shape": s.get("shape") if s.get("shape") in [k for k, _t in SHAPES] else "round",
           "size": s.get("size") if s.get("size") in SC_PX else "M",
           "badge": s.get("badge") if s.get("badge") in [k for k, _t in BADGES] else "",
           "key": s.get("key") if s.get("key") in KEYS else "",
           "folder": _txt(s.get("folder"), 24),
           "action": _txt(s.get("action"), 60)}
    if not re.match(r"^(page|report|act):[a-z0-9_]+$", out["action"]):
        out["action"] = ""
    return out


def add_shortcut(board, spec):
    scs = board.setdefault("shortcuts", [])
    if len(scs) >= MAX_SHORTCUTS:
        return None
    n = 1 + max([int(str(c.get("id", ""))[1:]) for c in scs if str(c.get("id", ""))[1:].isdigit()] or [0])
    c = clean_shortcut(dict(spec, id="s%d" % n))
    if c["key"]:                                            # اختصار كيبورد واحد لكل أيقونة
        for o in scs:
            if o.get("key") == c["key"]:
                o["key"] = ""
    scs.append(c)
    return c


def update_shortcut(board, sid, spec):
    for i, c in enumerate(board.get("shortcuts", [])):
        if c.get("id") == sid:
            new = clean_shortcut(dict(spec, id=sid))
            if new["key"]:
                for o in board["shortcuts"]:
                    if o is not c and o.get("key") == new["key"]:
                        o["key"] = ""
            board["shortcuts"][i] = new
            return new
    return None


def remove_shortcut(board, sid):
    board["shortcuts"] = [c for c in board.get("shortcuts", []) if c.get("id") != sid]


def move_shortcut(board, sid, before_sid):
    """يرتّب: يضع sid قبل before_sid (أو بآخر القائمة إن كان فارغاً)."""
    scs = board.get("shortcuts", []); a = next((c for c in scs if c["id"] == sid), None)
    if a is None or sid == before_sid:
        return
    scs.remove(a)
    j = next((i for i, c in enumerate(scs) if c["id"] == before_sid), len(scs))
    scs.insert(j, a)


def group_shortcut(board, sid, onto_sid, name=""):
    """السحب فوق أيقونة ثانية يجمعهما بمجلد واحد (اسم مجلد الهدف إن كان بمجلد)."""
    scs = board.get("shortcuts", []); a = next((c for c in scs if c["id"] == sid), None); b = next((c for c in scs if c["id"] == onto_sid), None)
    if a is None or b is None or a is b:
        return ""
    folder = b.get("folder") or _txt(name, 24) or "مجلد"
    if not b.get("folder"):
        used = {c.get("folder") for c in scs}
        base, k = folder, 2
        while folder in used:
            folder = "%s %d" % (base, k); k += 1
        b["folder"] = folder
    a["folder"] = folder; move_shortcut(board, sid, _next_id(scs, onto_sid))
    return folder


def _next_id(scs, sid):
    i = next((i for i, c in enumerate(scs) if c["id"] == sid), None)
    return scs[i + 1]["id"] if i is not None and i + 1 < len(scs) else ""


def ungroup(board, sid):
    for c in board.get("shortcuts", []):
        if c["id"] == sid:
            c["folder"] = ""


def groups(board):
    """ترتيب العرض: [("one", أيقونة) | ("folder", الاسم، [أيقونات])] — المجلد بمكان أول أيقونة فيه."""
    out, seen = [], {}
    for c in board.get("shortcuts", []):
        f = c.get("folder") or ""
        if not f:
            out.append(("one", c)); continue
        if f in seen:
            seen[f][2].append(c)
        else:
            seen[f] = ("folder", f, [c]); out.append(seen[f])
    return [("one", g[2][0]) if g[0] == "folder" and len(g[2]) == 1 else g for g in out]


def badge_counts(feed, items):
    """الأرقام الصغيرة فوق الأيقونات — من تغذية الرئيسية التي تُجلب أصلاً (بلا أي استعلام إضافي)."""
    out = {k: 0 for k, _t in BADGES if k}
    for r in (feed or {}).get("pending") or []:
        if r.get("chip"):
            continue
        t = r.get("target")
        if t in out:
            try:
                out[t] += int(r.get("value") or 0)
            except (TypeError, ValueError):
                pass
    items = list(items or [])
    out["missing"] = sum(1 for i in items if i.get("forgot"))
    out["absent"] = sum(1 for i in items if i.get("state") == "none")
    out["late"] = sum(1 for i in items if i.get("late"))
    return out


# ---------------------------------------------------------------- اللوحات
def default():
    return {"v": 1, "active": "home", "boards": [{"id": "home", "name": "الرئيسية", "kind": "home", "shortcuts": []}]}


def clean_widget(w):
    w = dict(w or {})
    try:
        x, y, ww, hh = (int(w.get(k) or 0) for k in ("x", "y", "w", "h"))
    except (TypeError, ValueError):
        x, y, ww, hh = 0, 0, 3, 2
    ww = max(2, min(COLS, ww or 3)); hh = max(1, min(12, hh or 2)); x = max(0, min(COLS - ww, x)); y = max(0, min(200, y))
    opts = w.get("opts") if isinstance(w.get("opts"), dict) else {}
    opts = {k: (str(v)[:2000] if k == "note" else str(v)[:40]) for k, v in opts.items() if k in ("title", "color", "note")}
    return {"id": _txt(w.get("id"), 20) or "w0", "key": _txt(w.get("key"), 40), "x": x, "y": y, "w": ww, "h": hh, "opts": opts}


def _clean_board(b):
    if not isinstance(b, dict):
        return None
    kind = "home" if b.get("kind") == "home" else "grid"
    out = {"id": _txt(b.get("id"), 20) or "b0", "name": _txt(b.get("name"), 30) or "لوحة", "kind": kind,
           "shortcuts": [clean_shortcut(c) for c in (b.get("shortcuts") or [])[:MAX_SHORTCUTS] if isinstance(c, dict)]}
    if kind == "grid":
        out["widgets"] = [clean_widget(w) for w in (b.get("widgets") or [])[:MAX_WIDGETS] if isinstance(w, dict) and w.get("key")]
        out["sc_row"] = bool(b.get("sc_row", True))
        if b.get("preset") in [x[0] for x in PRESETS]:
            out["preset"] = b["preset"]
    if b.get("locked"):
        out["locked"] = True; out["role"] = _txt(b.get("role"), 30)
    return out


def normalize(d):
    out = default()
    if not isinstance(d, dict):
        return out
    boards = [b for b in (_clean_board(x) for x in (d.get("boards") or [])[:MAX_BOARDS + 4]) if b]
    home = next((b for b in boards if b["kind"] == "home"), None)
    if home is not None:
        home["id"] = "home"; out["boards"][0] = home
    ids = {"home"}
    for b in boards:
        if b["kind"] == "home":
            continue
        while b["id"] in ids:
            b["id"] = b["id"] + "x"
        ids.add(b["id"]); out["boards"].append(b)
    out["boards"] = out["boards"][:MAX_BOARDS + 4]
    out["active"] = d.get("active") if d.get("active") in ids else "home"
    return out


def _json(repo, key):
    try:
        v = json.loads(repo.setting(key, "") or "null")
        return v
    except (ValueError, TypeError):
        return None


def role_boards(repo, role):
    """اللوحات المقفلة التي جهّزها المدير لدور."""
    role = re.sub(r"[^a-z0-9_]", "", str(role or "").lower())[:30]
    if not role:
        return []
    v = _json(repo, "ui_boards_role_%s" % role)
    out = []
    for b in (v if isinstance(v, list) else [])[:4]:
        b = _clean_board(b)
        if b and b["kind"] == "grid":
            b["locked"] = True; b["role"] = role; out.append(b)
    return out


def set_role_board(repo, role, board):
    """المدير ينشر لوحة مقفلة لدور (تستبدل لوحة الدور بنفس الاسم)."""
    role = re.sub(r"[^a-z0-9_]", "", str(role or "").lower())[:30]
    if not role:
        return False
    b = _clean_board(copy.deepcopy(board))
    if not b or b["kind"] != "grid":
        return False
    b.pop("locked", None); b.pop("role", None); b["id"] = "r_" + re.sub(r"[^a-z0-9_]", "", b["id"].lower())[:16]
    cur = [x for x in role_boards(repo, role) if x["name"] != b["name"]]
    for x in cur:
        x.pop("locked", None); x.pop("role", None)
    repo.set_setting("ui_boards_role_%s" % role, json.dumps((cur + [b])[-4:], ensure_ascii=False, separators=(",", ":")))
    return True


def drop_role_board(repo, role, name):
    role = re.sub(r"[^a-z0-9_]", "", str(role or "").lower())[:30]
    cur = [x for x in role_boards(repo, role) if x["name"] != name]
    for x in cur:
        x.pop("locked", None); x.pop("role", None)
    repo.set_setting("ui_boards_role_%s" % role, json.dumps(cur, ensure_ascii=False, separators=(",", ":")))


def load(repo, user):
    """لوحات المستخدم + اللوحات المقفلة لدوره (بآخر القائمة)."""
    uid = _uid(user)
    d = normalize(_json(repo, "ui_boards_%d" % uid) if uid else None)
    d["boards"] = [b for b in d["boards"] if not b.get("locked")]
    have = {b["id"] for b in d["boards"]}
    for b in role_boards(repo, _role(user)):
        if b["id"] not in have:
            d["boards"].append(b)
    if d["active"] not in {b["id"] for b in d["boards"]}:
        d["active"] = "home"
    return d


def save(repo, user, d):
    """يحفظ لوحات المستخدم نفسه (المقفلة تبقى عند الدور ولا تُنسخ له)."""
    d = normalize(copy.deepcopy(d))
    d["boards"] = [b for b in d["boards"] if not b.get("locked")]
    repo.set_setting("ui_boards_%d" % _uid(user), json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    return d


def board(d, bid):
    return next((b for b in d.get("boards", []) if b["id"] == bid), None)


def active(d):
    return board(d, d.get("active")) or d["boards"][0]


def add_board(d, name, preset="blank"):
    """لوحة جديدة (فارغة أو من قالب جاهز). يرجع اللوحة أو None عند الحد."""
    mine = [b for b in d["boards"] if not b.get("locked")]
    if len(mine) >= MAX_BOARDS:
        return None
    n = 1 + max([int(b["id"][1:]) for b in d["boards"] if b["id"][1:].isdigit() and b["id"][0] == "b"] or [0])
    pre = next((p for p in PRESETS if p[0] == preset), PRESETS[0])
    b = {"id": "b%d" % n, "name": _txt(name, 30) or pre[1], "kind": "grid", "widgets": [], "shortcuts": [], "sc_row": True, "preset": pre[0]}
    for k, x, y, w, h in pre[3]:
        add_widget(b, k, x=x, y=y, w=w, h=h)
    for action, nm, ic, col in pre[4]:
        add_shortcut(b, {"name": nm, "icon": ic if ic in ICON_CHOICES else "star", "color": col, "action": action, "shape": "round"})
    d["boards"].append(b)
    return b


def remove_board(d, bid):
    if bid == "home":
        return
    d["boards"] = [b for b in d["boards"] if b["id"] != bid or b.get("locked")]
    if d.get("active") == bid:
        d["active"] = "home"


def rename_board(d, bid, name):
    b = board(d, bid)
    if b is not None and not b.get("locked") and _txt(name, 30):
        b["name"] = _txt(name, 30)


# ---------------------------------------------------------------- شبكة اللوحة الحرّة
def _hit(a, b):
    return a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]


def free_spot(widgets, w, h):
    """أول مكان فارغ يتّسع لأداة w×h (من الأعلى ثم من البداية)."""
    for y in range(0, 200):
        for x in range(0, COLS - w + 1):
            c = {"x": x, "y": y, "w": w, "h": h}
            if not any(_hit(c, o) for o in widgets):
                return x, y
    return 0, 200


def settle(widgets, moved_id=None):
    """يحلّ التداخل: الأداة المنقولة تبقى مكانها وما تحتها ينزل للأسفل (مثل شبكات اللوحات المعروفة)، ثم يرفع الكل للأعلى."""
    ws = sorted(widgets, key=lambda w: (w["id"] != moved_id, w["y"], w["x"]))
    placed = []
    for w in ws:
        while any(_hit(w, o) for o in placed):
            w["y"] += 1
        placed.append(w)
    for w in sorted(placed, key=lambda w: (w["y"], w["x"])):       # رفع للأعلى بلا فراغات
        if w["id"] == moved_id:
            continue
        while w["y"] > 0:
            w["y"] -= 1
            if any(_hit(w, o) for o in placed if o is not w):
                w["y"] += 1; break
    return widgets


def add_widget(b, key, x=None, y=None, w=3, h=2, opts=None):
    ws = b.setdefault("widgets", [])
    if len(ws) >= MAX_WIDGETS:
        return None
    n = 1 + max([int(str(o["id"])[1:]) for o in ws if str(o["id"])[1:].isdigit()] or [0])
    w, h = max(2, min(COLS, int(w))), max(1, min(12, int(h)))
    if x is None or y is None:
        x, y = free_spot(ws, w, h)
    it = clean_widget({"id": "w%d" % n, "key": key, "x": x, "y": y, "w": w, "h": h, "opts": opts or {}})
    ws.append(it); settle(ws, it["id"])
    return it


def place_widget(b, wid, x, y):
    for w in b.get("widgets", []):
        if w["id"] == wid:
            w["x"] = max(0, min(COLS - w["w"], int(x))); w["y"] = max(0, min(200, int(y))); settle(b["widgets"], wid); return w
    return None


def resize_widget(b, wid, ww, hh):
    for w in b.get("widgets", []):
        if w["id"] == wid:
            w["w"] = max(2, min(COLS - w["x"], int(ww))); w["h"] = max(1, min(12, int(hh))); settle(b["widgets"], wid); return w
    return None


def remove_widget(b, wid):
    b["widgets"] = [w for w in b.get("widgets", []) if w["id"] != wid]
    settle(b["widgets"])


def rows_used(b):
    return max([w["y"] + w["h"] for w in b.get("widgets", [])] or [0])
