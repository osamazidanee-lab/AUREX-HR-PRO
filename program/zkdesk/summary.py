"""ملخصات جاهزة: بطاقة الموظف الشهرية + جداول تقارير تيليجرام اليومية والأسبوعية (منطق بحت بلا واجهة)."""
from datetime import date, datetime, timedelta
from . import attendance as A


def _inst_state(loan, month):
    """(قسط الشهر، المسدّد حتى نهاية الشهر، المتبقي) لسلفة."""
    due = loan_due(loan, month)
    if loan["stopped"] or month < loan["start_month"]:
        return 0.0, 0.0, (0.0 if loan["stopped"] else loan["amount"])
    ym = lambda m: int(m[:4]) * 12 + int(m[5:7]) - 1
    paid = min(loan["amount"], loan["installment"] * (ym(month) - ym(loan["start_month"]) + 1))
    return due, round(paid, 2), round(max(0.0, loan["amount"] - paid), 2)


def loan_due(loan, month):
    from .repo import Repo
    return Repo.loan_due(loan, month)


def employee_card(repo, emp_id, month, today=None):
    """كل ما يخص موظفاً في شهر: أيام الدوام، الراتب الأساسي، ساعات الإضافي، السلف."""
    res = A.month_all(repo, month, emp_id, today)
    if not res:
        return None
    r = res[0]; s, p, x, e = r["s"], r["pay"], r["x"], r["emp"]
    loans = [l for l in repo.loans() if l["emp_id"] == emp_id]
    new = [l for l in loans if l["start_month"] == month]
    st = [_inst_state(l, month) for l in loans]
    contract = e["base_salary"] if e.get("salary_type") == "monthly" else e["hourly_rate"]
    return {"name": e["name"], "code": e["code"], "month": month, "type": e.get("salary_type", "hourly"),
            "days_worked": s["present"], "work_days": s["work_days"], "absent": s["absent"], "late_days": s["late_days"], "leave_days": s["leave_days"],
            "hours": s["hours"], "contract": contract, "base_due": round(p["gross"] - p["deduct"], 2), "allow": p["allow"],
            "ot_hours": round(s["ot"] + x["ot_hours"], 2), "ot_hours_auto": s["ot"], "ot_hours_manual": x["ot_hours"], "ot_pay": round(p["ot_pay"] + p["ot_manual"], 2),
            "loans_new_count": len(new), "loans_new_amount": round(sum(l["amount"] for l in new), 2),
            "loan_installment": round(sum(a for a, _, _ in st), 2), "loan_remaining": round(sum(c for _, _, c in st), 2),
            "bonus": p["bonus"], "deduct_other": p["other_deduct"], "net": p["net"]}


# ------------------------------------------------------------------ تقارير تيليجرام (جداول نصية بخط ثابت)
def _cut(s, n):
    s = str(s)
    return s if len(s) <= n else s[:n - 1] + "…"


def _table(headers, rows, widths):
    line = lambda cells: " ".join(_cut(c, w).ljust(w) for c, w in zip(cells, widths))
    return "\n".join([line(headers), " ".join("-" * w for w in widths)] + [line(r) for r in rows])


def _esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _days_rows(repo, d_from, d_to, today):
    """{emp_id: [day_row...]} للفترة (قد تمتد شهرين)."""
    months = sorted({d_from.strftime("%Y-%m"), d_to.strftime("%Y-%m")})
    acc, ctx = {}, {}
    for m in months:
        ma, mb = A.month_range(m)
        # 100.30.1 (5000 موظف): شهر غير منتهٍ ← أيام الفترة فقط (أيام الحضور نفسها حرفياً) بدل حساب الشهر كاملاً لكل الموظفين.
        # الشهر المنتهي يبقى كاملاً لأن الموظف المعطَّل يُدرج فيه حسب بصماته بالشهر كله.
        if mb >= (today or date.today()):
            res = A.month_all(repo, m, None, today, d_from=max(ma, d_from), d_to=min(mb, d_to), ctx=ctx)
        else:
            res = A.month_all(repo, m, None, today, ctx=ctx)
        for r in res:
            for row in r["rows"]:
                d = date.fromisoformat(row["date"])
                if d_from <= d <= d_to:
                    acc.setdefault(r["emp"]["id"], (r["emp"], []))[1].append(row)
    return acc


