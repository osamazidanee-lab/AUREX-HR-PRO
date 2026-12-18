"""ملخصات جاهزة: بطاقة الموظف الشهرية + جداول تقارير تيليجرام اليومية والأسبوعية (منطق بحت بلا واجهة)."""
from datetime import date, datetime, timedelta
from . import attendance as A


def _inst_state(loan, month):
    """(قسط الشهر، المسدّد حتى نهاية الشهر، المتبقي) لسلفة."""
    if month < loan["start_month"]:
        return 0.0, 0.0, loan["amount"]
    from .repo import Repo                     # 100.37.1: نفس حساب الرواتب — الموقوفة بيضل متبقيها ظاهر، وأشهر الإيقاف مش مسدّدة
    paid = Repo.loan_paid(loan, month)
    return loan_due(loan, month), paid, round(max(0.0, loan["amount"] - paid), 2)


def loan_due(loan, month):
    from .repo import Repo
    return Repo.loan_due(loan, month)


def employee_card(repo, emp_id, month, today=None):
    """كل ما يخص موظفاً في شهر: أيام الدوام، الراتب الأساسي، ساعات الإضافي، السلف."""
    res = A.month_all(repo, month, emp_id, today)
    if not res:
        return None
    r = res[0]; s, p, x, e = r["s"], r["pay"], r["x"], r["emp"]
    loans = [l for l in repo.loans(emp_id) if l["emp_id"] == emp_id]   # 100.39.1: سلفه هو بس
    new = [l for l in loans if l["start_month"] == month]
    st = [_inst_state(l, month) for l in loans]
    contract = e["base_salary"] if e.get("salary_type") == "monthly" else e["hourly_rate"]
    return {"name": e["name"], "code": e["code"], "month": month, "type": e.get("salary_type", "hourly"),
            "days_worked": s["present"], "work_days": s["work_days"], "absent": s["absent"], "late_days": s["late_days"], "leave_days": s["leave_days"],
            "hours": s["hours"], "contract": contract, "base_due": round(p["gross"] - p["deduct"] - p.get("late_ded", 0), 2), "allow": p["allow"],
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


def _overdue(repo, day, now=None):
    """100.51.1: دالة (موظف، صف اليوم) ← True إن كان «لم يبصم بعد» وقد فات بداية ورديته + السماح — يُعدّ غائباً بتقارير اليوم.
    كانت تقارير تيليجرام لليوم الحالي لا تعدّ أي غائب أبداً (كل من لم يبصم = «لم يبصم بعد»)."""
    now = now or datetime.now()
    if day != now.date():
        return lambda emp, row: False
    shifts = {x["id"]: x for x in repo.shifts()}; dflt = next((x for x in shifts.values() if x.get("active", 1)), None)
    pats = {x["id"]: x for x in repo.patterns()}
    mins = now.hour * 60 + now.minute

    def f(emp, row):
        if row.get("kind") != "pending":
            return False
        try:
            sh = A.resolver(emp, shifts, pats, dflt)(day)
        except Exception:
            sh = None
        if not sh:
            return False
        sh = {**A.DEFAULT_SHIFT, **{k: v for k, v in sh.items() if v is not None}}
        return mins >= A._m(sh["start_t"]) + int(sh.get("grace_min") or 0)   # الوردية الليلية: بدايتها مساءً، فما بتنعدّ قبلها
    return f


def daily_report(repo, day=None, company="", now=None):
    """جدول اليوم: الموظف | دخول | خروج | الحالة (HTML جاهز لتيليجرام)."""
    day = day or date.today()
    acc = _days_rows(repo, day, day, day); due = _overdue(repo, day, now)
    rows, cnt = [], {"present": 0, "late": 0, "absent": 0, "other": 0}
    for emp, drs in sorted(acc.values(), key=lambda x: x[0]["code"]):
        r = drs[0]
        if due(emp, r):
            r = dict(r, kind="absent", status="غياب (لم يبصم)")
        elif r["kind"] == "incomplete" and r["first"] and day == (now or datetime.now()).date():
            r = dict(r, kind="late" if r.get("late") else "present", status="داخل الآن")   # بصمة دخول اليوم = حاضر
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


def now_report(repo, day=None, company="", absent_only=False, now=None):
    """الآن: عدد الموجودين (بصموا دخولاً) والغائبين مع الأسماء."""
    day = day or date.today()
    acc = _days_rows(repo, day, day, day); due = _overdue(repo, day, now)
    inside, left, absent, late = [], [], [], []
    for emp, drs in sorted(acc.values(), key=lambda x: x[0]["code"]):
        r = drs[0]
        if r["kind"] == "absent" or due(emp, r):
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


def monthly_payroll_report(repo, month=None, company="", lv=None):
    """تقرير الرواتب الشهري: الموظف | إجمالي | خصم | سلفة | صافي.
    100.41.0: lv = درجات الحقول (fieldperms) — العمود المخفي بينشال كله، والمقنّع بيطلع ••••."""
    from . import fieldperms as FP
    month = month or date.today().strftime("%Y-%m")
    cols = [("الموظف", None, 14), ("أساسي", "base_salary", 8), ("خصم", "deductions", 7), ("قسط", "loans", 7), ("الصافي", "net_pay", 9)]
    keep = [c for c in cols if not c[1] or FP.visible(lv, c[1])]
    rows, net = [], 0.0
    for r in sorted(A.month_all(repo, month), key=lambda x: x["emp"]["code"]):
        p = r["pay"]; ded = round(p["deduct"] + p.get("late_ded", 0) + p["other_deduct"] + p["ins"] + p["tax"], 2)   # 100.51.1: + خصم التأخير
        vals = {None: r["emp"]["name"], "base_salary": p["gross"], "deductions": ded, "loans": p["loan"] or "-", "net_pay": p["net"]}
        rows.append(tuple(FP.show(lv, c[1], vals[c[1]], "-") if c[1] else vals[None] for c in keep))
        net += p["net"]
    head = "💰 <b>كشف الرواتب الشهري</b>%s\n📅 %s\n" % (" — " + _esc(company) if company else "", month)
    body = _table([c[0] for c in keep], rows, [c[2] for c in keep]) if rows else "لا توجد بيانات"
    tail = ("\n📌 إجمالي الصافي: <b>%s</b>" % (("%.2f" % net) if FP.can_view(lv, "net_pay") else FP.MASKED)) if FP.visible(lv, "net_pay") else ""
    return head + "<pre>" + _esc(body) + "</pre>" + tail


def employee_card_text(repo, code, month=None, company="", lv=None):
    """بطاقة موظف واحد لتيليجرام (حضور، إضافي، سلف، صافي). code = رقم الموظف.
    100.41.0: lv = درجات الحقول — السطر المخفي ما بينكتب، والمقنّع بيطلع ••••."""
    from . import fieldperms as FP
    month = month or date.today().strftime("%Y-%m")
    emp = next((e for e in repo.employees() if str(e["code"]).strip() == str(code).strip()), None)
    if not emp:
        return "❓ لا يوجد موظف بالرقم %s" % _esc(str(code)[:20])
    c = employee_card(repo, emp["id"], month)
    sh = lambda f, v: FP.show(lv, f, v, "-")
    out = ("👤 <b>%s</b> (رقم %s)%s\n📅 %s\n\n"
           "✅ أيام الدوام: %s من %s\n❌ غياب: %s   ⏰ أيام تأخر: %s   🏖 إجازة: %s\n⏱ ساعات: %s   ➕ إضافي: %s س%s\n") % (
        _esc(c["name"]), _esc(str(c["code"])), " — " + _esc(company) if company else "", month, c["days_worked"], c["work_days"], c["absent"], c["late_days"], c["leave_days"],
        c["hours"], c["ot_hours"], (" (%s)" % sh("ot_pay", c["ot_pay"])) if FP.visible(lv, "ot_pay") else "")
    if FP.visible(lv, "loans"):
        out += "\n💳 سلف جديدة: %s (بقيمة %s)\n📉 قسط الشهر: %s   المتبقي: %s\n" % (
            c["loans_new_count"], sh("loans", c["loans_new_amount"]), sh("loans", c["loan_installment"]), sh("loans", c["loan_remaining"]))
    extra = [x for x in (("🎁 مكافآت: %s" % sh("bonuses", c["bonus"])) if FP.visible(lv, "bonuses") else "",
                         ("➖ خصومات: %s" % sh("deductions", c["deduct_other"])) if FP.visible(lv, "deductions") else "") if x]
    if extra:
        out += "   ".join(extra) + "\n"
    if FP.visible(lv, "net_pay"):
        out += "\n💰 <b>الصافي: %s</b>" % sh("net_pay", c["net"])
    return out
