"""100.29.2 — فحص الأداء: كل تسريع هنا يجب أن يعطي نفس النتيجة حرفياً، مع عدد رحلات أقل لقاعدة البيانات
(نقيس عدد الاستعلامات لا الزمن حتى لا تكون الاختبارات متقلّبة)."""
import hashlib, json, os, sys
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import attendance as A, errands, health, schema, zkdevice
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


class Spy:
    """يعدّ استعلامات Db (q/x/many/insert) ويحفظ نصوصها."""
    def __init__(self, monkeypatch):
        self.sql = []
        for name in ("q", "x", "many", "insert"):
            orig = getattr(Db, name)

            def wrap(db, *a, _o=orig, _n=name, **k):
                self.sql.append((_n, str(a[0]) if a else "", a[1] if len(a) > 1 else ()))
                return _o(db, *a, **k)
            monkeypatch.setattr(Db, name, wrap)

    def reset(self):
        self.sql.clear()

    def count(self, needle=""):
        return sum(1 for _, s, _ in self.sql if needle in s)


def mk(n_emp=6, month="2026-11"):
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    s1 = r.add_shift("صباحي", "08:00", "16:00"); s2 = r.add_shift("ليلي", "22:00", "06:00")
    r.add_department("الإدارة"); r.add_department("المستودع")
    for i in range(1, n_emp + 1):
        r.add_employee(code=str(i), name_ar="موظف %d" % i, shift_id=s2 if i == 2 else s1, dept_id=1 + i % 2,
                       salary_type="monthly" if i % 2 else "hourly", base_salary=3000 + i, hourly_rate=20, allowances=100)
    y, m = int(month[:4]), int(month[5:])
    d = date(y, m, 1)
    rows = []
    while d.month == m:
        if d.weekday() not in (4, 5):
            for i in range(1, n_emp + 1):
                ds = d.isoformat()
                if i == 2:                                     # وردية ليلية: الخروج صباح اليوم التالي
                    nx = (d + timedelta(days=1)).isoformat()
                    rows += [(str(i), ds + " 22:05:00", 1, 0), (str(i), nx + " 06:10:00", 1, 1)]
                else:
                    rows += [(str(i), ds + " 08:%02d:00" % (i * 3), 1, 0), (str(i), ds + " 16:30:00", 1, 1)]
        d += timedelta(days=1)
    # خروج/رجوع بإذن (4/5) — منها خروج بلا رجوع في الشهر السابق (يبقى مفتوحاً) — يجب أن يبقى السلوك كما هو
    rows += [("1", "%s-03 11:00:00" % month, 1, 4), ("1", "%s-03 12:00:00" % month, 1, 5),
             ("3", "%04d-%02d-28 10:00:00" % (y if m > 1 else y - 1, m - 1 if m > 1 else 12), 1, 4),
             ("3", "%s-04 10:00:00" % month, 1, 4), ("3", "%s-04 10:30:00" % month, 1, 5)]
    r.add_punches(1, rows)
    r.add_leave(1, "annual", "%s-10" % month, "%s-11" % month, status="approved")
    r.add_loan(1, 1000, 100, "%04d-%02d" % (y, max(1, m - 2)))
    r.add_adjustment(min(3, n_emp), month, "bonus", 50)
    return r


# ------------------------------------------------------------------ الفهرس الجديد لخصم الإذن/الاستراحة
def test_punch_kind_index_created_and_used():
    r = mk(2)
    assert ("ix_punch_kind", "punches", "punch, source") in health.INDEXES
    assert health.missing_indexes(r.db) == []
    plan = " ".join(str(x) for x in r.db.raw.execute("EXPLAIN QUERY PLAN SELECT code,ts,punch FROM punches WHERE punch IN (4,5) ORDER BY ts").fetchall())
    assert "ix_punch_kind" in plan
    plan = " ".join(str(x) for x in r.db.raw.execute("EXPLAIN QUERY PLAN SELECT code,ts,punch FROM punches WHERE punch IN (2,3) "
                                                    "AND source IN ('mobile','mobile-offline') ORDER BY ts").fetchall())
    assert "ix_punch_kind" in plan
    old = schema.stamp()                                     # بصمة الشكل تتغيّر → أجهزة SQL Server تنشئ الفهرس مرة واحدة
    assert len(old) == 16


def test_errands_parse_matches_strptime():
    for s in ("2026-12-01 08:00:00", "2026-02-30 08:00:00", "2026-12-01 24:00:00", "2026-12-01T08:00:00", "2026-12-01 08:00:6x",
              "٢٠٢٦-12-01 08:00:00", "2026-12-01 23:59:59", "0000-01-01 00:00:00"):
        def f(fn):
            try:
                return fn(s)
            except ValueError:
                return "ValueError"
        assert f(errands._parse_ts) == f(lambda v: datetime.strptime(v, "%Y-%m-%d %H:%M:%S")), s


