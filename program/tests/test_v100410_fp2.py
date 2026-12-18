"""100.41.0 — صلاحيات الحقول بباقي الأماكن اللي كانت ماشية على صلاحيات الأقسام بس:
الزيادات، المخالصة، الخطابات، السلف، المكافآت والخصومات، التحليلات (التنبؤية، تكلفة الرواتب، إقفال الشهر)، «اسأل AUREX»،
نص الطلبات المعلقة بتيليجرام، معاينة القسيمة بالإعدادات، وأدوات الرئيسية. مستخدم الراتب/الصافي/السلف/البنك عنده مخفي
والهاتف/الهوية مقنّع ← ولا رقم بيتسرّب؛ والمدير بيشوف كل شي. وكمان نافذة المستخدم: عرضها ≤ 1366 وتباين بطاقات الأدوار بالليلي."""
import json, os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date, timedelta

import pytest

from zkdesk import fieldperms as FP, hrx, perms, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))
PW = "Str0ng-Passw0rd!x"
PHONE, NID, IBAN = "0599123456", "401234567", "PS92PALS000000000400123456702"
SAL = "3,777"                      # الراتب الأساسي كما بيتنسّق بالصفحات
LOAN = "600.00"


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    r.add_department("المحاسبة"); r.add_shift("صباحية")
    hire = (date.today() - timedelta(days=3 * 365)).isoformat()
    r.add_employee(code="1", name_ar="أحمد", salary_type="monthly", base_salary=3777, allowances=222, hourly_rate=14, dept_id=1, hire_date=hire,
                   phone=PHONE, national_id=NID, bank_iban=IBAN, ot_rate=31)
    r.add_employee(code="2", name_ar="سارة", salary_type="monthly", base_salary=2500, dept_id=1, phone="0597000000", hire_date=hire)
    d = date.today(); ps = []
    for dd in range(1, 6):
        day = (d - timedelta(days=dd)).isoformat()
        ps += [("1", day + " 08:20:00", 0, 0), ("1", day + " 19:00:00", 0, 0)]
    r.add_punches(0, ps, "manual")
    r.add_loan(1, 600, 100, d.strftime("%Y-%m"), "")
    return r


def restricted():
    """المستخدم المقيّد: الراتب/البدلات/الصافي/السلف/البنك/أجر الإضافي مخفي، المكافآت والهاتف والهوية مقنّعة."""
    return dict(FP.defaults({"*"}), base_salary=FP.HIDDEN, allowances=FP.HIDDEN, net_pay=FP.HIDDEN, loans=FP.HIDDEN, bank=FP.HIDDEN,
                ot_pay=FP.HIDDEN, bonuses=FP.MASK, phone=FP.MASK, national_id=FP.MASK)


@pytest.fixture
def qt(monkeypatch):
    from PySide6.QtWidgets import QApplication
    qa = QApplication.instance() or QApplication([])
    from zkdesk.gui import pages
    monkeypatch.setattr(pages, "SYNC", True)
    from zkdesk.gui import extra_pages, hr_pages, more, paypages, settingsplus, smart_pages
    msgs = []
    for mod in (pages, extra_pages, hr_pages, more, paypages, settingsplus, smart_pages):     # «say» مستورد باسمه بكل وحدة
        if hasattr(mod, "say"):
            monkeypatch.setattr(mod, "say", lambda *a, **k: msgs.append(str(a[1]) if len(a) > 1 else ""))
    qa.msgs = msgs
    return qa


def cells(t):
    return " ".join(t.item(i, j).text() for i in range(t.rowCount()) for j in range(t.columnCount()) if t.item(i, j) and not t.isColumnHidden(j))


