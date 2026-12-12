# -*- coding: utf-8 -*-
"""100.22.0 — التوقيع الإلكتروني ومحفظة الموظف.

التوقيع: الإدارة ترسل مستنداً (عقد، إنذار، استلام عهدة، سياسة) لموظف أو أكثر ← يظهر في تطبيق البصمة ←
الموظف يقرأ ويرسم توقيعه ويكتب اسمه للتأكيد ← يُحفظ مع وقت التوقيع وعنوان الجهاز وجهاز الجوال الموثّق،
وبصمة SHA-256 تربط نص المستند بالتوقيع: أي تعديل لاحق على النص أو الصورة يكشفه «تحقق».
الطلب نفسه موقّع بمفتاح الجوال المربوط (HMAC) — لا يستطيع أحد التوقيع بدل الموظف من جهاز آخر."""
import base64
import hashlib
import json
from datetime import date, datetime

MAX_SIG = 300_000          # حجم صورة التوقيع (PNG) بالبايت
KINDS = {"contract": "عقد عمل", "warning": "إنذار", "custody": "استلام عهدة", "policy": "سياسة / تعميم", "other": "مستند"}


def _all(repo):
    try:
        return json.loads(repo.setting("esign_docs", "[]") or "[]")
    except ValueError:
        return []


def _save(repo, docs):
    repo.set_setting("esign_docs", json.dumps(docs[-2000:], ensure_ascii=False))


def digest(doc, sig_b64, signer, ts, dev):
    raw = "|".join([str(doc["id"]), doc["title"], doc["body"], str(doc["emp_id"]), signer, ts, dev, sig_b64])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def send(repo, emp_ids, title, body, kind="other", by=""):
    title, body = str(title or "").strip()[:150], str(body or "").strip()[:20000]
    if not title or not body:
        raise ValueError("العنوان والنص مطلوبان")
    docs = _all(repo); nid = max([d["id"] for d in docs] or [0]) + 1; out = []
    for eid in emp_ids:
        docs.append({"id": nid, "emp_id": int(eid), "title": title, "body": body, "kind": kind if kind in KINDS else "other",
                     "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "by": by, "status": "pending"})
        out.append(nid); nid += 1
    _save(repo, docs)
    return out


def for_emp(repo, eid, with_body=False):
    rows = [d for d in _all(repo) if d["emp_id"] == eid]
    rows.sort(key=lambda d: (d["status"] != "pending", d["created"]), reverse=False)
    keep = ("id", "title", "kind", "created", "status", "signed_at") + (("body",) if with_body else ())
    return [{k: d.get(k) for k in keep} for d in rows][:50]


def get(repo, doc_id):
    return next((d for d in _all(repo) if d["id"] == int(doc_id)), None)


def sign(repo, eid, doc_id, sig_b64, typed_name, ip="", dev=""):
    docs = _all(repo)
    d = next((x for x in docs if x["id"] == int(doc_id or 0)), None)
    if not d or d["emp_id"] != eid:
        raise PermissionError("المستند غير موجود")
    if d["status"] != "pending":
        raise ValueError("تم التعامل مع هذا المستند سابقاً")
    try:
        png = base64.b64decode(str(sig_b64 or ""), validate=True)
    except Exception:
        raise ValueError("صورة التوقيع غير صالحة")
    if not png.startswith(b"\x89PNG") or not 200 < len(png) <= MAX_SIG:
        raise ValueError("ارسم توقيعك بوضوح")
    e = repo.employee(eid) or {}
    name = (e.get("name_ar") or e.get("name") or "").strip()
    norm = lambda s: "".join(str(s).split())
    if not typed_name or norm(typed_name) != norm(name):
        raise ValueError("اكتب اسمك كما هو مسجّل للتأكيد")
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    d.update(status="signed", signed_at=ts, sig=sig_b64, signer=name, ip=str(ip)[:60], dev=str(dev)[:80])
    d["hash"] = digest(d, sig_b64, name, ts, d["dev"])
    _save(repo, docs)
    try:
        repo.audit("mobile:" + str(dev), "توقيع إلكتروني: %s — %s" % (name, d["title"]))
    except Exception:
        pass
    return {"ok": True, "signed_at": ts, "hash": d["hash"][:16]}


def reject(repo, eid, doc_id, reason=""):
    docs = _all(repo)
    d = next((x for x in docs if x["id"] == int(doc_id or 0)), None)
    if not d or d["emp_id"] != eid or d["status"] != "pending":
        raise ValueError("المستند غير متاح")
    d.update(status="rejected", signed_at=datetime.now().strftime("%Y-%m-%d %H:%M"), reason=str(reason or "")[:300])
    _save(repo, docs)
    return {"ok": True}


def verify(doc):
    """True لو النص والتوقيع لم يُعدّلا بعد التوقيع."""
    if doc.get("status") != "signed":
        return False
    return digest(doc, doc.get("sig", ""), doc.get("signer", ""), doc.get("signed_at", ""), doc.get("dev", "")) == doc.get("hash")


def listing(repo, status=None):
    names = {e["id"]: e.get("name_ar") or e.get("name", "") for e in repo.employees()}
    rows = [d for d in _all(repo) if not status or d["status"] == status]
    return [{**{k: d.get(k) for k in ("id", "emp_id", "title", "kind", "created", "status", "signed_at", "hash")}, "name": names.get(d["emp_id"], "#%s" % d["emp_id"]),
             "valid": verify(d) if d["status"] == "signed" else None} for d in sorted(rows, key=lambda x: x["id"], reverse=True)]


# ------------------------------------------------------------ المحفظة
def wallet(repo, eid, month=None):
    """كل ما يخص الموظف مالياً بمكان واحد: الراتب، الإجازات، السلف، نقاط الالتزام، والمستندات بانتظار توقيعه."""
    from . import attendance as A, summary
    month = month or date.today().strftime("%Y-%m")
    out = {"month": month, "net": None, "remaining": 0, "installment": 0, "currency": repo.setting("currency_symbol", "") or "₪"}
    if repo.setting("mobile_payslip", "1") == "1":
        c = summary.employee_card(repo, eid, month)
        if c:
            out.update(net=c["net"], remaining=c["loan_remaining"], installment=c["loan_installment"], ot_pay=c["ot_pay"], bonus=c["bonus"], deduct=c["deduct_other"])
    ent, used, left = repo.annual_balance(eid, date.today().year)
    out.update(leave_entitled=ent, leave_used=used, leave_left=left)
    pts = 0; streak = 0; best = 0
    try:
        res = A.month_all(repo, month, eid)
        rows = res[0]["rows"] if res else []
        for r in rows:
            k = r.get("kind")
            if k in ("present", "offwork"):
                pts += 10; streak += 1; best = max(best, streak)
            elif k in ("late", "incomplete"):
                pts += 3; streak = 0
            elif k == "absent":
                pts -= 5; streak = 0
    except Exception:
        pass
    level = "ذهبي" if pts >= 200 else "فضي" if pts >= 120 else "برونزي"
    out.update(points=max(0, pts), streak=best, level=level, to_sign=sum(1 for d in for_emp(repo, eid) if d["status"] == "pending"))
    return out
