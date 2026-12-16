"""100.12.0: مركز الإعدادات والمظهر (يدوي/تلقائي ولوحات ألوان)، فحص النظام وإصلاحه، لوحة SQL Server بكود المالك،
وتحسينات القسائم والتقارير (صفحة واحدة، رمز تحقق، أرصدة، كشف رواتب بلا أعمدة فارغة، تقرير حضور مصوّر، قسائم جماعية)."""
import os, sys
from datetime import date, datetime, timedelta
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import attendance as A, health, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def _repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


def _data(r):
    r.add_department("الإدارة"); sid = r.add_shift("صباحية")
    e1 = r.add_employee(code="1", name_ar="أحمد", base_salary=3000, salary_type="monthly", dept_id=1, shift_id=sid)
    e2 = r.add_employee(code="2", name_ar="سارة", base_salary=3200, salary_type="monthly", dept_id=1, shift_id=sid)
    ps = []
    for d in range(1, 6):
        for c in ("1", "2"):
            ps += [(c, "2026-11-%02d 07:55:00" % d, 0, 0), (c, "2026-11-%02d 16:05:00" % d, 0, 0)]
    r.add_punches(0, ps, "manual")
    return e1, e2


# ------------------------------------------------------------------ فحص النظام
def test_health_run_and_repair_indexes():
    r = _repo(); _data(r)
    r.db.x("DROP INDEX IF EXISTS ix_audit_ts")
    assert any(n == "ix_audit_ts" for n, _, _ in health.missing_indexes(r.db))
    r.save_device(None, "مدخل", "10.0.0.5", 4370)
    res = health.run(r, probe=lambda ip, port: None, ui_lag_ms=20)
    keys = {x["key"]: x for x in res}
    assert keys["db_indexes"]["status"] == health.WARN and keys["db_indexes"]["fix"] == "indexes"
    assert keys["dev_10.0.0.5"]["status"] == health.BAD and keys["ui_lag"]["status"] == health.OK
    assert 0 <= health.score(res) < 100 and health.problems(res)
    out = dict(health.repair(r, ["indexes", "stats", "cache"]))
    assert "أُنشئ 1 فهرس" in out["إنشاء الفهارس الناقصة"] and not health.missing_indexes(r.db)
    assert any("أجهزة بصمة لا ترد" in a for a in health.quick_alerts(r, probe=lambda ip, port: None))


def test_health_archive_and_trim():
    r = _repo(); _data(r)
    n = health.archive_punches(r.db, "2026-11-03")
    assert n == 8 and r.db.one("SELECT COUNT(*) AS c FROM punches_archive")["c"] == 8
    r.db.insert("audit", {"ts": "2019-01-01 00:00:00", "usr": "x", "what": "قديم"})
    assert health.trim_audit(r.db) == 1


def test_health_thresholds_and_info():
    r = _repo(); r.set_setting("alert_latency_ms", "900")
    assert health.thresholds(lambda k, d="": r.setting(k, d))["alert_latency_ms"] == 900
    i = health.server_info(r.db)
    assert i["engine"].startswith("SQLite") and i["size_mb"] > 0 and i["limit_mb"] == 0


def test_health_telegram_alert_no_spam(monkeypatch):
    from zkdesk import tgreport
    r = _repo(); sent = []
    monkeypatch.setattr(tgreport, "conf", lambda repo: {"token": "t", "chat": "c"})
    monkeypatch.setattr(tgreport, "send", lambda tok, chat, text, opener=None: sent.append(text))
    now = datetime(2026, 12, 11, 10, 0)
    assert health.telegram_alert(r, ["قاعدة البيانات بطيئة"], now)
    assert not health.telegram_alert(r, ["قاعدة البيانات بطيئة"], now + timedelta(hours=1))
    assert health.telegram_alert(r, ["قاعدة البيانات بطيئة"], now + timedelta(hours=7)) and len(sent) == 2
    r.set_setting("alert_telegram", "0"); assert not health.telegram_alert(r, ["x"], now + timedelta(days=1))


