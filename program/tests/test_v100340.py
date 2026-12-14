"""100.34.0 — صفحة معاينة الطباعة و«فتح كصورة»، كشف الرواتب بالمجموعات، كشف حساب الموظفين (مدين/دائن/Excel)،
الزيادات والترقيات، إقفال الشهر، وتكلفة الرواتب."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
pytest.importorskip("PySide6")


def _repo():
    from zkdesk import schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def _app():
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import theme
    a = QApplication.instance() or QApplication([]); theme.apply(a); return a


class _Lic:
    def limits(self):
        return (0, 0)


def test_ledger_loans_manual_and_balance():
    r = _repo(); e = r.add_employee(code="7", name_ar="محمد", salary_type="monthly", base_salary=2000)
    r.add_loan(e, 1000, 200, "2026-10")
    r.ledger_add(e, "2026-12-05", "عهدة لابتوب", "", 500, 0)
    r.ledger_add(e, "2026-12-10", "إرجاع العهدة", "", 0, 500)
    rows = r.ledger(e, "2026-12-31")
    assert rows[0]["debit"] == 1000 and rows[-1]["bal"] == -400          # 1000 سلفة − 3 أقساط (600) = عليه 400
    d, c = r.ledger_balances("2026-12-31")[e]
    assert (d, c) == (1500.0, 1100.0)
    with pytest.raises(ValueError):
        r.ledger_add(e, "2026-12-01", "x", "", 0, 0)


def test_ledger_import_excel_rows():
    from zkdesk.gui import paypages
    r = _repo(); e = r.add_employee(code="5", name_ar="سارة")
    heads = ["الرقم", "التاريخ", "البيان", "مدين", "دائن"]
    res = paypages.import_moves(r, heads, [["5", "2026-12-01", "دفعة", "", "300"], ["5.0", "2026-12-02", "خصم", "50", ""], ["99", "", "x", "1", ""], ["5", "", "y", "-3", ""]])
    assert res["added"] == 2 and len(res["failed"]) == 2
    assert r.ledger_balances("2026-12-31")[e] == (50.0, 300.0)


def test_salary_change_now_and_future():
    from datetime import date, timedelta
    r = _repo(); e = r.add_employee(code="1", name_ar="أحمد", salary_type="monthly", base_salary=2000)
    r.salary_change(e, date.today().isoformat(), 2100, reason="سنوية")
    assert r.employee(e)["base_salary"] == 2100
    fut = (date.today() + timedelta(days=10)).isoformat()
    r.salary_change(e, fut, 2200)
    assert r.employee(e)["base_salary"] == 2100 and r.apply_due_changes() == 0
    assert r.apply_due_changes(fut) == 1 and r.employee(e)["base_salary"] == 2200
    hist = r.salary_changes(e); assert [h["new_val"] for h in hist] == [2100, 2200] and all(h["applied"] for h in hist)


def test_payroll_close_steps_and_snapshot():
    r = _repo()
    assert r.payroll_state("2026-12")["status"] == "open"
    r.payroll_set_state("2026-12", "reviewed", "admin")
    r.payroll_set_state("2026-12", "closed", "admin", snap={"tot": {"net": 5}})
    st = r.payroll_state("2026-12")
    assert st["status"] == "closed" and st["snap"]["tot"]["net"] == 5 and len(st["log"]) == 2 and r.month_closed("2026-12")
    row = r.db.one("SELECT snap FROM payroll_close WHERE month=?", ("2026-12",))
    assert "net" not in row["snap"]                                        # اللقطة مشفّرة بالقاعدة


def test_pages_build_and_preview_dialog(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path)); _app()
    from zkdesk.gui import pages, paypages, exportbar
    pages.SYNC = True
    r = _repo(); sid = r.add_shift("صباحي", "08:00", "16:00", weekend="4,5")
    e = r.add_employee(code="1", name_ar="أحمد", shift_id=sid, salary_type="monthly", base_salary=2000)
    r.ledger_add(e, "2026-12-05", "عهدة", "", 100, 0)
    import time
    from PySide6.QtWidgets import QApplication
    lp = paypages.LedgerPage(r, _Lic())
    t0 = time.time()
    while not (lp.rows and lp.t.rowCount()) and time.time() - t0 < 10:   # التحميل بخيط خلفي لو SYNC مش مفعّل بالموديول الأصلي
        QApplication.processEvents(); time.sleep(.02)
    lp.t.setCurrentCell(0, 1); lp._show()
    assert lp.st.rowCount() == 1 and "عليه" in lp.st.item(0, 5).text(), (len(lp.rows), lp.t.rowCount(), lp.t.currentRow(), r.ledger(e))
    rp = paypages.RaisesPage(r, _Lic()); rp.scope.setCurrentIndex(0); rp.val.setValue(10); rp._preview()
    assert rp.pt.rowCount() == 1 and "2,200.00" in rp.pt.item(0, 5).text()
    cp = paypages.CloseMonthPage(r, _Lic()); assert cp.go.isEnabled()
    pp = pages.PayrollPage(r, _Lic()); assert isinstance(pp.t.horizontalHeader(), pages.GroupHeader) and pp.t.columnCount() == 17
    # المعاينة: إعدادات الطباعة وصفحات
    from PySide6.QtGui import QPdfWriter, QPainter
    pdf = str(tmp_path / "x.pdf"); w = QPdfWriter(pdf); p = QPainter(w); p.drawText(100, 100, "page1"); w.newPage(); p.drawText(100, 100, "page2"); p.end()
    d = exportbar.PreviewDialog(None, "تجربة", pdf)
    assert len(d.imgs) == 2 and d.page_lbl.text() == "1 / 2"
    d.go(1); assert d.page_lbl.text() == "2 / 2"
    d.g_pg.buttons()[1].setChecked(True); assert d._pages() == [1]
    pages.LAST_MSG.clear(); d.printer.clear(); d.printer.addItem("Office Printer"); d.print_now()
    assert ("print_now", "Office Printer", [1]) in pages.LAST_MSG
    v = exportbar.ImageViewer(None, "تجربة", d.imgs); v.set_zoom(.5); assert abs(v.zoom - 1.25) < 1e-6