def export_blob(monkeypatch, tmp_path, fn, name="x.xlsx"):
    from zkdesk import export
    from zkdesk.gui import pages
    out = str(tmp_path / name)
    monkeypatch.setattr(pages.QFileDialog, "getSaveFileName", lambda *a, **k: (out, "Excel (*.xlsx)"))
    fn()
    hs, rows = export.from_xlsx(out)
    return hs, json.dumps([hs, rows], ensure_ascii=False)


# ------------------------------------------------------------------ الزيادات
def test_raises_page(qt, monkeypatch, tmp_path):
    from zkdesk.gui import paypages
    r = mk(); r.salary_change(1, date.today().isoformat(), 3900, "raise", "زيادة سنوية", "admin")
    r.fields = restricted()
    p = paypages.RaisesPage(r, None)
    p.scope.setCurrentIndex(p.scope.findData("all")); p._preview()
    assert all(p.pt.isColumnHidden(j) for j in (3, 4, 5, 6)) and all(p.ht.isColumnHidden(j) for j in (2, 3, 4))
    for t in (p.pt, p.ht):
        assert "3,777" not in cells(t) and "3,900" not in cells(t) and "2,500" not in cells(t)
    assert p.c_m.big.text() == "—" and p.c_y.big.text() == "—"
    hs, blob = export_blob(monkeypatch, tmp_path, p.export_hist)
    assert "3,777" not in blob and "3,900" not in blob and "3777" not in blob and "من" not in hs
    n = len(r.salary_changes()); p.apply()
    assert len(r.salary_changes()) == n and any("تعديل" in m for m in qt.msgs), qt.msgs            # الزيادة = تعديل على حقل مخفي
    # مقنّع: الأعمدة ظاهرة بس ••••
    r.fields = dict(restricted(), base_salary=FP.MASK); p.refresh()
    assert not p.pt.isColumnHidden(3) and FP.MASKED in cells(p.pt) and "3,777" not in cells(p.pt) and p.c_m.big.text() == FP.MASKED
    # المدير
    r.fields = None; p.refresh()
    assert "3,900.00" in cells(p.pt) and "3,777.00" in cells(p.ht) and not p.pt.isColumnHidden(3)


# ------------------------------------------------------------------ المخالصة ونهاية الخدمة
def test_end_of_service_page(qt):
    from zkdesk.gui import extra_pages as xp
    r = mk(); r.fields = restricted()
    p = xp.EndOfServicePage(r, None)
    p.emp.setCurrentIndex(p.emp.findData(1)); p.load_emp()
    assert p.wage.isReadOnly() and p.wage.value() == 0 and p.loans.isReadOnly() and p.loans.value() == 0
    assert p.res["eos"] > 0 and p.res["loans"] == 600                                         # الحساب صح من القيم الداخلية
    shown = " ".join([p.summary.text(), p.h_eos.big.text(), p.h_net.big.text()] + [c.big.text() for c in p.c])
    assert "%.2f" % p.res["eos"] not in shown and "%.2f" % p.res["net"] not in shown and "3777" not in shown and LOAN not in shown
    assert p.h_eos.big.text() == "—" and p.h_net.big.text() == "—"
    p.on_print(); assert any("غير ظاهرة" in m for m in qt.msgs)                               # المستند ما بيطلع
    r.fields = None; p2 = xp.EndOfServicePage(r, None); p2.emp.setCurrentIndex(p2.emp.findData(1)); p2.load_emp()
    assert p2.wage.value() == 3777 and not p2.wage.isReadOnly() and p2.h_eos.big.text() == "%.2f" % p2.res["eos"]


# ------------------------------------------------------------------ الخطابات
def test_letters_page(qt):
    from zkdesk.gui import extra_pages as xp
    r = mk(); r.fields = restricted()
    p = xp.LettersPage(r, None)
    p.emp.setCurrentIndex(p.emp.findData(1)); p.kind.setCurrentIndex(p.kind.findData("salary")); p.build()
    assert p.html == "" and "3777" not in p.view.toPlainText() and "غير ظاهرة" in p.view.toPlainText()
    p.pdf(); assert any("غير ظاهرة" in m for m in qt.msgs)
    p.kind.setCurrentIndex(p.kind.findData("work")); p.build()
    assert p.html and NID not in p.html                                                       # الهوية المقنّعة ما بتنكتب بالخطاب
    r.fields = None; p.kind.setCurrentIndex(p.kind.findData("salary")); p.build()
    assert "3777.00" in p.html and NID in p.html


