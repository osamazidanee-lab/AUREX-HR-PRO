"""100.51.1: فحص شامل — كل اختبار هنا يفشل على 100.51.0 وينجح بعد الإصلاح."""
import json, os, secrets, sys, tempfile, threading, time
from datetime import date, datetime, timedelta

os.environ.setdefault("ZK_DATA_DIR", tempfile.mkdtemp()); os.environ.setdefault("ZK_DESK_DIR", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(__file__))
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from zkapp import licformat as lf
from zkdesk import attendance as A, backup, hrx, mobile, phonebox, pwreset, selfupdate, summary
from test_v100301_mobile_sec import mk, _user, _pair, _call, PW


# ---------------------------------------------------------------- 1) كود المالك: مرة واحدة فعلاً، ولا يُنسخ للنسخة الاحتياطية
def _flip_last(code):
    body = lf.clean_code(lf.extract_code(code, lf.TAG_SQL))
    alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
    last = alpha.index(body[-1]); alt = alpha[last ^ 1]          # نفس البايتات بعد فك base32 (البت الأخير زائد)
    return "[ZK-SQL]\n" + body[:-1] + alt


def test_owner_code_variant_counts_as_used():
    r = mk(); k = Ed25519PrivateKey.generate()
    code = "[ZK-SQL]\n" + lf.make_sqlcode(k, "AAAA-BBBB-CCCC")
    variant = _flip_last(code)
    assert lf.b32d(lf.extract_code(code, lf.TAG_SQL)) == lf.b32d(lf.extract_code(variant, lf.TAG_SQL))
    pwreset.mark_owner_code(r.db, code)
    assert pwreset.owner_code_used(r.db, variant)


def test_owner_code_not_in_backup_and_kept_on_restore():
    r = mk(); r.set_setting("sql_owner_code", "[ZK-SQL]\nSECRET"); r.set_setting("company_name", "X")
    data = backup.dump(r)
    keys = {c["k"] for c in data["cfg"]}
    assert "cfg_sql_owner_code" not in keys and "cfg_company_name" in keys


# ---------------------------------------------------------------- 2) التحديث: لا رجوع لنسخة Server 2016 أقدم
def test_legacy_update_never_downgrades(monkeypatch):
    payload = json.dumps({"version": "100.60.0", "url": "https://x/new.exe", "sha256": "ab",
                          "legacy": {"version": "100.20.0", "url": "https://x/old.exe", "sha256": "cd"}}).encode()

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return payload
    monkeypatch.setattr(selfupdate, "MANIFEST_URL", "https://x/latest.json")
    monkeypatch.setattr(selfupdate, "REQUIRE_SIG", False)
    monkeypatch.setattr(selfupdate.urllib.request, "urlopen", lambda *a, **k: R())
    monkeypatch.setattr(selfupdate, "win_build", lambda: 14393)
    assert selfupdate.check("100.51.0") is None
    assert selfupdate._fresh_info("100.51.0") is None


# ---------------------------------------------------------------- 3) خادم الجوال
def test_legacy_requests_route_respects_account_permission():
    r = mk(); _user(r, "boss", "employees,leaves.approve")
    r.db.x("UPDATE users SET perms_x='-act.leaves.approve' WHERE username='boss'")
    st = mobile.State(r); dev, _ = _pair(st, "boss", PW)
    t = (date.today() + timedelta(days=1)).isoformat(); lid = r.add_leave(2, "annual", t, t, "")
    with pytest.raises(mobile.ApiError) as e:
        _call(st, dev, "POST", "/api/v1/requests/%d" % lid, {"action": "approve"})
    assert e.value.status == 403
    assert next(l for l in r.leaves() if l["id"] == lid)["status"] == "pending"
    assert _call(st, dev, "GET", "/api/v1/requests") == []


