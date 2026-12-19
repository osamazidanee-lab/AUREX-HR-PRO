"""أذونات المشاوير: طلب من جوال الموظف ← موافقة المدير ← بدء المشوار ← الرجوع.
مشوار العمل يُحسب من الدوام، والمشوار الخاص يُخصم من ساعاته (انظر attendance.day_row)."""
import re
from datetime import datetime, timedelta

KINDS = {"work": "مشوار عمل", "private": "مشوار خاص"}
OPEN = ("pending", "approved", "out")


def _now(now):
    return now or datetime.now()


def _day(now):
    return _now(now).strftime("%Y-%m-%d")


def _ts(now):
    return _now(now).strftime("%Y-%m-%d %H:%M:%S")


def latest(repo, emp_id, now=None):
    """آخر طلب لهذا الموظف اليوم (أو None)."""
    rows = repo.db.q("SELECT * FROM errands WHERE emp_id=? AND day=? ORDER BY id DESC", (emp_id, _day(now)))
    return rows[0] if rows else None


def _open(repo, emp_id, now=None):
    r = latest(repo, emp_id, now)
    return r if r and r["status"] in OPEN else None


def request(repo, emp_id, kind, place, expected, note="", now=None):
    kind, place, expected = str(kind), str(place).strip()[:100], str(expected).strip()
    if kind not in KINDS:
        raise ValueError("نوع المشوار غير معروف")
    if not place:
        raise ValueError("اكتب جهة المشوار")
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", expected):
        raise ValueError("وقت الرجوع المتوقع بصيغة 14:30")
    if _open(repo, emp_id, now):
        raise ValueError("لديك مشوار مفتوح")
    return repo.db.insert("errands", {"emp_id": emp_id, "day": _day(now), "kind": kind, "place": place, "expected": expected, "note": str(note)[:200],
                                      "status": "pending", "out_ts": "", "back_ts": "", "created": _ts(now), "decided_by": ""})


def move(repo, emp_id, action, now=None):
    """start: بعد الموافقة ← خارج. back: الرجوع. cancel: إلغاء قبل البدء."""
    r = _open(repo, emp_id, now)
    allowed = {"start": ("approved",), "back": ("out",), "cancel": ("pending", "approved")}
    if action not in allowed:
        raise ValueError("إجراء غير معروف")
    if not r or r["status"] not in allowed[action]:
        raise ValueError("لا يمكن تنفيذ ذلك الآن، حدّث الشاشة")
    if action == "start":
        repo.db.x("UPDATE errands SET status='out', out_ts=? WHERE id=?", (_ts(now), r["id"]))
    elif action == "back":
        repo.db.x("UPDATE errands SET status='done', back_ts=? WHERE id=?", (_ts(now), r["id"]))
    else:
        repo.db.x("UPDATE errands SET status='cancelled' WHERE id=?", (r["id"],))


def close_on_punch(repo, emp_id, now=None):
    """بصمة خروج: تُنهي المشوار الجاري، وتلغي طلباً لم يبدأ."""
    r = _open(repo, emp_id, now)
    if r:
        move(repo, emp_id, "back" if r["status"] == "out" else "cancel", now)


def decide(repo, rid, approve, by="", now=None):
    """يرجع False إن كان الطلب غير معلّق (عولج سابقاً أو من يوم فائت)."""
    r = repo.db.one("SELECT * FROM errands WHERE id=?", (rid,))
    if not r or r["status"] != "pending" or r["day"] != _day(now):
        return False
    repo.db.x("UPDATE errands SET status=?, decided_by=? WHERE id=? AND status='pending'", ("approved" if approve else "rejected", by[:60], rid))
    return True


def public(r):
    """الحقول التي تُرسل للجوال."""
    if not r:
        return None
    return {"id": r["id"], "kind": r["kind"], "kind_label": KINDS.get(r["kind"], r["kind"]), "place": r["place"], "expected": r["expected"],
            "note": r["note"], "status": r["status"], "out": r["out_ts"][11:16], "back": r["back_ts"][11:16]}


