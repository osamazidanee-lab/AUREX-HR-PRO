"""تصدير Excel و PDF (عربي RTL) لكشف الدوام والرواتب وقسيمة الراتب."""
import io, os, re
from . import db

_ARABIC = re.compile("[\u0600-\u06FF]")
_font_ok = {"name": None}


def ar(s):
    s = "" if s is None else str(s)
    if not _ARABIC.search(s):
        return s
    import arabic_reshaper
    from bidi import get_display
    return get_display(arabic_reshaper.reshape(s))


def _font():
    if _font_ok["name"]:
        return _font_ok["name"]
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    win = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for p in (os.path.join(win, "tahoma.ttf"), os.path.join(win, "arial.ttf"), os.path.join(win, "segoeui.ttf"),
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/Library/Fonts/Arial Unicode.ttf"):
        if os.path.exists(p):
            pdfmetrics.registerFont(TTFont("AR", p))
            _font_ok["name"] = "AR"
            return "AR"
    _font_ok["name"] = "Helvetica"   # بدون خط عربي سيظهر النص مربعات
    return "Helvetica"


def hm(dt):
    return dt.strftime("%H:%M") if dt else "-"


def f2(v):
    return "%.2f" % (v or 0)


def _co():
    return db.get("company", "")


DAY_HEAD = ["التاريخ", "اليوم", "الحالة", "الدخول", "الخروج", "ساعات العمل", "إضافي", "تأخير بالدقائق"]


def _day_cells(r):
    return [r["date"].isoformat(), r["day"], r["status"], hm(r["first"]), hm(r["last"]), f2(r["worked"]), f2(r["ot"]), r["late"] or ""]


PAY_HEAD = ["الكود", "الاسم", "نوع الراتب", "حضور", "ساعات", "إضافي", "الأساسي", "أجر الإضافي", "بدلات", "مكافأة",
            "غياب/تأخير", "سلف", "تأمين/ضريبة", "خصم يدوي", "الصافي"]


def _pay_vals(p):
    from .payroll import SALARY_TYPES
    return [p["emp"]["code"], p["emp"]["name"], SALARY_TYPES.get(p["stype"], ""), p["t"]["present"], p["t"]["normal"], p["t"]["ot"],
            p["base"], p["otpay"], p["allow"] + p["leave_pay"], p["bonus"], p["absence_ded"] + p["late_ded"], p["adv"],
            p["insurance"] + p["tax"], p["ded"], p["net"]]


def _pay_cells(p):
    v = _pay_vals(p)
    return v[:3] + [v[3]] + [f2(x) for x in v[4:]]


# ------------------------------------------------------------------ Excel
def _sheet(title):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = title[:30]
    ws.sheet_view.rightToLeft = True
    return wb, ws


def _style_header(ws, row, ncols):
    from openpyxl.styles import Alignment, Font, PatternFill
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2F5BEA")
        cell.alignment = Alignment(horizontal="center")


def _save(wb, widths):
    from openpyxl.utils import get_column_letter
    ws = wb.active
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def employee_xlsx(emp, month, rows, t):
    from openpyxl.styles import Font
    wb, ws = _sheet("كشف دوام")
    ws.append([_co() + " - كشف دوام"]); ws["A1"].font = Font(bold=True, size=14)
    ws.append(["الموظف: %s - كود %s" % (emp["name"], emp["code"]), "الشهر: " + month])
    ws.append([])
    ws.append(DAY_HEAD); _style_header(ws, 4, len(DAY_HEAD))
    for r in rows:
        ws.append([r["date"].isoformat(), r["day"], r["status"], hm(r["first"]), hm(r["last"]), r["worked"], r["ot"], r["late"] or 0])
    ws.append(["الإجمالي", "", "حضور %d / غياب %d" % (t["present"], t["absent"]), "", "", t["worked"], t["ot"], t["late_min"]])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    return _save(wb, [12, 12, 16, 10, 10, 13, 10, 11])


def payroll_xlsx(month, pays):
    from openpyxl.styles import Font
    wb, ws = _sheet("الرواتب")
    ws.append([_co() + " - كشف الرواتب - " + month]); ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    ws.append(PAY_HEAD); _style_header(ws, 3, len(PAY_HEAD))
    for p in pays:
        ws.append(_pay_vals(p))
    n = ws.max_row
    ws.append(["الإجمالي"] + [""] * (len(PAY_HEAD) - 2) + ["=SUM(O4:O%d)" % n])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    return _save(wb, [10, 24, 12, 8, 10, 10, 12, 12, 10, 10, 12, 10, 12, 10, 13])


# ------------------------------------------------------------------ PDF
def _pdf_parts():
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
    f = _font()
    return colors, ParagraphStyle("h", fontName=f, fontSize=11, alignment=TA_RIGHT, leading=16), Paragraph, Spacer, Table, TableStyle, f


def _table(header, rows, f, widths=None):
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle
    data = [[ar(c) for c in reversed(header)]] + [[ar(c) for c in reversed(r)] for r in rows]
    t = Table(data, repeatRows=1, colWidths=widths[::-1] if widths else None)
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), f, 8.5), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2F5BEA")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                           ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5FF")])]))
    return t


