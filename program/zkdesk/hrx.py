"""منطق الميزات الإضافية (بلا واجهة): نهاية الخدمة، رقم واتساب، سجلات الإنذارات والعُهد والتقييم."""
import base64, html
import math
from datetime import date, datetime, timedelta
from . import attendance as A

END_REASONS = (("fired", "إنهاء من صاحب العمل / انتهاء العقد / ترك مبرر (م 42-1)"), ("resign", "استقالة (م 42-2)"))


def service_years(start, end):
    """سنوات الخدمة مع كسر السنة (محسوبة على ذكرى التعيين)."""
    if end < start:
        raise ValueError("تاريخ الانتهاء قبل تاريخ التعيين")

    def anniv(n):
        try:
            return start.replace(year=start.year + n)
        except ValueError:                          # 29 شباط
            return start.replace(year=start.year + n, day=28)
    n = end.year - start.year
    if anniv(n) > end:
        n -= 1
    return n + (end - anniv(n)).days / float((anniv(n + 1) - anniv(n)).days)


def end_of_service(start, end, wage, reason):
    """قانون العمل الفلسطيني 7/2000: أجر شهر عن كل سنة بعد إتمام سنة (م 45)، والاستقالة ثلث حتى 5 سنوات
    ثم ثلثان حتى ما دون 10 ثم كاملة (م 42-2). ترجع (السنوات، النسبة، المبلغ)."""
    if float(wage) < 0:
        raise ValueError("الأجر لا يكون سالباً")
    years = service_years(start, end)
    if years < 1:
        return years, 0.0, 0.0
    ratio = 1.0
    if reason == "resign":
        ratio = 1 / 3.0 if years <= 5 else 2 / 3.0 if years < 10 else 1.0
    return years, ratio, round(float(wage) * years * ratio, 2)


def wa_number(phone, country="970"):
    """يحوّل رقم الهاتف لصيغة wa.me (أرقام دولية بلا + ولا أصفار). فارغ إن كان غير صالح."""
    raw = str(phone or "").strip()
    d = "".join(c for c in raw if c.isdigit() and c.isascii())
    if raw.startswith("+"):
        pass
    elif d.startswith("00"):
        d = d[2:]
    elif d.startswith("0"):
        d = country + d[1:]
    return d if 10 <= len(d) <= 15 else ""


TABLES = {"warnings": "hr_warnings", "custody": "hr_custody", "reviews": "hr_reviews"}


def add_record(repo, kind, emp_id, **fields):
    row = {"emp_id": emp_id, "day": fields.get("day") or date.today().isoformat(), "title": (fields.get("title") or "").strip(),
           "detail": (fields.get("detail") or "").strip(), "state": (fields.get("state") or "").strip(), "created": datetime.now().strftime("%Y-%m-%d %H:%M")}
    if not row["title"]:
        raise ValueError("العنوان مطلوب")
    return repo.db.insert(TABLES[kind], row)


def records(repo, kind):
    return repo.db.q("SELECT * FROM %s ORDER BY day DESC, id DESC" % TABLES[kind])


def set_state(repo, kind, rid, state):
    repo.db.x("UPDATE %s SET state=? WHERE id=?" % TABLES[kind], (state, rid))


def delete_record(repo, kind, rid):
    repo.db.x("DELETE FROM %s WHERE id=?" % TABLES[kind], (rid,))


# ------------------------------------------------------------------ ملفات الموظف (مشفّرة داخل القاعدة)
MAX_FILE = 5 * 1024 * 1024


def add_file(repo, emp_id, name, content):
    if not content:
        raise ValueError("الملف فارغ")
    if len(content) > MAX_FILE:
        raise ValueError("الحد الأقصى للملف 5 ميجابايت")
    return repo.db.insert("hr_files", {"emp_id": emp_id, "name": name[-200:], "size": len(content),
                                       "data": repo.f.enc("file_data", base64.b64encode(content).decode("ascii")),
                                       "created": datetime.now().strftime("%Y-%m-%d %H:%M")})


def files(repo, emp_id):
    return repo.db.q("SELECT id, name, size, created FROM hr_files WHERE emp_id=? ORDER BY id DESC", (emp_id,))