def board(repo, now=None):
    """لتطبيق المدير: المعلّقة، ومن هم في مشوار الآن."""
    f = getattr(repo, "employee_names", None)           # 101.x (الأداء): نفس {id: الاسم} ونفس النطاق بلا فك تشفير كل الموظفين
    names = f(False) if callable(f) else {e["id"]: e["name"] for e in repo.employees(False)}
    rows = repo.db.q("SELECT * FROM errands WHERE day=? AND status IN ('pending','out') ORDER BY id", (_day(now),))
    sc = getattr(repo, "scope", None)                   # 100.30.1: جوال مدير مقيّد بأقسام يرى مشاوير موظفي أقسامه فقط
    pick = lambda st: [{**public(r), "emp": names.get(r["emp_id"], "؟")} for r in rows if r["status"] == st and (not sc or r["emp_id"] in names)]
    return {"pending": pick("pending"), "out": pick("out")}


def _parse_ts(s):
    """مطابق لـ strptime(s, "%Y-%m-%d %H:%M:%S") (نفس النتيجة ونفس رفض القيم غير الصالحة) لكن أسرع بنحو 10 مرات —
    مهم لأن خصم الإذن/الاستراحة يحلّل بصمات كل السنين مع كل كشف حضور."""
    if len(s) == 19 and s.isascii() and s[4] == "-" and s[7] == "-" and s[10] == " " and s[13] == ":" and s[16] == ":" and s[:4].isdigit():
        return datetime.fromisoformat(s)
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


def _code_ids(repo, emp=None):
    """{رقم الموظف: معرّفه} لكل الموظفين (بمن فيهم المعطَّلين) — استعلام عمودين بدل فك تشفير كل الموظفين بصورهم.
    emp (100.30.1): موظف واحد فقط ← رقمه هو فقط."""
    if emp is not None:
        return {str(emp["code"]): emp["id"]}
    try:
        return {str(r["code"]): r["id"] for r in repo.db.q("SELECT id, code FROM employees")}
    except Exception:
        return {e["code"]: e["id"] for e in repo.employees_unscoped(False)}


def _src(repo, d_from):
    """100.51.0: الجدول الأساسي، أو مع الأرشيف لو النافذة بترجع لقبل حد الأرشفة (Repo.punch_src)."""
    f = getattr(repo, "punch_src", None)
    if f is None:
        return "punches"
    return f("" if d_from is None else d_from.isoformat() + " 00:00:00")


def _window(d_from, d_to, emp, col="ts"):
    """(شرط SQL، معاملات) لنافذة الأيام [d_from..d_to] ضمناً ولموظف واحد إن طُلب (100.30.1).
    الإقران في _permit_intervals و_break_intervals لكل (موظف، يوم) على حدة، فبصمات الأيام خارج النافذة لا تغيّر
    فترات أيام النافذة — والنتيجة لأيام النافذة مطابقة حرفياً لقراءة كل السنين."""
    from datetime import timedelta as _td
    sql, params = "", []
    if d_from is not None:
        sql += " AND %s>=?" % col; params.append(d_from.isoformat() + " 00:00:00")
    if d_to is not None:
        sql += " AND %s<?" % col; params.append((d_to + _td(days=1)).isoformat() + " 00:00:00")
    if emp is not None:
        sql += " AND code=?"; params.append(str(emp["code"]))
    return sql, params