def _build(story, landscape_mode=False):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import SimpleDocTemplate
    b = io.BytesIO()
    SimpleDocTemplate(b, pagesize=landscape(A4) if landscape_mode else A4, leftMargin=24, rightMargin=24,
                      topMargin=24, bottomMargin=24).build(story)
    return b.getvalue()


def employee_pdf(emp, month, rows, t):
    colors, st, P, Sp, Tb, TS, f = _pdf_parts()
    story = [P(ar(_co() + " - كشف دوام"), st), P(ar("الموظف: %s - كود %s   الشهر: %s" % (emp["name"], emp["code"], month)), st), Sp(1, 8),
             _table(DAY_HEAD, [_day_cells(r) for r in rows], f), Sp(1, 8),
             P(ar("الإجمالي: حضور %d يوم | غياب %d | ساعات العمل %s | إضافي %s | تأخير %d دقيقة"
                  % (t["present"], t["absent"], f2(t["worked"]), f2(t["ot"]), t["late_min"])), st)]
    return _build(story)


def payroll_pdf(month, pays):
    colors, st, P, Sp, Tb, TS, f = _pdf_parts()
    cells = [_pay_cells(p) for p in pays]
    total = sum(p["net"] for p in pays)
    story = [P(ar(_co() + " - كشف الرواتب - " + month), st), Sp(1, 8), _table(PAY_HEAD, cells, f), Sp(1, 8),
             P(ar("إجمالي الرواتب: %s %s" % (f2(total), db.get("currency", ""))), st)]
    return _build(story, True)


def payslip_pdf(p, month):
    colors, st, P, Sp, Tb, TS, f = _pdf_parts()
    cur, e, t = db.get("currency", ""), p["emp"], p["t"]
    m = lambda v: "%s %s" % (f2(v), cur)
    lines = [("الموظف", "%s - كود %s" % (e["name"], e["code"])), ("القسم", e.get("dept") or "-"), ("الشهر", month),
             ("أيام الحضور", t["present"]), ("إجازات / غياب", "%s / %s" % (t["leave_paid"] + t["leave_unpaid"], t["absent"])),
             ("ساعات العمل الأساسية", f2(t["normal"])), ("ساعات الإضافي", f2(t["ot"])),
             ("الراتب الأساسي", m(p["base"])), ("أجر الإضافي × %s" % p["ot_mult"], m(p["otpay"])),
             ("البدلات", m(p["allow"])), ("أجر إجازات مدفوعة", m(p["leave_pay"])), ("مكافأة", m(p["bonus"])),
             ("إجمالي الاستحقاق", m(p["gross"])), ("خصم غياب", m(p["absence_ded"])), ("خصم تأخير", m(p["late_ded"])),
             ("قسط سلفة", m(p["adv"])), ("تأمين", m(p["insurance"])), ("ضريبة", m(p["tax"])), ("خصم آخر", m(p["ded"])),
             ("صافي الراتب", m(p["net"]))]
    data = [[ar(str(v)), ar(k)] for k, v in lines]
    tb = Tb(data, colWidths=[200, 160])
    tb.setStyle(TS([("FONT", (0, 0), (-1, -1), f, 10), ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                    ("BACKGROUND", (1, 0), (1, -1), colors.HexColor("#F2F5FF")), ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#DDE6FF")),
                    ("BACKGROUND", (0, 12), (-1, 12), colors.HexColor("#E8F6EE"))]))
    return _build([P(ar(_co() + " - قسيمة راتب"), st), Sp(1, 10), tb])