# ------------------------------------------------------------------ السلف
def test_loans_page_and_requests(qt, monkeypatch, tmp_path):
    from zkdesk.gui import hr_pages, more
    r = mk(); hrx.add_loan_request(r, 2, 450, 3, "")
    r.fields = restricted()
    p = hr_pages.LoansPage(r, None)
    assert all(p.t.isColumnHidden(j) for j in (1, 2, 4, 5)) and LOAN not in cells(p.t) and "100.00" not in cells(p.t)
    hs, blob = export_blob(monkeypatch, tmp_path, p.export)
    assert LOAN not in blob and "100.00" not in blob and "المبلغ" not in hs and "القسط" not in hs
    n = len(r.loans()); p.add(); assert len(r.loans()) == n and qt.msgs
    d = more.loan_requests_dialog(p, r)
    assert d.table.isColumnHidden(1) and "450" not in cells(d.table)
    r.fields = dict(restricted(), loans=FP.MASK); p.refresh()
    assert not p.t.isColumnHidden(1) and FP.MASKED in cells(p.t) and LOAN not in cells(p.t)
    r.fields = None; p.refresh(); assert LOAN in cells(p.t)
    d = more.loan_requests_dialog(p, r); assert "450.00" in cells(d.table)


# ------------------------------------------------------------------ المكافآت والخصومات والإضافي
def test_adjust_page(qt, monkeypatch, tmp_path):
    from zkdesk.gui import hr_pages
    r = mk(); m = date.today().strftime("%Y-%m")
    r.add_adjustment(1, m, "bonus", 250); r.add_adjustment(1, m, "deduction", 75); r.add_adjustment(2, m, "overtime", 66, 3)
    r.fields = restricted()
    p = hr_pages.AdjustPage(r, None); p.m.setCurrentIndex(p.m.findText(m)); p.refresh()
    txt = cells(p.t)
    assert "250.00" not in txt and FP.MASKED in txt and "75.00" in txt and "66.00" not in txt and "22.00" not in txt
    hs, blob = export_blob(monkeypatch, tmp_path, p.export)
    assert "250" not in blob and "66" not in blob and ", 75," in blob
    d = hr_pages.AdjustDialog(r, m); d.emp.setCurrentIndex(d.emp.findData(1)); d.default_rate()
    assert d.rate.value() == 0                                                                # سعر الإضافي من الملف مخفي
    d.kind.setCurrentIndex(d.kind.findData("overtime")); d.hours.setValue(2); d.rate.setValue(10); n = len(r.adjustments(m)); d.save()
    assert len(r.adjustments(m)) == n
    r.fields = None; p.refresh(); txt = cells(p.t)
    assert "250.00" in txt and "66.00" in txt


# ------------------------------------------------------------------ التحليلات
def test_analytics_pages(qt):
    from zkdesk.gui import paypages, smart_pages
    r = mk(); r.fields = restricted()
    pp = smart_pages.PredictPage(r, None)
    assert pp.t_late.isColumnHidden(3) and pp.k_fc.val.text() == "—" and not pp.bars.data
    pc = paypages.PayCostPage(r, None)
    assert pc.k_year.big.text() == "—" and pc.k_last.big.text() == "—" and not pc.bars.data and not pc.tip.isVisible()
    cm = paypages.CloseMonthPage(r, None)
    assert "—" in cm.k_net.text() and "—" in cm.k_earn.text() and not any(ch.isdigit() for ch in cm.k_net.text())
    assert paypages._check_note(r.fields, "أقساط السلف انخصمت", "100.00") == ""
    assert paypages._check_note(dict(r.fields, net_pay=FP.MASK), "راتب «أحمد» تغيّر 40% عن الشهر الماضي", "1.00 ← 2.00") == FP.MASKED
    r.fields = None
    pp = smart_pages.PredictPage(r, None); pc = paypages.PayCostPage(r, None); cm = paypages.CloseMonthPage(r, None)
    assert not pp.t_late.isColumnHidden(3) and pc.k_year.big.text() != "—" and any(ch.isdigit() for ch in cm.k_net.text())


