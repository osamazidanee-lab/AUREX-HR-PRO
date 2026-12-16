"""تصدير جداول إلى Excel / CSV (openpyxl اختياري)."""
import csv
import re
from datetime import date


def to_csv(path, headers, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(headers); w.writerows(rows)


def from_xlsx(path):
    """يقرأ أول ورقة من ملف Excel ويعيد (headers, rows) — rows قائمة صفوف (تسلسل قيم) بترتيب الأعمدة،
    تُستعمل لاستيراد بيانات الموظفين. القيم الفارغة تُعاد كسلسلة نصية فارغة لتبسيط المعالجة لاحقاً."""
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    all_rows = list(ws.iter_rows(values_only=True))
    # ملفاتنا تبدأ بسطرَي عنوان (خلية واحدة لكل سطر): رأس الجدول أول سطر فيه عمودان فأكثر
    start = next((i for i, r in enumerate(all_rows[:8]) if sum(1 for v in r if v is not None and str(v).strip()) >= 2), 0)
    headers = ["" if h is None else str(h).strip() for h in (all_rows[start] if all_rows else [])]
    rows = []
    for r in all_rows[start + 1:]:
        if r is None or all(v is None or str(v).strip() == "" for v in r):
            continue  # تجاهل الصفوف الفارغة تماماً
        rows.append(["" if v is None else v for v in r])
    return headers, rows


_MONEY = re.compile(r"-?\d{1,12}\.\d{1,2}$")


def to_xlsx(path, headers, rows, title="تقرير", company=None, widths=None):
    """جدول منسّق بألوان خفيفة: اسم الشركة وشعارها، عنوان، رأس مثبّت، فلترة، وإعداد طباعة بعرض صفحة.
    company: {name, address, phone, logo}."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    c = company or {}
    wb = Workbook(); ws = wb.active; ws.title = re.sub(r"[\\/*?:\[\]]", "-", title)[:30] or "تقرير"; ws.sheet_view.rightToLeft = True
    ws.sheet_view.showGridLines = False
    n = max(1, len(headers)); last = get_column_letter(n)
    fill = lambda color: PatternFill("solid", fgColor=color)
    side = Side(style="thin", color="DCE7F7"); box = Border(left=side, right=side, top=side, bottom=side)
    mid = Alignment(horizontal="center", vertical="center", wrap_text=True)
    # علامة اتجاه حول التواريخ كي لا تنقلب داخل العنوان العربي
    sub = re.sub(r"\d+(?:[-/]\d+)+", "\u200e\\g<0>\u200e", "  —  ".join(x for x in (title, date.today().isoformat()) if x))
    for row, text, size, color, bg, height in ((1, c.get("name") or "AUREX HR PRO", 18, "1E40AF", "FFFFFF", 46), (2, sub, 12, "1E40AF", "F0F6FF", 24)):
        ws.cell(row, 1, text); ws.merge_cells("A%d:%s%d" % (row, last, row)); ws.row_dimensions[row].height = height
        cell = ws.cell(row, 1); cell.font = Font(bold=True, size=size, color=color); cell.alignment = mid; cell.data_type = "s"
        for i in range(1, n + 1):
            ws.cell(row, i).fill = fill(bg)
    head = 3
    for i, h in enumerate(headers, 1):
        cell = ws.cell(head, i, h); cell.font = Font(bold=True, color="1E40AF"); cell.fill = fill("E6F0FF"); cell.alignment = mid; cell.border = box
    ws.row_dimensions[head].height = 22
    rows = [list(r) for r in rows]
    for k, r in enumerate(rows):
        total = k == len(rows) - 1 and "الإجمالي" in [str(v) for v in r[:3]]
        for i, v in enumerate(r, 1):
            money = isinstance(v, str) and _MONEY.match(v) and not v.lstrip("-").startswith("00")
            cell = ws.cell(head + 1 + k, i, float(v) if money else v)
            if isinstance(v, str) and not money:
                cell.data_type = "s"                      # نص دائماً: لا يُنفَّذ كمعادلة
            if money or isinstance(v, float):
                cell.number_format = "#,##0.00"
            cell.border = box; cell.alignment = mid; cell.fill = fill("EEF5FF" if total else ("FAFCFF" if k % 2 else "FFFFFF"))
            if total:
                cell.font = Font(bold=True, color="1E40AF")
    for i, h in enumerate(headers, 1):
        longest = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:500] if i - 1 < len(r)])
        wd = max(12, min(40, longest + 5))
        if widths and len(widths) == len(headers) and widths[i - 1]:      # 100.41.0: عرض العمود من إعدادات «التقارير»
            wd = max(8, min(60, wd * float(widths[i - 1]) * len(headers) / 100.0))
        ws.column_dimensions[get_column_letter(i)].width = wd
    ws.freeze_panes = "A%d" % (head + 1)
    if rows and headers:
        ws.auto_filter.ref = "A%d:%s%d" % (head, last, head + len(rows))
    ws.print_title_rows = "%d:%d" % (head, head); ws.print_options.horizontalCentered = True
    ws.page_setup.orientation = "landscape" if n > 7 else "portrait"; ws.page_setup.paperSize = 9
    ws.sheet_properties.pageSetUpPr.fitToPage = True; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
    if c.get("logo"):
        try:                                              # الصور تحتاج Pillow؛ بدونها يُحفظ الملف بلا شعار
            from openpyxl.drawing.image import Image
            img = Image(c["logo"]); k = 56.0 / max(1, img.height); img.height, img.width = 56, int(img.width * k)
            ws.add_image(img, "A1")
        except Exception:
            pass
    wb.save(path)
