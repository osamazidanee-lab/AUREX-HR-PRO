"""منطق الميزات الإضافية: نهاية الخدمة، رقم واتساب، السجلات ونسخها الاحتياطي."""
import os, sys
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import backup, hrx, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db


def test_end_of_service():
    s = date(2020, 1, 1)
    assert hrx.end_of_service(s, date(2020, 12, 31), 3000, "fired")[2] == 0
    assert hrx.end_of_service(s, date(2023, 1, 1), 3000, "fired")[2] == 9000
    assert hrx.end_of_service(s, date(2023, 1, 1), 3000, "resign")[2] == 3000
    assert hrx.end_of_service(s, date(2025, 1, 1), 3000, "resign")[2] == 5000      # خمس سنوات تماماً: الثلث
    assert hrx.end_of_service(s, date(2027, 1, 1), 3000, "resign")[2] == 14000
    assert hrx.end_of_service(s, date(2030, 1, 1), 3000, "resign")[2] == 30000
    assert hrx.service_years(date(2024, 2, 29), date(2025, 2, 28)) == 1
    with pytest.raises(ValueError):
        hrx.end_of_service(s, date(2019, 1, 1), 3000, "fired")


def test_wa_number():
    assert hrx.wa_number("059-123-4567") == "970591234567"
    assert hrx.wa_number("+972 59 123 4567") == "972591234567"
    assert hrx.wa_number("00970591234567") == "970591234567"
    assert hrx.wa_number("") == "" and hrx.wa_number("123") == ""


def test_records_backup_and_delete():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.add_employee(code="1", name_ar="أحمد"); eid = r.employees()[0]["id"]
    hrx.add_record(r, "custody", eid, title="لابتوب", state="مع الموظف")
    with pytest.raises(ValueError):
        hrx.add_record(r, "warnings", eid, title=" ")
    blob = backup.make(r, "p")
    emp_only = backup.make(r, "p", backup.SECTIONS["employees"])
    backup.restore(r, emp_only, "p", backup.SECTIONS["employees"])
    assert len(hrx.records(r, "custody")) == 1
    r.delete_employee(eid); assert not hrx.records(r, "custody")
    backup.restore(r, blob, "p"); assert hrx.records(r, "custody")[0]["title"] == "لابتوب"


def test_old_backup_without_new_tables_still_restores_settings():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.set_setting("company_name", "قديم")
    old = backup.make(r, "p", [t for t in backup.TABLES if not t.startswith("hr_")])
    data = backup.open_blob(old, "p")
    r.set_setting("company_name", "جديد")
    backup.restore(r, old, "p")
    assert not any(t.startswith("hr_") for t in data["tables"])
    assert r.setting("company_name") == ("قديم" if data.get("cfg") else "جديد")