def file_content(repo, fid):
    r = repo.db.one("SELECT data FROM hr_files WHERE id=?", (fid,))
    return base64.b64decode(repo.f.dec("file_data", r["data"])) if r else b""


def delete_file(repo, fid):
    repo.db.x("DELETE FROM hr_files WHERE id=?", (fid,))


# ------------------------------------------------------------------ الخطابات
LETTERS = (("salary", "تعريف راتب"), ("experience", "شهادة خبرة"), ("work", "إفادة عمل"))


def letter_html(kind, emp, company, to="", today=None):
    """نص الخطاب HTML؛ كل القيم المُدخلة تُهرَّب."""
    esc = html.escape
    today = today or date.today().isoformat()
    title = dict(LETTERS)[kind]
    who = "السيد/ة <b>%s</b> (رقم وظيفي %s)" % (esc(emp.get("name") or ""), esc(str(emp.get("code") or "")))
    if emp.get("national_id"):
        who += "، رقم الهوية %s" % esc(emp["national_id"])
    job = esc(emp.get("job_title") or "—"); hired = esc(emp.get("hire_date") or "—")
    if kind == "salary":
        hourly = emp.get("salary_type") == "hourly"
        pay = float(emp.get("hourly_rate" if hourly else "base_salary") or 0)
        if not pay:
            raise ValueError("لا يوجد أجر مسجَّل لهذا الموظف")
        body = "نفيد بأن %s يعمل لدينا بوظيفة %s منذ تاريخ %s، و%s <b>%.2f</b>." % (who, job, hired, "أجر الساعة" if hourly else "راتبه الأساسي الشهري", pay)
    elif kind == "experience":
        body = "نشهد بأن %s عمل لدينا بوظيفة %s من تاريخ %s حتى تاريخ %s." % (who, job, hired, esc(today))
    else:
        body = "نفيد بأن %s يعمل لدينا بوظيفة %s منذ تاريخ %s، وما زال على رأس عمله حتى تاريخه." % (who, job, hired)
    return ("<html dir='rtl'><body style='font-family:Segoe UI;font-size:12pt'><h2 align='center'>%s</h2><h1 align='center'>%s</h1>"
            "<p align='left'>التاريخ: %s</p><p>%s</p><p>تحية طيبة وبعد،</p><p>%s</p><p>أُعطي هذا الخطاب بناءً على طلبه دون أدنى مسؤولية على الشركة تجاه الغير.</p>"
            "<br><br><p align='left'>التوقيع والختم<br><br>..............................</p></body></html>") % (
        esc(company or ""), title, esc(today), "إلى: %s" % esc(to) if to else "إلى من يهمه الأمر", body)


# ------------------------------------------------------------------ تنبيهات الرئيسية
# 100.37.3: كل الوثائق اللي بنتابع انتهاءها بمكان واحد (الرئيسية، المتابعة، تيليجرام)
DOC_KINDS = (("iqama_exp", "الهوية / الإقامة"), ("passport_exp", "جواز السفر"), ("permit_exp", "تصريح العمل"),
             ("medical_exp", "الفحص الطبي"), ("contract_end", "العقد"))


def doc_rows(repo, today=None, days=30, extra=()):
    """[(الموظف، نوع الوثيقة، التاريخ، الأيام المتبقية — سالب = منتهية)] للموظفين الفعّالين، الأقرب أولاً.
    الوثائق المنتهية من أكثر من 30 يوم ما بتطلع (حتى ما تضل التنبيهات تتكرر على موظف قديم)."""
    today = today or date.today(); kinds = tuple(DOC_KINDS) + tuple(extra); out = []
    cols = ", ".join(k for k, _ in kinds)
    for r in repo.db.q("SELECT id, code, name_ar, %s FROM employees WHERE active=1" % cols):
        for k, lbl in kinds:
            v = str(r.get(k) or "").strip()[:10]
            if len(v) != 10:
                continue
            try:
                left = (date.fromisoformat(v) - today).days
            except ValueError:
                continue
            if -30 <= left <= days:
                out.append({"emp_id": r["id"], "code": r.get("code"), "name": r.get("name_ar") or "", "key": k, "kind": lbl, "date": v, "left": left})
    out.sort(key=lambda x: x["left"])
    return out