# ------------------------------------------------------------------ كود المالك لإدارة SQL Server
def test_owner_sql_code():
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from zkapp import licformat as lf
    k = Ed25519PrivateKey.generate(); pub = k.public_key(); mid = "ABCD-EF01-2345"
    mid = lf.fmt_mid(lf.mid_bytes(mid))
    code = "[ZK-SQL]\n" + lf.make_sqlcode(k, mid, date(2026, 12, 11))
    assert lf.verify_sqlcode(code, pub, mid, date(2026, 12, 12)) == date(2026, 12, 12)
    with pytest.raises(lf.LicError):
        lf.verify_sqlcode(code, pub, mid, date(2026, 12, 13))          # انتهت الـ 48 ساعة
    other = lf.fmt_mid(lf.mid_bytes("FFFF-FFFF-FFFF"))
    with pytest.raises(lf.LicError):
        lf.verify_sqlcode(code, pub, other, date(2026, 12, 11))         # جهاز آخر
    with pytest.raises(lf.LicError):
        lf.verify_sqlcode(code, Ed25519PrivateKey.generate().public_key(), mid, date(2026, 12, 11))   # ليس من مدير المالك


def test_owner_until_uses_license(monkeypatch):
    pytest.importorskip("PySide6")
    from zkapp import license as lic
    from zkdesk.gui import syscenter
    r = _repo()
    assert syscenter.owner_until(r) is None
    r.set_setting(syscenter.OWNER_KEY, "code")
    monkeypatch.setattr(lic, "verify_sqlcode", lambda text, mid=None, today=None: (True, "ok", date(2026, 12, 12)))
    assert syscenter.owner_until(r) == date(2026, 12, 12)
    monkeypatch.setattr(lic, "verify_sqlcode", lambda text, mid=None, today=None: (False, "expired", None))
    assert syscenter.owner_until(r) is None


# ------------------------------------------------------------------ المظهر
def test_palettes_and_auto_mode():
    pytest.importorskip("PySide6")
    from zkdesk.gui import theme
    try:
        theme.set_palette("mint"); assert theme.PAL_KEY == "mint" and "#047857" in theme.royal("color:#2563EB")
        theme.set_palette("custom", ("#336699", "#CC8800", None)); assert theme.PAL[1] == "#336699" and theme.PAL[2] == "#CC8800"
        theme.set_palette("nope"); assert theme.PAL_KEY == "royal" and theme.royal("#2563EB") == "#1B2A5E"
        s = {"theme_mode": "time", "night_from": "18", "night_to": "6"}
        get = lambda k, d="": s.get(k, d)
        assert theme.want_dark(get, datetime(2026, 1, 1, 22)) and not theme.want_dark(get, datetime(2026, 1, 1, 12))
        s.update(theme_mode="manual", dark_mode="1"); assert theme.want_dark(get)
        assert theme.palette_from_settings(lambda k, d="": {"ui_palette": "custom", "ui_primary": "#111111"}.get(k, d))[1][0] == "#111111"
    finally:
        theme.set_palette("royal")


# ------------------------------------------------------------------ القسائم والتقارير
def test_slip_extras_code_and_verify():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import pages
    r = _repo(); e1, _ = _data(r); pages._ACTIVE_REPO = r
    r.add_loan(e1, 1000, 250, "2026-11", "")
    x = A.month_all(r, "2026-11", e1)[0]
    ex = pages.slip_extra(r, "2026-11", x)
    assert ex["leave"][2] == ex["leave"][0] and ex["loan_left"] == 750.0 and ex["code"].startswith("AX-")
    assert pages.verify_slip(r, ex["code"])[:2] == ["1", "2026-11"] and pages.verify_slip(r, "AX-0000-0000") is None
    h = pages.slip_html("2026-11", x, "", ex)
    assert ex["code"] in h and "رصيد الإجازات" in h and "المتبقي من السلف" in h
    assert pages.slip_code(r, "1", "2026-11", x["pay"]["net"]) == ex["code"]           # نفس الرمز لنفس القسيمة
    assert pages.slip_code(r, "1", "2026-11", x["pay"]["net"] + 1) != ex["code"]       # أي تعديل بالمبلغ = رمز مختلف
    pages._ACTIVE_REPO = None


