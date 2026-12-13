"""قياس الأداء على قاعدة كبيرة أنشأتها tools/perf_seed.py (أداة تطوير، ليست جزءاً من البرنامج المثبَّت).

    QT_QPA_PLATFORM=offscreen python tools/perf_bench.py /tmp/perf/big36.db [section ...]

لكل قياس: الزمن (ms) وعدد رحلات قاعدة البيانات (q/x/insert/many). على SQL Server عبر شبكة محلية كل رحلة ≈ 1–3 ms
إضافية، فعمود «rt» يعطي تقديراً لما يضيفه ذلك (×2ms).
ملاحظة: يعمل على نسخة مؤقتة من القاعدة (لا يعدّل الملف الأصلي).
"""
import os, shutil, sys, tempfile, time
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

KEY = bytes(range(32))
COUNT = {"n": 0}


def _instrument():
    from zkdesk import sqlsrv
    for name in ("q", "x", "many", "insert"):
        orig = getattr(sqlsrv.Db, name)

        def wrap(self, *a, _o=orig, **k):
            # قراءة إعداد cfg_* على SQL Server تأتي من ذاكرة Repo.setting (استعلام واحد كل 15 ث) — لا تُحسب رحلة
            if not (a and a[0] == "SELECT v FROM meta WHERE k=?" and len(a) > 1 and str(a[1][0]).startswith("cfg_")):
                COUNT["n"] += 1
            return _o(self, *a, **k)
        setattr(sqlsrv.Db, name, wrap)


RESULTS = []


def measure(label, fn, reps=1):
    best, out, n = None, None, 0
    for _ in range(reps):
        c0 = COUNT["n"]; t = time.perf_counter()
        out = fn()
        dt = (time.perf_counter() - t) * 1000
        n = COUNT["n"] - c0
        best = dt if best is None else min(best, dt)
    RESULTS.append((label, best, n))
    print("%-58s %10.1f ms  %6d rt  (~+%d ms on LAN)" % (label, best, n, n * 2), flush=True)
    return out


def open_repo(path):
    from zkdesk import schema
    from zkdesk.repo import Repo
    from zkdesk.sqlsrv import Db
    db = Db.sqlite(path)
    return db, Repo(db, KEY)


