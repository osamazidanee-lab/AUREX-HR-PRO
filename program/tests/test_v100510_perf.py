"""100.51.0: الصيانة والأداء — مسجّل العمليات البطيئة، الأرشفة التلقائية، وكشوف الأشهر المؤرشفة بلا «إرجاع الأرشيف»."""
import os, sys
from datetime import date, datetime
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import errands, health, netwatch, perf, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def _repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


def _on(monkeypatch, tmp_path):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    monkeypatch.setattr(perf, "_enabled", True)


# ------------------------------------------------------------------ مسجّل العمليات البطيئة
def test_record_only_above_limit_and_summary(monkeypatch, tmp_path):
    _on(monkeypatch, tmp_path)
    assert not perf.record("q", "SELECT 1", 20, gui=True)                    # تحت الحد
    assert perf.record("q", "SELECT * FROM punches WHERE code IN (?,?,?) AND id=55", 400, gui=True, where="pages.x:1")
    assert perf.record("q", "SELECT * FROM punches WHERE code IN (?,?) AND id=7", 600, gui=True, where="pages.x:1")
    assert not perf.record("q", "SELECT 2", 900, gui=False)                  # الخلفية حدها أعلى
    assert perf.record("page", "payroll", 800, gui=True, where="فتح صفحة: payroll")
    s = perf.summary(7)
    top = s[0]
    assert top["n"] == 2 and top["max"] == 600 and top["what"] == "SELECT * FROM punches WHERE code IN (…) AND id=N"
    assert os.path.exists(perf.path())
    st, det = perf.health_item()
    assert st == "ok" and "3 عملية" in det
    assert "pages.x:1" in perf.report_line()
    perf.clear()
    assert perf.summary(7) == [] and "لا توجد" in perf.report_line()


def test_db_layer_logs_slow_queries_with_caller(monkeypatch, tmp_path):
    _on(monkeypatch, tmp_path)
    from zkdesk import sqlsrv
    r = _repo()
    clock = iter([0.0, 0.9] * 50)                                           # كل استعلام «بياخد» 900 ms
    monkeypatch.setattr(sqlsrv.time, "perf_counter", lambda: next(clock))
    r.db.q("SELECT 1 AS x")
    rows = perf.load(1)
    assert rows and rows[-1]["ms"] == 900.0 and rows[-1]["ui"] == 1
    assert "test_v100510_perf" not in rows[-1]["w"]                           # بس أماكن البرنامج نفسه


def test_log_rotates_and_never_raises(monkeypatch, tmp_path):
    _on(monkeypatch, tmp_path)
    monkeypatch.setattr(perf, "MAX_BYTES", 300)
    for i in range(20):
        perf.record("q", "SELECT %d" % i, 5000, gui=False, where="w")
    assert os.path.exists(perf.path() + ".1") and os.path.getsize(perf.path()) < 1000
    monkeypatch.setenv("ZK_DESK_DIR", "/proc/no/such/dir")
    assert perf.record("q", "x", 5000, gui=False, where="w") is True      # فشل الكتابة ما بيوقع البرنامج


def test_startup_times_and_health_items(monkeypatch, tmp_path):
    _on(monkeypatch, tmp_path)
    r = _repo()
    assert perf.startup_item(r) is None
    for s in (5, 5.2, 4.8, 5.1):
        perf.note_startup(r, s)
    assert perf.startup_item(r)[0] == "ok"
    perf.note_startup(r, 14)
    st, det = perf.startup_item(r)
    assert st == "warn" and "14.0" in det
    res = {x["key"]: x for x in health.run(r, probe=lambda ip, port: None)}
    assert res["startup"]["status"] == "warn" and "slow_ops" in res