def daily_report(repo, day=None, company=""):
    """جدول اليوم: الموظف | دخول | خروج | الحالة (HTML جاهز لتيليجرام)."""
    day = day or date.today()
    acc = _days_rows(repo, day, day, day)
    rows, cnt = [], {"present": 0, "late": 0, "absent": 0, "other": 0}
    for emp, drs in sorted(acc.values(), key=lambda x: x[0]["code"]):
        r = drs[0]
        if r["kind"] in ("off", "offwork") and not r["first"]:
            continue
        rows.append((emp["name"], r["first"] or "-", r["last"] if r["last"] != r["first"] else "-", r["status"]))
        cnt["present" if r["kind"] == "present" else "late" if r["kind"] == "late" else "absent" if r["kind"] == "absent" else "other"] += 1
    head = "📊 <b>تقرير الحضور اليومي</b>%s\n📅 %s\n" % (" — " + _esc(company) if company else "", day.isoformat())
    summ = "\n✅ حضور: %d   ⏰ متأخر: %d   ❌ غياب: %d   ➖ أخرى: %d" % (cnt["present"], cnt["late"], cnt["absent"], cnt["other"])
    body = _table(["الموظف", "دخول", "خروج", "الحالة"], rows, [14, 5, 5, 12]) if rows else "لا توجد حركة اليوم"
    return head + "<pre>" + _esc(body) + "</pre>" + summ


def weekly_report(repo, end=None, company=""):
    """آخر 7 أيام: الموظف | أيام | غياب | تأخير(د) | إضافي(س) | سلف الشهر."""
    end = end or date.today(); start = end - timedelta(days=6)
    acc = _days_rows(repo, start, end, end)
    month = end.strftime("%Y-%m"); loans = repo.loans(); rows = []
    tot = [0, 0, 0, 0.0]
    for emp, drs in sorted(acc.values(), key=lambda x: x[0]["code"]):
        worked = sum(1 for r in drs if r["kind"] in ("present", "late", "offwork")); ab = sum(1 for r in drs if r["kind"] == "absent")
        late = sum(r["late"] for r in drs); ot = round(sum(r["ot"] for r in drs), 2)
        inst = sum(loan_due(l, month) for l in loans if l["emp_id"] == emp["id"])
        rows.append((emp["name"], worked, ab, late, ot, round(inst, 2) if inst else "-"))
        tot[0] += worked; tot[1] += ab; tot[2] += late; tot[3] += ot
    head = "📈 <b>التقرير الأسبوعي</b>%s\n📅 %s → %s\n" % (" — " + _esc(company) if company else "", start.isoformat(), end.isoformat())
    body = _table(["الموظف", "أيام", "غياب", "تأخر د", "إضافي س", "قسط"], rows, [14, 4, 4, 6, 8, 7]) if rows else "لا توجد بيانات"
    return head + "<pre>" + _esc(body) + "</pre>\n" + "Σ أيام دوام: %d   غياب: %d   تأخير: %d د   إضافي: %.2f س" % tuple(tot)


def now_report(repo, day=None, company="", absent_only=False):
    """الآن: عدد الموجودين (بصموا دخولاً) والغائبين مع الأسماء."""
    day = day or date.today()
    acc = _days_rows(repo, day, day, day)
    inside, left, absent, late = [], [], [], []
    for emp, drs in sorted(acc.values(), key=lambda x: x[0]["code"]):
        r = drs[0]
        if r["kind"] == "absent":
            absent.append(emp["name"])
        elif r["first"]:
            (inside if r["last"] == r["first"] else left).append(emp["name"])
            if r["kind"] == "late":
                late.append(emp["name"])
    co = " — " + _esc(company) if company else ""
    now = datetime.now().strftime("%H:%M") if day == date.today() else ""
    if absent_only:
        return "❌ <b>الغائبون اليوم</b>%s\n📅 %s\n\nالعدد: %d\n%s" % (co, day.isoformat(), len(absent), "\n".join("• " + _esc(n) for n in absent) or "لا يوجد غياب 🎉")
    head = "🟢 <b>الوضع الآن</b>%s\n📅 %s %s\n" % (co, day.isoformat(), now)
    body = "\n✅ موجودون (داخل الآن): <b>%d</b>\n🚪 انصرفوا: <b>%d</b>\n⏰ متأخرون: <b>%d</b>\n❌ غائبون: <b>%d</b>" % (len(inside), len(left), len(late), len(absent))
    if absent:
        body += "\n\nالغائبون:\n" + "\n".join("• " + _esc(n) for n in absent)
    if late:
        body += "\n\nالمتأخرون:\n" + "\n".join("• " + _esc(n) for n in late)
    return head + body


