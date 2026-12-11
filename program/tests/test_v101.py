"""الإصدار 10.1: عطل فلسطين، وردية ليلية، أيام راحة لكل موظف، تلوين البصمات اليدوية، ألوان الأجهزة، عقود العمل."""
import os, sys
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import attendance as A, attreport, holidays_ps, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db


def mk():
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def test_holidays_builtin_and_sync():
    h = holidays_ps.builtin(2026)
    assert h["2026-03-20"].startswith("عيد الفطر") and h["2026-05-27"].startswith("عيد الأضحى") and h["2026-11-15"] == "عيد الاستقلال"
    r = mk(); n, src = holidays_ps.sync(r, years=(2026,), use_net=False)
    assert n >= 16 and src == "الجدول المدمج" and len(r.holidays()) == n
    assert holidays_ps.sync(r, years=(2026,), use_net=False)[0] == 0            # لا تكرار
    r.add_holiday("2026-02-02", "يدوي"); assert holidays_ps.sync(r, years=(2026,), use_net=False)[0] == 0


def test_overnight_shift():
    sh = {"name": "ليلي", "start_t": "22:00", "end_t": "06:00", "grace_min": 10, "break_min": 0, "ot_mult": 1.5, "weekend": ""}
    p = ["2026-12-07 21:58:00", "2026-12-08 06:05:00", "2026-12-08 21:50:00", "2026-12-09 06:30:00"]
    rows, s = A.range_rows(lambda d: sh, p, date(2026, 12, 7), date(2026, 12, 9), today=date(2026, 12, 20))
    assert rows[0]["last"] == "06:05" and 8 < rows[0]["hours"] < 8.2 and rows[0]["kind"] == "present"
    assert rows[1]["hours"] > 8.5 and rows[2]["kind"] == "absent"


def test_rest_days_per_employee():
    shifts = {1: {"id": 1, "name": "ص", "start_t": "08:00", "end_t": "16:00", "grace_min": 10, "break_min": 0, "ot_mult": 1.5, "weekend": "4,5", "active": 1}}
    fn = A.resolver({"shift_id": 1, "rest_days": "0,1"}, shifts, {}, None)
    rows, _ = A.range_rows(fn, [], date(2026, 12, 7), date(2026, 12, 11), today=date(2026, 12, 30))      # الاثنين..الجمعة
    assert [r["kind"] for r in rows] == ["off", "off", "absent", "absent", "absent"]                        # الراحة الاثنين/الثلاثاء فقط
    fn2 = A.resolver({"shift_id": 1}, shifts, {}, None)
    assert A.range_rows(fn2, [], date(2026, 12, 11), date(2026, 12, 11), today=date(2026, 12, 30))[0][0]["kind"] == "off"


def test_manual_colors_and_device_colors():
    r = mk(); r.add_shift("ص"); e = r.add_employee(code="5", name_ar="أ")
    r.save_device(None, "د1", "10.0.0.1"); r.save_device(None, "د2", "10.0.0.2"); d1, d2 = [d["id"] for d in r.devices()]
    r.add_punches(d1, [("5", "2026-11-29 08:00:00", 0, 0)]); r.add_punches(d2, [("5", "2026-11-29 16:00:00", 0, 1)])
    r.add_punches(0, [("5", "2026-11-30 08:00:00", 0, 0), ("5", "2026-11-30 16:00:00", 0, 1)], "manual")
    r.add_punches(d1, [("5", "2026-12-01 08:00:00", 0, 0)]); r.add_punches(0, [("5", "2026-12-01 16:00:00", 0, 1)], "manual")
    r.add_punches(0, [("5", "2026-12-02 08:00:00", 0, 0)], "manual")
    det = attreport.build(r, "detail", [e], date(2026, 11, 29), date(2026, 12, 2))
    assert det["kinds"] == ["present", "man_full", "man_exit", "man_only"] and det["headers"][-1] == "الجهاز"
    assert det["rows"][0][-1] == "د1 ← د2" and "يدوي كامل" in det["rows"][1][9]
    log = attreport.build(r, "log", [e], date(2026, 11, 29), date(2026, 11, 29))
    assert len(set(log["colors"])) == 2 and len(log["legend"]) == 2


def test_contracts_and_new_employee_fields():
    r = mk(); e = r.add_employee(code="9", name_ar="سعاد", rest_days="4,5", gender="أنثى", blood_type="O+", work_nature="ورديات", insurance_no="123")
    emp = r.employees()[0]
    assert emp["rest_days"] == "4,5" and emp["blood_type"] == "O+" and emp["work_nature"] == "ورديات"
    cid = r.save_contract(None, emp_id=e, no="C-1", kind="محدد المدة", start_d="2026-01-01", end_d="2026-12-31", salary=2500, body="نص")
    c = r.contracts()[0]; assert c["salary"] == 2500 and c["name"] == "سعاد" and c["status"] == "active"
    assert r.db.one("SELECT salary FROM contracts WHERE id=?", (cid,))["salary"] != "2500"            # الأجر مشفّر
    r.save_contract(cid, status="ended"); assert r.contracts(e)[0]["status"] == "ended"
    r.delete_contract(cid); assert r.contracts() == []


def test_english_translations_keep_placeholders():
    import re
    from zkdesk import i18n
    bad = [a for a, b in i18n.STRINGS.items() if re.findall(r"%\(?\w*\)?[sdgf.\d]*", a) != re.findall(r"%\(?\w*\)?[sdgf.\d]*", b)]
    assert not bad, bad[:5]
    assert len(i18n.STRINGS) > 1200 and i18n.tr("🖨 طباعة") == "🖨 Print" and i18n.tr("لا يوجد نص") == "لا يوجد نص"


def test_report_themes_apply():
    import pytest; pytest.importorskip('PySide6')
    from zkdesk.gui import pdf
    from zkdesk.gui import theme
    r = mk(); pdf.use_theme(r); assert pdf.TH["band_fg"] == theme.PAL[1] and pdf.TH["ink"] == theme.PAL[0]  # 100.12.0: الافتراضي = ألوان البرنامج
    r.set_setting("report_theme", "custom"); r.set_setting("report_primary", "#123456"); r.set_setting("report_accent", "#C0A060"); r.set_setting("report_size", "12")
    pdf.use_theme(r); assert pdf.TH["band_bg"] == "#123456" and pdf.TH["size"] == 12
    r.set_setting("report_theme", "mono"); pdf.use_theme(r); assert pdf.TH["head_bg"] == "#EEEEEE"
    pdf.use_theme(None)


def test_help_visual_topics_consistent():
    from zkdesk import helpcenter
    keys = {t[0] for t in helpcenter.TOPICS}
    assert set(helpcenter.VISUAL) <= keys and len(helpcenter.TOPICS) >= 11
    assert all(len(v[1]) >= 3 for v in helpcenter.VISUAL.values())


def test_month_all_custom_range_prorates():
    from datetime import date
    from zkdesk import attendance as A
    r = mk(); r.add_shift("ص"); r.add_employee(code="7", name_ar="ب", salary_type="monthly", base_salary=3000)
    full = A.month_all(r, "2026-04", today=date(2026, 5, 1))[0]
    part = A.month_all(r, "2026-04", today=date(2026, 5, 1), d_from=date(2026, 4, 1), d_to=date(2026, 4, 15))[0]
    assert len(part["rows"]) == 15 and len(full["rows"]) == 30
    assert part["pay"]["gross"] < full["pay"]["gross"]