def sec_data(path):
    from zkdesk import schema, attendance as A, errands, health, dashdata, zkdevice
    from zkdesk.gui import app as gui_app_mod  # noqa: F401  (يحمّل _loading_steps)
    db, r = open_repo(path)
    measure("schema.create (startup, first run after update)", lambda: schema.create(db))
    measure("schema.create (startup, steady state)", lambda: schema.create(db), 2)
    measure("repo.employees() first (decrypt)", lambda: r.employees())
    measure("repo.employees() again (cache)", lambda: r.employees(), 3)
    measure("repo.employees_unscoped(False)", lambda: r.employees_unscoped(False), 3)
    from zkdesk.gui.app import _loading_steps
    for name, fn in _loading_steps(r):
        measure("loading step: %s" % name, fn)
    month = date.today().strftime("%Y-%m")
    eid = r.employees()[10]["id"]
    measure("errands.private_map", lambda: errands.private_map(r), 2)
    measure("attendance.month_all(all, current month)", lambda: A.month_all(r, month), 2)
    measure("attendance.month_all(one employee)", lambda: A.month_all(r, month, eid), 3)
    today = date.today()
    measure("attendance.month_all(day range: dashboard)", lambda: A.month_all(r, month, today=today, d_from=today, d_to=today), 2)
    y = today.year
    measure("year: 12 x month_all(all)", lambda: [A.month_all(r, "%04d-%02d" % (y - 1, k)) for k in range(1, 13)])
    measure("year: 12 x month_all(one emp)", lambda: [A.month_all(r, "%04d-%02d" % (y - 1, k), eid) for k in range(1, 13)])
    from zkdesk import homefeed
    measure("dashdata.today_summary (home tiles)", lambda: dashdata.today_summary(r), 2)
    measure("homefeed.collect (home cards)", lambda: homefeed.collect(r), 2)
    measure("repo.audit_list(300)", lambda: r.audit_list(300), 3)
    measure("repo.recent_punches(12)", lambda: r.recent_punches(12), 3)
    measure("repo.primary_devices(90)", lambda: r.primary_devices(90))
    measure("repo.primary_methods(90)", lambda: r.primary_methods(90))
    measure("repo.leave_map()", lambda: r.leave_map(), 2)
    measure("repo.loan_remaining x 500", lambda: [r.loan_remaining(e["id"], month) for e in r.employees()])
    measure("health.table_sizes", lambda: health.table_sizes(db), 2)
    measure("health.missing_indexes", lambda: health.missing_indexes(db))
    # السحب من الجهاز: تفريغ 100 ألف سجل، معظمها موجود (الجهاز يرجع كل ذاكرته في كل سحب)
    dev = r.devices()[0]
    rows = [(x["code"], x["ts"], 1, 0) for x in db.q("SELECT code, ts FROM punches WHERE device_id=? ORDER BY ts DESC LIMIT 100000", (dev["id"],))]
    rows[:200] = [(str(1 + i % 50), (datetime.now() + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S"), 1, 0) for i in range(200)]
    measure("repo.add_punches(100k, 200 new)", lambda: r.add_punches(dev["id"], rows))
    measure("repo.add_punches(100k, 0 new)", lambda: r.add_punches(dev["id"], rows))

    class U:
        def __init__(self, e):
            self.user_id, self.name, self.card, self.uid = e["code"], e["name_ar"], 0, e["device_uid"]
    users = [U(e) for e in r.employees_unscoped(False)]
    measure("zkdevice.upsert_users(500 unchanged)", lambda: zkdevice.upsert_users(r, users))
    measure("zkdevice.store_punches(100k, 0 new)", lambda: zkdevice.store_punches(r, dev, rows))
    measure("zkdevice.ensure_from_punches(100k)", lambda: zkdevice.ensure_from_punches(r, rows))
    db.close()


def sec_payroll(path):
    from PySide6.QtWidgets import QApplication
    qa = QApplication.instance() or QApplication([])
    from zkdesk import attendance as A, export, bankfile, schema
    from zkdesk.gui import pages, pdf
    db, r = open_repo(path); schema.create(db)
    pages._ACTIVE_REPO = r
    month = (date.today().replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    res = measure("payroll: month_all(all, last month)", lambda: A.month_all(r, month))
    rows = [(x["emp"]["code"], x["emp"]["name"], x["s"]["hours"], x["pay"]["gross"], x["pay"]["net"]) for x in res]
    tmp = tempfile.mkdtemp()
    measure("payroll: export xlsx (500 rows)", lambda: export.to_xlsx(os.path.join(tmp, "p.xlsx"), ["c", "n", "h", "g", "net"], rows))
    measure("payroll: save_payroll PDF", lambda: pages.save_payroll(os.path.join(tmp, "p.pdf"), month, res))
    measure("payroll: slips_bulk_html (500 slips, first time)", lambda: pages.slips_bulk_html(month, res, "x", r))
    measure("payroll: slips_bulk_html (500 slips, again)", lambda: pages.slips_bulk_html(month, res, "x", r))
    html = pages.slips_bulk_html(month, res[:50], "x", r)
    measure("payroll: pdf.write 50 slips", lambda: pdf.write(os.path.join(tmp, "s.pdf"), html))
    shutil.rmtree(tmp, ignore_errors=True)
    db.close()


def sec_gui(path):
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import app as gui, pages, theme
    pages.SYNC = True
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    db, r = open_repo(path)
    from zkdesk import schema
    measure("schema.create (startup, first run after update)", lambda: schema.create(db))
    if not db.one("SELECT id FROM users"):
        r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")

    class Lic:
        info = {"features": ["hr", "payroll", "devices"], "name": "x", "exp": None}
        def limits(self): return (100000, 50)
        def has(self, f): return True
        def status(self): return True, ""
    user = {"id": 1, "username": "admin", "full_name": "مدير", "role": "admin", "perms": "*"}
    w = measure("MainWindow() construct", lambda: gui.MainWindow(r, Lic(), user))
    measure("MainWindow show (center_main)", lambda: (gui.center_main(w), qa.processEvents()))
    measure("_refresh_status(wait)", lambda: w._refresh_status(wait=True) if "wait" in gui.MainWindow._refresh_status.__code__.co_varnames else w._refresh_status())
    keys = [k for k in ("home", "employees", "departments", "attendance", "monthly", "payroll", "devices", "leaves", "loans", "reports", "punchlog",
                        "live", "settings", "audit", "health", "analytics") if k in w.pages.keys()]
    for k in list(w.pages.keys()):
        if k not in keys:
            keys.append(k)
    for k in keys:
        try:
            measure("open page: %s" % k, lambda k=k: (w.open(k), qa.processEvents()))
        except Exception as ex:
            print("page %s failed: %r" % (k, ex))
    w._closing_restore = True; w.hide(); w.deleteLater()


def main():
    path = sys.argv[1]
    secs = sys.argv[2:] or ["data", "payroll", "gui"]
    tmpd = tempfile.mkdtemp(prefix="perfbench")
    work = os.path.join(tmpd, "w.db"); shutil.copy(path, work)
    os.environ.setdefault("ZK_DESK_DIR", tmpd)
    os.environ.setdefault("ZK_DATA_DIR", tmpd)
    _instrument()
    try:
        for s in secs:
            print("==== %s" % s)
            globals()["sec_" + s](work)
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


if __name__ == "__main__":
    main()