def private_map(repo, d_from=None, d_to=None, emp=None):
    """{emp_id: {YYYY-MM-DD: [(خرج, رجع)]}} للمشاوير الخاصة. بلا رجوع مسجَّل: حتى نهاية اليوم (يُقصّ عند آخر بصمة).
    100.30.1 (5000 موظف): d_from/d_to (تواريخ، ضمناً) تحصر القراءة بأيام المدى المطلوب، وemp بموظف واحد — مفاتيح الأيام
    داخل المدى تبقى مطابقة لقراءة كل التاريخ (الإقران لكل يوم على حدة). بلا معاملات: كل التاريخ كما كان."""
    out = {}
    sql, params = "SELECT * FROM errands WHERE kind='private' AND status IN ('out','done')", []
    if d_from is not None:
        sql += " AND day>=?"; params.append(d_from.isoformat())
    if d_to is not None:
        sql += " AND day<=?"; params.append(d_to.isoformat())
    if emp is not None:
        sql += " AND emp_id=?"; params.append(emp["id"])
    for r in repo.db.q(sql, tuple(params)):
        try:
            a = datetime.strptime(r["out_ts"], "%Y-%m-%d %H:%M:%S")
            b = datetime.strptime(r["back_ts"] or r["day"] + " 23:59:59", "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        out.setdefault(r["emp_id"], {}).setdefault(r["day"], []).append((a, b))
    _permit_intervals(repo, out, d_from, d_to, emp)
    _break_intervals(repo, out, d_from, d_to, emp)
    return out


def _break_intervals(repo, out, d_from=None, d_to=None, emp=None):
    """استراحات تطبيق الموظفين (بصمتا 2 و3 من الجوال، 10.9.0) تُخصم من ساعات اليوم:
    كلها إن كانت الاستراحة غير مدفوعة، أو ما زاد على المسموح فقط (العدد × المدة) إن فُعّل «التجاوز يُخصم».
    بصمات الاستراحة من أجهزة البصمة لا تتأثر (سلوكها كما كان)."""
    from . import appctl, punchkinds as PK
    c = appctl.cfg(repo)
    if c["break_paid"] and not c["break_over_late"]:
        return
    try:
        w, wp = _window(d_from, d_to, emp)
        rows = repo.db.q("SELECT code,ts,punch FROM %s WHERE punch IN (2,3)" % _src(repo, d_from) + w + " AND source IN ('mobile','mobile-offline') ORDER BY ts", tuple(wp))
    except Exception:
        return
    if not rows:
        return
    ids = _code_ids(repo, emp)
    by = {}
    for r in rows:
        by.setdefault((r["code"], str(r["ts"])[:10]), []).append((str(r["ts"])[:19], int(r["punch"])))
    allow = c["break_count"] * c["break_min"] * 60
    for (code, day), lst in by.items():
        eid = ids.get(code)
        if eid is None:
            continue
        spans = []
        for a, b in PK.pairs(lst, PK.BREAK_OUT, PK.BREAK_IN):
            try:
                ta = _parse_ts(a)
                tb = _parse_ts(b) if b else _parse_ts(day + " 23:59:59")
            except ValueError:
                continue
            spans.append((ta, tb))
        if not c["break_paid"]:
            out.setdefault(eid, {}).setdefault(day, []).extend(spans)
            continue
        left = allow                                  # مدفوعة: نخصم ما بعد استنفاد المسموح فقط
        for ta, tb in spans:
            d = (tb - ta).total_seconds()
            if d <= left:
                left -= d; continue
            out.setdefault(eid, {}).setdefault(day, []).append((ta + timedelta(seconds=left), tb)); left = 0


def _permit_intervals(repo, out, d_from=None, d_to=None, emp=None):
    """«خروج بإذن» ثم «رجوع من إذن» بالبصمة (حالتا 4 و5) تُخصمان من ساعات اليوم كالمشوار الخاص."""
    from . import punchkinds as PK
    try:
        w, wp = _window(d_from, d_to, emp)
        rows = repo.db.q("SELECT code,ts,punch FROM %s WHERE punch IN (4,5)" % _src(repo, d_from) + w + " ORDER BY ts", tuple(wp))
    except Exception:
        return
    if not rows:
        return
    ids = _code_ids(repo, emp)
    by = {}
    for r in rows:      # الإقران لكل يوم على حدة: خروج بلا رجوع لا يبتلع إذن يوم لاحق
        by.setdefault((r["code"], str(r["ts"])[:10]), []).append((str(r["ts"]), int(r["punch"])))
    for (code, _day), lst in by.items():
        eid = ids.get(code)
        if eid is None:
            continue
        for a, b in PK.pairs(lst, PK.PERMIT_OUT, PK.PERMIT_IN):
            try:
                ta = _parse_ts(a[:19])
                tb = _parse_ts(b[:19]) if b else _parse_ts(a[:10] + " 23:59:59")
            except ValueError:
                continue
            out.setdefault(eid, {}).setdefault(a[:10], []).append((ta, tb))