# ------------------------------------------------------------------ اسأل AUREX
def test_assistant_answers(qt):
    from zkdesk import assistant, mobile
    r = mk(); lv = restricted()
    net = mobile.report_data(r, date.today().strftime("%Y-%m"))["total_net"]
    a = assistant.local_answer(r, "قديش صافي الرواتب هالشهر؟", True, lv=lv)
    assert "{:,.0f}".format(net) not in a["text"] and a["kind"] == "denied"
    a = assistant.local_answer(r, "قديش صافي الرواتب هالشهر؟", True, lv=dict(lv, net_pay=FP.MASK))
    assert FP.MASKED in a["text"] and "{:,.0f}".format(net) not in a["text"]
    ot = assistant.local_answer(r, "كم ستبلغ تكلفة الإضافي في نهاية الشهر؟", True, lv=lv)["text"]
    assert "₪" not in ot and "التوقّع" in ot
    assert "ot_cost" not in assistant.context(r, True, lv=lv)
    full = assistant.local_answer(r, "قديش صافي الرواتب هالشهر؟", True, lv={})
    assert "{:,.0f}".format(net) in full["text"]
    # الجوال بيمرّر {} (بلا قيد) — ما بياخد درجات جلسة سطح المكتب
    r.fields = lv
    assert "{:,.0f}".format(net) in assistant.ask(r, "قديش صافي الرواتب هالشهر؟", True, lv={})["text"]
    assert "{:,.0f}".format(net) not in assistant.ask(r, "قديش صافي الرواتب هالشهر؟", True)["text"]
    # صفحة «اسأل AUREX» بتمرّر درجات المستخدم
    from zkdesk.gui import smart_pages
    p = smart_pages.AskPage(r, None, True); p.send("قديش صافي الرواتب هالشهر؟")
    assert "{:,.0f}".format(net) not in p._msgs[-1][1]
    r.fields = None; p.send("قديش صافي الرواتب هالشهر؟"); assert "{:,.0f}".format(net) in p._msgs[-1][1]


# ------------------------------------------------------------------ تيليجرام: الطلبات المعلقة
def test_telegram_pending_text():
    from zkdesk import tgreq
    r = mk(); hrx.add_loan_request(r, 1, 450, 3, "")
    assert "450.00" in tgreq.pending_text(r)                                                 # الافتراضي: كما كان
    FP.set_channel(r, {"loans": FP.HIDDEN})
    txt = tgreq.pending_text(r); assert "450" not in txt and "سلفة" in txt
    FP.set_channel(r, {"loans": FP.MASK}); assert FP.MASKED in tgreq.pending_text(r)


# ------------------------------------------------------------------ معاينة القسيمة بالإعدادات
def test_settings_sample_preview(qt):
    from zkdesk.gui import settingsplus
    r = mk(); r.fields = restricted()
    p = settingsplus.ReportDesignPage(r, None)
    p.which.setCurrentIndex(p.which.findData("slip")); h = p.html()
    assert "3,325" not in h and "3,200" not in h and "غير ظاهرة" in h
    p.which.setCurrentIndex(p.which.findData("payroll")); h = p.html()
    assert "3,325" not in h and "إجمالي الصافي" not in h and "3,200" not in h
    r.fields = None; p.which.setCurrentIndex(p.which.findData("slip")); assert "3,325" in p.html()


