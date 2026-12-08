"""تصدير جداول إلى Excel / CSV (openpyxl اختياري)."""
import csv


def to_csv(path, headers, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(headers); w.writerows(rows)


def from_xlsx(path):
    """يقرأ أول ورقة من ملف Excel ويعيد (headers, rows) — rows قائمة صفوف (تسلسل قيم) بترتيب الأعمدة،
    تُستعمل لاستيراد بيانات الموظفين. القيم الفارغة تُعاد كسلسلة نصية فارغة لتبسيط المعالجة لاحقاً."""
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    it = ws.iter_rows(values_only=True)
    headers = ["" if h is None else str(h).strip() for h in next(it, [])]
    rows = []
    for r in it:
        if r is None or all(v is None or str(v).strip() == "" for v in r):
            continue  # تجاهل الصفوف الفارغة تماماً
        rows.append(["" if v is None else v for v in r])
    return headers, rows


def to_xlsx(path, headers, rows, title="تقرير"):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook(); ws = wb.active; ws.title = title[:30]; ws.sheet_view.rightToLeft = True
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="2B3A8C"); c.alignment = Alignment(horizontal="center")
    for r in rows:
        ws.append(list(r))
    for i, h in enumerate(headers, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = max(12, min(40, len(str(h)) + 6))
    wb.save(path)