def test_payroll_attendance_and_bulk_html():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import pages
    r = _repo(); _data(r); pages._ACTIVE_REPO = r
    res = A.month_all(r, "2026-11")
    h = pages.payroll_html("2026-11", res)
    assert "ضريبة" not in h and "تأمين" not in h and "الصافي" in h and "مجموع الإدارة (2)" in h
    a = pages.attendance_month_html("2026-11", res)
    assert "نسبة الحضور حسب القسم" in a and "الأكثر تأخيراً" in a
    b = pages.slips_bulk_html("2026-11", res, "", r)
    assert b.count("page-break-before:always") == 1 and b.count("قسيمة راتب شهرية") >= 2
    pages._ACTIVE_REPO = None


def test_sheet_future_days_and_week_year():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk import hrx
    from zkdesk.gui import hrplus, more
    r = _repo(); _data(r); emp = r.employee(1)
    today = date.today(); a = today.replace(day=1); b = (a + timedelta(days=40)).replace(day=1) - timedelta(days=1)
    if today < b:
        assert "لم يأتِ بعد" in hrplus.sheet_html(r, emp, a, b)
    w = hrx.week_pay(r, emp, hrx.week_start(date(2026, 11, 3)))
    assert w["start"][:4] in more.week_html(w)


def test_pdf_fits_one_page(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import pages, pdf
    r = _repo(); e1, _ = _data(r); pages._ACTIVE_REPO = r
    x = A.month_all(r, "2026-11", e1)[0]
    p = str(tmp_path / "s.pdf"); pdf.write(p, pages.slip_html("2026-11", x))
    data = open(p, "rb").read()
    assert data.count(b"/Type /Page\n") + data.count(b"/Type /Page\r") + data.count(b"/Type/Page ") <= 1 or data.count(b"/Count 1") >= 1
    pages._ACTIVE_REPO = None


# ------------------------------------------------------------------ الواجهة
def test_settings_center_and_pages(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import app as gui, pages, syscenter, theme
    pages.SYNC = True
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    r = _repo(); _data(r); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")

    class FakeLic:
        info = {"features": ["hr"], "name": "x", "exp": None}
        def limits(self): return (0, 0)
        def has(self, f): return True
    w = gui.MainWindow(r, FakeLic(), {"id": 1, "username": "admin", "full_name": "مدير", "role": "admin", "perms": "*"})
    try:
        assert "sqlserver" in w.pages and "health" in w.pages and w.gear_btn and w.health_btn
        d = syscenter.SettingsCenter(w, r)
        assert d.nav.count() == len(syscenter.SettingsCenter.SECTIONS)
        ap = d.body.pages[d.body.keys.index("appearance")]          # 100.39.0: الأقسام تُبنى عند الطلب و«نظرة عامة» أولها
        ap.cards["mint"].click(); ap.save()
        assert r.setting("ui_palette") == "mint" and theme.PAL_KEY == "mint"
        ap.reset(); ap.save(); assert theme.PAL_KEY == "royal"
        w.set_health_alerts(["x", "y"]); assert "2" in w.health_btn.text()
        w.open("health"); hp = w.pages["health"]; hp.scan(); assert hp.results and hp.score.text().endswith("%")
        w.open("sqlserver"); sp = w.pages["sqlserver"]; sp.refresh(); assert "SQLite" in sp.lbl["engine"].text() and not sp.admin.isVisibleTo(sp)
        d.close()
    finally:
        theme.set_palette("royal"); w._backup_done = True; w.close()   # بلا نسخة احتياطية بخيط عند الإغلاق داخل الاختبار