# ------------------------------------------------------------------ أدوات الرئيسية
def test_home_gallery_tools(qt):
    from zkdesk import homewidgets as HW
    from zkdesk.gui.homecards import OvertimeCard
    r = mk(); hrx.add_loan_request(r, 2, 450, 3, ""); HW._CACHE.clear()
    lv = restricted(); r.fields = lv
    keys = {m["key"] for m in HW.available(lambda s: True, lv)}
    assert not keys & {"payroll_cost", "payroll_by_dept", "open_loans", "loan_requests"} and "headcount" in keys
    for k in ("payroll_cost", "open_loans", "loan_requests", "payroll_by_dept"):     # المخفي ما بينحسب ولا بيرجع ولا رقم
        d = HW.load(r, k); assert d.get("hidden") and not d.get("value") and not d.get("rows") and not d.get("bars")
    r.fields = dict(lv, loans=FP.MASK, net_pay=FP.MASK)
    assert HW.load(r, "open_loans")["value"] == FP.MASKED and HW.load(r, "payroll_cost")["value"] == FP.MASKED
    assert all("450" not in row[0] and FP.MASKED in row[0] for row in HW.load(r, "loan_requests")["rows"])
    c = OvertimeCard(); c.lv = lv; c.fill([{"month_over": True, "over_cost": 123.0, "over_hours": 4}]); assert c.big.text() == "—"
    r.fields = None; HW._CACHE.clear()
    assert HW.load(r, "open_loans")["value"] == "600" and "450" in HW.load(r, "loan_requests")["rows"][0][0]
    c.lv = None; c.fill([{"month_over": True, "over_cost": 123.0, "over_hours": 4}]); assert c.big.text() == "123"
    assert {"payroll_cost", "open_loans"} <= {m["key"] for m in HW.available(lambda s: True, None)}


# ------------------------------------------------------------------ نافذة المستخدم: العرض والتباين بالليلي
def _lum(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def _ratio(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + .05) / (lb + .05)


@pytest.mark.parametrize("dark", [False, True])
def test_user_dialog_fits_and_role_cards_contrast(qt, dark):
    from zkdesk.gui import hr_pages, theme
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")
    uid = r.add_user("sara", "سارة", PW, "hr", perms.role_perms("hr"))
    theme.apply(qt, dark)
    try:
        d = hr_pages.UserDialog(r, dict(r.db.one("SELECT * FROM users WHERE id=?", (uid,))), actor=None)
        assert d.minimumSizeHint().width() <= 1340                                             # بيفوت بشاشة 1366 (كان 1424)
        d.resize(1340, 740); d.show(); qt.processEvents()
        assert d.width() <= 1366
        for i in range(d.tabs.count()):                                                        # ولا تبويب بيحتاج تمرير أفقي
            assert d.tabs.widget(i).minimumSizeHint().width() <= d.tabs.width()
        c = d.role_cards.colors
        assert c == hr_pages.RoleCards.COLORS[dark]
        for bg in (c["bg"], c["checked"]):
            assert _ratio(c["title"], bg) >= 4.5 and _ratio(c["sub"], bg) >= 4.5
        assert c["title"] in d.role_cards.btns[0].findChild(hr_pages.QLabel).text()
        d.close()
    finally:
        theme.apply(qt, False)


def test_adjust_section_keeps_old_visibility():
    """مستخدم عنده «المكافآت والخصومات» بلا صلاحية الراتب: مبالغ البنود بتضل ظاهرة متل قبل 100.41.0، والراتب لا."""
    from zkdesk import fieldperms as FP
    lv = FP.defaults(["adjust"])
    assert all(FP.can_view(lv, f) for f in ("bonuses", "deductions", "ot_pay"))
    assert not FP.can_edit(lv, "bonuses") and not FP.visible(lv, "base_salary")