def test_private_map_same_result_without_decrypting_employees(monkeypatch):
    r = mk(4)
    r.add_punches(0, [("2", "2026-11-05 12:00:00", 0, 2), ("2", "2026-11-05 12:45:00", 0, 3)], "mobile")
    from zkdesk import appctl
    monkeypatch.setattr(appctl, "cfg", lambda repo: {"break_paid": 0, "break_over_late": 0, "break_count": 1, "break_min": 30})
    called = []
    monkeypatch.setattr(Repo, "employees_unscoped", lambda self, active_only=True: called.append(1) or [])
    m = errands.private_map(r)
    ids = {e["code"]: e["id"] for e in r.db.q("SELECT id, code FROM employees")}
    assert not called                                         # لا فك تشفير لكل الموظفين بصورهم
    assert m[ids["1"]]["2026-11-03"] == [(datetime(2026, 11, 3, 11), datetime(2026, 11, 3, 12))]
    # الإقران لكل يوم على حدة: خروج بلا رجوع يُقفل نهاية يومه، ولا يبتلع إذن يوم لاحق
    assert m[ids["3"]]["2026-10-28"] == [(datetime(2026, 10, 28, 10), datetime(2026, 10, 28, 23, 59, 59))]
    assert m[ids["3"]]["2026-11-04"] == [(datetime(2026, 11, 4, 10), datetime(2026, 11, 4, 10, 30))]
    assert m[ids["2"]]["2026-11-05"] == [(datetime(2026, 11, 5, 12), datetime(2026, 11, 5, 12, 45))]


# ------------------------------------------------------------------ month_all
def _strip(res):
    return [(x["emp"]["id"], x["rows"], x["s"], x["pay"], x["x"], x["shift"]) for x in res]


def test_month_all_one_employee_matches_full_and_reads_only_his_punches(monkeypatch):
    r = mk(6)
    today = date(2026, 12, 13)
    full = {x["emp"]["id"]: x for x in A.month_all(r, "2026-11", today=today)}
    spy = Spy(monkeypatch)
    for eid in full:
        spy.reset()
        one = A.month_all(r, "2026-11", eid, today=today)
        assert _strip(one) == _strip([full[eid]])
        pq = [p for n, s, p in spy.sql if "FROM punches WHERE" in s and "punch IN" not in s]
        assert len(pq) == 1 and "code=?" in [s for n, s, p in spy.sql if "FROM punches WHERE" in s and "punch IN" not in s][0]
    assert A.month_all(r, "2026-11", 99999, today=today) == []


def test_month_all_custom_range_same_rows_and_bounded_fetch(monkeypatch):
    r = mk(5)
    today = date(2026, 12, 13)
    full = {x["emp"]["id"]: x for x in A.month_all(r, "2026-11", today=today)}
    a, b = date(2026, 11, 9), date(2026, 11, 12)
    seen = []
    orig = Repo.punches
    monkeypatch.setattr(Repo, "punches", lambda self, s, e: seen.append((s, e)) or orig(self, s, e))
    part = A.month_all(r, "2026-11", today=today, d_from=a, d_to=b)
    assert seen == [("2026-11-08 22:00:00", "2026-11-13 12:00:00")]   # المدى + 12 ساعة لليلة آخر يوم، و101.1: من 22:00 ليلة أول يوم
    for x in part:
        want = [row for row in full[x["emp"]["id"]]["rows"] if a.isoformat() <= row["date"] <= b.isoformat()]
        assert x["rows"] == want
    one = A.month_all(r, "2026-11", 2, today=today, d_from=a, d_to=b)           # الليلي: خروج 13 نوفمبر صباحاً محسوب لـ 12
    assert one[0]["rows"][-1]["last"] == "06:10" and _strip(one) == _strip([x for x in part if x["emp"]["id"] == 2])


def test_month_all_ctx_same_results_fewer_queries(monkeypatch):
    r = mk(5)
    today = date(2026, 12, 13)
    months = ["2026-09", "2026-10", "2026-11"]
    plain = [_strip(A.month_all(r, m, today=today)) for m in months]
    spy = Spy(monkeypatch)
    ctx = {}
    shared = [_strip(A.month_all(r, m, today=today, ctx=ctx)) for m in months]
    assert shared == plain
    # 100.30.1: خصم الإذن يُقرأ لنافذة كل شهر فقط (استعلام صغير لكل شهر بدل كل التاريخ مرة) — الباقي مرة واحدة
    assert spy.count("punch IN (4,5)") == len(months) and spy.count("FROM employees ORDER BY") == 1 and spy.count("FROM loans") == 1
    res = A.month_all(r, "2026-11", today=today, ctx=ctx)
    res[0]["emp"]["name"] = "تغيير"                                            # نسخة لكل شهر: لا تسرّب بين الأشهر
    assert A.month_all(r, "2026-11", today=today, ctx=ctx)[0]["emp"]["name"] != "تغيير"


