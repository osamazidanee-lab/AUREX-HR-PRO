"""100.41.0 — «سجل التعديلات»: مين غيّر إيش لأي موظف، إمتى، ومن أي جهاز، وشو كانت القيمة قبل وبعد.

السجل (جدول change_log) إضافة فقط: البرنامج ما فيه أي حذف أو تعديل لسطوره (ولا حتى للمدير)، وكل سطر موقّع بسلسلة
HMAC (auditchain.write_chg) فأي تلاعب مباشر بالقاعدة بيبيّن بالفحص. القيم مشفّرة (نفس تشفير الرواتب).
«تراجع» بيرجّع القيمة القديمة للسطور اللي بتدعمه، والتراجع نفسه بينكتب سطر جديد (undo_of = رقم السطر الأصلي).
"""
import json
import socket
import threading

# النوع ← (الاسم بالواجهة، لون النص، لون الخلفية) — نفس ألوان الشارات بالتصميم المعتمد
TYPES = (("punch", "بصمات", "#B45309", "#FEF3C7"), ("emp", "بيانات موظف", "#475569", "#F1F5F9"),
         ("leave", "إجازات", "#15803D", "#DCFCE7"), ("loan", "سلف", "#1D4ED8", "#DBEAFE"),
         ("adjust", "مكافآت وخصومات", "#BE185D", "#FCE7F3"), ("ot", "إضافي", "#047857", "#D1FAE5"),
         ("shift", "ورديات", "#6D28D9", "#EDE9FE"), ("device", "أجهزة", "#0369A1", "#E0F2FE"),
         ("salary", "رواتب", "#A16207", "#FEF9C3"))
TYPE_NAME = {k: n for k, n, _, _ in TYPES}
TYPE_SHORT = {"punch": "بصمة", "emp": "بيانات", "leave": "إجازة", "loan": "سلفة", "adjust": "مكافأة", "ot": "إضافي",
              "shift": "وردية", "device": "جهاز", "salary": "راتب"}
TYPE_COL = {k: (c, bg) for k, _, c, bg in TYPES}
# العمليات اللي بنقدر نرجّعها (meta.op)
UNDOABLE = ("emp", "punch_edit", "punch_del", "punch_add", "leave_add", "leave_del", "leave_status", "loan_add", "loan_del", "loan_stop",
            "adj_add", "adj_del", "shift")
PAGE = 200
MAX_PAGE = 1000

_pc = [None]
_pc_lock = threading.Lock()


def pc_name():
    """اسم هذا الجهاز وعنوانه على الشبكة («HR-PC-02 · 192.168.1.24») — يُحسب مرة وحدة."""
    if _pc[0] is None:
        with _pc_lock:
            if _pc[0] is None:
                host = ""
                try:
                    host = socket.gethostname()
                except Exception:
                    pass
                ip = ""
                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    try:
                        s.connect(("10.255.255.255", 1)); ip = s.getsockname()[0]
                    finally:
                        s.close()
                except Exception:
                    ip = ""
                if ip.startswith("127."):
                    ip = ""
                _pc[0] = " · ".join(x for x in (host, ip) if x)
    return _pc[0]


# ---------------------------------------------------------------- الإخفاء حسب الصلاحية
def _labels(repo, keys):
    return {repo.CHG_LABELS.get(k, k) for k in keys}


def field_of(repo, r):
    """100.41.0: أي حقل حسّاس (fieldperms) بيخص هالسطر من السجل — أو None. القيم القبلية/الجديدة بتنخفى حسب درجته."""
    from . import fieldperms as FP
    f = str(r.get("field") or "")
    if f.startswith("تراجع: "):
        f = f[len("تراجع: "):]
    ent = r.get("entity")
    rev = getattr(repo, "_chg_rev", None)
    if rev is None:
        rev = {v: k for k, v in repo.CHG_LABELS.items()}
        try:
            repo._chg_rev = rev
        except Exception:
            pass
    for cand in (f, f.split(" (")[0]):
        col = rev.get(cand, cand)
        k = FP.COL.get(col) or FP.EDIT_COLS.get(col)
        if k:
            return k
    if ent == "loan":
        return "loans"
    if ent in ("adjust", "ot"):
        return "ot_pay" if ent == "ot" else ("deductions" if "خصم" in f else "bonuses")
    if ent == "salary":
        if f.startswith("حالة رواتب") or f.startswith("النظام المالي"):     # حالة إقفال الشهر وقواعد النظام: مش راتب موظف
            return None
        return "net_pay" if "كشف حساب" in f else "base_salary"
    return None


