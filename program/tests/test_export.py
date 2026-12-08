"""اختبار قراءة/كتابة Excel (export.to_xlsx / export.from_xlsx) — يدعم موضوع استيراد/تصدير كامل
الموظفين (طلب المستخدم: "تصدير إكسل يكون زر لكامل الموظفين أو استيراد إكسل")."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import export


def test_xlsx_roundtrip(tmp_path):
    headers = ["رقم الموظف", "الاسم", "الراتب الأساسي الشهري"]
    rows = [["7", "أحمد", 3500.5], ["9", "ليلى", 2800]]
    path = str(tmp_path / "emps.xlsx")
    export.to_xlsx(path, headers, rows, "الموظفون")
    h2, r2 = export.from_xlsx(path)
    assert h2 == headers
    assert r2[0][0] == "7" and r2[0][1] == "أحمد" and r2[0][2] == 3500.5
    assert r2[1][0] == "9" and r2[1][1] == "ليلى"


def test_xlsx_from_skips_blank_rows(tmp_path):
    headers = ["a", "b"]
    rows = [["1", "x"], ["", ""], ["2", "y"]]
    path = str(tmp_path / "t.xlsx")
    export.to_xlsx(path, headers, rows, "t")
    _, r2 = export.from_xlsx(path)
    assert len(r2) == 2       # الصف الفارغ أُهمل
    assert r2[0][0] == "1" and r2[1][0] == "2"


def test_xlsx_design_keeps_values_safe(tmp_path):
    from openpyxl import load_workbook
    path = str(tmp_path / "d.xlsx")
    export.to_xlsx(path, ["الرمز", "الاسم", "الصافي"], [["007", "=1+1", "2600.50"], ["", "الإجمالي", "2600.50"]], "كشف 12/2026", {"name": "شركة", "logo": ""})
    ws = load_workbook(path).active
    assert ws["A1"].value == "شركة" and ws["A3"].value == "الرمز" and ws.freeze_panes == "A4"
    assert ws["A4"].value == "007" and ws["B4"].data_type == "s" and ws["C4"].value == 2600.5
    headers, rows = export.from_xlsx(path)
    assert headers == ["الرمز", "الاسم", "الصافي"] and rows[0][0] == "007"
