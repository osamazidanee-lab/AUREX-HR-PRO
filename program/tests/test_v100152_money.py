"""v10.0.15.1: إصلاحات الحضور والرواتب وسحب البصمات (مراجعة الأموال)."""
import os, sys
from datetime import date, datetime, timedelta
from types import SimpleNamespace as NS
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import schema, zkdevice, hikdevice, errands, attendance as A
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo

KEY = bytes(range(32))
SH = {"start_t": "08:00", "end_t": "16:00", "grace_min": 10, "break_min": 0, "ot_mult": 1.5, "weekend": "4,5"}


def mk():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


def march_punches(skip=lambda d: False):
    out, d = [], date(2026, 3, 1)
    while d.month == 3:
        if d.weekday() not in (4, 5) and not skip(d):
            out += [d.isoformat() + " 08:00:00", d.isoformat() + " 16:00:00"]
        d += timedelta(days=1)
    return out


# 1) بلا وردية معرّفة: الدوام الافتراضي، لا «راحة» كل الأيام ولا ساعات إضافية كاملة
def test_no_shift_defined_uses_default_shift():
    r = mk()
    r.add_employee(code="7", name_ar="أحمد", salary_type="monthly", base_salary=3000)
    did = r.save_device(None, "D", "1.2.3.4")
    r.add_punches(did, [("7", t, 0, 0) for t in march_punches()])
    x = A.month_all(r, "2026-03", today=date(2026, 4, 1))[0]
    assert x["s"]["work_days"] == 23 and x["s"]["ot"] == 0 and x["s"]["absent"] == 0
    assert x["pay"]["net"] == 3000
    # نظام تناوب: الصفر الصريح وحده يبقى يوم راحة
    fn = A.resolver({"pattern_id": 1, "pattern_start": "2026-03-01"}, {}, {1: {"cyc": [9, 0]}}, None)
    assert fn(date(2026, 3, 1)) == A.DEFAULT_SHIFT and fn(date(2026, 3, 2)) is None


# 2) الإجازة بدون راتب لا تُخصم على العطلة الأسبوعية/الرسمية ولا تُعدّ أيام عمل
def test_unpaid_leave_skips_weekends_and_holidays():
    leaves = {}
    d = date(2026, 3, 8)
    while d <= date(2026, 3, 14):
        leaves[d.isoformat()] = ("unpaid", False); d += timedelta(days=1)
    p = march_punches(lambda d: date(2026, 3, 8) <= d <= date(2026, 3, 14))
    rows, s = A.month_rows(SH, p, "2026-03", today=date(2026, 4, 1), leaves=leaves)
    assert s["work_days"] == 23 and s["unpaid_days"] == 5
    assert A.payroll({"salary_type": "monthly", "base_salary": 3000}, SH, s)["deduct"] == round(3000 / 23 * 5, 2)
    row = A.day_row(date(2026, 3, 13), SH, [], holiday=None, today=date(2026, 4, 1), leave=("unpaid", False))   # جمعة
    assert row["kind"] == "off"
    row = A.day_row(date(2026, 3, 9), SH, [], holiday="عيد", today=date(2026, 4, 1), leave=("unpaid", False))
    assert row["kind"] == "off"


# 3) الموظف بالساعة يُدفع له عن الإجازة المدفوعة (ساعات الوردية × الأجر)
def test_hourly_paid_leave_is_paid():
    leaves = {}
    d = date(2026, 3, 8)
    while d <= date(2026, 3, 12):
        leaves[d.isoformat()] = ("annual", True); d += timedelta(days=1)
    p = march_punches(lambda d: date(2026, 3, 8) <= d <= date(2026, 3, 12))
    rows, s = A.month_rows(SH, p, "2026-03", today=date(2026, 4, 1), leaves=leaves)
    assert s["leave_days"] == 5
    pay = A.payroll({"salary_type": "hourly", "hourly_rate": 10}, SH, s)
    assert pay["net"] == round((s["hours"] + 40) * 10, 2) == 23 * 8 * 10
    # الإجازة بدون راتب لا تُدفع
    leaves = {k: ("unpaid", False) for k in leaves}
    rows, s = A.month_rows(SH, p, "2026-03", today=date(2026, 4, 1), leaves=leaves)
    assert A.payroll({"salary_type": "hourly", "hourly_rate": 10}, SH, s)["net"] == round(s["hours"] * 10, 2)


# 4) الإضافي لا يتجاوز ساعات اليوم بعد الاستراحة، فلا يأكل الأجر العادي لأيام أخرى
def test_ot_never_exceeds_hours_with_break():
    sh = {**SH, "break_min": 60}
    p = ["2026-03-02 08:00:00", "2026-03-02 16:00:00", "2026-03-03 15:50:00", "2026-03-03 17:00:00"]
    rows, s = A.range_rows(sh, p, date(2026, 3, 2), date(2026, 3, 3), today=date(2026, 4, 1))
    assert all(r["ot"] <= r["hours"] for r in rows)
    reg = sum(max(0.0, r["hours"] - r["ot"]) for r in rows)
    assert reg == 7.0
    assert A.payroll({"salary_type": "hourly", "hourly_rate": 10}, sh, s)["gross"] == 70.0