def _prev_month(day):
    return (day.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")


def monthly_employees_report(repo, month=None, company=""):
    """تقرير الموظفين الشهري: الموظف | أيام | غياب | تأخر د | إضافي س."""
    month = month or date.today().strftime("%Y-%m")
    rows, tot = [], [0, 0, 0, 0.0]
    for r in sorted(A.month_all(repo, month), key=lambda x: x["emp"]["code"]):
        s = r["s"]; late = sum(x["late"] for x in r["rows"])
        w = sum(1 for x in r["rows"] if x["kind"] in ("present", "late", "offwork"))
        rows.append((r["emp"]["name"], w, s["absent"], late, s["ot"]))
        tot[0] += w; tot[1] += s["absent"]; tot[2] += late; tot[3] += s["ot"]
    head = "👥 <b>التقرير الشهري للموظفين</b>%s\n📅 %s\n" % (" — " + _esc(company) if company else "", month)
    body = _table(["الموظف", "أيام", "غياب", "تأخر د", "إضافي س"], rows, [14, 4, 4, 6, 8]) if rows else "لا توجد بيانات"
    return head + "<pre>" + _esc(body) + "</pre>\n📌 الإجمالي: أيام %d — غياب %d — تأخير %d د — إضافي %.2f س" % (tot[0], tot[1], tot[2], tot[3])


def monthly_payroll_report(repo, month=None, company=""):
    """تقرير الرواتب الشهري: الموظف | إجمالي | خصم | سلفة | صافي."""
    month = month or date.today().strftime("%Y-%m")
    rows, net, gross = [], 0.0, 0.0
    for r in sorted(A.month_all(repo, month), key=lambda x: x["emp"]["code"]):
        p = r["pay"]; ded = round(p["deduct"] + p["other_deduct"] + p["ins"] + p["tax"], 2)
        rows.append((r["emp"]["name"], p["gross"], ded, p["loan"] or "-", p["net"]))
        net += p["net"]; gross += p["gross"]
    head = "💰 <b>كشف الرواتب الشهري</b>%s\n📅 %s\n" % (" — " + _esc(company) if company else "", month)
    body = _table(["الموظف", "أساسي", "خصم", "قسط", "الصافي"], rows, [14, 8, 7, 7, 9]) if rows else "لا توجد بيانات"
    return head + "<pre>" + _esc(body) + "</pre>\n📌 إجمالي الصافي: <b>%.2f</b>" % net


def employee_card_text(repo, code, month=None, company=""):
    """بطاقة موظف واحد لتيليجرام (حضور، إضافي، سلف، صافي). code = رقم الموظف."""
    month = month or date.today().strftime("%Y-%m")
    emp = next((e for e in repo.employees() if str(e["code"]).strip() == str(code).strip()), None)
    if not emp:
        return "❓ لا يوجد موظف بالرقم %s" % _esc(str(code)[:20])
    c = employee_card(repo, emp["id"], month)
    return ("👤 <b>%s</b> (رقم %s)%s\n📅 %s\n\n"
            "✅ أيام الدوام: %s من %s\n❌ غياب: %s   ⏰ أيام تأخر: %s   🏖 إجازة: %s\n⏱ ساعات: %s   ➕ إضافي: %s س (%s)\n"
            "\n💳 سلف جديدة: %s (بقيمة %s)\n📉 قسط الشهر: %s   المتبقي: %s\n🎁 مكافآت: %s   ➖ خصومات: %s\n\n💰 <b>الصافي: %s</b>") % (
        _esc(c["name"]), _esc(str(c["code"])), " — " + _esc(company) if company else "", month, c["days_worked"], c["work_days"], c["absent"], c["late_days"], c["leave_days"],
        c["hours"], c["ot_hours"], c["ot_pay"], c["loans_new_count"], c["loans_new_amount"], c["loan_installment"], c["loan_remaining"], c["bonus"], c["deduct_other"], c["net"])
