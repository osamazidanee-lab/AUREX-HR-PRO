"""101.1.0: طلبات «بموافقة المدير».

مستخدم عملياته «بموافقة المدير» (perms.needs_approval) ما بتنحفظ مباشرة: بتنسجّل طلب بجدول approval_requests
والقيمة القديمة بتضل زي ما هي. المدير بيوافق (فتتطبّق العملية فعلاً، باسم صاحب الطلب ومعها «بموافقة فلان») أو بيرفض
(بسبب اختياري) أو بيأجّل التذكير. صاحب الطلب بيشوف نتيجة طلبه (mine / mark_seen).

مين بيقرّر: مدير النظام دايماً، ومعه أي مستخدم مسجّل معتمداً لصاحب الطلب (approvers / set_approvers) — والمعتمد
ما بيقرّر بطلبه هو. كل عملية إلها «مطبّق» بـ APPLY: نفس دوال repo العادية، فكل القيود (الشهر المقفل، أقسام المستخدم،
البصمة المكررة) بتنفحص مرة تانية وقت الموافقة."""
import json
from datetime import datetime, timedelta

from . import perms

STATUS_AR = {"pending": "بانتظار موافقة المدير", "approved": "تمت الموافقة", "rejected": "مرفوض", "cancelled": "أُلغي"}
OPS = perms.APPROVAL_LABEL


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _uname(user):
    return str((user or {}).get("username") or "")


_ENC = "enc1:"


def _seal(repo, name, text):
    """5.1: نص الطلب وقيمه تُحفظ مشفّرة مثل بيانات الموظف الحساسة (الراتب، الرقم الوطني، الحساب البنكي)."""
    text = str(text or "")
    if not text:
        return ""
    try:
        return _ENC + repo.f.enc("apr." + name, text)
    except Exception:
        return text


def _open(repo, name, val):
    val = val or ""
    if repo is None or not str(val).startswith(_ENC):
        return val
    try:
        return repo.f.dec("apr." + name, str(val)[len(_ENC):])
    except Exception:
        return ""


def _row(r, repo=None):
    d = dict(r)
    for k in ("old_txt", "new_txt", "payload"):
        d[k] = _open(repo, k, d.get(k))
    try:
        d["payload"] = json.loads(d.get("payload") or "{}")
    except ValueError:
        d["payload"] = {}
    d["op_label"] = OPS.get(d.get("op"), d.get("op"))
    d["status_label"] = STATUS_AR.get(d.get("status"), d.get("status"))
    return d


# ---------------- مين بيعتمد
def approvers(repo, username):
    """[الأساسي، الاحتياطي] لصاحب الطلب (أسماء مستخدمين). فاضي = مدير النظام بس."""
    try:
        d = json.loads(repo.setting("apr_approvers", "{}") or "{}")
    except ValueError:
        d = {}
    v = d.get(str(username)) if isinstance(d, dict) else None
    return [str(x) for x in v if x][:2] if isinstance(v, list) else []


def set_approvers(repo, username, names):
    try:
        d = json.loads(repo.setting("apr_approvers", "{}") or "{}")
    except ValueError:
        d = {}
    if not isinstance(d, dict):
        d = {}
    names = [str(x).strip() for x in (names or []) if str(x).strip() and str(x).strip() != str(username)][:2]
    if names:
        d[str(username)] = names
    else:
        d.pop(str(username), None)
    repo.set_setting("apr_approvers", json.dumps(d, ensure_ascii=False))


def is_approver(repo, username):
    """هل «username» معتمد لأي مستخدم؟ (بيشوف بطاقة الموافقات وصفحتها حتى لو مش مدير نظام)."""
    try:
        d = json.loads(repo.setting("apr_approvers", "{}") or "{}")
    except ValueError:
        return False
    u = str(username or "")
    return bool(u) and isinstance(d, dict) and any(u in (v or []) for v in d.values() if isinstance(v, list))


def can_decide(repo, user, req):
    """هل «user» بيقدر يوافق/يرفض هالطلب؟"""
    if not user or not req:
        return False
    if _uname(user) == str(req.get("usr") or ""):
        return False                                   # ما حدا بيعتمد طلبه هو
    if perms.is_admin_user(user):
        return True
    if _uname(user) not in approvers(repo, req.get("usr")):
        return False
    # المعتمد غير المدير لازم يملك العملية نفسها، والموظف ضمن أقسامه (ما بيعتمد لقسم مش إله)
    if not perms.can(perms.parse(user), perms.APPROVAL_BASE.get(req.get("op"), "users")):
        return False
    sc = perms.scope(user)
    if sc is not None:
        return _emp_dept(repo, req) in sc
    return True


def _emp_dept(repo, req):
    """قسم الموظف صاحب العملية (من رقمه، أو من رقم البصمة للبصمات)."""
    p = req.get("payload") or {}
    eid = int(req.get("emp_id") or 0)
    try:
        if eid:
            r = repo.db.one("SELECT dept_id FROM employees WHERE id=?", (eid,))
        elif p.get("code"):
            r = repo.db.one("SELECT dept_id FROM employees WHERE code=?", (str(p["code"]),))
        elif p.get("id") and str(req.get("op", "")).startswith("punch."):
            r = repo.db.one("SELECT e.dept_id FROM punches p JOIN employees e ON e.code=p.code WHERE p.id=?", (int(p["id"]),))
        else:
            r = None
    except Exception:
        r = None
    return r["dept_id"] if r else None