def alerts(repo, today=None, days=60):
    """(وثائق منتهية، وثائق تنتهي خلال المدة، طلبات إجازة معلّقة) — استعلام خفيف بلا فك تشفير."""
    today = today or date.today(); limit = (today + timedelta(days=days)).isoformat(); now = today.isoformat()
    gone = soon = 0
    for r in repo.db.q("SELECT %s FROM employees WHERE active=1" % ", ".join(k for k, _ in DOC_KINDS)):
        for v in r.values():
            if v and len(v) == 10:
                if v < now:
                    gone += 1
                elif v <= limit:
                    soon += 1
    pending = repo.db.one("SELECT COUNT(*) AS n FROM leaves WHERE status=?", ("pending",))["n"]
    return gone, soon, pending


# ------------------------------------------------------------------ طلبات السلف من الجوال
def add_loan_request(repo, emp_id, amount, months, note=""):
    amount, months = float(amount), int(months)
    if not (0 < amount <= 1000000):          # يرفض أيضاً nan و inf
        raise ValueError("مبلغ السلفة غير صالح")
    if not 1 <= months <= 36:
        raise ValueError("عدد الأشهر من 1 إلى 36")
    if repo.db.one("SELECT id FROM hr_loan_requests WHERE emp_id=? AND status='pending'", (emp_id,)):
        raise ValueError("لديك طلب سلفة بانتظار الرد")
    return repo.db.insert("hr_loan_requests", {"emp_id": emp_id, "amount": repo.f.enc("loan_amount", round(amount, 2)), "months": months, "note": str(note)[:200],
                                               "status": "pending", "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "decided_by": ""})


def loan_requests(repo, status="pending"):
    out = []
    for r in repo.db.q("SELECT * FROM hr_loan_requests WHERE status=? ORDER BY id", (status,)):
        r["amount"] = repo.f.dec_num("loan_amount", r["amount"]); out.append(r)
    return out


def next_month(today=None):
    d = today or date.today()
    return "%04d-%02d" % ((d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1))


_LOAN_LOCK = __import__("threading").RLock()


def decide_loan_request(repo, rid, approve, by="", today=None):
    """عند الموافقة تُنشأ سلفة تبدأ أقساطها من الشهر القادم."""
    with _LOAN_LOCK:                                   # 100.51.1: موافقتان بنفس اللحظة (جوال + تيليجرام / ضغطتين) كانتا تنشئان سلفتين
        r = next((x for x in loan_requests(repo) if x["id"] == rid), None)
        if not r or str(r.get("status") or "pending") != "pending":
            raise ValueError("الطلب غير موجود أو بُتّ فيه")
        if approve:
            installment = math.ceil(round(r["amount"] * 100 / r["months"], 6)) / 100
            repo.add_loan(r["emp_id"], r["amount"], installment, next_month(today), "طلب من الجوال: " + r["note"], by=by)
        repo.db.x("UPDATE hr_loan_requests SET status=?, decided_by=? WHERE id=?", ("approved" if approve else "rejected", by, rid))
    if not approve:
        repo.log_change(by, "loan", rid, r["emp_id"], "طلب سلفة من الجوال", "معلّق · %g" % float(r["amount"] or 0), "مرفوض")


# ------------------------------------------------------------------ المناسبات والالتزام
def occasions(repo, days=14, today=None):
    """أعياد الميلاد وذكرى التعيين خلال المدة: [(بعد كم يوم، التاريخ، الاسم، الوصف)]."""
    today = today or date.today(); out = []
    for e in repo.employees():
        for field, kind in (("birth_date", "birth"), ("hire_date", "hire")):
            try:
                d = date.fromisoformat(str(e.get(field) or ""))
            except ValueError:
                continue
            for year in (today.year, today.year + 1):
                try:
                    nxt = d.replace(year=year)
                except ValueError:
                    nxt = date(year, 3, 1)
                if nxt >= today:
                    break
            left, n = (nxt - today).days, nxt.year - d.year
            if left <= days and n > 0:
                out.append((left, nxt.isoformat(), e["name"], "عيد ميلاد" if kind == "birth" else "ذكرى تعيين (%d سنة)" % n))
    return sorted(out)


def committed(month_data, top=5):
    """الأكثر التزاماً من نتيجة attendance.month_all: أقل غياب ثم أقل تأخير ثم أكثر حضور."""
    rows = [(x["emp"]["name"], x["s"]["present"], x["s"]["absent"], x["s"]["late_days"], x["s"]["late_min"]) for x in month_data if x["s"]["present"]]
    return sorted(rows, key=lambda r: (r[2], r[3], r[4], -r[1], r[0]))[:top]


def attendance_message(kind, name, time_="", company="", today=None):
    day = (today or date.today()).isoformat()
    if kind == "late":
        body = "سُجّل حضورك اليوم %s الساعة %s بعد موعد الدوام. نرجو الالتزام بالموعد." % (day, time_)
    else:
        body = "لم نسجّل لك بصمة حضور اليوم %s. نرجو إعلامنا بسبب الغياب." % day
    return "مرحباً %s،\n%s%s" % (name, body, "\n%s" % company if company else "")


# ------------------------------------------------------------------ قسيمة أسبوعية
def week_start(d=None):
    """السبت الذي يبدأ به أسبوع d."""
    d = d or date.today()
    return d - timedelta(days=(d.weekday() - 5) % 7)


def week_pay(repo, emp, start, today=None):
    """أجر أسبوع (سبت–جمعة). الشهري: الأساسي والبدلات × 12 ÷ 52. بلا سلف وتأمين وضريبة ومكافآت (تُحسب شهرياً)."""
    end = start + timedelta(days=6)
    # 100.37.1: نفس مدخلات كشف الرواتب: الجدول الذكي، المشاوير بعد منتصف الليل، و+12 ساعة لخروج ليلة الجمعة
    c = A.range_ctx(repo, start, end, emp)
    dflt, fn = c["dflt"], A.ctx_resolver(c, emp)
    punches = [p["ts"] for p in repo.punches(c["p_from"], c["p_to"]) if p["code"] == emp["code"]]
    rows, s = A.range_rows(fn, punches, start, end, c["hol"], today, c["lm"].get(emp["id"]), c["em"].get(emp["id"]))
    # 100.39.1: نفس كشف الرواتب: الإضافي غير المعتمد ما بيندفع، والراتب حسب سجل الزيادات وقت هالأسبوع
    from . import otreq
    act = otreq.active_fn(repo)
    if act is not None:
        otreq.apply(rows, s, otreq.approved_map(repo, start.isoformat(), end.isoformat(), emp["id"]).get(emp["id"]), act)
    emp = dict(emp)
    try:
        field = "hourly_rate" if emp.get("salary_type") == "hourly" else "base_salary"
        emp[field] = repo.salary_at(emp, start, end)
    except Exception:
        pass
    weekly = {**emp, "base_salary": float(emp.get("base_salary") or 0) * 12 / 52, "allowances": float(emp.get("allowances") or 0) * 12 / 52}
    shift = next((fn(start + timedelta(days=i)) for i in range(7) if fn(start + timedelta(days=i))), dflt)
    return {"emp": emp, "start": start.isoformat(), "end": end.isoformat(), "rows": rows, "s": s, "pay": A.payroll(weekly, shift, s)}


# ------------------------------------------------------------------ البحث عن موظف
_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ـ": None})


def match_employees(emps, query):
    """بحث بالاسم (دون فرق بين أ/ا و ة/ه و ى/ي) أو الرقم أو الهاتف. صاحب الرقم المطابق تماماً أولاً."""
    q = str(query or "").strip().lower().translate(_FOLD)
    if not q:
        return list(emps)
    def text(e):
        return " ".join(str(e.get(k) or "") for k in ("name", "name_ar", "name_en", "code", "phone")).lower().translate(_FOLD)
    return sorted((e for e in emps if q in text(e)), key=lambda e: str(e.get("code")).lower() != q)
