"""منطق الميزات الإضافية (بلا واجهة): نهاية الخدمة، رقم واتساب، سجلات الإنذارات والعُهد والتقييم."""
from datetime import date, datetime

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