# ---------------- إنشاء طلب
def submit(repo, user, op, emp_id=0, title="", old_txt="", new_txt="", reason="", payload=None):
    """يسجّل طلباً معلّقاً ويرجع رقمه. السبب إجباري."""
    if op not in OPS:
        raise ValueError("عملية غير معروفة")
    reason = str(reason or "").strip()
    if not reason:
        raise ValueError("اكتب سبب الطلب: إجباري")
    rid = repo.db.insert("approval_requests", {
        "created": _now(), "usr": _uname(user)[:60], "usr_name": str((user or {}).get("full_name") or _uname(user))[:100],
        "op": op, "emp_id": int(emp_id or 0), "title": str(title or OPS[op])[:200], "old_txt": _seal(repo, "old_txt", str(old_txt or "")[:400]),
        "new_txt": _seal(repo, "new_txt", str(new_txt or "")[:400]), "reason": reason[:400],
        "payload": _seal(repo, "payload", json.dumps(payload or {}, ensure_ascii=False)),
        "status": "pending", "decided_by": "", "decided": "", "reject_reason": "", "seen": 0})
    try:
        repo.audit("approvals", "طلب موافقة رقم %s: %s" % (rid, title or OPS[op]))
    except Exception:
        pass
    try:
        from . import events
        events.push(repo, "approvals", "طلب موافقة جديد", "%s: %s" % ((user or {}).get("full_name") or _uname(user), title or OPS[op]), ref=rid)
    except Exception:
        pass
    return rid


def get(repo, rid):
    r = repo.db.one("SELECT * FROM approval_requests WHERE id=?", (int(rid),))
    return _row(r, repo) if r else None


def pending(repo, user=None, include_snoozed=True, now=None):
    """الطلبات المعلّقة اللي بيقدر «user» يقرّر فيها (None = كلها)، الأقدم أولاً."""
    rows = [_row(r, repo) for r in repo.db.q("SELECT * FROM approval_requests WHERE status='pending' ORDER BY id")]
    if user is not None:
        rows = [r for r in rows if can_decide(repo, user, r)]
    if not include_snoozed and user is not None:
        sn = snoozed(repo, _uname(user), now)
        rows = [r for r in rows if r["id"] not in sn]
    return rows


def count_pending(repo, user):
    return len(pending(repo, user))


def mine(repo, username, only_unseen=False, limit=50):
    """طلبات صاحبها «username»: المعلّقة، والمقرَّرة اللي لسا ما شافها (only_unseen) — الأحدث أولاً."""
    rows = [_row(r, repo) for r in repo.db.q("SELECT * FROM approval_requests WHERE usr=? ORDER BY id DESC", (str(username),))][:limit]
    if only_unseen:
        rows = [r for r in rows if r["status"] == "pending" or not int(r.get("seen") or 0)]
    return rows


def recent(repo, limit=100):
    """آخر الطلبات (كل الحالات)، الأحدث أولاً — لسجل صفحة «طلبات الموافقة»."""
    return [_row(r, repo) for r in repo.db.q("SELECT * FROM approval_requests ORDER BY id DESC")][:int(limit)]


def mark_seen(repo, rid, username):
    repo.db.x("UPDATE approval_requests SET seen=1 WHERE id=? AND usr=?", (int(rid), str(username)))


def cancel(repo, rid, username):
    n = repo.db.x("UPDATE approval_requests SET status='cancelled', decided=?, decided_by=?, seen=1 WHERE id=? AND usr=? AND status='pending'",
                  (_now(), str(username)[:60], int(rid), str(username)))
    if not n:
        raise ValueError("الطلب غير موجود أو تم البت فيه")


# ---------------- القرار
def _decide_check(repo, user, rid):
    req = get(repo, rid)
    if not req:
        raise ValueError("الطلب غير موجود")
    if req["status"] != "pending":
        raise ValueError("تم البت في هذا الطلب: %s" % req["status_label"])
    if not can_decide(repo, user, req):
        raise ValueError("ليس لديك صلاحية البت في هذا الطلب")
    return req


def approve(repo, user, rid):
    """يطبّق العملية فعلاً ثم يعلّم الطلب «تمت الموافقة». لو فشل التطبيق (شهر مقفل مثلاً) الطلب بيضل معلّق ويطلع الخطأ."""
    req = _decide_check(repo, user, rid)
    by = "%s (بموافقة %s)" % (req["usr"], _uname(user))
    # حجز الطلب أولاً: مديران على جهازين ما بيطبّقوا نفس الطلب مرتين
    if repo.db.x("UPDATE approval_requests SET status='approving' WHERE id=? AND status='pending'", (int(rid),)) != 1:
        raise ValueError("تم البت في هذا الطلب")
    try:
        APPLY[req["op"]](repo, req["payload"], req["reason"], by)
    except Exception:
        repo.db.x("UPDATE approval_requests SET status='pending' WHERE id=? AND status='approving'", (int(rid),))
        raise
    repo.db.x("UPDATE approval_requests SET status='approved', decided=?, decided_by=? WHERE id=? AND status='approving'",
              (_now(), _uname(user)[:60], int(rid)))
    _unsnooze_all(repo, rid)
    try:
        repo.audit("approvals", "موافقة على الطلب %s: %s" % (rid, req["title"]))
    except Exception:
        pass
    return get(repo, rid)


