"""ملف تحويل الرواتب للبنك (100.10.1): من نتائج كشف الرواتب الشهري إلى ملف Excel أو CSV جاهز للرفع على نظام البنك.
الأعمدة القياسية التي تطلبها البنوك عادة (رقم، الاسم، الهوية، البنك، الحساب، IBAN، المبلغ، العملة، البيان)،
مع سطر إجمالي وبيانات الحساب المحوِّل. إن كان لبنكك قالب بترتيب مختلف، رتّب الأعمدة من «ترتيب الأعمدة»."""
import csv
from datetime import date

COLUMNS = [("seq", "م"), ("code", "الرقم الوظيفي"), ("name", "اسم الموظف"), ("national_id", "رقم الهوية"), ("bank", "البنك"),
           ("account", "رقم الحساب"), ("iban", "IBAN"), ("amount", "المبلغ"), ("currency", "العملة"), ("ref", "البيان")]
CURRENCIES = ("ILS", "USD", "JOD", "EUR")


def rows_from_payroll(results, month, currency="ILS", only_bank=True, ref_tpl="راتب شهر {month}"):
    """results: نتائج A.month_all (كل عنصر فيه emp و pay). يرجع (الصفوف، المستبعدون [(الاسم، السبب)])."""
    rows, skipped = [], []
    for x in results:
        e, net = x["emp"], round(float(x["pay"]["net"]), 2)
        method = (e.get("pay_method") or "bank")
        if only_bank and method != "bank":
            skipped.append((e["name"], "طريقة الصرف ليست تحويلاً بنكياً")); continue
        if net <= 0:
            skipped.append((e["name"], "الصافي صفر أو سالب")); continue
        acc, iban = str(e.get("bank_account") or "").strip(), str(e.get("bank_iban") or "").replace(" ", "").upper()
        if not acc and not iban:
            skipped.append((e["name"], "لا يوجد رقم حساب ولا IBAN")); continue
        rows.append({"seq": len(rows) + 1, "code": e["code"], "name": e["name"], "national_id": str(e.get("national_id") or ""),
                     "bank": e.get("bank_name") or "", "account": acc, "iban": iban, "amount": "%.2f" % net, "currency": currency,
                     "ref": ref_tpl.format(month=month, name=e["name"], code=e["code"])})
    return rows, skipped


def total(rows):
    return round(sum(float(r["amount"]) for r in rows), 2)


def write_csv(path, rows, columns=None):
    cols = columns or [k for k, _ in COLUMNS]; heads = dict(COLUMNS)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:              # BOM حتى يفتحه Excel بالعربي سليماً
        w = csv.writer(f)
        w.writerow([heads[c] for c in cols])
        for r in rows:
            w.writerow([r[c] for c in cols])
    return path


def write_xlsx(path, rows, month, company="", from_account="", value_date=None, columns=None):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    cols = columns or [k for k, _ in COLUMNS]; heads = dict(COLUMNS)
    wb = Workbook(); ws = wb.active; ws.title = "تحويل الرواتب"; ws.sheet_view.rightToLeft = True
    blue, thin = PatternFill("solid", fgColor="E8F0FE"), Side(style="thin", color="BFD3F6")
    info = [("الشركة", company), ("شهر الرواتب", month), ("الحساب المحوِّل", from_account), ("تاريخ القيمة", (value_date or date.today()).isoformat()),
            ("عدد الموظفين", len(rows)), ("الإجمالي", total(rows))]
    for i, (k, v) in enumerate(info, 1):
        ws.cell(i, 1, k).font = Font(bold=True, color="1E3A8A"); ws.cell(i, 2, v)
    start = len(info) + 2
    for j, c in enumerate(cols, 1):
        cell = ws.cell(start, j, heads[c]); cell.font = Font(bold=True, color="0B1B3F"); cell.fill = blue
        cell.alignment = Alignment(horizontal="center"); cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
    for i, r in enumerate(rows, start + 1):
        for j, c in enumerate(cols, 1):
            v = float(r[c]) if c == "amount" else r[c]
            cell = ws.cell(i, j, v); cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
            if c in ("account", "iban", "national_id", "code"):
                cell.number_format = "@"                                         # يمنع Excel من تحويل الأرقام الطويلة
            if c == "amount":
                cell.number_format = "#,##0.00"
    end = start + len(rows) + 1
    if "amount" in cols:
        k = cols.index("amount") + 1
        ws.cell(end, max(1, k - 1), "الإجمالي").font = Font(bold=True)
        t = ws.cell(end, k, total(rows)); t.font = Font(bold=True, color="047857"); t.number_format = "#,##0.00"
    for j, c in enumerate(cols, 1):
        ws.column_dimensions[ws.cell(start, j).column_letter].width = {"name": 28, "iban": 30, "ref": 26, "bank": 18, "account": 20}.get(c, 13)
    wb.save(path)
    return path