def test_liveboard_and_analytics_still_work():
    from zkdesk import analytics, liveboard
    r = mk(4, date.today().strftime("%Y-%m"))
    items = liveboard.snapshot(r, period="week")
    assert len(items) == 4 and all("state" in i for i in items)
    out = analytics.build(r, months_back=2)
    assert "risk" in out and len(out["history"]) == 2


# ------------------------------------------------------------------ سجل التدقيق
def test_audit_list_limit_in_query(monkeypatch):
    r = mk(1)
    for i in range(30):
        r.audit("admin", "عملية %d" % i)
    full = r.db.q("SELECT ts,usr,what FROM audit ORDER BY id DESC")
    spy = Spy(monkeypatch)
    assert r.audit_list(7) == full[:7] and r.audit_list() == full[:300] and r.audit_list(0) == []
    assert all("LIMIT" in s for _, s, _ in spy.sql)


# ------------------------------------------------------------------ السحب من جهاز البصمة
class U:
    def __init__(self, code, name, uid, card=0):
        self.user_id, self.name, self.uid, self.card = code, name, uid, card


def test_upsert_users_skips_unchanged_rows(monkeypatch):
    r = mk(5)
    emps = r.employees_unscoped(False)
    users = [U(e["code"], e["name_ar"], e["device_uid"]) for e in emps]
    spy = Spy(monkeypatch)
    assert zkdevice.upsert_users(r, users) == (0, 5, 0)                        # نفس العدّاد كما كان
    assert spy.count("UPDATE employees") == 0
    spy.reset()
    users[1] = U(users[1].user_id, "", 77, 1234)                              # تغيّر رقم البصمة والبطاقة فقط
    assert zkdevice.upsert_users(r, users) == (0, 5, 0)
    assert spy.count("UPDATE employees") == 1
    e = r.employee(emps[1]["id"])
    assert e["device_uid"] == 77 and e["card_no"] == "1234" and e["name_ar"] == emps[1]["name_ar"]
    # نفس الرقم مكرر بقائمة الجهاز بقيمتين: الأخيرة تفوز كما في السابق
    users += [U(users[2].user_id, "", 500), U(users[2].user_id, "", emps[2]["device_uid"])]
    zkdevice.upsert_users(r, users)
    assert r.employee(emps[2]["id"])["device_uid"] == emps[2]["device_uid"]


def test_add_punches_dedup_unchanged():
    r = mk(2)
    n0 = r.db.one("SELECT COUNT(*) AS n FROM punches")["n"]
    dump = [(x["code"], x["ts"], 1, 0) for x in r.db.q("SELECT code, ts FROM punches WHERE device_id=1")]
    assert r.add_punches(1, dump) == 0
    assert r.add_punches(1, dump + [("1", "2026-12-01 08:00:00", 1, 0), ("1", "2026-12-01 08:00:00", 1, 0)]) == 1
    assert r.db.one("SELECT COUNT(*) AS n FROM punches")["n"] == n0 + 1


