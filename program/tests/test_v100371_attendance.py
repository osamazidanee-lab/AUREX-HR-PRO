"""100.37.1 — تدقيق حسابات الحضور/الرواتب: الوردية الليلية مع تناوب صباحي، المشاوير بعد منتصف الليل،
الخصم المتداخل، وتطابق التقارير (فهرس الحضور، القسيمة الأسبوعية) مع كشف الرواتب. الحالات العادية تبقى كما هي."""
import os, sys
from datetime import date, datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import attendance as A, attreport, hrx, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

TODAY = date(2026, 4, 20)
NIGHT = {"name": "ليلي", "start_t": "22:00", "end_t": "06:00", "grace_min": 10, "break_min": 0, "ot_mult": 1.5, "weekend": ""}
DAY = {"name": "صباحي", "start_t": "08:00", "end_t": "16:00", "grace_min": 10, "break_min": 0, "ot_mult": 1.5, "weekend": ""}


def _repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def _t(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M")


def _row(rows, iso):
    return next(r for r in rows if r["date"] == iso)


def _brief(r):
    return (r["first"], r["last"], r["hours"], r["kind"], r["late"], r["early"], r["errand"])


# ------------------------------------------------------------------ L2: الوردية الليلية
def test_night_shift_each_night_takes_its_own_punches():
    """الحالة العادية للوردية الليلية الثابتة (كانت صحيحة وتبقى): كل ليلة تأخذ دخولها وخروج صباح اليوم التالي."""
    p = ["2026-03-01 21:55:00", "2026-03-02 06:05:00", "2026-03-02 21:58:00", "2026-03-03 06:02:00"]
    rows, s = A.range_rows(NIGHT, p, date(2026, 3, 1), date(2026, 3, 3), today=TODAY)
    assert _brief(rows[0]) == ("21:55", "06:05", 8.17, "present", 0, 0, 0)
    assert _brief(rows[1]) == ("21:58", "06:02", 8.07, "present", 0, 0, 0)
    assert rows[2]["kind"] == "absent"
    assert (s["present"], s["absent"], s["hours"]) == (2, 1, 16.24)


def test_fixed_night_shift_late_exit_before_noon_still_counts_for_the_night():
    """وردية ليلية ثابتة: خروج متأخر قبل الظهر يبقى لليلة (السلوك القديم بلا تغيير)."""
    p = ["2026-03-01 21:55:00", "2026-03-02 11:30:00"]
    rows, _ = A.range_rows(NIGHT, p, date(2026, 3, 1), date(2026, 3, 2), today=TODAY)
    assert (rows[0]["first"], rows[0]["last"], rows[0]["ot"]) == ("21:55", "11:30", 5.5)
    assert rows[1]["n"] == 0


def test_night_then_morning_shift_check_in_not_taken_by_the_night():
    """تناوب: ليلة ثم دوام صباحي باليوم التالي — دخول الصباح 07:55 كان ينزل على الليلة (والصباح «بصمة ناقصة»)."""
    fn = lambda d: NIGHT if d == date(2026, 3, 1) else DAY
    p = ["2026-03-01 21:55:00", "2026-03-02 06:05:00", "2026-03-02 07:55:00", "2026-03-02 16:05:00"]
    rows, s = A.range_rows(fn, p, date(2026, 3, 1), date(2026, 3, 2), today=TODAY)
    assert _brief(rows[0]) == ("21:55", "06:05", 8.17, "present", 0, 0, 0)
    assert _brief(rows[1]) == ("07:55", "16:05", 8.17, "present", 0, 0, 0)
    assert s["incomplete"] == 0 and s["present"] == 2


def test_night_then_rest_day_morning_exit_stays_with_the_night():
    """ليلة ثم يوم راحة بالتناوب: خروج الصباح المتأخر يبقى لليلة (الفاصل الظهر كما كان)."""
    fn = lambda d: NIGHT if d == date(2026, 3, 1) else None
    p = ["2026-03-01 21:55:00", "2026-03-02 09:30:00"]
    rows, _ = A.range_rows(fn, p, date(2026, 3, 1), date(2026, 3, 2), today=TODAY)
    assert (rows[0]["first"], rows[0]["last"]) == ("21:55", "09:30") and rows[1]["n"] == 0


def test_night_then_morning_shift_via_roster_in_payroll():
    """نفس الحالة من كشف الرواتب: وردية صباحية ثابتة + الجدول الذكي يجعل يوماً ليلياً."""
    r = _repo(); day_id = r.add_shift("صباحي", weekend=""); night_id = r.add_shift("ليلي", "22:00", "06:00", weekend="")
    eid = r.add_employee(code="5", name_ar="سامي", shift_id=day_id, salary_type="hourly", hourly_rate=10)
    r.save_roster([(eid, "2026-03-02", night_id)])
    r.add_punches(1, [("5", "2026-03-02 21:55:00", 0, 0), ("5", "2026-03-03 06:05:00", 0, 1),
                      ("5", "2026-03-03 07:55:00", 0, 0), ("5", "2026-03-03 16:05:00", 0, 1)])
    x = A.month_all(r, "2026-03", eid, TODAY)[0]
    assert _brief(_row(x["rows"], "2026-03-02"))[:4] == ("21:55", "06:05", 8.17, "present")
    assert _brief(_row(x["rows"], "2026-03-03"))[:4] == ("07:55", "16:05", 8.17, "present")
    assert x["s"]["incomplete"] == 0


# ------------------------------------------------------------------ L3: المشاوير بعد منتصف الليل
def test_errand_after_midnight_deducted_from_night_shift():
    errs = {"2026-03-02": [(_t("2026-03-02 02:00"), _t("2026-03-02 03:00"))]}
    p = ["2026-03-01 21:55:00", "2026-03-02 06:05:00", "2026-03-02 21:58:00", "2026-03-03 06:02:00"]
    rows, s = A.range_rows(NIGHT, p, date(2026, 3, 1), date(2026, 3, 2), today=TODAY, errands=errs)
    assert (rows[0]["errand"], rows[0]["hours"]) == (60, 7.17)
    assert (rows[1]["errand"], rows[1]["hours"]) == (0, 8.07)          # الليلة التالية لا تُخصم مرة ثانية
    assert s["errand_min"] == 60


def test_errand_before_midnight_on_night_shift_unchanged():
    errs = {"2026-03-01": [(_t("2026-03-01 23:00"), _t("2026-03-01 23:30"))]}
    rows, _ = A.range_rows(NIGHT, ["2026-03-01 21:55:00", "2026-03-02 06:05:00"], date(2026, 3, 1), date(2026, 3, 1), today=TODAY, errands=errs)
    assert (rows[0]["errand"], rows[0]["hours"]) == (30, 7.67)


def test_day_shift_ignores_next_day_errands():
    """دوام نهاري: مشاوير اليوم التالي لا تمسّ اليوم (نفس الأرقام القديمة)."""
    errs = {"2026-03-02": [(_t("2026-03-02 10:00"), _t("2026-03-02 11:00"))],
            "2026-03-03": [(_t("2026-03-03 09:00"), _t("2026-03-03 10:00"))]}
    p = ["2026-03-02 08:00:00", "2026-03-02 16:00:00", "2026-03-03 08:00:00", "2026-03-03 16:00:00"]
    rows, s = A.range_rows(DAY, p, date(2026, 3, 2), date(2026, 3, 3), today=TODAY, errands=errs)
    assert [(r["errand"], r["hours"]) for r in rows] == [(60, 7.0), (60, 7.0)] and s["errand_min"] == 120


def test_permit_after_midnight_in_payroll_including_month_end():
    """خروج بإذن (بصمتا 4 و5) بعد منتصف الليل — وسط الشهر وليلة آخر يوم (الإذن بأول الشهر التالي)."""
    r = _repo(); nid = r.add_shift("ليلي", "22:00", "06:00", weekend="")
    eid = r.add_employee(code="9", name_ar="ليلى", shift_id=nid, salary_type="hourly", hourly_rate=10)
    r.add_punches(1, [("9", "2026-03-10 21:55:00", 0, 0), ("9", "2026-03-11 02:00:00", 0, 4), ("9", "2026-03-11 03:00:00", 0, 5),
                      ("9", "2026-03-11 06:05:00", 0, 1),
                      ("9", "2026-03-31 21:55:00", 0, 0), ("9", "2026-04-01 01:00:00", 0, 4), ("9", "2026-04-01 01:30:00", 0, 5),
                      ("9", "2026-04-01 06:05:00", 0, 1)])
    x = A.month_all(r, "2026-03", eid, TODAY)[0]
    assert (_row(x["rows"], "2026-03-10")["errand"], _row(x["rows"], "2026-03-10")["hours"]) == (60, 7.17)
    assert (_row(x["rows"], "2026-03-31")["errand"], _row(x["rows"], "2026-03-31")["hours"]) == (30, 7.67)
    assert x["s"]["errand_min"] == 90
    # مدى مخصص لليلة واحدة: نفس النتيجة
    y = A.month_all(r, "2026-03", eid, TODAY, d_from=date(2026, 3, 31), d_to=date(2026, 3, 31))[0]
    assert (y["rows"][0]["errand"], y["rows"][0]["hours"]) == (30, 7.67)


# ------------------------------------------------------------------ L7: الخصم المتداخل
def test_overlapping_deductions_counted_once():
    errs = {"2026-03-02": [(_t("2026-03-02 10:00"), _t("2026-03-02 12:00")), (_t("2026-03-02 11:00"), _t("2026-03-02 13:00"))]}
    rows, s = A.range_rows(DAY, ["2026-03-02 08:00:00", "2026-03-02 16:00:00"], date(2026, 3, 2), date(2026, 3, 2), today=TODAY, errands=errs)
    assert (rows[0]["errand"], rows[0]["hours"], s["errand_min"]) == (180, 5.0, 180)


def test_nested_and_separate_deductions():
    errs = {"2026-03-02": [(_t("2026-03-02 13:00"), _t("2026-03-02 14:00")), (_t("2026-03-02 10:00"), _t("2026-03-02 11:00")),
                           (_t("2026-03-02 10:15"), _t("2026-03-02 10:45")), (_t("2026-03-02 15:30"), _t("2026-03-02 18:00"))]}
    rows, _ = A.range_rows(DAY, ["2026-03-02 08:00:00", "2026-03-02 16:00:00"], date(2026, 3, 2), date(2026, 3, 2), today=TODAY, errands=errs)
    assert (rows[0]["errand"], rows[0]["hours"]) == (150, 5.5)        # 60 + 60 + 30 (المتداخل داخل الأول لا يُضاف، والأخير يُقصّ عند 16:00)


def test_private_errand_and_permit_same_outing_payroll():
    """مشوار خاص من التطبيق + خروج بإذن بالبصمة لنفس الطلعة: يُخصم مرة واحدة من الراتب."""
    from zkdesk import errands
    r = _repo(); r.add_shift("ص", weekend="")
    eid = r.add_employee(code="7", name_ar="سارة", salary_type="hourly", hourly_rate=10)
    r.add_punches(1, [("7", "2026-03-02 08:00:00", 0, 0), ("7", "2026-03-02 10:05:00", 0, 4), ("7", "2026-03-02 11:55:00", 0, 5),
                      ("7", "2026-03-02 16:00:00", 0, 1)])
    rid = errands.request(r, eid, "private", "البنك", "12:00", now=_t("2026-03-02 10:00"))
    errands.decide(r, rid, True, "م", now=_t("2026-03-02 10:00")); errands.move(r, eid, "start", now=_t("2026-03-02 10:00"))
    errands.move(r, eid, "back", now=_t("2026-03-02 12:00"))
    x = A.month_all(r, "2026-03", eid, TODAY)[0]
    row = _row(x["rows"], "2026-03-02")
    assert (row["errand"], row["hours"]) == (120, 6.0)
    assert x["s"]["errand_min"] == 120


# ------------------------------------------------------------------ الحالات العادية بلا تغيير
def test_normal_day_shift_month_unchanged():
    r = _repo(); r.add_shift("ص")                         # 08:00–16:00، سماح 10، عطلة الجمعة والسبت
    eid = r.add_employee(code="3", name_ar="هدى", salary_type="hourly", hourly_rate=10)
    r.add_punches(1, [("3", "2026-03-01 08:00:00", 0, 0), ("3", "2026-03-01 16:00:00", 0, 1),
                      ("3", "2026-03-02 08:25:00", 0, 0), ("3", "2026-03-02 17:00:00", 0, 1),
                      ("3", "2026-03-03 07:50:00", 0, 0), ("3", "2026-03-03 15:30:00", 0, 1),
                      ("3", "2026-03-04 09:00:00", 0, 0)])
    x = A.month_all(r, "2026-03", eid, date(2026, 3, 5))[0]
    assert _brief(_row(x["rows"], "2026-03-01")) == ("08:00", "16:00", 8.0, "present", 0, 0, 0)
    assert _brief(_row(x["rows"], "2026-03-02")) == ("08:25", "17:00", 8.58, "late", 25, 0, 0)
    assert _row(x["rows"], "2026-03-02")["ot"] == 1.0
    assert _brief(_row(x["rows"], "2026-03-03")) == ("07:50", "15:30", 7.67, "present", 0, 30, 0)
    assert _row(x["rows"], "2026-03-04")["kind"] == "incomplete"
    s = x["s"]
    assert (s["present"], s["late_days"], s["late_min"], s["early_min"], s["hours"], s["ot"], s["incomplete"]) == (3, 1, 25, 30, 24.25, 1.0, 1)
    assert x["pay"]["gross"] == 232.5 and x["pay"]["ot_pay"] == 15.0


# ------------------------------------------------------------------ L5: التقارير = كشف الرواتب
def _roster_case():
    r = _repo(); day_id = r.add_shift("صباحي", weekend=""); mid_id = r.add_shift("مسائي", "12:00", "20:00", weekend="")
    night_id = r.add_shift("ليلي", "22:00", "06:00", weekend="")
    eid = r.add_employee(code="4", name_ar="كريم", shift_id=day_id, salary_type="hourly", hourly_rate=10)
    r.save_roster([(eid, "2026-03-09", mid_id), (eid, "2026-03-13", night_id)])
    r.add_punches(1, [("4", "2026-03-08 08:00:00", 0, 0), ("4", "2026-03-08 16:00:00", 0, 1),
                      ("4", "2026-03-09 11:58:00", 0, 0), ("4", "2026-03-09 20:02:00", 0, 1),
                      ("4", "2026-03-13 21:55:00", 0, 0), ("4", "2026-03-14 02:00:00", 0, 4), ("4", "2026-03-14 02:30:00", 0, 5),
                      ("4", "2026-03-14 06:05:00", 0, 1)])
    return r, eid


def test_attendance_report_matches_payroll_with_roster():
    r, eid = _roster_case(); a, b = date(2026, 3, 7), date(2026, 3, 13)
    pay = A.month_all(r, "2026-03", eid, TODAY, d_from=a, d_to=b)[0]
    rep = attreport.build(r, "summary", [eid], a, b)
    row = rep["rows"][0]
    s = pay["s"]
    assert row[2:9] == (s["present"], s["absent"], s["late_days"], s["late_min"], s["early_min"], round(s["hours"], 2), round(s["ot"], 2))
    assert s["late_min"] == 0 and s["present"] == 3                    # 12:00 بالجدول الذكي ليس تأخيراً
    det = attreport.build(r, "detail", [eid], a, b)["rows"]
    night = next(x for x in det if x[0] == "2026-03-13")
    assert (night[3], night[4], night[5]) == ("21:55", "06:05", 7.67)  # إذن بعد منتصف الليل مخصوم


def test_week_pay_matches_payroll_with_roster_and_last_night():
    r, eid = _roster_case(); start = hrx.week_start(date(2026, 3, 10))
    assert start == date(2026, 3, 7)
    w = hrx.week_pay(r, r.employee(eid), start, TODAY)
    pay = A.month_all(r, "2026-03", eid, TODAY, d_from=start, d_to=date(2026, 3, 13))[0]
    assert [_brief(x) for x in w["rows"]] == [_brief(x) for x in pay["rows"]]
    assert w["s"] == pay["s"]
    fri = _row(w["rows"], "2026-03-13")                               # خروج الجمعة الليلية صباح السبت يُحتسب
    assert (fri["first"], fri["last"], fri["hours"], fri["errand"]) == ("21:55", "06:05", 7.67, 30)


def test_reports_unchanged_for_plain_day_shift():
    r = _repo(); r.add_shift("ص")
    eid = r.add_employee(code="1", name_ar="أسامة", salary_type="hourly", hourly_rate=10)
    r.add_punches(1, [("1", "2026-03-08 08:20:00", 0, 0), ("1", "2026-03-08 16:00:00", 0, 1),
                      ("1", "2026-03-09 08:00:00", 0, 0), ("1", "2026-03-09 15:00:00", 0, 1)])
    a, b = date(2026, 3, 7), date(2026, 3, 13)
    row = attreport.build(r, "summary", [eid], a, b)["rows"][0]
    assert row[2:10] == (2, 3, 1, 20, 60, 14.67, 0, 0)               # 7/3 السبت و13/3 الجمعة عطلة
    w = hrx.week_pay(r, r.employee(eid), a, TODAY)
    assert (w["s"]["present"], w["s"]["absent"], w["s"]["late_min"], w["s"]["hours"]) == (2, 3, 20, 14.67)
    assert w["pay"]["gross"] == 146.7