def masker(repo, can_salary=True, can_sens=True, lv=None):
    """دالة (سطر، قيمة) ← القيمة أو «••••» لو المستخدم ما عنده صلاحية الرواتب/البيانات الحساسة.
    100.41.0: ودرجات الحقول (fieldperms، من الجلسة repo.fields إن ما انبعتت): الحقل المخفي أو المقنّع قيمته ••••."""
    from . import fieldperms as FP
    money = _labels(repo, repo.CHG_MONEY) | {"حركة كشف حساب", "حذف حركة كشف حساب"}
    sens = _labels(repo, repo.CHG_SENS)
    lv = lv if lv is not None else FP.of(repo)

    def mask(r, val):
        if not val:
            return val
        f = str(r.get("field") or "")
        ent = r.get("entity")
        if not can_salary and (ent in ("salary", "loan", "adjust") or f in money or f.split(" (")[0] in money):
            return "••••"
        if not can_sens and f in sens:
            return "••••"
        if lv is not None:
            k = field_of(repo, r)
            if k and FP.level(lv, k) < FP.VIEW:
                return "••••"
        return val
    return mask


# ---------------------------------------------------------------- القراءة (بالصفحات — ما بنحمّل السجل كله أبداً)
def _where(repo, flt):
    flt = flt or {}
    where, args = [], []
    if flt.get("usr"):
        where.append("c.usr=?"); args.append(str(flt["usr"]))
    if flt.get("emp_id"):
        where.append("c.emp_id=?"); args.append(int(flt["emp_id"]))
    ents = flt.get("entity")
    if ents:
        ents = [ents] if isinstance(ents, str) else list(ents)
        where.append("c.entity IN (%s)" % ",".join("?" * len(ents))); args.extend(ents)
    if flt.get("d_from"):
        where.append("c.ts>=?"); args.append(str(flt["d_from"])[:10])
    if flt.get("d_to"):
        where.append("c.ts<?"); args.append(str(flt["d_to"])[:10] + " 99")      # يشمل كل ساعات آخر يوم
    scope = getattr(repo, "scope", None)
    if scope:                                                       # مستخدم مقيّد بأقسام: تعديلات موظفي أقسامه بس
        ids = sorted(int(x) for x in scope)
        where.append("c.emp_id IN (SELECT id FROM employees WHERE dept_id IN (%s))" % ",".join("?" * len(ids))); args.extend(ids)
    q = str(flt.get("q") or "").strip()
    join = bool(q)
    if q:
        like = "%" + q.replace("[", "[[]").replace("%", "[%]").replace("_", "[_]") + "%" if repo.db.kind == "mssql" else \
               "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        esc = "" if repo.db.kind == "mssql" else " ESCAPE '\\'"
        where.append("(" + " OR ".join("%s LIKE ?%s" % (c, esc) for c in ("c.field", "c.usr", "c.reason", "c.pc", "e.name_ar", "e.code")) + ")")
        args.extend([like] * 6)
    return where, args, join