# ------------------------------------------------------------------ الأرشفة
def _punch_data(r):
    r.add_department("الإدارة"); sid = r.add_shift("صباحية")
    r.add_employee(code="1", name_ar="أحمد", base_salary=3000, salary_type="monthly", dept_id=1, shift_id=sid)
    r.add_punches(0, [("1", "2023-03-05 08:00:00", 0, 0), ("1", "2023-03-05 16:00:00", 0, 0),
                      ("1", "2023-03-06 08:00:00", 0, 4), ("1", "2023-03-06 09:00:00", 0, 5),
                      ("1", "2026-11-05 08:00:00", 0, 0)], "manual")


def test_archived_months_still_readable():
    r = _repo(); _punch_data(r)
    before = (r.punches("2023-03-01 00:00:00", "2023-04-01 00:00:00"), r.punches_of("1", "2023-03-01 00:00:00", "2023-04-01 00:00:00"),
              len(r.punch_log("2023-03-01 00:00:00", "2023-04-01 00:00:00")),
              errands.private_map(r, date(2023, 3, 1), date(2023, 3, 31)))
    assert health.archive_punches(r.db, "2024-01-01") == 4
    r.__dict__.pop("_cfg", None)
    assert r.db.one("SELECT COUNT(*) AS n FROM punches")["n"] == 1
    after = (r.punches("2023-03-01 00:00:00", "2023-04-01 00:00:00"), r.punches_of("1", "2023-03-01 00:00:00", "2023-04-01 00:00:00"),
             len(r.punch_log("2023-03-01 00:00:00", "2023-04-01 00:00:00")),
             errands.private_map(r, date(2023, 3, 1), date(2023, 3, 31)))
    assert after == before and len(after[0]) == 4
    assert r.punch_src("2026-11-01 00:00:00") == "punches"                  # الأشهر الحالية ما بتلمس الأرشيف
    assert "punches_archive" in r.punch_src("2023-03-01 00:00:00") and r.punch_src("2026-11-01", "p") == "punches p"


def test_auto_archive_monthly_and_setting():
    r = _repo(); _punch_data(r)
    assert health.archive_cut_for(date(2026, 12, 17), 24) == "2024-12-01"
    assert health.archive_cut_for(date(2026, 1, 3), 13) == "2024-12-01"
    now = datetime(2026, 12, 17, 2, 0)
    n, cut = health.auto_archive(r, now)
    assert (n, cut) == (4, "2024-12-01")
    assert health.auto_archive(r, now) is None                              # مرة بالشهر بس
    r.set_setting("auto_archive_months", "5")                               # أقل من الحد الأدنى ← 13
    assert health.archive_months(lambda k, d="": r.setting(k, d)) == health.MIN_ARCHIVE_MONTHS
    r.set_setting("auto_archive_months", "0")
    assert health.auto_archive(r, datetime(2027, 1, 2)) is None             # متوقفة
    assert len(r.punches("2023-01-01 00:00:00", "2024-01-01 00:00:00")) == 4


def test_nightly_reports_archive_and_slow_ops():
    r = _repo(); _punch_data(r)
    lines, text = netwatch.nightly(r, now=datetime(2026, 12, 17, 2, 0), checkdb_fn=lambda d, deep: (True, ""))
    assert any("الأرشفة التلقائية" in x and "4" in x for x in lines)
    assert any("العمليات البطيئة" in x for x in lines)


def test_version_and_notes():
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    from zkdesk.gui import app
    from zkdesk import verinfo
    assert tuple(int(x) for x in app.VERSION.split(".")) >= (101, 0, 0)          # 101.0.1: من الإصدار 5.0 فما بعد
    notes = open(os.path.join(root, "RELEASE_NOTES.txt"), encoding="utf-8").read()
    assert notes.startswith("إصدار %s (%s)" % (verinfo.full(app.VERSION), app.VERSION)) and "دليل الاستخدام" in notes and "—" not in notes
    assert '#define AppVer "%s"' % app.VERSION in open(os.path.join(root, "installer_desktop.iss"), encoding="utf-8").read()
