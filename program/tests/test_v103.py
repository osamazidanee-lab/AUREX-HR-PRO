"""الإصدار 10.3: حقول الموظف الموسّعة، بنوك متعددة مشفّرة، بصمة حسب الجهاز وطريقة التحقق."""
import json, os, sys
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db


def mk():
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def test_new_employee_fields_roundtrip_and_encrypted():
    r = mk()
    accts = json.dumps([{"name": "بنك فلسطين", "iban": "PS92PALS0000000000004417", "pct": 70}, {"name": "العربي", "iban": "PS54ARAB", "pct": 30}], ensure_ascii=False)
    eid = r.add_employee(code="1", name_ar="أحمد", nickname="أبو خالد", late_grace=15, daily_hours=7.5, allow_json='{"home": 300}',
                         bank_accounts=accts, wallet_no="0591111111", fp_color="#10B981", fp_auto=0, device_priv=14, skills="Excel")
    e = r.employee(eid)
    assert e["nickname"] == "أبو خالد" and e["late_grace"] == 15 and e["daily_hours"] == 7.5 and e["device_priv"] == 14 and e["fp_auto"] == 0
    assert json.loads(e["bank_accounts"])[1]["pct"] == 30 and e["wallet_no"] == "0591111111"
    raw = r.db.one("SELECT bank_accounts, wallet_no FROM employees WHERE id=?", (eid,))
    assert "PS92" not in raw["bank_accounts"] and "0591111111" not in raw["wallet_no"]          # مشفّرة بالقاعدة


def test_defaults_for_old_rows():
    r = mk(); e = r.employee(r.add_employee(code="2", name_ar="سارة"))
    assert e["late_grace"] == 10 and e["leave_annual"] == 21 and e["pay_day"] == 28 and e["need_in"] == 1 and e["bank_accounts"] == ""


def test_device_colors_and_verify_methods():
    r = mk(); d1 = r.db.insert("devices", {"name": "المدخل", "ip": "1.1.1.1"}); d2 = r.db.insert("devices", {"name": "المستودع", "ip": "1.1.1.2"})
    today = datetime.now().strftime("%Y-%m-%d")
    rows = [("1", d1, 1), ("1", d1, 1), ("1", d2, 2), ("2", d2, 15), ("2", d2, 15), ("3", d1, 0)]
    for i, (code, dev, m) in enumerate(rows):
        r.db.insert("punches", {"device_id": dev, "code": code, "ts": "%s 08:%02d:00" % (today, i), "status": m, "punch": 0, "source": "sync"})
    pal = r.device_palette(); pd = r.primary_devices(); pm = r.primary_methods()
    assert pd["1"] == d1 and pd["2"] == d2 and pal[d1] != pal[d2]
    assert pm["1"] == "بصمة إصبع" and pm["2"] == "وجه" and pm["3"] == "كلمة سر"
    assert r.employee_method_stats("1") == {"بصمة إصبع": 2, "بطاقة": 1}
    assert [x["c"] for x in r.employee_devices("1")] == [2, 1]
    e = {"code": "1", "fp_auto": 1}; assert r.fp_color_of(e, pd, pal) == pal[d1]
    assert r.fp_color_of({"code": "1", "fp_auto": 0, "fp_color": "#EF4444"}, pd, pal) == "#EF4444"
    assert r.fp_color_of({"code": "9", "fp_auto": 1}, pd, pal) == "#94A3B8"
    assert r.method_label(1, "mobile") == "جوال"
