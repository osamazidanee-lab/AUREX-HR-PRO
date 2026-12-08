"""منطق الميزات الإضافية (بلا واجهة): نهاية الخدمة، رقم واتساب، سجلات الإنذارات والعُهد والتقييم."""
import base64, html
from datetime import date, datetime, timedelta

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
def alerts(repo, today=None, days=60):
    """(وثائق منتهية، وثائق تنتهي خلال المدة، طلبات إجازة معلّقة) — استعلام خفيف بلا فك تشفير."""
    today = today or date.today(); limit = (today + timedelta(days=days)).isoformat(); now = today.isoformat()
    gone = soon = 0
    for r in repo.db.q("SELECT iqama_exp, passport_exp, contract_end FROM employees WHERE active=1"):
        for v in r.values():
            if v and len(v) == 10:
                if v < now:
                    gone += 1
                elif v <= limit:
                    soon += 1
    pending = repo.db.one("SELECT COUNT(*) AS n FROM leaves WHERE status=?", ("pending",))["n"]
    return gone, soon, pending