# ------------------------------------------------------------------ كشف الرواتب والقسائم
def test_payroll_pdf_departments_read_once(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import pages
    r = mk(8); pages._ACTIVE_REPO = r
    res = A.month_all(r, "2026-11", today=date(2026, 12, 13))
    pages._DEPT_MEMO[0] = None
    spy = Spy(monkeypatch)
    html = pages.payroll_html("2026-11", res) if hasattr(pages, "payroll_html") else None
    assert spy.count("FROM departments") <= 1
    if html is not None:
        assert "الإدارة" in html and "المستودع" in html


def test_slips_bulk_same_output_and_registry_written_once(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import pages
    r1, r2 = mk(6), mk(6)
    for r in (r1, r2):
        r.set_setting("slip_secret", "abc")
        r.add_leave(3, "annual", "2026-03-01", "2026-03-04", status="approved")
    today = date(2026, 12, 13)
    res1 = A.month_all(r1, "2026-11", today=today); res2 = A.month_all(r2, "2026-11", today=today)
    # المرجع: القسيمة الفردية بالطريقة القديمة (slip_extra بلا pre: صافي الشهر الماضي والسلف والإجازات لكل موظف، وكتابة السجل لكل قسيمة)
    pages._ACTIVE_REPO = r1
    ref = [pages.slip_html("2026-11", x, "co", pages.slip_extra(r1, "2026-11", x)) for x in res1]
    pages._ACTIVE_REPO = r2; pages._DEPT_MEMO[0] = None
    spy = Spy(monkeypatch)
    bulk = pages.slips_bulk_html("2026-11", res2, "co", r2)
    assert sum(1 for n, q, _ in spy.sql if (n == "insert" and q == "meta") or "UPDATE meta" in q) == 1          # سجل رموز التحقق يُحفظ مرة واحدة
    assert spy.count("FROM loans") <= 2 and spy.count("FROM leaves") <= 2 and spy.count("FROM departments") <= 1
    for h in ref:
        body = h[h.index(">", h.index("<body")) + 1:h.rindex("</body>")]
        assert body in bulk
    assert json.loads(r1.setting("slip_codes")) .keys() == json.loads(r2.setting("slip_codes")).keys()
    assert pages.verify_slip(r2, list(json.loads(r2.setting("slip_codes")))[0])


def test_loan_and_leave_batch_helpers_match():
    r = mk(4)
    r.add_leave(2, "annual", "2026-02-01", "2026-02-03", status="approved")
    used = r.annual_used_map(2026)
    loans = r.loans()
    for e in r.employees():
        ent, u, left = r.annual_balance(e["id"], 2026)
        assert used.get(e["id"], 0) == u
        assert r.loan_remaining(e["id"], "2026-12", loans=loans) == r.loan_remaining(e["id"], "2026-12")


# ------------------------------------------------------------------ صور الموظفين على SQL Server (محاكاة بـ SQLite)
def _fake_mssql(r):
    """نفس Repo لكن يتصرف كأنه على SQL Server 2016+: بصمة الصورة بدالة مسجّلة على SQLite."""
    def phash(s):
        if s is None:
            return None
        b = s.encode("utf-16-le")
        return "%d:%s" % (len(b), hashlib.md5(b).hexdigest().upper())
    r.db.raw.create_function("PHASH", 1, phash)
    r._photo_hash_sql = lambda c: "PHASH([%s])" % c
    r._emp_columns = lambda: [x["name"] for x in r.db.q("PRAGMA table_info(employees)")]
    r.__dict__["_photo_ok"] = True
    r.db.kind = "mssql"


def test_mssql_photos_sent_once_same_rows(monkeypatch):
    r = mk(5)
    pics = {1: "QUJD" * 5000, 3: "WFla" * 6000}
    for eid, b64 in pics.items():
        r.db.x("UPDATE employees SET photo_b64=?, id_photo_b64=? WHERE id=?", (b64, b64[::-1], eid))
    plain_all = r.db.q("SELECT * FROM employees WHERE active=1 ORDER BY code")
    plain_one = r.db.q("SELECT * FROM employees WHERE id=?", (3,))
    _fake_mssql(r)
    spy = Spy(monkeypatch)
    assert r._emp_rows(" WHERE active=1", (), " ORDER BY code") == plain_all     # نفس الأعمدة بنفس الترتيب ونفس القيم
    assert [list(x) for x in r._emp_rows(" WHERE active=1", (), " ORDER BY code")] == [list(x) for x in plain_all]
    assert r._emp_rows(" WHERE id=?", (3,)) == plain_one
    first = spy.count("photo_b64")
    spy.reset()
    emps = r.employees()
    assert spy.count("SELECT id, PHASH") == 0                                   # المرة الثانية: لا نقل للصور أبداً
    assert next(e for e in emps if e["id"] == 1)["photo_b64"] == pics[1] and first >= 1
    assert r.employee(3)["id_photo_b64"] == pics[3][::-1]
    r.db.kind = "sqlite"; r.db.x("UPDATE employees SET photo_b64=? WHERE id=?", ("TkVX" * 10, 1)); r.db.kind = "mssql"
    assert r.employee(1)["photo_b64"] == "TkVX" * 10                            # تغيير الصورة يظهر فوراً (بصمة جديدة)


def test_mssql_photo_fallback_when_hash_unavailable(monkeypatch):
    r = mk(3)
    r.db.x("UPDATE employees SET photo_b64='QUJD' WHERE id=2")
    want = r.employees()
    r.db.kind = "mssql"
    r._emp_columns = lambda: [x["name"] for x in r.db.q("PRAGMA table_info(employees)")]
    r.__dict__["_photo_ok"] = True                                             # HASHBYTES غير موجودة على SQLite → يرجع للطريقة القديمة
    assert r.employees() == want and r.__dict__["_photo_ok"] is False
    r2 = mk(2); r2.db.kind = "mssql"
    assert r2._photo_hash_ok() is False                                        # @@MICROSOFTVERSION غير متاح → الطريقة القديمة