# 5) موظف أُوقف يبقى بكشف الشهر المنتهي الذي عمل فيه، لا بالشهر الجاري ولا بشهر مخالصته
def test_inactive_employee_kept_in_past_month_payroll():
    r = mk()
    eid = r.add_employee(code="7", name_ar="أحمد", salary_type="monthly", base_salary=3000)
    r.add_employee(code="8", name_ar="سامي", salary_type="monthly", base_salary=1000)
    r.add_shift("ص")
    did = r.save_device(None, "D", "1.2.3.4")
    r.add_punches(did, [("7", t, 0, 0) for t in march_punches()])
    r.update_employee(eid, active=0)
    ids = lambda res: {x["emp"]["code"] for x in res}
    assert ids(A.month_all(r, "2026-03", today=date(2026, 4, 5))) == {"7", "8"}
    assert A.month_all(r, "2026-03", today=date(2026, 4, 5))[0]["pay"]["net"] == 3000
    assert ids(A.month_all(r, "2026-03", today=date(2026, 3, 20))) == {"8"}       # الشهر الجاري: كالسابق
    assert ids(A.month_all(r, "2026-04", today=date(2026, 5, 5))) == {"8"}        # بلا بصمات بالشهر
    r.add_settlement({"emp_id": eid, "code": "7", "date": "2026-03-31"})
    assert ids(A.month_all(r, "2026-03", today=date(2026, 4, 5))) == {"8"}        # شهر المخالصة: يُدفع بالمخالصة


# 6) سحبان متداخلان: لا يفشل السحب الثاني ولا تضيع دفعته
def test_add_punches_overlapping_pull_ignores_duplicates():
    r = mk()
    did = r.save_device(None, "D", "1.2.3.4")
    rows = [("7", "2026-03-02 08:00:00", 0, 0), ("7", "2026-03-02 16:00:00", 0, 0), ("8", "2026-03-02 08:01:00", 0, 0)]
    db = r.db
    orig_q = db.q

    def q(sql, p=()):
        out = orig_q(sql, p)
        if sql.startswith("SELECT code,ts FROM punches"):       # سحب آخر يُدخل أول صف قبل أن نُدخل دفعتنا
            db.q = orig_q
            assert r.add_punches(did, rows[:1]) == 1
        return out
    db.q = q
    assert r.add_punches(did, rows) == 2
    assert orig_q("SELECT COUNT(*) n FROM punches")[0]["n"] == 3
    assert r.add_punches(did, rows) == 0


# 7) سحب مستخدمي Hikvision (uid=0) لا يمسح device_uid المحفوظ
def test_hik_user_pull_keeps_device_uid():
    r = mk()
    eid = r.add_employee(code="1001", name_ar="سامي", device_uid=37)
    zkdevice.upsert_users(r, [hikdevice._HikUser({"employeeNo": "1001", "name": "Sami"})])
    assert r.employee(eid)["device_uid"] == 37
    zkdevice.upsert_users(r, [NS(user_id="1001", name="Sami", card=0, uid=41)])
    assert r.employee(eid)["device_uid"] == 41


# 8) Hikvision يسحب من آخر مزامنة ناجحة (بحد أقصى 60 يوماً)، وإلا آخر 7 أيام
class _Hik:
    start = None

    def __init__(self, dev):
        pass

    def get(self, path, **kw):
        return NS(json=lambda: {"DeviceInfo": {"serialNumber": "S"}})

    def post(self, path, body=None, **kw):
        if "AcsEvent" in path:
            _Hik.start = datetime.strptime(body["AcsEventCond"]["startTime"][:19], "%Y-%m-%dT%H:%M:%S")
            return NS(json=lambda: {"AcsEvent": {"InfoList": [], "totalMatches": 0}})
        return NS(json=lambda: {"UserInfoSearch": {"UserInfo": [], "numOfMatches": 0}})


def test_hik_collect_window_from_last_sync():
    r = mk()
    did = r.save_device(None, "H", "10.0.0.9", port=80, brand="hikvision")
    fmt = lambda d: d.strftime("%Y-%m-%d %H:%M:%S")
    for last, days in (("", 7), (fmt(datetime.now() - timedelta(days=20)), 21), (fmt(datetime.now() - timedelta(days=200)), 60),
                       (fmt(datetime.now() + timedelta(days=3)), 1)):
        dev = {**r.device(did), "last_sync": last}
        hikdevice.collect(r, dev, 0, _Hik)
        assert abs((datetime.now() - _Hik.start).total_seconds() - days * 86400) < 120, (last, _Hik.start)


# 9) «خروج بإذن» بلا رجوع في يوم لا يبتلع إذن يوم لاحق
def test_permit_pairs_per_day():
    r = mk()
    eid = r.add_employee(code="7", name_ar="أحمد")
    did = r.save_device(None, "D", "1.2.3.4")
    r.add_punches(did, [("7", "2026-03-02 08:00:00", 0, 0), ("7", "2026-03-02 12:00:00", 0, 4), ("7", "2026-03-02 16:00:00", 0, 1),
                        ("7", "2026-03-04 08:00:00", 0, 0), ("7", "2026-03-04 10:00:00", 0, 4), ("7", "2026-03-04 11:00:00", 0, 5),
                        ("7", "2026-03-04 16:00:00", 0, 1)])
    pm = errands.private_map(r)[eid]
    assert pm["2026-03-02"] == [(datetime(2026, 3, 2, 12), datetime(2026, 3, 2, 23, 59, 59))]
    assert pm["2026-03-04"] == [(datetime(2026, 3, 4, 10), datetime(2026, 3, 4, 11))]