def reject(repo, user, rid, reason=""):
    req = _decide_check(repo, user, rid)
    repo.db.x("UPDATE approval_requests SET status='rejected', decided=?, decided_by=?, reject_reason=? WHERE id=? AND status='pending'",
              (_now(), _uname(user)[:60], str(reason or "").strip()[:400], int(rid)))
    _unsnooze_all(repo, rid)
    try:
        repo.audit("approvals", "رفض الطلب %s: %s" % (rid, req["title"]))
    except Exception:
        pass
    return get(repo, rid)


# ---------------- «لاحقاً»: تأجيل تذكير طلب لمدير معيّن (إعداد apr_snooze_<المستخدم> = {رقم: حتى})
def _snooze_map(repo, username):
    try:
        d = json.loads(repo.setting("apr_snooze_" + str(username), "{}") or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def snooze(repo, username, rid, minutes=10, until=None):
    d = _snooze_map(repo, username)
    t = until or (datetime.now() + timedelta(minutes=int(minutes)))
    d[str(int(rid))] = t.strftime("%Y-%m-%d %H:%M:%S")
    repo.set_setting("apr_snooze_" + str(username), json.dumps(d))
    return d[str(int(rid))]


def snoozed(repo, username, now=None):
    """أرقام الطلبات المؤجّلة لهالمدير لسا (اللي انتهى تأجيلها بترجع تطلع)."""
    t = (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    return {int(k) for k, v in _snooze_map(repo, username).items() if str(v) > t}


def _unsnooze_all(repo, rid):
    pass        # التأجيلات القديمة بتنتهي لحالها وما بتأثر (الطلب مش معلّق)


def end_of_shift(now=None, hour=17):
    n = now or datetime.now()
    t = n.replace(hour=hour, minute=0, second=0, microsecond=0)
    return t if t > n else n + timedelta(hours=1)


def tomorrow_morning(now=None, hour=8):
    n = now or datetime.now()
    return (n + timedelta(days=1)).replace(hour=hour, minute=0, second=0, microsecond=0)


# ---------------- المطبّقات: نفس دوال repo العادية
def _apply_punch_add(repo, p, reason, by):
    code, ts, kind = str(p["code"]), str(p["ts"]), int(p.get("punch") or 0)
    repo.add_punches(0, [(code, ts, 0, kind)], "manual")
    repo.log_manual_punch(code, ts, p.get("kind_text") or "", "بصمة يدوية (بموافقة المدير)", by)


def _apply_punch_edit(repo, p, reason, by):
    repo.edit_punch(int(p["id"]), p["ts"], p.get("punch"), reason, by)


def _apply_punch_delete(repo, p, reason, by):
    repo.delete_punch(int(p["id"]), reason, by)


def _apply_emp_edit(repo, p, reason, by):
    """p = {"id": رقم الموظف، "fields": {عمود: قيمة جديدة}، "labels": {عمود: اسم}، "old": {عمود: قيمة قديمة}}
    نفس حفظ نافذة الموظف: رقم الموظف (كود البصمة) بفحص التكرار، الراتب بسجل الزيادات من أول الشهر، وسجل التعديلات."""
    eid, fields = int(p["id"]), dict(p.get("fields") or {})
    if not fields:
        raise ValueError("لا يوجد تغيير")
    cur = None
    try:
        cur = repo.employee(eid)
    except Exception:
        cur = None
    new_code = fields.pop("code", None)
    if new_code is not None and str(new_code).strip() and (cur is None or str(new_code).strip() != str(cur.get("code") or "")):
        repo.update_employee_code(eid, str(new_code).strip())
    if fields:
        if cur is not None and hasattr(repo, "record_salary_edit"):
            repo.record_salary_edit(eid, fields, by, old=cur)
        repo.update_employee(eid, **fields)
    labels, old = p.get("labels") or {}, p.get("old") or {}
    if new_code is not None:
        fields["code"] = new_code
    if cur is not None and hasattr(repo, "log_emp_edit"):
        repo.log_emp_edit(cur, fields, by)
    else:
        repo.log_changes([("emp", eid, eid, labels.get(k, k), old.get(k, ""), v, {"op": "emp", "k": k, "v": old.get(k, "")}) for k, v in fields.items()], by)


def _apply_emp_active(repo, p, reason, by):
    repo.set_employees_active([int(x) for x in p.get("ids") or []], bool(p.get("flag")), by)


APPLY = {"punch.add": _apply_punch_add, "punch.edit": _apply_punch_edit, "punch.delete": _apply_punch_delete,
         "emp.edit": _apply_emp_edit, "emp.active": _apply_emp_active}