def page(repo, flt=None, before_id=0, n=PAGE):
    """صفحة من السجل (الأحدث أولاً) بعد سطر before_id — تصفّح بالمفتاح (keyset) فالصفحة المية بنفس سرعة الأولى."""
    n = max(1, min(int(n or PAGE), MAX_PAGE))
    where, args, _ = _where(repo, flt)
    if before_id:
        where.append("c.id<?"); args.append(int(before_id))
    top, limit = ("TOP %d " % n, "") if repo.db.kind == "mssql" else ("", " LIMIT %d" % n)
    sql = ("SELECT " + top + "c.id, c.ts, c.usr, c.pc, c.entity, c.ref_id, c.emp_id, c.field, c.old_val, c.new_val, c.reason, c.undo_of, c.meta, "
           "e.name_ar AS emp_name, e.code AS emp_code FROM change_log c LEFT JOIN employees e ON e.id=c.emp_id"
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY c.id DESC" + limit)
    rows = repo.db.q(sql, tuple(args))
    return _decode(repo, rows)


def _decode(repo, rows):
    out = []
    for r in rows:
        r = dict(r)
        try:
            r["old_val"] = repo.f.dec("chg_old", r.get("old_val")); r["new_val"] = repo.f.dec("chg_new", r.get("new_val"))
        except Exception:
            r["old_val"] = r["new_val"] = "؟"
        m = r.pop("meta", "") or ""
        op = ""
        if m:
            try:
                op = (json.loads(repo.f.dec("chg_meta", m)) or {}).get("op", "")
            except Exception:
                op = ""
        r["op"] = op
        r["can_undo"] = op in UNDOABLE and not int(r.get("undo_of") or 0)
        for k in ("pc", "reason"):
            r[k] = r.get(k) or ""
        r["undo_of"] = int(r.get("undo_of") or 0)
        r["type"] = TYPE_NAME.get(r.get("entity"), r.get("entity") or "")
        out.append(r)
    ids = [r["id"] for r in out if r["can_undo"]]
    if ids:                                                         # السطور اللي انعملها تراجع من قبل (طلب واحد للصفحة)
        try:
            done = {x["undo_of"] for x in repo.db.q("SELECT undo_of FROM change_log WHERE undo_of IN (%s)" % ",".join("?" * len(ids)), tuple(ids))}
        except Exception:
            done = set()
        for r in out:
            r["undone"] = r["id"] in done
    for r in out:
        r.setdefault("undone", False)
    return out


def count(repo, flt=None):
    where, args, join = _where(repo, flt)
    sql = "SELECT COUNT(*) AS n FROM change_log c" + (" LEFT JOIN employees e ON e.id=c.emp_id" if join else "") + \
          (" WHERE " + " AND ".join(where) if where else "")
    try:
        return int((repo.db.one(sql, tuple(args)) or {}).get("n") or 0)
    except Exception:
        return 0


def users(repo):
    try:
        return sorted({r["usr"] for r in repo.db.q("SELECT DISTINCT usr FROM change_log") if r.get("usr")})
    except Exception:
        return []


def recent(repo, limit=8):
    """لودجت «آخر التعديلات» بالرئيسية: أحدث السطور مبسّطة (القيم مفكوكة — اخفِها بـ masker حسب صلاحية المستخدم)."""
    out = []
    for r in page(repo, None, 0, max(1, min(int(limit or 8), 100))):
        out.append({"id": r["id"], "ts": r["ts"], "usr": r["usr"], "pc": r["pc"], "entity": r["entity"], "type": r["type"],
                    "emp_id": r["emp_id"], "emp_name": r.get("emp_name") or "", "emp_code": r.get("emp_code") or "",
                    "field": r["field"], "old": r["old_val"], "new": r["new_val"], "reason": r["reason"], "undo_of": r["undo_of"]})
    return out


def get(repo, cid):
    r = repo.db.one("SELECT * FROM change_log WHERE id=?", (int(cid),))
    if not r:
        return None
    r = dict(r)
    try:
        r["meta"] = json.loads(repo.f.dec("chg_meta", r.get("meta"))) if r.get("meta") else {}
    except Exception:
        r["meta"] = {}
    try:
        r["old_val"] = repo.f.dec("chg_old", r.get("old_val")); r["new_val"] = repo.f.dec("chg_new", r.get("new_val"))
    except Exception:
        pass
    return r


# ---------------------------------------------------------------- التراجع
# 100.41.0 (مراجعة أمنية): الصلاحية اللازمة لكل نوع تراجع — التراجع بيكتب بنفس الأقسام، فلازم صاحبه يملكها
UNDO_PERM = {"emp": "employees.edit", "punch_edit": "punch.edit", "punch_del": "punch.edit", "punch_add": "punch.edit",
             "leave_add": "leaves", "leave_del": "leaves", "leave_status": "leaves.approve", "loan_add": "loans", "loan_del": "loans",
             "loan_stop": "loans", "adj_add": "adjust", "adj_del": "adjust", "shift": "shifts"}
STALE = "تغيّرت القيمة بعد هذا التعديل، ولا يُكتب فوق التعديل الأحدث. راجع آخر تعديل على الحقل نفسه."


def _same(a, b):
    """نفس القيمة المعروضة بالسجل؟ (500 = 500.0 = "500.00")."""
    a, b = str("" if a is None else a).strip()[:1000], str("" if b is None else b).strip()[:1000]
    if a == b:
        return True
    try:
        return float(a) == float(b)
    except ValueError:
        return False


def undo(repo, cid, by="", can=None):
    """يرجّع القيمة القديمة لسطر واحد ويسجّل التراجع كسطر جديد (undo_of). يرجع رقم سطر التراجع أو يرمي ValueError.
    مراجعة أمنية 100.41.0: السطر لازم يكون موقّع وسليم، الموظف ضمن نطاق أقسام المستخدم، الحقل مسموح له تعديله
    (repo.fields)، can(صلاحية) لو انمرّرت لازم ترجع True لقسم العملية، والقيمة الحالية لازم تكون نفسها اللي كتبها
    التعديل — لو حدا عدّلها بعده بنرفض بدل ما نكتب فوق الأحدث."""
    from .repo import SHARED_LOCK
    with SHARED_LOCK:                                    # تراجعين بنفس اللحظة من نفس الجهاز ما بيمرّوا الاثنين
        return _undo(repo, cid, by, can)


def _undo(repo, cid, by, can):
    from . import auditchain, fieldperms
    raw = repo.db.one("SELECT * FROM change_log WHERE id=?", (int(cid),))
    if raw and not auditchain.chg_row_ok(repo.db, dict(raw)):
        raise ValueError("هذا السطر غير موقّع أو عُدّل من خارج البرنامج، فلا يمكن التراجع عنه")
    r = get(repo, cid)
    if not r:
        raise ValueError("السطر غير موجود")
    if int(r.get("undo_of") or 0):
        raise ValueError("هذا السطر تراجع بحد ذاته، فلا يمكن التراجع عنه")
    m = r.get("meta") or {}
    op = m.get("op")
    if op not in UNDOABLE:
        raise ValueError("هذا النوع من التعديلات لا يدعم التراجع")
    if can is not None and not can(UNDO_PERM[op]):
        raise ValueError("ليس لديك صلاحية هذا القسم، فالتراجع يتطلب صلاحية التعديل نفسها")
    if repo.db.one("SELECT id FROM change_log WHERE undo_of=?", (int(cid),)):
        raise ValueError("تم التراجع عن هذا التعديل سابقاً")
    reason = "تراجع عن التعديل #%d" % int(cid)
    ent, emp_id, field = r["entity"], int(r.get("emp_id") or 0), r["field"]
    if getattr(repo, "scope", None) and emp_id:
        e0 = repo._employee_any(emp_id)
        if e0 and e0.get("dept_id") not in repo.scope:
            raise ValueError("الموظف خارج أقسامك: لا يمكنك التراجع عن تعديلاته")
    log = lambda old, new, ref=None: repo.log_change(by, ent, r["ref_id"] if ref is None else ref, emp_id, "تراجع: " + field, old, new, reason, None, int(cid))
    if op == "emp":
        e = repo._employee_any(emp_id)
        if not e:
            raise ValueError("الموظف غير موجود")
        k, v = m.get("k"), m.get("v")
        if k in fieldperms.EDIT_COLS and k not in repo.editable({k: v}):
            raise ValueError("ليس لديك صلاحية تعديل هذا الحقل")
        if not _same(repo._chg_s(repo._chg_name(k, e.get(k))), r.get("new_val")):
            raise ValueError(STALE)
        if k == "dept_id" and getattr(repo, "scope", None) and v not in (None, "", 0) and int(v) not in repo.scope:
            raise ValueError("الموظف خارج أقسامك: لا يمكنك التراجع عن تعديلاته")
        if k == "code":
            repo.update_employee_code(emp_id, v)
        else:
            if k in ("base_salary", "hourly_rate") and hasattr(repo, "record_salary_edit"):
                # تراجع عن الراتب = تعديل راتب جديد من أول الشهر الحالي، فالأشهر السابقة (خصوصاً المقفلة) تبقى برواتبها
                repo.record_salary_edit(emp_id, {k: v}, by)
            repo.update_employee(emp_id, **{k: v})
        return log(repo._chg_name(k, e.get(k)), repo._chg_name(k, v))
    if op == "punch_edit":
        p = repo.db.one("SELECT * FROM punches WHERE id=?", (int(m["id"]),))
        if not p:
            raise ValueError("البصمة لم تعد موجودة")
        if repo._punch_text(p["ts"], p["punch"]) != r.get("new_val"):
            raise ValueError(STALE)
        repo.edit_punch(p["id"], m["ts"], m.get("punch"), reason, by, undo_of=int(cid))
        return int(cid)
    if op == "punch_del":
        row = m.get("row") or {}
        repo.restore_punch(row, reason, by, undo_of=int(cid))
        return int(cid)
    if op == "punch_add":
        p = repo.db.one("SELECT id FROM punches WHERE code=? AND ts=? AND source IN ('manual','manager-mobile','mobile-fix')", (m["code"], m["ts"]))
        if not p:
            raise ValueError("البصمة لم تعد موجودة")
        repo.delete_punch(p["id"], reason, by, undo_of=int(cid))
        return int(cid)
    if op == "leave_add":
        l = repo.db.one("SELECT id FROM leaves WHERE id=?", (int(m["id"]),))
        if not l:
            raise ValueError("الإجازة لم تعد موجودة")
        with _undo_ctx(repo, reason, cid):
            repo.delete_leave(l["id"], by)
        return int(cid)
    if op == "leave_status":
        cur = repo.db.one("SELECT * FROM leaves WHERE id=?", (int(m["id"]),))
        if not cur:
            raise ValueError("الإجازة لم تعد موجودة")
        if repo._leave_text(cur) != r.get("new_val"):
            raise ValueError(STALE)
        with _undo_ctx(repo, reason, cid):
            repo.set_leave_status(int(m["id"]), m["v"], by)
        return int(cid)
    if op == "leave_del":
        row = dict(m.get("row") or {})
        repo.guard_open_range(row.get("start_d"), row.get("end_d"), "استرجاع إجازة")
        lid = repo.db.insert("leaves", {k: (row.get(k) if row.get(k) is not None else "") for k in ("emp_id", "kind", "start_d", "end_d", "days", "status", "note", "created", "decided_by")})
        return log("", repo._leave_text(row), lid)
    if op == "loan_add":
        if not repo.db.one("SELECT id FROM loans WHERE id=?", (int(m["id"]),)):
            raise ValueError("السلفة لم تعد موجودة")
        with _undo_ctx(repo, reason, cid):
            repo.delete_loan(int(m["id"]), by)
        return int(cid)
    if op == "loan_del":
        row = m.get("row") or {}
        with _undo_ctx(repo, reason, cid):
            repo.add_loan(row["emp_id"], row["amount"], row["installment"], row["start_month"], row.get("note") or "", by)
        return int(cid)
    if op == "loan_stop":
        cur = repo.db.one("SELECT stopped FROM loans WHERE id=?", (int(m["id"]),))
        if not cur:
            raise ValueError("السلفة لم تعد موجودة")
        if bool(int(cur["stopped"] or 0)) == bool(m.get("v")):
            raise ValueError(STALE)
        with _undo_ctx(repo, reason, cid):
            repo.stop_loan(int(m["id"]), bool(m.get("v")), by)
        return int(cid)
    if op == "adj_add":
        if not repo.db.one("SELECT id FROM adjustments WHERE id=?", (int(m["id"]),)):
            raise ValueError("السطر لم يعد موجوداً")
        with _undo_ctx(repo, reason, cid):
            repo.delete_adjustment(int(m["id"]), by)
        return int(cid)
    if op == "adj_del":
        row = m.get("row") or {}
        with _undo_ctx(repo, reason, cid):
            repo.add_adjustment(row["emp_id"], row["month"], row["kind"], row.get("amount") or 0, row.get("hours") or 0, row.get("note") or "", by)
        return int(cid)
    if op == "shift":
        cur = repo.db.one("SELECT * FROM shifts WHERE id=?", (int(m["id"]),))
        if not cur:
            raise ValueError("الوردية لم تعد موجودة")
        if m.get("k") not in repo.SHIFT_COLS:
            raise ValueError("هذا النوع من التعديلات لا يدعم التراجع")
        if not _same(repo._chg_s(cur.get(m["k"])), r.get("new_val")):
            raise ValueError(STALE)
        with _undo_ctx(repo, reason, cid):
            repo.update_shift(int(m["id"]), by, **{m["k"]: m["v"]})
        return int(cid)
    raise ValueError("هذا النوع من التعديلات لا يدعم التراجع")


_UNDO = threading.local()


class _undo_ctx:
    """أثناء التراجع: أي سطر بيكتبه الـ repo (حذف السلفة، تغيير الحالة...) بياخد السبب ورقم السطر الأصلي."""
    def __init__(self, repo, reason, cid):
        self.reason, self.cid = reason, int(cid)

    def __enter__(self):
        _UNDO.cur = (self.reason, self.cid)

    def __exit__(self, *a):
        _UNDO.cur = None


def undo_context():
    return getattr(_UNDO, "cur", None)


def verify(repo, limit=20000):
    from . import auditchain
    return auditchain.verify_chg(repo.db, limit=limit)


def verify_text(res):
    if not res.get("keyed"):
        return "السجل غير موقّع (قاعدة بدون مفتاح)"
    if not res["ok"]:
        if not res["broken"][0][0]:                         # مرساة الذيل: حذف آخر الأسطر
            return "تحذير: " + res["broken"][0][1]
        return "تحذير: %d سطر فيه تلاعب أو حذف، أول واحد #%s" % (len(res["broken"]), res["broken"][0][0])
    t = "السجل سليم: %d سطر موقّع" % res["checked"]
    if res.get("legacy"):
        t += " · %d سطر قديم قبل التوقيع" % res["legacy"]
    if res.get("unsigned"):
        t += " · %d سطر غير موقّع" % res["unsigned"]
    return t