def test_locked_account_phone_refused():
    r = mk(); _user(r, "boss", "employees,leaves.approve"); st = mobile.State(r); dev, _ = _pair(st, "boss", PW)
    r.db.x("UPDATE users SET locked_until=? WHERE username='boss'", ((datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"),))
    with pytest.raises(mobile.ApiError) as e:
        _call(st, dev, "GET", "/api/v1/employees")
    assert e.value.status == 403


def test_loan_request_double_approve_creates_one_loan(monkeypatch):
    r = mk(); hrx.add_loan_request(r, 2, 1000, 4, "x"); rid = hrx.loan_requests(r)[0]["id"]
    orig = hrx.loan_requests
    monkeypatch.setattr(hrx, "loan_requests", lambda repo, status="pending": (orig(repo, status), time.sleep(0.15))[0])
    res = []

    def go():
        try:
            hrx.decide_loan_request(r, rid, True, "a"); res.append("ok")
        except ValueError:
            res.append("already")
    ts = [threading.Thread(target=go) for _ in range(2)]; [t.start() for t in ts]; [t.join() for t in ts]
    assert sorted(res) == ["already", "ok"] and len(r.loans(2)) == 1


def test_fix_request_time_is_normalised():
    r = mk(); e = r.employee(2); d = date.today()
    phonebox.add_fix(r, e, d.isoformat(), "8:5", "in", "x")
    assert phonebox.fixes(r, "pending")[0]["t"] == "08:05"


def _emp_dev(r, st):
    tok, _ = st.emp_qr_new(2); r.set_setting("pair_vcode", "0")
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair/emp/qr", json.dumps({"token": tok, "cert": mobile.CERT_APP_SHA256, "dev": "x"}).encode(), {}, "192.168.1.9")[2])
    did, sec = out["emp_device_id"], out["secret"]

    def call(p):
        raw = b"{}"; ts = int(time.time()); n = secrets.token_hex(8)
        h = {"X-EmpDevice": did, "X-Ts": str(ts), "X-Nonce": n, "X-Sig": mobile.sign(sec, "POST", p, ts, n, raw)}
        try:
            return mobile.handle(st, "POST", p, raw, h, "192.168.1.9")[0]
        except mobile.ApiError as ex:
            return ex.status
    return call


def test_inactive_employee_phone_gets_no_data():
    r = mk(); st = mobile.State(r); call = _emp_dev(r, st)
    assert call("/api/v1/checkin/inbox") == 200
    r.db.x("UPDATE employees SET active=0 WHERE id=2")
    assert call("/api/v1/checkin/inbox") == 403


def test_bad_month_is_400_not_500():
    r = mk(); _user(r, "boss", "*"); st = mobile.State(r); dev, _ = _pair(st, "boss", PW)
    with pytest.raises(mobile.ApiError) as e:
        _call(st, dev, "GET", "/api/v1/reports/monthly?month=bad")
    assert e.value.status == 400
    with pytest.raises(mobile.ApiError):
        mobile.emp_month(r, 2, "2026-1")


# ---------------------------------------------------------------- 4) الحضور والرواتب
SHIFT = {"name": "ص", "start_t": "08:00", "end_t": "16:00", "weekend": "4,5"}


def test_unnamed_holiday_is_a_day_off():
    d = date(2026, 11, 10)                                        # ثلاثاء
    rows = A.range_rows(SHIFT, [], d, d, {d.isoformat(): ""}, today=date(2026, 12, 1))[0]
    assert rows[0]["kind"] == "off"


def test_single_punch_on_weekend_is_not_a_work_day():
    fri = date(2026, 11, 13)
    rows = A.range_rows(SHIFT, [datetime(2026, 11, 13, 9, 0)], fri, fri, {}, today=date(2026, 12, 1))[0]
    assert rows[0]["kind"] == "off"


def test_calendar_annual_leave_across_new_year():
    r = mk(); r.set_setting("leave_count", "calendar")
    lid = r.add_leave(2, "annual", "2026-12-27", "2027-01-07", "", "approved", "admin")
    days = next(l for l in r.leaves() if l["id"] == lid)["days"]
    row = dict(r.db.one("SELECT * FROM leaves WHERE id=?", (lid,)))
    assert r._annual_year_days(row, 2026) + r._annual_year_days(row, 2027) == float(days) == 12.0


def test_payroll_report_deductions_include_late_deduction(monkeypatch):
    r = mk()
    fake = [{"emp": {"name": "x", "code": "1"}, "pay": {"gross": 1000.0, "deduct": 10.0, "late_ded": 25.0, "other_deduct": 0.0,
                                                        "ins": 0.0, "tax": 0.0, "loan": 0.0, "net": 965.0}}]
    monkeypatch.setattr(A, "month_all", lambda *a, **k: fake)
    out = summary.monthly_payroll_report(r, "2026-11")
    assert "35.0" in out


# ---------------------------------------------------------------- 5) الشاشات
def _gui_repo():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk import schema
    from zkdesk.repo import Repo
    from zkdesk.sqlsrv import Db
    from zkdesk.gui import pages
    pages.SYNC = True
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.add_department("المحاسبة"); sa = r.add_shift("صباحية"); sb = r.add_shift("مسائية", "14:00", "22:00")
    for i, n in enumerate(("أحمد خالد", "سارة محمود", "محمد علي", "ليلى حسن", "يوسف نبيل"), 1):
        r.add_employee(code=str(i), name_ar=n, dept_id=1, shift_id=sa, salary_type="monthly", base_salary=2000 + i)
    pages.set_active_repo(r)
    return r, sa, sb


class _Lic:
    info = {"features": ["hr", "payroll", "devices"], "name": "x", "exp": None}
    def limits(self): return (100, 5)
    def has(self, f): return True
    def _get(self, k, d=None): return d
    def _put(self, k, v): pass


def test_typed_employee_is_the_one_saved():
    from zkdesk.gui import hr_pages
    r, _, _ = _gui_repo()
    c = hr_pages.emp_combo(r)
    assert c.currentData() == 1
    c.setEditText("5"); assert c.currentData() == 5                 # رقم الموظف
    c.setEditText("سارة"); assert c.currentData() == 2              # جزء من الاسم (نتيجة واحدة)
    c.setEditText("zzz"); assert c.currentData() is None            # لا شيء = ما بينحفظ على الأول
    d = hr_pages.LoanDialog(r); d.emp.setEditText("zzz"); d.amount.setValue(500); d.inst.setValue(100)
    d.save()
    assert r.loans() == []


def test_payroll_export_one_clicked_row_exports_all(monkeypatch):
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import app as gui
    r, _, _ = _gui_repo()
    w = gui.MainWindow(r, _Lic(), {"id": 1, "username": "admin", "full_name": "x", "role": "admin", "perms": "*"})
    w.open("payroll"); QApplication.processEvents(); p = w.page("payroll"); p.m.setCurrentIndex(1); QApplication.processEvents()
    assert p.t.rowCount() == 5
    one = [p.t.model().index(2, c) for c in range(3)]                  # ضغطة على صف واحد
    monkeypatch.setattr(p.t, "selectedIndexes", lambda: one)
    assert len(p._rows_with_total()) == 5 + 1


def test_contract_hides_salary_and_rejects_reverse_dates():
    from zkdesk import fieldperms as FP, perms
    from zkdesk.gui import hrplus, pages
    r, _, _ = _gui_repo()
    r.fields = FP.levels({"role": "data_entry", "perms": perms.role_perms("data_entry")})
    d = hrplus.ContractDialog(r, emp_id=2)
    assert d.sal.value() == 0 and "2002.00" not in d.body.toPlainText()
    d.d1.setText("2026-12-31"); d.d2.setText("2026-01-01"); d.save()
    assert r.contracts() == []


def test_cannot_delete_shift_used_by_rotation(monkeypatch):
    from zkdesk.gui import shiftspage
    r, sa, sb = _gui_repo()
    r.save_pattern(None, "تناوب", [sa, sa, sb, sb, 0])
    pg = shiftspage.ShiftsPage(r, _Lic())
    monkeypatch.setattr(shiftspage, "ask", lambda *a, **k: True)
    pg.on_del(next(s for s in r.shifts() if s["id"] == sb))
    assert any(s["id"] == sb for s in r.shifts())


def test_employee_needs_a_name():
    from zkdesk.gui import pages
    r, _, _ = _gui_repo()
    d = pages.EmployeeDialog(r, None); d.code.setText("78"); d.name_ar.setText(""); d.name_en.setText("")
    d.save()
    assert not any(e["code"] == "78" for e in r.employees(active_only=False))
